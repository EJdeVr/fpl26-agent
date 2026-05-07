from __future__ import annotations

import shutil
import unittest
from pathlib import Path

from fpl26_agent.config import repo_root
from fpl26_agent.validation.checkpoint_lifecycle import (
    CandidateOutputSource,
    CheckpointLifecycle,
    CheckpointLifecycleError,
    EngineName,
    EngineRole,
    RecipeEngineContract,
    same_checkpoint_bytes,
)
from fpl26_agent.validation.checkpoint_manager import (
    CheckpointManager,
    checkpoint_edif_path,
    fingerprint_checkpoint,
)


WORK = repo_root() / "tests" / "unit" / "_tmp_checkpoint_lifecycle"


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


class FailingReloadRwWorker(RecordingRwWorker):
    def reload_from(self, dcp_path: str | Path):
        path = Path(dcp_path).resolve()
        self.reloaded.append(path)
        raise RuntimeError("rw reload failed")


class FailOnReloadNumberRwWorker(RecordingRwWorker):
    def __init__(self, *, fail_on: set[int]) -> None:
        super().__init__()
        self.fail_on = set(fail_on)

    def reload_from(self, dcp_path: str | Path):
        if len(self.reloaded) + 1 in self.fail_on:
            path = Path(dcp_path).resolve()
            self.reloaded.append(path)
            raise RuntimeError("rw reload failed")
        return super().reload_from(dcp_path)


class MismatchOnReloadNumberRwWorker(RecordingRwWorker):
    def __init__(self, *, mismatch_on: set[int]) -> None:
        super().__init__()
        self.mismatch_on = set(mismatch_on)

    def reload_from(self, dcp_path: str | Path):
        response = super().reload_from(dcp_path)
        if len(self.reloaded) in self.mismatch_on:
            response.result["byte_count"] += 1
        return response


