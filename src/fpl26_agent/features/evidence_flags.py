from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass
import math
from typing import Any

from fpl26_agent.features.contracts import (
    CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION,
)


DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_SCHEMA_VERSION = (
    "derived_evidence_flags_diagnostics_v1"
)
DERIVED_EVIDENCE_FLAGS_PRODUCER = "fpl26_agent.features.evidence_flags"

ROUTE_DOMINATED_BY_DELAY_SPLIT = "route_dominated_by_delay_split"
DETOUR_SUPPORTED_BY_BRANCH_GEOMETRY = "detour_supported_by_branch_geometry"
CONGESTION_OVERLAP_PRESENT = "congestion_overlap_present"
HIGH_FANOUT_BRANCH_PRESENT = "high_fanout_branch_present"
LOGIC_DEPTH_EXTREME_RELATIVE_TO_SAMPLE = (
    "logic_depth_extreme_relative_to_sample"
)
HOLD_MARGIN_AVAILABLE_FOR_SELECTOR = "hold_margin_available_for_selector"

EVIDENCE_FLAG_NAMES = (
    ROUTE_DOMINATED_BY_DELAY_SPLIT,
    DETOUR_SUPPORTED_BY_BRANCH_GEOMETRY,
    CONGESTION_OVERLAP_PRESENT,
    HIGH_FANOUT_BRANCH_PRESENT,
    LOGIC_DEPTH_EXTREME_RELATIVE_TO_SAMPLE,
    HOLD_MARGIN_AVAILABLE_FOR_SELECTOR,
)

_STATUS_COMPUTED = "computed"
_STATUS_SOURCE_UNAVAILABLE = "source_unavailable"
_STATUS_NOT_COMPUTED = "not_computed"
_MISSING = object()


class EvidenceFlagError(ValueError):
    """Raised when evidence flags cannot be computed truthfully."""


@dataclass(frozen=True)
class EvidenceFlagConfig:
    net_delay_percent_min: float = 80.0
    net_delay_percent_relative_tolerance: float = 2.0
    detour_ratio_min: float = 1.25
    route_pip_count_min: int = 1
    high_fanout_min: int = 64
    logic_level_delta: float = 2.0
    hold_slack_min_ns: float = 0.0
    diagnostic_trigger_sample_limit: int = 8

    def __post_init__(self) -> None:
        _validate_non_negative_number(
            self.net_delay_percent_min,
            "net_delay_percent_min",
        )
        _validate_non_negative_number(
            self.net_delay_percent_relative_tolerance,
            "net_delay_percent_relative_tolerance",
        )
        _validate_minimum_number(self.detour_ratio_min, "detour_ratio_min", 1.0)
        _validate_non_negative_int(self.route_pip_count_min, "route_pip_count_min")
        _validate_non_negative_int(self.high_fanout_min, "high_fanout_min")
        _validate_non_negative_number(self.logic_level_delta, "logic_level_delta")
        _validate_finite_number(self.hold_slack_min_ns, "hold_slack_min_ns")
        _validate_positive_int(
            self.diagnostic_trigger_sample_limit,
            "diagnostic_trigger_sample_limit",
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "net_delay_percent_min": float(self.net_delay_percent_min),
            "net_delay_percent_relative_tolerance": float(
                self.net_delay_percent_relative_tolerance
            ),
            "detour_ratio_min": float(self.detour_ratio_min),
            "route_pip_count_min": int(self.route_pip_count_min),
            "high_fanout_min": int(self.high_fanout_min),
            "logic_level_delta": float(self.logic_level_delta),
            "hold_slack_min_ns": float(self.hold_slack_min_ns),
            "diagnostic_trigger_sample_limit": int(self.diagnostic_trigger_sample_limit),
        }


@dataclass(frozen=True)
class EvidenceFlagsResult:
    candidate_path_group_snapshot: dict[str, Any]
    diagnostics: dict[str, Any]


def add_derived_evidence_flags(
    *,
    snapshot: Mapping[str, Any],
    global_context: Mapping[str, Any] | None,
    config: EvidenceFlagConfig | Mapping[str, Any] | None = None,
) -> EvidenceFlagsResult:
    """Attach transparent derived evidence flags to each emitted group."""

    flag_config = _coerce_config(config)
    snapshot_payload = _snapshot_payload(snapshot)
    global_payload: Mapping[str, Any] = (
        global_context if isinstance(global_context, Mapping) else {}
    )

    result_snapshot = _copy_json_like(snapshot_payload)
    result_groups = _candidate_groups(result_snapshot)
    diagnostics_groups: list[dict[str, Any]] = []

    for index, group in enumerate(result_groups):
        group_id = _non_empty_string(
            group.get("candidate_group_id"),
            f"candidate_path_groups[{index}].candidate_group_id",
        )
        flag_diagnostics = {
            ROUTE_DOMINATED_BY_DELAY_SPLIT: _evaluate_route_dominated_by_delay_split(
                group,
                global_payload,
                flag_config,
                group_index=index,
            ),
            DETOUR_SUPPORTED_BY_BRANCH_GEOMETRY: (
                _evaluate_detour_supported_by_branch_geometry(
                    group,
                    flag_config,
                    group_index=index,
                )
            ),
            CONGESTION_OVERLAP_PRESENT: _evaluate_congestion_overlap_present(
                group,
                flag_config,
                group_index=index,
            ),
            HIGH_FANOUT_BRANCH_PRESENT: _evaluate_high_fanout_branch_present(
                group,
                flag_config,
                group_index=index,
            ),
            LOGIC_DEPTH_EXTREME_RELATIVE_TO_SAMPLE: (
                _evaluate_logic_depth_extreme_relative_to_sample(
                    group,
                    global_payload,
                    flag_config,
                    group_index=index,
                )
            ),
            HOLD_MARGIN_AVAILABLE_FOR_SELECTOR: (
                _evaluate_hold_margin_available_for_selector(
                    group,
                    global_payload,
                    flag_config,
                    group_index=index,
                )
            ),
        }
        group["derived_evidence_flags"] = {
            flag_name: bool(flag_diagnostics[flag_name]["value"])
            for flag_name in EVIDENCE_FLAG_NAMES
        }
        diagnostics_groups.append(
            {
                "candidate_group_id": group_id,
                "flags": flag_diagnostics,
            }
        )

    diagnostics = {
        "schema_version": DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_SCHEMA_VERSION,
        "producer": DERIVED_EVIDENCE_FLAGS_PRODUCER,
        "config": flag_config.to_dict(),
        "candidate_groups": diagnostics_groups,
    }
    _validate_derived_evidence_flags(result_snapshot, diagnostics)
    _validate_finite_json(result_snapshot)
    _validate_finite_json(diagnostics)
    return EvidenceFlagsResult(
        candidate_path_group_snapshot=result_snapshot,
        diagnostics=diagnostics,
    )


