from __future__ import annotations

import unittest
from pathlib import Path

from fpl26_agent.types import (
    CheckpointIdentity,
    EditRequest,
    EditResponse,
    FeatureRequest,
    FeatureResponse,
    FeatureSnapshot,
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
        checkpoint_json = {
            "path": str(Path("official_output.dcp")),
            "byte_count": 12,
            "sha256": "a" * 64,
        }

        self.assertEqual(
            FeatureRequest("features-1", checkpoint).to_dict(),
            {
                "schema_version": SCHEMA_VERSION,
                "request_id": "features-1",
                "checkpoint": checkpoint_json,
            },
        )
        self.assertEqual(
            EditRequest("edit-1", checkpoint, "test_action").to_dict(),
            {
                "schema_version": SCHEMA_VERSION,
                "edit_id": "edit-1",
                "checkpoint": checkpoint_json,
                "action": "test_action",
            },
        )
        feature_response = FeatureResponse(
            checkpoint_path=Path("official_output.dcp"),
            checkpoint_byte_count=12,
            checkpoint_sha256="a" * 64,
            lut_count=1,
            ff_count=2,
            dsp_count=0,
            bram_count=0,
            uram_count=0,
            cell_count=3,
            net_count=4,
            site_inst_count=5,
            clock_net_count=1,
            max_net_fanout=7,
            mean_net_fanout=1.25,
            critical_path_count=1,
            critical_path_source="vivado_contest_paths",
            net_delay_fraction_top20_mean=0.6,
            logic_delay_fraction_top20_mean=0.4,
            shared_net_count_top20=3,
            shared_cell_count_top20=2,
            max_shared_net_path_count=2,
            max_shared_cell_path_count=1,
            max_detour_ratio=1.6,
            mean_detour_ratio_top10=1.3,
            path_spread_tiles_mean=10.0,
            path_spread_tiles_max=20.0,
            critical_region_clb_site_headroom=0.25,
            fanout_hot_net_count=1,
            max_hot_net_fanout=128,
            fanout_cluster_score=0.5,
            fanout_cluster_score_max=0.75,
            congestion_score=0.1,
            clock_region_span_mean=1.0,
            hard_block_crossing_score=0.0,
            block_endpoint_mix={"clb": 1.0},
            route_fragility_score=0.2,
        ).to_dict()
        self.assertEqual(feature_response["checkpoint_byte_count"], 12)
        self.assertEqual(feature_response["max_net_fanout"], 7)
        self.assertEqual(EditResponse("edit-1", True, ("net_a",)).to_dict()["changed_objects"], ["net_a"])
        self.assertEqual(PlacementCandidate("SLICE_X1Y2", bel="A6LUT", score=0.5).to_dict()["site"], "SLICE_X1Y2")

    def test_worker_feature_response_is_support_subset_not_full_snapshot(self) -> None:
        java_body = (JAVA_DTO_ROOT / "FeatureResponse.java").read_text(encoding="utf-8")
        python_fields = set(FeatureResponse.__dataclass_fields__)
        snapshot_fields = set(FeatureSnapshot.__dataclass_fields__)

        self.assertIn("Worker-side feature support response", java_body)
        self.assertIn("not the full policy-facing", java_body)
        self.assertNotIn("benchmark_id", python_fields)
        self.assertNotIn("contest", python_fields)
        self.assertNotIn("hold_margin_min_ns", python_fields)
        self.assertNotIn("pathology_guess", python_fields)
        self.assertIn("benchmark_id", snapshot_fields)
        self.assertIn("contest", snapshot_fields)
        self.assertIn("hold_margin_min_ns", snapshot_fields)
        self.assertIn("pathology_guess", snapshot_fields)

    def test_java_dto_shells_match_nested_checkpoint_contract(self) -> None:
        expected = {
            "FeatureRequest.java": [
                "SCHEMA_VERSION = 1",
                "requestId",
                "Checkpoint checkpoint",
                "String path",
                "long byteCount",
                "String sha256",
            ],
            "FeatureResponse.java": [
                "SCHEMA_VERSION = 1",
                "checkpointPath",
                "checkpointByteCount",
                "checkpointSha256",
                "lutCount",
                "ffCount",
                "maxNetFanout",
                "meanNetFanout",
                "criticalPathCount",
                "criticalPathSource",
                "netDelayFractionTop20Mean",
                "sharedNetCountTop20",
                "maxSharedNetPathCount",
                "criticalRegionClbSiteHeadroom",
                "maxHotNetFanout",
                "fanoutClusterScoreMax",
                "blockEndpointMixClb",
                "routeFragilityScore",
            ],
            "EditRequest.java": [
                "SCHEMA_VERSION = 1",
                "editId",
                "Checkpoint checkpoint",
                "String path",
                "long byteCount",
                "String sha256",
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
