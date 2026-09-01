from __future__ import annotations

import unittest

from runner.reduce_harness.c2 import INITIAL_ROUNDS, MAX_ROUNDS, WORKLOADS, _aa_envelope_for_workload, gate_outcome, policy_manifest


class C2Tests(unittest.TestCase):
    def _per_n(self, oracle_class: str, oracle_speedup: float, fast_class: str = "SLOW", fast_speedup: float = 0.98) -> dict[str, object]:
        return {
            str(2**20): {
                "oracle_candidate_class": oracle_class,
                "oracle_candidate_speedup": oracle_speedup,
                "states": {
                    "FullObservedOracle_2p20": {"per_round_speedups": [oracle_speedup] * INITIAL_ROUNDS},
                    "Fast_Track_Strong_CUB": {"per_round_speedups": [fast_speedup] * MAX_ROUNDS},
                },
                "fast_track_class": fast_class,
            }
        }

    def test_manifest_is_exactly_three_frozen_states(self) -> None:
        manifest = policy_manifest()
        self.assertEqual([item["name"] for item in manifest], ["CUB_Default", "Fast_Track_Strong_CUB", "FullObservedOracle_2p20"])
        self.assertEqual(WORKLOADS, (1048576, 1048577))

    def test_fast_oracle_can_stop_after_five_rounds(self) -> None:
        outcome, expand = gate_outcome(self._per_n("FAST", 1.03), INITIAL_ROUNDS)
        self.assertEqual(outcome, "POLICY_SENSITIVE_CONFIRMED")
        self.assertFalse(expand)

    def test_same_oracle_requires_nine_round_confirmation(self) -> None:
        outcome, expand = gate_outcome(self._per_n("SAME", 1.0), INITIAL_ROUNDS)
        self.assertIsNone(outcome)
        self.assertTrue(expand)
        outcome, expand = gate_outcome(self._per_n("SAME", 1.0), MAX_ROUNDS)
        self.assertEqual(outcome, "TUNING_RESISTANT_CONFIRMED")
        self.assertFalse(expand)

    def test_non_core_control_uses_retained_global_envelope_only(self) -> None:
        guard = {"per_n_guard_envelopes": {"1048576": [0.99, 1.01]}, "global_guard_envelope": [0.98, 1.02]}
        self.assertEqual(_aa_envelope_for_workload(1048576, guard), ([0.99, 1.01], "C1_per_N_AAEnvelope"))
        self.assertEqual(_aa_envelope_for_workload(1048577, guard), ([0.98, 1.02], "C1_global_AAEnvelope_for_non_core_control"))


if __name__ == "__main__":
    unittest.main()
