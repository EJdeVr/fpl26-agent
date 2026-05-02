from __future__ import annotations

import shutil
import unittest
import uuid
from pathlib import Path

from fpl26_agent.config import load_config
from fpl26_agent.features.snapshot import build_feature_snapshot
from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.types import CheckpointIdentity
from fpl26_agent.sessions.rw_worker_client import RwWorkerClient, RwWorkerClientError

from tests.integration.test_rw_worker_checkpoint_roundtrip import REAL_DCP, sha256_file
from tests.integration.test_rw_worker_lifecycle import (
    REPO_ROOT,
    WORK_ROOT,
    compile_worker,
    find_rapidwright_jar,
)

SECOND_REAL_DCP = (
    Path("C:/fpl26/THESIS/fpl26-benchmarks/Input/fpl26_contest_benchmarks")
    / "amd_mini-isp_2025.1.dcp"
)
REAL_FEATURE_DCPS = (REAL_DCP, SECOND_REAL_DCP)


@unittest.skipIf(shutil.which("javac") is None or shutil.which("java") is None, "Java toolchain not available")
class RwWorkerFeatureSnapshotIntegrationTests(unittest.TestCase):
    def test_feature_snapshot_repeats_stably_for_loaded_public_checkpoints(self) -> None:
        missing = [dcp for dcp in REAL_FEATURE_DCPS if not dcp.is_file()]
        if missing:
            self.skipTest(f"Real benchmark DCPs not available: {missing}")
        WORK_ROOT.mkdir(parents=True, exist_ok=True)
        tmp = WORK_ROOT / f"fpl26_rw_features_{uuid.uuid4().hex}"
        classes_dir = tmp / "classes"
        classes_dir.mkdir(parents=True)
        try:
            compile_worker(classes_dir)
            client = RwWorkerClient(
                classpath=[classes_dir, find_rapidwright_jar()],
                jvm_args=[f"-Duser.home={tmp.as_posix()}"],
                env={"APPDATA": str(tmp), "LOCALAPPDATA": str(tmp)},
                startup_timeout_sec=10,
                request_timeout_sec=60,
                project_root=REPO_ROOT,
            )
            client.start()
            feature_extraction = load_config().feature_extraction
            try:
                for dcp in REAL_FEATURE_DCPS:
                    with self.subTest(dcp=dcp.name):
                        checkpoint = CheckpointIdentity(
                            path=dcp,
                            byte_count=dcp.stat().st_size,
                            sha256=sha256_file(dcp),
                        )
                        client.read_checkpoint(dcp)
                        first = client.get_feature_snapshot(checkpoint, feature_extraction).result
                        second = client.get_feature_snapshot(checkpoint, feature_extraction).result
                        first_snapshot = build_feature_snapshot(
                            benchmark_id=dcp.stem,
                            contest=contest(),
                            fast_gate=fast_gate(),
                            worker_features=first,
                            thresholds=load_config().policy,
                        )
                        second_snapshot = build_feature_snapshot(
                            benchmark_id=dcp.stem,
                            contest=contest(),
                            fast_gate=fast_gate(),
                            worker_features=second,
                            thresholds=load_config().policy,
                        )

                        self.assertEqual(first, second)
                        self.assertEqual(first_snapshot.to_dict(), second_snapshot.to_dict())
                        self.assertEqual(first["checkpoint_sha256"], checkpoint.sha256)
                        self.assertGreater(first["cell_count"], 0)
                        self.assertGreater(first["net_count"], 0)
                        self.assertGreaterEqual(first["max_net_fanout"], 0)
                        self.assertNotEqual(
                            first["max_detour_ratio"],
                            1.0 + first["net_delay_fraction_top20_mean"],
                        )
            finally:
                client.close()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_feature_snapshot_requires_loaded_checkpoint(self) -> None:
        if not REAL_DCP.is_file():
            self.skipTest(f"Real benchmark DCP not available: {REAL_DCP}")
        WORK_ROOT.mkdir(parents=True, exist_ok=True)
        tmp = WORK_ROOT / f"fpl26_rw_features_unloaded_{uuid.uuid4().hex}"
        classes_dir = tmp / "classes"
        classes_dir.mkdir(parents=True)
        try:
            compile_worker(classes_dir)
            checkpoint = CheckpointIdentity(
                path=REAL_DCP,
                byte_count=REAL_DCP.stat().st_size,
                sha256=sha256_file(REAL_DCP),
            )
            client = RwWorkerClient(
                classpath=[classes_dir, find_rapidwright_jar()],
                jvm_args=[f"-Duser.home={tmp.as_posix()}"],
                env={"APPDATA": str(tmp), "LOCALAPPDATA": str(tmp)},
                startup_timeout_sec=10,
                request_timeout_sec=60,
                project_root=REPO_ROOT,
            )
            client.start()
            try:
                with self.assertRaisesRegex(RwWorkerClientError, "No checkpoint is loaded"):
                    client.get_feature_snapshot(checkpoint, load_config().feature_extraction)
            finally:
                client.close()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


def contest() -> ContestClockMetrics:
    return ContestClockMetrics(
        clock_name="clk_fpl26contest",
        period_ns=4.0,
        wns_ns=-0.25,
        fmax_mhz=235.294118,
        path_group="clk_fpl26contest",
    )


def fast_gate() -> FastGateResult:
    return FastGateResult(
        route_ok=True,
        hold_pulse=HoldPulseResult(
            hold_ok=True,
            pulse_width_ok=True,
            hold_wns_ns=0.01,
            pulse_width_violations=0,
        ),
        raw_line="fixture",
    )


if __name__ == "__main__":
    unittest.main()
