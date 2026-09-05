"""Show C/index8 global progress every 30 seconds; Ctrl+C stops only this monitor."""
from __future__ import annotations

import json
import time
from pathlib import Path


PROGRESS = Path("results/experiments/exp_23b0103ef2c7549a/state/progress.json")


def main() -> int:
    try:
        while True:
            if PROGRESS.exists():
                payload = json.loads(PROGRESS.read_text(encoding="utf-8"))
                print(f"[{payload.get('updated_utc')}] {payload.get('phase')}: {payload.get('completed')}/{payload.get('total')} "
                      f"({payload.get('global_progress_percent')}%) — {payload.get('detail')}", flush=True)
                if payload.get("terminal"):
                    return 0
            else:
                print("Waiting for C/index8 progress.json...", flush=True)
            time.sleep(30)
    except KeyboardInterrupt:
        print("Monitor stopped; the C/index8 runner was not interrupted.", flush=True)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
