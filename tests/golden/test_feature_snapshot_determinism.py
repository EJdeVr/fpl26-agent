from __future__ import annotations

import json
import unittest

from tests.evidence_fixtures import evidence_feature_snapshot_object


class FeatureSnapshotDeterminismGoldenTests(unittest.TestCase):
    def test_evidence_snapshot_serializes_repeatably(self) -> None:
        snapshot = evidence_feature_snapshot_object()

        first = json.dumps(snapshot.to_dict(), sort_keys=True, separators=(",", ":"), allow_nan=False)
        second = json.dumps(snapshot.to_dict(), sort_keys=True, separators=(",", ":"), allow_nan=False)

        self.assertEqual(first, second)
        self.assertIn('"candidate_path_group_snapshot"', first)
        self.assertIn('"global_context"', first)

    def test_to_dict_repeatably_preserves_candidate_group_ids(self) -> None:
        snapshot = evidence_feature_snapshot_object()

        first = snapshot.to_dict()
        second = snapshot.to_dict()

        first_group = first["candidate_path_group_snapshot"]["candidate_path_groups"][0]
        second_group = second["candidate_path_group_snapshot"]["candidate_path_groups"][0]
        self.assertEqual(first_group["candidate_group_id"], second_group["candidate_group_id"])
        self.assertEqual(first_group["generated_vivado_path_group_name"], first_group["candidate_group_id"])


if __name__ == "__main__":
    unittest.main()
