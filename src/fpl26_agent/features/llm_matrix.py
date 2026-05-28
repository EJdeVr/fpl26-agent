from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from typing import Any


LLM_GLOBAL_CONTEXT_SCHEMA_VERSION = "llm_physopt_global_context_v3"
LLM_CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION = (
    "llm_physopt_candidate_path_group_snapshot_v3"
)

_TIMING_FIELDS = (
    "path_count",
    "failing_path_count",
    "worst_slack_ns",
    "median_slack_ns",
    "tns_ns",
    "requirement_ns",
    "datapath_delay_ns",
    "net_delay_ns",
    "logic_delay_ns",
    "net_delay_percent",
    "logic_delay_percent",
    "logic_levels",
    "setup_clock_skew_ns",
)

_SELECTOR_CAP_AFFECTED_TIMING_FIELDS = (
    "path_count",
    "failing_path_count",
    "median_slack_ns",
    "tns_ns",
    "datapath_delay_ns",
    "net_delay_ns",
    "logic_delay_ns",
    "net_delay_percent",
    "logic_delay_percent",
    "logic_levels",
)

_ROUTE_BRANCH_FIELDS = (
    "appears_in_path_count",
    "fanout",
    "detour_ratio",
    "direct_distance_tiles",
    "routed_length_tiles",
    "route_pip_count",
    "net_pip_count",
    "route_tile_count",
)

_GEOMETRY_FIELDS = (
    "launch_data_pin_xy",
    "capture_data_pin_centroid_xy",
    "interior_logic_centroid_xy",
    "endpoint_midpoint_xy",
    "source_to_capture_centroid_distance_tiles",
    "capture_data_pin_spread_tiles",
    "capture_endpoint_pin_count",
    "cell_bbox_tiles",
    "clock_region_span",
    "clb_site_headroom_in_expanded_bbox",
)

_LOGIC_PLACEMENT_BALANCE_FIELDS = (
    "along_launch_to_capture_fraction",
    "perpendicular_offset_tiles",
    "sink_side_cell_fraction",
    "source_side_cell_fraction",
)

_HARD_BLOCK_ENDPOINT_MIX_FIELDS = ("bram", "dsp", "uram", "clb")

_BLOCKER_COUNT_FIELDS = (
    "bel_fixed_cells",
    "dont_touch_cells",
    "loc_fixed_cells",
    "lock_pins_luts",
    "mark_debug_nets",
)

_PRESSURE_REGION_TABLE_COLUMNS = (
    "id",
    "xmin",
    "xmax",
    "ymin",
    "ymax",
    "used_pips",
    "unique_nets",
)

_PRESSURE_TOP_OVERLAP_REGION_COUNT = 5


class LlmFeatureMatrixError(ValueError):
    """Raised when a full feature snapshot cannot be projected for LLM use."""


def build_llm_feature_matrix(snapshot: Mapping[str, Any] | Any) -> dict[str, Any]:
    """Project the full internal evidence snapshot to the pruned LLM matrix."""

    return {
        "global_context": build_llm_global_context(snapshot),
        "candidate_path_group_snapshot": build_llm_candidate_path_group_snapshot(
            snapshot
        ),
    }


def build_llm_global_context(
    snapshot_or_global_context: Mapping[str, Any] | Any,
    *,
    benchmark_id: str | None = None,
) -> dict[str, Any]:
    """Project only the once-per-session global context for LLM use."""

    payload = _snapshot_payload(snapshot_or_global_context)
    if "global_context" in payload:
        global_context = _mapping(payload.get("global_context"), "global_context")
        resolved_benchmark_id = _string(
            benchmark_id if benchmark_id is not None else payload.get("benchmark_id"),
            "benchmark_id",
        )
    else:
        global_context = _mapping(payload, "global_context")
        resolved_benchmark_id = _string(benchmark_id, "benchmark_id")
    return _project_global_context(
        global_context,
        benchmark_id=resolved_benchmark_id,
    )


