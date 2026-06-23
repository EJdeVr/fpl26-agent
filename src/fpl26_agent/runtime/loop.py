from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
import time
import traceback
from typing import Any

from fpl26_agent.actions import (
    Action,
    ActionExecutionRequest,
    ActionExecutionResult,
    ActionRegistry,
    PreparedAction,
    build_default_action_registry,
)
from fpl26_agent.features.core.cache import FeatureStageCache
from fpl26_agent.features.vivado_timing import SeedPoolQueryStrategyState
from fpl26_agent.features.views.planning_view import FeatureViewRequest
from fpl26_agent.history.candidate_store import CandidateStore
from fpl26_agent.history.regression_log import RegressionLog
from fpl26_agent.planning.attempt_summary import (
    attach_post_action_feature_summary,
    build_prompt_attempt_summary,
)
from fpl26_agent.planning import NullPlanner, PlannerDecision, PlanningRequest
from fpl26_agent.runtime.context import RunContext
from fpl26_agent.runtime.measurement import CurrentMeasurement, measure_current_best
from fpl26_agent.runtime.measurement_provider import MeasurementProvider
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
WALL_TIME_BUDGET_EXHAUSTED = "wall_time_budget_exhausted"
NO_PROMOTION_ATTEMPT_LIMIT = "no_promotion_attempt_limit"
TRANSIENT_PLANNER_FAILURE_PREFIXES = ("codex_cli_timeout_after_",)

MeasureCurrentBestFn = Callable[..., CurrentMeasurement]
PromotionGateFn = Callable[..., PromotionGateResult]
CandidateStoreFactory = Callable[..., CandidateStore]
RegressionLogFactory = Callable[..., RegressionLog]


@dataclass(frozen=True)
class _MeasuredContext:
    measurement: CurrentMeasurement
    feature_provider: Any | None = None


