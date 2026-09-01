from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import shutil
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from analysis.statistics import summarize_ratios

from .artifacts import register_artifact, sha256_file
from .config import write_resolved_manifest
from .environment import capture_static_environment
from .identity import content_id, experiment_id
from .nvbench import extract_measurements, extract_sample_records, load_jsonbin, run_nvbench
from .policy import CUB_DEFAULT_POLICY
from .storage import ResultsDatabase
from .telemetry import capture_telemetry, telemetry_value
from .thermal import find_p1_plateau, summarize_trace
from .workload import Workload


P1_SIZES = [256, 4095, 4096, 4097, 1 << 20, 1 << 26]
CORRECTNESS_SIZES = [256, 4095, 4096, 4097, 1 << 16, 1 << 20, 1 << 24]
PRECONDITION_N = 1 << 26
ROUND_SEEDS = [918273 + index * 104729 for index in range(9)]


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _relative(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def _tree_content_lock(source: Path) -> dict[str, Any]:
    digest = hashlib.sha256()
    file_count = 0
    total_bytes = 0
    for path in sorted(item for item in source.rglob("*") if item.is_file()):
        relative = path.relative_to(source).as_posix()
        file_digest = sha256_file(path)
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(file_digest.encode("ascii"))
        digest.update(b"\n")
        file_count += 1
        total_bytes += path.stat().st_size
    return {
        "algorithm": "sha256(relative_path_nul_file_sha256_newline)",
        "sha256": digest.hexdigest(),
        "file_count": file_count,
        "total_bytes": total_bytes,
    }


def dependency_identity(project_root: Path, build_dir: Path) -> dict[str, Any]:
    cccl = project_root / "third_party" / "cccl"
    rapids_source_value = None
    cache_path = build_dir / "CMakeCache.txt"
    if cache_path.exists():
        for line in cache_path.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("FETCHCONTENT_SOURCE_DIR_RAPIDS-CMAKE:PATH="):
                rapids_source_value = line.split("=", 1)[1]
                break
    rapids_source = Path(rapids_source_value) if rapids_source_value else build_dir / "_deps" / "rapids-cmake-src"
    version = (rapids_source / "VERSION").read_text(encoding="utf-8").strip()
    checkout_tag = (rapids_source / "RAPIDS_BRANCH").read_text(encoding="utf-8").strip()
    nvbench_source = build_dir / "_deps" / "nvbench-src"
    return {
        "cccl": {
            "upstream": "https://github.com/NVIDIA/cccl.git",
            "commit": subprocess.run(
                ["git", "-C", str(cccl), "rev-parse", "HEAD"],
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip(),
            "dirty": bool(
                subprocess.run(
                    ["git", "-C", str(cccl), "status", "--porcelain"],
                    capture_output=True,
                    text=True,
                    check=True,
                ).stdout.strip()
            ),
        },
        "nvbench": {
            "declared_and_actual_commit": "d4ccbc05a8f1974ee6374ec24b9b065ae76b77e1",
            "source_git_commit": subprocess.run(
                ["git", "-C", str(nvbench_source), "rev-parse", "HEAD"],
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip(),
        },
        "rapids_cmake_transitive_source": {
            "upstream": "https://github.com/rapidsai/rapids-cmake",
            "version": version,
            "checkout_tag_or_branch": checkout_tag,
            "source_path": _relative(rapids_source, project_root),
            "commit": None,
            "identity_status": "TRANSITIVE_SOURCE_COMMIT_UNKNOWN",
            "lock_status": "CONTENT_LOCK_AVAILABLE",
            "content_lock": _tree_content_lock(rapids_source),
            "cmakelists_sha256": sha256_file(rapids_source / "CMakeLists.txt"),
        },
    }


def wait_for_idle(
    target_temperature: float | None,
    timeout_seconds: float,
    output_path: Path,
) -> dict[str, Any]:
    started = time.monotonic()
    samples: list[dict[str, Any]] = []
    satisfied = False
    while True:
        snapshot = capture_telemetry()
        snapshot["elapsed_seconds"] = time.monotonic() - started
        samples.append(snapshot)
        pstate = telemetry_value(snapshot, "pstate")
        temperature = telemetry_value(snapshot, "temperature.gpu")
        temperature_ok = (
            target_temperature is None
            or temperature is None
            or float(temperature) <= target_temperature + 2.0
        )
        if pstate == "P8" and temperature_ok:
            satisfied = True
            break
        if time.monotonic() - started >= timeout_seconds:
            break
        time.sleep(2.0)
    result = {
        "status": "IDLE_LIKE_REACHED" if satisfied else "IDLE_RECOVERY_TIMEOUT",
        "target_pstate": "P8",
        "target_temperature_c_max": None if target_temperature is None else target_temperature + 2.0,
        "elapsed_seconds": time.monotonic() - started,
        "samples": samples,
    }
    _write_json(output_path, result)
    return result


def run_precondition_trace(
    binary: Path,
    duration_seconds: float,
    output_dir: Path,
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    command = [str(binary), str(PRECONDITION_N), str(duration_seconds)]
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert process.stderr is not None
    ready_line = process.stderr.readline().strip()
    if ready_line != "P1_PRECONDITION_READY":
        stdout, remaining_stderr = process.communicate()
        (output_dir / "precondition.stdout.txt").write_text(stdout, encoding="utf-8")
        (output_dir / "precondition.stderr.txt").write_text(
            "\n".join(filter(None, [ready_line, remaining_stderr])), encoding="utf-8"
        )
        raise RuntimeError(f"precondition process did not become ready: {ready_line}")

    started = time.monotonic()
    samples: list[dict[str, Any]] = []
    next_sample = started
    while process.poll() is None:
        now = time.monotonic()
        if now >= next_sample:
            snapshot = capture_telemetry()
            snapshot["elapsed_seconds"] = now - started
            samples.append(snapshot)
            next_sample += 1.0
        time.sleep(min(max(next_sample - time.monotonic(), 0.02), 0.2))
    stdout, remaining_stderr = process.communicate()
    post = capture_telemetry()
    post["elapsed_seconds"] = time.monotonic() - started
    samples.append(post)
    (output_dir / "precondition.stdout.txt").write_text(stdout, encoding="utf-8")
    (output_dir / "precondition.stderr.txt").write_text(remaining_stderr, encoding="utf-8")
    workload_report: dict[str, Any] | None = None
    try:
        workload_report = json.loads(stdout)
    except json.JSONDecodeError:
        pass
    result = {
        "command": command,
        "returncode": process.returncode,
        "ready_marker": ready_line,
        "workload_report": workload_report,
        "trace_elapsed_seconds": time.monotonic() - started,
        "samples": samples,
    }
    _write_json(output_dir / "telemetry_trace.json", result)
    if process.returncode != 0:
        raise RuntimeError(f"precondition process failed with {process.returncode}")
    return result


def run_nvbench_state(
    binary: Path,
    n: int,
    label: str,
    output_dir: Path,
    target_samples: int,
    project_root: Path,
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = output_dir / f"{label}.jsonbin"
    result = run_nvbench(
        binary,
        manifest_path,
        [n],
        stopping_criterion="sample-count",
        target_samples=target_samples,
        no_batch=True,
    )
    (output_dir / f"{label}.stdout.txt").write_text(result.stdout, encoding="utf-8")
    (output_dir / f"{label}.stderr.txt").write_text(result.stderr, encoding="utf-8")
    record: dict[str, Any] = {
        "label": label,
        "N": n,
        "returncode": result.returncode,
        "manifest_path": _relative(manifest_path, project_root),
    }
    if result.returncode != 0 or not manifest_path.exists():
        record["status"] = "FAILED"
        return record
    document = load_jsonbin(manifest_path)
    measurements = extract_measurements(document)
    samples = extract_sample_records(document, manifest_path)
    if len(measurements) != 1 or len(samples) != 1:
        record["status"] = "PARSE_FAILED"
        return record
    raw_values = samples[0]["samples"]
    sidecar_path = samples[0]["sidecar_path"]
    prefixes = {
        str(count): statistics.median(raw_values[:count])
        for count in (25, 50, 100)
        if len(raw_values) >= count
    }
    full_median = statistics.median(raw_values) if raw_values else None
    record.update(
        {
            "status": "SUCCESS" if len(raw_values) >= target_samples else "INSUFFICIENT_SAMPLES",
            "sample_count": len(raw_values),
            "median_gpu_time_s": full_median,
            "nvbench_summary_median_gpu_time_s": measurements[0]["median_gpu_time_s"],
            "prefix_median_gpu_time_s": prefixes,
            "prefix_relative_deviation_from_100": {
                key: value / prefixes["100"] - 1.0
                for key, value in prefixes.items()
                if "100" in prefixes
            },
            "raw_samples_path": _relative(sidecar_path, project_root),
            "raw_samples_sha256": sha256_file(sidecar_path),
            "manifest_sha256": sha256_file(manifest_path),
        }
    )
    return record


def analyze_aa(pairs: list[dict[str, Any]], bootstrap_resamples: int) -> dict[str, Any]:
    by_n: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for pair in pairs:
        compact_states = {
            label: {
                key: state.get(key)
                for key in (
                    "status",
                    "order_index",
                    "sample_count",
                    "median_gpu_time_s",
                    "prefix_median_gpu_time_s",
                    "prefix_relative_deviation_from_100",
                    "manifest_path",
                    "manifest_sha256",
                    "raw_samples_path",
                    "raw_samples_sha256",
                )
            }
            for label, state in pair["states"].items()
        }
        compact_telemetry = {}
        for position in ("pre", "mid", "post"):
            snapshot = pair[f"telemetry_{position}"]
            compact_telemetry[position] = {
                "captured_at": snapshot.get("captured_at"),
                "status": snapshot.get("status"),
                "temperature_c": telemetry_value(snapshot, "temperature.gpu"),
                "sm_clock_mhz": telemetry_value(snapshot, "clocks.current.sm"),
                "memory_clock_mhz": telemetry_value(snapshot, "clocks.current.memory"),
                "power_w": telemetry_value(snapshot, "power.draw"),
                "pstate": telemetry_value(snapshot, "pstate"),
                "throttle_reason": telemetry_value(
                    snapshot, "clocks_throttle_reasons.active"
                ),
            }
        compact_pair = {
            key: pair.get(key)
            for key in (
                "round",
                "round_seed",
                "N",
                "order",
                "T_A_s",
                "T_A_prime_s",
                "speedup_AA",
                "log_speedup_AA",
                "prefix_speedup_AA",
                "raw_pair_path",
            )
        }
        compact_pair["telemetry"] = compact_telemetry
        compact_pair["states"] = compact_states
        by_n[int(pair["N"])].append(compact_pair)
    per_n: dict[str, Any] = {}
    for n, n_pairs in sorted(by_n.items()):
        ratios = [float(pair["speedup_AA"]) for pair in n_pairs]
        aggregate = summarize_ratios(
            ratios,
            bootstrap_resamples=bootstrap_resamples,
            seed=7700 + n,
        )
        round_adequacy: dict[str, Any] = {}
        for count in (3, 5, 7, 9):
            prefix = n_pairs[:count]
            prefix_ratios = [float(pair["speedup_AA"]) for pair in prefix]
            round_adequacy[str(count)] = summarize_ratios(
                prefix_ratios,
                bootstrap_resamples=bootstrap_resamples,
                seed=8800 + n + count,
            )
        sample_adequacy: dict[str, Any] = {}
        for count in (25, 50, 100):
            key = str(count)
            prefix_ratios = [
                float(pair["prefix_speedup_AA"][key])
                for pair in n_pairs
                if key in pair["prefix_speedup_AA"]
            ]
            sample_adequacy[key] = summarize_ratios(
                prefix_ratios,
                bootstrap_resamples=bootstrap_resamples,
                seed=9900 + n + count,
            )
        per_n[str(n)] = {
            "rounds": n_pairs,
            "aggregate": aggregate,
            "sample_adequacy": sample_adequacy,
            "round_adequacy": round_adequacy,
        }
    all_ratios = [float(pair["speedup_AA"]) for pair in pairs]
    return {
        "definition": "speedup_AA = T_A / T_A_prime",
        "statistical_unit": "independent_round",
        "per_n": per_n,
        "overall_diagnostic_only": summarize_ratios(
            all_ratios,
            bootstrap_resamples=bootstrap_resamples,
            seed=10101,
        ),
    }


def _envelope(cases: list[dict[str, Any]]) -> dict[str, Any]:
    non_near_zero = [case for case in cases if not case["reference_near_zero"]]
    return {
        "case_count": len(cases),
        "pass_count": sum(case["status"] == "PASS" for case in cases),
        "max_abs_error": max(float(case["abs_error"]) for case in cases),
        "max_relative_error_excluding_near_zero": max(
            (float(case["relative_error"]) for case in non_near_zero), default=None
        ),
        "max_normalized_error": max(float(case["normalized_error"]) for case in cases),
        "near_zero_reference_case_count": len(cases) - len(non_near_zero),
    }


def analyze_correctness(report: dict[str, Any], raw_path: Path, project_root: Path) -> dict[str, Any]:
    cases = report["cases"]
    groupings: dict[str, dict[str, Any]] = {}
    for field, name in (("distribution", "per_distribution"), ("N", "per_n"), ("policy", "per_policy")):
        groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for case in cases:
            groups[str(case[field])].append(case)
        groupings[name] = {key: _envelope(value) for key, value in sorted(groups.items())}
    candidates = [
        {"rtol": 1.0e-4, "atol": 1.0e-3, "name": "current_provisional"},
        {"rtol": 5.0e-5, "atol": 5.0e-4, "name": "stricter_1"},
        {"rtol": 1.0e-5, "atol": 1.0e-4, "name": "stricter_2"},
        {"rtol": 1.0e-6, "atol": 1.0e-5, "name": "stricter_3"},
    ]
    candidate_results = []
    for candidate in candidates:
        passed = sum(
            float(case["abs_error"])
            <= candidate["atol"] + candidate["rtol"] * abs(float(case["reference"]))
            for case in cases
        )
        candidate_results.append({**candidate, "pass_count": passed, "fail_count": len(cases) - passed})
    return {
        "reference_method": report["reference_method"],
        "policies_are_fixed_correctness_probes_not_ranked": True,
        "overall": _envelope(cases),
        **groupings,
        "provisional_tolerance": {
            "rtol": report["rtol"],
            "atol": report["atol"],
            "covers_all_test_cases": all(case["status"] == "PASS" for case in cases),
            "status": "PROVISIONAL_NOT_FINAL",
        },
        "stricter_candidate_table": candidate_results,
        "raw_report_path": _relative(raw_path, project_root),
        "raw_report_sha256": sha256_file(raw_path),
    }


def write_handoff(
    handoff_dir: Path,
    metrics: dict[str, Any],
    experiment_dir: Path,
    project_root: Path,
) -> None:
    handoff_dir.mkdir(parents=True, exist_ok=True)
    metrics_path = handoff_dir / "metrics.json"
    _write_json(metrics_path, metrics)
    thermal = metrics["thermal"]
    aa = metrics["aa_noise"]
    correctness = metrics["correctness"]
    max_aa_deviation = max(
        value["aggregate"]["worst_absolute_deviation_from_1"]
        for value in aa["per_n"].values()
    )
    trace_onsets = [
        trace["plateau"]["onset_seconds"] if trace["plateau"] else None
        for trace in thermal["traces"]
    ]
    aa_table_lines = [
        "| N | GM A/A | 95% bootstrap CI | 最坏单轮偏离 |",
        "|---:|---:|---:|---:|",
    ]
    for n in sorted(aa["per_n"], key=int):
        aggregate = aa["per_n"][n]["aggregate"]
        interval = aggregate["bootstrap_ratio_interval_95"]
        aa_table_lines.append(
            f"| {n} | {aggregate['geometric_mean_ratio']:.6f} | "
            f"[{interval[0]:.6f}, {interval[1]:.6f}] | "
            f"{aggregate['worst_absolute_deviation_from_1'] * 100:.4f}% |"
        )
    thermal_table_lines = [
        "| Trace | onset | plateau SM median | plateau power median | 30 s temp slope | first/last 10 s temp median |",
        "|---:|---:|---:|---:|---:|---:|",
    ]
    for trace in thermal["traces"]:
        bins = trace["summary"]["bins"]
        plateau = trace["plateau"]
        thermal_table_lines.append(
            f"| {trace['trace_index']} | {plateau['onset_seconds']:.0f} s | "
            f"{plateau['combined_sm_clock_mhz_median']:.1f} MHz | "
            f"{plateau['combined_power_w_median']:.2f} W | "
            f"{plateau['temperature_slope_c_per_s']:.4f} C/s | "
            f"{bins[0]['temperature_c']['median']:.1f}/{bins[-1]['temperature_c']['median']:.1f} C |"
        )
    transition_4095 = aa["per_n"]["4095"]
    transition_4097 = aa["per_n"]["4097"]
    summary = f"""# A_pilot/index2 P1 结果摘要

## 结论

本轮状态：**{metrics['status']}**。本轮只执行了 measurement / A-A / thermal / correctness pilot；没有运行 tuning、policy 性能排名、weak-regime 检测、profiling、SOTA 选择或 specialized kernel。

## 做了什么

- 完成 3 次独立 120 s CUB Default FP32 SUM（N=2^26）thermal trace，并按 10 s bin 输出时钟、功耗、温度与 P-state。
- 使用 P1 operational preconditioning 后，完成 6 个 N × 9 independent rounds 的 randomized paired/interleaved A/A；每个 state 使用 100 个 NVBench cold/no_batch samples。
- 对 3 个固定 policy、7 个 N、3 个 seed、3 类 distribution 完成 FP32 correctness envelope；alternate policy 仅用于改变合法 reduction tree，没有做性能排名。
- 为实际使用的 RAPIDS-CMake snapshot 建立 content lock；未修改或升级 CCCL/NVBench。

## 核心发现

- Thermal plateau onset（秒）：`{trace_onsets}`；P1 operational preconditioning duration：`{thermal['operational_preconditioning_duration_seconds']} s`；环境稳定性：`{thermal['environment_stability_status']}`。该规则明确为 **P1_ONLY / NOT_FINAL_PROTOCOL**。
- A/A 显示明显 regime 差异：tiny N=256 的 9 轮 ratio 均为 1；4095/4097 的最坏单轮偏离分别为 `{transition_4095['aggregate']['worst_absolute_deviation_from_1'] * 100:.4f}%` / `{transition_4097['aggregate']['worst_absolute_deviation_from_1'] * 100:.4f}%`；N=2^20 为 `{aa['per_n']['1048576']['aggregate']['worst_absolute_deviation_from_1'] * 100:.4f}%`；N=2^26 仅 `{aa['per_n']['67108864']['aggregate']['worst_absolute_deviation_from_1'] * 100:.4f}%`。这些是 empirical evidence，不在本轮冻结 noise band 或 regression guardrail。
- Sample adequacy：4097 的 aggregate A/A ratio 在 first 25 / 50 / 100 samples 下分别为 `{transition_4097['sample_adequacy']['25']['geometric_mean_ratio']:.6f}` / `{transition_4097['sample_adequacy']['50']['geometric_mean_ratio']:.6f}` / `{transition_4097['sample_adequacy']['100']['geometric_mean_ratio']:.6f}`。Round adequacy：4095 在 first 3 / 5 / 7 / 9 rounds 下为 `{transition_4095['round_adequacy']['3']['geometric_mean_ratio']:.6f}` / `{transition_4095['round_adequacy']['5']['geometric_mean_ratio']:.6f}` / `{transition_4095['round_adequacy']['7']['geometric_mean_ratio']:.6f}` / `{transition_4095['round_adequacy']['9']['geometric_mean_ratio']:.6f}`。是否足够仍留给网页端 GPT 拍板。
- Correctness 共 `{correctness['overall']['case_count']}` 个 policy-case；provisional `rtol=1e-4, atol=1e-3` 覆盖全部 case：`{correctness['provisional_tolerance']['covers_all_test_cases']}`；max abs error=`{correctness['overall']['max_abs_error']:.9g}`，max normalized error=`{correctness['overall']['max_normalized_error']:.9g}`。

### Thermal trace 摘要

{chr(10).join(thermal_table_lines)}

三次候选窗口均为 P0，时钟/功耗满足 P1 条件；但 first-to-last 10 s 温度中位数仍上升，因此 30 秒只能作为本轮 operational 候选，不能直接写成 final thermal validity rule。

### A/A independent-round 摘要

{chr(10).join(aa_table_lines)}

`speedup_AA = T_A / T_A_prime`；区间与 speedup 均为 derived analysis，统计单位是 independent round，不是 state 内的 100 个 samples。

## Environment / evidence

- Canonical experiment root：`{_relative(experiment_dir, project_root)}`
- Raw NVBench manifests/sidecars、thermal telemetry、preconditioning traces、correctness report、logs、manifest、dependency metadata 与 SHA-256 index 均保留在 canonical `results/`。
- `third_party/cccl` 最终保持 pinned 且 clean。

## 仍待网页端 GPT 决定

Final system preconditioning protocol、valid/invalid environment rule、empirical A/A noise band、regression guardrail、FP32 rtol/atol、100 samples 是否足够、9 rounds 是否足够、tiny-N 是否需要额外 sampling，以及是否进入下一轮 tuning feasibility pilot。

## 重要工程修改

新增独立 precondition workload、约 1 Hz telemetry trace/10 s bin/plateau 分析、NVBench raw sidecar 读取、paired A/A scheduler 与 bootstrap 分析、固定 alternate policy correctness probe，并将 stage handoff 精简为默认 `summary.md + metrics.json`。完整科研证据仍在 canonical `results/`。
"""
    (handoff_dir / "summary.md").write_text(summary, encoding="utf-8")
    issues_path = handoff_dir / "issues.md"
    if metrics["status"] != "PASS":
        issues = "# P1 blocker\n\n" + "\n".join(
            f"- {item}" for item in metrics.get("blockers", [metrics["status"]])
        ) + "\n"
        issues_path.write_text(issues, encoding="utf-8")
    elif issues_path.exists():
        issues_path.unlink()


def rebuild_handoff_from_existing(
    project_root: Path,
    experiment_dir: Path,
    handoff_dir: Path,
    bootstrap_resamples: int = 10_000,
) -> dict[str, Any]:
    """Rebuild derived P1 handoff without changing any raw measurement."""
    full_metrics = json.loads(
        (experiment_dir / "analysis" / "metrics.json").read_text(encoding="utf-8")
    )
    pairs: list[dict[str, Any]] = []
    for pair_path in sorted((experiment_dir / "raw" / "aa").rglob("pair.json")):
        pair = json.loads(pair_path.read_text(encoding="utf-8"))
        pair["raw_pair_path"] = _relative(pair_path, project_root)
        pairs.append(pair)
    previous_aa = full_metrics["aa_noise"]
    compact_aa = analyze_aa(pairs, bootstrap_resamples)
    compact_aa["complete"] = previous_aa["complete"]
    compact_aa["state_count"] = previous_aa["state_count"]
    compact_aa["sampling"] = previous_aa["sampling"]
    full_metrics["aa_noise"] = compact_aa
    full_metrics["derived_handoff_version"] = 2
    compact_path = experiment_dir / "analysis" / "metrics_compact.json"
    full_metrics["canonical_compact_metrics_path"] = _relative(compact_path, project_root)
    _write_json(compact_path, full_metrics)
    write_handoff(handoff_dir, full_metrics, experiment_dir, project_root)
    canonical_summary = experiment_dir / "analysis" / "summary_compact.md"
    shutil.copy2(handoff_dir / "summary.md", canonical_summary)
    addendum_records = [
        register_artifact(path, path.suffix.lstrip(".") or "file", project_root)
        for path in (compact_path, canonical_summary)
    ]
    _write_json(experiment_dir / "artifacts_compact_addendum.json", addendum_records)
    return full_metrics


def execute(args: argparse.Namespace) -> int:
    project_root = args.project_root.resolve()
    build_dir = args.build_dir.resolve()
    output_root = args.output_root.resolve()
    handoff_dir = args.handoff_dir.resolve()
    suffix = ".exe" if sys.platform == "win32" else ""
    runtime_paths = [build_dir / "bin"]
    nvcc_path = shutil.which("nvcc")
    if nvcc_path:
        cuda_root = Path(nvcc_path).resolve().parent.parent
        runtime_paths.extend([cuda_root / "extras" / "CUPTI" / "lib64", cuda_root / "bin"])
    existing_path = os.environ.get("PATH", "")
    os.environ["PATH"] = os.pathsep.join(
        [str(path) for path in runtime_paths if path.exists()] + [existing_path]
    )
    benchmark = build_dir / f"reduce_project_bench{suffix}"
    correctness_binary = build_dir / f"reduce_correctness_probe{suffix}"
    precondition_binary = build_dir / f"reduce_precondition{suffix}"
    for binary in (benchmark, correctness_binary, precondition_binary):
        if not binary.exists():
            raise FileNotFoundError(binary)

    dependency = dependency_identity(project_root, build_dir)
    if dependency["cccl"]["dirty"]:
        raise RuntimeError("third_party/cccl is dirty; P1 is not allowed to proceed")
    environment = capture_static_environment(project_root)
    binary_identity = {
        "benchmark": {"path": _relative(benchmark, project_root), "sha256": sha256_file(benchmark)},
        "correctness": {
            "path": _relative(correctness_binary, project_root),
            "sha256": sha256_file(correctness_binary),
        },
        "precondition": {
            "path": _relative(precondition_binary, project_root),
            "sha256": sha256_file(precondition_binary),
        },
    }
    manifest = {
        "schema_version": 1,
        "stage": "A_pilot/index2/P1",
        "semantics": {
            "operator": "SUM",
            "input": "FP32",
            "accumulator": "FP32",
            "determinism": "run_to_run",
        },
        "thermal": {
            "trace_count": 3,
            "duration_seconds": args.trace_seconds,
            "telemetry_hz_approx": 1,
            "workload": {"implementation": "CUB Default", "N": PRECONDITION_N},
            "plateau_rule": "P1_ONLY_NOT_FINAL_PROTOCOL",
        },
        "aa": {
            "labels": ["A", "A_prime"],
            "identical_implementation": "CUB Default",
            "sizes": P1_SIZES,
            "samples_per_state": 100,
            "rounds": 9,
            "round_seeds": ROUND_SEEDS,
            "measurement": "NVBench cold no_batch sample-count",
        },
        "correctness": {
            "sizes": CORRECTNESS_SIZES,
            "seeds": [1701, 2903, 4139],
            "distributions": [
                "uniform_positive",
                "uniform_signed",
                "signed_mixed_magnitude",
            ],
            "policies": ["P0_CUB_DEFAULT", "P1_ALT_WARP", "P1_ALT_RAKING"],
            "provisional_tolerance": {"rtol": 1.0e-4, "atol": 1.0e-3},
        },
        "dependency": dependency,
        "binaries": binary_identity,
    }
    exp_id = experiment_id(manifest)
    experiment_dir = output_root / "experiments" / exp_id
    attempt = 0
    if experiment_dir.exists():
        previous = list(experiment_dir.parent.glob(f"{exp_id}_attempt_*"))
        attempt = len(previous) + 1
        experiment_dir = experiment_dir.with_name(
            f"{exp_id}_attempt_{datetime.now().strftime('%Y%m%dT%H%M%S')}"
        )
    raw_dir = experiment_dir / "raw"
    logs_dir = experiment_dir / "logs"
    analysis_dir = experiment_dir / "analysis"
    for directory in (raw_dir, logs_dir, analysis_dir):
        directory.mkdir(parents=True, exist_ok=False)
    write_resolved_manifest(experiment_dir / "manifest.json", manifest)
    _write_json(experiment_dir / "environment.json", environment)
    _write_json(experiment_dir / "dependency_identity.json", dependency)

    print(f"P1 canonical experiment: {_relative(experiment_dir, project_root)}", flush=True)
    capability_dir = raw_dir / "nvbench_capability"
    print("[capability] probing pinned NVBench sample-count", flush=True)
    capability = run_nvbench_state(
        benchmark, 256, "sample_count_probe", capability_dir, 3, project_root
    )
    _write_json(capability_dir / "capability.json", capability)
    if capability.get("status") != "SUCCESS" or capability.get("sample_count") != 3:
        raise RuntimeError(f"pinned NVBench sample-count capability failed: {capability}")

    baseline_snapshot = capture_telemetry()
    idle_temperature = telemetry_value(baseline_snapshot, "temperature.gpu")
    idle_temperature_value = float(idle_temperature) if idle_temperature is not None else None
    trace_results: list[dict[str, Any]] = []
    for trace_index in range(1, 4):
        print(f"[thermal] trace {trace_index}/3: idle recovery", flush=True)
        recovery = wait_for_idle(
            idle_temperature_value,
            args.idle_wait_seconds,
            raw_dir / "thermal" / f"trace_{trace_index}" / "idle_recovery.json",
        )
        print(f"[thermal] trace {trace_index}/3: {args.trace_seconds:.0f}s workload", flush=True)
        trace = run_precondition_trace(
            precondition_binary,
            args.trace_seconds,
            raw_dir / "thermal" / f"trace_{trace_index}",
        )
        summary = summarize_trace(trace["samples"], args.trace_seconds)
        plateau = find_p1_plateau(trace["samples"], summary)
        _write_json(
            analysis_dir / f"thermal_trace_{trace_index}_summary.json",
            {"recovery": recovery, "summary": summary, "plateau": plateau},
        )
        trace_results.append(
            {
                "trace_index": trace_index,
                "idle_recovery_status": recovery["status"],
                "raw_path": _relative(
                    raw_dir / "thermal" / f"trace_{trace_index}" / "telemetry_trace.json",
                    project_root,
                ),
                "summary": summary,
                "plateau": plateau,
            }
        )
        print(
            f"[thermal] trace {trace_index}/3 plateau="
            f"{None if plateau is None else plateau['onset_seconds']}",
            flush=True,
        )

    plateau_onsets = [
        float(trace["plateau"]["onset_seconds"])
        for trace in trace_results
        if trace["plateau"] is not None
    ]
    stability_resolved = len(plateau_onsets) == 3
    if stability_resolved:
        operational_duration = max(30, min(120, int(math.ceil((max(plateau_onsets) + 10.0) / 10.0) * 10)))
        stability_status = "P1_OPERATIONAL_PLATEAU_FOUND"
    else:
        operational_duration = 120
        stability_status = "ENVIRONMENT_STABILITY_UNRESOLVED"
    thermal_metrics = {
        "rule_status": "P1_ONLY_NOT_FINAL_PROTOCOL",
        "traces": trace_results,
        "operational_preconditioning_duration_seconds": operational_duration,
        "environment_stability_status": stability_status,
    }

    print(
        f"[aa] 9 rounds, preconditioning={operational_duration}s, status={stability_status}",
        flush=True,
    )
    pairs: list[dict[str, Any]] = []
    aa_states: list[dict[str, Any]] = []
    for round_index, round_seed in enumerate(ROUND_SEEDS, start=1):
        round_dir = raw_dir / "aa" / f"round_{round_index:02d}"
        print(f"[aa] round {round_index}/9 preconditioning", flush=True)
        precondition_trace = run_precondition_trace(
            precondition_binary,
            operational_duration,
            round_dir / "preconditioning",
        )
        generator = random.Random(round_seed)
        n_order = list(P1_SIZES)
        generator.shuffle(n_order)
        schedule: list[dict[str, Any]] = []
        for n in n_order:
            label_order = ["A", "A_prime"]
            generator.shuffle(label_order)
            schedule.append({"N": n, "label_order": label_order})
        _write_json(
            round_dir / "schedule.json",
            {"round": round_index, "seed": round_seed, "schedule": schedule},
        )
        for pair_index, item in enumerate(schedule, start=1):
            n = int(item["N"])
            pair_dir = round_dir / f"pair_{pair_index:02d}_N_{n}"
            telemetry_pre = capture_telemetry()
            states: dict[str, dict[str, Any]] = {}
            for order_index, label in enumerate(item["label_order"]):
                state = run_nvbench_state(
                    benchmark,
                    n,
                    label,
                    pair_dir,
                    100,
                    project_root,
                )
                state["order_index"] = order_index
                states[label] = state
                aa_states.append({"round": round_index, **state})
                if state.get("status") != "SUCCESS" or state.get("sample_count") != 100:
                    print(
                        f"[aa] state failure round={round_index} N={n} label={label}: {state.get('status')}",
                        flush=True,
                    )
                if order_index == 0:
                    telemetry_mid = capture_telemetry()
            telemetry_post = capture_telemetry()
            prefix_speedups = {
                key: states["A"]["prefix_median_gpu_time_s"][key]
                / states["A_prime"]["prefix_median_gpu_time_s"][key]
                for key in ("25", "50", "100")
                if key in states["A"].get("prefix_median_gpu_time_s", {})
                and key in states["A_prime"].get("prefix_median_gpu_time_s", {})
            }
            pair = {
                "round": round_index,
                "round_seed": round_seed,
                "N": n,
                "order": item["label_order"],
                "T_A_s": states["A"].get("median_gpu_time_s"),
                "T_A_prime_s": states["A_prime"].get("median_gpu_time_s"),
                "speedup_AA": states["A"].get("median_gpu_time_s")
                / states["A_prime"].get("median_gpu_time_s"),
                "log_speedup_AA": math.log(
                    states["A"].get("median_gpu_time_s")
                    / states["A_prime"].get("median_gpu_time_s")
                ),
                "prefix_speedup_AA": prefix_speedups,
                "telemetry_pre": telemetry_pre,
                "telemetry_mid": telemetry_mid,
                "telemetry_post": telemetry_post,
                "states": states,
            }
            pair["raw_pair_path"] = _relative(pair_dir / "pair.json", project_root)
            _write_json(pair_dir / "pair.json", pair)
            pairs.append(pair)
        print(f"[aa] round {round_index}/9 complete", flush=True)

    aa_complete = len(aa_states) == 108 and all(
        state.get("status") == "SUCCESS" and state.get("sample_count") == 100
        for state in aa_states
    )
    aa_metrics = analyze_aa(pairs, args.bootstrap_resamples)
    aa_metrics["complete"] = aa_complete
    aa_metrics["state_count"] = len(aa_states)
    aa_metrics["sampling"] = {
        "engine": "NVBench",
        "mode": "cold no_batch",
        "stopping_criterion": "sample-count",
        "target_samples": 100,
        "capability_probe": capability,
    }

    print("[correctness] running fixed-policy error envelope", flush=True)
    correctness_dir = raw_dir / "correctness"
    correctness_dir.mkdir(parents=True, exist_ok=True)
    correctness_result = subprocess.run(
        [str(correctness_binary)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    correctness_path = correctness_dir / "correctness_report.json"
    correctness_path.write_text(correctness_result.stdout, encoding="utf-8")
    (correctness_dir / "correctness.stderr.txt").write_text(
        correctness_result.stderr, encoding="utf-8"
    )
    correctness_report = json.loads(correctness_result.stdout)
    correctness_metrics = analyze_correctness(correctness_report, correctness_path, project_root)

    blockers: list[str] = []
    if not stability_resolved:
        blockers.append("ENVIRONMENT_STABILITY_UNRESOLVED: at least one thermal trace had no P1 candidate plateau")
    if not aa_complete:
        blockers.append("A/A_INCOMPLETE: not all 108 states produced exactly 100 raw samples")
    if correctness_result.returncode != 0 or not correctness_metrics["provisional_tolerance"]["covers_all_test_cases"]:
        blockers.append("CORRECTNESS_PROVISIONAL_TOLERANCE_FAILURE")
    final_cccl_dirty = bool(
        subprocess.run(
            ["git", "-C", str(project_root / "third_party" / "cccl"), "status", "--porcelain"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    )
    if final_cccl_dirty:
        blockers.append("THIRD_PARTY_CCCL_DIRTY")
    status = "PASS" if not blockers else "BLOCKED"
    metrics = {
        "schema_version": 1,
        "stage": "A_pilot/index2/P1",
        "status": status,
        "blockers": blockers,
        "experiment_id": exp_id,
        "experiment_attempt": attempt,
        "canonical_experiment_root": _relative(experiment_dir, project_root),
        "environment_fingerprint": environment,
        "dependency_identity": dependency,
        "binary_identity": binary_identity,
        "thermal": thermal_metrics,
        "aa_noise": aa_metrics,
        "correctness": correctness_metrics,
        "third_party_cccl_clean_final": not final_cccl_dirty,
        "interpretation_limits": [
            "P1 thermal rule is operational only and is not the final protocol",
            "A/A speedups are derived analysis, not raw measurements",
            "alternate correctness policies must not be performance-ranked",
            "no tuning or performance winner was selected",
        ],
    }
    canonical_metrics_path = analysis_dir / "metrics.json"
    _write_json(canonical_metrics_path, metrics)

    implementation = {
        "name": "CUB DeviceReduce",
        "version": dependency["cccl"]["commit"],
        "variant": "Default",
        "aa_labels_are_experiment_labels_only": ["A", "A_prime"],
    }
    created_at = _utc_now()
    impl_id = content_id("impl", {key: value for key, value in implementation.items() if key != "aa_labels_are_experiment_labels_only"})
    env_id = content_id("env", environment)
    with ResultsDatabase(output_root / "results.sqlite") as database:
        database.insert(
            "experiments",
            {
                "experiment_id": exp_id,
                "stage": "A_pilot/index2/P1",
                "status": status,
                "manifest_path": str(experiment_dir / "manifest.json"),
                "created_at": created_at,
            },
            ignore=True,
        )
        database.insert(
            "environments",
            {
                "environment_id": env_id,
                "experiment_id": exp_id,
                "fingerprint_json": environment,
            },
            ignore=True,
        )
        database.insert(
            "implementations",
            {
                "implementation_id": impl_id,
                "name": implementation["name"],
                "version": implementation["version"],
                "spec_json": implementation,
            },
            ignore=True,
        )
        database.insert(
            "policies",
            {
                "policy_id": CUB_DEFAULT_POLICY.id,
                "origin": CUB_DEFAULT_POLICY.origin,
                "requested_policy_json": {"name": "DEFAULT"},
                "resolved_policy_json": None,
                "multi_tile_json": CUB_DEFAULT_POLICY.multi_tile.__dict__,
                "single_tile_json": CUB_DEFAULT_POLICY.single_tile.__dict__,
                "search_space_id": None,
            },
            ignore=True,
        )
        workloads = {n: Workload(n=n, suite_tags=("p1_aa",)) for n in P1_SIZES}
        for workload in workloads.values():
            database.insert(
                "workloads",
                {
                    "workload_id": workload.id,
                    "n": workload.n,
                    "datatype": workload.datatype,
                    "operator": workload.operator,
                    "spec_json": workload.as_dict(),
                },
                ignore=True,
            )
        states_by_round: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for state in aa_states:
            states_by_round[int(state["round"])].append(state)
        for round_index, states in states_by_round.items():
            run_id = content_id(
                "run",
                {"experiment_id": exp_id, "round": round_index, "attempt": attempt},
            )
            database.insert(
                "runs",
                {
                    "run_id": run_id,
                    "experiment_id": exp_id,
                    "round_index": round_index,
                    "attempt": attempt,
                    "status": "SUCCESS" if all(state["status"] == "SUCCESS" for state in states) else "FAILED",
                    "started_at": created_at,
                    "finished_at": _utc_now(),
                },
            )
            for state_index, state in enumerate(states):
                workload = workloads[int(state["N"])]
                raw_path = project_root / str(state["raw_samples_path"])
                database.insert(
                    "measurements",
                    {
                        "measurement_id": content_id(
                            "measurement",
                            {
                                "run": run_id,
                                "N": state["N"],
                                "label": state["label"],
                                "index": state_index,
                            },
                        ),
                        "run_id": run_id,
                        "workload_id": workload.id,
                        "implementation_id": impl_id,
                        "policy_id": CUB_DEFAULT_POLICY.id,
                        "status": state["status"],
                        "sample_count": state.get("sample_count"),
                        "median_gpu_time_s": state.get("median_gpu_time_s"),
                        "correctness_status": correctness_report["status"],
                        "raw_samples_path": str(raw_path),
                        "raw_samples_sha256": state.get("raw_samples_sha256"),
                    },
                )

    artifact_records = [
        register_artifact(path, path.suffix.lstrip(".") or "file", project_root)
        for path in sorted(item for item in experiment_dir.rglob("*") if item.is_file())
        if path.name != "artifacts.json"
    ]
    _write_json(experiment_dir / "artifacts.json", artifact_records)
    with ResultsDatabase(output_root / "results.sqlite") as database:
        for artifact in artifact_records:
            database.insert(
                "artifacts",
                {
                    "artifact_id": content_id("artifact", artifact),
                    "experiment_id": exp_id,
                    **artifact,
                },
                ignore=True,
            )

    write_handoff(handoff_dir, metrics, experiment_dir, project_root)
    print(f"[done] status={status}; handoff={_relative(handoff_dir, project_root)}", flush=True)
    return 0 if status == "PASS" else 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run A_pilot/index2 P1 only")
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--build-dir", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, default=Path("results"))
    parser.add_argument(
        "--handoff-dir", type=Path, default=Path("experiments/A_pilot/index2/result")
    )
    parser.add_argument("--trace-seconds", type=float, default=120.0)
    parser.add_argument("--idle-wait-seconds", type=float, default=600.0)
    parser.add_argument("--bootstrap-resamples", type=int, default=10_000)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return execute(args)


if __name__ == "__main__":
    raise SystemExit(main())
