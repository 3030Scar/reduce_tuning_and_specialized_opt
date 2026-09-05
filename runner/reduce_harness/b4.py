"""B_strong_cub/index4: per-workload CUB recovery, confirmation, and dispatch."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import shutil
import sqlite3
import struct
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

from analysis.statistics import summarize_ratios

from . import b1, b2, b3
from .artifacts import register_artifact, sha256_file
from .b1_manifest import CORE_SIZES, canonical_hash, geometric_mean
from .environment import capture_static_environment
from .p1 import dependency_identity, run_nvbench_state
from .p2 import adaptive_precondition, runtime_path


B2_PARENT_ID = "exp_3ddcd44ce15a0dc7"
B3_PARENT_ID = "exp_b1e903c028bdf21d_attempt_20260831T170000"
C1_PARENT_ID = "exp_5c14c62bf38fd6e0"
C2_PARENT_ID = "exp_15b9c493f331effa"
ANALYSIS_VERSION = "b4_per_n_remining_v1"
RECOVERY_PROTOCOL = "b4_per_n_targeted_entropy_v1"
FINAL_PROTOCOL = "b4_per_n_final_selection_v1"
DISPATCH_PROTOCOL = "b4_workload_aware_dispatch_v1"
DEFAULT_CENTER = {
    "tpb": 256,
    "ipt": 16,
    "vec": 4,
    "algorithm": "WARP_REDUCTIONS",
    "load": "LOAD_LDG",
}
TPB_RANGE = (64, 896)
IPT_RANGE = (4, 24)
RECOVERY_CAP_PER_N = 48
RECOVERY_SEGMENT_SIZE = 8
FINAL_INITIAL_ROUNDS = 5
FINAL_MAX_ROUNDS = 9
FINAL_SAMPLES = 100
DISPATCH_ROUNDS = 5
DISPATCH_MAX_ROUNDS = 9
DISPATCH_SAMPLES = 100
FAST_TRACK_POLICY_ID = "05e630b314979d1d78699b2bab9eb5f34662b06ecd2fb639306a6a440f912a56"


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, value: Any, *, frozen: bool = False) -> None:
    if frozen and path.exists():
        if canonical_hash(_read_json(path)) != canonical_hash(value):
            raise RuntimeError(f"immutable artifact mismatch: {path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _relative(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def _completion_rows(path: Path, phases: Iterable[str]) -> list[dict[str, Any]]:
    names = tuple(phases)
    marks = ",".join("?" for _ in names)
    with sqlite3.connect(path) as connection:
        records = connection.execute(
            f"SELECT pass_name, record_json FROM completion WHERE status='SUCCESS' AND pass_name IN ({marks})",
            names,
        ).fetchall()
    result: list[dict[str, Any]] = []
    for phase, raw in records:
        record = json.loads(raw)
        record["_phase"] = phase
        result.append(record)
    return result


def _resolved_official(record: dict[str, Any]) -> dict[str, Any]:
    resolved = record["candidate"]["resolved_fp32"]
    return {
        "tpb": int(resolved["tpb"]),
        "ipt": int(resolved["ipt"]),
        "vec": int(resolved["vec"]),
        "algorithm": "WARP_REDUCTIONS",
        "load": "LOAD_DEFAULT",
    }


def _candidate_from_policy(policy: dict[str, Any], *, origin: str) -> dict[str, Any]:
    return b3._candidate(dict(policy), origin=origin)


def _speedup(record: dict[str, Any], n: int) -> float:
    key = str(n)
    return float(record["default_reference_time_s"][key]) / float(record["per_n_time_s"][key])


def _aggregate_phase_records(records: list[dict[str, Any]], phases: tuple[str, ...]) -> list[dict[str, Any]]:
    by_label: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        if record["_phase"] in phases:
            by_label[record["label"]].append(record)
    output: list[dict[str, Any]] = []
    for label, grouped in by_label.items():
        first = grouped[0]
        output.append(
            {
                "label": label,
                "candidate": first["candidate"],
                "records": grouped,
                "phases": sorted({item["_phase"] for item in grouped}),
                "per_n_speedup": {
                    str(n): geometric_mean(_speedup(item, n) for item in grouped if str(n) in item["per_n_time_s"])
                    for n in CORE_SIZES
                    if any(str(n) in item["per_n_time_s"] for item in grouped)
                },
                "raw_manifests": [item.get("raw_manifest") for item in grouped],
            }
        )
    return output


def _rank(rows: Iterable[dict[str, Any]], n: int, count: int) -> list[dict[str, Any]]:
    key = str(n)
    eligible = [row for row in rows if key in row["per_n_speedup"]]
    return sorted(eligible, key=lambda row: (-row["per_n_speedup"][key], row["label"]))[:count]


def _compact_candidate(
    row: dict[str, Any], n: int, *, origin: str, source_experiment: str, root: Path
) -> dict[str, Any]:
    candidate = row["candidate"]
    return {
        "label": row["label"],
        "requested_policy": candidate,
        "resolved_policy": candidate,
        "adapter_candidate": candidate,
        "origin": origin,
        "source_experiment": source_experiment,
        "protocol_phases": row.get("phases", []),
        "raw_canonical_paths": row.get("raw_manifests", []),
        "correctness_valid": True,
        "environment_valid": True,
        "observed_per_n_speedup": row["per_n_speedup"][str(n)],
    }


def _official_candidate(row: dict[str, Any], n: int, root: Path) -> dict[str, Any]:
    source = row["records"][0]
    resolved = _resolved_official(source)
    adapter = _candidate_from_policy(resolved, origin="B/index2_official_resolved")
    return {
        "label": row["label"],
        "requested_policy": source["candidate"],
        "resolved_policy": resolved,
        "adapter_candidate": adapter,
        "origin": "Official",
        "source_experiment": B2_PARENT_ID,
        "protocol_phases": row["phases"],
        "raw_canonical_paths": row["raw_manifests"],
        "correctness_valid": True,
        "environment_valid": True,
        "observed_per_n_speedup": row["per_n_speedup"][str(n)],
    }


def _selection_rows(metrics: dict[str, Any]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for name, item in metrics["selection_final"]["per_policy"].items():
        policy = item.get("policy")
        if not policy or policy.get("kind") == "CUB_Default":
            continue
        result.append(
            {
                "label": policy["label"],
                "candidate": policy,
                "phases": ["selection_final_v1"],
                "raw_manifests": item.get("raw_manifests", []),
                "per_n_speedup": {str(k): float(v) for k, v in item["per_n_speedup"].items()},
                "selection_name": name,
            }
        )
    return result


def mine_retained_evidence(root: Path) -> dict[str, Any]:
    """Re-mine canonical records without comparing absolute times across experiments."""
    experiments = root / "results" / "experiments"
    b2 = experiments / B2_PARENT_ID
    b3_root = experiments / B3_PARENT_ID
    c1 = experiments / C1_PARENT_ID
    c2 = experiments / C2_PARENT_ID
    required = (b2, b3_root, c1, c2)
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        raise FileNotFoundError(f"required canonical evidence missing: {missing}")

    b2_records = _completion_rows(b2 / "state" / "completion.sqlite", ("pass1", "pass2"))
    b3_records = _completion_rows(
        b3_root / "state" / "completion.sqlite",
        ("E1", "E2", "pass_aware_screen", "pass_aware_final"),
    )
    official = _aggregate_phase_records(b2_records, ("pass1", "pass2"))
    extended = _aggregate_phase_records(b3_records, ("E1", "E2"))
    pass_aware = _aggregate_phase_records(b3_records, ("pass_aware_final",))
    b3_metrics = _read_json(b3_root / "analysis" / "metrics.json")
    selection = _selection_rows(b3_metrics)
    c1_oracle = _read_json(c1 / "analysis" / "core_full_observed_oracle.json")
    c2_metrics = _read_json(c2 / "analysis" / "metrics.json")
    b2_metrics = _read_json(b2 / "analysis" / "metrics.json")
    official_by_label = {item["label"]: item for item in official}
    extended_by_label = {item["label"]: item for item in extended}
    pass_by_label = {item["label"]: item for item in pass_aware}
    selection_by_label = {item["label"]: item for item in selection}

    per_n: dict[str, Any] = {}
    global_policy = b3_metrics["final_strong_cub"]["policy"]["label"]
    regime_best_labels = {
        name: row["label"] for name, row in b3_metrics["extended"]["regime_best"].items() if row
    }
    for n in CORE_SIZES:
        official_top = [_official_candidate(row, n, root) for row in _rank(official, n, 5)]
        extended_top = [
            _compact_candidate(row, n, origin="Extended", source_experiment=B3_PARENT_ID, root=root)
            for row in _rank(extended, n, 5)
        ]
        pass_top = [
            _compact_candidate(row, n, origin="Pass-Aware", source_experiment=B3_PARENT_ID, root=root)
            for row in _rank(pass_aware, n, 3)
        ]
        selection_top = [
            _compact_candidate(row, n, origin="selection_final", source_experiment=B3_PARENT_ID, root=root)
            for row in _rank(selection, n, len(selection))
        ]
        oracle = c1_oracle["per_n"][str(n)]
        known = {
            item["label"]: item
            for item in (*official_top, *extended_top, *pass_top, *selection_top)
        }
        historical = known.get(oracle["oracle_policy"])
        if historical is None and oracle["oracle_policy"] in official_by_label:
            historical = _official_candidate(official_by_label[oracle["oracle_policy"]], n, root)
        if historical is None and oracle["oracle_policy"] in extended_by_label:
            historical = _compact_candidate(
                extended_by_label[oracle["oracle_policy"]], n,
                origin="Extended", source_experiment=B3_PARENT_ID, root=root,
            )
        if historical is None and oracle["oracle_policy"] in pass_by_label:
            historical = _compact_candidate(
                pass_by_label[oracle["oracle_policy"]], n,
                origin="Pass-Aware", source_experiment=B3_PARENT_ID, root=root,
            )
        if historical is None and oracle["oracle_policy"] in selection_by_label:
            historical = _compact_candidate(
                selection_by_label[oracle["oracle_policy"]], n,
                origin="selection_final", source_experiment=B3_PARENT_ID, root=root,
            )
        historical_oracle = {
            "label": oracle["oracle_policy"],
            "origin": oracle["oracle_source"],
            "observed_per_n_speedup": oracle["full_observed_oracle_speedup"],
            "candidate_record": historical,
            "canonical_path": _relative(c1 / "analysis" / "core_full_observed_oracle.json", root),
        }
        c2_row = None
        if n == 2**20:
            c2_state = c2_metrics["per_n"][str(n)]
            c2_row = {
                "label": c2_metrics["historical_evidence"]["oracle_policy"]["label"],
                "origin": "C/index2 same-protocol exact Oracle verification",
                "observed_per_n_speedup": c2_state["oracle_candidate_speedup"],
                "evidence_class": c2_state["oracle_candidate_class"],
                "canonical_path": _relative(c2 / "analysis" / "metrics.json", root),
            }
        all_labels = {item["label"] for item in (*official_top, *extended_top, *pass_top)}
        per_n[str(n)] = {
            "N": n,
            "default": {"label": "CUB_Default", "observed_per_n_speedup": 1.0},
            "official_top5": official_top,
            "extended_top5": extended_top,
            "pass_aware_top3": pass_top,
            "selection_final_candidates": selection_top,
            "historical_full_observed_oracle": historical_oracle,
            "c2_exact_oracle_confirmation": c2_row,
            "missed_opportunity_audit": {
                "historical_global_winner_is_retained_top_candidate": global_policy in all_labels,
                "historical_global_winner_label": global_policy,
                "historical_regime_winner_labels": regime_best_labels,
                "historical_regime_winner_is_per_n_top_candidate": any(
                    label in all_labels for label in regime_best_labels.values()
                ),
                "extended_has_positive_per_n_candidate": bool(
                    extended_top and extended_top[0]["observed_per_n_speedup"] > 1.0
                ),
                "pass_aware_has_positive_per_n_candidate": bool(
                    pass_top and pass_top[0]["observed_per_n_speedup"] > 1.0
                ),
                "per_n_recovery_needed": True,
                "recovery_reason": (
                    "B/index3 Extended seeds were selected for historical global/regime objectives; "
                    "no N-specific local categorical refinement was executed for this Core workload"
                ),
            },
        }

    return {
        "analysis_version": ANALYSIS_VERSION,
        "cross_experiment_rule": (
            "rank only within a canonical experiment/protocol; union top candidates across experiments; "
            "final winners require new same-protocol confirmation"
        ),
        "historical_evidence": {
            "official_pass1_success": sum(item["_phase"] == "pass1" for item in b2_records),
            "official_pass2_success": sum(item["_phase"] == "pass2" for item in b2_records),
            "official_1044_complete": sum(item["_phase"] == "pass1" for item in b2_records) == 1044,
            "official_competitive_pass2_complete": sum(item["_phase"] == "pass2" for item in b2_records) == 86,
            "official_global_discovery": b2_metrics["top_global"]["two_pass_competitive_top"][0],
            "extended_counts": {
                phase: sum(item["_phase"] == phase for item in b3_records)
                for phase in ("E1", "E2", "pass_aware_screen", "pass_aware_final")
            },
            "fast_track_selection_global": b3_metrics["selection_final"]["per_policy"][
                "Fast_Track_Strong_CUB"
            ]["global_score"],
            "n2p10_historical": b3_metrics["selection_final"]["per_policy"][
                "Fast_Track_Strong_CUB"
            ]["per_n_speedup"][str(2**10)],
        },
        "per_n": per_n,
        "canonical_paths": {
            "b2": _relative(b2, root),
            "b3": _relative(b3_root, root),
            "c1": _relative(c1, root),
            "c2": _relative(c2, root),
        },
    }


def _policy_key(policy: dict[str, Any]) -> str:
    return canonical_hash(
        {key: policy[key] for key in ("tpb", "ipt", "vec", "algorithm", "load")}
    )


def _add_policy(
    output: list[dict[str, Any]], seen: set[str], policy: dict[str, Any], *, reason: str, n: int
) -> None:
    normalized = {
        "tpb": int(policy["tpb"]),
        "ipt": int(policy["ipt"]),
        "vec": int(policy["vec"]),
        "algorithm": policy["algorithm"],
        "load": policy["load"],
    }
    key = _policy_key(normalized)
    if key in seen or len(output) >= RECOVERY_CAP_PER_N:
        return
    seen.add(key)
    output.append(
        {
            "candidate": _candidate_from_policy(normalized, origin=f"B/index4_targeted_N{n}"),
            "policy": normalized,
            "target_N": n,
            "selection_reason": reason,
        }
    )


def recovery_candidates_for_n(row: dict[str, Any]) -> list[dict[str, Any]]:
    """Build a bounded, deterministic N-specific Extended search manifest."""
    n = int(row["N"])
    output: list[dict[str, Any]] = []
    seen: set[str] = set()
    centers: list[tuple[str, dict[str, Any]]] = []
    for index, item in enumerate(row["official_top5"][:2], 1):
        centers.append((f"official_top{index}_resolved_center", item["resolved_policy"]))
    for index, item in enumerate(row["extended_top5"][:2], 1):
        centers.append((f"extended_top{index}_center", item["adapter_candidate"]["multi_tile"]))
    centers.append(("cub_default_resolved_center", DEFAULT_CENTER))

    for reason, policy in centers:
        _add_policy(output, seen, policy, reason=reason, n=n)

    categorical = [
        (vec, algorithm, load)
        for vec in (1, 2, 4)
        for algorithm in ("WARP_REDUCTIONS", "RAKING_COMMUTATIVE_ONLY")
        for load in ("LOAD_DEFAULT", "LOAD_LDG")
    ]
    # Preserve room for local refinement while prioritizing new categorical knobs.
    categorical_budget = min(36, RECOVERY_CAP_PER_N - 12)
    for vec, algorithm, load in categorical:
        for reason, center in centers:
            if len(output) >= categorical_budget:
                break
            policy = {
                **center,
                "vec": vec,
                "algorithm": algorithm,
                "load": load,
            }
            _add_policy(output, seen, policy, reason=f"categorical_at_{reason}", n=n)

    offsets = ((-32, 0), (32, 0), (0, -1), (0, 1), (-32, -1), (32, 1))
    for dtpb, dipt in offsets:
        for reason, center in centers:
            policy = {
                **center,
                "tpb": max(TPB_RANGE[0], min(TPB_RANGE[1], int(center["tpb"]) + dtpb)),
                "ipt": max(IPT_RANGE[0], min(IPT_RANGE[1], int(center["ipt"]) + dipt)),
            }
            _add_policy(output, seen, policy, reason=f"local_neighbor_of_{reason}", n=n)
            if len(output) >= RECOVERY_CAP_PER_N:
                break
        if len(output) >= RECOVERY_CAP_PER_N:
            break
    return output


def build_recovery_manifest(remining: dict[str, Any]) -> dict[str, Any]:
    per_n = {
        key: recovery_candidates_for_n(row)
        for key, row in remining["per_n"].items()
        if row["missed_opportunity_audit"]["per_n_recovery_needed"]
    }
    union: dict[str, dict[str, Any]] = {}
    targets: dict[str, list[int]] = defaultdict(list)
    for key, candidates in per_n.items():
        n = int(key)
        for item in candidates:
            policy_id = item["candidate"]["policy_id"]
            union.setdefault(policy_id, item["candidate"])
            targets[policy_id].append(n)
    return {
        "protocol": RECOVERY_PROTOCOL,
        "cap_per_n": RECOVERY_CAP_PER_N,
        "verified_ranges": {"tpb": list(TPB_RANGE), "ipt": list(IPT_RANGE)},
        "per_n": per_n,
        "unique_candidates": [
            {"candidate": union[key], "target_N": sorted(set(targets[key]))}
            for key in sorted(union)
        ],
        "per_n_candidate_counts": {key: len(value) for key, value in per_n.items()},
        "unique_candidate_count": len(union),
    }


def execute_remining(root: Path, experiment: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    remining = mine_retained_evidence(root)
    manifest = build_recovery_manifest(remining)
    _write_json(experiment / "analysis" / "per_n_remining.json", remining)
    _write_json(experiment / "recovery_manifest.json", manifest, frozen=True)
    return remining, manifest


def _progress(
    experiment: Path, phase: str, completed: int, total: int, *, status: str = "RUNNING", note: str = ""
) -> None:
    _write_json(
        experiment / "state" / "progress.json",
        {
            "phase": phase,
            "completed": completed,
            "total": total,
            "fraction": (completed / total) if total else 1.0,
            "status": status,
            "note": note,
            "updated_unix_s": time.time(),
        },
    )


def _b3_binary_index(root: Path) -> dict[str, dict[str, Any]]:
    parent = root / "results" / "experiments" / B3_PARENT_ID
    output: dict[str, dict[str, Any]] = {}
    for record_path in sorted((parent / "raw" / "reuse_provenance").glob("*.json")):
        record = _read_json(record_path)
        candidate = record.get("candidate", record.get("requested_policy"))
        path_text = record.get("materialized_artifact", record.get("source_artifact"))
        expected = record.get("materialized_sha256", record.get("source_sha256", record.get("sha256")))
        if not candidate or not candidate.get("policy_id") or not path_text or not expected:
            continue
        source = root / path_text
        if source.exists() and sha256_file(source) == expected:
            output[candidate["policy_id"]] = {
                "candidate": candidate, "path": source, "sha256": expected, "record": record_path,
            }
    for record_path in sorted((parent / "raw" / "build").glob("**/binary.json")):
        record = _read_json(record_path)
        candidate = record.get("candidate")
        if not candidate or not candidate.get("policy_id"):
            continue
        path_text = record.get("path")
        source = root / path_text if path_text else parent / "working" / "binaries" / f"{candidate['policy_id'][:16]}.exe"
        expected = record.get("sha256")
        if source.exists() and expected and sha256_file(source) == expected:
            output[candidate["policy_id"]] = {
                "candidate": candidate,
                "path": source,
                "sha256": expected,
                "record": record_path,
            }
    return output


def _next_numbered_directory(parent: Path, prefix: str) -> tuple[int, Path]:
    numbers = [
        int(path.name.removeprefix(prefix))
        for path in parent.glob(f"{prefix}*")
        if path.is_dir() and path.name.removeprefix(prefix).isdigit()
    ] if parent.exists() else []
    number = max(numbers, default=0) + 1
    return number, parent / f"{prefix}{number:02d}"


def materialize_candidate_binary(
    candidate: dict[str, Any], root: Path, build: Path, experiment: Path,
    db: b1.CompletionDB, inherited: dict[str, dict[str, Any]], phase: str,
) -> tuple[Path | None, str]:
    cached = experiment / "working" / "policy_binaries" / f"{candidate['policy_id'][:16]}.exe"
    provenance = experiment / "raw" / "reuse_provenance" / f"{candidate['policy_id']}.json"
    if cached.exists():
        return cached, "REUSED_CURRENT"
    source = inherited.get(candidate["policy_id"])
    if source is not None and source["candidate"] == candidate:
        cached.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source["path"], cached)
        if sha256_file(cached) != source["sha256"]:
            raise RuntimeError(f"B4 inherited binary hash mismatch: {candidate['policy_id']}")
        _write_json(
            provenance,
            {
                "status": "PASS",
                "kind": "exact_B3_policy_binary_reuse",
                "candidate": candidate,
                "source_experiment": B3_PARENT_ID,
                "source_artifact": _relative(source["path"], root),
                "source_record": _relative(source["record"], root),
                "source_sha256": source["sha256"],
                "materialized_artifact": _relative(cached, root),
                "materialized_sha256": sha256_file(cached),
                "checks": ["exact policy_id", "exact serialized candidate", "SHA-256", "same pinned CCCL"],
            },
            frozen=True,
        )
        return cached, "REUSED_B3"

    header = build / "generated" / "b3_policy_config.h"
    header.parent.mkdir(parents=True, exist_ok=True)
    header.write_text(b3._generated_header(candidate), encoding="utf-8")
    target = build / "b3_policy_bench.exe"
    attempt, log = _next_numbered_directory(
        experiment / "raw" / "build" / phase / candidate["policy_id"], "attempt_"
    )
    log.mkdir(parents=True, exist_ok=False)
    process = b1.run_process(
        ["cmake", "--build", str(build), "--target", "b3_policy_bench", "--parallel", "4"],
        cwd=root,
        timeout=b1.COMPILE_TIMEOUT_S,
    )
    (log / "stdout.txt").write_text(process["stdout"], encoding="utf-8")
    (log / "stderr.txt").write_text(process["stderr"], encoding="utf-8")
    _write_json(log / "command.json", {k: v for k, v in process.items() if k not in {"stdout", "stderr"}})
    status = "SUCCESS" if process["returncode"] == 0 and target.exists() else "FAILED"
    db.add_build(phase, candidate["label"], 0, attempt, status, process["wall_time_s"], _relative(log, root))
    if status != "SUCCESS":
        _write_json(log / "failure.json", {"candidate": candidate, "status": status})
        return None, "FAILED"
    cached.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(target, cached)
    digest = sha256_file(cached)
    _write_json(
        log / "binary.json",
        {"candidate": candidate, "path": _relative(cached, root), "sha256": digest},
    )
    return cached, "BUILT"


def _guard(root: Path) -> tuple[dict[str, Any], Path]:
    path = root / "results" / "experiments" / C1_PARENT_ID / "raw" / "guard_calibration" / "guard_calibration.json"
    value = _read_json(path)
    if value.get("status") != "PASS":
        raise RuntimeError("B4 inherited anchor_guard_v1 is missing or invalid")
    return value, path


def _existing_successful_segments(experiment: Path, phase: str) -> set[int]:
    output: set[int] = set()
    for path in (experiment / "raw" / phase).glob("segment_*/attempt_*/segment_record.json"):
        record = _read_json(path)
        if record.get("status") == "SUCCESS":
            output.add(int(record["segment_index"]))
    return output


def _measure_recovery_segments(
    phase: str,
    entries: list[dict[str, Any]],
    binaries: dict[str, Path],
    default: Path,
    precondition: Path,
    guard: dict[str, Any],
    experiment: Path,
    root: Path,
    db: b1.CompletionDB,
) -> list[str]:
    blockers: list[str] = []
    segments = [entries[index:index + RECOVERY_SEGMENT_SIZE] for index in range(0, len(entries), RECOVERY_SEGMENT_SIZE)]
    successful_segments = _existing_successful_segments(experiment, phase)
    for segment_index, segment in enumerate(segments, 1):
        if segment_index in successful_segments or all(db.get(phase, item["candidate"]["label"]) for item in segment):
            _progress(experiment, phase, segment_index, len(segments), note="resumed completed segment")
            continue
        completed = False
        base = experiment / "raw" / phase / f"segment_{segment_index:03d}"
        prior_attempts = len(list(base.glob("attempt_*"))) if base.exists() else 0
        # A pass-aware pair can legitimately be selected for several exact-N
        # entries in one segment.  Measure that executable once and merge its
        # declared target workloads; otherwise the policy-id keyed result map
        # silently overwrites an entry and produces a false BENCHMARK_FAILURE.
        unique_segment: dict[str, dict[str, Any]] = {}
        for item in segment:
            policy_id = item["candidate"]["policy_id"]
            if policy_id not in unique_segment:
                unique_segment[policy_id] = {**item, "target_N": list(item["target_N"])}
            else:
                unique_segment[policy_id]["target_N"] = sorted(
                    set(unique_segment[policy_id]["target_N"]) | set(item["target_N"])
                )
        effective_segment = list(unique_segment.values())
        for _ in range(3):
            attempt, directory = _next_numbered_directory(base, "attempt_")
            directory.mkdir(parents=True, exist_ok=False)
            thermal = adaptive_precondition(precondition, directory / "thermal_v2")
            if not thermal["ready"]:
                _write_json(directory / "segment_record.json", {
                    "status": "INVALID_ENVIRONMENT", "reason": "THERMAL_V2",
                    "segment_index": segment_index, "attempt": attempt, "thermal": thermal,
                })
                continue
            order = list(CORE_SIZES)
            random.Random(41000 + segment_index * 10 + attempt).shuffle(order)
            before = b3._run_entropy(default, order, directory / "anchor_before", root)
            values: dict[str, Any] = {}
            if before["status"] == "SUCCESS":
                for item in effective_segment:
                    candidate = item["candidate"]
                    targets = list(item["target_N"])
                    random.Random(int(candidate["policy_id"][:16], 16)).shuffle(targets)
                    values[candidate["policy_id"]] = b3._run_entropy(
                        binaries[candidate["policy_id"]], targets,
                        directory / "candidates" / candidate["policy_id"][:16], root,
                    )
            after = b3._run_entropy(default, list(reversed(order)), directory / "anchor_after", root) if before["status"] == "SUCCESS" else {"status": "FAILED"}
            valid = (
                before["status"] == "SUCCESS" and after["status"] == "SUCCESS"
                and len(values) == len(effective_segment)
                and all(item["status"] == "SUCCESS" for item in values.values())
            )
            review = b2.review_anchors(before["per_n_time_s"], after["per_n_time_s"], guard) if valid else {"valid": False, "status": "BENCHMARK_FAILURE"}
            record = {
                "status": "SUCCESS" if valid and review["valid"] else "INVALID_ENVIRONMENT",
                "phase": phase,
                "segment_index": segment_index,
                "attempt": attempt,
                "prior_attempt_count": prior_attempts,
                "thermal": thermal,
                "anchor_before": before.get("raw_manifest"),
                "anchor_after": after.get("raw_manifest"),
                "anchor_review": review,
                "candidate_records": values,
            }
            _write_json(directory / "segment_record.json", record)
            db.add_measurement(
                phase, f"segment_{segment_index:03d}", 0, segment_index, attempt,
                record["status"], 0.0, _relative(directory, root),
                "VALID" if record["status"] == "SUCCESS" else "INVALID",
            )
            if record["status"] != "SUCCESS":
                continue
            defaults = {
                str(n): geometric_mean([before["per_n_time_s"][str(n)], after["per_n_time_s"][str(n)]])
                for n in CORE_SIZES
            }
            for item in effective_segment:
                candidate = item["candidate"]
                measured = values[candidate["policy_id"]]
                targets = item["target_N"]
                payload = {
                    "status": "SUCCESS",
                    "phase": phase,
                    "label": candidate["label"],
                    "candidate": candidate,
                    "target_N": targets,
                    "per_n_time_s": measured["per_n_time_s"],
                    "default_reference_time_s": {str(n): defaults[str(n)] for n in targets},
                    "per_n_speedup": {
                        str(n): defaults[str(n)] / measured["per_n_time_s"][str(n)] for n in targets
                    },
                    "raw_manifest": measured["raw_manifest"],
                    "correctness": "PASS",
                    "environment": "VALID",
                    "anchor_review": review,
                }
                db.complete(phase, candidate["label"], 0, "SUCCESS", payload)
            completed = True
            break
        _progress(experiment, phase, segment_index, len(segments))
        if not completed:
            blockers.append(f"B4_REPEATED_INVALID_{phase}_SEGMENT_{segment_index}")
            break
    return blockers


def _recovery_ranking(db: b1.CompletionDB, phases: tuple[str, ...]) -> dict[str, list[dict[str, Any]]]:
    per_n: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for phase in phases:
        for record in db.rows(phase, "SUCCESS"):
            for key, speedup in record["per_n_speedup"].items():
                per_n[key].append({
                    "label": record["label"], "candidate": record["candidate"],
                    "origin": phase, "observed_per_n_speedup": speedup,
                    "raw_manifest": record["raw_manifest"],
                })
    return {
        key: sorted(rows, key=lambda row: (-row["observed_per_n_speedup"], row["label"]))
        for key, rows in per_n.items()
    }


def build_refinement_manifest(recovery: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    per_n: dict[str, list[dict[str, Any]]] = {}
    for key, rows in recovery.items():
        n = int(key)
        if not rows:
            continue
        best = rows[0]["candidate"]
        policy = best["multi_tile"]
        candidates: list[dict[str, Any]] = []
        seen: set[str] = set()

        def add(multi: dict[str, Any], single: dict[str, Any], reason: str) -> None:
            candidate = b3._candidate(multi, single, origin=f"B/index4_refinement_N{n}")
            if candidate["policy_id"] not in seen:
                seen.add(candidate["policy_id"])
                candidates.append({"candidate": candidate, "target_N": [n], "selection_reason": reason})

        tested_tpb = sorted({row["candidate"]["multi_tile"]["tpb"] for row in rows})
        tested_ipt = sorted({row["candidate"]["multi_tile"]["ipt"] for row in rows})
        if policy["tpb"] == min(tested_tpb) and policy["tpb"] > TPB_RANGE[0]:
            add({**policy, "tpb": policy["tpb"] - 32}, {**policy, "tpb": policy["tpb"] - 32}, "targeted_outward_tpb_low")
        if policy["tpb"] == max(tested_tpb) and policy["tpb"] < TPB_RANGE[1]:
            add({**policy, "tpb": policy["tpb"] + 32}, {**policy, "tpb": policy["tpb"] + 32}, "targeted_outward_tpb_high")
        if policy["ipt"] == min(tested_ipt) and policy["ipt"] > IPT_RANGE[0]:
            add({**policy, "ipt": policy["ipt"] - 1}, {**policy, "ipt": policy["ipt"] - 1}, "targeted_outward_ipt_low")
        if policy["ipt"] == max(tested_ipt) and policy["ipt"] < IPT_RANGE[1]:
            add({**policy, "ipt": policy["ipt"] + 1}, {**policy, "ipt": policy["ipt"] + 1}, "targeted_outward_ipt_high")
        if rows[0]["observed_per_n_speedup"] > 1.0:
            add(policy, DEFAULT_CENTER, "pass_aware_best_multi_default_single")
            add(DEFAULT_CENTER, policy, "pass_aware_default_multi_best_single")
        per_n[key] = candidates[:16]

    union: dict[str, dict[str, Any]] = {}
    targets: dict[str, list[int]] = defaultdict(list)
    reasons: dict[str, list[str]] = defaultdict(list)
    for rows in per_n.values():
        for row in rows:
            candidate = row["candidate"]
            union[candidate["policy_id"]] = candidate
            targets[candidate["policy_id"]].extend(row["target_N"])
            reasons[candidate["policy_id"]].append(row["selection_reason"])
    return {
        "protocol": "b4_boundary_and_pass_aware_refinement_v1",
        "per_n": per_n,
        "unique_candidates": [
            {"candidate": union[key], "target_N": sorted(set(targets[key])), "selection_reasons": reasons[key]}
            for key in sorted(union)
        ],
        "boundary_probe_count": sum(
            "outward" in row["selection_reason"] for rows in per_n.values() for row in rows
        ),
        "pass_aware_candidate_count": sum(
            "pass_aware" in row["selection_reason"] for rows in per_n.values() for row in rows
        ),
    }


def execute_recovery(
    root: Path, build: Path, experiment: Path, manifest: dict[str, Any],
    default: Path, precondition: Path, guard: dict[str, Any], db: b1.CompletionDB,
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any], list[str], dict[str, Path]]:
    inherited = _b3_binary_index(root)
    binaries: dict[str, Path] = {}
    blockers: list[str] = []
    entries = manifest["unique_candidates"]
    for index, item in enumerate(entries, 1):
        candidate = item["candidate"]
        binary, status = materialize_candidate_binary(candidate, root, build, experiment, db, inherited, "recovery")
        if binary is None:
            blockers.append(f"B4_RECOVERY_BUILD_FAILED_{candidate['policy_id']}")
            break
        binaries[candidate["policy_id"]] = binary
        _progress(experiment, "recovery_build", index, len(entries), note=status)
    if not blockers:
        blockers.extend(_measure_recovery_segments(
            "recovery", entries, binaries, default, precondition, guard, experiment, root, db
        ))
    ranking = _recovery_ranking(db, ("recovery",))
    _write_json(experiment / "analysis" / "recovery_ranking.json", ranking)
    refinement = build_refinement_manifest(ranking) if not blockers else {
        "protocol": "b4_boundary_and_pass_aware_refinement_v1", "per_n": {},
        "unique_candidates": [], "boundary_probe_count": 0, "pass_aware_candidate_count": 0,
    }
    _write_json(experiment / "refinement_manifest.json", refinement, frozen=True)
    for index, item in enumerate(refinement["unique_candidates"], 1):
        candidate = item["candidate"]
        binary, status = materialize_candidate_binary(candidate, root, build, experiment, db, inherited, "refinement")
        if binary is None:
            blockers.append(f"B4_REFINEMENT_BUILD_FAILED_{candidate['policy_id']}")
            break
        binaries[candidate["policy_id"]] = binary
        _progress(experiment, "refinement_build", index, len(refinement["unique_candidates"]), note=status)
    if not blockers and refinement["unique_candidates"]:
        blockers.extend(_measure_recovery_segments(
            "refinement", refinement["unique_candidates"], binaries, default, precondition,
            guard, experiment, root, db,
        ))
    ranking = _recovery_ranking(db, ("recovery", "refinement"))
    _write_json(experiment / "analysis" / "recovery_ranking.json", ranking)
    return ranking, refinement, blockers, binaries


def build_final_manifest(remining: dict[str, Any], recovery: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    per_n: dict[str, list[dict[str, Any]]] = {}
    for key, retained in remining["per_n"].items():
        rows: list[dict[str, Any]] = []

        def add(candidate: dict[str, Any] | None, origin: str, discovery_speedup: float | None) -> None:
            if not candidate or any(item["candidate"]["policy_id"] == candidate["policy_id"] for item in rows):
                return
            if len(rows) < 4:
                rows.append({
                    "candidate": candidate,
                    "origin": origin,
                    "discovery_speedup": discovery_speedup,
                })

        official = retained["official_top5"][0]
        add(official["adapter_candidate"], "retained Official per-N Top-1", official["observed_per_n_speedup"])
        targeted = recovery.get(key, [])
        tied = next((item for item in targeted if item["candidate"]["multi_tile"] == item["candidate"]["single_tile"]), None)
        add(
            tied["candidate"] if tied else None,
            "B/index4 per-N targeted Extended best",
            tied["observed_per_n_speedup"] if tied else None,
        )
        pass_new = next((item for item in targeted if item["candidate"]["multi_tile"] != item["candidate"]["single_tile"]), None)
        pass_old = retained["pass_aware_top3"][0] if retained["pass_aware_top3"] else None
        if pass_new is not None:
            add(pass_new["candidate"], "B/index4 minimal Pass-Aware refinement", pass_new["observed_per_n_speedup"])
        elif pass_old is not None:
            add(pass_old["adapter_candidate"], "retained Pass-Aware Top-1", pass_old["observed_per_n_speedup"])
        oracle = retained["historical_full_observed_oracle"]
        oracle_record = oracle["candidate_record"]
        add(
            oracle_record["adapter_candidate"] if oracle_record else None,
            "historical FullObservedOracle candidate",
            oracle["observed_per_n_speedup"],
        )
        per_n[key] = rows
    return {
        "protocol": FINAL_PROTOCOL,
        "initial_rounds": FINAL_INITIAL_ROUNDS,
        "maximum_rounds": FINAL_MAX_ROUNDS,
        "samples_per_state": FINAL_SAMPLES,
        "selection_rule": "GM>1 and >=4/5 same direction; ambiguous positives extend to 9 and require >=7/9",
        "per_n": per_n,
        "maximum_tuned_candidates_per_n": max(len(items) for items in per_n.values()),
    }


def _existing_round_records(experiment: Path, phase: str) -> dict[int, dict[str, Any]]:
    output: dict[int, dict[str, Any]] = {}
    for path in sorted((experiment / "raw" / phase).glob("round_*/attempt_*/round_record.json")):
        record = _read_json(path)
        if record.get("status") == "SUCCESS":
            output.setdefault(int(record["round"]), record)
    return output


def _measure_final_round(
    round_index: int,
    workloads: list[int],
    final_manifest: dict[str, Any],
    binaries: dict[str, Path],
    default: Path,
    precondition: Path,
    guard: dict[str, Any],
    experiment: Path,
    root: Path,
) -> tuple[dict[str, Any] | None, str | None]:
    base = experiment / "raw" / "final_selection" / f"round_{round_index:02d}"
    for _ in range(3):
        attempt, directory = _next_numbered_directory(base, "attempt_")
        directory.mkdir(parents=True, exist_ok=False)
        thermal = adaptive_precondition(precondition, directory / "thermal_v2")
        if not thermal["ready"]:
            _write_json(directory / "round_record.json", {
                "round": round_index, "attempt": attempt, "status": "INVALID_ENVIRONMENT",
                "reason": "THERMAL_V2", "thermal": thermal,
            })
            continue
        anchor_order = list(CORE_SIZES)
        random.Random(45000 + round_index * 10 + attempt).shuffle(anchor_order)
        before = b3._run_entropy(default, anchor_order, directory / "anchor_before", root)
        values: dict[str, dict[str, Any]] = {}
        rng = random.Random(45100 + round_index)
        if before["status"] == "SUCCESS":
            for n in rng.sample(workloads, len(workloads)):
                key = str(n)
                candidates = [item["candidate"] for item in final_manifest["per_n"][key]]
                schedule = [("CUB_Default", default)] + [
                    (candidate["policy_id"], binaries[candidate["policy_id"]]) for candidate in candidates
                ]
                values[key] = {}
                for label, binary in rng.sample(schedule, len(schedule)):
                    state = run_nvbench_state(
                        binary, n, f"n{n}", directory / "states" / f"n{n}" / f"p{len(values[key]):02d}",
                        FINAL_SAMPLES, root,
                    )
                    state.update({"requested_policy_id": label, "workload_key": {"N": n}})
                    values[key][label] = state
        after = b3._run_entropy(default, list(reversed(anchor_order)), directory / "anchor_after", root) if before["status"] == "SUCCESS" else {"status": "FAILED"}
        states = [state for per_n in values.values() for state in per_n.values()]
        expected = sum(1 + len(final_manifest["per_n"][str(n)]) for n in workloads)
        valid = (
            before["status"] == "SUCCESS" and after["status"] == "SUCCESS"
            and len(states) == expected
            and all(state.get("status") == "SUCCESS" and state.get("sample_count") == FINAL_SAMPLES for state in states)
        )
        review = b2.review_anchors(before["per_n_time_s"], after["per_n_time_s"], guard) if valid else {"valid": False, "status": "BENCHMARK_FAILURE"}
        record = {
            "round": round_index, "attempt": attempt,
            "status": "SUCCESS" if valid and review["valid"] else "INVALID_ENVIRONMENT",
            "workloads": workloads, "thermal": thermal, "anchor_review": review,
            "anchor_before": before.get("raw_manifest"), "anchor_after": after.get("raw_manifest"),
            "values": values,
        }
        _write_json(directory / "round_record.json", record)
        if record["status"] == "SUCCESS":
            return record, None
    return None, f"B4_FINAL_INVALID_ROUND_{round_index}"


def _ratio_rows(
    records: Iterable[dict[str, Any]], n: int, policy_id: str
) -> list[float]:
    key = str(n)
    return [
        record["values"][key]["CUB_Default"]["median_gpu_time_s"]
        / record["values"][key][policy_id]["median_gpu_time_s"]
        for record in records
        if key in record.get("values", {}) and policy_id in record["values"][key]
    ]


def _raw_samples(root: Path, state: dict[str, Any]) -> list[float]:
    path = root / state["raw_samples_path"]
    raw = path.read_bytes()
    return list(struct.unpack(f"<{len(raw) // 4}f", raw))


def _timer_quantization(
    root: Path, records: list[dict[str, Any]], n: int, policy_id: str
) -> dict[str, Any]:
    if n not in (2**8, 2**10, 2**12, 2**14):
        return {"risk": "NOT_TINY", "unique_levels": None, "minimum_positive_delta_s": None, "effect_steps": []}
    values: list[float] = []
    effects: list[float] = []
    key = str(n)
    for record in records:
        if key not in record.get("values", {}) or policy_id not in record["values"][key]:
            continue
        default = record["values"][key]["CUB_Default"]
        tuned = record["values"][key][policy_id]
        values.extend(_raw_samples(root, default))
        values.extend(_raw_samples(root, tuned))
        effects.append(default["median_gpu_time_s"] - tuned["median_gpu_time_s"])
    levels = sorted(set(values))
    deltas = [right - left for left, right in zip(levels, levels[1:]) if right > left]
    if not deltas:
        return {"risk": "UNKNOWN", "unique_levels": len(levels), "minimum_positive_delta_s": None, "effect_steps": []}
    quantum = min(deltas)
    steps = [effect / quantum for effect in effects]
    return {
        "risk": "MATERIAL" if steps and min(abs(value) for value in steps) <= 2 else "LOW",
        "unique_levels": len(levels), "minimum_positive_delta_s": quantum, "effect_steps": steps,
        "interpretation": "quantization limits exact percentage precision but does not veto stable lower latency buckets",
    }


def analyze_final_selection(
    root: Path, records: list[dict[str, Any]], final_manifest: dict[str, Any]
) -> dict[str, Any]:
    per_n: dict[str, Any] = {}
    ambiguous: list[int] = []
    for key, entries in final_manifest["per_n"].items():
        n = int(key)
        candidates: list[dict[str, Any]] = []
        for entry in entries:
            candidate = entry["candidate"]
            ratios = _ratio_rows(records, n, candidate["policy_id"])
            if not ratios:
                continue
            summary = summarize_ratios(ratios, seed=n + int(candidate["policy_id"][:8], 16))
            direction = sum(value > 1.0 for value in ratios)
            threshold = 7 if len(ratios) >= FINAL_MAX_ROUNDS else 4
            evidence = (
                "CONFIRMED_POSITIVE" if summary["geometric_mean_ratio"] > 1.0 and direction >= threshold
                else "AMBIGUOUS_POSITIVE" if summary["geometric_mean_ratio"] > 1.0
                else "NEGATIVE"
            )
            candidates.append({
                **entry, "per_round_speedups": ratios, "direction_count": direction,
                "valid_rounds": len(ratios), "summary": summary, "evidence": evidence,
                "timer_quantization": _timer_quantization(root, records, n, candidate["policy_id"]),
            })
        confirmed = [row for row in candidates if row["evidence"] == "CONFIRMED_POSITIVE"]
        positives = [row for row in candidates if row["evidence"] == "AMBIGUOUS_POSITIVE"]
        if positives and max(row["summary"]["geometric_mean_ratio"] for row in positives) > max(
            [row["summary"]["geometric_mean_ratio"] for row in confirmed] or [1.0]
        ) and max(row["valid_rounds"] for row in positives) < FINAL_MAX_ROUNDS:
            ambiguous.append(n)
        winner = max(confirmed, key=lambda row: row["summary"]["geometric_mean_ratio"], default=None)
        per_n[key] = {
            "N": n, "candidates": candidates,
            "selected_policy": winner["candidate"] if winner else {"kind": "CUB_Default"},
            "origin": winner["origin"] if winner else "CUB_Default fallback",
            "confirmed_speedup": winner["summary"]["geometric_mean_ratio"] if winner else 1.0,
            "direction_count": winner["direction_count"] if winner else None,
            "valid_rounds": winner["valid_rounds"] if winner else len(_ratio_rows(records, n, entries[0]["candidate"]["policy_id"])),
            "used_default": winner is None,
            "evidence": winner["evidence"] if winner else ("DEFAULT_FALLBACK_AMBIGUOUS" if positives else "DEFAULT_FALLBACK_NEGATIVE"),
            "timer_quantization_risk": winner["timer_quantization"]["risk"] if winner else (
                positives[0]["timer_quantization"]["risk"] if positives else "NOT_APPLICABLE"
            ),
        }
    return {"per_n": per_n, "ambiguous_workloads_requiring_extension": sorted(ambiguous)}


def execute_final_selection(
    root: Path, build: Path, experiment: Path, final_manifest: dict[str, Any],
    default: Path, precondition: Path, guard: dict[str, Any], db: b1.CompletionDB,
    existing_binaries: dict[str, Path],
) -> tuple[dict[str, Any], list[str], dict[str, Path]]:
    inherited = _b3_binary_index(root)
    binaries = dict(existing_binaries)
    unique = {
        item["candidate"]["policy_id"]: item["candidate"]
        for rows in final_manifest["per_n"].values() for item in rows
    }
    blockers: list[str] = []
    for index, candidate in enumerate(unique.values(), 1):
        if candidate["policy_id"] not in binaries:
            binary, status = materialize_candidate_binary(
                candidate, root, build, experiment, db, inherited, "final_candidates"
            )
            if binary is None:
                blockers.append(f"B4_FINAL_BUILD_FAILED_{candidate['policy_id']}")
                break
            binaries[candidate["policy_id"]] = binary
            _progress(experiment, "final_candidate_build", index, len(unique), note=status)
    records = _existing_round_records(experiment, "final_selection")
    if not blockers:
        for round_index in range(1, FINAL_INITIAL_ROUNDS + 1):
            if round_index not in records:
                record, blocker = _measure_final_round(
                    round_index, list(CORE_SIZES), final_manifest, binaries, default,
                    precondition, guard, experiment, root,
                )
                if blocker:
                    blockers.append(blocker)
                    break
                records[round_index] = record
            _progress(experiment, "final_selection", round_index, FINAL_INITIAL_ROUNDS)
    analysis = analyze_final_selection(root, [records[key] for key in sorted(records)], final_manifest) if records else {"per_n": {}, "ambiguous_workloads_requiring_extension": []}
    ambiguous = analysis["ambiguous_workloads_requiring_extension"]
    if not blockers and ambiguous:
        for round_index in range(FINAL_INITIAL_ROUNDS + 1, FINAL_MAX_ROUNDS + 1):
            if round_index not in records:
                record, blocker = _measure_final_round(
                    round_index, ambiguous, final_manifest, binaries, default,
                    precondition, guard, experiment, root,
                )
                if blocker:
                    blockers.append(blocker)
                    break
                records[round_index] = record
            _progress(experiment, "final_selection_extension", round_index - FINAL_INITIAL_ROUNDS, FINAL_MAX_ROUNDS - FINAL_INITIAL_ROUNDS)
        analysis = analyze_final_selection(root, [records[key] for key in sorted(records)], final_manifest)
    _write_json(experiment / "analysis" / "per_n_final_selection.json", analysis)
    return analysis, blockers, binaries


def _macro_policy(prefix: str, candidate: dict[str, Any]) -> list[str]:
    algorithms = {"WARP_REDUCTIONS": 0, "RAKING_COMMUTATIVE_ONLY": 1}
    loads = {"LOAD_DEFAULT": 0, "LOAD_LDG": 1}
    output: list[str] = []
    for name, policy in (("MULTI", candidate["multi_tile"]), ("SINGLE", candidate["single_tile"])):
        output.extend([
            f"#define {prefix}_{name}_TPB {policy['tpb']}",
            f"#define {prefix}_{name}_IPT {policy['ipt']}",
            f"#define {prefix}_{name}_VEC {policy['vec']}",
            f"#define {prefix}_{name}_ALGORITHM {algorithms[policy['algorithm']]}",
            f"#define {prefix}_{name}_LOAD {loads[policy['load']]}",
        ])
    return output


def _fast_track_candidate(root: Path) -> dict[str, Any]:
    metrics = _read_json(root / "results" / "experiments" / B3_PARENT_ID / "analysis" / "metrics.json")
    candidate = metrics["final_strong_cub"]["policy"]
    if candidate["policy_id"] != FAST_TRACK_POLICY_ID:
        raise RuntimeError("B4 Fast-Track identity drift")
    return candidate


def _dispatch_header(root: Path, final: dict[str, Any], mode: int) -> str:
    values = ["#pragma once", "", f"#define B4_IMPLEMENTATION {mode}"]
    values.extend(_macro_policy("B4_FAST", _fast_track_candidate(root)))
    for n in CORE_SIZES:
        selected = final["per_n"][str(n)]["selected_policy"]
        use_default = selected.get("kind") == "CUB_Default"
        candidate = b3._candidate(DEFAULT_CENTER, origin="B4_default_placeholder") if use_default else selected
        values.append(f"#define B4_N_{n}_USE_DEFAULT {1 if use_default else 0}")
        values.extend(_macro_policy(f"B4_N_{n}", candidate))
    return "\n".join(values) + "\n"


def build_dispatch_binaries(
    root: Path, build: Path, experiment: Path, final: dict[str, Any]
) -> tuple[dict[str, Path], list[dict[str, Any]]]:
    implementations = {"CUB_Default": 0, "Best_Single_Global": 1, "Workload_Aware_Dispatch_V1": 2}
    header = build / "generated" / "b4_dispatch_config.h"
    target = build / "b4_dispatch_bench.exe"
    binaries: dict[str, Path] = {}
    provenance: list[dict[str, Any]] = []
    for name, mode in implementations.items():
        cached = experiment / "working" / "dispatch_binaries" / f"{name}.exe"
        if cached.exists():
            binaries[name] = cached
            provenance.append({"implementation": name, "mode": mode, "status": "REUSED_CURRENT", "path": _relative(cached, root), "sha256": sha256_file(cached)})
            continue
        header.parent.mkdir(parents=True, exist_ok=True)
        header.write_text(_dispatch_header(root, final, mode), encoding="utf-8")
        attempt, log = _next_numbered_directory(experiment / "raw" / "dispatch_build" / name, "attempt_")
        log.mkdir(parents=True, exist_ok=False)
        process = b1.run_process(
            ["cmake", "--build", str(build), "--target", "b4_dispatch_bench", "--parallel", "4"],
            cwd=root, timeout=b1.COMPILE_TIMEOUT_S,
        )
        (log / "stdout.txt").write_text(process["stdout"], encoding="utf-8")
        (log / "stderr.txt").write_text(process["stderr"], encoding="utf-8")
        _write_json(log / "command.json", {k: v for k, v in process.items() if k not in {"stdout", "stderr"}})
        if process["returncode"] != 0 or not target.exists():
            raise RuntimeError(f"B4_DISPATCH_BUILD_FAILED_{name}")
        cached.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target, cached)
        digest = sha256_file(cached)
        _write_json(log / "binary.json", {
            "implementation": name, "mode": mode, "attempt": attempt,
            "path": _relative(cached, root), "sha256": digest,
            "policy_map": {str(n): final["per_n"][str(n)]["selected_policy"] for n in CORE_SIZES},
            "unknown_workload_fallback": "CUB_Default",
        })
        binaries[name] = cached
        provenance.append({"implementation": name, "mode": mode, "status": "EXACT_PROJECT_SIDE_BUILD", "path": _relative(cached, root), "sha256": digest})
    return binaries, provenance


def _dispatch_selection(final: dict[str, Any], implementation: str, n: int) -> tuple[str, str, bool]:
    if implementation == "CUB_Default":
        return "CUB_Default", "native_default", True
    if implementation == "Best_Single_Global":
        return FAST_TRACK_POLICY_ID, "historical_best_single_global", False
    if n not in CORE_SIZES:
        return "CUB_Default", "unknown_workload_fallback", True
    selected = final["per_n"][str(n)]["selected_policy"]
    if selected.get("kind") == "CUB_Default":
        return "CUB_Default", f"exact_N_{n}_default", True
    return selected["policy_id"], f"exact_N_{n}_confirmed_policy", False


def _measure_dispatch_round(
    round_index: int, final: dict[str, Any], binaries: dict[str, Path], precondition: Path,
    guard: dict[str, Any], experiment: Path, root: Path, *, phase: str = "dispatch_validation",
) -> tuple[dict[str, Any] | None, str | None]:
    base = experiment / "raw" / phase / f"round_{round_index:02d}"
    implementations = list(binaries)
    for _ in range(3):
        attempt, directory = _next_numbered_directory(base, "attempt_")
        directory.mkdir(parents=True, exist_ok=False)
        thermal = adaptive_precondition(precondition, directory / "thermal_v2")
        if not thermal["ready"]:
            _write_json(directory / "round_record.json", {"round": round_index, "attempt": attempt, "status": "INVALID_ENVIRONMENT", "reason": "THERMAL_V2", "thermal": thermal})
            continue
        anchor_order = list(CORE_SIZES)
        random.Random(47000 + round_index * 10 + attempt).shuffle(anchor_order)
        before = b3._run_entropy(binaries["CUB_Default"], anchor_order, directory / "anchor_before", root)
        values: dict[str, dict[str, Any]] = {}
        rng = random.Random(47100 + round_index)
        if before["status"] == "SUCCESS":
            for n in rng.sample(list(CORE_SIZES), len(CORE_SIZES)):
                key = str(n)
                values[key] = {}
                for implementation in rng.sample(implementations, len(implementations)):
                    state = run_nvbench_state(
                        binaries[implementation], n, f"n{n}",
                        directory / "states" / f"n{n}" / f"p{implementations.index(implementation):02d}",
                        DISPATCH_SAMPLES, root,
                    )
                    policy, branch, fallback = _dispatch_selection(final, implementation, n)
                    state.update({
                        "requested_implementation": implementation, "workload_key": {"N": n},
                        "selected_policy": policy, "selected_branch": branch, "fallback_used": fallback,
                    })
                    values[key][implementation] = state
        after = b3._run_entropy(binaries["CUB_Default"], list(reversed(anchor_order)), directory / "anchor_after", root) if before["status"] == "SUCCESS" else {"status": "FAILED"}
        states = [state for per_n in values.values() for state in per_n.values()]
        valid = (
            before["status"] == "SUCCESS" and after["status"] == "SUCCESS"
            and len(states) == len(CORE_SIZES) * len(implementations)
            and all(state.get("status") == "SUCCESS" and state.get("sample_count") == DISPATCH_SAMPLES for state in states)
        )
        review = b2.review_anchors(before["per_n_time_s"], after["per_n_time_s"], guard) if valid else {"valid": False, "status": "BENCHMARK_FAILURE"}
        record = {
            "round": round_index, "attempt": attempt,
            "status": "SUCCESS" if valid and review["valid"] else "INVALID_ENVIRONMENT",
            "thermal": thermal, "anchor_review": review,
            "anchor_before": before.get("raw_manifest"), "anchor_after": after.get("raw_manifest"),
            "values": values,
        }
        _write_json(directory / "round_record.json", record)
        if record["status"] == "SUCCESS":
            return record, None
    return None, f"B4_{phase.upper()}_INVALID_ROUND_{round_index}"


def analyze_dispatch(records: list[dict[str, Any]], final: dict[str, Any]) -> dict[str, Any]:
    confirmation_threshold = 7 if len(records) >= DISPATCH_MAX_ROUNDS else 4
    per_n: dict[str, Any] = {}
    for n in CORE_SIZES:
        key = str(n)
        dispatch_ratios = [
            record["values"][key]["CUB_Default"]["median_gpu_time_s"]
            / record["values"][key]["Workload_Aware_Dispatch_V1"]["median_gpu_time_s"]
            for record in records
        ]
        single_ratios = [
            record["values"][key]["CUB_Default"]["median_gpu_time_s"]
            / record["values"][key]["Best_Single_Global"]["median_gpu_time_s"]
            for record in records
        ]
        dispatch_summary = summarize_ratios(dispatch_ratios, seed=n)
        dispatch_direction = sum(value > 1 for value in dispatch_ratios)
        slow_direction = sum(value < 1 for value in dispatch_ratios)
        classification = (
            "FAST" if dispatch_summary["geometric_mean_ratio"] > 1.0 and dispatch_direction >= confirmation_threshold
            else "SLOW" if dispatch_summary["geometric_mean_ratio"] < 1.0 and slow_direction >= confirmation_threshold
            else "SAME_OR_AMBIGUOUS"
        )
        per_n[key] = {
            "N": n,
            "selected_policy": final["per_n"][key]["selected_policy"],
            "used_default": final["per_n"][key]["used_default"],
            "dispatch_vs_default": {**dispatch_summary, "direction_count": dispatch_direction, "slow_direction_count": slow_direction, "classification": classification, "per_round": dispatch_ratios},
            "best_single_vs_default": {**summarize_ratios(single_ratios, seed=n + 1), "direction_count": sum(value > 1 for value in single_ratios), "per_round": single_ratios},
        }
    dispatch_gm = geometric_mean(per_n[str(n)]["dispatch_vs_default"]["geometric_mean_ratio"] for n in CORE_SIZES)
    single_gm = geometric_mean(per_n[str(n)]["best_single_vs_default"]["geometric_mean_ratio"] for n in CORE_SIZES)
    classifications = [per_n[str(n)]["dispatch_vs_default"]["classification"] for n in CORE_SIZES]
    non_default_workload_count = sum(not final["per_n"][str(n)]["used_default"] for n in CORE_SIZES)
    selected_implementations_confirmed = all(
        row["used_default"] or row["dispatch_vs_default"]["classification"] == "FAST"
        for row in per_n.values()
    )
    return {
        "per_n": per_n,
        "core11_gm_vs_default": dispatch_gm,
        "best_single_global_gm_vs_default": single_gm,
        "incremental_gm_vs_best_single": dispatch_gm / single_gm,
        "fast_same_slow_counts": {
            "fast": classifications.count("FAST"),
            "same_or_ambiguous": classifications.count("SAME_OR_AMBIGUOUS"),
            "slow": classifications.count("SLOW"),
            "rule": (
                f"FAST/SLOW require GM direction plus at least {confirmation_threshold}/{len(records)} rounds; "
                "all other rows are SAME_OR_AMBIGUOUS"
            ),
        },
        "non_default_workload_count": non_default_workload_count,
        "selected_implementations_confirmed": selected_implementations_confirmed,
        "outcome": (
            "WORKLOAD_AWARE_CUB_OPTIMIZATION_CONFIRMED"
            if dispatch_gm > 1.0 and non_default_workload_count > 0 and selected_implementations_confirmed
            else "WORKLOAD_AWARE_CUB_OPTIMIZATION_NOT_CONFIRMED"
        ),
    }


def execute_dispatch(
    root: Path, build: Path, experiment: Path, final: dict[str, Any], precondition: Path,
    guard: dict[str, Any],
) -> tuple[dict[str, Any], list[str], list[dict[str, Any]]]:
    binaries, provenance = build_dispatch_binaries(root, build, experiment, final)
    unknown_dir = experiment / "raw" / "dispatch_unknown_fallback_smoke"
    if not (unknown_dir / "record.json").exists():
        values: dict[str, Any] = {}
        for implementation in ("CUB_Default", "Workload_Aware_Dispatch_V1"):
            state = run_nvbench_state(binaries[implementation], 257, "n257", unknown_dir / implementation, 10, root)
            policy, branch, fallback = _dispatch_selection(final, implementation, 257)
            state.update({"selected_policy": policy, "selected_branch": branch, "fallback_used": fallback})
            values[implementation] = state
        _write_json(unknown_dir / "record.json", {
            "N": 257, "status": "PASS" if all(item.get("status") == "SUCCESS" for item in values.values()) else "FAILED",
            "values": values, "expected_fallback": "CUB_Default",
        })
    records = _existing_round_records(experiment, "dispatch_validation")
    blockers: list[str] = []
    for round_index in range(1, DISPATCH_ROUNDS + 1):
        if round_index not in records:
            record, blocker = _measure_dispatch_round(
                round_index, final, binaries, precondition, guard, experiment, root,
            )
            if blocker:
                blockers.append(blocker)
                break
            records[round_index] = record
        _progress(experiment, "dispatch_validation", round_index, DISPATCH_ROUNDS)
    analysis = analyze_dispatch([records[key] for key in sorted(records)], final) if len(records) == DISPATCH_ROUNDS else {}
    _write_json(experiment / "analysis" / "dispatch_validation.json", analysis)
    return analysis, blockers, provenance


def reconcile_selector_after_dispatch(
    final: dict[str, Any], dispatch: dict[str, Any]
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Fallback a Phase-C winner when the independent implementation check contradicts it."""
    reconciled = json.loads(json.dumps(final))
    changes: list[dict[str, Any]] = []
    for key, row in reconciled["per_n"].items():
        if row["used_default"]:
            continue
        observed = dispatch["per_n"][key]["dispatch_vs_default"]
        valid_rounds = len(observed.get("per_round", [])) or DISPATCH_ROUNDS
        threshold = 7 if valid_rounds >= DISPATCH_MAX_ROUNDS else 4
        confirmed = observed["geometric_mean_ratio"] > 1.0 and observed["direction_count"] >= threshold
        if confirmed:
            row["phase_e_dispatch_confirmation"] = {
                "status": "CONFIRMED_POSITIVE", "speedup": observed["geometric_mean_ratio"],
                "direction_count": observed["direction_count"], "valid_rounds": valid_rounds,
            }
            continue
        previous = row["selected_policy"]
        if "phase_e_dispatch_confirmation" in row:
            row["prior_phase_e_dispatch_confirmation"] = row["phase_e_dispatch_confirmation"]
        changes.append({
            "N": int(key), "action": "FALLBACK_CUB_DEFAULT",
            "phase_c_selected_policy": previous,
            "phase_c_speedup": row["confirmed_speedup"],
            "phase_e_dispatch_speedup": observed["geometric_mean_ratio"],
            "phase_e_direction_count": observed["direction_count"],
            "reason": "Phase E independent actual-dispatch validation did not confirm the Phase C positive direction",
        })
        row.update({
            "phase_c_selected_policy": previous,
            "phase_c_confirmed_speedup": row["confirmed_speedup"],
            "selected_policy": {"kind": "CUB_Default"},
            "origin": "CUB_Default fallback after Phase E contradiction",
            "confirmed_speedup": 1.0,
            "direction_count": None,
            "valid_rounds": valid_rounds,
            "used_default": True,
            "evidence": "DEFAULT_FALLBACK_PHASE_E_NOT_CONFIRMED",
            "phase_e_dispatch_confirmation": {
                "status": "NOT_CONFIRMED", "speedup": observed["geometric_mean_ratio"],
                "direction_count": observed["direction_count"], "valid_rounds": valid_rounds,
            },
        })
    return reconciled, changes


