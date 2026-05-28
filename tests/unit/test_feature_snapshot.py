from __future__ import annotations

import copy
import unittest

from tests.evidence_fixtures import (
    FLAG_NAMES,
    evidence_feature_snapshot_dict,
    evidence_feature_snapshot_object,
)


class FeatureSnapshotTests(unittest.TestCase):
    def test_snapshot_serializes_evidence_first_contract(self) -> None:
        snapshot = evidence_feature_snapshot_object()
        serialized = snapshot.to_dict()

        self.assertEqual(serialized["schema_version"], "llm_physopt_feature_snapshot_v2")
        self.assertEqual(serialized["benchmark_id"], "fixture")
        self.assertEqual(
            serialized["global_context"]["schema_version"],
            "llm_physopt_global_context_v2",
        )
        candidate_snapshot = serialized["candidate_path_group_snapshot"]
        self.assertEqual(
            candidate_snapshot["schema_version"],
            "llm_physopt_candidate_path_group_snapshot_v3",
        )
        group = candidate_snapshot["candidate_path_groups"][0]
        self.assertEqual(group["generated_vivado_path_group_name"], group["candidate_group_id"])
        self.assertEqual(set(group["derived_evidence_flags"]), set(FLAG_NAMES))
        self.assertTrue(all(isinstance(value, bool) for value in group["derived_evidence_flags"].values()))

    def test_to_dict_returns_a_deep_copy(self) -> None:
        snapshot = evidence_feature_snapshot_object()
        first = snapshot.to_dict()
        first["global_context"]["analysis_scope"]["target_clock"] = "mutated"
        first["candidate_path_group_snapshot"]["candidate_path_groups"][0]["current_rank"] = 99

        second = snapshot.to_dict()

        self.assertEqual(second["global_context"]["analysis_scope"]["target_clock"], "clk_fpl26contest")
        self.assertEqual(second["candidate_path_group_snapshot"]["candidate_path_groups"][0]["current_rank"], 1)

    def test_snapshot_does_not_expose_legacy_flat_fields(self) -> None:
        serialized = evidence_feature_snapshot_dict()
        forbidden = {
            "congestion_score",
            "route_fragility_score",
            "pathology_guess",
            "pathology_confidence",
            "net_delay_fraction_top20_mean",
            "logic_delay_fraction_top20_mean",
        }

        def walk(value: object) -> set[str]:
            if isinstance(value, dict):
                keys = set(value)
                for item in value.values():
                    keys.update(walk(item))
                return keys
            if isinstance(value, list):
                keys: set[str] = set()
                for item in value:
                    keys.update(walk(item))
                return keys
            return set()

        self.assertTrue(forbidden.isdisjoint(walk(copy.deepcopy(serialized))))


if __name__ == "__main__":
    unittest.main()
