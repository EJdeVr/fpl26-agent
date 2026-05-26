from __future__ import annotations

import unittest

from fpl26_agent.config import FeatureExtractionConfig, PolicyThresholds
from fpl26_agent.features.contracts import (
    CandidatePathSelector,
    candidate_group_id_for_selector,
    canonical_selector_json,
    canonical_selector_sha256_prefix,
)
from fpl26_agent.features.evidence_flags import EvidenceFlagConfig, add_derived_evidence_flags
from fpl26_agent.features.extraction import FeatureEvidenceExtractionConfig

from tests.evidence_fixtures import candidate_group, candidate_path_group_snapshot, global_context


class FeatureModuleTests(unittest.TestCase):
    def test_selector_hash_is_stable_and_rank_independent(self) -> None:
        selector = CandidatePathSelector(
            target_clock="clk_fpl26contest",
            group_kind="exact_source_to_endpoint",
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
        self.assertEqual(config.top_k_candidate_groups, 5)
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


if __name__ == "__main__":
    unittest.main()
