from __future__ import annotations

import unittest
from copy import deepcopy

from fpl26_agent.config import FeatureExtractionConfig, PolicyThresholds
from fpl26_agent.features.cross_group import build_cross_group_context
from fpl26_agent.features.evidence_flags import EvidenceFlagConfig, add_derived_evidence_flags
from fpl26_agent.features.extraction import FeatureEvidenceExtractionConfig

from tests.evidence_fixtures import candidate_group, candidate_path_group_snapshot, global_context


class FeatureModuleTests(unittest.TestCase):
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
        self.assertEqual(config.evidence_flags.high_fanout_min, 128)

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

    def test_cross_group_context_keeps_generated_predicate_relationships(self) -> None:
        reference = candidate_group()
        other = deepcopy(reference)
        other["candidate_group_id"] = "PG_AUTO_1"
        other["generated_vivado_path_group_name"] = "PG_AUTO_1"
        other["group_name"] = "PG_AUTO_1"
        other["current_rank"] = 2
        other["contains_current_absolute_worst_path"] = False
        other["seed_path_id"] = "seed_path_0002"
        other["covered_seed_path_ids"] = ["seed_path_0002"]
        other["covered_seed_paths"][0]["path_id"] = "seed_path_0002"
        other["from_set"] = ["top/other_src_reg/C"]
        other["seed_startpoint"] = "top/other_src_reg/C"
        other["covered_seed_paths"][0]["startpoint"] = "top/other_src_reg/C"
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
            "shared_seed_endpoint",
            relationship["relationship_reasons"],
        )
        self.assertEqual(relationship["shared_seed_endpoints"], ["top/dst_reg/D"])
if __name__ == "__main__":
    unittest.main()
