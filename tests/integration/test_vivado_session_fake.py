from __future__ import annotations

import sys
import unittest
from pathlib import Path

from fpl26_agent.sessions.vivado_session import VivadoSession


FIXTURES = Path(__file__).parent / "fixtures"


class FakeVivadoSessionIntegrationTests(unittest.TestCase):
    def test_session_protocol_queries_contest_clock_and_fast_gate(self) -> None:
        session = VivadoSession(
            executable=[sys.executable, str(FIXTURES / "fake_vivado.py")],
            command_timeout_sec=5,
            startup_timeout_sec=5,
        )
        with session:
            session.open_checkpoint("fixture.dcp")
            metrics = session.query_contest_clock("clk_fpl26contest")
            gate = session.run_fast_gate()
            session.save_checkpoint("fixture.dcp")

        self.assertEqual(metrics.clock_name, "clk_fpl26contest")
        self.assertAlmostEqual(metrics.fmax_mhz, 235.294118, places=6)
        self.assertTrue(gate.ok)


if __name__ == "__main__":
    unittest.main()