def _evaluate_route_dominated_by_delay_split(
    group: Mapping[str, Any],
    global_context: Mapping[str, Any],
    config: EvidenceFlagConfig,
    *,
    group_index: int,
) -> dict[str, Any]:
    prefix = f"candidate_path_groups[{group_index}]"
    evidence_paths = [
        f"{prefix}.timing.net_delay_percent.max",
        f"{prefix}.timing.datapath_delay_ns.max",
    ]
    missing_sources: list[str] = []
    net_delay_max = _optional_nested_number(
        group,
        ("timing", "net_delay_percent", "max"),
        evidence_paths[0],
        missing_sources,
    )
    datapath_delay_max = _optional_nested_number(
        group,
        ("timing", "datapath_delay_ns", "max"),
        evidence_paths[1],
        missing_sources,
    )
    sample_ref, sample_policy, sample_path = _net_delay_sample_reference(
        global_context,
        missing_sources,
    )
    if sample_path is not None:
        evidence_paths.append(sample_path)
    else:
        evidence_paths.append(
            "global_context.critical_sample_distribution.net_delay_percent.p90"
        )

    if net_delay_max is None or datapath_delay_max is None:
        return _flag_diagnostic(
            value=False,
            status=_STATUS_SOURCE_UNAVAILABLE,
            rule=(
                "timing.net_delay_percent.max and "
                "timing.datapath_delay_ns.max must be available"
            ),
            evidence_paths=evidence_paths,
            thresholds={
                "net_delay_percent_min": config.net_delay_percent_min,
                "relative_to_sample": sample_policy,
                "net_delay_percent_relative_tolerance": (
                    config.net_delay_percent_relative_tolerance
                ),
            },
            missing_sources=missing_sources,
        )

    datapath_ok = datapath_delay_max > 0.0
    absolute_ok = net_delay_max >= config.net_delay_percent_min
    sample_ok = True
    if sample_ref is not None:
        sample_ok = net_delay_max >= (
            sample_ref - config.net_delay_percent_relative_tolerance
        )
    value = bool(datapath_ok and absolute_ok and sample_ok)
    return _flag_diagnostic(
        value=value,
        status=_STATUS_COMPUTED,
        rule=(
            "timing.net_delay_percent.max >= configured threshold, "
            "datapath_delay_ns.max is positive, and the net-delay split is "
            "near the critical sample reference when available"
        ),
        evidence_paths=evidence_paths,
        thresholds={
            "net_delay_percent_min": config.net_delay_percent_min,
            "relative_to_sample": sample_policy,
            "net_delay_percent_relative_tolerance": (
                config.net_delay_percent_relative_tolerance
            ),
        },
        trigger={
            "net_delay_percent_max": net_delay_max,
            "datapath_delay_ns_max": datapath_delay_max,
            "critical_sample_reference_percent": sample_ref,
            "datapath_delay_positive": datapath_ok,
            "absolute_threshold_met": absolute_ok,
            "sample_reference_met": sample_ok,
        },
        missing_sources=missing_sources,
    )