def build_llm_candidate_path_group_snapshot(
    snapshot_or_candidate_path_group_snapshot: Mapping[str, Any] | Any,
) -> dict[str, Any]:
    """Project only the per-iteration candidate path group snapshot for LLM use."""

    payload = _snapshot_payload(snapshot_or_candidate_path_group_snapshot)
    if "candidate_path_group_snapshot" in payload:
        candidate_snapshot = _mapping(
            payload.get("candidate_path_group_snapshot"),
            "candidate_path_group_snapshot",
        )
    else:
        candidate_snapshot = _mapping(payload, "candidate_path_group_snapshot")
    return _project_candidate_snapshot(candidate_snapshot)


def _project_global_context(
    global_context: Mapping[str, Any],
    *,
    benchmark_id: str,
) -> dict[str, Any]:
    projected: dict[str, Any] = {
        "schema_version": LLM_GLOBAL_CONTEXT_SCHEMA_VERSION,
        "benchmark_id": benchmark_id,
    }
    analysis_scope = _project_mapping_fields(
        global_context.get("analysis_scope"),
        (
            "implementation_state",
            "target_clock",
            "single_clock_domain_only",
        ),
    )
    if analysis_scope:
        projected["analysis_scope"] = analysis_scope

    baseline_timing = _project_baseline_timing(global_context.get("baseline_timing"))
    if baseline_timing:
        projected["baseline_timing"] = baseline_timing
    critical_sample_distribution = _project_critical_sample_distribution(
        global_context.get("critical_sample_distribution")
    )
    if critical_sample_distribution:
        projected["critical_sample_distribution"] = critical_sample_distribution

    physical_pressure = _project_physical_pressure(
        global_context.get("physical_pressure")
    )
    if physical_pressure:
        projected["physical_pressure"] = physical_pressure

    projected["vivado_congestion_summary"] = _project_vivado_congestion_summary(
        global_context.get("vivado_congestion_summary")
    )
    projected["rapidwright_routing_pressure_summary"] = (
        _project_rapidwright_pressure_summary(
            global_context.get("rapidwright_routing_pressure_summary")
        )
    )
    projected["optimization_blockers"] = _project_global_blockers(
        global_context.get("optimization_blockers")
    )
    return projected


def _project_candidate_snapshot(snapshot: Mapping[str, Any]) -> dict[str, Any]:
    groups = _sequence(snapshot.get("candidate_path_groups"), "candidate_path_groups")
    projected_groups: list[dict[str, Any]] = []
    rank_by_group_id: dict[str, int] = {}
    for index, group_value in enumerate(groups):
        group = _mapping(group_value, f"candidate_path_groups[{index}]")
        candidate_group_id = _string(
            group.get("candidate_group_id"),
            f"candidate_path_groups[{index}].candidate_group_id",
        )
        rank = _criticality_rank(group, fallback=index + 1)
        rank_by_group_id[candidate_group_id] = rank
        projected_groups.append(
            _project_candidate_group(
                group,
                candidate_group_id=candidate_group_id,
                criticality_rank=rank,
            )
        )

    return {
        "schema_version": LLM_CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION,
        "iteration": _non_negative_int(snapshot.get("iteration", 0), "iteration"),
        "candidate_path_groups": projected_groups,
        "cross_group_context": _project_cross_group_context(
            snapshot.get("cross_group_context"),
            projected_groups=projected_groups,
            rank_by_group_id=rank_by_group_id,
        ),
    }


def _project_candidate_group(
    group: Mapping[str, Any],
    *,
    candidate_group_id: str,
    criticality_rank: int,
) -> dict[str, Any]:
    projected: dict[str, Any] = {
        "candidate_group_id": candidate_group_id,
        "criticality_rank": criticality_rank,
        "path_group": _project_path_group_predicate(group),
        "timing": _project_timing(group),
        "route_branches": _project_route_branches(group.get("route_branches")),
    }
    route_branches_partial = _project_route_branches_partial(group)
    if route_branches_partial:
        projected["route_branches_partial"] = route_branches_partial
    projected["geometry"] = _project_geometry(group.get("geometry"))
    projected["fanout"] = _project_fanout(group.get("fanout"))
    projected["congestion_and_pressure_overlap"] = (
        _project_congestion_and_pressure_overlap(
            group.get("congestion_and_pressure_overlap")
        )
    )
    projected["blockers"] = _project_blockers(group.get("blockers"))
    return projected


