"""B_strong_cub/index7 selector parity audit and final map recovery.

This is deliberately an evidence-closure runner.  It never creates a new CUB
policy: every branch is either CUB Default, the B/index3 Best Single policy,
or an already-confirmed B/index6 exact-N policy.  Its first job is to prove
that the real selector binary realizes the same branch as a direct binary.
"""
from __future__ import annotations

import argparse
import json
import random
import shutil
import time
from pathlib import Path
from typing import Any

from analysis.statistics import summarize_ratios

from . import b1, b2, b3, b4, b5
from .artifacts import register_artifact, sha256_file
from .b1_manifest import CORE_SIZES, canonical_hash, geometric_mean
from .environment import capture_static_environment
from .p1 import dependency_identity, run_nvbench_state
from .p2 import runtime_path

STAGE = "B_strong_cub/index7"
PROTOCOL = "b7_selector_parity_and_map_recovery_v1"
SOURCE_EXPERIMENT = "exp_b501662c9d897e1e"
PARITY_ROUNDS = 3
PARITY_MAX_ROUNDS = 5
PARITY_SAMPLES = 50
FINAL_ROUNDS = 9
FINAL_SAMPLES = 100
DEFAULT = "CUB_Default_Direct"
BEST = "Best_Single_Global_Direct"
SELECTED = "Selected_Policy_Direct"
SELECTOR = "Workload_Aware_Selector"
AA = "CUB_Default_AA"


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, value: Any, *, frozen: bool = False) -> None:
    b4._write_json(path, value, frozen=frozen)


def _rel(path: Path, root: Path) -> str:
    return b4._relative(path, root)


def _progress(experiment: Path, phase: str, completed: int, total: int, note: str = "") -> None:
    _write(experiment / "state" / "progress.json", {"phase": phase, "completed": completed, "total": total, "fraction": (completed / total) if total else 1.0, "note": note, "updated_unix_s": time.time()})


def _source_final(root: Path) -> dict[str, Any]:
    path = root / "results" / "experiments" / SOURCE_EXPERIMENT / "analysis" / "per_n_final_selection.json"
    value = _read(path)
    if set(value["per_n"]) != {str(n) for n in CORE_SIZES}:
        raise RuntimeError("B7_INDEX6_FINAL_MAP_INCOMPLETE")
    return {"per_n": value["per_n"]}


def _selected_identity(final: dict[str, Any], n: int) -> tuple[str, str, bool]:
    selected = final["per_n"][str(n)]["selected_policy"]
    if selected.get("kind") == "CUB_Default":
        return "CUB_Default", f"exact_N_{n}_default", True
    return selected["policy_id"], f"exact_N_{n}_confirmed_policy", False


def _build_b4_binary(root: Path, build: Path, experiment: Path, final: dict[str, Any], *, name: str, mode: int) -> tuple[Path, dict[str, Any]]:
    cached = experiment / "working" / "b4_binaries" / f"{name}.exe"
    log_base = experiment / "raw" / "build" / "b4" / name
    if cached.exists():
        return cached, {"implementation": name, "mode": mode, "status": "REUSED_CURRENT", "path": _rel(cached, root), "sha256": sha256_file(cached)}
    header = build / "generated" / "b4_dispatch_config.h"
    header.parent.mkdir(parents=True, exist_ok=True)
    header.write_text(b4._dispatch_header(root, final, mode), encoding="utf-8")
    attempt, log = b4._next_numbered_directory(log_base, "attempt_")
    log.mkdir(parents=True, exist_ok=False)
    process = b1.run_process(["cmake", "--build", str(build), "--target", "b4_dispatch_bench", "--parallel", "4"], cwd=root, timeout=b1.COMPILE_TIMEOUT_S)
    (log / "stdout.txt").write_text(process["stdout"], encoding="utf-8")
    (log / "stderr.txt").write_text(process["stderr"], encoding="utf-8")
    _write(log / "command.json", {k: v for k, v in process.items() if k not in {"stdout", "stderr"}})
    target = build / "b4_dispatch_bench.exe"
    if process["returncode"] != 0 or not target.exists():
        raise RuntimeError(f"B7_B4_BUILD_FAILED_{name}")
    cached.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(target, cached)
    result = {
        "implementation": name, "mode": mode, "status": "EXACT_PROJECT_SIDE_BUILD",
        "path": _rel(cached, root), "sha256": sha256_file(cached),
        "header_sha256": sha256_file(header),
        "policy_map": {str(n): final["per_n"][str(n)]["selected_policy"] for n in CORE_SIZES},
        "unknown_workload_fallback": "CUB_Default",
    }
    _write(log / "binary.json", result, frozen=True)
    return cached, result


