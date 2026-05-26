from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Mapping, Sequence

from jsonschema import Draft202012Validator

from fpl26_agent.config import repo_root
from fpl26_agent.metrics.contest_clock import ContestCriticalPath
from fpl26_agent.recipes.base import RecipeExecutionRequest
from fpl26_agent.sessions.rw_worker_client import (
    RwWorkerClientError,
    validate_detour_move_apply_response,
)
from fpl26_agent.types import ActionId, EquivalenceMode
from fpl26_agent.utils.json_io import read_json
from fpl26_agent.validation.checkpoint_manager import fingerprint_checkpoint


DETOUR_MOVE_SCHEMA_VERSION = 1
DETOUR_LOCAL_MOVE_RECIPE_NAME = "detour_local_move"
DETOUR_LOCAL_MOVE_RECIPE_VERSION = "detour-local-move-v1"
DETOUR_MOVE_PLAN_KIND = "detour_local_move_v1"
DETOUR_PHYSICAL_MOVE_PROOF_KIND = "detour_physical_move_v1"

MOVE_DETOUR_GUIDED = ActionId.MOVE_DETOUR_GUIDED.value
MOVE_DETOUR_GUIDED_FENCE_AWARE = ActionId.MOVE_DETOUR_GUIDED_FENCE_AWARE.value
DETOUR_MOVE_ACTION_IDS = {
    MOVE_DETOUR_GUIDED,
    MOVE_DETOUR_GUIDED_FENCE_AWARE,
}

FENCE_MODE_NONE = "none"
FENCE_MODE_CRITICAL_PATH_WINDOW = "critical_path_window"
SUPPORTED_FENCE_MODES = {FENCE_MODE_NONE, FENCE_MODE_CRITICAL_PATH_WINDOW}
REPAIR_MODE_TARGETED_NETS_DELAY = "targeted_nets_delay"
SUPPORTED_REPAIR_MODES = {REPAIR_MODE_TARGETED_NETS_DELAY}

UNSUPPORTED_DETOUR_MOVE_ACTION = "unsupported_detour_move_action"
UNSUPPORTED_DETOUR_MOVE_PARAM = "unsupported_detour_move_param"
INVALID_DETOUR_MOVE_LIMIT = "invalid_detour_move_limit"
INVALID_DETOUR_MOVE_FENCE_MODE = "invalid_detour_move_fence_mode"
INVALID_DETOUR_MOVE_REPAIR_MODE = "invalid_detour_move_repair_mode"
OCCUPIED_SITE_MOVE_BLOCKED = "occupied_site_move_blocked"
SOURCE_CHECKPOINT_IDENTITY_REQUIRED = "source_checkpoint_identity_required"
EMPTY_DETOUR_MOVE_PLAN = "empty_detour_move_plan"
DETOUR_MOVE_PLAN_OVER_CAP = "detour_move_plan_over_cap"
INVALID_MOVEMENT_PROOF = "invalid_movement_proof"
RW_DETOUR_MOVE_PLANNING_FAILED = "rw_detour_move_planning_failed"
RW_DETOUR_MOVE_APPLY_FAILED = "rw_detour_move_apply_failed"
RW_DETOUR_MOVE_APPLY_RESPONSE_INVALID = "rw_detour_move_apply_response_invalid"
CANDIDATE_CHECKPOINT_IDENTITY_MISMATCH = "candidate_checkpoint_identity_mismatch"
VIVADO_CANDIDATE_OPEN_FAILED = "vivado_candidate_open_failed"
VIVADO_REPAIR_FAILED = "vivado_repair_failed"
VIVADO_SAVE_FAILED = "vivado_save_failed"
MOVEMENT_PROOF_WRITE_FAILED = "movement_proof_write_failed"
DETOUR_MOVE_CLEANUP_FAILED = "detour_move_cleanup_failed"

MAX_CANDIDATE_CELLS_CAPPED = "max_candidate_cells_capped"
MAX_MOVED_CELLS_CAPPED = "max_moved_cells_capped"
MAX_CANDIDATE_SITES_PER_CELL_CAPPED = "max_candidate_sites_per_cell_capped"
SEARCH_RADIUS_TILES_CAPPED = "search_radius_tiles_capped"
MAX_IMPACTED_NETS_CAPPED = "max_impacted_nets_capped"
MAX_ROUTE_REPAIR_NETS_CAPPED = "max_route_repair_nets_capped"
MAX_BOUNDARY_ROUTE_COST_CAPPED = "max_boundary_route_cost_capped"
FENCE_MARGIN_TILES_CAPPED = "fence_margin_tiles_capped"
TIMEOUT_SEC_CAPPED = "timeout_sec_capped"


@dataclass(frozen=True)
class DetourMoveHardCaps:
    max_candidate_cells: int
    max_moved_cells: int
    max_candidate_sites_per_cell: int
    search_radius_tiles: int
    max_impacted_nets: int
    max_route_repair_nets: int
    max_boundary_route_cost: float
    fence_margin_tiles: int
    timeout_sec: int


DETOUR_MOVE_HARD_CAPS_BY_ACTION = {
    MOVE_DETOUR_GUIDED: DetourMoveHardCaps(
        max_candidate_cells=16,
        max_moved_cells=1,
        max_candidate_sites_per_cell=16,
        search_radius_tiles=16,
        max_impacted_nets=12,
        max_route_repair_nets=12,
        max_boundary_route_cost=8.0,
        fence_margin_tiles=0,
        timeout_sec=240,
    ),
    MOVE_DETOUR_GUIDED_FENCE_AWARE: DetourMoveHardCaps(
        max_candidate_cells=32,
        max_moved_cells=1,
        max_candidate_sites_per_cell=32,
        search_radius_tiles=30,
        max_impacted_nets=24,
        max_route_repair_nets=24,
        max_boundary_route_cost=12.0,
        fence_margin_tiles=12,
        timeout_sec=300,
    ),
}

_CAP_FIELDS = (
    "max_candidate_cells",
    "max_moved_cells",
    "max_candidate_sites_per_cell",
    "search_radius_tiles",
    "max_impacted_nets",
    "max_route_repair_nets",
    "max_boundary_route_cost",
    "fence_margin_tiles",
    "timeout_sec",
)
_CAP_REASON_BY_FIELD = {
    "max_candidate_cells": MAX_CANDIDATE_CELLS_CAPPED,
    "max_moved_cells": MAX_MOVED_CELLS_CAPPED,
    "max_candidate_sites_per_cell": MAX_CANDIDATE_SITES_PER_CELL_CAPPED,
    "search_radius_tiles": SEARCH_RADIUS_TILES_CAPPED,
    "max_impacted_nets": MAX_IMPACTED_NETS_CAPPED,
    "max_route_repair_nets": MAX_ROUTE_REPAIR_NETS_CAPPED,
    "max_boundary_route_cost": MAX_BOUNDARY_ROUTE_COST_CAPPED,
    "fence_margin_tiles": FENCE_MARGIN_TILES_CAPPED,
    "timeout_sec": TIMEOUT_SEC_CAPPED,
}
_INT_CAP_FIELDS = (
    "max_candidate_cells",
    "max_moved_cells",
    "max_candidate_sites_per_cell",
    "search_radius_tiles",
    "max_impacted_nets",
    "max_route_repair_nets",
    "timeout_sec",
)


