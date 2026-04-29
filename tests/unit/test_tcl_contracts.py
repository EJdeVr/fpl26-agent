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


if __name__ == "__main__":
    unittest.main()
