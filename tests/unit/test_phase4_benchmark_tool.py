from __future__ import annotations

import importlib.util
import shutil
import sys
import unittest
from pathlib import Path

from fpl26_agent.config import repo_root
from fpl26_agent.controller import NO_EXECUTABLE_ACTION


class Phase4BenchmarkToolTests(unittest.TestCase):
    def setUp(self) -> None:
        self.work = repo_root() / "tools" / "phase4" / "_test_work"
        shutil.rmtree(self.work, ignore_errors=True)
        self.work.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        shutil.rmtree(self.work, ignore_errors=True)

    def test_discover_dcps_skips_generated_output_and_scratch_by_default(self) -> None:
        tool = _load_tool_module()
        root = self.work / "benchmarks"
        input_dcp = root / "Input" / "fpl26_contest_benchmarks" / "design.dcp"
        output_dcp = root / "Output" / "run" / "official_output.dcp"
        scratch_dcp = root / "Scratch" / "run" / "scratch_1.dcp"
        for path in (input_dcp, output_dcp, scratch_dcp):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("dcp", encoding="utf-8")

        paths, skipped = tool.discover_dcps(root, None, None, include_output_dcps=False)
        included, _ = tool.discover_dcps(root, None, None, include_output_dcps=True)

        self.assertEqual(paths, [input_dcp.resolve()])
        self.assertEqual(set(skipped), {output_dcp.resolve(), scratch_dcp.resolve()})
        self.assertEqual(set(included), {input_dcp.resolve(), output_dcp.resolve(), scratch_dcp.resolve()})

    def test_expected_noop_rejection_classifies_as_success(self) -> None:
        tool = _load_tool_module()
        candidate_artifact, regression_log = self._artifact_files()

        classification = tool.classify_expected_phase4_safety(
            candidate_results=[_noop_rejection()],
            promoted_count=0,
            stop_reason=NO_EXECUTABLE_ACTION,
            max_iterations=2,
            input_sha256="same",
            final_official_sha256="same",
            candidate_artifact_paths=[candidate_artifact],
            regression_log_path=regression_log,
            surviving_scratch_paths=[],
        )

        self.assertEqual(classification.status, "succeeded")
        self.assertEqual(classification.failures, ())

    def test_unexpected_promotion_classifies_as_failure(self) -> None:
        tool = _load_tool_module()
        candidate_artifact, regression_log = self._artifact_files()
        promoted = {
            **_noop_rejection(),
            "outcome": "PROMOTED",
            "promoted": True,
            "rejection_reason": None,
        }

        classification = tool.classify_expected_phase4_safety(
            candidate_results=[promoted],
            promoted_count=1,
            stop_reason=NO_EXECUTABLE_ACTION,
            max_iterations=2,
            input_sha256="same",
            final_official_sha256="same",
            candidate_artifact_paths=[candidate_artifact],
            regression_log_path=regression_log,
            surviving_scratch_paths=[],
        )

        self.assertEqual(classification.status, "failed")
        self.assertIn("unexpected_promotion", classification.failures)
        self.assertIn("unexpected_candidate_promoted", classification.failures)

    def test_missing_candidate_and_regression_artifacts_classify_as_failure(self) -> None:
        tool = _load_tool_module()

        classification = tool.classify_expected_phase4_safety(
            candidate_results=[_noop_rejection()],
            promoted_count=0,
            stop_reason=NO_EXECUTABLE_ACTION,
            max_iterations=2,
            input_sha256="same",
            final_official_sha256="same",
            candidate_artifact_paths=[],
            regression_log_path=self.work / "missing_regressions.jsonl",
            surviving_scratch_paths=[],
        )

        self.assertEqual(classification.status, "failed")
        self.assertIn("missing_candidate_artifact", classification.failures)
        self.assertIn("missing_regression_log", classification.failures)

    def test_surviving_scratch_classifies_as_failure(self) -> None:
        tool = _load_tool_module()
        candidate_artifact, regression_log = self._artifact_files()

        classification = tool.classify_expected_phase4_safety(
            candidate_results=[_noop_rejection()],
            promoted_count=0,
            stop_reason=NO_EXECUTABLE_ACTION,
            max_iterations=2,
            input_sha256="same",
            final_official_sha256="same",
            candidate_artifact_paths=[candidate_artifact],
            regression_log_path=regression_log,
            surviving_scratch_paths=[self.work / "scratch_1.dcp"],
        )

        self.assertEqual(classification.status, "failed")
        self.assertIn("surviving_scratch", classification.failures)

    def test_changed_official_hash_after_rejection_classifies_as_failure(self) -> None:
        tool = _load_tool_module()
        candidate_artifact, regression_log = self._artifact_files()

        classification = tool.classify_expected_phase4_safety(
            candidate_results=[_noop_rejection()],
            promoted_count=0,
            stop_reason=NO_EXECUTABLE_ACTION,
            max_iterations=2,
            input_sha256="before",
            final_official_sha256="after",
            candidate_artifact_paths=[candidate_artifact],
            regression_log_path=regression_log,
            surviving_scratch_paths=[],
        )

        self.assertEqual(classification.status, "failed")
        self.assertIn("official_hash_changed_after_rejection", classification.failures)

    def test_timed_context_records_startup_time(self) -> None:
        tool = _load_tool_module()
        timings: dict[str, float] = {}
        inner = _FakeContext()
        wrapper = tool.TimedContext(inner, timings, "fake_startup")

        with wrapper as entered:
            self.assertIs(entered, wrapper)
            self.assertTrue(inner.entered)
            self.assertEqual(entered.ping(), "pong")

        self.assertTrue(inner.exited)
        self.assertIn("fake_startup", timings)
        self.assertGreaterEqual(timings["fake_startup"], 0.0)

    def test_summary_row_exposes_compact_timing_fields(self) -> None:
        tool = _load_tool_module()

        row = tool.summary_row(
            {
                "benchmark_id": "design",
                "input_dcp": "design.dcp",
                "status": "succeeded",
                "elapsed_sec": 7.0,
                "stage_timings_sec": {
                    "control_loop_total": 6.0,
                    "vivado_startup": 1.5,
                    "rw_worker_startup": 0.5,
                },
                "candidate_count": 1,
                "promoted_count": 0,
                "stop_reason": "no_executable_action",
                "candidate_outcome": "REJECTED",
                "rejection_reason": "no_contest_fmax_gain",
                "scratch_cleanup_status": "clean",
                "equivalence_smoke": {"status": "not_requested"},
                "error": None,
            }
        )

        self.assertEqual(row["control_loop_total_sec"], 6.0)
        self.assertEqual(row["vivado_startup_sec"], 1.5)
        self.assertEqual(row["rw_worker_startup_sec"], 0.5)

    def _artifact_files(self) -> tuple[Path, Path]:
        candidate_artifact = self.work / "0001_noop.candidate.json"
        regression_log = self.work / "regressions.jsonl"
        candidate_artifact.write_text("{}", encoding="utf-8")
        regression_log.write_text("{}\n", encoding="utf-8")
        return candidate_artifact, regression_log


def _noop_rejection() -> dict[str, object]:
    return {
        "action_id": "p4.validation_noop",
        "outcome": "REJECTED",
        "promoted": False,
        "rejection_reason": "no_contest_fmax_gain",
    }


class _FakeContext:
    def __init__(self) -> None:
        self.entered = False
        self.exited = False

    def __enter__(self):
        self.entered = True
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.exited = True

    def ping(self) -> str:
        return "pong"


def _load_tool_module():
    path = repo_root() / "tools" / "phase4" / "run_control_loop_benchmark.py"
    spec = importlib.util.spec_from_file_location("phase4_benchmark_tool_for_tests", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load benchmark tool module from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


if __name__ == "__main__":
    unittest.main()