class DetourMoveMutationStatus(str, Enum):
    NOT_ATTEMPTED = "NOT_ATTEMPTED"
    MUTATED_SCRATCH = "MUTATED_SCRATCH"
    FAILED = "FAILED"


@dataclass(frozen=True)
class DetourMoveNormalizedParams:
    max_candidate_cells: int
    max_moved_cells: int
    max_candidate_sites_per_cell: int
    search_radius_tiles: int
    same_clock_region_required: bool
    only_use_empty_sites: bool
    allow_occupied_site_free_bel: bool
    max_impacted_nets: int
    max_route_repair_nets: int
    min_detour_ratio: float
    min_predicted_route_span_reduction: float
    max_boundary_route_cost: float
    fence_mode: str
    fence_margin_tiles: int
    avoid_hard_block_columns: bool
    repair_mode: str
    timeout_sec: int
    preserve_unaffected_route_claims: bool
    action_id: str
    requested_caps: Mapping[str, int | float]

    @property
    def cap_profile(self) -> str:
        if self.action_id == MOVE_DETOUR_GUIDED:
            return "detour_guided"
        if self.action_id == MOVE_DETOUR_GUIDED_FENCE_AWARE:
            return "detour_guided_fence_aware"
        return "unknown"

    @property
    def plan_kind(self) -> str:
        return DETOUR_MOVE_PLAN_KIND

    def selected_planner_caps(self) -> dict[str, Any]:
        return self.to_action_params()

    def to_action_params(self) -> dict[str, Any]:
        return {
            "max_candidate_cells": self.max_candidate_cells,
            "max_moved_cells": self.max_moved_cells,
            "max_candidate_sites_per_cell": self.max_candidate_sites_per_cell,
            "search_radius_tiles": self.search_radius_tiles,
            "same_clock_region_required": self.same_clock_region_required,
            "only_use_empty_sites": self.only_use_empty_sites,
            "allow_occupied_site_free_bel": self.allow_occupied_site_free_bel,
            "max_impacted_nets": self.max_impacted_nets,
            "max_route_repair_nets": self.max_route_repair_nets,
            "min_detour_ratio": self.min_detour_ratio,
            "min_predicted_route_span_reduction": (
                self.min_predicted_route_span_reduction
            ),
            "max_boundary_route_cost": self.max_boundary_route_cost,
            "fence_mode": self.fence_mode,
            "fence_margin_tiles": self.fence_margin_tiles,
            "avoid_hard_block_columns": self.avoid_hard_block_columns,
            "repair_mode": self.repair_mode,
            "timeout_sec": self.timeout_sec,
            "preserve_unaffected_route_claims": self.preserve_unaffected_route_claims,
        }

    def cap_reason_tags(self) -> tuple[str, ...]:
        tags: list[str] = []
        for field in _CAP_FIELDS:
            requested = self.requested_caps.get(field)
            if requested is not None and requested != getattr(self, field):
                tags.append(_CAP_REASON_BY_FIELD[field])
        return tuple(tags)


@dataclass(frozen=True)
class DetourMovePlan:
    action_id: str
    preset_ref: str | None
    normalized_params: DetourMoveNormalizedParams
    source_checkpoint_identity: Mapping[str, Any]
    evidence_snapshot_summary: Mapping[str, Any]
    selected_timing_evidence: Mapping[str, Any]
    moved_cells: tuple[Mapping[str, Any], ...]
    target_placements: tuple[Mapping[str, Any], ...]
    target_legality_evidence: Mapping[str, Any]
    fence_evidence: Mapping[str, Any]
    impacted_nets: tuple[str, ...]
    repair_scope: Mapping[str, Any]
    route_preservation_claims: Mapping[str, Any]
    planner_score: float
    planner_score_components: Mapping[str, Any]
    rejected_counts_by_reason: Mapping[str, int]
    rejected_candidate_summaries: tuple[Mapping[str, Any], ...]
    placement_bucket_summary: Mapping[str, Any]
    plan_kind: str = DETOUR_MOVE_PLAN_KIND
    schema_version: int = DETOUR_MOVE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.action_id not in DETOUR_MOVE_ACTION_IDS:
            raise ValueError(UNSUPPORTED_DETOUR_MOVE_ACTION)
        if self.plan_kind != DETOUR_MOVE_PLAN_KIND:
            raise ValueError(EMPTY_DETOUR_MOVE_PLAN)
        _required_checkpoint_identity_dict(self.source_checkpoint_identity)
        _required_evidence_snapshot_summary_dict(self.evidence_snapshot_summary)
        if not self.selected_timing_evidence:
            raise ValueError(EMPTY_DETOUR_MOVE_PLAN)
        if not self.moved_cells or not self.target_placements:
            raise ValueError(EMPTY_DETOUR_MOVE_PLAN)
        if len(self.moved_cells) > self.normalized_params.max_moved_cells:
            raise ValueError(DETOUR_MOVE_PLAN_OVER_CAP)
        if len(self.impacted_nets) > self.normalized_params.max_impacted_nets:
            raise ValueError(DETOUR_MOVE_PLAN_OVER_CAP)
        repair_nets = _repair_scope_nets(self.repair_scope)
        if len(repair_nets) > self.normalized_params.max_route_repair_nets:
            raise ValueError(DETOUR_MOVE_PLAN_OVER_CAP)
        if not set(repair_nets).issubset(set(self.impacted_nets)):
            raise ValueError(DETOUR_MOVE_PLAN_OVER_CAP)
        if not _is_finite_number(self.planner_score):
            raise ValueError(EMPTY_DETOUR_MOVE_PLAN)

    def scope_data(self) -> dict[str, Any]:
        return {
            "plan_kind": self.plan_kind,
            "action_id": self.action_id,
            "normalized_action_params": self.normalized_params.to_action_params(),
            "source_checkpoint_identity": dict(self.source_checkpoint_identity),
            "moved_cells": [dict(item) for item in self.moved_cells],
            "target_placements": [dict(item) for item in self.target_placements],
            "impacted_nets": list(self.impacted_nets),
            "repair_scope": dict(self.repair_scope),
        }

    def plan_data(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "plan_kind": self.plan_kind,
            "action_id": self.action_id,
            "preset_ref": self.preset_ref,
            "normalized_action_params": self.normalized_params.to_action_params(),
            "selected_planner_caps": self.normalized_params.selected_planner_caps(),
            "source_checkpoint_identity": dict(self.source_checkpoint_identity),
            "evidence_snapshot_summary": dict(self.evidence_snapshot_summary),
            "selected_timing_evidence": dict(self.selected_timing_evidence),
            "moved_cells": [dict(item) for item in self.moved_cells],
            "target_placements": [dict(item) for item in self.target_placements],
            "target_legality_evidence": dict(self.target_legality_evidence),
            "fence_evidence": dict(self.fence_evidence),
            "impacted_nets": list(self.impacted_nets),
            "repair_scope": dict(self.repair_scope),
            "route_preservation_claims": dict(self.route_preservation_claims),
            "planner_score": self.planner_score,
            "planner_score_components": dict(self.planner_score_components),
            "rejected_counts_by_reason": dict(self.rejected_counts_by_reason),
            "rejected_candidate_summaries": [
                dict(item) for item in self.rejected_candidate_summaries
            ],
            "placement_bucket_summary": dict(self.placement_bucket_summary),
        }

    def scope_digest(self) -> str:
        return detour_move_scope_payload_digest(self.scope_data())

    def plan_digest(self) -> str:
        return detour_move_plan_payload_digest(self.plan_data())

    def to_worker_plan(self) -> dict[str, Any]:
        return {
            **self.plan_data(),
            "scope_digest": self.scope_digest(),
            "plan_digest": self.plan_digest(),
        }


