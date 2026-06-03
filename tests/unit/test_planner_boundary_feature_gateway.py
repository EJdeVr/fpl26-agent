from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from fpl26_agent.features.views.common import FeatureViewProjectionError
from fpl26_agent.planner_boundary import (
    FeatureGateway,
    GetGlobalFeatures,
    GetMostCriticalGroupFeatures,
    GetOverlapFeatures,
    GetOverlapSummary,
    GetPathGroupFeatures,
    GetRoutePressureFeatures,
    GetRuntimeScope,
    ListPathGroups,
    decode_planner_boundary_request,
)


def test_feature_gateway_routes_every_supported_request_to_provider() -> None:
    provider = FakeFeatureProvider()
    gateway = FeatureGateway(provider)

    requests = (
        GetGlobalFeatures(),
        ListPathGroups(),
        GetMostCriticalGroupFeatures(),
        GetPathGroupFeatures("PG_AUTO_0"),
        GetOverlapSummary(),
        GetOverlapFeatures("PG_AUTO_0", "PG_AUTO_1"),
        GetRuntimeScope(("PG_AUTO_0",)),
        GetRoutePressureFeatures("PG_AUTO_0", window_size_tiles=(5, 5), max_regions=25),
        GetRoutePressureFeatures(group_id="PG_AUTO_0", expansion_tiles=12),
    )

    responses = [gateway.handle(request) for request in requests]

    assert [response.ok for response in responses] == [True] * len(requests)
    assert [response.kind for response in responses] == [
        "global_features",
        "path_group_index",
        "most_critical_group_features",
        "path_group_features",
        "overlap_summary",
        "overlap_features",
        "runtime_scope",
        "route_pressure_features",
        "route_pressure_features",
    ]
    assert provider.calls == [
        "get_global_features",
        "get_group_index",
        "get_most_critical_group_features",
        "get_group_index",
        "get_group_features:PG_AUTO_0",
        "get_overlap_summary",
        "get_group_index",
        "get_overlap_features:PG_AUTO_0:PG_AUTO_1",
        "get_group_index",
        "get_runtime_scope:PG_AUTO_0",
        "get_group_index",
        "get_route_pressure_features:PG_AUTO_0:3:5x5:25",
        "get_group_index",
        "get_route_pressure_features:PG_AUTO_0:12:0x0:None",
    ]
    assert responses[0].evidence_refs == ("feature:global",)
    assert responses[-3].cache_status["available"] is True
    assert responses[-3].cache_status["last_stage"] == "runtime_scope"
    assert responses[-1].evidence_refs == ("feature:route_pressure",)
    assert responses[-1].cache_status["last_stage"] == "route_pressure_features"


def test_feature_gateway_rejects_unknown_groups_before_target_provider_call() -> None:
    provider = FakeFeatureProvider()
    gateway = FeatureGateway(provider)

    group_response = gateway.handle(GetPathGroupFeatures("PG_AUTO_UNKNOWN"))
    overlap_response = gateway.handle(GetOverlapFeatures("PG_AUTO_0", "PG_AUTO_UNKNOWN"))
    runtime_response = gateway.handle(GetRuntimeScope(("PG_AUTO_0", "PG_AUTO_UNKNOWN")))

    assert group_response.ok is False
    assert group_response.errors[0].code == "unknown_group_id"
    assert overlap_response.ok is False
    assert runtime_response.ok is False
    assert "get_group_features" not in " ".join(provider.calls)
    assert "get_overlap_features" not in " ".join(provider.calls)
    assert "get_runtime_scope" not in " ".join(provider.calls)
    assert provider.calls == ["get_group_index", "get_group_index", "get_group_index"]


def test_feature_gateway_rejects_global_route_pressure_request() -> None:
    provider = FakeFeatureProvider()
    gateway = FeatureGateway(provider)

    response = gateway.get_route_pressure_features(group_id=None)  # type: ignore[arg-type]

    assert response.ok is False
    assert response.kind == "validation_error"
    assert response.errors[0].code == "invalid_group_id"
    assert provider.calls == []


