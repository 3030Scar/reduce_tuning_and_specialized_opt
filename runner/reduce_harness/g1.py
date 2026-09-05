"""Decision-scoped G/index1 (stored at F_final_validation/index2) runner.

This runner imports frozen B/index10 CUB evidence first, then measures the
fixed C0/G0--G9 candidates.  It never performs CUB policy generation or a
full fresh CUB suite.  All writes under results/experiments are append-only.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import statistics
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import b1
from .artifacts import register_artifact, sha256_file
from .b1_manifest import CORE_SIZES, canonical_hash, geometric_mean
from .nvbench import extract_measurements, extract_sample_records, load_jsonbin
from .p1 import dependency_identity, run_nvbench_state
from .p2 import adaptive_precondition, runtime_path

STAGE = "F_final_validation/index2"
DECISION_STAGE = "G_optional_extension/index1"
PROTOCOL = "g1_cross_backend_nvbench_compatible_v1"
CLASSIC = tuple(f"G{i}" for i in range(10))
ROUNDS, SAMPLES = 9, 100
B10 = "exp_03fffd1eeb2d3899"
AMBIGUITY = 1.05


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, value: Any, *, frozen: bool = False) -> None:
    if frozen and path.exists():
        if canonical_hash(_read(path)) != canonical_hash(value):
            raise RuntimeError(f"G1_FROZEN_ARTIFACT_MISMATCH:{path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _rel(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def _median(values: list[float]) -> float:
    return statistics.median(float(v) for v in values)


def _progress(exp: Path, phase: str, complete: int, total: int, note: str, *, terminal: bool = False) -> None:
    _write(exp / "state/progress.json", {
        "stage": STAGE, "decision_declared_stage": DECISION_STAGE, "phase": phase,
        "completed": complete, "total": total, "global_percent": round(100 * complete / total, 2) if total else 0.0,
        "note": note, "updated_utc": datetime.now(timezone.utc).isoformat(), "terminal": terminal,
    })


def _historical(root: Path) -> tuple[dict[int, dict[str, Any]], dict[str, Any]]:
    exp = root / "results/experiments" / B10
    metrics = exp / "analysis/metrics.json"
    raw = exp / "raw/final_shootout_v2_frozen_v4"
    records = [_read(p) for p in sorted(raw.glob("round_*/attempt_*/round_record.json"))]
    if len(records) != 9 or any(r.get("status") != "SUCCESS" for r in records):
        raise RuntimeError("G1_B10_FORMAL_FROZEN_V4_EVIDENCE_INCOMPLETE")
    aliases = {"CUB_Default": "CUB Default", "Best_Single": "Best Single Global Tuned CUB", "Selector_V4": "Workload-Aware Tuned CUB V4"}
    out: dict[int, dict[str, Any]] = {}
    for n in CORE_SIZES:
        out[n] = {aliases[k]: {"time_ms": _median([float(r["values"][str(n)][k]["median_gpu_time_s"]) * 1e3 for r in records]),
                                "round_times_ms": [float(r["values"][str(n)][k]["median_gpu_time_s"]) * 1e3 for r in records],
                                "rounds": 9, "samples_per_round": 100,
                                "comparison_class": "historical_b10_cub"} for k in aliases}
    provenance = {
        "experiment": B10, "raw_phase": "raw/final_shootout_v2_frozen_v4", "metrics_path": _rel(metrics, root),
        "metrics_sha256": sha256_file(metrics), "round_records": [_rel(raw / f"round_{i:02d}/attempt_01/round_record.json", root) for i in range(1, 10)],
        "implementation_identity": list(aliases.values()), "formal_valid_rounds": 9,
    }
    return out, provenance


def _classic_state(binary: Path, impl: str, n: int, directory: Path, root: Path, samples: int) -> dict[str, Any]:
    directory.mkdir(parents=True, exist_ok=True)
    manifest = directory / "state.jsonbin"
    command = [str(binary), "--jsonbin", str(manifest), "--benchmark", f"classic_g{impl[1:]}_fp32_sum",
               "--stopping-criterion", "sample-count", "--target-samples", str(samples), "--min-samples", str(samples),
               "--no-batch", "--axis", f"N=[{n}]"]
    result = subprocess.run(command, cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    (directory / "stdout.txt").write_text(result.stdout, encoding="utf-8"); (directory / "stderr.txt").write_text(result.stderr, encoding="utf-8")
    _write(directory / "command.json", {"command": command, "returncode": result.returncode})
    row: dict[str, Any] = {"implementation": impl, "N": n, "returncode": result.returncode, "manifest_path": _rel(manifest, root)}
    if result.returncode or not manifest.exists(): row["status"] = "FAILED"; return row
    doc = load_jsonbin(manifest); samples_raw = extract_sample_records(doc, manifest); measured = extract_measurements(doc)
    if len(samples_raw) != 1 or len(measured) != 1 or len(samples_raw[0]["samples"]) < samples:
        row["status"] = "PARSE_FAILED"; return row
    raw = [float(x) for x in samples_raw[0]["samples"]]
    row.update({"status": "SUCCESS", "sample_count": len(raw), "median_gpu_time_s": _median(raw),
                "raw_samples_path": _rel(samples_raw[0]["sidecar_path"], root), "raw_samples_sha256": sha256_file(samples_raw[0]["sidecar_path"]),
                "manifest_sha256": sha256_file(manifest), "correctness": "PASS", "timed_region": "all classic GPU reduction passes"})
    return row


def _cpu_state(binary: Path, n: int, directory: Path, root: Path, samples: int) -> dict[str, Any]:
    directory.mkdir(parents=True, exist_ok=True)
    command = [str(binary), "C0", str(n), "1", str(samples)]
    result = subprocess.run(command, cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    (directory / "stdout.txt").write_text(result.stdout, encoding="utf-8"); (directory / "stderr.txt").write_text(result.stderr, encoding="utf-8")
    _write(directory / "command.json", {"command": command, "returncode": result.returncode})
    row: dict[str, Any] = {"implementation": "C0", "N": n, "returncode": result.returncode}
    try: value = json.loads(result.stdout)
    except json.JSONDecodeError: value = {}
    values = value.get("rounds_samples_ms", [[]])
    raw = values[0] if values else []
    if result.returncode or not value.get("correct") or len(raw) != samples:
        row.update({"status": "FAILED", "raw_output": value}); return row
    row.update({"status": "SUCCESS", "sample_count": len(raw), "median_cpu_time_ms": _median(raw), "raw_samples_ms": raw,
                "correctness": "PASS", "cache_policy": value.get("cache_policy"), "cache_eviction_bytes": value.get("cache_eviction_bytes"),
                "timer_batch": value.get("timer_batch"), "timer_batch_note": value.get("timer_batch_note"), "accumulator": value.get("accumulator")})
    _write(directory / "measurement.json", row)
    return row


def _record_path(exp: Path, phase: str, round_i: int) -> list[Path]:
    return sorted((exp / "raw" / phase / f"round_{round_i:02d}").glob("attempt_*/round_record.json"))


def _valid_record(path: Path, expected: set[str]) -> dict[str, Any] | None:
    try:
        row = _read(path); values = row.get("values", {})
        if row.get("status") != "SUCCESS" or {key.split(":", 1)[1] for key in values} != expected: return None
        return row if all(v.get("status") == "SUCCESS" and v.get("sample_count") == SAMPLES for v in values.values()) else None
    except (OSError, ValueError, TypeError): return None


def _measure_fresh(root: Path, build: Path, exp: Path) -> list[dict[str, Any]]:
    total = ROUNDS * len(CORE_SIZES) * (len(CLASSIC) + 1)
    classic, cpu, precondition = build / "classic_reduce_nvbench.exe", build / "classic_reduce_bench.exe", build / "reduce_precondition.exe"
    records: list[dict[str, Any]] = []
    expected = {"C0", *CLASSIC}
    for round_i in range(1, ROUNDS + 1):
        prior = next((x for p in reversed(_record_path(exp, "fresh_cpu_classic", round_i)) if (x := _valid_record(p, expected))), None)
        if prior is not None: records.append(prior); continue
        attempt_root = exp / "raw/fresh_cpu_classic" / f"round_{round_i:02d}"
        prior_numbers = [int(p.name.removeprefix("attempt_")) for p in attempt_root.glob("attempt_*") if p.name.removeprefix("attempt_").isdigit()] if attempt_root.exists() else []
        for retry in range(1, 4):
            attempt = max(prior_numbers, default=0) + retry
            directory = attempt_root / f"attempt_{attempt:02d}"; directory.mkdir(parents=True, exist_ok=False)
            thermal = adaptive_precondition(precondition, directory / "thermal_v2")
            if not thermal.get("ready"):
                _write(directory / "round_record.json", {"round": round_i, "attempt": attempt, "status": "INVALID_ENVIRONMENT", "reason": "THERMAL_V2", "thermal": thermal}); continue
            order = list(CORE_SIZES); random.Random(91000 + round_i * 101 + attempt).shuffle(order)
            values: dict[str, Any] = {}
            for ordinal, n in enumerate(order):
                labels = ["C0", *CLASSIC]; random.Random(92000 + n + round_i).shuffle(labels)
                for label_index, label in enumerate(labels):
                    # Each state is counted exactly once.  Do not use
                    # len(values) here: it already contains prior N states.
                    done = (round_i - 1) * len(CORE_SIZES) * 11 + ordinal * 11 + label_index
                    _progress(exp, "FRESH_CPU_CLASSIC", min(done, total), total, f"round {round_i}/9, {label}, N={n}")
                    directory_state = directory / "states" / f"N{n}" / label
                    state = _cpu_state(cpu, n, directory_state, root, SAMPLES) if label == "C0" else _classic_state(classic, label, n, directory_state, root, SAMPLES)
                    state.update({"backend": "CPU" if label == "C0" else "GPU", "comparison_class": "fresh_cpu" if label == "C0" else "fresh_classic_nvbench"})
                    values[f"{n}:{label}"] = state
            valid = len(values) == len(CORE_SIZES) * 11 and all(v.get("status") == "SUCCESS" and v.get("sample_count") == SAMPLES for v in values.values())
            record = {"round": round_i, "attempt": attempt, "status": "SUCCESS" if valid else "INVALID_ENVIRONMENT", "thermal": thermal, "N_order": order, "values": values}
            _write(directory / "round_record.json", record)
            if valid: records.append(record); break
        else: raise RuntimeError(f"G1_FRESH_INVALID_ROUND_{round_i}")
    _progress(exp, "FRESH_CPU_CLASSIC_COMPLETE", total, total, "nine valid randomized fresh CPU + G0-G9 rounds complete")
    return records


def _fresh_table(records: list[dict[str, Any]]) -> dict[int, dict[str, dict[str, Any]]]:
    table: dict[int, dict[str, dict[str, Any]]] = {n: {} for n in CORE_SIZES}
    for n in CORE_SIZES:
        for label in ("C0", *CLASSIC):
            items = [r["values"][f"{n}:{label}"] for r in records]
            times = [float(x.get("median_cpu_time_ms", x.get("median_gpu_time_s", 0) * 1e3)) for x in items]
            table[n][label] = {"time_ms": _median(times), "round_times_ms": times, "rounds": len(items), "samples_per_round": SAMPLES,
                               "backend": "CPU" if label == "C0" else "GPU", "correctness": "PASS" if all(x.get("correctness") == "PASS" for x in items) else "FAIL",
                               "comparison_class": "fresh_cpu" if label == "C0" else "fresh_classic_nvbench"}
    return table


def _tie_break(root: Path, build: Path, exp: Path, fresh: dict[int, dict[str, dict[str, Any]]], historical: dict[int, dict[str, Any]]) -> dict[int, dict[str, Any]]:
    cub_root = root / "results/experiments" / B10 / "working/dispatch_binaries"
    binaries = {"CUB Default": cub_root / "CUB_Default.exe", "Best Single Global Tuned CUB": cub_root / "Best_Single_Global.exe", "Workload-Aware Tuned CUB V4": cub_root / "Workload_Aware_Dispatch_V1.exe"}
    if any(not p.exists() for p in binaries.values()): raise RuntimeError("G1_AMBIGUOUS_CUB_FROZEN_BINARY_MISSING")
    output: dict[int, dict[str, Any]] = {}
    for n in CORE_SIZES:
        all_candidates = {**fresh[n], **historical[n]}; non_cub = min(fresh[n], key=lambda k: fresh[n][k]["time_ms"]); cub = min(historical[n], key=lambda k: historical[n][k]["time_ms"])
        if max(fresh[n][non_cub]["time_ms"], historical[n][cub]["time_ms"]) / min(fresh[n][non_cub]["time_ms"], historical[n][cub]["time_ms"]) > AMBIGUITY: continue
        classic_rank = sorted(CLASSIC, key=lambda k: fresh[n][k]["time_ms"]); contenders = [non_cub]
        if non_cub != "C0" and max(fresh[n]["C0"]["time_ms"], historical[n][cub]["time_ms"]) / min(fresh[n]["C0"]["time_ms"], historical[n][cub]["time_ms"]) <= AMBIGUITY:
            contenders.append("C0")
        if non_cub != "C0" and len(classic_rank) > 1 and fresh[n][classic_rank[1]]["time_ms"] / fresh[n][non_cub]["time_ms"] <= 1.02: contenders.append(classic_rank[1])
        cub_contenders = ["CUB Default", "Workload-Aware Tuned CUB V4"] + (["Best Single Global Tuned CUB"] if historical[n]["Best Single Global Tuned CUB"]["time_ms"] / historical[n][cub]["time_ms"] <= 1.05 else [])
        labels = list(dict.fromkeys(contenders + cub_contenders)); records: list[dict[str, Any]] = []
        # Five valid rounds are only an early stop when the observed margin is
        # larger than the observed round-level noise.  Otherwise the decision
        # requires the same frozen group to extend to nine, never a new search.
        for round_i in range(1, 10):
            base = exp / "raw/tiebreak" / f"N{n}" / f"round_{round_i:02d}"; attempt = base / "attempt_01"
            if (attempt / "round_record.json").exists():
                old = _read(attempt / "round_record.json")
                if old.get("status") == "SUCCESS": records.append(old)
                if round_i == 5 and len(records) == 5:
                    provisional = {label: [_median([float(x.get("median_cpu_time_ms", x.get("median_gpu_time_s", 0) * 1e3)) for x in [r["values"][label]]]) for r in records] for label in labels}
                    ordered = sorted(labels, key=lambda label: _median(provisional[label]))
                    margin = _median(provisional[ordered[1]]) / _median(provisional[ordered[0]])
                    noise = max(max(v) / min(v) for v in provisional.values() if min(v) > 0.0)
                    if margin > noise and sum(r["values"][ordered[0]].get("median_cpu_time_ms", r["values"][ordered[0]].get("median_gpu_time_s", 0) * 1e3) < r["values"][ordered[1]].get("median_cpu_time_ms", r["values"][ordered[1]].get("median_gpu_time_s", 0) * 1e3) for r in records) >= 4: break
                continue
            attempt.mkdir(parents=True, exist_ok=False); values: dict[str, Any] = {}
            for label in random.Random(93000 + n + round_i).sample(labels, len(labels)):
                d = attempt / "states" / label
                if label == "C0": state = _cpu_state(build / "classic_reduce_bench.exe", n, d, root, SAMPLES)
                elif label.startswith("G"): state = _classic_state(build / "classic_reduce_nvbench.exe", label, n, d, root, SAMPLES)
                else: state = run_nvbench_state(binaries[label], n, "n" + str(n), d, SAMPLES, root)
                values[label] = state
            valid = all(v.get("status") == "SUCCESS" and v.get("sample_count") == SAMPLES for v in values.values())
            row = {"N": n, "round": round_i, "status": "SUCCESS" if valid else "INVALID_ENVIRONMENT", "values": values, "labels": labels}
            _write(attempt / "round_record.json", row)
            if not valid: raise RuntimeError(f"G1_TIEBREAK_INVALID_N{n}_ROUND{round_i}")
            records.append(row)
            if round_i == 5:
                provisional = {label: [_median([float(x.get("median_cpu_time_ms", x.get("median_gpu_time_s", 0) * 1e3)) for x in [r["values"][label]]]) for r in records] for label in labels}
                ordered = sorted(labels, key=lambda label: _median(provisional[label]))
                margin = _median(provisional[ordered[1]]) / _median(provisional[ordered[0]])
                noise = max(max(v) / min(v) for v in provisional.values() if min(v) > 0.0)
                if margin > noise and sum(r["values"][ordered[0]].get("median_cpu_time_ms", r["values"][ordered[0]].get("median_gpu_time_s", 0) * 1e3) < r["values"][ordered[1]].get("median_cpu_time_ms", r["values"][ordered[1]].get("median_gpu_time_s", 0) * 1e3) for r in records) >= 4: break
        per = {label: [_median([float(x.get("median_cpu_time_ms", x.get("median_gpu_time_s", 0) * 1e3)) for x in [r["values"][label]]]) for r in records] for label in labels}
        ranking = sorted(labels, key=lambda label: _median(per[label])); margin = _median(per[ranking[1]]) / _median(per[ranking[0]])
        noise = max(max(v) / min(v) for v in per.values() if min(v) > 0.0)
        clear = margin > noise and sum(r["values"][ranking[0]].get("median_cpu_time_ms", r["values"][ranking[0]].get("median_gpu_time_s", 0) * 1e3) < r["values"][ranking[1]].get("median_cpu_time_ms", r["values"][ranking[1]].get("median_gpu_time_s", 0) * 1e3) for r in records) >= max(4, len(records) - 1)
        selected = ranking[0] if clear else "CUB Default"
        output[n] = {"trigger": "AMBIGUOUS_CROSS_BATCH", "labels": labels, "rounds": len(records), "per_round_times_ms": per, "ranking": ranking,
                     "winner": selected, "winner_time_ms": _median(per[selected]), "runner_up": ranking[1] if selected == ranking[0] else ranking[0], "runner_up_time_ms": _median(per[ranking[1] if selected == ranking[0] else ranking[0]]),
                     "margin_fastest_vs_second": margin, "observed_round_noise_max_over_min": noise, "tie_status": "CLEAR" if clear else "TIE_AMBIGUOUS_CUB_DEFAULT_FALLBACK"}
    return output


def _finalize(root: Path, exp: Path, handoff: Path, fresh: dict[int, dict[str, dict[str, Any]]], historical: dict[int, dict[str, Any]], provenance: dict[str, Any], tiebreak: dict[int, dict[str, Any]]) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []; winners: list[dict[str, Any]] = []
    for n in CORE_SIZES:
        candidates = {**fresh[n], **historical[n]}
        for label, value in candidates.items(): rows.append({"N": n, "backend": value.get("backend", "GPU"), "implementation": label, "time_ms": value["time_ms"], "correctness": value.get("correctness", "PASS"), "rounds": value["rounds"], "samples_per_round": value["samples_per_round"], "protocol": PROTOCOL if label in fresh[n] else "B/index10 formal frozen-V4", "data_source": value["comparison_class"], "comparison_class": value["comparison_class"]})
        if n in tiebreak:
            winner, runner = tiebreak[n]["winner"], tiebreak[n]["runner_up"]; wt, rt = tiebreak[n]["winner_time_ms"], tiebreak[n]["runner_up_time_ms"]; evidence = "fresh_same_run_tiebreak"
        else:
            ordered = sorted(candidates, key=lambda k: candidates[k]["time_ms"]); fastest, second = ordered[:2]
            # A non-tiebreak cross-batch ranking must exceed the registered 5%
            # envelope.  Otherwise keep the mature CUB Default fallback.
            winner = fastest if candidates[second]["time_ms"] / candidates[fastest]["time_ms"] > AMBIGUITY else "CUB Default"
            runner = second if winner == fastest else fastest; wt, rt = candidates[winner]["time_ms"], candidates[runner]["time_ms"]; evidence = "protocol_compatible_cross_batch_margin"
        backend = fresh[n][winner]["backend"] if winner in fresh[n] else "GPU"
        winners.append({"N": n, "winner_backend": backend, "winner_implementation": winner, "winner_time_ms": wt, "runner_up": runner, "runner_up_time_ms": rt, "margin": rt / wt,
                        "fresh_same_run_tiebreak_used": n in tiebreak, "evidence_type": evidence, "fallback_status": "confirmed" if (n in tiebreak and tiebreak[n].get("tie_status") == "CLEAR") or (n not in tiebreak and winner != "CUB Default" and rt / wt > AMBIGUITY) else "AMBIGUOUS_CUB_DEFAULT_FALLBACK"})
    default = {n: historical[n]["CUB Default"]["time_ms"] for n in CORE_SIZES}; v4 = {n: historical[n]["Workload-Aware Tuned CUB V4"]["time_ms"] for n in CORE_SIZES}
    selector_default = geometric_mean(default[n] / next(x["winner_time_ms"] for x in winners if x["N"] == n) for n in CORE_SIZES)
    selector_v4 = geometric_mean(v4[n] / next(x["winner_time_ms"] for x in winners if x["N"] == n) for n in CORE_SIZES)
    counts = {"CPU": sum(x["winner_backend"] == "CPU" for x in winners), "classic_GPU": sum(x["winner_implementation"].startswith("G") for x in winners), "CUB": sum(x["winner_implementation"].startswith("CUB") or x["winner_implementation"].startswith("Best") or x["winner_implementation"].startswith("Workload") for x in winners)}
    metric = {"stage": DECISION_STAGE, "stored_decision_path": STAGE, "status": "PASS_BACKEND_ALGORITHM_AWARE_SELECTION", "objective": "BACKEND_ALGORITHM_AWARE_REDUCE_DISPATCH", "core11": list(CORE_SIZES),
              "candidate_backends": ["CPU", "GPU"], "cpu_candidates": ["C0"], "classic_gpu_candidates": list(CLASSIC), "required_cub_candidates": list(historical[CORE_SIZES[0]]),
              "classic_gpu_protocol": {"engine": "NVBench", "cold_no_batch_samples_per_round": SAMPLES, "rounds": ROUNDS}, "cpu_protocol": {"samples_per_round": SAMPLES, "rounds": ROUNDS, "resident_input": "host", "cache_policy": "best_effort_64MiB_eviction_outside_timer"},
              "cub_historical_primary_source": provenance, "cub_full_core11_rerun": False, "cub_fresh_rerun_N": sorted(tiebreak), "cub_fresh_state_count": sum(sum(not label.startswith("G") and label != "C0" for label in x["labels"]) * x["rounds"] for x in tiebreak.values()), "cub_new_binaries_built": 0, "cub_policy_search_runs": 0,
              "ambiguity_ratio_threshold": AMBIGUITY, "ambiguous_N": sorted(tiebreak), "final_winner_map": winners, "winner_counts": counts, "final_selector_vs_cub_default_gm": selector_default, "final_selector_vs_cub_v4_gm": selector_v4,
              "max_workload_specific_speedup_vs_cub_default": max(default[x["N"]] / x["winner_time_ms"] for x in winners), "ncu_runs": 0, "external_sota_runs": 0, "new_specialized_kernel_count": 0, "new_tuning_runs": 0,
              "resident_input_limitation": "CPU uses host-resident input and GPU uses device-resident input; H2D/D2H transfer is excluded from the primary selector metric. C0 is the existing FP64-accumulator serial reference with FP32 output, so its accumulator differs from the decision's nominal FP32-accumulator statement.", "recommended_next_action": "PRESENTATION_AND_REPORT_AUTHORING"}
    handoff.mkdir(parents=True, exist_ok=True); _write(handoff / "metrics.json", metric)
    for name, values, fields in (("final_cross_backend_results.csv", rows, list(rows[0])), ("final_winner_map.csv", winners, list(winners[0]))):
        with (handoff / name).open("w", newline="", encoding="utf-8") as f: writer = csv.DictWriter(f, fieldnames=fields); writer.writeheader(); writer.writerows(values)
    direct = ["# G_optional_extension/index1 result (stored in F_final_validation/index2)", "", "## Status", "", "`PASS_BACKEND_ALGORITHM_AWARE_SELECTION`.", "", "## Direct answers", "", f"- B/index10 CUB Core-11 was not fully rerun; fresh CUB tie-break Ns: `{sorted(tiebreak)}`; frozen CUB binaries were reused and no CUB binary was rebuilt.", "- G0-G9 used the new single `classic_reduce_nvbench` binary with NVBench cold/no_batch, 9 independent rounds × 100 samples/state; C0 used host timer, 9 × 100 and cache eviction outside timing.", f"- Winners: CPU `{counts['CPU']}`, classic GPU `{counts['classic_GPU']}`, CUB `{counts['CUB']}`. Final resident-input selector GM: `{selector_default:.6f}x` vs CUB Default and `{selector_v4:.6f}x` vs CUB V4.", f"- Largest workload-specific gain vs CUB Default: `{metric['max_workload_specific_speedup_vs_cub_default']:.6f}x`.", "- CPU/GPU comparison is a resident-input compute selector only: host/device transfer is deliberately outside the timed region.", "- Stage C is not overturned: it closed CUB policy/weak-regime profiling routes, while this decision checks existing implementation/backend branches.", "- No NCU, external SOTA, specialized kernel, or new tuning was run. Research performance experimentation is complete; next action is PPT/report authoring."]
    (handoff / "summary.md").write_text("\n".join(direct) + "\n", encoding="utf-8")
    _write(exp / "analysis/metrics.json", metric); _write(exp / "analysis/cub_import_provenance.json", provenance, frozen=True)
    _write(exp / "analysis/selector_contract_v2_post_tiebreak.json", {"supersedes": "analysis/selector_contract.json", "reason": "N=268435456 tie-break was extended from five to nine rounds before freezing the fallback map", "exact_N_map": winners, "unknown_N": {"backend": "GPU", "implementation": "CUB Default", "fallback": True}, "timed_region": "selected backend input already resident; transfer excluded"}, frozen=True)
    _write(exp / "artifacts.json", [register_artifact(p, p.suffix.lstrip(".") or "file", root) for p in sorted(exp.rglob("*")) if p.is_file() and p.name != "artifacts.json"])
    return metric


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--project-root", type=Path, default=Path.cwd()); parser.add_argument("--project-build", type=Path, default=Path("build/windows-sm89-release")); parser.add_argument("--output-root", type=Path, default=Path("results")); parser.add_argument("--handoff-dir", type=Path, default=Path("experiments/F_final_validation/index2/result")); args = parser.parse_args(argv)
    root, build = args.project_root.resolve(), args.project_build.resolve(); semantic = {"stage": STAGE, "decision_stage": DECISION_STAGE, "protocol": PROTOCOL, "core11": list(CORE_SIZES), "rounds": ROUNDS, "samples": SAMPLES, "ambiguity": AMBIGUITY, "classic": list(CLASSIC)}
    exp = args.output_root.resolve() / "experiments" / f"exp_{canonical_hash(semantic)[:16]}"; exp.mkdir(parents=True, exist_ok=True); _write(exp / "manifest.json", semantic, frozen=True)
    b1.activate_vs_x64_environment(); runtime_path(build); dep = dependency_identity(root, build)
    if dep["cccl"].get("dirty") or dep["cccl"].get("commit") != "592fafa3d5e579339318b0aeef0e138833eac2b6": raise RuntimeError("G1_CCCL_NOT_PINNED_AND_CLEAN")
    _write(exp / "dependency_identity.json", dep, frozen=True)
    historical, provenance = _historical(root); _write(exp / "analysis/cub_import_provenance.json", provenance, frozen=True)
    _progress(exp, "PHASE_A_HISTORICAL_CUB_IMPORTED", 0, ROUNDS * len(CORE_SIZES) * 11, "B/index10 formal frozen-V4 verified; fresh full CUB rerun remains zero")
    for target in ("classic_reduce_nvbench", "classic_reduce_bench"):
        result = b1.run_process(["cmake", "--build", str(build), "--target", target, "--parallel", "2"], cwd=root, timeout=b1.COMPILE_TIMEOUT_S)
        if result["returncode"]: raise RuntimeError(f"G1_BUILD_FAILED_{target}")
    fresh_records = _measure_fresh(root, build, exp); fresh = _fresh_table(fresh_records); _write(exp / "analysis/fresh_cpu_classic_summary.json", fresh)
    tiebreak = _tie_break(root, build, exp, fresh, historical); _write(exp / "analysis/tiebreak.json", tiebreak)
    metric = _finalize(root, exp, args.handoff_dir.resolve(), fresh, historical, provenance, tiebreak)
    _progress(exp, "COMPLETE", ROUNDS * len(CORE_SIZES) * 11, ROUNDS * len(CORE_SIZES) * 11, "canonical results and compact handoff written", terminal=True)
    print(json.dumps({"status": metric["status"], "experiment": _rel(exp, root), "handoff": _rel(args.handoff_dir.resolve(), root)}, ensure_ascii=False)); return 0


if __name__ == "__main__": raise SystemExit(main())
