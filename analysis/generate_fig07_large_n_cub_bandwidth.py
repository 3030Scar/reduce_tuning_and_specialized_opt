"""Render Figure 07 from existing canonical C/index7 and C/index8 evidence only.

This is a presentation-data derivation script.  It never launches a benchmark,
build, policy search, profiler, or any executable from the measurement harness.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "experiments" / "G_performance_settlement" / "figures"

C7_ROOT = ROOT / "results" / "experiments" / "exp_4fc69748855ef7d9"
C7_SCALING = C7_ROOT / "analysis" / "scaling_curves.json"
C7_CEILING = C7_ROOT / "analysis" / "bandwidth_ceiling.json"
C8_ROOT = ROOT / "results" / "experiments" / "exp_23b0103ef2c7549a"
C8_METRICS = C8_ROOT / "analysis" / "metrics.json"
C8_RAW = C8_ROOT / "raw" / "measurements"

STEM = "fig07_large_n_cub_bandwidth_and_streaming_reference"
CUB_CSV = OUT / "fig07_cub_bandwidth_data.csv"
D2D_CSV = OUT / "fig07_d2d_bandwidth_samples.csv"
PNG = OUT / f"{STEM}.png"
PDF = OUT / f"{STEM}.pdf"
MARKDOWN = OUT / f"{STEM}.md"


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def logical_gbps(logical_bytes: int, seconds: float) -> float:
    return logical_bytes / seconds / 1e9


def d2d_aggregate_gbps(payload_bytes: int, milliseconds: float) -> float:
    # Each payload byte incurs one device-memory read and one write.
    return 2.0 * payload_bytes / (milliseconds / 1e3) / 1e9


def format_power_of_two(value: int) -> str:
    exponent = int(round(math.log2(value)))
    return rf"$2^{{{exponent}}}$"


def write_csvs(curves: dict, d2d_records: list[dict], source_hashes: dict[str, str]) -> None:
    with CUB_CSV.open("w", newline="", encoding="utf-8") as handle:
        fields = [
            "policy_id",
            "N",
            "logical_bytes",
            "median_gpu_time_s",
            "logical_throughput_gbps",
            "round_1_median_gpu_time_s",
            "round_2_median_gpu_time_s",
            "round_3_median_gpu_time_s",
            "round_1_logical_throughput_gbps",
            "round_2_logical_throughput_gbps",
            "round_3_logical_throughput_gbps",
            "round_min_logical_throughput_gbps",
            "round_max_logical_throughput_gbps",
            "source_scaling_curves_sha256",
        ]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for policy, points in curves.items():
            for point in points:
                round_times = point["raw_round_median_gpu_time_s"]
                round_bandwidths = [logical_gbps(point["logical_bytes"], time) for time in round_times]
                writer.writerow(
                    {
                        "policy_id": policy,
                        "N": point["N"],
                        "logical_bytes": point["logical_bytes"],
                        "median_gpu_time_s": f"{point['median_gpu_time_s']:.17g}",
                        "logical_throughput_gbps": f"{point['logical_bandwidth_gbps']:.12f}",
                        "round_1_median_gpu_time_s": f"{round_times[0]:.17g}",
                        "round_2_median_gpu_time_s": f"{round_times[1]:.17g}",
                        "round_3_median_gpu_time_s": f"{round_times[2]:.17g}",
                        "round_1_logical_throughput_gbps": f"{round_bandwidths[0]:.12f}",
                        "round_2_logical_throughput_gbps": f"{round_bandwidths[1]:.12f}",
                        "round_3_logical_throughput_gbps": f"{round_bandwidths[2]:.12f}",
                        "round_min_logical_throughput_gbps": f"{min(round_bandwidths):.12f}",
                        "round_max_logical_throughput_gbps": f"{max(round_bandwidths):.12f}",
                        "source_scaling_curves_sha256": source_hashes["scaling_curves"],
                    }
                )

    with D2D_CSV.open("w", newline="", encoding="utf-8") as handle:
        fields = [
            "buffer_size_mib",
            "payload_bytes",
            "sample_index",
            "elapsed_gpu_time_ms",
            "aggregate_read_plus_write_traffic_gbps",
            "timed_region",
            "warmup_repetitions",
            "timed_repetitions",
            "source_measurement_sha256",
        ]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for record in d2d_records:
            writer.writerow(record)


def render_figure(
    curves: dict,
    ceiling: dict,
    d2d_by_size: dict[int, dict],
    empirical_reference: float,
    large_n_median: float,
    n2p28_bandwidth: float,
) -> None:
    plt.rcParams.update(
        {
            "figure.dpi": 180,
            "savefig.dpi": 240,
            "font.family": "sans-serif",
            "font.sans-serif": ["Microsoft YaHei", "Arial", "DejaVu Sans"],
            "axes.unicode_minus": False,
            "axes.titleweight": "bold",
            "axes.labelweight": "bold",
            "axes.edgecolor": "#273142",
            "axes.linewidth": 1.2,
        }
    )

    fig, ax = plt.subplots(figsize=(14.5, 8.5), facecolor="white")
    fig.subplots_adjust(left=0.085, right=0.975, top=0.88, bottom=0.19)
    ax.set_facecolor("white")

    ns = np.array([point["N"] for point in curves["CUB_Default"]], dtype=float)
    default = curves["CUB_Default"]
    default_values = np.array([point["logical_bandwidth_gbps"] for point in default])
    default_round_values = np.array(
        [
            [logical_gbps(point["logical_bytes"], time) for time in point["raw_round_median_gpu_time_s"]]
            for point in default
        ]
    )

    # Highlight the requested large-N region without changing either axis scale.
    ax.axvspan(2**24, ns.max() * 1.06, color="#e9f4ea", alpha=0.9, zorder=0)
    ax.text(
        2**24 * 1.05,
        84,
        "大规模 / 流式主导区间\n$N \\geq 2^{24}$",
        color="#396340",
        fontsize=9.8,
        fontweight="bold",
        va="bottom",
        zorder=2,
    )

    # The six non-default policies are intentionally quiet; they are observed
    # curves, not an interpolated envelope.
    other_label_used = False
    for policy, points in curves.items():
        if policy == "CUB_Default":
            continue
        values = [point["logical_bandwidth_gbps"] for point in points]
        ax.plot(
            ns,
            values,
            color="#8a99a8",
            linewidth=1.25,
            marker="o",
            markersize=2.8,
            alpha=0.72,
            zorder=3,
            label="其余 6 条已观测 CUB 策略" if not other_label_used else "_nolegend_",
        )
        other_label_used = True

    ax.fill_between(
        ns,
        default_round_values.min(axis=1),
        default_round_values.max(axis=1),
        color="#1f5aa6",
        alpha=0.14,
        zorder=4,
        label="CUB 默认策略三轮范围",
    )
    ax.plot(
        ns,
        default_values,
        color="#0b4f9c",
        linewidth=3.5,
        marker="o",
        markersize=5.2,
        markerfacecolor="white",
        markeredgewidth=1.6,
        zorder=6,
        label="CUB 默认策略逻辑吞吐",
    )

    per_size = {size: d2d_by_size[size]["aggregate_read_plus_write_traffic_gbps"] for size in (256, 512)}
    ax.axhline(per_size[256], color="#cd6b2c", linewidth=1.05, linestyle=(0, (2, 3)), zorder=1)
    ax.axhline(per_size[512], color="#cd6b2c", linewidth=1.05, linestyle=(0, (2, 3)), zorder=1)
    ax.axhline(
        empirical_reference,
        color="#bd4a1a",
        linewidth=2.25,
        linestyle=(0, (7, 3)),
        zorder=2,
        label="实测 D2D 流式参考（读+写总流量）",
    )
    ax.annotate(
        f"实测 D2D 参考 = {empirical_reference:.3f} GB/s\n"
        f"256 MiB：{per_size[256]:.3f}；512 MiB：{per_size[512]:.3f}",
        xy=(2**25, empirical_reference),
        xytext=(2**18.0, 274),
        fontsize=11,
        color="#8b3b16",
        fontweight="bold",
        arrowprops={"arrowstyle": "-", "color": "#bd4a1a", "lw": 1.2},
        bbox={"boxstyle": "round,pad=0.34", "facecolor": "#fff7f2", "edgecolor": "#e8b392", "alpha": 0.96},
        zorder=9,
    )

    ax.annotate(
        f"CUB 默认策略大规模中位数\n{large_n_median:.3f} GB/s ($N \\geq 2^{{24}}$)",
        xy=(2**27, 239),
        xytext=(2**25.1, 112),
        fontsize=11.5,
        color="#073f7f",
        fontweight="bold",
        arrowprops={"arrowstyle": "->", "color": "#0b4f9c", "lw": 1.35},
        bbox={"boxstyle": "round,pad=0.34", "facecolor": "#f4f8fd", "edgecolor": "#9dbadd", "alpha": 0.97},
        zorder=9,
    )
    ax.annotate(
        f"$N=2^{{28}}$: {n2p28_bandwidth:.3f} GB/s\n"
        f"{n2p28_bandwidth / empirical_reference:.3f}$x D2D 参考*",
        xy=(2**28, n2p28_bandwidth),
        xytext=(2**23.1, 304),
        fontsize=11,
        color="#073f7f",
        fontweight="bold",
        arrowprops={"arrowstyle": "->", "color": "#0b4f9c", "lw": 1.35},
        bbox={"boxstyle": "round,pad=0.34", "facecolor": "#f4f8fd", "edgecolor": "#9dbadd", "alpha": 0.97},
        zorder=9,
    )

    ax.set_xscale("log", base=2)
    ticks = [2**power for power in range(8, 29, 4)]
    ax.set_xticks(ticks, [format_power_of_two(value) for value in ticks])
    ax.set_xlim(2**7.7, 2**28.55)
    ax.set_ylim(0, 335)
    ax.set_xlabel("输入规模 $N$（log$_2$ 轴）", fontsize=14, labelpad=9)
    ax.set_ylabel("吞吐量 (GB/s)", fontsize=14, labelpad=9)
    ax.set_title(
        "大规模 CUB 吞吐与实测显存流式参考",
        fontsize=18,
        pad=16,
    )
    ax.grid(axis="y", color="#cfd6df", linewidth=0.8, alpha=0.72)
    ax.tick_params(axis="both", labelsize=11.5, width=1.1)

    # Inset contains every one of the two times 25 true timed D2D samples.
    inset = ax.inset_axes([0.055, 0.49, 0.34, 0.32])
    inset.set_facecolor("#fbfcfe")
    palette = {256: "#dd7b2a", 512: "#8e4f9d"}
    for index, size in enumerate((256, 512), start=1):
        samples = d2d_by_size[size]["samples_gbps"]
        jitter = np.linspace(-0.135, 0.135, len(samples))
        inset.scatter(
            np.full(len(samples), index) + jitter,
            samples,
            s=25,
            color=palette[size],
            alpha=0.80,
            linewidth=0.25,
            edgecolor="white",
            zorder=3,
        )
        median = d2d_by_size[size]["aggregate_read_plus_write_traffic_gbps"]
        inset.hlines(median, index - 0.19, index + 0.19, colors="#202936", linewidth=2.6, zorder=4)
        inset.text(index, median + 1.9, f"中位数 {median:.3f}", ha="center", fontsize=8.1, fontweight="bold")
    inset.set_xlim(0.55, 2.45)
    inset.set_ylim(205, 229)
    inset.set_xticks([1, 2], ["256 MiB", "512 MiB"])
    inset.set_ylabel("读+写总流量\n(GB/s)", fontsize=8.5, fontweight="bold")
    inset.set_title("CUDA D2D 计时样本（25 + 25）", fontsize=10, fontweight="bold", pad=5)
    inset.grid(axis="y", alpha=0.28, linewidth=0.65)
    inset.tick_params(axis="both", labelsize=8)
    for spine in inset.spines.values():
        spine.set_linewidth(0.9)

    legend = ax.legend(
        loc="lower right",
        fontsize=10.1,
        frameon=True,
        framealpha=0.96,
        facecolor="white",
        edgecolor="#b6c0cc",
        borderpad=0.65,
    )
    legend.set_zorder(10)
    fig.text(
        0.085,
        0.072,
        "CUB 曲线：逻辑输入字节 ÷ 归约 GPU 计时（同一 C/index7 扩展性审计）。  "
        "D2D：显存读+写总流量 ÷ CUDA Event 计时（C/index8）。\n"
        "*1.121× 比值采用不同字节统计口径，仅用于比较实际性能量级，不代表理论显存带宽上限。",
        ha="left",
        va="top",
        fontsize=10.4,
        color="#3f4a59",
    )
    fig.savefig(PNG, facecolor="white", bbox_inches="tight")
    fig.savefig(PDF, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def write_markdown(
    curves: dict,
    ceiling: dict,
    metrics: dict,
    d2d_by_size: dict[int, dict],
    source_hashes: dict[str, str],
) -> None:
    default_points = curves["CUB_Default"]
    n2p28 = next(point["logical_bandwidth_gbps"] for point in default_points if point["N"] == 2**28)
    large_n_median = ceiling["observed_streaming_ceiling_gbps"]
    empirical = metrics["empirical_memory_bandwidth_gbps"]
    content = f"""# Figure 07 — Large-N CUB Throughput and Empirical Device-Memory Streaming Reference

