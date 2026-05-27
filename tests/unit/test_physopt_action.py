from __future__ import annotations

import unittest
from pathlib import Path
from types import SimpleNamespace

from fpl26_agent.actions.base import ActionExecutionRequest
from fpl26_agent.actions.physopt import PhysOptAction, build_physopt_action_specs
from fpl26_agent.actions.presets import build_action_presets, preset_by_id
from fpl26_agent.recipes.base import (
    RecipeExecutionResult,
    RecipeMutationStatus,
    RecipeProvenance,
    RecipeScopeKind,
)
from fpl26_agent.types import ActionId


class PhysOptActionTests(unittest.TestCase):
    def test_prepare_normalizes_selected_candidate_group_params_to_action_preset(self) -> None:
        action = _physopt_action()
        params = {"target_path_group_ids": ["pg_1234567890"]}

        prepared = action.prepare(params=params, rationale="smoke", source="scripted")
        repeated = action.prepare(params=params, rationale="smoke", source="scripted")

        self.assertEqual(prepared.action_id, ActionId.PHYSOPT_RUNTIME.value)
        self.assertEqual(prepared.params["physopt_directive"], "routing_opt")
        self.assertEqual(prepared.params["physopt_mode"], "scoped_routing_opt")
        self.assertEqual(prepared.params["target_path_group_ids"], ["pg_1234567890"])
        self.assertEqual(prepared.metadata["planner_params"], params)
        self.assertEqual(prepared.metadata["preset_ref"], ActionId.PHYSOPT_RUNTIME.value)
        self.assertEqual(prepared.metadata["estimated_runtime_sec"], 180)
        self.assertEqual(prepared.attempt_key, repeated.attempt_key)
        self.assertTrue(prepared.attempt_key.startswith("physopt.runtime:sha256:"))

    def test_prepare_rejects_invalid_planner_params_before_recipe(self) -> None:
        action = _physopt_action()

        with self.assertRaisesRegex(ValueError, "not one of"):
            action.prepare(
                params={
                    "physopt_mode": "scoped_placement_routing_opt",
                    "target_path_group_ids": ["pg_1234567890"],
                }
            )

    def test_tool_contract_is_vivado_current_candidate(self) -> None:
        action = _physopt_action()
        contract = action.tool_contract

        self.assertTrue(contract.requires_vivado)
        self.assertFalse(contract.requires_rapidwright)
        self.assertTrue(contract.mutates_vivado)
        self.assertFalse(contract.mutates_rapidwright)
        self.assertEqual(contract.candidate_source, "vivado")
        runtime = contract.to_runtime_contract()
        self.assertTrue(runtime.reads_vivado_clean_best)
        self.assertFalse(runtime.reads_rapidwright_clean_best)
        self.assertTrue(runtime.mutates_vivado)
        self.assertEqual(runtime.candidate_source, "vivado")

    def test_execute_delegates_to_existing_recipe_request_shape(self) -> None:
        recipe = _FakeRecipe(mutated=True)
        action = _physopt_action(recipe=recipe)
        prepared = action.prepare(
            params={"target_path_group_ids": ["pg_1234567890"]},
            rationale="execute",
        )
        request = ActionExecutionRequest(
            context=SimpleNamespace(contest_clock="clk_fpl26contest"),
            prepared=prepared,
            iteration_index=1,
            measurement_before=SimpleNamespace(feature_snapshot=object()),
            candidate_path=Path("scratch_1.dcp"),
            vivado_session=object(),
            rw_worker=object(),
            critical_paths=("path-0",),
            policy_thresholds=object(),
            source_checkpoint_identity={"path": "working_best_0.dcp"},
        )

        result = action.execute(request)

        self.assertTrue(result.mutated)
        self.assertEqual(result.action_id, ActionId.PHYSOPT_RUNTIME.value)
        self.assertEqual(result.candidate_path, Path("scratch_1.dcp"))
        self.assertEqual(result.candidate_source, "vivado")
        self.assertEqual(result.action_params["physopt_directive"], "routing_opt")
        self.assertEqual(result.action_params["physopt_mode"], "scoped_routing_opt")
        self.assertEqual(result.action_params["target_path_group_ids"], ["pg_1234567890"])
        self.assertEqual(result.provenance.recipe_name, "fake_physopt")
        self.assertEqual(result.evidence["mutation_status"], "MUTATED_SCRATCH")
        self.assertEqual(len(recipe.requests), 1)
        recipe_request = recipe.requests[0]
        self.assertEqual(recipe_request.catalog_entry.params["physopt_mode"], "scoped_routing_opt")
        self.assertFalse(recipe_request.open_checkpoint_before_execution)
        self.assertEqual(recipe_request.critical_paths, ("path-0",))
        self.assertEqual(recipe_request.source_checkpoint_identity, {"path": "working_best_0.dcp"})

    def test_execute_returns_failed_action_result_from_recipe_failure(self) -> None:
        recipe = _FakeRecipe(mutated=False)
        action = _physopt_action(recipe=recipe)
        prepared = action.prepare(params={"target_path_group_ids": ["pg_1234567890"]})

        result = action.execute(
            ActionExecutionRequest(
                context=SimpleNamespace(contest_clock="clk_fpl26contest"),
                prepared=prepared,
                iteration_index=1,
                measurement_before=SimpleNamespace(feature_snapshot=object()),
                candidate_path=Path("scratch_1.dcp"),
                vivado_session=object(),
            )
        )

        self.assertFalse(result.mutated)
        self.assertEqual(result.failure_reason, "fake_physopt_failed")
        self.assertEqual(result.evidence["mutation_status"], "FAILED")


class _FakeRecipe:
    def __init__(self, *, mutated: bool) -> None:
        self.mutated = mutated
        self.requests = []

    def execute(self, request):
        self.requests.append(request)
        status = (
            RecipeMutationStatus.MUTATED_SCRATCH
            if self.mutated
            else RecipeMutationStatus.FAILED
        )
        failure_reason = None if self.mutated else "fake_physopt_failed"
        provenance = RecipeProvenance(
            candidate_id=request.candidate_id,
            iteration=request.iteration,
            action_id=request.action_id,
            preset_ref=request.catalog_entry.preset_ref,
            action_params=dict(request.action_params),
            scratch_checkpoint_path=request.scratch_checkpoint_path,
            mutation_status=status,
            recipe_name="fake_physopt",
            recipe_version="unit",
            scope_kind=RecipeScopeKind.PHYSOPT_DESIGN,
            scope_data={"unit": True},
            failure_reason_code=failure_reason,
        )
        if self.mutated:
            return RecipeExecutionResult.mutated_scratch(
                scratch_checkpoint_path=request.scratch_checkpoint_path,
                action_params=request.action_params,
                provenance=provenance,
            )
        return RecipeExecutionResult.failed(
            scratch_checkpoint_path=request.scratch_checkpoint_path,
            action_params=request.action_params,
            provenance=provenance,
            failure_reason_code="fake_physopt_failed",
        )


def _physopt_action(*, recipe=None) -> PhysOptAction:
    preset = preset_by_id(build_action_presets(), ActionId.PHYSOPT_RUNTIME.value)
    spec = build_physopt_action_specs({preset.action_id: preset})[0]
    return PhysOptAction(
        spec=spec,
        action_preset=preset,
        recipe=recipe,
    )


if __name__ == "__main__":
    unittest.main()
