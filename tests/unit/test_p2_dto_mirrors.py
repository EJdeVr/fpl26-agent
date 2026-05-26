from __future__ import annotations

import unittest
from pathlib import Path

from fpl26_agent.types import (
    CheckpointIdentity,
    EditRequest,
    EditResponse,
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
JAVA_SERVER = (
    Path(__file__).resolve().parents[2]
    / "java"
    / "rw_worker"
    / "src"
    / "main"
    / "java"
    / "com"
    / "fpl26"
    / "rw"
    / "RwWorkerServer.java"
)


class P2DtoMirrorTests(unittest.TestCase):
    def test_current_python_dto_shells_serialize_stable_minimal_fields(self) -> None:
        checkpoint = CheckpointIdentity(Path("official_output.dcp"), 12, "a" * 64)
        checkpoint_json = {
            "path": str(Path("official_output.dcp")),
            "byte_count": 12,
            "sha256": "a" * 64,
        }

        self.assertEqual(
            EditRequest("edit-1", checkpoint, "test_action").to_dict(),
            {
                "schema_version": SCHEMA_VERSION,
                "edit_id": "edit-1",
                "checkpoint": checkpoint_json,
                "action": "test_action",
            },
        )
        self.assertEqual(
            EditResponse("edit-1", True, ("net_a",)).to_dict()["changed_objects"],
            ["net_a"],
        )
        self.assertEqual(
            PlacementCandidate("SLICE_X1Y2", bel="A6LUT", score=0.5).to_dict()["site"],
            "SLICE_X1Y2",
        )

    def test_legacy_feature_rpc_dto_is_not_advertised(self) -> None:
        self.assertFalse((JAVA_DTO_ROOT / "FeatureResponse.java").exists())
        server_source = JAVA_SERVER.read_text(encoding="utf-8")
        self.assertNotIn("get_feature_snapshot", server_source)
        self.assertNotIn("FeatureResponse", server_source)

    def test_java_dto_shells_match_current_nested_checkpoint_contract(self) -> None:
        expected = {
            "EditRequest.java": [
                "SCHEMA_VERSION = 1",
                "editId",
                "Checkpoint checkpoint",
                "String path",
                "long byteCount",
                "String sha256",
                "action",
            ],
            "EditResponse.java": [
                "SCHEMA_VERSION = 1",
                "editId",
                "accepted",
                "changedObjects",
                "message",
            ],
            "PlacementCandidate.java": [
                "SCHEMA_VERSION = 1",
                "site",
                "bel",
                "score",
                "reason",
            ],
        }

        for filename, needles in expected.items():
            body = (JAVA_DTO_ROOT / filename).read_text(encoding="utf-8")
            for needle in needles:
                self.assertIn(needle, body, filename)


if __name__ == "__main__":
    unittest.main()
