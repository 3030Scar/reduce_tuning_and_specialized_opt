from __future__ import annotations

import json
from pathlib import Path


def load_correctness_report(path: Path) -> dict:
    report = json.loads(path.read_text(encoding="utf-8"))
    if report.get("status") not in {"PASS", "FAIL"}:
        raise ValueError(f"invalid correctness report: {path}")
    return report
