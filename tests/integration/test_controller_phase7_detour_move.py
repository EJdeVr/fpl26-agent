from __future__ import annotations

import shutil
import unittest
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import patch

from fpl26_agent.config import PathConfig, load_config, repo_root
from fpl26_agent.controller import (
    ITERATION_BOUND,
    run_phase7_control_loop,
)
from fpl26_agent.metrics.contest_clock import ContestClockMetrics, ContestCriticalPath
from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.policy.action_catalog import ActionCatalogEntry, ImplementationStatus
from fpl26_agent.recipes.detour_local_move import (
    DetourMovePlan,
    DetourMoveProof,
    normalize_detour_move_params,
)
from fpl26_agent.types import ActionId, CandidateOutcome, EquivalenceMode
from fpl26_agent.validation.checkpoint_manager import fingerprint_checkpoint


WORK = repo_root() / "tests" / "integration" / "work" / "controller_phase7_detour_move"


class Phase7DetourMoveControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        shutil.rmtree(WORK, ignore_errors=True)
        WORK.mkdir(parents=True, exist_ok=True)
        self.input_dcp = WORK / "phase7_input.dcp"
        self.output_dcp = WORK / "official_output.dcp"
        self.input_dcp.write_text("input", encoding="utf-8")
        self.config = _loop_config()

    def tearDown(self) -> None:
        shutil.rmtree(WORK, ignore_errors=True)

    def test_forced_detour_move_records_structured_planning_rejection_without_mutation(self) -> None:
        for action_id in (
            ActionId.MOVE_DETOUR_GUIDED.value,
            ActionId.MOVE_DETOUR_GUIDED_FENCE_AWARE.value,
        ):
            with self.subTest(action_id=action_id):
                shutil.rmtree(WORK / "scratch", ignore_errors=True)
                shutil.rmtree(WORK / "artifacts", ignore_errors=True)
                self.output_dcp.unlink(missing_ok=True)
                session = Phase7FakeSession(
                    contest_metrics=[_metrics(wns=-0.25, fmax=235.294118)],
                )
                rw_worker = Phase7FakeRwWorker(
                    plan_behaviors=[
                        {
                            "status": "error",
                            "rejection_reason": "detour_move_no_candidate",
                        }
                    ]
                )

                result = run_phase7_control_loop(
                    input_dcp=self.input_dcp,
                    output_dcp=self.output_dcp,
                    contest_clock="clk_fpl26contest",
                    config=self.config,
                    run_id=f"run-{action_id.rsplit('.', 1)[-1]}",
                    max_iterations=1,
                    vivado_session_factory=lambda: session,
                    rw_worker_factory=lambda: rw_worker,
                    action_catalog=(_movement_entry(action_id),),
                )

                candidate = result.candidate_results[0]
                working = (WORK / "scratch" / "working_best_0.dcp").resolve()
                scratch = (WORK / "scratch" / "scratch_1.dcp").resolve()
                self.assertEqual(result.stop_reason, ITERATION_BOUND)
                self.assertEqual(candidate.action_id, action_id)
                self.assertEqual(candidate.outcome, CandidateOutcome.REJECTED)
                self.assertEqual(
                    candidate.rejection_reason,
                    "detour_move_no_candidate",
                )
                self.assertEqual(candidate.checkpoint_path, working)
                self.assertIsNone(candidate.scratch_dcp)
                self.assertIsNone(candidate.rollback_source)
                self.assertEqual(candidate.equivalence_mode, EquivalenceMode.EXACT_LOGICAL_HASH)
                self.assertIsNone(candidate.equivalence_ok)
                self.assertEqual(
                    candidate.action_params,
                    normalize_detour_move_params(
                        action_id=action_id,
                        params=_movement_params(fenced=action_id.endswith("fence_aware")),
                    ).to_action_params(),
                )
                self.assertEqual(session.opened, [working])
                self.assertEqual(session.route_runs, [])
                self.assertEqual(session.saved, [])
                self.assertEqual(rw_worker.reloaded, [working])
                self.assertEqual(len(rw_worker.detour_plan_requests), 1)
                self.assertEqual(rw_worker.detour_apply_requests, [])
                self.assertFalse(scratch.exists())
                self.assertEqual(self.output_dcp.read_text(encoding="utf-8"), "input")
                self.assertTrue(list(result.run_artifact_dir.glob("*.candidate.json")))
                self.assertFalse(list(result.equivalence_artifact_dir.glob("*.equivalence.json")))

    def test_forced_detour_move_no_gain_runs_plan_apply_recipe_and_restores(self) -> None:
        session = Phase7FakeSession(
            contest_metrics=[
                _metrics(wns=-0.25, fmax=235.294118),
                _metrics(wns=-0.25, fmax=235.294118),
            ],
        )
        rw_worker = Phase7FakeRwWorker()

        result = run_phase7_control_loop(
            input_dcp=self.input_dcp,
            output_dcp=self.output_dcp,
            contest_clock="clk_fpl26contest",
            config=self.config,
            run_id="run-detour-no-gain",
            max_iterations=1,
            vivado_session_factory=lambda: session,
            rw_worker_factory=lambda: rw_worker,
            action_catalog=(_movement_entry(ActionId.MOVE_DETOUR_GUIDED.value),),
        )

        candidate = result.candidate_results[0]
        working = (WORK / "scratch" / "working_best_0.dcp").resolve()
        scratch = (WORK / "scratch" / "scratch_1.dcp").resolve()
        self.assertEqual(result.stop_reason, ITERATION_BOUND)
        self.assertEqual(candidate.outcome, CandidateOutcome.REJECTED)
        self.assertEqual(candidate.rejection_reason, "no_contest_fmax_gain")
        self.assertEqual(candidate.equivalence_mode, EquivalenceMode.EXACT_LOGICAL_HASH)
        self.assertIsNone(candidate.equivalence_ok)
        self.assertEqual(session.opened, [working, scratch, working])
        self.assertEqual(
            session.route_runs,
            [("targeted_nets_delay", ("hot_net_a",), (), 180)],
        )
        self.assertEqual(session.saved, [scratch])
        self.assertEqual(rw_worker.reloaded, [working, working])
        self.assertEqual(len(rw_worker.detour_plan_requests), 1)
        self.assertEqual(len(rw_worker.detour_apply_requests), 1)
        self.assertEqual(len(result.movement_proof_artifact_paths), 1)
        self.assertTrue(result.movement_proof_artifact_paths[0].exists())
        self.assertFalse(result.recipe_provenance_artifact_paths)
        self.assertFalse(result.replication_certificate_artifact_paths)
        self.assertFalse(list(result.equivalence_artifact_dir.glob("*.equivalence.json")))
        self.assertFalse(scratch.exists())
        self.assertEqual(self.output_dcp.read_text(encoding="utf-8"), "input")

    def test_recipe_exception_after_lifecycle_dirty_mark_restores_engines(self) -> None:
        session = Phase7FakeSession(
            contest_metrics=[_metrics(wns=-0.25, fmax=235.294118)],
        )
        rw_worker = Phase7FakeRwWorker()

        with patch(
            "fpl26_agent.controller.DetourLocalMoveRecipe.execute_planned",
            side_effect=RuntimeError("movement proof write exploded"),
        ):
            with self.assertRaisesRegex(RuntimeError, "movement proof write exploded"):
                run_phase7_control_loop(
                    input_dcp=self.input_dcp,
                    output_dcp=self.output_dcp,
                    contest_clock="clk_fpl26contest",
                    config=self.config,
                    run_id="run-detour-recipe-raises",
                    max_iterations=1,
                    vivado_session_factory=lambda: session,
                    rw_worker_factory=lambda: rw_worker,
                    action_catalog=(_movement_entry(ActionId.MOVE_DETOUR_GUIDED.value),),
                )

        working = (WORK / "scratch" / "working_best_0.dcp").resolve()
        scratch = (WORK / "scratch" / "scratch_1.dcp").resolve()
        self.assertIn(working, session.opened)
        self.assertIn(working, rw_worker.reloaded)
        self.assertFalse(scratch.exists())
        self.assertEqual(self.output_dcp.read_text(encoding="utf-8"), "input")
        self.assertEqual(rw_worker.detour_apply_requests, [])

    def test_forced_detour_move_positive_gain_promotes_through_exact_hash(self) -> None:
        session = Phase7FakeSession(
            contest_metrics=[
                _metrics(wns=-0.25, fmax=235.294118),
                _metrics(wns=-0.10, fmax=243.902439),
                _metrics(wns=-0.10, fmax=243.902439),
            ],
        )
        rw_worker = Phase7FakeRwWorker()

        result = run_phase7_control_loop(
            input_dcp=self.input_dcp,
            output_dcp=self.output_dcp,
            contest_clock="clk_fpl26contest",
            config=self.config,
            run_id="run-detour-promote",
            max_iterations=1,
            vivado_session_factory=lambda: session,
            rw_worker_factory=lambda: rw_worker,
            action_catalog=(_movement_entry(ActionId.MOVE_DETOUR_GUIDED.value),),
        )

        candidate = result.candidate_results[0]
        self.assertEqual(candidate.outcome, CandidateOutcome.PROMOTED)
        self.assertTrue(candidate.promoted)
        self.assertEqual(candidate.equivalence_mode, EquivalenceMode.EXACT_LOGICAL_HASH)
        self.assertTrue(candidate.equivalence_ok)
        self.assertEqual(len(result.movement_proof_artifact_paths), 1)
        self.assertFalse(result.recipe_provenance_artifact_paths)
        self.assertFalse(result.replication_certificate_artifact_paths)
        self.assertTrue(list(result.equivalence_artifact_dir.glob("*.equivalence.json")))
        self.assertEqual(self.output_dcp.read_text(encoding="utf-8"), "detoured:hot_net_a")
        self.assertGreaterEqual(len(session.current_logical_edif_exports), 2)

    def test_failed_movement_scope_does_not_block_different_scope_same_action(self) -> None:
        session = Phase7FakeSession(
            contest_metrics=[
                _metrics(wns=-0.25, fmax=235.294118),
                _metrics(wns=-0.25, fmax=235.294118),
                _metrics(wns=-0.25, fmax=235.294118),
            ],
        )
        rw_worker = Phase7FakeRwWorker(plan_cells=["u_lut_a", "u_lut_b"])

        result = run_phase7_control_loop(
            input_dcp=self.input_dcp,
            output_dcp=self.output_dcp,
            contest_clock="clk_fpl26contest",
            config=self.config,
            run_id="run-detour-scope-key",
            max_iterations=2,
            vivado_session_factory=lambda: session,
            rw_worker_factory=lambda: rw_worker,
            action_catalog=(_movement_entry(ActionId.MOVE_DETOUR_GUIDED.value),),
        )

        self.assertEqual(len(result.candidate_results), 2)
        self.assertEqual(len(rw_worker.detour_plan_requests), 2)
        self.assertEqual(len(rw_worker.detour_apply_requests), 2)
        self.assertEqual(
            [
                request["movement_plan"]["moved_cells"][0]["cell"]
                for request in rw_worker.detour_apply_requests
            ],
            ["u_lut_a", "u_lut_b"],
        )
        self.assertEqual(
            rw_worker.detour_plan_requests[1]["suppressed_scope_digests"],
            (rw_worker.detour_apply_requests[0]["movement_plan"]["scope_digest"],),
        )


