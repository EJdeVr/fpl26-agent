from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.metrics.route_status import FastGateResult


ROUTE_NOT_CLEAN = "route_not_clean"
HOLD_FAILED = "hold_failed"
PULSE_WIDTH_FAILED = "pulse_width_failed"
FAST_GATE_TOOL_ERROR = "fast_gate_tool_error"


class FastGateRunner(Protocol):
    def run_fast_gate(self) -> FastGateResult:
        ...


@dataclass(frozen=True)
class FastGateDecision:
    fast_gate: FastGateResult
    ok: bool
    rejection_reason: str | None = None


def evaluate_fast_gate(vivado_session: FastGateRunner) -> FastGateDecision:
    """Run Vivado's fast gate and map its evidence to rejection reasons."""

    try:
        result = vivado_session.run_fast_gate()
    except Exception as exc:
        return FastGateDecision(
            fast_gate=_tool_error_fast_gate(exc),
            ok=False,
            rejection_reason=FAST_GATE_TOOL_ERROR,
        )
    reason = fast_gate_rejection_reason(result)
    return FastGateDecision(
        fast_gate=result,
        ok=reason is None,
        rejection_reason=reason,
    )


def fast_gate_rejection_reason(result: FastGateResult) -> str | None:
    if not result.route_ok:
        return ROUTE_NOT_CLEAN
    if not result.hold_ok:
        return HOLD_FAILED
    if not result.pulse_width_ok:
        return PULSE_WIDTH_FAILED
    return None


def _tool_error_fast_gate(exc: Exception) -> FastGateResult:
    return FastGateResult(
        route_ok=False,
        hold_pulse=HoldPulseResult(
            hold_ok=False,
            pulse_width_ok=False,
            hold_wns_ns=None,
            pulse_width_violations=None,
        ),
        raw_line=f"{FAST_GATE_TOOL_ERROR}: {exc}",
    )
