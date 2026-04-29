from __future__ import annotations

import unittest
from pathlib import Path
from unittest import mock

from fpl26_agent.sessions.vivado_session import (
    TclRunResult,
    VivadoSession,
    resolve_executable,
    tcl_word,
)


class VivadoSessionTests(unittest.TestCase):
    def test_tcl_word_quotes_paths_with_forward_slashes(self) -> None:
        quoted = tcl_word(Path("somewhere") / "design.dcp")
        self.assertTrue(quoted.startswith("{"))
        self.assertTrue(quoted.endswith("}"))
        self.assertIn("design.dcp", quoted)
        self.assertNotIn("\\", quoted)

    def test_tcl_word_rejects_unsafe_brace(self) -> None:
        with self.assertRaises(ValueError):
            tcl_word("bad}path")

    def test_query_contest_clock_sources_helper_and_parses_output(self) -> None:
        session = VivadoSession()
        sample = (
            "FPL26_CONTEST_CLOCK schema_version=1 clock_name=clk "
            "period_ns=4.000000 wns_ns=-0.250000 fmax_mhz=235.294118 path_group=clk"
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)) as run:
            metrics = session.query_contest_clock("clk")

        script = run.call_args.args[0]
        self.assertIn("contest_clock.tcl", script)
        self.assertIn("fpl26_query_contest_clock", script)
        self.assertEqual(metrics.clock_name, "clk")

    def test_fast_gate_sources_helper_and_parses_output(self) -> None:
        session = VivadoSession()
        sample = (
            "FPL26_FAST_GATE schema_version=1 route_ok=1 hold_ok=1 "
            "pulse_width_ok=1 hold_wns_ns=0.010 pulse_width_violations=0"
        )
        with mock.patch.object(session, "run_tcl", return_value=TclRunResult(sample)) as run:
            result = session.run_fast_gate()

        self.assertIn("fast_gate.tcl", run.call_args.args[0])
        self.assertTrue(result.ok)

    def test_resolve_executable_uses_path_lookup(self) -> None:
        with mock.patch(
            "fpl26_agent.sessions.vivado_session.shutil.which",
            return_value=r"C:\Xilinx\2025.1\Vivado\bin\vivado.bat",
        ):
            self.assertEqual(
                resolve_executable("vivado"),
                r"C:\Xilinx\2025.1\Vivado\bin\vivado.bat",
            )


if __name__ == "__main__":
    unittest.main()
