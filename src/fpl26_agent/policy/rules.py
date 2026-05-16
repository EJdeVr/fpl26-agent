from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass

from fpl26_agent.config import PolicyThresholds
from fpl26_agent.policy.action_catalog import (
    P4_VALIDATION_NOOP,
    ActionCatalogEntry,
    ImplementationStatus,
    build_action_catalog,
)
from fpl26_agent.types import ActionId, EquivalenceMode, FeatureSnapshot, Pathology


ADMITTED = "admitted"
BLOCKED = "blocked"
CLOCKOPT_BLOCKED_UNTIL_P10 = "clockopt_blocked_until_p10"
MISSING_EQUIVALENCE_DECLARATION = "missing_equivalence_declaration"
PHASE_NOT_AVAILABLE = "phase_not_available"
IMPLEMENTATION_NOT_AVAILABLE = "implementation_not_available"
P4_SCAFFOLD_RESERVED = "p4_scaffold_status_reserved"
PLACEHOLDER_ALREADY_FAILED = "placeholder_already_failed"
FEATURE_NOT_RELEVANT = "feature_not_relevant"


@dataclass(frozen=True)
class ActionAdmission:
    entry: ActionCatalogEntry
    status: str
    executable: bool
    block_reason: str | None
    feature_reason: str

    @property
    def action_id(self) -> str:
        return self.entry.action_id

    def to_dict(self) -> dict[str, object]:
        return {
            "action_id": self.entry.action_id,
            "action_params": dict(self.entry.params),
            "estimated_runtime_sec": self.entry.estimated_runtime_sec,
            "estimated_risk": self.entry.estimated_risk,
            "equivalence_mode": self.entry.required_equivalence_mode.value,
            "implementation_phase": self.entry.implementation_phase,
            "implementation_status": self.entry.implementation_status.value,
            "admission_status": self.status,
            "executable": self.executable,
            "block_reason": self.block_reason,
            "feature_reason": self.feature_reason,
            "scaffold_only": self.entry.scaffold_only,
        }


def admit_actions(
    *,
    snapshot: FeatureSnapshot,
    thresholds: PolicyThresholds,
    catalog: Iterable[ActionCatalogEntry] | None = None,
    current_phase: int = 4,
    failed_action_ids: Collection[str] = (),
) -> tuple[ActionAdmission, ...]:
    entries = tuple(catalog) if catalog is not None else build_action_catalog()
    return tuple(
        admit_action(
            entry=entry,
            snapshot=snapshot,
            thresholds=thresholds,
            current_phase=current_phase,
            failed_action_ids=failed_action_ids,
        )
        for entry in entries
    )


def admit_action(
    *,
    entry: ActionCatalogEntry,
    snapshot: FeatureSnapshot,
    thresholds: PolicyThresholds,
    current_phase: int = 4,
    failed_action_ids: Collection[str] = (),
) -> ActionAdmission:
    feature_reason = _feature_reason_for_action(
        entry.action_id,
        snapshot,
        thresholds,
        action_params=entry.params,
    )
    block_reason = _block_reason(
        entry=entry,
        current_phase=current_phase,
        failed_action_ids=failed_action_ids,
        feature_reason=feature_reason,
    )
    return ActionAdmission(
        entry=entry,
        status=ADMITTED if block_reason is None else BLOCKED,
        executable=block_reason is None,
        block_reason=block_reason,
        feature_reason=feature_reason,
    )


def feature_reason_for_action(
    action_id: str,
    snapshot: FeatureSnapshot,
    thresholds: PolicyThresholds,
) -> str:
    return _feature_reason_for_action(
        action_id,
        snapshot,
        thresholds,
        action_params={},
    )


