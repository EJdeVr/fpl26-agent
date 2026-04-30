from __future__ import annotations

import unittest
from pathlib import Path

from fpl26_agent.types import (
    CheckpointIdentity,
    EditRequest,
    EditResponse,
    FeatureRequest,
    FeatureResponse,
    PlacementCandidate,
    SCHEMA_VERSION,
)


JAVA_DTO_ROOT = (
    Path(__file__).resolve().parents[2]
    / "java"
    / "rw_worker"
    / "src"
    / "main"
    / "java"
    / "com"
    / "fpl26"
    / "rw"
    / "dto"
)


class P2DtoMirrorTests(unittest.TestCase):
    def test_python_dto_shells_serialize_stable_minimal_fields(self) -> None:
        checkpoint = CheckpointIdentity(Path("official_output.dcp"), 12, "a" * 64)

        self.assertEqual(
            FeatureRequest("features-1", checkpoint).to_dict(),
            {
                "schema_version": SCHEMA_VERSION,
                "request_id": "features-1",
                "checkpoint": checkpoint.to_dict(),
            },
        )
        self.assertEqual(FeatureResponse("features-1", False, "later").to_dict()["accepted"], False)
        self.assertEqual(EditRequest("edit-1", checkpoint, "noop").to_dict()["action"], "noop")
        self.assertEqual(EditResponse("edit-1", True, ("net_a",)).to_dict()["changed_objects"], ["net_a"])
        self.assertEqual(PlacementCandidate("SLICE_X1Y2", bel="A6LUT", score=0.5).to_dict()["site"], "SLICE_X1Y2")

    def test_java_dto_shells_have_matching_schema_version_and_fields(self) -> None:
        expected = {
            "FeatureRequest.java": [
                "SCHEMA_VERSION = 1",
                "requestId",
                "checkpointPath",
                "checkpointByteCount",
                "checkpointSha256",
            ],
            "FeatureResponse.java": ["SCHEMA_VERSION = 1", "requestId", "accepted", "message"],
            "EditRequest.java": [
                "SCHEMA_VERSION = 1",
                "editId",
                "checkpointPath",
                "checkpointByteCount",
                "checkpointSha256",
                "action",
            ],
            "EditResponse.java": ["SCHEMA_VERSION = 1", "editId", "accepted", "changedObjects", "message"],
            "PlacementCandidate.java": ["SCHEMA_VERSION = 1", "site", "bel", "score", "reason"],
        }

        for filename, needles in expected.items():
            body = (JAVA_DTO_ROOT / filename).read_text(encoding="utf-8")
            for needle in needles:
                self.assertIn(needle, body, filename)


if __name__ == "__main__":
    unittest.main()