@dataclass(frozen=True)
class _ExecutedActionAttempt:
    result: CandidateResult
    prompt_attempt_record: Mapping[str, Any] | None = None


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
    feature_cache = (
        context.feature_cache if context.feature_cache is not None else FeatureStageCache()
    )
    seed_pool_strategy_state = (
        context.seed_pool_strategy_state
        if context.seed_pool_strategy_state is not None
        else SeedPoolQueryStrategyState()
    )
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
    feature_attempt_overlay_records: list[Mapping[str, Any]] = []
    prompt_attempt_records: list[Mapping[str, Any]] = []
    prompt_history_records: list[Mapping[str, Any]] = []
    official_fingerprint_cache = OfficialLogicalFingerprintCache()
    attempts_since_last_promotion = 0
    no_promotion_attempt_limit = context.config.runtime.no_promotion_attempt_limit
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
            measured = _measure(
                context=context,
                measure_fn=measure_fn,
                vivado_session=active_vivado,
                rw_worker=active_rw,
                checkpoint_identity=(
                    loaded.rapidwright_checkpoint
                    or tool_state.lifecycle.feature_checkpoint_identity()
                ),
                tool_state=tool_state,
                feature_cache=feature_cache,
                seed_pool_strategy_state=seed_pool_strategy_state,
                previous_attempts=tuple(feature_attempt_overlay_records),
            )
            current_measurement = measured.measurement
            current_feature_provider = measured.feature_provider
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
                if _wall_time_budget_exhausted(context):
                    stop_reason = WALL_TIME_BUDGET_EXHAUSTED
                    iterations.append(
                        RuntimeIteration(
                            iteration_index=iteration,
                            measurement_before=current_measurement,
                            stop_reason=stop_reason,
                        )
                    )
                    break
                controller_loop_started = time.perf_counter()
                request = _planning_request(
                    context=context,
                    registry=registry,
                    iteration=iteration,
                    measurement=current_measurement,
                    feature_provider=current_feature_provider,
                    previous_attempts=tuple(prompt_attempt_records),
                    prompt_history=tuple(prompt_history_records),
                    runtime_stop_policy=_runtime_stop_policy(
                        attempts_since_last_promotion=attempts_since_last_promotion,
                        no_promotion_attempt_limit=no_promotion_attempt_limit,
                    ),
                )
                decision = planner.choose(request)
                planner_records.append(_planner_record(iteration, decision))
                _append_prompt_history_record(prompt_history_records, decision)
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
                    reason = decision.reason or "invalid_planner_decision"
                    stop_kind = (
                        PLANNER_NO_ACTION
                        if _is_transient_planner_failure(reason)
                        else ACTION_VALIDATION_FAILED
                    )
                    stop_reason = f"{stop_kind}: {reason}"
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
                if _wall_time_budget_exhausted(context):
                    stop_reason = WALL_TIME_BUDGET_EXHAUSTED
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
                prepared_action, executable_action, validation_error = _prepare_runtime_action(
                    registry,
                    action,
                )
                if validation_error is not None:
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
                executed_attempt = _execute_action_attempt(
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
                result = executed_attempt.result
                candidate_records.append(result.to_dict())
                _publish_live_report(
                    context=context,
                    candidate_records=tuple(candidate_records),
                    planner_records=tuple(planner_records),
                    recipe_provenance_paths=tuple(recipe_provenance_paths),
                    baseline_measurement=baseline_measurement,
                    current_measurement=current_measurement,
                )
                if result.previous_attempt_record is not None:
                    feature_attempt_overlay_records.append(result.previous_attempt_record)
                    _record_attempt_overlay(
                        current_feature_provider,
                        result.previous_attempt_record,
                    )
                action_attempts.append(_attempt_from_candidate(result))
                iteration_record = RuntimeIteration(
                    iteration_index=iteration,
                    action_id=action.action_id,
                    outcome=result.outcome.value,
                    promoted=result.promoted,
                    rejection_reason=result.rejection_reason,
                    measurement_before=current_measurement,
                    planned_action=decision.to_json_dict(),
                    candidate_result=result.to_dict(),
                )
                attempts_since_last_promotion = _next_no_promotion_attempt_count(
                    attempts_since_last_promotion,
                    result,
                )
                tool_state_snapshots.append(
                    _tool_state_record("after_action", tool_state, iteration=iteration)
                )
                if result.equivalence_artifact_path is not None:
                    equivalence_artifact_paths.append(result.equivalence_artifact_path)
                accepted_checkpoint = result.outcome in {
                    CandidateOutcome.PROMOTED,
                    CandidateOutcome.ACCEPTED_NEUTRAL,
                }
                if accepted_checkpoint:
                    _refresh_design_state(current_feature_provider)
                    measured = _measure(
                        context=context,
                        measure_fn=measure_fn,
                        vivado_session=active_vivado,
                        rw_worker=active_rw,
                        checkpoint_identity=tool_state.lifecycle.feature_checkpoint_identity(),
                        tool_state=tool_state,
                        feature_cache=feature_cache,
                        seed_pool_strategy_state=seed_pool_strategy_state,
                        previous_attempts=tuple(feature_attempt_overlay_records),
                    )
                    current_measurement = measured.measurement
                    current_feature_provider = measured.feature_provider
                    final_measurement = current_measurement
                    tool_state_snapshots.append(
                        _tool_state_record(
                            "after_accepted_checkpoint_remeasurement",
                            tool_state,
                            iteration=iteration,
                        )
                    )
                controller_loop_runtime_sec = time.perf_counter() - controller_loop_started
                prompt_attempt_record = executed_attempt.prompt_attempt_record
                if prompt_attempt_record is not None and accepted_checkpoint:
                    prompt_attempt_record = attach_post_action_feature_summary(
                        prompt_attempt_record,
                        post_action_feature_snapshot=current_measurement.feature_snapshot,
                    )
                if prompt_attempt_record is not None:
                    _attach_prompt_history_action_result(
                        prompt_history_records,
                        iteration,
                        prompt_attempt_record,
                    )
                    prompt_attempt_records.append(
                        _with_controller_loop_runtime(
                            prompt_attempt_record,
                            controller_loop_runtime_sec,
                        )
                    )
                iteration_stop_reason = None
                if _wall_time_budget_exhausted(context):
                    iteration_stop_reason = WALL_TIME_BUDGET_EXHAUSTED
                elif _no_promotion_limit_reached(
                    attempts_since_last_promotion,
                    no_promotion_attempt_limit,
                ):
                    iteration_stop_reason = NO_PROMOTION_ATTEMPT_LIMIT
                if iteration_stop_reason is not None:
                    stop_reason = iteration_stop_reason
                    iteration_record = RuntimeIteration(
                        iteration_index=iteration,
                        action_id=action.action_id,
                        outcome=result.outcome.value,
                        promoted=result.promoted,
                        rejection_reason=result.rejection_reason,
                        measurement_before=iteration_record.measurement_before,
                        planned_action=iteration_record.planned_action,
                        candidate_result=iteration_record.candidate_result,
                        stop_reason=stop_reason,
                    )
                iterations.append(iteration_record)
                if iteration_stop_reason is not None:
                    break
            else:
                if context.budget.max_iterations > 0:
                    stop_reason = ITERATION_BOUND

    tool_state_snapshots.append(_tool_state_record("final", tool_state))
    promoted_ids = tuple(
        str(record["candidate_id"])
        for record in candidate_records
        if record.get("promoted") is True
    )
    accepted_neutral_ids = tuple(
        str(record["candidate_id"])
        for record in candidate_records
        if record.get("outcome") == CandidateOutcome.ACCEPTED_NEUTRAL.value
    )
    rejected_count = len(
        [
            record
            for record in candidate_records
            if record.get("outcome") == CandidateOutcome.REJECTED.value
        ]
    )
    artifacts = _artifact_index(
        diagnostics_policy=context.diagnostics_policy,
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
            accepted_neutral_count=len(accepted_neutral_ids),
            accepted_neutral_candidate_ids=accepted_neutral_ids,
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
) -> _ExecutedActionAttempt:
    scratch_path = context.checkpoint_manager.scratch_path(iteration).resolve()
    scratch_path.parent.mkdir(parents=True, exist_ok=True)
    source_checkpoint_identity = tool_state.lifecycle.feature_checkpoint_identity()
    tool_state.mark_action_started(
        candidate_id=candidate_id,
        contract=runtime_contract,
        reason=prepared_action.action_id,
    )
    action_started = time.perf_counter()
    try:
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
    except Exception as exc:
        execution = _action_execution_exception_result(
            prepared_action=prepared_action,
            scratch_path=scratch_path,
            exc=exc,
        )
    recipe_runtime_sec = time.perf_counter() - action_started
    planner_records.append(
        _action_execution_record(
            iteration,
            execution,
            candidate_id=candidate_id,
            recipe_runtime_sec=recipe_runtime_sec,
        )
    )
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
        return _ExecutedActionAttempt(
            result=result,
            prompt_attempt_record=_prompt_attempt_record(
                result=result,
                provenance=execution.provenance,
                rationale=prepared_action.rationale,
                recipe_runtime_sec=recipe_runtime_sec,
                planner_records=planner_records,
                iteration=iteration,
                pre_action_feature_snapshot=current_measurement.feature_snapshot,
            ),
        )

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
    result = gate_result.candidate_result
    return _ExecutedActionAttempt(
        result=result,
        prompt_attempt_record=_prompt_attempt_record(
            result=result,
            provenance=execution.provenance,
            rationale=prepared_action.rationale,
            recipe_runtime_sec=recipe_runtime_sec,
            planner_records=planner_records,
            iteration=iteration,
            pre_action_feature_snapshot=current_measurement.feature_snapshot,
        ),
    )


def _publish_live_report(
    *,
    context: RunContext,
    candidate_records: tuple[Mapping[str, Any], ...],
    planner_records: tuple[Mapping[str, Any], ...],
    recipe_provenance_paths: tuple[Path, ...],
    baseline_measurement: CurrentMeasurement | None,
    current_measurement: CurrentMeasurement | None,
) -> None:
    callback = context.live_report_callback
    if callback is None:
        return
    try:
        callback(
            {
                "candidate_records": [dict(record) for record in candidate_records],
                "planner_records": [dict(record) for record in planner_records],
                "recipe_provenance_artifact_paths": [
                    str(path) for path in recipe_provenance_paths
                ],
                "baseline_metrics": _metrics_dict(baseline_measurement),
                "current_metrics": _metrics_dict(current_measurement),
                "elapsed_sec": time.perf_counter() - context.budget.started_monotonic,
            }
        )
    except Exception as exc:
        timeline = context.timeline
        if timeline is not None:
            timeline.event(
                "report.live_update",
                status="failed",
                error=exc,
                traceback_text=traceback.format_exc(),
            )


def _measure(
    *,
    context: RunContext,
    measure_fn: MeasureCurrentBestFn,
    vivado_session: Any,
    rw_worker: Any,
    checkpoint_identity: Any,
    tool_state: ToolStateTracker,
    feature_cache: FeatureStageCache,
    seed_pool_strategy_state: Any | None,
    previous_attempts: tuple[Mapping[str, Any], ...] = (),
) -> _MeasuredContext:
    if measure_fn is not measure_current_best:
        return _MeasuredContext(
            measurement=measure_fn(
                vivado_session=vivado_session,
                rw_worker=rw_worker,
                checkpoint_identity=checkpoint_identity,
                benchmark_id=context.identity.benchmark_id or context.paths.input_dcp.stem,
                contest_clock=context.contest_clock,
                feature_extraction=context.config.feature_extraction,
                thresholds=context.policy_thresholds,
                critical_path_count=context.config.feature_extraction.critical_path_count,
                previous_attempts=previous_attempts,
            ),
            feature_provider=None,
        )

    provider_factory = context.measurement_provider_factory or MeasurementProvider
    provider = provider_factory(
        vivado_session=vivado_session,
        rw_worker=rw_worker,
        checkpoint_identity=checkpoint_identity,
        benchmark_id=context.identity.benchmark_id or context.paths.input_dcp.stem,
        contest_clock=context.contest_clock,
        feature_extraction=context.config.feature_extraction,
        thresholds=context.policy_thresholds,
        critical_path_count=context.config.feature_extraction.critical_path_count,
        feature_cache=feature_cache,
        lifecycle=tool_state.lifecycle,
        timeline=context.timeline,
        seed_pool_strategy_state=seed_pool_strategy_state,
        diagnostics_policy=context.diagnostics_policy,
    )
    measurement = provider.get_current_measurement(
        previous_attempts=previous_attempts,
    )
    get_feature_provider = getattr(provider, "get_feature_provider", None)
    feature_provider = get_feature_provider() if callable(get_feature_provider) else None
    return _MeasuredContext(
        measurement=measurement,
        feature_provider=feature_provider,
    )


def _record_attempt_overlay(
    feature_provider: Any | None,
    previous_attempt_record: Mapping[str, Any],
) -> None:
    if feature_provider is None:
        return
    record_attempt_overlay = getattr(feature_provider, "record_attempt_overlay", None)
    if callable(record_attempt_overlay):
        record_attempt_overlay(previous_attempt_record)


def _refresh_design_state(feature_provider: Any | None) -> None:
    if feature_provider is None:
        return
    refresh_design_state = getattr(feature_provider, "refresh_design_state", None)
    if callable(refresh_design_state):
        refresh_design_state()


def _planning_request(
    *,
    context: RunContext,
    registry: ActionRegistry,
    iteration: int,
    measurement: CurrentMeasurement,
    feature_provider: Any | None,
    previous_attempts: tuple[Mapping[str, Any], ...],
    prompt_history: tuple[Mapping[str, Any], ...] = (),
    runtime_stop_policy: Mapping[str, Any] | None = None,
) -> PlanningRequest:
    planning_context = _with_runtime_stop_policy(
        _planning_context(feature_provider),
        runtime_stop_policy,
    )
    planning_context = _with_prompt_history(planning_context, prompt_history)
    return PlanningRequest(
        iteration_index=iteration,
        benchmark_id=context.identity.benchmark_id,
        scenario_id=context.identity.scenario_id,
        feature_snapshot=measurement.feature_snapshot.to_dict(),
        snapshot_summary=_snapshot_summary(planning_context),
        planning_context=planning_context,
        current_metrics=_metrics_dict(measurement),
        action_specs=registry.compact_specs(),
        previous_attempts=previous_attempts,
        remaining_seconds=context.budget.remaining_seconds(),
        feature_provider=feature_provider,
    )


def _planning_context(feature_provider: Any | None) -> Mapping[str, Any] | None:
    if feature_provider is None:
        return None
    context = feature_provider.get_planning_context(
        FeatureViewRequest(
            include_global=True,
            include_group_index=True,
            include_most_critical_group=True,
            include_overlap_summary_with_group_context=True,
        )
    )
    if hasattr(context, "to_dict"):
        return context.to_dict()
    if isinstance(context, Mapping):
        return dict(context)
    raise TypeError("feature provider planning context must be mapping-like")


def _with_runtime_stop_policy(
    planning_context: Mapping[str, Any] | None,
    runtime_stop_policy: Mapping[str, Any] | None,
) -> Mapping[str, Any] | None:
    if runtime_stop_policy is None:
        return planning_context
    merged = dict(planning_context or {})
    merged["runtime_stop_policy"] = dict(runtime_stop_policy)
    return merged


def _with_prompt_history(
    planning_context: Mapping[str, Any] | None,
    prompt_history: tuple[Mapping[str, Any], ...],
) -> Mapping[str, Any] | None:
    if not prompt_history:
        return planning_context
    merged = dict(planning_context or {})
    merged["llm_prompt_history"] = [dict(entry) for entry in prompt_history]
    return merged


def _runtime_stop_policy(
    *,
    attempts_since_last_promotion: int,
    no_promotion_attempt_limit: int,
) -> Mapping[str, Any]:
    return {
        "attempts_since_last_promotion": attempts_since_last_promotion,
        "no_promotion_attempt_limit": no_promotion_attempt_limit,
        "is_last_no_promotion_attempt": (
            no_promotion_attempt_limit > 0
            and attempts_since_last_promotion == no_promotion_attempt_limit - 1
        ),
    }


def _is_transient_planner_failure(reason: str | None) -> bool:
    if not reason:
        return False
    return any(
        reason.startswith(prefix)
        for prefix in TRANSIENT_PLANNER_FAILURE_PREFIXES
    )


def _append_prompt_history_record(
    records: list[Mapping[str, Any]],
    decision: PlannerDecision,
) -> None:
    raw_response = decision.raw_response
    if not isinstance(raw_response, Mapping):
        return
    entry = raw_response.get("prompt_history_entry")
    if not isinstance(entry, Mapping):
        return
    records[:] = [
        record
        for record in records
        if record.get("iteration_index") != entry.get("iteration_index")
    ]
    records.append(dict(entry))


def _attach_prompt_history_action_result(
    records: list[Mapping[str, Any]],
    iteration: int,
    prompt_attempt_record: Mapping[str, Any],
) -> None:
    action_result = _prompt_history_action_result(prompt_attempt_record)
    if not action_result:
        return
    for index, record in enumerate(records):
        if record.get("iteration_index") != iteration:
            continue
        updated = dict(record)
        updated["controller_action_result"] = action_result
        records[index] = updated
        return


def _prompt_history_action_result(
    prompt_attempt_record: Mapping[str, Any],
) -> dict[str, Any]:
    keys = (
        "outcome",
        "delta_worst_slack_ns",
        "delta_fmax_mhz",
        "temporary_setup_wns_target_effective_ns",
        "temporary_clock_worst_slack_after_ns",
        "global_before",
        "global_after",
        "neutral_result_note",
        "rejection_reason",
        "post_action_note",
        "tool_failure_detail",
        "tool_failure_note",
        "custom_followup_result",
        "detour_move_apply_summary",
        "physopt_report_summary",
        "target_group_results",
        "critical_region_summary",
    )
    return {key: prompt_attempt_record[key] for key in keys if key in prompt_attempt_record}


def _wall_time_budget_exhausted(context: RunContext) -> bool:
    remaining = context.budget.remaining_seconds()
    return remaining is not None and remaining <= 0.0


def _next_no_promotion_attempt_count(
    attempts_since_last_promotion: int,
    result: CandidateResult,
) -> int:
    if result.promoted and result.outcome == CandidateOutcome.PROMOTED:
        return 0
    return attempts_since_last_promotion + 1


def _no_promotion_limit_reached(
    attempts_since_last_promotion: int,
    no_promotion_attempt_limit: int,
) -> bool:
    return (
        no_promotion_attempt_limit > 0
        and attempts_since_last_promotion >= no_promotion_attempt_limit
    )


def _snapshot_summary(planning_context: Mapping[str, Any] | None) -> Mapping[str, Any] | None:
    if planning_context is None:
        return None
    summary: dict[str, Any] = {
        "source": "feature_provider_planning_context",
        "schema_version": planning_context.get("schema_version"),
    }
    group_index = planning_context.get("group_index")
    if isinstance(group_index, Mapping):
        groups = group_index.get("candidate_path_groups")
        if isinstance(groups, list):
            summary["candidate_group_count"] = len(groups)
        current_group = group_index.get("current_most_critical_group_id")
        if isinstance(current_group, str) and current_group:
            summary["current_most_critical_group_id"] = current_group
    global_features = planning_context.get("global_features")
    if isinstance(global_features, Mapping):
        timing = global_features.get("timing")
        if isinstance(timing, Mapping):
            summary["timing"] = dict(timing)
    overlap_summary = planning_context.get("overlap_summary_with_group_context")
    if isinstance(overlap_summary, Mapping):
        summary["overlap_summary_with_group_context_available"] = True
    return summary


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
        equivalence_required=equivalence_mode != EquivalenceMode.NOT_RUN,
        equivalence_mode=equivalence_mode,
        equivalence_ok=None,
        equivalence_outcome=EquivalenceOutcome.NOT_RUN,
        equivalence_artifact_path=None,
    )


