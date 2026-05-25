from __future__ import annotations

import copy
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from fpl26_agent.metrics.contest_clock import ContestCriticalPath
from fpl26_agent.recipes.base import RecipeExecutionRequest
from fpl26_agent.sessions.rw_worker_client import (
    RwWorkerClientError,
    validate_clustered_replication_apply_response,
)
from fpl26_agent.types import ActionId
from fpl26_agent.validation.checkpoint_manager import fingerprint_checkpoint
from fpl26_agent.validation.recipe_certificates import (
    replication_certificate_digest,
    validate_replication_certificate_schema,
)


CLUSTERED_REPLICATION_RECIPE_NAME = "clustered_replication"
CLUSTERED_REPLICATION_RECIPE_VERSION = "p6-seam5-short-cone-region-clustering"
CLUSTERED_REPLICATION_PLANNER_ALGORITHM = "clustered_replication_v1"
CLUSTERED_REPLICATION_CERTIFICATE_KIND = "clustered_replication_v1"

REPLICATE_CLUSTERED_SMALL = ActionId.REPLICATE_CLUSTERED_SMALL.value
REPLICATE_CLUSTERED_MEDIUM = ActionId.REPLICATE_CLUSTERED_MEDIUM.value
CLUSTERED_REPLICATION_ACTION_IDS = {
    REPLICATE_CLUSTERED_SMALL,
    REPLICATE_CLUSTERED_MEDIUM,
}

FF_DRIVER_FANOUT_REPLICATION = "ff_driver_fanout_replication_v1"
LUT_CELL_REPLICATION = "lut_cell_replication_v1"
EQUIVALENT_DRIVER_REWIRE = "equivalent_driver_rewire_v1"
SHORT_CONE_REPLICATION = "short_cone_replication_v1"
SUPPORTED_REPLICATION_TYPES = (
    FF_DRIVER_FANOUT_REPLICATION,
    LUT_CELL_REPLICATION,
    EQUIVALENT_DRIVER_REWIRE,
    SHORT_CONE_REPLICATION,
)

CLUSTER_POLICY_TIMING_REGION_BALANCED = "timing_region_balanced_v1"
SUPPORTED_CLUSTER_POLICIES = {CLUSTER_POLICY_TIMING_REGION_BALANCED}
PLANNING_ROOT_GENERATION_POLICY_VIVADO_PATH_1_ONLY = "vivado_path_1_only_v1"
PLANNING_ROOT_GENERATION_POLICY_DIVERSE_NEAR_CRITICAL = "diverse_near_critical_v1"
SUPPORTED_PLANNING_ROOT_GENERATION_POLICIES = {
    PLANNING_ROOT_GENERATION_POLICY_VIVADO_PATH_1_ONLY,
    PLANNING_ROOT_GENERATION_POLICY_DIVERSE_NEAR_CRITICAL,
}
REPAIR_MODE_TARGETED_NETS_DELAY = "targeted_nets_delay"
SUPPORTED_REPAIR_MODES = {REPAIR_MODE_TARGETED_NETS_DELAY}
BENEFIT_GATE_MODE_HARD = "hard"
BENEFIT_GATE_MODE_TIMING_PRUNE_ONLY = "timing_prune_only"
BENEFIT_GATE_MODE_SCORE_ONLY = "score_only"
SUPPORTED_BENEFIT_GATE_MODES = {
    BENEFIT_GATE_MODE_HARD,
    BENEFIT_GATE_MODE_TIMING_PRUNE_ONLY,
    BENEFIT_GATE_MODE_SCORE_ONLY,
}
TIMING_ESTIMATE_PRUNING_MODE_STRONG_ONLY = "strong_only"
TIMING_ESTIMATE_PRUNING_MODE_BOUNDARY_HARD = "boundary_hard"
TIMING_ESTIMATE_PRUNING_MODE_SCORE_ONLY = "score_only"
SUPPORTED_TIMING_ESTIMATE_PRUNING_MODES = {
    TIMING_ESTIMATE_PRUNING_MODE_STRONG_ONLY,
    TIMING_ESTIMATE_PRUNING_MODE_BOUNDARY_HARD,
    TIMING_ESTIMATE_PRUNING_MODE_SCORE_ONLY,
}

UNSUPPORTED_REPLICATION_ACTION = "unsupported_replication_action"
UNSUPPORTED_REPLICATION_PARAM = "unsupported_replication_param"
UNSUPPORTED_REPLICATION_TYPE = "unsupported_replication_type"
INVALID_REPLICATION_LIMIT = "invalid_replication_limit"
INVALID_CLUSTER_POLICY = "invalid_replication_cluster_policy"
INVALID_REPLICATION_REPAIR_MODE = "invalid_replication_repair_mode"
SOURCE_CHECKPOINT_IDENTITY_REQUIRED = "source_checkpoint_identity_required"
EMPTY_REPLICATION_TIMING_EVIDENCE = "empty_replication_timing_evidence"
EMPTY_REPLICATION_PLAN = "empty_replication_plan"
PLAN_OVER_CAP = "replication_plan_over_cap"
RW_REPLICATION_PLANNING_FAILED = "rw_replication_planning_failed"
RW_REPLICATION_APPLY_FAILED = "rw_replication_apply_failed"
RW_REPLICATION_APPLY_RESPONSE_INVALID = "rw_replication_apply_response_invalid"
CANDIDATE_CHECKPOINT_IDENTITY_MISMATCH = "candidate_checkpoint_identity_mismatch"
VIVADO_CANDIDATE_OPEN_FAILED = "vivado_candidate_open_failed"
VIVADO_REPLICA_PLACEMENT_SYNC_FAILED = "vivado_replica_placement_sync_failed"
VIVADO_REPAIR_FAILED = "vivado_repair_failed"
VIVADO_SAVE_FAILED = "vivado_save_failed"
REPLICATION_CERTIFICATE_WRITE_FAILED = "replication_certificate_write_failed"
REPLICATION_CLEANUP_FAILED = "replication_cleanup_failed"

MAX_CANDIDATE_OBJECTS_CAPPED = "max_candidate_objects_capped"
MAX_PATHS_SCANNED_CAPPED = "max_paths_scanned_capped"
MAX_CANDIDATE_SINKS_CAPPED = "max_candidate_sinks_capped"
MAX_SINK_GROUPS_CAPPED = "max_sink_groups_capped"
MAX_REPLICAS_CAPPED = "max_replicas_capped"
MAX_CONE_CELLS_CAPPED = "max_cone_cells_capped"
MAX_CONE_DEPTH_CAPPED = "max_cone_depth_capped"
MAX_CHANGED_CELLS_CAPPED = "max_changed_cells_capped"
MAX_CHANGED_NETS_CAPPED = "max_changed_nets_capped"
PLACEMENT_SEARCH_RADIUS_CAPPED = "placement_search_radius_tiles_capped"
TIMEOUT_SEC_CAPPED = "timeout_sec_capped"
CLUSTERED_SANDBOX_WORKER_COUNT_CAPPED = "clustered_sandbox_worker_count_capped"
CLUSTERED_SANDBOX_GLOBAL_CANDIDATE_CAP_CAPPED = (
    "clustered_sandbox_global_candidate_cap_capped"
)
CLUSTERED_SANDBOX_PROBE_BUDGET_CAPPED = "clustered_sandbox_probe_budget_capped"


@dataclass(frozen=True)
class ClusteredReplicationHardCaps:
    max_candidate_objects: int
    max_paths_scanned: int
    max_candidate_sinks: int
    max_sink_groups: int
    max_replicas: int
    max_cone_cells: int
    max_cone_depth: int
    max_changed_cells: int
    max_changed_nets: int
    placement_search_radius_tiles: int
    timeout_sec: int
    clustered_sandbox_worker_count: int
    clustered_sandbox_global_candidate_cap: int
    clustered_sandbox_probe_budget: int


