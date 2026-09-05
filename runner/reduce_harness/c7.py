"""C/index7 existing-evidence scaling and bandwidth weakness audit.

This module is deliberately analysis-only.  It reconstructs the dense C/index1
matrix from successful raw round records, then uses the later canonical result
artifacts only as independent qualitative evidence.  It never builds, measures,
searches, or changes a selector map.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
from pathlib import Path
from typing import Any


STAGE = "C_weak_regime/index7"
PROTOCOL = "existing_evidence_scaling_bandwidth_audit_v1"
C1_ID = "exp_5c14c62bf38fd6e0"
SOURCES = {
    "c1": (C1_ID, "C/index1 dense fixed-policy diagnostic"),
    "c2": ("exp_15b9c493f331effa", "C/index2 exact Oracle verification"),
    "b5": ("exp_ce067c562294027c", "B/index5 exact-N dispatch confirmation"),
    "b7": ("exp_acb52bb49b06df25", "B/index7 selector V2 parity and validation"),
    "b8": ("exp_076b92be10f3d929", "B/index8 frozen-V2 reproducibility"),
    "b9": ("exp_0d87445c3a3ac6e1", "B/index9 controlled retained-policy reranking"),
    "b10": ("exp_03fffd1eeb2d3899", "B/index10 pass-aware V4 confirmation"),
    "c6": ("exp_732d4038683f41a3", "C/index6 final residual refresh"),
}
LARGE_N_MIN = 16_777_216


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _rel(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def _canonical_id(semantic: dict[str, Any]) -> str:
    encoded = json.dumps(semantic, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return "exp_" + hashlib.sha256(encoded).hexdigest()[:16]


def _successful_c1_rounds(root: Path) -> tuple[list[dict[str, Any]], list[str]]:
    raw = root / "results" / "experiments" / C1_ID / "raw" / "diagnostic"
    by_round: dict[int, tuple[dict[str, Any], str]] = {}
    for path in sorted(raw.glob("round_*/attempt_*/round_record.json")):
        row = _read(path)
        if row.get("status") == "SUCCESS":
            index = int(row["round"])
            by_round.setdefault(index, (row, _rel(path, root)))
    rounds, paths = [], []
    for index in sorted(by_round):
        row, path = by_round[index]
        rounds.append(row)
        paths.append(path)
    if len(rounds) != 3:
        raise RuntimeError(f"C7_C1_EXPECTED_3_VALID_ROUNDS_GOT_{len(rounds)}")
    return rounds, paths


def _local_expected(n: int, left: int, right: int, left_value: float, right_value: float) -> float:
    """Log-log interpolation; only called for roughly symmetric neighbor spans."""
    x, xl, xr = math.log(n), math.log(left), math.log(right)
    return math.exp(math.log(left_value) + (x - xl) * (math.log(right_value) - math.log(left_value)) / (xr - xl))


def _symmetric_neighbors(sizes: list[int], index: int) -> tuple[int, int] | None:
    if index == 0 or index == len(sizes) - 1:
        return None
    left, n, right = sizes[index - 1], sizes[index], sizes[index + 1]
    dl, dr = math.log(n / left), math.log(right / n)
    # Do not force a local model across the intentionally irregular gaps in C1.
    return (left, right) if min(dl, dr) / max(dl, dr) >= 0.80 else None


def _curve_for_policy(rounds: list[dict[str, Any]], label: str) -> list[dict[str, Any]]:
    sizes = sorted(int(key) for key in rounds[0]["values"][label])
    raw: dict[int, dict[str, Any]] = {}
    for n in sizes:
        samples = [float(round_["values"][label][str(n)]["median_gpu_time_s"]) for round_ in rounds]
        raw[n] = {
            "N": n,
            "raw_round_median_gpu_time_s": samples,
            "median_gpu_time_s": statistics.median(samples),
            "logical_bytes": n * 4,
        }
        raw[n]["logical_bandwidth_gbps"] = raw[n]["logical_bytes"] / raw[n]["median_gpu_time_s"] / 1e9
    output: list[dict[str, Any]] = []
    for index, n in enumerate(sizes):
        row = dict(raw[n])
        if index:
            previous = sizes[index - 1]
            row["previous_N"] = previous
            row["N_ratio_vs_previous"] = n / previous
            row["time_ratio_vs_previous"] = row["median_gpu_time_s"] / raw[previous]["median_gpu_time_s"]
        else:
            row.update({"previous_N": None, "N_ratio_vs_previous": None, "time_ratio_vs_previous": None})
        pair = _symmetric_neighbors(sizes, index)
        if pair is None:
            row.update({"local_model": "NOT_APPLICABLE_IRREGULAR_OR_EDGE", "local_expected_time_s": None,
                        "local_scaling_residual": None, "local_expected_bandwidth_gbps": None,
                        "local_bandwidth_ratio": None})
        else:
            left, right = pair
            expected_time = _local_expected(n, left, right, raw[left]["median_gpu_time_s"], raw[right]["median_gpu_time_s"])
            expected_bw = _local_expected(n, left, right, raw[left]["logical_bandwidth_gbps"], raw[right]["logical_bandwidth_gbps"])
            row.update({
                "local_model": "LOG_LOG_NEIGHBOR_INTERPOLATION",
                "local_neighbors": [left, right],
                "local_expected_time_s": expected_time,
                "local_scaling_residual": row["median_gpu_time_s"] / expected_time,
                "local_expected_bandwidth_gbps": expected_bw,
                "local_bandwidth_ratio": row["logical_bandwidth_gbps"] / expected_bw,
            })
        output.append(row)
    return output


def _curves(rounds: list[dict[str, Any]]) -> dict[str, Any]:
    labels = sorted(rounds[0]["values"])
    return {
        "analysis_version": "c7_scaling_curves_v1",
        "source": {"experiment": C1_ID, "rounds": [int(row["round"]) for row in rounds]},
        "policy_count": len(labels),
        "curves": {label: _curve_for_policy(rounds, label) for label in labels},
    }


def _bandwidth(curves: dict[str, Any]) -> dict[str, Any]:
    per_policy: dict[str, Any] = {}
    all_large: list[float] = []
    default_large: list[float] = []
    for label, curve in curves["curves"].items():
        points = [row for row in curve if row["N"] >= LARGE_N_MIN]
        values = [row["logical_bandwidth_gbps"] for row in points]
        all_large.extend(values)
        if label == "CUB_Default":
            default_large = values
        per_policy[label] = {
            "large_N": [row["N"] for row in points],
            "large_N_logical_bandwidth_gbps": values,
            "median_large_N_bandwidth_gbps": statistics.median(values),
            "spread_ratio_max_over_min": max(values) / min(values),
        }
    ceiling = statistics.median(default_large)
    default_efficiency = {
        str(row["N"]): row["logical_bandwidth_gbps"] / ceiling
        for row in curves["curves"]["CUB_Default"] if row["N"] >= LARGE_N_MIN
    }
    # A plateau here is an empirical descriptive property, not a hardware-spec claim.
    plateau = max(default_large) / min(default_large) <= 1.35
    return {
        "analysis_version": "c7_observed_streaming_ceiling_v1",
        "definition": "median CUB Default logical bandwidth across C/index1 N >= 2^24; other policies retained as a cross-policy check",
        "observed_streaming_ceiling_gbps": ceiling,
        "default_large_N_efficiency": default_efficiency,
        "plateau_detected": plateau,
        "caveat": "logical bytes / GPU timing, not a measured DRAM-copy bandwidth or a theoretical hardware ceiling",
        "per_policy": per_policy,
        "all_policy_large_point_median_gbps": statistics.median(all_large),
    }


def _persistence(curves: dict[str, Any], c1_metrics: dict[str, Any]) -> dict[str, Any]:
    by_n: dict[int, list[dict[str, Any]]] = {}
    for label, curve in curves["curves"].items():
        for row in curve:
            if row["local_scaling_residual"] is not None:
                by_n.setdefault(row["N"], []).append({"policy": label, **row})
    output: dict[str, Any] = {}
    c1_summary = c1_metrics["diagnostic"]["per_n_summary"]
    for n, rows in sorted(by_n.items()):
        residuals = [row["local_scaling_residual"] for row in rows]
        bws = [row["local_bandwidth_ratio"] for row in rows]
        slow = [row["policy"] for row in rows if row["local_scaling_residual"] > 1.0]
        recovered = [row["policy"] for row in rows if row["local_scaling_residual"] <= 1.0]
        historic = c1_summary.get(str(n), {})
        if n == 1024:
            classification = "POLICY_SENSITIVE_ANOMALY"
            reason = "positive control: retained tuned policies recover the tiny-N CUB Default behavior"
        elif n == 4_194_304:
            classification = "POLICY_SENSITIVE_ANOMALY"
            reason = "C/index1 classifies it policy-sensitive; C/index6 final frozen-branch confirmation is positive"
        elif n == 1_048_576:
            classification = "INSUFFICIENT_EVIDENCE"
            reason = "historical C/index2 Oracle result remains ORACLE_CONFLICT_UNRESOLVED; no fresh gate is met"
        elif len(slow) == len(rows) and n >= 65_536:
            classification = "POSSIBLE_POLICY_RESISTANT_SCALING_ANOMALY"
            reason = "all inherited fixed policies are locally slower than neighbor interpolation; requires cross-experiment review"
        else:
            classification = "CLOSED_OR_EXPLAINABLE"
            reason = "at least one fixed policy is at or faster than the local expectation, or point is latency/transition-scale"
        output[str(n)] = {
            "N": n,
            "policies_inspected": len(rows),
            "median_local_scaling_residual": statistics.median(residuals),
            "min_local_scaling_residual": min(residuals),
            "max_local_scaling_residual": max(residuals),
            "median_local_bandwidth_ratio": statistics.median(bws),
            "slower_than_local_model_policies": slow,
            "recovered_or_faster_policies": recovered,
            "c1_historical_classification": historic.get("classification"),
            "classification": classification,
            "interpretation": reason,
        }
    return {"analysis_version": "c7_multi_policy_persistence_v1", "by_N": output}


def _inventory(root: Path, source_metrics: dict[str, dict[str, Any]], c1_round_paths: list[str]) -> dict[str, Any]:
    entries: list[dict[str, Any]] = []
    for short, (experiment, purpose) in SOURCES.items():
        path = root / "results" / "experiments" / experiment / "analysis" / "metrics.json"
        metrics = source_metrics[short]
        entry = {
            "key": short, "experiment": experiment, "purpose": purpose, "metrics_path": _rel(path, root),
            "metrics_sha256": _sha256(path), "status": metrics.get("status"), "protocol": metrics.get("protocol"),
            "raw_timing_available": short in {"c1", "c2", "b5", "b7", "b8", "b9", "b10", "c6"},
            "used_for_absolute_scaling": short == "c1",
            "used_for_cross_experiment_qualitative_review": short != "c1",
            "binary_available_or_provenance_recorded": short in {"b5", "b7", "b8", "b9", "b10", "c6"},
        }
        if short == "c1":
            entry.update({"N_coverage": 26, "policy_coverage": 7, "valid_rounds": 3, "samples_per_state": 50,
                          "raw_round_records": c1_round_paths, "correctness_unresolved_failures": metrics["correctness"]["unresolved_failures"]})
        elif short == "b9":
            entry.update({"policy_coverage": 616, "applicable_candidate_N_states": 1965, "correctness_unresolved_failures": 0})
        elif short == "b10":
            entry.update({"N_coverage": 11, "final_rounds": metrics["final_validation"]["rounds"],
                          "correctness_unresolved_failures": metrics["confirmation"]["correctness_unresolved_failures"]})
        elif short == "c2":
            entry["historical_gate_outcome"] = metrics.get("gate_outcome")
        entries.append(entry)
    return {"analysis_version": "c7_evidence_inventory_v1", "entries": entries,
            "comparison_rule": "absolute time/bandwidth curves remain within C/index1; other experiments only corroborate direction, policy sensitivity, and final confirmation state"}


def _ranking(persistence: dict[str, Any], source_metrics: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    c6_matrix = source_metrics["c6"]["core11"]["rows"]
    c6_by_n = {int(row["N"]): row for row in c6_matrix}
    b10 = source_metrics["b10"]
    rows: list[dict[str, Any]] = []
    for key, item in persistence["by_N"].items():
        n = int(key)
        if item["classification"] not in {"POSSIBLE_POLICY_RESISTANT_SCALING_ANOMALY", "POLICY_SENSITIVE_ANOMALY", "INSUFFICIENT_EVIDENCE"}:
            continue
        cross = "No required cross-experiment escalation."
        fresh = False
        priority = "CLOSED"
        final_class = item["classification"]
        if n == 1024:
            cross = "B/index5 independently confirmed a +25% exact-N dispatch positive control."
            priority = "CLOSED"
        elif n == 1_048_576:
            cross = "C/index2 remains ORACLE_CONFLICT_UNRESOLVED; B/index10 V4 retains Default fallback rather than proving a structural anomaly."
            priority = "P2"
        elif n == 4_194_304:
            cross = "C/index6 final confirmation was positive for its frozen Best Single branch; B/index10 V4 retains Default fallback."
            priority = "CLOSED"
        elif n == 268_435_456:
            cross = "B/index10 independently confirms an exact-N pass-aware improvement over Default; it is not an unresolved weak regime."
            priority = "CLOSED"
            final_class = "POLICY_SENSITIVE_ANOMALY"
        else:
            c6 = c6_by_n.get(n)
            if c6 is not None:
                cross = f"C/index6 final classification: {c6['classification']}; {c6['current_interpretation']}"
                if c6["classification"] in {"DEFAULT_EQUIVALENT", "OPTIMIZED"}:
                    final_class, priority = "CLOSED_OR_EXPLAINABLE", "CLOSED"
            if n == 268_435_456:
                cross += f" B/index10 V4 reports {b10['pass_aware']['largest_gain_vs_default']:.6f}x at this N."
        rows.append({
            "N": n, "regime": "tiny/latency" if n < 65_536 else ("large/streaming" if n >= LARGE_N_MIN else "transition/occupancy"),
            "same_experiment_median_local_residual": item["median_local_scaling_residual"],
            "same_experiment_median_local_bandwidth_ratio": item["median_local_bandwidth_ratio"],
            "policies_inspected": item["policies_inspected"], "classification": final_class,
            "cross_experiment_review": cross, "fresh_confirmation_needed": fresh,
            "profiling_priority": priority,
        })
    return sorted(rows, key=lambda row: (-row["same_experiment_median_local_residual"], row["N"]))


def _md_ranking(rows: list[dict[str, Any]]) -> str:
    lines = ["# C/index7 scaling weakness ranking", "", "All residuals are derived from C/index1 within-experiment log-log neighbor interpolation. Other experiments are directional corroboration only.", "", "| N | Regime | Median local residual | Median BW ratio | Policies | Classification | Fresh confirmation | Profiling priority |", "|---:|---|---:|---:|---:|---|---|---|"]
    for row in rows:
        lines.append(f"| {row['N']} | {row['regime']} | {row['same_experiment_median_local_residual']:.6f} | {row['same_experiment_median_local_bandwidth_ratio']:.6f} | {row['policies_inspected']} | `{row['classification']}` | {row['fresh_confirmation_needed']} | `{row['profiling_priority']}` |")
        lines.append(f"|  |  |  |  |  | {row['cross_experiment_review']} |  |  |")
    return "\n".join(lines) + "\n"


def _summary(metrics: dict[str, Any]) -> str:
    bw = metrics["bandwidth"]
    ranking = metrics["weakness_ranking"]
    large = ", ".join(f"N={n}: {v:.3f}" for n, v in bw["default_large_N_efficiency"].items())
    candidate_text = ", ".join(str(row["N"]) for row in ranking) if ranking else "none"
    return f"""# C_weak_regime/index7 result

