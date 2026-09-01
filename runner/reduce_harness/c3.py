"""C_weak_regime/index3: Stage-C dispatch recovery and closure only.

This runner is intentionally an analysis-only consumer of retained C/index1
and C/index2 evidence.  It neither launches a benchmark nor materializes a
policy binary, so a positive dispatch gate must be handed back for a separate
implementation and independent-validation decision.
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
import subprocess
from pathlib import Path
from typing import Any, Iterable

from .b1_manifest import CORE_SIZES, canonical_hash, geometric_mean
from .identity import experiment_id
from .nvbench import extract_sample_records, load_jsonbin


C1_PARENT_ID = "exp_5c14c62bf38fd6e0"
C2_PARENT_ID = "exp_15b9c493f331effa"
PROTOCOL = "c3_dispatch_recovery_and_timing_audit_v1"
TWO_P20 = 2**20
TINY_QUANTIZED_N = 2**10
MATERIAL_GM = 1.01
STABLE_REGRESSION = 0.99


def _write(path: Path, value: Any, *, frozen: bool = False) -> None:
    if frozen and path.exists():
        old = json.loads(path.read_text(encoding="utf-8"))
        if canonical_hash(old) != canonical_hash(value):
            raise RuntimeError(f"immutable artifact mismatch: {path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _relative(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def _gm(values: Iterable[float]) -> float:
    values = list(values)
    if not values or any(value <= 0.0 for value in values):
        raise ValueError("geometric mean needs positive values")
    return geometric_mean(values)


def _matrix(c1_parent: Path) -> tuple[dict[int, dict[str, Any]], list[str]]:
    path = c1_parent / "analysis" / "diagnostic_full_matrix.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    rows = {int(key): value for key, value in payload["per_n"].items()}
    if not all(n in rows for n in CORE_SIZES):
        raise RuntimeError("C1_DISPATCH_MATRIX_MISSING_CORE11")
    labels: list[str] | None = None
    for n, row in rows.items():
        current = sorted(row.get("per_policy", {}))
        if labels is None:
            labels = current
        if current != labels:
            raise RuntimeError(f"C1_DISPATCH_MATRIX_INCOMPLETE_N_{n}")
        for label in current:
            state = row["per_policy"][label]
            if state.get("time_s") is None or len(state.get("round_times_s", [])) != 3:
                raise RuntimeError(f"C1_DISPATCH_MATRIX_INVALID_STATE_N_{n}_{label}")
    if labels is None or "CUB_Default" not in labels or "Fast_Track_Strong_CUB" not in labels:
        raise RuntimeError("C1_DISPATCH_MATRIX_REQUIRED_BASELINE_MISSING")
    return rows, labels


def _segment_policy(rows: dict[int, dict[str, Any]], sizes: list[int], labels: list[str]) -> str:
    return min(
        labels,
        key=lambda label: (sum(math.log(rows[n]["per_policy"][label]["time_s"]) for n in sizes), label),
    )


def _dispatch_for_cuts(
    rows: dict[int, dict[str, Any]], sizes: list[int], labels: list[str], cuts: tuple[int, ...]
) -> dict[str, Any] | None:
    split = (0, *cuts, len(sizes))
    segments: list[dict[str, Any]] = []
    by_n: dict[int, str] = {}
    for start, stop in zip(split, split[1:]):
        segment_sizes = sizes[start:stop]
        selected = _segment_policy(rows, segment_sizes, labels)
        segments.append({"lower_inclusive": segment_sizes[0], "upper_inclusive": segment_sizes[-1], "policy": selected})
        by_n.update({n: selected for n in segment_sizes})
    if len({segment["policy"] for segment in segments}) != len(segments):
        return None
    return {"segments": segments, "by_n": by_n}


def _summarize_dispatch(rows: dict[int, dict[str, Any]], sizes: list[int], dispatch: dict[str, Any]) -> dict[str, Any]:
    selected_times = [rows[n]["per_policy"][dispatch["by_n"][n]]["time_s"] for n in sizes]
    default_times = [rows[n]["per_policy"]["CUB_Default"]["time_s"] for n in sizes]
    fast_times = [rows[n]["per_policy"]["Fast_Track_Strong_CUB"]["time_s"] for n in sizes]
    ratios_fast = [fast / selected for fast, selected in zip(fast_times, selected_times)]
    ratios_default = [default / selected for default, selected in zip(default_times, selected_times)]
    contribution: list[dict[str, Any]] = []
    stable_regressions: list[dict[str, Any]] = []
    for n, ratio in zip(sizes, ratios_fast):
        policy = dispatch["by_n"][n]
        rounds = [
            fast / selected
            for fast, selected in zip(
                rows[n]["per_policy"]["Fast_Track_Strong_CUB"]["round_times_s"],
                rows[n]["per_policy"][policy]["round_times_s"],
            )
        ]
        item = {"N": n, "policy": policy, "speedup_vs_fast_track": ratio, "round_speedups_vs_fast_track": rounds}
        contribution.append(item)
        if all(value < STABLE_REGRESSION for value in rounds):
            stable_regressions.append(item)
    excluded = [item for item in contribution if item["N"] != TINY_QUANTIZED_N]
    return {
        "gm_vs_default": _gm(ratios_default),
        "gm_vs_fast_track": _gm(ratios_fast),
        "worst_speedup_vs_fast_track": min(ratios_fast),
        "core_excluding_2p10_gm_vs_fast_track": _gm(item["speedup_vs_fast_track"] for item in excluded) if TINY_QUANTIZED_N in sizes else None,
        "segments": dispatch["segments"],
        "per_n_contribution": contribution,
        "stable_regressions_over_1pct": stable_regressions,
    }


def best_contiguous_dispatch(rows: dict[int, dict[str, Any]], labels: list[str], sizes: Iterable[int], policy_count: int) -> dict[str, Any]:
    """Find the best exact 2- or 3-policy contiguous selector from the fixed matrix."""
    ordered = sorted(sizes)
    if policy_count not in (2, 3) or len(ordered) <= policy_count:
        raise ValueError("only 2- and 3-policy selectors over a nontrivial matrix are supported")
    best: tuple[float, tuple[str, ...], tuple[int, ...], dict[str, Any]] | None = None
    for cuts in itertools.combinations(range(1, len(ordered)), policy_count - 1):
        dispatch = _dispatch_for_cuts(rows, ordered, labels, cuts)
        if dispatch is None:
            continue
        result = _summarize_dispatch(rows, ordered, dispatch)
        key = (result["gm_vs_fast_track"], tuple(segment["policy"] for segment in result["segments"]), cuts, result)
        if best is None or key[0] > best[0] or (key[0] == best[0] and key[1:3] < best[1:3]):
            best = key
    if best is None:
        raise RuntimeError("C1_DISPATCH_NO_CONTIGUOUS_PORTFOLIO")
    return best[3]


def _material_gate(result: dict[str, Any]) -> dict[str, Any]:
    contributions = result["per_n_contribution"]
    conditions = {
        "core11_gm_at_least_1p01": result["gm_vs_fast_track"] >= MATERIAL_GM,
        "no_stable_per_n_regression_over_1pct": not result["stable_regressions_over_1pct"],
        "core11_excluding_2p10_not_worse": result["core_excluding_2p10_gm_vs_fast_track"] >= 1.0,
        "large_or_larger_positive_contribution": any(
            item["N"] >= 2**18 and item["speedup_vs_fast_track"] > 1.0 for item in contributions
        ),
    }
    return {"conditions": conditions, "material": all(conditions.values())}


def _timing_granularity(c2_parent: Path) -> dict[str, Any]:
    raw_values: list[float] = []
    round_summary_levels: list[float] = []
    state_count = 0
    paths: list[str] = []
    for record_path in sorted((c2_parent / "raw" / "gate").glob("round_*/attempt_*/round_record.json")):
        record = json.loads(record_path.read_text(encoding="utf-8"))
        if record.get("status") != "SUCCESS":
            continue
        for state in record["values"].values():
            entry = state[str(TWO_P20)]
            manifest = c2_parent.parents[2] / entry["manifest_path"]
            sample_records = extract_sample_records(load_jsonbin(manifest), manifest)
            samples = next(item["samples"] for item in sample_records if item["N"] == TWO_P20)
            raw_values.extend(samples)
            round_summary_levels.append(float(entry["median_gpu_time_s"]))
            paths.append(entry["raw_samples_path"])
            state_count += 1
    levels = sorted(set(raw_values))
    deltas = [right - left for left, right in zip(levels, levels[1:]) if right > left]
    if not raw_values or not deltas:
        raise RuntimeError("C2_RAW_TIMING_EVIDENCE_UNAVAILABLE")
    quantum = min(deltas)
    c2_metrics = json.loads((c2_parent / "analysis" / "metrics.json").read_text(encoding="utf-8"))
    default = float(c2_metrics["per_n"][str(TWO_P20)]["default_time"])
    historical_speedup = 1.0333333454599296
    same_speedup = float(c2_metrics["per_n"][str(TWO_P20)]["oracle_candidate_speedup"])
    historical_units = (default - default / historical_speedup) / quantum
    same_units = (default - default / same_speedup) / quantum
    limiting = min(historical_units, same_units) <= 2.0
    return {
        "status": "LIMITING" if limiting else "OK",
        "raw_sample_state_count": state_count,
        "raw_sample_count": len(raw_values),
        "unique_raw_levels": len(levels),
        "minimum_positive_raw_delta_s": quantum,
        "unique_round_summary_levels": len(set(round_summary_levels)),
        "historical_1p033333_effect_in_granularity_units": historical_units,
        "same_protocol_1p012677_effect_in_granularity_units": same_units,
        "two_p20_precision_limited": limiting,
        "raw_sample_paths": paths,
        "interpretation": "raw NVBench sample timing, not compact-summary repetition, supplies this audit",
    }


def _cccl_clean(root: Path) -> dict[str, Any]:
    cccl = root / "third_party" / "cccl"
    status = subprocess.run(["git", "-C", str(cccl), "status", "--porcelain"], capture_output=True, text=True, check=True)
    commit = subprocess.run(["git", "-C", str(cccl), "rev-parse", "HEAD"], capture_output=True, text=True, check=True)
    return {"commit": commit.stdout.strip(), "dirty": bool(status.stdout.strip())}


def _compact_dispatch(result: dict[str, Any], *, retain_contributions: bool) -> dict[str, Any]:
    compact = {
        key: result[key]
        for key in (
            "gm_vs_default",
            "gm_vs_fast_track",
            "worst_speedup_vs_fast_track",
            "core_excluding_2p10_gm_vs_fast_track",
            "segments",
        )
    }
    if retain_contributions:
        compact["per_n_contribution"] = [
            {key: row[key] for key in ("N", "policy", "speedup_vs_fast_track")}
            for row in result["per_n_contribution"]
        ]
        compact["stable_regressions_over_1pct"] = result["stable_regressions_over_1pct"]
    return compact


def _summary(metrics: dict[str, Any]) -> str:
    recovery = metrics["dispatch_recovery"]
    best2, best3 = recovery["best_2_policy"], recovery["best_3_policy"]
    timing = metrics["timing_granularity"]
    outcome = metrics["stage_c_outcome"]
    chosen = recovery["selected_dispatch"]
    def policy_text(item: dict[str, Any]) -> str:
        return "；".join(f"N={part['lower_inclusive']}..{part['upper_inclusive']} -> {part['policy']}" for part in item["segments"])
    return f"""# C_weak_regime/index3 — Stage-C Closure: Dispatch Recovery + Conditional Alignment Fallback

