from __future__ import annotations

import unittest

from fpl26_agent.actions import ActionRegistry, ActionSpec, ActionToolContract
from fpl26_agent.actions.registry import build_default_action_registry
from fpl26_agent.planning import PlanningRequest
from fpl26_agent.types import ActionId, EquivalenceMode


class ActionRegistryTests(unittest.TestCase):
    def test_default_registry_exposes_first_class_physopt_specs(self) -> None:
        registry = build_default_action_registry()

        runtime = registry.get_spec(ActionId.PHYSOPT_RUNTIME.value)
        explore = registry.get_spec(ActionId.PHYSOPT_EXPLORE.value)
        hold_fix = registry.get_spec(ActionId.PHYSOPT_HOLD_FIX.value)

        self.assertEqual(runtime.action_id, "physopt.runtime")
        self.assertEqual(explore.action_id, "physopt.explore")
        self.assertEqual(hold_fix.action_id, "physopt.hold_fix")
        self.assertTrue(runtime.tool_contract.requires_vivado)
        self.assertFalse(runtime.tool_contract.requires_rapidwright)
        self.assertEqual(runtime.tool_contract.candidate_source, "vivado")
        self.assertEqual(runtime.equivalence_mode_value, EquivalenceMode.RECIPE_CERTIFICATE.value)
        self.assertEqual(runtime.estimated_runtime_sec, 180)

    def test_default_registry_returns_executable_physopt_actions(self) -> None:
        registry = build_default_action_registry()

        action = registry.get_action(ActionId.PHYSOPT_RUNTIME.value)
        prepared = action.prepare(
            params={"target_path_group_ids": ["pg_1234567890"]},
            rationale="registry smoke",
        )

        self.assertEqual(action.spec.action_id, ActionId.PHYSOPT_RUNTIME.value)
        self.assertEqual(prepared.params["physopt_directive"], "routing_opt")
        self.assertEqual(prepared.params["physopt_mode"], "scoped_routing_opt")
        self.assertTrue(action.tool_contract.mutates_vivado)

    def test_default_registry_is_executable_only_for_planners(self) -> None:
        registry = build_default_action_registry()

        self.assertIsNone(registry.maybe_get(ActionId.MOVE_DETOUR_GUIDED.value))

    def test_metadata_only_actions_are_available_only_when_requested(self) -> None:
        registry = build_default_action_registry(include_metadata_only=True)

        self.assertFalse(registry.get_spec(ActionId.MOVE_DETOUR_GUIDED.value).executable)
        with self.assertRaisesRegex(KeyError, "metadata-only or unsupported"):
            registry.get_action(ActionId.MOVE_DETOUR_GUIDED.value)

    def test_specs_are_phase_free(self) -> None:
        registry = build_default_action_registry()
        forbidden = {
            "phase",
            "implementation_status",
            "scaffold",
        }

        for spec in registry.all_specs():
            payload = spec.to_dict()
            self.assertFalse(forbidden & set(payload), spec.action_id)
            self.assertNotIn("P4", repr(payload))
            self.assertNotIn("P5", repr(payload))
            self.assertNotIn("P6", repr(payload))
            self.assertNotIn("P7", repr(payload))

    def test_physopt_params_validation_accepts_smoke_shapes(self) -> None:
        registry = build_default_action_registry()

        registry.validate_params(
            ActionId.PHYSOPT_RUNTIME.value,
            {
                "physopt_mode": "scoped_routing_opt",
                "target_path_group_ids": ["pg_1234567890"],
            },
        )
        registry.validate_params(
            ActionId.PHYSOPT_RUNTIME.value,
            {
                "physopt_mode": "scoped_routing_opt",
                "target_path_group_ids": ["PG_AUTO_0"],
            },
        )
        registry.validate_params(ActionId.PHYSOPT_HOLD_FIX.value, {})
        registry.validate_params(
            ActionId.PHYSOPT_HOLD_FIX.value,
            {
                "physopt_directive": "hold_fix",
                "vivado_path_groups": ["pg_a", "pg_b"],
            },
        )

    def test_physopt_params_validation_rejects_unknown_or_wrong_shapes(self) -> None:
        registry = build_default_action_registry()

        with self.assertRaisesRegex(ValueError, "Additional properties"):
            registry.validate_params(ActionId.PHYSOPT_RUNTIME.value, {"unknown": True})

        with self.assertRaisesRegex(ValueError, "not one of"):
            registry.validate_params(
                ActionId.PHYSOPT_RUNTIME.value,
                {"physopt_mode": "scoped_placement_routing_opt"},
            )

    def test_unknown_action_fails_cleanly(self) -> None:
        registry = build_default_action_registry()

        with self.assertRaisesRegex(ValueError, "Unknown action_id"):
            registry.validate_action_id("missing.action")
        with self.assertRaises(KeyError):
            registry.get("missing.action")

    def test_planning_request_can_carry_compact_registry_specs(self) -> None:
        registry = build_default_action_registry()
        request = PlanningRequest(
            iteration_index=0,
            scenario_id="physopt_runtime_smoke",
            action_specs=registry.compact_specs(),
        )

        payload = request.to_json_dict()

        self.assertEqual(len(payload["action_specs"]), 10)
        self.assertEqual(payload["action_specs"][0]["action_id"], ActionId.PHYSOPT_RUNTIME.value)

    def test_registry_rejects_duplicate_specs(self) -> None:
        spec = ActionSpec(
            action_id="custom.action",
            name="Custom Action",
            description="Unit-test action.",
            params_schema={"type": "object"},
            tool_contract=ActionToolContract(
                requires_vivado=False,
                requires_rapidwright=False,
                mutates_vivado=False,
                mutates_rapidwright=False,
                candidate_source="none",
            ),
            equivalence_mode=EquivalenceMode.NOT_RUN,
        )

        with self.assertRaisesRegex(ValueError, "Duplicate action spec"):
            ActionRegistry([spec, spec])


if __name__ == "__main__":
    unittest.main()
