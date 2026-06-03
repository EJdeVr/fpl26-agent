from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Mapping


TEMPORARY_SETUP_WNS_TARGET_PARAM = "temporary_setup_wns_target_ns"
TEMPORARY_SETUP_WNS_TARGET_MIN_NS = -20.0
TEMPORARY_SETUP_WNS_TARGET_MAX_NS = -0.01
TEMPORARY_SETUP_WNS_TARGET_SOURCE_PARAM = "temporary_setup_wns_target_source"
TEMPORARY_SETUP_WNS_TARGET_SOURCE_NONE = "none"
TEMPORARY_SETUP_WNS_TARGET_SOURCE_REQUESTED = "planner_requested"
TEMPORARY_SETUP_WNS_TARGET_SOURCE_AUTO_POSITIVE_WNS_DEFAULT = (
    "auto_positive_wns_default"
)
DEFAULT_POSITIVE_WNS_TEMPORARY_TARGET_NS = -0.2
TEMPORARY_CLOCK_PERIOD_MAX_NS = 100.0
TEMPORARY_CLOCK_EPSILON_NS = 0.000001


@dataclass(frozen=True)
class EffectiveTemporarySetupWnsTarget:
    target_ns: float | None
    source: str


@dataclass(frozen=True)
class TemporaryTimingConstraint:
    clock_name: str
    requested_setup_wns_target_ns: float
    original_period_ns: float
    original_setup_wns_ns: float
    temporary_period_ns: float

    def to_session_dict(self) -> dict[str, object]:
        return {
            "clock_name": self.clock_name,
            "requested_setup_wns_target_ns": self.requested_setup_wns_target_ns,
            "original_period_ns": self.original_period_ns,
            "original_setup_wns_ns": self.original_setup_wns_ns,
            "temporary_period_ns": self.temporary_period_ns,
        }


def normalize_temporary_setup_wns_target(value: object) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("invalid_temporary_setup_wns_target")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("invalid_temporary_setup_wns_target")
    if not (
        TEMPORARY_SETUP_WNS_TARGET_MIN_NS
        <= result
        <= TEMPORARY_SETUP_WNS_TARGET_MAX_NS
    ):
        raise ValueError("invalid_temporary_setup_wns_target")
    return result


def resolve_effective_temporary_setup_wns_target(
    *,
    requested_target_ns: float | None,
    snapshot: object,
) -> EffectiveTemporarySetupWnsTarget:
    if requested_target_ns is not None:
        return EffectiveTemporarySetupWnsTarget(
            target_ns=requested_target_ns,
            source=TEMPORARY_SETUP_WNS_TARGET_SOURCE_REQUESTED,
        )
    metrics = _snapshot_metrics(snapshot)
    original_setup_wns_ns = _finite_number(
        _metric_value(metrics, "wns_ns"),
        "wns_ns",
    )
    if original_setup_wns_ns > 0.0:
        return EffectiveTemporarySetupWnsTarget(
            target_ns=DEFAULT_POSITIVE_WNS_TEMPORARY_TARGET_NS,
            source=TEMPORARY_SETUP_WNS_TARGET_SOURCE_AUTO_POSITIVE_WNS_DEFAULT,
        )
    return EffectiveTemporarySetupWnsTarget(
        target_ns=None,
        source=TEMPORARY_SETUP_WNS_TARGET_SOURCE_NONE,
    )


def build_temporary_timing_constraint(
    *,
    target_setup_wns_ns: float | None,
    snapshot: object,
    contest_clock: str,
) -> TemporaryTimingConstraint | None:
    if target_setup_wns_ns is None:
        return None
    metrics = _snapshot_metrics(snapshot)
    original_period_ns = _finite_positive_number(
        _metric_value(metrics, "period_ns"),
        "period_ns",
    )
    original_setup_wns_ns = _finite_number(
        _metric_value(metrics, "wns_ns"),
        "wns_ns",
    )
    if abs(target_setup_wns_ns - original_setup_wns_ns) <= TEMPORARY_CLOCK_EPSILON_NS:
        return None
    temporary_period_ns = original_period_ns + (
        target_setup_wns_ns - original_setup_wns_ns
    )
    if not math.isfinite(temporary_period_ns) or temporary_period_ns <= 0.0:
        raise ValueError("invalid_temporary_clock_period")
    if temporary_period_ns > TEMPORARY_CLOCK_PERIOD_MAX_NS:
        raise ValueError("invalid_temporary_clock_period")
    clock_name = str(contest_clock).strip()
    if not clock_name:
        raise ValueError("invalid_temporary_clock_name")
    return TemporaryTimingConstraint(
        clock_name=clock_name,
        requested_setup_wns_target_ns=target_setup_wns_ns,
        original_period_ns=original_period_ns,
        original_setup_wns_ns=original_setup_wns_ns,
        temporary_period_ns=temporary_period_ns,
    )


def null_temporary_timing_constraint() -> None:
    return None


def _snapshot_metrics(snapshot: object) -> object:
    metrics = getattr(snapshot, "metrics", None)
    if metrics is not None:
        return metrics
    if isinstance(snapshot, Mapping):
        metrics = snapshot.get("metrics")
        if metrics is not None:
            return metrics
    raise ValueError("missing_snapshot_metrics")


def _metric_value(metrics: object, name: str) -> object:
    if isinstance(metrics, Mapping):
        return metrics.get(name)
    return getattr(metrics, name, None)


def _finite_positive_number(value: object, field_name: str) -> float:
    result = _finite_number(value, field_name)
    if result <= 0.0:
        raise ValueError(f"invalid_{field_name}")
    return result


def _finite_number(value: object, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"invalid_{field_name}")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"invalid_{field_name}")
    return result
