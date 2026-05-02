from __future__ import annotations

import math
import unittest

from fpl26_agent.metrics.contest_clock import parse_contest_critical_paths_output
from fpl26_agent.utils.timing_math import contest_fmax_mhz


class TimingMathTests(unittest.TestCase):
    def test_contest_fmax_uses_period_minus_wns_for_negative_slack(self) -> None:
        self.assertAlmostEqual(contest_fmax_mhz(4.0, -0.25), 235.294117647, places=9)

    def test_contest_fmax_uses_period_minus_wns_for_positive_slack(self) -> None:
        self.assertAlmostEqual(contest_fmax_mhz(4.0, 0.5), 285.714285714, places=9)

    def test_contest_fmax_rejects_nonpositive_effective_period(self) -> None:
        with self.assertRaises(ValueError):
            contest_fmax_mhz(1.0, 1.0)

    def test_contest_fmax_rejects_nonfinite_values(self) -> None:
        with self.assertRaises(ValueError):
            contest_fmax_mhz(math.inf, 0.0)

    def test_contest_critical_path_parser_reads_bounded_tcl_rows(self) -> None:
        paths = parse_contest_critical_paths_output(
            "FPL26_CONTEST_PATH schema_version=1 index=1 slack_ns=-1.000000 "
            "requirement_ns=4.000000 datapath_delay_ns=5.000000 "
            "net_delay_ns=3.000000 logic_delay_ns=2.000000 logic_levels=4 "
            "group=clk_fpl26contest startpoint_pin=a/C endpoint_pin=b/D "
            "pins=a/Q|b/D cells=a|b nets=a_to_b "
            "net_source_pins=a/Q net_sink_pins=b/D"
        )

        self.assertEqual(paths[0].path_index, 1)
        self.assertEqual(paths[0].net_delay_ns, 3.0)
        self.assertEqual(paths[0].cells, ("a", "b"))
        self.assertEqual(paths[0].net_source_pins, ("a/Q",))
        self.assertEqual(paths[0].net_sink_pins, ("b/D",))
        self.assertEqual(paths[0].to_dict()["net_source_pins"], ["a/Q"])

    def test_contest_critical_path_parser_handles_escaped_names_and_multiple_paths(self) -> None:
        paths = parse_contest_critical_paths_output(
            "\n".join(
                [
                    "FPL26_CONTEST_PATH schema_version=1 index=1 slack_ns=-1.000000 "
                    "requirement_ns=4.000000 datapath_delay_ns=5.000000 "
                    "net_delay_ns=3.000000 logic_delay_ns=2.000000 logic_levels=4 "
                    r"group=clk_fpl26contest startpoint_pin=top/a\spipe\preg/C endpoint_pin=top\\b_reg/D "
                    r"pins=pin\pone|pin\stwo|top\\pin cells=cell\pone|cell\stwo|top\\cell nets=net\pone|net\stwo "
                    r"net_source_pins=src\pone|src\stwo net_sink_pins=sink\pone|sink\stwo",
                    "FPL26_CONTEST_PATH schema_version=1 index=2 slack_ns=-0.500000 "
                    "requirement_ns=4.000000 datapath_delay_ns=4.500000 "
                    "net_delay_ns=2.500000 logic_delay_ns=2.000000 logic_levels=3 "
                    "group=clk_fpl26contest startpoint_pin=top/c_reg/C endpoint_pin=top/d_reg/D "
                    "pins=- cells=top/c_reg|top/d_reg nets=top/c_to_d "
                    "net_source_pins=top/c_reg/Q net_sink_pins=top/d_reg/D",
                ]
            )
        )

        self.assertEqual(len(paths), 2)
        self.assertEqual(paths[0].startpoint_pin, "top/a pipe|reg/C")
        self.assertEqual(paths[0].endpoint_pin, r"top\b_reg/D")
        self.assertEqual(paths[0].pins, ("pin|one", "pin two", r"top\pin"))
        self.assertEqual(paths[0].cells, ("cell|one", "cell two", r"top\cell"))
        self.assertEqual(paths[0].nets, ("net|one", "net two"))
        self.assertEqual(paths[0].net_source_pins, ("src|one", "src two"))
        self.assertEqual(paths[0].net_sink_pins, ("sink|one", "sink two"))
        self.assertEqual(paths[1].pins, ())
        self.assertEqual(paths[1].net_source_pins, ("top/c_reg/Q",))

    def test_contest_critical_path_parser_rejects_compacted_branch_pin_lists(self) -> None:
        with self.assertRaisesRegex(ValueError, "branch pin fields"):
            parse_contest_critical_paths_output(
                "FPL26_CONTEST_PATH schema_version=1 index=1 slack_ns=-1.000000 "
                "requirement_ns=4.000000 datapath_delay_ns=5.000000 "
                "net_delay_ns=3.000000 logic_delay_ns=2.000000 logic_levels=4 "
                "group=clk_fpl26contest startpoint_pin=a/C endpoint_pin=c/D "
                "pins=a/Q|b/I|b/O|c/D cells=a|b|c nets=a_to_b|b_to_c "
                "net_source_pins=a/Q net_sink_pins=b/I"
            )

    def test_contest_critical_path_parser_keeps_aligned_multi_net_branches(self) -> None:
        paths = parse_contest_critical_paths_output(
            "FPL26_CONTEST_PATH schema_version=1 index=1 slack_ns=-1.000000 "
            "requirement_ns=4.000000 datapath_delay_ns=5.000000 "
            "net_delay_ns=3.000000 logic_delay_ns=2.000000 logic_levels=4 "
            "group=clk_fpl26contest startpoint_pin=a/C endpoint_pin=c/D "
            "pins=a/Q|b/I|b/O|c/D cells=a|b|c nets=a_to_b|b_to_c "
            "net_source_pins=a/Q|b/O net_sink_pins=b/I|c/D"
        )

        self.assertEqual(paths[0].nets, ("a_to_b", "b_to_c"))
        self.assertEqual(paths[0].net_source_pins, ("a/Q", "b/O"))
        self.assertEqual(paths[0].net_sink_pins, ("b/I", "c/D"))


if __name__ == "__main__":
    unittest.main()
