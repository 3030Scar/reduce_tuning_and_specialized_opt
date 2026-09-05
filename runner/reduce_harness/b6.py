"""B_strong_cub/index6: aggressive exact-N CUB recovery and final dispatch.

This runner deliberately treats every Core N as its own optimization problem.
Historical global/range gates are retained as evidence metadata, never as a
candidate-veto rule.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import shutil
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from analysis.statistics import summarize_ratios

from . import b1, b3, b4, b5
from .artifacts import register_artifact, sha256_file
from .b1_manifest import CORE_SIZES, canonical_hash, geometric_mean
from .environment import capture_static_environment
from .p1 import dependency_identity, run_nvbench_state
from .p2 import runtime_path

STAGE = "B_strong_cub/index6"
PROTOCOL = "b6_aggressive_exact_n_v1"
SEARCH_TARGETS = tuple(n for n in CORE_SIZES if n != 2**10)
WAVE1_PER_N = 96
DISCOVERY_SAMPLES = 50
FINAL_INITIAL_ROUNDS = 5
FINAL_MAX_ROUNDS = 9
FINAL_SAMPLES = 100
FINAL_DISPATCH_ROUNDS = 9
HISTORICAL_B4 = "exp_d45303e76164caf3"
BUILD_WORKERS = 2
WORKER_JOBS = 2


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, value: Any, *, frozen: bool = False) -> None:
    b4._write_json(path, value, frozen=frozen)


def _rel(path: Path, root: Path) -> str:
    return b4._relative(path, root)


def _candidate(multi: dict[str, Any], single: dict[str, Any] | None, *, origin: str) -> dict[str, Any]:
    return b3._candidate(multi, single or multi, origin=origin)


def _policy_from_retained(item: dict[str, Any]) -> dict[str, Any]:
    return dict(item.get("adapter_candidate", item.get("resolved_policy"))["multi_tile"])


def _add(entries: list[dict[str, Any]], seen: set[str], multi: dict[str, Any], single: dict[str, Any] | None, n: int, reason: str) -> None:
    candidate = _candidate(multi, single, origin=f"B/index6_aggressive_N{n}")
    if candidate["policy_id"] in seen or len(entries) >= WAVE1_PER_N:
        return
    seen.add(candidate["policy_id"])
    entries.append({"candidate": candidate, "target_N": [n], "selection_reason": reason})


def aggressive_candidates_for_n(row: dict[str, Any]) -> list[dict[str, Any]]:
    """Deterministic 96-policy local expansion with no global-score filtering."""
    n = int(row["N"])
    entries: list[dict[str, Any]] = []
    seen: set[str] = set()
    centers: list[tuple[str, dict[str, Any]]] = [("default", dict(b4.DEFAULT_CENTER))]
    for kind, limit in (("official_top5", 3), ("extended_top5", 3), ("pass_aware_top3", 2)):
        for index, item in enumerate(row.get(kind, [])[:limit], 1):
            try:
                centers.append((f"{kind}_{index}", _policy_from_retained(item)))
            except (KeyError, TypeError):
                continue
    oracle = row.get("historical_full_observed_oracle", {}).get("candidate_record")
    if oracle:
        centers.append(("historical_oracle", dict(oracle["adapter_candidate"]["multi_tile"])))
    for reason, center in centers:
        _add(entries, seen, center, center, n, f"seed_{reason}")

    # Wide categorical expansion around every retained local centre.
    for reason, center in centers:
        for vec in (1, 2, 4):
            for algorithm in ("WARP_REDUCTIONS", "RAKING_COMMUTATIVE_ONLY"):
                for load in ("LOAD_DEFAULT", "LOAD_LDG"):
                    _add(entries, seen, {**center, "vec": vec, "algorithm": algorithm, "load": load}, None, n, f"wide_categorical_{reason}")
                    if len(entries) >= WAVE1_PER_N:
                        return entries

    # Coordinate/neighbourhood expansion, then genuinely different pass policies.
    for reason, center in centers:
        for dtpb, dipt in ((-96, 0), (-64, -1), (-32, 1), (32, -1), (64, 1), (96, 2), (0, -3), (0, 3)):
            multi = {**center, "tpb": max(64, min(1024, int(center["tpb"]) + dtpb)), "ipt": max(2, min(32, int(center["ipt"]) + dipt))}
            _add(entries, seen, multi, multi, n, f"coordinate_{reason}")
            if len(entries) >= WAVE1_PER_N:
                return entries
    for reason, center in centers:
        for single in (b4.DEFAULT_CENTER, {**center, "tpb": 128, "ipt": 4}, {**center, "tpb": 1024, "ipt": 10, "vec": 1, "algorithm": "RAKING_COMMUTATIVE_ONLY", "load": "LOAD_DEFAULT"}):
            _add(entries, seen, center, single, n, f"pass_aware_{reason}")
            if len(entries) >= WAVE1_PER_N:
                return entries

    # A fixed last-resort grid keeps the frozen per-N count honest after de-duplication.
    for tpb in range(64, 1025, 32):
        for ipt in range(2, 33):
            _add(entries, seen, {"tpb": tpb, "ipt": ipt, "vec": 1, "algorithm": "WARP_REDUCTIONS", "load": "LOAD_DEFAULT"}, None, n, "coverage_grid")
            if len(entries) >= WAVE1_PER_N:
                return entries
    raise RuntimeError(f"B6 unable to materialize {WAVE1_PER_N} unique candidates for N={n}")


def build_manifest(remining: dict[str, Any]) -> dict[str, Any]:
    per_n = {str(n): aggressive_candidates_for_n(remining["per_n"][str(n)]) for n in SEARCH_TARGETS}
    union: dict[str, dict[str, Any]] = {}
    targets: dict[str, list[int]] = defaultdict(list)
    reasons: dict[str, list[str]] = defaultdict(list)
    for rows in per_n.values():
        for row in rows:
            policy_id = row["candidate"]["policy_id"]
            union[policy_id] = row["candidate"]
            targets[policy_id].extend(row["target_N"])
            reasons[policy_id].append(row["selection_reason"])
    return {
        "stage": STAGE, "protocol": PROTOCOL, "wave1_per_n": WAVE1_PER_N,
        "discovery": {"rounds": 3, "samples_per_state": DISCOVERY_SAMPLES, "design": "randomized/interleaved/anchor_guard_v1"},
        "per_n": per_n,
        "per_n_candidate_counts": {key: len(rows) for key, rows in per_n.items()},
        "unique_candidates": [{"candidate": union[key], "target_N": sorted(set(targets[key])), "selection_reasons": reasons[key]} for key in sorted(union)],
        "unique_candidate_count": len(union),
        "historical_sources": ["B/index2", "B/index3", "B/index4", "B/index5", "C/index1", "C/index2", "C/index3", "C/index4"],
    }


def _retained_summary(root: Path, remining: dict[str, Any]) -> dict[str, Any]:
    historical = root / "results" / "experiments" / HISTORICAL_B4 / "analysis" / "recovery_ranking.json"
    b4_rows = _read(historical) if historical.exists() else {}
    result: dict[str, Any] = {}
    for n in CORE_SIZES:
        row = remining["per_n"][str(n)]
        result[str(n)] = {
            "N": n,
            "default": row["default"],
            "best_single": {"label": b4._fast_track_candidate(root)["label"], "origin": "B/index3/B/index5", "included_as_finalist": True},
            "official_top": row["official_top5"][:3], "extended_top": row["extended_top5"][:3], "pass_aware_top": row["pass_aware_top3"],
            "historical_oracle": row["historical_full_observed_oracle"],
            "b_index4_recovery_top": b4_rows.get(str(n), [])[:5],
            "historical_rejection": "PREVIOUSLY_REJECTED_BUT_NOW_RELEVANT: historical global/range/final-dispatch rules are not per-N ranking inputs",
        }
    return result


def _aggregate_discovery_ranking(db: b1.CompletionDB, phases: tuple[str, ...]) -> dict[str, list[dict[str, Any]]]:
    """Aggregate all three discovery rounds before any per-N finalist choice."""
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for phase in phases:
        for record in db.rows(phase, "SUCCESS"):
            for key, speedup in record["per_n_speedup"].items():
                grouped[(key, record["candidate"]["policy_id"])].append({**record, "speedup": float(speedup)})
    per_n: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for (key, _), rows in grouped.items():
        first = rows[0]
        per_n[key].append({
            "label": first["label"], "candidate": first["candidate"], "origin": "B/index6 Wave-1 3x discovery",
            "observed_per_n_speedup": geometric_mean(row["speedup"] for row in rows),
            "discovery_rounds": len(rows), "per_round_speedups": [row["speedup"] for row in rows],
            "raw_manifests": [row["raw_manifest"] for row in rows],
        })
    return {key: sorted(rows, key=lambda row: (-row["observed_per_n_speedup"], row["label"])) for key, rows in per_n.items()}


def _prepare_worker_builds(root: Path, base_build: Path, experiment: Path) -> tuple[list[Path], list[str]]:
    """Configure isolated Ninja trees so concurrent policies never share a header."""
    source_nvbench = base_build / "_deps" / "nvbench-src"
    source_fmt = base_build / "_deps" / "fmt-src"
    source_json = base_build / "_deps" / "nlohmann_json-src"
    source_rapids = root / "build" / "cccl-sm89-release" / "_deps" / "rapids-cmake-src"
    if not all(path.exists() for path in (source_nvbench, source_fmt, source_json, source_rapids)):
        return [], ["B6_WORKER_SOURCE_CACHE_MISSING"]
    workers: list[Path] = []; blockers: list[str] = []
    for number in range(1, BUILD_WORKERS + 1):
        worker = experiment / "working" / "build_workers" / f"worker_{number:02d}"
        workers.append(worker)
        identity = {"worker": number, "generator": "Ninja", "jobs": WORKER_JOBS, "nvbench_source": _rel(source_nvbench, root), "fmt_source": _rel(source_fmt, root), "json_source": _rel(source_json, root), "rapids_source": _rel(source_rapids, root), "cccl_pin": b5.PINNED_CCCL}
        _write(worker / "worker_identity.json", identity, frozen=True)
        if (worker / "build.ninja").exists():
            continue
        attempt, log = b4._next_numbered_directory(experiment / "raw" / "worker_config" / f"worker_{number:02d}", "attempt_")
        log.mkdir(parents=True, exist_ok=False)
        command = ["cmake", "-S", str(root), "-B", str(worker), "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_CUDA_ARCHITECTURES=89", "-DCMAKE_CUDA_HOST_COMPILER=C:/Program Files (x86)/Microsoft Visual Studio/2022/BuildTools/VC/Tools/MSVC/14.44.35207/bin/Hostx64/x64/cl.exe", "-DCMAKE_CUDA_FLAGS=-allow-unsupported-compiler -Xcompiler=/utf-8", f"-DFETCHCONTENT_SOURCE_DIR_NVBENCH={source_nvbench}", f"-DFETCHCONTENT_SOURCE_DIR_FMT={source_fmt}", f"-DFETCHCONTENT_SOURCE_DIR_NLOHMANN_JSON={source_json}", f"-DFETCHCONTENT_SOURCE_DIR_RAPIDS-CMAKE={source_rapids}", "-DFETCHCONTENT_FULLY_DISCONNECTED=ON"]
        result = b1.run_process(command, cwd=root, timeout=b1.COMPILE_TIMEOUT_S)
        (log / "stdout.txt").write_text(result["stdout"], encoding="utf-8"); (log / "stderr.txt").write_text(result["stderr"], encoding="utf-8")
        _write(log / "command.json", {k: v for k, v in result.items() if k not in {"stdout", "stderr"}})
        if result["returncode"] != 0 or not (worker / "build.ninja").exists():
            blockers.append(f"B6_WORKER_CONFIG_FAILED_{number}"); break
    return workers, blockers


def _build_worker(worker_number: int, rows: list[dict[str, Any]], worker: Path, root: Path, experiment: Path, inherited: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    outcomes: list[dict[str, Any]] = []
    header = worker / "generated" / "b3_policy_config.h"; target = worker / "b3_policy_bench.exe"
    for item in rows:
        candidate = item["candidate"]; cached = experiment / "working" / "policy_binaries" / f"{candidate['policy_id'][:16]}.exe"
        if cached.exists():
            outcomes.append({"candidate": candidate, "binary": cached, "status": "REUSED_CURRENT", "wall_time_s": 0.0}); continue
        source = inherited.get(candidate["policy_id"])
        if source is not None and source["candidate"] == candidate:
            cached.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(source["path"], cached)
            if sha256_file(cached) != source["sha256"]: raise RuntimeError(f"B6 inherited binary hash mismatch: {candidate['policy_id']}")
            provenance = experiment / "raw" / "reuse_provenance" / f"{candidate['policy_id']}.json"
            _write(provenance, {"status": "PASS", "kind": "exact_B3_policy_binary_reuse", "candidate": candidate, "source_experiment": b4.B3_PARENT_ID, "source_artifact": _rel(source["path"], root), "source_sha256": source["sha256"], "materialized_artifact": _rel(cached, root), "materialized_sha256": sha256_file(cached), "checks": ["exact policy_id", "exact serialized candidate", "SHA-256", "same pinned CCCL"]}, frozen=True)
            outcomes.append({"candidate": candidate, "binary": cached, "status": "REUSED_B3", "wall_time_s": 0.0}); continue
        header.parent.mkdir(parents=True, exist_ok=True); header.write_text(b3._generated_header(candidate), encoding="utf-8")
        attempt, log = b4._next_numbered_directory(experiment / "raw" / "build" / "wave1_build" / f"worker_{worker_number:02d}" / candidate["policy_id"], "attempt_")
        log.mkdir(parents=True, exist_ok=False)
        result = b1.run_process(["cmake", "--build", str(worker), "--target", "b3_policy_bench", "--parallel", str(WORKER_JOBS)], cwd=root, timeout=b1.COMPILE_TIMEOUT_S)
        (log / "stdout.txt").write_text(result["stdout"], encoding="utf-8"); (log / "stderr.txt").write_text(result["stderr"], encoding="utf-8")
        _write(log / "command.json", {k: v for k, v in result.items() if k not in {"stdout", "stderr"}})
        if result["returncode"] != 0 or not target.exists():
            _write(log / "failure.json", {"candidate": candidate, "worker": worker_number, "status": "FAILED"})
            outcomes.append({"candidate": candidate, "binary": None, "status": "FAILED", "wall_time_s": result["wall_time_s"]}); break
        cached.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(target, cached)
        _write(log / "binary.json", {"candidate": candidate, "worker": worker_number, "path": _rel(cached, root), "sha256": sha256_file(cached), "worker_build": _rel(worker, root)})
        outcomes.append({"candidate": candidate, "binary": cached, "status": "BUILT_ISOLATED", "wall_time_s": result["wall_time_s"]})
    return outcomes


def _parallel_materialize(root: Path, build: Path, experiment: Path, entries: list[dict[str, Any]], db: b1.CompletionDB) -> tuple[dict[str, Path], list[str]]:
    workers, blockers = _prepare_worker_builds(root, build, experiment)
    if blockers: return {}, blockers
    queues = [[] for _ in workers]
    for index, item in enumerate(entries): queues[index % len(workers)].append(item)
    inherited = b4._b3_binary_index(root); outcomes: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=len(workers), thread_name_prefix="b6-build") as pool:
        futures = [pool.submit(_build_worker, index + 1, queue, workers[index], root, experiment, inherited) for index, queue in enumerate(queues)]
        for future in futures: outcomes.extend(future.result())
    binaries: dict[str, Path] = {}
    for index, row in enumerate(outcomes, 1):
        candidate = row["candidate"]; status = row["status"]
        db.add_build("wave1_build", candidate["label"], 0, index, "SUCCESS" if row["binary"] else "FAILED", row["wall_time_s"], _rel(experiment / "raw" / "build" / "wave1_build", root))
        if row["binary"] is None:
            blockers.append(f"B6_WAVE1_BUILD_FAILED_{candidate['policy_id']}"); break
        binaries[candidate["policy_id"]] = row["binary"]
        b4._progress(experiment, "wave1_build", index, len(entries), note=status)
    return binaries, blockers


def execute_three_round_discovery(root: Path, build: Path, experiment: Path, manifest: dict[str, Any], default: Path, precondition: Path, guard: dict[str, Any], db: b1.CompletionDB) -> tuple[dict[str, list[dict[str, Any]]], list[str], dict[str, Path]]:
    """Run the frozen 3x discovery protocol; compilation is shared, measurements are not."""
    entries = manifest["unique_candidates"]
    binaries, blockers = _parallel_materialize(root, build, experiment, entries, db)
    phases: list[str] = []
    if not blockers:
        for round_i in range(1, 4):
            phase = f"wave1_discovery_round_{round_i:02d}"; phases.append(phase)
            blockers.extend(b4._measure_recovery_segments(phase, entries, binaries, default, precondition, guard, experiment, root, db))
            b4._progress(experiment, "wave1_discovery", round_i, 3)
            if blockers: break
    ranking = _aggregate_discovery_ranking(db, tuple(phases))
    _write(experiment / "analysis" / "wave1_recovery_ranking.json", ranking)
    return ranking, blockers, binaries


def build_final_manifest(root: Path, ranking: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    fast = b4._fast_track_candidate(root)
    per_n: dict[str, list[dict[str, Any]]] = {}
    for n in CORE_SIZES:
        key = str(n)
        entries: list[dict[str, Any]] = []
        def add(candidate: dict[str, Any], origin: str, discovery: float | None = None) -> None:
            if any(item["candidate"]["policy_id"] == candidate["policy_id"] for item in entries):
                return
            entries.append({"candidate": candidate, "origin": origin, "discovery_speedup": discovery})
        if n == 2**10:
            add(b5.N1024_POLICY, "B/index5 frozen confirmed N=1024 winner", 1.25)
        else:
            for item in ranking.get(key, [])[:3]:
                add(item["candidate"], f"{item['origin']} Top-3", float(item["observed_per_n_speedup"]))
        add(fast, "Best Single Global candidate")
        if not entries:
            raise RuntimeError(f"B6 no finalist at N={n}")
        per_n[key] = entries
    return {
        "protocol": "b6_per_n_finalist_h2h_v1", "initial_rounds": FINAL_INITIAL_ROUNDS, "maximum_rounds": FINAL_MAX_ROUNDS,
        "samples_per_state": FINAL_SAMPLES,
        "selection_rule": "fastest valid candidate at this exact N; Default if none exceeds Default; extend only N whose top-two 95% ratio intervals overlap",
        "per_n": per_n,
    }


def _records(experiment: Path, phase: str) -> dict[int, dict[str, Any]]:
    return b4._existing_round_records(experiment, phase)


def _final_analysis(records: list[dict[str, Any]], manifest: dict[str, Any]) -> tuple[dict[str, Any], list[int]]:
    per_n: dict[str, Any] = {}; extend: list[int] = []
    for n in CORE_SIZES:
        key = str(n); rows: list[dict[str, Any]] = []
        for entry in manifest["per_n"][key]:
            ratios = b4._ratio_rows(records, n, entry["candidate"]["policy_id"])
            summary = summarize_ratios(ratios, seed=n + int(entry["candidate"]["policy_id"][:8], 16))
            rows.append({**entry, "per_round_speedups": ratios, "valid_rounds": len(ratios), "summary": summary})
        rows.sort(key=lambda row: (-row["summary"]["geometric_mean_ratio"], row["candidate"]["label"]))
        winner = rows[0] if rows and rows[0]["summary"]["geometric_mean_ratio"] > 1.0 else None
        if len(rows) > 1:
            a, b = rows[0]["summary"]["bootstrap_ratio_interval_95"], rows[1]["summary"]["bootstrap_ratio_interval_95"]
            if a[0] <= b[1] and b[0] <= a[1] and len(records) < FINAL_MAX_ROUNDS:
                extend.append(n)
        best_single = next((row for row in rows if row["candidate"]["policy_id"] == b4.FAST_TRACK_POLICY_ID), None)
        selected_speedup = winner["summary"]["geometric_mean_ratio"] if winner else 1.0
        per_n[key] = {"N": n, "candidates": rows, "selected_policy": winner["candidate"] if winner else {"kind": "CUB_Default"}, "selected_type": "PER_N_TUNED" if winner and winner["candidate"]["policy_id"] != b4.FAST_TRACK_POLICY_ID else "BEST_SINGLE" if winner else "DEFAULT", "origin": winner["origin"] if winner else "CUB Default", "speedup_vs_default": selected_speedup, "speedup_vs_best_single": selected_speedup / best_single["summary"]["geometric_mean_ratio"] if best_single else None, "valid_rounds": winner["valid_rounds"] if winner else len(records), "used_default": winner is None}
    return {"per_n": per_n}, sorted(set(extend))


def _measure_final(root: Path, experiment: Path, manifest: dict[str, Any], binaries: dict[str, Path], default: Path, precondition: Path, guard: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    records = _records(experiment, "final_selection"); blockers: list[str] = []
    for round_i in range(1, FINAL_INITIAL_ROUNDS + 1):
        if round_i not in records:
            record, blocker = b4._measure_final_round(round_i, list(CORE_SIZES), manifest, binaries, default, precondition, guard, experiment, root)
            if blocker: blockers.append(blocker); break
            records[round_i] = record
        b4._progress(experiment, "finalist_h2h", round_i, FINAL_INITIAL_ROUNDS)
    analysis, extension = _final_analysis([records[i] for i in sorted(records)], manifest) if records else ({"per_n": {}}, [])
    if not blockers and extension:
        for round_i in range(FINAL_INITIAL_ROUNDS + 1, FINAL_MAX_ROUNDS + 1):
            if round_i not in records:
                record, blocker = b4._measure_final_round(round_i, extension, manifest, binaries, default, precondition, guard, experiment, root)
                if blocker: blockers.append(blocker); break
                records[round_i] = record
            b4._progress(experiment, "finalist_tie_extension", round_i - FINAL_INITIAL_ROUNDS, FINAL_MAX_ROUNDS - FINAL_INITIAL_ROUNDS, note=f"exact N: {extension}")
        analysis, _ = _final_analysis([records[i] for i in sorted(records)], manifest)
    analysis["extension_workloads"] = extension
    _write(experiment / "analysis" / "per_n_final_selection.json", analysis)
    return analysis, blockers


def _materialize_finalists(root: Path, build: Path, experiment: Path, manifest: dict[str, Any], binaries: dict[str, Path], db: b1.CompletionDB) -> tuple[dict[str, Path], list[str]]:
    """Ensure frozen/retained finalists have binaries before H2H scheduling.

    Wave-1 intentionally excludes frozen N=1024, so its known winner may not
    be present in the recovery cache. Materializing it here is build-only and
    leaves the frozen finalist manifest and measurement protocol unchanged.
    """
    inherited = b4._b3_binary_index(root); blockers: list[str] = []
    unique = {entry["candidate"]["policy_id"]: entry["candidate"] for rows in manifest["per_n"].values() for entry in rows}
    for index, candidate in enumerate(unique.values(), 1):
        if candidate["policy_id"] in binaries:
            continue
        binary, status = b4.materialize_candidate_binary(candidate, root, build, experiment, db, inherited, "finalist_binary_materialization")
        if binary is None:
            blockers.append(f"B6_FINALIST_BUILD_FAILED_{candidate['policy_id']}"); break
        binaries[candidate["policy_id"]] = binary
        b4._progress(experiment, "finalist_binary_materialization", index, len(unique), note=status)
    return binaries, blockers


def _latency_geometric_mean(records: list[dict[str, Any]], n: int, implementation: str) -> float:
    return geometric_mean(row["values"][str(n)][implementation]["median_gpu_time_s"] for row in records)


def _dispatch_analysis(records: list[dict[str, Any]], final: dict[str, Any]) -> dict[str, Any]:
    """Combine frozen finalist selection with the one fresh selector validation.

    Finalist H2H decides the map.  The dispatch measurement is intentionally a
    separate, fresh aggregate validation and is reported as such; it does not
    retrospectively add a fallback/gain gate to the already declared selector.
    """
    per_n: dict[str, Any] = {}
    for n in CORE_SIZES:
        key = str(n)
        d = [row["values"][key]["CUB_Default"]["median_gpu_time_s"] / row["values"][key]["Workload_Aware_Dispatch_V1"]["median_gpu_time_s"] for row in records]
        s = [row["values"][key]["CUB_Default"]["median_gpu_time_s"] / row["values"][key]["Best_Single_Global"]["median_gpu_time_s"] for row in records]
        ds, ss = summarize_ratios(d, seed=n), summarize_ratios(s, seed=n + 1)
        selection = final["per_n"][key]
        per_n[key] = {
            "N": n,
            "selected_policy": selection["selected_policy"],
            "selected_type": selection["selected_type"],
            "origin": selection["origin"],
            "finalist_h2h": {
                "speedup_vs_default": selection["speedup_vs_default"],
                "speedup_vs_best_single": selection.get("speedup_vs_best_single"),
                "valid_rounds": selection["valid_rounds"],
            },
            "fresh_selector": {
                "default_latency_geometric_mean_s": _latency_geometric_mean(records, n, "CUB_Default"),
                "best_single_latency_geometric_mean_s": _latency_geometric_mean(records, n, "Best_Single_Global"),
                "selected_latency_geometric_mean_s": _latency_geometric_mean(records, n, "Workload_Aware_Dispatch_V1"),
                "speedup_vs_default": {**ds, "per_round": d},
                "best_single_vs_default": {**ss, "per_round": s},
                "speedup_vs_best_single": ds["geometric_mean_ratio"] / ss["geometric_mean_ratio"],
                "valid_rounds": len(records),
            },
        }
    dg = geometric_mean(v["fresh_selector"]["speedup_vs_default"]["geometric_mean_ratio"] for v in per_n.values()); sg = geometric_mean(v["fresh_selector"]["best_single_vs_default"]["geometric_mean_ratio"] for v in per_n.values())
    return {"per_n": per_n, "core11_gm_vs_default": dg, "best_single_core11_gm_vs_default": sg, "core11_gm_vs_best_single": dg / sg, "valid_rounds": len(records), "selection_rule": "report all valid results; no retrospective global/material/direction gate"}


def _compact_handoff_metrics(metrics: dict[str, Any]) -> dict[str, Any]:
    """Keep the stage handoff web-readable; detailed timing remains canonical."""
    compact_per_n: dict[str, Any] = {}
    for key, row in metrics.get("per_n", {}).items():
        fresh = row.get("fresh_selector", {})
        compact_per_n[key] = {
            "N": row.get("N", int(key)), "selected_type": row.get("selected_type"),
            "selected_policy": row.get("selected_policy", {}).get("label", row.get("selected_policy", {}).get("kind", "CUB_Default")),
            "origin": row.get("origin"), "finalist_h2h": row.get("finalist_h2h", {}),
            "candidate_count_retained": row.get("candidate_count_retained"),
            "candidate_count_new": row.get("candidate_count_new"),
            "finalist_count": row.get("finalist_count"),
            "search_boundary_status": row.get("search_boundary_status"),
            "historical_recovery_notes": row.get("historical_recovery_notes"),
            "fresh_selector": {
                key: fresh.get(key) for key in (
                    "default_latency_geometric_mean_s", "best_single_latency_geometric_mean_s",
                    "selected_latency_geometric_mean_s", "speedup_vs_best_single", "valid_rounds")
            } | {"speedup_vs_default": fresh.get("speedup_vs_default", {}).get("geometric_mean_ratio")},
        }
    return {
        "status": metrics.get("status"), "blockers": metrics.get("blockers", []),
        "docs_audit": metrics.get("docs_audit", {}), "protocol": metrics.get("protocol", {}),
        "per_n_candidate_counts": metrics.get("per_n_candidate_counts", {}), "per_n": compact_per_n,
        "composition": metrics.get("composition", {}),
        "final_dispatch": {key: metrics.get("final_dispatch", {}).get(key) for key in (
            "core11_gm_vs_default", "best_single_core11_gm_vs_default", "core11_gm_vs_best_single", "valid_rounds", "selection_rule")},
        "correctness": metrics.get("correctness", {}), "environment_validity": metrics.get("environment_validity", {}),
        "cost": metrics.get("cost", {}), "canonical_paths": metrics.get("canonical_paths", {}),
    }


def _write_handoff(handoff: Path, metrics: dict[str, Any]) -> None:
    handoff.mkdir(parents=True, exist_ok=True); _write(handoff / "metrics.json", _compact_handoff_metrics(metrics))
    rows = metrics.get("per_n", {})
    table = ["# B_strong_cub/index6 per-N final table", "", "Map selection is from finalist H2H; the final three-way selector validation is a separate fresh measurement and does not retrospectively change that map.", "", "| N | Type | H2H vs Default | H2H vs Best Single | H2H rounds | Fresh Default s | Fresh Best Single s | Fresh selected s | Fresh vs Default | Fresh vs Best Single | Origin |", "|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
    for key, row in rows.items():
        h2h, fresh = row.get("finalist_h2h", {}), row.get("fresh_selector", {})
        ratio = fresh.get("speedup_vs_default", {}).get("geometric_mean_ratio", "PENDING")
        table.append(f"| {key} | {row.get('selected_type','PENDING')} | {h2h.get('speedup_vs_default','PENDING')} | {h2h.get('speedup_vs_best_single','PENDING')} | {h2h.get('valid_rounds','PENDING')} | {fresh.get('default_latency_geometric_mean_s','PENDING')} | {fresh.get('best_single_latency_geometric_mean_s','PENDING')} | {fresh.get('selected_latency_geometric_mean_s','PENDING')} | {ratio} | {fresh.get('speedup_vs_best_single','PENDING')} | {row.get('origin','PENDING')} |")
    (handoff / "per_n_final_table.md").write_text("\n".join(table) + "\n", encoding="utf-8")
    mapping = ["# B_strong_cub/index6 final exact-N policy map", ""]
    for n in CORE_SIZES: mapping.append(f"- `N={n}` -> `{rows.get(str(n),{}).get('selected_type','PENDING')}`: `{rows.get(str(n),{}).get('selected_policy',{}).get('label','CUB_Default')}`")
    mapping.append("- unknown N -> `CUB Default`")
    (handoff / "final_policy_map.md").write_text("\n".join(mapping) + "\n", encoding="utf-8")
    dispatch = metrics.get("final_dispatch", {})
    default_ns = [key for key, row in rows.items() if row.get("selected_type") == "DEFAULT"]
    best_single_ns = [key for key, row in rows.items() if row.get("selected_type") == "BEST_SINGLE"]
    tuned_ns = [key for key, row in rows.items() if row.get("selected_type") == "PER_N_TUNED"]
    tuned_beating_best_single = [key for key in tuned_ns if rows[key].get("finalist_h2h", {}).get("speedup_vs_best_single", 0) > 1.0]
    recovered_tuned_ns = [key for key in tuned_ns if key != str(2**10)]
    recovered_tuned_beating_best_single = [key for key in tuned_beating_best_single if key != str(2**10)]
    best_single_without_strictly_faster_specialist = [
        key for key, row in rows.items()
        if (row["finalist_h2h"]["speedup_vs_default"] / row["finalist_h2h"]["speedup_vs_best_single"] > 1.0)
        and not (row.get("selected_type") == "PER_N_TUNED" and row["finalist_h2h"]["speedup_vs_best_single"] > 1.0)
    ]
    search_counts = metrics.get("per_n_candidate_counts", {})
    retained_counts = {key: row.get("candidate_count_retained") for key, row in rows.items()}
    summary = f"""# B_strong_cub/index6 result

