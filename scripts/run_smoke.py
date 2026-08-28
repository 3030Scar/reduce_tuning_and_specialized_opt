from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--build-dir", type=Path, required=True)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--sizes", nargs="+", type=int, default=[4096, 65536, 1048576])
    args = parser.parse_args()
    suffix = ".exe" if sys.platform == "win32" else ""
    command = [
        sys.executable, "-m", "runner.reduce_harness.cli", "smoke",
        "--project-root", str(args.project_root),
        "--benchmark", str(args.build_dir / f"reduce_project_bench{suffix}"),
        "--correctness", str(args.build_dir / f"reduce_correctness_probe{suffix}"),
        "--workload-config", str(args.project_root / "configs" / "workloads" / "core_v1.yaml"),
        "--output-root", str(args.project_root / "results"),
        "--sizes", *[str(size) for size in args.sizes],
    ]
    return subprocess.run(command, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