def _project_path_group_predicate(group: Mapping[str, Any]) -> dict[str, Any]:
    projected = _project_mapping_fields(
        group,
        (
            "group_kind",
            "seed_rank",
            "seed_slack",
            "covered_seed_count",
            "group_width",
            "max_group_width",
            "match_anchor_kind",
            "emit_through_object_kind",
        ),
    )
    if group.get("group_kind") == "exact_seed_boundary":
        projected["exact_seed_boundary_fallback"] = True
    else:
        projected["exact_seed_boundary_fallback"] = False
    if isinstance(group.get("no_through_fallback"), bool):
        projected["no_through_fallback"] = group["no_through_fallback"]
    if isinstance(group.get("object_fallback_evidence"), bool):
        projected["object_fallback_evidence"] = group["object_fallback_evidence"]
    for source_field, output_field in (
        ("branch_status_counts", "branch_status_counts"),
        ("branch_resolution_status_counts", "branch_resolution_status_counts"),
        ("admission_reason_counts", "admission_reason_counts"),
    ):
        value = group.get(source_field)
        if isinstance(value, Mapping):
            projected[output_field] = _copy_json_like(value)
    return projected


def _project_timing(group: Mapping[str, Any]) -> dict[str, Any]:
    timing = _mapping(group.get("timing"), "timing")
    projected: dict[str, Any] = {}
    for field_name in _TIMING_FIELDS:
        if field_name in timing:
            projected[field_name] = _copy_json_like(timing[field_name])

    selector = group.get("selector")
    validation = selector.get("validation") if isinstance(selector, Mapping) else None
    if isinstance(validation, Mapping) and validation.get("truncated_by_cap") is True:
        projected["selector_timing_sample_partial"] = {
            "queried_path_count": _non_negative_int(
                validation.get("queried_path_count"),
                "selector.validation.queried_path_count",
            ),
            "max_paths_requested": _positive_int(
                validation.get("max_paths_requested"),
                "selector.validation.max_paths_requested",
            ),
            "reason": "selector_query_cap_reached",
            "affected_fields": list(_SELECTOR_CAP_AFFECTED_TIMING_FIELDS),
        }

    hold = timing.get("hold_slack_ns_for_selector")
    if isinstance(hold, Mapping) and "min" in hold:
        projected["hold_slack_ns_for_selector"] = {"min": _copy_json_like(hold["min"])}
    elif "hold_slack_ns_for_selector" in timing:
        projected["hold_slack_ns_for_selector"] = _copy_json_like(
            timing["hold_slack_ns_for_selector"]
        )
    return projected


def _project_route_branches(value: Any) -> list[dict[str, Any]]:
    branches = value if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)) else []
    projected: list[dict[str, Any]] = []
    for index, branch_value in enumerate(branches):
        if not isinstance(branch_value, Mapping):
            continue
        branch: dict[str, Any] = {"branch_index": index}
        for field_name in _ROUTE_BRANCH_FIELDS:
            if field_name in branch_value:
                branch[field_name] = _copy_json_like(branch_value[field_name])
        projected.append(branch)
    return projected


