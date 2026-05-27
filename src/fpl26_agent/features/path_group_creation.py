from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from hashlib import sha256
from typing import Any

from fpl26_agent.features.contracts import (
    CANDIDATE_GROUP_ID_PREFIX,
    SELECTOR_HASH_HEX_CHARS,
)


GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER = "critical_path_branch_cluster"
GROUP_KIND_EXACT_SEED_BOUNDARY = "exact_seed_boundary"

EMIT_THROUGH_KIND_NET = "net"
EMIT_THROUGH_KIND_PIN = "pin"
EMIT_THROUGH_KIND_CELL = "cell"

ADMISSION_REASON_SEED_ANCHOR = "seed_anchor"
ADMISSION_REASON_PROVEN_BRANCH_OVERLAP = "proven_branch_overlap"
ADMISSION_REASON_PLAUSIBLE_SAME_THROUGH_UNKNOWN_BRANCH = (
    "plausible_same_through_unknown_branch"
)

BRANCH_OVERLAP_STATUS_SEED = "seed"
BRANCH_OVERLAP_STATUS_CONTAINS_ANCHOR = "contains_anchor"
BRANCH_OVERLAP_STATUS_SAME_THROUGH_UNKNOWN_BRANCH = (
    "same_through_unknown_branch"
)

REJECTION_REASON_MISSING_THROUGH_OBJECT = "missing_through_object"
REJECTION_REASON_SAME_THROUGH_DEFINITE_DIFFERENT_BRANCH = (
    "same_through_definite_different_branch"
)
REJECTION_REASON_WIDTH_LIMIT = "width_limit"
REJECTION_REASON_UNSUPPORTED_RELATION = "unsupported_relation"

MAX_GROUP_WIDTH = 512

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
}
_BRANCH_OVERLAP_STATUSES = {
    BRANCH_OVERLAP_STATUS_SEED,
    BRANCH_OVERLAP_STATUS_CONTAINS_ANCHOR,
    BRANCH_OVERLAP_STATUS_SAME_THROUGH_UNKNOWN_BRANCH,
}
_REJECTION_REASONS = {
    REJECTION_REASON_MISSING_THROUGH_OBJECT,
    REJECTION_REASON_SAME_THROUGH_DEFINITE_DIFFERENT_BRANCH,
    REJECTION_REASON_WIDTH_LIMIT,
    REJECTION_REASON_UNSUPPORTED_RELATION,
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
    length: int = SELECTOR_HASH_HEX_CHARS,
) -> str:
    if not isinstance(length, int) or isinstance(length, bool):
        raise PathGroupCreationError("hash prefix length must be an integer")
    if length <= 0 or length > sha256().digest_size * 2:
        raise PathGroupCreationError("hash prefix length is out of range")
    canonical = canonical_predicate_identity_json(predicate)
    return sha256(canonical.encode("utf-8")).hexdigest()[:length]


def path_group_id_for_predicate(predicate: PathGroupPredicate) -> str:
    return CANDIDATE_GROUP_ID_PREFIX + canonical_predicate_sha256_prefix(predicate)


def generated_group_name_for_predicate(predicate: PathGroupPredicate) -> str:
    return path_group_id_for_predicate(predicate)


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


__all__ = [
    "ADMISSION_REASON_PLAUSIBLE_SAME_THROUGH_UNKNOWN_BRANCH",
    "ADMISSION_REASON_PROVEN_BRANCH_OVERLAP",
    "ADMISSION_REASON_SEED_ANCHOR",
    "BRANCH_OVERLAP_STATUS_CONTAINS_ANCHOR",
    "BRANCH_OVERLAP_STATUS_SAME_THROUGH_UNKNOWN_BRANCH",
    "BRANCH_OVERLAP_STATUS_SEED",
    "EMIT_THROUGH_KIND_CELL",
    "EMIT_THROUGH_KIND_NET",
    "EMIT_THROUGH_KIND_PIN",
    "GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER",
    "GROUP_KIND_EXACT_SEED_BOUNDARY",
    "MAX_GROUP_WIDTH",
    "REJECTION_REASON_MISSING_THROUGH_OBJECT",
    "REJECTION_REASON_SAME_THROUGH_DEFINITE_DIFFERENT_BRANCH",
    "REJECTION_REASON_UNSUPPORTED_RELATION",
    "REJECTION_REASON_WIDTH_LIMIT",
    "AdmissionResult",
    "CoveredSeedPath",
    "EmitThroughObject",
    "MatchAnchor",
    "PathGroupCreationError",
    "PathGroupPredicate",
    "RejectedSeedPath",
    "SeedPathRecord",
    "SeedPoolMetadata",
    "admit_seed_paths_under_width_cap",
    "build_clustered_path_group_predicate",
    "build_exact_seed_boundary_predicate",
    "canonical_predicate_identity_json",
    "canonical_predicate_sha256_prefix",
    "duplicate_key_for_predicate",
    "generated_group_name_for_predicate",
    "is_exact_duplicate",
    "path_group_id_for_predicate",
]
