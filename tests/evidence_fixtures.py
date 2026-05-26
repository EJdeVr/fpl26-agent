from __future__ import annotations

from copy import deepcopy
from typing import Any

from fpl26_agent.features.contracts import (
    CandidatePathSelector,
    candidate_group_id_for_selector,
    canonical_selector_sha256_prefix,
)
from fpl26_agent.features.extraction import EvidenceFeatureSnapshot


FLAG_NAMES = (
    "route_dominated_by_delay_split",
    "detour_supported_by_branch_geometry",
    "congestion_overlap_present",
    "high_fanout_branch_present",
    "logic_depth_extreme_relative_to_sample",
    "hold_margin_available_for_selector",
)


def selector() -> CandidatePathSelector:
    return CandidatePathSelector(
        target_clock="clk_fpl26contest",
        group_kind="exact_source_to_endpoint",
        timing_startpoint_pin="top/src_reg/C",
        first_data_source_pin="top/src_reg/Q",
        through_data_pins=(),
        timing_endpoint_pins=("top/dst_reg/D",),
        selector_policy="setup_same_clock_exact_pins",
    )


def selector_payload() -> dict[str, Any]:
    item = selector()
    payload = item.to_canonical_dict()
    payload["canonical_selector_json_sha256_prefix"] = canonical_selector_sha256_prefix(item)
    payload["generated_group_path_tcl"] = generated_group_path_tcl()
    payload["validation"] = {
        "collected": True,
        "status": "validated",
        "queried_path_count": 1,
    }
    payload["path_group_validation"] = {
        "status": "ok",
        "created": True,
        "report_timing_group_succeeded": True,
        "report_timing_path_count": 1,
        "cleanup_succeeded": True,
        "actual_group_path_from_pin": "top/src_reg/C",
        "generated_group_path_tcl": generated_group_path_tcl(),
    }
    return payload


def generated_group_path_tcl() -> str:
    group_id = candidate_group_id_for_selector(selector())
    return (
        f"group_path -name {group_id} "
        "-from [fpl26_feature_resolve_exact_pin generated_group_path_pin top/src_reg/C] "
        "-to [fpl26_feature_resolve_exact_pin generated_group_path_pin top/dst_reg/D]"
    )


def path_group_validation_export() -> dict[str, Any]:
    group_id = candidate_group_id_for_selector(selector())
    return {
        "target_clock": "clk_fpl26contest",
        "max_paths_requested": 20,
        "nworst_requested": 20,
        "groups": [
            {
                "candidate_group_id": group_id,
                "generated_vivado_path_group_name": group_id,
                "status": "ok",
                "created": True,
                "report_timing_group_succeeded": True,
                "report_timing_path_count": 1,
                "cleanup_succeeded": True,
                "actual_group_path_from_pin": "top/src_reg/C",
                "generated_group_path_tcl": generated_group_path_tcl(),
            }
        ],
    }


def candidate_group(**overrides: Any) -> dict[str, Any]:
    item = selector()
    group_id = candidate_group_id_for_selector(item)
    group = {
        "candidate_group_id": group_id,
        "generated_vivado_path_group_name": group_id,
        "original_vivado_clock_group": "clk_fpl26contest",
        "current_rank": 1,
        "contains_current_absolute_worst_path": True,
        "selector": selector_payload(),
        "timing": {
            "source": "Vivado get_timing_paths",
            "path_count": 1,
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
            "hold_slack_ns_for_selector": {
                "source": "Vivado hold query with same selector",
                "collected": True,
                "min": 0.02,
            },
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
            "paths_with_anchor_search_budget_reached": 0,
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
                "source": "Vivado timing path adjacent pin pairs",
                "status": "complete",
                "source_limited": False,
                "paths_considered": 1,
                "paths_with_branch_pair_scan_budget_reached": 0,
                "paths_with_segment_fallback_budget_reached": 0,
                "paths_with_anchor_search_budget_reached": 0,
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
                    "anchor_search_limit": 64,
                },
                "route_branch_observations_complete": True,
                "branch_splitting_decisions_may_be_constrained": False,
            },
            "notes": [],
        },
        "geometry": {},
        "route_branches": [],
        "fanout": {},
        "congestion_and_pressure_overlap": {
            "vivado": {"source": "overlap with vivado_congestion_summary areas", "collected": False, "reason": "not_collected"},
            "rapidwright_pressure": {"source": "overlap with RapidWright pressure windows", "computed": False, "reason": "not_computed"},
        },
        "blockers": {},
        "derived_evidence_flags": {name: False for name in FLAG_NAMES},
    }
    group.update(overrides)
    return group


def candidate_path_group_snapshot(**overrides: Any) -> dict[str, Any]:
    group = candidate_group()
    snapshot = {
        "schema_version": "llm_physopt_candidate_path_group_snapshot_v2",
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
            "clock_skew_ns": {"min": 0.0, "median": 0.0, "max": 0.0},
        },
        "physical_pressure": {
            "source": "Vivado report_utilization plus candidate-group placement context",
            "utilization": {"source": "Vivado report_utilization"},
            "placement": {},
        },
        "vivado_congestion_summary": {
            "source": "report_design_analysis -congestion",
            "collected": False,
            "reason": "not_run",
        },
        "rapidwright_routing_pressure_summary": {
            "source": "routed_dcp",
            "computed": False,
            "reason": "not_computed",
            "definition": "Post-route routed-resource usage proxy; not Vivado congestion.",
        },
        "global_fanout_context": {
            "source": "RapidWright netlist/connectivity",
            "computed": False,
            "reason": "not_computed",
        },
        "optimization_blockers": {
            "source": "Vivado properties + RapidWright DCP metadata where available",
            "scope": "target_clock",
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
