from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from itertools import combinations
from typing import Any

from fpl26_agent.actions import ActionRegistry
from fpl26_agent.features.core.provider import FeatureProvider
from fpl26_agent.features.core.cache import FeatureStageCache
from fpl26_agent.features.core.design_state import FeatureDesignState
from fpl26_agent.planner_boundary import (
    ActionGateway,
    BoundaryRegisteredActionRequest,
    BoundaryPhysoptDirectiveRequest,
    BoundaryPhysoptRequest,
    GetDetourMoveOpportunities,
    FeatureGateway,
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
    PlannerBoundaryDispatcher,
    PlannerBoundaryResponse,
    decode_planner_boundary_request,
)
from fpl26_agent.planner_boundary.requests import request_kind
from fpl26_agent.recipes.physopt_timing_constraint import (
    TEMPORARY_SETUP_WNS_TARGET_PARAM,
)
from fpl26_agent.planning import PlannerDecision, PlanningRequest


BOUNDARY_CONTROLLER = "planner_boundary"
BOUNDARY_PLANNER = "boundary"
PLANNER_BOUNDARY_GET_ALL_FEATURES_SCHEMA_VERSION = "planner_boundary_get_all_features_v3"
PLANNER_BOUNDARY_GET_ALL_FEATURES_PRODUCER = "tools.benchmark.boundary_controller"

_REQUEST_KIND_ALIASES = {
    "get_most_critical_group": "get_most_critical_group_features",
    "propose_physopt": "propose_physopt",
    "propose_physopt_directive": "propose_physopt_directive",
}


def normalize_boundary_requests(
    requests: object,
    *,
    scenario_id: str,
) -> tuple[Mapping[str, Any], ...]:
    if requests in (None, ()):
        return ()
    if not isinstance(requests, list):
        raise ValueError(f"Scenario {scenario_id!r} requests must be a list")
    normalized: list[Mapping[str, Any]] = []
    proposed_actions: list[str] = []
    for index, item in enumerate(requests):
        if not isinstance(item, Mapping):
            raise ValueError(
                f"Scenario {scenario_id!r} request {index} must be a mapping"
            )
        payload = _normalize_request_payload(item)
        request = decode_planner_boundary_request(payload)
        if _is_boundary_action_request(request):
            proposed_actions.append(request.action_id)
        normalized.append(payload)
    if len(proposed_actions) > 1:
        raise ValueError(
            f"Scenario {scenario_id!r} supports at most one boundary action request"
        )
    return tuple(normalized)


def boundary_action_id(requests: Sequence[Mapping[str, Any]]) -> str | None:
    for payload in requests:
        request = decode_planner_boundary_request(payload)
        if _is_boundary_action_request(request):
            return request.action_id
    return None


def has_action_request(requests: Sequence[Mapping[str, Any]]) -> bool:
    return boundary_action_id(requests) is not None


def validate_boundary_action_requests(
    requests: Sequence[Mapping[str, Any]],
    *,
    action_registry: ActionRegistry,
    scenario_id: str,
) -> None:
    for index, payload in enumerate(requests):
        request = decode_planner_boundary_request(payload)
        if not _is_boundary_action_request(request):
            continue
        try:
            _validate_physopt_action(
                request.action_id,
                action_registry=action_registry,
            )
        except ValueError as exc:
            raise ValueError(
                f"Scenario {scenario_id!r} boundary request {index} failed "
                f"action-registry validation: {exc}"
            ) from exc


