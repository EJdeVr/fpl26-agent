from __future__ import annotations

import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Mapping, Sequence

from fpl26_agent.recipes.base import (
    PHYSICAL_ONLY_RECIPE_EQUIVALENCE,
    RecipeExecutionRequest,
    RecipeExecutionResult,
    RecipeMutationStatus,
    RecipeProvenance,
    RecipeScopeKind,
    stable_scope_digest,
)
from fpl26_agent.features.contracts import CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION
from fpl26_agent.features.path_group_creation import (
    EMIT_THROUGH_KIND_CELL,
    EMIT_THROUGH_KIND_NET,
    EMIT_THROUGH_KIND_PIN,
    GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
    GROUP_KIND_EXACT_SEED_BOUNDARY,
    MAX_GROUP_WIDTH,
    PG_AUTO_NAME_PREFIX,
)
from fpl26_agent.sessions.vivado_session import (
    CandidateGroupPhysOptRun,
    tcl_word,
)
from fpl26_agent.types import ActionId
from fpl26_agent.recipes.physopt_timing_constraint import (
    EffectiveTemporarySetupWnsTarget,
    TEMPORARY_SETUP_WNS_TARGET_PARAM,
    TEMPORARY_SETUP_WNS_TARGET_SOURCE_NONE,
    TEMPORARY_SETUP_WNS_TARGET_SOURCE_PARAM,
    build_temporary_timing_constraint,
    normalize_temporary_setup_wns_target,
    resolve_effective_temporary_setup_wns_target,
)
from fpl26_agent.recipes.physopt_report import (
    PHYSOPT_REPORT_SUMMARY_KEY,
    summarize_physopt_report,
)


PHYSOPT_RECIPE_NAME = "physopt_portfolio"
PHYSOPT_RECIPE_VERSION = "physopt-portfolio-v2"
PHYSOPT_ROUTING_OPT = "routing_opt"
PHYSOPT_CRITICAL_PIN_OPT = "critical_pin_opt"
PHYSOPT_HOLD_FIX = "hold_fix"
PHYSOPT_AGGRESSIVE_HOLD_FIX = "aggressive_hold_fix"
PHYSOPT_CLOCK_OPT = "clock_opt"
PHYSOPT_RESTRUCT_OPT = "restruct_opt"
PHYSOPT_PLACEMENT_OPT = "placement_opt"
PHYSOPT_CRITICAL_CELL_OPT = "critical_cell_opt"
PATH_GROUP_SOURCE_NONE = "none"
PATH_GROUP_SOURCE_GENERATED_CANDIDATE = "generated_candidate"
TARGET_GROUP_ID_RE = re.compile(r"^(?:pg_[0-9a-f]{10}(?:[0-9a-f]{2})?|PG_AUTO_[0-9]+)$")
GENERATED_PATH_GROUP_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_GENERATED_GROUP_KINDS = {
    GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
    GROUP_KIND_EXACT_SEED_BOUNDARY,
}
_EMIT_THROUGH_KINDS = {
    EMIT_THROUGH_KIND_NET,
    EMIT_THROUGH_KIND_PIN,
    EMIT_THROUGH_KIND_CELL,
}
_GETTER_BY_EMIT_THROUGH_KIND = {
    EMIT_THROUGH_KIND_NET: "get_nets",
    EMIT_THROUGH_KIND_PIN: "get_pins",
    EMIT_THROUGH_KIND_CELL: "get_cells",
}

PHYSOPT_OPTION_TO_ARG = {
    PHYSOPT_ROUTING_OPT: "-routing_opt",
    PHYSOPT_CRITICAL_PIN_OPT: "-critical_pin_opt",
    PHYSOPT_HOLD_FIX: "-hold_fix",
    PHYSOPT_AGGRESSIVE_HOLD_FIX: "-aggressive_hold_fix",
    PHYSOPT_CLOCK_OPT: "-clock_opt",
    PHYSOPT_RESTRUCT_OPT: "-restruct_opt",
    PHYSOPT_PLACEMENT_OPT: "-placement_opt",
    PHYSOPT_CRITICAL_CELL_OPT: "-critical_cell_opt",
}
ALLOWED_PHYSOPT_OPTION_NAMES = tuple(PHYSOPT_OPTION_TO_ARG)
PHYSOPT_ACTION_IDS = {ActionId.PHYSOPT_DESIGN.value}

UNSUPPORTED_PHYSOPT_ACTION = "unsupported_physopt_action"
INVALID_PHYSOPT_OPTIONS = "invalid_physopt_options"
INVALID_PHYSOPT_TARGET_GROUPS = "invalid_physopt_target_path_group_ids"
UNSUPPORTED_PHYSOPT_PARAM = "unsupported_physopt_param"
INVALID_PHYSOPT_SNAPSHOT = "invalid_physopt_candidate_snapshot"
INVALID_PHYSOPT_GROUP_SELECTION = "invalid_physopt_candidate_group_selection"
MISSING_GENERATED_PATH_GROUP_TCL = "missing_generated_path_group_tcl"
MISSING_GENERATED_VIVADO_PATH_GROUP_NAME = "missing_generated_vivado_path_group_name"
UNSUPPORTED_GENERATED_PATH_GROUP_KIND = "unsupported_generated_path_group_kind"
INVALID_GENERATED_PATH_GROUP_TCL = "invalid_generated_path_group_tcl"
PHYSOPT_TOOL_FAILED = "physopt_tool_failed"


