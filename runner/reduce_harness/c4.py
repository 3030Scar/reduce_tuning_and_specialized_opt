"""C_weak_regime/index4: frozen minimal dispatch independent validation only."""
from __future__ import annotations

import argparse
import json
import math
import random
import shutil
import time
from pathlib import Path
from typing import Any, Iterable

from analysis.statistics import summarize_ratios

from . import b1, b2, b3
from .artifacts import sha256_file
from .b1_manifest import CORE_SIZES, canonical_hash, geometric_mean
from .environment import capture_static_environment
from .identity import experiment_id
from .p1 import dependency_identity, run_nvbench_state
from .p2 import adaptive_precondition, runtime_path


B3_PARENT_ID = "exp_b1e903c028bdf21d_attempt_20260831T170000"
C1_PARENT_ID = "exp_5c14c62bf38fd6e0"
PROTOCOL = "c4_frozen_regime_aware_dispatch_independent_v1"
INITIAL_ROUNDS, MAX_ROUNDS, SAMPLES = 5, 9, 50
TRANSITION_PROBES = (1023, 1025, 2048, 4095, 4097, 8192)
WORKLOADS = tuple(sorted(set((*CORE_SIZES, *TRANSITION_PROBES))))
BOUNDARY_WORKLOADS = (1023, 1024, 1025, 4095, 4096, 4097, 8192)
IMPLEMENTATIONS = ("CUB_Default", "Fast_Track_Strong_CUB", "Dispatch_D2_Frozen", "Dispatch_D3_Frozen")
MODE_BY_IMPLEMENTATION = {name: index for index, name in enumerate(IMPLEMENTATIONS)}


