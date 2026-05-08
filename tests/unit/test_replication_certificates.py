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

    def test_unsupported_source_object_fails_closed(self) -> None:
        certificate = replication_certificate(self.before, self.after)
        certificate["source_object"]["source_object_kind"] = "clock"
        refresh_digest(certificate)

        result = self._validate(certificate)

        self.assertFalse(result.ok)
        self.assertEqual(result.reason, EquivalenceReasonCode.RECIPE_CERTIFICATE_INVALID)
        self.assertIn("source_object", result.detail)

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
