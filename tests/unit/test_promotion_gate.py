from __future__ import annotations

import json
import shutil
import unittest
from pathlib import Path

from fpl26_agent.config import repo_root
from fpl26_agent.history.candidate_store import CandidateStore
from fpl26_agent.history.regression_log import RegressionLog
from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.types import (
    CandidateOutcome,
    EquivalenceMode,
    EquivalenceOutcome,
    EquivalenceReasonCode,
    EquivalenceResult,
)
import fpl26_agent.validation.promotion_gate as promotion_gate_module
from fpl26_agent.validation.checkpoint_manager import (
    CheckpointManager,
    fingerprint_checkpoint,
)
from fpl26_agent.validation.fast_gate import ROUTE_NOT_CLEAN
from fpl26_agent.validation.promotion_gate import (
    EQUIVALENCE_ARTIFACT_MISSING,
    EQUIVALENCE_FAILED,
    PromotionGateRequest,
    run_promotion_gate,
)


WORK = repo_root() / "tests" / "unit" / "_tmp_promotion_gate"


class PromotionGateTests(unittest.TestCase):
    def setUp(self) -> None:
        shutil.rmtree(WORK, ignore_errors=True)
        WORK.mkdir(parents=True)
        self.input_dcp = WORK / "input.dcp"
        self.official = WORK / "official_output.dcp"
        self.scratch_root = WORK / "scratch"
        self.artifact_root = WORK / "artifacts"
        self.input_dcp.write_text("input", encoding="utf-8")
        self.manager = CheckpointManager(
            input_dcp=self.input_dcp,
            official_output=self.official,
            scratch_root=self.scratch_root,
        )
        self.manager.initialize_official()

    def tearDown(self) -> None:
        shutil.rmtree(WORK, ignore_errors=True)

    def test_fast_gate_failure_rejects_and_rolls_back_both_engines(self) -> None:
        scratch = self.manager.create_scratch(1)
        scratch.path.write_text("candidate", encoding="utf-8")
        session = FakePromotionSession(
            fast_gate=_fast_gate(route_ok=False),
            contest_after=_metrics(wns=-0.10, fmax=243.902439),
        )
        rw_worker = FakeRwWorker()
        store = CandidateStore(self.artifact_root, benchmark_id="bench", run_id="run-001")
        log = RegressionLog(self.artifact_root, benchmark_id="bench", run_id="run-001")

        result = run_promotion_gate(
            request=self._request(scratch.path),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=rw_worker,
            candidate_store=store,
            regression_log=log,
        ).candidate_result

        self.assertEqual(result.outcome, CandidateOutcome.REJECTED)
        self.assertEqual(result.rejection_reason, ROUTE_NOT_CLEAN)
        self.assertEqual(result.rollback_source, str(self.official.resolve()))
        self.assertEqual(self.official.read_text(encoding="utf-8"), "input")
        self.assertEqual(session.opened[-1], self.official.resolve())
        self.assertEqual(rw_worker.reloaded[-1], self.official.resolve())
        self.assertTrue(_candidate_records(self.artifact_root))
        self.assertTrue((self.artifact_root / "runs" / "bench" / "run-001" / "regressions.jsonl").exists())

    def test_no_gain_rejects_before_equivalence_and_rolls_back(self) -> None:
        scratch = self.manager.create_scratch(2)
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.25, fmax=235.294118),
        )

        gate_result = run_promotion_gate(
            request=self._request(scratch.path),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=FakeRwWorker(),
        )

        self.assertEqual(gate_result.candidate_result.rejection_reason, "no_contest_fmax_gain")
        self.assertIsNone(gate_result.equivalence_result)
        self.assertEqual(session.logical_edif_exports, [])
        self.assertEqual(session.opened[-1], self.official.resolve())

    def test_logical_hash_mismatch_blocks_promotion_even_with_gain(self) -> None:
        scratch = self.manager.create_scratch(3)
        scratch.path.write_text("candidate", encoding="utf-8")
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.10, fmax=243.902439),
            logical_content={
                self.official.resolve(): "logical_before",
                scratch.path.resolve(): "logical_after",
            },
        )

        gate_result = run_promotion_gate(
            request=self._request(scratch.path),
            vivado_session=session,
            checkpoint_manager=self.manager,
            rw_worker=FakeRwWorker(),
        )
        result = gate_result.candidate_result

        self.assertEqual(result.outcome, CandidateOutcome.REJECTED)
        self.assertEqual(result.rejection_reason, EQUIVALENCE_FAILED)
        self.assertFalse(gate_result.equivalence_result.ok)
        self.assertEqual(self.official.read_text(encoding="utf-8"), "input")
        self.assertEqual(session.opened[-1], self.official.resolve())

    def test_passing_candidate_promotes_through_checkpoint_manager(self) -> None:
        scratch = self.manager.create_scratch(4)
        scratch.path.write_text("candidate", encoding="utf-8")
        session = FakePromotionSession(
            fast_gate=_fast_gate(),
            contest_after=_metrics(wns=-0.10, fmax=243.902439),
            logical_content={
                self.official.resolve(): "same_logical_netlist",
                scratch.path.resolve(): "same_logical_netlist",
            },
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
        self.assertIsNone(result.rejection_reason)
        self.assertGreater(result.delta_fmax_mhz, 0.0)
        self.assertEqual(self.official.read_text(encoding="utf-8"), "candidate")
        self.assertEqual(session.opened[-1], self.official.resolve())
        self.assertEqual(rw_worker.reloaded[-1], self.official.resolve())

    def test_missing_equivalence_artifact_blocks_promotion(self) -> None:
        scratch = self.manager.create_scratch(5)
        original = promotion_gate_module.evaluate_equivalence

        def fake_equivalence(**kwargs):
            return EquivalenceResult(
                candidate_id=kwargs["candidate_id"],
                iteration=kwargs["iteration"],
                action_id=kwargs["action_id"],
                required=True,
                mode=EquivalenceMode.EXACT_LOGICAL_HASH,
                ok=True,
                outcome=EquivalenceOutcome.PASS,
                artifact_path=WORK / "missing.equivalence.json",
                failure_reason_code=EquivalenceReasonCode.LOGICAL_HASH_MATCH,
                before_logical_fingerprint="logical:a",
                after_logical_fingerprint="logical:a",
            )

        promotion_gate_module.evaluate_equivalence = fake_equivalence
        try:
            gate_result = run_promotion_gate(
                request=self._request(scratch.path),
                vivado_session=FakePromotionSession(
                    fast_gate=_fast_gate(),
                    contest_after=_metrics(wns=-0.10, fmax=243.902439),
                ),
                checkpoint_manager=self.manager,
                rw_worker=FakeRwWorker(),
            )
        finally:
            promotion_gate_module.evaluate_equivalence = original

        self.assertEqual(
            gate_result.candidate_result.rejection_reason,
            EQUIVALENCE_ARTIFACT_MISSING,
        )
        self.assertEqual(self.official.read_text(encoding="utf-8"), "input")

    def _request(self, scratch: Path) -> PromotionGateRequest:
        return PromotionGateRequest(
            candidate_id=f"candidate-{scratch.stem}",
            iteration=1,
            action_id="p4.validation_noop",
            action_params={"mode": "noop"},
            equivalence_mode=EquivalenceMode.EXACT_LOGICAL_HASH,
            contest_clock="clk_fpl26contest",
            current_best_checkpoint=self.official,
            current_best_metrics=_metrics(wns=-0.25, fmax=235.294118),
            scratch_checkpoint=scratch,
            equivalence_artifact_dir=self.artifact_root / "equivalence" / "bench" / "run-001",
        )


class FakePromotionSession:
    def __init__(
        self,
        *,
        fast_gate: FastGateResult,
        contest_after: ContestClockMetrics,
        logical_content: dict[Path, str] | None = None,
    ) -> None:
        self.fast_gate = fast_gate
        self.contest_after = contest_after
        self.logical_content = logical_content or {}
        self.opened: list[Path] = []
        self.logical_edif_exports: list[tuple[Path, Path]] = []

    def open_checkpoint(self, dcp_path: str | Path) -> None:
        self.opened.append(Path(dcp_path).resolve())

    def run_fast_gate(self) -> FastGateResult:
        return self.fast_gate

    def query_contest_clock(self, clock_name: str) -> ContestClockMetrics:
        return self.contest_after

    def write_logical_edif(self, checkpoint_path: str | Path, edif_path: str | Path) -> object:
        checkpoint = Path(checkpoint_path).resolve()
        edif = Path(edif_path)
        self.logical_edif_exports.append((checkpoint, edif))
        edif.parent.mkdir(parents=True, exist_ok=True)
        logical = self.logical_content.get(checkpoint, "same_logical_netlist")
        edif.write_text(f"(edif {logical})\n", encoding="utf-8")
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


def _candidate_records(root: Path) -> list[dict]:
    records = []
    for path in (root / "runs" / "bench" / "run-001").glob("*.candidate.json"):
        records.append(json.loads(path.read_text(encoding="utf-8")))
    return records


def _metrics(*, wns: float, fmax: float) -> ContestClockMetrics:
    return ContestClockMetrics(
        clock_name="clk_fpl26contest",
        period_ns=4.0,
        wns_ns=wns,
        fmax_mhz=fmax,
        path_group="clk_fpl26contest",
    )


def _fast_gate(
    *,
    route_ok: bool = True,
    hold_ok: bool = True,
    pulse_width_ok: bool = True,
) -> FastGateResult:
    return FastGateResult(
        route_ok=route_ok,
        hold_pulse=HoldPulseResult(
            hold_ok=hold_ok,
            pulse_width_ok=pulse_width_ok,
            hold_wns_ns=0.01 if hold_ok else -0.01,
            pulse_width_violations=0 if pulse_width_ok else 1,
        ),
        raw_line="fixture",
    )


if __name__ == "__main__":
    unittest.main()
