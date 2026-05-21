from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable, Mapping

from fpl26_agent.config import AgentConfig
from fpl26_agent.features.snapshot import build_feature_snapshot
from fpl26_agent.history.candidate_store import CandidateStore
from fpl26_agent.history.regression_log import RegressionLog
from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.policy.action_catalog import (
    P4_VALIDATION_NOOP,
    ActionCatalogEntry,
    build_action_catalog,
)
from fpl26_agent.policy.action_ranker import RankedAction, rank_actions, select_best_action
from fpl26_agent.policy.rules import ActionAdmission, admit_actions
from fpl26_agent.recipes.base import RecipeExecutionRequest
from fpl26_agent.recipes.clustered_replication import (
    ClusteredReplicationRecipe,
    clustered_replication_attempt_action_params,
    is_clustered_replication_action,
)
from fpl26_agent.recipes.detour_local_move import (
    RW_DETOUR_MOVE_PLANNING_FAILED,
    DetourLocalMoveRecipe,
    detour_move_attempt_action_params,
    detour_move_scope_payload_digest,
    is_detour_move_action,
)
from fpl26_agent.recipes.physopt_portfolio import (
    PhysoptPortfolioRecipe,
    is_physopt_action,
    physopt_attempt_action_params,
    physopt_attempt_scope_digest,
)
from fpl26_agent.recipes.selective_reroute import (
    SelectiveRerouteRecipe,
    is_selective_reroute_action,
    plan_selective_reroute_scope,
    selective_reroute_attempt_action_params,
    selective_reroute_attempt_scope_digest,
)
from fpl26_agent.resources import ResourcePlan, resolve_resource_plan
from fpl26_agent.sessions.rw_worker_client import RwWorkerClient
from fpl26_agent.sessions.vivado_session import VivadoSession
from fpl26_agent.types import (
    CandidateOutcome,
    CandidateResult,
    EquivalenceMode,
    EquivalenceOutcome,
    FeatureSnapshot,
)
from fpl26_agent.validation.checkpoint_lifecycle import (
    CandidateOutputSource,
    CheckpointLifecycle,
    EngineName,
    RecipeEngineContract,
)
from fpl26_agent.validation.checkpoint_manager import (
    CheckpointManager,
    CheckpointProvenance,
)
from fpl26_agent.validation.equivalence import (
    OfficialLogicalFingerprintCache,
    build_current_design_logical_fingerprint,
)
from fpl26_agent.validation.promotion_gate import (
    PromotionGateRequest,
    run_promotion_gate,
)


NO_EXECUTABLE_ACTION = "no_executable_action"
ITERATION_BOUND = "iteration_bound"
UNSUPPORTED_EXECUTABLE_ACTION = "unsupported_executable_action"
CLUSTERED_REPLICATION_PLANNING_FAILED = "clustered_replication_planning_failed"


@dataclass(frozen=True)
class BaselineRunResult:
    official_output: Path
    initialization: CheckpointProvenance
    contest_metrics: ContestClockMetrics
    fast_gate: FastGateResult
    feature_snapshot: FeatureSnapshot
    contest_critical_paths: tuple[object, ...] = ()

    def to_candidate_result(self) -> CandidateResult:
        return CandidateResult.baseline(
            checkpoint_path=self.official_output,
            contest_clock=self.contest_metrics,
            fast_gate=self.fast_gate,
        )


@dataclass(frozen=True)
class Phase4LoopResult:
    baseline: BaselineRunResult
    run_id: str
    run_artifact_dir: Path
    equivalence_artifact_dir: Path
    admissions: tuple[ActionAdmission, ...]
    ranked_actions: tuple[RankedAction, ...]
    candidate_results: tuple[CandidateResult, ...]
    stop_reason: str
    recipe_provenance_artifact_paths: tuple[Path, ...] = ()
    replication_certificate_artifact_paths: tuple[Path, ...] = ()
    movement_proof_artifact_paths: tuple[Path, ...] = ()

    @property
    def official_output(self) -> Path:
        return self.baseline.official_output

    @property
    def current_best_metrics(self) -> ContestClockMetrics:
        for result in reversed(self.candidate_results):
            if result.promoted:
                return result.contest_after
        return self.baseline.contest_metrics

    @property
    def promoted_count(self) -> int:
        return sum(1 for result in self.candidate_results if result.promoted)


@dataclass(frozen=True)
class PlannedControlAction:
    ranked_action: RankedAction
    attempt_key: str
    critical_paths: tuple[object, ...] = ()
    replication_plan: Mapping[str, Any] | None = None
    movement_plan: Mapping[str, Any] | None = None
    planning_failure_reason: str | None = None
    planning_failure_action_params: Mapping[str, Any] | None = None

    @property
    def action_id(self) -> str:
        return self.ranked_action.action_id


SessionFactory = Callable[[], object]


def build_vivado_session(
    config: AgentConfig,
    resource_plan: ResourcePlan | None = None,
) -> VivadoSession:
    plan = resource_plan or resolve_resource_plan(config)
    return VivadoSession(
        executable=config.vivado.executable,
        command_timeout_sec=config.vivado.command_timeout_sec,
        startup_timeout_sec=config.vivado.startup_timeout_sec,
        max_threads=plan.vivado_max_threads_effective,
        project_root=config.repo_root,
    )


def build_rw_worker_client(config: AgentConfig) -> RwWorkerClient:
    return RwWorkerClient(
        java_executable=config.rw_worker.java_executable,
        classpath=config.rw_worker.classpath,
        jvm_args=config.rw_worker.jvm_args,
        main_class=config.rw_worker.main_class,
        startup_timeout_sec=config.rw_worker.startup_timeout_sec,
        request_timeout_sec=config.rw_worker.request_timeout_sec,
        checkpoint_timeout_sec=config.rw_worker.checkpoint_timeout_sec,
        feature_timeout_sec=config.rw_worker.feature_timeout_sec,
        project_root=config.repo_root,
    )


def run_baseline_harness(
    *,
    input_dcp: str | Path,
    output_dcp: str | Path,
    contest_clock: str,
    config: AgentConfig,
    vivado_session_factory: SessionFactory | None = None,
    rw_worker_factory: SessionFactory | None = None,
) -> BaselineRunResult:
    # Phase 2 stops at synchronized baseline measurement: create the
    # authoritative checkpoint, load both warm engines from it, query Vivado,
    # and return without attempting any optimization recipe.
    manager = CheckpointManager(
        input_dcp=input_dcp,
        official_output=output_dcp,
        scratch_root=config.paths.scratch_root,
        scratch_prefix=config.paths.scratch_prefix,
    )
    initialization = manager.initialize_official()
    factory = vivado_session_factory or (lambda: build_vivado_session(config))
    rw_factory = rw_worker_factory or (lambda: build_rw_worker_client(config))
    session = factory()
    with session:
        rw_worker = rw_factory()
        with rw_worker:
            return _measure_baseline(
                manager=manager,
                initialization=initialization,
                input_dcp=input_dcp,
                contest_clock=contest_clock,
                config=config,
                session=session,
                rw_worker=rw_worker,
            )


