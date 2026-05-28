from __future__ import annotations

from dataclasses import dataclass

from fpl26_agent.planner_boundary.feature_gateway import FeatureGateway
from fpl26_agent.planner_boundary.requests import PlannerBoundaryRequest, request_kind
from fpl26_agent.planner_boundary.responses import PlannerBoundaryResponse


@dataclass(frozen=True)
class PlannerBoundaryDispatcher:
    features: FeatureGateway

    def handle(self, request: PlannerBoundaryRequest) -> PlannerBoundaryResponse:
        if _is_feature_request(request):
            return self.features.handle(request)
        return PlannerBoundaryResponse.failure(
            kind="unsupported_request",
            request_kind=request_kind(request),
            code="unsupported_request",
            message=f"unsupported planner-boundary request {type(request).__name__}",
        )


def _is_feature_request(request: object) -> bool:
    from fpl26_agent.planner_boundary.requests import (
        GetGlobalFeatures,
        GetMostCriticalGroupFeatures,
        GetOverlapFeatures,
        GetOverlapSummary,
        GetPathGroupFeatures,
        GetRuntimeScope,
        ListPathGroups,
    )

    return isinstance(
        request,
        (
            GetGlobalFeatures,
            ListPathGroups,
            GetMostCriticalGroupFeatures,
            GetPathGroupFeatures,
            GetOverlapSummary,
            GetOverlapFeatures,
            GetRuntimeScope,
        ),
    )
