import math
import unittest

from analysis.statistics import bootstrap_mean_interval, summarize_ratios


class StatisticsTests(unittest.TestCase):
    def test_identical_ratios_have_degenerate_interval(self) -> None:
        summary = summarize_ratios([1.0] * 9, bootstrap_resamples=100, seed=7)
        self.assertEqual(summary["geometric_mean_ratio"], 1.0)
        self.assertEqual(summary["bootstrap_ratio_interval_95"], [1.0, 1.0])

    def test_bootstrap_is_over_supplied_independent_values(self) -> None:
        interval = bootstrap_mean_interval(
            [math.log(0.99), math.log(1.0), math.log(1.01)],
            resamples=200,
            seed=9,
        )
        self.assertLessEqual(interval[0], interval[1])


if __name__ == "__main__":
    unittest.main()
