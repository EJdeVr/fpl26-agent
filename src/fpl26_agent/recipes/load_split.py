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
    CustomRecipeFollowup,
    candidate_group_ids,
    normalize_custom_followup,
    resolve_target_group_ids,
    run_custom_followup_if_allowed,
    write_json,
)
from fpl26_agent.sessions.vivado_session import tcl_word
from fpl26_agent.types import ActionId, EquivalenceMode


LOAD_SPLIT_RECIPE_NAME = "load_split"
LOAD_SPLIT_RECIPE_VERSION = "load-split-v1"
LOAD_SPLIT_FAILED = "load_split_failed"
LOAD_SPLIT_NOT_APPLICABLE = "load_split_not_applicable"

LOAD_SPLIT_FAMILIES = ("high_fanout", "lut_spread", "critical_ff_fanout")
LOAD_SPLIT_ROUTE_MODES = CUSTOM_ROUTE_MODES


class LoadSplitRecipe(Recipe):
    name = LOAD_SPLIT_RECIPE_NAME
    version = LOAD_SPLIT_RECIPE_VERSION
    equivalence_mode = EquivalenceMode.NOT_RUN

    def execute(self, request: RecipeExecutionRequest) -> RecipeExecutionResult:
        normalized = None
        menu: Mapping[str, Any] | None = None
        apply_result: Mapping[str, Any] | None = None
        repair_stdout: str | None = None
        repair_records: Mapping[str, Any] | None = None
        local_metrics: Mapping[str, Any] | None = None
        followup_metrics: Mapping[str, Any] | None = None
        try:
            if request.rw_worker is None:
                raise ValueError("load_split_requires_rapidwright")
            normalized = normalize_load_split_params(
                action_id=request.action_id,
                params=request.action_params,
                estimated_runtime_sec=_runtime_sec(request.catalog_entry),
                snapshot=request.snapshot,
            )
            feature_result = getattr(request.snapshot, "feature_extraction_result", None)
            feature_snapshot = getattr(feature_result, "feature_snapshot", None)
            if feature_snapshot is None:
                raise ValueError("load_split_requires_feature_snapshot")
            feature_snapshot_dict = feature_snapshot.to_dict()
            artifact_dir = _artifact_dir(request)
            menu = request.rw_worker.load_split_opportunities(
                feature_snapshot=feature_snapshot_dict,
                group_ids=normalized.target_group_ids,
                families=normalized.families,
                max_candidates_per_group=normalized.max_candidates_per_group,
                max_paths_per_group=normalized.max_paths_per_group,
                slack_window_ns=normalized.slack_window_ns,
                high_fanout_min=normalized.high_fanout_min,
                lut_spread_min_fanout=normalized.lut_spread_min_fanout,
                lut_spread_max_fanout=normalized.lut_spread_max_fanout,
                lut_spread_min_tiles=normalized.lut_spread_min_tiles,
                critical_ff_min_fanout=normalized.critical_ff_min_fanout,
                max_split_factor=normalized.max_split_factor,
                lut_max_split_factor=normalized.lut_max_split_factor,
                critical_ff_max_split_factor=normalized.critical_ff_max_split_factor,
                allow_control_nets=normalized.allow_control_nets,
            ).result
            write_json(artifact_dir / "load_split_opportunities.json", menu)
            selected_splits = [
                {
                    "candidate_id": normalized.candidate_id,
                    "split_factor": normalized.split_factor,
                }
            ]
            write_json(artifact_dir / "selected_splits.json", {"selected_splits": selected_splits})
            rw_candidate = artifact_dir / "load_split_rw_candidate.dcp"
            apply_result = request.rw_worker.load_split_apply_selection(
                feature_snapshot=feature_snapshot_dict,
                candidate_dcp_path=rw_candidate,
                group_ids=normalized.target_group_ids,
                families=normalized.families,
                selected_splits=selected_splits,
                max_candidates_per_group=normalized.max_candidates_per_group,
                max_paths_per_group=normalized.max_paths_per_group,
                slack_window_ns=normalized.slack_window_ns,
                high_fanout_min=normalized.high_fanout_min,
                lut_spread_min_fanout=normalized.lut_spread_min_fanout,
                lut_spread_max_fanout=normalized.lut_spread_max_fanout,
                lut_spread_min_tiles=normalized.lut_spread_min_tiles,
                critical_ff_min_fanout=normalized.critical_ff_min_fanout,
                max_split_factor=normalized.max_split_factor,
                lut_max_split_factor=normalized.lut_max_split_factor,
                critical_ff_max_split_factor=normalized.critical_ff_max_split_factor,
                only_use_empty_sites=normalized.only_use_empty_sites,
                allow_control_nets=normalized.allow_control_nets,
            ).result
            write_json(artifact_dir / "load_split_apply.json", apply_result)
            repair_nets = _repair_net_names(apply_result)
            request.vivado_session.open_checkpoint(rw_candidate)
            repair_stdout = _repair_load_split(
                vivado_session=request.vivado_session,
                route_mode=normalized.route_mode,
                repair_nets=repair_nets,
                timeout_sec=normalized.timeout_sec,
            )
            (artifact_dir / "load_split_repair_stdout.log").write_text(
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
                menu=menu,
                apply_result=apply_result,
                repair_records=repair_records,
                local_metrics=local_metrics,
                followup_metrics=followup_metrics,
                failure_detail=f"{exc.__class__.__name__}: {exc}",
                failure_reason_code=(
                    LOAD_SPLIT_NOT_APPLICABLE
                    if apply_result is None
                    else LOAD_SPLIT_FAILED
                ),
            )

        provenance = _provenance(
            request=request,
            normalized=normalized,
            mutation_status=RecipeMutationStatus.MUTATED_SCRATCH,
            menu=menu,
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


class LoadSplitNormalizedParams:
    def __init__(self, **kwargs: Any) -> None:
        self.__dict__.update(kwargs)

    def to_scope_data(self) -> dict[str, Any]:
        result = dict(self.__dict__)
        followup = result.get("followup")
        if hasattr(followup, "to_dict") and callable(followup.to_dict):
            result["followup"] = followup.to_dict()
        return result


def normalize_load_split_params(
    *,
    action_id: str,
    params: Mapping[str, Any],
    estimated_runtime_sec: int,
    snapshot: Any,
) -> LoadSplitNormalizedParams:
    if action_id != ActionId.LOAD_SPLIT.value:
        raise ValueError("unsupported_load_split_action")
    unexpected = set(params) - {
        "target",
        "candidate_id",
        "split_factor",
        "families",
        "route_mode",
        "max_candidates_per_group",
        "max_paths_per_group",
        "slack_window_ns",
        "high_fanout_min",
        "lut_spread_min_fanout",
        "lut_spread_max_fanout",
        "lut_spread_min_tiles",
        "critical_ff_min_fanout",
        "max_split_factor",
        "lut_max_split_factor",
        "critical_ff_max_split_factor",
        "only_use_empty_sites",
        "allow_control_nets",
        "followup",
    }
    if unexpected:
        raise ValueError("unsupported_load_split_param")
    target = params.get("target")
    if not isinstance(target, Mapping):
        raise ValueError("invalid_load_split_target")
    candidate_id = _string(params.get("candidate_id"), "candidate_id")
    split_factor = _positive_int(params.get("split_factor"), "split_factor")
    families = _families(params.get("families"))
    route_mode = _enum(
        params.get("route_mode", "selected_nets_delay"),
        LOAD_SPLIT_ROUTE_MODES,
        "route_mode",
    )
    return LoadSplitNormalizedParams(
        target_group_ids=resolve_target_group_ids(snapshot, target),
        candidate_id=candidate_id,
        split_factor=split_factor,
        families=families,
        route_mode=route_mode,
        max_candidates_per_group=_positive_int(
            params.get("max_candidates_per_group", 4),
            "max_candidates_per_group",
        ),
        max_paths_per_group=_positive_int(
            params.get("max_paths_per_group", 500),
            "max_paths_per_group",
        ),
        slack_window_ns=_non_negative_float(
            params.get("slack_window_ns", 0.25),
            "slack_window_ns",
        ),
        high_fanout_min=_positive_int(params.get("high_fanout_min", 100), "high_fanout_min"),
        lut_spread_min_fanout=_positive_int(
            params.get("lut_spread_min_fanout", 4),
            "lut_spread_min_fanout",
        ),
        lut_spread_max_fanout=_positive_int(
            params.get("lut_spread_max_fanout", 80),
            "lut_spread_max_fanout",
        ),
        lut_spread_min_tiles=_positive_int(
            params.get("lut_spread_min_tiles", 24),
            "lut_spread_min_tiles",
        ),
        critical_ff_min_fanout=_positive_int(
            params.get("critical_ff_min_fanout", 3),
            "critical_ff_min_fanout",
        ),
        max_split_factor=_positive_int(params.get("max_split_factor", 8), "max_split_factor"),
        lut_max_split_factor=_positive_int(
            params.get("lut_max_split_factor", 4),
            "lut_max_split_factor",
        ),
        critical_ff_max_split_factor=_positive_int(
            params.get("critical_ff_max_split_factor", 4),
            "critical_ff_max_split_factor",
        ),
        only_use_empty_sites=bool(params.get("only_use_empty_sites", True)),
        allow_control_nets=bool(params.get("allow_control_nets", False)),
        followup=normalize_custom_followup(
            params.get("followup"),
            default_max_local_fmax_loss_mhz=3.0,
            error_prefix="load_split",
        ),
        timeout_sec=estimated_runtime_sec,
    )


def _failed_result(
    *,
    request: RecipeExecutionRequest,
    normalized: LoadSplitNormalizedParams | None,
    menu: Mapping[str, Any] | None,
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
        menu=menu,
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


def _provenance(
    *,
    request: RecipeExecutionRequest,
    normalized: LoadSplitNormalizedParams | None,
    mutation_status: RecipeMutationStatus,
    menu: Mapping[str, Any] | None,
    apply_result: Mapping[str, Any] | None,
    repair_records: Mapping[str, Any] | None,
    local_metrics: Mapping[str, Any] | None,
    followup_metrics: Mapping[str, Any] | None,
    failure_detail: str | None,
    failure_reason_code: str | None,
) -> RecipeProvenance:
    scope_data = {
        "recipe": LOAD_SPLIT_RECIPE_NAME,
        "recipe_version": LOAD_SPLIT_RECIPE_VERSION,
        "target_candidate_group_ids": (
            [] if normalized is None else list(normalized.target_group_ids)
        ),
        "parameters": {} if normalized is None else normalized.to_scope_data(),
        "candidate_menu": {} if menu is None else dict(menu),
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
        recipe_name=LOAD_SPLIT_RECIPE_NAME,
        scope_kind=RecipeScopeKind.LOAD_SPLIT,
        scope_data=scope_data,
        failure_reason_code=failure_reason_code,
        equivalence_mode=EquivalenceMode.NOT_RUN,
        recipe_version=LOAD_SPLIT_RECIPE_VERSION,
    )


def _repair_load_split(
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
            recipe_family="load_split",
        ).stdout
    directive_by_mode = {
        "full_default": "Default",
        "full_no_timing_relaxation": "NoTimingRelaxation",
        "full_higher_delay_cost": "HigherDelayCost",
        "full_explore": "Explore",
    }
    directive = directive_by_mode.get(route_mode)
    if directive is None:
        raise ValueError(f"invalid_load_split_route_mode: {route_mode}")
    script = f"route_design -directive {tcl_word(directive)}"
    return vivado_session.run_tcl(
        script,
        timeout_sec=timeout_sec,
        operation="load_split_route_repair",
    ).stdout


def _repair_net_names(apply_result: Mapping[str, Any]) -> list[str]:
    repair_scope = apply_result.get("repair_scope")
    if isinstance(repair_scope, Mapping):
        names = repair_scope.get("net_names")
        if isinstance(names, Sequence) and not isinstance(names, (str, bytes, bytearray)):
            return [str(value) for value in names if str(value)]
    names = []
    for item in apply_result.get("selected_splits", []):
        if isinstance(item, Mapping) and item.get("net"):
            names.append(str(item["net"]))
    if not names:
        raise ValueError("load_split_apply_missing_repair_nets")
    return list(dict.fromkeys(names))


def _parse_route_repair_records(stdout: str) -> dict[str, list[dict[str, str]]]:
    records: dict[str, list[dict[str, str]]] = {}
    for line in stdout.splitlines():
        if not line.startswith("FPL26_ROUTE_REPAIR"):
            continue
        parts = line.split()
        if not parts:
            continue
        record: dict[str, str] = {}
        for token in parts[1:]:
            if "=" in token:
                key, value = token.split("=", 1)
                record[key] = value
        records.setdefault(parts[0], []).append(record)
    return records


def _families(value: Any) -> tuple[str, ...]:
    if value is None:
        return LOAD_SPLIT_FAMILIES
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise ValueError("families must be a list")
    result = tuple(str(item) for item in value)
    if not result or any(item not in LOAD_SPLIT_FAMILIES for item in result):
        raise ValueError("invalid_load_split_family")
    return result


def _enum(value: Any, allowed: Sequence[str], field: str) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise ValueError(f"invalid_load_split_{field}")
    return value


def _string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value.strip()


def _positive_int(value: Any, field: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ValueError(f"{field} must be a positive integer")
    return int(value)


def _non_negative_float(value: Any, field: str) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0:
        raise ValueError(f"{field} must be a non-negative number")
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
