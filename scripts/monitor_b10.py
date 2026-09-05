"""Ctrl+C-safe, 30-second B/index10 progress monitor with global progress."""
from __future__ import annotations
import json, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _plan(exp: Path) -> dict[str, int]:
    """Read frozen manifests so the global percentage follows actual B10 scope."""
    pools = json.loads((exp / "component_pools.json").read_text(encoding="utf-8"))
    multi_n = sum(x["applicability"] == "MULTI_PLUS_SINGLE" for x in pools["per_n"].values())
    # Coordinate waves use 24 candidates per applicable/exact N.  Interaction
    # is Top-4 x Top-4 for multi paths and Top-4 single refinements otherwise.
    return {
        "wave1_multi": multi_n * 24,
        "wave2_single": len(pools["per_n"]) * 24,
        "interaction": multi_n * 16 + (len(pools["per_n"]) - multi_n) * 4,
        "final_selection": len(pools["per_n"]) * 9,
        "final_shootout": len(pools["per_n"]) * 9,
    }


def _global_progress(exp: Path, current: dict[str, object], plan: dict[str, int]) -> tuple[int, int]:
    completed = 0
    for phase, total in plan.items():
        records = list((exp / "raw" / phase).glob("**/segment_record.json"))
        if phase in {"final_selection", "final_shootout"}:
            raw_phase = "final_shootout_v2_frozen_v4" if phase == "final_shootout" else phase
            records = list((exp / "raw" / raw_phase).glob("**/round_record.json"))
        successful = sum(json.loads(p.read_text(encoding="utf-8")).get("status") == "SUCCESS" for p in records)
        current_phase = str(current.get("phase", ""))
        # A build count is a count of unique binaries, whereas this bar is a
        # count of benchmarked pair/workload units.  Never substitute one for
        # the other: doing so makes the bar appear to regress at build->measure.
        normalized_current = "final_shootout" if current_phase.startswith("final_shootout_v2") else current_phase
        if normalized_current == phase:
            successful = max(successful, int(current.get("completed", 0)))
        completed += min(total, successful * (8 if phase in {"wave1_multi", "wave2_single", "interaction"} else 11))
    return completed, sum(plan.values())
def main() -> None:
    # Find the protocol manifest instead of trusting stale handoff files.
    matches = [p.parent for p in (ROOT / "results/experiments").glob("*/manifest.json") if json.loads(p.read_text(encoding="utf-8")).get("protocol") == "per_n_pass_aware_final_v1"]
    if not matches: print("B10 has not created its canonical manifest yet."); return
    exp = matches[0]
    plan = _plan(exp)
    try:
        while True:
            p = exp / "state/progress.json"
            if p.exists():
                row = json.loads(p.read_text(encoding="utf-8")); done, total = row.get("completed", 0), row.get("total", 0)
                global_done, global_total = _global_progress(exp, row, plan)
                phase = str(row.get("phase", ""))
                build = ""
                if phase.endswith("_build"):
                    build = f" | build: {done}/{total} ({100*row.get('fraction',0):.1f}%)"
                print(f"phase: {phase} {done}/{total} ({100*row.get('fraction',0):.1f}%){build} | global measured: {global_done}/{global_total} ({100*global_done/global_total:.1f}%) | planned pairs: W1={plan['wave1_multi']}, W2={plan['wave2_single']}, interaction={plan['interaction']} {row.get('note','')}")
            else: print("B10 initialized; waiting for first progress record.")
            time.sleep(30)
    except KeyboardInterrupt: print("Monitor stopped; B10 runner was not interrupted.")
if __name__ == "__main__": main()
