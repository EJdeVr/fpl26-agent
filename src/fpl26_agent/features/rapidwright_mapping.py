from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from fpl26_agent.features.candidate_groups import (
    GROUP_KIND_EXACT_SOURCE_TO_ENDPOINT,
    GROUP_KIND_THROUGH_BRANCH_SPLIT,
    SELECTOR_POLICY_SETUP_SAME_CLOCK_EXACT_PINS,
)
from fpl26_agent.features.contracts import (
    CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION,
    CandidatePathSelector,
    candidate_group_id_for_selector,
)
from fpl26_agent.features.vivado_timing import (
    VIVADO_CRITICAL_PATH_EXPORT_SCHEMA,
    VivadoCriticalPathExport,
)
from fpl26_agent.types import CheckpointIdentity


RAPIDWRIGHT_MAPPING_REPORT_SCHEMA = "rapidwright_mapping_report_v1"
RAPIDWRIGHT_ENRICHMENT_SCHEMA = "rapidwright_enrichment_v1"
RAPIDWRIGHT_MAPPING_REPORT_SOURCE = "RapidWright routed DCP"
VIVADO_CONGESTION_SOURCE = "report_design_analysis -congestion"
VIVADO_CONGESTION_DEFINITION = (
    "Vivado-reported congestion area; level is tool-reported square side length, "
    "not low/medium/high."
)
RAPIDWRIGHT_PRESSURE_SOURCE = "routed_dcp"
RAPIDWRIGHT_PRESSURE_DEFINITION = (
    "Post-route routed-resource usage proxy; not Vivado congestion."
)
VIVADO_OVERLAP_SOURCE = "overlap with vivado_congestion_summary areas"
RAPIDWRIGHT_PRESSURE_OVERLAP_SOURCE = "overlap with RapidWright pressure windows"

_FORBIDDEN_REPORT_FIELDS = {
    "geometry",
    "launch_data_pin_xy",
    "capture_data_pin_centroid_xy",
    "capture_data_pin_spread_tiles",
    "source_to_capture_centroid_distance_tiles",
    "endpoint_midpoint_xy",
    "cell_bbox_tiles",
    "interior_logic_centroid_xy",
    "logic_placement_balance",
    "clock_region_span",
    "detour_ratio",
    "direct_distance",
    "routed_length",
    "route_bbox",
    "route_pressure",
    "route_pressure_windows",
    "fanout_hot_nets",
    "route_fragility_score",
    "congestion_available",
    "congestion_score",
    "cross_group_context",
    "root_cause",
    "root_cause_label",
    "recommended_action",
    "recommended_actions",
    "action_score",
    "action_scores",
    "pathology_guess",
    "centroid_xy",
}


class RapidWrightMappingError(ValueError):
    """Raised when candidate-group mapping payloads or reports are malformed."""


