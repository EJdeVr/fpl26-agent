from __future__ import annotations

import unittest

from fpl26_agent.features.extraction import _timed_operation


class FeatureExtractionOperationTimingTests(unittest.TestCase):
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


class _InMemoryTimeline:
    def __init__(self) -> None:
        self.events: list[dict] = []

    def event(self, event_type: str, **kwargs) -> None:
        details = kwargs.pop("details", {}) or {}
        self.events.append({"event_type": event_type, **kwargs, **details})


if __name__ == "__main__":
    unittest.main()
