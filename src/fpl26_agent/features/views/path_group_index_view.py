from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from fpl26_agent.features.views.common import (
    FeatureViewProjectionError,
    copy_json_like,
    mapping,
    mapping_or_empty,
    non_negative_int,
    positive_int_or_fallback,
    project_mapping_fields,
    sequence,
    snapshot_payload,
    string,
)


PATH_GROUP_INDEX_VIEW_SCHEMA_VERSION = "path_group_index_view_v1"
MOST_CRITICAL_PATH_GROUP_VIEW_SCHEMA_VERSION = "most_critical_path_group_view_v1"

_PATH_GROUP_CREATION_FIELDS = (
    "source",
    "status",
    "requested_group_count",
    "generated_group_count",
    "max_group_width",
    "seed_pool_size",
    "seed_pool_nworst",
    "failing_seed_count",
)

_GROUP_INDEX_FIELDS = (
    "candidate_group_id",
    "generated_vivado_path_group_name",
    "group_kind",
    "contains_current_absolute_worst_path",
    "seed_rank",
    "seed_slack",
    "covered_seed_count",
    "group_width",
    "max_group_width",
    "match_anchor_kind",
    "emit_through_object_kind",
    "no_through_fallback",
    "object_fallback_evidence",
)

_TCL_RESOLUTION_FIELDS = (
    "status",
    "no_through_fallback",
    "from_count",
    "to_count",
    "through_count",
    "through_kind",
    "group_width",
    "max_group_width",
    "duplicate_predicate",
)


def build_path_group_index_view(
    snapshot_or_candidate_path_group_snapshot: Mapping[str, Any] | Any,
) -> dict[str, Any]:
    """Project a compact index over emitted generated path groups."""

    candidate_snapshot = _candidate_snapshot(snapshot_or_candidate_path_group_snapshot)
    groups = sequence(
        candidate_snapshot.get("candidate_path_groups"),
        "candidate_path_groups",
    )
    projected_groups: list[dict[str, Any]] = []
    for index, group_value in enumerate(groups):
        group = mapping(group_value, f"candidate_path_groups[{index}]")
        projected_groups.append(
            _project_group_index_entry(group, fallback_rank=index + 1)
        )

    view: dict[str, Any] = {
        "schema_version": PATH_GROUP_INDEX_VIEW_SCHEMA_VERSION,
        "iteration": non_negative_int(candidate_snapshot.get("iteration", 0), "iteration"),
        "status": candidate_snapshot.get("status"),
        "current_most_critical_group_id": candidate_snapshot.get(
            "current_most_critical_group_id"
        ),
        "candidate_path_groups": projected_groups,
    }
    if "target_clock" in candidate_snapshot:
        view["target_clock"] = copy_json_like(candidate_snapshot["target_clock"])
    path_group_creation = _project_path_group_creation(
        candidate_snapshot.get("path_group_creation")
    )
    if path_group_creation:
        view["path_group_creation"] = path_group_creation
    return view


def build_most_critical_path_group_view(
    snapshot_or_candidate_path_group_snapshot: Mapping[str, Any] | Any,
) -> dict[str, Any]:
    """Return the compact index entry for the current most-critical path group."""

    index_view = build_path_group_index_view(snapshot_or_candidate_path_group_snapshot)
    group_id = index_view.get("current_most_critical_group_id")
    groups = index_view["candidate_path_groups"]
    if group_id is None and not groups:
        return {
            "schema_version": MOST_CRITICAL_PATH_GROUP_VIEW_SCHEMA_VERSION,
            "iteration": index_view["iteration"],
            "status": index_view.get("status"),
            "target_clock": index_view.get("target_clock"),
            "current_most_critical_group_id": None,
            "group": None,
        }
    if not isinstance(group_id, str) or not group_id:
        raise FeatureViewProjectionError(
            "current_most_critical_group_id must name an emitted group"
        )
    for group in groups:
        if group.get("candidate_group_id") == group_id:
            return {
                "schema_version": MOST_CRITICAL_PATH_GROUP_VIEW_SCHEMA_VERSION,
                "iteration": index_view["iteration"],
                "status": index_view.get("status"),
                "target_clock": index_view.get("target_clock"),
                "current_most_critical_group_id": group_id,
                "group": group,
            }
    raise FeatureViewProjectionError(
        f"current_most_critical_group_id {group_id!r} does not match an emitted group"
    )


def _candidate_snapshot(
    snapshot_or_candidate_path_group_snapshot: Mapping[str, Any] | Any,
) -> Mapping[str, Any]:
    payload = snapshot_payload(snapshot_or_candidate_path_group_snapshot)
    if "candidate_path_group_snapshot" in payload:
        return mapping(
            payload.get("candidate_path_group_snapshot"),
            "candidate_path_group_snapshot",
        )
    return mapping(payload, "candidate_path_group_snapshot")


def _project_group_index_entry(
    group: Mapping[str, Any],
    *,
    fallback_rank: int,
) -> dict[str, Any]:
    candidate_group_id = string(group.get("candidate_group_id"), "candidate_group_id")
    projected = project_mapping_fields(group, _GROUP_INDEX_FIELDS)
    projected["candidate_group_id"] = candidate_group_id
    projected["criticality_rank"] = positive_int_or_fallback(
        group.get("current_rank"),
        fallback=fallback_rank,
    )
    resolution = _project_tcl_resolution(group.get("generated_tcl_resolution"))
    if resolution:
        projected["generated_tcl_resolution"] = resolution
    return projected


def _project_path_group_creation(value: Any) -> dict[str, Any]:
    return project_mapping_fields(value, _PATH_GROUP_CREATION_FIELDS)


def _project_tcl_resolution(value: Any) -> dict[str, Any]:
    resolution = mapping_or_empty(value)
    return project_mapping_fields(resolution, _TCL_RESOLUTION_FIELDS)