def _project_route_branches_partial(group: Mapping[str, Any]) -> dict[str, Any]:
    summary = group.get("route_branch_summary")
    if not isinstance(summary, Mapping):
        evidence_limits = group.get("evidence_limits")
        if isinstance(evidence_limits, Mapping):
            summary = evidence_limits.get("route_branch_evaluation_limits")
    if not isinstance(summary, Mapping):
        return {}

    candidate_count = _optional_non_negative_int(summary.get("candidate_branch_count"))
    emitted_count = _optional_non_negative_int(summary.get("emitted_branch_count"))
    unavailable_count = _optional_non_negative_int(
        summary.get("route_geometry_unavailable_branch_count")
    )
    partial_count = _optional_non_negative_int(
        summary.get("partial_route_geometry_branch_count")
    )
    net_pip_limited_count = _optional_non_negative_int(
        summary.get("net_pip_limited_branch_count")
    )
    branch_walk_limited_count = _optional_non_negative_int(
        summary.get("branch_walk_limited_branch_count")
    )
    if candidate_count is None or emitted_count is None:
        return {}
    is_partial = (
        emitted_count < candidate_count
        or (unavailable_count or 0) > 0
        or (partial_count or 0) > 0
        or (net_pip_limited_count or 0) > 0
        or (branch_walk_limited_count or 0) > 0
        or summary.get("evaluation_limited") is True
        or summary.get("route_geometry_limited") is True
    )
    if not is_partial:
        return {}
    projected = {
        "candidate_branch_count": candidate_count,
        "emitted_branch_count": emitted_count,
        "route_geometry_unavailable_branch_count": unavailable_count or 0,
        "reason": _route_branches_partial_reason(
            unavailable_count=unavailable_count or 0,
            partial_count=partial_count or 0,
            net_pip_limited_count=net_pip_limited_count or 0,
            branch_walk_limited_count=branch_walk_limited_count or 0,
            evaluation_limited=summary.get("evaluation_limited") is True,
            route_geometry_limited=summary.get("route_geometry_limited") is True,
        ),
    }
    return projected


def _route_branches_partial_reason(
    *,
    unavailable_count: int,
    partial_count: int,
    net_pip_limited_count: int,
    branch_walk_limited_count: int,
    evaluation_limited: bool,
    route_geometry_limited: bool,
) -> str:
    if unavailable_count == 1:
        return "route_geometry_unavailable_for_one_candidate_branch"
    if unavailable_count > 1:
        return "route_geometry_unavailable_for_candidate_branches"
    if partial_count:
        return "partial_route_geometry_for_candidate_branches"
    if net_pip_limited_count:
        return "net_pip_limit_reached_for_candidate_branches"
    if branch_walk_limited_count:
        return "branch_walk_limit_reached_for_candidate_branches"
    if evaluation_limited:
        return "route_branch_evaluation_limit_reached"
    if route_geometry_limited:
        return "route_geometry_limit_reached"
    return "candidate_branches_not_emitted"


def _project_geometry(value: Any) -> dict[str, Any]:
    geometry = _mapping_or_empty(value)
    projected = _project_mapping_fields(geometry, _GEOMETRY_FIELDS)
    headroom = geometry.get("clb_site_headroom_details")
    if isinstance(headroom, Mapping):
        projected_headroom = _project_mapping_fields(
            headroom,
            (
                "available_clb_like_sites",
                "occupied_clb_like_sites",
                "expanded_bbox_tiles",
            ),
        )
        if projected_headroom:
            projected["clb_site_headroom_details"] = projected_headroom
    balance = geometry.get("logic_placement_balance")
    if isinstance(balance, Mapping):
        projected_balance = _project_mapping_fields(
            balance,
            _LOGIC_PLACEMENT_BALANCE_FIELDS,
        )
        if projected_balance:
            projected["logic_placement_balance"] = projected_balance
    endpoint_mix = geometry.get("hard_block_endpoint_mix")
    if isinstance(endpoint_mix, Mapping):
        projected_mix = _project_mapping_fields(
            endpoint_mix,
            _HARD_BLOCK_ENDPOINT_MIX_FIELDS,
        )
        if projected_mix:
            projected["hard_block_endpoint_mix"] = projected_mix
    return projected


def _project_fanout(value: Any) -> dict[str, Any]:
    fanout = _mapping_or_empty(value)
    if "max_fanout" in fanout:
        return {"max_fanout": _copy_json_like(fanout["max_fanout"])}
    return {"max_fanout": 0}


