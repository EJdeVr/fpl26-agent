from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from fpl26_agent.config import AgentConfig
from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.resources import ResourcePlan, resolve_resource_plan
from fpl26_agent.runtime.measurement import measure_current_best
from fpl26_agent.sessions.rw_worker_client import RwWorkerClient
from fpl26_agent.sessions.vivado_session import VivadoSession
from fpl26_agent.types import CandidateResult, FeatureSnapshot
from fpl26_agent.validation.checkpoint_manager import (
    CheckpointManager,
    CheckpointProvenance,
)


SessionFactory = Callable[[], object]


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
            reload_provenance = manager.reload_engines(
                session,
                rw_worker,
                action="initialize",
            )
            measurement = measure_current_best(
                vivado_session=session,
                rw_worker=rw_worker,
                checkpoint_identity=reload_provenance.checkpoint,
                benchmark_id=Path(input_dcp).stem,
                feature_extraction=config.feature_extraction,
                thresholds=config.policy,
                contest_clock=contest_clock,
                critical_path_count=config.feature_extraction.critical_path_count,
            )
            return BaselineRunResult(
                official_output=manager.official_output,
                initialization=initialization,
                contest_metrics=measurement.metrics,
                fast_gate=measurement.fast_gate,
                feature_snapshot=measurement.feature_snapshot,
                contest_critical_paths=measurement.critical_paths,
            )
