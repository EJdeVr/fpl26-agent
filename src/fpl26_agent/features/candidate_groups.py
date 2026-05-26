from __future__ import annotations

from copy import deepcopy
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
    VIVADO_CRITICAL_PATH_SOURCE,
    SelectorValidationExport,
    VivadoCriticalPathExport,
    VivadoCriticalPathRecord,
)


GROUP_KIND_EXACT_STARTPOINT_TO_ENDPOINT = "exact_startpoint_to_endpoint"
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
    evidence_limits: Mapping[str, Any]
    branch_extraction: Mapping[str, Any]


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


def apply_selector_validation_to_snapshot(
    snapshot: Mapping[str, Any],
    validation_export: SelectorValidationExport | Mapping[str, Any],
) -> dict[str, Any]:
    if not isinstance(snapshot, Mapping):
        raise CandidateGroupBuildError("snapshot must be an object")
    if snapshot.get("schema_version") != CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION:
        raise CandidateGroupBuildError(
            "snapshot schema_version must be "
            f"{CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION!r}"
        )
    target_clock = _non_empty_string(snapshot.get("target_clock"), "target_clock")
    current_most_critical_group_id = snapshot.get("current_most_critical_group_id")
    if current_most_critical_group_id is not None:
        current_most_critical_group_id = _non_empty_string(
            current_most_critical_group_id,
            "current_most_critical_group_id",
        )
    raw_groups = snapshot.get("candidate_path_groups")
    if not isinstance(raw_groups, Sequence) or isinstance(
        raw_groups,
        (str, bytes, bytearray),
    ):
        raise CandidateGroupBuildError("candidate_path_groups must be a list")

    validation_payload = (
        validation_export.to_dict()
        if isinstance(validation_export, SelectorValidationExport)
        else validation_export
    )
    if not isinstance(validation_payload, Mapping):
        raise CandidateGroupBuildError("validation_export must be an object")
    if validation_payload.get("target_clock") != target_clock:
        raise CandidateGroupBuildError("selector validation target_clock mismatch")
    result_by_group_id = _validation_results_by_group_id(validation_payload)

    updated_groups: list[dict[str, Any]] = []
    for index, group in enumerate(raw_groups):
        if not isinstance(group, Mapping):
            raise CandidateGroupBuildError(
                f"candidate_path_groups[{index}] must be an object"
            )
        group_payload = deepcopy(dict(group))
        candidate_group_id = _non_empty_string(
            group_payload.get("candidate_group_id"),
            f"candidate_path_groups[{index}].candidate_group_id",
        )
        generated_name = _non_empty_string(
            group_payload.get("generated_vivado_path_group_name"),
            f"candidate_path_groups[{index}].generated_vivado_path_group_name",
        )
        if generated_name != candidate_group_id:
            raise CandidateGroupBuildError(
                "generated_vivado_path_group_name must equal candidate_group_id"
            )
        result = result_by_group_id.get(candidate_group_id)
        if result is None:
            raise CandidateGroupBuildError(
                f"Missing selector validation result for {candidate_group_id}"
            )
        if result.get("generated_vivado_path_group_name") != candidate_group_id:
            raise CandidateGroupBuildError(
                f"Selector validation generated group name drift for {candidate_group_id}"
            )
        selector = group_payload.get("selector")
        if not isinstance(selector, dict):
            raise CandidateGroupBuildError(
                f"candidate_path_groups[{index}].selector must be an object"
            )
        validation_block = deepcopy(dict(result.get("validation", {})))
        diagnostics = result.get("diagnostics", [])
        if diagnostics:
            validation_block["diagnostics"] = deepcopy(diagnostics)
        selector["validation"] = validation_block

        status = result.get("status")
        if status == "ok":
            timing = result.get("timing")
            if not isinstance(timing, Mapping):
                raise CandidateGroupBuildError(
                    f"Selector validation for {candidate_group_id} lacks timing"
                )
            if timing.get("source") != VIVADO_CRITICAL_PATH_SOURCE:
                raise CandidateGroupBuildError(
                    f"Selector validation timing source drift for {candidate_group_id}"
                )
            group_payload["timing"] = deepcopy(dict(timing))
        elif candidate_group_id == current_most_critical_group_id:
            raise CandidateGroupBuildError(
                "Current most-critical candidate group failed selector validation: "
                f"{candidate_group_id}"
            )
        else:
            selector["validation"]["collected"] = False
            selector["validation"].setdefault("reason", "selector_validation_failed")
        updated_groups.append(group_payload)

    ranked_groups = sorted(
        updated_groups,
        key=lambda group: (
            _finite_float(
                _group_timing(group).get("worst_slack_ns"),
                f"{group['candidate_group_id']}.timing.worst_slack_ns",
            ),
            _finite_float(
                _group_timing(group).get("tns_ns"),
                f"{group['candidate_group_id']}.timing.tns_ns",
            ),
            -_optional_non_negative_int(
                _group_timing(group).get("failing_path_count"),
                default=0,
                field=f"{group['candidate_group_id']}.timing.failing_path_count",
            ),
            _non_empty_string(group.get("candidate_group_id"), "candidate_group_id"),
        ),
    )
    for rank, group in enumerate(ranked_groups, start=1):
        group["current_rank"] = rank
        group["contains_current_absolute_worst_path"] = (
            group.get("candidate_group_id") == current_most_critical_group_id
        )

    result_snapshot = deepcopy(dict(snapshot))
    result_snapshot["candidate_path_groups"] = ranked_groups
    result_snapshot["current_most_critical_group_id"] = current_most_critical_group_id
    result_snapshot["cross_group_context"] = {
        "reference_group_id": current_most_critical_group_id,
        "definition": "Cross-group context is not computed for this timing-only snapshot.",
        "relationships": [],
    }
    return result_snapshot


