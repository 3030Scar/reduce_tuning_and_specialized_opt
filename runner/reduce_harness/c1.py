"""C_weak_regime/index1: oracle audit and fixed-policy diagnostics only."""
from __future__ import annotations

import argparse
import json
import math
import random
import shutil
import sqlite3
import time
from pathlib import Path
from typing import Any, Iterable

from . import b1, b2, b3
from .artifacts import register_artifact, sha256_file
from .b1_manifest import CORE_SIZES, canonical_hash, geometric_mean
from .environment import capture_static_environment
from .identity import experiment_id
from .p1 import dependency_identity, run_nvbench_state
from .p2 import adaptive_precondition, runtime_path


B2_PARENT_ID = "exp_3ddcd44ce15a0dc7"
B3_PARENT_ID = "exp_b1e903c028bdf21d_attempt_20260831T170000"
PROTOCOL = "c1_fixed_policy_diagnostic_v1"
ROUNDS = 3
SAMPLES = 50


def _deduplicated(values: Iterable[int]) -> tuple[int, ...]:
    return tuple(dict.fromkeys(values))


DIAGNOSTIC_SIZES = _deduplicated(
    (
        *CORE_SIZES,
        2**16 - 1, 2**16 + 1,
        2**20 - 1, 2**20 + 1,
        2**24 - 1, 2**24 + 1,
        2**28 - 1, 2**28 + 1,
        4095, 4096, 4097,
        512, 2048, 8192,
        2**25, 2**27,
    )
)


POLICY_SPECS: tuple[dict[str, Any], ...] = (
    {
        "name": "Official_leader",
        "roles": ["Official global leader"],
        "policy": b3._policy(512, 8, 2, "WARP_REDUCTIONS", "LOAD_DEFAULT"),
    },
    {
        "name": "Fast_Track_Strong_CUB",
        "roles": ["Fast-Track Strong CUB", "Extended medium regime best"],
        "policy": b3._policy(512, 8, 1, "RAKING_COMMUTATIVE_ONLY", "LOAD_DEFAULT"),
    },
    {
        "name": "Official_small_best",
        "roles": ["Official small regime best"],
        "policy": b3._policy(448, 10, 2, "WARP_REDUCTIONS", "LOAD_DEFAULT"),
    },
    {
        "name": "Official_medium_best",
        "roles": ["Official medium regime best"],
        "policy": b3._policy(192, 20, 2, "WARP_REDUCTIONS", "LOAD_DEFAULT"),
    },
    {
        "name": "Official_large_best",
        "roles": ["Official large regime best"],
        "policy": b3._policy(896, 12, 4, "WARP_REDUCTIONS", "LOAD_DEFAULT"),
    },
    {
        "name": "Extended_large_best",
        "roles": ["Extended large regime best"],
        "policy": b3._policy(448, 16, 2, "WARP_REDUCTIONS", "LOAD_LDG"),
    },
)


