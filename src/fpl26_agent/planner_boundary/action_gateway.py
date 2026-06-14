from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from fpl26_agent.actions.base import ActionSpec
from fpl26_agent.planner_boundary.feature_gateway import FeatureProviderProtocol
from fpl26_agent.planner_boundary.physopt_actions import (
    BoundaryActionValidationError,
    translate_physopt_request,
)
from fpl26_agent.planner_boundary.requests import (
    BoundaryRegisteredActionRequest,
    BoundaryPhysoptDirectiveRequest,
    BoundaryPhysoptRequest,
    request_kind,
)
from fpl26_agent.planner_boundary.responses import PlannerBoundaryResponse
from fpl26_agent.planning.base import PlannedAction
from fpl26_agent.recipes.physopt_timing_constraint import (
    TEMPORARY_SETUP_WNS_TARGET_PARAM,
)
from fpl26_agent.types import ActionId


class ActionRegistryProtocol(Protocol):
    def validate_action_id(self, action_id: str) -> None: ...
    def get_spec(self, action_id: str) -> ActionSpec: ...
    def get_action(self, action_id: str) -> object: ...
    def validate_params(self, action_id: str, params: Mapping[str, Any]) -> None: ...


@dataclass(frozen=True)
class ActionGateway:
    feature_provider: FeatureProviderProtocol
    action_registry: ActionRegistryProtocol

    def handle(self, request: object) -> PlannerBoundaryResponse:
        if isinstance(request, BoundaryPhysoptRequest):
            return self.prepare_physopt(request)
        if isinstance(request, BoundaryPhysoptDirectiveRequest):
            return self.prepare_physopt_directive(request)
        if isinstance(request, BoundaryRegisteredActionRequest):
            return self.prepare_registered_action(request)
        return PlannerBoundaryResponse.failure(
            kind="unsupported_request",
            request_kind=request_kind(request),
            code="unsupported_request",
            message=f"unsupported planner-boundary action request {type(request).__name__}",
        )

    def prepare_physopt(
        self,
        request: BoundaryPhysoptRequest,
    ) -> PlannerBoundaryResponse:
        try:
            spec = self._validated_physopt_spec(request.action_id)
            params = translate_physopt_request(
                request=request,
                feature_provider=self.feature_provider,
            )
            self.action_registry.validate_params(request.action_id, params)
        except BoundaryActionValidationError as exc:
            return _failure(request, exc.code, exc.message, field=exc.field)
        except ValueError as exc:
            code = _validation_error_code(str(exc))
            return _failure(
                request,
                code,
                str(exc),
                field="params" if code == "invalid_action_params" else "action_id",
            )
        except KeyError as exc:
            return _failure(
                request,
                "non_executable_action",
                str(exc),
                field="action_id",
            )

        planned_action = PlannedAction(
            action_id=request.action_id,
            params=params,
            rationale=request.rationale,
            source="planner_boundary",
        )
        return PlannerBoundaryResponse.success(
            kind="planned_action",
            request_kind=BoundaryPhysoptRequest.kind,
            payload={
                "planned_action": planned_action.to_json_dict(),
                "action": spec.compact_dict(),
                "target": {
                    "mode": request.target.mode,
                    "group_ids": list(request.target.group_ids),
                },
                "options": list(request.options),
                TEMPORARY_SETUP_WNS_TARGET_PARAM: (
                    request.temporary_setup_wns_target_ns
                ),
            },
            evidence_refs=request.evidence_refs,
            planned_action=planned_action,
        )

    def prepare_physopt_directive(
        self,
        request: BoundaryPhysoptDirectiveRequest,
    ) -> PlannerBoundaryResponse:
        try:
            spec = self._validated_physopt_directive_spec(request.action_id)
            params = {"directive": request.directive}
            if request.temporary_setup_wns_target_ns is not None:
                params[TEMPORARY_SETUP_WNS_TARGET_PARAM] = (
                    request.temporary_setup_wns_target_ns
                )
            self.action_registry.validate_params(request.action_id, params)
        except BoundaryActionValidationError as exc:
            return _failure(request, exc.code, exc.message, field=exc.field)
        except ValueError as exc:
            code = _validation_error_code(str(exc))
            return _failure(
                request,
                code,
                str(exc),
                field="params" if code == "invalid_action_params" else "action_id",
            )
        except KeyError as exc:
            return _failure(
                request,
                "non_executable_action",
                str(exc),
                field="action_id",
            )

        planned_action = PlannedAction(
            action_id=request.action_id,
            params=params,
            rationale=request.rationale,
            source="planner_boundary",
        )
        return PlannerBoundaryResponse.success(
            kind="planned_action",
            request_kind=BoundaryPhysoptDirectiveRequest.kind,
            payload={
                "planned_action": planned_action.to_json_dict(),
                "action": spec.compact_dict(),
                "directive": request.directive,
                TEMPORARY_SETUP_WNS_TARGET_PARAM: (
                    request.temporary_setup_wns_target_ns
                ),
            },
            evidence_refs=request.evidence_refs,
            planned_action=planned_action,
        )

    def prepare_registered_action(
        self,
        request: BoundaryRegisteredActionRequest,
    ) -> PlannerBoundaryResponse:
        try:
            self.action_registry.validate_action_id(request.action_id)
            spec = self.action_registry.get_spec(request.action_id)
            if not spec.executable:
                raise KeyError(f"action {request.action_id!r} is not executable")
            self.action_registry.get_action(request.action_id)
            params = dict(request.params)
            self.action_registry.validate_params(request.action_id, params)
        except ValueError as exc:
            code = _validation_error_code(str(exc))
            return _failure(
                request,
                code,
                str(exc),
                field="params" if code == "invalid_action_params" else "action_id",
            )
        except KeyError as exc:
            return _failure(
                request,
                "non_executable_action",
                str(exc),
                field="action_id",
            )

        planned_action = PlannedAction(
            action_id=request.action_id,
            params=params,
            rationale=request.rationale,
            source="planner_boundary",
        )
        return PlannerBoundaryResponse.success(
            kind="planned_action",
            request_kind=BoundaryRegisteredActionRequest.kind,
            payload={
                "planned_action": planned_action.to_json_dict(),
                "action": spec.compact_dict(),
            },
            evidence_refs=request.evidence_refs,
            planned_action=planned_action,
        )

    def _validated_physopt_spec(self, action_id: str) -> ActionSpec:
        if action_id != ActionId.PHYSOPT_DESIGN.value:
            raise BoundaryActionValidationError(
                code="unsupported_physopt_action",
                message="planner-boundary physopt requests must use 'physopt.design'",
                field="action_id",
            )
        try:
            self.action_registry.validate_action_id(action_id)
        except ValueError as exc:
            raise BoundaryActionValidationError(
                code="unknown_action_id",
                message=str(exc),
                field="action_id",
            ) from exc
        spec = self.action_registry.get_spec(action_id)
        if not spec.executable:
            raise BoundaryActionValidationError(
                code="non_executable_action",
                message=f"action {action_id!r} is not executable",
                field="action_id",
            )
        if "physopt" not in set(spec.tags):
            raise BoundaryActionValidationError(
                code="non_physopt_action",
                message=f"action {action_id!r} is not a physopt action",
                field="action_id",
            )
        self.action_registry.get_action(action_id)
        return spec

    def _validated_physopt_directive_spec(self, action_id: str) -> ActionSpec:
        if action_id != ActionId.PHYSOPT_DIRECTIVE.value:
            raise BoundaryActionValidationError(
                code="unsupported_physopt_action",
                message="planner-boundary directive requests must use 'physopt.directive'",
                field="action_id",
            )
        try:
            self.action_registry.validate_action_id(action_id)
        except ValueError as exc:
            raise BoundaryActionValidationError(
                code="unknown_action_id",
                message=str(exc),
                field="action_id",
            ) from exc
        spec = self.action_registry.get_spec(action_id)
        if not spec.executable:
            raise BoundaryActionValidationError(
                code="non_executable_action",
                message=f"action {action_id!r} is not executable",
                field="action_id",
            )
        if "physopt" not in set(spec.tags):
            raise BoundaryActionValidationError(
                code="non_physopt_action",
                message=f"action {action_id!r} is not a physopt action",
                field="action_id",
            )
        self.action_registry.get_action(action_id)
        return spec


def _failure(
    request: object,
    code: str,
    message: str,
    *,
    field: str | None = None,
) -> PlannerBoundaryResponse:
    return PlannerBoundaryResponse.failure(
        kind="validation_error",
        request_kind=request_kind(request),
        code=code,
        message=message,
        field=field,
    )


def _validation_error_code(message: str) -> str:
    if message.startswith("Unknown action_id"):
        return "unknown_action_id"
    if "Invalid params" in message:
        return "invalid_action_params"
    return "invalid_action_request"
