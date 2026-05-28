from __future__ import annotations

import json
import shutil
import unittest
from pathlib import Path

from fpl26_agent.history.candidate_store import (
    CandidateStore,
    equivalence_artifact_dir,
    run_artifact_dir,
)
from fpl26_agent.history.regression_log import RegressionLog
from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.recipes.base import (
    RecipeMutationStatus,
    RecipeProvenance,
    RecipeScopeKind,
)
from fpl26_agent.recipes.detour_local_move import (
    DetourMovePlan,
    DetourMoveProof,
    movement_proof_digest,
    normalize_detour_move_params,
)
from fpl26_agent.types import (
    CandidateOutcome,
    CandidateResult,
    EquivalenceMode,
    EquivalenceOutcome,
    EquivalenceReasonCode,
    EquivalenceResult,
)
from tests.p6_replication_fixtures import replication_certificate, write_checkpoint_pair


class HistoryArtifactTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path("tests/unit/_tmp_p4_history")
        shutil.rmtree(self.root, ignore_errors=True)

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def test_artifact_directories_follow_p4_convention(self) -> None:
        self.assertEqual(
            run_artifact_dir(self.root, benchmark_id="bench", run_id="run-001"),
            self.root / "runs" / "bench" / "run-001",
        )
        self.assertEqual(
            equivalence_artifact_dir(self.root, benchmark_id="bench", run_id="run-001"),
            self.root / "equivalence" / "bench" / "run-001",
        )

    def test_candidate_store_writes_append_only_json_records(self) -> None:
        store = CandidateStore(self.root, benchmark_id="bench", run_id="run-001")
        result = _candidate_result()

        first = store.write_candidate(result)
        second = store.write_candidate(result)

        self.assertNotEqual(first, second)
        self.assertTrue(first.exists())
        self.assertTrue(second.exists())
        self.assertEqual(json.loads(first.read_text(encoding="utf-8"))["candidate_id"], "candidate-0001")

    def test_candidate_store_writes_equivalence_under_equivalence_root(self) -> None:
        store = CandidateStore(self.root, benchmark_id="bench", run_id="run-001")

        path = store.write_equivalence_result(
            EquivalenceResult(
                candidate_id="candidate-0001",
                iteration=1,
                action_id="test.validation_action",
                required=True,
                mode=EquivalenceMode.EXACT_LOGICAL_HASH,
                ok=True,
                outcome=EquivalenceOutcome.PASS,
                artifact_path=None,
                failure_reason_code=EquivalenceReasonCode.LOGICAL_HASH_MATCH,
                before_logical_fingerprint="logical:aaa",
                after_logical_fingerprint="logical:aaa",
            )
        )

        self.assertEqual(
            path.parent,
            self.root / "equivalence" / "bench" / "run-001",
        )

    def test_candidate_store_writes_recipe_provenance_under_run_root(self) -> None:
        store = CandidateStore(self.root, benchmark_id="bench", run_id="run-001")

        path = store.write_recipe_provenance(_recipe_provenance())

        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(path.parent, self.root / "runs" / "bench" / "run-001")
        self.assertEqual(data["candidate_id"], "candidate-0001")
        self.assertEqual(data["scope_kind"], "physopt_design")

    def test_candidate_store_writes_replication_certificate_under_run_root(self) -> None:
        before, after = write_checkpoint_pair(self.root)
        store = CandidateStore(self.root, benchmark_id="bench", run_id="run-001")

        path = store.write_replication_certificate(
            replication_certificate(before, after)
        )

        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(path.parent, self.root / "runs" / "bench" / "run-001")
        self.assertEqual(data["certificate_kind"], "clustered_replication_v1")
        self.assertEqual(data["candidate_id"], "0001_replicate-clustered-small")

    def test_candidate_store_writes_movement_proof_under_run_root(self) -> None:
        store = CandidateStore(self.root, benchmark_id="bench", run_id="run-001")

        path = store.write_movement_proof(_movement_proof().to_dict())

        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(path.parent, self.root / "runs" / "bench" / "run-001")
        self.assertEqual(data["proof_kind"], "detour_physical_move_v1")
        self.assertEqual(data["action_id"], "move.detour_guided")

    def test_candidate_store_rejects_contradictory_movement_proof_before_write(self) -> None:
        store = CandidateStore(self.root, benchmark_id="bench", run_id="run-001")
        proof = _movement_proof().to_dict()
        proof["logical_immutability_proof"] = {
            **proof["logical_immutability_proof"],
            "same_logical_connectivity": False,
        }
        proof["proof_digest"] = movement_proof_digest(proof)

        with self.assertRaisesRegex(
            ValueError,
            "same_logical_connectivity must be true",
        ):
            store.write_movement_proof(proof)

        self.assertEqual(
            [],
            list((self.root / "runs" / "bench" / "run-001").glob("*.movement_proof.json")),
        )

    def test_regression_log_appends_compact_jsonl_records(self) -> None:
        log = RegressionLog(self.root, benchmark_id="bench", run_id="run-001")

        path = log.append_candidate(_candidate_result())

        records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["candidate_id"], "candidate-0001")
        self.assertEqual(records[0]["rejection_reason"], "no_contest_fmax_gain")
        self.assertTrue(records[0]["rollback_performed"])

    def test_artifact_ids_reject_path_separators(self) -> None:
        with self.assertRaises(ValueError):
            CandidateStore(self.root, benchmark_id="../bench", run_id="run-001")


