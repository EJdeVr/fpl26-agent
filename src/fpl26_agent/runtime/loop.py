from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import replace
from pathlib import Path
import time
from typing import Any

from fpl26_agent.actions import ActionRegistry, build_default_action_registry
from fpl26_agent.history.candidate_store import CandidateStore
from fpl26_agent.history.regression_log import RegressionLog
from fpl26_agent.planning import NullPlanner, PlannerDecision, PlanningRequest
from fpl26_agent.policy.action_catalog import build_action_catalog, entry_by_id
from fpl26_agent.recipes.base import RecipeExecutionRequest
from fpl26_agent.recipes.physopt_portfolio import PhysoptPortfolioRecipe, is_physopt_action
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
from fpl26_agent.runtime.tool_state import ActionToolContract, ToolStateTracker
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
    physopt_recipe: PhysoptPortfolioRecipe | None = None,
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
                    previous_attempts=tuple(candidate_records),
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
                validation_error = _validate_runtime_action(registry, action)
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

                candidate_id = _candidate_id(iteration, action.action_id)
                tool_state_snapshots.append(
                    _tool_state_record("before_action", tool_state, iteration=iteration)
                )
                result = _execute_physopt_attempt(
                    context=context,
                    active_vivado=active_vivado,
                    active_rw=active_rw,
                    registry=registry,
                    tool_state=tool_state,
                    store=store,
                    regression_log=regression_log,
                    current_measurement=current_measurement,
                    candidate_id=candidate_id,
                    iteration=iteration,
                    decision=decision,
                    promotion_gate_fn=promotion_gate_fn,
                    physopt_recipe=physopt_recipe or PhysoptPortfolioRecipe(),
                    recipe_provenance_paths=recipe_provenance_paths,
                )
                candidate_records.append(result.to_dict())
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
                if result.promoted:
                    current_measurement = _measure(
                        context=context,
                        measure_fn=measure_fn,
                        vivado_session=active_vivado,
                        rw_worker=active_rw,
                        checkpoint_identity=tool_state.lifecycle.feature_checkpoint_identity(),
                    )
                    final_measurement = current_measurement
                    tool_state_snapshots.append(
                        _tool_state_record(
                            "after_promoted_remeasurement",
                            tool_state,
                            iteration=iteration,
                        )
                    )
            else:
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
        compatibility_notes=("runtime_loop_skeleton",),
        final_measurement=final_measurement,
    )


def _execute_physopt_attempt(
    *,
    context: RunContext,
    active_vivado: Any,
    active_rw: Any,
    registry: ActionRegistry,
    tool_state: ToolStateTracker,
    store: CandidateStore,
    regression_log: RegressionLog,
    current_measurement: CurrentMeasurement,
    candidate_id: str,
    iteration: int,
    decision: PlannerDecision,
    promotion_gate_fn: PromotionGateFn,
    physopt_recipe: PhysoptPortfolioRecipe,
    recipe_provenance_paths: list[Path],
) -> CandidateResult:
    assert decision.action is not None
    catalog_entry = _catalog_entry_for_action(decision.action.action_id, decision.action.params)
    scratch_path = context.checkpoint_manager.scratch_path(iteration).resolve()
    scratch_path.parent.mkdir(parents=True, exist_ok=True)
    contract = ActionToolContract.vivado_current_candidate()
    source_checkpoint_identity = tool_state.lifecycle.feature_checkpoint_identity()
    tool_state.mark_action_started(
        candidate_id=candidate_id,
        contract=contract,
        reason=decision.action.action_id,
    )
    recipe_result = physopt_recipe.execute(
        RecipeExecutionRequest(
            candidate_id=candidate_id,
            iteration=iteration,
            catalog_entry=catalog_entry,
            snapshot=current_measurement.feature_snapshot,
            scratch_checkpoint_path=scratch_path,
            contest_clock=context.contest_clock,
            vivado_session=active_vivado,
            rw_worker=active_rw,
            critical_paths=current_measurement.critical_paths,
            open_checkpoint_before_execution=False,
            policy_thresholds=context.policy_thresholds,
            source_checkpoint_identity=source_checkpoint_identity,
        )
    )
    if not recipe_result.mutated:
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
            action_id=decision.action.action_id,
            action_params=recipe_result.action_params,
            checkpoint_path=scratch_path,
            rejection_reason=recipe_result.failure_reason_code or "physopt_execution_failed",
            rollback_source=rollback_source,
        )
        store.write_candidate(result)
        regression_log.append_candidate(result)
        return result

    tool_state.record_saved_candidate(
        candidate_id=candidate_id,
        candidate_path=recipe_result.scratch_checkpoint_path,
        contract=contract,
    )
    provenance_path = store.write_recipe_provenance(recipe_result.provenance)
    recipe_provenance_paths.append(provenance_path)
    gate_result = promotion_gate_fn(
        request=PromotionGateRequest(
            candidate_id=candidate_id,
            iteration=iteration,
            action_id=decision.action.action_id,
            action_params=recipe_result.action_params,
            equivalence_mode=EquivalenceMode.RECIPE_CERTIFICATE,
            contest_clock=context.contest_clock,
            current_best_checkpoint=context.checkpoint_manager.official_output,
            current_best_metrics=current_measurement.metrics,
            scratch_checkpoint=recipe_result.scratch_checkpoint_path,
            equivalence_artifact_dir=store.equivalence_dir,
            fast_gate_evidence=recipe_result.fast_gate_evidence,
            certificate_path=provenance_path,
        ),
        vivado_session=active_vivado,
        checkpoint_manager=context.checkpoint_manager,
        rw_worker=active_rw,
        candidate_store=store,
        regression_log=regression_log,
        official_fingerprint_cache=OfficialLogicalFingerprintCache(),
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


def _validate_runtime_action(registry: ActionRegistry, action) -> str | None:
    try:
        registry.validate_action_id(action.action_id)
        registry.validate_params(action.action_id, action.params)
    except Exception as exc:
        return f"{ACTION_VALIDATION_FAILED}: {exc}"
    if not is_physopt_action(action.action_id):
        return f"{UNSUPPORTED_RUNTIME_ACTION}: {action.action_id}"
    return None


def _catalog_entry_for_action(action_id: str, params: Mapping[str, Any]):
    entry = entry_by_id(build_action_catalog(), action_id)
    if not params:
        return entry
    return replace(entry, params={**dict(entry.params), **dict(params)})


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
        equivalence_mode=EquivalenceMode.RECIPE_CERTIFICATE,
        equivalence_ok=None,
        equivalence_outcome=EquivalenceOutcome.NOT_RUN,
        equivalence_artifact_path=None,
    )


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
