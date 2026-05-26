from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest import mock

from fpl26_agent.config import load_config
from fpl26_agent.feature_extraction_limits import feature_extraction_limit_hard_max
from fpl26_agent.metrics.contest_clock import ContestClockMetrics, ContestCriticalPath
from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.runtime.measurement import measure_current_best
from fpl26_agent.types import CheckpointIdentity
from tests.evidence_fixtures import evidence_feature_snapshot_object


class RuntimeMeasurementTests(unittest.TestCase):
    def test_measure_current_best_queries_tools_and_builds_feature_snapshot(self) -> None:
        config = load_config()
        events: list[str] = []
        checkpoint = _checkpoint_identity()
        vivado = CombinedFakeVivado(events)
        rw_worker = FakeRwWorker(events)

        with mock.patch(
            "fpl26_agent.runtime.measurement.extract_feature_evidence",
            side_effect=_extractor(events),
        ) as extractor:
            measurement = measure_current_best(
                vivado_session=vivado,
                rw_worker=rw_worker,
                checkpoint_identity=checkpoint,
                benchmark_id="measurement_smoke",
                contest_clock="clk_fpl26contest",
                feature_extraction=config.feature_extraction,
                thresholds=config.policy,
            )

        self.assertEqual(events, ["contest_and_paths", "fast_gate", "extract_feature_evidence"])
        self.assertEqual(measurement.checkpoint_identity, checkpoint)
        self.assertEqual(measurement.metrics.clock_name, "clk_fpl26contest")
        self.assertEqual(measurement.critical_paths, _contest_paths("clk_fpl26contest"))
        self.assertTrue(measurement.fast_gate.ok)
        self.assertEqual(
            measurement.worker_features["source_of_truth"],
            "evidence_first_feature_extraction",
        )
        self.assertFalse(measurement.worker_features["legacy_flat_feature_source"])
        self.assertEqual(measurement.feature_snapshot.benchmark_id, "measurement_smoke")
        self.assertIn("global_context", measurement.feature_snapshot.to_dict())
        self.assertIn("candidate_path_group_snapshot", measurement.feature_snapshot.to_dict())
        self.assertEqual(extractor.call_args.kwargs["checkpoint_identity"], checkpoint)
        self.assertIs(extractor.call_args.kwargs["rw_worker"], rw_worker)
        self.assertEqual(vivado.requested_path_count, config.feature_extraction.critical_path_count)

    def test_measure_current_best_supports_separate_vivado_queries(self) -> None:
        config = load_config()
        events: list[str] = []
        vivado = SeparateFakeVivado(events)
        rw_worker = FakeRwWorker(events)

        with mock.patch(
            "fpl26_agent.runtime.measurement.extract_feature_evidence",
            side_effect=_extractor(events),
        ):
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

        self.assertEqual(events, ["contest_clock", "critical_paths", "fast_gate", "extract_feature_evidence"])
        self.assertEqual(measurement.metrics.fmax_mhz, 235.294118)
        self.assertEqual(vivado.requested_path_count, 3)

    def test_measure_current_best_rejects_oversized_path_count_before_vivado(self) -> None:
        config = load_config()
        events: list[str] = []
        hard_max = feature_extraction_limit_hard_max("critical_path_count")

        with self.assertRaisesRegex(
            ValueError,
            f"runtime_critical_path_count requested value {hard_max + 1} exceeds production hard maximum {hard_max}",
        ):
            measure_current_best(
                vivado_session=CombinedFakeVivado(events),
                rw_worker=FakeRwWorker(events),
                checkpoint_identity=_checkpoint_identity(),
                benchmark_id="reject_oversized",
                contest_clock="clk_fpl26contest",
                feature_extraction=config.feature_extraction,
                thresholds=config.policy,
                critical_path_count=hard_max + 1,
            )

        self.assertEqual(events, [])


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


def _extractor(events: list[str]):
    def extract(**kwargs):
        events.append("extract_feature_evidence")
        snapshot = evidence_feature_snapshot_object()
        return SimpleNamespace(
            feature_snapshot=type(snapshot)(
                benchmark_id=kwargs["benchmark_id"],
                global_context=snapshot.global_context,
                candidate_path_group_snapshot=snapshot.candidate_path_group_snapshot,
            ),
            artifacts={"candidate_path_group_snapshot.json": {}},
            operation_log=({"operation": "unit_extract", "status": "ok"},),
        )

    return extract


if __name__ == "__main__":
    unittest.main()