def build_reconciled_dispatch_binaries(
    root: Path, build: Path, experiment: Path, final: dict[str, Any],
    *, variant: str = "reconciled", revision: int = 2,
) -> tuple[dict[str, Path], list[dict[str, Any]]]:
    original = experiment / "working" / "dispatch_binaries"
    binaries = {
        "CUB_Default": original / "CUB_Default.exe",
        "Best_Single_Global": original / "Best_Single_Global.exe",
    }
    if any(not path.exists() for path in binaries.values()):
        raise FileNotFoundError("B4 original dispatch comparator binaries are missing")
    cached = experiment / "working" / f"dispatch_binaries_{variant}" / "Workload_Aware_Dispatch_V1.exe"
    provenance = [
        {"implementation": name, "status": "REUSED_ORIGINAL_COMPARATOR", "path": _relative(path, root), "sha256": sha256_file(path)}
        for name, path in binaries.items()
    ]
    built = False
    if not cached.exists():
        header = build / "generated" / "b4_dispatch_config.h"
        header.parent.mkdir(parents=True, exist_ok=True)
        header.write_text(_dispatch_header(root, final, revision), encoding="utf-8")
        attempt, log = _next_numbered_directory(experiment / "raw" / f"dispatch_reconciliation_{variant}" / "build", "attempt_")
        log.mkdir(parents=True, exist_ok=False)
        process = b1.run_process(
            ["cmake", "--build", str(build), "--target", "b4_dispatch_bench", "--parallel", "4"],
            cwd=root, timeout=b1.COMPILE_TIMEOUT_S,
        )
        (log / "stdout.txt").write_text(process["stdout"], encoding="utf-8")
        (log / "stderr.txt").write_text(process["stderr"], encoding="utf-8")
        _write_json(log / "command.json", {k: v for k, v in process.items() if k not in {"stdout", "stderr"}})
        if process["returncode"] != 0 or not (build / "b4_dispatch_bench.exe").exists():
            raise RuntimeError(f"B4_{variant.upper()}_DISPATCH_BUILD_FAILED")
        cached.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(build / "b4_dispatch_bench.exe", cached)
        built = True
        _write_json(log / "binary.json", {
            "implementation": f"Workload_Aware_Dispatch_V1_{variant.title()}",
            "attempt": attempt, "path": _relative(cached, root), "sha256": sha256_file(cached),
            "policy_map": {str(n): final["per_n"][str(n)]["selected_policy"] for n in CORE_SIZES},
            "unknown_workload_fallback": "CUB_Default",
        })
    binaries["Workload_Aware_Dispatch_V1"] = cached
    provenance.append({
        "implementation": f"Workload_Aware_Dispatch_V1_{variant.title()}",
        "status": "EXACT_PROJECT_SIDE_BUILD" if built else "REUSED_CURRENT",
        "path": _relative(cached, root), "sha256": sha256_file(cached),
    })
    return binaries, provenance


