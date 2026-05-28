from __future__ import annotations

from copy import deepcopy
import unittest

from fpl26_agent.diagnostics.policy import RunDiagnosticsPolicy
from fpl26_agent.features import contracts
import fpl26_agent.features.extraction as extraction
from fpl26_agent.features.artifacts import manifests
from fpl26_agent.features.artifacts.writer import build_production_feature_artifacts
from fpl26_agent.features.llm_matrix import build_llm_feature_matrix
from tests.evidence_fixtures import (
    candidate_path_group_snapshot,
    evidence_feature_snapshot_object,
    global_context,
)


class FeatureArtifactManifestTests(unittest.TestCase):
    def test_manifest_facade_matches_contract_constants(self) -> None:
        self.assertEqual(
            manifests.PRODUCTION_FEATURE_ARTIFACT_FILENAMES,
            contracts.FEATURE_EXTRACTION_ARTIFACT_FILENAMES,
        )
        self.assertEqual(
            manifests.PRODUCTION_FEATURE_ARTIFACTS_BY_CONTRACT,
            contracts.FEATURE_EXTRACTION_ARTIFACTS_BY_CONTRACT,
        )
        self.assertEqual(
            manifests.schema_contracts_payload(),
            contracts.schema_contracts_summary(),
        )
        self.assertEqual(
            manifests.FEATURE_EXTRACTION_RESULT_ARTIFACT_FILENAMES,
            tuple(
                name
                for name in contracts.FEATURE_EXTRACTION_ARTIFACT_FILENAMES
                if name != contracts.SCHEMA_CONTRACTS_ARTIFACT
            ),
        )


class FeatureArtifactWriterTests(unittest.TestCase):
    def test_writer_builds_current_extraction_result_artifact_key_set(self) -> None:
        artifacts = _build_artifacts()

        self.assertEqual(
            tuple(artifacts),
            manifests.FEATURE_EXTRACTION_RESULT_ARTIFACT_FILENAMES,
        )
        self.assertNotIn(contracts.SCHEMA_CONTRACTS_ARTIFACT, artifacts)

    def test_writer_uses_current_payload_sources(self) -> None:
        snapshot = evidence_feature_snapshot_object()
        sources = _artifact_sources(snapshot)

        artifacts = build_production_feature_artifacts(
            **sources,
            final_feature_matrix_builder=build_llm_feature_matrix,
        )

        self.assertEqual(
            artifacts[contracts.VIVADO_CRITICAL_PATHS_ARTIFACT],
            sources["seed_pool_export"].to_dict(),
        )
        self.assertEqual(
            artifacts[contracts.PATH_GROUP_SEED_POOL_ARTIFACT],
            sources["seed_pool_export"].to_dict(),
        )
        self.assertEqual(
            artifacts[contracts.PATH_GROUP_BRANCH_EXTRACTION_ARTIFACT],
            sources["branch_extraction_report"].to_dict(),
        )
        self.assertEqual(
            artifacts[contracts.PATH_GROUP_ANCHOR_RESOLUTION_ARTIFACT],
            sources["anchor_resolution"].to_dict(),
        )
        self.assertEqual(
            artifacts[contracts.PATH_GROUP_OBJECT_FALLBACK_CLUSTERS_ARTIFACT],
            sources["path_group_clustering"].to_dict(),
        )
        self.assertEqual(
            artifacts[contracts.GENERATED_PATH_GROUP_TCL_ARTIFACT],
            sources["generated_tcl"].to_dict(),
        )
        self.assertEqual(
            artifacts[contracts.GENERATED_PATH_GROUP_RESOLUTION_ARTIFACT],
            sources["tcl_resolution"].to_dict(),
        )
        self.assertEqual(
            artifacts[contracts.FINAL_FEATURE_MATRIX_ARTIFACT],
            build_llm_feature_matrix(snapshot),
        )
        self.assertEqual(
            artifacts[contracts.FINAL_FEATURE_EXTRACTION_ARTIFACT],
            snapshot.to_dict(),
        )

    def test_writer_copies_mapping_payloads(self) -> None:
        sources = _artifact_sources(evidence_feature_snapshot_object())
        artifacts = build_production_feature_artifacts(
            **sources,
            final_feature_matrix_builder=lambda snapshot: {"matrix": ["ok"]},
        )

        artifacts[contracts.GLOBAL_CONTEXT_ARTIFACT]["baseline_timing"]["setup"][
            "wns_ns"
        ] = -99.0
        artifacts[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT][
            "candidate_path_groups"
        ][0]["candidate_group_id"] = "mutated"
        artifacts[contracts.PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_ARTIFACT][
            "groups"
        ][0]["id"] = "mutated"
        artifacts[contracts.RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT]["nested"][
            "value"
        ] = "mutated"
        artifacts[contracts.FINAL_FEATURE_MATRIX_ARTIFACT]["matrix"].append("mutated")

        self.assertEqual(
            sources["global_context_payload"]["baseline_timing"]["setup"]["wns_ns"],
            -0.1,
        )
        self.assertEqual(
            sources["candidate_snapshot"]["candidate_path_groups"][0][
                "candidate_group_id"
            ],
            "PG_AUTO_0",
        )
        self.assertEqual(
            sources["seed_clustering_checkpoint"]["groups"][0]["id"],
            "PG_AUTO_0",
        )
        self.assertEqual(
            sources["rapidwright_mapping_report"]["nested"]["value"],
            "mapping",
        )

    def test_production_policy_omits_raw_feature_diagnostics(self) -> None:
        sources = _artifact_sources(evidence_feature_snapshot_object())
        sources["branch_extraction_report"] = _ToDict(
            {
                "schema_version": "branches",
                "segments": [{"pips": ["PIP_A"], "nodes": ["NODE_A"]}],
            }
        )
        sources["generated_tcl"] = _ToDict(
            {
                "schema_version": "generated",
                "groups": [{"generated_tcl_text": "group_path -name {PG_AUTO_0}"}],
            }
        )

        artifacts = build_production_feature_artifacts(
            **sources,
            final_feature_matrix_builder=lambda snapshot: {"matrix": ["ok"]},
            diagnostics_policy=RunDiagnosticsPolicy.production(),
        )

        branch_payload = artifacts[contracts.PATH_GROUP_BRANCH_EXTRACTION_ARTIFACT]
        tcl_payload = artifacts[contracts.GENERATED_PATH_GROUP_TCL_ARTIFACT]
        self.assertNotIn("segments", branch_payload)
        self.assertTrue(branch_payload["segments_omitted_by_diagnostics_policy"])
        self.assertNotIn("group_path -name", str(tcl_payload))
        self.assertIn("generated_tcl_text_omitted_by_diagnostics_policy", str(tcl_payload))

    def test_extraction_delegates_artifact_assembly_to_writer(self) -> None:
        self.assertIn(
            "build_production_feature_artifacts",
            extraction.extract_feature_evidence.__code__.co_names,
        )


