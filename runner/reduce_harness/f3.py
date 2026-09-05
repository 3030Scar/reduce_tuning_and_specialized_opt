"""F_final_validation/index3: CPU FP32 semantic closure only.

This runner builds and measures only ``c0_fp32_serial``.  It imports accepted
G/index1 GPU/CUB evidence, never invokes a GPU/CUB benchmark, and freezes a
new cross-backend exact-N selector after the CPU correctness gate.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import statistics
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT_FOR_IMPORT = Path(__file__).resolve().parents[2]
if str(ROOT_FOR_IMPORT) not in sys.path:
    sys.path.insert(0, str(ROOT_FOR_IMPORT))

from runner.reduce_harness import b1
from runner.reduce_harness.b1_manifest import CORE_SIZES, canonical_hash, geometric_mean
from runner.reduce_harness.f3_selector import select

STAGE = "F_final_validation/index3"
PROTOCOL = "f3_cpu_fp32_semantic_closure_v1"
ROUNDS = 9
SAMPLES = 100
AMBIGUITY = 1.05
G1_EXPERIMENT = "exp_620044c32a35799f"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path: Path, value: Any, *, frozen: bool = False) -> None:
    payload = json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    if frozen and path.exists():
        if path.read_text(encoding="utf-8") != payload:
            raise RuntimeError(f"F3_FROZEN_ARTIFACT_MISMATCH: {path}")
        return
    path.write_text(payload, encoding="utf-8")


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def median(values: list[float]) -> float:
    return float(statistics.median(values))


def progress(exp: Path, phase: str, completed: int, total: int, note: str, *, terminal: bool = False) -> None:
    write_json(exp / "state/progress.json", {
        "stage": STAGE, "phase": phase, "completed": completed, "total": total,
        "global_percent": round(100.0 * completed / total, 2), "note": note,
        "terminal": terminal, "updated_utc": utc_now(),
    })


def accepted_g1(root: Path) -> dict[str, Any]:
    handoff = root / "experiments/F_final_validation/index2/result"
    canonical = root / "results/experiments" / G1_EXPERIMENT
    paths = {
        "g1_metrics": canonical / "analysis/metrics.json",
        "g1_manifest": canonical / "manifest.json",
        "handoff_metrics": handoff / "metrics.json",
        "cross_backend_csv": handoff / "final_cross_backend_results.csv",
        "winner_map_csv": handoff / "final_winner_map.csv",
    }
    if any(not path.is_file() for path in paths.values()):
        missing = [str(path) for path in paths.values() if not path.is_file()]
        raise FileNotFoundError(f"F3_G1_ACCEPTED_EVIDENCE_MISSING: {missing}")
    canonical_metrics = read_json(paths["g1_metrics"])
    handoff_metrics = read_json(paths["handoff_metrics"])
    if canonical_metrics.get("status") != "PASS_BACKEND_ALGORITHM_AWARE_SELECTION" or handoff_metrics.get("status") != "PASS_BACKEND_ALGORITHM_AWARE_SELECTION":
        raise RuntimeError("F3_G1_ACCEPTED_STATUS_INVALID")
    with paths["cross_backend_csv"].open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    with paths["winner_map_csv"].open(encoding="utf-8", newline="") as handle:
        winners = list(csv.DictReader(handle))
    if len(winners) != len(CORE_SIZES):
        raise RuntimeError("F3_G1_WINNER_MAP_CORE11_MISMATCH")
    return {
        "paths": {name: str(path.relative_to(root).as_posix()) for name, path in paths.items()},
        "sha256": {name: sha256(path) for name, path in paths.items()},
        "rows": rows,
        "winners": {int(row["N"]): row for row in winners},
        "metrics": handoff_metrics,
    }


def parse_cpu_result(result: dict[str, Any], command: list[str], target: Path) -> dict[str, Any]:
    if result["returncode"] not in (0, 2):
        raise RuntimeError(f"F3_CPU_RUN_FAILED: returncode={result['returncode']}")
    try:
        value = json.loads(result["stdout"])
    except json.JSONDecodeError as error:
        raise RuntimeError("F3_CPU_OUTPUT_NOT_JSON") from error
    samples = value.get("rounds_samples_ms")
    if not isinstance(samples, list) or len(samples) != 1 or len(samples[0]) != SAMPLES:
        raise RuntimeError("F3_CPU_SAMPLE_COUNT_INVALID")
    value.update({
        "technical_status": "SUCCESS", "returncode": result["returncode"], "command": command,
        "wall_time_s": result["wall_time_s"], "binary_sha256": sha256(target),
    })
    return value


def run_cpu_rounds(root: Path, build: Path, exp: Path) -> list[dict[str, Any]]:
    binary = build / "c0_fp32_serial.exe"
    if not binary.is_file():
        raise FileNotFoundError(f"F3_CPU_BINARY_MISSING: {binary}")
    total = ROUNDS * len(CORE_SIZES)
    records: list[dict[str, Any]] = []
    for round_index in range(1, ROUNDS + 1):
        sizes = list(CORE_SIZES)
        random.Random(930300 + round_index).shuffle(sizes)
        for n in sizes:
            done = len(records)
            progress(exp, "CPU_FP32_MEASUREMENT", done, total, f"round {round_index}/{ROUNDS}; C0-FP32 N={n}")
            attempt = exp / "raw/cpu_fp32" / f"round_{round_index:02d}" / f"N{n}" / "attempt_01"
            record_path = attempt / "record.json"
            if record_path.is_file():
                record = read_json(record_path)
                if record.get("technical_status") != "SUCCESS":
                    raise RuntimeError(f"F3_RESUME_NON_SUCCESS_RECORD: {record_path}")
                records.append(record)
                continue
            attempt.mkdir(parents=True, exist_ok=False)
            command = [str(binary), str(n), "1", str(SAMPLES)]
            result = b1.run_process(command, cwd=root, timeout=900)
            (attempt / "stdout.txt").write_text(result["stdout"], encoding="utf-8")
            (attempt / "stderr.txt").write_text(result["stderr"], encoding="utf-8")
            record = parse_cpu_result(result, command, binary)
            write_json(record_path, record)
            records.append(record)
            progress(exp, "CPU_FP32_MEASUREMENT", len(records), total, f"completed round {round_index}/{ROUNDS}; C0-FP32 N={n}")
    return records


def cpu_table(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for n in CORE_SIZES:
        group = [record for record in records if int(record["N"]) == n]
        if len(group) != ROUNDS:
            raise RuntimeError(f"F3_CPU_ROUND_COUNT_INVALID_N{n}")
        round_medians = [median([float(value) for value in record["rounds_samples_ms"][0]]) for record in group]
        correctness = "PASS" if all(bool(record.get("correct")) for record in group) else "FAIL"
        rows.append({
            "N": n, "implementation": "C0-FP32", "time_ms": median(round_medians),
            "round_medians_ms": json.dumps(round_medians), "rounds": ROUNDS,
            "samples_per_round": SAMPLES, "correctness": correctness,
            "input": "FP32", "accumulator": "FP32", "output": "FP32",
            "resident_input": "host", "cache_policy": "best_effort_64MiB_eviction_outside_timer",
            "timer": "std::chrono::steady_clock_monotonic",
            "measurement_batch_K": json.dumps([int(record["measurement_batch_K"]) for record in group]),
            "reference_fp64": group[-1]["reference_fp64"], "last_actual_fp32": group[-1]["last_actual_fp32"],
            "absolute_error": group[-1]["absolute_error"], "tolerance": group[-1]["tolerance"],
            "binary_sha256": group[-1]["binary_sha256"],
        })
    return rows


def freeze(root: Path, exp: Path, handoff: Path, evidence: dict[str, Any], cpu_rows: list[dict[str, Any]]) -> dict[str, Any]:
    cpu = {int(row["N"]): row for row in cpu_rows}
    historical_rows = [row for row in evidence["rows"] if row["implementation"] != "C0"]
    existing_by_n: dict[int, list[dict[str, Any]]] = {n: [] for n in CORE_SIZES}
    for row in historical_rows:
        existing_by_n[int(row["N"])].append(row)
    final_rows: list[dict[str, Any]] = []
    winners: list[dict[str, Any]] = []
    for n in CORE_SIZES:
        previous = evidence["winners"][n]
        # G/index1 may itself have selected historical C0 at tiny N.  That is
        # not a GPU comparator for this FP32 closure: use its recorded GPU
        # runner-up (CUB Default) before applying the new CPU-vs-GPU rule.
        current_gpu = previous if previous["winner_backend"] == "GPU" else {
            "winner_backend": "GPU",
            "winner_implementation": previous["runner_up"],
            "winner_time_ms": previous["runner_up_time_ms"],
            "source": "G/index1 CPU winner replaced by recorded GPU runner-up for F/index3 closure",
        }
        cpu_row = cpu[n]
        final_rows.extend(existing_by_n[n])
        final_rows.append({
            "N": n, "backend": "CPU", "implementation": "C0-FP32", "time_ms": cpu_row["time_ms"],
            "correctness": cpu_row["correctness"], "rounds": ROUNDS, "samples_per_round": SAMPLES,
            "protocol": PROTOCOL, "data_source": "fresh_cpu_fp32", "comparison_class": "fresh_cpu_fp32",
        })
        gpu_time = float(current_gpu["winner_time_ms"])
        cpu_time = float(cpu_row["time_ms"])
        if cpu_row["correctness"] != "PASS":
            winner, backend, time_ms = current_gpu["winner_implementation"], current_gpu["winner_backend"], gpu_time
            status, reason = "CPU_INCORRECT_EXCLUDED", "C0-FP32 failed frozen FP32 correctness"
        elif max(cpu_time, gpu_time) / min(cpu_time, gpu_time) <= AMBIGUITY:
            winner, backend = "CUB Default", "GPU"
            time_ms = next(float(row["time_ms"]) for row in existing_by_n[n] if row["implementation"] == "CUB Default")
            status, reason = "AMBIGUOUS_CROSS_BACKEND_CUB_DEFAULT_FALLBACK", "CPU and accepted GPU winner within 5%"
        elif cpu_time < gpu_time:
            winner, backend, time_ms = "C0-FP32", "CPU", cpu_time
            status, reason = "CONFIRMED_CPU_MARGIN", "C0-FP32 faster than accepted GPU winner by more than 5%"
        else:
            winner, backend, time_ms = current_gpu["winner_implementation"], current_gpu["winner_backend"], gpu_time
            status, reason = "ACCEPTED_GPU_RETAINED", "accepted GPU winner faster than C0-FP32 by more than 5%"
        default_time = next(float(row["time_ms"]) for row in existing_by_n[n] if row["implementation"] == "CUB Default")
        winners.append({
            "N": n, "winner_backend": backend, "winner_implementation": winner, "winner_time_ms": time_ms,
            "accepted_gpu_winner": current_gpu["winner_implementation"], "accepted_gpu_winner_time_ms": gpu_time,
            "cpu_fp32_time_ms": cpu_time, "cpu_fp32_correctness": cpu_row["correctness"],
            "speedup_vs_cub_default": default_time / time_ms, "selection_status": status, "selection_reason": reason,
        })
    default = {n: next(float(row["time_ms"]) for row in existing_by_n[n] if row["implementation"] == "CUB Default") for n in CORE_SIZES}
    v4 = {n: next(float(row["time_ms"]) for row in existing_by_n[n] if row["implementation"] == "Workload-Aware Tuned CUB V4") for n in CORE_SIZES}
    selector_default = geometric_mean(default[n] / next(row["winner_time_ms"] for row in winners if row["N"] == n) for n in CORE_SIZES)
    selector_v4 = geometric_mean(v4[n] / next(row["winner_time_ms"] for row in winners if row["N"] == n) for n in CORE_SIZES)
    config = {"stage": STAGE, "known_core_n": {
        str(row["N"]): {"backend": row["winner_backend"], "implementation": row["winner_implementation"],
                        "input_residency": "host" if row["winner_backend"] == "CPU" else "device", "fallback": False}
        for row in winners
    }, "unknown": {"backend": "GPU", "implementation": "CUB Default", "input_residency": "device", "fallback": True,
                    "reason": "unknown_or_unconfirmed_N"}}
    config_path = handoff / "final_selector_config.json"
    write_json(config_path, config)
    audits = []
    for row in winners:
        actual = select(int(row["N"]), config_path)
        expected = config["known_core_n"][str(row["N"])]
        audits.append({"N": row["N"], "expected": expected, "actual": actual, "pass": actual == expected})
    unknown = select(257, config_path)
    audit = {"branch_identity_pass": all(item["pass"] for item in audits), "known_core_n": audits,
             "unknown_N_257": {"actual": unknown, "pass": unknown == config["unknown"]}}
    if not audit["branch_identity_pass"] or not audit["unknown_N_257"]["pass"]:
        raise RuntimeError("F3_SELECTOR_IDENTITY_AUDIT_FAILED")
    write_json(exp / "analysis/selector_identity_audit.json", audit)
    cpu_failed = [int(row["N"]) for row in cpu_rows if row["correctness"] != "PASS"]
    counts = {"CPU": sum(row["winner_backend"] == "CPU" for row in winners),
              "classic_GPU": sum(row["winner_implementation"].startswith("G") for row in winners),
              "CUB": sum(row["winner_implementation"].startswith(("CUB", "Best", "Workload")) for row in winners)}
    image_spec = root / "experiments/F_final_validation/index3/images.md"
    metrics = {
        "stage": STAGE, "status": "PASS_CPU_FP32_SEMANTIC_CLOSURE_WITH_DEFENSE_ARTIFACT_SPEC_BLOCKED",
        "objective": "CPU_FP32_SEMANTIC_CLOSURE_AND_DEFENSE_ARTIFACT_FREEZE", "core11": list(CORE_SIZES),
        "cpu_final_candidate": {"name": "C0-FP32", "input": "FP32", "accumulator": "FP32", "output": "FP32", "resident_input": "host", "rounds": ROUNDS, "samples_per_round": SAMPLES, "cache_policy": "best_effort_64MiB_eviction_outside_timer"},
        "cpu_correctness_failed_N": cpu_failed, "cpu_winner_N": [row["N"] for row in winners if row["winner_implementation"] == "C0-FP32"],
        "gpu_evidence_reused": True, "gpu_fresh_benchmark_count": 0, "cub_fresh_benchmark_count": 0,
        "cub_new_binaries_built": 0, "cub_policy_search_runs": 0, "classic_gpu_fresh_benchmark_count": 0,
        "previous_g_index1_selector_vs_cub_default_gm": evidence["metrics"]["final_selector_vs_cub_default_gm"],
        "previous_g_index1_selector_vs_cub_v4_gm": evidence["metrics"]["final_selector_vs_cub_v4_gm"],
        "final_winner_map": winners, "winner_counts": counts,
        "final_selector_vs_cub_default_gm": selector_default, "final_selector_vs_cub_v4_gm": selector_v4,
        "max_workload_specific_speedup_vs_cub_default": max(row["speedup_vs_cub_default"] for row in winners),
        "resident_input_limitation": "CPU uses host-resident input and GPU uses device-resident input; H2D/D2H transfer is excluded.",
        "images_spec_path": "experiments/F_final_validation/index3/images.md",
        "images_spec_status": "BLOCKED_MISSING_OR_AMBIGUOUS_IMAGES_SPEC",
        "images_spec_observed_alternate": "experiments/F_final_validation/index3/image.md exists but is not the decision-required images.md path; it was not used as an authorization substitute.",
        "generated_defense_artifacts": [], "g1_reuse_provenance": {"paths": evidence["paths"], "sha256": evidence["sha256"]},
        "selector_identity_audit": "PASS", "performance_experiment_state": "COMPLETE_AND_FROZEN",
        "recommended_next_action": "PPT_REPORT_AND_DEFENSE_PREPARATION",
    }
    write_csv(handoff / "cpu_fp32_results.csv", cpu_rows)
    write_csv(handoff / "final_cross_backend_results.csv", final_rows)
    write_csv(handoff / "final_winner_map.csv", winners)
    write_json(handoff / "metrics.json", metrics)
    summary = f"""# F_final_validation/index3 result\n\n## Status\n\n`{metrics['status']}`.\n\n## Direct answers\n\n- C0 is now `C0-FP32`: FP32 input, strict FP32 serial accumulator, and FP32 output.\n- CPU Core-11 correctness failures: `{cpu_failed}`; the 9×100 host-resident, 64 MiB cache-eviction-outside-timer protocol completed.\n- Fresh GPU benchmarks: `0`; fresh CUB benchmarks: `0`; CUB rebuilds: `0`; policy search: `0`.\n- Final CPU winners: `{metrics['cpu_winner_N']}`. Classic GPU winners: `{counts['classic_GPU']}`. CUB winners: `{counts['CUB']}`.\n- Final resident-input cross-backend GM: `{selector_default:.6f}x` vs CUB Default and `{selector_v4:.6f}x` vs CUB V4. Max per-N speedup vs CUB Default: `{metrics['max_workload_specific_speedup_vs_cub_default']:.6f}x`.\n- Compared with G/index1, the map and aggregates are determined only from fresh C0-FP32 plus reused accepted GPU/CUB evidence; old C0 FP64 is not a final Primary candidate.\n- CPU uses host-resident input; GPU uses device-resident input; H2D/D2H transfer is excluded. This is not a GPU-only speedup claim.\n- Selector branch identity and unknown `N=257 -> CUB Default` fallback both pass.\n- Defense artifacts are `{metrics['images_spec_status']}` because decision-required `images.md` is absent; `image.md` was not silently substituted.\n- Performance experimentation is final closed: CUB search closed, classic benchmark closed, Stage C closed, D/E not entered. Next: PPT/report/defense preparation.\n"""
    (handoff / "summary.md").write_text(summary, encoding="utf-8")
    write_json(exp / "analysis/metrics.json", metrics)
    write_json(exp / "analysis/cpu_fp32_results.json", cpu_rows)
    write_json(exp / "analysis/final_selector_config.json", config)
    return metrics


