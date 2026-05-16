from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path
from typing import Any, Mapping

from fpl26_agent.history.candidate_store import CandidateStore
from fpl26_agent.metrics.contest_clock import ContestCriticalPath
from fpl26_agent.policy.action_catalog import ActionCatalogEntry, ImplementationStatus
from fpl26_agent.recipes.base import RecipeExecutionRequest
from fpl26_agent.recipes.detour_local_move import (
    DETOUR_MOVE_PLAN_KIND,
    DetourLocalMoveCleanupError,
    DetourLocalMoveRecipe,
    DetourMoveApplyResponse,
    DetourMovePlan,
    DetourMoveProof,
    MOVEMENT_PROOF_WRITE_FAILED,
    VIVADO_REPAIR_FAILED,
    detour_move_attempt_action_params,
    detour_move_plan_payload_digest,
    detour_move_scope_digest,
    is_detour_move_action,
    movement_proof_digest,
    normalize_detour_move_params,
    validate_movement_proof_schema,
)
from fpl26_agent.types import ActionId, EquivalenceMode
from fpl26_agent.validation.checkpoint_manager import fingerprint_checkpoint


class DetourLocalMoveContractTests(unittest.TestCase):
    def test_normalized_params_are_deterministic_and_action_specific(self) -> None:
        guided = normalize_detour_move_params(
            action_id=ActionId.MOVE_DETOUR_GUIDED.value,
            params=_guided_params(),
        )
        fenced = normalize_detour_move_params(
            action_id=ActionId.MOVE_DETOUR_GUIDED_FENCE_AWARE.value,
            params=_fenced_params(),
        )

        self.assertTrue(is_detour_move_action(ActionId.MOVE_DETOUR_GUIDED.value))
        self.assertEqual(guided.plan_kind, DETOUR_MOVE_PLAN_KIND)
        self.assertEqual(guided.fence_mode, "none")
        self.assertEqual(fenced.fence_mode, "critical_path_window")
        self.assertEqual(guided.repair_mode, "targeted_nets_delay")
        self.assertEqual(fenced.repair_mode, "targeted_nets_delay")
        self.assertFalse(guided.allow_occupied_site_free_bel)
        self.assertFalse(fenced.allow_occupied_site_free_bel)
        self.assertLessEqual(guided.search_radius_tiles, fenced.search_radius_tiles)
        self.assertIn("preserve_unaffected_route_claims", guided.to_action_params())
        self.assertEqual(
            detour_move_attempt_action_params(
                action_id=ActionId.MOVE_DETOUR_GUIDED.value,
                params=_guided_params(),
            ),
            guided.to_action_params(),
        )

    def test_param_normalization_clamps_hard_caps(self) -> None:
        params = {
            **_guided_params(),
            "max_candidate_cells": 999,
            "max_moved_cells": 999,
            "max_candidate_sites_per_cell": 999,
            "search_radius_tiles": 999,
            "max_impacted_nets": 999,
            "max_route_repair_nets": 999,
            "max_boundary_route_cost": 999.0,
            "timeout_sec": 999,
        }

        normalized = normalize_detour_move_params(
            action_id=ActionId.MOVE_DETOUR_GUIDED.value,
            params=params,
        )

        self.assertEqual(normalized.max_moved_cells, 1)
        self.assertEqual(normalized.max_candidate_cells, 16)
        self.assertEqual(normalized.max_route_repair_nets, 12)
        self.assertEqual(normalized.timeout_sec, 240)
        self.assertIn("max_candidate_cells_capped", normalized.cap_reason_tags())
        self.assertIn("timeout_sec_capped", normalized.cap_reason_tags())

    def test_invalid_params_fail_closed(self) -> None:
        with self.assertRaisesRegex(ValueError, "unsupported_detour_move_param"):
            normalize_detour_move_params(
                action_id=ActionId.MOVE_DETOUR_GUIDED.value,
                params={**_guided_params(), "hidden_knob": 1},
            )
        with self.assertRaisesRegex(ValueError, "invalid_detour_move_limit"):
            normalize_detour_move_params(
                action_id=ActionId.MOVE_DETOUR_GUIDED.value,
                params={**_guided_params(), "max_moved_cells": 0},
            )
        with self.assertRaisesRegex(ValueError, "occupied_site_move_blocked"):
            normalize_detour_move_params(
                action_id=ActionId.MOVE_DETOUR_GUIDED_FENCE_AWARE.value,
                params={**_fenced_params(), "allow_occupied_site_free_bel": True},
            )
        with self.assertRaisesRegex(ValueError, "invalid_detour_move_fence_mode"):
            normalize_detour_move_params(
                action_id=ActionId.MOVE_DETOUR_GUIDED.value,
                params={**_guided_params(), "fence_mode": "critical_path_window"},
            )

    def test_plan_and_scope_digests_are_stable_and_scope_relevant(self) -> None:
        plan = _plan()
        equivalent = _plan(
            selected_timing_evidence={
                "path_index": 1,
                "branch_index": 0,
                "net_name": "same_hot_net",
                "detour_ratio": 3.1,
            }
        )
        changed_scope = _plan(
            target_placements=(
                {
                    "cell": "u_lut",
                    "site": "SLICE_X11Y20",
                    "bel": "B6LUT",
                },
            )
        )

        self.assertNotEqual(plan.plan_digest(), equivalent.plan_digest())
        self.assertEqual(plan.scope_digest(), equivalent.scope_digest())
        self.assertNotEqual(plan.scope_digest(), changed_scope.scope_digest())
        self.assertEqual(
            detour_move_plan_payload_digest(plan.to_worker_plan()),
            plan.plan_digest(),
        )
        self.assertEqual(detour_move_scope_digest(plan), plan.scope_digest())
        self.assertTrue(plan.plan_digest().startswith("detour-move-plan-sha256:"))
        self.assertTrue(plan.scope_digest().startswith("detour-move-scope-sha256:"))

    def test_plan_rejects_repair_scope_outside_impacted_nets(self) -> None:
        with self.assertRaisesRegex(ValueError, "detour_move_plan_over_cap"):
            _plan(repair_scope={"mode": "targeted_nets_delay", "net_names": ["other"]})

    def test_apply_response_shape_allows_structured_rejection_only(self) -> None:
        rejection = DetourMoveApplyResponse(
            status="error",
            candidate_dcp_path=None,
            source_checkpoint_identity=None,
            candidate_checkpoint_identity=None,
            movement_plan=None,
            changed_objects=None,
            repair_scope=None,
            movement_proof=None,
            plan_digest=None,
            scope_digest=None,
            rejection_reason="no_legal_target",
        )

        self.assertEqual(rejection.to_dict()["status"], "error")
        with self.assertRaisesRegex(ValueError, "detour_move_apply_rejection_reason_required"):
            DetourMoveApplyResponse(
                status="error",
                candidate_dcp_path=None,
                source_checkpoint_identity=None,
                candidate_checkpoint_identity=None,
                movement_plan=None,
                changed_objects=None,
                repair_scope=None,
                movement_proof=None,
                plan_digest=None,
                scope_digest=None,
            )

    def test_movement_proof_schema_and_digest(self) -> None:
        proof = _proof().to_dict()

        validate_movement_proof_schema(proof)
        self.assertTrue(proof["proof_digest"].startswith("detour-move-proof-sha256:"))
        self.assertEqual(proof["changed_objects"]["logical_cells"], [])
        self.assertEqual(proof["final_signoff_authority"]["equivalence_mode"], "EXACT_LOGICAL_HASH")

        tampered_digest = {**proof, "proof_digest": "detour-move-proof-sha256:" + "0" * 64}
        with self.assertRaisesRegex(ValueError, "Movement proof digest mismatch"):
            validate_movement_proof_schema(tampered_digest)

        bad = dict(proof)
        bad["changed_objects"] = {**proof["changed_objects"], "logical_nets": ["n1"]}
        bad["proof_digest"] = movement_proof_digest(bad)
        with self.assertRaisesRegex(ValueError, "changed logical objects"):
            validate_movement_proof_schema(bad)

    def test_movement_proof_rejects_false_logical_immutability_flags(self) -> None:
        for field in (
            "same_logical_cells",
            "same_logical_nets",
            "same_logical_connectivity",
        ):
            with self.subTest(field=field):
                proof = _proof().to_dict()
                proof["logical_immutability_proof"] = {
                    **proof["logical_immutability_proof"],
                    field: False,
                }
                proof["proof_digest"] = movement_proof_digest(proof)

                with self.assertRaisesRegex(
                    ValueError,
                    f"logical immutability field {field} must be true",
                ):
                    validate_movement_proof_schema(proof)


class DetourLocalMoveRecipeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="fpl26_detour_move_recipe_"))
        self.source = self.tmp / "working_best.dcp"
        self.source.write_text("source checkpoint", encoding="utf-8")
        self.source_identity = fingerprint_checkpoint(self.source).to_dict()
        self.scratch = self.tmp / "scratch_1.dcp"
        self.store = CandidateStore(self.tmp / "artifacts", benchmark_id="bench", run_id="run")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_execute_planned_repairs_saves_and_writes_movement_proof(self) -> None:
        plan = _plan_for_identity(self.source_identity).to_worker_plan()
        vivado = _DetourFakeVivado()
        worker = _DetourFakeWorker(plan=plan, source_identity=self.source_identity)

        result = DetourLocalMoveRecipe().execute_planned(
            _recipe_request(
                source_identity=self.source_identity,
                scratch=self.scratch,
                vivado=vivado,
                worker=worker,
            ),
            movement_plan=plan,
            movement_proof_store=self.store,
        )

        self.assertTrue(result.mutated)
        self.assertEqual(result.equivalence_mode, EquivalenceMode.EXACT_LOGICAL_HASH)
        self.assertEqual(result.candidate_dcp_path.resolve(), self.scratch.resolve())
        self.assertEqual(
            worker.apply_requests[0]["candidate_dcp_path"],
            self.scratch,
        )
        self.assertEqual(vivado.opened, [self.scratch.resolve()])
        self.assertEqual(
            vivado.route_runs,
            [("targeted_nets_delay", ("hot_net",), (), 180)],
        )
        self.assertEqual(vivado.saved, [self.scratch.resolve()])
        self.assertIsNotNone(result.movement_proof_artifact_path)
        proof_path = result.movement_proof_artifact_path
        assert proof_path is not None
        self.assertTrue(proof_path.exists())
        proof = result.movement_proof or {}
        self.assertEqual(
            proof["proof_stages"]["physical_repair"]["status"],
            "passed",
        )
        self.assertEqual(
            proof["final_signoff_authority"]["equivalence_mode"],
            "EXACT_LOGICAL_HASH",
        )

    def test_execute_direct_returns_structured_planner_rejection_before_apply(self) -> None:
        vivado = _DetourFakeVivado()
        worker = _DetourFakeWorker(
            plan=None,
            source_identity=self.source_identity,
            plan_rejection="detour_move_no_candidate",
        )

        result = DetourLocalMoveRecipe().execute_direct(
            _recipe_request(
                source_identity=self.source_identity,
                scratch=self.scratch,
                vivado=vivado,
                worker=worker,
            ),
            movement_proof_store=self.store,
        )

        self.assertFalse(result.mutated)
        self.assertEqual(result.failure_reason_code, "detour_move_no_candidate")
        self.assertEqual(worker.apply_requests, [])
        self.assertEqual(vivado.route_runs, [])
        self.assertFalse(list(self.store.run_dir.glob("*.movement_proof.json")))

    def test_execute_planned_writes_failed_movement_proof_on_vivado_repair_failure(self) -> None:
        plan = _plan_for_identity(self.source_identity).to_worker_plan()
        vivado = _DetourFakeVivado(repair_error=True)
        worker = _DetourFakeWorker(plan=plan, source_identity=self.source_identity)

        result = DetourLocalMoveRecipe().execute_planned(
            _recipe_request(
                source_identity=self.source_identity,
                scratch=self.scratch,
                vivado=vivado,
                worker=worker,
            ),
            movement_plan=plan,
            movement_proof_store=self.store,
        )

        self.assertFalse(result.mutated)
        self.assertEqual(result.failure_reason_code, VIVADO_REPAIR_FAILED)
        self.assertEqual(worker.reloaded, [self.source.resolve()])
        self.assertEqual(vivado.opened[-1], self.source.resolve())
        self.assertIsNotNone(result.movement_proof_artifact_path)
        proof = result.movement_proof or {}
        self.assertEqual(
            proof["proof_stages"]["physical_repair"]["status"],
            "failed",
        )
        self.assertEqual(
            proof["proof_stages"]["physical_repair"]["failure_reason_code"],
            VIVADO_REPAIR_FAILED,
        )

    def test_repair_failure_proof_write_failure_still_cleans_up(self) -> None:
        plan = _plan_for_identity(self.source_identity).to_worker_plan()
        vivado = _DetourFakeVivado(repair_error=True)
        worker = _DetourFakeWorker(plan=plan, source_identity=self.source_identity)

        result = DetourLocalMoveRecipe().execute_planned(
            _recipe_request(
                source_identity=self.source_identity,
                scratch=self.scratch,
                vivado=vivado,
                worker=worker,
            ),
            movement_plan=plan,
            movement_proof_store=_FailingMovementProofStore(),
        )

        self.assertFalse(result.mutated)
        self.assertEqual(result.failure_reason_code, MOVEMENT_PROOF_WRITE_FAILED)
        self.assertEqual(worker.reloaded, [self.source.resolve()])
        self.assertEqual(vivado.opened[-1], self.source.resolve())
        self.assertIsNone(result.movement_proof_artifact_path)
        self.assertIsNone(result.movement_proof)
        self.assertIsNotNone(result.vivado_repair)
        assert result.vivado_repair is not None
        self.assertEqual(result.vivado_repair["status"], "failed")
        self.assertEqual(
            result.vivado_repair["failure_reason_code"],
            VIVADO_REPAIR_FAILED,
        )
        self.assertIn("movement_proof_write_error", result.vivado_repair)

    def test_direct_cleanup_requires_reload_identity_proof(self) -> None:
        plan = _plan_for_identity(self.source_identity).to_worker_plan()
        vivado = _DetourFakeVivado(repair_error=True)
        worker = _DetourFakeWorker(
            plan=plan,
            source_identity=self.source_identity,
            reload_response={"status": "ok"},
        )

        with self.assertRaisesRegex(
            DetourLocalMoveCleanupError,
            "did not return path/current_path, byte_count, and sha256",
        ):
            DetourLocalMoveRecipe().execute_planned(
                _recipe_request(
                    source_identity=self.source_identity,
                    scratch=self.scratch,
                    vivado=vivado,
                    worker=worker,
                ),
                movement_plan=plan,
                movement_proof_store=self.store,
            )
        self.assertEqual(worker.reloaded, [self.source.resolve()])

    def test_direct_cleanup_rejects_reload_identity_mismatch(self) -> None:
        plan = _plan_for_identity(self.source_identity).to_worker_plan()
        vivado = _DetourFakeVivado(repair_error=True)
        worker = _DetourFakeWorker(
            plan=plan,
            source_identity=self.source_identity,
            reload_response={
                "current_path": str(self.source),
                "byte_count": self.source_identity["byte_count"],
                "sha256": "0" * 64,
            },
        )

        with self.assertRaisesRegex(
            DetourLocalMoveCleanupError,
            "sha256 mismatch",
        ):
            DetourLocalMoveRecipe().execute_planned(
                _recipe_request(
                    source_identity=self.source_identity,
                    scratch=self.scratch,
                    vivado=vivado,
                    worker=worker,
                ),
                movement_plan=plan,
                movement_proof_store=self.store,
            )
        self.assertEqual(worker.reloaded, [self.source.resolve()])


