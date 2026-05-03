from __future__ import annotations

import unittest

from fpl26_agent.config import DesignScaleThresholds, PolicyThresholds
from fpl26_agent.features.baseline import bucket_design_scale, build_baseline_features
from fpl26_agent.features.congestion import compute_congestion_features
from fpl26_agent.features.detour import compute_detour_features
from fpl26_agent.features.fanout import compute_fanout_features
from fpl26_agent.features.geometry import compute_geometry_features
from fpl26_agent.features.path_signature import compute_path_signature
from fpl26_agent.features.pathology_classifier import classify_pathology, with_classification
from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.types import DesignScale, FeatureSnapshot, Pathology


class FeatureModuleTests(unittest.TestCase):
    def test_design_scale_bucketing(self) -> None:
        scale = scale_thresholds()

        self.assertEqual(bucket_design_scale(lut_count=1_000, ff_count=2_000, thresholds=scale), DesignScale.SMALL)
        self.assertEqual(bucket_design_scale(lut_count=80_000, ff_count=80_000, thresholds=scale), DesignScale.MEDIUM)
        self.assertEqual(bucket_design_scale(lut_count=250_000, ff_count=250_000, thresholds=scale), DesignScale.LARGE)
        self.assertEqual(bucket_design_scale(lut_count=500_000, ff_count=500_000, thresholds=scale), DesignScale.HUGE)

    def test_baseline_features_use_worker_counts_and_contest_metrics(self) -> None:
        contest = _contest()
        features = build_baseline_features(
            benchmark_id="fixture",
            contest=contest,
            worker_features={
                "lut_count": 10,
                "ff_count": 20,
                "dsp_count": 1,
                "bram_count": 2,
                "uram_count": 0,
            },
            scale_thresholds=scale_thresholds(),
        )

        self.assertEqual(features.benchmark_id, "fixture")
        self.assertEqual(features.design_scale, DesignScale.SMALL)
        self.assertIs(features.contest, contest)

    def test_path_signature_counts_repeated_objects(self) -> None:
        features = compute_path_signature(
            [
                {"net_delay_fraction": 0.7, "logic_delay_fraction": 0.3, "nets": ["n1", "n2"], "cells": ["c1"]},
                {"net_delay_fraction": 0.5, "logic_delay_fraction": 0.5, "nets": ["n1"], "cells": ["c1", "c2"]},
            ]
        )

        self.assertEqual(features.net_delay_fraction_top20_mean, 0.6)
        self.assertEqual(features.logic_delay_fraction_top20_mean, 0.4)
        self.assertEqual(features.shared_net_count_top20, 1)
        self.assertEqual(features.shared_cell_count_top20, 1)

    def test_fanout_detour_geometry_and_congestion_calculators(self) -> None:
        fanout = compute_fanout_features(
            [
                {"fanout": 100, "cluster_score": 0.8},
                {"fanout": 10, "cluster_score": 0.1},
                {"fanout": 120, "cluster_score": 0.6},
            ],
            hot_fanout_min=64,
        )
        detour = compute_detour_features(
            [
                {"actual_length": 20, "ideal_length": 10},
                {"detour_ratio": 1.5},
            ]
        )
        geometry = compute_geometry_features(
            [
                {
                    "spread_tiles": 40,
                    "clock_region_span": 2,
                    "hard_block_crossing": 0.5,
                    "endpoint_blocks": ["dsp", "clb"],
                },
                {
                    "spread_tiles": 80,
                    "clock_region_span": 4,
                    "hard_block_crossing": 0.0,
                    "endpoint_blocks": ["dsp"],
                },
            ]
        )
        congestion = compute_congestion_features(
            [
                {"congestion": 0.2, "route_fragility": 0.3},
                {"congestion": 0.6, "route_fragility": 0.9},
            ]
        )

        self.assertEqual(fanout.fanout_hot_net_count, 2)
        self.assertAlmostEqual(fanout.fanout_cluster_score, 0.7)
        self.assertEqual(detour.max_detour_ratio, 2.0)
        self.assertEqual(detour.mean_detour_ratio_top10, 1.75)
        self.assertEqual(geometry.path_spread_tiles_mean, 60.0)
        self.assertEqual(geometry.path_spread_tiles_max, 80.0)
        self.assertEqual(geometry.clock_region_span_mean, 3.0)
        self.assertEqual(geometry.block_endpoint_mix["dsp"], 2 / 3)
        self.assertEqual(geometry.block_endpoint_mix["clb"], 1 / 3)
        self.assertEqual(congestion.congestion_score, 0.4)
        self.assertEqual(congestion.route_fragility_score, 0.9)

    def test_endpoint_mix_supports_clb_and_hard_blocks(self) -> None:
        geometry = compute_geometry_features(
            [
                {"spread_tiles": 1, "endpoint_blocks": ["clb", "clb"]},
                {"spread_tiles": 1, "endpoint_blocks": ["dsp", "bram"]},
                {"spread_tiles": 1, "endpoint_blocks": ["uram", "clb"]},
            ]
        )

        self.assertAlmostEqual(sum(geometry.block_endpoint_mix.values()), 1.0)
        self.assertEqual(geometry.block_endpoint_mix["clb"], 3 / 6)
        self.assertEqual(geometry.block_endpoint_mix["dsp"], 1 / 6)
        self.assertEqual(geometry.block_endpoint_mix["bram"], 1 / 6)
        self.assertEqual(geometry.block_endpoint_mix["uram"], 1 / 6)

    def test_path_spread_accepts_bbox_footprint_and_missing_tiles(self) -> None:
        geometry = compute_geometry_features(
            [
                {"spread_tiles": 120, "clock_region_span": 1, "endpoint_blocks": ()},
                {"spread_tiles": 0, "clock_region_span": 0, "endpoint_blocks": ()},
            ]
        )

        self.assertEqual(geometry.path_spread_tiles_mean, 60.0)
        self.assertEqual(geometry.path_spread_tiles_max, 120.0)

    def test_pathology_classifier_is_deterministic(self) -> None:
        snapshot = _snapshot(
            shared_net_count_top20=12,
            fanout_hot_net_count=2,
            fanout_cluster_score=0.8,
        )

        first = classify_pathology(snapshot, _thresholds())
        second = classify_pathology(snapshot, _thresholds())

        self.assertEqual(first, (Pathology.SHARED_FANOUT, 1.0))
        self.assertEqual(first, second)
        classified = with_classification(snapshot, _thresholds())
        self.assertEqual(classified.pathology_guess, Pathology.SHARED_FANOUT)
        self.assertEqual(classified.pathology_confidence, 1.0)

    def test_pathology_classifier_uses_margin_for_confidence(self) -> None:
        thresholds = _thresholds()
        tied = _snapshot(
            net_delay_fraction_top20_mean=0.8,
            max_detour_ratio=2.5,
            mean_detour_ratio_top10=1.75,
        )
        clear = _snapshot(path_spread_tiles_mean=170.0)

        self.assertEqual(
            classify_pathology(tied, thresholds),
            (Pathology.MIXED, 1.0),
        )
        self.assertEqual(classify_pathology(clear, thresholds), (Pathology.SPREAD_DOMINATED, 1.0))

    def test_pathology_classifier_requires_fanout_evidence_for_shared_fanout(self) -> None:
        thresholds = _thresholds()
        repeated_only = _snapshot(shared_net_count_top20=30)
        one_hot_shared = _snapshot(shared_net_count_top20=30, fanout_hot_net_count=1)
        clustered_shared = _snapshot(shared_net_count_top20=30, fanout_cluster_score=0.8)

        self.assertNotEqual(classify_pathology(repeated_only, thresholds)[0], Pathology.SHARED_FANOUT)
        self.assertNotEqual(classify_pathology(one_hot_shared, thresholds)[0], Pathology.SHARED_FANOUT)
        self.assertEqual(classify_pathology(clustered_shared, thresholds), (Pathology.SHARED_FANOUT, 1.0))

    def test_pathology_classifier_uses_endpoint_mix_for_block_endpoint(self) -> None:
        thresholds = _thresholds()
        endpoint_only = _snapshot(
            block_endpoint_mix={"clb": 0.0, "dsp": 0.0, "bram": 1.0, "uram": 0.0},
            hard_block_crossing_score=0.0,
            max_detour_ratio=3.0,
        )
        crossing_only = _snapshot(hard_block_crossing_score=1.0)

        self.assertEqual(classify_pathology(endpoint_only, thresholds), (Pathology.BLOCK_ENDPOINT, 1.0))
        self.assertNotEqual(classify_pathology(crossing_only, thresholds)[0], Pathology.BLOCK_ENDPOINT)

    def test_pathology_classifier_uses_mean_detour_support(self) -> None:
        thresholds = _thresholds()
        max_only = _snapshot(max_detour_ratio=3.0)
        supported_detour = _snapshot(max_detour_ratio=3.0, mean_detour_ratio_top10=1.75)

        self.assertNotEqual(classify_pathology(max_only, thresholds)[0], Pathology.DETOUR_DOMINATED)
        self.assertEqual(classify_pathology(supported_detour, thresholds), (Pathology.DETOUR_DOMINATED, 1.0))

    def test_pathology_classifier_lets_extreme_spread_beat_generic_routing(self) -> None:
        thresholds = _thresholds()
        spread = _snapshot(
            net_delay_fraction_top20_mean=0.9,
            path_spread_tiles_mean=700.0,
            clock_region_span_mean=8.0,
        )

        self.assertEqual(classify_pathology(spread, thresholds), (Pathology.SPREAD_DOMINATED, 1.0))

    def test_pathology_classifier_keeps_near_threshold_spread_ambiguous(self) -> None:
        thresholds = _thresholds()
        near_threshold_spread = _snapshot(
            net_delay_fraction_top20_mean=0.7762818676596962,
            path_spread_tiles_mean=148.0,
            clock_region_span_mean=2.0,
            max_detour_ratio=2.0,
            mean_detour_ratio_top10=1.1908108108108109,
            shared_net_count_top20=11,
            fanout_hot_net_count=1,
            fanout_cluster_score=0.17014687834377956,
        )

        self.assertEqual(
            classify_pathology(near_threshold_spread, thresholds),
            (Pathology.MIXED, 0.985176),
        )

    def test_pathology_classifier_uses_margin_confidence_for_below_threshold_winner(self) -> None:
        thresholds = _thresholds()
        below_floor_routing = _snapshot(net_delay_fraction_top20_mean=0.6274869911233549)

        self.assertEqual(
            classify_pathology(below_floor_routing, thresholds),
            (Pathology.ROUTING_DOMINATED, 0.870615),
        )

    def test_pathology_classifier_handles_detour_and_mixed_cases(self) -> None:
        thresholds = _thresholds()
        detour = _snapshot(max_detour_ratio=2.8, mean_detour_ratio_top10=1.75)
        mixed = _snapshot(
            net_delay_fraction_top20_mean=0.1,
            max_detour_ratio=0.1,
            path_spread_tiles_mean=1.0,
            hard_block_crossing_score=0.1,
        )

        self.assertEqual(classify_pathology(detour, thresholds), (Pathology.DETOUR_DOMINATED, 1.0))
        self.assertEqual(classify_pathology(mixed, thresholds)[0], Pathology.MIXED)

    def test_near_zero_wns_without_hold_margin_is_not_clock_sensitive(self) -> None:
        near_zero_wns = ContestClockMetrics(
            clock_name="clk_fpl26contest",
            period_ns=4.0,
            wns_ns=-0.01,
            fmax_mhz=249.376559,
            path_group="clk_fpl26contest",
        )
        snapshot = _snapshot(contest=near_zero_wns, hold_margin_min_ns=None)

        self.assertNotEqual(classify_pathology(snapshot, _thresholds())[0], Pathology.CLOCK_SENSITIVE)


