from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Any

from fpl26_agent.features.path_group_branch_extraction import (
    BRANCH_STATUS_RESOLVED,
    PATH_GROUP_BRANCH_EXTRACTION_SCHEMA,
    PathGroupBranchExtractionReport,
    validate_path_group_branch_extraction_report,
)
from fpl26_agent.features.path_group_creation import (
    ANCHOR_KIND_BRANCH_SIGNATURE,
    ANCHOR_KIND_NET_SEGMENT,
    ANCHOR_KIND_NODE,
    ANCHOR_KIND_PIP,
    EMIT_THROUGH_KIND_CELL,
    EMIT_THROUGH_KIND_NET,
    EMIT_THROUGH_KIND_PIN,
    EmitThroughObject,
    MatchAnchor,
    UNUSABLE_ANCHOR_REASON_EMIT_THROUGH_AMBIGUOUS as UNUSABLE_REASON_EMIT_THROUGH_AMBIGUOUS,
    UNUSABLE_ANCHOR_REASON_EMIT_THROUGH_UNRESOLVED as UNUSABLE_REASON_EMIT_THROUGH_UNRESOLVED,
    UNUSABLE_ANCHOR_REASON_MISSING_BRANCH_RESOURCES as UNUSABLE_REASON_MISSING_BRANCH_RESOURCES,
    UNUSABLE_ANCHOR_REASON_NO_EMIT_THROUGH_CANDIDATE as UNUSABLE_REASON_NO_EMIT_THROUGH_CANDIDATE,
    UNUSABLE_ANCHOR_REASON_UNSUPPORTED_ANCHOR_KIND as UNUSABLE_REASON_UNSUPPORTED_ANCHOR_KIND,
)
from fpl26_agent.features.vivado_timing import (
    PATH_GROUP_SEED_POOL_EXPORT_SCHEMA,
    VivadoPathGroupSeedPoolExport,
)
from fpl26_agent.sessions.vivado_session import VivadoSession, tcl_word


PATH_GROUP_ANCHOR_RESOLUTION_SCHEMA = "path_group_anchor_resolution_v1"
PATH_GROUP_ANCHOR_RESOLUTION_SOURCE = (
    "Prompt 2 seed pool + Prompt 3 RapidWright branch extraction + Vivado "
    "emit-through resolution"
)
PATH_GROUP_ANCHOR_RESOLUTION_ARTIFACT = "path_group_anchor_resolution.json"

EMIT_THROUGH_RESOLUTION_RECORD_PREFIX = "FPL26_FEATURE_EMIT_THROUGH_RESOLUTION"
EMIT_THROUGH_RESOLUTION_EXPORT_RECORD_PREFIX = (
    "FPL26_FEATURE_EMIT_THROUGH_RESOLUTION_EXPORT"
)
EMIT_THROUGH_RESOLUTION_SCHEMA = "vivado_emit_through_resolution_v1"
EMIT_THROUGH_RESOLUTION_SOURCE = "Vivado get_pins/get_nets/get_cells"
TCL_RECORD_SCHEMA_VERSION = 1

ANCHOR_KIND_ORDER = (
    ANCHOR_KIND_PIP,
    ANCHOR_KIND_NODE,
    ANCHOR_KIND_BRANCH_SIGNATURE,
    ANCHOR_KIND_NET_SEGMENT,
)
ANCHOR_KIND_SORT_INDEX = {
    kind: index for index, kind in enumerate(ANCHOR_KIND_ORDER)
}

EMIT_THROUGH_STATUS_RESOLVED = "resolved"
EMIT_THROUGH_STATUS_UNRESOLVED = "unresolved"
EMIT_THROUGH_STATUS_AMBIGUOUS = "ambiguous"
EMIT_THROUGH_STATUSES = {
    EMIT_THROUGH_STATUS_RESOLVED,
    EMIT_THROUGH_STATUS_UNRESOLVED,
    EMIT_THROUGH_STATUS_AMBIGUOUS,
}

EMIT_THROUGH_CANDIDATE_POLICY = (
    "same_segment_sink_pin_then_source_pin_then_net_then_sink_cell_then_source_cell"
)

GETTER_BY_OBJECT_KIND = {
    EMIT_THROUGH_KIND_PIN: "get_pins",
    EMIT_THROUGH_KIND_NET: "get_nets",
    EMIT_THROUGH_KIND_CELL: "get_cells",
}
OBJECT_KIND_BY_GETTER = {value: key for key, value in GETTER_BY_OBJECT_KIND.items()}
OBJECT_KIND_ORDER = (
    EMIT_THROUGH_KIND_PIN,
    EMIT_THROUGH_KIND_NET,
    EMIT_THROUGH_KIND_CELL,
)


class PathGroupAnchorResolutionError(ValueError):
    """Raised when branch-anchor or emit-through resolution data is malformed."""


@dataclass(frozen=True)
class EmitThroughCandidate:
    anchor_instance_id: str
    object_kind: str
    object_name: str
    getter: str
    preference_rank: int
    candidate_source: str

    def __post_init__(self) -> None:
        object_kind = _object_kind(self.object_kind, "object_kind")
        getter = _non_empty_string(self.getter, "getter")
        if getter != GETTER_BY_OBJECT_KIND[object_kind]:
            raise PathGroupAnchorResolutionError(
                f"getter for {object_kind!r} must be {GETTER_BY_OBJECT_KIND[object_kind]!r}"
            )
        object.__setattr__(
            self,
            "anchor_instance_id",
            _non_empty_string(self.anchor_instance_id, "anchor_instance_id"),
        )
        object.__setattr__(self, "object_kind", object_kind)
        object.__setattr__(
            self,
            "object_name",
            _non_empty_string(self.object_name, "object_name"),
        )
        object.__setattr__(self, "getter", getter)
        object.__setattr__(
            self,
            "preference_rank",
            _non_negative_int(self.preference_rank, "preference_rank"),
        )
        object.__setattr__(
            self,
            "candidate_source",
            _non_empty_string(self.candidate_source, "candidate_source"),
        )

    @property
    def record_key(self) -> tuple[str, str, str]:
        return (self.anchor_instance_id, self.object_kind, self.object_name)

    def to_dict(self) -> dict[str, Any]:
        return {
            "anchor_instance_id": self.anchor_instance_id,
            "object_kind": self.object_kind,
            "object_name": self.object_name,
            "getter": self.getter,
            "preference_rank": self.preference_rank,
            "candidate_source": self.candidate_source,
        }


