from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from fpl26_agent.planning.base import PlannedAction, PlannerDecision, PlanningRequest
from fpl26_agent.types import ActionId


class ScriptedPlanner:
    def __init__(self, actions: Iterable[PlannedAction | Mapping[str, Any]]) -> None:
        self._actions = tuple(_coerce_action(action) for action in actions)
        self._index = 0

    @classmethod
    def from_manifest_actions(cls, actions: object) -> ScriptedPlanner:
        if not isinstance(actions, list):
            raise ValueError("Scripted planner actions must be a list")
        return cls(actions)

    def choose(self, request: PlanningRequest) -> PlannerDecision:
        if self._index >= len(self._actions):
            return PlannerDecision.stop("script_exhausted")
        action = self._actions[self._index]
        self._index += 1
        action = _with_default_physopt_target(action, request)
        return PlannerDecision.choose_action(action, reason=action.rationale)


def _coerce_action(value: PlannedAction | Mapping[str, Any]) -> PlannedAction:
    if isinstance(value, PlannedAction):
        return value
    if not isinstance(value, Mapping):
        raise ValueError("Scripted planner action must be a mapping")
    action_id = value.get("action_id")
    if not isinstance(action_id, str) or not action_id:
        raise ValueError("Scripted planner action requires a non-empty string action_id")
    params = value.get("params", {})
    if not isinstance(params, Mapping):
        raise ValueError(f"Scripted planner params must be a mapping: {action_id}")
    rationale = value.get("rationale", "")
    if not isinstance(rationale, str):
        raise ValueError(f"Scripted planner rationale must be a string: {action_id}")
    source = value.get("source", "scripted")
    if not isinstance(source, str) or not source:
        raise ValueError(f"Scripted planner source must be a non-empty string: {action_id}")
    return PlannedAction(
        action_id=action_id,
        params=dict(params),
        rationale=rationale,
        source=source,
    )


def _with_default_physopt_target(
    action: PlannedAction,
    request: PlanningRequest,
) -> PlannedAction:
    if action.action_id not in {
        ActionId.PHYSOPT_RUNTIME.value,
        ActionId.PHYSOPT_EXPLORE.value,
    }:
        return action
    params = dict(action.params)
    if params.get("target_path_group_ids"):
        return action
    group_id = _current_most_critical_group_id(request.feature_snapshot)
    if group_id is None:
        return action
    params["target_path_group_ids"] = [group_id]
    return PlannedAction(
        action_id=action.action_id,
        params=params,
        rationale=action.rationale,
        source=action.source,
    )


def _current_most_critical_group_id(snapshot: Mapping[str, Any] | None) -> str | None:
    if not isinstance(snapshot, Mapping):
        return None
    candidate_snapshot = snapshot.get("candidate_path_group_snapshot")
    if not isinstance(candidate_snapshot, Mapping):
        return None
    group_id = candidate_snapshot.get("current_most_critical_group_id")
    return group_id if isinstance(group_id, str) and group_id else None