class Phase7FakeSession:
    def __init__(self, *, contest_metrics: list[ContestClockMetrics]) -> None:
        self.contest_metrics = list(contest_metrics)
        self.opened: list[Path] = []
        self.route_runs: list[tuple[str, tuple[str, ...], tuple[str, ...], int]] = []
        self.saved: list[Path] = []
        self.current_content = ""
        self.current_logical_edif_exports: list[Path] = []
        self.logical_edif_exports: list[tuple[Path, Path]] = []

    def __enter__(self) -> Phase7FakeSession:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def open_checkpoint(self, dcp_path: str | Path) -> None:
        path = Path(dcp_path).resolve()
        self.opened.append(path)
        self.current_content = path.read_text(encoding="utf-8")

    def query_contest_clock(self, clock_name: str) -> ContestClockMetrics:
        return self.contest_metrics.pop(0)

    def query_contest_critical_paths(self, clock_name: str, max_paths: int):
        return contest_paths(clock_name)

    def run_fast_gate(self) -> FastGateResult:
        return _fast_gate()

    def run_route_repair(
        self,
        *,
        net_names,
        pin_names=(),
        repair_mode: str,
        timeout_sec: int,
    ) -> object:
        self.route_runs.append(
            (repair_mode, tuple(net_names), tuple(pin_names), timeout_sec)
        )
        self.current_content = f"detoured:{','.join(tuple(net_names))}"
        return object()

    def save_checkpoint(self, dcp_path: str | Path) -> object:
        path = Path(dcp_path).resolve()
        path.write_text(self.current_content, encoding="utf-8")
        self.saved.append(path)
        return object()

    def write_logical_edif(self, checkpoint_path: str | Path, edif_path: str | Path) -> object:
        checkpoint = Path(checkpoint_path).resolve()
        edif = Path(edif_path)
        self.logical_edif_exports.append((checkpoint, edif))
        edif.write_text("(edif same_logical_netlist)\n", encoding="utf-8")
        return object()

    def write_logical_edif_current(self, edif_path: str | Path) -> object:
        edif = Path(edif_path)
        self.current_logical_edif_exports.append(edif)
        edif.write_text("(edif same_logical_netlist)\n", encoding="utf-8")
        return object()


