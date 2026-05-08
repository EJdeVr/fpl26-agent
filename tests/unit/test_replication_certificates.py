from __future__ import annotations

import json
import shutil
import unittest
from pathlib import Path

from fpl26_agent.types import EquivalenceReasonCode
from fpl26_agent.validation.recipe_certificates import (
    P6_CERTIFICATE_INVALID,
    P6_CERTIFICATE_UNSUPPORTED,
    P6_CERTIFICATE_VALID,
    replication_certificate_digest,
    validate_p6_replication_certificate,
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

                result = validate_p6_replication_certificate(
                    certificate_path=path,
                    candidate_id=certificate["candidate_id"],
                    iteration=certificate["iteration"],
                    action_id=certificate["action_id"],
                    before_checkpoint=self.before,
                    after_checkpoint=self.after,
                )

                self.assertTrue(result.ok, result.detail)
                self.assertEqual(result.reason, EquivalenceReasonCode.RECIPE_CERTIFICATE_MATCH)
                self.assertEqual(result.status, P6_CERTIFICATE_VALID)

    def test_mismatched_identity_fails_closed(self) -> None:
        certificate = replication_certificate(self.before, self.after)
        certificate["source_checkpoint_identity"]["sha256"] = "f" * 64
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertEqual(result.reason, EquivalenceReasonCode.RECIPE_CERTIFICATE_INVALID)
        self.assertEqual(result.status, P6_CERTIFICATE_INVALID)
        self.assertIn("source checkpoint identity mismatch", result.detail)

    def test_unsupported_replication_type_is_unsupported_certificate_mode(self) -> None:
        certificate = replication_certificate(self.before, self.after)
        certificate["replication_type"] = "unsafe_global_replication_v1"
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertEqual(result.reason, EquivalenceReasonCode.UNSUPPORTED_CERTIFICATE_MODE)
        self.assertEqual(result.status, P6_CERTIFICATE_UNSUPPORTED)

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
        self.assertIn("clone_mapping does not cover cone_cells", result.detail)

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
        return validate_p6_replication_certificate(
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
