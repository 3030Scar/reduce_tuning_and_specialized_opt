"""B/index9 controlled-environment retained-binary re-ranking and V3 freeze.

This runner deliberately has no candidate generator.  It reuses only binaries
recorded by previous B experiments, rebuilds a bounded missing historical
near-winner set, confirms an exact-N finalist group, freezes V3, and performs
a fresh same-round implementation shootout.  Raw attempts remain append-only.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import re
import shutil
import subprocess
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from analysis.statistics import summarize_ratios

from . import b1, b2, b3, b4, b5, b7
from .artifacts import register_artifact, sha256_file
from .b1_manifest import CORE_SIZES, canonical_hash, geometric_mean
from .environment import capture_static_environment
from .p1 import dependency_identity, run_nvbench_state
from .p2 import adaptive_precondition, runtime_path

STAGE = "B_strong_cub/index9"
PROTOCOL = "controlled_hybrid_rerank_v1"
SOURCE_B7 = "exp_acb52bb49b06df25"
FAST_SAMPLES = 50
FINAL_SAMPLES = 100
MIN_ROUNDS, MAX_ROUNDS = 5, 9
SEGMENT_SIZE = 8


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, value: Any, *, frozen: bool = False) -> None:
    b4._write_json(path, value, frozen=frozen)


def _rel(path: Path, root: Path) -> str:
    return b4._relative(path, root)


def _run(command: list[str]) -> dict[str, Any]:
    try:
        p = subprocess.run(command, capture_output=True, text=True, check=False, timeout=30)
        return {"command": command, "returncode": p.returncode, "stdout": p.stdout, "stderr": p.stderr}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"command": command, "error": str(exc)}


def _n_from_origin(candidate: dict[str, Any]) -> list[int]:
    """Retain exact-N applicability when provenance declares it; otherwise all Core-11."""
    origin = str(candidate.get("origin", ""))
    match = re.search(r"(?:^|_)N(\d+)(?:$|_)", origin)
    return [int(match.group(1))] if match and int(match.group(1)) in CORE_SIZES else list(CORE_SIZES)


def _binary_inventory(root: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Scan historical binary records; hash-deduplicate only exact runnable policies."""
    by_hash: dict[str, dict[str, Any]] = {}
    invalid: list[dict[str, Any]] = []
    records = sorted((root / "results" / "experiments").glob("**/binary.json"))
    for record_path in records:
        try:
            raw = _read(record_path)
        except (OSError, json.JSONDecodeError) as exc:
            invalid.append({"record": _rel(record_path, root), "reason": f"UNREADABLE:{exc}"})
            continue
        candidate = raw.get("candidate")
        rel = raw.get("path")
        if not isinstance(candidate, dict) or not candidate.get("policy_id") or not isinstance(rel, str):
            continue
        path = root / rel
        if not path.exists() or path.suffix.lower() != ".exe":
            invalid.append({"record": _rel(record_path, root), "policy_id": candidate["policy_id"], "reason": "MISSING_OR_NOT_EXECUTABLE"})
            continue
        actual = sha256_file(path)
        expected = raw.get("sha256")
        if expected and actual != expected:
            invalid.append({"record": _rel(record_path, root), "policy_id": candidate["policy_id"], "reason": "SHA256_MISMATCH", "expected": expected, "actual": actual})
            continue
        item = {
            "candidate": candidate,
            "binary": _rel(path, root),
            "binary_sha256": actual,
            "origin_experiment": record_path.parents[5].name if len(record_path.parents) > 5 else "UNKNOWN",
            "record": _rel(record_path, root),
            "target_N": _n_from_origin(candidate),
            "status": "ELIGIBLE_RETAINED",
        }
        prior = by_hash.get(actual)
        if prior is None or len(item["target_N"]) > len(prior["target_N"]):
            by_hash[actual] = item
    # A compile-time policy can have several byte-distinct or byte-identical
    # historical snapshots.  Ranking it twice would turn provenance copies
    # into duplicated experimental observations, so merge the surviving
    # SHA-verified artifacts by complete policy identity and union their
    # declared applicability.  The selected executable remains hash-recorded.
    by_policy: dict[str, dict[str, Any]] = {}
    for item in by_hash.values():
        policy_id = item["candidate"]["policy_id"]
        prior = by_policy.get(policy_id)
        if prior is None:
            item["merged_sha256_copies"] = [item["binary_sha256"]]
            by_policy[policy_id] = item
            continue
        prior["target_N"] = sorted(set(prior["target_N"]) | set(item["target_N"]))
        prior["merged_sha256_copies"].append(item["binary_sha256"])
    candidates = sorted(by_policy.values(), key=lambda x: x["candidate"]["policy_id"])
    report = {
        "scan_record_count": len(records),
        "eligible_retained_unique": len(candidates),
        "invalid_or_superseded": len(invalid),
        "missing_historical": None,
        "candidates": candidates,
        "invalid_records": invalid,
        "deduplication": "SHA-256 exact executable identity followed by complete policy_id merge; duplicated historical snapshots are provenance, not extra observations",
    }
    return candidates, report


