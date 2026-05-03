from __future__ import annotations

import json
import unittest

from fpl26_agent.config import PolicyThresholds
from fpl26_agent.features.pathology_classifier import with_classification
from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.types import DesignScale, FeatureSnapshot, Pathology


class FeatureSnapshotDeterminismGoldenTests(unittest.TestCase):
    def test_high_fanout_snapshot_serializes_repeatably(self) -> None:
        snapshot = with_classification(
            _snapshot(
                shared_net_count_top20=12,
                fanout_hot_net_count=3,
                fanout_cluster_score=0.8,
            ),
            _thresholds(),
        )

        first = json.dumps(snapshot.to_dict(), sort_keys=True, separators=(",", ":"))
        second = json.dumps(snapshot.to_dict(), sort_keys=True, separators=(",", ":"))

        self.assertEqual(snapshot.pathology_guess, Pathology.SHARED_FANOUT)
        self.assertEqual(first, second)

    def test_detour_heavy_snapshot_classifies_repeatably(self) -> None:
        snapshot = with_classification(
            _snapshot(
                max_detour_ratio=2.8,
                mean_detour_ratio_top10=2.2,
            ),
            _thresholds(),
        )

        first = snapshot.to_dict()
        second = snapshot.to_dict()

        self.assertEqual(snapshot.pathology_guess, Pathology.DETOUR_DOMINATED)
        self.assertEqual(first, second)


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


def _snapshot(**overrides) -> FeatureSnapshot:
    values = {
        "benchmark_id": "golden",
        "design_scale": DesignScale.SMALL,
        "lut_count": 100,
        "ff_count": 200,
        "dsp_count": 1,
        "bram_count": 2,
        "uram_count": 0,
        "contest": ContestClockMetrics(
            clock_name="clk_fpl26contest",
            period_ns=4.0,
            wns_ns=-0.25,
            fmax_mhz=235.294118,
            path_group="clk_fpl26contest",
        ),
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
