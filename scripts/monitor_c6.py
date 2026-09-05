"""Print C/index6 progress every 30 seconds; stop safely with Ctrl+C."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runner.reduce_harness.b1_manifest import canonical_hash

SEMANTIC = {"stage": "C_weak_regime/index6", "protocol": "final_workload_aware_residual_refresh_v1", "targets": (65536, 4194304), "rounds": [5, 9], "samples_per_state": 100, "frozen_implementations": ["CUB_Default_Direct", "Best_Single_Global_Direct", "Workload_Aware_Selector"], "no_new_policy_search": True}


def _alive() -> bool:
    command = "Get-CimInstance Win32_Process | Where-Object {($_.Name -eq 'python.exe' -or $_.Name -eq 'py.exe') -and $_.CommandLine -like '*runner.reduce_harness.c6*'} | Select-Object -ExpandProperty ProcessId"
    return bool(subprocess.run(["powershell", "-NoProfile", "-Command", command], capture_output=True, text=True, check=False).stdout.strip())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    experiment = args.project_root.resolve() / "results/experiments" / f"exp_{canonical_hash(SEMANTIC)[:16]}"
    progress, metrics = experiment / "state/progress.json", experiment / "analysis/metrics.json"
    print(f"watching {experiment}")
    while True:
        if progress.exists():
            row = json.loads(progress.read_text(encoding="utf-8")); print(f"{time.strftime('%H:%M:%S')} {row.get('phase')}: {row.get('completed')}/{row.get('total')} ({row.get('fraction', 0):.1%}) {row.get('note', '')}")
        else:
            print(f"{time.strftime('%H:%M:%S')} waiting for runner progress")
        if metrics.exists():
            status = json.loads(metrics.read_text(encoding="utf-8")).get("status")
            if status in {"PRIMARY_V1_FINAL_NO_ACTIONABLE_PROFILING_TARGET", "PARTIAL/BLOCKED"} and not _alive():
                print(f"finished: {status}"); return 0 if status == "PRIMARY_V1_FINAL_NO_ACTIONABLE_PROFILING_TARGET" else 1
        time.sleep(30)


if __name__ == "__main__":
    raise SystemExit(main())