def _evaluate_detour_supported_by_branch_geometry(
    group: Mapping[str, Any],
    config: EvidenceFlagConfig,
    *,
    group_index: int,
) -> dict[str, Any]:
    prefix = f"candidate_path_groups[{group_index}]"
    evidence_paths = [
        f"{prefix}.route_branches[].detour_ratio",
        f"{prefix}.route_branches[].route_pip_count",
        f"{prefix}.route_branches[].appears_in_path_count",
    ]
    branches = group.get("route_branches")
    if not isinstance(branches, Sequence) or isinstance(
        branches,
        (str, bytes, bytearray),
    ):
        return _flag_diagnostic(
            value=False,
            status=_STATUS_SOURCE_UNAVAILABLE,
            rule=(
                "at least one emitted route branch must provide detour geometry"
            ),
            evidence_paths=evidence_paths,
            thresholds={
                "detour_ratio_min": config.detour_ratio_min,
                "route_pip_count_min": config.route_pip_count_min,
            },
            missing_sources=[f"{prefix}.route_branches"],
        )
    if not branches:
        return _flag_diagnostic(
            value=False,
            status=_STATUS_SOURCE_UNAVAILABLE,
            rule=(
                "at least one emitted route branch must provide detour geometry"
            ),
            evidence_paths=evidence_paths,
            thresholds={
                "detour_ratio_min": config.detour_ratio_min,
                "route_pip_count_min": config.route_pip_count_min,
            },
            missing_sources=[f"{prefix}.route_branches"],
        )

    complete_branch_count = 0
    triggering_branches: list[dict[str, Any]] = []
    for branch_index, branch in enumerate(branches):
        if not isinstance(branch, Mapping):
            raise EvidenceFlagError(
                f"{prefix}.route_branches[{branch_index}] must be an object"
            )
        branch_missing: list[str] = []
        branch_prefix = f"{prefix}.route_branches[{branch_index}]"
        detour_ratio = _optional_nested_number(
            branch,
            ("detour_ratio",),
            f"{branch_prefix}.detour_ratio",
            branch_missing,
        )
        route_pip_count = _optional_nested_int(
            branch,
            ("route_pip_count",),
            f"{branch_prefix}.route_pip_count",
            branch_missing,
        )
        appears_in_path_count = _optional_nested_int(
            branch,
            ("appears_in_path_count",),
            f"{branch_prefix}.appears_in_path_count",
            branch_missing,
        )
        if branch_missing:
            continue
        complete_branch_count += 1
        if (
            detour_ratio is not None
            and route_pip_count is not None
            and appears_in_path_count is not None
            and detour_ratio >= config.detour_ratio_min
            and route_pip_count >= config.route_pip_count_min
            and appears_in_path_count > 0
        ):
            triggering_branches.append(
                _branch_trigger(
                    branch=branch,
                    branch_index=branch_index,
                    fields={
                        "detour_ratio": detour_ratio,
                        "route_pip_count": route_pip_count,
                        "appears_in_path_count": appears_in_path_count,
                    },
                )
            )

    status = _STATUS_COMPUTED
    missing_sources: list[str] = []
    if complete_branch_count == 0:
        status = _STATUS_SOURCE_UNAVAILABLE
        missing_sources.append(f"{prefix}.route_branches[].detour_ratio")
        missing_sources.append(f"{prefix}.route_branches[].route_pip_count")
        missing_sources.append(f"{prefix}.route_branches[].appears_in_path_count")
    elif not triggering_branches and _route_geometry_limited(group):
        status = _STATUS_SOURCE_UNAVAILABLE
        missing_sources.append(
            f"{prefix}.route_branch_geometry_fallbacks[].detour_ratio"
        )
        missing_sources.append(
            f"{prefix}.evidence_limits.route_geometry_limits"
        )
    return _flag_diagnostic(
        value=bool(triggering_branches),
        status=status,
        rule=(
            "any route branch has detour_ratio >= threshold, "
            "route_pip_count >= threshold, and appears_in_path_count > 0"
        ),
        evidence_paths=evidence_paths,
        thresholds={
            "detour_ratio_min": config.detour_ratio_min,
            "route_pip_count_min": config.route_pip_count_min,
        },
        trigger={
            "complete_branch_count": complete_branch_count,
            "triggering_branches": triggering_branches[
                : config.diagnostic_trigger_sample_limit
            ],
        },
        missing_sources=missing_sources,
    )


def _route_geometry_limited(group: Mapping[str, Any]) -> bool:
    evidence_limits = group.get("evidence_limits")
    if isinstance(evidence_limits, Mapping):
        if evidence_limits.get("rapidwright_route_geometry_limited") is True:
            return True
        route_geometry_limits = evidence_limits.get("route_geometry_limits")
        if (
            isinstance(route_geometry_limits, Mapping)
            and route_geometry_limits.get("route_geometry_limited") is True
        ):
            return True
    summary = group.get("route_branch_summary")
    return isinstance(summary, Mapping) and summary.get("route_geometry_limited") is True


def _evaluate_congestion_overlap_present(
    group: Mapping[str, Any],
    config: EvidenceFlagConfig,
    *,
    group_index: int,
) -> dict[str, Any]:
    prefix = f"candidate_path_groups[{group_index}]"
    evidence_paths = [
        f"{prefix}.congestion_and_pressure_overlap.vivado.collected",
        f"{prefix}.congestion_and_pressure_overlap.vivado.areas[].area_id",
        f"{prefix}.congestion_and_pressure_overlap.vivado.areas[].fraction_route_pips_inside",
        f"{prefix}.congestion_and_pressure_overlap.vivado.areas[].num_path_route_pips_inside",
        f"{prefix}.congestion_and_pressure_overlap.rapidwright_pressure.computed",
        f"{prefix}.congestion_and_pressure_overlap.rapidwright_pressure.regions[].region_id",
        f"{prefix}.congestion_and_pressure_overlap.rapidwright_pressure.regions[].path_group_pips_inside_region",
        f"{prefix}.congestion_and_pressure_overlap.rapidwright_pressure.regions[].fraction_worst_path_pips_inside",
    ]
    missing_sources: list[str] = []
    overlap = group.get("congestion_and_pressure_overlap")
    if not isinstance(overlap, Mapping):
        return _flag_diagnostic(
            value=False,
            status=_STATUS_SOURCE_UNAVAILABLE,
            rule=(
                "Vivado congestion or RapidWright pressure overlap must be "
                "computed before asserting overlap"
            ),
            evidence_paths=evidence_paths,
            thresholds={
                "positive_vivado_route_or_cell_overlap": True,
                "positive_rapidwright_pressure_route_overlap": True,
            },
            missing_sources=[f"{prefix}.congestion_and_pressure_overlap"],
        )

    vivado_triggers = _vivado_congestion_triggers(overlap, prefix, missing_sources)
    pressure_triggers = _rapidwright_pressure_triggers(
        overlap,
        prefix,
        missing_sources,
    )
    vivado = overlap.get("vivado")
    pressure = overlap.get("rapidwright_pressure")
    vivado_collected = (
        vivado.get("collected") if isinstance(vivado, Mapping) else None
    )
    pressure_computed = (
        pressure.get("computed") if isinstance(pressure, Mapping) else None
    )
    status = (
        _STATUS_COMPUTED
        if vivado_collected is True or pressure_computed is True
        else _STATUS_SOURCE_UNAVAILABLE
    )
    return _flag_diagnostic(
        value=bool(vivado_triggers or pressure_triggers),
        status=status,
        rule=(
            "Vivado congestion was collected with positive route/cell overlap "
            "or RapidWright pressure was computed with positive route-PIP overlap"
        ),
        evidence_paths=evidence_paths,
        thresholds={
            "vivado_positive_overlap_min": 0,
            "rapidwright_pressure_positive_overlap_min": 0,
        },
        trigger={
            "trigger_sources": sorted(
                source
                for source, triggers in (
                    ("rapidwright_pressure", pressure_triggers),
                    ("vivado_congestion", vivado_triggers),
                )
                if triggers
            ),
            "vivado_collected": vivado_collected,
            "rapidwright_pressure_computed": pressure_computed,
            "vivado_areas": vivado_triggers[
                : config.diagnostic_trigger_sample_limit
            ],
            "rapidwright_pressure_regions": pressure_triggers[
                : config.diagnostic_trigger_sample_limit
            ],
        },
        missing_sources=missing_sources,
    )


