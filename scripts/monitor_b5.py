"""Ctrl+C-safe 30-second progress monitor for B_strong_cub/index5."""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    root = args.project_root.resolve()
    print("Monitoring B/index5 every 30 s; press Ctrl+C to stop.", flush=True)
    try:
        while True:
            candidates = sorted((root / "results/experiments").glob("exp_*/progress.json"), key=lambda p: p.stat().st_mtime)
            handoff = root / "experiments/B_strong_cub/index5/result/metrics.json"
            if handoff.exists():
                status = json.loads(handoff.read_text(encoding="utf-8")).get("status")
                print(f"B/index5 finished: status={status}", flush=True)
                return 0
            if candidates:
                row = json.loads(candidates[-1].read_text(encoding="utf-8"))
                print(f"phase={row.get('phase')} progress={row.get('completed')}/{row.get('target')} ({row.get('percent')}%)", flush=True)
            else:
                print("waiting for runner to create progress.json", flush=True)
            time.sleep(30)
    except KeyboardInterrupt:
        print("monitor stopped; experiment process was not interrupted", flush=True)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
