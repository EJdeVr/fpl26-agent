from __future__ import annotations

from dataclasses import replace

from fpl26_agent.config import PolicyThresholds
from fpl26_agent.types import FeatureSnapshot, Pathology


def classify_pathology(
    snapshot: FeatureSnapshot,
    thresholds: PolicyThresholds,
) -> tuple[Pathology, float]:
    scores = {
        Pathology.SHARED_FANOUT: _shared_fanout_score(snapshot, thresholds),
        Pathology.ROUTING_DOMINATED: _ratio_score(
            snapshot.net_delay_fraction_top20_mean,
            thresholds.routing_dominated_net_delay_fraction_min,
        ),
        Pathology.DETOUR_DOMINATED: _ratio_score(
            snapshot.max_detour_ratio,
            thresholds.detour_ratio_min,
        ),
        Pathology.SPREAD_DOMINATED: _ratio_score(
            snapshot.path_spread_tiles_mean,
            thresholds.moderate_spread_tiles_mean_max,
        ),
        Pathology.BLOCK_ENDPOINT: min(1.0, snapshot.hard_block_crossing_score),
        Pathology.CLOCK_SENSITIVE: _clock_sensitive_score(snapshot, thresholds),
    }
    best_pathology, best_score = max(scores.items(), key=lambda item: (item[1], item[0].value))
    if best_score <= thresholds.weak_pathology_confidence_max:
        return Pathology.MIXED, round(best_score, 6)
    return best_pathology, round(best_score, 6)


def with_classification(
    snapshot: FeatureSnapshot,
    thresholds: PolicyThresholds,
) -> FeatureSnapshot:
    pathology, confidence = classify_pathology(snapshot, thresholds)
    return replace(snapshot, pathology_guess=pathology, pathology_confidence=confidence)


def _shared_fanout_score(snapshot: FeatureSnapshot, thresholds: PolicyThresholds) -> float:
    shared_score = _ratio_score(
        snapshot.shared_net_count_top20,
        thresholds.shared_net_count_top20_min,
    )
    cluster_score = _ratio_score(
        snapshot.fanout_cluster_score,
        thresholds.fanout_cluster_score_min,
    )
    hot_net_score = 1.0 if snapshot.fanout_hot_net_count > 0 else 0.0
    return max(shared_score, min(cluster_score, hot_net_score))


def _clock_sensitive_score(snapshot: FeatureSnapshot, thresholds: PolicyThresholds) -> float:
    if abs(snapshot.contest.wns_ns) > thresholds.near_zero_wns_abs_ns_max:
        return 0.0
    hold_margin = snapshot.hold_margin_min_ns
    if hold_margin is None:
        return 0.75
    return _ratio_score(hold_margin, thresholds.strong_hold_margin_ns_min)


def _ratio_score(value: float | int, threshold: float | int) -> float:
    if threshold <= 0:
        return 1.0 if value > 0 else 0.0
    return min(1.0, max(0.0, float(value) / float(threshold)))
