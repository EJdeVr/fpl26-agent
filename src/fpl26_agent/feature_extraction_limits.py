from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


class FeatureExtractionLimitError(ValueError):
    """Raised when a feature-extraction count exceeds production policy."""


@dataclass(frozen=True)
class FeatureExtractionLimitSpec:
    policy_name: str
    hard_max: int
    purpose: str
    minimum: int = 1


FEATURE_EXTRACTION_LIMIT_POLICY_ID = "feature_extraction_count_hard_max_v1"
FEATURE_EXTRACTION_LIMIT_POLICY = (
    "Oversized feature-extraction count values fail fast. No silent clamping is "
    "performed; any future clamp path must record requested, effective, and "
    "hard_max values in LLM-facing evidence."
)

_LIMIT_SPECS: dict[str, FeatureExtractionLimitSpec] = {
    "max_paths": FeatureExtractionLimitSpec(
        policy_name="max_paths",
        hard_max=512,
        purpose="Vivado setup timing path export count",
    ),
    "nworst": FeatureExtractionLimitSpec(
        policy_name="nworst",
        hard_max=64,
        purpose="Vivado get_timing_paths nworst breadth",
    ),
    "top_k_candidate_groups": FeatureExtractionLimitSpec(
        policy_name="top_k_candidate_groups",
        hard_max=8,
        purpose="Candidate path groups emitted for validation and enrichment",
    ),
    "selector_validation_max_paths": FeatureExtractionLimitSpec(
        policy_name="selector_validation_max_paths",
        hard_max=64,
        purpose="Per-selector Vivado setup validation path count",
    ),
    "selector_validation_nworst": FeatureExtractionLimitSpec(
        policy_name="selector_validation_nworst",
        hard_max=64,
        purpose="Per-selector Vivado validation nworst breadth",
    ),
    "path_group_validation_max_paths": FeatureExtractionLimitSpec(
        policy_name="path_group_validation_max_paths",
        hard_max=64,
        purpose="Per-generated-path-group Vivado report_timing path count",
    ),
    "path_group_validation_nworst": FeatureExtractionLimitSpec(
        policy_name="path_group_validation_nworst",
        hard_max=64,
        purpose="Per-generated-path-group Vivado report_timing nworst breadth",
    ),
    "critical_path_count": FeatureExtractionLimitSpec(
        policy_name="critical_path_count",
        hard_max=512,
        purpose="Runtime contest critical-path collection count",
    ),
    "path_group_seed_pool_size": FeatureExtractionLimitSpec(
        policy_name="path_group_seed_pool_size",
        hard_max=512,
        purpose="Path-group creation failing setup seed-pool size",
    ),
    "path_group_seed_pool_nworst": FeatureExtractionLimitSpec(
        policy_name="path_group_seed_pool_nworst",
        hard_max=512,
        purpose="Path-group creation failing seed-pool nworst breadth",
    ),
    "timing_path_max_ordered_pins": FeatureExtractionLimitSpec(
        policy_name="timing_path_max_ordered_pins",
        hard_max=4096,
        purpose="Per-path Vivado ordered pin evidence emitted to feature extraction",
    ),
    "timing_path_max_ordered_cells": FeatureExtractionLimitSpec(
        policy_name="timing_path_max_ordered_cells",
        hard_max=4096,
        purpose="Per-path Vivado ordered cell evidence emitted to feature extraction",
    ),
    "timing_path_max_branch_records": FeatureExtractionLimitSpec(
        policy_name="timing_path_max_branch_records",
        hard_max=4096,
        purpose="Per-path Vivado branch/net evidence emitted to feature extraction",
    ),
    "timing_path_branch_pair_scan_limit": FeatureExtractionLimitSpec(
        policy_name="timing_path_branch_pair_scan_limit",
        hard_max=4096,
        purpose="Per-path Vivado inter-cell branch-pair scans before net resolution",
    ),
    "timing_path_segment_fallback_limit": FeatureExtractionLimitSpec(
        policy_name="timing_path_segment_fallback_limit",
        hard_max=1024,
        purpose="Per-path Vivado get_nets -segments fallback attempts",
        minimum=0,
    ),
    "rw_mapping_max_representative_paths_per_group": FeatureExtractionLimitSpec(
        policy_name="rw_mapping_max_representative_paths_per_group",
        hard_max=512,
        purpose="RapidWright mapping representative Vivado paths sent per candidate group",
    ),
    "rw_mapping_max_ordered_pins_per_group": FeatureExtractionLimitSpec(
        policy_name="rw_mapping_max_ordered_pins_per_group",
        hard_max=8192,
        purpose="RapidWright mapping ordered pin names sent per candidate group",
    ),
    "rw_mapping_max_ordered_cells_per_group": FeatureExtractionLimitSpec(
        policy_name="rw_mapping_max_ordered_cells_per_group",
        hard_max=8192,
        purpose="RapidWright mapping ordered cell names sent per candidate group",
    ),
    "rw_mapping_max_ordered_nets_per_group": FeatureExtractionLimitSpec(
        policy_name="rw_mapping_max_ordered_nets_per_group",
        hard_max=8192,
        purpose="RapidWright mapping ordered net names sent per candidate group",
    ),
    "rw_mapping_max_route_branch_observations_per_group": FeatureExtractionLimitSpec(
        policy_name="rw_mapping_max_route_branch_observations_per_group",
        hard_max=8192,
        purpose="RapidWright mapping route branch observations sent per candidate group",
    ),
    "rw_route_branch_candidate_evaluation_limit": FeatureExtractionLimitSpec(
        policy_name="rw_route_branch_candidate_evaluation_limit",
        hard_max=8192,
        purpose=(
            "RapidWright route branch candidates selected for expensive route "
            "evidence evaluation per candidate group"
        ),
    ),
    "rw_max_emitted_route_branches_per_group": FeatureExtractionLimitSpec(
        policy_name="rw_max_emitted_route_branches_per_group",
        hard_max=512,
        purpose="RapidWright route branch evidence objects emitted per candidate group",
    ),
    "rw_route_branch_diagnostic_emit_limit": FeatureExtractionLimitSpec(
        policy_name="rw_route_branch_diagnostic_emit_limit",
        hard_max=8192,
        purpose="Route-branch diagnostic records emitted per candidate group",
    ),
    "rw_max_net_pips_for_branch_geometry": FeatureExtractionLimitSpec(
        policy_name="rw_max_net_pips_for_branch_geometry",
        hard_max=131072,
        purpose=(
            "Maximum routed PIPs in a net before RapidWright branch geometry "
            "uses bounded direct-distance fallback"
        ),
    ),
    "rw_max_branch_walk_pips": FeatureExtractionLimitSpec(
        policy_name="rw_max_branch_walk_pips",
        hard_max=65536,
        purpose=(
            "Maximum PIPs walked while tracing one RapidWright route branch "
            "before bounded direct-distance fallback"
        ),
    ),
    "rw_hot_net_evaluation_limit": FeatureExtractionLimitSpec(
        policy_name="rw_hot_net_evaluation_limit",
        hard_max=8192,
        purpose=(
            "RapidWright high-fanout net candidates selected for sink geometry "
            "evaluation per candidate group"
        ),
    ),
    "rw_max_emitted_hot_nets_per_group": FeatureExtractionLimitSpec(
        policy_name="rw_max_emitted_hot_nets_per_group",
        hard_max=512,
        purpose="RapidWright hot-net fanout evidence objects emitted per candidate group",
    ),
    "rw_max_hot_net_sink_pins": FeatureExtractionLimitSpec(
        policy_name="rw_max_hot_net_sink_pins",
        hard_max=65536,
        purpose=(
            "Maximum sink pins inspected for sampled RapidWright hot-net load "
            "geometry per evaluated net"
        ),
    ),
    "rw_fanout_diagnostic_emit_limit": FeatureExtractionLimitSpec(
        policy_name="rw_fanout_diagnostic_emit_limit",
        hard_max=8192,
        purpose="Fanout diagnostic records emitted per candidate group",
    ),
    "global_fanout_top_net_limit": FeatureExtractionLimitSpec(
        policy_name="global_fanout_top_net_limit",
        hard_max=1024,
        purpose="Hot-net summaries emitted in global fanout context",
    ),
    "rw_route_pressure_window_width_tiles": FeatureExtractionLimitSpec(
        policy_name="rw_route_pressure_window_width_tiles",
        hard_max=256,
        purpose="RapidWright route-pressure sliding window width in tiles",
    ),
    "rw_route_pressure_window_height_tiles": FeatureExtractionLimitSpec(
        policy_name="rw_route_pressure_window_height_tiles",
        hard_max=256,
        purpose="RapidWright route-pressure sliding window height in tiles",
    ),
    "rw_max_route_pressure_regions": FeatureExtractionLimitSpec(
        policy_name="rw_max_route_pressure_regions",
        hard_max=1024,
        purpose="Global RapidWright route-pressure regions emitted to final evidence",
    ),
    "rw_max_overlap_regions_per_group": FeatureExtractionLimitSpec(
        policy_name="rw_max_overlap_regions_per_group",
        hard_max=1024,
        purpose="Vivado congestion and RapidWright pressure overlap regions emitted per candidate group",
    ),
    "rw_clb_headroom_expansion_tiles": FeatureExtractionLimitSpec(
        policy_name="rw_clb_headroom_expansion_tiles",
        hard_max=128,
        purpose="Placement-headroom bbox expansion radius around candidate-group cells",
        minimum=0,
    ),
    "vivado_congestion_max_areas": FeatureExtractionLimitSpec(
        policy_name="vivado_congestion_max_areas",
        hard_max=1024,
        purpose="Vivado congestion areas emitted from parsed report_design_analysis output",
    ),
    "cross_group_max_shared_nets": FeatureExtractionLimitSpec(
        policy_name="cross_group_max_shared_nets",
        hard_max=1024,
        purpose="Shared net names emitted per cross-group relationship",
    ),
    "cross_group_max_diagnostic_net_samples": FeatureExtractionLimitSpec(
        policy_name="cross_group_max_diagnostic_net_samples",
        hard_max=1024,
        purpose="Shared-net diagnostic samples emitted per cross-group relationship",
    ),
    "optimization_blocker_pblock_sample_limit": FeatureExtractionLimitSpec(
        policy_name="optimization_blocker_pblock_sample_limit",
        hard_max=1024,
        purpose="Pblock names emitted in the global optimization-blocker summary",
    ),
    "derived_evidence_flag_trigger_sample_limit": FeatureExtractionLimitSpec(
        policy_name="derived_evidence_flag_trigger_sample_limit",
        hard_max=1024,
        purpose="Per-flag trigger evidence samples emitted in derived-evidence diagnostics",
    ),
}

