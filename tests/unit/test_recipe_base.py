from __future__ import annotations

import unittest
from pathlib import Path

from fpl26_agent.recipes.base import (
    PHYSICAL_ONLY_RECIPE_EQUIVALENCE,
    RecipeExecutionResult,
    RecipeMutationStatus,
    RecipeProvenance,
    RecipeScopeKind,
    stable_scope_digest,
)
from fpl26_agent.types import EquivalenceMode


class RecipeBaseTests(unittest.TestCase):
    def test_provenance_serializes_physical_only_scope_evidence(self) -> None:
        provenance = RecipeProvenance(
            candidate_id="cand-001",
            iteration=1,
            action_id="physopt.runtime",
            preset_ref="physopt.runtime",
            action_params={
                "physopt_mode": "scoped_routing_opt",
                "path_group": "clk_fpl26contest",
            },
            scratch_checkpoint_path=Path("scratch_1.dcp"),
            mutation_status=RecipeMutationStatus.MUTATED_SCRATCH,
            recipe_name="physopt_portfolio",
            recipe_version="unit",
            scope_kind=RecipeScopeKind.PHYSOPT_DESIGN,
            scope_data={
                "physopt_mode": "scoped_routing_opt",
                "path_group": "clk_fpl26contest",
                "options": ("-routing_opt", "-path_groups", "clk_fpl26contest"),
                "source_checkpoint_identity": None,
            },
        )

        data = provenance.to_dict()

        self.assertEqual(data["schema_version"], 1)
        self.assertEqual(data["equivalence_mode"], EquivalenceMode.RECIPE_CERTIFICATE.value)
        self.assertEqual(data["mutation_status"], RecipeMutationStatus.MUTATED_SCRATCH.value)
        self.assertEqual(data["scope_kind"], RecipeScopeKind.PHYSOPT_DESIGN.value)
        self.assertEqual(
            data["scope_data"]["options"],
            ["-routing_opt", "-path_groups", "clk_fpl26contest"],
        )
        self.assertTrue(str(data["scope_digest"]).startswith("recipe-scope-sha256:"))

    def test_scope_digest_is_stable_for_reordered_mapping_keys(self) -> None:
        first = stable_scope_digest(
            scope_kind=RecipeScopeKind.SELECTIVE_REROUTE,
            scope_data={"nets": ["n1", "n2"], "pins": ["p1"]},
        )
        second = stable_scope_digest(
            scope_kind=RecipeScopeKind.SELECTIVE_REROUTE,
            scope_data={"pins": ["p1"], "nets": ["n1", "n2"]},
        )

        self.assertEqual(first, second)

    def test_physical_only_provenance_rejects_non_certificate_equivalence_mode(self) -> None:
        with self.assertRaisesRegex(ValueError, "RECIPE_CERTIFICATE"):
            RecipeProvenance(
                candidate_id="cand-001",
                iteration=1,
                action_id="replicate.clustered.small",
                preset_ref=None,
                action_params={},
                scratch_checkpoint_path=Path("scratch_1.dcp"),
                mutation_status=RecipeMutationStatus.MUTATED_SCRATCH,
                recipe_name="bad_recipe",
                equivalence_mode=EquivalenceMode.EXACT_LOGICAL_HASH,
            )

    def test_result_helpers_require_matching_mutation_status(self) -> None:
        provenance = RecipeProvenance(
            candidate_id="cand-002",
            iteration=2,
            action_id="reroute.hot_branch",
            preset_ref="reroute.hot_branch",
            action_params={"max_nets": 8},
            scratch_checkpoint_path=Path("scratch_2.dcp"),
            mutation_status=RecipeMutationStatus.MUTATED_SCRATCH,
            recipe_name="selective_reroute",
        )

        result = RecipeExecutionResult.mutated_scratch(
            scratch_checkpoint_path=Path("scratch_2.dcp"),
            action_params={"max_nets": 8},
            provenance=provenance,
        )

        self.assertTrue(result.mutated)
        self.assertIsNone(result.failure_reason_code)
        self.assertEqual(result.equivalence_mode, PHYSICAL_ONLY_RECIPE_EQUIVALENCE)

    def test_failed_result_requires_failure_reason_in_provenance(self) -> None:
        provenance = RecipeProvenance(
            candidate_id="cand-003",
            iteration=3,
            action_id="reroute.hot_branch",
            preset_ref="reroute.hot_branch",
            action_params={"max_nets": 8},
            scratch_checkpoint_path=Path("scratch_3.dcp"),
            mutation_status=RecipeMutationStatus.FAILED,
            recipe_name="selective_reroute",
            failure_reason_code="empty_scope",
        )

        result = RecipeExecutionResult.failed(
            scratch_checkpoint_path=Path("scratch_3.dcp"),
            action_params={"max_nets": 8},
            provenance=provenance,
            failure_reason_code="empty_scope",
        )

        self.assertFalse(result.mutated)
        self.assertEqual(result.failure_reason_code, "empty_scope")


if __name__ == "__main__":
    unittest.main()