@dataclass(frozen=True)
class DetourMoveApplyResponse:
    status: str
    candidate_dcp_path: Path | None
    source_checkpoint_identity: Mapping[str, Any] | None
    candidate_checkpoint_identity: Mapping[str, Any] | None
    movement_plan: Mapping[str, Any] | None
    changed_objects: Mapping[str, Any] | None
    repair_scope: Mapping[str, Any] | None
    movement_proof: Mapping[str, Any] | None
    plan_digest: str | None
    scope_digest: str | None
    rejection_reason: str | None = None
    schema_version: int = DETOUR_MOVE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.status not in {"ok", "error"}:
            raise ValueError("detour_move_apply_status_invalid")
        if self.status == "error":
            if not self.rejection_reason:
                raise ValueError("detour_move_apply_rejection_reason_required")
            return
        required = (
            self.candidate_dcp_path,
            self.source_checkpoint_identity,
            self.candidate_checkpoint_identity,
            self.movement_plan,
            self.changed_objects,
            self.repair_scope,
            self.movement_proof,
            self.plan_digest,
            self.scope_digest,
        )
        if any(value is None for value in required):
            raise ValueError("detour_move_apply_ok_response_incomplete")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "status": self.status,
            "candidate_dcp_path": (
                None if self.candidate_dcp_path is None else str(self.candidate_dcp_path)
            ),
            "source_checkpoint_identity": (
                None
                if self.source_checkpoint_identity is None
                else dict(self.source_checkpoint_identity)
            ),
            "candidate_checkpoint_identity": (
                None
                if self.candidate_checkpoint_identity is None
                else dict(self.candidate_checkpoint_identity)
            ),
            "movement_plan": (
                None if self.movement_plan is None else dict(self.movement_plan)
            ),
            "changed_objects": (
                None if self.changed_objects is None else dict(self.changed_objects)
            ),
            "repair_scope": None if self.repair_scope is None else dict(self.repair_scope),
            "movement_proof": (
                None if self.movement_proof is None else dict(self.movement_proof)
            ),
            "plan_digest": self.plan_digest,
            "scope_digest": self.scope_digest,
            "rejection_reason": self.rejection_reason,
        }


@dataclass(frozen=True)
class DetourLocalMoveExecutionResult:
    candidate_dcp_path: Path
    action_params: Mapping[str, Any]
    mutated: bool
    failure_reason_code: str | None = None
    movement_plan: Mapping[str, Any] | None = None
    movement_proof: Mapping[str, Any] | None = None
    movement_proof_artifact_path: Path | None = None
    rw_result: Mapping[str, Any] | None = None
    vivado_repair: Mapping[str, Any] | None = None
    equivalence_mode: EquivalenceMode = EquivalenceMode.EXACT_LOGICAL_HASH
    fast_gate_evidence: object | None = None

    @property
    def scratch_checkpoint_path(self) -> Path:
        return self.candidate_dcp_path

    def __post_init__(self) -> None:
        if self.equivalence_mode != EquivalenceMode.EXACT_LOGICAL_HASH:
            raise ValueError("detour movement must use exact logical hash")
        if self.mutated and self.failure_reason_code is not None:
            raise ValueError("Mutated detour result cannot carry a failure reason")
        if not self.mutated and not self.failure_reason_code:
            raise ValueError("Failed detour result requires a failure reason")
        if self.mutated and self.movement_proof is None:
            raise ValueError("Mutated detour result requires movement proof")

    @classmethod
    def failed(
        cls,
        *,
        candidate_dcp_path: str | Path,
        action_params: Mapping[str, Any],
        failure_reason_code: str,
        movement_plan: Mapping[str, Any] | None = None,
        movement_proof: Mapping[str, Any] | None = None,
        movement_proof_artifact_path: str | Path | None = None,
        rw_result: Mapping[str, Any] | None = None,
        vivado_repair: Mapping[str, Any] | None = None,
    ) -> DetourLocalMoveExecutionResult:
        return cls(
            candidate_dcp_path=Path(candidate_dcp_path),
            action_params=dict(action_params),
            mutated=False,
            failure_reason_code=failure_reason_code,
            movement_plan=dict(movement_plan) if isinstance(movement_plan, Mapping) else None,
            movement_proof=(
                dict(movement_proof) if isinstance(movement_proof, Mapping) else None
            ),
            movement_proof_artifact_path=(
                Path(movement_proof_artifact_path)
                if movement_proof_artifact_path is not None
                else None
            ),
            rw_result=dict(rw_result) if isinstance(rw_result, Mapping) else None,
            vivado_repair=(
                dict(vivado_repair) if isinstance(vivado_repair, Mapping) else None
            ),
        )

    @classmethod
    def mutated_scratch(
        cls,
        *,
        candidate_dcp_path: str | Path,
        action_params: Mapping[str, Any],
        movement_plan: Mapping[str, Any],
        movement_proof: Mapping[str, Any],
        movement_proof_artifact_path: str | Path,
        rw_result: Mapping[str, Any],
        vivado_repair: Mapping[str, Any],
    ) -> DetourLocalMoveExecutionResult:
        return cls(
            candidate_dcp_path=Path(candidate_dcp_path),
            action_params=dict(action_params),
            mutated=True,
            movement_plan=dict(movement_plan),
            movement_proof=dict(movement_proof),
            movement_proof_artifact_path=Path(movement_proof_artifact_path),
            rw_result=dict(rw_result),
            vivado_repair=dict(vivado_repair),
        )


class DetourLocalMoveCleanupError(RuntimeError):
    def __init__(self, *, failure_reason_code: str, cleanup_errors: Sequence[str]) -> None:
        self.failure_reason_code = failure_reason_code
        self.cleanup_errors = tuple(cleanup_errors)
        super().__init__(
            f"{DETOUR_MOVE_CLEANUP_FAILED}: {failure_reason_code}: "
            + "; ".join(self.cleanup_errors)
        )


