from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from fpl26_agent.recipes.base import (
    P5_PHYSICAL_ONLY_EQUIVALENCE,
    RecipeExecutionRequest,
    RecipeExecutionResult,
    RecipeMutationStatus,
    RecipeProvenance,
    RecipeScopeKind,
    stable_scope_digest,
)
from fpl26_agent.types import ActionId, EquivalenceMode


PHYSOPT_RECIPE_NAME = "physopt_portfolio"
PHYSOPT_RECIPE_VERSION = "p5-seam2"
PHYSOPT_ACTION_IDS = {
    ActionId.PHYSOPT_RUNTIME.value,
    ActionId.PHYSOPT_EXPLORE.value,
}
PHYSOPT_DIRECTIVES_BY_ACTION = {
    ActionId.PHYSOPT_RUNTIME.value: "RuntimeOptimized",
    ActionId.PHYSOPT_EXPLORE.value: "Explore",
}

UNSUPPORTED_PHYSOPT_ACTION = "unsupported_physopt_action"
INVALID_PHYSOPT_DIRECTIVE = "invalid_physopt_directive"
UNSUPPORTED_PHYSOPT_PARAM = "unsupported_physopt_param"
PHYSOPT_TOOL_FAILED = "physopt_tool_failed"


@dataclass(frozen=True)
class PhysoptNormalizedParams:
    directive: str
    timeout_sec: int

    def to_action_params(self) -> dict[str, Any]:
        return {
            "directive": self.directive,
            "timeout_sec": self.timeout_sec,
        }

    def scope_data(self, *, preset_ref: str | None) -> dict[str, Any]:
        return {
            "preset_ref": preset_ref,
            "directive": self.directive,
            "options": ["-directive", self.directive],
            "timeout_sec": self.timeout_sec,
        }


class PhysoptPortfolioRecipe:
    name = PHYSOPT_RECIPE_NAME
    version = PHYSOPT_RECIPE_VERSION
    equivalence_mode = P5_PHYSICAL_ONLY_EQUIVALENCE

    def execute(self, request: RecipeExecutionRequest) -> RecipeExecutionResult:
        try:
            normalized = normalize_physopt_params(
                action_id=request.action_id,
                params=request.action_params,
                estimated_runtime_sec=request.catalog_entry.estimated_runtime_sec,
            )
        except ValueError as exc:
            return _failed_result(
                request=request,
                action_params=dict(request.action_params),
                failure_reason_code=str(exc),
            )

        action_params = normalized.to_action_params()
        try:
            if request.open_checkpoint_before_execution:
                request.vivado_session.open_checkpoint(request.scratch_checkpoint_path)
            request.vivado_session.run_physopt_preset(
                preset_name=request.action_id,
                directive=normalized.directive,
                timeout_sec=normalized.timeout_sec,
            )
            request.vivado_session.save_checkpoint(request.scratch_checkpoint_path)
        except Exception:
            return _failed_result(
                request=request,
                action_params=action_params,
                failure_reason_code=PHYSOPT_TOOL_FAILED,
                normalized=normalized,
            )

        provenance = _provenance(
            request=request,
            action_params=action_params,
            mutation_status=RecipeMutationStatus.MUTATED_SCRATCH,
            normalized=normalized,
        )
        return RecipeExecutionResult.mutated_scratch(
            scratch_checkpoint_path=request.scratch_checkpoint_path,
            action_params=action_params,
            provenance=provenance,
        )


def normalize_physopt_params(
    *,
    action_id: str,
    params: Mapping[str, Any],
    estimated_runtime_sec: int,
) -> PhysoptNormalizedParams:
    if action_id not in PHYSOPT_ACTION_IDS:
        raise ValueError(UNSUPPORTED_PHYSOPT_ACTION)
    unexpected = set(params) - {"directive"}
    if unexpected:
        raise ValueError(UNSUPPORTED_PHYSOPT_PARAM)
    directive = params.get("directive")
    expected_directive = PHYSOPT_DIRECTIVES_BY_ACTION[action_id]
    if directive != expected_directive:
        raise ValueError(INVALID_PHYSOPT_DIRECTIVE)
    if not isinstance(estimated_runtime_sec, int) or estimated_runtime_sec <= 0:
        raise ValueError("invalid_physopt_timeout")
    return PhysoptNormalizedParams(
        directive=expected_directive,
        timeout_sec=estimated_runtime_sec,
    )