# Presets are the policy surface. These code constants are hard safety caps for
# early P6, documented and tested so accidentally broad YAML cannot expand the
# first replication planner into an implementation-wide rewrite.
P6_REPLICATION_HARD_CAPS_BY_ACTION = {
    REPLICATE_CLUSTERED_SMALL: ClusteredReplicationHardCaps(
        max_candidate_objects=24,
        max_paths_scanned=16,
        max_candidate_sinks=64,
        max_sink_groups=2,
        max_replicas=1,
        max_cone_cells=6,
        max_cone_depth=3,
        max_changed_cells=8,
        max_changed_nets=10,
        placement_search_radius_tiles=16,
        timeout_sec=240,
        clustered_sandbox_worker_count=8,
        clustered_sandbox_global_candidate_cap=5,
        clustered_sandbox_probe_budget=512,
    ),
    REPLICATE_CLUSTERED_MEDIUM: ClusteredReplicationHardCaps(
        max_candidate_objects=48,
        max_paths_scanned=64,
        max_candidate_sinks=160,
        max_sink_groups=33,
        max_replicas=32,
        max_cone_cells=16,
        max_cone_depth=5,
        max_changed_cells=32,
        max_changed_nets=40,
        placement_search_radius_tiles=40,
        timeout_sec=420,
        clustered_sandbox_worker_count=8,
        clustered_sandbox_global_candidate_cap=5,
        clustered_sandbox_probe_budget=1024,
    ),
}

_CAP_FIELDS = (
    "max_candidate_objects",
    "max_paths_scanned",
    "max_candidate_sinks",
    "max_sink_groups",
    "max_replicas",
    "max_cone_cells",
    "max_cone_depth",
    "max_changed_cells",
    "max_changed_nets",
    "placement_search_radius_tiles",
    "timeout_sec",
    "clustered_sandbox_worker_count",
    "clustered_sandbox_global_candidate_cap",
    "clustered_sandbox_probe_budget",
)
_CAP_REASON_BY_FIELD = {
    "max_candidate_objects": MAX_CANDIDATE_OBJECTS_CAPPED,
    "max_paths_scanned": MAX_PATHS_SCANNED_CAPPED,
    "max_candidate_sinks": MAX_CANDIDATE_SINKS_CAPPED,
    "max_sink_groups": MAX_SINK_GROUPS_CAPPED,
    "max_replicas": MAX_REPLICAS_CAPPED,
    "max_cone_cells": MAX_CONE_CELLS_CAPPED,
    "max_cone_depth": MAX_CONE_DEPTH_CAPPED,
    "max_changed_cells": MAX_CHANGED_CELLS_CAPPED,
    "max_changed_nets": MAX_CHANGED_NETS_CAPPED,
    "placement_search_radius_tiles": PLACEMENT_SEARCH_RADIUS_CAPPED,
    "timeout_sec": TIMEOUT_SEC_CAPPED,
    "clustered_sandbox_worker_count": CLUSTERED_SANDBOX_WORKER_COUNT_CAPPED,
    "clustered_sandbox_global_candidate_cap": (
        CLUSTERED_SANDBOX_GLOBAL_CANDIDATE_CAP_CAPPED
    ),
    "clustered_sandbox_probe_budget": CLUSTERED_SANDBOX_PROBE_BUDGET_CAPPED,
}

_TIMING_ESTIMATE_FIELDS = (
    "timing_estimate_enabled",
    "timing_estimate_use_for_pruning",
    "timing_estimate_strong_unfavorable_margin_ps",
    "timing_estimate_max_boundary_to_output_ratio",
    "timing_estimate_geometry_slack_ratio",
)
_CLUSTERED_SANDBOX_FIELDS = (
    "clustered_sandbox_enabled",
    "clustered_sandbox_worker_count",
    "clustered_sandbox_global_candidate_cap",
    "clustered_sandbox_probe_budget",
    "clustered_sandbox_close_relief_ratio",
    "clustered_sandbox_safer_destination_relief_ratio",
)
_SCORING_THRESHOLD_FIELDS = (
    "lut_min_moved_sink_fraction",
    "lut_min_moved_sinks_per_replica",
    "lut_boundary_benefit_gate_mode",
    "ff_green_fanout_threshold",
    "ff_model_eligible_min_fanout",
    "ff_large_fanout_benefit_gate_mode",
    "ff_placement_frontier_cap_per_partition",
    "short_cone_benefit_gate_mode",
    "short_cone_min_marginal_benefit_per_replica",
    "timing_estimate_pruning_mode",
    "load_relief_path_impact_enabled",
    "load_relief_min_route_span_reduction",
    "load_relief_min_fanout_drop",
    "load_relief_min_moved_branch_outlier_score",
    "load_relief_requires_timing_model",
    "short_cone_model_positive_cap_bump_enabled",
    "short_cone_model_positive_cap_bump_max_extra_replicas",
    "short_cone_model_positive_cap_bump_min_benefit_ps",
    "short_cone_model_positive_cap_bump_max_candidates",
)


@dataclass(frozen=True)
class ClusteredReplicationNormalizedParams:
    allowed_replication_types: tuple[str, ...]
    max_candidate_objects: int
    max_paths_scanned: int
    max_candidate_sinks: int
    max_sink_groups: int
    max_replicas: int
    max_cone_cells: int
    max_cone_depth: int
    max_changed_cells: int
    max_changed_nets: int
    placement_search_radius_tiles: int
    cluster_policy: str
    planning_root_generation_policy: str
    only_use_empty_sites: bool
    repair_mode: str
    timeout_sec: int
    timing_estimate_enabled: bool
    timing_estimate_use_for_pruning: bool
    timing_estimate_strong_unfavorable_margin_ps: float
    timing_estimate_max_boundary_to_output_ratio: float
    timing_estimate_geometry_slack_ratio: float
    clustered_sandbox_enabled: bool
    clustered_sandbox_worker_count: int
    clustered_sandbox_global_candidate_cap: int
    clustered_sandbox_probe_budget: int
    clustered_sandbox_close_relief_ratio: float
    clustered_sandbox_safer_destination_relief_ratio: float
    lut_min_moved_sink_fraction: float
    lut_min_moved_sinks_per_replica: int
    lut_boundary_benefit_gate_mode: str
    ff_green_fanout_threshold: int
    ff_model_eligible_min_fanout: int
    ff_large_fanout_benefit_gate_mode: str
    ff_placement_frontier_cap_per_partition: int
    short_cone_benefit_gate_mode: str
    short_cone_min_marginal_benefit_per_replica: float
    timing_estimate_pruning_mode: str
    load_relief_path_impact_enabled: bool
    load_relief_min_route_span_reduction: float
    load_relief_min_fanout_drop: int
    load_relief_min_moved_branch_outlier_score: float
    load_relief_requires_timing_model: bool
    short_cone_model_positive_cap_bump_enabled: bool
    short_cone_model_positive_cap_bump_max_extra_replicas: int
    short_cone_model_positive_cap_bump_min_benefit_ps: float
    short_cone_model_positive_cap_bump_max_candidates: int
    action_id: str
    requested_caps: Mapping[str, int]

    @property
    def cap_profile(self) -> str:
        if self.action_id == REPLICATE_CLUSTERED_SMALL:
            return "small"
        if self.action_id == REPLICATE_CLUSTERED_MEDIUM:
            return "medium"
        return "unknown"

    @property
    def planner_algorithm(self) -> str:
        return CLUSTERED_REPLICATION_PLANNER_ALGORITHM

    def selected_planner_caps(self) -> dict[str, Any]:
        return self.to_action_params()

    def to_action_params(self) -> dict[str, Any]:
        return {
            "allowed_replication_types": list(self.allowed_replication_types),
            "max_candidate_objects": self.max_candidate_objects,
            "max_paths_scanned": self.max_paths_scanned,
            "max_candidate_sinks": self.max_candidate_sinks,
            "max_sink_groups": self.max_sink_groups,
            "max_replicas": self.max_replicas,
            "max_cone_cells": self.max_cone_cells,
            "max_cone_depth": self.max_cone_depth,
            "max_changed_cells": self.max_changed_cells,
            "max_changed_nets": self.max_changed_nets,
            "placement_search_radius_tiles": self.placement_search_radius_tiles,
            "cluster_policy": self.cluster_policy,
            "planning_root_generation_policy": (
                self.planning_root_generation_policy
            ),
            "only_use_empty_sites": self.only_use_empty_sites,
            "repair_mode": self.repair_mode,
            "timeout_sec": self.timeout_sec,
            "timing_estimate_enabled": self.timing_estimate_enabled,
            "timing_estimate_use_for_pruning": self.timing_estimate_use_for_pruning,
            "timing_estimate_strong_unfavorable_margin_ps": (
                self.timing_estimate_strong_unfavorable_margin_ps
            ),
            "timing_estimate_max_boundary_to_output_ratio": (
                self.timing_estimate_max_boundary_to_output_ratio
            ),
            "timing_estimate_geometry_slack_ratio": (
                self.timing_estimate_geometry_slack_ratio
            ),
            "clustered_sandbox_enabled": self.clustered_sandbox_enabled,
            "clustered_sandbox_worker_count": self.clustered_sandbox_worker_count,
            "clustered_sandbox_global_candidate_cap": (
                self.clustered_sandbox_global_candidate_cap
            ),
            "clustered_sandbox_probe_budget": self.clustered_sandbox_probe_budget,
            "clustered_sandbox_close_relief_ratio": (
                self.clustered_sandbox_close_relief_ratio
            ),
            "clustered_sandbox_safer_destination_relief_ratio": (
                self.clustered_sandbox_safer_destination_relief_ratio
            ),
            "lut_min_moved_sink_fraction": self.lut_min_moved_sink_fraction,
            "lut_min_moved_sinks_per_replica": self.lut_min_moved_sinks_per_replica,
            "lut_boundary_benefit_gate_mode": self.lut_boundary_benefit_gate_mode,
            "ff_green_fanout_threshold": self.ff_green_fanout_threshold,
            "ff_model_eligible_min_fanout": self.ff_model_eligible_min_fanout,
            "ff_large_fanout_benefit_gate_mode": (
                self.ff_large_fanout_benefit_gate_mode
            ),
            "ff_placement_frontier_cap_per_partition": (
                self.ff_placement_frontier_cap_per_partition
            ),
            "short_cone_benefit_gate_mode": self.short_cone_benefit_gate_mode,
            "short_cone_min_marginal_benefit_per_replica": (
                self.short_cone_min_marginal_benefit_per_replica
            ),
            "timing_estimate_pruning_mode": self.timing_estimate_pruning_mode,
            "load_relief_path_impact_enabled": self.load_relief_path_impact_enabled,
            "load_relief_min_route_span_reduction": (
                self.load_relief_min_route_span_reduction
            ),
            "load_relief_min_fanout_drop": self.load_relief_min_fanout_drop,
            "load_relief_min_moved_branch_outlier_score": (
                self.load_relief_min_moved_branch_outlier_score
            ),
            "load_relief_requires_timing_model": self.load_relief_requires_timing_model,
            "short_cone_model_positive_cap_bump_enabled": (
                self.short_cone_model_positive_cap_bump_enabled
            ),
            "short_cone_model_positive_cap_bump_max_extra_replicas": (
                self.short_cone_model_positive_cap_bump_max_extra_replicas
            ),
            "short_cone_model_positive_cap_bump_min_benefit_ps": (
                self.short_cone_model_positive_cap_bump_min_benefit_ps
            ),
            "short_cone_model_positive_cap_bump_max_candidates": (
                self.short_cone_model_positive_cap_bump_max_candidates
            ),
        }

    def cap_reason_tags(self) -> tuple[str, ...]:
        tags: list[str] = []
        for field in _CAP_FIELDS:
            requested = self.requested_caps.get(field)
            if requested is not None and requested != getattr(self, field):
                tags.append(_CAP_REASON_BY_FIELD[field])
        return tuple(tags)


