from __future__ import annotations

import json
import shutil
import unittest
from dataclasses import replace
from pathlib import Path
from typing import Any

from fpl26_agent.config import PathConfig, load_config, repo_root
from fpl26_agent.controller import (
    CLUSTERED_REPLICATION_PLANNING_FAILED,
    ITERATION_BOUND,
    run_control_loop,
    run_phase6_control_loop,
)
from fpl26_agent.metrics.contest_clock import ContestClockMetrics, ContestCriticalPath
from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.policy.action_catalog import ActionCatalogEntry, ImplementationStatus
from fpl26_agent.recipes.clustered_replication import (
    FF_DRIVER_FANOUT_REPLICATION,
    ClusteredReplicationPlan,
    normalize_clustered_replication_params,
)
from fpl26_agent.types import ActionId, CandidateOutcome, EquivalenceMode
from fpl26_agent.validation.checkpoint_manager import fingerprint_checkpoint
from tests.p6_replication_fixtures import refresh_digest, replication_certificate


WORK = repo_root() / "tests" / "integration" / "work" / "controller_phase6_replication"


class Phase6ReplicationControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        shutil.rmtree(WORK, ignore_errors=True)
        WORK.mkdir(parents=True, exist_ok=True)
        self.input_dcp = WORK / "phase6_input.dcp"
        self.output_dcp = WORK / "official_output.dcp"
        self.input_dcp.write_text("input", encoding="utf-8")
        self.config = _loop_config()

    def tearDown(self) -> None:
        shutil.rmtree(WORK, ignore_errors=True)

    def test_general_control_loop_requires_explicit_current_phase(self) -> None:
        session = Phase6FakeSession(
            contest_metrics=[_metrics(wns=-0.25, fmax=235.294118)],
        )
        rw_worker = Phase6FakeRwWorker()

        with self.assertRaises(TypeError):
            run_control_loop(
                input_dcp=self.input_dcp,
                output_dcp=self.output_dcp,
                contest_clock="clk_fpl26contest",
                config=self.config,
                run_id="run-missing-phase",
                max_iterations=1,
                vivado_session_factory=lambda: session,
                rw_worker_factory=lambda: rw_worker,
                action_catalog=(_replication_entry(ActionId.REPLICATE_CLUSTERED_SMALL.value),),
            )

        self.assertEqual(session.opened, [])
        self.assertEqual(rw_worker.reloaded, [])
        self.assertEqual(rw_worker.apply_requests, [])
        self.assertFalse(self.output_dcp.exists())

    def test_phase6_compatibility_wrapper_passes_phase6(self) -> None:
        session = Phase6FakeSession(
            contest_metrics=[
                _metrics(wns=-0.25, fmax=235.294118),
                _metrics(wns=-0.25, fmax=235.294118),
            ],
        )
        rw_worker = Phase6FakeRwWorker()

        result = run_phase6_control_loop(
            input_dcp=self.input_dcp,
            output_dcp=self.output_dcp,
            contest_clock="clk_fpl26contest",
            config=self.config,
            run_id="run-phase6-wrapper",
            max_iterations=1,
            vivado_session_factory=lambda: session,
            rw_worker_factory=lambda: rw_worker,
            action_catalog=(_replication_entry(ActionId.REPLICATE_CLUSTERED_SMALL.value),),
        )

        self.assertEqual(
            result.candidate_results[0].action_id,
            ActionId.REPLICATE_CLUSTERED_SMALL.value,
        )
        self.assertEqual(result.candidate_results[0].outcome, CandidateOutcome.REJECTED)
        self.assertEqual(len(rw_worker.apply_requests), 1)

    def test_small_and_medium_replication_promote_through_certificate_gate(self) -> None:
        for action_id in (
            ActionId.REPLICATE_CLUSTERED_SMALL.value,
            ActionId.REPLICATE_CLUSTERED_MEDIUM.value,
        ):
            with self.subTest(action_id=action_id):
                shutil.rmtree(WORK / "scratch", ignore_errors=True)
                shutil.rmtree(WORK / "artifacts", ignore_errors=True)
                self.output_dcp.unlink(missing_ok=True)
                session = Phase6FakeSession(
                    contest_metrics=[
                        _metrics(wns=-0.25, fmax=235.294118),
                        _metrics(wns=-0.10, fmax=243.902439),
                        _metrics(wns=-0.10, fmax=243.902439),
                    ],
                )
                rw_worker = Phase6FakeRwWorker()

                result = run_control_loop(
                    input_dcp=self.input_dcp,
                    output_dcp=self.output_dcp,
                    contest_clock="clk_fpl26contest",
                    config=self.config,
                    run_id=f"run-{action_id.rsplit('.', 1)[-1]}",
                    max_iterations=1,
                    vivado_session_factory=lambda: session,
                    rw_worker_factory=lambda: rw_worker,
                    action_catalog=(_replication_entry(action_id),),
                    current_phase=6,
                )

                candidate = result.candidate_results[0]
                self.assertEqual(candidate.outcome, CandidateOutcome.PROMOTED)
                self.assertTrue(candidate.promoted)
                self.assertEqual(candidate.action_id, action_id)
                self.assertEqual(candidate.equivalence_mode, EquivalenceMode.RECIPE_CERTIFICATE)
                self.assertEqual(self.output_dcp.read_text(encoding="utf-8"), "replicated:top/src_ff/fanout_net,top/src_ff_rep0/fanout_net")
                self.assertEqual(len(result.replication_certificate_artifact_paths), 1)
                self.assertFalse(result.recipe_provenance_artifact_paths)
                artifact = json.loads(
                    next(result.equivalence_artifact_dir.glob("*.equivalence.json")).read_text(
                        encoding="utf-8"
                    )
                )
                self.assertEqual(
                    artifact["certificate_validation_status"],
                    "p6_clustered_replication_valid",
                )
                self.assertEqual(rw_worker.apply_requests[0]["action_id"], action_id)

    def test_no_gain_replication_rejects_before_equivalence_and_restores_both_engines(self) -> None:
        session = Phase6FakeSession(
            contest_metrics=[
                _metrics(wns=-0.25, fmax=235.294118),
                _metrics(wns=-0.25, fmax=235.294118),
            ],
        )
        rw_worker = Phase6FakeRwWorker()

        result = run_control_loop(
            input_dcp=self.input_dcp,
            output_dcp=self.output_dcp,
            contest_clock="clk_fpl26contest",
            config=self.config,
            run_id="run-no-gain",
            max_iterations=1,
            vivado_session_factory=lambda: session,
            rw_worker_factory=lambda: rw_worker,
            action_catalog=(_replication_entry(ActionId.REPLICATE_CLUSTERED_SMALL.value),),
            current_phase=6,
        )

        candidate = result.candidate_results[0]
        self.assertEqual(candidate.outcome, CandidateOutcome.REJECTED)
        self.assertEqual(candidate.rejection_reason, "clean_topology_no_fmax_gain")
        self.assertFalse(list(result.equivalence_artifact_dir.glob("*.equivalence.json")))
        working = (WORK / "scratch" / "working_best_0.dcp").resolve()
        scratch = (WORK / "scratch" / "scratch_1.dcp").resolve()
        self.assertEqual(session.opened, [working, scratch, working])
        self.assertEqual(rw_worker.reloaded, [working, working])
        self.assertFalse(scratch.exists())
        self.assertEqual(self.output_dcp.read_text(encoding="utf-8"), "input")

    def test_fast_gate_failure_after_replication_rejects_and_restores_both_engines(self) -> None:
        session = Phase6FakeSession(
            contest_metrics=[_metrics(wns=-0.25, fmax=235.294118)],
            fast_gates=[_fast_gate(), _fast_gate(route_ok=False)],
        )
        rw_worker = Phase6FakeRwWorker()

        result = run_control_loop(
            input_dcp=self.input_dcp,
            output_dcp=self.output_dcp,
            contest_clock="clk_fpl26contest",
            config=self.config,
            run_id="run-fast-gate",
            max_iterations=1,
            vivado_session_factory=lambda: session,
            rw_worker_factory=lambda: rw_worker,
            action_catalog=(_replication_entry(ActionId.REPLICATE_CLUSTERED_SMALL.value),),
            current_phase=6,
        )

        candidate = result.candidate_results[0]
        working = (WORK / "scratch" / "working_best_0.dcp").resolve()
        scratch = (WORK / "scratch" / "scratch_1.dcp").resolve()
        self.assertEqual(candidate.outcome, CandidateOutcome.REJECTED)
        self.assertEqual(candidate.rejection_reason, "route_not_clean")
        self.assertFalse(list(result.equivalence_artifact_dir.glob("*.equivalence.json")))
        self.assertEqual(session.opened, [working, scratch, working])
        self.assertEqual(rw_worker.reloaded, [working, working])
        self.assertFalse(scratch.exists())
        self.assertFalse(candidate.promoted)
        self.assertEqual(self.output_dcp.read_text(encoding="utf-8"), "input")

    def test_invalid_replication_certificate_blocks_timing_gain(self) -> None:
        session = Phase6FakeSession(
            contest_metrics=[
                _metrics(wns=-0.25, fmax=235.294118),
                _metrics(wns=-0.10, fmax=243.902439),
            ],
        )
        rw_worker = Phase6FakeRwWorker(invalid_certificate=True)

        result = run_control_loop(
            input_dcp=self.input_dcp,
            output_dcp=self.output_dcp,
            contest_clock="clk_fpl26contest",
            config=self.config,
            run_id="run-bad-cert",
            max_iterations=1,
            vivado_session_factory=lambda: session,
            rw_worker_factory=lambda: rw_worker,
            action_catalog=(_replication_entry(ActionId.REPLICATE_CLUSTERED_SMALL.value),),
            current_phase=6,
        )

        candidate = result.candidate_results[0]
        self.assertEqual(candidate.outcome, CandidateOutcome.REJECTED)
        self.assertEqual(candidate.rejection_reason, "equivalence_failed")
        artifact = json.loads(
            next(result.equivalence_artifact_dir.glob("*.equivalence.json")).read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(
            artifact["certificate_validation_status"],
            "p6_clustered_replication_invalid",
        )
        self.assertEqual(self.output_dcp.read_text(encoding="utf-8"), "input")

    def test_planning_error_response_records_rejected_result_without_dirty_cleanup(self) -> None:
        session = Phase6FakeSession(
            contest_metrics=[_metrics(wns=-0.25, fmax=235.294118)],
        )
        rw_worker = Phase6FakeRwWorker(
            plan_behaviors=[
                {
                    "status": "error",
                    "rejection_reason": "rapidwright_checkpoint_identity_mismatch",
                }
            ],
        )

        result = run_control_loop(
            input_dcp=self.input_dcp,
            output_dcp=self.output_dcp,
            contest_clock="clk_fpl26contest",
            config=self.config,
            run_id="run-planning-error",
            max_iterations=1,
            vivado_session_factory=lambda: session,
            rw_worker_factory=lambda: rw_worker,
            action_catalog=(_replication_entry(ActionId.REPLICATE_CLUSTERED_SMALL.value),),
            current_phase=6,
        )

        candidate = result.candidate_results[0]
        working = (WORK / "scratch" / "working_best_0.dcp").resolve()
        scratch = (WORK / "scratch" / "scratch_1.dcp").resolve()
        self.assertEqual(candidate.outcome, CandidateOutcome.REJECTED)
        self.assertEqual(
            candidate.rejection_reason,
            "rapidwright_checkpoint_identity_mismatch",
        )
        self.assertIsNone(candidate.scratch_dcp)
        self.assertIsNone(candidate.rollback_source)
        self.assertFalse(result.replication_certificate_artifact_paths)
        self.assertFalse(list(result.equivalence_artifact_dir.glob("*.equivalence.json")))
        self.assertEqual(session.opened, [working])
        self.assertEqual(session.route_runs, [])
        self.assertEqual(rw_worker.reloaded, [working])
        self.assertEqual(len(rw_worker.plan_requests), 1)
        self.assertEqual(rw_worker.apply_requests, [])
        self.assertFalse(scratch.exists())
        self.assertEqual(self.output_dcp.read_text(encoding="utf-8"), "input")
        self.assertEqual(len(list(result.run_artifact_dir.glob("*.candidate.json"))), 1)
        self.assertTrue((result.run_artifact_dir / "regressions.jsonl").exists())

    def test_planning_exception_records_stable_rejected_result_without_dirty_cleanup(self) -> None:
        session = Phase6FakeSession(
            contest_metrics=[_metrics(wns=-0.25, fmax=235.294118)],
        )
        rw_worker = Phase6FakeRwWorker(
            plan_behaviors=[RuntimeError("worker planning exploded")],
        )

        result = run_control_loop(
            input_dcp=self.input_dcp,
            output_dcp=self.output_dcp,
            contest_clock="clk_fpl26contest",
            config=self.config,
            run_id="run-planning-exception",
            max_iterations=1,
            vivado_session_factory=lambda: session,
            rw_worker_factory=lambda: rw_worker,
            action_catalog=(_replication_entry(ActionId.REPLICATE_CLUSTERED_SMALL.value),),
            current_phase=6,
        )

        candidate = result.candidate_results[0]
        working = (WORK / "scratch" / "working_best_0.dcp").resolve()
        scratch = (WORK / "scratch" / "scratch_1.dcp").resolve()
        self.assertEqual(candidate.outcome, CandidateOutcome.REJECTED)
        self.assertEqual(
            candidate.rejection_reason,
            CLUSTERED_REPLICATION_PLANNING_FAILED,
        )
        self.assertIsNone(candidate.scratch_dcp)
        self.assertIsNone(candidate.rollback_source)
        self.assertEqual(session.opened, [working])
        self.assertEqual(rw_worker.reloaded, [working])
        self.assertEqual(rw_worker.apply_requests, [])
        self.assertFalse(scratch.exists())

    def test_failed_planning_key_does_not_block_different_replication_action(self) -> None:
        session = Phase6FakeSession(
            contest_metrics=[
                _metrics(wns=-0.25, fmax=235.294118),
                _metrics(wns=-0.25, fmax=235.294118),
            ],
        )
        rw_worker = Phase6FakeRwWorker(
            plan_behaviors=[
                {
                    "status": "error",
                    "rejection_reason": "rapidwright_checkpoint_identity_mismatch",
                }
            ],
        )

        result = run_control_loop(
            input_dcp=self.input_dcp,
            output_dcp=self.output_dcp,
            contest_clock="clk_fpl26contest",
            config=self.config,
            run_id="run-planning-then-medium",
            max_iterations=2,
            vivado_session_factory=lambda: session,
            rw_worker_factory=lambda: rw_worker,
            action_catalog=(
                _replication_entry(ActionId.REPLICATE_CLUSTERED_SMALL.value),
                _replication_entry(ActionId.REPLICATE_CLUSTERED_MEDIUM.value),
            ),
            current_phase=6,
        )

        self.assertEqual(
            [candidate.action_id for candidate in result.candidate_results],
            [
                ActionId.REPLICATE_CLUSTERED_SMALL.value,
                ActionId.REPLICATE_CLUSTERED_MEDIUM.value,
            ],
        )
        self.assertEqual(
            result.candidate_results[0].rejection_reason,
            "rapidwright_checkpoint_identity_mismatch",
        )
        self.assertEqual(
            result.candidate_results[1].rejection_reason,
            "clean_topology_no_fmax_gain",
        )
        self.assertEqual(
            [request["action_id"] for request in rw_worker.plan_requests],
            [
                ActionId.REPLICATE_CLUSTERED_SMALL.value,
                ActionId.REPLICATE_CLUSTERED_MEDIUM.value,
            ],
        )
        self.assertEqual(
            [request["action_id"] for request in rw_worker.apply_requests],
            [ActionId.REPLICATE_CLUSTERED_MEDIUM.value],
        )

    def test_worker_apply_failure_records_rejected_attempt_and_restores_both_engines(self) -> None:
        session = Phase6FakeSession(
            contest_metrics=[_metrics(wns=-0.25, fmax=235.294118)],
        )
        rw_worker = Phase6FakeRwWorker(apply_error=True)

        result = run_control_loop(
            input_dcp=self.input_dcp,
            output_dcp=self.output_dcp,
            contest_clock="clk_fpl26contest",
            config=self.config,
            run_id="run-worker-fail",
            max_iterations=1,
            vivado_session_factory=lambda: session,
            rw_worker_factory=lambda: rw_worker,
            action_catalog=(_replication_entry(ActionId.REPLICATE_CLUSTERED_SMALL.value),),
            current_phase=6,
        )

        self.assertEqual(result.stop_reason, ITERATION_BOUND)
        working = (WORK / "scratch" / "working_best_0.dcp").resolve()
        scratch = (WORK / "scratch" / "scratch_1.dcp").resolve()
        candidate = result.candidate_results[0]
        self.assertEqual(candidate.outcome, CandidateOutcome.REJECTED)
        self.assertEqual(candidate.rejection_reason, "rw_replication_apply_failed")
        self.assertEqual(candidate.action_id, ActionId.REPLICATE_CLUSTERED_SMALL.value)
        self.assertEqual(
            candidate.action_params,
            normalize_clustered_replication_params(
                action_id=ActionId.REPLICATE_CLUSTERED_SMALL.value,
                params=_replication_params(),
            ).to_action_params(),
        )
        self.assertEqual(candidate.checkpoint_path, scratch)
        self.assertEqual(candidate.scratch_dcp, scratch)
        self.assertEqual(candidate.rollback_source, str(working))
        self.assertFalse(candidate.promoted)
        self.assertTrue(candidate.equivalence_required)
        self.assertEqual(candidate.equivalence_mode, EquivalenceMode.RECIPE_CERTIFICATE)
        self.assertIsNone(candidate.equivalence_ok)
        self.assertEqual(candidate.equivalence_outcome.value, "NOT_RUN")
        self.assertIsNone(candidate.equivalence_artifact_path)
        self.assertFalse(result.replication_certificate_artifact_paths)
        self.assertFalse(list(result.equivalence_artifact_dir.glob("*.equivalence.json")))
        self.assertEqual(session.opened, [working, working])
        self.assertEqual(rw_worker.reloaded, [working, working])
        self.assertFalse(scratch.exists())
        self.assertEqual(self.output_dcp.read_text(encoding="utf-8"), "input")
        self.assertEqual(len(list(result.run_artifact_dir.glob("*.candidate.json"))), 1)
        self.assertTrue((result.run_artifact_dir / "regressions.jsonl").exists())

    def test_replication_cleanup_failure_raises_instead_of_returning_rejected_result(self) -> None:
        session = Phase6FakeSession(
            contest_metrics=[_metrics(wns=-0.25, fmax=235.294118)],
        )
        rw_worker = Phase6FakeRwWorker(apply_error=True, fail_reload_after=1)

        with self.assertRaisesRegex(RuntimeError, "rw reload failed"):
            run_control_loop(
                input_dcp=self.input_dcp,
                output_dcp=self.output_dcp,
                contest_clock="clk_fpl26contest",
                config=self.config,
                run_id="run-cleanup-fail",
                max_iterations=1,
                vivado_session_factory=lambda: session,
                rw_worker_factory=lambda: rw_worker,
                action_catalog=(_replication_entry(ActionId.REPLICATE_CLUSTERED_SMALL.value),),
                current_phase=6,
            )

    def test_failed_replication_scope_does_not_block_different_scope_same_action(self) -> None:
        session = Phase6FakeSession(
            contest_metrics=[
                _metrics(wns=-0.25, fmax=235.294118),
                _metrics(wns=-0.25, fmax=235.294118),
                _metrics(wns=-0.25, fmax=235.294118),
            ],
        )
        rw_worker = Phase6FakeRwWorker(plan_object_names=["top/src_ff_a", "top/src_ff_b"])

        result = run_control_loop(
            input_dcp=self.input_dcp,
            output_dcp=self.output_dcp,
            contest_clock="clk_fpl26contest",
            config=self.config,
            run_id="run-scope-key",
            max_iterations=2,
            vivado_session_factory=lambda: session,
            rw_worker_factory=lambda: rw_worker,
            action_catalog=(_replication_entry(ActionId.REPLICATE_CLUSTERED_SMALL.value),),
            current_phase=6,
        )

        self.assertEqual(len(result.candidate_results), 2)
        self.assertEqual(len(rw_worker.apply_requests), 2)
        self.assertEqual(
            [request["replication_plan"]["selected_object"]["source_cell"] for request in rw_worker.apply_requests],
            ["top/src_ff_a", "top/src_ff_b"],
        )
        self.assertEqual(session.critical_path_queries, 1)


class Phase6FakeSession:
    def __init__(
        self,
        *,
        contest_metrics: list[ContestClockMetrics],
        fast_gates: list[FastGateResult] | None = None,
    ) -> None:
        self.contest_metrics = list(contest_metrics)
        self.fast_gates = list(fast_gates or [])
        self.opened: list[Path] = []
        self.route_runs: list[tuple[str, tuple[str, ...], tuple[str, ...], int]] = []
        self.current_content = ""
        self.critical_path_queries = 0

    def __enter__(self) -> Phase6FakeSession:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def open_checkpoint(self, dcp_path: str | Path) -> None:
        path = Path(dcp_path).resolve()
        self.opened.append(path)
        self.current_content = path.read_text(encoding="utf-8")

    def query_contest_clock(self, clock_name: str) -> ContestClockMetrics:
        return self.contest_metrics.pop(0)

    def query_contest_critical_paths(self, clock_name: str, max_paths: int):
        self.critical_path_queries += 1
        return contest_paths(clock_name)

    def run_fast_gate(self) -> FastGateResult:
        if self.fast_gates:
            return self.fast_gates.pop(0)
        return _fast_gate()

    def run_route_repair(
        self,
        *,
        net_names,
        pin_names=(),
        repair_mode: str,
        timeout_sec: int,
    ) -> object:
        nets = tuple(net_names)
        pins = tuple(pin_names)
        self.route_runs.append((repair_mode, nets, pins, timeout_sec))
        self.current_content = f"replicated:{','.join(nets or pins)}"
        return object()

    def save_checkpoint(self, dcp_path: str | Path) -> object:
        Path(dcp_path).resolve().write_text(self.current_content, encoding="utf-8")
        return object()

    def write_logical_edif(self, checkpoint_path: str | Path, edif_path: str | Path) -> object:
        raise AssertionError("P6 certificate equivalence must not export logical EDIF")

    def write_logical_edif_current(self, edif_path: str | Path) -> object:
        raise AssertionError("P6 certificate equivalence must not export logical EDIF")


class Phase6FakeRwWorker:
    def __init__(
        self,
        *,
        apply_error: bool = False,
        invalid_certificate: bool = False,
        fail_reload_after: int | None = None,
        plan_object_names: list[str] | None = None,
        plan_behaviors: list[object] | None = None,
    ) -> None:
        self.apply_error = apply_error
        self.invalid_certificate = invalid_certificate
        self.fail_reload_after = fail_reload_after
        self.plan_object_names = list(plan_object_names or ["top/src_ff"])
        self.plan_behaviors = list(plan_behaviors or [])
        self.plan_index = 0
        self.reloaded: list[Path] = []
        self.reload_attempts = 0
        self.plan_requests: list[dict[str, Any]] = []
        self.apply_requests: list[dict[str, Any]] = []

    def __enter__(self) -> Phase6FakeRwWorker:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def reload_from(self, dcp_path: str | Path):
        path = Path(dcp_path).resolve()
        self.reload_attempts += 1
        if (
            self.fail_reload_after is not None
            and self.reload_attempts > self.fail_reload_after
        ):
            raise RuntimeError("rw reload failed")
        self.reloaded.append(path)
        identity = fingerprint_checkpoint(path)
        return _Response(
            {
                "current_path": str(identity.path),
                "byte_count": identity.byte_count,
                "sha256": identity.sha256,
            }
        )

    def get_feature_snapshot(self, checkpoint, feature_extraction, contest_critical_paths):
        return _Response(worker_feature_fixture())

    def plan_clustered_replication(self, **kwargs):
        self.plan_requests.append(kwargs)
        if self.plan_behaviors:
            behavior = self.plan_behaviors.pop(0)
            if isinstance(behavior, Exception):
                raise behavior
            if isinstance(behavior, dict):
                return _Response(behavior)
            raise TypeError(f"Unsupported plan behavior: {behavior!r}")
        object_name = self.plan_object_names[min(self.plan_index, len(self.plan_object_names) - 1)]
        self.plan_index += 1
        plan = _replication_plan(
            action_id=kwargs["action_id"],
            action_params=kwargs["action_params"],
            source_checkpoint_identity=kwargs["source_checkpoint_identity"],
            source_cell=object_name,
        )
        return _Response({"status": "ok", "replication_plan": plan})

    def apply_clustered_replication(self, **kwargs):
        self.apply_requests.append(kwargs)
        if self.apply_error:
            return _Response(
                {
                    "status": "error",
                    "rejection_reason": "rw_replication_apply_failed",
                }
            )
        candidate = Path(kwargs["candidate_dcp_path"]).resolve()
        candidate.write_text("rw replicated candidate", encoding="utf-8")
        source_identity = kwargs["source_checkpoint_identity"]
        certificate = replication_certificate(
            Path(source_identity["path"]),
            candidate,
            candidate_id=str(kwargs["candidate_id"]),
            iteration=int(kwargs["iteration"]),
            action_id=str(kwargs["action_id"]),
        )
        certificate["worker_evidence"]["plan_digest"] = str(kwargs["plan_digest"])
        if self.invalid_certificate:
            certificate["original_sinks"][1]["logical_pin"] = certificate[
                "original_sinks"
            ][0]["logical_pin"]
        refresh_digest(certificate)
        identity = fingerprint_checkpoint(candidate)
        return _Response(
            {
                "status": "ok",
                "candidate_dcp_path": str(candidate),
                "source_checkpoint_identity": dict(source_identity),
                "candidate_checkpoint_identity": identity.to_dict(),
                "replication_plan": kwargs["replication_plan"],
                "replication_certificate": certificate,
                "repair_scope": certificate["vivado_repair_scope"],
                "changed_objects": certificate["changed_objects"],
            }
        )


class _Response:
    def __init__(self, result):
        self.result = result


def _replication_plan(
    *,
    action_id: str,
    action_params: dict[str, Any],
    source_checkpoint_identity: dict[str, Any],
    source_cell: str,
) -> dict[str, Any]:
    normalized = normalize_clustered_replication_params(
        action_id=action_id,
        params=action_params,
    )
    plan = ClusteredReplicationPlan(
        action_id=action_id,
        preset_ref=action_id,
        normalized_params=normalized,
        source_checkpoint_identity=source_checkpoint_identity,
        selected_object={
            "source_object_kind": "ff",
            "logical_name": source_cell,
            "source_cell": source_cell,
            "source_net": "top/src_ff/fanout_net",
            "driver_pin": f"{source_cell}/O",
        },
        replication_type=FF_DRIVER_FANOUT_REPLICATION,
        sink_clusters=(
            {"cluster_id": "original", "sink_pins": ["top/sink_a/D"]},
            {
                "cluster_id": "replica_0",
                "sink_pins": ["top/sink_b/D", "top/sink_c/D"],
            },
        ),
        selected_replica_count=1,
        placement_targets=(
            {
                "replica_id": "replica_0",
                "site": "SLICE_X40Y12",
                "bel": "AFF",
            },
        ),
        partition_evidence={
            "original_sink_pins": [
                "top/sink_a/D",
                "top/sink_b/D",
                "top/sink_c/D",
            ],
            "sink_partition": {
                "original": ["top/sink_a/D"],
                "replica_0": ["top/sink_b/D", "top/sink_c/D"],
            },
        },
        reason_tags=("fanout_cluster", "timing_region_balanced_v1"),
    )
    return plan.to_worker_plan()


def _replication_entry(action_id: str) -> ActionCatalogEntry:
    return ActionCatalogEntry(
        action_id=action_id,
        params=_replication_params(medium=action_id.endswith(".medium")),
        estimated_runtime_sec=300 if action_id.endswith(".medium") else 180,
        estimated_risk="medium",
        required_equivalence_mode=EquivalenceMode.RECIPE_CERTIFICATE,
        implementation_phase=6,
        implementation_status=ImplementationStatus.IMPLEMENTED,
        preset_ref=action_id,
    )


def _replication_params(*, medium: bool = False) -> dict[str, Any]:
    params = {
        "allowed_replication_types": [FF_DRIVER_FANOUT_REPLICATION],
        "max_candidate_objects": 12,
        "max_paths_scanned": 12,
        "max_candidate_sinks": 48,
        "max_sink_groups": 2,
        "max_replicas": 1,
        "max_cone_cells": 4,
        "max_cone_depth": 2,
        "max_changed_cells": 6,
        "max_changed_nets": 8,
        "placement_search_radius_tiles": 12,
        "cluster_policy": "timing_region_balanced_v1",
        "planning_root_generation_policy": "vivado_path_1_only_v1",
        "only_use_empty_sites": True,
        "repair_mode": "targeted_nets_delay",
        "timeout_sec": 180,
        "timing_estimate_enabled": True,
        "timing_estimate_use_for_pruning": False,
        "timing_estimate_strong_unfavorable_margin_ps": 150.0,
        "timing_estimate_max_boundary_to_output_ratio": 1.5,
        "timing_estimate_geometry_slack_ratio": 0.10,
        "clustered_sandbox_enabled": False,
        "clustered_sandbox_worker_count": 1,
        "clustered_sandbox_global_candidate_cap": 5,
        "clustered_sandbox_probe_budget": 512,
        "clustered_sandbox_close_relief_ratio": 0.90,
        "clustered_sandbox_safer_destination_relief_ratio": 0.75,
        "lut_min_moved_sink_fraction": 0.05,
        "lut_min_moved_sinks_per_replica": 2,
        "lut_boundary_benefit_gate_mode": "timing_prune_only",
        "ff_green_fanout_threshold": 4,
        "ff_model_eligible_min_fanout": 2,
        "ff_large_fanout_benefit_gate_mode": "timing_prune_only",
        "ff_placement_frontier_cap_per_partition": 4,
        "short_cone_benefit_gate_mode": "timing_prune_only",
        "short_cone_min_marginal_benefit_per_replica": 0.01,
        "timing_estimate_pruning_mode": "strong_only",
        "load_relief_path_impact_enabled": True,
        "load_relief_min_route_span_reduction": 0.02,
        "load_relief_min_fanout_drop": 1,
        "load_relief_min_moved_branch_outlier_score": 0.20,
        "load_relief_requires_timing_model": False,
        "short_cone_model_positive_cap_bump_enabled": False,
        "short_cone_model_positive_cap_bump_max_extra_replicas": 1,
        "short_cone_model_positive_cap_bump_min_benefit_ps": 50.0,
        "short_cone_model_positive_cap_bump_max_candidates": 1,
    }
    if medium:
        params.update(
            {
                "max_candidate_objects": 32,
                "max_paths_scanned": 64,
                "max_candidate_sinks": 96,
                "max_sink_groups": 5,
                "max_replicas": 4,
                "max_cone_cells": 12,
                "max_cone_depth": 4,
                "max_changed_cells": 18,
                "max_changed_nets": 24,
                "placement_search_radius_tiles": 30,
                "timeout_sec": 300,
            }
        )
    return params


def worker_feature_fixture():
    return {
        "schema_version": 1,
        "checkpoint_path": "fixture.dcp",
        "checkpoint_byte_count": 1,
        "checkpoint_sha256": "a" * 64,
        "lut_count": 10,
        "ff_count": 20,
        "dsp_count": 1,
        "bram_count": 2,
        "uram_count": 0,
        "cell_count": 33,
        "net_count": 44,
        "site_inst_count": 5,
        "clock_net_count": 1,
        "max_net_fanout": 128,
        "mean_net_fanout": 1.25,
        "critical_path_count": 1,
        "critical_path_source": "vivado_contest_paths",
        "net_delay_fraction_top20_mean": 0.2,
        "logic_delay_fraction_top20_mean": 0.8,
        "shared_net_count_top20": 24,
        "shared_cell_count_top20": 1,
        "max_shared_net_path_count": 4,
        "max_shared_cell_path_count": 1,
        "max_detour_ratio": 1.0,
        "mean_detour_ratio_top10": 1.0,
        "path_spread_tiles_mean": 10.0,
        "path_spread_tiles_max": 20.0,
        "critical_region_clb_site_headroom": 0.45,
        "fanout_hot_net_count": 4,
        "max_hot_net_fanout": 128,
        "fanout_cluster_score": 0.7,
        "fanout_cluster_score_max": 0.9,
        "congestion_score": 0.2,
        "clock_region_span_mean": 1.0,
        "hard_block_crossing_score": 0.0,
        "block_endpoint_mix": {"clb": 1.0},
        "route_fragility_score": 0.3,
    }


def contest_paths(clock_name: str):
    return (
        ContestCriticalPath(
            path_index=1,
            slack_ns=-0.1,
            requirement_ns=4.0,
            datapath_delay_ns=4.1,
            net_delay_ns=2.6,
            logic_delay_ns=1.5,
            logic_levels=3,
            group=clock_name,
            startpoint_pin="top/src_ff/C",
            endpoint_pin="top/sink_c/D",
            pins=("top/src_ff/O", "top/sink_b/D", "top/sink_c/D"),
            cells=("top/src_ff", "top/sink_b", "top/sink_c"),
            nets=("top/src_ff/fanout_net",),
            net_source_pins=("top/src_ff/O",),
            net_sink_pins=("top/sink_c/D",),
        ),
    )


def _loop_config():
    config = load_config()
    return replace(
        config,
        paths=PathConfig(
            output_root=WORK,
            scratch_root=WORK / "scratch",
            artifact_root=WORK / "artifacts",
            log_root=WORK / "logs",
            official_output_name="official_output.dcp",
            scratch_prefix="scratch_",
        ),
    )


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
    hold_wns_ns: float = 0.2,
) -> FastGateResult:
    return FastGateResult(
        route_ok=route_ok,
        hold_pulse=HoldPulseResult(
            hold_ok=hold_ok,
            pulse_width_ok=pulse_width_ok,
            hold_wns_ns=hold_wns_ns if hold_ok else -0.01,
            pulse_width_violations=0 if pulse_width_ok else 1,
        ),
        raw_line="fixture",
    )


if __name__ == "__main__":
    unittest.main()
