"""F/index1 fresh classic Reduce baseline measurement runner.

It builds and runs only the independent C0/G0--G9 teaching implementations.
It has no CUB executable, CUB build, policy, selector, profiler, or search path.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import b1
from .p2 import runtime_path

STAGE = "F_final_validation/index1"
PROTOCOL = "classic_reduce_history_v1"
CORE11 = (256, 1024, 4096, 16384, 65536, 262144, 1048576, 4194304, 16777216, 67108864, 268435456)
GPU_IMPLEMENTATIONS = tuple(f"G{i}" for i in range(10))
ROUNDS, SAMPLES = 3, 20


def _write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _next_attempt(parent: Path) -> Path:
    parent.mkdir(parents=True, exist_ok=True)
    index = 1
    while (parent / f"attempt_{index:02d}").exists():
        index += 1
    result = parent / f"attempt_{index:02d}"
    result.mkdir()
    return result


def _run(command: list[str], cwd: Path) -> dict[str, Any]:
    completed = subprocess.run(command, cwd=cwd, capture_output=True, text=True, check=False)
    return {"command": command, "returncode": completed.returncode, "stdout": completed.stdout, "stderr": completed.stderr}


def _progress(experiment: Path, phase: str, completed: int, total: int, detail: str) -> None:
    _write(experiment / "state" / "progress.json", {
        "stage": STAGE, "phase": phase, "completed": completed, "total": total,
        "global_progress_fraction": completed / total if total else 0.0,
        "global_progress_percent": round(100 * completed / total, 1) if total else 0.0,
        "detail": detail, "updated_utc": datetime.now(timezone.utc).isoformat(),
        "terminal": phase in {"COMPLETE", "BLOCKED"},
    })


def _semantic_id() -> str:
    text = json.dumps({"stage": STAGE, "protocol": PROTOCOL, "core11": CORE11, "gpu": GPU_IMPLEMENTATIONS, "rounds": ROUNDS, "samples": SAMPLES}, sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _valid(path: Path, implementation: str, n: int) -> bool:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        if value.get("implementation") != implementation or int(value.get("N", 0)) != n or not value.get("correct"):
            return False
        if implementation == "C0": return len(value.get("elapsed_ms_samples", [])) == SAMPLES
        return len(value.get("rounds_samples_ms", [])) == ROUNDS and all(len(row) == SAMPLES for row in value["rounds_samples_ms"])
    except (OSError, ValueError, TypeError):
        return False


def _latest_valid(experiment: Path, implementation: str, n: int) -> Path | None:
    base = experiment / "raw" / "measurements" / implementation / f"n{n}"
    for candidate in reversed(sorted(base.glob("attempt_*/measurement.json"))):
        if _valid(candidate, implementation, n): return candidate
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--project-build", type=Path, default=Path("build/windows-sm89-release"))
    parser.add_argument("--output-root", type=Path, default=Path("results"))
    args = parser.parse_args(argv)
    root, build = args.project_root.resolve(), args.project_build.resolve()
    experiment = args.output_root.resolve() / "experiments" / f"exp_{_semantic_id()}"
    experiment.mkdir(parents=True, exist_ok=True)
    manifest = {"stage": STAGE, "protocol": PROTOCOL, "core11": CORE11, "gpu_implementations": GPU_IMPLEMENTATIONS, "rounds": ROUNDS, "samples_per_round": SAMPLES,
                "fixed_configuration": {"tpb": 256, "g7_g8_ipt": 8, "g9_ipt": 8, "g9_vector_width": 4},
                "forbidden": ["CUB build", "CUB rerun", "policy search", "NCU", "external SOTA", "specialized implementation"]}
    if not (experiment / "manifest.json").exists(): _write(experiment / "manifest.json", manifest)
    total = 1 + len(CORE11) * (1 + len(GPU_IMPLEMENTATIONS))
    _progress(experiment, "PREFLIGHT", 0, total, "verify clean pinned CCCL and prepare the independent classic benchmark")
    cccl = _run(["git", "-C", str(root / "third_party" / "cccl"), "status", "--short"], root)
    if cccl["returncode"] or cccl["stdout"].strip():
        _progress(experiment, "BLOCKED", 0, total, "third_party/cccl is not clean")
        raise RuntimeError("F1_THIRD_PARTY_CCCL_NOT_CLEAN")
    b1.activate_vs_x64_environment(); runtime_path(build)
    binary = build / "classic_reduce_bench.exe"
    if not binary.exists():
        _progress(experiment, "BUILD", 1, total, "build classic_reduce_bench (the only F/index1 GPU binary)")
        attempt = _next_attempt(experiment / "raw" / "build")
        result = _run(["cmake", "--build", str(build), "--target", "classic_reduce_bench", "--parallel", "2"], root)
        _write(attempt / "command.json", {key: value for key, value in result.items() if key not in {"stdout", "stderr"}})
        (attempt / "stdout.txt").write_text(result["stdout"], encoding="utf-8"); (attempt / "stderr.txt").write_text(result["stderr"], encoding="utf-8")
        if result["returncode"] or not binary.exists():
            _progress(experiment, "BLOCKED", 1, total, "classic_reduce_bench build failed")
            raise RuntimeError("F1_BUILD_FAILED")
    else:
        _progress(experiment, "BUILD_REUSED", 1, total, "existing classic_reduce_bench reused; no CUB binary is involved")
    _write(experiment / "binary_provenance.json", {"path": str(binary.relative_to(root)).replace("\\", "/"), "sha256": _sha256(binary), "target": "classic_reduce_bench", "cub_binary_built": False})
    states = [("C0", n) for n in CORE11] + [(implementation, n) for implementation in GPU_IMPLEMENTATIONS for n in CORE11]
    for offset, (implementation, n) in enumerate(states, start=2):
        previous = _latest_valid(experiment, implementation, n)
        if previous:
            _progress(experiment, "RESUME", offset, total, f"reuse valid {implementation} N={n}")
            continue
        _progress(experiment, "MEASURE_CPU" if implementation == "C0" else "MEASURE_GPU", offset - 1, total, f"{implementation} at N={n}; global state {offset - 1}/{total}")
        attempt = _next_attempt(experiment / "raw" / "measurements" / implementation / f"n{n}")
        command = [str(binary), implementation, str(n), "1" if implementation == "C0" else str(ROUNDS), str(SAMPLES)]
        result = _run(command, root)
        _write(attempt / "command.json", {key: value for key, value in result.items() if key not in {"stdout", "stderr"}})
        (attempt / "stdout.txt").write_text(result["stdout"], encoding="utf-8"); (attempt / "stderr.txt").write_text(result["stderr"], encoding="utf-8")
        if result["returncode"]:
            _progress(experiment, "BLOCKED", offset - 1, total, f"{implementation} N={n} returned {result['returncode']}; evidence preserved")
            raise RuntimeError(f"F1_MEASUREMENT_FAILED_{implementation}_{n}")
        try: measurement = json.loads(result["stdout"])
        except json.JSONDecodeError as error: raise RuntimeError(f"F1_INVALID_JSON_{implementation}_{n}: {error}") from error
        _write(attempt / "measurement.json", measurement)
        if not _valid(attempt / "measurement.json", implementation, n):
            _progress(experiment, "BLOCKED", offset - 1, total, f"{implementation} N={n} failed declared correctness/sample contract")
            raise RuntimeError(f"F1_INVALID_MEASUREMENT_{implementation}_{n}")
        _progress(experiment, "MEASURE_CPU" if implementation == "C0" else "MEASURE_GPU", offset, total, f"completed {implementation} N={n}; global state {offset}/{total}")
    _progress(experiment, "COMPLETE", total, total, "all fresh classic measurements complete; run F/index1 consolidation analysis next")
    print(json.dumps({"status": "PASS_CLASSIC_MEASUREMENT", "experiment": str(experiment.relative_to(root)).replace("\\", "/"), "next": "run F/index1 analysis"}, ensure_ascii=False))
    return 0


if __name__ == "__main__": raise SystemExit(main())
