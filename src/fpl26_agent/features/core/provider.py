from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass, field, is_dataclass, replace
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

from fpl26_agent.diagnostics.policy import RunDiagnosticsPolicy
from fpl26_agent.features import contracts
from fpl26_agent.features.core.cache import FeatureCacheAccess, FeatureStageCache
from fpl26_agent.features.core.design_state import (
    FeatureDesignState,
    FeatureStageKey,
    feature_config_fingerprint,
    schema_fingerprint,
    stable_fingerprint,
)
from fpl26_agent.features.views.global_view import (
    LLM_GLOBAL_CONTEXT_SCHEMA_VERSION,
    build_global_feature_view,
)
from fpl26_agent.features.views.group_view import (
    GROUP_FEATURE_VIEW_SCHEMA_VERSION,
    build_group_feature_view,
)
from fpl26_agent.features.views.overlap_view import (
    OVERLAP_SUMMARY_VIEW_SCHEMA_VERSION,
    PAIR_OVERLAP_VIEW_SCHEMA_VERSION,
    build_overlap_summary_view,
    build_pair_overlap_view,
)
from fpl26_agent.features.views.path_group_index_view import (
    MOST_CRITICAL_PATH_GROUP_VIEW_SCHEMA_VERSION,
    PATH_GROUP_INDEX_VIEW_SCHEMA_VERSION,
    build_most_critical_path_group_view,
    build_path_group_index_view,
)
from fpl26_agent.features.views.planning_view import (
    FeatureViewRequest,
    FeatureViewResponse,
    build_planning_context_view,
)
from fpl26_agent.features.views.runtime_scope_view import (
    RUNTIME_SCOPE_VIEW_SCHEMA_VERSION,
    build_runtime_scope_view,
)

if TYPE_CHECKING:
    from fpl26_agent.features.extraction import (
        EvidenceFeatureSnapshot,
        FeatureEvidenceExtractionConfig,
        FeatureEvidenceExtractionResult,
    )
    from fpl26_agent.runtime.checkpoint import CheckpointIdentity


ExtractionFunction = Callable[..., "FeatureEvidenceExtractionResult"]

FULL_PRODUCTION_RESULT_STAGE = "full_production_result"
FULL_PRODUCTION_RESULT_SCHEMA_VERSION = "feature_evidence_extraction_result_v1"


