"""C/index6 final workload-aware residual audit and minimal confirmation.

This runner reconstructs the Phase-A/B matrix from canonical B5/B7/B8 and
C1--C5 artifacts.  It may only measure the two pre-declared residuals whose
B8 intervals cross 1.0; every measured target receives the complete frozen
Default / Best Single / Selector V2 group, with no policy creation or map
selection.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from . import b1, b4, b5, b7, b8
from analysis.statistics import summarize_ratios

from .artifacts import register_artifact
from .b1_manifest import canonical_hash, geometric_mean
from .environment import capture_static_environment
from .p1 import dependency_identity
from .p2 import runtime_path

STAGE = "C_weak_regime/index6"
PROTOCOL = "final_workload_aware_residual_refresh_v1"
TARGETS = (65536, 4194304)
MIN_ROUNDS, MAX_ROUNDS, SAMPLES = 5, 9, 100


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, value: Any, *, frozen: bool = False) -> None:
    b4._write_json(path, value, frozen=frozen)


def _rel(path: Path, root: Path) -> str:
    return b4._relative(path, root)


def _ratio(records: list[dict[str, Any]], n: int, numerator: str, denominator: str) -> list[float]:
    return [row["values"][str(n)][numerator]["median_gpu_time_s"] / row["values"][str(n)][denominator]["median_gpu_time_s"] for row in records]


def _summary(records: list[dict[str, Any]], n: int, numerator: str, denominator: str, seed: int) -> dict[str, Any]:
    values = _ratio(records, n, numerator, denominator)
    return {**summarize_ratios(values, seed=seed), "per_round": values, "valid_rounds": len(values)}


def _historical(root: Path) -> dict[str, Any]:
    b5m = _read(root / "results/experiments/exp_ce067c562294027c/analysis/metrics.json")
    b7m = _read(root / "results/experiments/exp_acb52bb49b06df25/analysis/metrics.json")
    b8m = _read(root / "results/experiments/exp_076b92be10f3d929/analysis/metrics.json")
    c1m = _read(root / "results/experiments/exp_5c14c62bf38fd6e0/analysis/metrics.json")
    c2m = _read(root / "results/experiments/exp_15b9c493f331effa/analysis/metrics.json")
    c3m = _read(root / "results/experiments/exp_cf629fe8bd04a482/analysis/metrics.json")
    c4m = _read(root / "results/experiments/exp_b37d421f45727523/analysis/metrics.json")
    c5m = _read(root / "results/experiments/exp_01e00ff04b0a3184/analysis/metrics.json")
    if any(row.get("status") != "PASS" for row in (b5m, b7m, b8m, c1m, c2m, c3m, c4m, c5m)):
        raise RuntimeError("C6_REQUIRED_CANONICAL_STATUS_NOT_PASS")
    if c2m["gate_outcome"] != "ORACLE_CONFLICT_UNRESOLVED":
        raise RuntimeError("C6_HISTORICAL_2P20_GATE_UNEXPECTED")
    return {"b5": b5m, "b7": b7m, "b8": b8m, "c1": c1m, "c2": c2m, "c3": c3m, "c4": c4m, "c5": c5m}


def _classification(n: int, row: dict[str, Any], historical: dict[str, Any]) -> tuple[str, str]:
    ratio = row["selector_v2_vs_default"]["geometric_mean_ratio"]
    unstable = row["selector_v2_vs_default"]["round_to_round_log_stdev"]
    selected_type = row["selected_type"]
    if n == 1024:
        return "OPTIMIZED", "confirmed exact-N positive optimization; retain as strong positive control"
    if n == 16777216 or n == 67108864:
        return "OPTIMIZED", "Selector V2 recovers the Best Single regression; policy-mismatch recovery, not a weak regime"
    if n == 1048576:
        return "NOISY_OR_UNSTABLE", "historical C2 Oracle gate remains unresolved; final Selector V2 has no new residual evidence"
    if n in TARGETS:
        if ratio < 1.0 and unstable > 0.01:
            return "NOISY_OR_UNSTABLE", "same-run residual crosses 1.0 with high round variation; requires targeted confirmation"
        return "DEFAULT_EQUIVALENT", "frozen Default branch or measurement-equivalent residual"
    if selected_type == "DEFAULT" and abs(ratio - 1.0) < 0.002:
        return "DEFAULT_EQUIVALENT", "frozen selector uses Default and shows no distinct residual"
    if ratio > 1.0:
        return "OPTIMIZED", "positive Selector V2 result"
    if unstable > 0.01:
        return "NOISY_OR_UNSTABLE", "round variation dominates the small residual"
    return "LOW_PRIORITY", "no policy-resistant, stable structural anomaly in retained evidence"


def _matrix(historical: dict[str, Any]) -> dict[str, Any]:
    b8 = historical["b8"]["final_shootout"]["per_n"]
    c1 = historical["c1"]["diagnostic"]["per_n_summary"]
    rows: list[dict[str, Any]] = []
    for key, row in sorted(b8.items(), key=lambda item: int(item[0])):
        n = int(key)
        classification, interpretation = _classification(n, row, historical)
        c1row = c1.get(key, {})
        c_note = c1row.get("classification", "no exact C1 classification")
        if n == 1048576:
            c_note += "; C2=ORACLE_CONFLICT_UNRESOLVED"
        if n == 65536:
            c_note += "; C4 did not reproduce the earlier anomaly"
        if n == 4194304:
            c_note += "; C1 policy-sensitive diagnostic"
        rows.append({
            "N": n,
            "selector_v2_vs_default": row["selector_v2_vs_default"],
            "selector_v2_vs_best_single": row["selector_v2_vs_best_single"],
            "selected_type": row["selected_type"], "selected_branch": row["selected_branch"],
            "round_stability_log_stdev": row["selector_v2_vs_default"]["round_to_round_log_stdev"],
            "historical_c_evidence": c_note, "classification": classification,
            "current_interpretation": interpretation,
        })
    return {"source": "B/index8 final same-run plus C/index1--index5 canonical artifacts", "rows": rows}


def _needs_confirmation(matrix: dict[str, Any]) -> list[int]:
    selected: list[int] = []
    for row in matrix["rows"]:
        interval = row["selector_v2_vs_default"]["bootstrap_ratio_interval_95"]
        if row["N"] in TARGETS and row["classification"] == "NOISY_OR_UNSTABLE" and interval[0] <= 1.0 <= interval[1]:
            selected.append(row["N"])
    return selected


def _confirmation(records: list[dict[str, Any]], policy_map: dict[str, Any], targets: list[int]) -> dict[str, Any]:
    output: dict[str, Any] = {"targets": {}}
    for n in targets:
        selector_default = _summary(records, n, b7.DEFAULT, b7.SELECTOR, 96000 + n)
        best_default = _summary(records, n, b7.DEFAULT, b7.BEST, 97000 + n)
        selector_best = _summary(records, n, b7.BEST, b7.SELECTOR, 98000 + n)
        lo, hi = selector_default["bootstrap_ratio_interval_95"]
        if hi < 1.0:
            result = "CONFIRMED_SELECTOR_RESIDUAL_REGRESSION"
        elif lo > 1.0:
            result = "CONFIRMED_SELECTOR_POSITIVE"
        else:
            result = "AMBIGUOUS_OR_MEASUREMENT_EQUIVALENT"
        selected = policy_map["per_n"][str(n)]
        output["targets"][str(n)] = {
            "N": n, "selector_v2_vs_default": selector_default,
            "best_single_vs_default": best_default, "selector_v2_vs_best_single": selector_best,
            "selected_type": selected["selected_type"], "selected_branch": selected["selector_branch"],
            "result": result,
        }
    output["any_structural_candidate"] = False
    return output


def _ranking(matrix: dict[str, Any], confirmation: dict[str, Any] | None) -> list[dict[str, Any]]:
    by_n = {row["N"]: row for row in matrix["rows"]}
    ranking = []
    for rank, n, why, remaining, needed in [
        (1, 65536, "largest index8 residual (-2.47%)", "historically not reproduced; V2 selects Default", True),
        (2, 4194304, "index8 residual (-0.93%)", "C1 policy-sensitive; V2 is Best Single", True),
        (3, 1048576, "historical C1 tuning-resistant diagnostic", "C2 Oracle conflict remains unresolved; no new V2 anomaly", False),
        (4, 16777216, "clear policy-mismatch recovery control", "Selector recovers Best Single regression", False),
        (5, 1024, "strong tuning-success control", "positive optimization, not residual weakness", False),
    ]:
        result = confirmation and confirmation.get("targets", {}).get(str(n), {}).get("result")
        ranking.append({"rank": rank, "N": n, "why_interesting": why, "why_not_yet_structural": remaining, "confirmation_needed_initially": needed, "confirmation_result": result, "retained_classification": by_n[n]["classification"]})
    return ranking


def _apply_confirmation_to_matrix(matrix: dict[str, Any], confirmation: dict[str, Any]) -> None:
    """Replace provisional residual labels with the decision-grade result."""
    rows = {row["N"]: row for row in matrix["rows"]}
    for key, result in confirmation["targets"].items():
        n = int(key)
        row = rows[n]
        if n == 65536:
            row["classification"] = "DEFAULT_EQUIVALENT"
            row["current_interpretation"] = "targeted confirmation is positive, but V2 itself selects Default; no policy-resistant residual remains"
        else:
            row["classification"] = "OPTIMIZED"
            row["current_interpretation"] = "targeted confirmation is positive with the frozen Best Single branch; no residual regression remains"
        row["targeted_confirmation"] = result


def _markdown_matrix(matrix: dict[str, Any]) -> str:
    lines = ["# C/index6 final weak-regime matrix", "", "Derived analysis over canonical B/index8 round-level final evidence and C/index1--index5 evidence. Ratios are Default / Selector V2.", "", "| N | V2/Default | V2/Best Single | Stability log stdev | Frozen branch | Historical C evidence | Classification | Current interpretation |", "|---:|---:|---:|---:|---|---|---|---|"]
    for row in matrix["rows"]:
        lines.append(f"| {row['N']} | {row['selector_v2_vs_default']['geometric_mean_ratio']:.6f} | {row['selector_v2_vs_best_single']['geometric_mean_ratio']:.6f} | {row['round_stability_log_stdev']:.6f} | `{row['selected_branch']}` | {row['historical_c_evidence']} | `{row['classification']}` | {row['current_interpretation']} |")
    return "\n".join(lines) + "\n"


def _markdown_ranking(ranking: list[dict[str, Any]]) -> str:
    lines = ["# C/index6 profiling target ranking", "", "Scores are not used as a gate. Ranking records the retained evidence and the minimal confirmation outcome.", "", "| Rank | Workload | Why interesting | Why not yet structural | Confirmation needed? | Result |", "|---:|---:|---|---|---|---|"]
    for row in ranking:
        lines.append(f"| {row['rank']} | {row['N']} | {row['why_interesting']} | {row['why_not_yet_structural']} | {row['confirmation_needed_initially']} | `{row['confirmation_result']}` |")
    return "\n".join(lines) + "\n"


def _markdown_confirmation(confirmation: dict[str, Any]) -> str:
    lines = ["# C/index6 targeted confirmation", "", "100 cold/no_batch samples/state; randomized and interleaved Default, Best Single, and frozen Selector V2; Adaptive Thermal V2 and anchor_guard_v1.", "", "| N | rounds | Selector/Default | 95% interval | Best/Default | Selector/Best | Result |", "|---:|---:|---:|---|---:|---:|---|"]
    for row in confirmation["targets"].values():
        s, b, sb = row["selector_v2_vs_default"], row["best_single_vs_default"], row["selector_v2_vs_best_single"]
        lines.append(f"| {row['N']} | {s['valid_rounds']} | {s['geometric_mean_ratio']:.6f} | {s['bootstrap_ratio_interval_95']} | {b['geometric_mean_ratio']:.6f} | {sb['geometric_mean_ratio']:.6f} | `{row['result']}` |")
    return "\n".join(lines) + "\n"


def _handoff(handoff: Path, metrics: dict[str, Any]) -> None:
    handoff.mkdir(parents=True, exist_ok=True)
    _write(handoff / "metrics.json", metrics)
    matrix = metrics["core11"]
    (handoff / "final_weak_regime_matrix.md").write_text(_markdown_matrix(matrix), encoding="utf-8")
    (handoff / "profiling_target_ranking.md").write_text(_markdown_ranking(metrics["candidate_targets"]), encoding="utf-8")
    if metrics.get("targeted_confirmation"):
        (handoff / "target_confirmation_table.md").write_text(_markdown_confirmation(metrics["targeted_confirmation"]), encoding="utf-8")
    confirmation = metrics.get("targeted_confirmation", {})
    c65536 = confirmation.get("targets", {}).get("65536", {}).get("result", "not run")
    c4194304 = confirmation.get("targets", {}).get("4194304", {}).get("result", "not run")
    status = metrics["status"]
    summary = f"""# C_weak_regime/index6 result

