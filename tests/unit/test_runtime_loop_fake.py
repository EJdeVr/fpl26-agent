from __future__ import annotations

import shutil
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

from fpl26_agent.actions import build_default_action_registry
from fpl26_agent.config import load_config, repo_root
from fpl26_agent.diagnostics.policy import RunDiagnosticsPolicy
from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.planning import NullPlanner, PlannedAction, ScriptedPlanner
from fpl26_agent.runtime.context import RunContext, RunIdentity
from fpl26_agent.runtime.loop import MEASURE_ONLY, run_optimizer_loop
from fpl26_agent.runtime.measurement import CurrentMeasurement
from fpl26_agent.types import CandidateOutcome, CandidateResult, EquivalenceMode, EquivalenceOutcome
from fpl26_agent.validation.checkpoint_manager import fingerprint_checkpoint
from fpl26_agent.validation.promotion_gate import PromotionGateResult
from tests.evidence_fixtures import evidence_feature_snapshot_object


WORK = repo_root() / "tests" / "unit" / "_tmp_runtime_loop"


class FakeVivado:
    def __init__(self) -> None:
        self.opened: list[Path] = []
        self.saved: list[Path] = []
        self.physopt_calls: list[dict[str, object]] = []
        self.current: Path | None = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def open_checkpoint(self, dcp_path: str | Path) -> None:
        path = Path(dcp_path).resolve()
        self.opened.append(path)
        self.current = path

    def run_physopt_preset(self, **kwargs) -> None:
        self.physopt_calls.append(dict(kwargs))

    def run_candidate_group_physopt(self, **kwargs):
        self.physopt_calls.append(dict(kwargs))
        return SimpleNamespace(
            target_candidate_group_ids=tuple(kwargs.get("target_candidate_group_ids", ())),
            path_group_names=tuple(kwargs.get("target_candidate_group_ids", ())),
            group_path_commands=tuple(kwargs.get("group_path_commands", ())),
            cleanup_group_path_commands=tuple(kwargs.get("cleanup_group_path_commands", ())),
            physopt_command="phys_opt_design -routing_opt -path_groups {"
            + " ".join(kwargs.get("target_candidate_group_ids", ()))
            + "}",
            reports={},
            local_timing=(),
            global_timing=(),
            cleanup_succeeded=True,
        )

    def run_physopt_design(self, **kwargs):
        self.physopt_calls.append(dict(kwargs))
        path_group_names = tuple(kwargs.get("path_group_names", ()))
        command = "phys_opt_design " + " ".join(kwargs.get("physopt_options", ()))
        if path_group_names:
            command += " -path_groups {" + " ".join(path_group_names) + "}"
        return SimpleNamespace(
            target_candidate_group_ids=tuple(kwargs.get("target_candidate_group_ids", ())),
            path_group_names=path_group_names,
            group_path_commands=tuple(kwargs.get("group_path_commands", ())),
            cleanup_group_path_commands=tuple(kwargs.get("cleanup_group_path_commands", ())),
            physopt_command=command,
            reports={
                "report_dir": "reports",
                "global_timing_before": "reports/before.rpt",
                "global_timing_after": "reports/after.rpt",
                "report_phys_opt": "reports/physopt.rpt",
                "local_timing": {},
            },
            local_timing=(),
            global_timing=(
                SimpleNamespace(
                    label="before",
                    setup_wns_ns=-0.2,
                    setup_tns_ns=-2.0,
                    report_file=Path("reports/before.rpt"),
                ),
                SimpleNamespace(
                    label="after",
                    setup_wns_ns=-0.1,
                    setup_tns_ns=-1.0,
                    report_file=Path("reports/after.rpt"),
                ),
            ),
            cleanup_succeeded=True,
        )

    def save_checkpoint(self, dcp_path: str | Path) -> None:
        path = Path(dcp_path).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"candidate-{len(self.saved) + 1}", encoding="utf-8")
        self.saved.append(path)
        self.current = path


class FakeRwWorker:
    def __init__(self) -> None:
        self.reloaded: list[Path] = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def reload_from(self, dcp_path: str | Path):
        path = Path(dcp_path).resolve()
        self.reloaded.append(path)
        identity = fingerprint_checkpoint(path)
        return SimpleNamespace(
            result={
                "current_path": str(identity.path),
                "byte_count": identity.byte_count,
                "sha256": identity.sha256,
            }
        )

    def compute_design_size_features(self, *, checkpoint):
        return SimpleNamespace(
            result={
                "schema_version": "rapidwright_design_size_features_v2",
                "checkpoint_identity": checkpoint.to_dict(),
                "cell_count": 120,
                "net_count": 180,
                "used": {
                    "lut": 45,
                    "ff": 60,
                    "bram": 8,
                    "dsp": 12,
                    "uram": 0,
                },
                "utilization_fraction": {
                    "lut": 0.8459,
                    "ff": 0.5639,
                    "bram": 0.5714,
                    "dsp": 0.5455,
                    "uram": None,
                },
            }
        )


