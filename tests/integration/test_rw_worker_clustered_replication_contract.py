from __future__ import annotations

import json
import os
import shutil
import subprocess
import unittest
import uuid
from pathlib import Path

from fpl26_agent.sessions.rw_worker_client import (
    RwWorkerClient,
    clustered_replication_plan_payload_digest,
)
from fpl26_agent.metrics.contest_clock import ContestCriticalPath

from tests.integration.test_rw_worker_lifecycle import (
    REPO_ROOT,
    WORK_ROOT,
    compile_worker,
    find_rapidwright_jar,
)


HARNESS_SOURCE = r"""
package com.fpl26.rw;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

public final class ClusteredReplicationContractHarness {
    private ClusteredReplicationContractHarness() {
    }

    public static void main(String[] args) throws Exception {
        if (args.length < 1) {
            throw new IllegalArgumentException("mode is required");
        }
        switch (args[0]) {
            case "apply":
                String requestJson = Files.readString(Path.of(args[1]));
                String response = new EditService(new DcpStore()).clusteredReplicationApply(requestJson);
                System.out.println("{" + response + "}");
                return;
            case "alternative-net-safety":
                String safety = EditService.equivalentAlternativeNetSafetyErrorFromFacts(
                    args[1],
                    args[2],
                    Boolean.parseBoolean(args[3]),
                    Boolean.parseBoolean(args[4]),
                    Boolean.parseBoolean(args[5]),
                    Boolean.parseBoolean(args[6])
                );
                System.out.println("{\"result\":\"" + JsonSupport.escape(safety == null ? "OK" : safety) + "\"}");
                return;
            case "short-cone-boundary-safety":
                String boundarySafety = EditService.unsafeShortConeBoundaryNetReasonFromFacts(
                    args[1],
                    args[2],
                    Boolean.parseBoolean(args[3]),
                    Boolean.parseBoolean(args[4]),
                    Boolean.parseBoolean(args[5]),
                    Integer.parseInt(args[6]),
                    Integer.parseInt(args[7])
                );
                System.out.println("{\"result\":\"" + JsonSupport.escape(boundarySafety == null ? "OK" : boundarySafety) + "\"}");
                return;
            case "planner-contract":
                String identityJson = "{\"path\":\"best.dcp\",\"byte_count\":12,\"sha256\":\""
                    + "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
                    + "\"}";
                String contract = EditService.replicationPlannerContractJson(
                    "replicate.clustered.small",
                    identityJson,
                    List.of("lut_cell_replication_v1", "equivalent_driver_rewire_v1", "short_cone_replication_v1"),
                    1
                );
                System.out.println(contract);
                return;
            case "short-cone-planner-behavior":
                String behaviorIdentityJson = "{\"path\":\"best.dcp\",\"byte_count\":12,\"sha256\":\""
                    + "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
                    + "\"}";
                String behaviorParamsJson = "{"
                    + "\"allowed_replication_types\":["
                    + "\"ff_driver_fanout_replication_v1\","
                    + "\"lut_cell_replication_v1\","
                    + "\"equivalent_driver_rewire_v1\","
                    + "\"short_cone_replication_v1\"],"
                    + "\"max_candidate_objects\":8,"
                    + "\"max_paths_scanned\":12,"
                    + "\"max_candidate_sinks\":4,"
                    + "\"max_sink_groups\":3,"
                    + "\"max_replicas\":1,"
                    + "\"max_cone_cells\":4,"
                    + "\"max_cone_depth\":3,"
                    + "\"max_changed_cells\":4,"
                    + "\"max_changed_nets\":6,"
                    + "\"placement_search_radius_tiles\":20,"
                    + "\"cluster_policy\":\"timing_region_balanced_v1\","
                    + "\"planning_root_generation_policy\":\"vivado_path_1_only_v1\","
                    + "\"only_use_empty_sites\":true,"
                    + "\"repair_mode\":\"targeted_nets_delay\","
                    + "\"timeout_sec\":120,"
                    + "\"timing_estimate_enabled\":true,"
                    + "\"timing_estimate_use_for_pruning\":false,"
                    + "\"timing_estimate_strong_unfavorable_margin_ps\":150.0,"
                    + "\"timing_estimate_max_boundary_to_output_ratio\":1.5,"
                    + "\"timing_estimate_geometry_slack_ratio\":0.10,"
                    + "\"clustered_sandbox_enabled\":false,"
                    + "\"clustered_sandbox_worker_count\":1,"
                    + "\"clustered_sandbox_global_candidate_cap\":5,"
                    + "\"clustered_sandbox_probe_budget\":512,"
                    + "\"clustered_sandbox_close_relief_ratio\":0.90,"
                    + "\"clustered_sandbox_safer_destination_relief_ratio\":0.75,"
                    + "\"lut_min_moved_sink_fraction\":0.05,"
                    + "\"lut_min_moved_sinks_per_replica\":2,"
                    + "\"lut_boundary_benefit_gate_mode\":\"timing_prune_only\","
                    + "\"ff_green_fanout_threshold\":4,"
                    + "\"ff_model_eligible_min_fanout\":2,"
                    + "\"ff_large_fanout_benefit_gate_mode\":\"timing_prune_only\","
                    + "\"ff_placement_frontier_cap_per_partition\":4,"
                    + "\"short_cone_benefit_gate_mode\":\"timing_prune_only\","
                    + "\"short_cone_min_marginal_benefit_per_replica\":0.01,"
                    + "\"timing_estimate_pruning_mode\":\"strong_only\","
                    + "\"load_relief_path_impact_enabled\":true,"
                    + "\"load_relief_min_route_span_reduction\":0.02,"
                    + "\"load_relief_min_fanout_drop\":1,"
                    + "\"load_relief_min_moved_branch_outlier_score\":0.20,"
                    + "\"load_relief_requires_timing_model\":false,"
                    + "\"short_cone_model_positive_cap_bump_enabled\":false,"
                    + "\"short_cone_model_positive_cap_bump_max_extra_replicas\":1,"
                    + "\"short_cone_model_positive_cap_bump_min_benefit_ps\":50.0,"
                    + "\"short_cone_model_positive_cap_bump_max_candidates\":1"
                    + "}";
                String plan = EditService.planClusteredReplicationCandidateFromFactsForTest(
                    "replicate.clustered.small",
                    behaviorIdentityJson,
                    behaviorParamsJson,
                    List.of(
                        "ff_driver_fanout_replication_v1",
                        "lut_cell_replication_v1",
                        "equivalent_driver_rewire_v1",
                        "short_cone_replication_v1"
                    ),
                    2,
                    2,
                    true,
                    true
                );
                System.out.println(plan);
                return;
            case "partition-policy":
                System.out.println(EditService.regionAwareSinkPartitionPolicyJsonForTest());
                return;
            case "lut-clone-response-shape":
                System.out.println(EditService.lutCloneResponseShapeJsonForTest());
                return;
            case "short-cone-preference":
                boolean prefer = EditService.preferShortConeForPlanner(
                    Integer.parseInt(args[1]),
                    Boolean.parseBoolean(args[2]),
                    Boolean.parseBoolean(args[3])
                );
                System.out.println("{\"prefer_short_cone\":" + prefer + "}");
                return;
            default:
                throw new IllegalArgumentException("unknown mode: " + args[0]);
        }
    }
}
"""