def _guided_params() -> dict:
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


def _fenced_params() -> dict:
    return {
        **_guided_params(),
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


def _identity() -> dict:
    return {"path": "working_best.dcp", "byte_count": 12, "sha256": "a" * 64}


def _plan(**overrides) -> DetourMovePlan:
    normalized = normalize_detour_move_params(
        action_id=ActionId.MOVE_DETOUR_GUIDED.value,
        params=_guided_params(),
    )
    values = {
        "action_id": ActionId.MOVE_DETOUR_GUIDED.value,
        "preset_ref": ActionId.MOVE_DETOUR_GUIDED.value,
        "normalized_params": normalized,
        "source_checkpoint_identity": _identity(),
        "feature_snapshot_evidence": _feature_snapshot_evidence(),
        "selected_timing_evidence": {
            "path_index": 1,
            "branch_index": 0,
            "net_name": "hot_net",
            "detour_ratio": 3.1,
        },
        "moved_cells": (
            {
                "cell": "u_lut",
                "cell_kind": "lut",
                "site": "SLICE_X10Y20",
                "bel": "A6LUT",
            },
        ),
        "target_placements": (
            {
                "cell": "u_lut",
                "site": "SLICE_X10Y21",
                "bel": "A6LUT",
            },
        ),
        "target_legality_evidence": {"status": "legal_empty_site"},
        "fence_evidence": {"fence_mode": "none"},
        "impacted_nets": ("hot_net",),
        "repair_scope": {"mode": "targeted_nets_delay", "net_names": ["hot_net"]},
        "route_preservation_claims": {"unaffected_routes_preserved": True},
        "planner_score": 0.75,
        "planner_score_components": {"detour_relief": 0.8},
        "rejected_counts_by_reason": {"fixed_cell": 2},
        "rejected_candidate_summaries": (
            {"cell": "u_locked", "reason": "fixed_cell"},
        ),
        "placement_bucket_summary": {"legal_empty_site": 1},
    }
    values.update(overrides)
    return DetourMovePlan(**values)


def _plan_for_identity(identity: Mapping[str, Any]) -> DetourMovePlan:
    return _plan(source_checkpoint_identity=dict(identity))


def _feature_snapshot_evidence() -> dict:
    return {
        "snapshot_contract": "p7_detour_feature_snapshot_v1",
        "snapshot_identity_status": "not_declared",
        "max_detour_ratio": 3.2,
        "route_fragility_score": 0.3,
        "critical_region_clb_site_headroom": 0.45,
        "feature_snapshot_detour_pressure_score": 0.64,
    }


def _proof() -> DetourMoveProof:
    plan = _plan()
    params = plan.normalized_params.to_action_params()
    return DetourMoveProof(
        candidate_id="0001_move-detour-guided",
        iteration=1,
        action_id=ActionId.MOVE_DETOUR_GUIDED.value,
        preset_ref=ActionId.MOVE_DETOUR_GUIDED.value,
        action_params=params,
        selected_planner_caps=params,
        source_checkpoint_identity=_identity(),
        candidate_checkpoint_identity={
            "path": "scratch.dcp",
            "byte_count": 13,
            "sha256": "b" * 64,
        },
        plan_digest=plan.plan_digest(),
        scope_digest=plan.scope_digest(),
        movement_type="existing_cell_physical_move",
        reason_tags=("detour_reduction",),
        selected_actual_values={
            "moved_cell_count": 1,
            "impacted_net_count": 1,
            "repair_net_count": 1,
        },
        planner_evidence={
            "plan_kind": "detour_local_move_v1",
            "planner_score": 0.75,
        },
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


def _proof_for_plan(
    *,
    plan: Mapping[str, Any],
    source_identity: Mapping[str, Any],
    candidate_identity: Mapping[str, Any],
    action_params: Mapping[str, Any],
) -> dict[str, Any]:
    payload = DetourMoveProof(
        candidate_id="0001_move-detour-guided",
        iteration=1,
        action_id=ActionId.MOVE_DETOUR_GUIDED.value,
        preset_ref=ActionId.MOVE_DETOUR_GUIDED.value,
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
        planner_evidence={
            "plan_kind": "detour_local_move_v1",
            "planner_score": 0.75,
        },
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
        changed_objects=_detour_changed_objects(),
        vivado_repair_scope=_detour_repair_scope(),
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
    return payload


def _detour_changed_objects() -> dict[str, list[str]]:
    return {
        "logical_cells": [],
        "logical_nets": [],
        "physical_cells": ["u_lut"],
        "physical_nets": ["hot_net"],
        "site_instances": ["SLICE_X10Y20", "SLICE_X10Y21"],
    }


def _detour_repair_scope() -> dict[str, Any]:
    return {
        "mode": "targeted_nets_delay",
        "net_names": ["hot_net"],
        "cell_names": ["u_lut"],
        "pin_names": [],
    }


def _recipe_request(
    *,
    source_identity: Mapping[str, Any],
    scratch: Path,
    vivado: object,
    worker: object,
) -> RecipeExecutionRequest:
    return RecipeExecutionRequest(
        candidate_id="0001_move-detour-guided",
        iteration=1,
        catalog_entry=ActionCatalogEntry(
            action_id=ActionId.MOVE_DETOUR_GUIDED.value,
            params=_guided_params(),
            estimated_runtime_sec=180,
            estimated_risk="medium",
            required_equivalence_mode=EquivalenceMode.EXACT_LOGICAL_HASH,
            implementation_phase=7,
            implementation_status=ImplementationStatus.IMPLEMENTED,
            preset_ref=ActionId.MOVE_DETOUR_GUIDED.value,
        ),
        snapshot=_DetourSnapshot(),
        scratch_checkpoint_path=scratch,
        contest_clock="clk_fpl26contest",
        vivado_session=vivado,
        rw_worker=worker,
        critical_paths=(_contest_path(),),
        open_checkpoint_before_execution=False,
        source_checkpoint_identity=dict(source_identity),
    )


class _Response:
    def __init__(self, result: Mapping[str, Any]) -> None:
        self.result = dict(result)


class _DetourSnapshot:
    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "benchmark_id": "bench",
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


class _DetourFakeWorker:
    def __init__(
        self,
        *,
        plan: Mapping[str, Any] | None,
        source_identity: Mapping[str, Any],
        plan_rejection: str | None = None,
        reload_response: Mapping[str, Any] | None = None,
    ) -> None:
        self.plan = dict(plan) if isinstance(plan, Mapping) else None
        self.source_identity = dict(source_identity)
        self.plan_rejection = plan_rejection
        self.reload_response = dict(reload_response) if reload_response is not None else None
        self.plan_requests: list[dict[str, Any]] = []
        self.apply_requests: list[dict[str, Any]] = []
        self.reloaded: list[Path] = []

    def detour_move_plan(self, **kwargs):
        self.plan_requests.append(kwargs)
        if self.plan_rejection is not None:
            return _Response({"status": "error", "rejection_reason": self.plan_rejection})
        assert self.plan is not None
        return _Response({"status": "ok", "movement_plan": self.plan})

    def detour_move_apply(self, **kwargs):
        self.apply_requests.append(kwargs)
        candidate = Path(kwargs["candidate_dcp_path"])
        candidate.write_text("rw candidate", encoding="utf-8")
        candidate_identity = fingerprint_checkpoint(candidate).to_dict()
        plan = dict(kwargs["movement_plan"])
        action_params = dict(kwargs["action_params"])
        return _Response(
            {
                "schema_version": 1,
                "status": "ok",
                "candidate_dcp_path": str(candidate),
                "source_checkpoint_identity": self.source_identity,
                "candidate_checkpoint_identity": candidate_identity,
                "movement_plan": plan,
                "changed_objects": _detour_changed_objects(),
                "repair_scope": _detour_repair_scope(),
                "movement_proof": _proof_for_plan(
                    plan=plan,
                    source_identity=self.source_identity,
                    candidate_identity=candidate_identity,
                    action_params=action_params,
                ),
                "plan_digest": plan["plan_digest"],
                "scope_digest": plan["scope_digest"],
            }
        )

    def reload_from(self, dcp_path: str | Path):
        path = Path(dcp_path).resolve()
        self.reloaded.append(path)
        if self.reload_response is not None:
            return _Response(self.reload_response)
        identity = fingerprint_checkpoint(path)
        return _Response(identity.to_dict() | {"current_path": str(identity.path)})


class _FailingMovementProofStore:
    def write_movement_proof(self, payload: Mapping[str, Any]) -> Path:
        raise OSError("movement proof store unavailable")


class _DetourFakeVivado:
    def __init__(self, *, repair_error: bool = False) -> None:
        self.repair_error = repair_error
        self.opened: list[Path] = []
        self.route_runs: list[tuple[str, tuple[str, ...], tuple[str, ...], int]] = []
        self.saved: list[Path] = []

    def open_checkpoint(self, dcp_path: str | Path) -> None:
        self.opened.append(Path(dcp_path).resolve())

    def run_route_repair(
        self,
        *,
        repair_mode: str,
        net_names,
        pin_names=(),
        timeout_sec: int,
    ) -> object:
        self.route_runs.append(
            (repair_mode, tuple(net_names), tuple(pin_names), timeout_sec)
        )
        if self.repair_error:
            raise RuntimeError("route repair failed")
        return object()

    def save_checkpoint(self, dcp_path: str | Path) -> object:
        path = Path(dcp_path)
        path.write_text("vivado repaired candidate", encoding="utf-8")
        self.saved.append(path.resolve())
        return object()


def _contest_path() -> ContestCriticalPath:
    return ContestCriticalPath(
        path_index=1,
        slack_ns=-0.1,
        requirement_ns=4.0,
        datapath_delay_ns=4.1,
        net_delay_ns=2.6,
        logic_delay_ns=1.5,
        logic_levels=3,
        group="clk_fpl26contest",
        startpoint_pin="top/src_lut/I0",
        endpoint_pin="top/sink_ff/D",
        pins=("top/src_lut/O", "top/sink_ff/D"),
        cells=("top/src_lut", "top/sink_ff"),
        nets=("top/hot_detour_net",),
        net_source_pins=("top/src_lut/O",),
        net_sink_pins=("top/sink_ff/D",),
    )


if __name__ == "__main__":
    unittest.main()
