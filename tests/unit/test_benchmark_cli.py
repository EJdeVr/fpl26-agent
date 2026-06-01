from __future__ import annotations

import importlib.util
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fpl26_agent.config import repo_root


class BenchmarkCliTests(unittest.TestCase):
    def test_main_delegates_to_runner(self) -> None:
        tool = _load_tool_module()

        with patch.object(tool, "run_benchmark", return_value=SimpleNamespace(exit_code=17)) as runner:
            exit_code = tool.main(["--dry-run"])

        self.assertEqual(exit_code, 17)
        runner.assert_called_once()
        self.assertTrue(getattr(runner.call_args.args[0], "dry_run"))
        self.assertIsNone(getattr(runner.call_args.args[0], "scenarios"))

    def test_manifest_scenario_filter_is_optional(self) -> None:
        tool = _load_tool_module()

        args = tool.parse_args_for_test(
            ["--manifest", "tools/benchmark/benchmark_manifest.example.yaml", "--scenarios", "feature_extraction"]
        )

        self.assertEqual(args.scenarios, "feature_extraction")

    def test_boundary_replay_is_opt_in(self) -> None:
        tool = _load_tool_module()

        default_args = tool.parse_args_for_test([])
        replay_args = tool.parse_args_for_test(["--replay-boundary-requests"])

        self.assertFalse(default_args.replay_boundary_requests)
        self.assertTrue(replay_args.replay_boundary_requests)


def _load_tool_module():
    path = repo_root() / "tools" / "benchmark" / "run_recipe_portfolio_benchmark.py"
    spec = importlib.util.spec_from_file_location("control_loop_benchmark_cli_for_tests", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load benchmark tool module from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


if __name__ == "__main__":
    unittest.main()
