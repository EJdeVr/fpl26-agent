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


PHYSOPT_RECIPE_NAME = "physopt_portfolio"
PHYSOPT_RECIPE_VERSION = "physopt-portfolio-v2"
PHYSOPT_SCOPED_ROUTING_OPT = "scoped_routing_opt"
PHYSOPT_SCOPED_PLACEMENT_ROUTING_OPT = "scoped_placement_routing_opt"
PHYSOPT_ROUTING_OPT = "routing_opt"
PHYSOPT_PLACEMENT_ROUTING_OPT = "placement_routing_opt"
PHYSOPT_CRITICAL_PIN_OPT = "critical_pin_opt"
PHYSOPT_HOLD_FIX = "hold_fix"
PHYSOPT_AGGRESSIVE_HOLD_FIX = "aggressive_hold_fix"
PHYSOPT_CLOCK_OPT = "clock_opt"
PHYSOPT_RESTRUCT_OPT = "restruct_opt"
PHYSOPT_PLACEMENT_OPT = "placement_opt"
PHYSOPT_CRITICAL_CELL_OPT = "critical_cell_opt"
PATH_GROUP_SOURCE_NONE = "none"
PATH_GROUP_SOURCE_VIVADO_EXISTING = "vivado_existing"
PATH_GROUP_SOURCE_GENERATED_CANDIDATE = "generated_candidate"
MAX_TARGET_PATH_GROUP_IDS = 4
MAX_VIVADO_PATH_GROUPS = 8
TARGET_GROUP_ID_RE = re.compile(r"^(?:pg_[0-9a-f]{10}(?:[0-9a-f]{2})?|PG_AUTO_[0-9]+)$")
VIVADO_PATH_GROUP_RE = re.compile(r"^[A-Za-z0-9_.:/-]+$")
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


@dataclass(frozen=True)
class PhysoptDirectiveSpec:
    action_id: str
    directive: str
    options: tuple[str, ...]
    legacy_mode: str | None = None


PHYSOPT_DIRECTIVE_SPECS_BY_ACTION: dict[str, PhysoptDirectiveSpec] = {
    ActionId.PHYSOPT_RUNTIME.value: PhysoptDirectiveSpec(
        action_id=ActionId.PHYSOPT_RUNTIME.value,
        directive=PHYSOPT_ROUTING_OPT,
        options=("-routing_opt",),
        legacy_mode=PHYSOPT_SCOPED_ROUTING_OPT,
    ),
    ActionId.PHYSOPT_EXPLORE.value: PhysoptDirectiveSpec(
        action_id=ActionId.PHYSOPT_EXPLORE.value,
        directive=PHYSOPT_PLACEMENT_ROUTING_OPT,
        options=("-placement_opt", "-routing_opt"),
        legacy_mode=PHYSOPT_SCOPED_PLACEMENT_ROUTING_OPT,
    ),
    ActionId.PHYSOPT_ROUTING_OPT.value: PhysoptDirectiveSpec(
        action_id=ActionId.PHYSOPT_ROUTING_OPT.value,
        directive=PHYSOPT_ROUTING_OPT,
        options=("-routing_opt",),
    ),
    ActionId.PHYSOPT_CRITICAL_PIN_OPT.value: PhysoptDirectiveSpec(
        action_id=ActionId.PHYSOPT_CRITICAL_PIN_OPT.value,
        directive=PHYSOPT_CRITICAL_PIN_OPT,
        options=("-critical_pin_opt",),
    ),
    ActionId.PHYSOPT_HOLD_FIX.value: PhysoptDirectiveSpec(
        action_id=ActionId.PHYSOPT_HOLD_FIX.value,
        directive=PHYSOPT_HOLD_FIX,
        options=("-hold_fix",),
    ),
    ActionId.PHYSOPT_AGGRESSIVE_HOLD_FIX.value: PhysoptDirectiveSpec(
        action_id=ActionId.PHYSOPT_AGGRESSIVE_HOLD_FIX.value,
        directive=PHYSOPT_AGGRESSIVE_HOLD_FIX,
        options=("-aggressive_hold_fix",),
    ),
    ActionId.PHYSOPT_CLOCK_OPT.value: PhysoptDirectiveSpec(
        action_id=ActionId.PHYSOPT_CLOCK_OPT.value,
        directive=PHYSOPT_CLOCK_OPT,
        options=("-clock_opt",),
    ),
    ActionId.PHYSOPT_RESTRUCT_OPT.value: PhysoptDirectiveSpec(
        action_id=ActionId.PHYSOPT_RESTRUCT_OPT.value,
        directive=PHYSOPT_RESTRUCT_OPT,
        options=("-restruct_opt",),
    ),
    ActionId.PHYSOPT_PLACEMENT_OPT.value: PhysoptDirectiveSpec(
        action_id=ActionId.PHYSOPT_PLACEMENT_OPT.value,
        directive=PHYSOPT_PLACEMENT_OPT,
        options=("-placement_opt",),
    ),
    ActionId.PHYSOPT_CRITICAL_CELL_OPT.value: PhysoptDirectiveSpec(
        action_id=ActionId.PHYSOPT_CRITICAL_CELL_OPT.value,
        directive=PHYSOPT_CRITICAL_CELL_OPT,
        options=("-critical_cell_opt",),
    ),
}
PHYSOPT_ACTION_IDS = set(PHYSOPT_DIRECTIVE_SPECS_BY_ACTION)
PHYSOPT_MODES_BY_ACTION = {
    action_id: spec.legacy_mode or spec.directive
    for action_id, spec in PHYSOPT_DIRECTIVE_SPECS_BY_ACTION.items()
}
SUPPORTED_PHYSOPT_MODES = {
    PHYSOPT_SCOPED_ROUTING_OPT,
    PHYSOPT_SCOPED_PLACEMENT_ROUTING_OPT,
    *(spec.directive for spec in PHYSOPT_DIRECTIVE_SPECS_BY_ACTION.values()),
}

