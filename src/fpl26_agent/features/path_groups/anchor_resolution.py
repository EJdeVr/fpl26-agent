from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from fpl26_agent.features.path_group_branch_extraction import (
    BRANCH_STATUS_RESOLVED,
    PATH_GROUP_BRANCH_EXTRACTION_SCHEMA,
    PathGroupBranchExtractionReport,
)
from fpl26_agent.features.path_groups.anchor_candidates import (
    ANCHOR_KIND_SORT_INDEX,
    EMIT_THROUGH_CANDIDATE_POLICY,
    GETTER_BY_OBJECT_KIND,
    BranchAnchorCandidate,
    EmitThroughCandidate,
    PathGroupAnchorResolutionError,
    _anchor_instance_id,
    _anchor_sort_key,
    _branch_report_payload,
    _branch_signature,
    _emit_through_candidates_for_segment,
    _finite_float,
    _json_copy,
    _mapping,
    _net_segment_resource_name,
    _non_empty_string,
    _non_negative_int,
    _positive_int,
    _reject_non_finite_numbers,
    _seed_pool_payload,
    _sequence,
    _string_sequence,
)
from fpl26_agent.features.path_groups.anchor_diagnostics import (
    _branch_extraction_metadata,
    _lazy_path_group_artifact_entry,
    _seed_pool_metadata,
    build_overlap_index_diagnostics,
)
from fpl26_agent.features.path_groups.clustering import (
    admit_seed_paths_under_width_cap,
    build_clustered_path_group_predicate,
    build_exact_seed_boundary_predicate,
)
from fpl26_agent.features.path_groups.models import (
    ANCHOR_KIND_BRANCH_SIGNATURE,
    ANCHOR_KIND_NET_SEGMENT,
    ANCHOR_KIND_NODE,
    ANCHOR_KIND_PIP,
    BRANCH_ATTEMPT_STATUS_BRANCH_CLUSTER_CREATED,
    BRANCH_ATTEMPT_STATUS_BRANCH_NO_COMPANION_DECISIVE,
    BRANCH_ATTEMPT_STATUS_BRANCH_NO_USABLE_ANCHOR,
    BRANCH_ATTEMPT_STATUS_BRANCH_WIDTH_CAP_NO_COMPANION,
    BRANCH_RELATION_CONTAINS_ANCHOR,
    BRANCH_RELATION_MISSING_THROUGH_OBJECT,
    BRANCH_RELATION_SAME_THROUGH_DEFINITE_DIFFERENT_BRANCH,
    BRANCH_RELATION_SAME_THROUGH_UNKNOWN_BRANCH,
    EXACT_SEED_BOUNDARY_SOURCE,
    EmitThroughObject,
    GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
    MAX_GROUP_WIDTH,
    N_GROUPS,
    PATH_GROUP_GENERATED_SPECS_SCHEMA,
    PATH_GROUP_GENERATED_SPECS_SOURCE,
    RAPIDWRIGHT_BRANCH_ANCHOR_SOURCE,
    PathGroupBranchClustering,
    PathGroupPredicate,
    RejectedSeedPath,
    SeedPathRecord,
    SeedPoolMetadata,
    UNUSABLE_ANCHOR_REASON_MISSING_BRANCH_RESOURCES as UNUSABLE_REASON_MISSING_BRANCH_RESOURCES,
    UNUSABLE_ANCHOR_REASON_NO_EMIT_THROUGH_CANDIDATE as UNUSABLE_REASON_NO_EMIT_THROUGH_CANDIDATE,
    UNUSABLE_ANCHOR_REASON_UNSUPPORTED_ANCHOR_KIND as UNUSABLE_REASON_UNSUPPORTED_ANCHOR_KIND,
)
from fpl26_agent.features.vivado_timing import VivadoPathGroupSeedPoolExport


PATH_GROUP_OVERLAP_INDEX_DIAGNOSTICS_SCHEMA = (
    "path_group_overlap_index_diagnostics_v1"
)
PATH_GROUP_OVERLAP_INDEX_DIAGNOSTICS_SOURCE = (
    "timing truth seed pool + RapidWright branch extraction + Python "
    "resource-overlap indexing"
)
PATH_GROUP_OVERLAP_INDEX_DIAGNOSTICS_ARTIFACT = (
    "path_group_overlap_index_diagnostics.json"
)

RESOURCE_OVERLAP_INDEX_SCHEMA = "path_group_resource_overlap_index_v1"
RESOURCE_OVERLAP_INDEX_SOURCE = (
    "timing truth seed pool + RapidWright branch extraction + routed-resource "
    "overlap index"
)
LAZY_ANCHOR_RESOLUTION_SOURCE = (
    "timing truth seed pool + RapidWright branch extraction + "
    "resource-overlap indexed Python clustering"
)
_MAX_SELECTED_EMIT_THROUGH_CANDIDATES = 5


@dataclass(frozen=True)
class LazyPathGroupResolutionResult:
    anchor_resolution: PathGroupBranchAnchorResolution
    path_group_clustering: PathGroupBranchClustering