def _project_congestion_and_pressure_overlap(value: Any) -> dict[str, Any]:
    overlap = _mapping_or_empty(value)
    return {
        "vivado": _project_vivado_overlap(overlap.get("vivado")),
        "rapidwright_pressure": _project_rapidwright_overlap(
            overlap.get("rapidwright_pressure")
        ),
    }


def _project_vivado_overlap(value: Any) -> dict[str, Any]:
    vivado = _mapping_or_empty(value)
    areas = vivado.get("areas")
    area_list = (
        [area for area in areas if isinstance(area, Mapping)]
        if isinstance(areas, Sequence) and not isinstance(areas, (str, bytes, bytearray))
        else []
    )
    projected: dict[str, Any] = {"overlapped_area_count": len(area_list)}
    if area_list:
        compact_areas: list[dict[str, Any]] = []
        for area in area_list:
            compact = _project_mapping_fields(
                area,
                (
                    "area_id",
                    "level",
                    "direction",
                    "fraction_route_pips_inside",
                    "num_path_cells_inside",
                    "num_path_route_pips_inside",
                ),
            )
            if compact:
                compact_areas.append(compact)
        projected["areas"] = compact_areas
    return projected


def _project_rapidwright_overlap(value: Any) -> dict[str, Any]:
    pressure = _mapping_or_empty(value)
    regions = pressure.get("regions")
    region_list = (
        [region for region in regions if isinstance(region, Mapping)]
        if isinstance(regions, Sequence)
        and not isinstance(regions, (str, bytes, bytearray))
        else []
    )
    overlap_records: list[tuple[str, float, int]] = []
    for region in region_list:
        region_id = region.get("region_id")
        pip_count = region.get("path_group_pips_inside_region")
        fraction = region.get("fraction_candidate_route_pips_inside")
        if fraction is None:
            fraction = region.get("fraction_worst_path_pips_inside")
        if not isinstance(region_id, str) or not region_id:
            continue
        normalized_fraction = _number_or_zero(fraction)
        normalized_pips = _int_or_zero(pip_count)
        if normalized_fraction <= 0.0 and normalized_pips <= 0:
            continue
        overlap_records.append((region_id, normalized_fraction, normalized_pips))

    overlap_records.sort(key=lambda item: (-item[1], -item[2], item[0]))
    top_records = overlap_records[:_PRESSURE_TOP_OVERLAP_REGION_COUNT]
    omitted_records = overlap_records[_PRESSURE_TOP_OVERLAP_REGION_COUNT:]

    projected: dict[str, Any] = {
        "nonzero_overlap_region_count": len(overlap_records),
        "top_overlap_regions": [
            [region_id, fraction, pip_count]
            for region_id, fraction, pip_count in top_records
        ],
        "overlap_distribution": _pressure_overlap_distribution(overlap_records),
    }
    if omitted_records:
        projected["summarized_tail"] = {
            "omitted_nonzero_region_count": len(omitted_records),
            "max_omitted_fraction": max(record[1] for record in omitted_records),
            "max_omitted_pips": max(record[2] for record in omitted_records),
        }
    return projected


def _pressure_overlap_distribution(
    overlap_records: Sequence[tuple[str, float, int]],
) -> dict[str, int]:
    distribution = {
        "ge_0p25": 0,
        "ge_0p10_lt_0p25": 0,
        "gt_0_lt_0p10": 0,
    }
    for _, fraction, _ in overlap_records:
        if fraction >= 0.25:
            distribution["ge_0p25"] += 1
        elif fraction >= 0.10:
            distribution["ge_0p10_lt_0p25"] += 1
        elif fraction > 0.0:
            distribution["gt_0_lt_0p10"] += 1
    return distribution


