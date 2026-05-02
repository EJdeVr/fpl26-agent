from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from fpl26_agent.config import DesignScaleThresholds
from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.types import DesignScale


@dataclass(frozen=True)
class BaselineFeatures:
    benchmark_id: str
    design_scale: DesignScale
    lut_count: int
    ff_count: int
    dsp_count: int
    bram_count: int
    uram_count: int
    contest: ContestClockMetrics


def bucket_design_scale(
    *,
    lut_count: int,
    ff_count: int,
    thresholds: DesignScaleThresholds,
) -> DesignScale:
    size = lut_count + ff_count
    if size < thresholds.small_lut_ff_max:
        return DesignScale.SMALL
    if size < thresholds.medium_lut_ff_max:
        return DesignScale.MEDIUM
    if size < thresholds.large_lut_ff_max:
        return DesignScale.LARGE
    return DesignScale.HUGE


def build_baseline_features(
    *,
    benchmark_id: str,
    contest: ContestClockMetrics,
    worker_features: Mapping[str, Any],
    scale_thresholds: DesignScaleThresholds,
) -> BaselineFeatures:
    lut_count = _nonnegative_int(worker_features, "lut_count")
    ff_count = _nonnegative_int(worker_features, "ff_count")
    return BaselineFeatures(
        benchmark_id=benchmark_id,
        design_scale=bucket_design_scale(
            lut_count=lut_count,
            ff_count=ff_count,
            thresholds=scale_thresholds,
        ),
        lut_count=lut_count,
        ff_count=ff_count,
        dsp_count=_nonnegative_int(worker_features, "dsp_count"),
        bram_count=_nonnegative_int(worker_features, "bram_count"),
        uram_count=_nonnegative_int(worker_features, "uram_count"),
        contest=contest,
    )


def _nonnegative_int(mapping: Mapping[str, Any], key: str) -> int:
    value = mapping.get(key)
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ValueError(f"Feature field {key!r} must be a non-negative integer")
    return value