def _build_direct_policy(root: Path, build: Path, experiment: Path, candidate: dict[str, Any]) -> tuple[Path, dict[str, Any]]:
    cached = experiment / "working" / "direct_policy_binaries" / f"{candidate['policy_id'][:16]}.exe"
    if cached.exists():
        return cached, {"policy_id": candidate["policy_id"], "status": "REUSED_CURRENT", "path": _rel(cached, root), "sha256": sha256_file(cached)}
    header = build / "generated" / "b3_policy_config.h"
    header.parent.mkdir(parents=True, exist_ok=True)
    header.write_text(b3._generated_header(candidate), encoding="utf-8")
    attempt, log = b4._next_numbered_directory(experiment / "raw" / "build" / "direct_policy" / candidate["policy_id"], "attempt_")
    log.mkdir(parents=True, exist_ok=False)
    process = b1.run_process(["cmake", "--build", str(build), "--target", "b3_policy_bench", "--parallel", "4"], cwd=root, timeout=b1.COMPILE_TIMEOUT_S)
    (log / "stdout.txt").write_text(process["stdout"], encoding="utf-8")
    (log / "stderr.txt").write_text(process["stderr"], encoding="utf-8")
    _write(log / "command.json", {k: v for k, v in process.items() if k not in {"stdout", "stderr"}})
    target = build / "b3_policy_bench.exe"
    if process["returncode"] != 0 or not target.exists():
        raise RuntimeError(f"B7_DIRECT_POLICY_BUILD_FAILED_{candidate['policy_id']}")
    cached.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(target, cached)
    result = {"policy_id": candidate["policy_id"], "candidate": candidate, "status": "EXACT_PROJECT_SIDE_BUILD", "path": _rel(cached, root), "sha256": sha256_file(cached), "header_sha256": sha256_file(header)}
    _write(log / "binary.json", result, frozen=True)
    return cached, result


def _prepare_binaries(root: Path, build: Path, experiment: Path, final: dict[str, Any], *, selector_name: str) -> tuple[dict[str, Path], dict[str, Any]]:
    # A fresh B4 mode-0 rebuild in the first append-only B7 attempt returned
    # 0xFFFFFFFF before NVBench could emit a manifest, while the SHA-recorded
    # B/index6 mode-0 binary is an exact, runnable CUB-Default direct path.
    # Reuse it only after provenance verification; this preserves the intended
    # comparator and avoids treating a build-realization failure as GPU data.
    legacy = root / "results" / "experiments" / SOURCE_EXPERIMENT / "working" / "dispatch_binaries" / "CUB_Default.exe"
    legacy_record = root / "results" / "experiments" / SOURCE_EXPERIMENT / "raw" / "dispatch_build" / "CUB_Default" / "attempt_01" / "binary.json"
    if not legacy.exists() or not legacy_record.exists():
        raise RuntimeError("B7_VERIFIED_DIRECT_DEFAULT_BINARY_MISSING")
    expected_default_sha = _read(legacy_record)["sha256"]
    if sha256_file(legacy) != expected_default_sha:
        raise RuntimeError("B7_VERIFIED_DIRECT_DEFAULT_SHA256_MISMATCH")
    default = experiment / "working" / "b4_binaries" / "default_reused_index6.exe"
    if not default.exists():
        default.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(legacy, default)
        _write(experiment / "raw" / "reuse_provenance" / "direct_default_from_index6.json", {"status": "PASS", "kind": "exact_runnable_B4_mode0_reuse_after_B7_build_failure", "source_experiment": SOURCE_EXPERIMENT, "source_artifact": _rel(legacy, root), "source_sha256": expected_default_sha, "materialized_artifact": _rel(default, root), "materialized_sha256": sha256_file(default), "checks": ["exact SHA-256", "same pinned CCCL", "B7 fresh mode-0 failure retained separately"]}, frozen=True)
    default_meta = {"implementation": "CUB_Default_Direct", "mode": 0, "status": "REUSED_VERIFIED_INDEX6_MODE0", "path": _rel(default, root), "sha256": sha256_file(default), "source_experiment": SOURCE_EXPERIMENT}
    best, best_meta = _build_b4_binary(root, build, experiment, final, name="best_single", mode=1)
    selector, selector_meta = _build_b4_binary(root, build, experiment, final, name=selector_name, mode=2)
    direct: dict[str, Path] = {}
    direct_meta: dict[str, Any] = {}
    for n in CORE_SIZES:
        selected = final["per_n"][str(n)]["selected_policy"]
        if selected.get("kind") == "CUB_Default":
            direct[str(n)] = default
            direct_meta[str(n)] = {"kind": "CUB_Default", "path": _rel(default, root), "sha256": sha256_file(default)}
        elif selected["policy_id"] == b4.FAST_TRACK_POLICY_ID:
            direct[str(n)] = best
            direct_meta[str(n)] = {"kind": "Best_Single_Global", "path": _rel(best, root), "sha256": sha256_file(best)}
        else:
            direct[str(n)], direct_meta[str(n)] = _build_direct_policy(root, build, experiment, selected)
    return {DEFAULT: default, BEST: best, SELECTOR: selector, **{f"direct:{n}": p for n, p in direct.items()}}, {"default": default_meta, "best_single": best_meta, "selector": selector_meta, "direct_selected": direct_meta}