def _string_list_or_empty(value: Any) -> list[str]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        return []
    result: list[str] = []
    for item in value:
        if isinstance(item, str) and item.strip():
            result.append(item.strip())
    return result


def _optional_string(value: Any) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _optional_int_value(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        result = int(value)
    except (TypeError, ValueError):
        return None
    try:
        if float(result) != float(value):
            return None
    except (TypeError, ValueError):
        return None
    return result


def _optional_float_value(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(result):
        return None
    return result


def _non_negative_int_or_zero(value: Any) -> int:
    result = _optional_int_value(value)
    if result is None or result < 0:
        return 0
    return result


def _positive_float(value: Any, field: str) -> float:
    result = _finite_float(value, field)
    if result <= 0.0:
        raise CandidateGroupBuildError(f"{field} must be positive")
    return result


def _copy_json_like(value: Any) -> Any:
    return deepcopy(value)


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


def _validation_results_by_group_id(
    validation_payload: Mapping[str, Any],
) -> dict[str, Mapping[str, Any]]:
    raw_results = validation_payload.get("results")
    if not isinstance(raw_results, Sequence) or isinstance(
        raw_results,
        (str, bytes, bytearray),
    ):
        raise CandidateGroupBuildError("selector validation results must be a list")
    result_by_group_id: dict[str, Mapping[str, Any]] = {}
    for index, result in enumerate(raw_results):
        if not isinstance(result, Mapping):
            raise CandidateGroupBuildError(
                f"selector validation results[{index}] must be an object"
            )
        candidate_group_id = _non_empty_string(
            result.get("candidate_group_id"),
            f"selector validation results[{index}].candidate_group_id",
        )
        if candidate_group_id in result_by_group_id:
            raise CandidateGroupBuildError(
                f"Duplicate selector validation result for {candidate_group_id}"
            )
        result_by_group_id[candidate_group_id] = result
    return result_by_group_id


def _group_timing(group: Mapping[str, Any]) -> Mapping[str, Any]:
    timing = group.get("timing")
    if not isinstance(timing, Mapping):
        raise CandidateGroupBuildError(
            f"{group.get('candidate_group_id', '<unknown>')}.timing must be an object"
        )
    return timing


def _optional_non_negative_int(value: Any, *, default: int, field: str) -> int:
    if value is None:
        return default
    result = _finite_int(value, field)
    if result < 0:
        raise CandidateGroupBuildError(f"{field} must be non-negative")
    return result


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
        evidence_limits=_copy_json_like(path.evidence_limits),
        branch_extraction=_copy_json_like(path.branch_extraction),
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
        evidence_limits=_path_evidence_limits_from_mapping(path, f"paths[{index}]"),
        branch_extraction=_path_branch_extraction_from_mapping(path, f"paths[{index}]"),
    )


def _path_evidence_limits_from_mapping(
    path: Mapping[str, Any],
    field: str,
) -> dict[str, Any]:
    evidence_limits = path.get("evidence_limits")
    if not isinstance(evidence_limits, Mapping):
        raise CandidateGroupBuildError(f"{field}.evidence_limits must be an object")
    limits = evidence_limits.get("limits")
    if not isinstance(limits, Mapping):
        raise CandidateGroupBuildError(f"{field}.evidence_limits.limits must be an object")
    for name in ("ordered_pins", "ordered_cells", "branch_records"):
        entry = limits.get(name)
        if not isinstance(entry, Mapping):
            raise CandidateGroupBuildError(
                f"{field}.evidence_limits.limits.{name} must be an object"
            )
        for count_field in ("limit", "observed_count", "emitted_count", "omitted_count"):
            _optional_non_negative_int(
                entry.get(count_field),
                default=0,
                field=f"{field}.evidence_limits.limits.{name}.{count_field}",
            )
        if not isinstance(entry.get("complete"), bool):
            raise CandidateGroupBuildError(
                f"{field}.evidence_limits.limits.{name}.complete must be boolean"
            )
        if not isinstance(entry.get("truncated_by_cap"), bool):
            raise CandidateGroupBuildError(
                f"{field}.evidence_limits.limits.{name}.truncated_by_cap must be boolean"
            )
    return _copy_json_like(evidence_limits)


def _path_branch_extraction_from_mapping(
    path: Mapping[str, Any],
    field: str,
) -> dict[str, Any]:
    branch_extraction = path.get("branch_extraction")
    if not isinstance(branch_extraction, Mapping):
        raise CandidateGroupBuildError(f"{field}.branch_extraction must be an object")
    if branch_extraction.get("source") != "Vivado timing path adjacent pin pairs":
        raise CandidateGroupBuildError(f"{field}.branch_extraction.source mismatch")
    if not isinstance(branch_extraction.get("source_limited"), bool):
        raise CandidateGroupBuildError(
            f"{field}.branch_extraction.source_limited must be boolean"
        )
    if branch_extraction.get("status") not in {
        "complete",
        "budget_limited",
        "partial_unresolved",
    }:
        raise CandidateGroupBuildError(f"{field}.branch_extraction.status invalid")
    for key in (
        "branch_pair_scan_limit",
        "segment_fallback_limit",
        "branch_pairs_scanned",
        "segment_fallback_attempted_count",
        "segment_fallback_skipped_by_budget",
        "unresolved_branch_pair_count",
        "emitted_branch_record_count",
    ):
        _optional_non_negative_int(
            branch_extraction.get(key),
            default=0,
            field=f"{field}.branch_extraction.{key}",
        )
    return _copy_json_like(branch_extraction)


def _group_paths_by_selector(
    target_clock: str,
    paths: tuple[_PathView, ...],
) -> list[_CandidateGroup]:
    grouped: dict[str, list[_PathView]] = {}
    selectors: dict[str, CandidatePathSelector] = {}
    for path in paths:
        selector = CandidatePathSelector(
            target_clock=target_clock,
            group_kind=GROUP_KIND_EXACT_STARTPOINT_TO_ENDPOINT,
            timing_startpoint_pin=path.timing_startpoint_pin,
            first_data_source_pin=path.first_data_source_pin,
            through_data_pins=[],
            timing_endpoint_pins=[path.timing_endpoint_pin],
            selector_policy=SELECTOR_POLICY_SETUP_SAME_CLOCK_EXACT_PINS,
        )
        selector_json = canonical_selector_json(selector)
        grouped.setdefault(selector_json, []).append(path)
        selectors.setdefault(selector_json, selector)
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
        "evidence_limits": _aggregate_group_evidence_limits(group.paths),
    }


