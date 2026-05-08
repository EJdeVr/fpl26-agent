from __future__ import annotations

import unittest

import yaml

from fpl26_agent.config import repo_root
from fpl26_agent.recipes.clustered_replication import (
    SUPPORTED_REPLICATION_TYPES,
    normalize_clustered_replication_params,
)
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
        medium = normalize_clustered_replication_params(
            action_id=ActionId.REPLICATE_CLUSTERED_MEDIUM.value,
            params=by_id[ActionId.REPLICATE_CLUSTERED_MEDIUM.value]["params"],
        )

        self.assertEqual(small.allowed_replication_types, SUPPORTED_REPLICATION_TYPES)
        self.assertEqual(medium.allowed_replication_types, SUPPORTED_REPLICATION_TYPES)
        self.assertEqual(small.planner_algorithm, medium.planner_algorithm)
        self.assertEqual(small.cluster_policy, medium.cluster_policy)
        self.assertEqual(small.repair_mode, "targeted_nets_delay")
        self.assertLessEqual(small.max_replicas, medium.max_replicas)
        self.assertLessEqual(small.max_sink_groups, medium.max_sink_groups)
        self.assertLessEqual(small.placement_search_radius_tiles, medium.placement_search_radius_tiles)


if __name__ == "__main__":
    unittest.main()