@dataclass(frozen=True)
class DetourMoveProof:
    candidate_id: str
    iteration: int
    action_id: str
    preset_ref: str | None
    action_params: Mapping[str, Any]
    selected_planner_caps: Mapping[str, Any]
    source_checkpoint_identity: Mapping[str, Any]
    candidate_checkpoint_identity: Mapping[str, Any]
    plan_digest: str
    scope_digest: str
    movement_type: str
    reason_tags: tuple[str, ...]
    selected_actual_values: Mapping[str, Any]
    planner_evidence: Mapping[str, Any]
    moved_cell_proof: tuple[Mapping[str, Any], ...]
    target_legality_evidence: Mapping[str, Any]
    fence_evidence: Mapping[str, Any]
    logical_immutability_proof: Mapping[str, Any]
    changed_objects: Mapping[str, Any]
    vivado_repair_scope: Mapping[str, Any]
    proof_stages: Mapping[str, Any]
    final_signoff_authority: Mapping[str, Any]
    proof_kind: str = DETOUR_PHYSICAL_MOVE_PROOF_KIND
    schema_version: int = DETOUR_MOVE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.action_id not in DETOUR_MOVE_ACTION_IDS:
            raise ValueError(UNSUPPORTED_DETOUR_MOVE_ACTION)
        if self.proof_kind != DETOUR_PHYSICAL_MOVE_PROOF_KIND:
            raise ValueError(INVALID_MOVEMENT_PROOF)
        _required_checkpoint_identity_dict(self.source_checkpoint_identity)
        _required_checkpoint_identity_dict(self.candidate_checkpoint_identity)
        if not self.plan_digest.startswith("detour-move-plan-sha256:"):
            raise ValueError(INVALID_MOVEMENT_PROOF)
        if not self.scope_digest.startswith("detour-move-scope-sha256:"):
            raise ValueError(INVALID_MOVEMENT_PROOF)
        if not self.reason_tags or not self.moved_cell_proof:
            raise ValueError(INVALID_MOVEMENT_PROOF)

    def to_dict(self) -> dict[str, Any]:
        payload = {
            "schema_version": self.schema_version,
            "proof_kind": self.proof_kind,
            "candidate_id": self.candidate_id,
            "iteration": self.iteration,
            "action_id": self.action_id,
            "preset_ref": self.preset_ref,
            "action_params": dict(self.action_params),
            "selected_planner_caps": dict(self.selected_planner_caps),
            "source_checkpoint_identity": dict(self.source_checkpoint_identity),
            "candidate_checkpoint_identity": dict(self.candidate_checkpoint_identity),
            "plan_digest": self.plan_digest,
            "scope_digest": self.scope_digest,
            "movement_type": self.movement_type,
            "reason_tags": list(self.reason_tags),
            "selected_actual_values": dict(self.selected_actual_values),
            "planner_evidence": dict(self.planner_evidence),
            "moved_cell_proof": [dict(item) for item in self.moved_cell_proof],
            "target_legality_evidence": dict(self.target_legality_evidence),
            "fence_evidence": dict(self.fence_evidence),
            "logical_immutability_proof": dict(self.logical_immutability_proof),
            "changed_objects": dict(self.changed_objects),
            "vivado_repair_scope": dict(self.vivado_repair_scope),
            "proof_stages": dict(self.proof_stages),
            "final_signoff_authority": dict(self.final_signoff_authority),
        }
        payload["proof_digest"] = movement_proof_digest(payload)
        return payload