def _evaluate_high_fanout_branch_present(
    group: Mapping[str, Any],
    config: EvidenceFlagConfig,
    *,
    group_index: int,
) -> dict[str, Any]:
    prefix = f"candidate_path_groups[{group_index}]"
    evidence_paths = [
        f"{prefix}.fanout.hot_net_count",
        f"{prefix}.fanout.top_hot_nets[].fanout",
        f"{prefix}.fanout.top_hot_nets[].critical_group_coverage",
        f"{prefix}.route_branches[].fanout",
        f"{prefix}.route_branches[].appears_in_path_count",
    ]
    fanout = group.get("fanout")
    branches = group.get("route_branches")
    missing_sources: list[str] = []
    fanout_triggers: list[dict[str, Any]] = []
    branch_triggers: list[dict[str, Any]] = []
    fanout_source_seen = isinstance(fanout, Mapping) and bool(fanout)
    branch_source_seen = isinstance(branches, Sequence) and not isinstance(
        branches,
        (str, bytes, bytearray),
    ) and bool(branches)

    if isinstance(fanout, Mapping):
        hot_net_count = _optional_nested_int(
            fanout,
            ("hot_net_count",),
            f"{prefix}.fanout.hot_net_count",
            missing_sources,
        )
        top_hot_nets = fanout.get("top_hot_nets")
        if isinstance(top_hot_nets, Sequence) and not isinstance(
            top_hot_nets,
            (str, bytes, bytearray),
        ):
            for net_index, hot_net in enumerate(top_hot_nets):
                if not isinstance(hot_net, Mapping):
                    raise EvidenceFlagError(
                        f"{prefix}.fanout.top_hot_nets[{net_index}] "
                        "must be an object"
                    )
                net_prefix = f"{prefix}.fanout.top_hot_nets[{net_index}]"
                net_missing: list[str] = []
                coverage = _optional_nested_int(
                    hot_net,
                    ("critical_group_coverage",),
                    f"{net_prefix}.critical_group_coverage",
                    net_missing,
                )
                net_fanout = _optional_nested_int(
                    hot_net,
                    ("fanout",),
                    f"{net_prefix}.fanout",
                    net_missing,
                )
                if net_missing:
                    continue
                if (
                    hot_net_count is not None
                    and hot_net_count > 0
                    and coverage is not None
                    and coverage > 0
                ):
                    fanout_triggers.append(
                        _hot_net_trigger(
                            hot_net=hot_net,
                            net_index=net_index,
                            fanout=net_fanout,
                            coverage=coverage,
                        )
                    )
        elif hot_net_count is not None and hot_net_count > 0:
            missing_sources.append(f"{prefix}.fanout.top_hot_nets")

    if isinstance(branches, Sequence) and not isinstance(
        branches,
        (str, bytes, bytearray),
    ):
        for branch_index, branch in enumerate(branches):
            if not isinstance(branch, Mapping):
                raise EvidenceFlagError(
                    f"{prefix}.route_branches[{branch_index}] must be an object"
                )
            branch_prefix = f"{prefix}.route_branches[{branch_index}]"
            branch_missing: list[str] = []
            branch_fanout = _optional_nested_int(
                branch,
                ("fanout",),
                f"{branch_prefix}.fanout",
                branch_missing,
            )
            appears_in_path_count = _optional_nested_int(
                branch,
                ("appears_in_path_count",),
                f"{branch_prefix}.appears_in_path_count",
                branch_missing,
            )
            if branch_missing:
                continue
            if (
                branch_fanout is not None
                and appears_in_path_count is not None
                and branch_fanout >= config.high_fanout_min
                and appears_in_path_count > 0
            ):
                branch_triggers.append(
                    _branch_trigger(
                        branch=branch,
                        branch_index=branch_index,
                        fields={
                            "fanout": branch_fanout,
                            "appears_in_path_count": appears_in_path_count,
                        },
                    )
                )

    if not fanout_source_seen and not branch_source_seen:
        missing_sources.append(f"{prefix}.fanout")
        missing_sources.append(f"{prefix}.route_branches")
    status = (
        _STATUS_COMPUTED
        if fanout_source_seen or branch_source_seen
        else _STATUS_SOURCE_UNAVAILABLE
    )
    return _flag_diagnostic(
        value=bool(fanout_triggers or branch_triggers),
        status=status,
        rule=(
            "fanout.hot_net_count > 0 with covered top_hot_nets or a route "
            "branch has fanout >= configured threshold and appears in a path"
        ),
        evidence_paths=evidence_paths,
        thresholds={
            "high_fanout_min": config.high_fanout_min,
        },
        trigger={
            "fanout_hot_nets": fanout_triggers[
                : config.diagnostic_trigger_sample_limit
            ],
            "route_branches": branch_triggers[
                : config.diagnostic_trigger_sample_limit
            ],
        },
        missing_sources=missing_sources,
    )


