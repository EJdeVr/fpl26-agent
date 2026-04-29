from __future__ import annotations

import math


def contest_fmax_mhz(period_ns: float, wns_ns: float) -> float:
    period = _finite_float(period_ns, "period_ns")
    wns = _finite_float(wns_ns, "wns_ns")
    effective_period = period - wns
    if effective_period <= 0.0:
        raise ValueError(
            "Contest-clock effective period must be positive: "
            f"period_ns={period} wns_ns={wns}"
        )
    return 1000.0 / effective_period


def _finite_float(value: float, name: str) -> float:
    parsed = float(value)
    if not math.isfinite(parsed):
        raise ValueError(f"{name} must be finite")
    return parsed
