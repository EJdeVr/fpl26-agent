from __future__ import annotations

import json
import os
import shutil
import unittest
import uuid
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

from fpl26_agent.metrics.contest_clock import ContestCriticalPath
from fpl26_agent.features.path_group_branch_extraction import (
    PATH_GROUP_BRANCH_EXTRACTION_SCHEMA,
    PATH_GROUP_BRANCH_EXTRACTION_SOURCE,
)
from fpl26_agent.sessions.rw_worker_client import (
    PROTOCOL_VERSION,
    RwWorkerClient,
    RwWorkerClientError,
    build_classpath_arg,
    clustered_replication_plan_payload_digest,
    detour_move_plan_payload_digest,
    detour_move_proof_payload_digest,
    normalize_worker_path,
    parse_worker_response,
    validate_clustered_replication_apply_response,
    validate_clustered_replication_plan_response,
    validate_detour_move_apply_response,
    validate_detour_move_plan_response,
    validate_selective_reroute_response,
)
from fpl26_agent.recipes.detour_local_move import (
    DetourMovePlan,
    normalize_detour_move_params,
)
from fpl26_agent.types import CheckpointIdentity
from fpl26_agent.validation.checkpoint_manager import fingerprint_checkpoint
from tests.evidence_fixtures import evidence_feature_snapshot_dict
from tests.p6_replication_fixtures import replication_certificate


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
        client = RwWorkerClient(checkpoint_timeout_sec=77)
        with mock.patch.object(client, "_request") as request:
            client.read_checkpoint("input.dcp")
            client.write_checkpoint("out.dcp")
            client.reload_from("input.dcp")
            client.clone_to_scratch("input.dcp", "scratch.dcp")

        methods = [call.args[0] for call in request.call_args_list]
        self.assertEqual(methods, ["load_current", "write_current", "reload_from", "clone_to_scratch"])
        self.assertEqual(
            [call.kwargs["timeout_sec"] for call in request.call_args_list],
            [77, 77, 77, 77],
        )
        first_params = request.call_args_list[0].kwargs["params"]
        self.assertTrue(first_params["dcp_path"].endswith("input.dcp"))

    def test_path_group_branch_extraction_sends_method_and_validates_response(self) -> None:
        client = RwWorkerClient(feature_timeout_sec=66)
        request_payload = path_group_branch_request_payload()
        with mock.patch.object(client, "_request") as request:
            request.return_value = type(
                "Response",
                (),
                {"result": complete_path_group_branch_report(request_payload)},
            )()
            response = client.extract_path_group_seed_branches(
                request_payload=request_payload,
            )

        self.assertEqual(response.result["status"], "ok")
        self.assertEqual(request.call_args.args[0], "extract_path_group_seed_branches")
        self.assertEqual(request.call_args.kwargs["timeout_sec"], 66)
        params = request.call_args.kwargs["params"]
        self.assertNotIn("requested_segment_count", params)
        self.assertEqual(
            params["seed_paths"][0]["ordered_pins"],
            ["top/src/C", "top/src/Q", "top/dst/D"],
        )

    def test_path_group_branch_extraction_rejects_bad_worker_response(self) -> None:
        client = RwWorkerClient(feature_timeout_sec=66)
        request_payload = path_group_branch_request_payload()
        bad_report = complete_path_group_branch_report(request_payload)
        bad_report["segments"][0]["branch_status"] = "partial"
        with mock.patch.object(client, "_request") as request:
            request.return_value = type("Response", (), {"result": bad_report})()
            with self.assertRaisesRegex(RwWorkerClientError, "branch_status"):
                client.extract_path_group_seed_branches(
                    request_payload=request_payload,
                )

    def test_route_pressure_features_request_is_separate_worker_method(self) -> None:
        client = RwWorkerClient(feature_timeout_sec=66)
        checkpoint = CheckpointIdentity(Path("C:/work/design.dcp"), 12, "a" * 64)
        with mock.patch.object(client, "_request") as request:
            request.return_value = type(
                "Response",
                (),
                {"result": complete_route_pressure_features_report(checkpoint)},
            )()
            response = client.compute_route_pressure_features(
                checkpoint=checkpoint,
                rw_route_pressure_window_width_tiles=5,
                rw_route_pressure_window_height_tiles=7,
                rw_max_route_pressure_regions=25,
                scope={
                    "mode": "path_group_region",
                    "group_id": "PG_AUTO_0",
                    "bbox_tiles": {"xmin": 1, "xmax": 3, "ymin": 2, "ymax": 4},
                    "expansion_tiles": 12,
                },
            )

        self.assertEqual(response.result["schema_version"], "rapidwright_route_pressure_features_v1")
        self.assertEqual(request.call_args.args[0], "compute_route_pressure_features")
        self.assertEqual(request.call_args.kwargs["timeout_sec"], 66)
        params = request.call_args.kwargs["params"]
        self.assertEqual(params["checkpoint"]["byte_count"], 12)
        self.assertTrue(params["checkpoint"]["path"].endswith("design.dcp"))
        self.assertEqual(params["rw_route_pressure_window_width_tiles"], 5)
        self.assertEqual(params["rw_route_pressure_window_height_tiles"], 7)
        self.assertEqual(params["rw_max_route_pressure_regions"], 25)
        self.assertEqual(params["scope"]["mode"], "path_group_region")
        self.assertEqual(params["scope"]["group_id"], "PG_AUTO_0")
        self.assertEqual(params["scope"]["expansion_tiles"], 12)

    def test_design_size_features_request_is_separate_worker_method(self) -> None:
        client = RwWorkerClient(feature_timeout_sec=66)
        checkpoint = CheckpointIdentity(Path("C:/work/design.dcp"), 12, "a" * 64)
        with mock.patch.object(client, "_request") as request:
            request.return_value = type(
                "Response",
                (),
                {"result": complete_design_size_features_report(checkpoint)},
            )()
            response = client.compute_design_size_features(checkpoint=checkpoint)

        self.assertEqual(response.result["schema_version"], "rapidwright_design_size_features_v2")
        self.assertEqual(request.call_args.args[0], "compute_design_size_features")
        self.assertEqual(request.call_args.kwargs["timeout_sec"], 66)
        params = request.call_args.kwargs["params"]
        self.assertEqual(params["checkpoint"]["byte_count"], 12)
        self.assertTrue(params["checkpoint"]["path"].endswith("design.dcp"))
        self.assertNotIn("available", response.result)

    def test_selective_reroute_request_uses_structured_rw_boundary(self) -> None:
        client = RwWorkerClient(checkpoint_timeout_sec=88)
        with _workspace_tempdir() as tmp:
            scratch = Path(tmp) / "scratch.dcp"
            scratch.write_text("rw candidate", encoding="utf-8")
            with mock.patch.object(client, "_request") as request:
                request.return_value = type(
                    "Response",
                    (),
                    {"result": complete_selective_reroute_response(scratch)},
                )()
                response = client.localize_and_unroute_selective_reroute(
                    candidate_dcp_path=scratch,
                    action_id="reroute.hot_branch",
                    damage_mode="branch_subtree",
                    repair_mode="auto",
                    max_branches=1,
                    branch_evidence=[
                        {
                            "path_index": 1,
                            "branch_index": 0,
                            "net_name": "n1",
                            "source_pin": "a/Q",
                            "sink_pin": "b/D",
                        }
                    ],
                    source_checkpoint_identity={
                        "path": "best.dcp",
                        "byte_count": 12,
                        "sha256": "a" * 64,
                    },
                )

        self.assertEqual(response.result["status"], "ok")
        self.assertEqual(request.call_args.args[0], "selective_reroute_localize_unroute")
        self.assertEqual(request.call_args.kwargs["timeout_sec"], 88)
        params = request.call_args.kwargs["params"]
        self.assertEqual(params["action_id"], "reroute.hot_branch")
        self.assertEqual(params["damage_mode"], "branch_subtree")
        self.assertEqual(params["repair_mode"], "auto")
        self.assertEqual(params["max_branches"], 1)
        self.assertEqual(params["branch_evidence"][0]["sink_pin"], "b/D")
        self.assertEqual(params["source_checkpoint_identity"]["byte_count"], 12)
        self.assertTrue(params["source_checkpoint_identity"]["path"].endswith("best.dcp"))
        self.assertNotIn("net_names", params)
        self.assertNotIn("pin_names", params)

    def test_selective_reroute_request_requires_source_checkpoint_identity(self) -> None:
        client = RwWorkerClient()

        with self.assertRaisesRegex(RwWorkerClientError, "source_checkpoint_identity"):
            client.localize_and_unroute_selective_reroute(
                candidate_dcp_path="scratch.dcp",
                action_id="reroute.hot_branch",
                damage_mode="branch_subtree",
                repair_mode="auto",
                max_branches=1,
                branch_evidence=[{"net_name": "n1", "source_pin": "a/Q", "sink_pin": "b/D"}],
                source_checkpoint_identity=None,
            )

    def test_clustered_replication_plan_request_uses_structured_boundary(self) -> None:
        client = RwWorkerClient(checkpoint_timeout_sec=99)
        with mock.patch.object(client, "_request") as request:
            request.return_value = type(
                "Response",
                (),
                {
                    "result": {
                        "status": "error",
                        "rejection_reason": "replication_planning_no_supported_replication_candidate",
                    }
                },
            )()
            response = client.plan_clustered_replication(
                action_id="replicate.clustered.small",
                action_params=clustered_replication_params(),
                source_checkpoint_identity={
                    "path": "best.dcp",
                    "byte_count": 12,
                    "sha256": "a" * 64,
                },
                contest_critical_paths=contest_paths(),
                feature_snapshot={"fanout_cluster_score_max": 0.9},
                suppressed_scope_digests=("replication-scope-sha256:" + "c" * 64,),
            )

        self.assertEqual(response.result["status"], "error")
        self.assertEqual(request.call_args.args[0], "clustered_replication_plan")
        self.assertEqual(request.call_args.kwargs["timeout_sec"], 99)
        params = request.call_args.kwargs["params"]
        self.assertEqual(params["action_id"], "replicate.clustered.small")
        self.assertEqual(params["action_params"]["max_replicas"], 1)
        self.assertTrue(params["action_params"]["timing_estimate_enabled"])
        self.assertFalse(params["action_params"]["clustered_sandbox_enabled"])
        self.assertNotIn("timing_estimate_use_for_ranking", params["action_params"])
        self.assertNotIn("contest_critical_paths", params)
        timing_context = request.call_args.kwargs["timing_context"]
        self.assertEqual(timing_context["critical_path_source"], "vivado_contest_paths")
        self.assertEqual(timing_context["critical_paths"][0]["path_index"], 1)
        self.assertEqual(params["feature_snapshot"]["fanout_cluster_score_max"], 0.9)
        self.assertEqual(
            params["suppressed_scope_digests"],
            ["replication-scope-sha256:" + "c" * 64],
        )
        self.assertEqual(params["source_checkpoint_identity"]["byte_count"], 12)
        self.assertTrue(params["source_checkpoint_identity"]["path"].endswith("best.dcp"))

    def test_clustered_replication_plan_request_requires_source_identity(self) -> None:
        client = RwWorkerClient()

        with self.assertRaisesRegex(RwWorkerClientError, "source_checkpoint_identity"):
            client.plan_clustered_replication(
                action_id="replicate.clustered.small",
                action_params=clustered_replication_params(),
                source_checkpoint_identity=None,
                contest_critical_paths=contest_paths(),
            )

    def test_detour_move_plan_request_uses_structured_boundary(self) -> None:
        client = RwWorkerClient(checkpoint_timeout_sec=111)
        with mock.patch.object(client, "_request") as request:
            request.return_value = type(
                "Response",
                (),
                {
                    "result": {
                        "status": "error",
                        "rejection_reason": "detour_move_planning_no_supported_candidate",
                    }
                },
            )()
            response = client.detour_move_plan(
                action_id="move.detour_guided",
                action_params=detour_move_params(),
                source_checkpoint_identity={
                    "path": "best.dcp",
                    "byte_count": 12,
                    "sha256": "a" * 64,
                },
                contest_critical_paths=contest_paths(),
                feature_snapshot=complete_detour_feature_snapshot(),
                suppressed_scope_digests=("detour-move-scope-sha256:" + "c" * 64,),
            )

        self.assertEqual(response.result["status"], "error")
        self.assertEqual(request.call_args.args[0], "detour_move_plan")
        self.assertEqual(request.call_args.kwargs["timeout_sec"], 111)
        params = request.call_args.kwargs["params"]
        self.assertEqual(params["action_id"], "move.detour_guided")
        self.assertEqual(params["action_params"]["max_moved_cells"], 1)
        self.assertEqual(params["action_params"]["repair_mode"], "targeted_nets_delay")
        self.assertNotIn("contest_critical_paths", params)
        timing_context = request.call_args.kwargs["timing_context"]
        self.assertEqual(timing_context["critical_path_source"], "vivado_contest_paths")
        self.assertEqual(timing_context["critical_paths"][0]["path_index"], 1)
        self.assertEqual(
            params["feature_snapshot"]["schema_version"],
            "llm_physopt_feature_snapshot_v2",
        )
        self.assertIn("candidate_path_group_snapshot", params["feature_snapshot"])
        self.assertEqual(
            params["suppressed_scope_digests"],
            ["detour-move-scope-sha256:" + "c" * 64],
        )
        self.assertEqual(params["source_checkpoint_identity"]["byte_count"], 12)
        self.assertTrue(params["source_checkpoint_identity"]["path"].endswith("best.dcp"))

    def test_detour_move_plan_request_requires_source_identity(self) -> None:
        client = RwWorkerClient()

        with self.assertRaisesRegex(RwWorkerClientError, "source_checkpoint_identity"):
            client.detour_move_plan(
                action_id="move.detour_guided",
                action_params=detour_move_params(),
                source_checkpoint_identity=None,
                contest_critical_paths=contest_paths(),
            )

    def test_detour_move_plan_request_preserves_large_configured_params(self) -> None:
        client = RwWorkerClient()
        params = detour_move_params()
        params["search_radius_tiles"] = 17

        with mock.patch.object(client, "_request") as request:
            request.return_value = type(
                "Response",
                (),
                {
                    "result": {
                        "status": "error",
                        "rejection_reason": "detour_move_planning_no_supported_candidate",
                    }
                },
            )()
            client.detour_move_plan(
                action_id="move.detour_guided",
                action_params=params,
                source_checkpoint_identity={
                    "path": "best.dcp",
                    "byte_count": 12,
                    "sha256": "a" * 64,
                },
                contest_critical_paths=contest_paths(),
                feature_snapshot=complete_detour_feature_snapshot(),
            )

        sent = request.call_args.kwargs["params"]["action_params"]
        self.assertEqual(sent["search_radius_tiles"], 17)

    def test_detour_move_plan_request_requires_non_empty_feature_snapshot(self) -> None:
        client = RwWorkerClient()

        for snapshot in (None, {}):
            with self.subTest(snapshot=snapshot):
                with mock.patch.object(client, "_request") as request:
                    with self.assertRaisesRegex(
                        RwWorkerClientError,
                        "feature_snapshot.*non-empty",
                    ):
                        client.detour_move_plan(
                            action_id="move.detour_guided",
                            action_params=detour_move_params(),
                            source_checkpoint_identity={
                                "path": "best.dcp",
                                "byte_count": 12,
                                "sha256": "a" * 64,
                            },
                            contest_critical_paths=contest_paths(),
                            feature_snapshot=snapshot,
                        )
                request.assert_not_called()

    def test_detour_move_plan_request_rejects_malformed_feature_snapshot(self) -> None:
        client = RwWorkerClient()

        with mock.patch.object(client, "_request") as request:
            with self.assertRaisesRegex(
                RwWorkerClientError,
                "feature_snapshot.schema_version",
            ):
                client.detour_move_plan(
                    action_id="move.detour_guided",
                    action_params=detour_move_params(),
                    source_checkpoint_identity={
                        "path": "best.dcp",
                        "byte_count": 12,
                        "sha256": "a" * 64,
                    },
                    contest_critical_paths=contest_paths(),
                    feature_snapshot={"foo": 1},
                )

        request.assert_not_called()

    def test_detour_move_plan_request_rejects_stale_feature_snapshot_identity(self) -> None:
        client = RwWorkerClient()
        snapshot = complete_detour_feature_snapshot()
        snapshot["checkpoint_sha256"] = "b" * 64

        with mock.patch.object(client, "_request") as request:
            with self.assertRaisesRegex(
                RwWorkerClientError,
                "feature_snapshot.checkpoint_sha256.*source_checkpoint_identity.sha256",
            ):
                client.detour_move_plan(
                    action_id="move.detour_guided",
                    action_params=detour_move_params(),
                    source_checkpoint_identity={
                        "path": "best.dcp",
                        "byte_count": 12,
                        "sha256": "a" * 64,
                    },
                    contest_critical_paths=contest_paths(),
                    feature_snapshot=snapshot,
                )

        request.assert_not_called()

    def test_detour_move_apply_request_preserves_large_configured_params(self) -> None:
        client = RwWorkerClient()
        params = detour_move_params()
        params["timeout_sec"] = 241
        plan = complete_detour_move_plan(params)

        with mock.patch.object(client, "_request") as request:
            request.return_value = type(
                "Response",
                (),
                {
                    "result": {
                        "status": "error",
                        "rejection_reason": "detour_move_apply_failed",
                    }
                },
            )()
            client.detour_move_apply(
                candidate_dcp_path="candidate.dcp",
                action_id="move.detour_guided",
                action_params=params,
                source_checkpoint_identity={
                    "path": "best.dcp",
                    "byte_count": 12,
                    "sha256": "a" * 64,
                },
                plan_digest=plan["plan_digest"],
                movement_plan=plan,
                candidate_id="0001_move-detour-guided",
                iteration=1,
            )

        sent = request.call_args.kwargs["params"]["action_params"]
        self.assertEqual(sent["timeout_sec"], 241)

    def test_detour_move_apply_request_rejects_unsafe_candidate_paths(self) -> None:
        client = RwWorkerClient()
        plan = complete_detour_move_plan()
        source_identity = {
            "path": "best.dcp",
            "byte_count": 12,
            "sha256": "a" * 64,
        }

        for candidate_path in ("best.dcp", "official_output.dcp"):
            with self.subTest(candidate_path=candidate_path):
                with mock.patch.object(client, "_request") as request:
                    with self.assertRaisesRegex(
                        RwWorkerClientError,
                        "Detour move candidate path safety",
                    ):
                        client.detour_move_apply(
                            candidate_dcp_path=candidate_path,
                            action_id="move.detour_guided",
                            action_params=detour_move_params(),
                            source_checkpoint_identity=source_identity,
                            plan_digest=plan["plan_digest"],
                            movement_plan=plan,
                            candidate_id="0001_move-detour-guided",
                            iteration=1,
                        )

                request.assert_not_called()

    def test_detour_move_apply_request_uses_plan_contract(self) -> None:
        client = RwWorkerClient(checkpoint_timeout_sec=112)
        with _workspace_tempdir() as tmp:
            scratch = Path(tmp) / "detour_candidate.dcp"
            plan = complete_detour_move_plan()
            with mock.patch.object(client, "_request") as request:
                request.return_value = type(
                    "Response",
                    (),
                    {
                        "result": {
                            "status": "error",
                            "rejection_reason": "detour_move_apply_failed",
                        }
                    },
                )()
                response = client.detour_move_apply(
                    candidate_dcp_path=scratch,
                    action_id="move.detour_guided",
                    action_params=detour_move_params(),
                    source_checkpoint_identity={
                        "path": "best.dcp",
                        "byte_count": 12,
                        "sha256": "a" * 64,
                    },
                    plan_digest=plan["plan_digest"],
                    movement_plan=plan,
                    candidate_id="0001_move-detour-guided",
                    iteration=1,
                    preset_ref="move.detour_guided",
                )

        self.assertEqual(response.result["status"], "error")
        self.assertEqual(request.call_args.args[0], "detour_move_apply")
        self.assertEqual(request.call_args.kwargs["timeout_sec"], 112)
        params = request.call_args.kwargs["params"]
        self.assertEqual(params["candidate_dcp_path"], normalize_worker_path(scratch))
        self.assertEqual(params["action_id"], "move.detour_guided")
        self.assertEqual(params["action_params"]["max_moved_cells"], 1)
        self.assertEqual(params["movement_plan"]["plan_digest"], plan["plan_digest"])
        self.assertEqual(params["plan_digest"], plan["plan_digest"])
        self.assertEqual(params["candidate_id"], "0001_move-detour-guided")
        self.assertEqual(params["iteration"], 1)

    def test_detour_move_apply_request_rejects_mismatched_plan_contract(self) -> None:
        client = RwWorkerClient()
        plan = complete_detour_move_plan()
        bad_source = {"path": "other.dcp", "byte_count": 12, "sha256": "a" * 64}

        with self.assertRaisesRegex(RwWorkerClientError, "source_checkpoint_identity"):
            client.detour_move_apply(
                candidate_dcp_path="candidate.dcp",
                action_id="move.detour_guided",
                action_params=detour_move_params(),
                source_checkpoint_identity=bad_source,
                plan_digest=plan["plan_digest"],
                movement_plan=plan,
                candidate_id="0001_move-detour-guided",
                iteration=1,
            )

    def test_clustered_replication_apply_request_uses_plan_contract(self) -> None:
        client = RwWorkerClient(checkpoint_timeout_sec=101)
        with _workspace_tempdir() as tmp:
            scratch = Path(tmp) / "scratch.dcp"
            plan = complete_clustered_replication_plan()
            with mock.patch.object(client, "_request") as request:
                request.return_value = type(
                    "Response",
                    (),
                    {
                        "result": {
                            "status": "error",
                            "rejection_reason": "replication_apply_failed",
                        }
                    },
                )()
                response = client.apply_clustered_replication(
                    candidate_dcp_path=scratch,
                    action_id="replicate.clustered.small",
                    action_params=clustered_replication_params(),
                    source_checkpoint_identity={
                        "path": "best.dcp",
                        "byte_count": 12,
                        "sha256": "a" * 64,
                    },
                    plan_digest=plan["plan_digest"],
                    replication_plan=plan,
                    candidate_id="0001_replicate-clustered-small",
                    iteration=1,
                    preset_ref="replicate.clustered.small",
                )

        self.assertEqual(response.result["status"], "error")
        self.assertEqual(request.call_args.args[0], "clustered_replication_apply")
        self.assertEqual(request.call_args.kwargs["timeout_sec"], 101)
        params = request.call_args.kwargs["params"]
        self.assertEqual(params["action_id"], "replicate.clustered.small")
        self.assertEqual(params["plan_digest"], plan["plan_digest"])
        self.assertEqual(params["candidate_id"], "0001_replicate-clustered-small")
        self.assertEqual(params["iteration"], 1)
        self.assertEqual(params["preset_ref"], "replicate.clustered.small")
        self.assertEqual(params["replication_plan"]["replication_type"], "ff_driver_fanout_replication_v1")
        self.assertTrue(params["candidate_dcp_path"].endswith("scratch.dcp"))

    def test_clustered_replication_apply_rejects_tampered_plan_digest(self) -> None:
        client = RwWorkerClient(checkpoint_timeout_sec=101)
        with _workspace_tempdir() as tmp:
            scratch = Path(tmp) / "scratch.dcp"
            plan = complete_clustered_replication_plan()
            tampered = dict(plan)
            tampered["reason_tags"] = ["fanout_cluster", "tampered_scope"]
            with mock.patch.object(client, "_request") as request:
                with self.assertRaisesRegex(RwWorkerClientError, "plan_digest mismatch"):
                    client.apply_clustered_replication(
                        candidate_dcp_path=scratch,
                        action_id="replicate.clustered.small",
                        action_params=clustered_replication_params(),
                        source_checkpoint_identity={
                            "path": "best.dcp",
                            "byte_count": 12,
                            "sha256": "a" * 64,
                        },
                        plan_digest=plan["plan_digest"],
                        replication_plan=tampered,
                        candidate_id="0001_replicate-clustered-small",
                        iteration=1,
                        preset_ref="replicate.clustered.small",
                    )

        request.assert_not_called()

    def test_clustered_replication_apply_rejects_embedded_plan_source_identity_mismatch(self) -> None:
        client = RwWorkerClient(checkpoint_timeout_sec=101)
        with _workspace_tempdir() as tmp:
            scratch = Path(tmp) / "scratch.dcp"
            plan = complete_clustered_replication_plan()
            plan["source_checkpoint_identity"] = {
                "path": "other_best.dcp",
                "byte_count": 12,
                "sha256": "a" * 64,
            }
            _refresh_plan_digest(plan)
            with mock.patch.object(client, "_request") as request:
                with self.assertRaisesRegex(RwWorkerClientError, "source_checkpoint_identity"):
                    client.apply_clustered_replication(
                        candidate_dcp_path=scratch,
                        action_id="replicate.clustered.small",
                        action_params=clustered_replication_params(),
                        source_checkpoint_identity={
                            "path": "best.dcp",
                            "byte_count": 12,
                            "sha256": "a" * 64,
                        },
                        plan_digest=plan["plan_digest"],
                        replication_plan=plan,
                        candidate_id="0001_replicate-clustered-small",
                        iteration=1,
                        preset_ref="replicate.clustered.small",
                    )

        request.assert_not_called()

    def test_clustered_replication_apply_rejects_embedded_plan_action_mismatch(self) -> None:
        client = RwWorkerClient(checkpoint_timeout_sec=101)
        with _workspace_tempdir() as tmp:
            scratch = Path(tmp) / "scratch.dcp"
            plan = complete_clustered_replication_plan()
            plan["action_id"] = "replicate.clustered.medium"
            _refresh_plan_digest(plan)
            with mock.patch.object(client, "_request") as request:
                with self.assertRaisesRegex(RwWorkerClientError, "action_id"):
                    client.apply_clustered_replication(
                        candidate_dcp_path=scratch,
                        action_id="replicate.clustered.small",
                        action_params=clustered_replication_params(),
                        source_checkpoint_identity={
                            "path": "best.dcp",
                            "byte_count": 12,
                            "sha256": "a" * 64,
                        },
                        plan_digest=plan["plan_digest"],
                        replication_plan=plan,
                        candidate_id="0001_replicate-clustered-small",
                        iteration=1,
                        preset_ref="replicate.clustered.small",
                    )

        request.assert_not_called()

    def test_clustered_replication_apply_rejects_embedded_plan_param_mismatch(self) -> None:
        client = RwWorkerClient(checkpoint_timeout_sec=101)
        with _workspace_tempdir() as tmp:
            scratch = Path(tmp) / "scratch.dcp"
            plan = complete_clustered_replication_plan()
            plan["normalized_action_params"] = {
                **clustered_replication_params(),
                "max_replicas": 2,
            }
            _refresh_plan_digest(plan)
            with mock.patch.object(client, "_request") as request:
                with self.assertRaisesRegex(RwWorkerClientError, "normalized_action_params"):
                    client.apply_clustered_replication(
                        candidate_dcp_path=scratch,
                        action_id="replicate.clustered.small",
                        action_params=clustered_replication_params(),
                        source_checkpoint_identity={
                            "path": "best.dcp",
                            "byte_count": 12,
                            "sha256": "a" * 64,
                        },
                        plan_digest=plan["plan_digest"],
                        replication_plan=plan,
                        candidate_id="0001_replicate-clustered-small",
                        iteration=1,
                        preset_ref="replicate.clustered.small",
                    )

        request.assert_not_called()

    def test_clustered_replication_apply_rejects_embedded_plan_caps_mismatch(self) -> None:
        client = RwWorkerClient(checkpoint_timeout_sec=101)
        with _workspace_tempdir() as tmp:
            scratch = Path(tmp) / "scratch.dcp"
            plan = complete_clustered_replication_plan()
            plan["selected_planner_caps"] = {
                **clustered_replication_params(),
                "max_changed_nets": 99,
            }
            _refresh_plan_digest(plan)
            with mock.patch.object(client, "_request") as request:
                with self.assertRaisesRegex(RwWorkerClientError, "selected_planner_caps"):
                    client.apply_clustered_replication(
                        candidate_dcp_path=scratch,
                        action_id="replicate.clustered.small",
                        action_params=clustered_replication_params(),
                        source_checkpoint_identity={
                            "path": "best.dcp",
                            "byte_count": 12,
                            "sha256": "a" * 64,
                        },
                        plan_digest=plan["plan_digest"],
                        replication_plan=plan,
                        candidate_id="0001_replicate-clustered-small",
                        iteration=1,
                        preset_ref="replicate.clustered.small",
                    )

        request.assert_not_called()

    def test_normalize_worker_path_returns_absolute_posix_string(self) -> None:
        normalized = normalize_worker_path("input.dcp")

        self.assertIn("/", normalized)
        self.assertTrue(normalized.endswith("input.dcp"))

    def test_selective_reroute_response_validator_accepts_no_scope_errors(self) -> None:
        validate_selective_reroute_response(
            {"status": "error", "rejection_reason": "unresolved_reroute_scope"}
        )

        with self.assertRaisesRegex(RwWorkerClientError, "rejection_reason"):
            validate_selective_reroute_response({"status": "error"})

    def test_selective_reroute_response_validator_requires_candidate_identity(self) -> None:
        response = complete_selective_reroute_response("scratch.dcp")
        response.pop("candidate_checkpoint_identity")

        with self.assertRaisesRegex(RwWorkerClientError, "candidate_checkpoint_identity"):
            validate_selective_reroute_response(response)

    def test_selective_reroute_response_rejects_wrong_candidate_path(self) -> None:
        with _workspace_tempdir() as tmp:
            expected = Path(tmp) / "scratch.dcp"
            returned = Path(tmp) / "other.dcp"
            expected.write_text("expected", encoding="utf-8")
            returned.write_text("returned", encoding="utf-8")
            response = complete_selective_reroute_response(returned)

            with self.assertRaisesRegex(RwWorkerClientError, "candidate_dcp_path mismatch"):
                validate_selective_reroute_response(
                    response,
                    expected_candidate_path=expected,
                )

    def test_selective_reroute_response_rejects_wrong_candidate_identity(self) -> None:
        with _workspace_tempdir() as tmp:
            candidate = Path(tmp) / "scratch.dcp"
            candidate.write_text("candidate", encoding="utf-8")
            for field, value in (("byte_count", 999), ("sha256", "b" * 64)):
                with self.subTest(field=field):
                    response = complete_selective_reroute_response(candidate)
                    response["candidate_checkpoint_identity"][field] = value

                    with self.assertRaisesRegex(RwWorkerClientError, field):
                        validate_selective_reroute_response(
                            response,
                            expected_candidate_path=candidate,
                        )

    def test_detour_move_plan_response_validator_checks_plan_shape(self) -> None:
        validate_detour_move_plan_response(
            {
                "status": "error",
                "rejection_reason": "detour_move_planning_no_supported_candidate",
            }
        )

        plan = complete_detour_move_plan()
        validate_detour_move_plan_response({"status": "ok", "movement_plan": plan})

        with self.assertRaisesRegex(RwWorkerClientError, "rejection_reason"):
            validate_detour_move_plan_response({"status": "error"})

        with self.assertRaisesRegex(RwWorkerClientError, "plan_digest mismatch"):
            bad = complete_detour_move_plan()
            bad["planner_score_components"] = {
                **bad["planner_score_components"],
                "unexpected_bonus": 1.0,
            }
            validate_detour_move_plan_response({"status": "ok", "movement_plan": bad})

        with self.assertRaisesRegex(RwWorkerClientError, "subset"):
            bad = complete_detour_move_plan()
            bad["repair_scope"] = {"net_names": ["unplanned_net"]}
            bad["plan_digest"] = bad["plan_digest"]
            validate_detour_move_plan_response({"status": "ok", "movement_plan": bad})

        with self.assertRaisesRegex(RwWorkerClientError, "pin_names.*empty"):
            bad = complete_detour_move_plan()
            bad["repair_scope"] = {
                **bad["repair_scope"],
                "pin_names": ["top/u_lut/O"],
            }
            validate_detour_move_plan_response({"status": "ok", "movement_plan": bad})

        with self.assertRaisesRegex(RwWorkerClientError, "evidence_snapshot_summary"):
            bad = complete_detour_move_plan()
            bad.pop("evidence_snapshot_summary")
            bad["plan_digest"] = detour_move_plan_payload_digest(bad)
            validate_detour_move_plan_response({"status": "ok", "movement_plan": bad})

        with self.assertRaisesRegex(
            RwWorkerClientError,
            "evidence_snapshot_summary.detour_support_value.*finite",
        ):
            bad = complete_detour_move_plan()
            bad["evidence_snapshot_summary"] = {
                **bad["evidence_snapshot_summary"],
                "detour_support_value": "not-a-number",
            }
            bad["plan_digest"] = detour_move_plan_payload_digest(bad)
            validate_detour_move_plan_response({"status": "ok", "movement_plan": bad})

    def test_detour_move_apply_response_validator_checks_proof_shape(self) -> None:
        with _workspace_tempdir() as tmp:
            candidate = Path(tmp) / "candidate.dcp"
            candidate.write_text("candidate", encoding="utf-8")
            response = complete_detour_move_apply_response(candidate)

            validate_detour_move_apply_response(
                response,
                expected_candidate_path=candidate,
            )

            with self.assertRaisesRegex(RwWorkerClientError, "rejection_reason"):
                validate_detour_move_apply_response({"status": "error"})

            with self.assertRaisesRegex(RwWorkerClientError, "same_logical_connectivity"):
                bad = complete_detour_move_apply_response(candidate)
                bad["movement_proof"]["logical_immutability_proof"][
                    "same_logical_connectivity"
                ] = False
                bad["movement_proof"]["proof_digest"] = detour_move_proof_payload_digest(
                    bad["movement_proof"]
                )
                validate_detour_move_apply_response(bad, expected_candidate_path=candidate)

            with self.assertRaisesRegex(RwWorkerClientError, "logical_cells"):
                bad = complete_detour_move_apply_response(candidate)
                bad["changed_objects"]["logical_cells"] = ["top/u_lut"]
                bad["movement_proof"]["changed_objects"] = dict(bad["changed_objects"])
                bad["movement_proof"]["proof_digest"] = detour_move_proof_payload_digest(
                    bad["movement_proof"]
                )
                validate_detour_move_apply_response(bad, expected_candidate_path=candidate)

            with self.assertRaisesRegex(RwWorkerClientError, "subset"):
                bad = complete_detour_move_apply_response(candidate)
                bad["repair_scope"]["net_names"] = ["unplanned_net"]
                bad["movement_proof"]["vivado_repair_scope"] = dict(bad["repair_scope"])
                bad["movement_proof"]["proof_digest"] = detour_move_proof_payload_digest(
                    bad["movement_proof"]
                )
                validate_detour_move_apply_response(bad, expected_candidate_path=candidate)

            with self.assertRaisesRegex(RwWorkerClientError, "pin_names.*empty"):
                bad = complete_detour_move_apply_response(candidate)
                bad["repair_scope"]["pin_names"] = ["top/u_lut/O"]
                bad["movement_plan"]["repair_scope"]["pin_names"] = ["top/u_lut/O"]
                bad["movement_proof"]["vivado_repair_scope"] = dict(bad["repair_scope"])
                bad["movement_proof"]["proof_digest"] = detour_move_proof_payload_digest(
                    bad["movement_proof"]
                )
                validate_detour_move_apply_response(bad, expected_candidate_path=candidate)

    def test_clustered_replication_plan_response_validator_checks_plan_shape(self) -> None:
        plan = complete_clustered_replication_plan()
        plan["planner_score"] = 0.75
        plan["candidate_rank"] = 2
        plan["planner_score_components"] = {"predicted_route_span_reduction": 0.5}
        plan["ff_search_summary"] = {
            "controlled_candidates_evaluated": 4,
            "controlled_candidates_rejected": 3,
            "controlled_candidates_accepted": 1,
            "fanout_optimization_fallback_candidates": 1,
            "rejected_counts_by_reason": {
                "unproven_d_boundary_physical_evidence": 2
            },
        }
        plan["fallback_baseline_only"] = False
        plan["plan_digest"] = clustered_replication_plan_payload_digest(plan)
        self.assertEqual(
            plan["plan_digest"],
            clustered_replication_plan_payload_digest(plan),
        )
        validate_clustered_replication_plan_response(
            {"status": "ok", "replication_plan": plan}
        )
        self.assertIn("timing_estimate_enabled", plan["normalized_action_params"])
        self.assertIn("timing_estimate_enabled", plan["selected_planner_caps"])
        validate_clustered_replication_plan_response(
            {"status": "error", "rejection_reason": "empty_replication_timing_evidence"}
        )

        with self.assertRaisesRegex(RwWorkerClientError, "rejection_reason"):
            validate_clustered_replication_plan_response({"status": "error"})
        with self.assertRaisesRegex(RwWorkerClientError, "selected_object"):
            bad = complete_clustered_replication_plan()
            bad["selected_object"] = {}
            validate_clustered_replication_plan_response(
                {"status": "ok", "replication_plan": bad}
            )

        with self.assertRaisesRegex(RwWorkerClientError, "timing_estimate_enabled"):
            bad = complete_clustered_replication_plan()
            bad["normalized_action_params"] = dict(bad["normalized_action_params"])
            bad["normalized_action_params"].pop("timing_estimate_enabled")
            bad["plan_digest"] = clustered_replication_plan_payload_digest(bad)
            validate_clustered_replication_plan_response(
                {"status": "ok", "replication_plan": bad}
            )

        with self.assertRaisesRegex(RwWorkerClientError, "planner_score"):
            bad = complete_clustered_replication_plan()
            bad["planner_score"] = float("nan")
            validate_clustered_replication_plan_response(
                {"status": "ok", "replication_plan": bad}
            )
        with self.assertRaisesRegex(RwWorkerClientError, "candidate_rank"):
            bad = complete_clustered_replication_plan()
            bad["candidate_rank"] = 0
            bad["plan_digest"] = clustered_replication_plan_payload_digest(bad)
            validate_clustered_replication_plan_response(
                {"status": "ok", "replication_plan": bad}
            )

        equivalent = complete_clustered_replication_plan()
        equivalent["selected_object"] = {
            "source_object_kind": "equivalent_driver",
            "logical_name": "u_src_lut",
            "source_cell": "u_src_lut",
            "source_net": "hot_net",
            "driver_pin": "u_src_lut/O",
            "alternative_driver": "u_alt_lut",
            "alternative_net": "alt_hot_net",
            "alternative_driver_pin": "u_alt_lut/O",
        }
        equivalent["replication_type"] = "equivalent_driver_rewire_v1"
        equivalent["selected_replica_count"] = 0
        equivalent["placement_targets"] = []
        equivalent["plan_digest"] = clustered_replication_plan_payload_digest(equivalent)
        validate_clustered_replication_plan_response(
            {"status": "ok", "replication_plan": equivalent}
        )

        positive_equivalent = dict(equivalent)
        positive_equivalent["selected_replica_count"] = 1
        positive_equivalent["plan_digest"] = clustered_replication_plan_payload_digest(
            positive_equivalent
        )
        with self.assertRaisesRegex(RwWorkerClientError, "zero"):
            validate_clustered_replication_plan_response(
                {"status": "ok", "replication_plan": positive_equivalent}
            )

        short_cone = complete_clustered_replication_plan()
        short_cone["selected_object"] = {
            "source_object_kind": "short_cone",
            "logical_name": "u_cone_root",
            "source_cell": "u_cone_root",
            "source_net": "hot_net",
            "driver_pin": "u_cone_root/O",
            "cone_root": "u_cone_root",
            "cone_cell_count": 1,
            "cone_depth": 1,
        }
        short_cone["replication_type"] = "short_cone_replication_v1"
        short_cone["placement_targets"] = [
            {
                "replica_id": "replica_0",
                "cone_copy_id": "replica_0",
                "cone_cell_id": "cone_cell_0",
                "source_cell": "u_cone_root",
                "site": "SLICE_X10Y20",
                "bel": "A6LUT",
            }
        ]
        short_cone["reason_tags"] = ["short_cone_clone_candidate", "timing_region_balanced_v1"]
        short_cone["plan_digest"] = clustered_replication_plan_payload_digest(short_cone)
        validate_clustered_replication_plan_response(
            {"status": "ok", "replication_plan": short_cone}
        )

        multi_cell_short_cone = dict(short_cone)
        multi_cell_short_cone["selected_object"] = dict(short_cone["selected_object"])
        multi_cell_short_cone["selected_object"]["cone_cell_count"] = 2
        multi_cell_short_cone["selected_object"]["cone_depth"] = 2
        multi_cell_short_cone["selected_object"]["cone_cells"] = [
            "u_cone_mid",
            "u_cone_root",
        ]
        multi_cell_short_cone["placement_targets"] = [
            {
                "replica_id": "replica_0",
                "cone_copy_id": "replica_0",
                "cone_cell_id": "cone_cell_0",
                "source_cell": "u_cone_mid",
                "site": "SLICE_X10Y20",
                "bel": "A6LUT",
            },
            {
                "replica_id": "replica_0",
                "cone_copy_id": "replica_0",
                "cone_cell_id": "cone_cell_1",
                "source_cell": "u_cone_root",
                "site": "SLICE_X10Y21",
                "bel": "B6LUT",
            },
        ]
        multi_cell_short_cone["plan_digest"] = clustered_replication_plan_payload_digest(
            multi_cell_short_cone
        )
        validate_clustered_replication_plan_response(
            {"status": "ok", "replication_plan": multi_cell_short_cone}
        )

        two_copy_short_cone = dict(multi_cell_short_cone)
        two_copy_short_cone["selected_object"] = dict(
            multi_cell_short_cone["selected_object"]
        )
        two_copy_short_cone["selected_replica_count"] = 2
        for params_key in ("normalized_action_params", "selected_planner_caps"):
            params = dict(two_copy_short_cone[params_key])
            params["max_replicas"] = 2
            two_copy_short_cone[params_key] = params
        two_copy_short_cone["placement_targets"] = [
            {
                "replica_id": "replica_0",
                "cone_copy_id": "replica_0",
                "cone_cell_id": "cone_cell_0",
                "source_cell": "u_cone_mid",
                "site": "SLICE_X10Y20",
                "bel": "A6LUT",
            },
            {
                "replica_id": "replica_0",
                "cone_copy_id": "replica_0",
                "cone_cell_id": "cone_cell_1",
                "source_cell": "u_cone_root",
                "site": "SLICE_X10Y21",
                "bel": "B6LUT",
            },
            {
                "replica_id": "replica_1",
                "cone_copy_id": "replica_1",
                "cone_cell_id": "cone_cell_0",
                "source_cell": "u_cone_mid",
                "site": "SLICE_X11Y20",
                "bel": "A6LUT",
            },
            {
                "replica_id": "replica_1",
                "cone_copy_id": "replica_1",
                "cone_cell_id": "cone_cell_1",
                "source_cell": "u_cone_root",
                "site": "SLICE_X11Y21",
                "bel": "B6LUT",
            },
        ]
        two_copy_short_cone["plan_digest"] = clustered_replication_plan_payload_digest(
            two_copy_short_cone
        )
        validate_clustered_replication_plan_response(
            {"status": "ok", "replication_plan": two_copy_short_cone}
        )

        three_target_two_copy = dict(two_copy_short_cone)
        three_target_two_copy["selected_object"] = dict(
            two_copy_short_cone["selected_object"]
        )
        three_target_two_copy["placement_targets"] = [
            dict(item) for item in two_copy_short_cone["placement_targets"][:-1]
        ]
        three_target_two_copy["plan_digest"] = clustered_replication_plan_payload_digest(
            three_target_two_copy
        )
        with self.assertRaisesRegex(
            RwWorkerClientError,
            "selected_replica_count.*cone_cell_count",
        ):
            validate_clustered_replication_plan_response(
                {"status": "ok", "replication_plan": three_target_two_copy}
            )

        one_target_short_cone = dict(multi_cell_short_cone)
        one_target_short_cone["selected_object"] = dict(
            multi_cell_short_cone["selected_object"]
        )
        one_target_short_cone["placement_targets"] = [
            dict(multi_cell_short_cone["placement_targets"][0])
        ]
        one_target_short_cone["plan_digest"] = clustered_replication_plan_payload_digest(
            one_target_short_cone
        )
        with self.assertRaisesRegex(
            RwWorkerClientError,
            "placement_targets.*cone_cell_count",
        ):
            validate_clustered_replication_plan_response(
                {"status": "ok", "replication_plan": one_target_short_cone}
            )

        missing_source_cell_short_cone = dict(multi_cell_short_cone)
        missing_source_cell_short_cone["selected_object"] = dict(
            multi_cell_short_cone["selected_object"]
        )
        missing_source_cell_short_cone["placement_targets"] = [
            dict(item) for item in multi_cell_short_cone["placement_targets"]
        ]
        missing_source_cell_short_cone["placement_targets"][1][
            "source_cell"
        ] = "u_unrelated"
        missing_source_cell_short_cone[
            "plan_digest"
        ] = clustered_replication_plan_payload_digest(missing_source_cell_short_cone)
        with self.assertRaisesRegex(
            RwWorkerClientError,
            "placement_targets.*cone_cells.*source_cell",
        ):
            validate_clustered_replication_plan_response(
                {"status": "ok", "replication_plan": missing_source_cell_short_cone}
            )

        missing_cone_copy_id = dict(multi_cell_short_cone)
        missing_cone_copy_id["selected_object"] = dict(
            multi_cell_short_cone["selected_object"]
        )
        missing_cone_copy_id["placement_targets"] = [
            dict(item) for item in multi_cell_short_cone["placement_targets"]
        ]
        missing_cone_copy_id["placement_targets"][0].pop("cone_copy_id")
        missing_cone_copy_id["plan_digest"] = clustered_replication_plan_payload_digest(
            missing_cone_copy_id
        )
        with self.assertRaisesRegex(RwWorkerClientError, "cone_copy_id"):
            validate_clustered_replication_plan_response(
                {"status": "ok", "replication_plan": missing_cone_copy_id}
            )

        missing_cone_root = dict(short_cone)
        missing_cone_root["selected_object"] = dict(short_cone["selected_object"])
        missing_cone_root["selected_object"].pop("cone_root")
        missing_cone_root["plan_digest"] = clustered_replication_plan_payload_digest(
            missing_cone_root
        )
        with self.assertRaisesRegex(RwWorkerClientError, "cone_root"):
            validate_clustered_replication_plan_response(
                {"status": "ok", "replication_plan": missing_cone_root}
            )

        over_cap_cone = dict(short_cone)
        over_cap_cone["selected_object"] = dict(short_cone["selected_object"])
        over_cap_cone["selected_object"]["cone_depth"] = 99
        over_cap_cone["plan_digest"] = clustered_replication_plan_payload_digest(
            over_cap_cone
        )
        with self.assertRaisesRegex(RwWorkerClientError, "max_cone_depth"):
            validate_clustered_replication_plan_response(
                {"status": "ok", "replication_plan": over_cap_cone}
            )

    def test_clustered_replication_apply_response_validator_checks_success_contract(self) -> None:
        with _workspace_tempdir() as tmp:
            candidate = Path(tmp) / "scratch.dcp"
            candidate.write_text("candidate", encoding="utf-8")
            response = complete_clustered_replication_apply_response(candidate)
            validate_clustered_replication_apply_response(
                response,
                expected_candidate_path=candidate,
            )
            response.pop("replication_certificate")

            with self.assertRaisesRegex(RwWorkerClientError, "replication_certificate"):
                validate_clustered_replication_apply_response(response)


