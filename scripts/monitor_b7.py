"""Print B/index7 runner progress every 30 seconds; stop with Ctrl+C."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

# Direct execution makes Python put only ``scripts/`` on sys.path.  Add the
# repository root before importing runner modules so the documented command
# works from PowerShell without requiring PYTHONPATH.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from runner.reduce_harness.b1_manifest import canonical_hash

SEMANTIC = {"stage": "B_strong_cub/index7", "protocol": "b7_selector_parity_and_map_recovery_v1", "source_experiment": "exp_b501662c9d897e1e", "parity_rounds": [3, 5], "parity_samples": 50, "final_rounds": 9, "final_samples": 100, "no_new_policy_search": True}


def runner_is_alive() -> bool:
    """Avoid reporting an old metrics.json while a newer B7 process runs."""
    command = "Get-CimInstance Win32_Process | Where-Object {($_.Name -eq 'python.exe' -or $_.Name -eq 'py.exe') -and $_.CommandLine -like '*runner.reduce_harness.b7*'} | Select-Object -ExpandProperty ProcessId"
    result = subprocess.run(["powershell", "-NoProfile", "-Command", command], capture_output=True, text=True, check=False)
    return bool(result.stdout.strip())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    args = parser.parse_args(); root = args.project_root.resolve()
    experiment = root / "results" / "experiments" / f"exp_{canonical_hash(SEMANTIC)[:16]}"
    progress = experiment / "state" / "progress.json"; metrics = experiment / "analysis" / "metrics.json"
    print(f"watching {experiment}")
    while True:
        if progress.exists():
            row = json.loads(progress.read_text(encoding="utf-8")); total = row.get("total", 0); done = row.get("completed", 0)
            print(f"{time.strftime('%H:%M:%S')} {row.get('phase')}: {done}/{total} ({row.get('fraction', 0.0):.1%}) {row.get('note','')}")
        else:
            print(f"{time.strftime('%H:%M:%S')} waiting for runner to create progress")
        if metrics.exists():
            row = json.loads(metrics.read_text(encoding="utf-8")); status = row.get("status")
            if status in {"PASS", "PARTIAL/BLOCKED"} and not runner_is_alive():
                print(f"finished: {status}; blockers={row.get('blockers', [])}")
                return 0 if status == "PASS" else 1
            if status in {"PASS", "PARTIAL/BLOCKED"}:
                print("runner still active; ignoring stale terminal metrics")
        time.sleep(30)


if __name__ == "__main__":
    raise SystemExit(main())
