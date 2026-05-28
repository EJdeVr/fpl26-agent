from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
import time
from typing import Any

from fpl26_agent.actions import (
    Action,
    ActionExecutionRequest,
    ActionExecutionResult,
    ActionRegistry,
    PreparedAction,
    build_default_action_registry,
)
from fpl26_agent.history.candidate_store import CandidateStore
from fpl26_agent.history.regression_log import RegressionLog
from fpl26_agent.planning import NullPlanner, PlannerDecision, PlanningRequest
from fpl26_agent.runtime.context import RunContext
from fpl26_agent.runtime.measurement import CurrentMeasurement, measure_current_best
from fpl26_agent.runtime.results import (
    ActionAttemptRecord,
    PromotionSummary,
    RuntimeIteration,
    RuntimeRunResult,
    ToolCallSummary,
    json_ready,
)
from fpl26_agent.runtime.tool_state import ToolStateTracker
from fpl26_agent.types import (
    CandidateOutcome,
    CandidateResult,
    EquivalenceMode,
    EquivalenceOutcome,
)
from fpl26_agent.validation.equivalence import OfficialLogicalFingerprintCache
from fpl26_agent.validation.promotion_gate import (
    PromotionGateRequest,
    PromotionGateResult,
    run_promotion_gate,
)


ITERATION_BOUND = "iteration_bound"
MEASURE_ONLY = "measure_only"
PLANNER_NO_ACTION = "planner_no_action"
ACTION_VALIDATION_FAILED = "action_validation_failed"
UNSUPPORTED_RUNTIME_ACTION = "unsupported_runtime_action"

MeasureCurrentBestFn = Callable[..., CurrentMeasurement]
PromotionGateFn = Callable[..., PromotionGateResult]
CandidateStoreFactory = Callable[..., CandidateStore]
RegressionLogFactory = Callable[..., RegressionLog]


