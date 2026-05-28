from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from fpl26_agent.planning.base import PlannedAction


PLANNER_BOUNDARY_RESPONSE_SCHEMA_VERSION = "planner_boundary_response_v1"


@dataclass(frozen=True)
class PlannerBoundaryErrorDetail:
    code: str
    message: str
    field: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.code, str) or not self.code.strip():
            raise ValueError("code must be a non-empty string")
        if not isinstance(self.message, str) or not self.message.strip():
            raise ValueError("message must be a non-empty string")
        if self.field is not None and not isinstance(self.field, str):
            raise ValueError("field must be a string when provided")

    def to_json_dict(self) -> dict[str, Any]:
        payload = {"code": self.code, "message": self.message}
        if self.field is not None:
            payload["field"] = self.field
        return payload


@dataclass(frozen=True)
class PlannerBoundaryResponse:
    kind: str
    ok: bool
    schema_version: str = PLANNER_BOUNDARY_RESPONSE_SCHEMA_VERSION
    payload: Mapping[str, Any] | None = None
    evidence_refs: tuple[str, ...] = ()
    cache_status: Mapping[str, Any] | None = None
    errors: tuple[PlannerBoundaryErrorDetail, ...] = ()
    request_kind: str | None = None
    planned_action: PlannedAction | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.kind, str) or not self.kind.strip():
            raise ValueError("kind must be a non-empty string")
        if not isinstance(self.schema_version, str) or not self.schema_version.strip():
            raise ValueError("schema_version must be a non-empty string")
        if not isinstance(self.ok, bool):
            raise ValueError("ok must be a boolean")
        if self.payload is not None and not isinstance(self.payload, Mapping):
            raise ValueError("payload must be a mapping when provided")
        if not isinstance(self.evidence_refs, tuple) or any(
            not isinstance(ref, str) or not ref for ref in self.evidence_refs
        ):
            raise ValueError("evidence_refs must be a tuple of non-empty strings")
        if self.cache_status is not None and not isinstance(self.cache_status, Mapping):
            raise ValueError("cache_status must be a mapping when provided")
        if not isinstance(self.errors, tuple) or any(
            not isinstance(error, PlannerBoundaryErrorDetail) for error in self.errors
        ):
            raise ValueError("errors must be PlannerBoundaryErrorDetail objects")
        if self.request_kind is not None and not isinstance(self.request_kind, str):
            raise ValueError("request_kind must be a string when provided")
        if self.planned_action is not None and not isinstance(
            self.planned_action,
            PlannedAction,
        ):
            raise ValueError("planned_action must be a PlannedAction when provided")

    @classmethod
    def success(
        cls,
        *,
        kind: str,
        payload: Mapping[str, Any] | None,
        request_kind: str,
        evidence_refs: Sequence[str] = (),
        cache_status: Mapping[str, Any] | None = None,
        planned_action: PlannedAction | None = None,
    ) -> PlannerBoundaryResponse:
        return cls(
            kind=kind,
            ok=True,
            payload=_copy_json_like(payload) if payload is not None else None,
            evidence_refs=tuple(evidence_refs),
            cache_status=(
                _copy_json_like(cache_status) if cache_status is not None else None
            ),
            request_kind=request_kind,
            planned_action=planned_action,
        )

    @classmethod
    def failure(
        cls,
        *,
        kind: str,
        request_kind: str,
        code: str,
        message: str,
        field: str | None = None,
    ) -> PlannerBoundaryResponse:
        return cls(
            kind=kind,
            ok=False,
            errors=(
                PlannerBoundaryErrorDetail(
                    code=code,
                    message=message,
                    field=field,
                ),
            ),
            request_kind=request_kind,
        )

    def to_json_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "kind": self.kind,
            "schema_version": self.schema_version,
            "ok": self.ok,
            "payload": _copy_json_like(self.payload) if self.payload is not None else None,
            "evidence_refs": list(self.evidence_refs),
            "cache_status": (
                _copy_json_like(self.cache_status)
                if self.cache_status is not None
                else None
            ),
            "errors": [error.to_json_dict() for error in self.errors],
        }
        if self.request_kind is not None:
            payload["request_kind"] = self.request_kind
        if self.planned_action is not None:
            payload["planned_action"] = self.planned_action.to_json_dict()
        return payload


def _copy_json_like(value: Any) -> Any:
    return deepcopy(value)
