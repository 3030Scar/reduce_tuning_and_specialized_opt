from __future__ import annotations

import json
import math
import statistics
import struct
import subprocess
from pathlib import Path
from typing import Any, Iterable


GPU_TIME_TAGS = (
    "nv/cold/time/gpu/median",
    "nv/cold/time/gpu/mean",
    "nv/time/gpu/median",
    "nv/time/gpu/mean",
)


def run_nvbench(
    binary: Path,
    output_path: Path,
    sizes: Iterable[int],
    *,
    stopping_criterion: str | None = None,
    target_samples: int | None = None,
    no_batch: bool = False,
    throttle_threshold: int | None = None,
) -> subprocess.CompletedProcess[str]:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    command = [str(binary), "--jsonbin", str(output_path)]
    if stopping_criterion is not None:
        command.extend(["--stopping-criterion", stopping_criterion])
    if target_samples is not None:
        command.extend(["--target-samples", str(target_samples), "--min-samples", str(target_samples)])
    if no_batch:
        command.append("--no-batch")
    if throttle_threshold is not None:
        command.extend(["--throttle-threshold", str(throttle_threshold)])
    size_list = [str(size) for size in sizes]
    if size_list:
        command.extend(["--axis", f"N=[{','.join(size_list)}]"])
    return subprocess.run(command, capture_output=True, text=True, check=False)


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
            if name == "N" or name.startswith("Elements"):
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
        gpu_time = next((_number(summaries.get(tag)) for tag in GPU_TIME_TAGS if tag in summaries), None)
        if gpu_time is None:
            for tag, value in summaries.items():
                if "time/gpu" in tag.lower():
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
                "sample_count": sample_count,
                "status": "SUCCESS" if gpu_time is not None else "PARSED_NO_GPU_TIME",
            }
        )
        seen.add(n)
    return sorted(measurements, key=lambda row: row["N"])


def _summary_data(state: dict[str, Any], tag: str) -> dict[str, Any] | None:
    summaries = state.get("summaries") or state.get("summary") or []
    if not isinstance(summaries, list):
        return None
    for item in summaries:
        if not isinstance(item, dict) or item.get("tag") != tag:
            continue
        data = item.get("data")
        if not isinstance(data, list):
            return None
        result: dict[str, Any] = {}
        for entry in data:
            if isinstance(entry, dict) and "name" in entry:
                result[str(entry["name"])] = entry.get("value")
        return result
    return None


def extract_sample_records(document: dict[str, Any], manifest_path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    seen: set[int] = set()
    for item in _walk(document):
        if not isinstance(item, dict):
            continue
        n = _axis_n(item)
        if n is None or n in seen:
            continue
        metadata = _summary_data(item, "nv/json/bin:nv/cold/sample_times")
        if not metadata or "filename" not in metadata:
            continue
        relative = Path(str(metadata["filename"]).replace("\\", "/"))
        sidecar = manifest_path.parent / relative
        count = int(metadata.get("size", 0))
        raw = sidecar.read_bytes()
        expected_bytes = count * 4
        if len(raw) != expected_bytes:
            raise ValueError(
                f"NVBench sidecar size mismatch for N={n}: expected {expected_bytes}, got {len(raw)}"
            )
        samples = list(struct.unpack(f"<{count}f", raw)) if count else []
        records.append({"N": n, "samples": samples, "sidecar_path": sidecar})
        seen.add(n)
    return sorted(records, key=lambda row: row["N"])
