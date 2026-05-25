from __future__ import annotations

from pathlib import Path
import unittest

from fpl26_agent.config import load_config
from fpl26_agent.metrics.contest_clock import ContestClockMetrics, ContestCriticalPath
from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.runtime.measurement import measure_current_best
from fpl26_agent.types import CheckpointIdentity


class RuntimeMeasurementTests(unittest.TestCase):
    def test_measure_current_best_queries_tools_and_builds_feature_snapshot(self) -> None:
        config = load_config()
        events: list[str] = []
        checkpoint = _checkpoint_identity()
        vivado = CombinedFakeVivado(events)
        rw_worker = FakeRwWorker(events)

        measurement = measure_current_best(
            vivado_session=vivado,
            rw_worker=rw_worker,
            checkpoint_identity=checkpoint,
            benchmark_id="measurement_smoke",
            contest_clock="clk_fpl26contest",
            feature_extraction=config.feature_extraction,
            thresholds=config.policy,
        )

        self.assertEqual(events, ["contest_and_paths", "fast_gate", "rw_feature_snapshot"])
        self.assertEqual(measurement.checkpoint_identity, checkpoint)
        self.assertEqual(measurement.metrics.clock_name, "clk_fpl26contest")
        self.assertEqual(measurement.critical_paths, _contest_paths("clk_fpl26contest"))
        self.assertTrue(measurement.fast_gate.ok)
        self.assertEqual(measurement.worker_features["critical_path_source"], "vivado_contest_paths")
        self.assertEqual(measurement.feature_snapshot.benchmark_id, "measurement_smoke")
        self.assertEqual(measurement.feature_snapshot.contest, measurement.metrics)
        self.assertEqual(measurement.feature_snapshot.hold_margin_min_ns, 0.02)
        self.assertEqual(rw_worker.checkpoint, checkpoint)
        self.assertEqual(rw_worker.contest_critical_paths, measurement.critical_paths)
        self.assertIs(rw_worker.feature_extraction, config.feature_extraction)
        self.assertEqual(vivado.requested_path_count, config.feature_extraction.critical_path_count)

    def test_measure_current_best_supports_separate_vivado_queries(self) -> None:
        config = load_config()
        events: list[str] = []
        vivado = SeparateFakeVivado(events)
        rw_worker = FakeRwWorker(events)

        measurement = measure_current_best(
            vivado_session=vivado,
            rw_worker=rw_worker,
            checkpoint_identity=_checkpoint_identity(),
            benchmark_id="fallback_query",
            contest_clock="clk_fpl26contest",
            feature_extraction=config.feature_extraction,
            thresholds=config.policy,
            critical_path_count=3,
        )

        self.assertEqual(events, ["contest_clock", "critical_paths", "fast_gate", "rw_feature_snapshot"])
        self.assertEqual(measurement.metrics.fmax_mhz, 235.294118)
        self.assertEqual(vivado.requested_path_count, 3)


class CombinedFakeVivado:
    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.requested_path_count: int | None = None

    def query_contest_clock_and_critical_paths(
        self,
        clock_name: str,
        max_paths: int,
    ) -> tuple[ContestClockMetrics, tuple[ContestCriticalPath, ...]]:
        self.events.append("contest_and_paths")
        self.requested_path_count = max_paths
        return _metrics(clock_name), _contest_paths(clock_name)

    def run_fast_gate(self) -> FastGateResult:
        self.events.append("fast_gate")
        return _fast_gate()


class SeparateFakeVivado:
    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.requested_path_count: int | None = None

    def query_contest_clock(self, clock_name: str) -> ContestClockMetrics:
        self.events.append("contest_clock")
        return _metrics(clock_name)

    def query_contest_critical_paths(
        self,
        clock_name: str,
        max_paths: int,
    ) -> tuple[ContestCriticalPath, ...]:
        self.events.append("critical_paths")
        self.requested_path_count = max_paths
        return _contest_paths(clock_name)

    def run_fast_gate(self) -> FastGateResult:
        self.events.append("fast_gate")
        return _fast_gate()


class FakeRwWorker:
    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.checkpoint = None
        self.feature_extraction = None
        self.contest_critical_paths = None

    def get_feature_snapshot(
        self,
        checkpoint,
        feature_extraction,
        contest_critical_paths,
    ):
        self.events.append("rw_feature_snapshot")
        self.checkpoint = checkpoint
        self.feature_extraction = feature_extraction
        self.contest_critical_paths = contest_critical_paths
        return type("Response", (), {"result": _worker_features()})()


def _checkpoint_identity() -> CheckpointIdentity:
    return CheckpointIdentity(
        path=Path("current_best.dcp"),
        byte_count=123,
        sha256="b" * 64,
    )


def _metrics(clock_name: str) -> ContestClockMetrics:
    return ContestClockMetrics(
        clock_name=clock_name,
        period_ns=4.0,
        wns_ns=-0.25,
        fmax_mhz=235.294118,
        path_group=clock_name,
    )


def _fast_gate() -> FastGateResult:
    return FastGateResult(
        route_ok=True,
        hold_pulse=HoldPulseResult(
            hold_ok=True,
            pulse_width_ok=True,
            hold_wns_ns=0.02,
            pulse_width_violations=0,
        ),
        raw_line="fixture",
    )


def _contest_paths(clock_name: str) -> tuple[ContestCriticalPath, ...]:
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


def _worker_features() -> dict[str, object]:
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


if __name__ == "__main__":
    unittest.main()
