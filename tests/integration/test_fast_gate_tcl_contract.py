from __future__ import annotations

import shutil
import subprocess
import unittest
from pathlib import Path

from fpl26_agent.metrics.route_status import parse_fast_gate_output


REPO_ROOT = Path(__file__).resolve().parents[2]


@unittest.skipIf(shutil.which("tclsh") is None, "tclsh not available")
class FastGateTclContractTests(unittest.TestCase):
    def test_tcl_helper_reports_clean_route_hold_and_pulse(self) -> None:
        script = f"""
source {{{(REPO_ROOT / "tcl" / "fast_gate.tcl").as_posix()}}}
proc report_route_status {{args}} {{
    set check [lindex $args 1]
    switch -- $check {{
        PLACED_FULLY {{ return 1 }}
        ROUTED_FULLY {{ return 1 }}
        PARTIALLY_ROUTED {{ return 0 }}
        ERRORS_IN_ROUTES {{ return 0 }}
        default {{ error "unexpected boolean_check $check" }}
    }}
}}
proc get_timing_paths {{args}} {{ return fake_hold_path }}
proc get_property {{property object}} {{
    if {{$property ne "SLACK" || $object ne "fake_hold_path"}} {{
        error "unexpected property query"
    }}
    return 0.021
}}
proc report_pulse_width {{args}} {{ return "There are 0 pulse width violations" }}
fpl26_fast_gate
"""

        result = run_tclsh(script)
        gate = parse_fast_gate_output(result.stdout)

        self.assertTrue(gate.ok)
        self.assertTrue(gate.route_ok)
        self.assertTrue(gate.hold_pulse.hold_ok)
        self.assertTrue(gate.hold_pulse.pulse_width_ok)
        self.assertEqual(gate.hold_pulse.hold_wns_ns, 0.021)
        self.assertEqual(gate.hold_pulse.pulse_width_violations, 0)

    def test_tcl_helper_reports_route_hold_and_pulse_failures(self) -> None:
        script = f"""
source {{{(REPO_ROOT / "tcl" / "fast_gate.tcl").as_posix()}}}
proc report_route_status {{args}} {{
    set check [lindex $args 1]
    switch -- $check {{
        PLACED_FULLY {{ return 1 }}
        ROUTED_FULLY {{ return 0 }}
        PARTIALLY_ROUTED {{ return 1 }}
        ERRORS_IN_ROUTES {{ return 1 }}
        default {{ error "unexpected boolean_check $check" }}
    }}
}}
proc get_timing_paths {{args}} {{ return fake_hold_path }}
proc get_property {{property object}} {{ return -0.025 }}
proc report_pulse_width {{args}} {{ return "There are 3 pulse width violations" }}
fpl26_fast_gate
"""

        result = run_tclsh(script)
        gate = parse_fast_gate_output(result.stdout)

        self.assertFalse(gate.route_ok)
        self.assertFalse(gate.hold_pulse.hold_ok)
        self.assertFalse(gate.hold_pulse.pulse_width_ok)
        self.assertEqual(gate.hold_pulse.hold_wns_ns, -0.025)
        self.assertEqual(gate.hold_pulse.pulse_width_violations, 3)

    def test_tcl_helper_reports_infrastructure_error_for_route_command_error(
        self,
    ) -> None:
        script = f"""
source {{{(REPO_ROOT / "tcl" / "fast_gate.tcl").as_posix()}}}
proc report_route_status {{args}} {{ error "route command failed" }}
proc get_timing_paths {{args}} {{ return fake_hold_path }}
proc get_property {{property object}} {{ return 0.012 }}
proc report_pulse_width {{args}} {{ return "There are 0 pulse width violations" }}
fpl26_fast_gate
"""

        result = run_tclsh(script, check=False)

        with self.assertRaisesRegex(ValueError, "Fast gate infrastructure error"):
            parse_fast_gate_output(result.stdout)
        self.assertIn("FPL26_FAST_GATE_ERROR", result.stdout)
        self.assertNotIn("FPL26_FAST_GATE schema_version=1", result.stdout)

    def test_tcl_helper_reports_infrastructure_error_for_missing_hold_path(
        self,
    ) -> None:
        script = f"""
source {{{(REPO_ROOT / "tcl" / "fast_gate.tcl").as_posix()}}}
proc report_route_status {{args}} {{
    set check [lindex $args 1]
    expr {{$check in {{"PLACED_FULLY" "ROUTED_FULLY"}}}}
}}
proc get_timing_paths {{args}} {{ return "" }}
proc get_property {{property object}} {{ error "should not query slack" }}
proc report_pulse_width {{args}} {{ return "There are 0 pulse width violations" }}
fpl26_fast_gate
"""

        result = run_tclsh(script, check=False)

        with self.assertRaisesRegex(ValueError, "stage=hold"):
            parse_fast_gate_output(result.stdout)
        self.assertIn("FPL26_FAST_GATE_ERROR", result.stdout)

    def test_tcl_helper_reports_infrastructure_error_for_unparseable_pulse_report(
        self,
    ) -> None:
        script = f"""
source {{{(REPO_ROOT / "tcl" / "fast_gate.tcl").as_posix()}}}
proc report_route_status {{args}} {{
    set check [lindex $args 1]
    if {{$check in {{"PLACED_FULLY" "ROUTED_FULLY"}}}} {{
        return 1
    }}
    return 0
}}
proc get_timing_paths {{args}} {{ return fake_hold_path }}
proc get_property {{property object}} {{ return 0.012 }}
proc report_pulse_width {{args}} {{ return "Pulse width report says violations exist" }}
fpl26_fast_gate
"""

        result = run_tclsh(script, check=False)

        with self.assertRaisesRegex(ValueError, "stage=pulse_width"):
            parse_fast_gate_output(result.stdout)
        self.assertIn("FPL26_FAST_GATE_ERROR", result.stdout)


def run_tclsh(script: str, *, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["tclsh"],
        input=script,
        text=True,
        capture_output=True,
        check=check,
    )


if __name__ == "__main__":
    unittest.main()
