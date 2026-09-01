from __future__ import annotations

import unittest

from runner.reduce_harness.b1_manifest import (
    CORE_SIZES,
    competitive_pool,
    jaccard_top_k,
    make_shards,
    nvidia_weights,
    parse_label,
    resolved_fp32_policy,
    score_candidate,
    spearman_rank_correlation,
)


class B1ManifestTests(unittest.TestCase):
    def test_label_and_fp32_resolution(self) -> None:
        candidate = parse_label("ipt_24.tpb_1024.ipv_2")
        self.assertEqual(candidate["vec"], 4)
        self.assertEqual(
            resolved_fp32_policy(candidate), {"tpb": 512, "ipt": 24, "vec": 4}
        )

    def test_shards_are_deterministic_and_complete(self) -> None:
        labels = [f"ipt_7.tpb_{128 + 32 * index}.ipv_1" for index in range(129)]
        first = make_shards(labels, 1234)
        second = make_shards(labels, 1234)
        self.assertEqual(first, second)
        self.assertEqual(first["shard_count"], 3)
        flattened = [label for shard in first["shards"] for label in shard["labels"]]
        self.assertCountEqual(flattened, labels)

    def test_scoring_names_and_nvidia_weighting(self) -> None:
        candidate = {str(n): 1.0 for n in CORE_SIZES}
        default = {str(n): 2.0 for n in CORE_SIZES}
        score = score_candidate(candidate, default)
        self.assertAlmostEqual(score["score_project_global"], 2.0)
        self.assertAlmostEqual(score["score_nvidia_native"], 2.0)
        self.assertAlmostEqual(sum(nvidia_weights(4)), 1.0)
        self.assertTrue(score["reconstructed_from_exact_measurements"])

    def test_competitive_pool_union_and_cap(self) -> None:
        rows = []
        for index in range(300):
            row = {
                "label": f"candidate_{index:03d}",
                "score_project_global": 1.0 - index * 0.00001,
                "score_small": 1.0 - index * 0.00002,
                "score_medium": 1.0 - index * 0.00003,
                "score_large": 1.0 - index * 0.00004,
            }
            for n in CORE_SIZES:
                row[f"speedup_{n}"] = 1.0 - index * 0.00005
            rows.append(row)
        pool = competitive_pool(rows)
        self.assertEqual(pool["within_1pct_count"], 300)
        self.assertEqual(pool["within_1pct_retained"], 256)
        self.assertGreaterEqual(len(pool["labels"]), 256)

    def test_rank_stability(self) -> None:
        first = {"a": 3.0, "b": 2.0, "c": 1.0}
        same = {"a": 30.0, "b": 20.0, "c": 10.0}
        reverse = {"a": 1.0, "b": 2.0, "c": 3.0}
        self.assertAlmostEqual(spearman_rank_correlation(first, first, same), 1.0)
        self.assertAlmostEqual(spearman_rank_correlation(first, first, reverse), -1.0)
        self.assertAlmostEqual(jaccard_top_k(first, reverse, 2), 1.0 / 3.0)


if __name__ == "__main__":
    unittest.main()
