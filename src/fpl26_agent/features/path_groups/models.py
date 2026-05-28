from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from fpl26_agent.features.path_groups.validation import (
    PathGroupCreationError,
    _canonical_count_mapping,
    _canonical_string_set,
    _finite_float,
    _json_copy,
    _non_empty_string,
    _non_negative_int,
    _one_of,
    _optional_canonical_string_set,
    _optional_non_empty_string,
    _optional_non_negative_int,
    _positive_int,
    _set_if_not_none,
    _string_list,
    _validate_finite_json,
)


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
        from fpl26_agent.features.path_groups.serialization import (
            path_group_id_for_predicate,
        )

        group_id = path_group_id_for_predicate(self)
        object.__setattr__(self, "group_id", group_id)
        object.__setattr__(self, "generated_group_name", group_id)

    @property
    def covered_seed_count(self) -> int:
        return len(self.covered_seed_paths)

    def duplicate_key(self) -> dict[str, Any]:
        from fpl26_agent.features.path_groups.serialization import (
            duplicate_key_for_predicate,
        )

        return duplicate_key_for_predicate(self)

    def canonical_identity_json(self) -> str:
        from fpl26_agent.features.path_groups.serialization import (
            canonical_predicate_identity_json,
        )

        return canonical_predicate_identity_json(self)

    def canonical_sha256_prefix(self) -> str:
        from fpl26_agent.features.path_groups.serialization import (
            canonical_predicate_sha256_prefix,
        )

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

__all__ = [
    "ADMISSION_REASON_LOW_AMBIGUITY_VIVADO_OBJECT_OVERLAP",
    "ADMISSION_REASON_PLAUSIBLE_SAME_THROUGH_UNKNOWN_BRANCH",
    "ADMISSION_REASON_PROVEN_BRANCH_OVERLAP",
    "ADMISSION_REASON_SEED_ANCHOR",
    "ANCHOR_KIND_BRANCH_SIGNATURE",
    "ANCHOR_KIND_LOW_AMBIGUITY_VIVADO_OBJECT",
    "ANCHOR_KIND_NET_SEGMENT",
    "ANCHOR_KIND_NODE",
    "ANCHOR_KIND_PIP",
    "BRANCH_ATTEMPT_STATUS_BRANCH_CLUSTER_CREATED",
    "BRANCH_ATTEMPT_STATUS_BRANCH_EMIT_THROUGH_UNAVAILABLE",
    "BRANCH_ATTEMPT_STATUS_BRANCH_EVIDENCE_UNAVAILABLE",
    "BRANCH_ATTEMPT_STATUS_BRANCH_NO_COMPANION_DECISIVE",
    "BRANCH_ATTEMPT_STATUS_BRANCH_NO_USABLE_ANCHOR",
    "BRANCH_ATTEMPT_STATUS_BRANCH_WIDTH_CAP_NO_COMPANION",
    "BRANCH_OVERLAP_STATUS_CONTAINS_ANCHOR",
    "BRANCH_OVERLAP_STATUS_LOW_AMBIGUITY_VIVADO_OBJECT",
    "BRANCH_OVERLAP_STATUS_SAME_THROUGH_UNKNOWN_BRANCH",
    "BRANCH_OVERLAP_STATUS_SEED",
    "BRANCH_RELATION_CONTAINS_ANCHOR",
    "BRANCH_RELATION_MISSING_THROUGH_OBJECT",
    "BRANCH_RELATION_SAME_THROUGH_DEFINITE_DIFFERENT_BRANCH",
    "BRANCH_RELATION_SAME_THROUGH_UNKNOWN_BRANCH",
    "BRANCH_RELATION_UNSUPPORTED_RELATION",
    "EMIT_THROUGH_KIND_CELL",
    "EMIT_THROUGH_KIND_NET",
    "EMIT_THROUGH_KIND_PIN",
    "EXACT_SEED_BOUNDARY_SOURCE",
    "GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER",
    "GROUP_KIND_EXACT_SEED_BOUNDARY",
    "LOW_AMBIGUITY_HIGH_FANOUT_THRESHOLD_DEFAULT",
    "LOW_AMBIGUITY_VIVADO_OBJECT_FALLBACK_SOURCE",
    "MAX_GROUP_WIDTH",
    "N_GROUPS",
    "PATH_GROUP_BRANCH_CLUSTERING_SCHEMA",
    "PATH_GROUP_BRANCH_CLUSTERS_ARTIFACT",
    "PATH_GROUP_OBJECT_FALLBACK_CLUSTERING_SCHEMA",
    "PATH_GROUP_OBJECT_FALLBACK_CLUSTERS_ARTIFACT",
    "PG_AUTO_NAME_PREFIX",
    "PREDICATE_GROUP_ID_PREFIX",
    "PREDICATE_HASH_HEX_CHARS",
    "RAPIDWRIGHT_BRANCH_ANCHOR_SOURCE",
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
    "PathGroupBranchClustering",
    "PathGroupCreationError",
    "PathGroupPredicate",
    "RejectedSeedPath",
    "SeedPathRecord",
    "SeedPoolMetadata",
]
