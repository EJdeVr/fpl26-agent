from __future__ import annotations

import re
from dataclasses import dataclass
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
from fpl26_agent.features.contracts import (
    SELECTOR_GROUP_KIND_EXACT_STARTPOINT_TO_ENDPOINT,
)
from fpl26_agent.sessions.vivado_session import (
    CandidateGroupPhysOptRun,
    tcl_list_word,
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
TARGET_GROUP_ID_RE = re.compile(r"^pg_[0-9a-f]{10}([0-9a-f]{2})?$")
VIVADO_PATH_GROUP_RE = re.compile(r"^[A-Za-z0-9_.:/-]+$")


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
MISSING_PHYSOPT_PATH_GROUP_VALIDATION = "missing_physopt_path_group_validation"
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
    selector: Mapping[str, Any]
    path_group_validation: Mapping[str, Any]
    group_path_command: str
    cleanup_group_path_command: str

    def validation_summary(self) -> dict[str, Any]:
        validation = self.selector.get("validation")
        return {
            "candidate_group_id": self.candidate_group_id,
            "generated_vivado_path_group_name": self.generated_vivado_path_group_name,
            "selector_validation_collected": (
                validation.get("collected") if isinstance(validation, Mapping) else None
            ),
            "path_group_validation_status": self.path_group_validation.get("status"),
            "created": self.path_group_validation.get("created"),
            "report_timing_group_succeeded": self.path_group_validation.get(
                "report_timing_group_succeeded"
            ),
            "report_timing_path_count": self.path_group_validation.get(
                "report_timing_path_count"
            ),
            "actual_group_path_from_pin": self.path_group_validation.get(
                "actual_group_path_from_pin"
            ),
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
        if vivado_tcl.strip() != expected_tcl:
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
    current_id = snapshot.get("current_most_critical_group_id")
    if groups and current_id not in target_path_group_ids:
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
    validation_by_id = _path_group_validation_by_id(snapshot_source)
    selected: list[SelectedCandidatePathGroup] = []
    for group_id in target_path_group_ids:
        group = group_by_id.get(group_id)
        if group is None:
            raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
        generated_name = group.get("generated_vivado_path_group_name")
        if generated_name != group_id:
            raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
        selector = group.get("selector")
        if not isinstance(selector, Mapping):
            raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
        _validate_selector_for_physopt(group_id, selector)
        validation = validation_by_id.get(group_id)
        if validation is None:
            raise ValueError(MISSING_PHYSOPT_PATH_GROUP_VALIDATION)
        _validate_path_group_result_for_physopt(group_id, validation)
        _validate_generated_group_path_tcl(
            str(validation.get("generated_group_path_tcl") or ""),
            group_id=group_id,
        )
        group_path_command = _build_group_path_command(
            mode="create",
            group_id=group_id,
            selector=selector,
            path_group_validation=validation,
        )
        cleanup_command = _build_group_path_command(
            mode="default",
            group_id=group_id,
            selector=selector,
            path_group_validation=validation,
        )
        selected.append(
            SelectedCandidatePathGroup(
                candidate_group_id=group_id,
                generated_vivado_path_group_name=str(generated_name),
                selector=dict(selector),
                path_group_validation=dict(validation),
                group_path_command=group_path_command,
                cleanup_group_path_command=cleanup_command,
            )
        )
    return tuple(selected)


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


def _candidate_snapshot(snapshot_source: Any) -> Mapping[str, Any]:
    payload = _feature_snapshot_payload(snapshot_source)
    candidate_snapshot = payload.get("candidate_path_group_snapshot")
    if isinstance(candidate_snapshot, Mapping):
        if (
            candidate_snapshot.get("schema_version")
            != "llm_physopt_candidate_path_group_snapshot_v2"
        ):
            raise ValueError(INVALID_PHYSOPT_SNAPSHOT)
        return candidate_snapshot
    if payload.get("schema_version") == "llm_physopt_candidate_path_group_snapshot_v2":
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


def _path_group_validation_by_id(snapshot_source: Any) -> dict[str, Mapping[str, Any]]:
    extraction_result = getattr(snapshot_source, "feature_extraction_result", None)
    export = getattr(extraction_result, "path_group_validation_export", None)
    if export is None and isinstance(snapshot_source, Mapping):
        export = snapshot_source.get("path_group_validation_export")
    if export is None:
        raise ValueError(MISSING_PHYSOPT_PATH_GROUP_VALIDATION)
    payload = export.to_dict() if hasattr(export, "to_dict") else export
    if not isinstance(payload, Mapping):
        raise ValueError(MISSING_PHYSOPT_PATH_GROUP_VALIDATION)
    groups = payload.get("groups")
    if not isinstance(groups, Sequence) or isinstance(groups, (str, bytes, bytearray)):
        raise ValueError(MISSING_PHYSOPT_PATH_GROUP_VALIDATION)
    result: dict[str, Mapping[str, Any]] = {}
    for item in groups:
        if not isinstance(item, Mapping):
            raise ValueError(MISSING_PHYSOPT_PATH_GROUP_VALIDATION)
        group_id = item.get("candidate_group_id")
        if isinstance(group_id, str):
            result[group_id] = item
    return result


def _validate_selector_for_physopt(group_id: str, selector: Mapping[str, Any]) -> None:
    if selector.get("selector_schema_version") != "candidate_path_selector_v1":
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
    if selector.get("group_kind") != SELECTOR_GROUP_KIND_EXACT_STARTPOINT_TO_ENDPOINT:
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
    validation = selector.get("validation")
    if not isinstance(validation, Mapping):
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
    if validation.get("collected") is not True:
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
    queried = validation.get("queried_path_count")
    if not isinstance(queried, int) or isinstance(queried, bool) or queried < 1:
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
    target_clock = selector.get("target_clock")
    if not isinstance(target_clock, str) or not target_clock:
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
    if not isinstance(selector.get("timing_startpoint_pin"), str):
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
    if not isinstance(selector.get("first_data_source_pin"), str):
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
    endpoints = selector.get("timing_endpoint_pins")
    if not isinstance(endpoints, Sequence) or isinstance(endpoints, (str, bytes, bytearray)):
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
    if not endpoints or any(not isinstance(pin, str) or not pin for pin in endpoints):
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
    through = selector.get("through_data_pins", [])
    if not isinstance(through, Sequence) or isinstance(through, (str, bytes, bytearray)):
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
    if through:
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
    prefix = selector.get("canonical_selector_json_sha256_prefix")
    if isinstance(prefix, str) and not group_id.endswith(prefix):
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)


def _validate_path_group_result_for_physopt(
    group_id: str,
    result: Mapping[str, Any],
) -> None:
    if result.get("candidate_group_id") != group_id:
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
    if result.get("generated_vivado_path_group_name") != group_id:
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
    if result.get("status") != "ok":
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
    if result.get("created") is not True:
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
    if result.get("report_timing_group_succeeded") is not True:
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
    path_count = result.get("report_timing_path_count")
    if not isinstance(path_count, int) or isinstance(path_count, bool) or path_count < 1:
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
    if result.get("cleanup_succeeded") is not True:
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
    actual_from = result.get("actual_group_path_from_pin")
    if not isinstance(actual_from, str) or not actual_from:
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)


