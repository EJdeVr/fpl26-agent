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
from fpl26_agent.types import ActionId
from fpl26_agent.utils.json_io import read_json


P7_MOVEMENT_SCHEMA_VERSION = 1
DETOUR_LOCAL_MOVE_RECIPE_NAME = "detour_local_move"
DETOUR_LOCAL_MOVE_RECIPE_VERSION = "p7-seam1-contracts"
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


P7_DETOUR_MOVE_HARD_CAPS_BY_ACTION = {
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
    feature_snapshot_evidence: Mapping[str, Any]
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
    schema_version: int = P7_MOVEMENT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.action_id not in DETOUR_MOVE_ACTION_IDS:
            raise ValueError(UNSUPPORTED_DETOUR_MOVE_ACTION)
        if self.plan_kind != DETOUR_MOVE_PLAN_KIND:
            raise ValueError(EMPTY_DETOUR_MOVE_PLAN)
        _required_checkpoint_identity_dict(self.source_checkpoint_identity)
        _required_feature_snapshot_evidence_dict(self.feature_snapshot_evidence)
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
            "feature_snapshot_evidence": dict(self.feature_snapshot_evidence),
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
    schema_version: int = P7_MOVEMENT_SCHEMA_VERSION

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
    schema_version: int = P7_MOVEMENT_SCHEMA_VERSION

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
    hard_caps = P7_DETOUR_MOVE_HARD_CAPS_BY_ACTION[action_id]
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


def _repair_scope_nets(repair_scope: Mapping[str, Any]) -> tuple[str, ...]:
    values = repair_scope.get("net_names")
    if not isinstance(values, Sequence) or isinstance(values, (str, bytes)):
        return ()
    return tuple(str(value) for value in values if isinstance(value, str) and value)


def _required_checkpoint_identity_dict(identity: object) -> dict[str, Any]:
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


def _required_feature_snapshot_evidence_dict(evidence: object) -> dict[str, Any]:
    if not isinstance(evidence, Mapping) or not evidence:
        raise ValueError(EMPTY_DETOUR_MOVE_PLAN)
    if evidence.get("snapshot_contract") != "p7_detour_feature_snapshot_v1":
        raise ValueError(EMPTY_DETOUR_MOVE_PLAN)
    identity_status = evidence.get("snapshot_identity_status")
    if not isinstance(identity_status, str) or not identity_status:
        raise ValueError(EMPTY_DETOUR_MOVE_PLAN)
    for field in (
        "max_detour_ratio",
        "route_fragility_score",
        "critical_region_clb_site_headroom",
        "feature_snapshot_detour_pressure_score",
    ):
        if not _is_finite_number(evidence.get(field)):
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