SANDBOX_DCP = (
    REPO_ROOT
    / "tools"
    / "phase5"
    / "reroute_sandbox"
    / "fpl26-benchmarks-copy"
    / "Input"
    / "fpl26_contest_benchmarks"
    / "vexriscv_re-place_2025.1.dcp"
)


@unittest.skipIf(
    shutil.which("javac") is None or shutil.which("java") is None,
    "Java toolchain not available",
)
class RwWorkerClusteredReplicationContractTests(unittest.TestCase):
    def setUp(self) -> None:
        WORK_ROOT.mkdir(parents=True, exist_ok=True)
        self.tmp = WORK_ROOT / f"clustered_replication_contract_{uuid.uuid4().hex}"
        self.classes_dir = self.tmp / "classes"
        self.data_dir = self.tmp / "data"
        self.classes_dir.mkdir(parents=True)
        self.data_dir.mkdir(parents=True)
        compile_worker(self.classes_dir)
        self._compile_harness()

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_equivalent_driver_positive_replica_count_rejects_before_candidate_write(self) -> None:
        request_path = self.data_dir / "positive_equivalent_request.json"
        candidate_path = self.data_dir / "candidate.dcp"
        request_path.write_text(
            json.dumps(
                _apply_request(
                    source_path=self.data_dir / "best.dcp",
                    candidate_path=candidate_path,
                    plan=_equivalent_plan(
                        source_path=self.data_dir / "best.dcp",
                        selected_replica_count=1,
                    ),
                ),
                sort_keys=True,
            ),
            encoding="utf-8",
        )

        response = self._run_harness("apply", request_path)

        self.assertEqual(response["status"], "error")
        self.assertEqual(
            response["rejection_reason"],
            "replication_plan_contract_mismatch",
        )
        self.assertIn("must be zero for equivalent-driver rewire", response["message"])
        self.assertFalse(candidate_path.exists())

    def test_equivalent_driver_alternative_net_safety_rejects_unsafe_facts(self) -> None:
        cases = {
            "same-source": ("hot_net", "hot_net", True, False, False, False, "differ"),
            "static-net": ("hot_net", "alt_net", False, True, False, False, "clock/static/control-like"),
            "static-like-name": ("hot_net", "VCC", False, False, False, False, "clock/static/control-like"),
            "clock-net": ("hot_net", "alt_net", False, False, True, False, "clock/static/control-like"),
            "clock-like-name": ("hot_net", "core_CLK", False, False, False, False, "clock/static/control-like"),
            "control-like-name": ("hot_net", "reset_tree", False, False, False, False, "clock/static/control-like"),
            "fixed-route": ("hot_net", "alt_net", False, False, False, True, "fixed routing"),
        }
        for name, (source, alternative, same, static, clock, fixed, expected) in cases.items():
            with self.subTest(name=name):
                response = self._run_harness(
                    "alternative-net-safety",
                    source,
                    alternative,
                    str(same).lower(),
                    str(static).lower(),
                    str(clock).lower(),
                    str(fixed).lower(),
                )
                self.assertIn(expected, response["result"])

        safe = self._run_harness(
            "alternative-net-safety",
            "hot_net",
            "alt_data_net",
            "false",
            "false",
            "false",
            "false",
        )
        self.assertEqual(safe["result"], "OK")

    def test_short_cone_boundary_net_safety_rejects_unsafe_facts(self) -> None:
        cases = {
            "static-net": ("top/root/I0", "data_a", True, False, False, 1, 1, "static"),
            "static-like-name": ("top/root/I0", "global_logic1", False, False, False, 1, 1, "static"),
            "clock-net": ("top/root/I0", "data_a", False, True, False, 1, 1, "clock"),
            "clock-like-name": ("top/root/I0", "core_CLK", False, False, False, 1, 1, "clock"),
            "fixed-route": ("top/root/I0", "data_a", False, False, True, 1, 1, "fixed routing"),
            "control-like-name": ("top/root/I0", "reset_tree", False, False, False, 16, 16, "control-like"),
        }
        for name, (source_pin, net_name, static, clock, fixed, fanout, sinks, expected) in cases.items():
            with self.subTest(name=name):
                response = self._run_harness(
                    "short-cone-boundary-safety",
                    source_pin,
                    net_name,
                    str(static).lower(),
                    str(clock).lower(),
                    str(fixed).lower(),
                    str(fanout),
                    str(sinks),
                )
                self.assertIn(expected, response["result"])

        safe = self._run_harness(
            "short-cone-boundary-safety",
            "top/root/I0",
            "data_local_a",
            "false",
            "false",
            "false",
            "2",
            "2",
        )
        self.assertEqual(safe["result"], "OK")

    def test_planner_contract_behavior_lists_seam5_selected_object_fields(self) -> None:
        contract = self._run_harness("planner-contract")

        self.assertEqual(contract["schema_version"], 1)
        self.assertEqual(
            contract["replication_type_options"],
            [
                "lut_cell_replication_v1",
                "equivalent_driver_rewire_v1",
                "short_cone_replication_v1",
            ],
        )
        self.assertGreaterEqual(
            set(contract["selected_object_fields"]),
            {
                "source_cell",
                "alternative_driver",
                "alternative_net",
                "alternative_driver_pin",
                "cone_root",
                "cone_cell_count",
                "cone_depth",
            },
        )

    def test_region_aware_partition_policy_groups_critical_region_sinks(self) -> None:
        response = self._run_harness("partition-policy")

        groups = {item["cluster_id"]: item for item in response["sink_clusters"]}
        self.assertEqual(groups["original"]["sink_pins"], ["top/sink_a/D"])
        self.assertEqual(
            groups["replica_0"]["sink_pins"],
            ["top/sink_b/D", "top/sink_c/D"],
        )
        self.assertEqual(groups["replica_0"]["region"]["clock_region"], "X1Y0")
        self.assertEqual(groups["replica_0"]["centroid"]["tile_x"], 41.0)
        self.assertIn("region_aware_sink_partition", groups["replica_0"]["reason_tags"])
        self.assertIn("critical_timing_sink", groups["replica_0"]["reason_tags"])

    def test_lut_clone_response_shape_keeps_replica_cells_and_nets_distinct(self) -> None:
        response = self._run_harness("lut-clone-response-shape")

        replica = response["replica_map"][0]
        self.assertEqual(replica["replica_driver_cell"], "top/src_lut_rep0")
        self.assertEqual(replica["replica_driver_pin"], "top/src_lut_rep0/O")
        self.assertEqual(replica["replica_net"], "top/src_lut_rep0/fanout_net")
        self.assertNotEqual(replica["replica_driver_cell"], replica["replica_net"])

        changed = response["changed_objects"]
        self.assertIn("top/src_lut_rep0", changed["logical_cells"])
        self.assertIn("top/src_lut_rep0", changed["physical_cells"])
        self.assertNotIn("top/src_lut_rep0/fanout_net", changed["logical_cells"])
        self.assertIn("top/src_lut_rep0/fanout_net", changed["logical_nets"])
        self.assertIn("top/src_lut/fanout_net", changed["logical_nets"])
        self.assertNotIn("top/src_lut_rep0", changed["logical_nets"])

        repair_scope = response["repair_scope"]
        self.assertEqual(repair_scope["cell_names"], ["top/src_lut_rep0"])
        self.assertEqual(
            repair_scope["net_names"],
            ["top/src_lut/fanout_net", "top/src_lut_rep0/fanout_net"],
        )

    def test_default_planner_allows_one_cell_short_cone_competition(self) -> None:
        self.assertTrue(
            self._run_harness("short-cone-preference", "2", "true", "true")[
                "prefer_short_cone"
            ]
        )
        self.assertTrue(
            self._run_harness("short-cone-preference", "1", "true", "true")[
                "prefer_short_cone"
            ]
        )
        self.assertTrue(
            self._run_harness("short-cone-preference", "1", "false", "true")[
                "prefer_short_cone"
            ]
        )
        self.assertFalse(
            self._run_harness("short-cone-preference", "2", "true", "false")[
                "prefer_short_cone"
            ]
        )

    def test_default_planner_behavior_returns_short_cone_plan(self) -> None:
        plan = self._run_harness("short-cone-planner-behavior")

        self.assertEqual(plan["replication_type"], "short_cone_replication_v1")
        self.assertIn(
            "lut_cell_replication_v1",
            plan["normalized_action_params"]["allowed_replication_types"],
        )
        self.assertIn(
            "short_cone_replication_v1",
            plan["normalized_action_params"]["allowed_replication_types"],
        )
        self.assertEqual(plan["selected_replica_count"], 1)
        self.assertEqual(plan["selected_sink_group_count"], 2)
        self.assertEqual(plan["selected_object"]["source_object_kind"], "short_cone")
        self.assertEqual(plan["selected_object"]["cone_root"], "top/cone_root")
        self.assertEqual(plan["selected_object"]["cone_cell_count"], 2)
        self.assertEqual(plan["selected_object"]["cone_depth"], 2)
        self.assertEqual(
            plan["selected_object"]["cone_cells"],
            ["top/cone_mid", "top/cone_root"],
        )
        self.assertEqual(
            {target["source_cell"] for target in plan["placement_targets"]},
            {"top/cone_mid", "top/cone_root"},
        )
        self.assertIn("short_cone_clone_candidate", plan["reason_tags"])
        self.assertEqual(
            plan["partition_evidence"]["original_sink_pins"],
            ["top/sink_a/D", "top/sink_b/D", "top/sink_c/D"],
        )

    def test_short_cone_zero_replica_count_rejects_before_candidate_write(self) -> None:
        request_path = self.data_dir / "zero_short_cone_request.json"
        candidate_path = self.data_dir / "short_cone_candidate.dcp"
        request_path.write_text(
            json.dumps(
                _apply_request(
                    source_path=self.data_dir / "best.dcp",
                    candidate_path=candidate_path,
                    plan=_short_cone_plan(
                        source_path=self.data_dir / "best.dcp",
                        selected_replica_count=0,
                    ),
                ),
                sort_keys=True,
            ),
            encoding="utf-8",
        )

        response = self._run_harness("apply", request_path)

        self.assertEqual(response["status"], "error")
        self.assertEqual(
            response["rejection_reason"],
            "replication_plan_contract_mismatch",
        )
        self.assertIn("positive for clone replication", response["message"])
        self.assertFalse(candidate_path.exists())

    def test_multicell_short_cone_contract_reaches_identity_gate_before_candidate_write(self) -> None:
        request_path = self.data_dir / "multicell_short_cone_request.json"
        candidate_path = self.data_dir / "multicell_short_cone_candidate.dcp"
        request_path.write_text(
            json.dumps(
                _apply_request(
                    source_path=self.data_dir / "best.dcp",
                    candidate_path=candidate_path,
                    plan=_short_cone_plan(
                        source_path=self.data_dir / "best.dcp",
                        selected_replica_count=1,
                        cone_cell_count=2,
                        cone_depth=2,
                    ),
                ),
                sort_keys=True,
            ),
            encoding="utf-8",
        )

        response = self._run_harness("apply", request_path)

        self.assertEqual(response["status"], "error")
        self.assertEqual(
            response["rejection_reason"],
            "rapidwright_checkpoint_identity_mismatch",
        )
        self.assertNotIn("one-cell", response["message"])
        self.assertFalse(candidate_path.exists())

    def test_over_cap_short_cone_contract_rejects_before_candidate_write(self) -> None:
        request_path = self.data_dir / "overcap_short_cone_request.json"
        candidate_path = self.data_dir / "overcap_short_cone_candidate.dcp"
        request_path.write_text(
            json.dumps(
                _apply_request(
                    source_path=self.data_dir / "best.dcp",
                    candidate_path=candidate_path,
                    plan=_short_cone_plan(
                        source_path=self.data_dir / "best.dcp",
                        selected_replica_count=1,
                        cone_cell_count=5,
                        cone_depth=2,
                    ),
                ),
                sort_keys=True,
            ),
            encoding="utf-8",
        )

        response = self._run_harness("apply", request_path)

        self.assertEqual(response["status"], "error")
        self.assertEqual(
            response["rejection_reason"],
            "replication_plan_contract_mismatch",
        )
        self.assertIn("max_cone_cells", response["message"])
        self.assertFalse(candidate_path.exists())

    def test_opt_in_real_dcp_plan_failure_returns_seam5_planner_contract_fields(self) -> None:
        if os.environ.get("FPL26_REAL_CLUSTERED_REPLICATION_CONTRACT_SMOKE") != "1":
            self.skipTest("set FPL26_REAL_CLUSTERED_REPLICATION_CONTRACT_SMOKE=1 to run real-DCP smoke")
        if not SANDBOX_DCP.is_file():
            self.skipTest(f"real DCP fixture not available: {SANDBOX_DCP}")

        client = RwWorkerClient(
            classpath=[self.classes_dir, find_rapidwright_jar()],
            jvm_args=[f"-Duser.home={self.tmp.as_posix()}"],
            env={"APPDATA": str(self.tmp), "LOCALAPPDATA": str(self.tmp)},
            startup_timeout_sec=10,
            request_timeout_sec=60,
            checkpoint_timeout_sec=60,
            project_root=REPO_ROOT,
        )
        client.start()
        try:
            loaded = client.read_checkpoint(SANDBOX_DCP).result
            source_identity = {
                "path": loaded["path"],
                "byte_count": loaded["byte_count"],
                "sha256": loaded["sha256"],
            }
            params = _clustered_replication_params()
            params["allowed_replication_types"] = ["short_cone_replication_v1"]

            response = client.plan_clustered_replication(
                action_id="replicate.clustered.small",
                action_params=params,
                source_checkpoint_identity=source_identity,
                contest_critical_paths=_contest_paths(),
            ).result
        finally:
            client.close()

        self.assertEqual(response["status"], "error")
        self.assertEqual(
            response["rejection_reason"],
            "replication_planning_no_supported_replication_candidate",
        )
        self.assertGreaterEqual(
            set(response["planner_contract"]["selected_object_fields"]),
            {
                "source_cell",
                "alternative_driver",
                "alternative_net",
                "alternative_driver_pin",
                "cone_root",
                "cone_cell_count",
                "cone_depth",
            },
        )

    def _compile_harness(self) -> None:
        harness_path = self.tmp / "ClusteredReplicationContractHarness.java"
        harness_path.write_text(HARNESS_SOURCE, encoding="utf-8")
        classpath = os.pathsep.join(
            [str(self.classes_dir), str(find_rapidwright_jar())]
        )
        subprocess.run(
            [
                "javac",
                "-cp",
                classpath,
                "-d",
                str(self.classes_dir),
                str(harness_path),
            ],
            check=True,
            text=True,
            capture_output=True,
        )

    def _run_harness(self, *args: str | Path) -> dict:
        classpath = os.pathsep.join(
            [str(self.classes_dir), str(find_rapidwright_jar())]
        )
        completed = subprocess.run(
            [
                "java",
                f"-Duser.home={self.tmp.as_posix()}",
                "-cp",
                classpath,
                "com.fpl26.rw.ClusteredReplicationContractHarness",
                *(str(arg) for arg in args),
            ],
            check=True,
            text=True,
            capture_output=True,
            env={**os.environ, "APPDATA": str(self.tmp), "LOCALAPPDATA": str(self.tmp)},
        )
        return json.loads(completed.stdout)


