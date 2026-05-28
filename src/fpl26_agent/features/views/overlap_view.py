from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from fpl26_agent.features.views.common import (
    FeatureViewProjectionError,
    candidate_path_group_snapshot_payload,
    copy_json_like,
    mapping,
    positive_int_or_fallback,
    sequence,
    string,
)


OVERLAP_SUMMARY_VIEW_SCHEMA_VERSION = "overlap_summary_view_v1"
PAIR_OVERLAP_VIEW_SCHEMA_VERSION = "pair_overlap_view_v1"


def build_overlap_summary_view(
    snapshot_or_candidate_path_group_snapshot: Mapping[str, Any] | Any,
) -> dict[str, Any]:
    """Project compact overlap relationships from existing cross-group evidence."""

    candidate_snapshot = candidate_path_group_snapshot_payload(
        snapshot_or_candidate_path_group_snapshot
    )
    projected_groups, rank_by_group_id = _group_index(candidate_snapshot)
    context = _context_or_empty(candidate_snapshot.get("cross_group_context"))
    return {
        "schema_version": OVERLAP_SUMMARY_VIEW_SCHEMA_VERSION,
        "iteration": _non_negative_int(candidate_snapshot.get("iteration", 0), "iteration"),
        "reference_group_id": context.get("reference_group_id"),
        **project_overlap_context_for_matrix(
            context,
            projected_groups=projected_groups,
            rank_by_group_id=rank_by_group_id,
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
    projected_groups, rank_by_group_id = _group_index(candidate_snapshot)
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
        "schema_version": PAIR_OVERLAP_VIEW_SCHEMA_VERSION,
        "requested_left_group_id": left,
        "requested_right_group_id": right,
        "evidence_reference_group_id": reference_group_id,
        "evidence_other_candidate_group_id": represented_other_id,
        "relationship_direction": (
            "reference_to_other" if left == reference_group_id else "other_to_reference"
        ),
        "other_criticality_rank": rank_by_group_id.get(represented_other_id, 0),
        "relationship": project_relationship_for_matrix(
            represented_other_id,
            rank_by_group_id.get(represented_other_id, 0),
            relationship,
        ),
    }


def project_overlap_context_for_matrix(
    value: Any,
    *,
    projected_groups: Sequence[Mapping[str, Any]],
    rank_by_group_id: Mapping[str, int],
) -> dict[str, Any]:
    context = _context_or_empty(value)
    relationship_by_group_id = _relationship_by_other_id(context)

    projected_relationships: list[dict[str, Any]] = []
    for group in projected_groups:
        candidate_group_id = group.get("candidate_group_id")
        if not isinstance(candidate_group_id, str):
            continue
        rank = rank_by_group_id.get(candidate_group_id)
        if rank == 1:
            continue
        relationship = relationship_by_group_id.get(candidate_group_id, {})
        projected_relationships.append(
            project_relationship_for_matrix(
                candidate_group_id,
                rank if rank is not None else 0,
                relationship,
            )
        )
    projected_relationships.sort(
        key=lambda item: (
            item.get("other_criticality_rank", 0),
            str(item.get("other_candidate_group_id", "")),
        )
    )
    return {"relationships_from_criticality_rank_1": projected_relationships}


def project_relationship_for_matrix(
    other_candidate_group_id: str,
    other_criticality_rank: int,
    relationship: Any,
) -> dict[str, Any]:
    return {
        "other_candidate_group_id": other_candidate_group_id,
        "other_criticality_rank": other_criticality_rank,
        "route_overlap": _project_route_overlap(
            relationship.get("route_overlap") if isinstance(relationship, Mapping) else None
        ),
        "shared_seed_path_count": _shared_count(
            relationship,
            count_field="shared_seed_path_count",
            list_field="shared_seed_path_ids",
        ),
        "shared_seed_startpoint_count": _shared_count(
            relationship,
            count_field="shared_seed_startpoint_count",
            list_field="shared_seed_startpoints",
        ),
        "shared_seed_endpoint_count": _shared_count(
            relationship,
            count_field="shared_seed_endpoint_count",
            list_field="shared_seed_endpoints",
        ),
        "shared_emit_through_object_count": _shared_count(
            relationship,
            count_field="shared_emit_through_object_count",
            list_field="shared_emit_through_objects",
        ),
        "shared_match_anchor_resource_count": _shared_count(
            relationship,
            count_field="shared_match_anchor_resource_count",
            list_field="shared_match_anchor_resources",
        ),
        "shared_vivado_congestion_area_count": _nested_shared_count(
            relationship,
            container_field="shared_physical_regions",
            list_field="vivado_congestion_area_ids",
        ),
        "shared_rapidwright_pressure_region_count": _nested_shared_count(
            relationship,
            container_field="shared_physical_regions",
            list_field="rapidwright_pressure_region_ids",
        ),
        "shared_net_count": _shared_count(
            relationship,
            count_field="shared_net_count",
            list_field="shared_nets",
        ),
    }


def _group_index(
    candidate_snapshot: Mapping[str, Any],
) -> tuple[list[dict[str, str]], dict[str, int]]:
    groups = sequence(candidate_snapshot.get("candidate_path_groups"), "candidate_path_groups")
    projected_groups: list[dict[str, str]] = []
    rank_by_group_id: dict[str, int] = {}
    for index, group_value in enumerate(groups):
        group = mapping(group_value, f"candidate_path_groups[{index}]")
        group_id = string(
            group.get("candidate_group_id"),
            f"candidate_path_groups[{index}].candidate_group_id",
        )
        if group_id in rank_by_group_id:
            raise FeatureViewProjectionError(f"duplicate candidate group id {group_id!r}")
        rank = positive_int_or_fallback(group.get("current_rank"), fallback=index + 1)
        rank_by_group_id[group_id] = rank
        projected_groups.append({"candidate_group_id": group_id})
    return projected_groups, rank_by_group_id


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
        "shared_route_pip_count": copy_json_like(
            route_overlap.get("shared_route_pip_count", 0)
        ),
        "shared_route_tile_count": copy_json_like(
            route_overlap.get("shared_route_tile_count", 0)
        ),
        "reference_fraction_route_pips_shared": copy_json_like(
            route_overlap.get("reference_fraction_route_pips_shared", 0.0)
        ),
        "other_fraction_route_pips_shared": copy_json_like(
            route_overlap.get("other_fraction_route_pips_shared", 0.0)
        ),
    }


def _shared_count(value: Any, *, count_field: str, list_field: str) -> int:
    if isinstance(value, Mapping):
        count = value.get(count_field)
        if isinstance(count, int) and not isinstance(count, bool) and count >= 0:
            return count
        items = value.get(list_field)
        if isinstance(items, Sequence) and not isinstance(items, (str, bytes, bytearray)):
            return len(items)
    return 0


def _nested_shared_count(
    value: Any,
    *,
    container_field: str,
    list_field: str,
) -> int:
    if isinstance(value, Mapping):
        nested = value.get(container_field)
        if isinstance(nested, Mapping):
            items = nested.get(list_field)
            if isinstance(items, Sequence) and not isinstance(
                items,
                (str, bytes, bytearray),
            ):
                return len(items)
    return 0


def _non_negative_int(value: Any, field_name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise FeatureViewProjectionError(
            f"{field_name} must be a non-negative integer"
        )
    return value
