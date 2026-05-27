from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fpl26_agent.feature_extraction_limits import validate_feature_extraction_limit
from fpl26_agent.features.candidate_groups import (
    GROUP_KIND_EXACT_STARTPOINT_TO_ENDPOINT,
    SELECTOR_POLICY_SETUP_SAME_CLOCK_EXACT_PINS,
)
from fpl26_agent.features.contracts import (
    CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION,
    CandidatePathSelector,
    ContractValidationError,
    candidate_group_id_for_selector,
)
from fpl26_agent.features.path_group_creation import (
    GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
    GROUP_KIND_EXACT_SEED_BOUNDARY,
)
from fpl26_agent.features.vivado_timing import (
    PATH_GROUP_SEED_POOL_EXPORT_SCHEMA,
    VIVADO_CRITICAL_PATH_EXPORT_SCHEMA,
    VivadoCriticalPathExport,
    VivadoPathGroupSeedPoolExport,
)
from fpl26_agent.types import CheckpointIdentity


RAPIDWRIGHT_MAPPING_REPORT_SCHEMA = "rapidwright_mapping_report_v1"
RAPIDWRIGHT_ENRICHMENT_SCHEMA = "rapidwright_enrichment_v1"
RAPIDWRIGHT_MAPPING_REPORT_SOURCE = "RapidWright routed DCP"
PATH_GROUP_PREDICATE_MAPPING_PAYLOAD_SCHEMA = (
    "path_group_predicate_mapping_payload_v1"
)
PATH_GROUP_PREDICATE_MAPPING_PAYLOAD_ARTIFACT = (
    "path_group_predicate_mapping_payload.json"
)
PATH_GROUP_PREDICATE_MAPPING_REPORT_ARTIFACT = (
    "path_group_predicate_rapidwright_mapping_report.json"
)
PATH_GROUP_PREDICATE_ENRICHMENT_ARTIFACT = (
    "path_group_predicate_rapidwright_enrichment.json"
)
PATH_GROUP_PREDICATE_CROSS_GROUP_CONTEXT_ARTIFACT = (
    "path_group_predicate_cross_group_context.json"
)
PATH_GROUP_PREDICATE_CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT = (
    "path_group_predicate_cross_group_context_diagnostics.json"
)
VIVADO_CONGESTION_SOURCE = "report_design_analysis -congestion"
VIVADO_CONGESTION_DEFINITION = (
    "Vivado-reported congestion area; level is tool-reported square side length, "
    "not low/medium/high."
)
RAPIDWRIGHT_PRESSURE_SOURCE = "routed_dcp"
RAPIDWRIGHT_PRESSURE_DEFINITION = (
    "Post-route routed-resource usage proxy; not Vivado congestion."
)
RAPIDWRIGHT_PRESSURE_SCOPE_FULL = "full_routed_dcp"
RAPIDWRIGHT_PRESSURE_MODE_FULL = "full_design"
RAPIDWRIGHT_PRESSURE_CACHE_STATUSES = {"computed", "hit", "disabled"}
RAPIDWRIGHT_PRESSURE_CACHE_LOOKUP_STATUSES = {"miss", "hit", "disabled"}
RAPIDWRIGHT_PRESSURE_STATUSES = {
    "computed",
    "cache_reused",
    "unavailable",
    "cache_reused_unavailable",
}
VIVADO_OVERLAP_SOURCE = "overlap with vivado_congestion_summary areas"
RAPIDWRIGHT_PRESSURE_OVERLAP_SOURCE = "overlap with RapidWright pressure windows"
RW_MAPPING_MAX_REPRESENTATIVE_PATHS_PER_GROUP_DEFAULT = 256
RW_MAPPING_MAX_ORDERED_PINS_PER_GROUP_DEFAULT = 8192
RW_MAPPING_MAX_ORDERED_CELLS_PER_GROUP_DEFAULT = 8192
RW_MAPPING_MAX_ORDERED_NETS_PER_GROUP_DEFAULT = 8192
RW_MAPPING_MAX_ROUTE_BRANCH_OBSERVATIONS_PER_GROUP_DEFAULT = 8192
RW_ROUTE_BRANCH_CANDIDATE_EVALUATION_LIMIT_DEFAULT = 256
RW_MAX_EMITTED_ROUTE_BRANCHES_PER_GROUP_DEFAULT = 64
RW_ROUTE_BRANCH_DIAGNOSTIC_EMIT_LIMIT_DEFAULT = 1024
RW_MAX_NET_PIPS_FOR_BRANCH_GEOMETRY_DEFAULT = 65536
RW_MAX_BRANCH_WALK_PIPS_DEFAULT = 32768
RW_HOT_NET_EVALUATION_LIMIT_DEFAULT = 128
RW_MAX_EMITTED_HOT_NETS_PER_GROUP_DEFAULT = 32
RW_MAX_HOT_NET_SINK_PINS_DEFAULT = 8192
RW_FANOUT_DIAGNOSTIC_EMIT_LIMIT_DEFAULT = 1024
RW_ROUTE_PRESSURE_WINDOW_WIDTH_TILES_DEFAULT = 5
RW_ROUTE_PRESSURE_WINDOW_HEIGHT_TILES_DEFAULT = 5
RW_MAX_ROUTE_PRESSURE_REGIONS_DEFAULT = 25
RW_MAX_OVERLAP_REGIONS_PER_GROUP_DEFAULT = 25
RW_CLB_HEADROOM_EXPANSION_TILES_DEFAULT = 8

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


@dataclass(frozen=True)
class RapidWrightMappingPayloadConfig:
    max_representative_paths_per_group: int = (
        RW_MAPPING_MAX_REPRESENTATIVE_PATHS_PER_GROUP_DEFAULT
    )
    max_ordered_pins_per_group: int = RW_MAPPING_MAX_ORDERED_PINS_PER_GROUP_DEFAULT
    max_ordered_cells_per_group: int = RW_MAPPING_MAX_ORDERED_CELLS_PER_GROUP_DEFAULT
    max_ordered_nets_per_group: int = RW_MAPPING_MAX_ORDERED_NETS_PER_GROUP_DEFAULT
    max_route_branch_observations_per_group: int = (
        RW_MAPPING_MAX_ROUTE_BRANCH_OBSERVATIONS_PER_GROUP_DEFAULT
    )

    def __post_init__(self) -> None:
        validate_feature_extraction_limit(
            self.max_representative_paths_per_group,
            "rw_mapping_max_representative_paths_per_group",
            exception_type=RapidWrightMappingError,
        )
        validate_feature_extraction_limit(
            self.max_ordered_pins_per_group,
            "rw_mapping_max_ordered_pins_per_group",
            exception_type=RapidWrightMappingError,
        )
        validate_feature_extraction_limit(
            self.max_ordered_cells_per_group,
            "rw_mapping_max_ordered_cells_per_group",
            exception_type=RapidWrightMappingError,
        )
        validate_feature_extraction_limit(
            self.max_ordered_nets_per_group,
            "rw_mapping_max_ordered_nets_per_group",
            exception_type=RapidWrightMappingError,
        )
        validate_feature_extraction_limit(
            self.max_route_branch_observations_per_group,
            "rw_mapping_max_route_branch_observations_per_group",
            exception_type=RapidWrightMappingError,
        )

    def limits_dict(self) -> dict[str, int]:
        return {
            "representative_paths_per_group": int(
                self.max_representative_paths_per_group
            ),
            "ordered_pins_per_group": int(self.max_ordered_pins_per_group),
            "ordered_cells_per_group": int(self.max_ordered_cells_per_group),
            "ordered_nets_per_group": int(self.max_ordered_nets_per_group),
            "route_branch_observations_per_group": int(
                self.max_route_branch_observations_per_group
            ),
        }


