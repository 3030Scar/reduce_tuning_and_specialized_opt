from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable

from .identity import content_id


@dataclass(frozen=True)
class Workload:
    n: int
    datatype: str = "FP32"
    operator: str = "SUM"
    init: float = 0.0
    layout: str = "1D_CONTIGUOUS"
    alignment: str = "DEFAULT"
    input_offset: int = 0
    input_distribution: str = "PERIODIC_EXACT_BINARY"
    input_seed: int = 0
    suite_tags: tuple[str, ...] = field(default_factory=tuple)

    @property
    def id(self) -> str:
        return content_id("workload", self.as_dict())

    def as_dict(self) -> dict[str, Any]:
        return {
            "N": self.n,
            "datatype": self.datatype,
            "operator": self.operator,
            "init": self.init,
            "layout": self.layout,
            "alignment": self.alignment,
            "input_offset": self.input_offset,
            "input_distribution": self.input_distribution,
            "input_seed": self.input_seed,
            "suite_tags": list(self.suite_tags),
        }


def workloads_from_config(config: dict[str, Any], subset: Iterable[int] | None = None) -> list[Workload]:
    sizes = list(subset) if subset is not None else [int(n) for n in config["sizes"]]
    tags = tuple(str(tag) for tag in config.get("suite_tags", []))
    return [Workload(n=n, suite_tags=tags) for n in sizes]
