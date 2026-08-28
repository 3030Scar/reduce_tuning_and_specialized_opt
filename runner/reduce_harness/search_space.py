from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .identity import content_id


@dataclass(frozen=True)
class SearchSpaceSpec:
    name: str
    stage: str
    parameters: dict[str, Any]
    constraints: tuple[str, ...] = ()

    @property
    def id(self) -> str:
        return content_id(
            "search", {
                "name": self.name,
                "stage": self.stage,
                "parameters": self.parameters,
                "constraints": self.constraints,
            }
        )
