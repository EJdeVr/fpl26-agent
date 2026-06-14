from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping

from fpl26_agent.recipes.base import (
    RecipeExecutionRequest,
    RecipeExecutionResult,
    RecipeMutationStatus,
    RecipeProvenance,
    RecipeScopeKind,
)
from fpl26_agent.recipes.local_physical_common import (
    HARDBLOCK_NEIGHBOUR_PLACEMENT_DIRECTIVES,
    HARDBLOCK_NEIGHBOUR_PROFILE_LIMITS,
    HARDBLOCK_NEIGHBOUR_ROUTE_MODES,
    HARDBLOCK_NEIGHBOUR_SCOPE_PROFILES,
    TARGET_GROUP_ID_RE,
    CustomRecipeFollowup,
    apply_local_replace_tcl,
    extract_scope_seeds,
    normalize_custom_followup,
    parse_local_replace_records,
    resolve_target_group_ids,
    run_custom_followup_if_allowed,
    write_json,
    write_scope_name_file,
)
from fpl26_agent.types import ActionId, EquivalenceMode


HARDBLOCK_NEIGHBOUR_RECIPE_NAME = "hardblock_neighbour_repair"
HARDBLOCK_NEIGHBOUR_RECIPE_VERSION = "hardblock-neighbour-repair-v1"
HARDBLOCK_NEIGHBOUR_TOOL_FAILED = "hardblock_neighbour_repair_tool_failed"
HARDBLOCK_NEIGHBOUR_PLANNING_FAILED = "hardblock_neighbour_repair_planning_failed"
UNSUPPORTED_HARDBLOCK_NEIGHBOUR_ACTION = "unsupported_hardblock_neighbour_repair_action"
UNSUPPORTED_HARDBLOCK_NEIGHBOUR_PARAM = "unsupported_hardblock_neighbour_repair_param"


@dataclass(frozen=True)
class HardblockNeighbourRepairNormalizedParams:
    target_group_ids: tuple[str, ...]
    scope_profile: str
    placement_directive: str
    route_mode: str
    timeout_sec: int
    followup: CustomRecipeFollowup | None = None
    evidence_used: tuple[str, ...] = ()
    expected_risks: tuple[str, ...] = ()
    post_run_checks: tuple[str, ...] = ()

    @property
    def limits(self) -> Mapping[str, int]:
        return HARDBLOCK_NEIGHBOUR_PROFILE_LIMITS[self.scope_profile]

    def to_action_params(self) -> dict[str, Any]:
        params: dict[str, Any] = {
            "target": {
                "mode": "groups",
                "group_ids": list(self.target_group_ids),
            },
            "scope_profile": self.scope_profile,
            "placement_directive": self.placement_directive,
            "route_mode": self.route_mode,
            "timeout_sec": self.timeout_sec,
        }
        if self.followup is not None:
            params["followup"] = self.followup.to_dict()
        if self.evidence_used:
            params["evidence_used"] = list(self.evidence_used)
        if self.expected_risks:
            params["expected_risks"] = list(self.expected_risks)
        if self.post_run_checks:
            params["post_run_checks"] = list(self.post_run_checks)
        return params


