from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class PlanningRequest:
    iteration_index: int
    benchmark_id: str | None = None
    scenario_id: str | None = None
    feature_snapshot: Mapping[str, Any] | None = None
    snapshot_summary: Mapping[str, Any] | None = None
    planning_context: Mapping[str, Any] | None = None
    current_metrics: Mapping[str, Any] | None = None
    action_specs: tuple[Mapping[str, Any], ...] = ()
    previous_attempts: tuple[Mapping[str, Any], ...] = ()
    remaining_seconds: float | None = None
    feature_provider: Any | None = field(default=None, repr=False, compare=False)

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "iteration_index": self.iteration_index,
            "benchmark_id": self.benchmark_id,
            "scenario_id": self.scenario_id,
            "feature_snapshot": None if self.feature_snapshot is None else dict(self.feature_snapshot),
            "snapshot_summary": None if self.snapshot_summary is None else dict(self.snapshot_summary),
            "planning_context": (
                None if self.planning_context is None else dict(self.planning_context)
            ),
            "current_metrics": None if self.current_metrics is None else dict(self.current_metrics),
            "action_specs": [dict(spec) for spec in self.action_specs],
            "previous_attempts": [dict(attempt) for attempt in self.previous_attempts],
            "remaining_seconds": self.remaining_seconds,
        }


@dataclass(frozen=True)
class PlannedAction:
    action_id: str
    params: Mapping[str, Any] = field(default_factory=dict)
    rationale: str = ""
    source: str = "scripted"

    def __post_init__(self) -> None:
        if not isinstance(self.action_id, str) or not self.action_id:
            raise ValueError("PlannedAction.action_id must be a non-empty string")
        if not isinstance(self.params, Mapping):
            raise ValueError("PlannedAction.params must be a mapping")
        if not isinstance(self.rationale, str):
            raise ValueError("PlannedAction.rationale must be a string")
        if not isinstance(self.source, str) or not self.source:
            raise ValueError("PlannedAction.source must be a non-empty string")

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "action_id": self.action_id,
            "params": dict(self.params),
            "rationale": self.rationale,
            "source": self.source,
        }


@dataclass(frozen=True)
class PlannerDecision:
    kind: str
    action: PlannedAction | None = None
    reason: str = ""
    raw_response: Mapping[str, Any] | None = None

    def __post_init__(self) -> None:
        if self.kind not in {"action", "stop", "invalid"}:
            raise ValueError("PlannerDecision.kind must be one of: action, stop, invalid")
        if self.kind == "action" and self.action is None:
            raise ValueError("PlannerDecision.action is required for action decisions")
        if self.kind != "action" and self.action is not None:
            raise ValueError("PlannerDecision.action is only valid for action decisions")
        if not isinstance(self.reason, str):
            raise ValueError("PlannerDecision.reason must be a string")
        if self.raw_response is not None and not isinstance(self.raw_response, Mapping):
            raise ValueError("PlannerDecision.raw_response must be a mapping when provided")

    @classmethod
    def choose_action(
        cls,
        action: PlannedAction,
        *,
        reason: str | None = None,
        raw_response: Mapping[str, Any] | None = None,
    ) -> PlannerDecision:
        return cls(
            kind="action",
            action=action,
            reason=action.rationale if reason is None else reason,
            raw_response=raw_response,
        )

    @classmethod
    def stop(
        cls,
        reason: str,
        *,
        raw_response: Mapping[str, Any] | None = None,
    ) -> PlannerDecision:
        return cls(kind="stop", reason=reason, raw_response=raw_response)

    @classmethod
    def invalid(
        cls,
        reason: str,
        *,
        raw_response: Mapping[str, Any] | None = None,
    ) -> PlannerDecision:
        return cls(kind="invalid", reason=reason, raw_response=raw_response)

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "action": None if self.action is None else self.action.to_json_dict(),
            "reason": self.reason,
            "raw_response": None if self.raw_response is None else dict(self.raw_response),
        }


class ActionPlanner(Protocol):
    def choose(self, request: PlanningRequest) -> PlannerDecision:
        ...
