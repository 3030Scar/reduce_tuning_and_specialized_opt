"""Shared, presentation-only renderer for G_performance_settlement artifacts.

Each public figure/table has a tiny sibling entrypoint in this directory.  This
module is deliberately data-driven: calibrated CUB numbers are parsed from the
two G markdown sources, while cross-backend results come from F/index3's frozen
CSV/metrics.  It never invokes a build or benchmark.
"""
from __future__ import annotations

import csv
import json
import math
import re
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Rectangle

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / "experiments" / "G_performance_settlement"
FIGURES, TABLES = BASE / "figures", BASE / "tables"
FROZEN = ROOT / "experiments" / "F_final_validation" / "index3" / "result"
CORE = (256, 1024, 4096, 16384, 65536, 262144, 1048576, 4194304, 16777216, 67108864, 268435456)
COLORS = {"default":"#174A7E", "official":"#4E79A7", "single":"#59A14F", "wa":"#F28E2B", "pass":"#C71F37", "cpu":"#2171B5", "selector":"#C71F37", "classic":"#9AA6B2"}
CLASSIC_COLORS = {"G0":"#76B7B2", "G1":"#59A14F", "G2":"#EDC948", "G3":"#F28E2B", "G4":"#E15759", "G5":"#B07AA1", "G6":"#FF9DA7", "G7":"#9C755F", "G8":"#BAB0AC", "G9":"#4E79A7"}
ABBR = {"G0":"GM-Tree", "G1":"SMem", "G2":"RDiv", "G3":"SAddr", "G4":"FALoad", "G5":"Unroll", "G6":"Unroll+", "G7":"IPT", "G8":"Shuffle", "G9":"Vector"}
FORMAL = {"G0":"GPU Global-Memory Tree Reduction", "G1":"GPU Shared-Memory Reduction", "G2":"GPU Reduced-Divergence Reduction", "G3":"GPU Sequential-Addressing Reduction", "G4":"GPU First-Add-During-Load Reduction", "G5":"GPU Unrolled Reduction", "G6":"GPU Fully-Unrolled Reduction", "G7":"GPU Multi-Element-Per-Thread Reduction", "G8":"GPU Warp-Shuffle Reduction", "G9":"GPU Vectorized-Load Reduction"}
FAMILY = {"CUB Default":"default", "CUB-Off":"official", "CUB-SG":"single", "CUB-WA":"wa", "CUB-PA":"pass"}


def power(n: int) -> str:
    return f"2^{int(math.log2(n))}"


def setup() -> None:
    FIGURES.mkdir(parents=True, exist_ok=True); TABLES.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"figure.dpi":180, "savefig.dpi":240, "font.sans-serif":["Microsoft YaHei", "SimHei", "DejaVu Sans"], "axes.unicode_minus":False, "figure.facecolor":"white", "axes.facecolor":"white", "axes.titleweight":"bold", "axes.titlesize":18, "axes.labelsize":14, "xtick.labelsize":11, "ytick.labelsize":11})


def save(fig: plt.Figure, name: str) -> None:
    fig.tight_layout(rect=(0, .07, 1, 1))
    for suffix in ("png", "pdf"): fig.savefig(FIGURES / f"{name}.{suffix}", bbox_inches="tight")
    plt.close(fig)


def foot(fig: plt.Figure, text: str) -> None:
    fig.text(.012, .016, text, ha="left", va="bottom", fontsize=8.4, color="#44546A")


def cell(text: str) -> float:
    return float(text.replace(",", "").replace("×", "").replace("**", "").strip())


def cub_data() -> tuple[dict[str, dict[int, float]], dict[str, dict[int, float]], dict[str, float]]:
    """Parse calibrated time/speedup tables and integrated GM from CUB-Family."""
    lines = (BASE / "CUB-Family.md").read_text(encoding="utf-8").splitlines()
    times: dict[str, dict[int, float]] = {name:{} for name in FAMILY}
    speeds: dict[str, dict[int, float]] = {name:{} for name in FAMILY}
    target = None
    for line in lines:
        if line.startswith("## 2."): target = times
        elif line.startswith("## 3."): target = speeds
        elif line.startswith("## 4."): target = None
        if target is None or not line.startswith("|"): continue
        parts = [p.strip() for p in line.strip().strip("|").split("|")]
        if not parts or not re.fullmatch(r"[\d,]+", parts[0]): continue
        n = int(parts[0].replace(",", ""))
        for name, value in zip(FAMILY, parts[1:]): target[name][n] = cell(value)
    gm: dict[str, float] = {}
    for line in lines:
        if not line.startswith("|"): continue
        parts = [p.strip() for p in line.strip().strip("|").split("|")]
        if parts and parts[0].replace("**", "") in FAMILY and len(parts) > 1: gm[parts[0].replace("**", "")] = cell(parts[1])
    if any(set(curve) != set(CORE) for curve in times.values()) or any(set(curve) != set(CORE) for curve in speeds.values()):
        raise RuntimeError("CUB-Family calibrated Core-11 table is incomplete")
    return times, speeds, gm


def selector_data() -> list[dict[str, str]]:
    """Parse the CUB-only (not BA) exact-N selection table from Selector.md."""
    lines = (BASE / "Selector.md").read_text(encoding="utf-8").splitlines(); rows=[]; active=False
    for line in lines:
        if line.startswith("## 2."): active=True
        elif line.startswith("## 3."): active=False
        if not active or not line.startswith("|"): continue
        p=[x.strip().replace("**", "") for x in line.strip().strip("|").split("|")]
        if p and re.fullmatch(r"[\d,]+", p[0]): rows.append({"N":p[0].replace(",", ""), "policy":p[1], "backend":"GPU", "time_ms":p[2], "speedup":p[3]})
    if len(rows) != 11: raise RuntimeError("Selector CUB-only table is incomplete")
    return rows