@dataclass(frozen=True)
class PathGroupBranchAnchorResolution:
    payload: Mapping[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return _json_copy(self.payload)

    @property
    def anchor_count(self) -> int:
        return _non_negative_int(self.payload.get("anchor_count"), "anchor_count")

    @property
    def usable_anchor_count(self) -> int:
        return _non_negative_int(
            self.payload.get("usable_anchor_count"),
            "usable_anchor_count",
        )


@dataclass(frozen=True)
class _LazySeedPath:
    record: SeedPathRecord
    ordered_pins: frozenset[str]
    ordered_nets: frozenset[str]
    ordered_cells: frozenset[str]


@dataclass(frozen=True, order=True)
class _ResourceKey:
    kind: str
    name: str

    @property
    def anchor_key(self) -> str:
        return f"{self.kind}:{self.name}"

    def to_dict(self) -> dict[str, str]:
        return {
            "resource_kind": self.kind,
            "resource_name": self.name,
            "resource_key": self.anchor_key,
        }


@dataclass(frozen=True)
class _EmitThroughHandle:
    object_kind: str
    object_name: str
    candidate_source: str
    preference_rank: int

    @property
    def object_key(self) -> tuple[str, str]:
        return (self.object_kind, self.object_name)

    def to_dict(self) -> dict[str, Any]:
        return {
            "object_kind": self.object_kind,
            "object_name": self.object_name,
            "getter": GETTER_BY_OBJECT_KIND[self.object_kind],
            "candidate_source": self.candidate_source,
            "preference_rank": self.preference_rank,
        }


@dataclass(frozen=True)
class _IndexedSegment:
    path_id: str
    path_rank: int
    segment_index: int
    net_name: str
    source_pin: str
    sink_pin: str
    branch_pip_names: tuple[str, ...]
    branch_node_names: tuple[str, ...]
    branch_pip_count: int
    branch_node_count: int
    net_pip_count: int
    emit_through_candidates: tuple[_EmitThroughHandle, ...]

    def to_anchor(self, resource: _ResourceKey, resource_order: int) -> BranchAnchorCandidate:
        instance_id = _anchor_instance_id(
            path_id=self.path_id,
            segment_index=self.segment_index,
            anchor_kind=resource.kind,
            resource_name=resource.name,
            resource_order=resource_order,
        )
        candidates = tuple(
            EmitThroughCandidate(
                anchor_instance_id=instance_id,
                object_kind=handle.object_kind,
                object_name=handle.object_name,
                getter=GETTER_BY_OBJECT_KIND[handle.object_kind],
                preference_rank=handle.preference_rank,
                candidate_source=handle.candidate_source,
            )
            for handle in self.emit_through_candidates
        )
        return BranchAnchorCandidate(
            anchor_instance_id=instance_id,
            anchor_key=resource.anchor_key,
            anchor_kind=resource.kind,
            path_id=self.path_id,
            path_rank=self.path_rank,
            segment_index=self.segment_index,
            net_name=self.net_name,
            source_pin=self.source_pin,
            sink_pin=self.sink_pin,
            resource_name=resource.name,
            resource_names=(resource.name,),
            resource_order=resource_order,
            branch_pip_names=self.branch_pip_names,
            branch_node_names=self.branch_node_names,
            branch_pip_count=self.branch_pip_count,
            branch_node_count=self.branch_node_count,
            net_pip_count=self.net_pip_count,
            emit_through_candidates=candidates,
        )


@dataclass(frozen=True)
class _ResourceMembership:
    segment: _IndexedSegment
    resource_order: int


@dataclass
class _MutableResourceEntry:
    key: _ResourceKey
    path_mask: int = 0
    memberships_by_path: dict[str, _ResourceMembership] = field(default_factory=dict)

    def add(self, membership: _ResourceMembership, bit: int) -> bool:
        current = self.memberships_by_path.get(membership.segment.path_id)
        if current is None:
            self.memberships_by_path[membership.segment.path_id] = membership
            self.path_mask |= bit
            return True
        if _membership_sort_key(membership) < _membership_sort_key(current):
            self.memberships_by_path[membership.segment.path_id] = membership
        return False

    def freeze(self) -> _ResourceEntry:
        return _ResourceEntry(
            key=self.key,
            path_mask=self.path_mask,
            memberships_by_path=dict(
                sorted(
                    self.memberships_by_path.items(),
                    key=lambda item: _membership_sort_key(item[1]),
                )
            ),
        )


@dataclass(frozen=True)
class _ResourceEntry:
    key: _ResourceKey
    path_mask: int
    memberships_by_path: Mapping[str, _ResourceMembership]

    @property
    def path_count(self) -> int:
        return self.path_mask.bit_count()

    def membership_for_path(self, path_id: str) -> _ResourceMembership:
        membership = self.memberships_by_path.get(path_id)
        if membership is None:
            raise PathGroupAnchorResolutionError(
                f"resource {self.key.anchor_key} does not contain {path_id}"
            )
        return membership

    def selected_emit_through_candidates(self, seed_path_id: str) -> tuple[_EmitThroughHandle, ...]:
        return self.membership_for_path(seed_path_id).segment.emit_through_candidates[
            :_MAX_SELECTED_EMIT_THROUGH_CANDIDATES
        ]


@dataclass(frozen=True)
class PathGroupResourceOverlapIndex:
    seed_payload: Mapping[str, Any]
    branch_payload: Mapping[str, Any]
    seed_paths: tuple[_LazySeedPath, ...]
    seed_by_id: Mapping[str, _LazySeedPath]
    path_bit_by_id: Mapping[str, int]
    resources: Mapping[_ResourceKey, _ResourceEntry]
    resources_by_path: Mapping[str, frozenset[_ResourceKey]]
    unresolved_reason_counts: Mapping[str, int]
    unresolved_segment_count: int
    resource_path_membership_count: int

    @property
    def full_seed_mask(self) -> int:
        return (1 << len(self.seed_paths)) - 1

    def seed_paths_from_mask(self, mask: int) -> tuple[_LazySeedPath, ...]:
        return tuple(
            path
            for bit_index, path in enumerate(self.seed_paths)
            if mask & (1 << bit_index)
        )

    def resource_counts_by_kind(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for key in self.resources:
            counts[key.kind] = counts.get(key.kind, 0) + 1
        return dict(sorted(counts.items()))

    def diagnostics(self) -> dict[str, Any]:
        return {
            "schema_version": RESOURCE_OVERLAP_INDEX_SCHEMA,
            "source": RESOURCE_OVERLAP_INDEX_SOURCE,
            "seed_path_count": len(self.seed_paths),
            "total_resources_indexed": len(self.resources),
            "resource_counts_by_kind": self.resource_counts_by_kind(),
            "total_resource_path_memberships": self.resource_path_membership_count,
            "resolved_branch_segment_count": _non_negative_int(
                self.branch_payload.get("resolved_segment_count"),
                "resolved_segment_count",
            ),
            "unresolved_branch_segment_count": self.unresolved_segment_count,
            "unresolved_branch_segment_reason_counts": dict(
                sorted(self.unresolved_reason_counts.items())
            ),
            "resources_by_seed_path_count": {
                path_id: len(self.resources_by_path.get(path_id, ()))
                for path_id in sorted(
                    self.seed_by_id,
                    key=lambda item: (self.seed_by_id[item].record.rank, item),
                )
            },
        }


@dataclass(frozen=True)
class _ResourceEvaluation:
    rank: int
    entry: _ResourceEntry
    selected_emit_through: _EmitThroughHandle
    admission: Any
    relation_counts: dict[str, int]
    score: tuple[Any, ...]
    considered_resource_count: int
    width_rejection_count: int


def build_resource_overlap_index(
    *,
    seed_pool_export: VivadoPathGroupSeedPoolExport | Mapping[str, Any],
    branch_extraction_report: PathGroupBranchExtractionReport | Mapping[str, Any],
) -> PathGroupResourceOverlapIndex:
    seed_payload = _seed_pool_payload(seed_pool_export)
    branch_payload = _branch_report_payload(branch_extraction_report)
    seed_paths = _lazy_seed_paths_from_seed_pool(seed_payload, branch_payload)
    seed_by_id = {path.record.path_id: path for path in seed_paths}
    path_bit_by_id = {
        path.record.path_id: 1 << bit_index
        for bit_index, path in enumerate(seed_paths)
    }
    seed_payload_by_id = _seed_payload_by_id(seed_payload)
    resources: dict[_ResourceKey, _MutableResourceEntry] = {}
    resources_by_path: dict[str, set[_ResourceKey]] = {
        path.record.path_id: set() for path in seed_paths
    }
    unresolved_reason_counts: dict[str, int] = {}

    for index, segment_value in enumerate(_sequence(branch_payload.get("segments"), "segments")):
        segment = _mapping(segment_value, f"segments[{index}]")
        path_id = _non_empty_string(segment.get("path_id"), f"segments[{index}].path_id")
        seed_path = seed_payload_by_id.get(path_id)
        if seed_path is None:
            raise PathGroupAnchorResolutionError(
                f"branch segment path_id not found in seed pool: {path_id}"
            )
        path_rank = _positive_int(
            segment.get("path_rank"),
            f"segments[{index}].path_rank",
        )
        if path_rank != _positive_int(seed_path.get("path_rank"), f"{path_id}.path_rank"):
            raise PathGroupAnchorResolutionError(
                f"branch segment path_rank does not match seed pool for {path_id}"
            )
        if segment.get("branch_status") != BRANCH_STATUS_RESOLVED:
            reason = _non_empty_string(
                segment.get("unresolved_reason"),
                f"segments[{index}].unresolved_reason",
            )
            unresolved_reason_counts[reason] = unresolved_reason_counts.get(reason, 0) + 1
            continue

        indexed_segment = _indexed_segment_from_payload(
            segment=segment,
            seed_path=seed_path,
            field_prefix=f"segments[{index}]",
        )
        bit = path_bit_by_id[path_id]
        for key, resource_order in _resource_memberships_for_segment(indexed_segment):
            entry = resources.setdefault(key, _MutableResourceEntry(key=key))
            if entry.add(_ResourceMembership(indexed_segment, resource_order), bit):
                resources_by_path.setdefault(path_id, set()).add(key)

    frozen_resources = {
        key: entry.freeze()
        for key, entry in sorted(
            resources.items(),
            key=lambda item: _resource_key_sort_key(item[0]),
        )
    }
    membership_count = sum(entry.path_count for entry in frozen_resources.values())
    return PathGroupResourceOverlapIndex(
        seed_payload=seed_payload,
        branch_payload=branch_payload,
        seed_paths=seed_paths,
        seed_by_id=seed_by_id,
        path_bit_by_id=path_bit_by_id,
        resources=frozen_resources,
        resources_by_path={
            path_id: frozenset(sorted(keys, key=_resource_key_sort_key))
            for path_id, keys in resources_by_path.items()
        },
        unresolved_reason_counts=unresolved_reason_counts,
        unresolved_segment_count=_non_negative_int(
            branch_payload.get("unresolved_segment_count"),
            "unresolved_segment_count",
        ),
        resource_path_membership_count=membership_count,
    )


def build_lazy_path_groups_with_anchor_resolution(
    *,
    seed_pool_export: VivadoPathGroupSeedPoolExport | Mapping[str, Any],
    branch_extraction_report: PathGroupBranchExtractionReport | Mapping[str, Any],
    overlap_index: PathGroupResourceOverlapIndex | None = None,
    requested_groups: int = N_GROUPS,
    max_group_width: int = MAX_GROUP_WIDTH,
    rejection_sample_limit: int = 20,
) -> LazyPathGroupResolutionResult:
    requested_groups = _non_negative_int(requested_groups, "requested_groups")
    max_group_width = _positive_int(max_group_width, "max_group_width")
    rejection_sample_limit = _non_negative_int(
        rejection_sample_limit,
        "rejection_sample_limit",
    )
    index = overlap_index or build_resource_overlap_index(
        seed_pool_export=seed_pool_export,
        branch_extraction_report=branch_extraction_report,
    )
    seed_payload = index.seed_payload
    branch_payload = index.branch_payload
    seed_pool_metadata = _lazy_seed_pool_metadata(seed_payload, len(index.seed_paths))
    branch_counts = _lazy_branch_resolution_status_counts(branch_payload)
    failing_seed_pool_path_ids = tuple(path.record.path_id for path in index.seed_paths)
    uncovered_ids = [path.record.path_id for path in index.seed_paths]
    predicates: list[PathGroupPredicate] = []
    group_entries: list[dict[str, Any]] = []
    duplicate_keys: set[str] = set()
    selected_anchors: list[BranchAnchorCandidate] = []
    selected_anchor_keys: set[tuple[str, str, str]] = set()
    overlap_group_diagnostics: list[dict[str, Any]] = []
    fallback_count = 0
    clustered_count = 0
    width_rejection_count = 0
    resources_considered_total = 0
    materialized_emit_through_candidate_count = 0

    while len(predicates) < requested_groups and uncovered_ids:
        seed = index.seed_by_id[uncovered_ids[0]]
        uncovered_mask = _mask_for_path_ids(index, uncovered_ids)
        evaluations = _rank_resource_overlap_candidates(
            index=index,
            seed_path=seed,
            uncovered_mask=uncovered_mask,
            max_group_width=max_group_width,
        )
        selected = evaluations[0] if evaluations else None
        considered_count = (
            evaluations[0].considered_resource_count
            if evaluations
            else len(index.resources_by_path.get(seed.record.path_id, ()))
        )
        resources_considered_total += considered_count

        if selected is None:
            predicate = build_exact_seed_boundary_predicate(
                seed.record,
                seed_pool_metadata=seed_pool_metadata,
                failing_seed_pool_path_ids=failing_seed_pool_path_ids,
                max_group_width=max_group_width,
                branch_resolution_status_counts=branch_counts,
                debug_notes=("resource_overlap_index_no_shared_resource",),
            )
            branch_attempt_status = _indexed_no_candidate_status(
                index=index,
                seed_path=seed,
                uncovered_mask=uncovered_mask,
                max_group_width=max_group_width,
            )
            fallback_count += 1
            overlap_group_diagnostics.append(
                {
                    "group_index": len(group_entries),
                    "seed_path_id": seed.record.path_id,
                    "resources_considered": considered_count,
                    "selected": False,
                    "fallback_reason": branch_attempt_status,
                    "admitted_seed_path_count": 1,
                    "rejected_seed_path_count": 0,
                    "width_rejection_count": 0,
                }
            )
            details: Mapping[str, Any] | None = None
        else:
            emit_through = EmitThroughObject(
                object_kind=selected.selected_emit_through.object_kind,
                object_name=selected.selected_emit_through.object_name,
            )
            predicate = build_clustered_path_group_predicate(
                seed_path=seed.record,
                covered_seed_paths=selected.admission.admitted_paths,
                match_anchor=selected.entry.membership_for_path(
                    seed.record.path_id
                ).segment.to_anchor(
                    selected.entry.key,
                    selected.entry.membership_for_path(seed.record.path_id).resource_order,
                ).match_anchor(),
                emit_through=emit_through,
                seed_pool_metadata=seed_pool_metadata,
                failing_seed_pool_path_ids=failing_seed_pool_path_ids,
                max_group_width=max_group_width,
                rejection_samples=_cap_rejections(
                    selected.admission.rejected_paths,
                    rejection_sample_limit,
                ),
                branch_extraction_source="RapidWright routed DCP",
                branch_resolution_status_counts=branch_counts,
                debug_notes=("resource_overlap_index_clustering",),
            )
            branch_attempt_status = BRANCH_ATTEMPT_STATUS_BRANCH_CLUSTER_CREATED
            clustered_count += 1
            width_rejection_count += selected.width_rejection_count
            selected_group_anchors = _materialize_selected_resource_anchors(
                entry=selected.entry,
                path_ids=predicate.covered_seed_path_ids,
            )
            for anchor in selected_group_anchors:
                key = (anchor.anchor_instance_id, anchor.anchor_kind, anchor.anchor_key)
                if key in selected_anchor_keys:
                    continue
                selected_anchor_keys.add(key)
                selected_anchors.append(anchor)
                materialized_emit_through_candidate_count += len(
                    anchor.emit_through_candidates
                )
            candidate_payloads = [
                handle.to_dict()
                for handle in selected.entry.selected_emit_through_candidates(
                    seed.record.path_id
                )
            ]
            overlap_group_diagnostics.append(
                {
                    "group_index": len(group_entries),
                    "seed_path_id": seed.record.path_id,
                    "resources_considered": selected.considered_resource_count,
                    "selected": True,
                    "selected_resource": selected.entry.key.to_dict(),
                    "selected_resource_path_count": selected.entry.path_count,
                    "selected_emit_through": selected.selected_emit_through.to_dict(),
                    "selected_emit_through_candidates": candidate_payloads,
                    "admitted_seed_path_count": predicate.covered_seed_count,
                    "rejected_seed_path_count": len(selected.admission.rejected_paths),
                    "width_rejection_count": selected.width_rejection_count,
                    "covered_seed_path_ids": list(predicate.covered_seed_path_ids),
                }
            )
            details = {
                "chosen_anchor_tie_break_fields": list(selected.score),
                "classification_summary": dict(
                    sorted(selected.relation_counts.items())
                ),
                "selected_resource_key": selected.entry.key.anchor_key,
                "selected_resource_kind": selected.entry.key.kind,
                "selected_resource_name": selected.entry.key.name,
                "resources_considered": selected.considered_resource_count,
            }

        duplicate_key_json = json.dumps(
            predicate.duplicate_key(),
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        if duplicate_key_json in duplicate_keys:
            raise PathGroupAnchorResolutionError(
                "duplicate generated path-group predicate"
            )
        duplicate_keys.add(duplicate_key_json)
        predicates.append(predicate)
        group_entries.append(
            _lazy_path_group_artifact_entry(
                predicate=predicate,
                group_index=len(group_entries),
                branch_attempt_status=branch_attempt_status,
                evidence_source=(
                    RAPIDWRIGHT_BRANCH_ANCHOR_SOURCE
                    if predicate.group_kind == GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER
                    else EXACT_SEED_BOUNDARY_SOURCE
                ),
                details=details,
            )
        )
        covered = set(predicate.covered_seed_path_ids)
        uncovered_ids = [path_id for path_id in uncovered_ids if path_id not in covered]

    anchor_resolution = build_path_group_overlap_index_diagnostics(
        seed_pool_export=seed_payload,
        branch_extraction_report=branch_payload,
        anchors=selected_anchors,
    )
    anchor_payload = anchor_resolution.to_dict()
    anchor_payload["source"] = LAZY_ANCHOR_RESOLUTION_SOURCE
    anchor_payload["overlap_index_diagnostics"] = build_overlap_index_diagnostics(
        index={
            **index.diagnostics(),
            "resources_considered_total": resources_considered_total,
        },
        selected_anchor_count=len(selected_anchors),
        materialized_emit_through_candidate_count=(
            materialized_emit_through_candidate_count
        ),
        groups=overlap_group_diagnostics,
    )
    anchor_resolution = PathGroupBranchAnchorResolution(anchor_payload)
    covered_ids = sorted(
        {
            path_id
            for predicate in predicates
            for path_id in predicate.covered_seed_path_ids
        },
        key=lambda path_id: (index.seed_by_id[path_id].record.rank, path_id),
    )
    clustering_payload = {
        "schema_version": PATH_GROUP_GENERATED_SPECS_SCHEMA,
        "status": "ok",
        "source": PATH_GROUP_GENERATED_SPECS_SOURCE,
        "source_artifacts": {
            "seed_pool_schema": seed_payload.get(
                "path_group_seed_pool_export_schema",
            ),
            "anchor_resolution_schema": anchor_payload.get("schema_version"),
            "branch_extraction_schema": PATH_GROUP_BRANCH_EXTRACTION_SCHEMA,
            "resource_overlap_index_schema": RESOURCE_OVERLAP_INDEX_SCHEMA,
        },
        "target_clock": seed_payload.get("target_clock"),
        "requested_groups": requested_groups,
        "generated_groups": len(group_entries),
        "seed_pool_size": seed_pool_metadata.seed_pool_size,
        "seed_pool_nworst": seed_pool_metadata.seed_pool_nworst,
        "failing_seed_count": seed_pool_metadata.failing_seed_count,
        "max_group_width": max_group_width,
        "covered_seed_path_ids": covered_ids,
        "covered_seed_path_count": len(covered_ids),
        "clustered_group_count": clustered_count,
        "exact_seed_boundary_group_count": fallback_count,
        "resource_overlap_index": index.diagnostics(),
        "resource_overlap_index_diagnostics": {
            "groups": overlap_group_diagnostics,
            "resources_considered_total": resources_considered_total,
            "width_rejection_count": width_rejection_count,
            "materialized_group_count": len(group_entries),
            "materialized_anchor_count": len(selected_anchors),
            "materialized_emit_through_candidate_count": (
                materialized_emit_through_candidate_count
            ),
        },
        "groups": group_entries,
    }
    _reject_non_finite_numbers(clustering_payload)
    return LazyPathGroupResolutionResult(
        anchor_resolution=anchor_resolution,
        path_group_clustering=PathGroupBranchClustering(clustering_payload),
    )


def build_path_group_overlap_index_diagnostics(
    *,
    seed_pool_export: VivadoPathGroupSeedPoolExport | Mapping[str, Any],
    branch_extraction_report: PathGroupBranchExtractionReport | Mapping[str, Any],
    anchors: Sequence[BranchAnchorCandidate],
) -> PathGroupBranchAnchorResolution:
    seed_payload = _seed_pool_payload(seed_pool_export)
    branch_payload = _branch_report_payload(branch_extraction_report)
    usable: list[dict[str, Any]] = []
    unusable: list[dict[str, Any]] = []
    for anchor in tuple(anchors):
        if not isinstance(anchor, BranchAnchorCandidate):
            raise PathGroupAnchorResolutionError(
                "anchors must contain BranchAnchorCandidate objects"
            )
        candidate_payloads = [
            candidate.to_dict() for candidate in anchor.emit_through_candidates
        ]
        if anchor.branch_pip_names and anchor.emit_through_candidates:
            candidate = anchor.emit_through_candidates[0]
            emit_through = EmitThroughObject(
                object_kind=candidate.object_kind,
                object_name=candidate.object_name,
            )
            usable.append(
                {
                    **anchor.to_dict(),
                    "usable": True,
                    "unusable_reason": None,
                    "emit_through": {
                        **emit_through.to_dict(),
                        "getter": candidate.getter,
                        "candidate_source": candidate.candidate_source,
                    },
                    "emit_through_candidate_samples": candidate_payloads[:5],
                    "emit_through_candidate_omitted_count": max(
                        0,
                        len(candidate_payloads) - 5,
                    ),
                }
            )
            continue
        if not anchor.branch_pip_names:
            reason = UNUSABLE_REASON_MISSING_BRANCH_RESOURCES
        elif anchor.anchor_kind not in ANCHOR_KIND_SORT_INDEX:
            reason = UNUSABLE_REASON_UNSUPPORTED_ANCHOR_KIND
        elif not anchor.emit_through_candidates:
            reason = UNUSABLE_REASON_NO_EMIT_THROUGH_CANDIDATE
        else:
            reason = UNUSABLE_REASON_NO_EMIT_THROUGH_CANDIDATE
        unusable.append(
            {
                **anchor.to_dict(),
                "usable": False,
                "unusable_reason": reason,
                "emit_through": None,
                "emit_through_candidate_samples": candidate_payloads[:5],
                "emit_through_candidate_omitted_count": max(
                    0,
                    len(candidate_payloads) - 5,
                ),
            }
        )
    payload = {
        "schema_version": PATH_GROUP_OVERLAP_INDEX_DIAGNOSTICS_SCHEMA,
        "status": "ok",
        "source": PATH_GROUP_OVERLAP_INDEX_DIAGNOSTICS_SOURCE,
        "source_artifacts": {
            "seed_pool_schema": seed_payload.get("path_group_seed_pool_export_schema"),
            "branch_extraction_schema": branch_payload.get("schema_version"),
        },
        "seed_pool_metadata": _seed_pool_metadata(seed_payload),
        "branch_extraction_metadata": _branch_extraction_metadata(branch_payload),
        "anchor_count": len(tuple(anchors)),
        "usable_anchor_count": len(usable),
        "unusable_anchor_count": len(unusable),
        "candidate_emit_through_count": sum(
            len(anchor.emit_through_candidates) for anchor in tuple(anchors)
        ),
        "selected_emit_through_count": len(usable),
        "emit_through_candidate_policy": EMIT_THROUGH_CANDIDATE_POLICY,
        "anchors": usable + unusable,
        "selection_diagnostics": {
            "source": "python_timing_and_rapidwright_evidence",
            "selected_anchor_count": len(usable),
            "unusable_anchor_count": len(unusable),
        },
    }
    _reject_non_finite_numbers(payload)
    return PathGroupBranchAnchorResolution(payload)


def _rank_resource_overlap_candidates(
    *,
    index: PathGroupResourceOverlapIndex,
    seed_path: _LazySeedPath,
    uncovered_mask: int,
    max_group_width: int,
) -> tuple[_ResourceEvaluation, ...]:
    seed_bit = index.path_bit_by_id[seed_path.record.path_id]
    resource_keys = tuple(
        sorted(
            index.resources_by_path.get(seed_path.record.path_id, ()),
            key=_resource_key_sort_key,
        )
    )
    evaluations: list[_ResourceEvaluation] = []
    for key in resource_keys:
        entry = index.resources[key]
        overlap_mask = entry.path_mask & uncovered_mask & ~seed_bit
        if overlap_mask == 0:
            continue
        seed_membership = entry.membership_for_path(seed_path.record.path_id)
        emit_candidates = seed_membership.segment.emit_through_candidates
        if not emit_candidates:
            continue
        selected_emit_through = emit_candidates[0]
        proven = tuple(path.record for path in index.seed_paths_from_mask(overlap_mask))
        admission = admit_seed_paths_under_width_cap(
            seed_path=seed_path.record,
            proven_same_branch_paths=proven,
            max_group_width=max_group_width,
        )
        if admission.should_emit_exact_seed_boundary_fallback:
            continue
        missing_mask = uncovered_mask & ~entry.path_mask
        relation_counts = {
            BRANCH_RELATION_CONTAINS_ANCHOR: overlap_mask.bit_count(),
            BRANCH_RELATION_MISSING_THROUGH_OBJECT: missing_mask.bit_count(),
            BRANCH_RELATION_SAME_THROUGH_DEFINITE_DIFFERENT_BRANCH: 0,
            BRANCH_RELATION_SAME_THROUGH_UNKNOWN_BRANCH: 0,
        }
        admitted_overlap = [
            path
            for path in admission.admitted_paths
            if path.path_id != seed_path.record.path_id
        ]
        width_rejections = len(admission.rejected_paths)
        score = (
            -len(admitted_overlap),
            -sum(-path.slack for path in admitted_overlap),
            width_rejections,
            _resource_middle_distance(seed_membership.segment, seed_path),
            ANCHOR_KIND_SORT_INDEX[key.kind],
            key.name,
            selected_emit_through.preference_rank,
            selected_emit_through.object_kind,
            selected_emit_through.object_name,
        )
        evaluations.append(
            _ResourceEvaluation(
                rank=0,
                entry=entry,
                selected_emit_through=selected_emit_through,
                admission=admission,
                relation_counts=relation_counts,
                score=score,
                considered_resource_count=len(resource_keys),
                width_rejection_count=width_rejections,
            )
        )
    return tuple(
        _replace_resource_rank(evaluation, rank)
        for rank, evaluation in enumerate(sorted(evaluations, key=lambda item: item.score))
    )


def _replace_resource_rank(
    evaluation: _ResourceEvaluation,
    rank: int,
) -> _ResourceEvaluation:
    return _ResourceEvaluation(
        rank=rank,
        entry=evaluation.entry,
        selected_emit_through=evaluation.selected_emit_through,
        admission=evaluation.admission,
        relation_counts=evaluation.relation_counts,
        score=evaluation.score,
        considered_resource_count=evaluation.considered_resource_count,
        width_rejection_count=evaluation.width_rejection_count,
    )


def _indexed_no_candidate_status(
    *,
    index: PathGroupResourceOverlapIndex,
    seed_path: _LazySeedPath,
    uncovered_mask: int,
    max_group_width: int,
) -> str:
    resource_keys = index.resources_by_path.get(seed_path.record.path_id, ())
    if not resource_keys:
        return BRANCH_ATTEMPT_STATUS_BRANCH_NO_USABLE_ANCHOR
    seed_bit = index.path_bit_by_id[seed_path.record.path_id]
    width_blocked = False
    for key in resource_keys:
        entry = index.resources[key]
        overlap_mask = entry.path_mask & uncovered_mask & ~seed_bit
        if overlap_mask == 0:
            continue
        proven = tuple(path.record for path in index.seed_paths_from_mask(overlap_mask))
        admission = admit_seed_paths_under_width_cap(
            seed_path=seed_path.record,
            proven_same_branch_paths=proven,
            max_group_width=max_group_width,
        )
        if admission.should_emit_exact_seed_boundary_fallback and admission.rejected_paths:
            width_blocked = True
    if width_blocked:
        return BRANCH_ATTEMPT_STATUS_BRANCH_WIDTH_CAP_NO_COMPANION
    return BRANCH_ATTEMPT_STATUS_BRANCH_NO_COMPANION_DECISIVE


def _materialize_selected_resource_anchors(
    *,
    entry: _ResourceEntry,
    path_ids: Sequence[str],
) -> tuple[BranchAnchorCandidate, ...]:
    anchors: list[BranchAnchorCandidate] = []
    for path_id in path_ids:
        membership = entry.membership_for_path(path_id)
        anchors.append(membership.segment.to_anchor(entry.key, membership.resource_order))
    return tuple(sorted(anchors, key=_anchor_sort_key))


def _indexed_segment_from_payload(
    *,
    segment: Mapping[str, Any],
    seed_path: Mapping[str, Any],
    field_prefix: str,
) -> _IndexedSegment:
    common = {
        "path_id": _non_empty_string(segment.get("path_id"), f"{field_prefix}.path_id"),
        "path_rank": _positive_int(segment.get("path_rank"), f"{field_prefix}.path_rank"),
        "segment_index": _non_negative_int(
            segment.get("segment_index"),
            f"{field_prefix}.segment_index",
        ),
        "net_name": _non_empty_string(segment.get("net_name"), f"{field_prefix}.net_name"),
        "source_pin": _non_empty_string(
            segment.get("source_pin"),
            f"{field_prefix}.source_pin",
        ),
        "sink_pin": _non_empty_string(segment.get("sink_pin"), f"{field_prefix}.sink_pin"),
        "branch_pip_names": tuple(_string_sequence(segment.get("pip_names"), f"{field_prefix}.pip_names")),
        "branch_node_names": tuple(
            _string_sequence(segment.get("node_names", ()), f"{field_prefix}.node_names")
        ),
        "branch_pip_count": _positive_int(
            segment.get("branch_pip_count"),
            f"{field_prefix}.branch_pip_count",
        ),
        "branch_node_count": _non_negative_int(
            segment.get("branch_node_count"),
            f"{field_prefix}.branch_node_count",
        ),
        "net_pip_count": _positive_int(
            segment.get("net_pip_count"),
            f"{field_prefix}.net_pip_count",
        ),
    }
    if not common["branch_pip_names"]:
        raise PathGroupAnchorResolutionError(
            f"resolved branch segment {common['path_id']}:{common['segment_index']} "
            "does not contain PIP resources"
        )
    handles = tuple(
        _EmitThroughHandle(
            object_kind=kind,
            object_name=name,
            candidate_source=source,
            preference_rank=rank,
        )
        for rank, (kind, name, source) in enumerate(
            _emit_through_candidates_for_segment(seed_path, common)
        )
    )
    return _IndexedSegment(
        path_id=str(common["path_id"]),
        path_rank=int(common["path_rank"]),
        segment_index=int(common["segment_index"]),
        net_name=str(common["net_name"]),
        source_pin=str(common["source_pin"]),
        sink_pin=str(common["sink_pin"]),
        branch_pip_names=tuple(str(item) for item in common["branch_pip_names"]),
        branch_node_names=tuple(str(item) for item in common["branch_node_names"]),
        branch_pip_count=int(common["branch_pip_count"]),
        branch_node_count=int(common["branch_node_count"]),
        net_pip_count=int(common["net_pip_count"]),
        emit_through_candidates=handles,
    )


def _resource_memberships_for_segment(
    segment: _IndexedSegment,
) -> tuple[tuple[_ResourceKey, int], ...]:
    result: list[tuple[_ResourceKey, int]] = []
    for order, pip_name in enumerate(segment.branch_pip_names):
        result.append((_ResourceKey(ANCHOR_KIND_PIP, pip_name), order))
    for order, node_name in enumerate(segment.branch_node_names):
        result.append((_ResourceKey(ANCHOR_KIND_NODE, node_name), order))
    result.append(
        (
            _ResourceKey(
                ANCHOR_KIND_BRANCH_SIGNATURE,
                _branch_signature(segment.branch_pip_names),
            ),
            0,
        )
    )
    result.append(
        (
            _ResourceKey(
                ANCHOR_KIND_NET_SEGMENT,
                _net_segment_resource_name(
                    segment.net_name,
                    segment.source_pin,
                    segment.sink_pin,
                ),
            ),
            0,
        )
    )
    return tuple(result)


def _mask_for_path_ids(
    index: PathGroupResourceOverlapIndex,
    path_ids: Sequence[str],
) -> int:
    mask = 0
    for path_id in path_ids:
        mask |= index.path_bit_by_id[path_id]
    return mask


def _cap_rejections(
    rejections: Sequence[RejectedSeedPath],
    limit: int,
) -> tuple[RejectedSeedPath, ...]:
    return tuple(
        sorted(rejections, key=lambda path: (path.rank, path.path_id))[:limit]
    )


def _resource_middle_distance(
    segment: _IndexedSegment,
    seed_path: _LazySeedPath,
) -> float:
    anchors = max(1, len(seed_path.ordered_pins) - 1)
    return abs(float(segment.segment_index) - (float(anchors) / 2.0))


def _membership_sort_key(membership: _ResourceMembership) -> tuple[int, str, int, int]:
    return (
        membership.segment.path_rank,
        membership.segment.path_id,
        membership.segment.segment_index,
        membership.resource_order,
    )


def _resource_key_sort_key(key: _ResourceKey) -> tuple[int, str]:
    return (ANCHOR_KIND_SORT_INDEX[key.kind], key.name)


def _lazy_seed_paths_from_seed_pool(
    seed_payload: Mapping[str, Any],
    branch_payload: Mapping[str, Any],
) -> tuple[_LazySeedPath, ...]:
    result: list[_LazySeedPath] = []
    nets_by_path = _lazy_branch_nets_by_path(branch_payload)
    for index, path_value in enumerate(_sequence(seed_payload.get("paths"), "paths")):
        path = _mapping(path_value, f"paths[{index}]")
        rank = _positive_int(path.get("path_rank"), f"paths[{index}].path_rank")
        path_id = f"seed_path_{rank:04d}"
        ordered_pins = tuple(_string_sequence(path.get("ordered_pins"), "ordered_pins"))
        result.append(
            _LazySeedPath(
                record=SeedPathRecord(
                    path_id=path_id,
                    rank=rank,
                    slack=_finite_float(
                        path.get("slack_ns"),
                        f"paths[{index}].slack_ns",
                    ),
                    startpoint=_non_empty_string(
                        path.get("timing_startpoint_pin"),
                        f"paths[{index}].timing_startpoint_pin",
                    ),
                    endpoint=_non_empty_string(
                        path.get("timing_endpoint_pin"),
                        f"paths[{index}].timing_endpoint_pin",
                    ),
                ),
                ordered_pins=frozenset(ordered_pins),
                ordered_nets=frozenset(nets_by_path.get(path_id, ())),
                ordered_cells=frozenset(_derive_ordered_cells(ordered_pins)),
            )
        )
    return tuple(sorted(result, key=lambda item: (item.record.rank, item.record.path_id)))


def _lazy_branch_nets_by_path(
    branch_payload: Mapping[str, Any],
) -> dict[str, tuple[str, ...]]:
    result: dict[str, list[str]] = {}
    for segment_value in _sequence(branch_payload.get("segments"), "segments"):
        segment = _mapping(segment_value, "segments[]")
        path_id = _non_empty_string(segment.get("path_id"), "segments[].path_id")
        net_name = _non_empty_string(segment.get("net_name"), "segments[].net_name")
        result.setdefault(path_id, []).append(net_name)
    return {
        path_id: tuple(dict.fromkeys(nets))
        for path_id, nets in result.items()
    }


def _derive_ordered_cells(ordered_pins: Sequence[str]) -> tuple[str, ...]:
    cells: list[str] = []
    seen: set[str] = set()
    for pin_name in ordered_pins:
        cell_name = _cell_from_pin(pin_name)
        if cell_name is None or cell_name in seen:
            continue
        seen.add(cell_name)
        cells.append(cell_name)
    return tuple(cells)


def _cell_from_pin(pin_name: str) -> str | None:
    if "/" not in pin_name:
        return None
    cell, _pin = pin_name.rsplit("/", 1)
    return cell.strip() or None


def _seed_payload_by_id(seed_payload: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    result: dict[str, Mapping[str, Any]] = {}
    for index, path_value in enumerate(_sequence(seed_payload.get("paths"), "paths")):
        path = _mapping(path_value, f"paths[{index}]")
        rank = _positive_int(path.get("path_rank"), f"paths[{index}].path_rank")
        path_id = f"seed_path_{rank:04d}"
        if path_id in result:
            raise PathGroupAnchorResolutionError(f"duplicate seed path id: {path_id}")
        result[path_id] = path
    return result


def _lazy_seed_pool_metadata(
    seed_payload: Mapping[str, Any],
    failing_seed_count: int,
) -> SeedPoolMetadata:
    query = _mapping(seed_payload.get("query"), "query")
    return SeedPoolMetadata(
        seed_pool_size=_positive_int(
            query.get("max_paths_requested"),
            "query.max_paths_requested",
        ),
        seed_pool_nworst=_positive_int(
            query.get("nworst_requested"),
            "query.nworst_requested",
        ),
        failing_seed_count=failing_seed_count,
    )


def _lazy_branch_resolution_status_counts(
    branch_payload: Mapping[str, Any],
) -> dict[str, int]:
    return {
        "resolved": _non_negative_int(
            branch_payload.get("resolved_segment_count"),
            "resolved_segment_count",
        ),
        "unresolved": _non_negative_int(
            branch_payload.get("unresolved_segment_count"),
            "unresolved_segment_count",
        ),
    }


__all__ = [
    "LAZY_ANCHOR_RESOLUTION_SOURCE",
    "PATH_GROUP_OVERLAP_INDEX_DIAGNOSTICS_ARTIFACT",
    "PATH_GROUP_OVERLAP_INDEX_DIAGNOSTICS_SCHEMA",
    "RESOURCE_OVERLAP_INDEX_SCHEMA",
    "RESOURCE_OVERLAP_INDEX_SOURCE",
    "LazyPathGroupResolutionResult",
    "PathGroupBranchAnchorResolution",
    "PathGroupResourceOverlapIndex",
    "build_lazy_path_groups_with_anchor_resolution",
    "build_path_group_overlap_index_diagnostics",
    "build_resource_overlap_index",
]
