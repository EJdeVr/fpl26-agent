from __future__ import annotations

import json
import shutil
import unittest
from dataclasses import replace
from pathlib import Path

from fpl26_agent.config import PathConfig, load_config, repo_root
from fpl26_agent.controller import (
    ITERATION_BOUND,
    NO_EXECUTABLE_ACTION,
    run_phase5_control_loop,
)
from fpl26_agent.history.candidate_store import CandidateStore
from fpl26_agent.metrics.contest_clock import ContestClockMetrics, ContestCriticalPath
from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.policy.action_catalog import ActionCatalogEntry, ImplementationStatus
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.types import ActionId, CandidateOutcome, EquivalenceMode
from fpl26_agent.validation.checkpoint_manager import fingerprint_checkpoint
from fpl26_agent.validation.promotion_gate import PromotionPersistenceError


WORK = repo_root() / "tests" / "integration" / "work" / "controller_phase5_physopt"


class Phase5PhysoptControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        shutil.rmtree(WORK, ignore_errors=True)
        WORK.mkdir(parents=True, exist_ok=True)
        self.input_dcp = WORK / "phase5_input.dcp"
        self.output_dcp = WORK / "official_output.dcp"
        self.input_dcp.write_text("input", encoding="utf-8")
        self.config = _loop_config()

    def tearDown(self) -> None:
        shutil.rmtree(WORK, ignore_errors=True)

    def test_physopt_runtime_rejects_no_gain_and_writes_provenance(self) -> None:
        session = Phase5FakeSession(
            contest_metrics=[
                _metrics(wns=-0.25, fmax=235.294118),
                _metrics(wns=-0.25, fmax=235.294118),
            ],
        )
        rw_worker = Phase5FakeRwWorker()

        result = run_phase5_control_loop(
            input_dcp=self.input_dcp,
            output_dcp=self.output_dcp,
            contest_clock="clk_fpl26contest",
            config=self.config,
            run_id="run-001",
            max_iterations=1,
            vivado_session_factory=lambda: session,
            rw_worker_factory=lambda: rw_worker,
        )

        self.assertEqual(result.stop_reason, ITERATION_BOUND)
        self.assertEqual(len(result.candidate_results), 1)
        candidate = result.candidate_results[0]
        self.assertEqual(candidate.action_id, "physopt.runtime")
        self.assertEqual(candidate.outcome, CandidateOutcome.REJECTED)
        self.assertEqual(candidate.rejection_reason, "no_contest_fmax_gain")
        self.assertEqual(candidate.action_params, {
            "physopt_mode": "scoped_routing_opt",
            "path_group": "clk_fpl26contest",
            "timeout_sec": 180,
        })
        self.assertEqual(
            session.physopt_runs,
            [("physopt.runtime", "scoped_routing_opt", "clk_fpl26contest", 180)],
        )
        self.assertEqual(self.output_dcp.read_text(encoding="utf-8"), "input")
        self.assertFalse((WORK / "scratch" / "scratch_1.dcp").exists())
        working = (WORK / "scratch" / "working_best_0.dcp").resolve()
        self.assertEqual(session.opened, [working, working])
        self.assertEqual(rw_worker.reloaded, [working])
        self.assertEqual(session.logical_edif_exports, [])
        self.assertEqual(len(session.current_logical_edif_exports), 1)
        self.assertEqual(session.current_logical_edif_contents, ["input"])
        self.assertLess(
            session.events.index("write_logical_edif_current:input"),
            session.events.index("physopt:physopt.runtime"),
        )

        provenance_files = list(result.run_artifact_dir.glob("*.recipe_provenance.json"))
        self.assertEqual(len(provenance_files), 1)
        self.assertEqual(result.recipe_provenance_artifact_paths, tuple(provenance_files))
        provenance = json.loads(provenance_files[0].read_text(encoding="utf-8"))
        self.assertEqual(provenance["action_id"], "physopt.runtime")
        self.assertEqual(provenance["mutation_status"], "MUTATED_SCRATCH")
        self.assertEqual(provenance["scope_data"]["timeout_sec"], 180)
        self.assertTrue(list(result.run_artifact_dir.glob("*.candidate.json")))

    def test_physopt_runtime_can_promote_through_existing_promotion_gate(self) -> None:
        session = Phase5FakeSession(
            contest_metrics=[
                _metrics(wns=-0.25, fmax=235.294118),
                _metrics(wns=-0.10, fmax=243.902439),
                _metrics(wns=-0.10, fmax=243.902439),
            ],
        )
        rw_worker = Phase5FakeRwWorker()

        result = run_phase5_control_loop(
            input_dcp=self.input_dcp,
            output_dcp=self.output_dcp,
            contest_clock="clk_fpl26contest",
            config=self.config,
            run_id="run-001",
            max_iterations=1,
            vivado_session_factory=lambda: session,
            rw_worker_factory=lambda: rw_worker,
        )

        candidate = result.candidate_results[0]
        self.assertEqual(candidate.outcome, CandidateOutcome.PROMOTED)
        self.assertTrue(candidate.promoted)
        self.assertEqual(result.current_best_metrics.fmax_mhz, 243.902439)
        self.assertEqual(self.output_dcp.read_text(encoding="utf-8"), "optimized:physopt.runtime")
        working = (WORK / "scratch" / "working_best_0.dcp").resolve()
        self.assertEqual(session.opened, [working])
        self.assertEqual(
            rw_worker.reloaded,
            [working, self.output_dcp.resolve()],
        )
        self.assertFalse((WORK / "scratch" / "scratch_1.dcp").exists())
        self.assertEqual(session.logical_edif_exports, [])
        self.assertEqual(len(session.current_logical_edif_exports), 2)
        self.assertEqual(session.current_logical_edif_contents[0], "input")
        self.assertLess(
            session.events.index("write_logical_edif_current:input"),
            session.events.index("physopt:physopt.runtime"),
        )
        self.assertTrue(list(result.equivalence_artifact_dir.glob("*.equivalence.json")))

    def test_promoted_candidate_persistence_failure_stops_after_promotion(self) -> None:
        session = Phase5FakeSession(
            contest_metrics=[
                _metrics(wns=-0.25, fmax=235.294118),
                _metrics(wns=-0.10, fmax=243.902439),
            ],
        )
        rw_worker = Phase5FakeRwWorker()

        with self.assertRaisesRegex(
            PromotionPersistenceError,
            "promoted but artifact persistence failed",
        ):
            run_phase5_control_loop(
                input_dcp=self.input_dcp,
                output_dcp=self.output_dcp,
                contest_clock="clk_fpl26contest",
                config=self.config,
                run_id="run-001",
                max_iterations=1,
                vivado_session_factory=lambda: session,
                rw_worker_factory=lambda: rw_worker,
                candidate_store_factory=FailingCandidateRecordStore,
            )

        self.assertEqual(self.output_dcp.read_text(encoding="utf-8"), "optimized:physopt.runtime")
        self.assertEqual(
            rw_worker.reloaded,
            [(WORK / "scratch" / "working_best_0.dcp").resolve(), self.output_dcp.resolve()],
        )
        self.assertFalse(list((WORK / "artifacts" / "runs").glob("**/*.candidate.json")))

    def test_failed_physopt_scope_does_not_block_different_physopt_preset(self) -> None:
        session = Phase5FakeSession(
            contest_metrics=[
                _metrics(wns=-0.25, fmax=235.294118),
                _metrics(wns=-0.25, fmax=235.294118),
                _metrics(wns=-0.25, fmax=235.294118),
            ],
        )

        result = run_phase5_control_loop(
            input_dcp=self.input_dcp,
            output_dcp=self.output_dcp,
            contest_clock="clk_fpl26contest",
            config=self.config,
            run_id="run-001",
            max_iterations=3,
            vivado_session_factory=lambda: session,
            rw_worker_factory=Phase5FakeRwWorker,
            action_catalog=(
                _physopt_entry(
                    action_id=ActionId.PHYSOPT_RUNTIME.value,
                    physopt_mode="scoped_routing_opt",
                    timeout_sec=180,
                    risk="low",
                ),
                _physopt_entry(
                    action_id=ActionId.PHYSOPT_EXPLORE.value,
                    physopt_mode="scoped_placement_routing_opt",
                    timeout_sec=420,
                    risk="medium",
                ),
            ),
        )

        self.assertEqual(result.stop_reason, NO_EXECUTABLE_ACTION)
        self.assertEqual(
            session.physopt_runs,
            [
                ("physopt.runtime", "scoped_routing_opt", "clk_fpl26contest", 180),
                ("physopt.explore", "scoped_placement_routing_opt", "clk_fpl26contest", 420),
            ],
        )
        self.assertEqual(len(result.candidate_results), 2)
        self.assertEqual(len(list(result.run_artifact_dir.glob("*.recipe_provenance.json"))), 2)

    def test_provenance_artifact_path_uses_append_only_suffix(self) -> None:
        session = Phase5FakeSession(
            contest_metrics=[
                _metrics(wns=-0.25, fmax=235.294118),
                _metrics(wns=-0.25, fmax=235.294118),
            ],
        )
        first_path = (
            WORK
            / "artifacts"
            / "runs"
            / "phase5_input"
            / "run-append"
            / "0001_0001_physopt-runtime.recipe_provenance.json"
        )
        first_path.parent.mkdir(parents=True, exist_ok=True)
        first_path.write_text("{}", encoding="utf-8")

        result = run_phase5_control_loop(
            input_dcp=self.input_dcp,
            output_dcp=self.output_dcp,
            contest_clock="clk_fpl26contest",
            config=self.config,
            run_id="run-append",
            max_iterations=1,
            vivado_session_factory=lambda: session,
            rw_worker_factory=Phase5FakeRwWorker,
        )

        expected = first_path.with_name(
            "0001_0001_physopt-runtime.recipe_provenance_0001.json"
        )
        self.assertEqual(result.recipe_provenance_artifact_paths, (expected,))
        self.assertTrue(expected.exists())

    def test_provenance_write_failure_restores_vivado_working_best_and_discards_scratch(self) -> None:
        session = Phase5FakeSession(
            contest_metrics=[
                _metrics(wns=-0.25, fmax=235.294118),
            ],
        )
        rw_worker = Phase5FakeRwWorker()

        with self.assertRaisesRegex(RuntimeError, "recipe provenance write failed"):
            run_phase5_control_loop(
                input_dcp=self.input_dcp,
                output_dcp=self.output_dcp,
                contest_clock="clk_fpl26contest",
                config=self.config,
                run_id="run-001",
                max_iterations=1,
                vivado_session_factory=lambda: session,
                rw_worker_factory=lambda: rw_worker,
                candidate_store_factory=FailingRecipeStore,
            )

        self.assertEqual(self.output_dcp.read_text(encoding="utf-8"), "input")
        self.assertFalse((WORK / "scratch" / "scratch_1.dcp").exists())
        working = (WORK / "scratch" / "working_best_0.dcp").resolve()
        self.assertEqual(session.opened, [working, working])
        self.assertEqual(rw_worker.reloaded, [working])

    def test_pre_gate_cleanup_does_not_reload_clean_rw_when_vivado_restore_succeeds(self) -> None:
        session = Phase5FakeSession(
            contest_metrics=[
                _metrics(wns=-0.25, fmax=235.294118),
            ],
        )
        rw_worker = Phase5FakeRwWorker(fail_reload_after=1)

        with self.assertRaisesRegex(RuntimeError, "recipe provenance write failed"):
            run_phase5_control_loop(
                input_dcp=self.input_dcp,
                output_dcp=self.output_dcp,
                contest_clock="clk_fpl26contest",
                config=self.config,
                run_id="run-001",
                max_iterations=1,
                vivado_session_factory=lambda: session,
                rw_worker_factory=lambda: rw_worker,
                candidate_store_factory=FailingRecipeStore,
            )

        self.assertEqual(self.output_dcp.read_text(encoding="utf-8"), "input")
        self.assertFalse((WORK / "scratch" / "scratch_1.dcp").exists())
        working = (WORK / "scratch" / "working_best_0.dcp").resolve()
        self.assertEqual(session.opened, [working, working])
        self.assertEqual(rw_worker.reload_attempts, 1)

    def test_reroute_hot_branch_rejects_no_gain_with_scope_provenance(self) -> None:
        session = Phase5FakeSession(
            contest_metrics=[
                _metrics(wns=-0.25, fmax=235.294118),
                _metrics(wns=-0.25, fmax=235.294118),
            ],
        )
        rw_worker = Phase5FakeRwWorker()

        result = run_phase5_control_loop(
            input_dcp=self.input_dcp,
            output_dcp=self.output_dcp,
            contest_clock="clk_fpl26contest",
            config=self.config,
            run_id="run-reroute",
            max_iterations=1,
            vivado_session_factory=lambda: session,
            rw_worker_factory=lambda: rw_worker,
            action_catalog=(_reroute_entry(max_branches=1),),
        )

        candidate = result.candidate_results[0]
        self.assertEqual(candidate.action_id, "reroute.hot_branch")
        self.assertEqual(candidate.outcome, CandidateOutcome.REJECTED)
        self.assertEqual(candidate.rejection_reason, "no_contest_fmax_gain")
        self.assertEqual(
            session.route_runs,
            [("targeted_nets_auto_delay", ("a_to_b",), (), 240)],
        )
        working = (WORK / "scratch" / "working_best_0.dcp").resolve()
        expected_identity = fingerprint_checkpoint(working).to_dict()
        self.assertEqual(
            rw_worker.reroute_requests[0]["source_checkpoint_identity"],
            expected_identity,
        )
        self.assertEqual(len(result.candidate_results), 1)
        provenance = json.loads(result.recipe_provenance_artifact_paths[0].read_text(encoding="utf-8"))
        self.assertEqual(provenance["scope_kind"], "selective_reroute")
        self.assertEqual(provenance["scope_data"]["timing_evidence_net_names"], ["a_to_b"])
        self.assertEqual(provenance["scope_data"]["timing_evidence_sink_pins"], ["b/D"])
        self.assertEqual(
            provenance["scope_data"]["rw_localization"]["repair_scope"]["net_names"],
            ["a_to_b"],
        )
        self.assertEqual(provenance["scope_data"]["source_path_indexes"], [1])
        self.assertEqual(self.output_dcp.read_text(encoding="utf-8"), "input")
        self.assertFalse((WORK / "scratch" / "scratch_1.dcp").exists())

    def test_reroute_hot_branch_can_promote_through_loaded_candidate_gate(self) -> None:
        session = Phase5FakeSession(
            contest_metrics=[
                _metrics(wns=-0.25, fmax=235.294118),
                _metrics(wns=-0.10, fmax=243.902439),
                _metrics(wns=-0.10, fmax=243.902439),
            ],
        )
        rw_worker = Phase5FakeRwWorker()

        result = run_phase5_control_loop(
            input_dcp=self.input_dcp,
            output_dcp=self.output_dcp,
            contest_clock="clk_fpl26contest",
            config=self.config,
            run_id="run-reroute-promote",
            max_iterations=1,
            vivado_session_factory=lambda: session,
            rw_worker_factory=lambda: rw_worker,
            action_catalog=(_reroute_entry(max_branches=1),),
        )

        candidate = result.candidate_results[0]
        self.assertEqual(candidate.outcome, CandidateOutcome.PROMOTED)
        self.assertEqual(
            self.output_dcp.read_text(encoding="utf-8"),
            "rerouted:targeted_nets_auto_delay:a_to_b",
        )
        working = (WORK / "scratch" / "working_best_0.dcp").resolve()
        scratch = (WORK / "scratch" / "scratch_1.dcp").resolve()
        self.assertEqual(session.opened, [working, scratch])
        self.assertEqual(rw_worker.reloaded, [working, self.output_dcp.resolve()])
        self.assertFalse(scratch.exists())

    def test_reroute_fast_gate_failure_rejects_and_restores(self) -> None:
        session = Phase5FakeSession(
            contest_metrics=[
                _metrics(wns=-0.25, fmax=235.294118),
            ],
            fast_gates=[
                _fast_gate(),
                _fast_gate(route_ok=False),
            ],
        )

        result = run_phase5_control_loop(
            input_dcp=self.input_dcp,
            output_dcp=self.output_dcp,
            contest_clock="clk_fpl26contest",
            config=self.config,
            run_id="run-reroute-fast-fail",
            max_iterations=1,
            vivado_session_factory=lambda: session,
            rw_worker_factory=Phase5FakeRwWorker,
            action_catalog=(_reroute_entry(max_branches=1),),
        )

        candidate = result.candidate_results[0]
        self.assertEqual(candidate.outcome, CandidateOutcome.REJECTED)
        self.assertEqual(candidate.rejection_reason, "route_not_clean")
        working = (WORK / "scratch" / "working_best_0.dcp").resolve()
        scratch = (WORK / "scratch" / "scratch_1.dcp").resolve()
        self.assertEqual(session.opened, [working, scratch, working])
        self.assertEqual(self.output_dcp.read_text(encoding="utf-8"), "input")

    def test_reroute_equivalence_failure_rejects_and_restores(self) -> None:
        session = Phase5FakeSession(
            contest_metrics=[
                _metrics(wns=-0.25, fmax=235.294118),
                _metrics(wns=-0.10, fmax=243.902439),
            ],
            logical_changes_after_route=True,
        )

        result = run_phase5_control_loop(
            input_dcp=self.input_dcp,
            output_dcp=self.output_dcp,
            contest_clock="clk_fpl26contest",
            config=self.config,
            run_id="run-reroute-equiv-fail",
            max_iterations=1,
            vivado_session_factory=lambda: session,
            rw_worker_factory=Phase5FakeRwWorker,
            action_catalog=(_reroute_entry(max_branches=1),),
        )

        candidate = result.candidate_results[0]
        self.assertEqual(candidate.outcome, CandidateOutcome.REJECTED)
        self.assertEqual(candidate.rejection_reason, "equivalence_failed")
        self.assertEqual(self.output_dcp.read_text(encoding="utf-8"), "input")

    def test_failed_reroute_scope_does_not_block_different_scope_same_action_id(self) -> None:
        session = Phase5FakeSession(
            contest_metrics=[
                _metrics(wns=-0.25, fmax=235.294118),
                _metrics(wns=-0.25, fmax=235.294118),
                _metrics(wns=-0.25, fmax=235.294118),
            ],
        )

        result = run_phase5_control_loop(
            input_dcp=self.input_dcp,
            output_dcp=self.output_dcp,
            contest_clock="clk_fpl26contest",
            config=self.config,
            run_id="run-reroute-scope-key",
            max_iterations=3,
            vivado_session_factory=lambda: session,
            rw_worker_factory=Phase5FakeRwWorker,
            action_catalog=(
                _reroute_entry(max_branches=1),
                _reroute_entry(max_branches=2),
            ),
        )

        self.assertEqual(result.stop_reason, NO_EXECUTABLE_ACTION)
        self.assertEqual(
            session.route_runs,
            [
                ("targeted_nets_auto_delay", ("a_to_b",), (), 240),
                ("targeted_nets_auto_delay", ("a_to_b", "b_to_c"), (), 240),
            ],
        )
        self.assertEqual(len(result.candidate_results), 2)


