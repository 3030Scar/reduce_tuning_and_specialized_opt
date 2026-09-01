from __future__ import annotations

import json
import math
import os
import statistics
import subprocess
from pathlib import Path
from typing import Any, Iterable


GPU_TIME_MEDIAN_TAGS = (
    "nv/cold/time/gpu/median",
    "nv/time/gpu/median",
)

GPU_TIME_MEAN_TAGS = (
    "nv/cold/time/gpu/mean",
    "nv/time/gpu/mean",
)


def _build_child_env(binary: Path) -> dict[str, str]:
    """Augment the child PATH so the Windows loader resolves all runtime deps.

    ``nvbench.dll`` statically imports the versioned CUPTI runtime
    (``cupti64_*.dll``), which lives under the CUDA toolkit's
    ``extras/CUPTI/lib64`` — a directory that is not normally on PATH. If it is
    missing the loader fails to load ``nvbench.dll`` and the process aborts with
    ``STATUS_CONTROL_C_EXIT`` (0xC000013A). We therefore prepend, in order:
    the executable's own directory, its ``bin/`` sidecar directory, the CUDA
    ``bin``, and every CUDA ``extras/CUPTI/lib64`` we can find.
    """
    env = dict(os.environ)
    extra: list[str] = []

    exe_dir = binary.parent
    bin_dir = exe_dir / "bin"
    candidates = [exe_dir, bin_dir]

    root = Path(r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA")
    if root.is_dir():
        for cuda_version in sorted(root.iterdir(), reverse=True):
            cuda_bin = cuda_version / "bin"
            cupti_lib = cuda_version / "extras" / "CUPTI" / "lib64"
            if cuda_bin.is_dir():
                candidates.append(cuda_bin)
            if cupti_lib.is_dir():
                candidates.append(cupti_lib)

    for path in candidates:
        if path.is_dir():
            extra.append(str(path))

    if extra:
        existing = env.get("PATH", "")
        env["PATH"] = os.pathsep.join(extra) + os.pathsep + existing

    return env


def run_nvbench(
    binary: Path,
    output_path: Path,
    sizes: Iterable[int],
    *,
    variant_axes: dict[str, int] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run one NVBench invocation with optional variant-axis narrowing.

    ``variant_axes`` maps an axis name (TPB, IPT, VEC) to a single int64 value;
    each becomes an ``--axis <name>=[<value>]`` argument so the benchmark's
    50-instantiation grid is narrowed to that configuration.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    command = [str(binary), "--jsonbin", str(output_path)]
    size_list = [str(size) for size in sizes]
    if size_list:
        command.extend(["--axis", f"N=[{','.join(size_list)}]"])
    if variant_axes:
        for axis_name, axis_value in variant_axes.items():
            command.extend(["--axis", f"{axis_name}=[{int(axis_value)}]"])
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=False,
        env=_build_child_env(binary),
    )


def _decode_jsonbin(path: Path) -> dict[str, Any]:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-8"):
        try:
            value = json.loads(raw.decode(encoding))
            if isinstance(value, dict):
                return value
        except (UnicodeDecodeError, json.JSONDecodeError):
            pass
    # The pinned NVBench release writes a JSON manifest plus binary sidecars.
    # Retain an optional MessagePack fallback for older/alternate emitters.
    try:
        import msgpack  # type: ignore[import-not-found]
    except ImportError as error:
        raise ValueError(
            f"{path} is binary NVBench data; install msgpack or use the bundled conversion path"
        ) from error
    value = msgpack.unpackb(raw, raw=False, strict_map_key=False)
    if not isinstance(value, dict):
        raise ValueError(f"unexpected JSONBIN root type in {path}")
    return value


def load_jsonbin(path: Path) -> dict[str, Any]:
    return _decode_jsonbin(path)


def _walk(value: Any):
    yield value
    if isinstance(value, dict):
        for item in value.values():
            yield from _walk(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk(item)


def _axis_n(state: dict[str, Any]) -> int | None:
    for key in ("N", "n"):
        value = state.get(key)
        if isinstance(value, (int, float, str)):
            try:
                return int(value)
            except ValueError:
                pass
    for key in ("axis_values", "axis_values_data", "axes"):
        axes = state.get(key)
        if not isinstance(axes, list):
            continue
        for axis in axes:
            if not isinstance(axis, dict):
                continue
            name = str(axis.get("name", axis.get("key", "")))
            if name == "N":
                value = axis.get("value", axis.get("int64_value", axis.get("data")))
                try:
                    return int(value)
                except (TypeError, ValueError):
                    return None
    return None


def _summary_map(state: dict[str, Any]) -> dict[str, Any]:
    summaries = state.get("summaries") or state.get("summary") or []
    if isinstance(summaries, dict):
        return summaries
    result: dict[str, Any] = {}
    if isinstance(summaries, list):
        for item in summaries:
            if isinstance(item, dict):
                tag = item.get("tag", item.get("name"))
                if tag:
                    result[str(tag)] = item.get("value", item.get("data", item))
    return result


def _number(value: Any) -> float | None:
    if isinstance(value, (int, float)) and math.isfinite(float(value)):
        return float(value)
    if isinstance(value, str):
        try:
            number = float(value)
            return number if math.isfinite(number) else None
        except ValueError:
            return None
    if isinstance(value, list) and value:
        numbers = [_number(item) for item in value]
        finite = [number for number in numbers if number is not None]
        return statistics.median(finite) if finite else None
    if isinstance(value, dict):
        for key in ("value", "data", "mean", "median"):
            number = _number(value.get(key))
            if number is not None:
                return number
    return None


def extract_measurements(document: dict[str, Any]) -> list[dict[str, Any]]:
    measurements: list[dict[str, Any]] = []
    seen: set[int] = set()
    for item in _walk(document):
        if not isinstance(item, dict):
            continue
        n = _axis_n(item)
        if n is None or n in seen:
            continue
        summaries = _summary_map(item)
        gpu_time = next((_number(summaries.get(tag)) for tag in GPU_TIME_MEDIAN_TAGS if tag in summaries), None)
        gpu_time_mean = next(
            (_number(summaries.get(tag)) for tag in GPU_TIME_MEAN_TAGS if tag in summaries), None
        )
        if gpu_time is None:
            for tag, value in summaries.items():
                if "time/gpu" in tag.lower() and "median" in tag.lower():
                    gpu_time = _number(value)
                    if gpu_time is not None:
                        break
        samples = item.get("sample_count", item.get("samples", []))
        sample_count = len(samples) if isinstance(samples, list) else int(samples or 0)
        if sample_count == 0:
            sample_summary = _number(
                summaries.get("nv/cold/sample_size")
                or summaries.get("nv/cold/time/gpu/sample_size")
            )
            sample_count = int(sample_summary or 0)
        measurements.append(
            {
                "N": n,
                "median_gpu_time_s": gpu_time,
                "mean_gpu_time_s": gpu_time_mean,
                "sample_count": sample_count,
                "status": "SUCCESS" if gpu_time is not None else "PARSED_NO_GPU_TIME",
            }
        )
        seen.add(n)
    return sorted(measurements, key=lambda row: row["N"])
