"""Dependencies are managed by Git submodule + pinned CMake CPM declarations.

This script intentionally does not update them automatically.
"""

from pathlib import Path
import subprocess


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    return subprocess.run(
        ["git", "-C", str(root), "submodule", "update", "--init", "--recursive"],
        check=False,
    ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
