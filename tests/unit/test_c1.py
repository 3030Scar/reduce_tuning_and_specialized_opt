from __future__ import annotations

import unittest

from runner.reduce_harness.c1 import DIAGNOSTIC_SIZES, analyze_diagnostic, diagnostic_policy_manifest


class C1ProtocolTests(unittest.TestCase):
    def test_workload_and_policy_sets_match_decision_bounds(self) -> None:
        self.assertEqual(len(DIAGNOSTIC_SIZES), 26)
        self.assertEqual(len(set(DIAGNOSTIC_SIZES)), 26)
        self.assertEqual({4095, 4096, 4097}.intersection(DIAGNOSTIC_SIZES), {4095, 4096, 4097})
        policies = diagnostic_policy_manifest()
        self.assertEqual(len(policies), 7)
        self.assertLessEqual(len(policies), 8)
        self.assertEqual(len({item["name"] for item in policies}), len(policies))

    def test_policy_sensitive_classification_uses_oracle_and_gap(self) -> None:
        policies = diagnostic_policy_manifest()
        labels = [item["name"] for item in policies]
        rounds = []
        for round_index in range(3):
            values = {}
            for label in labels:
                values[label] = {}
                for n in DIAGNOSTIC_SIZES:
                    time_s = 1e-4
                    if label == "Fast_Track_Strong_CUB":
                        time_s = 1e-4 / 1.005
                    if label == "Official_small_best":
                        time_s = 1e-4 / 1.03
                    values[label][str(n)] = {"median_gpu_time_s": time_s, "status": "SUCCESS", "sample_count": 50}
            rounds.append({"round": round_index + 1, "values": values})
        core = {"per_n": {str(n): {"full_observed_oracle_speedup": 1.03} for n in DIAGNOSTIC_SIZES}}
        result = analyze_diagnostic(rounds, policies, core)
        self.assertTrue(all(value == "POLICY_SENSITIVE" for value in (row["classification"] for row in result["per_n"].values())))


if __name__ == "__main__":
    unittest.main()
