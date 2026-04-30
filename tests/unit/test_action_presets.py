from __future__ import annotations

import unittest

import yaml

from fpl26_agent.config import repo_root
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


if __name__ == "__main__":
    unittest.main()