def _evaluate_logic_depth_extreme_relative_to_sample(
    group: Mapping[str, Any],
    global_context: Mapping[str, Any],
    config: EvidenceFlagConfig,
    *,
    group_index: int,
) -> dict[str, Any]:
    prefix = f"candidate_path_groups[{group_index}]"
    evidence_paths = [
        f"{prefix}.timing.logic_levels.max",
    ]
    missing_sources: list[str] = []
    logic_levels_max = _optional_nested_number(
        group,
        ("timing", "logic_levels", "max"),
        evidence_paths[0],
        missing_sources,
    )
    threshold, policy, sample_path = _logic_level_sample_threshold(
        global_context,
        config,
        missing_sources,
    )
    if sample_path is not None:
        evidence_paths.append(sample_path)
    else:
        evidence_paths.append("global_context.critical_sample_distribution.logic_levels")

    if logic_levels_max is None or threshold is None:
        return _flag_diagnostic(
            value=False,
            status=_STATUS_SOURCE_UNAVAILABLE,
            rule=(
                "timing.logic_levels.max and a critical-sample logic-depth "
                "reference must be available"
            ),
            evidence_paths=evidence_paths,
            thresholds={
                "logic_depth_policy": policy,
                "logic_level_delta": config.logic_level_delta,
            },
            missing_sources=missing_sources,
        )
    value = logic_levels_max >= threshold
    return _flag_diagnostic(
        value=value,
        status=_STATUS_COMPUTED,
        rule=(
            "timing.logic_levels.max >= selected critical-sample logic-depth "
            "threshold"
        ),
        evidence_paths=evidence_paths,
        thresholds={
            "logic_depth_policy": policy,
            "logic_level_threshold": threshold,
            "logic_level_delta": config.logic_level_delta,
        },
        trigger={
            "logic_levels_max": logic_levels_max,
            "logic_level_threshold": threshold,
            "threshold_met": value,
        },
    )


def _evaluate_hold_margin_available_for_selector(
    group: Mapping[str, Any],
    global_context: Mapping[str, Any],
    config: EvidenceFlagConfig,
    *,
    group_index: int,
) -> dict[str, Any]:
    prefix = f"candidate_path_groups[{group_index}]"
    evidence_paths = [
        f"{prefix}.timing.hold_slack_ns_for_selector.collected",
        f"{prefix}.timing.hold_slack_ns_for_selector.min",
    ]
    missing_sources: list[str] = []
    collected = _optional_nested_bool(
        group,
        ("timing", "hold_slack_ns_for_selector", "collected"),
        evidence_paths[0],
        missing_sources,
    )
    hold_min = _optional_nested_number(
        group,
        ("timing", "hold_slack_ns_for_selector", "min"),
        evidence_paths[1],
        missing_sources,
    )
    baseline_hold = _global_baseline_hold(global_context)
    if baseline_hold:
        evidence_paths.extend(baseline_hold["evidence_paths"])

    if collected is not True or hold_min is None:
        return _flag_diagnostic(
            value=False,
            status=_STATUS_SOURCE_UNAVAILABLE,
            rule=(
                "selector-specific hold slack must be collected and have a "
                "finite minimum value"
            ),
            evidence_paths=evidence_paths,
            thresholds={
                "hold_slack_min_ns": config.hold_slack_min_ns,
            },
            trigger={
                "selector_hold_collected": collected,
                "global_hold_supporting_context": baseline_hold.get("values", {}),
            },
            missing_sources=missing_sources,
        )
    value = hold_min >= config.hold_slack_min_ns
    return _flag_diagnostic(
        value=value,
        status=_STATUS_COMPUTED,
        rule=(
            "timing.hold_slack_ns_for_selector.collected is true and "
            "timing.hold_slack_ns_for_selector.min >= configured margin"
        ),
        evidence_paths=evidence_paths,
        thresholds={
            "hold_slack_min_ns": config.hold_slack_min_ns,
        },
        trigger={
            "selector_hold_slack_min_ns": hold_min,
            "selector_hold_collected": collected,
            "global_hold_supporting_context": baseline_hold.get("values", {}),
            "threshold_met": value,
        },
    )


def _net_delay_sample_reference(
    global_context: Mapping[str, Any],
    missing_sources: list[str],
) -> tuple[float | None, str, str | None]:
    p90_path = "global_context.critical_sample_distribution.net_delay_percent.p90"
    median_path = (
        "global_context.critical_sample_distribution.net_delay_percent.median"
    )
    p90 = _optional_nested_number(
        global_context,
        ("critical_sample_distribution", "net_delay_percent", "p90"),
        p90_path,
        missing_sources,
    )
    if p90 is not None:
        return p90, ">= p90 minus tolerance when available", p90_path
    median = _optional_nested_number(
        global_context,
        ("critical_sample_distribution", "net_delay_percent", "median"),
        median_path,
        missing_sources,
    )
    if median is not None:
        return median, ">= median minus tolerance because p90 is unavailable", median_path
    return None, "absolute_threshold_only_global_sample_unavailable", None


def _logic_level_sample_threshold(
    global_context: Mapping[str, Any],
    config: EvidenceFlagConfig,
    missing_sources: list[str],
) -> tuple[float | None, str, str | None]:
    p90_path = "global_context.critical_sample_distribution.logic_levels.p90"
    max_path = "global_context.critical_sample_distribution.logic_levels.max"
    median_path = "global_context.critical_sample_distribution.logic_levels.median"
    p90 = _optional_nested_number(
        global_context,
        ("critical_sample_distribution", "logic_levels", "p90"),
        p90_path,
        missing_sources,
    )
    if p90 is not None:
        return p90, ">= critical sample p90 logic levels", p90_path
    sample_max = _optional_nested_number(
        global_context,
        ("critical_sample_distribution", "logic_levels", "max"),
        max_path,
        missing_sources,
    )
    if sample_max is not None:
        return sample_max, ">= critical sample max logic levels", max_path
    sample_median = _optional_nested_number(
        global_context,
        ("critical_sample_distribution", "logic_levels", "median"),
        median_path,
        missing_sources,
    )
    if sample_median is not None:
        return (
            sample_median + config.logic_level_delta,
            ">= critical sample median logic levels plus configured delta",
            median_path,
        )
    return None, "source_unavailable", None