@dataclass(frozen=True)
class BranchAnchorCandidate:
    anchor_instance_id: str
    anchor_key: str
    anchor_kind: str
    path_id: str
    path_rank: int
    segment_index: int
    net_name: str
    source_pin: str
    sink_pin: str
    resource_name: str
    resource_names: tuple[str, ...]
    resource_order: int
    branch_pip_names: tuple[str, ...]
    branch_node_names: tuple[str, ...]
    branch_pip_count: int
    branch_node_count: int
    net_pip_count: int
    emit_through_candidates: tuple[EmitThroughCandidate, ...]
    branch_status: str = BRANCH_STATUS_RESOLVED

    def __post_init__(self) -> None:
        anchor_kind = _non_empty_string(self.anchor_kind, "anchor_kind")
        if anchor_kind not in ANCHOR_KIND_SORT_INDEX:
            raise PathGroupAnchorResolutionError(
                f"unsupported anchor kind: {anchor_kind}"
            )
        object.__setattr__(
            self,
            "anchor_instance_id",
            _non_empty_string(self.anchor_instance_id, "anchor_instance_id"),
        )
        object.__setattr__(
            self,
            "anchor_key",
            _non_empty_string(self.anchor_key, "anchor_key"),
        )
        object.__setattr__(self, "anchor_kind", anchor_kind)
        object.__setattr__(self, "path_id", _non_empty_string(self.path_id, "path_id"))
        object.__setattr__(self, "path_rank", _positive_int(self.path_rank, "path_rank"))
        object.__setattr__(
            self,
            "segment_index",
            _non_negative_int(self.segment_index, "segment_index"),
        )
        object.__setattr__(self, "net_name", _non_empty_string(self.net_name, "net_name"))
        object.__setattr__(
            self,
            "source_pin",
            _non_empty_string(self.source_pin, "source_pin"),
        )
        object.__setattr__(
            self,
            "sink_pin",
            _non_empty_string(self.sink_pin, "sink_pin"),
        )
        object.__setattr__(
            self,
            "resource_name",
            _non_empty_string(self.resource_name, "resource_name"),
        )
        resource_names = tuple(_string_sequence(self.resource_names, "resource_names"))
        if not resource_names:
            raise PathGroupAnchorResolutionError("resource_names must not be empty")
        object.__setattr__(self, "resource_names", resource_names)
        object.__setattr__(
            self,
            "resource_order",
            _non_negative_int(self.resource_order, "resource_order"),
        )
        branch_pip_names = tuple(
            _string_sequence(self.branch_pip_names, "branch_pip_names")
        )
        if not branch_pip_names:
            raise PathGroupAnchorResolutionError("resolved anchors require PIP evidence")
        object.__setattr__(self, "branch_pip_names", branch_pip_names)
        object.__setattr__(
            self,
            "branch_node_names",
            tuple(_string_sequence(self.branch_node_names, "branch_node_names")),
        )
        object.__setattr__(
            self,
            "branch_pip_count",
            _positive_int(self.branch_pip_count, "branch_pip_count"),
        )
        object.__setattr__(
            self,
            "branch_node_count",
            _non_negative_int(self.branch_node_count, "branch_node_count"),
        )
        object.__setattr__(
            self,
            "net_pip_count",
            _positive_int(self.net_pip_count, "net_pip_count"),
        )
        candidates = tuple(self.emit_through_candidates)
        for index, candidate in enumerate(candidates):
            if not isinstance(candidate, EmitThroughCandidate):
                raise PathGroupAnchorResolutionError(
                    f"emit_through_candidates[{index}] must be an EmitThroughCandidate"
                )
            if candidate.anchor_instance_id != self.anchor_instance_id:
                raise PathGroupAnchorResolutionError(
                    "emit-through candidate anchor_instance_id mismatch"
                )
        object.__setattr__(self, "emit_through_candidates", candidates)
        if self.branch_status != BRANCH_STATUS_RESOLVED:
            raise PathGroupAnchorResolutionError("anchors must come from resolved branches")

    def match_anchor(self) -> MatchAnchor:
        return MatchAnchor(
            anchor_kind=self.anchor_kind,
            resource_names=self.resource_names,
            net_name=self.net_name,
            source_pin=self.source_pin,
            sink_pin=self.sink_pin,
            segment_index=self.segment_index,
            path_position_index=self.segment_index,
        )

    def to_dict(self) -> dict[str, Any]:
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
            "branch_status": self.branch_status,
            "branch_pip_count": self.branch_pip_count,
            "branch_node_count": self.branch_node_count,
            "net_pip_count": self.net_pip_count,
            "match_anchor": {
                "anchor_kind": self.anchor_kind,
                "resource_names": list(self.resource_names),
            },
        }


