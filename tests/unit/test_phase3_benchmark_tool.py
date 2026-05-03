from __future__ import annotations

import unittest

from fpl26_agent.config import repo_root


class Phase3BenchmarkToolTests(unittest.TestCase):
    def _tool_source(self) -> str:
        path = repo_root() / "tools" / "phase3" / "run_feature_extractor_benchmark.py"
        return path.read_text(encoding="utf-8")

    def test_benchmark_closes_previous_vivado_design_before_opening_next_dcp(self) -> None:
        source = self._tool_source()

        self.assertIn('failure_stage = "vivado_close_previous_design"', source)
        self.assertIn('vivado.run_tcl("catch {close_design -quiet}")', source)
        self.assertLess(
            source.index('failure_stage = "vivado_close_previous_design"'),
            source.index('failure_stage = "vivado_open_checkpoint"'),
        )
        self.assertIn('failure_stage = "rw_load_checkpoint"', source)


if __name__ == "__main__":
    unittest.main()
