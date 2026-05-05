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
PHYSOPT_RECIPE_VERSION = "p5-hardening"
PHYSOPT_ACTION_IDS = {
    ActionId.PHYSOPT_RUNTIME.value,
    ActionId.PHYSOPT_EXPLORE.value,
}
PHYSOPT_DIRECTIVES_BY_ACTION = {
    ActionId.PHYSOPT_RUNTIME.value: "RuntimeOptimized",
    ActionId.PHYSOPT_EXPLORE.value: "Explore",
}
PHYSOPT_SCOPED_ROUTING_OPT = "scoped_routing_opt"
PHYSOPT_SCOPED_PLACEMENT_ROUTING_OPT = "scoped_placement_routing_opt"
PHYSOPT_LEGACY_DIRECTIVE = "legacy_directive"
PHYSOPT_MODES_BY_ACTION = {
    ActionId.PHYSOPT_RUNTIME.value: PHYSOPT_SCOPED_ROUTING_OPT,
    ActionId.PHYSOPT_EXPLORE.value: PHYSOPT_SCOPED_PLACEMENT_ROUTING_OPT,
}
SUPPORTED_PHYSOPT_MODES = {
    PHYSOPT_SCOPED_ROUTING_OPT,
    PHYSOPT_SCOPED_PLACEMENT_ROUTING_OPT,
    PHYSOPT_LEGACY_DIRECTIVE,
}

UNSUPPORTED_PHYSOPT_ACTION = "unsupported_physopt_action"
INVALID_PHYSOPT_DIRECTIVE = "invalid_physopt_directive"
INVALID_PHYSOPT_MODE = "invalid_physopt_mode"
INVALID_PHYSOPT_PATH_GROUP = "invalid_physopt_path_group"
UNSUPPORTED_PHYSOPT_PARAM = "unsupported_physopt_param"
PHYSOPT_TOOL_FAILED = "physopt_tool_failed"


@dataclass(frozen=True)
class PhysoptNormalizedParams:
    physopt_mode: str
    directive: str | None
    path_group: str | None
    timeout_sec: int

    def to_action_params(self) -> dict[str, Any]:
        params: dict[str, Any] = {
            "physopt_mode": self.physopt_mode,
            "timeout_sec": self.timeout_sec,
        }
        if self.directive is not None:
            params["directive"] = self.directive
        if self.path_group is not None:
            params["path_group"] = self.path_group
        return params

    def scope_data(self, *, preset_ref: str | None) -> dict[str, Any]:
        return {
            "preset_ref": preset_ref,
            "physopt_mode": self.physopt_mode,
            "directive": self.directive,
            "path_group": self.path_group,
            "options": _physopt_options(self),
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
                contest_group=_contest_path_group(request),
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
                physopt_mode=normalized.physopt_mode,
                directive=normalized.directive,
                path_group=normalized.path_group,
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
    contest_group: str | None = None,
) -> PhysoptNormalizedParams:
    if action_id not in PHYSOPT_ACTION_IDS:
        raise ValueError(UNSUPPORTED_PHYSOPT_ACTION)
    unexpected = set(params) - {"directive", "physopt_mode"}
    if unexpected:
        raise ValueError(UNSUPPORTED_PHYSOPT_PARAM)
    physopt_mode = params.get("physopt_mode")
    directive: str | None = None
    path_group: str | None = None
    if physopt_mode is None:
        directive = params.get("directive")
        expected_directive = PHYSOPT_DIRECTIVES_BY_ACTION[action_id]
        if directive != expected_directive:
            raise ValueError(INVALID_PHYSOPT_DIRECTIVE)
        physopt_mode = PHYSOPT_LEGACY_DIRECTIVE
    else:
        if physopt_mode not in SUPPORTED_PHYSOPT_MODES:
            raise ValueError(INVALID_PHYSOPT_MODE)
        if physopt_mode == PHYSOPT_LEGACY_DIRECTIVE:
            directive = params.get("directive")
            expected_directive = PHYSOPT_DIRECTIVES_BY_ACTION[action_id]
            if directive != expected_directive:
                raise ValueError(INVALID_PHYSOPT_DIRECTIVE)
        else:
            expected_mode = PHYSOPT_MODES_BY_ACTION[action_id]
            if physopt_mode != expected_mode:
                raise ValueError(INVALID_PHYSOPT_MODE)
            if "directive" in params:
                raise ValueError(UNSUPPORTED_PHYSOPT_PARAM)
            path_group = _resolved_contest_group(contest_group)
    if not isinstance(estimated_runtime_sec, int) or estimated_runtime_sec <= 0:
        raise ValueError("invalid_physopt_timeout")
    return PhysoptNormalizedParams(
        physopt_mode=str(physopt_mode),
        directive=directive,
        path_group=path_group,
        timeout_sec=estimated_runtime_sec,
    )


