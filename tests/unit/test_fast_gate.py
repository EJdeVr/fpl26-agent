from __future__ import annotations

import unittest

from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.validation.fast_gate import (
    FAST_GATE_TOOL_ERROR,
    HOLD_FAILED,
    PULSE_WIDTH_FAILED,
    ROUTE_NOT_CLEAN,
    evaluate_fast_gate,
    fast_gate_rejection_reason,
)


class FastGateDecisionTests(unittest.TestCase):
    def test_maps_route_hold_and_pulse_reason_codes(self) -> None:
        cases = [
            (_fast_gate(route_ok=False), ROUTE_NOT_CLEAN),
            (_fast_gate(hold_ok=False), HOLD_FAILED),
            (_fast_gate(pulse_width_ok=False), PULSE_WIDTH_FAILED),
            (_fast_gate(), None),
        ]
        for result, reason in cases:
            with self.subTest(reason=reason):
                self.assertEqual(fast_gate_rejection_reason(result), reason)

    def test_tool_error_fails_closed_with_stable_reason_code(self) -> None:
        class BrokenSession:
            def run_fast_gate(self):
                raise RuntimeError("tcl failed")

        decision = evaluate_fast_gate(BrokenSession())

        self.assertFalse(decision.ok)
        self.assertEqual(decision.rejection_reason, FAST_GATE_TOOL_ERROR)
        self.assertFalse(decision.fast_gate.ok)
        self.assertIn(FAST_GATE_TOOL_ERROR, decision.fast_gate.raw_line)


def _fast_gate(
    *,
    route_ok: bool = True,
    hold_ok: bool = True,
    pulse_width_ok: bool = True,
) -> FastGateResult:
    return FastGateResult(
        route_ok=route_ok,
        hold_pulse=HoldPulseResult(
            hold_ok=hold_ok,
            pulse_width_ok=pulse_width_ok,
            hold_wns_ns=0.01 if hold_ok else -0.01,
            pulse_width_violations=0 if pulse_width_ok else 1,
        ),
        raw_line="fixture",
    )


if __name__ == "__main__":
    unittest.main()
