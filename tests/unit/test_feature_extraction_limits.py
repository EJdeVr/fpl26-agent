from __future__ import annotations

import unittest

from fpl26_agent.feature_extraction_limits import feature_extraction_limit_hard_max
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


class FeatureExtractionLimitTests(unittest.TestCase):
    def test_extraction_config_exposes_hard_limit_metadata(self) -> None:
        config = FeatureEvidenceExtractionConfig(runtime_critical_path_count=64)

        metadata = config.limits_metadata()

        self.assertEqual(metadata["status"], "within_hard_limits")
        limits = metadata["limits"]
        self.assertEqual(limits["max_paths"]["requested"], 200)
        self.assertEqual(limits["max_paths"]["effective"], 200)
        self.assertEqual(
            limits["max_paths"]["hard_max"],
            feature_extraction_limit_hard_max("max_paths"),
        )
        self.assertFalse(limits["max_paths"]["clamped"])
        self.assertEqual(limits["runtime_critical_path_count"]["requested"], 64)
        self.assertEqual(limits["timing_path_max_ordered_pins"]["requested"], 4096)
        self.assertEqual(
            limits["path_group_seed_pool_nworst"]["hard_max"],
            feature_extraction_limit_hard_max("path_group_seed_pool_nworst"),
        )
        self.assertEqual(
            limits["rw_route_branch_candidate_evaluation_limit"]["requested"],
            256,
        )
        self.assertEqual(
            limits["rw_max_net_pips_for_branch_geometry"]["requested"],
            65536,
        )
        self.assertEqual(
            limits["rw_max_branch_walk_pips"]["requested"],
            32768,
        )
        self.assertEqual(limits["rw_hot_net_evaluation_limit"]["requested"], 128)
        self.assertEqual(limits["rw_max_hot_net_sink_pins"]["requested"], 8192)
        self.assertIn("feature_extraction_limits", config.to_dict())

    def test_extraction_config_rejects_oversized_limit(self) -> None:
        hard_max = feature_extraction_limit_hard_max("max_paths")

        with self.assertRaisesRegex(
            FeatureEvidenceExtractionError,
            f"max_paths requested value {hard_max + 1} exceeds production hard maximum {hard_max}",
        ):
            FeatureEvidenceExtractionConfig(max_paths=hard_max + 1)

    def test_mapping_config_cannot_bypass_integer_or_maximum_validation(self) -> None:
        with self.assertRaisesRegex(FeatureEvidenceExtractionError, "max_paths must be an integer"):
            _coerce_config({"max_paths": "200"})

        hard_max = feature_extraction_limit_hard_max("top_k_candidate_groups")
        with self.assertRaisesRegex(
            FeatureEvidenceExtractionError,
            f"top_k_candidate_groups requested value {hard_max + 1} exceeds",
        ):
            _coerce_config({"top_k_candidate_groups": hard_max + 1})

        route_eval_hard_max = feature_extraction_limit_hard_max(
            "rw_route_branch_candidate_evaluation_limit"
        )
        with self.assertRaisesRegex(
            FeatureEvidenceExtractionError,
            f"rw_route_branch_candidate_evaluation_limit requested value {route_eval_hard_max + 1} exceeds",
        ):
            _coerce_config(
                {
                    "rw_route_branch_candidate_evaluation_limit": (
                        route_eval_hard_max + 1
                    )
                }
            )

        route_geometry_hard_max = feature_extraction_limit_hard_max(
            "rw_max_net_pips_for_branch_geometry"
        )
        with self.assertRaisesRegex(
            FeatureEvidenceExtractionError,
            f"rw_max_net_pips_for_branch_geometry requested value {route_geometry_hard_max + 1} exceeds",
        ):
            _coerce_config(
                {
                    "rw_max_net_pips_for_branch_geometry": (
                        route_geometry_hard_max + 1
                    )
                }
            )

        fanout_eval_hard_max = feature_extraction_limit_hard_max(
            "rw_hot_net_evaluation_limit"
        )
        with self.assertRaisesRegex(
            FeatureEvidenceExtractionError,
            f"rw_hot_net_evaluation_limit requested value {fanout_eval_hard_max + 1} exceeds",
        ):
            _coerce_config(
                {"rw_hot_net_evaluation_limit": fanout_eval_hard_max + 1}
            )

        sink_scan_hard_max = feature_extraction_limit_hard_max(
            "rw_max_hot_net_sink_pins"
        )
        with self.assertRaisesRegex(
            FeatureEvidenceExtractionError,
            f"rw_max_hot_net_sink_pins requested value {sink_scan_hard_max + 1} exceeds",
        ):
            _coerce_config({"rw_max_hot_net_sink_pins": sink_scan_hard_max + 1})

    def test_final_global_context_includes_limit_evidence(self) -> None:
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
        self.assertEqual(
            limits["rw_max_net_pips_for_branch_geometry"]["effective"],
            65536,
        )
        self.assertEqual(limits["rw_max_branch_walk_pips"]["effective"], 32768)
        self.assertEqual(limits["rw_hot_net_evaluation_limit"]["effective"], 128)
        self.assertEqual(limits["rw_max_hot_net_sink_pins"]["effective"], 8192)

    def test_vivado_helpers_reject_oversized_limits_before_running_tcl(self) -> None:
        session = _FailIfRunTclSession()

        with self.assertRaisesRegex(
            VivadoTimingExportError,
            "path_group_seed_pool_nworst requested value",
        ):
            export_timing_truth_snapshot(
                session,
                "clk_fpl26contest",
                seed_pool_nworst=feature_extraction_limit_hard_max(
                    "path_group_seed_pool_nworst"
                )
                + 1,
            )

class _FailIfRunTclSession:
    project_root = "."

    def run_tcl(self, *_args, **_kwargs):  # pragma: no cover - failure path helper
        raise AssertionError("run_tcl should not be called for invalid limits")


if __name__ == "__main__":
    unittest.main()