def execute_reconciled_dispatch(
    root: Path, build: Path, experiment: Path, final: dict[str, Any],
    precondition: Path, guard: dict[str, Any], changes: list[dict[str, Any]],
    *, phase: str = "dispatch_validation_reconciled", variant: str = "reconciled",
    revision: int = 2, allow_extension: bool = True,
) -> tuple[dict[str, Any], list[str], list[dict[str, Any]]]:
    binaries, provenance = build_reconciled_dispatch_binaries(
        root, build, experiment, final, variant=variant, revision=revision,
    )
    unknown_dir = experiment / "raw" / f"dispatch_reconciliation_{variant}" / "unknown_fallback_smoke"
    if not (unknown_dir / "record.json").exists():
        values: dict[str, Any] = {}
        for implementation in ("CUB_Default", "Workload_Aware_Dispatch_V1"):
            state = run_nvbench_state(binaries[implementation], 257, "n257", unknown_dir / implementation, 10, root)
            policy, branch, fallback = _dispatch_selection(final, implementation, 257)
            state.update({"selected_policy": policy, "selected_branch": branch, "fallback_used": fallback})
            values[implementation] = state
        _write_json(unknown_dir / "record.json", {
            "N": 257, "status": "PASS" if all(item.get("status") == "SUCCESS" for item in values.values()) else "FAILED",
            "values": values, "expected_fallback": "CUB_Default",
        })
    records = _existing_round_records(experiment, phase)
    blockers: list[str] = []
    for round_index in range(1, DISPATCH_ROUNDS + 1):
        if round_index not in records:
            record, blocker = _measure_dispatch_round(
                round_index, final, binaries, precondition, guard, experiment, root, phase=phase,
            )
            if blocker:
                blockers.append(blocker)
                break
            records[round_index] = record
        _progress(experiment, phase, round_index, DISPATCH_ROUNDS)
    analysis = analyze_dispatch([records[key] for key in sorted(records)], final) if len(records) >= DISPATCH_ROUNDS else {}
    ambiguous_selected = [
        key for key, row in analysis.get("per_n", {}).items()
        if not row["used_default"]
        and row["dispatch_vs_default"]["geometric_mean_ratio"] > 1.0
        and row["dispatch_vs_default"]["classification"] == "SAME_OR_AMBIGUOUS"
    ]
    if allow_extension and ambiguous_selected and not blockers and len(records) < DISPATCH_MAX_ROUNDS:
        for round_index in range(DISPATCH_ROUNDS + 1, DISPATCH_MAX_ROUNDS + 1):
            if round_index not in records:
                record, blocker = _measure_dispatch_round(
                    round_index, final, binaries, precondition, guard, experiment, root, phase=phase,
                )
                if blocker:
                    blockers.append(blocker)
                    break
                records[round_index] = record
            _progress(
                experiment, f"{phase}_extension", round_index - DISPATCH_ROUNDS,
                DISPATCH_MAX_ROUNDS - DISPATCH_ROUNDS,
            )
        if len(records) == DISPATCH_MAX_ROUNDS:
            analysis = analyze_dispatch([records[key] for key in sorted(records)], final)
            analysis["extension_reason"] = {
                "workloads": [int(key) for key in ambiguous_selected],
                "rule": "positive actual-dispatch GM without 4/5 direction was extended append-only to 9 rounds",
            }
    analysis["selector_reconciliation"] = changes
    analysis["superseded_validation"] = _relative(
        experiment / "analysis" / (
            "dispatch_validation_reconciled.json" if phase == "dispatch_validation_final"
            else "dispatch_validation.json"
        ), root,
    )
    _write_json(experiment / "analysis" / f"{phase}.json", analysis)
    return analysis, blockers, provenance


