from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from fpl26_agent.features.contracts import (
    CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION,
    CandidatePathSelector,
    candidate_group_id_for_selector,
    canonical_selector_json,
    canonical_selector_sha256_prefix,
    generated_vivado_path_group_name_for_selector,
)
from fpl26_agent.features.vivado_timing import (
    VIVADO_CRITICAL_PATH_EXPORT_SCHEMA,
    VivadoCriticalPathExport,
    VivadoCriticalPathRecord,
)


GROUP_KIND_EXACT_SOURCE_TO_ENDPOINT = "exact_source_to_endpoint"
SELECTOR_POLICY_SETUP_SAME_CLOCK_EXACT_PINS = "setup_same_clock_exact_pins"
TIMING_SOURCE = "Vivado critical path export"
TIMING_SAMPLE_SCOPE = "top_setup_paths_export_only"


class CandidateGroupBuildError(ValueError):
    """Raised when critical-path records cannot form candidate groups."""


@dataclass(frozen=True)
class _PathView:
    path_rank: int
    slack_ns: float
    requirement_ns: float
    datapath_delay_ns: float
    net_delay_ns: float
    logic_delay_ns: float
    net_delay_percent: float
    logic_delay_percent: float
    logic_levels: int
    original_vivado_clock_group: str
    timing_startpoint_pin: str
    timing_endpoint_pin: str
    first_data_source_pin: str
    setup_clock_skew_ns: float | None
    clock_pessimism_ns: float | None


@dataclass(frozen=True)
class _CandidateGroup:
    selector: CandidatePathSelector
    candidate_group_id: str
    generated_vivado_path_group_name: str
    paths: tuple[_PathView, ...]

    @property
    def worst_slack_ns(self) -> float:
        return min(path.slack_ns for path in self.paths)

    @property
    def tns_ns(self) -> float:
        return sum(path.slack_ns for path in self.paths if path.slack_ns < 0.0)

    @property
    def failing_path_count(self) -> int:
        return sum(1 for path in self.paths if path.slack_ns < 0.0)

    @property
    def contains_absolute_worst_path(self) -> bool:
        return any(path.path_rank == 1 for path in self.paths)


def build_candidate_path_group_snapshot(
    vivado_export: VivadoCriticalPathExport | Mapping[str, Any],
    *,
    iteration: int,
    top_k: int,
) -> dict[str, Any]:
    if not isinstance(iteration, int) or isinstance(iteration, bool) or iteration < 0:
        raise CandidateGroupBuildError("iteration must be a non-negative integer")
    if not isinstance(top_k, int) or isinstance(top_k, bool) or top_k < 1:
        raise CandidateGroupBuildError("top_k must be a positive integer")

    target_clock, paths = _coerce_vivado_export(vivado_export)
    if not paths:
        return _empty_snapshot(target_clock=target_clock, iteration=iteration)

    groups = _rank_candidate_groups(_group_paths_by_selector(target_clock, paths))
    emitted_groups = groups[:top_k]
    most_critical_group = next(
        (group for group in groups if group.contains_absolute_worst_path),
        None,
    )
    if most_critical_group is None:
        raise CandidateGroupBuildError("No candidate group contains Vivado path_rank 1")
    current_most_critical_group_id = most_critical_group.candidate_group_id
    if all(
        group.candidate_group_id != current_most_critical_group_id
        for group in emitted_groups
    ):
        raise CandidateGroupBuildError(
            "Top-K candidate groups did not include the rank-1 Vivado path group"
        )
    return {
        "schema_version": CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION,
        "iteration": iteration,
        "target_clock": target_clock,
        "current_most_critical_group_id": current_most_critical_group_id,
        "candidate_path_groups": [
            _candidate_group_to_dict(
                group,
                current_rank=index,
                current_most_critical_group_id=current_most_critical_group_id,
            )
            for index, group in enumerate(emitted_groups, start=1)
        ],
        "cross_group_context": {
            "reference_group_id": current_most_critical_group_id,
            "definition": (
                "Cross-group context is not computed for this timing-only snapshot."
            ),
            "relationships": [],
        },
    }