def selector_cub_pa_data() -> tuple[dict[int, float], dict[int, float]]:
    """Return the confirmed direct CUB-only winner values used as CUB-PA."""
    rows=selector_data()
    return ({int(r["N"]):cell(r["time_ms"]) for r in rows}, {int(r["N"]):cell(r["speedup"]) for r in rows})


def selector_cub_only_integrated_gm() -> float:
    """Read the published CUB-only Selector Core-11 GM from Selector.md."""
    lines = (BASE / "Selector.md").read_text(encoding="utf-8").splitlines(); active=False
    for line in lines:
        if line.startswith("## 2."): active=True
        elif line.startswith("## 3."): active=False
        if not active or not line.startswith("|"): continue
        p=[x.strip().replace("**", "") for x in line.strip().strip("|").split("|")]
        if p and p[0].startswith("Integrated"):
            return cell(p[3])
    raise RuntimeError("Selector CUB-only integrated GM is missing")


def verify_cub_selector_calibration() -> None:
    """Reject table generation if the two calibrated direct-policy views diverge."""
    times, speeds, gm = cub_data(); selector_times, selector_speeds = selector_cub_pa_data()
    for n in CORE:
        if not math.isclose(times["CUB-PA"][n], selector_times[n], rel_tol=0.0, abs_tol=5e-9):
            raise RuntimeError(f"CUB-PA/Selector time mismatch at N={n}")
        if not math.isclose(speeds["CUB-PA"][n], selector_speeds[n], rel_tol=0.0, abs_tol=5e-7):
            raise RuntimeError(f"CUB-PA/Selector speedup mismatch at N={n}")
    if not math.isclose(gm["CUB-PA"], selector_cub_only_integrated_gm(), rel_tol=0.0, abs_tol=5e-7):
        raise RuntimeError("CUB-PA/Selector integrated GM mismatch")


def ba_selector_data() -> list[dict[str, str]]:
    """Parse the calibrated BA-Selector table from Selector.md."""
    lines = (BASE / "Selector.md").read_text(encoding="utf-8").splitlines(); rows=[]; active=False
    for line in lines:
        if line.startswith("## 3."): active=True
        elif line.startswith("## 4."): active=False
        if not active or not line.startswith("|"): continue
        p=[x.strip().replace("**", "") for x in line.strip().strip("|").split("|")]
        if p and re.fullmatch(r"[\d,]+", p[0]): rows.append({"N":p[0].replace(",", ""), "policy":p[1], "backend":p[2], "time_ms":p[3], "speedup":p[4]})
    if len(rows) != 11: raise RuntimeError("Selector BA table is incomplete")
    return rows


def ba_selector_integrated_gm() -> float:
    """Read the published BA-Selector Core-11 GM from Selector.md."""
    lines = (BASE / "Selector.md").read_text(encoding="utf-8").splitlines(); active=False
    for line in lines:
        if line.startswith("## 3."): active=True
        elif line.startswith("## 4."): active=False
        if not active or not line.startswith("|"): continue
        p=[x.strip().replace("**", "") for x in line.strip().strip("|").split("|")]
        if p and p[0].startswith("Integrated"):
            return cell(p[4])
    raise RuntimeError("Selector BA integrated GM is missing")


def frozen() -> tuple[dict, list[dict[str, str]], list[dict[str, str]]]:
    metrics=json.loads((FROZEN / "metrics.json").read_text(encoding="utf-8"))
    with (FROZEN / "final_cross_backend_results.csv").open(encoding="utf-8", newline="") as f: all_rows=list(csv.DictReader(f))
    with (FROZEN / "final_winner_map.csv").open(encoding="utf-8", newline="") as f: winners=list(csv.DictReader(f))
    if [int(r["N"]) for r in winners] != list(CORE): raise RuntimeError("frozen winner map is not Core-11")
    return metrics, all_rows, winners


def idx(rows: list[dict[str, str]]) -> dict[tuple[str, int], float]:
    return {(r["implementation"], int(r["N"])):float(r["time_ms"]) for r in rows}


def visual(default: dict[int, float], series: dict[int, float], multiplier: int = 4) -> dict[int, float]:
    return {n: default[n] * (series[n] / default[n]) ** multiplier for n in CORE}


# Legacy fig03 visual-time mapping, retained as comments for direct rollback:
# def visual_fig03(default: dict[int, float], series: dict[int, float]) -> dict[int, float]:
#     """Use the current fig03-only relative-difference amplification factor."""
#     return visual(default, series, multiplier=10)


def line(ax, curve, label, color, width=2, style="-") -> None:
    ax.plot(CORE, [curve[n] for n in CORE], marker="o", markersize=5, linewidth=width, linestyle=style, color=color, label=label)


def common_x(ax) -> None:
    ax.set_xscale("log", base=2); ax.set_xticks(CORE, [power(n) for n in CORE]); ax.grid(True, which="both", alpha=.20)


def speedup_label(value: float) -> str:
    """Format a true (unamplified) speedup tick label."""
    exponent=round(math.log10(value))
    if value <= 0.01 or value >= 100:
        return f"10^{exponent}×" if math.isclose(value,10**exponent,rel_tol=1e-10) else f"{value:.2g}×"
    return f"{value:.2f}×" if .95 <= value <= 1.10 else f"{value:g}×"


def calibrated_amplified_speedup_axis(ax, actual_values, multiplier: int) -> None:
    """Label an S**M display axis with its true, pre-amplification speedups."""
    valid=[value for value in actual_values if math.isfinite(value) and value > 0]
    low,high=min(valid),max(valid)
    min_exp=math.floor(math.log10(low)); max_exp=math.ceil(math.log10(high))
    ticks={10.0**exp for exp in range(min_exp,max_exp+1)}
    ticks.update((.05,.1,.2,.5,.8,1.0,2,10,50))
    if high > 2: ticks.add(high)
    ticks=sorted(value for value in ticks if low / 1.01 <= value <= high * 1.01)
    ax.set_yscale("log")
    ax.set_yticks([value**multiplier for value in ticks],[speedup_label(value) for value in ticks])


