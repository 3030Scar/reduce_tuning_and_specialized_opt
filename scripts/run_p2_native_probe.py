from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any


ALGORITHM = "cub.bench.reduce.sum"


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def ensure_windows_binary_alias(executable: Path) -> Path:
    """Bridge the pinned tuner's extensionless binary lookup on Windows."""
    if os.name != "nt":
        return executable
    alias = executable.with_suffix("")
    if alias.exists():
        alias.unlink()
    os.link(executable, alias)
    return alias


def patch_windows_generated_preinclude(build_dir: Path) -> bool:
    """Repair only the generated SUM target flag; never patch pinned CCCL."""
    if os.name != "nt":
        return False
    ninja = build_dir / "build.ninja"
    header = (build_dir / f"{ALGORITHM}.variant.h").as_posix()
    old = f"-include{header}"
    new = f"--pre-include {header}"
    text = ninja.read_text(encoding="utf-8")
    if new in text:
        return False
    if old not in text:
        raise RuntimeError(f"generated tuning include flag not found in {ninja}")
    ninja.write_text(text.replace(old, new, 1), encoding="utf-8")
    return True


def count_rows(connection: sqlite3.Connection, table: str) -> int:
    exists = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
    ).fetchone()
    if not exists:
        return 0
    return int(connection.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0])


def database_snapshot(path: Path, variant: str) -> dict[str, Any]:
    if not path.exists():
        return {"exists": False}
    with sqlite3.connect(path) as connection:
        build_rows = connection.execute(
            "SELECT code, elapsed FROM builds WHERE bench=? ORDER BY rowid",
            (f"{ALGORITHM}.{variant}",),
        ).fetchall()
        run_rows = connection.execute(
            "SELECT bench, code, elapsed FROM runs ORDER BY rowid"
        ).fetchall() if count_rows(connection, "runs") else []
        return {
            "exists": True,
            "size_bytes": path.stat().st_size,
            "build_count": count_rows(connection, "builds"),
            "run_count": count_rows(connection, "runs"),
            "measurement_count": count_rows(connection, ALGORITHM + ".base"),
            "variant_build_rows": [
                {"code": int(code), "elapsed_s": float(elapsed)}
                for code, elapsed in build_rows
            ],
            "run_rows": [
                {"bench": bench, "code": int(code), "elapsed_s": float(elapsed)}
                for bench, code, elapsed in run_rows
            ],
        }


def parse_rt_axis(value: str) -> tuple[str, list[str]]:
    name, values = value.split("=", 1)
    return name, [item for item in values.split(",") if item]


def execute(args: argparse.Namespace) -> int:
    root = args.project_root.resolve()
    build = args.build_dir.resolve()
    output = args.output.resolve()
    scripts = root / "third_party" / "cccl" / "benchmarks" / "scripts"
    sys.path.insert(0, str(scripts))
    os.chdir(build)

    import cccl.bench as upstream  # type: ignore[import-not-found]

    db = build / "cccl_meta_bench.db"
    before = database_snapshot(db, args.variant)
    base = upstream.BaseBench(ALGORITHM)
    base_started = time.monotonic()
    if not base.build():
        raise RuntimeError("native base target failed to build")
    base_wall = time.monotonic() - base_started
    suffix = ".exe" if os.name == "nt" else ""
    ensure_windows_binary_alias(build / "bin" / f"{ALGORITHM}.base{suffix}")
    generated_flag_patched = patch_windows_generated_preinclude(build)

    variant_point = upstream.Config().label_to_variant_point(ALGORITHM, args.variant)
    bench = upstream.Bench(ALGORITHM, variant_point, list(args.ct))
    rt_name, rt_values = parse_rt_axis(args.rt_axis)
    workload = {"base": {rt_name: rt_values}}
    estimator = upstream.MedianCenterEstimator()
    attempts = []
    for repeat in range(1, args.repeat + 1):
        compile_started = time.monotonic()
        if not bench.build():
            raise RuntimeError(f"native variant failed to build: {args.variant}")
        compile_wall = time.monotonic() - compile_started
        ensure_windows_binary_alias(build / "bin" / f"{ALGORITHM}.variant{suffix}")
        score_started = time.monotonic()
        score = bench.score(tuple(args.ct), workload, estimator, estimator)
        score_wall = time.monotonic() - score_started
        attempts.append(
            {
                "repeat": repeat,
                "compile_wall_s": compile_wall,
                "score_wall_s": score_wall,
                "score": score,
                "db_after": database_snapshot(db, args.variant),
            }
        )

    result = {
        "status": "PASS",
        "algorithm": ALGORITHM,
        "variant": args.variant,
        "ct_workload": args.ct,
        "rt_workload": workload,
        "base_build_wall_s": base_wall,
        "generated_build_integration_patch": generated_flag_patched,
        "db_before": before,
        "attempts": attempts,
        "db_after": database_snapshot(db, args.variant),
        "semantics": "exact official variant via pinned cccl.bench API; no search-space rewrite",
    }
    write_json(output, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run a bounded P2 exact-variant probe through pinned CCCL tuner APIs."
    )
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--build-dir", type=Path, required=True)
    parser.add_argument("--variant", default="ipt_7.tpb_128.ipv_1")
    parser.add_argument(
        "--ct",
        action="append",
        default=None,
        help="Compile-time workload axis, repeatable.",
    )
    parser.add_argument(
        "--rt-axis", default="Elements{io}[pow2]=16,20,24,28"
    )
    parser.add_argument("--repeat", type=int, default=2)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    args.ct = args.ct or ["T{ct}=F32", "OffsetT{ct}=I32"]
    if args.repeat < 1:
        parser.error("--repeat must be at least 1")
    return execute(args)


if __name__ == "__main__":
    raise SystemExit(main())
