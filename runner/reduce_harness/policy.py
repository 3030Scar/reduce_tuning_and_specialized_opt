from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from .identity import content_id


@dataclass(frozen=True)
class ReducePassPolicy:
    threads_per_block: int | None = None
    items_per_thread: int | None = None
    vec_size: int | None = None
    reduce_algorithm: str | None = None
    load_modifier: str | None = None


@dataclass(frozen=True)
class ReducePolicy:
    origin: str
    requested_policy: str
    resolved_policy: str | None = None
    multi_tile: ReducePassPolicy = ReducePassPolicy()
    single_tile: ReducePassPolicy = ReducePassPolicy()

    @property
    def id(self) -> str:
        return content_id("policy", self.as_dict())

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


CUB_DEFAULT_POLICY = ReducePolicy(origin="CUB_UPSTREAM", requested_policy="DEFAULT")