class DetourLocalMoveRecipe:
    name = DETOUR_LOCAL_MOVE_RECIPE_NAME
    version = DETOUR_LOCAL_MOVE_RECIPE_VERSION
    equivalence_mode = EquivalenceMode.EXACT_LOGICAL_HASH

    def execute_direct(
        self,
        request: RecipeExecutionRequest,
        *,
        movement_proof_store: object | None = None,
    ) -> DetourLocalMoveExecutionResult:
        try:
            normalized = normalize_detour_move_params(
                action_id=request.action_id,
                params=request.action_params,
            )
            source_identity = _required_checkpoint_identity_dict(
                request.source_checkpoint_identity
            )
        except ValueError as exc:
            return DetourLocalMoveExecutionResult.failed(
                candidate_dcp_path=request.scratch_checkpoint_path,
                action_params=detour_move_attempt_action_params(
                    action_id=request.action_id,
                    params=request.action_params,
                ),
                failure_reason_code=str(exc),
            )

        action_params = normalized.to_action_params()
        if request.rw_worker is None:
            return DetourLocalMoveExecutionResult.failed(
                candidate_dcp_path=request.scratch_checkpoint_path,
                action_params=action_params,
                failure_reason_code=RW_DETOUR_MOVE_PLANNING_FAILED,
            )

        try:
            plan_response = request.rw_worker.detour_move_plan(
                action_id=request.action_id,
                action_params=action_params,
                source_checkpoint_identity=source_identity,
                contest_critical_paths=tuple(
                    path
                    for path in request.critical_paths
                    if isinstance(path, ContestCriticalPath)
                ),
                feature_snapshot=_snapshot_to_dict(request.snapshot),
            )
        except Exception:
            return DetourLocalMoveExecutionResult.failed(
                candidate_dcp_path=request.scratch_checkpoint_path,
                action_params=action_params,
                failure_reason_code=RW_DETOUR_MOVE_PLANNING_FAILED,
            )

        plan_result = _worker_result(plan_response)
        if plan_result.get("status") != "ok":
            return DetourLocalMoveExecutionResult.failed(
                candidate_dcp_path=request.scratch_checkpoint_path,
                action_params=action_params,
                failure_reason_code=_rw_rejection_reason(
                    plan_result,
                    default=RW_DETOUR_MOVE_PLANNING_FAILED,
                ),
                rw_result=plan_result,
            )
        plan = plan_result.get("movement_plan")
        if not isinstance(plan, Mapping):
            return DetourLocalMoveExecutionResult.failed(
                candidate_dcp_path=request.scratch_checkpoint_path,
                action_params=action_params,
                failure_reason_code=RW_DETOUR_MOVE_PLANNING_FAILED,
                rw_result=plan_result,
            )
        return self.execute_planned(
            request,
            movement_plan=plan,
            movement_proof_store=movement_proof_store,
            cleanup_on_failure=True,
        )

    def execute_planned(
        self,
        request: RecipeExecutionRequest,
        *,
        movement_plan: Mapping[str, Any],
        movement_proof_store: object | None = None,
        cleanup_on_failure: bool = True,
    ) -> DetourLocalMoveExecutionResult:
        try:
            normalized = normalize_detour_move_params(
                action_id=request.action_id,
                params=request.action_params,
            )
            source_identity = _required_checkpoint_identity_dict(
                request.source_checkpoint_identity
            )
        except ValueError as exc:
            return DetourLocalMoveExecutionResult.failed(
                candidate_dcp_path=request.scratch_checkpoint_path,
                action_params=detour_move_attempt_action_params(
                    action_id=request.action_id,
                    params=request.action_params,
                ),
                failure_reason_code=str(exc),
            )

        action_params = normalized.to_action_params()
        if request.rw_worker is None:
            return DetourLocalMoveExecutionResult.failed(
                candidate_dcp_path=request.scratch_checkpoint_path,
                action_params=action_params,
                failure_reason_code=RW_DETOUR_MOVE_APPLY_FAILED,
                movement_plan=movement_plan,
            )
        plan = dict(movement_plan)
        try:
            apply_response = request.rw_worker.detour_move_apply(
                candidate_dcp_path=request.scratch_checkpoint_path,
                action_id=request.action_id,
                action_params=action_params,
                source_checkpoint_identity=source_identity,
                plan_digest=str(plan.get("plan_digest") or ""),
                movement_plan=plan,
                candidate_id=request.candidate_id,
                iteration=request.iteration,
                preset_ref=request.catalog_entry.preset_ref,
            )
        except RwWorkerClientError as exc:
            failure_reason = _rw_apply_client_error_reason(exc)
            if cleanup_on_failure:
                _restore_direct_harness_engines(
                    request=request,
                    source_checkpoint_identity=source_identity,
                    failure_reason_code=failure_reason,
                    restore_rw=True,
                    restore_vivado=False,
                )
            return DetourLocalMoveExecutionResult.failed(
                candidate_dcp_path=request.scratch_checkpoint_path,
                action_params=action_params,
                failure_reason_code=failure_reason,
                movement_plan=plan,
                rw_result={
                    "status": "error",
                    "rejection_reason": failure_reason,
                    "client_error": str(exc),
                },
            )
        except Exception:
            if cleanup_on_failure:
                _restore_direct_harness_engines(
                    request=request,
                    source_checkpoint_identity=source_identity,
                    failure_reason_code=RW_DETOUR_MOVE_APPLY_FAILED,
                    restore_rw=True,
                    restore_vivado=False,
                )
            return DetourLocalMoveExecutionResult.failed(
                candidate_dcp_path=request.scratch_checkpoint_path,
                action_params=action_params,
                failure_reason_code=RW_DETOUR_MOVE_APPLY_FAILED,
                movement_plan=plan,
            )

        apply_result = _worker_result(apply_response)
        if apply_result.get("status") != "ok":
            return _restore_and_fail_after_rw_apply(
                request=request,
                source_checkpoint_identity=source_identity,
                candidate_dcp_path=request.scratch_checkpoint_path,
                action_params=action_params,
                failure_reason_code=_rw_rejection_reason(
                    apply_result,
                    default=RW_DETOUR_MOVE_APPLY_FAILED,
                ),
                movement_plan=plan,
                rw_result=apply_result,
                restore_vivado=False,
                cleanup_on_failure=cleanup_on_failure,
            )
        try:
            validate_detour_move_apply_response(
                apply_result,
                expected_candidate_path=request.scratch_checkpoint_path,
            )
        except RwWorkerClientError as exc:
            return _restore_and_fail_after_rw_apply(
                request=request,
                source_checkpoint_identity=source_identity,
                candidate_dcp_path=request.scratch_checkpoint_path,
                action_params=action_params,
                failure_reason_code=_rw_apply_client_error_reason(exc),
                movement_plan=plan,
                rw_result=apply_result,
                restore_vivado=False,
                cleanup_on_failure=cleanup_on_failure,
            )

        repair_scope = apply_result.get("repair_scope")
        if not isinstance(repair_scope, Mapping):
            return _restore_and_fail_after_rw_apply(
                request=request,
                source_checkpoint_identity=source_identity,
                candidate_dcp_path=request.scratch_checkpoint_path,
                action_params=action_params,
                failure_reason_code=VIVADO_REPAIR_FAILED,
                movement_plan=plan,
                rw_result=apply_result,
                restore_vivado=False,
                cleanup_on_failure=cleanup_on_failure,
            )
        repair_mode = str(repair_scope.get("mode") or normalized.repair_mode)
        repair_nets = tuple(str(value) for value in repair_scope.get("net_names", ()))
        repair_pins = tuple(str(value) for value in repair_scope.get("pin_names", ()))
        if repair_mode != REPAIR_MODE_TARGETED_NETS_DELAY or repair_pins or not repair_nets:
            return _restore_and_fail_after_rw_apply(
                request=request,
                source_checkpoint_identity=source_identity,
                candidate_dcp_path=request.scratch_checkpoint_path,
                action_params=action_params,
                failure_reason_code=VIVADO_REPAIR_FAILED,
                movement_plan=plan,
                rw_result=apply_result,
                restore_vivado=False,
                cleanup_on_failure=cleanup_on_failure,
            )

        candidate_path = Path(str(apply_result["candidate_dcp_path"]))
        try:
            request.vivado_session.open_checkpoint(candidate_path)
        except Exception:
            return _restore_and_fail_after_rw_apply(
                request=request,
                source_checkpoint_identity=source_identity,
                candidate_dcp_path=candidate_path,
                action_params=action_params,
                failure_reason_code=VIVADO_CANDIDATE_OPEN_FAILED,
                movement_plan=plan,
                rw_result=apply_result,
                restore_vivado=True,
                cleanup_on_failure=cleanup_on_failure,
            )
        try:
            request.vivado_session.run_route_repair(
                repair_mode=repair_mode,
                net_names=repair_nets,
                pin_names=repair_pins,
                timeout_sec=normalized.timeout_sec,
            )
        except Exception:
            proof: dict[str, Any] | None = None
            proof_path: Path | None = None
            proof_error: Exception | None = None
            try:
                proof, proof_path = _write_finalized_movement_proof(
                    worker_proof=apply_result.get("movement_proof"),
                    request=request,
                    action_params=action_params,
                    source_checkpoint_identity=source_identity,
                    candidate_path=candidate_path,
                    repair_scope=repair_scope,
                    plan=plan,
                    changed_objects=apply_result.get("changed_objects"),
                    movement_proof_store=movement_proof_store,
                    physical_repair_status="failed",
                    physical_repair_reason=VIVADO_REPAIR_FAILED,
                )
            except Exception as exc:
                proof_error = exc
            failure = _restore_and_fail_after_rw_apply(
                request=request,
                source_checkpoint_identity=source_identity,
                candidate_dcp_path=candidate_path,
                action_params=action_params,
                failure_reason_code=(
                    MOVEMENT_PROOF_WRITE_FAILED
                    if proof_error is not None
                    else VIVADO_REPAIR_FAILED
                ),
                movement_plan=plan,
                rw_result=apply_result,
                restore_vivado=True,
                cleanup_on_failure=cleanup_on_failure,
            )
            vivado_repair = _vivado_repair_evidence(
                repair_mode=repair_mode,
                net_names=repair_nets,
                status="failed",
                failure_reason_code=VIVADO_REPAIR_FAILED,
            )
            if proof_error is not None:
                vivado_repair["movement_proof_write_error"] = str(proof_error)
            return DetourLocalMoveExecutionResult.failed(
                candidate_dcp_path=failure.candidate_dcp_path,
                action_params=failure.action_params,
                failure_reason_code=failure.failure_reason_code
                or VIVADO_REPAIR_FAILED,
                movement_plan=plan,
                movement_proof=proof,
                movement_proof_artifact_path=proof_path,
                rw_result=apply_result,
                vivado_repair=vivado_repair,
            )
        try:
            request.vivado_session.save_checkpoint(candidate_path)
        except Exception:
            return _restore_and_fail_after_rw_apply(
                request=request,
                source_checkpoint_identity=source_identity,
                candidate_dcp_path=candidate_path,
                action_params=action_params,
                failure_reason_code=VIVADO_SAVE_FAILED,
                movement_plan=plan,
                rw_result=apply_result,
                restore_vivado=True,
                cleanup_on_failure=cleanup_on_failure,
            )

        try:
            proof, proof_path = _write_finalized_movement_proof(
                worker_proof=apply_result.get("movement_proof"),
                request=request,
                action_params=action_params,
                source_checkpoint_identity=source_identity,
                candidate_path=candidate_path,
                repair_scope=repair_scope,
                plan=plan,
                changed_objects=apply_result.get("changed_objects"),
                movement_proof_store=movement_proof_store,
                physical_repair_status="passed",
            )
        except Exception:
            return _restore_and_fail_after_rw_apply(
                request=request,
                source_checkpoint_identity=source_identity,
                candidate_dcp_path=candidate_path,
                action_params=action_params,
                failure_reason_code=MOVEMENT_PROOF_WRITE_FAILED,
                movement_plan=plan,
                rw_result=apply_result,
                restore_vivado=True,
                cleanup_on_failure=cleanup_on_failure,
            )

        return DetourLocalMoveExecutionResult.mutated_scratch(
            candidate_dcp_path=candidate_path,
            action_params=action_params,
            movement_plan=plan,
            movement_proof=proof,
            movement_proof_artifact_path=proof_path,
            rw_result=apply_result,
            vivado_repair=_vivado_repair_evidence(
                repair_mode=repair_mode,
                net_names=repair_nets,
                status="passed",
            ),
        )


