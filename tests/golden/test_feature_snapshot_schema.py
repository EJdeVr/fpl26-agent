from __future__ import annotations

from dataclasses import replace
import unittest

from jsonschema import Draft202012Validator

from fpl26_agent.config import repo_root
from fpl26_agent.features.snapshot import validate_feature_snapshot
from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.types import DesignScale, FeatureSnapshot, Pathology
from fpl26_agent.utils.json_io import read_json


class FeatureSnapshotSchemaTests(unittest.TestCase):
    def test_feature_snapshot_validates_against_schema(self) -> None:
        schema = read_json(repo_root() / "schemas" / "feature_snapshot.schema.json")
        validator = Draft202012Validator(schema)
        snapshot = feature_snapshot_fixture()

        validator.validate(snapshot.to_dict())

    def test_feature_snapshot_finite_guard_rejects_final_numeric_field(self) -> None:
        snapshot = replace(feature_snapshot_fixture(), pathology_confidence=float("inf"))

        with self.assertRaisesRegex(ValueError, "pathology_confidence.*finite"):
            validate_feature_snapshot(snapshot)

    def test_feature_snapshot_finite_guard_rejects_nested_contest_field(self) -> None:
        snapshot = replace(
            feature_snapshot_fixture(),
            contest=ContestClockMetrics(
                clock_name="clk_fpl26contest",
                period_ns=float("nan"),
                wns_ns=-0.25,
                fmax_mhz=235.294118,
                path_group="clk_fpl26contest",
            ),
        )

        with self.assertRaisesRegex(ValueError, "contest\\.period_ns.*finite"):
            validate_feature_snapshot(snapshot)

    def test_feature_snapshot_finite_guard_preserves_nullable_hold_margin(self) -> None:
        snapshot = replace(feature_snapshot_fixture(), hold_margin_min_ns=None)

        validate_feature_snapshot(snapshot)

    def test_schema_rejects_invalid_pathology(self) -> None:
        schema = read_json(repo_root() / "schemas" / "feature_snapshot.schema.json")
        validator = Draft202012Validator(schema)
        invalid = {
            "schema_version": 1,
            "benchmark_id": "fixture",
            "design_scale": "small",
            "lut_count": 1,
            "ff_count": 1,
            "dsp_count": 0,
            "bram_count": 0,
            "uram_count": 0,
            "contest": {
                "clock_name": "clk_fpl26contest",
                "period_ns": 4.0,
                "wns_ns": -0.25,
                "fmax_mhz": 235.294118,
                "path_group": "clk_fpl26contest",
            },
            "net_delay_fraction_top20_mean": 0.5,
            "logic_delay_fraction_top20_mean": 0.5,
            "shared_net_count_top20": 0,
            "shared_cell_count_top20": 0,
            "max_shared_net_path_count": 0,
            "max_shared_cell_path_count": 0,
            "max_detour_ratio": 1.0,
            "mean_detour_ratio_top10": 1.0,
            "path_spread_tiles_mean": 1.0,
            "path_spread_tiles_max": 1.0,
            "critical_region_clb_site_headroom": 0.0,
            "fanout_hot_net_count": 0,
            "max_hot_net_fanout": 0,
            "fanout_cluster_score": 0.0,
            "fanout_cluster_score_max": 0.0,
            "congestion_score": 0.0,
            "clock_region_span_mean": 0.0,
            "hard_block_crossing_score": 0.0,
            "block_endpoint_mix": {},
            "hold_margin_min_ns": None,
            "route_fragility_score": 0.0,
            "pathology_guess": "too_specific",
            "pathology_confidence": 0.5,
        }

        errors = list(validator.iter_errors(invalid))

        self.assertTrue(any("too_specific" in error.message for error in errors))

    def test_schema_rejects_retired_lut_endpoint_mix_key(self) -> None:
        schema = read_json(repo_root() / "schemas" / "feature_snapshot.schema.json")
        validator = Draft202012Validator(schema)
        invalid = feature_snapshot_fixture().to_dict()
        invalid["block_endpoint_mix"] = {"lut": 1.0}

        errors = list(validator.iter_errors(invalid))

        self.assertTrue(any("lut" in error.message for error in errors))

    def test_schema_rejects_out_of_range_fanout_cluster_score(self) -> None:
        schema = read_json(repo_root() / "schemas" / "feature_snapshot.schema.json")
        validator = Draft202012Validator(schema)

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
                    invalid = feature_snapshot_fixture().to_dict()
                    invalid[field] = value

                    errors = list(validator.iter_errors(invalid))

                    self.assertTrue(any(field in ".".join(error.path) for error in errors))


def feature_snapshot_fixture() -> FeatureSnapshot:
    return FeatureSnapshot(
        benchmark_id="fixture",
        design_scale=DesignScale.MEDIUM,
        lut_count=1000,
        ff_count=2000,
        dsp_count=3,
        bram_count=4,
        uram_count=0,
        contest=ContestClockMetrics(
            clock_name="clk_fpl26contest",
            period_ns=4.0,
            wns_ns=-0.25,
            fmax_mhz=235.294118,
            path_group="clk_fpl26contest",
        ),
        net_delay_fraction_top20_mean=0.65,
        logic_delay_fraction_top20_mean=0.35,
        shared_net_count_top20=5,
        shared_cell_count_top20=2,
        max_shared_net_path_count=4,
        max_shared_cell_path_count=2,
        max_detour_ratio=2.4,
        mean_detour_ratio_top10=1.7,
        path_spread_tiles_mean=40.0,
        path_spread_tiles_max=90.0,
        critical_region_clb_site_headroom=0.35,
        fanout_hot_net_count=6,
        max_hot_net_fanout=240,
        fanout_cluster_score=0.75,
        fanout_cluster_score_max=0.9,
        congestion_score=0.4,
        clock_region_span_mean=2.0,
        hard_block_crossing_score=0.3,
        block_endpoint_mix={"clb": 0.7, "dsp": 0.3},
        hold_margin_min_ns=0.12,
        route_fragility_score=0.2,
        pathology_guess=Pathology.DETOUR_DOMINATED,
        pathology_confidence=0.86,
    )


if __name__ == "__main__":
    unittest.main()