def dry_run_boundary_trace(
    requests: Sequence[Mapping[str, Any]],
    *,
    action_registry: ActionRegistry,
) -> tuple[dict[str, Any], ...]:
    trace: list[dict[str, Any]] = []
    for index, payload in enumerate(requests):
        request = decode_planner_boundary_request(payload)
        record = _request_trace_base(index, request)
        record.update(
            {
                "dry_run": True,
                "handled_by": _gateway_name(request),
                "dispatcher": "PlannerBoundaryDispatcher",
                "ok": True,
            }
        )
        if _is_boundary_action_request(request):
            try:
                _validate_physopt_action(
                    request.action_id,
                    action_registry=action_registry,
                )
            except ValueError as exc:
                record.update(
                    {
                        "ok": False,
                        "validation_source": "ActionRegistry",
                        "error": str(exc),
                    }
                )
            else:
                record.update(
                    {
                        "action_id": request.action_id,
                        "validation_source": "ActionRegistry",
                        "validation_status": "passed",
                        "planned_action_status": "requires_feature_provider",
                    }
                )
                if isinstance(request, BoundaryPhysoptRequest):
                    record["options"] = list(request.options)
                    record["target"] = _target_dict(request)
                    record[TEMPORARY_SETUP_WNS_TARGET_PARAM] = (
                        request.temporary_setup_wns_target_ns
                    )
                if isinstance(request, BoundaryPhysoptDirectiveRequest):
                    record["directive"] = request.directive
                    record[TEMPORARY_SETUP_WNS_TARGET_PARAM] = (
                        request.temporary_setup_wns_target_ns
                    )
        trace.append(record)
    return tuple(trace)


@dataclass
class BoundaryScenarioPlanner:
    requests: tuple[Mapping[str, Any], ...]
    action_registry: ActionRegistry
    boundary_request_trace: tuple[dict[str, Any], ...] = field(
        default_factory=tuple,
        init=False,
    )

    def choose(self, request: PlanningRequest) -> PlannerDecision:
        provider = getattr(request, "feature_provider", None)
        if provider is None:
            return PlannerDecision.invalid(
                "planner-boundary scenario requires a runtime FeatureProvider",
                raw_response={
                    "controller": BOUNDARY_CONTROLLER,
                    "boundary_request_trace": [],
                },
            )
        dispatcher = PlannerBoundaryDispatcher(
            FeatureGateway(provider),
            actions=ActionGateway(provider, self.action_registry),
        )
        trace: list[dict[str, Any]] = []
        selected: PlannerBoundaryResponse | None = None
        for index, payload in enumerate(self.requests):
            boundary_request = decode_planner_boundary_request(payload)
            response = dispatcher.handle(boundary_request)
            trace.append(_response_trace(index, boundary_request, response))
            if not response.ok:
                self.boundary_request_trace = tuple(trace)
                return PlannerDecision.invalid(
                    _response_error_summary(response),
                    raw_response={
                        "controller": BOUNDARY_CONTROLLER,
                        "boundary_request_trace": list(trace),
                    },
                )
            if response.planned_action is not None:
                selected = response
        self.boundary_request_trace = tuple(trace)
        if selected is None or selected.planned_action is None:
            return PlannerDecision.stop(
                "planner_boundary_requests_completed_no_action",
                raw_response={
                    "controller": BOUNDARY_CONTROLLER,
                    "boundary_request_trace": list(trace),
                },
            )
        return PlannerDecision.choose_action(
            selected.planned_action,
            reason="planner_boundary_physopt_action",
            raw_response={
                "controller": BOUNDARY_CONTROLLER,
                "boundary_request_trace": list(trace),
            },
        )


def boundary_trace_from_planner(planner: object) -> tuple[dict[str, Any], ...]:
    trace = getattr(planner, "boundary_request_trace", ())
    if not isinstance(trace, tuple):
        return ()
    return tuple(dict(item) for item in trace if isinstance(item, Mapping))


def execute_feature_boundary_requests_from_result(
    *,
    requests: Sequence[Mapping[str, Any]],
    result: object,
    action_registry: ActionRegistry,
    benchmark_id: str,
    scenario_id: str,
    target_clock: str,
    vivado_session: object | None = None,
    rw_worker: object | None = None,
    checkpoint_identity: Mapping[str, Any] | None = None,
    feature_cache: FeatureStageCache | None = None,
    design_state: FeatureDesignState | None = None,
    timeline: object | None = None,
) -> tuple[dict[str, Any], ...]:
    provider = feature_provider_from_result(
        result=result,
        benchmark_id=benchmark_id,
        target_clock=target_clock,
        vivado_session=vivado_session,
        rw_worker=rw_worker,
        checkpoint_identity=checkpoint_identity,
        feature_cache=feature_cache,
        design_state=design_state,
        timeline=timeline,
    )
    if provider is None:
        return (
            {
                "controller": BOUNDARY_CONTROLLER,
                "ok": False,
                "error": "runtime measurement did not expose feature evidence result",
            },
        )
    dispatcher = PlannerBoundaryDispatcher(
        FeatureGateway(provider),
        actions=ActionGateway(provider, action_registry),
    )
    trace: list[dict[str, Any]] = []
    for index, payload in enumerate(requests):
        boundary_request = decode_planner_boundary_request(payload)
        if _is_boundary_action_request(boundary_request):
            trace.append(
                {
                    **_request_trace_base(index, boundary_request),
                    "ok": False,
                    "error": "measure-only feature_extraction cannot execute action requests",
                }
            )
            continue
        response = dispatcher.handle(boundary_request)
        trace.append(_response_trace(index, boundary_request, response))
    return tuple(trace)


