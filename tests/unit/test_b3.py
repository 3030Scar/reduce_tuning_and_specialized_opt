from __future__ import annotations

import unittest

from runner.reduce_harness.b3 import _candidate, _e2_finalists, _policy, e1_candidates


class B3ManifestTests(unittest.TestCase):
    def test_e1_declared_cartesian_count_and_tied_passes(self) -> None:
        candidates = e1_candidates()
        self.assertEqual(len(candidates), 120)
        self.assertEqual(len({candidate["label"] for candidate in candidates}), 120)
        self.assertTrue(all(candidate["multi_tile"] == candidate["single_tile"] for candidate in candidates))

    def test_e2_union_is_bounded_and_keeps_regime_winners(self) -> None:
        rows = []
        for index in range(24):
            row = {"label": f"candidate_{index:02d}", "score_project_global": 1.2 - index / 1000}
            row.update({f"score_{name}": 1.0 - index / 1000 for name in ("small", "medium", "large")})
            rows.append(row)
        rows[20]["score_small"] = 2.0
        rows[21]["score_medium"] = 2.0
        rows[22]["score_large"] = 2.0
        finalists = _e2_finalists(rows)
        self.assertLessEqual(len(finalists), 16)
        self.assertTrue({"candidate_20", "candidate_21", "candidate_22"}.issubset(finalists))

    def test_pass_aware_label_includes_both_policies(self) -> None:
        multi = _policy(512, 8, 2, "WARP_REDUCTIONS", "LOAD_DEFAULT")
        single = _policy(64, 8, 2, "WARP_REDUCTIONS", "LOAD_DEFAULT")
        candidate = _candidate(multi, single, origin="test")
        self.assertIn("multi.", candidate["label"])
        self.assertIn("single.", candidate["label"])
        self.assertNotEqual(candidate["multi_tile"], candidate["single_tile"])


if __name__ == "__main__":
    unittest.main()
