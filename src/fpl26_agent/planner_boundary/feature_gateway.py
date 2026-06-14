from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Protocol

from fpl26_agent.features.views.common import FeatureViewProjectionError
from fpl26_agent.planner_boundary.requests import (
    GetDetourMoveOpportunities,
    GetGlobalFeatures,
    GetHardblockLutFfCloneOpportunities,
    GetLoadSplitOpportunities,
    GetMostCriticalGroupFeatures,
    GetOverlapFeatures,
    GetOverlapSummaryWithGroupContext,
    GetPathGroupFeatures,
    GetRoutePressureFeatures,
    GetRuntimeScope,
    ListPathGroups,
    PlannerBoundaryRequest,
    request_kind,
)
from fpl26_agent.planner_boundary.responses import PlannerBoundaryResponse


class FeatureProviderProtocol(Protocol):
    def get_global_features(self) -> Mapping[str, Any]: ...
    def get_route_pressure_features(
        self,
        *,
        group_id: str,
        expansion_tiles: int = 3,
        window_size_tiles: tuple[int, int] | None = None,
        max_regions: int | None = None,
    ) -> Mapping[str, Any]: ...
    def get_group_index(self) -> Mapping[str, Any]: ...
    def get_group_features(self, group_id: str) -> Mapping[str, Any]: ...
    def get_most_critical_group_features(self) -> Mapping[str, Any] | None: ...
    def get_overlap_summary_with_group_context(self) -> Mapping[str, Any]: ...
    def get_overlap_features(
        self,
        left_group_id: str,
        right_group_id: str,
    ) -> Mapping[str, Any]: ...
    def get_runtime_scope(self, group_ids: Sequence[str]) -> Mapping[str, Any]: ...
    def get_load_split_opportunities(self, **kwargs: Any) -> Mapping[str, Any]: ...
    def get_detour_move_opportunities(self, **kwargs: Any) -> Mapping[str, Any]: ...
    def get_hardblock_lut_ff_clone_opportunities(self, **kwargs: Any) -> Mapping[str, Any]: ...


_TCL_FIELDS = {
    "cleanup_group_path_commands",
    "generated_tcl_text",
    "group_path_commands",
    "raw_tcl",
    "vivado_tcl",
}


