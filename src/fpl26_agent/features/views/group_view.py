from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from math import isfinite
from statistics import median
from typing import Any

from fpl26_agent.features.views.common import (
    FeatureViewProjectionError,
    candidate_path_group_snapshot_payload,
    mapping,
    sequence,
    string,
)


GROUP_FEATURE_VIEW_SCHEMA_VERSION = "group_feature_view_v4"

_WORST_PATH_TIMING_FIELDS = (
    "slack_ns",
    "requirement_ns",
    "datapath_delay_ns",
    "logic_delay_ns",
    "net_delay_ns",
    "logic_delay_percent",
    "net_delay_percent",
    "logic_levels",
    "setup_clock_skew_ns",
)

_GEOMETRY_COORD_FIELDS = (
    "launch_data_pin_xy",
    "capture_data_pin_centroid_xy",
    "endpoint_midpoint_xy",
    "interior_logic_centroid_xy",
)

_GEOMETRY_SCALAR_FIELDS = (
    "source_to_capture_centroid_distance_tiles",
    "capture_data_pin_spread_tiles",
)

_LOGIC_PLACEMENT_BALANCE_FIELDS = (
    "along_launch_to_capture_fraction",
    "perpendicular_offset_tiles",
    "sink_side_cell_fraction",
    "source_side_cell_fraction",
)

_HARD_BLOCK_ENDPOINT_MIX_FIELDS = ("bram", "clb", "dsp", "uram")

_WORST_PATH_STRUCTURE_CELL_CATEGORIES = (
    "lut",
    "ff",
    "carry",
    "dsp",
    "bram",
    "uram",
    "srl",
    "muxf",
    "other",
)

_WORST_PATH_STRUCTURE_HARD_BLOCK_CATEGORIES = ("dsp", "bram", "uram")

_WORST_PATH_ROUTING_FIELDS = (
    "max_branch_fanout",
    "detour_ratio",
    "routed_length_tiles",
    "route_tile_count",
    "route_pip_count",
)

_GROUP_ROUTE_BRANCH_FIELDS = (
    "route_pip_count",
    "route_tile_count",
    "fanout",
    "detour_ratio",
    "routed_length_tiles",
)


def build_group_feature_view(
    snapshot_or_candidate_path_group_snapshot: Mapping[str, Any] | Any,
    group_id: str,
) -> dict[str, Any]:
    """Project planner-facing feature details for one emitted generated group."""

    requested_group_id = string(group_id, "group_id")
    candidate_snapshot = candidate_path_group_snapshot_payload(
        snapshot_or_candidate_path_group_snapshot
    )
    groups = sequence(
        candidate_snapshot.get("candidate_path_groups"),
        "candidate_path_groups",
    )
    for index, group_value in enumerate(groups):
        group = mapping(group_value, f"candidate_path_groups[{index}]")
        candidate_group_id = string(
            group.get("candidate_group_id"),
            f"candidate_path_groups[{index}].candidate_group_id",
        )
        if candidate_group_id == requested_group_id:
            return project_group_feature_entry(
                group,
                candidate_group_id=candidate_group_id,
                criticality_rank=index + 1,
            )
    raise FeatureViewProjectionError(f"group_id {requested_group_id!r} is not emitted")


def project_group_feature_entry(
    group: Mapping[str, Any],
    *,
    candidate_group_id: str,
    criticality_rank: int | None = None,
    require_hold_slack: bool = True,
) -> dict[str, Any]:
    """Project one candidate group into the compact planner schema."""

    del criticality_rank
    candidate_group_id = string(candidate_group_id, "candidate_group_id")
    covered_paths = _covered_seed_paths(group)
    selected_path = _select_worst_seed_path(group, covered_paths)
    hold_slack_min_ns = _hold_slack_min_ns(
        group,
        required=require_hold_slack,
    )

    return {
        "candidate_group_id": candidate_group_id,
        "worst_path": _project_worst_path(
            selected_path,
            hold_slack_min_ns=hold_slack_min_ns,
        ),
        "worst_path_structure": _project_worst_path_structure(group),
        "worst_path_geometry": _project_worst_path_geometry(group),
        "worst_path_routing": _project_worst_path_routing(group),
        "group": _project_group_summary(group, covered_paths),
        "group_timing": _project_group_timing(
            covered_paths,
            hold_slack_min_ns=hold_slack_min_ns,
        ),
        "group_geometry": _project_group_geometry(group),
        "group_routing": _project_group_routing(group),
    }