class RuntimeLoopFakeTests(unittest.TestCase):
    def setUp(self) -> None:
        shutil.rmtree(WORK, ignore_errors=True)
        WORK.mkdir(parents=True)
        self.input_dcp = WORK / "input.dcp"
        self.input_dcp.write_text("input", encoding="utf-8")
        self.output_dcp = WORK / "official_output.dcp"
        base_config = load_config(None, benchmark_id="unit_loop")
        self.config = replace(
            base_config,
            paths=replace(
                base_config.paths,
                scratch_root=WORK / "scratch",
                artifact_root=WORK / "artifacts",
                log_root=WORK / "logs",
            ),
        )

    def tearDown(self) -> None:
        shutil.rmtree(WORK, ignore_errors=True)

    def test_null_planner_measures_once_and_stops_without_candidate_mutation(self) -> None:
        vivado = FakeVivado()
        result = run_optimizer_loop(
            self._context(planner=NullPlanner(), vivado=vivado),
            measure_fn=_measurement_factory(),
        )

        self.assertEqual(result.stop_reason, "planner_no_action")
        self.assertEqual(result.candidate_count, 0)
        self.assertEqual(len(result.iterations), 1)
        self.assertEqual(vivado.physopt_calls, [])

    def test_zero_iterations_measures_once_and_stops_measure_only(self) -> None:
        measure = _measurement_factory()
        vivado = FakeVivado()

        result = run_optimizer_loop(
            self._context(
                planner=NullPlanner(),
                vivado=vivado,
                max_iterations=0,
            ),
            measure_fn=measure,
        )

        self.assertEqual(result.stop_reason, MEASURE_ONLY)
        self.assertEqual(result.candidate_count, 0)
        self.assertEqual(len(result.iterations), 0)
        self.assertEqual(measure.calls, 1)
        self.assertEqual(vivado.physopt_calls, [])

    def test_scripted_unknown_action_fails_before_tool_mutation(self) -> None:
        vivado = FakeVivado()
        result = run_optimizer_loop(
            self._context(
                planner=ScriptedPlanner(
                    [PlannedAction("missing.action", rationale="bad action")]
                ),
                vivado=vivado,
            ),
            measure_fn=_measurement_factory(),
        )

        self.assertEqual(result.status, "failed")
        self.assertIn("action_validation_failed", result.stop_reason)
        self.assertEqual(result.candidate_count, 0)
        self.assertEqual(vivado.physopt_calls, [])

    def test_scripted_physopt_action_records_one_attempt(self) -> None:
        result = run_optimizer_loop(
            self._context(
                planner=ScriptedPlanner(
                    [PlannedAction("physopt.runtime", rationale="smoke")]
                )
            ),
            measure_fn=_measurement_factory(),
            promotion_gate_fn=_promotion_gate(promoted=True),
        )

        self.assertEqual(result.candidate_count, 1)
        self.assertEqual(result.promoted_count, 1)
        self.assertEqual(result.action_attempts[0].action_id, "physopt.runtime")
        self.assertEqual(result.stop_reason, "iteration_bound")
        planner_records = result.artifacts["planner_records"]
        self.assertTrue(
            any(record.get("trace_type") == "action_prepared" for record in planner_records)
        )
        self.assertTrue(
            any(record.get("trace_type") == "action_execution" for record in planner_records)
        )
        prepared = next(
            record
            for record in planner_records
            if record.get("trace_type") == "action_prepared"
        )
        self.assertEqual(
            prepared["validated_params"]["physopt_mode"],
            "scoped_routing_opt",
        )
        self.assertEqual(
            prepared["validated_params"]["target_path_group_ids"],
            ["PG_AUTO_0"],
        )
        self.assertIn("attempt_key", prepared)
        self.assertNotIn("prepared_action", prepared)

        debug_result = run_optimizer_loop(
            self._context(
                planner=ScriptedPlanner(
                    [PlannedAction("physopt.runtime", rationale="smoke")]
                ),
                diagnostics_policy=RunDiagnosticsPolicy.from_profile("benchmark"),
            ),
            measure_fn=_measurement_factory(),
            promotion_gate_fn=_promotion_gate(promoted=True),
        )
        debug_prepared = next(
            record["prepared_action"]
            for record in debug_result.artifacts["planner_records"]
            if record.get("trace_type") == "action_prepared"
        )
        self.assertEqual(debug_prepared["params"]["physopt_mode"], "scoped_routing_opt")

    def test_rejected_candidate_restores_clean_best_state(self) -> None:
        rw_worker = FakeRwWorker()
        result = run_optimizer_loop(
            self._context(
                planner=ScriptedPlanner(
                    [PlannedAction("physopt.runtime", rationale="reject")]
                ),
                rw_worker=rw_worker,
            ),
            measure_fn=_measurement_factory(),
            promotion_gate_fn=_promotion_gate(promoted=False),
        )

        self.assertEqual(result.promoted_count, 0)
        self.assertEqual(result.rejected_count, 1)
        self.assertEqual(result.candidate_records[0]["rejection_reason"], "fake_reject")
        final_snapshot = result.artifacts["tool_state_snapshots"][-1]["state"]
        self.assertEqual(final_snapshot["engines"]["vivado"]["state"], "clean_best")
        self.assertEqual(final_snapshot["engines"]["rapidwright"]["state"], "clean_best")
        self.assertEqual(len(rw_worker.reloaded), 1)

    def test_promoted_candidate_triggers_remeasurement(self) -> None:
        measure = _measurement_factory()

        result = run_optimizer_loop(
            self._context(
                planner=ScriptedPlanner(
                    [PlannedAction("physopt.runtime", rationale="promote")]
                )
            ),
            measure_fn=measure,
            promotion_gate_fn=_promotion_gate(promoted=True),
        )

        self.assertEqual(measure.calls, 2)
        self.assertEqual(result.promoted_count, 1)
        self.assertEqual(result.final_metrics["fmax_mhz"], 102.0)

    def test_accepted_neutral_candidate_triggers_remeasurement_without_promoted_count(self) -> None:
        measure = _measurement_factory()

        result = run_optimizer_loop(
            self._context(
                planner=ScriptedPlanner(
                    [PlannedAction("physopt.runtime", rationale="neutral")]
                )
            ),
            measure_fn=measure,
            promotion_gate_fn=_neutral_promotion_gate(),
        )

        self.assertEqual(measure.calls, 2)
        self.assertEqual(result.promoted_count, 0)
        self.assertEqual(result.accepted_neutral_count, 1)
        self.assertEqual(result.rejected_count, 0)
        self.assertEqual(
            result.candidate_records[0]["outcome"],
            CandidateOutcome.ACCEPTED_NEUTRAL.value,
        )
        self.assertEqual(result.final_metrics["fmax_mhz"], 102.0)

    def _context(
        self,
        *,
        planner,
        vivado: FakeVivado | None = None,
        rw_worker: FakeRwWorker | None = None,
        max_iterations: int = 1,
        diagnostics_policy: RunDiagnosticsPolicy | None = None,
    ) -> RunContext:
        return RunContext.from_config(
            identity=RunIdentity(
                run_id="unit-run",
                benchmark_id="unit_loop",
                scenario_id="fake",
            ),
            config=self.config,
            input_dcp=self.input_dcp,
            official_output=self.output_dcp,
            max_iterations=max_iterations,
            vivado_session=vivado or FakeVivado(),
            rw_worker=rw_worker or FakeRwWorker(),
            action_registry=build_default_action_registry(),
            planner=planner,
            diagnostics_policy=diagnostics_policy,
        )


