from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import pytest

from fpl26_agent.actions import ActionRegistry, ActionSpec, ActionToolContract
from fpl26_agent.actions.registry import build_default_action_registry
from fpl26_agent.planner_boundary import (
    ActionGateway,
    BoundaryPhysoptRequest,
    PhysoptTarget,
    decode_planner_boundary_request,
)
from fpl26_agent.types import ActionId, EquivalenceMode


def test_global_physopt_request_produces_validated_planned_action() -> None:
    gateway = _gateway()

    response = gateway.prepare_physopt(
        BoundaryPhysoptRequest(
            action_id=ActionId.PHYSOPT_RUNTIME.value,
            target=PhysoptTarget(mode="global"),
            rationale="global smoke",
            evidence_refs=("feature:global",),
        )
    )

    assert response.ok is True
    assert response.kind == "planned_action"
    assert response.planned_action is not None
    assert response.planned_action.action_id == ActionId.PHYSOPT_RUNTIME.value
    assert response.planned_action.params == {}
    assert response.planned_action.rationale == "global smoke"
    assert response.planned_action.source == "planner_boundary"
    assert response.evidence_refs == ("feature:global",)
    payload = response.to_json_dict()
    assert payload["planned_action"]["params"] == {}
    assert "target_path_group_ids" not in payload["planned_action"]["params"]
    assert "vivado_path_groups" not in payload["planned_action"]["params"]
    assert "vivado_tcl" not in payload["planned_action"]["params"]


def test_most_critical_group_translates_to_current_group() -> None:
    provider = RecordingProvider(most_critical_group_id="PG_AUTO_1")
    gateway = _gateway(provider=provider)

    response = gateway.prepare_physopt(
        BoundaryPhysoptRequest(
            action_id=ActionId.PHYSOPT_RUNTIME.value,
            target=PhysoptTarget(mode="most_critical_group"),
        )
    )

    assert response.ok is True
    assert response.planned_action is not None
    assert response.planned_action.params["target_path_group_ids"] == ["PG_AUTO_1"]
    assert provider.calls == [
        "get_most_critical_group_features",
        "get_group_index",
    ]


def test_explicit_groups_validate_and_preserve_order() -> None:
    provider = RecordingProvider()
    registry = RecordingRegistry(build_default_action_registry())
    gateway = _gateway(provider=provider, registry=registry)

    response = gateway.prepare_physopt(
        BoundaryPhysoptRequest(
            action_id=ActionId.PHYSOPT_RUNTIME.value,
            target=PhysoptTarget(
                mode="groups",
                group_ids=("PG_AUTO_2", "PG_AUTO_0"),
            ),
        )
    )

    assert response.ok is True
    assert response.planned_action is not None
    assert response.planned_action.params["target_path_group_ids"] == [
        "PG_AUTO_2",
        "PG_AUTO_0",
    ]
    assert registry.validated_params == [
        (
            ActionId.PHYSOPT_RUNTIME.value,
            {"target_path_group_ids": ["PG_AUTO_2", "PG_AUTO_0"]},
        )
    ]


def test_unknown_and_duplicate_group_ids_fail_before_planned_action() -> None:
    gateway = _gateway()

    response = gateway.prepare_physopt(
        BoundaryPhysoptRequest(
            action_id=ActionId.PHYSOPT_RUNTIME.value,
            target=PhysoptTarget(mode="groups", group_ids=("PG_AUTO_9",)),
        )
    )

    assert response.ok is False
    assert response.errors[0].code == "unknown_group_id"
    assert response.planned_action is None
    with pytest.raises(ValueError, match="duplicate"):
        PhysoptTarget(mode="groups", group_ids=("PG_AUTO_0", "PG_AUTO_0"))


