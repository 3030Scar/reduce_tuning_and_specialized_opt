from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .artifacts import register_artifact, sha256_file
from .config import deep_merge, load_config, write_resolved_manifest
from .environment import capture_static_environment
from .identity import content_id, experiment_id
from .nvbench import extract_measurements, load_jsonbin, run_nvbench
from .policy import CUB_DEFAULT_POLICY
from .storage import ResultsDatabase
from .telemetry import capture_telemetry
from .workload import workloads_from_config


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def execute_smoke(args: argparse.Namespace) -> int:
    project_root = args.project_root.resolve()
    workload_config = load_config(args.workload_config)
    sizes = [int(size) for size in args.sizes]
    workloads = workloads_from_config(workload_config, sizes)
    environment = capture_static_environment(project_root)
    implementation = {"name": "CUB DeviceReduce", "version": "pinned CCCL", "variant": "Default"}
    manifest: dict[str, Any] = {
        "schema_version": 1,
        "stage": "A_pilot/index1/P0",
        "semantics": {
            "operator": "SUM", "input": "FP32", "accumulator": "FP32",
            "output": "device scalar", "determinism": "run_to_run",
        },
        "workloads": [workload.as_dict() for workload in workloads],
        "implementation": implementation,
        "policy": CUB_DEFAULT_POLICY.as_dict(),
        "protocol": {"name": "smoke_cold_no_batch", "rounds": 1, "tolerance": "P1_PENDING"},
        "binary": str(args.benchmark.resolve()),
        "cccl_commit": environment["cccl_commit"].get("stdout"),
    }
    exp_id = experiment_id(manifest)
    experiment_dir = args.output_root.resolve() / "experiments" / exp_id
    attempt = 0
    if experiment_dir.exists():
        attempt = 1 + len(list(experiment_dir.parent.glob(f"{exp_id}_attempt_*")))
        suffix = datetime.now().strftime("%Y%m%dT%H%M%S")
        experiment_dir = experiment_dir.with_name(f"{exp_id}_attempt_{suffix}")
    raw_dir = experiment_dir / "raw"
    log_dir = experiment_dir / "logs"
    raw_dir.mkdir(parents=True)
    log_dir.mkdir(parents=True)
    manifest_path = experiment_dir / "manifest.json"
    write_resolved_manifest(manifest_path, manifest)
    (experiment_dir / "environment.json").write_text(
        json.dumps(environment, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    telemetry_pre = capture_telemetry()
    (raw_dir / "telemetry_pre.json").write_text(
        json.dumps(telemetry_pre, indent=2) + "\n", encoding="utf-8"
    )

    correctness_path = raw_dir / "correctness.json"
    correctness = subprocess.run(
        [str(args.correctness), *[str(size) for size in sizes]],
        capture_output=True, text=True, check=False,
    )
    correctness_path.write_text(correctness.stdout, encoding="utf-8")
    (log_dir / "correctness.stderr.txt").write_text(correctness.stderr, encoding="utf-8")

    jsonbin_path = raw_dir / "nvbench" / "cub_default_fp32_sum.jsonbin"
    nvbench_result = run_nvbench(args.benchmark, jsonbin_path, sizes)
    (log_dir / "nvbench.stdout.txt").write_text(nvbench_result.stdout, encoding="utf-8")
    (log_dir / "nvbench.stderr.txt").write_text(nvbench_result.stderr, encoding="utf-8")

    telemetry_post = capture_telemetry()
    (raw_dir / "telemetry_post.json").write_text(
        json.dumps(telemetry_post, indent=2) + "\n", encoding="utf-8"
    )

    parsed: list[dict[str, Any]] = []
    parse_error: str | None = None
    if nvbench_result.returncode == 0 and jsonbin_path.exists():
        try:
            parsed = extract_measurements(load_jsonbin(jsonbin_path))
        except Exception as error:  # evidence is preserved even on parser failure
            parse_error = f"{type(error).__name__}: {error}"

    correctness_report: dict[str, Any] = {}
    if correctness.returncode == 0:
        try:
            correctness_report = json.loads(correctness.stdout)
        except json.JSONDecodeError:
            pass
    correctness_by_n = {
        int(case["N"]): case.get("status", "UNKNOWN")
        for case in correctness_report.get("cases", [])
    }
    for row in parsed:
        row["correctness"] = correctness_by_n.get(row["N"], "UNKNOWN")
        row["telemetry_pre"] = telemetry_pre.get("values")
        row["telemetry_post"] = telemetry_post.get("values")
        row["raw_artifact"] = jsonbin_path.relative_to(project_root).as_posix()

    summary = {
        "experiment_id": exp_id,
        "experiment_dir": experiment_dir.relative_to(project_root).as_posix(),
        "status": "SUCCESS" if nvbench_result.returncode == 0 and correctness.returncode == 0 and parsed else "FAILED",
        "nvbench_returncode": nvbench_result.returncode,
        "correctness_returncode": correctness.returncode,
        "parse_error": parse_error,
        "measurements": parsed,
    }
    (experiment_dir / "smoke_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    db_path = args.output_root.resolve() / "results.sqlite"
    created_at = _utc_now()
    env_id = content_id("env", environment)
    impl_id = content_id("impl", implementation)
    run_id = content_id("run", {"experiment_id": exp_id, "round": 0, "attempt": attempt})
    with ResultsDatabase(db_path) as database:
        if not database.query(
            "SELECT 1 FROM experiments WHERE experiment_id = ?", (exp_id,)
        ):
            database.insert("experiments", {
                "experiment_id": exp_id, "stage": "A_pilot/index1/P0",
                "status": summary["status"], "manifest_path": str(manifest_path), "created_at": created_at,
            })
        database.insert("environments", {
            "environment_id": env_id, "experiment_id": exp_id, "fingerprint_json": environment,
        }, ignore=True)
        database.insert("implementations", {
            "implementation_id": impl_id, "name": implementation["name"],
            "version": implementation["version"], "spec_json": implementation,
        }, ignore=True)
        database.insert("policies", {
            "policy_id": CUB_DEFAULT_POLICY.id, "origin": CUB_DEFAULT_POLICY.origin,
            "requested_policy_json": {"name": "DEFAULT"}, "resolved_policy_json": None,
            "multi_tile_json": CUB_DEFAULT_POLICY.multi_tile.__dict__,
            "single_tile_json": CUB_DEFAULT_POLICY.single_tile.__dict__, "search_space_id": None,
        }, ignore=True)
        database.insert("runs", {
            "run_id": run_id, "experiment_id": exp_id, "round_index": 0,
            "attempt": attempt, "status": summary["status"], "started_at": created_at, "finished_at": _utc_now(),
        })
        for workload in workloads:
            database.insert("workloads", {
                "workload_id": workload.id, "n": workload.n, "datatype": workload.datatype,
                "operator": workload.operator, "spec_json": workload.as_dict(),
            }, ignore=True)
        for row in parsed:
            workload = next(item for item in workloads if item.n == row["N"])
            database.insert("measurements", {
                "measurement_id": content_id("measurement", {"run": run_id, "N": row["N"]}),
                "run_id": run_id, "workload_id": workload.id, "implementation_id": impl_id,
                "policy_id": CUB_DEFAULT_POLICY.id, "status": row["status"],
                "sample_count": row["sample_count"], "median_gpu_time_s": row["median_gpu_time_s"],
                "correctness_status": row["correctness"], "raw_samples_path": str(jsonbin_path),
                "raw_samples_sha256": sha256_file(jsonbin_path),
                "telemetry_pre_json": telemetry_pre, "telemetry_post_json": telemetry_post,
            })
        artifact_paths = sorted(path for path in experiment_dir.rglob("*") if path.is_file())
        for artifact_path in artifact_paths:
            artifact = register_artifact(artifact_path, artifact_path.suffix.lstrip(".") or "file", project_root)
            database.insert("artifacts", {
                "artifact_id": content_id("artifact", artifact), "experiment_id": exp_id, **artifact,
            })
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary["status"] == "SUCCESS" else 1


# --- environment-validity constants (decision_P1.md section 4, tightened in 4.1) ---
TEMP_LIMIT_C = 80.0
CLOCK_TOL_FRAC = 0.05
THROTTLE_ALLOWED = {"0x0000000000000000", "0x0000000000000004"}
# Per-cohort spec (P1 backfill, exp_94ece869bc76cf80):
#   A = pstate P0, SM 2610-2700 MHz (primary), memory 12001 MHz (secondary)
#   B = pstate P2, SM ~2017 MHz (primary; upward transients tolerated to +5% and above), memory 11001 MHz (secondary)
# A/B must NOT be mixed within one experiment (single cohort per run).
COHORT_SPECS: dict[str, dict[str, Any]] = {
    "A": {"pstate": "P0", "sm_min_mhz": 2610.0, "sm_max_mhz": 2700.0, "mem_mhz": 12001.0},
    "B": {"pstate": "P2", "sm_min_mhz": 2017.0, "sm_max_mhz": 2400.0, "mem_mhz": 11001.0},
}


def _f(value: Any, default: float = float("nan")) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _evaluate_env(values: dict[str, Any] | None, cohort: str) -> tuple[bool, list[str]]:
    """Return (valid, reasons) per decision_P1.md section 4.1 tightened rule.

    Rules: temp <= 80C; throttle in {0x0, 0x4}; pstate == cohort pstate;
    SM within cohort range +/-5% (primary); memory within +/-5% (secondary).
    """
    reasons: list[str] = []
    if not values:
        return False, ["telemetry_unavailable"]
    spec = COHORT_SPECS[cohort]
    temp = _f(values.get("temperature.gpu"))
    if temp == temp and temp > TEMP_LIMIT_C:
        reasons.append(f"temperature.gpu={temp} > {TEMP_LIMIT_C}")
    throttle = str(values.get("clocks_throttle_reasons.active", "")).strip()
    if throttle not in THROTTLE_ALLOWED:
        reasons.append(f"throttle_reason={throttle} not in {sorted(THROTTLE_ALLOWED)}")
    pstate = str(values.get("pstate", "")).strip()
    if pstate != spec["pstate"]:
        reasons.append(f"pstate={pstate or 'unreadable'} != cohort-{cohort} baseline {spec['pstate']}")
    sm = _f(values.get("clocks.current.sm"))
    lo = spec["sm_min_mhz"] * (1 - CLOCK_TOL_FRAC)
    hi = spec["sm_max_mhz"] * (1 + CLOCK_TOL_FRAC)
    if sm == sm and not (lo <= sm <= hi):
        reasons.append(f"sm_clock={sm}MHz outside cohort-{cohort} range [{lo:.0f}, {hi:.0f}] MHz")
    mem = _f(values.get("clocks.current.memory"))
    mem_lo = spec["mem_mhz"] * (1 - CLOCK_TOL_FRAC)
    mem_hi = spec["mem_mhz"] * (1 + CLOCK_TOL_FRAC)
    if mem == mem and not (mem_lo <= mem <= mem_hi):
        reasons.append(f"memory_clock={mem}MHz outside cohort-{cohort} range [{mem_lo:.0f}, {mem_hi:.0f}] MHz")
    return (len(reasons) == 0), reasons


def _wait_stable(max_wait_s: float = 120.0) -> tuple[str, list[dict[str, Any]]]:
    """3 consecutive 1s-spaced temperature readings within 2C => stable."""
    readings: list[dict[str, Any]] = []
    deadline = time.monotonic() + max_wait_s
    while time.monotonic() < deadline:
        snap = capture_telemetry()
        readings.append(snap)
        temps = []
        for snap2 in readings[-3:]:
            t = _f((snap2.get("values") or {}).get("temperature.gpu"))
            if t == t:
                temps.append(t)
        if len(temps) >= 3 and (max(temps) - min(temps)) <= 2.0:
            return "STABLE", readings
        time.sleep(1.0)
    return "UNSTABLE", readings


def _detect_cohort() -> tuple[str | None, str, list[str]]:
    """Auto-pinning: read the current pstate and pin the experiment to that cohort.

    Returns (cohort, pstate, why). cohort is None when the current pstate is
    neither P0 (cohort A) nor P2 (cohort B), in which case the caller must
    abort (or the user must pass an explicit --cohort).
    """
    stable, readings = _wait_stable()
    values = (readings[-1].get("values") if readings else None) or {}
    pstate = str(values.get("pstate", "")).strip()
    mapping = {"P0": "A", "P2": "B"}
    cohort = mapping.get(pstate)
    if cohort is None:
        return None, pstate, (
            f"auto-pinning failed: stable={stable}, pstate={pstate or 'unreadable'}; "
            "only P0 (cohort A) or P2 (cohort B) are declared in COHORT_SPECS; "
            "rerun when the GPU is in the desired pstate or pass an explicit --cohort"
        )
    return cohort, pstate, f"auto-pinned from first stable sample: stable={stable}, pstate={pstate}"


def _mean(xs: list[float]) -> float:
    return statistics.fmean(xs)


class _ClockSampler:
    """1 Hz pstate / SM / mem / temp sampler for in-work environment capture.

    Runs on a daemon thread concurrent with the benchmark. Readings are
    stored under a lock; the caller reads after the sampler stops.
    Purpose: capture the *actual working-state* clock trajectory (P8→P0/P2
    transition, SM jitter under load), not the idle-state P8 snapshot that
    `_detect_cohort` would sample on idle hardware.
    """

    def __init__(self, interval_s: float = 1.0):
        self.interval_s = interval_s
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._readings: list[dict[str, Any]] = []
        self._lock = threading.Lock()

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3.0)
            self._thread = None

    def _run(self) -> None:
        while not self._stop.is_set():
            snap = capture_telemetry()
            values = snap.get("values") or {}
            rec = {
                "ts": _utc_now(),
                "pstate": str(values.get("pstate", "")),
                "sm_mhz": _f(values.get("clocks.current.sm")),
                "mem_mhz": _f(values.get("clocks.current.memory")),
                "temp_c": _f(values.get("temperature.gpu")),
                "throttle": str(values.get("clocks_throttle_reasons.active", "")),
            }
            with self._lock:
                self._readings.append(rec)
            self._stop.wait(self.interval_s)

    def readings(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._readings)

    def summary(self) -> dict[str, Any]:
        rs = self.readings()
        if not rs:
            return {"samples": 0}
        def _nums(key: str) -> list[float]:
            return [r[key] for r in rs if r.get(key) == r.get(key)]
        def _agg(key: str) -> dict[str, Any]:
            xs = _nums(key)
            if not xs:
                return {"count": 0}
            return {"count": len(xs), "min": min(xs), "max": max(xs),
                    "median": statistics.median(xs), "mean": statistics.fmean(xs)}
        pstate_counts: dict[str, int] = {}
        for r in rs:
            p = r.get("pstate", "")
            pstate_counts[p] = pstate_counts.get(p, 0) + 1
        return {
            "samples": len(rs),
            "first_ts": rs[0].get("ts"), "last_ts": rs[-1].get("ts"),
            "sm_mhz": _agg("sm_mhz"),
            "mem_mhz": _agg("mem_mhz"),
            "temp_c": _agg("temp_c"),
            "pstate_counts": pstate_counts,
            "dominant_pstate": max(pstate_counts, key=pstate_counts.get, default=None),
        }


def _run_correctness(correctness: Path, size: int) -> dict[str, Any]:
    proc = subprocess.run([str(correctness), str(size)], capture_output=True, text=True, check=False)
    report: dict[str, Any] = {"returncode": proc.returncode}
    if proc.returncode == 0:
        try:
            report["report"] = json.loads(proc.stdout)
        except json.JSONDecodeError:
            report["stdout_raw"] = proc.stdout
    report["stderr"] = proc.stderr
    return report


def _run_nvbench_round(
    tag: str,
    sizes: list[int],
    benchmark: Path,
    raw_dir: Path,
    log_dir: Path,
    project_root: Path,
    cohort: str,
    gate_mode: str = "warn",
    variant_id: str | None = None,
    variant_axes: dict[str, int] | None = None,
) -> tuple[dict[str, Any], dict[int, dict[str, Any]]]:
    """One independent NVBench process (stability gate + telemetry + run + parse).

    gate_mode="warn" (default, P1-consistent): the env gate is advisory —
    reasons are recorded in <tag>_env_reasons.json and the benchmark always
    runs, because on persistence-mode=N/A mobile GPUs pstate P0/P2 only
    appears under load, so a pre-load snapshot (idle P8) cannot validate.
    gate_mode="fail": invalid env blocks the round (evidence still preserved).
    A concurrent 1 Hz sampler records the in-work clock trajectory either way;
    its in-work evaluation (dominant pstate + SM range) is the authoritative
    cohort check for this round.

    ``variant_id`` / ``variant_axes`` narrow the benchmark grid to a single
    policy configuration (P2-4 Stage A tuning); ``variant_id`` is included in
    the jsonbin tag so per-variant artifacts are unambiguous on disk.
    """
    stable, readings = _wait_stable()
    (raw_dir / f"{tag}_stability.json").write_text(
        json.dumps({"stable": stable, "readings": readings}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    valid, reasons = _evaluate_env((readings[-1].get("values") if readings else None), cohort)
    telemetry_pre = capture_telemetry()
    (raw_dir / f"{tag}_telemetry_pre.json").write_text(
        json.dumps(telemetry_pre, indent=2) + "\n", encoding="utf-8")

    bench_tag = f"{variant_id}_{tag}" if variant_id else tag
    jsonbin_path = raw_dir / "nvbench" / f"{bench_tag}_fp32_sum.jsonbin"
    jsonbin_path.parent.mkdir(parents=True, exist_ok=True)
    started = _utc_now()
    sampler = _ClockSampler(interval_s=1.0)
    sampler.start()
    nv = run_nvbench(benchmark, jsonbin_path, sizes, variant_axes=variant_axes)
    sampler.stop()
    in_work = sampler.summary()
    (raw_dir / f"{tag}_in_work_telemetry.json").write_text(
        json.dumps({"summary": in_work, "readings": sampler.readings()},
                   ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    # In-work authoritative check: dominant pstate + SM range during the run.
    dominant = in_work.get("dominant_pstate", "")
    sm = in_work.get("sm_mhz", {})
    cspec = COHORT_SPECS[cohort]
    in_work_ok_in = bool(sm.get("max")) and (
        cspec["pstate"] == dominant
        and sm["max"] <= cspec["sm_max_mhz"] * (1 + CLOCK_TOL_FRAC)
        and sm["min"] >= cspec["sm_min_mhz"] * (1 - CLOCK_TOL_FRAC)
    )
    env_in_work: dict[str, Any] = {
        "dominant_pstate": dominant,
        "sm_min_ghz": sm.get("min"), "sm_max_ghz": sm.get("max"),
        "mem_mhz_median": in_work.get("mem_mhz", {}).get("median"),
        "in_work_ok": in_work_ok_in,
    }
    blocked = (gate_mode == "fail") and not (valid and in_work_ok_in)
    if blocked:
        nv = subprocess.CompletedProcess(args=["env_blocked"], returncode=999,
                                         stdout="", stderr="env_invalid_and_gate_mode=fail")
    (log_dir / f"{tag}.stdout.txt").write_text(nv.stdout, encoding="utf-8")
    (log_dir / f"{tag}.stderr.txt").write_text(nv.stderr, encoding="utf-8")
    telemetry_post = capture_telemetry()
    (raw_dir / f"{tag}_telemetry_post.json").write_text(
        json.dumps(telemetry_post, indent=2) + "\n", encoding="utf-8")

    reasons_path = raw_dir / f"{tag}_env_reasons.json"
    reasons_path.write_text(
        json.dumps(
            {"cohort": cohort, "gate_mode": gate_mode,
             "pre_check": {"env_valid": valid, "reasons": reasons, "source": "idle snapshot"},
             "in_work": env_in_work,
             "round_blocked": blocked,
             "decision_ref": "decision_P2.md: in-work evaluation is authoritative (P1-consistent)"},
            ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    meta: dict[str, Any] = {
        "tag": tag, "cohort": cohort, "gate_mode": gate_mode,
        "env_valid": valid, "env_invalid_reasons": reasons,
        "env_in_work": env_in_work, "round_blocked": blocked,
        "stable": stable, "nvbench_returncode": nv.returncode,
        "started_at": started, "finished_at": _utc_now(),
        "raw_artifact": jsonbin_path.relative_to(project_root).as_posix(),
    }
    by_n: dict[int, dict[str, Any]] = {}
    if nv.returncode == 0 and jsonbin_path.exists():
        try:
            for m in extract_measurements(load_jsonbin(jsonbin_path)):
                by_n[int(m["N"])] = m
        except Exception as error:  # evidence preserved even on parser failure
            meta["parse_error"] = f"{type(error).__name__}: {error}"
    return meta, by_n


def execute_p1(args: argparse.Namespace) -> int:
    project_root = args.project_root.resolve()
    workload_config = load_config(args.workload_config)
    sizes = [int(s) for s in args.sizes]
    workloads = workloads_from_config(workload_config, sizes)
    rounds = int(args.rounds)
    probe_sizes = [int(s) for s in (args.probe_sizes or [])]
    bench_path = Path(args.benchmark)

    # --- cohort selection (explicit --cohort or auto-pinned from first stable sample) ---
    if args.cohort:
        cohort = args.cohort.upper()
        if cohort not in COHORT_SPECS:
            print(f"error: --cohort must be one of {list(COHORT_SPECS.keys())}, got '{cohort}'", file=sys.stderr)
            return 4
        cohort_source = "explicit"
    else:
        cohort, _pstate, _why = _detect_cohort()
        if cohort is None:
            # GPU at idle P8 is expected on persistence_mode=N/A laptops; the
            # P0/P2 pstate only appears under load. Ask the user to declare.
            print(
                f"warning: {_why}\n"
                "hint: on this hardware pstate transitions to P0/P2 only during load; "
                "pass --cohort A (P0) or --cohort B (P2) to match the regime you intend to profile. "
                "The in-work 1Hz sampler will capture the actual clocks during the benchmark.",
                file=sys.stderr)
            # Auto-derive from the *dominant in-work* pstate is not available pre-run,
            # so we fall back to asking. For P2-3 profiling we target B (P2) on 5060.
            print("error: cannot auto-pin cohort; pass --cohort A or --cohort B explicitly", file=sys.stderr)
            return 4
        cohort_source = "auto"
    print(f"cohort={cohort} (source={cohort_source}; spec={COHORT_SPECS[cohort]}) gate_mode={args.gate_mode}", file=sys.stderr)

    environment = capture_static_environment(project_root)
    implementation = {"name": "CUB DeviceReduce", "version": "pinned CCCL", "variant": "Default"}
    manifest: dict[str, Any] = {
        "schema_version": 1,
        "stage": "A_pilot/index1/P1",
        "semantics": {"operator": "SUM", "input": "FP32", "accumulator": "FP32",
                      "output": "device scalar", "determinism": "run_to_run"},
        "workloads": [workload.as_dict() for workload in workloads],
        "probe_workloads": [workloads_from_config(workload_config, [p])[0].as_dict() for p in probe_sizes],
        "implementation": implementation,
        "policy": CUB_DEFAULT_POLICY.as_dict(),
        "protocol": {
            "name": "p1_noise_cold_independent_rounds",
            "independent_rounds": rounds,
            "independent_round_definition": "fresh NVBench process per round covering all 4 frozen sizes",
            "cli": ["--jsonbin", "<tag>_cub_default_fp32_sum.jsonbin", "--axis", f"N=[{','.join(str(s) for s in sizes)}]"],
            "sample_stopping": "NVBench default (matches P0 verified evidence; >=100/round)",
            "preconditioning": "round_gap>=5s + 3x1s temp stabilization (<=2C), see decision_P1.md section 4",
            "randomized_order": False,
            "cohort": cohort,
            "cohort_source": cohort_source,
            "cohort_spec": COHORT_SPECS[cohort],
            "gate_mode": args.gate_mode,
            "gate_semantics": "in-work 1Hz sampler is the authoritative clock check; "
                              "pre-load (idle) snapshot is recorded for evidence; "
                              "warn mode never blocks (P1-consistent per decision_P2.md)"
        },
        "binary": str(bench_path.resolve()),
        "cccl_commit": environment["cccl_commit"].get("stdout"),
    }
    exp_id = experiment_id(manifest)
    experiment_dir = args.output_root.resolve() / "experiments" / exp_id
    if experiment_dir.exists():
        experiment_dir = experiment_dir.with_name(
            f"{exp_id}_attempt_{datetime.now().strftime('%Y%m%dT%H%M%S')}")
    raw_dir = experiment_dir / "raw"
    log_dir = experiment_dir / "logs"
    raw_dir.mkdir(parents=True)
    log_dir.mkdir(parents=True)
    write_resolved_manifest(experiment_dir / "manifest.json", manifest)
    (experiment_dir / "environment.json").write_text(
        json.dumps(environment, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # ---------- Main matrix: rounds x sizes (independent NVBench processes) ----------
    all_rows: list[dict[str, Any]] = []
    blocked_round: int | None = None
    for r in range(rounds):
        if r > 0:
            time.sleep(5.0)
        tag = f"round_{r:02d}"
        meta, by_n = _run_nvbench_round(tag, sizes, bench_path, raw_dir, log_dir, project_root, cohort, gate_mode=args.gate_mode)
        if meta["nvbench_returncode"] != 0:
            # decision section 8: preserve evidence, retry once, then BLOCKED
            (log_dir / f"{tag}_retry_note.txt").write_text(
                f"first attempt rc={meta['nvbench_returncode']}; retrying once\n", encoding="utf-8")
            time.sleep(5.0)
            tag_retry = f"round_{r:02d}_retry1"
            meta, by_n = _run_nvbench_round(tag_retry, sizes, bench_path, raw_dir, log_dir, project_root, cohort, gate_mode=args.gate_mode)
        if meta["nvbench_returncode"] != 0:
            blocked_round = r
            (experiment_dir / "p1_blocked.json").write_text(
                json.dumps({"blocked_at_round": r, "reason": "nvbench_returncode",
                            "meta": meta,
                            "decision_ref": "decision_P1.md section 8 + AGENTS rule 10"},
                           ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            break

        for size in sizes:
            m = by_n.get(size, {})
            row: dict[str, Any] = {
                "N": size, "round": r,
                "env_valid": meta["env_valid"], "env_invalid_reasons": meta["env_invalid_reasons"],
                "stable": meta["stable"], "nvbench_returncode": meta["nvbench_returncode"],
                "started_at": meta["started_at"], "finished_at": meta["finished_at"],
            }
            if m:
                row.update({k: m.get(k) for k in
                            ("median_gpu_time_s", "mean_gpu_time_s", "sample_count", "status")})
                row["raw_artifact"] = meta["raw_artifact"]
            else:
                row["parse_error"] = meta.get("parse_error", "no_matching_N")
            all_rows.append(row)

    # ---------- Correctness envelope (once per distinct size; N-specific) ----------
    correctness_by_n: dict[int, dict[str, Any]] = {}
    distinct_sizes = sorted(set(sizes + probe_sizes))
    for size in distinct_sizes:
        (raw_dir / "correctness").mkdir(parents=True, exist_ok=True)
        report = _run_correctness(args.correctness, size)
        (raw_dir / "correctness" / f"correctness_round_00_N{size}.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        case = None
        if "report" in report and report["report"].get("cases"):
            case = next((c for c in report["report"]["cases"] if int(c["N"]) == size), None)
        if case:
            for key in ("N", "reference", "observed", "abs_error", "rel_error",
                        "atol", "rtol", "pass", "status"):
                if key in case:
                    case[key] = case[key]
            correctness_by_n[size] = case
        else:
            correctness_by_n[size] = {"N": size, "status": "UNKNOWN"}
        correct = _f(correctness_by_n[size].get("rel_error"))
        pass_rt_ok = correct == correct and correct < 1.0e-4 * 0.5
        correctness_by_n[size]["meets_rt_50pct"] = bool(pass_rt_ok)

    for row in all_rows:
        case = correctness_by_n.get(row["N"])
        if case:
            row["correctness"] = case

    # ---------- Probe (additional tiny-N workloads, optional) ----------
    probe_results: list[dict[str, Any]] = []
    probe_artifacts: list[str] = []
    for psize in probe_sizes:
        time.sleep(5.0)
        tag = f"probe_N{psize}"
        meta, by_n = _run_nvbench_round(tag, [psize], bench_path, raw_dir, log_dir, project_root, cohort)
        m = by_n.get(psize, {})
        probe_results.append({
            "N": psize,
            "nvbench_returncode": meta["nvbench_returncode"],
            "env_valid": meta["env_valid"], "stable": meta["stable"],
            **({k: m.get(k) for k in
                ("median_gpu_time_s", "mean_gpu_time_s", "sample_count", "status")} if m else {}),
            "correctness": correctness_by_n.get(psize),
        })
        if meta.get("raw_artifact"):
            probe_artifacts.append(meta["raw_artifact"])

    # ---------- Drift check per N (derived; decision section 5.2) ----------
    drift_notes: list[dict[str, Any]] = []
    for size in sizes:
        rows = [r for r in all_rows if r["N"] == size and r.get("median_gpu_time_s")]
        seq = [r["median_gpu_time_s"] for r in rows]
        trend = "INSUFFICIENT"
        if len(seq) >= 3:
            diffs = [seq[i + 1] - seq[i] for i in range(len(seq) - 1)]
            if all(d == 0 for d in diffs):
                trend = "CONSTANT"
            elif all(d > 0 for d in diffs):
                trend = "INCREASING_DRIFT"
            elif all(d < 0 for d in diffs):
                trend = "DECREASING_DRIFT"
            else:
                trend = "NOISY"
        drift_notes.append({"N": size, "trend": trend, "median_sequence_s": seq,
                            "derived": True})

    # ---------- Noise band (derived; AGENTS rule 8, decision section 5.3) ----------
    derived = []
    for size in sizes:
        rows = [r for r in all_rows if r["N"] == size and r.get("median_gpu_time_s") is not None]
        medians = [r["median_gpu_time_s"] for r in rows]
        means = [r["mean_gpu_time_s"] for r in rows if r.get("mean_gpu_time_s") is not None]
        if len(medians) >= 2:
            mean_m = _mean(medians)
            stdev = statistics.stdev(medians)
            within_rel = [abs(mm - mo) / ((mm + mo) / 2) for mm, mo in zip(means, medians)]
            within_max = max(within_rel) if within_rel else 0.0
            cross_2s = (4 * stdev) / mean_m
            cross_rels = (max(medians) - min(medians)) / mean_m
            derived.append({
                "N": size, "valid_rounds": len(medians),
                "median_of_medians_s": statistics.median(medians),
                "mean_s": mean_m, "std_s": stdev,
                "within_round_rel_delta_max": within_max,
                "cross_round_2std_frac": cross_2s,
                "cross_round_rel_range": cross_rels,
                "p2_regression_band_guard": max(cross_2s, cross_rels, within_max),
                "derived": True,
            })
        else:
            derived.append({"N": size, "valid_rounds": len(medians), "derived": True,
                            "note": "insufficient valid rounds (<2)"})

    # ---------- Correctness tolerance verdict ----------
    max_rel = max((c["rel_error"] for c in correctness_by_n.values()
                   if isinstance(c.get("rel_error"), (int, float))), default=None)
    tolerance_verdict = {
        "baseline": {"atol": 1.0e-3, "rtol": 1.0e-4,
                     "source": "src/common/benchmark_common.cuh#evaluate_correctness"},
        "max_rel_error": max_rel,
        "rule": "keep if max_rel < rtol*0.5 else new_rtol = min(max_rel*2, 1e-3)",
        "keep_baseline": (max_rel is not None and max_rel < 1.0e-4 * 0.5),
    }
    if not tolerance_verdict["keep_baseline"]:
        tolerance_verdict["proposed_rtol"] = min((max_rel or 0.0) * 2.0, 1.0e-3)

    all_rows_succeeded = (not all_rows) or all(r.get("nvbench_returncode") == 0 for r in all_rows)
    status = "SUCCESS" if (blocked_round is None and all_rows_succeeded) else "PARTIAL"
    summary = {
        "experiment_id": exp_id,
        "experiment_dir": experiment_dir.relative_to(project_root).as_posix(),
        "status": status,
        "blocked_round": blocked_round,
        "cohort": cohort,
        "cohort_source": cohort_source,
        "cohort_spec": COHORT_SPECS[cohort],
        "rounds_requested": rounds,
        "sizes": sizes,
        "probe_sizes": probe_sizes,
        "correctness_by_n": correctness_by_n,
        "tolerance_verdict": tolerance_verdict,
        "probe_results": probe_results,
        "probe_artifacts": probe_artifacts,
        "drift_notes": drift_notes,
        "measurements": all_rows,
        "noise_band": derived,
    }
    (experiment_dir / "p1_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if status == "SUCCESS" else 3




def _load_variants(path: Path) -> list[dict[str, Any]]:
    cfg = load_config(path)
    variants = cfg.get("variants")
    if not isinstance(variants, list) or not variants:
        raise ValueError(f"{path}: 'variants' must be a non-empty list")
    parsed: list[dict[str, Any]] = []
    for i, v in enumerate(variants):
        if not isinstance(v, dict):
            raise ValueError(f"{path}: variant {i} is not a mapping")
        t, i_t, vec = int(v["tpb"]), int(v["ipt"]), int(v["vec"])
        parsed.append({
            "tpb": t, "ipt": i_t, "vec": vec,
            "algorithm": str(v.get("algorithm", "WARP_REDUCTIONS")),
            "load": str(v.get("load", "LOAD_DEFAULT")),
            "multi_eq_single": bool(v.get("multi_eq_single", True)),
            "id": f"v{len(parsed):02d}_tpb{t}_ipt{i_t}_vec{vec}",
        })
    return parsed


def _renumber_ids(variants: list[dict[str, Any]], full: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Reassign ``id`` so each variant keeps its frozen full-set index (v00..v49).

    ``variants`` may be a slice of ``full``; the position of each element in
    ``full`` is recovered via the frozen axes (tpb/ipt/vec) and its ID rebuilt
    to ``v{full-index:02d}_tpb{T}_ipt{I}_vec{V}``. Order within the slice is
    preserved.
    """
    def key(v):
        return (v.get("tpb"), v.get("ipt"), v.get("vec"))
    index = {}
    for i, v in enumerate(full):
        index.setdefault(key(v), i)
    out = []
    for v in variants:
        k = key(v)
        idx = index.get(k)
        if idx is None:
            idx = len(out)  # fallback: positional
        new = dict(v)
        new["id"] = f"v{idx:02d}_tpb{v['tpb']}_ipt{v['ipt']}_vec{v['vec']}"
        out.append(new)
    return out


def _load_p1_baseline(project_root: Path, baseline_exp: str) -> dict[int, float]:
    """Return {N: median_gpu_time_s} from the P1 baseline experiment (CUB Default, per-cohort median)."""
    if not baseline_exp:
        return {}
    candidates = [
        project_root / "results" / "experiments" / baseline_exp / "p1_summary.json",
    ]
    if not baseline_exp.startswith("exp_"):
        candidates = [
            project_root / "results" / "experiments" / f"exp_{baseline_exp}" / "p1_summary.json",
            project_root / "results" / "experiments" / baseline_exp / "p1_summary.json",
        ]
    data = None
    for path in candidates:
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8-sig"))
            except (json.JSONDecodeError, OSError):
                data = None
            break
    if data is None:
        return {}
    per_n: dict[int, list[float]] = {}
    for row in data.get("measurements", []):
        n = int(row.get("N", 0))
        med = row.get("median_gpu_time_s")
        if n and med is not None:
            per_n.setdefault(n, []).append(float(med))
    return {n: statistics.median(vals) for n, vals in per_n.items() if vals}


def _geometric_mean(xs: list[float]) -> float | None:
    if not xs or any(x <= 0 for x in xs):
        return None
    log = math.log
    return math.exp(sum(log(x) for x in xs) / len(xs))


def execute_p2(args: argparse.Namespace) -> int:
    """P2-4: 50-variant × N-size tuning sweep over the Stage A subset.

    One independent NVBench process per variant; resumable from
    <exp_dir>/p2_tuning_50.json. Each failed cell is retried once per the
    decision section 7 stop rule; further failure is recorded as MISSING
    (not silently dropped).
    """
    project_root = Path(args.project_root).resolve()
    out_root = Path(args.output_root).resolve()
    bench = Path(args.benchmark).resolve()

    # Load P2 protocol (+ optional base for inheritance), then apply overrides.
    protocol: dict[str, Any] = {}
    if args.protocol:
        protocol = load_config(Path(args.protocol))
        base = Path(args.inherit_base) if args.inherit_base else None
        if base is not None and base.exists():
            protocol = deep_merge(load_config(base), protocol)
    sizes_override = args.sizes if args.sizes else protocol.get("sizes")
    sizes = [int(s) for s in (sizes_override or [4096, 65536, 262144, 268435456])]
    expected_variant_count = int(
        args.variants_count if args.variants_count is not None
        else (protocol.get("variant_count") or 50)
    )
    range_str = getattr(args, "variants_range", None)
    full = _load_variants(Path(args.variants_config))  # ids v00..v49 from the full set
    variants = full
    if range_str:
        parts = [p.strip() for p in range_str.split("-")]
        if len(parts) != 2 or not all(p.isdigit() for p in parts):
            print(f"error: --variants-range expects 'START-END' (1-based inclusive), got {range_str!r}",
                  file=sys.stderr)
            return 70
        a, b = int(parts[0]), int(parts[1])
        if not (1 <= a <= b <= len(full)):
            print(f"error: --variants-range [{a},{b}] out of bounds for {len(full)}-variant set",
                  file=sys.stderr)
            return 70
        variants = full[a - 1:b]
        variants = _renumber_ids(variants, full)
        print(f"note: --variants-range [{a},{b}] selected {len(variants)} of {len(full)}; "
              f"ids renumbered to frozen indices {variants[0]['id']}..{variants[-1]['id']}",
              file=sys.stderr)

    if expected_variant_count and len(full) != expected_variant_count:
        print(
            f"warning: p2_variants.yaml has {len(full)} variants, decision "
            f"declares {expected_variant_count}; continuing with the file as the "
            "authoritative frozen set", file=sys.stderr)
    max_variants = getattr(args, "max_variants", None)
    if max_variants is not None and max_variants > 0 and len(variants) > max_variants:
        variants = variants[:max_variants]
        print(f"note: --max-variants={max_variants} slicing to first {len(variants)} (smoke/dev only)",
              file=sys.stderr)

    cohort = (args.cohort or "").upper()
    if not cohort:
        cohort, _pstate, _why = _detect_cohort()
        if cohort is None:
            print(f"error: cannot auto-pin cohort; pass --cohort A or --cohort B explicitly. {_why}", file=sys.stderr)
            return 4
    elif cohort not in COHORT_SPECS:
        print(f"error: --cohort must be one of {list(COHORT_SPECS.keys())}, got '{cohort}'", file=sys.stderr)
        return 4

    environment = capture_static_environment(project_root)
    baseline_medians = _load_p1_baseline(project_root, args.baseline_exp or str(protocol.get("baseline_ref", "")))
    baseline_ref_id = (args.baseline_exp or str(protocol.get("baseline_ref", ""))).lstrip("exp_") if (args.baseline_exp or protocol.get("baseline_ref")) else ""

    manifest: dict[str, Any] = {
        "schema_version": 1,
        "stage": "A_pilot/index1/P2",
        "subtask": "P2-4",
        "semantics": {
            "operator": "SUM", "input": "FP32", "accumulator": "FP32",
            "output": "device scalar", "determinism": "run_to_run",
        },
        "workload_sizes": sizes,
        "variant_count": len(variants),
        "variant_grid": {"TPB": sorted({v["tpb"] for v in variants}),
                          "IPT": sorted({v["ipt"] for v in variants}),
                          "VEC": sorted({v["vec"] for v in variants}),
                          "algorithm": sorted({v["algorithm"] for v in variants}),
                          "load": sorted({v["load"] for v in variants})},
        "variants": variants,
        "cohort": cohort,
        "cohort_spec": COHORT_SPECS[cohort],
        "gate_mode": args.gate_mode,
        "stability_rule": "3 consecutive 1s interval samples with temperature.gpu |delta| <= 2C",
        "baseline": {
            "experiment_id": f"exp_{baseline_ref_id}" if baseline_ref_id else None,
            "reference_note": "P1 CUB Default (cohort P2/B per p1_summary.json exp_94ece869bc76cf80) per-N medians",
            "per_n_median_gpu_time_s": {str(k): v for k, v in sorted(baseline_medians.items())},
        },
        "stop_rules": [
            "rc!=0: retry once; if still fail record MISSING (do not skip silently)",
            "env_invalid: retry once; if still fail record INVALID_ENV, keep evidence",
            "INVALID rate > 50% globally: halt P2, run P1-level diagnostics",
            "GPU hardware anomaly: halt, preserve evidence",
        ],
        "decision_ref": "experiments/A_pilot/index1/decision_P2.md section 5.2, 9.3, 9.4, 9.5",
        "binary": str(bench),
        "runner": f"{Path(sys.argv[0]).resolve() if sys.argv and sys.argv[0] else ''}/reduce_harness/cli.py p2",
        "cccl_commit": (environment.get("cccl_commit") or {}).get("stdout"),
    }
    exp_id = experiment_id(manifest)
    experiment_dir = out_root / "experiments" / exp_id
    if experiment_dir.exists():
        experiment_dir = experiment_dir.with_name(
            f"{exp_id}_attempt_{datetime.now().strftime('%Y%m%dT%H%M%S')}")
        print(f"warning: {experiment_dir} already exists; creating new attempt dir under the same base", file=sys.stderr)
    raw_dir = experiment_dir / "raw"
    log_dir = experiment_dir / "logs"
    raw_dir.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)
    write_resolved_manifest(experiment_dir / "manifest.json", manifest)
    (experiment_dir / "environment.json").write_text(
        json.dumps(environment, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    tuning_path = experiment_dir / "p2_tuning_50.json"
    existing: dict[str, Any] = {}
    if tuning_path.exists():
        try:
            raw = json.loads(tuning_path.read_text(encoding="utf-8-sig"))
            if isinstance(raw, dict):
                existing = raw
        except (json.JSONDecodeError, OSError):
            existing = {}
    completed = existing.get("completed") or {}

    def persist_tuning() -> None:
        tuning_path.write_text(
            json.dumps({
                "protocol": {
                    "name": "p2_tuning_v1",
                    "sizes": sizes,
                    "variant_count": len(variants),
                    "cohort": cohort,
                    "gate_mode": args.gate_mode,
                    "baseline_ref": f"exp_{baseline_ref_id}" if baseline_ref_id else None,
                    "resume": "completed variant×N combos are loaded from this file on rerun and skipped",
                },
                "completed": completed,
                "missing": existing.get("missing", []),
                "invalid_env": existing.get("invalid_env", []),
            }, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8")

    invalid_env = existing.get("invalid_env", [])
    missing = existing.get("missing", [])

    # --- Variant loop: each cell is one NVBench invocation, resumable by (variant_id, N) ---
    for variant in variants:
        for size in sizes:
            key = f"{variant['id']}_N{size}"
            if key in completed:
                continue
            tag = "p2_4"
            variant_axes = {"TPB": variant["tpb"], "IPT": variant["ipt"], "VEC": variant["vec"]}
            meta, by_n = _run_nvbench_round(
                tag, [size], bench, raw_dir, log_dir, project_root, cohort,
                gate_mode=args.gate_mode, variant_id=variant["id"], variant_axes=variant_axes)
            measurement = by_n.get(size)
            if meta["nvbench_returncode"] == 0 and measurement is None:
                meta["nvbench_returncode"] = 42  # parser-level: rc=0 but no N in output
            first_ok = (
                meta["nvbench_returncode"] == 0
                and measurement is not None
                and measurement.get("median_gpu_time_s") is not None
            )
            if not first_ok and meta["nvbench_returncode"] != 0:
                # decision section 7: retry once; preserve the first-attempt log
                retry_tag = f"{tag}_retry1"
                time.sleep(5.0)
                meta_retry, by_n_retry = _run_nvbench_round(
                    retry_tag, [size], bench, raw_dir, log_dir, project_root, cohort,
                    gate_mode=args.gate_mode, variant_id=variant["id"], variant_axes=variant_axes)
                measurement = by_n_retry.get(size) or measurement
                if meta_retry["nvbench_returncode"] == 0:
                    meta = meta_retry
            if meta["nvbench_returncode"] == 0 and measurement and measurement.get("median_gpu_time_s") is not None:
                baseline = baseline_medians.get(size)
                speedup = (baseline / measurement["median_gpu_time_s"]) if baseline else None
                computed = {
                    "variant": variant, "N": size,
                    "median_gpu_time_s": measurement["median_gpu_time_s"],
                    "mean_gpu_time_s": measurement.get("mean_gpu_time_s"),
                    "sample_count": measurement.get("sample_count"),
                    "nvbench_status": measurement.get("status"),
                    "baseline_median_s": baseline,
                    "speedup_vs_default": speedup,
                    "raw_artifact_raw": meta.get("raw_artifact"),
                    "env_valid": meta.get("env_valid"),
                    "env_invalid_reasons": meta.get("env_invalid_reasons"),
                    "env_in_work": meta.get("env_in_work"),
                    "round_blocked": meta.get("round_blocked", False),
                    "started_at": meta.get("started_at"), "finished_at": meta.get("finished_at"),
                    "nvbench_returncode": meta.get("nvbench_returncode"),
                }
                completed[key] = computed
                print(f"[ok] {key}: median={measurement['median_gpu_time_s']:.3e}s "
                      f"speedup={speedup if speedup is None else f"{speedup:.3f}"}x", flush=True)
            else:
                if meta.get("round_blocked"):
                    record = {
                        "key": key, "variant": variant, "N": size,
                        "reason": "INVALID_ENV",
                        "nvbench_returncode": meta.get("nvbench_returncode"),
                        "env_invalid_reasons": meta.get("env_invalid_reasons"),
                        "raw_artifact_raw": meta.get("raw_artifact"),
                        "started_at": meta.get("started_at"), "finished_at": meta.get("finished_at"),
                    }
                    if record not in invalid_env:
                        invalid_env.append(record)
                    status = "INVALID_ENV"
                else:
                    record = {
                        "key": key, "variant": variant, "N": size,
                        "nvbench_returncode": meta.get("nvbench_returncode"),
                        "env_reasons": meta.get("env_invalid_reasons"),
                        "parse_error": meta.get("parse_error"),
                        "raw_artifact_raw": meta.get("raw_artifact"),
                        "started_at": meta.get("started_at"), "finished_at": meta.get("finished_at"),
                    }
                    if record not in missing:
                        missing.append(record)
                    status = "MISSING"
                print(f"[{status}] {key}: rc={meta.get('nvbench_returncode')} "
                      f"reasons={meta.get('env_invalid_reasons') or meta.get('parse_error') or 'no_matching_N'}",
                      flush=True)
            persist_tuning()

    # --- Ranking + geometric-mean speedup across all N (decision 5.2 / 6 artifacts) ---
    ranking: list[dict[str, Any]] = []
    per_n_rankings: dict[int, list[dict[str, Any]]] = {s: [] for s in sorted(sizes)}
    for key, row in completed.items():
        v = row.get("variant") or {}
        n = int(row.get("N", 0))
        baseline = row.get("baseline_median_s")
        speed = row.get("speedup_vs_default")
        entry = {
            "variant_id": v.get("id"), "tpb": v.get("tpb"), "ipt": v.get("ipt"), "vec": v.get("vec"),
            "N": n,
            "median_gpu_time_s": row.get("median_gpu_time_s"),
            "baseline_median_s": baseline,
            "speedup_vs_default": speed,
            "sample_count": row.get("sample_count"),
            "nvbench_status": row.get("nvbench_status"),
        }
        if n in per_n_rankings:
            per_n_rankings[n].append(entry)
        ranking.append(entry)
    for n_rows in per_n_rankings.values():
        n_rows.sort(key=lambda r: (r["median_gpu_time_s"] is None, r["median_gpu_time_s"]))
    for entry in ranking:
        baseline = entry["baseline_median_s"]
        if baseline and entry["median_gpu_time_s"]:
            entry["speedup_vs_default"] = baseline / entry["median_gpu_time_s"]
    per_variant = {}
    for entry in ranking:
        vid = entry.get("variant_id")
        if vid not in per_variant:
            per_variant[vid] = {
                "variant_id": vid, "tpb": entry.get("tpb"), "ipt": entry.get("ipt"), "vec": entry.get("vec"),
                "speedups": {},
            }
        if entry.get("speedup_vs_default") is not None:
            per_variant[vid]["speedups"][str(entry["N"])] = entry["speedup_vs_default"]
    ranking_by_gm = []
    for vid, v in per_variant.items():
        speedups = list(v["speedups"].values())
        gm = _geometric_mean(speedups) if speedups else None
        ranking_by_gm.append({
            "variant_id": vid, **{k: v.get(k) for k in ("tpb", "ipt", "vec")},
            "per_n_speedups": v["speedups"], "geometric_mean_speedup": gm,
            "valid_n": len(speedups), "total_n": len(sizes),
            "rank_basis": "geometric mean of per-N speedups (only valid N count toward GM)"
                          if len(speedups) >= max(len(sizes), 1) else
                          "geometric mean; missing/incomplete N excluded (see per_n_speedups)",
        })
    ranking_by_gm.sort(key=lambda r: (r["geometric_mean_speedup"] is None, -(r["geometric_mean_speedup"] or 0)))

    # --- Boundary check (decision 5.2 artifact) ---
    # Use the *full* frozen grid for min/max so batch runs report the true
    # search-space boundary (decision §3.1: TPB={128,256,512,768,1024},
    # IPT={7,12,16,20,24}, VEC={2,4}) even when this invocation covers only
    # a slice of the 50 variants.
    grid = {
        "TPB": sorted({v["tpb"] for v in full}),
        "IPT": sorted({v["ipt"] for v in full}),
        "VEC": sorted({v["vec"] for v in full}),
    }
    grid_min = {axis: vals[0] for axis, vals in grid.items()}
    grid_max = {axis: vals[-1] for axis, vals in grid.items()}
    on_boundary: list[dict[str, Any]] = []
    best = ranking_by_gm[0] if ranking_by_gm else None
    if best is not None and best.get("geometric_mean_speedup") is not None:
        hits: dict[str, dict[str, Any]] = {}
        for axis, vals in grid.items():
            lo, hi = vals[0], vals[-1]
            val = best.get(axis.lower())  # tpb/ipt/vec keys
            if val == lo:
                half = max(1, lo // 2)
                hits[axis] = {"boundary": "min", "value": lo,
                              "suggest": f"probe [{half}, {lo}]"}
            elif val == hi:
                hits[axis] = {"boundary": "max", "value": hi,
                              "suggest": f"probe [{hi}, {int(hi * 1.5)}]"}
        on_boundary = [
            {"variant_id": best["variant_id"], "axis": axis,
             "position": info["boundary"], "value": info["value"],
             "expansion_suggestion": info["suggest"],
            } for axis, info in sorted(hits.items())
        ]
    boundary_check = {
        "grid_min": grid_min, "grid_max": grid_max,
        "best_variant_id": best["variant_id"] if best is not None else None,
        "on_boundary": on_boundary,
        "note": "best at grid boundary => per the decision §5.2 boundary_check, recommend an "
                "expansion run before declaring Stage A complete. This is a derived value "
                "(AGENTS rule 8), not a measurement.",
    }

    # --- Summary / Markdown (decision 6 artifacts) ---
    summary = {
        "experiment_id": exp_id,
        "experiment_dir": experiment_dir.relative_to(project_root).as_posix(),
        "stage": "A_pilot/index1/P2/P2-4",
        "status": "SUCCESS",
        "cohort": cohort,
        "gate_mode": args.gate_mode,
        "sizes": sizes,
        "variant_count": len(variants),
        "completed_cells": len(completed),
        "missing_cells": len(missing),
        "invalid_env_cells": len(invalid_env),
        "missing": missing,
        "invalid_env": invalid_env,
        "per_n_rankings": per_n_rankings,
        "geometric_mean_ranking": ranking_by_gm,
        "boundary_check": boundary_check,
        "baseline_ref": (f"exp_{baseline_ref_id}" if baseline_ref_id else None),
        "baseline_per_n_median_s": {str(k): v for k, v in sorted(baseline_medians.items())},
        "raw_artifacts": [r.get("raw_artifact_raw") for r in completed.values() if r.get("raw_artifact_raw")],
        "decision_ref": "experiments/A_pilot/index1/decision_P2.md",
    }
    (experiment_dir / "p2_tuning_50_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (experiment_dir / "p2_boundary_check.json").write_text(
        json.dumps(boundary_check, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Markdown summary (decision 5.2: per-N 排名表 + 全 N geometric-mean 排名 + 拍板建议)
    md_lines = ["# P2-4 50-variant tuning summary", "",
                f"- experiment: `{exp_id}`",
                f"- cohort: `{cohort}` (spec: {COHORT_SPECS[cohort]})",
                f"- sizes: {sizes}",
                f"- completed cells: {len(completed)}/{len(variants) * len(sizes)}",
                f"- missing / invalid-env cells: {len(missing)} / {len(invalid_env)}",
                f"- baseline: `{summary['baseline_ref']}` (per-N medians in seconds)",
                "",
                "## Per-N ranking (median GPU time → speedup, descending)"]
    size_order = sorted(sizes)
    for n in size_order:
        rows = [r for r in per_n_rankings[n] if r.get("median_gpu_time_s")]
        base = baseline_medians.get(n)
        header = f"### N={n:,}"
        if base:
            header += f"  (baseline median = {base:.3e} s)"
        md_lines.append("")
        md_lines.append(header)
        if not rows:
            md_lines.append("* no valid measurements *")
            continue
        md_lines.append("| rank | variant | median (s) | speedup | sample count |")
        md_lines.append("|--:|---|--:|--:|--:|")
        for i, r in enumerate(rows, 1):
            vid = r.get("variant_id", "?")
            med = r.get("median_gpu_time_s")
            sp = r.get("speedup_vs_default")
            sp = f"{sp:.3f}x" if sp is not None else "n/a"
            med = f"{med:.4e}" if med is not None else "n/a"
            sc = r.get("sample_count")
            sc = str(sc) if sc is not None else ""
            md_lines.append(f"| {i} | `{vid}` (tpb={r.get('tpb')}, ipt={r.get('ipt')}, vec={r.get('vec')}) | {med} | {sp} | {sc} |")
    md_lines.append("")
    md_lines.append("## Geometric-mean speedup ranking (all N)")
    md_lines.append("| rank | variant | per-N speedups | GM speedup |")
    md_lines.append("|--:|---|---|--:|")
    for i, r in enumerate(ranking_by_gm, 1):
        if r.get("geometric_mean_speedup") is None:
            spd = "n/a (no valid N)"
            gm = "n/a"
        else:
            gm = f"{r['geometric_mean_speedup']:.3f}x"
            spd_items = ",".join(f"{int(n)}:{s:.2f}" for n, s in sorted(r.get("per_n_speedups", {}).items()))
            spd = spd_items or "n/a"
        vid = r.get("variant_id", "?")
        md_lines.append(f"| {i} | `{vid}` (tpb={r.get('tpb')}, ipt={r.get('ipt')}, vec={r.get('vec')}) | {spd} | {gm} |")
    md_lines.append("")
    md_lines.append("## Boundary check")
    if on_boundary:
        for ob in on_boundary:
            md_lines.append(f"- `{ob['variant_id']}` hits **{ob['axis']}**={ob['value']} (={ob['position']} boundary). "
                            f"Suggested expansion: `{ob['expansion_suggestion']}`.")
    else:
        md_lines.append("- No best variant on a grid boundary; Stage A exhaustive within the frozen 50-variant grid is acceptable "
                        "(per decision_P2.md §5.2).")
    md_lines.append("")
    md_lines.append("**NOTE**: speedups are derived values from the declared-search-space observations (AGENTS rule 6 + 8). "
                    "They are NOT a claim of a true/global optimum, only a comparison against the CUB Default baseline for the same "
                    "cohort and same frozen N set.")
    (experiment_dir / "p2_tuning_50_summary.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    (experiment_dir / "p2_gate_summary.txt").write_text(
        f"stage=P2-4 cohort={cohort} gate_mode={args.gate_mode}\n"
        f"completed={len(completed)}/{len(variants) * len(sizes)} missing={len(missing)} invalid_env={len(invalid_env)}\n"
        f"baseline_exp={summary['baseline_ref'] or 'n/a'}\n"
        f"experiment={exp_id}\n"
        f"boundary_hit={bool(on_boundary)}\n",
        encoding="utf-8")

    db_path = out_root / "results.sqlite"
    workload_config = load_config(Path(args.workload_config))
    workload_map = {w.n: w for w in workloads_from_config(workload_config, sizes)}
    impl = {"name": "CUB DeviceReduce", "version": "pinned CCCL", "variant": "Tuned-50"}
    impl_id = content_id("impl", impl)
    with ResultsDatabase(db_path) as database:
        database.insert("experiments", {
            "experiment_id": exp_id, "stage": "A_pilot/index1/P2",
            "status": summary["status"],
            "manifest_path": str(experiment_dir / "manifest.json"),
            "created_at": _utc_now(),
        }, ignore=True)
        database.insert("environments", {
            "environment_id": content_id("env", environment),
            "experiment_id": exp_id,
            "fingerprint_json": environment,
        }, ignore=True)
        database.insert("implementations", {
            "implementation_id": impl_id, "name": impl["name"],
            "version": impl["version"], "spec_json": impl,
        }, ignore=True)
        database.insert("policies", {
            "policy_id": CUB_DEFAULT_POLICY.id,
            "origin": "cli.py execute_p2 (per-variant tuned)",
            "requested_policy_json": {"name": "P2_TUNING_50"},
            "resolved_policy_json": None,
            "multi_tile_json": CUB_DEFAULT_POLICY.multi_tile.__dict__,
            "single_tile_json": CUB_DEFAULT_POLICY.single_tile.__dict__,
            "search_space_id": None,
        }, ignore=True)
        for n in sizes:
            w = workload_map.get(n)
            if w is None:
                continue
            database.insert("workloads", {
                "workload_id": w.id, "n": w.n,
                "datatype": w.datatype, "operator": w.operator,
                "spec_json": w.as_dict(),
            }, ignore=True)
        for vid in per_variant:
            run_id = content_id("run", {
                "experiment_id": exp_id, "variant_id": vid,
                "round": 0, "attempt": 0,
            })
            valid = len(per_variant[vid].get("per_n_speedups", {}))
            database.insert("runs", {
                "run_id": run_id,
                "experiment_id": exp_id,
                "round_index": 0, "attempt": 0,
                "status": "SUCCESS" if valid == len(sizes) and valid > 0 else "PARTIAL",
                "started_at": _utc_now(), "finished_at": _utc_now(),
            }, ignore=True)
            for nstr, _spd in per_variant[vid].get("per_n_speedups", {}).items():
                n = int(nstr)
                mrow = next(
                    (r for r in completed.values()
                     if str((r.get("variant") or {}).get("id")) == vid and int(r.get("N", 0)) == n),
                    None)
                if mrow is None:
                    continue
                w = workload_map.get(n)
                if w is None:
                    continue
                database.insert("measurements", {
                    "measurement_id": content_id("measurement", {
                        "run": run_id, "N": n,
                    }),
                    "run_id": run_id,
                    "workload_id": w.id,
                    "implementation_id": impl_id,
                    "policy_id": CUB_DEFAULT_POLICY.id,
                    "status": str(mrow.get("nvbench_status") or "OK"),
                    "sample_count": mrow.get("sample_count"),
                    "median_gpu_time_s": mrow.get("median_gpu_time_s"),
                    "mean_gpu_time_s": mrow.get("mean_gpu_time_s"),
                    "correctness_status": str(mrow.get("env_valid")),
                    "raw_samples_path": mrow.get("raw_artifact_raw"),
                }, ignore=True)

    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="GPU Reduce experiment harness")
    subparsers = parser.add_subparsers(dest="command", required=True)
    smoke = subparsers.add_parser("smoke", help="run the P0 smoke experiment")
    smoke.add_argument("--project-root", type=Path, default=Path.cwd())
    smoke.add_argument("--benchmark", type=Path, required=True)
    smoke.add_argument("--correctness", type=Path, required=True)
    smoke.add_argument("--workload-config", type=Path, default=Path("configs/workloads/core_v1.yaml"))
    smoke.add_argument("--output-root", type=Path, default=Path("results"))
    smoke.add_argument("--sizes", nargs="+", type=int, default=[4096, 65536, 1048576])
    smoke.set_defaults(handler=execute_smoke)

    p1 = subparsers.add_parser("p1", help="run the P1 measurement / noise / correctness pilot")
    p1.add_argument("--project-root", type=Path, default=Path.cwd())
    p1.add_argument("--benchmark", type=Path, required=True)
    p1.add_argument("--correctness", type=Path, required=True)
    p1.add_argument("--workload-config", type=Path, default=Path("configs/workloads/core_v1.yaml"))
    p1.add_argument("--output-root", type=Path, default=Path("results"))
    p1.add_argument("--sizes", nargs="+", type=int, default=[4096, 65536, 262144, 268435456])
    p1.add_argument("--rounds", type=int, default=9)
    p1.add_argument("--probe-sizes", nargs="+", type=int, default=[256])
    p1.add_argument("--cohort", choices=sorted(COHORT_SPECS.keys()), default=None,
                    help="cohort spec to enforce (A=P0, B=P2). Default: auto-pin from first stable sample")
    p1.add_argument("--gate-mode", choices=["warn", "fail"], default="warn",
                    help="warn (P1-consistent, default): record env reasons, benchmark always runs; "
                         "fail: block the round when env is invalid (pre- or in-work)")
    p1.set_defaults(handler=execute_p1)

    p2 = subparsers.add_parser("p2", help="run the P2-4 50-variant x N-size tuning sweep")
    p2.add_argument("--project-root", type=Path, default=Path.cwd())
    p2.add_argument("--benchmark", type=Path, required=True)
    p2.add_argument("--workload-config", type=Path, default=Path("configs/workloads/core_v1.yaml"))
    p2.add_argument("--output-root", type=Path, default=Path("results"))
    p2.add_argument("--protocol", type=Path, default=Path("configs/protocols/p2_tuning_v1.yaml"),
                    help="P2 tuning protocol (may override base via --inherit-base)")
    p2.add_argument("--inherit-base", type=Path, default=Path("configs/protocols/final_cold_v1.yaml"),
                    help="base protocol to deep-merge under --protocol (decision §9.3-§9.4 inheritance)")
    p2.add_argument("--variants-config", type=Path, default=Path("configs/p2_variants.yaml"),
                    help="frozen 50-variant grid (decision §9.5)")
    p2.add_argument("--sizes", nargs="+", type=int, default=None,
                    help="override sizes; default from protocol or [4096, 65536, 262144, 268435456]")
    p2.add_argument("--variants-count", type=int, default=None,
                    help="expected variant count for sanity check (default: protocol.variant_count or 50)")
    p2.add_argument("--max-variants", type=int, default=None,
                    help="smoke/dev only: run only the first N variants (does NOT modify the frozen set)")
    p2.add_argument("--variants-range", type=str, default=None,
                    help="split 50-variant set into [start,end) slice (1-based start, exclusive end); "
                         "e.g. 1-25 for batch 1, 26-50 for batch 2; does NOT modify the frozen set")
    p2.add_argument("--cohort", choices=sorted(COHORT_SPECS.keys()), default=None,
                    help="cohort spec (A=P0, B=P2). Default: auto-pin; on 5060 persistence_mode=N/A pass explicit B")
    p2.add_argument("--gate-mode", choices=["warn", "fail"], default="warn",
                    help="warn (P1/P2-consistent, default): record env reasons; fail: block on invalid env")
    p2.add_argument("--baseline-exp", type=str, default="exp_94ece869bc76cf80",
                    help="P1 baseline experiment id (default: exp_94ece869bc76cf80)")
    p2.set_defaults(handler=execute_p2)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.handler(args))


if __name__ == "__main__":
    sys.exit(main())
