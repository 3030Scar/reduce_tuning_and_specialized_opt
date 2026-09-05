"""Ctrl+C-safe 30-second global-progress monitor for F/index2 / G/index1."""
from __future__ import annotations
import json, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def main() -> None:
    manifests = [p.parent for p in (ROOT / "results/experiments").glob("*/manifest.json") if json.loads(p.read_text(encoding="utf-8")).get("protocol") == "g1_cross_backend_nvbench_compatible_v1"]
    if not manifests: print("G/index1 runner has not created a canonical manifest yet."); return
    progress = manifests[0] / "state/progress.json"
    try:
        while True:
            if not progress.exists(): print("waiting for progress.json …")
            else:
                row = json.loads(progress.read_text(encoding="utf-8")); print(f"[{row.get('updated_utc')}] {row.get('phase')} | global {row.get('completed')}/{row.get('total')} ({row.get('global_percent')}%) | {row.get('note')}")
                if row.get("terminal"): print("Detected terminal state; runner has ended."); return
            time.sleep(30)
    except KeyboardInterrupt: print("Monitor stopped safely; the runner was not interrupted.")

if __name__ == "__main__": main()