@dataclass(frozen=True)
class EmitThroughResolutionRecord:
    anchor_instance_id: str
    object_kind: str
    object_name: str
    getter: str
    status: str
    resolved_name: str | None
    resolved_names: tuple[str, ...]
    resolved_count: int

    def __post_init__(self) -> None:
        object_kind = _object_kind(self.object_kind, "object_kind")
        getter = _non_empty_string(self.getter, "getter")
        if getter != GETTER_BY_OBJECT_KIND[object_kind]:
            raise PathGroupAnchorResolutionError(
                f"getter for {object_kind!r} must be {GETTER_BY_OBJECT_KIND[object_kind]!r}"
            )
        status = _non_empty_string(self.status, "status")
        if status not in EMIT_THROUGH_STATUSES:
            raise PathGroupAnchorResolutionError(
                f"unknown emit-through resolution status: {status}"
            )
        resolved_names = tuple(_string_sequence(self.resolved_names, "resolved_names"))
        resolved_count = _non_negative_int(self.resolved_count, "resolved_count")
        resolved_name = _optional_non_empty_string(self.resolved_name, "resolved_name")
        if status == EMIT_THROUGH_STATUS_RESOLVED:
            if resolved_count != 1 or resolved_name is None:
                raise PathGroupAnchorResolutionError(
                    "resolved emit-through records require one resolved_name"
                )
            if resolved_names and resolved_names != (resolved_name,):
                raise PathGroupAnchorResolutionError(
                    "resolved_names must match resolved_name for resolved records"
                )
        elif status == EMIT_THROUGH_STATUS_UNRESOLVED:
            if resolved_count != 0:
                raise PathGroupAnchorResolutionError(
                    "unresolved emit-through records must have resolved_count 0"
                )
            if resolved_name is not None or resolved_names:
                raise PathGroupAnchorResolutionError(
                    "unresolved emit-through records must not carry resolved names"
                )
        else:
            if resolved_count < 2:
                raise PathGroupAnchorResolutionError(
                    "ambiguous emit-through records require at least two matches"
                )
            if resolved_name is not None:
                raise PathGroupAnchorResolutionError(
                    "ambiguous emit-through records must not carry resolved_name"
                )
        object.__setattr__(
            self,
            "anchor_instance_id",
            _non_empty_string(self.anchor_instance_id, "anchor_instance_id"),
        )
        object.__setattr__(self, "object_kind", object_kind)
        object.__setattr__(
            self,
            "object_name",
            _non_empty_string(self.object_name, "object_name"),
        )
        object.__setattr__(self, "getter", getter)
        object.__setattr__(self, "status", status)
        object.__setattr__(self, "resolved_name", resolved_name)
        object.__setattr__(self, "resolved_names", resolved_names)
        object.__setattr__(self, "resolved_count", resolved_count)

    @property
    def record_key(self) -> tuple[str, str, str]:
        return (self.anchor_instance_id, self.object_kind, self.object_name)

    def to_dict(self) -> dict[str, Any]:
        return {
            "anchor_instance_id": self.anchor_instance_id,
            "object_kind": self.object_kind,
            "object_name": self.object_name,
            "getter": self.getter,
            "status": self.status,
            "resolved_name": self.resolved_name,
            "resolved_names": list(self.resolved_names),
            "resolved_count": self.resolved_count,
        }


@dataclass(frozen=True)
class EmitThroughResolutionExport:
    requested_object_count: int
    unique_lookup_count: int
    resolved_object_count: int
    unresolved_object_count: int
    ambiguous_object_count: int
    records: tuple[EmitThroughResolutionRecord, ...]

    def __post_init__(self) -> None:
        requested = _non_negative_int(
            self.requested_object_count,
            "requested_object_count",
        )
        unique_lookup_count = _non_negative_int(
            self.unique_lookup_count,
            "unique_lookup_count",
        )
        resolved = _non_negative_int(
            self.resolved_object_count,
            "resolved_object_count",
        )
        unresolved = _non_negative_int(
            self.unresolved_object_count,
            "unresolved_object_count",
        )
        ambiguous = _non_negative_int(
            self.ambiguous_object_count,
            "ambiguous_object_count",
        )
        records = tuple(self.records)
        if unique_lookup_count > requested:
            raise PathGroupAnchorResolutionError(
                "unique_lookup_count cannot exceed requested_object_count"
            )
        actual = {
            EMIT_THROUGH_STATUS_RESOLVED: 0,
            EMIT_THROUGH_STATUS_UNRESOLVED: 0,
            EMIT_THROUGH_STATUS_AMBIGUOUS: 0,
        }
        seen: set[tuple[str, str, str]] = set()
        for record in records:
            if not isinstance(record, EmitThroughResolutionRecord):
                raise PathGroupAnchorResolutionError(
                    "records must contain EmitThroughResolutionRecord objects"
                )
            if record.record_key in seen:
                raise PathGroupAnchorResolutionError(
                    "duplicate emit-through resolution record"
                )
            seen.add(record.record_key)
            actual[record.status] += 1
        if requested != len(records):
            raise PathGroupAnchorResolutionError("requested object count mismatch")
        if (
            actual[EMIT_THROUGH_STATUS_RESOLVED] != resolved
            or actual[EMIT_THROUGH_STATUS_UNRESOLVED] != unresolved
            or actual[EMIT_THROUGH_STATUS_AMBIGUOUS] != ambiguous
        ):
            raise PathGroupAnchorResolutionError(
                "emit-through resolution header counts do not match records"
            )
        object.__setattr__(self, "requested_object_count", requested)
        object.__setattr__(self, "unique_lookup_count", unique_lookup_count)
        object.__setattr__(self, "resolved_object_count", resolved)
        object.__setattr__(self, "unresolved_object_count", unresolved)
        object.__setattr__(self, "ambiguous_object_count", ambiguous)
        object.__setattr__(self, "records", records)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": EMIT_THROUGH_RESOLUTION_SCHEMA,
            "status": "ok",
            "source": EMIT_THROUGH_RESOLUTION_SOURCE,
            "requested_object_count": self.requested_object_count,
            "unique_lookup_count": self.unique_lookup_count,
            "resolved_object_count": self.resolved_object_count,
            "unresolved_object_count": self.unresolved_object_count,
            "ambiguous_object_count": self.ambiguous_object_count,
            "records": [record.to_dict() for record in self.records],
        }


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