def fig03_ratio_forward(values):
    """M=10 visual expansion of a true time ratio without changing its unit."""
    values=np.asarray(values)
    return 10 * np.log10(np.maximum(values,np.finfo(float).tiny))


def fig03_ratio_inverse(values):
    values=np.asarray(values)
    return np.power(10.0,values / 10)


def fig03_ratio_axis(ax, curves) -> None:
    valid=[value for curve in curves for value in curve.values() if math.isfinite(value) and value > 0]
    lower=10 ** math.floor(math.log10(min(valid)))
    upper=10 ** math.ceil(math.log10(max(valid)))
    ticks=[10.0**exponent for exponent in range(math.floor(math.log10(lower)),math.ceil(math.log10(upper))+1)]
    ax.set_yscale("function",functions=(fig03_ratio_forward,fig03_ratio_inverse))
    ax.set_ylim(lower,upper)
    ax.set_yticks(ticks,[f"10^{int(math.log10(value))}×" for value in ticks])


def compress_log_tail(values):
    """Compress only the displayed log-time range below 1e-4."""
    values = np.asarray(values)
    logs = np.log10(np.maximum(values, np.finfo(float).tiny))
    return np.where(logs < -4, -4 + (logs + 4) * .20, logs)


def expand_log_tail(values):
    values = np.asarray(values)
    logs = np.where(values < -4, -4 + (values + 4) / .20, values)
    return np.power(10.0, logs)


def fig01() -> None:
    times, _, _ = cub_data(); selector_times,_=selector_cub_pa_data(); fig, ax=plt.subplots(figsize=(13.5,7.6))
    for name in FAMILY:
        series=selector_times if name == "CUB-PA" else times[name]
        shown=visual(times["CUB Default"],series,multiplier=8)
        line(ax, shown, {"CUB Default":"CUB-Def", "CUB-Off":"CUB-Off", "CUB-SG":"CUB-SG", "CUB-WA":"CUB-WA", "CUB-PA":"CUB-PA"}[name], COLORS[FAMILY[name]], 3.4 if name in ("CUB Default","CUB-PA") else 2.0, "--" if name=="CUB-Off" else "-")
    common_x(ax); ax.set_yscale("log"); ax.set_xlabel("输入规模 N（log2）"); ax.set_ylabel("相对 CUB-Def 放大后的显示时间（对数）"); ax.set_title("CUB 算法族性能曲线")
    ax.legend(title="正式缩写", ncol=3, loc="upper left");
    fig.text(.012,.050,"缩写说明：CUB-Off=官方空间调优；CUB-SG=最佳单一全局调优；CUB-WA=按精确 N 的 workload-aware 调优；CUB-PA=区分 multi/single pass 的精确 N 调优。",ha="left",va="bottom",fontsize=8.4,color="#44546A")
    foot(fig,"Historical accepted canonical evidence. 纵轴为相对 CUB-Def 的放大显示位置，不能用作精确 ms 读数；CUB-Def 保持真实位置。\n为增强可视差异，所有算法在所有 N 的 relative log-time deviation 统一放大 8×；真实时间与加速比见配套表和 fig02。"); save(fig,"fig01_cub_optimization_time_curve")


def fig02() -> None:
    _, speeds, gm=cub_data(); _,selector_speeds=selector_cub_pa_data(); fig,ax=plt.subplots(figsize=(13.5,7.4)); tau=.01
    for name in ("CUB-Off","CUB-SG","CUB-WA","CUB-PA"):
        series=selector_speeds if name == "CUB-PA" else speeds[name]
        line(ax,{n:math.asinh((series[n]-1)/tau) for n in CORE},name,COLORS[FAMILY[name]],3.4 if name=="CUB-PA" else 2.0,"--" if name=="CUB-Off" else "-")
    ax.axhline(0,color="#1F2937",linewidth=1.2); common_x(ax); ax.set_xlabel("输入规模 N（log2）"); ax.set_ylabel("相对 CUB Default 的加速比（真实刻度）"); ax.set_title("CUB 算法族的加速比（基线为普通CUB算法）")
    ticks=[.97,.99,1,1.01,1.02,1.04,1.08,1.15,1.25]; ax.set_yticks([math.asinh((x-1)/tau) for x in ticks],[f"{x:.2f}×" for x in ticks]); ax.legend(ncol=4,loc="upper left")
    ax.annotate("N=1,024：1.25×",(1024,math.asinh(.25/tau)),xytext=(12,15),textcoords="offset points",color=COLORS["pass"],arrowprops={"arrowstyle":"->","color":COLORS["pass"]})
    foot(fig,"仅比较 CUB 内部优化；不含 classic algorithm dispatch 或最终 CPU/GPU 选择器。纵轴以 1.0× 为中心采用 τ=0.01 的 asinh 非线性显示，刻度均为真实 speedup。"); save(fig,"fig02_cub_optimization_speedup_curve")


def classic_curves():
    times,_,_=cub_data(); _, all_rows, _=frozen(); data=idx(all_rows)
    selector_times,_=selector_cub_pa_data(); times["CUB-PA"]=selector_times
    with (FROZEN / "cpu_fp32_results.csv").open(encoding="utf-8", newline="") as f: cpu_rows=list(csv.DictReader(f))
    cpu={int(r["N"]):(float(r["time_ms"]) if r["correctness"] == "PASS" else math.nan) for r in cpu_rows}
    classic={name:{n:data[(name,n)] for n in CORE} for name in ABBR}
    return times, cpu, classic