def _action_execution_exception_result(
    *,
    prepared_action: PreparedAction,
    scratch_path: Path,
    exc: Exception,
) -> ActionExecutionResult:
    failure_detail = _compact_exception_detail(exc)
    return ActionExecutionResult(
        action_id=prepared_action.action_id,
        attempt_key=prepared_action.attempt_key,
        mutated=False,
        candidate_path=scratch_path,
        candidate_source="unknown",
        provenance={
            "scope_data": {
                "failure_detail": failure_detail,
                "failure_stage": "action_execute_exception",
            }
        },
        evidence={"failure_detail": failure_detail},
        action_params=dict(prepared_action.params),
        failure_reason="action_execution_exception",
    )


def _compact_exception_detail(exc: Exception) -> str:
    lines = [
        line.strip()
        for line in traceback.format_exception_only(type(exc), exc)
        if line.strip()
    ]
    detail = " ".join(lines) or f"{type(exc).__name__}: {exc}"
    return detail[:900]


def _prompt_attempt_record(
    *,
    result: CandidateResult,
    provenance: Any | None,
    rationale: str | None,
    recipe_runtime_sec: float | None,
    planner_records: list[Mapping[str, Any]],
    iteration: int,
    pre_action_feature_snapshot: Any | None,
) -> Mapping[str, Any] | None:
    try:
        provenance_payload = (
            provenance.to_dict()
            if hasattr(provenance, "to_dict")
            else provenance
            if isinstance(provenance, Mapping)
            else None
        )
        return build_prompt_attempt_summary(
            candidate=result.to_dict(),
            provenance=provenance_payload,
            rationale=rationale,
            recipe_runtime_sec=recipe_runtime_sec,
            pre_action_feature_snapshot=pre_action_feature_snapshot,
        )
    except Exception as exc:
        planner_records.append(
            {
                "trace_type": "prompt_attempt_summary_error",
                "runtime": "loop",
                "iteration": iteration,
                "candidate_id": result.candidate_id,
                "error": f"{exc.__class__.__name__}: {exc}",
            }
        )
        return None