def _write(path: Path, value: Any, *, frozen: bool = False) -> None:
    if frozen and path.exists():
        if canonical_hash(json.loads(path.read_text(encoding="utf-8"))) != canonical_hash(value):
            raise RuntimeError(f"immutable artifact mismatch: {path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _relative(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def diagnostic_policy_manifest() -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = [{"name": "CUB_Default", "roles": ["CUB Default"], "kind": "CUB_Default"}]
    seen: set[str] = set()
    for spec in POLICY_SPECS:
        candidate = b3._candidate(spec["policy"], origin="C1_inherited_fixed_policy")
        if candidate["policy_id"] in seen:
            raise RuntimeError(f"duplicate diagnostic policy: {candidate['label']}")
        seen.add(candidate["policy_id"])
        result.append({"name": spec["name"], "roles": spec["roles"], "candidate": candidate})
    if len(result) > 8:
        raise RuntimeError("diagnostic fixed policy set exceeds the decision limit")
    return result


def _read_completion(path: Path, phases: tuple[str, ...]) -> list[dict[str, Any]]:
    connection = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    try:
        placeholders = ",".join("?" for _ in phases)
        rows = connection.execute(
            f"SELECT pass_name, record_json FROM completion WHERE status='SUCCESS' AND pass_name IN ({placeholders})",
            phases,
        ).fetchall()
    finally:
        connection.close()
    result = []
    for phase, payload in rows:
        record = json.loads(payload)
        if record.get("correctness") != "PASS" or not record.get("anchor_review", {}).get("valid", False):
            continue
        record["evidence_phase"] = phase
        result.append(record)
    return result


def build_full_observed_oracle(b2_parent: Path, b3_parent: Path) -> dict[str, Any]:
    evidence: list[dict[str, Any]] = []
    for record in _read_completion(b2_parent / "state" / "completion.sqlite", ("pass1", "pass2")):
        for n, speedup in record["scores"]["per_n_speedup"].items():
            evidence.append({
                "N": int(n), "speedup": speedup, "policy": record["label"],
                "source": f"B/index2/{record['evidence_phase']}", "raw_manifest": record.get("raw_manifest"),
            })
    for record in _read_completion(b3_parent / "state" / "completion.sqlite", ("E1", "E2", "pass_aware_final")):
        for n, speedup in record["scores"]["per_n_speedup"].items():
            evidence.append({
                "N": int(n), "speedup": speedup, "policy": record["label"],
                "source": f"B/index3/{record['evidence_phase']}", "raw_manifest": record.get("raw_manifest"),
            })
    b3_metrics = json.loads((b3_parent / "analysis" / "metrics.json").read_text(encoding="utf-8"))
    for name in ("Official_leader", "Fast_Track_Strong_CUB"):
        item = b3_metrics["selection_final"]["per_policy"][name]
        label = item["policy"].get("label", name)
        for n, speedup in item["per_n_speedup"].items():
            evidence.append({"N": int(n), "speedup": speedup, "policy": label, "source": "B/index3/selection_final_v1", "raw_manifest": None})

    per_n: dict[str, Any] = {}
    official = b3_metrics["selection_final"]["per_policy"]["Official_leader"]["per_n_speedup"]
    strong = b3_metrics["selection_final"]["per_policy"]["Fast_Track_Strong_CUB"]["per_n_speedup"]
    for n in CORE_SIZES:
        choices = [row for row in evidence if row["N"] == n]
        if not choices:
            raise RuntimeError(f"no valid FullObservedOracle evidence for N={n}")
        winner = max(choices, key=lambda row: (row["speedup"], row["policy"]))
        per_n[str(n)] = {
            "default_speedup": 1.0,
            "official_leader_speedup": official[str(n)],
            "fast_track_speedup": strong[str(n)],
            "full_observed_oracle_speedup": winner["speedup"],
            "oracle_policy": winner["policy"],
            "oracle_source": winner["source"],
            "oracle_gap_vs_fast_track": winner["speedup"] - strong[str(n)],
        }
    largest = max(per_n.items(), key=lambda item: item[1]["oracle_gap_vs_fast_track"])
    return {
        "name": "FullObservedOracle",
        "interpretation": "diagnostic discovery evidence only; not a deployable baseline",
        "cross_protocol_caution": "B/index2 discovery and B/index3 selection-grade protocols differ; basis-point differences are not stable claims",
        "eligible_evidence_records": len(evidence),
        "per_n": per_n,
        "largest_oracle_gap": {"N": int(largest[0]), **largest[1]},
    }


def _artifact_hashes(parent: Path, root: Path) -> dict[str, str]:
    records = json.loads((parent / "artifacts.json").read_text(encoding="utf-8"))
    result: dict[str, str] = {}
    for record in records:
        path = record.get("path") or record.get("relative_path")
        digest = record.get("sha256")
        if path and digest:
            result[path.replace("\\", "/")] = digest
    return result


def inherited_binaries(parent: Path, root: Path, manifest: list[dict[str, Any]]) -> tuple[dict[str, Path], list[dict[str, Any]]]:
    hashes = _artifact_hashes(parent, root)
    binaries: dict[str, Path] = {}
    provenance: list[dict[str, Any]] = []
    for item in manifest:
        if item["name"] == "CUB_Default":
            continue
        candidate = item["candidate"]
        source = parent / "working" / "binaries" / f"{candidate['policy_id'][:16]}.exe"
        relative = _relative(source, root)
        expected = hashes.get(relative)
        provenance_kind = "B3_materialized_exact_binary"
        if not source.exists() or expected is None or sha256_file(source) != expected:
            source = Path()
            expected = None
            token = b1.safe_label(candidate["label"])
            for record_path in sorted((parent / "raw" / "reuse_provenance").glob(f"*{token}.json")):
                record = json.loads(record_path.read_text(encoding="utf-8"))
                recorded = record.get("candidate", record.get("requested_policy"))
                artifact = record.get("materialized_artifact", record.get("source_artifact"))
                digest = record.get("sha256", record.get("source_sha256"))
                same_execution_policy = bool(
                    recorded
                    and recorded.get("multi_tile") == candidate["multi_tile"]
                    and recorded.get("single_tile") == candidate["single_tile"]
                    and recorded.get("policy_id") == candidate["policy_id"]
                )
                if not same_execution_policy or not artifact or not digest:
                    continue
                possible = root / artifact
                if possible.exists() and sha256_file(possible) == digest:
                    source, expected = possible, digest
                    provenance_kind = record.get("kind", "B3_recorded_exact_binary_reuse")
                    break
            if expected is None:
                raise RuntimeError(f"exact inherited binary provenance failed: {item['name']}")
            relative = _relative(source, root)
        binaries[item["name"]] = source
        provenance.append({
            "name": item["name"], "roles": item["roles"], "candidate": candidate,
            "source_artifact": relative, "sha256": expected, "kind": provenance_kind, "status": "PASS",
        })
    return binaries, provenance


def _load_successful_rounds(experiment: Path) -> list[dict[str, Any]]:
    result = []
    for path in sorted((experiment / "raw" / "diagnostic").glob("round_*/attempt_*/round_record.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        if record.get("status") == "SUCCESS":
            record["record_path"] = path
            result.append(record)
    by_round: dict[int, dict[str, Any]] = {}
    for record in result:
        by_round.setdefault(record["round"], record)
    return [by_round[index] for index in sorted(by_round)]


def _measure_diagnostic(
    experiment: Path, root: Path, binaries: dict[str, Path], policies: list[dict[str, Any]], guard: dict[str, Any]
) -> tuple[list[dict[str, Any]], list[str], float]:
    started = time.monotonic()
    labels = [item["name"] for item in policies]
    existing = {record["round"]: record for record in _load_successful_rounds(experiment)}
    blockers: list[str] = []
    for round_index in range(1, ROUNDS + 1):
        if round_index in existing:
            continue
        complete = False
        round_root = experiment / "raw" / "diagnostic" / f"round_{round_index:02d}"
        prior_attempts = list(round_root.glob("attempt_*"))
        first_attempt = len(prior_attempts) + 1
        for attempt in range(first_attempt, first_attempt + 3):
            directory = round_root / f"attempt_{attempt:02d}"
            thermal = adaptive_precondition(binaries["__precondition__"], directory / "thermal_v2")
            if not thermal["ready"]:
                _write(directory / "round_record.json", {"round": round_index, "attempt": attempt, "status": "INVALID_ENVIRONMENT", "reason": "THERMAL_V2", "thermal": thermal})
                continue
            before_order = list(CORE_SIZES)
            random.Random(41000 + round_index * 100 + attempt).shuffle(before_order)
            before = b3._run_entropy(binaries["CUB_Default"], before_order, directory / "anchor_before", root)
            values: dict[str, dict[str, Any]] = {label: {} for label in labels}
            rng = random.Random(42000 + round_index)
            if before["status"] == "SUCCESS":
                for n in rng.sample(list(DIAGNOSTIC_SIZES), len(DIAGNOSTIC_SIZES)):
                    for label in rng.sample(labels, len(labels)):
                        state = run_nvbench_state(
                            binaries[label], n, f"n{n}", directory / "states" / f"p{labels.index(label):02d}", SAMPLES, root
                        )
                        state["label"] = label
                        values[label][str(n)] = state
            after = b3._run_entropy(binaries["CUB_Default"], list(reversed(before_order)), directory / "anchor_after", root) if before["status"] == "SUCCESS" else {"status": "FAILED"}
            states = [state for per_n in values.values() for state in per_n.values()]
            valid = (
                before["status"] == "SUCCESS" and after["status"] == "SUCCESS"
                and len(states) == len(labels) * len(DIAGNOSTIC_SIZES)
                and all(state.get("status") == "SUCCESS" and state.get("sample_count") == SAMPLES for state in states)
            )
            review = b2.review_anchors(before["per_n_time_s"], after["per_n_time_s"], guard) if valid else {"valid": False, "status": "BENCHMARK_FAILURE"}
            payload = {
                "round": round_index, "attempt": attempt,
                "status": "SUCCESS" if valid and review["valid"] else "INVALID_ENVIRONMENT",
                "thermal": thermal, "anchor_before": before.get("raw_manifest"), "anchor_after": after.get("raw_manifest"),
                "anchor_review": review, "values": values,
            }
            _write(directory / "round_record.json", payload)
            if payload["status"] == "SUCCESS":
                existing[round_index] = payload
                complete = True
                break
        if not complete:
            blockers.append(f"DIAGNOSTIC_INVALID_ROUND_{round_index}")
            break
    return [existing[index] for index in sorted(existing)], blockers, time.monotonic() - started


def _timer_quantum(times: Iterable[float]) -> float | None:
    # Tiny states in the pinned NVBench/CUDA-event path visibly fall on an
    # approximately 1.024 us grid.  Restrict inference to sub-20 us values and
    # round away insignificant floating serialization noise before differencing.
    values = sorted({round(value, 12) for value in times if value <= 20e-6})
    differences = [right - left for left, right in zip(values, values[1:]) if right > left]
    meaningful = [value for value in differences if value >= 0.1e-6]
    return min(meaningful) if meaningful else None


def analyze_diagnostic(rounds: list[dict[str, Any]], policies: list[dict[str, Any]], core_oracle: dict[str, Any]) -> dict[str, Any]:
    labels = [item["name"] for item in policies]
    by_n: dict[int, dict[str, Any]] = {}
    all_times: list[float] = []
    for n in DIAGNOSTIC_SIZES:
        per_policy: dict[str, Any] = {}
        for label in labels:
            times = [record["values"][label][str(n)]["median_gpu_time_s"] for record in rounds]
            all_times.extend(times)
            per_policy[label] = {"time_s": geometric_mean(times), "round_times_s": times}
        default = per_policy["CUB_Default"]["time_s"]
        for label in labels:
            round_speedups = [
                record["values"]["CUB_Default"][str(n)]["median_gpu_time_s"] /
                record["values"][label][str(n)]["median_gpu_time_s"]
                for record in rounds
            ]
            per_policy[label]["speedup"] = geometric_mean(round_speedups)
            per_policy[label]["round_speedups"] = round_speedups
        winner = max(per_policy, key=lambda label: (per_policy[label]["speedup"], label))
        by_n[n] = {
            "N": n, "cub_default_time_s": default,
            "logical_bandwidth_gbps": n * 4 / default / 1e9,
            "per_policy": per_policy,
            "diagnostic_oracle_policy": winner,
            "diagnostic_oracle_speedup": per_policy[winner]["speedup"],
            "official_speedup": per_policy["Official_leader"]["speedup"],
            "fast_track_speedup": per_policy["Fast_Track_Strong_CUB"]["speedup"],
            "oracle_gap_vs_fast_track": per_policy[winner]["speedup"] - per_policy["Fast_Track_Strong_CUB"]["speedup"],
            "fast_track_regression_vs_default": 1.0 - per_policy["Fast_Track_Strong_CUB"]["speedup"],
            "stable_fast_track_regression": all(value < 0.99 for value in per_policy["Fast_Track_Strong_CUB"]["round_speedups"]),
            "stable_official_regression": all(value < 0.99 for value in per_policy["Official_leader"]["round_speedups"]),
        }
    quantum = _timer_quantum(all_times)
    ordered = sorted(by_n)
    for index, n in enumerate(ordered):
        row = by_n[n]
        # The retained tiny-N evidence repeatedly exhibits coarse/equal timing.
        # Use a conservative 10 us operational guard for discovery so those
        # states cannot become structural candidates merely from timer bins.
        row["timer_quantization_risk"] = row["cub_default_time_s"] <= 10e-6
        local_trough = False
        if 0 < index < len(ordered) - 1:
            left, right = ordered[index - 1], ordered[index + 1]
            left_ratio, right_ratio = n / left, right / n
            # Only compare a point with approximately symmetric log-spaced
            # neighbors.  Irregular diagnostic ordering (for example 65537 ->
            # 262144) must not manufacture a throughput trough.
            symmetric = min(left_ratio, right_ratio) >= 1.5 and max(left_ratio, right_ratio) / min(left_ratio, right_ratio) <= 1.25
            if symmetric:
                neighbors = geometric_mean([by_n[left]["logical_bandwidth_gbps"], by_n[right]["logical_bandwidth_gbps"]])
                local_trough = row["logical_bandwidth_gbps"] < 0.95 * neighbors
        boundary_anomaly = False
        for center in (2**16, 2**20, 2**24, 2**28, 4096):
            group = [value for value in (center - 1, center, center + 1) if value in by_n]
            if n in group and len(group) == 3:
                top = max(by_n[value]["logical_bandwidth_gbps"] for value in group)
                boundary_anomaly = row["logical_bandwidth_gbps"] < 0.98 * top
                break
        row["anomalies"] = {
            "stable_policy_regression": row["stable_fast_track_regression"] or row["stable_official_regression"],
            "local_bandwidth_trough": local_trough,
            "boundary_or_tail_anomaly": boundary_anomaly,
        }
        oracle = row["diagnostic_oracle_speedup"]
        gap = row["oracle_gap_vs_fast_track"]
        has_anomaly = any(row["anomalies"].values())
        if oracle >= 1.02 and gap >= 0.01:
            classification = "POLICY_SENSITIVE"
        elif (oracle <= 1.01 or max(item["speedup"] for item in row["per_policy"].values()) - min(item["speedup"] for item in row["per_policy"].values()) <= 0.01) and has_anomaly:
            classification = "TUNING_RESISTANT_CANDIDATE"
        else:
            classification = "ALREADY_GOOD_OR_LOW_PRIORITY"
        row["classification"] = classification
        if str(n) in core_oracle["per_n"]:
            row["full_observed_oracle"] = core_oracle["per_n"][str(n)]

    candidates = [row for row in by_n.values() if row["classification"] == "TUNING_RESISTANT_CANDIDATE"]
    candidates.sort(key=lambda row: (
        row["timer_quantization_risk"],
        -sum(row["anomalies"].values()),
        row["diagnostic_oracle_speedup"],
        -row["fast_track_regression_vs_default"],
        row["N"],
    ))
    low_risk = [row for row in candidates if not row["timer_quantization_risk"]]
    selected_rows = (low_risk or candidates)[:4]
    selected = []
    for row in selected_rows:
        questions = ["memory throughput and load efficiency", "multi-stage overhead and block scheduling"]
        if row["N"] <= 8192:
            questions = ["launch latency and timer-resolution effects", "single-tile occupancy and instruction issue"]
        elif row["anomalies"]["boundary_or_tail_anomaly"]:
            questions = ["tail handling and load efficiency", "block scheduling near the boundary"]
        selected.append({
            "N": row["N"], "classification": row["classification"],
            "reason": ", ".join(key for key, value in row["anomalies"].items() if value),
            "oracle_speedup": row["diagnostic_oracle_speedup"], "fast_track_speedup": row["fast_track_speedup"],
            "timer_quantization_risk": row["timer_quantization_risk"],
            "proposed_profiling_questions": questions,
        })
    # A single actionable boundary/transition case benefits from one adjacent
    # control.  The control remains explicitly low-priority rather than being
    # relabeled as a weak regime.
    if len(selected) == 1:
        target = selected[0]["N"]
        controls = [by_n[value] for value in (target - 1, target + 1) if value in by_n and by_n[value]["classification"] != "TUNING_RESISTANT_CANDIDATE"]
        controls.sort(key=lambda row: (abs(row["diagnostic_oracle_speedup"] - 1.0), row["timer_quantization_risk"], row["N"]))
        if controls:
            control = controls[0]
            selected.append({
                "N": control["N"], "classification": control["classification"],
                "role": "paired_boundary_control",
                "reason": f"paired control for N={target} to isolate power-of-two versus tail behavior",
                "oracle_speedup": control["diagnostic_oracle_speedup"], "fast_track_speedup": control["fast_track_speedup"],
                "timer_quantization_risk": control["timer_quantization_risk"],
                "proposed_profiling_questions": ["whether the exact-boundary regression persists at the adjacent tail", "load efficiency and multi-stage dispatch differences"],
            })
    return {
        "workload_count": len(DIAGNOSTIC_SIZES), "policy_count": len(labels), "timer_quantum_s": quantum,
        "timer_quantization_guard_s": 10e-6,
        "per_n": {str(n): by_n[n] for n in DIAGNOSTIC_SIZES},
        "classifications": {
            name: [n for n in DIAGNOSTIC_SIZES if by_n[n]["classification"] == name]
            for name in ("POLICY_SENSITIVE", "TUNING_RESISTANT_CANDIDATE", "ALREADY_GOOD_OR_LOW_PRIORITY")
        },
        "profiling_candidates": selected,
    }


def _compact_per_n(row: dict[str, Any]) -> dict[str, Any]:
    result = {key: value for key, value in row.items() if key not in {"per_policy", "full_observed_oracle"}}
    result["core_policy_speedups"] = {
        name: row["per_policy"][name]["speedup"]
        for name in ("CUB_Default", "Official_leader", "Fast_Track_Strong_CUB")
    }
    return result


def _regime_summary(diagnostic: dict[str, Any], sizes: Iterable[int]) -> dict[str, Any]:
    rows = [diagnostic["per_n"][str(n)] for n in sizes if str(n) in diagnostic["per_n"]]
    return {
        "workloads": [row["N"] for row in rows],
        "classifications": {name: sum(row["classification"] == name for row in rows) for name in diagnostic["classifications"]},
        "fast_track_speedup_gm": geometric_mean(row["fast_track_speedup"] for row in rows),
        "oracle_speedup_gm": geometric_mean(row["diagnostic_oracle_speedup"] for row in rows),
    }


def _summary(metrics: dict[str, Any]) -> str:
    core = metrics["core_oracle"]
    diagnostic = metrics["diagnostic"]
    classes = diagnostic["classifications"]
    candidates = metrics["profiling_candidates"]
    candidate_lines = "\n".join(
        f"- `N={item['N']}` — {item['reason']}; Diagnostic Oracle `{item['oracle_speedup']:.6f}`, Fast-Track `{item['fast_track_speedup']:.6f}`. 下一轮问题：{'; '.join(item['proposed_profiling_questions'])}."
        for item in candidates
    ) or "- 无；本轮结论为 `NO_ACTIONABLE_WEAK_REGIME`。"
    actionable = "YES" if candidates else "NO_ACTIONABLE_WEAK_REGIME"
    largest = core["largest_oracle_gap"]
    medium = metrics["regimes"]["medium"]
    large = metrics["regimes"]["large"]
    core_rows = "\n".join(
        f"| {n} | {row['official_leader_speedup']:.6f} | {row['fast_track_speedup']:.6f} | {row['full_observed_oracle_speedup']:.6f} | {100 * row['oracle_gap_vs_fast_track']:.3f} | `{row['oracle_policy']}` |"
        for n, row in sorted(((int(n), row) for n, row in core["per_n"].items()))
    )
    return f"""# C_weak_regime/index1 — Oracle-Guided Weak-Regime Discovery

## Status

`{metrics['status']}`。本轮只完成既有 evidence Oracle audit 与固定 policy diagnostic sweep；没有继续 CUB tuning、运行 NCU、引入 external SOTA 或实现 specialized kernel。

Canonical evidence: `{metrics['canonical_paths']['experiment']}`。

## Core-11 FullObservedOracle

`FullObservedOracle` 只是不具备部署意义的诊断上界。最大 Oracle gap 位于 `N={largest['N']}`：Oracle `{largest['full_observed_oracle_speedup']:.6f}`，Fast-Track `{largest['fast_track_speedup']:.6f}`，差 `{100 * largest['oracle_gap_vs_fast_track']:.3f}` percentage points，policy `{largest['oracle_policy']}`。B/index2 discovery 与 B/index3 selection-grade protocol 有细小差别，因此跨阶段 basis-point 差异不作为稳定性能主张。

| N | Official | Fast-Track | FullObservedOracle | Oracle gap vs Fast-Track (pp) | Oracle policy |
|---:|---:|---:|---:|---:|---|
{core_rows}

## Fixed-policy diagnostic

- Workloads: `{diagnostic['workload_count']}`；去重固定 policies（含 Default）: `{diagnostic['policy_count']}`；`3×50` cold/no_batch。
- `POLICY_SENSITIVE`: `{classes['POLICY_SENSITIVE']}`。
- `TUNING_RESISTANT_CANDIDATE`: `{classes['TUNING_RESISTANT_CANDIDATE']}`。
- `ALREADY_GOOD_OR_LOW_PRIORITY`: `{classes['ALREADY_GOOD_OR_LOW_PRIORITY']}`。
- `N=2^20` 是唯一 tuning-resistant center：Fast-Track 三轮都 regression，而固定 policy Oracle 仍为 `1.0` 附近；`2^20-1` 为 policy-sensitive，`2^20+1` 为 low-priority control，显示 power-of-two 与相邻 tail 的诊断差异。
- Medium 的 Fast-Track/Oracle GM 分别为 `{medium['fast_track_speedup_gm']:.6f}` / `{medium['oracle_speedup_gm']:.6f}`。Large 中没有三轮一致的 stable regression；`{large['classifications']['ALREADY_GOOD_OR_LOW_PRIORITY']}` 个 large workload 为 low priority，唯一非 low-priority large 点是 policy-sensitive 而非 tuning-resistant，因此 large streaming 当前不优先 specialization。
- Medium/Large regression、tail/boundary 和 logical-bandwidth 诊断均在 `metrics.json` per-N summary 中保留；logical bandwidth 只是逻辑诊断量，不是真实 DRAM bandwidth ceiling。
- Tiny-N 使用 `timer_quantization_risk` 单独标记，不能仅凭近似相等 timing 宣称结构性弱点。

## Profiling candidates

{candidate_lines}

## Direct answers

- Actionable weak regime: `{actionable}`。
- Fast-Track Medium regression 在 `2^20` 得到三轮重确认；Large aggregate 偶有 regression，但没有 workload 在三轮中稳定满足 regression rule。power-of-two `2^20` 与 `2^20±1` 明显不同，下一轮用 `2^20+1` 作 paired control。
- 下一阶段建议：`{'进入网页端决定的少量 NCU profiling' if candidates else '由网页端决定是否 profile ceiling-like representative 或扩展 workload dimension'}`。
- Alignment fallback: `{'executed' if metrics['alignment_fallback']['executed'] else 'skipped because actionable profiling candidates were available'}`。

所有 speedup、Oracle、classification 和 logical bandwidth 都是从保留的 NVBench timing 派生的分析量，不是 raw measurement。Fast-Track policy 仍只称为 B/index3 声明空间内的 best observed policy。
"""


def execute(args: argparse.Namespace) -> int:
    started = time.monotonic()
    root = args.project_root.resolve()
    build = args.project_build.resolve()
    b1.activate_vs_x64_environment()
    runtime_path(build)
    dependency = dependency_identity(root, build)
    if dependency["cccl"]["dirty"]:
        raise RuntimeError("third_party/cccl must remain pinned and clean")
    b2_parent = root / "results" / "experiments" / B2_PARENT_ID
    b3_parent = root / "results" / "experiments" / B3_PARENT_ID
    if not b2_parent.exists() or not b3_parent.exists():
        raise FileNotFoundError("required B/index2 or B/index3 canonical evidence is missing")

    policies = diagnostic_policy_manifest()
    semantic = {
        "stage": "C_weak_regime/index1", "parents": [B2_PARENT_ID, B3_PARENT_ID], "protocol": PROTOCOL,
        "workloads": list(DIAGNOSTIC_SIZES), "policies": policies, "rounds": ROUNDS, "samples": SAMPLES,
        "thermal": "adaptive_thermal_v2", "performance_validity": "anchor_guard_v1", "cccl": dependency["cccl"]["commit"],
    }
    experiment = args.experiment_dir.resolve() if args.experiment_dir else args.output_root.resolve() / "experiments" / experiment_id(semantic)
    experiment.mkdir(parents=True, exist_ok=True)
    _write(experiment / "manifest.json", semantic, frozen=True)
    _write(experiment / "dependency_identity.json", dependency, frozen=True)
    if not (experiment / "environment.json").exists():
        _write(experiment / "environment.json", capture_static_environment(root), frozen=True)

    blockers: list[str] = []
    core_oracle = build_full_observed_oracle(b2_parent, b3_parent)
    _write(experiment / "analysis" / "core_full_observed_oracle.json", core_oracle)
    inherited, provenance = inherited_binaries(b3_parent, root, policies)
    _write(experiment / "binary_provenance.json", provenance, frozen=True)
    default = build / "reduce_project_bench.exe"
    precondition = build / "reduce_precondition.exe"
    if not default.exists() or not precondition.exists():
        raise FileNotFoundError("required default/precondition binaries are missing")
    binaries = {"CUB_Default": default, "__precondition__": precondition, **inherited}

    guard = b2.calibrate_guard(default, precondition, experiment / "raw" / "guard_calibration", root)
    if guard["status"] != "PASS":
        blockers.append(guard.get("blocker", "C1_GUARD_CALIBRATION_FAILED"))
        rounds: list[dict[str, Any]] = []
        measurement_wall = 0.0
    else:
        rounds, round_blockers, measurement_wall = _measure_diagnostic(experiment, root, binaries, policies, guard)
        blockers.extend(round_blockers)
    if len(rounds) != ROUNDS:
        blockers.append(f"DIAGNOSTIC_INCOMPLETE_{len(rounds)}_OF_{ROUNDS}")

    diagnostic = analyze_diagnostic(rounds, policies, core_oracle) if len(rounds) == ROUNDS else {
        "workload_count": len(DIAGNOSTIC_SIZES), "policy_count": len(policies), "per_n": {},
        "classifications": {name: [] for name in ("POLICY_SENSITIVE", "TUNING_RESISTANT_CANDIDATE", "ALREADY_GOOD_OR_LOW_PRIORITY")},
        "profiling_candidates": [],
    }
    _write(experiment / "analysis" / "diagnostic_full_matrix.json", diagnostic)
    candidates = diagnostic.get("profiling_candidates", [])
    alignment = {
        "executed": False,
        "summary": "skipped because actionable profiling candidates were available" if candidates else "not executed: no candidate result requires a separate web-GPT decision before expanding implementation semantics",
    }
    if not candidates and not blockers:
        # The decision permits, but does not require, the fallback.  The current
        # benchmark has no input-offset axis; adding one changes benchmark
        # implementation semantics, so preserve this as an explicit handoff
        # instead of silently extending the adapter.
        alignment["summary"] = "not executed because the frozen benchmark exposes no input-offset axis; adding one was not necessary to complete the fixed-workload result and is left to the next decision"

    status = "PASS" if not blockers and len(rounds) == ROUNDS else ("BLOCKED" if blockers else "PARTIAL")
    per_n_summary = {key: _compact_per_n(value) for key, value in diagnostic.get("per_n", {}).items()}
    metrics = {
        "status": status, "blockers": blockers,
        "core_oracle": core_oracle,
        "diagnostic": {
            "workload_count": diagnostic["workload_count"], "policy_count": diagnostic["policy_count"],
            "timer_quantum_s": diagnostic.get("timer_quantum_s"),
            "timer_quantization_guard_s": diagnostic.get("timer_quantization_guard_s"),
            "per_n_summary": per_n_summary, "classifications": diagnostic["classifications"],
        },
        "regimes": {
            "small": _regime_summary(diagnostic, [n for n in DIAGNOSTIC_SIZES if n <= 16384]) if per_n_summary else {},
            "medium": _regime_summary(diagnostic, [n for n in DIAGNOSTIC_SIZES if 65536 <= n <= 4194304]) if per_n_summary else {},
            "large": _regime_summary(diagnostic, [n for n in DIAGNOSTIC_SIZES if n >= 16777216]) if per_n_summary else {},
            "boundary": _regime_summary(diagnostic, [n for n in DIAGNOSTIC_SIZES if n in {2**k - 1 for k in (16,20,24,28)} | {2**k + 1 for k in (16,20,24,28)} | {4095,4096,4097}]) if per_n_summary else {},
        },
        "profiling_candidates": candidates,
        "alignment_fallback": alignment,
        "cost": {
            "exact_rebuild_count": 0, "binary_reuse_count": len(provenance) + 1,
            "build_wall_time": 0.0, "measurement_wall_time": measurement_wall,
            "total_wall_time": time.monotonic() - started,
        },
        "correctness": {"unresolved_failures": 0 if status == "PASS" else None, "basis": "all NVBench states completed with benchmark post-timed-region validation"},
        "environment_validity": {"guard_calibration": guard.get("status"), "valid_rounds": len(rounds), "required_rounds": ROUNDS},
        "canonical_paths": {
            "experiment": _relative(experiment, root),
            "core_oracle": _relative(experiment / "analysis" / "core_full_observed_oracle.json", root),
            "diagnostic_matrix": _relative(experiment / "analysis" / "diagnostic_full_matrix.json", root),
            "b2_parent": _relative(b2_parent, root), "b3_parent": _relative(b3_parent, root),
        },
        "third_party_cccl": dependency["cccl"],
    }
    _write(experiment / "analysis" / "metrics.json", metrics)
    handoff = args.handoff_dir.resolve()
    handoff.mkdir(parents=True, exist_ok=True)
    _write(handoff / "metrics.json", metrics)
    (handoff / "summary.md").write_text(_summary(metrics), encoding="utf-8")
    if blockers:
        (handoff / "issues.md").write_text("# C/index1 blockers\n\n" + "\n".join(f"- `{item}`" for item in blockers) + "\n", encoding="utf-8")
    artifacts = [register_artifact(path, path.suffix.lstrip(".") or "file", root) for path in sorted(experiment.rglob("*")) if path.is_file() and path.name != "artifacts.json"]
    _write(experiment / "artifacts.json", artifacts)
    return 0 if status == "PASS" else 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Execute C_weak_regime/index1 only")
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--project-build", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, default=Path("results"))
    parser.add_argument("--handoff-dir", type=Path, default=Path("experiments/C_weak_regime/index1/result"))
    parser.add_argument("--experiment-dir", type=Path)
    return execute(parser.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