def physopt_scope_digest(
    *,
    action_id: str,
    params: Mapping[str, Any],
    estimated_runtime_sec: int,
    preset_ref: str | None,
    contest_group: str | None = None,
) -> str:
    normalized = normalize_physopt_params(
        action_id=action_id,
        params=params,
        estimated_runtime_sec=estimated_runtime_sec,
        contest_group=contest_group,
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
    contest_group: str | None = None,
) -> str:
    try:
        return physopt_scope_digest(
            action_id=action_id,
            params=params,
            estimated_runtime_sec=estimated_runtime_sec,
            preset_ref=preset_ref,
            contest_group=contest_group,
        )
    except ValueError:
        return stable_scope_digest(
            scope_kind=RecipeScopeKind.PHYSOPT_DESIGN,
            scope_data={
                "preset_ref": preset_ref,
                "physopt_mode": params.get("physopt_mode"),
                "directive": params.get("directive"),
                "path_group": contest_group,
                "options": [],
                "timeout_sec": estimated_runtime_sec,
            },
        )


def physopt_attempt_action_params(
    *,
    action_id: str,
    params: Mapping[str, Any],
    estimated_runtime_sec: int,
    contest_group: str | None = None,
) -> dict[str, Any]:
    try:
        return normalize_physopt_params(
            action_id=action_id,
            params=params,
            estimated_runtime_sec=estimated_runtime_sec,
            contest_group=contest_group,
        ).to_action_params()
    except ValueError:
        return dict(params)


def _contest_path_group(request: RecipeExecutionRequest) -> str:
    contest = getattr(request.snapshot, "contest", None)
    path_group = getattr(contest, "path_group", None)
    return _resolved_contest_group(path_group or request.contest_clock)


def _safe_contest_path_group(request: RecipeExecutionRequest) -> str | None:
    try:
        return _contest_path_group(request)
    except ValueError:
        return None


def _resolved_contest_group(contest_group: str | None) -> str:
    if not isinstance(contest_group, str) or not contest_group.strip():
        raise ValueError(INVALID_PHYSOPT_PATH_GROUP)
    return contest_group.strip()


def _physopt_options(normalized: PhysoptNormalizedParams) -> list[str]:
    if normalized.physopt_mode == PHYSOPT_SCOPED_ROUTING_OPT:
        return ["-routing_opt", "-path_groups", normalized.path_group or ""]
    if normalized.physopt_mode == PHYSOPT_SCOPED_PLACEMENT_ROUTING_OPT:
        return [
            "-placement_opt",
            "-routing_opt",
            "-path_groups",
            normalized.path_group or "",
        ]
    if normalized.physopt_mode == PHYSOPT_LEGACY_DIRECTIVE:
        return ["-directive", normalized.directive or ""]
    return []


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
            "physopt_mode": request.action_params.get("physopt_mode"),
            "directive": request.action_params.get("directive"),
            "path_group": _safe_contest_path_group(request),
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
