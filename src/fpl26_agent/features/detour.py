from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class DetourFeatures:
    max_detour_ratio: float
    mean_detour_ratio_top10: float


def compute_detour_features(paths: Sequence[Mapping[str, Any]], *, top_n: int = 10) -> DetourFeatures:
    ratios = [_detour_ratio(path) for path in paths[:top_n]]
    if not ratios:
        return DetourFeatures(0.0, 0.0)
    return DetourFeatures(
        max_detour_ratio=max(ratios),
        mean_detour_ratio_top10=sum(ratios) / len(ratios),
    )


def _detour_ratio(path: Mapping[str, Any]) -> float:
    if "detour_ratio" in path:
        value = path["detour_ratio"]
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise ValueError("Path field 'detour_ratio' must be a number")
        result = float(value)
    else:
        actual = _positive_number(path.get("actual_length"), "actual_length")
        ideal = _positive_number(path.get("ideal_length"), "ideal_length")
        result = actual / ideal
    if result < 0.0:
        raise ValueError("Detour ratio must be non-negative")
    return result


def _positive_number(value: Any, key: str) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError(f"Path field {key!r} must be a number")
    result = float(value)
    if result <= 0.0:
        raise ValueError(f"Path field {key!r} must be positive")
    return result
