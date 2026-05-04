from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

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
from fpl26_agent.sessions.rw_worker_client import RwWorkerClient
from fpl26_agent.sessions.vivado_session import VivadoSession
from fpl26_agent.types import CandidateResult, FeatureSnapshot
from fpl26_agent.validation.checkpoint_manager import (
    CheckpointManager,
    CheckpointProvenance,
)
from fpl26_agent.validation.equivalence import OfficialLogicalFingerprintCache
from fpl26_agent.validation.promotion_gate import (
    PromotionGateRequest,
    run_promotion_gate,
)


NO_EXECUTABLE_ACTION = "no_executable_action"
ITERATION_BOUND = "iteration_bound"
UNSUPPORTED_EXECUTABLE_ACTION = "unsupported_executable_action"


@dataclass(frozen=True)
class BaselineRunResult:
    official_output: Path
    initialization: CheckpointProvenance
    contest_metrics: ContestClockMetrics
    fast_gate: FastGateResult
    feature_snapshot: FeatureSnapshot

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


SessionFactory = Callable[[], object]


def build_vivado_session(config: AgentConfig) -> VivadoSession:
    return VivadoSession(
        executable=config.vivado.executable,
        command_timeout_sec=config.vivado.command_timeout_sec,
        startup_timeout_sec=config.vivado.startup_timeout_sec,
        project_root=config.repo_root,
    )


def build_rw_worker_client(config: AgentConfig) -> RwWorkerClient:
    return RwWorkerClient(
        java_executable=config.rw_worker.java_executable,
        classpath=config.rw_worker.classpath,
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
        reload_provenance.checkpoint,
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
    )


def _candidate_id(iteration: int, action_id: str) -> str:
    return f"{iteration:04d}_{action_id.replace('.', '-')}"
