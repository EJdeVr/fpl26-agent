from __future__ import annotations

import unittest
from pathlib import Path

from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.main import run_optimizer


FIXTURES = Path(__file__).parent / "fixtures"


class MainTests(unittest.TestCase):
    def test_run_optimizer_initializes_output_and_uses_session(self) -> None:
        output_dcp = FIXTURES / "official_output.dcp"
        output_dcp.unlink(missing_ok=True)

        with self.assertLogs("fpl26_agent.main", level="INFO") as logs:
            exit_code = run_optimizer(
                [
                    "--input-dcp",
                    str(FIXTURES / "input_placeholder.dcp"),
                    "--output-dcp",
                    str(output_dcp),
                    "--contest-clock",
                    "clk_fpl26contest",
                ],
                vivado_session_factory=FakeVivadoSession,
                rw_worker_factory=FakeRwWorker,
            )

        self.assertEqual(exit_code, 0)
        self.assertTrue(output_dcp.exists())
        self.assertTrue(any("policy_thresholds=" in line for line in logs.output))
        output_dcp.unlink()

    def test_run_optimizer_rejects_missing_input(self) -> None:
        with self.assertRaises(FileNotFoundError):
            run_optimizer(
                [
                    "--input-dcp",
                    str(FIXTURES / "missing.dcp"),
                    "--output-dcp",
                    str(FIXTURES / "official_output.dcp"),
                    "--contest-clock",
                    "clk_fpl26contest",
                ]
            )

    def test_run_optimizer_rejects_non_dcp_output(self) -> None:
        with self.assertRaisesRegex(ValueError, "output-dcp"):
            run_optimizer(
                [
                    "--input-dcp",
                    str(FIXTURES / "input_placeholder.dcp"),
                    "--output-dcp",
                    str(FIXTURES / "output.txt"),
                    "--contest-clock",
                    "clk_fpl26contest",
                ]
            )


if __name__ == "__main__":
    unittest.main()


class FakeVivadoSession:
    def __enter__(self) -> FakeVivadoSession:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def open_checkpoint(self, dcp_path: str | Path) -> None:
        self.opened = Path(dcp_path)

    def query_contest_clock(self, clock_name: str) -> ContestClockMetrics:
        return ContestClockMetrics(
            clock_name=clock_name,
            period_ns=4.0,
            wns_ns=-0.25,
            fmax_mhz=235.294118,
            path_group=clock_name,
        )

    def run_fast_gate(self) -> FastGateResult:
        return FastGateResult(
            route_ok=True,
            hold_pulse=HoldPulseResult(
                hold_ok=True,
                pulse_width_ok=True,
                hold_wns_ns=0.01,
                pulse_width_violations=0,
            ),
            raw_line="fixture",
        )


class FakeRwWorker:
    def __enter__(self) -> FakeRwWorker:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def reload_from(self, dcp_path: str | Path):
        path = Path(dcp_path).resolve()
        data = path.read_bytes()
        import hashlib

        return type(
            "Response",
            (),
            {
                "result": {
                    "current_path": str(path),
                    "byte_count": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                }
            },
        )()
