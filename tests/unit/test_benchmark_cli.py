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