## Scope and provenance

This is a **presentation-only derived artifact**. It read existing canonical evidence and generated a PNG, PDF, and audit CSVs. It performed **0 GPU benchmarks, 0 CUB reruns, 0 builds, 0 policy searches, 0 NCU runs, and 0 external/specialized runs**.

| Source | Canonical artifact used | Role in the figure |
|---|---|---|
| C/index7 existing-evidence scaling audit | `results/experiments/exp_4fc69748855ef7d9/analysis/scaling_curves.json` | 7 fixed CUB policy curves, each at 26 N; 3 independent round medians per point |
| C/index7 bandwidth audit | `results/experiments/exp_4fc69748855ef7d9/analysis/bandwidth_ceiling.json` | CUB Default large-N (`N >= 2^24`) logical-throughput median |
| C/index8 D2D calibration | `results/experiments/exp_23b0103ef2c7549a/analysis/metrics.json` | Formal two-size empirical D2D reference and protocol values |
| C/index8 raw timing | `results/experiments/exp_23b0103ef2c7549a/raw/measurements/buffer_256MiB/attempt_01/measurement.json` and `buffer_512MiB/attempt_01/measurement.json` | All 50 timed CUDA-event samples shown in the inset |

## Data coverage

- CUB curves: **{len(curves)} policies × {len(default_points)} N = {len(curves) * len(default_points)} policy-by-N median points**.
- CUB Default 3-round range: **{len(default_points) * 3} round-derived points**, shown as the blue range band. Each source round is a valid 50-sample cold/no-batch state; the band is not a 150-sample raw-time distribution.
- D2D inset: **25 timed repetitions × 256 MiB + 25 timed repetitions × 512 MiB = 50 real bandwidth samples**. Each size used 5 warm-ups before the timed repetitions.