class HardblockNeighbourRepairRecipe:
    name = HARDBLOCK_NEIGHBOUR_RECIPE_NAME
    version = HARDBLOCK_NEIGHBOUR_RECIPE_VERSION
    equivalence_mode = EquivalenceMode.NOT_RUN

    def execute(self, request: RecipeExecutionRequest) -> RecipeExecutionResult:
        normalized: HardblockNeighbourRepairNormalizedParams | None = None
        scope: Mapping[str, Any] | None = None
        records: Mapping[str, Any] = {}
        local_metrics: Mapping[str, Any] | None = None
        followup_metrics: Mapping[str, Any] | None = None
        try:
            normalized = normalize_hardblock_neighbour_repair_params(
                action_id=request.action_id,
                params=request.action_params,
                estimated_runtime_sec=request.catalog_entry.estimated_runtime_sec,
                snapshot=request.snapshot,
            )
        except ValueError as exc:
            return _failed_result(
                request=request,
                action_params=dict(request.action_params),
                normalized=normalized,
                scope=scope,
                failure_reason_code=str(exc),
            )

        action_params = normalized.to_action_params()
        try:
            if request.rw_worker is None:
                raise RuntimeError("hardblock.neighbour_repair requires RapidWright worker")
            artifact_dir = _artifact_dir(request)
            feature_result = getattr(request.snapshot, "feature_extraction_result", None)
            if feature_result is None:
                raise RuntimeError("hardblock.neighbour_repair requires feature extraction result")
            seeds = extract_scope_seeds(feature_result, normalized.target_group_ids)
            write_json(artifact_dir / "hardblock_neighbour_seeds.json", seeds)
            if not seeds["cell_names"] and not seeds["net_names"]:
                raise RuntimeError("hardblock neighbour seed extraction produced no cells or nets")

            scope = request.rw_worker.plan_hardblock_neighbour_scope(
                seed_cell_names=seeds["cell_names"],
                seed_net_names=seeds["net_names"],
                max_move_cells=normalized.limits["max_move_cells"],
                max_ripup_nets=normalized.limits["max_ripup_nets"],
                max_net_loads=normalized.limits["max_net_loads"],
                route_halo_tiles=normalized.limits["route_halo_tiles"],
                max_accepted_sites=normalized.limits["max_accepted_sites"],
            ).result
            write_json(artifact_dir / "hardblock_neighbour_scope.json", scope)
            move_file = write_scope_name_file(
                artifact_dir / "move_cells.txt",
                tuple(scope.get("move_cells", ())),
            )
            ripup_file = write_scope_name_file(
                artifact_dir / "ripup_nets.txt",
                tuple(scope.get("ripup_nets", ())),
            )
            stdout = apply_local_replace_tcl(
                vivado_session=request.vivado_session,
                artifact_dir=artifact_dir,
                contest_clock=request.contest_clock,
                move_cells_file=move_file,
                ripup_nets_file=ripup_file,
                max_move_cells=normalized.limits["max_move_cells"],
                max_ripup_nets=normalized.limits["max_ripup_nets"],
                placement_directive=normalized.placement_directive,
                route_mode=normalized.route_mode,
                timeout_sec=normalized.timeout_sec,
            )
            (artifact_dir / "hardblock_neighbour_repair_stdout.log").write_text(
                stdout,
                encoding="utf-8",
                errors="replace",
            )
            records = parse_local_replace_records(stdout)
            local_metric = request.vivado_session.query_contest_clock(request.contest_clock)
            local_metrics = asdict(local_metric)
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
                action_params=action_params,
                normalized=normalized,
                scope=scope,
                records=records,
                local_metrics=local_metrics,
                followup_metrics=followup_metrics,
                failure_reason_code=(
                    HARDBLOCK_NEIGHBOUR_PLANNING_FAILED
                    if scope is None
                    else HARDBLOCK_NEIGHBOUR_TOOL_FAILED
                ),
                failure_detail=f"{exc.__class__.__name__}: {exc}",
            )

        provenance = _provenance(
            request=request,
            action_params=action_params,
            mutation_status=RecipeMutationStatus.MUTATED_SCRATCH,
            normalized=normalized,
            scope=scope,
            records=records,
            local_metrics=local_metrics,
            followup_metrics=followup_metrics,
            failure_detail=None,
        )
        return RecipeExecutionResult.mutated_scratch(
            scratch_checkpoint_path=request.scratch_checkpoint_path,
            action_params=action_params,
            provenance=provenance,
            fast_gate_evidence=fast_gate,
        )


def normalize_hardblock_neighbour_repair_params(
    *,
    action_id: str,
    params: Mapping[str, Any],
    estimated_runtime_sec: int,
    snapshot: Any,
) -> HardblockNeighbourRepairNormalizedParams:
    if action_id != ActionId.HARDBLOCK_NEIGHBOUR_REPAIR.value:
        raise ValueError(UNSUPPORTED_HARDBLOCK_NEIGHBOUR_ACTION)
    unexpected = set(params) - {
        "target",
        "scope_profile",
        "placement_directive",
        "route_mode",
        "followup",
        "evidence_used",
        "expected_risks",
        "post_run_checks",
    }
    if unexpected:
        raise ValueError(UNSUPPORTED_HARDBLOCK_NEIGHBOUR_PARAM)
    target = params.get("target")
    if not isinstance(target, Mapping):
        raise ValueError("invalid_hardblock_neighbour_repair_target")
    target_group_ids = resolve_target_group_ids(snapshot, target)
    for group_id in target_group_ids:
        if not TARGET_GROUP_ID_RE.match(group_id):
            raise ValueError("invalid_hardblock_neighbour_target_group")
    scope_profile = _enum_value(
        params.get("scope_profile"),
        HARDBLOCK_NEIGHBOUR_SCOPE_PROFILES,
        "scope_profile",
    )
    placement_directive = _enum_value(
        params.get("placement_directive"),
        HARDBLOCK_NEIGHBOUR_PLACEMENT_DIRECTIVES,
        "placement_directive",
    )
    route_mode = _enum_value(
        params.get("route_mode"),
        HARDBLOCK_NEIGHBOUR_ROUTE_MODES,
        "route_mode",
    )
    followup = normalize_custom_followup(
        params.get("followup"),
        default_required_local_delta_fmax_mhz=-5.0,
        error_prefix="hardblock_neighbour",
    )
    if not isinstance(estimated_runtime_sec, int) or estimated_runtime_sec <= 0:
        raise ValueError("invalid_hardblock_neighbour_timeout")
    return HardblockNeighbourRepairNormalizedParams(
        target_group_ids=target_group_ids,
        scope_profile=scope_profile,
        placement_directive=placement_directive,
        route_mode=route_mode,
        timeout_sec=estimated_runtime_sec,
        followup=followup,
        evidence_used=_string_tuple(params.get("evidence_used"), "evidence_used"),
        expected_risks=_string_tuple(params.get("expected_risks"), "expected_risks"),
        post_run_checks=_string_tuple(params.get("post_run_checks"), "post_run_checks"),
    )