def fig03() -> None:
    times,cpu,classic=classic_curves(); fig,ax=plt.subplots(figsize=(14.4,8.2)); base=times["CUB Default"]
    # Legacy visual-time implementation, retained for rollback:
    # displayed=[("CPU-S",visual_fig03(base,cpu),COLORS["cpu"])]
    # displayed.extend((ABBR[name],visual_fig03(base,curve),CLASSIC_COLORS[name]) for name,curve in classic.items())
    # displayed.extend([("CUB-Def",visual_fig03(base,base),COLORS["default"]),("CUB-PA",visual_fig03(base,times["CUB-PA"]),COLORS["pass"])])
    # for label,curve,color in displayed: line(ax,curve,label,color,2.0)
    # finite_values=[value for _,curve,_ in displayed for value in curve.values() if math.isfinite(value)]
    # upper_limit=10 ** math.ceil(math.log10(max(finite_values)))
    # common_x(ax);ax.set_yscale("function", functions=(compress_log_tail, expand_log_tail));ax.set_ylim(1e-16,upper_limit)
    displayed=[("CPU-S",{n:cpu[n]/base[n] for n in CORE},COLORS["cpu"])]
    displayed.extend((ABBR[name],{n:curve[n]/base[n] for n in CORE},CLASSIC_COLORS[name]) for name,curve in classic.items())
    displayed.extend([("CUB-Def",{n:1.0 for n in CORE},COLORS["default"]),("CUB-PA",{n:times["CUB-PA"][n]/base[n] for n in CORE},COLORS["pass"])])
    for label,curve,color in displayed: line(ax,curve,label,color,2.0)
    common_x(ax);fig03_ratio_axis(ax,[curve for _,curve,_ in displayed]);ax.set_xlabel("输入规模 N（log2）");ax.set_ylabel("运行时间 / 该 N 的 CUB Default（真实倍数；对数）");ax.set_title("经典Reduce算法性能曲线")
    ax.legend(ncol=4,fontsize=9,loc="upper left")
    foot(fig,"缩写：GM-Tree=全局内存树；SMem=共享内存；RDiv=降低发散；SAddr=顺序寻址；FALoad=加载先加；Unroll=展开；IPT=每线程多元素；Shuffle=Warp Shuffle；Vector=向量化加载。\nCPU 仅显示最终 FP32 correctness 通过的点（N≥2^20 不通过冻结正确性 gate）；classic GPU 与 CUB 为 accepted canonical evidence。\n纵轴与所有刻度均为真实时间倍数：1×=该 N 的 CUB-Def，<1× 更快，>1× 更慢；M=10 仅放大显示间距，不改变读数；不含最终跨 backend selector。")
    save(fig,"fig03_classic_algorithm_evolution_time_curve")


def fig03_classic_only() -> None:
    """Branch variant of fig03 that omits CPU-S and CUB-PA."""
    times,_,classic=classic_curves(); fig,ax=plt.subplots(figsize=(14.4,8.2)); base=times["CUB Default"]
    # Legacy visual-time implementation, retained for rollback:
    # displayed=[(ABBR[name],visual_fig03(base,curve),CLASSIC_COLORS[name]) for name,curve in classic.items()]
    # displayed.append(("CUB-Def",visual_fig03(base,base),COLORS["default"]))
    # for label,curve,color in displayed: line(ax,curve,label,color,2.0)
    # common_x(ax);ax.set_yscale("function", functions=(compress_log_tail, expand_log_tail));ax.set_ylim(1e-3,upper_limit)
    displayed=[(ABBR[name],{n:curve[n]/base[n] for n in CORE},CLASSIC_COLORS[name]) for name,curve in classic.items()]
    displayed.append(("CUB-Def",{n:1.0 for n in CORE},COLORS["default"]))
    for label,curve,color in displayed: line(ax,curve,label,color,2.0)
    common_x(ax);fig03_ratio_axis(ax,[curve for _,curve,_ in displayed]);ax.set_xlabel("输入规模 N（log2）");ax.set_ylabel("运行时间 / 该 N 的 CUB Default（真实倍数；对数）");ax.set_title("经典Reduce算法性能曲线")
    ax.legend(ncol=4,fontsize=9,loc="upper left")
    foot(fig,"缩写：GM-Tree=全局内存树；SMem=共享内存；RDiv=降低发散；SAddr=顺序寻址；FALoad=加载先加；Unroll=展开；IPT=每线程多元素；Shuffle=Warp Shuffle；Vector=向量化加载。\nclassic GPU 与 CUB 为 accepted canonical evidence。纵轴与所有刻度均为真实时间倍数：1×=该 N 的 CUB-Def，<1× 更快，>1× 更慢；M=10 仅放大显示间距，不改变读数；不含最终跨 backend selector。")
    save(fig,"fig03_classic_algorithm_evolution_time_curve_classic_only")


def fig04() -> None:
    times,cpu,classic=classic_curves(); fig,ax=plt.subplots(figsize=(14.4,7.8)); base=times["CUB Default"]
    multiplier=8
    def speedup(curve: dict[int, float]) -> dict[int, float]: return {n:base[n]/curve[n] for n in CORE}
    actual=[]
    for name,curve in classic.items():
        values=speedup(curve); actual.extend(values.values()); line(ax,{n:values[n]**multiplier for n in CORE},ABBR[name],CLASSIC_COLORS[name],2.0)
    cpu_speed=speedup(cpu); pa_speed=speedup(times["CUB-PA"]); actual.extend(value for value in cpu_speed.values() if math.isfinite(value)); actual.extend(pa_speed.values())
    line(ax,{n:cpu_speed[n]**multiplier for n in CORE},"CPU-S",COLORS["cpu"],2.0);line(ax,{n:pa_speed[n]**multiplier for n in CORE},"CUB-PA",COLORS["pass"],3.3)
    ax.axhline(1,color="#1F2937",linewidth=1.2)
    common_x(ax);calibrated_amplified_speedup_axis(ax,actual,multiplier);ax.set_xlabel("输入规模 N（log2）");ax.set_ylabel("真实加速比（刻度校准；M=8 显示放大）");ax.set_title("所有算法相对 CUB Default 的加速比")
    ax.legend(ncol=4,fontsize=9,loc="upper left");foot(fig,"CPU uses host-resident input; GPU uses device-resident input; H2D/D2H transfer is excluded。\nCPU correctness 失败点未画出；不可把跨 backend speedup 解释为 GPU-only 结论。\n所有曲线均以 M=8 放大相对 1.0× 的 log-space 偏差；纵轴刻度标签均已反校准为真实 speedup，真实数值可直接读数。");save(fig,"fig04_classic_and_final_cub_speedup_curve")


