from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from fpl26_agent.actions.base import (
    ActionExecutionRequest,
    ActionExecutionResult,
    ActionSpec,
    ActionToolContract,
    PreparedAction,
)
from fpl26_agent.actions.presets import ActionPreset
from fpl26_agent.recipes.base import RecipeExecutionRequest, RecipeExecutionResult
from fpl26_agent.recipes.detour_move_menu import (
    DETOUR_MOVE_PROFILES,
    DETOUR_MOVE_ROUTE_MODES,
    DetourMoveMenuRecipe,
)
from fpl26_agent.recipes.hardblock_lut_ff_clone import (
    HARDBLOCK_LUT_FF_CLONE_FAMILIES,
    HARDBLOCK_LUT_FF_CLONE_ROUTE_MODES,
    HARDBLOCK_LUT_FF_CLONE_SCOPES,
    HardblockLutFfCloneRecipe,
)
from fpl26_agent.recipes.hardblock_interface_reroute import (
    HARDBLOCK_INTERFACE_REROUTE_ROUTE_MODES,
    HardblockInterfaceRerouteRecipe,
)
from fpl26_agent.recipes.hardblock_neighbour_repair import HardblockNeighbourRepairRecipe
from fpl26_agent.recipes.local_physical_common import (
    HARDBLOCK_NEIGHBOUR_PLACEMENT_DIRECTIVES,
    HARDBLOCK_NEIGHBOUR_ROUTE_MODES,
    HARDBLOCK_NEIGHBOUR_SCOPE_PROFILES,
    LOCAL_PLACEMENT_DIRECTIVES,
    LOCAL_REPLACE_CELL_SCOPES,
    LOCAL_REPLACE_SCOPE_PROFILES,
    LOCAL_ROUTE_MODES,
)
from fpl26_agent.recipes.local_replace import LocalReplaceRecipe
from fpl26_agent.recipes.load_split import (
    LOAD_SPLIT_FAMILIES,
    LOAD_SPLIT_ROUTE_MODES,
    LoadSplitRecipe,
)
from fpl26_agent.recipes.physopt_directive import PHYSOPT_ACCEPTED_DIRECTIVE_NAMES
from fpl26_agent.recipes.route_region_repair import (
    ROUTE_REGION_RIPUP_MODES,
    ROUTE_REGION_ROUTE_MODES,
    RouteRegionRepairRecipe,
)
from fpl26_agent.types import ActionId, EquivalenceMode


_LOCAL_PHYSICAL_CONTRACT = ActionToolContract(
    requires_vivado=True,
    requires_rapidwright=True,
    mutates_vivado=True,
    mutates_rapidwright=False,
    candidate_source="vivado",
)

_LOAD_SPLIT_CONTRACT = ActionToolContract(
    requires_vivado=True,
    requires_rapidwright=True,
    mutates_vivado=True,
    mutates_rapidwright=True,
    candidate_source="vivado",
)


def build_local_physical_action_specs(
    presets: Mapping[str, Any] | None = None,
) -> tuple[ActionSpec, ...]:
    presets = presets or {}
    specs = [_local_replace_spec(presets=presets)]
    if ActionId.LOAD_SPLIT.value in presets:
        specs.append(_load_split_spec(presets=presets))
    if ActionId.HARDBLOCK_LUT_FF_CLONE.value in presets:
        specs.append(_hardblock_lut_ff_clone_spec(presets=presets))
    if ActionId.HARDBLOCK_NEIGHBOUR_REPAIR.value in presets:
        specs.append(_hardblock_neighbour_repair_spec(presets=presets))
    if ActionId.DETOUR_MOVE_MENU.value in presets:
        specs.append(_detour_move_menu_spec(presets=presets))
    if ActionId.ROUTE_REGION_REPAIR.value in presets:
        specs.append(_route_region_repair_spec(presets=presets))
    if ActionId.HARDBLOCK_INTERFACE_REROUTE.value in presets:
        specs.append(_hardblock_interface_reroute_spec(presets=presets))
    return tuple(specs)


def build_local_physical_actions(
    specs: tuple[ActionSpec, ...],
    presets: Mapping[str, ActionPreset],
) -> tuple["LocalPhysicalAction", ...]:
    actions: list[LocalPhysicalAction] = []
    for spec in specs:
        preset = presets.get(spec.action_id)
        if preset is None:
            continue
        actions.append(
            LocalPhysicalAction(
                spec=spec,
                action_preset=preset,
                recipe=_recipe_for_action(spec.action_id),
            )
        )
    return tuple(actions)


