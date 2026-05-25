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
from fpl26_agent.policy.action_catalog import ActionCatalogEntry
from fpl26_agent.recipes.base import RecipeExecutionRequest, RecipeExecutionResult
from fpl26_agent.recipes.physopt_portfolio import PhysoptPortfolioRecipe
from fpl26_agent.types import ActionId, EquivalenceMode


PHYSOPT_RUNTIME_MODE = "scoped_routing_opt"
PHYSOPT_EXPLORE_MODE = "scoped_placement_routing_opt"

_PHYSOPT_CONTRACT = ActionToolContract(
    requires_vivado=True,
    requires_rapidwright=False,
    mutates_vivado=True,
    mutates_rapidwright=False,
    candidate_source="vivado",
)


def build_physopt_action_specs(
    legacy_entries: Mapping[str, Any] | None = None,
) -> tuple[ActionSpec, ...]:
    legacy_entries = legacy_entries or {}
    return (
        _physopt_spec(
            action_id=ActionId.PHYSOPT_RUNTIME.value,
            name="Runtime Physopt",
            description=(
                "Run the fast Vivado physical-optimization preset used for a "
                "small timing repair attempt."
            ),
            expected_mode=PHYSOPT_RUNTIME_MODE,
            legacy_entries=legacy_entries,
        ),
        _physopt_spec(
            action_id=ActionId.PHYSOPT_EXPLORE.value,
            name="Explore Physopt",
            description=(
                "Run the broader Vivado physical-optimization preset used for "
                "a more expensive placement and routing cleanup attempt."
            ),
            expected_mode=PHYSOPT_EXPLORE_MODE,
            legacy_entries=legacy_entries,
        ),
    )


class PhysOptAction:
    def __init__(
        self,
        *,
        spec: ActionSpec,
        legacy_catalog_entry: ActionCatalogEntry,
        recipe: PhysoptPortfolioRecipe | None = None,
    ) -> None:
        if spec.action_id != legacy_catalog_entry.action_id:
            raise ValueError("PhysOptAction spec and legacy catalog entry must match")
        self._spec = spec
        self._legacy_catalog_entry = legacy_catalog_entry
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
            **dict(self._legacy_catalog_entry.params),
            **planner_params,
        }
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
                "legacy_catalog_id": self._legacy_catalog_entry.action_id,
                "preset_ref": self._legacy_catalog_entry.preset_ref,
                "estimated_runtime_sec": self._legacy_catalog_entry.estimated_runtime_sec,
            },
        )

    def execute(self, request: ActionExecutionRequest) -> ActionExecutionResult:
        entry = replace(
            self._legacy_catalog_entry,
            params=dict(request.prepared.params),
        )
        recipe_result = self._recipe.execute(
            RecipeExecutionRequest(
                candidate_id=_candidate_id(request),
                iteration=request.iteration_index,
                catalog_entry=entry,
                snapshot=request.measurement_before.feature_snapshot,
                scratch_checkpoint_path=request.candidate_path,
                contest_clock=request.context.contest_clock,
                vivado_session=request.vivado_session,
                rw_worker=request.rw_worker,
                critical_paths=request.critical_paths,
                open_checkpoint_before_execution=False,
                policy_thresholds=request.policy_thresholds,
                source_checkpoint_identity=request.source_checkpoint_identity,
            )
        )
        return _execution_result(
            prepared=request.prepared,
            spec=self._spec,
            recipe_result=recipe_result,
        )


def build_physopt_actions(
    specs: tuple[ActionSpec, ...],
    legacy_entries: Mapping[str, ActionCatalogEntry],
) -> tuple[PhysOptAction, ...]:
    actions: list[PhysOptAction] = []
    for spec in specs:
        legacy = legacy_entries.get(spec.action_id)
        if legacy is None:
            continue
        actions.append(
            PhysOptAction(
                spec=spec,
                legacy_catalog_entry=legacy,
            )
        )
    return tuple(actions)


def _physopt_spec(
    *,
    action_id: str,
    name: str,
    description: str,
    expected_mode: str,
    legacy_entries: Mapping[str, Any],
) -> ActionSpec:
    legacy = legacy_entries.get(action_id)
    return ActionSpec(
        action_id=action_id,
        name=name,
        description=description,
        params_schema=_physopt_params_schema(expected_mode),
        tool_contract=_PHYSOPT_CONTRACT,
        equivalence_mode=EquivalenceMode.RECIPE_CERTIFICATE,
        estimated_runtime_sec=_legacy_runtime_sec(legacy),
        tags=("vivado", "physopt"),
        legacy_catalog_id=action_id,
    )


def _physopt_params_schema(expected_mode: str) -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "physopt_mode": {
                "type": "string",
                "enum": [expected_mode],
            }
        },
    }


def _legacy_runtime_sec(legacy: Any) -> int | None:
    value = getattr(legacy, "estimated_runtime_sec", None)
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
