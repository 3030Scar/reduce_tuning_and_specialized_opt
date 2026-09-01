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

NUMERIC_FIELDS = {
    "temperature.gpu": "C",
    "clocks.current.sm": "MHz",
    "clocks.current.memory": "MHz",
    "power.draw": "W",
}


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
        values = {key: value.strip() for key, value in zip(FIELDS, row, strict=False)}
        fields: dict[str, dict[str, Any]] = {}
        for key in FIELDS:
            raw_value = values.get(key, "")
            if not raw_value or raw_value.upper() in {"N/A", "NA", "[N/A]", "NOT SUPPORTED"}:
                fields[key] = {"status": "UNAVAILABLE", "raw": raw_value}
                continue
            if key in NUMERIC_FIELDS:
                try:
                    fields[key] = {
                        "status": "READABLE",
                        "value": float(raw_value),
                        "unit": NUMERIC_FIELDS[key],
                        "raw": raw_value,
                    }
                except ValueError:
                    fields[key] = {"status": "UNAVAILABLE", "raw": raw_value}
            else:
                fields[key] = {"status": "READABLE", "value": raw_value, "raw": raw_value}
        snapshot["values"] = values
        snapshot["fields"] = fields
        snapshot["status"] = "READABLE"
    else:
        snapshot["status"] = "UNAVAILABLE"
        snapshot["stdout"] = result.stdout.strip()
    return snapshot


def telemetry_value(snapshot: dict[str, Any], field: str) -> Any | None:
    entry = snapshot.get("fields", {}).get(field, {})
    if entry.get("status") == "READABLE":
        return entry.get("value")
    raw = snapshot.get("values", {}).get(field)
    if raw is None:
        return None
    if field in NUMERIC_FIELDS:
        try:
            return float(raw)
        except (TypeError, ValueError):
            return None
    return raw
