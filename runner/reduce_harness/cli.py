from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .artifacts import register_artifact, sha256_file
from .config import load_config, write_resolved_manifest
from .environment import capture_static_environment
from .identity import content_id, experiment_id
from .nvbench import extract_measurements, load_jsonbin, run_nvbench
from .policy import CUB_DEFAULT_POLICY
from .storage import ResultsDatabase
from .telemetry import capture_telemetry
from .workload import workloads_from_config


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def execute_smoke(args: argparse.Namespace) -> int:
    project_root = args.project_root.resolve()
    workload_config = load_config(args.workload_config)
    sizes = [int(size) for size in args.sizes]
    workloads = workloads_from_config(workload_config, sizes)
    environment = capture_static_environment(project_root)
    implementation = {"name": "CUB DeviceReduce", "version": "pinned CCCL", "variant": "Default"}
    manifest: dict[str, Any] = {
        "schema_version": 1,
        "stage": "A_pilot/index1/P0",
        "semantics": {
            "operator": "SUM", "input": "FP32", "accumulator": "FP32",
            "output": "device scalar", "determinism": "run_to_run",
        },
        "workloads": [workload.as_dict() for workload in workloads],
        "implementation": implementation,
        "policy": CUB_DEFAULT_POLICY.as_dict(),
        "protocol": {"name": "smoke_cold_no_batch", "rounds": 1, "tolerance": "P1_PENDING"},
        "binary": str(args.benchmark.resolve()),
        "cccl_commit": environment["cccl_commit"].get("stdout"),
    }
    exp_id = experiment_id(manifest)
    experiment_dir = args.output_root.resolve() / "experiments" / exp_id
    attempt = 0
    if experiment_dir.exists():
        attempt = 1 + len(list(experiment_dir.parent.glob(f"{exp_id}_attempt_*")))
        suffix = datetime.now().strftime("%Y%m%dT%H%M%S")
        experiment_dir = experiment_dir.with_name(f"{exp_id}_attempt_{suffix}")
    raw_dir = experiment_dir / "raw"
    log_dir = experiment_dir / "logs"
    raw_dir.mkdir(parents=True)
    log_dir.mkdir(parents=True)
    manifest_path = experiment_dir / "manifest.json"
    write_resolved_manifest(manifest_path, manifest)
    (experiment_dir / "environment.json").write_text(
        json.dumps(environment, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    telemetry_pre = capture_telemetry()
    (raw_dir / "telemetry_pre.json").write_text(
        json.dumps(telemetry_pre, indent=2) + "\n", encoding="utf-8"
    )

    correctness_path = raw_dir / "correctness.json"
    correctness = subprocess.run(
        [str(args.correctness), *[str(size) for size in sizes]],
        capture_output=True, text=True, check=False,
    )
    correctness_path.write_text(correctness.stdout, encoding="utf-8")
    (log_dir / "correctness.stderr.txt").write_text(correctness.stderr, encoding="utf-8")

    jsonbin_path = raw_dir / "nvbench" / "cub_default_fp32_sum.jsonbin"
    nvbench_result = run_nvbench(args.benchmark, jsonbin_path, sizes)
    (log_dir / "nvbench.stdout.txt").write_text(nvbench_result.stdout, encoding="utf-8")
    (log_dir / "nvbench.stderr.txt").write_text(nvbench_result.stderr, encoding="utf-8")

    telemetry_post = capture_telemetry()
    (raw_dir / "telemetry_post.json").write_text(
        json.dumps(telemetry_post, indent=2) + "\n", encoding="utf-8"
    )

    parsed: list[dict[str, Any]] = []
    parse_error: str | None = None
    if nvbench_result.returncode == 0 and jsonbin_path.exists():
        try:
            parsed = extract_measurements(load_jsonbin(jsonbin_path))
        except Exception as error:  # evidence is preserved even on parser failure
            parse_error = f"{type(error).__name__}: {error}"

    correctness_report: dict[str, Any] = {}
    if correctness.returncode == 0:
        try:
            correctness_report = json.loads(correctness.stdout)
        except json.JSONDecodeError:
            pass
    correctness_by_n = {
        int(case["N"]): case.get("status", "UNKNOWN")
        for case in correctness_report.get("cases", [])
    }
    for row in parsed:
        row["correctness"] = correctness_by_n.get(row["N"], "UNKNOWN")
        row["telemetry_pre"] = telemetry_pre.get("values")
        row["telemetry_post"] = telemetry_post.get("values")
        row["raw_artifact"] = jsonbin_path.relative_to(project_root).as_posix()

    summary = {
        "experiment_id": exp_id,
        "experiment_dir": experiment_dir.relative_to(project_root).as_posix(),
        "status": "SUCCESS" if nvbench_result.returncode == 0 and correctness.returncode == 0 and parsed else "FAILED",
        "nvbench_returncode": nvbench_result.returncode,
        "correctness_returncode": correctness.returncode,
        "parse_error": parse_error,
        "measurements": parsed,
    }
    (experiment_dir / "smoke_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    db_path = args.output_root.resolve() / "results.sqlite"
    created_at = _utc_now()
    env_id = content_id("env", environment)
    impl_id = content_id("impl", implementation)
    run_id = content_id("run", {"experiment_id": exp_id, "round": 0, "attempt": attempt})
    with ResultsDatabase(db_path) as database:
        if not database.query(
            "SELECT 1 FROM experiments WHERE experiment_id = ?", (exp_id,)
        ):
            database.insert("experiments", {
                "experiment_id": exp_id, "stage": "A_pilot/index1/P0",
                "status": summary["status"], "manifest_path": str(manifest_path), "created_at": created_at,
            })
        database.insert("environments", {
            "environment_id": env_id, "experiment_id": exp_id, "fingerprint_json": environment,
        }, ignore=True)
        database.insert("implementations", {
            "implementation_id": impl_id, "name": implementation["name"],
            "version": implementation["version"], "spec_json": implementation,
        }, ignore=True)
        database.insert("policies", {
            "policy_id": CUB_DEFAULT_POLICY.id, "origin": CUB_DEFAULT_POLICY.origin,
            "requested_policy_json": {"name": "DEFAULT"}, "resolved_policy_json": None,
            "multi_tile_json": CUB_DEFAULT_POLICY.multi_tile.__dict__,
            "single_tile_json": CUB_DEFAULT_POLICY.single_tile.__dict__, "search_space_id": None,
        }, ignore=True)
        database.insert("runs", {
            "run_id": run_id, "experiment_id": exp_id, "round_index": 0,
            "attempt": attempt, "status": summary["status"], "started_at": created_at, "finished_at": _utc_now(),
        })
        for workload in workloads:
            database.insert("workloads", {
                "workload_id": workload.id, "n": workload.n, "datatype": workload.datatype,
                "operator": workload.operator, "spec_json": workload.as_dict(),
            }, ignore=True)
        for row in parsed:
            workload = next(item for item in workloads if item.n == row["N"])
            database.insert("measurements", {
                "measurement_id": content_id("measurement", {"run": run_id, "N": row["N"]}),
                "run_id": run_id, "workload_id": workload.id, "implementation_id": impl_id,
                "policy_id": CUB_DEFAULT_POLICY.id, "status": row["status"],
                "sample_count": row["sample_count"], "median_gpu_time_s": row["median_gpu_time_s"],
                "correctness_status": row["correctness"], "raw_samples_path": str(jsonbin_path),
                "raw_samples_sha256": sha256_file(jsonbin_path),
                "telemetry_pre_json": telemetry_pre, "telemetry_post_json": telemetry_post,
            })
        artifact_paths = sorted(path for path in experiment_dir.rglob("*") if path.is_file())
        for artifact_path in artifact_paths:
            artifact = register_artifact(artifact_path, artifact_path.suffix.lstrip(".") or "file", project_root)
            database.insert("artifacts", {
                "artifact_id": content_id("artifact", artifact), "experiment_id": exp_id, **artifact,
            })
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary["status"] == "SUCCESS" else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="GPU Reduce experiment harness")
    subparsers = parser.add_subparsers(dest="command", required=True)
    smoke = subparsers.add_parser("smoke", help="run the P0 smoke experiment")
    smoke.add_argument("--project-root", type=Path, default=Path.cwd())
    smoke.add_argument("--benchmark", type=Path, required=True)
    smoke.add_argument("--correctness", type=Path, required=True)
    smoke.add_argument("--workload-config", type=Path, default=Path("configs/workloads/core_v1.yaml"))
    smoke.add_argument("--output-root", type=Path, default=Path("results"))
    smoke.add_argument("--sizes", nargs="+", type=int, default=[4096, 65536, 1048576])
    smoke.set_defaults(handler=execute_smoke)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.handler(args))


if __name__ == "__main__":
    sys.exit(main())