def build_branch_anchor_candidates(
    *,
    seed_pool_export: VivadoPathGroupSeedPoolExport | Mapping[str, Any],
    branch_extraction_report: PathGroupBranchExtractionReport | Mapping[str, Any],
) -> tuple[BranchAnchorCandidate, ...]:
    seed_payload = _seed_pool_payload(seed_pool_export)
    branch_report = _branch_report_payload(branch_extraction_report)
    seed_paths = _seed_paths_by_id(seed_payload)
    candidates: list[BranchAnchorCandidate] = []
    for index, segment_value in enumerate(_sequence(branch_report.get("segments"), "segments")):
        segment = _mapping(segment_value, f"segments[{index}]")
        path_id = _non_empty_string(segment.get("path_id"), f"segments[{index}].path_id")
        seed_path = seed_paths.get(path_id)
        if seed_path is None:
            raise PathGroupAnchorResolutionError(
                f"branch segment path_id not found in seed pool: {path_id}"
            )
        path_rank = _positive_int(
            segment.get("path_rank"),
            f"segments[{index}].path_rank",
        )
        if path_rank != seed_path["path_rank"]:
            raise PathGroupAnchorResolutionError(
                f"branch segment path_rank does not match seed pool for {path_id}"
            )
        if segment.get("branch_status") != BRANCH_STATUS_RESOLVED:
            continue
        pip_names = tuple(_string_sequence(segment.get("pip_names"), "pip_names"))
        if not pip_names:
            raise PathGroupAnchorResolutionError(
                f"resolved branch segment {path_id}:{segment.get('segment_index')} "
                "does not contain PIP resources"
            )
        node_names = tuple(
            _string_sequence(segment.get("node_names", ()), "node_names")
        )
        common = {
            "path_id": path_id,
            "path_rank": path_rank,
            "segment_index": _non_negative_int(
                segment.get("segment_index"),
                f"segments[{index}].segment_index",
            ),
            "net_name": _non_empty_string(
                segment.get("net_name"),
                f"segments[{index}].net_name",
            ),
            "source_pin": _non_empty_string(
                segment.get("source_pin"),
                f"segments[{index}].source_pin",
            ),
            "sink_pin": _non_empty_string(
                segment.get("sink_pin"),
                f"segments[{index}].sink_pin",
            ),
            "branch_pip_names": pip_names,
            "branch_node_names": node_names,
            "branch_pip_count": _positive_int(
                segment.get("branch_pip_count"),
                f"segments[{index}].branch_pip_count",
            ),
            "branch_node_count": _non_negative_int(
                segment.get("branch_node_count"),
                f"segments[{index}].branch_node_count",
            ),
            "net_pip_count": _positive_int(
                segment.get("net_pip_count"),
                f"segments[{index}].net_pip_count",
            ),
        }
        emit_candidates = _emit_through_candidates_for_segment(seed_path, common)
        for resource_order, pip_name in enumerate(pip_names):
            candidates.append(
                _anchor_candidate(
                    anchor_kind=ANCHOR_KIND_PIP,
                    resource_name=pip_name,
                    resource_names=(pip_name,),
                    resource_order=resource_order,
                    common=common,
                    emit_candidates=emit_candidates,
                )
            )
        for resource_order, node_name in enumerate(node_names):
            candidates.append(
                _anchor_candidate(
                    anchor_kind=ANCHOR_KIND_NODE,
                    resource_name=node_name,
                    resource_names=(node_name,),
                    resource_order=resource_order,
                    common=common,
                    emit_candidates=emit_candidates,
                )
            )
        signature = _branch_signature(pip_names)
        candidates.append(
            _anchor_candidate(
                anchor_kind=ANCHOR_KIND_BRANCH_SIGNATURE,
                resource_name=signature,
                resource_names=(signature,),
                resource_order=0,
                common=common,
                emit_candidates=emit_candidates,
            )
        )
        net_segment_resource = _net_segment_resource_name(
            common["net_name"],
            common["source_pin"],
            common["sink_pin"],
        )
        candidates.append(
            _anchor_candidate(
                anchor_kind=ANCHOR_KIND_NET_SEGMENT,
                resource_name=net_segment_resource,
                resource_names=(net_segment_resource,),
                resource_order=0,
                common=common,
                emit_candidates=emit_candidates,
            )
        )
    return tuple(sorted(candidates, key=_anchor_sort_key))


def resolve_branch_anchor_emit_throughs(
    vivado_session: VivadoSession,
    *,
    seed_pool_export: VivadoPathGroupSeedPoolExport | Mapping[str, Any],
    branch_extraction_report: PathGroupBranchExtractionReport | Mapping[str, Any],
) -> PathGroupBranchAnchorResolution:
    anchors = build_branch_anchor_candidates(
        seed_pool_export=seed_pool_export,
        branch_extraction_report=branch_extraction_report,
    )
    if not _unique_emit_through_requests(anchors):
        resolution_export = empty_emit_through_resolution_export()
    else:
        output = resolve_emit_through_candidates(vivado_session, anchors)
        resolution_export = parse_emit_through_resolution_output(output)
    return build_path_group_anchor_resolution(
        seed_pool_export=seed_pool_export,
        branch_extraction_report=branch_extraction_report,
        anchors=anchors,
        emit_through_resolution=resolution_export,
    )


def resolve_emit_through_candidates(
    vivado_session: VivadoSession,
    anchors: Sequence[BranchAnchorCandidate],
) -> str:
    requests = _unique_emit_through_requests(anchors)
    tcl_path = Path(vivado_session.project_root) / "tcl" / "feature_extraction.tcl"
    script = "\n".join(
        [
            f"source {tcl_word(tcl_path)}",
            (
                "fpl26_resolve_path_group_emit_through_objects "
                f"{_tcl_nested_request_list_word(requests)}"
            ),
        ]
    )
    return vivado_session.run_tcl(
        script,
        operation="resolve_path_group_emit_through_objects",
    ).stdout


def parse_emit_through_resolution_output(output: str) -> EmitThroughResolutionExport:
    header: dict[str, str] | None = None
    records: list[EmitThroughResolutionRecord] = []
    for line in output.splitlines():
        if line.startswith("FPL26_FEATURE_TIMING_ERROR "):
            raise PathGroupAnchorResolutionError(
                f"Vivado emit-through resolution failed: {line}"
            )
        if line.startswith(EMIT_THROUGH_RESOLUTION_EXPORT_RECORD_PREFIX + " "):
            if header is not None:
                raise PathGroupAnchorResolutionError(
                    "Duplicate emit-through resolution header"
                )
            header = _parse_status_line(line, EMIT_THROUGH_RESOLUTION_EXPORT_RECORD_PREFIX)
            continue
        if line.startswith(EMIT_THROUGH_RESOLUTION_RECORD_PREFIX + " "):
            fields = _parse_status_line(line, EMIT_THROUGH_RESOLUTION_RECORD_PREFIX)
            records.append(_parse_resolution_record(fields))
    if header is None:
        raise PathGroupAnchorResolutionError(
            f"Missing {EMIT_THROUGH_RESOLUTION_EXPORT_RECORD_PREFIX} record"
        )
    _validate_resolution_header(header)
    return EmitThroughResolutionExport(
        requested_object_count=_require_int(header, "requested_object_count"),
        unique_lookup_count=_require_int(header, "unique_lookup_count"),
        resolved_object_count=_require_int(header, "resolved_object_count"),
        unresolved_object_count=_require_int(header, "unresolved_object_count"),
        ambiguous_object_count=_require_int(header, "ambiguous_object_count"),
        records=tuple(records),
    )


def empty_emit_through_resolution_export() -> EmitThroughResolutionExport:
    return EmitThroughResolutionExport(
        requested_object_count=0,
        unique_lookup_count=0,
        resolved_object_count=0,
        unresolved_object_count=0,
        ambiguous_object_count=0,
        records=(),
    )


