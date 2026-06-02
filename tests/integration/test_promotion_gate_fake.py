from __future__ import annotations

import shutil
import unittest
from pathlib import Path

from fpl26_agent.config import repo_root
from fpl26_agent.history.candidate_store import CandidateStore
from fpl26_agent.history.regression_log import RegressionLog
from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.types import CandidateOutcome, EquivalenceMode
from fpl26_agent.validation.checkpoint_manager import (
    CheckpointManager,
    fingerprint_checkpoint,
)
from fpl26_agent.validation.promotion_gate import (
    EQUIVALENCE_FAILED,
    PromotionGateRequest,
    run_promotion_gate,
)


WORK = repo_root() / "tests" / "integration" / "work" / "promotion_gate_fake"


class PromotionGateFakeIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        shutil.rmtree(WORK, ignore_errors=True)
        WORK.mkdir(parents=True)
        self.input_dcp = WORK / "input.dcp"
        self.official = WORK / "official_output.dcp"
        self.scratch_root = WORK / "scratch"
        self.artifacts = WORK / "artifacts"
        self.input_dcp.write_text("input", encoding="utf-8")
        self.manager = CheckpointManager(
            input_dcp=self.input_dcp,
            official_output=self.official,
            scratch_root=self.scratch_root,
        )
        self.manager.initialize_official()

    def tearDown(self) -> None:
        shutil.rmtree(WORK, ignore_errors=True)

    def test_gain_but_nonequivalent_candidate_rolls_back_and_writes_artifacts(self) -> None:
        scratch = self.manager.create_scratch(1)
        scratch.path.write_text("candidate", encoding="utf-8")
        session = FakeSession(
            logical_content={
                self.official.resolve(): "logical_before",
                scratch.path.resolve(): "logical_after",
            }
        )
        rw_worker = FakeRwWorker()

        gate_result = run_promotion_gate(
            request=self._request(scratch.path),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=rw_worker,
            candidate_store=CandidateStore(
                self.artifacts,
                benchmark_id="bench",
                run_id="run-001",
            ),
            regression_log=RegressionLog(
                self.artifacts,
                benchmark_id="bench",
                run_id="run-001",
            ),
        )

        result = gate_result.candidate_result
        self.assertEqual(result.outcome, CandidateOutcome.REJECTED)
        self.assertEqual(result.rejection_reason, EQUIVALENCE_FAILED)
        self.assertEqual(self.official.read_text(encoding="utf-8"), "input")
        self.assertEqual(session.opened[-1], self.official.resolve())
        self.assertEqual(rw_worker.reloaded[-1], self.official.resolve())
        self.assertFalse(scratch.path.exists())
        self.assertTrue((self.artifacts / "runs" / "bench" / "run-001").exists())
        self.assertTrue((self.artifacts / "equivalence" / "bench" / "run-001").exists())

    def test_legal_gain_and_equivalent_candidate_promotes_and_reloads_engines(self) -> None:
        scratch = self.manager.create_scratch(2)
        scratch.path.write_text("candidate", encoding="utf-8")
        session = FakeSession(
            logical_content={
                self.official.resolve(): "same_logical",
                scratch.path.resolve(): "same_logical",
            }
        )
        rw_worker = FakeRwWorker()

        gate_result = run_promotion_gate(
            request=self._request(scratch.path),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=rw_worker,
        )

        result = gate_result.candidate_result
        self.assertEqual(result.outcome, CandidateOutcome.PROMOTED)
        self.assertTrue(result.promoted)
        self.assertEqual(self.official.read_text(encoding="utf-8"), "candidate")
        self.assertEqual(session.opened[-1], self.official.resolve())
        self.assertEqual(rw_worker.reloaded[-1], self.official.resolve())

    def test_legal_neutral_and_equivalent_candidate_accepts_and_reloads_engines(self) -> None:
        scratch = self.manager.create_scratch(3)
        scratch.path.write_text("candidate-neutral", encoding="utf-8")
        session = FakeSession(
            logical_content={
                self.official.resolve(): "same_logical",
                scratch.path.resolve(): "same_logical",
            },
            contest_after=_metrics(wns=-0.25, fmax=235.294118),
        )
        rw_worker = FakeRwWorker()

        gate_result = run_promotion_gate(
            request=self._request(scratch.path),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=rw_worker,
        )

        result = gate_result.candidate_result
        self.assertEqual(result.outcome, CandidateOutcome.ACCEPTED_NEUTRAL)
        self.assertFalse(result.promoted)
        self.assertIsNone(result.rejection_reason)
        self.assertEqual(self.official.read_text(encoding="utf-8"), "candidate-neutral")
        self.assertEqual(session.opened[-1], self.official.resolve())
        self.assertEqual(rw_worker.reloaded[-1], self.official.resolve())

    def _request(self, scratch: Path) -> PromotionGateRequest:
        return PromotionGateRequest(
            candidate_id=f"candidate-{scratch.stem}",
            iteration=1,
            action_id="test.validation_action",
            action_params={"mode": "test"},
            equivalence_mode=EquivalenceMode.EXACT_LOGICAL_HASH,
            contest_clock="clk_fpl26contest",
            current_best_checkpoint=self.official,
            current_best_metrics=_metrics(wns=-0.25, fmax=235.294118),
            scratch_checkpoint=scratch,
            equivalence_artifact_dir=self.artifacts / "equivalence" / "bench" / "run-001",
        )


class FakeSession:
    def __init__(
        self,
        *,
        logical_content: dict[Path, str],
        contest_after: ContestClockMetrics | None = None,
    ) -> None:
        self.logical_content = logical_content
        self.contest_after = contest_after or _metrics(wns=-0.10, fmax=243.902439)
        self.opened: list[Path] = []

    def open_checkpoint(self, dcp_path: str | Path) -> None:
        self.opened.append(Path(dcp_path).resolve())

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

    def query_contest_clock(self, clock_name: str) -> ContestClockMetrics:
        return self.contest_after

    def write_logical_edif(self, checkpoint_path: str | Path, edif_path: str | Path) -> object:
        checkpoint = Path(checkpoint_path).resolve()
        edif = Path(edif_path)
        edif.parent.mkdir(parents=True, exist_ok=True)
        edif.write_text(
            f"(edif {self.logical_content[checkpoint]})\n",
            encoding="utf-8",
        )
        return object()


class FakeRwWorker:
    def __init__(self) -> None:
        self.reloaded: list[Path] = []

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


def _metrics(*, wns: float, fmax: float) -> ContestClockMetrics:
    return ContestClockMetrics(
        clock_name="clk_fpl26contest",
        period_ns=4.0,
        wns_ns=wns,
        fmax_mhz=fmax,
        path_group="clk_fpl26contest",
    )


if __name__ == "__main__":
    unittest.main()

