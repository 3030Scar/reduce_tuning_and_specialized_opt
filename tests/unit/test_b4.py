from __future__ import annotations

import unittest

from runner.reduce_harness.b4 import (
    RECOVERY_CAP_PER_N,
    analyze_dispatch,
    reconcile_selector_after_dispatch,
    recovery_candidates_for_n,
)


def retained(policy: dict, label: str) -> dict:
    candidate = {
        "label": label,
        "multi_tile": policy,
        "single_tile": policy,
        "policy_id": label,
        "origin": "test",
    }
    return {"label": label, "resolved_policy": policy, "adapter_candidate": candidate}


class B4ManifestTests(unittest.TestCase):
    def test_per_n_recovery_is_bounded_and_deterministic(self) -> None:
        official = {"tpb": 512, "ipt": 8, "vec": 2, "algorithm": "WARP_REDUCTIONS", "load": "LOAD_DEFAULT"}
        extended = {"tpb": 448, "ipt": 10, "vec": 1, "algorithm": "RAKING_COMMUTATIVE_ONLY", "load": "LOAD_LDG"}
        row = {
            "N": 1024,
            "official_top5": [retained(official, "o1"), retained({**official, "ipt": 9}, "o2")],
            "extended_top5": [retained(extended, "e1"), retained({**extended, "tpb": 480}, "e2")],
        }
        first = recovery_candidates_for_n(row)
        second = recovery_candidates_for_n(row)
        self.assertEqual(first, second)
        self.assertLessEqual(len(first), RECOVERY_CAP_PER_N)
        self.assertEqual(len({item["candidate"]["policy_id"] for item in first}), len(first))
        self.assertTrue(any(item["policy"]["algorithm"] == "RAKING_COMMUTATIVE_ONLY" for item in first))
        self.assertTrue(any("local_neighbor" in item["selection_reason"] for item in first))

    def test_phase_e_contradiction_falls_back_without_discarding_phase_c_evidence(self) -> None:
        selected = retained(
            {"tpb": 512, "ipt": 8, "vec": 1, "algorithm": "WARP_REDUCTIONS", "load": "LOAD_DEFAULT"},
            "selected",
        )["adapter_candidate"]
        final = {"per_n": {
            "1024": {"selected_policy": selected, "confirmed_speedup": 1.05, "used_default": False},
            "4096": {"selected_policy": {"kind": "CUB_Default"}, "confirmed_speedup": 1.0, "used_default": True},
        }}
        dispatch = {"per_n": {
            "1024": {"dispatch_vs_default": {"geometric_mean_ratio": 0.99, "direction_count": 2}},
            "4096": {"dispatch_vs_default": {"geometric_mean_ratio": 1.0, "direction_count": 0}},
        }}
        reconciled, changes = reconcile_selector_after_dispatch(final, dispatch)
        self.assertEqual(reconciled["per_n"]["1024"]["selected_policy"], {"kind": "CUB_Default"})
        self.assertEqual(reconciled["per_n"]["1024"]["phase_c_selected_policy"], selected)
        self.assertEqual(len(changes), 1)

    def test_nine_round_dispatch_requires_seven_directions(self) -> None:
        core_sizes = (2**8, 2**10, 2**12, 2**14, 2**16, 2**18, 2**20, 2**22, 2**24, 2**26, 2**28)
        final = {"per_n": {str(n): {
            "selected_policy": {"kind": "CUB_Default"}, "used_default": True,
        } for n in core_sizes}}
        records = []
        for ratio in [1.01] * 6 + [0.99] * 3:
            values = {
                key: {
                    "CUB_Default": {"median_gpu_time_s": 1.0},
                    "Workload_Aware_Dispatch_V1": {"median_gpu_time_s": 1.0 / ratio},
                    "Best_Single_Global": {"median_gpu_time_s": 1.0},
                }
                for key in final["per_n"]
            }
            records.append({"values": values})
        analysis = analyze_dispatch(records, final)
        self.assertEqual(
            analysis["per_n"]["1024"]["dispatch_vs_default"]["classification"],
            "SAME_OR_AMBIGUOUS",
        )
        self.assertIn("7/9", analysis["fast_same_slow_counts"]["rule"])
        self.assertEqual(analysis["outcome"], "WORKLOAD_AWARE_CUB_OPTIMIZATION_NOT_CONFIRMED")

    def test_nine_round_ambiguous_selected_policy_falls_back(self) -> None:
        selected = retained(
            {"tpb": 256, "ipt": 16, "vec": 4, "algorithm": "WARP_REDUCTIONS", "load": "LOAD_LDG"},
            "selected",
        )["adapter_candidate"]
        final = {"per_n": {
            "1024": {"selected_policy": selected, "confirmed_speedup": 1.1, "used_default": False},
        }}
        dispatch = {"per_n": {
            "1024": {"dispatch_vs_default": {
                "geometric_mean_ratio": 1.05,
                "direction_count": 6,
                "per_round": [1.1] * 6 + [1.0] * 3,
            }},
        }}
        reconciled, changes = reconcile_selector_after_dispatch(final, dispatch)
        self.assertTrue(reconciled["per_n"]["1024"]["used_default"])
        self.assertEqual(reconciled["per_n"]["1024"]["valid_rounds"], 9)
        self.assertEqual(len(changes), 1)


if __name__ == "__main__":
    unittest.main()
