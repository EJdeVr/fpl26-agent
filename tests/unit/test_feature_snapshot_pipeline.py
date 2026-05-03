from __future__ import annotations

import unittest

from fpl26_agent.config import DesignScaleThresholds, FeatureExtractionConfig, PolicyThresholds
from fpl26_agent.features.snapshot import build_feature_snapshot
from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.types import Pathology


class FeatureSnapshotPipelineTests(unittest.TestCase):
    def test_snapshot_uses_vivado_contest_metrics_and_validates_schema(self) -> None:
        contest = ContestClockMetrics(
            clock_name="vivado_clk",
            period_ns=3.0,
            wns_ns=-0.1,
            fmax_mhz=322.580645,
            path_group="vivado_clk",
        )
        worker = worker_feature_fixture()
        worker["contest"] = {
            "clock_name": "rw_should_not_win",
            "period_ns": 10.0,
            "wns_ns": -9.0,
            "fmax_mhz": 52.631579,
            "path_group": "rw_should_not_win",
        }

        snapshot = build_feature_snapshot(
            benchmark_id="fixture_a",
            contest=contest,
            fast_gate=fast_gate(),
            worker_features=worker,
            feature_extraction=feature_extraction(),
            thresholds=thresholds(),
        )

        self.assertEqual(snapshot.contest.clock_name, "vivado_clk")
        self.assertEqual(snapshot.contest.period_ns, 3.0)
        self.assertEqual(snapshot.hold_margin_min_ns, 0.01)
        self.assertEqual(snapshot.pathology_guess, Pathology.SHARED_FANOUT)

    def test_missing_critical_path_evidence_is_rejected(self) -> None:
        worker = worker_feature_fixture(critical_path_count=0)

        with self.assertRaisesRegex(ValueError, "critical_path_count"):
            build_feature_snapshot(
                benchmark_id="fixture_a",
                contest=contest(),
                fast_gate=fast_gate(),
                worker_features=worker,
                feature_extraction=feature_extraction(),
                thresholds=thresholds(),
            )

    def test_non_vivado_critical_path_source_is_rejected(self) -> None:
        worker = worker_feature_fixture(critical_path_source="rapidwright_global_paths")

        with self.assertRaisesRegex(ValueError, "critical_path_source"):
            build_feature_snapshot(
                benchmark_id="fixture_a",
                contest=contest(),
                fast_gate=fast_gate(),
                worker_features=worker,
                feature_extraction=feature_extraction(),
                thresholds=thresholds(),
            )

    def test_non_finite_worker_snapshot_field_is_rejected(self) -> None:
        worker = worker_feature_fixture(route_fragility_score=float("nan"))

        with self.assertRaisesRegex(ValueError, "route_fragility_score.*finite"):
            build_feature_snapshot(
                benchmark_id="fixture_a",
                contest=contest(),
                fast_gate=fast_gate(),
                worker_features=worker,
                feature_extraction=feature_extraction(),
                thresholds=thresholds(),
            )

    def test_final_snapshot_rejects_out_of_range_bounded_scores(self) -> None:
        fields = (
            "fanout_cluster_score",
            "fanout_cluster_score_max",
            "congestion_score",
            "hard_block_crossing_score",
            "critical_region_clb_site_headroom",
            "route_fragility_score",
        )
        for field in fields:
            for value in (-0.1, 1.1):
                with self.subTest(field=field, value=value):
                    worker = worker_feature_fixture(**{field: value})

                    with self.assertRaisesRegex(ValueError, f"{field}.*\\[0, 1\\]"):
                        build_feature_snapshot(
                            benchmark_id="fixture_a",
                            contest=contest(),
                            fast_gate=fast_gate(),
                            worker_features=worker,
                            feature_extraction=feature_extraction(),
                            thresholds=thresholds(),
                        )

    def test_non_finite_block_endpoint_mix_value_is_rejected(self) -> None:
        worker = worker_feature_fixture(block_endpoint_mix={"clb": float("inf")})

        with self.assertRaisesRegex(ValueError, "block_endpoint_mix\\.clb.*finite"):
            build_feature_snapshot(
                benchmark_id="fixture_a",
                contest=contest(),
                fast_gate=fast_gate(),
                worker_features=worker,
                feature_extraction=feature_extraction(),
                thresholds=thresholds(),
            )

    def test_final_snapshot_rejects_non_finite_hold_margin_but_allows_null(self) -> None:
        null_hold = build_feature_snapshot(
            benchmark_id="fixture_a",
            contest=contest(),
            fast_gate=fast_gate(hold_wns_ns=None),
            worker_features=worker_feature_fixture(),
            feature_extraction=feature_extraction(),
            thresholds=thresholds(),
        )
        self.assertIsNone(null_hold.hold_margin_min_ns)

        with self.assertRaisesRegex(ValueError, "hold_margin_min_ns.*finite"):
            build_feature_snapshot(
                benchmark_id="fixture_a",
                contest=contest(),
                fast_gate=fast_gate(hold_wns_ns=float("nan")),
                worker_features=worker_feature_fixture(),
                feature_extraction=feature_extraction(),
                thresholds=thresholds(),
            )

    def test_two_benchmark_like_fixtures_build_distinct_valid_snapshots(self) -> None:
        first = build_feature_snapshot(
            benchmark_id="fixture_small",
            contest=contest(),
            fast_gate=fast_gate(),
            worker_features=worker_feature_fixture(lut_count=10, ff_count=20),
            feature_extraction=feature_extraction(),
            thresholds=thresholds(),
        )
        second = build_feature_snapshot(
            benchmark_id="fixture_medium",
            contest=contest(),
            fast_gate=fast_gate(),
            worker_features=worker_feature_fixture(lut_count=80_000, ff_count=80_000),
            feature_extraction=feature_extraction(),
            thresholds=thresholds(),
        )

        self.assertNotEqual(first.design_scale, second.design_scale)
        self.assertEqual(first.benchmark_id, "fixture_small")
        self.assertEqual(second.benchmark_id, "fixture_medium")