class LocalPhysicalAction:
    def __init__(
        self,
        *,
        spec: ActionSpec,
        action_preset: ActionPreset,
        recipe: Any,
    ) -> None:
        if spec.action_id != action_preset.action_id:
            raise ValueError("LocalPhysicalAction spec and action preset must match")
        self._spec = spec
        self._action_preset = action_preset
        self._recipe = recipe

    @property
    def spec(self) -> ActionSpec:
        return self._spec

    @property
    def tool_contract(self) -> ActionToolContract:
        return self._spec.tool_contract

    def prepare(
        self,
        *,
        params: Mapping[str, Any] | None = None,
        rationale: str | None = None,
        source: str | None = None,
    ) -> PreparedAction:
        planner_params = dict(params or {})
        _validate_params(self._spec, planner_params)
        effective_params = {
            **dict(self._action_preset.params),
            **planner_params,
        }
        _validate_params(self._spec, effective_params)
        return PreparedAction(
            spec=self._spec,
            action_id=self._spec.action_id,
            params=effective_params,
            attempt_key=_attempt_key(
                action_id=self._spec.action_id,
                params=effective_params,
            ),
            rationale=rationale,
            metadata={
                "source": source,
                "planner_params": planner_params,
                "preset_ref": self._action_preset.preset_ref,
                "estimated_runtime_sec": self._action_preset.estimated_runtime_sec,
            },
        )

    def execute(self, request: ActionExecutionRequest) -> ActionExecutionResult:
        entry = replace(
            self._action_preset,
            params=dict(request.prepared.params),
        )
        recipe_result = self._recipe.execute(
            RecipeExecutionRequest(
                candidate_id=_candidate_id(request),
                iteration=request.iteration_index,
                catalog_entry=entry,
                snapshot=request.measurement_before,
                scratch_checkpoint_path=request.candidate_path,
                contest_clock=request.context.contest_clock,
                vivado_session=request.vivado_session,
                rw_worker=request.rw_worker,
                critical_paths=request.critical_paths,
                open_checkpoint_before_execution=False,
                policy_thresholds=request.policy_thresholds,
                source_checkpoint_identity=request.source_checkpoint_identity,
                artifact_dir=request.artifact_dir,
            )
        )
        return _execution_result(
            prepared=request.prepared,
            spec=self._spec,
            recipe_result=recipe_result,
        )


def _local_replace_spec(*, presets: Mapping[str, Any]) -> ActionSpec:
    preset = presets.get(ActionId.LOCAL_REPLACE.value)
    return ActionSpec(
        action_id=ActionId.LOCAL_REPLACE.value,
        name="Local Replace",
        description="Locally unplace/re-place and reroute a RapidWright-planned CLB island scope.",
        params_schema=_local_replace_params_schema(),
        tool_contract=_LOCAL_PHYSICAL_CONTRACT,
        equivalence_mode=EquivalenceMode.NOT_RUN,
        estimated_runtime_sec=_preset_runtime_sec(preset),
        tags=("vivado", "rapidwright", "local_physical", "placement", "routing"),
        preset_ref=ActionId.LOCAL_REPLACE.value,
        executable=True,
    )


def _load_split_spec(*, presets: Mapping[str, Any]) -> ActionSpec:
    preset = presets.get(ActionId.LOAD_SPLIT.value)
    return ActionSpec(
        action_id=ActionId.LOAD_SPLIT.value,
        name="Load Split",
        description=(
            "Apply a RapidWright source/load split selected from the current "
            "candidate menu, then repair routing in Vivado."
        ),
        params_schema=_load_split_params_schema(),
        tool_contract=_LOAD_SPLIT_CONTRACT,
        equivalence_mode=EquivalenceMode.NOT_RUN,
        estimated_runtime_sec=_preset_runtime_sec(preset),
        tags=("rapidwright", "load_split", "replication", "routing"),
        preset_ref=ActionId.LOAD_SPLIT.value,
        executable=True,
    )


