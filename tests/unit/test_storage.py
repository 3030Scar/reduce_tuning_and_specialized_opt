from pathlib import Path
import tempfile
import unittest

from runner.reduce_harness.storage import ResultsDatabase


class StorageTests(unittest.TestCase):
    def test_schema_insert_and_query(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with ResultsDatabase(Path(directory) / "results.sqlite") as database:
                database.insert("experiments", {
                    "experiment_id": "exp_test", "stage": "P0", "status": "SUCCESS",
                    "manifest_path": "manifest.json", "created_at": "2026-01-01T00:00:00Z",
                })
                rows = database.query("SELECT status FROM experiments WHERE experiment_id=?", ("exp_test",))
                self.assertEqual(rows[0]["status"], "SUCCESS")
                tables = database.query("SELECT name FROM sqlite_master WHERE type='table'")
                names = {row["name"] for row in tables}
                self.assertTrue({"experiments", "environments", "workloads", "implementations", "search_spaces", "policies", "runs", "measurements", "artifacts"} <= names)


if __name__ == "__main__":
    unittest.main()
