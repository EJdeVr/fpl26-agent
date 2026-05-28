from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from hashlib import sha256
from typing import Any


GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER = "critical_path_branch_cluster"
GROUP_KIND_EXACT_SEED_BOUNDARY = "exact_seed_boundary"
PREDICATE_GROUP_ID_PREFIX = "pg_"
PREDICATE_HASH_HEX_CHARS = 10

PATH_GROUP_BRANCH_CLUSTERING_SCHEMA = "path_group_branch_clusters_v1"
PATH_GROUP_BRANCH_CLUSTERS_ARTIFACT = "path_group_branch_clusters.json"
PATH_GROUP_BRANCH_CLUSTERING_SOURCE = (
    "Prompt 2 seed pool + Prompt 4 resolved branch anchors"
)
PATH_GROUP_OBJECT_FALLBACK_CLUSTERING_SCHEMA = (
    "path_group_object_fallback_clusters_v1"
)
PATH_GROUP_OBJECT_FALLBACK_CLUSTERS_ARTIFACT = (
    "path_group_object_fallback_clusters.json"
)
PATH_GROUP_OBJECT_FALLBACK_CLUSTERING_SOURCE = (
    "Prompt 2 seed pool + Prompt 4 resolved branch anchors + "
    "low-ambiguity Vivado object fallback"
)
N_GROUPS = 5
PG_AUTO_NAME_PREFIX = "PG_AUTO_"

EMIT_THROUGH_KIND_NET = "net"
EMIT_THROUGH_KIND_PIN = "pin"
EMIT_THROUGH_KIND_CELL = "cell"

ANCHOR_KIND_PIP = "pip"
ANCHOR_KIND_NODE = "node"
ANCHOR_KIND_BRANCH_SIGNATURE = "branch_signature"
ANCHOR_KIND_NET_SEGMENT = "net_segment"
ANCHOR_KIND_LOW_AMBIGUITY_VIVADO_OBJECT = "low_ambiguity_vivado_object"

ADMISSION_REASON_SEED_ANCHOR = "seed_anchor"
ADMISSION_REASON_PROVEN_BRANCH_OVERLAP = "proven_branch_overlap"
ADMISSION_REASON_PLAUSIBLE_SAME_THROUGH_UNKNOWN_BRANCH = (
    "plausible_same_through_unknown_branch"
)
ADMISSION_REASON_LOW_AMBIGUITY_VIVADO_OBJECT_OVERLAP = (
    "low_ambiguity_vivado_object_overlap"
)

BRANCH_OVERLAP_STATUS_SEED = "seed"
BRANCH_OVERLAP_STATUS_CONTAINS_ANCHOR = "contains_anchor"
BRANCH_OVERLAP_STATUS_SAME_THROUGH_UNKNOWN_BRANCH = (
    "same_through_unknown_branch"
)
BRANCH_OVERLAP_STATUS_LOW_AMBIGUITY_VIVADO_OBJECT = (
    "low_ambiguity_vivado_object"
)

BRANCH_RELATION_CONTAINS_ANCHOR = BRANCH_OVERLAP_STATUS_CONTAINS_ANCHOR
BRANCH_RELATION_SAME_THROUGH_UNKNOWN_BRANCH = (
    BRANCH_OVERLAP_STATUS_SAME_THROUGH_UNKNOWN_BRANCH
)
BRANCH_RELATION_SAME_THROUGH_DEFINITE_DIFFERENT_BRANCH = (
    "same_through_definite_different_branch"
)
BRANCH_RELATION_MISSING_THROUGH_OBJECT = "missing_through_object"
BRANCH_RELATION_UNSUPPORTED_RELATION = "unsupported_relation"

REJECTION_REASON_MISSING_THROUGH_OBJECT = "missing_through_object"
REJECTION_REASON_SAME_THROUGH_DEFINITE_DIFFERENT_BRANCH = (
    "same_through_definite_different_branch"
)
REJECTION_REASON_WIDTH_LIMIT = "width_limit"
REJECTION_REASON_UNSUPPORTED_RELATION = "unsupported_relation"
REJECTION_REASON_CONTROL_LIKE_OBJECT = "control_like_object"
REJECTION_REASON_HIGH_FANOUT_OBJECT = "high_fanout_object"
REJECTION_REASON_INSUFFICIENT_OBJECT_COVERAGE = "insufficient_object_coverage"

BRANCH_ATTEMPT_STATUS_BRANCH_CLUSTER_CREATED = "branch_cluster_created"
BRANCH_ATTEMPT_STATUS_BRANCH_NO_COMPANION_DECISIVE = (
    "branch_no_companion_decisive"
)
BRANCH_ATTEMPT_STATUS_BRANCH_NO_USABLE_ANCHOR = "branch_no_usable_anchor"
BRANCH_ATTEMPT_STATUS_BRANCH_EMIT_THROUGH_UNAVAILABLE = (
    "branch_emit_through_unavailable"
)
BRANCH_ATTEMPT_STATUS_BRANCH_EVIDENCE_UNAVAILABLE = "branch_evidence_unavailable"
BRANCH_ATTEMPT_STATUS_BRANCH_WIDTH_CAP_NO_COMPANION = (
    "branch_width_cap_no_companion"
)

UNUSABLE_ANCHOR_REASON_NO_EMIT_THROUGH_CANDIDATE = "no_emit_through_candidate"
UNUSABLE_ANCHOR_REASON_EMIT_THROUGH_UNRESOLVED = "emit_through_unresolved"
UNUSABLE_ANCHOR_REASON_EMIT_THROUGH_AMBIGUOUS = "emit_through_ambiguous"
UNUSABLE_ANCHOR_REASON_MISSING_BRANCH_RESOURCES = "missing_branch_resources"
UNUSABLE_ANCHOR_REASON_UNSUPPORTED_ANCHOR_KIND = "unsupported_anchor_kind"

MAX_GROUP_WIDTH = 512
LOW_AMBIGUITY_HIGH_FANOUT_THRESHOLD_DEFAULT = 512
LOW_AMBIGUITY_VIVADO_OBJECT_FALLBACK_SOURCE = (
    "low_ambiguity_vivado_object_fallback"
)
RAPIDWRIGHT_BRANCH_ANCHOR_SOURCE = "rapidwright_branch_anchor"
EXACT_SEED_BOUNDARY_SOURCE = "exact_seed_boundary"

_GROUP_KINDS = {
    GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
    GROUP_KIND_EXACT_SEED_BOUNDARY,
}
_EMIT_THROUGH_KINDS = {
    EMIT_THROUGH_KIND_NET,
    EMIT_THROUGH_KIND_PIN,
    EMIT_THROUGH_KIND_CELL,
}
_RESOLVER_BY_EMIT_KIND = {
    EMIT_THROUGH_KIND_NET: "get_nets",
    EMIT_THROUGH_KIND_PIN: "get_pins",
    EMIT_THROUGH_KIND_CELL: "get_cells",
}
_ADMISSION_REASONS = {
    ADMISSION_REASON_SEED_ANCHOR,
    ADMISSION_REASON_PROVEN_BRANCH_OVERLAP,
    ADMISSION_REASON_PLAUSIBLE_SAME_THROUGH_UNKNOWN_BRANCH,
    ADMISSION_REASON_LOW_AMBIGUITY_VIVADO_OBJECT_OVERLAP,
}
_BRANCH_OVERLAP_STATUSES = {
    BRANCH_OVERLAP_STATUS_SEED,
    BRANCH_OVERLAP_STATUS_CONTAINS_ANCHOR,
    BRANCH_OVERLAP_STATUS_SAME_THROUGH_UNKNOWN_BRANCH,
    BRANCH_OVERLAP_STATUS_LOW_AMBIGUITY_VIVADO_OBJECT,
}
_BRANCH_RELATIONS = {
    BRANCH_RELATION_CONTAINS_ANCHOR,
    BRANCH_RELATION_SAME_THROUGH_UNKNOWN_BRANCH,
    BRANCH_RELATION_SAME_THROUGH_DEFINITE_DIFFERENT_BRANCH,
    BRANCH_RELATION_MISSING_THROUGH_OBJECT,
    BRANCH_RELATION_UNSUPPORTED_RELATION,
}
_REJECTION_REASONS = {
    REJECTION_REASON_MISSING_THROUGH_OBJECT,
    REJECTION_REASON_SAME_THROUGH_DEFINITE_DIFFERENT_BRANCH,
    REJECTION_REASON_WIDTH_LIMIT,
    REJECTION_REASON_UNSUPPORTED_RELATION,
    REJECTION_REASON_CONTROL_LIKE_OBJECT,
    REJECTION_REASON_HIGH_FANOUT_OBJECT,
    REJECTION_REASON_INSUFFICIENT_OBJECT_COVERAGE,
}
_BRANCH_ATTEMPT_STATUSES = {
    BRANCH_ATTEMPT_STATUS_BRANCH_CLUSTER_CREATED,
    BRANCH_ATTEMPT_STATUS_BRANCH_NO_COMPANION_DECISIVE,
    BRANCH_ATTEMPT_STATUS_BRANCH_NO_USABLE_ANCHOR,
    BRANCH_ATTEMPT_STATUS_BRANCH_EMIT_THROUGH_UNAVAILABLE,
    BRANCH_ATTEMPT_STATUS_BRANCH_EVIDENCE_UNAVAILABLE,
    BRANCH_ATTEMPT_STATUS_BRANCH_WIDTH_CAP_NO_COMPANION,
}
_ANCHOR_KIND_SORT_INDEX = {
    ANCHOR_KIND_PIP: 0,
    ANCHOR_KIND_NODE: 1,
    ANCHOR_KIND_BRANCH_SIGNATURE: 2,
    ANCHOR_KIND_NET_SEGMENT: 3,
}
_EMIT_THROUGH_KIND_SORT_INDEX = {
    EMIT_THROUGH_KIND_PIN: 0,
    EMIT_THROUGH_KIND_NET: 1,
    EMIT_THROUGH_KIND_CELL: 2,
}


class PathGroupCreationError(ValueError):
    """Raised when a critical-path path-group predicate is malformed."""


@dataclass(frozen=True)
class SeedPathRecord:
    path_id: str
    rank: int
    slack: float
    startpoint: str
    endpoint: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "path_id", _non_empty_string(self.path_id, "path_id"))
        object.__setattr__(self, "rank", _positive_int(self.rank, "rank"))
        object.__setattr__(self, "slack", _finite_float(self.slack, "slack"))
        object.__setattr__(
            self,
            "startpoint",
            _non_empty_string(self.startpoint, "startpoint"),
        )
        object.__setattr__(
            self,
            "endpoint",
            _non_empty_string(self.endpoint, "endpoint"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "path_id": self.path_id,
            "rank": self.rank,
            "slack": self.slack,
            "startpoint": self.startpoint,
            "endpoint": self.endpoint,
        }


@dataclass(frozen=True)
class CoveredSeedPath:
    path_id: str
    rank: int
    slack: float
    startpoint: str
    endpoint: str
    admission_reason: str
    branch_overlap_status: str
    emit_through_present: bool

    @classmethod
    def from_seed_path(
        cls,
        seed_path: SeedPathRecord,
        *,
        admission_reason: str,
        branch_overlap_status: str,
        emit_through_present: bool,
    ) -> CoveredSeedPath:
        return cls(
            path_id=seed_path.path_id,
            rank=seed_path.rank,
            slack=seed_path.slack,
            startpoint=seed_path.startpoint,
            endpoint=seed_path.endpoint,
            admission_reason=admission_reason,
            branch_overlap_status=branch_overlap_status,
            emit_through_present=emit_through_present,
        )

    def __post_init__(self) -> None:
        object.__setattr__(self, "path_id", _non_empty_string(self.path_id, "path_id"))
        object.__setattr__(self, "rank", _positive_int(self.rank, "rank"))
        object.__setattr__(self, "slack", _finite_float(self.slack, "slack"))
        object.__setattr__(
            self,
            "startpoint",
            _non_empty_string(self.startpoint, "startpoint"),
        )
        object.__setattr__(
            self,
            "endpoint",
            _non_empty_string(self.endpoint, "endpoint"),
        )
        object.__setattr__(
            self,
            "admission_reason",
            _one_of(self.admission_reason, _ADMISSION_REASONS, "admission_reason"),
        )
        object.__setattr__(
            self,
            "branch_overlap_status",
            _one_of(
                self.branch_overlap_status,
                _BRANCH_OVERLAP_STATUSES,
                "branch_overlap_status",
            ),
        )
        if not isinstance(self.emit_through_present, bool):
            raise PathGroupCreationError("emit_through_present must be boolean")

    def to_dict(self) -> dict[str, Any]:
        return {
            "path_id": self.path_id,
            "rank": self.rank,
            "slack": self.slack,
            "startpoint": self.startpoint,
            "endpoint": self.endpoint,
            "admission_reason": self.admission_reason,
            "branch_overlap_status": self.branch_overlap_status,
            "emit_through_present": self.emit_through_present,
        }


@dataclass(frozen=True)
class RejectedSeedPath:
    path_id: str
    rank: int
    slack: float
    startpoint: str
    endpoint: str
    rejection_reason: str
    branch_overlap_status: str | None = None
    emit_through_present: bool | None = None

    @classmethod
    def from_seed_path(
        cls,
        seed_path: SeedPathRecord,
        *,
        rejection_reason: str,
        branch_overlap_status: str | None = None,
        emit_through_present: bool | None = None,
    ) -> RejectedSeedPath:
        return cls(
            path_id=seed_path.path_id,
            rank=seed_path.rank,
            slack=seed_path.slack,
            startpoint=seed_path.startpoint,
            endpoint=seed_path.endpoint,
            rejection_reason=rejection_reason,
            branch_overlap_status=branch_overlap_status,
            emit_through_present=emit_through_present,
        )

    def __post_init__(self) -> None:
        object.__setattr__(self, "path_id", _non_empty_string(self.path_id, "path_id"))
        object.__setattr__(self, "rank", _positive_int(self.rank, "rank"))
        object.__setattr__(self, "slack", _finite_float(self.slack, "slack"))
        object.__setattr__(
            self,
            "startpoint",
            _non_empty_string(self.startpoint, "startpoint"),
        )
        object.__setattr__(
            self,
            "endpoint",
            _non_empty_string(self.endpoint, "endpoint"),
        )
        object.__setattr__(
            self,
            "rejection_reason",
            _one_of(self.rejection_reason, _REJECTION_REASONS, "rejection_reason"),
        )
        if self.branch_overlap_status is not None:
            object.__setattr__(
                self,
                "branch_overlap_status",
                _one_of(
                    self.branch_overlap_status,
                    _BRANCH_OVERLAP_STATUSES,
                    "branch_overlap_status",
                ),
            )
        if self.emit_through_present is not None and not isinstance(
            self.emit_through_present,
            bool,
        ):
            raise PathGroupCreationError("emit_through_present must be boolean or None")

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "path_id": self.path_id,
            "rank": self.rank,
            "slack": self.slack,
            "startpoint": self.startpoint,
            "endpoint": self.endpoint,
            "rejection_reason": self.rejection_reason,
        }
        if self.branch_overlap_status is not None:
            result["branch_overlap_status"] = self.branch_overlap_status
        if self.emit_through_present is not None:
            result["emit_through_present"] = self.emit_through_present
        return result