def _empty_snapshot(*, target_clock: str, iteration: int) -> dict[str, Any]:
    return {
        "schema_version": CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION,
        "iteration": iteration,
        "target_clock": target_clock,
        "current_most_critical_group_id": None,
        "candidate_path_groups": [],
        "cross_group_context": {
            "reference_group_id": None,
            "definition": "No candidate groups were built because the Vivado export had no paths.",
            "relationships": [],
        },
    }


def _coerce_vivado_export(
    vivado_export: VivadoCriticalPathExport | Mapping[str, Any],
) -> tuple[str, tuple[_PathView, ...]]:
    if isinstance(vivado_export, VivadoCriticalPathExport):
        return vivado_export.target_clock, tuple(
            _path_view_from_record(path) for path in vivado_export.paths
        )
    if isinstance(vivado_export, Mapping):
        schema = vivado_export.get("vivado_path_export_schema")
        if schema != VIVADO_CRITICAL_PATH_EXPORT_SCHEMA:
            raise CandidateGroupBuildError(
                "vivado_path_export_schema must be "
                f"{VIVADO_CRITICAL_PATH_EXPORT_SCHEMA!r}"
            )
        target_clock = _non_empty_string(vivado_export.get("target_clock"), "target_clock")
        raw_paths = vivado_export.get("paths")
        if not isinstance(raw_paths, Sequence) or isinstance(
            raw_paths,
            (str, bytes, bytearray),
        ):
            raise CandidateGroupBuildError("vivado_export.paths must be a list")
        return target_clock, tuple(
            _path_view_from_mapping(path, index)
            for index, path in enumerate(raw_paths)
        )
    raise CandidateGroupBuildError(
        "vivado_export must be a VivadoCriticalPathExport or mapping"
    )


def _path_view_from_record(path: VivadoCriticalPathRecord) -> _PathView:
    if path.first_data_source_pin is None:
        raise CandidateGroupBuildError(
            f"Path rank {path.path_rank} has no first_data_source_pin"
        )
    return _PathView(
        path_rank=path.path_rank,
        slack_ns=_finite_float(path.slack_ns, "slack_ns"),
        requirement_ns=_finite_float(path.requirement_ns, "requirement_ns"),
        datapath_delay_ns=_finite_float(path.datapath_delay_ns, "datapath_delay_ns"),
        net_delay_ns=_finite_float(path.net_delay_ns, "net_delay_ns"),
        logic_delay_ns=_finite_float(path.logic_delay_ns, "logic_delay_ns"),
        net_delay_percent=_finite_float(path.net_delay_percent, "net_delay_percent"),
        logic_delay_percent=_finite_float(
            path.logic_delay_percent,
            "logic_delay_percent",
        ),
        logic_levels=_finite_int(path.logic_levels, "logic_levels"),
        original_vivado_clock_group=_non_empty_string(
            path.original_vivado_clock_group,
            "original_vivado_clock_group",
        ),
        timing_startpoint_pin=_non_empty_string(
            path.timing_startpoint_pin,
            "timing_startpoint_pin",
        ),
        timing_endpoint_pin=_non_empty_string(
            path.timing_endpoint_pin,
            "timing_endpoint_pin",
        ),
        first_data_source_pin=_non_empty_string(
            path.first_data_source_pin,
            "first_data_source_pin",
        ),
        setup_clock_skew_ns=_optional_finite_float(
            path.setup_clock_skew_ns,
            "setup_clock_skew_ns",
        ),
        clock_pessimism_ns=_optional_finite_float(
            path.clock_pessimism_ns,
            "clock_pessimism_ns",
        ),
    )


