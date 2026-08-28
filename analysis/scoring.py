from __future__ import annotations

import math
from collections.abc import Iterable


def geometric_mean(values: Iterable[float]) -> float:
    values = list(values)
    if not values or any(value <= 0 for value in values):
        raise ValueError("geometric mean requires non-empty positive values")
    return math.exp(sum(math.log(value) for value in values) / len(values))
