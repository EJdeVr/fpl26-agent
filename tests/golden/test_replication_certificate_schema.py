from __future__ import annotations

import shutil
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from fpl26_agent.config import repo_root
from fpl26_agent.utils.json_io import read_json
from tests.p6_replication_fixtures import (
    replication_certificate,
    write_checkpoint_pair,
)


class ReplicationCertificateSchemaTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path("tests/golden/_tmp_p6_replication_schema")
        shutil.rmtree(self.root, ignore_errors=True)
        self.root.mkdir(parents=True)
        self.before, self.after = write_checkpoint_pair(self.root)

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def test_valid_representative_certificates_validate_against_schema(self) -> None:
        validator = _validator()

        for replication_type in (
            "ff_driver_fanout_replication_v1",
            "lut_cell_replication_v1",
            "equivalent_driver_rewire_v1",
            "short_cone_replication_v1",
        ):
            with self.subTest(replication_type=replication_type):
                validator.validate(
                    replication_certificate(
                        self.before,
                        self.after,
                        replication_type=replication_type,
                    )
                )

    def test_controlled_ff_clone_method_validates_against_schema(self) -> None:
        validator = _validator()
        certificate = replication_certificate(self.before, self.after)
        certificate["worker_evidence"]["method"] = "controlled_ff_clone_v1"

        validator.validate(certificate)

    def test_schema_rejects_missing_certificate_digest(self) -> None:
        validator = _validator()
        invalid = replication_certificate(self.before, self.after)
        del invalid["certificate_digest"]

        self.assertTrue(list(validator.iter_errors(invalid)))

    def test_schema_rejects_unsupported_replication_type(self) -> None:
        validator = _validator()
        invalid = replication_certificate(self.before, self.after)
        invalid["replication_type"] = "unsafe_global_replication_v1"

        self.assertTrue(list(validator.iter_errors(invalid)))

    def test_schema_rejects_missing_boundary_pin_evidence(self) -> None:
        validator = _validator()
        invalid = replication_certificate(self.before, self.after)
        invalid["preserved_boundary_pins"] = []

        self.assertTrue(list(validator.iter_errors(invalid)))

    def test_schema_rejects_missing_worker_proof_stages(self) -> None:
        validator = _validator()
        invalid = replication_certificate(self.before, self.after)
        del invalid["worker_evidence"]["proof_stages"]

        self.assertTrue(list(validator.iter_errors(invalid)))

    def test_schema_rejects_old_weak_lut_proof(self) -> None:
        validator = _validator()
        invalid = replication_certificate(
            self.before,
            self.after,
            replication_type="lut_cell_replication_v1",
        )
        proof = invalid["variant_proof"]["lut_cell_clone"]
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

        self.assertTrue(list(validator.iter_errors(invalid)))

    def test_schema_rejects_short_cone_placement_without_replica_cell(self) -> None:
        validator = _validator()
        invalid = replication_certificate(
            self.before,
            self.after,
            replication_type="short_cone_replication_v1",
        )
        del invalid["variant_proof"]["short_cone_clone"]["replica_placements"][0][
            "replica_cell"
        ]

        self.assertTrue(list(validator.iter_errors(invalid)))


def _validator() -> Draft202012Validator:
    return Draft202012Validator(
        read_json(repo_root() / "schemas" / "replication_certificate.schema.json")
    )
