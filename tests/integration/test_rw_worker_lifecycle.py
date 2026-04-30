from __future__ import annotations

import shutil
import subprocess
import unittest
import uuid
from pathlib import Path

from fpl26_agent.sessions.rw_worker_client import RwWorkerClient, RwWorkerClientError


REPO_ROOT = Path(__file__).resolve().parents[2]
SERVER_SOURCE = (
            REPO_ROOT
    / "java"
    / "rw_worker"
    / "src"
    / "main"
    / "java"
    / "com"
    / "fpl26"
    / "rw"
    / "RwWorkerServer.java"
)
WORK_ROOT = REPO_ROOT / "tests" / "integration" / "work"


@unittest.skipIf(shutil.which("javac") is None or shutil.which("java") is None, "Java toolchain not available")
class RwWorkerLifecycleIntegrationTests(unittest.TestCase):
    def test_worker_start_health_check_and_shutdown(self) -> None:
        WORK_ROOT.mkdir(parents=True, exist_ok=True)
        tmp = WORK_ROOT / f"fpl26_rw_worker_{uuid.uuid4().hex}"
        classes_dir = tmp / "classes"
        classes_dir.mkdir(parents=True)
        try:
            subprocess.run(
                ["javac", "-d", str(classes_dir), str(SERVER_SOURCE)],
                check=True,
                text=True,
                capture_output=True,
            )

            client = RwWorkerClient(
                classpath=classes_dir,
                startup_timeout_sec=5,
                request_timeout_sec=5,
                project_root=REPO_ROOT,
            )
            client.start()
            process = client._process
            try:
                response = client.health_check()
                self.assertEqual(response.result["status"], "ok")
                self.assertEqual(response.result["protocol"], "stdio-json-v1")
                self.assertIsNotNone(process)
                self.assertIsNone(process.poll())
            finally:
                client.close()

            self.assertIsNotNone(process)
            self.assertIsNotNone(process.poll())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_worker_start_failure_surfaces_cleanly(self) -> None:
        client = RwWorkerClient(
            java_executable="java",
            classpath=Path("missing-classes"),
            startup_timeout_sec=1,
            request_timeout_sec=1,
            project_root=REPO_ROOT,
        )

        with self.assertRaises((RwWorkerClientError, TimeoutError)):
            client.start()


if __name__ == "__main__":
    unittest.main()
