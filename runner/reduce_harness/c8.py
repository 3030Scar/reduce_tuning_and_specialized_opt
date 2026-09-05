"""C/index8 minimal device-memory streaming-bandwidth calibration.

The runner builds one standalone CUDA-event D2D copy executable, measures only
two cache-exceeding buffer sizes, and derives the requested CUB comparison from
C/index7 canonical evidence. It has no CUB benchmark, tuner, profiler, policy,
selector, or workload-search entry point.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import b1
from .p2 import runtime_path


STAGE = "C_weak_regime/index8"
PROTOCOL = "minimal_d2d_streaming_bandwidth_calibration_v1"
MIB = 1024 * 1024
BUFFER_SIZES = (256 * MIB, 512 * MIB)
WARMUP_REPETITIONS = 5
TIMED_REPETITIONS = 25
C7_EXPERIMENT = "exp_4fc69748855ef7d9"
CUB_N2P28 = 268_435_456


def _write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _canonical_hash(value: dict[str, Any]) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _rel(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def _next_attempt(parent: Path) -> Path:
    parent.mkdir(parents=True, exist_ok=True)
    index = 1
    while (parent / f"attempt_{index:02d}").exists():
        index += 1
    path = parent / f"attempt_{index:02d}"
    path.mkdir()
    return path


def _progress(experiment: Path, phase: str, completed: int, total: int, detail: str) -> None:
    _write(experiment / "state" / "progress.json", {
        "stage": STAGE,
        "phase": phase,
        "completed": completed,
        "total": total,
        "global_progress_fraction": completed / total if total else 0.0,
        "global_progress_percent": round(100.0 * completed / total, 1) if total else 0.0,
        "detail": detail,
        "updated_utc": datetime.now(timezone.utc).isoformat(),
        "terminal": phase in {"COMPLETE", "BLOCKED"},
    })


def _run(command: list[str], cwd: Path) -> dict[str, Any]:
    completed = subprocess.run(command, cwd=cwd, text=True, capture_output=True, check=False)
    return {"command": command, "returncode": completed.returncode, "stdout": completed.stdout, "stderr": completed.stderr}


def _nvidia_smi() -> dict[str, Any]:
    command = ["nvidia-smi", "--query-gpu=name,driver_version,temperature.gpu,clocks.current.memory,power.draw,pstate", "--format=csv,noheader,nounits"]
    result = _run(command, Path.cwd())
    return {"query": command, "returncode": result["returncode"], "raw": result["stdout"].strip(), "stderr": result["stderr"].strip()}


def _cub_bandwidth(root: Path) -> tuple[float, dict[str, Any]]:
    path = root / "results" / "experiments" / C7_EXPERIMENT / "analysis" / "scaling_curves.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    rows = payload["curves"]["CUB_Default"]
    row = next(item for item in rows if int(item["N"]) == CUB_N2P28)
    value = float(row["logical_bandwidth_gbps"])
    return value, {"path": _rel(path, root), "sha256": _sha256(path), "N": CUB_N2P28, "field": "curves.CUB_Default.logical_bandwidth_gbps", "value_gbps": value}


def _existing_measurements(experiment: Path) -> list[dict[str, Any]]:
    """Resume analysis from valid raw samples without rerunning the GPU."""
    rows: list[dict[str, Any]] = []
    for size in BUFFER_SIZES:
        candidates = sorted((experiment / "raw" / "measurements" / f"buffer_{size // MIB}MiB").glob("attempt_*/measurement.json"))
        if not candidates:
            return []
        row = json.loads(candidates[-1].read_text(encoding="utf-8"))
        if int(row.get("bytes_per_copy", 0)) != size or not row.get("correct") or int(row.get("timed_repetitions", 0)) != TIMED_REPETITIONS:
            return []
        rows.append(row)
    return rows


def _summary(metrics: dict[str, Any]) -> str:
    empirical = metrics["empirical_memory_bandwidth_gbps"]
    cub = metrics["cub_n2p28_logical_bandwidth_gbps"]
    ratio = metrics["cub_to_empirical_ratio"]
    stable = metrics["stability"]
    if ratio >= 0.85:
        conclusion = "在该 D2D-copy aggregate traffic 指标下，CUB 的 large-N logical throughput 已接近实测 streaming 值；普通 Reduce specialization 的大幅额外收益空间看起来有限。"
    else:
        conclusion = "实测 D2D-copy payload bandwidth 高于 CUB logical throughput，仍存在可量化的 large-N gap；本轮不解释该 gap，也不自动进入 profiling 或新 kernel。"
    return f"""# C_weak_regime/index8 result

## Status

`{metrics['status']}`. This is a minimal calibration only: CUB benchmarks rerun `0`, policy search `0`, NCU runs `0`, and specialized/external work `0`.

