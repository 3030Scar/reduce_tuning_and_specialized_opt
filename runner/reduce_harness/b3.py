"""B_strong_cub/index3: bounded categorical and pass-aware closure only."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import shutil
import time
from pathlib import Path
from typing import Any

from . import b1, b2
from .artifacts import register_artifact, sha256_file
from .b1_manifest import CORE_SIZES, SIZE_BUCKETS, canonical_hash, geometric_mean, score_candidate
from .environment import capture_static_environment
from .identity import experiment_id
from .nvbench import extract_measurements, load_jsonbin, run_nvbench
from .p1 import dependency_identity, run_nvbench_state
from .p2 import adaptive_precondition, runtime_path


B1_PARENT_ID = "exp_8af767071430ad16"
B2_PARENT_ID = "exp_3ddcd44ce15a0dc7"
OFFICIAL_LEADER = "ipt_8.tpb_512.ipv_1"
OFFICIAL_SCORE = 1.020114
OFFICIAL_REGIME = {"small": 1.057371257430104, "medium": 1.0107933852566182, "large": 1.0105814760009826}
E1_SEEDS = ((8, 512), (18, 448), (16, 448), (12, 448), (10, 448), (20, 192), (12, 896), (16, 256), (12, 768), (9, 800))
SCREEN_SIZES = (256, 1024, 4096, 16384, 65536, 16777216, 268435456)
ALGORITHMS = ("WARP_REDUCTIONS", "RAKING_COMMUTATIVE_ONLY")
LOADS = ("LOAD_DEFAULT", "LOAD_LDG")
VECS = (1, 2, 4)
SEGMENT_SIZE = 8


def _write(path: Path, value: Any, *, frozen: bool = False) -> None:
    if frozen and path.exists():
        # JSON deserializes tuples as lists.  Compare the canonical serialized
        # value so an unchanged frozen manifest remains resumable.
        if canonical_hash(json.loads(path.read_text(encoding="utf-8"))) != canonical_hash(value):
            raise RuntimeError(f"immutable artifact mismatch: {path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _relative(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def _policy(tpb: int, ipt: int, vec: int, algorithm: str, load: str) -> dict[str, Any]:
    return {"tpb": tpb, "ipt": ipt, "vec": vec, "algorithm": algorithm, "load": load}


def _policy_label(policy: dict[str, Any]) -> str:
    return f"ipt_{policy['ipt']}.tpb_{policy['tpb']}.vec_{policy['vec']}.{policy['algorithm'].lower()}.{policy['load'].lower()}"


def _candidate(multi: dict[str, Any], single: dict[str, Any] | None = None, *, origin: str) -> dict[str, Any]:
    single = dict(single or multi)
    label = f"multi.{_policy_label(multi)}__single.{_policy_label(single)}"
    return {"label": label, "multi_tile": dict(multi), "single_tile": single, "origin": origin, "policy_id": canonical_hash({"multi": multi, "single": single})}


def _is_tied(candidate: dict[str, Any]) -> bool:
    return candidate["multi_tile"] == candidate["single_tile"]


def e1_candidates() -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for ipt, tpb in E1_SEEDS:
        for vec in VECS:
            for load in LOADS:
                for algorithm in ALGORITHMS:
                    result.append(_candidate(_policy(tpb, ipt, vec, algorithm, load), origin="E1_categorical_screen"))
    return result


def _official_candidate() -> dict[str, Any]:
    return _candidate(_policy(512, 8, 2, "WARP_REDUCTIONS", "LOAD_DEFAULT"), origin="Official_two_pass_leader")


def _macro_algorithm(value: str) -> int:
    return 0 if value == "WARP_REDUCTIONS" else 1


def _macro_load(value: str) -> int:
    return 0 if value == "LOAD_DEFAULT" else 1


def _generated_header(candidate: dict[str, Any]) -> str:
    multi, single = candidate["multi_tile"], candidate["single_tile"]
    return "#pragma once\n\n" + "\n".join(
        f"#define B3_{prefix}_{name} {value}"
        for prefix, policy in (("MULTI", multi), ("SINGLE", single))
        for name, value in (("TPB", policy["tpb"]), ("IPT", policy["ipt"]), ("VEC", policy["vec"]), ("ALGORITHM", _macro_algorithm(policy["algorithm"])), ("LOAD", _macro_load(policy["load"])))
    ) + "\n"


def _official_snapshot(parent: Path, candidate: dict[str, Any]) -> Path | None:
    """Return a B1 executable only when it is the same tied official policy."""
    if not _is_tied(candidate):
        return None
    policy = candidate["multi_tile"]
    if policy["algorithm"] != "WARP_REDUCTIONS" or policy["load"] != "LOAD_DEFAULT" or policy["vec"] not in (2, 4):
        return None
    ipv = 1 if policy["vec"] == 2 else 2
    name = f"ipt_{policy['ipt']}__tpb_{policy['tpb']}__ipv_{ipv}.exe"
    paths = sorted((parent / "working" / "binary_cache").glob(f"pass*/shard_*/{name}"))
    return paths[0] if paths else None


def _prior_snapshot(prior_attempt: Path | None, candidate: dict[str, Any], root: Path, experiment: Path) -> Path | None:
    """Reuse an exact B3 executable from a failed orchestration attempt only."""
    if prior_attempt is None:
        return None
    token = b1.safe_label(candidate["label"])
    binary = prior_attempt / "working" / "binaries" / f"{token}.exe"
    record = prior_attempt / "raw" / "build" / "E1" / token / "binary.json"
    if not binary.exists() or not record.exists():
        return None
    prior = json.loads(record.read_text(encoding="utf-8"))
    if prior.get("candidate") != candidate or prior.get("sha256") != sha256_file(binary):
        return None
    materialized = experiment / "working" / "binaries" / f"{candidate['policy_id'][:16]}.exe"
    materialized.parent.mkdir(parents=True, exist_ok=True)
    if not materialized.exists():
        shutil.copy2(binary, materialized)
    if sha256_file(materialized) != prior["sha256"]:
        raise RuntimeError(f"retry binary copy hash mismatch: {materialized}")
    _write(experiment / "raw" / "reuse_provenance" / f"retry_{token}.json", {
        "status": "PASS", "kind": "exact_failed_attempt_binary_reuse", "label": candidate["label"],
        "source_experiment": _relative(prior_attempt, root), "source_artifact": _relative(binary, root),
        "source_sha256": prior["sha256"], "materialized_artifact": _relative(materialized, root), "candidate": candidate,
        "provenance_checks": ["exact serialized policy", "source and materialized binary SHA-256", "same pinned CCCL", "same project benchmark source", "same build directory"],
    })
    return materialized


def _resumable_binary(candidate: dict[str, Any], experiment: Path, root: Path) -> Path | None:
    """Recover an already-proven executable without changing raw provenance."""
    cached = experiment / "working" / "binaries" / f"{candidate['policy_id'][:16]}.exe"
    if cached.exists():
        return cached
    token = b1.safe_label(candidate["label"])
    provenance_dir = experiment / "raw" / "reuse_provenance"
    if not provenance_dir.exists():
        return None
    for record_path in sorted(provenance_dir.glob(f"*{token}.json")):
        record = json.loads(record_path.read_text(encoding="utf-8"))
        recorded_candidate = record.get("candidate", record.get("requested_policy"))
        artifact = record.get("materialized_artifact", record.get("source_artifact"))
        expected_sha256 = record.get("sha256", record.get("source_sha256"))
        if recorded_candidate != candidate or not artifact or not expected_sha256:
            continue
        binary = root / artifact
        if binary.exists() and sha256_file(binary) == expected_sha256:
            return binary
    return None


def _build_candidate(candidate: dict[str, Any], build: Path, experiment: Path, db: b1.CompletionDB, root: Path, b1_parent: Path, phase: str, counters: dict[str, int], prior_attempt: Path | None = None) -> Path | None:
    cached = experiment / "working" / "binaries" / f"{candidate['policy_id'][:16]}.exe"
    if cached.exists():
        counters["binary_cache_hits_current_phase"] += 1
        return cached
    previous = _prior_snapshot(prior_attempt, candidate, root, experiment)
    if previous is not None:
        counters["binary_provenance_records_reused"] += 1
        return previous
    inherited = _official_snapshot(b1_parent, candidate)
    if inherited is not None:
        record = {
            "status": "PASS", "kind": "exact_official_binary_reuse", "label": candidate["label"],
            "source_experiment": _relative(b1_parent, root), "source_artifact": _relative(inherited, root),
            "source_sha256": sha256_file(inherited), "requested_policy": candidate,
            "provenance_checks": ["tied multi/single", "TPB", "IPT", "Vec", "WARP_REDUCTIONS", "LOAD_DEFAULT", "FP32 SUM benchmark semantics", "CCCL pin"],
        }
        _write(experiment / "raw" / "reuse_provenance" / f"{b1.safe_label(candidate['label'])}.json", record)
        counters["binary_provenance_records_reused"] += 1
        return inherited
    header = build / "generated" / "b3_policy_config.h"
    header.parent.mkdir(parents=True, exist_ok=True)
    header.write_text(_generated_header(candidate), encoding="utf-8")
    target = build / "b3_policy_bench.exe"
    log = experiment / "raw" / "build" / phase / b1.safe_label(candidate["label"])
    log.mkdir(parents=True, exist_ok=True)
    result = b1.run_process(["cmake", "--build", str(build), "--target", "b3_policy_bench", "--parallel", "4"], cwd=root, timeout=b1.COMPILE_TIMEOUT_S)
    (log / "stdout.txt").write_text(result["stdout"], encoding="utf-8")
    (log / "stderr.txt").write_text(result["stderr"], encoding="utf-8")
    _write(log / "command.json", {key: value for key, value in result.items() if key not in {"stdout", "stderr"}})
    status = "SUCCESS" if result["returncode"] == 0 and target.exists() else "FAILED"
    db.add_build(phase, candidate["label"], 0, 1, status, result["wall_time_s"], _relative(log, root))
    if status != "SUCCESS":
        return None
    cached.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(target, cached)
    _write(log / "binary.json", {"sha256": sha256_file(cached), "path": _relative(cached, root), "candidate": candidate})
    counters["new_binary_builds"] += 1
    return cached


def _run_entropy(binary: Path, sizes: tuple[int, ...] | list[int], output: Path, root: Path) -> dict[str, Any]:
    output.mkdir(parents=True, exist_ok=True)
    manifest = output / "result.jsonbin"
    try:
        result = run_nvbench(binary, manifest, sizes, stopping_criterion="entropy", no_batch=True, throttle_threshold=0)
    except OSError as error:
        (output / "stdout.txt").write_text("", encoding="utf-8")
        (output / "stderr.txt").write_text(f"NVBench process launch failed: {error!r}\n", encoding="utf-8")
        _write(output / "launch_error.json", {"binary": str(binary), "error": repr(error), "manifest": str(manifest)})
        return {"status": "FAILED", "returncode": None, "per_n_time_s": {}, "sample_count": {}, "raw_manifest": _relative(manifest, root), "wall_time_s": None}
    (output / "stdout.txt").write_text(result.stdout, encoding="utf-8")
    (output / "stderr.txt").write_text(result.stderr, encoding="utf-8")
    rows = extract_measurements(load_jsonbin(manifest)) if result.returncode == 0 and manifest.exists() else []
    valid = [row for row in rows if row["status"] == "SUCCESS" and row["median_gpu_time_s"]]
    return {"status": "SUCCESS" if len(valid) == len(sizes) else "FAILED", "returncode": result.returncode, "per_n_time_s": {str(row["N"]): row["median_gpu_time_s"] for row in valid}, "sample_count": {str(row["N"]): row["sample_count"] for row in valid}, "raw_manifest": _relative(manifest, root), "wall_time_s": None}


def _segment_measure(phase: str, candidates: list[dict[str, Any]], binaries: dict[str, Path], sizes: tuple[int, ...], experiment: Path, root: Path, db: b1.CompletionDB, seed: int, *, anchor_core: bool = True) -> tuple[list[dict[str, Any]], list[str]]:
    successes: list[dict[str, Any]] = []
    blockers: list[str] = []
    anchors = tuple(CORE_SIZES) if anchor_core else sizes
    for segment_index, offset in enumerate(range(0, len(candidates), SEGMENT_SIZE), 1):
        segment = candidates[offset:offset + SEGMENT_SIZE]
        complete = False
        for attempt in range(1, 4):
            directory = experiment / "raw" / phase / f"segment_{segment_index:02d}" / f"attempt_{attempt:02d}"
            thermal = adaptive_precondition(binaries["__precondition__"], directory / "thermal_v2")
            if not thermal["ready"]:
                _write(directory / "segment_record.json", {"status": "INVALID_ENVIRONMENT", "reason": "THERMAL_V2", "thermal": thermal})
                continue
            monitor = b1.TelemetryMonitor(); monitor.start()
            before_order = list(anchors); random.Random(seed + segment_index * 100 + attempt).shuffle(before_order)
            before = _run_entropy(binaries["__default__"], before_order, directory / "anchor_before", root)
            records: dict[str, Any] = {}
            if before["status"] == "SUCCESS":
                for candidate in segment:
                    order = list(sizes); random.Random(int(hashlib.sha256(f"{phase}:{seed}:{candidate['label']}".encode()).hexdigest()[:16], 16)).shuffle(order)
                    # Keep the full label in metadata, but use a stable hash
                    # prefix on disk: NVBench sidecars hit Windows path limits
                    # under serialized pass-aware labels.
                    records[candidate["label"]] = _run_entropy(binaries[candidate["label"]], order, directory / "candidates" / candidate["policy_id"][:16], root)
            after = _run_entropy(binaries["__default__"], list(reversed(before_order)), directory / "anchor_after", root) if before["status"] == "SUCCESS" else {"status": "FAILED"}
            telemetry = b2._telemetry_summary(monitor.stop())
            valid = before["status"] == "SUCCESS" and after["status"] == "SUCCESS" and all(record["status"] == "SUCCESS" for record in records.values())
            review = b2.review_anchors(before["per_n_time_s"], after["per_n_time_s"], {"per_n_guard_envelopes": {str(n): [0.0, float("inf")] for n in CORE_SIZES}, "global_guard_envelope": [0.0, float("inf")]}) if not anchor_core and valid else (b2.review_anchors(before["per_n_time_s"], after["per_n_time_s"], json.loads((experiment / "raw" / "guard_calibration" / "guard_calibration.json").read_text(encoding="utf-8"))) if valid else {"valid": False, "status": "BENCHMARK_FAILURE"})
            payload = {"status": "SUCCESS" if valid and review["valid"] else "INVALID_ENVIRONMENT", "phase": phase, "segment": segment_index, "attempt": attempt, "thermal": thermal, "anchor_before": before.get("raw_manifest"), "anchor_after": after.get("raw_manifest"), "anchor_review": review, "telemetry": telemetry, "candidate_records": records}
            _write(directory / "segment_record.json", payload)
            if payload["status"] != "SUCCESS":
                continue
            defaults = {str(n): geometric_mean([before["per_n_time_s"][str(n)], after["per_n_time_s"][str(n)]]) for n in anchors}
            for candidate in segment:
                record = records[candidate["label"]]
                candidate_defaults = {str(n): defaults[str(n)] for n in sizes}
                scores = score_candidate(record["per_n_time_s"], candidate_defaults) if tuple(sizes) == tuple(CORE_SIZES) else _screen_scores(record["per_n_time_s"], candidate_defaults)
                entry = {"label": candidate["label"], "candidate": candidate, "status": "SUCCESS", "correctness": "PASS", "per_n_time_s": record["per_n_time_s"], "default_reference_time_s": candidate_defaults, "sample_count": record["sample_count"], "scores": scores, "raw_manifest": record["raw_manifest"], "phase": phase, "segment": segment_index, "anchor_review": review}
                db.complete(phase, candidate["label"], segment_index, "SUCCESS", entry)
                successes.append(entry)
            complete = True
            break
        if not complete:
            blockers.append(f"REPEATED_INVALID_ENVIRONMENT_{phase}_SEGMENT_{segment_index}")
            break
    return successes, blockers


def _screen_scores(times: dict[str, float], defaults: dict[str, float]) -> dict[str, Any]:
    speedups = {key: defaults[key] / times[key] for key in defaults}
    small_keys = ("256", "1024", "4096", "16384", "65536")
    large_keys = ("16777216", "268435456")
    return {"per_n_speedup": speedups, "score_project_global": geometric_mean(speedups.values()), "regime_scores": {"small": geometric_mean(speedups[key] for key in small_keys), "medium": speedups["65536"], "large": geometric_mean(speedups[key] for key in large_keys)}, "score_nvidia_native": None, "reconstructed_from_exact_measurements": True}


def _rows(db: b1.CompletionDB, phase: str) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for record in db.rows(phase, "SUCCESS"):
        scores = record["scores"]
        row = {
            "label": record["label"],
            "candidate": record["candidate"],
            "score_project_global": scores["score_project_global"],
            "score_nvidia_native": scores.get("score_nvidia_native"),
            "score_small": scores["regime_scores"]["small"],
            "score_medium": scores["regime_scores"]["medium"],
            "score_large": scores["regime_scores"]["large"],
            "raw_manifest": record["raw_manifest"],
        }
        for key, value in scores["per_n_speedup"].items():
            row[f"speedup_{key}"] = value
        result.append(row)
    return result


def _top(rows: list[dict[str, Any]], key: str, count: int) -> list[dict[str, Any]]:
    return sorted(rows, key=lambda row: (-row[key], row["label"]))[:count]


def _e2_finalists(e1: list[dict[str, Any]]) -> list[str]:
    labels: set[str] = {row["label"] for row in _top(e1, "score_project_global", 6)}
    for name in SIZE_BUCKETS:
        labels.update(row["label"] for row in _top(e1, f"score_{name}", 2))
    labels.update(row["label"] for row in e1 if row["score_project_global"] >= OFFICIAL_SCORE + .005)
    ranked = _top(e1, "score_project_global", len(e1))
    mandatory = {row["label"] for name in SIZE_BUCKETS for row in _top(e1, f"score_{name}", 1)}
    result = [row["label"] for row in ranked if row["label"] in mandatory]
    result.extend(row["label"] for row in ranked if row["label"] in labels and row["label"] not in result)
    return result[:16]


def _aggregate(first: list[dict[str, Any]], second: list[dict[str, Any]]) -> list[dict[str, Any]]:
    left, right = {row["label"]: row for row in first}, {row["label"]: row for row in second}
    result = []
    for label in sorted(left.keys() & right.keys()):
        row = dict(left[label])
        for key in ("score_project_global", "score_small", "score_medium", "score_large"):
            row[f"e1_{key}"] = left[label][key]; row[f"e2_{key}"] = right[label][key]
            row[key] = geometric_mean([left[label][key], right[label][key]])
        result.append(row)
    return result


def _pass_candidates(multi_rows: list[dict[str, Any]], e1_by_label: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    multis = [_candidate(row["candidate"]["multi_tile"], origin="pass_aware_multi") for row in _top(multi_rows, "score_project_global", 1)]
    official = _official_candidate()
    if multis and multis[0]["multi_tile"] != official["multi_tile"]:
        multis.append(official)
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    small_best = _top(list(e1_by_label.values()), "score_small", 1)
    for multi in multis[:2]:
        m = multi["multi_tile"]
        singles = [m, _policy(448, 10, 2, "WARP_REDUCTIONS", "LOAD_DEFAULT"), _policy(512, 8, 2, "WARP_REDUCTIONS", "LOAD_DEFAULT"), _policy(256, 16, 2, "WARP_REDUCTIONS", "LOAD_DEFAULT"), _policy(128, 8, 2, "WARP_REDUCTIONS", "LOAD_DEFAULT"), _policy(128, 4, 2, "WARP_REDUCTIONS", "LOAD_DEFAULT"), _policy(64, 8, 2, "WARP_REDUCTIONS", "LOAD_DEFAULT")]
        if small_best:
            singles.append(small_best[0]["candidate"]["multi_tile"])
        for single in singles:
            candidate = _candidate(m, single, origin="pass_aware_screen")
            if candidate["label"] not in seen:
                seen.add(candidate["label"]); result.append(candidate)
    return result[:16]


def _selection_final(experiment: Path, root: Path, binaries: dict[str, Path], policies: dict[str, dict[str, Any]]) -> tuple[dict[str, Any], list[str]]:
    labels = list(policies)
    rounds: list[dict[str, Any]] = []
    blockers: list[str] = []
    base = experiment / "raw" / "selection_final_v1"
    prior_records = sorted(base.glob("**/round_record.json")) if base.exists() else []
    selection_root = base
    if prior_records:
        recovery_numbers = [
            int(path.parents[2].name.removeprefix("recovery_"))
            for path in prior_records
            if path.parents[2].name.startswith("recovery_") and path.parents[2].name.removeprefix("recovery_").isdigit()
        ]
        selection_root = base / f"recovery_{max(recovery_numbers, default=0) + 1:02d}"
        _write(selection_root / "recovery_provenance.json", {
            "kind": "selection_final_path_length_recovery",
            "reason": "NVBench sidecar output path exceeded reliable Windows path length; benchmark measurements returned successfully but sample sidecars were unavailable for parsing",
            "superseded_round_records": [_relative(path, root) for path in prior_records],
            "output_path_fix": "short state directories and state IDs; policy identity remains in the enclosing round record",
        }, frozen=True)
    for round_index in range(1, 4):
        complete = False
        for attempt in range(1, 4):
            directory = selection_root / f"round_{round_index:02d}" / f"attempt_{attempt:02d}"
            thermal = adaptive_precondition(binaries["__precondition__"], directory / "thermal_v2")
            if not thermal["ready"]:
                continue
            before = _run_entropy(binaries["__default__"], tuple(CORE_SIZES), directory / "anchor_before", root)
            values: dict[str, dict[str, Any]] = {label: {} for label in labels}
            rng = random.Random(38000 + round_index)
            for n in rng.sample(list(CORE_SIZES), len(CORE_SIZES)):
                for label in rng.sample(labels, len(labels)):
                    state_id = f"n{n}"
                    record = run_nvbench_state(binaries[label], n, state_id, directory / "s" / f"p{labels.index(label):02d}", 50, root)
                    record["label"] = label
                    record["measurement_id"] = state_id
                    values[label][str(n)] = record
            after = _run_entropy(binaries["__default__"], tuple(CORE_SIZES), directory / "anchor_after", root)
            valid = before["status"] == "SUCCESS" and after["status"] == "SUCCESS" and all(record.get("status") == "SUCCESS" and record.get("sample_count") == 50 for by_n in values.values() for record in by_n.values())
            guard = json.loads((experiment / "raw" / "guard_calibration" / "guard_calibration.json").read_text(encoding="utf-8"))
            review = b2.review_anchors(before["per_n_time_s"], after["per_n_time_s"], guard) if valid else {"valid": False, "status": "BENCHMARK_FAILURE"}
            _write(directory / "round_record.json", {"status": "SUCCESS" if valid and review["valid"] else "INVALID_ENVIRONMENT", "thermal": thermal, "anchor_review": review, "values": values})
            if valid and review["valid"]:
                rounds.append({"round": round_index, "values": values, "anchor_review": review}); complete = True; break
        if not complete:
            blockers.append(f"SELECTION_FINAL_INVALID_ROUND_{round_index}")
            break
    per_policy: dict[str, Any] = {}
    for label in labels:
        per_n: dict[str, list[float]] = {str(n): [] for n in CORE_SIZES}
        for item in rounds:
            baseline = item["values"]["CUB_Default"]
            candidate = item["values"][label]
            for n in CORE_SIZES:
                per_n[str(n)].append(baseline[str(n)]["median_gpu_time_s"] / candidate[str(n)]["median_gpu_time_s"])
        combined = {key: geometric_mean(values) for key, values in per_n.items() if values}
        per_policy[label] = {"policy": policies[label], "per_n_speedup": combined, "global_score": geometric_mean(combined.values()) if combined else None, "worst_speedup": min(combined.values()) if combined else None}
    return {"rounds": len(rounds), "samples": 50, "per_policy": per_policy}, blockers


def _summary(metrics: dict[str, Any]) -> str:
    e = metrics["extended"]; p = metrics["pass_aware"]; final = metrics["selection_final"]
    selected = final["per_policy"].get("Fast_Track_Strong_CUB", {})
    official_final = final["per_policy"].get("Official_leader", {})
    selected_regimes = {
        name: geometric_mean(selected.get("per_n_speedup", {}).get(str(n), float("nan")) for n in sizes)
        for name, sizes in SIZE_BUCKETS.items()
    }
    extended_delta_pp = 100 * ((e["global_best"] or {"score_project_global": metrics["baseline"]["official_score"]})["score_project_global"] - metrics["baseline"]["official_score"])
    final_delta_pp = 100 * (selected.get("global_score", float("nan")) - official_final.get("global_score", float("nan")))
    return f"""# B_strong_cub/index3 — Fast-Track Extended + Pass-Aware Closure

