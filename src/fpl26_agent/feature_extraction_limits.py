from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


class FeatureExtractionLimitError(ValueError):
    """Raised when a feature-extraction count value is malformed."""


@dataclass(frozen=True)
class FeatureExtractionCountSpec:
    policy_name: str
    purpose: str
    minimum: int = 1


FEATURE_EXTRACTION_LIMIT_POLICY_ID = "feature_extraction_configured_counts_v2"
FEATURE_EXTRACTION_LIMIT_POLICY = (
    "Feature-extraction count values come directly from configuration. The "
    "runtime validates integer shape and minimum values only; it does not apply "
    "hidden hard maxima or silently clamp requested counts."
)

_COUNT_SPECS: dict[str, FeatureExtractionCountSpec] = {
    "max_paths": FeatureExtractionCountSpec(
        policy_name="max_paths",
        purpose="Legacy feature extraction path-count configuration value",
    ),
    "nworst": FeatureExtractionCountSpec(
        policy_name="nworst",
        purpose="Legacy feature extraction nworst configuration value",
    ),
    "top_k_candidate_groups": FeatureExtractionCountSpec(
        policy_name="top_k_candidate_groups",
        purpose="Candidate path groups emitted for validation and enrichment",
    ),
    "critical_path_count": FeatureExtractionCountSpec(
        policy_name="critical_path_count",
        purpose="Runtime contest critical-path collection count",
    ),
    "path_group_seed_pool_size": FeatureExtractionCountSpec(
        policy_name="path_group_seed_pool_size",
        purpose="Path-group creation setup seed-pool size",
    ),
    "path_group_seed_pool_nworst": FeatureExtractionCountSpec(
        policy_name="path_group_seed_pool_nworst",
        purpose="Path-group creation setup seed-pool nworst breadth",
    ),
    "path_group_seed_pool_fallback_size": FeatureExtractionCountSpec(
        policy_name="path_group_seed_pool_fallback_size",
        purpose="Fallback setup seed-pool size after unique-pins timeout",
    ),
    "path_group_seed_pool_fallback_nworst": FeatureExtractionCountSpec(
        policy_name="path_group_seed_pool_fallback_nworst",
        purpose="Fallback setup seed-pool nworst breadth after unique-pins timeout",
    ),
    "timing_path_max_ordered_pins": FeatureExtractionCountSpec(
        policy_name="timing_path_max_ordered_pins",
        purpose="Per-path Vivado ordered pin evidence emitted to feature extraction",
    ),
    "rw_mapping_max_representative_paths_per_group": FeatureExtractionCountSpec(
        policy_name="rw_mapping_max_representative_paths_per_group",
        purpose="RapidWright mapping representative Vivado paths sent per candidate group",
    ),
    "rw_mapping_max_ordered_pins_per_group": FeatureExtractionCountSpec(
        policy_name="rw_mapping_max_ordered_pins_per_group",
        purpose="RapidWright mapping ordered pin names sent per candidate group",
    ),
    "rw_mapping_max_ordered_cells_per_group": FeatureExtractionCountSpec(
        policy_name="rw_mapping_max_ordered_cells_per_group",
        purpose="RapidWright mapping ordered cell names sent per candidate group",
    ),
    "rw_mapping_max_ordered_nets_per_group": FeatureExtractionCountSpec(
        policy_name="rw_mapping_max_ordered_nets_per_group",
        purpose="RapidWright mapping ordered net names sent per candidate group",
    ),
    "rw_mapping_max_route_branch_observations_per_group": FeatureExtractionCountSpec(
        policy_name="rw_mapping_max_route_branch_observations_per_group",
        purpose="RapidWright mapping route branch observations sent per candidate group",
    ),
    "rw_route_branch_candidate_evaluation_limit": FeatureExtractionCountSpec(
        policy_name="rw_route_branch_candidate_evaluation_limit",
        purpose=(
            "RapidWright route branch candidates selected for expensive route "
            "evidence evaluation per candidate group"
        ),
    ),
    "rw_max_emitted_route_branches_per_group": FeatureExtractionCountSpec(
        policy_name="rw_max_emitted_route_branches_per_group",
        purpose="RapidWright route branch evidence objects emitted per candidate group",
    ),
    "rw_route_branch_diagnostic_emit_limit": FeatureExtractionCountSpec(
        policy_name="rw_route_branch_diagnostic_emit_limit",
        purpose="Route-branch diagnostic records emitted per candidate group",
    ),
    "rw_max_net_pips_for_branch_geometry": FeatureExtractionCountSpec(
        policy_name="rw_max_net_pips_for_branch_geometry",
        purpose=(
            "Maximum routed PIPs in a net before RapidWright branch geometry "
            "uses bounded direct-distance fallback"
        ),
    ),
    "rw_max_branch_walk_pips": FeatureExtractionCountSpec(
        policy_name="rw_max_branch_walk_pips",
        purpose=(
            "Maximum PIPs walked while tracing one RapidWright route branch "
            "before bounded direct-distance fallback"
        ),
    ),
    "rw_hot_net_evaluation_limit": FeatureExtractionCountSpec(
        policy_name="rw_hot_net_evaluation_limit",
        purpose="RapidWright high-fanout net candidates selected for sink geometry evaluation",
    ),
    "rw_max_emitted_hot_nets_per_group": FeatureExtractionCountSpec(
        policy_name="rw_max_emitted_hot_nets_per_group",
        purpose="RapidWright hot-net fanout evidence objects emitted per candidate group",
    ),
    "rw_max_hot_net_sink_pins": FeatureExtractionCountSpec(
        policy_name="rw_max_hot_net_sink_pins",
        purpose="Maximum sink pins inspected for sampled RapidWright hot-net load geometry",
    ),
    "rw_fanout_diagnostic_emit_limit": FeatureExtractionCountSpec(
        policy_name="rw_fanout_diagnostic_emit_limit",
        purpose="Fanout diagnostic records emitted per candidate group",
    ),
    "global_fanout_top_net_limit": FeatureExtractionCountSpec(
        policy_name="global_fanout_top_net_limit",
        purpose="Hot-net summaries emitted in global fanout context",
    ),
    "rw_route_pressure_window_width_tiles": FeatureExtractionCountSpec(
        policy_name="rw_route_pressure_window_width_tiles",
        purpose="RapidWright route-pressure sliding window width in tiles",
    ),
    "rw_route_pressure_window_height_tiles": FeatureExtractionCountSpec(
        policy_name="rw_route_pressure_window_height_tiles",
        purpose="RapidWright route-pressure sliding window height in tiles",
    ),
    "rw_max_route_pressure_regions": FeatureExtractionCountSpec(
        policy_name="rw_max_route_pressure_regions",
        purpose="Global RapidWright route-pressure regions emitted to final evidence",
    ),
    "rw_max_overlap_regions_per_group": FeatureExtractionCountSpec(
        policy_name="rw_max_overlap_regions_per_group",
        purpose="RapidWright pressure overlap regions emitted per candidate group",
    ),
    "rw_clb_headroom_expansion_tiles": FeatureExtractionCountSpec(
        policy_name="rw_clb_headroom_expansion_tiles",
        purpose="Placement-headroom bbox expansion radius around candidate-group cells",
        minimum=0,
    ),
    "cross_group_max_shared_nets": FeatureExtractionCountSpec(
        policy_name="cross_group_max_shared_nets",
        purpose="Shared net names emitted per cross-group relationship",
    ),
    "cross_group_max_diagnostic_net_samples": FeatureExtractionCountSpec(
        policy_name="cross_group_max_diagnostic_net_samples",
        purpose="Shared-net diagnostic samples emitted per cross-group relationship",
    ),
    "derived_evidence_flag_trigger_sample_limit": FeatureExtractionCountSpec(
        policy_name="derived_evidence_flag_trigger_sample_limit",
        purpose="Per-flag trigger evidence samples emitted in derived-evidence diagnostics",
    ),
}

