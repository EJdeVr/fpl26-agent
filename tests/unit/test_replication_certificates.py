from __future__ import annotations

import json
import shutil
import unittest
from pathlib import Path

from fpl26_agent.types import EquivalenceReasonCode
from fpl26_agent.validation.recipe_certificates import (
    REPLICATION_CERTIFICATE_INVALID,
    REPLICATION_CERTIFICATE_UNSUPPORTED,
    REPLICATION_CERTIFICATE_VALID,
    replication_certificate_digest,
    validate_replication_certificate,
)
from tests.p6_replication_fixtures import (
    clone_certificate,
    refresh_digest,
    replication_certificate,
    write_checkpoint_pair,
)


class ReplicationCertificateValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path("tests/unit/_tmp_p6_replication_certificates")
        shutil.rmtree(self.root, ignore_errors=True)
        self.root.mkdir(parents=True)
        self.before, self.after = write_checkpoint_pair(self.root)

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def test_valid_representative_certificates_pass_for_all_variants(self) -> None:
        for replication_type in (
            "ff_driver_fanout_replication_v1",
            "lut_cell_replication_v1",
            "equivalent_driver_rewire_v1",
            "short_cone_replication_v1",
        ):
            with self.subTest(replication_type=replication_type):
                certificate = replication_certificate(
                    self.before,
                    self.after,
                    replication_type=replication_type,
                )
                path = self._write(certificate)

                result = validate_replication_certificate(
                    certificate_path=path,
                    candidate_id=certificate["candidate_id"],
                    iteration=certificate["iteration"],
                    action_id=certificate["action_id"],
                    before_checkpoint=self.before,
                    after_checkpoint=self.after,
                )

                self.assertTrue(result.ok, result.detail)
                self.assertEqual(result.reason, EquivalenceReasonCode.RECIPE_CERTIFICATE_MATCH)
                self.assertEqual(result.status, REPLICATION_CERTIFICATE_VALID)

    def test_synthetic_rich_short_cone_one_and_two_copy_proofs_pass(self) -> None:
        for replica_count in (1, 2):
            with self.subTest(replica_count=replica_count):
                certificate = replication_certificate(
                    self.before,
                    self.after,
                    replication_type="short_cone_replication_v1",
                    short_cone_replica_count=replica_count,
                )

                result = self._validate(certificate)

                self.assertTrue(result.ok, result.detail)
                self.assertEqual(result.status, REPLICATION_CERTIFICATE_VALID)

    def test_weak_short_cone_proof_is_rejected(self) -> None:
        certificate = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        proof = certificate["variant_proof"]["short_cone_clone"]
        for key in (
            "planned_replica_count",
            "planned_cone_copy_placements",
            "actual_cone_copy_clone_mapping",
            "actual_replica_placements",
            "internal_net_mapping_by_copy",
            "root_output_net_by_copy",
            "root_output_driver_pin_by_copy",
            "grouped_sink_proofs",
            "changed_objects",
            "topology_score_components",
            "short_cone_actual_topology",
        ):
            del proof[key]
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertIn("schema violation", result.detail)

    def test_ff_certificate_accepts_controlled_clone_worker_method(self) -> None:
        certificate = replication_certificate(self.before, self.after)
        certificate["worker_evidence"]["method"] = "controlled_ff_clone_v1"
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertTrue(result.ok, result.detail)
        self.assertEqual(result.status, REPLICATION_CERTIFICATE_VALID)

    def test_certificate_requires_post_apply_topology_proof(self) -> None:
        certificate = replication_certificate(self.before, self.after)
        del certificate["worker_evidence"]["proof_stages"]["post_apply_topology"]
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertIn("post_apply_topology", result.detail)

    def test_certificate_rejects_unproven_post_apply_topology(self) -> None:
        certificate = replication_certificate(self.before, self.after)
        certificate["worker_evidence"]["proof_stages"]["post_apply_topology"][
            "status"
        ] = "post_apply_boundary_net_mismatch"
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertIn("post_apply_topology proof must be proven", result.detail)

    def test_certificate_accepts_speculative_pre_apply_with_proven_post_apply(self) -> None:
        certificate = replication_certificate(self.before, self.after)
        certificate["worker_evidence"]["proof_stages"]["pre_apply_admission"][
            "status"
        ] = "admitted_speculative"
        certificate["worker_evidence"]["proof_stages"]["pre_apply_admission"][
            "admission"
        ] = "site_local_d_try_then_prove"
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertTrue(result.ok, result.detail)

    def test_mismatched_identity_fails_closed(self) -> None:
        certificate = replication_certificate(self.before, self.after)
        certificate["source_checkpoint_identity"]["sha256"] = "f" * 64
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertEqual(result.reason, EquivalenceReasonCode.RECIPE_CERTIFICATE_INVALID)
        self.assertEqual(result.status, REPLICATION_CERTIFICATE_INVALID)
        self.assertIn("source checkpoint identity mismatch", result.detail)

    def test_unsupported_replication_type_is_unsupported_certificate_mode(self) -> None:
        certificate = replication_certificate(self.before, self.after)
        certificate["replication_type"] = "unsafe_global_replication_v1"
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertEqual(result.reason, EquivalenceReasonCode.UNSUPPORTED_CERTIFICATE_MODE)
        self.assertEqual(result.status, REPLICATION_CERTIFICATE_UNSUPPORTED)

    def test_duplicate_sink_partition_fails_closed(self) -> None:
        certificate = replication_certificate(self.before, self.after)
        duplicate = clone_certificate(certificate)
        duplicate["sink_partition"][1]["sink_logical_pins"] = [
            "top/sink_a/D",
            "top/sink_c/D",
        ]
        refresh_digest(duplicate)

        result = self._validate(duplicate)

        self.assertFalse(result.ok)
        self.assertIn("sink partition", result.detail)

    def test_missing_sink_partition_fails_closed(self) -> None:
        certificate = replication_certificate(self.before, self.after)
        missing = clone_certificate(certificate)
        missing["sink_partition"][1]["sink_logical_pins"] = ["top/sink_b/D"]
        refresh_digest(missing)

        result = self._validate(missing)

        self.assertFalse(result.ok)
        self.assertIn("sink partition", result.detail)

    def test_missing_boundary_pin_fails_closed(self) -> None:
        certificate = replication_certificate(self.before, self.after)
        certificate["preserved_boundary_pins"] = []
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertIn("preserved_boundary_pins", result.detail)

    def test_ff_boundary_pin_proof_requires_required_source_pins(self) -> None:
        for pin_name in ("D", "C", "CE", "R"):
            with self.subTest(pin_name=pin_name):
                certificate = replication_certificate(self.before, self.after)
                certificate["preserved_boundary_pins"] = [
                    item
                    for item in certificate["preserved_boundary_pins"]
                    if item["source_pin"] != f"top/src_ff/{pin_name}"
                ]
                refresh_digest(certificate)

                result = self._validate(certificate)

                self.assertFalse(result.ok)
                self.assertIn(f"missing preserved {pin_name} pin", result.detail)

    def test_ff_boundary_pin_proof_requires_supported_primitive_type(self) -> None:
        certificate = replication_certificate(self.before, self.after)
        certificate["source_object"]["primitive_type"] = None
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertIn("supported source FF primitive_type", result.detail)

    def test_ff_clone_proof_requires_property_preservation(self) -> None:
        certificate = replication_certificate(self.before, self.after)
        certificate["variant_proof"]["ff_driver_fanout"]["cell_property_preservation"][0][
            "replica_properties"
        ]["INIT"] = "1'b1"
        certificate["variant_proof"]["ff_driver_fanout"]["cell_property_preservation"][0][
            "preservation_status"
        ] = "failed"
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertIn("cell_property_preservation", result.detail)

    def test_ff_boundary_pin_proof_requires_every_replica(self) -> None:
        certificate = replication_certificate(self.before, self.after)
        replica = clone_certificate(certificate["replica_map"][0])
        replica["replica_id"] = "replica_1"
        replica["replica_driver_cell"] = "top/src_ff_rep1"
        replica["replica_driver_pin"] = "top/src_ff_rep1/O"
        replica["replica_net"] = "top/src_ff_rep1/fanout_net"
        certificate["replica_map"].append(replica)
        certificate["variant_proof"]["ff_driver_fanout"]["replica_ffs"].append(
            "top/src_ff_rep1"
        )
        certificate["variant_proof"]["ff_driver_fanout"][
            "cell_property_preservation"
        ].append(
            {
                "source_cell": "top/src_ff",
                "replica_cell": "top/src_ff_rep1",
                "primitive_type": "FDRE",
                "properties": {"INIT": "1'b0"},
                "replica_properties": {"INIT": "1'b0"},
                "preservation_status": "proven",
            }
        )
        certificate["selected_actual_values"]["selected_replica_count"] = 2
        certificate["selected_actual_values"]["changed_cell_count"] = 2
        certificate["selected_actual_values"]["changed_net_count"] = 3
        certificate["selected_planner_caps"]["max_replicas"] = 2
        certificate["changed_objects"]["logical_cells"] = [
            "top/src_ff_rep0",
            "top/src_ff_rep1",
        ]
        certificate["changed_objects"]["physical_cells"] = [
            "top/src_ff_rep0",
            "top/src_ff_rep1",
        ]
        certificate["changed_objects"]["logical_nets"] = [
            "top/src_ff/fanout_net",
            "top/src_ff_rep0/fanout_net",
            "top/src_ff_rep1/fanout_net",
        ]
        certificate["changed_objects"]["physical_nets"] = [
            "top/src_ff/fanout_net",
            "top/src_ff_rep0/fanout_net",
            "top/src_ff_rep1/fanout_net",
        ]
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertIn("missing preserved D pin for top/src_ff_rep1", result.detail)

    def test_unsupported_source_object_fails_closed(self) -> None:
        certificate = replication_certificate(self.before, self.after)
        certificate["source_object"]["source_object_kind"] = "clock"
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertEqual(result.reason, EquivalenceReasonCode.RECIPE_CERTIFICATE_INVALID)
        self.assertIn("source_object", result.detail)

    def test_lut_certificate_requires_preserved_boundary_inputs_and_placements(self) -> None:
        certificate = replication_certificate(
            self.before,
            self.after,
            replication_type="lut_cell_replication_v1",
        )
        certificate["preserved_boundary_pins"] = [
            item
            for item in certificate["preserved_boundary_pins"]
            if item["source_pin"] != "top/src_lut/I1"
        ]
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertIn("boundary_input_pins are not preserved", result.detail)

        placement_mismatch = replication_certificate(
            self.before,
            self.after,
            replication_type="lut_cell_replication_v1",
        )
        placement_mismatch["variant_proof"]["lut_cell_clone"]["replica_placements"] = []
        refresh_digest(placement_mismatch)

        result = self._validate(placement_mismatch)

        self.assertFalse(result.ok)
        self.assertIn("replica_placements", result.detail)

    def test_lut_rich_certificate_proof_passes(self) -> None:
        certificate = replication_certificate(
            self.before,
            self.after,
            replication_type="lut_cell_replication_v1",
        )
        proof = certificate["variant_proof"]["lut_cell_clone"]

        result = self._validate(certificate)

        self.assertTrue(result.ok, result.detail)
        for key in (
            "source_lut",
            "connected_input_pins",
            "boundary_input_net_evidence",
            "planned_replicas",
            "actual_replicas",
            "grouped_sink_proofs",
            "changed_objects",
            "topology_score_components",
        ):
            self.assertIn(key, proof)

    def test_lut_old_weak_proof_is_rejected(self) -> None:
        certificate = replication_certificate(
            self.before,
            self.after,
            replication_type="lut_cell_replication_v1",
        )
        proof = certificate["variant_proof"]["lut_cell_clone"]
        for key in (
            "source_lut",
            "connected_input_pins",
            "boundary_input_net_evidence",
            "planned_replicas",
            "actual_replicas",
            "grouped_sink_proofs",
            "changed_objects",
            "topology_score_components",
        ):
            del proof[key]
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertIn("source_lut", result.detail)
        self.assertIn("boundary_input_net_evidence", result.detail)
        self.assertIn("actual_replicas", result.detail)

    def test_lut_certificate_requires_boundary_input_net_evidence(self) -> None:
        certificate = replication_certificate(
            self.before,
            self.after,
            replication_type="lut_cell_replication_v1",
        )
        del certificate["variant_proof"]["lut_cell_clone"]["boundary_input_net_evidence"]
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertIn("boundary_input_net_evidence", result.detail)

    def test_lut_certificate_requires_actual_replica_init_and_mapping(self) -> None:
        missing_init = replication_certificate(
            self.before,
            self.after,
            replication_type="lut_cell_replication_v1",
        )
        missing_init["variant_proof"]["lut_cell_clone"]["actual_replicas"][0]["init"] = ""
        refresh_digest(missing_init)

        result = self._validate(missing_init)

        self.assertFalse(result.ok)
        self.assertIn("init", result.detail)

        missing_mapping = replication_certificate(
            self.before,
            self.after,
            replication_type="lut_cell_replication_v1",
        )
        missing_mapping["variant_proof"]["lut_cell_clone"]["actual_replicas"][0][
            "logical_pin_mapping"
        ] = {}
        refresh_digest(missing_mapping)

        result = self._validate(missing_mapping)

        self.assertFalse(result.ok)
        self.assertIn("logical_pin_mapping", result.detail)

    def test_lut_certificate_requires_actual_copied_pin_mapping(self) -> None:
        certificate = replication_certificate(
            self.before,
            self.after,
            replication_type="lut_cell_replication_v1",
        )
        proof = certificate["variant_proof"]["lut_cell_clone"]
        self.assertEqual(
            proof["logical_pin_mapping"],
            {"A1": "I0", "A2": "I1", "O6": "O"},
        )
        self.assertEqual(
            proof["replica_logical_pin_mapping"]["replica_0"],
            proof["logical_pin_mapping"],
        )

        identity_only = replication_certificate(
            self.before,
            self.after,
            replication_type="lut_cell_replication_v1",
        )
        identity_only["variant_proof"]["lut_cell_clone"][
            "logical_pin_mapping"
        ] = {"I0": "I0", "I1": "I1"}
        identity_only["variant_proof"]["lut_cell_clone"][
            "replica_logical_pin_mapping"
        ] = {"replica_0": {"I0": "I0", "I1": "I1"}}
        refresh_digest(identity_only)

        result = self._validate(identity_only)

        self.assertFalse(result.ok)
        self.assertIn("physical-to-logical", result.detail)

        missing_boundary_mapping = replication_certificate(
            self.before,
            self.after,
            replication_type="lut_cell_replication_v1",
        )
        missing_boundary_mapping["variant_proof"]["lut_cell_clone"][
            "logical_pin_mapping"
        ]["A2"] = "I2"
        missing_boundary_mapping["variant_proof"]["lut_cell_clone"][
            "replica_logical_pin_mapping"
        ]["replica_0"]["A2"] = "I2"
        refresh_digest(missing_boundary_mapping)

        result = self._validate(missing_boundary_mapping)

        self.assertFalse(result.ok)
        self.assertIn("does not cover boundary inputs", result.detail)

        corrupt_replica_mapping = replication_certificate(
            self.before,
            self.after,
            replication_type="lut_cell_replication_v1",
        )
        corrupt_replica_mapping["variant_proof"]["lut_cell_clone"][
            "replica_logical_pin_mapping"
        ]["replica_0"]["A2"] = "I2"
        refresh_digest(corrupt_replica_mapping)

        result = self._validate(corrupt_replica_mapping)

        self.assertFalse(result.ok)
        self.assertIn("replica_logical_pin_mapping", result.detail)

    def test_equivalent_driver_certificate_requires_structural_nonstate_proof(self) -> None:
        certificate = replication_certificate(
            self.before,
            self.after,
            replication_type="equivalent_driver_rewire_v1",
        )
        certificate["variant_proof"]["equivalent_driver_rewire"][
            "structural_equivalence_proof"
        ]["method"] = "similar_lut_names_heuristic"
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertIn("same_lut_init_and_inputs_v1", result.detail)

        boundary_mismatch = replication_certificate(
            self.before,
            self.after,
            replication_type="equivalent_driver_rewire_v1",
        )
        boundary_mismatch["preserved_boundary_pins"][0][
            "equivalent_pin"
        ] = "top/other_equiv/A"
        refresh_digest(boundary_mismatch)

        result = self._validate(boundary_mismatch)

        self.assertFalse(result.ok)
        self.assertIn("boundary equivalence", result.detail)

        no_state_heuristic = replication_certificate(
            self.before,
            self.after,
            replication_type="equivalent_driver_rewire_v1",
        )
        no_state_heuristic["variant_proof"]["equivalent_driver_rewire"][
            "no_state_divergence_proof"
        ]["method"] = "heuristic_same_name"
        refresh_digest(no_state_heuristic)

        result = self._validate(no_state_heuristic)

        self.assertFalse(result.ok)
        self.assertIn("no_state_divergence_proof", result.detail)

    def test_equivalent_driver_structural_proof_requires_semantic_fields(self) -> None:
        for field_name in ("primitive_type", "init", "input_net_by_pin"):
            with self.subTest(field_name=field_name):
                certificate = replication_certificate(
                    self.before,
                    self.after,
                    replication_type="equivalent_driver_rewire_v1",
                )
                structural = certificate["variant_proof"]["equivalent_driver_rewire"][
                    "structural_equivalence_proof"
                ]
                structural.pop(field_name)
                refresh_digest(certificate)

                result = self._validate(certificate)

                self.assertFalse(result.ok)
                self.assertIn(field_name, result.detail)

        empty_input_map = replication_certificate(
            self.before,
            self.after,
            replication_type="equivalent_driver_rewire_v1",
        )
        empty_input_map["variant_proof"]["equivalent_driver_rewire"][
            "structural_equivalence_proof"
        ]["input_net_by_pin"] = {}
        refresh_digest(empty_input_map)

        result = self._validate(empty_input_map)

        self.assertFalse(result.ok)
        self.assertIn("input_net_by_pin", result.detail)

    def test_equivalent_driver_structural_digest_is_recomputed_from_semantic_fields(self) -> None:
        certificate = replication_certificate(
            self.before,
            self.after,
            replication_type="equivalent_driver_rewire_v1",
        )
        structural = certificate["variant_proof"]["equivalent_driver_rewire"][
            "structural_equivalence_proof"
        ]
        structural["input_net_by_pin"]["A"] = "top/other_shared_a"
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertIn("structural proof digest mismatch", result.detail)

    def test_equivalent_driver_certificate_requires_planned_and_actual_reassignment(self) -> None:
        for field_name in ("planned_sink_reassignment", "actual_sink_reassignment"):
            with self.subTest(field_name=field_name):
                certificate = replication_certificate(
                    self.before,
                    self.after,
                    replication_type="equivalent_driver_rewire_v1",
                )
                certificate["variant_proof"]["equivalent_driver_rewire"].pop(field_name)
                refresh_digest(certificate)

                result = self._validate(certificate)

                self.assertFalse(result.ok)
                self.assertIn(field_name, result.detail)

        incomplete_actual = replication_certificate(
            self.before,
            self.after,
            replication_type="equivalent_driver_rewire_v1",
        )
        actual = incomplete_actual["variant_proof"]["equivalent_driver_rewire"][
            "actual_sink_reassignment"
        ]
        actual["top/alt_equiv/O"] = ["top/sink_b/D"]
        refresh_digest(incomplete_actual)

        result = self._validate(incomplete_actual)

        self.assertFalse(result.ok)
        self.assertIn("actual_sink_reassignment", result.detail)

    def test_equivalent_driver_certificate_requires_changed_scope_and_alt_net_preservation(self) -> None:
        changed_mismatch = replication_certificate(
            self.before,
            self.after,
            replication_type="equivalent_driver_rewire_v1",
        )
        proof = changed_mismatch["variant_proof"]["equivalent_driver_rewire"]
        proof["changed_objects"]["logical_nets"] = [
            net for net in proof["changed_objects"]["logical_nets"] if net != "top/alt_equiv/fanout_net"
        ]
        refresh_digest(changed_mismatch)

        result = self._validate(changed_mismatch)

        self.assertFalse(result.ok)
        self.assertIn("changed_objects", result.detail)

        lost_existing_sink = replication_certificate(
            self.before,
            self.after,
            replication_type="equivalent_driver_rewire_v1",
        )
        before_after = lost_existing_sink["variant_proof"]["equivalent_driver_rewire"][
            "alternative_net_before_after"
        ]
        before_after["sink_site_pins_after"] = ["SLICE_X40Y10/B", "SLICE_X42Y12/C"]
        before_after["preserved_existing_sink_site_pins"] = []
        before_after["preserved_existing_sinks"] = False
        before_after["after_fanout"] = 2
        refresh_digest(lost_existing_sink)

        result = self._validate(lost_existing_sink)

        self.assertFalse(result.ok)
        self.assertIn("alternative net existing sinks", result.detail)

    def test_equivalent_driver_certificate_allows_large_full_proof_with_bounded_moved_group(self) -> None:
        certificate = replication_certificate(
            self.before,
            self.after,
            replication_type="equivalent_driver_rewire_v1",
        )
        self._replace_equivalent_driver_sink_groups(
            certificate,
            original_count=5,
            moved_count=2,
        )
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertTrue(result.ok, result.detail)

    def test_equivalent_driver_certificate_accepts_structured_no_gain_diagnosis(self) -> None:
        certificate = replication_certificate(
            self.before,
            self.after,
            replication_type="equivalent_driver_rewire_v1",
        )
        topology = certificate["variant_proof"]["equivalent_driver_rewire"][
            "topology_score_components"
        ]
        topology["equivalent_driver_no_gain_diagnosis"] = {
            "diagnosis_schema": "equivalent_driver_no_gain_diagnosis_v1",
            "diagnosis_scope": "pre_vivado_candidate_expectation",
            "source_fanout_relief": 0.125,
            "source_route_span_reduction": 0.25,
            "alternative_driver_distance_benefit": 0.5,
            "alternative_net_fanout_before": 8,
            "alternative_net_fanout_growth_count": 2,
            "alternative_net_fanout_growth_penalty": 0.2,
            "destination_existing_sink_count": 8,
            "destination_post_move_sink_count": 10,
            "destination_route_pip_count": 40,
            "destination_victim_regression_status": "unavailable_pre_apply_no_mutated_route_tree",
            "current_wiring_candidate_present": True,
            "current_wiring_candidate_won": False,
            "critical_sink_moved_to_alternative": True,
            "rw_timing_model_status": "complete",
            "rw_timing_output_model_status": "complete",
            "rw_timing_expected_effective_benefit_ps": 42.0,
            "rw_timing_candidate_ordering_score": 0.375,
            "rw_timing_rank_penalty_reason": "",
            "equivalent_driver_ed_only_sandbox_removed": True,
            "equivalent_driver_sandbox_status": "complete",
            "equivalent_driver_sandbox_effective_benefit_ps": -12.5,
            "equivalent_driver_sandbox_regression_detected": True,
            "rw_timing_not_post_route_signoff": True,
            "vivado_fmax_result": "pending_promotion_gate",
            "final_truth": "vivado_promotion_gate_contest_fmax_route_hold_pulse_equivalence",
        }
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertTrue(result.ok, result.detail)

    def test_equivalent_driver_certificate_rejects_over_cap_moved_group(self) -> None:
        certificate = replication_certificate(
            self.before,
            self.after,
            replication_type="equivalent_driver_rewire_v1",
        )
        self._replace_equivalent_driver_sink_groups(
            certificate,
            original_count=1,
            moved_count=5,
        )
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertIn("moved sink group exceeds max_candidate_sinks", result.detail)

    def test_certificate_rejects_full_sink_proof_above_group_cap(self) -> None:
        certificate = replication_certificate(
            self.before,
            self.after,
            replication_type="equivalent_driver_rewire_v1",
        )
        self._replace_equivalent_driver_sink_groups(
            certificate,
            original_count=11,
            moved_count=2,
        )
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertIn(
            "candidate sink count exceeds max_candidate_sinks times max_sink_groups",
            result.detail,
        )

    def test_broad_control_source_object_fails_closed(self) -> None:
        certificate = replication_certificate(self.before, self.after)
        certificate["source_object"]["is_broad_control"] = True
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertEqual(result.reason, EquivalenceReasonCode.RECIPE_CERTIFICATE_INVALID)
        self.assertIn("is_broad_control", result.detail)

    def test_over_cap_cone_fails_closed(self) -> None:
        certificate = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        certificate["selected_planner_caps"]["max_cone_cells"] = 1
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertIn("cone_cell_count exceeds max_cone_cells", result.detail)

    def test_short_cone_certificate_requires_clone_mapping_and_boundary_proof(self) -> None:
        missing_mapping = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        missing_mapping["variant_proof"]["short_cone_clone"]["clone_mapping"] = {
            "top/cone_root": "top/cone_root_rep0"
        }
        refresh_digest(missing_mapping)

        result = self._validate(missing_mapping)

        self.assertFalse(result.ok)
        self.assertIn("clone_mapping must cover exactly cone_cells", result.detail)

        missing_boundary = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        missing_boundary["preserved_boundary_pins"] = [
            item
            for item in missing_boundary["preserved_boundary_pins"]
            if item["source_pin"] != "top/cone_mid/B"
        ]
        refresh_digest(missing_boundary)

        result = self._validate(missing_boundary)

        self.assertFalse(result.ok)
        self.assertIn("boundary inputs are not preserved", result.detail)

    def test_short_cone_certificate_rejects_missing_boundary_net_proof(self) -> None:
        certificate = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        del certificate["variant_proof"]["short_cone_clone"]["boundary_input_nets"]
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertIn("boundary_input_nets", result.detail)

    def test_short_cone_certificate_requires_complete_input_coverage(self) -> None:
        cases = {
            "omitted-root-boundary-input": "top/cone_root/I1",
            "omitted-mid-boundary-input": "top/cone_mid/B",
        }
        for name, omitted_pin in cases.items():
            with self.subTest(name=name):
                certificate = replication_certificate(
                    self.before,
                    self.after,
                    replication_type="short_cone_replication_v1",
                )
                proof = certificate["variant_proof"]["short_cone_clone"]
                proof["cone_boundary_inputs"] = [
                    pin for pin in proof["cone_boundary_inputs"] if pin != omitted_pin
                ]
                proof["boundary_input_nets"].pop(omitted_pin)
                certificate["preserved_boundary_pins"] = [
                    pin
                    for pin in certificate["preserved_boundary_pins"]
                    if pin["source_pin"] != omitted_pin
                ]
                refresh_digest(certificate)

                result = self._validate(certificate)

                self.assertFalse(result.ok)
                self.assertIn("proven input coverage", result.detail)

    def test_short_cone_boundary_input_must_exist_in_logical_pin_mapping(self) -> None:
        certificate = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        self._detach_changed_object_lists(certificate)
        proof = certificate["variant_proof"]["short_cone_clone"]
        proof["cone_boundary_inputs"].append("top/cone_mid/C")
        proof["boundary_input_nets"]["top/cone_mid/C"] = "top/cone_extra_c"
        certificate["preserved_boundary_pins"].append(
            {
                "source_pin": "top/cone_mid/C",
                "replica_pin": "top/cone_mid_rep0/C",
                "net": "top/cone_extra_c",
            }
        )
        for key in ("logical_nets", "physical_nets"):
            certificate["changed_objects"][key].append("top/cone_extra_c")
        certificate["vivado_repair_scope"]["net_names"].append("top/cone_extra_c")
        certificate["selected_actual_values"]["changed_net_count"] = len(
            certificate["changed_objects"]["logical_nets"]
        )
        certificate["selected_planner_caps"]["max_changed_nets"] = len(
            certificate["changed_objects"]["logical_nets"]
        )
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertIn("absent from logical_pin_mapping", result.detail)

    def test_short_cone_clone_mapping_requires_changed_cells_and_placements(self) -> None:
        missing_logical = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        missing_logical["changed_objects"]["logical_cells"] = [
            cell
            for cell in missing_logical["changed_objects"]["logical_cells"]
            if cell != "top/cone_mid_rep0"
        ]
        missing_logical["selected_actual_values"]["changed_cell_count"] = len(
            missing_logical["changed_objects"]["logical_cells"]
        )
        refresh_digest(missing_logical)

        result = self._validate(missing_logical)

        self.assertFalse(result.ok)
        self.assertIn("changed logical_cells", result.detail)

        missing_physical = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        missing_physical["changed_objects"]["physical_cells"] = [
            cell
            for cell in missing_physical["changed_objects"]["physical_cells"]
            if cell != "top/cone_mid_rep0"
        ]
        refresh_digest(missing_physical)

        result = self._validate(missing_physical)

        self.assertFalse(result.ok)
        self.assertIn("logical_cells and physical_cells must match", result.detail)

        missing_placement = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        missing_placement["variant_proof"]["short_cone_clone"]["replica_placements"] = [
            placement
            for placement in missing_placement["variant_proof"]["short_cone_clone"][
                "replica_placements"
            ]
            if placement["replica_cell"] != "top/cone_mid_rep0"
        ]
        refresh_digest(missing_placement)

        result = self._validate(missing_placement)

        self.assertFalse(result.ok)
        self.assertIn("replica_placements", result.detail)

    def test_short_cone_certificate_requires_per_copy_placement_proof(self) -> None:
        missing_planned = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
            short_cone_replica_count=2,
        )
        missing_planned["variant_proof"]["short_cone_clone"][
            "planned_cone_copy_placements"
        ] = [
            item
            for item in missing_planned["variant_proof"]["short_cone_clone"][
                "planned_cone_copy_placements"
            ]
            if not (
                item["replica_id"] == "replica_1"
                and item["source_cell"] == "top/cone_root"
            )
        ]
        refresh_digest(missing_planned)

        result = self._validate(missing_planned)

        self.assertFalse(result.ok)
        self.assertIn("planned_cone_copy_placements", result.detail)

        missing_actual = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
            short_cone_replica_count=2,
        )
        missing_actual["variant_proof"]["short_cone_clone"][
            "actual_replica_placements"
        ] = [
            item
            for item in missing_actual["variant_proof"]["short_cone_clone"][
                "actual_replica_placements"
            ]
            if item["replica_cell"] != "top/cone_mid_rep1"
        ]
        refresh_digest(missing_actual)

        result = self._validate(missing_actual)

        self.assertFalse(result.ok)
        self.assertIn("actual_replica_placements", result.detail)

    def test_short_cone_timing_model_evidence_must_be_marked_not_signoff_truth(self) -> None:
        certificate = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        certificate["variant_proof"]["short_cone_clone"]["topology_score_components"][
            "rw_timing_estimate"
        ]["not_signoff_truth"] = False
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertIn("not_signoff_truth", result.detail)

    def test_short_cone_timing_model_evidence_must_be_pre_apply_only(self) -> None:
        certificate = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        components = certificate["variant_proof"]["short_cone_clone"][
            "topology_score_components"
        ]
        components["rw_timing_design_state"] = "post_apply_route_repair"
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertIn("not_signoff_truth", result.detail)

        post_route = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        post_route["variant_proof"]["short_cone_clone"]["topology_score_components"][
            "rw_timing_estimate"
        ]["not_post_route_signoff"] = False
        refresh_digest(post_route)

        result = self._validate(post_route)

        self.assertFalse(result.ok)
        self.assertIn("not_signoff_truth", result.detail)

    def test_short_cone_replica_map_must_drive_from_cloned_root(self) -> None:
        mid_driver = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        mid_driver["replica_map"][0]["replica_driver_cell"] = "top/cone_mid_rep0"
        mid_driver["replica_map"][0]["replica_driver_pin"] = "top/cone_mid_rep0/O"
        refresh_digest(mid_driver)

        result = self._validate(mid_driver)

        self.assertFalse(result.ok)
        self.assertIn("replica_map driver cell must be cloned cone root", result.detail)

        input_pin_driver = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        input_pin_driver["replica_map"][0]["replica_driver_pin"] = "top/cone_root_rep0/I1"
        input_pin_driver["variant_proof"]["short_cone_clone"][
            "selected_sink_reassignment"
        ] = {
            "top/cone_root/O": ["top/sink_a/D"],
            "top/cone_root_rep0/I1": ["top/sink_b/D", "top/sink_c/D"],
        }
        refresh_digest(input_pin_driver)

        result = self._validate(input_pin_driver)

        self.assertFalse(result.ok)
        self.assertIn("replica_driver_pin must use cloned cone root output", result.detail)

        unknown_replica_net = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        unknown_replica_net["replica_map"][0]["replica_net"] = "top/cone_mid_rep0/O_net"
        refresh_digest(unknown_replica_net)

        result = self._validate(unknown_replica_net)

        self.assertFalse(result.ok)
        self.assertIn("root replica net is missing from changed nets", result.detail)

    def test_short_cone_sink_reassignment_must_use_root_clone_driver(self) -> None:
        certificate = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        certificate["variant_proof"]["short_cone_clone"]["selected_sink_reassignment"] = {
            "top/cone_root/O": ["top/sink_a/D"],
            "top/cone_mid_rep0/O": ["top/sink_b/D", "top/sink_c/D"],
        }
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertIn("selected_sink_reassignment must use", result.detail)

    def test_short_cone_boundary_input_nets_must_be_changed_and_repaired(self) -> None:
        missing_changed_net = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        for key in ("logical_nets", "physical_nets"):
            missing_changed_net["changed_objects"][key] = [
                net
                for net in missing_changed_net["changed_objects"][key]
                if net != "top/cone_mid_b"
            ]
        missing_changed_net["selected_actual_values"]["changed_net_count"] = len(
            missing_changed_net["changed_objects"]["logical_nets"]
        )
        missing_changed_net["vivado_repair_scope"]["net_names"] = [
            net
            for net in missing_changed_net["vivado_repair_scope"]["net_names"]
            if net != "top/cone_mid_b"
        ]
        refresh_digest(missing_changed_net)

        result = self._validate(missing_changed_net)

        self.assertFalse(result.ok)
        self.assertIn("boundary input nets are missing from changed nets", result.detail)

        missing_repair_net = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        missing_repair_net["vivado_repair_scope"]["net_names"] = [
            net
            for net in missing_repair_net["vivado_repair_scope"]["net_names"]
            if net != "top/cone_mid_b"
        ]
        refresh_digest(missing_repair_net)

        result = self._validate(missing_repair_net)

        self.assertFalse(result.ok)
        self.assertIn("boundary input nets are missing from Vivado repair scope", result.detail)

    def test_changed_logical_and_physical_objects_must_match_for_p6_counts(self) -> None:
        missing_logical_boundary_net = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        self._detach_changed_object_lists(missing_logical_boundary_net)
        missing_logical_boundary_net["changed_objects"]["logical_nets"] = [
            net
            for net in missing_logical_boundary_net["changed_objects"]["logical_nets"]
            if net != "top/cone_mid_b"
        ]
        missing_logical_boundary_net["selected_actual_values"]["changed_net_count"] = len(
            missing_logical_boundary_net["changed_objects"]["logical_nets"]
        )
        refresh_digest(missing_logical_boundary_net)

        result = self._validate(missing_logical_boundary_net)

        self.assertFalse(result.ok)
        self.assertIn("logical_nets and physical_nets must match", result.detail)

        missing_logical_internal_net = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        self._detach_changed_object_lists(missing_logical_internal_net)
        missing_logical_internal_net["changed_objects"]["logical_nets"] = [
            net
            for net in missing_logical_internal_net["changed_objects"]["logical_nets"]
            if net != "top/cone_mid_rep0/cone_internal_0"
        ]
        missing_logical_internal_net["selected_actual_values"]["changed_net_count"] = len(
            missing_logical_internal_net["changed_objects"]["logical_nets"]
        )
        refresh_digest(missing_logical_internal_net)

        result = self._validate(missing_logical_internal_net)

        self.assertFalse(result.ok)
        self.assertIn("logical_nets and physical_nets must match", result.detail)

        hidden_physical_net = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        self._detach_changed_object_lists(hidden_physical_net)
        hidden_physical_net["changed_objects"]["physical_nets"].append("top/hidden_extra_net")
        hidden_physical_net["vivado_repair_scope"]["net_names"].append("top/hidden_extra_net")
        hidden_physical_net["selected_actual_values"]["changed_net_count"] = len(
            hidden_physical_net["changed_objects"]["logical_nets"]
        )
        hidden_physical_net["selected_planner_caps"]["max_changed_nets"] = len(
            hidden_physical_net["changed_objects"]["logical_nets"]
        )
        refresh_digest(hidden_physical_net)

        result = self._validate(hidden_physical_net)

        self.assertFalse(result.ok)
        self.assertIn("logical_nets and physical_nets must match", result.detail)

        hidden_physical_cell = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        self._detach_changed_object_lists(hidden_physical_cell)
        hidden_physical_cell["changed_objects"]["physical_cells"].append("top/hidden_extra_cell")
        hidden_physical_cell["vivado_repair_scope"]["cell_names"].append("top/hidden_extra_cell")
        hidden_physical_cell["selected_actual_values"]["changed_cell_count"] = len(
            hidden_physical_cell["changed_objects"]["logical_cells"]
        )
        hidden_physical_cell["selected_planner_caps"]["max_changed_cells"] = len(
            hidden_physical_cell["changed_objects"]["logical_cells"]
        )
        refresh_digest(hidden_physical_cell)

        result = self._validate(hidden_physical_cell)

        self.assertFalse(result.ok)
        self.assertIn("logical_cells and physical_cells must match", result.detail)

    def test_short_cone_internal_replica_nets_must_be_changed_and_repaired(self) -> None:
        internal_net = "top/cone_mid_rep0/cone_internal_0"
        missing_changed_net = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        for key in ("logical_nets", "physical_nets"):
            missing_changed_net["changed_objects"][key] = [
                net for net in missing_changed_net["changed_objects"][key] if net != internal_net
            ]
        missing_changed_net["selected_actual_values"]["changed_net_count"] = len(
            missing_changed_net["changed_objects"]["logical_nets"]
        )
        missing_changed_net["vivado_repair_scope"]["net_names"] = [
            net for net in missing_changed_net["vivado_repair_scope"]["net_names"] if net != internal_net
        ]
        refresh_digest(missing_changed_net)

        result = self._validate(missing_changed_net)

        self.assertFalse(result.ok)
        self.assertIn("internal replica nets are missing from changed nets", result.detail)

        missing_repair_net = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        missing_repair_net["vivado_repair_scope"]["net_names"] = [
            net for net in missing_repair_net["vivado_repair_scope"]["net_names"] if net != internal_net
        ]
        refresh_digest(missing_repair_net)

        result = self._validate(missing_repair_net)

        self.assertFalse(result.ok)
        self.assertIn("internal replica nets are missing from Vivado repair scope", result.detail)

        alias_root_replica_net = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        alias_root_replica_net["variant_proof"]["short_cone_clone"][
            "internal_net_mapping"
        ]["top/cone_mid_net"] = "top/cone_fanout_rep0"
        refresh_digest(alias_root_replica_net)

        result = self._validate(alias_root_replica_net)

        self.assertFalse(result.ok)
        self.assertIn("internal replica nets must be distinct", result.detail)

    def test_short_cone_multi_cell_requires_internal_net_mapping_by_copy(self) -> None:
        certificate = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
            short_cone_replica_count=2,
        )
        proof = certificate["variant_proof"]["short_cone_clone"]
        proof["internal_net_mapping_by_copy"]["replica_1"] = {}
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertIn("internal_net_mapping_by_copy must exactly cover internal edges", result.detail)

    def test_short_cone_internal_replica_nets_must_not_alias_original_source_or_boundary_nets(self) -> None:
        cases = {
            "boundary-net": "top/cone_mid_b",
            "source-fanout-net": "top/cone_root/fanout_net",
            "original-internal-net": "top/cone_mid_net",
        }
        for name, alias_net in cases.items():
            with self.subTest(name=name):
                certificate = replication_certificate(
                    self.before,
                    self.after,
                    replication_type="short_cone_replication_v1",
                )
                certificate["variant_proof"]["short_cone_clone"]["internal_net_mapping"][
                    "top/cone_mid_net"
                ] = alias_net
                if alias_net == "top/cone_mid_net":
                    self._add_changed_net_to_evidence(certificate, alias_net)
                refresh_digest(certificate)

                result = self._validate(certificate)

                self.assertFalse(result.ok)
                self.assertIn("original cone/source/boundary nets", result.detail)

    def test_short_cone_certificate_requires_lut_property_preservation(self) -> None:
        certificate = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        certificate["variant_proof"]["short_cone_clone"]["cell_property_preservation"][0][
            "properties"
        ] = {}
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertIn("cell_property_preservation", result.detail)

    def test_short_cone_certificate_requires_actual_physical_to_logical_pin_mappings(self) -> None:
        certificate = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        rows = certificate["variant_proof"]["short_cone_clone"][
            "cell_property_preservation"
        ]
        identity_mappings = {
            "top/cone_root": {"I0": "I0", "I1": "I1", "O": "O"},
            "top/cone_mid": {"B": "B", "O": "O"},
        }
        for row in rows:
            mapping = identity_mappings[row["source_cell"]]
            row["properties"]["logical_pin_mapping"] = mapping
            row["properties"]["replica_logical_pin_mapping"] = dict(mapping)
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertIn("physical-to-logical", result.detail)
        self.assertIn("identity-only", result.detail)

    def test_short_cone_certificate_allows_replica_pin_mapping_superset(self) -> None:
        certificate = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        rows = certificate["variant_proof"]["short_cone_clone"][
            "cell_property_preservation"
        ]
        rows[0]["properties"]["replica_logical_pin_mapping"]["A6"] = "I1"
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertTrue(result.ok, result.detail)

    def test_short_cone_certificate_rejects_replica_pin_mapping_missing_source_pin(self) -> None:
        certificate = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        rows = certificate["variant_proof"]["short_cone_clone"][
            "cell_property_preservation"
        ]
        rows[0]["properties"]["replica_logical_pin_mapping"].pop("O6")
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertIn("cell_property_preservation", result.detail)

    def test_short_cone_certificate_rejects_bad_topology_semantics(self) -> None:
        cases = []

        missing_pin_mapping = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        missing_pin_mapping["variant_proof"]["short_cone_clone"][
            "cell_property_preservation"
        ][0]["properties"].pop("logical_pin_mapping")
        refresh_digest(missing_pin_mapping)
        cases.append((missing_pin_mapping, "logical_pin_mapping"))

        duplicate_replica = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        duplicate_replica["variant_proof"]["short_cone_clone"]["clone_mapping"][
            "top/cone_mid"
        ] = "top/cone_root_rep0"
        refresh_digest(duplicate_replica)
        cases.append((duplicate_replica, "duplicate replica cells"))

        duplicate_topo = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        duplicate_topo["variant_proof"]["short_cone_clone"][
            "acyclic_topological_order"
        ] = ["top/cone_mid", "top/cone_mid"]
        refresh_digest(duplicate_topo)
        cases.append((duplicate_topo, "topological order mismatch"))

        reversed_topo = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        reversed_topo["variant_proof"]["short_cone_clone"][
            "acyclic_topological_order"
        ] = ["top/cone_root", "top/cone_mid"]
        refresh_digest(reversed_topo)
        cases.append((reversed_topo, "violates topological order"))

        depth_mismatch = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        depth_mismatch["variant_proof"]["short_cone_clone"]["cone_depth"] = 3
        depth_mismatch["selected_actual_values"]["cone_depth"] = 3
        refresh_digest(depth_mismatch)
        cases.append((depth_mismatch, "proof cone_depth does not match topology"))

        missing_internal = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        missing_internal["variant_proof"]["short_cone_clone"]["internal_connectivity"] = []
        missing_internal["variant_proof"]["short_cone_clone"]["internal_net_mapping"] = {}
        refresh_digest(missing_internal)
        cases.append((missing_internal, "missing internal_connectivity"))

        input_source_pin = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        input_source_pin["variant_proof"]["short_cone_clone"]["internal_connectivity"][0][
            "source_pin"
        ] = "top/cone_mid/B"
        refresh_digest(input_source_pin)
        cases.append((input_source_pin, "internal source_pin must be an output logical pin"))

        missing_internal_output_mapping = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        missing_internal_output_mapping["variant_proof"]["short_cone_clone"][
            "cell_property_preservation"
        ][1]["properties"]["logical_pin_mapping"] = {"B1": "B"}
        missing_internal_output_mapping["variant_proof"]["short_cone_clone"][
            "cell_property_preservation"
        ][1]["properties"]["replica_logical_pin_mapping"] = {"B1": "B"}
        refresh_digest(missing_internal_output_mapping)
        cases.append(
            (
                missing_internal_output_mapping,
                "internal source_pin output mapping is not proven",
            )
        )

        missing_boundary_net = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        missing_boundary_net["variant_proof"]["short_cone_clone"][
            "boundary_input_nets"
        ].pop("top/cone_mid/B")
        refresh_digest(missing_boundary_net)
        cases.append((missing_boundary_net, "boundary_input_nets must cover"))

        unsupported_primitive = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        unsupported_primitive["variant_proof"]["short_cone_clone"][
            "cell_property_preservation"
        ][1]["primitive_type"] = "RAMB36E2"
        refresh_digest(unsupported_primitive)
        cases.append((unsupported_primitive, "RAMB36E2"))

        for certificate, expected_detail in cases:
            with self.subTest(expected_detail=expected_detail):
                result = self._validate(certificate)
                self.assertFalse(result.ok)
                self.assertIn(expected_detail, result.detail)

    def test_digest_mismatch_fails_closed(self) -> None:
        certificate = replication_certificate(self.before, self.after)
        self.assertEqual(
            certificate["certificate_digest"],
            replication_certificate_digest(certificate),
        )
        certificate["certificate_digest"] = "replication-certificate-sha256:" + "a" * 64

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertIn("certificate_digest mismatch", result.detail)

    def _validate(self, certificate: dict) -> object:
        path = self._write(certificate)
        return validate_replication_certificate(
            certificate_path=path,
            candidate_id=certificate["candidate_id"],
            iteration=certificate["iteration"],
            action_id=certificate["action_id"],
            before_checkpoint=self.before,
            after_checkpoint=self.after,
        )

    def _write(self, certificate: dict) -> Path:
        path = self.root / "certificate.json"
        path.write_text(json.dumps(certificate), encoding="utf-8")
        return path

    def _detach_changed_object_lists(self, certificate: dict) -> None:
        changed_objects = certificate["changed_objects"]
        for key in ("logical_cells", "physical_cells", "logical_nets", "physical_nets"):
            changed_objects[key] = list(changed_objects[key])
        repair_scope = certificate["vivado_repair_scope"]
        for key in ("net_names", "cell_names", "pin_names"):
            repair_scope[key] = list(repair_scope[key])

    def _add_changed_net_to_evidence(self, certificate: dict, net_name: str) -> None:
        self._detach_changed_object_lists(certificate)
        for key in ("logical_nets", "physical_nets"):
            if net_name not in certificate["changed_objects"][key]:
                certificate["changed_objects"][key].append(net_name)
        if net_name not in certificate["vivado_repair_scope"]["net_names"]:
            certificate["vivado_repair_scope"]["net_names"].append(net_name)
        changed_net_count = len(set(certificate["changed_objects"]["logical_nets"]))
        certificate["selected_actual_values"]["changed_net_count"] = changed_net_count
        certificate["selected_planner_caps"]["max_changed_nets"] = max(
            int(certificate["selected_planner_caps"]["max_changed_nets"]),
            changed_net_count,
        )

    def _replace_equivalent_driver_sink_groups(
        self,
        certificate: dict,
        *,
        original_count: int,
        moved_count: int,
    ) -> None:
        source_pin = certificate["source_object"]["driver_pin"]
        proof = certificate["variant_proof"]["equivalent_driver_rewire"]
        alternative_pin = proof["alternative_driver"]["driver_pin"]
        original_pins = [f"top/original_sink_{index}/D" for index in range(original_count)]
        moved_pins = [f"top/moved_sink_{index}/D" for index in range(moved_count)]
        all_pins = original_pins + moved_pins
        certificate["original_sinks"] = [
            {
                "logical_pin": logical_pin,
                "physical_site_pin": f"SLICE_X{index}Y{index}/A",
            }
            for index, logical_pin in enumerate(all_pins)
        ]
        certificate["selected_actual_values"]["candidate_sink_count"] = len(all_pins)
        certificate["sink_partition"] = [
            {
                **certificate["sink_partition"][0],
                "group_id": "original",
                "driver": source_pin,
                "sink_logical_pins": original_pins,
            },
            {
                **certificate["sink_partition"][1],
                "group_id": "alternative",
                "driver": alternative_pin,
                "sink_logical_pins": moved_pins,
            },
        ]
        reassignment = {
            source_pin: original_pins,
            alternative_pin: moved_pins,
        }
        proof["planned_sink_reassignment"] = dict(reassignment)
        proof["actual_sink_reassignment"] = dict(reassignment)
        proof["selected_sink_reassignment"] = dict(reassignment)
        proof["topology_score_components"]["moved_sink_count"] = moved_count
        alt_net = proof["alternative_net_before_after"]
        moved_site_pins = [
            item["physical_site_pin"]
            for item in certificate["original_sinks"][original_count:]
        ]
        alt_net["sink_site_pins_after"] = (
            list(alt_net["existing_sink_site_pins_before"]) + moved_site_pins
        )
        alt_net["after_fanout"] = len(alt_net["sink_site_pins_after"])