def complete_selective_reroute_response(candidate_path: str | Path):
    candidate = Path(candidate_path)
    identity = (
        fingerprint_checkpoint(candidate).to_dict()
        if candidate.is_file()
        else {"path": str(candidate), "byte_count": 10, "sha256": "a" * 64}
    )
    return {
        "status": "ok",
        "candidate_dcp_path": str(candidate),
        "resolved_scope": {
            "net_names": ["n1"],
            "sink_pins": ["b/D"],
            "branch_count": 1,
        },
        "disturbed_route": {"pip_count": 3, "branch_count": 1},
        "repair_scope": {
            "mode": "targeted_nets_delay",
            "net_names": ["n1"],
            "pin_names": [],
        },
        "selected_branch_evidence": [
            {
                "path_index": 1,
                "branch_index": 0,
                "net_name": "n1",
                "source_pin": "a/Q",
                "sink_pin": "b/D",
            }
        ],
        "source_checkpoint_identity": {
            "path": "best.dcp",
            "byte_count": 12,
            "sha256": "a" * 64,
        },
        "candidate_checkpoint_identity": identity,
    }


def complete_detour_feature_snapshot():
    return evidence_feature_snapshot_dict(benchmark_id="unit")


def detour_move_params():
    return {
        "max_candidate_cells": 12,
        "max_moved_cells": 1,
        "max_candidate_sites_per_cell": 12,
        "search_radius_tiles": 12,
        "same_clock_region_required": True,
        "only_use_empty_sites": True,
        "allow_occupied_site_free_bel": False,
        "max_impacted_nets": 8,
        "max_route_repair_nets": 8,
        "min_detour_ratio": 2.5,
        "min_predicted_route_span_reduction": 0.05,
        "max_boundary_route_cost": 6.0,
        "fence_mode": "none",
        "fence_margin_tiles": 0,
        "avoid_hard_block_columns": True,
        "repair_mode": "targeted_nets_delay",
        "timeout_sec": 180,
        "preserve_unaffected_route_claims": True,
    }


