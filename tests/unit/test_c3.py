from __future__ import annotations

import unittest

from runner.reduce_harness.c3 import _material_gate, best_contiguous_dispatch


class C3DispatchTests(unittest.TestCase):
    def _rows(self) -> dict[int, dict[str, object]]:
        # This fixed synthetic matrix makes a two-policy contiguous split
        # unambiguous while keeping three same-protocol round observations.
        result: dict[int, dict[str, object]] = {}
        for n, default, fast, left, right in (
            (256, 100.0, 100.0, 90.0, 120.0),
            (1024, 100.0, 100.0, 90.0, 120.0),
            (4096, 100.0, 100.0, 120.0, 95.0),
            (262144, 100.0, 100.0, 120.0, 95.0),
        ):
            result[n] = {"per_policy": {label: {"time_s": time, "round_times_s": [time, time, time]} for label, time in {"CUB_Default": default, "Fast_Track_Strong_CUB": fast, "Left": left, "Right": right}.items()}}
        return result

    def test_contiguous_selector_and_material_gate(self) -> None:
        result = best_contiguous_dispatch(self._rows(), ["CUB_Default", "Fast_Track_Strong_CUB", "Left", "Right"], [256, 1024, 4096, 262144], 2)
        self.assertEqual([item["policy"] for item in result["segments"]], ["Left", "Right"])
        self.assertGreater(result["gm_vs_fast_track"], 1.01)
        self.assertTrue(_material_gate(result)["material"])

    def test_unstable_single_round_regression_is_not_stable_regression(self) -> None:
        result = best_contiguous_dispatch(self._rows(), ["CUB_Default", "Fast_Track_Strong_CUB", "Left", "Right"], [256, 1024, 4096, 262144], 2)
        result["per_n_contribution"][0]["round_speedups_vs_fast_track"] = [1.0, 0.8, 1.0]
        self.assertTrue(_material_gate(result)["conditions"]["no_stable_per_n_regression_over_1pct"])


if __name__ == "__main__":
    unittest.main()
