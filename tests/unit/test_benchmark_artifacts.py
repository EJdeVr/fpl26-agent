from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from fpl26_agent.diagnostics.policy import RunDiagnosticsPolicy
from tools.benchmark.artifacts import (
    metrics_before_record,
    planner_trace_records,
    timeline_records,
    write_scenario_contract_files,
    write_scenario_summary,
)
from tools.benchmark.paths import scenario_paths
from tools.benchmark.tool_tracing import empty_tool_call_summary


class BenchmarkArtifactsTests(unittest.TestCase):
    def test_writes_required_files_for_no_candidate_scenario(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            paths = scenario_paths(
                Path(tmp) / "outputs",
                Path(tmp) / "work",
                run_id="run",
                benchmark_id="bench",
                scenario="no_action",
            )
            record = _record(candidate_results=[])
            events = [_event("dry_run.scenario")]

            write_scenario_contract_files(paths, events, record, result=None)
            write_scenario_summary(paths.scenario_summary_md, events, record)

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
                self.assertTrue((paths.output_root / name).exists(), name)
            self.assertTrue(paths.artifact_root.is_dir())
            self.assertEqual(paths.candidates_jsonl.read_text(encoding="utf-8"), "")
            metrics = json.loads(paths.metrics_before_json.read_text(encoding="utf-8"))
            self.assertFalse(metrics["available"])

    def test_writes_required_files_for_candidate_attempt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            paths = scenario_paths(
                Path(tmp) / "outputs",
                Path(tmp) / "work",
                run_id="run",
                benchmark_id="bench",
                scenario="physopt.runtime",
            )
            candidate = {
                "candidate_id": "cand-1",
                "action_id": "physopt.runtime",
                "outcome": "promoted",
                "delta_fmax_mhz": 1.25,
                "equivalence_outcome": "passed",
                "rejection_reason": None,
            }
            record = _record(candidate_results=[candidate])

            write_scenario_contract_files(paths, [_event("candidate.saved")], record, result=None)
            write_scenario_summary(paths.scenario_summary_md, [_event("candidate.saved")], record)

            candidate_lines = paths.candidates_jsonl.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(candidate_lines), 1)
            self.assertEqual(json.loads(candidate_lines[0])["candidate_id"], "cand-1")
            self.assertIn(
                "physopt.runtime",
                paths.scenario_summary_md.read_text(encoding="utf-8"),
            )

    def test_missing_metrics_record_is_explicitly_unavailable(self) -> None:
        self.assertEqual(
            metrics_before_record(None),
            {"available": False, "reason": "dry_run_or_controller_not_completed"},
        )

    def test_production_policy_compacts_timeline_and_planner_trace(self) -> None:
        policy = RunDiagnosticsPolicy.production()
        record = _record(candidate_results=[])
        record["planner_decisions"] = [
            {
                "trace_type": "planner_decision",
                "runtime": "loop",
                "decision": {
                    "kind": "action",
                    "action": {"action_id": "physopt.runtime", "params": {"x": 1}},
                },
            }
        ]
        events = [
            {
                **_event("feature_snapshot.summary"),
                "event_index": 1,
                "feature_snapshot": {"large": ["payload"]},
            }
        ]

        compact_events = timeline_records(events, diagnostics_policy=policy)
        compact_trace = planner_trace_records(record, result=None, diagnostics_policy=policy)

        self.assertEqual(compact_events[0]["diagnostics"], "details_omitted_by_policy")
        self.assertNotIn("feature_snapshot", compact_events[0])
        self.assertTrue(any(item.get("action_id") == "physopt.runtime" for item in compact_trace))
        self.assertFalse(any("decision" in item for item in compact_trace))

    def test_boundary_request_trace_is_written_to_planner_trace_and_summary(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            paths = scenario_paths(
                Path(tmp) / "outputs",
                Path(tmp) / "work",
                run_id="run",
                benchmark_id="bench",
                scenario="boundary",
            )
            record = _record(candidate_results=[])
            record["controller"] = "planner_boundary"
            record["planner"] = "boundary"
            record["boundary_request_trace"] = [
                {
                    "controller": "planner_boundary",
                    "request_index": 0,
                    "request_kind": "boundary_physopt_request",
                    "request_class": "BoundaryPhysoptRequest",
                    "handled_by": "ActionGateway",
                    "ok": True,
                    "group_id_source": "FeatureProvider",
                    "action_id": "physopt.runtime",
                    "raw_tcl_accepted": False,
                }
            ]

            write_scenario_contract_files(paths, [_event("boundary")], record, result=None)
            write_scenario_summary(paths.scenario_summary_md, [_event("boundary")], record)

            planner_lines = paths.planner_trace_jsonl.read_text(encoding="utf-8").splitlines()
            self.assertTrue(any("boundary_physopt_request" in line for line in planner_lines))
            summary = paths.scenario_summary_md.read_text(encoding="utf-8")
            self.assertIn("Planner Boundary Requests", summary)
            self.assertIn("FeatureProvider", summary)


def _record(*, candidate_results: list[dict]) -> dict:
    return {
        "benchmark_id": "bench",
        "scenario": "physopt.runtime",
        "controller": None,
        "boundary_request_trace": [],
        "status": "succeeded",
        "input_dcp": "input.dcp",
        "official_output": "official_output.dcp",
        "dcp_retention": {"save_output_dcp": False, "save_scratch_dcps": False},
        "dcp_cleanup": {},
        "timeline_md": "logs/timeline.md",
        "candidate_count": len(candidate_results),
        "promoted_count": sum(1 for item in candidate_results if item["outcome"] == "promoted"),
        "accepted_neutral_count": sum(
            1 for item in candidate_results if item["outcome"] == "accepted_neutral"
        ),
        "failures": [],
        "warnings": [],
        "candidate_results": candidate_results,
        "planner_decisions": [],
        "stop_reason": "test",
        "action_id": "physopt.runtime",
        "runtime": "loop",
        "planner": "scripted",
        "selected_action_spec": None,
        "dry_run": True,
        "event_counts": empty_tool_call_summary(),
    }


def _event(event_type: str) -> dict:
    return {
        "event_type": event_type,
        "duration_sec": 0.1,
        "status": "succeeded",
    }


if __name__ == "__main__":
    unittest.main()