_METADATA_POLICY_NAMES: dict[str, str] = {
    "max_paths": "max_paths",
    "nworst": "nworst",
    "top_k_candidate_groups": "top_k_candidate_groups",
    "selector_validation_max_paths": "selector_validation_max_paths",
    "selector_validation_nworst": "selector_validation_nworst",
    "path_group_validation_max_paths": "path_group_validation_max_paths",
    "path_group_validation_nworst": "path_group_validation_nworst",
    "runtime_critical_path_count": "critical_path_count",
    "path_group_seed_pool_size": "path_group_seed_pool_size",
    "path_group_seed_pool_nworst": "path_group_seed_pool_nworst",
    "timing_path_max_ordered_pins": "timing_path_max_ordered_pins",
    "timing_path_max_ordered_cells": "timing_path_max_ordered_cells",
    "timing_path_max_branch_records": "timing_path_max_branch_records",
    "timing_path_branch_pair_scan_limit": "timing_path_branch_pair_scan_limit",
    "timing_path_segment_fallback_limit": "timing_path_segment_fallback_limit",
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
    "vivado_congestion_max_areas": "vivado_congestion_max_areas",
    "cross_group_max_shared_nets": "cross_group_max_shared_nets",
    "cross_group_max_diagnostic_net_samples": (
        "cross_group_max_diagnostic_net_samples"
    ),
    "optimization_blocker_pblock_sample_limit": (
        "optimization_blocker_pblock_sample_limit"
    ),
    "derived_evidence_flag_trigger_sample_limit": (
        "derived_evidence_flag_trigger_sample_limit"
    ),
}

