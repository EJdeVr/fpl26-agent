from __future__ import annotations

import shutil
import unittest
from pathlib import Path

from fpl26_agent.config import load_config, repo_root
from fpl26_agent.controller import run_baseline_harness
from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.validation.checkpoint_manager import fingerprint_checkpoint


WORK = repo_root() / "tests" / "integration" / "work" / "controller_baseline"


class ControllerFakeSession:
    opened: list[Path] = []

    def __enter__(self) -> ControllerFakeSession:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def open_checkpoint(self, dcp_path: str | Path) -> None:
        self.opened.append(Path(dcp_path).resolve())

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


class ControllerFakeRwWorker:
    reloaded: list[Path] = []

    def __enter__(self) -> ControllerFakeRwWorker:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def reload_from(self, dcp_path: str | Path):
        path = Path(dcp_path).resolve()
        self.reloaded.append(path)
        identity = fingerprint_checkpoint(path)
        return type(
            "Response",
            (),
            {
                "result": {
                    "current_path": str(identity.path),
                    "byte_count": identity.byte_count,
                    "sha256": identity.sha256,
                }
            },
        )()


class ControllerBaselineTests(unittest.TestCase):
    def setUp(self) -> None:
        WORK.mkdir(exist_ok=True)
        for path in WORK.glob("*"):
            if path.name != ".gitkeep":
                if path.is_dir():
                    shutil.rmtree(path)
                else:
                    path.unlink()
        ControllerFakeSession.opened = []
        ControllerFakeRwWorker.reloaded = []
        self.input_dcp = WORK / "controller_input.dcp"
        self.output_dcp = WORK / "official_output.dcp"
        self.input_dcp.write_text("input", encoding="utf-8")

    def test_baseline_initializes_official_and_opens_that_checkpoint(self) -> None:
        config = load_config()

        result = run_baseline_harness(
            input_dcp=self.input_dcp,
            output_dcp=self.output_dcp,
            contest_clock="clk_fpl26contest",
            config=config,
            vivado_session_factory=ControllerFakeSession,
            rw_worker_factory=ControllerFakeRwWorker,
        )

        self.assertEqual(self.input_dcp.read_text(encoding="utf-8"), "input")
        self.assertEqual(self.output_dcp.read_text(encoding="utf-8"), "input")
        self.assertEqual(result.official_output, self.output_dcp.resolve())
        self.assertEqual(ControllerFakeSession.opened, [self.output_dcp.resolve()])
        self.assertEqual(ControllerFakeRwWorker.reloaded, [self.output_dcp.resolve()])
        self.assertEqual(result.contest_metrics.clock_name, "clk_fpl26contest")
        self.assertTrue(result.fast_gate.ok)

    def test_baseline_with_rw_worker_loads_both_engines_from_official(self) -> None:
        config = load_config()

        result = run_baseline_harness(
            input_dcp=self.input_dcp,
            output_dcp=self.output_dcp,
            contest_clock="clk_fpl26contest",
            config=config,
            vivado_session_factory=ControllerFakeSession,
            rw_worker_factory=ControllerFakeRwWorker,
        )

        self.assertEqual(result.official_output, self.output_dcp.resolve())
        self.assertEqual(ControllerFakeSession.opened, [self.output_dcp.resolve()])
        self.assertEqual(ControllerFakeRwWorker.reloaded, [self.output_dcp.resolve()])


if __name__ == "__main__":
    unittest.main()