def _write(path: Path, value: Any, *, frozen: bool = False) -> None:
    if frozen and path.exists() and canonical_hash(json.loads(path.read_text(encoding="utf-8"))) != canonical_hash(value):
        raise RuntimeError(f"immutable artifact mismatch: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _relative(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def _policy_macro(prefix: str, policy: dict[str, Any]) -> list[str]:
    algorithm = {"WARP_REDUCTIONS": 0, "RAKING_COMMUTATIVE_ONLY": 1}.get(policy["algorithm"])
    load = {"LOAD_DEFAULT": 0, "LOAD_LDG": 1}.get(policy["load"])
    if algorithm is None or load is None:
        raise RuntimeError(f"C4_UNSUPPORTED_FROZEN_POLICY_{prefix}")
    return [
        f"#define C4_{prefix}_TPB {policy['tpb']}", f"#define C4_{prefix}_IPT {policy['ipt']}",
        f"#define C4_{prefix}_VEC {policy['vec']}", f"#define C4_{prefix}_ALGORITHM {algorithm}",
        f"#define C4_{prefix}_LOAD {load}",
    ]


def frozen_policy_identity(root: Path) -> dict[str, Any]:
    """Parse exact policy tuples from canonical evidence; never recreate them from decision prose."""
    c1 = root / "results" / "experiments" / C1_PARENT_ID
    b3_root = root / "results" / "experiments" / B3_PARENT_ID
    provenance = json.loads((c1 / "binary_provenance.json").read_text(encoding="utf-8"))
    selected = json.loads((b3_root / "analysis" / "metrics.json").read_text(encoding="utf-8"))["selection_final"]["per_policy"]
    records: dict[str, Any] = {item["name"]: item for item in provenance}
    needed = ("Extended_large_best", "Official_leader", "Fast_Track_Strong_CUB")
    if any(name not in records for name in needed):
        raise RuntimeError("C4_FROZEN_POLICY_PROVENANCE_MISSING")
    fast = records["Fast_Track_Strong_CUB"]["candidate"]
    official = records["Official_leader"]["candidate"]
    for name, candidate in (("Fast_Track_Strong_CUB", fast), ("Official_leader", official)):
        if selected[name]["policy"]["policy_id"] != candidate["policy_id"]:
            raise RuntimeError(f"C4_FROZEN_POLICY_SELECTION_MISMATCH_{name}")
    result: dict[str, Any] = {"cub_default": {"kind": "CUB_Default", "source": "project-side native default path"}}
    for name, key in (("Extended_large_best", "extended_large_best"), ("Official_leader", "official_leader"), ("Fast_Track_Strong_CUB", "fast_track")):
        item = records[name]
        candidate = item["candidate"]
        if candidate["multi_tile"] != candidate["single_tile"]:
            raise RuntimeError(f"C4_FROZEN_POLICY_NOT_TIED_{name}")
        result[key] = {
            "canonical_name": name, "canonical_label": candidate["label"], "serialized_policy": candidate,
            "tpb": candidate["multi_tile"]["tpb"], "ipt": candidate["multi_tile"]["ipt"],
            "vec": candidate["multi_tile"]["vec"], "algorithm": candidate["multi_tile"]["algorithm"],
            "load": candidate["multi_tile"]["load"], "single_tile_policy": candidate["single_tile"],
            "source_experiment": C1_PARENT_ID, "binary_provenance": {
                "source_artifact": item["source_artifact"], "sha256": item["sha256"], "kind": item["kind"],
            },
        }
    return result


def dispatch_selection(implementation: str, n: int) -> tuple[str, str]:
    if implementation == "CUB_Default":
        return "CUB_Default", "default"
    if implementation == "Fast_Track_Strong_CUB":
        return "Fast_Track_Strong_CUB", "fast_track"
    if implementation == "Dispatch_D2_Frozen":
        return ("Extended_large_best", "n_le_1024") if n <= 1024 else ("CUB_Default", "n_gt_1024")
    if implementation == "Dispatch_D3_Frozen":
        if n <= 1024:
            return "Extended_large_best", "n_le_1024"
        if n <= 4096:
            return "CUB_Default", "1024_lt_n_le_4096"
        return "Official_leader", "n_gt_4096"
    raise ValueError(f"unknown implementation: {implementation}")


def _header(identity: dict[str, Any], mode: int) -> str:
    values = ["#pragma once", ""]
    for prefix, key in (("EXTENDED", "extended_large_best"), ("OFFICIAL", "official_leader"), ("FAST", "fast_track")):
        values.extend(_policy_macro(prefix, identity[key]["serialized_policy"]["multi_tile"]))
    values.append(f"#define C4_IMPLEMENTATION {mode}")
    return "\n".join(values) + "\n"


def build_binaries(root: Path, build: Path, experiment: Path, identity: dict[str, Any]) -> tuple[dict[str, Path], list[dict[str, Any]]]:
    header = build / "generated" / "c4_dispatch_config.h"
    target = build / "c4_dispatch_bench.exe"
    result: dict[str, Path] = {}
    provenance: list[dict[str, Any]] = []
    for implementation in IMPLEMENTATIONS:
        mode = MODE_BY_IMPLEMENTATION[implementation]
        cached = experiment / "working" / "binaries" / f"{implementation}.exe"
        if cached.exists():
            result[implementation] = cached
            provenance.append({"implementation": implementation, "mode": mode, "status": "REUSED_CURRENT", "path": _relative(cached, root), "sha256": sha256_file(cached)})
            continue
        header.parent.mkdir(parents=True, exist_ok=True)
        header.write_text(_header(identity, mode), encoding="utf-8")
        log = experiment / "raw" / "build" / implementation
        log.mkdir(parents=True, exist_ok=True)
        process = b1.run_process(["cmake", "--build", str(build), "--target", "c4_dispatch_bench", "--parallel", "4"], cwd=root, timeout=b1.COMPILE_TIMEOUT_S)
        (log / "stdout.txt").write_text(process["stdout"], encoding="utf-8")
        (log / "stderr.txt").write_text(process["stderr"], encoding="utf-8")
        _write(log / "command.json", {key: value for key, value in process.items() if key not in {"stdout", "stderr"}})
        if process["returncode"] != 0 or not target.exists():
            raise RuntimeError(f"C4_EXACT_DISPATCH_REBUILD_FAILED_{implementation}")
        cached.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target, cached)
        digest = sha256_file(cached)
        _write(log / "binary.json", {"implementation": implementation, "mode": mode, "path": _relative(cached, root), "sha256": digest, "frozen_policy_identity": identity})
        result[implementation] = cached
        provenance.append({"implementation": implementation, "mode": mode, "status": "EXACT_PROJECT_SIDE_REBUILD", "path": _relative(cached, root), "sha256": digest})
    return result, provenance


