from __future__ import annotations

import subprocess
from pathlib import Path


def main() -> int:
    cccl = Path(__file__).resolve().parents[1] / "third_party" / "cccl"
    result = subprocess.run(
        ["git", "-C", str(cccl), "status", "--porcelain"],
        capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        print(result.stderr.strip())
        return result.returncode
    if result.stdout.strip():
        print("third_party/cccl is DIRTY")
        print(result.stdout, end="")
        return 1
    print("third_party/cccl is clean")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
