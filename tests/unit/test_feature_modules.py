from __future__ import annotations

import unittest
from copy import deepcopy

from fpl26_agent.config import FeatureExtractionConfig, PolicyThresholds
from fpl26_agent.features.contracts import (
    CandidatePathSelector,
    ContractValidationError,
    candidate_group_id_for_selector,
    canonical_selector_json,
    canonical_selector_sha256_prefix,
)
from fpl26_agent.features.candidate_groups import build_candidate_path_group_snapshot
from fpl26_agent.features.cross_group import build_cross_group_context
from fpl26_agent.features.evidence_flags import EvidenceFlagConfig, add_derived_evidence_flags
from fpl26_agent.features.extraction import FeatureEvidenceExtractionConfig
from fpl26_agent.features.vivado_timing import (
    VivadoCriticalPathExport,
    VivadoCriticalPathRecord,
)

from tests.evidence_fixtures import candidate_group, candidate_path_group_snapshot, global_context


class FeatureModuleTests(unittest.TestCase):
    def test_selector_hash_is_stable_and_rank_independent(self) -> None:
        selector = CandidatePathSelector(
            target_clock="clk_fpl26contest",
            group_kind="exact_startpoint_to_endpoint",
            timing_startpoint_pin="top/src_reg/C",
            first_data_source_pin="top/src_reg/Q",
            through_data_pins=(),
            timing_endpoint_pins=("top/dst_reg/D",),
            selector_policy="setup_same_clock_exact_pins",
        )

        first_json = canonical_selector_json(selector)
        second_json = canonical_selector_json(selector.to_canonical_dict())

        self.assertEqual(first_json, second_json)
        self.assertRegex(candidate_group_id_for_selector(selector), r"^pg_[0-9a-f]{10}$")
        self.assertEqual(
            candidate_group_id_for_selector(selector),
            "pg_" + canonical_selector_sha256_prefix(selector),
        )

    def test_first_data_source_pin_is_evidence_not_selector_identity(self) -> None:
        selector_a = CandidatePathSelector(
            target_clock="clk_fpl26contest",
            group_kind="exact_startpoint_to_endpoint",
            timing_startpoint_pin="top/src_reg/C",
            first_data_source_pin="top/src_reg/Q",
            through_data_pins=(),
            timing_endpoint_pins=("top/dst_reg/D",),
            selector_policy="setup_same_clock_exact_pins",
        )
        selector_b = CandidatePathSelector(
            target_clock="clk_fpl26contest",
            group_kind="exact_startpoint_to_endpoint",
            timing_startpoint_pin="top/src_reg/C",
            first_data_source_pin="top/alternate_data/O",
            through_data_pins=(),
            timing_endpoint_pins=("top/dst_reg/D",),
            selector_policy="setup_same_clock_exact_pins",
        )

        self.assertNotIn("first_data_source_pin", selector_a.to_canonical_dict())
        self.assertEqual(
            candidate_group_id_for_selector(selector_a),
            candidate_group_id_for_selector(selector_b),
        )

    def test_exact_startpoint_selector_rejects_through_pins(self) -> None:
        with self.assertRaises(ContractValidationError):
            CandidatePathSelector(
                target_clock="clk_fpl26contest",
                group_kind="exact_startpoint_to_endpoint",
                timing_startpoint_pin="top/src_reg/C",
                first_data_source_pin="top/src_reg/Q",
                through_data_pins=("top/lut/I0",),
                timing_endpoint_pins=("top/dst_reg/D",),
                selector_policy="setup_same_clock_exact_pins",
            )

    def test_candidate_builder_dedupes_by_timing_startpoint_and_endpoint(self) -> None:
        snapshot = build_candidate_path_group_snapshot(
            _vivado_export(
                [
                    _path_record(1, -0.20, endpoint="top/dst_reg/D", first_data="top/src_reg/Q"),
                    _path_record(
                        2,
                        -0.18,
                        endpoint="top/dst_reg/D",
                        first_data="top/alternate_data/O",
                    ),
                ]
            ),
            iteration=0,
            top_k=1,
        )

        groups = snapshot["candidate_path_groups"]
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["timing"]["path_count"], 2)
        self.assertEqual(
            groups[0]["selector"]["group_kind"],
            "exact_startpoint_to_endpoint",
        )
        self.assertEqual(groups[0]["selector"]["first_data_source_pin"], "top/src_reg/Q")

    def test_candidate_builder_emits_distinct_endpoints(self) -> None:
        snapshot = build_candidate_path_group_snapshot(
            _vivado_export(
                [
                    _path_record(1, -0.20, endpoint="top/a_reg/D"),
                    _path_record(2, -0.18, endpoint="top/b_reg/D"),
                ]
            ),
            iteration=0,
            top_k=2,
        )

        self.assertEqual(len(snapshot["candidate_path_groups"]), 2)
        endpoints = {
            tuple(group["selector"]["timing_endpoint_pins"])
            for group in snapshot["candidate_path_groups"]
        }
        self.assertEqual(endpoints, {("top/a_reg/D",), ("top/b_reg/D",)})

    def test_absolute_worst_path_group_is_emitted_and_id_stable(self) -> None:
        export_a = _vivado_export(
            [
                _path_record(1, -0.30, endpoint="top/a_reg/D"),
                _path_record(2, -0.10, endpoint="top/b_reg/D"),
            ]
        )
        export_b = _vivado_export(
            [
                _path_record(1, -0.30, endpoint="top/a_reg/D"),
                _path_record(2, -0.40, endpoint="top/b_reg/D"),
            ]
        )

        snapshot_a = build_candidate_path_group_snapshot(export_a, iteration=0, top_k=2)
        snapshot_b = build_candidate_path_group_snapshot(export_a, iteration=1, top_k=2)
        reordered = build_candidate_path_group_snapshot(export_b, iteration=2, top_k=2)

        self.assertEqual(
            snapshot_a["current_most_critical_group_id"],
            snapshot_a["candidate_path_groups"][0]["candidate_group_id"],
        )
        self.assertTrue(snapshot_a["candidate_path_groups"][0]["contains_current_absolute_worst_path"])
        self.assertEqual(
            {
                group["selector"]["timing_endpoint_pins"][0]: group["candidate_group_id"]
                for group in snapshot_a["candidate_path_groups"]
            },
            {
                group["selector"]["timing_endpoint_pins"][0]: group["candidate_group_id"]
                for group in snapshot_b["candidate_path_groups"]
            },
        )
        self.assertEqual(
            {
                group["selector"]["timing_endpoint_pins"][0]: group["candidate_group_id"]
                for group in snapshot_a["candidate_path_groups"]
            },
            {
                group["selector"]["timing_endpoint_pins"][0]: group["candidate_group_id"]
                for group in reordered["candidate_path_groups"]
            },
        )

    def test_runtime_config_maps_to_evidence_thresholds(self) -> None:
        config = FeatureEvidenceExtractionConfig.from_runtime_config(
            feature_extraction=FeatureExtractionConfig(
                critical_path_count=40,
                high_fanout_min=128,
            ),
            thresholds=PolicyThresholds(
                shared_net_count_top20_min=10,
                fanout_cluster_score_min=0.40,
                routing_dominated_net_delay_fraction_min=0.82,
                detour_ratio_min=2.25,
                moderate_spread_tiles_mean_max=150,
                near_zero_wns_abs_ns_max=0.05,
                strong_hold_margin_ns_min=0.03,
                llm_action_score_margin_max=0.08,
                llm_disable_time_remaining_sec=600,
            ),
        )

        self.assertEqual(config.max_paths, 40)
        self.assertEqual(config.top_k_candidate_groups, 8)
        self.assertEqual(config.high_fanout_min, 128)
        self.assertEqual(config.evidence_flags.net_delay_percent_min, 82.0)
        self.assertEqual(config.evidence_flags.detour_ratio_min, 2.25)
        self.assertEqual(config.evidence_flags.hold_slack_min_ns, 0.03)

    def test_evidence_flags_are_computed_from_raw_fields_with_diagnostics(self) -> None:
        group = candidate_group(
            route_branches=[
                {
                    "net": "top/hot",
                    "sink_pin": "top/dst_reg/D",
                    "fanout": 200,
                    "appears_in_path_count": 1,
                    "detour_ratio": 2.0,
                    "route_pip_count": 8,
                }
            ],
            fanout={
                "source": "RapidWright netlist/connectivity",
                "hot_net_count": 1,
                "max_fanout": 200,
                "top_hot_nets": [
                    {
                        "net": "top/hot",
                        "fanout": 200,
                        "critical_group_coverage": 1,
                    }
                ],
            },
        )
        snapshot = candidate_path_group_snapshot(
            current_most_critical_group_id=group["candidate_group_id"],
            candidate_path_groups=[group],
            cross_group_context={
                "reference_group_id": group["candidate_group_id"],
                "definition": "unit fixture",
                "relationships": [],
            },
        )

        result = add_derived_evidence_flags(
            snapshot=snapshot,
            global_context=global_context(),
            config=EvidenceFlagConfig(
                net_delay_percent_min=80.0,
                detour_ratio_min=1.5,
                route_pip_count_min=1,
                high_fanout_min=128,
                hold_slack_min_ns=0.0,
            ),
        )

        flags = result.candidate_path_group_snapshot["candidate_path_groups"][0][
            "derived_evidence_flags"
        ]
        self.assertTrue(flags["route_dominated_by_delay_split"])
        self.assertTrue(flags["detour_supported_by_branch_geometry"])
        self.assertTrue(flags["high_fanout_branch_present"])
        diagnostic = result.diagnostics["candidate_groups"][0]["flags"][
            "detour_supported_by_branch_geometry"
        ]
        self.assertEqual(diagnostic["status"], "computed")
        self.assertIn("candidate_path_groups[0].route_branches[].detour_ratio", diagnostic["evidence_paths"])

    def test_cross_group_context_keeps_shared_first_data_source_relationship(self) -> None:
        reference = candidate_group()
        other = deepcopy(reference)
        other["candidate_group_id"] = "pg_2222222222"
        other["generated_vivado_path_group_name"] = "pg_2222222222"
        other["current_rank"] = 2
        other["contains_current_absolute_worst_path"] = False
        other["timing"] = {**other["timing"], "worst_slack_ns": -0.09, "tns_ns": -0.09}
        snapshot = candidate_path_group_snapshot(
            current_most_critical_group_id=reference["candidate_group_id"],
            candidate_path_groups=[reference, other],
            cross_group_context={
                "reference_group_id": reference["candidate_group_id"],
                "definition": "unit fixture",
                "relationships": [],
            },
        )
        for group in snapshot["candidate_path_groups"]:
            group["congestion_and_pressure_overlap"]["vivado"] = {
                "source": "overlap with vivado_congestion_summary areas",
                "collected": False,
                "areas": [],
            }
            group["congestion_and_pressure_overlap"]["rapidwright_pressure"] = {
                "source": "overlap with RapidWright pressure windows",
                "computed": False,
                "regions": [],
            }
        rapidwright_enrichment = {
            "candidate_groups": [
                {
                    "candidate_group_id": reference["candidate_group_id"],
                    "route_branch_details": [],
                    "route_branch_summary": {"candidate_branch_count": 0},
                },
                {
                    "candidate_group_id": other["candidate_group_id"],
                    "route_branch_details": [],
                    "route_branch_summary": {"candidate_branch_count": 0},
                },
            ]
        }

        result = build_cross_group_context(
            snapshot=snapshot,
            rapidwright_enrichment=rapidwright_enrichment,
            global_context=global_context(),
        )

        relationship = result.candidate_path_group_snapshot["cross_group_context"][
            "relationships"
        ][0]
        self.assertIn(
            "shared_first_data_source_pin",
            relationship["relationship_reasons"],
        )
        self.assertEqual(relationship["shared_data_sources"], ["top/src_reg/Q"])