def _covered_seed_paths(group: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    path_values = sequence(group.get("covered_seed_paths"), "covered_seed_paths")
    paths = [
        mapping(path_value, f"covered_seed_paths[{index}]")
        for index, path_value in enumerate(path_values)
    ]
    if not paths:
        raise FeatureViewProjectionError("covered_seed_paths must not be empty")
    return paths


def _select_worst_seed_path(
    group: Mapping[str, Any],
    covered_paths: Sequence[Mapping[str, Any]],
) -> Mapping[str, Any]:
    selected_id = group.get("seed_path_id")
    if isinstance(selected_id, str) and selected_id.strip():
        for path in covered_paths:
            if _seed_path_id(path) == selected_id.strip():
                return path

    ranked_paths: list[tuple[int, Mapping[str, Any]]] = []
    for index, path in enumerate(covered_paths):
        rank = _optional_positive_int(path.get("path_rank"))
        if rank is None:
            rank = _optional_positive_int(path.get("rank"))
        if rank is not None:
            ranked_paths.append((rank, path))
        elif index == 0:
            continue
    if ranked_paths:
        return min(ranked_paths, key=lambda item: item[0])[1]

    raise FeatureViewProjectionError(
        "covered_seed_paths must include a selected seed_path_id or positive path_rank"
    )


def _project_worst_path(
    path: Mapping[str, Any],
    *,
    hold_slack_min_ns: float | int | None,
) -> dict[str, Any]:
    projected: dict[str, Any] = {}
    for field_name in _WORST_PATH_TIMING_FIELDS:
        projected[field_name] = _finite_number(path.get(field_name), field_name)
    if hold_slack_min_ns is not None:
        projected["hold_slack_min_ns"] = hold_slack_min_ns
    return projected


def _project_worst_path_structure(group: Mapping[str, Any]) -> dict[str, Any]:
    structure = mapping(group.get("worst_path_structure"), "worst_path_structure")
    counts = mapping(
        structure.get("cell_type_counts"),
        "worst_path_structure.cell_type_counts",
    )
    _require_exact_keys(
        counts,
        _WORST_PATH_STRUCTURE_CELL_CATEGORIES,
        "worst_path_structure.cell_type_counts",
    )
    cell_type_counts = {
        category: _non_negative_int(
            counts.get(category),
            f"worst_path_structure.cell_type_counts.{category}",
        )
        for category in _WORST_PATH_STRUCTURE_CELL_CATEGORIES
    }
    hard_counts = mapping(
        structure.get("hard_block_counts_on_path"),
        "worst_path_structure.hard_block_counts_on_path",
    )
    _require_exact_keys(
        hard_counts,
        _WORST_PATH_STRUCTURE_HARD_BLOCK_CATEGORIES,
        "worst_path_structure.hard_block_counts_on_path",
    )
    hard_block_counts = {
        category: _non_negative_int(
            hard_counts.get(category),
            f"worst_path_structure.hard_block_counts_on_path.{category}",
        )
        for category in _WORST_PATH_STRUCTURE_HARD_BLOCK_CATEGORIES
    }
    for category in _WORST_PATH_STRUCTURE_HARD_BLOCK_CATEGORIES:
        if hard_block_counts[category] != cell_type_counts[category]:
            raise FeatureViewProjectionError(
                "worst_path_structure.hard_block_counts_on_path must match "
                f"cell_type_counts.{category}"
            )

    longest_lut_chain = _non_negative_int(
        structure.get("longest_lut_chain"),
        "worst_path_structure.longest_lut_chain",
    )
    longest_carry_chain = _non_negative_int(
        structure.get("longest_carry_chain"),
        "worst_path_structure.longest_carry_chain",
    )
    if longest_lut_chain > cell_type_counts["lut"]:
        raise FeatureViewProjectionError(
            "worst_path_structure.longest_lut_chain must be <= cell_type_counts.lut"
        )
    if longest_carry_chain > cell_type_counts["carry"]:
        raise FeatureViewProjectionError(
            "worst_path_structure.longest_carry_chain must be <= cell_type_counts.carry"
        )

    startpoint_cell_type = string(
        structure.get("startpoint_cell_type"),
        "worst_path_structure.startpoint_cell_type",
    )
    endpoint_cell_type = string(
        structure.get("endpoint_cell_type"),
        "worst_path_structure.endpoint_cell_type",
    )
    for field_name, category in (
        ("startpoint_cell_type", startpoint_cell_type),
        ("endpoint_cell_type", endpoint_cell_type),
    ):
        if category not in _WORST_PATH_STRUCTURE_CELL_CATEGORIES:
            raise FeatureViewProjectionError(
                f"worst_path_structure.{field_name} has unknown category {category!r}"
            )

    return {
        "cell_type_counts": cell_type_counts,
        "longest_lut_chain": longest_lut_chain,
        "longest_carry_chain": longest_carry_chain,
        "hard_block_counts_on_path": hard_block_counts,
        "startpoint_cell_type": startpoint_cell_type,
        "endpoint_cell_type": endpoint_cell_type,
    }


def _project_group_summary(
    group: Mapping[str, Any],
    covered_paths: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    from_set = sequence(group.get("from_set"), "from_set")
    to_set = sequence(group.get("to_set"), "to_set")
    covered_count = _consistent_covered_seed_count(group, covered_paths)
    top_source_path_fraction = _top_path_endpoint_fraction(
        covered_paths,
        primary_key="timing_startpoint_pin",
        fallback_key="startpoint",
        field_name="covered_seed_paths[].timing_startpoint_pin",
    )
    top_endpoint_path_fraction = _top_path_endpoint_fraction(
        covered_paths,
        primary_key="timing_endpoint_pin",
        fallback_key="endpoint",
        field_name="covered_seed_paths[].timing_endpoint_pin",
    )
    return {
        "covered_seed_count": covered_count,
        "from_count": len(from_set),
        "group_width": _non_negative_int(group.get("group_width"), "group_width"),
        "to_count": len(to_set),
        "top_source_path_fraction": top_source_path_fraction,
        "top_endpoint_path_fraction": top_endpoint_path_fraction,
    }


def _project_group_timing(
    covered_paths: Sequence[Mapping[str, Any]],
    *,
    hold_slack_min_ns: float | int | None,
) -> dict[str, Any]:
    slacks = [_finite_number(path.get("slack_ns"), "covered_seed_paths[].slack_ns") for path in covered_paths]
    net_delay_percent = [
        _finite_number(path.get("net_delay_percent"), "covered_seed_paths[].net_delay_percent")
        for path in covered_paths
    ]
    logic_delay_percent = [
        _finite_number(path.get("logic_delay_percent"), "covered_seed_paths[].logic_delay_percent")
        for path in covered_paths
    ]
    logic_levels = [
        _finite_number(path.get("logic_levels"), "covered_seed_paths[].logic_levels")
        for path in covered_paths
    ]
    setup_clock_skew = [
        _finite_number(path.get("setup_clock_skew_ns"), "covered_seed_paths[].setup_clock_skew_ns")
        for path in covered_paths
    ]

    projected: dict[str, Any] = {
        "worst_slack_ns": min(slacks),
        "best_slack_ns": max(slacks),
        "median_slack_ns": median(slacks),
        "tns_ns": sum(slack for slack in slacks if slack < 0),
        "path_count": len(covered_paths),
        "failing_path_count": sum(1 for slack in slacks if slack < 0),
        "logic_levels": median(logic_levels),
        "logic_delay_percent": median(logic_delay_percent),
        "net_delay_percent": median(net_delay_percent),
        "setup_clock_skew_ns": median(setup_clock_skew),
    }
    if hold_slack_min_ns is not None:
        projected["hold_slack_min_ns"] = hold_slack_min_ns
    return projected


def _project_worst_path_geometry(group: Mapping[str, Any]) -> dict[str, Any]:
    return _project_geometry(
        mapping(group.get("worst_path_geometry"), "worst_path_geometry"),
        context="worst_path_geometry",
        include_group_only_fields=False,
    )


def _project_group_geometry(group: Mapping[str, Any]) -> dict[str, Any]:
    return _project_geometry(
        mapping(group.get("geometry"), "geometry"),
        context="geometry",
        include_group_only_fields=True,
    )


def _project_geometry(
    geometry: Mapping[str, Any],
    *,
    context: str,
    include_group_only_fields: bool,
) -> dict[str, Any]:
    projected: dict[str, Any] = {
        "launch_data_pin_xy": _xy_pair(
            geometry.get("launch_data_pin_xy"),
            f"{context}.launch_data_pin_xy",
        ),
        "capture_data_pin_centroid_xy": _xy_pair(
            geometry.get("capture_data_pin_centroid_xy"),
            f"{context}.capture_data_pin_centroid_xy",
        ),
        "capture_data_pin_spread_tiles": _finite_number(
            geometry.get("capture_data_pin_spread_tiles"),
            f"{context}.capture_data_pin_spread_tiles",
        ),
    }
    if include_group_only_fields:
        projected["capture_endpoint_pin_count"] = _non_negative_int(
            geometry.get("capture_endpoint_pin_count"),
            f"{context}.capture_endpoint_pin_count",
        )
    projected["endpoint_midpoint_xy"] = _xy_pair(
        geometry.get("endpoint_midpoint_xy"),
        f"{context}.endpoint_midpoint_xy",
    )
    projected["source_to_capture_centroid_distance_tiles"] = _finite_number(
        geometry.get("source_to_capture_centroid_distance_tiles"),
        f"{context}.source_to_capture_centroid_distance_tiles",
    )
    if include_group_only_fields:
        projected["cell_bbox_tiles"] = _cell_bbox_tiles(
            mapping(geometry.get("cell_bbox_tiles"), f"{context}.cell_bbox_tiles"),
            context=f"{context}.cell_bbox_tiles",
        )
    projected["logic_placement_balance"] = _project_logic_balance(
        mapping(
            geometry.get("logic_placement_balance"),
            f"{context}.logic_placement_balance",
        ),
        context=f"{context}.logic_placement_balance",
    )
    projected["interior_logic_centroid_xy"] = _xy_pair(
        geometry.get("interior_logic_centroid_xy"),
        f"{context}.interior_logic_centroid_xy",
    )
    if include_group_only_fields:
        projected["hard_block_endpoint_mix"] = _project_hard_block_mix(
            mapping(
                geometry.get("hard_block_endpoint_mix"),
                f"{context}.hard_block_endpoint_mix",
            ),
            context=f"{context}.hard_block_endpoint_mix",
        )
    return projected


def _project_worst_path_routing(group: Mapping[str, Any]) -> dict[str, Any]:
    routing = mapping(group.get("worst_path_routing"), "worst_path_routing")
    return {
        field_name: (
            _non_negative_int(routing.get(field_name), f"worst_path_routing.{field_name}")
            if field_name != "detour_ratio"
            else _non_negative_number(
                routing.get(field_name),
                f"worst_path_routing.{field_name}",
            )
        )
        for field_name in _WORST_PATH_ROUTING_FIELDS
    }


def _project_group_routing(group: Mapping[str, Any]) -> dict[str, Any]:
    branch_values = sequence(group.get("route_branches"), "route_branches")
    if not branch_values:
        raise FeatureViewProjectionError("route_branches must not be empty")

    branches = [
        mapping(branch_value, f"route_branches[{index}]")
        for index, branch_value in enumerate(branch_values)
    ]
    values: dict[str, list[float | int]] = {
        field_name: [
            (
                _non_negative_number(branch.get(field_name), f"route_branches[].{field_name}")
                if field_name == "detour_ratio"
                else _non_negative_int(branch.get(field_name), f"route_branches[].{field_name}")
            )
            for branch in branches
        ]
        for field_name in _GROUP_ROUTE_BRANCH_FIELDS
    }
    return {
        "fanout": _median_max(values["fanout"]),
        "critical_net_reuse": _project_critical_net_reuse(group),
        "branch_count": len(branches),
        "detour_ratio": _median_max(values["detour_ratio"]),
        "routed_length_tiles": _median_max(values["routed_length_tiles"]),
        "route_tile_count": _total_median_max(values["route_tile_count"]),
        "route_pip_count": _total_median_max(values["route_pip_count"]),
    }


def _project_critical_net_reuse(group: Mapping[str, Any]) -> dict[str, Any]:
    reuse = mapping(group.get("critical_net_reuse"), "critical_net_reuse")
    fraction = _fraction(
        reuse.get("top_net_path_fraction"),
        "critical_net_reuse.top_net_path_fraction",
    )
    fanout = _non_negative_int(
        reuse.get("top_net_fanout"),
        "critical_net_reuse.top_net_fanout",
    )
    bbox = _cell_bbox_tiles(
        mapping(
            reuse.get("top_net_load_bbox_tiles"),
            "critical_net_reuse.top_net_load_bbox_tiles",
        ),
        context="critical_net_reuse.top_net_load_bbox_tiles",
    )
    spread = _non_negative_number(
        reuse.get("top_net_load_spread_tiles"),
        "critical_net_reuse.top_net_load_spread_tiles",
    )
    expected_spread = (bbox["max_x"] - bbox["min_x"]) + (
        bbox["max_y"] - bbox["min_y"]
    )
    if spread != expected_spread:
        raise FeatureViewProjectionError(
            "critical_net_reuse.top_net_load_spread_tiles must match bbox span"
        )
    zero_bbox = all(bbox[key] == 0 for key in ("min_x", "max_x", "min_y", "max_y"))
    if fraction == 0.0 and (fanout != 0 or spread != 0 or not zero_bbox):
        raise FeatureViewProjectionError(
            "critical_net_reuse zero-reuse case must have zero fanout, bbox, and spread"
        )
    if fraction > 0.0 and fanout <= 0:
        raise FeatureViewProjectionError(
            "critical_net_reuse.top_net_fanout must be positive for nonzero reuse"
        )
    return {
        "top_net_path_fraction": fraction,
        "top_net_fanout": fanout,
        "top_net_load_bbox_tiles": bbox,
        "top_net_load_spread_tiles": spread,
    }


def _hold_slack_min_ns(
    group: Mapping[str, Any],
    *,
    required: bool,
) -> float | int | None:
    timing = mapping(group.get("timing"), "timing")
    if "hold_slack_min_ns" not in timing and not required:
        return None
    return _finite_number(timing.get("hold_slack_min_ns"), "timing.hold_slack_min_ns")


def _consistent_covered_seed_count(
    group: Mapping[str, Any],
    covered_paths: Sequence[Mapping[str, Any]],
) -> int:
    computed_count = len(covered_paths)
    explicit_count = group.get("covered_seed_count")
    if explicit_count is not None:
        explicit = _non_negative_int(explicit_count, "covered_seed_count")
        if explicit != computed_count:
            raise FeatureViewProjectionError(
                "covered_seed_count must match covered_seed_paths length"
            )
        return explicit
    ids = group.get("covered_seed_path_ids")
    if isinstance(ids, Sequence) and not isinstance(ids, (str, bytes, bytearray)):
        if len(ids) != computed_count:
            raise FeatureViewProjectionError(
                "covered_seed_path_ids length must match covered_seed_paths length"
            )
    return computed_count


def _top_path_endpoint_fraction(
    covered_paths: Sequence[Mapping[str, Any]],
    *,
    primary_key: str,
    fallback_key: str,
    field_name: str,
) -> float:
    values = Counter(
        _path_endpoint_alias(
            path,
            primary_key=primary_key,
            fallback_key=fallback_key,
            field_name=field_name,
        )
        for path in covered_paths
    )
    if not values:
        raise FeatureViewProjectionError(f"{field_name} must not be empty")
    fraction = max(values.values()) / len(covered_paths)
    return float(_fraction(fraction, field_name))


def _path_endpoint_alias(
    path: Mapping[str, Any],
    *,
    primary_key: str,
    fallback_key: str,
    field_name: str,
) -> str:
    for key in (primary_key, fallback_key):
        value = path.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    raise FeatureViewProjectionError(
        f"{field_name} must be available on every covered seed path"
    )


def _seed_path_id(path: Mapping[str, Any]) -> str:
    raw_id = path.get("seed_path_id", path.get("path_id"))
    return string(raw_id, "covered_seed_paths[].seed_path_id")


def _project_logic_balance(
    balance: Mapping[str, Any],
    *,
    context: str,
) -> dict[str, Any]:
    return {
        field_name: _finite_number(balance.get(field_name), f"{context}.{field_name}")
        for field_name in _LOGIC_PLACEMENT_BALANCE_FIELDS
    }


def _project_hard_block_mix(
    mix: Mapping[str, Any],
    *,
    context: str,
) -> dict[str, Any]:
    return {
        field_name: _finite_number(mix.get(field_name), f"{context}.{field_name}")
        for field_name in _HARD_BLOCK_ENDPOINT_MIX_FIELDS
    }


def _cell_bbox_tiles(bbox: Mapping[str, Any], *, context: str) -> dict[str, Any]:
    projected = {
        "min_x": _non_negative_number(
            _bbox_value(bbox, "min_x", "xmin"),
            f"{context}.min_x",
        ),
        "max_x": _non_negative_number(
            _bbox_value(bbox, "max_x", "xmax"),
            f"{context}.max_x",
        ),
        "min_y": _non_negative_number(
            _bbox_value(bbox, "min_y", "ymin"),
            f"{context}.min_y",
        ),
        "max_y": _non_negative_number(
            _bbox_value(bbox, "max_y", "ymax"),
            f"{context}.max_y",
        ),
    }
    if projected["min_x"] > projected["max_x"] or projected["min_y"] > projected["max_y"]:
        raise FeatureViewProjectionError(f"{context} bounds are inverted")
    return projected


def _bbox_value(bbox: Mapping[str, Any], normalized_key: str, legacy_key: str) -> Any:
    if normalized_key in bbox:
        return bbox[normalized_key]
    return bbox.get(legacy_key)


def _xy_pair(value: Any, field_name: str) -> list[float | int]:
    pair = sequence(value, field_name)
    if len(pair) != 2:
        raise FeatureViewProjectionError(f"{field_name} must contain exactly two numbers")
    return [
        _finite_number(pair[0], f"{field_name}[0]"),
        _finite_number(pair[1], f"{field_name}[1]"),
    ]


def _total_median_max(values: Sequence[float | int]) -> dict[str, float | int]:
    return {
        "total": sum(values),
        "median": median(values),
        "max": max(values),
    }


def _median_max(values: Sequence[float | int]) -> dict[str, float | int]:
    return {
        "median": median(values),
        "max": max(values),
    }


def _finite_number(value: Any, field_name: str) -> float | int:
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not isfinite(value):
        raise FeatureViewProjectionError(f"{field_name} must be a finite number")
    return value


def _non_negative_number(value: Any, field_name: str) -> float | int:
    number = _finite_number(value, field_name)
    if number < 0:
        raise FeatureViewProjectionError(f"{field_name} must be non-negative")
    return number


def _fraction(value: Any, field_name: str) -> float | int:
    number = _finite_number(value, field_name)
    if number < 0 or number > 1:
        raise FeatureViewProjectionError(f"{field_name} must be in [0, 1]")
    return number


def _non_negative_int(value: Any, field_name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise FeatureViewProjectionError(f"{field_name} must be a non-negative integer")
    return value


def _require_exact_keys(
    payload: Mapping[str, Any],
    expected_keys: Sequence[str],
    field_name: str,
) -> None:
    actual = set(payload.keys())
    expected = set(expected_keys)
    if actual != expected:
        raise FeatureViewProjectionError(
            f"{field_name} keys mismatch; "
            f"missing={sorted(expected - actual)!r} extra={sorted(actual - expected)!r}"
        )


def _optional_positive_int(value: Any) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool) and value >= 1:
        return value
    return None