def run_phase4_control_loop(
    *,
    input_dcp: str | Path,
    output_dcp: str | Path,
    contest_clock: str,
    config: AgentConfig,
    run_id: str = "run-001",
    max_iterations: int = 1,
    vivado_session_factory: SessionFactory | None = None,
    rw_worker_factory: SessionFactory | None = None,
    action_catalog: Iterable[ActionCatalogEntry] | None = None,
) -> Phase4LoopResult:
    """Run the deterministic P4 placeholder loop.

    Phase 4 deliberately executes only the validation no-op scaffold. Real
    recipe action IDs may be visible to policy, but this controller refuses to
    execute them even if a test or future caller marks one executable by mistake.
    """

    if max_iterations < 0:
        raise ValueError("max_iterations must be non-negative")

    manager = CheckpointManager(
        input_dcp=input_dcp,
        official_output=output_dcp,
        scratch_root=config.paths.scratch_root,
        scratch_prefix=config.paths.scratch_prefix,
    )
    initialization = manager.initialize_official()
    factory = vivado_session_factory or (lambda: build_vivado_session(config))
    rw_factory = rw_worker_factory or (lambda: build_rw_worker_client(config))
    catalog = tuple(action_catalog) if action_catalog is not None else build_action_catalog()

    candidate_results: list[CandidateResult] = []
    failed_action_ids: set[str] = set()
    last_admissions: tuple[ActionAdmission, ...] = ()
    last_ranked: tuple[RankedAction, ...] = ()
    stop_reason = ITERATION_BOUND

    session = factory()
    with session:
        rw_worker = rw_factory()
        with rw_worker:
            baseline = _measure_baseline(
                manager=manager,
                initialization=initialization,
                input_dcp=input_dcp,
                contest_clock=contest_clock,
                config=config,
                session=session,
                rw_worker=rw_worker,
            )
            store = CandidateStore(
                config.paths.artifact_root,
                benchmark_id=baseline.feature_snapshot.benchmark_id,
                run_id=run_id,
            )
            regression_log = RegressionLog(
                config.paths.artifact_root,
                benchmark_id=baseline.feature_snapshot.benchmark_id,
                run_id=run_id,
            )
            current_best_metrics = baseline.contest_metrics
            official_fingerprint_cache = OfficialLogicalFingerprintCache()

            for iteration in range(1, max_iterations + 1):
                last_admissions = admit_actions(
                    snapshot=baseline.feature_snapshot,
                    thresholds=config.policy,
                    catalog=catalog,
                    current_phase=4,
                    failed_action_ids=failed_action_ids,
                )
                last_ranked = rank_actions(
                    admissions=last_admissions,
                    snapshot=baseline.feature_snapshot,
                    thresholds=config.policy,
                )
                selected = select_best_action(last_ranked)
                if selected is None:
                    stop_reason = NO_EXECUTABLE_ACTION
                    break
                if selected.action_id != P4_VALIDATION_NOOP:
                    raise RuntimeError(
                        f"{UNSUPPORTED_EXECUTABLE_ACTION}: {selected.action_id}"
                    )

                scratch = manager.create_scratch(iteration)
                gate_result = run_promotion_gate(
                    request=PromotionGateRequest(
                        candidate_id=_candidate_id(iteration, selected.action_id),
                        iteration=iteration,
                        action_id=selected.action_id,
                        action_params=selected.admission.entry.params,
                        equivalence_mode=(
                            selected.admission.entry.required_equivalence_mode
                        ),
                        contest_clock=contest_clock,
                        current_best_checkpoint=manager.official_output,
                        current_best_metrics=current_best_metrics,
                        scratch_checkpoint=scratch.path,
                        equivalence_artifact_dir=store.equivalence_dir,
                    ),
                    vivado_session=session,
                    checkpoint_manager=manager,
                    rw_worker=rw_worker,
                    candidate_store=store,
                    regression_log=regression_log,
                    official_fingerprint_cache=official_fingerprint_cache,
                )
                result = gate_result.candidate_result
                candidate_results.append(result)
                if result.promoted:
                    current_best_metrics = result.contest_after
                else:
                    failed_action_ids.add(result.action_id)

    return Phase4LoopResult(
        baseline=baseline,
        run_id=run_id,
        run_artifact_dir=store.run_dir,
        equivalence_artifact_dir=store.equivalence_dir,
        admissions=last_admissions,
        ranked_actions=last_ranked,
        candidate_results=tuple(candidate_results),
        stop_reason=stop_reason,
    )


