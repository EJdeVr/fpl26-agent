from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from fpl26_agent.recipes.base import (
    PHYSICAL_ONLY_RECIPE_EQUIVALENCE,
    RecipeExecutionRequest,
    RecipeExecutionResult,
    RecipeMutationStatus,
    RecipeProvenance,
    RecipeScopeKind,
    stable_scope_digest,
)
from fpl26_agent.recipes.physopt_portfolio import (
    ALLOWED_PHYSOPT_OPTION_NAMES,
    PHYSOPT_OPTION_TO_ARG,
)
from fpl26_agent.sessions.vivado_session import CandidateGroupPhysOptRun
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


PHYSOPT_DIRECTIVE_RECIPE_NAME = "physopt_directive"
PHYSOPT_DIRECTIVE_RECIPE_VERSION = "physopt-directive-v1"
PHYSOPT_COMPREHENSIVE_DIRECTIVE = "ComprehensivePhysOpt"
PHYSOPT_COMPREHENSIVE_OPTION_NAMES = ALLOWED_PHYSOPT_OPTION_NAMES
PHYSOPT_COMPREHENSIVE_OPTION_ARGS = tuple(
    PHYSOPT_OPTION_TO_ARG[name] for name in PHYSOPT_COMPREHENSIVE_OPTION_NAMES
)
PHYSOPT_VIVADO_DIRECTIVE_NAMES = (
    "Default",
    "Explore",
    "AggressiveExplore",
    "ExploreWithHoldFix",
    "ExploreWithAggressiveHoldFix",
    "AddRetime",
    "AlternateFlowWithRetiming",
    "AlternateReplication",
    "AggressiveFanoutOpt",
    "RuntimeOptimized",
)
PHYSOPT_DIRECTIVE_NAMES = (
    PHYSOPT_COMPREHENSIVE_DIRECTIVE,
    *PHYSOPT_VIVADO_DIRECTIVE_NAMES[1:],
)
PHYSOPT_ACCEPTED_DIRECTIVE_NAMES = (
    *PHYSOPT_DIRECTIVE_NAMES,
    PHYSOPT_VIVADO_DIRECTIVE_NAMES[0],
)
PHYSOPT_DIRECTIVE_ACTION_IDS = {ActionId.PHYSOPT_DIRECTIVE.value}

INVALID_PHYSOPT_DIRECTIVE = "invalid_physopt_directive"
UNSUPPORTED_PHYSOPT_DIRECTIVE_ACTION = "unsupported_physopt_directive_action"
UNSUPPORTED_PHYSOPT_DIRECTIVE_PARAM = "unsupported_physopt_directive_param"
PHYSOPT_DIRECTIVE_TOOL_FAILED = "physopt_directive_tool_failed"