def _selector_to_dict(selector: CandidatePathSelector) -> dict[str, Any]:
    payload = selector.to_canonical_dict()
    payload["first_data_source_pin"] = selector.first_data_source_pin
    payload["canonical_selector_json_sha256_prefix"] = (
        canonical_selector_sha256_prefix(selector)
    )
    payload["generated_group_path_tcl"] = None
    payload["validation"] = {
        "collected": False,
        "reason": "selector_validation_pending",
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
            "reason": "selector_validation_pending",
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


def _aggregate_group_evidence_limits(paths: tuple[_PathView, ...]) -> dict[str, Any]:
    limits_by_name: dict[str, dict[str, Any]] = {}
    source_limited = False
    for name in ("ordered_pins", "ordered_cells", "branch_records"):
        paths_with_truncation = 0
        max_observed_count = 0
        max_emitted_count = 0
        configured_limit: int | None = None
        for path in paths:
            limits = path.evidence_limits.get("limits")
            if not isinstance(limits, Mapping):
                continue
            entry = limits.get(name)
            if not isinstance(entry, Mapping):
                continue
            limit = _non_negative_int_or_zero(entry.get("limit"))
            observed_count = _non_negative_int_or_zero(entry.get("observed_count"))
            emitted_count = _non_negative_int_or_zero(entry.get("emitted_count"))
            configured_limit = limit if configured_limit is None else min(configured_limit, limit)
            max_observed_count = max(max_observed_count, observed_count)
            max_emitted_count = max(max_emitted_count, emitted_count)
            if entry.get("truncated_by_cap") is True:
                paths_with_truncation += 1
        source_limited = source_limited or paths_with_truncation > 0
        limits_by_name[name] = {
            "configured_limit": configured_limit,
            "paths_with_truncation": paths_with_truncation,
            "max_observed_count": max_observed_count,
            "max_emitted_count": max_emitted_count,
        }
    branch_extraction = _aggregate_group_branch_extraction_limits(paths)
    source_limited = source_limited or branch_extraction["source_limited"]
    notes: list[str] = []
    if source_limited:
        notes.append(
            "Some route branch evidence is a capped Vivado timing-path sample; "
            "omitted pins, cells, or branches are not negative evidence."
        )
    if branch_extraction["source_limited"]:
        notes.append(
            "Some Vivado branch evidence is budget-limited or unresolved; omitted "
            "branch pairs and skipped segment fallbacks are not negative evidence."
        )
    return {
        "source": "Vivado timing path export",
        "status": "source_limited" if source_limited else "complete",
        "paths_considered": len(paths),
        "paths_with_truncated_ordered_pins": limits_by_name["ordered_pins"][
            "paths_with_truncation"
        ],
        "paths_with_truncated_ordered_cells": limits_by_name["ordered_cells"][
            "paths_with_truncation"
        ],
        "paths_with_truncated_branch_records": limits_by_name["branch_records"][
            "paths_with_truncation"
        ],
        "max_observed_ordered_pin_count": limits_by_name["ordered_pins"][
            "max_observed_count"
        ],
        "max_observed_ordered_cell_count": limits_by_name["ordered_cells"][
            "max_observed_count"
        ],
        "max_observed_branch_record_count": limits_by_name["branch_records"][
            "max_observed_count"
        ],
        "configured_limits": {
            "ordered_pins": limits_by_name["ordered_pins"]["configured_limit"],
            "ordered_cells": limits_by_name["ordered_cells"]["configured_limit"],
            "branch_records": limits_by_name["branch_records"]["configured_limit"],
        },
        "paths_with_branch_pair_scan_budget_reached": branch_extraction[
            "paths_with_branch_pair_scan_budget_reached"
        ],
        "paths_with_segment_fallback_budget_reached": branch_extraction[
            "paths_with_segment_fallback_budget_reached"
        ],
        "paths_with_budget_limited_branch_extraction": branch_extraction[
            "paths_with_budget_limited_branch_extraction"
        ],
        "source_limited": source_limited,
        "limits": limits_by_name,
        "branch_extraction": branch_extraction,
        "notes": notes,
    }


def _aggregate_group_branch_extraction_limits(
    paths: tuple[_PathView, ...],
) -> dict[str, Any]:
    paths_with_branch_pair_budget = 0
    paths_with_segment_budget = 0
    paths_with_budget_limited = 0
    paths_with_source_limited = 0
    paths_with_unresolved = 0
    total_branch_pairs_scanned = 0
    total_unscanned_adjacent_pair_upper_bound = 0
    total_branch_pairs_skipped_by_budget = 0
    total_segment_fallback_attempted = 0
    total_segment_fallback_skipped = 0
    max_candidate_inter_cell_pair_count_seen = 0
    configured_branch_pair_scan_limit: int | None = None
    configured_segment_fallback_limit: int | None = None
    for path in paths:
        branch_extraction = path.branch_extraction
        branch_pair_scan_limit = _non_negative_int_or_zero(
            branch_extraction.get("branch_pair_scan_limit")
        )
        segment_fallback_limit = _non_negative_int_or_zero(
            branch_extraction.get("segment_fallback_limit")
        )
        configured_branch_pair_scan_limit = (
            branch_pair_scan_limit
            if configured_branch_pair_scan_limit is None
            else min(configured_branch_pair_scan_limit, branch_pair_scan_limit)
        )
        configured_segment_fallback_limit = (
            segment_fallback_limit
            if configured_segment_fallback_limit is None
            else min(configured_segment_fallback_limit, segment_fallback_limit)
        )
        branch_pairs_skipped = _non_negative_int_or_zero(
            branch_extraction.get("branch_pairs_skipped_by_budget")
        )
        unscanned_upper = _non_negative_int_or_zero(
            branch_extraction.get("unscanned_adjacent_pair_count_upper_bound")
        )
        segment_skipped = _non_negative_int_or_zero(
            branch_extraction.get("segment_fallback_skipped_by_budget")
        )
        unresolved = _non_negative_int_or_zero(
            branch_extraction.get("unresolved_branch_pair_count")
        )
        branch_pair_budget_reached = branch_pairs_skipped > 0 or unscanned_upper > 0
        if branch_pair_budget_reached:
            paths_with_branch_pair_budget += 1
        if segment_skipped > 0:
            paths_with_segment_budget += 1
        if branch_pair_budget_reached or segment_skipped > 0:
            paths_with_budget_limited += 1
        if branch_extraction.get("source_limited") is True:
            paths_with_source_limited += 1
        if unresolved > 0:
            paths_with_unresolved += 1
        total_branch_pairs_scanned += _non_negative_int_or_zero(
            branch_extraction.get("branch_pairs_scanned")
        )
        total_unscanned_adjacent_pair_upper_bound += unscanned_upper
        total_branch_pairs_skipped_by_budget += branch_pairs_skipped
        total_segment_fallback_attempted += _non_negative_int_or_zero(
            branch_extraction.get("segment_fallback_attempted_count")
        )
        total_segment_fallback_skipped += segment_skipped
        max_candidate_inter_cell_pair_count_seen = max(
            max_candidate_inter_cell_pair_count_seen,
            _non_negative_int_or_zero(
                branch_extraction.get("candidate_inter_cell_pair_count_seen")
            ),
        )
    source_limited = paths_with_source_limited > 0
    return {
        "source": "Vivado timing path adjacent pin pairs",
        "status": "source_limited" if source_limited else "complete",
        "source_limited": source_limited,
        "paths_considered": len(paths),
        "paths_with_branch_pair_scan_budget_reached": paths_with_branch_pair_budget,
        "paths_with_segment_fallback_budget_reached": paths_with_segment_budget,
        "paths_with_budget_limited_branch_extraction": (
            paths_with_budget_limited
        ),
        "paths_with_source_limited_branch_extraction": paths_with_source_limited,
        "paths_with_unresolved_branch_pairs": paths_with_unresolved,
        "total_branch_pairs_scanned": total_branch_pairs_scanned,
        "total_branch_pairs_skipped_by_budget": total_branch_pairs_skipped_by_budget,
        "total_unscanned_adjacent_pair_count_upper_bound": (
            total_unscanned_adjacent_pair_upper_bound
        ),
        "total_segment_fallback_attempted_count": total_segment_fallback_attempted,
        "total_segment_fallback_skipped_by_budget": total_segment_fallback_skipped,
        "max_candidate_inter_cell_pair_count_seen": (
            max_candidate_inter_cell_pair_count_seen
        ),
        "configured_budgets": {
            "branch_pair_scan_limit": configured_branch_pair_scan_limit,
            "segment_fallback_limit": configured_segment_fallback_limit,
        },
        "route_branch_observations_complete": not source_limited,
    }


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