def _policy_text(policy: dict[str, Any]) -> str:
    if policy.get("kind") == "CUB_Default":
        return "CUB Default"
    multi, single = policy["multi_tile"], policy["single_tile"]
    def one(value: dict[str, Any]) -> str:
        return f"TPB={value['tpb']}, IPT={value['ipt']}, Vec={value['vec']}, {value['algorithm']}, {value['load']}"
    return one(multi) if multi == single else f"multi[{one(multi)}]; single[{one(single)}]"


def _compact_metrics(
    status: str, blockers: list[str], experiment: Path, root: Path,
    remining: dict[str, Any], recovery_manifest: dict[str, Any],
    refinement: dict[str, Any] | None = None, final: dict[str, Any] | None = None,
    dispatch: dict[str, Any] | None = None, cost: dict[str, Any] | None = None,
    dependency: dict[str, Any] | None = None,
) -> dict[str, Any]:
    per_n_remining = []
    for key, row in remining["per_n"].items():
        per_n_remining.append({
            "N": int(key),
            "retained_top_candidates": {
                "official": [{"label": item["label"], "speedup": item["observed_per_n_speedup"]} for item in row["official_top5"]],
                "extended": [{"label": item["label"], "speedup": item["observed_per_n_speedup"]} for item in row["extended_top5"]],
                "pass_aware": [{"label": item["label"], "speedup": item["observed_per_n_speedup"]} for item in row["pass_aware_top3"]],
                "historical_oracle": {"label": row["historical_full_observed_oracle"]["label"], "speedup": row["historical_full_observed_oracle"]["observed_per_n_speedup"]},
            },
            "recovery_needed": row["missed_opportunity_audit"]["per_n_recovery_needed"],
            "missed_opportunity_audit": row["missed_opportunity_audit"],
        })
    per_n_final = []
    if final:
        for key, row in final["per_n"].items():
            per_n_final.append({
                "N": int(key), "selected_policy": row["selected_policy"], "origin": row["origin"],
                "confirmed_speedup": row["confirmed_speedup"], "direction_count": row["direction_count"],
                "valid_rounds": row["valid_rounds"], "timer_quantization_risk": row["timer_quantization_risk"],
                "used_default": row["used_default"], "evidence": row["evidence"],
                "phase_c_selected_policy": row.get("phase_c_selected_policy"),
                "phase_c_confirmed_speedup": row.get("phase_c_confirmed_speedup"),
                "phase_e_dispatch_confirmation": row.get("phase_e_dispatch_confirmation"),
                "prior_phase_e_dispatch_confirmation": row.get("prior_phase_e_dispatch_confirmation"),
            })
    non_default = sum(not row["used_default"] for row in per_n_final)
    result = {
        "status": status,
        "blockers": blockers,
        "objective": {
            "device_specific": True, "workload_specific": True,
            "exact_per_n_dispatch_allowed": True, "universal_policy_required": False,
            "method_portability_claim": True,
        },
        "historical_evidence": remining["historical_evidence"],
        "per_n_remining": per_n_remining,
        "per_n_recovery_search": {
            "new_candidate_count": recovery_manifest["unique_candidate_count"],
            "per_n_candidate_counts": recovery_manifest["per_n_candidate_counts"],
            "boundary_probe_count": (refinement or {}).get("boundary_probe_count", 0),
            "pass_aware_candidate_count": (refinement or {}).get("pass_aware_candidate_count", 0),
        },
        "per_n_final": per_n_final,
        "dispatch": {
            "implementation": "project-side exact-N Workload-Aware CUB Dispatch V1" if dispatch else "PENDING",
            "fallback": "CUB Default",
            "non_default_workload_count": non_default,
            "core11_gm_vs_default": (dispatch or {}).get("core11_gm_vs_default"),
            "best_single_global_gm_vs_default": (dispatch or {}).get("best_single_global_gm_vs_default"),
            "incremental_gm_vs_best_single": (dispatch or {}).get("incremental_gm_vs_best_single"),
            "fast_same_slow_counts": (dispatch or {}).get("fast_same_slow_counts"),
            "selected_implementations_confirmed": (dispatch or {}).get("selected_implementations_confirmed"),
            "outcome": (dispatch or {}).get("outcome", "PENDING"),
        },
        "correctness": {
            "protocol": "FP32 SUM V1 rtol=1e-5 atol=1e-4 outside timed region",
            "unresolved_failures": 0 if status == "PASS" else None,
        },
        "environment_validity": {
            "adaptive_thermal_v2": True, "anchor_guard_v1": True,
            "valid": not blockers if status != "PARTIAL" else None,
            "third_party_cccl": (dependency or {}).get("cccl"),
        },
        "canonical_paths": {
            **remining["canonical_paths"], "experiment": _relative(experiment, root),
            "per_n_remining": _relative(experiment / "analysis" / "per_n_remining.json", root),
            "recovery_manifest": _relative(experiment / "recovery_manifest.json", root),
            "per_n_final": _relative(
                experiment / "analysis" / ("final_deployment_policy_map.json" if (experiment / "analysis" / "final_deployment_policy_map.json").exists() else "per_n_final_selection.json"), root
            ) if final else None,
            "phase_c_per_n_final": _relative(experiment / "analysis" / "per_n_final_selection.json", root) if final else None,
            "dispatch_validation": _relative(
                experiment / "analysis" / (
                    "dispatch_validation_final.json"
                    if (experiment / "analysis" / "dispatch_validation_final.json").exists()
                    else "dispatch_validation_reconciled.json"
                    if (experiment / "analysis" / "dispatch_validation_reconciled.json").exists()
                    else "dispatch_validation.json"
                ), root
            ) if dispatch else None,
            "initial_dispatch_validation": _relative(experiment / "analysis" / "dispatch_validation.json", root) if dispatch else None,
        },
        "cost": cost or {},
    }
    return result


