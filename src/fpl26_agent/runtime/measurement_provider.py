from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass, is_dataclass, replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fpl26_agent.config import FeatureExtractionConfig, PolicyThresholds
from fpl26_agent.feature_extraction_limits import validate_feature_extraction_limit
from fpl26_agent.features import contracts
from fpl26_agent.features.core.cache import FeatureStageCache
from fpl26_agent.features.core.design_state import FeatureDesignState
from fpl26_agent.features.core.provider import FeatureProvider
from fpl26_agent.features.extraction import (
    FEATURE_EVIDENCE_PRODUCER,
    EvidenceFeatureSnapshot,
    FeatureEvidenceExtractionConfig,
    FeatureEvidenceExtractionResult,
    final_feature_matrix_from_snapshot,
)
from fpl26_agent.features.global_context import _previous_attempts_payload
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
    """Compatibility measurement facade over FeatureProvider."""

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

    def __post_init__(self) -> None:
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
        design_result = self.get_feature_provider().get_full_production_result()
        feature_result = _overlay_previous_attempts(
            design_result,
            previous_attempts=previous_attempts,
        )
        metrics = _contest_metrics_from_feature_snapshot(
            feature_result.feature_snapshot,
            contest_clock=self.contest_clock,
        )
        critical_paths = _contest_critical_paths_from_vivado_export(
            feature_result.vivado_critical_path_export,
        )
        fast_gate = self.vivado_session.run_fast_gate()
        worker_features = _worker_features(
            feature_result,
            critical_path_count=len(critical_paths),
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
            )
        return self.feature_provider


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


def _overlay_previous_attempts(
    feature_result: Any,
    *,
    previous_attempts: Sequence[Mapping[str, Any]],
) -> Any:
    if not previous_attempts:
        return feature_result
    overlay_snapshot = _snapshot_with_previous_attempts(
        feature_result.feature_snapshot,
        previous_attempts=previous_attempts,
    )
    overlay_artifacts = _artifacts_with_overlay(
        feature_result.artifacts,
        overlay_snapshot=overlay_snapshot,
    )
    if is_dataclass(feature_result) and not isinstance(feature_result, type):
        return replace(
            feature_result,
            feature_snapshot=overlay_snapshot,
            artifacts=overlay_artifacts,
        )
    if isinstance(feature_result, SimpleNamespace):
        values = vars(feature_result).copy()
        values["feature_snapshot"] = overlay_snapshot
        values["artifacts"] = overlay_artifacts
        return SimpleNamespace(**values)
    raise TypeError("feature_result must be a dataclass instance or SimpleNamespace")


def _snapshot_with_previous_attempts(
    feature_snapshot: EvidenceFeatureSnapshot,
    *,
    previous_attempts: Sequence[Mapping[str, Any]],
) -> EvidenceFeatureSnapshot:
    global_context = deepcopy(feature_snapshot.global_context)
    global_context["previous_attempts"] = _previous_attempts_payload(previous_attempts)
    return replace(feature_snapshot, global_context=global_context)


def _artifacts_with_overlay(
    artifacts: Mapping[str, Any],
    *,
    overlay_snapshot: EvidenceFeatureSnapshot,
) -> dict[str, Any]:
    overlay_artifacts = deepcopy(dict(artifacts))
    overlay_artifacts[contracts.GLOBAL_CONTEXT_ARTIFACT] = deepcopy(
        overlay_snapshot.global_context
    )
    overlay_artifacts[contracts.FINAL_FEATURE_MATRIX_ARTIFACT] = (
        final_feature_matrix_from_snapshot(overlay_snapshot)
    )
    overlay_artifacts[contracts.FINAL_FEATURE_EXTRACTION_ARTIFACT] = (
        overlay_snapshot.to_dict()
    )
    return overlay_artifacts


def _worker_features(
    feature_result: Any,
    *,
    critical_path_count: int,
) -> dict[str, Any]:
    return {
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
        "operation_log": [dict(entry) for entry in feature_result.operation_log],
    }
