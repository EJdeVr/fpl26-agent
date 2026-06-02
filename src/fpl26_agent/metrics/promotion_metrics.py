from __future__ import annotations

from dataclasses import dataclass

from fpl26_agent.metrics.contest_clock import ContestClockMetrics


NO_CONTEST_FMAX_GAIN = "no_contest_fmax_gain"
DEFAULT_FMAX_TOLERANCE_MHZ = 1e-6


@dataclass(frozen=True)
class PromotionMetricDelta:
    contest_before: ContestClockMetrics
    contest_after: ContestClockMetrics
    delta_fmax_mhz: float
    delta_wns_ns: float
    improved: bool
    neutral: bool
    rejection_reason: str | None = None


def compare_promotion_metrics(
    *,
    contest_before: ContestClockMetrics,
    contest_after: ContestClockMetrics,
    fmax_tolerance_mhz: float = DEFAULT_FMAX_TOLERANCE_MHZ,
) -> PromotionMetricDelta:
    """Compare candidate timing using contest-clock Fmax as the gain signal."""

    if contest_before.clock_name != contest_after.clock_name:
        raise ValueError(
            "Promotion metrics must compare the same contest clock: "
            f"{contest_before.clock_name!r} != {contest_after.clock_name!r}"
        )
    delta_fmax = contest_after.fmax_mhz - contest_before.fmax_mhz
    delta_wns = contest_after.wns_ns - contest_before.wns_ns
    improved = delta_fmax > fmax_tolerance_mhz
    neutral = abs(delta_fmax) <= fmax_tolerance_mhz
    return PromotionMetricDelta(
        contest_before=contest_before,
        contest_after=contest_after,
        delta_fmax_mhz=delta_fmax,
        delta_wns_ns=delta_wns,
        improved=improved,
        neutral=neutral,
        rejection_reason=None if improved or neutral else NO_CONTEST_FMAX_GAIN,
    )