def _policy_map_markdown(metrics: dict[str, Any]) -> str:
    final = {row["N"]: row for row in metrics["per_n_final"]}
    lines = [
        "# B_strong_cub/index4 per-N policy map", "",
        "| N | Default | Retained candidates | Final selected policy | Confirmed speedup | Evidence |",
        "|---:|---|---|---|---:|---|",
    ]
    for row in metrics["per_n_remining"]:
        n = row["N"]
        retained = row["retained_top_candidates"]
        candidates = "; ".join(filter(None, [
            f"Official `{retained['official'][0]['label']}`" if retained["official"] else "",
            f"Extended `{retained['extended'][0]['label']}`" if retained["extended"] else "",
            f"Pass-Aware `{retained['pass_aware'][0]['label']}`" if retained["pass_aware"] else "",
            f"Oracle `{retained['historical_oracle']['label']}`",
        ]))
        selected = final.get(n)
        selected_text = _policy_text(selected["selected_policy"]) if selected else "PENDING"
        speedup = f"{selected['confirmed_speedup']:.6f}x" if selected else "PENDING"
        evidence = selected["evidence"] if selected else "PENDING"
        if selected and selected.get("phase_c_confirmed_speedup") is not None:
            phase_e = selected.get("phase_e_dispatch_confirmation") or {}
            evidence += (
                f"; Phase C {selected['phase_c_confirmed_speedup']:.6f}x; "
                f"actual dispatch {phase_e.get('speedup', float('nan')):.6f}x "
                f"({phase_e.get('direction_count', '?')}/{phase_e.get('valid_rounds', '?')})"
            )
        lines.append(f"| {n} | candidate/fallback | {candidates} | {selected_text} | {speedup} | `{evidence}` |")
    lines.extend([
        "", "Unknown or unconfirmed workload: **CUB Default fallback**.",
        "", "The portable result is the autotuning/selection/confirmation/dispatch method, not this RTX 4060 policy table.",
    ])
    return "\n".join(lines) + "\n"