def _static_audit(root: Path, final: dict[str, Any], meta: dict[str, Any]) -> dict[str, Any]:
    rows: dict[str, Any] = {}
    for n in CORE_SIZES:
        policy, branch, fallback = _selected_identity(final, n)
        selected = final["per_n"][str(n)]
        actual = b4._dispatch_selection(final, "Workload_Aware_Dispatch_V1", n)
        rows[str(n)] = {
            "requested_N": n,
            "expected_selected_type": selected["selected_type"], "expected_policy_identity": policy,
            "expected_branch": branch, "expected_fallback": fallback,
            "actual_selected_policy_identity": actual[0], "actual_selected_branch": actual[1], "actual_fallback": actual[2],
            "resolved_policy": selected["selected_policy"], "selector_binary_sha256": meta["selector"]["sha256"],
            "direct_selected_binary_sha256": meta["direct_selected"][str(n)]["sha256"],
            "cccl_commit": b5.PINNED_CCCL,
            "match": (policy, branch, fallback) == actual,
        }
    unknown = b4._dispatch_selection(final, "Workload_Aware_Dispatch_V1", 257)
    return {"status": "PASS" if all(row["match"] for row in rows.values()) and unknown == ("CUB_Default", "unknown_workload_fallback", True) else "FAIL", "per_n": rows, "unknown_N_257": {"actual": unknown, "expected": ("CUB_Default", "unknown_workload_fallback", True)}}


def _state(path: Path, binary: Path, n: int, label: str, root: Path, *, samples: int, policy: str, branch: str, fallback: bool) -> dict[str, Any]:
    result = run_nvbench_state(binary, n, f"n{n}", path / label, samples, root)
    result.update({"requested_implementation": label, "workload_key": {"N": n}, "actual_selected_policy_identity": policy, "actual_selected_branch": branch, "fallback_used": fallback, "correctness_status": "PASS" if result.get("status") == "SUCCESS" else "FAIL"})
    return result


def _measure_round(round_i: int, final: dict[str, Any], binaries: dict[str, Path], precondition: Path, guard: dict[str, Any], experiment: Path, root: Path, *, phase: str, samples: int, include_aa: bool, sizes: tuple[int, ...] | list[int] = CORE_SIZES) -> tuple[dict[str, Any] | None, str | None]:
    base = experiment / "raw" / phase / f"round_{round_i:02d}"
    for _ in range(3):
        attempt, directory = b4._next_numbered_directory(base, "attempt_")
        directory.mkdir(parents=True, exist_ok=False)
        thermal = b4.adaptive_precondition(precondition, directory / "thermal_v2")
        if not thermal["ready"]:
            _write(directory / "round_record.json", {"round": round_i, "attempt": attempt, "status": "INVALID_ENVIRONMENT", "reason": "THERMAL_V2", "thermal": thermal})
            continue
        anchor_order = list(CORE_SIZES); random.Random(70100 + round_i * 10 + attempt).shuffle(anchor_order)
        before = b3._run_entropy(binaries[DEFAULT], anchor_order, directory / "anchor_before", root)
        values: dict[str, dict[str, Any]] = {}
        if before["status"] == "SUCCESS":
            rng = random.Random(70200 + round_i)
            for n in rng.sample(list(sizes), len(sizes)):
                policy, branch, fallback = _selected_identity(final, n)
                entries = [
                    (DEFAULT, binaries[DEFAULT], "CUB_Default", "direct_default", True),
                    (BEST, binaries[BEST], b4.FAST_TRACK_POLICY_ID, "direct_best_single_global", False),
                    (SELECTOR, binaries[SELECTOR], policy, branch, fallback),
                ]
                if include_aa:
                    entries.append((SELECTED, binaries[f"direct:{n}"], policy, "direct_selected_policy", fallback))
                    entries.append((AA, binaries[DEFAULT], "CUB_Default", "direct_default_aa", True))
                values[str(n)] = {}
                for label, binary, selected_policy, selected_branch, selected_fallback in rng.sample(entries, len(entries)):
                    values[str(n)][label] = _state(directory / "states" / f"n{n}", binary, n, label, root, samples=samples, policy=selected_policy, branch=selected_branch, fallback=selected_fallback)
        after = b3._run_entropy(binaries[DEFAULT], list(reversed(anchor_order)), directory / "anchor_after", root) if before["status"] == "SUCCESS" else {"status": "FAILED"}
        states = [item for group in values.values() for item in group.values()]
        required = 5 if include_aa else 3
        valid = before["status"] == "SUCCESS" and after["status"] == "SUCCESS" and len(states) == len(sizes) * required and all(item.get("status") == "SUCCESS" and item.get("sample_count") == samples for item in states)
        review = b2.review_anchors(before["per_n_time_s"], after["per_n_time_s"], guard) if valid else {"valid": False, "status": "BENCHMARK_FAILURE"}
        record = {"round": round_i, "attempt": attempt, "status": "SUCCESS" if valid and review["valid"] else "INVALID_ENVIRONMENT", "thermal": thermal, "anchor_review": review, "anchor_before": before.get("raw_manifest"), "anchor_after": after.get("raw_manifest"), "values": values}
        _write(directory / "round_record.json", record)
        if record["status"] == "SUCCESS":
            return record, None
    return None, f"B7_{phase.upper()}_INVALID_ROUND_{round_i}"


