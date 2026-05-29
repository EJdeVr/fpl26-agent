from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from hashlib import sha256
from typing import Any

from fpl26_agent.features.path_group_branch_extraction import (
    BRANCH_STATUS_RESOLVED,
    PathGroupBranchExtractionReport,
    validate_path_group_branch_extraction_report,
)
from fpl26_agent.features.path_groups.models import (
    ANCHOR_KIND_BRANCH_SIGNATURE,
    ANCHOR_KIND_NET_SEGMENT,
    ANCHOR_KIND_NODE,
    ANCHOR_KIND_PIP,
    EMIT_THROUGH_KIND_CELL,
    EMIT_THROUGH_KIND_NET,
    EMIT_THROUGH_KIND_PIN,
    MatchAnchor,
)
from fpl26_agent.features.vivado_timing import (
    PATH_GROUP_SEED_POOL_EXPORT_SCHEMA,
    VivadoPathGroupSeedPoolExport,
)


ANCHOR_KIND_ORDER = (
    ANCHOR_KIND_PIP,
    ANCHOR_KIND_NODE,
    ANCHOR_KIND_BRANCH_SIGNATURE,
    ANCHOR_KIND_NET_SEGMENT,
)
ANCHOR_KIND_SORT_INDEX = {
    kind: index for index, kind in enumerate(ANCHOR_KIND_ORDER)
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
    ordered_pin_list = _string_sequence(seed_path.get("ordered_pins"), "ordered_pins")
    ordered_pins = set(ordered_pin_list)
    ordered_cells = set(_derive_ordered_cells(ordered_pin_list))
    sink_pin = _non_empty_string(segment.get("sink_pin"), "sink_pin")
    source_pin = _non_empty_string(segment.get("source_pin"), "source_pin")
    net_name = _non_empty_string(segment.get("net_name"), "net_name")
    raw_candidates: list[tuple[str, str, str]] = []
    if sink_pin in ordered_pins:
        raw_candidates.append((EMIT_THROUGH_KIND_PIN, sink_pin, "timing_sink_pin"))
    if source_pin != sink_pin and source_pin in ordered_pins:
        raw_candidates.append((EMIT_THROUGH_KIND_PIN, source_pin, "timing_source_pin"))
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


def _finite_float(value: Any, field: str) -> float:
    if isinstance(value, bool):
        raise PathGroupAnchorResolutionError(f"{field} must be a finite number")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise PathGroupAnchorResolutionError(
            f"{field} must be a finite number"
        ) from exc
    if not math.isfinite(result):
        raise PathGroupAnchorResolutionError(f"{field} must be finite")
    return result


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
    "ANCHOR_KIND_ORDER",
    "ANCHOR_KIND_SORT_INDEX",
    "EMIT_THROUGH_CANDIDATE_POLICY",
    "GETTER_BY_OBJECT_KIND",
    "OBJECT_KIND_BY_GETTER",
    "OBJECT_KIND_ORDER",
    "BranchAnchorCandidate",
    "EmitThroughCandidate",
    "PathGroupAnchorResolutionError",
    "build_branch_anchor_candidates",
]