def _hardblock_lut_ff_clone_spec(*, presets: Mapping[str, Any]) -> ActionSpec:
    preset = presets.get(ActionId.HARDBLOCK_LUT_FF_CLONE.value)
    return ActionSpec(
        action_id=ActionId.HARDBLOCK_LUT_FF_CLONE.value,
        name="Hardblock LUT/FF Clone",
        description=(
            "Clone a RapidWright-selected soft LUT/FF interface driver near a "
            "fixed hardblock, then repair routing in Vivado."
        ),
        params_schema=_hardblock_lut_ff_clone_params_schema(),
        tool_contract=_LOAD_SPLIT_CONTRACT,
        equivalence_mode=EquivalenceMode.NOT_RUN,
        estimated_runtime_sec=_preset_runtime_sec(preset),
        tags=("rapidwright", "hardblock", "replication", "routing"),
        preset_ref=ActionId.HARDBLOCK_LUT_FF_CLONE.value,
        executable=True,
    )


def _hardblock_neighbour_repair_spec(*, presets: Mapping[str, Any]) -> ActionSpec:
    preset = presets.get(ActionId.HARDBLOCK_NEIGHBOUR_REPAIR.value)
    return ActionSpec(
        action_id=ActionId.HARDBLOCK_NEIGHBOUR_REPAIR.value,
        name="Hardblock Neighbour Repair",
        description=(
            "Locally unplace/re-place and reroute RapidWright-planned soft "
            "interface logic around fixed hard blocks."
        ),
        params_schema=_hardblock_neighbour_repair_params_schema(),
        tool_contract=_LOCAL_PHYSICAL_CONTRACT,
        equivalence_mode=EquivalenceMode.NOT_RUN,
        estimated_runtime_sec=_preset_runtime_sec(preset),
        tags=("vivado", "rapidwright", "hardblock", "placement", "routing"),
        preset_ref=ActionId.HARDBLOCK_NEIGHBOUR_REPAIR.value,
        executable=True,
    )


def _detour_move_menu_spec(*, presets: Mapping[str, Any]) -> ActionSpec:
    preset = presets.get(ActionId.DETOUR_MOVE_MENU.value)
    return ActionSpec(
        action_id=ActionId.DETOUR_MOVE_MENU.value,
        name="Detour Move Menu",
        description=(
            "Apply one or more RapidWright-selected local detour moves from the "
            "current opportunity menu, then repair routing in Vivado."
        ),
        params_schema=_detour_move_menu_params_schema(),
        tool_contract=_LOAD_SPLIT_CONTRACT,
        equivalence_mode=EquivalenceMode.NOT_RUN,
        estimated_runtime_sec=_preset_runtime_sec(preset),
        tags=("rapidwright", "detour", "placement", "routing"),
        preset_ref=ActionId.DETOUR_MOVE_MENU.value,
        executable=True,
    )


def _route_region_repair_spec(*, presets: Mapping[str, Any]) -> ActionSpec:
    preset = presets.get(ActionId.ROUTE_REGION_REPAIR.value)
    return ActionSpec(
        action_id=ActionId.ROUTE_REGION_REPAIR.value,
        name="Route Region Repair",
        description=(
            "Rip up RapidWright-planned critical route-region nets for one or "
            "more path groups, then repair routing in Vivado."
        ),
        params_schema=_route_region_repair_params_schema(),
        tool_contract=_LOCAL_PHYSICAL_CONTRACT,
        equivalence_mode=EquivalenceMode.NOT_RUN,
        estimated_runtime_sec=_preset_runtime_sec(preset),
        tags=("vivado", "rapidwright", "routing", "route_region"),
        preset_ref=ActionId.ROUTE_REGION_REPAIR.value,
        executable=True,
    )


def _hardblock_interface_reroute_spec(*, presets: Mapping[str, Any]) -> ActionSpec:
    preset = presets.get(ActionId.HARDBLOCK_INTERFACE_REROUTE.value)
    return ActionSpec(
        action_id=ActionId.HARDBLOCK_INTERFACE_REROUTE.value,
        name="Hardblock Interface Reroute",
        description=(
            "Keep all cells fixed, rip up hardblock-interface and nearby "
            "critical soft-logic nets, then repair routing in Vivado."
        ),
        params_schema=_hardblock_interface_reroute_params_schema(),
        tool_contract=_LOCAL_PHYSICAL_CONTRACT,
        equivalence_mode=EquivalenceMode.NOT_RUN,
        estimated_runtime_sec=_preset_runtime_sec(preset),
        tags=("vivado", "rapidwright", "routing", "hardblock"),
        preset_ref=ActionId.HARDBLOCK_INTERFACE_REROUTE.value,
        executable=True,
    )


