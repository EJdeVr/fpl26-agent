from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tools.benchmark.manifest import FEATURE_EXTRACTION_SCENARIO, ScenarioSpec
from tools.benchmark.run_recipe_portfolio_benchmark import parse_args_for_test
from tools.benchmark.runner import run_benchmark, scenario_iterations


class BenchmarkRunnerTests(unittest.TestCase):
    def test_feature_extraction_scenario_forces_zero_iterations(self) -> None:
        scenario = ScenarioSpec(
            id=FEATURE_EXTRACTION_SCENARIO,
            runtime="loop",
            planner="null",
        )

        self.assertEqual(scenario_iterations(None, scenario), 0)
        self.assertEqual(scenario_iterations(0, scenario), 0)
        with self.assertRaisesRegex(ValueError, "requires max_iterations 0"):
            scenario_iterations(1, scenario)

    def test_runner_writes_dry_run_artifacts_and_aggregate_inside_run_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output_dir = root / "outputs"
            work_dir = root / "work"
            args = parse_args_for_test(
                [
                    "--dry-run",
                    "--output-dir",
                    str(output_dir),
                    "--work-dir",
                    str(work_dir),
                    "--filter",
                    "vexriscv_re-place_2025.1",
                    "--scenarios",
                    "physopt.runtime",
                    "--runtime",
                    "loop",
                    "--planner",
                    "scripted",
                    "--max-dcps",
                    "1",
                    "--max-iterations",
                    "1",
                ]
            )

            result = run_benchmark(args)

            self.assertEqual(result.exit_code, 0)
            run_root = result.records_json.parent
            self.assertEqual(result.summary_path.parent, run_root)
            scenario_dir = run_root / "vexriscv_re-place_2025.1" / "physopt.runtime"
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


if __name__ == "__main__":
    unittest.main()