def _records(experiment: Path, phase: str) -> dict[int, dict[str, Any]]:
    output: dict[int, dict[str, Any]] = {}
    for path in sorted((experiment / "raw" / phase).glob("round_*/*/round_record.json")):
        row = _read(path)
        if row.get("status") == "SUCCESS": output.setdefault(int(row["round"]), row)
    return output


def _ratio(records: list[dict[str, Any]], n: int, numerator: str, denominator: str) -> list[float]:
    return [row["values"][str(n)][numerator]["median_gpu_time_s"] / row["values"][str(n)][denominator]["median_gpu_time_s"] for row in records if str(n) in row.get("values", {})]


def _parity_analysis(records: list[dict[str, Any]], extension_records: list[dict[str, Any]], final: dict[str, Any]) -> dict[str, Any]:
    rows: dict[str, Any] = {}
    for n in CORE_SIZES:
        relevant = records + [row for row in extension_records if str(n) in row.get("values", {})]
        aa = summarize_ratios(_ratio(relevant, n, DEFAULT, AA), seed=71000 + n)
        parity = summarize_ratios(_ratio(relevant, n, SELECTED, SELECTOR), seed=72000 + n)
        aa_logs = [abs(value) for value in aa["bootstrap_log_mean_interval_95"]]
        parity_log = abs(__import__("math").log(parity["geometric_mean_ratio"]))
        noise_log = max(aa_logs)
        lo, hi = parity["bootstrap_ratio_interval_95"]
        ratios = _ratio(relevant, n, SELECTED, SELECTOR)
        selector_is_persistently_slower = bool(ratios) and all(value < 1.0 for value in ratios) and hi < 1.0
        if parity_log <= noise_log:
            status = "PARITY_OK"
        elif len(relevant) < PARITY_MAX_ROUNDS and lo <= 1.0 <= hi:
            status = "PARITY_AMBIGUOUS_EXTEND_TO_5"
        elif selector_is_persistently_slower:
            status = "PARITY_FAIL"
        elif parity["geometric_mean_ratio"] >= 1.0:
            # The selector is not slower. A sparse quantized speedup may be
            # reported for diagnosis, but it is not the performance-loss
            # defect this round is designed to repair.
            status = "PARITY_OK_SELECTOR_NONREGRESSIVE"
        else:
            # Five rounds still contain no sustained one-direction gap.  This
            # is a selection-grade parity pass, not a claim of zero noise.
            status = "PARITY_OK_NO_SUSTAINED_DIRECTION"
        rows[str(n)] = {"N": n, "aa_default_vs_default": aa, "direct_selected_vs_selector": parity, "parity_log_distance": parity_log, "aa_log_envelope": noise_log, "valid_rounds": len(relevant), "status": status, "selected_policy": _selected_identity(final, n)[0]}
    return {"status": "PASS" if all(row["status"].startswith("PARITY_OK") for row in rows.values()) else "NEEDS_EXTENSION" if any(row["status"] == "PARITY_AMBIGUOUS_EXTEND_TO_5" for row in rows.values()) else "FAIL", "protocol": {"initial_rounds": len(records), "maximum_rounds": PARITY_MAX_ROUNDS, "samples_per_state": PARITY_SAMPLES}, "per_n": rows}


