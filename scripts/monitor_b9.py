"""Ctrl+C-safe 30-second monitor for B/index9; never stops the runner."""
from __future__ import annotations

import json
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    candidates = sorted((ROOT / "results" / "experiments").glob("exp_*"), key=lambda p: p.stat().st_mtime, reverse=True)
    target = next((path for path in candidates if (path / "manifest.json").exists() and json.loads((path / "manifest.json").read_text(encoding="utf-8")).get("stage") == "B_strong_cub/index9"), None)
    if target is None:
        print("B/index9 experiment not created yet."); return 1
    print(f"Monitoring {target.relative_to(ROOT)} every 30 s; Ctrl+C exits monitor only.")
    try:
        while True:
            progress = target / "state" / "progress.json"; metrics = target / "analysis" / "metrics.json"
            if progress.exists():
                row = json.loads(progress.read_text(encoding="utf-8")); completed, total = row.get("completed", 0), row.get("total", 0)
                percent = (100.0 * completed / total) if total else 0.0
                print(f"{time.strftime('%H:%M:%S')} phase={row.get('phase')} {completed}/{total} ({percent:.1f}%) {row.get('note','')}")
            else:
                print(f"{time.strftime('%H:%M:%S')} waiting for progress record")
            if metrics.exists():
                status = json.loads(metrics.read_text(encoding="utf-8")).get("status", "PARTIAL")
                if status.startswith("CONTROLLED_"):
                    print(f"completed: {status}"); return 0
            time.sleep(30)
    except KeyboardInterrupt:
        print("monitor stopped; experiment process is unchanged.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
