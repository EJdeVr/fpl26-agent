from __future__ import annotations

from dataclasses import dataclass
import inspect
from typing import Any

from fpl26_agent.actions.registry import build_default_action_registry
from fpl26_agent.planner_boundary import (
    ActionGateway,
    BoundaryPhysoptRequest,
    FeatureGateway,
    GetGlobalFeatures,
    GetOverlapFeatures,
    GetPathGroupFeatures,
    GetRoutePressureFeatures,
    GetRuntimeScope,
    ListPathGroups,
    PhysoptTarget,
    PlannerBoundaryDispatcher,
)
import fpl26_agent.planner_boundary.action_gateway as action_gateway_module
import fpl26_agent.planner_boundary.dispatcher as dispatcher_module
import fpl26_agent.planner_boundary.feature_gateway as feature_gateway_module
from fpl26_agent.planning import (
    NullPlanner,
    PlannedAction,
    PlannerDecision,
    PlanningRequest,
    ScriptedPlanner,
)


def test_dispatcher_routes_supported_feature_requests() -> None:
    provider = RecordingProvider()
    dispatcher = PlannerBoundaryDispatcher(FeatureGateway(provider))

    assert dispatcher.handle(GetGlobalFeatures()).kind == "global_features"
    assert dispatcher.handle(ListPathGroups()).kind == "path_group_index"
    assert dispatcher.handle(GetPathGroupFeatures("PG_AUTO_0")).kind == "path_group_features"
    assert (
        dispatcher.handle(GetOverlapFeatures("PG_AUTO_0", "PG_AUTO_1")).kind
        == "overlap_features"
    )
    assert dispatcher.handle(GetRuntimeScope(("PG_AUTO_0",))).kind == "runtime_scope"
    assert (
        dispatcher.handle(GetRoutePressureFeatures("PG_AUTO_0", max_regions=25)).kind
        == "route_pressure_features"
    )

    assert provider.calls == [
        "get_global_features",
        "get_group_index",
        "get_group_index",
        "get_group_features:PG_AUTO_0",
        "get_group_index",
        "get_overlap_features:PG_AUTO_0:PG_AUTO_1",
        "get_group_index",
        "get_runtime_scope:PG_AUTO_0",
        "get_group_index",
        "get_route_pressure_features:PG_AUTO_0:3:None:25",
    ]


def test_dispatcher_returns_structured_error_for_unknown_request() -> None:
    dispatcher = PlannerBoundaryDispatcher(FeatureGateway(RecordingProvider()))

    response = dispatcher.handle(UnknownRequest())  # type: ignore[arg-type]

    assert response.ok is False
    assert response.kind == "unsupported_request"
    assert response.errors[0].code == "unsupported_request"
    assert response.request_kind == "UnknownRequest"
    payload = response.to_json_dict()
    assert payload["schema_version"] == "planner_boundary_response_v1"
    assert payload["errors"][0]["message"].startswith("unsupported")


def test_dispatcher_routes_physopt_requests_to_action_gateway() -> None:
    provider = RecordingProvider()
    dispatcher = PlannerBoundaryDispatcher(
        FeatureGateway(provider),
        actions=ActionGateway(
            feature_provider=provider,
            action_registry=build_default_action_registry(),
        ),
    )

    response = dispatcher.handle(
        BoundaryPhysoptRequest(
            action_id="physopt.runtime",
            target=PhysoptTarget(mode="groups", group_ids=("PG_AUTO_0",)),
        )
    )

    assert response.ok is True
    assert response.kind == "planned_action"
    assert response.planned_action is not None
    assert response.planned_action.params["target_path_group_ids"] == ["PG_AUTO_0"]


def test_dispatcher_reports_missing_action_gateway_for_action_requests() -> None:
    response = PlannerBoundaryDispatcher(FeatureGateway(RecordingProvider())).handle(
        BoundaryPhysoptRequest(
            action_id="physopt.runtime",
            target=PhysoptTarget(mode="global"),
        )
    )

    assert response.ok is False
    assert response.errors[0].code == "action_gateway_unavailable"


def test_boundary_modules_do_not_import_runtime_execution_or_tool_sessions() -> None:
    source = (
        inspect.getsource(dispatcher_module)
        + inspect.getsource(feature_gateway_module)
        + inspect.getsource(action_gateway_module)
    )

    assert "ActionExecution" not in source
    assert "VivadoSession" not in source
    assert "RapidWright" not in source
    assert "run_optimizer_loop" not in source
    assert "execute(" not in source


def test_existing_planning_compatibility_classes_still_behave() -> None:
    request = PlanningRequest(
        iteration_index=1,
        feature_snapshot={
            "candidate_path_group_snapshot": {
                "current_most_critical_group_id": "PG_AUTO_0"
            }
        },
    )
    action = PlannedAction("physopt.runtime", rationale="smoke")
    decision = ScriptedPlanner([action]).choose(request)

    assert decision.kind == "action"
    assert decision.action.params["target_path_group_ids"] == ["PG_AUTO_0"]
    assert NullPlanner().choose(PlanningRequest(iteration_index=0)).kind == "stop"
    assert PlannerDecision.stop("done").to_json_dict()["reason"] == "done"


@dataclass(frozen=True)
class UnknownRequest:
    pass


class RecordingProvider:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def get_global_features(self) -> dict[str, Any]:
        self.calls.append("get_global_features")
        return {"schema_version": "global_view_v1"}

    def get_group_index(self) -> dict[str, Any]:
        self.calls.append("get_group_index")
        return {
            "schema_version": "path_group_index_view_v1",
            "candidate_path_groups": [
                {"candidate_group_id": "PG_AUTO_0"},
                {"candidate_group_id": "PG_AUTO_1"},
            ],
        }

    def get_group_features(self, group_id: str) -> dict[str, Any]:
        self.calls.append(f"get_group_features:{group_id}")
        return {"schema_version": "group_feature_view_v1", "group_id": group_id}

    def get_most_critical_group_features(self) -> dict[str, Any]:
        self.calls.append("get_most_critical_group_features")
        return {"schema_version": "group_feature_view_v1"}

    def get_overlap_summary(self) -> dict[str, Any]:
        self.calls.append("get_overlap_summary")
        return {"reference_group_id": "PG_AUTO_0", "relationships": []}

    def get_overlap_features(self, left_group_id: str, right_group_id: str) -> dict[str, Any]:
        self.calls.append(f"get_overlap_features:{left_group_id}:{right_group_id}")
        return {
            "left_group_id": left_group_id,
            "right_group_id": right_group_id,
            "reference_group_id": left_group_id,
            "candidate_group_id": right_group_id,
        }

    def get_runtime_scope(self, group_ids: tuple[str, ...]) -> dict[str, Any]:
        self.calls.append("get_runtime_scope:" + ",".join(group_ids))
        return {
            "schema_version": "runtime_scope_view_v1",
            "requested_group_ids": list(group_ids),
        }

    def get_route_pressure_features(
        self,
        *,
        group_id: str,
        expansion_tiles: int = 3,
        window_size_tiles: tuple[int, int] | None = None,
        max_regions: int | None = None,
    ) -> dict[str, Any]:
        self.calls.append(
            f"get_route_pressure_features:{group_id}:{expansion_tiles}:{window_size_tiles}:{max_regions}"
        )
        return {
            "schema_version": "rapidwright_route_utilization_features_v1",
            "candidate_group_id": group_id,
        }
