from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

from fpl26_agent.config import repo_root


class FeatureExtractorBenchmarkToolTests(unittest.TestCase):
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

    def test_benchmark_has_explicit_output_dcp_include_flag(self) -> None:
        source = self._tool_source()

        self.assertIn("--include-output-dcps", source)
        self.assertIn("include_output_dcps=args.include_output_dcps", source)
        self.assertIn("Skipped generated Output/Scratch DCPs", source)

    def test_generated_output_dcp_classification(self) -> None:
        tool = _load_tool_module()
        root = Path("C:/fpl26/THESIS/fpl26-benchmarks")

        self.assertFalse(
            tool.is_generated_benchmark_dcp(
                root / "Input" / "fpl26_contest_benchmarks" / "design.dcp",
                root,
            )
        )
        self.assertTrue(
            tool.is_generated_benchmark_dcp(
                root / "Output" / "phase1_signoff" / "official_output.dcp",
                root,
            )
        )
        self.assertTrue(
            tool.is_generated_benchmark_dcp(
                root / "Scratch" / "run" / "scratch_1.dcp",
                root,
            )
        )


def _load_tool_module():
    path = repo_root() / "tools" / "phase3" / "run_feature_extractor_benchmark.py"
    spec = importlib.util.spec_from_file_location("phase3_benchmark_tool_for_tests", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load benchmark tool module from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


if __name__ == "__main__":
    unittest.main()
