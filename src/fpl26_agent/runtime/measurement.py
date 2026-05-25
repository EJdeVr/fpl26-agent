from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from fpl26_agent.config import FeatureExtractionConfig, PolicyThresholds
from fpl26_agent.features.snapshot import build_feature_snapshot
from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.types import CheckpointIdentity, FeatureSnapshot


@dataclass(frozen=True)
class CurrentMeasurement:
    checkpoint_identity: CheckpointIdentity
    benchmark_id: str
    contest_clock: str
    metrics: ContestClockMetrics
    critical_paths: tuple[object, ...]
    fast_gate: FastGateResult
    feature_snapshot: FeatureSnapshot
    worker_features: Mapping[str, Any]


def measure_current_best(
    *,
    vivado_session: Any,
    rw_worker: Any,
    checkpoint_identity: CheckpointIdentity,
    benchmark_id: str,
    contest_clock: str,
    feature_extraction: FeatureExtractionConfig,
    thresholds: PolicyThresholds,
    critical_path_count: int | None = None,
) -> CurrentMeasurement:
    path_count = (
        feature_extraction.critical_path_count
        if critical_path_count is None
        else critical_path_count
    )
    if hasattr(vivado_session, "query_contest_clock_and_critical_paths"):
        metrics, critical_paths = vivado_session.query_contest_clock_and_critical_paths(
            contest_clock,
            path_count,
        )
    else:
        metrics = vivado_session.query_contest_clock(contest_clock)
        critical_paths = vivado_session.query_contest_critical_paths(
            contest_clock,
            path_count,
        )
    critical_paths = tuple(critical_paths)
    fast_gate = vivado_session.run_fast_gate()
    worker_features = rw_worker.get_feature_snapshot(
        checkpoint_identity,
        feature_extraction,
        critical_paths,
    ).result
    feature_snapshot = build_feature_snapshot(
        benchmark_id=benchmark_id,
        contest=metrics,
        fast_gate=fast_gate,
        worker_features=worker_features,
        feature_extraction=feature_extraction,
        thresholds=thresholds,
    )
    return CurrentMeasurement(
        checkpoint_identity=checkpoint_identity,
        benchmark_id=benchmark_id,
        contest_clock=contest_clock,
        metrics=metrics,
        critical_paths=critical_paths,
        fast_gate=fast_gate,
        feature_snapshot=feature_snapshot,
        worker_features=worker_features,
    )