@dataclass(frozen=True)
class ClusteredReplicationPlan:
    action_id: str
    preset_ref: str | None
    normalized_params: ClusteredReplicationNormalizedParams
    source_checkpoint_identity: Mapping[str, Any]
    selected_object: Mapping[str, Any]
    replication_type: str
    sink_clusters: tuple[Mapping[str, Any], ...]
    selected_replica_count: int
    placement_targets: tuple[Mapping[str, Any], ...]
    partition_evidence: Mapping[str, Any]
    reason_tags: tuple[str, ...]
    worker_method: str = CLUSTERED_REPLICATION_PLANNER_ALGORITHM

    def __post_init__(self) -> None:
        if self.action_id not in CLUSTERED_REPLICATION_ACTION_IDS:
            raise ValueError(UNSUPPORTED_REPLICATION_ACTION)
        if self.replication_type not in SUPPORTED_REPLICATION_TYPES:
            raise ValueError(UNSUPPORTED_REPLICATION_TYPE)
        if not self.source_checkpoint_identity:
            raise ValueError(SOURCE_CHECKPOINT_IDENTITY_REQUIRED)
        if not self.selected_object or not self.sink_clusters or not self.reason_tags:
            raise ValueError(EMPTY_REPLICATION_PLAN)
        if not self.partition_evidence:
            raise ValueError(EMPTY_REPLICATION_PLAN)
        if (
            not isinstance(self.selected_replica_count, int)
            or isinstance(self.selected_replica_count, bool)
            or self.selected_replica_count < 0
        ):
            raise ValueError(PLAN_OVER_CAP)
        if (
            self.replication_type != EQUIVALENT_DRIVER_REWIRE
            and self.selected_replica_count <= 0
        ):
            raise ValueError(PLAN_OVER_CAP)
        if (
            self.replication_type == EQUIVALENT_DRIVER_REWIRE
            and self.selected_replica_count != 0
        ):
            raise ValueError(PLAN_OVER_CAP)
        if self.replication_type == SHORT_CONE_REPLICATION:
            if self.selected_object.get("source_object_kind") != "short_cone":
                raise ValueError(EMPTY_REPLICATION_PLAN)
            if not self.selected_object.get("cone_root"):
                raise ValueError(EMPTY_REPLICATION_PLAN)
            for field_name in ("cone_cell_count", "cone_depth"):
                field_value = self.selected_object.get(field_name)
                if (
                    not isinstance(field_value, int)
                    or isinstance(field_value, bool)
                    or field_value <= 0
                ):
                    raise ValueError(EMPTY_REPLICATION_PLAN)
            if self.selected_object["cone_cell_count"] > self.normalized_params.max_cone_cells:
                raise ValueError(PLAN_OVER_CAP)
            if self.selected_object["cone_depth"] > self.normalized_params.max_cone_depth:
                raise ValueError(PLAN_OVER_CAP)
            cone_cells = self.selected_object.get("cone_cells")
            for target in self.placement_targets:
                if not isinstance(target, Mapping):
                    raise ValueError(EMPTY_REPLICATION_PLAN)
                for field_name in (
                    "replica_id",
                    "cone_copy_id",
                    "cone_cell_id",
                    "source_cell",
                    "site",
                    "bel",
                ):
                    field_value = target.get(field_name)
                    if not isinstance(field_value, str) or not field_value:
                        raise ValueError(EMPTY_REPLICATION_PLAN)
            expected_replica_ids = {
                f"replica_{index}" for index in range(self.selected_replica_count)
            }
            for target in self.placement_targets:
                replica_id = target.get("replica_id")
                cone_copy_id = target.get("cone_copy_id")
                if replica_id not in expected_replica_ids or cone_copy_id != replica_id:
                    raise ValueError(EMPTY_REPLICATION_PLAN)
            if isinstance(cone_cells, list) and cone_cells:
                cone_cell_names = {cell for cell in cone_cells if isinstance(cell, str) and cell}
                target_counts: dict[str, int] = {}
                target_pairs: set[tuple[str, str]] = set()
                for target in self.placement_targets:
                    if not isinstance(target, Mapping):
                        continue
                    source_cell = target.get("source_cell")
                    if isinstance(source_cell, str) and source_cell:
                        target_counts[source_cell] = target_counts.get(source_cell, 0) + 1
                        replica_id = target.get("replica_id")
                        if isinstance(replica_id, str) and replica_id:
                            target_pairs.add((replica_id, source_cell))
                if cone_cell_names != set(cone_cells) or any(
                    target_counts.get(cone_cell, 0) < self.selected_replica_count
                    for cone_cell in cone_cell_names
                ):
                    raise ValueError(EMPTY_REPLICATION_PLAN)
                if any(
                    (replica_id, cone_cell) not in target_pairs
                    for replica_id in expected_replica_ids
                    for cone_cell in cone_cell_names
                ):
                    raise ValueError(EMPTY_REPLICATION_PLAN)
        if self.selected_replica_count > self.normalized_params.max_replicas:
            raise ValueError(PLAN_OVER_CAP)
        if len(self.sink_clusters) > self.normalized_params.max_sink_groups:
            raise ValueError(PLAN_OVER_CAP)
        required_placement_targets = (
            self.selected_replica_count * self.selected_object["cone_cell_count"]
            if self.replication_type == SHORT_CONE_REPLICATION
            else self.selected_replica_count
        )
        if len(self.placement_targets) < required_placement_targets:
            raise ValueError(EMPTY_REPLICATION_PLAN)

    @property
    def selected_sink_group_count(self) -> int:
        return len(self.sink_clusters)

    def plan_data(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "recipe": CLUSTERED_REPLICATION_RECIPE_NAME,
            "recipe_version": CLUSTERED_REPLICATION_RECIPE_VERSION,
            "planner_algorithm": self.normalized_params.planner_algorithm,
            "certificate_kind": CLUSTERED_REPLICATION_CERTIFICATE_KIND,
            "action_id": self.action_id,
            "preset_ref": self.preset_ref,
            "cap_profile": self.normalized_params.cap_profile,
            "normalized_action_params": self.normalized_params.to_action_params(),
            "selected_planner_caps": self.normalized_params.selected_planner_caps(),
            "source_checkpoint_identity": dict(self.source_checkpoint_identity),
            "selected_object": dict(self.selected_object),
            "replication_type": self.replication_type,
            "sink_clusters": [dict(item) for item in self.sink_clusters],
            "selected_replica_count": self.selected_replica_count,
            "selected_sink_group_count": self.selected_sink_group_count,
            "placement_targets": [dict(item) for item in self.placement_targets],
            "partition_evidence": dict(self.partition_evidence),
            "reason_tags": list(self.reason_tags),
            "worker_method": self.worker_method,
        }

    def plan_digest(self) -> str:
        return _stable_digest("replication-plan-sha256", self.plan_data())

    def scope_data(self) -> dict[str, Any]:
        return {
            "recipe": CLUSTERED_REPLICATION_RECIPE_NAME,
            "recipe_version": CLUSTERED_REPLICATION_RECIPE_VERSION,
            "action_id": self.action_id,
            "preset_ref": self.preset_ref,
            "replication_type": self.replication_type,
            "selected_object": dict(self.selected_object),
            "sink_clusters": [dict(item) for item in self.sink_clusters],
            "selected_replica_count": self.selected_replica_count,
            "selected_sink_group_count": self.selected_sink_group_count,
            "placement_targets": [dict(item) for item in self.placement_targets],
            "partition_evidence": dict(self.partition_evidence),
            "source_checkpoint_identity": dict(self.source_checkpoint_identity),
            "selected_planner_caps": self.normalized_params.selected_planner_caps(),
            "cluster_policy": self.normalized_params.cluster_policy,
            "reason_tags": list(self.reason_tags),
        }

    def scope_digest(self) -> str:
        return _stable_digest("replication-scope-sha256", self.scope_data())

    def to_worker_plan(self) -> dict[str, Any]:
        return {
            **self.plan_data(),
            "plan_digest": self.plan_digest(),
            "scope_digest": self.scope_digest(),
        }


