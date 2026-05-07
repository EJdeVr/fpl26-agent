from __future__ import annotations

import shutil
import unittest
from pathlib import Path

from fpl26_agent.config import repo_root
from fpl26_agent.validation.checkpoint_manager import (
    CheckpointManager,
    PromotionReloadError,
    checkpoint_edif_path,
    fingerprint_checkpoint,
)


WORK = repo_root() / "tests" / "unit" / "_tmp_checkpoint_manager"


class RecordingSession:
    def __init__(self) -> None:
        self.opened: list[Path] = []

    def open_checkpoint(self, dcp_path: str | Path) -> None:
        self.opened.append(Path(dcp_path).resolve())


class RecordingRwWorker:
    def __init__(self) -> None:
        self.reloaded: list[Path] = []

    def reload_from(self, dcp_path: str | Path):
        path = Path(dcp_path).resolve()
        self.reloaded.append(path)
        identity = fingerprint_checkpoint(path)
        return type(
            "Response",
            (),
            {
                "result": {
                    "current_path": str(identity.path),
                    "byte_count": identity.byte_count,
                    "sha256": identity.sha256,
                }
            },
        )()


class FailingRwWorker:
    def __init__(self) -> None:
        self.reloaded: list[Path] = []

    def reload_from(self, dcp_path: str | Path):
        self.reloaded.append(Path(dcp_path).resolve())
        raise RuntimeError("reload failed")


class FailThenRecoverRwWorker(FailingRwWorker):
    def reload_from(self, dcp_path: str | Path):
        if not self.reloaded:
            return super().reload_from(dcp_path)
        path = Path(dcp_path).resolve()
        self.reloaded.append(path)
        identity = fingerprint_checkpoint(path)
        return type(
            "Response",
            (),
            {
                "result": {
                    "current_path": str(identity.path),
                    "byte_count": identity.byte_count,
                    "sha256": identity.sha256,
                }
            },
        )()


class CheckpointManagerTests(unittest.TestCase):
    def setUp(self) -> None:
        WORK.mkdir(exist_ok=True)
        for path in WORK.glob("*"):
            if path.name != ".gitkeep":
                if path.is_dir():
                    shutil.rmtree(path)
                else:
                    path.chmod(0o666)
                    path.unlink()
        self.input_dcp = WORK / "input.dcp"
        self.official = WORK / "official_output.dcp"
        self.scratch_root = WORK / "scratch"
        self.input_dcp.write_text("input", encoding="utf-8")

    def test_initialize_official_copies_input_without_mutating_input(self) -> None:
        checkpoint_edif_path(self.input_dcp).write_text("input-edif", encoding="utf-8")
        manager = CheckpointManager(
            input_dcp=self.input_dcp,
            official_output=self.official,
            scratch_root=self.scratch_root,
        )

        provenance = manager.initialize_official()

        self.assertEqual(provenance.action, "initialize")
        self.assertEqual(provenance.identity, fingerprint_checkpoint(self.official))
        self.assertEqual(self.input_dcp.read_text(encoding="utf-8"), "input")
        self.assertEqual(self.official.read_text(encoding="utf-8"), "input")
        self.assertEqual(
            checkpoint_edif_path(self.official).read_text(encoding="utf-8"),
            "input-edif",
        )

    def test_initialize_official_overwrites_readonly_output(self) -> None:
        manager = CheckpointManager(
            input_dcp=self.input_dcp,
            official_output=self.official,
            scratch_root=self.scratch_root,
        )
        self.official.write_text("stale", encoding="utf-8")
        self.official.chmod(0o444)

        manager.initialize_official()

        self.assertEqual(self.official.read_text(encoding="utf-8"), "input")
        self.official.write_text("still writable", encoding="utf-8")

    def test_initialize_official_removes_stale_output_edif_without_input_edif(self) -> None:
        checkpoint_edif_path(self.official).write_text("stale-edif", encoding="utf-8")
        manager = CheckpointManager(
            input_dcp=self.input_dcp,
            official_output=self.official,
            scratch_root=self.scratch_root,
        )

        manager.initialize_official()

        self.assertFalse(checkpoint_edif_path(self.official).exists())

    def test_scratch_path_generation_and_clone(self) -> None:
        checkpoint_edif_path(self.input_dcp).write_text("input-edif", encoding="utf-8")
        manager = CheckpointManager(
            input_dcp=self.input_dcp,
            official_output=self.official,
            scratch_root=self.scratch_root,
            scratch_prefix="scratch_",
        )
        manager.initialize_official()

        scratch = manager.create_scratch(3)

        self.assertEqual(scratch.path, (self.scratch_root / "scratch_3.dcp").resolve())
        self.assertEqual(scratch.path.read_text(encoding="utf-8"), "input")
        self.assertEqual(
            checkpoint_edif_path(scratch.path).read_text(encoding="utf-8"),
            "input-edif",
        )

    def test_promote_overwrites_official_and_reloads_session(self) -> None:
        manager = CheckpointManager(
            input_dcp=self.input_dcp,
            official_output=self.official,
            scratch_root=self.scratch_root,
        )
        manager.initialize_official()
        scratch = manager.create_scratch(0)
        scratch.path.write_text("candidate", encoding="utf-8")
        checkpoint_edif_path(scratch.path).write_text("candidate-edif", encoding="utf-8")
        session = RecordingSession()

        provenance = manager.promote(scratch.path, session)

        self.assertEqual(provenance.action, "promote")
        self.assertEqual(self.official.read_text(encoding="utf-8"), "candidate")
        self.assertEqual(
            checkpoint_edif_path(self.official).read_text(encoding="utf-8"),
            "candidate-edif",
        )
        self.assertEqual(session.opened, [self.official.resolve()])

    def test_promote_reloads_vivado_and_rw_worker(self) -> None:
        manager = CheckpointManager(
            input_dcp=self.input_dcp,
            official_output=self.official,
            scratch_root=self.scratch_root,
        )
        manager.initialize_official()
        scratch = manager.create_scratch(0)
        scratch.path.write_text("candidate", encoding="utf-8")
        session = RecordingSession()
        rw_worker = RecordingRwWorker()

        provenance = manager.promote(scratch.path, session, rw_worker)

        self.assertEqual(provenance.action, "promote")
        self.assertEqual(session.opened, [self.official.resolve()])
        self.assertEqual(rw_worker.reloaded, [self.official.resolve()])

    def test_promote_restores_previous_official_when_reload_fails(self) -> None:
        manager = CheckpointManager(
            input_dcp=self.input_dcp,
            official_output=self.official,
            scratch_root=self.scratch_root,
        )
        manager.initialize_official()
        checkpoint_edif_path(self.official).write_text("input-edif", encoding="utf-8")
        scratch = manager.create_scratch(0)
        scratch.path.write_text("candidate", encoding="utf-8")
        checkpoint_edif_path(scratch.path).write_text("candidate-edif", encoding="utf-8")
        session = RecordingSession()
        rw_worker = FailingRwWorker()

        with self.assertRaisesRegex(PromotionReloadError, "restore reload also failed") as cm:
            manager.promote(scratch.path, session, rw_worker)

        self.assertEqual(self.official.read_text(encoding="utf-8"), "input")
        self.assertEqual(
            checkpoint_edif_path(self.official).read_text(encoding="utf-8"),
            "input-edif",
        )
        self.assertEqual(session.opened[-1], self.official.resolve())
        self.assertEqual(rw_worker.reloaded, [self.official.resolve(), self.official.resolve()])
        self.assertIsNotNone(cm.exception.restore_error)

    def test_promote_restores_disk_and_reports_initial_reload_failure(self) -> None:
        manager = CheckpointManager(
            input_dcp=self.input_dcp,
            official_output=self.official,
            scratch_root=self.scratch_root,
        )
        manager.initialize_official()
        scratch = manager.create_scratch(0)
        scratch.path.write_text("candidate", encoding="utf-8")
        session = RecordingSession()
        rw_worker = FailThenRecoverRwWorker()

        with self.assertRaisesRegex(PromotionReloadError, "restored") as cm:
            manager.promote(scratch.path, session, rw_worker)

        self.assertEqual(self.official.read_text(encoding="utf-8"), "input")
        self.assertEqual(session.opened[-1], self.official.resolve())
        self.assertIsNone(cm.exception.restore_error)

    def test_rollback_reloads_official_without_copying_scratch(self) -> None:
        manager = CheckpointManager(
            input_dcp=self.input_dcp,
            official_output=self.official,
            scratch_root=self.scratch_root,
        )
        manager.initialize_official()
        scratch = manager.create_scratch(0)
        scratch.path.write_text("rejected", encoding="utf-8")
        session = RecordingSession()

        provenance = manager.rollback(session)

        self.assertEqual(provenance.action, "rollback")
        self.assertEqual(self.official.read_text(encoding="utf-8"), "input")
        self.assertEqual(session.opened, [self.official.resolve()])

    def test_discard_scratch_deletes_rejected_checkpoint(self) -> None:
        manager = CheckpointManager(
            input_dcp=self.input_dcp,
            official_output=self.official,
            scratch_root=self.scratch_root,
        )
        manager.initialize_official()
        scratch = manager.create_scratch(0)
        checkpoint_edif_path(scratch.path).write_text("scratch-edif", encoding="utf-8")

        removed = manager.discard_scratch(scratch.path)

        self.assertEqual(removed, scratch.path)
        self.assertFalse(scratch.path.exists())
        self.assertFalse(checkpoint_edif_path(scratch.path).exists())

    def test_rollback_reloads_vivado_and_rw_worker_from_official(self) -> None:
        manager = CheckpointManager(
            input_dcp=self.input_dcp,
            official_output=self.official,
            scratch_root=self.scratch_root,
        )
        manager.initialize_official()
        scratch = manager.create_scratch(0)
        scratch.path.write_text("rejected", encoding="utf-8")
        session = RecordingSession()
        rw_worker = RecordingRwWorker()

        manager.rollback(session, rw_worker)

        self.assertEqual(self.official.read_text(encoding="utf-8"), "input")
        self.assertEqual(session.opened, [self.official.resolve()])
        self.assertEqual(rw_worker.reloaded, [self.official.resolve()])

    def test_reload_engines_rejects_rw_identity_mismatch(self) -> None:
        manager = CheckpointManager(
            input_dcp=self.input_dcp,
            official_output=self.official,
            scratch_root=self.scratch_root,
        )
        manager.initialize_official()
        session = RecordingSession()
        bad_worker = type(
            "BadWorker",
            (),
            {
                "reload_from": lambda self, path: type(
                    "Response",
                    (),
                    {
                        "result": {
                            "current_path": str(Path(path).resolve()),
                            "byte_count": 999,
                            "sha256": "bad",
                        }
                    },
                )()
            },
        )()

        with self.assertRaisesRegex(RuntimeError, "identity mismatch"):
            manager.reload_engines(session, bad_worker, action="rollback")

    def test_reload_engines_rejects_rw_path_mismatch_with_same_bytes(self) -> None:
        manager = CheckpointManager(
            input_dcp=self.input_dcp,
            official_output=self.official,
            scratch_root=self.scratch_root,
        )
        manager.initialize_official()
        session = RecordingSession()
        identity = fingerprint_checkpoint(self.official)
        wrong_path = WORK / "same_bytes_wrong_path.dcp"
        wrong_path.write_text(self.official.read_text(encoding="utf-8"), encoding="utf-8")
        bad_worker = type(
            "WrongPathWorker",
            (),
            {
                "reload_from": lambda self, path: type(
                    "Response",
                    (),
                    {
                        "result": {
                            "current_path": str(wrong_path.resolve()),
                            "byte_count": identity.byte_count,
                            "sha256": identity.sha256,
                        }
                    },
                )()
            },
        )()

        with self.assertRaisesRegex(RuntimeError, "identity mismatch"):
            manager.reload_engines(session, bad_worker, action="rollback")

    def test_reload_engines_rejects_malformed_rw_identity(self) -> None:
        manager = CheckpointManager(
            input_dcp=self.input_dcp,
            official_output=self.official,
            scratch_root=self.scratch_root,
        )
        manager.initialize_official()
        session = RecordingSession()
        malformed_worker = type(
            "MalformedWorker",
            (),
            {"reload_from": lambda self, path: type("Response", (), {"result": {"byte_count": 1}})()},
        )()

        with self.assertRaisesRegex(RuntimeError, "missing"):
            manager.reload_engines(session, malformed_worker, action="rollback")

    def test_input_and_official_paths_must_differ(self) -> None:
        manager = CheckpointManager(
            input_dcp=self.input_dcp,
            official_output=self.input_dcp,
            scratch_root=self.scratch_root,
        )

        with self.assertRaises(ValueError):
            manager.initialize_official()


if __name__ == "__main__":
    unittest.main()