def complete_detour_move_plan(params=None):
    params = detour_move_params() if params is None else params
    normalized = normalize_detour_move_params(
        action_id="move.detour_guided",
        params=params,
    )
    plan = DetourMovePlan(
        action_id="move.detour_guided",
        preset_ref="move.detour_guided",
        normalized_params=normalized,
        source_checkpoint_identity={
            "path": "best.dcp",
            "byte_count": 12,
            "sha256": "a" * 64,
        },
        evidence_snapshot_summary=detour_feature_snapshot_evidence(),
        selected_timing_evidence={
            "path_index": 1,
            "branch_net": "hot_detour_net",
            "detour_ratio": 3.1,
        },
        moved_cells=(
            {
                "cell_name": "top/u_lut",
                "cell_type": "LUT6",
                "cell_kind": "lut",
                "site": "SLICE_X10Y20",
                "bel": "A6LUT",
            },
        ),
        target_placements=(
            {
                "cell_name": "top/u_lut",
                "site": "SLICE_X11Y20",
                "bel": "A6LUT",
                "clock_region": "X1Y0",
            },
        ),
        target_legality_evidence={"status": "legal_empty_site"},
        fence_evidence={"mode": "none"},
        impacted_nets=("hot_detour_net",),
        repair_scope={
            "mode": "targeted_nets_delay",
            "net_names": ["hot_detour_net"],
            "pin_names": [],
        },
        route_preservation_claims={"unaffected_routes_preserved": True},
        planner_score=0.75,
        planner_score_components={"predicted_route_span_reduction": 0.2},
        rejected_counts_by_reason={"unsupported_cell": 2},
        rejected_candidate_summaries=(
            {"reason": "unsupported_cell", "cell_name": "top/u_carry"},
        ),
        placement_bucket_summary={"legal_empty_site": 1},
    )
    return plan.to_worker_plan()