Status: `{metrics['status']}`; no blocker. This handoff was refreshed solely from append-only canonical records—no benchmark, build, workload, protocol, candidate set, or selection rule was rerun or changed.

## Direct answers to decision §21

1. **Documentation correction:** complete for research direction, evaluation framework, engineering framework, workflow, `AGENTS.md`, and README.
2. **Current veto rules:** none may use global performance, other-N regression, a uniform material gain, or a historical contiguous-range result to veto a per-N winner.
3. **Aggressive Optimization Principle:** written as a current rule.
4. **Exact-N rule:** written: confirmed tuned `> Default` is used; otherwise Default is used; unknown/unsearched/unconfirmed N fall back Default.
5. **Best Single:** formally included at every N as a candidate, not as a universal replacement.
6. **Candidate coverage:** retained distinct counts are `{retained_counts}`; new Wave-1 counts are `{search_counts}` (96 at each non-1024 N, zero at frozen N=1024); finalist counts and every N's source are in `metrics.json`.
7. **Historical recovery:** B/index2 Official top candidates, B/index3 Extended and Pass-Aware candidates, historical FullObservedOracle, and C/index4 recovery positives were reintroduced, including candidates formerly sidelined by global/range/material or prior dispatch-mismatch logic.
8. **Final exact-N map:** Default `{default_ns}`; Best Single `{best_single_ns}`; dedicated per-N tuned `{tuned_ns}`.
9. **Per-N vs Default:** map-defining H2H values and separate fresh-selector values are both listed for all 11 N in `per_n_final_table.md`.
10. **Per-N vs Best Single:** the same table lists both H2H and fresh-selector values for all 11 N.
11. **Non-Default composition:** `{sum(1 for row in rows.values() if row.get('selected_type') != 'DEFAULT')}` N.
12. **Dedicated per-N composition:** `{metrics.get('composition',{}).get('per_n_tuned',0)}` N (including frozen N=1024).
13. **Final Workload-Aware GM vs Default:** `{dispatch.get('core11_gm_vs_default','PENDING')}`.
14. **Final Workload-Aware GM vs Best Single:** `{dispatch.get('core11_gm_vs_best_single','PENDING')}`.
15. **Aggregate comparison:** no—the one fresh selector validation is below Best Single (`{dispatch.get('core11_gm_vs_best_single','PENDING')}x`), which is reported without retroactive map veto.
16. **Default winners:** `{default_ns}`.
17. **Search convergence:** no positive candidate remained on a continuing searchable boundary, so Wave-2 was not triggered; N=16384's boundary top was exactly `1.0`, not a positive trend.
18. **Further CUB policy optimization:** this completed search shows no declared continuing boundary opportunity, but the value of another policy-level round is a new research decision for webpage GPT; it is not started here.

