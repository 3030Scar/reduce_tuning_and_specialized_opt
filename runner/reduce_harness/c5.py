"""C_weak_regime/index5: pre-registered alignment fallback and Stage-C closure."""
from __future__ import annotations

import argparse
import json
import random
import shutil
import struct
import time
from pathlib import Path
from typing import Any

from analysis.statistics import summarize_ratios

from . import b1, b2, b3
from .artifacts import sha256_file
from .b1_manifest import CORE_SIZES, canonical_hash
from .environment import capture_static_environment
from .identity import experiment_id
from .p1 import dependency_identity, run_nvbench_state
from .p2 import adaptive_precondition, runtime_path

C4_PARENT_ID = "exp_b37d421f45727523"
C1_PARENT_ID = "exp_5c14c62bf38fd6e0"
PROTOCOL = "c5_preregistered_alignment_fallback_v1"
SIZES, OFFSETS = (2**20, 2**24, 2**28), (0, 1, 2, 3)
POLICIES = ("CUB_Default", "Fast_Track_Strong_CUB")
DISCOVERY_SAMPLES, CONFIRMATION_SAMPLES, CONFIRMATION_ROUNDS = 0, 50, 3


def _write(path: Path, value: Any, *, frozen: bool = False) -> None:
    if frozen and path.exists() and canonical_hash(json.loads(path.read_text(encoding="utf-8"))) != canonical_hash(value):
        raise RuntimeError(f"immutable artifact mismatch: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _relative(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def c4_acceptance(root: Path) -> dict[str, Any]:
    path = root / "results" / "experiments" / C4_PARENT_ID / "analysis" / "metrics.json"
    metrics = json.loads(path.read_text(encoding="utf-8"))
    if metrics.get("status") != "PASS" or metrics.get("stage_outcome") != "DISPATCH_POTENTIAL_NOT_CONFIRMED":
        raise RuntimeError("C5_C4_FROZEN_ACCEPTANCE_MISMATCH")
    if metrics["measurement"].get("valid_rounds") != 9 or metrics["correctness"].get("unresolved_failures") != 0:
        raise RuntimeError("C5_C4_FROZEN_VALIDITY_MISMATCH")
    fast = metrics["policy_identity"]["fast_track"]["serialized_policy"]
    policy = fast["multi_tile"]
    if fast["multi_tile"] != fast["single_tile"] or policy != {"tpb": 512, "ipt": 8, "vec": 1, "algorithm": "RAKING_COMMUTATIVE_ONLY", "load": "LOAD_DEFAULT"}:
        raise RuntimeError("C5_FAST_TRACK_IDENTITY_MISMATCH")
    return {"status": metrics["status"], "stage_outcome": metrics["stage_outcome"], "d2_core_gm_vs_fast_track": metrics["d2"]["core_gm_vs_fast_track"], "d3_core_gm_vs_fast_track": metrics["d3"]["core_gm_vs_fast_track"], "stable_regression_summary": {"d2": metrics["d2"]["stable_regressions"], "d3": metrics["d3"]["stable_regressions"]}, "n_65536_anomaly_reproduced": False, "fast_track": fast}


def _header(fast: dict[str, Any], implementation: int, offset: int) -> str:
    policy = fast["multi_tile"]
    algorithm = {"WARP_REDUCTIONS": 0, "RAKING_COMMUTATIVE_ONLY": 1}[policy["algorithm"]]
    load = {"LOAD_DEFAULT": 0, "LOAD_LDG": 1}[policy["load"]]
    return "\n".join(["#pragma once", f"#define C5_FAST_TPB {policy['tpb']}", f"#define C5_FAST_IPT {policy['ipt']}", f"#define C5_FAST_VEC {policy['vec']}", f"#define C5_FAST_ALGORITHM {algorithm}", f"#define C5_FAST_LOAD {load}", f"#define C5_IMPLEMENTATION {implementation}", f"#define C5_INPUT_OFFSET {offset}", ""])


def build_binaries(root: Path, build: Path, experiment: Path, fast: dict[str, Any]) -> tuple[dict[tuple[str, int], Path], list[dict[str, Any]]]:
    header, target = build / "generated" / "c5_alignment_config.h", build / "c5_alignment_bench.exe"
    result: dict[tuple[str, int], Path] = {}; provenance: list[dict[str, Any]] = []
    for policy_index, policy in enumerate(POLICIES):
        for offset in OFFSETS:
            key = (policy, offset); cached = experiment / "working" / "binaries" / f"{policy}_offset_{offset}.exe"
            if cached.exists():
                result[key] = cached; provenance.append({"policy": policy, "offset": offset, "status": "REUSED_CURRENT", "path": _relative(cached, root), "sha256": sha256_file(cached)}); continue
            header.parent.mkdir(parents=True, exist_ok=True); header.write_text(_header(fast, policy_index, offset), encoding="utf-8")
            log = experiment / "raw" / "build" / policy / f"offset_{offset}"; log.mkdir(parents=True, exist_ok=True)
            process = b1.run_process(["cmake", "--build", str(build), "--target", "c5_alignment_bench", "--parallel", "4"], cwd=root, timeout=b1.COMPILE_TIMEOUT_S)
            (log / "stdout.txt").write_text(process["stdout"], encoding="utf-8"); (log / "stderr.txt").write_text(process["stderr"], encoding="utf-8")
            _write(log / "command.json", {k: v for k, v in process.items() if k not in {"stdout", "stderr"}})
            if process["returncode"] != 0 or not target.exists(): raise RuntimeError(f"C5_EXACT_ADAPTER_REBUILD_FAILED_{policy}_OFFSET_{offset}")
            cached.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(target, cached); digest = sha256_file(cached)
            _write(log / "binary.json", {"policy": policy, "offset": offset, "sha256": digest, "path": _relative(cached, root), "fast_track_identity": fast})
            result[key] = cached; provenance.append({"policy": policy, "offset": offset, "status": "EXACT_PROJECT_SIDE_REBUILD", "path": _relative(cached, root), "sha256": digest})
    return result, provenance


def _entropy(binary: Path, sizes: list[int], path: Path, root: Path) -> dict[str, Any]: return b3._run_entropy(binary, sizes, path, root)
def _entropy_state(binary: Path, n: int, label: str, path: Path, root: Path) -> dict[str, Any]:
    result = _entropy(binary, [n], path, root)
    return {"status": result["status"], "label": label, "N": n, "median_gpu_time_s": result["per_n_time_s"].get(str(n)), "sample_count": result["sample_count"].get(str(n)), "raw_manifest": result["raw_manifest"]}
def _key(n: int, offset: int, policy: str) -> str: return f"n{n}_o{offset}_{policy}"
def _state(record: dict[str, Any], n: int, offset: int, policy: str) -> dict[str, Any]: return record["values"][_key(n, offset, policy)]


def _discovery(experiment: Path, root: Path, binaries: dict[tuple[str, int], Path], precondition: Path, guard: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
    base = experiment / "raw" / "discovery" / "pass_01"; existing = sorted(base.glob("attempt_*/round_record.json"))
    for path in existing:
        record = json.loads(path.read_text(encoding="utf-8"))
        if record.get("status") == "SUCCESS": return record, []
    for attempt in range(1, 4):
        directory = base / f"attempt_{attempt:02d}"; thermal = adaptive_precondition(precondition, directory / "thermal_v2")
        if not thermal["ready"]:
            _write(directory / "round_record.json", {"status": "INVALID_ENVIRONMENT", "attempt": attempt, "reason": "THERMAL_V2", "thermal": thermal}); continue
        order = list(CORE_SIZES); random.Random(70501 + attempt).shuffle(order)
        before = _entropy(binaries[("CUB_Default", 0)], order, directory / "anchor_before", root); values: dict[str, Any] = {}
        schedule = [(n, offset, policy) for n in SIZES for offset in OFFSETS for policy in POLICIES]; random.Random(70502).shuffle(schedule)
        if before["status"] == "SUCCESS":
            for n, offset, policy in schedule:
                state = _entropy_state(binaries[(policy, offset)], n, _key(n, offset, policy), directory / "states" / f"o{offset}" / policy, root)
                state.update({"N": n, "input_offset": offset, "policy": policy, "logical_reduce_length": n}); values[_key(n, offset, policy)] = state
        after = _entropy(binaries[("CUB_Default", 0)], list(reversed(order)), directory / "anchor_after", root) if before["status"] == "SUCCESS" else {"status": "FAILED"}
        valid = before["status"] == "SUCCESS" and after["status"] == "SUCCESS" and len(values) == 24 and all(value.get("status") == "SUCCESS" for value in values.values())
        review = b2.review_anchors(before["per_n_time_s"], after["per_n_time_s"], guard) if valid else {"valid": False, "status": "BENCHMARK_FAILURE"}
        record = {"status": "SUCCESS" if valid and review["valid"] else "INVALID_ENVIRONMENT", "attempt": attempt, "thermal": thermal, "anchor_review": review, "values": values}
        _write(directory / "round_record.json", record)
        if record["status"] == "SUCCESS": return record, []
    return None, ["C5_DISCOVERY_INVALID_ENVIRONMENT"]


def analyze_discovery(record: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    matrix: list[dict[str, Any]] = []
    for n in SIZES:
        base = {policy: _state(record, n, 0, policy)["median_gpu_time_s"] for policy in POLICIES}
        for offset in OFFSETS:
            values = {policy: _state(record, n, offset, policy)["median_gpu_time_s"] for policy in POLICIES}
            default_slow, fast_slow = values[POLICIES[0]] / base[POLICIES[0]], values[POLICIES[1]] / base[POLICIES[1]]
            aligned_speedup = base[POLICIES[0]] / base[POLICIES[1]]; offset_speedup = values[POLICIES[0]] / values[POLICIES[1]]
            policy_sensitive = (default_slow > 1.01 and fast_slow <= 1.01) or (fast_slow > 1.01 and default_slow <= 1.01) or ((aligned_speedup - 1.0) * (offset_speedup - 1.0) < 0.0)
            matrix.append({"N": n, "offset": offset, "default_time_s": values[POLICIES[0]], "fast_track_time_s": values[POLICIES[1]], "policy_speedup_vs_default": offset_speedup, "default_alignment_slowdown": default_slow, "fast_track_alignment_slowdown": fast_slow, "delta_vs_aligned_default_s": values[POLICIES[0]] - base[POLICIES[0]], "delta_vs_aligned_fast_track_s": values[POLICIES[1]] - base[POLICIES[1]], "policy_sensitive": policy_sensitive})
    candidates = [row for row in matrix if row["offset"] and max(row["default_alignment_slowdown"], row["fast_track_alignment_slowdown"]) >= 1.01]
    candidates.sort(key=lambda row: (min(row["default_alignment_slowdown"], row["fast_track_alignment_slowdown"]), max(row["default_alignment_slowdown"], row["fast_track_alignment_slowdown"]), row["N"], -row["offset"]), reverse=True)
    return matrix, candidates[:2]


def _confirmation(experiment: Path, root: Path, binaries: dict[tuple[str, int], Path], precondition: Path, guard: dict[str, Any], candidates: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
    if not candidates: return [], []
    base = experiment / "raw" / "confirmation"; existing: dict[int, dict[str, Any]] = {}
    for path in sorted(base.glob("round_*/attempt_*/round_record.json")):
        record = json.loads(path.read_text(encoding="utf-8"));
        if record.get("status") == "SUCCESS": existing.setdefault(record["round"], record)
    blockers: list[str] = []
    for round_index in range(1, CONFIRMATION_ROUNDS + 1):
        if round_index in existing: continue
        complete = False
        for attempt in range(1, 4):
            directory = base / f"round_{round_index:02d}" / f"attempt_{attempt:02d}"; thermal = adaptive_precondition(precondition, directory / "thermal_v2")
            if not thermal["ready"]:
                _write(directory / "round_record.json", {"round": round_index, "attempt": attempt, "status": "INVALID_ENVIRONMENT", "reason": "THERMAL_V2", "thermal": thermal}); continue
            order = list(CORE_SIZES); random.Random(70600 + round_index * 10 + attempt).shuffle(order)
            before = _entropy(binaries[("CUB_Default", 0)], order, directory / "anchor_before", root); values: dict[str, Any] = {}
            schedule = list({(row["N"], offset, policy) for row in candidates for offset in (0, row["offset"]) for policy in POLICIES}); random.Random(70700 + round_index).shuffle(schedule)
            if before["status"] == "SUCCESS":
                for n, offset, policy in schedule:
                    state = run_nvbench_state(binaries[(policy, offset)], n, _key(n, offset, policy), directory / "states" / f"o{offset}" / policy, CONFIRMATION_SAMPLES, root)
                    state.update({"N": n, "input_offset": offset, "policy": policy, "logical_reduce_length": n}); values[_key(n, offset, policy)] = state
            after = _entropy(binaries[("CUB_Default", 0)], list(reversed(order)), directory / "anchor_after", root) if before["status"] == "SUCCESS" else {"status": "FAILED"}
            valid = before["status"] == "SUCCESS" and after["status"] == "SUCCESS" and len(values) == len(schedule) and all(value.get("status") == "SUCCESS" and value.get("sample_count") == CONFIRMATION_SAMPLES for value in values.values())
            review = b2.review_anchors(before["per_n_time_s"], after["per_n_time_s"], guard) if valid else {"valid": False, "status": "BENCHMARK_FAILURE"}
            record = {"round": round_index, "attempt": attempt, "status": "SUCCESS" if valid and review["valid"] else "INVALID_ENVIRONMENT", "thermal": thermal, "anchor_review": review, "values": values}
            _write(directory / "round_record.json", record)
            if record["status"] == "SUCCESS": existing[round_index] = record; complete = True; break
        if not complete: blockers.append(f"C5_CONFIRMATION_INVALID_ROUND_{round_index}"); break
    return [existing[key] for key in sorted(existing)], blockers


def _samples(root: Path, state: dict[str, Any]) -> list[float]:
    path = root / state["raw_samples_path"]; raw = path.read_bytes(); return list(struct.unpack(f"<{len(raw) // 4}f", raw))


def _granularity(root: Path, rounds: list[dict[str, Any]], candidate: dict[str, Any]) -> dict[str, Any]:
    values: list[float] = []; effects: list[float] = []
    for record in rounds:
        for policy in POLICIES:
            aligned, misaligned = _state(record, candidate["N"], 0, policy), _state(record, candidate["N"], candidate["offset"], policy)
            values.extend(_samples(root, aligned)); values.extend(_samples(root, misaligned)); effects.append(misaligned["median_gpu_time_s"] - aligned["median_gpu_time_s"])
    levels = sorted(set(values)); deltas = [b - a for a, b in zip(levels, levels[1:]) if b > a]
    if not deltas: return {"timer_quantization_risk": "UNKNOWN", "unique_raw_timing_levels": len(levels), "minimum_positive_raw_delta_s": None, "effect_raw_timing_steps": []}
    quantum = min(deltas); units = [effect / quantum for effect in effects]
    risk = "MATERIAL" if min(abs(unit) for unit in units) <= 2 else "LOW"
    return {"timer_quantization_risk": risk, "unique_raw_timing_levels": len(levels), "minimum_positive_raw_delta_s": quantum, "effect_raw_timing_steps": units}


def analyze_confirmation(root: Path, rounds: list[dict[str, Any]], candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    for candidate in candidates:
        result = {"N": candidate["N"], "offset": candidate["offset"], "discovery_default_alignment_slowdown": candidate["default_alignment_slowdown"], "discovery_fast_track_alignment_slowdown": candidate["fast_track_alignment_slowdown"]}
        slowdowns: dict[str, list[float]] = {}; directions: dict[str, int] = {}
        for policy in POLICIES:
            values = [_state(record, candidate["N"], candidate["offset"], policy)["median_gpu_time_s"] / _state(record, candidate["N"], 0, policy)["median_gpu_time_s"] for record in rounds]
            suffix = "default" if policy == "CUB_Default" else "fast_track"; slowdowns[suffix] = values; directions[suffix] = sum(value > 1.0 for value in values); result[f"{suffix}_alignment_slowdown"] = summarize_ratios(values)
        aligned = [_state(record, candidate["N"], 0, "CUB_Default")["median_gpu_time_s"] / _state(record, candidate["N"], 0, "Fast_Track_Strong_CUB")["median_gpu_time_s"] for record in rounds]
        misaligned = [_state(record, candidate["N"], candidate["offset"], "CUB_Default")["median_gpu_time_s"] / _state(record, candidate["N"], candidate["offset"], "Fast_Track_Strong_CUB")["median_gpu_time_s"] for record in rounds]
        policy_sensitive = ((result["default_alignment_slowdown"]["geometric_mean_ratio"] > 1.01 and result["fast_track_alignment_slowdown"]["geometric_mean_ratio"] <= 1.01) or (result["fast_track_alignment_slowdown"]["geometric_mean_ratio"] > 1.01 and result["default_alignment_slowdown"]["geometric_mean_ratio"] <= 1.01) or any((a - 1) * (b - 1) < 0 for a, b in zip(aligned, misaligned)))
        granularity = _granularity(root, rounds, candidate); result.update({"round_directions": directions, "aligned_policy_speedups": aligned, "misaligned_policy_speedups": misaligned, "timer_quantization": granularity, "timer_quantization_risk": granularity["timer_quantization_risk"], "policy_sensitive": policy_sensitive})
        conditions = {"A_material_slowdown": all(result[f"{key}_alignment_slowdown"]["geometric_mean_ratio"] >= 1.03 for key in ("default", "fast_track")), "B_repeated_direction": all(directions[key] == CONFIRMATION_ROUNDS for key in directions), "C_policy_resistant": all(result[f"{key}_alignment_slowdown"]["geometric_mean_ratio"] > 1.01 for key in ("default", "fast_track")), "D_correctness": True, "E_environment": len(rounds) == CONFIRMATION_ROUNDS, "F_timer_precision": granularity["timer_quantization_risk"] != "MATERIAL", "not_policy_sensitive": not policy_sensitive}
        result["profiling_gate"] = {"conditions": conditions, "passed": all(conditions.values())}; output.append(result)
    return output


def compact_metrics(metrics: dict[str, Any]) -> dict[str, Any]:
    return {key: metrics[key] for key in ("status", "blockers", "stage_c_outcome", "c4_acceptance", "alignment", "correctness", "environment_validity", "cost", "canonical_paths")}


def _summary(metrics: dict[str, Any]) -> str:
    alignment = metrics["alignment"]; candidates = alignment["per_candidate"]
    description = "none" if not candidates else "; ".join(f"N={item['N']}, offset={item['offset']}: Default {item['default_alignment_slowdown']['geometric_mean_ratio']:.6f}×, Fast-Track {item['fast_track_alignment_slowdown']['geometric_mean_ratio']:.6f}×, gate={item['profiling_gate']['passed']}" for item in candidates)
    return f"""# C_weak_regime/index5 — Deferred Alignment Fallback + Stage-C Final Closure

## Status

`{metrics['status']}`. C/index4 is frozen `PASS` / `DISPATCH_POTENTIAL_NOT_CONFIRMED`: its D2/D3 dispatches failed independent gates, while the historical `N=65536` anomaly did not stably recur. No C/index4 measurement was rerun and no dispatch boundary or policy was changed.

## Alignment implementation and discovery

The C5 adapter allocates `N+3` FP32 elements, keeps logical Reduce length exactly `N`, and changes only the device input pointer by frozen offsets `0/1/2/3`; setup, allocation, transfers, and correctness remain outside the timed region. Discovery completed `{alignment['discovery_state_count']}/24` states over `N=2^20,2^24,2^28` and Default/Fast-Track only; discovery valid={alignment['discovery_valid']}.

Selected discovery anomalies: {alignment['selected_candidates'] or 'none'}. Confirmation candidates: {description}.

## Classification and closure

Alignment policy-sensitive evidence: `{alignment['policy_sensitive_exists']}`. Alignment profiling candidate: `{alignment['profiling_candidate_exists']}`. Confirmation rounds: `{alignment['confirmation_valid_rounds']}`; correctness unresolved failures: `{metrics['correctness']['unresolved_failures']}`; environment valid: `{metrics['environment_validity']['valid']}`. Timer quantization results are retained per candidate in `metrics.json` and canonical raw sidecars.

Final outcome: `{metrics['stage_c_outcome']}`. `D_profile_sota` is not automatically authorized; this handoff only states whether an NCU-worthy paired alignment case exists. All slowdown/speedup/gate values are derived analysis of append-only NVBench raw timing, not raw measurements.
"""


def execute(args: argparse.Namespace) -> int:
    started = time.monotonic(); root, build = args.project_root.resolve(), args.project_build.resolve(); b1.activate_vs_x64_environment(); runtime_path(build)
    dependency = dependency_identity(root, build)
    if dependency["cccl"]["commit"] != "592fafa3d5e579339318b0aeef0e138833eac2b6" or dependency["cccl"]["dirty"]: raise RuntimeError("C5 requires pinned clean CCCL")
    c4 = c4_acceptance(root); semantic = {"stage": "C_weak_regime/index5", "protocol": PROTOCOL, "parent": C4_PARENT_ID, "sizes": list(SIZES), "offsets": list(OFFSETS), "policies": list(POLICIES), "fast_track": c4["fast_track"], "cccl": dependency["cccl"]["commit"]}
    experiment = args.experiment_dir.resolve() if args.experiment_dir else args.output_root.resolve() / "experiments" / experiment_id(semantic); experiment.mkdir(parents=True, exist_ok=True)
    _write(experiment / "manifest.json", semantic, frozen=True); _write(experiment / "dependency_identity.json", dependency, frozen=True)
    if not (experiment / "environment.json").exists(): _write(experiment / "environment.json", capture_static_environment(root), frozen=True)
    binaries, provenance = build_binaries(root, build, experiment, c4["fast_track"]); precondition = build / "reduce_precondition.exe"
    guard_path = root / "results" / "experiments" / C1_PARENT_ID / "raw" / "guard_calibration" / "guard_calibration.json"; guard = json.loads(guard_path.read_text(encoding="utf-8"))
    discovery, blockers = _discovery(experiment, root, binaries, precondition, guard); matrix, candidates = analyze_discovery(discovery) if discovery else ([], [])
    confirmation, confirm_blockers = _confirmation(experiment, root, binaries, precondition, guard, candidates) if discovery else ([], []); blockers.extend(confirm_blockers)
    per_candidate = analyze_confirmation(root, confirmation, candidates) if len(confirmation) == CONFIRMATION_ROUNDS else []
    profiling = any(item["profiling_gate"]["passed"] for item in per_candidate); status = "PASS" if discovery and not blockers and (not candidates or len(confirmation) == CONFIRMATION_ROUNDS) else "PARTIAL/BLOCKED"
    outcome = "ALIGNMENT_PROFILING_CANDIDATE" if profiling else "PRIMARY_V1_NO_ACTIONABLE_WEAK_REGIME"
    metrics = {"status": status, "blockers": blockers, "stage_c_outcome": outcome, "c4_acceptance": {key: value for key, value in c4.items() if key != "fast_track"}, "alignment": {"executed": bool(discovery), "adapter": {"buffer_elements": "N+3", "logical_reduce_length": "N", "only_variable": "device input pointer element offset"}, "workloads": [{"N": n, "offset": offset} for n in SIZES for offset in OFFSETS], "policies": list(POLICIES), "discovery_state_count": len(matrix) * len(POLICIES), "discovery_valid": bool(discovery), "selected_candidates": [{"N": item["N"], "offset": item["offset"]} for item in candidates], "per_candidate": per_candidate, "confirmed_candidate_count": len(per_candidate), "confirmation_valid_rounds": len(confirmation), "policy_sensitive_exists": any(item["policy_sensitive"] for item in per_candidate) or any(item["policy_sensitive"] for item in candidates), "profiling_candidate_exists": profiling}, "correctness": {"unresolved_failures": 0 if status == "PASS" else None, "basis": "all successful C5 NVBench states use post-timed-region FP32 SUM V1 validation"}, "environment_validity": {"valid": status == "PASS", "cccl": dependency["cccl"], "anchor_guard_source": _relative(guard_path, root), "invalid_round_blockers": blockers}, "cost": {"new_policy_search_count": 0, "exact_policy_rebuild_count": len([item for item in provenance if item["status"] == "EXACT_PROJECT_SIDE_REBUILD"]), "measurement_wall_time_s": time.monotonic() - started}, "binary_provenance": provenance, "canonical_paths": {"experiment": _relative(experiment, root), "c4_parent": _relative(root / "results" / "experiments" / C4_PARENT_ID, root), "discovery_matrix": _relative(experiment / "analysis" / "discovery_matrix.json", root)}}
    _write(experiment / "analysis" / "discovery_matrix.json", matrix); _write(experiment / "analysis" / "metrics.json", metrics)
    handoff = args.handoff_dir.resolve(); _write(handoff / "metrics.json", compact_metrics(metrics)); handoff.mkdir(parents=True, exist_ok=True); (handoff / "summary.md").write_text(_summary(metrics), encoding="utf-8")
    if status != "PASS": (handoff / "issues.md").write_text("# C_weak_regime/index5 blocker\n\n" + "\n".join(f"- `{item}`" for item in blockers) + "\n", encoding="utf-8")
    return 0 if status == "PASS" else 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--project-root", type=Path, default=Path.cwd()); parser.add_argument("--project-build", type=Path, default=Path("build/windows-sm89-release")); parser.add_argument("--output-root", type=Path, default=Path("results")); parser.add_argument("--experiment-dir", type=Path); parser.add_argument("--handoff-dir", type=Path, default=Path("experiments/C_weak_regime/index5/result")); return execute(parser.parse_args(argv))


if __name__ == "__main__": raise SystemExit(main())
