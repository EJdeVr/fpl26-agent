from __future__ import annotations

import shutil
import unittest
import uuid
from pathlib import Path

from fpl26_agent.types import CheckpointIdentity
from fpl26_agent.sessions.rw_worker_client import RwWorkerClient, RwWorkerClientError

from tests.integration.test_rw_worker_checkpoint_roundtrip import REAL_DCP, sha256_file
from tests.integration.test_rw_worker_lifecycle import (
    REPO_ROOT,
    WORK_ROOT,
    compile_worker,
    find_rapidwright_jar,
)


@unittest.skipIf(shutil.which("javac") is None or shutil.which("java") is None, "Java toolchain not available")
class RwWorkerFeatureSnapshotIntegrationTests(unittest.TestCase):
    def test_feature_snapshot_repeats_stably_for_loaded_checkpoint(self) -> None:
        if not REAL_DCP.is_file():
            self.skipTest(f"Real benchmark DCP not available: {REAL_DCP}")
        WORK_ROOT.mkdir(parents=True, exist_ok=True)
        tmp = WORK_ROOT / f"fpl26_rw_features_{uuid.uuid4().hex}"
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
                client.read_checkpoint(REAL_DCP)
                first = client.get_feature_snapshot(checkpoint).result
                second = client.get_feature_snapshot(checkpoint).result

                self.assertEqual(first, second)
                self.assertEqual(first["checkpoint_sha256"], checkpoint.sha256)
                self.assertGreater(first["cell_count"], 0)
                self.assertGreater(first["net_count"], 0)
                self.assertGreaterEqual(first["max_net_fanout"], 0)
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
                    client.get_feature_snapshot(checkpoint)
            finally:
                client.close()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
