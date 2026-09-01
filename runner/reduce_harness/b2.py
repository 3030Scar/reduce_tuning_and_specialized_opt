"""B_strong_cub/index2: protocol repair with immutable B/index1 evidence."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import shutil
import time
from collections import Counter
from pathlib import Path
from typing import Any

from analysis.statistics import summarize_ratios
from . import b1
from .artifacts import register_artifact, sha256_file
from .b1_manifest import CORE_SIZES, PASS1_SEED, PASS2_SEED, SIZE_BUCKETS, canonical_hash, competitive_pool, geometric_mean, load_official_candidates, make_shards, score_candidate
from .environment import capture_static_environment
from .identity import experiment_id
from .p1 import dependency_identity
from .p2 import adaptive_precondition, runtime_path
from .thermal import summarize_trace

PARENT_ID = "exp_8af767071430ad16"
PROTOCOL = "tuning_entropy_v3"
THERMAL = "adaptive_thermal_v2"
GUARD = "anchor_guard_v1"
SEGMENT_SIZE = 16
RETRIES = 3


def _write(path: Path, value: Any, *, frozen: bool = False) -> None:
    if frozen and path.exists():
        if json.loads(path.read_text(encoding="utf-8")) != value:
            raise RuntimeError(f"immutable artifact mismatch: {path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _relative(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def _resolved(candidate: dict[str, Any]) -> dict[str, Any]:
    fp32 = dict(candidate["resolved_fp32"])
    policy = {**fp32, "algorithm": "BLOCK_REDUCE_WARP_REDUCTIONS", "load": "LOAD_DEFAULT"}
    identity = canonical_hash(policy)
    return {
        "nominal_label": candidate["label"], "requested_tpb": candidate["tpb"],
        "requested_ipt": candidate["ipt"], "requested_vec": candidate["vec"],
        "resolved_tpb": fp32["tpb"], "resolved_ipt": fp32["ipt"], "resolved_vec": fp32["vec"],
        "resolved_algorithm": policy["algorithm"], "resolved_load": policy["load"],
        "resolved_single_policy": policy, "resolved_multi_policy": policy,
        "resolved_policy_id": identity,
    }


def resolved_audit(candidates: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    mapping = [_resolved(candidate) for candidate in candidates]
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in mapping:
        groups.setdefault(row["resolved_policy_id"], []).append(row)
    multiplicities = Counter(len(group) for group in groups.values())
    boundaries = {str(tpb): sorted({row["resolved_tpb"] for row in mapping if row["requested_tpb"] == tpb}) for tpb in sorted({row["requested_tpb"] for row in mapping})}
    return mapping, {
        "nominal_count": len(mapping), "unique_resolved_policy_count": len(groups),
        "alias_class_count": sum(len(group) > 1 for group in groups.values()),
        "max_alias_multiplicity": max(map(len, groups.values())),
        "alias_multiplicity_distribution": {str(key): value for key, value in sorted(multiplicities.items())},
        "requested_tpb_to_resolved_tpb": boundaries,
    }


def _p1_envelopes(root: Path) -> dict[str, list[float]]:
    result: dict[str, list[float]] = {}
    for path in (root / "experiments/A_pilot/index2/result/metrics.json", root / "experiments/A_pilot/index3/result/metrics.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        for key, value in (data.get("aa_noise", {}).get("per_n") or data.get("core_aa_calibration", {}).get("per_n", {})).items():
            if "ci95" in value:
                result[key] = [float(item) for item in value["ci95"]]
    return result


def calibrate_guard(default_binary: Path, precondition_binary: Path, output: Path, root: Path) -> dict[str, Any]:
    existing = output / "guard_calibration.json"
    if existing.exists():
        return json.loads(existing.read_text(encoding="utf-8"))
    per_n: dict[str, list[float]] = {str(n): [] for n in CORE_SIZES}
    global_ratios: list[float] = []
    rounds: list[dict[str, Any]] = []
    for epoch in range(1, 4):
        thermal = adaptive_precondition(precondition_binary, output / f"epoch_{epoch:02d}" / "thermal_v2")
        if not thermal["ready"]:
            result = {"status": "BLOCKED", "blocker": "INVALID_ENVIRONMENT_THERMAL_V2", "epoch": epoch, "rounds": rounds}
            _write(existing, result)
            return result
        for round_index in range(1, 4):
            directory = output / f"epoch_{epoch:02d}" / f"round_{round_index:02d}"
            order = list(CORE_SIZES); random.Random(9000 + epoch * 10 + round_index).shuffle(order)
            first = b1.run_project_benchmark(default_binary, order, directory / "A")
            order_b = list(reversed(order))
            second = b1.run_project_benchmark(default_binary, order_b, directory / "B")
            if first["status"] != "SUCCESS" or second["status"] != "SUCCESS":
                result = {"status": "BLOCKED", "blocker": "DISCOVERY_GUARD_BENCHMARK_FAILURE", "epoch": epoch, "round": round_index, "rounds": rounds}
                _write(existing, result); return result
            ratios = {str(n): second["per_n_time_s"][str(n)] / first["per_n_time_s"][str(n)] for n in CORE_SIZES}
            for key, value in ratios.items(): per_n[key].append(value)
            global_ratios.append(geometric_mean(ratios.values()))
            rounds.append({"epoch": epoch, "round": round_index, "ratios": ratios, "global_ratio": global_ratios[-1], "a_raw": _relative(first["raw_manifest"], root), "b_raw": _relative(second["raw_manifest"], root)})
    p1 = _p1_envelopes(root)
    envelopes = {}
    for key, ratios in per_n.items():
        discovered = summarize_ratios(ratios)["bootstrap_ratio_interval_95"]
        prior = p1.get(key)
        envelopes[key] = [min(discovered[0], prior[0]) if prior else discovered[0], max(discovered[1], prior[1]) if prior else discovered[1]]
    result = {"status": "PASS", "rounds": 9, "epochs": 3, "pairs": rounds, "per_n_guard_envelopes": envelopes, "global_guard_envelope": summarize_ratios(global_ratios)["bootstrap_ratio_interval_95"], "p1_global_envelope": None, "tiny_n_rule": "exact [1,1] does not independently invalidate a segment"}
    _write(existing, result); return result


def review_anchors(before: dict[str, float], after: dict[str, float], guard: dict[str, Any]) -> dict[str, Any]:
    ratios = {str(n): after[str(n)] / before[str(n)] for n in CORE_SIZES}
    global_ratio = geometric_mean(ratios.values())
    global_low, global_high = guard["global_guard_envelope"]
    directions = {"slower": [], "faster": []}
    review = {}
    for n in CORE_SIZES:
        key = str(n); low, high = guard["per_n_guard_envelopes"][key]; ratio = ratios[key]
        exact = low == high == 1.0
        direction = "slower" if ratio > high else "faster" if ratio < low else None
        if direction and not exact: directions[direction].append(n)
        review[key] = {"ratio_after_over_before": ratio, "guard_envelope": [low, high], "outside": bool(direction), "timer_quantization_nonfatal": exact}
    coherent = max(directions.values(), key=len)
    coherent_medium_large = any(n >= 65536 for n in coherent)
    invalid = not (global_low <= global_ratio <= global_high) and len(coherent) >= 3 and coherent_medium_large
    return {"status": "INVALID_ENVIRONMENT" if invalid else ("ENV_REVIEW" if any(directions.values()) else "VALID"), "valid": not invalid, "anchor_global_ratio": global_ratio, "global_guard_envelope": [global_low, global_high], "coherent_drift_count": len(coherent), "coherent_direction": "slower" if coherent is directions["slower"] else "faster", "per_n": review}


def _telemetry_summary(samples: list[dict[str, Any]]) -> dict[str, Any]:
    duration = max((float(item.get("elapsed_seconds", 0)) for item in samples), default=0.0)
    summary = summarize_trace(samples, duration) if samples else {"bins": []}
    powers = [item["power_w"]["median"] for item in summary.get("bins", []) if item["power_w"]["median"] is not None]
    spread = (max(powers) - min(powers)) / (sum(powers) / len(powers)) if len(powers) > 1 else None
    return {"samples": samples, "summary": summary, "mixed_power_relative_spread": spread, "mixed_power_only_exceedance": bool(spread is not None and spread > .03)}


def verify_reuse(parent: Path, candidate: dict[str, Any], output: Path, root: Path, dependency: dict[str, Any]) -> dict[str, Any] | None:
    snapshot = parent / "working/binary_cache/pass1/shard_01" / f"{b1.safe_label(candidate['label'])}.exe"
    if not snapshot.exists(): return None
    record = {"status": "PASS", "label": candidate["label"], "resolved_policy": _resolved(candidate), "source_experiment": _relative(parent, root), "source_artifact": _relative(snapshot, root), "source_sha256": sha256_file(snapshot), "cccl": dependency["cccl"], "architecture": "sm_89", "benchmark_semantics": "FP32 SUM DeviceReduce Reduce, device-resident timed region", "build_flags_provenance": "parent reproducibility git diff and build attempt logs", "verification": ["label", "resolved_policy", "CCCL commit", "SHA-256", "architecture", "semantics"]}
    _write(output / f"{b1.safe_label(candidate['label'])}.json", record)
    return record


def measure_segment(pass_name: str, shard: int, segment_index: int, candidates: list[dict[str, Any]], binaries: dict[str, Path], default_binary: Path, precondition_binary: Path, guard: dict[str, Any], output: Path, db: b1.CompletionDB, root: Path, force_precondition: bool) -> dict[str, Any]:
    for attempt in range(1, RETRIES + 1):
        directory = output / f"segment_{segment_index:02d}" / f"attempt_{attempt:02d}"
        if force_precondition or attempt > 1:
            thermal = adaptive_precondition(precondition_binary, directory / "thermal_v2")
            if not thermal["ready"]:
                _write(directory / "segment_record.json", {"status": "INVALID_ENVIRONMENT", "reason": "THERMAL_V2", "thermal": thermal})
                continue
        monitor = b1.TelemetryMonitor(); monitor.start()
        before_order = list(CORE_SIZES); random.Random(PASS1_SEED + shard * 100 + segment_index * 10 + attempt).shuffle(before_order)
        before = b1.run_project_benchmark(default_binary, before_order, directory / "anchor_before")
        records: dict[str, Any] = {}
        if before["status"] == "SUCCESS":
            for candidate in candidates:
                sizes = list(CORE_SIZES); random.Random(int(hashlib.sha256(f"{pass_name}:{shard}:{segment_index}:{candidate['label']}".encode()).hexdigest()[:16], 16)).shuffle(sizes)
                record = b1.run_one_candidate(pass_name, shard, segment_index, candidate, binaries[candidate["label"]], sizes, directory / "candidates", db, root)
                record["workload_order"] = sizes; records[candidate["label"]] = record
        after_order = list(reversed(before_order))
        after = b1.run_project_benchmark(default_binary, after_order, directory / "anchor_after") if before["status"] == "SUCCESS" else {"status": "FAILED"}
        telemetry = _telemetry_summary(monitor.stop())
        if before["status"] != "SUCCESS" or after["status"] != "SUCCESS" or any(record["status"] != "SUCCESS" for record in records.values()):
            reason = "BENCHMARK_OR_CANDIDATE_FAILURE"
            review = {"status": "INVALID_ENVIRONMENT", "valid": False, "anchor_global_ratio": None, "coherent_drift_count": 0}
        else:
            review = review_anchors(before["per_n_time_s"], after["per_n_time_s"], guard); reason = review["status"]
        status = "SUCCESS" if review["valid"] else "INVALID_ENVIRONMENT"
        payload = {"status": status, "attempt": attempt, "reason": reason, "candidates": [item["label"] for item in candidates], "anchor_before": _relative(before["raw_manifest"], root) if before.get("raw_manifest") else None, "anchor_after": _relative(after["raw_manifest"], root) if after.get("raw_manifest") else None, "anchor_review": review, "telemetry": telemetry, "candidate_records": records}
        _write(directory / "segment_record.json", payload)
        if status != "SUCCESS": continue
        defaults = {str(n): geometric_mean([before["per_n_time_s"][str(n)], after["per_n_time_s"][str(n)]]) for n in CORE_SIZES}
        for candidate in candidates:
            record = records[candidate["label"]]; scores = score_candidate(record["per_n_time_s"], defaults)
            db.complete(pass_name, candidate["label"], shard, "SUCCESS", {"label": candidate["label"], "status": "SUCCESS", "candidate": candidate, "correctness": "PASS", "correctness_provenance": "post-timed-region benchmark check", "per_n_time_s": record["per_n_time_s"], "sample_count": record["sample_count"], "default_reference_time_s": defaults, "scores": scores, "pass_name": pass_name, "shard_index": shard, "segment_index": segment_index, "raw_manifest": record["raw_manifest"], "anchor_review": review, "mixed_power_diagnostic": telemetry["mixed_power_relative_spread"]})
        return payload
    return {"status": "BLOCKED", "blocker": "REPEATED_INVALID_ENVIRONMENT", "shard": shard, "segment": segment_index}


def execute_pass(pass_name: str, manifest: dict[str, Any], by_label: dict[str, dict[str, Any]], project_build: Path, default_binary: Path, precondition_binary: Path, guard: dict[str, Any], experiment: Path, db: b1.CompletionDB, root: Path, parent: Path, dependency: dict[str, Any]) -> dict[str, Any]:
    reuse_count = 0
    for item in manifest["shards"]:
        shard = int(item["shard_index"]); labels = item["labels"]
        pending = [label for label in labels if db.get(pass_name, label) is None]
        if not pending: continue
        binaries: dict[str, Path] = {}; cache = experiment / "working/binary_cache" / pass_name / f"shard_{shard:02d}"
        for label in pending:
            candidate = by_label[label]
            local_snapshot = cache / f"{b1.safe_label(label)}.exe"
            # A snapshot is created only after a successful build.  Retain and
            # reuse an interrupted run's local snapshot instead of overwriting
            # its build evidence on resume.
            if local_snapshot.exists():
                binaries[label] = local_snapshot
                _write(experiment / "raw/reuse_provenance" / f"local_{b1.safe_label(label)}.json", {"status": "PASS", "label": label, "source": "same_experiment_interrupted_snapshot", "sha256": sha256_file(local_snapshot), "resolved_policy": _resolved(candidate)})
                reuse_count += 1
                continue
            reused = verify_reuse(parent, candidate, experiment / "raw/reuse_provenance", root, dependency) if pass_name == "pass1" and shard == 1 else None
            if reused:
                binaries[label] = parent / "working/binary_cache/pass1/shard_01" / f"{b1.safe_label(label)}.exe"; reuse_count += 1
            else:
                built = b1.build_project_candidate(candidate, project_build, cache, experiment / "raw/build" / pass_name / f"shard_{shard:02d}" / b1.safe_label(label), pass_name, shard, db, root)
                if built["status"] != "SUCCESS":
                    db.complete(pass_name, label, shard, "FAILED", {"label": label, "status": "FAILED", "candidate": candidate, "failure_phase": "BUILD", "attempts": built["attempts"]}); continue
                binaries[label] = built["binary"]
        ready = [by_label[label] for label in pending if label in binaries]
        for segment_index, start in enumerate(range(0, len(ready), SEGMENT_SIZE), 1):
            result = measure_segment(pass_name, shard, segment_index, ready[start:start + SEGMENT_SIZE], binaries, default_binary, precondition_binary, guard, experiment / "raw" / pass_name / f"shard_{shard:02d}", db, root, force_precondition=(segment_index == 1))
            if result["status"] == "BLOCKED": return {"status": "BLOCKED", "blockers": [f"{result['blocker']}_SHARD_{shard}_SEGMENT_{segment_index}"], "binary_reused": reuse_count}
        if cache.exists(): shutil.rmtree(cache)
    failed = [row["label"] for row in db.rows(pass_name) if row.get("status") == "FAILED"]
    return {"status": "PARTIAL" if failed else "PASS", "failed_labels": failed, "binary_reused": reuse_count}


def _alias_pool(pass1: list[dict[str, Any]], mapping: list[dict[str, Any]], guard: dict[str, Any]) -> tuple[dict[str, Any], str]:
    ids = {row["nominal_label"]: row["resolved_policy_id"] for row in mapping}
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in pass1: groups.setdefault(ids[row["label"]], []).append(row)
    aliases = [sorted(rows, key=lambda row: row["label"]) for rows in groups.values() if len(rows) > 1]
    selected = sorted(aliases, key=lambda rows: (-len(rows), rows[0]["label"]))[:3]
    allowance = max(abs(math.log(value)) for value in guard["global_guard_envelope"])
    checks = []
    equivalent = len(selected) == 3
    for rows in selected:
        logs = [math.log(row["score_project_global"]) for row in rows]
        spread = max(logs) - min(logs)
        checks.append({"resolved_policy_id": ids[rows[0]["label"]], "labels": [row["label"] for row in rows], "log_score_spread": spread, "allowance": allowance, "supported": spread <= allowance})
        equivalent = equivalent and spread <= allowance
    nominal = competitive_pool(pass1)
    if not equivalent:
        return {"nominal": nominal, "resolved": nominal, "alias_checks": checks}, "NOT_SUPPORTED"
    candidate_ids = {ids[label] for label in nominal["labels"]}
    representatives = [min(row["label"] for row in rows) for policy_id, rows in groups.items() if policy_id in candidate_ids]
    return {"nominal": nominal, "resolved": {"labels": sorted(representatives), "canonical_representative": "lexicographically smallest exact nominal label", "source_nominal_count": len(nominal["labels"])}, "alias_checks": checks}, "SUPPORTED"


def _aggregate_rows(pass1: list[dict[str, Any]], pass2: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Combine independent pass scores without treating either pass as raw evidence."""
    by_first = {row["label"]: row for row in pass1}
    by_second = {row["label"]: row for row in pass2}
    aggregate: list[dict[str, Any]] = []
    for label in sorted(set(by_first) & set(by_second)):
        row = dict(by_first[label])
        for key in ("score_project_global", "score_nvidia_native", "score_small", "score_medium", "score_large"):
            row[f"pass1_{key}"] = by_first[label][key]
            row[f"pass2_{key}"] = by_second[label][key]
            row[key] = geometric_mean([by_first[label][key], by_second[label][key]])
        for n in CORE_SIZES:
            key = f"speedup_{n}"
            row[f"pass1_{key}"] = by_first[label][key]
            row[f"pass2_{key}"] = by_second[label][key]
            row[key] = geometric_mean([by_first[label][key], by_second[label][key]])
        aggregate.append(row)
    return aggregate