class Phase5FakeSession:
    def __init__(
        self,
        *,
        contest_metrics: list[ContestClockMetrics],
        fast_gates: list[FastGateResult] | None = None,
        logical_changes_after_route: bool = False,
    ) -> None:
        self.contest_metrics = list(contest_metrics)
        self.fast_gates = list(fast_gates or [])
        self.logical_changes_after_route = logical_changes_after_route
        self.opened: list[Path] = []
        self.physopt_runs: list[tuple[str, str | None, str | None, int]] = []
        self.route_runs: list[tuple[str, tuple[str, ...], tuple[str, ...], int]] = []
        self.logical_edif_exports: list[tuple[Path, Path]] = []
        self.current_logical_edif_exports: list[Path] = []
        self.current_logical_edif_contents: list[str] = []
        self.events: list[str] = []
        self.current_checkpoint: Path | None = None
        self.current_content = ""

    def __enter__(self) -> Phase5FakeSession:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def open_checkpoint(self, dcp_path: str | Path) -> None:
        path = Path(dcp_path).resolve()
        self.opened.append(path)
        self.events.append(f"open:{path.name}")
        self.current_checkpoint = path
        self.current_content = path.read_text(encoding="utf-8")

    def query_contest_clock(self, clock_name: str) -> ContestClockMetrics:
        return self.contest_metrics.pop(0)

    def query_contest_critical_paths(self, clock_name: str, max_paths: int):
        return contest_paths(clock_name)

    def run_fast_gate(self) -> FastGateResult:
        if self.fast_gates:
            return self.fast_gates.pop(0)
        return _fast_gate()

    def run_physopt_preset(
        self,
        *,
        preset_name: str,
        physopt_mode: str | None = None,
        path_group: str | None = None,
        timeout_sec: int,
    ) -> object:
        self.physopt_runs.append((preset_name, physopt_mode, path_group, timeout_sec))
        self.events.append(f"physopt:{preset_name}")
        self.current_preset = preset_name
        self.current_content = f"optimized:{preset_name}"
        return object()

    def run_route_repair(
        self,
        *,
        net_names,
        pin_names=(),
        repair_mode: str,
        timeout_sec: int,
    ) -> object:
        nets = tuple(net_names)
        pins = tuple(pin_names)
        self.route_runs.append((repair_mode, nets, pins, timeout_sec))
        self.events.append(f"route_repair:{repair_mode}")
        selected = ",".join(nets or pins)
        self.current_content = f"rerouted:{repair_mode}:{selected}"
        return object()

    def save_checkpoint(self, dcp_path: str | Path) -> object:
        path = Path(dcp_path).resolve()
        self.events.append(f"save:{path.name}")
        path.write_text(self.current_content, encoding="utf-8")
        self.current_checkpoint = path
        return object()

    def write_logical_edif(self, checkpoint_path: str | Path, edif_path: str | Path) -> object:
        checkpoint = Path(checkpoint_path).resolve()
        edif = Path(edif_path)
        self.logical_edif_exports.append((checkpoint, edif))
        edif.parent.mkdir(parents=True, exist_ok=True)
        edif.write_text("(edif same_logical_netlist)\n", encoding="utf-8")
        return object()

    def write_logical_edif_current(self, edif_path: str | Path) -> object:
        edif = Path(edif_path)
        self.current_logical_edif_exports.append(edif)
        self.current_logical_edif_contents.append(self.current_content)
        self.events.append(f"write_logical_edif_current:{self.current_content}")
        edif.parent.mkdir(parents=True, exist_ok=True)
        logical = (
            "changed_logical_netlist"
            if self.logical_changes_after_route and self.current_content.startswith("rerouted:")
            else "same_logical_netlist"
        )
        edif.write_text(f"(edif {logical})\n", encoding="utf-8")
        return object()


