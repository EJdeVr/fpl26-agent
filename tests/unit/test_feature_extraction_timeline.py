from __future__ import annotations

import tempfile
import unittest
import json
from pathlib import Path

from tools.benchmark.runtime_bridge import TimelineLogger


class FeatureExtractionTimelineTests(unittest.TestCase):
    def test_timeline_logger_writes_compact_markdown_overview(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            timeline = TimelineLogger(
                run_id="run_001",
                benchmark_id="example",
                scenario="feature_extraction",
                input_dcp=root / "input.dcp",
                timeline_json=root / "logs" / "timeline.json",
                timeline_md=root / "logs" / "timeline.md",
            )

            timeline.event("case.start", status="started")
            timeline.event(
                "vivado.tcl.end",
                duration_sec=1.25,
                details={"tool": "vivado", "operation": "export_timing_truth_snapshot"},
            )

            markdown = (root / "logs" / "timeline.md").read_text(encoding="utf-8")
            self.assertIn("# Control Loop Timeline", markdown)
            self.assertIn("| # | Time(s) | Duration(s) | Event | Status | Key Details |", markdown)
            self.assertIn("`vivado.tcl.end`", markdown)
            self.assertTrue((root / "logs" / "timeline.json").exists())
            timeline_json = json.loads(
                (root / "logs" / "timeline.json").read_text(encoding="utf-8")
            )
            self.assertEqual(
                timeline_json[-1]["operation"],
                "export_timing_truth_snapshot",
            )


if __name__ == "__main__":
    unittest.main()
