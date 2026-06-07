from __future__ import annotations

from collections.abc import Mapping, Sequence
from math import isfinite
from typing import Any

from fpl26_agent.features.views.common import (
    FeatureViewProjectionError,
    candidate_path_group_snapshot_payload,
    copy_json_like,
    mapping,
    sequence,
    string,
)


OVERLAP_SUMMARY_WITH_GROUP_CONTEXT_VIEW_SCHEMA_VERSION = (
    "overlap_summary_with_group_context_view_v2"
)
PAIR_OVERLAP_VIEW_SCHEMA_VERSION = "pair_overlap_view_v2"


def build_overlap_summary_with_group_context_view(
    snapshot_or_candidate_path_group_snapshot: Mapping[str, Any] | Any,
) -> dict[str, Any]:
    """Project overlap relationships with compact candidate-group context."""

    candidate_snapshot = candidate_path_group_snapshot_payload(
        snapshot_or_candidate_path_group_snapshot
    )
    projected_groups = _group_index(candidate_snapshot)
    context = _context_or_empty(candidate_snapshot.get("cross_group_context"))
    return {
        "reference_group_id": context.get("reference_group_id"),
        **project_overlap_context_with_group_context_for_matrix(
            context,
            projected_groups=projected_groups,
        ),
    }


def build_pair_overlap_view(
    snapshot_or_candidate_path_group_snapshot: Mapping[str, Any] | Any,
    left_group_id: str,
    right_group_id: str,
) -> dict[str, Any]:
    """Return compact overlap for a represented reference/other group pair."""

    left = string(left_group_id, "left_group_id")
    right = string(right_group_id, "right_group_id")
    if left == right:
        raise FeatureViewProjectionError("left_group_id and right_group_id must differ")

    candidate_snapshot = candidate_path_group_snapshot_payload(
        snapshot_or_candidate_path_group_snapshot
    )
    projected_groups = _group_index(candidate_snapshot)
    known_group_ids = {str(group["candidate_group_id"]) for group in projected_groups}
    unknown = [group_id for group_id in (left, right) if group_id not in known_group_ids]
    if unknown:
        raise FeatureViewProjectionError(
            "unknown candidate group id(s): " + ", ".join(unknown)
        )

    context = _context_or_empty(candidate_snapshot.get("cross_group_context"))
    reference_group_id = context.get("reference_group_id")
    if not isinstance(reference_group_id, str) or not reference_group_id:
        raise FeatureViewProjectionError(
            "pair overlap is not available in current evidence"
        )
    represented_other_id = right if left == reference_group_id else left
    if reference_group_id not in (left, right):
        raise FeatureViewProjectionError(
            "pair overlap is not available in current evidence"
        )

    relationship = _relationship_by_other_id(context).get(represented_other_id)
    if relationship is None:
        raise FeatureViewProjectionError(
            "pair overlap is not available in current evidence"
        )

    return {
        "left_group_id": left,
        "right_group_id": right,
        "reference_group_id": reference_group_id,
        **project_relationship_for_matrix(
            represented_other_id,
            relationship,
        ),
    }


