from __future__ import annotations

import math
import random
import statistics
from typing import Iterable


def percentile(values: list[float], probability: float) -> float:
    if not values:
        raise ValueError("percentile requires at least one value")
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    fraction = position - lower
    return ordered[lower] * (1.0 - fraction) + ordered[upper] * fraction


def bootstrap_mean_interval(
    values: Iterable[float], *, confidence: float = 0.95, resamples: int = 10_000, seed: int = 0
) -> list[float]:
    observed = list(values)
    if not observed:
        raise ValueError("bootstrap requires at least one value")
    generator = random.Random(seed)
    estimates = [
        statistics.mean(generator.choice(observed) for _ in observed)
        for _ in range(resamples)
    ]
    alpha = (1.0 - confidence) / 2.0
    return [percentile(estimates, alpha), percentile(estimates, 1.0 - alpha)]


def summarize_ratios(
    ratios: Iterable[float], *, bootstrap_resamples: int = 10_000, seed: int = 0
) -> dict[str, float | list[float]]:
    values = list(ratios)
    if not values or any(value <= 0.0 for value in values):
        raise ValueError("ratios must be positive and nonempty")
    logs = [math.log(value) for value in values]
    log_interval = bootstrap_mean_interval(logs, resamples=bootstrap_resamples, seed=seed)
    return {
        "geometric_mean_ratio": math.exp(statistics.mean(logs)),
        "median_ratio": statistics.median(values),
        "min_ratio": min(values),
        "max_ratio": max(values),
        "worst_absolute_deviation_from_1": max(abs(value - 1.0) for value in values),
        "round_to_round_log_stdev": statistics.stdev(logs) if len(logs) > 1 else 0.0,
        "bootstrap_log_mean_interval_95": log_interval,
        "bootstrap_ratio_interval_95": [math.exp(value) for value in log_interval],
    }