def _measurement_factory():
    def measure(**kwargs):
        measure.calls += 1
        metrics = ContestClockMetrics(
            clock_name="clk_fpl26contest",
            period_ns=10.0,
            wns_ns=float(measure.calls),
            fmax_mhz=100.0 + float(measure.calls),
            path_group="clk_fpl26contest",
        )
        fast_gate = FastGateResult(
            route_ok=True,
            hold_pulse=HoldPulseResult(
                hold_ok=True,
                pulse_width_ok=True,
                hold_wns_ns=0.1,
                pulse_width_violations=0,
            ),
            raw_line="fake",
        )
        snapshot = evidence_feature_snapshot_object()
        return CurrentMeasurement(
            checkpoint_identity=kwargs["checkpoint_identity"],
            benchmark_id=kwargs["benchmark_id"],
            contest_clock=kwargs["contest_clock"],
            metrics=metrics,
            critical_paths=(),
            fast_gate=fast_gate,
            feature_snapshot=snapshot,
            worker_features={},
            feature_extraction_result=SimpleNamespace(),
        )

    measure.calls = 0
    return measure


def _promotion_gate(*, promoted: bool):
    def promote(**kwargs):
        request = kwargs["request"]
        lifecycle = kwargs["checkpoint_lifecycle"]
        checkpoint_manager = kwargs["checkpoint_manager"]
        rw_worker = kwargs["rw_worker"]
        vivado_session = kwargs["vivado_session"]
        metrics_after = replace(
            request.current_best_metrics,
            wns_ns=request.current_best_metrics.wns_ns + (1.0 if promoted else 0.0),
            fmax_mhz=request.current_best_metrics.fmax_mhz + (1.0 if promoted else 0.0),
        )
        if promoted:
            lifecycle.promote_saved_candidate(
                candidate_id=request.candidate_id,
                rw_worker=rw_worker,
            )
            outcome = CandidateOutcome.PROMOTED
            rejection_reason = None
            rollback_source = None
        else:
            lifecycle.mark_candidate_rejected(candidate_id=request.candidate_id)
            restore = lifecycle.restore_after_rejection(
                vivado_session=vivado_session,
                rw_worker=rw_worker,
            )
            checkpoint_manager.discard_scratch(request.scratch_checkpoint)
            outcome = CandidateOutcome.REJECTED
            rejection_reason = "fake_reject"
            checkpoint = restore.rapidwright_checkpoint or restore.vivado_checkpoint
            rollback_source = None if checkpoint is None else str(checkpoint.path)
        result = CandidateResult(
            candidate_id=request.candidate_id,
            iteration=request.iteration,
            action_id=request.action_id,
            action_params=dict(request.action_params),
            checkpoint_path=request.scratch_checkpoint,
            scratch_dcp=request.scratch_checkpoint,
            official_output=checkpoint_manager.official_output,
            contest_before=request.current_best_metrics,
            contest_after=metrics_after,
            delta_fmax_mhz=metrics_after.fmax_mhz - request.current_best_metrics.fmax_mhz,
            delta_wns_ns=metrics_after.wns_ns - request.current_best_metrics.wns_ns,
            fast_gate=FastGateResult(
                route_ok=True,
                hold_pulse=HoldPulseResult(
                    hold_ok=True,
                    pulse_width_ok=True,
                    hold_wns_ns=0.1,
                    pulse_width_violations=0,
                ),
                raw_line="fake",
            ),
            outcome=outcome,
            promoted=promoted,
            rejection_reason=rejection_reason,
            rollback_source=rollback_source,
            equivalence_required=True,
            equivalence_mode=EquivalenceMode.RECIPE_CERTIFICATE,
            equivalence_ok=True if promoted else None,
            equivalence_outcome=(
                EquivalenceOutcome.PASS if promoted else EquivalenceOutcome.NOT_RUN
            ),
            equivalence_artifact_path=None,
        )
        kwargs["candidate_store"].write_candidate(result)
        kwargs["regression_log"].append_candidate(result)
        return PromotionGateResult(candidate_result=result, equivalence_result=None)

    return promote


