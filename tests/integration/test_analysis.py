from pathlib import Path
import tempfile
import unittest

from analysis.load_results import load_smoke_summary
from runner.reduce_harness.storage import ResultsDatabase


class AnalysisIntegrationTests(unittest.TestCase):
    def test_empty_database_is_readable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "results.sqlite"
            with ResultsDatabase(path):
                pass
            self.assertEqual(load_smoke_summary(path), [])


if __name__ == "__main__":
    unittest.main()