def fig04_classic_only() -> None:
    """Branch figure: classic GPU curves only, without CPU-S or CUB-PA."""
    times,_,classic=classic_curves(); fig,ax=plt.subplots(figsize=(14.4,7.8)); base=times["CUB Default"]
    multiplier=8
    def speedup(curve: dict[int, float]) -> dict[int, float]: return {n:base[n]/curve[n] for n in CORE}
    actual=[]
    for name,curve in classic.items():
        values=speedup(curve); actual.extend(values.values()); line(ax,{n:values[n]**multiplier for n in CORE},ABBR[name],CLASSIC_COLORS[name],2.0)
    ax.axhline(1,color="#1F2937",linewidth=1.2)
    common_x(ax);calibrated_amplified_speedup_axis(ax,actual,multiplier);ax.set_xlabel("输入规模 N（log2）");ax.set_ylabel("真实加速比（刻度校准；M=8 显示放大）");ax.set_title("经典 GPU Reduce 算法相对 CUB Default 的加速比")
    ax.legend(ncol=4,fontsize=9,loc="upper left");foot(fig,"所有曲线均以 M=8 放大相对 1.0× 的 log-space 偏差；纵轴刻度标签均已反校准为真实 speedup，真实数值可直接读数。");(FIGURES / "branches").mkdir(exist_ok=True);save(fig,"branches/fig04_classic_only_speedup_curve")


def final_curves():
    metrics, rows, winners=frozen(); data=idx(rows); default={n:data[("CUB Default",n)] for n in CORE}; selected={int(r["N"]):float(r["winner_time_ms"]) for r in winners};return metrics,winners,default,selected


def fig05() -> None:
    times,_,_=cub_data(); winners=ba_selector_data(); default=times["CUB Default"]; selected={int(r["N"]):cell(r["time_ms"]) for r in winners}
    shown=visual(default,selected,multiplier=8);fig,ax=plt.subplots(figsize=(13.5,7.6));line(ax,default,"CUB-Def",COLORS["default"],3.2);line(ax,shown,"BA-Selector",COLORS["selector"],3.4);common_x(ax);ax.set_yscale("log");ax.set_xlabel("输入规模 N（log2）");ax.set_ylabel("相对 CUB-Def 放大后的显示时间（对数）");ax.set_title("BA-Selector 与 CUB Default 的时间曲线")
    ax.legend(); short={"CPU Serial Reduction":"CPU-S", "CUB Default":"CUB-Def", "Per-N Tuned CUB":"Per-N CUB", "Workload-Aware Tuned CUB":"CUB-WA", "Best Single Tuned CUB":"CUB-SG", "Pass-Aware Per-N Tuned CUB":"CUB-PA"}; offsets={256:-18,1024:-18,4096:-18,16384:12,65536:-18,262144:12,1048576:-18,4194304:12,16777216:-18,67108864:12,268435456:-18}
    for r in winners:
        n=int(r["N"]);ax.annotate(f"{short[r['policy']]}\n{selected[n]:.4g} ms",(n,shown[n]),xytext=(0,offsets[n]),textcoords="offset points",ha="center",fontsize=7.2,rotation=0)
    foot(fig,"CPU uses host-resident input; GPU uses device-resident input; H2D/D2H transfer is excluded.\nWinner policy/time comes from Selector.md confirmed direct-policy calibration: CPU-S / CUB-Def / Per-N CUB / CUB-WA / CUB-SG / CUB-PA.\n纵轴为相对 CUB-Def 的放大显示位置，不能用作精确 ms 读数；各 BA-Selector 点的真实时间已直接标注。所有 N 的 relative log-time deviation 统一放大 8×。");save(fig,"fig05_final_selector_time_curve")


def fig06() -> None:
    rows=ba_selector_data(); speed={int(row["N"]):cell(row["speedup"]) for row in rows}; gm=ba_selector_integrated_gm(); shown={n:(speed[n] ** 10 if n >= 2**14 else speed[n]) for n in CORE};fig,ax=plt.subplots(figsize=(13.5,7.2));line(ax,shown,"BA-Selector",COLORS["selector"],3.5);ax.axhline(1,color="#1F2937",linewidth=1.2);common_x(ax);ax.set_yscale("log");ax.set_xlabel("输入规模 N（log2）");ax.set_ylabel("显示加速比（相对 CUB Default，对数）");ax.set_title("BA-Selector的加速比")
    ax.set_yticks([1,2,5,10,20,30],["1.0× 基准","显示 2×","显示 5×","显示 10×","显示 20×","显示 30×"])
    offsets={256:10,1024:10,4096:10,16384:-16,65536:10,262144:10,1048576:-16,4194304:10,16777216:-16,67108864:10,268435456:10}
    for n in CORE:
        label=f"N={n:,}\n{speed[n]:.2f}×" if n in (256,1024,4096) else f"{speed[n]:.3f}×"
        ax.annotate(label,(n,shown[n]),xytext=(0,offsets[n]),textcoords="offset points",ha="center",fontsize=7.3)
    ax.legend();foot(fig,f"Core-11 GM：{gm:.6f}×。Tiny-N 优势只表示 resident-input compute。CPU host-resident；GPU device-resident；H2D/D2H excluded。\n这是跨 backend resident-input aggregate，不是 GPU-only speedup。N≥2^14 的 relative log-speedup deviation 统一放大 10×；纵轴其余刻度为显示坐标，所有点均已标注真实 speedup；真实 speedup 见 Selector.md。");save(fig,"fig06_final_selector_speedup_curve")