def build_planner_boundary_get_all_features_artifact(
    provider: FeatureProvider,
) -> dict[str, Any]:
    dispatcher = PlannerBoundaryDispatcher(FeatureGateway(provider))
    responses: dict[str, Any] = {}

    global_request = GetGlobalFeatures()
    responses["get_global_features"] = _feature_response_record(
        global_request,
        dispatcher.handle(global_request),
    )

    list_request = ListPathGroups()
    list_response = dispatcher.handle(list_request)
    responses["list_path_groups"] = _feature_response_record(
        list_request,
        list_response,
    )
    group_ids = _group_ids_from_response(list_response)

    most_request = GetMostCriticalGroupFeatures()
    responses["get_most_critical_group_features"] = _feature_response_record(
        most_request,
        dispatcher.handle(most_request),
    )

    overlap_summary_request = GetOverlapSummaryWithGroupContext()
    responses["get_overlap_summary_with_group_context"] = _feature_response_record(
        overlap_summary_request,
        dispatcher.handle(overlap_summary_request),
    )

    responses["get_group_features"] = [
        {
            "group_id": group_id,
            **_feature_response_record(
                GetPathGroupFeatures(group_id),
                dispatcher.handle(GetPathGroupFeatures(group_id)),
            ),
        }
        for group_id in group_ids
    ]
    responses["get_overlap_features"] = [
        {
            "left_group_id": left_group_id,
            "right_group_id": right_group_id,
            **_feature_response_record(
                GetOverlapFeatures(left_group_id, right_group_id),
                dispatcher.handle(GetOverlapFeatures(left_group_id, right_group_id)),
            ),
        }
        for left_group_id, right_group_id in combinations(group_ids, 2)
    ]
    if group_ids:
        runtime_scope_request = GetRuntimeScope(tuple(group_ids))
        responses["get_runtime_scope"] = _feature_response_record(
            runtime_scope_request,
            dispatcher.handle(runtime_scope_request),
        )
    else:
        responses["get_runtime_scope"] = {
            "request": {"kind": GetRuntimeScope.kind, "group_ids": []},
            "response": {
                "status": "skipped",
                "reason": "no_candidate_path_groups",
            },
        }

    responses["get_route_pressure_features"] = [
        {
            "group_id": group_id,
            **_feature_response_record(
                GetRoutePressureFeatures(group_id=group_id),
                dispatcher.handle(GetRoutePressureFeatures(group_id=group_id)),
            ),
        }
        for group_id in group_ids
    ]
    return {
        "schema_version": PLANNER_BOUNDARY_GET_ALL_FEATURES_SCHEMA_VERSION,
        "producer": PLANNER_BOUNDARY_GET_ALL_FEATURES_PRODUCER,
        "responses": responses,
    }