def _recipe_for_action(action_id: str) -> Any:
    if action_id == ActionId.LOCAL_REPLACE.value:
        return LocalReplaceRecipe()
    if action_id == ActionId.LOAD_SPLIT.value:
        return LoadSplitRecipe()
    if action_id == ActionId.HARDBLOCK_LUT_FF_CLONE.value:
        return HardblockLutFfCloneRecipe()
    if action_id == ActionId.HARDBLOCK_NEIGHBOUR_REPAIR.value:
        return HardblockNeighbourRepairRecipe()
    if action_id == ActionId.DETOUR_MOVE_MENU.value:
        return DetourMoveMenuRecipe()
    if action_id == ActionId.ROUTE_REGION_REPAIR.value:
        return RouteRegionRepairRecipe()
    if action_id == ActionId.HARDBLOCK_INTERFACE_REROUTE.value:
        return HardblockInterfaceRerouteRecipe()
    raise ValueError(f"Unsupported local physical action: {action_id}")


def _followup_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["directive", "max_local_fmax_loss_mhz"],
        "properties": {
            "directive": {
                "type": "string",
                "enum": list(PHYSOPT_ACCEPTED_DIRECTIVE_NAMES),
            },
            "max_local_fmax_loss_mhz": {
                "type": "number",
                "minimum": 0.0,
                "maximum": 1000.0,
            },
        },
    }


def _local_replace_params_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": [
            "target",
            "scope_profile",
            "cell_scope",
            "placement_directive",
            "route_mode",
        ],
        "properties": {
            "target": _target_schema(),
            "scope_profile": {
                "type": "string",
                "enum": list(LOCAL_REPLACE_SCOPE_PROFILES),
            },
            "cell_scope": {
                "type": "string",
                "enum": list(LOCAL_REPLACE_CELL_SCOPES),
            },
            "placement_directive": {
                "type": "string",
                "enum": list(LOCAL_PLACEMENT_DIRECTIVES),
            },
            "route_mode": {
                "type": "string",
                "enum": list(LOCAL_ROUTE_MODES),
            },
            "followup": _followup_schema(),
            "evidence_used": {
                "type": "array",
                "maxItems": 24,
                "items": {"type": "string", "minLength": 1},
            },
            "expected_risks": {
                "type": "array",
                "maxItems": 12,
                "items": {"type": "string", "minLength": 1},
            },
            "post_run_checks": {
                "type": "array",
                "maxItems": 12,
                "items": {"type": "string", "minLength": 1},
            },
        },
    }


def _load_split_params_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["target", "candidate_id", "split_factor"],
        "properties": {
            "target": _target_schema(),
            "candidate_id": {"type": "string", "minLength": 1},
            "split_factor": {"type": "integer", "minimum": 2},
            "families": {
                "type": "array",
                "minItems": 1,
                "uniqueItems": True,
                "items": {"type": "string", "enum": list(LOAD_SPLIT_FAMILIES)},
            },
            "route_mode": {"type": "string", "enum": list(LOAD_SPLIT_ROUTE_MODES)},
            "max_candidates_per_group": {"type": "integer", "minimum": 1},
            "max_paths_per_group": {"type": "integer", "minimum": 1},
            "slack_window_ns": {"type": "number", "minimum": 0},
            "high_fanout_min": {"type": "integer", "minimum": 1},
            "lut_spread_min_fanout": {"type": "integer", "minimum": 1},
            "lut_spread_max_fanout": {"type": "integer", "minimum": 1},
            "lut_spread_min_tiles": {"type": "integer", "minimum": 1},
            "critical_ff_min_fanout": {"type": "integer", "minimum": 1},
            "max_split_factor": {"type": "integer", "minimum": 2},
            "lut_max_split_factor": {"type": "integer", "minimum": 2},
            "critical_ff_max_split_factor": {"type": "integer", "minimum": 2},
            "only_use_empty_sites": {"type": "boolean"},
            "allow_control_nets": {"type": "boolean"},
            "followup": _followup_schema(),
        },
    }


def _hardblock_lut_ff_clone_params_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["target", "candidate_id", "clone_scope"],
        "properties": {
            "target": _target_schema(),
            "candidate_id": {"type": "string", "minLength": 1},
            "clone_scope": {
                "type": "string",
                "enum": list(HARDBLOCK_LUT_FF_CLONE_SCOPES),
            },
            "families": {
                "type": "array",
                "minItems": 1,
                "uniqueItems": True,
                "items": {"type": "string", "enum": list(HARDBLOCK_LUT_FF_CLONE_FAMILIES)},
            },
            "route_mode": {
                "type": "string",
                "enum": list(HARDBLOCK_LUT_FF_CLONE_ROUTE_MODES),
            },
            "max_paths_per_group": {"type": "integer", "minimum": 1},
            "max_candidates_per_group": {"type": "integer", "minimum": 1},
            "min_fanout": {"type": "integer", "minimum": 1},
            "max_fanout": {"type": "integer", "minimum": 1},
            "slack_window_ns": {"type": "number", "minimum": 0},
            "only_use_empty_sites": {"type": "boolean"},
            "allow_control_nets": {"type": "boolean"},
            "followup": _followup_schema(),
        },
    }