class Phase5FakeRwWorker:
    def __init__(self, *, fail_reload_after: int | None = None) -> None:
        self.reloaded: list[Path] = []
        self.reload_attempts = 0
        self.fail_reload_after = fail_reload_after
        self.reroute_requests: list[dict] = []

    def __enter__(self) -> Phase5FakeRwWorker:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def reload_from(self, dcp_path: str | Path):
        path = Path(dcp_path).resolve()
        self.reload_attempts += 1
        if (
            self.fail_reload_after is not None
            and self.reload_attempts > self.fail_reload_after
        ):
            raise RuntimeError("rw rollback reload failed")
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

    def get_feature_snapshot(self, checkpoint, feature_extraction, contest_critical_paths):
        return type("Response", (), {"result": worker_feature_fixture()})()

    def localize_and_unroute_selective_reroute(self, **kwargs):
        self.reroute_requests.append(kwargs)
        candidate = Path(kwargs["candidate_dcp_path"]).resolve()
        candidate.parent.mkdir(parents=True, exist_ok=True)
        candidate.write_text("rw_damaged_candidate", encoding="utf-8")
        evidence = list(kwargs["branch_evidence"])
        pin_names = [item["sink_pin"] for item in evidence]
        net_names = [item["net_name"] for item in evidence]
        identity = fingerprint_checkpoint(candidate)
        return type(
            "Response",
            (),
            {
                "result": {
                    "status": "ok",
                    "candidate_dcp_path": str(candidate),
                    "resolved_scope": {
                        "net_names": net_names,
                        "sink_pins": pin_names,
                        "branch_count": len(evidence),
                    },
                    "disturbed_route": {
                        "pip_count": len(evidence) * 3,
                        "branch_count": len(evidence),
                    },
                    "repair_scope": {
                        "mode": "targeted_nets_delay",
                        "net_names": net_names,
                        "pin_names": [],
                    },
                    "selected_branch_evidence": evidence,
                    "source_checkpoint_identity": kwargs.get("source_checkpoint_identity") or {},
                    "candidate_checkpoint_identity": identity.to_dict(),
                }
            },
        )()


