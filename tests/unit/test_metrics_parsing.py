from __future__ import annotations

import unittest

from fpl26_agent.metrics.contest_clock import parse_contest_clock_output
from fpl26_agent.metrics.route_status import parse_fast_gate_output


class MetricsParsingTests(unittest.TestCase):
    def test_parse_contest_clock_output_validates_fmax_formula(self) -> None:
        metrics = parse_contest_clock_output(
            "\n".join(
                [
                    "noise",
                    "FPL26_CONTEST_CLOCK schema_version=1 clock_name=clk_fpl26contest "
                    "period_ns=4.000000 wns_ns=-0.250000 fmax_mhz=235.294118 "
                    "path_group=clk_fpl26contest",
                ]
            )
        )

        self.assertEqual(metrics.clock_name, "clk_fpl26contest")
        self.assertEqual(metrics.period_ns, 4.0)
        self.assertEqual(metrics.wns_ns, -0.25)
        self.assertAlmostEqual(metrics.fmax_mhz, 235.294118, places=6)

    def test_parse_contest_clock_output_rejects_formula_drift(self) -> None:
        with self.assertRaisesRegex(ValueError, "Fmax mismatch"):
            parse_contest_clock_output(
                "FPL26_CONTEST_CLOCK schema_version=1 clock_name=clk "
                "period_ns=4.0 wns_ns=0.5 fmax_mhz=250.0 path_group=clk"
            )

    def test_parse_fast_gate_accepts_clean_candidate(self) -> None:
        result = parse_fast_gate_output(
            "FPL26_FAST_GATE schema_version=1 route_ok=1 hold_ok=1 "
            "pulse_width_ok=1 hold_wns_ns=0.015 pulse_width_violations=0"
        )

        self.assertTrue(result.ok)
        self.assertEqual(result.hold_pulse.hold_wns_ns, 0.015)
        self.assertEqual(result.hold_pulse.pulse_width_violations, 0)

    def test_parse_fast_gate_rejects_unrouted_hold_and_pulse_failures(self) -> None:
        cases = [
            ("route_ok=0 hold_ok=1 pulse_width_ok=1", "route"),
            ("route_ok=1 hold_ok=0 pulse_width_ok=1", "hold"),
            ("route_ok=1 hold_ok=1 pulse_width_ok=0", "pulse"),
        ]
        for flags, label in cases:
            with self.subTest(label=label):
                result = parse_fast_gate_output(
                    "FPL26_FAST_GATE schema_version=1 "
                    f"{flags} hold_wns_ns=-0.001 pulse_width_violations=1"
                )
                self.assertFalse(result.ok)

    def test_parse_fast_gate_raises_on_infrastructure_error_record(self) -> None:
        with self.assertRaisesRegex(ValueError, "stage=hold"):
            parse_fast_gate_output(
                "FPL26_FAST_GATE_ERROR schema_version=1 "
                "stage=hold message=no_hold_timing_path_found"
            )


if __name__ == "__main__":
    unittest.main()
