from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any, Mapping, Sequence

from fpl26_agent.actions.presets import ActionPreset
from fpl26_agent.recipes.base import (
    Recipe,
    RecipeExecutionRequest,
    RecipeExecutionResult,
    RecipeMutationStatus,
    RecipeProvenance,
    RecipeScopeKind,
)
from fpl26_agent.recipes.local_physical_common import (
    CUSTOM_ROUTE_MODES,
    normalize_custom_followup,
    resolve_target_group_ids,
    run_custom_followup_if_allowed,
    write_json,
)
from fpl26_agent.sessions.vivado_session import tcl_word
from fpl26_agent.types import ActionId, EquivalenceMode


DETOUR_MOVE_MENU_RECIPE_NAME = "detour_move_menu"
DETOUR_MOVE_MENU_RECIPE_VERSION = "detour-move-menu-v1"
DETOUR_MOVE_MENU_FAILED = "detour_move_menu_failed"
DETOUR_MOVE_MENU_NOT_APPLICABLE = "detour_move_menu_not_applicable"

DETOUR_MOVE_PROFILES = (
    "tight_local",
    "balanced_local",
    "detour_aggressive",
    "incident_safe",
)
DETOUR_MOVE_ROUTE_MODES = CUSTOM_ROUTE_MODES


class DetourMoveMenuRecipe(Recipe):
    name = DETOUR_MOVE_MENU_RECIPE_NAME
    version = DETOUR_MOVE_MENU_RECIPE_VERSION
    equivalence_mode = EquivalenceMode.NOT_RUN

    def execute(self, request: RecipeExecutionRequest) -> RecipeExecutionResult:
        normalized = None
        opportunities: Mapping[str, Any] | None = None
        apply_result: Mapping[str, Any] | None = None
        repair_records: Mapping[str, Any] | None = None
        local_metrics: Mapping[str, Any] | None = None
        followup_metrics: Mapping[str, Any] | None = None
        try:
            if request.rw_worker is None:
                raise ValueError("detour_move_menu_requires_rapidwright")
            normalized = normalize_detour_move_menu_params(
                action_id=request.action_id,
                params=request.action_params,
                estimated_runtime_sec=_runtime_sec(request.catalog_entry),
                snapshot=request.snapshot,
            )
            feature_result = getattr(request.snapshot, "feature_extraction_result", None)
            feature_snapshot = getattr(feature_result, "feature_snapshot", None)
            if feature_snapshot is None:
                raise ValueError("detour_move_menu_requires_feature_snapshot")
            feature_snapshot_dict = feature_snapshot.to_dict()
            artifact_dir = _artifact_dir(request)
            opportunities = request.rw_worker.detour_move_opportunities(
                feature_snapshot=feature_snapshot_dict,
                group_ids=normalized.target_group_ids,
                max_paths_per_group=normalized.max_paths_per_group,
                min_detour_ratio=normalized.min_detour_ratio,
                max_candidates=normalized.max_candidates_per_group,
                max_impacted_nets_per_cell=normalized.max_impacted_nets_per_cell,
                max_total_impacted_nets=normalized.max_total_impacted_nets,
                max_net_loads=normalized.max_net_loads,
            ).result
            write_json(artifact_dir / "detour_move_opportunities.json", opportunities)
            write_json(
                artifact_dir / "selected_detour_moves.json",
                {"selected_moves": list(normalized.selected_moves)},
            )
            rw_candidate = artifact_dir / "detour_move_rw_candidate.dcp"
            apply_result = request.rw_worker.detour_move_apply_selection(
                feature_snapshot=feature_snapshot_dict,
                candidate_dcp_path=rw_candidate,
                group_ids=normalized.target_group_ids,
                selected_moves=normalized.selected_moves,
                max_paths_per_group=normalized.max_paths_per_group,
                min_detour_ratio=normalized.min_detour_ratio,
                max_candidates=normalized.max_candidates_per_group,
                max_moves_to_apply=normalized.max_moves_to_apply,
                max_impacted_nets_per_cell=normalized.max_impacted_nets_per_cell,
                max_total_impacted_nets=normalized.max_total_impacted_nets,
                max_net_loads=normalized.max_net_loads,
            ).result
            write_json(artifact_dir / "detour_move_apply.json", apply_result)
            repair_nets = _repair_net_names(apply_result)
            request.vivado_session.open_checkpoint(rw_candidate)
            repair_stdout = _repair_detour_move(
                vivado_session=request.vivado_session,
                route_mode=normalized.route_mode,
                repair_nets=repair_nets,
                timeout_sec=normalized.timeout_sec,
            )
            (artifact_dir / "detour_move_repair_stdout.log").write_text(
                repair_stdout,
                encoding="utf-8",
                errors="replace",
            )
            repair_records = _parse_route_repair_records(repair_stdout)
            local_metrics = asdict(
                request.vivado_session.query_contest_clock(request.contest_clock)
            )
            followup_outcome = run_custom_followup_if_allowed(
                request=request,
                followup=normalized.followup,
                local_metrics=local_metrics,
                artifact_dir=artifact_dir,
                timeout_sec=normalized.timeout_sec,
            )
            followup_metrics = followup_outcome.followup_metrics
            request.vivado_session.save_checkpoint(request.scratch_checkpoint_path)
            fast_gate = request.vivado_session.run_fast_gate()
        except Exception as exc:
            return _failed_result(
                request=request,
                normalized=normalized,
                opportunities=opportunities,
                apply_result=apply_result,
                repair_records=repair_records,
                local_metrics=local_metrics,
                followup_metrics=followup_metrics,
                failure_detail=f"{exc.__class__.__name__}: {exc}",
                failure_reason_code=_failure_reason_code(opportunities, apply_result),
            )

        provenance = _provenance(
            request=request,
            normalized=normalized,
            mutation_status=RecipeMutationStatus.MUTATED_SCRATCH,
            opportunities=opportunities,
            apply_result=apply_result,
            repair_records=repair_records,
            local_metrics=local_metrics,
            followup_metrics=followup_metrics,
            failure_detail=None,
            failure_reason_code=None,
        )
        return RecipeExecutionResult.mutated_scratch(
            scratch_checkpoint_path=request.scratch_checkpoint_path,
            action_params=request.action_params,
            provenance=provenance,
            fast_gate_evidence=fast_gate,
        )


