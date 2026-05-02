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
        self.assertEqual(config.rw_worker.main_class, "com.fpl26.rw.RwWorkerServer")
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
        self.assertEqual(config.feature_extraction.design_scale.small_lut_ff_max, 50_000)
        self.assertEqual(config.feature_extraction.design_scale.medium_lut_ff_max, 200_000)
        self.assertEqual(config.feature_extraction.design_scale.large_lut_ff_max, 750_000)
        self.assertEqual(config.policy.shared_net_count_top20_min, 3)
        self.assertEqual(config.policy.llm_disable_time_remaining_sec, 600)
        self.assertEqual(
            config.policy.to_dict()["routing_dominated_net_delay_fraction_min"],
            0.65,
        )

    def test_custom_config_validates_required_fields(self) -> None:
        config = load_config(FIXTURES / "valid_config.yaml")

        self.assertEqual(config.contest_clock, "clk_custom")
        self.assertEqual(config.logging.level, "DEBUG")
        self.assertTrue(config.logging.json)
        self.assertEqual(config.vivado.startup_timeout_sec, 10)
        self.assertEqual(config.rw_worker.request_timeout_sec, 6)
        self.assertEqual(config.feature_extraction.high_fanout_min, 80)
        self.assertEqual(config.feature_extraction.route_fragility_detour_ratio_min, 1.25)
        self.assertEqual(config.feature_extraction.design_scale.small_lut_ff_max, 100)
        self.assertEqual(config.policy.shared_net_count_top20_min, 4)
        self.assertEqual(config.policy.near_zero_wns_abs_ns_max, 0.04)

    def test_invalid_config_rejects_missing_mapping(self) -> None:
        with self.assertRaisesRegex(ValueError, "paths"):
            load_config(FIXTURES / "invalid_config_missing_paths.yaml")

    def test_missing_threshold_key_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "detour_ratio_min"):
            load_config(FIXTURES / "invalid_config_missing_policy_key.yaml")

    def test_missing_feature_extraction_threshold_key_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "detour_top_n"):
            load_config(FIXTURES / "invalid_config_missing_feature_extraction_key.yaml")

    def test_resolve_path_uses_repo_root_for_relative_paths(self) -> None:
        resolved = resolve_path("configs/default.yaml")
        self.assertEqual(resolved, (repo_root() / "configs" / "default.yaml").resolve())


if __name__ == "__main__":
    unittest.main()
