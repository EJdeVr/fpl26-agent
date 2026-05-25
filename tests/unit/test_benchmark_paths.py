from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tools.benchmark.paths import filesystem_safe_id, scenario_paths


class BenchmarkPathsTests(unittest.TestCase):
    def test_scenario_paths_live_under_one_timestamped_run_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output_dir = root / "outputs"
            work_dir = root / "work"

            paths = scenario_paths(
                output_dir,
                work_dir,
                run_id="20260525T000000Z",
                benchmark_id="vexriscv_re-place_2025.1",
                scenario="physopt.runtime",
            )

            run_root = (output_dir / "20260525T000000Z").resolve()
            self.assertTrue(paths.output_root.is_relative_to(run_root))
            self.assertEqual(
                paths.output_root,
                run_root / "vexriscv_re-place_2025.1" / "physopt.runtime",
            )
            self.assertEqual(paths.scenario_summary_json.name, "summary.json")
            self.assertEqual(paths.timeline_jsonl.name, "timeline.jsonl")
            self.assertEqual(
                (run_root / "control_loop_benchmark.json").resolve().parent,
                run_root,
            )

    def test_filesystem_safe_id_replaces_path_unsafe_characters(self) -> None:
        self.assertEqual(filesystem_safe_id("a/b:c"), "a_b_c")


if __name__ == "__main__":
    unittest.main()