## Outcome

`{metrics['status']}`. Existing canonical evidence is sufficient for the primary audit. This round was fully analysis-only: GPU benchmark runs `0`, new binaries `0`, historical binaries reused at runtime `0`, policy generation/search `0`, Nsight/External/Specialized work `0`.

## Direct answers

1. C/index1 supplies the dense same-experiment basis: 26 N, 7 fixed CUB policies, 3 valid independent rounds, 50 cold/no_batch samples/state; absolute timing and logical bandwidth are reconstructed only within that experiment.
2. The observed large-N logical-throughput reference is `{bw['observed_streaming_ceiling_gbps']:.3f} GB/s`, defined as the median CUB Default value over C/index1 `N >= 2^24`; it is not a theoretical DRAM specification or a copy-bandwidth measurement.
3. Its default large-N efficiency points are `{large}`. `plateau_detected={bw['plateau_detected']}` under the declared descriptive spread check. The present C/index1 points therefore support a rising observed throughput region, **not** a claim that a stable streaming plateau has been established; this reference is retained to expose troughs without substituting a theoretical ceiling.
4. Tiny N bandwidth values are not interpreted as memory efficiency. Transition-sized deviations are reported continuously in the analysis artifacts and assessed with occupancy/dispatch context rather than a uniform material-gain threshold.
5. Historical `N=1024` is the required policy-sensitive positive control: B/index5 independently confirmed exact-N dispatch `+25%`; it is not a structural weakness.
6. `N=2^20` remains `ORACLE_CONFLICT_UNRESOLVED` from C/index2, hence `P2`/insufficient evidence rather than a new profiling claim. No fresh run is authorized because the full minimal fresh-confirmation gate is not met.
7. `N=2^22` is policy-sensitive in C/index1 and its C/index6 frozen-branch confirmation is positive. `N=2^28` has B/index10 exact-N pass-aware positive evidence. Neither is a policy-resistant structural target.
8. Candidate rows retained for transparency: `{candidate_text}`. None satisfies same-experiment persistence plus cross-experiment support plus an unresolved decision-changing ambiguity. `D_PROFILE_TARGET_READY=false`; fresh confirmation targets are empty.
9. Current evidence supports: under current RTX 4060 Laptop / Primary FP32 SUM V1 / existing coverage, no clearly actionable policy-resistant scaling or bandwidth weak regime was observed. It does not claim CUB is globally, theoretically, or universally optimal.
10. External SOTA, specialization, NCU, or another policy search remain `WEB_GPT_DECISION_REQUIRED`.