def normalize_detour_move_params(
    *,
    action_id: str,
    params: Mapping[str, Any],
) -> DetourMoveNormalizedParams:
    if action_id not in DETOUR_MOVE_ACTION_IDS:
        raise ValueError(UNSUPPORTED_DETOUR_MOVE_ACTION)
    allowed_fields = {
        "max_candidate_cells",
        "max_moved_cells",
        "max_candidate_sites_per_cell",
        "search_radius_tiles",
        "same_clock_region_required",
        "only_use_empty_sites",
        "allow_occupied_site_free_bel",
        "max_impacted_nets",
        "max_route_repair_nets",
        "min_detour_ratio",
        "min_predicted_route_span_reduction",
        "max_boundary_route_cost",
        "fence_mode",
        "fence_margin_tiles",
        "avoid_hard_block_columns",
        "repair_mode",
        "timeout_sec",
        "preserve_unaffected_route_claims",
    }
    if set(params) - allowed_fields:
        raise ValueError(UNSUPPORTED_DETOUR_MOVE_PARAM)

    requested_caps: dict[str, int | float] = {
        field: _positive_int(params.get(field), INVALID_DETOUR_MOVE_LIMIT)
        for field in _INT_CAP_FIELDS
    }
    requested_caps["fence_margin_tiles"] = _nonnegative_int(
        params.get("fence_margin_tiles"),
        INVALID_DETOUR_MOVE_LIMIT,
    )
    requested_caps["max_boundary_route_cost"] = _finite_nonnegative_number(
        params.get("max_boundary_route_cost"),
        INVALID_DETOUR_MOVE_LIMIT,
    )
    hard_caps = DETOUR_MOVE_HARD_CAPS_BY_ACTION[action_id]
    normalized_caps: dict[str, int | float] = {
        field: min(requested_caps[field], getattr(hard_caps, field))
        for field in _CAP_FIELDS
    }
    normalized_caps["max_moved_cells"] = min(
        int(normalized_caps["max_moved_cells"]),
        int(normalized_caps["max_candidate_cells"]),
    )
    normalized_caps["max_route_repair_nets"] = min(
        int(normalized_caps["max_route_repair_nets"]),
        int(normalized_caps["max_impacted_nets"]),
    )

    allow_occupied_site_free_bel = _required_bool(
        params.get("allow_occupied_site_free_bel"),
        UNSUPPORTED_DETOUR_MOVE_PARAM,
    )
    if allow_occupied_site_free_bel:
        raise ValueError(OCCUPIED_SITE_MOVE_BLOCKED)
    repair_mode = str(params.get("repair_mode") or "")
    if repair_mode not in SUPPORTED_REPAIR_MODES:
        raise ValueError(INVALID_DETOUR_MOVE_REPAIR_MODE)
    fence_mode = str(params.get("fence_mode") or "")
    if fence_mode not in SUPPORTED_FENCE_MODES:
        raise ValueError(INVALID_DETOUR_MOVE_FENCE_MODE)
    if action_id == MOVE_DETOUR_GUIDED and fence_mode != FENCE_MODE_NONE:
        raise ValueError(INVALID_DETOUR_MOVE_FENCE_MODE)

    return DetourMoveNormalizedParams(
        same_clock_region_required=_required_bool(
            params.get("same_clock_region_required"),
            UNSUPPORTED_DETOUR_MOVE_PARAM,
        ),
        only_use_empty_sites=_required_bool(
            params.get("only_use_empty_sites"),
            UNSUPPORTED_DETOUR_MOVE_PARAM,
        ),
        allow_occupied_site_free_bel=allow_occupied_site_free_bel,
        min_detour_ratio=_finite_positive_number(
            params.get("min_detour_ratio"),
            INVALID_DETOUR_MOVE_LIMIT,
        ),
        min_predicted_route_span_reduction=_finite_nonnegative_number(
            params.get("min_predicted_route_span_reduction"),
            INVALID_DETOUR_MOVE_LIMIT,
        ),
        fence_mode=fence_mode,
        avoid_hard_block_columns=_required_bool(
            params.get("avoid_hard_block_columns"),
            UNSUPPORTED_DETOUR_MOVE_PARAM,
        ),
        repair_mode=repair_mode,
        preserve_unaffected_route_claims=_required_bool(
            params.get("preserve_unaffected_route_claims"),
            UNSUPPORTED_DETOUR_MOVE_PARAM,
        ),
        action_id=action_id,
        requested_caps=requested_caps,
        max_candidate_cells=int(normalized_caps["max_candidate_cells"]),
        max_moved_cells=int(normalized_caps["max_moved_cells"]),
        max_candidate_sites_per_cell=int(normalized_caps["max_candidate_sites_per_cell"]),
        search_radius_tiles=int(normalized_caps["search_radius_tiles"]),
        max_impacted_nets=int(normalized_caps["max_impacted_nets"]),
        max_route_repair_nets=int(normalized_caps["max_route_repair_nets"]),
        max_boundary_route_cost=float(normalized_caps["max_boundary_route_cost"]),
        fence_margin_tiles=int(normalized_caps["fence_margin_tiles"]),
        timeout_sec=int(normalized_caps["timeout_sec"]),
    )


def detour_move_attempt_action_params(
    *,
    action_id: str,
    params: Mapping[str, Any],
) -> dict[str, Any]:
    try:
        return normalize_detour_move_params(
            action_id=action_id,
            params=params,
        ).to_action_params()
    except ValueError:
        return dict(params)


def is_detour_move_action(action_id: str) -> bool:
    return action_id in DETOUR_MOVE_ACTION_IDS


def detour_move_scope_digest(plan: DetourMovePlan | Mapping[str, Any]) -> str:
    if isinstance(plan, DetourMovePlan):
        return plan.scope_digest()
    return detour_move_scope_payload_digest(dict(plan))


def detour_move_scope_payload_digest(scope_payload: Mapping[str, Any]) -> str:
    return _stable_digest("detour-move-scope-sha256", scope_payload)


def detour_move_plan_digest(plan: DetourMovePlan) -> str:
    return plan.plan_digest()


def detour_move_plan_payload_digest(plan_payload: Mapping[str, Any]) -> str:
    semantic_payload = {
        str(key): value
        for key, value in dict(plan_payload).items()
        if key not in {"plan_digest", "scope_digest"}
    }
    return _stable_digest("detour-move-plan-sha256", semantic_payload)


def movement_proof_digest(proof_payload: Mapping[str, Any]) -> str:
    semantic_payload = {
        str(key): value
        for key, value in dict(proof_payload).items()
        if key != "proof_digest"
    }
    return _stable_digest("detour-move-proof-sha256", semantic_payload)


