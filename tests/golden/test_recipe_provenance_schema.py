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

    def test_reroute_hot_branch_provenance_validates_against_schema(self) -> None:
        validator = _validator()

        validator.validate(_reroute_provenance("reroute.hot_branch").to_dict())

    def test_reroute_shared_subpath_provenance_validates_against_schema(self) -> None:
        validator = _validator()

        validator.validate(_reroute_provenance("reroute.shared_subpath").to_dict())

    def test_failed_reroute_provenance_allows_empty_source_evidence(self) -> None:
        validator = _validator()

        validator.validate(_failed_reroute_provenance().to_dict())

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

    def test_reroute_provenance_rejects_empty_scope_data(self) -> None:
        validator = _validator()
        invalid = _reroute_provenance("reroute.hot_branch").to_dict()
        invalid["scope_data"] = {}

        self.assertTrue(list(validator.iter_errors(invalid)))

    def test_reroute_provenance_rejects_empty_net_and_pin_scope(self) -> None:
        validator = _validator()
        invalid = _reroute_provenance("reroute.hot_branch").to_dict()
        invalid["scope_data"]["net_names"] = []
        invalid["scope_data"]["pin_names"] = []

        self.assertTrue(list(validator.iter_errors(invalid)))

    def test_reroute_provenance_requires_source_path_indexes(self) -> None:
        validator = _validator()
        invalid = _reroute_provenance("reroute.hot_branch").to_dict()
        del invalid["scope_data"]["source_path_indexes"]

        self.assertTrue(list(validator.iter_errors(invalid)))

    def test_mutated_reroute_provenance_rejects_empty_source_path_indexes(self) -> None:
        validator = _validator()
        invalid = _reroute_provenance("reroute.hot_branch").to_dict()
        invalid["scope_data"]["source_path_indexes"] = []

        self.assertTrue(list(validator.iter_errors(invalid)))

    def test_reroute_provenance_requires_reason_tags(self) -> None:
        validator = _validator()
        invalid = _reroute_provenance("reroute.hot_branch").to_dict()
        del invalid["scope_data"]["reason_tags"]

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


def _reroute_provenance(action_id: str) -> RecipeProvenance:
    return RecipeProvenance(
        candidate_id=f"0002_{action_id.replace('.', '-')}",
        iteration=2,
        action_id=action_id,
        preset_ref=action_id,
        action_params={
            "max_nets": 8,
            "max_pins": 8,
            "route_mode": "targeted",
            "route_directive": "Default",
            "timeout_sec": 240,
        },
        scratch_checkpoint_path=Path("scratch_2.dcp"),
        mutation_status=RecipeMutationStatus.MUTATED_SCRATCH,
        recipe_name="selective_reroute",
        recipe_version="p5-seam3",
        scope_kind=RecipeScopeKind.SELECTIVE_REROUTE,
        scope_data={
            "recipe": "selective_reroute",
            "recipe_version": "p5-seam3",
            "preset_ref": action_id,
            "route_mode": "targeted",
            "route_directive": "Default",
            "timeout_sec": 240,
            "max_nets": 8,
            "max_pins": 8,
            "max_subpaths": 4 if action_id == "reroute.shared_subpath" else None,
            "net_names": ["top/net_a", "top/net_b"],
            "pin_names": [],
            "source_path_indexes": [1, 2],
            "branch_indexes": {"1": [0], "2": [1]},
            "reason_tags": ["targeted_net_scope"],
            "route_steps": ["unroute_selected_scope", "route_selected_scope"],
        },
    )


def _failed_reroute_provenance() -> RecipeProvenance:
    action_id = "reroute.hot_branch"
    return RecipeProvenance(
        candidate_id="0003_reroute-hot-branch",
        iteration=3,
        action_id=action_id,
        preset_ref=action_id,
        action_params={
            "max_nets": 8,
            "max_pins": 8,
            "route_mode": "targeted",
            "route_directive": "Default",
            "timeout_sec": 240,
        },
        scratch_checkpoint_path=Path("scratch_3.dcp"),
        mutation_status=RecipeMutationStatus.FAILED,
        recipe_name="selective_reroute",
        recipe_version="p5-seam4",
        scope_kind=RecipeScopeKind.SELECTIVE_REROUTE,
        scope_data={
            "recipe": "selective_reroute",
            "recipe_version": "p5-seam4",
            "preset_ref": action_id,
            "route_mode": "targeted",
            "route_directive": "Default",
            "timeout_sec": 240,
            "max_nets": 8,
            "max_pins": 8,
            "max_subpaths": None,
            "net_names": [],
            "pin_names": [],
            "source_path_indexes": [],
            "branch_indexes": {},
            "reason_tags": ["empty_reroute_scope"],
            "route_steps": [],
        },
        failure_reason_code="empty_reroute_scope",
    )


if __name__ == "__main__":
    unittest.main()