def normalize_clustered_replication_params(
    *,
    action_id: str,
    params: Mapping[str, Any],
) -> ClusteredReplicationNormalizedParams:
    if action_id not in CLUSTERED_REPLICATION_ACTION_IDS:
        raise ValueError(UNSUPPORTED_REPLICATION_ACTION)
    allowed_fields = {
        "allowed_replication_types",
        "max_candidate_objects",
        "max_paths_scanned",
        "max_candidate_sinks",
        "max_sink_groups",
        "max_replicas",
        "max_cone_cells",
        "max_cone_depth",
        "max_changed_cells",
        "max_changed_nets",
        "placement_search_radius_tiles",
        "cluster_policy",
        "planning_root_generation_policy",
        "only_use_empty_sites",
        "repair_mode",
        "timeout_sec",
        *_TIMING_ESTIMATE_FIELDS,
        *_CLUSTERED_SANDBOX_FIELDS,
        *_SCORING_THRESHOLD_FIELDS,
    }
    if set(params) - allowed_fields:
        raise ValueError(UNSUPPORTED_REPLICATION_PARAM)
    allowed_types = _normalize_replication_types(params.get("allowed_replication_types"))
    requested_caps = {
        field: _positive_int(params.get(field), INVALID_REPLICATION_LIMIT)
        for field in _CAP_FIELDS
    }
    hard_caps = P6_REPLICATION_HARD_CAPS_BY_ACTION[action_id]
    normalized_caps = {
        field: min(requested_caps[field], int(getattr(hard_caps, field)))
        for field in _CAP_FIELDS
    }
    if normalized_caps["max_sink_groups"] < 2:
        raise ValueError(INVALID_REPLICATION_LIMIT)
    # Replica count is not an independent medium/small magic number.  It is a
    # topology capacity derived from the number of sink groups and from the
    # broad changed-object budget: a controlled FF clone consumes at least one
    # new cell and one new Q net, and certificates must keep every group exact.
    replica_group_cap = normalized_caps["max_sink_groups"] - 1
    replica_topology_cap = min(
        replica_group_cap,
        normalized_caps["max_changed_cells"],
        max(1, normalized_caps["max_changed_nets"] - 1),
    )
    normalized_caps["max_replicas"] = min(
        normalized_caps["max_replicas"],
        replica_topology_cap,
    )
    cluster_policy = str(params.get("cluster_policy") or "")
    if cluster_policy not in SUPPORTED_CLUSTER_POLICIES:
        raise ValueError(INVALID_CLUSTER_POLICY)
    planning_root_generation_policy = _required_choice(
        params.get("planning_root_generation_policy"),
        SUPPORTED_PLANNING_ROOT_GENERATION_POLICIES,
        UNSUPPORTED_REPLICATION_PARAM,
    )
    only_use_empty_sites = params.get("only_use_empty_sites")
    if not isinstance(only_use_empty_sites, bool):
        raise ValueError(UNSUPPORTED_REPLICATION_PARAM)
    repair_mode = str(params.get("repair_mode") or "")
    if repair_mode not in SUPPORTED_REPAIR_MODES:
        raise ValueError(INVALID_REPLICATION_REPAIR_MODE)
    timing_estimate_enabled = _required_bool(
        params.get("timing_estimate_enabled"),
        UNSUPPORTED_REPLICATION_PARAM,
    )
    timing_estimate_use_for_pruning = _required_bool(
        params.get("timing_estimate_use_for_pruning"),
        UNSUPPORTED_REPLICATION_PARAM,
    )
    timing_estimate_strong_unfavorable_margin_ps = _finite_nonnegative_number(
        params.get("timing_estimate_strong_unfavorable_margin_ps"),
        INVALID_REPLICATION_LIMIT,
    )
    timing_estimate_max_boundary_to_output_ratio = _finite_positive_number(
        params.get("timing_estimate_max_boundary_to_output_ratio"),
        INVALID_REPLICATION_LIMIT,
    )
    timing_estimate_geometry_slack_ratio = _finite_nonnegative_number(
        params.get("timing_estimate_geometry_slack_ratio"),
        INVALID_REPLICATION_LIMIT,
    )
    clustered_sandbox_enabled = _required_bool(
        params.get("clustered_sandbox_enabled"),
        UNSUPPORTED_REPLICATION_PARAM,
    )
    clustered_sandbox_close_relief_ratio = _finite_ratio(
        params.get("clustered_sandbox_close_relief_ratio"),
        INVALID_REPLICATION_LIMIT,
    )
    clustered_sandbox_safer_destination_relief_ratio = _finite_ratio(
        params.get("clustered_sandbox_safer_destination_relief_ratio"),
        INVALID_REPLICATION_LIMIT,
    )
    if (
        clustered_sandbox_safer_destination_relief_ratio
        > clustered_sandbox_close_relief_ratio
    ):
        raise ValueError(INVALID_REPLICATION_LIMIT)
    lut_min_moved_sink_fraction = _finite_nonnegative_number(
        params.get("lut_min_moved_sink_fraction"),
        INVALID_REPLICATION_LIMIT,
    )
    lut_min_moved_sinks_per_replica = _positive_int(
        params.get("lut_min_moved_sinks_per_replica"),
        INVALID_REPLICATION_LIMIT,
    )
    lut_boundary_benefit_gate_mode = _required_choice(
        params.get("lut_boundary_benefit_gate_mode"),
        SUPPORTED_BENEFIT_GATE_MODES,
        UNSUPPORTED_REPLICATION_PARAM,
    )
    ff_green_fanout_threshold = _positive_int(
        params.get("ff_green_fanout_threshold"),
        INVALID_REPLICATION_LIMIT,
    )
    ff_model_eligible_min_fanout = _positive_int(
        params.get("ff_model_eligible_min_fanout"),
        INVALID_REPLICATION_LIMIT,
    )
    if ff_model_eligible_min_fanout > ff_green_fanout_threshold:
        raise ValueError(INVALID_REPLICATION_LIMIT)
    ff_large_fanout_benefit_gate_mode = _required_choice(
        params.get("ff_large_fanout_benefit_gate_mode"),
        SUPPORTED_BENEFIT_GATE_MODES,
        UNSUPPORTED_REPLICATION_PARAM,
    )
    ff_placement_frontier_cap_per_partition = _positive_int(
        params.get("ff_placement_frontier_cap_per_partition"),
        INVALID_REPLICATION_LIMIT,
    )
    short_cone_benefit_gate_mode = _required_choice(
        params.get("short_cone_benefit_gate_mode"),
        SUPPORTED_BENEFIT_GATE_MODES,
        UNSUPPORTED_REPLICATION_PARAM,
    )
    short_cone_min_marginal_benefit_per_replica = _finite_nonnegative_number(
        params.get("short_cone_min_marginal_benefit_per_replica"),
        INVALID_REPLICATION_LIMIT,
    )
    timing_estimate_pruning_mode = _required_choice(
        params.get("timing_estimate_pruning_mode"),
        SUPPORTED_TIMING_ESTIMATE_PRUNING_MODES,
        UNSUPPORTED_REPLICATION_PARAM,
    )
    load_relief_path_impact_enabled = _required_bool(
        params.get("load_relief_path_impact_enabled"),
        UNSUPPORTED_REPLICATION_PARAM,
    )
    load_relief_min_route_span_reduction = _finite_nonnegative_number(
        params.get("load_relief_min_route_span_reduction"),
        INVALID_REPLICATION_LIMIT,
    )
    load_relief_min_fanout_drop = _positive_int(
        params.get("load_relief_min_fanout_drop"),
        INVALID_REPLICATION_LIMIT,
    )
    load_relief_min_moved_branch_outlier_score = _finite_nonnegative_number(
        params.get("load_relief_min_moved_branch_outlier_score"),
        INVALID_REPLICATION_LIMIT,
    )
    load_relief_requires_timing_model = _required_bool(
        params.get("load_relief_requires_timing_model"),
        UNSUPPORTED_REPLICATION_PARAM,
    )
    short_cone_model_positive_cap_bump_enabled = _required_bool(
        params.get("short_cone_model_positive_cap_bump_enabled"),
        UNSUPPORTED_REPLICATION_PARAM,
    )
    short_cone_model_positive_cap_bump_max_extra_replicas = _positive_int(
        params.get("short_cone_model_positive_cap_bump_max_extra_replicas"),
        INVALID_REPLICATION_LIMIT,
    )
    short_cone_model_positive_cap_bump_min_benefit_ps = _finite_nonnegative_number(
        params.get("short_cone_model_positive_cap_bump_min_benefit_ps"),
        INVALID_REPLICATION_LIMIT,
    )
    short_cone_model_positive_cap_bump_max_candidates = _positive_int(
        params.get("short_cone_model_positive_cap_bump_max_candidates"),
        INVALID_REPLICATION_LIMIT,
    )
    return ClusteredReplicationNormalizedParams(
        allowed_replication_types=allowed_types,
        cluster_policy=cluster_policy,
        planning_root_generation_policy=planning_root_generation_policy,
        only_use_empty_sites=only_use_empty_sites,
        repair_mode=repair_mode,
        timing_estimate_enabled=timing_estimate_enabled,
        timing_estimate_use_for_pruning=timing_estimate_use_for_pruning,
        timing_estimate_strong_unfavorable_margin_ps=timing_estimate_strong_unfavorable_margin_ps,
        timing_estimate_max_boundary_to_output_ratio=timing_estimate_max_boundary_to_output_ratio,
        timing_estimate_geometry_slack_ratio=timing_estimate_geometry_slack_ratio,
        clustered_sandbox_enabled=clustered_sandbox_enabled,
        clustered_sandbox_close_relief_ratio=clustered_sandbox_close_relief_ratio,
        clustered_sandbox_safer_destination_relief_ratio=(
            clustered_sandbox_safer_destination_relief_ratio
        ),
        lut_min_moved_sink_fraction=lut_min_moved_sink_fraction,
        lut_min_moved_sinks_per_replica=lut_min_moved_sinks_per_replica,
        lut_boundary_benefit_gate_mode=lut_boundary_benefit_gate_mode,
        ff_green_fanout_threshold=ff_green_fanout_threshold,
        ff_model_eligible_min_fanout=ff_model_eligible_min_fanout,
        ff_large_fanout_benefit_gate_mode=ff_large_fanout_benefit_gate_mode,
        ff_placement_frontier_cap_per_partition=(
            ff_placement_frontier_cap_per_partition
        ),
        short_cone_benefit_gate_mode=short_cone_benefit_gate_mode,
        short_cone_min_marginal_benefit_per_replica=short_cone_min_marginal_benefit_per_replica,
        timing_estimate_pruning_mode=timing_estimate_pruning_mode,
        load_relief_path_impact_enabled=load_relief_path_impact_enabled,
        load_relief_min_route_span_reduction=load_relief_min_route_span_reduction,
        load_relief_min_fanout_drop=load_relief_min_fanout_drop,
        load_relief_min_moved_branch_outlier_score=(
            load_relief_min_moved_branch_outlier_score
        ),
        load_relief_requires_timing_model=load_relief_requires_timing_model,
        short_cone_model_positive_cap_bump_enabled=(
            short_cone_model_positive_cap_bump_enabled
        ),
        short_cone_model_positive_cap_bump_max_extra_replicas=(
            short_cone_model_positive_cap_bump_max_extra_replicas
        ),
        short_cone_model_positive_cap_bump_min_benefit_ps=(
            short_cone_model_positive_cap_bump_min_benefit_ps
        ),
        short_cone_model_positive_cap_bump_max_candidates=(
            short_cone_model_positive_cap_bump_max_candidates
        ),
        action_id=action_id,
        requested_caps=requested_caps,
        **normalized_caps,
    )


