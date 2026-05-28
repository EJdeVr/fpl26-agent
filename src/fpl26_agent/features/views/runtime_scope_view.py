from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from fpl26_agent.features.views.common import (
    FeatureViewProjectionError,
    candidate_path_group_snapshot_payload,
    copy_json_like,
    mapping,
    project_mapping_fields,
    sequence,
    string,
)


RUNTIME_SCOPE_VIEW_SCHEMA_VERSION = "runtime_scope_view_v1"

_RESOLUTION_FIELDS = (
    "status",
    "no_through_fallback",
    "from_count",
    "to_count",
    "through_count",
    "through_kind",
    "through_name",
    "group_width",
    "max_group_width",
    "duplicate_predicate",
    "reason",
    "message",
)


def build_runtime_scope_view(
    snapshot_or_candidate_path_group_snapshot: Mapping[str, Any] | Any,
    generated_tcl_export: Mapping[str, Any] | Any,
    generated_tcl_resolution: Mapping[str, Any] | Any,
    group_ids: Sequence[str],
) -> dict[str, Any]:
    """Project runtime-only scope for explicitly requested path groups."""

    requested_group_ids = _requested_group_ids(group_ids)
    candidate_snapshot = candidate_path_group_snapshot_payload(
        snapshot_or_candidate_path_group_snapshot
    )
    candidate_groups = sequence(
        candidate_snapshot.get("candidate_path_groups"),
        "candidate_path_groups",
    )
    candidates_by_id: dict[str, Mapping[str, Any]] = {}
    for index, group_value in enumerate(candidate_groups):
        group = mapping(group_value, f"candidate_path_groups[{index}]")
        group_id = string(group.get("candidate_group_id"), "candidate_group_id")
        candidates_by_id[group_id] = group

    missing = [group_id for group_id in requested_group_ids if group_id not in candidates_by_id]
    if missing:
        raise FeatureViewProjectionError(
            f"runtime scope requested unknown group IDs: {', '.join(missing)}"
        )

    generated_by_name = _generated_tcl_groups_by_name(generated_tcl_export)
    resolution_by_name = _resolution_groups_by_name(generated_tcl_resolution)

    groups: list[dict[str, Any]] = []
    for group_id in requested_group_ids:
        candidate = candidates_by_id[group_id]
        group_name = _generated_group_name(candidate, group_id)
        generated = generated_by_name.get(group_name)
        resolution = resolution_by_name.get(group_name)
        if resolution is None and isinstance(candidate.get("generated_tcl_resolution"), Mapping):
            resolution = candidate["generated_tcl_resolution"]

        entry: dict[str, Any] = {
            "candidate_group_id": group_id,
            "generated_vivado_path_group_name": group_name,
            "group_kind": candidate.get("group_kind"),
            "status": _runtime_group_status(generated, resolution),
        }
        if generated is not None:
            entry["generated_tcl_text"] = generated.get("generated_tcl_text")
            entry["from_set"] = copy_json_like(generated.get("from_set", []))
            entry["to_set"] = copy_json_like(generated.get("to_set", []))
            entry["emit_through"] = copy_json_like(generated.get("emit_through"))
            entry["no_through_fallback"] = generated.get("no_through_fallback")
        if resolution is not None:
            entry["generated_tcl_resolution"] = project_mapping_fields(
                resolution,
                _RESOLUTION_FIELDS,
            )
        groups.append(entry)

    view: dict[str, Any] = {
        "schema_version": RUNTIME_SCOPE_VIEW_SCHEMA_VERSION,
        "iteration": candidate_snapshot.get("iteration", 0),
        "status": "empty" if not requested_group_ids else "ok",
        "requested_group_ids": list(requested_group_ids),
        "groups": groups,
    }
    if "target_clock" in candidate_snapshot:
        view["target_clock"] = copy_json_like(candidate_snapshot["target_clock"])
    return view


def _requested_group_ids(group_ids: Sequence[str]) -> tuple[str, ...]:
    if not isinstance(group_ids, Sequence) or isinstance(
        group_ids, (str, bytes, bytearray)
    ):
        raise FeatureViewProjectionError("group_ids must be a list")
    requested: list[str] = []
    seen: set[str] = set()
    for index, value in enumerate(group_ids):
        group_id = string(value, f"group_ids[{index}]")
        if group_id in seen:
            raise FeatureViewProjectionError(f"duplicate runtime scope group ID: {group_id}")
        requested.append(group_id)
        seen.add(group_id)
    return tuple(requested)


def _as_mapping(value: Mapping[str, Any] | Any) -> Mapping[str, Any]:
    if value is None:
        return {}
    if hasattr(value, "to_dict"):
        value = value.to_dict()
    if not isinstance(value, Mapping):
        return {}
    return value


def _generated_tcl_groups_by_name(value: Mapping[str, Any] | Any) -> dict[str, Mapping[str, Any]]:
    payload = _as_mapping(value)
    groups = payload.get("groups", ())
    if not isinstance(groups, Sequence) or isinstance(groups, (str, bytes, bytearray)):
        return {}
    result: dict[str, Mapping[str, Any]] = {}
    for group_value in groups:
        if not isinstance(group_value, Mapping):
            continue
        group_name = group_value.get("group_name")
        if isinstance(group_name, str) and group_name:
            result[group_name] = group_value
    return result


def _resolution_groups_by_name(value: Mapping[str, Any] | Any) -> dict[str, Mapping[str, Any]]:
    payload = _as_mapping(value)
    groups = payload.get("groups", ())
    if not isinstance(groups, Sequence) or isinstance(groups, (str, bytes, bytearray)):
        return {}
    result: dict[str, Mapping[str, Any]] = {}
    for group_value in groups:
        if not isinstance(group_value, Mapping):
            continue
        group_name = group_value.get("group_name")
        if isinstance(group_name, str) and group_name:
            result[group_name] = group_value
    return result


def _generated_group_name(group: Mapping[str, Any], fallback_group_id: str) -> str:
    for field_name in ("generated_vivado_path_group_name", "group_name"):
        value = group.get(field_name)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return fallback_group_id


def _runtime_group_status(
    generated: Mapping[str, Any] | None,
    resolution: Mapping[str, Any] | None,
) -> str:
    if resolution is not None:
        status = resolution.get("status")
        if isinstance(status, str) and status:
            return status
    if generated is not None:
        return "generated"
    return "unavailable"