UNSUPPORTED_PHYSOPT_ACTION = "unsupported_physopt_action"
INVALID_PHYSOPT_MODE = "invalid_physopt_mode"
INVALID_PHYSOPT_DIRECTIVE = "invalid_physopt_directive"
INVALID_PHYSOPT_TARGET_GROUPS = "invalid_physopt_target_path_group_ids"
INVALID_PHYSOPT_VIVADO_PATH_GROUPS = "invalid_physopt_vivado_path_groups"
INVALID_PHYSOPT_PATH_GROUP_SCOPE = "invalid_physopt_path_group_scope"
UNSUPPORTED_PHYSOPT_PARAM = "unsupported_physopt_param"
INVALID_PHYSOPT_TCL = "invalid_physopt_vivado_tcl"
INVALID_PHYSOPT_SNAPSHOT = "invalid_physopt_candidate_snapshot"
INVALID_PHYSOPT_GROUP_SELECTION = "invalid_physopt_candidate_group_selection"
MISSING_GENERATED_PATH_GROUP_TCL = "missing_generated_path_group_tcl"
MISSING_GENERATED_VIVADO_PATH_GROUP_NAME = "missing_generated_vivado_path_group_name"
PATH_GROUP_TCL_RESOLUTION_FAILED = "path_group_tcl_resolution_failed"
UNSUPPORTED_GENERATED_PATH_GROUP_KIND = "unsupported_generated_path_group_kind"
INVALID_GENERATED_PATH_GROUP_TCL = "invalid_generated_path_group_tcl"
PHYSOPT_TOOL_FAILED = "physopt_tool_failed"