def run_control_loop(
    *,
    input_dcp: str | Path,
    output_dcp: str | Path,
    contest_clock: str,
    config: AgentConfig,
    run_id: str = "run-001",
    max_iterations: int = 1,
    vivado_session_factory: SessionFactory | None = None,
    rw_worker_factory: SessionFactory | None = None,
    candidate_store_factory: Callable[..., CandidateStore] | None = None,
    action_catalog: Iterable[ActionCatalogEntry] | None = None,
    current_phase: int,
) -> Phase4LoopResult:
    """Run implemented lifecycle-backed recipe actions for the requested phase."""

    if max_iterations < 0:
        raise ValueError("max_iterations must be non-negative")

    manager = CheckpointManager(
        input_dcp=input_dcp,
        official_output=output_dcp,
        scratch_root=config.paths.scratch_root,
        scratch_prefix=config.paths.scratch_prefix,
    )
    initialization = manager.initialize_official()
    factory = vivado_session_factory or (lambda: build_vivado_session(config))
    rw_factory = rw_worker_factory or (lambda: build_rw_worker_client(config))
    catalog = tuple(action_catalog) if action_catalog is not None else build_action_catalog()

    candidate_results: list[CandidateResult] = []
    recipe_provenance_paths: list[Path] = []
    replication_certificate_paths: list[Path] = []
    movement_proof_paths: list[Path] = []
    failed_attempt_keys: set[str] = set()
    failed_replication_scope_digests_by_action: dict[str, set[str]] = {}
    failed_movement_scope_digests_by_action: dict[str, set[str]] = {}
    last_admissions: tuple[ActionAdmission, ...] = ()
    last_ranked: tuple[RankedAction, ...] = ()
    stop_reason = ITERATION_BOUND

    session = factory()
    with session:
        rw_worker = rw_factory()
        with rw_worker:
            lifecycle = CheckpointLifecycle(checkpoint_manager=manager)
            initial_load = lifecycle.load_initial_working_best(
                vivado_session=session,
                rw_worker=rw_worker,
            )
            baseline = _measure_loaded_best(
                manager=manager,
                initialization=initialization,
                input_dcp=input_dcp,
                contest_clock=contest_clock,
                config=config,
                session=session,
                rw_worker=rw_worker,
                checkpoint_identity=initial_load.rapidwright_checkpoint
                or lifecycle.feature_checkpoint_identity(),
            )
            store_factory = candidate_store_factory or CandidateStore
            store = store_factory(
                config.paths.artifact_root,
                benchmark_id=baseline.feature_snapshot.benchmark_id,
                run_id=run_id,
            )
            regression_log = RegressionLog(
                config.paths.artifact_root,
                benchmark_id=baseline.feature_snapshot.benchmark_id,
                run_id=run_id,
            )
            current_snapshot = baseline.feature_snapshot
            current_best_metrics = baseline.contest_metrics
            current_best_fast_gate = baseline.fast_gate
            current_critical_paths = baseline.contest_critical_paths
            official_fingerprint_cache = OfficialLogicalFingerprintCache()
            physopt_recipe = PhysoptPortfolioRecipe()
            selective_reroute_recipe = SelectiveRerouteRecipe()
            clustered_replication_recipe = ClusteredReplicationRecipe()
            detour_move_recipe = DetourLocalMoveRecipe()

            for iteration in range(1, max_iterations + 1):
                lifecycle.assert_ready_for_action(
                    RecipeEngineContract(
                        reads_vivado_best=True,
                        reads_rapidwright_best=True,
                    )
                )
                last_admissions = admit_actions(
                    snapshot=current_snapshot,
                    thresholds=config.policy,
                    catalog=catalog,
                    current_phase=current_phase,
                )
                last_ranked = rank_actions(
                    admissions=last_admissions,
                    snapshot=current_snapshot,
                    thresholds=config.policy,
                )
                selected = _select_next_untried_action(
                    ranked=last_ranked,
                    failed_attempt_keys=failed_attempt_keys,
                    session=session,
                    rw_worker=rw_worker,
                    contest_clock=contest_clock,
                    critical_path_count=config.feature_extraction.critical_path_count,
                    snapshot=current_snapshot,
                    policy_thresholds=config.policy,
                    source_checkpoint_identity=lifecycle.feature_checkpoint_identity(),
                    current_phase=current_phase,
                    failed_replication_scope_digests_by_action=failed_replication_scope_digests_by_action,
                    failed_movement_scope_digests_by_action=failed_movement_scope_digests_by_action,
                    critical_paths=current_critical_paths,
                )
                if selected is None:
                    stop_reason = NO_EXECUTABLE_ACTION
                    break
                ranked_action = selected.ranked_action
                if not _control_loop_supports_action(
                    selected.action_id,
                    current_phase=current_phase,
                ):
                    raise RuntimeError(
                        f"{UNSUPPORTED_EXECUTABLE_ACTION}: {selected.action_id}"
                    )

                candidate_id = _candidate_id(iteration, selected.action_id)
                if selected.planning_failure_reason is not None:
                    planning_failure = _planning_failure_candidate_result(
                        candidate_id=candidate_id,
                        iteration=iteration,
                        action_id=selected.action_id,
                        action_params=selected.planning_failure_action_params
                        or ranked_action.admission.entry.params,
                        checkpoint_path=Path(
                            lifecycle.feature_checkpoint_identity().path
                        ),
                        official_output=manager.official_output,
                        contest_metrics=current_best_metrics,
                        fast_gate=current_best_fast_gate,
                        equivalence_mode=ranked_action.admission.entry.required_equivalence_mode,
                        rejection_reason=selected.planning_failure_reason,
                    )
                    store.write_candidate(planning_failure)
                    regression_log.append_candidate(planning_failure)
                    candidate_results.append(planning_failure)
                    failed_attempt_keys.add(selected.attempt_key)
                    continue

                scratch_path = manager.scratch_path(iteration).resolve()
                scratch_path.parent.mkdir(parents=True, exist_ok=True)
                recipe = (
                    physopt_recipe
                    if is_physopt_action(selected.action_id)
                    else (
                        clustered_replication_recipe
                        if is_clustered_replication_action(selected.action_id)
                        else (
                            detour_move_recipe
                            if is_detour_move_action(selected.action_id)
                            else selective_reroute_recipe
                        )
                    )
                )
                source_checkpoint_identity = lifecycle.feature_checkpoint_identity()
                if is_selective_reroute_action(selected.action_id):
                    try:
                        plan_selective_reroute_scope(
                            action_id=selected.action_id,
                            params=ranked_action.admission.entry.params,
                            estimated_runtime_sec=ranked_action.admission.entry.estimated_runtime_sec,
                            preset_ref=ranked_action.admission.entry.preset_ref,
                            critical_paths=selected.critical_paths,
                            snapshot=current_snapshot,
                            policy_thresholds=config.policy,
                            source_checkpoint_identity=source_checkpoint_identity,
                        )
                    except ValueError:
                        recipe_result = recipe.execute(
                            RecipeExecutionRequest(
                                candidate_id=candidate_id,
                                iteration=iteration,
                                catalog_entry=ranked_action.admission.entry,
                                snapshot=current_snapshot,
                                scratch_checkpoint_path=scratch_path,
                                contest_clock=contest_clock,
                                vivado_session=session,
                                rw_worker=rw_worker,
                                critical_paths=selected.critical_paths,
                                open_checkpoint_before_execution=False,
                                policy_thresholds=config.policy,
                                source_checkpoint_identity=source_checkpoint_identity,
                            )
                        )
                        provenance_path = store.write_recipe_provenance(
                            recipe_result.provenance
                        )
                        recipe_provenance_paths.append(provenance_path)
                        failed_attempt_keys.add(selected.attempt_key)
                        continue

                required_equivalence_mode = (
                    ranked_action.admission.entry.required_equivalence_mode
                )
                if required_equivalence_mode == EquivalenceMode.EXACT_LOGICAL_HASH:
                    _ensure_current_best_logical_fingerprint_cache(
                        official_fingerprint_cache=official_fingerprint_cache,
                        lifecycle=lifecycle,
                        manager=manager,
                        session=session,
                        artifact_dir=store.equivalence_dir,
                    )
                contract = (
                    RecipeEngineContract.vivado_current_candidate()
                    if is_physopt_action(selected.action_id)
                    else RecipeEngineContract.rapidwright_damage_vivado_repair_candidate()
                )
                lifecycle.mark_recipe_started(
                    candidate_id=candidate_id,
                    contract=contract,
                    reason=selected.action_id,
                )
                recipe_request = RecipeExecutionRequest(
                    candidate_id=candidate_id,
                    iteration=iteration,
                    catalog_entry=ranked_action.admission.entry,
                    snapshot=current_snapshot,
                    scratch_checkpoint_path=scratch_path,
                    contest_clock=contest_clock,
                    vivado_session=session,
                    rw_worker=rw_worker,
                    critical_paths=selected.critical_paths,
                    open_checkpoint_before_execution=False,
                    policy_thresholds=config.policy,
                    source_checkpoint_identity=source_checkpoint_identity,
                )
                recipe_result = None
                try:
                    if is_clustered_replication_action(selected.action_id):
                        if selected.replication_plan is None:
                            raise RuntimeError(
                                f"{UNSUPPORTED_EXECUTABLE_ACTION}: missing replication plan"
                            )
                        recipe_result = clustered_replication_recipe.execute_planned(
                            recipe_request,
                            replication_plan=selected.replication_plan,
                            certificate_store=store,
                            cleanup_on_failure=False,
                        )
                    elif is_detour_move_action(selected.action_id):
                        if selected.movement_plan is None:
                            raise RuntimeError(
                                f"{UNSUPPORTED_EXECUTABLE_ACTION}: missing movement plan"
                            )
                        recipe_result = detour_move_recipe.execute_planned(
                            recipe_request,
                            movement_plan=selected.movement_plan,
                            movement_proof_store=store,
                            cleanup_on_failure=False,
                        )
                    else:
                        recipe_result = recipe.execute(recipe_request)
                    result_checkpoint_path = _recipe_result_checkpoint_path(recipe_result)
                    if recipe_result.mutated:
                        lifecycle.record_saved_candidate(
                            candidate_id=candidate_id,
                            candidate_path=result_checkpoint_path,
                            source_engine=EngineName.VIVADO,
                            output_source=CandidateOutputSource.VIVADO_CURRENT,
                        )
                    certificate_path = None
                    if is_clustered_replication_action(selected.action_id):
                        if recipe_result.mutated:
                            certificate_path = (
                                recipe_result.replication_certificate_artifact_path
                            )
                            if certificate_path is None:
                                raise RuntimeError(
                                    "Clustered replication mutated without "
                                    "certificate artifact"
                            )
                            replication_certificate_paths.append(certificate_path)
                    elif is_detour_move_action(selected.action_id):
                        proof_path = getattr(
                            recipe_result,
                            "movement_proof_artifact_path",
                            None,
                        )
                        if recipe_result.mutated:
                            if proof_path is None:
                                raise RuntimeError(
                                    "Detour movement mutated without movement proof "
                                    "artifact"
                                )
                            movement_proof_paths.append(Path(proof_path))
                    else:
                        provenance_path = store.write_recipe_provenance(
                            recipe_result.provenance
                        )
                        recipe_result = replace(
                            recipe_result,
                            provenance_artifact_path=provenance_path,
                        )
                        recipe_provenance_paths.append(provenance_path)
                        certificate_path = provenance_path
                    promotion_request = None
                    if recipe_result.mutated:
                        promotion_request = PromotionGateRequest(
                            candidate_id=candidate_id,
                            iteration=iteration,
                            action_id=ranked_action.action_id,
                            action_params=recipe_result.action_params,
                            equivalence_mode=required_equivalence_mode,
                            contest_clock=contest_clock,
                            current_best_checkpoint=(
                                Path(source_checkpoint_identity.path)
                                if is_clustered_replication_action(selected.action_id)
                                else manager.official_output
                            ),
                            current_best_metrics=current_best_metrics,
                            scratch_checkpoint=result_checkpoint_path,
                            equivalence_artifact_dir=store.equivalence_dir,
                            fast_gate_evidence=getattr(
                                recipe_result,
                                "fast_gate_evidence",
                                None,
                            ),
                            certificate_path=(
                                certificate_path
                                if required_equivalence_mode
                                == EquivalenceMode.RECIPE_CERTIFICATE
                                else None
                            ),
                        )
                except Exception:
                    cleanup_scratch = scratch_path
                    if recipe_result is not None:
                        try:
                            cleanup_scratch = _recipe_result_checkpoint_path(recipe_result)
                        except Exception:
                            cleanup_scratch = scratch_path
                    _cleanup_failed_recipe_attempt(
                        checkpoint_manager=manager,
                        vivado_session=session,
                        rw_worker=rw_worker,
                        scratch=cleanup_scratch,
                        checkpoint_lifecycle=lifecycle,
                        candidate_id=candidate_id,
                    )
                    raise
                if not recipe_result.mutated:
                    result_checkpoint_path = _recipe_result_checkpoint_path(recipe_result)
                    rollback_source = _cleanup_failed_recipe_attempt(
                        checkpoint_manager=manager,
                        vivado_session=session,
                        rw_worker=rw_worker,
                        scratch=result_checkpoint_path,
                        checkpoint_lifecycle=lifecycle,
                        candidate_id=candidate_id,
                    )
                    if is_clustered_replication_action(selected.action_id):
                        failed_result = _recipe_failure_candidate_result(
                            candidate_id=candidate_id,
                            iteration=iteration,
                            action_id=selected.action_id,
                            action_params=recipe_result.action_params,
                            checkpoint_path=result_checkpoint_path,
                            official_output=manager.official_output,
                            contest_metrics=current_best_metrics,
                            fast_gate=current_best_fast_gate,
                            equivalence_mode=required_equivalence_mode,
                            rejection_reason=(
                                str(recipe_result.failure_reason_code)
                                if recipe_result.failure_reason_code
                                else "clustered_replication_execution_failed"
                            ),
                            rollback_source=rollback_source,
                        )
                        store.write_candidate(failed_result)
                        regression_log.append_candidate(failed_result)
                        candidate_results.append(failed_result)
                        _record_failed_replication_scope(
                            failed_replication_scope_digests_by_action,
                            action_id=selected.action_id,
                            replication_plan=selected.replication_plan,
                        )
                    if is_detour_move_action(selected.action_id):
                        proof_path = getattr(
                            recipe_result,
                            "movement_proof_artifact_path",
                            None,
                        )
                        if proof_path is not None:
                            movement_proof_paths.append(Path(proof_path))
                        failed_result = _recipe_failure_candidate_result(
                            candidate_id=candidate_id,
                            iteration=iteration,
                            action_id=selected.action_id,
                            action_params=recipe_result.action_params,
                            checkpoint_path=result_checkpoint_path,
                            official_output=manager.official_output,
                            contest_metrics=current_best_metrics,
                            fast_gate=current_best_fast_gate,
                            equivalence_mode=required_equivalence_mode,
                            rejection_reason=(
                                str(recipe_result.failure_reason_code)
                                if recipe_result.failure_reason_code
                                else "detour_move_execution_failed"
                            ),
                            rollback_source=rollback_source,
                        )
                        store.write_candidate(failed_result)
                        regression_log.append_candidate(failed_result)
                        candidate_results.append(failed_result)
                        _record_failed_movement_scope(
                            failed_movement_scope_digests_by_action,
                            action_id=selected.action_id,
                            movement_plan=selected.movement_plan,
                        )
                    failed_attempt_keys.add(selected.attempt_key)
                    continue

                gate_result = run_promotion_gate(
                    request=promotion_request,
                    vivado_session=session,
                    checkpoint_manager=manager,
                    rw_worker=rw_worker,
                    candidate_store=store,
                    regression_log=regression_log,
                    official_fingerprint_cache=official_fingerprint_cache,
                    checkpoint_lifecycle=lifecycle,
                )
                result = gate_result.candidate_result
                candidate_results.append(result)
                if result.promoted:
                    current_best_metrics = result.contest_after
                    measured_best = _measure_loaded_best(
                        manager=manager,
                        initialization=initialization,
                        input_dcp=input_dcp,
                        contest_clock=contest_clock,
                        config=config,
                        session=session,
                        rw_worker=rw_worker,
                        checkpoint_identity=lifecycle.feature_checkpoint_identity(),
                    )
                    current_snapshot = measured_best.feature_snapshot
                    current_best_fast_gate = measured_best.fast_gate
                    current_critical_paths = measured_best.contest_critical_paths
                else:
                    if is_clustered_replication_action(selected.action_id):
                        _record_failed_replication_scope(
                            failed_replication_scope_digests_by_action,
                            action_id=selected.action_id,
                            replication_plan=selected.replication_plan,
                        )
                    if is_detour_move_action(selected.action_id):
                        _record_failed_movement_scope(
                            failed_movement_scope_digests_by_action,
                            action_id=selected.action_id,
                            movement_plan=selected.movement_plan,
                        )
                    failed_attempt_keys.add(selected.attempt_key)

    return Phase4LoopResult(
        baseline=baseline,
        run_id=run_id,
        run_artifact_dir=store.run_dir,
        equivalence_artifact_dir=store.equivalence_dir,
        admissions=last_admissions,
        ranked_actions=last_ranked,
        candidate_results=tuple(candidate_results),
        stop_reason=stop_reason,
        recipe_provenance_artifact_paths=tuple(recipe_provenance_paths),
        replication_certificate_artifact_paths=tuple(replication_certificate_paths),
        movement_proof_artifact_paths=tuple(movement_proof_paths),
    )