def _vivado_congestion_triggers(
    overlap: Mapping[str, Any],
    prefix: str,
    missing_sources: list[str],
) -> list[dict[str, Any]]:
    vivado = overlap.get("vivado")
    if not isinstance(vivado, Mapping):
        missing_sources.append(f"{prefix}.congestion_and_pressure_overlap.vivado")
        return []
    collected = _optional_nested_bool(
        vivado,
        ("collected",),
        f"{prefix}.congestion_and_pressure_overlap.vivado.collected",
        missing_sources,
    )
    areas = vivado.get("areas")
    if not isinstance(areas, Sequence) or isinstance(areas, (str, bytes, bytearray)):
        if collected is True:
            missing_sources.append(
                f"{prefix}.congestion_and_pressure_overlap.vivado.areas"
            )
        return []
    triggers: list[dict[str, Any]] = []
    for area_index, area in enumerate(areas):
        if not isinstance(area, Mapping):
            raise EvidenceFlagError(
                f"{prefix}.congestion_and_pressure_overlap.vivado."
                f"areas[{area_index}] must be an object"
            )
        area_prefix = (
            f"{prefix}.congestion_and_pressure_overlap.vivado.areas[{area_index}]"
        )
        fraction = _optional_nested_number(
            area,
            ("fraction_route_pips_inside",),
            f"{area_prefix}.fraction_route_pips_inside",
            [],
        )
        route_pips = _optional_nested_int(
            area,
            ("num_path_route_pips_inside",),
            f"{area_prefix}.num_path_route_pips_inside",
            [],
        )
        cells = _optional_nested_int(
            area,
            ("num_path_cells_inside",),
            f"{area_prefix}.num_path_cells_inside",
            [],
        )
        if (
            collected is True
            and (
                (fraction is not None and fraction > 0.0)
                or (route_pips is not None and route_pips > 0)
                or (cells is not None and cells > 0)
            )
        ):
            triggers.append(
                {
                    "area_index": area_index,
                    "area_id": _optional_string(area.get("area_id")),
                    "fraction_route_pips_inside": fraction,
                    "num_path_route_pips_inside": route_pips,
                    "num_path_cells_inside": cells,
                }
            )
    return triggers


def _rapidwright_pressure_triggers(
    overlap: Mapping[str, Any],
    prefix: str,
    missing_sources: list[str],
) -> list[dict[str, Any]]:
    pressure = overlap.get("rapidwright_pressure")
    if not isinstance(pressure, Mapping):
        missing_sources.append(
            f"{prefix}.congestion_and_pressure_overlap.rapidwright_pressure"
        )
        return []
    computed = _optional_nested_bool(
        pressure,
        ("computed",),
        f"{prefix}.congestion_and_pressure_overlap.rapidwright_pressure.computed",
        missing_sources,
    )
    regions = pressure.get("regions")
    if not isinstance(regions, Sequence) or isinstance(regions, (str, bytes, bytearray)):
        if computed is True:
            missing_sources.append(
                f"{prefix}.congestion_and_pressure_overlap."
                "rapidwright_pressure.regions"
            )
        return []
    triggers: list[dict[str, Any]] = []
    for region_index, region in enumerate(regions):
        if not isinstance(region, Mapping):
            raise EvidenceFlagError(
                f"{prefix}.congestion_and_pressure_overlap.rapidwright_pressure."
                f"regions[{region_index}] must be an object"
            )
        region_prefix = (
            f"{prefix}.congestion_and_pressure_overlap.rapidwright_pressure."
            f"regions[{region_index}]"
        )
        pips_inside = _optional_nested_int(
            region,
            ("path_group_pips_inside_region",),
            f"{region_prefix}.path_group_pips_inside_region",
            [],
        )
        fraction = _optional_nested_number(
            region,
            ("fraction_worst_path_pips_inside",),
            f"{region_prefix}.fraction_worst_path_pips_inside",
            [],
        )
        if (
            computed is True
            and (
                (pips_inside is not None and pips_inside > 0)
                or (fraction is not None and fraction > 0.0)
            )
        ):
            triggers.append(
                {
                    "region_index": region_index,
                    "region_id": _optional_string(region.get("region_id")),
                    "path_group_pips_inside_region": pips_inside,
                    "fraction_worst_path_pips_inside": fraction,
                }
            )
    return triggers


def _global_baseline_hold(global_context: Mapping[str, Any]) -> dict[str, Any]:
    values: dict[str, Any] = {}
    evidence_paths: list[str] = []
    for field in ("whs_ns", "ths_ns", "num_failing_endpoints"):
        path = f"global_context.baseline_timing.hold.{field}"
        value = _nested_value(global_context, ("baseline_timing", "hold", field))
        if value is _MISSING:
            continue
        if field == "num_failing_endpoints":
            if isinstance(value, int) and not isinstance(value, bool):
                values[field] = value
                evidence_paths.append(path)
            continue
        values[field] = _finite_number(value, path)
        evidence_paths.append(path)
    return {"values": values, "evidence_paths": evidence_paths}


def _branch_trigger(
    *,
    branch: Mapping[str, Any],
    branch_index: int,
    fields: Mapping[str, Any],
) -> dict[str, Any]:
    result = {
        "branch_index": branch_index,
        "net": _optional_string(branch.get("net")),
        "sink_pin": _optional_string(branch.get("sink_pin")),
    }
    result.update(dict(fields))
    return result