@dataclass(frozen=True)
class PhysoptDirectiveNormalizedParams:
    directive: str
    timeout_sec: int
    temporary_setup_wns_target_ns: float | None = None
    evidence_used: tuple[str, ...] = ()
    expected_risks: tuple[str, ...] = ()
    post_run_checks: tuple[str, ...] = ()

    @property
    def physopt_command(self) -> str:
        if self.directive == PHYSOPT_COMPREHENSIVE_DIRECTIVE:
            return _comprehensive_physopt_command()
        return f"phys_opt_design -directive {self.directive}"

    def to_action_params(self) -> dict[str, Any]:
        params: dict[str, Any] = {
            "directive": self.directive,
        }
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
        physopt_run: CandidateGroupPhysOptRun | None = None,
        effective_temporary_target: EffectiveTemporarySetupWnsTarget | None = None,
        physopt_report_summary: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        result = {
            "preset_ref": preset_ref,
            "physopt_directive_name": self.directive,
            "path_group_source": "none",
            "path_group_names": [],
            "target_candidate_group_ids": [],
            "options": list(_directive_options(self.directive)),
            "physopt_command": self.physopt_command,
            "timeout_sec": self.timeout_sec,
            "source_checkpoint_identity": source_checkpoint_identity,
            "selected_group_validation": [],
            "group_path_commands": [],
            "cleanup_group_path_commands": [],
            "reports": {} if physopt_run is None else dict(physopt_run.reports),
            "local_timing": [],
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
            result[PHYSOPT_REPORT_SUMMARY_KEY] = _json_ready(physopt_report_summary)
        return result


class PhysoptDirectiveRecipe:
    name = PHYSOPT_DIRECTIVE_RECIPE_NAME
    version = PHYSOPT_DIRECTIVE_RECIPE_VERSION
    equivalence_mode = PHYSICAL_ONLY_RECIPE_EQUIVALENCE

    def execute(self, request: RecipeExecutionRequest) -> RecipeExecutionResult:
        normalized: PhysoptDirectiveNormalizedParams | None = None
        try:
            normalized = normalize_physopt_directive_params(
                action_id=request.action_id,
                params=request.action_params,
                estimated_runtime_sec=request.catalog_entry.estimated_runtime_sec,
            )
        except ValueError as exc:
            return _failed_result(
                request=request,
                action_params=dict(request.action_params),
                failure_reason_code=str(exc),
                normalized=normalized,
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
            if normalized.directive == PHYSOPT_COMPREHENSIVE_DIRECTIVE:
                physopt_run = request.vivado_session.run_physopt_design(
                    preset_name=request.action_id,
                    physopt_directive=normalized.directive,
                    physopt_mode="physopt_design",
                    physopt_options=PHYSOPT_COMPREHENSIVE_OPTION_ARGS,
                    path_group_names=(),
                    target_candidate_group_ids=(),
                    group_path_commands=(),
                    cleanup_group_path_commands=(),
                    temporary_timing_constraint=session_temporary_constraint,
                    report_dir=_report_dir(request),
                    timeout_sec=None,
                )
            else:
                physopt_run = request.vivado_session.run_physopt_directive_design(
                    preset_name=request.action_id,
                    directive=normalized.directive,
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
                failure_reason_code=PHYSOPT_DIRECTIVE_TOOL_FAILED,
                normalized=normalized,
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
            physopt_run=physopt_run,
            effective_temporary_target=effective_temporary_target,
            physopt_report_summary=physopt_report_summary,
        )
        return RecipeExecutionResult.mutated_scratch(
            scratch_checkpoint_path=request.scratch_checkpoint_path,
            action_params=action_params,
            provenance=provenance,
        )


def normalize_physopt_directive_params(
    *,
    action_id: str,
    params: Mapping[str, Any],
    estimated_runtime_sec: int,
) -> PhysoptDirectiveNormalizedParams:
    if action_id not in PHYSOPT_DIRECTIVE_ACTION_IDS:
        raise ValueError(UNSUPPORTED_PHYSOPT_DIRECTIVE_ACTION)
    unexpected = set(params) - {
        "directive",
        TEMPORARY_SETUP_WNS_TARGET_PARAM,
        "evidence_used",
        "expected_risks",
        "post_run_checks",
    }
    if unexpected:
        raise ValueError(UNSUPPORTED_PHYSOPT_DIRECTIVE_PARAM)
    directive = params.get("directive")
    if not isinstance(directive, str) or directive not in PHYSOPT_ACCEPTED_DIRECTIVE_NAMES:
        raise ValueError(INVALID_PHYSOPT_DIRECTIVE)
    return PhysoptDirectiveNormalizedParams(
        directive=directive,
        timeout_sec=_positive_timeout_sec(estimated_runtime_sec),
        temporary_setup_wns_target_ns=normalize_temporary_setup_wns_target(
            params.get(TEMPORARY_SETUP_WNS_TARGET_PARAM)
        ),
        evidence_used=_string_tuple(params.get("evidence_used"), "evidence_used"),
        expected_risks=_string_tuple(params.get("expected_risks"), "expected_risks"),
        post_run_checks=_string_tuple(params.get("post_run_checks"), "post_run_checks"),
    )


def is_physopt_directive_action(action_id: str) -> bool:
    return action_id in PHYSOPT_DIRECTIVE_ACTION_IDS


def is_comprehensive_physopt_directive(directive: object) -> bool:
    return directive == PHYSOPT_COMPREHENSIVE_DIRECTIVE


def comprehensive_physopt_command() -> str:
    return _comprehensive_physopt_command()


def _directive_options(directive: str) -> tuple[str, ...]:
    if directive == PHYSOPT_COMPREHENSIVE_DIRECTIVE:
        return PHYSOPT_COMPREHENSIVE_OPTION_ARGS
    return ("-directive", directive)


def _comprehensive_physopt_command() -> str:
    return " ".join(("phys_opt_design", *PHYSOPT_COMPREHENSIVE_OPTION_ARGS))


def _positive_timeout_sec(value: object) -> int:
    if isinstance(value, bool):
        return 1
    try:
        result = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 1
    return max(1, result)


def _scope_directive_name(value: object) -> str | None:
    if isinstance(value, str) and value in PHYSOPT_ACCEPTED_DIRECTIVE_NAMES:
        return value
    return None


def _action_params_with_effective_temporary_target(
    action_params: Mapping[str, Any],
    effective_temporary_target: EffectiveTemporarySetupWnsTarget,
) -> dict[str, Any]:
    result = dict(action_params)
    if effective_temporary_target.target_ns is not None:
        result[TEMPORARY_SETUP_WNS_TARGET_PARAM] = effective_temporary_target.target_ns
    result[TEMPORARY_SETUP_WNS_TARGET_SOURCE_PARAM] = effective_temporary_target.source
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
    normalized: PhysoptDirectiveNormalizedParams | None = None,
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
    normalized: PhysoptDirectiveNormalizedParams | None = None,
    physopt_run: CandidateGroupPhysOptRun | None = None,
    effective_temporary_target: EffectiveTemporarySetupWnsTarget | None = None,
    physopt_report_summary: Mapping[str, Any] | None = None,
    failure_reason_code: str | None = None,
    failure_detail: str | None = None,
) -> RecipeProvenance:
    if normalized is None:
        scope_data: dict[str, Any] = {
            "preset_ref": request.catalog_entry.preset_ref,
            "physopt_directive_name": _scope_directive_name(
                request.action_params.get("directive")
            ),
            "path_group_source": "none",
            "path_group_names": [],
            "target_candidate_group_ids": [],
            "options": [],
            "physopt_command": None,
            "timeout_sec": _positive_timeout_sec(
                request.catalog_entry.estimated_runtime_sec
            ),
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
            scope_data[PHYSOPT_REPORT_SUMMARY_KEY] = _json_ready(
                physopt_report_summary
            )
    else:
        scope_data = normalized.scope_data(
            preset_ref=request.catalog_entry.preset_ref,
            source_checkpoint_identity=_checkpoint_identity_to_dict(
                request.source_checkpoint_identity
            ),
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
        recipe_name=PHYSOPT_DIRECTIVE_RECIPE_NAME,
        recipe_version=PHYSOPT_DIRECTIVE_RECIPE_VERSION,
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


def _report_dir(request: RecipeExecutionRequest) -> Path:
    if request.artifact_dir is not None:
        root = Path(request.artifact_dir)
    else:
        root = request.scratch_checkpoint_path.parent / "physopt_directive_reports"
    return (root / _safe_report_segment(request.candidate_id)).resolve()


def _safe_report_segment(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]", "_", value)
    return cleaned or "physopt_directive_candidate"


def _json_ready(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, Mapping):
        return {str(key): _json_ready(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json_ready(item) for item in value]
    return value


def _string_tuple(value: Any, field_name: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, tuple | list):
        raise ValueError(f"invalid_{field_name}")
    result: list[str] = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise ValueError(f"invalid_{field_name}")
        result.append(item.strip())
    return tuple(result)
