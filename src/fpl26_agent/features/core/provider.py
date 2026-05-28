from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fpl26_agent.features.views.global_view import build_global_feature_view
from fpl26_agent.features.views.group_view import build_group_feature_view
from fpl26_agent.features.views.overlap_view import (
    build_overlap_summary_view,
    build_pair_overlap_view,
)
from fpl26_agent.features.views.path_group_index_view import (
    build_most_critical_path_group_view,
    build_path_group_index_view,
)
from fpl26_agent.features.views.planning_view import (
    FeatureViewRequest,
    FeatureViewResponse,
    build_planning_context_view,
)
from fpl26_agent.features.views.runtime_scope_view import build_runtime_scope_view

if TYPE_CHECKING:
    from fpl26_agent.features.extraction import (
        EvidenceFeatureSnapshot,
        FeatureEvidenceExtractionConfig,
        FeatureEvidenceExtractionResult,
    )
    from fpl26_agent.runtime.checkpoint import CheckpointIdentity


ExtractionFunction = Callable[..., "FeatureEvidenceExtractionResult"]


@dataclass
class FeatureProvider:
    """Lazy compatibility facade over the current production extraction pipeline."""

    benchmark_id: str
    iteration: int
    target_clock: str
    checkpoint_identity: "CheckpointIdentity | Mapping[str, Any]"
    vivado_session: Any
    rw_worker: Any
    config: "FeatureEvidenceExtractionConfig | Mapping[str, Any] | None" = None
    previous_attempts: Sequence[Mapping[str, Any]] = ()
    vivado_congestion_report_path: str | Path | None = None
    timeline: Any | None = None
    extraction_fn: ExtractionFunction | None = field(default=None, repr=False)
    _result: "FeatureEvidenceExtractionResult | None" = field(
        default=None,
        init=False,
        repr=False,
    )

    def get_full_production_result(self) -> "FeatureEvidenceExtractionResult":
        if self._result is None:
            extraction_fn = self.extraction_fn
            if extraction_fn is None:
                from fpl26_agent.features.extraction import extract_feature_evidence

                extraction_fn = extract_feature_evidence
            self._result = extraction_fn(
                benchmark_id=self.benchmark_id,
                iteration=self.iteration,
                target_clock=self.target_clock,
                checkpoint_identity=self.checkpoint_identity,
                vivado_session=self.vivado_session,
                rw_worker=self.rw_worker,
                config=self.config,
                previous_attempts=self.previous_attempts,
                vivado_congestion_report_path=self.vivado_congestion_report_path,
                timeline=self.timeline,
            )
        return self._result

    def get_full_production_bundle(self) -> Any:
        return self.get_full_production_result()

    def get_feature_snapshot(self) -> "EvidenceFeatureSnapshot":
        return self.get_full_production_result().feature_snapshot

    def get_artifacts(self) -> Mapping[str, Any]:
        return self.get_full_production_result().artifacts

    def get_seed_pool(self) -> Any:
        return self.get_full_production_result().path_group_seed_pool_export

    def get_path_groups(self) -> Any:
        return self.get_full_production_result().path_group_clustering

    def get_global_features(self) -> Mapping[str, Any]:
        return build_global_feature_view(self.get_feature_snapshot())

    def get_group_index(self) -> Mapping[str, Any]:
        return build_path_group_index_view(self.get_feature_snapshot())

    def get_group_features(self, group_id: str) -> Mapping[str, Any]:
        return build_group_feature_view(self.get_feature_snapshot(), group_id)

    def get_most_critical_group_features(self) -> Mapping[str, Any] | None:
        most_critical = build_most_critical_path_group_view(self.get_feature_snapshot())
        group = most_critical.get("group")
        if group is None:
            return None
        group_id = group.get("candidate_group_id")
        if not isinstance(group_id, str) or not group_id:
            return None
        return self.get_group_features(group_id)

    def get_overlap_features(
        self,
        left_group_id: str,
        right_group_id: str,
    ) -> Mapping[str, Any]:
        return build_pair_overlap_view(
            self.get_feature_snapshot(),
            left_group_id,
            right_group_id,
        )

    def get_overlap_summary(self) -> Mapping[str, Any]:
        return build_overlap_summary_view(self.get_feature_snapshot())

    def get_runtime_scope(self, group_ids: Sequence[str]) -> Mapping[str, Any]:
        result = self.get_full_production_result()
        return build_runtime_scope_view(
            result.feature_snapshot,
            result.path_group_generated_tcl,
            result.path_group_tcl_resolution,
            group_ids,
        )

    def get_planning_context(
        self,
        request: FeatureViewRequest,
    ) -> FeatureViewResponse:
        return build_planning_context_view(self, request)

