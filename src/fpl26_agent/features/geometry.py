from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class GeometryFeatures:
    path_spread_tiles_mean: float
    path_spread_tiles_max: float
    clock_region_span_mean: float
    hard_block_crossing_score: float
    block_endpoint_mix: Mapping[str, float]


def compute_geometry_features(paths: Sequence[Mapping[str, Any]]) -> GeometryFeatures:
    if not paths:
        return GeometryFeatures(0.0, 0.0, 0.0, 0.0, {})
    spreads = [_nonnegative_number(path.get("spread_tiles"), "spread_tiles") for path in paths]
    spans = [_nonnegative_number(path.get("clock_region_span", 0.0), "clock_region_span") for path in paths]
    crossings = [
        _nonnegative_number(path.get("hard_block_crossing", 0.0), "hard_block_crossing")
        for path in paths
    ]
    endpoint_counts: Counter[str] = Counter()
    for path in paths:
        endpoints = path.get("endpoint_blocks", ())
        if not isinstance(endpoints, (list, tuple)):
            raise ValueError("Path field 'endpoint_blocks' must be a sequence")
        endpoint_counts.update(str(value) for value in endpoints)
    endpoint_total = sum(endpoint_counts.values())
    block_mix = (
        {}
        if endpoint_total == 0
        else {
            key: count / endpoint_total
            for key, count in sorted(endpoint_counts.items())
        }
    )
    return GeometryFeatures(
        path_spread_tiles_mean=sum(spreads) / len(spreads),
        path_spread_tiles_max=max(spreads),
        clock_region_span_mean=sum(spans) / len(spans),
        hard_block_crossing_score=sum(crossings) / len(crossings),
        block_endpoint_mix=block_mix,
    )


def _nonnegative_number(value: Any, key: str) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError(f"Path field {key!r} must be a number")
    result = float(value)
    if result < 0.0:
        raise ValueError(f"Path field {key!r} must be non-negative")
    return result