def clustered_replication_attempt_action_params(
    *,
    action_id: str,
    params: Mapping[str, Any],
) -> dict[str, Any]:
    try:
        return normalize_clustered_replication_params(
            action_id=action_id,
            params=params,
        ).to_action_params()
    except ValueError:
        return dict(params)


def build_clustered_replication_plan_request(
    *,
    action_id: str,
    params: Mapping[str, Any],
    preset_ref: str | None,
    critical_paths: Iterable[ContestCriticalPath],
    source_checkpoint_identity: object,
    snapshot: object | None = None,
) -> dict[str, Any]:
    normalized = normalize_clustered_replication_params(
        action_id=action_id,
        params=params,
    )
    source_identity = _required_checkpoint_identity_dict(source_checkpoint_identity)
    paths = tuple(
        path for path in critical_paths if isinstance(path, ContestCriticalPath)
    )
    if not paths:
        raise ValueError(EMPTY_REPLICATION_TIMING_EVIDENCE)
    selected_paths = _sort_paths(paths, limit=normalized.max_paths_scanned)
    return {
        "schema_version": 1,
        "recipe": CLUSTERED_REPLICATION_RECIPE_NAME,
        "recipe_version": CLUSTERED_REPLICATION_RECIPE_VERSION,
        "planner_algorithm": normalized.planner_algorithm,
        "certificate_kind": CLUSTERED_REPLICATION_CERTIFICATE_KIND,
        "action_id": action_id,
        "preset_ref": preset_ref,
        "cap_profile": normalized.cap_profile,
        "action_params": normalized.to_action_params(),
        "selected_planner_caps": normalized.selected_planner_caps(),
        "source_checkpoint_identity": source_identity,
        "contest_critical_paths": [path.to_dict() for path in selected_paths],
        "feature_snapshot": _snapshot_to_dict(snapshot),
        "reason_tags": [
            "fresh_contest_critical_paths",
            "rw_current_design_identity_required",
            *normalized.cap_reason_tags(),
        ],
    }


def clustered_replication_scope_digest(plan: ClusteredReplicationPlan) -> str:
    return plan.scope_digest()


def clustered_replication_plan_digest(plan: ClusteredReplicationPlan) -> str:
    return plan.plan_digest()


def clustered_replication_plan_payload_digest(plan_payload: Mapping[str, Any]) -> str:
    semantic_payload = {
        str(key): value
        for key, value in dict(plan_payload).items()
        if key not in {"plan_digest", "scope_digest"}
    }
    return _stable_digest("replication-plan-sha256", semantic_payload)