def contest() -> ContestClockMetrics:
    return ContestClockMetrics(
        clock_name="clk_fpl26contest",
        period_ns=4.0,
        wns_ns=-0.25,
        fmax_mhz=235.294118,
        path_group="clk_fpl26contest",
    )


def fast_gate(*, hold_wns_ns=0.01) -> FastGateResult:
    return FastGateResult(
        route_ok=True,
        hold_pulse=HoldPulseResult(
            hold_ok=True,
            pulse_width_ok=True,
            hold_wns_ns=hold_wns_ns,
            pulse_width_violations=0,
        ),
        raw_line="fixture",
    )


def thresholds() -> PolicyThresholds:
    return PolicyThresholds(
        shared_net_count_top20_min=10,
        fanout_cluster_score_min=0.40,
        routing_dominated_net_delay_fraction_min=0.80,
        detour_ratio_min=2.5,
        moderate_spread_tiles_mean_max=150,
        near_zero_wns_abs_ns_max=0.05,
        strong_hold_margin_ns_min=0.15,
        weak_pathology_confidence_max=0.70,
        llm_action_score_margin_max=0.08,
        llm_disable_time_remaining_sec=600,
    )


def feature_extraction() -> FeatureExtractionConfig:
    return FeatureExtractionConfig(
        critical_path_count=20,
        detour_top_n=10,
        high_fanout_min=100,
        route_fragility_detour_ratio_min=1.0,
        site_headroom_margin_tiles=10,
        design_scale=DesignScaleThresholds(
            small_lut_ff_max=50_000,
            medium_lut_ff_max=200_000,
            large_lut_ff_max=750_000,
        ),
    )


def worker_feature_fixture(**overrides):
    values = {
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
        "shared_net_count_top20": 12,
        "shared_cell_count_top20": 1,
        "max_shared_net_path_count": 6,
        "max_shared_cell_path_count": 2,
        "max_detour_ratio": 1.5,
        "mean_detour_ratio_top10": 1.2,
        "path_spread_tiles_mean": 10.0,
        "path_spread_tiles_max": 20.0,
        "critical_region_clb_site_headroom": 0.45,
        "fanout_hot_net_count": 1,
        "max_hot_net_fanout": 128,
        "fanout_cluster_score": 0.8,
        "fanout_cluster_score_max": 0.9,
        "congestion_score": 0.2,
        "clock_region_span_mean": 1.0,
        "hard_block_crossing_score": 0.0,
        "block_endpoint_mix": {"clb": 1.0},
        "route_fragility_score": 0.3,
    }
    values.update(overrides)
    return values


if __name__ == "__main__":
    unittest.main()