def physopt_scope_digest(
    *,
    action_id: str,
    params: Mapping[str, Any],
    estimated_runtime_sec: int,
    preset_ref: str | None,
) -> str:
    normalized = normalize_physopt_params(
        action_id=action_id,
        params=params,
        estimated_runtime_sec=estimated_runtime_sec,
    )
    return stable_scope_digest(
        scope_kind=RecipeScopeKind.PHYSOPT_DESIGN,
        scope_data=normalized.scope_data(preset_ref=preset_ref),
    )


def physopt_attempt_scope_digest(
    *,
    action_id: str,
    params: Mapping[str, Any],
    estimated_runtime_sec: int,
    preset_ref: str | None,
) -> str:
    try:
        return physopt_scope_digest(
            action_id=action_id,
            params=params,
            estimated_runtime_sec=estimated_runtime_sec,
            preset_ref=preset_ref,
        )
    except ValueError:
        return stable_scope_digest(
            scope_kind=RecipeScopeKind.PHYSOPT_DESIGN,
            scope_data={
                "preset_ref": preset_ref,
                "directive": params.get("directive"),
                "options": [],
                "timeout_sec": estimated_runtime_sec,
            },
        )


def physopt_attempt_action_params(
    *,
    action_id: str,
    params: Mapping[str, Any],
    estimated_runtime_sec: int,
) -> dict[str, Any]:
    try:
        return normalize_physopt_params(
            action_id=action_id,
            params=params,
            estimated_runtime_sec=estimated_runtime_sec,
        ).to_action_params()
    except ValueError:
        return dict(params)


def is_physopt_action(action_id: str) -> bool:
    return action_id in PHYSOPT_ACTION_IDS


def _failed_result(
    *,
    request: RecipeExecutionRequest,
    action_params: Mapping[str, Any],
    failure_reason_code: str,
    normalized: PhysoptNormalizedParams | None = None,
) -> RecipeExecutionResult:
    provenance = _provenance(
        request=request,
        action_params=action_params,
        mutation_status=RecipeMutationStatus.FAILED,
        failure_reason_code=failure_reason_code,
        normalized=normalized,
    )
    return RecipeExecutionResult.failed(
        scratch_checkpoint_path=request.scratch_checkpoint_path,
        action_params=action_params,
        provenance=provenance,
        failure_reason_code=failure_reason_code,
    )


def _provenance(
    *,
    request: RecipeExecutionRequest,
    action_params: Mapping[str, Any],
    mutation_status: RecipeMutationStatus,
    normalized: PhysoptNormalizedParams | None = None,
    failure_reason_code: str | None = None,
) -> RecipeProvenance:
    if normalized is None:
        scope_data: dict[str, Any] = {
            "preset_ref": request.catalog_entry.preset_ref,
            "directive": request.action_params.get("directive"),
            "options": [],
            "timeout_sec": request.catalog_entry.estimated_runtime_sec,
        }
    else:
        scope_data = normalized.scope_data(preset_ref=request.catalog_entry.preset_ref)
    scope_digest = stable_scope_digest(
        scope_kind=RecipeScopeKind.PHYSOPT_DESIGN,
        scope_data=scope_data,
    )
    return RecipeProvenance(
        candidate_id=request.candidate_id,
        iteration=request.iteration,
        action_id=request.action_id,
        preset_ref=request.catalog_entry.preset_ref,
        action_params=dict(action_params),
        scratch_checkpoint_path=Path(request.scratch_checkpoint_path),
        mutation_status=mutation_status,
        recipe_name=PHYSOPT_RECIPE_NAME,
        recipe_version=PHYSOPT_RECIPE_VERSION,
        scope_kind=RecipeScopeKind.PHYSOPT_DESIGN,
        scope_data=scope_data,
        scope_digest=scope_digest,
        failure_reason_code=failure_reason_code,
        equivalence_mode=EquivalenceMode.EXACT_LOGICAL_HASH,
    )