_METADATA_POLICY_NAMES: dict[str, str] = {
    "max_paths": "max_paths",
    "nworst": "nworst",
    "top_k_candidate_groups": "top_k_candidate_groups",
    "runtime_critical_path_count": "critical_path_count",
    "path_group_seed_pool_size": "path_group_seed_pool_size",
    "path_group_seed_pool_nworst": "path_group_seed_pool_nworst",
    "path_group_seed_pool_fallback_size": "path_group_seed_pool_fallback_size",
    "path_group_seed_pool_fallback_nworst": "path_group_seed_pool_fallback_nworst",
    "timing_path_max_ordered_pins": "timing_path_max_ordered_pins",
    "rw_mapping_max_representative_paths_per_group": (
        "rw_mapping_max_representative_paths_per_group"
    ),
    "rw_mapping_max_ordered_pins_per_group": "rw_mapping_max_ordered_pins_per_group",
    "rw_mapping_max_ordered_cells_per_group": "rw_mapping_max_ordered_cells_per_group",
    "rw_mapping_max_ordered_nets_per_group": "rw_mapping_max_ordered_nets_per_group",
    "rw_mapping_max_route_branch_observations_per_group": (
        "rw_mapping_max_route_branch_observations_per_group"
    ),
    "rw_route_branch_candidate_evaluation_limit": (
        "rw_route_branch_candidate_evaluation_limit"
    ),
    "rw_max_emitted_route_branches_per_group": (
        "rw_max_emitted_route_branches_per_group"
    ),
    "rw_route_branch_diagnostic_emit_limit": "rw_route_branch_diagnostic_emit_limit",
    "rw_max_net_pips_for_branch_geometry": "rw_max_net_pips_for_branch_geometry",
    "rw_max_branch_walk_pips": "rw_max_branch_walk_pips",
    "rw_hot_net_evaluation_limit": "rw_hot_net_evaluation_limit",
    "rw_max_emitted_hot_nets_per_group": "rw_max_emitted_hot_nets_per_group",
    "rw_max_hot_net_sink_pins": "rw_max_hot_net_sink_pins",
    "rw_fanout_diagnostic_emit_limit": "rw_fanout_diagnostic_emit_limit",
    "global_fanout_top_net_limit": "global_fanout_top_net_limit",
    "rw_route_pressure_window_width_tiles": "rw_route_pressure_window_width_tiles",
    "rw_route_pressure_window_height_tiles": "rw_route_pressure_window_height_tiles",
    "rw_max_route_pressure_regions": "rw_max_route_pressure_regions",
    "rw_max_overlap_regions_per_group": "rw_max_overlap_regions_per_group",
    "rw_clb_headroom_expansion_tiles": "rw_clb_headroom_expansion_tiles",
    "cross_group_max_shared_nets": "cross_group_max_shared_nets",
    "cross_group_max_diagnostic_net_samples": (
        "cross_group_max_diagnostic_net_samples"
    ),
    "derived_evidence_flag_trigger_sample_limit": (
        "derived_evidence_flag_trigger_sample_limit"
    ),
}

