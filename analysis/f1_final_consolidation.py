"""Create the F/index1 final tables and Chinese presentation figures from evidence only."""
from __future__ import annotations

import csv
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT = ROOT / "results/experiments/exp_242468a2709d0259"
HANDOFF = ROOT / "experiments/F_final_validation/index1/result"
CORE11 = (256, 1024, 4096, 16384, 65536, 262144, 1048576, 4194304, 16777216, 67108864, 268435456)
GPU = tuple(f"G{i}" for i in range(10))


def load(path: Path) -> Any: return json.loads(path.read_text(encoding="utf-8"))
def sha(path: Path) -> str: return hashlib.sha256(path.read_bytes()).hexdigest()
def write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True); path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
def rel(path: Path) -> str: return path.resolve().relative_to(ROOT.resolve()).as_posix()
def median(values: list[float]) -> float:
    ordered = sorted(float(value) for value in values); midpoint = len(ordered) // 2
    return ordered[midpoint] if len(ordered) % 2 else (ordered[midpoint - 1] + ordered[midpoint]) / 2


def fresh_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for implementation in ("C0",) + GPU:
        for n in CORE11:
            paths = sorted((EXPERIMENT / "raw/measurements" / implementation / f"n{n}").glob("attempt_*/measurement.json"))
            if not paths: raise RuntimeError(f"missing fresh evidence: {implementation} N={n}")
            value, path = load(paths[-1]), paths[-1]
            if not value.get("correct"): raise RuntimeError(f"incorrect classic implementation: {implementation} N={n}")
            if implementation == "C0":
                samples, round_medians = value["elapsed_ms_samples"], [median(value["elapsed_ms_samples"])]
                rounds = 1
            else:
                samples, round_medians, rounds = [x for r in value["rounds_samples_ms"] for x in r], [median(r) for r in value["rounds_samples_ms"]], 3
            time_ms = median(round_medians)
            rows.append({"implementation": implementation, "N": n, "median_time_ms": time_ms,
                         "logical_input_throughput_gbps": n * 4 / (time_ms * 1e6), "correctness": "PASS",
                         "round_spread_max_over_min": max(round_medians) / min(round_medians), "rounds": rounds,
                         "samples_per_round": 20, "data_source": "F/index1 fresh measurement",
                         "artifact": rel(path), "artifact_sha256": sha(path),
                         "effective_path": value.get("effective_path", "host_serial"),
                         "semantics_note": "HOST-RESIDENT EDUCATIONAL REFERENCE" if implementation == "C0" else "device-resident FP32 SUM V1"})
    return rows


def cub_rows() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    metrics_path = ROOT / "results/experiments/exp_03fffd1eeb2d3899/analysis/metrics.json"
    raw_root = ROOT / "results/experiments/exp_03fffd1eeb2d3899/raw/final_shootout_v2_frozen_v4"
    records = [load(path) for path in sorted(raw_root.glob("round_*/attempt_*/round_record.json"))]
    if len(records) != 9 or any(x.get("status") != "SUCCESS" for x in records): raise RuntimeError("B/index10 V4 formal shootout is incomplete")
    names = {"CUB_Default": "CUB Default", "Best_Single": "Best Single Global Tuned CUB", "Selector_V4": "Workload-Aware Tuned CUB V4"}
    rows: list[dict[str, Any]] = []
    for n in CORE11:
        for source_name, label in names.items():
            values = [float(record["values"][str(n)][source_name]["median_gpu_time_s"]) for record in records]
            row_paths = [raw_root / f"round_{i:02d}/attempt_01/round_record.json" for i in range(1, 10)]
            time_ms = median(values) * 1e3
            rows.append({"implementation": label, "N": n, "median_time_ms": time_ms,
                         "logical_input_throughput_gbps": n * 4 / (time_ms * 1e6), "correctness": "PASS (historical)",
                         "round_spread_max_over_min": max(values) / min(values), "rounds": 9, "samples_per_round": 100,
                         "data_source": "B/index10 formal frozen-V4 final shootout historical canonical evidence",
                         "artifact": rel(row_paths[0]), "artifact_sha256": sha(row_paths[0]), "effective_path": source_name,
                         "semantics_note": "historical canonical NVBench cold/no_batch FP32 SUM V1"})
    return rows, {"experiment": "exp_03fffd1eeb2d3899", "metrics_path": rel(metrics_path), "metrics_sha256": sha(metrics_path),
                   "raw_phase": "raw/final_shootout_v2_frozen_v4", "round_records": [rel(p) for p in row_paths], "round_count": len(records),
                   "v4_vs_default_gm": load(metrics_path)["final_validation"]["v4_vs_default_gm"],
                   "best_single_vs_default_gm": load(metrics_path)["final_validation"]["best_single_vs_default_gm"]}