def build_path_group_anchor_resolution(
    *,
    seed_pool_export: VivadoPathGroupSeedPoolExport | Mapping[str, Any],
    branch_extraction_report: PathGroupBranchExtractionReport | Mapping[str, Any],
    anchors: Sequence[BranchAnchorCandidate],
    emit_through_resolution: EmitThroughResolutionExport | Mapping[str, Any],
) -> PathGroupBranchAnchorResolution:
    seed_payload = _seed_pool_payload(seed_pool_export)
    branch_payload = _branch_report_payload(branch_extraction_report)
    resolution_export = _resolution_export(emit_through_resolution)
    records_by_key = {record.record_key: record for record in resolution_export.records}
    records_by_object_key = {
        (record.object_kind, record.object_name): record
        for record in resolution_export.records
    }
    resolved_records = 0
    unresolved_records = 0
    ambiguous_records = 0
    usable: list[dict[str, Any]] = []
    unusable: list[dict[str, Any]] = []
    for anchor in tuple(anchors):
        if not isinstance(anchor, BranchAnchorCandidate):
            raise PathGroupAnchorResolutionError(
                "anchors must contain BranchAnchorCandidate objects"
            )
        candidate_payloads: list[dict[str, Any]] = []
        candidate_status_counts = {
            EMIT_THROUGH_STATUS_RESOLVED: 0,
            EMIT_THROUGH_STATUS_UNRESOLVED: 0,
            EMIT_THROUGH_STATUS_AMBIGUOUS: 0,
        }
        chosen: tuple[EmitThroughCandidate, EmitThroughResolutionRecord] | None = None
        saw_ambiguous = False
        for candidate in anchor.emit_through_candidates:
            record = records_by_key.get(candidate.record_key)
            if record is None:
                record = records_by_object_key.get(
                    (candidate.object_kind, candidate.object_name)
                )
            if record is None:
                raise PathGroupAnchorResolutionError(
                    "missing emit-through resolution record for "
                    f"{candidate.anchor_instance_id} {candidate.object_kind} "
                    f"{candidate.object_name}"
                )
            if record.status == EMIT_THROUGH_STATUS_RESOLVED:
                resolved_records += 1
                candidate_status_counts[EMIT_THROUGH_STATUS_RESOLVED] += 1
                if chosen is None:
                    chosen = (candidate, record)
            elif record.status == EMIT_THROUGH_STATUS_AMBIGUOUS:
                ambiguous_records += 1
                candidate_status_counts[EMIT_THROUGH_STATUS_AMBIGUOUS] += 1
                saw_ambiguous = True
            else:
                unresolved_records += 1
                candidate_status_counts[EMIT_THROUGH_STATUS_UNRESOLVED] += 1
            candidate_payload = candidate.to_dict()
            candidate_payload["resolution"] = _resolution_record_payload_for_candidate(
                record,
                candidate,
            )
            candidate_payloads.append(candidate_payload)
        if chosen is not None:
            candidate, record = chosen
            emit_through = EmitThroughObject(
                object_kind=candidate.object_kind,
                object_name=record.resolved_name or candidate.object_name,
                resolver_kind=candidate.getter,
                resolver_status=EMIT_THROUGH_STATUS_RESOLVED,
            )
            usable.append(
                {
                    **anchor.to_dict(),
                    "usable": True,
                    "unusable_reason": None,
                    "emit_through": {
                        **emit_through.to_dict(),
                        "getter": candidate.getter,
                        "resolved_name": record.resolved_name,
                    },
                }
            )
            continue
        if not anchor.branch_pip_names:
            reason = UNUSABLE_REASON_MISSING_BRANCH_RESOURCES
        elif anchor.anchor_kind not in ANCHOR_KIND_SORT_INDEX:
            reason = UNUSABLE_REASON_UNSUPPORTED_ANCHOR_KIND
        elif not anchor.emit_through_candidates:
            reason = UNUSABLE_REASON_NO_EMIT_THROUGH_CANDIDATE
        elif saw_ambiguous:
            reason = UNUSABLE_REASON_EMIT_THROUGH_AMBIGUOUS
        else:
            reason = UNUSABLE_REASON_EMIT_THROUGH_UNRESOLVED
        unusable.append(
            {
                **anchor.to_dict(),
                "usable": False,
                "unusable_reason": reason,
                "emit_through": None,
                "candidate_resolution_status_counts": candidate_status_counts,
                "emit_through_candidate_samples": candidate_payloads[:5],
                "emit_through_candidate_omitted_count": max(
                    0,
                    len(candidate_payloads) - 5,
                ),
            }
        )
    payload = {
        "schema_version": PATH_GROUP_ANCHOR_RESOLUTION_SCHEMA,
        "status": "ok",
        "source": PATH_GROUP_ANCHOR_RESOLUTION_SOURCE,
        "source_artifacts": {
            "seed_pool_schema": seed_payload.get("path_group_seed_pool_export_schema"),
            "branch_extraction_schema": branch_payload.get("schema_version"),
            "emit_through_resolution_schema": EMIT_THROUGH_RESOLUTION_SCHEMA,
        },
        "seed_pool_metadata": _seed_pool_metadata(seed_payload),
        "branch_extraction_metadata": _branch_extraction_metadata(branch_payload),
        "anchor_count": len(tuple(anchors)),
        "usable_anchor_count": len(usable),
        "unusable_anchor_count": len(unusable),
        "candidate_emit_through_count": sum(
            len(anchor.emit_through_candidates) for anchor in tuple(anchors)
        ),
        "resolved_emit_through_count": resolution_export.resolved_object_count,
        "unresolved_emit_through_count": resolution_export.unresolved_object_count,
        "ambiguous_emit_through_count": resolution_export.ambiguous_object_count,
        "resolved_emit_through_candidate_references": resolved_records,
        "unresolved_emit_through_candidate_references": unresolved_records,
        "ambiguous_emit_through_candidate_references": ambiguous_records,
        "emit_through_candidate_policy": EMIT_THROUGH_CANDIDATE_POLICY,
        "anchors": usable + unusable,
        "resolution_diagnostics": resolution_export.to_dict(),
    }
    _reject_non_finite_numbers(payload)
    return PathGroupBranchAnchorResolution(payload)


