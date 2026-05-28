from __future__ import annotations

import argparse
import tempfile
import unittest
from pathlib import Path

from fpl26_agent.config import repo_root
from tools.benchmark.manifest import (
    FEATURE_EXTRACTION_SCENARIO,
    benchmark_specs_from_inputs,
    load_manifest,
    run_settings_from_inputs,
    scenario_specs_from_inputs,
)


class BenchmarkManifestTests(unittest.TestCase):
    def test_example_manifest_loads(self) -> None:
        manifest = load_manifest(
            repo_root() / "tools" / "benchmark" / "benchmark_manifest.example.yaml"
        )

        benchmarks = benchmark_specs_from_inputs(_args(), manifest)
        scenarios = scenario_specs_from_inputs(_args(), manifest)

        self.assertGreaterEqual(len(benchmarks), 1)
        self.assertTrue(any(item.id == "vexriscv_re-place_2025.1" for item in benchmarks))
        self.assertTrue(any(item.runtime == "loop" for item in scenarios))
        self.assertTrue(any(item.action_id == "physopt.runtime" for item in scenarios))

    def test_cli_overrides_merge_with_manifest_run_settings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = {
                "run": {
                    "max_iterations": 1,
                    "output_dir": str(root / "manifest_outputs"),
                    "compile_worker": "never",
                    "save_output_dcp": True,
                }
            }
            settings = run_settings_from_inputs(
                _args(
                    output_dir=root / "cli_outputs",
                    work_dir=root / "cli_work",
                    compile_worker="auto",
                    save_output_dcp=False,
                    save_scratch_dcps=True,
                    max_iterations=7,
                ),
                manifest,
            )

            self.assertEqual(settings.max_iterations, 1)
            self.assertEqual(settings.output_dir, root / "manifest_outputs")
            self.assertEqual(settings.work_dir, root / "cli_work")
            self.assertEqual(settings.compile_worker, "never")
            self.assertTrue(settings.save_output_dcp)
            self.assertTrue(settings.save_scratch_dcps)

    def test_scenario_specs_preserve_runtime_planner_action_and_iterations(self) -> None:
        manifest = {
            "scenarios": [
                {
                    "id": "physopt_runtime_smoke",
                    "runtime": "loop",
                    "planner": "scripted",
                    "action_id": "physopt.runtime",
                    "actions": [{"action_id": "physopt.runtime", "params": {}}],
                    "max_iterations": 1,
                }
            ]
        }

        scenario = scenario_specs_from_inputs(_args(), manifest)[0]

        self.assertEqual(scenario.id, "physopt_runtime_smoke")
        self.assertEqual(scenario.runtime, "loop")
        self.assertEqual(scenario.planner, "scripted")
        self.assertEqual(scenario.action_id, "physopt.runtime")
        self.assertEqual(scenario.max_iterations, 1)
        self.assertEqual(scenario.actions[0]["action_id"], "physopt.runtime")

    def test_cli_feature_extraction_scenario_is_measure_only(self) -> None:
        scenario = scenario_specs_from_inputs(
            _args(scenarios=FEATURE_EXTRACTION_SCENARIO),
            {},
        )[0]

        self.assertEqual(scenario.id, FEATURE_EXTRACTION_SCENARIO)
        self.assertEqual(scenario.runtime, "loop")
        self.assertEqual(scenario.planner, "null")
        self.assertIsNone(scenario.action_id)
        self.assertEqual(scenario.max_iterations, 0)
        self.assertEqual(scenario.controller_scenario, FEATURE_EXTRACTION_SCENARIO)

    def test_manifest_feature_extraction_scenario_allows_only_zero_iterations(self) -> None:
        manifest = {
            "scenarios": [
                {
                    "id": FEATURE_EXTRACTION_SCENARIO,
                    "max_iterations": 0,
                }
            ]
        }

        scenario = scenario_specs_from_inputs(_args(), manifest)[0]

        self.assertEqual(scenario.id, FEATURE_EXTRACTION_SCENARIO)
        self.assertEqual(scenario.runtime, "loop")
        self.assertEqual(scenario.planner, "null")
        self.assertEqual(scenario.max_iterations, 0)

        bad_manifest = {
            "scenarios": [
                {
                    "id": FEATURE_EXTRACTION_SCENARIO,
                    "max_iterations": 1,
                }
            ]
        }
        with self.assertRaisesRegex(ValueError, "requires max_iterations 0"):
            scenario_specs_from_inputs(_args(), bad_manifest)

    def test_invalid_scripted_action_fails_before_tool_execution(self) -> None:
        manifest = {
            "scenarios": [
                {
                    "id": "bad",
                    "planner": "scripted",
                    "actions": [{"params": {}}],
                }
            ]
        }

        with self.assertRaisesRegex(ValueError, "requires action_id"):
            scenario_specs_from_inputs(_args(), manifest)


def _args(**overrides):
    defaults = {
        "filter": None,
        "planner": "current-policy",
        "runtime": "loop",
        "scenarios": "physopt.runtime",
        "output_dir": Path("tools/benchmark/outputs"),
        "work_dir": Path("tools/benchmark/_work"),
        "compile_worker": "auto",
        "save_output_dcp": False,
        "save_scratch_dcps": False,
        "max_iterations": None,
    }
    defaults.update(overrides)
    return argparse.Namespace(**defaults)


if __name__ == "__main__":
    unittest.main()