def movement_proof_to_dict(proof: DetourMoveProof | Mapping[str, Any]) -> dict[str, Any]:
    if isinstance(proof, DetourMoveProof):
        payload = proof.to_dict()
    else:
        payload = dict(proof)
    return _json_ready(payload)


def validate_movement_proof_schema(proof: DetourMoveProof | Mapping[str, Any]) -> None:
    payload = movement_proof_to_dict(proof)
    if payload.get("proof_digest") != movement_proof_digest(payload):
        raise ValueError("Movement proof digest mismatch")
    changed = payload.get("changed_objects")
    logical = payload.get("logical_immutability_proof")
    if isinstance(changed, Mapping):
        if changed.get("logical_cells") or changed.get("logical_nets"):
            raise ValueError("Movement proof cannot claim changed logical objects")
    if isinstance(logical, Mapping):
        if logical.get("status") not in {"claimed", "proven"}:
            raise ValueError("Movement proof logical immutability status is invalid")
        for field in (
            "same_logical_cells",
            "same_logical_nets",
            "same_logical_connectivity",
        ):
            if logical.get(field) is not True:
                raise ValueError(
                    f"Movement proof logical immutability field {field} must be true"
                )
    schema = read_json(repo_root() / "schemas" / "movement_proof.schema.json")
    Draft202012Validator(schema).validate(payload)


def _restore_and_fail_after_rw_apply(
    *,
    request: RecipeExecutionRequest,
    source_checkpoint_identity: Mapping[str, Any],
    candidate_dcp_path: str | Path,
    action_params: Mapping[str, Any],
    failure_reason_code: str,
    movement_plan: Mapping[str, Any],
    rw_result: Mapping[str, Any],
    restore_vivado: bool,
    cleanup_on_failure: bool = True,
) -> DetourLocalMoveExecutionResult:
    if cleanup_on_failure:
        _restore_direct_harness_engines(
            request=request,
            source_checkpoint_identity=source_checkpoint_identity,
            failure_reason_code=failure_reason_code,
            restore_rw=True,
            restore_vivado=restore_vivado,
        )
    return DetourLocalMoveExecutionResult.failed(
        candidate_dcp_path=candidate_dcp_path,
        action_params=action_params,
        failure_reason_code=failure_reason_code,
        movement_plan=movement_plan,
        rw_result=rw_result,
    )


def _restore_direct_harness_engines(
    *,
    request: RecipeExecutionRequest,
    source_checkpoint_identity: Mapping[str, Any],
    failure_reason_code: str,
    restore_rw: bool,
    restore_vivado: bool,
) -> None:
    source_checkpoint_path = Path(str(source_checkpoint_identity["path"]))
    cleanup_errors: list[str] = []
    if restore_rw:
        try:
            reload_response = request.rw_worker.reload_from(source_checkpoint_path)
            _validate_cleanup_reload_identity(
                reload_response,
                expected_identity=source_checkpoint_identity,
            )
        except Exception as exc:
            cleanup_errors.append(f"rw_worker.reload_from failed: {exc}")
    if restore_vivado:
        try:
            request.vivado_session.open_checkpoint(source_checkpoint_path)
            _validate_cleanup_source_file_identity(
                source_checkpoint_path,
                expected_identity=source_checkpoint_identity,
            )
        except Exception as exc:
            cleanup_errors.append(f"vivado_session.open_checkpoint failed: {exc}")
    if cleanup_errors:
        raise DetourLocalMoveCleanupError(
            failure_reason_code=failure_reason_code,
            cleanup_errors=cleanup_errors,
        )


def _validate_cleanup_reload_identity(
    response: object,
    *,
    expected_identity: Mapping[str, Any],
) -> None:
    result = _worker_result(response)
    path_value = result.get("path") or result.get("current_path")
    byte_count = result.get("byte_count")
    sha256 = result.get("sha256")
    if path_value is None or byte_count is None or sha256 is None:
        raise DetourLocalMoveCleanupError(
            failure_reason_code=RW_DETOUR_MOVE_APPLY_FAILED,
            cleanup_errors=[
                "rw_worker.reload_from did not return path/current_path, "
                "byte_count, and sha256 identity proof"
            ],
        )
    if isinstance(byte_count, bool) or not isinstance(byte_count, int):
        raise DetourLocalMoveCleanupError(
            failure_reason_code=RW_DETOUR_MOVE_APPLY_FAILED,
            cleanup_errors=["rw_worker.reload_from returned malformed byte_count"],
        )
    if byte_count != int(expected_identity["byte_count"]):
        raise DetourLocalMoveCleanupError(
            failure_reason_code=RW_DETOUR_MOVE_APPLY_FAILED,
            cleanup_errors=["rw_worker.reload_from returned byte_count mismatch"],
        )
    if str(sha256).lower() != str(expected_identity["sha256"]).lower():
        raise DetourLocalMoveCleanupError(
            failure_reason_code=RW_DETOUR_MOVE_APPLY_FAILED,
            cleanup_errors=["rw_worker.reload_from returned sha256 mismatch"],
        )
    if Path(str(path_value)).resolve() != Path(str(expected_identity["path"])).resolve():
        raise DetourLocalMoveCleanupError(
            failure_reason_code=RW_DETOUR_MOVE_APPLY_FAILED,
            cleanup_errors=["rw_worker.reload_from returned path/current_path mismatch"],
        )


def _validate_cleanup_source_file_identity(
    source_checkpoint_path: Path,
    *,
    expected_identity: Mapping[str, Any],
) -> None:
    fingerprint = fingerprint_checkpoint(source_checkpoint_path)
    if (
        fingerprint.path.resolve() != Path(str(expected_identity["path"])).resolve()
        or fingerprint.byte_count != int(expected_identity["byte_count"])
        or fingerprint.sha256.lower() != str(expected_identity["sha256"]).lower()
    ):
        raise DetourLocalMoveCleanupError(
            failure_reason_code=RW_DETOUR_MOVE_APPLY_FAILED,
            cleanup_errors=["source checkpoint identity changed before cleanup reload completed"],
        )