def feature_provider_from_result(
    *,
    result: object,
    benchmark_id: str,
    target_clock: str,
    vivado_session: object | None = None,
    rw_worker: object | None = None,
    checkpoint_identity: Mapping[str, Any] | None = None,
    feature_cache: FeatureStageCache | None = None,
    design_state: FeatureDesignState | None = None,
    timeline: object | None = None,
) -> FeatureProvider | None:
    measurement = getattr(result, "final_measurement", None)
    feature_result = getattr(measurement, "feature_extraction_result", None)
    if feature_result is None:
        return None
    effective_checkpoint_identity = (
        checkpoint_identity
        if checkpoint_identity is not None
        else getattr(measurement, "checkpoint_identity", {})
    )
    effective_feature_cache = feature_cache
    effective_design_state = design_state
    if vivado_session is not None and effective_feature_cache is None:
        effective_feature_cache = FeatureStageCache()
    if vivado_session is not None and effective_design_state is None:
        try:
            from fpl26_agent.types import CheckpointIdentity

            checkpoint = CheckpointIdentity(
                path=effective_checkpoint_identity["path"],
                byte_count=effective_checkpoint_identity["byte_count"],
                sha256=effective_checkpoint_identity["sha256"],
            )
            effective_design_state = FeatureDesignState(
                generation_id=0,
                checkpoint=checkpoint,
                target_clock=target_clock,
            )
        except Exception:
            effective_feature_cache = None
            effective_design_state = None
    return FeatureProvider(
        benchmark_id=benchmark_id,
        iteration=0,
        target_clock=target_clock,
        checkpoint_identity=effective_checkpoint_identity,
        vivado_session=vivado_session,
        rw_worker=rw_worker,
        extraction_fn=lambda **_: feature_result,
        cache=effective_feature_cache,
        design_state=effective_design_state,
        timeline=timeline,
    )


def _feature_response_record(
    request: object,
    response: PlannerBoundaryResponse,
) -> dict[str, Any]:
    return {
        "request": _request_payload(request),
        "response": response.to_json_dict(),
    }


def _request_payload(request: object) -> dict[str, Any]:
    payload: dict[str, Any] = {"kind": request_kind(request)}
    if isinstance(request, GetPathGroupFeatures):
        payload["group_id"] = request.group_id
    elif isinstance(request, GetOverlapFeatures):
        payload["left_group_id"] = request.left_group_id
        payload["right_group_id"] = request.right_group_id
    elif isinstance(request, GetRuntimeScope):
        payload["group_ids"] = list(request.group_ids)
    elif isinstance(request, GetRoutePressureFeatures):
        payload["group_id"] = request.group_id
        payload["expansion_tiles"] = request.expansion_tiles
        payload["window_size_tiles"] = (
            None
            if request.window_size_tiles is None
            else list(request.window_size_tiles)
        )
        payload["max_regions"] = request.max_regions
    elif isinstance(request, GetLoadSplitOpportunities):
        payload["group_ids"] = list(request.group_ids)
        payload["families"] = list(request.families)
        payload["max_candidates_per_group"] = request.max_candidates_per_group
        payload["max_paths_per_group"] = request.max_paths_per_group
        payload["slack_window_ns"] = request.slack_window_ns
    elif isinstance(request, GetDetourMoveOpportunities):
        payload["group_ids"] = list(request.group_ids)
        payload["max_paths_per_group"] = request.max_paths_per_group
        payload["min_detour_ratio"] = request.min_detour_ratio
        payload["max_candidates_per_group"] = request.max_candidates_per_group
    elif isinstance(request, GetHardblockLutFfCloneOpportunities):
        payload["group_ids"] = list(request.group_ids)
        payload["families"] = list(request.families)
        payload["max_paths_per_group"] = request.max_paths_per_group
        payload["max_candidates_per_group"] = request.max_candidates_per_group
        payload["slack_window_ns"] = request.slack_window_ns
    elif isinstance(request, BoundaryPhysoptRequest):
        payload["action_id"] = request.action_id
        payload["options"] = list(request.options)
        payload["target"] = _target_dict(request)
        payload[TEMPORARY_SETUP_WNS_TARGET_PARAM] = (
            request.temporary_setup_wns_target_ns
        )
    elif isinstance(request, BoundaryPhysoptDirectiveRequest):
        payload["action_id"] = request.action_id
        payload["directive"] = request.directive
        payload[TEMPORARY_SETUP_WNS_TARGET_PARAM] = (
            request.temporary_setup_wns_target_ns
        )
    elif isinstance(request, BoundaryRegisteredActionRequest):
        payload["action_id"] = request.action_id
        payload["params"] = dict(request.params)
        payload["rationale"] = request.rationale
        payload["evidence_refs"] = list(request.evidence_refs)
    return payload


