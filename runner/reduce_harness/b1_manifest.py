from __future__ import annotations

import hashlib
import itertools
import json
import math
import random
import statistics
from collections import Counter
from pathlib import Path
from typing import Any, Iterable


ALGORITHM = "cub.bench.reduce.sum"
CORE_SIZES = [1 << power for power in range(8, 29, 2)]
OFFICIAL_ANCHORS = [1 << power for power in (16, 20, 24, 28)]
SIZE_BUCKETS = {
    "small": [1 << power for power in (8, 10, 12, 14)],
    "medium": [1 << power for power in (16, 18, 20, 22)],
    "large": [1 << power for power in (24, 26, 28)],
}
SHARD_SIZE = 64
PASS1_SEED = 2026083001
PASS2_SEED = 2026083002


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def canonical_hash(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def parse_label(label: str) -> dict[str, int]:
    fields = {}
    for item in label.split("."):
        name, value = item.split("_", 1)
        fields[name] = int(value)
    return {
        "label": label,
        "ipt": fields["ipt"],
        "tpb": fields["tpb"],
        "ipv_pow2": fields["ipv"],
        "vec": 1 << fields["ipv"],
    }


def resolved_fp32_policy(candidate: dict[str, Any], max_smem_per_block: int = 49152) -> dict[str, int]:
    ipt = int(candidate["ipt"])
    nominal_tpb = int(candidate["tpb"])
    # Exact pinned cub::detail::scale_mem_bound semantics for sizeof(float)==4.
    resolved_tpb_limit = math.ceil((max_smem_per_block // (4 * ipt)) / 32) * 32
    return {
        "tpb": min(nominal_tpb, resolved_tpb_limit),
        "ipt": ipt,
        "vec": int(candidate["vec"]),
    }


def load_official_candidates(build_dir: Path, source_path: Path) -> dict[str, Any]:
    scripts = source_path.parents[4] / "benchmarks" / "scripts"
    # source_path is <cccl>/cub/benchmarks/bench/reduce/sum.cu.
    scripts = source_path.parents[4] / "benchmarks" / "scripts"
    if not scripts.exists():
        scripts = source_path.parents[5] / "benchmarks" / "scripts"
    import importlib.util
    cwd = Path.cwd()
    try:
        import os

        os.chdir(build_dir)
        config_path = scripts / "cccl" / "bench" / "config.py"
        spec = importlib.util.spec_from_file_location("pinned_cccl_bench_config", config_path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"unable to load pinned config module: {config_path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        config = module.Config()
        ranges = config.benchmarks[ALGORITHM]
        points = [
            [
                (range_spec.label, value)
                for value in range(range_spec.low, range_spec.high, range_spec.step)
            ]
            for range_spec in ranges
        ]
        labels = [
            ".".join(f"{name}_{value}" for name, value in combination)
            for combination in itertools.product(*points)
        ]
        expected_by_config = config.variant_space_size(ALGORITHM)
    finally:
        os.chdir(cwd)

    candidates = []
    for label in sorted(labels):
        candidate = parse_label(label)
        candidate["resolved_fp32"] = resolved_fp32_policy(candidate)
        candidates.append(candidate)
    source_text = source_path.read_text(encoding="utf-8")
    range_lines = [line.strip() for line in source_text.splitlines() if "%RANGE%" in line]
    manifest = {
        "algorithm": ALGORITHM,
        "candidate_count": len(candidates),
        "config_variant_space_size": expected_by_config,
        "source_path": source_path.as_posix(),
        "source_sha256": hashlib.sha256(source_path.read_bytes()).hexdigest(),
        "source_range_lines": range_lines,
        "candidates": candidates,
    }
    manifest["candidate_manifest_hash"] = canonical_hash(manifest)
    return manifest


def make_shards(labels: Iterable[str], seed: int, shard_size: int = SHARD_SIZE) -> dict[str, Any]:
    ordered = list(labels)
    random.Random(seed).shuffle(ordered)
    shards = [ordered[index : index + shard_size] for index in range(0, len(ordered), shard_size)]
    result = {
        "shuffle_seed": seed,
        "shard_size": shard_size,
        "shard_count": len(shards),
        "shards": [
            {"shard_index": index + 1, "labels": shard}
            for index, shard in enumerate(shards)
        ],
        "candidate_to_shard": {
            label: index + 1 for index, shard in enumerate(shards) for label in shard
        },
    }
    result["shard_manifest_hash"] = canonical_hash(result)
    return result


def geometric_mean(values: Iterable[float]) -> float:
    values = list(values)
    if not values or any(value <= 0.0 for value in values):
        raise ValueError("geometric mean requires positive values")
    return math.exp(statistics.mean(math.log(value) for value in values))


def nvidia_weights(count: int) -> list[float]:
    least_importance = 0.6
    most_importance = 0.999
    begin = -math.log(1.0 - least_importance)
    end = -math.log(1.0 - most_importance)
    step = (end - begin) / count
    raw = [1.0 - math.exp(-(begin + index * step)) for index in range(count)]
    total = sum(raw)
    return [value / total for value in raw]


def score_candidate(
    candidate_times: dict[str, float], default_times: dict[str, float]
) -> dict[str, Any]:
    speedups = {
        str(n): float(default_times[str(n)]) / float(candidate_times[str(n)])
        for n in CORE_SIZES
    }
    global_score = geometric_mean(speedups.values())
    regime_scores = {
        name: geometric_mean(speedups[str(n)] for n in sizes)
        for name, sizes in SIZE_BUCKETS.items()
    }
    weights = nvidia_weights(len(OFFICIAL_ANCHORS))
    native_score = sum(
        weights[index] * speedups[str(n)]
        for index, n in enumerate(OFFICIAL_ANCHORS)
    )
    return {
        "per_n_speedup": speedups,
        "score_project_global": global_score,
        "score_nvidia_native": native_score,
        "reconstructed_from_exact_measurements": True,
        "regime_scores": regime_scores,
    }


def top_labels(rows: list[dict[str, Any]], key: str, count: int) -> list[str]:
    return [row["label"] for row in sorted(rows, key=lambda row: row[key], reverse=True)[:count]]


def competitive_pool(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        return {"labels": [], "within_1pct_count": 0, "within_1pct_retained": 0, "sources": {}}
    selected: set[str] = set()
    sources: dict[str, list[str]] = {}

    sources["project_global_top32"] = top_labels(rows, "score_project_global", 32)
    for bucket in SIZE_BUCKETS:
        key = f"score_{bucket}"
        sources[f"{bucket}_top12"] = top_labels(rows, key, 12)
    for n in CORE_SIZES:
        key = f"speedup_{n}"
        sources[f"N_{n}_top5"] = top_labels(rows, key, 5)
    for labels in sources.values():
        selected.update(labels)

    leader = max(float(row["score_project_global"]) for row in rows)
    within = sorted(
        [row for row in rows if float(row["score_project_global"]) >= leader * 0.99],
        key=lambda row: float(row["score_project_global"]),
        reverse=True,
    )
    retained = [row["label"] for row in within[:256]]
    sources["within_1pct"] = retained
    selected.update(retained)
    return {
        "labels": sorted(selected),
        "within_1pct_count": len(within),
        "within_1pct_retained": len(retained),
        "sources": sources,
    }


def _average_ranks(labels: list[str], scores: dict[str, float]) -> dict[str, float]:
    ordered = sorted(labels, key=lambda label: (-scores[label], label))
    ranks: dict[str, float] = {}
    index = 0
    while index < len(ordered):
        end = index + 1
        while end < len(ordered) and scores[ordered[end]] == scores[ordered[index]]:
            end += 1
        average = ((index + 1) + end) / 2.0
        for label in ordered[index:end]:
            ranks[label] = average
        index = end
    return ranks


def spearman_rank_correlation(
    labels: Iterable[str], first: dict[str, float], second: dict[str, float]
) -> float:
    labels = list(labels)
    rank_a = _average_ranks(labels, first)
    rank_b = _average_ranks(labels, second)
    values_a = [rank_a[label] for label in labels]
    values_b = [rank_b[label] for label in labels]
    mean_a = statistics.mean(values_a)
    mean_b = statistics.mean(values_b)
    numerator = sum((a - mean_a) * (b - mean_b) for a, b in zip(values_a, values_b))
    denominator = math.sqrt(
        sum((a - mean_a) ** 2 for a in values_a)
        * sum((b - mean_b) ** 2 for b in values_b)
    )
    return numerator / denominator if denominator else 1.0


def jaccard_top_k(first: dict[str, float], second: dict[str, float], k: int) -> float:
    first_set = set(sorted(first, key=lambda label: (-first[label], label))[:k])
    second_set = set(sorted(second, key=lambda label: (-second[label], label))[:k])
    union = first_set | second_set
    return len(first_set & second_set) / len(union) if union else 1.0


def percentile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    low = math.floor(position)
    high = math.ceil(position)
    if low == high:
        return ordered[low]
    fraction = position - low
    return ordered[low] * (1.0 - fraction) + ordered[high] * fraction


def score_distribution(rows: list[dict[str, Any]], key: str) -> dict[str, Any]:
    values = [float(row[key]) for row in rows]
    return {
        "min": min(values),
        "p1": percentile(values, 0.01),
        "p5": percentile(values, 0.05),
        "p10": percentile(values, 0.10),
        "median": percentile(values, 0.50),
        "p90": percentile(values, 0.90),
        "p95": percentile(values, 0.95),
        "p99": percentile(values, 0.99),
        "max": max(values),
        "default_relative_win_count": sum(value > 1.0 for value in values),
        "default_relative_loss_count": sum(value < 1.0 for value in values),
        "default_relative_tie_count": sum(value == 1.0 for value in values),
    }


def parameter_concentration(rows: list[dict[str, Any]], fraction: float) -> dict[str, Any]:
    count = max(1, math.ceil(len(rows) * fraction))
    selected = sorted(rows, key=lambda row: row["score_project_global"], reverse=True)[:count]
    return {
        "count": count,
        "tpb_frequency": dict(sorted(Counter(str(row["tpb"]) for row in selected).items())),
        "ipt_frequency": dict(sorted(Counter(str(row["ipt"]) for row in selected).items())),
        "vec_frequency": dict(sorted(Counter(str(row["vec"]) for row in selected).items())),
        "tpb_x_ipt_distribution": dict(
            sorted(Counter(str(int(row["resolved_tpb"]) * int(row["resolved_ipt"])) for row in selected).items())
        ),
    }


def boundary_hits(rows: list[dict[str, Any]], ranking_key: str, top_count: int = 20) -> dict[str, Any]:
    selected = sorted(rows, key=lambda row: row[ranking_key], reverse=True)[:top_count]
    return {
        "top_count": len(selected),
        "tpb_128": sum(int(row["tpb"]) == 128 for row in selected),
        "tpb_1024": sum(int(row["tpb"]) == 1024 for row in selected),
        "ipt_7": sum(int(row["ipt"]) == 7 for row in selected),
        "ipt_24": sum(int(row["ipt"]) == 24 for row in selected),
        "vec_2": sum(int(row["vec"]) == 2 for row in selected),
        "vec_4": sum(int(row["vec"]) == 4 for row in selected),
        "labels": [row["label"] for row in selected],
    }
