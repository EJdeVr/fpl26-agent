from __future__ import annotations

from pathlib import Path
import unittest

from fpl26_agent.runtime.context import RunIdentity
from fpl26_agent.runtime.results import (
    ActionAttemptRecord,
    PromotionSummary,
    RuntimeArtifactIndex,
    RuntimeIteration,
    RuntimeRunResult,
    ToolCallSummary,
)


class RuntimeResultsTests(unittest.TestCase):
    def test_runtime_artifact_index_serializes_paths(self) -> None:
        index = RuntimeArtifactIndex(
            summary_json=Path("summary.json"),
            summary_md=Path("summary.md"),
            timeline_jsonl=Path("timeline.jsonl"),
            candidates_jsonl=Path("candidates.jsonl"),
            metrics_before_json=Path("metrics_before.json"),
            metrics_after_json=Path("metrics_after.json"),
            planner_trace_jsonl=Path("planner_trace.jsonl"),
            tool_calls_json=Path("tool_calls.json"),
        )

        payload = index.to_json_dict()

        self.assertEqual(payload["summary_json"], "summary.json")
        self.assertEqual(payload["tool_calls_json"], "tool_calls.json")

    def test_runtime_run_result_serializes_benchmark_summary_shape(self) -> None:
        iteration = RuntimeIteration(
            iteration_index=1,
            action_id="physopt.runtime",
            outcome="PROMOTED",
            promoted=True,
            candidate_result={"candidate_id": "cand_001"},
        )
        attempt = ActionAttemptRecord(
            candidate_id="cand_001",
            iteration=1,
            action_id="physopt.runtime",
            action_params={},
            outcome="PROMOTED",
            promoted=True,
        )
        result = RuntimeRunResult(
            identity=RunIdentity(
                run_id="run_001",
                benchmark_id="vexriscv_re-place_2025.1",
                scenario_id="physopt_runtime_smoke",
            ),
            input_dcp=Path("input.dcp"),
            official_output=Path("official_output.dcp"),
            status="completed",
            stop_reason="iteration_bound",
            duration_sec=1.25,
            baseline_metrics={"fmax_mhz": 100.0},
            current_metrics={"fmax_mhz": 101.0},
            final_metrics={"fmax_mhz": 101.0},
            baseline_candidate={"candidate_id": "baseline"},
            feature_snapshot={"schema_version": 1},
            admissions=({"action_id": "physopt.runtime", "admitted": True},),
            ranked_actions=({"action_id": "physopt.runtime", "score": 1.0},),
            candidate_records=({"candidate_id": "cand_001", "promoted": True},),
            iterations=(iteration,),
            action_attempts=(attempt,),
            promotion=PromotionSummary(
                promoted_count=1,
                rejected_count=0,
                promoted_candidate_ids=("cand_001",),
                accepted_neutral_count=1,
                accepted_neutral_candidate_ids=("cand_002",),
            ),
            tool_calls=ToolCallSummary({"vivado_open_checkpoint_count": 1}),
            artifacts={"run_artifact_dir": Path("artifacts/run")},
            action_catalog=({"action_id": "physopt.runtime"},),
            catalog_mode="forced_single_action",
            compatibility_notes=("runtime_adapter",),
            artifact_index=RuntimeArtifactIndex(summary_json=Path("summary.json")),
        )

        payload = result.to_json_dict()

        self.assertEqual(result.promoted_count, 1)
        self.assertEqual(result.rejected_count, 0)
        self.assertEqual(result.accepted_neutral_count, 1)
        self.assertEqual(result.candidate_count, 1)
        self.assertEqual(payload["run_id"], "run_001")
        self.assertEqual(payload["benchmark_id"], "vexriscv_re-place_2025.1")
        self.assertEqual(payload["official_output"], "official_output.dcp")
        self.assertEqual(payload["iterations"][0]["iteration"], 1)
        self.assertEqual(payload["action_attempts"][0]["candidate_id"], "cand_001")
        self.assertEqual(payload["artifacts"]["run_artifact_dir"], str(Path("artifacts/run")))
        self.assertEqual(payload["artifact_index"]["summary_json"], "summary.json")
        self.assertEqual(payload["accepted_neutral_count"], 1)
        self.assertEqual(
            payload["promotion"]["accepted_neutral_candidate_ids"],
            ["cand_002"],
        )


if __name__ == "__main__":
    unittest.main()
