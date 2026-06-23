from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from typing import Any


LLM_PROMPT_SCHEMA_VERSION = "llm_physopt_prompt_v1"


def available_group_ids_from_group_index(payload: Mapping[str, Any]) -> tuple[str, ...]:
    if not isinstance(payload, Mapping):
        raise ValueError("payload must be a mapping")
    groups = payload.get("candidate_path_groups")
    if not isinstance(groups, Sequence) or isinstance(groups, (str, bytes, bytearray)):
        return ()

    sortable: list[tuple[float, int, str]] = []
    ordered: list[tuple[int, str]] = []
    saw_rank = False
    for index, item in enumerate(groups):
        if not isinstance(item, Mapping):
            continue
        group_id = _first_group_id(item)
        if group_id is None:
            continue
        rank = item.get("criticality_rank")
        if _is_number(rank):
            sortable.append((float(rank), index, group_id))
            saw_rank = True
        else:
            ordered.append((index, group_id))
    if saw_rank:
        ranked_ids = [group_id for _, _, group_id in sorted(sortable)]
        unranked_ids = [group_id for _, group_id in ordered]
        return tuple(ranked_ids + unranked_ids)
    return tuple(group_id for _, group_id in ordered)


def format_json_block(payload: Mapping[str, Any] | Sequence[Any] | None) -> str:
    return json_block(payload)


def json_block(payload: Any, *, sort_keys: bool = False) -> str:
    try:
        return json.dumps(
            _order_prompt_json_payload(payload),
            indent=2,
            sort_keys=sort_keys,
            ensure_ascii=True,
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise ValueError("payload is not JSON serializable") from exc


def sanitize_prompt_payload(
    value: Any,
    *,
    preserve_params: bool = False,
    drop_path_count: bool = False,
    drop_utilization_fraction: bool = False,
) -> Any:
    if value is None:
        return None
    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        for key, item in value.items():
            text_key = str(key)
            if text_key in _DROP_PROMPT_PAYLOAD_KEYS:
                continue
            if text_key == "params" and not preserve_params:
                continue
            if drop_path_count and text_key == "path_count":
                continue
            if drop_utilization_fraction and text_key == "utilization_fraction":
                continue
            result[text_key] = sanitize_prompt_payload(
                item,
                preserve_params=preserve_params,
                drop_path_count=drop_path_count,
                drop_utilization_fraction=drop_utilization_fraction,
            )
        return result
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [
            sanitize_prompt_payload(
                item,
                preserve_params=preserve_params,
                drop_path_count=drop_path_count,
                drop_utilization_fraction=drop_utilization_fraction,
            )
            for item in value
        ]
    return value


def _order_prompt_json_payload(value: Any) -> Any:
    if isinstance(value, Mapping):
        ordered: dict[str, Any] = {}
        normalized = {str(key): item for key, item in value.items()}
        text_keys = list(normalized.keys())
        text_key_set = set(text_keys)
        priority: tuple[str, ...] = ()
        for required_keys, candidate_order in _PROMPT_JSON_SIGNATURE_ORDERS:
            if required_keys.issubset(text_key_set):
                priority = candidate_order
                break
        ordered_keys: list[str] = []
        for key in (*priority, *_PROMPT_JSON_GENERAL_ORDER):
            if key in text_key_set and key not in ordered_keys:
                ordered_keys.append(key)
        ordered_keys.extend(sorted(key for key in text_keys if key not in ordered_keys))
        for key in ordered_keys:
            ordered[key] = _order_prompt_json_payload(normalized[key])
        return ordered
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [_order_prompt_json_payload(item) for item in value]
    return value


def _first_group_id(payload: Mapping[str, Any]) -> str | None:
    for key in ("candidate_group_id", "group_id", "id"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _is_number(value: object) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, int | float)
        and math.isfinite(float(value))
    )