def test_action_validation_failures_are_structured() -> None:
    gateway = _gateway()

    unknown = gateway.prepare_physopt(
        BoundaryPhysoptRequest(
            action_id="missing.action",
            target=PhysoptTarget(mode="global"),
        )
    )
    assert unknown.ok is False
    assert unknown.errors[0].code == "unknown_action_id"

    metadata = ActionGateway(
        feature_provider=RecordingProvider(),
        action_registry=build_default_action_registry(include_metadata_only=True),
    ).prepare_physopt(
        BoundaryPhysoptRequest(
            action_id=ActionId.MOVE_DETOUR_GUIDED.value,
            target=PhysoptTarget(mode="global"),
        )
    )
    assert metadata.ok is False
    assert metadata.errors[0].code == "non_executable_action"

    non_physopt = ActionGateway(
        feature_provider=RecordingProvider(),
        action_registry=FakeRegistry(
            _spec(action_id="custom.executable", tags=("vivado",), executable=True)
        ),
    ).prepare_physopt(
        BoundaryPhysoptRequest(
            action_id="custom.executable",
            target=PhysoptTarget(mode="global"),
        )
    )
    assert non_physopt.ok is False
    assert non_physopt.errors[0].code == "non_physopt_action"


def test_registry_param_validation_errors_are_preserved() -> None:
    provider = RecordingProvider(
        group_ids=("PG_AUTO_0", "PG_AUTO_1", "PG_AUTO_2", "PG_AUTO_3", "PG_AUTO_4")
    )
    gateway = _gateway(provider=provider)

    response = gateway.prepare_physopt(
        BoundaryPhysoptRequest(
            action_id=ActionId.PHYSOPT_RUNTIME.value,
            target=PhysoptTarget(
                mode="groups",
                group_ids=("PG_AUTO_0", "PG_AUTO_1", "PG_AUTO_2", "PG_AUTO_3", "PG_AUTO_4"),
            ),
        )
    )

    assert response.ok is False
    assert response.errors[0].code == "invalid_action_params"
    assert "too long" in response.errors[0].message or "is too long" in response.errors[0].message


def test_most_critical_group_missing_fails_clearly() -> None:
    response = _gateway(
        provider=RecordingProvider(most_critical_group_id=None)
    ).prepare_physopt(
        BoundaryPhysoptRequest(
            action_id=ActionId.PHYSOPT_RUNTIME.value,
            target=PhysoptTarget(mode="most_critical_group"),
        )
    )

    assert response.ok is False
    assert response.errors[0].code == "missing_most_critical_group"


def test_boundary_request_decoder_rejects_raw_or_internal_action_fields() -> None:
    forbidden_fields = [
        "vivado_tcl",
        "generated_tcl",
        "vivado_path_groups",
        "target_path_group_ids",
        "physopt_mode",
        "physopt_directive",
        "params",
        "checkpoint_path",
    ]

    for field_name in forbidden_fields:
        with pytest.raises(ValueError, match="forbidden|unknown"):
            decode_planner_boundary_request(
                {
                    "kind": "boundary_physopt_request",
                    "action_id": ActionId.PHYSOPT_RUNTIME.value,
                    "target": {"mode": "global"},
                    field_name: "bad",
                }
            )

    request = decode_planner_boundary_request(
        {
            "kind": "propose_physopt",
            "action_id": ActionId.PHYSOPT_RUNTIME.value,
            "target": {"mode": "groups", "group_ids": [" PG_AUTO_0 "]},
            "rationale": "decoded",
            "evidence_refs": ["feature:path_group:PG_AUTO_0"],
        }
    )
    assert isinstance(request, BoundaryPhysoptRequest)
    assert request.target.group_ids == ("PG_AUTO_0",)


def test_physopt_request_classes_validate_target_and_metadata() -> None:
    with pytest.raises(ValueError, match="target.mode"):
        PhysoptTarget(mode="illegal")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="must not be empty"):
        PhysoptTarget(mode="groups")
    with pytest.raises(ValueError, match="must be empty"):
        PhysoptTarget(mode="global", group_ids=("PG_AUTO_0",))
    with pytest.raises(ValueError, match="rationale"):
        BoundaryPhysoptRequest(
            action_id=ActionId.PHYSOPT_RUNTIME.value,
            target=PhysoptTarget(mode="global"),
            rationale=object(),  # type: ignore[arg-type]
        )
    with pytest.raises(ValueError, match="evidence_refs"):
        BoundaryPhysoptRequest(
            action_id=ActionId.PHYSOPT_RUNTIME.value,
            target=PhysoptTarget(mode="global"),
            evidence_refs=("",),
        )