def test_feature_gateway_returns_structured_failure_for_unavailable_view() -> None:
    provider = FakeFeatureProvider()
    provider.unavailable_overlap = True
    gateway = FeatureGateway(provider)

    response = gateway.handle(GetOverlapFeatures("PG_AUTO_0", "PG_AUTO_1"))

    assert response.ok is False
    assert response.kind == "feature_unavailable"
    assert response.request_kind == GetOverlapFeatures.kind
    assert response.errors[0].code == "feature_view_projection_error"
    assert "pair overlap is not available" in response.errors[0].message


def test_tcl_fields_are_exposed_only_for_runtime_scope_response() -> None:
    provider = FakeFeatureProvider()
    gateway = FeatureGateway(provider)

    non_runtime_responses = (
        gateway.handle(GetGlobalFeatures()),
        gateway.handle(ListPathGroups()),
        gateway.handle(GetMostCriticalGroupFeatures()),
        gateway.handle(GetPathGroupFeatures("PG_AUTO_0")),
        gateway.handle(GetOverlapSummary()),
        gateway.handle(GetOverlapFeatures("PG_AUTO_0", "PG_AUTO_1")),
    )
    runtime_response = gateway.handle(GetRuntimeScope(("PG_AUTO_0",)))

    for response in non_runtime_responses:
        assert response.ok is True
        assert not _contains_key(response.to_json_dict(), "generated_tcl_text")
        assert not _contains_key(response.to_json_dict(), "group_path_commands")
        assert not _contains_key(response.to_json_dict(), "cleanup_group_path_commands")

    assert runtime_response.ok is True
    assert _contains_key(runtime_response.to_json_dict(), "generated_tcl_text")
    assert _contains_key(runtime_response.to_json_dict(), "cleanup_group_path_commands")


def test_request_classes_normalize_and_reject_invalid_group_ids() -> None:
    assert GetPathGroupFeatures(" PG_AUTO_0 ").group_id == "PG_AUTO_0"
    assert GetOverlapFeatures(" PG_AUTO_0 ", " PG_AUTO_1 ").left_group_id == "PG_AUTO_0"
    assert GetRuntimeScope([" PG_AUTO_0 "]).group_ids == ("PG_AUTO_0",)
    assert GetRoutePressureFeatures(" PG_AUTO_0 ").group_id == "PG_AUTO_0"

    with pytest.raises(ValueError, match="group_id"):
        GetPathGroupFeatures("")
    with pytest.raises(ValueError, match="must differ"):
        GetOverlapFeatures("PG_AUTO_0", "PG_AUTO_0")
    with pytest.raises(ValueError, match="must not be empty"):
        GetRuntimeScope(())
    with pytest.raises(ValueError, match="duplicate"):
        GetRuntimeScope(("PG_AUTO_0", "PG_AUTO_0"))
    with pytest.raises(ValueError, match="sequence"):
        GetRuntimeScope("PG_AUTO_0")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        GetRoutePressureFeatures()  # type: ignore[call-arg]
    with pytest.raises(ValueError, match="group_id"):
        decode_planner_boundary_request({"kind": "get_route_pressure_features"})