_PROMPT_JSON_SIGNATURE_ORDERS: tuple[tuple[frozenset[str], tuple[str, ...]], ...] = (
    (
        frozenset(("reference_group_id", "relationships")),
        ("reference_group_id", "relationships"),
    ),
    (
        frozenset(("candidate_group_id", "candidate_group_wns_ns")),
        (
            "candidate_group_id",
            "candidate_group_wns_ns",
            "candidate_group_best_slack_ns",
            "candidate_group_path_count",
            "candidate_group_endpoint_midpoint_xy",
            "candidate_group_cell_bbox_tiles",
            "shared_pip_count",
            "shared_tile_count",
            "candidate_pip_fraction",
            "reference_pip_fraction",
        ),
    ),
    (
        frozenset(("candidate_group_id", "group_timing")),
        (
            "candidate_group_id",
            "worst_path",
            "worst_path_structure",
            "worst_path_geometry",
            "worst_path_routing",
            "group",
            "group_timing",
            "group_geometry",
            "group_routing",
        ),
    ),
    (
        frozenset(("cell_type_counts", "hard_block_counts_on_path")),
        (
            "cell_type_counts",
            "longest_lut_chain",
            "longest_carry_chain",
            "hard_block_counts_on_path",
            "startpoint_cell_type",
            "endpoint_cell_type",
        ),
    ),
    (
        frozenset(("lut", "ff", "carry", "dsp", "bram", "uram", "srl", "muxf", "other")),
        ("lut", "ff", "carry", "dsp", "bram", "uram", "srl", "muxf", "other"),
    ),
    (
        frozenset(("bram", "clb", "dsp", "uram")),
        ("bram", "clb", "dsp", "uram"),
    ),
    (
        frozenset(("dsp", "bram", "uram")),
        ("dsp", "bram", "uram"),
    ),
    (
        frozenset(("covered_seed_count", "from_count", "to_count")),
        (
            "covered_seed_count",
            "from_count",
            "group_width",
            "to_count",
            "top_source_path_fraction",
            "top_endpoint_path_fraction",
        ),
    ),
    (
        frozenset(("worst_slack_ns", "best_slack_ns")),
        (
            "worst_slack_ns",
            "best_slack_ns",
            "median_slack_ns",
            "tns_ns",
            "path_count",
            "failing_path_count",
            "logic_levels",
            "logic_delay_percent",
            "net_delay_percent",
            "setup_clock_skew_ns",
            "hold_slack_min_ns",
        ),
    ),
    (
        frozenset(("slack_ns", "datapath_delay_ns")),
        (
            "slack_ns",
            "requirement_ns",
            "datapath_delay_ns",
            "logic_delay_ns",
            "net_delay_ns",
            "logic_delay_percent",
            "net_delay_percent",
            "logic_levels",
            "setup_clock_skew_ns",
            "hold_slack_min_ns",
        ),
    ),
    (
        frozenset(("fanout", "branch_count", "detour_ratio")),
        (
            "fanout",
            "critical_net_reuse",
            "branch_count",
            "detour_ratio",
            "routed_length_tiles",
            "route_tile_count",
            "route_pip_count",
        ),
    ),
    (
        frozenset(("top_net_path_fraction", "top_net_fanout")),
        (
            "top_net_path_fraction",
            "top_net_fanout",
            "top_net_load_bbox_tiles",
            "top_net_load_spread_tiles",
        ),
    ),
    (
        frozenset(("along_launch_to_capture_fraction", "perpendicular_offset_tiles")),
        (
            "along_launch_to_capture_fraction",
            "perpendicular_offset_tiles",
            "sink_side_cell_fraction",
            "source_side_cell_fraction",
        ),
    ),
    (
        frozenset(("launch_data_pin_xy", "endpoint_midpoint_xy")),
        (
            "launch_data_pin_xy",
            "capture_data_pin_centroid_xy",
            "capture_data_pin_spread_tiles",
            "capture_endpoint_pin_count",
            "endpoint_midpoint_xy",
            "source_to_capture_centroid_distance_tiles",
            "cell_bbox_tiles",
            "logic_placement_balance",
            "interior_logic_centroid_xy",
            "hard_block_endpoint_mix",
        ),
    ),
    (
        frozenset(("xmin", "xmax", "ymin", "ymax")),
        ("xmin", "xmax", "ymin", "ymax", "area_tiles2"),
    ),
    (
        frozenset(("min_x", "max_x", "min_y", "max_y")),
        ("min_x", "max_x", "min_y", "max_y", "area_tiles2"),
    ),
    (
        frozenset(("candidate_group_id", "route_utilization_bbox_tiles")),
        (
            "candidate_group_id",
            "route_utilization_bbox_tiles",
            "routing_pip_utilization",
            "sliding_window_pip_utilization",
        ),
    ),
)

