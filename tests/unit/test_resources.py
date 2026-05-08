from __future__ import annotations

import unittest
from dataclasses import replace
from pathlib import Path

from fpl26_agent.config import ResourceConfig, VivadoConfig, load_config
from fpl26_agent.resources import resolve_resource_plan


FIXTURES = Path(__file__).parent / "fixtures"


class ResourcePlanTests(unittest.TestCase):
    def test_auto_uses_visible_logical_cores(self) -> None:
        config = load_config()

        plan = resolve_resource_plan(config, cpu_count_fn=lambda: 6)

        self.assertEqual(plan.logical_cores_source, "auto")
        self.assertEqual(plan.visible_logical_cores, 6)
        self.assertEqual(plan.reserve_cores, 0)
        self.assertEqual(plan.usable_logical_cores, 6)
        self.assertEqual(plan.vivado_max_threads_requested, "auto")
        self.assertEqual(plan.vivado_max_threads_effective, 6)

    def test_explicit_settings_are_deterministic(self) -> None:
        config = load_config(FIXTURES / "valid_config.yaml")

        plan = resolve_resource_plan(config, cpu_count_fn=lambda: 99)

        self.assertEqual(plan.logical_cores_source, "config")
        self.assertEqual(plan.visible_logical_cores, 8)
        self.assertEqual(plan.reserve_cores, 1)
        self.assertEqual(plan.usable_logical_cores, 7)
        self.assertEqual(plan.vivado_max_threads_requested, 4)
        self.assertEqual(plan.vivado_max_threads_effective, 4)

    def test_auto_with_reserve_leaves_requested_headroom(self) -> None:
        config = replace(
            load_config(),
            resources=ResourceConfig(logical_cores="auto", reserve_cores=2),
        )

        plan = resolve_resource_plan(config, cpu_count_fn=lambda: 6)

        self.assertEqual(plan.usable_logical_cores, 4)
        self.assertEqual(plan.vivado_max_threads_effective, 4)

    def test_reserve_must_be_less_than_visible_cores(self) -> None:
        config = replace(
            load_config(),
            resources=ResourceConfig(logical_cores=4, reserve_cores=4),
        )

        with self.assertRaisesRegex(ValueError, "reserve_cores"):
            resolve_resource_plan(config, cpu_count_fn=lambda: 6)

    def test_explicit_vivado_threads_must_not_exceed_usable_cores(self) -> None:
        base = load_config()
        config = replace(
            base,
            resources=ResourceConfig(logical_cores=4, reserve_cores=1),
            vivado=VivadoConfig(
                executable=base.vivado.executable,
                startup_timeout_sec=base.vivado.startup_timeout_sec,
                command_timeout_sec=base.vivado.command_timeout_sec,
                max_threads=4,
            ),
        )

        with self.assertRaisesRegex(ValueError, "max_threads"):
            resolve_resource_plan(config, cpu_count_fn=lambda: 6)


if __name__ == "__main__":
    unittest.main()