class DetourMoveMenuNormalizedParams:
    def __init__(self, **kwargs: Any) -> None:
        self.__dict__.update(kwargs)

    def to_scope_data(self) -> dict[str, Any]:
        result = dict(self.__dict__)
        followup = result.get("followup")
        if hasattr(followup, "to_dict") and callable(followup.to_dict):
            result["followup"] = followup.to_dict()
        return result


def normalize_detour_move_menu_params(
    *,
    action_id: str,
    params: Mapping[str, Any],
    estimated_runtime_sec: int,
    snapshot: Any,
) -> DetourMoveMenuNormalizedParams:
    if action_id != ActionId.DETOUR_MOVE_MENU.value:
        raise ValueError("unsupported_detour_move_menu_action")
    unexpected = set(params) - {
        "target",
        "selected_moves",
        "route_mode",
        "max_paths_per_group",
        "max_candidates_per_group",
        "max_moves_to_apply",
        "max_impacted_nets_per_cell",
        "max_total_impacted_nets",
        "max_net_loads",
        "min_detour_ratio",
        "followup",
    }
    if unexpected:
        raise ValueError("unsupported_detour_move_menu_param")
    target = params.get("target")
    if not isinstance(target, Mapping):
        raise ValueError("invalid_detour_move_menu_target")
    selected_moves = _selected_moves(params.get("selected_moves"))
    max_moves_to_apply = _positive_int(params.get("max_moves_to_apply", 8), "max_moves_to_apply")
    if len(selected_moves) > max_moves_to_apply:
        raise ValueError("selected_detour_moves_exceed_cap")
    return DetourMoveMenuNormalizedParams(
        target_group_ids=resolve_target_group_ids(snapshot, target),
        selected_moves=selected_moves,
        route_mode=_enum(
            params.get("route_mode", "full_no_timing_relaxation"),
            DETOUR_MOVE_ROUTE_MODES,
            "route_mode",
        ),
        max_paths_per_group=_positive_int(
            params.get("max_paths_per_group", 8),
            "max_paths_per_group",
        ),
        max_candidates_per_group=_positive_int(
            params.get("max_candidates_per_group", 8),
            "max_candidates_per_group",
        ),
        max_moves_to_apply=max_moves_to_apply,
        max_impacted_nets_per_cell=_positive_int(
            params.get("max_impacted_nets_per_cell", 16),
            "max_impacted_nets_per_cell",
        ),
        max_total_impacted_nets=_positive_int(
            params.get("max_total_impacted_nets", 128),
            "max_total_impacted_nets",
        ),
        max_net_loads=_positive_int(params.get("max_net_loads", 128), "max_net_loads"),
        min_detour_ratio=_positive_float(
            params.get("min_detour_ratio", 1.0),
            "min_detour_ratio",
        ),
        followup=normalize_custom_followup(
            params.get("followup"),
            default_max_local_fmax_loss_mhz=3.0,
            error_prefix="detour_move_menu",
        ),
        timeout_sec=estimated_runtime_sec,
    )


