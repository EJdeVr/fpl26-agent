from __future__ import annotations

import unittest
from copy import deepcopy

from fpl26_agent.features.rapidwright_mapping import (
    RAPIDWRIGHT_ENRICHMENT_SCHEMA,
    RAPIDWRIGHT_MAPPING_REPORT_SCHEMA,
    RAPIDWRIGHT_MAPPING_REPORT_SOURCE,
    RapidWrightMappingError,
    apply_rapidwright_enrichment_to_snapshot,
    validate_rapidwright_enrichment_report,
)
from tests.evidence_fixtures import candidate_path_group_snapshot


class RapidWrightRouteBranchEvaluationLimitTests(unittest.TestCase):
    def test_enrichment_validator_accepts_evaluation_limited_summary(self) -> None:
        snapshot = candidate_path_group_snapshot()
        report = _enrichment_report(snapshot)

        validate_rapidwright_enrichment_report(
            report,
            checkpoint=_checkpoint(),
            candidate_path_group_snapshot=snapshot,
        )

    def test_enrichment_validator_rejects_inconsistent_evaluation_counts(self) -> None:
        snapshot = candidate_path_group_snapshot()
        report = _enrichment_report(snapshot)
        report["candidate_groups"][0]["route_branch_summary"][
            "candidate_omitted_before_evaluation_count"
        ] = 99

        with self.assertRaisesRegex(
            RapidWrightMappingError,
            "candidate_omitted_before_evaluation_count inconsistent",
        ):
            validate_rapidwright_enrichment_report(
                report,
                checkpoint=_checkpoint(),
                candidate_path_group_snapshot=snapshot,
            )

    def test_apply_enrichment_propagates_route_branch_evaluation_limits(self) -> None:
        snapshot = candidate_path_group_snapshot()
        report = _enrichment_report(snapshot)

        applied = apply_rapidwright_enrichment_to_snapshot(snapshot, report)

        group = applied["candidate_path_groups"][0]
        summary = group["route_branch_summary"]
        self.assertTrue(summary["evaluation_limited"])
        self.assertEqual(summary["candidate_evaluation_limit"], 2)
        self.assertEqual(summary["candidate_omitted_before_evaluation_count"], 3)
        limits = group["evidence_limits"]
        self.assertEqual(limits["route_branch_evaluation_limits"], summary)
        self.assertTrue(limits["rapidwright_route_branch_evaluation_limited"])
        self.assertIn(
            "route_branch_evaluation_status",
            group["fanout"],
        )
        self.assertIn(
            "route_branch_evaluation_status",
            group["congestion_and_pressure_overlap"],
        )
        self.assertIn("route_geometry_limits", limits)
        self.assertFalse(limits["rapidwright_route_geometry_limited"])
        self.assertEqual(
            group["worst_path_geometry"],
            report["candidate_groups"][0]["worst_path_geometry"],
        )
        self.assertEqual(
            group["worst_path_routing"],
            report["candidate_groups"][0]["worst_path_routing"],
        )

    def test_enrichment_validator_requires_worst_path_blocks(self) -> None:
        snapshot = candidate_path_group_snapshot()
        report = _enrichment_report(snapshot)
        del report["candidate_groups"][0]["worst_path_geometry"]

        with self.assertRaisesRegex(RapidWrightMappingError, "worst_path_geometry"):
            validate_rapidwright_enrichment_report(
                report,
                checkpoint=_checkpoint(),
                candidate_path_group_snapshot=snapshot,
            )

    def test_worst_path_geometry_rejects_group_aggregate_fields(self) -> None:
        snapshot = candidate_path_group_snapshot()
        report = _enrichment_report(snapshot)
        report["candidate_groups"][0]["worst_path_geometry"]["cell_bbox_tiles"] = {
            "xmin": 0,
            "xmax": 0,
            "ymin": 0,
            "ymax": 0,
            "area_tiles2": 1,
        }

        with self.assertRaisesRegex(RapidWrightMappingError, "group-only"):
            validate_rapidwright_enrichment_report(
                report,
                checkpoint=_checkpoint(),
                candidate_path_group_snapshot=snapshot,
            )

    def test_worst_path_routing_rejects_congestion_overlap_source_fields(self) -> None:
        snapshot = candidate_path_group_snapshot()
        report = _enrichment_report(snapshot)
        report["candidate_groups"][0]["worst_path_routing"][
            "worst_path_route_pip_set_source"
        ] = "lowest_representative_path_rank_from_emitted_route_branches"

        with self.assertRaisesRegex(RapidWrightMappingError, "congestion-overlap"):
            validate_rapidwright_enrichment_report(
                report,
                checkpoint=_checkpoint(),
                candidate_path_group_snapshot=snapshot,
            )


