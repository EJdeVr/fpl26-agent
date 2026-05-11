from __future__ import annotations

import unittest
from pathlib import Path

from fpl26_agent.config import load_config, repo_root, resolve_path


FIXTURES = Path(__file__).parent / "fixtures"


class ConfigTests(unittest.TestCase):
    def test_default_config_loads_and_resolves_paths(self) -> None:
        config = load_config()

        self.assertEqual(config.schema_version, 1)
        self.assertEqual(config.contest_clock, "clk_fpl26contest")
        self.assertEqual(config.paths.official_output_name, "official_output.dcp")
        self.assertEqual(config.paths.scratch_prefix, "scratch_")
        self.assertEqual(config.resources.logical_cores, "auto")
        self.assertEqual(config.resources.reserve_cores, 0)
        self.assertEqual(config.vivado.max_threads, "auto")
        self.assertEqual(config.rw_worker.main_class, "com.fpl26.rw.RwWorkerServer")
        self.assertEqual(config.rw_worker.request_timeout_sec, 10)
        self.assertEqual(config.rw_worker.checkpoint_timeout_sec, 600)
        self.assertEqual(config.rw_worker.feature_timeout_sec, 60)
        self.assertEqual(config.rw_worker.jvm_args, ("-Xmx8g",))
        self.assertGreaterEqual(len(config.rw_worker.classpath), 2)
        self.assertTrue(all(entry.is_absolute() for entry in config.rw_worker.classpath))
        self.assertTrue(any(entry.name.startswith("rapidwright-") for entry in config.rw_worker.classpath))
        self.assertTrue(config.paths.output_root.is_absolute())
        self.assertTrue(config.paths.scratch_root.is_absolute())
        self.assertTrue(config.paths.log_root.is_absolute())
        self.assertEqual(config.feature_extraction.critical_path_count, 20)
        self.assertEqual(config.feature_extraction.detour_top_n, 10)
        self.assertEqual(config.feature_extraction.high_fanout_min, 100)
        self.assertEqual(config.feature_extraction.route_fragility_detour_ratio_min, 1.0)
        self.assertEqual(config.feature_extraction.site_headroom_margin_tiles, 10)
        self.assertEqual(config.feature_extraction.design_scale.small_lut_ff_max, 50_000)
        self.assertEqual(config.feature_extraction.design_scale.medium_lut_ff_max, 200_000)
        self.assertEqual(config.feature_extraction.design_scale.large_lut_ff_max, 750_000)
        self.assertEqual(config.policy.shared_net_count_top20_min, 10)
        self.assertEqual(config.policy.fanout_cluster_score_min, 0.40)
        self.assertEqual(config.policy.detour_ratio_min, 2.5)
        self.assertEqual(config.policy.moderate_spread_tiles_mean_max, 150)
        self.assertEqual(config.policy.llm_disable_time_remaining_sec, 600)
        self.assertEqual(
            config.policy.to_dict()["routing_dominated_net_delay_fraction_min"],
            0.80,
        )

    def test_custom_config_validates_required_fields(self) -> None:
        config = load_config(FIXTURES / "valid_config.yaml")

        self.assertEqual(config.contest_clock, "clk_custom")
        self.assertEqual(config.logging.level, "DEBUG")
        self.assertTrue(config.logging.json)
        self.assertEqual(config.vivado.startup_timeout_sec, 10)
        self.assertEqual(config.resources.logical_cores, 8)
        self.assertEqual(config.resources.reserve_cores, 1)
        self.assertEqual(config.vivado.max_threads, 4)
        self.assertEqual(config.rw_worker.request_timeout_sec, 6)
        self.assertEqual(config.rw_worker.checkpoint_timeout_sec, 70)
        self.assertEqual(config.rw_worker.feature_timeout_sec, 8)
        self.assertEqual(config.rw_worker.jvm_args, ())
        self.assertEqual(config.feature_extraction.high_fanout_min, 80)
        self.assertEqual(config.feature_extraction.route_fragility_detour_ratio_min, 1.25)
        self.assertEqual(config.feature_extraction.site_headroom_margin_tiles, 4)
        self.assertEqual(config.feature_extraction.design_scale.small_lut_ff_max, 100)
        self.assertEqual(config.policy.shared_net_count_top20_min, 4)
        self.assertEqual(config.policy.near_zero_wns_abs_ns_max, 0.04)

    def test_benchmark_override_merges_policy_and_feature_thresholds(self) -> None:
        config = load_config(
            benchmark_id="fixture_bench",
            benchmark_overrides_path=FIXTURES / "benchmark_overrides_valid.yaml",
        )

        self.assertTrue(config.benchmark_override_applied)
        self.assertEqual(config.feature_extraction.high_fanout_min, 77)
        self.assertEqual(config.feature_extraction.route_fragility_detour_ratio_min, 1.5)
        self.assertEqual(config.feature_extraction.site_headroom_margin_tiles, 6)
        self.assertEqual(config.feature_extraction.design_scale.small_lut_ff_max, 10)
        self.assertEqual(config.policy.fanout_cluster_score_min, 0.8)

    def test_unknown_benchmark_uses_default_config(self) -> None:
        config = load_config(benchmark_id="not_in_public_benchmarks")

        self.assertFalse(config.benchmark_override_applied)
        self.assertEqual(config.feature_extraction.high_fanout_min, 100)

    def test_invalid_benchmark_override_key_fails_clearly(self) -> None:
        with self.assertRaisesRegex(ValueError, "hidden_magic"):
            load_config(
                benchmark_id="fixture_bench",
                benchmark_overrides_path=FIXTURES / "benchmark_overrides_invalid_key.yaml",
            )

    def test_invalid_benchmark_override_type_fails_clearly(self) -> None:
        with self.assertRaisesRegex(ValueError, "route_fragility_detour_ratio_min"):
            load_config(
                benchmark_id="fixture_bench",
                benchmark_overrides_path=FIXTURES / "benchmark_overrides_invalid_type.yaml",
            )

    def test_invalid_resource_config_rejects_bad_thread_setting(self) -> None:
        with self.assertRaisesRegex(ValueError, "logical_cores"):
            load_config(FIXTURES / "invalid_config_bad_resources.yaml")

    def test_invalid_vivado_thread_config_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "max_threads"):
            load_config(FIXTURES / "invalid_config_bad_vivado_threads.yaml")

    def test_invalid_config_rejects_missing_mapping(self) -> None:
        with self.assertRaisesRegex(ValueError, "paths"):
            load_config(FIXTURES / "invalid_config_missing_paths.yaml")

    def test_missing_threshold_key_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "detour_ratio_min"):
            load_config(FIXTURES / "invalid_config_missing_policy_key.yaml")

    def test_missing_feature_extraction_threshold_key_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "detour_top_n"):
            load_config(FIXTURES / "invalid_config_missing_feature_extraction_key.yaml")

    def test_non_finite_policy_threshold_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "fanout_cluster_score_min.*finite"):
            load_config(FIXTURES / "invalid_config_nan_policy_threshold.yaml")

    def test_non_finite_feature_threshold_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "route_fragility_detour_ratio_min.*finite"):
            load_config(FIXTURES / "invalid_config_inf_feature_threshold.yaml")

    def test_resolve_path_uses_repo_root_for_relative_paths(self) -> None:
        resolved = resolve_path("configs/default.yaml")
        self.assertEqual(resolved, (repo_root() / "configs" / "default.yaml").resolve())

if __name__ == "__main__":
    unittest.main()
