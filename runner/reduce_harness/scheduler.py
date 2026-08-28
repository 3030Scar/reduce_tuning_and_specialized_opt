from __future__ import annotations

import random
from collections.abc import Sequence
from typing import TypeVar

T = TypeVar("T")


def randomized_order(items: Sequence[T], seed: int) -> list[T]:
    ordered = list(items)
    random.Random(seed).shuffle(ordered)
    return ordered
