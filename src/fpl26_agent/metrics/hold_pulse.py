from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class HoldPulseResult:
    hold_ok: bool
    pulse_width_ok: bool
    hold_wns_ns: float | None
    pulse_width_violations: int | None