def _clustered_replication_params() -> dict:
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
        "clustered_sandbox_global_candidate_cap": 5,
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


def _contest_paths() -> tuple[ContestCriticalPath, ...]:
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
            startpoint_pin="missing_a/C",
            endpoint_pin="missing_b/D",
            pins=("missing_a/Q", "missing_b/D"),
            cells=("missing_a", "missing_b"),
            nets=("missing_a_to_b",),
            net_source_pins=("missing_a/Q",),
            net_sink_pins=("missing_b/D",),
        ),
    )


def _identity(path: Path) -> dict:
    return {
        "path": path.as_posix(),
        "byte_count": 12,
        "sha256": "a" * 64,
    }


def _equivalent_plan(
    *,
    source_path: Path,
    selected_replica_count: int,
) -> dict:
    params = _clustered_replication_params()
    identity = _identity(source_path)
    plan = {
        "schema_version": 1,
        "recipe": "clustered_replication",
        "recipe_version": "clustered-replication-v1",
        "planner_algorithm": "clustered_replication_v1",
        "certificate_kind": "clustered_replication_v1",
        "action_id": "replicate.clustered.small",
        "preset_ref": "replicate.clustered.small",
        "normalized_action_params": params,
        "selected_planner_caps": params,
        "source_checkpoint_identity": identity,
        "selected_object": {
            "source_object_kind": "equivalent_driver",
            "logical_name": "top/src_equiv",
            "source_cell": "top/src_equiv",
            "source_net": "top/src_equiv/fanout_net",
            "driver_pin": "top/src_equiv/O",
            "alternative_driver": "top/alt_equiv",
            "alternative_net": "top/alt_equiv/fanout_net",
            "alternative_driver_pin": "top/alt_equiv/O",
        },
        "replication_type": "equivalent_driver_rewire_v1",
        "sink_clusters": [
            {"cluster_id": "original", "sink_pins": ["top/sink_a/D"]},
            {
                "cluster_id": "alternative",
                "sink_pins": ["top/sink_b/D", "top/sink_c/D"],
            },
        ],
        "selected_replica_count": selected_replica_count,
        "selected_sink_group_count": 2,
        "placement_targets": [],
        "partition_evidence": {
            "original_sink_pins": [
                "top/sink_a/D",
                "top/sink_b/D",
                "top/sink_c/D",
            ],
            "sink_partition": {
                "original": ["top/sink_a/D"],
                "alternative": ["top/sink_b/D", "top/sink_c/D"],
            },
        },
        "reason_tags": ["equivalent_driver", "sink_separability"],
        "scope_digest": "replication-scope-sha256:" + "b" * 64,
    }
    plan["plan_digest"] = clustered_replication_plan_payload_digest(plan)
    return plan


