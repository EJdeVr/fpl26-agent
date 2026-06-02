from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fpl26_agent.config import load_config
from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.runtime.compat import (
    BenchmarkRunRequest,
    normalize_legacy_result,
    run_compatible_control_loop,
)
from fpl26_agent.runtime.context import RunIdentity
from fpl26_agent.runtime.results import PromotionSummary, RuntimeRunResult
from fpl26_agent.types import ActionId, CandidateOutcome


class RuntimeCompatTests(unittest.TestCase):
    def test_normalizes_legacy_result_to_phase_free_summary(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_artifacts = root / "run_artifacts"
            equivalence_artifacts = root / "equivalence"
            run_artifacts.mkdir()
            equivalence_artifacts.mkdir()
            (run_artifacts / "0001.candidate.json").write_text("{}", encoding="utf-8")
            (run_artifacts / "0001.recipe_provenance.json").write_text("{}", encoding="utf-8")
            (run_artifacts / "regressions.jsonl").write_text("", encoding="utf-8")
            (equivalence_artifacts / "0001.equivalence.json").write_text("{}", encoding="utf-8")

            request = _request(root)
            legacy = SimpleNamespace(
                official_output=root / "official_output.dcp",
                baseline=SimpleNamespace(
                    contest_metrics=ContestClockMetrics(
                        clock_name="clk_fpl26contest",
                        period_ns=3.0,
                        wns_ns=-0.1,
                        fmax_mhz=322.58,
                        path_group="clk_fpl26contest",
                    ),
                    feature_snapshot={"schema_version": 1, "design_scale": "small"},
                    to_candidate_result=lambda: _dict_like(
                        {
                            "candidate_id": "baseline",
                            "outcome": CandidateOutcome.BASELINE.value,
                        }
                    ),
                ),
                current_best_metrics=ContestClockMetrics(
                    clock_name="clk_fpl26contest",
                    period_ns=3.0,
                    wns_ns=0.0,
                    fmax_mhz=333.33,
                    path_group="clk_fpl26contest",
                ),
                admissions=(
                    _dict_like({"action_id": ActionId.PHYSOPT_RUNTIME.value, "admitted": True}),
                ),
                ranked_actions=(
                    _dict_like({"action_id": ActionId.PHYSOPT_RUNTIME.value, "score": 1.0}),
                ),
                candidate_results=(
                    _dict_like(
                        {
                            "candidate_id": "0001_physopt-runtime",
                            "iteration": 1,
                            "action_id": ActionId.PHYSOPT_RUNTIME.value,
                            "action_params": {"directive": "Explore"},
                            "outcome": CandidateOutcome.PROMOTED.value,
                            "promoted": True,
                            "rejection_reason": None,
                        }
                    ),
                    _dict_like(
                        {
                            "candidate_id": "0002_physopt-runtime",
                            "iteration": 2,
                            "action_id": ActionId.PHYSOPT_RUNTIME.value,
                            "action_params": {},
                            "outcome": CandidateOutcome.REJECTED.value,
                            "promoted": False,
                            "rejection_reason": "no_improvement",
                        }
                    ),
                    _dict_like(
                        {
                            "candidate_id": "0003_physopt-runtime",
                            "iteration": 3,
                            "action_id": ActionId.PHYSOPT_RUNTIME.value,
                            "action_params": {},
                            "outcome": CandidateOutcome.ACCEPTED_NEUTRAL.value,
                            "promoted": False,
                            "rejection_reason": None,
                        }
                    ),
                ),
                promoted_count=1,
                stop_reason="max_iterations",
                run_artifact_dir=run_artifacts,
                equivalence_artifact_dir=equivalence_artifacts,
            )

            summary = normalize_legacy_result(
                legacy,
                request=request,
                action_catalog=(_dict_like({"action_id": ActionId.PHYSOPT_RUNTIME.value}),),
                duration_sec=1.25,
            )

            self.assertEqual(summary.status, "completed")
            self.assertEqual(summary.stop_reason, "max_iterations")
            self.assertEqual(summary.promoted_count, 1)
            self.assertEqual(summary.rejected_count, 1)
            self.assertEqual(summary.accepted_neutral_count, 1)
            self.assertEqual(summary.candidate_count, 3)
            self.assertEqual(summary.action_attempts[0].action_id, ActionId.PHYSOPT_RUNTIME.value)
            self.assertEqual(summary.iterations[1].rejection_reason, "no_improvement")
            payload = summary.to_json_dict()
            self.assertEqual(payload["official_output"], str(root / "official_output.dcp"))
            self.assertEqual(payload["artifacts"]["run_artifact_dir"], str(run_artifacts))
            self.assertEqual(
                payload["artifacts"]["candidate_artifact_paths"],
                [str(run_artifacts / "0001.candidate.json")],
            )
            self.assertEqual(payload["action_catalog"][0]["action_id"], ActionId.PHYSOPT_RUNTIME.value)

    def test_run_compatible_control_loop_routes_to_runtime_loop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            request = _request(root)
            runtime_result = RuntimeRunResult(
                identity=RunIdentity(
                    run_id=request.run_id,
                    benchmark_id=request.benchmark_id,
                    scenario_id=request.scenario_id,
                ),
                input_dcp=request.input_dcp,
                official_output=request.output_dcp,
                status="completed",
                stop_reason="planner_no_action",
                iterations=(),
                promotion=PromotionSummary(promoted_count=0, rejected_count=0),
                artifacts={},
                catalog_mode="runtime_loop",
            )

            with patch("fpl26_agent.runtime.compat.run_optimizer_loop", return_value=runtime_result) as run_loop:
                summary = run_compatible_control_loop(request)

            self.assertEqual(summary.stop_reason, "planner_no_action")
            self.assertEqual(summary.catalog_mode, "runtime_loop")
            self.assertEqual(summary.compatibility_notes, ("runtime_loop_compatibility_adapter",))
            context = run_loop.call_args.args[0]
            self.assertEqual(context.paths.input_dcp, request.input_dcp.resolve())
            self.assertEqual(context.paths.official_output, request.output_dcp.resolve())
            self.assertEqual(context.budget.max_iterations, request.max_iterations)
            self.assertIsNotNone(context.action_registry)
            self.assertIsNotNone(context.planner)


def _request(root: Path) -> BenchmarkRunRequest:
    return BenchmarkRunRequest(
        input_dcp=root / "input.dcp",
        output_dcp=root / "official_output.dcp",
        config=load_config(),
        run_id="test_run",
        benchmark_id="test_benchmark",
        scenario_id="physopt_runtime_smoke",
        action_id=ActionId.PHYSOPT_RUNTIME.value,
        max_iterations=1,
        vivado_session_factory=lambda: object(),
        rw_worker_factory=lambda: object(),
        candidate_store_factory=lambda *args, **kwargs: object(),
    )


def _dict_like(payload: dict[str, object]):
    return SimpleNamespace(to_dict=lambda: dict(payload))


if __name__ == "__main__":
    unittest.main()
