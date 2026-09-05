"""B/index10 final per-N Pass-Aware CUB search and Selector V4.

The runner is deliberately resumable.  It derives compact component pools from
B9's complete retained rerank, materializes only the declared coordinate and
interaction pairs, keeps every raw attempt, freezes V4 before its shootout,
and never changes the frozen map from shootout data.
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from analysis.statistics import summarize_ratios

from . import b1, b3, b4, b5, b9
from .artifacts import register_artifact, sha256_file
from .b1_manifest import CORE_SIZES, canonical_hash, geometric_mean
from .p1 import dependency_identity
from .p2 import runtime_path

STAGE = "B_strong_cub/index10"
PROTOCOL = "per_n_pass_aware_final_v1"
SOURCE_B9 = "exp_0d87445c3a3ac6e1"
FAST_SAMPLES, FINAL_SAMPLES = 50, 100
MIN_ROUNDS, MAX_ROUNDS = 5, 9
COMPONENT_CAP, TOP_COMPONENTS = 24, 4
DEFAULT = b4.DEFAULT_CENTER


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, value: Any, *, frozen: bool = False) -> None:
    b4._write_json(path, value, frozen=frozen)


def _rel(path: Path, root: Path) -> str:
    return b4._relative(path, root)


def _policy_key(policy: dict[str, Any]) -> str:
    return canonical_hash({k: policy[k] for k in ("tpb", "ipt", "vec", "algorithm", "load")})


def _candidate(multi: dict[str, Any], single: dict[str, Any], n: int, origin: str) -> dict[str, Any]:
    return b3._candidate(dict(multi), dict(single), origin=f"B/index10_N{n}_{origin}")


def _current_policy(selection: dict[str, Any], n: int, fast: dict[str, Any]) -> dict[str, Any]:
    policy = selection["per_n"][str(n)]["selected_policy"]
    return fast if policy.get("kind") == "CUB_Default" else policy


def _pass_applicability(selection: dict[str, Any], fast: dict[str, Any]) -> dict[str, Any]:
    rows: dict[str, Any] = {}
    for n in CORE_SIZES:
        policy = _current_policy(selection, n, fast)
        threshold = int(policy["single_tile"]["tpb"]) * int(policy["single_tile"]["ipt"])
        rows[str(n)] = {
            "N": n, "selected_v3_policy_id": policy["policy_id"],
            "single_tile_threshold": threshold,
            "classification": "SINGLE_DOMINATED" if n <= threshold else "MULTI_PLUS_SINGLE",
            "source": "pinned dispatch_reduce.cuh stable-order condition: N <= single TPB*IPT",
        }
    return {"status": "PASS", "cccl_path": "third_party/cccl/cub/cub/device/dispatch/dispatch_reduce.cuh:983-990", "per_n": rows}


def _component_pool(rows: list[dict[str, Any]], anchor: dict[str, Any], which: str, n: int) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    seen: set[str] = set()
    def add(policy: dict[str, Any]) -> None:
        key = _policy_key(policy)
        if key not in seen and len(output) < COMPONENT_CAP:
            seen.add(key); output.append(dict(policy))
    add(anchor[which])
    for row in rows:
        add(row["candidate"][which])
    add(DEFAULT)
    # Explicitly reopen the small single-tile edge only for its relevant path.
    if which == "single_tile" and n <= 4096:
        base = anchor[which]
        for tpb, ipt in ((64, 2), (64, 4), (96, 4), (128, 2), (128, 4), (160, 4), (96, 6), (128, 6)):
            add({**base, "tpb": tpb, "ipt": ipt, "vec": min(int(base["vec"]), 4)})
    return output


def _pool_manifest(ranking: dict[str, list[dict[str, Any]]], selection: dict[str, Any], fast: dict[str, Any], applicability: dict[str, Any]) -> dict[str, Any]:
    per_n: dict[str, Any] = {}
    for n in CORE_SIZES:
        key = str(n); anchor = _current_policy(selection, n, fast)
        rows = ranking.get(key, [])[:48]
        multi = _component_pool(rows, anchor, "multi_tile", n)
        single = _component_pool(rows, anchor, "single_tile", n)
        per_n[key] = {"N": n, "anchor": anchor, "applicability": applicability["per_n"][key]["classification"], "multi_pool": multi, "single_pool": single, "historical_ranked_inputs": len(rows)}
    return {"protocol": PROTOCOL, "component_cap": COMPONENT_CAP, "per_n": per_n}


def _entries_for_wave(pool: dict[str, Any], wave: str, phase_c: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for key, row in pool["per_n"].items():
        n = int(key); anchor = row["anchor"]
        if wave == "multi" and row["applicability"] != "MULTI_PLUS_SINGLE":
            continue
        if wave == "multi":
            pairs = [_candidate(m, anchor["single_tile"], n, "wave1_multi") for m in row["multi_pool"]]
        else:
            prior = phase_c.get(key) or [{"candidate": anchor}]
            best = prior[0]["candidate"]["multi_tile"]
            pairs = [_candidate(best, s, n, "wave2_single") for s in row["single_pool"]]
        seen: set[str] = set()
        for candidate in pairs:
            if candidate["policy_id"] not in seen:
                seen.add(candidate["policy_id"]); entries.append({"candidate": candidate, "target_N": [n]})
    return entries


def _interaction_entries(pool: dict[str, Any], c: dict[str, list[dict[str, Any]]], d: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for key, row in pool["per_n"].items():
        n = int(key); anchor = row["anchor"]
        multis = [x["candidate"]["multi_tile"] for x in c.get(key, [])[:TOP_COMPONENTS]] or [anchor["multi_tile"]]
        singles = [x["candidate"]["single_tile"] for x in d.get(key, [])[:TOP_COMPONENTS]] or [anchor["single_tile"]]
        pairs = []
        if row["applicability"] == "MULTI_PLUS_SINGLE":
            pairs = [_candidate(m, s, n, "interaction") for m in multis for s in singles]
        else:
            pairs = [_candidate(anchor["multi_tile"], s, n, "single_only_refinement") for s in singles]
        for baseline, label in ((anchor, "v3_anchor"), (_current_policy(row["anchor"] and {"per_n": {key: {"selected_policy": anchor}}}, n, anchor), "anchor")):
            pairs.append(_candidate(baseline["multi_tile"], baseline["single_tile"], n, label))
        seen: set[str] = set()
        for candidate in pairs:
            if candidate["policy_id"] not in seen:
                seen.add(candidate["policy_id"]); entries.append({"candidate": candidate, "target_N": [n]})
    return entries


def _prepare_cache(inventory: list[dict[str, Any]], experiment: Path, root: Path) -> dict[str, Path]:
    binaries: dict[str, Path] = {}
    cache = experiment / "working" / "policy_binaries"; cache.mkdir(parents=True, exist_ok=True)
    for item in inventory:
        candidate = item["candidate"]; source = root / item["binary"]
        target = cache / f"{candidate['policy_id'][:16]}.exe"
        if not target.exists():
            import shutil; shutil.copy2(source, target)
        if sha256_file(target) != item["binary_sha256"]:
            raise RuntimeError(f"B10_CACHE_SHA256_MISMATCH:{candidate['policy_id']}")
        binaries[candidate["policy_id"]] = target
    return binaries


def _materialize(entries: list[dict[str, Any]], binaries: dict[str, Path], root: Path, build: Path, experiment: Path, db: b1.CompletionDB, phase: str) -> None:
    inherited = b4._b3_binary_index(root)
    unique = {x["candidate"]["policy_id"]: x["candidate"] for x in entries}
    for index, candidate in enumerate(unique.values(), 1):
        if candidate["policy_id"] not in binaries:
            binary, status = b4.materialize_candidate_binary(candidate, root, build, experiment, db, inherited, phase)
            if binary is None: raise RuntimeError(f"B10_BUILD_FAILED:{candidate['policy_id']}")
            binaries[candidate["policy_id"]] = binary
        b4._progress(experiment, f"{phase}_build", index, len(unique))


def _rank(experiment: Path, phases: tuple[str, ...]) -> dict[str, list[dict[str, Any]]]:
    return b4._recovery_ranking(b1.CompletionDB(experiment / "state" / "completion.sqlite"), phases)


def _final_manifest(pool: dict[str, Any], interaction: dict[str, list[dict[str, Any]]], selection: dict[str, Any], v2: dict[str, Any], fast: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for n in CORE_SIZES:
        key = str(n); choices: list[dict[str, Any]] = []
        def add(candidate: dict[str, Any], origin: str) -> None:
            if candidate.get("kind") == "CUB_Default" or any(x["candidate"]["policy_id"] == candidate["policy_id"] for x in choices): return
            choices.append({"candidate": candidate, "origin": origin})
        add(fast, "Best Single Global")
        add(_current_policy(selection, n, fast), "Selector V3")
        old = v2["per_n"][key]["selected_policy"]; add(fast if old.get("kind") == "CUB_Default" else old, "Selector V2")
        for row in interaction.get(key, [])[:3]: add(row["candidate"], "new Pass-Aware interaction finalist")
        out[key] = choices
    return {"protocol": PROTOCOL, "per_n": out}


def _retain_v3_when_indistinguishable(final: dict[str, Any], selection: dict[str, Any], fast: dict[str, Any]) -> dict[str, Any]:
    for n in CORE_SIZES:
        row = final["per_n"][str(n)]
        old = _current_policy(selection, n, fast)
        if row["selected_policy"].get("kind") == "CUB_Default" and selection["per_n"][str(n)]["selected_policy"].get("kind") != "CUB_Default":
            row.update({"selected_policy": old, "selected_type": "RETAINED_V3", "selection_reason": "new Pass-Aware finalists indistinguishable; retain current confirmed V3 branch", "used_default": False})
        elif row["selected_policy"].get("kind") == "CUB_Default":
            row["selected_type"] = "DEFAULT"
            row["selection_reason"] = "no new finalist displaced the V3 Default fallback"
        else:
            row["selected_type"] = "PER_N_PASS_AWARE" if row["selected_policy"].get("multi_tile") != row["selected_policy"].get("single_tile") else "PER_N_TIED_TUNED"
            row["selection_reason"] = row.get("origin", "confirmed finalist")
    return final


def _compact_map(final: dict[str, Any]) -> dict[str, Any]:
    rows: dict[str, Any] = {}
    for n in CORE_SIZES:
        row = final["per_n"][str(n)]; policy = row["selected_policy"]
        rows[str(n)] = {
            "N": n, "selected_type": row.get("selected_type"), "selected_policy": policy,
            "origin": row.get("origin"), "selection_reason": row.get("selection_reason"),
            "confirmed_speedup_vs_default": row.get("confirmed_speedup"),
            "valid_rounds": row.get("valid_rounds"), "fallback_used": row.get("used_default"),
        }
    return {"per_n": rows, "unknown_N_fallback": "CUB_Default"}


def _handoff(handoff: Path, metrics: dict[str, Any]) -> None:
    handoff.mkdir(parents=True, exist_ok=True); _write(handoff / "metrics.json", metrics)
    final = metrics.get("selector_v4_map", {}).get("per_n", {})
    lines = ["# B/index10 final policy map V4", "", "Unknown/unsearched/unconfirmed N: **CUB Default**.", "", "| N | branch | multi == single | policy | vs Default |", "|---:|---|---|---|---:|"]
    winners = ["# B/index10 Pass-Aware winners", "", "| N | multi component | single component | multi == single | vs Default | previous branch | confirmation |", "|---:|---|---|---|---:|---|---|"]
    for n in CORE_SIZES:
        row = final.get(str(n), {}); p = row.get("selected_policy", {}); same = p.get("multi_tile") == p.get("single_tile") if p.get("multi_tile") else True
        speedup = row.get("confirmed_speedup_vs_default", row.get("confirmed_speedup", "PENDING"))
        lines.append(f"| {n} | `{row.get('selected_type','PENDING')}` | `{same}` | `{p.get('policy_id',p.get('kind','CUB_Default'))}` | {speedup} |")
        winners.append(f"| {n} | `{p.get('multi_tile','CUB Default')}` | `{p.get('single_tile','CUB Default')}` | `{same}` | {speedup} | V3 | `{row.get('valid_rounds','PENDING')} rounds` |")
    (handoff / "final_policy_map_v4.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (handoff / "pass_aware_winners.md").write_text("\n".join(winners) + "\n", encoding="utf-8")
    status = metrics.get("status", "PARTIAL")
    pa = metrics.get("pass_aware", {}); validation = metrics.get("final_validation", {}); claim = metrics.get("claims", {})
    summary = ["# B_strong_cub/index10 result", "", f"Status: `{status}`.", "", "## Direct answers", "", f"- Historical B/index3 was a limited Pass-Aware screen; this round systematically reused B/index9 retained evidence, ran multi-coordinate (`{metrics.get('search',{}).get('multi_candidates_measured')}`), single-coordinate (`{metrics.get('search',{}).get('single_candidates_measured')}`), and interaction (`{metrics.get('search',{}).get('interaction_pairs_measured')}`) discovery states.", f"- Actual multi+single Core N: `{metrics.get('search',{}).get('applicable_pass_aware_N')}`; `256/1024/4096` were single-dominated under the pinned dispatch condition.", f"- Confirmed multi != single winners: `{pa.get('confirmed_multi_not_equal_single_N')}`. Largest confirmed incremental gain vs V3: `{pa.get('largest_incremental_gain_vs_previous')}`; largest gain vs Default: `{pa.get('largest_gain_vs_default')}`.", f"- V4 map changes only at N=`{metrics.get('map_changed_N')}`; unknown/unsearched/unconfirmed N falls back to CUB Default.", f"- Fresh frozen-V4 9-round shootout: V4/Default `{validation.get('v4_vs_default_gm')}`, V4/Best Single `{validation.get('v4_vs_best_single_gm')}`, V4/V3 `{validation.get('v4_vs_v3_gm')}`, V4/V2 `{validation.get('v4_vs_v2_gm')}`.", f"- Aggregate headline improvement is confirmed: `{claim.get('aggregate_headline_improved')}`. Workload-specific Pass-Aware optimization is confirmed: `{claim.get('workload_specific_pass_aware_gain')}`.", "", "CUB policy search is formally closed by this decision. All speedups are derived analysis over append-only NVBench raw timing; no next stage is authorized."]
    (handoff / "summary.md").write_text("\n".join(summary) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--project-root", type=Path, default=Path.cwd()); parser.add_argument("--project-build", type=Path, default=Path("build/windows-sm89-release")); parser.add_argument("--output-root", type=Path, default=Path("results")); parser.add_argument("--handoff-dir", type=Path, default=Path("experiments/B_strong_cub/index10/result")); parser.add_argument("--audit-only", action="store_true")
    args = parser.parse_args(argv); root, build, output, handoff = args.project_root.resolve(), args.project_build.resolve(), args.output_root.resolve(), args.handoff_dir.resolve()
    semantic = {"stage": STAGE, "protocol": PROTOCOL, "runner_revision": 1, "wave_samples": FAST_SAMPLES, "final_samples": FINAL_SAMPLES, "rounds": [MIN_ROUNDS, MAX_ROUNDS], "coordinate_budget": [24, 48], "interaction": "top4x4", "frozen_core11": list(CORE_SIZES)}
    experiment = output / "experiments" / f"exp_{canonical_hash(semantic)[:16]}"; experiment.mkdir(parents=True, exist_ok=True); _write(experiment / "manifest.json", semantic, frozen=True)
    b1.activate_vs_x64_environment(); runtime_path(build); dep = dependency_identity(root, build)
    if dep["cccl"]["commit"] != b5.PINNED_CCCL or dep["cccl"]["dirty"]: raise RuntimeError("THIRD_PARTY_CCCL_NOT_PINNED_OR_CLEAN")
    selection = _read(root / "results/experiments" / SOURCE_B9 / "analysis/final_selection.json")
    v2, direct, _ = b9._old_v2(root); inventory, report = b9._binary_inventory(root)
    fast = next(x["candidate"] for x in inventory if x["candidate"]["policy_id"] == b4.FAST_TRACK_POLICY_ID)
    applicability = _pass_applicability(selection, fast); _write(experiment / "analysis/pass_applicability.json", applicability, frozen=True)
    ranking = _read(root / "results/experiments" / SOURCE_B9 / "analysis/rerank_ranking_post_recovery.json")
    pools = _pool_manifest(ranking, selection, fast, applicability); _write(experiment / "component_pools.json", pools, frozen=True)
    v3_compact = {"per_n": {str(n): {"N": n, "selected_policy": selection["per_n"][str(n)]["selected_policy"], "selected_type": selection["per_n"][str(n)].get("selected_type"), "fallback_used": selection["per_n"][str(n)].get("fallback_used")} for n in CORE_SIZES}, "source": f"results/experiments/{SOURCE_B9}/analysis/final_selection.json"}
    metrics: dict[str, Any] = {"status": "PARTIAL", "stage": STAGE, "protocol": PROTOCOL, "search": {"applicable_pass_aware_N": [int(k) for k,v in applicability["per_n"].items() if v["classification"] == "MULTI_PLUS_SINGLE"], "multi_candidates_measured": 0, "single_candidates_measured": 0, "interaction_pairs_measured": 0, "boundary_expansion_pairs": 0}, "pass_aware": {"confirmed_multi_not_equal_single_N": [], "pass_aware_winner_N": [], "largest_incremental_gain_vs_previous": None, "largest_gain_vs_default": None}, "selector_v3_map": v3_compact, "selector_v4_map": {}, "map_changed_N": [], "confirmation": {"rounds_per_N": {}, "correctness_unresolved_failures": 0}, "final_validation": {"rounds": 0, "v4_vs_default_gm": None, "best_single_vs_default_gm": None, "v4_vs_best_single_gm": None, "v4_vs_v3_gm": None, "v4_vs_v2_gm": None}, "claims": {"pass_aware_incremental_optimization": False, "workload_specific_pass_aware_gain": False, "aggregate_headline_improved": False}, "recommended_next_stage": "WEB_GPT_DECISION_REQUIRED", "canonical_paths": {"experiment": _rel(experiment, root), "b9": f"results/experiments/{SOURCE_B9}"}}
    if args.audit_only:
        metrics["status"] = "AUDIT_COMPLETE_NOT_EXECUTED"; _write(experiment / "analysis/metrics.json", metrics); _handoff(handoff, metrics); return 0
    db = b1.CompletionDB(experiment / "state/completion.sqlite"); binaries = _prepare_cache(inventory, experiment, root); default, precondition = direct["CUB_Default"], build / "reduce_precondition.exe"; guard, _ = b4._guard(root)
    multi = _entries_for_wave(pools, "multi", {}); _materialize(multi, binaries, root, build, experiment, db, "wave1_multi"); blockers = b4._measure_recovery_segments("wave1_multi", multi, binaries, default, precondition, guard, experiment, root, db)
    if blockers: raise RuntimeError(";".join(blockers))
    c = _rank(experiment, ("wave1_multi",)); metrics["search"]["multi_candidates_measured"] = len(multi); _write(experiment / "analysis/wave1_ranking.json", c)
    single = _entries_for_wave(pools, "single", c); _materialize(single, binaries, root, build, experiment, db, "wave2_single"); blockers = b4._measure_recovery_segments("wave2_single", single, binaries, default, precondition, guard, experiment, root, db)
    if blockers: raise RuntimeError(";".join(blockers))
    d = _rank(experiment, ("wave2_single",)); metrics["search"]["single_candidates_measured"] = len(single); _write(experiment / "analysis/wave2_ranking.json", d)
    interaction = _interaction_entries(pools, c, d); _materialize(interaction, binaries, root, build, experiment, db, "interaction"); blockers = b4._measure_recovery_segments("interaction", interaction, binaries, default, precondition, guard, experiment, root, db)
    if blockers: raise RuntimeError(";".join(blockers))
    irank = _rank(experiment, ("interaction",)); metrics["search"]["interaction_pairs_measured"] = len(interaction); _write(experiment / "analysis/interaction_ranking.json", irank)
    finalists = _final_manifest(pools, irank, selection, v2, fast); _write(experiment / "finalist_manifest.json", finalists, frozen=True)
    final, blockers, binaries = b4.execute_final_selection(root, build, experiment, finalists, default, precondition, guard, db, binaries)
    if blockers: raise RuntimeError(";".join(blockers))
    final = _retain_v3_when_indistinguishable(final, selection, fast)
    _write(experiment / "analysis/final_selector_v4_map.json", _compact_map(final), frozen=True)
    metrics["selector_v4_map"] = _compact_map(final); metrics["confirmation"]["rounds_per_N"] = {str(n): final["per_n"][str(n)]["valid_rounds"] for n in CORE_SIZES}
    metrics["map_changed_N"] = [n for n in CORE_SIZES if final["per_n"][str(n)]["selected_policy"] != selection["per_n"][str(n)]["selected_policy"]]
    pa: list[int] = []
    incremental: dict[str, Any] = {}
    for n in CORE_SIZES:
        key, selected, previous = str(n), final["per_n"][str(n)]["selected_policy"], _current_policy(selection, n, fast)
        if selected.get("multi_tile") == selected.get("single_tile") or selected.get("policy_id") == previous.get("policy_id"):
            continue
        rows = final["per_n"][key]["candidates"]
        selected_row = next((row for row in rows if row["candidate"]["policy_id"] == selected["policy_id"]), None)
        previous_row = next((row for row in rows if row["candidate"]["policy_id"] == previous.get("policy_id")), None)
        if selected_row is None or previous_row is None:
            continue
        values = [new / old for new, old in zip(selected_row["per_round_speedups"], previous_row["per_round_speedups"])]
        summary = summarize_ratios(values, seed=n + 10)
        confirmed = summary["bootstrap_ratio_interval_95"][0] > 1.0 and sum(value > 1.0 for value in values) >= 4
        incremental[key] = {"vs_previous_v3": summary, "per_round": values, "confirmed": confirmed}
        if confirmed:
            pa.append(n)
    metrics["pass_aware"]["confirmed_multi_not_equal_single_N"] = pa; metrics["pass_aware"]["pass_aware_winner_N"] = pa
    metrics["pass_aware"]["largest_incremental_gain_vs_previous"] = max((incremental[str(n)]["vs_previous_v3"]["geometric_mean_ratio"] for n in pa), default=None)
    metrics["pass_aware"]["largest_gain_vs_default"] = max((final["per_n"][str(n)]["confirmed_speedup"] for n in pa), default=None)
    metrics["pass_aware"]["per_n_incremental"] = incremental
    built, prov = b4.build_dispatch_binaries(root, build, experiment, final); impl = {"CUB_Default": built["CUB_Default"], "Best_Single": built["Best_Single_Global"], "Selector_V4": built["Workload_Aware_Dispatch_V1"], "Selector_V3": root / "results/experiments" / SOURCE_B9 / "working/dispatch_binaries/Workload_Aware_Dispatch_V1.exe", "Selector_V2": direct["Selector_V2"]}
    # The earlier V4 shootout remains append-only but has placeholder V4
    # selected-policy provenance.  Do not rewrite it or mix it into analysis:
    # run a fresh, frozen-map group with verifiable Selector_V4 records.
    shoot_phase = "final_shootout_v2_frozen_v4"
    records = b4._existing_round_records(experiment, shoot_phase)
    for i in range(1, MIN_ROUNDS + 1):
        if i not in records:
            rec, fail = b9._measure_shootout_round(i, impl, final, precondition, guard, experiment, root, phase=shoot_phase, selector_label="Selector_V4")
            if fail: raise RuntimeError(fail)
            records[i] = rec
        b4._progress(experiment, "final_shootout_v2", len(records), MIN_ROUNDS)
    # Generic derived comparisons keep V4 frozen and include every comparator.
    def ratios(a: str, b: str) -> list[float]:
        return [geometric_mean(record["values"][str(n)][a]["median_gpu_time_s"] / record["values"][str(n)][b]["median_gpu_time_s"] for n in CORE_SIZES) for record in records.values()]
    def gm(a: str, b: str) -> float: return geometric_mean(ratios(a, b))
    ambiguous = any(summarize_ratios(ratios(a, b), seed=len(a) + len(b))["bootstrap_ratio_interval_95"][0] <= 1 <= summarize_ratios(ratios(a, b), seed=len(a) + len(b))["bootstrap_ratio_interval_95"][1] for a, b in (("CUB_Default", "Selector_V4"), ("Selector_V3", "Selector_V4"), ("Selector_V2", "Selector_V4")))
    if ambiguous:
        for i in range(MIN_ROUNDS + 1, MAX_ROUNDS + 1):
            if i not in records:
                rec, fail = b9._measure_shootout_round(i, impl, final, precondition, guard, experiment, root, phase=shoot_phase, selector_label="Selector_V4")
                if fail: raise RuntimeError(fail)
                records[i] = rec
            b4._progress(experiment, "final_shootout_v2_extension", len(records) - MIN_ROUNDS, MAX_ROUNDS - MIN_ROUNDS)
    metrics["final_validation"] = {"rounds": len(records), "v4_vs_default_gm": gm("CUB_Default", "Selector_V4"), "best_single_vs_default_gm": gm("CUB_Default", "Best_Single"), "v4_vs_best_single_gm": gm("Best_Single", "Selector_V4"), "v4_vs_v3_gm": gm("Selector_V3", "Selector_V4"), "v4_vs_v2_gm": gm("Selector_V2", "Selector_V4"), "runtime_provenance": prov, "shootout_phase": shoot_phase, "superseded_raw_provenance_attempt": "raw/final_shootout (V4 binary executed, but selected-policy state recorded a placeholder label; excluded from formal analysis without deletion)"}
    v4_v3 = summarize_ratios(ratios("Selector_V3", "Selector_V4"), seed=100)
    metrics["final_validation"]["v4_vs_v3_round_aggregate"] = v4_v3
    metrics["claims"]["workload_specific_pass_aware_gain"] = bool(pa); metrics["claims"]["pass_aware_incremental_optimization"] = bool(pa); metrics["claims"]["aggregate_headline_improved"] = v4_v3["bootstrap_ratio_interval_95"][0] > 1.0
    metrics["status"] = "PASS_AWARE_WORKLOAD_AWARE_V4_CONFIRMED" if pa else "PASS_AWARE_NO_ADDITIONAL_HEADROOM"; _write(experiment / "analysis/metrics.json", metrics); _handoff(handoff, metrics)
    _write(experiment / "artifacts.json", [register_artifact(p, p.suffix.lstrip(".") or "file", root) for p in sorted(experiment.rglob("*")) if p.is_file() and p.name != "artifacts.json"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
