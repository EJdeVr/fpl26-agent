from __future__ import annotations

import unittest

from fpl26_agent.recipes.detour_local_move import (
    DETOUR_MOVE_PLAN_KIND,
    DetourMoveApplyResponse,
    DetourMovePlan,
    DetourMoveProof,
    detour_move_attempt_action_params,
    detour_move_plan_payload_digest,
    detour_move_scope_digest,
    is_detour_move_action,
    movement_proof_digest,
    normalize_detour_move_params,
    validate_movement_proof_schema,
)
from fpl26_agent.types import ActionId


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


if __name__ == "__main__":
    unittest.main()