def _contest() -> ContestClockMetrics:
    return ContestClockMetrics(
        clock_name="clk_fpl26contest",
        period_ns=4.0,
        wns_ns=-0.25,
        fmax_mhz=235.294118,
        path_group="clk_fpl26contest",
    )


def _thresholds() -> PolicyThresholds:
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


def scale_thresholds() -> DesignScaleThresholds:
    return DesignScaleThresholds(
        small_lut_ff_max=50_000,
        medium_lut_ff_max=200_000,
        large_lut_ff_max=750_000,
    )


def _snapshot(**overrides) -> FeatureSnapshot:
    values = {
        "benchmark_id": "fixture",
        "design_scale": DesignScale.SMALL,
        "lut_count": 100,
        "ff_count": 200,
        "dsp_count": 1,
        "bram_count": 2,
        "uram_count": 0,
        "contest": _contest(),
        "net_delay_fraction_top20_mean": 0.2,
        "logic_delay_fraction_top20_mean": 0.8,
        "shared_net_count_top20": 0,
        "shared_cell_count_top20": 0,
        "max_shared_net_path_count": 0,
        "max_shared_cell_path_count": 0,
        "max_detour_ratio": 0.0,
        "mean_detour_ratio_top10": 0.0,
        "path_spread_tiles_mean": 10.0,
        "path_spread_tiles_max": 20.0,
        "critical_region_clb_site_headroom": 0.0,
        "fanout_hot_net_count": 0,
        "max_hot_net_fanout": 0,
        "fanout_cluster_score": 0.0,
        "fanout_cluster_score_max": 0.0,
        "congestion_score": 0.0,
        "clock_region_span_mean": 1.0,
        "hard_block_crossing_score": 0.0,
        "block_endpoint_mix": {},
        "hold_margin_min_ns": None,
        "route_fragility_score": 0.0,
        "pathology_guess": Pathology.MIXED,
        "pathology_confidence": 0.0,
    }
    values.update(overrides)
    return FeatureSnapshot(**values)


if __name__ == "__main__":
    unittest.main()