def _normalize_request_payload(item: Mapping[str, Any]) -> dict[str, Any]:
    payload = dict(item)
    request_type = payload.pop("type", None)
    if request_type is not None:
        if "kind" in payload and payload["kind"] != request_type:
            raise ValueError("boundary request must not specify conflicting type and kind")
        payload["kind"] = _REQUEST_KIND_ALIASES.get(str(request_type), str(request_type))
    elif "kind" in payload:
        payload["kind"] = _REQUEST_KIND_ALIASES.get(str(payload["kind"]), str(payload["kind"]))
    else:
        raise ValueError("boundary request requires type or kind")
    return payload


def _validate_physopt_action(
    action_id: str,
    *,
    action_registry: ActionRegistry,
) -> None:
    action_registry.validate_action_id(action_id)
    spec = action_registry.get_spec(action_id)
    if not spec.executable:
        raise ValueError(f"action {action_id!r} is not executable")
    if "physopt" not in set(spec.tags):
        raise ValueError(f"action {action_id!r} is not a physopt action")
    action_registry.get_action(action_id)


def _response_trace(
    index: int,
    boundary_request: object,
    response: PlannerBoundaryResponse,
) -> dict[str, Any]:
    record = {
        **_request_trace_base(index, boundary_request),
        "handled_by": _gateway_name(boundary_request),
        "dispatcher": "PlannerBoundaryDispatcher",
        "response_kind": response.kind,
        "ok": response.ok,
        "evidence_refs": list(response.evidence_refs),
        "cache_status": (
            None if response.cache_status is None else dict(response.cache_status)
        ),
        "errors": [error.to_json_dict() for error in response.errors],
    }
    group_ids = _group_ids_from_response(response)
    if group_ids:
        record["feature_provider_group_ids"] = group_ids
        record["group_id_source"] = "FeatureProvider"
    if isinstance(boundary_request, BoundaryPhysoptRequest):
        record["action_id"] = boundary_request.action_id
        record["options"] = list(boundary_request.options)
        record["target"] = _target_dict(boundary_request)
        record[TEMPORARY_SETUP_WNS_TARGET_PARAM] = (
            boundary_request.temporary_setup_wns_target_ns
        )
        record["validation_source"] = "ActionGateway/ActionRegistry"
        if response.planned_action is not None:
            planned = response.planned_action.to_json_dict()
            record["planned_action"] = planned
            params = planned.get("params")
            if isinstance(params, Mapping):
                target_ids = params.get("target_path_group_ids")
                if isinstance(target_ids, Sequence) and not isinstance(
                    target_ids,
                    (str, bytes, bytearray),
                ):
                    record["feature_provider_group_ids"] = list(target_ids)
                    record["group_id_source"] = "FeatureProvider"
    if isinstance(boundary_request, BoundaryPhysoptDirectiveRequest):
        record["action_id"] = boundary_request.action_id
        record["directive"] = boundary_request.directive
        record[TEMPORARY_SETUP_WNS_TARGET_PARAM] = (
            boundary_request.temporary_setup_wns_target_ns
        )
        record["validation_source"] = "ActionGateway/ActionRegistry"
        if response.planned_action is not None:
            record["planned_action"] = response.planned_action.to_json_dict()
    if response.kind == "route_pressure_features":
        record["payload"] = response.payload
    if response.kind in {"most_critical_group_features", "path_group_features"}:
        proof = _compact_group_payload_proof(response.payload)
        if proof:
            record["compact_group_payload"] = proof
        hold_slack = _hold_slack_from_group_payload(response.payload)
        if hold_slack is not None:
            record["hold_slack_min_ns"] = hold_slack
    return record


def _request_trace_base(index: int, request: object) -> dict[str, Any]:
    return {
        "controller": BOUNDARY_CONTROLLER,
        "request_index": index,
        "request_kind": request_kind(request),
        "request_class": type(request).__name__,
        "raw_tcl_accepted": False,
    }


def _gateway_name(request: object) -> str:
    if _is_boundary_action_request(request):
        return "ActionGateway"
    return "FeatureGateway"