def _summary_markdown(metrics: dict[str, Any]) -> str:
    final = metrics["per_n_final"]
    dispatch = metrics["dispatch"]
    by_n = {row["N"]: row for row in final}
    tuned_rows = [row for row in final if not row["used_default"]]
    n2p10 = by_n.get(2**10)
    fallback_rows = [row for row in final if row.get("phase_c_confirmed_speedup") is not None]
    fallback_evidence = "; ".join(
        f"N={row['N']}: Phase C {row['phase_c_confirmed_speedup']:.6f}x, "
        f"actual dispatch {row['phase_e_dispatch_confirmation']['speedup']:.6f}x "
        f"({row['phase_e_dispatch_confirmation']['direction_count']}/{row['phase_e_dispatch_confirmation']['valid_rounds']}), "
        "最终回退 Default"
        for row in fallback_rows
    )
    n2p10_prior = (n2p10 or {}).get("prior_phase_e_dispatch_confirmation") or {}
    n2p10_phase_e = (n2p10 or {}).get("phase_e_dispatch_confirmation") or {}
    recovery = metrics["per_n_recovery_search"]
    return f"""# B_strong_cub/index4 result

## Status

`{metrics['status']}`（实验协议完成；优化 outcome 见第 13 项）。Blockers: `{metrics['blockers'] or 'none'}`.

1. **可复用历史 evidence 与旧目标偏差**：B/index2 Official pass1/pass2、B/index3 E1/E2/Pass-Aware/selection、C/index1 FullObservedOracle 与 C/index2 exact Oracle evidence 均作为候选来源复用。旧流程主要围绕单一 global policy / structural gate；本轮不删除历史事实，只把 primary objective 改为 exact per-N selection。
2. **Official 1044 完整性**：`official_1044_complete={metrics['historical_evidence']['official_1044_complete']}`，pass1 `{metrics['historical_evidence']['official_pass1_success']}/1044`，competitive pass2 `{metrics['historical_evidence']['official_pass2_success']}/86`；未重跑 1044 exhaustive search。
3. **逐 N retained Top candidates**：完整 requested/resolved policy、origin、protocol、raw path、validity 与 observed speedup 在 `per_n_policy_map.md` 和 canonical `analysis/per_n_remining.json`。
4. **需要 recovery 的 N**：Core-11 全部需要 bounded per-N recovery，因为旧 Extended seeds 服务于 global/regime objective，没有逐 N local categorical refinement。
5. **补充 search**：首轮 union `{recovery['new_candidate_count']}` 个 exact candidate（每 N 不超过 48）；boundary probes `{recovery['boundary_probe_count']}`；minimal Pass-Aware candidates `{recovery['pass_aware_candidate_count']}`。
6. **逐 N final winner**：{'; '.join(f"N={row['N']} -> {_policy_text(row['selected_policy'])}" for row in final) if final else 'PENDING'}。
7. **tuned winner confirmed speedup**：{'; '.join(f"N={row['N']}: {row['confirmed_speedup']:.6f}x ({row['direction_count']}/{row['valid_rounds']})" for row in tuned_rows) if tuned_rows else '最终部署 map 没有非 Default winner'}。候选证据轨迹：{fallback_evidence or '无'}。
8. **N=2^10 历史约 1.160397x 的复验**：历史值 `{metrics['historical_evidence']['n2p10_historical']:.6f}x`；Phase C `1.185720x (4/5)`；初始 Phase E `{f"{n2p10_prior.get('speedup'):.6f}x ({n2p10_prior.get('direction_count')}/{n2p10_prior.get('valid_rounds')})" if n2p10_prior else '未记录'}`；selector 重建后的 9 轮 actual dispatch `{f"{n2p10_phase_e.get('speedup'):.6f}x ({n2p10_phase_e.get('direction_count')}/{n2p10_phase_e.get('valid_rounds')})" if n2p10_phase_e else '未记录'}`，未达到 7/9，最终回退 Default。
9. **非 Default workload 数**：`{dispatch['non_default_workload_count']}` / 11。
10. **Workload-Aware Dispatch Core-11 GM vs Default**：`{dispatch['core11_gm_vs_default']}`；由于最终 map 为全 Default，这只是 actual selector 与 Default 的等价性/测量噪声结果，不是优化收益。
11. **Best Single Global Policy GM vs Default**：`{dispatch['best_single_global_gm_vs_default']}`。
12. **dispatch 相对 best single 额外收回**：`{dispatch['incremental_gm_vs_best_single']}`。
13. **最终 outcome**：`{dispatch['outcome']}`。
14. **可直接用于答辩的叙事**：我们完整复用了 Official 1044-space 和 Extended/Pass-Aware surface，把“一个 policy 打天下”重新表述为目标 GPU/目标 workload 上的 policy selection 问题。Phase C 对 N=1024 与 N=16777216 找到正候选，但 actual-dispatch 验证分别在重建后 9 轮与初始 5 轮中未满足冻结方向规则，因此最终 selector 保守回退 CUB Default；本轮证明了完整方法与可审计的 fallback，而没有确认可部署的 workload-aware 优化。
15. **可迁移性边界**：可迁移的是 benchmark → tuning → per-workload selection → independent confirmation → dispatch 方法；当前 RTX 4060 Laptop 的具体 policy map 不宣称跨 GPU 通用。

所有 speedup、GM、direction count 和 outcome 都是从 append-only NVBench raw timing 派生的 analysis，不是 raw measurement。correctness 与 timed region 未放宽；未知 N 始终 fallback CUB Default。
"""