## Headline values (automatically checked against canonical evidence)

| Quantity | Value |
|---|---:|
| CUB Default large-N logical-throughput median (`N >= 2^24`) | {large_n_median:.6f} GB/s |
| CUB Default at `N = 2^28` | {n2p28:.6f} GB/s |
| D2D aggregate median, 256 MiB | {d2d_by_size[256]['aggregate_read_plus_write_traffic_gbps']:.6f} GB/s |
| D2D aggregate median, 512 MiB | {d2d_by_size[512]['aggregate_read_plus_write_traffic_gbps']:.6f} GB/s |
| Two-size empirical D2D reference | {empirical:.6f} GB/s |
| 256/512 MiB median max/min | {metrics['stability']['max_over_min']:.6f}× |
| `N=2^28` logical throughput / D2D reference | {n2p28 / empirical:.6f}× |
| D2D payload-only median (secondary; not the main reference line) | {metrics['empirical_d2d_payload_bandwidth_gbps']:.6f} GB/s |

## Metric semantic caveat

CUB curves report **logical input bytes / Reduce GPU time** from the C/index7 scaling audit. The D2D reference reports **aggregate device-memory read+write traffic / CUDA-event D2D-copy time** from C/index8. These data paths and byte-accounting semantics are not identical. Therefore, the figure supports only this bounded interpretation:

