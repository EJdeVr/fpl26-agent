from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fpl26_agent.config import repo_root
from tools.benchmark.dcp_retention import DcpRetentionOptions, apply_dcp_retention
from tools.benchmark.manifest import benchmark_specs_from_inputs, scenario_specs_from_inputs
from tools.benchmark.paths import scenario_paths


class ControlLoopBenchmarkToolTests(unittest.TestCase):
    def test_benchmark_uses_runtime_compat_adapter(self) -> None:
        tool = _load_tool_module()

        self.assertTrue(hasattr(tool, "run_benchmark"))
        self.assertFalse(hasattr(tool, "run_one_scenario"))
        self.assertFalse(hasattr(tool, "run_compatible_control_loop"))

    def test_manifest_expands_benchmarks_and_scenarios(self) -> None:
        tool = _load_tool_module()
        manifest = {
            "benchmarks": [
                {"id": "vexriscv_re-place_2025.1", "filter": "vexriscv"},
            ],
            "scenarios": [
                {
                    "id": "physopt_runtime_smoke",
                    "runtime": "loop",
                    "planner": "scripted",
                    "action_id": "physopt.runtime",
                    "actions": [
                        {
                            "action_id": "physopt.runtime",
                            "params": {"target_path_group_ids": ["pg_1234567890"]},
                            "rationale": "smoke physopt run",
                        }
                    ],
                    "max_iterations": 1,
                }
            ],
        }
        args = tool.parse_args_for_test([])

        benchmarks = benchmark_specs_from_inputs(args, manifest)
        scenarios = scenario_specs_from_inputs(args, manifest)

        self.assertEqual(benchmarks[0].id, "vexriscv_re-place_2025.1")
        self.assertEqual(benchmarks[0].path_filter, "vexriscv")
        self.assertEqual(scenarios[0].id, "physopt_runtime_smoke")
        self.assertEqual(scenarios[0].runtime, "loop")
        self.assertEqual(scenarios[0].planner, "scripted")
        self.assertEqual(scenarios[0].action_id, "physopt.runtime")
        self.assertEqual(scenarios[0].actions[0]["action_id"], "physopt.runtime")
        self.assertEqual(scenarios[0].controller_scenario, "physopt.runtime")

    def test_manifest_rejects_invalid_scripted_action_shape(self) -> None:
        tool = _load_tool_module()
        manifest = {
            "scenarios": [
                {
                    "id": "bad_script",
                    "planner": "scripted",
                    "actions": [{"params": {}}],
                }
            ],
        }

        with self.assertRaisesRegex(ValueError, "requires action_id"):
            scenario_specs_from_inputs(tool.parse_args_for_test([]), manifest)

    def test_cli_scenarios_accept_runtime_loop_scripted_planner(self) -> None:
        tool = _load_tool_module()
        args = tool.parse_args_for_test(
            [
                "--runtime",
                "loop",
                "--planner",
                "scripted",
                "--scenarios",
                "physopt.runtime",
            ]
        )

        scenarios = scenario_specs_from_inputs(args, {})

        self.assertEqual(scenarios[0].runtime, "loop")
        self.assertEqual(scenarios[0].planner, "scripted")
        self.assertEqual(scenarios[0].action_id, "physopt.runtime")

    def test_default_dcp_retention_deletes_output_and_scratch_bundles(self) -> None:
        tool = _load_tool_module()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = scenario_paths(
                root / "outputs",
                root / "work",
                run_id="run",
                benchmark_id="bench",
                scenario="scenario",
            )
            paths.official_output.parent.mkdir(parents=True)
            paths.official_output.write_text("official", encoding="utf-8")
            paths.official_output.with_suffix(".edf").write_text("edf", encoding="utf-8")
            scratch = paths.scratch_root / "scratch_1.dcp"
            scratch.parent.mkdir(parents=True)
            scratch.write_text("scratch", encoding="utf-8")
            scratch.with_suffix(".edf").write_text("scratch-edf", encoding="utf-8")
            preserved = paths.preserved_candidate_root / "failed.dcp"
            preserved.parent.mkdir(parents=True)
            preserved.write_text("preserved", encoding="utf-8")

            cleanup = apply_dcp_retention(
                paths,
                DcpRetentionOptions(),
            )

            self.assertFalse(paths.official_output.exists())
            self.assertFalse(paths.official_output.with_suffix(".edf").exists())
            self.assertFalse(paths.scratch_root.exists())
            self.assertFalse(paths.preserved_candidate_root.exists())
            self.assertEqual(cleanup.errors, ())
            self.assertIn(paths.official_output, cleanup.removed_paths)
            self.assertIn(scratch, cleanup.removed_paths)
            self.assertIn(preserved, cleanup.removed_paths)

    def test_dcp_retention_flags_keep_output_and_scratch_bundles(self) -> None:
        tool = _load_tool_module()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = scenario_paths(
                root / "outputs",
                root / "work",
                run_id="run",
                benchmark_id="bench",
                scenario="scenario",
            )
            paths.official_output.parent.mkdir(parents=True)
            paths.official_output.write_text("official", encoding="utf-8")
            scratch = paths.scratch_root / "scratch_1.dcp"
            scratch.parent.mkdir(parents=True)
            scratch.write_text("scratch", encoding="utf-8")

            cleanup = apply_dcp_retention(
                paths,
                DcpRetentionOptions(
                    save_output_dcp=True,
                    save_scratch_dcps=True,
                ),
            )

            self.assertTrue(paths.official_output.exists())
            self.assertTrue(scratch.exists())
            self.assertEqual(cleanup.errors, ())
            self.assertEqual(cleanup.removed_paths, ())
            self.assertIn(paths.official_output, cleanup.retained_paths)
            self.assertIn(scratch, cleanup.retained_paths)

    def test_dry_run_writes_phase_free_artifact_contract(self) -> None:
        tool = _load_tool_module()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest_path = root / "manifest.yaml"
            output_dir = root / "outputs"
            work_dir = root / "work"
            manifest_path.write_text(
                "\n".join(
                    [
                        "run:",
                        "  max_iterations: 1",
                        f"  output_dir: {output_dir.as_posix()}",
                        f"  work_dir: {work_dir.as_posix()}",
                        "  compile_worker: never",
                        "benchmarks:",
                        "  - id: vexriscv_re-place_2025.1",
                        "    filter: vexriscv_re-place_2025.1",
                        "scenarios:",
                        "  - id: physopt_runtime_smoke",
                        "    planner: scripted",
                        "    action_id: physopt.runtime",
                        "    actions:",
                        "      - action_id: physopt.runtime",
                        "        params:",
                        "          target_path_group_ids: [pg_1234567890]",
                        "        rationale: smoke physopt run",
                        "    max_iterations: 1",
                        "  - id: no_action",
                        "    planner: null",
                        "    max_iterations: 1",
                        "  - id: runtime_loop_no_action",
                        "    runtime: loop",
                        "    planner: null",
                        "    max_iterations: 1",
                        "",
                    ]
                ),
                encoding="utf-8",
            )

            with patch.object(
                sys,
                "argv",
                [
                    "run_recipe_portfolio_benchmark.py",
                    "--manifest",
                    str(manifest_path),
                    "--dry-run",
                ],
            ):
                exit_code = tool.main()

            self.assertEqual(exit_code, 0)
            run_dirs = [path for path in output_dir.iterdir() if path.is_dir()]
            self.assertEqual(len(run_dirs), 1)
            run_dir = run_dirs[0]
            self.assertTrue((run_dir / "control_loop_benchmark.json").exists())
            self.assertTrue((run_dir / "control_loop_benchmark.md").exists())
            self.assertFalse(list(output_dir.glob("control_loop_benchmark_*.json")))
            self.assertFalse(list(output_dir.glob("control_loop_benchmark_*.md")))
            for scenario in ("physopt_runtime_smoke", "no_action", "runtime_loop_no_action"):
                scenario_dirs = list(output_dir.glob(f"*/vexriscv_re-place_2025.1/{scenario}"))
                self.assertEqual(len(scenario_dirs), 1)
                scenario_dir = scenario_dirs[0]
                for name in (
                    "summary.json",
                    "summary.md",
                    "timeline.jsonl",
                    "candidates.jsonl",
                    "metrics_before.json",
                    "metrics_after.json",
                    "planner_trace.jsonl",
                    "tool_calls.json",
                ):
                    self.assertTrue((scenario_dir / name).exists(), name)
                self.assertTrue((scenario_dir / "artifacts").is_dir())
                summary_text = (scenario_dir / "summary.md").read_text(encoding="utf-8")
                self.assertIn("Control Loop Scenario Summary", summary_text)
                self.assertIn("Tool State Evidence", summary_text)
                self.assertNotIn("Phase 7", summary_text)
                summary = json.loads((scenario_dir / "summary.json").read_text(encoding="utf-8"))
                self.assertIn("tool_state_evidence", summary)
                self.assertIn("reload_counts", summary["tool_state_evidence"])
                self.assertEqual(
                    summary["dcp_retention"],
                    {"save_output_dcp": False, "save_scratch_dcps": False},
                )
            trace = (
                list(output_dir.glob("*/vexriscv_re-place_2025.1/physopt_runtime_smoke"))[0]
                / "planner_trace.jsonl"
            ).read_text(encoding="utf-8")
            self.assertIn("planner_decision", trace)
            self.assertIn("runtime_adapter_action_filter", trace)
            self.assertIn("selected_action_spec", trace)
            self.assertIn("physopt.runtime", trace)

    def test_dry_run_rejects_unknown_manifest_action_through_registry(self) -> None:
        tool = _load_tool_module()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest_path = root / "manifest.yaml"
            output_dir = root / "outputs"
            work_dir = root / "work"
            manifest_path.write_text(
                "\n".join(
                    [
                        "run:",
                        "  max_iterations: 1",
                        f"  output_dir: {output_dir.as_posix()}",
                        f"  work_dir: {work_dir.as_posix()}",
                        "  compile_worker: never",
                        "benchmarks:",
                        "  - id: vexriscv_re-place_2025.1",
                        "    filter: vexriscv_re-place_2025.1",
                        "scenarios:",
                        "  - id: bad_action",
                        "    planner: scripted",
                        "    actions:",
                        "      - action_id: missing.action",
                        "        params: {}",
                        "        rationale: must fail before tool startup",
                        "",
                    ]
                ),
                encoding="utf-8",
            )

            with patch.object(
                sys,
                "argv",
                [
                    "run_recipe_portfolio_benchmark.py",
                    "--manifest",
                    str(manifest_path),
                    "--dry-run",
                ],
            ):
                exit_code = tool.main()

            self.assertEqual(exit_code, 2)
            scenario_dirs = list(output_dir.glob("*/vexriscv_re-place_2025.1/bad_action"))
            self.assertEqual(len(scenario_dirs), 1)
            scenario_dir = scenario_dirs[0]
            summary = (scenario_dir / "summary.json").read_text(encoding="utf-8")
            timeline = (scenario_dir / "timeline.jsonl").read_text(encoding="utf-8")
            self.assertIn("action_registry_validation", summary)
            self.assertIn("Unknown action_id: missing.action", summary)
            self.assertIn("dcp.exception", timeline)
            self.assertTrue((scenario_dir / "planner_trace.jsonl").exists())


def _load_tool_module():
    path = repo_root() / "tools" / "benchmark" / "run_recipe_portfolio_benchmark.py"
    spec = importlib.util.spec_from_file_location("control_loop_benchmark_tool_for_tests", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load benchmark tool module from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


if __name__ == "__main__":
    unittest.main()