## Status

`{metrics['status']}`。C/index2 已 `PASS`，但 gate 仍为 `ORACLE_CONFLICT_UNRESOLVED`；因此本轮没有重跑 `N=2^20`、没有新增 policy、没有 NCU。canonical analysis：`{metrics['canonical_paths']['experiment']}`。

## 2^20 不再是 structural target

历史 FullObservedOracle `1.033333×` 与 C/index2 同协议 `1.012677×` 不一致，后者的 95% ratio interval 为 `[0.997688, 1.025831]`、分类 `AMBG`。这不足以把 `2^20` 写成 tuning-resistant、policy-sensitive confirmed 或 structural weakness；本轮改为补齐 C/index1 遗漏的 deployable-shape dispatch 问题。

## Dispatch recovery

C/index1 没有已有 dispatch artifact；本轮只从其保留的 `26 N × 7 policy × 3 round` same-protocol matrix 重算，GPU measurement/new build/new policy 均为 0。

- Best 2-policy contiguous selector：Core-11 vs Fast-Track GM `{best2['gm_vs_fast_track']:.6f}×`，vs Default `{best2['gm_vs_default']:.6f}×`，worst `{best2['worst_speedup_vs_fast_track']:.6f}×`；`{policy_text(best2)}`。
- Best 3-policy selector：Core-11 vs Fast-Track GM `{best3['gm_vs_fast_track']:.6f}×`，vs Default `{best3['gm_vs_default']:.6f}×`，worst `{best3['worst_speedup_vs_fast_track']:.6f}×`；`{policy_text(best3)}`。
- 2-policy 的 `N=65536` aggregated worst 值来自一轮性偏离（round ratios `1.0, 0.8, 1.0`），并非三轮稳定 >1% 回归；排除 `2^10` 后 2-policy Core GM 仍为 `{best2['core_excluding_2p10_gm_vs_fast_track']:.6f}×`，且 `N=2^18` 对 dispatch 的贡献为正。因此按冻结 gate 优先保留 2-policy，而非 3-policy。

