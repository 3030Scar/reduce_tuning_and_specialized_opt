"""Ctrl+C-safe 30-second global-progress monitor for F_final_validation/index3."""
from __future__ import annotations
import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAGE = "F_final_validation/index3"

def main() -> None:
    manifests = [path.parent for path in (ROOT / "results/experiments").glob("*/manifest.json") if json.loads(path.read_text(encoding="utf-8")).get("stage") == STAGE]
    if not manifests:
        print("F/index3 runner has not created a canonical manifest yet.")
        return
    progress = manifests[0] / "state/progress.json"
    try:
        while True:
            if not progress.exists():
                print("waiting for progress.json …")
            else:
                row = json.loads(progress.read_text(encoding="utf-8"))
                print(f"[{row.get('updated_utc')}] {row.get('phase')} | global {row.get('completed')}/{row.get('total')} ({row.get('global_percent')}%) | {row.get('note')}")
                if row.get("terminal"):
                    print("Detected terminal state; runner has ended.")
                    return
            time.sleep(30)
    except KeyboardInterrupt:
        print("Monitor stopped safely; the runner was not interrupted.")

if __name__ == "__main__":
    main()