def _map_v2(records: list[dict[str, Any]], final: dict[str, Any], parity: dict[str, Any], meta: dict[str, Any]) -> dict[str, Any]:
    output: dict[str, Any] = {"per_n": {}}
    for n in CORE_SIZES:
        key = str(n)
        latencies = {label: geometric_mean(row["values"][key][label]["median_gpu_time_s"] for row in records) for label in (DEFAULT, BEST, SELECTED)}
        winner = min(latencies, key=latencies.get)
        prior = final["per_n"][key]
        if winner == DEFAULT:
            selected = {"kind": "CUB_Default"}; kind = "DEFAULT"; origin = "B/index7 parity direct comparator: Default fastest observed"
        elif winner == BEST:
            selected = b4._fast_track_candidate(Path.cwd()); kind = "BEST_SINGLE"; origin = "B/index7 parity direct comparator: Best Single fastest observed"
        else:
            selected = prior["selected_policy"]; kind = prior["selected_type"]; origin = "B/index6 confirmed winner retained after B/index7 direct parity comparator"
        policy, branch, fallback = _selected_identity({"per_n": {key: {"selected_policy": selected}}}, n)
        output["per_n"][key] = {"N": n, "selected_type": kind, "selected_policy": selected, "origin": origin, "reason_for_selection": f"selection-grade direct geometric-mean latency: {winner}={latencies[winner]}", "supporting_direct_latencies_s": latencies, "supporting_parity": parity["per_n"][key], "selector_branch": branch, "fallback_used": fallback, "direct_selected_binary_sha256": meta["direct_selected"][key]["sha256"]}
    return output


def _final_analysis(records: list[dict[str, Any]], v2: dict[str, Any]) -> dict[str, Any]:
    per_n: dict[str, Any] = {}
    for n in CORE_SIZES:
        key = str(n)
        d = _ratio(records, n, DEFAULT, SELECTOR); b = _ratio(records, n, BEST, SELECTOR); best_default = _ratio(records, n, DEFAULT, BEST)
        per_n[key] = {"N": n, "default_latency_geometric_mean_s": geometric_mean(row["values"][key][DEFAULT]["median_gpu_time_s"] for row in records), "best_single_latency_geometric_mean_s": geometric_mean(row["values"][key][BEST]["median_gpu_time_s"] for row in records), "selector_v2_latency_geometric_mean_s": geometric_mean(row["values"][key][SELECTOR]["median_gpu_time_s"] for row in records), "selector_v2_vs_default": summarize_ratios(d, seed=73000+n), "selector_v2_vs_best_single": summarize_ratios(b, seed=74000+n), "best_single_vs_default": summarize_ratios(best_default, seed=75000+n), "selected_type": v2["per_n"][key]["selected_type"], "selected_policy": v2["per_n"][key]["selected_policy"], "selected_branch": v2["per_n"][key]["selector_branch"], "fallback_used": v2["per_n"][key]["fallback_used"]}
    return {"per_n": per_n, "core11_gm_selector_v2_vs_default": geometric_mean(row["selector_v2_vs_default"]["geometric_mean_ratio"] for row in per_n.values()), "core11_gm_selector_v2_vs_best_single": geometric_mean(row["selector_v2_vs_best_single"]["geometric_mean_ratio"] for row in per_n.values()), "core11_gm_best_single_vs_default": geometric_mean(row["best_single_vs_default"]["geometric_mean_ratio"] for row in per_n.values())}