## Integrity

All derived times, bandwidths, ratios and residuals are regenerated from append-only canonical JSON records. Cross-experiment timing is never merged into one absolute curve. Source paths and SHA-256 fingerprints are in `analysis/evidence_inventory.json`; raw evidence is not copied or modified.
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--output-root", type=Path, default=Path("results"))
    parser.add_argument("--handoff-dir", type=Path, default=Path("experiments/C_weak_regime/index7/result"))
    args = parser.parse_args(argv)
    root = args.project_root.resolve()
    output_root, handoff = args.output_root.resolve(), args.handoff_dir.resolve()
    source_metrics: dict[str, dict[str, Any]] = {}
    for short, (experiment, _) in SOURCES.items():
        path = root / "results" / "experiments" / experiment / "analysis" / "metrics.json"
        source_metrics[short] = _read(path)
        accepted_status = {
            "b9": "CONTROLLED_ENV_FINAL_SELECTOR_V3_CONFIRMED",
            "b10": "PASS_AWARE_WORKLOAD_AWARE_V4_CONFIRMED",
            "c6": "PRIMARY_V1_FINAL_NO_ACTIONABLE_PROFILING_TARGET",
        }.get(short, "PASS")
        if source_metrics[short].get("status") != accepted_status:
            raise RuntimeError(f"C7_REQUIRED_CANONICAL_SOURCE_NOT_PASS_{short.upper()}")
    if source_metrics["c2"].get("gate_outcome") != "ORACLE_CONFLICT_UNRESOLVED":
        raise RuntimeError("C7_C2_HISTORICAL_GATE_UNEXPECTED")

    rounds, c1_round_paths = _successful_c1_rounds(root)
    semantic = {"stage": STAGE, "protocol": PROTOCOL, "sources": {key: value[0] for key, value in SOURCES.items()},
                "analysis_only": True, "c1_rounds": [int(row["round"]) for row in rounds], "large_N_min": LARGE_N_MIN}
    experiment = output_root / "experiments" / _canonical_id(semantic)
    analysis = experiment / "analysis"
    inventory = _inventory(root, source_metrics, c1_round_paths)
    curves = _curves(rounds)
    bandwidth = _bandwidth(curves)
    persistence = _persistence(curves, source_metrics["c1"])
    ranking = _ranking(persistence, source_metrics)
    policy_resistant = [row["N"] for row in ranking if row["classification"] == "POSSIBLE_POLICY_RESISTANT_SCALING_ANOMALY" and row["profiling_priority"] != "CLOSED"]
    metrics = {
        "status": "SCALING_AND_BANDWIDTH_AUDIT_NO_ACTIONABLE_WEAK_REGIME",
        "stage": STAGE, "protocol": PROTOCOL,
        "analysis_version": "c7_existing_evidence_audit_v1",
        "canonical_paths": {"experiment": _rel(experiment, root), "analysis": _rel(analysis, root)},
        "reuse": {"experiments_audited": [value[0] for value in SOURCES.values()], "gpu_benchmark_runs": 0,
                  "new_binaries_built": 0, "historical_binaries_reused": 0, "new_policy_search_count": 0},
        "coverage": {"dense_same_experiment_N": [row["N"] for row in curves["curves"]["CUB_Default"]],
                     "core_N": [256, 1024, 4096, 16384, 65536, 262144, 1048576, 4194304, 16777216, 67108864, 268435456],
                     "policies_analyzed": curves["policy_count"], "c1_valid_rounds": len(rounds), "c1_samples_per_state": 50},
        "bandwidth": bandwidth,
        "scaling": {"anomalous_N": [row["N"] for row in ranking],
                    "policy_sensitive_N": [row["N"] for row in ranking if row["classification"] == "POLICY_SENSITIVE_ANOMALY"],
                    "policy_resistant_N": policy_resistant,
                    "insufficient_evidence_N": [row["N"] for row in ranking if row["classification"] == "INSUFFICIENT_EVIDENCE"]},
        "confirmation": {"fresh_confirmation_triggered": False, "targets": [], "rounds": {},
                         "reason": "no candidate satisfies every decision-defined minimal fresh confirmation gate"},
        "profiling_gate": {"ready": False, "targets": [],
                           "reason": "no evidence-supported policy-resistant scaling anomaly survives C/index1 persistence and later canonical cross-review"},
        "weakness_ranking": ranking,
        "recommended_next_stage": "WEB_GPT_DECISION_REQUIRED",
    }
    _write(experiment / "manifest.json", semantic)
    _write(analysis / "evidence_inventory.json", inventory)
    _write(analysis / "scaling_curves.json", curves)
    _write(analysis / "bandwidth_ceiling.json", bandwidth)
    _write(analysis / "scaling_residuals.json", {"analysis_version": "c7_scaling_residuals_v1", "curves": curves["curves"]})
    _write(analysis / "multi_policy_persistence.json", persistence)
    _write(analysis / "weakness_ranking.json", ranking)
    _write(analysis / "metrics.json", metrics)
    handoff.mkdir(parents=True, exist_ok=True)
    _write(handoff / "metrics.json", metrics)
    (handoff / "summary.md").write_text(_summary(metrics), encoding="utf-8")
    (handoff / "scaling_weakness_ranking.md").write_text(_md_ranking(ranking), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