def detour_feature_snapshot_evidence():
    return {
        "snapshot_contract": "detour_move_evidence_snapshot_v2",
        "snapshot_identity_status": "not_declared",
        "candidate_group_count": 1,
        "current_most_critical_group_id": "pg_1234567890",
        "max_detour_ratio": 3.2,
        "detour_supported_by_branch_geometry": True,
        "congestion_overlap_present": False,
        "detour_support_value": 0.8,
        "source_fields": [
            "candidate_path_group_snapshot.candidate_path_groups[].route_branches[].detour_ratio",
            "candidate_path_group_snapshot.candidate_path_groups[].derived_evidence_flags.detour_supported_by_branch_geometry",
            "candidate_path_group_snapshot.candidate_path_groups[].derived_evidence_flags.congestion_overlap_present",
        ],
        "used_for_scoring": [
            "max_detour_ratio",
            "detour_supported_by_branch_geometry",
            "congestion_overlap_present",
        ],
    }


def complete_detour_move_apply_response(candidate_path: str | Path):
    candidate = Path(candidate_path)
    source = candidate.parent / "best.dcp"
    if not source.exists():
        source.write_text("source", encoding="utf-8")
    if not candidate.exists():
        candidate.write_text("candidate", encoding="utf-8")
    plan = complete_detour_move_plan()
    source_identity = fingerprint_checkpoint(source).to_dict()
    plan["source_checkpoint_identity"] = source_identity
    plan["plan_digest"] = ""
    plan["plan_digest"] = detour_move_plan_payload_digest(plan)
    changed_objects = {
        "logical_cells": [],
        "logical_nets": [],
        "physical_cells": ["top/u_lut"],
        "physical_nets": ["hot_detour_net"],
        "site_instances": ["SLICE_X10Y20", "SLICE_X11Y20"],
    }
    repair_scope = {
        "mode": "targeted_nets_delay",
        "net_names": ["hot_detour_net"],
        "pin_names": [],
        "cell_names": ["top/u_lut"],
    }
    candidate_identity = fingerprint_checkpoint(candidate).to_dict()
    proof = {
        "schema_version": 1,
        "proof_kind": "detour_physical_move_v1",
        "candidate_id": "0001_move-detour-guided",
        "iteration": 1,
        "action_id": "move.detour_guided",
        "preset_ref": "move.detour_guided",
        "action_params": detour_move_params(),
        "selected_planner_caps": detour_move_params(),
        "source_checkpoint_identity": source_identity,
        "candidate_checkpoint_identity": candidate_identity,
        "plan_digest": plan["plan_digest"],
        "scope_digest": plan["scope_digest"],
        "movement_type": "existing_cell_physical_move",
        "reason_tags": ["detour_move_apply_v1"],
        "selected_actual_values": {
            "moved_cell_count": 1,
            "impacted_net_count": 1,
            "repair_net_count": 1,
        },
        "planner_evidence": {
            "plan_kind": "detour_local_move_v1",
            "branch_net": "hot_detour_net",
            "planner_score": 0.75,
        },
        "moved_cell_proof": [
            {
                "cell": "top/u_lut",
                "cell_name": "top/u_lut",
                "cell_type": "LUT6",
                "cell_kind": "lut",
                "before_site": "SLICE_X10Y20",
                "before_bel": "A6LUT",
                "after_site": "SLICE_X11Y20",
                "after_bel": "A6LUT",
                "logical_cell_unchanged": True,
            }
        ],
        "target_legality_evidence": {"status": "legal_empty_site"},
        "fence_evidence": {"mode": "none", "fence_mode": "none"},
        "logical_immutability_proof": {
            "status": "claimed",
            "same_logical_cells": True,
            "same_logical_nets": True,
            "same_logical_connectivity": True,
            "changed_logical_cells": [],
            "changed_logical_nets": [],
        },
        "changed_objects": changed_objects,
        "vivado_repair_scope": repair_scope,
        "proof_stages": {
            "pre_apply_admission": {
                "stage": "pre_apply_admission",
                "status": "passed",
            },
            "apply_revalidation": {
                "stage": "apply_revalidation",
                "status": "passed",
            },
            "post_apply_physical_move": {
                "stage": "post_apply_physical_move",
                "status": "passed",
            },
            "physical_repair": {
                "stage": "physical_repair",
                "status": "pending_vivado",
            },
        },
        "final_signoff_authority": {
            "authority": "vivado_promotion_gate_contest_fmax_route_hold_pulse_equivalence",
            "equivalence_mode": "EXACT_LOGICAL_HASH",
            "status": "pending_vivado_signoff",
        },
    }
    proof["proof_digest"] = detour_move_proof_payload_digest(proof)
    return {
        "status": "ok",
        "candidate_dcp_path": str(candidate),
        "source_checkpoint_identity": source_identity,
        "candidate_checkpoint_identity": candidate_identity,
        "movement_plan": plan,
        "changed_objects": changed_objects,
        "repair_scope": repair_scope,
        "movement_proof": proof,
        "plan_digest": plan["plan_digest"],
        "scope_digest": plan["scope_digest"],
    }


