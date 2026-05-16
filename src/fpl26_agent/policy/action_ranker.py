from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Iterable

from fpl26_agent.config import PolicyThresholds
from fpl26_agent.policy.action_catalog import P4_VALIDATION_NOOP
from fpl26_agent.policy.rules import ActionAdmission
from fpl26_agent.types import ActionId, FeatureSnapshot, Pathology


RISK_ORDER = {"low": 0, "medium": 1, "high": 2}


@dataclass(frozen=True)
class RankedAction:
    admission: ActionAdmission
    score: float
    rank: int

    @property
    def action_id(self) -> str:
        return self.admission.action_id

    def to_dict(self) -> dict[str, object]:
        data = self.admission.to_dict()
        data["score"] = self.score
        data["rank"] = self.rank
        return data


def rank_actions(
    *,
    admissions: Iterable[ActionAdmission],
    snapshot: FeatureSnapshot,
    thresholds: PolicyThresholds,
    include_blocked: bool = False,
) -> tuple[RankedAction, ...]:
    candidates = [
        admission
        for admission in admissions
        if include_blocked or admission.executable
    ]
    ordered = sorted(
        candidates,
        key=lambda admission: (
            -_score(
                admission.action_id,
                snapshot,
                thresholds,
                action_params=admission.entry.params,
            ),
            RISK_ORDER.get(admission.entry.estimated_risk, 99),
            admission.entry.estimated_runtime_sec,
            admission.action_id,
        ),
    )
    return tuple(
        RankedAction(
            admission=admission,
            score=round(
                _score(
                    admission.action_id,
                    snapshot,
                    thresholds,
                    action_params=admission.entry.params,
                ),
                6,
            ),
            rank=index,
        )
        for index, admission in enumerate(ordered, start=1)
    )


def select_best_action(ranked: Iterable[RankedAction]) -> RankedAction | None:
    for action in ranked:
        if action.admission.executable:
            return action
    return None


def _score(
    action_id: str,
    snapshot: FeatureSnapshot,
    thresholds: PolicyThresholds,
    *,
    action_params: Mapping[str, object] | None = None,
) -> float:
    if action_id == P4_VALIDATION_NOOP:
        return 0.0
    if action_id == ActionId.PHYSOPT_EXPLORE.value:
        return _routing_score(snapshot, thresholds)
    if action_id == ActionId.PHYSOPT_RUNTIME.value:
        return _routing_score(snapshot, thresholds)
    if action_id == ActionId.REROUTE_HOT_BRANCH.value:
        return _detour_score(snapshot, thresholds)
    if action_id == ActionId.REROUTE_SHARED_SUBPATH.value:
        return _shared_subpath_score(snapshot, thresholds)
    if action_id in {
        ActionId.REPLICATE_CLUSTERED_SMALL.value,
        ActionId.REPLICATE_CLUSTERED_MEDIUM.value,
    }:
        return _fanout_score(snapshot, thresholds)
    if action_id in {
        ActionId.MOVE_DETOUR_GUIDED.value,
        ActionId.MOVE_DETOUR_GUIDED_FENCE_AWARE.value,
    }:
        return _detour_move_score(
            action_id,
            snapshot,
            thresholds,
            action_params=action_params or {},
        )
    if action_id in {
        ActionId.BLOCKREG_DSP.value,
        ActionId.BLOCKREG_BRAM.value,
        ActionId.BLOCKREG_URAM.value,
    }:
        return _block_endpoint_score(snapshot)
    if action_id == ActionId.PBLOCK_LOCAL_REPACK.value:
        return _spread_score(snapshot, thresholds)
    if action_id in {
        ActionId.CLOCKOPT_ONCE.value,
        ActionId.TIGHTEN_CLOCK_BOOTSTRAP.value,
    }:
        return _clock_sensitive_score(snapshot, thresholds)
    return 0.0


def _routing_score(snapshot: FeatureSnapshot, thresholds: PolicyThresholds) -> float:
    return _ratio(
        snapshot.net_delay_fraction_top20_mean,
        thresholds.routing_dominated_net_delay_fraction_min,
    )


def _detour_score(snapshot: FeatureSnapshot, thresholds: PolicyThresholds) -> float:
    peak = _ratio(snapshot.max_detour_ratio, thresholds.detour_ratio_min)
    mean = _ratio(snapshot.mean_detour_ratio_top10, max(1.0, thresholds.detour_ratio_min))
    return (peak + mean) / 2.0


