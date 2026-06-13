from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from fpl26_agent.actions.base import Action, ActionSpec, ActionToolContract
from fpl26_agent.actions.local_physical_recipes import (
    build_local_physical_action_specs,
    build_local_physical_actions,
)
from fpl26_agent.actions.physopt import (
    build_physopt_action_specs,
    build_physopt_actions,
)
from fpl26_agent.actions.presets import ActionPreset, build_action_presets
from fpl26_agent.types import ActionId, EquivalenceMode


class ActionRegistry:
    def __init__(
        self,
        specs: Iterable[ActionSpec],
        *,
        actions: Iterable[Action] = (),
    ) -> None:
        ordered = tuple(specs)
        by_id: dict[str, ActionSpec] = {}
        for spec in ordered:
            if spec.action_id in by_id:
                raise ValueError(f"Duplicate action spec: {spec.action_id}")
            by_id[spec.action_id] = spec
        action_by_id: dict[str, Action] = {}
        for action in actions:
            action_id = action.spec.action_id
            if action_id not in by_id:
                raise ValueError(f"Executable action has no registered spec: {action_id}")
            if action_id in action_by_id:
                raise ValueError(f"Duplicate executable action: {action_id}")
            action_by_id[action_id] = action
        self._specs = ordered
        self._by_id = by_id
        self._actions_by_id = action_by_id

    def get(self, action_id: str) -> ActionSpec:
        return self.get_spec(action_id)

    def get_spec(self, action_id: str) -> ActionSpec:
        spec = self.maybe_get(action_id)
        if spec is None:
            raise KeyError(f"Unknown action_id: {action_id}")
        return spec

    def maybe_get(self, action_id: str) -> ActionSpec | None:
        return self._by_id.get(action_id)

    def all_specs(self) -> tuple[ActionSpec, ...]:
        return self._specs

    def get_action(self, action_id: str) -> Action:
        self.validate_action_id(action_id)
        action = self._actions_by_id.get(action_id)
        if action is None:
            raise KeyError(f"Action is metadata-only or unsupported by runtime loop: {action_id}")
        return action

    def maybe_get_action(self, action_id: str) -> Action | None:
        return self._actions_by_id.get(action_id)

    def validate_action_id(self, action_id: str) -> None:
        if not isinstance(action_id, str) or not action_id:
            raise ValueError("action_id must be a non-empty string")
        if action_id not in self._by_id:
            raise ValueError(f"Unknown action_id: {action_id}")

    def validate_params(self, action_id: str, params: Mapping[str, Any]) -> None:
        if not isinstance(params, Mapping):
            raise ValueError(f"Action params must be a mapping: {action_id}")
        spec = self.get_spec(action_id)
        try:
            Draft202012Validator(dict(spec.params_schema)).validate(dict(params))
        except ValidationError as exc:
            path = ".".join(str(part) for part in exc.absolute_path)
            suffix = f" at {path}" if path else ""
            raise ValueError(f"Invalid params for {action_id}{suffix}: {exc.message}") from exc

    def compact_specs(self) -> tuple[dict[str, Any], ...]:
        return tuple(spec.compact_dict() for spec in self._specs)


def build_default_action_registry(
    action_presets_path: str | Path | None = None,
    *,
    include_metadata_only: bool = False,
) -> ActionRegistry:
    presets = build_action_presets(action_presets_path)
    presets_by_id = {entry.action_id: entry for entry in presets}
    physopt_specs = build_physopt_action_specs(presets_by_id)
    local_physical_specs = build_local_physical_action_specs(presets_by_id)
    specs = [*physopt_specs, *local_physical_specs]
    actions = [
        *build_physopt_actions(physopt_specs, presets_by_id),
        *build_local_physical_actions(local_physical_specs, presets_by_id),
    ]
    first_class_ids = {spec.action_id for spec in specs}
    if include_metadata_only:
        specs.extend(
            _metadata_only_spec(entry)
            for entry in presets
            if entry.action_id not in first_class_ids
        )
    return ActionRegistry(specs, actions=actions)


def _metadata_only_spec(entry: ActionPreset) -> ActionSpec:
    return ActionSpec(
        action_id=entry.action_id,
        name=_display_name(entry.action_id),
        description=_metadata_only_description(entry.action_id),
        params_schema={
            "type": "object",
            "additionalProperties": True,
        },
        tool_contract=_tool_contract_for(entry.action_id),
        equivalence_mode=entry.equivalence_mode,
        estimated_runtime_sec=entry.estimated_runtime_sec,
        tags=_tags_for(entry.action_id),
        preset_ref=entry.preset_ref,
        executable=False,
    )


def _display_name(action_id: str) -> str:
    return " ".join(part.capitalize() for part in action_id.replace("_", ".").split("."))


def _metadata_only_description(action_id: str) -> str:
    return (
        "Metadata-only preset entry. This action is not executable by the "
        "runtime loop until an Action wrapper is registered."
    )


def _tool_contract_for(action_id: str) -> ActionToolContract:
    if action_id in {
        ActionId.REROUTE_HOT_BRANCH.value,
        ActionId.REROUTE_SHARED_SUBPATH.value,
        ActionId.REPLICATE_CLUSTERED_SMALL.value,
        ActionId.REPLICATE_CLUSTERED_MEDIUM.value,
        ActionId.MOVE_DETOUR_GUIDED.value,
        ActionId.MOVE_DETOUR_GUIDED_FENCE_AWARE.value,
    }:
        return ActionToolContract(
            requires_vivado=True,
            requires_rapidwright=True,
            mutates_vivado=True,
            mutates_rapidwright=True,
            candidate_source="vivado",
        )
    if action_id in {
        ActionId.BLOCKREG_DSP.value,
        ActionId.BLOCKREG_BRAM.value,
        ActionId.BLOCKREG_URAM.value,
    }:
        return ActionToolContract(
            requires_vivado=True,
            requires_rapidwright=True,
            mutates_vivado=True,
            mutates_rapidwright=True,
            candidate_source="vivado",
        )
    if action_id in {
        ActionId.PBLOCK_LOCAL_REPACK.value,
        ActionId.CLOCKOPT_ONCE.value,
        ActionId.TIGHTEN_CLOCK_BOOTSTRAP.value,
    }:
        return ActionToolContract(
            requires_vivado=True,
            requires_rapidwright=False,
            mutates_vivado=True,
            mutates_rapidwright=False,
            candidate_source="vivado",
        )
    return ActionToolContract(
        requires_vivado=True,
        requires_rapidwright=True,
        mutates_vivado=True,
        mutates_rapidwright=True,
        candidate_source="unknown",
    )


def _tags_for(action_id: str) -> tuple[str, ...]:
    tags = ["metadata_only"]
    if action_id.startswith("reroute."):
        tags.extend(("vivado", "rapidwright", "reroute"))
    elif action_id.startswith("replicate."):
        tags.extend(("vivado", "rapidwright", "replication"))
    elif action_id.startswith("move."):
        tags.extend(("vivado", "rapidwright", "movement"))
    elif action_id.startswith(("blockreg.", "pblock.", "clockopt.", "tighten_clock.")):
        tags.append("vivado")
    return tuple(tags)


def equivalence_mode_value(value: EquivalenceMode | str) -> str:
    if isinstance(value, EquivalenceMode):
        return value.value
    return value