def test_gateway_does_not_prepare_or_execute_action() -> None:
    spec = _spec(
        action_id=ActionId.PHYSOPT_RUNTIME.value,
        tags=("vivado", "physopt"),
        executable=True,
    )
    action = RecordingAction(spec)
    registry = FakeRegistry(spec, action=action)
    gateway = ActionGateway(
        feature_provider=RecordingProvider(),
        action_registry=registry,
    )

    response = gateway.prepare_physopt(
        BoundaryPhysoptRequest(
            action_id=ActionId.PHYSOPT_RUNTIME.value,
            target=PhysoptTarget(mode="global"),
        )
    )

    assert response.ok is True
    assert action.prepare_calls == 0
    assert action.execute_calls == 0


def _gateway(
    *,
    provider: RecordingProvider | None = None,
    registry: Any | None = None,
) -> ActionGateway:
    return ActionGateway(
        feature_provider=provider or RecordingProvider(),
        action_registry=registry or build_default_action_registry(),
    )


class RecordingProvider:
    def __init__(
        self,
        *,
        group_ids: tuple[str, ...] = ("PG_AUTO_0", "PG_AUTO_1", "PG_AUTO_2"),
        most_critical_group_id: str | None = "PG_AUTO_0",
    ) -> None:
        self.group_ids = group_ids
        self.most_critical_group_id = most_critical_group_id
        self.calls: list[str] = []

    def get_group_index(self) -> dict[str, Any]:
        self.calls.append("get_group_index")
        return {
            "candidate_path_groups": [
                {"candidate_group_id": group_id} for group_id in self.group_ids
            ]
        }

    def get_most_critical_group_features(self) -> dict[str, Any] | None:
        self.calls.append("get_most_critical_group_features")
        if self.most_critical_group_id is None:
            return None
        return {"group": {"candidate_group_id": self.most_critical_group_id}}


class RecordingRegistry:
    def __init__(self, wrapped: Any) -> None:
        self.wrapped = wrapped
        self.validated_params: list[tuple[str, dict[str, Any]]] = []

    def validate_action_id(self, action_id: str) -> None:
        self.wrapped.validate_action_id(action_id)

    def get_spec(self, action_id: str) -> ActionSpec:
        return self.wrapped.get_spec(action_id)

    def get_action(self, action_id: str) -> object:
        return self.wrapped.get_action(action_id)

    def validate_params(self, action_id: str, params: Mapping[str, Any]) -> None:
        self.validated_params.append((action_id, dict(params)))
        self.wrapped.validate_params(action_id, params)


class FakeRegistry:
    def __init__(
        self,
        spec: ActionSpec,
        *,
        action: object | None = None,
    ) -> None:
        self.spec = spec
        self.action = action if action is not None else object()

    def validate_action_id(self, action_id: str) -> None:
        if action_id != self.spec.action_id:
            raise ValueError(f"Unknown action_id: {action_id}")

    def get_spec(self, action_id: str) -> ActionSpec:
        self.validate_action_id(action_id)
        return self.spec

    def get_action(self, action_id: str) -> object:
        self.validate_action_id(action_id)
        if not self.spec.executable:
            raise KeyError(f"Action is metadata-only or unsupported by runtime loop: {action_id}")
        return self.action

    def validate_params(self, action_id: str, params: Mapping[str, Any]) -> None:
        self.validate_action_id(action_id)


class RecordingAction:
    def __init__(self, spec: ActionSpec) -> None:
        self._spec = spec
        self.prepare_calls = 0
        self.execute_calls = 0

    @property
    def spec(self) -> ActionSpec:
        return self._spec

    def prepare(self, **_: Any) -> None:
        self.prepare_calls += 1

    def execute(self, _: Any) -> None:
        self.execute_calls += 1


def _spec(
    *,
    action_id: str,
    tags: tuple[str, ...],
    executable: bool,
) -> ActionSpec:
    return ActionSpec(
        action_id=action_id,
        name="Unit Action",
        description="Unit action.",
        params_schema={"type": "object", "additionalProperties": True},
        tool_contract=ActionToolContract(
            requires_vivado=False,
            requires_rapidwright=False,
            mutates_vivado=False,
            mutates_rapidwright=False,
            candidate_source="none",
        ),
        equivalence_mode=EquivalenceMode.NOT_RUN,
        tags=tags,
        executable=executable,
    )