def _failed_result(
    *,
    request: RecipeExecutionRequest,
    action_params: Mapping[str, Any],
    failure_reason_code: str,
    normalized: HardblockNeighbourRepairNormalizedParams | None = None,
    scope: Mapping[str, Any] | None = None,
    records: Mapping[str, Any] | None = None,
    local_metrics: Mapping[str, Any] | None = None,
    followup_metrics: Mapping[str, Any] | None = None,
    failure_detail: str | None = None,
) -> RecipeExecutionResult:
    provenance = _provenance(
        request=request,
        action_params=action_params,
        mutation_status=RecipeMutationStatus.FAILED,
        normalized=normalized,
        scope=scope,
        records=records or {},
        local_metrics=local_metrics,
        followup_metrics=followup_metrics,
        failure_detail=failure_detail,
        failure_reason_code=failure_reason_code,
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
    normalized: HardblockNeighbourRepairNormalizedParams | None,
    scope: Mapping[str, Any] | None,
    records: Mapping[str, Any],
    local_metrics: Mapping[str, Any] | None,
    followup_metrics: Mapping[str, Any] | None,
    failure_detail: str | None,
    failure_reason_code: str | None = None,
) -> RecipeProvenance:
    scope_data: dict[str, Any] = {
        "recipe": HARDBLOCK_NEIGHBOUR_RECIPE_NAME,
        "recipe_version": HARDBLOCK_NEIGHBOUR_RECIPE_VERSION,
        "target_candidate_group_ids": (
            [] if normalized is None else list(normalized.target_group_ids)
        ),
        "scope_profile": None if normalized is None else normalized.scope_profile,
        "placement_directive": None if normalized is None else normalized.placement_directive,
        "route_mode": None if normalized is None else normalized.route_mode,
        "limits": {} if normalized is None else dict(normalized.limits),
        "scope": {} if scope is None else dict(scope),
        "hardblock_neighbour_records": dict(records),
        "local_metrics": {} if local_metrics is None else dict(local_metrics),
        "followup_metrics": {} if followup_metrics is None else dict(followup_metrics),
        "source_checkpoint_identity": (
            None
            if request.source_checkpoint_identity is None
            else request.source_checkpoint_identity.to_dict()
            if hasattr(request.source_checkpoint_identity, "to_dict")
            else request.source_checkpoint_identity
        ),
        "failure_detail": failure_detail,
    }
    if normalized is not None:
        scope_data["followup"] = (
            None if normalized.followup is None else normalized.followup.to_dict()
        )
        scope_data["evidence_used"] = list(normalized.evidence_used)
        scope_data["expected_risks"] = list(normalized.expected_risks)
        scope_data["post_run_checks"] = list(normalized.post_run_checks)
    return RecipeProvenance(
        candidate_id=request.candidate_id,
        iteration=request.iteration,
        action_id=request.action_id,
        preset_ref=request.catalog_entry.preset_ref,
        action_params=dict(action_params),
        scratch_checkpoint_path=request.scratch_checkpoint_path,
        mutation_status=mutation_status,
        recipe_name=HARDBLOCK_NEIGHBOUR_RECIPE_NAME,
        scope_kind=RecipeScopeKind.HARDBLOCK_NEIGHBOUR_REPAIR,
        scope_data=scope_data,
        failure_reason_code=failure_reason_code,
        equivalence_mode=EquivalenceMode.NOT_RUN,
        recipe_version=HARDBLOCK_NEIGHBOUR_RECIPE_VERSION,
    )


def _artifact_dir(request: RecipeExecutionRequest) -> Path:
    path = Path(request.artifact_dir or request.scratch_checkpoint_path.with_suffix(".artifacts"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def _enum_value(value: Any, allowed: tuple[str, ...], name: str) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise ValueError(f"invalid_hardblock_neighbour_{name}")
    return value


def _string_tuple(value: Any, field: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, (list, tuple)):
        raise ValueError(f"invalid_hardblock_neighbour_{field}")
    result: list[str] = []
    for item in value:
        if not isinstance(item, str) or not item:
            raise ValueError(f"invalid_hardblock_neighbour_{field}")
        result.append(item)
    return tuple(result)