@dataclass(frozen=True)
class PhysoptNormalizedParams:
    physopt_directive: str
    physopt_mode: str
    options: tuple[str, ...]
    path_group_source: str
    path_group_names: tuple[str, ...]
    target_path_group_ids: tuple[str, ...]
    vivado_path_groups: tuple[str, ...]
    timeout_sec: int
    evidence_used: tuple[str, ...] = ()
    expected_risks: tuple[str, ...] = ()
    post_run_checks: tuple[str, ...] = ()
    vivado_tcl: str | None = None

    @property
    def physopt_command(self) -> str:
        return _physopt_command(self.options, self.path_group_names)

    def to_action_params(self) -> dict[str, Any]:
        params: dict[str, Any] = {
            "physopt_directive": self.physopt_directive,
            "physopt_mode": self.physopt_mode,
            "timeout_sec": self.timeout_sec,
        }
        if self.target_path_group_ids:
            params["target_path_group_ids"] = list(self.target_path_group_ids)
        if self.vivado_path_groups:
            params["vivado_path_groups"] = list(self.vivado_path_groups)
        if self.vivado_tcl is not None:
            params["vivado_tcl"] = self.vivado_tcl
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
        resolution_statuses = [
            group.tcl_resolution.get("status") for group in selected_groups
        ]
        return {
            "preset_ref": preset_ref,
            "physopt_mode": self.physopt_mode,
            "physopt_directive": self.physopt_directive,
            "path_group_source": self.path_group_source,
            "path_group_names": list(self.path_group_names),
            "target_candidate_group_ids": list(self.target_path_group_ids),
            "vivado_path_groups": list(self.vivado_path_groups),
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
            "path_group_tcl_resolution_statuses": resolution_statuses,
            "group_path_commands": group_path_commands,
            "cleanup_group_path_commands": cleanup_commands,
            "reports": {} if physopt_run is None else dict(physopt_run.reports),
            "local_timing": [] if physopt_run is None else _local_timing_summary(physopt_run),
            "global_timing": {} if physopt_run is None else _global_timing_summary(physopt_run),
            "cleanup_succeeded": None if physopt_run is None else physopt_run.cleanup_succeeded,
            "evidence_used": list(self.evidence_used),
            "expected_risks": list(self.expected_risks),
            "post_run_checks": list(self.post_run_checks),
        }


