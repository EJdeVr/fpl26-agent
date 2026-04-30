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

    def test_custom_config_validates_required_fields(self) -> None:
        config = load_config(FIXTURES / "valid_config.yaml")

        self.assertEqual(config.contest_clock, "clk_custom")
        self.assertEqual(config.logging.level, "DEBUG")
        self.assertTrue(config.logging.json)
        self.assertEqual(config.vivado.startup_timeout_sec, 10)
        self.assertEqual(config.rw_worker.request_timeout_sec, 6)

    def test_invalid_config_rejects_missing_mapping(self) -> None:
        with self.assertRaisesRegex(ValueError, "paths"):
            load_config(FIXTURES / "invalid_config_missing_paths.yaml")

    def test_resolve_path_uses_repo_root_for_relative_paths(self) -> None:
        resolved = resolve_path("configs/default.yaml")
        self.assertEqual(resolved, (repo_root() / "configs" / "default.yaml").resolve())


if __name__ == "__main__":
    unittest.main()