class FakeFeatureProvider:
    def __init__(self) -> None:
        self.calls: list[str] = []
        self._accesses: list[Any] = []
        self.unavailable_overlap = False

    def get_global_features(self) -> dict[str, Any]:
        self._record("get_global_features", "global_features")
        return {
            "schema_version": "global_view_v1",
            "benchmark_id": "fixture",
            "generated_tcl_text": "should not escape",
        }

    def get_group_index(self) -> dict[str, Any]:
        self._record("get_group_index", "group_index")
        return {
            "schema_version": "path_group_index_view_v1",
            "candidate_path_groups": [
                {
                    "candidate_group_id": "PG_AUTO_0",
                    "criticality_rank": 1,
                    "generated_tcl_text": "should not escape",
                },
                {
                    "candidate_group_id": "PG_AUTO_1",
                    "criticality_rank": 2,
                },
            ],
        }

    def get_most_critical_group_features(self) -> dict[str, Any]:
        self._record("get_most_critical_group_features", "most_critical_group_features")
        return _group_feature_payload("PG_AUTO_0") | {
            "group_path_commands": ["should not escape"]
        }

    def get_group_features(self, group_id: str) -> dict[str, Any]:
        self._record(f"get_group_features:{group_id}", "group_features")
        return _group_feature_payload(group_id) | {
            "cleanup_group_path_commands": ["should not escape"]
        }

    def get_overlap_summary(self) -> dict[str, Any]:
        self._record("get_overlap_summary", "overlap_summary")
        return {
            "reference_group_id": "PG_AUTO_0",
            "relationships": [],
            "generated_tcl_text": "should not escape",
        }

    def get_overlap_features(self, left_group_id: str, right_group_id: str) -> dict[str, Any]:
        self._record(
            f"get_overlap_features:{left_group_id}:{right_group_id}",
            "overlap_pair",
        )
        if self.unavailable_overlap:
            raise FeatureViewProjectionError("pair overlap is not available")
        return {
            "left_group_id": left_group_id,
            "right_group_id": right_group_id,
            "reference_group_id": left_group_id,
            "candidate_group_id": right_group_id,
            "group_path_commands": ["should not escape"],
        }

    def get_runtime_scope(self, group_ids: tuple[str, ...]) -> dict[str, Any]:
        self._record("get_runtime_scope:" + ",".join(group_ids), "runtime_scope")
        return {
            "schema_version": "runtime_scope_view_v1",
            "requested_group_ids": list(group_ids),
            "groups": [
                {
                    "candidate_group_id": group_ids[0],
                    "generated_tcl_text": "group_path -name {PG_AUTO_0}",
                }
            ],
            "cleanup_group_path_commands": ["group_path -default"],
        }

    def get_route_pressure_features(
        self,
        *,
        group_id: str,
        expansion_tiles: int = 3,
        window_size_tiles: tuple[int, int] | None = None,
        max_regions: int | None = None,
    ) -> dict[str, Any]:
        width, height = window_size_tiles or (0, 0)
        self._record(
            f"get_route_pressure_features:{group_id}:{expansion_tiles}:{width}x{height}:{max_regions}",
            "route_pressure_features",
        )
        return {
            "candidate_group_id": group_id,
            "route_utilization_bbox_tiles": {
                "xmin": 385,
                "xmax": 524,
                "ymin": 272,
                "ymax": 327,
            },
            "routing_pip_utilization": {
                "available_pip_count": 1200000,
                "used_pip_count": 68000,
                "used_pip_fraction": 0.056667,
                "unique_routed_net_count": 4200,
            },
            "sliding_window_pip_utilization": {
                "window_size_tiles": {"width": 20, "height": 20},
                "window_count": 6800,
                "used_pip_fraction": {
                    "min": 0.0042,
                    "median": 0.0381,
                    "p90": 0.0814,
                    "max": 0.1332,
                },
            },
        }

    def get_cache_accesses(self) -> tuple[Any, ...]:
        return tuple(self._accesses)

    def _record(self, call: str, stage: str) -> None:
        self.calls.append(call)
        self._accesses.append(
            SimpleNamespace(
                hit=len(self._accesses) > 0,
                key=SimpleNamespace(stage=stage),
            )
        )


def _contains_key(value: Any, key: str) -> bool:
    if isinstance(value, dict):
        return key in value or any(_contains_key(child, key) for child in value.values())
    if isinstance(value, list):
        return any(_contains_key(child, key) for child in value)
    return False


def _group_feature_payload(group_id: str) -> dict[str, Any]:
    return {
        "candidate_group_id": group_id,
        "worst_path": {"hold_slack_min_ns": 0.08},
        "worst_path_geometry": {},
        "worst_path_routing": {},
        "group": {},
        "group_timing": {"hold_slack_min_ns": 0.08},
        "group_geometry": {},
        "group_routing": {},
    }