def build_candidate_group_mapping_payload(
    *,
    checkpoint: CheckpointIdentity | Mapping[str, Any],
    candidate_path_group_snapshot: Mapping[str, Any],
    vivado_path_export: VivadoCriticalPathExport | Mapping[str, Any],
    mapping_only: bool = True,
    high_fanout_min: int | None = None,
    vivado_congestion_summary: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    snapshot = _validate_snapshot(candidate_path_group_snapshot)
    target_clock = _non_empty_string(snapshot.get("target_clock"), "snapshot.target_clock")
    checkpoint_payload = _checkpoint_payload(checkpoint)
    snapshot_groups = _candidate_groups(snapshot)
    path_records = _path_records_by_candidate_group_id(
        vivado_path_export,
        target_clock,
        snapshot_groups,
    )

    groups_payload: list[dict[str, Any]] = []
    seen_group_ids: set[str] = set()
    for index, group in enumerate(snapshot_groups):
        candidate_group_id = _non_empty_string(
            group.get("candidate_group_id"),
            f"candidate_path_groups[{index}].candidate_group_id",
        )
        if candidate_group_id in seen_group_ids:
            raise RapidWrightMappingError(
                f"Duplicate candidate group id in snapshot: {candidate_group_id}"
            )
        seen_group_ids.add(candidate_group_id)
        generated_name = _non_empty_string(
            group.get("generated_vivado_path_group_name"),
            f"candidate_path_groups[{index}].generated_vivado_path_group_name",
        )
        if generated_name != candidate_group_id:
            raise RapidWrightMappingError(
                f"generated_vivado_path_group_name drift for {candidate_group_id}"
            )
        selector = group.get("selector")
        if not isinstance(selector, Mapping):
            raise RapidWrightMappingError(
                f"candidate_path_groups[{index}].selector must be an object"
            )
        canonical_selector = CandidatePathSelector(
            target_clock=_non_empty_string(selector.get("target_clock"), "selector.target_clock"),
            group_kind=_non_empty_string(selector.get("group_kind"), "selector.group_kind"),
            timing_startpoint_pin=_non_empty_string(
                selector.get("timing_startpoint_pin"),
                "selector.timing_startpoint_pin",
            ),
            first_data_source_pin=_non_empty_string(
                selector.get("first_data_source_pin"),
                "selector.first_data_source_pin",
            ),
            through_data_pins=_string_sequence(
                selector.get("through_data_pins"),
                "selector.through_data_pins",
            ),
            timing_endpoint_pins=_string_sequence(
                selector.get("timing_endpoint_pins"),
                "selector.timing_endpoint_pins",
            ),
            selector_policy=_non_empty_string(
                selector.get("selector_policy"),
                "selector.selector_policy",
            ),
            selector_schema_version=_non_empty_string(
                selector.get("selector_schema_version"),
                "selector.selector_schema_version",
            ),
        )
        if candidate_group_id_for_selector(canonical_selector) != candidate_group_id:
            raise RapidWrightMappingError(
                f"candidate_group_id does not match canonical selector for {candidate_group_id}"
            )

        matching_paths = path_records.get(candidate_group_id, [])
        if not matching_paths:
            raise RapidWrightMappingError(
                "No representative Vivado path records matched emitted candidate group "
                f"{candidate_group_id}"
            )

        ordered_pins = _unique_ordered(
            [
                canonical_selector.timing_startpoint_pin,
                canonical_selector.first_data_source_pin,
                *canonical_selector.through_data_pins,
                *canonical_selector.timing_endpoint_pins,
                *(
                    pin
                    for path in matching_paths
                    for pin in _string_sequence(path.get("ordered_pins"), "ordered_pins")
                ),
                *(
                    pin
                    for path in matching_paths
                    for pin in _optional_pin(path.get("capture_data_pin"))
                ),
                *(
                    pin
                    for path in matching_paths
                    for pin in _string_sequence(path.get("net_source_pins"), "net_source_pins")
                ),
                *(
                    pin
                    for path in matching_paths
                    for pin in _string_sequence(path.get("net_sink_pins"), "net_sink_pins")
                ),
            ]
        )
        ordered_cells = _unique_ordered(
            [
                *(
                    cell
                    for path in matching_paths
                    for cell in _string_sequence(path.get("ordered_cells"), "ordered_cells")
                ),
                *(_cell_name_from_pin(pin) for pin in ordered_pins),
            ]
        )
        ordered_nets = _unique_ordered(
            net
            for path in matching_paths
            for net in _string_sequence(path.get("ordered_nets"), "ordered_nets")
        )
        net_source_pins = _unique_ordered(
            pin
            for path in matching_paths
            for pin in _string_sequence(path.get("net_source_pins"), "net_source_pins")
        )
        net_sink_pins = _unique_ordered(
            pin
            for path in matching_paths
            for pin in _string_sequence(path.get("net_sink_pins"), "net_sink_pins")
        )
        capture_data_pins = _unique_ordered(
            pin
            for path in matching_paths
            for pin in _optional_pin(path.get("capture_data_pin"))
        )
        route_branch_observations = _route_branch_observations(matching_paths)
        vivado_path_evidence_limits = _group_vivado_path_evidence_limits(
            group,
            matching_paths,
        )
        groups_payload.append(
            {
                "candidate_group_id": candidate_group_id,
                "generated_vivado_path_group_name": generated_name,
                "selector": canonical_selector.to_canonical_dict(),
                "timing_startpoint_pin": canonical_selector.timing_startpoint_pin,
                "first_data_source_pin": canonical_selector.first_data_source_pin,
                "through_data_pins": list(canonical_selector.through_data_pins),
                "timing_endpoint_pins": list(canonical_selector.timing_endpoint_pins),
                "capture_data_pins": capture_data_pins,
                "ordered_pins": ordered_pins,
                "ordered_cells": ordered_cells,
                "ordered_nets": ordered_nets,
                "net_source_pins": net_source_pins,
                "net_sink_pins": net_sink_pins,
                "route_branch_observations": route_branch_observations,
                "vivado_path_evidence_limits": vivado_path_evidence_limits,
                "representative_path_count": len(matching_paths),
            }
        )

    payload: dict[str, Any] = {
        "checkpoint": checkpoint_payload,
        "mapping_only": bool(mapping_only),
        "candidate_path_group_snapshot_schema": snapshot["schema_version"],
        "target_clock": target_clock,
        "candidate_group_count": len(groups_payload),
        "candidate_groups": groups_payload,
    }
    if high_fanout_min is not None:
        payload["high_fanout_min"] = _non_negative_int(
            high_fanout_min,
            "high_fanout_min",
        )
    if vivado_congestion_summary is not None:
        _validate_vivado_congestion_summary(
            vivado_congestion_summary,
            "vivado_congestion_summary",
        )
        payload["vivado_congestion_summary"] = _copy_json_like(vivado_congestion_summary)
    return payload


def validate_rapidwright_mapping_report(
    report: Mapping[str, Any],
    *,
    checkpoint: CheckpointIdentity | Mapping[str, Any],
    candidate_path_group_snapshot: Mapping[str, Any],
) -> None:
    if not isinstance(report, Mapping):
        raise RapidWrightMappingError("RapidWright mapping report must be an object")
    _ensure_no_forbidden_fields(report)
    if report.get("schema_version") != RAPIDWRIGHT_MAPPING_REPORT_SCHEMA:
        raise RapidWrightMappingError(
            "RapidWright mapping report schema_version must be "
            f"{RAPIDWRIGHT_MAPPING_REPORT_SCHEMA!r}"
        )
    if report.get("source") != RAPIDWRIGHT_MAPPING_REPORT_SOURCE:
        raise RapidWrightMappingError(
            "RapidWright mapping report source must be "
            f"{RAPIDWRIGHT_MAPPING_REPORT_SOURCE!r}"
        )

    snapshot = _validate_snapshot(candidate_path_group_snapshot)
    target_clock = _non_empty_string(snapshot.get("target_clock"), "snapshot.target_clock")
    if report.get("target_clock") != target_clock:
        raise RapidWrightMappingError("RapidWright mapping report target_clock mismatch")

    expected_identity = _checkpoint_payload(checkpoint)
    actual_identity = report.get("checkpoint_identity")
    if not isinstance(actual_identity, Mapping):
        raise RapidWrightMappingError("checkpoint_identity must be an object")
    if not _same_path(actual_identity.get("path"), expected_identity["path"]):
        raise RapidWrightMappingError("checkpoint_identity.path mismatch")
    if actual_identity.get("sha256") != expected_identity["sha256"]:
        raise RapidWrightMappingError("checkpoint_identity.sha256 mismatch")
    if actual_identity.get("byte_count") != expected_identity["byte_count"]:
        raise RapidWrightMappingError("checkpoint_identity.byte_count mismatch")

    snapshot_groups = _candidate_groups(snapshot)
    report_groups = report.get("candidate_groups")
    if not isinstance(report_groups, Sequence) or isinstance(
        report_groups,
        (str, bytes, bytearray),
    ):
        raise RapidWrightMappingError("candidate_groups must be a list")
    if report.get("candidate_group_count") != len(snapshot_groups):
        raise RapidWrightMappingError("candidate_group_count mismatch")
    if len(report_groups) != len(snapshot_groups):
        raise RapidWrightMappingError("candidate_groups length mismatch")

    for index, (snapshot_group, report_group) in enumerate(
        zip(snapshot_groups, report_groups, strict=True)
    ):
        if not isinstance(report_group, Mapping):
            raise RapidWrightMappingError(
                f"candidate_groups[{index}] must be an object"
            )
        expected_group_id = _non_empty_string(
            snapshot_group.get("candidate_group_id"),
            f"snapshot.candidate_path_groups[{index}].candidate_group_id",
        )
        if report_group.get("candidate_group_id") != expected_group_id:
            raise RapidWrightMappingError(
                f"candidate_groups[{index}].candidate_group_id mismatch"
            )
        if report_group.get("generated_vivado_path_group_name") != expected_group_id:
            raise RapidWrightMappingError(
                f"candidate_groups[{index}].generated_vivado_path_group_name mismatch"
            )
        evidence_limits = report_group.get("vivado_path_evidence_limits")
        if isinstance(evidence_limits, Mapping):
            _validate_vivado_path_evidence_limits(
                evidence_limits,
                f"candidate_groups[{index}].vivado_path_evidence_limits",
            )
        for block_name in ("input_object_counts", "resolved", "route_object_availability"):
            block = report_group.get(block_name)
            if not isinstance(block, Mapping):
                raise RapidWrightMappingError(
                    f"candidate_groups[{index}].{block_name} must be an object"
                )
            for key, value in block.items():
                if not isinstance(key, str) or not key:
                    raise RapidWrightMappingError(
                        f"candidate_groups[{index}].{block_name} keys must be strings"
                    )
                _non_negative_int(
                    value,
                    f"candidate_groups[{index}].{block_name}.{key}",
                )
        unresolved = report_group.get("unresolved")
        if not isinstance(unresolved, Mapping):
            raise RapidWrightMappingError(
                f"candidate_groups[{index}].unresolved must be an object"
            )
        for field_name in ("pins", "cells", "nets"):
            items = unresolved.get(field_name)
            if not isinstance(items, Sequence) or isinstance(
                items,
                (str, bytes, bytearray),
            ):
                raise RapidWrightMappingError(
                    f"candidate_groups[{index}].unresolved.{field_name} must be a list"
                )
            for item_index, item in enumerate(items):
                if not isinstance(item, Mapping):
                    raise RapidWrightMappingError(
                        f"candidate_groups[{index}].unresolved.{field_name}[{item_index}] "
                        "must be an object"
                    )
                _non_empty_string(
                    item.get("name"),
                    (
                        f"candidate_groups[{index}].unresolved."
                        f"{field_name}[{item_index}].name"
                    ),
                )
                _non_empty_string(
                    item.get("reason"),
                    (
                        f"candidate_groups[{index}].unresolved."
                        f"{field_name}[{item_index}].reason"
                    ),
                )

    summary = report.get("summary")
    if not isinstance(summary, Mapping):
        raise RapidWrightMappingError("summary must be an object")
    for field_name in (
        "groups_with_unresolved_objects",
        "total_unresolved_pins",
        "total_unresolved_cells",
        "total_unresolved_nets",
    ):
        _non_negative_int(summary.get(field_name), f"summary.{field_name}")
    _validate_finite_json(report)


def validate_rapidwright_enrichment_report(
    report: Mapping[str, Any],
    *,
    checkpoint: CheckpointIdentity | Mapping[str, Any],
    candidate_path_group_snapshot: Mapping[str, Any],
) -> None:
    if not isinstance(report, Mapping):
        raise RapidWrightMappingError("RapidWright enrichment report must be an object")
    if report.get("schema_version") != RAPIDWRIGHT_ENRICHMENT_SCHEMA:
        raise RapidWrightMappingError(
            "RapidWright enrichment report schema_version must be "
            f"{RAPIDWRIGHT_ENRICHMENT_SCHEMA!r}"
        )
    if report.get("source") != RAPIDWRIGHT_MAPPING_REPORT_SOURCE:
        raise RapidWrightMappingError(
            "RapidWright enrichment report source must be "
            f"{RAPIDWRIGHT_MAPPING_REPORT_SOURCE!r}"
        )
    snapshot = _validate_snapshot(candidate_path_group_snapshot)
    target_clock = _non_empty_string(snapshot.get("target_clock"), "snapshot.target_clock")
    if report.get("target_clock") != target_clock:
        raise RapidWrightMappingError("RapidWright enrichment report target_clock mismatch")
    expected_identity = _checkpoint_payload(checkpoint)
    actual_identity = report.get("checkpoint_identity")
    if not isinstance(actual_identity, Mapping):
        raise RapidWrightMappingError("RapidWright enrichment checkpoint_identity must be an object")
    if not _same_path(actual_identity.get("path"), expected_identity["path"]):
        raise RapidWrightMappingError("RapidWright enrichment checkpoint_identity.path mismatch")
    if actual_identity.get("sha256") != expected_identity["sha256"]:
        raise RapidWrightMappingError("RapidWright enrichment checkpoint_identity.sha256 mismatch")
    if actual_identity.get("byte_count") != expected_identity["byte_count"]:
        raise RapidWrightMappingError(
            "RapidWright enrichment checkpoint_identity.byte_count mismatch"
        )
    mapping_report = report.get("mapping_report")
    if not isinstance(mapping_report, Mapping):
        raise RapidWrightMappingError("RapidWright enrichment report requires mapping_report")
    validate_rapidwright_mapping_report(
        mapping_report,
        checkpoint=checkpoint,
        candidate_path_group_snapshot=candidate_path_group_snapshot,
    )
    vivado_congestion_summary = report.get("vivado_congestion_summary")
    if not isinstance(vivado_congestion_summary, Mapping):
        raise RapidWrightMappingError(
            "RapidWright enrichment report requires vivado_congestion_summary"
        )
    vivado_area_ids = _validate_vivado_congestion_summary(
        vivado_congestion_summary,
        "vivado_congestion_summary",
    )
    route_pressure_summary = report.get("rapidwright_routing_pressure_summary")
    if not isinstance(route_pressure_summary, Mapping):
        raise RapidWrightMappingError(
            "RapidWright enrichment report requires rapidwright_routing_pressure_summary"
        )
    route_pressure_region_ids = _validate_route_pressure_summary(
        route_pressure_summary,
        "rapidwright_routing_pressure_summary",
    )

    snapshot_groups = _candidate_groups(snapshot)
    report_groups = report.get("candidate_groups")
    if not isinstance(report_groups, Sequence) or isinstance(
        report_groups,
        (str, bytes, bytearray),
    ):
        raise RapidWrightMappingError("enrichment candidate_groups must be a list")
    if report.get("candidate_group_count") != len(snapshot_groups):
        raise RapidWrightMappingError("enrichment candidate_group_count mismatch")
    if len(report_groups) != len(snapshot_groups):
        raise RapidWrightMappingError("enrichment candidate_groups length mismatch")
    for index, (snapshot_group, report_group) in enumerate(
        zip(snapshot_groups, report_groups, strict=True)
    ):
        if not isinstance(report_group, Mapping):
            raise RapidWrightMappingError(
                f"enrichment candidate_groups[{index}] must be an object"
            )
        expected_group_id = _non_empty_string(
            snapshot_group.get("candidate_group_id"),
            f"snapshot.candidate_path_groups[{index}].candidate_group_id",
        )
        if report_group.get("candidate_group_id") != expected_group_id:
            raise RapidWrightMappingError(
                f"enrichment candidate_groups[{index}].candidate_group_id mismatch"
            )
        if report_group.get("generated_vivado_path_group_name") != expected_group_id:
            raise RapidWrightMappingError(
                "enrichment generated_vivado_path_group_name mismatch"
            )
        geometry = report_group.get("geometry")
        if not isinstance(geometry, Mapping):
            raise RapidWrightMappingError(
                f"enrichment candidate_groups[{index}].geometry must be an object"
            )
        _validate_geometry_block(geometry, f"candidate_groups[{index}].geometry")
        route_branches = report_group.get("route_branches")
        if not isinstance(route_branches, Sequence) or isinstance(
            route_branches,
            (str, bytes, bytearray),
        ):
            raise RapidWrightMappingError(
                f"enrichment candidate_groups[{index}].route_branches must be a list"
            )
        for branch_index, branch in enumerate(route_branches):
            if not isinstance(branch, Mapping):
                raise RapidWrightMappingError(
                    "enrichment "
                    f"candidate_groups[{index}].route_branches[{branch_index}] "
                    "must be an object"
                )
            _validate_route_branch(
                branch,
                f"candidate_groups[{index}].route_branches[{branch_index}]",
            )
        route_branch_details = report_group.get("route_branch_details")
        if not isinstance(route_branch_details, Sequence) or isinstance(
            route_branch_details,
            (str, bytes, bytearray),
        ):
            raise RapidWrightMappingError(
                f"enrichment candidate_groups[{index}].route_branch_details must be a list"
            )
        for detail_index, detail in enumerate(route_branch_details):
            if not isinstance(detail, Mapping):
                raise RapidWrightMappingError(
                    "enrichment "
                    f"candidate_groups[{index}].route_branch_details[{detail_index}] "
                    "must be an object"
                )
            _validate_route_branch_detail(
                detail,
                f"candidate_groups[{index}].route_branch_details[{detail_index}]",
            )
        diagnostics = report_group.get("route_branch_diagnostics")
        if not isinstance(diagnostics, Sequence) or isinstance(
            diagnostics,
            (str, bytes, bytearray),
        ):
            raise RapidWrightMappingError(
                f"enrichment candidate_groups[{index}].route_branch_diagnostics must be a list"
            )
        for diagnostic_index, diagnostic in enumerate(diagnostics):
            if not isinstance(diagnostic, Mapping):
                raise RapidWrightMappingError(
                    "enrichment "
                    f"candidate_groups[{index}].route_branch_diagnostics[{diagnostic_index}] "
                    "must be an object"
                )
            _validate_route_branch_diagnostic(
                diagnostic,
                f"candidate_groups[{index}].route_branch_diagnostics[{diagnostic_index}]",
            )
        fanout = report_group.get("fanout")
        if not isinstance(fanout, Mapping):
            raise RapidWrightMappingError(
                f"enrichment candidate_groups[{index}].fanout must be an object"
            )
        _validate_fanout_block(fanout, f"candidate_groups[{index}].fanout")
        overlap = report_group.get("congestion_and_pressure_overlap")
        if not isinstance(overlap, Mapping):
            raise RapidWrightMappingError(
                "enrichment "
                f"candidate_groups[{index}].congestion_and_pressure_overlap "
                "must be an object"
            )
        _validate_congestion_and_pressure_overlap(
            overlap,
            f"candidate_groups[{index}].congestion_and_pressure_overlap",
            vivado_area_ids=vivado_area_ids,
            route_pressure_region_ids=route_pressure_region_ids,
        )
    _ensure_no_enrichment_forbidden_fields(report)
    _validate_finite_json(report)


def apply_rapidwright_enrichment_to_snapshot(
    snapshot: Mapping[str, Any],
    enrichment_report: Mapping[str, Any],
) -> dict[str, Any]:
    validate_rapidwright_enrichment_report(
        enrichment_report,
        checkpoint=enrichment_report.get("checkpoint_identity", {}),
        candidate_path_group_snapshot=snapshot,
    )
    enrichment_groups = enrichment_report.get("candidate_groups", [])
    geometry_by_group_id = {
        group["candidate_group_id"]: group["geometry"]
        for group in enrichment_groups
        if isinstance(group, Mapping)
    }
    route_branches_by_group_id = {
        group["candidate_group_id"]: group.get("route_branches", [])
        for group in enrichment_groups
        if isinstance(group, Mapping)
    }
    fanout_by_group_id = {
        group["candidate_group_id"]: group.get("fanout", {})
        for group in enrichment_groups
        if isinstance(group, Mapping)
    }
    overlap_by_group_id = {
        group["candidate_group_id"]: group.get("congestion_and_pressure_overlap", {})
        for group in enrichment_groups
        if isinstance(group, Mapping)
    }
    result = {str(key): _copy_json_like(value) for key, value in snapshot.items()}
    result_groups: list[dict[str, Any]] = []
    for group in _candidate_groups(snapshot):
        candidate_group_id = _non_empty_string(
            group.get("candidate_group_id"),
            "candidate_path_groups[].candidate_group_id",
        )
        if candidate_group_id not in geometry_by_group_id:
            raise RapidWrightMappingError(
                f"Missing RapidWright geometry for {candidate_group_id}"
            )
        if candidate_group_id not in fanout_by_group_id:
            raise RapidWrightMappingError(
                f"Missing RapidWright fanout evidence for {candidate_group_id}"
            )
        if candidate_group_id not in overlap_by_group_id:
            raise RapidWrightMappingError(
                "Missing RapidWright congestion/pressure overlap evidence for "
                f"{candidate_group_id}"
            )
        group_payload = {
            str(key): _copy_json_like(value)
            for key, value in dict(group).items()
        }
        group_payload["geometry"] = _copy_json_like(geometry_by_group_id[candidate_group_id])
        group_payload["route_branches"] = _copy_json_like(
            route_branches_by_group_id[candidate_group_id]
        )
        group_payload["fanout"] = _copy_json_like(fanout_by_group_id[candidate_group_id])
        group_payload["congestion_and_pressure_overlap"] = _copy_json_like(
            overlap_by_group_id[candidate_group_id]
        )
        result_groups.append(group_payload)
    result["candidate_path_groups"] = result_groups
    return result


def _validate_vivado_congestion_summary(
    summary: Mapping[str, Any],
    field: str,
) -> set[str]:
    if summary.get("source") != VIVADO_CONGESTION_SOURCE:
        raise RapidWrightMappingError(f"{field}.source mismatch")
    collected = summary.get("collected")
    if not isinstance(collected, bool):
        raise RapidWrightMappingError(f"{field}.collected must be boolean")
    if collected is False:
        _non_empty_string(summary.get("reason"), f"{field}.reason")
        return set()
    definition = _non_empty_string(summary.get("definition"), f"{field}.definition")
    if definition != VIVADO_CONGESTION_DEFINITION:
        raise RapidWrightMappingError(f"{field}.definition mismatch")
    area_count = _non_negative_int(
        summary.get("num_reported_congestion_areas"),
        f"{field}.num_reported_congestion_areas",
    )
    max_level = _non_negative_int(
        summary.get("max_congestion_level"),
        f"{field}.max_congestion_level",
    )
    areas = summary.get("areas")
    if not isinstance(areas, Sequence) or isinstance(areas, (str, bytes, bytearray)):
        raise RapidWrightMappingError(f"{field}.areas must be a list")
    if len(areas) != area_count:
        raise RapidWrightMappingError(f"{field}.num_reported_congestion_areas mismatch")
    seen_area_ids: set[str] = set()
    observed_max_level = 0
    for index, area in enumerate(areas):
        if not isinstance(area, Mapping):
            raise RapidWrightMappingError(f"{field}.areas[{index}] must be an object")
        area_id = _non_empty_string(area.get("area_id"), f"{field}.areas[{index}].area_id")
        if area_id in seen_area_ids:
            raise RapidWrightMappingError(f"{field}.areas[{index}].area_id duplicate")
        seen_area_ids.add(area_id)
        level = _non_negative_int(area.get("level"), f"{field}.areas[{index}].level")
        if level <= 0:
            raise RapidWrightMappingError(f"{field}.areas[{index}].level must be positive")
        observed_max_level = max(observed_max_level, level)
        _non_empty_string(area.get("direction"), f"{field}.areas[{index}].direction")
        bbox = area.get("bbox_tiles")
        _validate_bbox(bbox, f"{field}.areas[{index}].bbox_tiles")
        if "routing_utilization_percent" in area:
            utilization = _finite_number(
                area.get("routing_utilization_percent"),
                f"{field}.areas[{index}].routing_utilization_percent",
            )
            if utilization < 0.0:
                raise RapidWrightMappingError(
                    f"{field}.areas[{index}].routing_utilization_percent must be non-negative"
                )
    if observed_max_level != max_level:
        raise RapidWrightMappingError(f"{field}.max_congestion_level mismatch")
    return seen_area_ids


def _validate_route_pressure_summary(
    summary: Mapping[str, Any],
    field: str,
) -> set[str]:
    if summary.get("source") != RAPIDWRIGHT_PRESSURE_SOURCE:
        raise RapidWrightMappingError(f"{field}.source mismatch")
    computed = summary.get("computed")
    if not isinstance(computed, bool):
        raise RapidWrightMappingError(f"{field}.computed must be boolean")
    definition = _non_empty_string(summary.get("definition"), f"{field}.definition")
    if definition != RAPIDWRIGHT_PRESSURE_DEFINITION:
        raise RapidWrightMappingError(f"{field}.definition mismatch")
    if computed is False:
        _non_empty_string(summary.get("reason"), f"{field}.reason")
        return set()
    window_size = summary.get("window_size_tiles")
    if not isinstance(window_size, Sequence) or isinstance(
        window_size,
        (str, bytes, bytearray),
    ):
        raise RapidWrightMappingError(f"{field}.window_size_tiles must be a list")
    if len(window_size) != 2:
        raise RapidWrightMappingError(f"{field}.window_size_tiles must have two values")
    for index, value in enumerate(window_size):
        size = _non_negative_int(value, f"{field}.window_size_tiles[{index}]")
        if size <= 0:
            raise RapidWrightMappingError(f"{field}.window_size_tiles[{index}] must be positive")
    regions = summary.get("top_pressure_regions")
    if not isinstance(regions, Sequence) or isinstance(regions, (str, bytes, bytearray)):
        raise RapidWrightMappingError(f"{field}.top_pressure_regions must be a list")
    seen_region_ids: set[str] = set()
    previous_sort_key: tuple[int, int, int, int] | None = None
    for index, region in enumerate(regions):
        if not isinstance(region, Mapping):
            raise RapidWrightMappingError(
                f"{field}.top_pressure_regions[{index}] must be an object"
            )
        region_id = _non_empty_string(
            region.get("region_id"),
            f"{field}.top_pressure_regions[{index}].region_id",
        )
        if region_id in seen_region_ids:
            raise RapidWrightMappingError(
                f"{field}.top_pressure_regions[{index}].region_id duplicate"
            )
        seen_region_ids.add(region_id)
        bbox = region.get("bbox_tiles")
        _validate_bbox(bbox, f"{field}.top_pressure_regions[{index}].bbox_tiles")
        used_pips = _non_negative_int(
            region.get("used_pips_in_window"),
            f"{field}.top_pressure_regions[{index}].used_pips_in_window",
        )
        unique_nets = _non_negative_int(
            region.get("unique_nets_crossing_window"),
            f"{field}.top_pressure_regions[{index}].unique_nets_crossing_window",
        )
        assert isinstance(bbox, Mapping)
        sort_key = (
            -used_pips,
            -unique_nets,
            _non_negative_int(
                bbox.get("xmin"),
                f"{field}.top_pressure_regions[{index}].bbox_tiles.xmin",
            ),
            _non_negative_int(
                bbox.get("ymin"),
                f"{field}.top_pressure_regions[{index}].bbox_tiles.ymin",
            ),
        )
        if previous_sort_key is not None and sort_key < previous_sort_key:
            raise RapidWrightMappingError(
                f"{field}.top_pressure_regions must be sorted deterministically"
            )
        previous_sort_key = sort_key
    return seen_region_ids


def _validate_congestion_and_pressure_overlap(
    overlap: Mapping[str, Any],
    field: str,
    *,
    vivado_area_ids: set[str],
    route_pressure_region_ids: set[str],
) -> None:
    vivado = overlap.get("vivado")
    if not isinstance(vivado, Mapping):
        raise RapidWrightMappingError(f"{field}.vivado must be an object")
    if vivado.get("source") != VIVADO_OVERLAP_SOURCE:
        raise RapidWrightMappingError(f"{field}.vivado.source mismatch")
    collected = vivado.get("collected")
    if not isinstance(collected, bool):
        raise RapidWrightMappingError(f"{field}.vivado.collected must be boolean")
    if collected is False:
        _non_empty_string(vivado.get("reason"), f"{field}.vivado.reason")
    areas = vivado.get("areas")
    if not isinstance(areas, Sequence) or isinstance(areas, (str, bytes, bytearray)):
        raise RapidWrightMappingError(f"{field}.vivado.areas must be a list")
    for index, area in enumerate(areas):
        if not isinstance(area, Mapping):
            raise RapidWrightMappingError(f"{field}.vivado.areas[{index}] must be an object")
        area_id = _non_empty_string(area.get("area_id"), f"{field}.vivado.areas[{index}].area_id")
        if area_id not in vivado_area_ids:
            raise RapidWrightMappingError(
                f"{field}.vivado.areas[{index}].area_id does not reference global summary"
            )
        _non_negative_int(area.get("level"), f"{field}.vivado.areas[{index}].level")
        _non_empty_string(area.get("direction"), f"{field}.vivado.areas[{index}].direction")
        fraction = _finite_number(
            area.get("fraction_route_pips_inside"),
            f"{field}.vivado.areas[{index}].fraction_route_pips_inside",
        )
        if fraction < 0.0 or fraction > 1.0:
            raise RapidWrightMappingError(
                f"{field}.vivado.areas[{index}].fraction_route_pips_inside must be in [0, 1]"
            )
        _non_negative_int(
            area.get("num_path_cells_inside"),
            f"{field}.vivado.areas[{index}].num_path_cells_inside",
        )
        _non_negative_int(
            area.get("num_path_route_pips_inside"),
            f"{field}.vivado.areas[{index}].num_path_route_pips_inside",
        )

    rapidwright_pressure = overlap.get("rapidwright_pressure")
    if not isinstance(rapidwright_pressure, Mapping):
        raise RapidWrightMappingError(f"{field}.rapidwright_pressure must be an object")
    if rapidwright_pressure.get("source") != RAPIDWRIGHT_PRESSURE_OVERLAP_SOURCE:
        raise RapidWrightMappingError(f"{field}.rapidwright_pressure.source mismatch")
    computed = rapidwright_pressure.get("computed")
    if not isinstance(computed, bool):
        raise RapidWrightMappingError(f"{field}.rapidwright_pressure.computed must be boolean")
    if computed is False:
        _non_empty_string(
            rapidwright_pressure.get("reason"),
            f"{field}.rapidwright_pressure.reason",
        )
    regions = rapidwright_pressure.get("regions")
    if not isinstance(regions, Sequence) or isinstance(regions, (str, bytes, bytearray)):
        raise RapidWrightMappingError(f"{field}.rapidwright_pressure.regions must be a list")
    for index, region in enumerate(regions):
        if not isinstance(region, Mapping):
            raise RapidWrightMappingError(
                f"{field}.rapidwright_pressure.regions[{index}] must be an object"
            )
        region_id = _non_empty_string(
            region.get("region_id"),
            f"{field}.rapidwright_pressure.regions[{index}].region_id",
        )
        if region_id not in route_pressure_region_ids:
            raise RapidWrightMappingError(
                f"{field}.rapidwright_pressure.regions[{index}].region_id "
                "does not reference global summary"
            )
        _non_negative_int(
            region.get("path_group_pips_inside_region"),
            f"{field}.rapidwright_pressure.regions[{index}].path_group_pips_inside_region",
        )
        fraction = _finite_number(
            region.get("fraction_worst_path_pips_inside"),
            f"{field}.rapidwright_pressure.regions[{index}].fraction_worst_path_pips_inside",
        )
        if fraction < 0.0 or fraction > 1.0:
            raise RapidWrightMappingError(
                f"{field}.rapidwright_pressure.regions[{index}].fraction_worst_path_pips_inside "
                "must be in [0, 1]"
            )


def _validate_bbox(value: Any, field: str) -> None:
    if not isinstance(value, Mapping):
        raise RapidWrightMappingError(f"{field} must be an object")
    xmin = _non_negative_int(value.get("xmin"), f"{field}.xmin")
    xmax = _non_negative_int(value.get("xmax"), f"{field}.xmax")
    ymin = _non_negative_int(value.get("ymin"), f"{field}.ymin")
    ymax = _non_negative_int(value.get("ymax"), f"{field}.ymax")
    if xmax < xmin or ymax < ymin:
        raise RapidWrightMappingError(f"{field} bounds are inverted")


def _validate_geometry_block(geometry: Mapping[str, Any], field: str) -> None:
    if geometry.get("source") != RAPIDWRIGHT_MAPPING_REPORT_SOURCE:
        raise RapidWrightMappingError(f"{field}.source mismatch")
    for key in (
        "launch_data_pin_xy",
        "capture_data_pin_centroid_xy",
        "endpoint_midpoint_xy",
        "interior_logic_centroid_xy",
    ):
        _validate_coordinate_or_unavailable(geometry.get(key), f"{field}.{key}")
    _validate_number_or_unavailable(
        geometry.get("capture_data_pin_spread_tiles"),
        f"{field}.capture_data_pin_spread_tiles",
        minimum=0.0,
    )
    _validate_number_or_unavailable(
        geometry.get("source_to_capture_centroid_distance_tiles"),
        f"{field}.source_to_capture_centroid_distance_tiles",
        minimum=0.0,
    )
    bbox = geometry.get("cell_bbox_tiles")
    if isinstance(bbox, Mapping):
        xmin = _non_negative_int(bbox.get("xmin"), f"{field}.cell_bbox_tiles.xmin")
        xmax = _non_negative_int(bbox.get("xmax"), f"{field}.cell_bbox_tiles.xmax")
        ymin = _non_negative_int(bbox.get("ymin"), f"{field}.cell_bbox_tiles.ymin")
        ymax = _non_negative_int(bbox.get("ymax"), f"{field}.cell_bbox_tiles.ymax")
        area = _non_negative_int(
            bbox.get("area_tiles2"),
            f"{field}.cell_bbox_tiles.area_tiles2",
        )
        if xmax < xmin or ymax < ymin:
            raise RapidWrightMappingError(f"{field}.cell_bbox_tiles bounds are inverted")
        if area != (xmax - xmin + 1) * (ymax - ymin + 1):
            raise RapidWrightMappingError(
                f"{field}.cell_bbox_tiles.area_tiles2 does not match bounds"
            )
    else:
        _validate_unavailable_object(bbox, f"{field}.cell_bbox_tiles")
    balance = geometry.get("logic_placement_balance")
    if not isinstance(balance, Mapping):
        raise RapidWrightMappingError(f"{field}.logic_placement_balance must be an object")
    if balance.get("definition") != "Interior logic cells only; excludes launch/capture endpoints.":
        raise RapidWrightMappingError(
            f"{field}.logic_placement_balance.definition mismatch"
        )
    if balance.get("available") is False:
        _validate_unavailable_object(balance, f"{field}.logic_placement_balance")
    else:
        for key in (
            "along_launch_to_capture_fraction",
            "source_side_cell_fraction",
            "sink_side_cell_fraction",
        ):
            value = _finite_number(balance.get(key), f"{field}.logic_placement_balance.{key}")
            if value < 0.0 or value > 1.0:
                raise RapidWrightMappingError(
                    f"{field}.logic_placement_balance.{key} must be in [0, 1]"
                )
        _validate_number_or_unavailable(
            balance.get("perpendicular_offset_tiles"),
            f"{field}.logic_placement_balance.perpendicular_offset_tiles",
            minimum=0.0,
        )
    _non_negative_int(geometry.get("clock_region_span"), f"{field}.clock_region_span")
    _validate_number_or_unavailable(
        geometry.get("clb_site_headroom_in_expanded_bbox"),
        f"{field}.clb_site_headroom_in_expanded_bbox",
        minimum=0.0,
        maximum=1.0,
    )
    mix = geometry.get("hard_block_endpoint_mix")
    if not isinstance(mix, Mapping):
        raise RapidWrightMappingError(f"{field}.hard_block_endpoint_mix must be an object")
    total = 0.0
    for key in ("clb", "bram", "dsp", "uram"):
        value = _finite_number(mix.get(key), f"{field}.hard_block_endpoint_mix.{key}")
        if value < 0.0 or value > 1.0:
            raise RapidWrightMappingError(
                f"{field}.hard_block_endpoint_mix.{key} must be in [0, 1]"
            )
        total += value
    classified_count = mix.get("classified_endpoint_count")
    if isinstance(classified_count, int) and not isinstance(classified_count, bool) and classified_count > 0:
        if abs(total - 1.0) > 0.000001:
            raise RapidWrightMappingError(
                f"{field}.hard_block_endpoint_mix fractions must sum to 1.0"
            )


def _validate_route_branch(
    branch: Mapping[str, Any],
    field: str,
    *,
    allow_private_keys: bool = False,
) -> None:
    if branch.get("source") != "RapidWright routed net/PIP traversal":
        raise RapidWrightMappingError(f"{field}.source mismatch")
    for key in ("net", "source_pin", "sink_pin"):
        _non_empty_string(branch.get(key), f"{field}.{key}")
    fanout = _non_negative_int(branch.get("fanout"), f"{field}.fanout")
    appears = _non_negative_int(
        branch.get("appears_in_path_count"),
        f"{field}.appears_in_path_count",
    )
    if appears <= 0:
        raise RapidWrightMappingError(f"{field}.appears_in_path_count must be positive")
    routed_length = _non_negative_int(
        branch.get("routed_length_tiles"),
        f"{field}.routed_length_tiles",
    )
    direct_distance = _non_negative_int(
        branch.get("direct_distance_tiles"),
        f"{field}.direct_distance_tiles",
    )
    _non_negative_int(branch.get("route_tile_count"), f"{field}.route_tile_count")
    _non_negative_int(branch.get("route_pip_count"), f"{field}.route_pip_count")
    detour_ratio = _finite_number(branch.get("detour_ratio"), f"{field}.detour_ratio")
    expected_ratio = (
        1.0
        if routed_length == 0
        else max(1.0, routed_length / max(1, direct_distance))
    )
    if detour_ratio < 1.0:
        raise RapidWrightMappingError(f"{field}.detour_ratio must be >= 1.0")
    if abs(detour_ratio - round(expected_ratio, 6)) > 0.000001:
        raise RapidWrightMappingError(
            f"{field}.detour_ratio does not match routed/direct distance"
        )
    if not isinstance(branch.get("clock_like"), bool):
        raise RapidWrightMappingError(f"{field}.clock_like must be boolean")
    if fanout < 0:
        raise RapidWrightMappingError(f"{field}.fanout must be non-negative")
    for forbidden_key in (
        "route_tile_keys",
        "route_pip_keys",
        "route_nodes",
        "pip_names",
        "root_cause",
        "recommended_action",
        "route_score",
    ):
        if allow_private_keys and forbidden_key in ("route_tile_keys", "route_pip_keys"):
            continue
        if forbidden_key in branch:
            raise RapidWrightMappingError(
                f"{field} includes LLM-out-of-scope field {forbidden_key!r}"
            )


def _validate_route_branch_detail(detail: Mapping[str, Any], field: str) -> None:
    _validate_route_branch(detail, field, allow_private_keys=True)
    for key in ("route_tile_keys", "route_pip_keys"):
        items = detail.get(key)
        if not isinstance(items, Sequence) or isinstance(
            items,
            (str, bytes, bytearray),
        ):
            raise RapidWrightMappingError(f"{field}.{key} must be a list")
        for index, item in enumerate(items):
            _non_empty_string(item, f"{field}.{key}[{index}]")
    if len(detail["route_tile_keys"]) != detail["route_tile_count"]:
        raise RapidWrightMappingError(f"{field}.route_tile_count does not match keys")
    if len(detail["route_pip_keys"]) != detail["route_pip_count"]:
        raise RapidWrightMappingError(f"{field}.route_pip_count does not match keys")
    _non_negative_int(detail.get("branch_index"), f"{field}.branch_index")
    _non_empty_string(
        detail.get("source_pin_resolution_mode"),
        f"{field}.source_pin_resolution_mode",
    )
    _non_empty_string(
        detail.get("sink_pin_resolution_mode"),
        f"{field}.sink_pin_resolution_mode",
    )


def _validate_route_branch_diagnostic(
    diagnostic: Mapping[str, Any],
    field: str,
) -> None:
    for key in ("candidate_group_id", "net", "source_pin", "sink_pin", "reason"):
        _non_empty_string(diagnostic.get(key), f"{field}.{key}")
    _non_negative_int(
        diagnostic.get("appears_in_path_count"),
        f"{field}.appears_in_path_count",
    )
    _non_negative_int(
        diagnostic.get("representative_path_rank"),
        f"{field}.representative_path_rank",
    )
    if not isinstance(diagnostic.get("omitted_from_snapshot"), bool):
        raise RapidWrightMappingError(f"{field}.omitted_from_snapshot must be boolean")


def _validate_fanout_block(fanout: Mapping[str, Any], field: str) -> None:
    if fanout.get("source") != "RapidWright netlist/connectivity":
        raise RapidWrightMappingError(f"{field}.source mismatch")
    _non_negative_int(fanout.get("hot_net_count"), f"{field}.hot_net_count")
    _non_negative_int(fanout.get("max_fanout"), f"{field}.max_fanout")
    score = _finite_number(fanout.get("sink_cluster_score_max"), f"{field}.sink_cluster_score_max")
    if score < 0.0 or score > 1.0:
        raise RapidWrightMappingError(f"{field}.sink_cluster_score_max must be in [0, 1]")
    hot_nets = fanout.get("top_hot_nets")
    if not isinstance(hot_nets, Sequence) or isinstance(
        hot_nets,
        (str, bytes, bytearray),
    ):
        raise RapidWrightMappingError(f"{field}.top_hot_nets must be a list")
    previous_sort_key: tuple[int, int, int, str] | None = None
    for index, hot_net in enumerate(hot_nets):
        if not isinstance(hot_net, Mapping):
            raise RapidWrightMappingError(f"{field}.top_hot_nets[{index}] must be an object")
        net_name = _non_empty_string(hot_net.get("net"), f"{field}.top_hot_nets[{index}].net")
        fanout_value = _non_negative_int(
            hot_net.get("fanout"),
            f"{field}.top_hot_nets[{index}].fanout",
        )
        coverage = _non_negative_int(
            hot_net.get("critical_group_coverage"),
            f"{field}.top_hot_nets[{index}].critical_group_coverage",
        )
        if coverage <= 0:
            raise RapidWrightMappingError(
                f"{field}.top_hot_nets[{index}].critical_group_coverage must be positive"
            )
        load_area_value = hot_net.get("load_bbox_area_tiles2")
        sort_area = -1
        if isinstance(load_area_value, Mapping):
            _validate_unavailable_object(
                load_area_value,
                f"{field}.top_hot_nets[{index}].load_bbox_area_tiles2",
            )
        else:
            sort_area = _non_negative_int(
                load_area_value,
                f"{field}.top_hot_nets[{index}].load_bbox_area_tiles2",
            )
        _validate_number_or_unavailable(
            hot_net.get("driver_to_load_centroid_distance_tiles"),
            f"{field}.top_hot_nets[{index}].driver_to_load_centroid_distance_tiles",
            minimum=0.0,
        )
        sort_key = (-coverage, -fanout_value, -sort_area, net_name)
        if previous_sort_key is not None and sort_key < previous_sort_key:
            raise RapidWrightMappingError(f"{field}.top_hot_nets must be sorted deterministically")
        previous_sort_key = sort_key


def _validate_coordinate_or_unavailable(value: Any, field: str) -> None:
    if isinstance(value, Mapping):
        _validate_unavailable_object(value, field)
        return
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise RapidWrightMappingError(f"{field} must be an [x, y] pair or unavailable object")
    if len(value) != 2:
        raise RapidWrightMappingError(f"{field} must contain two coordinates")
    _finite_number(value[0], f"{field}[0]")
    _finite_number(value[1], f"{field}[1]")


def _validate_number_or_unavailable(
    value: Any,
    field: str,
    *,
    minimum: float | None = None,
    maximum: float | None = None,
) -> None:
    if isinstance(value, Mapping):
        _validate_unavailable_object(value, field)
        return
    number = _finite_number(value, field)
    if minimum is not None and number < minimum:
        raise RapidWrightMappingError(f"{field} must be >= {minimum}")
    if maximum is not None and number > maximum:
        raise RapidWrightMappingError(f"{field} must be <= {maximum}")


def _validate_unavailable_object(value: Any, field: str) -> None:
    if not isinstance(value, Mapping):
        raise RapidWrightMappingError(f"{field} must be an unavailable object")
    if value.get("available") is not False:
        raise RapidWrightMappingError(f"{field}.available must be false")
    _non_empty_string(value.get("reason"), f"{field}.reason")


def _finite_number(value: Any, field: str) -> float:
    if isinstance(value, bool) or value is None:
        raise RapidWrightMappingError(f"{field} must be a finite number")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise RapidWrightMappingError(f"{field} must be a finite number") from exc
    if not math.isfinite(result):
        raise RapidWrightMappingError(f"{field} must be finite")
    return result


def _validate_snapshot(snapshot: Mapping[str, Any]) -> Mapping[str, Any]:
    if not isinstance(snapshot, Mapping):
        raise RapidWrightMappingError("candidate_path_group_snapshot must be an object")
    if snapshot.get("schema_version") != CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION:
        raise RapidWrightMappingError(
            "candidate_path_group_snapshot schema_version must be "
            f"{CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION!r}"
        )
    return snapshot


def _candidate_groups(snapshot: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    raw_groups = snapshot.get("candidate_path_groups")
    if not isinstance(raw_groups, Sequence) or isinstance(
        raw_groups,
        (str, bytes, bytearray),
    ):
        raise RapidWrightMappingError("candidate_path_groups must be a list")
    groups: list[Mapping[str, Any]] = []
    for index, group in enumerate(raw_groups):
        if not isinstance(group, Mapping):
            raise RapidWrightMappingError(
                f"candidate_path_groups[{index}] must be an object"
            )
        groups.append(group)
    return groups


def _path_records_by_candidate_group_id(
    vivado_path_export: VivadoCriticalPathExport | Mapping[str, Any],
    expected_target_clock: str,
    candidate_groups: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, list[Mapping[str, Any]]]:
    export = (
        vivado_path_export.to_dict()
        if isinstance(vivado_path_export, VivadoCriticalPathExport)
        else vivado_path_export
    )
    if not isinstance(export, Mapping):
        raise RapidWrightMappingError("vivado_path_export must be an object")
    if export.get("vivado_path_export_schema") != VIVADO_CRITICAL_PATH_EXPORT_SCHEMA:
        raise RapidWrightMappingError(
            "vivado_path_export_schema must be "
            f"{VIVADO_CRITICAL_PATH_EXPORT_SCHEMA!r}"
        )
    if export.get("target_clock") != expected_target_clock:
        raise RapidWrightMappingError("vivado_path_export target_clock mismatch")
    raw_paths = export.get("paths")
    if not isinstance(raw_paths, Sequence) or isinstance(
        raw_paths,
        (str, bytes, bytearray),
    ):
        raise RapidWrightMappingError("vivado_path_export.paths must be a list")
    records_by_group_id: dict[str, list[Mapping[str, Any]]] = {}
    if candidate_groups is not None:
        for group_index, group in enumerate(candidate_groups):
            if not isinstance(group, Mapping):
                raise RapidWrightMappingError(
                    f"candidate_groups[{group_index}] must be an object"
                )
            candidate_group_id = _non_empty_string(
                group.get("candidate_group_id"),
                f"candidate_groups[{group_index}].candidate_group_id",
            )
            selector = group.get("selector")
            if not isinstance(selector, Mapping):
                raise RapidWrightMappingError(
                    f"candidate_groups[{group_index}].selector must be an object"
                )
            group_kind = _non_empty_string(
                selector.get("group_kind"),
                f"candidate_groups[{group_index}].selector.group_kind",
            )
            if group_kind not in (
                GROUP_KIND_EXACT_SOURCE_TO_ENDPOINT,
                GROUP_KIND_THROUGH_BRANCH_SPLIT,
            ):
                raise RapidWrightMappingError(
                    f"unsupported candidate selector group_kind: {group_kind}"
                )
            canonical_selector = CandidatePathSelector(
                target_clock=expected_target_clock,
                group_kind=group_kind,
                timing_startpoint_pin=_non_empty_string(
                    selector.get("timing_startpoint_pin"),
                    f"candidate_groups[{group_index}].selector.timing_startpoint_pin",
                ),
                first_data_source_pin=_non_empty_string(
                    selector.get("first_data_source_pin"),
                    f"candidate_groups[{group_index}].selector.first_data_source_pin",
                ),
                through_data_pins=_string_sequence(
                    selector.get("through_data_pins"),
                    f"candidate_groups[{group_index}].selector.through_data_pins",
                ),
                timing_endpoint_pins=_string_sequence(
                    selector.get("timing_endpoint_pins"),
                    f"candidate_groups[{group_index}].selector.timing_endpoint_pins",
                ),
                selector_policy=_non_empty_string(
                    selector.get("selector_policy"),
                    f"candidate_groups[{group_index}].selector.selector_policy",
                ),
                selector_schema_version=_non_empty_string(
                    selector.get("selector_schema_version"),
                    f"candidate_groups[{group_index}].selector.selector_schema_version",
                ),
            )
            if candidate_group_id_for_selector(canonical_selector) != candidate_group_id:
                raise RapidWrightMappingError(
                    "candidate_group_id does not match canonical selector for "
                    f"{candidate_group_id}"
                )
            records_by_group_id[candidate_group_id] = [
                path
                for path in raw_paths
                if _path_matches_selector(path, canonical_selector)
            ]
        return records_by_group_id

    for index, path in enumerate(raw_paths):
        if not isinstance(path, Mapping):
            raise RapidWrightMappingError(f"vivado_path_export.paths[{index}] must be an object")
        first_data_source_pin = path.get("first_data_source_pin")
        if not isinstance(first_data_source_pin, str) or not first_data_source_pin.strip():
            continue
        selector = CandidatePathSelector(
            target_clock=expected_target_clock,
            group_kind=GROUP_KIND_EXACT_SOURCE_TO_ENDPOINT,
            timing_startpoint_pin=_non_empty_string(
                path.get("timing_startpoint_pin"),
                f"paths[{index}].timing_startpoint_pin",
            ),
            first_data_source_pin=first_data_source_pin,
            through_data_pins=[],
            timing_endpoint_pins=[
                _non_empty_string(
                    path.get("timing_endpoint_pin"),
                    f"paths[{index}].timing_endpoint_pin",
                )
            ],
            selector_policy=SELECTOR_POLICY_SETUP_SAME_CLOCK_EXACT_PINS,
        )
        records_by_group_id.setdefault(candidate_group_id_for_selector(selector), []).append(path)
    return records_by_group_id


def _path_matches_selector(
    path: Mapping[str, Any],
    selector: CandidatePathSelector,
) -> bool:
    if path.get("timing_startpoint_pin") != selector.timing_startpoint_pin:
        return False
    if path.get("first_data_source_pin") != selector.first_data_source_pin:
        return False
    if path.get("timing_endpoint_pin") not in set(selector.timing_endpoint_pins):
        return False
    if not selector.through_data_pins:
        return True
    path_pins = set(_string_sequence(path.get("ordered_pins"), "ordered_pins"))
    path_pins.update(_string_sequence(path.get("net_source_pins"), "net_source_pins"))
    path_pins.update(_string_sequence(path.get("net_sink_pins"), "net_sink_pins"))
    capture_data_pin = path.get("capture_data_pin")
    if isinstance(capture_data_pin, str) and capture_data_pin.strip():
        path_pins.add(capture_data_pin.strip())
    return all(pin in path_pins for pin in selector.through_data_pins)


def _checkpoint_payload(
    checkpoint: CheckpointIdentity | Mapping[str, Any],
) -> dict[str, Any]:
    payload = checkpoint.to_dict() if isinstance(checkpoint, CheckpointIdentity) else checkpoint
    if not isinstance(payload, Mapping):
        raise RapidWrightMappingError("checkpoint must be an object")
    path = _non_empty_string(payload.get("path"), "checkpoint.path")
    byte_count = _non_negative_int(payload.get("byte_count"), "checkpoint.byte_count")
    sha256 = _non_empty_string(payload.get("sha256"), "checkpoint.sha256")
    return {"path": path, "byte_count": byte_count, "sha256": sha256}


def _string_sequence(value: Any, field: str) -> list[str]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise RapidWrightMappingError(f"{field} must be a list of strings")
    return [_non_empty_string(item, f"{field}[{index}]") for index, item in enumerate(value)]


def _optional_pin(value: Any) -> list[str]:
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def _route_branch_observations(
    matching_paths: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    observations: list[dict[str, Any]] = []
    for path_index, path in enumerate(matching_paths):
        path_rank = _strict_int(path.get("path_rank"), f"paths[{path_index}].path_rank")
        ordered_nets = _string_sequence(path.get("ordered_nets"), "ordered_nets")
        net_source_pins = _string_sequence(path.get("net_source_pins"), "net_source_pins")
        net_sink_pins = _string_sequence(path.get("net_sink_pins"), "net_sink_pins")
        branch_limit = _path_limit_entry(path, "branch_records")
        branch_extraction = _path_branch_extraction(path)
        branch_source_limited = (
            isinstance(branch_limit, Mapping)
            and branch_limit.get("truncated_by_cap") is True
        ) or (
            isinstance(branch_extraction, Mapping)
            and branch_extraction.get("source_limited") is True
        )
        if (
            len(ordered_nets) != len(net_source_pins)
            or len(ordered_nets) != len(net_sink_pins)
        ):
            raise RapidWrightMappingError(
                "ordered_nets, net_source_pins, and net_sink_pins must align "
                f"for path_rank {path_rank}"
            )
        for net_index, (net, source_pin, sink_pin) in enumerate(
            zip(ordered_nets, net_source_pins, net_sink_pins, strict=True)
        ):
            observations.append(
                {
                    "path_rank": path_rank,
                    "net_index": net_index,
                    "net": net,
                    "source_pin": source_pin,
                    "sink_pin": sink_pin,
                    "source_limited": branch_source_limited,
                    "source_limit": (
                        _copy_json_like(branch_limit)
                        if isinstance(branch_limit, Mapping)
                        else None
                    ),
                    "branch_extraction": (
                        _copy_json_like(branch_extraction)
                        if isinstance(branch_extraction, Mapping)
                        else None
                    ),
                }
            )
    return observations


def _group_vivado_path_evidence_limits(
    group: Mapping[str, Any],
    matching_paths: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    existing = group.get("evidence_limits")
    if isinstance(existing, Mapping):
        _validate_vivado_path_evidence_limits(existing, "group.evidence_limits")
        return _copy_json_like(existing)
    limits_by_name: dict[str, dict[str, Any]] = {}
    source_limited = False
    for name in ("ordered_pins", "ordered_cells", "branch_records"):
        paths_with_truncation = 0
        max_observed_count = 0
        max_emitted_count = 0
        configured_limit: int | None = None
        for path in matching_paths:
            entry = _path_limit_entry(path, name)
            if not isinstance(entry, Mapping):
                continue
            limit = _non_negative_int(entry.get("limit"), f"{name}.limit")
            observed = _non_negative_int(
                entry.get("observed_count"),
                f"{name}.observed_count",
            )
            emitted = _non_negative_int(
                entry.get("emitted_count"),
                f"{name}.emitted_count",
            )
            configured_limit = limit if configured_limit is None else min(configured_limit, limit)
            max_observed_count = max(max_observed_count, observed)
            max_emitted_count = max(max_emitted_count, emitted)
            if entry.get("truncated_by_cap") is True:
                paths_with_truncation += 1
        source_limited = source_limited or paths_with_truncation > 0
        limits_by_name[name] = {
            "configured_limit": configured_limit,
            "paths_with_truncation": paths_with_truncation,
            "max_observed_count": max_observed_count,
            "max_emitted_count": max_emitted_count,
        }
    branch_extraction_summary = _branch_extraction_summary(matching_paths)
    source_limited = source_limited or branch_extraction_summary["source_limited"]
    return {
        "source": "Vivado timing path export",
        "status": "source_limited" if source_limited else "complete",
        "paths_considered": len(matching_paths),
        "source_limited": source_limited,
        "limits": limits_by_name,
        "branch_extraction": branch_extraction_summary,
        "notes": (
            [
                "RapidWright mapping received capped Vivado timing-path object "
                "or budget-limited branch evidence; omitted objects and branch "
                "pairs are not negative evidence."
            ]
            if source_limited
            else []
        ),
    }


def _path_limit_entry(path: Mapping[str, Any], name: str) -> Mapping[str, Any] | None:
    evidence_limits = path.get("evidence_limits")
    if not isinstance(evidence_limits, Mapping):
        return None
    limits = evidence_limits.get("limits")
    if not isinstance(limits, Mapping):
        return None
    entry = limits.get(name)
    return entry if isinstance(entry, Mapping) else None


def _path_branch_extraction(path: Mapping[str, Any]) -> Mapping[str, Any] | None:
    branch_extraction = path.get("branch_extraction")
    return branch_extraction if isinstance(branch_extraction, Mapping) else None


def _branch_extraction_summary(
    paths: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    paths_with_branch_pair_budget = 0
    paths_with_segment_budget = 0
    paths_with_source_limited = 0
    total_unscanned_adjacent_pair_upper_bound = 0
    total_segment_fallback_skipped = 0
    for path in paths:
        branch_extraction = _path_branch_extraction(path)
        if not isinstance(branch_extraction, Mapping):
            continue
        unscanned_upper = _non_negative_int(
            branch_extraction.get("unscanned_adjacent_pair_count_upper_bound", 0),
            "branch_extraction.unscanned_adjacent_pair_count_upper_bound",
        )
        segment_skipped = _non_negative_int(
            branch_extraction.get("segment_fallback_skipped_by_budget", 0),
            "branch_extraction.segment_fallback_skipped_by_budget",
        )
        if unscanned_upper > 0:
            paths_with_branch_pair_budget += 1
        if segment_skipped > 0:
            paths_with_segment_budget += 1
        if branch_extraction.get("source_limited") is True:
            paths_with_source_limited += 1
        total_unscanned_adjacent_pair_upper_bound += unscanned_upper
        total_segment_fallback_skipped += segment_skipped
    return {
        "source": "Vivado timing path adjacent pin pairs",
        "paths_considered": len(paths),
        "source_limited": paths_with_source_limited > 0,
        "paths_with_branch_pair_scan_budget_reached": paths_with_branch_pair_budget,
        "paths_with_segment_fallback_budget_reached": paths_with_segment_budget,
        "paths_with_source_limited_branch_extraction": paths_with_source_limited,
        "total_unscanned_adjacent_pair_count_upper_bound": (
            total_unscanned_adjacent_pair_upper_bound
        ),
        "total_segment_fallback_skipped_by_budget": total_segment_fallback_skipped,
    }


def _validate_vivado_path_evidence_limits(value: Mapping[str, Any], field: str) -> None:
    if value.get("source") != "Vivado timing path export":
        raise RapidWrightMappingError(f"{field}.source must be Vivado timing path export")
    if not isinstance(value.get("source_limited"), bool):
        raise RapidWrightMappingError(f"{field}.source_limited must be boolean")
    limits = value.get("limits")
    if not isinstance(limits, Mapping):
        raise RapidWrightMappingError(f"{field}.limits must be an object")
    _validate_finite_json(value)


def _unique_ordered(values: Sequence[str] | Any) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        if value is None:
            continue
        text = str(value).strip()
        if not text or text in seen:
            continue
        seen.add(text)
        result.append(text)
    return result


def _cell_name_from_pin(pin_name: str) -> str | None:
    slash_index = pin_name.rfind("/")
    if slash_index <= 0:
        return None
    cell_name = pin_name[:slash_index].strip()
    return cell_name or None


def _non_empty_string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise RapidWrightMappingError(f"{field} must be a non-empty string")
    return value.strip()


def _strict_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or value is None:
        raise RapidWrightMappingError(f"{field} must be an integer")
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise RapidWrightMappingError(f"{field} must be an integer") from exc
    if float(result) != float(value):
        raise RapidWrightMappingError(f"{field} must be an integer")
    return result


def _non_negative_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or value is None:
        raise RapidWrightMappingError(f"{field} must be a non-negative integer")
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise RapidWrightMappingError(f"{field} must be a non-negative integer") from exc
    if result < 0 or float(result) != float(value):
        raise RapidWrightMappingError(f"{field} must be a non-negative integer")
    return result


def _validate_finite_json(value: Any) -> None:
    if isinstance(value, Mapping):
        for key, item in value.items():
            if not isinstance(key, str) or not key:
                raise RapidWrightMappingError("JSON object keys must be non-empty strings")
            _validate_finite_json(item)
        return
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        for item in value:
            _validate_finite_json(item)
        return
    if isinstance(value, float) and not math.isfinite(value):
        raise RapidWrightMappingError("RapidWright mapping report contains a non-finite number")


def _ensure_no_forbidden_fields(value: Any) -> None:
    if isinstance(value, Mapping):
        for key, item in value.items():
            if key in _FORBIDDEN_REPORT_FIELDS:
                raise RapidWrightMappingError(
                    f"RapidWright mapping report includes out-of-scope field {key!r}"
                )
            _ensure_no_forbidden_fields(item)
        return
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        for item in value:
            _ensure_no_forbidden_fields(item)


def _ensure_no_enrichment_forbidden_fields(value: Any) -> None:
    forbidden = {
        "route_bbox_tiles",
        "route_centroid_xy",
        "route_detour_shape",
        "hard_block_route_crossing_score",
        "direct_distance",
        "routed_length",
        "route_pressure",
        "route_pressure_windows",
        "fanout_hot_nets",
        "route_fragility_score",
        "congestion_available",
        "congestion_score",
        "root_cause",
        "root_cause_label",
        "recommended_action",
        "recommended_actions",
        "action_score",
        "action_scores",
        "pathology_guess",
        "centroid_xy",
    }
    if isinstance(value, Mapping):
        for key, item in value.items():
            if key == "mapping_report":
                continue
            if key in forbidden:
                raise RapidWrightMappingError(
                    f"RapidWright enrichment report includes out-of-scope field {key!r}"
                )
            _ensure_no_enrichment_forbidden_fields(item)
        return
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        for item in value:
            _ensure_no_enrichment_forbidden_fields(item)


def _copy_json_like(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _copy_json_like(item) for key, item in value.items()}
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [_copy_json_like(item) for item in value]
    return value


def _same_path(left: Any, right: Any) -> bool:
    if not isinstance(left, str) or not isinstance(right, str):
        return False
    return Path(left).expanduser().resolve() == Path(right).expanduser().resolve()