def _vivado_export(paths: list[VivadoCriticalPathRecord]) -> VivadoCriticalPathExport:
    return VivadoCriticalPathExport(
        target_clock="clk_fpl26contest",
        query_mode="clock_group",
        setup=True,
        max_paths_requested=200,
        nworst_requested=10,
        timing_path_max_ordered_pins=1024,
        timing_path_max_ordered_cells=1024,
        timing_path_max_branch_records=1024,
        timing_path_branch_pair_scan_limit=128,
        timing_path_segment_fallback_limit=16,
        paths=tuple(paths),
    )


def _path_record(
    rank: int,
    slack: float,
    *,
    endpoint: str,
    first_data: str = "top/src_reg/Q",
) -> VivadoCriticalPathRecord:
    return VivadoCriticalPathRecord(
        path_rank=rank,
        slack_ns=slack,
        requirement_ns=4.0,
        datapath_delay_ns=4.0 + abs(slack),
        net_delay_ns=3.0,
        logic_delay_ns=1.0,
        net_delay_percent=75.0,
        logic_delay_percent=25.0,
        logic_levels=3,
        original_vivado_clock_group="clk_fpl26contest",
        timing_startpoint_pin="top/src_reg/C",
        timing_endpoint_pin=endpoint,
        startpoint_clock="clk_fpl26contest",
        endpoint_clock="clk_fpl26contest",
        setup_clock_skew_ns=0.0,
        clock_uncertainty_ns=None,
        clock_pessimism_ns=None,
        ordered_pins=("top/src_reg/C", first_data, endpoint),
        ordered_cells=("top/src_reg", endpoint.rsplit("/", 1)[0]),
        ordered_nets=("top/net",),
        net_source_pins=(first_data,),
        net_sink_pins=(endpoint,),
        first_data_source_pin=first_data,
        capture_data_pin=endpoint,
        evidence_limits=_path_evidence_limits(),
        branch_extraction=_branch_extraction_limits(),
    )