@dataclass(frozen=True)
class MatchAnchor:
    anchor_kind: str
    resource_names: Sequence[str]
    net_name: str | None = None
    source_pin: str | None = None
    sink_pin: str | None = None
    segment_index: int | None = None
    path_position_index: int | None = None

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "anchor_kind",
            _non_empty_string(self.anchor_kind, "anchor_kind"),
        )
        object.__setattr__(
            self,
            "resource_names",
            tuple(_canonical_string_set(self.resource_names, "resource_names")),
        )
        if not self.resource_names:
            raise PathGroupCreationError("resource_names must contain at least one item")
        object.__setattr__(
            self,
            "net_name",
            _optional_non_empty_string(self.net_name, "net_name"),
        )
        object.__setattr__(
            self,
            "source_pin",
            _optional_non_empty_string(self.source_pin, "source_pin"),
        )
        object.__setattr__(
            self,
            "sink_pin",
            _optional_non_empty_string(self.sink_pin, "sink_pin"),
        )
        object.__setattr__(
            self,
            "segment_index",
            _optional_non_negative_int(self.segment_index, "segment_index"),
        )
        object.__setattr__(
            self,
            "path_position_index",
            _optional_non_negative_int(
                self.path_position_index,
                "path_position_index",
            ),
        )

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "anchor_kind": self.anchor_kind,
            "resource_names": list(self.resource_names),
        }
        _set_if_not_none(result, "net_name", self.net_name)
        _set_if_not_none(result, "source_pin", self.source_pin)
        _set_if_not_none(result, "sink_pin", self.sink_pin)
        _set_if_not_none(result, "segment_index", self.segment_index)
        _set_if_not_none(result, "path_position_index", self.path_position_index)
        return result


@dataclass(frozen=True)
class EmitThroughObject:
    object_kind: str
    object_name: str
    resolver_kind: str | None = None
    resolver_status: str | None = None

    def __post_init__(self) -> None:
        object_kind = _one_of(
            self.object_kind,
            _EMIT_THROUGH_KINDS,
            "object_kind",
        )
        object_name = _non_empty_string(self.object_name, "object_name")
        resolver_kind = (
            _RESOLVER_BY_EMIT_KIND[object_kind]
            if self.resolver_kind is None
            else _non_empty_string(self.resolver_kind, "resolver_kind")
        )
        if resolver_kind != _RESOLVER_BY_EMIT_KIND[object_kind]:
            raise PathGroupCreationError(
                f"resolver_kind for {object_kind!r} must be "
                f"{_RESOLVER_BY_EMIT_KIND[object_kind]!r}"
            )
        object.__setattr__(self, "object_kind", object_kind)
        object.__setattr__(self, "object_name", object_name)
        object.__setattr__(self, "resolver_kind", resolver_kind)
        object.__setattr__(
            self,
            "resolver_status",
            _optional_non_empty_string(self.resolver_status, "resolver_status"),
        )

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "object_kind": self.object_kind,
            "object_name": self.object_name,
            "resolver_kind": self.resolver_kind,
        }
        _set_if_not_none(result, "resolver_status", self.resolver_status)
        return result


@dataclass(frozen=True)
class SeedPoolMetadata:
    seed_pool_size: int
    seed_pool_nworst: int
    failing_seed_count: int

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "seed_pool_size",
            _non_negative_int(self.seed_pool_size, "seed_pool_size"),
        )
        object.__setattr__(
            self,
            "seed_pool_nworst",
            _non_negative_int(self.seed_pool_nworst, "seed_pool_nworst"),
        )
        object.__setattr__(
            self,
            "failing_seed_count",
            _non_negative_int(self.failing_seed_count, "failing_seed_count"),
        )

    def to_dict(self) -> dict[str, int]:
        return {
            "seed_pool_size": self.seed_pool_size,
            "seed_pool_nworst": self.seed_pool_nworst,
            "failing_seed_count": self.failing_seed_count,
        }


@dataclass(frozen=True)
class PathGroupBranchClustering:
    payload: Mapping[str, Any]

    def __post_init__(self) -> None:
        if not isinstance(self.payload, Mapping):
            raise PathGroupCreationError("branch clustering payload must be an object")
        _validate_finite_json(self.payload)

    @property
    def generated_groups(self) -> int:
        return _non_negative_int(
            self.payload.get("generated_groups"),
            "generated_groups",
        )

    @property
    def requested_groups(self) -> int:
        return _non_negative_int(
            self.payload.get("requested_groups"),
            "requested_groups",
        )

    def to_dict(self) -> dict[str, Any]:
        return _json_copy(self.payload)


@dataclass(frozen=True)
class _SeedPathEvidence:
    record: SeedPathRecord
    ordered_pins: tuple[str, ...]
    ordered_cells: tuple[str, ...]
    ordered_nets: tuple[str, ...]

    @property
    def path_id(self) -> str:
        return self.record.path_id

    def contains_emit_through(self, emit_through: EmitThroughObject) -> bool:
        if emit_through.object_kind == EMIT_THROUGH_KIND_PIN:
            return emit_through.object_name in set(self.ordered_pins)
        if emit_through.object_kind == EMIT_THROUGH_KIND_NET:
            return emit_through.object_name in set(self.ordered_nets)
        if emit_through.object_kind == EMIT_THROUGH_KIND_CELL:
            return emit_through.object_name in set(self.ordered_cells)
        return False

    def classification_payload(self) -> dict[str, Any]:
        payload = self.record.to_dict()
        payload.update(
            {
                "ordered_pins": list(self.ordered_pins),
                "ordered_cells": list(self.ordered_cells),
                "ordered_nets": list(self.ordered_nets),
            }
        )
        return payload


@dataclass(frozen=True)
class _ResolvedBranchAnchor:
    anchor_instance_id: str
    anchor_key: str
    anchor_kind: str
    path_id: str
    path_rank: int
    segment_index: int
    net_name: str
    source_pin: str
    sink_pin: str
    match_anchor: MatchAnchor
    emit_through: EmitThroughObject
    branch_pip_count: int
    branch_node_count: int
    net_pip_count: int
    source_order: int

    @property
    def emit_key(self) -> tuple[str, str]:
        return (self.emit_through.object_kind, self.emit_through.object_name)

    @property
    def resource_identity(self) -> tuple[str, tuple[str, ...]]:
        return (self.anchor_kind, tuple(self.match_anchor.resource_names))

    def public_payload(self) -> dict[str, Any]:
        return {
            "anchor_instance_id": self.anchor_instance_id,
            "anchor_key": self.anchor_key,
            "anchor_kind": self.anchor_kind,
            "path_id": self.path_id,
            "path_rank": self.path_rank,
            "segment_index": self.segment_index,
            "net_name": self.net_name,
            "source_pin": self.source_pin,
            "sink_pin": self.sink_pin,
            "match_anchor": self.match_anchor.to_dict(),
            "emit_through": self.emit_through.to_dict(),
            "branch_pip_count": self.branch_pip_count,
            "branch_node_count": self.branch_node_count,
            "net_pip_count": self.net_pip_count,
        }


@dataclass(frozen=True)
class _RelationClassification:
    relation: str
    emit_through_present: bool
    diagnostic: str | None = None


@dataclass(frozen=True)
class _AnchorEvaluation:
    anchor: _ResolvedBranchAnchor
    proven_paths: tuple[_SeedPathEvidence, ...]
    plausible_paths: tuple[_SeedPathEvidence, ...]
    rejected_paths: tuple[RejectedSeedPath, ...]
    relation_counts: Mapping[str, int]
    proven_negative_slack_sum: float
    plausible_negative_slack_sum: float
    middle_distance: float

    @property
    def has_companion(self) -> bool:
        return bool(self.proven_paths or self.plausible_paths)

    def tie_break_fields(self) -> dict[str, Any]:
        payload = {
            "proven_count": len(self.proven_paths),
            "proven_negative_slack_sum": self.proven_negative_slack_sum,
            "plausible_count": len(self.plausible_paths),
            "plausible_negative_slack_sum": self.plausible_negative_slack_sum,
            "anchor_middle_distance": self.middle_distance,
            "stable_anchor_name": self.anchor.anchor_key,
            "anchor_instance_id": self.anchor.anchor_instance_id,
            "anchor_key": self.anchor.anchor_key,
            "anchor_kind": self.anchor.anchor_kind,
            "segment_index": self.anchor.segment_index,
            "relation_counts": dict(self.relation_counts),
        }
        _validate_finite_json(payload)
        return payload


@dataclass(frozen=True)
class _ObjectFallbackCandidate:
    object_kind: str
    object_name: str
    position_index: int
    middle_distance: float
    covered_paths: tuple[_SeedPathEvidence, ...]
    negative_slack_sum: float
    rejection_reason: str | None = None
    fanout: int | None = None

    @property
    def object_key(self) -> str:
        return f"{self.object_kind}:{self.object_name}"

    @property
    def usable(self) -> bool:
        return self.rejection_reason is None

    def tie_break_fields(self) -> dict[str, Any]:
        payload = {
            "covered_path_count": len(self.covered_paths),
            "covered_negative_slack_sum": self.negative_slack_sum,
            "object_middle_distance": self.middle_distance,
            "stable_object_key": self.object_key,
            "object_kind": self.object_kind,
            "object_name": self.object_name,
            "position_index": self.position_index,
            "covered_seed_path_ids": [path.path_id for path in self.covered_paths],
        }
        _set_if_not_none(payload, "fanout", self.fanout)
        _validate_finite_json(payload)
        return payload

    def diagnostic_payload(self) -> dict[str, Any]:
        payload = {
            "object_kind": self.object_kind,
            "object_name": self.object_name,
            "object_key": self.object_key,
            "position_index": self.position_index,
            "object_middle_distance": self.middle_distance,
            "covered_seed_path_ids": [path.path_id for path in self.covered_paths],
            "covered_path_count": len(self.covered_paths),
            "covered_negative_slack_sum": self.negative_slack_sum,
            "usable": self.usable,
            "rejection_reason": self.rejection_reason,
        }
        _set_if_not_none(payload, "fanout", self.fanout)
        _validate_finite_json(payload)
        return payload


@dataclass(frozen=True)
class _ObjectFallbackEvaluation:
    attempted: bool
    status: str
    candidates: tuple[_ObjectFallbackCandidate, ...]
    selected_candidate: _ObjectFallbackCandidate | None = None
    width_rejected_paths: tuple[RejectedSeedPath, ...] = ()

    def diagnostics(self, *, sample_limit: int) -> dict[str, Any]:
        sample_limit = _non_negative_int(sample_limit, "sample_limit")
        rejected = [candidate for candidate in self.candidates if not candidate.usable]
        valid = [candidate for candidate in self.candidates if candidate.usable]
        payload = {
            "attempted": self.attempted,
            "status": self.status,
            "candidate_count": len(self.candidates),
            "valid_candidate_count": len(valid),
            "rejected_candidate_count": len(rejected),
            "selected_anchor": (
                None
                if self.selected_candidate is None
                else self.selected_candidate.diagnostic_payload()
            ),
            "rejected_candidate_samples": [
                candidate.diagnostic_payload()
                for candidate in rejected[:sample_limit]
            ],
            "rejected_candidate_omitted_count": max(
                0,
                len(rejected) - sample_limit,
            ),
            "width_rejection_samples": [
                path.to_dict() for path in self.width_rejected_paths[:sample_limit]
            ],
            "width_rejection_omitted_count": max(
                0,
                len(self.width_rejected_paths) - sample_limit,
            ),
        }
        _validate_finite_json(payload)
        return payload


@dataclass(frozen=True)
class _GroupBuildResult:
    predicate: PathGroupPredicate
    anchor_evaluation: _AnchorEvaluation | None
    relation_counts: Mapping[str, int]
    branch_attempt_status: str
    evidence_source: str
    object_fallback_evaluation: _ObjectFallbackEvaluation | None = None