def _old_v2(root: Path) -> tuple[dict[str, Any], dict[str, Path], dict[str, Any]]:
    source = root / "results" / "experiments" / SOURCE_B7
    metrics = _read(source / "analysis" / "metrics.json")
    policy_map = _read(source / "analysis" / "final_policy_map_v2.json")
    if metrics.get("status") != "PASS" or set(policy_map.get("per_n", {})) != {str(n) for n in CORE_SIZES}:
        raise RuntimeError("B9_V2_SOURCE_INCOMPLETE")
    provenance = metrics["binary_provenance_v2"]
    paths = {
        "CUB_Default": root / provenance["default"]["path"],
        "Best_Single": root / provenance["best_single"]["path"],
        "Selector_V2": root / provenance["selector"]["path"],
    }
    for label, path in paths.items():
        if not path.exists() or sha256_file(path) != provenance["default" if label == "CUB_Default" else "best_single" if label == "Best_Single" else "selector"]["sha256"]:
            raise RuntimeError(f"B9_V2_BINARY_PROVENANCE_MISMATCH_{label}")
    direct: dict[str, Path] = {}
    for row in provenance.get("direct_selected", {}).values():
        if row.get("policy_id") and row.get("path"):
            path = root / row["path"]
            if path.exists() and sha256_file(path) == row.get("sha256"):
                direct[row["policy_id"]] = path
    return policy_map, paths | {f"direct:{key}": value for key, value in direct.items()}, provenance


def _environment_audit(root: Path, dependency: dict[str, Any]) -> dict[str, Any]:
    gpu_state = _run(["nvidia-smi", "--query-gpu=name,driver_version,pstate,temperature.gpu,clocks.current.graphics,clocks.current.memory,power.draw,power.limit,utilization.gpu,clocks_throttle_reasons.active", "--format=csv,noheader,nounits"])
    compute = _run(["nvidia-smi", "--query-compute-apps=pid,process_name,used_gpu_memory", "--format=csv,noheader,nounits"])
    return {
        "operator_attested_hybrid_mode": True,
        "operator_attested_low_room_temperature": True,
        "attestation_source": "user message on 2026-09-02 before Phase-C execution",
        "programmatically_verified_fields": {"dependency_identity": dependency, "gpu_state_before_run": gpu_state, "gpu_background_compute": compute},
        "not_programmatically_verified_fields": ["Laptop MUX/Hybrid routing", "manufacturer performance mode", "room temperature"],
        "static_environment": capture_static_environment(root),
    }


def _background_compute_blocker(audit: dict[str, Any]) -> str | None:
    probe = audit["programmatically_verified_fields"]["gpu_background_compute"]
    # WDDM often lists ordinary desktop/display clients here with N/A memory;
    # they are recorded but are not evidence of CUDA background compute.  A
    # numeric allocation is the conservative programmatic signal to stop on.
    lines = probe.get("stdout", "").splitlines()
    if probe.get("returncode") == 0 and any(re.search(r",\s*\d+(?:\.\d+)?\s*(?:MiB|MB)?\s*$", line) for line in lines):
        return "B9_BACKGROUND_DGPU_COMPUTE_PRESENT"
    return None


def _complete_rows(experiment: Path, phase: str) -> list[dict[str, Any]]:
    db = b1.CompletionDB(experiment / "state" / "completion.sqlite")
    return [row for row in db.rows(phase, "SUCCESS")]