class CheckpointLifecycleTests(unittest.TestCase):
    def setUp(self) -> None:
        shutil.rmtree(WORK, ignore_errors=True)
        WORK.mkdir(parents=True)
        self.input_dcp = WORK / "input.dcp"
        self.official = WORK / "official_output.dcp"
        self.scratch_root = WORK / "scratch"
        self.input_dcp.write_text("input", encoding="utf-8")
        self.manager = CheckpointManager(
            input_dcp=self.input_dcp,
            official_output=self.official,
            scratch_root=self.scratch_root,
        )
        self.manager.initialize_official()

    def tearDown(self) -> None:
        shutil.rmtree(WORK, ignore_errors=True)

    def test_initial_working_best_loads_vivado_and_rw_from_working_copy(self) -> None:
        lifecycle = CheckpointLifecycle(checkpoint_manager=self.manager)
        session = RecordingSession()
        rw_worker = RecordingRwWorker()

        loaded = lifecycle.load_initial_working_best(
            vivado_session=session,
            rw_worker=rw_worker,
        )

        working = lifecycle.working_best_path(0)
        self.assertEqual(loaded.generation_id, 0)
        self.assertEqual(session.opened, [working])
        self.assertEqual(rw_worker.reloaded, [working])
        self.assertEqual(loaded.durable_best.path, self.official.resolve())
        self.assertEqual(loaded.vivado_checkpoint.path, working)
        self.assertNotEqual(loaded.durable_best, loaded.vivado_checkpoint)
        self.assertTrue(same_checkpoint_bytes(loaded.durable_best, loaded.vivado_checkpoint))
        self.assertEqual(lifecycle.vivado.role, EngineRole.CLEAN_BEST)
        self.assertEqual(lifecycle.rapidwright.role, EngineRole.CLEAN_BEST)
        self.assertTrue(
            lifecycle.snapshot().ready_for_action(
                RecipeEngineContract(reads_vivado_best=True, reads_rapidwright_best=True)
            )
        )

    def test_initial_load_without_rw_worker_leaves_rw_unknown(self) -> None:
        lifecycle = CheckpointLifecycle(checkpoint_manager=self.manager)
        session = RecordingSession()

        loaded = lifecycle.load_initial_working_best(vivado_session=session)

        self.assertIsNone(loaded.rapidwright_checkpoint)
        self.assertEqual(lifecycle.vivado.role, EngineRole.CLEAN_BEST)
        self.assertEqual(lifecycle.rapidwright.role, EngineRole.UNKNOWN)
        self.assertTrue(
            lifecycle.snapshot().ready_for_action(
                RecipeEngineContract(reads_vivado_best=True)
            )
        )
        self.assertFalse(
            lifecycle.snapshot().ready_for_action(
                RecipeEngineContract(reads_rapidwright_best=True)
            )
        )

    def test_vivado_only_candidate_rejection_reloads_only_vivado_working_best(self) -> None:
        lifecycle = CheckpointLifecycle(checkpoint_manager=self.manager)
        session = RecordingSession()
        rw_worker = RecordingRwWorker()
        lifecycle.load_initial_working_best(vivado_session=session, rw_worker=rw_worker)

        lifecycle.mark_vivado_dirty(candidate_id="candidate-1", reason="physopt")
        self.assertEqual(lifecycle.vivado.role, EngineRole.DIRTY_CANDIDATE)
        with self.assertRaises(CheckpointLifecycleError):
            lifecycle.assert_ready_for_action(
                RecipeEngineContract(reads_vivado_best=True, reads_rapidwright_best=True)
            )

        candidate = self.manager.scratch_path(1)
        candidate.parent.mkdir(parents=True, exist_ok=True)
        candidate.write_text("candidate", encoding="utf-8")
        lifecycle.record_saved_candidate(
            candidate_id="candidate-1",
            candidate_path=candidate,
            source_engine=EngineName.VIVADO,
            output_source=CandidateOutputSource.VIVADO_CURRENT,
        )

        self.assertEqual(lifecycle.vivado.role, EngineRole.SAVED_CANDIDATE)
        self.assertTrue(lifecycle.current_vivado_candidate_valid(candidate_id="candidate-1"))
        stale = lifecycle.mark_candidate_rejected(candidate_id="candidate-1")
        self.assertEqual(stale, (EngineName.VIVADO,))
        restore = lifecycle.restore_after_rejection(
            vivado_session=session,
            rw_worker=rw_worker,
        )

        working = lifecycle.working_best_path(0)
        self.assertEqual(restore.reloaded_engines, (EngineName.VIVADO,))
        self.assertEqual(session.opened, [working, working])
        self.assertEqual(rw_worker.reloaded, [working])
        self.assertEqual(lifecycle.vivado.role, EngineRole.CLEAN_BEST)
        self.assertEqual(lifecycle.rapidwright.role, EngineRole.CLEAN_BEST)
        self.assertIsNone(lifecycle.current_candidate)

    def test_promoted_vivado_candidate_marks_vivado_clean_and_reloads_rw_once(self) -> None:
        lifecycle = CheckpointLifecycle(checkpoint_manager=self.manager)
        session = RecordingSession()
        rw_worker = RecordingRwWorker()
        lifecycle.load_initial_working_best(vivado_session=session, rw_worker=rw_worker)
        lifecycle.mark_vivado_dirty(candidate_id="candidate-2", reason="physopt")
        candidate = self.manager.scratch_path(2)
        candidate.parent.mkdir(parents=True, exist_ok=True)
        candidate.write_text("candidate", encoding="utf-8")
        checkpoint_edif_path(candidate).write_text("candidate-edif", encoding="utf-8")
        handle = lifecycle.record_saved_candidate(
            candidate_id="candidate-2",
            candidate_path=candidate,
            source_engine=EngineName.VIVADO,
            output_source=CandidateOutputSource.VIVADO_CURRENT,
        )

        promoted = lifecycle.promote_saved_candidate(
            candidate_id="candidate-2",
            rw_worker=rw_worker,
        )

        self.assertEqual(promoted.previous_generation_id, 0)
        self.assertEqual(promoted.generation_id, 1)
        self.assertEqual(promoted.candidate, handle)
        self.assertEqual(self.official.read_text(encoding="utf-8"), "candidate")
        self.assertEqual(promoted.reloaded_engines, (EngineName.RAPIDWRIGHT,))
        self.assertEqual(session.opened, [lifecycle.working_best_path(0)])
        self.assertEqual(rw_worker.reloaded[-1], self.official.resolve())
        self.assertEqual(
            checkpoint_edif_path(self.official).read_text(encoding="utf-8"),
            "candidate-edif",
        )
        self.assertEqual(lifecycle.vivado.role, EngineRole.CLEAN_BEST)
        self.assertEqual(lifecycle.vivado.checkpoint, handle.identity)
        self.assertTrue(lifecycle.current_vivado_clean_best_valid())
        self.assertEqual(lifecycle.feature_checkpoint_identity().path, self.official.resolve())

    def test_promoted_candidate_without_rw_reload_leaves_rw_stale(self) -> None:
        lifecycle = CheckpointLifecycle(checkpoint_manager=self.manager)
        session = RecordingSession()
        rw_worker = RecordingRwWorker()
        lifecycle.load_initial_working_best(vivado_session=session, rw_worker=rw_worker)
        lifecycle.mark_vivado_dirty(candidate_id="candidate-3", reason="physopt")
        candidate = self.manager.scratch_path(3)
        candidate.parent.mkdir(parents=True, exist_ok=True)
        candidate.write_text("candidate", encoding="utf-8")
        lifecycle.record_saved_candidate(
            candidate_id="candidate-3",
            candidate_path=candidate,
            source_engine=EngineName.VIVADO,
            output_source=CandidateOutputSource.VIVADO_CURRENT,
        )

        lifecycle.promote_saved_candidate(candidate_id="candidate-3")

        self.assertEqual(lifecycle.rapidwright.role, EngineRole.STALE)
        self.assertFalse(
            lifecycle.snapshot().ready_for_action(
                RecipeEngineContract(reads_vivado_best=True, reads_rapidwright_best=True)
            )
        )
        with self.assertRaises(CheckpointLifecycleError):
            lifecycle.feature_checkpoint_identity()

    def test_failed_promotion_reload_restores_official_and_lifecycle_candidate(self) -> None:
        lifecycle = CheckpointLifecycle(checkpoint_manager=self.manager)
        session = RecordingSession()
        rw_worker = FailOnReloadNumberRwWorker(fail_on={2})
        lifecycle.load_initial_working_best(vivado_session=session, rw_worker=rw_worker)
        lifecycle.mark_vivado_dirty(candidate_id="candidate-4", reason="physopt")
        candidate = self.manager.scratch_path(4)
        candidate.parent.mkdir(parents=True, exist_ok=True)
        candidate.write_text("candidate", encoding="utf-8")
        lifecycle.record_saved_candidate(
            candidate_id="candidate-4",
            candidate_path=candidate,
            source_engine=EngineName.VIVADO,
            output_source=CandidateOutputSource.VIVADO_CURRENT,
        )

        with self.assertRaisesRegex(CheckpointLifecycleError, "promotion failed"):
            lifecycle.promote_saved_candidate(
                candidate_id="candidate-4",
                rw_worker=rw_worker,
            )

        self.assertEqual(self.official.read_text(encoding="utf-8"), "input")
        self.assertEqual(lifecycle.generation_id, 0)
        self.assertEqual(lifecycle.rapidwright.role, EngineRole.STALE)
        self.assertTrue(lifecycle.current_vivado_candidate_valid(candidate_id="candidate-4"))
        lifecycle.mark_candidate_rejected(candidate_id="candidate-4")
        restore = lifecycle.restore_after_rejection(
            vivado_session=session,
            rw_worker=rw_worker,
        )
        self.assertEqual(session.opened, [lifecycle.working_best_path(0), lifecycle.working_best_path(0)])
        self.assertEqual(
            rw_worker.reloaded,
            [
                lifecycle.working_best_path(0),
                self.official.resolve(),
                lifecycle.working_best_path(0),
            ],
        )
        self.assertEqual(
            restore.reloaded_engines,
            (EngineName.VIVADO, EngineName.RAPIDWRIGHT),
        )

    def test_failed_promotion_rw_identity_mismatch_requires_rw_rejection_restore(self) -> None:
        lifecycle = CheckpointLifecycle(checkpoint_manager=self.manager)
        session = RecordingSession()
        rw_worker = MismatchOnReloadNumberRwWorker(mismatch_on={2})
        lifecycle.load_initial_working_best(vivado_session=session, rw_worker=rw_worker)
        lifecycle.mark_vivado_dirty(candidate_id="candidate-5", reason="physopt")
        candidate = self.manager.scratch_path(5)
        candidate.parent.mkdir(parents=True, exist_ok=True)
        candidate.write_text("candidate", encoding="utf-8")
        lifecycle.record_saved_candidate(
            candidate_id="candidate-5",
            candidate_path=candidate,
            source_engine=EngineName.VIVADO,
            output_source=CandidateOutputSource.VIVADO_CURRENT,
        )

        with self.assertRaisesRegex(CheckpointLifecycleError, "promotion failed"):
            lifecycle.promote_saved_candidate(
                candidate_id="candidate-5",
                rw_worker=rw_worker,
            )

        self.assertEqual(self.official.read_text(encoding="utf-8"), "input")
        self.assertEqual(lifecycle.rapidwright.role, EngineRole.STALE)
        lifecycle.mark_candidate_rejected(candidate_id="candidate-5")
        lifecycle.restore_after_rejection(vivado_session=session, rw_worker=rw_worker)
        self.assertEqual(
            rw_worker.reloaded,
            [
                lifecycle.working_best_path(0),
                self.official.resolve(),
                lifecycle.working_best_path(0),
            ],
        )

    def test_unknown_engine_state_blocks_action_selection(self) -> None:
        lifecycle = CheckpointLifecycle(checkpoint_manager=self.manager)
        session = RecordingSession()
        rw_worker = RecordingRwWorker()
        lifecycle.load_initial_working_best(vivado_session=session, rw_worker=rw_worker)

        lifecycle.mark_engine_unknown(EngineName.VIVADO, reason="tool_restart")

        self.assertFalse(
            lifecycle.snapshot().ready_for_action(
                RecipeEngineContract(reads_vivado_best=True)
            )
        )
        with self.assertRaises(CheckpointLifecycleError):
            lifecycle.assert_ready_for_action(
                RecipeEngineContract(reads_vivado_best=True)
            )

    def test_path_based_official_reload_reconciles_lifecycle_to_official(self) -> None:
        lifecycle = CheckpointLifecycle(checkpoint_manager=self.manager)
        session = RecordingSession()
        rw_worker = RecordingRwWorker()
        lifecycle.load_initial_working_best(vivado_session=session, rw_worker=rw_worker)
        lifecycle.mark_vivado_dirty(candidate_id="candidate-path", reason="fallback")

        record = lifecycle.record_path_based_official_reload(
            rw_worker_loaded=True,
            reason="unit_test_rollback",
        )

        official_identity = fingerprint_checkpoint(self.official)
        self.assertEqual(record.generation_id, 0)
        self.assertEqual(record.durable_best, official_identity)
        self.assertEqual(lifecycle.vivado.role, EngineRole.CLEAN_BEST)
        self.assertEqual(lifecycle.rapidwright.role, EngineRole.CLEAN_BEST)
        self.assertEqual(lifecycle.vivado.checkpoint, official_identity)
        self.assertEqual(lifecycle.rapidwright.checkpoint, official_identity)
        self.assertTrue(
            lifecycle.snapshot().ready_for_action(
                RecipeEngineContract(reads_vivado_best=True, reads_rapidwright_best=True)
            )
        )

    def test_path_based_official_reload_without_rw_leaves_rw_unknown(self) -> None:
        lifecycle = CheckpointLifecycle(checkpoint_manager=self.manager)
        session = RecordingSession()
        rw_worker = RecordingRwWorker()
        lifecycle.load_initial_working_best(vivado_session=session, rw_worker=rw_worker)

        lifecycle.record_path_based_official_reload(
            rw_worker_loaded=False,
            reason="unit_test_vivado_only",
        )

        self.assertEqual(lifecycle.vivado.role, EngineRole.CLEAN_BEST)
        self.assertEqual(lifecycle.rapidwright.role, EngineRole.UNKNOWN)
        self.assertTrue(
            lifecycle.snapshot().ready_for_action(
                RecipeEngineContract(reads_vivado_best=True)
            )
        )
        self.assertFalse(
            lifecycle.snapshot().ready_for_action(
                RecipeEngineContract(reads_rapidwright_best=True)
            )
        )

    def test_requires_clean_reload_contract_fails_closed(self) -> None:
        lifecycle = CheckpointLifecycle(checkpoint_manager=self.manager)
        session = RecordingSession()
        rw_worker = RecordingRwWorker()
        lifecycle.load_initial_working_best(vivado_session=session, rw_worker=rw_worker)
        contract = RecipeEngineContract(
            reads_vivado_best=True,
            requires_clean_reload_before_execution=True,
        )

        self.assertFalse(lifecycle.snapshot().ready_for_action(contract))
        with self.assertRaisesRegex(
            CheckpointLifecycleError,
            "requires_clean_reload_before_execution",
        ):
            lifecycle.assert_ready_for_action(contract)

    def test_rapidwright_current_candidate_helper_is_unsupported(self) -> None:
        with self.assertRaisesRegex(CheckpointLifecycleError, "RapidWright-current"):
            RecipeEngineContract.rapidwright_current_candidate()

    def test_mark_rapidwright_dirty_is_unsupported_and_preserves_clean_state(self) -> None:
        lifecycle = CheckpointLifecycle(checkpoint_manager=self.manager)
        session = RecordingSession()
        rw_worker = RecordingRwWorker()
        lifecycle.load_initial_working_best(vivado_session=session, rw_worker=rw_worker)

        with self.assertRaisesRegex(CheckpointLifecycleError, "RapidWright dirty"):
            lifecycle.mark_rapidwright_dirty(candidate_id="candidate-rw", reason="future")

        self.assertEqual(lifecycle.vivado.role, EngineRole.CLEAN_BEST)
        self.assertEqual(lifecycle.rapidwright.role, EngineRole.CLEAN_BEST)
        self.assertIsNone(lifecycle.current_candidate)
        self.assertTrue(lifecycle.current_vivado_clean_best_valid())

    def test_rapidwright_saved_candidate_is_unsupported(self) -> None:
        lifecycle = CheckpointLifecycle(checkpoint_manager=self.manager)
        session = RecordingSession()
        rw_worker = RecordingRwWorker()
        lifecycle.load_initial_working_best(vivado_session=session, rw_worker=rw_worker)
        candidate = self.manager.scratch_path(30)
        candidate.parent.mkdir(parents=True, exist_ok=True)
        candidate.write_text("candidate", encoding="utf-8")

        with self.assertRaisesRegex(CheckpointLifecycleError, "RapidWright-current"):
            lifecycle.record_saved_candidate(
                candidate_id="candidate-rw",
                candidate_path=candidate,
                source_engine=EngineName.RAPIDWRIGHT,
                output_source=CandidateOutputSource.RAPIDWRIGHT_CURRENT,
            )

        self.assertEqual(lifecycle.vivado.role, EngineRole.CLEAN_BEST)
        self.assertEqual(lifecycle.rapidwright.role, EngineRole.CLEAN_BEST)
        self.assertIsNone(lifecycle.current_candidate)

    def test_external_saved_candidate_from_vivado_is_unsupported(self) -> None:
        lifecycle = CheckpointLifecycle(checkpoint_manager=self.manager)
        session = RecordingSession()
        rw_worker = RecordingRwWorker()
        lifecycle.load_initial_working_best(vivado_session=session, rw_worker=rw_worker)
        lifecycle.mark_vivado_dirty(candidate_id="candidate-external", reason="future")
        candidate = self.manager.scratch_path(31)
        candidate.parent.mkdir(parents=True, exist_ok=True)
        candidate.write_text("candidate", encoding="utf-8")

        with self.assertRaisesRegex(CheckpointLifecycleError, "current Vivado design"):
            lifecycle.record_saved_candidate(
                candidate_id="candidate-external",
                candidate_path=candidate,
                source_engine=EngineName.VIVADO,
                output_source=CandidateOutputSource.EXTERNAL_DCP,
            )

        self.assertIsNone(lifecycle.current_candidate)
        self.assertFalse(
            lifecycle.current_vivado_candidate_valid(candidate_id="candidate-external")
        )
        self.assertEqual(lifecycle.vivado.role, EngineRole.DIRTY_CANDIDATE)


if __name__ == "__main__":
    unittest.main()