def _anchor_candidate(
    *,
    anchor_kind: str,
    resource_name: str,
    resource_names: tuple[str, ...],
    resource_order: int,
    common: Mapping[str, Any],
    emit_candidates: Sequence[tuple[str, str, str]],
) -> BranchAnchorCandidate:
    instance_id = _anchor_instance_id(
        path_id=str(common["path_id"]),
        segment_index=int(common["segment_index"]),
        anchor_kind=anchor_kind,
        resource_name=resource_name,
        resource_order=resource_order,
    )
    candidates = tuple(
        EmitThroughCandidate(
            anchor_instance_id=instance_id,
            object_kind=kind,
            object_name=name,
            getter=GETTER_BY_OBJECT_KIND[kind],
            preference_rank=index,
            candidate_source=source,
        )
        for index, (kind, name, source) in enumerate(emit_candidates)
    )
    return BranchAnchorCandidate(
        anchor_instance_id=instance_id,
        anchor_key=f"{anchor_kind}:{resource_name}",
        anchor_kind=anchor_kind,
        path_id=str(common["path_id"]),
        path_rank=int(common["path_rank"]),
        segment_index=int(common["segment_index"]),
        net_name=str(common["net_name"]),
        source_pin=str(common["source_pin"]),
        sink_pin=str(common["sink_pin"]),
        resource_name=resource_name,
        resource_names=resource_names,
        resource_order=resource_order,
        branch_pip_names=tuple(str(item) for item in common["branch_pip_names"]),
        branch_node_names=tuple(str(item) for item in common["branch_node_names"]),
        branch_pip_count=int(common["branch_pip_count"]),
        branch_node_count=int(common["branch_node_count"]),
        net_pip_count=int(common["net_pip_count"]),
        emit_through_candidates=candidates,
    )


def _emit_through_candidates_for_segment(
    seed_path: Mapping[str, Any],
    segment: Mapping[str, Any],
) -> tuple[tuple[str, str, str], ...]:
    ordered_pins = set(_string_sequence(seed_path.get("ordered_pins"), "ordered_pins"))
    ordered_nets = set(_string_sequence(seed_path.get("ordered_nets"), "ordered_nets"))
    ordered_cells = set(_string_sequence(seed_path.get("ordered_cells"), "ordered_cells"))
    sink_pin = _non_empty_string(segment.get("sink_pin"), "sink_pin")
    source_pin = _non_empty_string(segment.get("source_pin"), "source_pin")
    net_name = _non_empty_string(segment.get("net_name"), "net_name")
    raw_candidates: list[tuple[str, str, str]] = []
    if sink_pin in ordered_pins:
        raw_candidates.append((EMIT_THROUGH_KIND_PIN, sink_pin, "timing_sink_pin"))
    if source_pin != sink_pin and source_pin in ordered_pins:
        raw_candidates.append((EMIT_THROUGH_KIND_PIN, source_pin, "timing_source_pin"))
    if net_name in ordered_nets:
        raw_candidates.append((EMIT_THROUGH_KIND_NET, net_name, "segment_net"))
    sink_cell = _cell_from_pin(sink_pin)
    source_cell = _cell_from_pin(source_pin)
    if sink_cell is not None and sink_cell in ordered_cells:
        raw_candidates.append((EMIT_THROUGH_KIND_CELL, sink_cell, "sink_pin_cell"))
    if (
        source_cell is not None
        and source_cell != sink_cell
        and source_cell in ordered_cells
    ):
        raw_candidates.append((EMIT_THROUGH_KIND_CELL, source_cell, "source_pin_cell"))
    result: list[tuple[str, str, str]] = []
    seen: set[tuple[str, str]] = set()
    for kind, name, source in raw_candidates:
        key = (kind, name)
        if key in seen:
            continue
        seen.add(key)
        result.append((kind, name, source))
    return tuple(result)


