from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from fpl26_agent.features.views.common import (
    FeatureViewProjectionError,
    candidate_path_group_snapshot_payload,
    copy_json_like,
    mapping,
    sequence,
    string,
)


OVERLAP_SUMMARY_VIEW_SCHEMA_VERSION = "overlap_summary_view_v2"
PAIR_OVERLAP_VIEW_SCHEMA_VERSION = "pair_overlap_view_v2"


def build_overlap_summary_view(
    snapshot_or_candidate_path_group_snapshot: Mapping[str, Any] | Any,
) -> dict[str, Any]:
    """Project compact overlap relationships from existing cross-group evidence."""

    candidate_snapshot = candidate_path_group_snapshot_payload(
        snapshot_or_candidate_path_group_snapshot
    )
    projected_groups = _group_index(candidate_snapshot)
    context = _context_or_empty(candidate_snapshot.get("cross_group_context"))
    return {
        "reference_group_id": context.get("reference_group_id"),
        **project_overlap_context_for_matrix(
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


def project_overlap_context_for_matrix(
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
        )
        if _has_routed_overlap(projected):
            projected_relationships.append(projected)
    return {"relationships": projected_relationships}


def project_relationship_for_matrix(
    other_candidate_group_id: str,
    relationship: Any,
) -> dict[str, Any]:
    return {
        "candidate_group_id": other_candidate_group_id,
        **_project_route_overlap(
            relationship.get("route_overlap") if isinstance(relationship, Mapping) else None
        ),
    }


def _group_index(
    candidate_snapshot: Mapping[str, Any],
) -> list[dict[str, str]]:
    groups = sequence(candidate_snapshot.get("candidate_path_groups"), "candidate_path_groups")
    projected_groups: list[dict[str, str]] = []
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
        projected_groups.append({"candidate_group_id": group_id})
    return projected_groups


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


def _has_routed_overlap(value: Mapping[str, Any]) -> bool:
    for field in ("shared_pip_count", "shared_tile_count"):
        count = value.get(field)
        if isinstance(count, int) and not isinstance(count, bool) and count > 0:
            return True
    return False
