from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from fpl26_agent.config import FeatureExtractionConfig, PolicyThresholds
from fpl26_agent.diagnostics.policy import RunDiagnosticsPolicy
from fpl26_agent.feature_extraction_limits import validate_feature_extraction_limit
from fpl26_agent.features.core.cache import FeatureStageCache
from fpl26_agent.features.core.design_state import FeatureDesignState
from fpl26_agent.features.core.provider import FeatureProvider
from fpl26_agent.features.extraction import (
    FEATURE_EVIDENCE_PRODUCER,
    FeatureEvidenceExtractionConfig,
    FeatureEvidenceExtractionResult,
)
from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.metrics.contest_clock import ContestCriticalPath
from fpl26_agent.runtime.measurement import (
    CurrentMeasurement,
    _contest_critical_paths_from_vivado_export,
    _contest_metrics_from_feature_snapshot,
    _critical_path_export_source_metadata,
)
from fpl26_agent.types import CheckpointIdentity


ExtractionFunction = Callable[..., FeatureEvidenceExtractionResult]


@dataclass
class MeasurementProvider:
    """Measurement provider facade over FeatureProvider."""

    vivado_session: Any
    rw_worker: Any
    checkpoint_identity: CheckpointIdentity
    benchmark_id: str
    contest_clock: str
    feature_extraction: FeatureExtractionConfig
    thresholds: PolicyThresholds
    critical_path_count: int | None = None
    vivado_congestion_report_path: Path | None = None
    feature_evidence_config: FeatureEvidenceExtractionConfig | None = None
    feature_cache: FeatureStageCache | None = None
    lifecycle: Any | None = None
    design_state: FeatureDesignState | None = None
    feature_provider: FeatureProvider | None = None
    extraction_fn: ExtractionFunction | None = None
    diagnostics_policy: RunDiagnosticsPolicy | None = None

    def __post_init__(self) -> None:
        if self.diagnostics_policy is None:
            self.diagnostics_policy = RunDiagnosticsPolicy.production()
        self._resolved_feature_config = _resolve_feature_evidence_config(
            feature_extraction=self.feature_extraction,
            thresholds=self.thresholds,
            critical_path_count=self.critical_path_count,
            feature_evidence_config=self.feature_evidence_config,
        )

    def get_current_measurement(
        self,
        *,
        previous_attempts: Sequence[Mapping[str, Any]] = (),
    ) -> CurrentMeasurement:
        feature_provider = self.get_feature_provider()
        feature_provider.set_attempt_overlay(previous_attempts)
        feature_result = feature_provider.get_full_production_result()
        metrics = _contest_metrics_from_feature_snapshot(
            feature_result.feature_snapshot,
            contest_clock=self.contest_clock,
        )
        critical_paths = _contest_critical_paths_from_vivado_export(
            feature_result.vivado_critical_path_export,
            branch_extraction_report=getattr(
                feature_result,
                "path_group_branch_extraction_report",
                None,
            ),
        )
        fast_gate = self.vivado_session.run_fast_gate()
        worker_features = _worker_features(
            feature_result,
            critical_path_count=len(critical_paths),
            diagnostics_policy=self.diagnostics_policy,
        )
        return CurrentMeasurement(
            checkpoint_identity=self.checkpoint_identity,
            benchmark_id=self.benchmark_id,
            contest_clock=self.contest_clock,
            metrics=metrics,
            critical_paths=critical_paths,
            fast_gate=fast_gate,
            feature_snapshot=feature_result.feature_snapshot,
            worker_features=worker_features,
            feature_extraction_result=feature_result,
        )

    def get_contest_metrics(self) -> ContestClockMetrics:
        return _contest_metrics_from_feature_snapshot(
            self.get_feature_provider().get_feature_snapshot(),
            contest_clock=self.contest_clock,
        )

    def get_critical_paths(self) -> tuple[ContestCriticalPath, ...]:
        feature_result = self.get_feature_provider().get_full_production_result()
        return _contest_critical_paths_from_vivado_export(
            feature_result.vivado_critical_path_export,
            branch_extraction_report=getattr(
                feature_result,
                "path_group_branch_extraction_report",
                None,
            ),
        )

    def get_feature_provider(self) -> FeatureProvider:
        if self.feature_provider is None:
            self.feature_provider = FeatureProvider(
                benchmark_id=self.benchmark_id,
                iteration=0,
                target_clock=self.contest_clock,
                checkpoint_identity=self.checkpoint_identity,
                vivado_session=self.vivado_session,
                rw_worker=self.rw_worker,
                config=self._resolved_feature_config,
                previous_attempts=(),
                vivado_congestion_report_path=self.vivado_congestion_report_path,
                extraction_fn=self.extraction_fn,
                cache=self.feature_cache,
                lifecycle=self.lifecycle,
                design_state=self.design_state,
                diagnostics_policy=self.diagnostics_policy,
            )
        return self.feature_provider

    def record_attempt_overlay(self, previous_attempt_record: Mapping[str, Any]) -> None:
        self.get_feature_provider().record_attempt_overlay(previous_attempt_record)

    def refresh_design_state(self) -> None:
        self.get_feature_provider().refresh_design_state()


def _resolve_feature_evidence_config(
    *,
    feature_extraction: FeatureExtractionConfig,
    thresholds: PolicyThresholds,
    critical_path_count: int | None,
    feature_evidence_config: FeatureEvidenceExtractionConfig | None,
) -> FeatureEvidenceExtractionConfig:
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
    if feature_evidence_config is None:
        return FeatureEvidenceExtractionConfig.from_runtime_config(
            feature_extraction=feature_extraction,
            thresholds=thresholds,
            critical_path_count=path_count,
        )
    configured_runtime_count = feature_evidence_config.runtime_critical_path_count
    if configured_runtime_count is None:
        return replace(
            feature_evidence_config,
            runtime_critical_path_count=path_count,
        )
    if configured_runtime_count != path_count:
        raise ValueError(
            "feature_evidence_config.runtime_critical_path_count "
            f"{configured_runtime_count} does not match requested runtime "
            f"critical_path_count {path_count}"
        )
    return feature_evidence_config


def _worker_features(
    feature_result: Any,
    *,
    critical_path_count: int,
    diagnostics_policy: RunDiagnosticsPolicy,
) -> dict[str, Any]:
    worker_features = {
        "producer": FEATURE_EVIDENCE_PRODUCER,
        "source_of_truth": "evidence_first_feature_extraction",
        "legacy_flat_feature_source": False,
        "legacy_contest_critical_path_query_run": False,
        "metrics_source": "global_context.baseline_timing",
        "critical_paths_source": "vivado_critical_path_export",
        "critical_path_compatibility": _critical_path_export_source_metadata(
            feature_result.vivado_critical_path_export,
            derived_path_count=critical_path_count,
        ),
        "artifact_names": sorted(feature_result.artifacts.keys()),
    }
    if diagnostics_policy.feature.include_operation_timeline:
        worker_features["operation_log"] = [
            dict(entry) for entry in feature_result.operation_log
        ]
    else:
        worker_features["operation_log_summary"] = {
            "omitted_by_diagnostics_policy": True,
            "operation_count": len(tuple(feature_result.operation_log)),
        }
    return worker_features
