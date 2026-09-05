"""Render the three decision-required compact G/index1 figures."""
from __future__ import annotations
import csv
from pathlib import Path
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
HANDOFF = ROOT / "experiments/F_final_validation/index2/result"

def main() -> None:
    rows = list(csv.DictReader((HANDOFF / "final_cross_backend_results.csv").open(encoding="utf-8")))
    winners = list(csv.DictReader((HANDOFF / "final_winner_map.csv").open(encoding="utf-8")))
    ns = [int(x["N"]) for x in winners]; idx = {(r["implementation"], int(r["N"])): float(r["time_ms"]) for r in rows}
    plt.rcParams.update({"figure.dpi": 160, "font.sans-serif": ["Microsoft YaHei", "DejaVu Sans"], "axes.unicode_minus": False})
    fig, ax = plt.subplots(figsize=(9, 5));
    for name, label in (("C0", "CPU C0 (host-resident)"), ("G9", "manual G9"), ("CUB Default", "CUB Default"), ("Workload-Aware Tuned CUB V4", "CUB V4")):
        ax.plot(ns, [idx[name, n] for n in ns], marker="o", label=label)
    ax.plot(ns, [float(x["winner_time_ms"]) for x in winners], marker="o", linewidth=2.5, label="Final selector")
    ax.set_xscale("log", base=2); ax.set_yscale("log"); ax.set_xlabel("N (log2)"); ax.set_ylabel("resident-input Reduce compute time (ms, log)"); ax.legend(fontsize=8); ax.grid(alpha=.25); fig.tight_layout(); fig.savefig(HANDOFF / "final_runtime_scaling.png"); plt.close(fig)
    fig, ax = plt.subplots(figsize=(9, 3.6)); colors = {"CPU":"#4e79a7", "GPU":"#f28e2b"}; ax.scatter(ns, [1]*len(ns), s=150, c=[colors[x["winner_backend"]] for x in winners]);
    for x in winners: ax.annotate(x["winner_implementation"].replace("Workload-Aware Tuned CUB V4", "CUB V4"), (int(x["N"]), 1), ha="center", va="bottom", fontsize=7, rotation=35)
    ax.set_xscale("log", base=2); ax.set_yticks([]); ax.set_xlabel("N (log2)"); ax.set_title("Final exact-N winner/backend map (CPU host-resident; GPU device-resident)"); fig.tight_layout(); fig.savefig(HANDOFF / "final_winner_map.png"); plt.close(fig)
    fig, ax = plt.subplots(figsize=(9, 4.5)); default = [idx["CUB Default", n] for n in ns]; v4 = [idx["Workload-Aware Tuned CUB V4", n] for n in ns]; selected = [float(x["winner_time_ms"]) for x in winners]
    ax.plot(ns, [a/b for a,b in zip(default,selected)], marker="o", label="Selector / CUB Default"); ax.plot(ns, [a/b for a,b in zip(v4,selected)], marker="o", label="Selector / CUB V4"); ax.axhline(1, color="black", linewidth=1); ax.set_xscale("log", base=2); ax.set_xlabel("N (log2)"); ax.set_ylabel("speedup"); ax.legend(); ax.grid(alpha=.25); fig.tight_layout(); fig.savefig(HANDOFF / "final_selector_speedup.png"); plt.close(fig)

if __name__ == "__main__": main()