FEATURE_EXTRACTION_LIMIT_METADATA_KEYS: tuple[str, ...] = tuple(
    _METADATA_POLICY_NAMES.keys()
)


def feature_extraction_limit_hard_max(policy_name: str) -> int:
    return _limit_spec(policy_name).hard_max


def feature_extraction_limit_hard_maxes() -> dict[str, int]:
    return {name: spec.hard_max for name, spec in _LIMIT_SPECS.items()}


def validate_feature_extraction_limit(
    value: Any,
    field_name: str,
    *,
    policy_name: str | None = None,
    exception_type: type[Exception] = FeatureExtractionLimitError,
) -> int:
    """Validate one user-facing feature-extraction count against hard maxima."""

    spec = _limit_spec(policy_name or field_name)
    if not isinstance(value, int) or isinstance(value, bool):
        raise exception_type(
            f"{field_name} must be an integer; production hard maximum is "
            f"{spec.hard_max}"
        )
    if value < spec.minimum:
        minimum_label = "positive" if spec.minimum == 1 else f">= {spec.minimum}"
        raise exception_type(
            f"{field_name} must be {minimum_label}; requested value {value}, "
            f"production hard maximum {spec.hard_max}"
        )
    if value > spec.hard_max:
        raise exception_type(
            f"{field_name} requested value {value} exceeds production hard "
            f"maximum {spec.hard_max}"
        )
    return value


def feature_extraction_limits_metadata(
    values: Mapping[str, Any],
    *,
    source: str,
) -> dict[str, Any]:
    """Return deterministic LLM-facing requested/effective/hard-limit evidence."""

    limits: dict[str, dict[str, Any]] = {}
    for metadata_name in FEATURE_EXTRACTION_LIMIT_METADATA_KEYS:
        policy_name = _METADATA_POLICY_NAMES[metadata_name]
        spec = _limit_spec(policy_name)
        raw_value = values.get(metadata_name)
        if raw_value is None:
            limits[metadata_name] = {
                "requested": None,
                "effective": None,
                "hard_max": spec.hard_max,
                "clamped": False,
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
            "hard_max": spec.hard_max,
            "clamped": False,
            "status": "within_hard_limit",
            "purpose": spec.purpose,
        }
    return {
        "source": source,
        "policy_id": FEATURE_EXTRACTION_LIMIT_POLICY_ID,
        "status": "within_hard_limits",
        "policy": FEATURE_EXTRACTION_LIMIT_POLICY,
        "limits": limits,
    }


def _limit_spec(policy_name: str) -> FeatureExtractionLimitSpec:
    try:
        return _LIMIT_SPECS[policy_name]
    except KeyError as exc:
        raise FeatureExtractionLimitError(
            f"Unknown feature extraction limit policy field: {policy_name}"
        ) from exc