def _path_view_from_mapping(path: Any, index: int) -> _PathView:
    if not isinstance(path, Mapping):
        raise CandidateGroupBuildError(f"paths[{index}] must be an object")
    first_data_source_pin = path.get("first_data_source_pin")
    if first_data_source_pin is None:
        raise CandidateGroupBuildError(
            f"paths[{index}] has no first_data_source_pin"
        )
    return _PathView(
        path_rank=_finite_int(path.get("path_rank"), f"paths[{index}].path_rank"),
        slack_ns=_finite_float(path.get("slack_ns"), f"paths[{index}].slack_ns"),
        requirement_ns=_finite_float(
            path.get("requirement_ns"),
            f"paths[{index}].requirement_ns",
        ),
        datapath_delay_ns=_finite_float(
            path.get("datapath_delay_ns"),
            f"paths[{index}].datapath_delay_ns",
        ),
        net_delay_ns=_finite_float(
            path.get("net_delay_ns"),
            f"paths[{index}].net_delay_ns",
        ),
        logic_delay_ns=_finite_float(
            path.get("logic_delay_ns"),
            f"paths[{index}].logic_delay_ns",
        ),
        net_delay_percent=_finite_float(
            path.get("net_delay_percent"),
            f"paths[{index}].net_delay_percent",
        ),
        logic_delay_percent=_finite_float(
            path.get("logic_delay_percent"),
            f"paths[{index}].logic_delay_percent",
        ),
        logic_levels=_finite_int(
            path.get("logic_levels"),
            f"paths[{index}].logic_levels",
        ),
        original_vivado_clock_group=_non_empty_string(
            path.get("original_vivado_clock_group"),
            f"paths[{index}].original_vivado_clock_group",
        ),
        timing_startpoint_pin=_non_empty_string(
            path.get("timing_startpoint_pin"),
            f"paths[{index}].timing_startpoint_pin",
        ),
        timing_endpoint_pin=_non_empty_string(
            path.get("timing_endpoint_pin"),
            f"paths[{index}].timing_endpoint_pin",
        ),
        first_data_source_pin=_non_empty_string(
            first_data_source_pin,
            f"paths[{index}].first_data_source_pin",
        ),
        setup_clock_skew_ns=_optional_finite_float(
            path.get("setup_clock_skew_ns"),
            f"paths[{index}].setup_clock_skew_ns",
        ),
        clock_pessimism_ns=_optional_finite_float(
            path.get("clock_pessimism_ns"),
            f"paths[{index}].clock_pessimism_ns",
        ),
    )


def _group_paths_by_selector(
    target_clock: str,
    paths: tuple[_PathView, ...],
) -> list[_CandidateGroup]:
    grouped: dict[str, list[_PathView]] = {}
    selectors: dict[str, CandidatePathSelector] = {}
    for path in paths:
        selector = CandidatePathSelector(
            target_clock=target_clock,
            group_kind=GROUP_KIND_EXACT_SOURCE_TO_ENDPOINT,
            timing_startpoint_pin=path.timing_startpoint_pin,
            first_data_source_pin=path.first_data_source_pin,
            through_data_pins=[],
            timing_endpoint_pins=[path.timing_endpoint_pin],
            selector_policy=SELECTOR_POLICY_SETUP_SAME_CLOCK_EXACT_PINS,
        )
        selector_json = canonical_selector_json(selector)
        grouped.setdefault(selector_json, []).append(path)
        selectors[selector_json] = selector
    result: list[_CandidateGroup] = []
    for selector_json in sorted(grouped):
        selector = selectors[selector_json]
        result.append(
            _CandidateGroup(
                selector=selector,
                candidate_group_id=candidate_group_id_for_selector(selector),
                generated_vivado_path_group_name=(
                    generated_vivado_path_group_name_for_selector(selector)
                ),
                paths=tuple(
                    sorted(grouped[selector_json], key=lambda item: item.path_rank)
                ),
            )
        )
    return result


def _rank_candidate_groups(groups: list[_CandidateGroup]) -> list[_CandidateGroup]:
    return sorted(
        groups,
        key=lambda group: (
            group.worst_slack_ns,
            group.tns_ns,
            -group.failing_path_count,
            group.candidate_group_id,
        ),
    )


def _candidate_group_to_dict(
    group: _CandidateGroup,
    *,
    current_rank: int,
    current_most_critical_group_id: str,
) -> dict[str, Any]:
    return {
        "candidate_group_id": group.candidate_group_id,
        "generated_vivado_path_group_name": group.generated_vivado_path_group_name,
        "original_vivado_clock_group": group.paths[0].original_vivado_clock_group,
        "current_rank": current_rank,
        "contains_current_absolute_worst_path": (
            group.candidate_group_id == current_most_critical_group_id
        ),
        "selector": _selector_to_dict(group.selector),
        "timing": _timing_to_dict(group.paths),
    }


