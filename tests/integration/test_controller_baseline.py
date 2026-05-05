from __future__ import annotations

import shutil
import unittest
from dataclasses import replace
from pathlib import Path

from fpl26_agent.config import PathConfig, load_config, repo_root
from fpl26_agent.controller import (
    ITERATION_BOUND,
    NO_EXECUTABLE_ACTION,
    UNSUPPORTED_EXECUTABLE_ACTION,
    run_baseline_harness,
    run_phase4_control_loop,
)
from fpl26_agent.metrics.contest_clock import ContestClockMetrics, ContestCriticalPath
from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.policy.action_catalog import (
    ActionCatalogEntry,
    ImplementationStatus,
)
from fpl26_agent.types import CandidateOutcome, EquivalenceMode
from fpl26_agent.validation.checkpoint_manager import fingerprint_checkpoint


WORK = repo_root() / "tests" / "integration" / "work" / "controller_baseline"


class ControllerFakeSession:
    opened: list[Path] = []

    def __enter__(self) -> ControllerFakeSession:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def open_checkpoint(self, dcp_path: str | Path) -> None:
        self.opened.append(Path(dcp_path).resolve())

    def query_contest_clock(self, clock_name: str) -> ContestClockMetrics:
        return ContestClockMetrics(
            clock_name=clock_name,
            period_ns=4.0,
            wns_ns=-0.25,
            fmax_mhz=235.294118,
            path_group=clock_name,
        )

    def query_contest_critical_paths(self, clock_name: str, max_paths: int):
        return contest_paths(clock_name)

    def run_fast_gate(self) -> FastGateResult:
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


class ControllerFakeRwWorker:
    reloaded: list[Path] = []

    def __enter__(self) -> ControllerFakeRwWorker:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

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

    def get_feature_snapshot(self, checkpoint, feature_extraction, contest_critical_paths):
        self.feature_extraction = feature_extraction
        self.contest_critical_paths = contest_critical_paths
        return type("Response", (), {"result": worker_feature_fixture()})()


class ControllerBaselineTests(unittest.TestCase):
    def setUp(self) -> None:
        WORK.mkdir(exist_ok=True)
        for path in WORK.glob("*"):
            if path.name != ".gitkeep":
                if path.is_dir():
                    shutil.rmtree(path)
                else:
                    path.unlink()
        ControllerFakeSession.opened = []
        ControllerFakeRwWorker.reloaded = []
        self.input_dcp = WORK / "controller_input.dcp"
        self.output_dcp = WORK / "official_output.dcp"
        self.input_dcp.write_text("input", encoding="utf-8")

    def test_baseline_initializes_official_and_opens_that_checkpoint(self) -> None:
        config = load_config()

        result = run_baseline_harness(
            input_dcp=self.input_dcp,
            output_dcp=self.output_dcp,
            contest_clock="clk_fpl26contest",
            config=config,
            vivado_session_factory=ControllerFakeSession,
            rw_worker_factory=ControllerFakeRwWorker,
        )

        self.assertEqual(self.input_dcp.read_text(encoding="utf-8"), "input")
        self.assertEqual(self.output_dcp.read_text(encoding="utf-8"), "input")
        self.assertEqual(result.official_output, self.output_dcp.resolve())
        self.assertEqual(ControllerFakeSession.opened, [self.output_dcp.resolve()])
        self.assertEqual(ControllerFakeRwWorker.reloaded, [self.output_dcp.resolve()])
        self.assertEqual(result.contest_metrics.clock_name, "clk_fpl26contest")
        self.assertTrue(result.fast_gate.ok)
        self.assertEqual(result.feature_snapshot.contest.clock_name, "clk_fpl26contest")

    def test_baseline_with_rw_worker_loads_both_engines_from_official(self) -> None:
        config = load_config()

        result = run_baseline_harness(
            input_dcp=self.input_dcp,
            output_dcp=self.output_dcp,
            contest_clock="clk_fpl26contest",
            config=config,
            vivado_session_factory=ControllerFakeSession,
            rw_worker_factory=ControllerFakeRwWorker,
        )

        self.assertEqual(result.official_output, self.output_dcp.resolve())
        self.assertEqual(ControllerFakeSession.opened, [self.output_dcp.resolve()])
        self.assertEqual(ControllerFakeRwWorker.reloaded, [self.output_dcp.resolve()])