class FailingRecipeStore(CandidateStore):
    def write_recipe_provenance(self, provenance):
        raise RuntimeError("recipe provenance write failed")


class FailingCandidateRecordStore(CandidateStore):
    def write_candidate(self, result):
        raise RuntimeError("candidate persistence failed")


def worker_feature_fixture():
    return {
        "schema_version": 1,
        "checkpoint_path": "fixture.dcp",
        "checkpoint_byte_count": 1,
        "checkpoint_sha256": "a" * 64,
        "lut_count": 10,
        "ff_count": 20,
        "dsp_count": 1,
        "bram_count": 2,
        "uram_count": 0,
        "cell_count": 33,
        "net_count": 44,
        "site_inst_count": 5,
        "clock_net_count": 1,
        "max_net_fanout": 7,
        "mean_net_fanout": 1.25,
        "critical_path_count": 1,
        "critical_path_source": "vivado_contest_paths",
        "net_delay_fraction_top20_mean": 0.95,
        "logic_delay_fraction_top20_mean": 0.05,
        "shared_net_count_top20": 3,
        "shared_cell_count_top20": 1,
        "max_shared_net_path_count": 2,
        "max_shared_cell_path_count": 1,
        "max_detour_ratio": 3.0,
        "mean_detour_ratio_top10": 2.8,
        "path_spread_tiles_mean": 10.0,
        "path_spread_tiles_max": 20.0,
        "critical_region_clb_site_headroom": 0.45,
        "fanout_hot_net_count": 1,
        "max_hot_net_fanout": 128,
        "fanout_cluster_score": 0.7,
        "fanout_cluster_score_max": 0.9,
        "congestion_score": 0.2,
        "clock_region_span_mean": 1.0,
        "hard_block_crossing_score": 0.0,
        "block_endpoint_mix": {"clb": 1.0},
        "route_fragility_score": 0.3,
    }


