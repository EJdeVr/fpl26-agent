from __future__ import annotations

import shutil
import subprocess
import unittest
from pathlib import Path

from fpl26_agent.metrics.route_status import parse_fast_gate_output


REPO_ROOT = Path(__file__).resolve().parents[2]


@unittest.skipIf(shutil.which("tclsh") is None, "tclsh not available")
class FastGateTclContractTests(unittest.TestCase):
    def test_tcl_helper_reports_route_hold_and_pulse_failures(self) -> None:
        script = f"""
source {{{(REPO_ROOT / "tcl" / "fast_gate.tcl").as_posix()}}}
proc report_route_status {{args}} {{ return 0 }}
proc report_timing_summary {{args}} {{ return "Worst Hold Slack: -0.025 ns" }}
proc report_pulse_width {{args}} {{ return "There are 3 pulse width violations" }}
fpl26_fast_gate
"""

        result = subprocess.run(
            ["tclsh"],
            input=script,
            text=True,
            capture_output=True,
            check=True,
        )
        gate = parse_fast_gate_output(result.stdout)

        self.assertFalse(gate.route_ok)
        self.assertFalse(gate.hold_pulse.hold_ok)
        self.assertFalse(gate.hold_pulse.pulse_width_ok)
        self.assertEqual(gate.hold_pulse.hold_wns_ns, -0.025)
        self.assertEqual(gate.hold_pulse.pulse_width_violations, 3)


if __name__ == "__main__":
    unittest.main()