def run_optimizer_loop(
    context: RunContext,
    *,
    measure_fn: MeasureCurrentBestFn = measure_current_best,
    promotion_gate_fn: PromotionGateFn = run_promotion_gate,
    candidate_store_factory: CandidateStoreFactory = CandidateStore,
    regression_log_factory: RegressionLogFactory = RegressionLog,
) -> RuntimeRunResult:
    """Run the final-shaped optimizer loop for the first supported action path."""

    started = time.perf_counter()
    registry = _action_registry(context)
    planner = context.planner or NullPlanner()
    manager = context.checkpoint_manager
    initialization = manager.initialize_official()
    vivado_session = _require_session(context.vivado_session, "vivado_session")
    rw_worker = _require_session(context.rw_worker, "rw_worker")
    tool_state = ToolStateTracker(checkpoint_manager=manager)
    candidate_records: list[Mapping[str, Any]] = []
    action_attempts: list[ActionAttemptRecord] = []
    iterations: list[RuntimeIteration] = []
    planner_records: list[Mapping[str, Any]] = []
    tool_state_snapshots: list[Mapping[str, Any]] = []
    recipe_provenance_paths: list[Path] = []
    equivalence_artifact_paths: list[Path] = []
    previous_attempt_records: list[Mapping[str, Any]] = []
    official_fingerprint_cache = OfficialLogicalFingerprintCache()
    stop_reason = ITERATION_BOUND
    status = "completed"
    current_measurement: CurrentMeasurement | None = None
    baseline_measurement: CurrentMeasurement | None = None
    final_measurement: CurrentMeasurement | None = None
    store: CandidateStore | None = None
    regression_log: RegressionLog | None = None

    with vivado_session as active_vivado:
        with rw_worker as active_rw:
            loaded = tool_state.load_initial_best(
                vivado_session=active_vivado,
                rw_worker=active_rw,
            )
            tool_state_snapshots.append(
                _tool_state_record("initial_best_loaded", tool_state)
            )
            current_measurement = _measure(
                context=context,
                measure_fn=measure_fn,
                vivado_session=active_vivado,
                rw_worker=active_rw,
                checkpoint_identity=(
                    loaded.rapidwright_checkpoint
                    or tool_state.lifecycle.feature_checkpoint_identity()
                ),
                previous_attempts=tuple(previous_attempt_records),
            )
            baseline_measurement = current_measurement
            final_measurement = current_measurement
            benchmark_id = current_measurement.feature_snapshot.benchmark_id
            store = candidate_store_factory(
                context.paths.artifact_root,
                benchmark_id=benchmark_id,
                run_id=context.identity.run_id,
            )
            regression_log = regression_log_factory(
                context.paths.artifact_root,
                benchmark_id=benchmark_id,
                run_id=context.identity.run_id,
            )

            if context.budget.max_iterations == 0:
                stop_reason = MEASURE_ONLY
            for iteration in range(1, context.budget.max_iterations + 1):
                request = _planning_request(
                    context=context,
                    registry=registry,
                    iteration=iteration,
                    measurement=current_measurement,
                    previous_attempts=tuple(previous_attempt_records),
                )
                decision = planner.choose(request)
                planner_records.append(_planner_record(iteration, decision))
                if decision.kind == "stop":
                    stop_reason = decision.reason or PLANNER_NO_ACTION
                    iterations.append(
                        RuntimeIteration(
                            iteration_index=iteration,
                            measurement_before=current_measurement,
                            planned_action=decision.to_json_dict(),
                            stop_reason=stop_reason,
                        )
                    )
                    break
                if decision.kind == "invalid" or decision.action is None:
                    status = "failed"
                    stop_reason = (
                        f"{ACTION_VALIDATION_FAILED}: "
                        f"{decision.reason or 'invalid_planner_decision'}"
                    )
                    iterations.append(
                        RuntimeIteration(
                            iteration_index=iteration,
                            measurement_before=current_measurement,
                            planned_action=decision.to_json_dict(),
                            stop_reason=stop_reason,
                        )
                    )
                    break

                action = decision.action
                prepared_action, executable_action, validation_error = _prepare_runtime_action(
                    registry,
                    action,
                )
                if validation_error is not None:
                    status = "failed"
                    stop_reason = validation_error
                    iterations.append(
                        RuntimeIteration(
                            iteration_index=iteration,
                            action_id=action.action_id,
                            measurement_before=current_measurement,
                            planned_action=decision.to_json_dict(),
                            stop_reason=stop_reason,
                        )
                    )
                    break
                assert prepared_action is not None
                assert executable_action is not None

                candidate_id = _candidate_id(iteration, action.action_id)
                prepared_action = _with_candidate_metadata(
                    prepared_action,
                    candidate_id=candidate_id,
                )
                runtime_contract = executable_action.tool_contract.to_runtime_contract()
                try:
                    tool_state.assert_ready_for_action(runtime_contract)
                except Exception as exc:
                    status = "failed"
                    stop_reason = f"{ACTION_VALIDATION_FAILED}: {exc}"
                    iterations.append(
                        RuntimeIteration(
                            iteration_index=iteration,
                            action_id=action.action_id,
                            measurement_before=current_measurement,
                            planned_action=decision.to_json_dict(),
                            stop_reason=stop_reason,
                        )
                    )
                    break
                planner_records.append(
                    _action_prepared_record(iteration, prepared_action)
                )
                tool_state_snapshots.append(
                    _tool_state_record("before_action", tool_state, iteration=iteration)
                )
                result = _execute_action_attempt(
                    context=context,
                    active_vivado=active_vivado,
                    active_rw=active_rw,
                    executable_action=executable_action,
                    prepared_action=prepared_action,
                    runtime_contract=runtime_contract,
                    tool_state=tool_state,
                    store=store,
                    regression_log=regression_log,
                    current_measurement=current_measurement,
                    candidate_id=candidate_id,
                    iteration=iteration,
                    promotion_gate_fn=promotion_gate_fn,
                    official_fingerprint_cache=official_fingerprint_cache,
                    recipe_provenance_paths=recipe_provenance_paths,
                    planner_records=planner_records,
                )
                candidate_records.append(result.to_dict())
                if result.previous_attempt_record is not None:
                    previous_attempt_records.append(result.previous_attempt_record)
                action_attempts.append(_attempt_from_candidate(result))
                iterations.append(
                    RuntimeIteration(
                        iteration_index=iteration,
                        action_id=action.action_id,
                        outcome=result.outcome.value,
                        promoted=result.promoted,
                        rejection_reason=result.rejection_reason,
                        measurement_before=current_measurement,
                        planned_action=decision.to_json_dict(),
                        candidate_result=result.to_dict(),
                    )
                )
                tool_state_snapshots.append(
                    _tool_state_record("after_action", tool_state, iteration=iteration)
                )
                if result.equivalence_artifact_path is not None:
                    equivalence_artifact_paths.append(result.equivalence_artifact_path)
                if result.promoted or result.previous_attempt_record is not None:
                    current_measurement = _measure(
                        context=context,
                        measure_fn=measure_fn,
                        vivado_session=active_vivado,
                        rw_worker=active_rw,
                        checkpoint_identity=tool_state.lifecycle.feature_checkpoint_identity(),
                        previous_attempts=tuple(previous_attempt_records),
                    )
                    final_measurement = current_measurement
                    tool_state_snapshots.append(
                        _tool_state_record(
                            (
                                "after_promoted_remeasurement"
                                if result.promoted
                                else "after_attempt_history_remeasurement"
                            ),
                            tool_state,
                            iteration=iteration,
                        )
                    )
            else:
                if context.budget.max_iterations > 0:
                    stop_reason = ITERATION_BOUND

    tool_state_snapshots.append(_tool_state_record("final", tool_state))
    promoted_ids = tuple(
        str(record["candidate_id"])
        for record in candidate_records
        if record.get("promoted") is True
    )
    rejected_count = len(
        [
            record
            for record in candidate_records
            if record.get("outcome") == CandidateOutcome.REJECTED.value
        ]
    )
    artifacts = _artifact_index(
        store=store,
        regression_log=regression_log,
        recipe_provenance_paths=tuple(recipe_provenance_paths),
        equivalence_artifact_paths=tuple(equivalence_artifact_paths),
        tool_state_snapshots=tuple(tool_state_snapshots),
        planner_records=tuple(planner_records),
    )
    return RuntimeRunResult(
        identity=context.identity,
        input_dcp=context.paths.input_dcp,
        official_output=context.paths.official_output,
        action_id=None,
        status=status,
        stop_reason=stop_reason,
        duration_sec=time.perf_counter() - started,
        baseline_metrics=_metrics_dict(baseline_measurement),
        current_metrics=_metrics_dict(final_measurement),
        final_metrics=_metrics_dict(final_measurement),
        baseline_candidate=(
            None
            if baseline_measurement is None
            else CandidateResult.baseline(
                checkpoint_path=initialization.official_output,
                contest_clock=baseline_measurement.metrics,
                fast_gate=baseline_measurement.fast_gate,
            ).to_dict()
        ),
        feature_snapshot=(
            None
            if final_measurement is None
            else final_measurement.feature_snapshot.to_dict()
        ),
        candidate_records=tuple(candidate_records),
        iterations=tuple(iterations),
        action_attempts=tuple(action_attempts),
        promotion=PromotionSummary(
            promoted_count=len(promoted_ids),
            rejected_count=rejected_count,
            promoted_candidate_ids=promoted_ids,
        ),
        tool_calls=ToolCallSummary(),
        artifacts=artifacts,
        action_catalog=tuple(spec.compact_dict() for spec in registry.all_specs()),
        catalog_mode="runtime_loop",
        compatibility_notes=("runtime_loop",),
        final_measurement=final_measurement,
    )


