"""Launch B_strong_cub/index6 from a VS x64-capable Python environment."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from runner.reduce_harness.b6 import main

if __name__ == "__main__":
    raise SystemExit(main())