def _is_boundary_action_request(request: object) -> bool:
    return isinstance(
        request,
        (
            BoundaryPhysoptRequest,
            BoundaryPhysoptDirectiveRequest,
            BoundaryRegisteredActionRequest,
        ),
    )


def _target_dict(request: BoundaryPhysoptRequest) -> dict[str, Any]:
    return {
        "mode": request.target.mode,
        "group_ids": list(request.target.group_ids),
    }


def _group_ids_from_response(response: PlannerBoundaryResponse) -> list[str]:
    payload = response.payload
    if not isinstance(payload, Mapping):
        return []
    groups = payload.get("candidate_path_groups")
    if isinstance(groups, Sequence) and not isinstance(groups, (str, bytes, bytearray)):
        result = []
        for group in groups:
            if isinstance(group, Mapping):
                group_id = group.get("candidate_group_id") or group.get("group_id")
                if isinstance(group_id, str) and group_id:
                    result.append(group_id)
        if result:
            return result
    for key in ("candidate_group_id", "group_id", "id"):
        value = payload.get(key)
        if isinstance(value, str) and value:
            return [value]
    group = payload.get("group")
    if isinstance(group, Mapping):
        for key in ("candidate_group_id", "group_id", "id"):
            value = group.get(key)
            if isinstance(value, str) and value:
                return [value]
    return []


def _hold_slack_from_group_payload(payload: object) -> float | None:
    if not isinstance(payload, Mapping):
        return None
    for container_name in ("group_timing", "worst_path"):
        container = payload.get(container_name)
        if not isinstance(container, Mapping):
            continue
        value = container.get("hold_slack_min_ns")
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return float(value)
    return None


def _compact_group_payload_proof(payload: object) -> dict[str, Any]:
    if not isinstance(payload, Mapping):
        return {}
    required_top_keys = (
        "candidate_group_id",
        "worst_path",
        "worst_path_geometry",
        "worst_path_routing",
        "group",
        "group_timing",
        "group_geometry",
        "group_routing",
    )
    removed_top_keys = {
        "schema_version",
        "iteration",
        "criticality_rank",
        "path_group",
        "route_branches",
        "route_branches_partial",
        "fanout",
        "congestion_and_pressure_overlap",
    }
    proof = {
        "candidate_group_id": payload.get("candidate_group_id"),
        "top_level_keys": list(payload.keys()),
        "required_top_level_keys_present": all(key in payload for key in required_top_keys),
        "removed_top_level_keys_absent": not bool(removed_top_keys.intersection(payload.keys())),
        "worst_path_hold_slack_present": _nested_number_present(
            payload,
            "worst_path",
            "hold_slack_min_ns",
        ),
        "group_timing_hold_slack_present": _nested_number_present(
            payload,
            "group_timing",
            "hold_slack_min_ns",
        ),
        "setup_clock_skew_present": _nested_number_present(
            payload,
            "worst_path",
            "setup_clock_skew_ns",
        )
        and _nested_number_present(payload, "group_timing", "setup_clock_skew_ns"),
        "route_pressure_absent": not _contains_key(
            payload,
            {
                "congestion_and_pressure_overlap",
                "rapidwright_pressure",
                "route_pressure",
            },
        ),
        "worst_path_geometry_present": isinstance(
            payload.get("worst_path_geometry"),
            Mapping,
        ),
        "worst_path_routing_present": isinstance(
            payload.get("worst_path_routing"),
            Mapping,
        ),
    }
    return proof


def _nested_number_present(
    payload: Mapping[str, Any],
    container_name: str,
    field_name: str,
) -> bool:
    container = payload.get(container_name)
    if not isinstance(container, Mapping):
        return False
    value = container.get(field_name)
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _contains_key(value: object, keys: set[str]) -> bool:
    if isinstance(value, Mapping):
        return any(key in keys for key in value) or any(
            _contains_key(child, keys) for child in value.values()
        )
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return any(_contains_key(child, keys) for child in value)
    return False


def _response_error_summary(response: PlannerBoundaryResponse) -> str:
    if not response.errors:
        return "planner-boundary request failed"
    return "; ".join(error.message for error in response.errors)
