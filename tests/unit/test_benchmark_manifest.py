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
                    "diagnostics_profile": "production",
                    "replay_boundary_requests": True,
                }
            }
            settings = run_settings_from_inputs(
                _args(
                    output_dir=root / "cli_outputs",
                    work_dir=root / "cli_work",
                    compile_worker="auto",
                    save_output_dcp=False,
                    save_scratch_dcps=True,
                    diagnostics_profile="benchmark",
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
            self.assertEqual(settings.diagnostics_profile, "production")
            self.assertTrue(settings.replay_boundary_requests)

    def test_manifest_benchmarks_can_be_filtered_by_cli_filter(self) -> None:
        manifest = {
            "benchmarks": [
                {"id": "vexriscv_re-place_2025.1", "filter": "vexriscv_re-place_2025.1"},
                {"id": "amd_mini-isp_2025.1", "filter": "amd_mini-isp_2025.1"},
            ]
        }

        specs = benchmark_specs_from_inputs(
            _args(filter="vexriscv_re-place_2025.1"),
            manifest,
        )

        self.assertEqual([spec.id for spec in specs], ["vexriscv_re-place_2025.1"])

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

    def test_manifest_rejects_non_loop_runtime(self) -> None:
        manifest = {
            "scenarios": [
                {
                    "id": "old_runtime",
                    "runtime": "compat",
                    "planner": "null",
                    "max_iterations": 1,
                }
            ]
        }

        with self.assertRaisesRegex(ValueError, "runtime must be 'loop'"):
            scenario_specs_from_inputs(_args(), manifest)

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

    def test_boundary_manifest_scenarios_decode_requests(self) -> None:
        manifest = {
            "scenarios": [
                {
                    "id": FEATURE_EXTRACTION_SCENARIO,
                    "runtime": "loop",
                    "planner": "null",
                    "controller": "planner_boundary",
                    "requests": [
                        {"type": "get_global_features"},
                        {"type": "list_path_groups"},
                        {"type": "get_most_critical_group"},
                        {"type": "get_overlap_summary"},
                    ],
                    "max_iterations": 0,
                },
                {
                    "id": "physopt_runtime_most_critical",
                    "runtime": "loop",
                    "planner": "boundary",
                    "controller": "planner_boundary",
                    "requests": [
                        {"type": "get_global_features"},
                        {"type": "list_path_groups"},
                        {"type": "get_most_critical_group"},
                        {
                            "type": "propose_physopt",
                            "action_id": "physopt.runtime",
                            "target": {"mode": "most_critical_group"},
                        },
                    ],
                    "max_iterations": 1,
                },
            ]
        }

        feature, physopt = scenario_specs_from_inputs(_args(), manifest)

        self.assertEqual(feature.controller, "planner_boundary")
        self.assertEqual(feature.requests[2]["kind"], "get_most_critical_group_features")
        self.assertEqual(physopt.planner, "boundary")
        self.assertEqual(physopt.action_id, "physopt.runtime")
        self.assertEqual(physopt.requests[-1]["kind"], "propose_physopt")

    def test_manifest_scenario_filter_selects_manifest_ids(self) -> None:
        manifest = {
            "scenarios": [
                {"id": "first", "planner": "null", "max_iterations": 1},
                {"id": "second", "planner": "null", "max_iterations": 1},
            ]
        }

        scenarios = scenario_specs_from_inputs(_args(scenarios="second"), manifest)

        self.assertEqual([scenario.id for scenario in scenarios], ["second"])

    def test_boundary_manifest_rejects_raw_or_direct_action_fields(self) -> None:
        forbidden_requests = [
            {"type": "propose_physopt", "action_id": "physopt.runtime", "target": {"mode": "global"}, "vivado_tcl": "puts bad"},
            {"type": "propose_physopt", "action_id": "physopt.runtime", "target": {"mode": "global"}, "params": {}},
            {"type": "propose_physopt", "action_id": "physopt.runtime", "target": {"mode": "groups"}},
            {"type": "unknown_request"},
        ]
        for request in forbidden_requests:
            with self.subTest(request=request):
                with self.assertRaises(ValueError):
                    scenario_specs_from_inputs(
                        _args(),
                        {
                            "scenarios": [
                                {
                                    "id": "bad_boundary",
                                    "runtime": "loop",
                                    "planner": "boundary",
                                    "controller": "planner_boundary",
                                    "requests": [request],
                                    "max_iterations": 1,
                                }
                            ]
                        },
                    )


def _args(**overrides):
    defaults = {
        "filter": None,
        "planner": "current-policy",
        "runtime": "loop",
        "scenarios": None,
        "output_dir": Path("tools/benchmark/outputs"),
        "work_dir": Path("tools/benchmark/_work"),
        "compile_worker": "auto",
        "save_output_dcp": False,
        "save_scratch_dcps": False,
        "diagnostics_profile": "benchmark",
        "max_iterations": None,
        "replay_boundary_requests": False,
    }
    defaults.update(overrides)
    return argparse.Namespace(**defaults)


if __name__ == "__main__":
    unittest.main()