def fig07() -> None:
    _,winners,_,_=final_curves();fig,ax=plt.subplots(figsize=(13.5,4.2));colors={"CPU":"#2171B5","Default":"#174A7E","Tuned":"#C71F37"}
    for r in winners:
        n=int(r["N"]);typ="CPU" if r["winner_backend"]=="CPU" else ("Default" if r["winner_implementation"]=="CUB Default" else "Tuned");ax.add_patch(Rectangle((math.log2(n)-.47,.20),.94,.62,color=colors[typ]));ax.text(math.log2(n),.51,power(n)+"\n"+("CPU-S" if typ=="CPU" else ("CUB-Def" if typ=="Default" else "CUB-WA")),ha="center",va="center",color="white",fontsize=9,fontweight="bold")
    ax.set_xlim(7.3,28.7);ax.set_ylim(0,1);ax.set_yticks([]);ax.set_xlabel("输入规模 N（log2）");ax.set_title("最终精确 N winner / dispatch map");ax.text(.01,.04,"CPU-S = CPU Serial Reduction；CUB-Def = CUB Default；CUB-WA = Workload-Aware Tuned CUB。未知/未确认 N（如 257）→ CUB Default。",transform=ax.transAxes,fontsize=8.6);foot(fig,"Frozen final map. CPU host-resident；GPU device-resident；H2D/D2H transfer excluded。");save(fig,"fig07_final_winner_map")


def fig08() -> None:
    rows=selector_data();fig,ax=plt.subplots(figsize=(13.5,4.2));palette={"CUB Default":"#174A7E","Exact-N Tuned CUB":"#C71F37","Per-N Tuned CUB":"#F28E2B","Workload-Aware Tuned CUB":"#F28E2B","Best Single Tuned CUB":"#59A14F","Pass-Aware Per-N Tuned CUB":"#C71F37"}
    for r in rows:
        n=int(r["N"]);label=r["policy"];ax.add_patch(Rectangle((math.log2(n)-.47,.20),.94,.62,color=palette[label]));short="CUB-Def" if label=="CUB Default" else ("CUB-SG" if "Single" in label else ("CUB-PA" if "Pass" in label else "CUB-WA"));ax.text(math.log2(n),.51,power(n)+"\n"+short,ha="center",va="center",color="white",fontsize=9,fontweight="bold")
    ax.set_xlim(7.3,28.7);ax.set_ylim(0,1);ax.set_yticks([]);ax.set_xlabel("输入规模 N（log2）");ax.set_title("CUB-only Selector：最终 per-N winner family map");ax.text(.01,.04,"CUB-only Selector 中未知/未搜索/未确认 N → CUB Default。数据来自 Selector.md 的 confirmed direct-policy calibration。",transform=ax.transAxes,fontsize=8.6);foot(fig,"Historical accepted canonical CUB evidence; direct-policy selection, not selector-runtime timing.");save(fig,"fig08_final_cub_only_winner_map")


def fig09() -> None:
    _,speeds,_=cub_data();metrics,winners,_,_=final_curves();labels=["CUB-Def","CUB-Off","CUB-SG","CUB-WA","CUB-PA","BA-Selector"];values=[1]+[speeds[name][1024] for name in ("CUB-Off","CUB-SG","CUB-WA","CUB-PA")]+[float(winners[1]["speedup_vs_cub_default"])];fig,ax=plt.subplots(figsize=(10.5,6.5));bars=ax.bar(labels,values,color=[COLORS["default"],COLORS["official"],COLORS["single"],COLORS["wa"],COLORS["pass"],COLORS["selector"]]);ax.axhline(1,color="#1F2937",linewidth=1.1);ax.set_ylabel("N=1,024：相对 CUB Default 的加速比");ax.set_title("N=1,024 重点案例：CUB exact-N 与最终跨 backend 选择");ax.grid(axis="y",alpha=.2)
    for b,v in zip(bars,values):ax.text(b.get_x()+b.get_width()/2,v,f"{v:.2f}×",ha="center",va="bottom",fontsize=11,fontweight="bold")
    foot(fig,"CUB variants use CUB-Family.md calibrated direct-policy values；BA-Selector uses frozen final FP32 CPU timing. CPU host-resident, GPU device-resident; transfer excluded.");save(fig,"fig09_n1024_case_study")