def _execute_action_attempt(
    *,
    context: RunContext,
    active_vivado: Any,
    active_rw: Any,
    executable_action: Action,
    prepared_action: PreparedAction,
    runtime_contract: Any,
    tool_state: ToolStateTracker,
    store: CandidateStore,
    regression_log: RegressionLog,
    current_measurement: CurrentMeasurement,
    candidate_id: str,
    iteration: int,
    promotion_gate_fn: PromotionGateFn,
    official_fingerprint_cache: OfficialLogicalFingerprintCache,
    recipe_provenance_paths: list[Path],
    planner_records: list[Mapping[str, Any]],
) -> CandidateResult:
    scratch_path = context.checkpoint_manager.scratch_path(iteration).resolve()
    scratch_path.parent.mkdir(parents=True, exist_ok=True)
    source_checkpoint_identity = tool_state.lifecycle.feature_checkpoint_identity()
    tool_state.mark_action_started(
        candidate_id=candidate_id,
        contract=runtime_contract,
        reason=prepared_action.action_id,
    )
    execution = executable_action.execute(
        ActionExecutionRequest(
            context=context,
            prepared=prepared_action,
            iteration_index=iteration,
            measurement_before=current_measurement,
            candidate_path=scratch_path,
            vivado_session=active_vivado,
            rw_worker=active_rw,
            critical_paths=current_measurement.critical_paths,
            policy_thresholds=context.policy_thresholds,
            source_checkpoint_identity=source_checkpoint_identity,
            artifact_dir=_action_artifact_dir(
                context=context,
                candidate_id=candidate_id,
            ),
        )
    )
    planner_records.append(_action_execution_record(iteration, execution))
    equivalence_mode = _action_equivalence_mode(prepared_action)
    if not execution.mutated:
        rollback_source = _restore_failed_recipe(
            context=context,
            active_vivado=active_vivado,
            active_rw=active_rw,
            tool_state=tool_state,
            candidate_id=candidate_id,
            scratch=scratch_path,
        )
        result = _failed_candidate_result(
            context=context,
            measurement=current_measurement,
            candidate_id=candidate_id,
            iteration=iteration,
            action_id=execution.action_id,
            action_params=execution.action_params,
            checkpoint_path=scratch_path,
            equivalence_mode=equivalence_mode,
            rejection_reason=execution.failure_reason or "action_execution_failed",
            rollback_source=rollback_source,
        )
        store.write_candidate(result)
        regression_log.append_candidate(result)
        return result

    tool_state.record_saved_candidate(
        candidate_id=candidate_id,
        candidate_path=execution.candidate_path or scratch_path,
        contract=runtime_contract,
    )
    provenance_path = store.write_recipe_provenance(execution.provenance)
    recipe_provenance_paths.append(provenance_path)
    gate_result = promotion_gate_fn(
        request=PromotionGateRequest(
            candidate_id=candidate_id,
            iteration=iteration,
            action_id=execution.action_id,
            action_params=execution.action_params,
            equivalence_mode=equivalence_mode,
            contest_clock=context.contest_clock,
            current_best_checkpoint=context.checkpoint_manager.official_output,
            current_best_metrics=current_measurement.metrics,
            scratch_checkpoint=execution.candidate_path or scratch_path,
            equivalence_artifact_dir=store.equivalence_dir,
            fast_gate_evidence=execution.evidence.get("fast_gate_evidence"),
            certificate_path=provenance_path,
            previous_attempt_basis=(
                execution.provenance.scope_data
                if execution.provenance is not None
                else None
            ),
        ),
        vivado_session=active_vivado,
        checkpoint_manager=context.checkpoint_manager,
        rw_worker=active_rw,
        candidate_store=store,
        regression_log=regression_log,
        official_fingerprint_cache=official_fingerprint_cache,
        checkpoint_lifecycle=tool_state.lifecycle,
    )
    return gate_result.candidate_result