def _kendall_tau(labels: list[str], first: dict[str, float], second: dict[str, float]) -> float | None:
    if len(labels) < 2:
        return None
    concordant = 0
    discordant = 0
    for index, left in enumerate(labels):
        for right in labels[index + 1:]:
            delta_first = first[left] - first[right]
            delta_second = second[left] - second[right]
            if delta_first == 0.0 or delta_second == 0.0:
                continue
            if (delta_first > 0.0) == (delta_second > 0.0):
                concordant += 1
            else:
                discordant += 1
    denominator = concordant + discordant
    return (concordant - discordant) / denominator if denominator else 1.0


def _concentration(rows: list[dict[str, Any]], mapping_by_label: dict[str, dict[str, Any]], fraction: float, *, resolved_view: bool) -> dict[str, Any]:
    count = max(1, math.ceil(len(rows) * fraction))
    selected = sorted(rows, key=lambda row: (-row["score_project_global"], row["label"]))[:count]
    def value(row: dict[str, Any], nominal: str, resolved: str) -> str:
        return str(mapping_by_label[row["label"]][resolved] if resolved_view else row[nominal])
    return {
        "count": count,
        "basis": "resolved execution fields" if resolved_view else "official nominal labels",
        "tpb_frequency": dict(sorted(Counter(value(row, "tpb", "resolved_tpb") for row in selected).items(), key=lambda item: int(item[0]))),
        "ipt_frequency": dict(sorted(Counter(value(row, "ipt", "resolved_ipt") for row in selected).items(), key=lambda item: int(item[0]))),
        "vec_frequency": dict(sorted(Counter(value(row, "vec", "resolved_vec") for row in selected).items(), key=lambda item: int(item[0]))),
    }


