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
    parse_ripup_route_repair_records,
    resolve_target_group_ids,
    run_ripup_route_repair,
    run_custom_followup_if_allowed,
    write_json,
)
from fpl26_agent.types import ActionId, EquivalenceMode


ROUTE_REGION_REPAIR_RECIPE_NAME = "route_region_repair"
ROUTE_REGION_REPAIR_RECIPE_VERSION = "route-region-repair-v1"
ROUTE_REGION_REPAIR_FAILED = "route_region_repair_failed"
ROUTE_REGION_REPAIR_NOT_APPLICABLE = "route_region_repair_not_applicable"

ROUTE_REGION_RIPUP_MODES = ("path_nets", "shared_route_region", "route_halo")
ROUTE_REGION_ROUTE_MODES = CUSTOM_ROUTE_MODES


class RouteRegionRepairRecipe(Recipe):
    name = ROUTE_REGION_REPAIR_RECIPE_NAME
    version = ROUTE_REGION_REPAIR_RECIPE_VERSION
    equivalence_mode = EquivalenceMode.NOT_RUN

    def execute(self, request: RecipeExecutionRequest) -> RecipeExecutionResult:
        normalized = None
        scope: Mapping[str, Any] | None = None
        repair_records: Mapping[str, Any] | None = None
        local_metrics: Mapping[str, Any] | None = None
        followup_metrics: Mapping[str, Any] | None = None
        try:
            if request.rw_worker is None:
                raise ValueError("route_region_repair_requires_rapidwright")
            normalized = normalize_route_region_repair_params(
                action_id=request.action_id,
                params=request.action_params,
                estimated_runtime_sec=_runtime_sec(request.catalog_entry),
                snapshot=request.snapshot,
            )
            feature_result = getattr(request.snapshot, "feature_extraction_result", None)
            feature_snapshot = getattr(feature_result, "feature_snapshot", None)
            if feature_snapshot is None:
                raise ValueError("route_region_repair_requires_feature_snapshot")
            feature_snapshot_dict = feature_snapshot.to_dict()
            artifact_dir = _artifact_dir(request)
            scope = request.rw_worker.plan_route_region_repair_scope(
                feature_snapshot=feature_snapshot_dict,
                group_ids=normalized.target_group_ids,
                ripup_mode=normalized.ripup_mode,
                max_paths_per_group=normalized.max_paths_per_group,
                max_ripup_nets=normalized.max_ripup_nets,
                max_net_loads=normalized.max_net_loads,
                route_halo_tiles=normalized.route_halo_tiles,
            ).result
            write_json(artifact_dir / "route_region_repair_scope.json", scope)
            repair_nets = _ripup_net_names(scope)
            repair_stdout = run_ripup_route_repair(
                vivado_session=request.vivado_session,
                route_mode=normalized.route_mode,
                net_names=repair_nets,
                timeout_sec=normalized.timeout_sec,
            )
            (artifact_dir / "route_region_repair_stdout.log").write_text(
                repair_stdout,
                encoding="utf-8",
                errors="replace",
            )
            repair_records = parse_ripup_route_repair_records(repair_stdout)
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
                scope=scope,
                repair_records=repair_records,
                local_metrics=local_metrics,
                followup_metrics=followup_metrics,
                failure_detail=f"{exc.__class__.__name__}: {exc}",
                failure_reason_code=(
                    ROUTE_REGION_REPAIR_NOT_APPLICABLE
                    if scope is None
                    else ROUTE_REGION_REPAIR_FAILED
                ),
            )

        provenance = _provenance(
            request=request,
            normalized=normalized,
            mutation_status=RecipeMutationStatus.MUTATED_SCRATCH,
            scope=scope,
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


class RouteRegionRepairNormalizedParams:
    def __init__(self, **kwargs: Any) -> None:
        self.__dict__.update(kwargs)

    def to_scope_data(self) -> dict[str, Any]:
        result = dict(self.__dict__)
        followup = result.get("followup")
        if hasattr(followup, "to_dict") and callable(followup.to_dict):
            result["followup"] = followup.to_dict()
        return result


def normalize_route_region_repair_params(
    *,
    action_id: str,
    params: Mapping[str, Any],
    estimated_runtime_sec: int,
    snapshot: Any,
) -> RouteRegionRepairNormalizedParams:
    if action_id != ActionId.ROUTE_REGION_REPAIR.value:
        raise ValueError("unsupported_route_region_repair_action")
    unexpected = set(params) - {
        "target",
        "ripup_mode",
        "route_mode",
        "max_paths_per_group",
        "max_ripup_nets",
        "max_net_loads",
        "route_halo_tiles",
        "followup",
    }
    if unexpected:
        raise ValueError("unsupported_route_region_repair_param")
    target = params.get("target")
    if not isinstance(target, Mapping):
        raise ValueError("invalid_route_region_repair_target")
    return RouteRegionRepairNormalizedParams(
        target_group_ids=resolve_target_group_ids(snapshot, target),
        ripup_mode=_enum(
            params.get("ripup_mode", "shared_route_region"),
            ROUTE_REGION_RIPUP_MODES,
            "ripup_mode",
        ),
        route_mode=_enum(
            params.get("route_mode", "selected_nets_delay"),
            ROUTE_REGION_ROUTE_MODES,
            "route_mode",
        ),
        max_paths_per_group=_positive_int(
            params.get("max_paths_per_group", 8),
            "max_paths_per_group",
        ),
        max_ripup_nets=_positive_int(params.get("max_ripup_nets", 256), "max_ripup_nets"),
        max_net_loads=_positive_int(params.get("max_net_loads", 128), "max_net_loads"),
        route_halo_tiles=_non_negative_int(
            params.get("route_halo_tiles", 1),
            "route_halo_tiles",
        ),
        followup=normalize_custom_followup(
            params.get("followup"),
            default_required_local_delta_fmax_mhz=-3.0,
            error_prefix="route_region_repair",
        ),
        timeout_sec=_runtime_value(estimated_runtime_sec),
    )


def _failed_result(
    *,
    request: RecipeExecutionRequest,
    normalized: RouteRegionRepairNormalizedParams | None,
    scope: Mapping[str, Any] | None,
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
        scope=scope,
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


def _provenance(
    *,
    request: RecipeExecutionRequest,
    normalized: RouteRegionRepairNormalizedParams | None,
    mutation_status: RecipeMutationStatus,
    scope: Mapping[str, Any] | None,
    repair_records: Mapping[str, Any] | None,
    local_metrics: Mapping[str, Any] | None,
    followup_metrics: Mapping[str, Any] | None,
    failure_detail: str | None,
    failure_reason_code: str | None,
) -> RecipeProvenance:
    scope_data = {
        "recipe": ROUTE_REGION_REPAIR_RECIPE_NAME,
        "recipe_version": ROUTE_REGION_REPAIR_RECIPE_VERSION,
        "target_candidate_group_ids": (
            [] if normalized is None else list(normalized.target_group_ids)
        ),
        "parameters": {} if normalized is None else normalized.to_scope_data(),
        "scope": {} if scope is None else dict(scope),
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
        recipe_name=ROUTE_REGION_REPAIR_RECIPE_NAME,
        scope_kind=RecipeScopeKind.ROUTE_REGION_REPAIR,
        scope_data=scope_data,
        failure_reason_code=failure_reason_code,
        equivalence_mode=EquivalenceMode.NOT_RUN,
        recipe_version=ROUTE_REGION_REPAIR_RECIPE_VERSION,
    )


def _ripup_net_names(scope: Mapping[str, Any]) -> list[str]:
    names = scope.get("ripup_nets")
    if isinstance(names, Sequence) and not isinstance(names, (str, bytes, bytearray)):
        result = [str(value) for value in names if str(value)]
        if result:
            return list(dict.fromkeys(result))
    repair_scope = scope.get("repair_scope")
    if isinstance(repair_scope, Mapping):
        names = repair_scope.get("net_names")
        if isinstance(names, Sequence) and not isinstance(names, (str, bytes, bytearray)):
            result = [str(value) for value in names if str(value)]
            if result:
                return list(dict.fromkeys(result))
    raise ValueError("route_region_repair_scope_missing_ripup_nets")


def _enum(value: Any, allowed: Sequence[str], field: str) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise ValueError(f"invalid_route_region_repair_{field}")
    return value


def _positive_int(value: Any, field: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ValueError(f"{field} must be a positive integer")
    return int(value)


def _non_negative_int(value: Any, field: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ValueError(f"{field} must be a non-negative integer")
    return int(value)


def _runtime_sec(preset: ActionPreset) -> int:
    return _runtime_value(getattr(preset, "estimated_runtime_sec", None))


def _runtime_value(value: Any) -> int:
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return value
    return 600


def _artifact_dir(request: RecipeExecutionRequest) -> Path:
    path = Path(request.artifact_dir or request.scratch_checkpoint_path.with_suffix(".artifacts"))
    path.mkdir(parents=True, exist_ok=True)
    return path