def _measure(
    *,
    context: RunContext,
    measure_fn: MeasureCurrentBestFn,
    vivado_session: Any,
    rw_worker: Any,
    checkpoint_identity: Any,
    previous_attempts: tuple[Mapping[str, Any], ...] = (),
) -> CurrentMeasurement:
    return measure_fn(
        vivado_session=vivado_session,
        rw_worker=rw_worker,
        checkpoint_identity=checkpoint_identity,
        benchmark_id=context.identity.benchmark_id or context.paths.input_dcp.stem,
        contest_clock=context.contest_clock,
        feature_extraction=context.config.feature_extraction,
        thresholds=context.policy_thresholds,
        critical_path_count=context.config.feature_extraction.critical_path_count,
        previous_attempts=previous_attempts,
    )


def _planning_request(
    *,
    context: RunContext,
    registry: ActionRegistry,
    iteration: int,
    measurement: CurrentMeasurement,
    previous_attempts: tuple[Mapping[str, Any], ...],
) -> PlanningRequest:
    return PlanningRequest(
        iteration_index=iteration,
        benchmark_id=context.identity.benchmark_id,
        scenario_id=context.identity.scenario_id,
        feature_snapshot=measurement.feature_snapshot.to_dict(),
        current_metrics=_metrics_dict(measurement),
        action_specs=registry.compact_specs(),
        previous_attempts=previous_attempts,
        remaining_seconds=context.budget.remaining_seconds(),
    )


