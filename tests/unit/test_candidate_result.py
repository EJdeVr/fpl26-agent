from __future__ import annotations

import unittest
from pathlib import Path

from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.types import (
    CandidateOutcome,
    CandidateResult,
    EquivalenceMode,
    EquivalenceOutcome,
)


class CandidateResultTests(unittest.TestCase):
    def test_baseline_candidate_result_carries_equivalence_fields(self) -> None:
        result = CandidateResult.baseline(
            checkpoint_path=Path("official_output.dcp"),
            contest_clock=ContestClockMetrics(
                clock_name="clk_fpl26contest",
                period_ns=4.0,
                wns_ns=-0.25,
                fmax_mhz=235.294118,
                path_group="clk_fpl26contest",
            ),
            fast_gate=FastGateResult(
                route_ok=True,
                hold_pulse=HoldPulseResult(
                    hold_ok=True,
                    pulse_width_ok=True,
                    hold_wns_ns=0.01,
                    pulse_width_violations=0,
                ),
                raw_line="fixture",
            ),
        )

        serialized = result.to_dict()

        self.assertEqual(serialized["candidate_id"], "baseline")
        self.assertEqual(serialized["iteration"], 0)
        self.assertEqual(serialized["action_id"], "baseline")
        self.assertIsNone(serialized["scratch_dcp"])
        self.assertEqual(serialized["contest_before"], serialized["contest_after"])
        self.assertEqual(serialized["delta_fmax_mhz"], 0.0)
        self.assertEqual(serialized["delta_wns_ns"], 0.0)
        self.assertFalse(serialized["equivalence_required"])
        self.assertEqual(serialized["equivalence_mode"], "NOT_RUN")
        self.assertIsNone(serialized["equivalence_ok"])
        self.assertIn("rollback_source", serialized)
        self.assertTrue(serialized["fast_gate"]["ok"])

    def test_candidate_attempt_serializes_before_after_metrics(self) -> None:
        before = ContestClockMetrics(
            clock_name="clk_fpl26contest",
            period_ns=4.0,
            wns_ns=-0.25,
            fmax_mhz=235.294118,
            path_group="clk_fpl26contest",
        )
        after = ContestClockMetrics(
            clock_name="clk_fpl26contest",
            period_ns=4.0,
            wns_ns=-0.10,
            fmax_mhz=243.902439,
            path_group="clk_fpl26contest",
        )
        result = CandidateResult(
            candidate_id="candidate-0001",
            iteration=1,
            action_id="test.validation_action",
            action_params={"mode": "test"},
            checkpoint_path=Path("scratch_1.dcp"),
            scratch_dcp=Path("scratch_1.dcp"),
            official_output=Path("official_output.dcp"),
            contest_before=before,
            contest_after=after,
            delta_fmax_mhz=8.608321,
            delta_wns_ns=0.15,
            fast_gate=_fast_gate(route_ok=True),
            outcome=CandidateOutcome.PROMOTED,
            promoted=True,
            rejection_reason=None,
            rollback_source=None,
            equivalence_required=True,
            equivalence_mode=EquivalenceMode.EXACT_LOGICAL_HASH,
            equivalence_ok=True,
            equivalence_outcome=EquivalenceOutcome.PASS,
            equivalence_artifact_path=Path("artifacts/equivalence/bench/run/candidate.json"),
        )

        serialized = result.to_dict()

        self.assertEqual(serialized["action_params"], {"mode": "test"})
        self.assertEqual(serialized["contest_before"]["wns_ns"], -0.25)
        self.assertEqual(serialized["contest_after"]["wns_ns"], -0.10)
        self.assertEqual(serialized["equivalence_outcome"], "PASS")

    def test_accepted_neutral_candidate_serializes_without_rejection(self) -> None:
        metrics = ContestClockMetrics(
            clock_name="clk_fpl26contest",
            period_ns=4.0,
            wns_ns=-0.25,
            fmax_mhz=235.294118,
            path_group="clk_fpl26contest",
        )
        result = CandidateResult(
            candidate_id="candidate-neutral",
            iteration=2,
            action_id="test.validation_action",
            action_params={},
            checkpoint_path=Path("scratch_2.dcp"),
            scratch_dcp=Path("scratch_2.dcp"),
            official_output=Path("official_output.dcp"),
            contest_before=metrics,
            contest_after=metrics,
            delta_fmax_mhz=0.0,
            delta_wns_ns=0.0,
            fast_gate=_fast_gate(route_ok=True),
            outcome=CandidateOutcome.ACCEPTED_NEUTRAL,
            promoted=False,
            rejection_reason=None,
            rollback_source=None,
            equivalence_required=True,
            equivalence_mode=EquivalenceMode.EXACT_LOGICAL_HASH,
            equivalence_ok=True,
            equivalence_outcome=EquivalenceOutcome.PASS,
            equivalence_artifact_path=Path("artifacts/equivalence/bench/run/neutral.json"),
        )

        serialized = result.to_dict()

        self.assertEqual(serialized["outcome"], "ACCEPTED_NEUTRAL")
        self.assertFalse(serialized["promoted"])
        self.assertIsNone(serialized["rejection_reason"])
        self.assertIsNone(serialized["rollback_source"])


def _fast_gate(*, route_ok: bool) -> FastGateResult:
    return FastGateResult(
        route_ok=route_ok,
        hold_pulse=HoldPulseResult(
            hold_ok=True,
            pulse_width_ok=True,
            hold_wns_ns=0.01,
            pulse_width_violations=0,
        ),
        raw_line="fixture",
    )


if __name__ == "__main__":
    unittest.main()