@dataclass(frozen=True)
class FeatureGateway:
    provider: FeatureProviderProtocol

    def handle(self, request: PlannerBoundaryRequest) -> PlannerBoundaryResponse:
        try:
            if isinstance(request, GetGlobalFeatures):
                return self.get_global_features()
            if isinstance(request, GetRoutePressureFeatures):
                return self.get_route_pressure_features(
                    group_id=request.group_id,
                    expansion_tiles=request.expansion_tiles,
                    window_size_tiles=request.window_size_tiles,
                    max_regions=request.max_regions,
                )
            if isinstance(request, ListPathGroups):
                return self.list_path_groups()
            if isinstance(request, GetMostCriticalGroupFeatures):
                return self.get_most_critical_group_features()
            if isinstance(request, GetPathGroupFeatures):
                return self.get_group_features(request.group_id)
            if isinstance(request, GetOverlapSummaryWithGroupContext):
                return self.get_overlap_summary_with_group_context()
            if isinstance(request, GetOverlapFeatures):
                return self.get_overlap_features(
                    request.left_group_id,
                    request.right_group_id,
                )
            if isinstance(request, GetRuntimeScope):
                return self.get_runtime_scope(request.group_ids)
            if isinstance(request, GetLoadSplitOpportunities):
                return self.get_load_split_opportunities(request)
            if isinstance(request, GetDetourMoveOpportunities):
                return self.get_detour_move_opportunities(request)
            if isinstance(request, GetHardblockLutFfCloneOpportunities):
                return self.get_hardblock_lut_ff_clone_opportunities(request)
        except FeatureViewProjectionError as exc:
            return PlannerBoundaryResponse.failure(
                kind="feature_unavailable",
                request_kind=request_kind(request),
                code="feature_view_projection_error",
                message=str(exc),
            )
        except Exception as exc:
            return PlannerBoundaryResponse.failure(
                kind="feature_unavailable",
                request_kind=request_kind(request),
                code="feature_view_unavailable",
                message=f"{exc.__class__.__name__}: {exc}",
            )
        return PlannerBoundaryResponse.failure(
            kind="unsupported_request",
            request_kind=request_kind(request),
            code="unsupported_request",
            message=f"unsupported planner-boundary request {type(request).__name__}",
        )

    def get_global_features(self) -> PlannerBoundaryResponse:
        return self._success(
            kind="global_features",
            request_kind=GetGlobalFeatures.kind,
            payload=self.provider.get_global_features(),
            evidence_refs=("feature:global",),
        )

    def get_route_pressure_features(
        self,
        *,
        group_id: str,
        expansion_tiles: int = 3,
        window_size_tiles: tuple[int, int] | None = None,
        max_regions: int | None = None,
    ) -> PlannerBoundaryResponse:
        if not isinstance(group_id, str) or not group_id.strip():
            return PlannerBoundaryResponse.failure(
                kind="validation_error",
                request_kind=GetRoutePressureFeatures.kind,
                code="invalid_group_id",
                message="group_id must be a non-empty string",
                field="group_id",
            )
        group_id = group_id.strip()
        invalid = self._unknown_group_response(
            request_kind=GetRoutePressureFeatures.kind,
            group_ids=(group_id,),
            field="group_id",
        )
        if invalid is not None:
            return invalid
        return self._success(
            kind="route_pressure_features",
            request_kind=GetRoutePressureFeatures.kind,
            payload=self.provider.get_route_pressure_features(
                group_id=group_id,
                expansion_tiles=expansion_tiles,
                window_size_tiles=window_size_tiles,
                max_regions=max_regions,
            ),
            evidence_refs=("feature:route_pressure",),
        )

    def list_path_groups(self) -> PlannerBoundaryResponse:
        return self._success(
            kind="path_group_index",
            request_kind=ListPathGroups.kind,
            payload=self.provider.get_group_index(),
            evidence_refs=("feature:path_group_index",),
        )

    def get_most_critical_group_features(self) -> PlannerBoundaryResponse:
        payload = self.provider.get_most_critical_group_features()
        return self._success(
            kind="most_critical_group_features",
            request_kind=GetMostCriticalGroupFeatures.kind,
            payload=payload,
            evidence_refs=("feature:most_critical_group",),
        )

    def get_group_features(self, group_id: str) -> PlannerBoundaryResponse:
        invalid = self._unknown_group_response(
            request_kind=GetPathGroupFeatures.kind,
            group_ids=(group_id,),
            field="group_id",
        )
        if invalid is not None:
            return invalid
        return self._success(
            kind="path_group_features",
            request_kind=GetPathGroupFeatures.kind,
            payload=self.provider.get_group_features(group_id),
            evidence_refs=(f"feature:path_group:{group_id}",),
        )

    def get_overlap_summary_with_group_context(self) -> PlannerBoundaryResponse:
        return self._success(
            kind="overlap_summary_with_group_context",
            request_kind=GetOverlapSummaryWithGroupContext.kind,
            payload=self.provider.get_overlap_summary_with_group_context(),
            evidence_refs=("feature:overlap_summary_with_group_context",),
        )

    def get_overlap_features(
        self,
        left_group_id: str,
        right_group_id: str,
    ) -> PlannerBoundaryResponse:
        invalid = self._unknown_group_response(
            request_kind=GetOverlapFeatures.kind,
            group_ids=(left_group_id, right_group_id),
            field="group_ids",
        )
        if invalid is not None:
            return invalid
        return self._success(
            kind="overlap_features",
            request_kind=GetOverlapFeatures.kind,
            payload=self.provider.get_overlap_features(left_group_id, right_group_id),
            evidence_refs=(
                f"feature:overlap:{left_group_id}:{right_group_id}",
            ),
        )

    def get_runtime_scope(self, group_ids: Sequence[str]) -> PlannerBoundaryResponse:
        group_id_tuple = tuple(group_ids)
        invalid = self._unknown_group_response(
            request_kind=GetRuntimeScope.kind,
            group_ids=group_id_tuple,
            field="group_ids",
        )
        if invalid is not None:
            return invalid
        return self._success(
            kind="runtime_scope",
            request_kind=GetRuntimeScope.kind,
            payload=self.provider.get_runtime_scope(group_id_tuple),
            evidence_refs=(
                "feature:runtime_scope:" + ",".join(group_id_tuple),
            ),
            allow_tcl=True,
        )

    def get_load_split_opportunities(
        self,
        request: GetLoadSplitOpportunities,
    ) -> PlannerBoundaryResponse:
        invalid = self._unknown_group_response(
            request_kind=GetLoadSplitOpportunities.kind,
            group_ids=request.group_ids,
            field="group_ids",
        )
        if invalid is not None:
            return invalid
        return self._success(
            kind="load_split_opportunities",
            request_kind=GetLoadSplitOpportunities.kind,
            payload=self.provider.get_load_split_opportunities(
                group_ids=request.group_ids,
                families=request.families,
                max_candidates_per_group=request.max_candidates_per_group,
                max_paths_per_group=request.max_paths_per_group,
                slack_window_ns=request.slack_window_ns,
                high_fanout_min=request.high_fanout_min,
                lut_spread_min_fanout=request.lut_spread_min_fanout,
                lut_spread_max_fanout=request.lut_spread_max_fanout,
                lut_spread_min_tiles=request.lut_spread_min_tiles,
                critical_ff_min_fanout=request.critical_ff_min_fanout,
                max_split_factor=request.max_split_factor,
                lut_max_split_factor=request.lut_max_split_factor,
                critical_ff_max_split_factor=request.critical_ff_max_split_factor,
                allow_control_nets=request.allow_control_nets,
            ),
            evidence_refs=("feature:load_split_opportunities",),
        )

    def get_detour_move_opportunities(
        self,
        request: GetDetourMoveOpportunities,
    ) -> PlannerBoundaryResponse:
        invalid = self._unknown_group_response(
            request_kind=GetDetourMoveOpportunities.kind,
            group_ids=request.group_ids,
            field="group_ids",
        )
        if invalid is not None:
            return invalid
        return self._success(
            kind="detour_move_opportunities",
            request_kind=GetDetourMoveOpportunities.kind,
            payload=self.provider.get_detour_move_opportunities(
                group_ids=request.group_ids,
                max_paths_per_group=request.max_paths_per_group,
                min_detour_ratio=request.min_detour_ratio,
                max_candidates_per_group=request.max_candidates_per_group,
                max_impacted_nets_per_cell=request.max_impacted_nets_per_cell,
                max_total_impacted_nets=request.max_total_impacted_nets,
                max_net_loads=request.max_net_loads,
            ),
            evidence_refs=("feature:detour_move_opportunities",),
        )

    def get_hardblock_lut_ff_clone_opportunities(
        self,
        request: GetHardblockLutFfCloneOpportunities,
    ) -> PlannerBoundaryResponse:
        invalid = self._unknown_group_response(
            request_kind=GetHardblockLutFfCloneOpportunities.kind,
            group_ids=request.group_ids,
            field="group_ids",
        )
        if invalid is not None:
            return invalid
        return self._success(
            kind="hardblock_lut_ff_clone_opportunities",
            request_kind=GetHardblockLutFfCloneOpportunities.kind,
            payload=self.provider.get_hardblock_lut_ff_clone_opportunities(
                group_ids=request.group_ids,
                families=request.families,
                max_paths_per_group=request.max_paths_per_group,
                max_candidates_per_group=request.max_candidates_per_group,
                min_fanout=request.min_fanout,
                max_fanout=request.max_fanout,
                slack_window_ns=request.slack_window_ns,
                allow_control_nets=request.allow_control_nets,
            ),
            evidence_refs=("feature:hardblock_lut_ff_clone_opportunities",),
        )

    def _unknown_group_response(
        self,
        *,
        request_kind: str,
        group_ids: Sequence[str],
        field: str,
    ) -> PlannerBoundaryResponse | None:
        known = self._known_group_ids()
        unknown = [group_id for group_id in group_ids if group_id not in known]
        if not unknown:
            return None
        return PlannerBoundaryResponse.failure(
            kind="validation_error",
            request_kind=request_kind,
            code="unknown_group_id",
            message="unknown candidate group id(s): " + ", ".join(unknown),
            field=field,
        )

    def _known_group_ids(self) -> set[str]:
        index = self.provider.get_group_index()
        groups = index.get("candidate_path_groups")
        if not isinstance(groups, Sequence) or isinstance(groups, (str, bytes, bytearray)):
            return set()
        result: set[str] = set()
        for group in groups:
            if isinstance(group, Mapping):
                group_id = group.get("candidate_group_id")
                if isinstance(group_id, str) and group_id:
                    result.add(group_id)
        return result

    def _success(
        self,
        *,
        kind: str,
        request_kind: str,
        payload: Mapping[str, Any] | None,
        evidence_refs: Sequence[str],
        allow_tcl: bool = False,
    ) -> PlannerBoundaryResponse:
        projected_payload = (
            _copy_json_like(payload) if allow_tcl else _strip_tcl_fields(payload)
        )
        return PlannerBoundaryResponse.success(
            kind=kind,
            request_kind=request_kind,
            payload=projected_payload,
            evidence_refs=evidence_refs,
            cache_status=self._cache_status(),
        )

    def _cache_status(self) -> Mapping[str, Any] | None:
        get_cache_accesses = getattr(self.provider, "get_cache_accesses", None)
        if not callable(get_cache_accesses):
            return None
        accesses = tuple(get_cache_accesses())
        if not accesses:
            return {"available": True, "access_count": 0}
        last = accesses[-1]
        key = getattr(last, "key", None)
        return {
            "available": True,
            "access_count": len(accesses),
            "last_hit": bool(getattr(last, "hit", False)),
            "last_stage": getattr(key, "stage", None),
        }


def _strip_tcl_fields(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {
            key: _strip_tcl_fields(item)
            for key, item in value.items()
            if key not in _TCL_FIELDS
        }
    if isinstance(value, list):
        return [_strip_tcl_fields(item) for item in value]
    if isinstance(value, tuple):
        return [_strip_tcl_fields(item) for item in value]
    return deepcopy(value)


def _copy_json_like(value: Any) -> Any:
    return deepcopy(value)