class Phase7FakeRwWorker:
    def __init__(
        self,
        *,
        plan_behaviors: list[object] | None = None,
        plan_cells: list[str] | None = None,
    ) -> None:
        self.plan_behaviors = list(plan_behaviors or [])
        self.plan_cells = list(plan_cells or ["u_lut_a"])
        self.plan_index = 0
        self.reloaded: list[Path] = []
        self.detour_plan_requests: list[dict[str, Any]] = []
        self.detour_apply_requests: list[dict[str, Any]] = []

    def __enter__(self) -> Phase7FakeRwWorker:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def reload_from(self, dcp_path: str | Path):
        path = Path(dcp_path).resolve()
        self.reloaded.append(path)
        identity = fingerprint_checkpoint(path)
        return _Response(
            {
                "current_path": str(identity.path),
                "byte_count": identity.byte_count,
                "sha256": identity.sha256,
            }
        )

    def get_feature_snapshot(self, checkpoint, feature_extraction, contest_critical_paths):
        return _Response(worker_feature_fixture())

    def detour_move_plan(self, **kwargs):
        self.detour_plan_requests.append(kwargs)
        if self.plan_behaviors:
            behavior = self.plan_behaviors.pop(0)
            if isinstance(behavior, Exception):
                raise behavior
            if isinstance(behavior, dict):
                return _Response(behavior)
            raise TypeError(f"Unsupported detour plan behavior: {behavior!r}")
        cell = self.plan_cells[min(self.plan_index, len(self.plan_cells) - 1)]
        self.plan_index += 1
        plan = _movement_plan(
            action_id=kwargs["action_id"],
            action_params=kwargs["action_params"],
            source_checkpoint_identity=kwargs["source_checkpoint_identity"],
            moved_cell=cell,
        )
        return _Response({"status": "ok", "movement_plan": plan})

    def detour_move_apply(self, **kwargs):
        self.detour_apply_requests.append(kwargs)
        candidate = Path(kwargs["candidate_dcp_path"]).resolve()
        candidate.write_text("rw detour candidate", encoding="utf-8")
        candidate_identity = fingerprint_checkpoint(candidate).to_dict()
        plan = dict(kwargs["movement_plan"])
        source_identity = dict(kwargs["source_checkpoint_identity"])
        action_params = dict(kwargs["action_params"])
        proof = _movement_proof(
            candidate_id=str(kwargs["candidate_id"]),
            iteration=int(kwargs["iteration"]),
            action_id=str(kwargs["action_id"]),
            action_params=action_params,
            source_identity=source_identity,
            candidate_identity=candidate_identity,
            plan=plan,
        )
        return _Response(
            {
                "schema_version": 1,
                "status": "ok",
                "candidate_dcp_path": str(candidate),
                "source_checkpoint_identity": source_identity,
                "candidate_checkpoint_identity": candidate_identity,
                "movement_plan": plan,
                "changed_objects": _movement_changed_objects(plan),
                "repair_scope": _movement_repair_scope(plan),
                "movement_proof": proof,
                "plan_digest": plan["plan_digest"],
                "scope_digest": plan["scope_digest"],
            }
        )


