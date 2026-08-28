from pathlib import Path
import tempfile
import unittest

from runner.reduce_harness.config import deep_merge, load_config


class ConfigTests(unittest.TestCase):
    def test_load_json_compatible_yaml(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.yaml"
            path.write_text('{"name":"core","sizes":[1,2]}', encoding="utf-8")
            self.assertEqual(load_config(path)["sizes"], [1, 2])

    def test_deep_merge(self) -> None:
        self.assertEqual(deep_merge({"a": {"b": 1}}, {"a": {"c": 2}}), {"a": {"b": 1, "c": 2}})


if __name__ == "__main__":
    unittest.main()