def build_candidate_group_mapping_payload(
    *,
    checkpoint: CheckpointIdentity | Mapping[str, Any],
    candidate_path_group_snapshot: Mapping[str, Any],
    vivado_path_export: VivadoCriticalPathExport | Mapping[str, Any],
    mapping_only: bool = True,
    high_fanout_min: int | None = None,
    vivado_congestion_summary: Mapping[str, Any] | None = None,
    rw_mapping_max_representative_paths_per_group: int = (
        RW_MAPPING_MAX_REPRESENTATIVE_PATHS_PER_GROUP_DEFAULT
    ),
    rw_mapping_max_ordered_pins_per_group: int = (
        RW_MAPPING_MAX_ORDERED_PINS_PER_GROUP_DEFAULT
    ),
    rw_mapping_max_ordered_cells_per_group: int = (
        RW_MAPPING_MAX_ORDERED_CELLS_PER_GROUP_DEFAULT
    ),
    rw_mapping_max_ordered_nets_per_group: int = (
        RW_MAPPING_MAX_ORDERED_NETS_PER_GROUP_DEFAULT
    ),
    rw_mapping_max_route_branch_observations_per_group: int = (
        RW_MAPPING_MAX_ROUTE_BRANCH_OBSERVATIONS_PER_GROUP_DEFAULT
    ),
    rw_route_branch_candidate_evaluation_limit: int = (
        RW_ROUTE_BRANCH_CANDIDATE_EVALUATION_LIMIT_DEFAULT
    ),
    rw_max_emitted_route_branches_per_group: int = (
        RW_MAX_EMITTED_ROUTE_BRANCHES_PER_GROUP_DEFAULT
    ),
    rw_route_branch_diagnostic_emit_limit: int = (
        RW_ROUTE_BRANCH_DIAGNOSTIC_EMIT_LIMIT_DEFAULT
    ),
    rw_max_net_pips_for_branch_geometry: int = (
        RW_MAX_NET_PIPS_FOR_BRANCH_GEOMETRY_DEFAULT
    ),
    rw_max_branch_walk_pips: int = RW_MAX_BRANCH_WALK_PIPS_DEFAULT,
    rw_hot_net_evaluation_limit: int = RW_HOT_NET_EVALUATION_LIMIT_DEFAULT,
    rw_max_emitted_hot_nets_per_group: int = (
        RW_MAX_EMITTED_HOT_NETS_PER_GROUP_DEFAULT
    ),
    rw_max_hot_net_sink_pins: int = RW_MAX_HOT_NET_SINK_PINS_DEFAULT,
    rw_fanout_diagnostic_emit_limit: int = RW_FANOUT_DIAGNOSTIC_EMIT_LIMIT_DEFAULT,
    rw_route_pressure_window_width_tiles: int = (
        RW_ROUTE_PRESSURE_WINDOW_WIDTH_TILES_DEFAULT
    ),
    rw_route_pressure_window_height_tiles: int = (
        RW_ROUTE_PRESSURE_WINDOW_HEIGHT_TILES_DEFAULT
    ),
    rw_max_route_pressure_regions: int = RW_MAX_ROUTE_PRESSURE_REGIONS_DEFAULT,
    rw_max_overlap_regions_per_group: int = RW_MAX_OVERLAP_REGIONS_PER_GROUP_DEFAULT,
    rw_clb_headroom_expansion_tiles: int = RW_CLB_HEADROOM_EXPANSION_TILES_DEFAULT,
) -> dict[str, Any]:
    payload_config = RapidWrightMappingPayloadConfig(
        max_representative_paths_per_group=(
            rw_mapping_max_representative_paths_per_group
        ),
        max_ordered_pins_per_group=rw_mapping_max_ordered_pins_per_group,
        max_ordered_cells_per_group=rw_mapping_max_ordered_cells_per_group,
        max_ordered_nets_per_group=rw_mapping_max_ordered_nets_per_group,
        max_route_branch_observations_per_group=(
            rw_mapping_max_route_branch_observations_per_group
        ),
    )
    route_branch_candidate_evaluation_limit = validate_feature_extraction_limit(
        rw_route_branch_candidate_evaluation_limit,
        "rw_route_branch_candidate_evaluation_limit",
        exception_type=RapidWrightMappingError,
    )
    max_emitted_route_branches_per_group = validate_feature_extraction_limit(
        rw_max_emitted_route_branches_per_group,
        "rw_max_emitted_route_branches_per_group",
        exception_type=RapidWrightMappingError,
    )
    route_branch_diagnostic_emit_limit = validate_feature_extraction_limit(
        rw_route_branch_diagnostic_emit_limit,
        "rw_route_branch_diagnostic_emit_limit",
        exception_type=RapidWrightMappingError,
    )
    max_net_pips_for_branch_geometry = validate_feature_extraction_limit(
        rw_max_net_pips_for_branch_geometry,
        "rw_max_net_pips_for_branch_geometry",
        exception_type=RapidWrightMappingError,
    )
    max_branch_walk_pips = validate_feature_extraction_limit(
        rw_max_branch_walk_pips,
        "rw_max_branch_walk_pips",
        exception_type=RapidWrightMappingError,
    )
    hot_net_evaluation_limit = validate_feature_extraction_limit(
        rw_hot_net_evaluation_limit,
        "rw_hot_net_evaluation_limit",
        exception_type=RapidWrightMappingError,
    )
    max_emitted_hot_nets_per_group = validate_feature_extraction_limit(
        rw_max_emitted_hot_nets_per_group,
        "rw_max_emitted_hot_nets_per_group",
        exception_type=RapidWrightMappingError,
    )
    max_hot_net_sink_pins = validate_feature_extraction_limit(
        rw_max_hot_net_sink_pins,
        "rw_max_hot_net_sink_pins",
        exception_type=RapidWrightMappingError,
    )
    fanout_diagnostic_emit_limit = validate_feature_extraction_limit(
        rw_fanout_diagnostic_emit_limit,
        "rw_fanout_diagnostic_emit_limit",
        exception_type=RapidWrightMappingError,
    )
    route_pressure_window_width_tiles = validate_feature_extraction_limit(
        rw_route_pressure_window_width_tiles,
        "rw_route_pressure_window_width_tiles",
        exception_type=RapidWrightMappingError,
    )
    route_pressure_window_height_tiles = validate_feature_extraction_limit(
        rw_route_pressure_window_height_tiles,
        "rw_route_pressure_window_height_tiles",
        exception_type=RapidWrightMappingError,
    )
    max_route_pressure_regions = validate_feature_extraction_limit(
        rw_max_route_pressure_regions,
        "rw_max_route_pressure_regions",
        exception_type=RapidWrightMappingError,
    )
    max_overlap_regions_per_group = validate_feature_extraction_limit(
        rw_max_overlap_regions_per_group,
        "rw_max_overlap_regions_per_group",
        exception_type=RapidWrightMappingError,
    )
    clb_headroom_expansion_tiles = validate_feature_extraction_limit(
        rw_clb_headroom_expansion_tiles,
        "rw_clb_headroom_expansion_tiles",
        exception_type=RapidWrightMappingError,
    )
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
        try:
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
        except ContractValidationError as exc:
            raise RapidWrightMappingError(
                f"invalid candidate selector for {candidate_group_id}: {exc}"
            ) from exc
        if candidate_group_id_for_selector(canonical_selector) != candidate_group_id:
            raise RapidWrightMappingError(
                f"candidate_group_id does not match canonical selector for {candidate_group_id}"
            )

        matching_paths = _sort_paths_by_rank(path_records.get(candidate_group_id, []))
        if not matching_paths:
            raise RapidWrightMappingError(
                "No representative Vivado path records matched emitted candidate group "
                f"{candidate_group_id}"
            )

        representative_paths = _select_representative_paths(
            matching_paths,
            group,
            payload_config.max_representative_paths_per_group,
            candidate_group_id,
        )
        capture_data_pins = _unique_ordered(
            pin
            for path in representative_paths
            for pin in _optional_pin(path.get("capture_data_pin"))
        )
        all_route_branch_observations = _route_branch_observations(matching_paths)
        selected_route_branch_observations = _route_branch_observations(
            representative_paths
        )
        route_branch_observations = selected_route_branch_observations[
            : payload_config.max_route_branch_observations_per_group
        ]

        required_pins = _unique_ordered(
            [
                canonical_selector.timing_startpoint_pin,
                canonical_selector.first_data_source_pin,
                *canonical_selector.timing_endpoint_pins,
                *capture_data_pins,
            ]
        )
        source_ordered_pins = _unique_ordered(
            [
                *required_pins,
                *_pins_from_paths(matching_paths),
            ]
        )
        candidate_ordered_pins = _unique_ordered(
            [
                *required_pins,
                *_pins_from_paths(representative_paths),
            ]
        )
        ordered_pins = _cap_unique_payload_values(
            required_values=required_pins,
            candidate_values=candidate_ordered_pins,
            limit=payload_config.max_ordered_pins_per_group,
            family_name="ordered_pins",
            candidate_group_id=candidate_group_id,
        )

        required_cells = _unique_ordered(
            cell for pin in required_pins for cell in _optional_cell_name_from_pin(pin)
        )
        source_ordered_cells = _unique_ordered(
            [
                *required_cells,
                *_cells_from_paths(matching_paths),
                *(
                    cell
                    for pin in source_ordered_pins
                    for cell in _optional_cell_name_from_pin(pin)
                ),
            ]
        )
        candidate_ordered_cells = _unique_ordered(
            [
                *required_cells,
                *_cells_from_paths(representative_paths),
                *(
                    cell
                    for pin in ordered_pins
                    for cell in _optional_cell_name_from_pin(pin)
                ),
            ]
        )
        ordered_cells = _cap_unique_payload_values(
            required_values=required_cells,
            candidate_values=candidate_ordered_cells,
            limit=payload_config.max_ordered_cells_per_group,
            family_name="ordered_cells",
            candidate_group_id=candidate_group_id,
        )

        required_nets = _unique_ordered(
            observation["net"] for observation in route_branch_observations
        )
        source_ordered_nets = _unique_ordered(_nets_from_paths(matching_paths))
        candidate_ordered_nets = _unique_ordered(
            [
                *required_nets,
                *_nets_from_paths(representative_paths),
            ]
        )
        ordered_nets = _cap_unique_payload_values(
            required_values=required_nets,
            candidate_values=candidate_ordered_nets,
            limit=payload_config.max_ordered_nets_per_group,
            family_name="ordered_nets",
            candidate_group_id=candidate_group_id,
        )
        vivado_path_evidence_limits = _group_vivado_path_evidence_limits(
            group,
            matching_paths,
        )
        mapping_payload_limits = _mapping_payload_limits_metadata(
            config=payload_config,
            matching_paths=matching_paths,
            representative_paths=representative_paths,
            source_ordered_pins=source_ordered_pins,
            emitted_ordered_pins=ordered_pins,
            source_ordered_cells=source_ordered_cells,
            emitted_ordered_cells=ordered_cells,
            source_ordered_nets=source_ordered_nets,
            emitted_ordered_nets=ordered_nets,
            all_route_branch_observations=all_route_branch_observations,
            selected_route_branch_observations=selected_route_branch_observations,
            emitted_route_branch_observations=route_branch_observations,
            vivado_path_evidence_limits=vivado_path_evidence_limits,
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
                "route_branch_observations": route_branch_observations,
                "vivado_path_evidence_limits": vivado_path_evidence_limits,
                "mapping_payload_limits": mapping_payload_limits,
                "representative_path_count": len(representative_paths),
                "matching_path_count": len(matching_paths),
            }
        )

    payload: dict[str, Any] = {
        "checkpoint": checkpoint_payload,
        "mapping_only": bool(mapping_only),
        "candidate_path_group_snapshot_schema": snapshot["schema_version"],
        "target_clock": target_clock,
        "candidate_group_count": len(groups_payload),
        "candidate_groups": groups_payload,
        "rw_route_branch_candidate_evaluation_limit": (
            route_branch_candidate_evaluation_limit
        ),
        "rw_max_emitted_route_branches_per_group": (
            max_emitted_route_branches_per_group
        ),
        "rw_route_branch_diagnostic_emit_limit": route_branch_diagnostic_emit_limit,
        "rw_max_net_pips_for_branch_geometry": max_net_pips_for_branch_geometry,
        "rw_max_branch_walk_pips": max_branch_walk_pips,
        "rw_hot_net_evaluation_limit": hot_net_evaluation_limit,
        "rw_max_emitted_hot_nets_per_group": max_emitted_hot_nets_per_group,
        "rw_max_hot_net_sink_pins": max_hot_net_sink_pins,
        "rw_fanout_diagnostic_emit_limit": fanout_diagnostic_emit_limit,
        "rw_route_pressure_window_width_tiles": route_pressure_window_width_tiles,
        "rw_route_pressure_window_height_tiles": route_pressure_window_height_tiles,
        "rw_max_route_pressure_regions": max_route_pressure_regions,
        "rw_max_overlap_regions_per_group": max_overlap_regions_per_group,
        "rw_clb_headroom_expansion_tiles": clb_headroom_expansion_tiles,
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


def build_path_group_predicate_mapping_payload(
    *,
    checkpoint: CheckpointIdentity | Mapping[str, Any],
    seed_pool_export: VivadoPathGroupSeedPoolExport | Mapping[str, Any],
    path_group_clustering: Mapping[str, Any] | object,
    generated_tcl: Mapping[str, Any] | object | None = None,
    mapping_only: bool = True,
    high_fanout_min: int | None = None,
    vivado_congestion_summary: Mapping[str, Any] | None = None,
    rw_mapping_max_representative_paths_per_group: int = (
        RW_MAPPING_MAX_REPRESENTATIVE_PATHS_PER_GROUP_DEFAULT
    ),
    rw_mapping_max_ordered_pins_per_group: int = (
        RW_MAPPING_MAX_ORDERED_PINS_PER_GROUP_DEFAULT
    ),
    rw_mapping_max_ordered_cells_per_group: int = (
        RW_MAPPING_MAX_ORDERED_CELLS_PER_GROUP_DEFAULT
    ),
    rw_mapping_max_ordered_nets_per_group: int = (
        RW_MAPPING_MAX_ORDERED_NETS_PER_GROUP_DEFAULT
    ),
    rw_mapping_max_route_branch_observations_per_group: int = (
        RW_MAPPING_MAX_ROUTE_BRANCH_OBSERVATIONS_PER_GROUP_DEFAULT
    ),
    rw_route_branch_candidate_evaluation_limit: int = (
        RW_ROUTE_BRANCH_CANDIDATE_EVALUATION_LIMIT_DEFAULT
    ),
    rw_max_emitted_route_branches_per_group: int = (
        RW_MAX_EMITTED_ROUTE_BRANCHES_PER_GROUP_DEFAULT
    ),
    rw_route_branch_diagnostic_emit_limit: int = (
        RW_ROUTE_BRANCH_DIAGNOSTIC_EMIT_LIMIT_DEFAULT
    ),
    rw_max_net_pips_for_branch_geometry: int = (
        RW_MAX_NET_PIPS_FOR_BRANCH_GEOMETRY_DEFAULT
    ),
    rw_max_branch_walk_pips: int = RW_MAX_BRANCH_WALK_PIPS_DEFAULT,
    rw_hot_net_evaluation_limit: int = RW_HOT_NET_EVALUATION_LIMIT_DEFAULT,
    rw_max_emitted_hot_nets_per_group: int = (
        RW_MAX_EMITTED_HOT_NETS_PER_GROUP_DEFAULT
    ),
    rw_max_hot_net_sink_pins: int = RW_MAX_HOT_NET_SINK_PINS_DEFAULT,
    rw_fanout_diagnostic_emit_limit: int = RW_FANOUT_DIAGNOSTIC_EMIT_LIMIT_DEFAULT,
    rw_route_pressure_window_width_tiles: int = (
        RW_ROUTE_PRESSURE_WINDOW_WIDTH_TILES_DEFAULT
    ),
    rw_route_pressure_window_height_tiles: int = (
        RW_ROUTE_PRESSURE_WINDOW_HEIGHT_TILES_DEFAULT
    ),
    rw_max_route_pressure_regions: int = RW_MAX_ROUTE_PRESSURE_REGIONS_DEFAULT,
    rw_max_overlap_regions_per_group: int = RW_MAX_OVERLAP_REGIONS_PER_GROUP_DEFAULT,
    rw_clb_headroom_expansion_tiles: int = RW_CLB_HEADROOM_EXPANSION_TILES_DEFAULT,
) -> dict[str, Any]:
    payload_config = RapidWrightMappingPayloadConfig(
        max_representative_paths_per_group=(
            rw_mapping_max_representative_paths_per_group
        ),
        max_ordered_pins_per_group=rw_mapping_max_ordered_pins_per_group,
        max_ordered_cells_per_group=rw_mapping_max_ordered_cells_per_group,
        max_ordered_nets_per_group=rw_mapping_max_ordered_nets_per_group,
        max_route_branch_observations_per_group=(
            rw_mapping_max_route_branch_observations_per_group
        ),
    )
    runtime_limits = _validated_worker_runtime_limits(
        rw_route_branch_candidate_evaluation_limit=(
            rw_route_branch_candidate_evaluation_limit
        ),
        rw_max_emitted_route_branches_per_group=rw_max_emitted_route_branches_per_group,
        rw_route_branch_diagnostic_emit_limit=rw_route_branch_diagnostic_emit_limit,
        rw_max_net_pips_for_branch_geometry=rw_max_net_pips_for_branch_geometry,
        rw_max_branch_walk_pips=rw_max_branch_walk_pips,
        rw_hot_net_evaluation_limit=rw_hot_net_evaluation_limit,
        rw_max_emitted_hot_nets_per_group=rw_max_emitted_hot_nets_per_group,
        rw_max_hot_net_sink_pins=rw_max_hot_net_sink_pins,
        rw_fanout_diagnostic_emit_limit=rw_fanout_diagnostic_emit_limit,
        rw_route_pressure_window_width_tiles=rw_route_pressure_window_width_tiles,
        rw_route_pressure_window_height_tiles=rw_route_pressure_window_height_tiles,
        rw_max_route_pressure_regions=rw_max_route_pressure_regions,
        rw_max_overlap_regions_per_group=rw_max_overlap_regions_per_group,
        rw_clb_headroom_expansion_tiles=rw_clb_headroom_expansion_tiles,
    )
    seed_pool = _validate_seed_pool_export(seed_pool_export)
    target_clock = _non_empty_string(seed_pool.get("target_clock"), "seed_pool.target_clock")
    seed_paths_by_id = _seed_pool_paths_by_id(seed_pool)
    clustering = _mapping_from_object(path_group_clustering, "path_group_clustering")
    groups = _path_group_predicate_groups(clustering)
    generated_tcl_by_group = _generated_tcl_by_group_name(generated_tcl)

    groups_payload: list[dict[str, Any]] = []
    seen_group_ids: set[str] = set()
    for index, group in enumerate(groups):
        group_payload = _path_group_predicate_payload(
            group=group,
            group_index=index,
            seed_paths_by_id=seed_paths_by_id,
            generated_tcl_by_group=generated_tcl_by_group,
            payload_config=payload_config,
        )
        candidate_group_id = group_payload["candidate_group_id"]
        if candidate_group_id in seen_group_ids:
            raise RapidWrightMappingError(
                f"duplicate predicate candidate_group_id: {candidate_group_id}"
            )
        seen_group_ids.add(candidate_group_id)
        groups_payload.append(group_payload)

    payload: dict[str, Any] = {
        "schema_version": PATH_GROUP_PREDICATE_MAPPING_PAYLOAD_SCHEMA,
        "source": "fpl26_agent.features.rapidwright_mapping",
        "checkpoint": _checkpoint_payload(checkpoint),
        "mapping_only": bool(mapping_only),
        "target_clock": target_clock,
        "candidate_group_count": len(groups_payload),
        "candidate_groups": groups_payload,
        "seed_pool_export_schema": seed_pool.get("path_group_seed_pool_export_schema"),
        "path_group_clustering_schema": clustering.get("schema_version"),
        "mapping_payload_limits": payload_config.limits_dict(),
        **runtime_limits,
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
    _validate_finite_json(payload)
    return payload


def build_path_group_predicate_cross_group_snapshot(
    predicate_mapping_payload: Mapping[str, Any],
    rapidwright_enrichment: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    payload = _validate_path_group_predicate_mapping_payload(
        predicate_mapping_payload
    )
    groups = _predicate_payload_groups(payload)
    enrichment_by_id: dict[str, Mapping[str, Any]] = {}
    if rapidwright_enrichment is not None:
        raw_enrichment_groups = rapidwright_enrichment.get("candidate_groups")
        if not isinstance(raw_enrichment_groups, Sequence) or isinstance(
            raw_enrichment_groups,
            (str, bytes, bytearray),
        ):
            raise RapidWrightMappingError(
                "rapidwright_enrichment.candidate_groups must be a list"
            )
        for index, enrichment_group in enumerate(raw_enrichment_groups):
            if not isinstance(enrichment_group, Mapping):
                raise RapidWrightMappingError(
                    f"rapidwright_enrichment.candidate_groups[{index}] must be an object"
                )
            group_id = _non_empty_string(
                enrichment_group.get("candidate_group_id"),
                f"rapidwright_enrichment.candidate_groups[{index}].candidate_group_id",
            )
            enrichment_by_id[group_id] = enrichment_group

    snapshot_groups: list[dict[str, Any]] = []
    for index, group in enumerate(groups):
        group_id = _non_empty_string(
            group.get("candidate_group_id"),
            f"candidate_groups[{index}].candidate_group_id",
        )
        covered_seed_paths = _object_sequence(
            group.get("covered_seed_paths"),
            f"candidate_groups[{index}].covered_seed_paths",
        )
        slacks = [
            _finite_number(path.get("slack_ns"), f"{group_id}.covered_seed_paths[].slack_ns")
            for path in covered_seed_paths
        ]
        enrichment_group = enrichment_by_id.get(group_id, {})
        snapshot_group: dict[str, Any] = {
            "candidate_group_id": group_id,
            "generated_vivado_path_group_name": group.get(
                "generated_vivado_path_group_name"
            ),
            "group_kind": group.get("group_kind"),
            "no_through_fallback": group.get("no_through_fallback"),
            "seed_path_id": group.get("seed_path_id"),
            "seed_rank": group.get("seed_rank"),
            "seed_slack": group.get("seed_slack"),
            "covered_seed_path_ids": list(group.get("covered_seed_path_ids", [])),
            "covered_seed_paths": _copy_json_like(covered_seed_paths),
            "from_set": list(group.get("from_set", [])),
            "to_set": list(group.get("to_set", [])),
            "group_width": group.get("group_width"),
            "max_group_width": group.get("max_group_width"),
            "match_anchor": _copy_json_like(group.get("match_anchor")),
            "emit_through": _copy_json_like(group.get("emit_through")),
            "generated_group_path_tcl": group.get("generated_group_path_tcl", ""),
            "contains_current_absolute_worst_path": (
                "seed_path_0001" in set(group.get("covered_seed_path_ids", []))
            ),
            "timing": {
                "worst_slack_ns": min(slacks) if slacks else 0.0,
                "tns_ns": sum(slacks),
            },
        }
        if isinstance(enrichment_group, Mapping):
            for field_name in (
                "geometry",
                "route_branches",
                "route_branch_summary",
                "fanout",
                "congestion_and_pressure_overlap",
            ):
                if field_name in enrichment_group:
                    snapshot_group[field_name] = _copy_json_like(
                        enrichment_group[field_name]
                    )
        snapshot_groups.append(snapshot_group)

    snapshot = {
        "schema_version": CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION,
        "source": "path_group_predicate_mapping_payload",
        "target_clock": payload["target_clock"],
        "current_most_critical_group_id": (
            snapshot_groups[0]["candidate_group_id"] if snapshot_groups else None
        ),
        "candidate_group_count": len(snapshot_groups),
        "candidate_path_groups": snapshot_groups,
    }
    _validate_finite_json(snapshot)
    return snapshot


def validate_path_group_predicate_mapping_report(
    report: Mapping[str, Any],
    *,
    checkpoint: CheckpointIdentity | Mapping[str, Any],
    predicate_mapping_payload: Mapping[str, Any],
) -> None:
    payload = _validate_path_group_predicate_mapping_payload(predicate_mapping_payload)
    snapshot = build_path_group_predicate_cross_group_snapshot(payload)
    validate_rapidwright_mapping_report(
        report,
        checkpoint=checkpoint,
        candidate_path_group_snapshot=snapshot,
    )
    _validate_predicate_report_group_metadata(report, payload)


def validate_path_group_predicate_enrichment_report(
    report: Mapping[str, Any],
    *,
    checkpoint: CheckpointIdentity | Mapping[str, Any],
    predicate_mapping_payload: Mapping[str, Any],
) -> None:
    payload = _validate_path_group_predicate_mapping_payload(predicate_mapping_payload)
    snapshot = build_path_group_predicate_cross_group_snapshot(payload)
    validate_rapidwright_enrichment_report(
        report,
        checkpoint=checkpoint,
        candidate_path_group_snapshot=snapshot,
    )
    mapping_report = report.get("mapping_report")
    if not isinstance(mapping_report, Mapping):
        raise RapidWrightMappingError("predicate enrichment report missing mapping_report")
    _validate_predicate_report_group_metadata(mapping_report, payload)
    _validate_predicate_report_group_metadata(report, payload)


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
        mapping_payload_limits = report_group.get("mapping_payload_limits")
        if not isinstance(mapping_payload_limits, Mapping):
            raise RapidWrightMappingError(
                f"candidate_groups[{index}].mapping_payload_limits must be an object"
            )
        _validate_mapping_payload_limits(
            mapping_payload_limits,
            f"candidate_groups[{index}].mapping_payload_limits",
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
        input_counts = report_group.get("input_object_counts")
        assert isinstance(input_counts, Mapping)
        count_expectations = {
            "pins": (
                "ordered_pins_emitted_count",
                "ordered_pins_per_group",
            ),
            "cells": (
                "ordered_cells_emitted_count",
                "ordered_cells_per_group",
            ),
            "nets": (
                "ordered_nets_emitted_count",
                "ordered_nets_per_group",
            ),
        }
        counts = mapping_payload_limits["counts"]
        limits = mapping_payload_limits["limits"]
        for input_key, (count_key, limit_key) in count_expectations.items():
            if input_counts.get(input_key) != counts[count_key]:
                raise RapidWrightMappingError(
                    f"candidate_groups[{index}].input_object_counts.{input_key} "
                    "does not match mapping_payload_limits"
                )
            if input_counts.get(input_key) > limits[limit_key]:
                raise RapidWrightMappingError(
                    f"candidate_groups[{index}].input_object_counts.{input_key} "
                    "exceeds mapping payload cap"
                )
        if (
            report_group.get("representative_path_count")
            != mapping_payload_limits["representative_paths_sent_count"]
        ):
            raise RapidWrightMappingError(
                f"candidate_groups[{index}].representative_path_count must be "
                "the payload representative path count"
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
    mapping_payload_limits_by_group_id = {
        group["candidate_group_id"]: group["mapping_payload_limits"]
        for group in mapping_report.get("candidate_groups", [])
        if isinstance(group, Mapping)
        and isinstance(group.get("mapping_payload_limits"), Mapping)
    }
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
    route_pressure_diagnostics = report.get("route_pressure_diagnostics")
    if not isinstance(route_pressure_diagnostics, Mapping):
        raise RapidWrightMappingError(
            "RapidWright enrichment report requires route_pressure_diagnostics object"
        )
    _validate_route_pressure_diagnostics(
        route_pressure_diagnostics,
        "route_pressure_diagnostics",
        summary=route_pressure_summary,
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
        mapping_payload = report_group.get("mapping")
        if not isinstance(mapping_payload, Mapping):
            raise RapidWrightMappingError(
                f"enrichment candidate_groups[{index}].mapping must be an object"
            )
        mapping_payload_limits = mapping_payload.get("mapping_payload_limits")
        if not isinstance(mapping_payload_limits, Mapping):
            raise RapidWrightMappingError(
                "enrichment "
                f"candidate_groups[{index}].mapping.mapping_payload_limits "
                "must be an object"
            )
        _validate_mapping_payload_limits(
            mapping_payload_limits,
            f"candidate_groups[{index}].mapping.mapping_payload_limits",
        )
        if mapping_payload_limits != mapping_payload_limits_by_group_id.get(
            expected_group_id
        ):
            raise RapidWrightMappingError(
                "enrichment mapping_payload_limits did not match mapping_report "
                f"for {expected_group_id}"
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
        route_branch_geometry_fallbacks = report_group.get(
            "route_branch_geometry_fallbacks"
        )
        if not isinstance(route_branch_geometry_fallbacks, Sequence) or isinstance(
            route_branch_geometry_fallbacks,
            (str, bytes, bytearray),
        ):
            raise RapidWrightMappingError(
                "enrichment "
                f"candidate_groups[{index}].route_branch_geometry_fallbacks "
                "must be a list"
            )
        for fallback_index, fallback in enumerate(route_branch_geometry_fallbacks):
            if not isinstance(fallback, Mapping):
                raise RapidWrightMappingError(
                    "enrichment "
                    f"candidate_groups[{index}].route_branch_geometry_fallbacks"
                    f"[{fallback_index}] must be an object"
                )
            _validate_route_branch_geometry_fallback(
                fallback,
                "candidate_groups"
                f"[{index}].route_branch_geometry_fallbacks[{fallback_index}]",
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
        route_branch_summary = report_group.get("route_branch_summary")
        if not isinstance(route_branch_summary, Mapping):
            raise RapidWrightMappingError(
                f"enrichment candidate_groups[{index}].route_branch_summary must be an object"
            )
        _validate_route_branch_summary(
            route_branch_summary,
            f"candidate_groups[{index}].route_branch_summary",
            route_branches=route_branches,
            route_geometry_fallbacks=route_branch_geometry_fallbacks,
            diagnostics=diagnostics,
        )
        fanout = report_group.get("fanout")
        if not isinstance(fanout, Mapping):
            raise RapidWrightMappingError(
                f"enrichment candidate_groups[{index}].fanout must be an object"
            )
        _validate_fanout_block(fanout, f"candidate_groups[{index}].fanout")
        fanout_diagnostics = report_group.get("fanout_diagnostics")
        if not isinstance(fanout_diagnostics, Sequence) or isinstance(
            fanout_diagnostics,
            (str, bytes, bytearray),
        ):
            raise RapidWrightMappingError(
                f"candidate_groups[{index}].fanout_diagnostics must be a list"
            )
        _validate_fanout_diagnostics(
            fanout_diagnostics,
            f"candidate_groups[{index}].fanout_diagnostics",
        )
        if fanout.get("diagnostic_count") != len(fanout_diagnostics):
            raise RapidWrightMappingError(
                f"candidate_groups[{index}].fanout.diagnostic_count mismatch"
            )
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
            route_pressure_summary=route_pressure_summary,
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
    route_branch_geometry_fallbacks_by_group_id = {
        group["candidate_group_id"]: group.get("route_branch_geometry_fallbacks", [])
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
    route_branch_summary_by_group_id = {
        group["candidate_group_id"]: group.get("route_branch_summary", {})
        for group in enrichment_groups
        if isinstance(group, Mapping)
    }
    route_pressure_summary = enrichment_report.get("rapidwright_routing_pressure_summary", {})
    route_pressure_context = (
        _route_pressure_context_from_summary(route_pressure_summary)
        if isinstance(route_pressure_summary, Mapping)
        else {}
    )
    mapping_payload_limits_by_group_id: dict[str, Mapping[str, Any]] = {}
    for group in enrichment_groups:
        if not isinstance(group, Mapping):
            continue
        mapping_payload = group.get("mapping")
        if not isinstance(mapping_payload, Mapping):
            continue
        mapping_limits = mapping_payload.get("mapping_payload_limits")
        if isinstance(mapping_limits, Mapping):
            mapping_payload_limits_by_group_id[str(group["candidate_group_id"])] = (
                mapping_limits
            )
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
        if candidate_group_id not in route_branch_summary_by_group_id:
            raise RapidWrightMappingError(
                f"Missing RapidWright route branch summary for {candidate_group_id}"
            )
        if candidate_group_id not in mapping_payload_limits_by_group_id:
            raise RapidWrightMappingError(
                f"Missing RapidWright mapping payload limits for {candidate_group_id}"
            )
        mapping_payload_limits = mapping_payload_limits_by_group_id[candidate_group_id]
        route_branch_summary = route_branch_summary_by_group_id[candidate_group_id]
        _validate_mapping_payload_limits(
            mapping_payload_limits,
            f"{candidate_group_id}.mapping_payload_limits",
        )
        if not isinstance(route_branch_summary, Mapping):
            raise RapidWrightMappingError(
                f"{candidate_group_id}.route_branch_summary must be an object"
            )
        _validate_route_branch_summary(
            route_branch_summary,
            f"{candidate_group_id}.route_branch_summary",
            route_branches=route_branches_by_group_id[candidate_group_id],
            route_geometry_fallbacks=route_branch_geometry_fallbacks_by_group_id[
                candidate_group_id
            ],
            diagnostics=[],
            check_diagnostic_count=False,
        )
        group_payload = {
            str(key): _copy_json_like(value)
            for key, value in dict(group).items()
        }
        group_payload["geometry"] = _copy_json_like(geometry_by_group_id[candidate_group_id])
        group_payload["route_branches"] = _copy_json_like(
            route_branches_by_group_id[candidate_group_id]
        )
        group_payload["route_branch_geometry_fallbacks"] = _copy_json_like(
            route_branch_geometry_fallbacks_by_group_id[candidate_group_id]
        )
        fanout = fanout_by_group_id[candidate_group_id]
        group_payload["fanout"] = _copy_json_like(fanout)
        group_payload["congestion_and_pressure_overlap"] = _copy_json_like(
            overlap_by_group_id[candidate_group_id]
        )
        group_payload["route_branch_summary"] = _copy_json_like(route_branch_summary)
        evidence_limits = group_payload.get("evidence_limits")
        if not isinstance(evidence_limits, Mapping):
            raise RapidWrightMappingError(
                f"{candidate_group_id}.evidence_limits missing before RapidWright apply"
            )
        updated_limits = _copy_json_like(evidence_limits)
        updated_limits["mapping_payload_limits"] = _copy_json_like(
            mapping_payload_limits
        )
        updated_limits["rapidwright_mapping_payload_limited"] = bool(
            mapping_payload_limits.get("payload_limited")
        )
        updated_limits["route_branch_evaluation_limits"] = _copy_json_like(
            route_branch_summary
        )
        updated_limits["rapidwright_route_branch_evaluation_limited"] = bool(
            route_branch_summary.get("evaluation_limited")
        )
        updated_limits["route_geometry_limits"] = _route_geometry_limits_from_summary(
            route_branch_summary
        )
        updated_limits["rapidwright_route_geometry_limited"] = bool(
            route_branch_summary.get("route_geometry_limited")
        )
        fanout_limits = _fanout_limits_from_fanout(fanout)
        updated_limits["fanout_limits"] = fanout_limits
        updated_limits["rapidwright_fanout_limited"] = bool(
            fanout_limits.get("source_limited")
        )
        if route_pressure_context:
            updated_limits["route_pressure_context"] = _copy_json_like(
                route_pressure_context
            )
            updated_limits["rapidwright_route_pressure_cache_reused"] = bool(
                route_pressure_context.get("cache_reused")
            )
        if mapping_payload_limits.get("payload_limited") is True:
            notes = list(updated_limits.get("notes", []))
            notes.append(
                "RapidWright physical evidence used a capped per-group mapping "
                "payload; omitted objects and branch observations are unknown "
                "rather than absent."
            )
            updated_limits["notes"] = _unique_ordered(notes)
        if route_branch_summary.get("source_limited") is True:
            notes = list(updated_limits.get("notes", []))
            notes.append(
                "RapidWright route branch evidence used a bounded candidate "
                "evaluation window or emitted-branch cap; omitted candidates "
                "are unknown rather than absent."
            )
            updated_limits["notes"] = _unique_ordered(notes)
        if route_branch_summary.get("route_geometry_limited") is True:
            notes = list(updated_limits.get("notes", []))
            notes.append(
                "RapidWright route branch geometry used bounded direct-distance "
                "fallback for oversized routed nets or over-budget branch walks; "
                "detour and PIP-overlap evidence for those branches is unknown."
            )
            updated_limits["notes"] = _unique_ordered(notes)
        if fanout_limits.get("source_limited") is True:
            notes = list(updated_limits.get("notes", []))
            notes.append(
                "RapidWright fanout evidence used bounded hot-net evaluation "
                "or sink-pin scans; sampled load geometry is not exact and "
                "omitted hot nets are unknown rather than absent."
            )
            updated_limits["notes"] = _unique_ordered(notes)
        if route_pressure_context.get("cache_reused") is True:
            notes = list(updated_limits.get("notes", []))
            notes.append(
                "RapidWright route-pressure regions were reused from a warm-worker "
                "cache for the same checkpoint identity and route-pressure config; "
                "per-group overlap was recomputed against the cached regions."
            )
            updated_limits["notes"] = _unique_ordered(notes)
        group_payload["evidence_limits"] = updated_limits
        _attach_mapping_payload_visibility(group_payload, mapping_payload_limits)
        _attach_route_branch_evaluation_visibility(group_payload, route_branch_summary)
        _attach_route_geometry_visibility(group_payload, route_branch_summary)
        _attach_fanout_visibility(group_payload, fanout_limits)
        result_groups.append(group_payload)
    result["candidate_path_groups"] = result_groups
    return result


def _route_pressure_context_from_summary(summary: Mapping[str, Any]) -> dict[str, Any]:
    cache_key = summary.get("cache_key")
    payload = {
        "source": RAPIDWRIGHT_PRESSURE_SOURCE,
        "definition": RAPIDWRIGHT_PRESSURE_DEFINITION,
        "scope": summary.get("scope"),
        "route_pressure_mode": summary.get("route_pressure_mode"),
        "computed": summary.get("computed"),
        "status": summary.get("status"),
        "cache_status": summary.get("cache_status"),
        "cache_lookup_status": summary.get("cache_lookup_status"),
        "cache_reused": summary.get("cache_reused"),
        "window_size_tiles": _copy_json_like(summary.get("window_size_tiles")),
        "max_route_pressure_regions": summary.get("max_route_pressure_regions"),
        "top_pressure_region_count": len(summary.get("top_pressure_regions", []))
        if isinstance(summary.get("top_pressure_regions"), Sequence)
        and not isinstance(summary.get("top_pressure_regions"), (str, bytes, bytearray))
        else 0,
    }
    if isinstance(cache_key, Mapping):
        payload["cache_key"] = _copy_json_like(cache_key)
    return payload


def _attach_mapping_payload_visibility(
    group_payload: dict[str, Any],
    mapping_payload_limits: Mapping[str, Any],
) -> None:
    counts = mapping_payload_limits.get("counts")
    if not isinstance(counts, Mapping):
        return
    payload_limited = bool(mapping_payload_limits.get("payload_limited"))
    status = _non_empty_string(
        mapping_payload_limits.get("status"),
        "mapping_payload_limits.status",
    )
    shared_summary = {
        "source": "fpl26_agent.features.rapidwright_mapping",
        "status": status,
        "payload_limited": payload_limited,
    }
    block_specs = {
        "geometry": {
            "ordered_pins_omitted_count": counts.get("ordered_pins_omitted_count", 0),
            "ordered_cells_omitted_count": counts.get("ordered_cells_omitted_count", 0),
        },
        "fanout": {
            "ordered_nets_omitted_count": counts.get("ordered_nets_omitted_count", 0),
        },
        "congestion_and_pressure_overlap": {
            "ordered_nets_omitted_count": counts.get("ordered_nets_omitted_count", 0),
            "route_branch_observations_omitted_count": counts.get(
                "route_branch_observations_omitted_count",
                0,
            ),
        },
    }
    for block_name, block_counts in block_specs.items():
        block = group_payload.get(block_name)
        if not isinstance(block, dict):
            continue
        block["input_payload_limit_status"] = {
            **shared_summary,
            **{
                key: _non_negative_int(value, f"{block_name}.{key}")
                for key, value in block_counts.items()
            },
        }


def _attach_route_branch_evaluation_visibility(
    group_payload: dict[str, Any],
    route_branch_summary: Mapping[str, Any],
) -> None:
    status_payload = {
        "source": "RapidWright route branch candidate evaluation",
        "status": _non_empty_string(
            route_branch_summary.get("status"),
            "route_branch_summary.status",
        ),
        "evaluation_limited": bool(route_branch_summary.get("evaluation_limited")),
        "source_limited": bool(route_branch_summary.get("source_limited")),
        "candidate_branch_count": _non_negative_int(
            route_branch_summary.get("candidate_branch_count"),
            "route_branch_summary.candidate_branch_count",
        ),
        "candidate_evaluation_limit": _non_negative_int(
            route_branch_summary.get("candidate_evaluation_limit"),
            "route_branch_summary.candidate_evaluation_limit",
        ),
        "candidate_evaluation_count": _non_negative_int(
            route_branch_summary.get("candidate_evaluation_count"),
            "route_branch_summary.candidate_evaluation_count",
        ),
        "candidate_omitted_before_evaluation_count": _non_negative_int(
            route_branch_summary.get("candidate_omitted_before_evaluation_count"),
            "route_branch_summary.candidate_omitted_before_evaluation_count",
        ),
        "computed_branch_omitted_by_emit_cap_count": _non_negative_int(
            route_branch_summary.get("computed_branch_omitted_by_emit_cap_count"),
            "route_branch_summary.computed_branch_omitted_by_emit_cap_count",
        ),
    }
    for block_name in ("fanout", "congestion_and_pressure_overlap"):
        block = group_payload.get(block_name)
        if isinstance(block, dict):
            block["route_branch_evaluation_status"] = _copy_json_like(status_payload)


def _route_geometry_limits_from_summary(
    route_branch_summary: Mapping[str, Any],
) -> dict[str, Any]:
    return {
        "source": "RapidWright route branch geometry",
        "status": _non_empty_string(
            route_branch_summary.get("status"),
            "route_branch_summary.status",
        ),
        "route_geometry_limited": bool(
            route_branch_summary.get("route_geometry_limited")
        ),
        "source_limited": bool(route_branch_summary.get("source_limited")),
        "max_net_pips_for_branch_geometry": _non_negative_int(
            route_branch_summary.get("max_net_pips_for_branch_geometry"),
            "route_branch_summary.max_net_pips_for_branch_geometry",
        ),
        "max_branch_walk_pips": _non_negative_int(
            route_branch_summary.get("max_branch_walk_pips"),
            "route_branch_summary.max_branch_walk_pips",
        ),
        "full_route_geometry_branch_count": _non_negative_int(
            route_branch_summary.get("full_route_geometry_branch_count"),
            "route_branch_summary.full_route_geometry_branch_count",
        ),
        "partial_route_geometry_branch_count": _non_negative_int(
            route_branch_summary.get("partial_route_geometry_branch_count"),
            "route_branch_summary.partial_route_geometry_branch_count",
        ),
        "net_pip_limited_branch_count": _non_negative_int(
            route_branch_summary.get("net_pip_limited_branch_count"),
            "route_branch_summary.net_pip_limited_branch_count",
        ),
        "branch_walk_limited_branch_count": _non_negative_int(
            route_branch_summary.get("branch_walk_limited_branch_count"),
            "route_branch_summary.branch_walk_limited_branch_count",
        ),
        "route_geometry_unavailable_branch_count": _non_negative_int(
            route_branch_summary.get("route_geometry_unavailable_branch_count"),
            "route_branch_summary.route_geometry_unavailable_branch_count",
        ),
    }


def _attach_route_geometry_visibility(
    group_payload: dict[str, Any],
    route_branch_summary: Mapping[str, Any],
) -> None:
    status_payload = _route_geometry_limits_from_summary(route_branch_summary)
    for block_name in (
        "fanout",
        "congestion_and_pressure_overlap",
        "derived_evidence_flags",
    ):
        block = group_payload.get(block_name)
        if isinstance(block, dict):
            block["route_geometry_status"] = _copy_json_like(status_payload)


def _fanout_limits_from_fanout(fanout: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "source": "RapidWright hot-net fanout sink scans",
        "status": _non_empty_string(fanout.get("status"), "fanout.status"),
        "evaluation_limited": bool(fanout.get("evaluation_limited")),
        "sink_scan_limited": bool(fanout.get("sink_scan_limited")),
        "source_limited": bool(fanout.get("source_limited")),
        "high_fanout_min": _non_negative_int(
            fanout.get("high_fanout_min"),
            "fanout.high_fanout_min",
        ),
        "hot_net_evaluation_limit": _non_negative_int(
            fanout.get("hot_net_evaluation_limit"),
            "fanout.hot_net_evaluation_limit",
        ),
        "max_emitted_hot_nets": _non_negative_int(
            fanout.get("max_emitted_hot_nets"),
            "fanout.max_emitted_hot_nets",
        ),
        "max_sink_pins_per_hot_net": _non_negative_int(
            fanout.get("max_sink_pins_per_hot_net"),
            "fanout.max_sink_pins_per_hot_net",
        ),
        "hot_net_candidates_count": _non_negative_int(
            fanout.get("hot_net_candidates_count"),
            "fanout.hot_net_candidates_count",
        ),
        "hot_net_evaluation_count": _non_negative_int(
            fanout.get("hot_net_evaluation_count"),
            "fanout.hot_net_evaluation_count",
        ),
        "hot_net_omitted_before_sink_scan_count": _non_negative_int(
            fanout.get("hot_net_omitted_before_sink_scan_count"),
            "fanout.hot_net_omitted_before_sink_scan_count",
        ),
        "emitted_hot_net_count": _non_negative_int(
            fanout.get("emitted_hot_net_count"),
            "fanout.emitted_hot_net_count",
        ),
        "computed_hot_net_omitted_by_emit_cap_count": _non_negative_int(
            fanout.get("computed_hot_net_omitted_by_emit_cap_count"),
            "fanout.computed_hot_net_omitted_by_emit_cap_count",
        ),
        "diagnostic_emit_limit": _non_negative_int(
            fanout.get("diagnostic_emit_limit"),
            "fanout.diagnostic_emit_limit",
        ),
        "sink_scan_exact_hot_net_count": _non_negative_int(
            fanout.get("sink_scan_exact_hot_net_count"),
            "fanout.sink_scan_exact_hot_net_count",
        ),
        "sink_scan_sampled_hot_net_count": _non_negative_int(
            fanout.get("sink_scan_sampled_hot_net_count"),
            "fanout.sink_scan_sampled_hot_net_count",
        ),
        "sink_scan_skipped_hot_net_count": _non_negative_int(
            fanout.get("sink_scan_skipped_hot_net_count"),
            "fanout.sink_scan_skipped_hot_net_count",
        ),
        "sink_scan_unavailable_hot_net_count": _non_negative_int(
            fanout.get("sink_scan_unavailable_hot_net_count"),
            "fanout.sink_scan_unavailable_hot_net_count",
        ),
        "diagnostics_omitted_by_cap_count": _non_negative_int(
            fanout.get("diagnostics_omitted_by_cap_count"),
            "fanout.diagnostics_omitted_by_cap_count",
        ),
    }


def _attach_fanout_visibility(
    group_payload: dict[str, Any],
    fanout_limits: Mapping[str, Any],
) -> None:
    status_payload = _copy_json_like(fanout_limits)
    for block_name in ("derived_evidence_flags", "congestion_and_pressure_overlap"):
        block = group_payload.get(block_name)
        if isinstance(block, dict):
            block["fanout_limit_status"] = _copy_json_like(status_payload)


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
    scope = _non_empty_string(summary.get("scope"), f"{field}.scope")
    if scope != RAPIDWRIGHT_PRESSURE_SCOPE_FULL:
        raise RapidWrightMappingError(f"{field}.scope must be full_routed_dcp")
    mode = _non_empty_string(summary.get("route_pressure_mode"), f"{field}.route_pressure_mode")
    if mode != RAPIDWRIGHT_PRESSURE_MODE_FULL:
        raise RapidWrightMappingError(f"{field}.route_pressure_mode must be full_design")
    status = _non_empty_string(summary.get("status"), f"{field}.status")
    if status not in RAPIDWRIGHT_PRESSURE_STATUSES:
        raise RapidWrightMappingError(f"{field}.status invalid")
    cache_status = _non_empty_string(summary.get("cache_status"), f"{field}.cache_status")
    if cache_status not in RAPIDWRIGHT_PRESSURE_CACHE_STATUSES:
        raise RapidWrightMappingError(f"{field}.cache_status invalid")
    cache_lookup_status = _non_empty_string(
        summary.get("cache_lookup_status"),
        f"{field}.cache_lookup_status",
    )
    if cache_lookup_status not in RAPIDWRIGHT_PRESSURE_CACHE_LOOKUP_STATUSES:
        raise RapidWrightMappingError(f"{field}.cache_lookup_status invalid")
    cache_reused = summary.get("cache_reused")
    if not isinstance(cache_reused, bool):
        raise RapidWrightMappingError(f"{field}.cache_reused must be boolean")
    if cache_status == "hit":
        if cache_lookup_status != "hit" or cache_reused is not True:
            raise RapidWrightMappingError(f"{field}.cache hit metadata inconsistent")
    if cache_status == "computed":
        if cache_lookup_status != "miss" or cache_reused is not False:
            raise RapidWrightMappingError(f"{field}.computed cache metadata inconsistent")
    _validate_route_pressure_cache_key(summary.get("cache_key"), f"{field}.cache_key")
    total_nets = _non_negative_int(summary.get("total_nets_visited"), f"{field}.total_nets_visited")
    routed_nets = _non_negative_int(
        summary.get("routed_nets_with_pips"),
        f"{field}.routed_nets_with_pips",
    )
    routed_pips = _non_negative_int(
        summary.get("routed_pips_considered"),
        f"{field}.routed_pips_considered",
    )
    _non_negative_int(
        summary.get("skipped_pips_without_tile"),
        f"{field}.skipped_pips_without_tile",
    )
    candidate_windows = _non_negative_int(
        summary.get("candidate_window_count"),
        f"{field}.candidate_window_count",
    )
    max_regions = _non_negative_int(
        summary.get("max_route_pressure_regions"),
        f"{field}.max_route_pressure_regions",
    )
    if max_regions <= 0:
        raise RapidWrightMappingError(f"{field}.max_route_pressure_regions must be positive")
    if routed_nets > total_nets:
        raise RapidWrightMappingError(f"{field}.routed_nets_with_pips exceeds total_nets")
    if computed is False:
        _non_empty_string(summary.get("reason"), f"{field}.reason")
        if status not in {"unavailable", "cache_reused_unavailable"}:
            raise RapidWrightMappingError(f"{field}.status inconsistent with computed=false")
        return set()
    if status not in {"computed", "cache_reused"}:
        raise RapidWrightMappingError(f"{field}.status inconsistent with computed=true")
    if routed_pips <= 0:
        raise RapidWrightMappingError(f"{field}.routed_pips_considered must be positive")
    if candidate_windows <= 0:
        raise RapidWrightMappingError(f"{field}.candidate_window_count must be positive")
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
    if len(regions) > max_regions:
        raise RapidWrightMappingError(f"{field}.top_pressure_regions exceeds emit cap")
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


def _validate_route_pressure_cache_key(value: Any, field: str) -> None:
    if not isinstance(value, Mapping):
        raise RapidWrightMappingError(f"{field} must be an object")
    _non_empty_string(value.get("checkpoint_path"), f"{field}.checkpoint_path")
    _non_negative_int(value.get("checkpoint_byte_count"), f"{field}.checkpoint_byte_count")
    sha_prefix = _non_empty_string(
        value.get("checkpoint_sha256_prefix"),
        f"{field}.checkpoint_sha256_prefix",
    )
    if len(sha_prefix) < 8:
        raise RapidWrightMappingError(f"{field}.checkpoint_sha256_prefix too short")
    window_size = value.get("window_size_tiles")
    if not isinstance(window_size, Sequence) or isinstance(
        window_size,
        (str, bytes, bytearray),
    ):
        raise RapidWrightMappingError(f"{field}.window_size_tiles must be a list")
    if len(window_size) != 2:
        raise RapidWrightMappingError(f"{field}.window_size_tiles must have two values")
    for index, item in enumerate(window_size):
        dimension = _non_negative_int(item, f"{field}.window_size_tiles[{index}]")
        if dimension <= 0:
            raise RapidWrightMappingError(
                f"{field}.window_size_tiles[{index}] must be positive"
            )
    max_regions = _non_negative_int(
        value.get("max_route_pressure_regions"),
        f"{field}.max_route_pressure_regions",
    )
    if max_regions <= 0:
        raise RapidWrightMappingError(f"{field}.max_route_pressure_regions must be positive")
    mode = _non_empty_string(value.get("route_pressure_mode"), f"{field}.route_pressure_mode")
    if mode != RAPIDWRIGHT_PRESSURE_MODE_FULL:
        raise RapidWrightMappingError(f"{field}.route_pressure_mode must be full_design")


def _validate_route_pressure_diagnostics(
    diagnostics: Mapping[str, Any],
    field: str,
    *,
    summary: Mapping[str, Any],
) -> None:
    if diagnostics.get("source") != RAPIDWRIGHT_PRESSURE_SOURCE:
        raise RapidWrightMappingError(f"{field}.source mismatch")
    definition = _non_empty_string(diagnostics.get("definition"), f"{field}.definition")
    if definition != RAPIDWRIGHT_PRESSURE_DEFINITION:
        raise RapidWrightMappingError(f"{field}.definition mismatch")
    for text_field in ("scope", "route_pressure_mode", "status", "cache_status", "cache_lookup_status"):
        value = _non_empty_string(diagnostics.get(text_field), f"{field}.{text_field}")
        if value != summary.get(text_field):
            raise RapidWrightMappingError(f"{field}.{text_field} does not match summary")
    cache_reused = diagnostics.get("cache_reused")
    if not isinstance(cache_reused, bool):
        raise RapidWrightMappingError(f"{field}.cache_reused must be boolean")
    if cache_reused is not summary.get("cache_reused"):
        raise RapidWrightMappingError(f"{field}.cache_reused does not match summary")
    _validate_route_pressure_cache_key(diagnostics.get("cache_key"), f"{field}.cache_key")
    _non_empty_string(diagnostics.get("net_policy"), f"{field}.net_policy")
    for list_field in ("window_size_tiles",):
        if diagnostics.get(list_field) != summary.get(list_field):
            raise RapidWrightMappingError(f"{field}.{list_field} does not match summary")
    for count_field in (
        "total_nets_visited",
        "routed_nets_with_pips",
        "routed_pips_considered",
        "skipped_pips_without_tile",
        "candidate_window_count",
    ):
        value = _non_negative_int(diagnostics.get(count_field), f"{field}.{count_field}")
        if value != summary.get(count_field):
            raise RapidWrightMappingError(f"{field}.{count_field} does not match summary")
    emitted = _non_negative_int(
        diagnostics.get("emitted_region_count"),
        f"{field}.emitted_region_count",
    )
    regions = summary.get("top_pressure_regions")
    if isinstance(regions, Sequence) and not isinstance(regions, (str, bytes, bytearray)):
        if emitted != len(regions):
            raise RapidWrightMappingError(f"{field}.emitted_region_count mismatch")
    if summary.get("computed") is False:
        reason = _non_empty_string(diagnostics.get("reason"), f"{field}.reason")
        if reason != summary.get("reason"):
            raise RapidWrightMappingError(f"{field}.reason does not match summary")


def _validate_congestion_and_pressure_overlap(
    overlap: Mapping[str, Any],
    field: str,
    *,
    vivado_area_ids: set[str],
    route_pressure_region_ids: set[str],
    route_pressure_summary: Mapping[str, Any],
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
    scope = _non_empty_string(
        rapidwright_pressure.get("scope"),
        f"{field}.rapidwright_pressure.scope",
    )
    if scope != RAPIDWRIGHT_PRESSURE_SCOPE_FULL:
        raise RapidWrightMappingError(f"{field}.rapidwright_pressure.scope mismatch")
    mode = _non_empty_string(
        rapidwright_pressure.get("route_pressure_mode"),
        f"{field}.rapidwright_pressure.route_pressure_mode",
    )
    if mode != RAPIDWRIGHT_PRESSURE_MODE_FULL:
        raise RapidWrightMappingError(
            f"{field}.rapidwright_pressure.route_pressure_mode mismatch"
        )
    if scope != route_pressure_summary.get("scope"):
        raise RapidWrightMappingError(f"{field}.rapidwright_pressure.scope global mismatch")
    if mode != route_pressure_summary.get("route_pressure_mode"):
        raise RapidWrightMappingError(
            f"{field}.rapidwright_pressure.route_pressure_mode global mismatch"
        )
    cache_status = _non_empty_string(
        rapidwright_pressure.get("route_pressure_cache_status"),
        f"{field}.rapidwright_pressure.route_pressure_cache_status",
    )
    if cache_status not in RAPIDWRIGHT_PRESSURE_CACHE_STATUSES:
        raise RapidWrightMappingError(
            f"{field}.rapidwright_pressure.route_pressure_cache_status invalid"
        )
    cache_lookup_status = _non_empty_string(
        rapidwright_pressure.get("route_pressure_cache_lookup_status"),
        f"{field}.rapidwright_pressure.route_pressure_cache_lookup_status",
    )
    if cache_lookup_status not in RAPIDWRIGHT_PRESSURE_CACHE_LOOKUP_STATUSES:
        raise RapidWrightMappingError(
            f"{field}.rapidwright_pressure.route_pressure_cache_lookup_status invalid"
        )
    if cache_status != route_pressure_summary.get("cache_status"):
        raise RapidWrightMappingError(
            f"{field}.rapidwright_pressure.route_pressure_cache_status global mismatch"
        )
    if cache_lookup_status != route_pressure_summary.get("cache_lookup_status"):
        raise RapidWrightMappingError(
            f"{field}.rapidwright_pressure.route_pressure_cache_lookup_status global mismatch"
        )
    cache_reused = rapidwright_pressure.get("route_pressure_cache_reused")
    if not isinstance(cache_reused, bool):
        raise RapidWrightMappingError(
            f"{field}.rapidwright_pressure.route_pressure_cache_reused must be boolean"
        )
    if cache_reused is not route_pressure_summary.get("cache_reused"):
        raise RapidWrightMappingError(
            f"{field}.rapidwright_pressure.route_pressure_cache_reused global mismatch"
        )
    if cache_status == "hit" and (cache_lookup_status != "hit" or cache_reused is not True):
        raise RapidWrightMappingError(
            f"{field}.rapidwright_pressure cache hit metadata inconsistent"
        )
    if cache_status == "computed" and (
        cache_lookup_status != "miss" or cache_reused is not False
    ):
        raise RapidWrightMappingError(
            f"{field}.rapidwright_pressure computed cache metadata inconsistent"
        )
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
    route_geometry_status = _non_empty_string(
        branch.get("route_geometry_status"),
        f"{field}.route_geometry_status",
    )
    if route_geometry_status != "full":
        raise RapidWrightMappingError(f"{field}.route_geometry_status must be full")
    route_geometry_computed = _non_empty_string(
        branch.get("route_geometry_computed"),
        f"{field}.route_geometry_computed",
    )
    if route_geometry_computed != "full":
        raise RapidWrightMappingError(f"{field}.route_geometry_computed must be full")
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
    net_pip_count = _non_negative_int(branch.get("net_pip_count"), f"{field}.net_pip_count")
    max_net_pips = _non_negative_int(
        branch.get("max_net_pips_for_branch_geometry"),
        f"{field}.max_net_pips_for_branch_geometry",
    )
    max_branch_walk_pips = _non_negative_int(
        branch.get("max_branch_walk_pips"),
        f"{field}.max_branch_walk_pips",
    )
    if max_net_pips <= 0:
        raise RapidWrightMappingError(
            f"{field}.max_net_pips_for_branch_geometry must be positive"
        )
    if max_branch_walk_pips <= 0:
        raise RapidWrightMappingError(f"{field}.max_branch_walk_pips must be positive")
    if net_pip_count > max_net_pips:
        raise RapidWrightMappingError(
            f"{field}.net_pip_count exceeds full-geometry budget"
        )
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


def _validate_route_branch_geometry_fallback(
    fallback: Mapping[str, Any],
    field: str,
) -> None:
    if fallback.get("source") != "RapidWright route geometry endpoint fallback":
        raise RapidWrightMappingError(f"{field}.source mismatch")
    for key in ("net", "source_pin", "sink_pin", "reason"):
        _non_empty_string(fallback.get(key), f"{field}.{key}")
    status = _non_empty_string(
        fallback.get("route_geometry_status"),
        f"{field}.route_geometry_status",
    )
    if status not in {"net_pip_limited", "branch_walk_limited"}:
        raise RapidWrightMappingError(f"{field}.route_geometry_status unsupported")
    computed = _non_empty_string(
        fallback.get("route_geometry_computed"),
        f"{field}.route_geometry_computed",
    )
    if computed != "partial":
        raise RapidWrightMappingError(f"{field}.route_geometry_computed must be partial")
    reason = _non_empty_string(fallback.get("reason"), f"{field}.reason")
    if status == "net_pip_limited" and reason != "net_pip_limit_exceeded":
        raise RapidWrightMappingError(f"{field}.reason inconsistent")
    if status == "branch_walk_limited" and reason != "branch_walk_pip_limit_exceeded":
        raise RapidWrightMappingError(f"{field}.reason inconsistent")
    fanout = _non_negative_int(fallback.get("fanout"), f"{field}.fanout")
    if fanout < 0:
        raise RapidWrightMappingError(f"{field}.fanout must be non-negative")
    appears = _non_negative_int(
        fallback.get("appears_in_path_count"),
        f"{field}.appears_in_path_count",
    )
    if appears <= 0:
        raise RapidWrightMappingError(f"{field}.appears_in_path_count must be positive")
    _non_negative_int(
        fallback.get("representative_path_rank"),
        f"{field}.representative_path_rank",
    )
    _non_negative_int(
        fallback.get("representative_net_index"),
        f"{field}.representative_net_index",
    )
    _non_negative_int(
        fallback.get("direct_distance_tiles"),
        f"{field}.direct_distance_tiles",
    )
    endpoint_tile_keys = fallback.get("endpoint_tile_keys")
    if not isinstance(endpoint_tile_keys, Sequence) or isinstance(
        endpoint_tile_keys,
        (str, bytes, bytearray),
    ):
        raise RapidWrightMappingError(f"{field}.endpoint_tile_keys must be a list")
    if len(endpoint_tile_keys) == 0 or len(endpoint_tile_keys) > 2:
        raise RapidWrightMappingError(f"{field}.endpoint_tile_keys size invalid")
    for index, tile_key in enumerate(endpoint_tile_keys):
        _non_empty_string(tile_key, f"{field}.endpoint_tile_keys[{index}]")
    if not isinstance(fallback.get("clock_like"), bool):
        raise RapidWrightMappingError(f"{field}.clock_like must be boolean")
    _non_empty_string(
        fallback.get("source_pin_resolution_mode"),
        f"{field}.source_pin_resolution_mode",
    )
    _non_empty_string(
        fallback.get("sink_pin_resolution_mode"),
        f"{field}.sink_pin_resolution_mode",
    )
    net_pip_count = _non_negative_int(
        fallback.get("net_pip_count"),
        f"{field}.net_pip_count",
    )
    max_net_pips = _non_negative_int(
        fallback.get("max_net_pips_for_branch_geometry"),
        f"{field}.max_net_pips_for_branch_geometry",
    )
    max_branch_walk_pips = _non_negative_int(
        fallback.get("max_branch_walk_pips"),
        f"{field}.max_branch_walk_pips",
    )
    visited_walk_pip_count = _non_negative_int(
        fallback.get("visited_walk_pip_count"),
        f"{field}.visited_walk_pip_count",
    )
    if max_net_pips <= 0:
        raise RapidWrightMappingError(
            f"{field}.max_net_pips_for_branch_geometry must be positive"
        )
    if max_branch_walk_pips <= 0:
        raise RapidWrightMappingError(f"{field}.max_branch_walk_pips must be positive")
    if status == "net_pip_limited" and net_pip_count <= max_net_pips:
        raise RapidWrightMappingError(f"{field}.net_pip_count did not exceed limit")
    if status == "branch_walk_limited" and visited_walk_pip_count > max_branch_walk_pips:
        raise RapidWrightMappingError(
            f"{field}.visited_walk_pip_count exceeds max_branch_walk_pips"
        )
    for forbidden_key in (
        "routed_length_tiles",
        "detour_ratio",
        "route_tile_count",
        "route_pip_count",
        "route_tile_keys",
        "route_pip_keys",
        "route_pip_coordinates",
        "route_score",
        "root_cause",
        "recommended_action",
    ):
        if forbidden_key in fallback:
            raise RapidWrightMappingError(
                f"{field} includes fake or LLM-out-of-scope field {forbidden_key!r}"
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
    if "representative_net_index" in diagnostic:
        _non_negative_int(
            diagnostic.get("representative_net_index"),
            f"{field}.representative_net_index",
        )
    for optional_key in (
        "net_pip_count",
        "max_net_pips_for_branch_geometry",
        "max_branch_walk_pips",
        "visited_walk_pip_count",
    ):
        if optional_key in diagnostic:
            value = _non_negative_int(
                diagnostic.get(optional_key),
                f"{field}.{optional_key}",
            )
            if optional_key in {
                "max_net_pips_for_branch_geometry",
                "max_branch_walk_pips",
            } and value <= 0:
                raise RapidWrightMappingError(f"{field}.{optional_key} must be positive")
    if not isinstance(diagnostic.get("omitted_from_snapshot"), bool):
        raise RapidWrightMappingError(f"{field}.omitted_from_snapshot must be boolean")


def _validate_route_branch_summary(
    summary: Mapping[str, Any],
    field: str,
    *,
    route_branches: Sequence[Any],
    route_geometry_fallbacks: Sequence[Any],
    diagnostics: Sequence[Any],
    check_diagnostic_count: bool = True,
) -> None:
    definition = _non_empty_string(summary.get("definition"), f"{field}.definition")
    if definition != "Unique candidate timing branches keyed by net, source pin, and sink pin.":
        raise RapidWrightMappingError(f"{field}.definition mismatch")
    counts = {
        key: _non_negative_int(summary.get(key), f"{field}.{key}")
        for key in (
            "candidate_branch_count",
            "candidate_evaluation_limit",
            "candidate_evaluation_count",
            "candidate_omitted_before_evaluation_count",
            "evaluated_unavailable_count",
            "computed_branch_count",
            "emitted_branch_count",
            "computed_branch_omitted_by_emit_cap_count",
            "max_net_pips_for_branch_geometry",
            "max_branch_walk_pips",
            "full_route_geometry_branch_count",
            "partial_route_geometry_branch_count",
            "net_pip_limited_branch_count",
            "branch_walk_limited_branch_count",
            "route_geometry_unavailable_branch_count",
            "diagnostic_count",
            "diagnostic_emit_limit",
            "diagnostics_omitted_by_cap_count",
            "max_emitted_branches",
        )
    }
    if counts["candidate_evaluation_limit"] <= 0:
        raise RapidWrightMappingError(f"{field}.candidate_evaluation_limit must be positive")
    if counts["max_emitted_branches"] <= 0:
        raise RapidWrightMappingError(f"{field}.max_emitted_branches must be positive")
    if counts["diagnostic_emit_limit"] <= 0:
        raise RapidWrightMappingError(f"{field}.diagnostic_emit_limit must be positive")
    if counts["max_net_pips_for_branch_geometry"] <= 0:
        raise RapidWrightMappingError(
            f"{field}.max_net_pips_for_branch_geometry must be positive"
        )
    if counts["max_branch_walk_pips"] <= 0:
        raise RapidWrightMappingError(f"{field}.max_branch_walk_pips must be positive")
    if counts["candidate_evaluation_count"] > counts["candidate_evaluation_limit"]:
        raise RapidWrightMappingError(
            f"{field}.candidate_evaluation_count exceeds candidate_evaluation_limit"
        )
    if counts["candidate_evaluation_count"] > counts["candidate_branch_count"]:
        raise RapidWrightMappingError(
            f"{field}.candidate_evaluation_count exceeds candidate_branch_count"
        )
    expected_omitted_before = (
        counts["candidate_branch_count"] - counts["candidate_evaluation_count"]
    )
    if counts["candidate_omitted_before_evaluation_count"] != expected_omitted_before:
        raise RapidWrightMappingError(
            f"{field}.candidate_omitted_before_evaluation_count inconsistent"
        )
    if counts["computed_branch_count"] > counts["candidate_evaluation_count"]:
        raise RapidWrightMappingError(
            f"{field}.computed_branch_count exceeds candidate_evaluation_count"
        )
    expected_unavailable = (
        counts["candidate_evaluation_count"]
        - counts["computed_branch_count"]
        - counts["partial_route_geometry_branch_count"]
    )
    if counts["evaluated_unavailable_count"] != expected_unavailable:
        raise RapidWrightMappingError(f"{field}.evaluated_unavailable_count inconsistent")
    if counts["route_geometry_unavailable_branch_count"] != expected_unavailable:
        raise RapidWrightMappingError(
            f"{field}.route_geometry_unavailable_branch_count inconsistent"
        )
    if counts["full_route_geometry_branch_count"] != counts["computed_branch_count"]:
        raise RapidWrightMappingError(
            f"{field}.full_route_geometry_branch_count inconsistent"
        )
    if counts["partial_route_geometry_branch_count"] != len(route_geometry_fallbacks):
        raise RapidWrightMappingError(
            f"{field}.partial_route_geometry_branch_count mismatch"
        )
    expected_partial = (
        counts["net_pip_limited_branch_count"]
        + counts["branch_walk_limited_branch_count"]
    )
    if counts["partial_route_geometry_branch_count"] != expected_partial:
        raise RapidWrightMappingError(
            f"{field}.partial_route_geometry_branch_count inconsistent"
        )
    if counts["emitted_branch_count"] != len(route_branches):
        raise RapidWrightMappingError(f"{field}.emitted_branch_count mismatch")
    if counts["emitted_branch_count"] > counts["max_emitted_branches"]:
        raise RapidWrightMappingError(
            f"{field}.emitted_branch_count exceeds max_emitted_branches"
        )
    if counts["computed_branch_count"] < counts["emitted_branch_count"]:
        raise RapidWrightMappingError(
            f"{field}.computed_branch_count is less than emitted_branch_count"
        )
    expected_emit_omitted = (
        counts["computed_branch_count"] - counts["emitted_branch_count"]
    )
    if counts["computed_branch_omitted_by_emit_cap_count"] != expected_emit_omitted:
        raise RapidWrightMappingError(
            f"{field}.computed_branch_omitted_by_emit_cap_count inconsistent"
        )
    if check_diagnostic_count and counts["diagnostic_count"] != len(diagnostics):
        raise RapidWrightMappingError(f"{field}.diagnostic_count mismatch")
    for key in ("evaluation_limited", "route_geometry_limited", "source_limited"):
        if not isinstance(summary.get(key), bool):
            raise RapidWrightMappingError(f"{field}.{key} must be boolean")
    expected_evaluation_limited = counts["candidate_omitted_before_evaluation_count"] > 0
    if summary.get("evaluation_limited") is not expected_evaluation_limited:
        raise RapidWrightMappingError(f"{field}.evaluation_limited inconsistent")
    expected_route_geometry_limited = counts["partial_route_geometry_branch_count"] > 0
    if summary.get("route_geometry_limited") is not expected_route_geometry_limited:
        raise RapidWrightMappingError(f"{field}.route_geometry_limited inconsistent")
    expected_source_limited = (
        expected_evaluation_limited
        or counts["computed_branch_omitted_by_emit_cap_count"] > 0
        or expected_route_geometry_limited
        or counts["diagnostics_omitted_by_cap_count"] > 0
    )
    if summary.get("source_limited") is not expected_source_limited:
        raise RapidWrightMappingError(f"{field}.source_limited inconsistent")
    status = _non_empty_string(summary.get("status"), f"{field}.status")
    expected_status = (
        "evaluation_and_route_geometry_limited"
        if expected_evaluation_limited and expected_route_geometry_limited
        else "evaluation_limited"
        if expected_evaluation_limited
        else "route_geometry_limited"
        if expected_route_geometry_limited
        else "emit_cap_limited"
        if counts["computed_branch_omitted_by_emit_cap_count"] > 0
        else "diagnostic_cap_limited"
        if counts["diagnostics_omitted_by_cap_count"] > 0
        else "complete"
    )
    if status != expected_status:
        raise RapidWrightMappingError(f"{field}.status inconsistent")
    richness = summary.get("alternate_routing_richness")
    if not isinstance(richness, Mapping):
        raise RapidWrightMappingError(f"{field}.alternate_routing_richness missing")
    if not isinstance(richness.get("computed"), bool):
        raise RapidWrightMappingError(
            f"{field}.alternate_routing_richness.computed must be boolean"
        )
    if richness.get("computed") is False:
        _non_empty_string(
            richness.get("reason"),
            f"{field}.alternate_routing_richness.reason",
        )


def _validate_fanout_block(fanout: Mapping[str, Any], field: str) -> None:
    if fanout.get("source") != "RapidWright netlist/connectivity":
        raise RapidWrightMappingError(f"{field}.source mismatch")
    hot_net_count = _non_negative_int(
        fanout.get("hot_net_count"),
        f"{field}.hot_net_count",
    )
    _non_negative_int(fanout.get("max_fanout"), f"{field}.max_fanout")
    score = _finite_number(fanout.get("sink_cluster_score_max"), f"{field}.sink_cluster_score_max")
    if score < 0.0 or score > 1.0:
        raise RapidWrightMappingError(f"{field}.sink_cluster_score_max must be in [0, 1]")
    score_status = _non_empty_string(
        fanout.get("sink_cluster_score_max_status"),
        f"{field}.sink_cluster_score_max_status",
    )
    if score_status not in {"exact", "sampled", "partial", "unavailable"}:
        raise RapidWrightMappingError(
            f"{field}.sink_cluster_score_max_status invalid"
        )
    if not isinstance(fanout.get("sink_cluster_score_max_metrics_are_exact"), bool):
        raise RapidWrightMappingError(
            f"{field}.sink_cluster_score_max_metrics_are_exact must be boolean"
        )
    count_fields = {
        "high_fanout_min": _non_negative_int(
            fanout.get("high_fanout_min"),
            f"{field}.high_fanout_min",
        ),
        "hot_net_evaluation_limit": _non_negative_int(
            fanout.get("hot_net_evaluation_limit"),
            f"{field}.hot_net_evaluation_limit",
        ),
        "max_emitted_hot_nets": _non_negative_int(
            fanout.get("max_emitted_hot_nets"),
            f"{field}.max_emitted_hot_nets",
        ),
        "max_sink_pins_per_hot_net": _non_negative_int(
            fanout.get("max_sink_pins_per_hot_net"),
            f"{field}.max_sink_pins_per_hot_net",
        ),
        "hot_net_candidates_count": _non_negative_int(
            fanout.get("hot_net_candidates_count"),
            f"{field}.hot_net_candidates_count",
        ),
        "hot_net_evaluation_count": _non_negative_int(
            fanout.get("hot_net_evaluation_count"),
            f"{field}.hot_net_evaluation_count",
        ),
        "hot_net_omitted_before_sink_scan_count": _non_negative_int(
            fanout.get("hot_net_omitted_before_sink_scan_count"),
            f"{field}.hot_net_omitted_before_sink_scan_count",
        ),
        "emitted_hot_net_count": _non_negative_int(
            fanout.get("emitted_hot_net_count"),
            f"{field}.emitted_hot_net_count",
        ),
        "computed_hot_net_omitted_by_emit_cap_count": _non_negative_int(
            fanout.get("computed_hot_net_omitted_by_emit_cap_count"),
            f"{field}.computed_hot_net_omitted_by_emit_cap_count",
        ),
        "sink_scan_exact_hot_net_count": _non_negative_int(
            fanout.get("sink_scan_exact_hot_net_count"),
            f"{field}.sink_scan_exact_hot_net_count",
        ),
        "sink_scan_sampled_hot_net_count": _non_negative_int(
            fanout.get("sink_scan_sampled_hot_net_count"),
            f"{field}.sink_scan_sampled_hot_net_count",
        ),
        "sink_scan_skipped_hot_net_count": _non_negative_int(
            fanout.get("sink_scan_skipped_hot_net_count"),
            f"{field}.sink_scan_skipped_hot_net_count",
        ),
        "sink_scan_unavailable_hot_net_count": _non_negative_int(
            fanout.get("sink_scan_unavailable_hot_net_count"),
            f"{field}.sink_scan_unavailable_hot_net_count",
        ),
        "diagnostic_count": _non_negative_int(
            fanout.get("diagnostic_count"),
            f"{field}.diagnostic_count",
        ),
        "diagnostic_emit_limit": _non_negative_int(
            fanout.get("diagnostic_emit_limit"),
            f"{field}.diagnostic_emit_limit",
        ),
        "diagnostics_omitted_by_cap_count": _non_negative_int(
            fanout.get("diagnostics_omitted_by_cap_count"),
            f"{field}.diagnostics_omitted_by_cap_count",
        ),
    }
    if count_fields["hot_net_evaluation_limit"] <= 0:
        raise RapidWrightMappingError(f"{field}.hot_net_evaluation_limit must be positive")
    if count_fields["max_emitted_hot_nets"] <= 0:
        raise RapidWrightMappingError(f"{field}.max_emitted_hot_nets must be positive")
    if count_fields["max_sink_pins_per_hot_net"] <= 0:
        raise RapidWrightMappingError(f"{field}.max_sink_pins_per_hot_net must be positive")
    if count_fields["diagnostic_emit_limit"] <= 0:
        raise RapidWrightMappingError(f"{field}.diagnostic_emit_limit must be positive")
    if hot_net_count != count_fields["hot_net_candidates_count"]:
        raise RapidWrightMappingError(f"{field}.hot_net_count mismatch")
    if (
        count_fields["hot_net_evaluation_count"]
        > count_fields["hot_net_evaluation_limit"]
    ):
        raise RapidWrightMappingError(f"{field}.hot_net_evaluation_count exceeds limit")
    if (
        count_fields["hot_net_evaluation_count"]
        > count_fields["hot_net_candidates_count"]
    ):
        raise RapidWrightMappingError(
            f"{field}.hot_net_evaluation_count exceeds candidates"
        )
    expected_omitted = (
        count_fields["hot_net_candidates_count"]
        - count_fields["hot_net_evaluation_count"]
    )
    if count_fields["hot_net_omitted_before_sink_scan_count"] != expected_omitted:
        raise RapidWrightMappingError(
            f"{field}.hot_net_omitted_before_sink_scan_count inconsistent"
        )
    evaluated_status_count = (
        count_fields["sink_scan_exact_hot_net_count"]
        + count_fields["sink_scan_sampled_hot_net_count"]
        + count_fields["sink_scan_skipped_hot_net_count"]
        + count_fields["sink_scan_unavailable_hot_net_count"]
    )
    if evaluated_status_count != count_fields["hot_net_evaluation_count"]:
        raise RapidWrightMappingError(f"{field}.sink_scan status counts inconsistent")
    if count_fields["emitted_hot_net_count"] > count_fields["max_emitted_hot_nets"]:
        raise RapidWrightMappingError(f"{field}.emitted_hot_net_count exceeds cap")
    expected_emit_omitted = max(
        0,
        count_fields["hot_net_evaluation_count"]
        - count_fields["emitted_hot_net_count"],
    )
    if (
        count_fields["computed_hot_net_omitted_by_emit_cap_count"]
        != expected_emit_omitted
    ):
        raise RapidWrightMappingError(
            f"{field}.computed_hot_net_omitted_by_emit_cap_count inconsistent"
        )
    for bool_field in ("evaluation_limited", "sink_scan_limited", "source_limited"):
        if not isinstance(fanout.get(bool_field), bool):
            raise RapidWrightMappingError(f"{field}.{bool_field} must be boolean")
    expected_evaluation_limited = expected_omitted > 0
    if fanout.get("evaluation_limited") is not expected_evaluation_limited:
        raise RapidWrightMappingError(f"{field}.evaluation_limited inconsistent")
    expected_sink_scan_limited = (
        count_fields["sink_scan_sampled_hot_net_count"] > 0
        or count_fields["sink_scan_skipped_hot_net_count"] > 0
    )
    if fanout.get("sink_scan_limited") is not expected_sink_scan_limited:
        raise RapidWrightMappingError(f"{field}.sink_scan_limited inconsistent")
    expected_source_limited = (
        expected_evaluation_limited
        or expected_sink_scan_limited
        or count_fields["computed_hot_net_omitted_by_emit_cap_count"] > 0
        or count_fields["diagnostics_omitted_by_cap_count"] > 0
    )
    if fanout.get("source_limited") is not expected_source_limited:
        raise RapidWrightMappingError(f"{field}.source_limited inconsistent")
    status = _non_empty_string(fanout.get("status"), f"{field}.status")
    expected_status = (
        "evaluation_and_sink_scan_limited"
        if expected_evaluation_limited and expected_sink_scan_limited
        else "evaluation_limited"
        if expected_evaluation_limited
        else "sink_scan_limited"
        if expected_sink_scan_limited
        else "emit_cap_limited"
        if count_fields["computed_hot_net_omitted_by_emit_cap_count"] > 0
        else "diagnostic_cap_limited"
        if count_fields["diagnostics_omitted_by_cap_count"] > 0
        else "complete"
    )
    if status != expected_status:
        raise RapidWrightMappingError(f"{field}.status inconsistent")
    hot_nets = fanout.get("top_hot_nets")
    if not isinstance(hot_nets, Sequence) or isinstance(
        hot_nets,
        (str, bytes, bytearray),
    ):
        raise RapidWrightMappingError(f"{field}.top_hot_nets must be a list")
    if len(hot_nets) != count_fields["emitted_hot_net_count"]:
        raise RapidWrightMappingError(f"{field}.emitted_hot_net_count mismatch")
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
        load_geometry_status = _non_empty_string(
            hot_net.get("load_geometry_status"),
            f"{field}.top_hot_nets[{index}].load_geometry_status",
        )
        if load_geometry_status not in {
            "exact",
            "sampled",
            "skipped_due_to_fanout",
            "unavailable",
        }:
            raise RapidWrightMappingError(
                f"{field}.top_hot_nets[{index}].load_geometry_status invalid"
            )
        sink_scan_limit = _non_negative_int(
            hot_net.get("sink_scan_limit"),
            f"{field}.top_hot_nets[{index}].sink_scan_limit",
        )
        if sink_scan_limit <= 0:
            raise RapidWrightMappingError(
                f"{field}.top_hot_nets[{index}].sink_scan_limit must be positive"
            )
        sink_scan_source_count = _non_negative_int(
            hot_net.get("sink_scan_source_count"),
            f"{field}.top_hot_nets[{index}].sink_scan_source_count",
        )
        sink_scan_inspected_count = _non_negative_int(
            hot_net.get("sink_scan_inspected_count"),
            f"{field}.top_hot_nets[{index}].sink_scan_inspected_count",
        )
        sink_scan_omitted_count = _non_negative_int(
            hot_net.get("sink_scan_omitted_count"),
            f"{field}.top_hot_nets[{index}].sink_scan_omitted_count",
        )
        if sink_scan_inspected_count > sink_scan_limit:
            raise RapidWrightMappingError(
                f"{field}.top_hot_nets[{index}].sink_scan_inspected_count exceeds limit"
            )
        if sink_scan_inspected_count > sink_scan_source_count:
            raise RapidWrightMappingError(
                f"{field}.top_hot_nets[{index}].sink_scan_inspected_count exceeds source"
            )
        if sink_scan_omitted_count != sink_scan_source_count - sink_scan_inspected_count:
            raise RapidWrightMappingError(
                f"{field}.top_hot_nets[{index}].sink_scan_omitted_count inconsistent"
            )
        _non_empty_string(
            hot_net.get("sampling_policy"),
            f"{field}.top_hot_nets[{index}].sampling_policy",
        )
        sampled_metrics_are_exact = hot_net.get("sampled_metrics_are_exact")
        if not isinstance(sampled_metrics_are_exact, bool):
            raise RapidWrightMappingError(
                f"{field}.top_hot_nets[{index}].sampled_metrics_are_exact must be boolean"
            )
        if not isinstance(hot_net.get("sink_scan_api_materialized_full_list"), bool):
            raise RapidWrightMappingError(
                f"{field}.top_hot_nets[{index}].sink_scan_api_materialized_full_list "
                "must be boolean"
            )
        if load_geometry_status == "sampled":
            if sink_scan_omitted_count <= 0:
                raise RapidWrightMappingError(
                    f"{field}.top_hot_nets[{index}] sampled status requires omitted sinks"
                )
            if sampled_metrics_are_exact:
                raise RapidWrightMappingError(
                    f"{field}.top_hot_nets[{index}] sampled metrics cannot be exact"
                )
        if load_geometry_status == "exact":
            if sink_scan_omitted_count != 0:
                raise RapidWrightMappingError(
                    f"{field}.top_hot_nets[{index}] exact status cannot omit sinks"
                )
            if not sampled_metrics_are_exact:
                raise RapidWrightMappingError(
                    f"{field}.top_hot_nets[{index}] exact metrics must be exact"
                )
        load_area_value = hot_net.get("load_bbox_area_tiles2")
        sort_area = -1
        if isinstance(load_area_value, Mapping):
            _validate_unavailable_object(
                load_area_value,
                f"{field}.top_hot_nets[{index}].load_bbox_area_tiles2",
            )
            if load_geometry_status == "exact":
                raise RapidWrightMappingError(
                    f"{field}.top_hot_nets[{index}] exact load geometry missing bbox"
                )
        else:
            sort_area = _non_negative_int(
                load_area_value,
                f"{field}.top_hot_nets[{index}].load_bbox_area_tiles2",
            )
            if load_geometry_status in {"skipped_due_to_fanout", "unavailable"}:
                raise RapidWrightMappingError(
                    f"{field}.top_hot_nets[{index}] unavailable load geometry has bbox"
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


def _validate_fanout_diagnostics(diagnostics: Sequence[Any], field: str) -> None:
    for index, diagnostic in enumerate(diagnostics):
        if not isinstance(diagnostic, Mapping):
            raise RapidWrightMappingError(f"{field}[{index}] must be an object")
        _non_empty_string(
            diagnostic.get("candidate_group_id"),
            f"{field}[{index}].candidate_group_id",
        )
        _non_empty_string(diagnostic.get("net"), f"{field}[{index}].net")
        reason = _non_empty_string(
            diagnostic.get("reason"),
            f"{field}[{index}].reason",
        )
        if reason not in {
            "net_not_resolved",
            "hot_net_sink_scan_limited",
            "hot_net_evaluation_window_omitted",
            "hot_net_cap_omitted",
        }:
            raise RapidWrightMappingError(f"{field}[{index}].reason invalid")
        if not isinstance(diagnostic.get("omitted_from_snapshot"), bool):
            raise RapidWrightMappingError(
                f"{field}[{index}].omitted_from_snapshot must be boolean"
            )
        for optional_count in (
            "fanout",
            "critical_group_coverage",
            "representative_path_rank",
            "representative_net_index",
            "sink_scan_limit",
            "sink_scan_source_count",
            "sink_scan_inspected_count",
            "sink_scan_omitted_count",
        ):
            if optional_count in diagnostic:
                _non_negative_int(
                    diagnostic.get(optional_count),
                    f"{field}[{index}].{optional_count}",
                )
        if "sink_scan_limit" in diagnostic and "sink_scan_inspected_count" in diagnostic:
            if diagnostic["sink_scan_inspected_count"] > diagnostic["sink_scan_limit"]:
                raise RapidWrightMappingError(
                    f"{field}[{index}].sink_scan_inspected_count exceeds limit"
                )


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


def _mapping_from_object(value: Mapping[str, Any] | object, field: str) -> Mapping[str, Any]:
    if hasattr(value, "to_dict") and callable(getattr(value, "to_dict")):
        value = getattr(value, "to_dict")()
    if not isinstance(value, Mapping):
        raise RapidWrightMappingError(f"{field} must be an object")
    return value


def _validated_worker_runtime_limits(**limits: int) -> dict[str, int]:
    policy_names = {
        "rw_route_branch_candidate_evaluation_limit": (
            "rw_route_branch_candidate_evaluation_limit"
        ),
        "rw_max_emitted_route_branches_per_group": (
            "rw_max_emitted_route_branches_per_group"
        ),
        "rw_route_branch_diagnostic_emit_limit": (
            "rw_route_branch_diagnostic_emit_limit"
        ),
        "rw_max_net_pips_for_branch_geometry": "rw_max_net_pips_for_branch_geometry",
        "rw_max_branch_walk_pips": "rw_max_branch_walk_pips",
        "rw_hot_net_evaluation_limit": "rw_hot_net_evaluation_limit",
        "rw_max_emitted_hot_nets_per_group": "rw_max_emitted_hot_nets_per_group",
        "rw_max_hot_net_sink_pins": "rw_max_hot_net_sink_pins",
        "rw_fanout_diagnostic_emit_limit": "rw_fanout_diagnostic_emit_limit",
        "rw_route_pressure_window_width_tiles": (
            "rw_route_pressure_window_width_tiles"
        ),
        "rw_route_pressure_window_height_tiles": (
            "rw_route_pressure_window_height_tiles"
        ),
        "rw_max_route_pressure_regions": "rw_max_route_pressure_regions",
        "rw_max_overlap_regions_per_group": "rw_max_overlap_regions_per_group",
        "rw_clb_headroom_expansion_tiles": "rw_clb_headroom_expansion_tiles",
    }
    return {
        name: validate_feature_extraction_limit(
            value,
            policy_names[name],
            exception_type=RapidWrightMappingError,
        )
        for name, value in limits.items()
    }


def _validate_seed_pool_export(
    seed_pool_export: VivadoPathGroupSeedPoolExport | Mapping[str, Any],
) -> Mapping[str, Any]:
    seed_pool = (
        seed_pool_export.to_dict()
        if isinstance(seed_pool_export, VivadoPathGroupSeedPoolExport)
        else seed_pool_export
    )
    if not isinstance(seed_pool, Mapping):
        raise RapidWrightMappingError("seed_pool_export must be an object")
    if seed_pool.get("path_group_seed_pool_export_schema") != PATH_GROUP_SEED_POOL_EXPORT_SCHEMA:
        raise RapidWrightMappingError(
            "seed_pool_export schema must be "
            f"{PATH_GROUP_SEED_POOL_EXPORT_SCHEMA!r}"
        )
    _non_empty_string(seed_pool.get("target_clock"), "seed_pool_export.target_clock")
    _object_sequence(seed_pool.get("paths"), "seed_pool_export.paths")
    return seed_pool


def _seed_pool_paths_by_id(seed_pool: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    paths_by_id: dict[str, Mapping[str, Any]] = {}
    for index, raw_path in enumerate(
        _object_sequence(seed_pool.get("paths"), "seed_pool_export.paths")
    ):
        rank = _strict_int(raw_path.get("path_rank"), f"seed_pool.paths[{index}].path_rank")
        path_id_value = raw_path.get("path_id")
        path_id = (
            _non_empty_string(path_id_value, f"seed_pool.paths[{index}].path_id")
            if path_id_value is not None
            else f"seed_path_{rank:04d}"
        )
        if path_id in paths_by_id:
            raise RapidWrightMappingError(f"duplicate seed path id: {path_id}")
        slack = _finite_number(
            raw_path.get("slack_ns"),
            f"seed_pool.paths[{index}].slack_ns",
        )
        if slack >= 0.0:
            raise RapidWrightMappingError(
                f"seed path {path_id} has non-negative slack and is not failing"
            )
        normalized = dict(raw_path)
        normalized["path_id"] = path_id
        normalized["path_rank"] = rank
        normalized["slack_ns"] = slack
        normalized["timing_startpoint_pin"] = _non_empty_string(
            raw_path.get("timing_startpoint_pin"),
            f"seed_pool.paths[{index}].timing_startpoint_pin",
        )
        normalized["timing_endpoint_pin"] = _non_empty_string(
            raw_path.get("timing_endpoint_pin"),
            f"seed_pool.paths[{index}].timing_endpoint_pin",
        )
        paths_by_id[path_id] = normalized
    return paths_by_id


def _path_group_predicate_groups(clustering: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    raw_groups = clustering.get("groups")
    if not isinstance(raw_groups, Sequence) or isinstance(
        raw_groups,
        (str, bytes, bytearray),
    ):
        raise RapidWrightMappingError("path_group_clustering.groups must be a list")
    groups: list[Mapping[str, Any]] = []
    for index, group in enumerate(raw_groups):
        if not isinstance(group, Mapping):
            raise RapidWrightMappingError(
                f"path_group_clustering.groups[{index}] must be an object"
            )
        groups.append(group)
    return groups


def _generated_tcl_by_group_name(
    generated_tcl: Mapping[str, Any] | object | None,
) -> dict[str, Mapping[str, Any]]:
    if generated_tcl is None:
        return {}
    payload = _mapping_from_object(generated_tcl, "generated_tcl")
    raw_groups = payload.get("groups")
    if not isinstance(raw_groups, Sequence) or isinstance(
        raw_groups,
        (str, bytes, bytearray),
    ):
        raise RapidWrightMappingError("generated_tcl.groups must be a list")
    result: dict[str, Mapping[str, Any]] = {}
    for index, group in enumerate(raw_groups):
        if not isinstance(group, Mapping):
            raise RapidWrightMappingError(
                f"generated_tcl.groups[{index}] must be an object"
            )
        group_name = _non_empty_string(
            group.get("group_name"),
            f"generated_tcl.groups[{index}].group_name",
        )
        if group_name in result:
            raise RapidWrightMappingError(f"duplicate generated Tcl group {group_name}")
        result[group_name] = group
    return result


def _path_group_predicate_payload(
    *,
    group: Mapping[str, Any],
    group_index: int,
    seed_paths_by_id: Mapping[str, Mapping[str, Any]],
    generated_tcl_by_group: Mapping[str, Mapping[str, Any]],
    payload_config: RapidWrightMappingPayloadConfig,
) -> dict[str, Any]:
    group_name = _non_empty_string(
        group.get("group_name"),
        f"groups[{group_index}].group_name",
    )
    group_kind = _non_empty_string(
        group.get("group_kind"),
        f"groups[{group_index}].group_kind",
    )
    if group_kind not in {
        GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
        GROUP_KIND_EXACT_SEED_BOUNDARY,
    }:
        raise RapidWrightMappingError(
            f"unsupported path-group predicate kind for {group_name}: {group_kind}"
        )
    from_set = sorted(_string_sequence(group.get("from_set"), f"{group_name}.from_set"))
    to_set = sorted(_string_sequence(group.get("to_set"), f"{group_name}.to_set"))
    if not from_set or not to_set:
        raise RapidWrightMappingError(f"{group_name} from_set and to_set must be non-empty")
    group_width = _non_negative_int(group.get("group_width"), f"{group_name}.group_width")
    max_group_width = _non_negative_int(
        group.get("max_group_width"),
        f"{group_name}.max_group_width",
    )
    if group_width != len(from_set) * len(to_set):
        raise RapidWrightMappingError(f"{group_name}.group_width mismatch")
    if group_width > max_group_width:
        raise RapidWrightMappingError(f"{group_name}.group_width exceeds cap")

    covered_seed_path_ids = _string_sequence(
        group.get("covered_seed_path_ids"),
        f"{group_name}.covered_seed_path_ids",
    )
    covered_metadata = _covered_seed_metadata_by_id(group, group_name)
    covered_paths = _covered_seed_paths_from_seed_pool(
        group_name=group_name,
        covered_seed_path_ids=covered_seed_path_ids,
        seed_paths_by_id=seed_paths_by_id,
        covered_metadata=covered_metadata,
    )
    if not covered_paths:
        raise RapidWrightMappingError(f"{group_name} has no covered seed paths")
    seed_path_id = _non_empty_string(group.get("seed_path_id"), f"{group_name}.seed_path_id")
    if seed_path_id not in set(covered_seed_path_ids):
        raise RapidWrightMappingError(f"{group_name}.seed_path_id is not covered")

    representative_paths = _select_representative_paths(
        covered_paths,
        {"contains_current_absolute_worst_path": "seed_path_0001" in covered_seed_path_ids},
        payload_config.max_representative_paths_per_group,
        group_name,
    )
    capture_data_pins = _unique_ordered(
        pin
        for path in representative_paths
        for pin in _optional_pin(path.get("capture_data_pin"))
    )
    all_route_branch_observations = _route_branch_observations(covered_paths)
    selected_route_branch_observations = _route_branch_observations(representative_paths)
    route_branch_observations = selected_route_branch_observations[
        : payload_config.max_route_branch_observations_per_group
    ]

    first_data_source_pin = _first_non_empty(
        [
            *[path.get("first_data_source_pin") for path in representative_paths],
            group.get("seed_startpoint"),
            from_set[0],
        ]
    )
    required_pins = _unique_ordered(
        [first_data_source_pin, *from_set, *to_set, *capture_data_pins]
    )
    source_ordered_pins = _unique_ordered(
        [*required_pins, *_pins_from_paths(covered_paths)]
    )
    candidate_ordered_pins = _unique_ordered(
        [*required_pins, *_pins_from_paths(representative_paths)]
    )
    ordered_pins = _cap_unique_payload_values(
        required_values=required_pins,
        candidate_values=candidate_ordered_pins,
        limit=payload_config.max_ordered_pins_per_group,
        family_name="ordered_pins",
        candidate_group_id=group_name,
    )
    required_cells = _unique_ordered(
        cell for pin in required_pins for cell in _optional_cell_name_from_pin(pin)
    )
    source_ordered_cells = _unique_ordered(
        [
            *required_cells,
            *_cells_from_paths(covered_paths),
            *(
                cell
                for pin in source_ordered_pins
                for cell in _optional_cell_name_from_pin(pin)
            ),
        ]
    )
    candidate_ordered_cells = _unique_ordered(
        [
            *required_cells,
            *_cells_from_paths(representative_paths),
            *(
                cell
                for pin in ordered_pins
                for cell in _optional_cell_name_from_pin(pin)
            ),
        ]
    )
    ordered_cells = _cap_unique_payload_values(
        required_values=required_cells,
        candidate_values=candidate_ordered_cells,
        limit=payload_config.max_ordered_cells_per_group,
        family_name="ordered_cells",
        candidate_group_id=group_name,
    )
    required_nets = _unique_ordered(
        observation["net"] for observation in route_branch_observations
    )
    source_ordered_nets = _unique_ordered(_nets_from_paths(covered_paths))
    candidate_ordered_nets = _unique_ordered(
        [*required_nets, *_nets_from_paths(representative_paths)]
    )
    ordered_nets = _cap_unique_payload_values(
        required_values=required_nets,
        candidate_values=candidate_ordered_nets,
        limit=payload_config.max_ordered_nets_per_group,
        family_name="ordered_nets",
        candidate_group_id=group_name,
    )
    vivado_path_evidence_limits = _group_vivado_path_evidence_limits(
        group,
        covered_paths,
    )
    mapping_payload_limits = _mapping_payload_limits_metadata(
        config=payload_config,
        matching_paths=covered_paths,
        representative_paths=representative_paths,
        source_ordered_pins=source_ordered_pins,
        emitted_ordered_pins=ordered_pins,
        source_ordered_cells=source_ordered_cells,
        emitted_ordered_cells=ordered_cells,
        source_ordered_nets=source_ordered_nets,
        emitted_ordered_nets=ordered_nets,
        all_route_branch_observations=all_route_branch_observations,
        selected_route_branch_observations=selected_route_branch_observations,
        emitted_route_branch_observations=route_branch_observations,
        vivado_path_evidence_limits=vivado_path_evidence_limits,
    )
    generated_tcl_group = generated_tcl_by_group.get(group_name, {})
    generated_tcl_text = ""
    if generated_tcl_group:
        generated_tcl_text = _non_empty_string(
            generated_tcl_group.get("generated_tcl_text"),
            f"generated_tcl.{group_name}.generated_tcl_text",
        )
    emit_through = group.get("emit_through")
    match_anchor = group.get("match_anchor")
    covered_path_payloads = [
        _representative_seed_path_payload(
            path,
            covered_metadata[_non_empty_string(path.get("path_id"), "path_id")],
            emit_through_present=isinstance(emit_through, Mapping),
        )
        for path in covered_paths
    ]
    representative_path_payloads = [
        _representative_seed_path_payload(
            path,
            covered_metadata[_non_empty_string(path.get("path_id"), "path_id")],
            emit_through_present=isinstance(emit_through, Mapping),
        )
        for path in representative_paths
    ]
    return {
        "candidate_group_id": group_name,
        "generated_vivado_path_group_name": group_name,
        "group_kind": group_kind,
        "no_through_fallback": bool(group.get("no_through_fallback")),
        "seed_path_id": seed_path_id,
        "seed_rank": _strict_int(group.get("seed_rank"), f"{group_name}.seed_rank"),
        "seed_slack": _finite_number(group.get("seed_slack"), f"{group_name}.seed_slack"),
        "covered_seed_path_ids": list(covered_seed_path_ids),
        "covered_seed_count": len(covered_seed_path_ids),
        "from_set": from_set,
        "to_set": to_set,
        "group_width": group_width,
        "max_group_width": max_group_width,
        "match_anchor": _copy_json_like(match_anchor),
        "emit_through": _copy_json_like(emit_through),
        "generated_group_path_tcl": generated_tcl_text,
        "first_data_source_pin": first_data_source_pin,
        "timing_endpoint_pins": to_set,
        "capture_data_pins": capture_data_pins,
        "ordered_pins": ordered_pins,
        "ordered_cells": ordered_cells,
        "ordered_nets": ordered_nets,
        "route_branch_observations": route_branch_observations,
        "covered_seed_paths": covered_path_payloads,
        "vivado_path_evidence_limits": vivado_path_evidence_limits,
        "mapping_payload_limits": mapping_payload_limits,
        "representative_paths": representative_path_payloads,
        "representative_path_count": len(representative_paths),
        "matching_path_count": len(covered_paths),
    }


def _covered_seed_metadata_by_id(
    group: Mapping[str, Any],
    group_name: str,
) -> dict[str, Mapping[str, Any]]:
    result: dict[str, Mapping[str, Any]] = {}
    for index, covered in enumerate(
        _object_sequence(group.get("covered_seed_paths"), f"{group_name}.covered_seed_paths")
    ):
        path_id = _non_empty_string(
            covered.get("path_id"),
            f"{group_name}.covered_seed_paths[{index}].path_id",
        )
        result[path_id] = covered
    return result


def _covered_seed_paths_from_seed_pool(
    *,
    group_name: str,
    covered_seed_path_ids: Sequence[str],
    seed_paths_by_id: Mapping[str, Mapping[str, Any]],
    covered_metadata: Mapping[str, Mapping[str, Any]],
) -> list[Mapping[str, Any]]:
    paths: list[Mapping[str, Any]] = []
    for path_id in covered_seed_path_ids:
        if path_id not in seed_paths_by_id:
            raise RapidWrightMappingError(
                f"{group_name} references seed path {path_id!r} missing from seed pool"
            )
        if path_id not in covered_metadata:
            raise RapidWrightMappingError(
                f"{group_name} missing covered_seed_paths metadata for {path_id!r}"
            )
        path = dict(seed_paths_by_id[path_id])
        metadata = covered_metadata[path_id]
        rank = _strict_int(path.get("path_rank"), f"{path_id}.path_rank")
        metadata_rank = _strict_int(metadata.get("rank"), f"{path_id}.covered.rank")
        if metadata_rank != rank:
            raise RapidWrightMappingError(
                f"{group_name} covered rank mismatch for {path_id}: {metadata_rank} != {rank}"
            )
        paths.append(path)
    return _sort_paths_by_rank(paths)


def _representative_seed_path_payload(
    path: Mapping[str, Any],
    covered_metadata: Mapping[str, Any],
    *,
    emit_through_present: bool,
) -> dict[str, Any]:
    path_id = _non_empty_string(path.get("path_id"), "path_id")
    rank = _strict_int(path.get("path_rank"), f"{path_id}.path_rank")
    slack = _finite_number(path.get("slack_ns"), f"{path_id}.slack_ns")
    return {
        "path_id": path_id,
        "rank": rank,
        "path_rank": rank,
        "slack": slack,
        "slack_ns": slack,
        "startpoint": _non_empty_string(
            path.get("timing_startpoint_pin"),
            f"{path_id}.timing_startpoint_pin",
        ),
        "endpoint": _non_empty_string(
            path.get("timing_endpoint_pin"),
            f"{path_id}.timing_endpoint_pin",
        ),
        "timing_startpoint_pin": path.get("timing_startpoint_pin"),
        "timing_endpoint_pin": path.get("timing_endpoint_pin"),
        "first_data_source_pin": path.get("first_data_source_pin", ""),
        "capture_data_pin": path.get("capture_data_pin", ""),
        "admission_reason": covered_metadata.get("admission_reason", ""),
        "branch_overlap_status": covered_metadata.get("branch_overlap_status", ""),
        "emit_through_present": bool(emit_through_present),
        "ordered_pins": _string_sequence(path.get("ordered_pins"), "ordered_pins"),
        "ordered_cells": _string_sequence(path.get("ordered_cells"), "ordered_cells"),
        "ordered_nets": _string_sequence(path.get("ordered_nets"), "ordered_nets"),
        "net_source_pins": _string_sequence(path.get("net_source_pins"), "net_source_pins"),
        "net_sink_pins": _string_sequence(path.get("net_sink_pins"), "net_sink_pins"),
        "evidence_limits": _copy_json_like(path.get("evidence_limits", {})),
        "branch_extraction": _copy_json_like(path.get("branch_extraction", {})),
    }


def _first_non_empty(values: Sequence[Any]) -> str:
    for value in values:
        if isinstance(value, str) and value.strip():
            return value.strip()
    raise RapidWrightMappingError("expected at least one non-empty string")


def _validate_path_group_predicate_mapping_payload(
    payload: Mapping[str, Any],
) -> Mapping[str, Any]:
    if not isinstance(payload, Mapping):
        raise RapidWrightMappingError("predicate_mapping_payload must be an object")
    if payload.get("schema_version") != PATH_GROUP_PREDICATE_MAPPING_PAYLOAD_SCHEMA:
        raise RapidWrightMappingError(
            "predicate_mapping_payload schema_version must be "
            f"{PATH_GROUP_PREDICATE_MAPPING_PAYLOAD_SCHEMA!r}"
        )
    _non_empty_string(payload.get("target_clock"), "predicate_mapping_payload.target_clock")
    groups = _predicate_payload_groups(payload)
    if payload.get("candidate_group_count") != len(groups):
        raise RapidWrightMappingError("predicate_mapping_payload candidate_group_count mismatch")
    return payload


def _predicate_payload_groups(payload: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    raw_groups = payload.get("candidate_groups")
    if not isinstance(raw_groups, Sequence) or isinstance(
        raw_groups,
        (str, bytes, bytearray),
    ):
        raise RapidWrightMappingError("predicate_mapping_payload.candidate_groups must be a list")
    result: list[Mapping[str, Any]] = []
    seen: set[str] = set()
    for index, group in enumerate(raw_groups):
        if not isinstance(group, Mapping):
            raise RapidWrightMappingError(
                f"predicate_mapping_payload.candidate_groups[{index}] must be an object"
            )
        group_id = _non_empty_string(
            group.get("candidate_group_id"),
            f"predicate_mapping_payload.candidate_groups[{index}].candidate_group_id",
        )
        if group_id in seen:
            raise RapidWrightMappingError(
                f"duplicate predicate mapping group id: {group_id}"
            )
        seen.add(group_id)
        group_kind = _non_empty_string(
            group.get("group_kind"),
            f"predicate_mapping_payload.candidate_groups[{index}].group_kind",
        )
        if group_kind not in {
            GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
            GROUP_KIND_EXACT_SEED_BOUNDARY,
        }:
            raise RapidWrightMappingError(
                f"unsupported predicate mapping group kind: {group_kind}"
            )
        result.append(group)
    return result


def _validate_predicate_report_group_metadata(
    report: Mapping[str, Any],
    payload: Mapping[str, Any],
) -> None:
    expected_by_id = {
        _non_empty_string(group.get("candidate_group_id"), "candidate_group_id"): group
        for group in _predicate_payload_groups(payload)
    }
    raw_groups = report.get("candidate_groups")
    if not isinstance(raw_groups, Sequence) or isinstance(
        raw_groups,
        (str, bytes, bytearray),
    ):
        raise RapidWrightMappingError("report.candidate_groups must be a list")
    for index, report_group in enumerate(raw_groups):
        if not isinstance(report_group, Mapping):
            raise RapidWrightMappingError(f"report.candidate_groups[{index}] must be an object")
        group_id = _non_empty_string(
            report_group.get("candidate_group_id"),
            f"report.candidate_groups[{index}].candidate_group_id",
        )
        expected = expected_by_id.get(group_id)
        if expected is None:
            raise RapidWrightMappingError(f"unexpected predicate report group {group_id}")
        metadata_group = report_group
        if "group_kind" not in metadata_group and isinstance(
            report_group.get("mapping"),
            Mapping,
        ):
            metadata_group = report_group["mapping"]
        for field_name in (
            "group_kind",
            "from_set",
            "to_set",
            "covered_seed_path_ids",
            "no_through_fallback",
        ):
            if metadata_group.get(field_name) != expected.get(field_name):
                raise RapidWrightMappingError(
                    f"report group {group_id}.{field_name} does not match payload"
                )


def _object_sequence(value: Any, field: str) -> list[Mapping[str, Any]]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise RapidWrightMappingError(f"{field} must be a list of objects")
    result: list[Mapping[str, Any]] = []
    for index, item in enumerate(value):
        if not isinstance(item, Mapping):
            raise RapidWrightMappingError(f"{field}[{index}] must be an object")
        result.append(item)
    return result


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
            if group_kind != GROUP_KIND_EXACT_STARTPOINT_TO_ENDPOINT:
                raise RapidWrightMappingError(
                    f"unsupported candidate selector group_kind: {group_kind}"
                )
            try:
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
            except ContractValidationError as exc:
                raise RapidWrightMappingError(
                    f"invalid candidate selector for {candidate_group_id}: {exc}"
                ) from exc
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
            group_kind=GROUP_KIND_EXACT_STARTPOINT_TO_ENDPOINT,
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
    if path.get("timing_endpoint_pin") not in set(selector.timing_endpoint_pins):
        return False
    if selector.through_data_pins:
        raise RapidWrightMappingError("selector.through_data_pins must be empty")
    return True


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


def _sort_paths_by_rank(paths: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    return sorted(
        paths,
        key=lambda path: (
            _strict_int(path.get("path_rank"), "path_rank"),
            _non_empty_string(
                path.get("timing_endpoint_pin"),
                "timing_endpoint_pin",
            ),
        ),
    )


def _select_representative_paths(
    matching_paths: Sequence[Mapping[str, Any]],
    group: Mapping[str, Any],
    limit: int,
    candidate_group_id: str,
) -> list[Mapping[str, Any]]:
    selected: list[Mapping[str, Any]] = []
    seen_ranks: set[int] = set()
    if group.get("contains_current_absolute_worst_path") is True:
        for path in matching_paths:
            path_rank = _strict_int(path.get("path_rank"), "path_rank")
            if path_rank == 1:
                selected.append(path)
                seen_ranks.add(path_rank)
                break
    for path in matching_paths:
        if len(selected) >= limit:
            break
        path_rank = _strict_int(path.get("path_rank"), "path_rank")
        if path_rank in seen_ranks:
            continue
        selected.append(path)
        seen_ranks.add(path_rank)
    if not selected:
        raise RapidWrightMappingError(
            "No representative paths selected for RapidWright mapping payload "
            f"{candidate_group_id}"
        )
    return selected


def _pins_from_paths(paths: Sequence[Mapping[str, Any]]) -> list[str]:
    return _unique_ordered(
        [
            *(
                pin
                for path in paths
                for pin in _string_sequence(path.get("ordered_pins"), "ordered_pins")
            ),
            *(
                pin
                for path in paths
                for pin in _optional_pin(path.get("capture_data_pin"))
            ),
            *(
                pin
                for path in paths
                for pin in _string_sequence(path.get("net_source_pins"), "net_source_pins")
            ),
            *(
                pin
                for path in paths
                for pin in _string_sequence(path.get("net_sink_pins"), "net_sink_pins")
            ),
        ]
    )


def _cells_from_paths(paths: Sequence[Mapping[str, Any]]) -> list[str]:
    return _unique_ordered(
        cell
        for path in paths
        for cell in _string_sequence(path.get("ordered_cells"), "ordered_cells")
    )


def _nets_from_paths(paths: Sequence[Mapping[str, Any]]) -> list[str]:
    return _unique_ordered(
        net
        for path in paths
        for net in _string_sequence(path.get("ordered_nets"), "ordered_nets")
    )


def _cap_unique_payload_values(
    *,
    required_values: Sequence[str],
    candidate_values: Sequence[str],
    limit: int,
    family_name: str,
    candidate_group_id: str,
) -> list[str]:
    required = _unique_ordered(required_values)
    if len(required) > limit:
        raise RapidWrightMappingError(
            f"{candidate_group_id} {family_name} cap {limit} is too small to "
            f"preserve {len(required)} selector-critical values"
        )
    return _unique_ordered([*required, *candidate_values])[:limit]


def _mapping_payload_limits_metadata(
    *,
    config: RapidWrightMappingPayloadConfig,
    matching_paths: Sequence[Mapping[str, Any]],
    representative_paths: Sequence[Mapping[str, Any]],
    source_ordered_pins: Sequence[str],
    emitted_ordered_pins: Sequence[str],
    source_ordered_cells: Sequence[str],
    emitted_ordered_cells: Sequence[str],
    source_ordered_nets: Sequence[str],
    emitted_ordered_nets: Sequence[str],
    all_route_branch_observations: Sequence[Mapping[str, Any]],
    selected_route_branch_observations: Sequence[Mapping[str, Any]],
    emitted_route_branch_observations: Sequence[Mapping[str, Any]],
    vivado_path_evidence_limits: Mapping[str, Any],
) -> dict[str, Any]:
    representative_paths_omitted = len(matching_paths) - len(representative_paths)
    route_observations_omitted_by_path_cap = (
        len(all_route_branch_observations) - len(selected_route_branch_observations)
    )
    route_observations_omitted_by_observation_cap = (
        len(selected_route_branch_observations) - len(emitted_route_branch_observations)
    )
    counts = {
        "ordered_pins_source_count": len(source_ordered_pins),
        "ordered_pins_emitted_count": len(emitted_ordered_pins),
        "ordered_pins_omitted_count": max(
            0,
            len(source_ordered_pins) - len(emitted_ordered_pins),
        ),
        "ordered_cells_source_count": len(source_ordered_cells),
        "ordered_cells_emitted_count": len(emitted_ordered_cells),
        "ordered_cells_omitted_count": max(
            0,
            len(source_ordered_cells) - len(emitted_ordered_cells),
        ),
        "ordered_nets_source_count": len(source_ordered_nets),
        "ordered_nets_emitted_count": len(emitted_ordered_nets),
        "ordered_nets_omitted_count": max(
            0,
            len(source_ordered_nets) - len(emitted_ordered_nets),
        ),
        "route_branch_observations_source_count": len(all_route_branch_observations),
        "route_branch_observations_from_selected_representative_paths_count": (
            len(selected_route_branch_observations)
        ),
        "route_branch_observations_emitted_count": len(
            emitted_route_branch_observations
        ),
        "route_branch_observations_omitted_by_representative_path_cap": max(
            0,
            route_observations_omitted_by_path_cap,
        ),
        "route_branch_observations_omitted_by_observation_cap": max(
            0,
            route_observations_omitted_by_observation_cap,
        ),
        "route_branch_observations_omitted_count": max(
            0,
            len(all_route_branch_observations)
            - len(emitted_route_branch_observations),
        ),
    }
    capped_families: list[str] = []
    if representative_paths_omitted > 0:
        capped_families.append("representative_paths")
    for family in ("ordered_pins", "ordered_cells", "ordered_nets"):
        if counts[f"{family}_omitted_count"] > 0:
            capped_families.append(family)
    if counts["route_branch_observations_omitted_count"] > 0:
        capped_families.append("route_branch_observations")
    upstream_branch = vivado_path_evidence_limits.get("branch_extraction")
    branch_source_limited = (
        isinstance(upstream_branch, Mapping)
        and upstream_branch.get("source_limited") is True
    )
    upstream_source_limited = (
        vivado_path_evidence_limits.get("source_limited") is True
        or branch_source_limited
    )
    payload_limited = bool(capped_families)
    source_limited = bool(payload_limited or upstream_source_limited)
    status = (
        "payload_limited"
        if payload_limited
        else ("upstream_source_limited" if upstream_source_limited else "complete")
    )
    result = {
        "source": "fpl26_agent.features.rapidwright_mapping",
        "status": status,
        "selection_policy": (
            "candidate-group path_rank order; current absolute worst path preserved "
            "when present"
        ),
        "matching_path_count": len(matching_paths),
        "representative_paths_sent_count": len(representative_paths),
        "representative_paths_omitted_count": max(0, representative_paths_omitted),
        "limits": config.limits_dict(),
        "counts": counts,
        "capped_families": capped_families,
        "payload_limited": payload_limited,
        "source_limited": source_limited,
        "preexisting_source_limits": {
            "vivado_path_evidence_source_limited": (
                vivado_path_evidence_limits.get("source_limited") is True
            ),
            "branch_extraction_source_limited": branch_source_limited,
        },
        "notes": (
            [
                "RapidWright mapping received a capped candidate-group payload; "
                "omitted representative paths, objects, and branch observations "
                "are unknown evidence, not negative evidence."
            ]
            if payload_limited
            else []
        ),
    }
    _validate_mapping_payload_limits(result, "mapping_payload_limits")
    return result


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


def _validate_mapping_payload_limits(value: Mapping[str, Any], field: str) -> None:
    if value.get("source") != "fpl26_agent.features.rapidwright_mapping":
        raise RapidWrightMappingError(f"{field}.source mismatch")
    status = _non_empty_string(value.get("status"), f"{field}.status")
    if status not in ("complete", "upstream_source_limited", "payload_limited"):
        raise RapidWrightMappingError(f"{field}.status invalid")
    matching_path_count = _non_negative_int(
        value.get("matching_path_count"),
        f"{field}.matching_path_count",
    )
    sent_path_count = _non_negative_int(
        value.get("representative_paths_sent_count"),
        f"{field}.representative_paths_sent_count",
    )
    omitted_path_count = _non_negative_int(
        value.get("representative_paths_omitted_count"),
        f"{field}.representative_paths_omitted_count",
    )
    if matching_path_count != sent_path_count + omitted_path_count:
        raise RapidWrightMappingError(
            f"{field}.representative path counts must sum to matching_path_count"
        )
    limits = value.get("limits")
    if not isinstance(limits, Mapping):
        raise RapidWrightMappingError(f"{field}.limits must be an object")
    required_limits = (
        "representative_paths_per_group",
        "ordered_pins_per_group",
        "ordered_cells_per_group",
        "ordered_nets_per_group",
        "route_branch_observations_per_group",
    )
    for limit_name in required_limits:
        limit_value = _non_negative_int(limits.get(limit_name), f"{field}.limits.{limit_name}")
        if limit_value <= 0:
            raise RapidWrightMappingError(f"{field}.limits.{limit_name} must be positive")
    counts = value.get("counts")
    if not isinstance(counts, Mapping):
        raise RapidWrightMappingError(f"{field}.counts must be an object")
    for family in ("ordered_pins", "ordered_cells", "ordered_nets"):
        source = _non_negative_int(
            counts.get(f"{family}_source_count"),
            f"{field}.counts.{family}_source_count",
        )
        emitted = _non_negative_int(
            counts.get(f"{family}_emitted_count"),
            f"{field}.counts.{family}_emitted_count",
        )
        omitted = _non_negative_int(
            counts.get(f"{family}_omitted_count"),
            f"{field}.counts.{family}_omitted_count",
        )
        if source != emitted + omitted:
            raise RapidWrightMappingError(
                f"{field}.counts.{family} source/emitted/omitted mismatch"
            )
        if emitted > limits[f"{family}_per_group"]:
            raise RapidWrightMappingError(
                f"{field}.counts.{family}_emitted_count exceeds payload limit"
            )
    route_source = _non_negative_int(
        counts.get("route_branch_observations_source_count"),
        f"{field}.counts.route_branch_observations_source_count",
    )
    route_selected = _non_negative_int(
        counts.get("route_branch_observations_from_selected_representative_paths_count"),
        (
            f"{field}.counts."
            "route_branch_observations_from_selected_representative_paths_count"
        ),
    )
    route_emitted = _non_negative_int(
        counts.get("route_branch_observations_emitted_count"),
        f"{field}.counts.route_branch_observations_emitted_count",
    )
    route_omitted_by_path = _non_negative_int(
        counts.get("route_branch_observations_omitted_by_representative_path_cap"),
        (
            f"{field}.counts."
            "route_branch_observations_omitted_by_representative_path_cap"
        ),
    )
    route_omitted_by_cap = _non_negative_int(
        counts.get("route_branch_observations_omitted_by_observation_cap"),
        f"{field}.counts.route_branch_observations_omitted_by_observation_cap",
    )
    route_omitted = _non_negative_int(
        counts.get("route_branch_observations_omitted_count"),
        f"{field}.counts.route_branch_observations_omitted_count",
    )
    if route_source != route_selected + route_omitted_by_path:
        raise RapidWrightMappingError(
            f"{field}.counts.route_branch_observations representative cap mismatch"
        )
    if route_selected != route_emitted + route_omitted_by_cap:
        raise RapidWrightMappingError(
            f"{field}.counts.route_branch_observations cap mismatch"
        )
    if route_source != route_emitted + route_omitted:
        raise RapidWrightMappingError(
            f"{field}.counts.route_branch_observations total omitted mismatch"
        )
    if route_emitted > limits["route_branch_observations_per_group"]:
        raise RapidWrightMappingError(
            f"{field}.counts.route_branch_observations_emitted_count exceeds limit"
        )
    capped_families = value.get("capped_families")
    if not isinstance(capped_families, Sequence) or isinstance(
        capped_families,
        (str, bytes, bytearray),
    ):
        raise RapidWrightMappingError(f"{field}.capped_families must be a list")
    for family_index, family in enumerate(capped_families):
        _non_empty_string(family, f"{field}.capped_families[{family_index}]")
    payload_limited = value.get("payload_limited")
    if not isinstance(payload_limited, bool):
        raise RapidWrightMappingError(f"{field}.payload_limited must be boolean")
    source_limited = value.get("source_limited")
    if not isinstance(source_limited, bool):
        raise RapidWrightMappingError(f"{field}.source_limited must be boolean")
    preexisting = value.get("preexisting_source_limits")
    if not isinstance(preexisting, Mapping):
        raise RapidWrightMappingError(f"{field}.preexisting_source_limits must be an object")
    upstream_source_limited = False
    for key in (
        "vivado_path_evidence_source_limited",
        "branch_extraction_source_limited",
    ):
        flag = preexisting.get(key)
        if not isinstance(flag, bool):
            raise RapidWrightMappingError(
                f"{field}.preexisting_source_limits.{key} must be boolean"
            )
        upstream_source_limited = upstream_source_limited or flag
    if payload_limited != bool(capped_families):
        raise RapidWrightMappingError(f"{field}.payload_limited must match capped_families")
    if source_limited != bool(payload_limited or upstream_source_limited):
        raise RapidWrightMappingError(
            f"{field}.source_limited must include payload and upstream source limits"
        )
    expected_status = (
        "payload_limited"
        if payload_limited
        else ("upstream_source_limited" if upstream_source_limited else "complete")
    )
    if status != expected_status:
        raise RapidWrightMappingError(f"{field}.status mismatch")
    notes = value.get("notes")
    if not isinstance(notes, Sequence) or isinstance(notes, (str, bytes, bytearray)):
        raise RapidWrightMappingError(f"{field}.notes must be a list")
    for note_index, note in enumerate(notes):
        _non_empty_string(note, f"{field}.notes[{note_index}]")
    _non_empty_string(value.get("selection_policy"), f"{field}.selection_policy")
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


def _optional_cell_name_from_pin(pin_name: str) -> list[str]:
    cell_name = _cell_name_from_pin(pin_name)
    return [cell_name] if cell_name else []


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