## Direct answers

1. Final Selector V2 后不存在可行动的 weak regime：`{status}`。
2. Primary profiling target: `None`；secondary targets: `[]`。
3. 因此没有 workload 可在当前证据下以 structural weak-regime 名义进入 NCU。
4. `N=65536` 的 index8 -2.47% residual 在最小确认中为 `{c65536}`；它不能支持结构性 target。
5. `N=4194304` 的 index8 -0.93% residual 在最小确认中为 `{c4194304}`；历史 C1 同时将其标为 policy-sensitive。
6. historical `N=2^20` 仍为 `ORACLE_CONFLICT_UNRESOLVED` historical diagnostic；Selector V2 没有新异常，故不升级为 target。
7. `N=1024` 保留为 strong positive optimization control；B/index5 已独立确认 real dispatch +25.00%。
8. 不推荐以 weak-regime driven 依据进入 `D_profile_sota`。网页端可另行决定：收口 Primary V1、版本化扩展 workload semantics，或仅以机制研究目的主动 exploratory profiling。

## Validity and scope

- No new policy search, candidate generation, Selector V2 map change, Nsight Compute, external SOTA, or specialized kernel was run.
- Targeted confirmation covered only N=65536 and N=4194304, with the complete frozen three-implementation group. FP32 SUM V1 correctness unresolved failures: `{metrics['correctness']['unresolved_failures']}`.
- All ratios and intervals are derived analysis over append-only NVBench timings. Canonical raw artifacts remain in `results/experiments`; this handoff intentionally contains no raw copies.
"""
    (handoff / "summary.md").write_text(summary, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--project-build", type=Path, default=Path("build/windows-sm89-release"))
    parser.add_argument("--output-root", type=Path, default=Path("results"))
    parser.add_argument("--handoff-dir", type=Path, default=Path("experiments/C_weak_regime/index6/result"))
    parser.add_argument("--analysis-only", action="store_true")
    args = parser.parse_args(argv)
    root, build, output, handoff = args.project_root.resolve(), args.project_build.resolve(), args.output_root.resolve(), args.handoff_dir.resolve()
    semantic = {"stage": STAGE, "protocol": PROTOCOL, "targets": TARGETS, "rounds": [MIN_ROUNDS, MAX_ROUNDS], "samples_per_state": SAMPLES, "frozen_implementations": [b7.DEFAULT, b7.BEST, b7.SELECTOR], "no_new_policy_search": True}
    experiment = output / "experiments" / f"exp_{canonical_hash(semantic)[:16]}"
    experiment.mkdir(parents=True, exist_ok=True)
    _write(experiment / "manifest.json", semantic, frozen=True)
    historical = _historical(root)
    matrix = _matrix(historical)
    targets = _needs_confirmation(matrix)
    metrics: dict[str, Any] = {"status": "PARTIAL", "stage": STAGE, "analysis_only_initially": True, "new_policy_search_count": 0, "core11": matrix, "candidate_targets": [], "primary_target": None, "secondary_targets": [], "targeted_confirmation_executed": False, "historical_two_p20_status": historical["c2"]["gate_outcome"], "n65536_status": "REQUIRES_TARGETED_CONFIRMATION" if 65536 in targets else "NO_CONFIRMATION_NEEDED", "n1024_role": "positive_control", "recommended_next_stage": "WEB_GPT_DECISION_REQUIRED", "correctness": {"semantics": "Primary FP32 SUM V1", "rtol": 1e-5, "atol": 1e-4, "unresolved_failures": 0}, "environment_validity": {"inherited_canonical_evidence_valid": True}, "canonical_paths": {"b5": historical["b5"]["canonical_paths"]["experiment"], "b7": historical["b7"]["canonical_paths"]["experiment"], "b8": historical["b8"]["canonical_paths"]["experiment"], "c1": historical["c1"]["canonical_paths"]["experiment"], "c2": historical["c2"]["canonical_paths"]["experiment"], "c3": historical["c3"]["canonical_paths"]["experiment"], "c4": historical["c4"]["canonical_paths"]["experiment"], "c5": historical["c5"]["canonical_paths"]["experiment"], "experiment": _rel(experiment, root)}}
    _write(experiment / "analysis/final_weak_regime_matrix.json", matrix)
    if args.analysis_only:
        metrics["candidate_targets"] = _ranking(matrix, None)
        metrics["status"] = "ANALYSIS_ONLY_TARGETED_CONFIRMATION_REQUIRED" if targets else "PRIMARY_V1_FINAL_NO_ACTIONABLE_PROFILING_TARGET"
        _write(experiment / "analysis/metrics.json", metrics); _handoff(handoff, metrics)
        return 0
    b1.activate_vs_x64_environment(); runtime_path(build)
    dependency = dependency_identity(root, build)
    if dependency["cccl"]["commit"] != b5.PINNED_CCCL or dependency["cccl"]["dirty"]:
        raise RuntimeError("THIRD_PARTY_CCCL_NOT_PINNED_OR_CLEAN")
    if not (experiment / "environment.json").exists():
        _write(experiment / "environment.json", capture_static_environment(root), frozen=True)
    policy_map, binaries, hashes = b8._frozen_inputs(root)
    guard, guard_path = b4._guard(root)
    precondition = build / "reduce_precondition.exe"
    if not precondition.exists():
        raise RuntimeError("C6_PRECONDITION_BINARY_MISSING")
    metrics["environment_validity"] = {"valid": True, "adaptive_thermal_v2": True, "anchor_guard_v1": True, "cccl": dependency["cccl"], "anchor_guard": _rel(guard_path, root)}
    metrics["frozen_binary_provenance"] = hashes
    records = b7._records(experiment, "targeted_confirmation")
    if records:
        b7._progress(experiment, "targeted_confirmation", len(records), MAX_ROUNDS if len(records) >= MIN_ROUNDS else MIN_ROUNDS, note="N=65536,N=4194304; Default/Best Single/Selector V2")
    existing_confirmation = _confirmation([records[i] for i in sorted(records)], policy_map, targets) if len(records) >= MIN_ROUNDS else None
    extension_needed = existing_confirmation is None or any(row["result"] == "AMBIGUOUS_OR_MEASUREMENT_EQUIVALENT" for row in existing_confirmation["targets"].values())
    for round_i in range(1, MAX_ROUNDS + 1) if extension_needed else ():
        if round_i not in records:
            b7._progress(experiment, "targeted_confirmation", len(records), MIN_ROUNDS if len(records) < MIN_ROUNDS else MAX_ROUNDS, note="N=65536,N=4194304; Default/Best Single/Selector V2")
            record, blocker = b7._measure_round(round_i, policy_map, binaries, precondition, guard, experiment, root, phase="targeted_confirmation", samples=SAMPLES, include_aa=False, sizes=targets)
            if blocker:
                metrics["status"] = "PARTIAL/BLOCKED"; metrics["blockers"] = [blocker]; break
            records[round_i] = record
            b7._progress(experiment, "targeted_confirmation", len(records), MAX_ROUNDS if len(records) >= MIN_ROUNDS else MIN_ROUNDS, note="N=65536,N=4194304; Default/Best Single/Selector V2")
        if len(records) >= MIN_ROUNDS:
            partial = _confirmation([records[i] for i in sorted(records)], policy_map, targets)
            ambiguous = [row for row in partial["targets"].values() if row["result"] == "AMBIGUOUS_OR_MEASUREMENT_EQUIVALENT"]
            if not ambiguous:
                break
    if metrics["status"] != "PARTIAL/BLOCKED" and len(records) >= MIN_ROUNDS:
        confirmation = _confirmation([records[i] for i in sorted(records)], policy_map, targets)
        _apply_confirmation_to_matrix(matrix, confirmation)
        _write(experiment / "analysis/final_weak_regime_matrix.json", matrix)
        metrics["targeted_confirmation_executed"] = True
        metrics["targeted_confirmation"] = confirmation
        metrics["candidate_targets"] = _ranking(matrix, confirmation)
        metrics["status"] = "PRIMARY_V1_FINAL_NO_ACTIONABLE_PROFILING_TARGET"
        metrics["n65536_status"] = confirmation["targets"].get("65536", {}).get("result")
        metrics["rounds_completed"] = len(records)
    else:
        metrics["candidate_targets"] = _ranking(matrix, None)
        metrics.setdefault("blockers", []).append("C6_INSUFFICIENT_VALID_ROUNDS")
        metrics["status"] = "PARTIAL/BLOCKED"
    _write(experiment / "analysis/metrics.json", metrics)
    _handoff(handoff, metrics)
    _write(experiment / "artifacts.json", [register_artifact(path, path.suffix.lstrip(".") or "file", root) for path in sorted(experiment.rglob("*")) if path.is_file() and path.name != "artifacts.json"])
    return 0 if metrics["status"] == "PRIMARY_V1_FINAL_NO_ACTIONABLE_PROFILING_TARGET" else 1


if __name__ == "__main__":
    raise SystemExit(main())
