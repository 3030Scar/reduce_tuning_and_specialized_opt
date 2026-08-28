from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path


def load_smoke_summary(database_path: Path, experiment_id: str | None = None) -> list[dict]:
    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    where = "WHERE e.experiment_id = ?" if experiment_id else ""
    parameters = (experiment_id,) if experiment_id else ()
    rows = connection.execute(
        f"""
        SELECT e.experiment_id, e.status AS experiment_status, r.attempt AS run_attempt, w.n,
               m.median_gpu_time_s, m.sample_count, m.correctness_status,
               m.raw_samples_path, m.telemetry_pre_json, m.telemetry_post_json,
               env.fingerprint_json
        FROM measurements m
        JOIN runs r ON r.run_id = m.run_id
        JOIN experiments e ON e.experiment_id = r.experiment_id
        JOIN workloads w ON w.workload_id = m.workload_id
        JOIN environments env ON env.experiment_id = e.experiment_id
        {where}
        {"AND" if where else "WHERE"} r.attempt = (
          SELECT MAX(r2.attempt) FROM runs r2
          WHERE r2.experiment_id = r.experiment_id
        )
        ORDER BY e.created_at, w.n
        """,
        parameters,
    ).fetchall()
    connection.close()
    result = []
    for row in rows:
        item = dict(row)
        for key in ("telemetry_pre_json", "telemetry_post_json", "fingerprint_json"):
            item[key] = json.loads(item[key]) if item[key] else None
        result.append(item)
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("database", type=Path)
    parser.add_argument("--experiment-id")
    args = parser.parse_args()
    print(json.dumps(load_smoke_summary(args.database, args.experiment_id), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