def _project_blockers(value: Any) -> dict[str, Any]:
    blockers = _mapping_or_empty(value)
    projected = {
        field_name: _copy_json_like(blockers.get(field_name, 0))
        for field_name in _BLOCKER_COUNT_FIELDS
    }
    pblock_status = blockers.get("pblock_overlap_status")
    pblocks = blockers.get("pblocks_overlapped")
    if isinstance(pblock_status, Mapping) and pblock_status.get("collected") is False:
        projected["pblocks_overlapped"] = {
            "collected": False,
            "reason": _copy_json_like(
                pblock_status.get("reason", "pblock_overlap_query_not_collected")
            ),
        }
    elif isinstance(pblocks, Sequence) and not isinstance(pblocks, (str, bytes, bytearray)):
        projected["pblocks_overlapped_count"] = len(pblocks)
    elif "pblocks_overlapped_count" in blockers:
        projected["pblocks_overlapped_count"] = _copy_json_like(
            blockers["pblocks_overlapped_count"]
        )

    logic_pin_context = blockers.get("logic_pin_context")
    if isinstance(logic_pin_context, Mapping):
        projected_context = _project_mapping_fields(
            logic_pin_context,
            ("lut_cells", "lut_input_size_histogram"),
        )
        if projected_context:
            projected["logic_pin_context"] = projected_context
    return projected