def project_overlap_context_with_group_context_for_matrix(
    value: Any,
    *,
    projected_groups: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    context = _context_or_empty(value)
    reference_group_id = context.get("reference_group_id")
    relationship_by_group_id = _relationship_by_other_id(context)

    projected_relationships: list[dict[str, Any]] = []
    for group in projected_groups:
        candidate_group_id = group.get("candidate_group_id")
        if not isinstance(candidate_group_id, str):
            continue
        if candidate_group_id == reference_group_id:
            continue
        relationship = relationship_by_group_id.get(candidate_group_id, {})
        projected = project_relationship_for_matrix(
            candidate_group_id,
            relationship,
            candidate_group_context=group,
        )
        projected_relationships.append(projected)
    return {"relationships": projected_relationships}


def project_relationship_for_matrix(
    other_candidate_group_id: str,
    relationship: Any,
    *,
    candidate_group_context: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    context = (
        {}
        if candidate_group_context is None
        else _project_candidate_group_context(candidate_group_context)
    )
    return {
        "candidate_group_id": other_candidate_group_id,
        **_project_route_overlap(
            relationship.get("route_overlap") if isinstance(relationship, Mapping) else None
        ),
        **context,
    }


def _group_index(
    candidate_snapshot: Mapping[str, Any],
) -> list[dict[str, Any]]:
    groups = sequence(candidate_snapshot.get("candidate_path_groups"), "candidate_path_groups")
    projected_groups: list[dict[str, Any]] = []
    seen_group_ids: set[str] = set()
    for index, group_value in enumerate(groups):
        group = mapping(group_value, f"candidate_path_groups[{index}]")
        group_id = string(
            group.get("candidate_group_id"),
            f"candidate_path_groups[{index}].candidate_group_id",
        )
        if group_id in seen_group_ids:
            raise FeatureViewProjectionError(f"duplicate candidate group id {group_id!r}")
        seen_group_ids.add(group_id)
        projected_groups.append(
            {
                "candidate_group_id": group_id,
                **_project_candidate_group_context(group),
            }
        )
    return projected_groups


def _project_candidate_group_context(group: Mapping[str, Any]) -> dict[str, Any]:
    physical_context = _project_candidate_group_physical_context(group)
    best_slack = _candidate_group_best_slack(group)
    wns = group.get("candidate_group_wns_ns")
    path_count = group.get("candidate_group_path_count")
    if wns is not None or path_count is not None:
        result = {
            "candidate_group_wns_ns": _finite_number(
                wns,
                "candidate_group_wns_ns",
            ),
            "candidate_group_path_count": _non_negative_int(
                path_count,
                "candidate_group_path_count",
            ),
            **physical_context,
        }
        if best_slack is not None:
            result["candidate_group_best_slack_ns"] = best_slack
        return result

    group_timing = group.get("group_timing")
    if isinstance(group_timing, Mapping):
        result = {
            "candidate_group_wns_ns": _finite_number(
                group_timing.get("worst_slack_ns"),
                "group_timing.worst_slack_ns",
            ),
            "candidate_group_path_count": _non_negative_int(
                group_timing.get("path_count"),
                "group_timing.path_count",
            ),
            **physical_context,
        }
        if best_slack is not None:
            result["candidate_group_best_slack_ns"] = best_slack
        return result

    covered_paths = sequence(group.get("covered_seed_paths"), "covered_seed_paths")
    slacks: list[float | int] = []
    for index, path_value in enumerate(covered_paths):
        path = mapping(path_value, f"covered_seed_paths[{index}]")
        slack = path.get("slack_ns")
        slacks.append(_finite_number(slack, "covered_seed_paths[].slack_ns"))
    if not slacks:
        raise FeatureViewProjectionError("covered_seed_paths must not be empty")
    return {
        "candidate_group_wns_ns": min(slacks),
        "candidate_group_best_slack_ns": max(slacks),
        "candidate_group_path_count": len(slacks),
        **physical_context,
    }


def _candidate_group_best_slack(group: Mapping[str, Any]) -> float | int | None:
    explicit = group.get("candidate_group_best_slack_ns")
    if explicit is not None:
        return _finite_number(explicit, "candidate_group_best_slack_ns")

    group_timing = group.get("group_timing")
    if isinstance(group_timing, Mapping):
        value = group_timing.get("best_slack_ns")
        if value is not None:
            return _finite_number(value, "group_timing.best_slack_ns")

    covered_paths = group.get("covered_seed_paths")
    if not isinstance(covered_paths, Sequence) or isinstance(
        covered_paths,
        (str, bytes, bytearray),
    ):
        return None
    slacks: list[float | int] = []
    for index, path_value in enumerate(covered_paths):
        path = mapping(path_value, f"covered_seed_paths[{index}]")
        slacks.append(
            _finite_number(
                path.get("slack_ns"),
                "covered_seed_paths[].slack_ns",
            )
        )
    return max(slacks) if slacks else None


def _project_candidate_group_physical_context(group: Mapping[str, Any]) -> dict[str, Any]:
    projected_endpoint = group.get("candidate_group_endpoint_midpoint_xy")
    projected_bbox = group.get("candidate_group_cell_bbox_tiles")
    if projected_endpoint is not None or projected_bbox is not None:
        result: dict[str, Any] = {}
        if projected_endpoint is not None:
            result["candidate_group_endpoint_midpoint_xy"] = copy_json_like(
                projected_endpoint
            )
        if projected_bbox is not None:
            result["candidate_group_cell_bbox_tiles"] = copy_json_like(projected_bbox)
        return result

    geometry = group.get("geometry")
    if not isinstance(geometry, Mapping):
        return {}
    result: dict[str, Any] = {}
    if "endpoint_midpoint_xy" in geometry:
        result["candidate_group_endpoint_midpoint_xy"] = _xy_pair(
            geometry.get("endpoint_midpoint_xy"),
            "geometry.endpoint_midpoint_xy",
        )
    cell_bbox = geometry.get("cell_bbox_tiles")
    if isinstance(cell_bbox, Mapping):
        result["candidate_group_cell_bbox_tiles"] = _cell_bbox_tiles(
            cell_bbox,
            field_name="geometry.cell_bbox_tiles",
        )
    return result


def _xy_pair(value: Any, field_name: str) -> list[float | int]:
    if (
        not isinstance(value, Sequence)
        or isinstance(value, (str, bytes, bytearray))
        or len(value) != 2
    ):
        raise FeatureViewProjectionError(f"{field_name} must be an xy pair")
    return [
        _finite_number(value[0], f"{field_name}[0]"),
        _finite_number(value[1], f"{field_name}[1]"),
    ]


def _cell_bbox_tiles(
    value: Mapping[str, Any],
    *,
    field_name: str,
) -> dict[str, float | int]:
    return {
        key: _finite_number(value.get(key), f"{field_name}.{key}")
        for key in ("xmin", "ymin", "xmax", "ymax")
    }


def _finite_number(value: Any, field_name: str) -> float | int:
    if (
        not isinstance(value, (int, float))
        or isinstance(value, bool)
        or not isfinite(value)
    ):
        raise FeatureViewProjectionError(f"{field_name} must be a finite number")
    return value


def _non_negative_int(value: Any, field_name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise FeatureViewProjectionError(f"{field_name} must be a non-negative integer")
    return value


def _context_or_empty(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _relationship_by_other_id(context: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    relationship_by_group_id: dict[str, Mapping[str, Any]] = {}
    relationships = context.get("relationships")
    if isinstance(relationships, Sequence) and not isinstance(
        relationships,
        (str, bytes, bytearray),
    ):
        for relationship in relationships:
            if not isinstance(relationship, Mapping):
                continue
            other_group_id = relationship.get("other_candidate_group_id")
            if isinstance(other_group_id, str) and other_group_id:
                relationship_by_group_id[other_group_id] = relationship
    return relationship_by_group_id


def _project_route_overlap(value: Any) -> dict[str, Any]:
    route_overlap = _context_or_empty(value)
    return {
        "shared_pip_count": copy_json_like(
            route_overlap.get("shared_route_pip_count", 0)
        ),
        "reference_pip_fraction": copy_json_like(
            route_overlap.get("reference_fraction_route_pips_shared", 0.0)
        ),
        "candidate_pip_fraction": copy_json_like(
            route_overlap.get("other_fraction_route_pips_shared", 0.0)
        ),
        "shared_tile_count": copy_json_like(
            route_overlap.get("shared_route_tile_count", 0)
        ),
    }