def _prepare_runtime_action(
    registry: ActionRegistry,
    action: Any,
) -> tuple[PreparedAction | None, Action | None, str | None]:
    try:
        registry.validate_action_id(action.action_id)
        registry.validate_params(action.action_id, action.params)
        executable_action = registry.get_action(action.action_id)
        prepared = executable_action.prepare(
            params=action.params,
            rationale=action.rationale,
            source=action.source,
        )
    except Exception as exc:
        message = str(exc)
        if "metadata-only or unsupported" in message:
            return None, None, f"{UNSUPPORTED_RUNTIME_ACTION}: {action.action_id}"
        return None, None, f"{ACTION_VALIDATION_FAILED}: {exc}"
    return prepared, executable_action, None


def _with_candidate_metadata(
    prepared: PreparedAction,
    *,
    candidate_id: str,
) -> PreparedAction:
    return PreparedAction(
        spec=prepared.spec,
        action_id=prepared.action_id,
        params=prepared.params,
        attempt_key=prepared.attempt_key,
        rationale=prepared.rationale,
        metadata={**dict(prepared.metadata), "candidate_id": candidate_id},
    )


def _restore_failed_recipe(
    *,
    context: RunContext,
    active_vivado: Any,
    active_rw: Any,
    tool_state: ToolStateTracker,
    candidate_id: str,
    scratch: Path,
) -> str | None:
    restore = None
    try:
        tool_state.mark_candidate_rejected(candidate_id=candidate_id)
        restore = tool_state.restore_after_rejection(
            vivado_session=active_vivado,
            rw_worker=active_rw,
        )
    finally:
        context.checkpoint_manager.discard_scratch(scratch)
    checkpoint = None if restore is None else (
        restore.rapidwright_checkpoint or restore.vivado_checkpoint
    )
    return None if checkpoint is None else str(checkpoint.path)


def _failed_candidate_result(
    *,
    context: RunContext,
    measurement: CurrentMeasurement,
    candidate_id: str,
    iteration: int,
    action_id: str,
    action_params: Mapping[str, Any],
    checkpoint_path: Path,
    equivalence_mode: EquivalenceMode,
    rejection_reason: str,
    rollback_source: str | None,
) -> CandidateResult:
    return CandidateResult(
        candidate_id=candidate_id,
        iteration=iteration,
        action_id=action_id,
        action_params=dict(action_params),
        checkpoint_path=checkpoint_path,
        scratch_dcp=checkpoint_path,
        official_output=context.checkpoint_manager.official_output,
        contest_before=measurement.metrics,
        contest_after=measurement.metrics,
        delta_fmax_mhz=0.0,
        delta_wns_ns=0.0,
        fast_gate=measurement.fast_gate,
        outcome=CandidateOutcome.REJECTED,
        promoted=False,
        rejection_reason=rejection_reason,
        rollback_source=rollback_source,
        equivalence_required=True,
        equivalence_mode=equivalence_mode,
        equivalence_ok=None,
        equivalence_outcome=EquivalenceOutcome.NOT_RUN,
        equivalence_artifact_path=None,
    )


def _action_equivalence_mode(prepared: PreparedAction) -> EquivalenceMode:
    value = prepared.spec.equivalence_mode
    if isinstance(value, EquivalenceMode):
        return value
    return EquivalenceMode(str(value))


def _artifact_index(
    *,
    store: CandidateStore | None,
    regression_log: RegressionLog | None,
    recipe_provenance_paths: tuple[Path, ...],
    equivalence_artifact_paths: tuple[Path, ...],
    tool_state_snapshots: tuple[Mapping[str, Any], ...],
    planner_records: tuple[Mapping[str, Any], ...],
) -> dict[str, Any]:
    run_dir = None if store is None else store.run_dir
    equivalence_dir = None if store is None else store.equivalence_dir
    candidate_paths = (
        ()
        if run_dir is None
        else tuple(sorted(run_dir.glob("*.candidate.json")))
    )
    return {
        "run_artifact_dir": run_dir,
        "equivalence_artifact_dir": equivalence_dir,
        "candidate_artifact_paths": candidate_paths,
        "recipe_provenance_artifact_paths": recipe_provenance_paths,
        "movement_proof_artifact_paths": (),
        "equivalence_artifact_paths": equivalence_artifact_paths,
        "regression_log_path": None if regression_log is None else regression_log.path,
        "regression_log_exists": False if regression_log is None else regression_log.path.is_file(),
        "tool_state_snapshots": tool_state_snapshots,
        "planner_records": planner_records,
    }