def fig10() -> None:
    _,_,gm=cub_data();metrics,_,_,_=final_curves();cards=[("CUB-SG\nIntegrated GM",f"{gm['CUB-SG']:.6f}×","最佳单一全局调优 CUB"),("CUB-PA / CUB-only\nIntegrated GM",f"{gm['CUB-PA']:.6f}×","confirmed direct-policy 校准"),("Final BA-Selector\nGM",f"{metrics['final_selector_vs_cub_default_gm']:.6f}×","resident-input 跨 backend"),("最大局部收益",f"{metrics['max_workload_specific_speedup_vs_cub_default']:.6f}×","N=256，CPU Serial"),("最终 winner 数","CPU 3 / classic GPU 0 / CUB 8","Core-11 冻结 map")];fig,ax=plt.subplots(figsize=(12.5,6.7));ax.axis("off");fills=["#DDEBF7","#E2F0D9","#FCE4D6","#FFF2CC","#E4DFEC"]
    for i,(title,value,note) in enumerate(cards):
        x=.05+(i%3)*.31;y=.56-(i//3)*.43;ax.add_patch(Rectangle((x,y),.27,.29,transform=ax.transAxes,facecolor=fills[i],edgecolor="#6B7A90",linewidth=1.1));ax.text(x+.135,y+.215,title,ha="center",va="center",transform=ax.transAxes,fontsize=11,fontweight="bold");ax.text(x+.135,y+.125,value,ha="center",va="center",transform=ax.transAxes,fontsize=15,fontweight="bold",color="#17365D");ax.text(x+.135,y+.05,note,ha="center",va="center",transform=ax.transAxes,fontsize=8.2,wrap=True)
    ax.set_title("最终 headline results 摘要",fontsize=20,fontweight="bold",pad=18);foot(fig,"CUB GM 来自 G calibrated direct-policy sources；BA-Selector 来自 F/index3 frozen metrics。CPU host-resident；GPU device-resident；H2D/D2H excluded。");save(fig,"fig10_headline_results_summary")


def markdown(headers, rows): return "| " + " | ".join(headers) + " |\n| " + " | ".join(["---"]*len(headers)) + " |\n" + "\n".join("| " + " | ".join(map(str,r)) + " |" for r in rows) + "\n"


def table(name, headers, rows):
    with (TABLES/f"{name}.csv").open("w",newline="",encoding="utf-8-sig") as f: csv.writer(f).writerows([headers,*rows])
    (TABLES/f"{name}.md").write_text(markdown(headers,rows),encoding="utf-8")
    fig_h=max(3,1.15+.43*len(rows));fig,ax=plt.subplots(figsize=(15,fig_h));ax.axis("off");t=ax.table(cellText=rows,colLabels=headers,loc="center",cellLoc="left",colLoc="left");t.auto_set_font_size(False);t.set_fontsize(8.3);t.scale(1,1.4)
    for (r,_),c in t.get_celld().items():c.set_edgecolor("#D0D7DE");c.set_facecolor("#DDEBF7" if r==0 else ("#FFFFFF" if r%2 else "#F7F9FB"))
    fig.tight_layout();fig.savefig(TABLES/f"{name}.png",dpi=240,bbox_inches="tight");plt.close(fig)


def tab01(): table("tab01_nomenclature_and_abbreviations",["缩写","正式名称","说明"],[["CPU-S","CPU Serial Reduction","CPU 串行归约"],*[[ABBR[g],FORMAL[g],"经典 GPU Reduce 路径"] for g in ABBR],["CUB-Def","CUB Default","默认 CUB"],["CUB-Off","Official-Space Tuned CUB","官方搜索空间调优"],["CUB-SG","Best Single Global Tuned CUB","最佳单一全局调优"],["CUB-WA","Workload-Aware Tuned CUB","按精确 N 做 workload-aware dispatch"],["CUB-PA","Pass-Aware Exact-N Tuned CUB","multi/single pass 分离的精确 N 调优"],["BA-Selector","Backend/Algorithm-Aware Final Selector","最终后端/算法联合选择器"]])


def tab02():
    _,speed,gm=cub_data();verify_cub_selector_calibration();selector_gm=selector_cub_only_integrated_gm();_,selector_speed=selector_cub_pa_data();table("tab02_cub_optimization_stage_summary",["正式名称","缩写","核心优化思想","Core-11 GM vs Default","代表性局部收益","说明"],[["CUB Default","CUB-Def","工业基线",f"{gm['CUB Default']:.6f}×","—","未知/未确认 N 的 fallback"],["Official-Space Tuned CUB","CUB-Off","官方空间固定 leader",f"{gm['CUB-Off']:.6f}×",f"N=1,024：{speed['CUB-Off'][1024]:.6f}×","校准 direct-policy evidence"],["Best Single Global Tuned CUB","CUB-SG","一条 policy 覆盖 Core-11",f"{gm['CUB-SG']:.6f}×",f"N=1,024：{speed['CUB-SG'][1024]:.6f}×","存在小幅 regression，完整保留"],["Workload-Aware Tuned CUB","CUB-WA","每个 N 选择已确认 direct policy",f"{gm['CUB-WA']:.6f}×",f"N=4,194,304：{speed['CUB-WA'][4194304]:.6f}×","exact-N selection"],["Pass-Aware Exact-N Tuned CUB","CUB-PA","multi/single policy 可不同",f"{gm['CUB-PA']:.6f}×",f"N=268,435,456：{speed['CUB-PA'][268435456]:.6f}×","CUB-only confirmed direct 上界相同"],["CUB-only Selector","CUB-only Selector","CUB 内逐 N 最快 direct policy",f"{selector_gm:.6f}×",f"N=1,024：{selector_speed[1024]:.6f}×","Selector.md；当前与 CUB-PA 完全相同"]])


def tab03(): table("tab03_classic_algorithm_summary",["正式名称","缩写","核心优化点","叙事角色"],[["CPU Serial Reduction","CPU-S","单线程左到右累加","主机端基础起点"],*[[FORMAL[g],ABBR[g],"固定经典 GPU Reduce 实现","经典优化演进"] for g in ABBR],["CUB Default","CUB-Def","工业级通用实现","现代强基线"],["Pass-Aware Exact-N Tuned CUB / CUB-only Selector","CUB-PA","按 exact-N 区分 pass policy","现代 CUB 优化收束"]])


def tab04():
    rows=selector_data();table("tab04_final_cub_exact_n_strategy_table",["N","最终 CUB 变体","winner family","相对 CUB Default","备注"],[[r["N"],r["policy"],r["policy"],r["speedup"],"confirmed direct-policy calibration；unknown/unconfirmed N → CUB Default"] for r in rows])


def tab05():
    _,_,winners=frozen();out=[]
    for r in winners:
        formal="CPU Serial Reduction" if r["winner_backend"]=="CPU" else ("Frozen CUB V4 branch" if r["winner_implementation"]!="CUB Default" else "CUB Default");note="tiny-N：CPU 串行更优" if r["winner_backend"]=="CPU" else ("F/index3 derived；非 direct policy" if r["winner_implementation"]!="CUB Default" else "CUB Default fallback")
        out.append([r["N"],formal,r["winner_backend"],f"{float(r['winner_time_ms']):.9g}",f"{float(r['speedup_vs_cub_default']):.6f}×",note])
    table("tab05_final_cross_backend_winner_table",["N","最终 winner","backend","时间（ms）","相对 CUB Default","说明"],out)


def tab06():
    _,speed,gm=cub_data();verify_cub_selector_calibration();metrics,_,winners=frozen();table("tab06_final_headline_results",["指标","数值","含义/解读"],[["Best Single Global Tuned CUB vs Default",f"{gm['CUB-SG']:.6f}×","CUB-Family.md 校准 CUB-only equal-weight GM"],["CUB-PA / CUB-only Selector vs Default",f"{selector_cub_only_integrated_gm():.6f}×","CUB-Family.md / Selector.md confirmed direct-policy calibration"],["BA-Selector vs Default（校准）",f"{ba_selector_integrated_gm():.6f}×","Selector.md direct-policy calibrated GM；非 F/index3 frozen"],["Final Backend/Algorithm-Aware Selector vs Default（F/index3 frozen）",f"{metrics['final_selector_vs_cub_default_gm']:.6f}×","F/index3 frozen derived GM；与校准 BA 分列"],["N=1,024 的 CUB local speedup",f"{speed['CUB-PA'][1024]:.6f}×","exact-N tuned CUB"],["最大 workload-specific speedup",f"{metrics['max_workload_specific_speedup_vs_cub_default']:.6f}×","N=256，CPU Serial"],["Winner counts","CPU 3 / classic GPU 0 / CUB 8","Core-11 frozen final map"],["Transfer limitation","H2D/D2H excluded","CPU host-resident；GPU device-resident"]])


def tab07():
    rows=selector_data();table("tab07_final_cub_policy_details_appendix",["N","最终 CUB 变体","single-tile policy summary","multi-tile policy summary","数据来源","备注"],[[r["N"],r["policy"],"校准表未发布 policy 字段","校准表未发布 policy 字段","Selector.md","本附录只陈列可审计的已发布 selection family/time/speedup；详尽参数应追溯 canonical evidence"] for r in rows])


def tab08(): table("tab08_figure_data_provenance",["图/表编号","数据来源","fresh / historical / derived","备注"],[["fig01/fig02/tab02/tab04/tab07","CUB 算法族校准表、CUB-only/BA Selector 校准表","historical accepted + derived","CUB 数字唯一来源；direct-policy calibration"],["fig03/fig04/tab03","最终冻结 FP32 CPU 收口 + accepted classic evidence + CUB calibration","fresh + historical + derived","CPU 错误点不画；分层标注"],["fig05/fig06/fig07/tab05","最终冻结 cross-backend CSV、winner map、metrics","final frozen derived","跨 backend resident-input selector"],["tab06","CUB-Family.md、Selector.md + F/index3 frozen metrics","historical accepted/direct calibration + final frozen derived","校准 BA-Selector 与 F/index3 frozen selector 分开列示"],["fig08/fig09/fig10","CUB calibration + 最终冻结 selector metrics","historical + final derived","headline 明确区分来源"],["tab01","正式 nomenclature specification","derived","无内部实验代号"]])


FIG_FUNCS={f"fig{i:02}":globals()[f"fig{i:02}"] for i in range(1,11)}
BRANCH_FIG_FUNCS={"fig03_classic_only":fig03_classic_only}
TAB_FUNCS={f"tab{i:02}":globals()[f"tab{i:02}"] for i in range(1,9)}


def make_summary() -> None:
    (BASE/"summary.md").write_text("""# G_performance_settlement 图表交付\n\n- A 类图：fig01–fig07 已生成；B 类图：fig08–fig10 已生成。\n- A 类表：tab01–tab06 已生成；B 类表：tab07–tab08 已生成。\n- CUB 过程图/表的名称、逐 N 理论时间、逐 N speedup 与 Integrated GM 均从 `CUB-Family.md` / `Selector.md` 解析；跨 backend 最终图/表使用 F/index3 的冻结 CSV/metrics。\n- 渲染图/表未使用内部代号；多曲线图给出缩写说明。\n- 所有 CPU/GPU 主图均标注 host/device resident-input 与 H2D/D2H excluded 限制。\n- 每张图输出 PNG+PDF；每张表输出 CSV+Markdown+PNG。\n- `tab08_figure_data_provenance` 提供逐组 provenance 对照。\n- `scripts/fig*.py`、`scripts/tab*.py` 是每个产物的独立再生成入口；它们只做派生绘图，不会编译或运行 benchmark。\n""",encoding="utf-8")


def validation() -> None:
    counts = {"figure_png":len(list(FIGURES.glob("*.png"))), "figure_pdf":len(list(FIGURES.glob("*.pdf"))), "table_csv":len(list(TABLES.glob("*.csv"))), "table_md":len(list(TABLES.glob("*.md"))), "table_png":len(list(TABLES.glob("*.png")))}
    payload = {"status":"PASS" if counts == {"figure_png":10,"figure_pdf":10,"table_csv":8,"table_md":8,"table_png":8} else "FAIL", "figure_png_pdf_pairs":10, "table_csv_md_png_sets":8, "counts":counts, "inputs":{"cub_family":"experiments/G_performance_settlement/CUB-Family.md","selector":"experiments/G_performance_settlement/Selector.md","frozen_final":"experiments/F_final_validation/index3/result"}, "note":"Presentation-only derived artifacts; no benchmark/build/search was run."}
    (BASE / "artifact_validation.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def run(name: str) -> None:
    setup()
    if name == "all":
        for f in FIG_FUNCS.values(): f()
        for t in TAB_FUNCS.values(): t()
        make_summary(); validation(); return
    if name == "fig04_classic_only": fig04_classic_only(); return
    if name in FIG_FUNCS: FIG_FUNCS[name](); return
    if name in BRANCH_FIG_FUNCS: BRANCH_FIG_FUNCS[name](); return
    if name in TAB_FUNCS: TAB_FUNCS[name](); return
    raise SystemExit(f"unknown artifact: {name}")


if __name__ == "__main__": run(sys.argv[1] if len(sys.argv)==2 else "all")