def _hardblock_neighbour_repair_params_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": [
            "target",
            "scope_profile",
            "placement_directive",
            "route_mode",
        ],
        "properties": {
            "target": _target_schema(),
            "scope_profile": {
                "type": "string",
                "enum": list(HARDBLOCK_NEIGHBOUR_SCOPE_PROFILES),
            },
            "placement_directive": {
                "type": "string",
                "enum": list(HARDBLOCK_NEIGHBOUR_PLACEMENT_DIRECTIVES),
            },
            "route_mode": {
                "type": "string",
                "enum": list(HARDBLOCK_NEIGHBOUR_ROUTE_MODES),
            },
            "followup": _followup_schema(),
            "evidence_used": {
                "type": "array",
                "maxItems": 24,
                "items": {"type": "string", "minLength": 1},
            },
            "expected_risks": {
                "type": "array",
                "maxItems": 12,
                "items": {"type": "string", "minLength": 1},
            },
            "post_run_checks": {
                "type": "array",
                "maxItems": 12,
                "items": {"type": "string", "minLength": 1},
            },
        },
    }


def _detour_move_menu_params_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["target", "selected_moves"],
        "properties": {
            "target": _target_schema(),
            "selected_moves": {
                "type": "array",
                "minItems": 1,
                "maxItems": 8,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["move_id", "profile"],
                    "properties": {
                        "move_id": {"type": "string", "minLength": 1},
                        "profile": {"type": "string", "enum": list(DETOUR_MOVE_PROFILES)},
                    },
                },
            },
            "route_mode": {
                "type": "string",
                "enum": list(DETOUR_MOVE_ROUTE_MODES),
            },
            "max_paths_per_group": {"type": "integer", "minimum": 1},
            "max_candidates_per_group": {"type": "integer", "minimum": 1},
            "max_moves_to_apply": {"type": "integer", "minimum": 1, "maximum": 8},
            "max_impacted_nets_per_cell": {"type": "integer", "minimum": 1},
            "max_total_impacted_nets": {"type": "integer", "minimum": 1},
            "max_net_loads": {"type": "integer", "minimum": 1},
            "min_detour_ratio": {"type": "number", "exclusiveMinimum": 0.0},
            "followup": _followup_schema(),
        },
    }


def _route_region_repair_params_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["target", "ripup_mode", "route_mode"],
        "properties": {
            "target": _target_schema(),
            "ripup_mode": {
                "type": "string",
                "enum": list(ROUTE_REGION_RIPUP_MODES),
            },
            "route_mode": {
                "type": "string",
                "enum": list(ROUTE_REGION_ROUTE_MODES),
            },
            "max_paths_per_group": {"type": "integer", "minimum": 1},
            "max_ripup_nets": {"type": "integer", "minimum": 1},
            "max_net_loads": {"type": "integer", "minimum": 1},
            "route_halo_tiles": {"type": "integer", "minimum": 0},
            "followup": _followup_schema(),
        },
    }


def _hardblock_interface_reroute_params_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["target", "route_mode"],
        "properties": {
            "target": _target_schema(),
            "route_mode": {
                "type": "string",
                "enum": list(HARDBLOCK_INTERFACE_REROUTE_ROUTE_MODES),
            },
            "max_paths_per_group": {"type": "integer", "minimum": 1},
            "max_ripup_nets": {"type": "integer", "minimum": 1},
            "max_net_loads": {"type": "integer", "minimum": 1},
            "soft_context_segments": {"type": "integer", "minimum": 1},
            "route_halo_tiles": {"type": "integer", "minimum": 0},
            "followup": _followup_schema(),
        },
    }


def _target_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["mode"],
        "properties": {
            "mode": {"type": "string", "enum": ["most_critical_group", "groups"]},
            "group_ids": {
                "type": "array",
                "minItems": 1,
                "uniqueItems": True,
                "items": {
                    "type": "string",
                    "pattern": "^(pg_[0-9a-f]{10}([0-9a-f]{2})?|PG_AUTO_[0-9]+)$",
                },
            },
        },
        "allOf": [
            {
                "if": {"properties": {"mode": {"const": "groups"}}},
                "then": {"required": ["group_ids"]},
            },
            {
                "if": {"properties": {"mode": {"const": "most_critical_group"}}},
                "then": {"not": {"required": ["group_ids"]}},
            },
        ],
    }