def _selector_to_dict(selector: CandidatePathSelector) -> dict[str, Any]:
    payload = selector.to_canonical_dict()
    payload["canonical_selector_json_sha256_prefix"] = (
        canonical_selector_sha256_prefix(selector)
    )
    payload["generated_group_path_tcl"] = None
    payload["validation"] = {
        "collected": False,
        "reason": "selector_validation_not_implemented_yet",
    }
    return payload


def _timing_to_dict(paths: tuple[_PathView, ...]) -> dict[str, Any]:
    setup_clock_skews = [
        path.setup_clock_skew_ns
        for path in paths
        if path.setup_clock_skew_ns is not None
    ]
    clock_pessimism = [
        path.clock_pessimism_ns
        for path in paths
        if path.clock_pessimism_ns is not None
    ]
    result: dict[str, Any] = {
        "source": TIMING_SOURCE,
        "sample_scope": TIMING_SAMPLE_SCOPE,
        "path_count": len(paths),
        "worst_slack_ns": min(path.slack_ns for path in paths),
        "median_slack_ns": _median(path.slack_ns for path in paths),
        "tns_ns": sum(path.slack_ns for path in paths if path.slack_ns < 0.0),
        "requirement_ns": _median(path.requirement_ns for path in paths),
        "datapath_delay_ns": _median_max(path.datapath_delay_ns for path in paths),
        "net_delay_ns": _median_max(path.net_delay_ns for path in paths),
        "logic_delay_ns": _median_max(path.logic_delay_ns for path in paths),
        "net_delay_percent": _median_max(path.net_delay_percent for path in paths),
        "logic_delay_percent": _median_max(
            path.logic_delay_percent for path in paths
        ),
        "logic_levels": _median_max(path.logic_levels for path in paths),
        "hold_slack_ns_for_selector": {
            "collected": False,
            "reason": "selector_validation_not_implemented_yet",
        },
    }
    if setup_clock_skews:
        result["setup_clock_skew_ns"] = {
            "median": _median(setup_clock_skews),
            "max_abs": max(abs(value) for value in setup_clock_skews),
        }
    if clock_pessimism:
        result["clock_pessimism_ns"] = _median_max(clock_pessimism)
    return result


def _median_max(values: Iterable[float]) -> dict[str, float]:
    finite_values = _finite_values(values)
    return {
        "median": _median(finite_values),
        "max": max(finite_values),
    }


def _median(values: Iterable[float]) -> float:
    finite_values = sorted(_finite_values(values))
    count = len(finite_values)
    midpoint = count // 2
    if count % 2:
        return finite_values[midpoint]
    return (finite_values[midpoint - 1] + finite_values[midpoint]) / 2.0


def _finite_values(values: Iterable[float]) -> list[float]:
    result = [_finite_float(value, "aggregate") for value in values]
    if not result:
        raise CandidateGroupBuildError("Cannot aggregate an empty value sequence")
    return result


def _non_empty_string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise CandidateGroupBuildError(f"{field} must be a non-empty string")
    return value.strip()


def _finite_float(value: Any, field: str) -> float:
    if isinstance(value, bool) or value is None:
        raise CandidateGroupBuildError(f"{field} must be a finite number")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise CandidateGroupBuildError(f"{field} must be a finite number") from exc
    if not math.isfinite(result):
        raise CandidateGroupBuildError(f"{field} must be finite")
    return result


def _optional_finite_float(value: Any, field: str) -> float | None:
    if value is None:
        return None
    return _finite_float(value, field)


def _finite_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or value is None:
        raise CandidateGroupBuildError(f"{field} must be an integer")
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise CandidateGroupBuildError(f"{field} must be an integer") from exc
    if float(result) != _finite_float(value, field):
        raise CandidateGroupBuildError(f"{field} must be an integer")
    return result