class Phase4ControllerLoopTests(unittest.TestCase):
    def setUp(self) -> None:
        WORK.mkdir(exist_ok=True)
        for path in WORK.glob("*"):
            if path.name != ".gitkeep":
                if path.is_dir():
                    shutil.rmtree(path)
                else:
                    path.unlink()
        self.input_dcp = WORK / "phase4_input.dcp"
        self.output_dcp = WORK / "official_output.dcp"
        self.input_dcp.write_text("input", encoding="utf-8")
        self.config = _loop_config()

    def test_placeholder_noop_iteration_rejects_no_gain_rolls_back_and_records(self) -> None:
        session = Phase4FakeSession(
            contest_metrics=[
                _metrics(wns=-0.25, fmax=235.294118),
                _metrics(wns=-0.25, fmax=235.294118),
            ],
        )
        rw_worker = Phase4FakeRwWorker()

        result = run_phase4_control_loop(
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
        self.assertEqual(candidate.outcome, CandidateOutcome.REJECTED)
        self.assertEqual(candidate.rejection_reason, "no_contest_fmax_gain")
        self.assertEqual(candidate.rollback_source, str(self.output_dcp.resolve()))
        self.assertEqual(self.output_dcp.read_text(encoding="utf-8"), "input")
        self.assertEqual(session.opened[-1], self.output_dcp.resolve())
        self.assertEqual(rw_worker.reloaded[-1], self.output_dcp.resolve())
        self.assertFalse((WORK / "scratch" / "scratch_1.dcp").exists())
        self.assertTrue(list(result.run_artifact_dir.glob("*.candidate.json")))
        self.assertTrue((result.run_artifact_dir / "regressions.jsonl").exists())

    def test_placeholder_noop_can_promote_only_through_promotion_gate(self) -> None:
        session = Phase4FakeSession(
            contest_metrics=[
                _metrics(wns=-0.25, fmax=235.294118),
                _metrics(wns=-0.10, fmax=243.902439),
            ],
        )
        rw_worker = Phase4FakeRwWorker()

        result = run_phase4_control_loop(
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
        self.assertEqual(result.promoted_count, 1)
        self.assertEqual(result.current_best_metrics.fmax_mhz, 243.902439)
        self.assertEqual(session.opened[-1], self.output_dcp.resolve())
        self.assertEqual(rw_worker.reloaded[-1], self.output_dcp.resolve())
        self.assertTrue(list(result.equivalence_artifact_dir.glob("*.equivalence.json")))

    def test_placeholder_loop_reuses_official_logical_cache_after_promotion(self) -> None:
        session = Phase4FakeSession(
            contest_metrics=[
                _metrics(wns=-0.25, fmax=235.294118),
                _metrics(wns=-0.10, fmax=243.902439),
                _metrics(wns=0.00, fmax=250.0),
            ],
        )
        rw_worker = Phase4FakeRwWorker()

        result = run_phase4_control_loop(
            input_dcp=self.input_dcp,
            output_dcp=self.output_dcp,
            contest_clock="clk_fpl26contest",
            config=self.config,
            run_id="run-001",
            max_iterations=2,
            vivado_session_factory=lambda: session,
            rw_worker_factory=lambda: rw_worker,
        )

        self.assertEqual(len(result.candidate_results), 2)
        self.assertEqual(result.promoted_count, 2)
        exported = [call[0] for call in session.logical_edif_exports]
        self.assertEqual(exported.count(self.output_dcp.resolve()), 1)
        self.assertEqual(exported.count((WORK / "scratch" / "scratch_1.dcp").resolve()), 1)
        self.assertEqual(exported.count((WORK / "scratch" / "scratch_2.dcp").resolve()), 1)

    def test_failed_placeholder_history_stops_second_iteration_cleanly(self) -> None:
        session = Phase4FakeSession(
            contest_metrics=[
                _metrics(wns=-0.25, fmax=235.294118),
                _metrics(wns=-0.25, fmax=235.294118),
            ],
        )

        result = run_phase4_control_loop(
            input_dcp=self.input_dcp,
            output_dcp=self.output_dcp,
            contest_clock="clk_fpl26contest",
            config=self.config,
            run_id="run-001",
            max_iterations=2,
            vivado_session_factory=lambda: session,
            rw_worker_factory=Phase4FakeRwWorker,
        )

        self.assertEqual(len(result.candidate_results), 1)
        self.assertEqual(result.stop_reason, NO_EXECUTABLE_ACTION)

    def test_placeholder_noop_rollback_failure_aborts_loop(self) -> None:
        session = Phase4FakeSession(
            contest_metrics=[
                _metrics(wns=-0.25, fmax=235.294118),
                _metrics(wns=-0.25, fmax=235.294118),
            ],
        )
        rw_worker = Phase4RollbackFailingRwWorker(fail_after_reload_count=1)

        with self.assertRaisesRegex(RuntimeError, "cleanup failed"):
            run_phase4_control_loop(
                input_dcp=self.input_dcp,
                output_dcp=self.output_dcp,
                contest_clock="clk_fpl26contest",
                config=self.config,
                run_id="run-001",
                max_iterations=2,
                vivado_session_factory=lambda: session,
                rw_worker_factory=lambda: rw_worker,
            )

        self.assertEqual(self.output_dcp.read_text(encoding="utf-8"), "input")
        self.assertFalse((WORK / "artifacts" / "runs").exists())

    def test_controller_refuses_non_noop_executable_catalog_entry(self) -> None:
        session = Phase4FakeSession(
            contest_metrics=[_metrics(wns=-0.25, fmax=235.294118)],
        )
        catalog = (
            ActionCatalogEntry(
                action_id="physopt.runtime",
                params={},
                estimated_runtime_sec=1,
                estimated_risk="low",
                required_equivalence_mode=EquivalenceMode.EXACT_LOGICAL_HASH,
                implementation_phase=4,
                implementation_status=ImplementationStatus.IMPLEMENTED,
            ),
        )
        config = replace(
            self.config,
            policy=replace(
                self.config.policy,
                routing_dominated_net_delay_fraction_min=0.5,
            ),
        )

        with self.assertRaisesRegex(RuntimeError, UNSUPPORTED_EXECUTABLE_ACTION):
            run_phase4_control_loop(
                input_dcp=self.input_dcp,
                output_dcp=self.output_dcp,
                contest_clock="clk_fpl26contest",
                config=config,
                run_id="run-001",
                max_iterations=1,
                vivado_session_factory=lambda: session,
                rw_worker_factory=Phase4FakeRwWorker,
                action_catalog=catalog,
            )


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
        "net_delay_fraction_top20_mean": 0.6,
        "logic_delay_fraction_top20_mean": 0.4,
        "shared_net_count_top20": 3,
        "shared_cell_count_top20": 1,
        "max_shared_net_path_count": 2,
        "max_shared_cell_path_count": 1,
        "max_detour_ratio": 1.5,
        "mean_detour_ratio_top10": 1.2,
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
            endpoint_pin="b/D",
            pins=("a/Q", "b/D"),
            cells=("a", "b"),
            nets=("a_to_b",),
            net_source_pins=("a/Q",),
            net_sink_pins=("b/D",),
        ),
    )


