from __future__ import annotations

import platform
import subprocess
from pathlib import Path
from typing import Any


def _run(command: list[str]) -> dict[str, Any]:
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        return {
            "command": command,
            "returncode": result.returncode,
            "stdout": result.stdout.strip(),
            "stderr": result.stderr.strip(),
        }
    except OSError as error:
        return {"command": command, "returncode": None, "error": str(error)}


def capture_static_environment(project_root: Path) -> dict[str, Any]:
    compiler_command = ["cl"] if platform.system() == "Windows" else ["c++", "--version"]
    gpu_query = _run(
        [
            "nvidia-smi",
            "--query-gpu=name,compute_cap,driver_version,memory.total",
            "--format=csv,noheader,nounits",
        ]
    )
    return {
        "os": {
            "system": platform.system(),
            "release": platform.release(),
            "version": platform.version(),
            "machine": platform.machine(),
        },
        "python": platform.python_version(),
        "gpu_query": gpu_query,
        "nvcc": _run(["nvcc", "--version"]),
        "cxx_compiler": _run(compiler_command),
        "cmake": _run(["cmake", "--version"]),
        "git": _run(["git", "--version"]),
        "project_git": _run(["git", "-C", str(project_root), "status", "--short", "--branch"]),
        "cccl_commit": _run(["git", "-C", str(project_root / "third_party" / "cccl"), "rev-parse", "HEAD"]),
        "cccl_dirty": _run(["git", "-C", str(project_root / "third_party" / "cccl"), "status", "--porcelain"]),
    }
