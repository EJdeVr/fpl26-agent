from __future__ import annotations

import unittest

from fpl26_agent.features.extraction import (
    FeatureEvidenceExtractionConfig,
    FeatureEvidenceExtractionError,
    _attach_feature_extraction_limits,
    _coerce_config,
    _validate_evidence_bundle,
)
from fpl26_agent.features.vivado_timing import (
    VivadoTimingExportError,
    export_timing_truth_snapshot,
)
from tests.evidence_fixtures import candidate_path_group_snapshot, global_context


class FeatureExtractionConfiguredCountTests(unittest.TestCase):
    def test_extraction_config_exposes_configured_count_metadata(self) -> None:
        config = FeatureEvidenceExtractionConfig(
            max_paths=5000,
            nworst=1000,
            path_group_seed_pool_size=5000,
            path_group_seed_pool_nworst=1000,
            runtime_critical_path_count=4096,
        )

        metadata = config.limits_metadata()

        self.assertEqual(metadata["status"], "configured_values")
        limits = metadata["limits"]
        self.assertEqual(limits["max_paths"]["requested"], 5000)
        self.assertEqual(limits["max_paths"]["effective"], 5000)
        self.assertNotIn("hard_max", limits["max_paths"])
        self.assertNotIn("clamped", limits["max_paths"])
        self.assertEqual(limits["nworst"]["requested"], 1000)
        self.assertEqual(limits["runtime_critical_path_count"]["requested"], 4096)
        self.assertEqual(limits["path_group_seed_pool_size"]["effective"], 5000)
        self.assertEqual(
            limits["path_group_seed_pool_nworst"]["effective"],
            1000,
        )
        self.assertIn("feature_extraction_limits", config.to_dict())

    def test_extraction_config_rejects_malformed_counts(self) -> None:
        with self.assertRaisesRegex(
            FeatureEvidenceExtractionError,
            "max_paths must be an integer",
        ):
            FeatureEvidenceExtractionConfig(max_paths="5000")  # type: ignore[arg-type]

        with self.assertRaisesRegex(
            FeatureEvidenceExtractionError,
            "path_group_seed_pool_size must be positive",
        ):
            FeatureEvidenceExtractionConfig(path_group_seed_pool_size=0)

        with self.assertRaisesRegex(
            FeatureEvidenceExtractionError,
            "rw_clb_headroom_expansion_tiles must be >= 0",
        ):
            FeatureEvidenceExtractionConfig(rw_clb_headroom_expansion_tiles=-1)

    def test_mapping_config_accepts_large_configured_values(self) -> None:
        config = _coerce_config(
            {
                "max_paths": 4096,
                "top_k_candidate_groups": 32,
                "rw_route_branch_candidate_evaluation_limit": 20000,
                "rw_max_net_pips_for_branch_geometry": 500000,
                "rw_hot_net_evaluation_limit": 20000,
                "rw_max_hot_net_sink_pins": 250000,
            }
        )

        self.assertEqual(config.max_paths, 4096)
        self.assertEqual(config.top_k_candidate_groups, 32)
        self.assertEqual(config.rw_route_branch_candidate_evaluation_limit, 20000)
        self.assertEqual(config.rw_max_net_pips_for_branch_geometry, 500000)
        self.assertEqual(config.rw_hot_net_evaluation_limit, 20000)
        self.assertEqual(config.rw_max_hot_net_sink_pins, 250000)

    def test_final_global_context_includes_configured_count_evidence(self) -> None:
        context = global_context()
        snapshot = candidate_path_group_snapshot()
        config = FeatureEvidenceExtractionConfig(runtime_critical_path_count=64)

        _attach_feature_extraction_limits(context, config)
        _validate_evidence_bundle(context, snapshot)

        limits = context["analysis_scope"]["feature_extraction_limits"]["limits"]
        self.assertEqual(limits["timing_path_max_ordered_pins"]["effective"], 4096)
        self.assertEqual(
            limits["rw_route_branch_candidate_evaluation_limit"]["effective"],
            256,
        )
        self.assertNotIn("hard_max", limits["timing_path_max_ordered_pins"])

    def test_vivado_helpers_reject_malformed_counts_before_running_tcl(self) -> None:
        session = _FailIfRunTclSession()

        with self.assertRaisesRegex(VivadoTimingExportError, "must be positive"):
            export_timing_truth_snapshot(
                session,
                "clk_fpl26contest",
                seed_pool_nworst=0,
            )


class _FailIfRunTclSession:
    project_root = "."

    def run_tcl(self, *_args, **_kwargs):  # pragma: no cover - failure path helper
        raise AssertionError("run_tcl should not be called for invalid counts")


if __name__ == "__main__":
    unittest.main()
