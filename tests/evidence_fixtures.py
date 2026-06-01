from __future__ import annotations

from copy import deepcopy
from typing import Any

from fpl26_agent.features.extraction import EvidenceFeatureSnapshot


FLAG_NAMES = (
    "route_dominated_by_delay_split",
    "detour_supported_by_branch_geometry",
    "congestion_overlap_present",
    "high_fanout_branch_present",
    "logic_depth_extreme_relative_to_sample",
)


def candidate_group(**overrides: Any) -> dict[str, Any]:
    group_id = "PG_AUTO_0"
    generated_tcl = (
        "set PG_AUTO_0_FROM [get_pins -quiet [list {top/src_reg/C}]]\n"
        "set PG_AUTO_0_TO [get_pins -quiet [list {top/dst_reg/D}]]\n"
        "set PG_AUTO_0_THROUGH [get_nets -quiet [list {top/net0}]]\n"
        "group_path -name {PG_AUTO_0} \\\n"
        "  -from    ${PG_AUTO_0_FROM} \\\n"
        "  -through ${PG_AUTO_0_THROUGH} \\\n"
        "  -to      ${PG_AUTO_0_TO}"
    )
    cleanup_tcl = (
        "group_path -default \\\n"
        "  -from ${PG_AUTO_0_FROM} \\\n"
        "  -through ${PG_AUTO_0_THROUGH} \\\n"
        "  -to   ${PG_AUTO_0_TO}"
    )
    covered_path = {
        "path_id": "seed_path_0001",
        "rank": 1,
        "path_rank": 1,
        "slack": -0.1,
        "slack_ns": -0.1,
        "setup_clock_skew_ns": 0.0,
        "startpoint": "top/src_reg/C",
        "endpoint": "top/dst_reg/D",
        "timing_startpoint_pin": "top/src_reg/C",
        "timing_endpoint_pin": "top/dst_reg/D",
        "admission_reason": "seed_path",
        "branch_overlap_status": "seed_path",
        "emit_through_present": True,
        "ordered_pins": ["top/src_reg/C", "top/src_reg/Q", "top/dst_reg/D"],
        "ordered_cells": ["top/src_reg", "top/dst_reg"],
        "ordered_nets": ["top/net0"],
        "net_source_pins": ["top/src_reg/Q"],
        "net_sink_pins": ["top/dst_reg/D"],
        "evidence_limits": {},
        "branch_extraction": {},
    }
    group = {
        "candidate_group_id": group_id,
        "generated_vivado_path_group_name": group_id,
        "group_name": group_id,
        "group_kind": "critical_path_branch_cluster",
        "original_vivado_clock_group": "clk_fpl26contest",
        "current_rank": 1,
        "contains_current_absolute_worst_path": True,
        "seed_path_id": "seed_path_0001",
        "seed_rank": 1,
        "seed_slack": -0.1,
        "seed_startpoint": "top/src_reg/C",
        "seed_endpoint": "top/dst_reg/D",
        "covered_seed_path_ids": ["seed_path_0001"],
        "covered_seed_count": 1,
        "covered_seed_paths": [covered_path],
        "from_set": ["top/src_reg/C"],
        "to_set": ["top/dst_reg/D"],
        "group_width": 1,
        "max_group_width": 512,
        "seed_pool_size": 500,
        "seed_pool_nworst": 500,
        "seed_pool_failing_path_count": 1,
        "no_through_fallback": False,
        "match_anchor": {
            "anchor_kind": "pip",
            "resource_names": ["INT_X0Y0/PIP_A"],
            "net_name": "top/net0",
            "source_pin": "top/src_reg/Q",
            "sink_pin": "top/dst_reg/D",
            "segment_index": 0,
            "path_position_index": 0,
        },
        "match_anchor_kind": "pip",
        "match_anchor_physical_resource_names": ["INT_X0Y0/PIP_A"],
        "emit_through": {
            "object_kind": "net",
            "object_name": "top/net0",
        },
        "emit_through_object_kind": "net",
        "emit_through_object_name": "top/net0",
        "branch_extraction_source": "rapidwright_branch_anchor",
        "branch_resolution_status_counts": {"same_branch": 1},
        "branch_status_counts": {"resolved": 1},
        "branch_unresolved_reason_counts": {},
        "unknown_branch_count": 0,
        "definite_different_branch_count": 0,
        "evidence_source": "rapidwright_branch_anchor",
        "object_fallback_evidence": False,
        "classification_summary": {},
        "admission_reason_counts": {"seed_path": 1},
        "rejection_samples": [],
        "group_path_command": generated_tcl,
        "cleanup_group_path_command": cleanup_tcl,
        "representative_paths": [deepcopy(covered_path)],
        "representative_path_count": 1,
        "matching_path_count": 1,
        "ordered_pins": ["top/src_reg/C", "top/src_reg/Q", "top/dst_reg/D"],
        "ordered_cells": ["top/src_reg", "top/dst_reg"],
        "ordered_nets": ["top/net0"],
        "route_branch_observations": [],
        "timing": {
            "source": "Vivado failing seed pool",
            "path_count": 1,
            "failing_path_count": 1,
            "worst_slack_ns": -0.1,
            "median_slack_ns": -0.1,
            "tns_ns": -0.1,
            "requirement_ns": 4.0,
            "datapath_delay_ns": {"median": 4.1, "max": 4.1},
            "net_delay_ns": {"median": 3.4, "max": 3.4},
            "logic_delay_ns": {"median": 0.7, "max": 0.7},
            "net_delay_percent": {"median": 82.9, "max": 82.9},
            "logic_delay_percent": {"median": 17.1, "max": 17.1},
            "logic_levels": {"median": 4, "max": 4},
            "setup_clock_skew_ns": {"median": 0.0, "max_abs": 0.0},
            "hold_slack_min_ns": 0.08,
        },
        "evidence_limits": {
            "source": "Vivado timing path export",
            "status": "complete",
            "paths_considered": 1,
            "paths_with_truncated_ordered_pins": 0,
            "paths_with_truncated_ordered_cells": 0,
            "paths_with_truncated_branch_records": 0,
            "max_observed_ordered_pin_count": 4,
            "max_observed_ordered_cell_count": 2,
            "max_observed_branch_record_count": 1,
            "configured_limits": {
                "ordered_pins": 1024,
                "ordered_cells": 1024,
                "branch_records": 1024,
            },
            "paths_with_branch_pair_scan_budget_reached": 0,
            "paths_with_segment_fallback_budget_reached": 0,
            "paths_with_budget_limited_branch_extraction": 0,
            "source_limited": False,
            "limits": {
                "ordered_pins": {
                    "configured_limit": 1024,
                    "paths_with_truncation": 0,
                    "max_observed_count": 4,
                    "max_emitted_count": 4,
                },
                "ordered_cells": {
                    "configured_limit": 1024,
                    "paths_with_truncation": 0,
                    "max_observed_count": 2,
                    "max_emitted_count": 2,
                },
                "branch_records": {
                    "configured_limit": 1024,
                    "paths_with_truncation": 0,
                    "max_observed_count": 1,
                    "max_emitted_count": 1,
                },
            },
            "branch_extraction": {
                "source": "RapidWright seed-path branch extraction",
                "status": "complete",
                "source_limited": False,
                "paths_considered": 1,
                "paths_with_branch_pair_scan_budget_reached": 0,
                "paths_with_segment_fallback_budget_reached": 0,
                "paths_with_budget_limited_branch_extraction": 0,
                "paths_with_source_limited_branch_extraction": 0,
                "paths_with_unresolved_branch_pairs": 0,
                "total_branch_pairs_scanned": 1,
                "total_branch_pairs_skipped_by_budget": 0,
                "total_unscanned_adjacent_pair_count_upper_bound": 0,
                "total_segment_fallback_attempted_count": 0,
                "total_segment_fallback_skipped_by_budget": 0,
                "max_candidate_inter_cell_pair_count_seen": 1,
                "configured_budgets": {
                    "branch_pair_scan_limit": 128,
                    "segment_fallback_limit": 16,
                },
                "route_branch_observations_complete": True,
            },
            "mapping_payload_limits": {
                "source": "fpl26_agent.features.rapidwright_mapping",
                "status": "complete",
                "selection_policy": (
                    "candidate-group path_rank order; current absolute worst path "
                    "preserved when present"
                ),
                "matching_path_count": 1,
                "representative_paths_sent_count": 1,
                "representative_paths_omitted_count": 0,
                "limits": {
                    "representative_paths_per_group": 64,
                    "ordered_pins_per_group": 4096,
                    "ordered_cells_per_group": 4096,
                    "ordered_nets_per_group": 4096,
                    "route_branch_observations_per_group": 4096,
                },
                "counts": {
                    "ordered_pins_source_count": 4,
                    "ordered_pins_emitted_count": 4,
                    "ordered_pins_omitted_count": 0,
                    "ordered_cells_source_count": 2,
                    "ordered_cells_emitted_count": 2,
                    "ordered_cells_omitted_count": 0,
                    "ordered_nets_source_count": 1,
                    "ordered_nets_emitted_count": 1,
                    "ordered_nets_omitted_count": 0,
                    "route_branch_observations_source_count": 1,
                    "route_branch_observations_from_selected_representative_paths_count": 1,
                    "route_branch_observations_emitted_count": 1,
                    "route_branch_observations_omitted_by_representative_path_cap": 0,
                    "route_branch_observations_omitted_by_observation_cap": 0,
                    "route_branch_observations_omitted_count": 0,
                },
                "capped_families": [],
                "payload_limited": False,
                "source_limited": False,
                "preexisting_source_limits": {
                    "vivado_path_evidence_source_limited": False,
                    "branch_extraction_source_limited": False,
                },
                "notes": [],
            },
            "route_branch_evaluation_limits": {
                "definition": (
                    "Unique candidate timing branches keyed by net, source pin, "
                    "and sink pin."
                ),
                "candidate_branch_count": 0,
                "candidate_evaluation_limit": 36,
                "candidate_evaluation_count": 0,
                "candidate_omitted_before_evaluation_count": 0,
                "evaluated_unavailable_count": 0,
                "computed_branch_count": 0,
                "emitted_branch_count": 0,
                "computed_branch_omitted_by_emit_cap_count": 0,
                "max_net_pips_for_branch_geometry": 8192,
                "max_branch_walk_pips": 2048,
                "full_route_geometry_branch_count": 0,
                "partial_route_geometry_branch_count": 0,
                "net_pip_limited_branch_count": 0,
                "branch_walk_limited_branch_count": 0,
                "route_geometry_unavailable_branch_count": 0,
                "diagnostic_count": 0,
                "diagnostic_emit_limit": 1024,
                "diagnostics_omitted_by_cap_count": 0,
                "max_emitted_branches": 12,
                "evaluation_limited": False,
                "route_geometry_limited": False,
                "source_limited": False,
                "status": "complete",
                "alternate_routing_richness": {
                    "computed": False,
                    "reason": "optional_metric_not_collected_by_current_worker_contract",
                },
            },
            "rapidwright_route_branch_evaluation_limited": False,
            "route_geometry_limits": {
                "source": "RapidWright route branch geometry",
                "status": "complete",
                "route_geometry_limited": False,
                "source_limited": False,
                "max_net_pips_for_branch_geometry": 8192,
                "max_branch_walk_pips": 2048,
                "full_route_geometry_branch_count": 0,
                "partial_route_geometry_branch_count": 0,
                "net_pip_limited_branch_count": 0,
                "branch_walk_limited_branch_count": 0,
                "route_geometry_unavailable_branch_count": 0,
            },
            "rapidwright_route_geometry_limited": False,
            "fanout_limits": {
                "source": "RapidWright hot-net fanout sink scans",
                "status": "complete",
                "evaluation_limited": False,
                "sink_scan_limited": False,
                "source_limited": False,
                "high_fanout_min": 64,
                "hot_net_evaluation_limit": 15,
                "max_emitted_hot_nets": 5,
                "max_sink_pins_per_hot_net": 512,
                "hot_net_candidates_count": 0,
                "hot_net_evaluation_count": 0,
                "hot_net_omitted_before_sink_scan_count": 0,
                "emitted_hot_net_count": 0,
                "computed_hot_net_omitted_by_emit_cap_count": 0,
                "sink_scan_exact_hot_net_count": 0,
                "sink_scan_sampled_hot_net_count": 0,
                "sink_scan_skipped_hot_net_count": 0,
                "sink_scan_unavailable_hot_net_count": 0,
                "diagnostic_emit_limit": 32,
                "diagnostics_omitted_by_cap_count": 0,
            },
            "rapidwright_fanout_limited": False,
            "route_pressure_context": {
                "source": "routed_dcp",
                "definition": "Post-route routed-resource usage proxy; not Vivado congestion.",
                "scope": "full_routed_dcp",
                "route_pressure_mode": "full_design",
                "computed": False,
                "status": "unavailable",
                "cache_status": "computed",
                "cache_lookup_status": "miss",
                "cache_reused": False,
                "window_size_tiles": [5, 5],
                "max_route_pressure_regions": 10,
                "top_pressure_region_count": 0,
                "cache_key": {
                    "checkpoint_path": "fixture.dcp",
                    "checkpoint_byte_count": 0,
                    "checkpoint_sha256_prefix": "0000000000000000",
                    "window_size_tiles": [5, 5],
                    "max_route_pressure_regions": 10,
                    "route_pressure_mode": "full_design",
                },
            },
            "rapidwright_route_pressure_cache_reused": False,
            "notes": [],
        },
        "geometry": {},
        "worst_path_geometry": {
            "source": "RapidWright routed DCP",
            "launch_data_pin_xy": [10.0, 20.0],
            "capture_data_pin_centroid_xy": [14.0, 25.0],
            "interior_logic_centroid_xy": [12.0, 22.0],
            "endpoint_midpoint_xy": [12.0, 22.5],
            "source_to_capture_centroid_distance_tiles": 9.0,
            "capture_data_pin_spread_tiles": 0.0,
            "logic_placement_balance": {
                "along_launch_to_capture_fraction": 0.5,
                "perpendicular_offset_tiles": 0.5,
                "source_side_cell_fraction": 0.5,
                "sink_side_cell_fraction": 0.5,
            },
        },
        "worst_path_routing": {
            "source": "RapidWright routed DCP",
            "seed_path_id": "seed_path_0001",
            "path_rank": 1,
            "branch_observation_count": 1,
            "resolved_branch_count": 1,
            "route_pip_count": 3,
            "route_tile_count": 2,
            "routed_length_tiles": 4,
            "detour_ratio": 1.25,
            "max_branch_fanout": 1,
            "diagnostics": [],
        },
        "route_branch_summary": {
            "definition": (
                "Unique candidate timing branches keyed by net, source pin, and sink pin."
            ),
            "candidate_branch_count": 0,
            "candidate_evaluation_limit": 36,
            "candidate_evaluation_count": 0,
            "candidate_omitted_before_evaluation_count": 0,
            "evaluated_unavailable_count": 0,
            "computed_branch_count": 0,
            "emitted_branch_count": 0,
            "computed_branch_omitted_by_emit_cap_count": 0,
            "max_net_pips_for_branch_geometry": 8192,
            "max_branch_walk_pips": 2048,
            "full_route_geometry_branch_count": 0,
            "partial_route_geometry_branch_count": 0,
            "net_pip_limited_branch_count": 0,
            "branch_walk_limited_branch_count": 0,
            "route_geometry_unavailable_branch_count": 0,
            "diagnostic_count": 0,
            "diagnostic_emit_limit": 1024,
            "diagnostics_omitted_by_cap_count": 0,
            "max_emitted_branches": 12,
            "evaluation_limited": False,
            "route_geometry_limited": False,
            "source_limited": False,
            "status": "complete",
            "alternate_routing_richness": {
                "computed": False,
                "reason": "optional_metric_not_collected_by_current_worker_contract",
            },
        },
        "route_branches": [],
        "route_branch_geometry_fallbacks": [],
        "fanout": {
            "source": "RapidWright netlist/connectivity",
            "hot_net_count": 0,
            "max_fanout": 0,
            "sink_cluster_score_max": 0.0,
            "sink_cluster_score_max_status": "unavailable",
            "sink_cluster_score_max_metrics_are_exact": False,
            "sink_cluster_score_max_reason": "no_emitted_hot_nets",
            "high_fanout_min": 64,
            "hot_net_evaluation_limit": 15,
            "max_emitted_hot_nets": 5,
            "max_sink_pins_per_hot_net": 512,
            "hot_net_candidates_count": 0,
            "hot_net_evaluation_count": 0,
            "hot_net_omitted_before_sink_scan_count": 0,
            "emitted_hot_net_count": 0,
            "computed_hot_net_omitted_by_emit_cap_count": 0,
            "sink_scan_exact_hot_net_count": 0,
            "sink_scan_sampled_hot_net_count": 0,
            "sink_scan_skipped_hot_net_count": 0,
            "sink_scan_unavailable_hot_net_count": 0,
            "diagnostic_count": 0,
            "diagnostic_emit_limit": 32,
            "diagnostics_omitted_by_cap_count": 0,
            "evaluation_limited": False,
            "sink_scan_limited": False,
            "source_limited": False,
            "status": "complete",
            "top_hot_nets": [],
        },
        "congestion_and_pressure_overlap": {
            "rapidwright_pressure": {
                "source": "overlap with RapidWright pressure windows",
                "computed": False,
                "scope": "full_routed_dcp",
                "route_pressure_mode": "full_design",
                "route_pressure_cache_status": "computed",
                "route_pressure_cache_lookup_status": "miss",
                "route_pressure_cache_reused": False,
                "reason": "not_computed",
            },
        },
        "derived_evidence_flags": {name: False for name in FLAG_NAMES},
    }
    group.update(overrides)
    return group