FEATURE_EXTRACTION_LIMIT_METADATA_KEYS: tuple[str, ...] = tuple(
    _METADATA_POLICY_NAMES.keys()
)


def validate_feature_extraction_limit(
    value: Any,
    field_name: str,
    *,
    policy_name: str | None = None,
    exception_type: type[Exception] = FeatureExtractionLimitError,
) -> int:
    """Validate one feature-extraction count without applying hidden maxima."""

    spec = _count_spec(policy_name or field_name)
    if not isinstance(value, int) or isinstance(value, bool):
        raise exception_type(f"{field_name} must be an integer")
    if value < spec.minimum:
        minimum_label = "positive" if spec.minimum == 1 else f">= {spec.minimum}"
        raise exception_type(
            f"{field_name} must be {minimum_label}; requested value {value}"
        )
    return value


def feature_extraction_limits_metadata(
    values: Mapping[str, Any],
    *,
    source: str,
) -> dict[str, Any]:
    """Return deterministic evidence for configured feature-extraction counts."""

    limits: dict[str, dict[str, Any]] = {}
    for metadata_name in FEATURE_EXTRACTION_LIMIT_METADATA_KEYS:
        policy_name = _METADATA_POLICY_NAMES[metadata_name]
        spec = _count_spec(policy_name)
        raw_value = values.get(metadata_name)
        if raw_value is None:
            limits[metadata_name] = {
                "requested": None,
                "effective": None,
                "status": "not_applicable",
                "purpose": spec.purpose,
            }
            continue
        effective = validate_feature_extraction_limit(
            raw_value,
            metadata_name,
            policy_name=policy_name,
        )
        limits[metadata_name] = {
            "requested": effective,
            "effective": effective,
            "status": "configured_value",
            "purpose": spec.purpose,
        }
    return {
        "source": source,
        "policy_id": FEATURE_EXTRACTION_LIMIT_POLICY_ID,
        "status": "configured_values",
        "policy": FEATURE_EXTRACTION_LIMIT_POLICY,
        "limits": limits,
    }


def _count_spec(policy_name: str) -> FeatureExtractionCountSpec:
    try:
        return _COUNT_SPECS[policy_name]
    except KeyError as exc:
        raise FeatureExtractionLimitError(
            f"Unknown feature extraction count policy field: {policy_name}"
        ) from exc
