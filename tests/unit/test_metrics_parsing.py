from __future__ import annotations

import unittest

from fpl26_agent.metrics.contest_clock import (
    parse_contest_clock_output,
    parse_contest_critical_path_diversity_output,
    parse_contest_critical_paths_output,
)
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

    def test_parse_contest_critical_path_diversity_output(self) -> None:
        evidence = parse_contest_critical_path_diversity_output(
            "noise\n"
            "FPL26_CONTEST_DIVERSE_PATHS schema_version=3 requested=64 raw_limit=64 "
            "nworst_limit=8 raw_seed_count=64 mandatory_count=1 seed_count=8 "
            "family_count=8 family_pin_count=25 family_path_query_limit=32 "
            "family_path_query_count=25 combined_candidate_count=90 emitted_count=32 "
            "duplicate_skipped_count=58 duplicate_group_count=8 max_duplicate_group_size=10 "
            "dominant_duplicate_startpoint=a/C dominant_duplicate_endpoint=b/D "
            "dominant_duplicate_first_branch=n|a/Q|b/D "
            "dominant_duplicate_slack_min_ns=-16.004000 "
            "dominant_duplicate_slack_max_ns=-15.500000 sort_by_group=1 "
            "family_sampled_large=2 family_skipped_unresolved=1 family_max_pins=128 "
            "large_family_sample_limit=32 policy=start_endpoint_first_branch_v4"
        )

        self.assertIsNotNone(evidence)
        assert evidence is not None
        self.assertEqual(evidence.requested, 64)
        self.assertEqual(evidence.emitted_count, 32)
        self.assertEqual(evidence.family_path_query_count, 25)
        self.assertEqual(evidence.duplicate_skipped_count, 58)
        self.assertEqual(evidence.max_duplicate_group_size, 10)
        self.assertEqual(evidence.dominant_duplicate_startpoint, "a/C")
        self.assertEqual(evidence.dominant_duplicate_endpoint, "b/D")
        self.assertEqual(evidence.dominant_duplicate_first_branch, ("n", "a/Q", "b/D"))
        self.assertEqual(evidence.dominant_duplicate_slack_min_ns, -16.004)
        self.assertEqual(evidence.dominant_duplicate_slack_max_ns, -15.5)
        self.assertTrue(evidence.sort_by_group)
        self.assertEqual(evidence.family_sampled_large, 2)
        self.assertEqual(evidence.family_skipped_unresolved, 1)
        self.assertEqual(evidence.to_dict()["dominant_duplicate_first_branch"], ["n", "a/Q", "b/D"])

    def test_parse_contest_critical_path_diversity_output_missing_is_optional(self) -> None:
        self.assertIsNone(parse_contest_critical_path_diversity_output("INFO only"))

    def test_diversity_evidence_is_not_parsed_as_critical_path_row(self) -> None:
        paths = parse_contest_critical_paths_output(
            "\n".join(
                [
                    "FPL26_CONTEST_DIVERSE_PATHS schema_version=3 requested=64 "
                    "emitted_count=1 duplicate_skipped_count=0",
                    "FPL26_CONTEST_PATH schema_version=1 index=1 slack_ns=-0.250000 "
                    "requirement_ns=4.000000 datapath_delay_ns=4.250000 "
                    "net_delay_ns=2.000000 logic_delay_ns=2.250000 logic_levels=3 "
                    "group=clk startpoint_pin=a/C endpoint_pin=b/D pins=a/Q|b/D "
                    "cells=a|b nets=a_to_b net_source_pins=a/Q net_sink_pins=b/D",
                ]
            )
        )

        self.assertEqual(len(paths), 1)
        self.assertEqual(paths[0].path_index, 1)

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
