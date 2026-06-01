from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest import mock

from fpl26_agent.config import load_config
from fpl26_agent.feature_extraction_limits import feature_extraction_limit_hard_max
from fpl26_agent.features.vivado_timing import (
    TimingTruthSeedPathRecord,
    TimingTruthSummary,
    VivadoTimingTruthSnapshot,
)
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
            "fpl26_agent.features.extraction.extract_feature_evidence",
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

        self.assertEqual(events, ["extract_feature_evidence", "fast_gate"])
        self.assertEqual(measurement.checkpoint_identity, checkpoint)
        self.assertEqual(measurement.metrics.clock_name, "clk_fpl26contest")
        self.assertEqual(measurement.critical_paths, _contest_paths("clk_fpl26contest"))
        self.assertEqual(measurement.worker_features["critical_paths_source"], "timing_truth_snapshot")
        self.assertFalse(measurement.worker_features["legacy_contest_critical_path_query_run"])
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
        self.assertIsNone(vivado.requested_path_count)

    def test_measure_current_best_does_not_fall_back_to_separate_legacy_path_query(self) -> None:
        config = load_config()
        events: list[str] = []
        vivado = SeparateFakeVivado(events)
        rw_worker = FakeRwWorker(events)

        with mock.patch(
            "fpl26_agent.features.extraction.extract_feature_evidence",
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

        self.assertEqual(events, ["extract_feature_evidence", "fast_gate"])
        self.assertGreater(measurement.metrics.fmax_mhz, 0.0)
        self.assertEqual(measurement.critical_paths, _contest_paths("clk_fpl26contest"))
        self.assertIsNone(vivado.requested_path_count)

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
        raise AssertionError("legacy contest clock/path query should not run")

    def run_fast_gate(self) -> FastGateResult:
        self.events.append("fast_gate")
        return _fast_gate()


class SeparateFakeVivado:
    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.requested_path_count: int | None = None

    def query_contest_clock(self, clock_name: str) -> ContestClockMetrics:
        raise AssertionError("legacy contest clock query should not run")

    def query_contest_critical_paths(
        self,
        clock_name: str,
        max_paths: int,
    ) -> tuple[ContestCriticalPath, ...]:
        raise AssertionError("legacy contest critical-path query should not run")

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
        timing_truth = _timing_truth_snapshot(kwargs["target_clock"])
        return SimpleNamespace(
            feature_snapshot=type(snapshot)(
                benchmark_id=kwargs["benchmark_id"],
                global_context=snapshot.global_context,
                candidate_path_group_snapshot=snapshot.candidate_path_group_snapshot,
            ),
            artifacts={
                "candidate_path_group_snapshot.json": {},
                "timing_truth_snapshot.json": timing_truth.to_dict(),
            },
            timing_truth_snapshot=timing_truth,
            path_group_branch_extraction_report=_branch_extraction_report(),
            operation_log=(
                {"operation": "export_timing_truth_snapshot", "status": "ok"},
                {"operation": "unit_extract", "status": "ok"},
            ),
        )

    return extract


def _timing_truth_snapshot(clock_name: str) -> VivadoTimingTruthSnapshot:
    return VivadoTimingTruthSnapshot(
        target_clock=clock_name,
        query_mode="path_group_seed_pool",
        setup=True,
        max_paths_requested=200,
        nworst_requested=20,
        unique_pins=True,
        sort_by="slack",
        slack_lesser_than=0.0,
        slack_filter_applied_in="vivado",
        no_report_unconstrained=True,
        timing_path_max_ordered_pins=4096,
        queried_path_count=1,
        failing_path_count=1,
        filtered_non_failing_path_count=0,
        clock_period_ns=4.0,
        include_timing_summary=True,
        timing_summary=TimingTruthSummary(
            target_clock=clock_name,
            clock_period_ns=4.0,
            setup_wns_ns=-0.25,
            setup_tns_ns=-1.0,
            setup_num_failing_endpoints=1,
            hold_whs_ns=0.0,
            hold_ths_ns=0.0,
            hold_num_failing_endpoints=0,
        ),
        paths=(
            TimingTruthSeedPathRecord(
                path_rank=1,
                path_id="timing_path_0001",
                slack_ns=-0.1,
                requirement_ns=4.0,
                datapath_delay_ns=4.1,
                net_delay_ns=2.6,
                logic_delay_ns=1.5,
                net_delay_percent=63.4,
                logic_delay_percent=36.6,
                logic_levels=3,
                setup_clock_skew_ns=0.02,
                original_vivado_clock_group=clock_name,
                timing_startpoint_pin="a/C",
                timing_endpoint_pin="b/D",
                ordered_pins=("a/Q", "b/D"),
            ),
        ),
    )


def _branch_extraction_report() -> SimpleNamespace:
    return SimpleNamespace(
        to_dict=lambda: {
            "segments": [
                {
                    "path_rank": 1,
                    "segment_index": 0,
                    "net_name": "a_to_b",
                    "source_pin": "a/Q",
                    "sink_pin": "b/D",
                }
            ]
        }
    )


if __name__ == "__main__":
    unittest.main()
