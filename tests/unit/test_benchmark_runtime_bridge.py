from __future__ import annotations

import unittest

from fpl26_agent.actions import build_default_action_registry
from tools.benchmark.manifest import ScenarioSpec
from tools.benchmark.runtime_bridge import (
    choose_compatibility_planner_decision,
    runtime_planner_for_scenario,
)


class BenchmarkRuntimeBridgeTests(unittest.TestCase):
    def test_runtime_loop_scripted_scenario_builds_scripted_planner(self) -> None:
        planner = runtime_planner_for_scenario(
            ScenarioSpec(
                id="physopt",
                runtime="loop",
                planner="scripted",
                action_id="physopt.runtime",
            )
        )

        self.assertEqual(planner.__class__.__name__, "ScriptedPlanner")

    def test_compatibility_mode_is_explicit(self) -> None:
        decision, action_filter, trace = choose_compatibility_planner_decision(
            ScenarioSpec(
                id="compat",
                runtime="compat",
                planner="scripted",
                actions=(
                    {
                        "action_id": "physopt.runtime",
                        "params": {},
                        "rationale": "test",
                        "source": "scripted",
                    },
                ),
            ),
            benchmark_id="bench",
            action_registry=build_default_action_registry(),
        )

        self.assertEqual(decision.kind, "action")
        self.assertEqual(action_filter, "physopt.runtime")
        self.assertEqual(trace[0]["compatibility_mode"], "runtime_adapter_action_filter")

    def test_unsupported_planner_fails_before_tool_mutation(self) -> None:
        with self.assertRaisesRegex(ValueError, "supports planner"):
            runtime_planner_for_scenario(
                ScenarioSpec(id="bad", runtime="loop", planner="current-policy")
            )


if __name__ == "__main__":
    unittest.main()
