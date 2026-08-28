from __future__ import annotations

import csv
import io
import subprocess
from datetime import datetime, timezone
from typing import Any


FIELDS = [
    "name",
    "temperature.gpu",
    "clocks.current.sm",
    "clocks.current.memory",
    "power.draw",
    "pstate",
    "clocks_throttle_reasons.active",
]


def capture_telemetry() -> dict[str, Any]:
    command = [
        "nvidia-smi",
        f"--query-gpu={','.join(FIELDS)}",
        "--format=csv,noheader,nounits",
    ]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    snapshot: dict[str, Any] = {
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "command": command,
        "returncode": result.returncode,
        "stderr": result.stderr.strip(),
    }
    if result.returncode == 0 and result.stdout.strip():
        row = next(csv.reader(io.StringIO(result.stdout.strip())))
        snapshot["values"] = {
            key: value.strip() for key, value in zip(FIELDS, row, strict=False)
        }
        snapshot["status"] = "READABLE"
    else:
        snapshot["status"] = "UNAVAILABLE"
        snapshot["stdout"] = result.stdout.strip()
    return snapshot
