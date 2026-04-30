from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from jsonschema import Draft202012Validator

from fpl26_agent.config import PolicyThresholds, repo_root
from fpl26_agent.features.baseline import build_baseline_features
from fpl26_agent.features.pathology_classifier import with_classification
from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.types import FeatureSnapshot, Pathology
from fpl26_agent.utils.json_io import read_json


def build_feature_snapshot(
    *,
    benchmark_id: str,
    contest: ContestClockMetrics,
    fast_gate: FastGateResult,
    worker_features: Mapping[str, Any],
    thresholds: PolicyThresholds,
    validate_schema: bool = True,
) -> FeatureSnapshot:
    baseline = build_baseline_features(
        benchmark_id=benchmark_id,
        contest=contest,
        worker_features=worker_features,
    )
    snapshot = FeatureSnapshot(
        benchmark_id=baseline.benchmark_id,
        design_scale=baseline.design_scale,
        lut_count=baseline.lut_count,
        ff_count=baseline.ff_count,
        dsp_count=baseline.dsp_count,
        bram_count=baseline.bram_count,
        uram_count=baseline.uram_count,
        contest=baseline.contest,
        net_delay_fraction_top20_mean=_number(worker_features, "net_delay_fraction_top20_mean"),
        logic_delay_fraction_top20_mean=_number(worker_features, "logic_delay_fraction_top20_mean"),
        shared_net_count_top20=_nonnegative_int(worker_features, "shared_net_count_top20"),
        shared_cell_count_top20=_nonnegative_int(worker_features, "shared_cell_count_top20"),
        max_detour_ratio=_number(worker_features, "max_detour_ratio"),
        mean_detour_ratio_top10=_number(worker_features, "mean_detour_ratio_top10"),
        path_spread_tiles_mean=_number(worker_features, "path_spread_tiles_mean"),
        path_spread_tiles_max=_number(worker_features, "path_spread_tiles_max"),
        fanout_hot_net_count=_nonnegative_int(worker_features, "fanout_hot_net_count"),
        fanout_cluster_score=_number(worker_features, "fanout_cluster_score"),
        congestion_score=_number(worker_features, "congestion_score"),
        clock_region_span_mean=_number(worker_features, "clock_region_span_mean"),
        hard_block_crossing_score=_number(worker_features, "hard_block_crossing_score"),
        block_endpoint_mix=_block_endpoint_mix(worker_features),
        hold_margin_min_ns=fast_gate.hold_pulse.hold_wns_ns,
        route_fragility_score=_number(worker_features, "route_fragility_score"),
        pathology_guess=Pathology.MIXED,
        pathology_confidence=0.0,
    )
    snapshot = with_classification(snapshot, thresholds)
    if validate_schema:
        validate_feature_snapshot(snapshot)
    return snapshot


def validate_feature_snapshot(snapshot: FeatureSnapshot) -> None:
    schema = read_json(repo_root() / "schemas" / "feature_snapshot.schema.json")
    Draft202012Validator(schema).validate(snapshot.to_dict())


def _nonnegative_int(mapping: Mapping[str, Any], key: str) -> int:
    value = mapping.get(key)
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ValueError(f"Feature field {key!r} must be a non-negative integer")
    return value


def _number(mapping: Mapping[str, Any], key: str) -> float:
    value = mapping.get(key)
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError(f"Feature field {key!r} must be a number")
    return float(value)


def _block_endpoint_mix(mapping: Mapping[str, Any]) -> Mapping[str, float]:
    value = mapping.get("block_endpoint_mix")
    if not isinstance(value, Mapping):
        raise ValueError("Feature field 'block_endpoint_mix' must be a mapping")
    result: dict[str, float] = {}
    for key, item in value.items():
        if not isinstance(key, str) or not key:
            raise ValueError("block_endpoint_mix keys must be non-empty strings")
        if not isinstance(item, (int, float)) or isinstance(item, bool) or item < 0:
            raise ValueError("block_endpoint_mix values must be non-negative numbers")
        result[key] = float(item)
    return result