## Direct answers

1. The empirical GPU device-memory streaming result is `{empirical:.3f} GB/s` as **D2D-copy aggregate read+write traffic bandwidth** (median of the per-size medians). The corresponding D2D payload-only rate is `{metrics['empirical_d2d_payload_bandwidth_gbps']:.3f} GB/s`; it is retained for transparency but is not the primary cross-operation reference because it counts only one of the copy's two device-memory traffic directions.
2. Two cache-exceeding sizes were measured: `{metrics['buffer_sizes_mib']}` MiB, each after `{metrics['warmup_repetitions']}` warm-ups with `{metrics['samples']}` CUDA-event timed repetitions. Per-size aggregate traffic medians are `{metrics['per_size_aggregate_read_plus_write_traffic_gbps']}` GB/s; `max/min={stable['max_over_min']:.4f}`, so stable-large-buffer behavior is `{stable['basically_stable']}` under the declared 10% spread check.
3. C/index7 canonical evidence supplies CUB Default `N=2^28` logical throughput `{cub:.6f} GB/s` (read automatically from `{metrics['cub_source']['path']}`, SHA-256 `{metrics['cub_source']['sha256']}`).
4. `CUB_to_empirical_ratio = {cub:.6f} / {empirical:.6f} = {ratio:.6f}`. This comparison intentionally retains its semantics: CUB uses logical input bytes / Reduce GPU time, while the calibration uses D2D-copy **aggregate read+write** bytes / CUDA-event copy time. It is an empirical reference, not a theoretical DRAM specification or a proof of exact data-path equivalence.
5. {conclusion}
6. The benchmark timed only the GPU D2D copy. Allocation, initialization, CUDA-event creation, output probes, host transfers, and correctness checks were outside the timed region. Copy output probes passed for every size.

## Integrity