def clustered_replication_params():
    return {
        "allowed_replication_types": [
            "ff_driver_fanout_replication_v1",
            "lut_cell_replication_v1",
            "equivalent_driver_rewire_v1",
            "short_cone_replication_v1",
        ],
        "max_candidate_objects": 12,
        "max_paths_scanned": 12,
        "max_candidate_sinks": 48,
        "max_sink_groups": 2,
        "max_replicas": 1,
        "max_cone_cells": 4,
        "max_cone_depth": 2,
        "max_changed_cells": 6,
        "max_changed_nets": 8,
        "placement_search_radius_tiles": 12,
        "cluster_policy": "timing_region_balanced_v1",
        "planning_root_generation_policy": "vivado_path_1_only_v1",
        "only_use_empty_sites": True,
        "repair_mode": "targeted_nets_delay",
        "timeout_sec": 180,
        "timing_estimate_enabled": True,
        "timing_estimate_use_for_pruning": False,
        "timing_estimate_strong_unfavorable_margin_ps": 150.0,
        "timing_estimate_max_boundary_to_output_ratio": 1.5,
        "timing_estimate_geometry_slack_ratio": 0.10,
        "clustered_sandbox_enabled": False,
        "clustered_sandbox_worker_count": 1,
        "clustered_sandbox_global_candidate_cap": 11,
        "clustered_sandbox_probe_budget": 512,
        "clustered_sandbox_close_relief_ratio": 0.90,
        "clustered_sandbox_safer_destination_relief_ratio": 0.75,
        "lut_min_moved_sink_fraction": 0.05,
        "lut_min_moved_sinks_per_replica": 2,
        "lut_boundary_benefit_gate_mode": "timing_prune_only",
        "ff_green_fanout_threshold": 4,
        "ff_model_eligible_min_fanout": 2,
        "ff_large_fanout_benefit_gate_mode": "timing_prune_only",
        "ff_placement_frontier_cap_per_partition": 4,
        "short_cone_benefit_gate_mode": "timing_prune_only",
        "short_cone_min_marginal_benefit_per_replica": 0.01,
        "timing_estimate_pruning_mode": "strong_only",
        "load_relief_path_impact_enabled": True,
        "load_relief_min_route_span_reduction": 0.02,
        "load_relief_min_fanout_drop": 1,
        "load_relief_min_moved_branch_outlier_score": 0.20,
        "load_relief_requires_timing_model": False,
        "short_cone_model_positive_cap_bump_enabled": False,
        "short_cone_model_positive_cap_bump_max_extra_replicas": 1,
        "short_cone_model_positive_cap_bump_min_benefit_ps": 50.0,
        "short_cone_model_positive_cap_bump_max_candidates": 1,
    }


