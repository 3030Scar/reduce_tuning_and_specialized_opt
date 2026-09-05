"""Exact-N resident-input backend/algorithm selector frozen by G/index1."""
from __future__ import annotations
import argparse, json
from pathlib import Path

CPU_N = {256, 1024, 4096}
V4_N = {262144}

def select(n: int) -> dict[str, object]:
    if n in CPU_N:
        return {"backend": "CPU", "implementation": "C0", "input_residency": "host", "fallback": False}
    if n in V4_N:
        return {"backend": "GPU", "implementation": "Workload-Aware Tuned CUB V4", "input_residency": "device", "fallback": False}
    return {"backend": "GPU", "implementation": "CUB Default", "input_residency": "device", "fallback": True}

def main() -> int:
    parser = argparse.ArgumentParser(); parser.add_argument("N", type=int); parser.add_argument("--json", type=Path)
    args = parser.parse_args(); value = {"N": args.N, "selection": select(args.N)}
    text = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    if args.json: args.json.parent.mkdir(parents=True, exist_ok=True); args.json.write_text(text, encoding="utf-8")
    print(text, end=""); return 0

if __name__ == "__main__": raise SystemExit(main())