def _planning_failure_candidate_result(
    *,
    candidate_id: str,
    iteration: int,
    action_id: str,
    action_params: Mapping[str, Any],
    checkpoint_path: Path,
    official_output: Path,
    contest_metrics: ContestClockMetrics,
    fast_gate: FastGateResult,
    equivalence_mode: EquivalenceMode,
    rejection_reason: str,
) -> CandidateResult:
    return CandidateResult(
        candidate_id=candidate_id,
        iteration=iteration,
        action_id=action_id,
        action_params=dict(action_params),
        checkpoint_path=checkpoint_path,
        scratch_dcp=None,
        official_output=official_output,
        contest_before=contest_metrics,
        contest_after=contest_metrics,
        delta_fmax_mhz=0.0,
        delta_wns_ns=0.0,
        fast_gate=fast_gate,
        outcome=CandidateOutcome.REJECTED,
        promoted=False,
        rejection_reason=rejection_reason,
        rollback_source=None,
        equivalence_required=equivalence_mode != EquivalenceMode.NOT_RUN,
        equivalence_mode=equivalence_mode,
        equivalence_ok=None,
        equivalence_outcome=EquivalenceOutcome.NOT_RUN,
        equivalence_artifact_path=None,
    )


def _recipe_failure_candidate_result(
    *,
    candidate_id: str,
    iteration: int,
    action_id: str,
    action_params: Mapping[str, Any],
    checkpoint_path: Path,
    official_output: Path,
    contest_metrics: ContestClockMetrics,
    fast_gate: FastGateResult,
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
        official_output=official_output,
        contest_before=contest_metrics,
        contest_after=contest_metrics,
        delta_fmax_mhz=0.0,
        delta_wns_ns=0.0,
        fast_gate=fast_gate,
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


def _measure_baseline(
    *,
    manager: CheckpointManager,
    initialization: CheckpointProvenance,
    input_dcp: str | Path,
    contest_clock: str,
    config: AgentConfig,
    session,
    rw_worker,
) -> BaselineRunResult:
    reload_provenance = manager.reload_engines(session, rw_worker, action="initialize")
    return _measure_loaded_best(
        manager=manager,
        initialization=initialization,
        input_dcp=input_dcp,
        contest_clock=contest_clock,
        config=config,
        session=session,
        rw_worker=rw_worker,
        checkpoint_identity=reload_provenance.checkpoint,
    )


def _measure_loaded_best(
    *,
    manager: CheckpointManager,
    initialization: CheckpointProvenance,
    input_dcp: str | Path,
    contest_clock: str,
    config: AgentConfig,
    session,
    rw_worker,
    checkpoint_identity,
) -> BaselineRunResult:
    if hasattr(session, "query_contest_clock_and_critical_paths"):
        contest_metrics, contest_paths = session.query_contest_clock_and_critical_paths(
            contest_clock,
            config.feature_extraction.critical_path_count,
        )
    else:
        contest_metrics = session.query_contest_clock(contest_clock)
        contest_paths = session.query_contest_critical_paths(
            contest_clock,
            config.feature_extraction.critical_path_count,
        )
    fast_gate = session.run_fast_gate()
    worker_features = rw_worker.get_feature_snapshot(
        checkpoint_identity,
        config.feature_extraction,
        contest_paths,
    ).result
    feature_snapshot = build_feature_snapshot(
        benchmark_id=Path(input_dcp).stem,
        contest=contest_metrics,
        fast_gate=fast_gate,
        worker_features=worker_features,
        feature_extraction=config.feature_extraction,
        thresholds=config.policy,
    )
    return BaselineRunResult(
        official_output=manager.official_output,
        initialization=initialization,
        contest_metrics=contest_metrics,
        fast_gate=fast_gate,
        feature_snapshot=feature_snapshot,
        contest_critical_paths=tuple(contest_paths),
    )


def _ensure_current_best_logical_fingerprint_cache(
    *,
    official_fingerprint_cache: OfficialLogicalFingerprintCache,
    lifecycle: CheckpointLifecycle,
    manager: CheckpointManager,
    session,
    artifact_dir: Path,
) -> None:
    if not lifecycle.current_vivado_clean_best_valid():
        raise RuntimeError("Vivado must be a proven clean best before fingerprint cache")
    lookup = official_fingerprint_cache.lookup(manager.official_output)
    if lookup.fingerprint is not None:
        return
    generation_id = lifecycle.generation_id
    if generation_id is None:
        raise RuntimeError("No lifecycle generation is loaded")
    fingerprint = build_current_design_logical_fingerprint(
        vivado_session=session,
        checkpoint_path=manager.official_output,
        artifact_dir=artifact_dir,
        label=f"generation_{generation_id:04d}_current_best_before",
    )
    official_fingerprint_cache.store(identity=lookup.identity, fingerprint=fingerprint)


def _control_loop_supports_action(action_id: str, *, current_phase: int) -> bool:
    if is_physopt_action(action_id) or is_selective_reroute_action(action_id):
        return current_phase >= 5
    if is_clustered_replication_action(action_id):
        return _control_loop_supports_clustered_replication(current_phase)
    if is_detour_move_action(action_id):
        return _control_loop_supports_detour_move(current_phase)
    return False


def _control_loop_supports_clustered_replication(current_phase: int) -> bool:
    return current_phase >= 6


def _control_loop_supports_detour_move(current_phase: int) -> bool:
    return current_phase >= 7


def _select_next_untried_action(
    *,
    ranked: Iterable[RankedAction],
    failed_attempt_keys: set[str],
    session,
    rw_worker,
    contest_clock: str,
    critical_path_count: int,
    snapshot: FeatureSnapshot,
    policy_thresholds,
    source_checkpoint_identity,
    current_phase: int,
    failed_replication_scope_digests_by_action: Mapping[str, Iterable[str]] | None = None,
    failed_movement_scope_digests_by_action: Mapping[str, Iterable[str]] | None = None,
    critical_paths: Iterable[object] | None = None,
) -> PlannedControlAction | None:
    critical_paths = tuple(critical_paths or ()) or None
    for action in ranked:
        if not action.admission.executable:
            continue
        if is_physopt_action(action.action_id):
            scope_digest = physopt_attempt_scope_digest(
                action_id=action.action_id,
                params=action.admission.entry.params,
                estimated_runtime_sec=action.admission.entry.estimated_runtime_sec,
                preset_ref=action.admission.entry.preset_ref,
                contest_group=snapshot.contest.path_group or contest_clock,
            )
            action_params = physopt_attempt_action_params(
                action_id=action.action_id,
                params=action.admission.entry.params,
                estimated_runtime_sec=action.admission.entry.estimated_runtime_sec,
                contest_group=snapshot.contest.path_group or contest_clock,
            )
            attempt_key = _recipe_attempt_key(
                action_id=action.action_id,
                action_params=action_params,
                scope_digest=scope_digest,
            )
            if attempt_key not in failed_attempt_keys:
                return PlannedControlAction(ranked_action=action, attempt_key=attempt_key)
            continue
        if is_selective_reroute_action(action.action_id):
            if critical_paths is None:
                critical_paths = tuple(
                    session.query_contest_critical_paths(
                        contest_clock,
                        critical_path_count,
                    )
                )
            scope_digest = selective_reroute_attempt_scope_digest(
                action_id=action.action_id,
                params=action.admission.entry.params,
                estimated_runtime_sec=action.admission.entry.estimated_runtime_sec,
                preset_ref=action.admission.entry.preset_ref,
                critical_paths=critical_paths,
                snapshot=snapshot,
                policy_thresholds=policy_thresholds,
                source_checkpoint_identity=source_checkpoint_identity,
            )
            action_params = selective_reroute_attempt_action_params(
                action_id=action.action_id,
                params=action.admission.entry.params,
                estimated_runtime_sec=action.admission.entry.estimated_runtime_sec,
            )
            attempt_key = _recipe_attempt_key(
                action_id=action.action_id,
                action_params=action_params,
                scope_digest=scope_digest,
            )
            if attempt_key not in failed_attempt_keys:
                return PlannedControlAction(
                    ranked_action=action,
                    attempt_key=attempt_key,
                    critical_paths=critical_paths,
                )
            continue
        if (
            _control_loop_supports_detour_move(current_phase)
            and is_detour_move_action(action.action_id)
        ):
            if critical_paths is None:
                critical_paths = tuple(
                    session.query_contest_critical_paths(
                        contest_clock,
                        critical_path_count,
                    )
                )
            action_params = detour_move_attempt_action_params(
                action_id=action.action_id,
                params=action.admission.entry.params,
            )
            planning_failure_scope_digest = _detour_move_planning_failure_scope_digest(
                action_id=action.action_id,
                action_params=action_params,
                source_checkpoint_identity=source_checkpoint_identity,
            )
            planning_failure_attempt_key = _recipe_attempt_key(
                action_id=action.action_id,
                action_params=action_params,
                scope_digest=planning_failure_scope_digest,
            )
            if planning_failure_attempt_key in failed_attempt_keys:
                continue
            try:
                plan_response = rw_worker.detour_move_plan(
                    action_id=action.action_id,
                    action_params=action_params,
                    source_checkpoint_identity=(
                        source_checkpoint_identity.to_dict()
                        if hasattr(source_checkpoint_identity, "to_dict")
                        else source_checkpoint_identity
                    ),
                    contest_critical_paths=tuple(
                        path
                        for path in critical_paths
                        if hasattr(path, "to_dict")
                    ),
                    feature_snapshot=snapshot.to_dict(),
                    suppressed_scope_digests=tuple(
                        sorted(
                            (
                                failed_movement_scope_digests_by_action
                                or {}
                            ).get(action.action_id, ())
                        )
                    ),
                )
                plan_result = _worker_response_result(plan_response)
                plan = plan_result.get("movement_plan")
                if plan_result.get("status") != "ok" or not isinstance(plan, Mapping):
                    return PlannedControlAction(
                        ranked_action=action,
                        attempt_key=planning_failure_attempt_key,
                        critical_paths=critical_paths,
                        planning_failure_reason=_detour_move_planning_failure_reason(
                            plan_result
                        ),
                        planning_failure_action_params=action_params,
                    )
                scope_digest_value = plan.get("scope_digest")
                if not scope_digest_value:
                    return PlannedControlAction(
                        ranked_action=action,
                        attempt_key=planning_failure_attempt_key,
                        critical_paths=critical_paths,
                        planning_failure_reason=RW_DETOUR_MOVE_PLANNING_FAILED,
                        planning_failure_action_params=action_params,
                    )
                scope_digest = str(scope_digest_value)
            except Exception:
                return PlannedControlAction(
                    ranked_action=action,
                    attempt_key=planning_failure_attempt_key,
                    critical_paths=critical_paths,
                    planning_failure_reason=RW_DETOUR_MOVE_PLANNING_FAILED,
                    planning_failure_action_params=action_params,
                )
            attempt_key = _recipe_attempt_key(
                action_id=action.action_id,
                action_params=action_params,
                scope_digest=scope_digest,
            )
            if attempt_key not in failed_attempt_keys:
                return PlannedControlAction(
                    ranked_action=action,
                    attempt_key=attempt_key,
                    critical_paths=critical_paths,
                    movement_plan=plan,
                )
            continue
        if not (
            _control_loop_supports_clustered_replication(current_phase)
            and is_clustered_replication_action(action.action_id)
        ):
            continue
        if critical_paths is None:
            critical_paths = tuple(
                session.query_contest_critical_paths(contest_clock, critical_path_count)
            )
        action_params = clustered_replication_attempt_action_params(
            action_id=action.action_id,
            params=action.admission.entry.params,
        )
        planning_failure_scope_digest = _replication_planning_failure_scope_digest(
            action_id=action.action_id,
            action_params=action_params,
            source_checkpoint_identity=source_checkpoint_identity,
        )
        planning_failure_attempt_key = _recipe_attempt_key(
            action_id=action.action_id,
            action_params=action_params,
            scope_digest=planning_failure_scope_digest,
        )
        if planning_failure_attempt_key in failed_attempt_keys:
            continue
        try:
            plan_response = rw_worker.plan_clustered_replication(
                action_id=action.action_id,
                action_params=action_params,
                source_checkpoint_identity=(
                    source_checkpoint_identity.to_dict()
                    if hasattr(source_checkpoint_identity, "to_dict")
                    else source_checkpoint_identity
                ),
                contest_critical_paths=tuple(
                    path
                    for path in critical_paths
                    if hasattr(path, "to_dict")
                ),
                feature_snapshot=snapshot.to_dict(),
                suppressed_scope_digests=tuple(
                    sorted(
                        (
                            failed_replication_scope_digests_by_action
                            or {}
                        ).get(action.action_id, ())
                    )
                ),
            )
            plan_result = _worker_response_result(plan_response)
            plan = plan_result.get("replication_plan")
            if plan_result.get("status") != "ok" or not isinstance(plan, Mapping):
                return PlannedControlAction(
                    ranked_action=action,
                    attempt_key=planning_failure_attempt_key,
                    critical_paths=critical_paths,
                    planning_failure_reason=_clustered_replication_planning_failure_reason(
                        plan_result
                    ),
                    planning_failure_action_params=action_params,
                )
            scope_digest_value = plan.get("scope_digest")
            if not scope_digest_value:
                return PlannedControlAction(
                    ranked_action=action,
                    attempt_key=planning_failure_attempt_key,
                    critical_paths=critical_paths,
                    planning_failure_reason=CLUSTERED_REPLICATION_PLANNING_FAILED,
                    planning_failure_action_params=action_params,
                )
            scope_digest = str(scope_digest_value)
        except Exception:
            return PlannedControlAction(
                ranked_action=action,
                attempt_key=planning_failure_attempt_key,
                critical_paths=critical_paths,
                planning_failure_reason=CLUSTERED_REPLICATION_PLANNING_FAILED,
                planning_failure_action_params=action_params,
            )
        attempt_key = _recipe_attempt_key(
            action_id=action.action_id,
            action_params=action_params,
            scope_digest=scope_digest,
        )
        if attempt_key not in failed_attempt_keys:
            return PlannedControlAction(
                ranked_action=action,
                attempt_key=attempt_key,
                critical_paths=critical_paths,
                replication_plan=plan,
            )
    return None


def _recipe_attempt_key(
    *,
    action_id: str,
    action_params,
    scope_digest: str,
) -> str:
    params_items = tuple(
        sorted((str(key), repr(value)) for key, value in dict(action_params).items())
    )
    return repr((action_id, params_items, scope_digest))


def _record_failed_replication_scope(
    failed_scope_digests_by_action: dict[str, set[str]],
    *,
    action_id: str,
    replication_plan: Mapping[str, Any] | None,
) -> None:
    if not is_clustered_replication_action(action_id) or not isinstance(
        replication_plan,
        Mapping,
    ):
        return
    scope_digest = replication_plan.get("scope_digest")
    if isinstance(scope_digest, str) and scope_digest:
        failed_scope_digests_by_action.setdefault(action_id, set()).add(scope_digest)


def _record_failed_movement_scope(
    failed_scope_digests_by_action: dict[str, set[str]],
    *,
    action_id: str,
    movement_plan: Mapping[str, Any] | None,
) -> None:
    if not is_detour_move_action(action_id) or not isinstance(
        movement_plan,
        Mapping,
    ):
        return
    scope_digest = movement_plan.get("scope_digest")
    if isinstance(scope_digest, str) and scope_digest:
        failed_scope_digests_by_action.setdefault(action_id, set()).add(scope_digest)


def _worker_response_result(response: object) -> Mapping[str, Any]:
    if isinstance(response, Mapping):
        return response
    result = getattr(response, "result", None)
    return result if isinstance(result, Mapping) else {}


def _clustered_replication_planning_failure_reason(
    plan_result: Mapping[str, Any],
) -> str:
    reason = (
        plan_result.get("rejection_reason")
        or plan_result.get("failure_reason_code")
        or CLUSTERED_REPLICATION_PLANNING_FAILED
    )
    return str(reason)


def _detour_move_planning_failure_reason(
    plan_result: Mapping[str, Any],
) -> str:
    reason = (
        plan_result.get("rejection_reason")
        or plan_result.get("failure_reason_code")
        or RW_DETOUR_MOVE_PLANNING_FAILED
    )
    return str(reason)


def _replication_planning_failure_scope_digest(
    *,
    action_id: str,
    action_params: Mapping[str, Any],
    source_checkpoint_identity: object,
) -> str:
    identity = (
        source_checkpoint_identity.to_dict()
        if hasattr(source_checkpoint_identity, "to_dict")
        else source_checkpoint_identity
    )
    payload = {
        "recipe": "clustered_replication",
        "scope": "planning_failure",
        "action_id": action_id,
        "action_params": _json_ready(action_params),
        "source_checkpoint_identity": _json_ready(identity),
    }
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return "replication-scope-sha256:" + hashlib.sha256(encoded).hexdigest()


def _detour_move_planning_failure_scope_digest(
    *,
    action_id: str,
    action_params: Mapping[str, Any],
    source_checkpoint_identity: object,
) -> str:
    identity = (
        source_checkpoint_identity.to_dict()
        if hasattr(source_checkpoint_identity, "to_dict")
        else source_checkpoint_identity
    )
    return detour_move_scope_payload_digest(
        {
            "recipe": "detour_local_move",
            "scope": "planning_failure",
            "action_id": action_id,
            "action_params": _json_ready(action_params),
            "source_checkpoint_identity": _json_ready(identity),
        }
    )


def _recipe_result_checkpoint_path(recipe_result: object) -> Path:
    value = getattr(recipe_result, "scratch_checkpoint_path", None)
    if value is None:
        value = getattr(recipe_result, "candidate_dcp_path", None)
    if value is None:
        raise RuntimeError("Recipe result does not carry a candidate checkpoint path")
    return Path(value)


def _json_ready(value: object) -> object:
    if isinstance(value, Mapping):
        return {str(key): _json_ready(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_json_ready(item) for item in value]
    if isinstance(value, list):
        return [_json_ready(item) for item in value]
    if isinstance(value, Path):
        return str(value)
    if hasattr(value, "value"):
        return value.value
    return value


def _cleanup_failed_recipe_attempt(
    *,
    checkpoint_manager: CheckpointManager,
    vivado_session,
    rw_worker,
    scratch: Path,
    checkpoint_lifecycle: CheckpointLifecycle | None = None,
    candidate_id: str | None = None,
) -> str | None:
    if checkpoint_lifecycle is not None and candidate_id is not None:
        restore_error: Exception | None = None
        rollback_source: str | None = None
        try:
            checkpoint_lifecycle.mark_candidate_rejected(candidate_id=candidate_id)
            restore = checkpoint_lifecycle.restore_after_rejection(
                vivado_session=vivado_session,
                rw_worker=rw_worker,
            )
            checkpoint = restore.rapidwright_checkpoint or restore.vivado_checkpoint
            rollback_source = None if checkpoint is None else str(checkpoint.path)
        except Exception as exc:
            restore_error = exc
        try:
            checkpoint_manager.discard_scratch(scratch)
        except Exception as discard_error:
            if restore_error is not None:
                restore_error.add_note(
                    f"Scratch discard also failed during P5 lifecycle cleanup: {discard_error}"
                )
                raise restore_error
            raise
        if restore_error is not None:
            raise restore_error
        return rollback_source

    rollback_error: Exception | None = None
    rollback_source: str | None = None
    try:
        rollback = checkpoint_manager.rollback(vivado_session, rw_worker)
        rollback_source = str(rollback.source)
    except Exception as exc:
        rollback_error = exc
    try:
        checkpoint_manager.discard_scratch(scratch)
    except Exception as discard_error:
        if rollback_error is not None:
            rollback_error.add_note(
                f"Scratch discard also failed during P5 pre-gate cleanup: {discard_error}"
            )
            raise rollback_error
        raise
    if rollback_error is not None:
        raise rollback_error
    return rollback_source


def _candidate_id(iteration: int, action_id: str) -> str:
    return f"{iteration:04d}_{action_id.replace('.', '-')}"


def run_phase5_control_loop(
    *,
    input_dcp: str | Path,
    output_dcp: str | Path,
    contest_clock: str,
    config: AgentConfig,
    run_id: str = "run-001",
    max_iterations: int = 1,
    vivado_session_factory: SessionFactory | None = None,
    rw_worker_factory: SessionFactory | None = None,
    candidate_store_factory: Callable[..., CandidateStore] | None = None,
    action_catalog: Iterable[ActionCatalogEntry] | None = None,
) -> Phase4LoopResult:
    return run_control_loop(
        input_dcp=input_dcp,
        output_dcp=output_dcp,
        contest_clock=contest_clock,
        config=config,
        run_id=run_id,
        max_iterations=max_iterations,
        vivado_session_factory=vivado_session_factory,
        rw_worker_factory=rw_worker_factory,
        candidate_store_factory=candidate_store_factory,
        action_catalog=action_catalog,
        current_phase=5,
    )


def run_phase6_control_loop(
    *,
    input_dcp: str | Path,
    output_dcp: str | Path,
    contest_clock: str,
    config: AgentConfig,
    run_id: str = "run-001",
    max_iterations: int = 1,
    vivado_session_factory: SessionFactory | None = None,
    rw_worker_factory: SessionFactory | None = None,
    candidate_store_factory: Callable[..., CandidateStore] | None = None,
    action_catalog: Iterable[ActionCatalogEntry] | None = None,
) -> Phase4LoopResult:
    return run_control_loop(
        input_dcp=input_dcp,
        output_dcp=output_dcp,
        contest_clock=contest_clock,
        config=config,
        run_id=run_id,
        max_iterations=max_iterations,
        vivado_session_factory=vivado_session_factory,
        rw_worker_factory=rw_worker_factory,
        candidate_store_factory=candidate_store_factory,
        action_catalog=action_catalog,
        current_phase=6,
    )


def run_phase7_control_loop(
    *,
    input_dcp: str | Path,
    output_dcp: str | Path,
    contest_clock: str,
    config: AgentConfig,
    run_id: str = "run-001",
    max_iterations: int = 1,
    vivado_session_factory: SessionFactory | None = None,
    rw_worker_factory: SessionFactory | None = None,
    candidate_store_factory: Callable[..., CandidateStore] | None = None,
    action_catalog: Iterable[ActionCatalogEntry] | None = None,
) -> Phase4LoopResult:
    return run_control_loop(
        input_dcp=input_dcp,
        output_dcp=output_dcp,
        contest_clock=contest_clock,
        config=config,
        run_id=run_id,
        max_iterations=max_iterations,
        vivado_session_factory=vivado_session_factory,
        rw_worker_factory=rw_worker_factory,
        candidate_store_factory=candidate_store_factory,
        action_catalog=action_catalog,
        current_phase=7,
    )
