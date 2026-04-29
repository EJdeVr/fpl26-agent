from __future__ import annotations

import unittest
from pathlib import Path

from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.types import CandidateResult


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
        self.assertFalse(serialized["equivalence_required"])
        self.assertEqual(serialized["equivalence_mode"], "NOT_RUN")
        self.assertIsNone(serialized["equivalence_ok"])
        self.assertIn("rollback_source", serialized)
        self.assertTrue(serialized["fast_gate"]["ok"])


if __name__ == "__main__":
    unittest.main()