def _with_controller_loop_runtime(
    record: Mapping[str, Any],
    controller_loop_runtime_sec: float,
) -> Mapping[str, Any]:
    updated = dict(record)
    updated.pop("controller_loop_runtime_sec", None)
    updated["full_controller_loop_runtime_sec"] = max(
        0.0,
        float(controller_loop_runtime_sec),
    )
    return updated


def _action_equivalence_mode(prepared: PreparedAction) -> EquivalenceMode:
    value = prepared.spec.equivalence_mode
    if isinstance(value, EquivalenceMode):
        return value
    return EquivalenceMode(str(value))


def _artifact_index(
    *,
    diagnostics_policy: Any,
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
        "tool_state_snapshots": _project_tool_state_snapshots(
            tool_state_snapshots,
            diagnostics_policy=diagnostics_policy,
        ),
        "planner_records": _project_planner_records(
            planner_records,
            diagnostics_policy=diagnostics_policy,
        ),
    }


def _project_planner_records(
    planner_records: tuple[Mapping[str, Any], ...],
    *,
    diagnostics_policy: Any,
) -> tuple[Mapping[str, Any], ...]:
    runtime_policy = getattr(diagnostics_policy, "runtime", None)
    projected: list[Mapping[str, Any]] = []
    for record in planner_records:
        trace_type = record.get("trace_type")
        if trace_type == "planner_decision":
            if getattr(runtime_policy, "include_planner_trace", False):
                projected.append(dict(record))
            else:
                decision = record.get("decision")
                projected.append(
                    {
                        "trace_type": trace_type,
                        "runtime": record.get("runtime"),
                        "iteration": record.get("iteration"),
                        **_compact_decision(decision),
                    }
                )
            continue
        if trace_type == "action_prepared":
            if getattr(runtime_policy, "include_action_prepared_record", False):
                projected.append(dict(record))
            else:
                prepared = record.get("prepared_action")
                projected.append(
                    {
                        "trace_type": trace_type,
                        "runtime": record.get("runtime"),
                        "iteration": record.get("iteration"),
                        **_compact_prepared_action(prepared),
                    }
                )
            continue
        if trace_type == "action_execution":
            if getattr(runtime_policy, "include_action_execution_record", False):
                projected.append(dict(record))
            else:
                execution = record.get("execution")
                projected.append(
                    {
                        "trace_type": trace_type,
                        "runtime": record.get("runtime"),
                        "iteration": record.get("iteration"),
                        "candidate_id": record.get("candidate_id"),
                        "recipe_runtime_sec": record.get("recipe_runtime_sec"),
                        **_compact_execution(execution),
                    }
                )
            continue
        projected.append(dict(record))
    return tuple(projected)


