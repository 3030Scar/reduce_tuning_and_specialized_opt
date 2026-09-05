"""Final F/index3 exact-N selector artifact.

The map is data-driven by the frozen JSON emitted by ``f3.py``.  Unknown N
always resolves to CUB Default and no performance measurement is performed.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def select(n: int, config_path: Path) -> dict[str, Any]:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    entry = config["known_core_n"].get(str(n))
    if entry is not None:
        return dict(entry)
    return {
        "backend": "GPU",
        "implementation": "CUB Default",
        "input_residency": "device",
        "fallback": True,
        "reason": "unknown_or_unconfirmed_N",
    }