def _candidate_result() -> CandidateResult:
    contest = ContestClockMetrics(
        clock_name="clk_fpl26contest",
        period_ns=4.0,
        wns_ns=-0.25,
        fmax_mhz=235.294118,
        path_group="clk_fpl26contest",
    )
    return CandidateResult(
        candidate_id="candidate-0001",
        iteration=1,
        action_id="test.validation_action",
        action_params={},
        checkpoint_path=Path("scratch_1.dcp"),
        scratch_dcp=Path("scratch_1.dcp"),
        official_output=Path("official_output.dcp"),
        contest_before=contest,
        contest_after=contest,
        delta_fmax_mhz=0.0,
        delta_wns_ns=0.0,
        fast_gate=FastGateResult(
            route_ok=True,
            hold_pulse=HoldPulseResult(
                hold_ok=True,
                pulse_width_ok=True,
                hold_wns_ns=0.01,
                pulse_width_violations=0,
            ),
            raw_line="fixture",
        ),
        outcome=CandidateOutcome.REJECTED,
        promoted=False,
        rejection_reason="no_contest_fmax_gain",
        rollback_source="official_output.dcp",
        equivalence_required=True,
        equivalence_mode=EquivalenceMode.EXACT_LOGICAL_HASH,
        equivalence_ok=True,
        equivalence_outcome=EquivalenceOutcome.PASS,
        equivalence_artifact_path=Path("artifacts/equivalence/bench/run-001/candidate-0001.json"),
    )


def _recipe_provenance() -> RecipeProvenance:
    return RecipeProvenance(
        candidate_id="candidate-0001",
        iteration=1,
        action_id="physopt.runtime",
        preset_ref="physopt.runtime",
        action_params={
            "physopt_directive": "routing_opt",
            "physopt_mode": "scoped_routing_opt",
            "target_path_group_ids": ["pg_1234567890"],
            "timeout_sec": 180,
        },
        scratch_checkpoint_path=Path("scratch_1.dcp"),
        mutation_status=RecipeMutationStatus.MUTATED_SCRATCH,
        recipe_name="physopt_portfolio",
        recipe_version="physopt-portfolio-v2",
        scope_kind=RecipeScopeKind.PHYSOPT_DESIGN,
        scope_data={
            "preset_ref": "physopt.runtime",
            "physopt_mode": "scoped_routing_opt",
            "physopt_directive": "routing_opt",
            "path_group_source": "generated_candidate",
            "path_group_names": ["pg_1234567890"],
            "target_candidate_group_ids": ["pg_1234567890"],
            "vivado_path_groups": [],
            "options": ["-routing_opt", "-path_groups", "pg_1234567890"],
            "physopt_command": "phys_opt_design -routing_opt -path_groups {pg_1234567890}",
            "timeout_sec": 180,
            "source_checkpoint_identity": {
                "path": "best.dcp",
                "byte_count": 10,
                "sha256": "a" * 64,
            },
            "selected_group_validation": [],
            "group_path_commands": [
                "set pg_1234567890_FROM [get_pins -quiet [list {top/src_reg/C}]]\n"
                "set pg_1234567890_TO [get_pins -quiet [list {top/dst_reg/D}]]\n"
                "group_path -name pg_1234567890 \\\n"
                "  -from ${pg_1234567890_FROM} \\\n"
                "  -to   ${pg_1234567890_TO}",
            ],
            "cleanup_group_path_commands": [
                "group_path -default \\\n"
                "  -from ${pg_1234567890_FROM} \\\n"
                "  -to   ${pg_1234567890_TO}",
            ],
            "reports": {},
            "local_timing": [
                {
                    "candidate_group_id": "pg_1234567890",
                    "worst_slack_before_ns": -0.2,
                    "worst_slack_after_ns": -0.1,
                    "path_count_before": 1,
                    "path_count_after": 1,
                    "report_file_before": "reports/pg_1234567890_before.rpt",
                    "report_file_after": "reports/pg_1234567890_after.rpt",
                }
            ],
            "global_timing": {
                "after": {
                    "setup_wns_ns": -0.1,
                    "setup_tns_ns": -1.0,
                    "report_file": "reports/timing_summary_after.rpt",
                }
            },
            "cleanup_succeeded": True,
            "evidence_used": [],
            "expected_risks": [],
            "post_run_checks": [],
        },
    )