def _feature_reason_for_action(
    action_id: str,
    snapshot: FeatureSnapshot,
    thresholds: PolicyThresholds,
    *,
    action_params: Mapping[str, object],
) -> str:
    if action_id == P4_VALIDATION_NOOP:
        return "p4_validation_scaffold"
    if action_id in {ActionId.PHYSOPT_RUNTIME.value, ActionId.PHYSOPT_EXPLORE.value}:
        return (
            "routing_dominated"
            if snapshot.net_delay_fraction_top20_mean
            >= thresholds.routing_dominated_net_delay_fraction_min
            else "routing_below_threshold"
        )
    if action_id == ActionId.REROUTE_HOT_BRANCH.value:
        if not _strong_hold_margin(snapshot, thresholds):
            return "hold_margin_below_threshold"
        return (
            "detour_dominated"
            if snapshot.max_detour_ratio >= thresholds.detour_ratio_min
            else "detour_below_threshold"
        )
    if action_id == ActionId.REROUTE_SHARED_SUBPATH.value:
        if not _strong_hold_margin(snapshot, thresholds):
            return "hold_margin_below_threshold"
        return (
            "shared_subpath"
            if snapshot.shared_net_count_top20 >= thresholds.shared_net_count_top20_min
            else "shared_subpath_below_threshold"
        )
    if action_id in {
        ActionId.REPLICATE_CLUSTERED_SMALL.value,
        ActionId.REPLICATE_CLUSTERED_MEDIUM.value,
    }:
        return _replication_feature_reason(snapshot, thresholds)
    if action_id in {
        ActionId.MOVE_DETOUR_GUIDED.value,
        ActionId.MOVE_DETOUR_GUIDED_FENCE_AWARE.value,
    }:
        return _detour_move_feature_reason(
            snapshot,
            thresholds,
            action_params=action_params,
        )
    if action_id in {
        ActionId.BLOCKREG_DSP.value,
        ActionId.BLOCKREG_BRAM.value,
        ActionId.BLOCKREG_URAM.value,
    }:
        return (
            "block_endpoint"
            if snapshot.pathology_guess == Pathology.BLOCK_ENDPOINT
            else "block_endpoint_not_dominant"
        )
    if action_id == ActionId.PBLOCK_LOCAL_REPACK.value:
        return (
            "spread_dominated"
            if snapshot.path_spread_tiles_mean
            >= thresholds.moderate_spread_tiles_mean_max
            else "spread_below_threshold"
        )
    if action_id in {
        ActionId.CLOCKOPT_ONCE.value,
        ActionId.TIGHTEN_CLOCK_BOOTSTRAP.value,
    }:
        return (
            "clock_sensitive"
            if abs(snapshot.contest.wns_ns) <= thresholds.near_zero_wns_abs_ns_max
            else "clock_not_near_zero"
        )
    return "unknown_action"


def _block_reason(
    *,
    entry: ActionCatalogEntry,
    current_phase: int,
    failed_action_ids: Collection[str],
    feature_reason: str,
) -> str | None:
    if entry.required_equivalence_mode == EquivalenceMode.NOT_RUN:
        return MISSING_EQUIVALENCE_DECLARATION
    if entry.action_id == ActionId.CLOCKOPT_ONCE.value and current_phase < 10:
        return CLOCKOPT_BLOCKED_UNTIL_P10
    if entry.implementation_phase > current_phase:
        return f"{PHASE_NOT_AVAILABLE}:P{entry.implementation_phase}"
    if entry.implementation_status == ImplementationStatus.NOT_IMPLEMENTED:
        return IMPLEMENTATION_NOT_AVAILABLE
    if entry.implementation_status == ImplementationStatus.P4_SCAFFOLD and not entry.scaffold_only:
        return P4_SCAFFOLD_RESERVED
    if entry.implementation_status == ImplementationStatus.IMPLEMENTED and entry.scaffold_only:
        return IMPLEMENTATION_NOT_AVAILABLE
    if (
        _feature_gates_implemented_action(entry.action_id)
        and _feature_reason_blocks_action(entry.action_id, feature_reason)
    ):
        return f"{FEATURE_NOT_RELEVANT}:{feature_reason}"
    if entry.action_id == P4_VALIDATION_NOOP and entry.action_id in failed_action_ids:
        return PLACEHOLDER_ALREADY_FAILED
    return None


