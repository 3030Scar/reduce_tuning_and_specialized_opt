import unittest

from runner.reduce_harness.thermal import find_p1_plateau, summarize_trace


def sample(elapsed: float, temperature: float) -> dict:
    return {
        "elapsed_seconds": elapsed,
        "fields": {
            "clocks.current.sm": {"status": "READABLE", "value": 2400.0},
            "clocks.current.memory": {"status": "READABLE", "value": 8001.0},
            "power.draw": {"status": "READABLE", "value": 80.0},
            "temperature.gpu": {"status": "READABLE", "value": temperature},
            "pstate": {"status": "READABLE", "value": "P0"},
        },
    }


class ThermalTests(unittest.TestCase):
    def test_plateau_rule_finds_stable_first_three_bins(self) -> None:
        samples = [sample(float(index), 60.0 + 0.05 * index) for index in range(40)]
        summary = summarize_trace(samples, 40.0)
        plateau = find_p1_plateau(samples, summary)
        self.assertIsNotNone(plateau)
        self.assertEqual(plateau["onset_seconds"], 0.0)

    def test_pstate_transition_rejects_window(self) -> None:
        samples = [sample(float(index), 60.0) for index in range(30)]
        samples[15]["fields"]["pstate"]["value"] = "P2"
        summary = summarize_trace(samples, 30.0)
        self.assertIsNone(find_p1_plateau(samples, summary))


if __name__ == "__main__":
    unittest.main()
