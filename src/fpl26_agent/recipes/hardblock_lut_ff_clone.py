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


HARDBLOCK_LUT_FF_CLONE_RECIPE_NAME = "hardblock_lut_ff_clone"
HARDBLOCK_LUT_FF_CLONE_RECIPE_VERSION = "hardblock-lut-ff-clone-v1"
HARDBLOCK_LUT_FF_CLONE_FAILED = "hardblock_lut_ff_clone_failed"
HARDBLOCK_LUT_FF_CLONE_NOT_APPLICABLE = "hardblock_lut_ff_clone_not_applicable"

HARDBLOCK_LUT_FF_CLONE_FAMILIES = ("hardblock_input_driver",)
HARDBLOCK_LUT_FF_CLONE_SCOPES = ("rw_auto_split_hardblock_interface_net",)
HARDBLOCK_LUT_FF_CLONE_ROUTE_MODES = CUSTOM_ROUTE_MODES


class HardblockLutFfCloneRecipe(Recipe):
    name = HARDBLOCK_LUT_FF_CLONE_RECIPE_NAME
    version = HARDBLOCK_LUT_FF_CLONE_RECIPE_VERSION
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
                raise ValueError("hardblock_lut_ff_clone_requires_rapidwright")
            normalized = normalize_hardblock_lut_ff_clone_params(
                action_id=request.action_id,
                params=request.action_params,
                estimated_runtime_sec=_runtime_sec(request.catalog_entry),
                snapshot=request.snapshot,
            )
            feature_result = getattr(request.snapshot, "feature_extraction_result", None)
            feature_snapshot = getattr(feature_result, "feature_snapshot", None)
            if feature_snapshot is None:
                raise ValueError("hardblock_lut_ff_clone_requires_feature_snapshot")
            feature_snapshot_dict = feature_snapshot.to_dict()
            artifact_dir = _artifact_dir(request)
            opportunities = request.rw_worker.hardblock_lut_ff_clone_opportunities(
                feature_snapshot=feature_snapshot_dict,
                group_ids=normalized.target_group_ids,
                families=normalized.families,
                max_paths_per_group=normalized.max_paths_per_group,
                max_candidates_per_group=normalized.max_candidates_per_group,
                min_fanout=normalized.min_fanout,
                max_fanout=normalized.max_fanout,
                slack_window_ns=normalized.slack_window_ns,
                allow_control_nets=normalized.allow_control_nets,
            ).result
            write_json(artifact_dir / "hardblock_lut_ff_clone_opportunities.json", opportunities)
            selected_clones = [
                {
                    "candidate_id": normalized.candidate_id,
                    "clone_scope": normalized.clone_scope,
                }
            ]
            write_json(artifact_dir / "selected_clones.json", {"selected_clones": selected_clones})
            rw_candidate = artifact_dir / "hardblock_lut_ff_clone_rw_candidate.dcp"
            apply_result = request.rw_worker.hardblock_lut_ff_clone_apply(
                feature_snapshot=feature_snapshot_dict,
                candidate_dcp_path=rw_candidate,
                selected_clones=selected_clones,
                group_ids=normalized.target_group_ids,
                families=normalized.families,
                max_paths_per_group=normalized.max_paths_per_group,
                max_candidates_per_group=normalized.max_candidates_per_group,
                min_fanout=normalized.min_fanout,
                max_fanout=normalized.max_fanout,
                slack_window_ns=normalized.slack_window_ns,
                only_use_empty_sites=normalized.only_use_empty_sites,
                allow_control_nets=normalized.allow_control_nets,
            ).result
            write_json(artifact_dir / "hardblock_lut_ff_clone_apply.json", apply_result)
            repair_nets = _repair_net_names(apply_result)
            request.vivado_session.open_checkpoint(rw_candidate)
            repair_stdout = _repair(
                vivado_session=request.vivado_session,
                route_mode=normalized.route_mode,
                repair_nets=repair_nets,
                timeout_sec=normalized.timeout_sec,
            )
            (artifact_dir / "hardblock_lut_ff_clone_repair_stdout.log").write_text(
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
                failure_reason_code=(
                    HARDBLOCK_LUT_FF_CLONE_NOT_APPLICABLE
                    if apply_result is None
                    else HARDBLOCK_LUT_FF_CLONE_FAILED
                ),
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


class HardblockLutFfCloneNormalizedParams:
    def __init__(self, **kwargs: Any) -> None:
        self.__dict__.update(kwargs)

    def to_scope_data(self) -> dict[str, Any]:
        result = dict(self.__dict__)
        followup = result.get("followup")
        if hasattr(followup, "to_dict") and callable(followup.to_dict):
            result["followup"] = followup.to_dict()
        return result


def normalize_hardblock_lut_ff_clone_params(
    *,
    action_id: str,
    params: Mapping[str, Any],
    estimated_runtime_sec: int,
    snapshot: Any,
) -> HardblockLutFfCloneNormalizedParams:
    if action_id != ActionId.HARDBLOCK_LUT_FF_CLONE.value:
        raise ValueError("unsupported_hardblock_lut_ff_clone_action")
    unexpected = set(params) - {
        "target",
        "candidate_id",
        "clone_scope",
        "families",
        "route_mode",
        "max_paths_per_group",
        "max_candidates_per_group",
        "min_fanout",
        "max_fanout",
        "slack_window_ns",
        "only_use_empty_sites",
        "allow_control_nets",
        "followup",
    }
    if unexpected:
        raise ValueError("unsupported_hardblock_lut_ff_clone_param")
    target = params.get("target")
    if not isinstance(target, Mapping):
        raise ValueError("invalid_hardblock_lut_ff_clone_target")
    return HardblockLutFfCloneNormalizedParams(
        target_group_ids=resolve_target_group_ids(snapshot, target),
        candidate_id=_string(params.get("candidate_id"), "candidate_id"),
        clone_scope=_enum(
            params.get("clone_scope", HARDBLOCK_LUT_FF_CLONE_SCOPES[0]),
            HARDBLOCK_LUT_FF_CLONE_SCOPES,
            "clone_scope",
        ),
        families=_families(params.get("families")),
        route_mode=_enum(
            params.get("route_mode", "full_no_timing_relaxation"),
            HARDBLOCK_LUT_FF_CLONE_ROUTE_MODES,
            "route_mode",
        ),
        max_paths_per_group=_positive_int(
            params.get("max_paths_per_group", 8),
            "max_paths_per_group",
        ),
        max_candidates_per_group=_positive_int(
            params.get("max_candidates_per_group", 4),
            "max_candidates_per_group",
        ),
        min_fanout=_positive_int(params.get("min_fanout", 2), "min_fanout"),
        max_fanout=_positive_int(params.get("max_fanout", 512), "max_fanout"),
        slack_window_ns=_non_negative_float(
            params.get("slack_window_ns", 0.25),
            "slack_window_ns",
        ),
        only_use_empty_sites=bool(params.get("only_use_empty_sites", True)),
        allow_control_nets=bool(params.get("allow_control_nets", False)),
        followup=normalize_custom_followup(
            params.get("followup"),
            default_max_local_fmax_loss_mhz=3.0,
            error_prefix="hardblock_lut_ff_clone",
        ),
        timeout_sec=estimated_runtime_sec,
    )


def _failed_result(
    *,
    request: RecipeExecutionRequest,
    normalized: HardblockLutFfCloneNormalizedParams | None,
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


def _provenance(
    *,
    request: RecipeExecutionRequest,
    normalized: HardblockLutFfCloneNormalizedParams | None,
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
        "recipe": HARDBLOCK_LUT_FF_CLONE_RECIPE_NAME,
        "recipe_version": HARDBLOCK_LUT_FF_CLONE_RECIPE_VERSION,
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
        recipe_name=HARDBLOCK_LUT_FF_CLONE_RECIPE_NAME,
        scope_kind=RecipeScopeKind.HARDBLOCK_LUT_FF_CLONE,
        scope_data=scope_data,
        failure_reason_code=failure_reason_code,
        equivalence_mode=EquivalenceMode.NOT_RUN,
        recipe_version=HARDBLOCK_LUT_FF_CLONE_RECIPE_VERSION,
    )


def _repair(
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
            recipe_family="hardblock_lut_ff_clone",
        ).stdout
    directive_by_mode = {
        "full_default": "Default",
        "full_no_timing_relaxation": "NoTimingRelaxation",
        "full_higher_delay_cost": "HigherDelayCost",
        "full_explore": "Explore",
    }
    directive = directive_by_mode.get(route_mode)
    if directive is None:
        raise ValueError(f"invalid_hardblock_lut_ff_clone_route_mode: {route_mode}")
    return vivado_session.run_tcl(
        f"route_design -directive {tcl_word(directive)}",
        timeout_sec=timeout_sec,
        operation="hardblock_lut_ff_clone_route_repair",
    ).stdout


def _repair_net_names(apply_result: Mapping[str, Any]) -> list[str]:
    repair_scope = apply_result.get("repair_scope")
    if isinstance(repair_scope, Mapping):
        names = repair_scope.get("net_names")
        if isinstance(names, Sequence) and not isinstance(names, (str, bytes, bytearray)):
            result = [str(value) for value in names if str(value)]
            if result:
                return list(dict.fromkeys(result))
    raise ValueError("hardblock_lut_ff_clone_apply_missing_repair_nets")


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


def _families(value: Any) -> tuple[str, ...]:
    if value is None:
        return HARDBLOCK_LUT_FF_CLONE_FAMILIES
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise ValueError("families must be a list")
    result = tuple(str(item) for item in value)
    if not result or any(item not in HARDBLOCK_LUT_FF_CLONE_FAMILIES for item in result):
        raise ValueError("invalid_hardblock_lut_ff_clone_family")
    return result


def _enum(value: Any, allowed: Sequence[str], field: str) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise ValueError(f"invalid_hardblock_lut_ff_clone_{field}")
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