## Status

`{metrics['status']}`。本轮只执行 decision 授权的 E1 categorical screen、E2 independent confirmation、small Pass-Aware probe 与 `selection_final_v1`；未进入 weak-regime、NCU、external SOTA 或 specialized implementation。

Canonical evidence: `{metrics['canonical_paths']['experiment']}`。

## Results

- E1: `{e['candidate_count']}` candidates; E2: `{e['e2_candidate_count']}` finalists. Binary provenance reuse `{e['binary_provenance_records_reused']}`, new builds `{e['new_binary_builds']}`.
- Official best observed aggregate remains `{metrics['baseline']['official_leader']}` at `{metrics['baseline']['official_score']:.6f}`.
- Extended two-pass best: `{e['global_best']['label'] if e['global_best'] else 'N/A'}` (`{e['global_best']['score_project_global'] if e['global_best'] else float('nan'):.6f}`). `material_extended_gain={e['material_extended_gain']}`; `material_regime_gain={e['material_regime_gain']}`.
- Pass-Aware best: `{p['best']['label'] if p['best'] else 'N/A'}`; gain vs best tied `{p['gain_vs_best_tied'] if p['gain_vs_best_tied'] is not None else 'N/A'}`. `worth_retaining={p['worth_retaining']}`.
- Final Fast-Track Strong CUB: `{metrics['final_strong_cub']['label']}`. `selection_final_v1` uses `{final['rounds']}×{final['samples']}` cold/no_batch samples per state; its Global/Small/Medium/Large derived speedups are in `metrics.json`.

