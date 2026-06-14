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
from fpl26_agent.features.views.common import FeatureViewProjectionError
from fpl26_agent.features.views.group_view import (
    GROUP_FEATURE_VIEW_SCHEMA_VERSION,
    build_group_feature_view,
)
from fpl26_agent.features.views.overlap_view import (
    OVERLAP_SUMMARY_WITH_GROUP_CONTEXT_VIEW_SCHEMA_VERSION,
    PAIR_OVERLAP_VIEW_SCHEMA_VERSION,
    build_overlap_summary_with_group_context_view,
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
from fpl26_agent.features.rapidwright_mapping import (
    RAPIDWRIGHT_DESIGN_SIZE_FEATURES_SCHEMA,
    RAPIDWRIGHT_ROUTE_PRESSURE_FEATURES_SCHEMA,
    RW_MAX_ROUTE_PRESSURE_REGIONS_DEFAULT,
    RW_ROUTE_PRESSURE_WINDOW_HEIGHT_TILES_DEFAULT,
    RW_ROUTE_PRESSURE_WINDOW_WIDTH_TILES_DEFAULT,
)
from fpl26_agent.features.vivado_hold_risk import (
    GROUP_HOLD_RISK_SCHEMA_VERSION,
    GroupHoldRiskError,
    GroupHoldRiskPredicate,
    GroupHoldRiskResult,
    query_group_hold_risk,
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
FULL_PRODUCTION_RESULT_SCHEMA_VERSION = "feature_evidence_extraction_result_v2"
GROUP_HOLD_RISK_STAGE = "group_hold_risk"


class FeatureProviderCacheError(RuntimeError):
    """Raised when provider cache use would bypass lifecycle-safe design state."""


@dataclass
class FeatureProvider:
    """Lazy provider over the current production extraction pipeline."""

    benchmark_id: str
    iteration: int
    target_clock: str
    checkpoint_identity: "CheckpointIdentity | Mapping[str, Any]"
    vivado_session: Any
    rw_worker: Any
    config: "FeatureEvidenceExtractionConfig | Mapping[str, Any] | None" = None
    previous_attempts: Sequence[Mapping[str, Any]] = ()
    timeline: Any | None = None
    seed_pool_strategy_state: Any | None = None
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
        return self._get_clean_design_result()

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
                        "seed_pool_strategy": _seed_pool_strategy_cache_payload(
                            self.seed_pool_strategy_state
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
        result = self.get_full_production_result()
        snapshot = self.get_feature_snapshot_with_all_group_hold_slack()
        artifacts = _artifacts_with_final_feature_snapshot(
            result.artifacts,
            feature_snapshot=snapshot,
        )
        if is_dataclass(result) and not isinstance(result, type):
            return replace(result, feature_snapshot=snapshot, artifacts=artifacts)
        if isinstance(result, SimpleNamespace):
            values = vars(result).copy()
            values["feature_snapshot"] = snapshot
            values["artifacts"] = artifacts
            return SimpleNamespace(**values)
        raise TypeError("feature result must be a dataclass instance or SimpleNamespace")

    def get_feature_snapshot(self) -> "EvidenceFeatureSnapshot":
        return self.get_full_production_result().feature_snapshot

    def get_feature_snapshot_with_all_group_hold_slack(
        self,
    ) -> "EvidenceFeatureSnapshot":
        result = self.get_full_production_result()
        snapshot = result.feature_snapshot
        for group_id in _candidate_group_ids(
            snapshot.candidate_path_group_snapshot
        ):
            hold_risk = self._ensure_group_hold_risk(result, group_id)
            snapshot = _snapshot_with_group_hold_slack(
                snapshot,
                group_id=group_id,
                hold_slack_min_ns=hold_risk.hold_slack_min_ns,
            )
        return snapshot

    def get_artifacts(self) -> Mapping[str, Any]:
        return self.get_full_production_result().artifacts

    def get_seed_pool(self) -> Any:
        return self.get_full_production_result().path_group_seed_pool_export

    def get_path_groups(self) -> Any:
        return self.get_full_production_result().path_group_clustering

    def get_global_features(self) -> Mapping[str, Any]:
        result = self._get_clean_design_result()
        try:
            design_size = self._get_design_size_features()
        except Exception:
            design_size = None
        return self._cached_view(
            stage="global_features",
            schema_version=LLM_GLOBAL_CONTEXT_SCHEMA_VERSION,
            config={},
            dependency_values=(result.feature_snapshot.global_context,),
            compute=lambda: build_global_feature_view(
                result.feature_snapshot,
                design_size=design_size,
            ),
        )

    def _get_design_size_features(self) -> Mapping[str, Any]:
        checkpoint = _coerce_checkpoint_identity(self.checkpoint_identity)

        def compute() -> Mapping[str, Any]:
            response = self.rw_worker.compute_design_size_features(
                checkpoint=checkpoint,
            )
            return dict(response.result)

        return self._cached_view(
            stage="design_size_features",
            schema_version=RAPIDWRIGHT_DESIGN_SIZE_FEATURES_SCHEMA,
            config={},
            dependency_values=(checkpoint.to_dict(),),
            compute=compute,
        )

    def get_route_pressure_features(
        self,
        *,
        group_id: str,
        expansion_tiles: int = 3,
        window_size_tiles: tuple[int, int] | None = None,
        max_regions: int | None = None,
    ) -> Mapping[str, Any]:
        width, height, region_limit = _route_pressure_request_limits(
            self.config,
            window_size_tiles=window_size_tiles,
            max_regions=max_regions,
        )
        checkpoint = _coerce_checkpoint_identity(self.checkpoint_identity)
        scope = self._route_pressure_scope_for_group(
            group_id,
            expansion_tiles=expansion_tiles,
        )

        def compute() -> Mapping[str, Any]:
            response = self.rw_worker.compute_route_pressure_features(
                checkpoint=checkpoint,
                rw_route_pressure_window_width_tiles=width,
                rw_route_pressure_window_height_tiles=height,
                rw_max_route_pressure_regions=region_limit,
                scope=scope,
            )
            return _planner_route_utilization_payload(response.result)

        return self._cached_view(
            stage="route_pressure_features",
            schema_version=RAPIDWRIGHT_ROUTE_PRESSURE_FEATURES_SCHEMA,
            config={
                "mode": "path_group_region",
                "group_id": group_id,
                "scope": scope,
                "expansion_tiles": expansion_tiles,
                "window_size_tiles": (width, height),
                "max_regions": region_limit,
            },
            dependency_values=(checkpoint.to_dict(),),
            compute=compute,
        )

    def _route_pressure_scope_for_group(
        self,
        group_id: str,
        *,
        expansion_tiles: int,
    ) -> Mapping[str, Any]:
        if not isinstance(group_id, str) or not group_id.strip():
            raise ValueError("group_id must be a non-empty string")
        group_id = group_id.strip()
        if not isinstance(expansion_tiles, int) or isinstance(expansion_tiles, bool):
            raise ValueError("expansion_tiles must be an integer")
        if expansion_tiles < 0:
            raise ValueError("expansion_tiles must be non-negative")
        result = self.get_full_production_result()
        snapshot = result.feature_snapshot.candidate_path_group_snapshot
        group = _candidate_group_by_id(snapshot, group_id)
        geometry = group.get("geometry")
        if not isinstance(geometry, Mapping):
            raise ValueError(f"{group_id}.geometry missing")
        bbox = _bbox_tiles(geometry.get("cell_bbox_tiles"), f"{group_id}.geometry.cell_bbox_tiles")
        return {
            "mode": "path_group_region",
            "group_id": group_id,
            "bbox_tiles": bbox,
            "expansion_tiles": int(expansion_tiles),
        }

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
        hold_risk = self._ensure_group_hold_risk(result, group_id)
        snapshot = _snapshot_with_group_hold_slack(
            result.feature_snapshot,
            group_id=group_id,
            hold_slack_min_ns=hold_risk.hold_slack_min_ns,
        )
        return self._cached_view(
            stage="group_features",
            schema_version=GROUP_FEATURE_VIEW_SCHEMA_VERSION,
            config={"group_id": group_id},
            dependency_values=(snapshot.candidate_path_group_snapshot,),
            compute=lambda: build_group_feature_view(snapshot, group_id),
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
            schema_version=(
                f"{MOST_CRITICAL_PATH_GROUP_VIEW_SCHEMA_VERSION}"
                f"+{GROUP_FEATURE_VIEW_SCHEMA_VERSION}"
            ),
            config={},
            dependency_values=(result.feature_snapshot.candidate_path_group_snapshot,),
            compute=compute,
        )

    def _ensure_group_hold_risk(
        self,
        result: "FeatureEvidenceExtractionResult",
        group_id: str,
    ) -> GroupHoldRiskResult:
        predicate = _group_hold_risk_predicate(
            result,
            group_id=group_id,
            target_clock=self.target_clock,
        )

        def compute() -> GroupHoldRiskResult:
            return self._query_group_hold_risk(predicate)

        if not self._design_cache_enabled():
            return compute()
        key = self._stage_key(
            stage=GROUP_HOLD_RISK_STAGE,
            schema_version=GROUP_HOLD_RISK_SCHEMA_VERSION,
            config={
                "candidate_group_id": predicate.candidate_group_id,
                "target_clock": predicate.target_clock,
                "predicate_digest": predicate.predicate_digest(),
            },
            dependency_fingerprints=(
                stable_fingerprint(getattr(result, "timing_truth_snapshot", None)),
            ),
        )
        assert self.cache is not None
        hold_risk, access = self.cache.get_or_compute(key, compute)
        self._cache_accesses.append(access)
        if not isinstance(hold_risk, GroupHoldRiskResult):
            raise FeatureProviderCacheError("cached group hold-risk value is malformed")
        return hold_risk

    def _query_group_hold_risk(
        self,
        predicate: GroupHoldRiskPredicate,
    ) -> GroupHoldRiskResult:
        def query() -> GroupHoldRiskResult:
            return query_group_hold_risk(
                self.vivado_session,
                predicate,
                queried_at_iteration=self.iteration,
            )

        timeline = self.timeline
        timed = getattr(timeline, "timed", None)
        if callable(timed):
            return timed(
                "vivado.group_hold_risk",
                query,
                details={
                    "candidate_group_id": predicate.candidate_group_id,
                    "generated_vivado_path_group_name": (
                        predicate.generated_vivado_path_group_name
                    ),
                    "query_mode": "finalized_generated_group_predicate",
                    "query_shape": (
                        "get_timing_paths -hold -from <from_set> "
                        + (
                            "-through <emit_through> "
                            if predicate.emit_through is not None
                            else ""
                        )
                        + "-to <to_set> -max_paths 1 -nworst 1 "
                        "-sort_by slack -no_report_unconstrained"
                    ),
                    "predicate_digest": predicate.predicate_digest(),
                },
            )
        try:
            return query()
        except GroupHoldRiskError:
            raise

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

    def get_overlap_summary_with_group_context(self) -> Mapping[str, Any]:
        result = self.get_full_production_result()
        return self._cached_view(
            stage="overlap_summary_with_group_context",
            schema_version=OVERLAP_SUMMARY_WITH_GROUP_CONTEXT_VIEW_SCHEMA_VERSION,
            config={},
            dependency_values=(result.feature_snapshot.candidate_path_group_snapshot,),
            compute=lambda: build_overlap_summary_with_group_context_view(
                result.feature_snapshot
            ),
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
                result.path_group_generated_commands,
            ),
            compute=lambda: build_runtime_scope_view(
                result.feature_snapshot,
                result.path_group_generated_commands,
                group_id_tuple,
            ),
        )

    def get_load_split_opportunities(
        self,
        *,
        group_ids: Sequence[str],
        families: Sequence[str],
        max_candidates_per_group: int,
        max_paths_per_group: int,
        slack_window_ns: float,
        high_fanout_min: int,
        lut_spread_min_fanout: int,
        lut_spread_max_fanout: int,
        lut_spread_min_tiles: int,
        critical_ff_min_fanout: int,
        max_split_factor: int,
        lut_max_split_factor: int,
        critical_ff_max_split_factor: int,
        allow_control_nets: bool,
    ) -> Mapping[str, Any]:
        return self.rw_worker.load_split_opportunities(
            feature_snapshot=self._feature_snapshot_dict(),
            group_ids=group_ids,
            families=families,
            max_candidates_per_group=max_candidates_per_group,
            max_paths_per_group=max_paths_per_group,
            slack_window_ns=slack_window_ns,
            high_fanout_min=high_fanout_min,
            lut_spread_min_fanout=lut_spread_min_fanout,
            lut_spread_max_fanout=lut_spread_max_fanout,
            lut_spread_min_tiles=lut_spread_min_tiles,
            critical_ff_min_fanout=critical_ff_min_fanout,
            max_split_factor=max_split_factor,
            lut_max_split_factor=lut_max_split_factor,
            critical_ff_max_split_factor=critical_ff_max_split_factor,
            allow_control_nets=allow_control_nets,
        ).result

    def get_detour_move_opportunities(
        self,
        *,
        group_ids: Sequence[str],
        max_paths_per_group: int,
        min_detour_ratio: float,
        max_candidates_per_group: int,
        max_impacted_nets_per_cell: int,
        max_total_impacted_nets: int,
        max_net_loads: int,
    ) -> Mapping[str, Any]:
        return self.rw_worker.detour_move_opportunities(
            feature_snapshot=self._feature_snapshot_dict(),
            group_ids=group_ids,
            max_paths_per_group=max_paths_per_group,
            min_detour_ratio=min_detour_ratio,
            max_candidates=max_candidates_per_group,
            max_impacted_nets_per_cell=max_impacted_nets_per_cell,
            max_total_impacted_nets=max_total_impacted_nets,
            max_net_loads=max_net_loads,
        ).result

    def get_hardblock_lut_ff_clone_opportunities(
        self,
        *,
        group_ids: Sequence[str],
        families: Sequence[str],
        max_paths_per_group: int,
        max_candidates_per_group: int,
        min_fanout: int,
        max_fanout: int,
        slack_window_ns: float,
        allow_control_nets: bool,
    ) -> Mapping[str, Any]:
        return self.rw_worker.hardblock_lut_ff_clone_opportunities(
            feature_snapshot=self._feature_snapshot_dict(),
            group_ids=group_ids,
            families=families,
            max_paths_per_group=max_paths_per_group,
            max_candidates_per_group=max_candidates_per_group,
            min_fanout=min_fanout,
            max_fanout=max_fanout,
            slack_window_ns=slack_window_ns,
            allow_control_nets=allow_control_nets,
        ).result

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
            timeline=self.timeline,
            seed_pool_strategy_state=self.seed_pool_strategy_state,
            diagnostics_policy=self.diagnostics_policy,
        )

    def _feature_snapshot_dict(self) -> Mapping[str, Any]:
        feature_snapshot = self.get_feature_snapshot()
        to_dict = getattr(feature_snapshot, "to_dict", None)
        if not callable(to_dict):
            raise FeatureViewProjectionError("feature snapshot cannot be serialized")
        payload = to_dict()
        if not isinstance(payload, Mapping):
            raise FeatureViewProjectionError("feature snapshot serialization is not a mapping")
        return payload

    def _cached_view(
        self,
        *,
        stage: str,
        schema_version: str,
        config: Mapping[str, Any],
        dependency_values: Sequence[Any],
        compute: Callable[[], Any],
    ) -> Any:
        if not self._design_cache_enabled():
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


def _artifacts_with_final_feature_snapshot(
    artifacts: Mapping[str, Any],
    *,
    feature_snapshot: "EvidenceFeatureSnapshot",
) -> dict[str, Any]:
    from fpl26_agent.features.llm_matrix import build_llm_feature_matrix

    final_artifacts = deepcopy(dict(artifacts))
    final_artifacts[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT] = deepcopy(
        feature_snapshot.candidate_path_group_snapshot
    )
    try:
        final_artifacts[contracts.FINAL_FEATURE_MATRIX_ARTIFACT] = (
            build_llm_feature_matrix(feature_snapshot)
        )
    except Exception as exc:
        final_artifacts[contracts.FINAL_FEATURE_MATRIX_ARTIFACT] = {
            "available": False,
            "reason": "feature_matrix_projection_failed",
            "error_type": exc.__class__.__name__,
            "message": str(exc),
        }
    final_artifacts[contracts.FINAL_FEATURE_EXTRACTION_ARTIFACT] = (
        feature_snapshot.to_dict()
    )
    return final_artifacts


def _snapshot_with_group_hold_slack(
    feature_snapshot: "EvidenceFeatureSnapshot",
    *,
    group_id: str,
    hold_slack_min_ns: float,
) -> "EvidenceFeatureSnapshot":
    candidate_snapshot = deepcopy(feature_snapshot.candidate_path_group_snapshot)
    groups = candidate_snapshot.get("candidate_path_groups")
    if not isinstance(groups, Sequence) or isinstance(groups, (str, bytes, bytearray)):
        raise ValueError("candidate_path_group_snapshot.candidate_path_groups missing")
    updated_groups: list[Any] = []
    found = False
    for group_value in groups:
        if isinstance(group_value, Mapping) and group_value.get("candidate_group_id") == group_id:
            group = deepcopy(dict(group_value))
            timing = group.get("timing")
            timing_payload = dict(timing) if isinstance(timing, Mapping) else {}
            timing_payload["hold_slack_min_ns"] = float(hold_slack_min_ns)
            group["timing"] = timing_payload
            updated_groups.append(group)
            found = True
        else:
            updated_groups.append(group_value)
    if not found:
        raise ValueError(f"unknown candidate group id {group_id!r}")
    candidate_snapshot["candidate_path_groups"] = updated_groups
    return replace(
        feature_snapshot,
        candidate_path_group_snapshot=candidate_snapshot,
    )


def _group_hold_risk_predicate(
    result: "FeatureEvidenceExtractionResult",
    *,
    group_id: str,
    target_clock: str,
) -> GroupHoldRiskPredicate:
    snapshot = result.feature_snapshot.candidate_path_group_snapshot
    group = _candidate_group_by_id(snapshot, group_id)
    group_name = _group_string(
        group,
        ("generated_vivado_path_group_name", "group_name", "candidate_group_id"),
        field="generated_vivado_path_group_name",
    )
    generated = _generated_group_by_name(result.path_group_generated_commands, group_name)

    from_set = _group_string_tuple(
        generated,
        group,
        "from_set",
    )
    to_set = _group_string_tuple(
        generated,
        group,
        "to_set",
    )
    emit_through = _group_emit_through(generated, group)
    no_through_fallback = _group_bool(generated, group, "no_through_fallback")
    group_width = _group_int(generated, group, "group_width")
    return GroupHoldRiskPredicate(
        candidate_group_id=group_id,
        generated_vivado_path_group_name=group_name,
        target_clock=target_clock,
        from_set=from_set,
        to_set=to_set,
        emit_through=emit_through,
        no_through_fallback=no_through_fallback,
        group_width=group_width,
    )


def _generated_group_by_name(value: Any, group_name: str) -> Mapping[str, Any]:
    payload = value.to_dict() if hasattr(value, "to_dict") and callable(value.to_dict) else value
    if not isinstance(payload, Mapping):
        return {}
    groups = payload.get("groups")
    if not isinstance(groups, Sequence) or isinstance(groups, (str, bytes, bytearray)):
        return {}
    for item in groups:
        if not isinstance(item, Mapping):
            continue
        if item.get("group_name") == group_name:
            return item
    return {}


def _group_string(
    group: Mapping[str, Any],
    keys: Sequence[str],
    *,
    field: str,
) -> str:
    for key in keys:
        value = group.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    raise ValueError(f"{field} must be a non-empty string")


def _group_string_tuple(
    generated: Mapping[str, Any],
    group: Mapping[str, Any],
    field: str,
) -> tuple[str, ...]:
    value = generated.get(field) if field in generated else group.get(field)
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise ValueError(f"{field} must be a list of strings")
    result: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item.strip():
            raise ValueError(f"{field}[{index}] must be a non-empty string")
        result.append(item.strip())
    return tuple(result)


def _group_emit_through(
    generated: Mapping[str, Any],
    group: Mapping[str, Any],
) -> dict[str, str] | None:
    value = generated.get("emit_through") if "emit_through" in generated else group.get("emit_through")
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise ValueError("emit_through must be an object or null")
    object_kind = value.get("object_kind")
    object_name = value.get("object_name")
    if not isinstance(object_kind, str) or not object_kind.strip():
        raise ValueError("emit_through.object_kind must be a non-empty string")
    if not isinstance(object_name, str) or not object_name.strip():
        raise ValueError("emit_through.object_name must be a non-empty string")
    return {"object_kind": object_kind.strip(), "object_name": object_name.strip()}


def _group_bool(generated: Mapping[str, Any], group: Mapping[str, Any], field: str) -> bool:
    value = generated.get(field) if field in generated else group.get(field)
    if not isinstance(value, bool):
        raise ValueError(f"{field} must be boolean")
    return value


def _group_int(generated: Mapping[str, Any], group: Mapping[str, Any], field: str) -> int:
    value = generated.get(field) if field in generated else group.get(field)
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{field} must be an integer")
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be an integer") from exc
    if float(result) != float(value):
        raise ValueError(f"{field} must be an integer")
    return result


def _route_pressure_request_limits(
    config: Any,
    *,
    window_size_tiles: tuple[int, int] | None,
    max_regions: int | None,
) -> tuple[int, int, int]:
    if window_size_tiles is not None:
        width, height = window_size_tiles
    else:
        width = _config_int(
            config,
            "rw_route_pressure_window_width_tiles",
            default=RW_ROUTE_PRESSURE_WINDOW_WIDTH_TILES_DEFAULT,
        )
        height = _config_int(
            config,
            "rw_route_pressure_window_height_tiles",
            default=RW_ROUTE_PRESSURE_WINDOW_HEIGHT_TILES_DEFAULT,
        )
    region_limit = (
        int(max_regions)
        if max_regions is not None
        else _config_int(
            config,
            "rw_max_route_pressure_regions",
            default=RW_MAX_ROUTE_PRESSURE_REGIONS_DEFAULT,
        )
    )
    if width < 1 or height < 1 or region_limit < 1:
        raise ValueError("route pressure limits must be positive")
    return int(width), int(height), int(region_limit)


def _planner_route_utilization_payload(value: Any) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ValueError("route utilization worker response must be an object")
    field_names = (
        "candidate_group_id",
        "route_utilization_bbox_tiles",
        "routing_pip_utilization",
        "sliding_window_pip_utilization",
    )
    missing = [key for key in field_names if key not in value]
    if missing:
        raise ValueError(
            "route utilization worker response missing "
            + ", ".join(sorted(missing))
        )
    return {
        key: deepcopy(value[key])
        for key in field_names
    }


def _candidate_group_by_id(
    candidate_path_group_snapshot: Mapping[str, Any],
    group_id: str,
) -> Mapping[str, Any]:
    groups = candidate_path_group_snapshot.get("candidate_path_groups")
    if not isinstance(groups, Sequence) or isinstance(groups, (str, bytes, bytearray)):
        raise ValueError("candidate_path_group_snapshot.candidate_path_groups missing")
    for group in groups:
        if isinstance(group, Mapping) and group.get("candidate_group_id") == group_id:
            return group
    raise FeatureViewProjectionError(f"group_id {group_id!r} is not emitted")


def _candidate_group_ids(
    candidate_path_group_snapshot: Mapping[str, Any],
) -> tuple[str, ...]:
    groups = candidate_path_group_snapshot.get("candidate_path_groups")
    if not isinstance(groups, Sequence) or isinstance(groups, (str, bytes, bytearray)):
        raise ValueError("candidate_path_group_snapshot.candidate_path_groups missing")
    result: list[str] = []
    for index, group in enumerate(groups):
        if not isinstance(group, Mapping):
            raise ValueError(f"candidate_path_groups[{index}] must be an object")
        group_id = group.get("candidate_group_id")
        if not isinstance(group_id, str) or not group_id:
            raise ValueError(
                f"candidate_path_groups[{index}].candidate_group_id missing"
            )
        result.append(group_id)
    return tuple(result)


def _bbox_tiles(value: Any, field: str) -> dict[str, int]:
    if not isinstance(value, Mapping):
        raise ValueError(f"{field} must be an object")
    bbox: dict[str, int] = {}
    for key in ("xmin", "xmax", "ymin", "ymax"):
        item = value.get(key)
        if not isinstance(item, int) or isinstance(item, bool) or item < 0:
            raise ValueError(f"{field}.{key} must be a non-negative integer")
        bbox[key] = int(item)
    if bbox["xmax"] < bbox["xmin"] or bbox["ymax"] < bbox["ymin"]:
        raise ValueError(f"{field} bounds are inverted")
    return bbox


def _config_int(config: Any, name: str, *, default: int) -> int:
    if config is None:
        return int(default)
    value: Any
    if hasattr(config, name):
        value = getattr(config, name)
    elif isinstance(config, Mapping):
        value = config.get(name, default)
        if name in {
            "rw_route_pressure_window_width_tiles",
            "rw_route_pressure_window_height_tiles",
            "rw_max_route_pressure_regions",
        }:
            pressure = config.get("rapidwright_route_pressure")
            if isinstance(pressure, Mapping):
                if name == "rw_max_route_pressure_regions":
                    value = pressure.get("max_route_pressure_regions", value)
                else:
                    window = pressure.get("window_size_tiles")
                    if (
                        isinstance(window, Sequence)
                        and not isinstance(window, (str, bytes, bytearray))
                        and len(window) == 2
                    ):
                        value = window[
                            0
                            if name == "rw_route_pressure_window_width_tiles"
                            else 1
                        ]
    else:
        value = default
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        return int(default)
    return int(value)


def _coerce_checkpoint_identity(value: Any) -> Any:
    from fpl26_agent.types import CheckpointIdentity

    if isinstance(value, CheckpointIdentity):
        return value
    if not isinstance(value, Mapping):
        raise FeatureProviderCacheError("checkpoint_identity must be structured")
    path = value.get("path")
    byte_count = value.get("byte_count")
    sha256 = value.get("sha256")
    if not isinstance(path, (str, Path)) or not path:
        raise FeatureProviderCacheError("checkpoint_identity.path missing")
    if not isinstance(byte_count, int) or isinstance(byte_count, bool) or byte_count < 0:
        raise FeatureProviderCacheError("checkpoint_identity.byte_count invalid")
    if not isinstance(sha256, str) or not sha256:
        raise FeatureProviderCacheError("checkpoint_identity.sha256 missing")
    return CheckpointIdentity(path=Path(path), byte_count=byte_count, sha256=sha256)


def _seed_pool_strategy_cache_payload(value: Any) -> Any:
    if value is None:
        return None
    payload = getattr(value, "cache_fingerprint_payload", None)
    if callable(payload):
        return payload()
    return value
