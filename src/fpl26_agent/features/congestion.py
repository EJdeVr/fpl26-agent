from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class CongestionFeatures:
    congestion_score: float
    route_fragility_score: float


def compute_congestion_features(regions: Sequence[Mapping[str, Any]]) -> CongestionFeatures:
    if not regions:
        return CongestionFeatures(0.0, 0.0)
    congestion_values = [_bounded(region.get("congestion"), "congestion") for region in regions]
    fragility_values = [_bounded(region.get("route_fragility"), "route_fragility") for region in regions]
    return CongestionFeatures(
        congestion_score=sum(congestion_values) / len(congestion_values),
        route_fragility_score=max(fragility_values),
    )


def _bounded(value: Any, key: str) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError(f"Region field {key!r} must be a number")
    result = float(value)
    if result < 0.0 or result > 1.0:
        raise ValueError(f"Region field {key!r} must be between 0 and 1")
    return result