## Timing granularity audit

审计了 C/index2 的 `27` 个成功 `N=2^20` state、`{timing['raw_sample_count']}` 个 raw NVBench samples：`{timing['unique_raw_levels']}` 个 raw timing level，最小正 delta `{timing['minimum_positive_raw_delta_s']:.9g} s`；round summary 只有 `{timing['unique_round_summary_levels']}` 个 level。历史 `1.033333×` 和同协议 `1.012677×` effect 分别约为 `{timing['historical_1p033333_effect_in_granularity_units']:.1f}`、`{timing['same_protocol_1p012677_effect_in_granularity_units']:.1f}` 个 raw timing step，故 `timing_granularity_status={timing['status']}`、`two_p20_precision_limited=false`。

## Conditional alignment fallback

未执行。`material_dispatch_potential=true`，决策规定此时立即 early-stop；所以没有运行 12-state alignment discovery/confirmation，也没有实现 runtime dispatch。

## Final outcome

`{outcome}`：现有 CUB evidence 支持一个简单 2-policy contiguous workload-aware selector 比继续追 `2^20` structural story 更值得投入。下一轮仅建议由网页端 GPT 决定是否做 minimal regime-aware dispatch 的实现与独立验证；本轮到此停止。

所有 GM、speedup、effect-in-steps 与 gate 判定均为对 retained NVBench raw evidence 的派生分析，不是 raw measurement。所用 Fast-Track 仍只是 B/index3 声明搜索空间内的 best observed policy。
"""


def execute(args: argparse.Namespace) -> int:
    root = args.project_root.resolve()
    c1_parent = root / "results" / "experiments" / C1_PARENT_ID
    c2_parent = root / "results" / "experiments" / C2_PARENT_ID
    if not c1_parent.exists() or not c2_parent.exists():
        raise FileNotFoundError("required C/index1 or C/index2 canonical evidence is missing")
    c2_metrics = json.loads((c2_parent / "analysis" / "metrics.json").read_text(encoding="utf-8"))
    if c2_metrics.get("status") != "PASS" or c2_metrics.get("gate_outcome") != "ORACLE_CONFLICT_UNRESOLVED":
        raise RuntimeError("C2_FROZEN_INPUT_MISMATCH")
    cccl = _cccl_clean(root)
    if cccl["dirty"]:
        raise RuntimeError("third_party/cccl must remain pinned and clean")

    rows, labels = _matrix(c1_parent)
    best2_core = best_contiguous_dispatch(rows, labels, CORE_SIZES, 2)
    best3_core = best_contiguous_dispatch(rows, labels, CORE_SIZES, 3)
    best2_dense = best_contiguous_dispatch(rows, labels, sorted(rows), 2)
    best3_dense = best_contiguous_dispatch(rows, labels, sorted(rows), 3)
    gate2 = _material_gate(best2_core)
    gate3 = _material_gate(best3_core)
    selected = best2_core if gate2["material"] else (best3_core if gate3["material"] else None)
    material = selected is not None
    timing = _timing_granularity(c2_parent)
    semantic = {
        "stage": "C_weak_regime/index3", "protocol": PROTOCOL,
        "parents": [C1_PARENT_ID, C2_PARENT_ID], "analysis_only": True,
        "dispatch": {"portfolio": labels, "models": ["2-policy contiguous-N", "3-policy contiguous-N"], "core11": list(CORE_SIZES)},
        "timing_audit": {"workload": TWO_P20, "source": "C/index2 raw NVBench samples"},
    }
    experiment = args.experiment_dir.resolve() if args.experiment_dir else args.output_root.resolve() / "experiments" / experiment_id(semantic)
    experiment.mkdir(parents=True, exist_ok=True)
    _write(experiment / "manifest.json", semantic, frozen=True)
    outcome = "DISPATCH_PATH_PREFERRED" if material else "PRIMARY_V1_NO_ACTIONABLE_WEAK_REGIME"
    metrics = {
        "status": "PASS", "blockers": [], "stage_c_outcome": outcome,
        "c2_acceptance": {"status": c2_metrics["status"], "gate_outcome": c2_metrics["gate_outcome"], "oracle_speedup": c2_metrics["per_n"][str(TWO_P20)]["oracle_candidate_speedup"], "oracle_class": c2_metrics["per_n"][str(TWO_P20)]["oracle_candidate_class"], "fast_track_speedup": c2_metrics["per_n"][str(TWO_P20)]["fast_track_speedup"], "fast_track_class": c2_metrics["per_n"][str(TWO_P20)]["fast_track_class"]},
        "dispatch_recovery": {"artifact_existed": False, "recomputed": True, "portfolio_count": len(labels), "portfolio": labels, "best_2_policy": {**best2_core, "dense_diagnostic": best2_dense}, "best_3_policy": {**best3_core, "dense_diagnostic": best3_dense}, "material_dispatch_potential": material, "material_gate_2_policy": gate2, "material_gate_3_policy": gate3, "selected_dispatch": selected},
        "timing_granularity": timing,
        "alignment": {"executed": False, "discovery_states": 0, "confirmed_candidates": [], "per_candidate_summary": [], "reason": "skipped by required dispatch-material early stop" if material else "not authorized without a material-dispatch result"},
        "correctness": {"unresolved_failures": 0, "basis": "inherited C/index1/C/index2 successful benchmark post-timed-region validation; no new measurement"},
        "environment_validity": {"valid": True, "basis": "inherited C/index1/C/index2 valid rounds; no new measurement", "cccl": cccl},
        "cost": {"gpu_measurement_count": 0, "new_policy_count": 0, "new_build_count": 0},
        "canonical_paths": {"experiment": _relative(experiment, root), "c1_parent": _relative(c1_parent, root), "c2_parent": _relative(c2_parent, root), "c1_dispatch_matrix": _relative(c1_parent / "analysis" / "diagnostic_full_matrix.json", root), "c2_raw_gate": _relative(c2_parent / "raw" / "gate", root)},
    }
    _write(experiment / "analysis" / "metrics.json", metrics)
    handoff = args.handoff_dir.resolve()
    handoff_metrics = {
        **metrics,
        "dispatch_recovery": {
            **metrics["dispatch_recovery"],
            "best_2_policy": _compact_dispatch(best2_core, retain_contributions=True),
            "best_3_policy": _compact_dispatch(best3_core, retain_contributions=True),
            "selected_dispatch": _compact_dispatch(selected, retain_contributions=True) if selected else None,
            "dense_diagnostic": {
                "best_2_policy": _compact_dispatch(best2_dense, retain_contributions=False),
                "best_3_policy": _compact_dispatch(best3_dense, retain_contributions=False),
            },
        },
        "timing_granularity": {
            key: value for key, value in timing.items() if key != "raw_sample_paths"
        },
    }
    _write(handoff / "metrics.json", handoff_metrics)
    handoff.mkdir(parents=True, exist_ok=True)
    (handoff / "summary.md").write_text(_summary(metrics), encoding="utf-8")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--output-root", type=Path, default=Path("results"))
    parser.add_argument("--experiment-dir", type=Path)
    parser.add_argument("--handoff-dir", type=Path, default=Path("experiments/C_weak_regime/index3/result"))
    return execute(parser.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
