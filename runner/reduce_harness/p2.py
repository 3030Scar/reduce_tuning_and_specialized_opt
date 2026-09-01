from __future__ import annotations

import argparse
import json
import math
import os
import random
import shutil
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from analysis.statistics import summarize_ratios

from .artifacts import register_artifact, sha256_file
from .environment import capture_static_environment
from .identity import experiment_id
from .nvbench import extract_measurements, load_jsonbin, run_nvbench
from .p1 import dependency_identity, run_nvbench_state
from .telemetry import capture_telemetry
from .thermal import find_adaptive_thermal_v2, summarize_trace


AA_SIZES = [1 << power for power in (10, 14, 16, 18, 22, 24, 28)]
PROBE_SIZES = [256, 4095, 4096, 4097, 1 << 16, 1 << 20, 1 << 24, 1 << 28]
SMALL_SIZES = [256, 1024, 4095, 4096, 4097, 16384, 65536]
ROUND_SEEDS = [281923 + index * 104729 for index in range(9)]


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def relative(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def runtime_path(build_dir: Path) -> None:
    paths = [build_dir / "bin"]
    nvcc = shutil.which("nvcc")
    if nvcc:
        cuda = Path(nvcc).resolve().parent.parent
        paths += [cuda / "extras" / "CUPTI" / "lib64", cuda / "bin"]
    os.environ["PATH"] = os.pathsep.join([str(path) for path in paths if path.exists()] + [os.environ.get("PATH", "")])


def adaptive_precondition(binary: Path, output_dir: Path) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    process = subprocess.Popen(
        [str(binary), str(1 << 26), "180"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace"
    )
    assert process.stderr is not None
    marker = process.stderr.readline().strip()
    if marker != "P1_PRECONDITION_READY":
        stdout, stderr = process.communicate()
        raise RuntimeError(f"precondition startup failed: {marker} {stderr} {stdout}")
    started = time.monotonic()
    samples: list[dict[str, Any]] = []
    ready = None
    next_sample = started
    while process.poll() is None and time.monotonic() - started < 180.0:
        now = time.monotonic()
        if now >= next_sample:
            sample = capture_telemetry()
            sample["elapsed_seconds"] = now - started
            samples.append(sample)
            next_sample += 1.0
            elapsed = time.monotonic() - started
            if elapsed >= 60.0 and int(elapsed) % 10 == 0:
                summary = summarize_trace(samples, math.floor(elapsed / 10) * 10)
                ready = find_adaptive_thermal_v2(samples, summary)
                if ready:
                    process.terminate()
                    break
        time.sleep(0.05)
    stdout, stderr = process.communicate()
    duration = time.monotonic() - started
    summary = summarize_trace(samples, min(duration, 180.0))
    ready = ready or find_adaptive_thermal_v2(samples, summary)
    result = {
        "status": "THERMAL_READY" if ready else "INVALID_ENVIRONMENT",
        "ready": ready is not None,
        "ready_time_s": None if ready is None else ready["ready_time_s"],
        "last_30s_summary": None if ready is None else ready["last_30s_summary"],
        "elapsed_s": duration,
        "process_returncode": process.returncode,
        "termination_note": "process terminated after V2 ready" if ready else "180 s maximum reached",
        "summary": summary,
        "samples": samples,
    }
    write_json(output_dir / "telemetry_trace.json", result)
    (output_dir / "precondition.stdout.txt").write_text(stdout, encoding="utf-8")
    (output_dir / "precondition.stderr.txt").write_text(stderr, encoding="utf-8")
    return result


def run_aa(benchmark: Path, precondition: Path, raw_dir: Path, project_root: Path) -> dict[str, Any]:
    pairs_by_n: dict[int, list[float]] = {n: [] for n in AA_SIZES}
    prefix_by_n: dict[int, dict[str, list[float]]] = {n: {"25": [], "50": [], "100": []} for n in AA_SIZES}
    complete = True
    for round_index, seed in enumerate(ROUND_SEEDS, 1):
        round_dir = raw_dir / f"round_{round_index:02d}"
        existing_pairs = sorted(round_dir.glob("pair_*_N_*/pair.json"))
        if len(existing_pairs) == len(AA_SIZES):
            for path in existing_pairs:
                pair = json.loads(path.read_text(encoding="utf-8"))
                n = int(pair["N"])
                pairs_by_n[n].append(float(pair["speedup_AA"]))
                states = pair["states"]
                for count in ("25", "50", "100"):
                    prefix_by_n[n][count].append(states["A"]["prefix_median_gpu_time_s"][count] / states["A_prime"]["prefix_median_gpu_time_s"][count])
            print(f"[aa] round {round_index}/9 reused from canonical raw", flush=True)
            continue
        # The V2-ready state is maintained with a short identical workload before each independent round.
        subprocess.run([str(precondition), str(1 << 26), "10"], capture_output=True, text=True, check=True)
        generator = random.Random(seed)
        sizes = list(AA_SIZES)
        generator.shuffle(sizes)
        schedule = []
        for n in sizes:
            labels = ["A", "A_prime"]
            generator.shuffle(labels)
            schedule.append({"N": n, "order": labels})
        write_json(round_dir / "schedule.json", {"seed": seed, "schedule": schedule})
        for pair_index, item in enumerate(schedule, 1):
            n = int(item["N"])
            pair_dir = round_dir / f"pair_{pair_index:02d}_N_{n}"
            states = {label: run_nvbench_state(benchmark, n, label, pair_dir, 100, project_root) for label in item["order"]}
            if any(state.get("status") != "SUCCESS" or state.get("sample_count") != 100 for state in states.values()):
                complete = False
                continue
            ratio = states["A"]["median_gpu_time_s"] / states["A_prime"]["median_gpu_time_s"]
            pairs_by_n[n].append(ratio)
            for count in ("25", "50", "100"):
                prefix_by_n[n][count].append(states["A"]["prefix_median_gpu_time_s"][count] / states["A_prime"]["prefix_median_gpu_time_s"][count])
            write_json(pair_dir / "pair.json", {"round": round_index, "seed": seed, "N": n, "order": item["order"], "speedup_AA": ratio, "states": states})
        print(f"[aa] round {round_index}/9 complete", flush=True)
    per_n = {}
    for n, ratios in pairs_by_n.items():
        aggregate = summarize_ratios(ratios, seed=n)
        per_n[str(n)] = {
            "gm": aggregate["geometric_mean_ratio"],
            "ci95": aggregate["bootstrap_ratio_interval_95"],
            "log_stdev": aggregate["round_to_round_log_stdev"],
            "worst_round_deviation": aggregate["worst_absolute_deviation_from_1"],
            "rounds": len(ratios),
            "prefix_adequacy": {count: summarize_ratios(values, seed=n + int(count))["geometric_mean_ratio"] for count, values in prefix_by_n[n].items()},
        }
    return {"complete": complete and all(len(values) == 9 for values in pairs_by_n.values()), "per_n": per_n}


def policy_from_name(name: str) -> dict[str, int]:
    parts = name.removesuffix(".exe").split("_")
    return {"tpb": int(parts[-3][1:]), "ipt": int(parts[-2][1:]), "vec": int(parts[-1][1:])}


def run_policy_passes(build_dir: Path, prefix: str, sizes: list[int], passes: int, raw_dir: Path, seed: int) -> dict[str, Any]:
    binaries = sorted(build_dir.glob(f"{prefix}*.exe"))
    all_rows: list[dict[str, Any]] = []
    pass_rankings: list[list[str]] = []
    for pass_index in range(1, passes + 1):
        generator = random.Random(seed + pass_index)
        ordered = list(binaries)
        generator.shuffle(ordered)
        pass_rows = []
        schedule_path = raw_dir / f"pass_{pass_index}" / "schedule.json"
        if not schedule_path.exists():
            write_json(schedule_path, {"seed": seed + pass_index, "binaries": [item.name for item in ordered], "sizes": sizes})
        for binary in ordered:
            policy = policy_from_name(binary.name)
            candidate = binary.stem
            candidate_dir = raw_dir / f"pass_{pass_index}" / candidate
            if candidate_dir.exists() and any(candidate_dir.iterdir()):
                attempt = 2
                while (candidate_dir / f"attempt_{attempt:02d}").exists():
                    attempt += 1
                candidate_dir = candidate_dir / f"attempt_{attempt:02d}"
            manifest = candidate_dir / "result.jsonbin"
            started = time.monotonic()
            result = run_nvbench(binary, manifest, sizes, stopping_criterion="entropy", no_batch=True, throttle_threshold=0)
            elapsed = time.monotonic() - started
            (manifest.parent / "stdout.txt").write_text(result.stdout, encoding="utf-8")
            (manifest.parent / "stderr.txt").write_text(result.stderr, encoding="utf-8")
            rows = extract_measurements(load_jsonbin(manifest)) if result.returncode == 0 and manifest.exists() else []
            valid = [row for row in rows if row["status"] == "SUCCESS" and row["median_gpu_time_s"]]
            gm_time = math.exp(statistics.mean(math.log(row["median_gpu_time_s"]) for row in valid)) if valid else None
            record = {"pass": pass_index, "candidate": candidate, **policy, "status": "SUCCESS" if len(valid) == len(sizes) else "FAILED", "wall_time_s": elapsed, "gm_time_s_diagnostic": gm_time, "per_n": {str(row["N"]): row["median_gpu_time_s"] for row in valid}, "raw": relative(manifest, Path.cwd())}
            pass_rows.append(record)
            all_rows.append(record)
            print(f"[{prefix}] pass={pass_index} {candidate} {record['status']} {elapsed:.2f}s", flush=True)
        pass_rankings.append([row["candidate"] for row in sorted(pass_rows, key=lambda item: item["gm_time_s_diagnostic"] or math.inf)])
    return {"actual_subset": [policy_from_name(item.name) for item in binaries], "records": all_rows, "pass_rankings": pass_rankings}


def summarize_probe(probe: dict[str, Any], sizes: list[int]) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in probe["records"]:
        grouped.setdefault(row["candidate"], []).append(row)
    candidates = []
    for name, rows in grouped.items():
        per_n = {}
        for n in sizes:
            values = [row["per_n"].get(str(n)) for row in rows]
            values = [value for value in values if value]
            per_n[str(n)] = statistics.median(values) if values else None
        candidates.append({"candidate": name, "tpb": rows[0]["tpb"], "ipt": rows[0]["ipt"], "vec": rows[0]["vec"], "p2_probe_gm_time_s": math.exp(statistics.mean(math.log(value) for value in per_n.values() if value)), "per_n_median_time_s": per_n, "pass_wall_time_s": [row["wall_time_s"] for row in rows], "status": "SUCCESS" if all(row["status"] == "SUCCESS" for row in rows) else "FAILED"})
    per_n_best = {str(n): min((item for item in candidates if item["per_n_median_time_s"][str(n)]), key=lambda item: item["per_n_median_time_s"][str(n)], default=None) for n in sizes}
    per_n_best = {n: None if item is None else {"candidate": item["candidate"], "time_s": item["per_n_median_time_s"][n], "tpb": item["tpb"], "ipt": item["ipt"], "vec": item["vec"]} for n, item in per_n_best.items()}
    return {"candidates": candidates, "per_n_best_observed": per_n_best, "ranking_stability_between_two_passes": {"pass_rankings": probe["pass_rankings"], "same_top_3_set": len(probe["pass_rankings"]) == 2 and set(probe["pass_rankings"][0][:3]) == set(probe["pass_rankings"][1][:3])}}


def execute(args: argparse.Namespace) -> int:
    root = args.project_root.resolve()
    build = args.build_dir.resolve()
    runtime_path(build)
    suffix = ".exe" if sys.platform == "win32" else ""
    binaries = {name: build / f"{name}{suffix}" for name in ("reduce_project_bench", "reduce_correctness_probe", "reduce_precondition")}
    for path in binaries.values():
        if not path.exists(): raise FileNotFoundError(path)
    dependency = dependency_identity(root, build)
    if dependency["cccl"]["dirty"]: raise RuntimeError("third_party/cccl must remain clean")
    semantic_manifest = {"stage": "A_pilot/index3/P2", "configs": ["p2_official_stratified_v1", "p2_small_n_probe_v1", "final_cold_v2"], "aa_sizes": AA_SIZES, "passes": 2, "cccl": dependency["cccl"]["commit"]}
    exp_id = experiment_id(semantic_manifest)
    experiment_dir = args.resume_experiment.resolve() if args.resume_experiment else args.output_root.resolve() / "experiments" / exp_id
    if experiment_dir.exists() and not args.resume_experiment:
        experiment_dir = experiment_dir.with_name(f"{exp_id}_attempt_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}")
    raw = experiment_dir / "raw"
    analysis = experiment_dir / "analysis"
    experiment_dir.mkdir(parents=True, exist_ok=True)
    if not (experiment_dir / "manifest.json").exists(): write_json(experiment_dir / "manifest.json", semantic_manifest)
    if not (experiment_dir / "environment.json").exists(): write_json(experiment_dir / "environment.json", capture_static_environment(root))
    if not (experiment_dir / "dependency_identity.json").exists(): write_json(experiment_dir / "dependency_identity.json", dependency)
    print(f"P2 canonical root: {relative(experiment_dir, root)}", flush=True)
    thermal_path = raw / "thermal_v2" / "telemetry_trace.json"
    thermal = json.loads(thermal_path.read_text(encoding="utf-8")) if thermal_path.exists() else adaptive_precondition(binaries["reduce_precondition"], raw / "thermal_v2")
    if not thermal["ready"]:
        metrics = {"status": "PARTIAL/BLOCKED", "blockers": ["INVALID_ENVIRONMENT: Adaptive Thermal Protocol V2 did not become ready within 180 s"], "thermal_v2_validation": {key: thermal[key] for key in ("ready", "ready_time_s", "last_30s_summary")}, "canonical_root": relative(experiment_dir, root)}
        write_json(analysis / "metrics.json", metrics); write_json(args.handoff_dir.resolve() / "metrics.json", metrics)
        return 2
    aa = run_aa(binaries["reduce_project_bench"], binaries["reduce_precondition"], raw / "core_aa", root)
    (raw / "correctness").mkdir(parents=True, exist_ok=True)
    correctness_path = raw / "correctness" / "report.json"
    if correctness_path.exists():
        correctness_report = json.loads(correctness_path.read_text(encoding="utf-8"))
        correctness_returncode = 0 if correctness_report.get("status") == "PASS" else 1
    else:
        correctness = subprocess.run([str(binaries["reduce_correctness_probe"])], capture_output=True, text=True, check=False)
        correctness_path.write_text(correctness.stdout, encoding="utf-8")
        (raw / "correctness" / "stderr.txt").write_text(correctness.stderr, encoding="utf-8")
        correctness_returncode = correctness.returncode
    official_raw = run_policy_passes(build, "p2_official_", PROBE_SIZES, 2, raw / "official_subset", 730001)
    small_raw = run_policy_passes(build, "p2_small_", SMALL_SIZES, 2, raw / "small_n_probe", 830003)
    official = summarize_probe(official_raw, PROBE_SIZES)
    small = summarize_probe(small_raw, SMALL_SIZES)
    all_wall = [value for item in official["candidates"] for value in item["pass_wall_time_s"]]
    central = statistics.median(all_wall) * 1044 / max(len(PROBE_SIZES), 1) * 4
    blockers = []
    if not aa["complete"]: blockers.append("CORE_AA_INCOMPLETE")
    if correctness_returncode != 0: blockers.append("CORRECTNESS_V1_FAILURE")
    if any(item["status"] != "SUCCESS" for item in official["candidates"]): blockers.append("OFFICIAL_SUBSET_CANDIDATE_FAILURE")
    metrics = {
        "status": "PASS" if not blockers else "PARTIAL/BLOCKED", "blockers": blockers,
        "canonical_root": relative(experiment_dir, root),
        "thermal_v2_validation": {key: thermal[key] for key in ("ready", "ready_time_s", "last_30s_summary")},
        "core_aa_calibration": aa,
        "official_tuner_feasibility": {"native_subset_filter": "UNAVAILABLE_IN_PINNED_SEARCH_PY", "actual_subset": official_raw["actual_subset"], "compile_path": "one executable per project-side public selector; native search.py inspected separately", "run_cost_s": {"median": statistics.median(all_wall), "p90": sorted(all_wall)[max(0, math.ceil(0.9 * len(all_wall)) - 1)]}, "cache_behavior": "pending native probe", "resume_behavior": "pending native probe", "estimated_1044_wall_time_s": {"optimistic": central * 0.7, "central": central, "conservative": central * 1.5}, "estimated_1044_storage": "pending native probe"},
        "official_subset_diagnostics": official,
        "small_n_probe": small,
        "vec_probe": {"eligibility_observability": "requested Vec and public/static constraints only; actual memory instruction path not claimed", "findings": "Vec is serialized from the requested policy; no third-party instrumentation used"},
        "stage_b_recommendation_inputs": {},
        "correctness": {"rtol": 1e-5, "atol": 1e-4, "returncode": correctness_returncode},
        "third_party_cccl": dependency["cccl"],
    }
    write_json(analysis / "metrics.json", metrics)
    artifact_records = [register_artifact(path, path.suffix.lstrip(".") or "file", root) for path in sorted(experiment_dir.rglob("*")) if path.is_file() and path.name != "artifacts.json"]
    write_json(experiment_dir / "artifacts.json", artifact_records)
    args.handoff_dir.resolve().mkdir(parents=True, exist_ok=True)
    write_json(args.handoff_dir.resolve() / "metrics.json", metrics)
    print(f"[done] {metrics['status']} canonical={metrics['canonical_root']}", flush=True)
    return 0 if not blockers else 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run A_pilot/index3 P2 only")
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--build-dir", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, default=Path("results"))
    parser.add_argument("--handoff-dir", type=Path, default=Path("experiments/A_pilot/index3/result"))
    parser.add_argument("--resume-experiment", type=Path)
    return execute(parser.parse_args(argv))


if __name__ == "__main__": raise SystemExit(main())
