from __future__ import annotations

import os
import unittest
from pathlib import Path

from fpl26_agent.sessions.vivado_session import VivadoSession


class RealVivadoSmokeTests(unittest.TestCase):
    # This smoke test intentionally stays opt-in because Codex/sandboxed
    # subprocess environments may not inherit a fully usable Vivado setup even
    # when Vivado works from the user's normal PowerShell session.
    @unittest.skipUnless(
        os.environ.get("FPL26_REAL_DCP"),
        "Set FPL26_REAL_DCP to run the read-only Vivado DCP smoke test.",
    )
    def test_open_checkpoint_query_contest_clock_and_fast_gate(self) -> None:
        dcp_path = Path(os.environ["FPL26_REAL_DCP"])
        clock_name = os.environ.get("FPL26_CONTEST_CLOCK", "clk_fpl26contest")
        vivado_executable = os.environ.get("FPL26_VIVADO_EXECUTABLE", "vivado")
        self.assertTrue(dcp_path.is_file(), dcp_path)

        session = VivadoSession(
            executable=vivado_executable,
            command_timeout_sec=900,
            startup_timeout_sec=300,
        )
        with session:
            session.open_checkpoint(dcp_path)
            metrics = session.query_contest_clock(clock_name)
            paths = session.query_contest_critical_paths(clock_name, 3)
            gate = session.run_fast_gate()

        self.assertEqual(metrics.clock_name, clock_name)
        self.assertGreater(metrics.period_ns, 0.0)
        self.assertGreater(metrics.fmax_mhz, 0.0)
        self.assertGreater(len(paths), 0)
        self.assertGreater(paths[0].net_delay_ns, 0.0)
        self.assertGreater(paths[0].logic_delay_ns, 0.0)
        self.assertGreater(len(paths[0].cells), 0)
        self.assertGreater(len(paths[0].nets), 0)
        for path in paths:
            self.assertEqual(len(path.net_source_pins), len(path.nets), path)
            self.assertEqual(len(path.net_sink_pins), len(path.nets), path)
            self.assertTrue(all(pin for pin in path.net_source_pins), path)
            self.assertTrue(all(pin for pin in path.net_sink_pins), path)
        self.assertIsInstance(gate.route_ok, bool)
        self.assertIsInstance(gate.hold_ok, bool)
        self.assertIsInstance(gate.pulse_width_ok, bool)


if __name__ == "__main__":
    unittest.main()