> On this RTX 4060 Laptop under the existing measurement environments, large-N CUB logical throughput has reached the same empirical device-memory streaming performance scale. This makes large additional gains from ordinary Reduce-structure changes look relatively limited in this region.

It does **not** claim a theoretical DRAM bandwidth, a hardware limit, 100% bandwidth utilization, theoretical optimality, or zero remaining optimization space. The `N=2^28` / D2D ratio is explicitly labelled as a different-byte-accounting, performance-scale comparison.

## Reproducibility hashes

| Artifact | SHA-256 |
|---|---|
| `scaling_curves.json` | `{source_hashes['scaling_curves']}` |
| `bandwidth_ceiling.json` | `{source_hashes['bandwidth_ceiling']}` |
| `C/index8 metrics.json` | `{source_hashes['d2d_metrics']}` |
| `256 MiB measurement.json` | `{source_hashes['d2d_256_raw']}` |
| `512 MiB measurement.json` | `{source_hashes['d2d_512_raw']}` |
"""
    MARKDOWN.write_text(content, encoding="utf-8")


def main() -> None:
    scaling = read_json(C7_SCALING)
    ceiling = read_json(C7_CEILING)
    metrics = read_json(C8_METRICS)
    curves = scaling["curves"]

    if scaling["policy_count"] != 7 or len(curves) != 7:
        raise ValueError("Expected exactly seven fixed CUB policies in canonical scaling_curves.json")
    if any(len(points) != 26 for points in curves.values()):
        raise ValueError("Expected 26 N points for every fixed CUB policy")
    if any(len(point["raw_round_median_gpu_time_s"]) != 3 for points in curves.values() for point in points):
        raise ValueError("Expected three independent round medians for every CUB curve point")

    source_hashes = {
        "scaling_curves": sha256(C7_SCALING),
        "bandwidth_ceiling": sha256(C7_CEILING),
        "d2d_metrics": sha256(C8_METRICS),
    }
    if source_hashes["scaling_curves"] != metrics["cub_source"]["sha256"]:
        raise ValueError("C/index8 records a different scaling_curves.json hash than the file read here")

    default_n2p28 = next(
        point["logical_bandwidth_gbps"] for point in curves["CUB_Default"] if point["N"] == 2**28
    )
    if not math.isclose(default_n2p28, metrics["cub_n2p28_logical_bandwidth_gbps"], rel_tol=0, abs_tol=1e-9):
        raise ValueError("CUB N=2^28 throughput does not match the C/index8 canonical cross-reference")
    if not math.isclose(
        ceiling["observed_streaming_ceiling_gbps"], 233.65643845739692, rel_tol=0, abs_tol=1e-9
    ):
        raise ValueError("Unexpected canonical CUB Default large-N median")

    d2d_by_size: dict[int, dict] = {}
    d2d_records: list[dict] = []
    for size in (256, 512):
        raw_path = C8_RAW / f"buffer_{size}MiB" / "attempt_01" / "measurement.json"
        raw = read_json(raw_path)
        source_hashes[f"d2d_{size}_raw"] = sha256(raw_path)
        if raw["warmup_repetitions"] != 5 or raw["timed_repetitions"] != 25:
            raise ValueError(f"Unexpected D2D repetition protocol for {size} MiB")
        sample_bandwidths = [d2d_aggregate_gbps(raw["bytes_per_copy"], value) for value in raw["elapsed_gpu_time_ms_samples"]]
        if len(sample_bandwidths) != 25:
            raise ValueError(f"Expected 25 timed D2D samples for {size} MiB")
        if not math.isclose(
            raw["aggregate_read_plus_write_traffic_gbps"],
            metrics["per_size_aggregate_read_plus_write_traffic_gbps"][(256, 512).index(size)],
            rel_tol=0,
            abs_tol=1e-9,
        ):
            raise ValueError(f"D2D aggregate median mismatch for {size} MiB")
        d2d_by_size[size] = {
            **raw,
            "samples_gbps": sample_bandwidths,
        }
        for index, (milliseconds, gbps) in enumerate(zip(raw["elapsed_gpu_time_ms_samples"], sample_bandwidths), start=1):
            d2d_records.append(
                {
                    "buffer_size_mib": size,
                    "payload_bytes": raw["bytes_per_copy"],
                    "sample_index": index,
                    "elapsed_gpu_time_ms": f"{milliseconds:.12f}",
                    "aggregate_read_plus_write_traffic_gbps": f"{gbps:.12f}",
                    "timed_region": raw["timed_region"],
                    "warmup_repetitions": raw["warmup_repetitions"],
                    "timed_repetitions": raw["timed_repetitions"],
                    "source_measurement_sha256": source_hashes[f"d2d_{size}_raw"],
                }
            )

    empirical_reference = metrics["empirical_memory_bandwidth_gbps"]
    recomputed_reference = (
        d2d_by_size[256]["aggregate_read_plus_write_traffic_gbps"]
        + d2d_by_size[512]["aggregate_read_plus_write_traffic_gbps"]
    ) / 2.0
    if not math.isclose(empirical_reference, recomputed_reference, rel_tol=0, abs_tol=1e-9):
        raise ValueError("Two-size empirical D2D reference mismatch")
    if len(d2d_records) != 50:
        raise ValueError("Expected exactly 50 D2D raw timed samples")

    OUT.mkdir(parents=True, exist_ok=True)
    write_csvs(curves, d2d_records, source_hashes)
    render_figure(
        curves,
        ceiling,
        d2d_by_size,
        empirical_reference,
        ceiling["observed_streaming_ceiling_gbps"],
        default_n2p28,
    )
    write_markdown(curves, ceiling, metrics, d2d_by_size, source_hashes)
    print(f"Wrote {PNG}")
    print(f"Wrote {PDF}")
    print(f"Wrote {CUB_CSV} (182 policy-by-N rows + header)")
    print(f"Wrote {D2D_CSV} (50 timed-sample rows + header)")
    print(f"Wrote {MARKDOWN}")


if __name__ == "__main__":
    main()

