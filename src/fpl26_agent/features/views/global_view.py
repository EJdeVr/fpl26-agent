from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from fpl26_agent.features.views.common import (
    copy_json_like,
    mapping,
    project_mapping_fields,
    snapshot_payload,
    string,
)


LLM_GLOBAL_CONTEXT_SCHEMA_VERSION = "llm_physopt_global_context_v4"


def build_global_feature_view(
    snapshot_or_global_context: Mapping[str, Any] | Any,
    *,
    benchmark_id: str | None = None,
) -> dict[str, Any]:
    """Project the compact once-per-design global feature view."""

    payload = snapshot_payload(snapshot_or_global_context)
    if "global_context" in payload:
        global_context = mapping(payload.get("global_context"), "global_context")
        resolved_benchmark_id = string(
            benchmark_id if benchmark_id is not None else payload.get("benchmark_id"),
            "benchmark_id",
        )
    else:
        global_context = mapping(payload, "global_context")
        resolved_benchmark_id = string(benchmark_id, "benchmark_id")
    return _project_global_context(
        global_context,
        benchmark_id=resolved_benchmark_id,
    )


def _project_global_context(
    global_context: Mapping[str, Any],
    *,
    benchmark_id: str,
) -> dict[str, Any]:
    projected: dict[str, Any] = {
        "schema_version": LLM_GLOBAL_CONTEXT_SCHEMA_VERSION,
        "benchmark_id": benchmark_id,
    }
    analysis_scope = project_mapping_fields(
        global_context.get("analysis_scope"),
        (
            "implementation_state",
            "target_clock",
            "single_clock_domain_only",
        ),
    )
    if analysis_scope:
        projected["analysis_scope"] = analysis_scope

    baseline_timing = _project_baseline_timing(global_context.get("baseline_timing"))
    if baseline_timing:
        projected["baseline_timing"] = baseline_timing
    critical_sample_distribution = _project_critical_sample_distribution(
        global_context.get("critical_sample_distribution")
    )
    if critical_sample_distribution:
        projected["critical_sample_distribution"] = critical_sample_distribution

    return projected


def _project_baseline_timing(value: Any) -> dict[str, Any]:
    return project_mapping_fields(
        value,
        (
            "clock_period_ns",
            "setup",
            "hold",
        ),
    )


def _project_critical_sample_distribution(value: Any) -> dict[str, Any]:
    return project_mapping_fields(
        value,
        (
            "sample_path_count",
            "setup_slack_ns",
            "net_delay_percent",
            "logic_delay_percent",
            "logic_levels",
            "clock_skew_ns",
        ),
    )