def _checkpoint() -> dict[str, object]:
    return {
        "path": "C:/tmp/example.dcp",
        "byte_count": 123,
        "sha256": "a" * 64,
    }


def _enrichment_report(snapshot: dict) -> dict[str, object]:
    group = snapshot["candidate_path_groups"][0]
    group_id = group["candidate_group_id"]
    mapping_limits = deepcopy(group["evidence_limits"]["mapping_payload_limits"])
    mapping_group = {
        "candidate_group_id": group_id,
        "generated_vivado_path_group_name": group_id,
        "representative_path_count": 1,
        "vivado_path_evidence_limits": deepcopy(group["evidence_limits"]),
        "mapping_payload_limits": mapping_limits,
        "input_object_counts": {
            "pins": mapping_limits["counts"]["ordered_pins_emitted_count"],
            "cells": mapping_limits["counts"]["ordered_cells_emitted_count"],
            "nets": mapping_limits["counts"]["ordered_nets_emitted_count"],
        },
        "resolved": {
            "pins": 0,
            "cells": 0,
            "nets": 0,
            "sites": 0,
            "tiles": 0,
            "routed_nets": 0,
            "pips": 0,
        },
        "unresolved": {"pins": [], "cells": [], "nets": []},
        "route_object_availability": {
            "nets_with_physical_net": 0,
            "nets_missing_physical_net": 0,
            "nets_with_pips": 0,
            "nets_without_pips": 0,
            "unique_route_tile_count": 0,
            "unique_route_pip_count": 0,
        },
    }
    mapping_report = {
        "schema_version": RAPIDWRIGHT_MAPPING_REPORT_SCHEMA,
        "source": RAPIDWRIGHT_MAPPING_REPORT_SOURCE,
        "target_clock": "clk_fpl26contest",
        "checkpoint_identity": _checkpoint(),
        "candidate_group_count": 1,
        "candidate_groups": [mapping_group],
        "summary": {
            "groups_with_unresolved_objects": 0,
            "total_unresolved_pins": 0,
            "total_unresolved_cells": 0,
            "total_unresolved_nets": 0,
        },
    }
    diagnostics = [
        _route_diagnostic(group_id, index, "source_pin_not_resolved")
        for index in range(1, 3)
    ] + [
        _route_diagnostic(
            group_id,
            index,
            "route_branch_candidate_evaluation_window_omitted",
        )
        for index in range(3, 6)
    ]
    return {
        "schema_version": RAPIDWRIGHT_ENRICHMENT_SCHEMA,
        "source": RAPIDWRIGHT_MAPPING_REPORT_SOURCE,
        "target_clock": "clk_fpl26contest",
        "checkpoint_identity": _checkpoint(),
        "mapping_report": mapping_report,
        "rapidwright_routing_pressure_summary": {
            "source": "routed_dcp",
            "computed": False,
            "definition": "Post-route routed-resource usage proxy; not Vivado congestion.",
            "scope": "full_routed_dcp",
            "route_pressure_mode": "full_design",
            "status": "unavailable",
            "cache_status": "computed",
            "cache_lookup_status": "miss",
            "cache_reused": False,
            "cache_key": {
                "checkpoint_path": _checkpoint()["path"],
                "checkpoint_byte_count": _checkpoint()["byte_count"],
                "checkpoint_sha256_prefix": _checkpoint()["sha256"][:16],
                "window_size_tiles": [5, 5],
                "max_route_pressure_regions": 10,
                "route_pressure_mode": "full_design",
            },
            "total_nets_visited": 0,
            "routed_nets_with_pips": 0,
            "routed_pips_considered": 0,
            "skipped_pips_without_tile": 0,
            "candidate_window_count": 0,
            "max_route_pressure_regions": 10,
            "window_size_tiles": [5, 5],
            "reason": "unit_test",
        },
        "route_pressure_diagnostics": {
            "source": "routed_dcp",
            "definition": "Post-route routed-resource usage proxy; not Vivado congestion.",
            "scope": "full_routed_dcp",
            "route_pressure_mode": "full_design",
            "status": "unavailable",
            "cache_status": "computed",
            "cache_lookup_status": "miss",
            "cache_reused": False,
            "cache_key": {
                "checkpoint_path": _checkpoint()["path"],
                "checkpoint_byte_count": _checkpoint()["byte_count"],
                "checkpoint_sha256_prefix": _checkpoint()["sha256"][:16],
                "window_size_tiles": [5, 5],
                "max_route_pressure_regions": 10,
                "route_pressure_mode": "full_design",
            },
            "net_policy": "unit_test",
            "window_size_tiles": [5, 5],
            "total_nets_visited": 0,
            "routed_nets_with_pips": 0,
            "routed_pips_considered": 0,
            "skipped_pips_without_tile": 0,
            "candidate_window_count": 0,
            "emitted_region_count": 0,
            "reason": "unit_test",
        },
        "candidate_group_count": 1,
        "candidate_groups": [
            {
                "candidate_group_id": group_id,
                "generated_vivado_path_group_name": group_id,
                "mapping": mapping_group,
                "geometry": _geometry(),
                "worst_path_geometry": _worst_path_geometry(),
                "worst_path_routing": _worst_path_routing(group_id),
                "route_branches": [],
                "route_branch_details": [],
                "route_branch_geometry_fallbacks": [],
                "route_branch_diagnostics": diagnostics,
                "route_branch_summary": {
                    "definition": (
                        "Unique candidate timing branches keyed by net, source pin, "
                        "and sink pin."
                    ),
                    "candidate_branch_count": 5,
                    "candidate_evaluation_limit": 2,
                    "candidate_evaluation_count": 2,
                    "candidate_omitted_before_evaluation_count": 3,
                    "evaluated_unavailable_count": 2,
                    "computed_branch_count": 0,
                    "emitted_branch_count": 0,
                    "computed_branch_omitted_by_emit_cap_count": 0,
                    "max_net_pips_for_branch_geometry": 8192,
                    "max_branch_walk_pips": 2048,
                    "full_route_geometry_branch_count": 0,
                    "partial_route_geometry_branch_count": 0,
                    "net_pip_limited_branch_count": 0,
                    "branch_walk_limited_branch_count": 0,
                    "route_geometry_unavailable_branch_count": 2,
                    "diagnostic_count": len(diagnostics),
                    "diagnostic_emit_limit": 32,
                    "diagnostics_omitted_by_cap_count": 0,
                    "max_emitted_branches": 12,
                    "evaluation_limited": True,
                    "route_geometry_limited": False,
                    "source_limited": True,
                    "status": "evaluation_limited",
                    "alternate_routing_richness": {
                        "computed": False,
                        "reason": "optional_metric_not_collected_by_current_worker_contract",
                    },
                },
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
                "fanout_details": {"top_hot_nets": []},
                "fanout_diagnostics": [],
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
                        "regions": [],
                    },
                },
                "congestion_and_pressure_overlap_details": {},
                "congestion_and_pressure_overlap_diagnostics": [],
            }
        ],
        "summary": {
            "groups_with_unresolved_objects": 0,
            "total_unresolved_pins": 0,
            "total_unresolved_cells": 0,
            "total_unresolved_nets": 0,
            "groups_with_complete_endpoint_geometry": 0,
            "groups_with_geometry_diagnostics": 0,
            "groups_with_route_branches": 0,
            "total_route_branches": 0,
            "total_route_branch_candidates": 5,
            "route_branch_candidate_evaluation_limit": 2,
            "groups_with_route_branch_evaluation_limit": 1,
            "total_route_branch_candidate_evaluation_count": 2,
            "total_route_branch_candidates_omitted_before_evaluation": 3,
            "total_route_branch_computed_branches": 0,
            "total_route_branch_computed_omitted_by_emit_cap": 0,
            "max_net_pips_for_branch_geometry": 8192,
            "max_branch_walk_pips": 2048,
            "groups_with_route_geometry_limit": 0,
            "total_full_route_geometry_branches": 0,
            "total_partial_route_geometry_branches": 0,
            "total_net_pip_limited_branches": 0,
            "total_branch_walk_limited_branches": 0,
            "total_route_geometry_unavailable_branches": 2,
            "total_route_branch_diagnostics": len(diagnostics),
            "groups_with_hot_fanout_nets": 0,
            "total_hot_fanout_nets": 0,
            "total_fanout_diagnostics": 0,
            "hot_net_evaluation_limit": 15,
            "max_hot_net_sink_pins": 512,
            "groups_with_hot_net_evaluation_limit": 0,
            "groups_with_sink_scan_limit": 0,
            "total_hot_net_candidates": 0,
            "total_hot_net_evaluation_count": 0,
            "total_hot_nets_omitted_before_sink_scan": 0,
            "total_computed_hot_nets_omitted_by_emit_cap": 0,
            "total_sink_scan_exact_hot_nets": 0,
            "total_sink_scan_sampled_hot_nets": 0,
            "total_sink_scan_skipped_hot_nets": 0,
            "total_sink_scan_unavailable_hot_nets": 0,
            "total_fanout_diagnostics_omitted_by_cap": 0,
        },
    }