def is_clustered_replication_action(action_id: str) -> bool:
    return action_id in CLUSTERED_REPLICATION_ACTION_IDS


@dataclass(frozen=True)
class ClusteredReplicationExecutionResult:
    candidate_dcp_path: Path
    action_params: Mapping[str, Any]
    mutated: bool
    failure_reason_code: str | None = None
    replication_plan: Mapping[str, Any] | None = None
    replication_certificate: Mapping[str, Any] | None = None
    replication_certificate_artifact_path: Path | None = None
    rw_result: Mapping[str, Any] | None = None
    vivado_repair: Mapping[str, Any] | None = None

    def __post_init__(self) -> None:
        if self.mutated and self.failure_reason_code is not None:
            raise ValueError("Mutated replication result cannot carry a failure reason")
        if not self.mutated and not self.failure_reason_code:
            raise ValueError("Failed replication result requires a failure reason")
        if self.mutated and self.replication_certificate is None:
            raise ValueError("Mutated replication result requires a certificate payload")

    @classmethod
    def failed(
        cls,
        *,
        candidate_dcp_path: str | Path,
        action_params: Mapping[str, Any],
        failure_reason_code: str,
        replication_plan: Mapping[str, Any] | None = None,
        rw_result: Mapping[str, Any] | None = None,
    ) -> ClusteredReplicationExecutionResult:
        return cls(
            candidate_dcp_path=Path(candidate_dcp_path),
            action_params=dict(action_params),
            mutated=False,
            failure_reason_code=failure_reason_code,
            replication_plan=replication_plan,
            rw_result=rw_result,
        )

    @classmethod
    def mutated_scratch(
        cls,
        *,
        candidate_dcp_path: str | Path,
        action_params: Mapping[str, Any],
        replication_plan: Mapping[str, Any],
        replication_certificate: Mapping[str, Any],
        replication_certificate_artifact_path: str | Path,
        rw_result: Mapping[str, Any],
        vivado_repair: Mapping[str, Any],
    ) -> ClusteredReplicationExecutionResult:
        return cls(
            candidate_dcp_path=Path(candidate_dcp_path),
            action_params=dict(action_params),
            mutated=True,
            replication_plan=dict(replication_plan),
            replication_certificate=dict(replication_certificate),
            replication_certificate_artifact_path=Path(replication_certificate_artifact_path),
            rw_result=dict(rw_result),
            vivado_repair=dict(vivado_repair),
        )


class ClusteredReplicationCleanupError(RuntimeError):
    def __init__(self, *, failure_reason_code: str, cleanup_errors: Iterable[str]) -> None:
        self.failure_reason_code = failure_reason_code
        self.cleanup_errors = tuple(cleanup_errors)
        super().__init__(
            f"{REPLICATION_CLEANUP_FAILED}: {failure_reason_code}: "
            + "; ".join(self.cleanup_errors)
        )