def _hot_net_trigger(
    *,
    hot_net: Mapping[str, Any],
    net_index: int,
    fanout: int | None,
    coverage: int,
) -> dict[str, Any]:
    return {
        "top_hot_net_index": net_index,
        "net": _optional_string(hot_net.get("net")),
        "fanout": fanout,
        "critical_group_coverage": coverage,
    }


def _flag_diagnostic(
    *,
    value: bool,
    status: str,
    rule: str,
    evidence_paths: Sequence[str],
    thresholds: Mapping[str, Any],
    missing_sources: Sequence[str] = (),
    trigger: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    if status not in {
        _STATUS_COMPUTED,
        _STATUS_SOURCE_UNAVAILABLE,
        _STATUS_NOT_COMPUTED,
    }:
        raise EvidenceFlagError(f"Unsupported evidence flag status: {status}")
    if not rule.strip():
        raise EvidenceFlagError("Evidence flag diagnostic rule must be non-empty")
    if not evidence_paths:
        raise EvidenceFlagError("Evidence flag diagnostic needs evidence paths")
    diagnostic: dict[str, Any] = {
        "value": bool(value),
        "status": status,
        "rule": rule,
        "evidence_paths": sorted(set(evidence_paths)),
        "thresholds": dict(thresholds),
    }
    if missing_sources:
        diagnostic["missing_sources"] = sorted(set(missing_sources))
    if trigger is not None:
        diagnostic["trigger"] = _drop_none_values(trigger)
    return diagnostic


def _drop_none_values(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {
            key: _drop_none_values(item)
            for key, item in value.items()
            if item is not None
        }
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [_drop_none_values(item) for item in value]
    return value


def _coerce_config(
    config: EvidenceFlagConfig | Mapping[str, Any] | None,
) -> EvidenceFlagConfig:
    if config is None:
        return EvidenceFlagConfig()
    if isinstance(config, EvidenceFlagConfig):
        return config
    if not isinstance(config, Mapping):
        raise EvidenceFlagError("config must be an EvidenceFlagConfig or mapping")
    defaults = EvidenceFlagConfig()
    return EvidenceFlagConfig(
        net_delay_percent_min=_finite_number(
            config.get("net_delay_percent_min", defaults.net_delay_percent_min),
            "config.net_delay_percent_min",
        ),
        net_delay_percent_relative_tolerance=_finite_number(
            config.get(
                "net_delay_percent_relative_tolerance",
                defaults.net_delay_percent_relative_tolerance,
            ),
            "config.net_delay_percent_relative_tolerance",
        ),
        detour_ratio_min=_finite_number(
            config.get("detour_ratio_min", defaults.detour_ratio_min),
            "config.detour_ratio_min",
        ),
        route_pip_count_min=_finite_int(
            config.get("route_pip_count_min", defaults.route_pip_count_min),
            "config.route_pip_count_min",
        ),
        high_fanout_min=_finite_int(
            config.get("high_fanout_min", defaults.high_fanout_min),
            "config.high_fanout_min",
        ),
        logic_level_delta=_finite_number(
            config.get("logic_level_delta", defaults.logic_level_delta),
            "config.logic_level_delta",
        ),
        hold_slack_min_ns=_finite_number(
            config.get("hold_slack_min_ns", defaults.hold_slack_min_ns),
            "config.hold_slack_min_ns",
        ),
    )


def _snapshot_payload(snapshot: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(snapshot, Mapping):
        raise EvidenceFlagError("snapshot must be an object")
    if snapshot.get("schema_version") != CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION:
        raise EvidenceFlagError(
            "snapshot schema_version must be "
            f"{CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION!r}"
        )
    return deepcopy(dict(snapshot))


def _candidate_groups(snapshot: Mapping[str, Any]) -> list[dict[str, Any]]:
    groups = snapshot.get("candidate_path_groups")
    if not isinstance(groups, list):
        raise EvidenceFlagError("candidate_path_groups must be a list")
    result: list[dict[str, Any]] = []
    for index, group in enumerate(groups):
        if not isinstance(group, Mapping):
            raise EvidenceFlagError(
                f"candidate_path_groups[{index}] must be an object"
            )
        result.append(group if isinstance(group, dict) else dict(group))
    return result


def _validate_derived_evidence_flags(
    snapshot: Mapping[str, Any],
    diagnostics: Mapping[str, Any],
) -> None:
    groups = _candidate_groups(snapshot)
    diagnostic_groups = diagnostics.get("candidate_groups")
    if not isinstance(diagnostic_groups, Sequence) or isinstance(
        diagnostic_groups,
        (str, bytes, bytearray),
    ):
        raise EvidenceFlagError("evidence flag diagnostics must include groups")
    diagnostics_by_id: dict[str, Mapping[str, Any]] = {}
    for entry in diagnostic_groups:
        if not isinstance(entry, Mapping):
            raise EvidenceFlagError("diagnostic group entries must be objects")
        group_id = _non_empty_string(
            entry.get("candidate_group_id"),
            "diagnostics.candidate_group_id",
        )
        if group_id in diagnostics_by_id:
            raise EvidenceFlagError(f"Duplicate evidence flag diagnostics: {group_id}")
        diagnostics_by_id[group_id] = entry

    for index, group in enumerate(groups):
        group_id = _non_empty_string(
            group.get("candidate_group_id"),
            f"candidate_path_groups[{index}].candidate_group_id",
        )
        flags = group.get("derived_evidence_flags")
        if not isinstance(flags, Mapping):
            raise EvidenceFlagError(f"{group_id}.derived_evidence_flags must be an object")
        if set(flags.keys()) != set(EVIDENCE_FLAG_NAMES):
            raise EvidenceFlagError(
                f"{group_id}.derived_evidence_flags must contain the required flags"
            )
        for flag_name in EVIDENCE_FLAG_NAMES:
            if not isinstance(flags.get(flag_name), bool):
                raise EvidenceFlagError(f"{group_id}.{flag_name} must be boolean")
        diagnostic_entry = diagnostics_by_id.get(group_id)
        if diagnostic_entry is None:
            raise EvidenceFlagError(f"Missing evidence flag diagnostics for {group_id}")
        diagnostic_flags = diagnostic_entry.get("flags")
        if not isinstance(diagnostic_flags, Mapping):
            raise EvidenceFlagError(f"{group_id} diagnostic flags must be an object")
        if set(diagnostic_flags.keys()) != set(EVIDENCE_FLAG_NAMES):
            raise EvidenceFlagError(f"{group_id} diagnostic flags are incomplete")
        for flag_name in EVIDENCE_FLAG_NAMES:
            diagnostic = diagnostic_flags.get(flag_name)
            if not isinstance(diagnostic, Mapping):
                raise EvidenceFlagError(
                    f"{group_id}.{flag_name} diagnostic must be an object"
                )
            if diagnostic.get("value") != flags[flag_name]:
                raise EvidenceFlagError(
                    f"{group_id}.{flag_name} diagnostic value drifted"
                )
            status = diagnostic.get("status")
            if status == _STATUS_COMPUTED and not diagnostic.get("evidence_paths"):
                raise EvidenceFlagError(
                    f"{group_id}.{flag_name} computed diagnostic lacks evidence paths"
                )
            _validate_rule_text(flag_name, diagnostic.get("rule"))


def _validate_rule_text(flag_name: str, rule: Any) -> None:
    if not isinstance(rule, str) or not rule.strip():
        raise EvidenceFlagError(f"{flag_name} diagnostic rule must be non-empty")
    forbidden_terms = (
        "root_cause",
        "recommended_action",
        "action_score",
        "routing_score",
        "should_run",
        "safe_to_optimize",
        "phys_opt_design",
    )
    haystack = f"{flag_name} {rule}".lower()
    for term in forbidden_terms:
        if term in haystack:
            raise EvidenceFlagError(
                f"{flag_name} diagnostic rule contains action-oriented term {term!r}"
            )


def _optional_nested_number(
    root: Mapping[str, Any],
    path: Sequence[str],
    field_path: str,
    missing_sources: list[str],
) -> float | None:
    value = _nested_value(root, path)
    if value is _MISSING:
        missing_sources.append(field_path)
        return None
    return _finite_number(value, field_path)


def _optional_nested_int(
    root: Mapping[str, Any],
    path: Sequence[str],
    field_path: str,
    missing_sources: list[str],
) -> int | None:
    value = _nested_value(root, path)
    if value is _MISSING:
        missing_sources.append(field_path)
        return None
    result = _finite_int(value, field_path)
    if result < 0:
        raise EvidenceFlagError(f"{field_path} must be non-negative")
    return result


def _optional_nested_bool(
    root: Mapping[str, Any],
    path: Sequence[str],
    field_path: str,
    missing_sources: list[str],
) -> bool | None:
    value = _nested_value(root, path)
    if value is _MISSING:
        missing_sources.append(field_path)
        return None
    if not isinstance(value, bool):
        raise EvidenceFlagError(f"{field_path} must be boolean")
    return value


def _nested_value(root: Mapping[str, Any], path: Sequence[str]) -> Any:
    current: Any = root
    for part in path:
        if not isinstance(current, Mapping) or part not in current:
            return _MISSING
        current = current[part]
    return current


def _finite_number(value: Any, field: str) -> float:
    if isinstance(value, bool) or value is None:
        raise EvidenceFlagError(f"{field} must be a finite number")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise EvidenceFlagError(f"{field} must be a finite number") from exc
    if not math.isfinite(result):
        raise EvidenceFlagError(f"{field} must be finite")
    return result


def _finite_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or value is None:
        raise EvidenceFlagError(f"{field} must be an integer")
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise EvidenceFlagError(f"{field} must be an integer") from exc
    if float(result) != _finite_number(value, field):
        raise EvidenceFlagError(f"{field} must be an integer")
    return result


def _validate_finite_number(value: Any, field: str) -> None:
    _finite_number(value, field)


def _validate_non_negative_number(value: Any, field: str) -> None:
    if _finite_number(value, field) < 0.0:
        raise EvidenceFlagError(f"{field} must be non-negative")


def _validate_minimum_number(value: Any, field: str, minimum: float) -> None:
    if _finite_number(value, field) < minimum:
        raise EvidenceFlagError(f"{field} must be >= {minimum}")


def _validate_non_negative_int(value: Any, field: str) -> None:
    if _finite_int(value, field) < 0:
        raise EvidenceFlagError(f"{field} must be non-negative")


def _validate_positive_int(value: Any, field: str) -> None:
    if _finite_int(value, field) < 1:
        raise EvidenceFlagError(f"{field} must be positive")


def _non_empty_string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise EvidenceFlagError(f"{field} must be a non-empty string")
    return value.strip()


def _optional_string(value: Any) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _copy_json_like(value: Any) -> Any:
    return deepcopy(value)


def _validate_finite_json(value: Any, *, path: str = "$") -> None:
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return
    if isinstance(value, int):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise EvidenceFlagError(f"Non-finite JSON number at {path}")
        return
    if isinstance(value, Mapping):
        for key, item in value.items():
            if not isinstance(key, str):
                raise EvidenceFlagError(f"Non-string JSON key at {path}")
            _validate_finite_json(item, path=f"{path}.{key}")
        return
    if isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        for index, item in enumerate(value):
            _validate_finite_json(item, path=f"{path}[{index}]")
        return
    raise EvidenceFlagError(
        f"Unsupported JSON value at {path}: {type(value).__name__}"
    )