def _short_cone_plan(
    *,
    source_path: Path,
    selected_replica_count: int,
    cone_cell_count: int = 1,
    cone_depth: int = 1,
) -> dict:
    params = _clustered_replication_params()
    identity = _identity(source_path)
    plan = {
        "schema_version": 1,
        "recipe": "clustered_replication",
        "recipe_version": "clustered-replication-v1",
        "planner_algorithm": "clustered_replication_v1",
        "certificate_kind": "clustered_replication_v1",
        "action_id": "replicate.clustered.small",
        "preset_ref": "replicate.clustered.small",
        "normalized_action_params": params,
        "selected_planner_caps": params,
        "source_checkpoint_identity": identity,
        "selected_object": {
            "source_object_kind": "short_cone",
            "logical_name": "top/cone_root",
            "source_cell": "top/cone_root",
            "source_net": "top/cone_root/fanout_net",
            "driver_pin": "top/cone_root/O",
            "cone_root": "top/cone_root",
            "cone_cell_count": cone_cell_count,
            "cone_depth": cone_depth,
            "cone_cells": (
                ["top/cone_mid", "top/cone_root"]
                if cone_cell_count == 2
                else ["top/cone_root"]
            ),
        },
        "replication_type": "short_cone_replication_v1",
        "sink_clusters": [
            {"cluster_id": "original", "sink_pins": ["top/sink_a/D"]},
            {
                "cluster_id": "replica_0",
                "sink_pins": ["top/sink_b/D", "top/sink_c/D"],
            },
        ],
        "selected_replica_count": selected_replica_count,
        "selected_sink_group_count": 2,
        "placement_targets": _short_cone_placement_targets(cone_cell_count)
        if selected_replica_count > 0
        else [],
        "partition_evidence": {
            "original_sink_pins": [
                "top/sink_a/D",
                "top/sink_b/D",
                "top/sink_c/D",
            ],
            "sink_partition": {
                "original": ["top/sink_a/D"],
                "replica_0": ["top/sink_b/D", "top/sink_c/D"],
            },
        },
        "reason_tags": ["short_cone_clone_candidate", "timing_region_balanced_v1"],
        "scope_digest": "replication-scope-sha256:" + "b" * 64,
    }
    plan["plan_digest"] = clustered_replication_plan_payload_digest(plan)
    return plan