def emit_figures(rows: list[dict[str, Any]], cub: dict[str, Any], out: Path) -> list[Path]:
    plt.rcParams.update({"font.sans-serif": ["Microsoft YaHei", "SimHei", "Arial Unicode MS", "DejaVu Sans"], "axes.unicode_minus": False, "figure.dpi": 160})
    index = {(r["implementation"], r["N"]): r for r in rows}
    def line(implementations: list[tuple[str, str]], title: str, filename: str) -> Path:
        fig, ax = plt.subplots(figsize=(10, 6))
        for key, label in implementations:
            ax.plot(CORE11, [index[key, n]["median_time_ms"] for n in CORE11], marker="o", linewidth=1.8, label=label)
        ax.set_xscale("log", base=2); ax.set_yscale("log"); ax.set_xlabel("输入规模 N（log2）"); ax.set_ylabel("完整 Reduce 时间（ms，log）")
        ax.set_title(title); ax.grid(True, which="both", alpha=.25); ax.legend(fontsize=8, ncol=2); fig.tight_layout(); path = out / filename; fig.savefig(path); plt.close(fig); return path
    figure1 = line([("C0", "CPU 串行（主机常驻，仅教学参考）"), ("G0", "G0 全局内存树"), ("G3", "G3 顺序寻址共享内存"), ("G7", "G7 多元素/线程"), ("G8", "G8 Warp Shuffle"), ("G9", "G9 向量化现代手写"), ("CUB Default", "CUB Default"), ("Workload-Aware Tuned CUB V4", "工作负载感知 Tuned CUB V4")], "完整 Reduce 运行时间随规模变化", "runtime_scaling.png")
    n = 16777216; labels = [f"G{i}" for i in range(10)] + ["CUB\nDefault"]; keys = [f"G{i}" for i in range(10)] + ["CUB Default"]
    fig, ax = plt.subplots(figsize=(11, 6)); values = [index[key, n]["median_time_ms"] for key in keys]
    bars = ax.bar(range(len(keys)), values, color=["#5B8FF9"] * 10 + ["#F6BD16"]); ax.set_yscale("log"); ax.set_xticks(range(len(keys)), labels); ax.set_ylabel("完整 Reduce 时间（ms，log）"); ax.set_title("经典 GPU Reduce 优化演进（N=2^24，预注册）"); ax.grid(axis="y", which="both", alpha=.25)
    for bar, value in zip(bars, values): ax.text(bar.get_x() + bar.get_width()/2, value, f"{value:.3g}", ha="center", va="bottom", fontsize=7, rotation=90)
    fig.tight_layout(); figure2 = out / "classic_evolution_n2p24.png"; fig.savefig(figure2); plt.close(fig)
    default = [index["CUB Default", x]["median_time_ms"] for x in CORE11]
    best = [d / index["Best Single Global Tuned CUB", x]["median_time_ms"] for d, x in zip(default, CORE11)]
    v4 = [d / index["Workload-Aware Tuned CUB V4", x]["median_time_ms"] for d, x in zip(default, CORE11)]
    fig, ax = plt.subplots(figsize=(10, 6)); ax.plot(CORE11, best, marker="o", label="单一全局 Tuned CUB / CUB Default"); ax.plot(CORE11, v4, marker="o", label="工作负载感知 V4 / CUB Default")
    ax.axhline(1, color="black", linewidth=1); ax.set_xscale("log", base=2); ax.set_xlabel("输入规模 N（log2）"); ax.set_ylabel("相对 CUB Default 的加速比"); ax.set_title("CUB 研究结果：历史 B/index10 同轮 V4 比较"); ax.grid(True, alpha=.25); ax.legend(); ax.text(.02, .55, "另：B/index5 独立确认 N=1024 专用 dispatch +25.00%；\n非本图同一次 shootout，故仅作为历史证据注释。", transform=ax.transAxes, fontsize=9, bbox={"facecolor":"white","alpha":.8,"edgecolor":"#d62728"})
    fig.tight_layout(); figure3 = out / "cub_research_result.png"; fig.savefig(figure3); plt.close(fig)
    return [figure1, figure2, figure3]


