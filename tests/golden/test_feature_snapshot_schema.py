from __future__ import annotations

import copy
import unittest

from jsonschema import Draft202012Validator

from fpl26_agent.config import repo_root
from fpl26_agent.utils.json_io import read_json

from tests.evidence_fixtures import (
    candidate_path_group_snapshot,
    evidence_feature_snapshot_dict,
    global_context,
    selector_payload,
)


class FeatureSnapshotSchemaTests(unittest.TestCase):
    def test_global_context_validates_against_evidence_schema(self) -> None:
        schema = read_json(repo_root() / "schemas" / "global_context.schema.json")
        Draft202012Validator(schema).validate(global_context())

    def test_candidate_path_group_snapshot_validates_against_evidence_schema(self) -> None:
        schema = read_json(repo_root() / "schemas" / "candidate_path_group_snapshot.schema.json")
        Draft202012Validator(schema).validate(candidate_path_group_snapshot())

    def test_candidate_path_selector_validates_against_evidence_schema(self) -> None:
        schema = read_json(repo_root() / "schemas" / "candidate_path_selector.schema.json")
        Draft202012Validator(schema).validate(selector_payload())

    def test_schema_rejects_route_delay_percent_alias(self) -> None:
        schema = read_json(repo_root() / "schemas" / "global_context.schema.json")
        invalid = global_context()
        invalid["critical_sample_distribution"]["route_delay_percent"] = {
            "median": 82.0,
        }

        errors = list(Draft202012Validator(schema).iter_errors(invalid))

        self.assertTrue(any("route_delay_percent" in repr(error.schema) for error in errors))

    def test_candidate_snapshot_schema_rejects_non_boolean_flag(self) -> None:
        schema = read_json(repo_root() / "schemas" / "candidate_path_group_snapshot.schema.json")
        invalid = candidate_path_group_snapshot()
        invalid["candidate_path_groups"][0]["derived_evidence_flags"][
            "route_dominated_by_delay_split"
        ] = "true"

        errors = list(Draft202012Validator(schema).iter_errors(invalid))

        self.assertTrue(any("route_dominated_by_delay_split" in ".".join(map(str, error.path)) for error in errors))

    def test_evidence_wrapper_contains_no_legacy_flat_primary_fields(self) -> None:
        snapshot = evidence_feature_snapshot_dict()
        forbidden = {
            "congestion_score",
            "route_fragility_score",
            "pathology_guess",
            "pathology_confidence",
            "net_delay_fraction_top20_mean",
            "logic_delay_fraction_top20_mean",
        }

        self.assertTrue(forbidden.isdisjoint(_all_keys(copy.deepcopy(snapshot))))


def _all_keys(value: object) -> set[str]:
    if isinstance(value, dict):
        result = set(value)
        for item in value.values():
            result.update(_all_keys(item))
        return result
    if isinstance(value, list):
        result: set[str] = set()
        for item in value:
            result.update(_all_keys(item))
        return result
    return set()


if __name__ == "__main__":
    unittest.main()
