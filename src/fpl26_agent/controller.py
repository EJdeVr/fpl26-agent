from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from fpl26_agent.config import AgentConfig
from fpl26_agent.features.snapshot import build_feature_snapshot
from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.sessions.rw_worker_client import RwWorkerClient
from fpl26_agent.sessions.vivado_session import VivadoSession
from fpl26_agent.types import CandidateResult, FeatureSnapshot
from fpl26_agent.validation.checkpoint_manager import (
    CheckpointManager,
    CheckpointProvenance,
)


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
