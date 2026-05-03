from __future__ import annotations

import math
from dataclasses import replace

from fpl26_agent.config import PolicyThresholds
from fpl26_agent.types import FeatureSnapshot, Pathology

PATHOLOGY_PRIORITY = (
    Pathology.BLOCK_ENDPOINT,
    Pathology.CLOCK_SENSITIVE,
    Pathology.SHARED_FANOUT,
    Pathology.DETOUR_DOMINATED,
    Pathology.ROUTING_DOMINATED,
    Pathology.SPREAD_DOMINATED,
)

def classify_pathology(
    snapshot: FeatureSnapshot,
    thresholds: PolicyThresholds,
) -> tuple[Pathology, float]:
    scores = {
        Pathology.SHARED_FANOUT: _shared_fanout_score(snapshot, thresholds),
        Pathology.ROUTING_DOMINATED: _unbounded_ratio_score(
            snapshot.net_delay_fraction_top20_mean,
            thresholds.routing_dominated_net_delay_fraction_min,
        ),
        Pathology.DETOUR_DOMINATED: _detour_score(snapshot, thresholds),
        Pathology.SPREAD_DOMINATED: _spread_score(snapshot, thresholds),
        Pathology.BLOCK_ENDPOINT: _block_endpoint_score(snapshot),
        Pathology.CLOCK_SENSITIVE: _clock_sensitive_score(snapshot, thresholds),
    }
    ranked = sorted(
        scores.items(),
        key=lambda item: (item[1], -PATHOLOGY_PRIORITY.index(item[0])),
        reverse=True,
    )
    best_pathology, best_score = ranked[0]
    best_strength = _bounded_score(best_score)
    if best_strength <= thresholds.weak_pathology_confidence_max:
        return Pathology.MIXED, round(best_strength, 6)
    second_score = ranked[1][1] if len(ranked) > 1 else 0.0
    second_strength = _bounded_score(second_score)
    margin = best_score - second_score
    tie_margin = max(0.05, (1.0 - thresholds.weak_pathology_confidence_max) / 2.0)

    block_score = scores[Pathology.BLOCK_ENDPOINT]
    if (
        best_pathology is not Pathology.BLOCK_ENDPOINT
        and block_score >= 1.0
        and best_score - block_score <= tie_margin
    ):
        return Pathology.BLOCK_ENDPOINT, round(_bounded_score(block_score), 6)

    if second_strength > thresholds.weak_pathology_confidence_max and margin <= tie_margin:
        mixed_confidence = (best_strength + second_strength) / 2.0
        return Pathology.MIXED, round(_bounded_score(mixed_confidence), 6)
    confidence = _dominant_confidence(best_strength, margin, tie_margin)
    return best_pathology, round(confidence, 6)


def with_classification(
    snapshot: FeatureSnapshot,
    thresholds: PolicyThresholds,
) -> FeatureSnapshot:
    pathology, confidence = classify_pathology(snapshot, thresholds)
    return replace(snapshot, pathology_guess=pathology, pathology_confidence=confidence)


def _shared_fanout_score(snapshot: FeatureSnapshot, thresholds: PolicyThresholds) -> float:
    shared_score = _unbounded_ratio_score(
        snapshot.shared_net_count_top20,
        thresholds.shared_net_count_top20_min,
    )
    cluster_score = _unbounded_ratio_score(
        snapshot.fanout_cluster_score,
        thresholds.fanout_cluster_score_min,
    )
    hot_net_score = snapshot.fanout_hot_net_count / math.sqrt(
        max(1.0, float(thresholds.shared_net_count_top20_min))
    )
    return min(shared_score, max(cluster_score, hot_net_score))


def _block_endpoint_score(snapshot: FeatureSnapshot) -> float:
    return min(
        1.0,
        max(
            snapshot.block_endpoint_mix.get("dsp", 0.0),
            snapshot.block_endpoint_mix.get("bram", 0.0),
            snapshot.block_endpoint_mix.get("uram", 0.0),
        ),
    )


def _clock_sensitive_score(snapshot: FeatureSnapshot, thresholds: PolicyThresholds) -> float:
    if abs(snapshot.contest.wns_ns) > thresholds.near_zero_wns_abs_ns_max:
        return 0.0
    hold_margin = snapshot.hold_margin_min_ns
    if hold_margin is None:
        return 0.0
    return _unbounded_ratio_score(hold_margin, thresholds.strong_hold_margin_ns_min)


def _detour_score(snapshot: FeatureSnapshot, thresholds: PolicyThresholds) -> float:
    peak_score = _unbounded_ratio_score(
        snapshot.max_detour_ratio,
        thresholds.detour_ratio_min,
    )
    mean_scale = max(1.0, (float(thresholds.detour_ratio_min) + 1.0) / 2.0)
    mean_support = _bounded_score(
        _unbounded_ratio_score(snapshot.mean_detour_ratio_top10, mean_scale)
    )
    return peak_score * math.sqrt(mean_support)


def _spread_score(snapshot: FeatureSnapshot, thresholds: PolicyThresholds) -> float:
    tile_score = _unbounded_ratio_score(
        snapshot.path_spread_tiles_mean,
        thresholds.moderate_spread_tiles_mean_max,
    )
    clock_span_support = snapshot.clock_region_span_mean / math.sqrt(
        max(1.0, float(thresholds.moderate_spread_tiles_mean_max))
    )
    clock_span_boost = min(0.25, max(0.0, clock_span_support) * 0.25)
    if tile_score < 1.0:
        clock_span_boost *= tile_score
    return tile_score * (1.0 + clock_span_boost)


def _unbounded_ratio_score(value: float | int, threshold: float | int) -> float:
    if threshold <= 0:
        return 1.0 if value > 0 else 0.0
    return max(0.0, float(value) / float(threshold))


def _bounded_score(value: float) -> float:
    return min(1.0, max(0.0, value))


def _dominant_confidence(best_strength: float, margin: float, tie_margin: float) -> float:
    margin_scale = max(tie_margin * 2.0, 0.1)
    margin_strength = _bounded_score(margin / margin_scale)
    return _bounded_score((0.60 * best_strength) + (0.40 * margin_strength))