def artifact_index(root: Path, exp: Path) -> None:
    rows = []
    for path in sorted(exp.rglob("*")):
        if path.is_file() and path.name != "artifacts.json":
            rows.append({"path": str(path.relative_to(root).as_posix()), "sha256": sha256(path), "bytes": path.stat().st_size})
    write_json(exp / "artifacts.json", rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--project-build", type=Path, default=Path("build/windows-sm89-release"))
    parser.add_argument("--output-root", type=Path, default=Path("results"))
    parser.add_argument("--handoff-dir", type=Path, default=Path("experiments/F_final_validation/index3/result"))
    args = parser.parse_args(argv)
    root, build = args.project_root.resolve(), args.project_build.resolve()
    handoff = args.handoff_dir.resolve()
    manifest = {"stage": STAGE, "protocol": PROTOCOL, "core11": list(CORE_SIZES), "rounds": ROUNDS, "samples_per_round": SAMPLES, "cpu_algorithm": "C0-FP32 strict serial", "gpu_cub_fresh_runs": 0}
    exp = args.output_root.resolve() / "experiments" / f"exp_{canonical_hash(manifest)[:16]}"
    exp.mkdir(parents=True, exist_ok=True)
    write_json(exp / "manifest.json", manifest, frozen=True)
    progress(exp, "PHASE_A_EVIDENCE_AUDIT", 0, ROUNDS * len(CORE_SIZES), "validating accepted G/index1 canonical evidence")
    evidence = accepted_g1(root)
    write_json(exp / "analysis/g1_reuse_provenance.json", {"paths": evidence["paths"], "sha256": evidence["sha256"]}, frozen=True)
    build_record = exp / "build/c0_fp32_serial_build.json"
    binary = build / "c0_fp32_serial.exe"
    if build_record.is_file() and binary.is_file() and read_json(build_record).get("returncode") == 0:
        build_log = read_json(build_record)
    else:
        b1.activate_vs_x64_environment()
        build_log = b1.run_process(["cmake", "--build", str(build), "--target", "c0_fp32_serial", "--parallel", "2"], cwd=root, timeout=300)
        write_json(build_record, build_log)
        if build_log["returncode"] != 0:
            raise RuntimeError("F3_CPU_BUILD_FAILED")
    records = run_cpu_rounds(root, build, exp)
    cpu_rows = cpu_table(records)
    metrics = freeze(root, exp, handoff, evidence, cpu_rows)
    artifact_index(root, exp)
    progress(exp, "COMPLETE", ROUNDS * len(CORE_SIZES), ROUNDS * len(CORE_SIZES), "CPU FP32 closure and final selector handoff written", terminal=True)
    print(json.dumps({"status": metrics["status"], "experiment": str(exp.relative_to(root)), "handoff": str(handoff.relative_to(root))}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