def main() -> int:
    fresh = fresh_rows(); cub_rows_value, cub_provenance = cub_rows(); all_rows = fresh + cub_rows_value
    lookup = {(row["implementation"], row["N"]): row for row in all_rows}
    g9_to_default = {n: lookup[("G9", n)]["median_time_ms"] / lookup[("CUB Default", n)]["median_time_ms"] for n in CORE11}
    analysis = EXPERIMENT / "analysis"; figures = analysis / "figures"; figures.mkdir(parents=True, exist_ok=True)
    fields = list(all_rows[0])
    for name, rows in (("classic_reduce_results.csv", fresh), ("final_comparison.csv", all_rows)):
        with (analysis / name).open("w", newline="", encoding="utf-8-sig") as stream: writer = csv.DictWriter(stream, fieldnames=fields); writer.writeheader(); writer.writerows(rows)
    figure_paths = emit_figures(all_rows, cub_provenance, figures)
    b5 = ROOT / "results/experiments/exp_ce067c562294027c/analysis/metrics.json"; c8 = ROOT / "results/experiments/exp_23b0103ef2c7549a/analysis/metrics.json"
    b5_value, c8_value = load(b5), load(c8)
    headline = [{"metric": "N=1024 专用 exact-N dispatch", "value": b5_value["n1024_direct"]["geometric_mean_ratio"], "experiment": "B/index5", "interpretation": "独立确认的历史 workload-specific gain"},
                {"metric": "Best Single Global（历史 B/index5）", "value": b5_value["best_single_global"]["core11_gm_vs_default"], "experiment": "B/index5", "interpretation": "历史 independent aggregate evidence"},
                {"metric": "V4 / CUB Default（B/index10 同轮）", "value": cub_provenance["v4_vs_default_gm"], "experiment": "B/index10", "interpretation": "latest/final same-run V4 aggregate"},
                {"metric": "V4 N=2^28 Pass-Aware / Default", "value": load(ROOT / "results/experiments/exp_03fffd1eeb2d3899/analysis/metrics.json")["pass_aware"]["largest_gain_vs_default"], "experiment": "B/index10", "interpretation": "confirmed workload-specific Pass-Aware gain"},
                {"metric": "D2D aggregate streaming reference (GB/s)", "value": c8_value["empirical_memory_bandwidth_gbps"], "experiment": "C/index8", "interpretation": "empirical reference, not theoretical ceiling"}]
    metrics = {"stage": "F_final_validation/index1", "status": "PASS", "research_exploration_closed": True, "core11": list(CORE11), "classic_gpu_implementations_requested": 10, "classic_gpu_implementations_completed": 10, "classic_gpu_correctness_passed": 10, "cpu_serial_completed": True, "fresh_classic_gpu_benchmarks_run": 110, "classic_protocol": {"rounds": 3, "cold_no_batch_samples_per_round": 20, "cpu_timed_repetitions": 20}, "cub_benchmarks_rerun": 0, "cub_policy_search_runs": 0, "cub_new_binaries_built": 0, "ncu_runs": 0, "external_sota_runs": 0, "specialized_runs": 0, "representative_history_N": 16777216, "g9_to_cub_default_time_ratio": {str(n): g9_to_default[n] for n in CORE11}, "g9_vs_cub_comparison_limitation": "F/index1 fresh CUDA-event and B/index10 historical NVBench data use compatible Primary FP32 SUM V1 semantics but are not a same-run direct comparator; ratios are presentation references, not a new CUB displacement claim.", "cub_historical_sources": [cub_provenance, {"experiment": "exp_ce067c562294027c", "metrics_path": rel(b5), "metrics_sha256": sha(b5)}, {"experiment": "exp_23b0103ef2c7549a", "metrics_path": rel(c8), "metrics_sha256": sha(c8)}], "headline_historical_evidence": headline, "figures": [rel(p) for p in figure_paths], "tables": [rel(analysis / "classic_reduce_results.csv"), rel(analysis / "final_comparison.csv")], "recommended_next_action": "PRESENTATION_AND_REPORT_AUTHORING", "integrity": "Fresh classic CUDA-event measurements, historical canonical CUB NVBench records, and derived presentation metrics remain distinct."}
    write(analysis / "metrics.json", metrics); write(analysis / "headline_evidence.json", headline)
    HANDOFF.mkdir(parents=True, exist_ok=True)
    for item in (analysis / "classic_reduce_results.csv", analysis / "final_comparison.csv", analysis / "metrics.json") + tuple(figure_paths):
        shutil.copy2(item, HANDOFF / item.name)
    summary = f"""# F_final_validation/index1 — 最终经典基线与结果整合

## Status

`PASS`。研究探索阶段、CUB policy search 与 Stage C 已关闭；F/index1 完成了经典 Reduce 基线重建和最终证据整合。CUB benchmark rerun、CUB 新 binary、CUB search、NCU、External SOTA、Specialized 均为 `0`。

## 直接回答

1. C0 与 G0–G9 均已复现；10 个 GPU 版本均在 Core-11 通过 FP32 SUM V1 correctness。
2. 经典演进真实保留了 Ada 上的非单调表现；结果不被人为修成“漂亮阶梯”。G0 全局内存树、共享内存序列、IPT、Warp Shuffle、向量化手写版本共同展示了历史优化脉络。
3. G9 是本轮固定配置的 modern manual teaching implementation。按表中中位时间，它在 `N=2^28` 的时间比是 `G9/CUB Default={g9_to_default[268435456]:.6f}`；Core-11 各点比值为 `{min(g9_to_default.values()):.6f}–{max(g9_to_default.values()):.6f}`。这是 fresh CUDA-event 与 historical NVBench 的跨 experiment presentation reference（并非 same-run direct comparator），不被包装为 CUB displacement 或新的 specialized research result。
4. CUB Default、Best Single 与 Workload-Aware V4 均来自 B/index10 formal frozen-V4 的 9-round historical canonical evidence，而非本轮重跑。B/index5 的 N=1024 exact dispatch `+25.00%` 作为独立历史峰值保留，未混同为 B/index10 same-run 数字。
5. B/index10 latest same-run V4 / Default GM 是 `{cub_provenance['v4_vs_default_gm']:.9f}x`；B/index5 独立 Best Single / Default GM 是 `{b5_value['best_single_global']['core11_gm_vs_default']:.9f}x`；C/index8 D2D aggregate streaming empirical reference 是 `{c8_value['empirical_memory_bandwidth_gbps']:.6f} GB/s`，不是 theoretical ceiling。
6. 最适合答辩主 PPT 的图：`runtime_scaling.png`、`classic_evolution_n2p24.png`、`cub_research_result.png`（均使用中文坐标与标题）。

## 数据边界

- Fresh F/index1：C0/G0–G9，GPU 为每 state `3×20` cold/no_batch CUDA-event samples；CPU 为 host-resident educational reference，不进入 GPU fair-comparison GM。
- Historical CUB：B/index10 的 raw/final_shootout_v2_frozen_v4；B/index5 与 C/index8 的 headline/calibration 由脚本读取并保留 SHA-256 provenance。
- 图表和 speedup 均为派生展示字段；raw records 继续 append-only 位于 canonical `results/experiments/`。
"""
    (HANDOFF / "summary.md").write_text(summary, encoding="utf-8")
    print(json.dumps({"status": "PASS", "handoff": rel(HANDOFF), "figures": [p.name for p in figure_paths]}, ensure_ascii=False)); return 0


if __name__ == "__main__": raise SystemExit(main())