def _write_finalized_movement_proof(
    *,
    worker_proof: object,
    request: RecipeExecutionRequest,
    action_params: Mapping[str, Any],
    source_checkpoint_identity: Mapping[str, Any],
    candidate_path: Path,
    repair_scope: Mapping[str, Any],
    plan: Mapping[str, Any],
    changed_objects: object,
    movement_proof_store: object | None,
    physical_repair_status: str,
    physical_repair_reason: str | None = None,
) -> tuple[dict[str, Any], Path]:
    if not isinstance(worker_proof, Mapping):
        raise ValueError("movement proof payload is required")
    payload = json.loads(json.dumps(_json_ready(dict(worker_proof))))
    payload["candidate_id"] = request.candidate_id
    payload["iteration"] = request.iteration
    payload["action_id"] = request.action_id
    payload["preset_ref"] = request.catalog_entry.preset_ref or request.action_id
    payload["action_params"] = dict(action_params)
    payload["selected_planner_caps"] = dict(
        payload.get("selected_planner_caps")
        if isinstance(payload.get("selected_planner_caps"), Mapping)
        else action_params
    )
    payload["source_checkpoint_identity"] = dict(source_checkpoint_identity)
    payload["candidate_checkpoint_identity"] = fingerprint_checkpoint(candidate_path).to_dict()
    payload["plan_digest"] = str(plan.get("plan_digest") or payload.get("plan_digest") or "")
    payload["scope_digest"] = str(plan.get("scope_digest") or payload.get("scope_digest") or "")
    if isinstance(changed_objects, Mapping):
        payload["changed_objects"] = dict(changed_objects)
    payload["vivado_repair_scope"] = {
        "mode": str(repair_scope.get("mode") or REPAIR_MODE_TARGETED_NETS_DELAY),
        "net_names": [
            str(value)
            for value in repair_scope.get("net_names", ())
            if isinstance(value, str) and value
        ],
        "cell_names": [
            str(value)
            for value in repair_scope.get("cell_names", ())
            if isinstance(value, str) and value
        ],
        "pin_names": [],
    }
    proof_stages = dict(payload.get("proof_stages") or {})
    physical_repair = dict(proof_stages.get("physical_repair") or {})
    physical_repair["stage"] = "physical_repair"
    physical_repair["status"] = physical_repair_status
    physical_repair["repair_mode"] = payload["vivado_repair_scope"]["mode"]
    physical_repair["net_names"] = list(payload["vivado_repair_scope"]["net_names"])
    physical_repair["pin_names"] = []
    if physical_repair_reason is not None:
        physical_repair["failure_reason_code"] = physical_repair_reason
    proof_stages["physical_repair"] = physical_repair
    payload["proof_stages"] = proof_stages
    payload["final_signoff_authority"] = {
        "authority": "vivado_promotion_gate_contest_fmax_route_hold_pulse_equivalence",
        "equivalence_mode": "EXACT_LOGICAL_HASH",
    }
    payload["proof_digest"] = movement_proof_digest(payload)
    validate_movement_proof_schema(payload)
    writer = (
        movement_proof_store
        or getattr(request, "movement_proof_store", None)
        or getattr(request, "candidate_store", None)
        or getattr(request, "artifact_store", None)
    )
    if writer is None or not hasattr(writer, "write_movement_proof"):
        raise ValueError("movement proof writer is required")
    path = writer.write_movement_proof(payload)
    return payload, path


def _vivado_repair_evidence(
    *,
    repair_mode: str,
    net_names: tuple[str, ...],
    status: str,
    failure_reason_code: str | None = None,
) -> dict[str, Any]:
    evidence: dict[str, Any] = {
        "command_family": "route_design",
        "repair_mode": repair_mode,
        "net_names": list(net_names),
        "pin_names": [],
        "options": ["-nets", "-delay"],
        "route_clean_validation": "immediate_report_route_status",
        "status": status,
    }
    if failure_reason_code is not None:
        evidence["failure_reason_code"] = failure_reason_code
    return evidence


def _rw_apply_client_error_reason(exc: RwWorkerClientError) -> str:
    message = str(exc).lower()
    candidate_identity_terms = (
        "candidate_dcp_path",
        "candidate_checkpoint_identity",
        "candidate checkpoint",
    )
    if any(term in message for term in candidate_identity_terms):
        return CANDIDATE_CHECKPOINT_IDENTITY_MISMATCH
    return RW_DETOUR_MOVE_APPLY_RESPONSE_INVALID


def _worker_result(response: object) -> Mapping[str, Any]:
    if isinstance(response, Mapping):
        return response
    result = getattr(response, "result", None)
    return result if isinstance(result, Mapping) else {}


def _rw_rejection_reason(result: Mapping[str, Any], *, default: str) -> str:
    reason = result.get("rejection_reason") or result.get("failure_reason_code")
    return str(reason) if isinstance(reason, str) and reason else default


def _snapshot_to_dict(snapshot: object | None) -> dict[str, Any] | None:
    if snapshot is None:
        return None
    if hasattr(snapshot, "to_dict"):
        data = snapshot.to_dict()
    elif isinstance(snapshot, Mapping):
        data = snapshot
    else:
        return None
    return {str(key): _json_ready(value) for key, value in dict(data).items()}


def _repair_scope_nets(repair_scope: Mapping[str, Any]) -> tuple[str, ...]:
    values = repair_scope.get("net_names")
    if not isinstance(values, Sequence) or isinstance(values, (str, bytes)):
        return ()
    return tuple(str(value) for value in values if isinstance(value, str) and value)


def _required_checkpoint_identity_dict(identity: object) -> dict[str, Any]:
    if hasattr(identity, "to_dict"):
        identity = identity.to_dict()
    if not isinstance(identity, Mapping) or not identity:
        raise ValueError(SOURCE_CHECKPOINT_IDENTITY_REQUIRED)
    path = identity.get("path")
    byte_count = identity.get("byte_count")
    sha256 = identity.get("sha256")
    if (
        not isinstance(path, str)
        or not path
        or not isinstance(byte_count, int)
        or isinstance(byte_count, bool)
        or byte_count < 0
        or not isinstance(sha256, str)
        or not sha256
    ):
        raise ValueError(SOURCE_CHECKPOINT_IDENTITY_REQUIRED)
    return {"path": path, "byte_count": byte_count, "sha256": sha256}


def _required_evidence_snapshot_summary_dict(evidence: object) -> dict[str, Any]:
    if not isinstance(evidence, Mapping) or not evidence:
        raise ValueError(EMPTY_DETOUR_MOVE_PLAN)
    if evidence.get("snapshot_contract") != "detour_move_evidence_snapshot_v2":
        raise ValueError(EMPTY_DETOUR_MOVE_PLAN)
    identity_status = evidence.get("snapshot_identity_status")
    if not isinstance(identity_status, str) or not identity_status:
        raise ValueError(EMPTY_DETOUR_MOVE_PLAN)
    for field in (
        "candidate_group_count",
        "max_detour_ratio",
        "detour_support_value",
    ):
        if not _is_finite_number(evidence.get(field)):
            raise ValueError(EMPTY_DETOUR_MOVE_PLAN)
    for field in (
        "detour_supported_by_branch_geometry",
        "congestion_overlap_present",
    ):
        if not isinstance(evidence.get(field), bool):
            raise ValueError(EMPTY_DETOUR_MOVE_PLAN)
    return dict(evidence)


def _positive_int(value: Any, reason_code: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ValueError(reason_code)
    return value


def _nonnegative_int(value: Any, reason_code: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ValueError(reason_code)
    return value


def _required_bool(value: Any, reason_code: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(reason_code)
    return value


def _finite_nonnegative_number(value: Any, reason_code: str) -> float:
    if not _is_finite_number(value):
        raise ValueError(reason_code)
    result = float(value)
    if result < 0.0:
        raise ValueError(reason_code)
    return result


def _finite_positive_number(value: Any, reason_code: str) -> float:
    result = _finite_nonnegative_number(value, reason_code)
    if result <= 0.0:
        raise ValueError(reason_code)
    return result


def _stable_digest(prefix: str, payload: Mapping[str, Any]) -> str:
    encoded = json.dumps(
        _json_ready(payload),
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return prefix + ":" + hashlib.sha256(encoded).hexdigest()


def _json_ready(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Mapping):
        return {str(key): _json_ready(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_json_ready(item) for item in value]
    if isinstance(value, list):
        return [_json_ready(item) for item in value]
    return value


def _is_finite_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )
