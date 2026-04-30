from __future__ import annotations

import shutil
import subprocess
import unittest
import uuid
import sysconfig
import json
import os
from pathlib import Path

from fpl26_agent.sessions.rw_worker_client import RwWorkerClient, RwWorkerClientError
from fpl26_agent.config import load_config
from fpl26_agent.controller import build_rw_worker_client


REPO_ROOT = Path(__file__).resolve().parents[2]
JAVA_SOURCE_ROOT = REPO_ROOT / "java" / "rw_worker" / "src" / "main" / "java"
WORK_ROOT = REPO_ROOT / "tests" / "integration" / "work"


@unittest.skipIf(shutil.which("javac") is None or shutil.which("java") is None, "Java toolchain not available")
class RwWorkerLifecycleIntegrationTests(unittest.TestCase):
    def test_worker_start_health_check_and_shutdown(self) -> None:
        WORK_ROOT.mkdir(parents=True, exist_ok=True)
        tmp = WORK_ROOT / f"fpl26_rw_worker_{uuid.uuid4().hex}"
        classes_dir = tmp / "classes"
        classes_dir.mkdir(parents=True)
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

    def test_default_config_launches_real_worker_when_compiled(self) -> None:
        WORK_ROOT.mkdir(parents=True, exist_ok=True)
        default_classes = REPO_ROOT / "java" / "rw_worker" / "build" / "classes" / "java" / "main"
        default_classes.mkdir(parents=True, exist_ok=True)
        compile_worker(default_classes)

        config = load_config()
        home = WORK_ROOT / "rw_worker_default_home"
        home.mkdir(parents=True, exist_ok=True)
        client = build_rw_worker_client(config)
        client.jvm_args.append(f"-Duser.home={home.as_posix()}")
        client.env.update(
            {
                "APPDATA": str(home),
                "LOCALAPPDATA": str(home),
            }
        )
        client.start()
        try:
            self.assertEqual(client.health_check().result["status"], "ok")
        finally:
            client.close()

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

    def test_worker_rejects_schema_mismatch_and_missing_params(self) -> None:
        WORK_ROOT.mkdir(parents=True, exist_ok=True)
        tmp = WORK_ROOT / f"fpl26_rw_worker_bad_request_{uuid.uuid4().hex}"
        classes_dir = tmp / "classes"
        classes_dir.mkdir(parents=True)
        process: subprocess.Popen[str] | None = None
        try:
            compile_worker(classes_dir)
            classpath = os.pathsep.join([str(classes_dir), str(find_rapidwright_jar())])
            process = subprocess.Popen(
                ["java", f"-Duser.home={tmp.as_posix()}", "-cp", classpath, "com.fpl26.rw.RwWorkerServer"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env={**os.environ, "APPDATA": str(tmp), "LOCALAPPDATA": str(tmp)},
            )
            assert process.stdin is not None
            assert process.stdout is not None

            process.stdin.write(
                json.dumps({"schema_version": 99, "id": "bad-schema", "method": "health", "params": {}})
                + "\n"
            )
            process.stdin.write(
                json.dumps({"schema_version": 1, "id": "missing-params", "method": "health"}) + "\n"
            )
            process.stdin.write(
                json.dumps({"schema_version": 1, "id": "shutdown", "method": "shutdown", "params": {}})
                + "\n"
            )
            process.stdin.flush()

            bad_schema = json.loads(process.stdout.readline())
            missing_params = json.loads(process.stdout.readline())
            shutdown = json.loads(process.stdout.readline())

            self.assertFalse(bad_schema["ok"])
            self.assertIn("schema_version", bad_schema["error"])
            self.assertFalse(missing_params["ok"])
            self.assertIn("params", missing_params["error"])
            self.assertTrue(shutdown["ok"])
        finally:
            if process is not None:
                if process.poll() is None:
                    process.kill()
                process.wait(timeout=5)
                if process.stdin is not None:
                    process.stdin.close()
                if process.stdout is not None:
                    process.stdout.close()
                if process.stderr is not None:
                    process.stderr.close()
            shutil.rmtree(tmp, ignore_errors=True)


def compile_worker(classes_dir: Path) -> None:
    sources = [str(path) for path in JAVA_SOURCE_ROOT.rglob("*.java")]
    rapidwright_jar = find_rapidwright_jar()
    subprocess.run(
        ["javac", "-cp", str(rapidwright_jar), "-d", str(classes_dir), *sources],
        check=True,
        text=True,
        capture_output=True,
    )


def find_rapidwright_jar() -> Path:
    candidates: list[Path] = []
    site_packages = sysconfig.get_paths().get("purelib")
    if site_packages:
        candidates.extend(Path(site_packages).glob("rapidwright/rapidwright-*-standalone-*.jar"))
    candidates.extend(Path("C:/Users/emiel/AppData/Local/Programs/Python/Python313/Lib/site-packages").glob(
        "rapidwright/rapidwright-*-standalone-*.jar"
    ))
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    raise unittest.SkipTest("RapidWright standalone jar not available")


if __name__ == "__main__":
    unittest.main()