def _action_registry(context: RunContext) -> ActionRegistry:
    if context.action_registry is None:
        return build_default_action_registry()
    return context.action_registry


def _require_session(session: Any | None, name: str) -> Any:
    if session is None:
        raise ValueError(f"RunContext.{name} is required")
    return session


def _attempt_from_candidate(result: CandidateResult) -> ActionAttemptRecord:
    return ActionAttemptRecord(
        candidate_id=result.candidate_id,
        iteration=result.iteration,
        action_id=result.action_id,
        action_params=result.action_params,
        outcome=result.outcome.value,
        promoted=result.promoted,
        rejection_reason=result.rejection_reason,
    )


def _planner_record(iteration: int, decision: PlannerDecision) -> Mapping[str, Any]:
    return {
        "trace_type": "planner_decision",
        "runtime": "loop",
        "iteration": iteration,
        "decision": decision.to_json_dict(),
    }


def _action_prepared_record(
    iteration: int,
    prepared: PreparedAction,
) -> Mapping[str, Any]:
    return {
        "trace_type": "action_prepared",
        "runtime": "loop",
        "iteration": iteration,
        "prepared_action": prepared.to_json_dict(),
    }


def _action_execution_record(
    iteration: int,
    execution: ActionExecutionResult,
) -> Mapping[str, Any]:
    return {
        "trace_type": "action_execution",
        "runtime": "loop",
        "iteration": iteration,
        "execution": execution.to_json_dict(),
    }


def _tool_state_record(
    label: str,
    tracker: ToolStateTracker,
    *,
    iteration: int | None = None,
) -> Mapping[str, Any]:
    return {
        "label": label,
        "iteration": iteration,
        "state": tracker.current_state_snapshot().to_dict(),
    }


def _metrics_dict(measurement: CurrentMeasurement | None) -> dict[str, Any] | None:
    if measurement is None:
        return None
    metrics = measurement.metrics
    if hasattr(metrics, "to_dict"):
        return dict(metrics.to_dict())
    return {
        "clock_name": getattr(metrics, "clock_name", None),
        "period_ns": getattr(metrics, "period_ns", None),
        "wns_ns": getattr(metrics, "wns_ns", None),
        "fmax_mhz": getattr(metrics, "fmax_mhz", None),
        "path_group": getattr(metrics, "path_group", None),
    }


def _candidate_id(iteration: int, action_id: str) -> str:
    return f"{iteration:04d}_{action_id.replace('.', '-')}"


def _action_artifact_dir(
    *,
    context: RunContext,
    candidate_id: str,
) -> Path:
    benchmark = context.identity.benchmark_id or context.paths.input_dcp.stem
    return (
        context.paths.artifact_root
        / _safe_path_segment(benchmark)
        / _safe_path_segment(context.identity.run_id)
        / "action_artifacts"
        / _safe_path_segment(candidate_id)
    )


def _safe_path_segment(value: str) -> str:
    cleaned = "".join(
        char if char.isalnum() or char in {"_", "-", "."} else "_"
        for char in value
    )
    return cleaned or "artifact"


def runtime_loop_planner_records(result: RuntimeRunResult) -> tuple[Mapping[str, Any], ...]:
    records: list[Mapping[str, Any]] = []
    for iteration in result.iterations:
        if iteration.planned_action is not None:
            records.append(
                {
                    "trace_type": "runtime_loop_iteration",
                    "iteration": iteration.iteration_index,
                    "planned_action": json_ready(iteration.planned_action),
                    "action_id": iteration.action_id,
                    "outcome": iteration.outcome,
                    "stop_reason": iteration.stop_reason,
                }
            )
    return tuple(records)
