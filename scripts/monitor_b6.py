"""Ctrl+C-safe global progress monitor for B_strong_cub/index6.

It derives status from append-only canonical records rather than trusting a
stale phase marker while parallel build workers are active.
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import time
from pathlib import Path
from typing import Any


def _json(path: Path) -> dict[str, Any] | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _success_count(root: Path, pattern: str, record_name: str) -> int:
    total = 0
    for path in root.glob(pattern):
        row = _json(path / record_name)
        if row and row.get("status") == "SUCCESS":
            total += 1
    return total


def _runner_alive(experiment: Path) -> bool | None:
    pid_file = experiment / "launcher" / "pid.txt"
    if not pid_file.exists():
        return None
    try:
        pid = int(pid_file.read_text(encoding="utf-8").strip())
        command = f"exit [int](-not (Get-Process -Id {pid} -ErrorAction SilentlyContinue))"
        return subprocess.run(["powershell", "-NoProfile", "-Command", command], check=False).returncode == 0
    except (OSError, ValueError):
        return None


def snapshot(experiment: Path) -> dict[str, Any]:
    manifest = _json(experiment / "recovery_manifest.json") or {}
    unique = int(manifest.get("unique_candidate_count", 0))
    discovery_total = 3 * math.ceil(unique / 8) if unique else 0
    build_done = len(list((experiment / "raw" / "build" / "wave1_build").glob("**/command.json")))
    discovery_done = _success_count(experiment / "raw", "wave1_discovery_round_*/segment_*/*", "segment_record.json")
    final_done = _success_count(experiment / "raw", "final_selection/round_*/*", "round_record.json")
    dispatch_done = _success_count(experiment / "raw", "dispatch_validation/round_*/*", "round_record.json")
    marker = _json(experiment / "state" / "progress.json") or {}
    final_manifest = _json(experiment / "final_selection_manifest.json") or {}
    finalist_binary_total = len({entry["candidate"]["policy_id"] for entries in final_manifest.get("per_n", {}).values() for entry in entries})
    materialization_active = marker.get("phase") == "finalist_binary_materialization"
    finalist_binary_done = min(int(marker.get("completed", 0)), finalist_binary_total) if materialization_active else finalist_binary_total if final_done or dispatch_done or marker.get("phase") in {"finalist_h2h", "finalist_tie_extension", "final_selector_validation", "complete"} else 0
    workers = list((experiment / "working" / "build_workers").glob("worker_*"))
    configured = sum((worker / "build.ninja").exists() for worker in workers)
    bootstrap_ready = sum((worker / "b3_policy_bench.exe").exists() for worker in workers)
    # Reserve the four allowed tie-extension rounds until finalist analysis says
    # they are unnecessary. Thus remaining work is an explicit upper bound.
    total = 1 + unique + discovery_total + finalist_binary_total + 9 + 9
    complete = marker.get("phase") == "complete"
    completed = 1 + min(build_done, unique) + min(discovery_done, discovery_total) + finalist_binary_done + min(final_done, 9) + min(dispatch_done, 9)
    if complete:
        completed = total
    if materialization_active:
        phase = "finalist_binary_materialization"
    elif build_done < unique:
        phase = "wave1_build" if bootstrap_ready == len(workers) and workers else "worker_bootstrap"
    elif discovery_done < discovery_total:
        phase = "wave1_discovery"
    elif final_done < 5:
        phase = "finalist_h2h"
    elif dispatch_done < 9:
        phase = "final_selector_validation"
    else:
        phase = "complete" if complete else "finalization"
    return {
        "phase": phase, "complete": complete, "runner_alive": _runner_alive(experiment),
        "completed": completed, "total": total, "remaining": max(0, total - completed),
        "workers": {"configured": configured, "total": len(workers) or 2, "bootstrap_ready": bootstrap_ready},
        "build": {"completed": build_done, "total": unique},
        "discovery": {"completed": discovery_done, "total": discovery_total},
        "finalist_binary_materialization": {"completed": finalist_binary_done, "total": finalist_binary_total},
        "finalist": {"completed": final_done, "initial": 5},
        "selector": {"completed": dispatch_done, "total": 9},
    }


def _print(row: dict[str, Any]) -> None:
    print(
        f"phase={row['phase']} | global={row['completed']}/{row['total']} "
        f"({100 * row['completed'] / row['total'] if row['total'] else 0:.1f}%) | "
        f"remaining<= {row['remaining']} work units | runner="
        f"{'alive' if row['runner_alive'] else 'not-alive' if row['runner_alive'] is False else 'unknown'}",
        flush=True,
    )
    print(
        f"  workers configured {row['workers']['configured']}/{row['workers']['total']}, bootstrap-ready {row['workers']['bootstrap_ready']} | "
        f"Wave-1 build {row['build']['completed']}/{row['build']['total']} | discovery {row['discovery']['completed']}/{row['discovery']['total']} | "
        f"finalist binaries {row['finalist_binary_materialization']['completed']}/{row['finalist_binary_materialization']['total']} | "
        f"finalist {row['finalist']['completed']}/{row['finalist']['initial']} (+up to 4 tie rounds) | selector {row['selector']['completed']}/{row['selector']['total']}",
        flush=True,
    )


def main() -> int:
    parser = argparse.ArgumentParser(); parser.add_argument("--experiment", type=Path, required=True); parser.add_argument("--once", action="store_true"); args = parser.parse_args()
    print("Monitoring B/index6 global progress every 30 s; Ctrl+C stops only this monitor.", flush=True)
    try:
        while True:
            row = snapshot(args.experiment); _print(row)
            if row["complete"] or (row["runner_alive"] is False and not row["complete"]):
                return 0 if row["complete"] else 2
            if args.once:
                return 0
            time.sleep(30)
    except KeyboardInterrupt:
        print("monitor stopped; experiment process was not interrupted", flush=True)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