def _validate_generated_group_path_tcl(command: str, *, group_id: str) -> None:
    if not command.startswith("group_path "):
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
    if "\n" in command or "\r" in command or ";" in command:
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
    if group_id not in command:
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
    if (
        "-from [fpl26_feature_resolve_exact_pin " not in command
        or "-to [fpl26_feature_resolve_exact_pin" not in command
    ):
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
    forbidden_commands = (
        "[get_cells ",
        "[get_nets ",
        "[exec ",
        "[open ",
        "[source ",
        "[file ",
    )
    if any(forbidden in command for forbidden in forbidden_commands):
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)


def _build_group_path_command(
    *,
    mode: str,
    group_id: str,
    selector: Mapping[str, Any],
    path_group_validation: Mapping[str, Any],
) -> str:
    from_pin = str(path_group_validation["actual_group_path_from_pin"])
    endpoint_pins = tuple(str(pin) for pin in selector.get("timing_endpoint_pins", ()))
    if mode == "create":
        parts = ["group_path", "-name", tcl_word(group_id)]
    elif mode == "default":
        parts = ["group_path", "-default"]
    else:
        raise ValueError(f"unsupported group_path mode: {mode}")
    parts.extend(["-from", _get_pins_expr((from_pin,))])
    parts.extend(["-to", _get_pins_expr(endpoint_pins)])
    return " ".join(parts)


def _get_pins_expr(pin_names: Sequence[str]) -> str:
    if not pin_names:
        raise ValueError(INVALID_PHYSOPT_GROUP_SELECTION)
    if len(pin_names) == 1:
        return (
            "[fpl26_feature_resolve_exact_pin "
            f"{tcl_word('candidate_physopt_group_path_pin')} {tcl_word(pin_names[0])}]"
        )
    return (
        "[fpl26_feature_resolve_exact_pin_list "
        f"{tcl_word('candidate_physopt_group_path_pins')} "
        f"{tcl_list_word(pin_names)} 1]"
    )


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