def _movement_params() -> dict:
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


def _movement_identity(path: str = "best.dcp", sha: str = "a") -> dict:
    return {"path": path, "byte_count": 12, "sha256": sha * 64}


def _movement_plan() -> DetourMovePlan:
    normalized = normalize_detour_move_params(
        action_id="move.detour_guided",
        params=_movement_params(),
    )
    return DetourMovePlan(
        action_id="move.detour_guided",
        preset_ref="move.detour_guided",
        normalized_params=normalized,
        source_checkpoint_identity=_movement_identity(),
        evidence_snapshot_summary=_movement_feature_snapshot_evidence(),
        selected_timing_evidence={
            "path_index": 1,
            "branch_index": 0,
            "net_name": "hot_net",
            "detour_ratio": 3.1,
        },
        moved_cells=(
            {"cell": "u_lut", "cell_kind": "lut", "site": "SLICE_X10Y20", "bel": "A6LUT"},
        ),
        target_placements=(
            {"cell": "u_lut", "site": "SLICE_X10Y21", "bel": "A6LUT"},
        ),
        target_legality_evidence={"status": "legal_empty_site"},
        fence_evidence={"fence_mode": "none"},
        impacted_nets=("hot_net",),
        repair_scope={"mode": "targeted_nets_delay", "net_names": ["hot_net"]},
        route_preservation_claims={"unaffected_routes_preserved": True},
        planner_score=0.75,
        planner_score_components={"detour_relief": 0.8},
        rejected_counts_by_reason={},
        rejected_candidate_summaries=(),
        placement_bucket_summary={"legal_empty_site": 1},
    )


def _movement_feature_snapshot_evidence() -> dict:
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


def _movement_proof() -> DetourMoveProof:
    plan = _movement_plan()
    params = plan.normalized_params.to_action_params()
    return DetourMoveProof(
        candidate_id="0001_move-detour-guided",
        iteration=1,
        action_id="move.detour_guided",
        preset_ref="move.detour_guided",
        action_params=params,
        selected_planner_caps=params,
        source_checkpoint_identity=_movement_identity(),
        candidate_checkpoint_identity=_movement_identity("scratch.dcp", "b"),
        plan_digest=plan.plan_digest(),
        scope_digest=plan.scope_digest(),
        movement_type="existing_cell_physical_move",
        reason_tags=("detour_reduction",),
        selected_actual_values={
            "moved_cell_count": 1,
            "impacted_net_count": 1,
            "repair_net_count": 1,
        },
        planner_evidence={"plan_kind": "detour_local_move_v1", "planner_score": 0.75},
        moved_cell_proof=(
            {
                "cell": "u_lut",
                "cell_kind": "lut",
                "before_site": "SLICE_X10Y20",
                "before_bel": "A6LUT",
                "after_site": "SLICE_X10Y21",
                "after_bel": "A6LUT",
                "logical_cell_unchanged": True,
            },
        ),
        target_legality_evidence={"status": "legal_empty_site"},
        fence_evidence={"fence_mode": "none"},
        logical_immutability_proof={
            "status": "claimed",
            "same_logical_cells": True,
            "same_logical_nets": True,
            "same_logical_connectivity": True,
            "changed_logical_cells": [],
            "changed_logical_nets": [],
        },
        changed_objects={
            "logical_cells": [],
            "logical_nets": [],
            "physical_cells": ["u_lut"],
            "physical_nets": ["hot_net"],
            "site_instances": ["SLICE_X10Y20", "SLICE_X10Y21"],
        },
        vivado_repair_scope={
            "mode": "targeted_nets_delay",
            "net_names": ["hot_net"],
            "cell_names": ["u_lut"],
            "pin_names": [],
        },
        proof_stages={
            "pre_apply_admission": {"stage": "pre_apply_admission", "status": "passed"},
            "apply_revalidation": {"stage": "apply_revalidation", "status": "passed"},
            "post_apply_physical_move": {
                "stage": "post_apply_physical_move",
                "status": "passed",
            },
            "physical_repair": {"stage": "physical_repair", "status": "pending_vivado"},
        },
        final_signoff_authority={
            "authority": "vivado_promotion_gate_contest_fmax_route_hold_pulse_equivalence",
            "equivalence_mode": "EXACT_LOGICAL_HASH",
        },
    )


if __name__ == "__main__":
    unittest.main()

