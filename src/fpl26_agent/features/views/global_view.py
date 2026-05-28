from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from fpl26_agent.features.views.common import (
    copy_json_like,
    mapping,
    mapping_or_empty,
    project_mapping_fields,
    snapshot_payload,
    string,
)


LLM_GLOBAL_CONTEXT_SCHEMA_VERSION = "llm_physopt_global_context_v3"

_PRESSURE_REGION_TABLE_COLUMNS = (
    "id",
    "xmin",
    "xmax",
    "ymin",
    "ymax",
    "used_pips",
    "unique_nets",
)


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

    physical_pressure = _project_physical_pressure(
        global_context.get("physical_pressure")
    )
    if physical_pressure:
        projected["physical_pressure"] = physical_pressure

    projected["vivado_congestion_summary"] = _project_vivado_congestion_summary(
        global_context.get("vivado_congestion_summary")
    )
    projected["rapidwright_routing_pressure_summary"] = (
        _project_rapidwright_pressure_summary(
            global_context.get("rapidwright_routing_pressure_summary")
        )
    )
    projected["optimization_blockers"] = _project_global_blockers(
        global_context.get("optimization_blockers")
    )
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


def _project_physical_pressure(value: Any) -> dict[str, Any]:
    pressure = mapping_or_empty(value)
    utilization = mapping_or_empty(pressure.get("utilization"))
    projected_utilization = {
        key: copy_json_like(value)
        for key, value in utilization.items()
        if key != "source"
    }
    return {"utilization": projected_utilization} if projected_utilization else {}


def _project_vivado_congestion_summary(value: Any) -> dict[str, Any]:
    congestion = mapping_or_empty(value)
    return {
        "num_reported_congestion_areas": copy_json_like(
            congestion.get("num_reported_congestion_areas", 0)
        ),
        "max_congestion_level": copy_json_like(
            congestion.get("max_congestion_level", 0)
        ),
    }


def _project_rapidwright_pressure_summary(value: Any) -> dict[str, Any]:
    pressure = mapping_or_empty(value)
    projected: dict[str, Any] = {}
    if "window_size_tiles" in pressure:
        projected["window_size_tiles"] = copy_json_like(pressure["window_size_tiles"])
    regions = pressure.get("top_pressure_regions")
    rows: list[list[Any]] = []
    if isinstance(regions, Sequence) and not isinstance(regions, (str, bytes, bytearray)):
        for region in regions:
            if not isinstance(region, Mapping):
                continue
            row = _pressure_region_table_row(region)
            if row:
                rows.append(row)
    projected["pressure_region_table"] = {
        "columns": list(_PRESSURE_REGION_TABLE_COLUMNS),
        "rows": rows,
    }
    return projected


def _pressure_region_table_row(region: Mapping[str, Any]) -> list[Any]:
    region_id = region.get("region_id")
    bbox = region.get("bbox_tiles")
    if not isinstance(region_id, str) or not isinstance(bbox, Mapping):
        return []
    required_bbox_fields = ("xmin", "xmax", "ymin", "ymax")
    if any(field not in bbox for field in required_bbox_fields):
        return []
    return [
        region_id,
        copy_json_like(bbox["xmin"]),
        copy_json_like(bbox["xmax"]),
        copy_json_like(bbox["ymin"]),
        copy_json_like(bbox["ymax"]),
        copy_json_like(region.get("used_pips_in_window", 0)),
        copy_json_like(region.get("unique_nets_crossing_window", 0)),
    ]


def _project_global_blockers(value: Any) -> dict[str, Any]:
    blockers = mapping_or_empty(value)
    aliases = {
        "bel_fixed_cells": ("bel_fixed_cells", "bel_fixed_cells_in_candidate_groups"),
        "dont_touch_cells": ("dont_touch_cells", "dont_touch_cells_in_candidate_groups"),
        "loc_fixed_cells": ("loc_fixed_cells", "loc_fixed_cells_in_candidate_groups"),
        "lock_pins_luts": ("lock_pins_luts", "lock_pins_luts_in_candidate_groups"),
        "mark_debug_nets": ("mark_debug_nets", "mark_debug_nets_in_candidate_groups"),
    }
    projected: dict[str, Any] = {}
    for output_field, candidates in aliases.items():
        projected[output_field] = copy_json_like(
            _first_present(blockers, candidates, default=0)
        )
    return projected


def _first_present(
    mapping: Mapping[str, Any],
    fields: Sequence[str],
    *,
    default: Any,
) -> Any:
    for field in fields:
        if field in mapping:
            return mapping[field]
    return default