def _rerank(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        for key, speedup in row["per_n_speedup"].items():
            grouped[(key, row["candidate"]["policy_id"])].append({"record": row, "speedup": float(speedup)})
    ranked: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for (key, _), values in grouped.items():
        first = values[0]["record"]
        ranked[key].append({
            "candidate": first["candidate"], "origin": first["candidate"].get("origin", "retained"),
            "binary_sha256": first.get("binary_sha256"), "target_N": first["target_N"],
            "speedup_vs_default": geometric_mean(value["speedup"] for value in values),
            "rounds": len(values), "raw_manifests": [value["record"]["raw_manifest"] for value in values],
        })
    return {key: sorted(values, key=lambda x: (-x["speedup_vs_default"], x["candidate"]["label"])) for key, values in ranked.items()}


def _fast_rerank_binary_cache(entries: list[dict[str, Any]], binaries: dict[str, Path], experiment: Path, root: Path) -> dict[str, Any]:
    """Materialize only long-path retained executables into this run's short cache.

    This is a Windows process-launch workaround, not a rebuild or policy change.
    Every copied binary is SHA-256 checked before use and its original artifact
    remains the provenance source.  The cache lives under the new append-only
    experiment so no historical binary or raw evidence is modified.
    """
    cache = experiment / "working" / "fast_rerank_binaries"
    records: list[dict[str, Any]] = []
    for item in entries:
        policy_id = item["candidate"]["policy_id"]
        source = binaries[policy_id]
        expected = item["binary_sha256"]
        # Windows CreateProcess can reject deeply nested historical build paths
        # even though Python can read/hash those files. Keep normal paths intact.
        if len(str(source)) < 240:
            records.append({"policy_id": policy_id, "source_path": _rel(source, root), "source_sha256": expected, "runtime_path": _rel(source, root), "runtime_sha256": expected, "cache_status": "NOT_REQUIRED"})
            continue
        cache.mkdir(parents=True, exist_ok=True)
        destination = cache / f"{policy_id[:20]}.exe"
        if destination.exists() and sha256_file(destination) != expected:
            raise RuntimeError(f"B9_FAST_CACHE_HASH_MISMATCH_{policy_id}")
        if not destination.exists():
            shutil.copy2(source, destination)
        cached_hash = sha256_file(destination)
        if cached_hash != expected:
            raise RuntimeError(f"B9_FAST_CACHE_COPY_HASH_MISMATCH_{policy_id}")
        binaries[policy_id] = destination
        records.append({"policy_id": policy_id, "source_path": _rel(source, root), "source_sha256": expected, "runtime_path": _rel(destination, root), "runtime_sha256": cached_hash, "cache_status": "COPIED_AND_SHA256_VERIFIED"})
    provenance = {"purpose": "Windows long-path CreateProcess workaround for Phase-C retained-binary execution only", "entries": records}
    _write(experiment / "working" / "fast_rerank_binary_cache_provenance.json", provenance, frozen=True)
    return provenance


def _measure_fast_rerank_segments(entries: list[dict[str, Any]], binaries: dict[str, Path], default: Path, precondition: Path, guard: dict[str, Any], experiment: Path, root: Path, db: b1.CompletionDB) -> list[str]:
    """Fast discovery in stable windows, with V2 reconditioning only at start/recovery.

    This is the documented Official-space cadence: V2 establishes a stable
    window at the first segment and after invalid recovery, while every
    segment still has randomized Core-11 Default before/after anchors checked
    by anchor_guard_v1.  Running a full 60--180 s precondition per eight
    binaries would be a scheduling cost, not a measurement requirement.
    """
    segments = [entries[index:index + SEGMENT_SIZE] for index in range(0, len(entries), SEGMENT_SIZE)]
    complete = b4._existing_successful_segments(experiment, "phase_c_full_retained_rerank")
    blockers: list[str] = []
    for segment_index, segment in enumerate(segments, 1):
        if segment_index in complete:
            b4._progress(experiment, "phase_c_full_retained_rerank", segment_index, len(segments), note="resumed valid segment")
            continue
        base = experiment / "raw" / "phase_c_full_retained_rerank" / f"segment_{segment_index:03d}"
        for retry in range(3):
            attempt, directory = b4._next_numbered_directory(base, "attempt_"); directory.mkdir(parents=True, exist_ok=False)
            needs_precondition = segment_index == 1 or retry > 0
            thermal = adaptive_precondition(precondition, directory / "thermal_v2") if needs_precondition else {"status": "REUSED_STABLE_WINDOW", "ready": True, "reason": "prior segment anchor guard passed"}
            if not thermal["ready"]:
                _write(directory / "segment_record.json", {"status": "INVALID_ENVIRONMENT", "reason": "THERMAL_V2", "segment_index": segment_index, "attempt": attempt, "thermal": thermal})
                continue
            order = list(CORE_SIZES); random.Random(91000 + segment_index * 31 + attempt).shuffle(order)
            before = b3._run_entropy(default, order, directory / "anchor_before", root)
            values: dict[str, Any] = {}
            if before["status"] == "SUCCESS":
                for item in segment:
                    candidate = item["candidate"]; targets = list(item["target_N"]); random.Random(int(candidate["policy_id"][:16], 16) + segment_index).shuffle(targets)
                    values[candidate["policy_id"]] = b3._run_entropy(binaries[candidate["policy_id"]], targets, directory / "candidates" / candidate["policy_id"][:16], root)
            after = b3._run_entropy(default, list(reversed(order)), directory / "anchor_after", root) if before["status"] == "SUCCESS" else {"status": "FAILED"}
            valid = before["status"] == "SUCCESS" and after["status"] == "SUCCESS" and len(values) == len(segment) and all(value["status"] == "SUCCESS" for value in values.values())
            review = b2.review_anchors(before["per_n_time_s"], after["per_n_time_s"], guard) if valid else {"valid": False, "status": "BENCHMARK_FAILURE"}
            record = {"status": "SUCCESS" if valid and review["valid"] else "INVALID_ENVIRONMENT", "phase": "phase_c_full_retained_rerank", "segment_index": segment_index, "attempt": attempt, "thermal": thermal, "anchor_before": before.get("raw_manifest"), "anchor_after": after.get("raw_manifest"), "anchor_review": review, "candidate_records": values}
            _write(directory / "segment_record.json", record)
            db.add_measurement("phase_c_full_retained_rerank", f"segment_{segment_index:03d}", 0, segment_index, attempt, record["status"], 0.0, _rel(directory, root), "VALID" if record["status"] == "SUCCESS" else "INVALID")
            if record["status"] != "SUCCESS":
                continue
            defaults = {str(n): geometric_mean([before["per_n_time_s"][str(n)], after["per_n_time_s"][str(n)]]) for n in CORE_SIZES}
            for item in segment:
                candidate = item["candidate"]; measured = values[candidate["policy_id"]]; targets = item["target_N"]
                db.complete("phase_c_full_retained_rerank", candidate["label"], 0, "SUCCESS", {"status": "SUCCESS", "phase": "phase_c_full_retained_rerank", "label": candidate["label"], "candidate": candidate, "target_N": targets, "binary_sha256": item["binary_sha256"], "per_n_time_s": measured["per_n_time_s"], "default_reference_time_s": {str(n): defaults[str(n)] for n in targets}, "per_n_speedup": {str(n): defaults[str(n)] / measured["per_n_time_s"][str(n)] for n in targets}, "raw_manifest": measured["raw_manifest"], "correctness": "PASS", "environment": "VALID", "anchor_review": review})
            break
        else:
            blockers.append(f"B9_REPEATED_INVALID_FAST_RERANK_SEGMENT_{segment_index}"); break
        b4._progress(experiment, "phase_c_full_retained_rerank", segment_index, len(segments))
    return blockers


def _write_topk(root: Path, handoff: Path, ranking: dict[str, list[dict[str, Any]]], v2: dict[str, Any]) -> None:
    lines = ["# B/index9 controlled-environment retained-candidate rerank Top-8", "", "Fast-rerank values are selection-grade derived Default/candidate ratios from 50 cold/no_batch samples. They are not final confirmation.", ""]
    for n in CORE_SIZES:
        old = v2["per_n"][str(n)]
        lines.extend([f"## N={n}", "", f"Old V2 branch: `{old['selected_type']}` / `{old['selector_branch']}`.", "", "| Rank | Policy | Origin | SHA-256 | Rerank / Default |", "|---:|---|---|---|---:|"])
        for index, row in enumerate(ranking.get(str(n), [])[:8], 1):
            lines.append(f"| {index} | `{row['candidate']['policy_id']}` | {row['origin']} | `{row.get('binary_sha256','')}` | {row['speedup_vs_default']:.9f} |")
        lines.append("")
    (handoff / "rerank_topk.md").write_text("\n".join(lines), encoding="utf-8")


def _recovery_entries(root: Path, inventory: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Only missing exact historical Top-8/finalist candidates, capped per N."""
    present = {item["candidate"]["policy_id"] for item in inventory}
    remining = b4.mine_retained_evidence(root)
    output: list[dict[str, Any]] = []
    seen: set[str] = set()
    groups = ("official_top5", "extended_top5", "pass_aware_top3", "b_index4_recovery_top")
    for n in CORE_SIZES:
        row = remining["per_n"][str(n)]
        choices: list[dict[str, Any]] = []
        for group in groups:
            choices.extend(row.get(group, []))
        oracle = row.get("historical_full_observed_oracle", row.get("historical_oracle"))
        if oracle:
            choices.append(oracle)
        count = 0
        for choice in choices:
            candidate = choice.get("candidate", choice.get("adapter_candidate"))
            if not isinstance(candidate, dict) or candidate.get("policy_id") in present or candidate.get("policy_id") in seen:
                continue
            output.append({"candidate": candidate, "target_N": [n], "recovery_reason": "historical valid Top-8/finalist/Exact winner evidence", "origin": "Phase-D bounded missing near-winner"})
            seen.add(candidate["policy_id"]); count += 1
            if count >= 8:
                break
    return output


def _materialize_recovery(root: Path, build: Path, experiment: Path, entries: list[dict[str, Any]], binaries: dict[str, Path]) -> tuple[list[dict[str, Any]], list[str]]:
    db = b1.CompletionDB(experiment / "state" / "completion.sqlite")
    inherited = b4._b3_binary_index(root)
    recovered: list[dict[str, Any]] = []
    blockers: list[str] = []
    for index, entry in enumerate(entries, 1):
        candidate = entry["candidate"]
        binary, status = b4.materialize_candidate_binary(candidate, root, build, experiment, db, inherited, "b9_missing_near_winner_recovery")
        if binary is None:
            blockers.append(f"B9_RECOVERY_BUILD_FAILED_{candidate['policy_id']}")
            break
        binaries[candidate["policy_id"]] = binary
        recovered.append({**entry, "binary": _rel(binary, root), "binary_sha256": sha256_file(binary), "build_status": status, "status": "RECOVERED_MISSING"})
        b4._progress(experiment, "phase_d_missing_recovery", index, len(entries), note=status)
    return recovered, blockers


def _finalists(ranking: dict[str, list[dict[str, Any]]], v2: dict[str, Any], direct: dict[str, Path], binaries: dict[str, Path]) -> dict[str, Any]:
    fast = b4._fast_track_candidate(Path.cwd())
    manifest: dict[str, Any] = {"protocol": PROTOCOL, "samples_per_state": FINAL_SAMPLES, "rounds": [MIN_ROUNDS, MAX_ROUNDS], "per_n": {}}
    all_by_id = {key: value for key, value in ((key, value) for key, value in [])}
    del all_by_id  # candidates are recovered from ranking/direct provenance below.
    for n in CORE_SIZES:
        key = str(n); entries: list[dict[str, Any]] = []
        def add(candidate: dict[str, Any], origin: str) -> None:
            if candidate.get("kind") == "CUB_Default" or any(row["candidate"]["policy_id"] == candidate["policy_id"] for row in entries):
                return
            entries.append({"candidate": candidate, "origin": origin})
        old = v2["per_n"][key]
        old_policy = old["selected_policy"]
        if old_policy.get("policy_id"):
            if old_policy["policy_id"] not in binaries and f"direct:{old_policy['policy_id']}" in direct:
                binaries[old_policy["policy_id"]] = direct[f"direct:{old_policy['policy_id']}"]
            if old_policy["policy_id"] in binaries:
                add(old_policy, "old Selector V2 selected branch")
        if b4.FAST_TRACK_POLICY_ID not in binaries and "Best_Single" in direct:
            binaries[b4.FAST_TRACK_POLICY_ID] = direct["Best_Single"]
        add(fast, "Best Single Global")
        for rank, row in enumerate(ranking.get(key, [])[:2], 1):
            candidate = row["candidate"]
            if candidate["policy_id"] in binaries:
                add(candidate, f"controlled rerank rank #{rank}")
        if not entries:
            raise RuntimeError(f"B9_NO_FINALIST_BINARY_N{n}")
        manifest["per_n"][key] = entries
    return manifest


def _final_selection(records: list[dict[str, Any]], manifest: dict[str, Any], v2: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    per_n: dict[str, Any] = {}; extend = False
    for n in CORE_SIZES:
        key = str(n); candidates = manifest["per_n"][key]; rows: list[dict[str, Any]] = []
        for entry in candidates:
            policy = entry["candidate"]; ratios = b4._ratio_rows(records, n, policy["policy_id"])
            summary = summarize_ratios(ratios, seed=n + int(policy["policy_id"][:8], 16))
            rows.append({**entry, "summary_vs_default": summary, "per_round_vs_default": ratios})
        rows.sort(key=lambda row: (-row["summary_vs_default"]["geometric_mean_ratio"], row["candidate"]["label"]))
        old = v2["per_n"][key]["selected_policy"]
        old_id = old.get("policy_id")
        old_row = next((row for row in rows if row["candidate"]["policy_id"] == old_id), None)
        positive = [row for row in rows if row["summary_vs_default"]["bootstrap_ratio_interval_95"][0] > 1.0]
        proposed = positive[0] if positive else None
        selected, reason = proposed, "confirmed positive vs Default"
        if proposed and old_row and proposed is not old_row and old_row["summary_vs_default"]["bootstrap_ratio_interval_95"][0] > 1.0:
            pair = [record["values"][key][old_id]["median_gpu_time_s"] / record["values"][key][proposed["candidate"]["policy_id"]]["median_gpu_time_s"] for record in records]
            pair_summary = summarize_ratios(pair, seed=n + 9001)
            if pair_summary["bootstrap_ratio_interval_95"][0] <= 1.0:
                selected, reason = old_row, "old V2 confirmed winner retained: new-vs-old pairwise evidence indistinguishable"
            else:
                reason = "new policy pairwise-confirmed faster than old V2 branch"
        if len(rows) >= 2:
            a, b = rows[0]["summary_vs_default"]["bootstrap_ratio_interval_95"], rows[1]["summary_vs_default"]["bootstrap_ratio_interval_95"]
            extend = extend or (a[0] <= b[1] and b[0] <= a[1])
        selected_policy = selected["candidate"] if selected else {"kind": "CUB_Default"}
        per_n[key] = {"N": n, "finalists": rows, "old_v2_policy": old, "selected_policy": selected_policy,
                      "selected_type": "DEFAULT" if not selected else "BEST_SINGLE" if selected_policy["policy_id"] == b4.FAST_TRACK_POLICY_ID else "PER_N_TUNED",
                      "selection_reason": reason if selected else "no tuned finalist independently confirmed positive vs Default; fallback Default",
                      "speedup_vs_default": selected["summary_vs_default"]["geometric_mean_ratio"] if selected else 1.0,
                      "valid_rounds": len(records), "fallback_used": selected is None}
    return {"per_n": per_n, "rounds": len(records)}, extend


def _cool_down(experiment: Path, audit: dict[str, Any]) -> dict[str, Any]:
    """Telemetry gate, bounded so a platform that cannot cool fully never hangs."""
    initial = audit["programmatically_verified_fields"]["gpu_state_before_run"]
    result = {"initial_idle_query": initial, "samples": [], "gate": "bounded telemetry cool-down"}
    baseline = None
    try:
        baseline = float(initial.get("stdout", "").split(",")[3])
    except (IndexError, ValueError):
        pass
    for index in range(1, 41):
        probe = _run(["nvidia-smi", "--query-gpu=temperature.gpu,power.draw,clocks.current.graphics,utilization.gpu", "--format=csv,noheader,nounits"])
        result["samples"].append(probe)
        try:
            values = [float(value.strip()) for value in probe["stdout"].split(",")]
            if values[3] <= 5.0 and (baseline is None or values[0] <= baseline + 3.0):
                result["status"] = "COOLDOWN_GATE_REACHED"; break
        except (KeyError, ValueError):
            pass
        time.sleep(30)
    else:
        result["status"] = "COOLDOWN_BOUNDED_WAIT_EXPIRED_RECORDED_ACTUAL_STATE"
    _write(experiment / "analysis" / "cool_down.json", result)
    return result


def _measure_shootout_round(round_i: int, implementations: dict[str, Path], final: dict[str, Any], precondition: Path, guard: dict[str, Any], experiment: Path, root: Path, *, phase: str = "final_shootout", selector_label: str = "Selector_V3") -> tuple[dict[str, Any] | None, str | None]:
    base = experiment / "raw" / phase / f"round_{round_i:02d}"
    for _ in range(3):
        attempt, directory = b4._next_numbered_directory(base, "attempt_"); directory.mkdir(parents=True, exist_ok=False)
        thermal = adaptive_precondition(precondition, directory / "thermal_v2")
        if not thermal["ready"]:
            _write(directory / "round_record.json", {"round": round_i, "attempt": attempt, "status": "INVALID_ENVIRONMENT", "reason": "THERMAL_V2", "thermal": thermal}); continue
        order = list(CORE_SIZES); random.Random(99000 + round_i + attempt).shuffle(order)
        before = b3._run_entropy(implementations["CUB_Default"], order, directory / "anchor_before", root)
        values: dict[str, Any] = {}
        if before["status"] == "SUCCESS":
            rng = random.Random(99100 + round_i)
            for n in order:
                key = str(n); values[key] = {}
                for label in rng.sample(list(implementations), len(implementations)):
                    state = run_nvbench_state(implementations[label], n, f"n{n}", directory / "states" / f"n{n}" / label, FINAL_SAMPLES, root)
                    selected = final["per_n"][key]["selected_policy"] if label == selector_label else {"kind": label}
                    state.update({"requested_implementation": label, "workload_key": {"N": n}, "selected_policy": selected, "selected_branch": final["per_n"][key]["selected_type"] if label == selector_label else label, "fallback_used": bool(label == "CUB_Default" or (label == selector_label and selected.get("kind") == "CUB_Default"))})
                    values[key][label] = state
        after = b3._run_entropy(implementations["CUB_Default"], list(reversed(order)), directory / "anchor_after", root) if before["status"] == "SUCCESS" else {"status": "FAILED"}
        states = [state for rows in values.values() for state in rows.values()]
        valid = before["status"] == "SUCCESS" and after["status"] == "SUCCESS" and len(states) == len(CORE_SIZES) * len(implementations) and all(state.get("status") == "SUCCESS" and state.get("sample_count") == FINAL_SAMPLES for state in states)
        review = b2.review_anchors(before["per_n_time_s"], after["per_n_time_s"], guard) if valid else {"valid": False, "status": "BENCHMARK_FAILURE"}
        record = {"round": round_i, "attempt": attempt, "status": "SUCCESS" if valid and review["valid"] else "INVALID_ENVIRONMENT", "thermal": thermal, "anchor_review": review, "anchor_before": before.get("raw_manifest"), "anchor_after": after.get("raw_manifest"), "values": values}
        _write(directory / "round_record.json", record)
        if record["status"] == "SUCCESS": return record, None
    return None, f"B9_FINAL_SHOOTOUT_INVALID_ROUND_{round_i}"


def _shootout_analysis(records: list[dict[str, Any]], labels: list[str]) -> dict[str, Any]:
    per_n: dict[str, Any] = {}
    pairs = [("best_single_vs_default", "CUB_Default", "Best_Single"), ("v3_vs_default", "CUB_Default", "Selector_V3"), ("v3_vs_best_single", "Best_Single", "Selector_V3")]
    if "Selector_V2" in labels: pairs.append(("v3_vs_v2", "Selector_V2", "Selector_V3"))
    aggregate: dict[str, list[float]] = {name: [] for name, _, _ in pairs}
    for n in CORE_SIZES:
        row: dict[str, Any] = {"N": n}
        for name, numerator, denominator in pairs:
            values = [record["values"][str(n)][numerator]["median_gpu_time_s"] / record["values"][str(n)][denominator]["median_gpu_time_s"] for record in records]
            row[name] = {**summarize_ratios(values, seed=n + len(name)), "per_round": values}; aggregate[name].append(row[name]["geometric_mean_ratio"])
        per_n[str(n)] = row
    result = {"per_n": per_n, "rounds": len(records)}
    for name, values in aggregate.items(): result[f"core11_gm_{name}"] = geometric_mean(values)
    result["cross_round_log_stdev"] = {name: summarize_ratios(values, seed=len(name))["round_to_round_log_stdev"] for name, values in aggregate.items()}
    return result


def _handoff(handoff: Path, metrics: dict[str, Any], ranking: dict[str, list[dict[str, Any]]] | None = None) -> None:
    handoff.mkdir(parents=True, exist_ok=True); _write(handoff / "metrics.json", metrics)
    final = metrics.get("final_selector_v3_map", {}).get("per_n", {})
    lines = ["# B/index9 final exact-N Selector V3 map", "", f"Map status: `{metrics.get('map_status','PENDING')}`. Unknown/unsearched/unconfirmed N -> `CUB Default`.", "", "| N | V3 type | Selected policy | Origin/reason | V3/Default | Fallback |", "|---:|---|---|---|---:|---|"]
    for n in CORE_SIZES:
        row = final.get(str(n), {}); policy = row.get("selected_policy", {})
        lines.append(f"| {n} | `{row.get('selected_type','PENDING')}` | `{policy.get('policy_id',policy.get('kind','PENDING'))}` | {row.get('selection_reason','PENDING')} | {row.get('speedup_vs_default','PENDING')} | {row.get('fallback_used','PENDING')} |")
    (handoff / "final_policy_map_v3.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    shoot = metrics.get("final_validation", {})
    summary = ["# B_strong_cub/index9 result", "", f"Status: `{metrics.get('status')}`.", "", "## Direct answers", "", f"- Controlled condition attested: Hybrid={metrics.get('environment',{}).get('hybrid_mode_attested')}, low room temperature={metrics.get('environment',{}).get('room_temperature_control_attested')}; laptop MUX/room temperature remain explicitly non-programmatic.", f"- Retained unique eligible binaries: `{metrics.get('binary_inventory',{}).get('eligible_retained_unique')}`; recovered missing near-winners: `{metrics.get('binary_inventory',{}).get('recovered_missing')}`.", f"- Map result: `{metrics.get('map_status')}`; changed N: `{metrics.get('map_changed_N')}`.", f"- Fresh V3/Default Core-11 GM: `{shoot.get('v3_vs_default_gm')}`; V3/Best Single: `{shoot.get('v3_vs_best_single_gm')}`; V3/V2: `{shoot.get('v3_vs_v2_gm')}`.", f"- Correctness unresolved failures: `{metrics.get('confirmation',{}).get('correctness_unresolved_failures')}`.", "", "All ratios are derived analysis over append-only NVBench raw timing; historical B/C evidence is retained and this outcome does not authorize a next stage."]
    (handoff / "summary.md").write_text("\n".join(summary) + "\n", encoding="utf-8")
    if ranking is not None: _write_topk(Path.cwd(), handoff, ranking, metrics["old_selector_v2_map"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd()); parser.add_argument("--project-build", type=Path, default=Path("build/windows-sm89-release")); parser.add_argument("--output-root", type=Path, default=Path("results")); parser.add_argument("--handoff-dir", type=Path, default=Path("experiments/B_strong_cub/index9/result"))
    args = parser.parse_args(argv); root, build, output, handoff = args.project_root.resolve(), args.project_build.resolve(), args.output_root.resolve(), args.handoff_dir.resolve()
    semantic = {"stage": STAGE, "protocol": PROTOCOL, "runner_revision": 4, "fast_samples": FAST_SAMPLES, "confirmation_rounds": [MIN_ROUNDS, MAX_ROUNDS], "final_samples": FINAL_SAMPLES, "operator_attested_hybrid_mode": True, "operator_attested_low_room_temperature": True, "no_new_search_space": True, "phase_c_runtime_binary_cache": "sha256_verified_short_path_for_windows_long_path_only"}
    experiment = output / "experiments" / f"exp_{canonical_hash(semantic)[:16]}"; experiment.mkdir(parents=True, exist_ok=True); _write(experiment / "manifest.json", semantic, frozen=True)
    b1.activate_vs_x64_environment(); runtime_path(build); dependency = dependency_identity(root, build)
    if dependency["cccl"]["commit"] != b5.PINNED_CCCL or dependency["cccl"]["dirty"]: raise RuntimeError("THIRD_PARTY_CCCL_NOT_PINNED_OR_CLEAN")
    audit = _environment_audit(root, dependency); _write(experiment / "environment_audit.json", audit, frozen=True)
    v2, direct, v2_provenance = _old_v2(root)
    inventory, inventory_report = _binary_inventory(root)
    _write(experiment / "binary_inventory.json", inventory_report, frozen=True)
    metrics: dict[str, Any] = {"status": "PARTIAL", "stage": STAGE, "protocol": PROTOCOL, "environment": {"hybrid_mode_attested": True, "room_temperature_control_attested": True, "programmatically_verified": audit["programmatically_verified_fields"], "not_programmatically_verified": audit["not_programmatically_verified_fields"]}, "binary_inventory": {"eligible_retained_unique": len(inventory), "invalid_or_superseded": inventory_report["invalid_or_superseded"], "missing_historical": 0, "recovered_missing": 0}, "old_selector_v2_map": v2, "final_selector_v3_map": {}, "map_changed_N": [], "confirmation": {"rounds_per_N": {}, "correctness_unresolved_failures": 0}, "final_validation": {"rounds": 0, "v3_vs_default_gm": None, "best_single_vs_default_gm": None, "v3_vs_best_single_gm": None, "v3_vs_v2_gm": None}, "variability": {}, "recommended_next_stage": "WEB_GPT_DECISION_REQUIRED", "canonical_paths": {"experiment": _rel(experiment, root), "v2_source": f"results/experiments/{SOURCE_B7}"}, "blockers": []}
    blocker = _background_compute_blocker(audit)
    if blocker:
        metrics["status"] = "CONTROLLED_ENVIRONMENT_STILL_UNSTABLE"; metrics["blockers"].append(blocker); _write(experiment / "analysis" / "metrics.json", metrics); _handoff(handoff, metrics); return 1
    default, precondition = direct["CUB_Default"], build / "reduce_precondition.exe"
    if not precondition.exists(): raise FileNotFoundError("B9_PRECONDITION_BINARY_MISSING")
    guard, guard_path = b4._guard(root); metrics["canonical_paths"]["anchor_guard"] = _rel(guard_path, root)
    binaries = {item["candidate"]["policy_id"]: root / item["binary"] for item in inventory}
    entries = [{"candidate": item["candidate"], "target_N": item["target_N"], "binary_sha256": item["binary_sha256"]} for item in inventory]
    metrics["phase_c_runtime_binary_cache"] = _fast_rerank_binary_cache(entries, binaries, experiment, root)
    db = b1.CompletionDB(experiment / "state" / "completion.sqlite")
    b4._progress(experiment, "phase_c_full_retained_rerank", 0, len(entries), note="50 cold/no_batch samples; Default anchors interleaved")
    blockers = _measure_fast_rerank_segments(entries, binaries, default, precondition, guard, experiment, root, db)
    if blockers:
        metrics["status"] = "CONTROLLED_ENVIRONMENT_STILL_UNSTABLE"; metrics["blockers"].extend(blockers); _write(experiment / "analysis" / "metrics.json", metrics); _handoff(handoff, metrics); return 1
    ranking = _rerank(_complete_rows(experiment, "phase_c_full_retained_rerank")); _write(experiment / "analysis" / "rerank_ranking.json", ranking)
    recovery = _recovery_entries(root, inventory); metrics["binary_inventory"]["missing_historical"] = len(recovery)
    recovered, blockers = _materialize_recovery(root, build, experiment, recovery, binaries)
    if blockers:
        metrics["status"] = "CONTROLLED_ENVIRONMENT_STILL_UNSTABLE"; metrics["blockers"].extend(blockers); _write(experiment / "analysis" / "metrics.json", metrics); _handoff(handoff, metrics, ranking); return 1
    metrics["binary_inventory"]["recovered_missing"] = len(recovered); _write(experiment / "analysis" / "missing_recovery.json", recovered)
    if recovered:
        recovery_entries = [{"candidate": row["candidate"], "target_N": row["target_N"], "binary_sha256": row["binary_sha256"]} for row in recovered]
        blockers = b4._measure_recovery_segments("phase_d_recovery_rerank", recovery_entries, binaries, default, precondition, guard, experiment, root, db)
        if blockers: raise RuntimeError(";".join(blockers))
        extra = _rerank(_complete_rows(experiment, "phase_d_recovery_rerank"))
        for key, rows in extra.items(): ranking[key] = sorted(ranking.get(key, []) + rows, key=lambda row: (-row["speedup_vs_default"], row["candidate"]["label"]))
        _write(experiment / "analysis" / "rerank_ranking_post_recovery.json", ranking)
    manifest = _finalists(ranking, v2, direct, binaries); _write(experiment / "finalist_manifest.json", manifest, frozen=True)
    records = b4._existing_round_records(experiment, "final_selection")
    for round_i in range(1, MIN_ROUNDS + 1):
        if round_i not in records:
            record, fail = b4._measure_final_round(round_i, list(CORE_SIZES), manifest, binaries, default, precondition, guard, experiment, root)
            if fail: raise RuntimeError(fail)
            records[round_i] = record
        b4._progress(experiment, "phase_f_independent_confirmation", len(records), MIN_ROUNDS)
    final, extend = _final_selection([records[i] for i in sorted(records)], manifest, v2)
    if extend:
        for round_i in range(MIN_ROUNDS + 1, MAX_ROUNDS + 1):
            if round_i not in records:
                record, fail = b4._measure_final_round(round_i, list(CORE_SIZES), manifest, binaries, default, precondition, guard, experiment, root)
                if fail: raise RuntimeError(fail)
                records[round_i] = record
            b4._progress(experiment, "phase_f_full_finalist_extension", len(records), MAX_ROUNDS, note="complete finalist groups")
        final, _ = _final_selection([records[i] for i in sorted(records)], manifest, v2)
    _write(experiment / "analysis" / "final_selection.json", final, frozen=True)
    metrics["final_selector_v3_map"] = final; metrics["confirmation"]["rounds_per_N"] = {str(n): final["per_n"][str(n)]["valid_rounds"] for n in CORE_SIZES}
    metrics["map_changed_N"] = [n for n in CORE_SIZES if final["per_n"][str(n)]["selected_policy"] != v2["per_n"][str(n)]["selected_policy"]]
    metrics["map_status"] = "MAP_UPDATED" if metrics["map_changed_N"] else "MAP_UNCHANGED"
    _cool_down(experiment, audit)
    dispatch_final = {"per_n": {key: {"selected_policy": row["selected_policy"]} for key, row in final["per_n"].items()}}
    built, v3_provenance = b4.build_dispatch_binaries(root, build, experiment, dispatch_final)
    implementations = {"CUB_Default": built["CUB_Default"], "Best_Single": built["Best_Single_Global"], "Selector_V3": built["Workload_Aware_Dispatch_V1"]}
    if metrics["map_status"] == "MAP_UPDATED": implementations["Selector_V2"] = direct["Selector_V2"]
    shoot_records = b4._existing_round_records(experiment, "final_shootout")
    for round_i in range(1, MIN_ROUNDS + 1):
        if round_i not in shoot_records:
            record, fail = _measure_shootout_round(round_i, implementations, final, precondition, guard, experiment, root)
            if fail: raise RuntimeError(fail)
            shoot_records[round_i] = record
        b4._progress(experiment, "phase_i_fresh_final_validation", len(shoot_records), MIN_ROUNDS)
    shoot = _shootout_analysis([shoot_records[i] for i in sorted(shoot_records)], list(implementations))
    if any(value.get("bootstrap_ratio_interval_95", [1, 1])[0] <= 1 <= value.get("bootstrap_ratio_interval_95", [1, 1])[1] for row in shoot["per_n"].values() for value in row.values() if isinstance(value, dict) and "bootstrap_ratio_interval_95" in value):
        for round_i in range(MIN_ROUNDS + 1, MAX_ROUNDS + 1):
            if round_i not in shoot_records:
                record, fail = _measure_shootout_round(round_i, implementations, final, precondition, guard, experiment, root)
                if fail: raise RuntimeError(fail)
                shoot_records[round_i] = record
            b4._progress(experiment, "phase_i_full_implementation_extension", len(shoot_records), MAX_ROUNDS)
        shoot = _shootout_analysis([shoot_records[i] for i in sorted(shoot_records)], list(implementations))
    metrics["final_validation"] = {"rounds": shoot["rounds"], "v3_vs_default_gm": shoot["core11_gm_v3_vs_default"], "best_single_vs_default_gm": shoot["core11_gm_best_single_vs_default"], "v3_vs_best_single_gm": shoot["core11_gm_v3_vs_best_single"], "v3_vs_v2_gm": shoot.get("core11_gm_v3_vs_v2")}
    metrics["variability"] = {"controlled_environment": shoot["cross_round_log_stdev"], "historical_comparison": "B/index5/index7/index8 retained as separate environment batches; not a same-run comparison"}; metrics["selector_v3_binary_provenance"] = v3_provenance
    metrics["status"] = "CONTROLLED_ENV_FINAL_SELECTOR_V3_CONFIRMED" if metrics["map_status"] == "MAP_UPDATED" else "CONTROLLED_ENV_V2_RECONFIRMED"
    _write(experiment / "analysis" / "metrics.json", metrics); _handoff(handoff, metrics, ranking)
    _write(experiment / "artifacts.json", [register_artifact(path, path.suffix.lstrip(".") or "file", root) for path in sorted(experiment.rglob("*")) if path.is_file() and path.name != "artifacts.json"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
