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
from fpl26_agent.recipes.physopt_portfolio import (
    PHYSOPT_DIRECTIVE_SPECS_BY_ACTION,
    PhysoptDirectiveSpec,
    PhysoptPortfolioRecipe,
)
from fpl26_agent.types import ActionId, EquivalenceMode


_PHYSOPT_ACTION_TEXT: dict[str, tuple[str, str]] = {
    ActionId.PHYSOPT_RUNTIME.value: (
        "Runtime Physopt",
        "Run the fast legacy Vivado physical-optimization preset.",
    ),
    ActionId.PHYSOPT_EXPLORE.value: (
        "Explore Physopt",
        "Run the broader legacy Vivado placement and routing cleanup preset.",
    ),
    ActionId.PHYSOPT_ROUTING_OPT.value: (
        "Routing Opt Physopt",
        "Run Vivado phys_opt_design -routing_opt.",
    ),
    ActionId.PHYSOPT_CRITICAL_PIN_OPT.value: (
        "Critical Pin Opt Physopt",
        "Run Vivado phys_opt_design -critical_pin_opt.",
    ),
    ActionId.PHYSOPT_HOLD_FIX.value: (
        "Hold Fix Physopt",
        "Run Vivado phys_opt_design -hold_fix.",
    ),
    ActionId.PHYSOPT_AGGRESSIVE_HOLD_FIX.value: (
        "Aggressive Hold Fix Physopt",
        "Run Vivado phys_opt_design -aggressive_hold_fix.",
    ),
    ActionId.PHYSOPT_CLOCK_OPT.value: (
        "Clock Opt Physopt",
        "Run Vivado phys_opt_design -clock_opt.",
    ),
    ActionId.PHYSOPT_RESTRUCT_OPT.value: (
        "Restruct Opt Physopt",
        "Run Vivado phys_opt_design -restruct_opt.",
    ),
    ActionId.PHYSOPT_PLACEMENT_OPT.value: (
        "Placement Opt Physopt",
        "Run Vivado phys_opt_design -placement_opt.",
    ),
    ActionId.PHYSOPT_CRITICAL_CELL_OPT.value: (
        "Critical Cell Opt Physopt",
        "Run Vivado phys_opt_design -critical_cell_opt.",
    ),
}

_PHYSOPT_CONTRACT = ActionToolContract(
    requires_vivado=True,
    requires_rapidwright=False,
    mutates_vivado=True,
    mutates_rapidwright=False,
    candidate_source="vivado",
)


def build_physopt_action_specs(
    presets: Mapping[str, Any] | None = None,
) -> tuple[ActionSpec, ...]:
    presets = presets or {}
    return tuple(
        _physopt_spec(
            directive_spec=directive_spec,
            presets=presets,
        )
        for directive_spec in PHYSOPT_DIRECTIVE_SPECS_BY_ACTION.values()
    )


class PhysOptAction:
    def __init__(
        self,
        *,
        spec: ActionSpec,
        action_preset: ActionPreset,
        recipe: PhysoptPortfolioRecipe | None = None,
    ) -> None:
        if spec.action_id != action_preset.action_id:
            raise ValueError("PhysOptAction spec and action preset must match")
        self._spec = spec
        self._action_preset = action_preset
        self._recipe = recipe or PhysoptPortfolioRecipe()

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
        attempt_key = _attempt_key(
            action_id=self._spec.action_id,
            params=effective_params,
        )
        return PreparedAction(
            spec=self._spec,
            action_id=self._spec.action_id,
            params=effective_params,
            attempt_key=attempt_key,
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


def build_physopt_actions(
    specs: tuple[ActionSpec, ...],
    presets: Mapping[str, ActionPreset],
) -> tuple[PhysOptAction, ...]:
    actions: list[PhysOptAction] = []
    for spec in specs:
        preset = presets.get(spec.action_id)
        if preset is None:
            continue
        actions.append(
            PhysOptAction(
                spec=spec,
                action_preset=preset,
            )
        )
    return tuple(actions)


def _physopt_spec(
    *,
    directive_spec: PhysoptDirectiveSpec,
    presets: Mapping[str, Any],
) -> ActionSpec:
    action_id = directive_spec.action_id
    preset = presets.get(action_id)
    name, description = _PHYSOPT_ACTION_TEXT[action_id]
    return ActionSpec(
        action_id=action_id,
        name=name,
        description=description,
        params_schema=_physopt_params_schema(directive_spec),
        tool_contract=_PHYSOPT_CONTRACT,
        equivalence_mode=EquivalenceMode.RECIPE_CERTIFICATE,
        estimated_runtime_sec=_preset_runtime_sec(preset),
        tags=("vivado", "physopt"),
        preset_ref=action_id,
        executable=True,
    )


def _physopt_params_schema(directive_spec: PhysoptDirectiveSpec) -> dict[str, Any]:
    mode_values = [directive_spec.directive]
    if directive_spec.legacy_mode is not None:
        mode_values.insert(0, directive_spec.legacy_mode)
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "physopt_directive": {
                "type": "string",
                "enum": [directive_spec.directive],
            },
            "physopt_mode": {
                "type": "string",
                "enum": mode_values,
            },
            "target_path_group_ids": {
                "type": "array",
                "minItems": 1,
                "maxItems": 4,
                "uniqueItems": True,
                "items": {
                    "type": "string",
                    "pattern": "^(pg_[0-9a-f]{10}([0-9a-f]{2})?|PG_AUTO_[0-9]+)$",
                },
            },
            "vivado_path_groups": {
                "type": "array",
                "minItems": 1,
                "maxItems": 8,
                "uniqueItems": True,
                "items": {
                    "type": "string",
                    "pattern": "^[A-Za-z0-9_.:/-]+$",
                },
            },
            "vivado_tcl": {
                "type": "string",
                "minLength": 1,
            },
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
            }
        },
        "not": {
            "required": ["target_path_group_ids", "vivado_path_groups"],
        },
    }


def _preset_runtime_sec(preset: Any) -> int | None:
    value = getattr(preset, "estimated_runtime_sec", None)
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return value
    return None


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
    payload = {
        "action_id": action_id,
        "params": dict(params),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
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
    evidence: dict[str, Any] = {
        "recipe_name": recipe_result.provenance.recipe_name,
        "recipe_version": recipe_result.provenance.recipe_version,
        "mutation_status": recipe_result.provenance.mutation_status.value,
        "equivalence_mode": recipe_result.equivalence_mode.value,
        "failure_reason_code": recipe_result.failure_reason_code,
    }
    if recipe_result.fast_gate_evidence is not None:
        evidence["fast_gate_evidence"] = recipe_result.fast_gate_evidence
    scope_data = recipe_result.provenance.scope_data
    if isinstance(scope_data, Mapping):
        for key in (
            "target_candidate_group_ids",
            "physopt_command",
            "reports",
            "local_timing",
            "global_timing",
            "cleanup_succeeded",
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
        failure_reason=recipe_result.failure_reason_code,
        raw_result=recipe_result,
    )
