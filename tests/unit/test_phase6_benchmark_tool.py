from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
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

    def test_disable_equivalent_driver_sandbox_fails_closed(self) -> None:
        tool = _load_tool_module()

        with self.assertRaisesRegex(ValueError, "obsolete"):
            tool.scenario_catalog(
                tool.ActionId.REPLICATE_CLUSTERED_MEDIUM.value,
                clustered_replication_type=tool.EQUIVALENT_DRIVER_REWIRE,
                disable_equivalent_driver_sandbox=True,
            )

    def test_clustered_sandbox_enabled_updates_clustered_action_params(self) -> None:
        tool = _load_tool_module()

        catalog = tool.scenario_catalog(
            tool.ActionId.REPLICATE_CLUSTERED_MEDIUM.value,
            clustered_replication_type=tool.EQUIVALENT_DRIVER_REWIRE,
            clustered_sandbox_enabled=True,
            clustered_sandbox_worker_count=2,
        )

        self.assertIsNotNone(catalog)
        assert catalog is not None
        self.assertEqual(len(catalog), 1)
        params = catalog[0].params
        self.assertEqual(params["allowed_replication_types"], [tool.EQUIVALENT_DRIVER_REWIRE])
        self.assertTrue(params["clustered_sandbox_enabled"])
        self.assertEqual(params["clustered_sandbox_worker_count"], 2)

    def test_output_dcp_retention_discards_by_default(self) -> None:
        tool = _load_tool_module()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            official = root / "official_output.dcp"
            official.write_bytes(b"dcp")
            events: list[dict[str, object]] = []
            paths = _scenario_paths(tool, root, official)

            result = tool.apply_output_dcp_retention(
                paths,
                SimpleNamespace(event=lambda event_type, **kwargs: events.append({"event_type": event_type, **kwargs})),
                keep_output_dcps=False,
            )

            self.assertFalse(official.exists())
            self.assertTrue(result["official_output_removed"])
            self.assertFalse(result["official_output_retained"])
            self.assertEqual(events[-1]["event_type"], "official.output.discard")

    def test_output_dcp_retention_flag_keeps_output(self) -> None:
        tool = _load_tool_module()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            official = root / "official_output.dcp"
            official.write_bytes(b"dcp")
            events: list[dict[str, object]] = []
            paths = _scenario_paths(tool, root, official)

            result = tool.apply_output_dcp_retention(
                paths,
                SimpleNamespace(event=lambda event_type, **kwargs: events.append({"event_type": event_type, **kwargs})),
                keep_output_dcps=True,
            )

            self.assertTrue(official.exists())
            self.assertFalse(result["official_output_removed"])
            self.assertTrue(result["official_output_retained"])
            self.assertEqual(events[-1]["event_type"], "official.output.retention")


def _load_tool_module():
    path = repo_root() / "tools" / "phase6" / "run_recipe_portfolio_benchmark.py"
    spec = importlib.util.spec_from_file_location("phase6_benchmark_tool_for_tests", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load benchmark tool module from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _scenario_paths(tool, root: Path, official: Path):
    return tool.ScenarioRunPaths(
        output_root=root,
        scratch_root=root / "scratch",
        artifact_root=root / "artifacts",
        log_root=root / "logs",
        preserved_candidate_root=root / "preserved_candidates",
        official_output=official,
        worker_home=root / "rw_worker_home",
        timeline_json=root / "logs" / "timeline.json",
        timeline_md=root / "logs" / "timeline.md",
        scenario_summary_md=root / "summary.md",
    )


if __name__ == "__main__":
    unittest.main()
