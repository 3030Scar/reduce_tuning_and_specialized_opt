"""Run F_final_validation/index3 CPU FP32 semantic closure."""
from __future__ import annotations
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from runner.reduce_harness.f3 import main

if __name__ == "__main__":
    raise SystemExit(main())
