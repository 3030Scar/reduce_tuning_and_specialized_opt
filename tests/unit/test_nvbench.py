from pathlib import Path
import json
import struct
import tempfile
import unittest

from runner.reduce_harness.nvbench import (
    extract_measurements,
    extract_sample_records,
    load_jsonbin,
    run_nvbench,
)


class NvbenchParserTests(unittest.TestCase):
    def test_run_command_formats_list_axis_for_nvbench(self) -> None:
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as directory, patch("subprocess.run") as run:
            output = Path(directory) / "out.jsonbin"
            run_nvbench(Path("bench.exe"), output, [4096, 65536])

        command = run.call_args.args[0]
        self.assertEqual(command[-2:], ["--axis", "N=[4096,65536]"])

    def test_run_command_can_disable_nvbench_short_kernel_throttle_filter(self) -> None:
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as directory, patch("subprocess.run") as run:
            run_nvbench(Path("bench.exe"), Path(directory) / "out.jsonbin", [256], throttle_threshold=0)

        self.assertIn("--throttle-threshold", run.call_args.args[0])
        self.assertIn("0", run.call_args.args[0])

    def test_jsonbin_summary_parse_fixture(self) -> None:
        document = {
            "benchmarks": [{
                "states": [{
                    "axis_values": [{"name": "N", "value": 4096}],
                    "summaries": [
                        {"tag": "nv/cold/time/gpu/mean", "data": [{"name": "value", "type": "float64", "value": "1.25e-6"}]},
                        {"tag": "nv/cold/sample_size", "data": [{"name": "value", "type": "int64", "value": "12"}]}
                    ],
                }]
            }]
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.jsonbin"
            path.write_text(json.dumps(document), encoding="utf-8")
            rows = extract_measurements(load_jsonbin(path))
        self.assertEqual(rows[0]["N"], 4096)
        self.assertEqual(rows[0]["sample_count"], 12)
        self.assertAlmostEqual(rows[0]["median_gpu_time_s"], 1.25e-6)

    def test_extracts_little_endian_raw_sample_sidecar(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sidecar = root / "fixture.jsonbin-bin" / "0.bin"
            sidecar.parent.mkdir()
            sidecar.write_bytes(struct.pack("<3f", 1.0e-6, 2.0e-6, 3.0e-6))
            document = {
                "states": [{
                    "axis_values": [{"name": "N", "value": 256}],
                    "summaries": [{
                        "tag": "nv/json/bin:nv/cold/sample_times",
                        "data": [
                            {"name": "filename", "value": "fixture.jsonbin-bin\\0.bin"},
                            {"name": "size", "value": "3"},
                        ],
                    }],
                }]
            }
            manifest = root / "fixture.jsonbin"
            records = extract_sample_records(document, manifest)
        self.assertEqual(records[0]["N"], 256)
        self.assertEqual(len(records[0]["samples"]), 3)
        self.assertAlmostEqual(records[0]["samples"][1], 2.0e-6)


if __name__ == "__main__":
    unittest.main()