def _neutral_promotion_gate():
    def accept_neutral(**kwargs):
        request = kwargs["request"]
        lifecycle = kwargs["checkpoint_lifecycle"]
        checkpoint_manager = kwargs["checkpoint_manager"]
        rw_worker = kwargs["rw_worker"]
        lifecycle.promote_saved_candidate(
            candidate_id=request.candidate_id,
            rw_worker=rw_worker,
        )
        result = CandidateResult(
            candidate_id=request.candidate_id,
            iteration=request.iteration,
            action_id=request.action_id,
            action_params=dict(request.action_params),
            checkpoint_path=request.scratch_checkpoint,
            scratch_dcp=request.scratch_checkpoint,
            official_output=checkpoint_manager.official_output,
            contest_before=request.current_best_metrics,
            contest_after=request.current_best_metrics,
            delta_fmax_mhz=0.0,
            delta_wns_ns=0.0,
            fast_gate=FastGateResult(
                route_ok=True,
                hold_pulse=HoldPulseResult(
                    hold_ok=True,
                    pulse_width_ok=True,
                    hold_wns_ns=0.1,
                    pulse_width_violations=0,
                ),
                raw_line="fake",
            ),
            outcome=CandidateOutcome.ACCEPTED_NEUTRAL,
            promoted=False,
            rejection_reason=None,
            rollback_source=None,
            equivalence_required=True,
            equivalence_mode=EquivalenceMode.RECIPE_CERTIFICATE,
            equivalence_ok=True,
            equivalence_outcome=EquivalenceOutcome.PASS,
            equivalence_artifact_path=None,
        )
        kwargs["candidate_store"].write_candidate(result)
        return PromotionGateResult(candidate_result=result, equivalence_result=None)

    return accept_neutral


if __name__ == "__main__":
    unittest.main()