class ClusteredReplicationRecipe:
    name = CLUSTERED_REPLICATION_RECIPE_NAME
    version = CLUSTERED_REPLICATION_RECIPE_VERSION

    def execute_direct(
        self,
        request: RecipeExecutionRequest,
        *,
        certificate_store: object | None = None,
    ) -> ClusteredReplicationExecutionResult:
        try:
            normalized = normalize_clustered_replication_params(
                action_id=request.action_id,
                params=request.action_params,
            )
            source_identity = _required_checkpoint_identity_dict(
                request.source_checkpoint_identity
            )
        except ValueError as exc:
            return ClusteredReplicationExecutionResult.failed(
                candidate_dcp_path=request.scratch_checkpoint_path,
                action_params=clustered_replication_attempt_action_params(
                    action_id=request.action_id,
                    params=request.action_params,
                ),
                failure_reason_code=str(exc),
            )

        action_params = normalized.to_action_params()
        if request.rw_worker is None:
            return ClusteredReplicationExecutionResult.failed(
                candidate_dcp_path=request.scratch_checkpoint_path,
                action_params=action_params,
                failure_reason_code=RW_REPLICATION_PLANNING_FAILED,
            )

        try:
            plan_response = request.rw_worker.plan_clustered_replication(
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
            return ClusteredReplicationExecutionResult.failed(
                candidate_dcp_path=request.scratch_checkpoint_path,
                action_params=action_params,
                failure_reason_code=RW_REPLICATION_PLANNING_FAILED,
            )

        plan_result = _worker_result(plan_response)
        if plan_result.get("status") != "ok":
            return ClusteredReplicationExecutionResult.failed(
                candidate_dcp_path=request.scratch_checkpoint_path,
                action_params=action_params,
                failure_reason_code=_rw_rejection_reason(
                    plan_result,
                    default=RW_REPLICATION_PLANNING_FAILED,
                ),
                rw_result=plan_result,
            )
        plan = plan_result.get("replication_plan")
        if not isinstance(plan, Mapping):
            return ClusteredReplicationExecutionResult.failed(
                candidate_dcp_path=request.scratch_checkpoint_path,
                action_params=action_params,
                failure_reason_code=RW_REPLICATION_PLANNING_FAILED,
                rw_result=plan_result,
            )

        return self.execute_planned(
            request,
            replication_plan=plan,
            certificate_store=certificate_store,
            cleanup_on_failure=True,
        )

    def execute_planned(
        self,
        request: RecipeExecutionRequest,
        *,
        replication_plan: Mapping[str, Any],
        certificate_store: object | None = None,
        cleanup_on_failure: bool = True,
    ) -> ClusteredReplicationExecutionResult:
        try:
            normalized = normalize_clustered_replication_params(
                action_id=request.action_id,
                params=request.action_params,
            )
            source_identity = _required_checkpoint_identity_dict(
                request.source_checkpoint_identity
            )
        except ValueError as exc:
            return ClusteredReplicationExecutionResult.failed(
                candidate_dcp_path=request.scratch_checkpoint_path,
                action_params=clustered_replication_attempt_action_params(
                    action_id=request.action_id,
                    params=request.action_params,
                ),
                failure_reason_code=str(exc),
            )

        action_params = normalized.to_action_params()
        if request.rw_worker is None:
            return ClusteredReplicationExecutionResult.failed(
                candidate_dcp_path=request.scratch_checkpoint_path,
                action_params=action_params,
                failure_reason_code=RW_REPLICATION_APPLY_FAILED,
                replication_plan=replication_plan,
            )
        plan = dict(replication_plan)

        try:
            apply_response = request.rw_worker.apply_clustered_replication(
                candidate_dcp_path=request.scratch_checkpoint_path,
                action_id=request.action_id,
                action_params=action_params,
                source_checkpoint_identity=source_identity,
                plan_digest=str(plan.get("plan_digest") or ""),
                replication_plan=plan,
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
            return ClusteredReplicationExecutionResult.failed(
                candidate_dcp_path=request.scratch_checkpoint_path,
                action_params=action_params,
                failure_reason_code=failure_reason,
                replication_plan=plan,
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
                    failure_reason_code=RW_REPLICATION_APPLY_FAILED,
                    restore_rw=True,
                    restore_vivado=False,
                )
            return ClusteredReplicationExecutionResult.failed(
                candidate_dcp_path=request.scratch_checkpoint_path,
                action_params=action_params,
                failure_reason_code=RW_REPLICATION_APPLY_FAILED,
                replication_plan=plan,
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
                    default=RW_REPLICATION_APPLY_FAILED,
                ),
                replication_plan=plan,
                rw_result=apply_result,
                restore_vivado=False,
                cleanup_on_failure=cleanup_on_failure,
            )
        try:
            validate_clustered_replication_apply_response(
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
                replication_plan=plan,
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
                replication_plan=plan,
                rw_result=apply_result,
                restore_vivado=False,
                cleanup_on_failure=cleanup_on_failure,
            )
        repair_mode = str(repair_scope.get("mode") or normalized.repair_mode)
        repair_nets = tuple(str(value) for value in repair_scope.get("net_names", ()))
        repair_pins = tuple(str(value) for value in repair_scope.get("pin_names", ()))
        if repair_pins or not repair_nets:
            return _restore_and_fail_after_rw_apply(
                request=request,
                source_checkpoint_identity=source_identity,
                candidate_dcp_path=request.scratch_checkpoint_path,
                action_params=action_params,
                failure_reason_code=VIVADO_REPAIR_FAILED,
                replication_plan=plan,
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
                replication_plan=plan,
                rw_result=apply_result,
                restore_vivado=True,
                cleanup_on_failure=cleanup_on_failure,
            )
        vivado_placement_sync = _sync_vivado_replica_placements(
            request.vivado_session,
            apply_result,
            timeout_sec=normalized.timeout_sec,
        )
        if vivado_placement_sync.get("status") == "error":
            return _restore_and_fail_after_rw_apply(
                request=request,
                source_checkpoint_identity=source_identity,
                candidate_dcp_path=candidate_path,
                action_params=action_params,
                failure_reason_code=VIVADO_REPLICA_PLACEMENT_SYNC_FAILED,
                replication_plan=plan,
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
            return _restore_and_fail_after_rw_apply(
                request=request,
                source_checkpoint_identity=source_identity,
                candidate_dcp_path=candidate_path,
                action_params=action_params,
                failure_reason_code=VIVADO_REPAIR_FAILED,
                replication_plan=plan,
                rw_result=apply_result,
                restore_vivado=True,
                cleanup_on_failure=cleanup_on_failure,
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
                replication_plan=plan,
                rw_result=apply_result,
                restore_vivado=True,
                cleanup_on_failure=cleanup_on_failure,
            )

        try:
            certificate = _finalize_replication_certificate(
                worker_certificate=apply_result["replication_certificate"],
                request=request,
                action_params=action_params,
                source_checkpoint_identity=source_identity,
                candidate_path=candidate_path,
                repair_scope=repair_scope,
                changed_objects=apply_result.get("changed_objects"),
                plan=plan,
                vivado_placement_sync=vivado_placement_sync,
            )
            writer = (
                certificate_store
                or getattr(request, "certificate_store", None)
                or getattr(request, "candidate_store", None)
                or getattr(request, "artifact_store", None)
            )
            if writer is None or not hasattr(writer, "write_replication_certificate"):
                raise ValueError("replication certificate writer is required")
            certificate_path = writer.write_replication_certificate(certificate)
        except Exception:
            return _restore_and_fail_after_rw_apply(
                request=request,
                source_checkpoint_identity=source_identity,
                candidate_dcp_path=candidate_path,
                action_params=action_params,
                failure_reason_code=REPLICATION_CERTIFICATE_WRITE_FAILED,
                replication_plan=plan,
                rw_result=apply_result,
                restore_vivado=True,
                cleanup_on_failure=cleanup_on_failure,
            )

        return ClusteredReplicationExecutionResult.mutated_scratch(
            candidate_dcp_path=candidate_path,
            action_params=action_params,
            replication_plan=plan,
            replication_certificate=certificate,
            replication_certificate_artifact_path=certificate_path,
            rw_result=apply_result,
            vivado_repair=_vivado_repair_evidence(
                repair_mode=repair_mode,
                net_names=repair_nets,
                placement_sync=vivado_placement_sync,
            ),
        )


def _restore_and_fail_after_rw_apply(
    *,
    request: RecipeExecutionRequest,
    source_checkpoint_identity: Mapping[str, Any],
    candidate_dcp_path: str | Path,
    action_params: Mapping[str, Any],
    failure_reason_code: str,
    replication_plan: Mapping[str, Any],
    rw_result: Mapping[str, Any],
    restore_vivado: bool,
    cleanup_on_failure: bool = True,
) -> ClusteredReplicationExecutionResult:
    _record_candidate_failure_root_cause(
        request=request,
        candidate_dcp_path=candidate_dcp_path,
        failure_reason_code=failure_reason_code,
        restore_vivado=restore_vivado,
        cleanup_on_failure=cleanup_on_failure,
    )
    if cleanup_on_failure:
        _restore_direct_harness_engines(
            request=request,
            source_checkpoint_identity=source_checkpoint_identity,
            failure_reason_code=failure_reason_code,
            restore_rw=True,
            restore_vivado=restore_vivado,
        )
    return ClusteredReplicationExecutionResult.failed(
        candidate_dcp_path=candidate_dcp_path,
        action_params=action_params,
        failure_reason_code=failure_reason_code,
        replication_plan=replication_plan,
        rw_result=rw_result,
    )


def _record_candidate_failure_root_cause(
    *,
    request: RecipeExecutionRequest,
    candidate_dcp_path: str | Path,
    failure_reason_code: str,
    restore_vivado: bool,
    cleanup_on_failure: bool,
) -> None:
    record = getattr(request.vivado_session, "record_candidate_failure_root_cause", None)
    if not callable(record):
        return
    record(
        reason=failure_reason_code,
        candidate_dcp_path=candidate_dcp_path,
        restore_attempted=restore_vivado and cleanup_on_failure,
        cleanup_on_failure=cleanup_on_failure,
    )


def _rw_apply_client_error_reason(exc: RwWorkerClientError) -> str:
    message = str(exc).lower()
    candidate_identity_terms = (
        "candidate_dcp_path",
        "candidate_checkpoint_identity",
        "candidate checkpoint",
    )
    if any(term in message for term in candidate_identity_terms):
        return CANDIDATE_CHECKPOINT_IDENTITY_MISMATCH
    return RW_REPLICATION_APPLY_RESPONSE_INVALID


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
        raise ClusteredReplicationCleanupError(
            failure_reason_code=failure_reason_code,
            cleanup_errors=cleanup_errors,
        )


def _validate_cleanup_reload_identity(
    response: object,
    *,
    expected_identity: Mapping[str, Any],
) -> None:
    result = _worker_result(response)
    identity_fields = {
        key: result.get(key)
        for key in ("path", "current_path", "byte_count", "sha256")
        if key in result
    }
    if not identity_fields:
        return
    if "byte_count" in identity_fields and int(identity_fields["byte_count"]) != int(
        expected_identity["byte_count"]
    ):
        raise ClusteredReplicationCleanupError(
            failure_reason_code=RW_REPLICATION_APPLY_FAILED,
            cleanup_errors=["rw_worker.reload_from returned byte_count mismatch"],
        )
    if "sha256" in identity_fields and str(identity_fields["sha256"]).lower() != str(
        expected_identity["sha256"]
    ).lower():
        raise ClusteredReplicationCleanupError(
            failure_reason_code=RW_REPLICATION_APPLY_FAILED,
            cleanup_errors=["rw_worker.reload_from returned sha256 mismatch"],
        )
    for path_key in ("path", "current_path"):
        path_value = identity_fields.get(path_key)
        if path_value is None:
            continue
        if Path(str(path_value)).resolve() != Path(str(expected_identity["path"])).resolve():
            raise ClusteredReplicationCleanupError(
                failure_reason_code=RW_REPLICATION_APPLY_FAILED,
                cleanup_errors=[f"rw_worker.reload_from returned {path_key} mismatch"],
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
        raise ClusteredReplicationCleanupError(
            failure_reason_code=RW_REPLICATION_APPLY_FAILED,
            cleanup_errors=["source checkpoint identity changed before cleanup reload completed"],
        )


def _finalize_replication_certificate(
    *,
    worker_certificate: object,
    request: RecipeExecutionRequest,
    action_params: Mapping[str, Any],
    source_checkpoint_identity: Mapping[str, Any],
    candidate_path: Path,
    repair_scope: Mapping[str, Any],
    changed_objects: object,
    plan: Mapping[str, Any],
    vivado_placement_sync: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    if not isinstance(worker_certificate, Mapping):
        raise ValueError("worker replication certificate must be a mapping")
    payload = copy.deepcopy(dict(worker_certificate))
    payload["candidate_id"] = request.candidate_id
    payload["iteration"] = request.iteration
    payload["action_id"] = request.action_id
    payload["preset_ref"] = request.catalog_entry.preset_ref or request.action_id
    payload["action_params"] = dict(action_params)
    payload["selected_planner_caps"] = _selected_planner_caps_for_certificate(
        payload.get("selected_planner_caps"),
        action_params,
    )
    payload["source_checkpoint_identity"] = dict(source_checkpoint_identity)
    payload["candidate_checkpoint_identity"] = fingerprint_checkpoint(
        candidate_path
    ).to_dict()
    payload["vivado_repair_scope"] = _repair_scope_for_certificate(
        repair_scope=repair_scope,
        changed_objects=changed_objects,
    )
    worker_evidence = dict(payload.get("worker_evidence") or {})
    worker_evidence.setdefault(
        "method",
        _worker_method_for_replication_type(payload.get("replication_type")),
    )
    worker_evidence.setdefault("worker_version", "p6-seam5-python-finalized")
    worker_evidence["plan_digest"] = str(
        worker_evidence.get("plan_digest") or plan.get("plan_digest") or ""
    )
    if vivado_placement_sync and vivado_placement_sync.get("status") != "skipped":
        proof_stages = dict(worker_evidence.get("proof_stages") or {})
        physical_repair = dict(proof_stages.get("physical_repair") or {})
        physical_repair["vivado_replica_placement_sync"] = dict(vivado_placement_sync)
        proof_stages["physical_repair"] = physical_repair
        worker_evidence["proof_stages"] = proof_stages
    payload["worker_evidence"] = worker_evidence
    payload["certificate_digest"] = replication_certificate_digest(payload)
    validate_replication_certificate_schema(payload)
    return payload


def _selected_planner_caps_for_certificate(
    value: object,
    action_params: Mapping[str, Any],
) -> dict[str, Any]:
    caps = dict(value) if isinstance(value, Mapping) else {}
    for key, item in action_params.items():
        caps.setdefault(str(key), item)
    return caps


def _repair_scope_for_certificate(
    *,
    repair_scope: Mapping[str, Any],
    changed_objects: object,
) -> dict[str, Any]:
    changed = changed_objects if isinstance(changed_objects, Mapping) else {}
    return {
        "mode": str(repair_scope.get("mode") or REPAIR_MODE_TARGETED_NETS_DELAY),
        "net_names": [
            str(value)
            for value in repair_scope.get("net_names", ())
            if isinstance(value, str) and value
        ],
        "cell_names": [
            str(value)
            for value in repair_scope.get(
                "cell_names",
                changed.get("logical_cells", ()) if isinstance(changed, Mapping) else (),
            )
            if isinstance(value, str) and value
        ],
        "pin_names": [],
    }


def _vivado_repair_evidence(
    *,
    repair_mode: str,
    net_names: tuple[str, ...],
    placement_sync: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    evidence: dict[str, Any] = {
        "command_family": "route_design",
        "repair_mode": repair_mode,
        "net_names": list(net_names),
        "pin_names": [],
        "options": ["-nets", "-delay"],
        "route_clean_validation": "immediate_report_route_status",
    }
    if placement_sync and placement_sync.get("status") != "skipped":
        evidence["replica_placement_sync"] = dict(placement_sync)
    return evidence


def _sync_vivado_replica_placements(
    vivado_session: object,
    apply_result: Mapping[str, Any],
    *,
    timeout_sec: int | float,
) -> dict[str, Any]:
    placements = _replica_placements_from_apply_result(apply_result)
    if not placements:
        return {
            "method": "vivado_set_property_loc_bel_v1",
            "status": "skipped",
            "replicas": [],
        }
    sync = getattr(vivado_session, "sync_replica_placements", None)
    if not callable(sync):
        return {
            "method": "vivado_set_property_loc_bel_v1",
            "status": "error",
            "reason": "vivado_session_does_not_support_replica_placement_sync",
            "replicas": placements,
        }
    try:
        result = sync(placements, timeout_sec=timeout_sec)
    except Exception as exc:
        return {
            "method": "vivado_set_property_loc_bel_v1",
            "status": "error",
            "reason": "vivado_replica_placement_sync_failed",
            "message": str(exc),
            "replicas": placements,
        }
    if not isinstance(result, Mapping):
        return {
            "method": "vivado_set_property_loc_bel_v1",
            "status": "error",
            "reason": "vivado_replica_placement_sync_response_invalid",
            "replicas": placements,
        }
    return dict(result)


def _replica_placements_from_apply_result(
    apply_result: Mapping[str, Any],
) -> list[dict[str, str]]:
    evidence = apply_result.get("placement_intent_evidence")
    replicas = evidence.get("replicas") if isinstance(evidence, Mapping) else None
    if not isinstance(replicas, Sequence) or isinstance(replicas, (str, bytes)):
        return []
    placements: list[dict[str, str]] = []
    for replica in replicas:
        if not isinstance(replica, Mapping):
            continue
        cell = str(replica.get("replica_cell") or "")
        site = str(replica.get("actual_site") or replica.get("planned_site") or "")
        bel = str(replica.get("actual_bel") or replica.get("planned_bel") or "")
        if cell and site and bel:
            placements.append(
                {
                    "replica_cell": cell,
                    "planned_site": str(replica.get("planned_site") or ""),
                    "planned_bel": str(replica.get("planned_bel") or ""),
                    "actual_site": site,
                    "actual_bel": bel,
                }
            )
    return placements


def _worker_method_for_replication_type(replication_type: object) -> str:
    return {
        FF_DRIVER_FANOUT_REPLICATION: "fanout_optimization_cut_fanout_v1",
        LUT_CELL_REPLICATION: "lut_cell_clone_v1",
        EQUIVALENT_DRIVER_REWIRE: "equivalent_driver_rewire_v1",
        SHORT_CONE_REPLICATION: "short_cone_clone_v1",
    }.get(str(replication_type), "fanout_optimization_cut_fanout_v1")


def _worker_result(response: object) -> Mapping[str, Any]:
    if isinstance(response, Mapping):
        return response
    result = getattr(response, "result", None)
    return result if isinstance(result, Mapping) else {}


def _rw_rejection_reason(result: Mapping[str, Any], *, default: str) -> str:
    reason = result.get("rejection_reason") or result.get("failure_reason_code")
    return str(reason) if isinstance(reason, str) and reason else default


def _normalize_replication_types(value: Any) -> tuple[str, ...]:
    if (
        not isinstance(value, (list, tuple))
        or isinstance(value, (str, bytes))
        or not value
    ):
        raise ValueError(UNSUPPORTED_REPLICATION_TYPE)
    requested = {str(item) for item in value}
    if not requested or requested - set(SUPPORTED_REPLICATION_TYPES):
        raise ValueError(UNSUPPORTED_REPLICATION_TYPE)
    return tuple(
        replication_type
        for replication_type in SUPPORTED_REPLICATION_TYPES
        if replication_type in requested
    )


def _sort_paths(
    paths: Iterable[ContestCriticalPath],
    *,
    limit: int,
) -> tuple[ContestCriticalPath, ...]:
    ordered = sorted(paths, key=lambda path: (path.slack_ns, path.path_index))
    return tuple(ordered[:limit])


def _positive_int(value: Any, reason_code: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ValueError(reason_code)
    return value


def _required_bool(value: Any, reason_code: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(reason_code)
    return value


def _required_choice(value: Any, choices: set[str], reason_code: str) -> str:
    if not isinstance(value, str) or value not in choices:
        raise ValueError(reason_code)
    return value


def _finite_nonnegative_number(value: Any, reason_code: str) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError(reason_code)
    result = float(value)
    if not math.isfinite(result) or result < 0.0:
        raise ValueError(reason_code)
    return result


def _finite_positive_number(value: Any, reason_code: str) -> float:
    result = _finite_nonnegative_number(value, reason_code)
    if result <= 0.0:
        raise ValueError(reason_code)
    return result


def _finite_ratio(value: Any, reason_code: str) -> float:
    result = _finite_positive_number(value, reason_code)
    if result > 1.0:
        raise ValueError(reason_code)
    return result


def _required_checkpoint_identity_dict(identity: object) -> dict[str, Any]:
    data = _checkpoint_identity_to_dict(identity)
    if not data:
        raise ValueError(SOURCE_CHECKPOINT_IDENTITY_REQUIRED)
    path = data.get("path")
    byte_count = data.get("byte_count")
    sha256 = data.get("sha256")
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


def _checkpoint_identity_to_dict(identity: object | None) -> Mapping[str, Any] | None:
    if identity is None:
        return None
    if hasattr(identity, "to_dict"):
        data = identity.to_dict()
    elif isinstance(identity, Mapping):
        data = identity
    else:
        return None
    return {str(key): value for key, value in dict(data).items()}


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


def _stable_digest(prefix: str, payload: Mapping[str, Any]) -> str:
    encoded = json.dumps(
        _json_ready(payload),
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return prefix + ":" + hashlib.sha256(encoded).hexdigest()


def _json_ready(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _json_ready(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_json_ready(item) for item in value]
    if isinstance(value, list):
        return [_json_ready(item) for item in value]
    if hasattr(value, "value"):
        return value.value
    return value
