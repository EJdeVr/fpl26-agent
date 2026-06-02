from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from fpl26_agent.features.views.common import (
    copy_json_like,
    mapping,
    project_mapping_fields,
    snapshot_payload,
)


LLM_GLOBAL_CONTEXT_SCHEMA_VERSION = "llm_physopt_global_context_v6"


def build_global_feature_view(
    snapshot_or_global_context: Mapping[str, Any] | Any,
    *,
    benchmark_id: str | None = None,
    design_size: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Project the compact once-per-design global feature view."""

    del benchmark_id
    payload = snapshot_payload(snapshot_or_global_context)
    if "global_context" in payload:
        global_context = mapping(payload.get("global_context"), "global_context")
    else:
        global_context = mapping(payload, "global_context")
    return _project_global_context(
        global_context,
        design_size=design_size,
    )


def _project_global_context(
    global_context: Mapping[str, Any],
    *,
    design_size: Mapping[str, Any] | None,
) -> dict[str, Any]:
    projected: dict[str, Any] = {}
    analysis_scope = project_mapping_fields(
        global_context.get("analysis_scope"),
        (
            "implementation_state",
            "single_clock_domain_only",
        ),
    )
    if "implementation_state" in analysis_scope:
        projected["implementation_state"] = analysis_scope["implementation_state"]

    clocking = _project_clocking(
        global_context.get("analysis_scope"),
        global_context.get("baseline_timing"),
    )
    if clocking:
        projected["clocking"] = clocking

    timing = _project_timing(global_context.get("baseline_timing"))
    if timing:
        projected["timing"] = timing
    if design_size is not None:
        projected["design_size"] = _project_design_size(design_size)

    return projected


def _project_clocking(analysis_scope_value: Any, baseline_timing_value: Any) -> dict[str, Any]:
    analysis_scope = project_mapping_fields(
        analysis_scope_value,
        ("target_clock", "single_clock_domain_only"),
    )
    baseline_timing = project_mapping_fields(baseline_timing_value, ("clock_period_ns",))
    clocking = {}
    if "target_clock" in analysis_scope:
        clocking["target_clock"] = analysis_scope["target_clock"]
    if "clock_period_ns" in baseline_timing:
        clocking["clock_period_ns"] = baseline_timing["clock_period_ns"]
    if "single_clock_domain_only" in analysis_scope:
        clocking["single_clock_domain_only"] = analysis_scope[
            "single_clock_domain_only"
        ]
    return clocking


def _project_timing(value: Any) -> dict[str, Any]:
    baseline_timing = project_mapping_fields(value, ("setup", "hold"))
    timing = {}
    if "setup" in baseline_timing:
        timing["setup"] = baseline_timing["setup"]
    if "hold" in baseline_timing:
        timing["hold"] = baseline_timing["hold"]
    return timing


def _project_design_size(value: Mapping[str, Any]) -> dict[str, Any]:
    design_size = mapping(value, "design_size")
    projected = project_mapping_fields(
        design_size,
        ("cell_count", "net_count", "used", "utilization_fraction"),
    )
    return copy_json_like(projected)
