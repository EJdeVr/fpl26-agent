from __future__ import annotations

import json
import os
import unittest
from pathlib import Path
from unittest import mock

from fpl26_agent.config import FeatureExtractionConfig
from fpl26_agent.sessions.rw_worker_client import (
    PROTOCOL_VERSION,
    RwWorkerClient,
    RwWorkerClientError,
    build_classpath_arg,
    normalize_worker_path,
    parse_worker_response,
    validate_feature_response,
)
from fpl26_agent.types import CheckpointIdentity


class RwWorkerClientUnitTests(unittest.TestCase):
    def test_command_builds_local_java_invocation(self) -> None:
        client = RwWorkerClient(
            java_executable="java",
            classpath="build/classes",
            jvm_args=["-Duser.home=C:/tmp/rw"],
            main_class="com.example.Main",
            project_root=Path("C:/repo"),
        )

        with mock.patch(
            "fpl26_agent.sessions.rw_worker_client.resolve_executable",
            return_value="resolved-java",
        ):
            command = client.command()

        self.assertEqual(command[0], "resolved-java")
        self.assertIn("-Duser.home=C:/tmp/rw", command)
        self.assertEqual(command[-1], "com.example.Main")
        self.assertIn("build", command[command.index("-cp") + 1])

    def test_classpath_joins_multiple_entries_with_platform_separator(self) -> None:
        classpath = build_classpath_arg(
            ["one", "two"],
            project_root=Path("C:/repo"),
        )

        self.assertIn(os.pathsep, classpath)
        self.assertIn("one", classpath)
        self.assertIn("two", classpath)

    def test_parse_worker_response_accepts_protocol_shape(self) -> None:
        response = parse_worker_response(
            json.dumps(
                {
                    "schema_version": PROTOCOL_VERSION,
                    "id": "abc",
                    "ok": True,
                    "result": {"status": "ok"},
                }
            )
        )

        self.assertEqual(response["id"], "abc")

    def test_parse_worker_response_rejects_malformed_json(self) -> None:
        with self.assertRaisesRegex(RwWorkerClientError, "Malformed"):
            parse_worker_response("not-json")

    def test_parse_worker_response_rejects_schema_mismatch(self) -> None:
        with self.assertRaisesRegex(RwWorkerClientError, "schema_version"):
            parse_worker_response(json.dumps({"schema_version": 99, "id": "abc", "ok": True}))

    def test_checkpoint_methods_send_normalized_paths(self) -> None:
        client = RwWorkerClient()
        with mock.patch.object(client, "_request") as request:
            client.read_checkpoint("input.dcp")
            client.write_checkpoint("out.dcp")
            client.reload_from("input.dcp")
            client.clone_to_scratch("input.dcp", "scratch.dcp")

        methods = [call.args[0] for call in request.call_args_list]
        self.assertEqual(methods, ["load_current", "write_current", "reload_from", "clone_to_scratch"])
        first_params = request.call_args_list[0].kwargs["params"]
        self.assertTrue(first_params["dcp_path"].endswith("input.dcp"))

    def test_feature_snapshot_request_sends_config_backed_extractor_thresholds(self) -> None:
        client = RwWorkerClient()
        checkpoint = CheckpointIdentity(Path("official_output.dcp"), 12, "a" * 64)
        feature_extraction = FeatureExtractionConfig(
            critical_path_count=20,
            detour_top_n=10,
            high_fanout_min=100,
        )
        with mock.patch.object(client, "_request") as request:
            request.return_value = type("Response", (), {"result": complete_feature_response()})()
            client.get_feature_snapshot(checkpoint, feature_extraction)

        params = request.call_args.kwargs["params"]
        self.assertEqual(params["feature_extraction"]["high_fanout_min"], 100)
        self.assertEqual(params["feature_extraction"]["critical_path_count"], 20)

    def test_normalize_worker_path_returns_absolute_posix_string(self) -> None:
        normalized = normalize_worker_path("input.dcp")

        self.assertIn("/", normalized)
        self.assertTrue(normalized.endswith("input.dcp"))

    def test_incomplete_feature_response_is_rejected(self) -> None:
        checkpoint = CheckpointIdentity(Path("official_output.dcp"), 12, "a" * 64)

        with self.assertRaisesRegex(RwWorkerClientError, "lut_count"):
            validate_feature_response(
                {
                    "schema_version": PROTOCOL_VERSION,
                    "checkpoint_path": str(Path("official_output.dcp")),
                    "checkpoint_byte_count": 12,
                    "checkpoint_sha256": "a" * 64,
                },
                checkpoint,
            )

    def test_malformed_feature_support_response_is_rejected(self) -> None:
        checkpoint = CheckpointIdentity(Path("official_output.dcp"), 12, "a" * 64)
        response = complete_feature_response()
        response["block_endpoint_mix"] = {"lut": -1.0}

        with self.assertRaisesRegex(RwWorkerClientError, "block_endpoint_mix values"):
            validate_feature_response(response, checkpoint)


def complete_feature_response():
    return {
        "schema_version": PROTOCOL_VERSION,
        "checkpoint_path": str(Path("official_output.dcp")),
        "checkpoint_byte_count": 12,
        "checkpoint_sha256": "a" * 64,
        "lut_count": 10,
        "ff_count": 20,
        "dsp_count": 1,
        "bram_count": 2,
        "uram_count": 0,
        "cell_count": 33,
        "net_count": 44,
        "site_inst_count": 5,
        "clock_net_count": 1,
        "max_net_fanout": 7,
        "mean_net_fanout": 1.25,
        "net_delay_fraction_top20_mean": 0.6,
        "logic_delay_fraction_top20_mean": 0.4,
        "shared_net_count_top20": 3,
        "shared_cell_count_top20": 1,
        "max_detour_ratio": 1.5,
        "mean_detour_ratio_top10": 1.2,
        "path_spread_tiles_mean": 10.0,
        "path_spread_tiles_max": 20.0,
        "fanout_hot_net_count": 1,
        "fanout_cluster_score": 0.7,
        "congestion_score": 0.2,
        "clock_region_span_mean": 1.0,
        "hard_block_crossing_score": 0.0,
        "block_endpoint_mix": {"lut": 1.0},
        "route_fragility_score": 0.3,
    }


if __name__ == "__main__":
    unittest.main()
