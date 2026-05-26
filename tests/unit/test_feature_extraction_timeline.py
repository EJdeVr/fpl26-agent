from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tools.feature_extraction.feature_extraction_benchmark import (
    _FeatureExtractionTimelineLogger,
)


class FeatureExtractionTimelineTests(unittest.TestCase):
    def test_timeline_logger_writes_compact_markdown_overview(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            timeline = _FeatureExtractionTimelineLogger(
                run_id="run_001",
                benchmark_id="example",
                case_name="01_example",
                case_index=1,
                case_total=1,
                input_dcp=root / "input.dcp",
                output_dir=root / "out",
                artifact_dir=root / "out" / "artifacts",
                work_dir=root / "work",
                timeline_json=root / "logs" / "timeline.json",
                timeline_md=root / "logs" / "timeline.md",
            )

            timeline.event("case.start", status="started")
            timeline.event(
                "vivado.tcl.end",
                duration_sec=1.25,
                details={"tool": "vivado", "operation": "export_vivado_critical_paths"},
            )

            markdown = (root / "logs" / "timeline.md").read_text(encoding="utf-8")
            self.assertIn("# Feature Extraction Timeline", markdown)
            self.assertIn("| # | Time(s) | Duration(s) | Event | Status | Key Details |", markdown)
            self.assertIn("`vivado.tcl.end`", markdown)
            self.assertIn("operation=export_vivado_critical_paths", markdown)
            self.assertTrue((root / "logs" / "timeline.json").exists())


if __name__ == "__main__":
    unittest.main()
