from __future__ import annotations

from dataclasses import dataclass

from fpl26_agent.planner_boundary.action_gateway import ActionGateway
from fpl26_agent.planner_boundary.feature_gateway import FeatureGateway
from fpl26_agent.planner_boundary.requests import PlannerBoundaryRequest, request_kind
from fpl26_agent.planner_boundary.responses import PlannerBoundaryResponse


@dataclass(frozen=True)
class PlannerBoundaryDispatcher:
    features: FeatureGateway
    actions: ActionGateway | None = None

    def handle(self, request: PlannerBoundaryRequest) -> PlannerBoundaryResponse:
        if _is_feature_request(request):
            return self.features.handle(request)
        if _is_action_request(request):
            if self.actions is None:
                return PlannerBoundaryResponse.failure(
                    kind="unsupported_request",
                    request_kind=request_kind(request),
                    code="action_gateway_unavailable",
                    message="planner-boundary action gateway is not configured",
                )
            return self.actions.handle(request)
        return PlannerBoundaryResponse.failure(
            kind="unsupported_request",
            request_kind=request_kind(request),
            code="unsupported_request",
            message=f"unsupported planner-boundary request {type(request).__name__}",
        )


def _is_feature_request(request: object) -> bool:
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
    )

    return isinstance(
        request,
        (
            GetGlobalFeatures,
            ListPathGroups,
            GetMostCriticalGroupFeatures,
            GetPathGroupFeatures,
            GetOverlapSummaryWithGroupContext,
            GetOverlapFeatures,
            GetRuntimeScope,
            GetRoutePressureFeatures,
            GetLoadSplitOpportunities,
            GetDetourMoveOpportunities,
            GetHardblockLutFfCloneOpportunities,
        ),
    )


def _is_action_request(request: object) -> bool:
    from fpl26_agent.planner_boundary.requests import (
        BoundaryRegisteredActionRequest,
        BoundaryPhysoptDirectiveRequest,
        BoundaryPhysoptRequest,
    )

    return isinstance(
        request,
        (
            BoundaryPhysoptRequest,
            BoundaryPhysoptDirectiveRequest,
            BoundaryRegisteredActionRequest,
        ),
    )