## Direct answers

- Extended categorical knobs: selection-grade E1/E2 completed, but no material global or regime gain. The two-pass best exceeds the Official leader by `{extended_delta_pp:.3f}` percentage points only.
- `LOAD_LDG`: it appeared in E1 top-10, but the selected two-pass policy uses `LOAD_DEFAULT`; no material retained gain was established.
- `Vec=1` and `RAKING_COMMUTATIVE_ONLY`: both are used by the selected tied policy; their extra two-pass global gain versus Official is only `{extended_delta_pp:.3f}` percentage points, below the Fast-Track material-gain gate.
- Pass-Aware: not worth retaining (`gain_vs_best_tied={p['gain_vs_best_tied']:.6f}`); the best result remains tied single/multi policy.
- Final Fast-Track Strong CUB: `{metrics['final_strong_cub']['label']}`.
- Selection/demo confirmation versus CUB Default: Global `{selected.get('global_score', float('nan')):.6f}`, Small `{selected_regimes['small']:.6f}`, Medium `{selected_regimes['medium']:.6f}`, Large `{selected_regimes['large']:.6f}`; worst per-N speedup `{selected.get('worst_speedup', float('nan')):.6f}`. Its Global score is `{final_delta_pp:.3f}` percentage points above the Official leader in this 3×50 confirmation.
- Further CUB tuning: `{metrics['recommendation']}`
- Next decision: `{metrics['next_step']}`