@dataclass(frozen=True)
class PhysoptNormalizedParams:
    physopt_option_names: tuple[str, ...]
    options: tuple[str, ...]
    path_group_source: str
    path_group_names: tuple[str, ...]
    target_path_group_ids: tuple[str, ...]
    timeout_sec: int
    temporary_setup_wns_target_ns: float | None = None
    evidence_used: tuple[str, ...] = ()
    expected_risks: tuple[str, ...] = ()
    post_run_checks: tuple[str, ...] = ()

    @property
    def physopt_command(self) -> str:
        return _physopt_command(self.options, self.path_group_names)

    def to_action_params(self) -> dict[str, Any]:
        params: dict[str, Any] = {
            "physopt_options": list(self.physopt_option_names),
        }
        if self.target_path_group_ids:
            params["target_path_group_ids"] = list(self.target_path_group_ids)
        if self.temporary_setup_wns_target_ns is not None:
            params[TEMPORARY_SETUP_WNS_TARGET_PARAM] = self.temporary_setup_wns_target_ns
        if self.evidence_used:
            params["evidence_used"] = list(self.evidence_used)
        if self.expected_risks:
            params["expected_risks"] = list(self.expected_risks)
        if self.post_run_checks:
            params["post_run_checks"] = list(self.post_run_checks)
        return params

    def scope_data(
        self,
        *,
        preset_ref: str | None,
        source_checkpoint_identity: Mapping[str, Any] | None,
        selected_groups: Sequence[SelectedCandidatePathGroup] = (),
        physopt_run: CandidateGroupPhysOptRun | None = None,
        effective_temporary_target: EffectiveTemporarySetupWnsTarget | None = None,
        physopt_report_summary: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        group_path_commands = [group.group_path_command for group in selected_groups]
        cleanup_commands = [
            group.cleanup_group_path_command for group in selected_groups
        ]
        validation = [
            group.validation_summary()
            for group in selected_groups
        ]
        generated_group_kinds = [group.group_kind for group in selected_groups]
        no_through_fallback_flags = [
            group.no_through_fallback for group in selected_groups
        ]
        covered_seed_counts = [group.covered_seed_count for group in selected_groups]
        group_widths = [group.group_width for group in selected_groups]
        emit_through_summaries = [
            _json_ready_mapping(group.emit_through) for group in selected_groups
        ]
        selected_group_fingerprints = [
            {
                "candidate_group_id": group.candidate_group_id,
                "pre_action_fingerprint": _json_ready_mapping(
                    group.pre_action_fingerprint
                ),
            }
            for group in selected_groups
        ]
        result = {
            "preset_ref": preset_ref,
            "physopt_option_names": list(self.physopt_option_names),
            "path_group_source": self.path_group_source,
            "path_group_names": list(self.path_group_names),
            "target_candidate_group_ids": list(self.target_path_group_ids),
            "options": _physopt_options(self),
            "physopt_command": self.physopt_command,
            "timeout_sec": self.timeout_sec,
            "source_checkpoint_identity": source_checkpoint_identity,
            "selected_group_validation": validation,
            "generated_group_kinds": generated_group_kinds,
            "no_through_fallback_flags": no_through_fallback_flags,
            "covered_seed_counts": covered_seed_counts,
            "group_widths": group_widths,
            "emit_through_summaries": emit_through_summaries,
            "selected_group_fingerprints": selected_group_fingerprints,
            "group_path_commands": group_path_commands,
            "cleanup_group_path_commands": cleanup_commands,
            "reports": {} if physopt_run is None else dict(physopt_run.reports),
            "local_timing": [] if physopt_run is None else _local_timing_summary(physopt_run),
            "global_timing": {} if physopt_run is None else _global_timing_summary(physopt_run),
            "cleanup_succeeded": None if physopt_run is None else physopt_run.cleanup_succeeded,
            "temporary_timing_constraint": (
                None
                if physopt_run is None
                else _json_ready(physopt_run.temporary_timing_constraint)
            ),
            "temporary_setup_wns_target_effective_ns": (
                None
                if effective_temporary_target is None
                else effective_temporary_target.target_ns
            ),
            TEMPORARY_SETUP_WNS_TARGET_SOURCE_PARAM: (
                TEMPORARY_SETUP_WNS_TARGET_SOURCE_NONE
                if effective_temporary_target is None
                else effective_temporary_target.source
            ),
            "evidence_used": list(self.evidence_used),
            "expected_risks": list(self.expected_risks),
            "post_run_checks": list(self.post_run_checks),
        }
        if physopt_report_summary is not None:
            result[PHYSOPT_REPORT_SUMMARY_KEY] = _json_ready_mapping(
                physopt_report_summary
            )
        return result


@dataclass(frozen=True)
class SelectedCandidatePathGroup:
    candidate_group_id: str
    generated_vivado_path_group_name: str
    group_kind: str
    no_through_fallback: bool
    covered_seed_count: int
    group_width: int
    emit_through: Mapping[str, Any] | None
    group_path_command: str
    cleanup_group_path_command: str
    pre_action_fingerprint: Mapping[str, Any]

    def validation_summary(self) -> dict[str, Any]:
        return {
            "candidate_group_id": self.candidate_group_id,
            "generated_vivado_path_group_name": self.generated_vivado_path_group_name,
            "group_kind": self.group_kind,
            "no_through_fallback": self.no_through_fallback,
            "covered_seed_count": self.covered_seed_count,
            "group_width": self.group_width,
            "emit_through": _json_ready_mapping(self.emit_through),
            "pre_action_fingerprint": _json_ready_mapping(self.pre_action_fingerprint),
        }


class PhysoptPortfolioRecipe:
    name = PHYSOPT_RECIPE_NAME
    version = PHYSOPT_RECIPE_VERSION
    equivalence_mode = PHYSICAL_ONLY_RECIPE_EQUIVALENCE

    def execute(self, request: RecipeExecutionRequest) -> RecipeExecutionResult:
        normalized: PhysoptNormalizedParams | None = None
        selected_groups: tuple[SelectedCandidatePathGroup, ...] = ()
        try:
            normalized = normalize_physopt_params(
                action_id=request.action_id,
                params=request.action_params,
                estimated_runtime_sec=request.catalog_entry.estimated_runtime_sec,
            )
            if normalized.target_path_group_ids:
                selected_groups = resolve_selected_candidate_groups(
                    request.snapshot,
                    target_path_group_ids=normalized.target_path_group_ids,
                )
                normalized = replace(
                    normalized,
                    path_group_names=tuple(
                        group.generated_vivado_path_group_name
                        for group in selected_groups
                    ),
                )
        except ValueError as exc:
            return _failed_result(
                request=request,
                action_params=(
                    normalized.to_action_params()
                    if normalized is not None
                    else dict(request.action_params)
                ),
                failure_reason_code=str(exc),
                normalized=normalized,
                selected_groups=selected_groups,
            )

        effective_temporary_target: EffectiveTemporarySetupWnsTarget | None = None
        action_params = normalized.to_action_params()
        physopt_run: CandidateGroupPhysOptRun | None = None
        physopt_report_summary: Mapping[str, Any] | None = None
        try:
            if request.open_checkpoint_before_execution:
                request.vivado_session.open_checkpoint(request.scratch_checkpoint_path)
            effective_temporary_target = resolve_effective_temporary_setup_wns_target(
                requested_target_ns=normalized.temporary_setup_wns_target_ns,
                snapshot=request.snapshot,
            )
            action_params = _action_params_with_effective_temporary_target(
                action_params,
                effective_temporary_target,
            )
            temporary_constraint = build_temporary_timing_constraint(
                target_setup_wns_ns=effective_temporary_target.target_ns,
                snapshot=request.snapshot,
                contest_clock=request.contest_clock,
            )
            session_temporary_constraint = (
                None
                if temporary_constraint is None
                else temporary_constraint.to_session_dict()
            )
            physopt_run = request.vivado_session.run_physopt_design(
                preset_name=request.action_id,
                physopt_directive=request.action_id,
                physopt_mode="physopt_design",
                physopt_options=normalized.options,
                path_group_names=normalized.path_group_names,
                target_candidate_group_ids=normalized.target_path_group_ids,
                group_path_commands=[
                    group.group_path_command for group in selected_groups
                ],
                cleanup_group_path_commands=[
                    group.cleanup_group_path_command for group in selected_groups
                ],
                temporary_timing_constraint=session_temporary_constraint,
                report_dir=_report_dir(request),
                timeout_sec=None,
            )
            physopt_report_summary = summarize_physopt_report(
                _report_phys_opt_path(physopt_run)
            )
            request.vivado_session.save_checkpoint(request.scratch_checkpoint_path)
        except Exception as exc:
            return _failed_result(
                request=request,
                action_params=action_params,
                failure_reason_code=PHYSOPT_TOOL_FAILED,
                normalized=normalized,
                selected_groups=selected_groups,
                physopt_run=physopt_run,
                effective_temporary_target=effective_temporary_target,
                physopt_report_summary=physopt_report_summary,
                failure_detail=f"{exc.__class__.__name__}: {exc}",
            )

        provenance = _provenance(
            request=request,
            action_params=action_params,
            mutation_status=RecipeMutationStatus.MUTATED_SCRATCH,
            normalized=normalized,
            selected_groups=selected_groups,
            physopt_run=physopt_run,
            effective_temporary_target=effective_temporary_target,
            physopt_report_summary=physopt_report_summary,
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
    unexpected = set(params) - {
        "physopt_options",
        "target_path_group_ids",
        TEMPORARY_SETUP_WNS_TARGET_PARAM,
        "evidence_used",
        "expected_risks",
        "post_run_checks",
    }
    if unexpected:
        raise ValueError(UNSUPPORTED_PHYSOPT_PARAM)
    physopt_option_names = _normalize_physopt_option_names(params.get("physopt_options"))
    physopt_options = tuple(PHYSOPT_OPTION_TO_ARG[name] for name in physopt_option_names)
    target_ids = _normalize_target_path_group_ids(params.get("target_path_group_ids"))
    if target_ids:
        path_group_source = PATH_GROUP_SOURCE_GENERATED_CANDIDATE
        path_group_names = target_ids
    else:
        path_group_source = PATH_GROUP_SOURCE_NONE
        path_group_names = ()
    return PhysoptNormalizedParams(
        physopt_option_names=physopt_option_names,
        options=physopt_options,
        path_group_source=path_group_source,
        path_group_names=path_group_names,
        target_path_group_ids=target_ids,
        timeout_sec=_positive_timeout_sec(estimated_runtime_sec),
        temporary_setup_wns_target_ns=normalize_temporary_setup_wns_target(
            params.get(TEMPORARY_SETUP_WNS_TARGET_PARAM)
        ),
        evidence_used=_string_tuple(params.get("evidence_used"), "evidence_used"),
        expected_risks=_string_tuple(params.get("expected_risks"), "expected_risks"),
        post_run_checks=_string_tuple(params.get("post_run_checks"), "post_run_checks"),
    )


def resolve_selected_candidate_groups(
    snapshot_source: Any,
    *,
    target_path_group_ids: Sequence[str],
) -> tuple[SelectedCandidatePathGroup, ...]:
    snapshot = _candidate_snapshot(snapshot_source)
    groups = snapshot.get("candidate_path_groups")
    if not isinstance(groups, Sequence) or isinstance(groups, (str, bytes, bytearray)):
        raise ValueError(INVALID_PHYSOPT_SNAPSHOT)
    group_by_id: dict[str, Mapping[str, Any]] = {}
    for group in groups:
        if not isinstance(group, Mapping):
            raise ValueError(INVALID_PHYSOPT_SNAPSHOT)
        candidate_group_id = group.get("candidate_group_id")
        if isinstance(candidate_group_id, str):
            group_by_id[candidate_group_id] = group
    selected: list[SelectedCandidatePathGroup] = []
    for group_id in target_path_group_ids:
        group = group_by_id.get(group_id)
        if group is None:
            raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
        if group.get("group_kind") not in _GENERATED_GROUP_KINDS:
            raise ValueError(UNSUPPORTED_GENERATED_PATH_GROUP_KIND)
        selected.append(_resolve_generated_predicate_group(group_id, group))
    return tuple(selected)


def _is_generated_predicate_group(group: Mapping[str, Any]) -> bool:
    return group.get("group_kind") in _GENERATED_GROUP_KINDS


def _resolve_generated_predicate_group(
    group_id: str,
    group: Mapping[str, Any],
) -> SelectedCandidatePathGroup:
    generated_name = _generated_path_group_name(group)
    group_kind = group.get("group_kind")
    if group_kind not in _GENERATED_GROUP_KINDS:
        raise ValueError(UNSUPPORTED_GENERATED_PATH_GROUP_KIND)
    no_through_fallback = _required_bool(group.get("no_through_fallback"))
    covered_seed_count = _required_nonnegative_int(
        group.get("covered_seed_count"),
        INVALID_PHYSOPT_GROUP_SELECTION,
    )
    group_width = _required_nonnegative_int(
        group.get("group_width"),
        INVALID_PHYSOPT_GROUP_SELECTION,
    )
    max_group_width = _required_positive_int(
        group.get("max_group_width", MAX_GROUP_WIDTH),
        INVALID_PHYSOPT_GROUP_SELECTION,
    )
    if group_width > max_group_width:
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
    covered_seed_ids = _string_list(group.get("covered_seed_path_ids"))
    seed_path_id = group.get("seed_path_id")
    if (
        not covered_seed_ids
        or not isinstance(seed_path_id, str)
        or seed_path_id not in covered_seed_ids
    ):
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
    if not str(seed_path_id).startswith("seed_path_"):
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
    from_set = _string_list(group.get("from_set"))
    to_set = _string_list(group.get("to_set"))
    if not from_set or not to_set or group_width != len(from_set) * len(to_set):
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
    emit_through_value = group.get("emit_through")
    emit_through = dict(emit_through_value) if isinstance(emit_through_value, Mapping) else None
    if group_kind == GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER:
        if no_through_fallback or emit_through is None:
            raise ValueError(UNSUPPORTED_GENERATED_PATH_GROUP_KIND)
        emit_kind = emit_through.get("object_kind")
        if emit_kind not in _EMIT_THROUGH_KINDS:
            raise ValueError(UNSUPPORTED_GENERATED_PATH_GROUP_KIND)
    elif group_kind == GROUP_KIND_EXACT_SEED_BOUNDARY:
        if not no_through_fallback or emit_through is not None or covered_seed_count != 1:
            raise ValueError(UNSUPPORTED_GENERATED_PATH_GROUP_KIND)
    else:
        raise ValueError(UNSUPPORTED_GENERATED_PATH_GROUP_KIND)
    create_command = _generated_group_path_command(group)
    _validate_group_path_command(
        create_command,
        group_id=group_id,
        generated_name=generated_name,
        group_kind=str(group_kind),
        no_through_fallback=no_through_fallback,
        emit_through=emit_through,
    )
    cleanup_command = _generated_cleanup_group_path_command(group)
    _validate_group_path_command(
        cleanup_command,
        group_id=group_id,
        generated_name=generated_name,
        group_kind=str(group_kind),
        no_through_fallback=no_through_fallback,
        emit_through=emit_through,
        cleanup=True,
    )
    return SelectedCandidatePathGroup(
        candidate_group_id=group_id,
        generated_vivado_path_group_name=generated_name,
        group_kind=str(group_kind),
        no_through_fallback=no_through_fallback,
        covered_seed_count=covered_seed_count,
        group_width=group_width,
        emit_through=emit_through,
        group_path_command=create_command,
        cleanup_group_path_command=cleanup_command,
        pre_action_fingerprint=_pre_action_group_fingerprint(group),
    )


def _pre_action_group_fingerprint(group: Mapping[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    worst_slack = _optional_group_worst_slack(group)
    if worst_slack is not None:
        result["worst_slack_ns"] = worst_slack
    geometry = group.get("geometry")
    if isinstance(geometry, Mapping):
        endpoint_midpoint = geometry.get("endpoint_midpoint_xy")
        if isinstance(endpoint_midpoint, Sequence) and not isinstance(
            endpoint_midpoint,
            (str, bytes, bytearray),
        ):
            result["endpoint_midpoint_xy"] = _json_ready(list(endpoint_midpoint))
        cell_bbox = geometry.get("cell_bbox_tiles")
        if isinstance(cell_bbox, Mapping):
            result["cell_bbox_tiles"] = _json_ready_mapping(cell_bbox)
    route_tile_count = _max_route_branch_number(group, "route_tile_count")
    if route_tile_count is not None:
        result["route_tile_count_max"] = route_tile_count
    detour_ratio = _max_route_branch_number(group, "detour_ratio")
    if detour_ratio is not None:
        result["detour_ratio_max"] = detour_ratio
    return result


def _optional_group_worst_slack(group: Mapping[str, Any]) -> float | int | None:
    for value in (
        group.get("candidate_group_wns_ns"),
        (
            group.get("group_timing", {}).get("worst_slack_ns")
            if isinstance(group.get("group_timing"), Mapping)
            else None
        ),
        (
            group.get("timing", {}).get("worst_slack_ns")
            if isinstance(group.get("timing"), Mapping)
            else None
        ),
    ):
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return value
    covered_paths = group.get("covered_seed_paths")
    if not isinstance(covered_paths, Sequence) or isinstance(
        covered_paths,
        (str, bytes, bytearray),
    ):
        return None
    slacks = [
        path.get("slack_ns")
        for path in covered_paths
        if isinstance(path, Mapping)
        and isinstance(path.get("slack_ns"), (int, float))
        and not isinstance(path.get("slack_ns"), bool)
    ]
    return min(slacks) if slacks else None


def _max_route_branch_number(
    group: Mapping[str, Any],
    field_name: str,
) -> float | int | None:
    branches = group.get("route_branches")
    if not isinstance(branches, Sequence) or isinstance(
        branches,
        (str, bytes, bytearray),
    ):
        return None
    values = [
        branch.get(field_name)
        for branch in branches
        if isinstance(branch, Mapping)
        and isinstance(branch.get(field_name), (int, float))
        and not isinstance(branch.get(field_name), bool)
    ]
    return max(values) if values else None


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
        scope_data=normalized.scope_data(
            preset_ref=preset_ref,
            source_checkpoint_identity=None,
        ),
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
                "physopt_option_names": _scope_physopt_option_names(
                    params.get("physopt_options", [])
                ),
                "path_group_source": None,
                "path_group_names": [],
                "target_candidate_group_ids": params.get("target_path_group_ids", []),
                "options": [],
                "physopt_command": None,
                "timeout_sec": _positive_timeout_sec(estimated_runtime_sec),
                "source_checkpoint_identity": None,
                "temporary_timing_constraint": None,
                "temporary_setup_wns_target_effective_ns": None,
                TEMPORARY_SETUP_WNS_TARGET_SOURCE_PARAM: (
                    TEMPORARY_SETUP_WNS_TARGET_SOURCE_NONE
                ),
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


def _action_params_with_effective_temporary_target(
    action_params: Mapping[str, Any],
    effective_temporary_target: EffectiveTemporarySetupWnsTarget,
) -> dict[str, Any]:
    result = dict(action_params)
    if effective_temporary_target.target_ns is not None:
        result[TEMPORARY_SETUP_WNS_TARGET_PARAM] = effective_temporary_target.target_ns
    result[TEMPORARY_SETUP_WNS_TARGET_SOURCE_PARAM] = effective_temporary_target.source
    return result


def _positive_timeout_sec(value: object) -> int:
    if isinstance(value, bool):
        return 1
    try:
        result = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 1
    return max(1, result)


def _scope_physopt_option_names(value: object) -> list[str]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        return []
    return [
        item
        for item in value
        if isinstance(item, str) and item in PHYSOPT_OPTION_TO_ARG
    ]


def is_physopt_action(action_id: str) -> bool:
    return action_id in PHYSOPT_ACTION_IDS


def _normalize_physopt_option_names(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise ValueError(INVALID_PHYSOPT_OPTIONS)
    result: list[str] = []
    for item in value:
        if not isinstance(item, str) or item not in PHYSOPT_OPTION_TO_ARG:
            raise ValueError(INVALID_PHYSOPT_OPTIONS)
        if item in result:
            raise ValueError(INVALID_PHYSOPT_OPTIONS)
        result.append(item)
    return tuple(result)


def _normalize_target_path_group_ids(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise ValueError(INVALID_PHYSOPT_TARGET_GROUPS)
    if len(value) < 1:
        raise ValueError(INVALID_PHYSOPT_TARGET_GROUPS)
    result: list[str] = []
    for item in value:
        if not isinstance(item, str) or TARGET_GROUP_ID_RE.fullmatch(item) is None:
            raise ValueError(INVALID_PHYSOPT_TARGET_GROUPS)
        if item in result:
            raise ValueError(INVALID_PHYSOPT_TARGET_GROUPS)
        result.append(item)
    return tuple(result)


def _string_tuple(value: Any, field_name: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise ValueError(f"invalid_{field_name}")
    result: list[str] = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise ValueError(f"invalid_{field_name}")
        result.append(item.strip())
    return tuple(result)


def _candidate_snapshot(snapshot_source: Any) -> Mapping[str, Any]:
    payload = _feature_snapshot_payload(snapshot_source)
    candidate_snapshot = payload.get("candidate_path_group_snapshot")
    if isinstance(candidate_snapshot, Mapping):
        if candidate_snapshot.get("schema_version") != CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION:
            raise ValueError(INVALID_PHYSOPT_SNAPSHOT)
        return candidate_snapshot
    if payload.get("schema_version") == CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION:
        return payload
    raise ValueError(INVALID_PHYSOPT_SNAPSHOT)


def _feature_snapshot_payload(snapshot_source: Any) -> Mapping[str, Any]:
    if hasattr(snapshot_source, "feature_snapshot"):
        snapshot_source = snapshot_source.feature_snapshot
    if hasattr(snapshot_source, "to_dict"):
        payload = snapshot_source.to_dict()
    elif isinstance(snapshot_source, Mapping):
        payload = snapshot_source
    else:
        raise ValueError(INVALID_PHYSOPT_SNAPSHOT)
    if not isinstance(payload, Mapping):
        raise ValueError(INVALID_PHYSOPT_SNAPSHOT)
    return payload


def _generated_path_group_name(group: Mapping[str, Any]) -> str:
    value = group.get("generated_vivado_path_group_name") or group.get("group_name")
    if not isinstance(value, str) or not value.strip():
        raise ValueError(MISSING_GENERATED_VIVADO_PATH_GROUP_NAME)
    result = value.strip()
    _validate_safe_generated_group_name(result)
    return result


def _generated_group_path_command(group: Mapping[str, Any]) -> str:
    value = group.get("group_path_command")
    if not isinstance(value, str) or not value.strip():
        raise ValueError(MISSING_GENERATED_PATH_GROUP_TCL)
    return value.strip()


def _generated_cleanup_group_path_command(group: Mapping[str, Any]) -> str:
    value = group.get("cleanup_group_path_command")
    if not isinstance(value, str) or not value.strip():
        raise ValueError(INVALID_GENERATED_PATH_GROUP_TCL)
    return value.strip()


def _required_bool(value: Any) -> bool:
    if not isinstance(value, bool):
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
    return value


def _required_nonnegative_int(value: Any, reason: str) -> int:
    if isinstance(value, bool) or value is None:
        raise ValueError(reason)
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(reason) from exc
    if float(result) != float(value) or result < 0:
        raise ValueError(reason)
    return result


def _required_positive_int(value: Any, reason: str) -> int:
    result = _required_nonnegative_int(value, reason)
    if result <= 0:
        raise ValueError(reason)
    return result


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


def _validate_safe_generated_group_name(value: str) -> None:
    if (
        not isinstance(value, str)
        or not value
        or GENERATED_PATH_GROUP_NAME_RE.fullmatch(value) is None
    ):
        raise ValueError(MISSING_GENERATED_VIVADO_PATH_GROUP_NAME)
    if value.startswith(PG_AUTO_NAME_PREFIX):
        suffix = value[len(PG_AUTO_NAME_PREFIX):]
        if not suffix.isdecimal():
            raise ValueError(MISSING_GENERATED_VIVADO_PATH_GROUP_NAME)


def _json_ready_mapping(value: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if value is None:
        return None
    return {str(key): _json_ready(item) for key, item in value.items()}


def _json_ready(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, Mapping):
        return {str(key): _json_ready(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json_ready(item) for item in value]
    return value


def _validate_group_path_command(
    command: str,
    *,
    group_id: str,
    generated_name: str,
    group_kind: str,
    no_through_fallback: bool,
    emit_through: Mapping[str, Any] | None,
    cleanup: bool = False,
) -> None:
    if not isinstance(command, str) or not command.strip():
        raise ValueError(
            MISSING_GENERATED_PATH_GROUP_TCL
            if not cleanup
            else INVALID_GENERATED_PATH_GROUP_TCL
        )
    _validate_safe_generated_group_name(generated_name)
    if "\r" in command or ";" in command:
        raise ValueError(INVALID_GENERATED_PATH_GROUP_TCL)
    _reject_forbidden_generated_tcl(command)
    logical_lines = _generated_tcl_logical_lines(command)
    logical = _logical_generated_tcl(command)
    if cleanup:
        if len(logical_lines) != 1 or not logical.startswith("group_path -default "):
            raise ValueError(INVALID_GENERATED_PATH_GROUP_TCL)
        if "-name" in logical:
            raise ValueError(INVALID_GENERATED_PATH_GROUP_TCL)
    else:
        expected_name = f"-name {tcl_word(generated_name)}"
        expected_line_count = 4 if group_kind == GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER else 3
        if len(logical_lines) != expected_line_count:
            raise ValueError(INVALID_GENERATED_PATH_GROUP_TCL)
        if not logical.startswith("set ") or expected_name not in logical:
            raise ValueError(INVALID_GENERATED_PATH_GROUP_TCL)
    from_var = f"{generated_name}_FROM"
    to_var = f"{generated_name}_TO"
    through_var = f"{generated_name}_THROUGH"
    if not cleanup:
        if not logical_lines[0].startswith(f"set {from_var} [get_pins -quiet "):
            raise ValueError(INVALID_GENERATED_PATH_GROUP_TCL)
        if not logical_lines[1].startswith(f"set {to_var} [get_pins -quiet "):
            raise ValueError(INVALID_GENERATED_PATH_GROUP_TCL)
    if f"-from ${{{from_var}}}" not in logical:
        raise ValueError(INVALID_GENERATED_PATH_GROUP_TCL)
    if f"-to ${{{to_var}}}" not in logical:
        raise ValueError(INVALID_GENERATED_PATH_GROUP_TCL)
    if group_kind == GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER:
        if no_through_fallback or emit_through is None:
            raise ValueError(INVALID_GENERATED_PATH_GROUP_TCL)
        emit_kind = emit_through.get("object_kind")
        if emit_kind not in _GETTER_BY_EMIT_THROUGH_KIND:
            raise ValueError(INVALID_GENERATED_PATH_GROUP_TCL)
        if not cleanup:
            expected_getter = _GETTER_BY_EMIT_THROUGH_KIND[str(emit_kind)]
            if not logical_lines[2].startswith(
                f"set {through_var} [{expected_getter} -quiet "
            ):
                raise ValueError(INVALID_GENERATED_PATH_GROUP_TCL)
            if not logical_lines[3].startswith("group_path -name "):
                raise ValueError(INVALID_GENERATED_PATH_GROUP_TCL)
        if f"-through ${{{through_var}}}" not in logical:
            raise ValueError(INVALID_GENERATED_PATH_GROUP_TCL)
    elif group_kind == GROUP_KIND_EXACT_SEED_BOUNDARY:
        if not no_through_fallback or emit_through is not None:
            raise ValueError(INVALID_GENERATED_PATH_GROUP_TCL)
        if "-through" in logical or through_var in logical:
            raise ValueError(INVALID_GENERATED_PATH_GROUP_TCL)
        if not cleanup and not logical_lines[2].startswith("group_path -name "):
            raise ValueError(INVALID_GENERATED_PATH_GROUP_TCL)
    else:
        raise ValueError(UNSUPPORTED_GENERATED_PATH_GROUP_KIND)
    if group_id not in command:
        # In the local production contract the candidate ID is the generated
        # name. If a future snapshot intentionally diverges, it still must carry
        # the generated name inside the Tcl and the candidate ID in metadata.
        if group_id == generated_name:
            raise ValueError(INVALID_GENERATED_PATH_GROUP_TCL)


def _logical_generated_tcl(command: str) -> str:
    collapsed = re.sub(r"\\\s*\n\s*", " ", command.strip())
    collapsed = re.sub(r"\s+", " ", collapsed)
    return collapsed.strip()


def _generated_tcl_logical_lines(command: str) -> list[str]:
    folded = re.sub(r"\\\s*\n\s*", " ", command.strip())
    return [
        re.sub(r"\s+", " ", line.strip())
        for line in folded.splitlines()
        if line.strip()
    ]


def _reject_forbidden_generated_tcl(command: str) -> None:
    lowered = command.lower()
    forbidden = (
        "open_checkpoint",
        "close_design",
        "read_checkpoint",
        "write_checkpoint",
        "phys_opt_design",
        "route_design",
        "place_design",
        "launch_runs",
        "exec",
        "source",
        "file delete",
        "set_false_path",
        "set_multicycle_path",
        "set_clock_groups",
        "report_timing",
    )
    for token in forbidden:
        if re.search(rf"(^|[^A-Za-z0-9_]){re.escape(token)}([^A-Za-z0-9_]|$)", lowered):
            raise ValueError(INVALID_GENERATED_PATH_GROUP_TCL)
    for command_subst in re.findall(r"\[([A-Za-z_][A-Za-z0-9_]*)", command):
        if command_subst not in {"get_pins", "get_nets", "get_cells", "list"}:
            raise ValueError(INVALID_GENERATED_PATH_GROUP_TCL)


def _report_dir(request: RecipeExecutionRequest) -> Path:
    if request.artifact_dir is not None:
        root = Path(request.artifact_dir)
    else:
        root = request.scratch_checkpoint_path.parent / "physopt_reports"
    return (root / _safe_report_segment(request.candidate_id)).resolve()


def _safe_report_segment(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]", "_", value)
    return cleaned or "physopt_candidate"


def _physopt_command(
    options: Sequence[str],
    path_group_names: Sequence[str],
) -> str:
    parts = ["phys_opt_design", *options]
    if path_group_names:
        parts.extend(["-path_groups", "{" + " ".join(path_group_names) + "}"])
    return " ".join(parts)


def _physopt_options(normalized: PhysoptNormalizedParams) -> list[str]:
    options = list(normalized.options)
    if normalized.path_group_names:
        options.extend(["-path_groups", " ".join(normalized.path_group_names)])
    return options


def _local_timing_summary(run: CandidateGroupPhysOptRun) -> list[dict[str, Any]]:
    by_group: dict[str, dict[str, Any]] = {
        group_id: {"candidate_group_id": group_id}
        for group_id in run.target_candidate_group_ids
    }
    for item in run.local_timing:
        entry = by_group.setdefault(
            item.candidate_group_id,
            {"candidate_group_id": item.candidate_group_id},
        )
        entry[f"worst_slack_{item.label}_ns"] = item.worst_slack_ns
        entry[f"path_count_{item.label}"] = item.path_count
        entry[f"report_file_{item.label}"] = str(item.report_file)
    result: list[dict[str, Any]] = []
    for group_id in run.target_candidate_group_ids:
        entry = by_group[group_id]
        if "worst_slack_before_ns" not in entry and "worst_slack_before_ns" not in entry:
            pass
        result.append(
            {
                "candidate_group_id": group_id,
                "worst_slack_before_ns": entry.get("worst_slack_before_ns"),
                "worst_slack_after_ns": entry.get("worst_slack_after_ns"),
                "path_count_before": entry.get("path_count_before"),
                "path_count_after": entry.get("path_count_after"),
                "report_file_before": entry.get("report_file_before"),
                "report_file_after": entry.get("report_file_after"),
            }
        )
    return result


def _global_timing_summary(run: CandidateGroupPhysOptRun) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for item in run.global_timing:
        result[item.label] = {
            "setup_wns_ns": item.setup_wns_ns,
            "setup_tns_ns": item.setup_tns_ns,
            "report_file": str(item.report_file),
        }
    return result


def _failed_result(
    *,
    request: RecipeExecutionRequest,
    action_params: Mapping[str, Any],
    failure_reason_code: str,
    normalized: PhysoptNormalizedParams | None = None,
    selected_groups: Sequence[SelectedCandidatePathGroup] = (),
    physopt_run: CandidateGroupPhysOptRun | None = None,
    effective_temporary_target: EffectiveTemporarySetupWnsTarget | None = None,
    physopt_report_summary: Mapping[str, Any] | None = None,
    failure_detail: str | None = None,
) -> RecipeExecutionResult:
    provenance = _provenance(
        request=request,
        action_params=action_params,
        mutation_status=RecipeMutationStatus.FAILED,
        failure_reason_code=failure_reason_code,
        normalized=normalized,
        selected_groups=selected_groups,
        physopt_run=physopt_run,
        effective_temporary_target=effective_temporary_target,
        physopt_report_summary=physopt_report_summary,
        failure_detail=failure_detail,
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
    selected_groups: Sequence[SelectedCandidatePathGroup] = (),
    physopt_run: CandidateGroupPhysOptRun | None = None,
    effective_temporary_target: EffectiveTemporarySetupWnsTarget | None = None,
    physopt_report_summary: Mapping[str, Any] | None = None,
    failure_reason_code: str | None = None,
    failure_detail: str | None = None,
) -> RecipeProvenance:
    if normalized is None:
        scope_data: dict[str, Any] = {
            "preset_ref": request.catalog_entry.preset_ref,
            "physopt_option_names": _scope_physopt_option_names(
                request.action_params.get("physopt_options", [])
            ),
            "path_group_source": None,
            "path_group_names": [],
            "target_candidate_group_ids": request.action_params.get(
                "target_path_group_ids",
                [],
            ),
            "options": [],
            "physopt_command": None,
            "timeout_sec": _positive_timeout_sec(
                request.catalog_entry.estimated_runtime_sec
            ),
            "source_checkpoint_identity": _checkpoint_identity_to_dict(
                request.source_checkpoint_identity
            ),
            "selected_group_validation": [],
            "generated_group_kinds": [],
            "no_through_fallback_flags": [],
            "covered_seed_counts": [],
            "group_widths": [],
            "emit_through_summaries": [],
            "group_path_commands": [],
            "cleanup_group_path_commands": [],
            "reports": {},
            "local_timing": [],
            "global_timing": {},
            "cleanup_succeeded": None,
            "temporary_timing_constraint": None,
            "temporary_setup_wns_target_effective_ns": None,
            TEMPORARY_SETUP_WNS_TARGET_SOURCE_PARAM: (
                TEMPORARY_SETUP_WNS_TARGET_SOURCE_NONE
            ),
            "evidence_used": [],
            "expected_risks": [],
            "post_run_checks": [],
            "failure_detail": failure_detail,
        }
        if physopt_report_summary is not None:
            scope_data[PHYSOPT_REPORT_SUMMARY_KEY] = _json_ready_mapping(
                physopt_report_summary
            )
    else:
        scope_data = normalized.scope_data(
            preset_ref=request.catalog_entry.preset_ref,
            source_checkpoint_identity=_checkpoint_identity_to_dict(
                request.source_checkpoint_identity
            ),
            selected_groups=selected_groups,
            physopt_run=physopt_run,
            effective_temporary_target=effective_temporary_target,
            physopt_report_summary=physopt_report_summary,
        )
        if failure_detail is not None:
            scope_data["failure_detail"] = failure_detail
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
        equivalence_mode=PHYSICAL_ONLY_RECIPE_EQUIVALENCE,
    )


def _checkpoint_identity_to_dict(value: object | None) -> dict[str, object] | None:
    if value is None:
        return None
    if hasattr(value, "to_dict"):
        data = value.to_dict()
    elif isinstance(value, Mapping):
        data = value
    else:
        return None
    if not isinstance(data, Mapping):
        return None
    path = data.get("path")
    byte_count = data.get("byte_count")
    sha256 = data.get("sha256")
    if not isinstance(path, str) or not isinstance(byte_count, int):
        return None
    if not isinstance(sha256, str):
        return None
    return {
        "path": path,
        "byte_count": byte_count,
        "sha256": sha256,
    }


def _report_phys_opt_path(physopt_run: CandidateGroupPhysOptRun) -> str | Path | None:
    value = physopt_run.reports.get("report_phys_opt")
    return value if isinstance(value, str | Path) else None
