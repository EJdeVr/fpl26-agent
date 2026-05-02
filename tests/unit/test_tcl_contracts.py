from __future__ import annotations

import unittest

from fpl26_agent.config import repo_root


class TclContractTests(unittest.TestCase):
    def test_contest_clock_helper_allows_multiple_matching_contest_clocks(self) -> None:
        helper = (repo_root() / "tcl" / "contest_clock.tcl").read_text(encoding="utf-8")

        self.assertIn("if {$clock_count < 1}", helper)
        self.assertNotIn("clock_count != 1", helper)
        self.assertIn("get_timing_paths -setup -from $clocks -to $clocks", helper)
        self.assertIn("get_property REQUIREMENT $path", helper)
        self.assertIn("fpl26_query_contest_clock_and_critical_paths", helper)
        self.assertIn("fpl26_emit_contest_clock_from_path", helper)
        self.assertIn("fpl26_emit_contest_path", helper)


if __name__ == "__main__":
    unittest.main()
