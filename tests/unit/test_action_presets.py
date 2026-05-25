from __future__ import annotations

import unittest

import yaml

from fpl26_agent.config import repo_root
from fpl26_agent.recipes.clustered_replication import (
    SUPPORTED_REPLICATION_TYPES,
    normalize_clustered_replication_params,
)
from fpl26_agent.recipes.detour_local_move import normalize_detour_move_params
from fpl26_agent.types import ActionId


class ActionPresetConfigTests(unittest.TestCase):
    def test_action_presets_are_declarative_and_match_action_ids(self) -> None:
        path = repo_root() / "configs" / "action_presets.yaml"
        data = yaml.safe_load(path.read_text(encoding="utf-8"))

        self.assertEqual(data["schema_version"], 1)
        allowed = {action.value for action in ActionId}
        for preset in data["presets"]:
            self.assertEqual(
                set(preset),
                {"action_id", "params", "estimated_runtime_sec", "estimated_risk"},
            )
            self.assertIn(preset["action_id"], allowed)
            self.assertIsInstance(preset["params"], dict)
            self.assertIsInstance(preset["estimated_runtime_sec"], int)
            self.assertGreater(preset["estimated_runtime_sec"], 0)
            self.assertIn(preset["estimated_risk"], {"low", "medium", "high"})

    def test_clustered_replication_presets_are_shared_planner_cap_profiles(self) -> None:
        path = repo_root() / "configs" / "action_presets.yaml"
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        by_id = {preset["action_id"]: preset for preset in data["presets"]}

        small = normalize_clustered_replication_params(
            action_id=ActionId.REPLICATE_CLUSTERED_SMALL.value,
            params=by_id[ActionId.REPLICATE_CLUSTERED_SMALL.value]["params"],
        )
        small_params = by_id[ActionId.REPLICATE_CLUSTERED_SMALL.value]["params"]
        medium = normalize_clustered_replication_params(
            action_id=ActionId.REPLICATE_CLUSTERED_MEDIUM.value,
            params=by_id[ActionId.REPLICATE_CLUSTERED_MEDIUM.value]["params"],
        )
        medium_params = by_id[ActionId.REPLICATE_CLUSTERED_MEDIUM.value]["params"]

        self.assertEqual(small.allowed_replication_types, SUPPORTED_REPLICATION_TYPES)
        self.assertEqual(medium.allowed_replication_types, SUPPORTED_REPLICATION_TYPES)
        self.assertEqual(small.planner_algorithm, medium.planner_algorithm)
        self.assertEqual(small.cluster_policy, medium.cluster_policy)
        self.assertEqual(
            small_params["planning_root_generation_policy"],
            "vivado_path_1_only_v1",
        )
        self.assertEqual(
            medium_params["planning_root_generation_policy"],
            "vivado_path_1_only_v1",
        )
        self.assertEqual(small.repair_mode, "targeted_nets_delay")
        self.assertTrue(small_params["timing_estimate_enabled"])
        self.assertTrue(medium_params["timing_estimate_enabled"])
        self.assertTrue(small_params["only_use_empty_sites"])
        self.assertFalse(medium_params["only_use_empty_sites"])
        self.assertTrue(small_params["timing_estimate_use_for_pruning"])
        self.assertTrue(medium_params["timing_estimate_use_for_pruning"])
        for old_key in (
            "timing_estimate_max_candidates",
            "timing_estimate_use_for_ranking",
            "cross_tactic_incomplete_timing_fallback_penalty",
            "cross_tactic_model_eligible_rank_penalty",
            "cross_tactic_changed_cell_rank_penalty",
            "cross_tactic_changed_net_rank_penalty",
            "equivalent_driver_post_rewire_" + "sandbox_enabled",
        ):
            self.assertNotIn(old_key, small_params)
            self.assertNotIn(old_key, medium_params)
        self.assertFalse(small_params["clustered_sandbox_enabled"])
        self.assertEqual(small_params["clustered_sandbox_worker_count"], 1)
        self.assertEqual(small_params["clustered_sandbox_global_candidate_cap"], 5)
        self.assertEqual(small_params["clustered_sandbox_probe_budget"], 512)
        self.assertEqual(small_params["clustered_sandbox_close_relief_ratio"], 0.90)
        self.assertEqual(
            small_params["clustered_sandbox_safer_destination_relief_ratio"],
            0.75,
        )
        self.assertEqual(small.timing_estimate_strong_unfavorable_margin_ps, 150.0)
        self.assertEqual(small.timing_estimate_max_boundary_to_output_ratio, 1.5)
        self.assertEqual(small.timing_estimate_geometry_slack_ratio, 0.10)
        self.assertEqual(small_params["lut_min_moved_sink_fraction"], 0.05)
        self.assertEqual(small_params["lut_min_moved_sinks_per_replica"], 2)
        self.assertEqual(small_params["lut_boundary_benefit_gate_mode"], "timing_prune_only")
        self.assertEqual(small_params["ff_green_fanout_threshold"], 4)
        self.assertEqual(small_params["ff_model_eligible_min_fanout"], 2)
        self.assertEqual(
            small_params["ff_large_fanout_benefit_gate_mode"],
            "timing_prune_only",
        )
        self.assertEqual(small_params["ff_placement_frontier_cap_per_partition"], 4)
        self.assertEqual(
            small_params["short_cone_benefit_gate_mode"],
            "timing_prune_only",
        )
        self.assertEqual(small_params["short_cone_min_marginal_benefit_per_replica"], 0.01)
        self.assertEqual(small_params["timing_estimate_pruning_mode"], "strong_only")
        self.assertTrue(small_params["load_relief_path_impact_enabled"])
        self.assertEqual(small_params["load_relief_min_route_span_reduction"], 0.02)
        self.assertEqual(small_params["load_relief_min_fanout_drop"], 1)
        self.assertEqual(small_params["load_relief_min_moved_branch_outlier_score"], 0.20)
        self.assertFalse(small_params["load_relief_requires_timing_model"])
        self.assertFalse(small_params["short_cone_model_positive_cap_bump_enabled"])
        self.assertEqual(
            small_params["short_cone_model_positive_cap_bump_max_extra_replicas"],
            1,
        )
        self.assertEqual(
            small_params["short_cone_model_positive_cap_bump_min_benefit_ps"],
            50.0,
        )
        self.assertEqual(
            small_params["short_cone_model_positive_cap_bump_max_candidates"],
            1,
        )
        self.assertEqual(medium_params["max_candidate_objects"], 32)
        self.assertEqual(medium_params["max_paths_scanned"], 64)
        self.assertEqual(medium_params["max_candidate_sinks"], 96)
        self.assertEqual(medium_params["lut_min_moved_sink_fraction"], 0.05)
        self.assertEqual(medium_params["timing_estimate_pruning_mode"], "strong_only")
        self.assertTrue(medium_params["load_relief_path_impact_enabled"])
        self.assertEqual(medium_params["load_relief_min_route_span_reduction"], 0.02)
        self.assertEqual(medium_params["load_relief_min_moved_branch_outlier_score"], 0.20)
        self.assertFalse(medium_params["load_relief_requires_timing_model"])
        self.assertFalse(medium_params["short_cone_model_positive_cap_bump_enabled"])
        self.assertLessEqual(small.max_replicas, medium.max_replicas)
        self.assertLessEqual(small.max_sink_groups, medium.max_sink_groups)
        self.assertLessEqual(small.placement_search_radius_tiles, medium.placement_search_radius_tiles)
        self.assertEqual(small.clustered_sandbox_global_candidate_cap, 5)
        self.assertEqual(medium.clustered_sandbox_global_candidate_cap, 5)
        self.assertEqual(small.clustered_sandbox_probe_budget, 512)
        self.assertEqual(medium.clustered_sandbox_probe_budget, 1024)

    def test_p7_detour_move_presets_are_complete_exact_hash_contracts(self) -> None:
        path = repo_root() / "configs" / "action_presets.yaml"
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        by_id = {preset["action_id"]: preset for preset in data["presets"]}

        guided_params = by_id[ActionId.MOVE_DETOUR_GUIDED.value]["params"]
        fenced_params = by_id[ActionId.MOVE_DETOUR_GUIDED_FENCE_AWARE.value]["params"]
        guided = normalize_detour_move_params(
            action_id=ActionId.MOVE_DETOUR_GUIDED.value,
            params=guided_params,
        )
        fenced = normalize_detour_move_params(
            action_id=ActionId.MOVE_DETOUR_GUIDED_FENCE_AWARE.value,
            params=fenced_params,
        )

        self.assertEqual(guided.fence_mode, "none")
        self.assertEqual(fenced.fence_mode, "critical_path_window")
        self.assertEqual(guided.repair_mode, "targeted_nets_delay")
        self.assertEqual(fenced.repair_mode, "targeted_nets_delay")
        self.assertTrue(guided.only_use_empty_sites)
        self.assertTrue(fenced.only_use_empty_sites)
        self.assertFalse(guided.allow_occupied_site_free_bel)
        self.assertFalse(fenced.allow_occupied_site_free_bel)
        self.assertEqual(guided.max_moved_cells, 1)
        self.assertEqual(fenced.max_moved_cells, 1)
        self.assertEqual(guided.max_impacted_nets, 2)
        self.assertEqual(guided.max_route_repair_nets, 2)
        self.assertEqual(fenced.max_impacted_nets, 2)
        self.assertEqual(fenced.max_route_repair_nets, 2)
        self.assertEqual(guided.min_detour_ratio, 1.5)
        self.assertEqual(fenced.min_detour_ratio, 1.25)
        self.assertLessEqual(guided.search_radius_tiles, fenced.search_radius_tiles)
        self.assertLessEqual(guided.max_impacted_nets, fenced.max_impacted_nets)


if __name__ == "__main__":
    unittest.main()
