from __future__ import annotations

import shutil
import subprocess
import unittest
import uuid
import sysconfig
import json
import os
from pathlib import Path

from fpl26_agent.sessions.rw_worker_client import RwWorkerClient, RwWorkerClientError
from fpl26_agent.config import load_config
from fpl26_agent.controller import build_rw_worker_client
from fpl26_agent.recipes.detour_local_move import detour_move_plan_payload_digest


REPO_ROOT = Path(__file__).resolve().parents[2]
JAVA_SOURCE_ROOT = REPO_ROOT / "java" / "rw_worker" / "src" / "main" / "java"
WORK_ROOT = REPO_ROOT / "tests" / "integration" / "work"


@unittest.skipIf(shutil.which("javac") is None or shutil.which("java") is None, "Java toolchain not available")
class RwWorkerLifecycleIntegrationTests(unittest.TestCase):
    def test_worker_start_health_check_and_shutdown(self) -> None:
        WORK_ROOT.mkdir(parents=True, exist_ok=True)
        tmp = WORK_ROOT / f"fpl26_rw_worker_{uuid.uuid4().hex}"
        classes_dir = tmp / "classes"
        classes_dir.mkdir(parents=True)
        try:
            compile_worker(classes_dir)

            client = RwWorkerClient(
                classpath=[classes_dir, find_rapidwright_jar()],
                jvm_args=[f"-Duser.home={tmp.as_posix()}"],
                env={"APPDATA": str(tmp), "LOCALAPPDATA": str(tmp)},
                startup_timeout_sec=5,
                request_timeout_sec=5,
                project_root=REPO_ROOT,
            )
            client.start()
            process = client._process
            try:
                response = client.health_check()
                self.assertEqual(response.result["status"], "ok")
                self.assertEqual(response.result["protocol"], "stdio-json-v1")
                self.assertIsNotNone(process)
                self.assertIsNone(process.poll())
            finally:
                client.close()

            self.assertIsNotNone(process)
            self.assertIsNotNone(process.poll())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_default_config_launches_real_worker_when_compiled(self) -> None:
        WORK_ROOT.mkdir(parents=True, exist_ok=True)
        default_classes = REPO_ROOT / "java" / "rw_worker" / "build" / "classes" / "java" / "main"
        default_classes.mkdir(parents=True, exist_ok=True)
        compile_worker(default_classes)

        config = load_config()
        home = WORK_ROOT / "rw_worker_default_home"
        home.mkdir(parents=True, exist_ok=True)
        client = build_rw_worker_client(config)
        client.jvm_args.append(f"-Duser.home={home.as_posix()}")
        client.env.update(
            {
                "APPDATA": str(home),
                "LOCALAPPDATA": str(home),
            }
        )
        client.start()
        try:
            self.assertEqual(client.health_check().result["status"], "ok")
        finally:
            client.close()

    def test_worker_start_failure_surfaces_cleanly(self) -> None:
        client = RwWorkerClient(
            java_executable="java",
            classpath=Path("missing-classes"),
            startup_timeout_sec=1,
            request_timeout_sec=1,
            project_root=REPO_ROOT,
        )

        with self.assertRaises((RwWorkerClientError, TimeoutError)):
            client.start()

    def test_worker_rejects_schema_mismatch_and_missing_params(self) -> None:
        WORK_ROOT.mkdir(parents=True, exist_ok=True)
        tmp = WORK_ROOT / f"fpl26_rw_worker_bad_request_{uuid.uuid4().hex}"
        classes_dir = tmp / "classes"
        classes_dir.mkdir(parents=True)
        process: subprocess.Popen[str] | None = None
        try:
            compile_worker(classes_dir)
            classpath = os.pathsep.join([str(classes_dir), str(find_rapidwright_jar())])
            process = subprocess.Popen(
                ["java", f"-Duser.home={tmp.as_posix()}", "-cp", classpath, "com.fpl26.rw.RwWorkerServer"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env={**os.environ, "APPDATA": str(tmp), "LOCALAPPDATA": str(tmp)},
            )
            assert process.stdin is not None
            assert process.stdout is not None

            process.stdin.write(
                json.dumps({"schema_version": 99, "id": "bad-schema", "method": "health", "params": {}})
                + "\n"
            )
            process.stdin.write(
                json.dumps({"schema_version": 1, "id": "missing-params", "method": "health"}) + "\n"
            )
            process.stdin.write(
                json.dumps({"schema_version": 1, "id": "shutdown", "method": "shutdown", "params": {}})
                + "\n"
            )
            process.stdin.flush()

            bad_schema = json.loads(process.stdout.readline())
            missing_params = json.loads(process.stdout.readline())
            shutdown = json.loads(process.stdout.readline())

            self.assertFalse(bad_schema["ok"])
            self.assertIn("schema_version", bad_schema["error"])
            self.assertFalse(missing_params["ok"])
            self.assertIn("params", missing_params["error"])
            self.assertTrue(shutdown["ok"])
        finally:
            if process is not None:
                if process.poll() is None:
                    process.kill()
                process.wait(timeout=5)
                if process.stdin is not None:
                    process.stdin.close()
                if process.stdout is not None:
                    process.stdout.close()
                if process.stderr is not None:
                    process.stderr.close()
            shutil.rmtree(tmp, ignore_errors=True)

    def test_detour_move_plan_endpoint_rejects_missing_identity_and_bad_params(self) -> None:
        WORK_ROOT.mkdir(parents=True, exist_ok=True)
        tmp = WORK_ROOT / f"fpl26_rw_worker_detour_plan_{uuid.uuid4().hex}"
        classes_dir = tmp / "classes"
        classes_dir.mkdir(parents=True)
        process: subprocess.Popen[str] | None = None
        try:
            compile_worker(classes_dir)
            classpath = os.pathsep.join([str(classes_dir), str(find_rapidwright_jar())])
            process = subprocess.Popen(
                ["java", f"-Duser.home={tmp.as_posix()}", "-cp", classpath, "com.fpl26.rw.RwWorkerServer"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env={**os.environ, "APPDATA": str(tmp), "LOCALAPPDATA": str(tmp)},
            )
            assert process.stdin is not None
            assert process.stdout is not None

            process.stdin.write(
                json.dumps(
                    {
                        "schema_version": 1,
                        "id": "missing-identity",
                        "method": "detour_move_plan",
                        "params": {
                            "action_id": "move.detour_guided",
                            "action_params": detour_move_params(),
                            "contest_critical_paths": [contest_path()],
                            "feature_snapshot": {"max_detour_ratio": 3.2},
                        },
                    }
                )
                + "\n"
            )
            bad_params = detour_move_params()
            bad_params["repair_mode"] = "global_route"
            process.stdin.write(
                json.dumps(
                    {
                        "schema_version": 1,
                        "id": "bad-params",
                        "method": "detour_move_plan",
                        "params": {
                            "action_id": "move.detour_guided",
                            "action_params": bad_params,
                            "source_checkpoint_identity": {
                                "path": "best.dcp",
                                "byte_count": 12,
                                "sha256": "a" * 64,
                            },
                            "contest_critical_paths": [contest_path()],
                            "feature_snapshot": {"max_detour_ratio": 3.2},
                        },
                    }
                )
                + "\n"
            )
            over_cap_params = detour_move_params()
            over_cap_params["search_radius_tiles"] = 17
            process.stdin.write(
                json.dumps(
                    {
                        "schema_version": 1,
                        "id": "over-cap-params",
                        "method": "detour_move_plan",
                        "params": {
                            "action_id": "move.detour_guided",
                            "action_params": over_cap_params,
                            "source_checkpoint_identity": {
                                "path": "best.dcp",
                                "byte_count": 12,
                                "sha256": "a" * 64,
                            },
                            "contest_critical_paths": [contest_path()],
                            "feature_snapshot": {"max_detour_ratio": 3.2},
                        },
                    }
                )
                + "\n"
            )
            fractional_plan_params = detour_move_params()
            fractional_plan_params["max_candidate_cells"] = 12.9
            process.stdin.write(
                json.dumps(
                    {
                        "schema_version": 1,
                        "id": "fractional-plan-action-param",
                        "method": "detour_move_plan",
                        "params": {
                            "action_id": "move.detour_guided",
                            "action_params": fractional_plan_params,
                            "source_checkpoint_identity": {
                                "path": "best.dcp",
                                "byte_count": 12,
                                "sha256": "a" * 64,
                            },
                            "contest_critical_paths": [contest_path()],
                            "feature_snapshot": detour_feature_snapshot(),
                        },
                    }
                )
                + "\n"
            )
            process.stdin.write(
                json.dumps(
                    {
                        "schema_version": 1,
                        "id": "fractional-plan-source-byte-count",
                        "method": "detour_move_plan",
                        "params": {
                            "action_id": "move.detour_guided",
                            "action_params": detour_move_params(),
                            "source_checkpoint_identity": {
                                "path": "best.dcp",
                                "byte_count": 12.9,
                                "sha256": "a" * 64,
                            },
                            "contest_critical_paths": [contest_path()],
                            "feature_snapshot": detour_feature_snapshot(),
                        },
                    }
                )
                + "\n"
            )
            process.stdin.write(
                json.dumps(
                    {
                        "schema_version": 1,
                        "id": "empty-feature-snapshot",
                        "method": "detour_move_plan",
                        "params": {
                            "action_id": "move.detour_guided",
                            "action_params": detour_move_params(),
                            "source_checkpoint_identity": {
                                "path": "best.dcp",
                                "byte_count": 12,
                                "sha256": "a" * 64,
                            },
                            "contest_critical_paths": [contest_path()],
                            "feature_snapshot": {},
                        },
                    }
                )
                + "\n"
            )
            process.stdin.write(
                json.dumps(
                    {
                        "schema_version": 1,
                        "id": "stale-feature-snapshot",
                        "method": "detour_move_plan",
                        "params": {
                            "action_id": "move.detour_guided",
                            "action_params": detour_move_params(),
                            "source_checkpoint_identity": {
                                "path": "best.dcp",
                                "byte_count": 12,
                                "sha256": "a" * 64,
                            },
                            "contest_critical_paths": [contest_path()],
                            "feature_snapshot": {
                                **detour_feature_snapshot(),
                                "checkpoint_sha256": "b" * 64,
                            },
                        },
                    }
                )
                + "\n"
            )
            process.stdin.write(
                json.dumps(
                    {
                        "schema_version": 1,
                        "id": "partial-feature-snapshot",
                        "method": "detour_move_plan",
                        "params": {
                            "action_id": "move.detour_guided",
                            "action_params": detour_move_params(),
                            "source_checkpoint_identity": {
                                "path": "best.dcp",
                                "byte_count": 12,
                                "sha256": "a" * 64,
                            },
                            "contest_critical_paths": [contest_path()],
                            "feature_snapshot": {"foo": 1},
                        },
                    }
                )
                + "\n"
            )
            process.stdin.write(
                json.dumps(
                    {
                        "schema_version": 1,
                        "id": "fractional-integer-feature-snapshot",
                        "method": "detour_move_plan",
                        "params": {
                            "action_id": "move.detour_guided",
                            "action_params": detour_move_params(),
                            "source_checkpoint_identity": {
                                "path": "best.dcp",
                                "byte_count": 12,
                                "sha256": "a" * 64,
                            },
                            "contest_critical_paths": [contest_path()],
                            "feature_snapshot": {
                                **detour_feature_snapshot(),
                                "lut_count": 10.5,
                            },
                        },
                    }
                )
                + "\n"
            )
            process.stdin.write(
                json.dumps(
                    {
                        "schema_version": 1,
                        "id": "fractional-schema-version-feature-snapshot",
                        "method": "detour_move_plan",
                        "params": {
                            "action_id": "move.detour_guided",
                            "action_params": detour_move_params(),
                            "source_checkpoint_identity": {
                                "path": "best.dcp",
                                "byte_count": 12,
                                "sha256": "a" * 64,
                            },
                            "contest_critical_paths": [contest_path()],
                            "feature_snapshot": {
                                **detour_feature_snapshot(),
                                "schema_version": 1.5,
                            },
                        },
                    }
                )
                + "\n"
            )
            process.stdin.write(
                json.dumps(
                    {
                        "schema_version": 1,
                        "id": "malformed-contest-feature-snapshot",
                        "method": "detour_move_plan",
                        "params": {
                            "action_id": "move.detour_guided",
                            "action_params": detour_move_params(),
                            "source_checkpoint_identity": {
                                "path": "best.dcp",
                                "byte_count": 12,
                                "sha256": "a" * 64,
                            },
                            "contest_critical_paths": [contest_path()],
                            "feature_snapshot": {
                                **detour_feature_snapshot(),
                                "contest": {"clock_name": "clk_fpl26contest"},
                            },
                        },
                    }
                )
                + "\n"
            )
            process.stdin.write(
                json.dumps(
                    {
                        "schema_version": 1,
                        "id": "invalid-block-mix-feature-snapshot",
                        "method": "detour_move_plan",
                        "params": {
                            "action_id": "move.detour_guided",
                            "action_params": detour_move_params(),
                            "source_checkpoint_identity": {
                                "path": "best.dcp",
                                "byte_count": 12,
                                "sha256": "a" * 64,
                            },
                            "contest_critical_paths": [contest_path()],
                            "feature_snapshot": {
                                **detour_feature_snapshot(),
                                "block_endpoint_mix": {"lut": 1.1},
                            },
                        },
                    }
                )
                + "\n"
            )
            process.stdin.write(
                json.dumps(
                    {
                        "schema_version": 1,
                        "id": "valid-feature-snapshot",
                        "method": "detour_move_plan",
                        "params": {
                            "action_id": "move.detour_guided",
                            "action_params": detour_move_params(),
                            "source_checkpoint_identity": {
                                "path": "best.dcp",
                                "byte_count": 12,
                                "sha256": "a" * 64,
                            },
                            "contest_critical_paths": [contest_path()],
                            "feature_snapshot": detour_feature_snapshot(),
                        },
                    }
                )
                + "\n"
            )
            process.stdin.write(
                json.dumps(
                    {
                        "schema_version": 1,
                        "id": "unsafe-detour-apply-candidate-path",
                        "method": "detour_move_apply",
                        "params": {
                            "candidate_dcp_path": "official_output.dcp",
                            "action_id": "move.detour_guided",
                            "action_params": detour_move_params(),
                            "source_checkpoint_identity": {
                                "path": "best.dcp",
                                "byte_count": 12,
                                "sha256": "a" * 64,
                            },
                            "plan_digest": minimal_detour_apply_plan()["plan_digest"],
                            "movement_plan": minimal_detour_apply_plan(),
                            "candidate_id": "0001_move-detour-guided",
                            "iteration": 1,
                        },
                    }
                )
                + "\n"
            )
            fractional_apply_params = detour_move_params()
            fractional_apply_params["max_candidate_cells"] = 12.9
            apply_plan = minimal_detour_apply_plan()
            process.stdin.write(
                json.dumps(
                    {
                        "schema_version": 1,
                        "id": "fractional-apply-action-param",
                        "method": "detour_move_apply",
                        "params": {
                            "candidate_dcp_path": "candidate.dcp",
                            "action_id": "move.detour_guided",
                            "action_params": fractional_apply_params,
                            "source_checkpoint_identity": {
                                "path": "best.dcp",
                                "byte_count": 12,
                                "sha256": "a" * 64,
                            },
                            "plan_digest": apply_plan["plan_digest"],
                            "movement_plan": apply_plan,
                            "candidate_id": "0002_move-detour-guided",
                            "iteration": 1,
                        },
                    }
                )
                + "\n"
            )
            process.stdin.write(
                json.dumps(
                    {
                        "schema_version": 1,
                        "id": "fractional-apply-source-byte-count",
                        "method": "detour_move_apply",
                        "params": {
                            "candidate_dcp_path": "candidate.dcp",
                            "action_id": "move.detour_guided",
                            "action_params": detour_move_params(),
                            "source_checkpoint_identity": {
                                "path": "best.dcp",
                                "byte_count": 12.9,
                                "sha256": "a" * 64,
                            },
                            "plan_digest": apply_plan["plan_digest"],
                            "movement_plan": apply_plan,
                            "candidate_id": "0003_move-detour-guided",
                            "iteration": 1,
                        },
                    }
                )
                + "\n"
            )
            embedded_fractional_identity_plan = minimal_detour_apply_plan_with_source_identity(
                byte_count=12.9
            )
            process.stdin.write(
                json.dumps(
                    {
                        "schema_version": 1,
                        "id": "fractional-embedded-plan-source-byte-count",
                        "method": "detour_move_apply",
                        "params": {
                            "candidate_dcp_path": "candidate.dcp",
                            "action_id": "move.detour_guided",
                            "action_params": detour_move_params(),
                            "source_checkpoint_identity": {
                                "path": "best.dcp",
                                "byte_count": 12,
                                "sha256": "a" * 64,
                            },
                            "plan_digest": embedded_fractional_identity_plan["plan_digest"],
                            "movement_plan": embedded_fractional_identity_plan,
                            "candidate_id": "0004_move-detour-guided",
                            "iteration": 1,
                        },
                    }
                )
                + "\n"
            )
            process.stdin.write(
                json.dumps({"schema_version": 1, "id": "shutdown", "method": "shutdown", "params": {}})
                + "\n"
            )
            process.stdin.flush()

            missing_identity = json.loads(process.stdout.readline())
            bad_params_response = json.loads(process.stdout.readline())
            over_cap_response = json.loads(process.stdout.readline())
            fractional_plan_params_response = json.loads(process.stdout.readline())
            fractional_plan_source_byte_count_response = json.loads(process.stdout.readline())
            empty_feature_response = json.loads(process.stdout.readline())
            stale_feature_response = json.loads(process.stdout.readline())
            partial_feature_response = json.loads(process.stdout.readline())
            fractional_integer_response = json.loads(process.stdout.readline())
            fractional_schema_version_response = json.loads(process.stdout.readline())
            malformed_contest_response = json.loads(process.stdout.readline())
            invalid_block_mix_response = json.loads(process.stdout.readline())
            valid_feature_response = json.loads(process.stdout.readline())
            unsafe_apply_response = json.loads(process.stdout.readline())
            fractional_apply_params_response = json.loads(process.stdout.readline())
            fractional_apply_source_byte_count_response = json.loads(process.stdout.readline())
            fractional_embedded_source_byte_count_response = json.loads(process.stdout.readline())
            shutdown = json.loads(process.stdout.readline())

            self.assertFalse(missing_identity["ok"])
            self.assertIn("source_checkpoint_identity", missing_identity["error"])
            self.assertTrue(bad_params_response["ok"])
            self.assertEqual(bad_params_response["result"]["status"], "error")
            self.assertEqual(
                bad_params_response["result"]["rejection_reason"],
                "invalid_detour_move_repair_mode",
            )
            self.assertTrue(over_cap_response["ok"])
            self.assertEqual(over_cap_response["result"]["status"], "error")
            self.assertEqual(
                over_cap_response["result"]["rejection_reason"],
                "detour_move_hard_cap_exceeded",
            )
            self.assertTrue(fractional_plan_params_response["ok"])
            self.assertEqual(fractional_plan_params_response["result"]["status"], "error")
            self.assertEqual(
                fractional_plan_params_response["result"]["rejection_reason"],
                "unsupported_detour_move_param",
            )
            self.assertTrue(fractional_plan_source_byte_count_response["ok"])
            self.assertEqual(
                fractional_plan_source_byte_count_response["result"]["status"],
                "error",
            )
            self.assertEqual(
                fractional_plan_source_byte_count_response["result"]["rejection_reason"],
                "rapidwright_checkpoint_identity_mismatch",
            )
            self.assertIn(
                "byte_count",
                fractional_plan_source_byte_count_response["result"]["message"],
            )
            self.assertTrue(empty_feature_response["ok"])
            self.assertEqual(empty_feature_response["result"]["status"], "error")
            self.assertEqual(
                empty_feature_response["result"]["rejection_reason"],
                "detour_move_feature_snapshot_required",
            )
            self.assertTrue(stale_feature_response["ok"])
            self.assertEqual(stale_feature_response["result"]["status"], "error")
            self.assertEqual(
                stale_feature_response["result"]["rejection_reason"],
                "detour_move_feature_snapshot_stale",
            )
            self.assertTrue(partial_feature_response["ok"])
            self.assertEqual(partial_feature_response["result"]["status"], "error")
            self.assertEqual(
                partial_feature_response["result"]["rejection_reason"],
                "detour_move_feature_snapshot_invalid",
            )
            for response in (
                fractional_integer_response,
                fractional_schema_version_response,
                malformed_contest_response,
                invalid_block_mix_response,
            ):
                with self.subTest(response=response["id"]):
                    self.assertTrue(response["ok"])
                    self.assertEqual(response["result"]["status"], "error")
                    self.assertEqual(
                        response["result"]["rejection_reason"],
                        "detour_move_feature_snapshot_invalid",
                    )
            self.assertTrue(valid_feature_response["ok"])
            self.assertEqual(valid_feature_response["result"]["status"], "error")
            self.assertEqual(
                valid_feature_response["result"]["rejection_reason"],
                "rapidwright_checkpoint_identity_mismatch",
            )
            self.assertTrue(unsafe_apply_response["ok"])
            self.assertEqual(unsafe_apply_response["result"]["status"], "error")
            self.assertEqual(
                unsafe_apply_response["result"]["rejection_reason"],
                "detour_move_candidate_path_unsafe",
            )
            self.assertTrue(fractional_apply_params_response["ok"])
            self.assertEqual(fractional_apply_params_response["result"]["status"], "error")
            self.assertEqual(
                fractional_apply_params_response["result"]["rejection_reason"],
                "unsupported_detour_move_param",
            )
            self.assertTrue(fractional_apply_source_byte_count_response["ok"])
            self.assertEqual(
                fractional_apply_source_byte_count_response["result"]["status"],
                "error",
            )
            self.assertEqual(
                fractional_apply_source_byte_count_response["result"]["rejection_reason"],
                "rapidwright_checkpoint_identity_mismatch",
            )
            self.assertIn(
                "byte_count",
                fractional_apply_source_byte_count_response["result"]["message"],
            )
            self.assertTrue(fractional_embedded_source_byte_count_response["ok"])
            self.assertEqual(
                fractional_embedded_source_byte_count_response["result"]["status"],
                "error",
            )
            self.assertEqual(
                fractional_embedded_source_byte_count_response["result"]["rejection_reason"],
                "invalid_detour_move_plan",
            )
            self.assertIn(
                "byte_count",
                fractional_embedded_source_byte_count_response["result"]["message"],
            )
            self.assertTrue(shutdown["ok"])
        finally:
            if process is not None:
                if process.poll() is None:
                    process.kill()
                process.wait(timeout=5)
                if process.stdin is not None:
                    process.stdin.close()
                if process.stdout is not None:
                    process.stdout.close()
                if process.stderr is not None:
                    process.stderr.close()
            shutil.rmtree(tmp, ignore_errors=True)


def compile_worker(classes_dir: Path) -> None:
    sources = [str(path) for path in JAVA_SOURCE_ROOT.rglob("*.java")]
    rapidwright_jar = find_rapidwright_jar()
    subprocess.run(
        ["javac", "-cp", str(rapidwright_jar), "-d", str(classes_dir), *sources],
        check=True,
        text=True,
        capture_output=True,
    )


def find_rapidwright_jar() -> Path:
    candidates: list[Path] = []
    site_packages = sysconfig.get_paths().get("purelib")
    if site_packages:
        candidates.extend(Path(site_packages).glob("rapidwright/rapidwright-*-standalone-*.jar"))
    candidates.extend(Path("C:/Users/emiel/AppData/Local/Programs/Python/Python313/Lib/site-packages").glob(
        "rapidwright/rapidwright-*-standalone-*.jar"
    ))
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    raise unittest.SkipTest("RapidWright standalone jar not available")


def detour_move_params() -> dict[str, object]:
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


def minimal_detour_apply_plan() -> dict[str, object]:
    plan: dict[str, object] = {"plan_kind": "detour_local_move_v1"}
    plan["plan_digest"] = detour_move_plan_payload_digest(plan)
    return plan


def minimal_detour_apply_plan_with_source_identity(*, byte_count: object) -> dict[str, object]:
    plan: dict[str, object] = {
        "plan_kind": "detour_local_move_v1",
        "action_id": "move.detour_guided",
        "scope_digest": "detour-move-scope-sha256:" + "0" * 64,
        "source_checkpoint_identity": {
            "path": "best.dcp",
            "byte_count": byte_count,
            "sha256": "a" * 64,
        },
    }
    plan["plan_digest"] = detour_move_plan_payload_digest(plan)
    return plan


def detour_feature_snapshot() -> dict[str, object]:
    return {
        "schema_version": 1,
        "benchmark_id": "integration",
        "design_scale": "small",
        "lut_count": 10,
        "ff_count": 20,
        "dsp_count": 1,
        "bram_count": 2,
        "uram_count": 0,
        "contest": {
            "clock_name": "clk_fpl26contest",
            "period_ns": 4.0,
            "wns_ns": -0.1,
            "fmax_mhz": 243.902439,
            "path_group": "clk_fpl26contest",
        },
        "net_delay_fraction_top20_mean": 0.6,
        "logic_delay_fraction_top20_mean": 0.4,
        "shared_net_count_top20": 3,
        "shared_cell_count_top20": 1,
        "max_shared_net_path_count": 2,
        "max_shared_cell_path_count": 1,
        "max_detour_ratio": 3.2,
        "mean_detour_ratio_top10": 1.2,
        "path_spread_tiles_mean": 10.0,
        "path_spread_tiles_max": 20.0,
        "critical_region_clb_site_headroom": 0.45,
        "fanout_hot_net_count": 1,
        "max_hot_net_fanout": 128,
        "fanout_cluster_score": 0.7,
        "fanout_cluster_score_max": 0.9,
        "congestion_score": 0.2,
        "clock_region_span_mean": 1.0,
        "hard_block_crossing_score": 0.0,
        "block_endpoint_mix": {"clb": 1.0},
        "hold_margin_min_ns": None,
        "route_fragility_score": 0.3,
        "pathology_guess": "detour_dominated",
        "pathology_confidence": 0.8,
    }


def contest_path() -> dict[str, object]:
    return {
        "path_index": 1,
        "slack_ns": -0.1,
        "requirement_ns": 4.0,
        "datapath_delay_ns": 4.1,
        "net_delay_ns": 2.6,
        "logic_delay_ns": 1.5,
        "logic_levels": 3,
        "group": "clk_fpl26contest",
        "startpoint_pin": "top/src_lut/I0",
        "endpoint_pin": "top/sink_ff/D",
        "pins": ["top/src_lut/O", "top/sink_ff/D"],
        "cells": ["top/src_lut", "top/sink_ff"],
        "nets": ["top/hot_detour_net"],
        "net_source_pins": ["top/src_lut/O"],
        "net_sink_pins": ["top/sink_ff/D"],
    }


if __name__ == "__main__":
    unittest.main()
