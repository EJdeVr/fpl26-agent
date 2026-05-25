from __future__ import annotations

import shutil
import unittest
from pathlib import Path

from fpl26_agent.config import repo_root
from fpl26_agent.runtime.tool_state import (
    ActionToolContract,
    DesignEngine,
    DesignLoadState,
    ToolStateTracker,
)
from fpl26_agent.validation.checkpoint_lifecycle import CheckpointLifecycleError
from fpl26_agent.validation.checkpoint_manager import (
    CheckpointManager,
    checkpoint_edif_path,
    fingerprint_checkpoint,
)


WORK = repo_root() / "tests" / "unit" / "_tmp_tool_state"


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


class ToolStateTrackerTests(unittest.TestCase):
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

    def test_initial_best_load_marks_both_engines_clean(self) -> None:
        tracker = ToolStateTracker(checkpoint_manager=self.manager)
        session = RecordingSession()
        rw_worker = RecordingRwWorker()

        loaded = tracker.load_initial_best(
            vivado_session=session,
            rw_worker=rw_worker,
        )
        snapshot = tracker.current_state_snapshot()

        self.assertEqual(loaded.generation_id, 0)
        self.assertEqual(snapshot.engines["vivado"]["state"], DesignLoadState.CLEAN_BEST.value)
        self.assertEqual(
            snapshot.engines["rapidwright"]["state"],
            DesignLoadState.CLEAN_BEST.value,
        )
        self.assertEqual(snapshot.reload_counts, {"vivado": 1, "rapidwright": 1})
        self.assertEqual(session.opened, [tracker.working_best_path(0)])
        self.assertEqual(rw_worker.reloaded, [tracker.working_best_path(0)])

    def test_action_start_and_saved_candidate_use_phase_free_contract(self) -> None:
        tracker = ToolStateTracker(checkpoint_manager=self.manager)
        session = RecordingSession()
        rw_worker = RecordingRwWorker()
        tracker.load_initial_best(vivado_session=session, rw_worker=rw_worker)
        contract = ActionToolContract.vivado_current_candidate()

        tracker.assert_ready_for_action(contract)
        tracker.mark_action_started(
            contract=contract,
            candidate_id="candidate-1",
            reason="physopt.runtime",
        )
        candidate_path = self.manager.scratch_path(1)
        candidate_path.parent.mkdir(parents=True, exist_ok=True)
        candidate_path.write_text("candidate", encoding="utf-8")
        handle = tracker.record_saved_candidate(
            candidate_id="candidate-1",
            candidate_path=candidate_path,
            contract=contract,
        )
        snapshot = tracker.current_state_snapshot()

        self.assertEqual(snapshot.engines["vivado"]["state"], DesignLoadState.SAVED_CANDIDATE.value)
        self.assertEqual(snapshot.current_candidate["candidate_id"], "candidate-1")
        self.assertEqual(handle.path, candidate_path.resolve())

    def test_promotion_reloads_only_rapidwright_for_vivado_candidate(self) -> None:
        tracker = ToolStateTracker(checkpoint_manager=self.manager)
        session = RecordingSession()
        rw_worker = RecordingRwWorker()
        tracker.load_initial_best(vivado_session=session, rw_worker=rw_worker)
        contract = ActionToolContract.vivado_current_candidate()
        tracker.mark_action_started(
            contract=contract,
            candidate_id="candidate-2",
            reason="physopt.runtime",
        )
        candidate_path = self.manager.scratch_path(2)
        candidate_path.parent.mkdir(parents=True, exist_ok=True)
        candidate_path.write_text("candidate", encoding="utf-8")
        checkpoint_edif_path(candidate_path).write_text("candidate-edif", encoding="utf-8")
        tracker.record_saved_candidate(
            candidate_id="candidate-2",
            candidate_path=candidate_path,
            contract=contract,
        )

        promoted = tracker.promote_saved_candidate(
            candidate_id="candidate-2",
            rw_worker=rw_worker,
        )
        snapshot = tracker.current_state_snapshot()

        self.assertEqual(promoted.reloaded_engines[0].value, DesignEngine.RAPIDWRIGHT.value)
        self.assertEqual(snapshot.engines["vivado"]["state"], DesignLoadState.CLEAN_BEST.value)
        self.assertEqual(
            snapshot.engines["rapidwright"]["state"],
            DesignLoadState.CLEAN_BEST.value,
        )
        self.assertEqual(snapshot.promote_count, 1)
        self.assertEqual(snapshot.reload_counts, {"vivado": 1, "rapidwright": 2})

    def test_rejection_restores_dirty_engines(self) -> None:
        tracker = ToolStateTracker(checkpoint_manager=self.manager)
        session = RecordingSession()
        rw_worker = RecordingRwWorker()
        tracker.load_initial_best(vivado_session=session, rw_worker=rw_worker)
        contract = ActionToolContract.rapidwright_damage_vivado_repair_candidate()
        tracker.mark_action_started(
            contract=contract,
            candidate_id="candidate-3",
            reason="rw_edit_repair",
        )

        stale = tracker.mark_candidate_rejected(candidate_id="candidate-3")
        restore = tracker.restore_after_rejection(
            vivado_session=session,
            rw_worker=rw_worker,
        )
        snapshot = tracker.current_state_snapshot()

        self.assertEqual(tuple(engine.value for engine in stale), ("vivado", "rapidwright"))
        self.assertEqual(
            tuple(engine.value for engine in restore.reloaded_engines),
            ("vivado", "rapidwright"),
        )
        self.assertEqual(snapshot.restore_count, 1)
        self.assertEqual(snapshot.engines["vivado"]["state"], DesignLoadState.CLEAN_BEST.value)
        self.assertEqual(
            snapshot.engines["rapidwright"]["state"],
            DesignLoadState.CLEAN_BEST.value,
        )

    def test_unsupported_rapidwright_current_candidate_contract_fails_closed(self) -> None:
        tracker = ToolStateTracker(checkpoint_manager=self.manager)
        session = RecordingSession()
        rw_worker = RecordingRwWorker()
        tracker.load_initial_best(vivado_session=session, rw_worker=rw_worker)
        contract = ActionToolContract(
            reads_rapidwright_clean_best=True,
            mutates_rapidwright=True,
            candidate_source="rapidwright",
        )

        with self.assertRaisesRegex(
            CheckpointLifecycleError,
            "not supported by this tool-state implementation",
        ):
            tracker.assert_ready_for_action(contract)


if __name__ == "__main__":
    unittest.main()
