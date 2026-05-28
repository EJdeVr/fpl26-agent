from __future__ import annotations

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from fpl26_agent.diagnostics.policy import ArtifactRetentionPolicy
from tools.benchmark.dcp_retention import DcpRetentionOptions, apply_dcp_retention
from tools.benchmark.paths import scenario_paths


class BenchmarkDcpRetentionTests(unittest.TestCase):
    def test_default_retention_removes_output_and_scratch_bundles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            paths = scenario_paths(
                Path(tmp) / "outputs",
                Path(tmp) / "work",
                run_id="run",
                benchmark_id="bench",
                scenario="scenario",
            )
            paths.official_output.parent.mkdir(parents=True)
            paths.official_output.write_text("official", encoding="utf-8")
            scratch = paths.scratch_root / "scratch_1.dcp"
            scratch.parent.mkdir(parents=True)
            scratch.write_text("scratch", encoding="utf-8")
            preserved = paths.preserved_candidate_root / "failed.dcp"
            preserved.parent.mkdir(parents=True)
            preserved.write_text("preserved", encoding="utf-8")

            cleanup = apply_dcp_retention(paths, DcpRetentionOptions())

            self.assertFalse(paths.official_output.exists())
            self.assertFalse(paths.scratch_root.exists())
            self.assertFalse(paths.preserved_candidate_root.exists())
            self.assertEqual(cleanup.errors, ())
            self.assertIn(paths.official_output, cleanup.removed_paths)
            self.assertIn(scratch, cleanup.removed_paths)
            self.assertIn(preserved, cleanup.removed_paths)

    def test_save_output_preserves_only_final_output_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            paths = scenario_paths(
                Path(tmp) / "outputs",
                Path(tmp) / "work",
                run_id="run",
                benchmark_id="bench",
                scenario="scenario",
            )
            paths.official_output.parent.mkdir(parents=True)
            paths.official_output.write_text("official", encoding="utf-8")
            scratch = paths.scratch_root / "scratch_1.dcp"
            scratch.parent.mkdir(parents=True)
            scratch.write_text("scratch", encoding="utf-8")

            cleanup = apply_dcp_retention(
                paths,
                DcpRetentionOptions(save_output_dcp=True),
            )

            self.assertTrue(paths.official_output.exists())
            self.assertFalse(paths.scratch_root.exists())
            self.assertIn(paths.official_output, cleanup.retained_paths)
            self.assertIn(scratch, cleanup.removed_paths)

    def test_save_scratch_preserves_scratch_and_candidate_bundles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            paths = scenario_paths(
                Path(tmp) / "outputs",
                Path(tmp) / "work",
                run_id="run",
                benchmark_id="bench",
                scenario="scenario",
            )
            paths.official_output.parent.mkdir(parents=True)
            paths.official_output.write_text("official", encoding="utf-8")
            scratch = paths.scratch_root / "scratch_1.dcp"
            scratch.parent.mkdir(parents=True)
            scratch.write_text("scratch", encoding="utf-8")

            cleanup = apply_dcp_retention(
                paths,
                DcpRetentionOptions(save_scratch_dcps=True),
            )

            self.assertFalse(paths.official_output.exists())
            self.assertTrue(scratch.exists())
            self.assertIn(scratch, cleanup.retained_paths)

    def test_cleanup_refuses_to_delete_output_outside_managed_area(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = scenario_paths(
                root / "outputs",
                root / "work",
                run_id="run",
                benchmark_id="bench",
                scenario="scenario",
            )
            outside = root / "input.dcp"
            outside.write_text("must survive", encoding="utf-8")
            unsafe_paths = replace(paths, official_output=outside.resolve())

            cleanup = apply_dcp_retention(unsafe_paths, DcpRetentionOptions())

            self.assertTrue(outside.exists())
            self.assertTrue(cleanup.errors)
            self.assertIn("outside_managed_benchmark_area", cleanup.errors[0]["error"])

    def test_retention_options_convert_to_artifact_retention_policy(self) -> None:
        retention = DcpRetentionOptions(
            save_output_dcp=True,
            save_scratch_dcps=True,
        )

        policy = retention.to_artifact_retention_policy()
        round_trip = DcpRetentionOptions.from_artifact_retention_policy(policy)

        self.assertIsInstance(policy, ArtifactRetentionPolicy)
        self.assertTrue(policy.save_output_dcp)
        self.assertTrue(policy.save_scratch_dcps)
        self.assertFalse(policy.save_rejected_candidate_dcps)
        self.assertFalse(policy.save_failure_forensics_dcps)
        self.assertEqual(round_trip, retention)


if __name__ == "__main__":
    unittest.main()