def _validate_params(spec: ActionSpec, params: Mapping[str, Any]) -> None:
    try:
        Draft202012Validator(dict(spec.params_schema)).validate(dict(params))
    except ValidationError as exc:
        path = ".".join(str(part) for part in exc.absolute_path)
        suffix = f" at {path}" if path else ""
        raise ValueError(
            f"Invalid params for {spec.action_id}{suffix}: {exc.message}"
        ) from exc


def _attempt_key(*, action_id: str, params: Mapping[str, Any]) -> str:
    encoded = json.dumps(
        {"action_id": action_id, "params": dict(params)},
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return f"{action_id}:sha256:{hashlib.sha256(encoded).hexdigest()[:16]}"


def _candidate_id(request: ActionExecutionRequest) -> str:
    candidate_id = request.prepared.metadata.get("candidate_id")
    if candidate_id is not None:
        return str(candidate_id)
    return f"{request.iteration_index:04d}_{request.prepared.action_id.replace('.', '-')}"


def _execution_result(
    *,
    prepared: PreparedAction,
    spec: ActionSpec,
    recipe_result: RecipeExecutionResult,
) -> ActionExecutionResult:
    scope_data = recipe_result.provenance.scope_data
    failure_reason = recipe_result.failure_reason_code
    if isinstance(scope_data, Mapping):
        failure_reason = _custom_recipe_failure_reason(
            failure_reason=failure_reason,
            scope_data=scope_data,
        )
    evidence: dict[str, Any] = {
        "recipe_name": recipe_result.provenance.recipe_name,
        "recipe_version": recipe_result.provenance.recipe_version,
        "mutation_status": recipe_result.provenance.mutation_status.value,
        "equivalence_mode": recipe_result.equivalence_mode.value,
        "failure_reason_code": failure_reason,
    }
    if recipe_result.fast_gate_evidence is not None:
        evidence["fast_gate_evidence"] = _fast_gate_evidence_to_dict(
            recipe_result.fast_gate_evidence
        )
    if isinstance(scope_data, Mapping):
        for key in (
            "target_candidate_group_ids",
            "scope_profile",
            "cell_scope",
            "placement_directive",
            "route_mode",
            "limits",
            "scope",
            "local_metrics",
            "followup_metrics",
            "followup",
            "failure_detail",
        ):
            if key in scope_data:
                evidence[key] = scope_data[key]
    return ActionExecutionResult(
        action_id=prepared.action_id,
        attempt_key=prepared.attempt_key,
        mutated=recipe_result.mutated,
        candidate_path=recipe_result.scratch_checkpoint_path,
        candidate_source=spec.tool_contract.candidate_source,
        provenance=recipe_result.provenance,
        evidence=evidence,
        action_params=dict(recipe_result.action_params),
        failure_reason=failure_reason,
        raw_result=recipe_result,
    )


def _custom_recipe_failure_reason(
    *,
    failure_reason: str | None,
    scope_data: Mapping[str, Any],
) -> str | None:
    detail = scope_data.get("failure_detail")
    if not isinstance(detail, str):
        return failure_reason
    if (
        "custom_followup_local_loss_too_large" in detail
        or "custom_followup_local_delta_gate_not_met" in detail
    ):
        return "custom_followup_loss_too_large"
    if "custom_followup_local_delta_unknown" in detail:
        return "custom_followup_local_delta_unknown"
    return failure_reason


def _preset_runtime_sec(preset: Any) -> int | None:
    value = getattr(preset, "estimated_runtime_sec", None)
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return value
    return None


def _fast_gate_evidence_to_dict(value: Any) -> Mapping[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    hold_pulse = getattr(value, "hold_pulse", None)
    return {
        "route_ok": getattr(value, "route_ok", None),
        "hold_ok": getattr(value, "hold_ok", None),
        "pulse_width_ok": getattr(value, "pulse_width_ok", None),
        "hold_wns_ns": getattr(hold_pulse, "hold_wns_ns", None),
        "pulse_width_violations": getattr(hold_pulse, "pulse_width_violations", None),
        "ok": getattr(value, "ok", None),
        "raw_line": getattr(value, "raw_line", None),
    }
