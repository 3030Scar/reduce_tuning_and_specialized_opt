from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import random
import shutil
import sqlite3
import statistics
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .artifacts import register_artifact, sha256_file
from .b1_manifest import (
    CORE_SIZES,
    OFFICIAL_ANCHORS,
    PASS1_SEED,
    PASS2_SEED,
    SHARD_SIZE,
    SIZE_BUCKETS,
    boundary_hits,
    canonical_hash,
    competitive_pool,
    geometric_mean,
    jaccard_top_k,
    load_official_candidates,
    make_shards,
    parameter_concentration,
    score_candidate,
    score_distribution,
    spearman_rank_correlation,
)
from .environment import capture_static_environment
from .identity import experiment_id
from .nvbench import extract_measurements, load_jsonbin
from .p1 import dependency_identity
from .p2 import adaptive_precondition, runtime_path
from .telemetry import capture_telemetry, telemetry_value
from .thermal import summarize_trace


DISCOVERY_PROTOCOL = "tuning_entropy_v2"
THERMAL_PROTOCOL = "adaptive_thermal_v2"
COMPILE_TIMEOUT_S = 180
BENCHMARK_TIMEOUT_S = 180
MAX_ENVIRONMENT_RETRIES = 3
PROJECT_TARGET = "b1_policy_bench"
NATIVE_TARGET = "cub.bench.reduce.sum.variant"
NATIVE_ALGORITHM = "cub.bench.reduce.sum"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def write_frozen_json(path: Path, value: Any) -> None:
    if path.exists():
        existing = json.loads(path.read_text(encoding="utf-8"))
        if existing != value:
            raise RuntimeError(f"frozen manifest mismatch on resume: {path}")
        return
    write_json(path, value)


