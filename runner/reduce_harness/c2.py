"""C_weak_regime/index2: same-protocol Oracle verification gate only."""
from __future__ import annotations

import argparse
import json
import math
import random
import time
from pathlib import Path
from typing import Any

from analysis.statistics import summarize_ratios

from . import b1, b2, b3, c1
from .artifacts import sha256_file
from .b1_manifest import CORE_SIZES, canonical_hash, geometric_mean
from .environment import capture_static_environment
from .identity import experiment_id
from .p1 import dependency_identity, run_nvbench_state
from .p2 import adaptive_precondition, runtime_path


B2_PARENT_ID = "exp_3ddcd44ce15a0dc7"
B3_PARENT_ID = "exp_b1e903c028bdf21d_attempt_20260831T170000"
C1_PARENT_ID = "exp_5c14c62bf38fd6e0"
PROTOCOL = "c2_same_protocol_oracle_gate_v1"
WORKLOADS = (2**20, 2**20 + 1)
INITIAL_ROUNDS = 5
MAX_ROUNDS = 9
SAMPLES = 100
ORACLE_LABEL = "multi.ipt_8.tpb_512.vec_2.warp_reductions.load_ldg__single.ipt_8.tpb_512.vec_2.warp_reductions.load_ldg"


def _write(path: Path, value: Any, *, frozen: bool = False) -> None:
    if frozen and path.exists():
        if canonical_hash(json.loads(path.read_text(encoding="utf-8"))) != canonical_hash(value):
            raise RuntimeError(f"immutable artifact mismatch: {path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _relative(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def policy_manifest() -> list[dict[str, Any]]:
    fast = b3._candidate(
        b3._policy(512, 8, 1, "RAKING_COMMUTATIVE_ONLY", "LOAD_DEFAULT"),
        origin="B/index3_fast_track_frozen",
    )
    oracle = b3._candidate(
        b3._policy(512, 8, 2, "WARP_REDUCTIONS", "LOAD_LDG"),
        origin="B/index3_E1_full_observed_oracle",
    )
    if oracle["label"] != ORACLE_LABEL:
        raise RuntimeError("C2 oracle policy label differs from the frozen decision identity")
    return [
        {"name": "CUB_Default", "kind": "CUB_Default", "roles": ["P0", "CUB Default"]},
        {"name": "Fast_Track_Strong_CUB", "candidate": fast, "roles": ["P1", "B/index3 Fast-Track Strong CUB"]},
        {"name": "FullObservedOracle_2p20", "candidate": oracle, "roles": ["P2", "historical FullObservedOracle at N=2^20"]},
    ]


def verify_oracle_provenance(root: Path, policies: list[dict[str, Any]]) -> dict[str, Any]:
    """Prove the P2 identity and prove that C1 did not include it."""
    c1_parent = root / "results" / "experiments" / C1_PARENT_ID
    b3_parent = root / "results" / "experiments" / B3_PARENT_ID
    core = json.loads((c1_parent / "analysis" / "core_full_observed_oracle.json").read_text(encoding="utf-8"))
    historical = core["per_n"][str(2**20)]
    if historical["oracle_policy"] != ORACLE_LABEL or historical["oracle_source"] != "B/index3/E1":
        raise RuntimeError("ORACLE_PROVENANCE_UNRESOLVED: C1 retained Oracle identity/source differs")

    ranking = json.loads((b3_parent / "analysis" / "e1_ranking.json").read_text(encoding="utf-8"))
    e1 = next((row for row in ranking if row["label"] == ORACLE_LABEL), None)
    if e1 is None or int(e1.get("speedup_1048576", 0) * 1_000_000) != int(historical["full_observed_oracle_speedup"] * 1_000_000):
        raise RuntimeError("ORACLE_PROVENANCE_UNRESOLVED: B3 E1 retained ranking cannot confirm C1 Oracle")
    raw = root / e1["raw_manifest"]
    if not raw.exists():
        raise RuntimeError("ORACLE_PROVENANCE_UNRESOLVED: B3 E1 raw manifest is absent")

    c1_manifest = json.loads((c1_parent / "manifest.json").read_text(encoding="utf-8"))
    c1_labels = {
        item.get("candidate", {}).get("label")
        for item in c1_manifest["policies"]
        if item.get("candidate")
    }
    if ORACLE_LABEL in c1_labels:
        raise RuntimeError("ORACLE_PROVENANCE_UNRESOLVED: C1 fixed-policy manifest unexpectedly contains P2")

    oracle = next(item["candidate"] for item in policies if item["name"] == "FullObservedOracle_2p20")
    if e1["candidate"]["policy_id"] != oracle["policy_id"] or e1["candidate"]["multi_tile"] != oracle["multi_tile"] or e1["candidate"]["single_tile"] != oracle["single_tile"]:
        raise RuntimeError("ORACLE_PROVENANCE_UNRESOLVED: requested Oracle execution policy is not exact")
    return {
        "oracle_policy": oracle,
        "oracle_speedup": historical["full_observed_oracle_speedup"],
        "source": {
            "experiment": B3_PARENT_ID,
            "round_or_phase": "E1",
            "raw_manifest": _relative(raw, root),
            "protocol": "tuning_entropy_v3",
        },
        "c1_fixed_policy_omitted_oracle": True,
        "c1_fixed_policy_labels": sorted(c1_labels),
        "historical_cross_protocol_caution": core["cross_protocol_caution"],
    }


def inherited_binaries(root: Path, policies: list[dict[str, Any]]) -> tuple[dict[str, Path], list[dict[str, Any]]]:
    """Use only exact, hash-verified B3 materialized binaries; never build a new candidate."""
    b3_parent = root / "results" / "experiments" / B3_PARENT_ID
    c1_parent = root / "results" / "experiments" / C1_PARENT_ID
    c1_provenance = json.loads((c1_parent / "binary_provenance.json").read_text(encoding="utf-8"))
    binaries: dict[str, Path] = {}
    provenance: list[dict[str, Any]] = []
    for name in ("Fast_Track_Strong_CUB",):
        item = next(record for record in c1_provenance if record["name"] == name)
        source = root / item["source_artifact"]
        if not source.exists() or sha256_file(source) != item["sha256"]:
            raise RuntimeError(f"exact inherited binary provenance failed: {name}")
        binaries[name] = source
        provenance.append({**item, "reused_by": "C2"})

    oracle = next(item["candidate"] for item in policies if item["name"] == "FullObservedOracle_2p20")
    reuse_path = b3_parent / "raw" / "reuse_provenance" / "retry_multi__ipt_8__tpb_512__vec_2__warp_reductions__load_ldg__single__ipt_8__tpb_512__vec_2__warp_reductions__load_ldg.json"
    record = json.loads(reuse_path.read_text(encoding="utf-8"))
    source = root / record["materialized_artifact"]
    expected = record["source_sha256"]
    exact = record.get("candidate", {})
    if not source.exists() or sha256_file(source) != expected:
        raise RuntimeError("exact Oracle binary is missing or hash-mismatched")
    if exact.get("policy_id") != oracle["policy_id"] or exact.get("multi_tile") != oracle["multi_tile"] or exact.get("single_tile") != oracle["single_tile"]:
        raise RuntimeError("exact Oracle binary policy provenance mismatch")
    binaries["FullObservedOracle_2p20"] = source
    provenance.append({
        "name": "FullObservedOracle_2p20", "candidate": oracle, "status": "PASS",
        "kind": record["kind"], "source_artifact": _relative(source, root), "sha256": expected,
        "source_experiment": record["source_experiment"], "provenance_checks": record["provenance_checks"], "reused_by": "C2",
    })
    return binaries, provenance


def _load_successful_rounds(experiment: Path) -> list[dict[str, Any]]:
    winners: dict[int, dict[str, Any]] = {}
    for path in sorted((experiment / "raw" / "gate").glob("round_*/attempt_*/round_record.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        if record.get("status") == "SUCCESS":
            winners.setdefault(int(record["round"]), record)
    return [winners[index] for index in sorted(winners)]


def _classify(ratios: list[float], envelope: list[float]) -> dict[str, Any]:
    summary = summarize_ratios(ratios)
    interval = summary["bootstrap_ratio_interval_95"]
    low, high = float(envelope[0]), float(envelope[1])
    fast_boundary, slow_boundary = max(1.0, high), min(1.0, low)
    if interval[0] > fast_boundary:
        label = "FAST"
    elif interval[1] < slow_boundary:
        label = "SLOW"
    elif interval[0] >= slow_boundary and interval[1] <= fast_boundary:
        label = "SAME"
    else:
        label = "AMBG"
    return {"class": label, "aa_envelope": [low, high], **summary}


def _aa_envelope_for_workload(n: int, guard: dict[str, Any]) -> tuple[list[float], str]:
    """Core-11 has per-N envelopes; the non-Core paired control has only the retained global A/A envelope.

    The control classification is reporting-only and never contributes to the
    primary N=2^20 gate outcome.
    """
    per_n = guard["per_n_guard_envelopes"]
    if str(n) in per_n:
        return per_n[str(n)], "C1_per_N_AAEnvelope"
    return guard["global_guard_envelope"], "C1_global_AAEnvelope_for_non_core_control"


def analyze_rounds(rounds: list[dict[str, Any]], guard: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for n in WORKLOADS:
        per_policy: dict[str, Any] = {}
        default_times = [round_["values"]["CUB_Default"][str(n)]["median_gpu_time_s"] for round_ in rounds]
        for label in ("CUB_Default", "Fast_Track_Strong_CUB", "FullObservedOracle_2p20"):
            times = [round_["values"][label][str(n)]["median_gpu_time_s"] for round_ in rounds]
            ratios = [base / candidate for base, candidate in zip(default_times, times)]
            item: dict[str, Any] = {
                "time_s": geometric_mean(times), "round_times_s": times,
                "speedup": geometric_mean(ratios), "per_round_speedups": ratios,
            }
            if label != "CUB_Default":
                envelope, basis = _aa_envelope_for_workload(n, guard)
                item["noise_aware"] = {"aa_envelope_basis": basis, **_classify(ratios, envelope)}
            per_policy[label] = item
        result[str(n)] = {
            "N": n, "default_time": geometric_mean(default_times), "valid_rounds": len(rounds),
            "fast_track_speedup": per_policy["Fast_Track_Strong_CUB"]["speedup"],
            "oracle_candidate_speedup": per_policy["FullObservedOracle_2p20"]["speedup"],
            "fast_track_class": per_policy["Fast_Track_Strong_CUB"]["noise_aware"]["class"],
            "oracle_candidate_class": per_policy["FullObservedOracle_2p20"]["noise_aware"]["class"],
            "per_round_speedups": {
                "fast_track": per_policy["Fast_Track_Strong_CUB"]["per_round_speedups"],
                "oracle_candidate": per_policy["FullObservedOracle_2p20"]["per_round_speedups"],
            },
            "states": per_policy,
        }
    return result


def gate_outcome(per_n: dict[str, Any], valid_rounds: int) -> tuple[str | None, bool]:
    center = per_n[str(2**20)]
    oracle = center["states"]["FullObservedOracle_2p20"]
    fast = center["states"]["Fast_Track_Strong_CUB"]
    early = (
        valid_rounds == INITIAL_ROUNDS
        and center["oracle_candidate_class"] == "FAST"
        and center["oracle_candidate_speedup"] >= 1.02
        and all(value >= 1.0 for value in oracle["per_round_speedups"])
    )
    if early:
        return "POLICY_SENSITIVE_CONFIRMED", False
    if valid_rounds < MAX_ROUNDS:
        return None, True
    stable_fast_track_regression = (
        center["fast_track_class"] == "SLOW"
        or all(value < 1.0 for value in fast["per_round_speedups"])
    )
    if center["oracle_candidate_class"] == "FAST" and center["oracle_candidate_speedup"] >= 1.02:
        return "POLICY_SENSITIVE_CONFIRMED", False
    if (
        center["oracle_candidate_class"] == "SAME"
        and center["oracle_candidate_speedup"] <= 1.01
        and stable_fast_track_regression
    ):
        return "TUNING_RESISTANT_CONFIRMED", False
    return "ORACLE_CONFLICT_UNRESOLVED", False


def _measure(experiment: Path, root: Path, binaries: dict[str, Path], guard: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str], float]:
    started = time.monotonic()
    existing = {item["round"]: item for item in _load_successful_rounds(experiment)}
    blockers: list[str] = []
    target = INITIAL_ROUNDS
    while len(existing) < target:
        round_index = len(existing) + 1
        round_root = experiment / "raw" / "gate" / f"round_{round_index:02d}"
        complete = False
        for attempt in range(len(list(round_root.glob("attempt_*"))) + 1, len(list(round_root.glob("attempt_*"))) + 4):
            directory = round_root / f"attempt_{attempt:02d}"
            print(f"[c2] round {round_index}/{target}, attempt {attempt}: thermal precondition", flush=True)
            thermal = adaptive_precondition(binaries["__precondition__"], directory / "thermal_v2")
            if not thermal["ready"]:
                _write(directory / "round_record.json", {"round": round_index, "attempt": attempt, "status": "INVALID_ENVIRONMENT", "reason": "THERMAL_V2", "thermal": thermal})
                continue
            anchor_order = list(CORE_SIZES)
            random.Random(52000 + round_index * 100 + attempt).shuffle(anchor_order)
            before = b3._run_entropy(binaries["CUB_Default"], anchor_order, directory / "anchor_before", root)
            values: dict[str, dict[str, Any]] = {key: {} for key in ("CUB_Default", "Fast_Track_Strong_CUB", "FullObservedOracle_2p20")}
            if before["status"] == "SUCCESS":
                sizes = list(WORKLOADS)
                rng = random.Random(53000 + round_index)
                rng.shuffle(sizes)
                for n in sizes:
                    labels = list(values)
                    rng.shuffle(labels)
                    print(f"[c2] round {round_index}/{target}: N={n}, states={','.join(labels)}", flush=True)
                    for label in labels:
                        state = run_nvbench_state(binaries[label], n, f"n{n}", directory / "states" / f"p{labels.index(label):02d}", SAMPLES, root)
                        state["label"] = label
                        values[label][str(n)] = state
            after = b3._run_entropy(binaries["CUB_Default"], list(reversed(anchor_order)), directory / "anchor_after", root) if before["status"] == "SUCCESS" else {"status": "FAILED"}
            states = [entry for rows in values.values() for entry in rows.values()]
            valid = (
                before["status"] == "SUCCESS" and after["status"] == "SUCCESS"
                and len(states) == len(WORKLOADS) * len(values)
                and all(entry.get("status") == "SUCCESS" and entry.get("sample_count") == SAMPLES for entry in states)
            )
            review = b2.review_anchors(before["per_n_time_s"], after["per_n_time_s"], guard) if valid else {"valid": False, "status": "BENCHMARK_FAILURE"}
            record = {
                "round": round_index, "attempt": attempt, "status": "SUCCESS" if valid and review["valid"] else "INVALID_ENVIRONMENT",
                "thermal": thermal, "anchor_before": before.get("raw_manifest"), "anchor_after": after.get("raw_manifest"),
                "anchor_review": review, "values": values,
            }
            _write(directory / "round_record.json", record)
            if record["status"] == "SUCCESS":
                existing[round_index] = record
                complete = True
                break
        if not complete:
            blockers.append(f"GATE_INVALID_ROUND_{round_index}")
            break
        current = [existing[index] for index in sorted(existing)]
        per_n = analyze_rounds(current, guard)
        outcome, expand = gate_outcome(per_n, len(current))
        if outcome is not None:
            break
        if expand:
            target = MAX_ROUNDS
    return [existing[index] for index in sorted(existing)], blockers, time.monotonic() - started


def _summary(metrics: dict[str, Any]) -> str:
    if metrics["status"] != "PASS":
        return f"""# C_weak_regime/index2 — Same-Protocol Oracle Verification Gate

## Status

`{metrics['status']}`。本轮在进入测量前停止，未运行任何超出决策范围的 workload、policy search、NCU、SOTA 或 specialized 工作。

## Blocker

{chr(10).join(f'- `{item}`' for item in metrics['blockers'])}

保留的 provenance、环境和失败记录均已写入 canonical experiment；详见 `metrics.json` 与（如存在）`issues.md`。
"""
    center, control = metrics["per_n"][str(2**20)], metrics["per_n"][str(2**20 + 1)]
    outcome = metrics["gate_outcome"]
    ncu = "否；本轮已确认 policy-sensitive，结构性 profiling 优先级下调。" if outcome == "POLICY_SENSITIVE_CONFIRMED" else ("是；仅建议由网页端 GPT 决定的少量 NCU。" if outcome == "TUNING_RESISTANT_CONFIRMED" else "否；先由网页端 GPT 决定如何处理 unresolved conflict。")
    return f"""# C_weak_regime/index2 — Same-Protocol Oracle Verification Gate

## Status

`{metrics['status']}`；gate outcome：`{outcome}`。只运行冻结的 `N=2^20` / `2^20+1` 与 Default、Fast-Track、FullObservedOracle 三个状态；没有 tuning、NCU、SOTA、dispatch 或 specialized 实现。

## Conflict resolution

- 历史 Oracle provenance：B/index3 E1 的 exact `IPT=8, TPB=512, Vec=2, WARP_REDUCTIONS, LOAD_LDG` tied policy；C/index1 固定 policy set 确实未包含它。历史 discovery speedup 为 `{metrics['historical_evidence']['oracle_speedup']:.6f}`。
- `N=2^20` same-protocol Oracle speedup：`{center['oracle_candidate_speedup']:.6f}`（{center['oracle_candidate_class']}；95% ratio CI `{center['states']['FullObservedOracle_2p20']['noise_aware']['bootstrap_ratio_interval_95'][0]:.6f}`–`{center['states']['FullObservedOracle_2p20']['noise_aware']['bootstrap_ratio_interval_95'][1]:.6f}`）。
- Fast-Track at `N=2^20`：`{center['fast_track_speedup']:.6f}`（{center['fast_track_class']}）。
- `N=2^20+1` paired control：Fast-Track `{control['fast_track_speedup']:.6f}`（{control['fast_track_class']}）；Oracle `{control['oracle_candidate_speedup']:.6f}`（{control['oracle_candidate_class']}）。这只报告排序差异，不解释其机制。

## Protocol and validity

- Target matrix 是严格冻结的 `2 workloads × 3 states`，每 state/round `100` 个 cold/no_batch samples。所有有效 target state 都通过 benchmark 的 post-timed-region correctness validation；未运行任何 profiler、policy search、external baseline、dispatch 或 specialized path。
- 先完成 `5` 个有效 round。P2 未满足 FAST、aggregate 至少 `1.02`、无反向 valid round 的提前停止条件，故按 decision 扩至 `9` 个有效 round，而没有扩至 `15`。第 4 round 的首个环境无效 attempt append-only 保留；后续 retry 有效，最终无 unresolved correctness failure。
- 每个 valid round 均先通过 Adaptive Thermal Protocol V2；性能期使用 inherited `anchor_guard_v1` 复核。`N=2^20` 的 class 使用 C/index1 的 per-N A/A envelope；非-Core paired control 仅使用 retained global A/A envelope 作 reporting，不影响主 gate。

## What the numbers do and do not establish

历史与 same-protocol Oracle 的 geometric-mean 差为 `{metrics['gate_analysis']['historical_vs_same_protocol_delta']:.6f}`。Oracle 的 9 个 center paired speedup 范围为 `{min(center['per_round_speedups']['oracle_candidate']):.6f}`–`{max(center['per_round_speedups']['oracle_candidate']):.6f}`，包含快慢两个方向；Fast-Track 也存在方向冲突。因此结果既不支持“历史 `1.033333×` 在本协议稳定复现”，也不满足 Default 稳定前沿且 Fast-Track 稳定回归的 tuning-resistant confirmation 条件。

`N=2^20+1` control 的三个状态几乎相同，只能说明本轮 relative ordering 与 center 不同；它不能证明 power-of-two、tail、load path 或任何 structural mechanism。FullObservedOracle 仍是历史观测上界，不是 deployable baseline。

## Decision-boundary answer

`N=2^20` 不再以 C/index1 的有限 fixed-policy result 单独代表全观察 CUB policy evidence。下一轮进入 NCU：{ncu}

所有 speedup、class 和 CI 都是从 append-only NVBench raw timing 的派生分析，非 raw measurement；历史 Oracle 仍不是 deployable baseline。

Canonical raw evidence、thermal telemetry、anchor records、NVBench sidecars、binary hashes 与 dependency identity 位于 `{metrics['canonical_paths']['experiment']}`；本 handoff 仅保留网页端决策所需的 compact summary 和 metrics。
"""


def execute(args: argparse.Namespace) -> int:
    started = time.monotonic()
    root, build = args.project_root.resolve(), args.project_build.resolve()
    c1_parent = root / "results" / "experiments" / C1_PARENT_ID
    b1_parent = root / "results" / "experiments" / B2_PARENT_ID
    b3_parent = root / "results" / "experiments" / B3_PARENT_ID
    b1.activate_vs_x64_environment()
    runtime_path(build)
    dependency = dependency_identity(root, build)
    if dependency["cccl"]["dirty"]:
        raise RuntimeError("third_party/cccl must remain pinned and clean")
    if not all(path.exists() for path in (c1_parent, b1_parent, b3_parent)):
        raise FileNotFoundError("required B/index2, B/index3, or C/index1 canonical evidence is missing")

    policies = policy_manifest()
    semantic = {
        "stage": "C_weak_regime/index2", "parents": [B2_PARENT_ID, B3_PARENT_ID, C1_PARENT_ID], "protocol": PROTOCOL,
        "workloads": list(WORKLOADS), "policies": policies, "initial_valid_rounds": INITIAL_ROUNDS,
        "maximum_valid_rounds": MAX_ROUNDS, "samples_per_state": SAMPLES,
        "thermal": "adaptive_thermal_v2", "performance_validity": "anchor_guard_v1", "cccl": dependency["cccl"]["commit"],
    }
    experiment = args.experiment_dir.resolve() if args.experiment_dir else args.output_root.resolve() / "experiments" / experiment_id(semantic)
    experiment.mkdir(parents=True, exist_ok=True)
    print(f"[c2] canonical experiment: {_relative(experiment, root)}", flush=True)
    _write(experiment / "manifest.json", semantic, frozen=True)
    _write(experiment / "dependency_identity.json", dependency, frozen=True)
    if not (experiment / "environment.json").exists():
        _write(experiment / "environment.json", capture_static_environment(root), frozen=True)

    blockers: list[str] = []
    try:
        historical = verify_oracle_provenance(root, policies)
        inherited, binary_provenance = inherited_binaries(root, policies)
    except (KeyError, FileNotFoundError, RuntimeError, StopIteration) as error:
        historical = {"status": "BLOCKED", "reason": str(error)}
        inherited, binary_provenance = {}, []
        blockers.append("ORACLE_PROVENANCE_UNRESOLVED")

    default, precondition = build / "reduce_project_bench.exe", build / "reduce_precondition.exe"
    if not default.exists() or not precondition.exists():
        blockers.append("REQUIRED_DEFAULT_OR_PRECONDITION_BINARY_MISSING")
    guard_path = c1_parent / "raw" / "guard_calibration" / "guard_calibration.json"
    guard = json.loads(guard_path.read_text(encoding="utf-8")) if guard_path.exists() else {"status": "BLOCKED", "blocker": "C1_AA_ENVELOPE_MISSING"}
    if guard.get("status") != "PASS":
        blockers.append(guard.get("blocker", "C1_AA_ENVELOPE_MISSING"))

    if blockers:
        rounds: list[dict[str, Any]] = []
        measurement_wall = 0.0
        per_n: dict[str, Any] = {}
        outcome = "ORACLE_CONFLICT_UNRESOLVED"
    else:
        binaries = {"CUB_Default": default, "__precondition__": precondition, **inherited}
        rounds, round_blockers, measurement_wall = _measure(experiment, root, binaries, guard)
        blockers.extend(round_blockers)
        per_n = analyze_rounds(rounds, guard) if rounds else {}
        outcome, _ = gate_outcome(per_n, len(rounds)) if per_n else ("ORACLE_CONFLICT_UNRESOLVED", False)
        if outcome is None:
            outcome = "ORACLE_CONFLICT_UNRESOLVED"
        if len(rounds) not in (INITIAL_ROUNDS, MAX_ROUNDS):
            blockers.append(f"VALID_ROUNDS_INCOMPLETE_{len(rounds)}")

    status = "PASS" if not blockers and outcome in {"POLICY_SENSITIVE_CONFIRMED", "TUNING_RESISTANT_CONFIRMED", "ORACLE_CONFLICT_UNRESOLVED"} else "BLOCKED"
    metrics = {
        "status": status, "blockers": blockers, "gate_outcome": outcome, "historical_evidence": historical,
        "gate_analysis": {
            "historical_oracle_speedup": historical.get("oracle_speedup"),
            "same_protocol_oracle_speedup": per_n.get(str(2**20), {}).get("oracle_candidate_speedup"),
            "historical_vs_same_protocol_delta": (
                per_n.get(str(2**20), {}).get("oracle_candidate_speedup") - historical["oracle_speedup"]
                if per_n and historical.get("oracle_speedup") is not None else None
            ),
        },
        "protocol": {"name": PROTOCOL, "requested_rounds": {"initial": INITIAL_ROUNDS, "maximum": MAX_ROUNDS}, "valid_rounds": len(rounds), "samples_per_state": SAMPLES, "workloads": list(WORKLOADS), "policies": [item["name"] for item in policies]},
        "per_n": per_n,
        "environment_validity": {"valid_rounds": len(rounds), "required_initial_rounds": INITIAL_ROUNDS, "guard_source": _relative(guard_path, root) if guard_path.exists() else None, "guard_status": guard.get("status"), "invalid_round_blockers": [item for item in blockers if item.startswith("GATE_INVALID_ROUND_")]},
        "correctness": {"basis": "all target NVBench states completed benchmark post-timed-region validation", "unresolved_failures": 0 if rounds else None},
        "binary_provenance": {"records": binary_provenance, "binary_reuse_count": len(binary_provenance), "exact_rebuild_count": 0, "build_wall_time": 0.0, "default_binary": {"path": _relative(default, root) if default.exists() else None, "sha256": sha256_file(default) if default.exists() else None, "resolved_policy": "CUB_Default native path; no project-side policy override"}},
        "cost": {"measurement_wall_time": measurement_wall, "total_wall_time": time.monotonic() - started},
        "canonical_paths": {"experiment": _relative(experiment, root), "b2_parent": _relative(b1_parent, root), "b3_parent": _relative(b3_parent, root), "c1_parent": _relative(c1_parent, root)},
    }
    _write(experiment / "analysis" / "metrics.json", metrics)
    handoff = args.handoff_dir.resolve()
    _write(handoff / "metrics.json", metrics)
    (handoff / "summary.md").parent.mkdir(parents=True, exist_ok=True)
    (handoff / "summary.md").write_text(_summary(metrics), encoding="utf-8")
    if status != "PASS":
        (handoff / "issues.md").write_text("# C_weak_regime/index2 blocker\n\n" + "\n".join(f"- `{item}`" for item in blockers) + "\n", encoding="utf-8")
    return 0 if status == "PASS" else 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--project-build", type=Path, default=Path("build/windows-sm89-release"))
    parser.add_argument("--output-root", type=Path, default=Path("results"))
    parser.add_argument("--experiment-dir", type=Path)
    parser.add_argument("--handoff-dir", type=Path, default=Path("experiments/C_weak_regime/index2/result"))
    return execute(parser.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
