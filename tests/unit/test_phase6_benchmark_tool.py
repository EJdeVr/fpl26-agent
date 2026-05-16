from __future__ import annotations

import importlib.util
import sys
import unittest
from types import SimpleNamespace

from fpl26_agent.config import repo_root


class Phase6BenchmarkToolTests(unittest.TestCase):
    def test_keep_rejected_candidates_preserves_non_forensic_rejections(self) -> None:
        tool = _load_tool_module()

        default_preserver = tool.FailureDcpPreserver(
            root=None,
            timeline=SimpleNamespace(),
        )
        experiment_preserver = tool.FailureDcpPreserver(
            root=None,
            timeline=SimpleNamespace(),
            keep_all_rejected=True,
        )

        self.assertFalse(
            default_preserver._should_keep_rejected_candidate(
                "route_repair_changed_criticality_unfavorably"
            )
        )
        self.assertTrue(
            experiment_preserver._should_keep_rejected_candidate(
                "route_repair_changed_criticality_unfavorably"
            )
        )

    def test_disable_equivalent_driver_sandbox_overrides_forced_entry_only(self) -> None:
        tool = _load_tool_module()

        catalog = tool.scenario_catalog(
            tool.ActionId.REPLICATE_CLUSTERED_MEDIUM.value,
            clustered_replication_type=tool.EQUIVALENT_DRIVER_REWIRE,
            disable_equivalent_driver_sandbox=True,
        )

        self.assertIsNotNone(catalog)
        entry = catalog[0]
        self.assertEqual(
            entry.params["allowed_replication_types"],
            [tool.EQUIVALENT_DRIVER_REWIRE],
        )
        self.assertIs(
            entry.params["equivalent_driver_post_rewire_sandbox_enabled"],
            False,
        )


def _load_tool_module():
    path = repo_root() / "tools" / "phase6" / "run_recipe_portfolio_benchmark.py"
    spec = importlib.util.spec_from_file_location("phase6_benchmark_tool_for_tests", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load benchmark tool module from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


if __name__ == "__main__":
    unittest.main()