@dataclass(frozen=True)
class AdmissionResult:
    admitted_paths: Sequence[CoveredSeedPath]
    rejected_paths: Sequence[RejectedSeedPath]
    max_group_width: int = MAX_GROUP_WIDTH
    from_set: tuple[str, ...] = field(init=False)
    to_set: tuple[str, ...] = field(init=False)
    group_width: int = field(init=False)

    def __post_init__(self) -> None:
        admitted_paths = tuple(self.admitted_paths)
        rejected_paths = tuple(self.rejected_paths)
        if not admitted_paths:
            raise PathGroupCreationError("admitted_paths must contain the seed path")
        max_group_width = _positive_int(self.max_group_width, "max_group_width")
        from_set = tuple(
            _canonical_string_set(
                (path.startpoint for path in admitted_paths),
                "from_set",
            )
        )
        to_set = tuple(
            _canonical_string_set(
                (path.endpoint for path in admitted_paths),
                "to_set",
            )
        )
        group_width = len(from_set) * len(to_set)
        if group_width > max_group_width:
            raise PathGroupCreationError("admitted_paths exceed max_group_width")
        object.__setattr__(self, "admitted_paths", admitted_paths)
        object.__setattr__(self, "rejected_paths", rejected_paths)
        object.__setattr__(self, "max_group_width", max_group_width)
        object.__setattr__(self, "from_set", from_set)
        object.__setattr__(self, "to_set", to_set)
        object.__setattr__(self, "group_width", group_width)

    @property
    def has_companion_path(self) -> bool:
        return len(self.admitted_paths) > 1

    @property
    def should_emit_exact_seed_boundary_fallback(self) -> bool:
        return not self.has_companion_path

    def to_dict(self) -> dict[str, Any]:
        return {
            "admitted_paths": [path.to_dict() for path in self.admitted_paths],
            "rejected_paths": [path.to_dict() for path in self.rejected_paths],
            "from_set": list(self.from_set),
            "to_set": list(self.to_set),
            "group_width": self.group_width,
            "max_group_width": self.max_group_width,
            "has_companion_path": self.has_companion_path,
            "should_emit_exact_seed_boundary_fallback": (
                self.should_emit_exact_seed_boundary_fallback
            ),
        }


@dataclass(frozen=True)
class PathGroupPredicate:
    group_kind: str
    seed_path: SeedPathRecord
    covered_seed_paths: Sequence[CoveredSeedPath]
    match_anchor: MatchAnchor | None = None
    emit_through: EmitThroughObject | None = None
    no_through_fallback: bool = False
    max_group_width: int = MAX_GROUP_WIDTH
    seed_pool_metadata: SeedPoolMetadata | None = None
    failing_seed_pool_path_ids: Sequence[str] | None = None
    rejection_samples: Sequence[RejectedSeedPath] = ()
    generated_tcl_text: str | None = None
    resolver_status: str | None = None
    branch_extraction_source: str | None = None
    branch_resolution_status_counts: Mapping[str, int] = field(default_factory=dict)
    debug_notes: Sequence[str] = ()
    from_set: tuple[str, ...] = field(init=False)
    to_set: tuple[str, ...] = field(init=False)
    group_width: int = field(init=False)
    covered_seed_path_ids: tuple[str, ...] = field(init=False)
    group_id: str = field(init=False)
    generated_group_name: str = field(init=False)

    def __post_init__(self) -> None:
        group_kind = _one_of(self.group_kind, _GROUP_KINDS, "group_kind")
        if not isinstance(self.seed_path, SeedPathRecord):
            raise PathGroupCreationError("seed_path must be a SeedPathRecord")
        covered_paths = tuple(self.covered_seed_paths)
        if not covered_paths:
            raise PathGroupCreationError("covered_seed_paths must not be empty")
        for index, path in enumerate(covered_paths):
            if not isinstance(path, CoveredSeedPath):
                raise PathGroupCreationError(
                    f"covered_seed_paths[{index}] must be a CoveredSeedPath"
                )
        covered_ids = tuple(path.path_id for path in covered_paths)
        if len(set(covered_ids)) != len(covered_ids):
            raise PathGroupCreationError("covered seed path IDs must be unique")
        seed_covered = [
            path for path in covered_paths if path.path_id == self.seed_path.path_id
        ]
        if not seed_covered:
            raise PathGroupCreationError("seed path must be included in covered paths")
        _validate_covered_seed_matches_seed_path(seed_covered[0], self.seed_path)
        failing_seed_pool_path_ids = _optional_canonical_string_set(
            self.failing_seed_pool_path_ids,
            "failing_seed_pool_path_ids",
        )
        if failing_seed_pool_path_ids is not None:
            missing = sorted(set(covered_ids) - set(failing_seed_pool_path_ids))
            if missing:
                raise PathGroupCreationError(
                    "covered paths are not in the failing seed pool: "
                    + ", ".join(missing)
                )
            if self.seed_path.path_id not in set(failing_seed_pool_path_ids):
                raise PathGroupCreationError("seed path is not in the failing seed pool")

        max_group_width = _positive_int(self.max_group_width, "max_group_width")
        from_set = tuple(
            _canonical_string_set(
                (path.startpoint for path in covered_paths),
                "from_set",
            )
        )
        to_set = tuple(
            _canonical_string_set(
                (path.endpoint for path in covered_paths),
                "to_set",
            )
        )
        if not from_set:
            raise PathGroupCreationError("from_set must not be empty")
        if not to_set:
            raise PathGroupCreationError("to_set must not be empty")
        group_width = len(from_set) * len(to_set)
        if group_width > max_group_width:
            raise PathGroupCreationError("group_width exceeds max_group_width")
        if not isinstance(self.no_through_fallback, bool):
            raise PathGroupCreationError("no_through_fallback must be boolean")

        if group_kind == GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER:
            _validate_clustered_group(self, covered_paths)
        else:
            _validate_exact_seed_boundary_group(self, covered_paths, from_set, to_set)

        branch_resolution_status_counts = _canonical_count_mapping(
            self.branch_resolution_status_counts,
            "branch_resolution_status_counts",
        )
        rejection_samples = tuple(self.rejection_samples)
        for index, sample in enumerate(rejection_samples):
            if not isinstance(sample, RejectedSeedPath):
                raise PathGroupCreationError(
                    f"rejection_samples[{index}] must be a RejectedSeedPath"
                )
        debug_notes = tuple(_string_list(self.debug_notes, "debug_notes"))

        object.__setattr__(self, "group_kind", group_kind)
        object.__setattr__(self, "covered_seed_paths", covered_paths)
        object.__setattr__(self, "covered_seed_path_ids", covered_ids)
        object.__setattr__(self, "from_set", from_set)
        object.__setattr__(self, "to_set", to_set)
        object.__setattr__(self, "group_width", group_width)
        object.__setattr__(self, "max_group_width", max_group_width)
        object.__setattr__(
            self,
            "failing_seed_pool_path_ids",
            None
            if failing_seed_pool_path_ids is None
            else tuple(failing_seed_pool_path_ids),
        )
        object.__setattr__(self, "rejection_samples", rejection_samples)
        object.__setattr__(
            self,
            "generated_tcl_text",
            _optional_non_empty_string(self.generated_tcl_text, "generated_tcl_text"),
        )
        object.__setattr__(
            self,
            "resolver_status",
            _optional_non_empty_string(self.resolver_status, "resolver_status"),
        )
        object.__setattr__(
            self,
            "branch_extraction_source",
            _optional_non_empty_string(
                self.branch_extraction_source,
                "branch_extraction_source",
            ),
        )
        object.__setattr__(
            self,
            "branch_resolution_status_counts",
            branch_resolution_status_counts,
        )
        object.__setattr__(self, "debug_notes", debug_notes)
        group_id = path_group_id_for_predicate(self)
        object.__setattr__(self, "group_id", group_id)
        object.__setattr__(self, "generated_group_name", group_id)

    @property
    def covered_seed_count(self) -> int:
        return len(self.covered_seed_paths)

    def duplicate_key(self) -> dict[str, Any]:
        return duplicate_key_for_predicate(self)

    def canonical_identity_json(self) -> str:
        return canonical_predicate_identity_json(self)

    def canonical_sha256_prefix(self) -> str:
        return canonical_predicate_sha256_prefix(self)

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "group_id": self.group_id,
            "group_name": self.generated_group_name,
            "group_kind": self.group_kind,
            "seed_path": self.seed_path.to_dict(),
            "seed_path_id": self.seed_path.path_id,
            "seed_rank": self.seed_path.rank,
            "seed_slack": self.seed_path.slack,
            "seed_startpoint": self.seed_path.startpoint,
            "seed_endpoint": self.seed_path.endpoint,
            "covered_seed_path_ids": list(self.covered_seed_path_ids),
            "covered_seed_count": self.covered_seed_count,
            "covered_seed_paths": [
                path.to_dict() for path in self.covered_seed_paths
            ],
            "from_set": list(self.from_set),
            "to_set": list(self.to_set),
            "group_width": self.group_width,
            "max_group_width": self.max_group_width,
            "no_through_fallback": self.no_through_fallback,
            "match_anchor": (
                None if self.match_anchor is None else self.match_anchor.to_dict()
            ),
            "emit_through": (
                None if self.emit_through is None else self.emit_through.to_dict()
            ),
            "rejection_samples": [
                sample.to_dict() for sample in self.rejection_samples
            ],
            "generated_tcl_text": self.generated_tcl_text,
            "resolver_status": self.resolver_status,
            "branch_extraction_source": self.branch_extraction_source,
            "branch_resolution_status_counts": dict(
                self.branch_resolution_status_counts
            ),
            "debug_notes": list(self.debug_notes),
        }
        if self.seed_pool_metadata is not None:
            result["seed_pool_metadata"] = self.seed_pool_metadata.to_dict()
        _validate_finite_json(result)
        return result


def admit_seed_paths_under_width_cap(
    *,
    seed_path: SeedPathRecord,
    proven_same_branch_paths: Sequence[SeedPathRecord] = (),
    plausible_same_through_unknown_branch_paths: Sequence[SeedPathRecord] = (),
    max_group_width: int = MAX_GROUP_WIDTH,
) -> AdmissionResult:
    max_group_width = _positive_int(max_group_width, "max_group_width")
    admitted = [
        CoveredSeedPath.from_seed_path(
            seed_path,
            admission_reason=ADMISSION_REASON_SEED_ANCHOR,
            branch_overlap_status=BRANCH_OVERLAP_STATUS_SEED,
            emit_through_present=True,
        )
    ]
    rejected: list[RejectedSeedPath] = []
    seen_path_ids = {seed_path.path_id}

    def try_admit(
        candidate: SeedPathRecord,
        *,
        admission_reason: str,
        branch_overlap_status: str,
    ) -> None:
        if candidate.path_id in seen_path_ids:
            return
        candidate_from_set = _canonical_string_set(
            [*(path.startpoint for path in admitted), candidate.startpoint],
            "from_set",
        )
        candidate_to_set = _canonical_string_set(
            [*(path.endpoint for path in admitted), candidate.endpoint],
            "to_set",
        )
        candidate_width = len(candidate_from_set) * len(candidate_to_set)
        if candidate_width > max_group_width:
            rejected.append(
                RejectedSeedPath.from_seed_path(
                    candidate,
                    rejection_reason=REJECTION_REASON_WIDTH_LIMIT,
                    branch_overlap_status=branch_overlap_status,
                    emit_through_present=True,
                )
            )
            seen_path_ids.add(candidate.path_id)
            return
        admitted.append(
            CoveredSeedPath.from_seed_path(
                candidate,
                admission_reason=admission_reason,
                branch_overlap_status=branch_overlap_status,
                emit_through_present=True,
            )
        )
        seen_path_ids.add(candidate.path_id)

    for candidate in _ranked_seed_paths(proven_same_branch_paths):
        try_admit(
            candidate,
            admission_reason=ADMISSION_REASON_PROVEN_BRANCH_OVERLAP,
            branch_overlap_status=BRANCH_OVERLAP_STATUS_CONTAINS_ANCHOR,
        )
    for candidate in _ranked_seed_paths(plausible_same_through_unknown_branch_paths):
        try_admit(
            candidate,
            admission_reason=ADMISSION_REASON_PLAUSIBLE_SAME_THROUGH_UNKNOWN_BRANCH,
            branch_overlap_status=BRANCH_OVERLAP_STATUS_SAME_THROUGH_UNKNOWN_BRANCH,
        )
    return AdmissionResult(
        admitted_paths=tuple(admitted),
        rejected_paths=tuple(rejected),
        max_group_width=max_group_width,
    )