@dataclass(frozen=True)
class SelectedCandidatePathGroup:
    candidate_group_id: str
    generated_vivado_path_group_name: str
    group_kind: str
    no_through_fallback: bool
    covered_seed_count: int
    group_width: int
    emit_through: Mapping[str, Any] | None
    tcl_resolution: Mapping[str, Any]
    group_path_command: str
    cleanup_group_path_command: str

    def validation_summary(self) -> dict[str, Any]:
        return {
            "candidate_group_id": self.candidate_group_id,
            "generated_vivado_path_group_name": self.generated_vivado_path_group_name,
            "group_kind": self.group_kind,
            "no_through_fallback": self.no_through_fallback,
            "covered_seed_count": self.covered_seed_count,
            "group_width": self.group_width,
            "emit_through": _json_ready_mapping(self.emit_through),
            "path_group_tcl_resolution_status": self.tcl_resolution.get("status"),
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
            _validate_normalized_vivado_tcl(normalized)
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

        action_params = normalized.to_action_params()
        physopt_run: CandidateGroupPhysOptRun | None = None
        try:
            if request.open_checkpoint_before_execution:
                request.vivado_session.open_checkpoint(request.scratch_checkpoint_path)
            physopt_run = request.vivado_session.run_physopt_design(
                preset_name=request.action_id,
                physopt_directive=normalized.physopt_directive,
                physopt_mode=normalized.physopt_mode,
                physopt_options=normalized.options,
                path_group_names=normalized.path_group_names,
                target_candidate_group_ids=normalized.target_path_group_ids,
                group_path_commands=[
                    group.group_path_command for group in selected_groups
                ],
                cleanup_group_path_commands=[
                    group.cleanup_group_path_command for group in selected_groups
                ],
                report_dir=_report_dir(request),
                timeout_sec=normalized.timeout_sec,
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
                failure_detail=f"{exc.__class__.__name__}: {exc}",
            )

        provenance = _provenance(
            request=request,
            action_params=action_params,
            mutation_status=RecipeMutationStatus.MUTATED_SCRATCH,
            normalized=normalized,
            selected_groups=selected_groups,
            physopt_run=physopt_run,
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
        "physopt_mode",
        "physopt_directive",
        "target_path_group_ids",
        "vivado_path_groups",
        "timeout_sec",
        "vivado_tcl",
        "evidence_used",
        "expected_risks",
        "post_run_checks",
    }
    if unexpected:
        raise ValueError(UNSUPPORTED_PHYSOPT_PARAM)
    spec = PHYSOPT_DIRECTIVE_SPECS_BY_ACTION[action_id]
    physopt_mode, physopt_directive = _normalize_physopt_mode_and_directive(
        spec,
        physopt_mode=params.get("physopt_mode"),
        physopt_directive=params.get("physopt_directive"),
    )
    target_ids = _normalize_target_path_group_ids(params.get("target_path_group_ids"))
    vivado_path_groups = _normalize_vivado_path_groups(params.get("vivado_path_groups"))
    if target_ids and vivado_path_groups:
        raise ValueError(INVALID_PHYSOPT_PATH_GROUP_SCOPE)
    if target_ids:
        path_group_source = PATH_GROUP_SOURCE_GENERATED_CANDIDATE
        path_group_names = target_ids
    elif vivado_path_groups:
        path_group_source = PATH_GROUP_SOURCE_VIVADO_EXISTING
        path_group_names = vivado_path_groups
    else:
        path_group_source = PATH_GROUP_SOURCE_NONE
        path_group_names = ()
    if not isinstance(estimated_runtime_sec, int) or estimated_runtime_sec <= 0:
        raise ValueError("invalid_physopt_timeout")
    vivado_tcl = params.get("vivado_tcl")
    if vivado_tcl is not None:
        if not isinstance(vivado_tcl, str) or not vivado_tcl.strip():
            raise ValueError(INVALID_PHYSOPT_TCL)
        expected_tcl = _physopt_command(spec.options, path_group_names)
        if not target_ids and vivado_tcl.strip() != expected_tcl:
            raise ValueError(INVALID_PHYSOPT_TCL)
        vivado_tcl = vivado_tcl.strip()
    return PhysoptNormalizedParams(
        physopt_directive=physopt_directive,
        physopt_mode=physopt_mode,
        options=spec.options,
        path_group_source=path_group_source,
        path_group_names=path_group_names,
        target_path_group_ids=target_ids,
        vivado_path_groups=vivado_path_groups,
        timeout_sec=estimated_runtime_sec,
        evidence_used=_string_tuple(params.get("evidence_used"), "evidence_used"),
        expected_risks=_string_tuple(params.get("expected_risks"), "expected_risks"),
        post_run_checks=_string_tuple(params.get("post_run_checks"), "post_run_checks"),
        vivado_tcl=vivado_tcl,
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
    resolution = _generated_tcl_resolution(group)
    _validate_generated_tcl_resolution(
        resolution,
        group_id=group_id,
        generated_name=generated_name,
        group_kind=str(group_kind),
    )
    create_command = _generated_group_tcl(group)
    _validate_generated_group_path_tcl(
        create_command,
        group_id=group_id,
        generated_name=generated_name,
        group_kind=str(group_kind),
        no_through_fallback=no_through_fallback,
        emit_through=emit_through,
    )
    cleanup_command = _build_generated_cleanup_group_path_command(
        generated_name=generated_name,
        group_kind=str(group_kind),
    )
    _validate_generated_group_path_tcl(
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
        tcl_resolution=dict(resolution),
        group_path_command=create_command,
        cleanup_group_path_command=cleanup_command,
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
                "physopt_mode": params.get("physopt_mode"),
                "physopt_directive": params.get("physopt_directive"),
                "path_group_source": None,
                "path_group_names": [],
                "target_candidate_group_ids": params.get("target_path_group_ids", []),
                "vivado_path_groups": params.get("vivado_path_groups", []),
                "options": [],
                "physopt_command": None,
                "timeout_sec": estimated_runtime_sec,
                "source_checkpoint_identity": None,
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


def _normalize_physopt_mode_and_directive(
    spec: PhysoptDirectiveSpec,
    *,
    physopt_mode: Any,
    physopt_directive: Any,
) -> tuple[str, str]:
    if physopt_directive is not None:
        if physopt_directive != spec.directive:
            raise ValueError(INVALID_PHYSOPT_DIRECTIVE)
        directive = str(physopt_directive)
    elif physopt_mode == spec.legacy_mode or physopt_mode == spec.directive:
        directive = spec.directive
    else:
        raise ValueError(INVALID_PHYSOPT_DIRECTIVE if physopt_mode is None else INVALID_PHYSOPT_MODE)

    if physopt_mode is None:
        mode = spec.legacy_mode or directive
    elif physopt_mode == spec.legacy_mode or physopt_mode == directive:
        mode = str(physopt_mode)
    else:
        raise ValueError(INVALID_PHYSOPT_MODE)
    return mode, directive


def _normalize_target_path_group_ids(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise ValueError(INVALID_PHYSOPT_TARGET_GROUPS)
    if not 1 <= len(value) <= MAX_TARGET_PATH_GROUP_IDS:
        raise ValueError(INVALID_PHYSOPT_TARGET_GROUPS)
    result: list[str] = []
    for item in value:
        if not isinstance(item, str) or TARGET_GROUP_ID_RE.fullmatch(item) is None:
            raise ValueError(INVALID_PHYSOPT_TARGET_GROUPS)
        if item in result:
            raise ValueError(INVALID_PHYSOPT_TARGET_GROUPS)
        result.append(item)
    return tuple(result)


def _normalize_vivado_path_groups(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise ValueError(INVALID_PHYSOPT_VIVADO_PATH_GROUPS)
    if not 1 <= len(value) <= MAX_VIVADO_PATH_GROUPS:
        raise ValueError(INVALID_PHYSOPT_VIVADO_PATH_GROUPS)
    result: list[str] = []
    for item in value:
        if not isinstance(item, str):
            raise ValueError(INVALID_PHYSOPT_VIVADO_PATH_GROUPS)
        name = item.strip()
        if not name or VIVADO_PATH_GROUP_RE.fullmatch(name) is None:
            raise ValueError(INVALID_PHYSOPT_VIVADO_PATH_GROUPS)
        if name in result:
            raise ValueError(INVALID_PHYSOPT_VIVADO_PATH_GROUPS)
        result.append(name)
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


def _validate_normalized_vivado_tcl(normalized: PhysoptNormalizedParams) -> None:
    if normalized.vivado_tcl is None:
        return
    if normalized.vivado_tcl != normalized.physopt_command:
        raise ValueError(INVALID_PHYSOPT_TCL)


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


def _generated_group_tcl(group: Mapping[str, Any]) -> str:
    value = group.get("generated_group_path_tcl")
    if not isinstance(value, str) or not value.strip():
        raise ValueError(MISSING_GENERATED_PATH_GROUP_TCL)
    return value.strip()


def _generated_tcl_resolution(group: Mapping[str, Any]) -> Mapping[str, Any]:
    value = group.get("generated_tcl_resolution")
    if not isinstance(value, Mapping):
        raise ValueError(PATH_GROUP_TCL_RESOLUTION_FAILED)
    return value


def _validate_generated_tcl_resolution(
    resolution: Mapping[str, Any],
    *,
    group_id: str,
    generated_name: str,
    group_kind: str,
) -> None:
    if resolution.get("group_name") not in {None, generated_name}:
        raise ValueError(PATH_GROUP_TCL_RESOLUTION_FAILED)
    if resolution.get("group_kind") not in {None, group_kind}:
        raise ValueError(PATH_GROUP_TCL_RESOLUTION_FAILED)
    if resolution.get("status") != "ok":
        raise ValueError(PATH_GROUP_TCL_RESOLUTION_FAILED)
    if _required_nonnegative_int(
        resolution.get("from_count"),
        PATH_GROUP_TCL_RESOLUTION_FAILED,
    ) < 1:
        raise ValueError(PATH_GROUP_TCL_RESOLUTION_FAILED)
    if _required_nonnegative_int(
        resolution.get("to_count"),
        PATH_GROUP_TCL_RESOLUTION_FAILED,
    ) < 1:
        raise ValueError(PATH_GROUP_TCL_RESOLUTION_FAILED)
    through_count = _required_nonnegative_int(
        resolution.get("through_count", 0),
        PATH_GROUP_TCL_RESOLUTION_FAILED,
    )
    if group_kind == GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER and through_count < 1:
        raise ValueError(PATH_GROUP_TCL_RESOLUTION_FAILED)
    if group_kind == GROUP_KIND_EXACT_SEED_BOUNDARY and through_count != 0:
        raise ValueError(PATH_GROUP_TCL_RESOLUTION_FAILED)
    if resolution.get("duplicate_predicate") is True:
        raise ValueError(PATH_GROUP_TCL_RESOLUTION_FAILED)
    resolution_width = resolution.get("group_width")
    if resolution_width is not None and _required_nonnegative_int(
        resolution_width,
        PATH_GROUP_TCL_RESOLUTION_FAILED,
    ) > MAX_GROUP_WIDTH:
        raise ValueError(PATH_GROUP_TCL_RESOLUTION_FAILED)
    if group_id == generated_name and resolution.get("group_name") not in {None, group_id}:
        raise ValueError(PATH_GROUP_TCL_RESOLUTION_FAILED)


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


def _validate_generated_group_path_tcl(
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


def _build_generated_cleanup_group_path_command(
    *,
    generated_name: str,
    group_kind: str,
) -> str:
    _validate_safe_generated_group_name(generated_name)
    from_var = f"{generated_name}_FROM"
    to_var = f"{generated_name}_TO"
    lines = [
        "group_path -default \\",
        f"  -from ${{{from_var}}} \\",
    ]
    if group_kind == GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER:
        lines.append(f"  -through ${{{generated_name}_THROUGH}} \\")
    elif group_kind != GROUP_KIND_EXACT_SEED_BOUNDARY:
        raise ValueError(UNSUPPORTED_GENERATED_PATH_GROUP_KIND)
    lines.append(f"  -to   ${{{to_var}}}")
    return "\n".join(lines)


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
    failure_reason_code: str | None = None,
    failure_detail: str | None = None,
) -> RecipeProvenance:
    if normalized is None:
        scope_data: dict[str, Any] = {
            "preset_ref": request.catalog_entry.preset_ref,
            "physopt_mode": request.action_params.get("physopt_mode"),
            "physopt_directive": request.action_params.get("physopt_directive"),
            "path_group_source": None,
            "path_group_names": [],
            "target_candidate_group_ids": request.action_params.get(
                "target_path_group_ids",
                [],
            ),
            "vivado_path_groups": request.action_params.get(
                "vivado_path_groups",
                [],
            ),
            "options": [],
            "physopt_command": None,
            "timeout_sec": request.catalog_entry.estimated_runtime_sec,
            "source_checkpoint_identity": _checkpoint_identity_to_dict(
                request.source_checkpoint_identity
            ),
            "selected_group_validation": [],
            "generated_group_kinds": [],
            "no_through_fallback_flags": [],
            "covered_seed_counts": [],
            "group_widths": [],
            "emit_through_summaries": [],
            "path_group_tcl_resolution_statuses": [],
            "group_path_commands": [],
            "cleanup_group_path_commands": [],
            "reports": {},
            "local_timing": [],
            "global_timing": {},
            "cleanup_succeeded": None,
            "evidence_used": [],
            "expected_risks": [],
            "post_run_checks": [],
            "failure_detail": failure_detail,
        }
    else:
        scope_data = normalized.scope_data(
            preset_ref=request.catalog_entry.preset_ref,
            source_checkpoint_identity=_checkpoint_identity_to_dict(
                request.source_checkpoint_identity
            ),
            selected_groups=selected_groups,
            physopt_run=physopt_run,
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