class _Response:
    def __init__(self, result):
        self.result = result


def _movement_entry(action_id: str) -> ActionCatalogEntry:
    return ActionCatalogEntry(
        action_id=action_id,
        params=_movement_params(fenced=action_id.endswith("fence_aware")),
        estimated_runtime_sec=240 if action_id.endswith("fence_aware") else 180,
        estimated_risk="medium",
        required_equivalence_mode=EquivalenceMode.EXACT_LOGICAL_HASH,
        implementation_phase=7,
        implementation_status=ImplementationStatus.IMPLEMENTED,
        preset_ref=action_id,
    )


def _movement_params(*, fenced: bool = False) -> dict[str, Any]:
    params: dict[str, Any] = {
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
    if fenced:
        params.update(
            {
                "max_candidate_cells": 24,
                "max_candidate_sites_per_cell": 24,
                "search_radius_tiles": 24,
                "max_impacted_nets": 16,
                "max_route_repair_nets": 16,
                "max_boundary_route_cost": 10.0,
                "fence_mode": "critical_path_window",
                "fence_margin_tiles": 8,
                "timeout_sec": 240,
            }
        )
    return params


def _movement_plan(
    *,
    action_id: str,
    action_params: dict[str, Any],
    source_checkpoint_identity: dict[str, Any],
    moved_cell: str,
) -> dict[str, Any]:
    normalized = normalize_detour_move_params(action_id=action_id, params=action_params)
    target_y = 21 if moved_cell.endswith("_a") else 22
    return DetourMovePlan(
        action_id=action_id,
        preset_ref=action_id,
        normalized_params=normalized,
        source_checkpoint_identity=source_checkpoint_identity,
        feature_snapshot_evidence={
            "snapshot_contract": "p7_detour_feature_snapshot_v1",
            "snapshot_identity_status": "not_declared",
            "max_detour_ratio": 3.2,
            "route_fragility_score": 0.3,
            "critical_region_clb_site_headroom": 0.45,
            "feature_snapshot_detour_pressure_score": 0.64,
        },
        selected_timing_evidence={
            "path_index": 1,
            "branch_net": "hot_net_a",
            "detour_ratio": 3.1,
        },
        moved_cells=(
            {
                "cell": moved_cell,
                "cell_kind": "lut",
                "before_site": "SLICE_X10Y20",
                "before_bel": "A6LUT",
            },
        ),
        target_placements=(
            {
                "cell": moved_cell,
                "site": f"SLICE_X10Y{target_y}",
                "bel": "A6LUT",
            },
        ),
        target_legality_evidence={"status": "legal_empty_site"},
        fence_evidence={"fence_mode": "none"},
        impacted_nets=("hot_net_a",),
        repair_scope=_movement_repair_scope(
            {
                "moved_cells": [{"cell": moved_cell}],
                "impacted_nets": ["hot_net_a"],
            }
        ),
        route_preservation_claims={"preserve_unaffected_route_claims": True},
        planner_score=0.75,
        planner_score_components={"detour_relief": 0.75},
        rejected_counts_by_reason={},
        rejected_candidate_summaries=(),
        placement_bucket_summary={"accepted": 1},
    ).to_worker_plan()


def _movement_repair_scope(plan: dict[str, Any]) -> dict[str, Any]:
    moved_cells = plan.get("moved_cells")
    cell = "u_lut_a"
    if isinstance(moved_cells, list) and moved_cells and isinstance(moved_cells[0], dict):
        cell = str(moved_cells[0].get("cell") or cell)
    return {
        "mode": "targeted_nets_delay",
        "net_names": ["hot_net_a"],
        "cell_names": [cell],
        "pin_names": [],
    }


def _movement_changed_objects(plan: dict[str, Any]) -> dict[str, list[str]]:
    moved_cells = plan.get("moved_cells")
    target_placements = plan.get("target_placements")
    cell = "u_lut_a"
    target_site = "SLICE_X10Y21"
    if isinstance(moved_cells, list) and moved_cells and isinstance(moved_cells[0], dict):
        cell = str(moved_cells[0].get("cell") or cell)
    if (
        isinstance(target_placements, list)
        and target_placements
        and isinstance(target_placements[0], dict)
    ):
        target_site = str(target_placements[0].get("site") or target_site)
    return {
        "logical_cells": [],
        "logical_nets": [],
        "physical_cells": [cell],
        "physical_nets": ["hot_net_a"],
        "site_instances": ["SLICE_X10Y20", target_site],
    }


def _movement_proof(
    *,
    candidate_id: str,
    iteration: int,
    action_id: str,
    action_params: dict[str, Any],
    source_identity: dict[str, Any],
    candidate_identity: dict[str, Any],
    plan: dict[str, Any],
) -> dict[str, Any]:
    changed_objects = _movement_changed_objects(plan)
    proof = DetourMoveProof(
        candidate_id=candidate_id,
        iteration=iteration,
        action_id=action_id,
        preset_ref=action_id,
        action_params=action_params,
        selected_planner_caps=action_params,
        source_checkpoint_identity=source_identity,
        candidate_checkpoint_identity=candidate_identity,
        plan_digest=str(plan["plan_digest"]),
        scope_digest=str(plan["scope_digest"]),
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
                **dict(plan["moved_cells"][0]),
                "after_site": plan["target_placements"][0]["site"],
                "after_bel": plan["target_placements"][0]["bel"],
                "logical_cell_unchanged": True,
            },
        ),
        target_legality_evidence=dict(plan["target_legality_evidence"]),
        fence_evidence=dict(plan["fence_evidence"]),
        logical_immutability_proof={
            "status": "claimed",
            "same_logical_cells": True,
            "same_logical_nets": True,
            "same_logical_connectivity": True,
            "changed_logical_cells": [],
            "changed_logical_nets": [],
        },
        changed_objects=changed_objects,
        vivado_repair_scope=_movement_repair_scope(plan),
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
    ).to_dict()
    return proof