def build_exact_seed_boundary_predicate(
    seed_path: SeedPathRecord,
    *,
    seed_pool_metadata: SeedPoolMetadata | None = None,
    failing_seed_pool_path_ids: Sequence[str] | None = None,
    max_group_width: int = MAX_GROUP_WIDTH,
    rejection_samples: Sequence[RejectedSeedPath] = (),
    generated_tcl_text: str | None = None,
    resolver_status: str | None = None,
    branch_extraction_source: str | None = None,
    branch_resolution_status_counts: Mapping[str, int] | None = None,
    debug_notes: Sequence[str] = (),
) -> PathGroupPredicate:
    return PathGroupPredicate(
        group_kind=GROUP_KIND_EXACT_SEED_BOUNDARY,
        seed_path=seed_path,
        covered_seed_paths=(
            CoveredSeedPath.from_seed_path(
                seed_path,
                admission_reason=ADMISSION_REASON_SEED_ANCHOR,
                branch_overlap_status=BRANCH_OVERLAP_STATUS_SEED,
                emit_through_present=False,
            ),
        ),
        match_anchor=None,
        emit_through=None,
        no_through_fallback=True,
        max_group_width=max_group_width,
        seed_pool_metadata=seed_pool_metadata,
        failing_seed_pool_path_ids=failing_seed_pool_path_ids,
        rejection_samples=rejection_samples,
        generated_tcl_text=generated_tcl_text,
        resolver_status=resolver_status,
        branch_extraction_source=branch_extraction_source,
        branch_resolution_status_counts=branch_resolution_status_counts or {},
        debug_notes=debug_notes,
    )


def build_clustered_path_group_predicate(
    *,
    seed_path: SeedPathRecord,
    covered_seed_paths: Sequence[CoveredSeedPath],
    match_anchor: MatchAnchor,
    emit_through: EmitThroughObject,
    seed_pool_metadata: SeedPoolMetadata | None = None,
    failing_seed_pool_path_ids: Sequence[str] | None = None,
    max_group_width: int = MAX_GROUP_WIDTH,
    rejection_samples: Sequence[RejectedSeedPath] = (),
    generated_tcl_text: str | None = None,
    resolver_status: str | None = None,
    branch_extraction_source: str | None = None,
    branch_resolution_status_counts: Mapping[str, int] | None = None,
    debug_notes: Sequence[str] = (),
) -> PathGroupPredicate:
    return PathGroupPredicate(
        group_kind=GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
        seed_path=seed_path,
        covered_seed_paths=covered_seed_paths,
        match_anchor=match_anchor,
        emit_through=emit_through,
        no_through_fallback=False,
        max_group_width=max_group_width,
        seed_pool_metadata=seed_pool_metadata,
        failing_seed_pool_path_ids=failing_seed_pool_path_ids,
        rejection_samples=rejection_samples,
        generated_tcl_text=generated_tcl_text,
        resolver_status=resolver_status,
        branch_extraction_source=branch_extraction_source,
        branch_resolution_status_counts=branch_resolution_status_counts or {},
        debug_notes=debug_notes,
    )


