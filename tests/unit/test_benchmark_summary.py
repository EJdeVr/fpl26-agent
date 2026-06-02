from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tools.benchmark.summary import print_summary_table, summary_row, write_summary


class BenchmarkSummaryTests(unittest.TestCase):
    def test_summary_row_preserves_aggregate_fields(self) -> None:
        row = summary_row(_record())

        self.assertEqual(row["benchmark_id"], "bench")
        self.assertEqual(row["scenario"], "physopt.runtime")
        self.assertEqual(row["vivado_open_checkpoint_count"], 1)
        self.assertEqual(row["rw_reload_count"], 2)
        self.assertEqual(row["accepted_neutral_count"], 1)

    def test_write_summary_stays_inside_run_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_root = Path(tmp) / "outputs" / "20260525T000000Z"
            summary_path = run_root / "control_loop_benchmark.md"
            record = _record()
            row = summary_row(record)

            write_summary(summary_path, [record], [row], skipped_dcp_paths=[])

            self.assertTrue(summary_path.exists())
            self.assertEqual(summary_path.parent, run_root)
            text = summary_path.read_text(encoding="utf-8")
            self.assertIn("Control Loop Recipe Portfolio Benchmark", text)
            self.assertIn("physopt.runtime", text)

    def test_print_summary_table_accepts_summary_rows(self) -> None:
        print_summary_table([summary_row(_record())])


def _record() -> dict:
    return {
        "benchmark_id": "bench",
        "scenario": "physopt.runtime",
        "status": "succeeded",
        "elapsed_sec": 1.25,
        "candidate_count": 1,
        "promoted_count": 1,
        "accepted_neutral_count": 1,
        "stop_reason": "max_iterations",
        "error": None,
        "input_dcp": "input.dcp",
        "official_output": "official_output.dcp",
        "timeline_json": "logs/timeline.json",
        "timeline_md": "logs/timeline.md",
        "scenario_summary_md": "summary.md",
        "failures": [],
        "warnings": [],
        "event_counts": {
            "vivado_open_checkpoint_count": 1,
            "rw_reload_count": 2,
            "rw_detour_move_plan_call_count": 0,
            "rw_detour_move_apply_call_count": 0,
        },
    }


if __name__ == "__main__":
    unittest.main()