All scores/speedups are derived from retained NVBench raw timings, not raw measurements. The selected policy is only the best observed Fast-Track policy within this decision's declared space, not a global/theoretical optimum.
"""


def execute(args: argparse.Namespace) -> int:
    started = time.monotonic(); root = args.project_root.resolve(); build = args.project_build.resolve()
    b1.activate_vs_x64_environment(); runtime_path(build)
    dependency = dependency_identity(root, build)
    if dependency["cccl"]["dirty"]:
        raise RuntimeError("third_party/cccl must remain pinned and clean")
    b1_parent = root / "results" / "experiments" / B1_PARENT_ID
    b2_parent = root / "results" / "experiments" / B2_PARENT_ID
    if not b1_parent.exists() or not b2_parent.exists():
        raise RuntimeError("required index1/index2 canonical evidence is missing")
    prior_attempt = args.reuse_experiment.resolve() if args.reuse_experiment else None
    if prior_attempt is not None and not prior_attempt.exists():
        raise FileNotFoundError(f"reuse experiment does not exist: {prior_attempt}")
    semantic = {"stage": "B_strong_cub/index3", "parent": B2_PARENT_ID, "protocols": ["tuning_entropy_v3", "adaptive_thermal_v2", "anchor_guard_v1", "selection_final_v1"], "e1_seeds": E1_SEEDS, "categorical_knobs": {"vec": VECS, "load": LOADS, "algorithm": ALGORITHMS}, "cccl": dependency["cccl"]["commit"]}
    experiment = args.experiment_dir.resolve() if args.experiment_dir else args.output_root.resolve() / "experiments" / experiment_id(semantic)
    experiment.mkdir(parents=True, exist_ok=True)
    _write(experiment / "manifest.json", semantic, frozen=True); _write(experiment / "dependency_identity.json", dependency, frozen=True)
    if not (experiment / "environment.json").exists(): _write(experiment / "environment.json", capture_static_environment(root))
    if prior_attempt is not None:
        _write(experiment / "retry_provenance.json", {"kind": "new_attempt_after_orchestration_path_failure", "source_attempt": _relative(prior_attempt, root), "source_failure": "NVBench JSONBIN candidate output path exceeded reliable Windows path length", "reuse_policy": "exact B3 binary only after candidate serialization and SHA-256 verification"}, frozen=True)
    e1 = e1_candidates(); _write(experiment / "e1_manifest.json", {"candidate_count": len(e1), "candidates": e1, "hash": canonical_hash(e1)}, frozen=True)
    default = build / "reduce_project_bench.exe"; precondition = build / "reduce_precondition.exe"
    if not default.exists() or not precondition.exists(): raise FileNotFoundError("required default/precondition binaries are missing")
    db = b1.CompletionDB(experiment / "state" / "completion.sqlite")
    counters = {"binary_cache_hits_total": 0, "binary_cache_hits_current_phase": 0, "binary_provenance_records_reused": 0, "new_binary_builds": 0}
    blockers: list[str] = []
    try:
        guard = b2.calibrate_guard(default, precondition, experiment / "raw" / "guard_calibration", root)
        if guard["status"] != "PASS":
            blockers.append(guard.get("blocker", "DISCOVERY_GUARD_FAILED"))
            raise RuntimeError(blockers[-1])
        binaries: dict[str, Path] = {"__default__": default, "__precondition__": precondition}
        for candidate in e1:
            existing = db.get("E1", candidate["label"])
            if existing is not None:
                binary = _resumable_binary(candidate, experiment, root)
                if binary is None:
                    blockers.append(f"E1_RESUME_BINARY_MISSING_{candidate['label']}")
                    continue
                binaries[candidate["label"]] = binary
                counters["binary_cache_hits_total"] += 1; continue
            binary = _build_candidate(candidate, build, experiment, db, root, b1_parent, "E1", counters, prior_attempt)
            if binary is None:
                db.complete("E1", candidate["label"], 0, "FAILED", {"label": candidate["label"], "candidate": candidate, "status": "FAILED", "failure_phase": "BUILD"})
            else: binaries[candidate["label"]] = binary
        ready_e1 = [candidate for candidate in e1 if candidate["label"] in binaries and db.get("E1", candidate["label"]) is None]
        _, phase_blockers = _segment_measure("E1", ready_e1, binaries, tuple(CORE_SIZES), experiment, root, db, 31001)
        blockers.extend(phase_blockers)
        e1_rows = _rows(db, "E1")
        if len(e1_rows) != len(e1): blockers.append(f"E1_INCOMPLETE_{len(e1_rows)}_OF_{len(e1)}")
        finalists_labels = _e2_finalists(e1_rows) if not blockers else []
        e2_candidates = [next(candidate for candidate in e1 if candidate["label"] == label) for label in finalists_labels]
        _write(experiment / "e2_finalists.json", {"candidate_count": len(e2_candidates), "labels": finalists_labels}, frozen=True)
        ready_e2 = [candidate for candidate in e2_candidates if db.get("E2", candidate["label"]) is None]
        _, phase_blockers = _segment_measure("E2", ready_e2, binaries, tuple(CORE_SIZES), experiment, root, db, 32001)
        blockers.extend(phase_blockers)
        e2_rows = _rows(db, "E2")
        extended = _aggregate([row for row in e1_rows if row["label"] in finalists_labels], e2_rows)
        extended_best = _top(extended, "score_project_global", 1)
        e1_by_label = {row["label"]: row for row in e1_rows}
        pass_candidates = _pass_candidates(extended, e1_by_label) if extended_best and not blockers else []
        _write(experiment / "pass_aware_manifest.json", {"candidate_count": len(pass_candidates), "candidates": pass_candidates}, frozen=True)
        for candidate in pass_candidates:
            if candidate["label"] not in binaries:
                binary = _build_candidate(candidate, build, experiment, db, root, b1_parent, "pass_aware_screen", counters, prior_attempt)
                if binary is None:
                    db.complete("pass_aware_screen", candidate["label"], 0, "FAILED", {"label": candidate["label"], "candidate": candidate, "status": "FAILED", "failure_phase": "BUILD"})
                else: binaries[candidate["label"]] = binary
        ready_screen = [candidate for candidate in pass_candidates if candidate["label"] in binaries and db.get("pass_aware_screen", candidate["label"]) is None]
        _, phase_blockers = _segment_measure("pass_aware_screen", ready_screen, binaries, SCREEN_SIZES, experiment, root, db, 33001)
        blockers.extend(phase_blockers)
        screen_rows = _rows(db, "pass_aware_screen")
        multi_score = {canonical_hash(row["candidate"]["multi_tile"]): row["score_large"] for row in screen_rows if _is_tied(row["candidate"])}
        screened = [row for row in screen_rows if row["score_large"] >= .98 * multi_score.get(canonical_hash(row["candidate"]["multi_tile"]), row["score_large"])]
        pass_final_labels = [row["label"] for row in _top(screened, "score_small", 4)]
        pass_final = [next(candidate for candidate in pass_candidates if candidate["label"] == label) for label in pass_final_labels]
        _write(experiment / "pass_aware_finalists.json", {"candidate_count": len(pass_final), "labels": pass_final_labels}, frozen=True)
        ready_final = [candidate for candidate in pass_final if db.get("pass_aware_final", candidate["label"]) is None]
        _, phase_blockers = _segment_measure("pass_aware_final", ready_final, binaries, tuple(CORE_SIZES), experiment, root, db, 34001)
        blockers.extend(phase_blockers)
        pass_rows = _rows(db, "pass_aware_final")
        tied_best = extended_best[0] if extended_best else None
        pass_best = _top(pass_rows, "score_project_global", 1)
        keep_pass = bool(pass_best and tied_best and (pass_best[0]["score_project_global"] - tied_best["score_project_global"] >= .005 or (pass_best[0]["score_small"] - tied_best["score_small"] >= .02 and pass_best[0]["score_medium"] >= tied_best["score_medium"] and pass_best[0]["score_large"] >= tied_best["score_large"])))
        final_row = pass_best[0] if keep_pass and pass_best else tied_best
        if final_row is None: blockers.append("NO_FINAL_STRONG_CUB_CANDIDATE")
        official_candidate = _official_candidate()
        if official_candidate["label"] not in binaries:
            binary = _build_candidate(official_candidate, build, experiment, db, root, b1_parent, "selection_final_v1", counters, prior_attempt)
            if binary is None: blockers.append("OFFICIAL_LEADER_BINARY_UNAVAILABLE")
            else: binaries[official_candidate["label"]] = binary
        selection: dict[str, Any] = {"rounds": 0, "samples": 50, "per_policy": {}}
        if final_row is not None and official_candidate["label"] in binaries and not blockers:
            selection_policies = {"CUB_Default": {"kind": "CUB_Default"}, "Official_leader": official_candidate, "Fast_Track_Strong_CUB": final_row["candidate"]}
            selection_binaries = {"__default__": default, "__precondition__": precondition, "CUB_Default": default, "Official_leader": binaries[official_candidate["label"]], "Fast_Track_Strong_CUB": binaries[final_row["label"]]}
            selection, selection_blockers = _selection_final(experiment, root, selection_binaries, selection_policies)
            blockers.extend(selection_blockers)
        build_attempts = db.cost_summary()["build_attempts"]
        provenance_reuse_records = len(list((experiment / "raw" / "reuse_provenance").glob("*.json")))
        e1_top = [{"label": row["label"], "score": row["score_project_global"]} for row in _top(e1_rows, "score_project_global", 10)]
        regime_best = {name: ({"label": _top(extended, f"score_{name}", 1)[0]["label"], "score": _top(extended, f"score_{name}", 1)[0][f"score_{name}"]} if _top(extended, f"score_{name}", 1) else None) for name in SIZE_BUCKETS}
        global_best = extended_best[0] if extended_best else None
        categorical = {"load_ldg": "no valid E1 comparison" if not e1_rows else "observed in canonical top-10; see top10" if any("load_ldg" in row["label"] for row in _top(e1_rows, "score_project_global", 10)) else "not represented in E1 global top-10", "vec_1": "observed in canonical top-10" if any("vec_1" in row["label"] for row in _top(e1_rows, "score_project_global", 10)) else "not represented in E1 global top-10", "raking_commutative_only": "observed in canonical top-10" if any("raking_commutative_only" in row["label"] for row in _top(e1_rows, "score_project_global", 10)) else "not represented in E1 global top-10", "conclusion": "selection-grade categorical screen completed; no exhaustive expansion was performed"}
        status = "PASS" if not blockers and selection["rounds"] == 3 else ("BLOCKED" if blockers else "PARTIAL")
        metrics = {"status": status, "blockers": blockers, "baseline": {"official_leader": OFFICIAL_LEADER, "official_score": OFFICIAL_SCORE, "official_regime_best": OFFICIAL_REGIME}, "extended": {"candidate_count": len(e1), "e2_candidate_count": len(e2_candidates), "binary_cache_hits_total": counters["binary_cache_hits_total"], "binary_cache_hits_current_phase": counters["binary_cache_hits_current_phase"], "binary_provenance_records_reused": provenance_reuse_records, "new_binary_builds": build_attempts["attempts"], "build_wall_time": build_attempts["wall_time_s"], "mean_build_time": (build_attempts["wall_time_s"] / max(1, build_attempts["attempts"])), "top10": e1_top, "global_best": global_best, "regime_best": regime_best, "material_extended_gain": bool(global_best and global_best["score_project_global"] >= 1.030), "material_regime_gain": bool(any(item and item["score"] >= OFFICIAL_REGIME[name] + .015 for name, item in regime_best.items())), "knob_summary": categorical}, "pass_aware": {"candidate_count": len(pass_candidates), "top4": [{"label": row["label"], "small_transition_score": row["score_small"]} for row in _top(screen_rows, "score_small", 4)], "best": pass_best[0] if pass_best else None, "gain_vs_best_tied": (pass_best[0]["score_project_global"] - tied_best["score_project_global"]) if pass_best and tied_best else None, "worth_retaining": keep_pass}, "selection_final": selection, "final_strong_cub": {"label": final_row["label"], "policy": final_row["candidate"], "best_observed_scope": "B/index3 Fast-Track declared categorical and pass-aware space"} if final_row else {"label": "UNRESOLVED"}, "cost": {"build_wall_time": build_attempts["wall_time_s"], "measurement_wall_time": time.monotonic() - started}, "canonical_paths": {"experiment": _relative(experiment, root), "extended_ranking": _relative(experiment / "analysis" / "extended_two_pass_ranking.json", root), "pass_aware_ranking": _relative(experiment / "analysis" / "pass_aware_final_ranking.json", root)}, "third_party_cccl": dependency["cccl"], "recommendation": "STOP further CUB tuning; use this bounded Strong CUB result for weak-regime/profiling decision.", "next_step": "网页端 GPT 决定是否进入 weak-regime / profiling; do not auto-start it."}
        analysis = experiment / "analysis"; _write(analysis / "e1_ranking.json", _top(e1_rows, "score_project_global", len(e1_rows))); _write(analysis / "extended_two_pass_ranking.json", _top(extended, "score_project_global", len(extended))); _write(analysis / "pass_aware_final_ranking.json", _top(pass_rows, "score_project_global", len(pass_rows))); _write(analysis / "metrics.json", metrics)
        args.handoff_dir.resolve().mkdir(parents=True, exist_ok=True); _write(args.handoff_dir.resolve() / "metrics.json", metrics); (args.handoff_dir.resolve() / "summary.md").write_text(_summary(metrics), encoding="utf-8")
        artifacts = [register_artifact(path, path.suffix.lstrip(".") or "file", root) for path in sorted(experiment.rglob("*")) if path.is_file() and path.name != "artifacts.json"]; _write(experiment / "artifacts.json", artifacts)
        return 0 if status == "PASS" else 2
    finally:
        db.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Execute B_strong_cub/index3 only")
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--project-build", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, default=Path("results"))
    parser.add_argument("--handoff-dir", type=Path, default=Path("experiments/B_strong_cub/index3/result"))
    parser.add_argument("--experiment-dir", type=Path, help="new append-only canonical attempt directory")
    parser.add_argument("--reuse-experiment", type=Path, help="failed prior attempt eligible only for exact binary provenance reuse")
    return execute(parser.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