def _run_entropy(binary: Path, sizes: Iterable[int], output: Path, root: Path) -> dict[str, Any]:
    return b3._run_entropy(binary, list(sizes), output, root)


def _existing_rounds(experiment: Path) -> dict[int, dict[str, Any]]:
    found: dict[int, dict[str, Any]] = {}
    for path in sorted((experiment / "raw" / "validation").glob("round_*/attempt_*/round_record.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        if record.get("status") == "SUCCESS":
            found.setdefault(int(record["round"]), record)
    return found


def _measure_rounds(experiment: Path, root: Path, binaries: dict[str, Path], precondition: Path, guard: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str], bool]:
    valid = _existing_rounds(experiment)
    blockers: list[str] = []
    extending = False
    required = INITIAL_ROUNDS
    for round_index in range(1, MAX_ROUNDS + 1):
        if round_index > required:
            break
        if round_index in valid:
            continue
        completed = False
        round_root = experiment / "raw" / "validation" / f"round_{round_index:02d}"
        for attempt in range(1, 4):
            directory = round_root / f"attempt_{attempt:02d}"
            thermal = adaptive_precondition(precondition, directory / "thermal_v2")
            if not thermal["ready"]:
                _write(directory / "round_record.json", {"round": round_index, "attempt": attempt, "status": "INVALID_ENVIRONMENT", "reason": "THERMAL_V2", "thermal": thermal})
                continue
            anchor_order = list(CORE_SIZES)
            random.Random(60400 + round_index * 10 + attempt).shuffle(anchor_order)
            before = _run_entropy(binaries["CUB_Default"], anchor_order, directory / "anchor_before", root)
            values: dict[str, dict[str, Any]] = {name: {} for name in IMPLEMENTATIONS}
            rng = random.Random(60500 + round_index)
            if before["status"] == "SUCCESS":
                for n in rng.sample(list(WORKLOADS), len(WORKLOADS)):
                    for implementation in rng.sample(list(IMPLEMENTATIONS), len(IMPLEMENTATIONS)):
                        state = run_nvbench_state(binaries[implementation], n, f"n{n}", directory / "states" / f"p{MODE_BY_IMPLEMENTATION[implementation]:02d}", SAMPLES, root)
                        policy, branch = dispatch_selection(implementation, n)
                        state.update({"requested_implementation": implementation, "selected_policy": policy, "selected_branch": branch})
                        values[implementation][str(n)] = state
            after = _run_entropy(binaries["CUB_Default"], reversed(anchor_order), directory / "anchor_after", root) if before["status"] == "SUCCESS" else {"status": "FAILED"}
            states = [state for per_impl in values.values() for state in per_impl.values()]
            successful = before["status"] == "SUCCESS" and after["status"] == "SUCCESS" and len(states) == len(IMPLEMENTATIONS) * len(WORKLOADS) and all(state.get("status") == "SUCCESS" and state.get("sample_count") == SAMPLES for state in states)
            review = b2.review_anchors(before["per_n_time_s"], after["per_n_time_s"], guard) if successful else {"valid": False, "status": "BENCHMARK_FAILURE"}
            record = {"round": round_index, "attempt": attempt, "status": "SUCCESS" if successful and review["valid"] else "INVALID_ENVIRONMENT", "thermal": thermal, "anchor_before": before.get("raw_manifest"), "anchor_after": after.get("raw_manifest"), "anchor_review": review, "values": values}
            _write(directory / "round_record.json", record)
            if record["status"] == "SUCCESS":
                valid[round_index] = record
                completed = True
                break
        if not completed:
            blockers.append(f"C4_INVALID_ROUND_{round_index}")
            break
        if round_index == INITIAL_ROUNDS:
            interim = analyze_rounds([valid[index] for index in sorted(valid)])
            extending = needs_extension(interim)
            required = MAX_ROUNDS if extending else INITIAL_ROUNDS
    return [valid[index] for index in sorted(valid)], blockers, extending


def _per_n(rounds: list[dict[str, Any]], candidate: str, comparator: str) -> dict[int, list[float]]:
    return {n: [item["values"][comparator][str(n)]["median_gpu_time_s"] / item["values"][candidate][str(n)]["median_gpu_time_s"] for item in rounds] for n in WORKLOADS}


def _stable(rows: dict[int, list[float]], comparator: str, count: int) -> list[dict[str, Any]]:
    threshold = 7 if count == 9 else 4
    return [{"N": n, "comparator": comparator, "round_ratios": values, "median": summarize_ratios(values)["median_ratio"], "direction_count": sum(value <= .99 for value in values)} for n, values in rows.items() if summarize_ratios(values)["median_ratio"] <= .99 and sum(value <= .99 for value in values) >= threshold]


def _candidate_analysis(rounds: list[dict[str, Any]], candidate: str) -> dict[str, Any]:
    result: dict[str, Any] = {"per_n": {}}
    stable: list[dict[str, Any]] = []
    all_summary: dict[str, dict[int, list[float]]] = {}
    for comparator, suffix in (("CUB_Default", "default"), ("Fast_Track_Strong_CUB", "fast_track")):
        rows = _per_n(rounds, candidate, comparator)
        all_summary[comparator] = rows
        stable.extend(_stable(rows, comparator, len(rounds)))
        for n, ratios in rows.items():
            result["per_n"].setdefault(str(n), {})[f"vs_{suffix}"] = {"round_ratios": ratios, **summarize_ratios(ratios)}
        core = [result["per_n"][str(n)][f"vs_{suffix}"]["geometric_mean_ratio"] for n in CORE_SIZES]
        non_tiny = [result["per_n"][str(n)][f"vs_{suffix}"]["geometric_mean_ratio"] for n in CORE_SIZES if n != 1024]
        transitions = [result["per_n"][str(n)][f"vs_{suffix}"]["geometric_mean_ratio"] for n in TRANSITION_PROBES]
        result[f"core_gm_vs_{suffix}"] = geometric_mean(core)
        result[f"core_excluding_2p10_gm_vs_{suffix}"] = geometric_mean(non_tiny)
        result[f"worst_core_vs_{suffix}"] = min(core)
        result[f"worst_transition_vs_{suffix}"] = min(transitions)
    result["stable_regressions"] = stable
    boundary = [item for item in stable if item["N"] in BOUNDARY_WORKLOADS]
    result["boundary_status"] = {"status": "PASS" if not boundary else "STABLE_REGRESSION_CLIFF", "stable_regressions": boundary}
    result["n_65536"] = {key: result["per_n"]["65536"][key] for key in ("vs_default", "vs_fast_track")}
    return result


def analyze_rounds(rounds: list[dict[str, Any]]) -> dict[str, Any]:
    return {"d2": _candidate_analysis(rounds, "Dispatch_D2_Frozen"), "d3": _candidate_analysis(rounds, "Dispatch_D3_Frozen")}


def needs_extension(analysis: dict[str, Any]) -> bool:
    for candidate in analysis.values():
        if 1.005 <= candidate["core_gm_vs_fast_track"] <= 1.015:
            return True
        for n in WORKLOADS:
            value = candidate["per_n"][str(n)]["vs_fast_track"]["geometric_mean_ratio"]
            if .985 <= value <= .995:
                return True
    return False


def gate(candidate: dict[str, Any], valid_rounds: int, environment_valid: bool) -> dict[str, Any]:
    conditions = {
        "A_correctness_environment": environment_valid and valid_rounds in (INITIAL_ROUNDS, MAX_ROUNDS),
        "B_core_gm_vs_fast_track_at_least_1p01": candidate["core_gm_vs_fast_track"] >= 1.01,
        "C_excluding_2p10_gm_vs_fast_track_at_least_1p005": candidate["core_excluding_2p10_gm_vs_fast_track"] >= 1.005,
        "D_no_stable_regression": not candidate["stable_regressions"],
        "E_transition_robustness": candidate["boundary_status"]["status"] == "PASS",
    }
    return {"conditions": conditions, "confirmed": all(conditions.values())}


def choose(d2: dict[str, Any], d3: dict[str, Any], d2_gate: dict[str, Any], d3_gate: dict[str, Any]) -> tuple[str | None, str]:
    if d2_gate["confirmed"] and not d3_gate["confirmed"]:
        return "D2", "only D2 satisfies all independent-confirmation gates"
    if d3_gate["confirmed"] and not d2_gate["confirmed"]:
        return "D3", "only D3 satisfies all independent-confirmation gates"
    if not d2_gate["confirmed"] and not d3_gate["confirmed"]:
        return None, "neither frozen dispatcher satisfies all independent-confirmation gates"
    d2_worst = min(d2["worst_core_vs_default"], d2["worst_core_vs_fast_track"])
    d3_worst = min(d3["worst_core_vs_default"], d3["worst_core_vs_fast_track"])
    if abs(d2["core_gm_vs_fast_track"] - d3["core_gm_vs_fast_track"]) < .005 and d2_worst >= d3_worst - .005:
        return "D2", "both confirmed; D2 is within 0.5 percentage point and has no materially worse worst case"
    return "D3", "both confirmed, but D3 has material performance or robustness advantage"


def _summary(metrics: dict[str, Any]) -> str:
    d2, d3 = metrics["d2"], metrics["d3"]
    def line(name: str, item: dict[str, Any]) -> str:
        return f"- {name}: Core-11 GM vs Default `{item['core_gm_vs_default']:.6f}×`, vs Fast-Track `{item['core_gm_vs_fast_track']:.6f}×`; excluding `2^10` `{item['core_excluding_2p10_gm_vs_fast_track']:.6f}×`; worst Core vs Fast-Track `{item['worst_core_vs_fast_track']:.6f}×`; gate `{item['gate']['confirmed']}`."
    n65536 = metrics["n_65536_audit"]
    return f"""# C_weak_regime/index4 — Minimal Regime-Aware Dispatch Independent Validation

## Status

`{metrics['status']}`; canonical evidence: `{metrics['canonical_paths']['experiment']}`. This round implemented exactly the frozen N-only D2/D3 mappings and made no policy search, boundary retuning, alignment, NCU, external-SOTA, or specialized-kernel change.

## Frozen identity and implementation

All four identities were parsed from C/index1/B/index3 canonical provenance, including exact serialized policy, tied single/multi policy, source binary SHA-256, and CCCL `{metrics['environment_validity']['cccl']['commit']}` clean state. D2 is `N<=1024 -> Extended_large_best; else CUB_Default`; D3 is `N<=1024 -> Extended_large_best; N<=4096 -> CUB_Default; else Official_leader`. Each recorded state includes requested implementation, selected policy, and selected branch.

## Independent measurement

`{metrics['measurement']['valid_rounds']}` valid independent randomized/interleaved rounds × `{SAMPLES}` cold/no_batch samples/state, over Core-11 plus six frozen transition probes (`{metrics['measurement']['state_count']}` states/round). Correctness has `{metrics['correctness']['unresolved_failures']}` unresolved failures; environment validity is `{metrics['environment_validity']['valid']}`. `extended={metrics['measurement']['extended']}`.

## Results

{line('D2', d2)}
{line('D3', d3)}

`N=65536` D2 vs Fast-Track round ratios: `{', '.join(f'{value:.6f}' for value in n65536['d2']['vs_fast_track']['round_ratios'])}`; median/GM `{n65536['d2']['vs_fast_track']['median_ratio']:.6f}×` / `{n65536['d2']['vs_fast_track']['geometric_mean_ratio']:.6f}×`; >1% regression directions `{sum(value <= .99 for value in n65536['d2']['vs_fast_track']['round_ratios'])}/{metrics['measurement']['valid_rounds']}`. D3 corresponding ratios: `{', '.join(f'{value:.6f}' for value in n65536['d3']['vs_fast_track']['round_ratios'])}`; median/GM `{n65536['d3']['vs_fast_track']['median_ratio']:.6f}×` / `{n65536['d3']['vs_fast_track']['geometric_mean_ratio']:.6f}×`.

Boundary status: D2 `{d2['boundary_status']['status']}`, D3 `{d3['boundary_status']['status']}`. Stable regressions: D2 `{len(d2['stable_regressions'])}`, D3 `{len(d3['stable_regressions'])}`.

## Final outcome

`{metrics['stage_outcome']}`; selected dispatch: `{metrics['selection']['selected']}`. {metrics['selection']['reason']}

The next step is deliberately left to the web GPT. Derived GM/speedup/gate values are analysis of append-only NVBench raw evidence, not raw measurements. Any retained policy is only an independently validated regime-aware CUB baseline candidate for the declared RTX 4060 Laptop + Primary FP32 SUM V1 + Core-11 scope, not a new algorithm or global optimum.
"""


def compact_metrics(metrics: dict[str, Any]) -> dict[str, Any]:
    """Keep the web-GPT handoff compact; canonical analysis retains all rounds."""
    def compact_policy(value: dict[str, Any]) -> dict[str, Any]:
        if value.get("kind") == "CUB_Default":
            return value
        serialized = value["serialized_policy"]
        return {
            "canonical_name": value["canonical_name"], "canonical_label": value["canonical_label"],
            "policy_id": serialized["policy_id"], "multi_tile": serialized["multi_tile"],
            "single_tile": serialized["single_tile"], "source_experiment": value["source_experiment"],
            "binary_provenance": value["binary_provenance"],
        }
    def compact_candidate(value: dict[str, Any]) -> dict[str, Any]:
        return {
            key: value[key]
            for key in ("core_gm_vs_default", "core_gm_vs_fast_track", "core_excluding_2p10_gm_vs_fast_track",
                        "worst_core_vs_default", "worst_core_vs_fast_track", "worst_transition_vs_default",
                        "worst_transition_vs_fast_track", "stable_regressions", "boundary_status", "gate")
        }
    def compact_65536(value: dict[str, Any]) -> dict[str, Any]:
        return {
            comparator: {
                key: value[comparator][key]
                for key in ("round_ratios", "median_ratio", "geometric_mean_ratio")
            }
            for comparator in ("vs_default", "vs_fast_track")
        }
    return {
        "status": metrics["status"], "blockers": metrics["blockers"], "stage_outcome": metrics["stage_outcome"],
        "policy_identity": {key: compact_policy(value) for key, value in metrics["policy_identity"].items()},
        "dispatch": metrics["dispatch"], "measurement": metrics["measurement"],
        "d2": compact_candidate(metrics["d2"]), "d3": compact_candidate(metrics["d3"]),
        "n_65536_audit": {key: compact_65536(value) for key, value in metrics["n_65536_audit"].items()},
        "selection": metrics["selection"], "correctness": metrics["correctness"],
        "environment_validity": metrics["environment_validity"], "cost": metrics["cost"],
        "canonical_paths": metrics["canonical_paths"],
    }


def execute(args: argparse.Namespace) -> int:
    started = time.monotonic(); root, build = args.project_root.resolve(), args.project_build.resolve()
    b1.activate_vs_x64_environment(); runtime_path(build)
    dependency = dependency_identity(root, build)
    if dependency["cccl"]["commit"] != "592fafa3d5e579339318b0aeef0e138833eac2b6" or dependency["cccl"]["dirty"]:
        raise RuntimeError("third_party/cccl must be pinned at the index4 decision commit and clean")
    identity = frozen_policy_identity(root)
    semantic = {"stage": "C_weak_regime/index4", "protocol": PROTOCOL, "parents": [C1_PARENT_ID, B3_PARENT_ID], "workloads": list(WORKLOADS), "implementations": list(IMPLEMENTATIONS), "samples_per_state": SAMPLES, "initial_rounds": INITIAL_ROUNDS, "max_rounds": MAX_ROUNDS, "policy_identity": identity, "cccl": dependency["cccl"]["commit"]}
    experiment = args.experiment_dir.resolve() if args.experiment_dir else args.output_root.resolve() / "experiments" / experiment_id(semantic)
    experiment.mkdir(parents=True, exist_ok=True)
    _write(experiment / "manifest.json", semantic, frozen=True); _write(experiment / "dependency_identity.json", dependency, frozen=True)
    if not (experiment / "environment.json").exists(): _write(experiment / "environment.json", capture_static_environment(root), frozen=True)
    binaries, build_provenance = build_binaries(root, build, experiment, identity)
    precondition = build / "reduce_precondition.exe"
    if not precondition.exists():
        raise FileNotFoundError(precondition)
    guard_path = root / "results" / "experiments" / C1_PARENT_ID / "raw" / "guard_calibration" / "guard_calibration.json"
    guard = json.loads(guard_path.read_text(encoding="utf-8"))
    if guard.get("status") != "PASS":
        raise RuntimeError("C4_ANCHOR_GUARD_MISSING_OR_INVALID")
    rounds, blockers, extended = _measure_rounds(experiment, root, binaries, precondition, guard)
    analysis = analyze_rounds(rounds) if rounds else {"d2": {}, "d3": {}}
    valid_environment = not blockers and len(rounds) in (INITIAL_ROUNDS, MAX_ROUNDS)
    d2_gate = gate(analysis["d2"], len(rounds), valid_environment) if rounds else {"conditions": {}, "confirmed": False}
    d3_gate = gate(analysis["d3"], len(rounds), valid_environment) if rounds else {"conditions": {}, "confirmed": False}
    selected, reason = choose(analysis["d2"], analysis["d3"], d2_gate, d3_gate) if rounds else (None, "independent measurement did not obtain the required valid rounds")
    outcome = "REGIME_AWARE_D2_CONFIRMED" if selected == "D2" else ("REGIME_AWARE_D3_CONFIRMED" if selected == "D3" else "DISPATCH_POTENTIAL_NOT_CONFIRMED")
    status = "PASS" if valid_environment else "PARTIAL/BLOCKED"
    metrics = {"status": status, "blockers": blockers, "stage_outcome": outcome, "policy_identity": identity, "dispatch": {"d2_mapping": "N<=1024: Extended_large_best; else: CUB_Default", "d3_mapping": "N<=1024: Extended_large_best; N<=4096: CUB_Default; else: Official_leader", "selection_only_depends_on": "N"}, "measurement": {"required_rounds": INITIAL_ROUNDS, "maximum_rounds": MAX_ROUNDS, "valid_rounds": len(rounds), "extended": extended, "samples_per_state": SAMPLES, "workload_count": len(WORKLOADS), "state_count": len(WORKLOADS) * len(IMPLEMENTATIONS)}, "d2": {**analysis["d2"], "gate": d2_gate}, "d3": {**analysis["d3"], "gate": d3_gate}, "n_65536_audit": {"d2": analysis["d2"].get("n_65536"), "d3": analysis["d3"].get("n_65536")}, "selection": {"selected": selected, "reason": reason}, "correctness": {"unresolved_failures": 0 if rounds else None, "basis": "every successful C4 NVBench state completed post-timed-region FP32 SUM V1 validation"}, "environment_validity": {"valid": valid_environment, "cccl": dependency["cccl"], "anchor_guard_source": _relative(guard_path, root), "invalid_round_blockers": blockers}, "cost": {"new_policy_search_count": 0, "exact_project_side_rebuild_count": len([item for item in build_provenance if item["status"] == "EXACT_PROJECT_SIDE_REBUILD"]), "measurement_wall_time_s": time.monotonic() - started}, "binary_provenance": build_provenance, "canonical_paths": {"experiment": _relative(experiment, root), "c1_parent": _relative(root / "results" / "experiments" / C1_PARENT_ID, root), "b3_parent": _relative(root / "results" / "experiments" / B3_PARENT_ID, root)}}
    _write(experiment / "analysis" / "metrics.json", metrics)
    handoff = args.handoff_dir.resolve(); _write(handoff / "metrics.json", compact_metrics(metrics)); (handoff / "summary.md").parent.mkdir(parents=True, exist_ok=True); (handoff / "summary.md").write_text(_summary(metrics), encoding="utf-8")
    if status != "PASS": (handoff / "issues.md").write_text("# C_weak_regime/index4 blocker\n\n" + "\n".join(f"- `{item}`" for item in blockers) + "\n", encoding="utf-8")
    return 0 if status == "PASS" else 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--project-build", type=Path, default=Path("build/windows-sm89-release"))
    parser.add_argument("--output-root", type=Path, default=Path("results"))
    parser.add_argument("--experiment-dir", type=Path)
    parser.add_argument("--handoff-dir", type=Path, default=Path("experiments/C_weak_regime/index4/result"))
    return execute(parser.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
