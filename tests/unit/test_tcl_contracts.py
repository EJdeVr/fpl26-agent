from __future__ import annotations

import unittest

from fpl26_agent.config import repo_root


class TclContractTests(unittest.TestCase):
    def _contest_helper(self) -> str:
        return (repo_root() / "tcl" / "contest_clock.tcl").read_text(encoding="utf-8")

    def test_contest_clock_helper_allows_multiple_matching_contest_clocks(self) -> None:
        helper = self._contest_helper()

        self.assertIn("if {$clock_count < 1}", helper)
        self.assertNotIn("clock_count != 1", helper)
        self.assertIn("get_timing_paths -setup -from $clocks -to $clocks", helper)
        self.assertIn("get_property REQUIREMENT $path", helper)
        self.assertIn("fpl26_query_contest_clock_and_critical_paths", helper)
        self.assertIn("fpl26_emit_contest_clock_from_path", helper)
        self.assertIn("fpl26_emit_contest_path", helper)

    def test_contest_path_nets_are_resolved_from_branch_pin_pairs(self) -> None:
        helper = self._contest_helper()

        self.assertIn("proc fpl26_branch_records_for_path {pins}", helper)
        self.assertIn("proc fpl26_branch_net_for_pair {source_pin sink_pin}", helper)
        self.assertIn("set net_name [fpl26_branch_net_for_pair $source_pin $sink_pin]", helper)
        self.assertIn("set nets [fpl26_join_branch_record_net_names $branch_records]", helper)
        self.assertIn(
            "nets=%s net_source_pins=%s net_sink_pins=%s",
            helper,
        )
        self.assertNotIn("set nets [get_nets -quiet -of_objects $path]", helper)
        self.assertNotIn("fpl26_branch_pin_pairs_for_path", helper)

    def test_contest_path_branch_net_resolution_fails_on_ambiguous_nets(self) -> None:
        helper = self._contest_helper()

        self.assertIn("selected branch pins resolve to multiple common nets", helper)
        self.assertIn("selected branch pins do not resolve to one aligned net", helper)
        self.assertIn("source_nets=%s sink_nets=%s", helper)


if __name__ == "__main__":
    unittest.main()