def _compact_decision(decision: Any) -> dict[str, Any]:
    if not isinstance(decision, Mapping):
        return {"decision_available": False}
    action = decision.get("action")
    action_id = None
    if isinstance(action, Mapping):
        action_id = action.get("action_id")
    return {
        "decision_available": True,
        "decision_kind": decision.get("kind"),
        "reason": decision.get("reason"),
        "action_id": action_id,
    }


def _compact_prepared_action(prepared: Any) -> dict[str, Any]:
    if not isinstance(prepared, Mapping):
        return {"prepared_action_available": False}
    metadata = prepared.get("metadata")
    candidate_id = metadata.get("candidate_id") if isinstance(metadata, Mapping) else None
    return {
        "prepared_action_available": True,
        "action_id": prepared.get("action_id"),
        "attempt_key": prepared.get("attempt_key"),
        "candidate_id": candidate_id,
        "validated_params": dict(prepared.get("params") or {}),
    }


def _compact_execution(execution: Any) -> dict[str, Any]:
    if not isinstance(execution, Mapping):
        return {"execution_available": False}
    return {
        "execution_available": True,
        "action_id": execution.get("action_id"),
        "candidate_id": execution.get("candidate_id"),
        "mutated": execution.get("mutated"),
        "candidate_path": execution.get("candidate_path"),
        "failure_reason": execution.get("failure_reason"),
        "provenance_path": execution.get("provenance_path"),
        "movement_proof_path": execution.get("movement_proof_path"),
    }