def contest_paths(clock_name: str):
    return (
        ContestCriticalPath(
            path_index=1,
            slack_ns=-0.1,
            requirement_ns=4.0,
            datapath_delay_ns=4.1,
            net_delay_ns=2.6,
            logic_delay_ns=1.5,
            logic_levels=3,
            group=clock_name,
            startpoint_pin="a/C",
            endpoint_pin="c/D",
            pins=("a/Q", "b/D", "b/Q", "c/D"),
            cells=("a", "b", "c"),
            nets=("a_to_b", "b_to_c"),
            net_source_pins=("a/Q", "b/Q"),
            net_sink_pins=("b/D", "c/D"),
        ),
    )


def _reroute_entry(max_branches: int) -> ActionCatalogEntry:
    return ActionCatalogEntry(
        action_id=ActionId.REROUTE_HOT_BRANCH.value,
        params={
            "max_branches": max_branches,
            "damage_mode": "branch_subtree",
            "repair_mode": "auto",
        },
        estimated_runtime_sec=240,
        estimated_risk="medium",
        required_equivalence_mode=EquivalenceMode.EXACT_LOGICAL_HASH,
        implementation_phase=5,
        implementation_status=ImplementationStatus.IMPLEMENTED,
        preset_ref=ActionId.REROUTE_HOT_BRANCH.value,
    )


