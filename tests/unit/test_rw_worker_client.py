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
    parse_worker_response,
)


class RwWorkerClientUnitTests(unittest.TestCase):
    def test_command_builds_local_java_invocation(self) -> None:
        client = RwWorkerClient(
            java_executable="java",
            classpath="build/classes",
            main_class="com.example.Main",
            project_root=Path("C:/repo"),
        )

        with mock.patch(
            "fpl26_agent.sessions.rw_worker_client.resolve_executable",
            return_value="resolved-java",
        ):
            command = client.command()

        self.assertEqual(command[0], "resolved-java")
        self.assertEqual(command[-1], "com.example.Main")
        self.assertIn("build", command[2])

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


if __name__ == "__main__":
    unittest.main()
