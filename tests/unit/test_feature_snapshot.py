from __future__ import annotations

import unittest

from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.types import DesignScale, FeatureSnapshot, Pathology


class FeatureSnapshotTests(unittest.TestCase):
    def test_snapshot_serializes_compact_policy_state(self) -> None:
        snapshot = FeatureSnapshot(
            benchmark_id="fixture",
            design_scale=DesignScale.SMALL,
            lut_count=100,
            ff_count=200,
            dsp_count=1,
            bram_count=2,
            uram_count=0,
            contest=ContestClockMetrics(
                clock_name="clk_fpl26contest",
                period_ns=4.0,
                wns_ns=-0.25,
                fmax_mhz=235.294118,
                path_group="clk_fpl26contest",
            ),
            net_delay_fraction_top20_mean=0.7,
            logic_delay_fraction_top20_mean=0.3,
            shared_net_count_top20=4,
            shared_cell_count_top20=2,
            max_shared_net_path_count=3,
            max_shared_cell_path_count=2,
            max_detour_ratio=2.1,
            mean_detour_ratio_top10=1.4,
            path_spread_tiles_mean=30.0,
            path_spread_tiles_max=70.0,
            critical_region_clb_site_headroom=0.35,
            fanout_hot_net_count=3,
            max_hot_net_fanout=180,
            fanout_cluster_score=0.8,
            fanout_cluster_score_max=0.9,
            congestion_score=0.2,
            clock_region_span_mean=1.5,
            hard_block_crossing_score=0.1,
            block_endpoint_mix={"dsp": 0.5, "bram": 0.5},
            hold_margin_min_ns=None,
            route_fragility_score=0.25,
            pathology_guess=Pathology.SHARED_FANOUT,
            pathology_confidence=0.9,
        )

        serialized = snapshot.to_dict()

        self.assertEqual(serialized["schema_version"], 1)
        self.assertEqual(serialized["design_scale"], "small")
        self.assertEqual(serialized["pathology_guess"], "shared_fanout")
        self.assertEqual(serialized["contest"]["clock_name"], "clk_fpl26contest")
        self.assertEqual(serialized["critical_region_clb_site_headroom"], 0.35)
        self.assertEqual(serialized["max_hot_net_fanout"], 180)
        self.assertEqual(serialized["max_shared_net_path_count"], 3)
        self.assertEqual(serialized["max_shared_cell_path_count"], 2)
        self.assertEqual(serialized["fanout_cluster_score_max"], 0.9)
        self.assertEqual(serialized["block_endpoint_mix"], {"dsp": 0.5, "bram": 0.5})
        self.assertIsNone(serialized["hold_margin_min_ns"])


if __name__ == "__main__":
    unittest.main()