def _project_tool_state_snapshots(
    tool_state_snapshots: tuple[Mapping[str, Any], ...],
    *,
    diagnostics_policy: Any,
) -> tuple[Mapping[str, Any], ...]:
    runtime_policy = getattr(diagnostics_policy, "runtime", None)
    if getattr(runtime_policy, "include_tool_state_snapshots", False):
        return tuple(dict(snapshot) for snapshot in tool_state_snapshots)
    return tuple(_compact_tool_state_snapshot(snapshot) for snapshot in tool_state_snapshots)


def _compact_tool_state_snapshot(snapshot: Mapping[str, Any]) -> Mapping[str, Any]:
    state = snapshot.get("state")
    if not isinstance(state, Mapping):
        return {
            "label": snapshot.get("label"),
            "iteration": snapshot.get("iteration"),
            "state_available": False,
        }
    engines = state.get("engines")
    compact_engines: dict[str, Any] = {}
    if isinstance(engines, Mapping):
        for engine_name, engine in engines.items():
            if not isinstance(engine, Mapping):
                continue
            compact_engines[str(engine_name)] = {
                "state": engine.get("state"),
                "generation_id": engine.get("generation_id"),
                "checkpoint": _compact_checkpoint_identity(engine.get("checkpoint")),
            }
    return {
        "label": snapshot.get("label"),
        "iteration": snapshot.get("iteration"),
        "state": {
            "generation_id": state.get("generation_id"),
            "durable_best": _compact_checkpoint_identity(state.get("durable_best")),
            "engines": compact_engines,
            "restore_count": state.get("restore_count"),
            "reload_counts": state.get("reload_counts"),
            "promote_count": state.get("promote_count"),
        },
    }


def _compact_checkpoint_identity(value: Any) -> Any:
    if not isinstance(value, Mapping):
        return value
    return {
        key: value.get(key)
        for key in ("path", "sha256", "byte_count", "mtime_ns", "generation_id")
        if key in value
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
    *,
    candidate_id: str,
    recipe_runtime_sec: float,
) -> Mapping[str, Any]:
    return {
        "trace_type": "action_execution",
        "runtime": "loop",
        "iteration": iteration,
        "candidate_id": candidate_id,
        "recipe_runtime_sec": max(0.0, float(recipe_runtime_sec)),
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
