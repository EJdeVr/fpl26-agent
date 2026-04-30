from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class FanoutFeatures:
    fanout_hot_net_count: int
    fanout_cluster_score: float


def compute_fanout_features(
    nets: Sequence[Mapping[str, Any]],
    *,
    hot_fanout_min: int,
) -> FanoutFeatures:
    if hot_fanout_min < 0:
        raise ValueError("hot_fanout_min must be non-negative")
    hot_scores: list[float] = []
    for net in nets:
        fanout = _nonnegative_number(net.get("fanout"), "fanout")
        if fanout >= hot_fanout_min:
            hot_scores.append(_nonnegative_number(net.get("cluster_score", 0.0), "cluster_score"))
    if not hot_scores:
        return FanoutFeatures(0, 0.0)
    return FanoutFeatures(
        fanout_hot_net_count=len(hot_scores),
        fanout_cluster_score=sum(hot_scores) / len(hot_scores),
    )


def _nonnegative_number(value: Any, key: str) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError(f"Net field {key!r} must be a number")
    result = float(value)
    if result < 0.0:
        raise ValueError(f"Net field {key!r} must be non-negative")
    return result
