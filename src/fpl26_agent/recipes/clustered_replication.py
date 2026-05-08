from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from typing import Any, Iterable, Mapping

from fpl26_agent.metrics.contest_clock import ContestCriticalPath
from fpl26_agent.types import ActionId


CLUSTERED_REPLICATION_RECIPE_NAME = "clustered_replication"
CLUSTERED_REPLICATION_RECIPE_VERSION = "p6-seam2-plan-contract"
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
REPAIR_MODE_TARGETED_NETS_DELAY = "targeted_nets_delay"
SUPPORTED_REPAIR_MODES = {REPAIR_MODE_TARGETED_NETS_DELAY}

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
    ),
    REPLICATE_CLUSTERED_MEDIUM: ClusteredReplicationHardCaps(
        max_candidate_objects=48,
        max_paths_scanned=32,
        max_candidate_sinks=160,
        max_sink_groups=5,
        max_replicas=4,
        max_cone_cells=16,
        max_cone_depth=5,
        max_changed_cells=32,
        max_changed_nets=40,
        placement_search_radius_tiles=40,
        timeout_sec=420,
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
}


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
    only_use_empty_sites: bool
    repair_mode: str
    timeout_sec: int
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

    def selected_planner_caps(self) -> dict[str, int]:
        return {field: int(getattr(self, field)) for field in _CAP_FIELDS}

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
            "only_use_empty_sites": self.only_use_empty_sites,
            "repair_mode": self.repair_mode,
            "timeout_sec": self.timeout_sec,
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
        _positive_int(self.selected_replica_count, PLAN_OVER_CAP)
        if self.selected_replica_count > self.normalized_params.max_replicas:
            raise ValueError(PLAN_OVER_CAP)
        if len(self.sink_clusters) > self.normalized_params.max_sink_groups:
            raise ValueError(PLAN_OVER_CAP)
        if len(self.placement_targets) < self.selected_replica_count:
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
        "only_use_empty_sites",
        "repair_mode",
        "timeout_sec",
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
    replica_group_cap = normalized_caps["max_sink_groups"] - 1
    normalized_caps["max_replicas"] = min(
        normalized_caps["max_replicas"],
        replica_group_cap,
    )
    cluster_policy = str(params.get("cluster_policy") or "")
    if cluster_policy not in SUPPORTED_CLUSTER_POLICIES:
        raise ValueError(INVALID_CLUSTER_POLICY)
    only_use_empty_sites = params.get("only_use_empty_sites")
    if not isinstance(only_use_empty_sites, bool):
        raise ValueError(UNSUPPORTED_REPLICATION_PARAM)
    repair_mode = str(params.get("repair_mode") or "")
    if repair_mode not in SUPPORTED_REPAIR_MODES:
        raise ValueError(INVALID_REPLICATION_REPAIR_MODE)
    return ClusteredReplicationNormalizedParams(
        allowed_replication_types=allowed_types,
        cluster_policy=cluster_policy,
        only_use_empty_sites=only_use_empty_sites,
        repair_mode=repair_mode,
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


def is_clustered_replication_action(action_id: str) -> bool:
    return action_id in CLUSTERED_REPLICATION_ACTION_IDS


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