def _physopt_entry(
    *,
    action_id: str,
    physopt_mode: str,
    timeout_sec: int,
    risk: str,
) -> ActionCatalogEntry:
    return ActionCatalogEntry(
        action_id=action_id,
        params={"physopt_mode": physopt_mode},
        estimated_runtime_sec=timeout_sec,
        estimated_risk=risk,
        required_equivalence_mode=EquivalenceMode.EXACT_LOGICAL_HASH,
        implementation_phase=5,
        implementation_status=ImplementationStatus.IMPLEMENTED,
        preset_ref=action_id,
    )


def _loop_config():
    config = load_config()
    return replace(
        config,
        paths=PathConfig(
            output_root=WORK,
            scratch_root=WORK / "scratch",
            artifact_root=WORK / "artifacts",
            log_root=WORK / "logs",
            official_output_name="official_output.dcp",
            scratch_prefix="scratch_",
        ),
    )


def _metrics(*, wns: float, fmax: float) -> ContestClockMetrics:
    return ContestClockMetrics(
        clock_name="clk_fpl26contest",
        period_ns=4.0,
        wns_ns=wns,
        fmax_mhz=fmax,
        path_group="clk_fpl26contest",
    )


def _fast_gate(
    *,
    route_ok: bool = True,
    hold_ok: bool = True,
    pulse_width_ok: bool = True,
    hold_wns_ns: float = 0.2,
) -> FastGateResult:
    return FastGateResult(
        route_ok=route_ok,
        hold_pulse=HoldPulseResult(
            hold_ok=hold_ok,
            pulse_width_ok=pulse_width_ok,
            hold_wns_ns=hold_wns_ns if hold_ok else -0.01,
            pulse_width_violations=0 if pulse_width_ok else 1,
        ),
        raw_line="fixture",
    )


if __name__ == "__main__":
    unittest.main()