def _short_cone_placement_targets(cone_cell_count: int) -> list[dict]:
    if cone_cell_count == 2:
        return [
            {
                "replica_id": "replica_0",
                "cone_copy_id": "replica_0",
                "cone_cell_id": "cone_cell_0",
                "source_cell": "top/cone_mid",
                "site": "SLICE_X10Y20",
                "bel": "A6LUT",
            },
            {
                "replica_id": "replica_0",
                "cone_copy_id": "replica_0",
                "cone_cell_id": "cone_cell_1",
                "source_cell": "top/cone_root",
                "site": "SLICE_X10Y21",
                "bel": "B6LUT",
            },
        ]
    return [
        {
            "replica_id": "replica_0",
            "cone_copy_id": "replica_0",
            "cone_cell_id": "cone_cell_0",
            "source_cell": "top/cone_root",
            "site": "SLICE_X10Y20",
            "bel": "A6LUT",
        }
    ]


def _apply_request(
    *,
    source_path: Path,
    candidate_path: Path,
    plan: dict,
) -> dict:
    params = _clustered_replication_params()
    return {
        "candidate_dcp_path": candidate_path.as_posix(),
        "action_id": "replicate.clustered.small",
        "action_params": params,
        "source_checkpoint_identity": _identity(source_path),
        "plan_digest": plan["plan_digest"],
        "replication_plan": plan,
        "candidate_id": "0001_replicate-clustered-small",
        "iteration": 1,
        "preset_ref": "replicate.clustered.small",
    }


if __name__ == "__main__":
    unittest.main()