def _project_cross_group_context(
    value: Any,
    *,
    projected_groups: Sequence[Mapping[str, Any]],
    rank_by_group_id: Mapping[str, int],
) -> dict[str, Any]:
    context = _mapping_or_empty(value)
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
            {
                "other_candidate_group_id": candidate_group_id,
                "other_criticality_rank": rank if rank is not None else 0,
                "route_overlap": _project_route_overlap(
                    relationship.get("route_overlap")
                    if isinstance(relationship, Mapping)
                    else None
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
        )
    projected_relationships.sort(
        key=lambda item: (
            item.get("other_criticality_rank", 0),
            str(item.get("other_candidate_group_id", "")),
        )
    )
    return {"relationships_from_criticality_rank_1": projected_relationships}


def _project_route_overlap(value: Any) -> dict[str, Any]:
    route_overlap = _mapping_or_empty(value)
    return {
        "shared_route_pip_count": _copy_json_like(
            route_overlap.get("shared_route_pip_count", 0)
        ),
        "shared_route_tile_count": _copy_json_like(
            route_overlap.get("shared_route_tile_count", 0)
        ),
        "reference_fraction_route_pips_shared": _copy_json_like(
            route_overlap.get("reference_fraction_route_pips_shared", 0.0)
        ),
        "other_fraction_route_pips_shared": _copy_json_like(
            route_overlap.get("other_fraction_route_pips_shared", 0.0)
        ),
    }


def _project_baseline_timing(value: Any) -> dict[str, Any]:
    return _project_mapping_fields(
        value,
        (
            "clock_period_ns",
            "setup",
            "hold",
        ),
    )


def _project_critical_sample_distribution(value: Any) -> dict[str, Any]:
    return _project_mapping_fields(
        value,
        (
            "sample_path_count",
            "setup_slack_ns",
            "net_delay_percent",
            "logic_delay_percent",
            "logic_levels",
            "clock_skew_ns",
        ),
    )


def _project_physical_pressure(value: Any) -> dict[str, Any]:
    pressure = _mapping_or_empty(value)
    utilization = _mapping_or_empty(pressure.get("utilization"))
    projected_utilization = {
        key: _copy_json_like(value)
        for key, value in utilization.items()
        if key != "source"
    }
    return {"utilization": projected_utilization} if projected_utilization else {}


def _project_vivado_congestion_summary(value: Any) -> dict[str, Any]:
    congestion = _mapping_or_empty(value)
    return {
        "num_reported_congestion_areas": _copy_json_like(
            congestion.get("num_reported_congestion_areas", 0)
        ),
        "max_congestion_level": _copy_json_like(
            congestion.get("max_congestion_level", 0)
        ),
    }


def _project_rapidwright_pressure_summary(value: Any) -> dict[str, Any]:
    pressure = _mapping_or_empty(value)
    projected: dict[str, Any] = {}
    if "window_size_tiles" in pressure:
        projected["window_size_tiles"] = _copy_json_like(pressure["window_size_tiles"])
    regions = pressure.get("top_pressure_regions")
    rows: list[list[Any]] = []
    if isinstance(regions, Sequence) and not isinstance(regions, (str, bytes, bytearray)):
        for region in regions:
            if not isinstance(region, Mapping):
                continue
            row = _pressure_region_table_row(region)
            if row:
                rows.append(row)
    projected["pressure_region_table"] = {
        "columns": list(_PRESSURE_REGION_TABLE_COLUMNS),
        "rows": rows,
    }
    return projected


def _pressure_region_table_row(region: Mapping[str, Any]) -> list[Any]:
    region_id = region.get("region_id")
    bbox = region.get("bbox_tiles")
    if not isinstance(region_id, str) or not isinstance(bbox, Mapping):
        return []
    required_bbox_fields = ("xmin", "xmax", "ymin", "ymax")
    if any(field not in bbox for field in required_bbox_fields):
        return []
    return [
        region_id,
        _copy_json_like(bbox["xmin"]),
        _copy_json_like(bbox["xmax"]),
        _copy_json_like(bbox["ymin"]),
        _copy_json_like(bbox["ymax"]),
        _copy_json_like(region.get("used_pips_in_window", 0)),
        _copy_json_like(region.get("unique_nets_crossing_window", 0)),
    ]


def _project_global_blockers(value: Any) -> dict[str, Any]:
    blockers = _mapping_or_empty(value)
    aliases = {
        "bel_fixed_cells": ("bel_fixed_cells", "bel_fixed_cells_in_candidate_groups"),
        "dont_touch_cells": ("dont_touch_cells", "dont_touch_cells_in_candidate_groups"),
        "loc_fixed_cells": ("loc_fixed_cells", "loc_fixed_cells_in_candidate_groups"),
        "lock_pins_luts": ("lock_pins_luts", "lock_pins_luts_in_candidate_groups"),
        "mark_debug_nets": ("mark_debug_nets", "mark_debug_nets_in_candidate_groups"),
    }
    projected: dict[str, Any] = {}
    for output_field, candidates in aliases.items():
        projected[output_field] = _copy_json_like(
            _first_present(blockers, candidates, default=0)
        )
    return projected


def _project_mapping_fields(value: Any, fields: Sequence[str]) -> dict[str, Any]:
    mapping = _mapping_or_empty(value)
    return {
        field_name: _copy_json_like(mapping[field_name])
        for field_name in fields
        if field_name in mapping
    }


def _criticality_rank(group: Mapping[str, Any], *, fallback: int) -> int:
    value = group.get("current_rank", fallback)
    return _positive_int(value, "current_rank")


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


def _first_present(
    mapping: Mapping[str, Any],
    fields: Sequence[str],
    *,
    default: Any,
) -> Any:
    for field in fields:
        if field in mapping:
            return mapping[field]
    return default


def _snapshot_payload(snapshot: Mapping[str, Any] | Any) -> Mapping[str, Any]:
    if hasattr(snapshot, "to_dict"):
        payload = snapshot.to_dict()
    else:
        payload = snapshot
    if not isinstance(payload, Mapping):
        raise LlmFeatureMatrixError("feature snapshot must be a mapping")
    return payload


def _mapping(value: Any, field_name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise LlmFeatureMatrixError(f"{field_name} must be a mapping")
    return value


def _mapping_or_empty(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _sequence(value: Any, field_name: str) -> Sequence[Any]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise LlmFeatureMatrixError(f"{field_name} must be a list")
    return value


def _string(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise LlmFeatureMatrixError(f"{field_name} must be a non-empty string")
    return value.strip()


def _positive_int(value: Any, field_name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise LlmFeatureMatrixError(f"{field_name} must be a positive integer")
    return value


def _non_negative_int(value: Any, field_name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise LlmFeatureMatrixError(f"{field_name} must be a non-negative integer")
    return value


def _optional_non_negative_int(value: Any) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return None


def _number_or_zero(value: Any) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return 0.0


def _int_or_zero(value: Any) -> int:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return 0


def _copy_json_like(value: Any) -> Any:
    return deepcopy(value)