def _failed_result(
    *,
    request: RecipeExecutionRequest,
    normalized: DetourMoveMenuNormalizedParams | None,
    opportunities: Mapping[str, Any] | None,
    apply_result: Mapping[str, Any] | None,
    repair_records: Mapping[str, Any] | None,
    local_metrics: Mapping[str, Any] | None,
    followup_metrics: Mapping[str, Any] | None,
    failure_detail: str,
    failure_reason_code: str,
) -> RecipeExecutionResult:
    provenance = _provenance(
        request=request,
        normalized=normalized,
        mutation_status=RecipeMutationStatus.FAILED,
        opportunities=opportunities,
        apply_result=apply_result,
        repair_records=repair_records,
        local_metrics=local_metrics,
        followup_metrics=followup_metrics,
        failure_detail=failure_detail,
        failure_reason_code=failure_reason_code,
    )
    return RecipeExecutionResult.failed(
        scratch_checkpoint_path=request.scratch_checkpoint_path,
        action_params=request.action_params,
        provenance=provenance,
        failure_reason_code=failure_reason_code,
    )


def _failure_reason_code(
    opportunities: Mapping[str, Any] | None,
    apply_result: Mapping[str, Any] | None,
) -> str:
    if apply_result is not None:
        return DETOUR_MOVE_MENU_FAILED
    if _opportunity_count(opportunities) > 0:
        return DETOUR_MOVE_MENU_FAILED
    return DETOUR_MOVE_MENU_NOT_APPLICABLE


def _opportunity_count(opportunities: Mapping[str, Any] | None) -> int:
    if not isinstance(opportunities, Mapping):
        return 0
    candidates = opportunities.get("candidates")
    if not isinstance(candidates, Sequence) or isinstance(
        candidates,
        (str, bytes, bytearray),
    ):
        return 0
    return len(candidates)


def _provenance(
    *,
    request: RecipeExecutionRequest,
    normalized: DetourMoveMenuNormalizedParams | None,
    mutation_status: RecipeMutationStatus,
    opportunities: Mapping[str, Any] | None,
    apply_result: Mapping[str, Any] | None,
    repair_records: Mapping[str, Any] | None,
    local_metrics: Mapping[str, Any] | None,
    followup_metrics: Mapping[str, Any] | None,
    failure_detail: str | None,
    failure_reason_code: str | None,
) -> RecipeProvenance:
    scope_data = {
        "recipe": DETOUR_MOVE_MENU_RECIPE_NAME,
        "recipe_version": DETOUR_MOVE_MENU_RECIPE_VERSION,
        "target_candidate_group_ids": (
            [] if normalized is None else list(normalized.target_group_ids)
        ),
        "parameters": {} if normalized is None else normalized.to_scope_data(),
        "opportunities": {} if opportunities is None else dict(opportunities),
        "apply_result": {} if apply_result is None else dict(apply_result),
        "repair_records": {} if repair_records is None else dict(repair_records),
        "local_metrics": {} if local_metrics is None else dict(local_metrics),
        "followup_metrics": {} if followup_metrics is None else dict(followup_metrics),
        "followup": (
            None
            if normalized is None or getattr(normalized, "followup", None) is None
            else normalized.followup.to_dict()
        ),
        "source_checkpoint_identity": (
            None
            if request.source_checkpoint_identity is None
            else request.source_checkpoint_identity.to_dict()
            if hasattr(request.source_checkpoint_identity, "to_dict")
            else request.source_checkpoint_identity
        ),
        "failure_detail": failure_detail,
    }
    return RecipeProvenance(
        candidate_id=request.candidate_id,
        iteration=request.iteration,
        action_id=request.action_id,
        preset_ref=request.catalog_entry.preset_ref,
        action_params=dict(request.action_params),
        scratch_checkpoint_path=request.scratch_checkpoint_path,
        mutation_status=mutation_status,
        recipe_name=DETOUR_MOVE_MENU_RECIPE_NAME,
        scope_kind=RecipeScopeKind.DETOUR_MOVE_MENU,
        scope_data=scope_data,
        failure_reason_code=failure_reason_code,
        equivalence_mode=EquivalenceMode.NOT_RUN,
        recipe_version=DETOUR_MOVE_MENU_RECIPE_VERSION,
    )