def candidate_path_group_snapshot(**overrides: Any) -> dict[str, Any]:
    group = candidate_group()
    snapshot = {
        "schema_version": "llm_physopt_candidate_path_group_snapshot_v3",
        "source": "failing_seed_path_group_creation",
        "status": "ok",
        "iteration": 0,
        "target_clock": "clk_fpl26contest",
        "current_most_critical_group_id": group["candidate_group_id"],
        "candidate_path_groups": [group],
        "cross_group_context": {
            "reference_group_id": group["candidate_group_id"],
            "definition": (
                "Relationships are measured only between the current most critical "
                "group and each other emitted candidate group."
            ),
            "relationships": [],
        },
        "path_group_creation": {
            "source": "failing_seed_path_group_creation",
            "status": "ok",
            "requested_group_count": 5,
            "generated_group_count": 1,
            "max_group_width": 512,
            "seed_pool_size": 500,
            "seed_pool_nworst": 500,
            "failing_seed_count": 1,
            "failing_seed_path_ids": ["seed_path_0001"],
        },
    }
    snapshot.update(overrides)
    return snapshot


def global_context(previous_attempts: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "schema_version": "llm_physopt_global_context_v2",
        "analysis_scope": {
            "implementation_state": "fully_placed_and_routed",
            "target_clock": "clk_fpl26contest",
            "single_clock_domain_only": True,
            "checkpoint_id": "iter_00_start_" + ("a" * 16),
        },
        "baseline_timing": {
            "source": "Vivado report_timing_summary",
            "setup": {"wns_ns": -0.1, "tns_ns": -1.0, "num_failing_endpoints": 1},
            "hold": {"whs_ns": 0.02, "ths_ns": 0.0, "num_failing_endpoints": 0},
            "clock_period_ns": 4.0,
        },
        "critical_sample_distribution": {
            "source": "Vivado top setup paths",
            "sample_definition": "top 1 setup paths in clk_fpl26contest",
            "sample_path_count": 1,
            "setup_slack_ns": {"min": -0.1, "p10": -0.1, "median": -0.1, "p90": -0.1},
            "logic_levels": {"min": 4, "median": 4, "max": 4},
            "net_delay_percent": {"median": 82.9, "p90": 82.9},
            "logic_delay_percent": {"median": 17.1, "p90": 17.1},
            "clock_skew_ns": {
                "min": 0.0,
                "median": 0.0,
                "max": 0.0,
                "sample_path_count": 1,
            },
        },
        "global_fanout_context": {
            "source": "RapidWright netlist/connectivity",
            "computed": False,
            "reason": "not_computed",
        },
        "previous_attempts": list(previous_attempts or []),
    }


def evidence_feature_snapshot_dict(**overrides: Any) -> dict[str, Any]:
    snapshot = EvidenceFeatureSnapshot(
        benchmark_id="fixture",
        global_context=global_context(),
        candidate_path_group_snapshot=candidate_path_group_snapshot(),
    ).to_dict()
    snapshot.update(overrides)
    return snapshot


def evidence_feature_snapshot_object() -> EvidenceFeatureSnapshot:
    return EvidenceFeatureSnapshot(
        benchmark_id="fixture",
        global_context=deepcopy(global_context()),
        candidate_path_group_snapshot=deepcopy(candidate_path_group_snapshot()),
    )
