from __future__ import annotations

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
        Pathology.BLOCK_ENDPOINT: _block_endpoint_score(snapshot),
        Pathology.CLOCK_SENSITIVE: _clock_sensitive_score(snapshot, thresholds),
    }
    ranked = sorted(
        scores.items(),
        key=lambda item: (item[1], -PATHOLOGY_PRIORITY.index(item[0])),
        reverse=True,
    )
    best_pathology, best_score = ranked[0]
    if best_score <= thresholds.weak_pathology_confidence_max:
        return Pathology.MIXED, round(best_score, 6)
    second_score = ranked[1][1] if len(ranked) > 1 else 0.0
    margin = best_score - second_score
    tie_margin = max(0.05, (1.0 - thresholds.weak_pathology_confidence_max) / 2.0)
    if margin <= tie_margin:
        ambiguity_confidence = max(0.0, margin / tie_margin)
        return (
            Pathology.MIXED,
            round(ambiguity_confidence * thresholds.weak_pathology_confidence_max, 6),
        )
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
        return 0.75
    return _ratio_score(hold_margin, thresholds.strong_hold_margin_ns_min)


def _ratio_score(value: float | int, threshold: float | int) -> float:
    if threshold <= 0:
        return 1.0 if value > 0 else 0.0
    return min(1.0, max(0.0, float(value) / float(threshold)))