def _repair_detour_move(
    *,
    vivado_session: Any,
    route_mode: str,
    repair_nets: Sequence[str],
    timeout_sec: int,
) -> str:
    if route_mode == "selected_nets_delay":
        return vivado_session.run_route_repair(
            repair_mode="targeted_nets_delay",
            net_names=repair_nets,
            pin_names=(),
            timeout_sec=timeout_sec,
            recipe_family="detour_move",
        ).stdout
    directive_by_mode = {
        "full_default": "Default",
        "full_explore": "Explore",
        "full_no_timing_relaxation": "NoTimingRelaxation",
        "full_higher_delay_cost": "HigherDelayCost",
    }
    directive = directive_by_mode.get(route_mode)
    if directive is None:
        raise ValueError(f"invalid_detour_move_route_mode: {route_mode}")
    return vivado_session.run_tcl(
        f"route_design -directive {tcl_word(directive)}",
        timeout_sec=timeout_sec,
        operation="detour_move_route_repair",
    ).stdout


def _repair_net_names(apply_result: Mapping[str, Any]) -> list[str]:
    for key in ("ripup_nets", "impacted_nets"):
        names = apply_result.get(key)
        if isinstance(names, Sequence) and not isinstance(names, (str, bytes, bytearray)):
            result = [str(value) for value in names if str(value)]
            if result:
                return list(dict.fromkeys(result))
    raise ValueError("detour_move_apply_missing_repair_nets")


def _parse_route_repair_records(stdout: str) -> dict[str, list[dict[str, str]]]:
    records: dict[str, list[dict[str, str]]] = {}
    for line in stdout.splitlines():
        if not line.startswith("FPL26_ROUTE_REPAIR"):
            continue
        parts = line.split()
        record: dict[str, str] = {}
        for token in parts[1:]:
            if "=" in token:
                key, value = token.split("=", 1)
                record[key] = value
        records.setdefault(parts[0], []).append(record)
    return records


def _selected_moves(value: Any) -> tuple[dict[str, str], ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise ValueError("selected_moves must be a list")
    selected: list[dict[str, str]] = []
    for item in value:
        if not isinstance(item, Mapping):
            raise ValueError("selected_moves items must be objects")
        move_id = _string(item.get("move_id"), "move_id")
        profile = _enum(item.get("profile"), DETOUR_MOVE_PROFILES, "profile")
        selected.append({"move_id": move_id, "profile": profile})
    if not selected:
        raise ValueError("selected_moves must not be empty")
    return tuple(selected)


def _enum(value: Any, allowed: Sequence[str], field: str) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise ValueError(f"invalid_detour_move_menu_{field}")
    return value


def _string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value.strip()


def _positive_int(value: Any, field: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ValueError(f"{field} must be a positive integer")
    return int(value)


def _positive_float(value: Any, field: str) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0.0:
        raise ValueError(f"{field} must be a positive number")
    return float(value)


def _runtime_sec(preset: ActionPreset) -> int:
    value = getattr(preset, "estimated_runtime_sec", None)
    if isinstance(value, int) and value > 0:
        return value
    return 600


def _artifact_dir(request: RecipeExecutionRequest) -> Path:
    path = Path(request.artifact_dir or request.scratch_checkpoint_path.with_suffix(".artifacts"))
    path.mkdir(parents=True, exist_ok=True)
    return path
