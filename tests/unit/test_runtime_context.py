from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

from fpl26_agent.actions import build_default_action_registry
from fpl26_agent.config import PathConfig, load_config
from fpl26_agent.diagnostics.policy import RunDiagnosticsPolicy
from fpl26_agent.planning import NullPlanner
from fpl26_agent.resources import ResourcePlan
from fpl26_agent.runtime.context import RunBudget, RunContext, RunIdentity, RunPaths


class RuntimeContextTests(unittest.TestCase):
    def test_run_paths_resolve_expected_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = RunPaths(
                input_dcp=root / "input.dcp",
                official_output=root / "out" / "official_output.dcp",
                scratch_root=root / "scratch",
                artifact_root=root / "artifacts",
                log_root=root / "logs",
                worker_home=root / "worker",
                preserved_candidate_root=root / "preserved",
            )

            self.assertEqual(paths.input_dcp, (root / "input.dcp").resolve())
            self.assertEqual(paths.official_output, (root / "out" / "official_output.dcp").resolve())
            payload = paths.to_json_dict()
            self.assertEqual(payload["scratch_root"], str((root / "scratch").resolve()))
            self.assertEqual(payload["preserved_candidate_root"], str((root / "preserved").resolve()))

    def test_run_budget_remaining_seconds(self) -> None:
        budget = RunBudget(max_iterations=3, started_monotonic=100.0, max_seconds=10.0)

        self.assertEqual(budget.remaining_seconds(now_monotonic=103.0), 7.0)
        self.assertEqual(budget.remaining_seconds(now_monotonic=111.0), 0.0)
        self.assertIsNone(
            RunBudget(max_iterations=3, started_monotonic=100.0).remaining_seconds(
                now_monotonic=103.0,
            )
        )

    def test_run_context_can_be_constructed_for_benchmark_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            input_dcp = root / "input.dcp"
            official_output = root / "scenario" / "official_output.dcp"
            config = _config(root)
            registry = build_default_action_registry()
            planner = NullPlanner()
            resources = ResourcePlan(
                logical_cores_source="config",
                visible_logical_cores=8,
                reserve_cores=1,
                usable_logical_cores=7,
                vivado_max_threads_requested=4,
                vivado_max_threads_effective=4,
            )

            context = RunContext.from_config(
                identity=RunIdentity(
                    run_id="run_001",
                    benchmark_id="vexriscv_re-place_2025.1",
                    scenario_id="physopt_runtime_smoke",
                ),
                config=config,
                input_dcp=input_dcp,
                official_output=official_output,
                max_iterations=1,
                resource_plan=resources,
                action_registry=registry,
                planner=planner,
                vivado_session=object(),
                rw_worker=object(),
            )

            self.assertEqual(context.identity.run_id, "run_001")
            self.assertEqual(context.contest_clock, config.contest_clock)
            self.assertEqual(context.paths.input_dcp, input_dcp.resolve())
            self.assertEqual(context.paths.official_output, official_output.resolve())
            self.assertEqual(context.checkpoint_manager.official_output, official_output.resolve())
            self.assertEqual(context.checkpoint_manager.scratch_root, config.paths.scratch_root.resolve())
            self.assertEqual(context.budget.max_iterations, 1)
            self.assertEqual(context.diagnostics_policy.profile, "production")
            payload = context.to_json_dict()
            self.assertTrue(payload["has_vivado_session"])
            self.assertTrue(payload["has_rw_worker"])
            self.assertTrue(payload["has_action_registry"])
            self.assertTrue(payload["has_planner"])
            self.assertEqual(payload["resource_plan"]["vivado_max_threads_effective"], 4)
            self.assertEqual(payload["diagnostics_policy"]["profile"], "production")

    def test_run_context_preserves_supplied_diagnostics_policy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            policy = RunDiagnosticsPolicy.from_profile("benchmark")
            context = RunContext.from_config(
                identity=RunIdentity(run_id="run_002"),
                config=_config(root),
                input_dcp=root / "input.dcp",
                official_output=root / "scenario" / "official_output.dcp",
                max_iterations=0,
                diagnostics_policy=policy,
            )

            self.assertIs(context.diagnostics_policy, policy)
            self.assertEqual(
                context.to_json_dict()["diagnostics_policy"]["profile"],
                "benchmark",
            )


def _config(root: Path):
    config = load_config()
    return replace(
        config,
        paths=PathConfig(
            output_root=root / "outputs",
            scratch_root=root / "scratch",
            artifact_root=root / "artifacts",
            log_root=root / "logs",
            official_output_name="official_output.dcp",
            scratch_prefix="scratch_",
        ),
    )


if __name__ == "__main__":
    unittest.main()
