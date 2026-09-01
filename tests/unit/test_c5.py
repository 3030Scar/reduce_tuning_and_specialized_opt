from __future__ import annotations
import unittest
from runner.reduce_harness.c5 import OFFSETS, SIZES, analyze_discovery
class C5Tests(unittest.TestCase):
    def test_frozen_workload_dimensions(self) -> None:
        self.assertEqual(SIZES, (2**20, 2**24, 2**28)); self.assertEqual(OFFSETS, (0, 1, 2, 3))
    def test_discovery_does_not_select_non_anomaly(self) -> None:
        values = {}
        for n in SIZES:
            for offset in OFFSETS:
                for policy in ("CUB_Default", "Fast_Track_Strong_CUB"):
                    values[f"n{n}_o{offset}_{policy}"] = {"median_gpu_time_s": 1.0}
        matrix, candidates = analyze_discovery({"values": values})
        self.assertEqual(len(matrix), 12); self.assertEqual(candidates, [])
if __name__ == "__main__": unittest.main()