class _ToDict:
    def __init__(self, payload: dict) -> None:
        self._payload = deepcopy(payload)

    def to_dict(self) -> dict:
        return deepcopy(self._payload)


def _build_artifacts() -> dict:
    return build_production_feature_artifacts(
        **_artifact_sources(evidence_feature_snapshot_object()),
        final_feature_matrix_builder=lambda snapshot: {"matrix": [snapshot.benchmark_id]},
    )


def _artifact_sources(snapshot) -> dict:
    return {
        "feature_snapshot": snapshot,
        "seed_pool_export": _ToDict({"source": "seed_pool", "paths": [{"rank": 1}]}),
        "branch_extraction_report": _ToDict({"source": "branch"}),
        "anchor_resolution": _ToDict({"source": "anchor"}),
        "path_group_clustering": _ToDict({"source": "clustering"}),
        "generated_tcl": _ToDict({"source": "generated_tcl"}),
        "tcl_resolution": _ToDict({"source": "tcl_resolution"}),
        "seed_clustering_checkpoint": {
            "schema_version": "seed_checkpoint_v1",
            "groups": [{"id": "PG_AUTO_0"}],
        },
        "candidate_snapshot": candidate_path_group_snapshot(),
        "global_context_payload": global_context(),
        "rapidwright_mapping_report": {"nested": {"value": "mapping"}},
        "rapidwright_enrichment_report": {"nested": {"value": "enrichment"}},
        "cross_group_context_diagnostics": {"nested": {"value": "cross"}},
        "derived_evidence_flags_diagnostics": {"nested": {"value": "flags"}},
    }


if __name__ == "__main__":
    unittest.main()
