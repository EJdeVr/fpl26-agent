from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from fpl26_agent.config import FeatureExtractionConfig, PolicyThresholds
from fpl26_agent.feature_extraction_limits import validate_feature_extraction_limit
from fpl26_agent.features.extraction import (
    FEATURE_EVIDENCE_PRODUCER,
    EvidenceFeatureSnapshot,
    FeatureEvidenceExtractionConfig,
    FeatureEvidenceExtractionResult,
    extract_feature_evidence,
)
from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.types import CheckpointIdentity


@dataclass(frozen=True)
class CurrentMeasurement:
    checkpoint_identity: CheckpointIdentity
    benchmark_id: str
    contest_clock: str
    metrics: ContestClockMetrics
    critical_paths: tuple[object, ...]
    fast_gate: FastGateResult
    feature_snapshot: EvidenceFeatureSnapshot
    worker_features: Mapping[str, Any]
    feature_extraction_result: FeatureEvidenceExtractionResult | None = None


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
    vivado_congestion_report_path: Path | None = None,
    feature_evidence_config: FeatureEvidenceExtractionConfig | None = None,
    previous_attempts: Sequence[Mapping[str, Any]] = (),
) -> CurrentMeasurement:
    path_count = (
        feature_extraction.critical_path_count
        if critical_path_count is None
        else critical_path_count
    )
    path_count = validate_feature_extraction_limit(
        path_count,
        "runtime_critical_path_count",
        policy_name="critical_path_count",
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
    extraction_config = (
        feature_evidence_config
        if feature_evidence_config is not None
        else FeatureEvidenceExtractionConfig.from_runtime_config(
            feature_extraction=feature_extraction,
            thresholds=thresholds,
            critical_path_count=path_count,
        )
    )
    if feature_evidence_config is not None:
        configured_runtime_count = feature_evidence_config.runtime_critical_path_count
        if configured_runtime_count is None:
            extraction_config = replace(
                feature_evidence_config,
                runtime_critical_path_count=path_count,
            )
        elif configured_runtime_count != path_count:
            raise ValueError(
                "feature_evidence_config.runtime_critical_path_count "
                f"{configured_runtime_count} does not match requested runtime "
                f"critical_path_count {path_count}"
            )
    feature_result = extract_feature_evidence(
        benchmark_id=benchmark_id,
        iteration=0,
        target_clock=contest_clock,
        checkpoint_identity=checkpoint_identity,
        vivado_session=vivado_session,
        rw_worker=rw_worker,
        config=extraction_config,
        vivado_congestion_report_path=vivado_congestion_report_path,
        previous_attempts=previous_attempts,
    )
    worker_features = {
        "producer": FEATURE_EVIDENCE_PRODUCER,
        "source_of_truth": "evidence_first_feature_extraction",
        "legacy_flat_feature_source": False,
        "artifact_names": sorted(feature_result.artifacts.keys()),
        "operation_log": [dict(entry) for entry in feature_result.operation_log],
    }
    return CurrentMeasurement(
        checkpoint_identity=checkpoint_identity,
        benchmark_id=benchmark_id,
        contest_clock=contest_clock,
        metrics=metrics,
        critical_paths=critical_paths,
        fast_gate=fast_gate,
        feature_snapshot=feature_result.feature_snapshot,
        worker_features=worker_features,
        feature_extraction_result=feature_result,
    )