def _feature_gates_implemented_action(action_id: str) -> bool:
    return action_id in {
        ActionId.PHYSOPT_RUNTIME.value,
        ActionId.PHYSOPT_EXPLORE.value,
        ActionId.REROUTE_HOT_BRANCH.value,
        ActionId.REROUTE_SHARED_SUBPATH.value,
        ActionId.REPLICATE_CLUSTERED_SMALL.value,
        ActionId.REPLICATE_CLUSTERED_MEDIUM.value,
        ActionId.MOVE_DETOUR_GUIDED.value,
        ActionId.MOVE_DETOUR_GUIDED_FENCE_AWARE.value,
    }


def _feature_reason_is_below_threshold(feature_reason: str) -> bool:
    return feature_reason.endswith("_below_threshold")


def _feature_reason_blocks_action(action_id: str, feature_reason: str) -> bool:
    if action_id in {
        ActionId.MOVE_DETOUR_GUIDED.value,
        ActionId.MOVE_DETOUR_GUIDED_FENCE_AWARE.value,
    }:
        return feature_reason != "detour_move"
    return _feature_reason_is_below_threshold(feature_reason)


def _detour_move_feature_reason(
    snapshot: FeatureSnapshot,
    thresholds: PolicyThresholds,
    *,
    action_params: Mapping[str, object],
) -> str:
    if snapshot.hold_margin_min_ns is None:
        return "detour_move_hold_margin_unavailable"
    if snapshot.hold_margin_min_ns < 0.0:
        return "detour_move_hold_margin_below_threshold"
    if snapshot.critical_region_clb_site_headroom <= 0.0:
        return "detour_move_clb_headroom_unavailable"
    if snapshot.route_fragility_score <= 0.0:
        return "detour_move_route_fragility_unavailable"
    if snapshot.hard_block_crossing_score > 0.0:
        return "detour_move_hard_block_crossing_risk"
    max_clock_region_span = max(1.0, thresholds.moderate_spread_tiles_mean_max / 50.0)
    if snapshot.clock_region_span_mean > max_clock_region_span:
        return "detour_move_clock_region_span_risk"
    min_detour_ratio = _detour_move_min_ratio(action_params, thresholds)
    return (
        "detour_move"
        if snapshot.max_detour_ratio >= min_detour_ratio
        else "detour_move_below_threshold"
    )


def _detour_move_min_ratio(
    action_params: Mapping[str, object],
    thresholds: PolicyThresholds,
) -> float:
    raw = action_params.get("min_detour_ratio")
    if isinstance(raw, (int, float)) and not isinstance(raw, bool) and raw > 0:
        return float(raw)
    return thresholds.detour_ratio_min


def _replication_feature_reason(
    snapshot: FeatureSnapshot,
    thresholds: PolicyThresholds,
) -> str:
    if snapshot.fanout_cluster_score_max >= thresholds.fanout_cluster_score_min:
        return "fanout_cluster"
    if snapshot.fanout_hot_net_count >= max(1, thresholds.shared_net_count_top20_min):
        return "hot_fanout"
    if (
        snapshot.shared_net_count_top20 >= thresholds.shared_net_count_top20_min
        and snapshot.max_shared_net_path_count >= 2
    ):
        return "shared_fanout"
    return "fanout_cluster_below_threshold"


def _strong_hold_margin(
    snapshot: FeatureSnapshot,
    thresholds: PolicyThresholds,
) -> bool:
    return (
        snapshot.hold_margin_min_ns is not None
        and snapshot.hold_margin_min_ns >= thresholds.strong_hold_margin_ns_min
    )