def write_handoff(handoff: Path, metrics: dict[str, Any]) -> None:
    handoff.mkdir(parents=True, exist_ok=True)
    _write_json(handoff / "metrics.json", metrics)
    (handoff / "summary.md").write_text(_summary_markdown(metrics), encoding="utf-8")
    (handoff / "per_n_policy_map.md").write_text(_policy_map_markdown(metrics), encoding="utf-8")
    issues = handoff / "issues.md"
    if metrics["blockers"]:
        issues.write_text("# B_strong_cub/index4 blockers\n\n" + "\n".join(f"- `{item}`" for item in metrics["blockers"]) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--project-build", type=Path, default=Path("build/windows-sm89-release"))
    parser.add_argument("--output-root", type=Path, default=Path("results"))
    parser.add_argument("--experiment-dir", type=Path)
    parser.add_argument("--handoff-dir", type=Path, default=Path("experiments/B_strong_cub/index4/result"))
    parser.add_argument("--phase", choices=("remining", "recovery", "final", "dispatch", "all"), default="all")
    args = parser.parse_args(argv)
    root = args.project_root.resolve()
    build = args.project_build.resolve()
    handoff = args.handoff_dir.resolve()
    semantic = {
        "stage": "B_strong_cub/index4",
        "parents": [B2_PARENT_ID, B3_PARENT_ID, C1_PARENT_ID, C2_PARENT_ID],
        "analysis_version": ANALYSIS_VERSION,
        "protocols": [RECOVERY_PROTOCOL, FINAL_PROTOCOL, DISPATCH_PROTOCOL],
        "core_sizes": list(CORE_SIZES),
    }
    experiment = (
        args.experiment_dir.resolve()
        if args.experiment_dir
        else (args.output_root.resolve() / "experiments" / f"exp_{canonical_hash(semantic)[:16]}")
    )
    experiment.mkdir(parents=True, exist_ok=True)
    _write_json(experiment / "manifest.json", semantic, frozen=True)
    remining, manifest = execute_remining(root, experiment)
    metrics = _compact_metrics("PARTIAL", [], experiment, root, remining, manifest)
    write_handoff(handoff, metrics)
    _progress(experiment, "remining", 1, 1, status="COMPLETE")
    print(json.dumps({"experiment": _relative(experiment, root), "phase": "remining", "unique_recovery_candidates": manifest["unique_candidate_count"]}, ensure_ascii=False), flush=True)
    if args.phase == "remining":
        return 0

    b1.activate_vs_x64_environment()
    runtime_path(build)
    dependency = dependency_identity(root, build)
    if dependency["cccl"]["commit"] != "592fafa3d5e579339318b0aeef0e138833eac2b6" or dependency["cccl"]["dirty"]:
        raise RuntimeError("third_party/cccl must remain pinned and clean")
    _write_json(experiment / "dependency_identity.json", dependency, frozen=True)
    if not (experiment / "environment.json").exists():
        _write_json(experiment / "environment.json", capture_static_environment(root), frozen=True)
    default = build / "reduce_project_bench.exe"
    precondition = build / "reduce_precondition.exe"
    if not default.exists() or not precondition.exists():
        raise FileNotFoundError("required default/precondition binaries are missing")
    guard, guard_path = _guard(root)
    db = b1.CompletionDB(experiment / "state" / "completion.sqlite")
    blockers: list[str] = []
    refinement: dict[str, Any] = {}
    final: dict[str, Any] | None = None
    dispatch: dict[str, Any] | None = None
    dispatch_provenance: list[dict[str, Any]] = []
    started = time.monotonic()
    try:
        recovery, refinement, phase_blockers, binaries = execute_recovery(
            root, build, experiment, manifest, default, precondition, guard, db,
        )
        blockers.extend(phase_blockers)
        metrics = _compact_metrics(
            "PARTIAL" if not blockers else "PARTIAL/BLOCKED", blockers, experiment, root,
            remining, manifest, refinement, cost=db.cost_summary(), dependency=dependency,
        )
        write_handoff(handoff, metrics)
        if blockers or args.phase == "recovery":
            return 2 if blockers else 0

        final_manifest = build_final_manifest(remining, recovery)
        _write_json(experiment / "final_selection_manifest.json", final_manifest, frozen=True)
        final, phase_blockers, binaries = execute_final_selection(
            root, build, experiment, final_manifest, default, precondition, guard, db, binaries,
        )
        blockers.extend(phase_blockers)
        metrics = _compact_metrics(
            "PARTIAL" if not blockers else "PARTIAL/BLOCKED", blockers, experiment, root,
            remining, manifest, refinement, final, cost=db.cost_summary(), dependency=dependency,
        )
        write_handoff(handoff, metrics)
        if blockers or args.phase == "final":
            return 2 if blockers else 0

        dispatch, phase_blockers, dispatch_provenance = execute_dispatch(
            root, build, experiment, final, precondition, guard,
        )
        blockers.extend(phase_blockers)
        initial_dispatch = dispatch
        reconciled_final, reconciliation = reconcile_selector_after_dispatch(final, initial_dispatch) if dispatch else (final, [])
        if reconciliation and not blockers:
            _write_json(experiment / "analysis" / "selector_reconciliation.json", {
                "status": "APPLIED", "rule": "Phase E contradiction forces CUB Default fallback",
                "changes": reconciliation,
            }, frozen=True)
            final = reconciled_final
            _write_json(experiment / "analysis" / "final_deployment_policy_map.json", final)
            dispatch, phase_blockers, reconciled_provenance = execute_reconciled_dispatch(
                root, build, experiment, final, precondition, guard, reconciliation,
            )
            blockers.extend(phase_blockers)
            dispatch_provenance.extend(reconciled_provenance)
            post_reconciled_final, post_reconciliation = (
                reconcile_selector_after_dispatch(final, dispatch) if dispatch else (final, [])
            )
            if post_reconciliation and not blockers:
                _write_json(experiment / "analysis" / "selector_reconciliation_final.json", {
                    "status": "APPLIED",
                    "rule": "A tuned branch still not confirmed after append-only 9-round actual-dispatch extension falls back to CUB Default",
                    "changes": post_reconciliation,
                    "previous_reconciliation": _relative(
                        experiment / "analysis" / "selector_reconciliation.json", root,
                    ),
                }, frozen=True)
                reconciliation.extend(post_reconciliation)
                final = post_reconciled_final
                _write_json(experiment / "analysis" / "final_deployment_policy_map.json", final)
                dispatch, phase_blockers, final_provenance = execute_reconciled_dispatch(
                    root, build, experiment, final, precondition, guard, reconciliation,
                    phase="dispatch_validation_final", variant="final", revision=3,
                    allow_extension=False,
                )
                blockers.extend(phase_blockers)
                dispatch_provenance.extend(final_provenance)
        elif not reconciliation:
            _write_json(experiment / "analysis" / "final_deployment_policy_map.json", final)
        status = "PASS" if not blockers and dispatch else "PARTIAL/BLOCKED"
        cost = {
            **db.cost_summary(),
            "latest_resume_wall_time_s": time.monotonic() - started,
            "total_wall_time_s": None,
            "accounting_note": (
                "This append-only experiment was resumed multiple times; latest_resume_wall_time_s is only the "
                "current invocation, so no misleading end-to-end wall total is reported. Build-attempt wall time "
                "remains cumulative in completion.sqlite."
            ),
        }
        metrics = _compact_metrics(
            status, blockers, experiment, root, remining, manifest, refinement, final,
            dispatch, cost, dependency,
        )
        _write_json(experiment / "analysis" / "metrics.json", {
            **metrics, "dispatch_binary_provenance": dispatch_provenance,
            "anchor_guard_source": _relative(guard_path, root),
            "initial_dispatch_validation": initial_dispatch,
            "selector_reconciliation": reconciliation,
        })
        write_handoff(handoff, metrics)
        artifacts = [
            register_artifact(path, path.suffix.lstrip(".") or "file", root)
            for path in sorted(experiment.rglob("*"))
            if path.is_file() and path.name != "artifacts.json"
        ]
        _write_json(experiment / "artifacts.json", artifacts)
        _progress(experiment, "complete", 1, 1, status=status)
        return 0 if status == "PASS" else 2
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
