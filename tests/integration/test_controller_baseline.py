from __future__ import annotations

import shutil
import unittest
from pathlib import Path

from fpl26_agent.config import load_config, repo_root
from fpl26_agent.controller import run_baseline_harness
from fpl26_agent.metrics.contest_clock import ContestClockMetrics, ContestCriticalPath
from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.metrics.route_status import FastGateResult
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


if __name__ == "__main__":
    unittest.main()