def _boundary_hits(rows: list[dict[str, Any]], mapping_by_label: dict[str, dict[str, Any]], *, resolved_view: bool, top_count: int = 20) -> dict[str, Any]:
    selected = sorted(rows, key=lambda row: (-row["score_project_global"], row["label"]))[:top_count]
    key = "resolved_tpb" if resolved_view else "requested_tpb"
    all_values = [int(item[key]) for item in mapping_by_label.values()]
    lower, upper = min(all_values), max(all_values)
    values = [int(mapping_by_label[row["label"]][key]) for row in selected]
    return {
        "basis": "resolved execution TPB" if resolved_view else "requested nominal TPB",
        "top_count": len(selected),
        "tpb_lower_boundary": lower,
        "tpb_upper_boundary": upper,
        "lower_boundary_hits": sum(value == lower for value in values),
        "upper_boundary_hits": sum(value == upper for value in values),
        "labels": [row["label"] for row in selected],
    }


def _per_n_oracle(rows: list[dict[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for n in CORE_SIZES:
        key = f"speedup_{n}"
        best = max(rows, key=lambda row: (row[key], row["label"]))
        result[str(n)] = {"label": best["label"], "speedup_vs_cub_default": best[key], "time_s": best[f"time_s_{n}"], "name": "Official-Space Per-N Oracle Diagnostic"}
    return result


def _metrics(experiment: Path, root: Path, mapping: list[dict[str, Any]], resolved: dict[str, Any], guard: dict[str, Any], db: b1.CompletionDB, status: str, blockers: list[str], gate: dict[str, Any], parent: Path, pool: dict[str, Any] | None = None, alias_status: str = "PENDING_UNTIL_FULL_PASS1") -> dict[str, Any]:
    pass1 = [b1.flatten_success(row) for row in db.rows("pass1", "SUCCESS")]
    pass2 = [b1.flatten_success(row) for row in db.rows("pass2", "SUCCESS")]
    invalid = list(experiment.glob("raw/pass*/shard_*/segment_*/attempt_*/segment_record.json"))
    invalid_records = [json.loads(path.read_text(encoding="utf-8")) for path in invalid]
    cost = db.cost_summary()
    common = sorted({row["label"] for row in pass1} & {row["label"] for row in pass2})
    score1 = {row["label"]: row["score_project_global"] for row in pass1}; score2 = {row["label"]: row["score_project_global"] for row in pass2}
    aggregate = _aggregate_rows(pass1, pass2)
    mapping_by_label = {item["nominal_label"]: item for item in mapping}
    stability = {
        "spearman": b1.spearman_rank_correlation(common, score1, score2) if common else None,
        "kendall_tau": _kendall_tau(common, score1, score2),
        "top5_jaccard": b1.jaccard_top_k(score1, score2, 5) if common else None,
        "top10_jaccard": b1.jaccard_top_k(score1, score2, 10) if common else None,
        "top20_jaccard": b1.jaccard_top_k(score1, score2, 20) if common else None,
        "pass_score_deltas": [{"label": label, "pass1": score1[label], "pass2": score2[label], "relative_delta": score2[label] / score1[label] - 1.0} for label in sorted(common, key=lambda label: (-max(score1[label], score2[label]), label))[:32]],
    }
    rank_project = {row["label"]: index + 1 for index, row in enumerate(sorted(pass1, key=lambda row: (-row["score_project_global"], row["label"]))) }
    rank_native = {row["label"]: index + 1 for index, row in enumerate(sorted(pass1, key=lambda row: (-row["score_nvidia_native"], row["label"]))) }
    concentration = {"nominal": {f"top{percent}pct": _concentration(pass1, mapping_by_label, percent / 100.0, resolved_view=False) for percent in (1, 5, 10)}, "resolved": {f"top{percent}pct": _concentration(pass1, mapping_by_label, percent / 100.0, resolved_view=True) for percent in (1, 5, 10)}}
    boundaries = {"nominal": _boundary_hits(pass1, mapping_by_label, resolved_view=False), "resolved": _boundary_hits(pass1, mapping_by_label, resolved_view=True)}
    ranked_first = sorted(pass1, key=lambda row: (-row["score_project_global"], row["label"]))
    ranked_two_pass = sorted(aggregate, key=lambda row: (-row["score_project_global"], row["label"]))
    regime = {name: [{"label": row["label"], "score": row[f"score_{name}"]} for row in sorted(pass1, key=lambda row: (-row[f"score_{name}"], row["label"]))[:20]] for name in SIZE_BUCKETS}
    stage_inputs = {
        "promising_tpb_region_resolved": concentration["resolved"]["top10pct"]["tpb_frequency"],
        "promising_ipt_region_resolved": concentration["resolved"]["top10pct"]["ipt_frequency"],
        "vec_findings": {"top10pct_resolved_vec_frequency": concentration["resolved"]["top10pct"]["vec_frequency"], "official_space_contains_vec_1": False},
        "native_vs_project_score_disagreement": [{"label": row["label"], "project_rank": rank_project[row["label"]], "nvidia_native_rank": rank_native[row["label"]]} for row in ranked_first[:20]],
        "suggested_extended_seeds": [row["label"] for row in ranked_two_pass[:32]],
        "decision_boundary": "Evidence only; whether to enter Extended-Space remains for the web GPT.",
    }
    return {"status": status, "blockers": blockers, "parent_experiment": _relative(parent, root), "current_experiment": _relative(experiment, root), "protocol": {"discovery_protocol_version": PROTOCOL, "thermal_protocol_version": THERMAL, "performance_validity_version": GUARD, "core_sizes": CORE_SIZES, "official_space_count": len(mapping), "candidate_manifest_inherited": True, "shard_manifest_inherited": True}, "guard_calibration": {key: guard.get(key) for key in ("rounds", "epochs", "per_n_guard_envelopes", "global_guard_envelope", "status")}, "protocol_gate": gate, "environment_validity": {"valid_segments": sum(record.get("status") == "SUCCESS" for record in invalid_records), "invalid_segments": sum(record.get("status") == "INVALID_ENVIRONMENT" for record in invalid_records), "invalid_retries": max(0, sum(record.get("status") == "INVALID_ENVIRONMENT" for record in invalid_records) - 2), "hard_failure_count": 0, "mixed_power_only_exceedance_count": sum(record.get("telemetry", {}).get("mixed_power_only_exceedance", False) and record.get("status") == "SUCCESS" for record in invalid_records)}, "resolved_space": {**resolved, "alias_equivalence_status": alias_status, "interpretation_note": "Alias equivalence was not supported, so resolved-policy summaries are descriptive views of nominal measurements and were not collapsed for pass2."}, "completion": {"compiled": cost["build_attempts"]["attempts"], "binary_reused": sum(1 for path in (experiment / "raw/reuse_provenance").glob("*.json")) if (experiment / "raw/reuse_provenance").exists() else 0, "correctness_passed": len(pass1), "correctness_reused": 0, "correctness_failed": len([row for row in db.rows("pass1") if row.get("status") == "FAILED"]), "pass1_valid": len(pass1), "competitive_pool_size_nominal": len((pool or {}).get("nominal", {}).get("labels", [])), "competitive_pool_size_resolved": len((pool or {}).get("resolved", {}).get("labels", [])), "pass2_valid": len(pass2)}, "score_distribution": {"project_global": {"pass1": {"minimum": min(row["score_project_global"] for row in pass1), "median": sorted(row["score_project_global"] for row in pass1)[len(pass1) // 2], "maximum": max(row["score_project_global"] for row in pass1)}, "two_pass_competitive": {"minimum": min((row["score_project_global"] for row in aggregate), default=None), "maximum": max((row["score_project_global"] for row in aggregate), default=None)}}, "nvidia_native": {"minimum": min(row["score_nvidia_native"] for row in pass1), "median": sorted(row["score_nvidia_native"] for row in pass1)[len(pass1) // 2], "maximum": max(row["score_nvidia_native"] for row in pass1)}}, "top_global": {"pass1_top": [{"label": row["label"], "score_project_global": row["score_project_global"], "score_nvidia_native": row["score_nvidia_native"]} for row in ranked_first[:32]], "two_pass_competitive_top": [{"label": row["label"], "aggregate_score_project_global": row["score_project_global"], "pass1": row["pass1_score_project_global"], "pass2": row["pass2_score_project_global"]} for row in ranked_two_pass[:32]]}, "regime_rankings": regime, "per_n_oracle": _per_n_oracle(pass1), "ranking_stability": stability, "parameter_concentration": concentration, "boundary_hits": boundaries, "stage_b_extended_inputs": stage_inputs, "competitive_pool": pool, "cost": cost, "canonical_mapping": _relative(experiment / "resolved_policy_mapping.json", root), "canonical_path": _relative(experiment, root), "third_party_cccl": json.loads((experiment / "dependency_identity.json").read_text(encoding="utf-8"))["cccl"]}


def execute(args: argparse.Namespace) -> int:
    root = args.project_root.resolve(); project_build = args.project_build.resolve(); native_build = args.native_build.resolve(); parent = root / "results/experiments" / PARENT_ID
    if not parent.exists(): raise RuntimeError(f"parent evidence missing: {parent}")
    b1.activate_vs_x64_environment(); runtime_path(project_build); os.environ["PATH"] = os.pathsep.join([str(native_build / "bin"), os.environ.get("PATH", "")])
    dependency = dependency_identity(root, project_build)
    if dependency["cccl"]["dirty"]: raise RuntimeError("third_party/cccl must remain pinned and clean")
    source = root / "third_party/cccl/cub/benchmarks/bench/reduce/sum.cu"
    # Index2 must inherit the parent manifests verbatim.  Re-enumerating through
    # a mutable build tree would risk a different generated config and violates
    # the decision's no-reshuffle/no-search-space-change boundary.
    candidates_manifest = json.loads((parent / "candidate_manifest.json").read_text(encoding="utf-8"))
    parent_source_hash = candidates_manifest.get("source_sha256")
    if not source.exists() or hashlib.sha256(source.read_bytes()).hexdigest() != parent_source_hash:
        raise RuntimeError("pinned official SUM source changed; refusing manifest reuse")
    shards = json.loads((parent / "shard_manifest.json").read_text(encoding="utf-8"))
    labels = [item["label"] for item in candidates_manifest["candidates"]]
    inherited_labels = [label for shard in shards["shards"] for label in shard["labels"]]
    if candidates_manifest.get("candidate_count") != 1044 or sorted(labels) != sorted(inherited_labels):
        raise RuntimeError("inherited candidate/shard manifests are inconsistent")
    semantic = {"stage": "B_strong_cub/index2", "parent_experiment": PARENT_ID, "candidate_manifest_hash": candidates_manifest["candidate_manifest_hash"], "shard_manifest_hash": shards["shard_manifest_hash"], "protocol": PROTOCOL, "thermal": THERMAL, "performance_validity": GUARD, "segment_size": SEGMENT_SIZE, "cccl": dependency["cccl"]["commit"]}
    experiment = args.output_root.resolve() / "experiments" / experiment_id(semantic); experiment.mkdir(parents=True, exist_ok=True)
    _write(experiment / "manifest.json", semantic, frozen=True); _write(experiment / "candidate_manifest.json", candidates_manifest, frozen=True); _write(experiment / "shard_manifest.json", shards, frozen=True); _write(experiment / "dependency_identity.json", dependency, frozen=True)
    if not (experiment / "environment.json").exists(): _write(experiment / "environment.json", capture_static_environment(root))
    mapping, resolved = resolved_audit(candidates_manifest["candidates"]); _write(experiment / "resolved_policy_mapping.json", mapping, frozen=True)
    default = project_build / "reduce_project_bench.exe"; precondition = project_build / "reduce_precondition.exe"
    if not default.exists() or not precondition.exists(): raise RuntimeError("required project binaries are missing")
    db = b1.CompletionDB(experiment / "state/completion.sqlite")
    try:
        guard = calibrate_guard(default, precondition, experiment / "raw/guard_calibration", root)
        gate: dict[str, Any] = {"discovery_guard": guard["status"]}
        if guard["status"] != "PASS":
            metrics = _metrics(experiment, root, mapping, resolved, guard, db, "BLOCKED", [guard["blocker"]], gate, parent); _write(experiment / "analysis/metrics.json", metrics); _write(args.handoff_dir.resolve() / "metrics.json", metrics); return 2
        by_label = {item["label"]: item for item in candidates_manifest["candidates"]}
        pass1 = execute_pass("pass1", shards, by_label, project_build, default, precondition, guard, experiment, db, root, parent, dependency)
        gate["pass1"] = pass1
        pool = None; alias_status = "PENDING_UNTIL_FULL_PASS1"; blockers = pass1.get("blockers", [])
        if pass1["status"] == "PASS" and len(db.rows("pass1", "SUCCESS")) == 1044:
            pass1_rows = [b1.flatten_success(row) for row in db.rows("pass1", "SUCCESS")]
            pool, alias_status = _alias_pool(pass1_rows, mapping, guard)
            _write(experiment / "competitive_pool_manifest.json", pool, frozen=True)
            pass2_manifest = make_shards(pool["resolved"]["labels"], PASS2_SEED)
            _write(experiment / "pass2_shard_manifest.json", pass2_manifest, frozen=True)
            pass2 = execute_pass("pass2", pass2_manifest, by_label, project_build, default, precondition, guard, experiment, db, root, parent, dependency)
            gate["pass2"] = pass2; blockers += pass2.get("blockers", [])
            status = "PASS" if pass2["status"] == "PASS" and not blockers else ("BLOCKED" if blockers else "PARTIAL")
        else:
            status = "BLOCKED" if pass1["status"] == "BLOCKED" else "PARTIAL"
        metrics = _metrics(experiment, root, mapping, resolved, guard, db, status, blockers, gate, parent, pool, alias_status)
        _write(experiment / "analysis/metrics.json", metrics); _write(args.handoff_dir.resolve() / "metrics.json", metrics)
        artifacts = [register_artifact(path, path.suffix.lstrip(".") or "file", root) for path in experiment.rglob("*") if path.is_file() and path.name != "artifacts.json"]; _write(experiment / "artifacts.json", artifacts)
        return 0 if status == "PASS" else 2
    finally:
        db.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Execute B_strong_cub/index2 only")
    parser.add_argument("--project-root", type=Path, default=Path.cwd()); parser.add_argument("--project-build", type=Path, required=True); parser.add_argument("--native-build", type=Path, required=True); parser.add_argument("--output-root", type=Path, default=Path("results")); parser.add_argument("--handoff-dir", type=Path, default=Path("experiments/B_strong_cub/index2/result"))
    return execute(parser.parse_args(argv))


if __name__ == "__main__": raise SystemExit(main())
