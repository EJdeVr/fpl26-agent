from __future__ import annotations

import unittest

from fpl26_agent.planning import (
    NullPlanner,
    PlannedAction,
    PlannerDecision,
    PlanningRequest,
    ScriptedPlanner,
)
from fpl26_agent.types import ActionId


class PlanningInterfaceTests(unittest.TestCase):
    def test_null_planner_stops_with_stable_reason(self) -> None:
        decision = NullPlanner().choose(PlanningRequest(iteration_index=0))

        self.assertEqual(decision.kind, "stop")
        self.assertIsNone(decision.action)
        self.assertEqual(decision.reason, "planner_no_action")
        self.assertEqual(decision.to_json_dict()["reason"], "planner_no_action")

    def test_scripted_planner_returns_actions_then_stops(self) -> None:
        planner = ScriptedPlanner(
            [
                {
                    "action_id": ActionId.PHYSOPT_RUNTIME.value,
                    "params": {"physopt_mode": "scoped_routing_opt"},
                    "rationale": "smoke physopt run",
                },
                PlannedAction(
                    action_id=ActionId.PHYSOPT_EXPLORE.value,
                    params={},
                    rationale="second action",
                    source="unit-test",
                ),
            ]
        )

        first = planner.choose(PlanningRequest(iteration_index=0))
        second = planner.choose(PlanningRequest(iteration_index=1))
        exhausted = planner.choose(PlanningRequest(iteration_index=2))

        self.assertEqual(first.kind, "action")
        assert first.action is not None
        self.assertEqual(first.action.action_id, ActionId.PHYSOPT_RUNTIME.value)
        self.assertEqual(first.action.params["physopt_mode"], "scoped_routing_opt")
        self.assertEqual(first.reason, "smoke physopt run")
        self.assertEqual(second.kind, "action")
        assert second.action is not None
        self.assertEqual(second.action.source, "unit-test")
        self.assertEqual(exhausted.kind, "stop")
        self.assertEqual(exhausted.reason, "script_exhausted")

    def test_scripted_planner_from_manifest_actions(self) -> None:
        planner = ScriptedPlanner.from_manifest_actions(
            [
                {
                    "action_id": ActionId.PHYSOPT_RUNTIME.value,
                    "params": {},
                    "rationale": "manifest action",
                }
            ]
        )

        decision = planner.choose(
            PlanningRequest(
                iteration_index=0,
                benchmark_id="vexriscv_re-place_2025.1",
                scenario_id="physopt_runtime_smoke",
            )
        )

        self.assertEqual(decision.kind, "action")
        assert decision.action is not None
        self.assertEqual(decision.action.action_id, ActionId.PHYSOPT_RUNTIME.value)
        payload = decision.to_json_dict()
        self.assertEqual(payload["action"]["rationale"], "manifest action")

    def test_scripted_planner_rejects_invalid_action_shape(self) -> None:
        with self.assertRaisesRegex(ValueError, "action_id"):
            ScriptedPlanner.from_manifest_actions([{"params": {}}])

        with self.assertRaisesRegex(ValueError, "params"):
            ScriptedPlanner.from_manifest_actions(
                [{"action_id": ActionId.PHYSOPT_RUNTIME.value, "params": []}]
            )

    def test_planner_decision_validates_shape(self) -> None:
        with self.assertRaisesRegex(ValueError, "action is required"):
            PlannerDecision(kind="action")

        with self.assertRaisesRegex(ValueError, "one of"):
            PlannerDecision(kind="delegate")


if __name__ == "__main__":
    unittest.main()