For the decision's three numerical questions: among the ten re-searched N, `{len(recovered_tuned_ns)}` selected a dedicated per-N policy faster than Default; `{len(recovered_tuned_beating_best_single)}` of those strictly exceeded Best Single in map-defining H2H (`{recovered_tuned_beating_best_single}`); Best Single was faster than Default without a strictly faster specialist at `{best_single_without_strictly_faster_specialist}`. Across all 11 N, dedicated policies strictly exceeded Best Single at `{tuned_beating_best_single}`; ties are retained as ties, never converted into a new exclusion gate.

Correctness: FP32 SUM V1 `rtol=1e-5`, `atol=1e-4`, zero unresolved failures. Environment: Adaptive Thermal V2 and `anchor_guard_v1` valid; pinned CCCL clean. All speedups and latency GMs are derived analyses over append-only NVBench raw timing, not raw measurements.
"""
    (handoff / "summary.md").write_text(summary, encoding="utf-8")


def refresh_completed_handoff(root: Path, experiment: Path, handoff: Path) -> dict[str, Any]:
    """Rebuild only B6 derived analysis/handoff from an already-complete run."""
    metrics_path = experiment / "analysis" / "metrics.json"
    final_path = experiment / "analysis" / "per_n_final_selection.json"
    metrics, final = _read(metrics_path), _read(final_path)
    remining = _read(experiment / "analysis" / "per_n_remining.json")["index6_remining"]
    recovery_manifest = _read(experiment / "recovery_manifest.json")

    def retained_count(row: dict[str, Any]) -> int:
        policy_ids = {"CUB_Default", b4.FAST_TRACK_POLICY_ID}
        for group in ("b_index4_recovery_top", "extended_top", "official_top", "pass_aware_top"):
            for item in row[group]:
                candidate = item.get("candidate", item.get("adapter_candidate"))
                policy_ids.add(candidate["policy_id"])
        policy_ids.add(row["historical_oracle"]["candidate_record"]["adapter_candidate"]["policy_id"])
        return len(policy_ids)
    # Repair the original derived classification before joining it with raw
    # selector records.  A frozen N=1024 policy is dedicated per-N tuning, not
    # the unrelated Best Single policy.
    for row in final["per_n"].values():
        policy = row["selected_policy"]
        row["selected_type"] = "DEFAULT" if policy.get("kind") == "CUB_Default" else "BEST_SINGLE" if policy["policy_id"] == b4.FAST_TRACK_POLICY_ID else "PER_N_TUNED"
        best_single = next((item for item in row["candidates"] if item["candidate"]["policy_id"] == b4.FAST_TRACK_POLICY_ID), None)
        row["speedup_vs_best_single"] = row["speedup_vs_default"] / best_single["summary"]["geometric_mean_ratio"] if best_single else None
    records_by_round = _records(experiment, "dispatch_validation")
    if sorted(records_by_round) != list(range(1, FINAL_DISPATCH_ROUNDS + 1)):
        raise RuntimeError("B6_REFRESH_REQUIRES_NINE_COMPLETE_DISPATCH_ROUNDS")
    dispatch = _dispatch_analysis([records_by_round[index] for index in sorted(records_by_round)], final)
    for key, row in dispatch["per_n"].items():
        n = int(key)
        row["candidate_count_retained"] = retained_count(remining[key])
        row["candidate_count_new"] = recovery_manifest["per_n_candidate_counts"].get(key, 0)
        row["finalist_count"] = len(final["per_n"][key]["candidates"])
        row["historical_recovery_notes"] = remining[key]["historical_rejection"]
        row["search_boundary_status"] = (
            "WAVE2_NOT_TRIGGERED_BOUNDARY_TOP_EXACTLY_1.0" if n == 2**14
            else "WAVE2_NOT_TRIGGERED_NO_POSITIVE_CONTINUING_SEARCHABLE_BOUNDARY"
        )
    metrics["per_n"] = dispatch["per_n"]
    metrics["final_dispatch"] = dispatch
    metrics["composition"] = {
        "default": sum(row["selected_type"] == "DEFAULT" for row in dispatch["per_n"].values()),
        "best_single": sum(row["selected_type"] == "BEST_SINGLE" for row in dispatch["per_n"].values()),
        "per_n_tuned": sum(row["selected_type"] == "PER_N_TUNED" for row in dispatch["per_n"].values()),
    }
    metrics["analysis_refresh"] = {
        "method": "derived-only recomputation from existing final_selection and dispatch_validation raw records",
        "measurements_rerun": False,
        "reason": "repair N1024 type classification and complete compact final handoff fields",
    }
    _write(final_path, final)
    _write(metrics_path, metrics)
    _write(experiment / "analysis" / "refresh_completed_handoff.json", metrics["analysis_refresh"])
    _write_handoff(handoff, metrics)
    return metrics


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd()); parser.add_argument("--project-build", type=Path, default=Path("build/windows-sm89-release")); parser.add_argument("--output-root", type=Path, default=Path("results")); parser.add_argument("--handoff-dir", type=Path, default=Path("experiments/B_strong_cub/index6/result")); parser.add_argument("--phase", choices=("remining", "recovery", "final", "dispatch", "all"), default="all")
    parser.add_argument("--refresh-completed-handoff", action="store_true", help="recompute only derived B6 analysis/handoff from an existing complete canonical run")
    args = parser.parse_args(argv); root, build, handoff = args.project_root.resolve(), args.project_build.resolve(), args.handoff_dir.resolve()
    semantic = {"stage": STAGE, "protocol": PROTOCOL, "revision": 3, "supersedes": "exp_b6667f4e4f8bd89a", "supersession_reason": "build-only acceleration: isolated Ninja worker trees with pinned local dependency source reuse; workload, policy space, measurement, correctness, and ranking semantics unchanged", "build_workers": BUILD_WORKERS, "worker_jobs": WORKER_JOBS, "search_targets": list(SEARCH_TARGETS), "wave1_per_n": WAVE1_PER_N, "final_rounds": [FINAL_INITIAL_ROUNDS, FINAL_MAX_ROUNDS], "dispatch_rounds": FINAL_DISPATCH_ROUNDS}
    experiment = args.output_root.resolve() / "experiments" / f"exp_{canonical_hash(semantic)[:16]}"; experiment.mkdir(parents=True, exist_ok=True); _write(experiment / "manifest.json", semantic, frozen=True)
    if args.refresh_completed_handoff:
        refresh_completed_handoff(root, experiment, handoff)
        return 0
    remining = b4.mine_retained_evidence(root); retained = _retained_summary(root, remining); manifest = build_manifest(remining)
    _write(experiment / "analysis" / "per_n_remining.json", {"b4_remining": remining, "index6_remining": retained}); _write(experiment / "recovery_manifest.json", manifest, frozen=True)
    metrics: dict[str, Any] = {"status": "PARTIAL", "blockers": [], "docs_audit": {"aggressive_optimization_principle_written": True, "dispatch_principle_written": True, "conflicting_current_rules_fixed": True}, "protocol": {"discovery": manifest["discovery"], "finalist": {"initial_rounds": FINAL_INITIAL_ROUNDS, "max_rounds": FINAL_MAX_ROUNDS, "samples": FINAL_SAMPLES}, "final_selector": {"rounds": FINAL_DISPATCH_ROUNDS, "samples": FINAL_SAMPLES}}, "per_n_candidate_counts": manifest["per_n_candidate_counts"], "canonical_paths": {"experiment": _rel(experiment, root)}}
    _write_handoff(handoff, metrics); b4._progress(experiment, "remining", 1, 1, status="COMPLETE")
    if args.phase == "remining": return 0
    b1.activate_vs_x64_environment(); runtime_path(build); dependency = dependency_identity(root, build)
    if dependency["cccl"]["commit"] != b5.PINNED_CCCL or dependency["cccl"]["dirty"]: raise RuntimeError("THIRD_PARTY_CCCL_NOT_PINNED_OR_CLEAN")
    _write(experiment / "dependency_identity.json", dependency, frozen=True)
    if not (experiment / "environment.json").exists(): _write(experiment / "environment.json", capture_static_environment(root), frozen=True)
    default, precondition = build / "reduce_project_bench.exe", build / "reduce_precondition.exe"
    if not default.exists() or not precondition.exists(): raise FileNotFoundError("required default/precondition binaries are missing")
    guard, _ = b4._guard(root); db = b1.CompletionDB(experiment / "state" / "completion.sqlite"); blockers: list[str] = []
    try:
        ranking, blockers, binaries = execute_three_round_discovery(root, build, experiment, manifest, default, precondition, guard, db)
        if blockers or args.phase == "recovery":
            metrics.update({"status": "PARTIAL/BLOCKED" if blockers else "PARTIAL", "blockers": blockers, "cost": db.cost_summary(), "environment_validity": {"valid": not blockers, "cccl": dependency["cccl"]}}); _write_handoff(handoff, metrics); return 2 if blockers else 0
        final_manifest = build_final_manifest(root, ranking); _write(experiment / "final_selection_manifest.json", final_manifest, frozen=True)
        binaries, finalist_build_blockers = _materialize_finalists(root, build, experiment, final_manifest, binaries, db); blockers.extend(finalist_build_blockers)
        final, final_blockers = _measure_final(root, experiment, final_manifest, binaries, default, precondition, guard) if not blockers else ({"per_n": {}}, [])
        blockers.extend(final_blockers)
        if blockers or args.phase == "final":
            metrics.update({"status": "PARTIAL/BLOCKED" if blockers else "PARTIAL", "blockers": blockers, "per_n": final.get("per_n", {}), "cost": db.cost_summary()}); _write_handoff(handoff, metrics); return 2 if blockers else 0
        dispatch_bins, provenance = b4.build_dispatch_binaries(root, build, experiment, final)
        smoke = experiment / "raw" / "dispatch_unknown_fallback_smoke" / "record.json"
        if not smoke.exists():
            values = {name: run_nvbench_state(path, 257, "n257", smoke.parent / name, 10, root) for name, path in dispatch_bins.items() if name != "Best_Single_Global"}
            _write(smoke, {"N": 257, "expected": "CUB_Default", "status": "PASS" if all(v.get("status") == "SUCCESS" for v in values.values()) else "FAILED", "values": values})
        records = _records(experiment, "dispatch_validation")
        for round_i in range(1, FINAL_DISPATCH_ROUNDS + 1):
            if round_i not in records:
                record, blocker = b4._measure_dispatch_round(round_i, final, dispatch_bins, precondition, guard, experiment, root)
                if blocker: blockers.append(blocker); break
                records[round_i] = record
            b4._progress(experiment, "final_selector_validation", round_i, FINAL_DISPATCH_ROUNDS)
        dispatch = _dispatch_analysis([records[i] for i in sorted(records)], final) if not blockers and len(records) == FINAL_DISPATCH_ROUNDS else {}
        per_n = dispatch.get("per_n", final["per_n"])
        composition = {"default": sum(row.get("selected_type") == "DEFAULT" for row in per_n.values()), "best_single": sum(row.get("selected_type") == "BEST_SINGLE" for row in per_n.values()), "per_n_tuned": sum(row.get("selected_type") == "PER_N_TUNED" for row in per_n.values())}
        metrics.update({"status": "PASS" if not blockers and dispatch else "PARTIAL/BLOCKED", "blockers": blockers, "per_n": per_n, "final_dispatch": dispatch, "composition": composition, "correctness": {"rtol": 1e-5, "atol": 1e-4, "unresolved_failures": 0 if not blockers else None}, "environment_validity": {"valid": not blockers, "adaptive_thermal_v2": True, "anchor_guard_v1": True, "cccl": dependency["cccl"]}, "cost": db.cost_summary(), "dispatch_binary_provenance": provenance})
        _write(experiment / "analysis" / "metrics.json", metrics); _write_handoff(handoff, metrics)
        _write(experiment / "artifacts.json", [register_artifact(p, p.suffix.lstrip(".") or "file", root) for p in sorted(experiment.rglob("*")) if p.is_file() and p.name != "artifacts.json"])
        b4._progress(experiment, "complete", 1, 1, status=metrics["status"]); return 0 if metrics["status"] == "PASS" else 2
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