def _route_diagnostic(group_id: str, index: int, reason: str) -> dict[str, object]:
    return {
        "candidate_group_id": group_id,
        "net": f"top/net_{index}",
        "source_pin": f"top/src_{index}/O",
        "sink_pin": f"top/sink_{index}/I",
        "reason": reason,
        "omitted_from_snapshot": True,
        "appears_in_path_count": 1,
        "representative_path_rank": index,
        "representative_net_index": index,
    }


def _geometry() -> dict[str, object]:
    unavailable = {"available": False, "reason": "unit_test"}
    return {
        "source": RAPIDWRIGHT_MAPPING_REPORT_SOURCE,
        "launch_data_pin_xy": unavailable,
        "capture_data_pin_centroid_xy": unavailable,
        "capture_data_pin_spread_tiles": unavailable,
        "source_to_capture_centroid_distance_tiles": unavailable,
        "endpoint_midpoint_xy": unavailable,
        "cell_bbox_tiles": {
            "xmin": 0,
            "xmax": 0,
            "ymin": 0,
            "ymax": 0,
            "area_tiles2": 1,
        },
        "interior_logic_centroid_xy": unavailable,
        "logic_placement_balance": {
            "definition": "Interior logic cells only; excludes launch/capture endpoints.",
            "available": False,
            "reason": "unit_test",
        },
        "clock_region_span": 0,
        "clb_site_headroom_in_expanded_bbox": unavailable,
        "hard_block_endpoint_mix": {
            "clb": 0.0,
            "bram": 0.0,
            "dsp": 0.0,
            "uram": 0.0,
            "classified_endpoint_count": 0,
        },
    }


def _worst_path_geometry() -> dict[str, object]:
    return {
        "source": RAPIDWRIGHT_MAPPING_REPORT_SOURCE,
        "launch_data_pin_xy": [10.0, 20.0],
        "capture_data_pin_centroid_xy": [16.0, 24.0],
        "interior_logic_centroid_xy": [13.0, 22.0],
        "endpoint_midpoint_xy": [13.0, 22.0],
        "source_to_capture_centroid_distance_tiles": 10.0,
        "capture_data_pin_spread_tiles": 0.0,
        "logic_placement_balance": {
            "along_launch_to_capture_fraction": 0.5,
            "perpendicular_offset_tiles": 0.0,
            "source_side_cell_fraction": 0.5,
            "sink_side_cell_fraction": 0.5,
        },
    }


def _worst_path_routing(group_id: str) -> dict[str, object]:
    return {
        "source": RAPIDWRIGHT_MAPPING_REPORT_SOURCE,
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
    }


if __name__ == "__main__":
    unittest.main()