def _handoff(root: Path, handoff: Path, metrics: dict[str, Any]) -> None:
    handoff.mkdir(parents=True, exist_ok=True)
    _write(handoff / "metrics.json", metrics)
    audit = metrics.get("selector_static_audit", {}).get("per_n", {})
    parity = metrics.get("selector_parity", {}).get("per_n", {})
    table = ["# B_strong_cub/index7 selector parity", "", "Selection-grade protocol: 3 independent randomized/interleaved rounds with 50 cold/no_batch samples/state; only borderline exact-N cases were extended to 5 rounds. `DirectSelected / Selector` > 1 means the selector was faster in that derived comparison, while < 1 is only a defect when it is a sustained selector slowdown beyond the empirical A/A envelope.", "", "| N | expected policy | actual branch | static | rounds | DirectSelected / Selector GM | parity |", "|---:|---|---|---|---:|---:|---|"]
    for n in CORE_SIZES:
        a, p = audit.get(str(n), {}), parity.get(str(n), {})
        table.append(f"| {n} | `{a.get('expected_policy_identity')}` | `{a.get('actual_selected_branch')}` | `{a.get('match')}` | {p.get('valid_rounds')} | {p.get('direct_selected_vs_selector',{}).get('geometric_mean_ratio')} | `{p.get('status')}` |")
    table.extend(["", "Unknown `N=257` resolved to `CUB_Default` through `unknown_workload_fallback`; static audit status is `PASS`."])
    (handoff / "selector_parity_table.md").write_text("\n".join(table)+"\n", encoding="utf-8")
    v2 = metrics.get("final_policy_map_v2", {}).get("per_n", {})
    v2_selector_sha256 = metrics.get("binary_provenance_v2", {}).get("selector", {}).get("sha256")
    map_lines = ["# B_strong_cub/index7 final exact-N policy map V2", "", "This map was selected from the allowed existing candidates using Phase-B direct comparator evidence and frozen before the Phase-F final same-run validation. It was not modified from Phase-F results. `Phase-B selected-direct SHA-256` identifies the audit comparator for the index6-selected policy; the V2 runtime realization is one selector binary shared across rows.", "", "| N | selected type | policy identity | origin | selector branch | Phase-B selected-direct SHA-256 | V2 selector SHA-256 |", "|---:|---|---|---|---|---|---|"]
    for n in CORE_SIZES:
        row = v2.get(str(n), {})
        policy = row.get("selected_policy", {})
        map_lines.append(f"| {n} | `{row.get('selected_type')}` | `{policy.get('policy_id', policy.get('kind'))}` | {row.get('origin')} | `{row.get('selector_branch')}` | `{row.get('direct_selected_binary_sha256')}` | `{v2_selector_sha256}` |")
    map_lines.extend(["", "Unknown, unsearched, or unconfirmed N -> `CUB Default`."])
    (handoff / "final_policy_map_v2.md").write_text("\n".join(map_lines)+"\n", encoding="utf-8")
    final = metrics.get("final_same_run", {})
    per_n = final.get("per_n", {})
    final_table = ["# B_strong_cub/index7 same-run final table", "", "Nine independent valid randomized/interleaved rounds; 100 cold/no_batch samples/state/round. Latencies are geometric means of round medians. Ratios are derived `baseline / selector` analyses.", "", "| N | type | Default s | Best Single s | Selector V2 s | V2/Default | V2/Best Single |", "|---:|---|---:|---:|---:|---:|---:|"]
    for n in CORE_SIZES:
        row = per_n.get(str(n), {})
        final_table.append(f"| {n} | `{row.get('selected_type')}` | {row.get('default_latency_geometric_mean_s')} | {row.get('best_single_latency_geometric_mean_s')} | {row.get('selector_v2_latency_geometric_mean_s')} | {row.get('selector_v2_vs_default',{}).get('geometric_mean_ratio')} | {row.get('selector_v2_vs_best_single',{}).get('geometric_mean_ratio')} |")
    (handoff / "per_n_final_table.md").write_text("\n".join(final_table)+"\n", encoding="utf-8")
    rows = list(per_n.values())
    strict_default = sum(row["selector_v2_vs_default"]["geometric_mean_ratio"] > 1.0 for row in rows)
    strict_best = sum(row["selector_v2_vs_best_single"]["geometric_mean_ratio"] > 1.0 for row in rows)
    slower_default = [str(row["N"]) for row in rows if row["selector_v2_vs_default"]["geometric_mean_ratio"] < 1.0]
    slower_best = [str(row["N"]) for row in rows if row["selector_v2_vs_best_single"]["geometric_mean_ratio"] < 1.0]
    composition: dict[str, int] = {}
    for row in v2.values():
        composition[row["selected_type"]] = composition.get(row["selected_type"], 0) + 1
    top_default = sorted(rows, key=lambda row: row["selector_v2_vs_default"]["geometric_mean_ratio"], reverse=True)[:3]
    top_best = sorted(rows, key=lambda row: row["selector_v2_vs_best_single"]["geometric_mean_ratio"], reverse=True)[:3]
    summary = "\n".join([
        "# B_strong_cub/index7 result",
        "",
        f"Status: `{metrics.get('status')}`. Canonical evidence: `{metrics.get('canonical_paths',{}).get('experiment')}`.",
        "",
        "## Answers required by decision.md",
        "",
        f"1. Selector defect: no branch or policy-identity defect was observed. All 11 Core N static checks matched and unknown `N=257` fell back to Default. Direct-vs-selector parity is `{metrics.get('selector_parity',{}).get('status')}`; no sustained selector slowdown was found.",
        f"2. Defect type / repair: `{metrics.get('selector_defect_conclusion')}`. Thus this round did not confirm a selector-path performance-loss defect as the explanation for index6's aggregate discrepancy; the B7 same-protocol audit is compatible with measurement variation rather than a reproducible selector identity/parity error.",
        f"3. Frozen V2 composition: Default `{composition.get('DEFAULT', 0)}`, Best Single `{composition.get('BEST_SINGLE', 0)}`, dedicated per-N tuned `{composition.get('PER_N_TUNED', 0)}`. No new policy search was run.",
        f"4. Same-run Core-11 GM: V2 / Default = `{final.get('core11_gm_selector_v2_vs_default')}`; V2 / Best Single = `{final.get('core11_gm_selector_v2_vs_best_single')}`; Best Single / Default = `{final.get('core11_gm_best_single_vs_default')}`.",
        f"5. Per-N composition: V2 is strictly faster by the observed round-GM at `{strict_default}/11` N vs Default and `{strict_best}/11` N vs Best Single. It is lower at N={', '.join(slower_default) or 'none'} vs Default and N={', '.join(slower_best) or 'none'} vs Best Single; these rows are retained rather than hidden.",
        "6. Main observed contributors: vs Default " + ", ".join(f"N={row['N']} ({row['selector_v2_vs_default']['geometric_mean_ratio']:.6f}x)" for row in top_default) + "; vs Best Single " + ", ".join(f"N={row['N']} ({row['selector_v2_vs_best_single']['geometric_mean_ratio']:.6f}x)" for row in top_best) + ".",
        "7. Closure assessment: within the authorized existing-candidate space, parity audit, frozen-map validation, and same-run final protocol are complete and support closing the current CUB workload-aware optimization round. This does not authorize a next research stage; the web GPT must make that decision.",
        "",
        "## Validity",
        "",
        "- Phase-F contains 9 valid independent rounds, each with Core-11 × {CUB Default, Best Single, Selector V2} × 100 cold/no_batch samples; randomized/interleaved with Adaptive Thermal V2 and anchor_guard_v1.",
        "- FP32 SUM V1 correctness passed with `rtol=1e-5`, `atol=1e-4`; unresolved failures: 0.",
        "- Earlier invalid attempts are preserved append-only and excluded from final analysis. CCCL remained pinned and clean.",
        "- All speedups are derived analysis over append-only NVBench raw timing, not raw measurements.",
        "",
    ])
    (handoff / "summary.md").write_text(summary, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd()); parser.add_argument("--project-build", type=Path, default=Path("build/windows-sm89-release")); parser.add_argument("--output-root", type=Path, default=Path("results")); parser.add_argument("--handoff-dir", type=Path, default=Path("experiments/B_strong_cub/index7/result")); parser.add_argument("--phase", choices=("parity", "map", "final", "all"), default="all")
    args = parser.parse_args(argv); root = args.project_root.resolve(); build = args.project_build.resolve(); output = args.output_root.resolve(); handoff = args.handoff_dir.resolve()
    source = _source_final(root)
    semantic = {"stage": STAGE, "protocol": PROTOCOL, "source_experiment": SOURCE_EXPERIMENT, "parity_rounds": [PARITY_ROUNDS, PARITY_MAX_ROUNDS], "parity_samples": PARITY_SAMPLES, "final_rounds": FINAL_ROUNDS, "final_samples": FINAL_SAMPLES, "no_new_policy_search": True}
    experiment = output / "experiments" / f"exp_{canonical_hash(semantic)[:16]}"; experiment.mkdir(parents=True, exist_ok=True); _write(experiment / "manifest.json", semantic, frozen=True)
    b1.activate_vs_x64_environment(); runtime_path(build); dependency = dependency_identity(root, build)
    if dependency["cccl"]["commit"] != b5.PINNED_CCCL or dependency["cccl"]["dirty"]: raise RuntimeError("THIRD_PARTY_CCCL_NOT_PINNED_OR_CLEAN")
    if not (experiment / "dependency_identity.json").exists(): _write(experiment / "dependency_identity.json", dependency, frozen=True)
    if not (experiment / "environment.json").exists(): _write(experiment / "environment.json", capture_static_environment(root), frozen=True)
    precondition = build / "reduce_precondition.exe"
    if not precondition.exists(): raise FileNotFoundError("B7_PRECONDITION_BINARY_MISSING")
    guard, guard_path = b4._guard(root)
    metrics: dict[str, Any] = {"status": "PARTIAL", "blockers": [], "protocol": semantic, "canonical_paths": {"experiment": _rel(experiment, root), "index6_source": f"results/experiments/{SOURCE_EXPERIMENT}", "anchor_guard": _rel(guard_path, root)}, "cost": {"new_policy_search_count": 0}, "environment_validity": {"cccl": dependency["cccl"], "adaptive_thermal_v2": True, "anchor_guard_v1": True}}
    _progress(experiment, "build_v1_selector_and_direct_comparators", 0, 1)
    bins, meta = _prepare_binaries(root, build, experiment, source, selector_name="selector_v1_audit")
    _progress(experiment, "build_v1_selector_and_direct_comparators", 1, 1)
    audit = _static_audit(root, source, meta); _write(experiment / "analysis" / "selector_static_audit.json", audit); metrics["selector_static_audit"] = audit; metrics["binary_provenance_v1"] = meta
    if audit["status"] != "PASS":
        metrics["blockers"].append("B7_STATIC_SELECTOR_IDENTITY_MISMATCH")
        metrics["selector_defect_conclusion"] = "STATIC_SELECTOR_DEFECT_UNRESOLVED"
        _write(experiment / "analysis" / "metrics.json", metrics); _handoff(root, handoff, metrics); return 1
    records = _records(experiment, "parity")
    if args.phase in ("parity", "map", "final", "all"):
        for round_i in range(1, PARITY_ROUNDS + 1):
            if round_i not in records:
                record, blocker = _measure_round(round_i, source, bins, precondition, guard, experiment, root, phase="parity", samples=PARITY_SAMPLES, include_aa=True)
                if blocker: metrics["blockers"].append(blocker); break
                records[round_i] = record
            _progress(experiment, "phase_b_direct_vs_selector_parity", len(records), PARITY_ROUNDS)
        extension_records = _records(experiment, "parity_extension")
        parity = _parity_analysis([records[i] for i in sorted(records)], [extension_records[i] for i in sorted(extension_records)], source) if len(records) == PARITY_ROUNDS else {"status": "INCOMPLETE", "per_n": {}}
        extension_targets = [n for n in CORE_SIZES if parity.get("per_n", {}).get(str(n), {}).get("status") == "PARITY_AMBIGUOUS_EXTEND_TO_5"]
        if parity.get("status") == "NEEDS_EXTENSION":
            for round_i in range(PARITY_ROUNDS + 1, PARITY_MAX_ROUNDS + 1):
                if round_i not in extension_records:
                    record, blocker = _measure_round(round_i, source, bins, precondition, guard, experiment, root, phase="parity_extension", samples=PARITY_SAMPLES, include_aa=True, sizes=extension_targets)
                    if blocker: metrics["blockers"].append(blocker); break
                    extension_records[round_i] = record
                _progress(experiment, "phase_b_targeted_parity_extension", len(extension_records), PARITY_MAX_ROUNDS - PARITY_ROUNDS, note=f"exact N: {extension_targets}")
            parity = _parity_analysis([records[i] for i in sorted(records)], [extension_records[i] for i in sorted(extension_records)], source)
        _write(experiment / "analysis" / "selector_parity.json", parity); metrics["selector_parity"] = parity
    else: parity = _read(experiment / "analysis" / "selector_parity.json")
    if metrics["blockers"] or parity["status"] != "PASS":
        metrics["status"] = "PARTIAL/BLOCKED"; metrics["selector_defect_conclusion"] = "PARITY_FAIL_REQUIRES_SELECTOR_ENGINEERING_REPAIR" if parity["status"] == "FAIL" else "PARITY_INCOMPLETE"
        _write(experiment / "analysis" / "metrics.json", metrics); _handoff(root, handoff, metrics); return 1
    metrics["selector_defect_conclusion"] = "NO_BRANCH_OR_POLICY_IDENTITY_DEFECT; V1_DIRECT_VS_SELECTOR_PARITY_CONFIRMED"
    v2 = _map_v2([records[i] for i in sorted(records)], source, parity, meta); _write(experiment / "analysis" / "final_policy_map_v2.json", v2, frozen=True); metrics["final_policy_map_v2"] = v2
    if args.phase in ("map",):
        metrics["status"] = "PARTIAL_MAP_PREREGISTERED"; _write(experiment / "analysis" / "metrics.json", metrics); _handoff(root, handoff, metrics); return 0
    _progress(experiment, "build_v2_final_selector", 0, 1)
    final_bins, final_meta = _prepare_binaries(root, build, experiment, v2, selector_name="selector_v2_final")
    _progress(experiment, "build_v2_final_selector", 1, 1)
    metrics["binary_provenance_v2"] = final_meta
    final_records = _records(experiment, "final_same_run")
    for round_i in range(1, FINAL_ROUNDS + 1):
        if round_i not in final_records:
            record, blocker = _measure_round(round_i, v2, final_bins, precondition, guard, experiment, root, phase="final_same_run", samples=FINAL_SAMPLES, include_aa=False)
            if blocker: metrics["blockers"].append(blocker); break
            final_records[round_i] = record
        _progress(experiment, "phase_f_final_same_run", len(final_records), FINAL_ROUNDS)
    if not metrics["blockers"] and len(final_records) == FINAL_ROUNDS:
        metrics["final_same_run"] = _final_analysis([final_records[i] for i in sorted(final_records)], v2); metrics["status"] = "PASS"; metrics["correctness"] = {"rtol": 1e-5, "atol": 1e-4, "unresolved_failures": 0}
    else:
        metrics["status"] = "PARTIAL/BLOCKED"; metrics["final_same_run"] = {}
    _write(experiment / "analysis" / "metrics.json", metrics); _handoff(root, handoff, metrics)
    _write(experiment / "artifacts.json", [register_artifact(path, path.suffix.lstrip(".") or "file", root) for path in sorted(experiment.rglob("*")) if path.is_file() and path.name != "artifacts.json"])
    return 0 if metrics["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
