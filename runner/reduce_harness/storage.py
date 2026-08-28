from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Iterable


SCHEMA_VERSION = 1

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS schema_info (
  version INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS experiments (
  experiment_id TEXT PRIMARY KEY,
  stage TEXT NOT NULL,
  status TEXT NOT NULL,
  manifest_path TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS environments (
  environment_id TEXT PRIMARY KEY,
  experiment_id TEXT NOT NULL REFERENCES experiments(experiment_id),
  fingerprint_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS workloads (
  workload_id TEXT PRIMARY KEY,
  n INTEGER NOT NULL,
  datatype TEXT NOT NULL,
  operator TEXT NOT NULL,
  spec_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS implementations (
  implementation_id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  version TEXT,
  spec_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS search_spaces (
  search_space_id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  spec_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS policies (
  policy_id TEXT PRIMARY KEY,
  origin TEXT NOT NULL,
  requested_policy_json TEXT NOT NULL,
  resolved_policy_json TEXT,
  multi_tile_json TEXT,
  single_tile_json TEXT,
  search_space_id TEXT REFERENCES search_spaces(search_space_id)
);
CREATE TABLE IF NOT EXISTS runs (
  run_id TEXT PRIMARY KEY,
  experiment_id TEXT NOT NULL REFERENCES experiments(experiment_id),
  round_index INTEGER NOT NULL,
  attempt INTEGER NOT NULL,
  status TEXT NOT NULL,
  started_at TEXT NOT NULL,
  finished_at TEXT
);
CREATE TABLE IF NOT EXISTS measurements (
  measurement_id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL REFERENCES runs(run_id),
  workload_id TEXT NOT NULL REFERENCES workloads(workload_id),
  implementation_id TEXT NOT NULL REFERENCES implementations(implementation_id),
  policy_id TEXT NOT NULL REFERENCES policies(policy_id),
  status TEXT NOT NULL,
  sample_count INTEGER,
  median_gpu_time_s REAL,
  mean_gpu_time_s REAL,
  min_gpu_time_s REAL,
  max_gpu_time_s REAL,
  correctness_status TEXT,
  raw_samples_path TEXT,
  raw_samples_sha256 TEXT,
  telemetry_pre_json TEXT,
  telemetry_post_json TEXT
);
CREATE TABLE IF NOT EXISTS artifacts (
  artifact_id TEXT PRIMARY KEY,
  experiment_id TEXT NOT NULL REFERENCES experiments(experiment_id),
  kind TEXT NOT NULL,
  path TEXT NOT NULL,
  sha256 TEXT NOT NULL,
  size_bytes INTEGER NOT NULL,
  UNIQUE(experiment_id, path)
);
"""


class ResultsDatabase:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.connection = sqlite3.connect(path)
        self.connection.row_factory = sqlite3.Row
        self.connection.executescript(SCHEMA)
        count = self.connection.execute("SELECT COUNT(*) FROM schema_info").fetchone()[0]
        if count == 0:
            self.connection.execute("INSERT INTO schema_info(version) VALUES (?)", (SCHEMA_VERSION,))
        self.connection.commit()

    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> "ResultsDatabase":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def insert(
        self,
        table: str,
        row: dict[str, Any],
        replace: bool = False,
        ignore: bool = False,
    ) -> None:
        allowed = {
            "experiments", "environments", "workloads", "implementations",
            "search_spaces", "policies", "runs", "measurements", "artifacts",
        }
        if table not in allowed:
            raise ValueError(f"unsupported table: {table}")
        columns = list(row)
        if replace and ignore:
            raise ValueError("replace and ignore are mutually exclusive")
        verb = "INSERT OR REPLACE" if replace else "INSERT OR IGNORE" if ignore else "INSERT"
        placeholders = ",".join("?" for _ in columns)
        sql = f"{verb} INTO {table} ({','.join(columns)}) VALUES ({placeholders})"
        values = [json.dumps(value, sort_keys=True) if isinstance(value, (dict, list)) else value for value in row.values()]
        self.connection.execute(sql, values)
        self.connection.commit()

    def query(self, sql: str, parameters: Iterable[Any] = ()) -> list[sqlite3.Row]:
        return list(self.connection.execute(sql, tuple(parameters)))
