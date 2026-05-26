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
    "timing_path_anchor_search_limit": FeatureExtractionLimitSpec(
        policy_name="timing_path_anchor_search_limit",
        hard_max=4096,
        purpose="Per-path bounded head/tail search for selector-critical branch anchors",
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
    "timing_path_max_ordered_pins": "timing_path_max_ordered_pins",
    "timing_path_max_ordered_cells": "timing_path_max_ordered_cells",
    "timing_path_max_branch_records": "timing_path_max_branch_records",
    "timing_path_branch_pair_scan_limit": "timing_path_branch_pair_scan_limit",
    "timing_path_segment_fallback_limit": "timing_path_segment_fallback_limit",
    "timing_path_anchor_search_limit": "timing_path_anchor_search_limit",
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