def build_branch_based_path_groups(
    *,
    seed_pool_export: Mapping[str, Any] | Any,
    branch_anchor_resolution: Mapping[str, Any] | Any,
    requested_groups: int = N_GROUPS,
    max_group_width: int = MAX_GROUP_WIDTH,
    rejection_sample_limit: int = 20,
    enable_object_fallback: bool = False,
    object_fanout_by_key: Mapping[str, int] | None = None,
    object_fallback_high_fanout_threshold: int | None = (
        LOW_AMBIGUITY_HIGH_FANOUT_THRESHOLD_DEFAULT
    ),
) -> PathGroupBranchClustering:
    requested_groups = _non_negative_int(requested_groups, "requested_groups")
    max_group_width = _positive_int(max_group_width, "max_group_width")
    rejection_sample_limit = _non_negative_int(
        rejection_sample_limit,
        "rejection_sample_limit",
    )
    if not isinstance(enable_object_fallback, bool):
        raise PathGroupCreationError("enable_object_fallback must be boolean")
    object_fanout_by_key = _normalize_object_fanout_by_key(object_fanout_by_key)
    if object_fallback_high_fanout_threshold is not None:
        object_fallback_high_fanout_threshold = _positive_int(
            object_fallback_high_fanout_threshold,
            "object_fallback_high_fanout_threshold",
        )
    seed_payload = _object_payload(seed_pool_export, "seed_pool_export")
    anchor_payload = _object_payload(
        branch_anchor_resolution,
        "branch_anchor_resolution",
    )
    seed_paths = _seed_path_evidence_from_seed_pool(seed_payload)
    seed_by_id = {path.path_id: path for path in seed_paths}
    seed_pool_metadata = _seed_pool_metadata_from_payload(seed_payload, len(seed_paths))
    anchors = _resolved_anchors_from_payload(anchor_payload, seed_by_id)
    anchors_by_path = _anchors_by_path(anchors)
    unusable_anchor_reasons_by_path = _unusable_anchor_reasons_by_path(
        anchor_payload,
        seed_by_id,
    )
    uncovered_ids = [path.path_id for path in seed_paths]
    failing_seed_pool_path_ids = tuple(path.path_id for path in seed_paths)
    branch_counts = _branch_resolution_status_counts(anchor_payload)
    group_entries: list[dict[str, Any]] = []
    predicates: list[PathGroupPredicate] = []
    relation_counts = {relation: 0 for relation in sorted(_BRANCH_RELATIONS)}
    fallback_count = 0
    clustered_count = 0
    branch_clustered_count = 0
    object_fallback_attempt_count = 0
    object_fallback_clustered_count = 0
    object_fallback_candidate_count = 0
    object_fallback_rejected_candidate_count = 0
    duplicate_keys: set[str] = set()

    while len(predicates) < requested_groups and uncovered_ids:
        seed_id = uncovered_ids[0]
        seed_path = seed_by_id[seed_id]
        uncovered = [seed_by_id[path_id] for path_id in uncovered_ids]
        group_result = _build_group_for_seed(
            seed_path=seed_path,
            uncovered_seed_paths=uncovered,
            anchors_by_path=anchors_by_path,
            unusable_anchor_reasons_by_path=unusable_anchor_reasons_by_path,
            seed_pool_metadata=seed_pool_metadata,
            failing_seed_pool_path_ids=failing_seed_pool_path_ids,
            max_group_width=max_group_width,
            branch_resolution_status_counts=branch_counts,
            rejection_sample_limit=rejection_sample_limit,
            enable_object_fallback=enable_object_fallback,
            object_fanout_by_key=object_fanout_by_key,
            object_fallback_high_fanout_threshold=(
                object_fallback_high_fanout_threshold
            ),
        )
        predicate = group_result.predicate
        duplicate_key_json = json.dumps(
            predicate.duplicate_key(),
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        if duplicate_key_json in duplicate_keys:
            raise PathGroupCreationError("duplicate generated path-group predicate")
        duplicate_keys.add(duplicate_key_json)
        predicates.append(predicate)
        if predicate.group_kind == GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER:
            clustered_count += 1
            if (
                group_result.evidence_source
                == LOW_AMBIGUITY_VIVADO_OBJECT_FALLBACK_SOURCE
            ):
                object_fallback_clustered_count += 1
            else:
                branch_clustered_count += 1
        else:
            fallback_count += 1
        if group_result.object_fallback_evaluation is not None:
            object_fallback_attempt_count += 1
            object_fallback_candidate_count += len(
                group_result.object_fallback_evaluation.candidates
            )
            object_fallback_rejected_candidate_count += len(
                [
                    candidate
                    for candidate in group_result.object_fallback_evaluation.candidates
                    if not candidate.usable
                ]
            )
        for relation, count in group_result.relation_counts.items():
            relation_counts[relation] = relation_counts.get(relation, 0) + count
        covered = set(predicate.covered_seed_path_ids)
        uncovered_ids = [path_id for path_id in uncovered_ids if path_id not in covered]
        group_entries.append(
            _path_group_artifact_entry(
                predicate=predicate,
                group_index=len(group_entries),
                anchor_evaluation=group_result.anchor_evaluation,
                branch_attempt_status=group_result.branch_attempt_status,
                evidence_source=group_result.evidence_source,
                object_fallback_evaluation=(
                    group_result.object_fallback_evaluation
                ),
                rejection_sample_limit=rejection_sample_limit,
            )
        )

    covered_ids = sorted(
        {
            path_id
            for predicate in predicates
            for path_id in predicate.covered_seed_path_ids
        },
        key=lambda path_id: (seed_by_id[path_id].record.rank, path_id),
    )
    schema_version = (
        PATH_GROUP_OBJECT_FALLBACK_CLUSTERING_SCHEMA
        if enable_object_fallback
        else PATH_GROUP_BRANCH_CLUSTERING_SCHEMA
    )
    source = (
        PATH_GROUP_OBJECT_FALLBACK_CLUSTERING_SOURCE
        if enable_object_fallback
        else PATH_GROUP_BRANCH_CLUSTERING_SOURCE
    )
    payload = {
        "schema_version": schema_version,
        "status": "ok",
        "source": source,
        "source_artifacts": {
            "seed_pool_schema": seed_payload.get(
                "path_group_seed_pool_export_schema",
            ),
            "anchor_resolution_schema": anchor_payload.get("schema_version"),
            "branch_extraction_schema": _mapping_value(
                anchor_payload.get("source_artifacts", {}),
                "source_artifacts",
            ).get("branch_extraction_schema"),
        },
        "target_clock": seed_payload.get("target_clock"),
        "requested_groups": requested_groups,
        "generated_groups": len(group_entries),
        "seed_pool_size": seed_pool_metadata.seed_pool_size,
        "seed_pool_nworst": seed_pool_metadata.seed_pool_nworst,
        "failing_seed_count": seed_pool_metadata.failing_seed_count,
        "seed_pool_covered_by_generated_groups": len(covered_ids),
        "covered_seed_path_ids": covered_ids,
        "uncovered_seed_path_ids": list(uncovered_ids),
        "max_group_width": max_group_width,
        "groups": group_entries,
        "diagnostics": {
            "clustered_group_count": clustered_count,
            "branch_clustered_group_count": branch_clustered_count,
            "exact_seed_boundary_fallback_count": fallback_count,
            "usable_anchor_count": len(anchors),
            "relation_counts": dict(sorted(relation_counts.items())),
            "duplicate_predicate_count": 0,
            "rejection_sample_limit": rejection_sample_limit,
            "low_ambiguity_vivado_object_fallback": (
                {
                    "enabled": True,
                    "attempt_count": object_fallback_attempt_count,
                    "clustered_group_count": object_fallback_clustered_count,
                    "candidate_count": object_fallback_candidate_count,
                    "rejected_candidate_count": (
                        object_fallback_rejected_candidate_count
                    ),
                    "high_fanout_threshold": (
                        object_fallback_high_fanout_threshold
                    ),
                }
                if enable_object_fallback
                else "disabled"
            ),
            "generated_group_tcl": "deferred_to_seam_7",
        },
    }
    _validate_finite_json(payload)
    return PathGroupBranchClustering(payload)


def build_path_groups_with_object_fallback(
    *,
    seed_pool_export: Mapping[str, Any] | Any,
    branch_anchor_resolution: Mapping[str, Any] | Any,
    requested_groups: int = N_GROUPS,
    max_group_width: int = MAX_GROUP_WIDTH,
    rejection_sample_limit: int = 20,
    object_fanout_by_key: Mapping[str, int] | None = None,
    object_fallback_high_fanout_threshold: int | None = (
        LOW_AMBIGUITY_HIGH_FANOUT_THRESHOLD_DEFAULT
    ),
) -> PathGroupBranchClustering:
    return build_branch_based_path_groups(
        seed_pool_export=seed_pool_export,
        branch_anchor_resolution=branch_anchor_resolution,
        requested_groups=requested_groups,
        max_group_width=max_group_width,
        rejection_sample_limit=rejection_sample_limit,
        enable_object_fallback=True,
        object_fanout_by_key=object_fanout_by_key,
        object_fallback_high_fanout_threshold=(
            object_fallback_high_fanout_threshold
        ),
    )


def build_group_for_seed(
    *,
    seed_path: Mapping[str, Any],
    uncovered_seed_paths: Sequence[Mapping[str, Any]],
    branch_anchors: Sequence[Mapping[str, Any]],
    max_group_width: int = MAX_GROUP_WIDTH,
    rejection_sample_limit: int = 20,
) -> PathGroupPredicate:
    seed = _seed_path_evidence_from_path_payload(seed_path, path_index=0)
    uncovered = tuple(
        _seed_path_evidence_from_path_payload(path, path_index=index)
        for index, path in enumerate(uncovered_seed_paths)
    )
    seed_by_id = {path.path_id: path for path in (seed, *uncovered)}
    anchors = _resolved_anchors_from_anchor_records(branch_anchors, seed_by_id)
    anchors_by_path = _anchors_by_path(anchors)
    group_result = _build_group_for_seed(
        seed_path=seed,
        uncovered_seed_paths=sorted(
            {path.path_id: path for path in uncovered}.values(),
            key=lambda path: (path.record.rank, path.path_id),
        ),
        anchors_by_path=anchors_by_path,
        unusable_anchor_reasons_by_path={},
        seed_pool_metadata=SeedPoolMetadata(
            seed_pool_size=len(uncovered),
            seed_pool_nworst=len(uncovered),
            failing_seed_count=len(uncovered),
        ),
        failing_seed_pool_path_ids=tuple(path.path_id for path in uncovered),
        max_group_width=max_group_width,
        branch_resolution_status_counts={},
        rejection_sample_limit=rejection_sample_limit,
        enable_object_fallback=False,
        object_fanout_by_key={},
        object_fallback_high_fanout_threshold=(
            LOW_AMBIGUITY_HIGH_FANOUT_THRESHOLD_DEFAULT
        ),
    )
    return group_result.predicate


def classify_path_against_anchor(
    path: Mapping[str, Any],
    branch_anchor: Mapping[str, Any],
    *,
    path_anchors: Sequence[Mapping[str, Any]] = (),
) -> str:
    try:
        seed_path = _seed_path_evidence_from_path_payload(path, path_index=0)
        seed_by_id = {seed_path.path_id: seed_path}
        anchor_path_id = _optional_non_empty_string(
            branch_anchor.get("path_id"),
            "branch_anchor.path_id",
        )
        if anchor_path_id is not None and anchor_path_id not in seed_by_id:
            seed_by_id[anchor_path_id] = _classification_seed_for_anchor(branch_anchor)
        anchor = _resolved_anchor_from_payload(branch_anchor, 0, seed_by_id)
        normalized_path_anchors = tuple(
            _resolved_anchor_from_payload(item, index, seed_by_id)
            for index, item in enumerate(path_anchors)
        )
        return _classify_path_against_resolved_anchor(
            seed_path,
            anchor,
            normalized_path_anchors,
        ).relation
    except PathGroupCreationError:
        return BRANCH_RELATION_UNSUPPORTED_RELATION


def duplicate_key_for_predicate(predicate: PathGroupPredicate) -> dict[str, Any]:
    emit_through = predicate.emit_through
    key = {
        "group_kind": predicate.group_kind,
        "seed_startpoint": predicate.seed_path.startpoint,
        "seed_endpoint": predicate.seed_path.endpoint,
        "covered_seed_path_ids": sorted(predicate.covered_seed_path_ids),
        "from_set": list(predicate.from_set),
        "to_set": list(predicate.to_set),
        "emit_through_object_kind": (
            None if emit_through is None else emit_through.object_kind
        ),
        "emit_through_object_name": (
            None if emit_through is None else emit_through.object_name
        ),
        "no_through_fallback": predicate.no_through_fallback,
    }
    _validate_finite_json(key)
    return key


def is_exact_duplicate(
    left: PathGroupPredicate,
    right: PathGroupPredicate,
) -> bool:
    return duplicate_key_for_predicate(left) == duplicate_key_for_predicate(right)


def canonical_predicate_identity_json(predicate: PathGroupPredicate) -> str:
    payload = duplicate_key_for_predicate(predicate)
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def canonical_predicate_sha256_prefix(
    predicate: PathGroupPredicate,
    *,
    length: int = PREDICATE_HASH_HEX_CHARS,
) -> str:
    if not isinstance(length, int) or isinstance(length, bool):
        raise PathGroupCreationError("hash prefix length must be an integer")
    if length <= 0 or length > sha256().digest_size * 2:
        raise PathGroupCreationError("hash prefix length is out of range")
    canonical = canonical_predicate_identity_json(predicate)
    return sha256(canonical.encode("utf-8")).hexdigest()[:length]


def path_group_id_for_predicate(predicate: PathGroupPredicate) -> str:
    return PREDICATE_GROUP_ID_PREFIX + canonical_predicate_sha256_prefix(predicate)


def generated_group_name_for_predicate(predicate: PathGroupPredicate) -> str:
    return path_group_id_for_predicate(predicate)


def _build_group_for_seed(
    *,
    seed_path: _SeedPathEvidence,
    uncovered_seed_paths: Sequence[_SeedPathEvidence],
    anchors_by_path: Mapping[str, tuple[_ResolvedBranchAnchor, ...]],
    unusable_anchor_reasons_by_path: Mapping[str, tuple[str, ...]],
    seed_pool_metadata: SeedPoolMetadata,
    failing_seed_pool_path_ids: Sequence[str],
    max_group_width: int,
    branch_resolution_status_counts: Mapping[str, int],
    rejection_sample_limit: int,
    enable_object_fallback: bool,
    object_fanout_by_key: Mapping[str, int],
    object_fallback_high_fanout_threshold: int | None,
) -> _GroupBuildResult:
    seed_anchors = anchors_by_path.get(seed_path.path_id, ())
    if not seed_anchors:
        branch_status = _branch_attempt_status_without_usable_anchor(
            seed_path=seed_path,
            unusable_anchor_reasons_by_path=unusable_anchor_reasons_by_path,
            branch_resolution_status_counts=branch_resolution_status_counts,
        )
        if enable_object_fallback:
            fallback_result = _try_object_fallback_group_for_seed(
                seed_path=seed_path,
                uncovered_seed_paths=uncovered_seed_paths,
                seed_pool_metadata=seed_pool_metadata,
                failing_seed_pool_path_ids=failing_seed_pool_path_ids,
                max_group_width=max_group_width,
                branch_resolution_status_counts=branch_resolution_status_counts,
                rejection_sample_limit=rejection_sample_limit,
                branch_attempt_status=branch_status,
                object_fanout_by_key=object_fanout_by_key,
                object_fallback_high_fanout_threshold=(
                    object_fallback_high_fanout_threshold
                ),
            )
            if fallback_result is not None:
                return fallback_result
        return _GroupBuildResult(
            predicate=build_exact_seed_boundary_predicate(
                seed_path.record,
                seed_pool_metadata=seed_pool_metadata,
                failing_seed_pool_path_ids=failing_seed_pool_path_ids,
                max_group_width=max_group_width,
                branch_resolution_status_counts=branch_resolution_status_counts,
                debug_notes=("no_usable_branch_anchor",),
            ),
            anchor_evaluation=None,
            relation_counts={},
            branch_attempt_status=branch_status,
            evidence_source=EXACT_SEED_BOUNDARY_SOURCE,
        )
    evaluations = [
        _evaluate_anchor(
            seed_path=seed_path,
            anchor=anchor,
            uncovered_seed_paths=uncovered_seed_paths,
            anchors_by_path=anchors_by_path,
        )
        for anchor in seed_anchors
    ]
    relation_counts: dict[str, int] = {}
    for evaluation in evaluations:
        for relation, count in evaluation.relation_counts.items():
            relation_counts[relation] = relation_counts.get(relation, 0) + count
    companion_evaluations = [
        evaluation for evaluation in evaluations if evaluation.has_companion
    ]
    if not companion_evaluations:
        samples = _cap_rejections(
            [
                rejected
                for evaluation in evaluations[:1]
                for rejected in evaluation.rejected_paths
            ],
            rejection_sample_limit,
        )
        return _GroupBuildResult(
            predicate=build_exact_seed_boundary_predicate(
                seed_path.record,
                seed_pool_metadata=seed_pool_metadata,
                failing_seed_pool_path_ids=failing_seed_pool_path_ids,
                max_group_width=max_group_width,
                rejection_samples=samples,
                branch_resolution_status_counts=branch_resolution_status_counts,
                debug_notes=("no_branch_anchor_companion",),
            ),
            anchor_evaluation=None,
            relation_counts=relation_counts,
            branch_attempt_status=BRANCH_ATTEMPT_STATUS_BRANCH_NO_COMPANION_DECISIVE,
            evidence_source=EXACT_SEED_BOUNDARY_SOURCE,
        )
    chosen = min(companion_evaluations, key=_anchor_evaluation_sort_key)
    admission = admit_seed_paths_under_width_cap(
        seed_path=seed_path.record,
        proven_same_branch_paths=tuple(path.record for path in chosen.proven_paths),
        plausible_same_through_unknown_branch_paths=tuple(
            path.record for path in chosen.plausible_paths
        ),
        max_group_width=max_group_width,
    )
    rejection_samples = _cap_rejections(
        [*chosen.rejected_paths, *admission.rejected_paths],
        rejection_sample_limit,
    )
    if admission.should_emit_exact_seed_boundary_fallback:
        return _GroupBuildResult(
            predicate=build_exact_seed_boundary_predicate(
                seed_path.record,
                seed_pool_metadata=seed_pool_metadata,
                failing_seed_pool_path_ids=failing_seed_pool_path_ids,
                max_group_width=max_group_width,
                rejection_samples=rejection_samples,
                branch_resolution_status_counts=branch_resolution_status_counts,
                debug_notes=("width_cap_left_seed_without_companion",),
            ),
            anchor_evaluation=chosen,
            relation_counts=relation_counts,
            branch_attempt_status=BRANCH_ATTEMPT_STATUS_BRANCH_WIDTH_CAP_NO_COMPANION,
            evidence_source=EXACT_SEED_BOUNDARY_SOURCE,
        )
    return _GroupBuildResult(
        predicate=build_clustered_path_group_predicate(
            seed_path=seed_path.record,
            covered_seed_paths=admission.admitted_paths,
            match_anchor=chosen.anchor.match_anchor,
            emit_through=chosen.anchor.emit_through,
            seed_pool_metadata=seed_pool_metadata,
            failing_seed_pool_path_ids=failing_seed_pool_path_ids,
            max_group_width=max_group_width,
            rejection_samples=rejection_samples,
            resolver_status=chosen.anchor.emit_through.resolver_status,
            branch_extraction_source="RapidWright routed DCP",
            branch_resolution_status_counts=branch_resolution_status_counts,
            debug_notes=("branch_based_clustering",),
        ),
        anchor_evaluation=chosen,
        relation_counts=relation_counts,
        branch_attempt_status=BRANCH_ATTEMPT_STATUS_BRANCH_CLUSTER_CREATED,
        evidence_source=RAPIDWRIGHT_BRANCH_ANCHOR_SOURCE,
    )


def _try_object_fallback_group_for_seed(
    *,
    seed_path: _SeedPathEvidence,
    uncovered_seed_paths: Sequence[_SeedPathEvidence],
    seed_pool_metadata: SeedPoolMetadata,
    failing_seed_pool_path_ids: Sequence[str],
    max_group_width: int,
    branch_resolution_status_counts: Mapping[str, int],
    rejection_sample_limit: int,
    branch_attempt_status: str,
    object_fanout_by_key: Mapping[str, int],
    object_fallback_high_fanout_threshold: int | None,
) -> _GroupBuildResult:
    candidates = _object_fallback_candidates_for_seed(
        seed_path=seed_path,
        uncovered_seed_paths=uncovered_seed_paths,
        object_fanout_by_key=object_fanout_by_key,
        object_fallback_high_fanout_threshold=(
            object_fallback_high_fanout_threshold
        ),
    )
    usable_candidates = [candidate for candidate in candidates if candidate.usable]
    if not usable_candidates:
        fallback_evaluation = _ObjectFallbackEvaluation(
            attempted=True,
            status="no_valid_object_anchor",
            candidates=tuple(candidates),
        )
        return _GroupBuildResult(
            predicate=build_exact_seed_boundary_predicate(
                seed_path.record,
                seed_pool_metadata=seed_pool_metadata,
                failing_seed_pool_path_ids=failing_seed_pool_path_ids,
                max_group_width=max_group_width,
                branch_resolution_status_counts=branch_resolution_status_counts,
                debug_notes=(
                    "no_usable_branch_anchor",
                    "object_fallback_no_valid_anchor",
                ),
            ),
            anchor_evaluation=None,
            relation_counts={},
            branch_attempt_status=branch_attempt_status,
            evidence_source=EXACT_SEED_BOUNDARY_SOURCE,
            object_fallback_evaluation=fallback_evaluation,
        )

    chosen = min(usable_candidates, key=_object_fallback_sort_key)
    admission = _admit_object_fallback_paths_under_width_cap(
        seed_path=seed_path.record,
        companion_paths=tuple(
            path.record
            for path in _ranked_seed_evidence(chosen.covered_paths)
            if path.path_id != seed_path.path_id
        ),
        max_group_width=max_group_width,
    )
    fallback_evaluation = _ObjectFallbackEvaluation(
        attempted=True,
        status=(
            "width_cap_left_seed_without_companion"
            if admission.should_emit_exact_seed_boundary_fallback
            else "cluster_created"
        ),
        candidates=tuple(candidates),
        selected_candidate=chosen,
        width_rejected_paths=tuple(admission.rejected_paths),
    )
    rejection_samples = _cap_rejections(
        admission.rejected_paths,
        rejection_sample_limit,
    )
    if admission.should_emit_exact_seed_boundary_fallback:
        return _GroupBuildResult(
            predicate=build_exact_seed_boundary_predicate(
                seed_path.record,
                seed_pool_metadata=seed_pool_metadata,
                failing_seed_pool_path_ids=failing_seed_pool_path_ids,
                max_group_width=max_group_width,
                rejection_samples=rejection_samples,
                branch_resolution_status_counts=branch_resolution_status_counts,
                debug_notes=(
                    "no_usable_branch_anchor",
                    "object_fallback_width_cap_left_seed_without_companion",
                ),
            ),
            anchor_evaluation=None,
            relation_counts={},
            branch_attempt_status=branch_attempt_status,
            evidence_source=EXACT_SEED_BOUNDARY_SOURCE,
            object_fallback_evaluation=fallback_evaluation,
        )

    match_anchor = MatchAnchor(
        anchor_kind=ANCHOR_KIND_LOW_AMBIGUITY_VIVADO_OBJECT,
        resource_names=(chosen.object_key,),
        path_position_index=chosen.position_index,
    )
    emit_through = EmitThroughObject(
        object_kind=chosen.object_kind,
        object_name=chosen.object_name,
        resolver_status="resolved",
    )
    return _GroupBuildResult(
        predicate=build_clustered_path_group_predicate(
            seed_path=seed_path.record,
            covered_seed_paths=admission.admitted_paths,
            match_anchor=match_anchor,
            emit_through=emit_through,
            seed_pool_metadata=seed_pool_metadata,
            failing_seed_pool_path_ids=failing_seed_pool_path_ids,
            max_group_width=max_group_width,
            rejection_samples=rejection_samples,
            resolver_status="resolved",
            branch_extraction_source=LOW_AMBIGUITY_VIVADO_OBJECT_FALLBACK_SOURCE,
            branch_resolution_status_counts=branch_resolution_status_counts,
            debug_notes=(
                "no_usable_branch_anchor",
                LOW_AMBIGUITY_VIVADO_OBJECT_FALLBACK_SOURCE,
            ),
        ),
        anchor_evaluation=None,
        relation_counts={},
        branch_attempt_status=branch_attempt_status,
        evidence_source=LOW_AMBIGUITY_VIVADO_OBJECT_FALLBACK_SOURCE,
        object_fallback_evaluation=fallback_evaluation,
    )


def _object_fallback_candidates_for_seed(
    *,
    seed_path: _SeedPathEvidence,
    uncovered_seed_paths: Sequence[_SeedPathEvidence],
    object_fanout_by_key: Mapping[str, int],
    object_fallback_high_fanout_threshold: int | None,
) -> tuple[_ObjectFallbackCandidate, ...]:
    candidates: list[_ObjectFallbackCandidate] = []
    seen_keys: set[tuple[str, str]] = set()
    for object_kind, objects in (
        (EMIT_THROUGH_KIND_PIN, seed_path.ordered_pins),
        (EMIT_THROUGH_KIND_NET, seed_path.ordered_nets),
        (EMIT_THROUGH_KIND_CELL, seed_path.ordered_cells),
    ):
        middle = (len(objects) - 1) / 2.0 if objects else 0.0
        denominator = middle if middle > 0.0 else 1.0
        for index, object_name in enumerate(objects):
            key = (object_kind, object_name)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            covered = tuple(
                path
                for path in _ranked_seed_evidence(uncovered_seed_paths)
                if _path_contains_object(path, object_kind, object_name)
            )
            fanout = _object_fanout(object_kind, object_name, object_fanout_by_key)
            rejection_reason = classify_low_ambiguity_object_anchor(
                object_kind,
                object_name,
                fanout=fanout,
                high_fanout_threshold=object_fallback_high_fanout_threshold,
            )
            if rejection_reason is None and (
                len(covered) < 2
                or seed_path.path_id not in {path.path_id for path in covered}
            ):
                rejection_reason = REJECTION_REASON_INSUFFICIENT_OBJECT_COVERAGE
            candidates.append(
                _ObjectFallbackCandidate(
                    object_kind=object_kind,
                    object_name=object_name,
                    position_index=index,
                    middle_distance=abs(float(index) - middle) / denominator,
                    covered_paths=covered,
                    negative_slack_sum=sum(-path.record.slack for path in covered),
                    rejection_reason=rejection_reason,
                    fanout=fanout,
                )
            )
    return tuple(sorted(candidates, key=_object_fallback_candidate_diagnostic_sort_key))


def _admit_object_fallback_paths_under_width_cap(
    *,
    seed_path: SeedPathRecord,
    companion_paths: Sequence[SeedPathRecord],
    max_group_width: int,
) -> AdmissionResult:
    max_group_width = _positive_int(max_group_width, "max_group_width")
    admitted = [
        CoveredSeedPath.from_seed_path(
            seed_path,
            admission_reason=ADMISSION_REASON_SEED_ANCHOR,
            branch_overlap_status=BRANCH_OVERLAP_STATUS_SEED,
            emit_through_present=True,
        )
    ]
    rejected: list[RejectedSeedPath] = []
    seen_path_ids = {seed_path.path_id}
    for candidate in _ranked_seed_paths(companion_paths):
        if candidate.path_id in seen_path_ids:
            continue
        candidate_from_set = _canonical_string_set(
            [*(path.startpoint for path in admitted), candidate.startpoint],
            "from_set",
        )
        candidate_to_set = _canonical_string_set(
            [*(path.endpoint for path in admitted), candidate.endpoint],
            "to_set",
        )
        if len(candidate_from_set) * len(candidate_to_set) > max_group_width:
            rejected.append(
                RejectedSeedPath.from_seed_path(
                    candidate,
                    rejection_reason=REJECTION_REASON_WIDTH_LIMIT,
                    branch_overlap_status=(
                        BRANCH_OVERLAP_STATUS_LOW_AMBIGUITY_VIVADO_OBJECT
                    ),
                    emit_through_present=True,
                )
            )
            seen_path_ids.add(candidate.path_id)
            continue
        admitted.append(
            CoveredSeedPath.from_seed_path(
                candidate,
                admission_reason=(
                    ADMISSION_REASON_LOW_AMBIGUITY_VIVADO_OBJECT_OVERLAP
                ),
                branch_overlap_status=(
                    BRANCH_OVERLAP_STATUS_LOW_AMBIGUITY_VIVADO_OBJECT
                ),
                emit_through_present=True,
            )
        )
        seen_path_ids.add(candidate.path_id)
    return AdmissionResult(
        admitted_paths=tuple(admitted),
        rejected_paths=tuple(rejected),
        max_group_width=max_group_width,
    )


def classify_low_ambiguity_object_anchor(
    object_kind: str,
    object_name: str,
    *,
    fanout: int | None = None,
    high_fanout_threshold: int | None = LOW_AMBIGUITY_HIGH_FANOUT_THRESHOLD_DEFAULT,
) -> str | None:
    object_kind = _one_of(object_kind, _EMIT_THROUGH_KINDS, "object_kind")
    object_name = _non_empty_string(object_name, "object_name")
    if fanout is not None:
        fanout = _non_negative_int(fanout, "fanout")
    if high_fanout_threshold is not None:
        high_fanout_threshold = _positive_int(
            high_fanout_threshold,
            "high_fanout_threshold",
        )
    if _is_control_like_timing_object(object_kind, object_name):
        return REJECTION_REASON_CONTROL_LIKE_OBJECT
    if (
        fanout is not None
        and high_fanout_threshold is not None
        and fanout >= high_fanout_threshold
    ):
        return REJECTION_REASON_HIGH_FANOUT_OBJECT
    return None


def _is_control_like_timing_object(object_kind: str, object_name: str) -> bool:
    lower = object_name.lower()
    leaf = lower.rsplit("/", 1)[-1]
    tokens = {token for token in _timing_object_tokens(lower) if token}
    if object_kind == EMIT_THROUGH_KIND_PIN and leaf in {
        "c",
        "clk",
        "clock",
        "ce",
        "en",
        "enable",
        "rst",
        "reset",
        "r",
        "sr",
        "clr",
        "clear",
        "preset",
    }:
        return True
    if tokens & {
        "clk",
        "clock",
        "gclk",
        "aclk",
        "tck",
        "bufg",
        "rst",
        "reset",
        "resetn",
        "rstn",
        "areset",
        "aresetn",
        "srst",
        "nrst",
        "ce",
        "clken",
        "enable",
        "en",
        "global",
        "ctrl",
        "control",
    }:
        return True
    return "clock_enable" in lower or "clk_en" in lower


def _timing_object_tokens(value: str) -> list[str]:
    tokens: list[str] = []
    current: list[str] = []
    for character in value:
        if character.isalnum():
            current.append(character)
        else:
            if current:
                tokens.append("".join(current))
                current = []
    if current:
        tokens.append("".join(current))
    return tokens


def _object_fallback_sort_key(
    candidate: _ObjectFallbackCandidate,
) -> tuple[float, float, float, str]:
    return (
        -len(candidate.covered_paths),
        -candidate.negative_slack_sum,
        candidate.middle_distance,
        candidate.object_key,
    )


def _object_fallback_candidate_diagnostic_sort_key(
    candidate: _ObjectFallbackCandidate,
) -> tuple[int, int, str, int, str]:
    return (
        0 if candidate.usable else 1,
        _EMIT_THROUGH_KIND_SORT_INDEX[candidate.object_kind],
        candidate.object_name,
        candidate.position_index,
        candidate.rejection_reason or "",
    )


def _path_contains_object(
    path: _SeedPathEvidence,
    object_kind: str,
    object_name: str,
) -> bool:
    if object_kind == EMIT_THROUGH_KIND_PIN:
        return object_name in set(path.ordered_pins)
    if object_kind == EMIT_THROUGH_KIND_NET:
        return object_name in set(path.ordered_nets)
    if object_kind == EMIT_THROUGH_KIND_CELL:
        return object_name in set(path.ordered_cells)
    return False


def _object_fanout(
    object_kind: str,
    object_name: str,
    object_fanout_by_key: Mapping[str, int],
) -> int | None:
    for key in (f"{object_kind}:{object_name}", object_name):
        if key in object_fanout_by_key:
            return _non_negative_int(object_fanout_by_key[key], f"fanout[{key}]")
    return None


def _normalize_object_fanout_by_key(
    object_fanout_by_key: Mapping[str, int] | None,
) -> dict[str, int]:
    if object_fanout_by_key is None:
        return {}
    if not isinstance(object_fanout_by_key, Mapping):
        raise PathGroupCreationError("object_fanout_by_key must be an object")
    return {
        _non_empty_string(key, "object_fanout_by_key.key"): _non_negative_int(
            value,
            f"object_fanout_by_key[{key}]",
        )
        for key, value in sorted(
            object_fanout_by_key.items(),
            key=lambda item: str(item[0]),
        )
    }


def _branch_attempt_status_without_usable_anchor(
    *,
    seed_path: _SeedPathEvidence,
    unusable_anchor_reasons_by_path: Mapping[str, tuple[str, ...]],
    branch_resolution_status_counts: Mapping[str, int],
) -> str:
    reasons = unusable_anchor_reasons_by_path.get(seed_path.path_id, ())
    if any(
        reason
        in {
            UNUSABLE_ANCHOR_REASON_NO_EMIT_THROUGH_CANDIDATE,
            UNUSABLE_ANCHOR_REASON_EMIT_THROUGH_UNRESOLVED,
            UNUSABLE_ANCHOR_REASON_EMIT_THROUGH_AMBIGUOUS,
        }
        for reason in reasons
    ):
        return BRANCH_ATTEMPT_STATUS_BRANCH_EMIT_THROUGH_UNAVAILABLE
    if (
        not reasons
        and branch_resolution_status_counts.get("resolved", 0) == 0
        and branch_resolution_status_counts.get("unresolved", 0) > 0
    ):
        return BRANCH_ATTEMPT_STATUS_BRANCH_EVIDENCE_UNAVAILABLE
    return BRANCH_ATTEMPT_STATUS_BRANCH_NO_USABLE_ANCHOR


def _evaluate_anchor(
    *,
    seed_path: _SeedPathEvidence,
    anchor: _ResolvedBranchAnchor,
    uncovered_seed_paths: Sequence[_SeedPathEvidence],
    anchors_by_path: Mapping[str, tuple[_ResolvedBranchAnchor, ...]],
) -> _AnchorEvaluation:
    proven: list[_SeedPathEvidence] = []
    plausible: list[_SeedPathEvidence] = []
    rejected: list[RejectedSeedPath] = []
    relation_counts = {relation: 0 for relation in sorted(_BRANCH_RELATIONS)}
    for candidate in _ranked_seed_evidence(uncovered_seed_paths):
        if candidate.path_id == seed_path.path_id:
            continue
        classification = _classify_path_against_resolved_anchor(
            candidate,
            anchor,
            anchors_by_path.get(candidate.path_id, ()),
        )
        relation_counts[classification.relation] += 1
        if classification.relation == BRANCH_RELATION_CONTAINS_ANCHOR:
            proven.append(candidate)
        elif classification.relation == BRANCH_RELATION_SAME_THROUGH_UNKNOWN_BRANCH:
            plausible.append(candidate)
        else:
            rejected.append(
                RejectedSeedPath.from_seed_path(
                    candidate.record,
                    rejection_reason=_rejection_reason_for_relation(
                        classification.relation,
                    ),
                    emit_through_present=classification.emit_through_present,
                )
            )
    return _AnchorEvaluation(
        anchor=anchor,
        proven_paths=tuple(_ranked_seed_evidence(proven)),
        plausible_paths=tuple(_ranked_seed_evidence(plausible)),
        rejected_paths=tuple(rejected),
        relation_counts=relation_counts,
        proven_negative_slack_sum=sum(-path.record.slack for path in proven),
        plausible_negative_slack_sum=sum(-path.record.slack for path in plausible),
        middle_distance=_anchor_middle_distance(seed_path, anchor),
    )


def _classify_path_against_resolved_anchor(
    path: _SeedPathEvidence,
    anchor: _ResolvedBranchAnchor,
    path_anchors: Sequence[_ResolvedBranchAnchor],
) -> _RelationClassification:
    if not path.contains_emit_through(anchor.emit_through):
        return _RelationClassification(
            relation=BRANCH_RELATION_MISSING_THROUGH_OBJECT,
            emit_through_present=False,
        )
    if any(_same_anchor_identity(candidate, anchor) for candidate in path_anchors):
        return _RelationClassification(
            relation=BRANCH_RELATION_CONTAINS_ANCHOR,
            emit_through_present=True,
        )
    comparable = [
        candidate
        for candidate in path_anchors
        if candidate.emit_key == anchor.emit_key
        and candidate.anchor_kind == anchor.anchor_kind
    ]
    if comparable:
        return _RelationClassification(
            relation=BRANCH_RELATION_SAME_THROUGH_DEFINITE_DIFFERENT_BRANCH,
            emit_through_present=True,
        )
    return _RelationClassification(
        relation=BRANCH_RELATION_SAME_THROUGH_UNKNOWN_BRANCH,
        emit_through_present=True,
    )


def _path_group_artifact_entry(
    *,
    predicate: PathGroupPredicate,
    group_index: int,
    anchor_evaluation: _AnchorEvaluation | None,
    branch_attempt_status: str,
    evidence_source: str,
    object_fallback_evaluation: _ObjectFallbackEvaluation | None,
    rejection_sample_limit: int,
) -> dict[str, Any]:
    payload = predicate.to_dict()
    auto_group_name = f"{PG_AUTO_NAME_PREFIX}{group_index}"
    branch_attempt_status = _one_of(
        branch_attempt_status,
        _BRANCH_ATTEMPT_STATUSES,
        "branch_attempt_status",
    )
    evidence_source = _non_empty_string(evidence_source, "evidence_source")
    payload["predicate_group_id"] = predicate.group_id
    payload["predicate_group_name"] = predicate.generated_group_name
    payload["group_name"] = auto_group_name
    payload["generated_group_name"] = auto_group_name
    payload["group_index"] = group_index
    payload["evidence_source"] = evidence_source
    payload["branch_attempt_status"] = branch_attempt_status
    if anchor_evaluation is not None and (
        predicate.group_kind == GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER
    ):
        payload["chosen_anchor_tie_break_fields"] = (
            anchor_evaluation.tie_break_fields()
        )
        payload["classification_summary"] = dict(
            sorted(anchor_evaluation.relation_counts.items())
        )
    else:
        payload["chosen_anchor_tie_break_fields"] = None
        payload["classification_summary"] = None
    if object_fallback_evaluation is not None:
        payload["object_fallback_diagnostics"] = (
            object_fallback_evaluation.diagnostics(
                sample_limit=rejection_sample_limit,
            )
        )
        payload["chosen_object_fallback_tie_break_fields"] = (
            None
            if object_fallback_evaluation.selected_candidate is None
            else object_fallback_evaluation.selected_candidate.tie_break_fields()
        )
    else:
        payload["object_fallback_diagnostics"] = None
        payload["chosen_object_fallback_tie_break_fields"] = None
    _validate_finite_json(payload)
    return payload


def _anchor_evaluation_sort_key(
    evaluation: _AnchorEvaluation,
) -> tuple[float, float, float, float, float, str, str]:
    return (
        -len(evaluation.proven_paths),
        -evaluation.proven_negative_slack_sum,
        -len(evaluation.plausible_paths),
        -evaluation.plausible_negative_slack_sum,
        evaluation.middle_distance,
        evaluation.anchor.anchor_key,
        evaluation.anchor.anchor_instance_id,
    )


def _anchor_middle_distance(
    seed_path: _SeedPathEvidence,
    anchor: _ResolvedBranchAnchor,
) -> float:
    if seed_path.ordered_nets:
        middle = (len(seed_path.ordered_nets) - 1) / 2.0
    else:
        middle = 0.0
    return abs(float(anchor.segment_index) - middle)


def _same_anchor_identity(
    left: _ResolvedBranchAnchor,
    right: _ResolvedBranchAnchor,
) -> bool:
    return (
        left.anchor_key == right.anchor_key
        or left.resource_identity == right.resource_identity
    )


def _rejection_reason_for_relation(relation: str) -> str:
    if relation == BRANCH_RELATION_MISSING_THROUGH_OBJECT:
        return REJECTION_REASON_MISSING_THROUGH_OBJECT
    if relation == BRANCH_RELATION_SAME_THROUGH_DEFINITE_DIFFERENT_BRANCH:
        return REJECTION_REASON_SAME_THROUGH_DEFINITE_DIFFERENT_BRANCH
    return REJECTION_REASON_UNSUPPORTED_RELATION


def _cap_rejections(
    rejected_paths: Sequence[RejectedSeedPath],
    limit: int,
) -> tuple[RejectedSeedPath, ...]:
    if limit <= 0:
        return ()
    return tuple(rejected_paths[:limit])


def _validate_clustered_group(
    predicate: PathGroupPredicate,
    covered_paths: tuple[CoveredSeedPath, ...],
) -> None:
    if predicate.no_through_fallback:
        raise PathGroupCreationError("clustered groups cannot be through fallbacks")
    if len(covered_paths) < 2:
        raise PathGroupCreationError("clustered groups require at least two paths")
    if not isinstance(predicate.match_anchor, MatchAnchor):
        raise PathGroupCreationError("clustered groups require match_anchor")
    if not isinstance(predicate.emit_through, EmitThroughObject):
        raise PathGroupCreationError("clustered groups require emit_through")


def _validate_exact_seed_boundary_group(
    predicate: PathGroupPredicate,
    covered_paths: tuple[CoveredSeedPath, ...],
    from_set: tuple[str, ...],
    to_set: tuple[str, ...],
) -> None:
    if not predicate.no_through_fallback:
        raise PathGroupCreationError("fallback groups require no_through_fallback")
    if len(covered_paths) != 1:
        raise PathGroupCreationError("fallback groups must cover exactly one seed path")
    if covered_paths[0].path_id != predicate.seed_path.path_id:
        raise PathGroupCreationError("fallback groups must cover only the seed path")
    if from_set != (predicate.seed_path.startpoint,):
        raise PathGroupCreationError("fallback from_set must equal seed startpoint")
    if to_set != (predicate.seed_path.endpoint,):
        raise PathGroupCreationError("fallback to_set must equal seed endpoint")
    if predicate.match_anchor is not None:
        raise PathGroupCreationError("fallback groups must not have match_anchor")
    if predicate.emit_through is not None:
        raise PathGroupCreationError("fallback groups must not have emit_through")


def _validate_covered_seed_matches_seed_path(
    covered_seed_path: CoveredSeedPath,
    seed_path: SeedPathRecord,
) -> None:
    if covered_seed_path.rank != seed_path.rank:
        raise PathGroupCreationError("covered seed rank does not match seed path")
    if covered_seed_path.startpoint != seed_path.startpoint:
        raise PathGroupCreationError("covered seed startpoint does not match seed path")
    if covered_seed_path.endpoint != seed_path.endpoint:
        raise PathGroupCreationError("covered seed endpoint does not match seed path")


def _ranked_seed_paths(paths: Sequence[SeedPathRecord]) -> list[SeedPathRecord]:
    for index, path in enumerate(paths):
        if not isinstance(path, SeedPathRecord):
            raise PathGroupCreationError(
                f"candidate paths[{index}] must be a SeedPathRecord"
            )
    return sorted(paths, key=lambda path: (path.rank, path.path_id))


def _ranked_seed_evidence(
    paths: Sequence[_SeedPathEvidence],
) -> list[_SeedPathEvidence]:
    return sorted(paths, key=lambda path: (path.record.rank, path.path_id))


def _object_payload(value: Any, field: str) -> Mapping[str, Any]:
    if hasattr(value, "to_dict") and callable(value.to_dict):
        value = value.to_dict()
    return _mapping_value(value, field)


def _seed_path_evidence_from_seed_pool(
    seed_payload: Mapping[str, Any],
) -> tuple[_SeedPathEvidence, ...]:
    paths = []
    seen: set[str] = set()
    for index, path_value in enumerate(
        _sequence_value(seed_payload.get("paths"), "paths")
    ):
        path = _seed_path_evidence_from_path_payload(
            _mapping_value(path_value, f"paths[{index}]"),
            path_index=index,
        )
        if path.path_id in seen:
            raise PathGroupCreationError(f"duplicate seed path id: {path.path_id}")
        seen.add(path.path_id)
        if path.record.slack >= 0.0:
            raise PathGroupCreationError(
                f"failing seed path {path.path_id} has non-negative slack"
            )
        paths.append(path)
    return tuple(_ranked_seed_evidence(paths))


def _seed_path_evidence_from_path_payload(
    path: Mapping[str, Any],
    *,
    path_index: int,
) -> _SeedPathEvidence:
    rank = _positive_int(
        _first_present(path, ("path_rank", "rank"), f"paths[{path_index}].rank"),
        f"paths[{path_index}].rank",
    )
    path_id = _optional_non_empty_string(path.get("path_id"), "path_id")
    if path_id is None:
        path_id = f"seed_path_{rank:04d}"
    slack = _finite_float(
        _first_present(path, ("slack_ns", "slack"), f"paths[{path_index}].slack"),
        f"paths[{path_index}].slack",
    )
    startpoint = _non_empty_string(
        _first_present(
            path,
            ("timing_startpoint_pin", "startpoint", "seed_startpoint"),
            f"paths[{path_index}].startpoint",
        ),
        f"paths[{path_index}].startpoint",
    )
    endpoint = _non_empty_string(
        _first_present(
            path,
            ("timing_endpoint_pin", "endpoint", "seed_endpoint"),
            f"paths[{path_index}].endpoint",
        ),
        f"paths[{path_index}].endpoint",
    )
    return _SeedPathEvidence(
        record=SeedPathRecord(
            path_id=path_id,
            rank=rank,
            slack=slack,
            startpoint=startpoint,
            endpoint=endpoint,
        ),
        ordered_pins=tuple(_string_list(path.get("ordered_pins"), "ordered_pins")),
        ordered_cells=tuple(_string_list(path.get("ordered_cells"), "ordered_cells")),
        ordered_nets=tuple(_string_list(path.get("ordered_nets"), "ordered_nets")),
    )


def _seed_pool_metadata_from_payload(
    seed_payload: Mapping[str, Any],
    path_count: int,
) -> SeedPoolMetadata:
    query = _mapping_value(seed_payload.get("query", {}), "seed_pool.query")
    return SeedPoolMetadata(
        seed_pool_size=_non_negative_int(
            query.get("max_paths_requested", path_count),
            "seed_pool_size",
        ),
        seed_pool_nworst=_non_negative_int(
            query.get("nworst_requested", path_count),
            "seed_pool_nworst",
        ),
        failing_seed_count=_non_negative_int(
            query.get("failing_path_count", path_count),
            "failing_seed_count",
        ),
    )


def _resolved_anchors_from_payload(
    anchor_payload: Mapping[str, Any],
    seed_by_id: Mapping[str, _SeedPathEvidence],
) -> tuple[_ResolvedBranchAnchor, ...]:
    anchors = _sequence_value(anchor_payload.get("anchors"), "anchors")
    return _resolved_anchors_from_anchor_records(anchors, seed_by_id)


def _unusable_anchor_reasons_by_path(
    anchor_payload: Mapping[str, Any],
    seed_by_id: Mapping[str, _SeedPathEvidence],
) -> dict[str, tuple[str, ...]]:
    anchors = _sequence_value(anchor_payload.get("anchors"), "anchors")
    reasons_by_path: dict[str, list[str]] = {}
    for index, value in enumerate(anchors):
        anchor = _mapping_value(value, f"anchors[{index}]")
        if anchor.get("usable") is not False:
            continue
        path_id = _non_empty_string(anchor.get("path_id"), f"anchors[{index}].path_id")
        if path_id not in seed_by_id:
            raise PathGroupCreationError(f"anchor path_id not in seed pool: {path_id}")
        reason = _non_empty_string(
            anchor.get("unusable_reason"),
            f"anchors[{index}].unusable_reason",
        )
        reasons_by_path.setdefault(path_id, []).append(reason)
    return {
        path_id: tuple(sorted(reasons))
        for path_id, reasons in sorted(reasons_by_path.items())
    }


def _resolved_anchors_from_anchor_records(
    anchors: Sequence[Any],
    seed_by_id: Mapping[str, _SeedPathEvidence],
) -> tuple[_ResolvedBranchAnchor, ...]:
    result = [
        _resolved_anchor_from_payload(
            _mapping_value(anchor, f"anchors[{index}]"),
            index,
            seed_by_id,
        )
        for index, anchor in enumerate(anchors)
        if _mapping_value(anchor, f"anchors[{index}]").get("usable") is True
    ]
    return tuple(sorted(result, key=_resolved_anchor_sort_key))


def _resolved_anchor_from_payload(
    anchor: Mapping[str, Any],
    index: int,
    seed_by_id: Mapping[str, _SeedPathEvidence],
) -> _ResolvedBranchAnchor:
    if anchor.get("usable") is False:
        raise PathGroupCreationError("unusable anchors cannot be used for clustering")
    path_id = _non_empty_string(anchor.get("path_id"), f"anchors[{index}].path_id")
    seed_path = seed_by_id.get(path_id)
    if seed_path is None:
        raise PathGroupCreationError(f"anchor path_id not in seed pool: {path_id}")
    path_rank = _positive_int(
        anchor.get("path_rank"),
        f"anchors[{index}].path_rank",
    )
    if path_rank != seed_path.record.rank:
        raise PathGroupCreationError(f"anchor rank mismatch for {path_id}")
    anchor_kind = _non_empty_string(
        anchor.get("anchor_kind"),
        f"anchors[{index}].anchor_kind",
    )
    if anchor_kind not in _ANCHOR_KIND_SORT_INDEX:
        raise PathGroupCreationError(f"unsupported anchor kind: {anchor_kind}")
    match_payload = _mapping_value(
        anchor.get("match_anchor"),
        f"anchors[{index}].match_anchor",
    )
    match_anchor = MatchAnchor(
        anchor_kind=anchor_kind,
        resource_names=_string_list(
            match_payload.get("resource_names"),
            f"anchors[{index}].match_anchor.resource_names",
        ),
        net_name=anchor.get("net_name"),
        source_pin=anchor.get("source_pin"),
        sink_pin=anchor.get("sink_pin"),
        segment_index=anchor.get("segment_index"),
        path_position_index=anchor.get("segment_index"),
    )
    emit_payload = _mapping_value(
        anchor.get("emit_through"),
        f"anchors[{index}].emit_through",
    )
    object_kind = _one_of(
        emit_payload.get("object_kind"),
        _EMIT_THROUGH_KINDS,
        "emit_through.object_kind",
    )
    resolver_kind = emit_payload.get("resolver_kind") or emit_payload.get("getter")
    emit_through = EmitThroughObject(
        object_kind=object_kind,
        object_name=_non_empty_string(
            emit_payload.get("object_name"),
            "emit_through.object_name",
        ),
        resolver_kind=resolver_kind,
        resolver_status=emit_payload.get("resolver_status", "resolved"),
    )
    if emit_through.resolver_status != "resolved":
        raise PathGroupCreationError("usable anchor emit_through is not resolved")
    return _ResolvedBranchAnchor(
        anchor_instance_id=_non_empty_string(
            anchor.get("anchor_instance_id"),
            f"anchors[{index}].anchor_instance_id",
        ),
        anchor_key=_non_empty_string(
            anchor.get("anchor_key"),
            f"anchors[{index}].anchor_key",
        ),
        anchor_kind=anchor_kind,
        path_id=path_id,
        path_rank=path_rank,
        segment_index=_non_negative_int(
            anchor.get("segment_index"),
            f"anchors[{index}].segment_index",
        ),
        net_name=_non_empty_string(anchor.get("net_name"), f"anchors[{index}].net_name"),
        source_pin=_non_empty_string(
            anchor.get("source_pin"),
            f"anchors[{index}].source_pin",
        ),
        sink_pin=_non_empty_string(
            anchor.get("sink_pin"),
            f"anchors[{index}].sink_pin",
        ),
        match_anchor=match_anchor,
        emit_through=emit_through,
        branch_pip_count=_positive_int(
            anchor.get("branch_pip_count"),
            f"anchors[{index}].branch_pip_count",
        ),
        branch_node_count=_non_negative_int(
            anchor.get("branch_node_count"),
            f"anchors[{index}].branch_node_count",
        ),
        net_pip_count=_positive_int(
            anchor.get("net_pip_count"),
            f"anchors[{index}].net_pip_count",
        ),
        source_order=index,
    )


def _classification_seed_for_anchor(anchor: Mapping[str, Any]) -> _SeedPathEvidence:
    path_id = _non_empty_string(anchor.get("path_id"), "anchor.path_id")
    rank = _positive_int(anchor.get("path_rank"), "anchor.path_rank")
    return _SeedPathEvidence(
        record=SeedPathRecord(
            path_id=path_id,
            rank=rank,
            slack=-1.0,
            startpoint=f"{path_id}/START",
            endpoint=f"{path_id}/END",
        ),
        ordered_pins=(),
        ordered_cells=(),
        ordered_nets=(),
    )


def _resolved_anchor_sort_key(
    anchor: _ResolvedBranchAnchor,
) -> tuple[int, str, int, int, str, str]:
    return (
        anchor.path_rank,
        anchor.path_id,
        anchor.segment_index,
        _ANCHOR_KIND_SORT_INDEX[anchor.anchor_kind],
        anchor.anchor_key,
        anchor.anchor_instance_id,
    )


def _anchors_by_path(
    anchors: Sequence[_ResolvedBranchAnchor],
) -> dict[str, tuple[_ResolvedBranchAnchor, ...]]:
    result: dict[str, list[_ResolvedBranchAnchor]] = {}
    for anchor in anchors:
        result.setdefault(anchor.path_id, []).append(anchor)
    return {
        path_id: tuple(sorted(path_anchors, key=_resolved_anchor_sort_key))
        for path_id, path_anchors in result.items()
    }


def _branch_resolution_status_counts(
    anchor_payload: Mapping[str, Any],
) -> dict[str, int]:
    metadata = _mapping_value(
        anchor_payload.get("branch_extraction_metadata", {}),
        "branch_extraction_metadata",
    )
    result: dict[str, int] = {}
    resolved = metadata.get("resolved_segment_count")
    unresolved = metadata.get("unresolved_segment_count")
    if resolved is not None:
        result["resolved"] = _non_negative_int(resolved, "resolved_segment_count")
    if unresolved is not None:
        result["unresolved"] = _non_negative_int(
            unresolved,
            "unresolved_segment_count",
        )
    return result


def _first_present(
    mapping: Mapping[str, Any],
    keys: Sequence[str],
    field: str,
) -> Any:
    for key in keys:
        if key in mapping and mapping[key] is not None:
            return mapping[key]
    raise PathGroupCreationError(f"{field} is required")


def _canonical_count_mapping(value: Mapping[str, int], field: str) -> dict[str, int]:
    if not isinstance(value, Mapping):
        raise PathGroupCreationError(f"{field} must be an object")
    result: dict[str, int] = {}
    for key, item in sorted(value.items()):
        result[_non_empty_string(key, f"{field}.key")] = _non_negative_int(
            item,
            f"{field}.{key}",
        )
    return result


def _optional_canonical_string_set(
    value: Sequence[str] | None,
    field: str,
) -> tuple[str, ...] | None:
    if value is None:
        return None
    return tuple(_canonical_string_set(value, field))


def _canonical_string_set(value: Sequence[str] | Any, field: str) -> list[str]:
    if isinstance(value, (str, bytes, bytearray)):
        raise PathGroupCreationError(f"{field} must be a sequence of strings")
    try:
        strings = list(value)
    except TypeError as exc:
        raise PathGroupCreationError(f"{field} must be a sequence of strings") from exc
    return sorted({_non_empty_string(item, field) for item in strings})


def _string_list(value: Sequence[str], field: str) -> list[str]:
    if isinstance(value, (str, bytes, bytearray)):
        raise PathGroupCreationError(f"{field} must be a sequence of strings")
    try:
        raw_items = list(value)
    except TypeError as exc:
        raise PathGroupCreationError(f"{field} must be a sequence of strings") from exc
    return [_non_empty_string(item, field) for item in raw_items]


def _mapping_value(value: Any, field: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise PathGroupCreationError(f"{field} must be an object")
    return value


def _sequence_value(value: Any, field: str) -> Sequence[Any]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise PathGroupCreationError(f"{field} must be a list")
    return value


def _one_of(value: Any, allowed: set[str], field: str) -> str:
    value = _non_empty_string(value, field)
    if value not in allowed:
        allowed_values = ", ".join(sorted(allowed))
        raise PathGroupCreationError(f"{field} must be one of: {allowed_values}")
    return value


def _non_empty_string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PathGroupCreationError(f"{field} must be a non-empty string")
    return value.strip()


def _optional_non_empty_string(value: Any, field: str) -> str | None:
    if value is None:
        return None
    return _non_empty_string(value, field)


def _positive_int(value: Any, field: str) -> int:
    result = _integer(value, field)
    if result <= 0:
        raise PathGroupCreationError(f"{field} must be positive")
    return result


def _non_negative_int(value: Any, field: str) -> int:
    result = _integer(value, field)
    if result < 0:
        raise PathGroupCreationError(f"{field} must be non-negative")
    return result


def _optional_non_negative_int(value: Any, field: str) -> int | None:
    if value is None:
        return None
    return _non_negative_int(value, field)


def _integer(value: Any, field: str) -> int:
    if isinstance(value, bool) or value is None:
        raise PathGroupCreationError(f"{field} must be an integer")
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise PathGroupCreationError(f"{field} must be an integer") from exc
    if float(result) != _finite_float(value, field):
        raise PathGroupCreationError(f"{field} must be an integer")
    return result


def _finite_float(value: Any, field: str) -> float:
    if isinstance(value, bool) or value is None:
        raise PathGroupCreationError(f"{field} must be a finite number")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise PathGroupCreationError(f"{field} must be a finite number") from exc
    if not math.isfinite(result):
        raise PathGroupCreationError(f"{field} must be finite")
    return result


def _validate_finite_json(value: Any, *, path: str = "$") -> None:
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return
    if isinstance(value, int):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise PathGroupCreationError(f"{path} must be finite")
        return
    if isinstance(value, Mapping):
        for key, item in value.items():
            if not isinstance(key, str):
                raise PathGroupCreationError(f"{path} contains a non-string key")
            _validate_finite_json(item, path=f"{path}.{key}")
        return
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        for index, item in enumerate(value):
            _validate_finite_json(item, path=f"{path}[{index}]")
        return
    raise PathGroupCreationError(
        f"{path} contains unsupported JSON value type {type(value).__name__}"
    )


def _set_if_not_none(mapping: dict[str, Any], key: str, value: Any) -> None:
    if value is not None:
        mapping[key] = value


def _json_copy(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _json_copy(item) for key, item in value.items()}
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [_json_copy(item) for item in value]
    return value


__all__ = [
    "ADMISSION_REASON_LOW_AMBIGUITY_VIVADO_OBJECT_OVERLAP",
    "ADMISSION_REASON_PLAUSIBLE_SAME_THROUGH_UNKNOWN_BRANCH",
    "ADMISSION_REASON_PROVEN_BRANCH_OVERLAP",
    "ADMISSION_REASON_SEED_ANCHOR",
    "BRANCH_OVERLAP_STATUS_CONTAINS_ANCHOR",
    "BRANCH_OVERLAP_STATUS_LOW_AMBIGUITY_VIVADO_OBJECT",
    "BRANCH_OVERLAP_STATUS_SAME_THROUGH_UNKNOWN_BRANCH",
    "BRANCH_OVERLAP_STATUS_SEED",
    "BRANCH_ATTEMPT_STATUS_BRANCH_CLUSTER_CREATED",
    "BRANCH_ATTEMPT_STATUS_BRANCH_EMIT_THROUGH_UNAVAILABLE",
    "BRANCH_ATTEMPT_STATUS_BRANCH_EVIDENCE_UNAVAILABLE",
    "BRANCH_ATTEMPT_STATUS_BRANCH_NO_COMPANION_DECISIVE",
    "BRANCH_ATTEMPT_STATUS_BRANCH_NO_USABLE_ANCHOR",
    "BRANCH_ATTEMPT_STATUS_BRANCH_WIDTH_CAP_NO_COMPANION",
    "BRANCH_RELATION_CONTAINS_ANCHOR",
    "BRANCH_RELATION_MISSING_THROUGH_OBJECT",
    "BRANCH_RELATION_SAME_THROUGH_DEFINITE_DIFFERENT_BRANCH",
    "BRANCH_RELATION_SAME_THROUGH_UNKNOWN_BRANCH",
    "BRANCH_RELATION_UNSUPPORTED_RELATION",
    "ANCHOR_KIND_BRANCH_SIGNATURE",
    "ANCHOR_KIND_LOW_AMBIGUITY_VIVADO_OBJECT",
    "ANCHOR_KIND_NET_SEGMENT",
    "ANCHOR_KIND_NODE",
    "ANCHOR_KIND_PIP",
    "EMIT_THROUGH_KIND_CELL",
    "EMIT_THROUGH_KIND_NET",
    "EMIT_THROUGH_KIND_PIN",
    "GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER",
    "GROUP_KIND_EXACT_SEED_BOUNDARY",
    "LOW_AMBIGUITY_HIGH_FANOUT_THRESHOLD_DEFAULT",
    "MAX_GROUP_WIDTH",
    "N_GROUPS",
    "PATH_GROUP_BRANCH_CLUSTERING_SCHEMA",
    "PATH_GROUP_BRANCH_CLUSTERS_ARTIFACT",
    "PATH_GROUP_OBJECT_FALLBACK_CLUSTERING_SCHEMA",
    "PATH_GROUP_OBJECT_FALLBACK_CLUSTERS_ARTIFACT",
    "PG_AUTO_NAME_PREFIX",
    "PREDICATE_GROUP_ID_PREFIX",
    "PREDICATE_HASH_HEX_CHARS",
    "REJECTION_REASON_CONTROL_LIKE_OBJECT",
    "REJECTION_REASON_HIGH_FANOUT_OBJECT",
    "REJECTION_REASON_INSUFFICIENT_OBJECT_COVERAGE",
    "REJECTION_REASON_MISSING_THROUGH_OBJECT",
    "REJECTION_REASON_SAME_THROUGH_DEFINITE_DIFFERENT_BRANCH",
    "REJECTION_REASON_UNSUPPORTED_RELATION",
    "REJECTION_REASON_WIDTH_LIMIT",
    "UNUSABLE_ANCHOR_REASON_EMIT_THROUGH_AMBIGUOUS",
    "UNUSABLE_ANCHOR_REASON_EMIT_THROUGH_UNRESOLVED",
    "UNUSABLE_ANCHOR_REASON_MISSING_BRANCH_RESOURCES",
    "UNUSABLE_ANCHOR_REASON_NO_EMIT_THROUGH_CANDIDATE",
    "UNUSABLE_ANCHOR_REASON_UNSUPPORTED_ANCHOR_KIND",
    "AdmissionResult",
    "CoveredSeedPath",
    "EmitThroughObject",
    "MatchAnchor",
    "PathGroupCreationError",
    "PathGroupBranchClustering",
    "PathGroupPredicate",
    "RejectedSeedPath",
    "SeedPathRecord",
    "SeedPoolMetadata",
    "admit_seed_paths_under_width_cap",
    "build_branch_based_path_groups",
    "build_clustered_path_group_predicate",
    "build_exact_seed_boundary_predicate",
    "build_group_for_seed",
    "build_path_groups_with_object_fallback",
    "canonical_predicate_identity_json",
    "canonical_predicate_sha256_prefix",
    "classify_path_against_anchor",
    "classify_low_ambiguity_object_anchor",
    "duplicate_key_for_predicate",
    "generated_group_name_for_predicate",
    "is_exact_duplicate",
    "path_group_id_for_predicate",
]