class FeatureProviderCacheError(RuntimeError):
    """Raised when provider cache use would bypass lifecycle-safe design state."""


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
    cache: FeatureStageCache | None = field(default=None, repr=False)
    lifecycle: Any | None = field(default=None, repr=False)
    design_state: FeatureDesignState | None = None
    diagnostics_policy: RunDiagnosticsPolicy | None = field(default=None, repr=False)
    _cache_accesses: list[FeatureCacheAccess] = field(
        default_factory=list,
        init=False,
        repr=False,
    )
    _result: "FeatureEvidenceExtractionResult | None" = field(
        default=None,
        init=False,
        repr=False,
    )

    def __post_init__(self) -> None:
        if self.diagnostics_policy is None:
            self.diagnostics_policy = RunDiagnosticsPolicy.production()

    def get_full_production_result(self) -> "FeatureEvidenceExtractionResult":
        result = self._get_clean_design_result()
        if self.previous_attempts:
            return overlay_previous_attempts(
                result,
                previous_attempts=self.previous_attempts,
            )
        return result

    def _get_clean_design_result(self) -> "FeatureEvidenceExtractionResult":
        if self._result is None:
            if self._design_cache_enabled():
                key = self._stage_key(
                    stage=FULL_PRODUCTION_RESULT_STAGE,
                    schema_version=FULL_PRODUCTION_RESULT_SCHEMA_VERSION,
                    config={
                        "benchmark_id": self.benchmark_id,
                        "iteration": self.iteration,
                        "config": self.config,
                        "vivado_congestion_report_path": (
                            None
                            if self.vivado_congestion_report_path is None
                            else str(self.vivado_congestion_report_path)
                        ),
                    },
                )
                assert self.cache is not None
                self._result, access = self.cache.get_or_compute(
                    key,
                    self._compute_full_production_result,
                )
                self._cache_accesses.append(access)
            else:
                self._result = self._compute_full_production_result()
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
        result = self.get_full_production_result()
        return self._cached_view(
            stage="global_features",
            schema_version=LLM_GLOBAL_CONTEXT_SCHEMA_VERSION,
            config={},
            dependency_values=(result.feature_snapshot.global_context,),
            compute=lambda: build_global_feature_view(result.feature_snapshot),
        )

    def get_group_index(self) -> Mapping[str, Any]:
        result = self.get_full_production_result()
        return self._cached_view(
            stage="group_index",
            schema_version=PATH_GROUP_INDEX_VIEW_SCHEMA_VERSION,
            config={},
            dependency_values=(result.feature_snapshot.candidate_path_group_snapshot,),
            compute=lambda: build_path_group_index_view(result.feature_snapshot),
        )

    def get_group_features(self, group_id: str) -> Mapping[str, Any]:
        result = self.get_full_production_result()
        return self._cached_view(
            stage="group_features",
            schema_version=GROUP_FEATURE_VIEW_SCHEMA_VERSION,
            config={"group_id": group_id},
            dependency_values=(result.feature_snapshot.candidate_path_group_snapshot,),
            compute=lambda: build_group_feature_view(result.feature_snapshot, group_id),
        )

    def get_most_critical_group_features(self) -> Mapping[str, Any] | None:
        result = self.get_full_production_result()

        def compute() -> Mapping[str, Any] | None:
            most_critical = build_most_critical_path_group_view(result.feature_snapshot)
            group = most_critical.get("group")
            if group is None:
                return None
            group_id = group.get("candidate_group_id")
            if not isinstance(group_id, str) or not group_id:
                return None
            return self.get_group_features(group_id)

        return self._cached_view(
            stage="most_critical_group_features",
            schema_version=MOST_CRITICAL_PATH_GROUP_VIEW_SCHEMA_VERSION,
            config={},
            dependency_values=(result.feature_snapshot.candidate_path_group_snapshot,),
            compute=compute,
        )

    def get_overlap_features(
        self,
        left_group_id: str,
        right_group_id: str,
    ) -> Mapping[str, Any]:
        result = self.get_full_production_result()
        return self._cached_view(
            stage="overlap_pair",
            schema_version=PAIR_OVERLAP_VIEW_SCHEMA_VERSION,
            config={
                "left_group_id": left_group_id,
                "right_group_id": right_group_id,
            },
            dependency_values=(result.feature_snapshot.candidate_path_group_snapshot,),
            compute=lambda: build_pair_overlap_view(
                result.feature_snapshot,
                left_group_id,
                right_group_id,
            ),
        )

    def get_overlap_summary(self) -> Mapping[str, Any]:
        result = self.get_full_production_result()
        return self._cached_view(
            stage="overlap_summary",
            schema_version=OVERLAP_SUMMARY_VIEW_SCHEMA_VERSION,
            config={},
            dependency_values=(result.feature_snapshot.candidate_path_group_snapshot,),
            compute=lambda: build_overlap_summary_view(result.feature_snapshot),
        )

    def get_runtime_scope(self, group_ids: Sequence[str]) -> Mapping[str, Any]:
        result = self.get_full_production_result()
        group_id_tuple = tuple(group_ids)
        return self._cached_view(
            stage="runtime_scope",
            schema_version=RUNTIME_SCOPE_VIEW_SCHEMA_VERSION,
            config={"group_ids": group_id_tuple},
            dependency_values=(
                result.feature_snapshot.candidate_path_group_snapshot,
                result.path_group_generated_tcl,
                result.path_group_tcl_resolution,
            ),
            compute=lambda: build_runtime_scope_view(
                result.feature_snapshot,
                result.path_group_generated_tcl,
                result.path_group_tcl_resolution,
                group_id_tuple,
            ),
        )

    def get_planning_context(
        self,
        request: FeatureViewRequest,
    ) -> FeatureViewResponse:
        response = build_planning_context_view(self, request)
        if not self.previous_attempts:
            return response
        return replace(
            response,
            previous_attempts=tuple(dict(attempt) for attempt in self.previous_attempts),
        )

    def record_attempt_overlay(self, previous_attempt_record: Mapping[str, Any]) -> None:
        self.previous_attempts = (
            *tuple(dict(attempt) for attempt in self.previous_attempts),
            dict(previous_attempt_record),
        )

    def set_attempt_overlay(
        self,
        previous_attempts: Sequence[Mapping[str, Any]],
    ) -> None:
        self.previous_attempts = tuple(dict(attempt) for attempt in previous_attempts)

    def refresh_design_state(self) -> None:
        if self.lifecycle is not None:
            self.design_state = FeatureDesignState.from_lifecycle(
                lifecycle=self.lifecycle,
                target_clock=self.target_clock,
            )
        self.previous_attempts = ()
        self._result = None

    def get_cache_accesses(self) -> tuple[FeatureCacheAccess, ...]:
        return tuple(self._cache_accesses)

    def _compute_full_production_result(self) -> "FeatureEvidenceExtractionResult":
        extraction_fn = self.extraction_fn
        if extraction_fn is None:
            from fpl26_agent.features.extraction import extract_feature_evidence

            extraction_fn = extract_feature_evidence
        return extraction_fn(
            benchmark_id=self.benchmark_id,
            iteration=self.iteration,
            target_clock=self.target_clock,
            checkpoint_identity=self.checkpoint_identity,
            vivado_session=self.vivado_session,
            rw_worker=self.rw_worker,
            config=self.config,
            previous_attempts=(),
            vivado_congestion_report_path=self.vivado_congestion_report_path,
            timeline=self.timeline,
            diagnostics_policy=self.diagnostics_policy,
        )

    def _cached_view(
        self,
        *,
        stage: str,
        schema_version: str,
        config: Mapping[str, Any],
        dependency_values: Sequence[Any],
        compute: Callable[[], Any],
    ) -> Any:
        if self.previous_attempts or not self._design_cache_enabled():
            return compute()
        key = self._stage_key(
            stage=stage,
            schema_version=schema_version,
            config=config,
            dependency_fingerprints=tuple(
                stable_fingerprint(value) for value in dependency_values
            ),
        )
        assert self.cache is not None
        value, access = self.cache.get_or_compute(key, compute)
        self._cache_accesses.append(access)
        return value

    def _stage_key(
        self,
        *,
        stage: str,
        schema_version: str,
        config: Mapping[str, Any],
        dependency_fingerprints: tuple[str, ...] = (),
    ) -> FeatureStageKey:
        return FeatureStageKey(
            design_state=self._require_cache_design_state(),
            stage=stage,
            config_fingerprint=feature_config_fingerprint(config),
            schema_version=schema_fingerprint(schema_version),
            dependency_fingerprints=dependency_fingerprints,
        )

    def _design_cache_enabled(self) -> bool:
        return self.cache is not None

    def _require_cache_design_state(self) -> FeatureDesignState:
        if self.design_state is not None:
            return self.design_state
        if self.lifecycle is not None:
            return FeatureDesignState.from_lifecycle(
                lifecycle=self.lifecycle,
                target_clock=self.target_clock,
            )
        raise FeatureProviderCacheError(
            "FeatureProvider cache requires lifecycle-derived or explicit design_state"
        )


def overlay_previous_attempts(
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
    feature_snapshot: "EvidenceFeatureSnapshot",
    *,
    previous_attempts: Sequence[Mapping[str, Any]],
) -> "EvidenceFeatureSnapshot":
    from fpl26_agent.features.global_context import _previous_attempts_payload

    global_context = deepcopy(feature_snapshot.global_context)
    global_context["previous_attempts"] = _previous_attempts_payload(previous_attempts)
    return replace(feature_snapshot, global_context=global_context)


def _artifacts_with_overlay(
    artifacts: Mapping[str, Any],
    *,
    overlay_snapshot: "EvidenceFeatureSnapshot",
) -> dict[str, Any]:
    from fpl26_agent.features.extraction import final_feature_matrix_from_snapshot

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
