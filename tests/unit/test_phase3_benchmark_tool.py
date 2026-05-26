from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from fpl26_agent.config import repo_root


class FeatureExtractorBenchmarkToolTests(unittest.TestCase):
    def test_benchmark_uses_current_evidence_extraction_entry_point(self) -> None:
        source = _tool_path().read_text(encoding="utf-8")

        self.assertIn("tools/feature_extraction", str(_tool_path()).replace("\\", "/"))
        self.assertIn("from fpl26_agent.features.extraction import", source)
        self.assertIn("extract_feature_evidence(", source)
        self.assertIn("candidate_path_group_snapshot", source)
        self.assertNotIn("tools/phase3/run_feature_extractor_benchmark.py", source)

    def test_benchmark_skips_generated_output_and_scratch_dcps_by_default(self) -> None:
        tool = _load_tool_module()
        with tempfile.TemporaryDirectory(prefix="fpl26_feature_benchmark_") as tmp:
            root = Path(tmp)
            input_dcp = root / "Input" / "fpl26_contest_benchmarks" / "design.dcp"
            output_dcp = root / "Output" / "run" / "official_output.dcp"
            scratch_dcp = root / "Scratch" / "run" / "scratch_1.dcp"
            for path in (input_dcp, output_dcp, scratch_dcp):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("checkpoint", encoding="utf-8")

            selected, skipped = tool._select_dcp_paths(
                SimpleNamespace(
                    dcp=None,
                    benchmarks_root=root,
                    filter=None,
                    max_dcps=None,
                )
            )

        self.assertEqual(selected, [input_dcp.resolve()])
        self.assertEqual(skipped, [output_dcp.resolve(), scratch_dcp.resolve()])

    def test_explicit_dcp_selection_does_not_classify_generated_paths(self) -> None:
        tool = _load_tool_module()
        with tempfile.TemporaryDirectory(prefix="fpl26_feature_benchmark_") as tmp:
            dcp = Path(tmp) / "Output" / "run" / "official_output.dcp"
            dcp.parent.mkdir(parents=True, exist_ok=True)
            dcp.write_text("checkpoint", encoding="utf-8")

            selected, skipped = tool._select_dcp_paths(
                SimpleNamespace(
                    dcp=dcp,
                    benchmarks_root=Path(tmp),
                    filter=None,
                    max_dcps=None,
                )
            )

        self.assertEqual(selected, [dcp.resolve()])
        self.assertEqual(skipped, [])


def _tool_path() -> Path:
    return repo_root() / "tools" / "feature_extraction" / "feature_extraction_benchmark.py"


def _load_tool_module():
    path = _tool_path()
    spec = importlib.util.spec_from_file_location(
        "feature_extraction_benchmark_tool_for_tests",
        path,
    )
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load benchmark tool module from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


if __name__ == "__main__":
    unittest.main()
