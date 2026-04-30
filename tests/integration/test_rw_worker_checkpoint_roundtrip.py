from __future__ import annotations

import shutil
import hashlib
import unittest
import uuid
from pathlib import Path

from fpl26_agent.sessions.rw_worker_client import RwWorkerClient, RwWorkerClientError

from tests.integration.test_rw_worker_lifecycle import (
    REPO_ROOT,
    WORK_ROOT,
    compile_worker,
    find_rapidwright_jar,
)


REAL_DCP = (
    Path("C:/fpl26/THESIS/fpl26-benchmarks/Input/fpl26_contest_benchmarks")
    / "vexriscv_re-place_2025.1.dcp"
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@unittest.skipIf(shutil.which("javac") is None or shutil.which("java") is None, "Java toolchain not available")
class RwWorkerCheckpointRoundtripTests(unittest.TestCase):
    def test_load_write_reload_and_clone_keep_worker_warm(self) -> None:
        WORK_ROOT.mkdir(parents=True, exist_ok=True)
        tmp = WORK_ROOT / f"fpl26_rw_checkpoint_{uuid.uuid4().hex}"
        classes_dir = tmp / "classes"
        data_dir = tmp / "data"
        classes_dir.mkdir(parents=True)
        data_dir.mkdir(parents=True)
        try:
            compile_worker(classes_dir)
            written_dcp = data_dir / "written.dcp"
            scratch_dcp = data_dir / "scratch_7.dcp"
            if not REAL_DCP.is_file():
                self.skipTest(f"Real benchmark DCP not available: {REAL_DCP}")

            client = RwWorkerClient(
                classpath=[classes_dir, find_rapidwright_jar()],
                jvm_args=[f"-Duser.home={tmp.as_posix()}"],
                env={"APPDATA": str(tmp), "LOCALAPPDATA": str(tmp)},
                startup_timeout_sec=10,
                request_timeout_sec=60,
                project_root=REPO_ROOT,
            )
            client.start()
            process = client._process
            try:
                loaded = client.read_checkpoint(REAL_DCP)
                written = client.write_checkpoint(written_dcp)
                reloaded = client.reload_from(written_dcp)
                cloned = client.clone_to_scratch(written_dcp, scratch_dcp)

                self.assertTrue(written_dcp.is_file())
                self.assertTrue(scratch_dcp.is_file())
                self.assertEqual(loaded.result["action"], "load_current")
                self.assertEqual(written.result["action"], "write_current")
                self.assertEqual(reloaded.result["action"], "reload_from")
                self.assertEqual(cloned.result["action"], "clone_to_scratch")
                self.assertGreater(cloned.result["byte_count"], 0)
                self.assertEqual(cloned.result["sha256"], sha256_file(scratch_dcp))
                self.assertIsNotNone(process)
                self.assertIsNone(process.poll())
            finally:
                client.close()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_write_without_loaded_checkpoint_fails_cleanly(self) -> None:
        WORK_ROOT.mkdir(parents=True, exist_ok=True)
        tmp = WORK_ROOT / f"fpl26_rw_checkpoint_{uuid.uuid4().hex}"
        classes_dir = tmp / "classes"
        data_dir = tmp / "data"
        classes_dir.mkdir(parents=True)
        data_dir.mkdir(parents=True)
        try:
            compile_worker(classes_dir)
            client = RwWorkerClient(
                classpath=[classes_dir, find_rapidwright_jar()],
                jvm_args=[f"-Duser.home={tmp.as_posix()}"],
                env={"APPDATA": str(tmp), "LOCALAPPDATA": str(tmp)},
                startup_timeout_sec=5,
                request_timeout_sec=5,
                project_root=REPO_ROOT,
            )
            client.start()
            try:
                with self.assertRaisesRegex(RwWorkerClientError, "No checkpoint is loaded"):
                    client.write_checkpoint(data_dir / "missing.dcp")
            finally:
                client.close()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
