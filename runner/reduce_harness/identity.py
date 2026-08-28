from __future__ import annotations

import hashlib
import json
from typing import Any, Mapping


NON_SEMANTIC_KEYS = frozenset({"created_at", "started_at", "finished_at", "output_path"})


def semantic_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {
            str(key): semantic_value(item)
            for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))
            if str(key) not in NON_SEMANTIC_KEYS
        }
    if isinstance(value, (list, tuple)):
        return [semantic_value(item) for item in value]
    return value


def canonical_json(value: Any) -> str:
    return json.dumps(
        semantic_value(value), ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )


def content_id(prefix: str, value: Any, length: int = 16) -> str:
    digest = hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()
    return f"{prefix}_{digest[:length]}"


def experiment_id(manifest: Mapping[str, Any]) -> str:
    return content_id("exp", manifest)