def relative(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def safe_label(label: str) -> str:
    return label.replace(".", "__")


def run_process(
    command: list[str], *, cwd: Path, timeout: int, env: dict[str, str] | None = None
) -> dict[str, Any]:
    started = time.monotonic()
    try:
        result = subprocess.run(
            command,
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=timeout,
        )
        return {
            "returncode": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "wall_time_s": time.monotonic() - started,
            "timed_out": False,
            "command": command,
        }
    except subprocess.TimeoutExpired as error:
        stdout = error.stdout.decode("utf-8", errors="replace") if isinstance(error.stdout, bytes) else (error.stdout or "")
        stderr = error.stderr.decode("utf-8", errors="replace") if isinstance(error.stderr, bytes) else (error.stderr or "")
        return {
            "returncode": 124,
            "stdout": stdout,
            "stderr": stderr,
            "wall_time_s": time.monotonic() - started,
            "timed_out": True,
            "command": command,
        }


def activate_vs_x64_environment() -> dict[str, str]:
    if os.name != "nt":
        return dict(os.environ)
    candidates = [
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
        / "Microsoft Visual Studio" / "2022" / "BuildTools" / "Common7" / "Tools" / "VsDevCmd.bat",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        / "Microsoft Visual Studio" / "2022" / "Community" / "Common7" / "Tools" / "VsDevCmd.bat",
    ]
    script = next((path for path in candidates if path.exists()), None)
    if script is None:
        raise FileNotFoundError("Visual Studio 2022 VsDevCmd.bat not found")
    result = subprocess.run(
        f'call "{script}" -arch=x64 -host_arch=x64 >nul && set',
        shell=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"VsDevCmd failed: {result.stderr}")
    environment = dict(os.environ)
    for line in result.stdout.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            environment[key] = value
    os.environ.update(environment)
    return environment


class CompletionDB:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.connection = sqlite3.connect(path)
        with self.connection:
            self.connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS completion (
                  pass_name TEXT NOT NULL,
                  label TEXT NOT NULL,
                  shard_index INTEGER NOT NULL,
                  status TEXT NOT NULL,
                  record_json TEXT NOT NULL,
                  completed_at TEXT NOT NULL,
                  PRIMARY KEY(pass_name, label)
                );
                CREATE TABLE IF NOT EXISTS build_attempts (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  pass_name TEXT NOT NULL,
                  label TEXT NOT NULL,
                  shard_index INTEGER NOT NULL,
                  attempt INTEGER NOT NULL,
                  status TEXT NOT NULL,
                  wall_time_s REAL NOT NULL,
                  log_path TEXT NOT NULL,
                  created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS measurement_attempts (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  pass_name TEXT NOT NULL,
                  label TEXT NOT NULL,
                  shard_index INTEGER NOT NULL,
                  segment_index INTEGER NOT NULL,
                  attempt INTEGER NOT NULL,
                  status TEXT NOT NULL,
                  wall_time_s REAL NOT NULL,
                  raw_path TEXT NOT NULL,
                  environment_status TEXT NOT NULL,
                  created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS default_references (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  pass_name TEXT NOT NULL,
                  shard_index INTEGER NOT NULL,
                  segment_index INTEGER NOT NULL,
                  position TEXT NOT NULL,
                  status TEXT NOT NULL,
                  record_json TEXT NOT NULL,
                  created_at TEXT NOT NULL
                );
                """
            )

    def close(self) -> None:
        self.connection.close()

    def get(self, pass_name: str, label: str) -> dict[str, Any] | None:
        row = self.connection.execute(
            "SELECT record_json FROM completion WHERE pass_name=? AND label=?",
            (pass_name, label),
        ).fetchone()
        return json.loads(row[0]) if row else None

    def rows(self, pass_name: str, status: str | None = None) -> list[dict[str, Any]]:
        if status is None:
            query = "SELECT record_json FROM completion WHERE pass_name=? ORDER BY label"
            params: tuple[Any, ...] = (pass_name,)
        else:
            query = "SELECT record_json FROM completion WHERE pass_name=? AND status=? ORDER BY label"
            params = (pass_name, status)
        return [json.loads(row[0]) for row in self.connection.execute(query, params)]

    def complete(self, pass_name: str, label: str, shard_index: int, status: str, record: dict[str, Any]) -> None:
        with self.connection:
            self.connection.execute(
                "INSERT OR REPLACE INTO completion(pass_name,label,shard_index,status,record_json,completed_at) VALUES(?,?,?,?,?,?)",
                (pass_name, label, shard_index, status, json.dumps(record, ensure_ascii=False, sort_keys=True), utc_now()),
            )

    def add_build(self, pass_name: str, label: str, shard_index: int, attempt: int, status: str, wall: float, log_path: str) -> None:
        with self.connection:
            self.connection.execute(
                "INSERT INTO build_attempts(pass_name,label,shard_index,attempt,status,wall_time_s,log_path,created_at) VALUES(?,?,?,?,?,?,?,?)",
                (pass_name, label, shard_index, attempt, status, wall, log_path, utc_now()),
            )

    def add_measurement(self, pass_name: str, label: str, shard_index: int, segment: int, attempt: int, status: str, wall: float, raw_path: str, environment_status: str) -> None:
        with self.connection:
            self.connection.execute(
                "INSERT INTO measurement_attempts(pass_name,label,shard_index,segment_index,attempt,status,wall_time_s,raw_path,environment_status,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (pass_name, label, shard_index, segment, attempt, status, wall, raw_path, environment_status, utc_now()),
            )

    def add_default(self, pass_name: str, shard_index: int, segment: int, position: str, status: str, record: dict[str, Any]) -> None:
        with self.connection:
            self.connection.execute(
                "INSERT INTO default_references(pass_name,shard_index,segment_index,position,status,record_json,created_at) VALUES(?,?,?,?,?,?,?)",
                (pass_name, shard_index, segment, position, status, json.dumps(record, ensure_ascii=False, sort_keys=True), utc_now()),
            )

    def cost_summary(self) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for table in ("build_attempts", "measurement_attempts"):
            rows = self.connection.execute(
                f"SELECT count(*), COALESCE(sum(wall_time_s),0) FROM {table}"
            ).fetchone()
            result[table] = {"attempts": int(rows[0]), "wall_time_s": float(rows[1])}
        return result


class TelemetryMonitor:
    def __init__(self):
        self.samples: list[dict[str, Any]] = []
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.started = 0.0

    def start(self) -> None:
        self.started = time.monotonic()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        next_sample = time.monotonic()
        while not self._stop.is_set():
            now = time.monotonic()
            if now >= next_sample:
                sample = capture_telemetry()
                sample["elapsed_seconds"] = now - self.started
                self.samples.append(sample)
                next_sample += 1.0
            self._stop.wait(0.05)

    def stop(self) -> list[dict[str, Any]]:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5.0)
        return self.samples


def _throttle_is_inactive(sample: dict[str, Any]) -> bool:
    value = telemetry_value(sample, "clocks_throttle_reasons.active")
    if value is None:
        return True
    normalized = str(value).strip().lower()
    return normalized in {
        "0x0000000000000000",
        "0x00000000000000000000000000000000",
        "not active",
        "none",
        "no",
    }


def latest_performance_window(samples: list[dict[str, Any]]) -> dict[str, Any]:
    if not samples or float(samples[-1].get("elapsed_seconds", 0.0)) < 30.0:
        return {"status": "TOO_SHORT", "valid": None}
    end = float(samples[-1]["elapsed_seconds"])
    begin = end - 30.0
    selected = [sample for sample in samples if float(sample.get("elapsed_seconds", -1.0)) >= begin]
    normalized = []
    for sample in selected:
        item = dict(sample)
        item["elapsed_seconds"] = float(sample["elapsed_seconds"]) - begin
        normalized.append(item)
    summary = summarize_trace(normalized, 30.0)
    bins = summary["bins"]
    if len(bins) != 3 or any(item["sample_count"] < 8 for item in bins):
        return {"status": "INSUFFICIENT_TELEMETRY", "valid": False, "summary": summary}
    p0_ok = all(item["pstate_distribution"].get("P0", 0) / item["sample_count"] >= 0.9 for item in bins)
    sm = [item["sm_clock_mhz"]["median"] for item in bins]
    mem = [item["memory_clock_mhz"]["median"] for item in bins]
    power = [item["power_w"]["median"] for item in bins]
    temp = [item["temperature_c"]["median"] for item in bins]
    readable = not any(value is None for value in sm + mem + power + temp)
    power_median = statistics.median(float(value) for value in power) if readable else 0.0
    stable = bool(
        readable
        and p0_ok
        and max(sm) - min(sm) <= 30.0
        and max(mem) - min(mem) <= 50.0
        and power_median > 0.0
        and (max(power) - min(power)) / power_median <= 0.03
        and max(temp) - min(temp) <= 1.0
        and all(_throttle_is_inactive(sample) for sample in selected)
    )
    return {
        "status": "VALID" if stable else "INVALID_ENVIRONMENT",
        "valid": stable,
        "window_begin_s": begin,
        "window_end_s": end,
        "summary": summary,
    }


def generated_header(candidate: dict[str, Any]) -> str:
    resolved = candidate["resolved_fp32"]
    return (
        "#pragma once\n\n"
        f"#define B1_NOMINAL_TPB {candidate['tpb']}\n"
        f"#define B1_NOMINAL_IPT {candidate['ipt']}\n"
        f"#define B1_IPV_POW2 {candidate['ipv_pow2']}\n"
        f"#define B1_RESOLVED_TPB {resolved['tpb']}\n"
        f"#define B1_RESOLVED_IPT {resolved['ipt']}\n"
    )


def build_project_candidate(
    candidate: dict[str, Any], build_dir: Path, cache_dir: Path, log_dir: Path,
    pass_name: str, shard_index: int, database: CompletionDB, root: Path
) -> dict[str, Any]:
    header = build_dir / "generated" / "b1_policy_config.h"
    header.parent.mkdir(parents=True, exist_ok=True)
    header.write_text(generated_header(candidate), encoding="utf-8")
    suffix = ".exe" if os.name == "nt" else ""
    output = build_dir / f"{PROJECT_TARGET}{suffix}"
    snapshot = cache_dir / f"{safe_label(candidate['label'])}{suffix}"
    cache_dir.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)
    attempts = []
    for attempt in (1, 2):
        if attempt == 2:
            for path in (
                output,
                build_dir / "CMakeFiles" / f"{PROJECT_TARGET}.dir" / "src" / "benchmarks" / "b1_policy_bench.cu.obj",
            ):
                if path.exists() and path.is_file():
                    path.unlink()
        result = run_process(
            ["cmake", "--build", str(build_dir), "--target", PROJECT_TARGET, "--parallel", "4"],
            cwd=root,
            timeout=COMPILE_TIMEOUT_S,
        )
        attempt_dir = log_dir / f"attempt_{attempt:02d}"
        attempt_dir.mkdir(parents=True, exist_ok=True)
        (attempt_dir / "stdout.txt").write_text(result["stdout"], encoding="utf-8")
        (attempt_dir / "stderr.txt").write_text(result["stderr"], encoding="utf-8")
        write_json(attempt_dir / "command.json", {key: value for key, value in result.items() if key not in {"stdout", "stderr"}})
        status = "SUCCESS" if result["returncode"] == 0 and output.exists() else "FAILED"
        database.add_build(pass_name, candidate["label"], shard_index, attempt, status, result["wall_time_s"], relative(attempt_dir, root))
        attempts.append({"attempt": attempt, "status": status, "wall_time_s": result["wall_time_s"]})
        if status == "SUCCESS":
            shutil.copy2(output, snapshot)
            return {
                "status": "SUCCESS",
                "binary": snapshot,
                "binary_sha256": sha256_file(snapshot),
                "attempts": attempts,
            }
    return {"status": "FAILED", "attempts": attempts}


def write_native_header(path: Path, candidate: dict[str, Any]) -> None:
    path.write_text(
        "#pragma once\n\n"
        f"#define TUNE_ITEMS_PER_THREAD {candidate['ipt']}\n"
        f"#define TUNE_THREADS_PER_BLOCK {candidate['tpb']}\n"
        f"#define TUNE_ITEMS_PER_VEC_LOAD_POW2 {candidate['ipv_pow2']}\n\n"
        "#define TUNE_T float\n"
        "#define TUNE_OffsetT int32_t\n",
        encoding="utf-8",
    )


def build_native_candidate(candidate: dict[str, Any], build_dir: Path, cache_dir: Path, log_dir: Path, root: Path) -> dict[str, Any]:
    header = build_dir / f"{NATIVE_ALGORITHM}.variant.h"
    write_native_header(header, candidate)
    suffix = ".exe" if os.name == "nt" else ""
    output = build_dir / "bin" / f"{NATIVE_TARGET}{suffix}"
    cache_dir.mkdir(parents=True, exist_ok=True)
    snapshot = cache_dir / f"native_{safe_label(candidate['label'])}{suffix}"
    result = run_process(
        ["cmake", "--build", str(build_dir), "--target", NATIVE_TARGET, "--parallel", "4"],
        cwd=root,
        timeout=COMPILE_TIMEOUT_S,
    )
    log_dir.mkdir(parents=True, exist_ok=True)
    (log_dir / "stdout.txt").write_text(result["stdout"], encoding="utf-8")
    (log_dir / "stderr.txt").write_text(result["stderr"], encoding="utf-8")
    write_json(log_dir / "command.json", {key: value for key, value in result.items() if key not in {"stdout", "stderr"}})
    if result["returncode"] != 0 or not output.exists():
        return {"status": "FAILED", "wall_time_s": result["wall_time_s"]}
    shutil.copy2(output, snapshot)
    return {"status": "SUCCESS", "binary": snapshot, "binary_sha256": sha256_file(snapshot), "wall_time_s": result["wall_time_s"]}


def run_project_benchmark(binary: Path, sizes: list[int], output_dir: Path) -> dict[str, Any]:
    manifest = output_dir / "result.jsonbin"
    command = [
        str(binary), "--jsonbin", str(manifest),
        "--stopping-criterion", "entropy", "--no-batch",
        "--throttle-threshold", "0",
        "--axis", f"N=[{','.join(str(n) for n in sizes)}]",
    ]
    result = run_process(command, cwd=Path.cwd(), timeout=BENCHMARK_TIMEOUT_S)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "stdout.txt").write_text(result["stdout"], encoding="utf-8")
    (output_dir / "stderr.txt").write_text(result["stderr"], encoding="utf-8")
    write_json(output_dir / "command.json", {key: value for key, value in result.items() if key not in {"stdout", "stderr"}})
    rows = extract_measurements(load_jsonbin(manifest)) if result["returncode"] == 0 and manifest.exists() else []
    valid = [row for row in rows if row["status"] == "SUCCESS" and row["median_gpu_time_s"]]
    return {
        "status": "SUCCESS" if len(valid) == len(sizes) else "FAILED",
        "wall_time_s": result["wall_time_s"],
        "returncode": result["returncode"],
        "timed_out": result["timed_out"],
        "per_n_time_s": {str(row["N"]): row["median_gpu_time_s"] for row in valid},
        "sample_count": {str(row["N"]): row["sample_count"] for row in valid},
        "raw_manifest": manifest,
        "correctness": "PASS" if len(valid) == len(sizes) else "UNRESOLVED_OR_FAILED",
    }


def run_native_benchmark(binary: Path, powers: list[int], output_dir: Path) -> dict[str, Any]:
    manifest = output_dir / "result.jsonbin"
    command = [
        str(binary), "-a", "T{ct}=F32", "-a", "OffsetT{ct}=I32",
        "--jsonbin", str(manifest), "--stopping-criterion", "entropy",
        "--no-batch", "--throttle-threshold", "0", "-d", "0", "-b", "base",
        "-a", f"Elements{{io}}[pow2]=[{','.join(str(power) for power in powers)}]",
    ]
    result = run_process(command, cwd=Path.cwd(), timeout=BENCHMARK_TIMEOUT_S)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "stdout.txt").write_text(result["stdout"], encoding="utf-8")
    (output_dir / "stderr.txt").write_text(result["stderr"], encoding="utf-8")
    write_json(output_dir / "command.json", {key: value for key, value in result.items() if key not in {"stdout", "stderr"}})
    rows = extract_measurements(load_jsonbin(manifest)) if result["returncode"] == 0 and manifest.exists() else []
    valid = [row for row in rows if row["status"] == "SUCCESS" and row["median_gpu_time_s"]]
    return {
        "status": "SUCCESS" if len(valid) == len(powers) else "FAILED",
        "wall_time_s": result["wall_time_s"],
        "returncode": result["returncode"],
        "per_n_time_s": {str(row["N"]): row["median_gpu_time_s"] for row in valid},
        "raw_manifest": manifest,
    }


def load_aa_calibration(root: Path) -> dict[str, Any]:
    combined: dict[str, Any] = {}
    for path in (
        root / "experiments" / "A_pilot" / "index2" / "result" / "metrics.json",
        root / "experiments" / "A_pilot" / "index3" / "result" / "metrics.json",
    ):
        data = json.loads(path.read_text(encoding="utf-8"))
        per_n = data.get("aa_noise", {}).get("per_n") or data.get("core_aa_calibration", {}).get("per_n", {})
        combined.update(per_n)
    missing = [str(n) for n in CORE_SIZES if str(n) not in combined]
    if missing:
        raise RuntimeError(f"missing Core A/A calibration: {missing}")
    return combined


def review_default_drift(start: dict[str, float], end: dict[str, float], aa: dict[str, Any]) -> dict[str, Any]:
    per_n = {}
    invalid = []
    ambiguous = []
    for n in CORE_SIZES:
        key = str(n)
        ratio = float(start[key]) / float(end[key])
        calibration = aa[key]
        low, high = [float(value) for value in calibration["ci95"]]
        symmetric_low = min(low, 1.0 / high)
        symmetric_high = max(high, 1.0 / low)
        exact = low == 1.0 and high == 1.0
        if exact:
            prefix = calibration.get("prefix_adequacy", {})
            empirical_floor = max(
                [abs(float(value) - 1.0) for value in prefix.values()] +
                [float(calibration.get("worst_round_deviation", 0.0)), 0.0]
            )
            symmetric_low = 1.0 - empirical_floor
            symmetric_high = 1.0 + empirical_floor
        valid = symmetric_low <= ratio <= symmetric_high
        status = "VALID"
        if not valid and exact:
            status = "AMBG_TIMER_QUANTIZATION"
            ambiguous.append(key)
        elif not valid:
            status = "INVALID_DRIFT"
            invalid.append(key)
        per_n[key] = {
            "ratio_start_over_end": ratio,
            "accepted_interval": [symmetric_low, symmetric_high],
            "calibration_ci95": [low, high],
            "status": status,
        }
    return {
        "status": "INVALID_ENVIRONMENT" if invalid else ("VALID_WITH_AMBG" if ambiguous else "VALID"),
        "invalid_n": invalid,
        "ambiguous_quantized_n": ambiguous,
        "per_n": per_n,
    }


def preflight(
    candidates: list[dict[str, Any]], project_build: Path, native_build: Path,
    precondition_binary: Path, experiment_dir: Path, database: CompletionDB, root: Path
) -> dict[str, Any]:
    output = experiment_dir / "raw" / "preflight"
    result_path = output / "preflight_summary.json"
    if result_path.exists():
        existing = json.loads(result_path.read_text(encoding="utf-8"))
        if existing.get("status") == "PASS":
            return existing
    ordered = sorted(candidates, key=lambda item: (item["tpb"], item["ipt"], item["ipv_pow2"]))
    representatives = [
        min(ordered, key=lambda item: (item["tpb"], item["ipt"], item["ipv_pow2"])),
        min(ordered, key=lambda item: abs(item["tpb"] - 576) + 32 * abs(item["ipt"] - 16) + abs(item["ipv_pow2"] - 1)),
        max(ordered, key=lambda item: (item["tpb"], item["ipt"], item["ipv_pow2"])),
    ]
    cache = experiment_dir / "working" / "preflight_cache"
    records = []
    for candidate in representatives:
        project = build_project_candidate(candidate, project_build, cache / "project", output / "build" / safe_label(candidate["label"]) / "project", "preflight", 0, database, root)
        native = build_native_candidate(candidate, native_build, cache / "native", output / "build" / safe_label(candidate["label"]) / "native", root)
        records.append({"candidate": candidate, "project_build": project, "native_build": native})
        if project["status"] != "SUCCESS" or native["status"] != "SUCCESS":
            summary = {"status": "BLOCKED", "blocker": "PREFLIGHT_BUILD_FAILURE", "records": records}
            for record in records:
                for key in ("project_build", "native_build"):
                    if isinstance(record.get(key, {}).get("binary"), Path): record[key]["binary"] = relative(record[key]["binary"], root)
            write_json(result_path, summary)
            return summary
    thermal = adaptive_precondition(precondition_binary, output / "thermal_v2")
    if not thermal["ready"]:
        summary = {"status": "BLOCKED", "blocker": "PREFLIGHT_INVALID_ENVIRONMENT", "thermal": {key: thermal.get(key) for key in ("ready", "ready_time_s", "status")}}
        write_json(result_path, summary)
        return summary
    comparisons = []
    all_ratios = []
    for record in records:
        label = record["candidate"]["label"]
        project_run = run_project_benchmark(record["project_build"]["binary"], OFFICIAL_ANCHORS, output / "measurements" / safe_label(label) / "project")
        native_run = run_native_benchmark(record["native_build"]["binary"], [16, 20, 24, 28], output / "measurements" / safe_label(label) / "native")
        ratios = {}
        if project_run["status"] == "SUCCESS" and native_run["status"] == "SUCCESS":
            ratios = {
                str(n): project_run["per_n_time_s"][str(n)] / native_run["per_n_time_s"][str(n)]
                for n in OFFICIAL_ANCHORS
            }
            all_ratios.extend(ratios.values())
        comparisons.append({
            "label": label,
            "requested": {key: record["candidate"][key] for key in ("tpb", "ipt", "vec", "ipv_pow2")},
            "resolved": record["candidate"]["resolved_fp32"],
            "project_status": project_run["status"],
            "native_status": native_run["status"],
            "project_over_native_time_ratio": ratios,
            "project_raw": relative(project_run["raw_manifest"], root),
            "native_raw": relative(native_run["raw_manifest"], root),
        })
    ratio_gm = geometric_mean(all_ratios) if all_ratios else None
    obvious_offset = ratio_gm is None or not (0.75 <= ratio_gm <= 1.25)
    status = "BLOCKED" if obvious_offset or any(item["project_status"] != "SUCCESS" or item["native_status"] != "SUCCESS" for item in comparisons) else "PASS"
    summary = {
        "status": status,
        "blocker": "PREFLIGHT_CROSS_PATH_MISMATCH" if status != "PASS" else None,
        "representatives": comparisons,
        "aggregate_project_over_native_time_ratio_gm": ratio_gm,
        "scope_guard": [0.75, 1.25],
        "timed_region_review": "both paths use cub::DeviceReduce::Reduce with device-resident input/output and cached temporary allocation outside state timing",
        "correctness": "project exact-policy path checks FP32 rtol=1e-5, atol=1e-4 after timed region",
    }
    write_json(result_path, summary)
    return summary


def run_one_candidate(
    pass_name: str, shard_index: int, segment_index: int, candidate: dict[str, Any],
    binary: Path, sizes: list[int], raw_dir: Path, database: CompletionDB, root: Path
) -> dict[str, Any]:
    attempts = []
    for attempt in (1, 2):
        attempt_dir = raw_dir / safe_label(candidate["label"]) / f"attempt_{attempt:02d}"
        result = run_project_benchmark(binary, sizes, attempt_dir)
        record = {
            "attempt": attempt,
            "status": result["status"],
            "wall_time_s": result["wall_time_s"],
            "per_n_time_s": result["per_n_time_s"],
            "sample_count": result["sample_count"],
            "correctness": result["correctness"],
            "raw_manifest": relative(result["raw_manifest"], root),
        }
        write_json(attempt_dir / "record.json", record)
        database.add_measurement(pass_name, candidate["label"], shard_index, segment_index, attempt, result["status"], result["wall_time_s"], relative(attempt_dir, root), "PENDING_SEGMENT_REVIEW")
        attempts.append(record)
        if result["status"] == "SUCCESS":
            return {"status": "SUCCESS", "selected_attempt": attempt, "attempts": attempts, **record}
    return {"status": "FAILED", "attempts": attempts}


def run_shard_measurements(
    pass_name: str, shard_index: int, candidates: list[dict[str, Any]], binaries: dict[str, Path],
    default_binary: Path, precondition_binary: Path, raw_root: Path, aa: dict[str, Any],
    database: CompletionDB, root: Path, seed: int
) -> dict[str, Any]:
    for segment_index in range(1, MAX_ENVIRONMENT_RETRIES + 1):
        segment = raw_root / f"segment_{segment_index:02d}"
        thermal = adaptive_precondition(precondition_binary, segment / "thermal_v2")
        if not thermal["ready"]:
            return {"status": "BLOCKED", "blocker": "INVALID_ENVIRONMENT_THERMAL_V2", "segment_index": segment_index}
        monitor = TelemetryMonitor()
        monitor.start()
        generator = random.Random(seed + shard_index * 1009 + segment_index * 9176)
        default_start_sizes = list(CORE_SIZES)
        generator.shuffle(default_start_sizes)
        default_start = run_project_benchmark(default_binary, default_start_sizes, segment / "default_start")
        database.add_default(pass_name, shard_index, segment_index, "start", default_start["status"], {**default_start, "raw_manifest": relative(default_start["raw_manifest"], root)})
        if default_start["status"] != "SUCCESS":
            monitor.stop()
            continue
        ordered = list(candidates)
        generator.shuffle(ordered)
        write_json(segment / "schedule.json", {
            "seed": seed + shard_index * 1009 + segment_index * 9176,
            "candidate_order": [item["label"] for item in ordered],
            "default_start_size_order": default_start_sizes,
        })
        candidate_records: dict[str, dict[str, Any]] = {}
        environment_became_invalid = False
        for candidate in ordered:
            sizes = list(CORE_SIZES)
            random.Random(int(hashlib.sha256(f"{seed}:{segment_index}:{candidate['label']}".encode()).hexdigest()[:16], 16)).shuffle(sizes)
            record = run_one_candidate(pass_name, shard_index, segment_index, candidate, binaries[candidate["label"]], sizes, segment / "candidates", database, root)
            record["workload_order"] = sizes
            candidate_records[candidate["label"]] = record
            window = latest_performance_window(monitor.samples)
            if window["valid"] is False:
                environment_became_invalid = True
                write_json(segment / "invalid_environment_window.json", window)
                break
        if environment_became_invalid:
            samples = monitor.stop()
            write_json(segment / "performance_telemetry.json", {"status": "INVALID_ENVIRONMENT", "samples": samples, "summary": summarize_trace(samples, max((float(item.get('elapsed_seconds', 0.0)) for item in samples), default=0.0))})
            write_json(segment / "segment_record.json", {"status": "INVALID_ENVIRONMENT", "candidate_records": candidate_records})
            continue
        default_end_sizes = list(CORE_SIZES)
        generator.shuffle(default_end_sizes)
        default_end = run_project_benchmark(default_binary, default_end_sizes, segment / "default_end")
        database.add_default(pass_name, shard_index, segment_index, "end", default_end["status"], {**default_end, "raw_manifest": relative(default_end["raw_manifest"], root)})
        samples = monitor.stop()
        final_window = latest_performance_window(samples)
        telemetry_status = "VALID" if final_window["valid"] is not False else "INVALID_ENVIRONMENT"
        write_json(segment / "performance_telemetry.json", {
            "status": telemetry_status,
            "latest_30s": final_window,
            "samples": samples,
            "summary": summarize_trace(samples, max((float(item.get("elapsed_seconds", 0.0)) for item in samples), default=0.0)),
        })
        if default_end["status"] != "SUCCESS" or final_window["valid"] is False:
            write_json(segment / "segment_record.json", {"status": "INVALID_ENVIRONMENT", "reason": "default_end_or_telemetry", "candidate_records": candidate_records})
            continue
        drift = review_default_drift(default_start["per_n_time_s"], default_end["per_n_time_s"], aa)
        write_json(segment / "default_drift_review.json", drift)
        if drift["status"] == "INVALID_ENVIRONMENT":
            write_json(segment / "segment_record.json", {"status": "INVALID_ENVIRONMENT", "reason": "default_drift", "candidate_records": candidate_records})
            continue
        default_times = {
            str(n): geometric_mean([default_start["per_n_time_s"][str(n)], default_end["per_n_time_s"][str(n)]])
            for n in CORE_SIZES
        }
        for candidate in candidates:
            record = candidate_records[candidate["label"]]
            if record["status"] != "SUCCESS":
                final = {"label": candidate["label"], "status": "FAILED", "candidate": candidate, "attempts": record["attempts"]}
                database.complete(pass_name, candidate["label"], shard_index, "FAILED", final)
                continue
            scores = score_candidate(record["per_n_time_s"], default_times)
            final = {
                "label": candidate["label"],
                "status": "SUCCESS",
                "candidate": candidate,
                "correctness": "PASS",
                "per_n_time_s": record["per_n_time_s"],
                "sample_count": record["sample_count"],
                "default_reference_time_s": default_times,
                "scores": scores,
                "pass_name": pass_name,
                "shard_index": shard_index,
                "segment_index": segment_index,
                "raw_manifest": record["raw_manifest"],
                "environment_status": telemetry_status,
                "default_drift_status": drift["status"],
            }
            database.complete(pass_name, candidate["label"], shard_index, "SUCCESS", final)
        write_json(segment / "segment_record.json", {"status": "SUCCESS", "candidate_records": candidate_records, "default_times": default_times, "drift": drift})
        return {"status": "SUCCESS", "segment_index": segment_index}
    return {"status": "BLOCKED", "blocker": "REPEATED_INVALID_ENVIRONMENT", "attempts": MAX_ENVIRONMENT_RETRIES}


def remove_shard_cache(cache_dir: Path, root: Path) -> None:
    resolved = cache_dir.resolve()
    working_root = (root / "results").resolve()
    if working_root not in resolved.parents:
        raise RuntimeError(f"refuse cache cleanup outside results: {resolved}")
    if cache_dir.exists():
        shutil.rmtree(cache_dir)


def execute_pass(
    pass_name: str, shard_manifest: dict[str, Any], candidates_by_label: dict[str, dict[str, Any]],
    project_build: Path, default_binary: Path, precondition_binary: Path,
    experiment_dir: Path, database: CompletionDB, aa: dict[str, Any], root: Path, seed: int
) -> dict[str, Any]:
    blockers = []
    for shard in shard_manifest["shards"]:
        shard_index = int(shard["shard_index"])
        terminal = {label for label in shard["labels"] if database.get(pass_name, label) is not None}
        pending = [label for label in shard["labels"] if label not in terminal]
        if not pending:
            print(f"[{pass_name}] shard {shard_index}/{shard_manifest['shard_count']} resume skip: complete", flush=True)
            continue
        cache = experiment_dir / "working" / "binary_cache" / pass_name / f"shard_{shard_index:02d}"
        build_root = experiment_dir / "raw" / "build" / pass_name / f"shard_{shard_index:02d}"
        binaries: dict[str, Path] = {}
        build_failures = []
        consecutive_failures = 0
        for item_index, label in enumerate(pending, 1):
            candidate = candidates_by_label[label]
            result = build_project_candidate(candidate, project_build, cache, build_root / safe_label(label), pass_name, shard_index, database, root)
            if result["status"] == "SUCCESS":
                binaries[label] = result["binary"]
                consecutive_failures = 0
            else:
                final = {"label": label, "status": "FAILED", "failure_phase": "BUILD", "candidate": candidate, "attempts": result["attempts"]}
                database.complete(pass_name, label, shard_index, "FAILED", final)
                build_failures.append(label)
                consecutive_failures += 1
            print(f"[{pass_name}] shard {shard_index}/{shard_manifest['shard_count']} build {item_index}/{len(pending)} {label} {result['status']}", flush=True)
            if consecutive_failures >= 3:
                blockers.append(f"SYSTEMIC_BUILD_FAILURE_SHARD_{shard_index}")
                return {"status": "BLOCKED", "blockers": blockers}
        measure_candidates = [candidates_by_label[label] for label in pending if label in binaries]
        if measure_candidates:
            raw = experiment_dir / "raw" / pass_name / f"shard_{shard_index:02d}"
            result = run_shard_measurements(pass_name, shard_index, measure_candidates, binaries, default_binary, precondition_binary, raw, aa, database, root, seed)
            if result["status"] != "SUCCESS":
                blockers.append(f"{result.get('blocker','SHARD_MEASUREMENT_BLOCKER')}_SHARD_{shard_index}")
                return {"status": "BLOCKED", "blockers": blockers}
        remove_shard_cache(cache, root)
        print(f"[{pass_name}] shard {shard_index}/{shard_manifest['shard_count']} durable; temporary binaries cleaned", flush=True)
    failed = [row["label"] for row in database.rows(pass_name) if row.get("status") == "FAILED"]
    return {"status": "PARTIAL" if failed else "PASS", "blockers": blockers, "failed_labels": failed}


def flatten_success(record: dict[str, Any]) -> dict[str, Any]:
    candidate = record["candidate"]
    scores = record["scores"]
    row = {
        "label": record["label"],
        "tpb": candidate["tpb"],
        "ipt": candidate["ipt"],
        "ipv_pow2": candidate["ipv_pow2"],
        "vec": candidate["vec"],
        "resolved_tpb": candidate["resolved_fp32"]["tpb"],
        "resolved_ipt": candidate["resolved_fp32"]["ipt"],
        "score_project_global": scores["score_project_global"],
        "score_nvidia_native": scores["score_nvidia_native"],
        "score_small": scores["regime_scores"]["small"],
        "score_medium": scores["regime_scores"]["medium"],
        "score_large": scores["regime_scores"]["large"],
        "shard_index": record["shard_index"],
        "raw_manifest": record["raw_manifest"],
    }
    for n in CORE_SIZES:
        row[f"time_s_{n}"] = record["per_n_time_s"][str(n)]
        row[f"default_time_s_{n}"] = record["default_reference_time_s"][str(n)]
        row[f"speedup_{n}"] = scores["per_n_speedup"][str(n)]
    return row


def write_ranking(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    ordered = sorted(rows, key=lambda row: row["score_project_global"], reverse=True)
    write_json(path.with_suffix(".json"), ordered)
    with path.with_suffix(".csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(ordered[0].keys()) if ordered else ["label"])
        writer.writeheader()
        writer.writerows(ordered)


def analyze(
    pass1_records: list[dict[str, Any]], pass2_records: list[dict[str, Any]],
    candidate_manifest: dict[str, Any], shard_manifest: dict[str, Any],
    pass2_manifest: dict[str, Any], preflight_summary: dict[str, Any], database: CompletionDB,
    experiment_dir: Path, root: Path, started: float
) -> dict[str, Any]:
    pass1 = [flatten_success(record) for record in pass1_records if record.get("status") == "SUCCESS"]
    pass2 = [flatten_success(record) for record in pass2_records if record.get("status") == "SUCCESS"]
    analysis_dir = experiment_dir / "analysis"
    write_ranking(analysis_dir / "full_official_ranking", pass1)
    write_ranking(analysis_dir / "competitive_pass2_ranking", pass2)
    by1 = {row["label"]: row for row in pass1}
    by2 = {row["label"]: row for row in pass2}
    common = sorted(set(by1) & set(by2))
    aggregate = []
    for label in common:
        row = dict(by1[label])
        for key in ("score_project_global", "score_nvidia_native", "score_small", "score_medium", "score_large"):
            row[f"pass1_{key}"] = by1[label][key]
            row[f"pass2_{key}"] = by2[label][key]
            row[key] = geometric_mean([by1[label][key], by2[label][key]])
        for n in CORE_SIZES:
            row[f"pass1_speedup_{n}"] = by1[label][f"speedup_{n}"]
            row[f"pass2_speedup_{n}"] = by2[label][f"speedup_{n}"]
            row[f"speedup_{n}"] = geometric_mean([by1[label][f"speedup_{n}"], by2[label][f"speedup_{n}"]])
        aggregate.append(row)
    write_ranking(analysis_dir / "competitive_two_pass_ranking", aggregate)
    score1 = {label: by1[label]["score_project_global"] for label in common}
    score2 = {label: by2[label]["score_project_global"] for label in common}
    stability = {
        "spearman": spearman_rank_correlation(common, score1, score2) if common else None,
        "top5_jaccard": jaccard_top_k(score1, score2, 5) if common else None,
        "top10_jaccard": jaccard_top_k(score1, score2, 10) if common else None,
        "top20_jaccard": jaccard_top_k(score1, score2, 20) if common else None,
        "pass_score_deltas": [
            {
                "label": label,
                "pass1": score1[label],
                "pass2": score2[label],
                "relative_delta": score2[label] / score1[label] - 1.0,
            }
            for label in sorted(common, key=lambda item: max(score1[item], score2[item]), reverse=True)[:32]
        ],
    }
    per_n_oracle = {}
    for n in CORE_SIZES:
        key = f"speedup_{n}"
        best = max(pass1, key=lambda row: row[key])
        per_n_oracle[str(n)] = {
            "label": best["label"],
            "time_s": best[f"time_s_{n}"],
            "speedup_vs_cub_default": best[key],
            "name": "Official-Space Per-N Oracle Diagnostic",
        }
    top_global = sorted(pass1, key=lambda row: row["score_project_global"], reverse=True)
    top_two = sorted(aggregate, key=lambda row: row["score_project_global"], reverse=True)
    regime = {
        name: [
            {"label": row["label"], "score": row[f"score_{name}"]}
            for row in sorted(pass1, key=lambda row: row[f"score_{name}"], reverse=True)[:20]
        ]
        for name in SIZE_BUCKETS
    }
    concentration = {
        "top1pct": parameter_concentration(pass1, 0.01),
        "top5pct": parameter_concentration(pass1, 0.05),
        "top10pct": parameter_concentration(pass1, 0.10),
    }
    boundaries = {
        "global": boundary_hits(pass1, "score_project_global"),
        "small": boundary_hits(pass1, "score_small"),
        "medium": boundary_hits(pass1, "score_medium"),
        "large": boundary_hits(pass1, "score_large"),
    }
    failed1 = [row["label"] for row in database.rows("pass1") if row.get("status") == "FAILED"]
    failed2 = [row["label"] for row in database.rows("pass2") if row.get("status") == "FAILED"]
    cost = database.cost_summary()
    completion = {
        "compiled": cost["build_attempts"]["attempts"],
        "correct": len(pass1),
        "pass1_valid": len(pass1),
        "competitive_pool_size": len(pass2_manifest.get("labels", [])),
        "pass2_valid": len(pass2),
        "failed_labels": sorted(set(failed1 + failed2)),
        "invalid_environment_retries": sum(1 for path in experiment_dir.glob("raw/pass*/shard_*/segment_*/segment_record.json") if json.loads(path.read_text(encoding="utf-8")).get("status") == "INVALID_ENVIRONMENT"),
    }
    status = "PASS" if len(pass1) == 1044 and len(pass2) == len(pass2_manifest.get("labels", [])) and not completion["failed_labels"] else "PARTIAL"
    tpb_top = concentration["top10pct"]["tpb_frequency"]
    ipt_top = concentration["top10pct"]["ipt_frequency"]
    metrics = {
        "status": status,
        "blockers": [],
        "protocol": {
            "official_space_count": candidate_manifest["candidate_count"],
            "candidate_manifest_hash": candidate_manifest["candidate_manifest_hash"],
            "shard_size": SHARD_SIZE,
            "shard_count": shard_manifest["shard_count"],
            "discovery_protocol_version": DISCOVERY_PROTOCOL,
            "thermal_protocol_version": THERMAL_PROTOCOL,
            "correctness": {"rtol": 1e-5, "atol": 1e-4},
            "project_score": "equal-weight geometric mean of 11 per-N Default/candidate speedups",
            "nvidia_score": "pinned importance-ordered weighted arithmetic speedup on 4 anchors",
            "reconstructed_from_exact_measurements": True,
        },
        "preflight": preflight_summary,
        "completion": completion,
        "cost": {
            "actual_total_wall_time": time.monotonic() - started,
            "compile_wall_time": cost["build_attempts"]["wall_time_s"],
            "benchmark_wall_time": cost["measurement_attempts"]["wall_time_s"],
            "thermal_wall_time": None,
            "resume_savings": {"completed_labels_skipped_before_build": len(pass1_records) + len(pass2_records)},
            "storage_peak": None,
        },
        "score_distribution": {
            "project_global": score_distribution(pass1, "score_project_global"),
            "nvidia_native": score_distribution(pass1, "score_nvidia_native"),
        },
        "top_global": {
            "pass1_top": [{"label": row["label"], "score_project_global": row["score_project_global"], "score_nvidia_native": row["score_nvidia_native"]} for row in top_global[:32]],
            "two_pass_competitive_top": [{"label": row["label"], "aggregate_score_project_global": row["score_project_global"], "pass1": row["pass1_score_project_global"], "pass2": row["pass2_score_project_global"]} for row in top_two[:32]],
        },
        "regime_rankings": regime,
        "per_n_oracle": per_n_oracle,
        "ranking_stability": stability,
        "parameter_concentration": concentration,
        "boundary_hits": boundaries,
        "stage_b_index2_inputs": {
            "competitive_pool": pass2_manifest,
            "promising_tpb_region": {"observed_top10pct_frequency": tpb_top},
            "promising_ipt_region": {"observed_top10pct_frequency": ipt_top},
            "vec_findings": concentration["top10pct"]["vec_frequency"],
            "score_disagreement_native_vs_project": [
                {"label": row["label"], "project_rank": index + 1, "nvidia_rank": next(i + 1 for i, native in enumerate(sorted(pass1, key=lambda x: x["score_nvidia_native"], reverse=True)) if native["label"] == row["label"])}
                for index, row in enumerate(top_global[:20])
            ],
            "suggested_extended_seeds": [row["label"] for row in top_two[:32]],
        },
        "third_party_cccl": json.loads((experiment_dir / "dependency_identity.json").read_text(encoding="utf-8"))["cccl"],
        "canonical_path": relative(experiment_dir, root),
    }
    write_json(analysis_dir / "metrics.json", metrics)
    frontier_labels = set(pass2_manifest.get("labels", []))
    frontier = [row for row in pass1 if row["label"] in frontier_labels]
    write_ranking(analysis_dir / "decision_frontier", frontier)
    return metrics


def capture_initial_git(root: Path, output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    for name, command in (
        ("git_status.txt", ["git", "status", "--short", "--branch"]),
        ("git_diff.patch", ["git", "diff", "--binary"]),
        ("git_untracked.txt", ["git", "ls-files", "--others", "--exclude-standard"]),
    ):
        result = run_process(command, cwd=root, timeout=60)
        (output / name).write_text(result["stdout"] + result["stderr"], encoding="utf-8")


def execute(args: argparse.Namespace) -> int:
    started = time.monotonic()
    root = args.project_root.resolve()
    project_build = args.project_build.resolve()
    native_build = args.native_build.resolve()
    activate_vs_x64_environment()
    runtime_path(project_build)
    os.environ["PATH"] = os.pathsep.join([str(native_build / "bin"), os.environ.get("PATH", "")])
    dependency = dependency_identity(root, project_build)
    if dependency["cccl"]["dirty"]:
        raise RuntimeError("third_party/cccl must remain pinned and clean")
    source = root / "third_party" / "cccl" / "cub" / "benchmarks" / "bench" / "reduce" / "sum.cu"
    candidate_manifest = load_official_candidates(native_build, source)
    if candidate_manifest["candidate_count"] != 1044 or candidate_manifest["config_variant_space_size"] != 1044:
        raise RuntimeError(f"official candidate count mismatch: {candidate_manifest['candidate_count']} / {candidate_manifest['config_variant_space_size']}")
    labels = [candidate["label"] for candidate in candidate_manifest["candidates"]]
    shard_manifest = make_shards(labels, PASS1_SEED)
    semantic = {
        "stage": "B_strong_cub/index1",
        "candidate_manifest_hash": candidate_manifest["candidate_manifest_hash"],
        "pass1_seed": PASS1_SEED,
        "pass2_seed": PASS2_SEED,
        "shard_size": SHARD_SIZE,
        "core_sizes": CORE_SIZES,
        "protocol": DISCOVERY_PROTOCOL,
        "thermal": THERMAL_PROTOCOL,
        "cccl": dependency["cccl"]["commit"],
    }
    exp_id = experiment_id(semantic)
    experiment_dir = args.output_root.resolve() / "experiments" / exp_id
    experiment_dir.mkdir(parents=True, exist_ok=True)
    write_frozen_json(experiment_dir / "manifest.json", semantic)
    write_frozen_json(experiment_dir / "candidate_manifest.json", candidate_manifest)
    write_frozen_json(experiment_dir / "shard_manifest.json", shard_manifest)
    if not (experiment_dir / "environment.json").exists():
        write_json(experiment_dir / "environment.json", capture_static_environment(root))
    write_frozen_json(experiment_dir / "dependency_identity.json", dependency)
    if not (experiment_dir / "raw" / "reproducibility" / "git_status.txt").exists():
        capture_initial_git(root, experiment_dir / "raw" / "reproducibility")
    print(f"B1 canonical root: {relative(experiment_dir, root)}", flush=True)
    suffix = ".exe" if os.name == "nt" else ""
    default_binary = project_build / f"reduce_project_bench{suffix}"
    precondition_binary = project_build / f"reduce_precondition{suffix}"
    if not default_binary.exists() or not precondition_binary.exists():
        raise FileNotFoundError("project default/precondition binaries are missing")
    aa = load_aa_calibration(root)
    database = CompletionDB(experiment_dir / "state" / "completion.sqlite")
    try:
        candidates_by_label = {candidate["label"]: candidate for candidate in candidate_manifest["candidates"]}
        preflight_summary = preflight(candidate_manifest["candidates"], project_build, native_build, precondition_binary, experiment_dir, database, root)
        if preflight_summary["status"] != "PASS":
            metrics = {"status": "BLOCKED", "blockers": [preflight_summary.get("blocker", "PREFLIGHT_FAILED")], "preflight": preflight_summary, "canonical_path": relative(experiment_dir, root), "third_party_cccl": dependency["cccl"]}
            write_json(experiment_dir / "analysis" / "metrics.json", metrics)
            args.handoff_dir.resolve().mkdir(parents=True, exist_ok=True)
            write_json(args.handoff_dir.resolve() / "metrics.json", metrics)
            return 2
        pass1_result = execute_pass("pass1", shard_manifest, candidates_by_label, project_build, default_binary, precondition_binary, experiment_dir, database, aa, root, PASS1_SEED)
        if pass1_result["status"] == "BLOCKED":
            metrics = {"status": "BLOCKED", "blockers": pass1_result["blockers"], "preflight": preflight_summary, "canonical_path": relative(experiment_dir, root), "third_party_cccl": dependency["cccl"]}
            write_json(experiment_dir / "analysis" / "metrics.json", metrics)
            args.handoff_dir.resolve().mkdir(parents=True, exist_ok=True)
            write_json(args.handoff_dir.resolve() / "metrics.json", metrics)
            return 2
        pass1_records = database.rows("pass1", "SUCCESS")
        pass1_rows = [flatten_success(record) for record in pass1_records]
        pool = competitive_pool(pass1_rows)
        write_frozen_json(experiment_dir / "competitive_pool_manifest.json", pool)
        pass2_shards = make_shards(pool["labels"], PASS2_SEED)
        write_frozen_json(experiment_dir / "pass2_shard_manifest.json", pass2_shards)
        pass2_result = execute_pass("pass2", pass2_shards, candidates_by_label, project_build, default_binary, precondition_binary, experiment_dir, database, aa, root, PASS2_SEED)
        if pass2_result["status"] == "BLOCKED":
            metrics = {"status": "BLOCKED", "blockers": pass2_result["blockers"], "preflight": preflight_summary, "canonical_path": relative(experiment_dir, root), "third_party_cccl": dependency["cccl"]}
            write_json(experiment_dir / "analysis" / "metrics.json", metrics)
            args.handoff_dir.resolve().mkdir(parents=True, exist_ok=True)
            write_json(args.handoff_dir.resolve() / "metrics.json", metrics)
            return 2
        pass2_records = database.rows("pass2", "SUCCESS")
        metrics = analyze(pass1_records, pass2_records, candidate_manifest, shard_manifest, pool, preflight_summary, database, experiment_dir, root, started)
        artifact_records = [register_artifact(path, path.suffix.lstrip(".") or "file", root) for path in sorted(experiment_dir.rglob("*")) if path.is_file() and path.name != "artifacts.json"]
        write_json(experiment_dir / "artifacts.json", artifact_records)
        args.handoff_dir.resolve().mkdir(parents=True, exist_ok=True)
        write_json(args.handoff_dir.resolve() / "metrics.json", metrics)
        print(f"[done] {metrics['status']} canonical={metrics['canonical_path']}", flush=True)
        return 0 if metrics["status"] == "PASS" else 2
    finally:
        database.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Execute B_strong_cub/index1 only")
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--project-build", type=Path, required=True)
    parser.add_argument("--native-build", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, default=Path("results"))
    parser.add_argument("--handoff-dir", type=Path, default=Path("experiments/B_strong_cub/index1/result"))
    return execute(parser.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
