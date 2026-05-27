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
from fpl26_agent.features.vivado_path_groups import (
    VivadoPathGroupValidationError,
    validate_vivado_path_groups,
)
from fpl26_agent.features.vivado_timing import (
    SelectorValidationError,
    VivadoTimingExportError,
    export_path_group_seed_pool,
    export_vivado_critical_paths,
    validate_candidate_selectors,
)
from tests.evidence_fixtures import candidate_path_group_snapshot, global_context
from tools.feature_extraction.feature_extraction_benchmark import (
    build_arg_parser,
    run_benchmark,
)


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
            limits["timing_path_max_branch_records"]["hard_max"],
            feature_extraction_limit_hard_max("timing_path_max_branch_records"),
        )
        self.assertEqual(
            limits["timing_path_branch_pair_scan_limit"]["requested"],
            2048,
        )
        self.assertEqual(
            limits["timing_path_segment_fallback_limit"]["requested"],
            512,
        )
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

        cap_hard_max = feature_extraction_limit_hard_max(
            "timing_path_max_branch_records"
        )
        with self.assertRaisesRegex(
            FeatureEvidenceExtractionError,
            f"timing_path_max_branch_records requested value {cap_hard_max + 1} exceeds",
        ):
            _coerce_config({"timing_path_max_branch_records": cap_hard_max + 1})

        budget_hard_max = feature_extraction_limit_hard_max(
            "timing_path_branch_pair_scan_limit"
        )
        with self.assertRaisesRegex(
            FeatureEvidenceExtractionError,
            f"timing_path_branch_pair_scan_limit requested value {budget_hard_max + 1} exceeds",
        ):
            _coerce_config(
                {"timing_path_branch_pair_scan_limit": budget_hard_max + 1}
            )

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

    def test_segment_fallback_budget_accepts_zero(self) -> None:
        config = FeatureEvidenceExtractionConfig(timing_path_segment_fallback_limit=0)

        limits = config.limits_metadata()["limits"]
        self.assertEqual(limits["timing_path_segment_fallback_limit"]["requested"], 0)
        self.assertEqual(limits["timing_path_segment_fallback_limit"]["effective"], 0)

    def test_final_global_context_includes_limit_evidence(self) -> None:
        context = global_context()
        snapshot = candidate_path_group_snapshot()
        config = FeatureEvidenceExtractionConfig(runtime_critical_path_count=64)

        _attach_feature_extraction_limits(context, config)
        _validate_evidence_bundle(context, snapshot)

        limits = context["analysis_scope"]["feature_extraction_limits"]["limits"]
        self.assertEqual(limits["selector_validation_max_paths"]["effective"], 64)
        self.assertEqual(limits["path_group_validation_nworst"]["hard_max"], 64)
        self.assertEqual(limits["timing_path_max_ordered_cells"]["effective"], 4096)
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
        snapshot = candidate_path_group_snapshot()

        with self.assertRaisesRegex(VivadoTimingExportError, "max_paths requested value"):
            export_vivado_critical_paths(
                session,
                "clk_fpl26contest",
                max_paths=feature_extraction_limit_hard_max("max_paths") + 1,
            )
        with self.assertRaisesRegex(
            SelectorValidationError,
            "selector_validation_max_paths requested value",
        ):
            validate_candidate_selectors(
                session,
                snapshot,
                max_paths=feature_extraction_limit_hard_max(
                    "selector_validation_max_paths"
                )
                + 1,
            )
        with self.assertRaisesRegex(
            VivadoPathGroupValidationError,
            "path_group_validation_max_paths requested value",
        ):
            validate_vivado_path_groups(
                session,
                snapshot,
                max_paths=feature_extraction_limit_hard_max(
                    "path_group_validation_max_paths"
                )
                + 1,
            )
        with self.assertRaisesRegex(
            VivadoTimingExportError,
            "path_group_seed_pool_nworst requested value",
        ):
            export_path_group_seed_pool(
                session,
                "clk_fpl26contest",
                seed_pool_nworst=feature_extraction_limit_hard_max(
                    "path_group_seed_pool_nworst"
                )
                + 1,
            )

    def test_benchmark_cli_rejects_oversized_limits_before_tool_startup(self) -> None:
        hard_max = feature_extraction_limit_hard_max("max_paths")
        args = build_arg_parser().parse_args(["--max-paths", str(hard_max + 1)])

        with self.assertRaisesRegex(
            ValueError,
            f"--max-paths requested value {hard_max + 1} exceeds production hard maximum {hard_max}",
        ):
            run_benchmark(args)

        seed_hard_max = feature_extraction_limit_hard_max(
            "path_group_seed_pool_size"
        )
        seed_args = build_arg_parser().parse_args(
            ["--path-group-seed-pool-size", str(seed_hard_max + 1)]
        )
        with self.assertRaisesRegex(
            ValueError,
            f"--path-group-seed-pool-size requested value {seed_hard_max + 1} exceeds",
        ):
            run_benchmark(seed_args)


class _FailIfRunTclSession:
    project_root = "."

    def run_tcl(self, *_args, **_kwargs):  # pragma: no cover - failure path helper
        raise AssertionError("run_tcl should not be called for invalid limits")


if __name__ == "__main__":
    unittest.main()