def worker_feature_fixture():
    return {
        "schema_version": 1,
        "checkpoint_path": "fixture.dcp",
        "checkpoint_byte_count": 1,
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
        "critical_path_count": 1,
        "critical_path_source": "vivado_contest_paths",
        "net_delay_fraction_top20_mean": 0.2,
        "logic_delay_fraction_top20_mean": 0.8,
        "shared_net_count_top20": 3,
        "shared_cell_count_top20": 1,
        "max_shared_net_path_count": 2,
        "max_shared_cell_path_count": 1,
        "max_detour_ratio": 3.2,
        "mean_detour_ratio_top10": 2.9,
        "path_spread_tiles_mean": 10.0,
        "path_spread_tiles_max": 20.0,
        "critical_region_clb_site_headroom": 0.45,
        "fanout_hot_net_count": 1,
        "max_hot_net_fanout": 16,
        "fanout_cluster_score": 0.1,
        "fanout_cluster_score_max": 0.1,
        "congestion_score": 0.2,
        "clock_region_span_mean": 1.0,
        "hard_block_crossing_score": 0.0,
        "block_endpoint_mix": {"clb": 1.0},
        "route_fragility_score": 0.3,
    }


def contest_paths(clock_name: str):
    return (
        ContestCriticalPath(
            path_index=1,
            slack_ns=-0.1,
            requirement_ns=4.0,
            datapath_delay_ns=4.1,
            net_delay_ns=2.6,
            logic_delay_ns=1.5,
            logic_levels=3,
            group=clock_name,
            startpoint_pin="top/src_lut/I0",
            endpoint_pin="top/sink_ff/D",
            pins=("top/src_lut/O", "top/sink_ff/D"),
            cells=("top/src_lut", "top/sink_ff"),
            nets=("top/hot_detour_net",),
            net_source_pins=("top/src_lut/O",),
            net_sink_pins=("top/sink_ff/D",),
        ),
    )


def _loop_config():
    config = load_config()
    return replace(
        config,
        paths=PathConfig(
            output_root=WORK,
            scratch_root=WORK / "scratch",
            artifact_root=WORK / "artifacts",
            log_root=WORK / "logs",
            official_output_name="official_output.dcp",
            scratch_prefix="scratch_",
        ),
    )


def _metrics(*, wns: float, fmax: float) -> ContestClockMetrics:
    return ContestClockMetrics(
        clock_name="clk_fpl26contest",
        period_ns=4.0,
        wns_ns=wns,
        fmax_mhz=fmax,
        path_group="clk_fpl26contest",
    )


def _fast_gate() -> FastGateResult:
    return FastGateResult(
        route_ok=True,
        hold_pulse=HoldPulseResult(
            hold_ok=True,
            pulse_width_ok=True,
            hold_wns_ns=0.2,
            pulse_width_violations=0,
        ),
        raw_line="fixture",
    )


if __name__ == "__main__":
    unittest.main()