_PROMPT_JSON_GENERAL_ORDER: tuple[str, ...] = (
    "candidate_group_id",
    "kind",
    "group_id",
    "reference_group_id",
    "iteration",
    "action_id",
    "outcome",
    "params",
    "full_controller_loop_runtime_sec",
    "recipe_runtime_sec",
    "directive",
    "options",
    "target",
    "mode",
    "group_ids",
    "rationale",
    "debug",
    "remaining_seconds",
    "previous_action_runtimes",
    "previous_attempts",
    "global_before",
    "global_after",
    "temporary_setup_wns_target_ns",
    "temporary_setup_wns_target_effective_ns",
    "temporary_clock_worst_slack_after_ns",
    "delta_fmax_mhz",
    "delta_worst_slack_ns",
    "rejection_reason",
    "post_action_note",
    "custom_followup_result",
    "detour_move_apply_summary",
    "critical_region_summary",
    "pre_action_worst_fingerprint",
    "post_action_worst_fingerprint",
    "worst_path",
    "worst_path_structure",
    "worst_path_geometry",
    "worst_path_routing",
    "group",
    "group_timing",
    "group_geometry",
    "group_routing",
    "clocking",
    "implementation_state",
    "timing",
    "design_size",
    "setup",
    "hold",
    "wns_ns",
    "worst_slack_ns",
    "best_slack_ns",
    "median_slack_ns",
    "tns_ns",
    "fmax_mhz",
    "num_failing_endpoints",
    "path_count",
    "failing_path_count",
    "logic_levels",
    "logic_delay_percent",
    "net_delay_percent",
    "setup_clock_skew_ns",
    "hold_slack_min_ns",
    "cell_type_counts",
    "longest_lut_chain",
    "longest_carry_chain",
    "hard_block_counts_on_path",
    "startpoint_cell_type",
    "endpoint_cell_type",
    "endpoint_midpoint_xy",
    "launch_data_pin_xy",
    "capture_data_pin_centroid_xy",
    "capture_endpoint_pin_count",
    "capture_data_pin_spread_tiles",
    "cell_bbox_tiles",
    "xmin",
    "xmax",
    "ymin",
    "ymax",
    "min_x",
    "max_x",
    "min_y",
    "max_y",
    "area_tiles2",
    "interior_logic_centroid_xy",
    "logic_placement_balance",
    "source_to_capture_centroid_distance_tiles",
    "hard_block_endpoint_mix",
    "top_source_path_fraction",
    "top_endpoint_path_fraction",
    "fanout",
    "critical_net_reuse",
    "top_net_path_fraction",
    "top_net_fanout",
    "top_net_load_bbox_tiles",
    "top_net_load_spread_tiles",
    "max_branch_fanout",
    "branch_count",
    "detour_ratio",
    "routed_length_tiles",
    "route_tile_count",
    "route_pip_count",
    "route_utilization_bbox_tiles",
    "routing_pip_utilization",
    "sliding_window_pip_utilization",
    "relationships",
    "candidate_group_wns_ns",
    "candidate_group_best_slack_ns",
    "candidate_group_path_count",
    "candidate_group_endpoint_midpoint_xy",
    "candidate_group_cell_bbox_tiles",
    "shared_pip_count",
    "shared_tile_count",
    "candidate_pip_fraction",
    "reference_pip_fraction",
    "max",
    "p90",
    "median",
    "min",
    "total",
    "available_pip_count",
    "used_pip_count",
    "used_pip_fraction",
    "unique_routed_net_count",
    "include_group_features",
    "include_route_pressure",
    "extra_feature_responses",
)

_DROP_PROMPT_PAYLOAD_KEYS = {
    "cache_status",
    "checkpoint",
    "checkpoint_path",
    "debug",
    "errors",
    "evidence_refs",
    "generated_tcl",
    "generated_tcl_text",
    "ok",
    "planned_action",
    "raw_tcl",
    "recipe_params",
    "request_kind",
    "schema_version",
    "seed_path_id",
    "target_label",
    "target_path_group_ids",
    "vivado_path_groups",
    "vivado_tcl",
}


__all__ = [
    "LLM_PROMPT_SCHEMA_VERSION",
    "available_group_ids_from_group_index",
    "format_json_block",
    "json_block",
    "sanitize_prompt_payload",
]