def _path_evidence_limits() -> dict[str, object]:
    return {
        "limits": {
            "ordered_pins": {
                "limit": 1024,
                "observed_count": 3,
                "emitted_count": 3,
                "omitted_count": 0,
                "complete": True,
                "truncated_by_cap": False,
            },
            "ordered_cells": {
                "limit": 1024,
                "observed_count": 2,
                "emitted_count": 2,
                "omitted_count": 0,
                "complete": True,
                "truncated_by_cap": False,
            },
            "branch_records": {
                "limit": 1024,
                "observed_count": 1,
                "emitted_count": 1,
                "omitted_count": 0,
                "complete": True,
                "truncated_by_cap": False,
            },
        }
    }


def _branch_extraction_limits() -> dict[str, object]:
    return {
        "source": "Vivado timing path adjacent pin pairs",
        "status": "complete",
        "source_limited": False,
        "branch_pair_scan_limit": 128,
        "segment_fallback_limit": 16,
        "branch_pairs_scanned": 1,
        "branch_pairs_skipped_by_budget": 0,
        "unscanned_adjacent_pair_count_upper_bound": 0,
        "segment_fallback_attempted_count": 0,
        "segment_fallback_skipped_by_budget": 0,
        "unresolved_branch_pair_count": 0,
        "emitted_branch_record_count": 1,
        "candidate_inter_cell_pair_count_seen": 1,
    }


if __name__ == "__main__":
    unittest.main()
