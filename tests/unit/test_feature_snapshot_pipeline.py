from __future__ import annotations

import unittest

from fpl26_agent.features.extraction import (
    EvidenceFeatureSnapshot,
    FeatureEvidenceExtractionError,
    _validate_evidence_bundle,
)

from tests.evidence_fixtures import (
    candidate_group,
    candidate_path_group_snapshot,
    evidence_feature_snapshot_object,
    global_context,
)


class FeatureSnapshotPipelineTests(unittest.TestCase):
    def test_evidence_snapshot_preserves_global_and_candidate_objects(self) -> None:
        snapshot = evidence_feature_snapshot_object()

        payload = snapshot.to_dict()

        self.assertEqual(payload["global_context"]["analysis_scope"]["target_clock"], "clk_fpl26contest")
        self.assertEqual(
            payload["candidate_path_group_snapshot"]["target_clock"],
            "clk_fpl26contest",
        )
        self.assertIn(
            "candidate_path_groups",
            payload["candidate_path_group_snapshot"],
        )

    def test_bundle_validation_rejects_missing_current_group(self) -> None:
        group = candidate_group()
        candidate_snapshot = candidate_path_group_snapshot(
            current_most_critical_group_id="pg_0000000000",
            candidate_path_groups=[group],
        )

        with self.assertRaisesRegex(
            FeatureEvidenceExtractionError,
            "current_most_critical_group_id",
        ):
            _validate_evidence_bundle(global_context(), candidate_snapshot)

    def test_bundle_validation_rejects_non_boolean_derived_flags(self) -> None:
        group = candidate_group()
        group["derived_evidence_flags"]["route_dominated_by_delay_split"] = "yes"
        candidate_snapshot = candidate_path_group_snapshot(
            current_most_critical_group_id=group["candidate_group_id"],
            candidate_path_groups=[group],
            cross_group_context={
                "reference_group_id": group["candidate_group_id"],
                "definition": "unit fixture",
                "relationships": [],
            },
        )

        with self.assertRaisesRegex(
            FeatureEvidenceExtractionError,
            "route_dominated_by_delay_split",
        ):
            _validate_evidence_bundle(global_context(), candidate_snapshot)

    def test_evidence_snapshot_to_dict_is_json_shape_not_flat_vector(self) -> None:
        snapshot = EvidenceFeatureSnapshot(
            benchmark_id="unit",
            global_context=global_context(),
            candidate_path_group_snapshot=candidate_path_group_snapshot(),
        )

        payload = snapshot.to_dict()

        self.assertEqual(set(payload), {"schema_version", "benchmark_id", "global_context", "candidate_path_group_snapshot"})
        self.assertNotIn("contest", payload)
        self.assertNotIn("pathology_guess", payload)


if __name__ == "__main__":
    unittest.main()
