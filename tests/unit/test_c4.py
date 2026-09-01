from __future__ import annotations

import unittest

from runner.reduce_harness.c4 import BOUNDARY_WORKLOADS, WORKLOADS, dispatch_selection, gate, needs_extension


class C4Tests(unittest.TestCase):
    def test_frozen_dispatch_boundaries(self) -> None:
        self.assertEqual(dispatch_selection("Dispatch_D2_Frozen", 1024), ("Extended_large_best", "n_le_1024"))
        self.assertEqual(dispatch_selection("Dispatch_D2_Frozen", 1025), ("CUB_Default", "n_gt_1024"))
        self.assertEqual(dispatch_selection("Dispatch_D3_Frozen", 4096), ("CUB_Default", "1024_lt_n_le_4096"))
        self.assertEqual(dispatch_selection("Dispatch_D3_Frozen", 4097), ("Official_leader", "n_gt_4096"))
        self.assertIn(1024, BOUNDARY_WORKLOADS)
        self.assertIn(4096, BOUNDARY_WORKLOADS)

    def test_gate_requires_all_conditions(self) -> None:
        candidate = {"core_gm_vs_fast_track": 1.02, "core_excluding_2p10_gm_vs_fast_track": 1.01, "stable_regressions": [], "boundary_status": {"status": "PASS"}}
        self.assertTrue(gate(candidate, 5, True)["confirmed"])
        candidate["boundary_status"] = {"status": "STABLE_REGRESSION_CLIFF"}
        self.assertFalse(gate(candidate, 5, True)["confirmed"])

    def test_gray_zone_extension_is_not_result_beautification(self) -> None:
        analysis = {name: {"core_gm_vs_fast_track": 1.01, "per_n": {str(n): {"vs_fast_track": {"geometric_mean_ratio": 1.02}} for n in WORKLOADS}} for name in ("d2", "d3")}
        self.assertTrue(needs_extension(analysis))


if __name__ == "__main__":
    unittest.main()