Raw per-repetition CUDA-event times, build command/log, environment snapshot, and the source-evidence SHA-256 remain append-only under `{metrics['canonical_paths']['experiment']}`. Derived medians and ratios are analysis, not raw measurements. This result does **not** claim CUB is theoretically optimal or that optimization space is zero. Any next research action remains `WEB_GPT_DECISION_REQUIRED`.
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--project-build", type=Path, default=Path("build/windows-sm89-release"))
    parser.add_argument("--output-root", type=Path, default=Path("results"))
    parser.add_argument("--handoff-dir", type=Path, default=Path("experiments/C_weak_regime/index8/result"))
    args = parser.parse_args(argv)
    root, build = args.project_root.resolve(), args.project_build.resolve()
    output, handoff = args.output_root.resolve(), args.handoff_dir.resolve()
    semantic = {"stage": STAGE, "protocol": PROTOCOL, "runner_revision": 1, "buffer_sizes": BUFFER_SIZES,
                "warmup_repetitions": WARMUP_REPETITIONS, "timed_repetitions": TIMED_REPETITIONS,
                "benchmark": "cudaMemcpyDeviceToDevice CUDA-event timing", "cub_source_experiment": C7_EXPERIMENT}
    experiment = output / "experiments" / f"exp_{_canonical_hash(semantic)[:16]}"
    experiment.mkdir(parents=True, exist_ok=True)
    if not (experiment / "manifest.json").exists():
        _write(experiment / "manifest.json", semantic)
    _progress(experiment, "PREFLIGHT", 0, 4, "validate canonical C/index7 source and environment")
    cub_gbps, cub_source = _cub_bandwidth(root)
    if not (experiment / "environment_before.json").exists():
        _write(experiment / "environment_before.json", _nvidia_smi())
    cccl = _run(["git", "-C", str(root / "third_party" / "cccl"), "status", "--short"], root)
    if cccl["returncode"] != 0 or cccl["stdout"].strip():
        _progress(experiment, "BLOCKED", 0, 4, "third_party/cccl is not clean")
        raise RuntimeError("C8_THIRD_PARTY_CCCL_NOT_CLEAN")

    measurements = _existing_measurements(experiment)
    if measurements:
        _progress(experiment, "ANALYZE", 3, 4, "valid raw CUDA-event samples found; regenerate derived analysis without rerunning GPU")
    else:
        _progress(experiment, "BUILD", 1, 4, "build the single c8_memory_bandwidth target")
        # This checkout's ordinary PowerShell can resolve a legacy 32-bit cl.exe.
        # Reuse the project-proven x64 activation before invoking CMake or the binary.
        b1.activate_vs_x64_environment()
        runtime_path(build)
        build_attempt = _next_attempt(experiment / "raw" / "build")
        build_result = _run(["cmake", "--build", str(build), "--target", "c8_memory_bandwidth", "--parallel", "2"], root)
        _write(build_attempt / "command.json", {key: value for key, value in build_result.items() if key not in {"stdout", "stderr"}})
        (build_attempt / "stdout.txt").write_text(build_result["stdout"], encoding="utf-8")
        (build_attempt / "stderr.txt").write_text(build_result["stderr"], encoding="utf-8")
        binary = build / "c8_memory_bandwidth.exe"
        if build_result["returncode"] != 0 or not binary.exists():
            _progress(experiment, "BLOCKED", 1, 4, "single benchmark target failed to build")
            raise RuntimeError("C8_BUILD_FAILED")

        for index, size in enumerate(BUFFER_SIZES, start=1):
            _progress(experiment, "MEASURE", 1 + index, 4, f"measure {size // MIB} MiB buffer ({index}/{len(BUFFER_SIZES)})")
            attempt = _next_attempt(experiment / "raw" / "measurements" / f"buffer_{size // MIB}MiB")
            result = _run([str(binary), str(size), str(WARMUP_REPETITIONS), str(TIMED_REPETITIONS)], root)
            _write(attempt / "command.json", {key: value for key, value in result.items() if key not in {"stdout", "stderr"}})
            (attempt / "stdout.txt").write_text(result["stdout"], encoding="utf-8")
            (attempt / "stderr.txt").write_text(result["stderr"], encoding="utf-8")
            if result["returncode"] != 0:
                _progress(experiment, "BLOCKED", 1 + index, 4, f"benchmark failed at {size // MIB} MiB")
                raise RuntimeError(f"C8_MEASUREMENT_FAILED_{size}")
            row = json.loads(result["stdout"])
            if not row.get("correct") or int(row.get("timed_repetitions", 0)) != TIMED_REPETITIONS:
                _progress(experiment, "BLOCKED", 1 + index, 4, f"correctness/sample validation failed at {size // MIB} MiB")
                raise RuntimeError(f"C8_INVALID_MEASUREMENT_{size}")
            _write(attempt / "measurement.json", row)
            measurements.append(row)

    if not (experiment / "environment_after.json").exists():
        _write(experiment / "environment_after.json", _nvidia_smi())
    payloads = [float(row["payload_bandwidth_gbps"]) for row in measurements]
    aggregate = [float(row["aggregate_read_plus_write_traffic_gbps"]) for row in measurements]
    empirical = statistics.median(aggregate)
    stable_ratio = max(aggregate) / min(aggregate)
    metrics = {
        "stage": STAGE,
        "status": "PASS",
        "protocol": PROTOCOL,
        "measurement_semantics": "empirical GPU device-memory streaming bandwidth is the aggregate (one read plus one write per payload byte) cudaMemcpyDeviceToDevice traffic divided by CUDA-event GPU time; payload-only rate is reported separately",
        "empirical_memory_bandwidth_gbps": empirical,
        "empirical_d2d_payload_bandwidth_gbps": statistics.median(payloads),
        "cub_n2p28_logical_bandwidth_gbps": cub_gbps,
        "cub_to_empirical_ratio": cub_gbps / empirical,
        "cub_source": cub_source,
        "buffer_sizes": list(BUFFER_SIZES),
        "buffer_sizes_mib": [size // MIB for size in BUFFER_SIZES],
        "warmup_repetitions": WARMUP_REPETITIONS,
        "samples": TIMED_REPETITIONS,
        "per_size_payload_bandwidth_gbps": payloads,
        "per_size_aggregate_read_plus_write_traffic_gbps": aggregate,
        "per_size": measurements,
        "stability": {"max_over_min": stable_ratio, "basically_stable": stable_ratio <= 1.10,
                      "rule": "two large-buffer aggregate read-plus-write traffic medians differ by no more than 10 percent"},
        "correctness": {"all_output_probes_passed": all(bool(row["correct"]) for row in measurements), "probe": "first and final byte after final timed D2D copy"},
        "new_binaries_built": 1,
        "cub_benchmarks_rerun": 0,
        "ncu_runs": 0,
        "policy_search_runs": 0,
        "recommended_next_stage": "WEB_GPT_DECISION_REQUIRED",
        "canonical_paths": {"experiment": _rel(experiment, root), "raw": _rel(experiment / "raw", root), "analysis": _rel(experiment / "analysis", root)},
    }
    _write(experiment / "analysis" / "metrics.json", metrics)
    handoff.mkdir(parents=True, exist_ok=True)
    _write(handoff / "metrics.json", metrics)
    (handoff / "summary.md").write_text(_summary(metrics), encoding="utf-8")
    _progress(experiment, "COMPLETE", 4, 4, "calibration complete")
    print(json.dumps({"status": "PASS", "experiment": _rel(experiment, root), "handoff": _rel(handoff, root)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
