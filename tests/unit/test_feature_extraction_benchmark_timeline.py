from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from fpl26_agent.features.extraction import _timed_operation
from tools.feature_extraction.feature_extraction_benchmark import (
    _FeatureExtractionTimelineLogger,
    _TimelineRwWorker,
    _TimelineVivadoSession,
)


class FeatureExtractionBenchmarkTimelineTests(unittest.TestCase):
    def test_vivado_tcl_wrapper_records_script_and_stdout_timing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            timeline = _timeline(Path(tmp))
            vivado = _TimelineVivadoSession(_FakeVivado(), timeline)

            result = vivado.run_tcl("puts hello\nputs world", operation="unit_tcl")

            self.assertEqual(result.stdout, "hello\nworld\n")
            event_types = [event["event_type"] for event in timeline.events]
            self.assertIn("vivado.tcl.start", event_types)
            self.assertIn("vivado.tcl.end", event_types)
            end_event = next(
                event
                for event in timeline.events
                if event["event_type"] == "vivado.tcl.end"
            )
            self.assertEqual(end_event["operation"], "unit_tcl")
            self.assertEqual(end_event["script_line_count"], 2)
            self.assertEqual(end_event["stdout_line_count"], 2)
            self.assertIsInstance(end_event["duration_sec"], float)
            self.assertTrue(timeline.timeline_json.is_file())
            persisted = json.loads(timeline.timeline_json.read_text(encoding="utf-8"))
            self.assertEqual(len(persisted), len(timeline.events))

    def test_rapidwright_wrapper_records_enrichment_counts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            timeline = _timeline(Path(tmp))
            worker = _TimelineRwWorker(_FakeRwWorker(), timeline)

            response = worker.enrich_candidate_path_groups(
                checkpoint={"sha256": "abcdef0123456789"},
                candidate_path_group_snapshot={
                    "candidate_path_groups": [{"candidate_group_id": "pg_a"}],
                },
                vivado_path_export={},
                mapping_only=False,
                high_fanout_min=64,
            )

            self.assertEqual(response.result["status"], "ok")
            end_event = next(
                event
                for event in timeline.events
                if event["event_type"] == "rapidwright.enrich_candidate_path_groups.end"
            )
            self.assertEqual(end_event["candidate_group_count"], 1)
            self.assertEqual(end_event["response_candidate_group_count"], 1)
            self.assertEqual(end_event["checkpoint_sha256_prefix"], "abcdef0123456789")

    def test_extraction_timed_operation_records_operation_duration(self) -> None:
        timeline = _InMemoryTimeline()
        operations: list[dict] = []

        with _timed_operation(
            operations,
            "unit_operation",
            timeline=timeline,
            details={"detail": "value"},
        ):
            pass

        self.assertEqual(operations[0]["operation"], "unit_operation")
        self.assertEqual(operations[0]["status"], "ok")
        self.assertIn("duration_sec", operations[0])
        self.assertEqual(timeline.events[0]["event_type"], "feature_extraction.step.start")
        self.assertEqual(timeline.events[-1]["event_type"], "feature_extraction.step.end")
        self.assertEqual(timeline.events[-1]["operation"], "unit_operation")


def _timeline(root: Path) -> _FeatureExtractionTimelineLogger:
    return _FeatureExtractionTimelineLogger(
        run_id="run",
        benchmark_id="bench",
        case_name="01_bench",
        case_index=1,
        case_total=1,
        input_dcp=root / "input.dcp",
        output_dir=root / "out",
        artifact_dir=root / "out" / "artifacts",
        work_dir=root / "work",
        timeline_json=root / "out" / "logs" / "timeline.json",
        timeline_md=root / "out" / "logs" / "timeline.md",
    )


class _InMemoryTimeline:
    def __init__(self) -> None:
        self.events: list[dict] = []

    def event(self, event_type: str, **kwargs) -> None:
        details = kwargs.pop("details", {}) or {}
        self.events.append({"event_type": event_type, **kwargs, **details})


class _FakeVivado:
    executable = "vivado"
    thread_budget = None

    def run_tcl(self, _script: str, **_kwargs):
        return _TclResult("hello\nworld\n")


class _FakeRwWorker:
    java_executable = "java"
    main_class = "Worker"

    def enrich_candidate_path_groups(self, **_kwargs):
        return _Response(
            {
                "status": "ok",
                "candidate_groups": [{"candidate_group_id": "pg_a"}],
                "mapping_report": {
                    "status": "ok",
                    "candidate_groups": [{"candidate_group_id": "pg_a"}],
                },
                "summary": {"groups_with_geometry": 1},
            }
        )


class _TclResult:
    def __init__(self, stdout: str) -> None:
        self.stdout = stdout


class _Response:
    def __init__(self, result: dict) -> None:
        self.result = result


if __name__ == "__main__":
    unittest.main()
