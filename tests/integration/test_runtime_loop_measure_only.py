from __future__ import annotations

import shutil
import unittest
from dataclasses import replace

from fpl26_agent.actions import build_default_action_registry
from fpl26_agent.config import load_config, repo_root
from fpl26_agent.planning import NullPlanner
from fpl26_agent.runtime.context import RunContext, RunIdentity
from fpl26_agent.runtime.loop import MEASURE_ONLY, run_optimizer_loop
from tests.unit.test_runtime_loop_fake import FakeRwWorker, FakeVivado, _measurement_factory


WORK = repo_root() / "tests" / "integration" / "work" / "runtime_loop_measure_only"


class RuntimeLoopMeasureOnlyIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        shutil.rmtree(WORK, ignore_errors=True)
        WORK.mkdir(parents=True)
        self.input_dcp = WORK / "input.dcp"
        self.output_dcp = WORK / "official_output.dcp"
        self.input_dcp.write_text("input", encoding="utf-8")
        base_config = load_config(None, benchmark_id="runtime_loop_measure_only")
        self.config = replace(
            base_config,
            contest_clock="clk_fpl26contest",
            paths=replace(
                base_config.paths,
                scratch_root=WORK / "scratch",
                artifact_root=WORK / "artifacts",
                log_root=WORK / "logs",
            ),
        )

    def tearDown(self) -> None:
        shutil.rmtree(WORK, ignore_errors=True)

    def test_measure_only_initializes_official_and_loads_both_engines(self) -> None:
        vivado = FakeVivado()
        rw_worker = FakeRwWorker()
        measure = _measurement_factory()
        result = run_optimizer_loop(
            RunContext.from_config(
                identity=RunIdentity(
                    run_id="runtime-loop-measure-only",
                    benchmark_id="runtime_loop_measure_only",
                    scenario_id="measure_only",
                ),
                config=self.config,
                input_dcp=self.input_dcp,
                official_output=self.output_dcp,
                max_iterations=0,
                vivado_session=vivado,
                rw_worker=rw_worker,
                action_registry=build_default_action_registry(),
                planner=NullPlanner(),
            ),
            measure_fn=measure,
        )

        self.assertEqual(self.input_dcp.read_text(encoding="utf-8"), "input")
        self.assertEqual(self.output_dcp.read_text(encoding="utf-8"), "input")
        self.assertEqual(result.status, "completed")
        self.assertEqual(result.stop_reason, MEASURE_ONLY)
        self.assertEqual(result.candidate_count, 0)
        self.assertEqual(result.official_output, self.output_dcp.resolve())
        self.assertEqual(result.final_metrics["clock_name"], "clk_fpl26contest")
        self.assertEqual(measure.calls, 1)
        working_best = WORK / "scratch" / "working_best_0.dcp"
        self.assertEqual(working_best.read_text(encoding="utf-8"), "input")
        self.assertEqual(vivado.opened, [working_best.resolve()])
        self.assertEqual(rw_worker.reloaded, [working_best.resolve()])


if __name__ == "__main__":
    unittest.main()