def _detour_move_score(
    action_id: str,
    snapshot: FeatureSnapshot,
    thresholds: PolicyThresholds,
    *,
    action_params: Mapping[str, object],
) -> float:
    min_detour_ratio = _detour_move_min_ratio(action_params, thresholds)
    peak = _ratio(snapshot.max_detour_ratio, min_detour_ratio)
    mean = _ratio(snapshot.mean_detour_ratio_top10, max(1.0, min_detour_ratio))
    detour = (peak + mean) / 2.0
    headroom = max(0.0, min(float(snapshot.critical_region_clb_site_headroom), 1.0))
    fragility = max(0.0, min(float(snapshot.route_fragility_score), 1.0))
    hold_margin = max(0.0, float(snapshot.hold_margin_min_ns or 0.0))
    hold = _ratio(hold_margin, thresholds.strong_hold_margin_ns_min)
    spread = _ratio(snapshot.path_spread_tiles_mean, thresholds.moderate_spread_tiles_mean_max)
    clock_risk = max(0.0, float(snapshot.clock_region_span_mean) - 1.0) * 0.05
    hard_block_risk = max(0.0, float(snapshot.hard_block_crossing_score)) * 0.5
    risk_penalty = clock_risk + hard_block_risk
    if action_id == ActionId.MOVE_DETOUR_GUIDED_FENCE_AWARE.value:
        return (
            (detour * 0.55)
            + (fragility * 0.20)
            + (spread * 0.15)
            + (headroom * 0.10)
            - (risk_penalty * 0.75)
        )
    return (
        (detour * 0.65)
        + (headroom * 0.20)
        + (hold * 0.10)
        + (fragility * 0.05)
        - risk_penalty
    )


def _detour_move_min_ratio(
    action_params: Mapping[str, object],
    thresholds: PolicyThresholds,
) -> float:
    raw = action_params.get("min_detour_ratio")
    if isinstance(raw, (int, float)) and not isinstance(raw, bool) and raw > 0:
        return float(raw)
    return thresholds.detour_ratio_min


def _shared_subpath_score(snapshot: FeatureSnapshot, thresholds: PolicyThresholds) -> float:
    shared = _ratio(snapshot.shared_net_count_top20, thresholds.shared_net_count_top20_min)
    dominance = _ratio(
        snapshot.max_shared_net_path_count,
        max(1, thresholds.shared_net_count_top20_min),
    )
    return (shared + dominance) / 2.0


def _fanout_score(snapshot: FeatureSnapshot, thresholds: PolicyThresholds) -> float:
    cluster = _ratio(snapshot.fanout_cluster_score_max, thresholds.fanout_cluster_score_min)
    hot_count = _ratio(snapshot.fanout_hot_net_count, max(1, thresholds.shared_net_count_top20_min))
    shared = _ratio(snapshot.shared_net_count_top20, thresholds.shared_net_count_top20_min)
    return (cluster + hot_count + shared) / 3.0


def _block_endpoint_score(snapshot: FeatureSnapshot) -> float:
    if snapshot.pathology_guess != Pathology.BLOCK_ENDPOINT:
        return 0.0
    return min(
        1.0,
        max(
            snapshot.block_endpoint_mix.get("dsp", 0.0),
            snapshot.block_endpoint_mix.get("bram", 0.0),
            snapshot.block_endpoint_mix.get("uram", 0.0),
        ),
    )


def _spread_score(snapshot: FeatureSnapshot, thresholds: PolicyThresholds) -> float:
    return _ratio(
        snapshot.path_spread_tiles_mean,
        thresholds.moderate_spread_tiles_mean_max,
    )


def _clock_sensitive_score(snapshot: FeatureSnapshot, thresholds: PolicyThresholds) -> float:
    if abs(snapshot.contest.wns_ns) > thresholds.near_zero_wns_abs_ns_max:
        return 0.0
    hold_margin = snapshot.hold_margin_min_ns or 0.0
    return _ratio(hold_margin, thresholds.strong_hold_margin_ns_min)


def _ratio(value: float | int, threshold: float | int) -> float:
    if threshold <= 0:
        return 1.0 if value > 0 else 0.0
    return max(0.0, float(value) / float(threshold))