class Phase4FakeSession:
    def __init__(self, *, contest_metrics: list[ContestClockMetrics]) -> None:
        self.contest_metrics = list(contest_metrics)
        self.opened: list[Path] = []
        self.logical_edif_exports: list[tuple[Path, Path]] = []

    def __enter__(self) -> Phase4FakeSession:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def open_checkpoint(self, dcp_path: str | Path) -> None:
        self.opened.append(Path(dcp_path).resolve())

    def query_contest_clock(self, clock_name: str) -> ContestClockMetrics:
        return self.contest_metrics.pop(0)

    def query_contest_critical_paths(self, clock_name: str, max_paths: int):
        return contest_paths(clock_name)

    def run_fast_gate(self) -> FastGateResult:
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

    def write_logical_edif(self, checkpoint_path: str | Path, edif_path: str | Path) -> object:
        checkpoint = Path(checkpoint_path).resolve()
        edif = Path(edif_path)
        self.logical_edif_exports.append((checkpoint, edif))
        edif.parent.mkdir(parents=True, exist_ok=True)
        edif.write_text("(edif same_logical_netlist)\n", encoding="utf-8")
        return object()


class Phase4FakeRwWorker(ControllerFakeRwWorker):
    reloaded: list[Path] = []


class Phase4RollbackFailingRwWorker(Phase4FakeRwWorker):
    def __init__(self, *, fail_after_reload_count: int) -> None:
        self.fail_after_reload_count = fail_after_reload_count
        self.reloaded: list[Path] = []

    def reload_from(self, dcp_path: str | Path):
        if len(self.reloaded) >= self.fail_after_reload_count:
            path = Path(dcp_path).resolve()
            self.reloaded.append(path)
            raise RuntimeError("rw rollback reload failed")
        return super().reload_from(dcp_path)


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


if __name__ == "__main__":
    unittest.main()