def complete_clustered_replication_plan():
    plan = {
        "schema_version": 1,
        "recipe": "clustered_replication",
        "recipe_version": "clustered-replication-v1",
        "planner_algorithm": "clustered_replication_v1",
        "certificate_kind": "clustered_replication_v1",
        "action_id": "replicate.clustered.small",
        "preset_ref": "replicate.clustered.small",
        "normalized_action_params": clustered_replication_params(),
        "selected_planner_caps": clustered_replication_params(),
        "source_checkpoint_identity": {
            "path": "best.dcp",
            "byte_count": 12,
            "sha256": "a" * 64,
        },
        "selected_object": {
            "source_object_kind": "ff",
            "logical_name": "u_src_reg",
            "source_net": "hot_net",
            "driver_pin": "u_src_reg/Q",
        },
        "replication_type": "ff_driver_fanout_replication_v1",
        "sink_clusters": [
            {"cluster_id": "original", "sink_pins": ["a/D"]},
            {"cluster_id": "replica_0", "sink_pins": ["b/D"]},
        ],
        "selected_replica_count": 1,
        "selected_sink_group_count": 2,
        "placement_targets": [
            {"replica_id": "replica_0", "site": "SLICE_X10Y20", "bel": "AFF"}
        ],
        "partition_evidence": {
            "original_sink_pins": ["a/D", "b/D"],
            "sink_partition": {"original": ["a/D"], "replica_0": ["b/D"]},
        },
        "reason_tags": ["fanout_cluster", "sink_separability"],
        "scope_digest": "replication-scope-sha256:" + "b" * 64,
    }
    plan["plan_digest"] = clustered_replication_plan_payload_digest(plan)
    return plan


