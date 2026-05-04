from __future__ import annotations

import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from fpl26_agent.config import repo_root
from fpl26_agent.recipes.base import (
    RecipeMutationStatus,
    RecipeProvenance,
    RecipeScopeKind,
)
from fpl26_agent.utils.json_io import read_json


class RecipeProvenanceSchemaTests(unittest.TestCase):
    def test_physopt_provenance_validates_against_schema(self) -> None:
        validator = _validator()

        validator.validate(_physopt_provenance().to_dict())

    def test_failed_provenance_requires_failure_reason(self) -> None:
        validator = _validator()
        invalid = _physopt_provenance().to_dict()
        invalid["mutation_status"] = "FAILED"
        invalid["failure_reason_code"] = None

        self.assertTrue(list(validator.iter_errors(invalid)))

    def test_non_physical_equivalence_mode_is_rejected(self) -> None:
        validator = _validator()
        invalid = _physopt_provenance().to_dict()
        invalid["equivalence_mode"] = "RECIPE_CERTIFICATE"

        self.assertTrue(list(validator.iter_errors(invalid)))


def _validator() -> Draft202012Validator:
    return Draft202012Validator(
        read_json(repo_root() / "schemas" / "recipe_provenance.schema.json")
    )


def _physopt_provenance() -> RecipeProvenance:
    return RecipeProvenance(
        candidate_id="0001_physopt-runtime",
        iteration=1,
        action_id="physopt.runtime",
        preset_ref="physopt.runtime",
        action_params={"directive": "RuntimeOptimized", "timeout_sec": 180},
        scratch_checkpoint_path=Path("scratch_1.dcp"),
        mutation_status=RecipeMutationStatus.MUTATED_SCRATCH,
        recipe_name="physopt_portfolio",
        recipe_version="p5-seam2",
        scope_kind=RecipeScopeKind.PHYSOPT_DESIGN,
        scope_data={
            "preset_ref": "physopt.runtime",
            "directive": "RuntimeOptimized",
            "options": ["-directive", "RuntimeOptimized"],
            "timeout_sec": 180,
        },
    )


if __name__ == "__main__":
    unittest.main()