def _seed_paths_by_id(seed_payload: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    result: dict[str, Mapping[str, Any]] = {}
    for index, path_value in enumerate(_sequence(seed_payload.get("paths"), "paths")):
        path = _mapping(path_value, f"paths[{index}]")
        rank = _positive_int(path.get("path_rank"), f"paths[{index}].path_rank")
        path_id = f"seed_path_{rank:04d}"
        if path_id in result:
            raise PathGroupAnchorResolutionError(f"duplicate seed path id: {path_id}")
        result[path_id] = path
    return result


def _seed_pool_payload(
    seed_pool_export: VivadoPathGroupSeedPoolExport | Mapping[str, Any],
) -> Mapping[str, Any]:
    payload = (
        seed_pool_export.to_dict()
        if isinstance(seed_pool_export, VivadoPathGroupSeedPoolExport)
        else seed_pool_export
    )
    if not isinstance(payload, Mapping):
        raise PathGroupAnchorResolutionError("seed_pool_export must be an object")
    if payload.get("path_group_seed_pool_export_schema") != PATH_GROUP_SEED_POOL_EXPORT_SCHEMA:
        raise PathGroupAnchorResolutionError("seed_pool_export schema mismatch")
    _sequence(payload.get("paths"), "paths")
    return payload


def _branch_report_payload(
    branch_extraction_report: PathGroupBranchExtractionReport | Mapping[str, Any],
) -> Mapping[str, Any]:
    if isinstance(branch_extraction_report, PathGroupBranchExtractionReport):
        return branch_extraction_report.to_dict()
    return validate_path_group_branch_extraction_report(branch_extraction_report).to_dict()


def _resolution_export(
    value: EmitThroughResolutionExport | Mapping[str, Any],
) -> EmitThroughResolutionExport:
    if isinstance(value, EmitThroughResolutionExport):
        return value
    if not isinstance(value, Mapping):
        raise PathGroupAnchorResolutionError(
            "emit_through_resolution must be an object"
        )
    records = []
    for index, item_value in enumerate(_sequence(value.get("records"), "records")):
        item = _mapping(item_value, f"records[{index}]")
        records.append(
            EmitThroughResolutionRecord(
                anchor_instance_id=_non_empty_string(
                    item.get("anchor_instance_id"),
                    f"records[{index}].anchor_instance_id",
                ),
                object_kind=_non_empty_string(
                    item.get("object_kind"),
                    f"records[{index}].object_kind",
                ),
                object_name=_non_empty_string(
                    item.get("object_name"),
                    f"records[{index}].object_name",
                ),
                getter=_non_empty_string(
                    item.get("getter"),
                    f"records[{index}].getter",
                ),
                status=_non_empty_string(
                    item.get("status"),
                    f"records[{index}].status",
                ),
                resolved_name=item.get("resolved_name"),
                resolved_names=tuple(item.get("resolved_names", ())),
                resolved_count=_non_negative_int(
                    item.get("resolved_count"),
                    f"records[{index}].resolved_count",
                ),
            )
        )
    return EmitThroughResolutionExport(
        requested_object_count=_non_negative_int(
            value.get("requested_object_count"),
            "requested_object_count",
        ),
        unique_lookup_count=_non_negative_int(
            value.get("unique_lookup_count"),
            "unique_lookup_count",
        ),
        resolved_object_count=_non_negative_int(
            value.get("resolved_object_count"),
            "resolved_object_count",
        ),
        unresolved_object_count=_non_negative_int(
            value.get("unresolved_object_count"),
            "unresolved_object_count",
        ),
        ambiguous_object_count=_non_negative_int(
            value.get("ambiguous_object_count"),
            "ambiguous_object_count",
        ),
        records=tuple(records),
    )


def _parse_resolution_record(fields: Mapping[str, str]) -> EmitThroughResolutionRecord:
    schema_version = _require_int(fields, "schema_version")
    if schema_version != TCL_RECORD_SCHEMA_VERSION:
        raise PathGroupAnchorResolutionError(
            f"Unexpected emit-through record schema_version: {schema_version}"
        )
    object_kind = _require_field(fields, "object_kind")
    getter = _require_field(fields, "getter")
    status = _require_field(fields, "status")
    resolved_name = fields.get("resolved_name")
    if resolved_name == "":
        resolved_name = None
    resolved_names_value = fields.get("resolved_names", "")
    return EmitThroughResolutionRecord(
        anchor_instance_id=_require_field(fields, "anchor_instance_id"),
        object_kind=object_kind,
        object_name=_require_field(fields, "object_name"),
        getter=getter,
        status=status,
        resolved_name=resolved_name,
        resolved_names=_parse_name_list(resolved_names_value),
        resolved_count=_require_int(fields, "resolved_count"),
    )


def _validate_resolution_header(fields: Mapping[str, str]) -> None:
    schema_version = _require_int(fields, "schema_version")
    if schema_version != TCL_RECORD_SCHEMA_VERSION:
        raise PathGroupAnchorResolutionError(
            f"Unexpected emit-through header schema_version: {schema_version}"
        )
    if _require_field(fields, "status") != "ok":
        raise PathGroupAnchorResolutionError("emit-through resolution header was not ok")
    if _require_field(fields, "source") != EMIT_THROUGH_RESOLUTION_SOURCE:
        raise PathGroupAnchorResolutionError("emit-through resolution source drift")
    for field in (
        "requested_object_count",
        "unique_lookup_count",
        "resolved_object_count",
        "unresolved_object_count",
        "ambiguous_object_count",
    ):
        _non_negative_int(_require_int(fields, field), field)


def _unique_emit_through_requests(
    anchors: Sequence[BranchAnchorCandidate],
) -> tuple[EmitThroughCandidate, ...]:
    seen: set[tuple[str, str]] = set()
    result: list[EmitThroughCandidate] = []
    for anchor in anchors:
        for candidate in anchor.emit_through_candidates:
            object_key = (candidate.object_kind, candidate.object_name)
            if object_key in seen:
                continue
            seen.add(object_key)
            result.append(candidate)
    return tuple(result)


def _resolution_record_payload_for_candidate(
    record: EmitThroughResolutionRecord,
    candidate: EmitThroughCandidate,
) -> dict[str, Any]:
    payload = record.to_dict()
    payload["anchor_instance_id"] = candidate.anchor_instance_id
    return payload


def _tcl_nested_request_list_word(requests: Sequence[EmitThroughCandidate]) -> str:
    request_words = [
        "[list "
        + " ".join(
            (
                tcl_word(request.anchor_instance_id),
                tcl_word(request.object_kind),
                tcl_word(request.object_name),
            )
        )
        + "]"
        for request in requests
    ]
    return "[list " + " ".join(request_words) + "]"


def _anchor_sort_key(anchor: BranchAnchorCandidate) -> tuple[int, str, int, int, int, str]:
    return (
        anchor.path_rank,
        anchor.path_id,
        anchor.segment_index,
        ANCHOR_KIND_SORT_INDEX[anchor.anchor_kind],
        anchor.resource_order,
        anchor.resource_name,
    )


def _anchor_instance_id(
    *,
    path_id: str,
    segment_index: int,
    anchor_kind: str,
    resource_name: str,
    resource_order: int,
) -> str:
    payload = {
        "path_id": path_id,
        "segment_index": segment_index,
        "anchor_kind": anchor_kind,
        "resource_name": resource_name,
        "resource_order": resource_order,
    }
    digest = sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return "pga_" + digest[:10]


def _branch_signature(pip_names: Sequence[str]) -> str:
    return "sha256:" + sha256(
        json.dumps(list(pip_names), separators=(",", ":"), ensure_ascii=False).encode(
            "utf-8"
        )
    ).hexdigest()[:16]


def _net_segment_resource_name(net_name: str, source_pin: str, sink_pin: str) -> str:
    return "|".join((net_name, source_pin, sink_pin))


def _cell_from_pin(pin_name: str) -> str | None:
    if "/" not in pin_name:
        return None
    cell, _pin = pin_name.rsplit("/", 1)
    return cell.strip() or None


def _seed_pool_metadata(seed_payload: Mapping[str, Any]) -> dict[str, Any]:
    query = _mapping(seed_payload.get("query"), "seed_pool.query")
    return {
        "target_clock": seed_payload.get("target_clock"),
        "seed_pool_size": query.get("max_paths_requested"),
        "seed_pool_nworst": query.get("nworst_requested"),
        "failing_seed_count": query.get("failing_path_count", len(seed_payload.get("paths", ()))),
        "path_count": len(_sequence(seed_payload.get("paths"), "paths")),
    }


def _branch_extraction_metadata(branch_payload: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": branch_payload.get("schema_version"),
        "source": branch_payload.get("source"),
        "requested_seed_path_count": branch_payload.get("requested_seed_path_count"),
        "requested_segment_count": branch_payload.get("requested_segment_count"),
        "resolved_segment_count": branch_payload.get("resolved_segment_count"),
        "unresolved_segment_count": branch_payload.get("unresolved_segment_count"),
        "cache_metrics": _json_copy(branch_payload.get("cache_metrics", {})),
        "limits": _json_copy(branch_payload.get("limits", {})),
    }


def _parse_status_line(line: str, prefix: str) -> dict[str, str]:
    parts = line.strip().split()
    if not parts or parts[0] != prefix:
        raise PathGroupAnchorResolutionError(f"Expected prefix {prefix!r}: {line!r}")
    fields: dict[str, str] = {}
    for token in parts[1:]:
        if "=" not in token:
            raise PathGroupAnchorResolutionError(f"Malformed key=value token {token!r}")
        key, encoded_value = token.split("=", 1)
        if not key:
            raise PathGroupAnchorResolutionError(f"Empty key in line: {line!r}")
        if key in fields:
            raise PathGroupAnchorResolutionError(
                f"Duplicate key {key!r} in line: {line!r}"
            )
        fields[key] = _decode_status_value(encoded_value)
    return fields


def _decode_status_value(value: str) -> str:
    decoded: list[str] = []
    index = 0
    while index < len(value):
        character = value[index]
        if character != "%":
            decoded.append(character)
            index += 1
            continue
        if index + 2 >= len(value):
            raise PathGroupAnchorResolutionError(
                f"Malformed percent escape in value: {value!r}"
            )
        hex_text = value[index + 1 : index + 3]
        try:
            decoded.append(chr(int(hex_text, 16)))
        except ValueError as exc:
            raise PathGroupAnchorResolutionError(
                f"Malformed percent escape %{hex_text} in value: {value!r}"
            ) from exc
        index += 3
    return "".join(decoded)


def _parse_name_list(value: str | None) -> tuple[str, ...]:
    if value is None or value in ("", "-"):
        return ()
    names: list[str] = []
    current: list[str] = []
    escaping = False
    for character in value:
        if escaping:
            if character == "p":
                current.append("|")
            elif character == "s":
                current.append(" ")
            else:
                current.append(character)
            escaping = False
        elif character == "\\":
            escaping = True
        elif character == "|":
            names.append("".join(current))
            current = []
        else:
            current.append(character)
    if escaping:
        current.append("\\")
    names.append("".join(current))
    return tuple(name for name in names if name)


def _require_field(fields: Mapping[str, str], key: str) -> str:
    value = fields.get(key)
    if value is None or value == "":
        raise PathGroupAnchorResolutionError(f"Missing required field: {key}")
    return value


def _require_int(fields: Mapping[str, str], key: str) -> int:
    value = _require_field(fields, key)
    try:
        return int(value)
    except ValueError as exc:
        raise PathGroupAnchorResolutionError(
            f"Invalid integer field {key!r}: {value!r}"
        ) from exc


def _object_kind(value: Any, field: str) -> str:
    result = _non_empty_string(value, field)
    if result not in GETTER_BY_OBJECT_KIND:
        raise PathGroupAnchorResolutionError(
            f"{field} must be one of: {', '.join(OBJECT_KIND_ORDER)}"
        )
    return result


def _mapping(value: Any, field: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise PathGroupAnchorResolutionError(f"{field} must be an object")
    return value


def _sequence(value: Any, field: str) -> Sequence[Any]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise PathGroupAnchorResolutionError(f"{field} must be a list")
    return value


def _string_sequence(value: Any, field: str) -> list[str]:
    return [
        _non_empty_string(item, f"{field}[{index}]")
        for index, item in enumerate(_sequence(value, field))
    ]


def _non_empty_string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PathGroupAnchorResolutionError(f"{field} must be a non-empty string")
    return value.strip()


def _optional_non_empty_string(value: Any, field: str) -> str | None:
    if value is None:
        return None
    return _non_empty_string(value, field)


def _positive_int(value: Any, field: str) -> int:
    result = _non_negative_int(value, field)
    if result <= 0:
        raise PathGroupAnchorResolutionError(f"{field} must be positive")
    return result


def _non_negative_int(value: Any, field: str) -> int:
    if isinstance(value, bool):
        raise PathGroupAnchorResolutionError(f"{field} must be an integer")
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise PathGroupAnchorResolutionError(f"{field} must be an integer") from exc
    if result != value and not (isinstance(value, float) and value.is_integer()):
        raise PathGroupAnchorResolutionError(f"{field} must be an integer")
    if result < 0:
        raise PathGroupAnchorResolutionError(f"{field} must be non-negative")
    return result


def _json_copy(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _json_copy(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_copy(item) for item in value]
    return value


def _reject_non_finite_numbers(value: Any) -> None:
    if isinstance(value, bool):
        return
    if isinstance(value, (int, str)) or value is None:
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise PathGroupAnchorResolutionError(
                "anchor resolution payload contains a non-finite number"
            )
        return
    if isinstance(value, Mapping):
        for item in value.values():
            _reject_non_finite_numbers(item)
        return
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        for item in value:
            _reject_non_finite_numbers(item)
        return
    raise PathGroupAnchorResolutionError(
        f"unsupported JSON value type {type(value).__name__}"
    )


__all__ = [
    "ANCHOR_KIND_BRANCH_SIGNATURE",
    "ANCHOR_KIND_NET_SEGMENT",
    "ANCHOR_KIND_NODE",
    "ANCHOR_KIND_PIP",
    "EMIT_THROUGH_RESOLUTION_EXPORT_RECORD_PREFIX",
    "EMIT_THROUGH_RESOLUTION_RECORD_PREFIX",
    "EMIT_THROUGH_RESOLUTION_SCHEMA",
    "EMIT_THROUGH_STATUS_AMBIGUOUS",
    "EMIT_THROUGH_STATUS_RESOLVED",
    "EMIT_THROUGH_STATUS_UNRESOLVED",
    "PATH_GROUP_ANCHOR_RESOLUTION_ARTIFACT",
    "PATH_GROUP_ANCHOR_RESOLUTION_SCHEMA",
    "BranchAnchorCandidate",
    "EmitThroughCandidate",
    "EmitThroughResolutionExport",
    "EmitThroughResolutionRecord",
    "PathGroupAnchorResolutionError",
    "PathGroupBranchAnchorResolution",
    "build_branch_anchor_candidates",
    "build_path_group_anchor_resolution",
    "empty_emit_through_resolution_export",
    "parse_emit_through_resolution_output",
    "resolve_branch_anchor_emit_throughs",
    "resolve_emit_through_candidates",
]