def _refresh_plan_digest(plan: dict) -> None:
    plan["plan_digest"] = clustered_replication_plan_payload_digest(plan)


def complete_clustered_replication_apply_response(candidate_path: str | Path):
    candidate = Path(candidate_path)
    source = candidate.parent / "best.dcp"
    if not source.exists():
        source.write_text("source", encoding="utf-8")
    identity = fingerprint_checkpoint(candidate)
    certificate = replication_certificate(
        source,
        candidate,
        candidate_id="0001_replicate-clustered-small",
        iteration=1,
        action_id="replicate.clustered.small",
    )
    return {
        "status": "ok",
        "candidate_dcp_path": str(candidate),
        "source_checkpoint_identity": fingerprint_checkpoint(source).to_dict(),
        "candidate_checkpoint_identity": identity.to_dict(),
        "replication_plan": complete_clustered_replication_plan(),
        "replication_certificate": certificate,
        "repair_scope": {
            "mode": "targeted_nets_delay",
            "net_names": ["hot_net", "hot_net_replica_0"],
            "cell_names": ["u_src_reg_replica_0"],
            "pin_names": [],
        },
        "changed_objects": {
            "logical_cells": ["u_src_reg_replica_0"],
            "logical_nets": ["hot_net", "hot_net_replica_0"],
            "physical_cells": ["u_src_reg_replica_0"],
            "physical_nets": ["hot_net", "hot_net_replica_0"],
            "site_instances": ["SLICE_X10Y20"],
        },
    }


