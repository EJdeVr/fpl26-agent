from __future__ import annotations

import json
import os
import unittest
from pathlib import Path
from unittest import mock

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


if __name__ == "__main__":
    unittest.main()
