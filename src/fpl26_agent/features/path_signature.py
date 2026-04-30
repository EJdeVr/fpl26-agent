from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class PathSignatureFeatures:
    net_delay_fraction_top20_mean: float
    logic_delay_fraction_top20_mean: float
    shared_net_count_top20: int
    shared_cell_count_top20: int


def compute_path_signature(paths: Sequence[Mapping[str, Any]], *, top_n: int = 20) -> PathSignatureFeatures:
    selected = list(paths[:top_n])
    if not selected:
        return PathSignatureFeatures(0.0, 0.0, 0, 0)
    net_fractions = [_fraction(path.get("net_delay_fraction"), "net_delay_fraction") for path in selected]
    logic_fractions = [
        _fraction(path.get("logic_delay_fraction"), "logic_delay_fraction") for path in selected
    ]
    net_counts = _count_repeated_objects(selected, "nets")
    cell_counts = _count_repeated_objects(selected, "cells")
    return PathSignatureFeatures(
        net_delay_fraction_top20_mean=sum(net_fractions) / len(net_fractions),
        logic_delay_fraction_top20_mean=sum(logic_fractions) / len(logic_fractions),
        shared_net_count_top20=sum(1 for count in net_counts.values() if count > 1),
        shared_cell_count_top20=sum(1 for count in cell_counts.values() if count > 1),
    )


def _count_repeated_objects(paths: Sequence[Mapping[str, Any]], key: str) -> Counter[str]:
    counter: Counter[str] = Counter()
    for path in paths:
        values = path.get(key, ())
        if not isinstance(values, (list, tuple)):
            raise ValueError(f"Path field {key!r} must be a sequence")
        counter.update(str(value) for value in values)
    return counter


def _fraction(value: Any, key: str) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError(f"Path field {key!r} must be a number")
    result = float(value)
    if result < 0.0 or result > 1.0:
        raise ValueError(f"Path field {key!r} must be between 0 and 1")
    return result