def contest_paths():
    return (
        ContestCriticalPath(
            path_index=1,
            slack_ns=-0.1,
            requirement_ns=4.0,
            datapath_delay_ns=4.1,
            net_delay_ns=2.6,
            logic_delay_ns=1.5,
            logic_levels=3,
            group="clk_fpl26contest",
            startpoint_pin="a/C",
            endpoint_pin="b/D",
            pins=("a/Q", "b/D"),
            cells=("a", "b"),
            nets=("a_to_b",),
            net_source_pins=("a/Q",),
            net_sink_pins=("b/D",),
        ),
    )


def path_group_branch_request_payload():
    return {
        "schema_version": "path_group_branch_extraction_request_v1",
        "checkpoint": {
            "path": "C:/work/design.dcp",
            "byte_count": 12,
            "sha256": "a" * 64,
        },
        "requested_seed_path_count": 1,
        "seed_paths": [
            {
                "path_id": "seed_path_0001",
                "path_rank": 1,
                "slack_ns": -0.25,
                "timing_startpoint_pin": "top/src/C",
                "timing_endpoint_pin": "top/dst/D",
                "ordered_pins": ["top/src/C", "top/src/Q", "top/dst/D"],
            }
        ],
        "limits": {
            "max_net_pips_for_branch_extraction": 4096,
            "max_branch_walk_pips": 1024,
        },
    }


def complete_path_group_branch_report(request_payload):
    return {
        "schema_version": PATH_GROUP_BRANCH_EXTRACTION_SCHEMA,
        "status": "ok",
        "source": PATH_GROUP_BRANCH_EXTRACTION_SOURCE,
        "checkpoint_identity": dict(request_payload["checkpoint"]),
        "requested_seed_path_count": request_payload["requested_seed_path_count"],
        "requested_segment_count": 1,
        "resolved_segment_count": 1,
        "unresolved_segment_count": 0,
        "segments": [
            {
                "path_id": "seed_path_0001",
                "path_rank": 1,
                "segment_index": 0,
                "net_name": "net_a",
                "source_pin": "top/src/Q",
                "sink_pin": "top/dst/D",
                "branch_status": "resolved",
                "pip_names": ["INT_X1Y2:3->4"],
                "node_names": ["INT_X1Y2:sink", "INT_X1Y2:source"],
                "branch_pip_count": 1,
                "branch_node_count": 2,
                "net_pip_count": 4,
            }
        ],
        "cache_metrics": {
            "route_map_cache_hits": 0,
            "route_map_cache_misses": 1,
            "branch_cache_hits": 0,
            "branch_cache_misses": 1,
            "pips_inspected": 4,
            "max_branch_length": 1,
            "analysis_cache_cell_lookup_hits": 0,
            "analysis_cache_cell_lookup_misses": 0,
            "analysis_cache_net_lookup_hits": 0,
            "analysis_cache_net_lookup_misses": 1,
            "analysis_cache_routed_net_graph_hits": 0,
            "analysis_cache_routed_net_graph_misses": 1,
            "analysis_cache_branch_geometry_hits": 0,
            "analysis_cache_branch_geometry_misses": 1,
        },
        "limits": dict(request_payload["limits"]),
    }


def complete_route_pressure_features_report(checkpoint: CheckpointIdentity):
    summary = {
        "source": "routed_dcp",
        "computed": True,
        "definition": "Post-route routed-resource usage proxy; not Vivado congestion.",
        "scope": "full_routed_dcp",
        "route_pressure_mode": "full_design",
        "status": "computed",
        "cache_status": "computed",
        "cache_lookup_status": "miss",
        "cache_reused": False,
        "cache_key": {
            "checkpoint_path": str(checkpoint.path),
            "checkpoint_byte_count": checkpoint.byte_count,
            "checkpoint_sha256_prefix": checkpoint.sha256[:16],
            "window_size_tiles": [5, 7],
            "max_route_pressure_regions": 25,
            "route_pressure_mode": "full_design",
        },
        "total_nets_visited": 12,
        "routed_nets_with_pips": 8,
        "routed_pips_considered": 44,
        "skipped_pips_without_tile": 0,
        "candidate_window_count": 9,
        "max_route_pressure_regions": 25,
        "window_size_tiles": [5, 7],
        "top_pressure_regions": [
            {
                "region_id": "rw_pressure_0",
                "bbox_tiles": {"xmin": 1, "xmax": 5, "ymin": 2, "ymax": 8},
                "used_pips_in_window": 11,
                "unique_nets_crossing_window": 4,
            }
        ],
    }
    return {
        "schema_version": "rapidwright_route_pressure_features_v1",
        "source": "routed_dcp",
        "checkpoint_identity": checkpoint.to_dict(),
        "rapidwright_routing_pressure_summary": summary,
        "route_pressure_diagnostics": {
            "source": summary["source"],
            "definition": summary["definition"],
            "scope": summary["scope"],
            "route_pressure_mode": summary["route_pressure_mode"],
            "status": summary["status"],
            "cache_status": summary["cache_status"],
            "cache_lookup_status": summary["cache_lookup_status"],
            "cache_reused": summary["cache_reused"],
            "cache_key": summary["cache_key"],
            "net_policy": "all routed nets with PIPs from loaded DCP; clock and static nets included",
            "window_size_tiles": summary["window_size_tiles"],
            "total_nets_visited": summary["total_nets_visited"],
            "routed_nets_with_pips": summary["routed_nets_with_pips"],
            "routed_pips_considered": summary["routed_pips_considered"],
            "skipped_pips_without_tile": summary["skipped_pips_without_tile"],
            "candidate_window_count": summary["candidate_window_count"],
            "emitted_region_count": len(summary["top_pressure_regions"]),
        },
    }


def complete_design_size_features_report(checkpoint: CheckpointIdentity):
    return {
        "schema_version": "rapidwright_design_size_features_v2",
        "checkpoint_identity": checkpoint.to_dict(),
        "cell_count": 120,
        "net_count": 180,
        "used": {
            "lut": 45,
            "ff": 60,
            "bram": 8,
            "dsp": 12,
            "uram": 0,
        },
        "utilization_fraction": {
            "lut": 0.8459,
            "ff": 0.5639,
            "bram": 0.5714,
            "dsp": 0.5455,
            "uram": None,
        },
    }


@contextmanager
def _workspace_tempdir():
    root = Path(__file__).resolve().parent / "_tmp_rw_worker_client"
    root.mkdir(parents=True, exist_ok=True)
    path = root / uuid.uuid4().hex
    path.mkdir()
    try:
        yield str(path)
    finally:
        shutil.rmtree(path, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
