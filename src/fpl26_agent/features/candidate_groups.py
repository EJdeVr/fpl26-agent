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


GROUP_KIND_EXACT_SOURCE_TO_ENDPOINT = "exact_source_to_endpoint"
GROUP_KIND_THROUGH_BRANCH_SPLIT = "through_branch_split"
SELECTOR_POLICY_SETUP_SAME_CLOCK_EXACT_PINS = "setup_same_clock_exact_pins"
TIMING_SOURCE = "Vivado critical path export"
TIMING_SAMPLE_SCOPE = "top_setup_paths_export_only"
BRANCH_SPLITTING_REPORT_SCHEMA_VERSION = "branch_splitting_report_v1"
BRANCH_SPLITTING_PRODUCER = "fpl26_agent.features.candidate_groups.branch_splitting"


class CandidateGroupBuildError(ValueError):
    """Raised when critical-path records cannot form candidate groups."""


@dataclass(frozen=True)
class BranchSplittingConfig:
    enabled: bool = True
    max_through_anchors_per_selector: int = 1
    parent_inspection_limit: int | None = None
    max_anchor_candidates_per_parent: int = 4
    shared_object_ratio_threshold: float = 0.5
    large_cell_bbox_area_ratio: float = 4.0
    detour_ratio_anchor_min: float = 1.25

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "max_through_anchors_per_selector": self.max_through_anchors_per_selector,
            "parent_inspection_limit": self.parent_inspection_limit,
            "max_anchor_candidates_per_parent": self.max_anchor_candidates_per_parent,
            "shared_object_ratio_threshold": self.shared_object_ratio_threshold,
            "large_cell_bbox_area_ratio": self.large_cell_bbox_area_ratio,
            "detour_ratio_anchor_min": self.detour_ratio_anchor_min,
            "anchor_ranking_policy": [
                "captures_current_absolute_worst_path",
                "higher_parent_path_coverage",
                "higher_route_branch_appears_in_path_count",
                "higher_detour_ratio_or_route_pip_count",
                "higher_associated_net_fanout",
                "stable_anchor_pin_name",
            ],
        }


@dataclass(frozen=True)
class BranchSplittingPlan:
    report: dict[str, Any]
    split_candidate_snapshot: dict[str, Any]


@dataclass(frozen=True)
class BranchSplittingResult:
    report: dict[str, Any]
    candidate_path_group_snapshot: dict[str, Any]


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


def plan_branch_splitting(
    candidate_path_group_snapshot: Mapping[str, Any],
    *,
    vivado_path_export: VivadoCriticalPathExport | Mapping[str, Any],
    rapidwright_enrichment_report: Mapping[str, Any],
    top_k: int,
    selector_validation_max_paths: int,
    selector_validation_nworst: int,
    config: BranchSplittingConfig | None = None,
) -> BranchSplittingPlan:
    if not isinstance(top_k, int) or isinstance(top_k, bool) or top_k < 1:
        raise CandidateGroupBuildError("top_k must be a positive integer")
    if (
        not isinstance(selector_validation_max_paths, int)
        or isinstance(selector_validation_max_paths, bool)
        or selector_validation_max_paths < 1
    ):
        raise CandidateGroupBuildError(
            "selector_validation_max_paths must be a positive integer"
        )
    if (
        not isinstance(selector_validation_nworst, int)
        or isinstance(selector_validation_nworst, bool)
        or selector_validation_nworst < 1
    ):
        raise CandidateGroupBuildError(
            "selector_validation_nworst must be a positive integer"
        )
    config = config or BranchSplittingConfig()
    _validate_branch_splitting_config(config)
    snapshot = _snapshot_payload(candidate_path_group_snapshot)
    target_clock = _non_empty_string(snapshot.get("target_clock"), "target_clock")
    groups = _snapshot_groups(snapshot)
    vivado_paths = _vivado_path_record_dicts(vivado_path_export)
    enrichment_by_group_id = _enrichment_groups_by_id(rapidwright_enrichment_report)
    median_cell_bbox_area = _median_or_none(
        area
        for group in groups
        for area in [_geometry_cell_bbox_area(group)]
        if area is not None
    )
    inspection_limit = config.parent_inspection_limit or top_k
    inspected_groups = groups[: min(len(groups), inspection_limit)]

    report: dict[str, Any] = {
        "schema_version": BRANCH_SPLITTING_REPORT_SCHEMA_VERSION,
        "producer": BRANCH_SPLITTING_PRODUCER,
        "target_clock": target_clock,
        "config": {
            **config.to_dict(),
            "validation_max_paths": selector_validation_max_paths,
            "validation_nworst": selector_validation_nworst,
            "top_k": top_k,
        },
        "parents_inspected": [],
        "proposed_child_count": 0,
        "accepted_child_count": 0,
        "replacement_count": 0,
        "final_emitted_group_ids": [
            _non_empty_string(group.get("candidate_group_id"), "candidate_group_id")
            for group in groups[:top_k]
        ],
    }

    child_groups: list[dict[str, Any]] = []
    proposed_child_ids: set[str] = set()
    if not config.enabled:
        report["reason"] = "branch_splitting_disabled"
        return BranchSplittingPlan(
            report=report,
            split_candidate_snapshot=_empty_branch_split_candidate_snapshot(
                source_snapshot=snapshot,
            ),
        )

    for group_index, group in enumerate(inspected_groups):
        candidate_group_id = _non_empty_string(
            group.get("candidate_group_id"),
            f"candidate_path_groups[{group_index}].candidate_group_id",
        )
        selector = _selector_mapping(group, candidate_group_id)
        parent_paths = [
            path for path in vivado_paths if _path_matches_selector(path, selector)
        ]
        parent_entry: dict[str, Any] = {
            "candidate_group_id": candidate_group_id,
            "selector_group_kind": selector.get("group_kind"),
            "current_rank": _optional_non_negative_int(
                group.get("current_rank"),
                default=0,
                field=f"{candidate_group_id}.current_rank",
            ),
            "matching_export_path_count": len(parent_paths),
            "broad_group_reasons": [],
            "split_attempted": False,
            "anchor_candidates": [],
            "accepted_children": [],
            "rejected_children": [],
            "parent_retained": True,
            "reason": "not_broad_or_mixed",
        }
        report["parents_inspected"].append(parent_entry)
        if selector.get("group_kind") != GROUP_KIND_EXACT_SOURCE_TO_ENDPOINT:
            parent_entry["reason"] = "already_split"
            continue

        enrichment_group = enrichment_by_group_id.get(candidate_group_id, {})
        broad_reasons = _broad_group_reasons(
            group=group,
            selector=selector,
            parent_paths=parent_paths,
            enrichment_group=enrichment_group,
            median_cell_bbox_area=median_cell_bbox_area,
            config=config,
        )
        parent_entry["broad_group_reasons"] = broad_reasons
        if not broad_reasons:
            continue

        anchor_candidates = _anchor_candidates_for_parent(
            group=group,
            selector=selector,
            parent_paths=parent_paths,
            enrichment_group=enrichment_group,
            config=config,
        )
        if not anchor_candidates:
            parent_entry["split_attempted"] = True
            parent_entry["reason"] = "no_valid_anchor_candidates"
            continue

        parent_entry["split_attempted"] = True
        parent_entry["reason"] = "pending_validation"
        for anchor in anchor_candidates:
            child_group = _split_child_group_from_anchor(
                parent_group=group,
                selector=selector,
                anchor=anchor,
            )
            child_group_id = _non_empty_string(
                child_group.get("candidate_group_id"),
                "split_child.candidate_group_id",
            )
            anchor_payload = {
                "candidate_group_id": child_group_id,
                "parent_candidate_group_id": candidate_group_id,
                "through_data_pins": list(anchor["through_data_pins"]),
                "anchor_reasons": list(anchor["anchor_reasons"]),
                "path_coverage": anchor["path_coverage"],
                "captures_parent_worst_path": anchor[
                    "captures_parent_worst_path"
                ],
                "ranking_inputs": dict(anchor["ranking_inputs"]),
            }
            if child_group_id in proposed_child_ids:
                parent_entry["rejected_children"].append(
                    {
                        "candidate_group_id": child_group_id,
                        "reason": "duplicate_selector",
                    }
                )
                continue
            proposed_child_ids.add(child_group_id)
            parent_entry["anchor_candidates"].append(anchor_payload)
            child_groups.append(child_group)

    report["proposed_child_count"] = len(child_groups)
    split_candidate_snapshot = _empty_branch_split_candidate_snapshot(
        source_snapshot=snapshot,
    )
    split_candidate_snapshot["candidate_path_groups"] = [
        _copy_json_like(group) for group in child_groups
    ]
    return BranchSplittingPlan(
        report=report,
        split_candidate_snapshot=split_candidate_snapshot,
    )


def build_selector_valid_branch_split_snapshot(
    split_candidate_snapshot: Mapping[str, Any],
    selector_validation_export: SelectorValidationExport | Mapping[str, Any],
) -> dict[str, Any]:
    original_groups = {
        _non_empty_string(group.get("candidate_group_id"), "candidate_group_id"): group
        for group in _snapshot_groups(_snapshot_payload(split_candidate_snapshot))
    }
    validation_payload = (
        selector_validation_export.to_dict()
        if isinstance(selector_validation_export, SelectorValidationExport)
        else selector_validation_export
    )
    result_by_group_id = _validation_results_by_group_id(validation_payload)
    validated_snapshot = apply_selector_validation_to_snapshot(
        split_candidate_snapshot,
        validation_payload,
    )
    kept_groups: list[dict[str, Any]] = []
    for group in _snapshot_groups(validated_snapshot):
        candidate_group_id = _non_empty_string(
            group.get("candidate_group_id"),
            "candidate_group_id",
        )
        result = result_by_group_id.get(candidate_group_id)
        if result is None or result.get("status") != "ok":
            continue
        validation = result.get("validation")
        if not isinstance(validation, Mapping):
            continue
        queried_path_count = _optional_non_negative_int(
            validation.get("queried_path_count"),
            default=0,
            field=f"{candidate_group_id}.validation.queried_path_count",
        )
        if queried_path_count < 1:
            continue
        group_payload = _copy_json_like(group)
        original = original_groups.get(candidate_group_id, {})
        group_payload["contains_current_absolute_worst_path"] = bool(
            isinstance(original, Mapping)
            and original.get("contains_current_absolute_worst_path")
        )
        kept_groups.append(group_payload)
    result_snapshot = _snapshot_payload(validated_snapshot)
    result_snapshot["current_most_critical_group_id"] = None
    result_snapshot["candidate_path_groups"] = kept_groups
    result_snapshot["cross_group_context"] = {
        "reference_group_id": None,
        "definition": "Cross-group context is not computed for branch split candidate validation.",
        "relationships": [],
    }
    return result_snapshot


def apply_branch_splitting_results(
    candidate_path_group_snapshot: Mapping[str, Any],
    *,
    branch_splitting_report: Mapping[str, Any],
    selector_valid_split_snapshot: Mapping[str, Any],
    split_selector_validation_export: SelectorValidationExport | Mapping[str, Any],
    split_path_group_validation_export: Mapping[str, Any],
    top_k: int,
) -> BranchSplittingResult:
    if not isinstance(top_k, int) or isinstance(top_k, bool) or top_k < 1:
        raise CandidateGroupBuildError("top_k must be a positive integer")
    source_snapshot = _snapshot_payload(candidate_path_group_snapshot)
    report = _copy_json_like(branch_splitting_report)
    if report.get("schema_version") != BRANCH_SPLITTING_REPORT_SCHEMA_VERSION:
        raise CandidateGroupBuildError("branch_splitting_report schema mismatch")
    source_groups = _snapshot_groups(source_snapshot)
    split_groups_by_id = {
        _non_empty_string(group.get("candidate_group_id"), "candidate_group_id"): (
            _copy_json_like(group)
        )
        for group in _snapshot_groups(_snapshot_payload(selector_valid_split_snapshot))
    }
    selector_results = _validation_results_by_group_id(
        split_selector_validation_export.to_dict()
        if isinstance(split_selector_validation_export, SelectorValidationExport)
        else split_selector_validation_export
    )
    path_group_results = _path_group_results_by_group_id(
        split_path_group_validation_export
    )

    accepted_children_by_parent: dict[str, list[dict[str, Any]]] = {}
    seen_accepted_child_ids: set[str] = set()
    parents = report.get("parents_inspected")
    if not isinstance(parents, Sequence) or isinstance(parents, (str, bytes, bytearray)):
        raise CandidateGroupBuildError("branch_splitting_report.parents_inspected must be a list")

    source_group_by_id = {
        _non_empty_string(group.get("candidate_group_id"), "candidate_group_id"): group
        for group in source_groups
    }
    for parent in parents:
        if not isinstance(parent, dict):
            raise CandidateGroupBuildError("branch split parent entry must be an object")
        parent_group_id = _non_empty_string(
            parent.get("candidate_group_id"),
            "branch parent candidate_group_id",
        )
        anchor_candidates = parent.get("anchor_candidates", [])
        if not isinstance(anchor_candidates, Sequence) or isinstance(
            anchor_candidates,
            (str, bytes, bytearray),
        ):
            raise CandidateGroupBuildError("anchor_candidates must be a list")
        rejected_children = list(parent.get("rejected_children", []))
        accepted_children: list[str] = []
        parent_group = source_group_by_id.get(parent_group_id)
        parent_contains_worst = bool(
            isinstance(parent_group, Mapping)
            and parent_group.get("contains_current_absolute_worst_path")
        )
        parent_validation = (
            _selector_mapping(parent_group, parent_group_id).get("validation")
            if isinstance(parent_group, Mapping)
            else {}
        )
        parent_queried_count = _validation_path_count(parent_validation)
        for anchor in anchor_candidates:
            if not isinstance(anchor, Mapping):
                raise CandidateGroupBuildError("anchor candidate must be an object")
            child_group_id = _non_empty_string(
                anchor.get("candidate_group_id"),
                "anchor candidate_group_id",
            )
            if child_group_id in seen_accepted_child_ids:
                rejected_children.append(
                    {
                        "candidate_group_id": child_group_id,
                        "reason": "duplicate_selector",
                    }
                )
                continue
            selector_result = selector_results.get(child_group_id)
            if selector_result is None or selector_result.get("status") != "ok":
                rejected_children.append(
                    _child_rejection(
                        child_group_id,
                        _selector_rejection_reason(selector_result),
                        selector_result=selector_result,
                    )
                )
                continue
            child_validation = selector_result.get("validation")
            child_queried_count = _validation_path_count(child_validation)
            if child_queried_count < 1:
                rejected_children.append(
                    _child_rejection(
                        child_group_id,
                        "validation_returned_no_paths",
                        parent_validation=parent_validation,
                        child_validation=child_validation,
                    )
                )
                continue
            if not _child_is_more_coherent(
                parent_validation=parent_validation,
                child_validation=child_validation,
                parent_queried_count=parent_queried_count,
                child_queried_count=child_queried_count,
            ):
                rejected_children.append(
                    _child_rejection(
                        child_group_id,
                        "not_more_coherent_than_parent",
                        parent_validation=parent_validation,
                        child_validation=child_validation,
                    )
                )
                continue
            path_group_result = path_group_results.get(child_group_id)
            if not _path_group_result_ok(path_group_result):
                rejected_children.append(
                    _child_rejection(
                        child_group_id,
                        "path_group_validation_failed",
                        parent_validation=parent_validation,
                        child_validation=child_validation,
                        path_group_result=path_group_result,
                    )
                )
                continue
            child_group = split_groups_by_id.get(child_group_id)
            if child_group is None:
                rejected_children.append(
                    _child_rejection(
                        child_group_id,
                        "selector_valid_split_group_missing",
                        parent_validation=parent_validation,
                        child_validation=child_validation,
                    )
                )
                continue
            accepted_children.append(child_group_id)
            accepted_children_by_parent.setdefault(parent_group_id, []).append(
                child_group
            )
            seen_accepted_child_ids.add(child_group_id)
        parent["accepted_children"] = accepted_children
        parent["rejected_children"] = _sorted_child_diagnostics(rejected_children)
        if accepted_children:
            if parent_contains_worst and not any(
                bool(split_groups_by_id[child_id].get("contains_current_absolute_worst_path"))
                for child_id in accepted_children
                if child_id in split_groups_by_id
            ):
                parent["parent_retained"] = True
                parent["reason"] = "accepted_children_do_not_capture_parent_worst_path"
                accepted_children_by_parent.pop(parent_group_id, None)
            else:
                parent["parent_retained"] = False
                parent["reason"] = "validated_split_children_replace_parent"
        elif parent.get("split_attempted"):
            parent["parent_retained"] = True
            parent["reason"] = "no_split_children_accepted"

    final_groups: list[dict[str, Any]] = []
    replacements = 0
    for group in source_groups:
        candidate_group_id = _non_empty_string(
            group.get("candidate_group_id"),
            "candidate_group_id",
        )
        children = accepted_children_by_parent.get(candidate_group_id)
        if children:
            replacements += 1
            final_groups.extend(_copy_json_like(child) for child in children)
        else:
            final_groups.append(_copy_json_like(group))

    ranked_groups = _rank_snapshot_groups(final_groups)
    current_most_critical_group_id = _current_most_critical_group_id(ranked_groups)
    emitted_groups = ranked_groups[:top_k]
    if current_most_critical_group_id is not None and all(
        group.get("candidate_group_id") != current_most_critical_group_id
        for group in emitted_groups
    ):
        raise CandidateGroupBuildError(
            "Top-K branch-split candidate groups lost the current absolute worst path"
        )
    _apply_snapshot_ranks(emitted_groups, current_most_critical_group_id)

    final_snapshot = _copy_json_like(source_snapshot)
    final_snapshot["current_most_critical_group_id"] = current_most_critical_group_id
    final_snapshot["candidate_path_groups"] = emitted_groups
    final_snapshot["cross_group_context"] = {
        "reference_group_id": current_most_critical_group_id,
        "definition": "Cross-group context is not computed for this candidate snapshot.",
        "relationships": [],
    }
    report["accepted_child_count"] = sum(
        len(parent.get("accepted_children", []))
        for parent in parents
        if isinstance(parent, Mapping)
    )
    report["replacement_count"] = replacements
    report["final_emitted_group_ids"] = [
        _non_empty_string(group.get("candidate_group_id"), "candidate_group_id")
        for group in emitted_groups
    ]
    return BranchSplittingResult(
        report=report,
        candidate_path_group_snapshot=final_snapshot,
    )


def _validate_branch_splitting_config(config: BranchSplittingConfig) -> None:
    if not isinstance(config.enabled, bool):
        raise CandidateGroupBuildError("branch splitting enabled must be boolean")
    if (
        not isinstance(config.max_through_anchors_per_selector, int)
        or isinstance(config.max_through_anchors_per_selector, bool)
        or config.max_through_anchors_per_selector < 1
        or config.max_through_anchors_per_selector > 2
    ):
        raise CandidateGroupBuildError(
            "max_through_anchors_per_selector must be 1 or 2"
        )
    if config.parent_inspection_limit is not None and (
        not isinstance(config.parent_inspection_limit, int)
        or isinstance(config.parent_inspection_limit, bool)
        or config.parent_inspection_limit < 1
    ):
        raise CandidateGroupBuildError("parent_inspection_limit must be positive")
    if (
        not isinstance(config.max_anchor_candidates_per_parent, int)
        or isinstance(config.max_anchor_candidates_per_parent, bool)
        or config.max_anchor_candidates_per_parent < 1
    ):
        raise CandidateGroupBuildError(
            "max_anchor_candidates_per_parent must be positive"
        )
    _positive_float(
        config.shared_object_ratio_threshold,
        "shared_object_ratio_threshold",
    )
    _positive_float(config.large_cell_bbox_area_ratio, "large_cell_bbox_area_ratio")
    _positive_float(config.detour_ratio_anchor_min, "detour_ratio_anchor_min")


def _snapshot_payload(snapshot: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(snapshot, Mapping):
        raise CandidateGroupBuildError("snapshot must be an object")
    if snapshot.get("schema_version") != CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION:
        raise CandidateGroupBuildError(
            "snapshot schema_version must be "
            f"{CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION!r}"
        )
    return _copy_json_like(snapshot)


def _snapshot_groups(snapshot: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    groups = snapshot.get("candidate_path_groups")
    if not isinstance(groups, Sequence) or isinstance(groups, (str, bytes, bytearray)):
        raise CandidateGroupBuildError("candidate_path_groups must be a list")
    result: list[Mapping[str, Any]] = []
    for index, group in enumerate(groups):
        if not isinstance(group, Mapping):
            raise CandidateGroupBuildError(
                f"candidate_path_groups[{index}] must be an object"
            )
        result.append(group)
    return result


def _selector_mapping(group: Mapping[str, Any] | None, group_id: str) -> Mapping[str, Any]:
    if not isinstance(group, Mapping):
        raise CandidateGroupBuildError(f"candidate group {group_id} is missing")
    selector = group.get("selector")
    if not isinstance(selector, Mapping):
        raise CandidateGroupBuildError(f"{group_id}.selector must be an object")
    return selector


def _empty_branch_split_candidate_snapshot(
    *,
    source_snapshot: Mapping[str, Any],
) -> dict[str, Any]:
    return {
        "schema_version": CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION,
        "iteration": _optional_non_negative_int(
            source_snapshot.get("iteration"),
            default=0,
            field="iteration",
        ),
        "target_clock": _non_empty_string(
            source_snapshot.get("target_clock"),
            "target_clock",
        ),
        "current_most_critical_group_id": None,
        "candidate_path_groups": [],
        "cross_group_context": {
            "reference_group_id": None,
            "definition": "Cross-group context is not computed for branch split candidate validation.",
            "relationships": [],
        },
    }


def _vivado_path_record_dicts(
    vivado_export: VivadoCriticalPathExport | Mapping[str, Any],
) -> list[Mapping[str, Any]]:
    export = vivado_export.to_dict() if isinstance(vivado_export, VivadoCriticalPathExport) else vivado_export
    if not isinstance(export, Mapping):
        raise CandidateGroupBuildError("vivado_path_export must be an object")
    raw_paths = export.get("paths")
    if not isinstance(raw_paths, Sequence) or isinstance(
        raw_paths,
        (str, bytes, bytearray),
    ):
        raise CandidateGroupBuildError("vivado_path_export.paths must be a list")
    result: list[Mapping[str, Any]] = []
    for index, path in enumerate(raw_paths):
        if not isinstance(path, Mapping):
            raise CandidateGroupBuildError(f"vivado_path_export.paths[{index}] must be an object")
        result.append(path)
    return result


def _path_matches_selector(
    path: Mapping[str, Any],
    selector: Mapping[str, Any],
) -> bool:
    if path.get("timing_startpoint_pin") != selector.get("timing_startpoint_pin"):
        return False
    if path.get("first_data_source_pin") != selector.get("first_data_source_pin"):
        return False
    endpoints = _string_list_or_empty(selector.get("timing_endpoint_pins"))
    if path.get("timing_endpoint_pin") not in set(endpoints):
        return False
    through_pins = _string_list_or_empty(selector.get("through_data_pins"))
    if not through_pins:
        return True
    path_pins = set(_string_list_or_empty(path.get("ordered_pins")))
    path_pins.update(_string_list_or_empty(path.get("net_source_pins")))
    path_pins.update(_string_list_or_empty(path.get("net_sink_pins")))
    capture_pin = path.get("capture_data_pin")
    if isinstance(capture_pin, str) and capture_pin.strip():
        path_pins.add(capture_pin.strip())
    return all(pin in path_pins for pin in through_pins)


def _enrichment_groups_by_id(
    rapidwright_enrichment_report: Mapping[str, Any],
) -> dict[str, Mapping[str, Any]]:
    groups = rapidwright_enrichment_report.get("candidate_groups", [])
    if not isinstance(groups, Sequence) or isinstance(groups, (str, bytes, bytearray)):
        return {}
    result: dict[str, Mapping[str, Any]] = {}
    for group in groups:
        if not isinstance(group, Mapping):
            continue
        candidate_group_id = group.get("candidate_group_id")
        if isinstance(candidate_group_id, str) and candidate_group_id.strip():
            result[candidate_group_id.strip()] = group
    return result


def _broad_group_reasons(
    *,
    group: Mapping[str, Any],
    selector: Mapping[str, Any],
    parent_paths: Sequence[Mapping[str, Any]],
    enrichment_group: Mapping[str, Any],
    median_cell_bbox_area: float | None,
    config: BranchSplittingConfig,
) -> list[str]:
    reasons: list[str] = []
    validation = selector.get("validation")
    if isinstance(validation, Mapping):
        if validation.get("truncated_by_cap") is True:
            reasons.append("selector_validation_truncated_by_cap")
        queried_path_count = _validation_path_count(validation)
        max_paths = validation.get("max_paths_requested")
        if (
            queried_path_count > 0
            and isinstance(max_paths, int)
            and not isinstance(max_paths, bool)
            and queried_path_count == max_paths
            and "selector_validation_truncated_by_cap" not in reasons
        ):
            reasons.append("selector_validation_hit_path_cap")
    if len(parent_paths) > 1:
        if _paths_source_limited_for(parent_paths, "branch_records") or _paths_source_limited_for(
            parent_paths,
            "ordered_cells",
        ):
            reasons.append("vivado_path_evidence_source_limited")
        if _paths_branch_extraction_budget_limited(parent_paths):
            reasons.append("branch_extraction_budget_limited")
        if _paths_segment_fallback_budget_limited(parent_paths):
            reasons.append("segment_fallback_budget_limited")
        if _first_branch_sink_diversity(parent_paths) > 1:
            reasons.append("different_first_branches")
        if not _paths_source_limited_for(parent_paths, "branch_records"):
            net_shared_ratio = _shared_object_ratio(parent_paths, "ordered_nets")
            if net_shared_ratio is not None and net_shared_ratio < config.shared_object_ratio_threshold:
                reasons.append("low_shared_nets")
        if not _paths_source_limited_for(parent_paths, "ordered_cells"):
            cell_shared_ratio = _shared_object_ratio(parent_paths, "ordered_cells")
            if cell_shared_ratio is not None and cell_shared_ratio < config.shared_object_ratio_threshold:
                reasons.append("low_shared_cells")
    route_branches = _route_branch_list(enrichment_group)
    path_count = _timing_path_count(group)
    if path_count > 1 and _distinct_route_branch_sink_count(route_branches) > 1:
        max_appears = max(
            (_non_negative_int_or_zero(branch.get("appears_in_path_count")) for branch in route_branches),
            default=0,
        )
        if max_appears < path_count:
            reasons.append("different_route_branches")
    fanout = group.get("fanout")
    if not isinstance(fanout, Mapping):
        fanout = enrichment_group.get("fanout")
    if isinstance(fanout, Mapping):
        hot_count = _non_negative_int_or_zero(fanout.get("hot_net_count"))
        top_hot = fanout.get("top_hot_nets", [])
        has_shared_hot_net = False
        if isinstance(top_hot, Sequence) and not isinstance(top_hot, (str, bytes, bytearray)):
            has_shared_hot_net = any(
                isinstance(item, Mapping)
                and _non_negative_int_or_zero(item.get("critical_group_coverage")) > 1
                for item in top_hot
            )
        if hot_count > 0 and has_shared_hot_net:
            reasons.append("high_fanout_branch_family")
    area = _geometry_cell_bbox_area(group)
    if area is None:
        area = _geometry_cell_bbox_area(enrichment_group)
    if (
        area is not None
        and median_cell_bbox_area is not None
        and median_cell_bbox_area > 0.0
        and area >= median_cell_bbox_area * config.large_cell_bbox_area_ratio
    ):
        reasons.append("large_cell_bbox_relative_to_candidates")
    overlap = group.get("congestion_and_pressure_overlap")
    if not isinstance(overlap, Mapping):
        overlap = enrichment_group.get("congestion_and_pressure_overlap")
    if isinstance(overlap, Mapping) and _overlap_region_count(overlap) > 1:
        reasons.append("multiple_pressure_or_congestion_regions")
    return reasons


def _anchor_candidates_for_parent(
    *,
    group: Mapping[str, Any],
    selector: Mapping[str, Any],
    parent_paths: Sequence[Mapping[str, Any]],
    enrichment_group: Mapping[str, Any],
    config: BranchSplittingConfig,
) -> list[dict[str, Any]]:
    endpoint_pins = set(_string_list_or_empty(selector.get("timing_endpoint_pins")))
    excluded_pins = {
        str(selector.get("timing_startpoint_pin", "")).strip(),
        str(selector.get("first_data_source_pin", "")).strip(),
        *endpoint_pins,
    }
    rank_one_pin_set = _rank_one_path_pin_set(parent_paths)
    fanout_by_net = _fanout_by_net(group, enrichment_group)
    branch_evidence_source_limited = _paths_source_limited_for(
        parent_paths,
        "branch_records",
    )
    exported_pin_set = {
        pin
        for path in parent_paths
        for pin in (
            _string_list_or_empty(path.get("ordered_pins"))
            + _string_list_or_empty(path.get("net_source_pins"))
            + _string_list_or_empty(path.get("net_sink_pins"))
        )
    }
    candidates: dict[str, dict[str, Any]] = {}

    for branch in _route_branch_list(enrichment_group):
        sink_pin = _optional_string(branch.get("sink_pin"))
        if sink_pin is None or sink_pin in excluded_pins:
            continue
        if branch_evidence_source_limited and sink_pin not in exported_pin_set:
            continue
        net_name = _optional_string(branch.get("net"))
        path_coverage = max(1, _non_negative_int_or_zero(branch.get("appears_in_path_count")))
        representative_rank = _optional_int_value(branch.get("representative_path_rank"))
        detour_ratio = _optional_float_value(branch.get("detour_ratio")) or 0.0
        route_pip_count = _non_negative_int_or_zero(branch.get("route_pip_count"))
        fanout = fanout_by_net.get(net_name or "", {})
        captures_worst = representative_rank == 1 or sink_pin in rank_one_pin_set
        reasons = ["route_branch_sink_pin"]
        if path_coverage > 1:
            reasons.append("common_branch_point")
        if detour_ratio >= config.detour_ratio_anchor_min or route_pip_count > 0:
            reasons.append("high_route_evidence_branch")
        if fanout:
            reasons.append("high_fanout_branch_family")
        if captures_worst:
            reasons.append("captures_current_absolute_worst_path")
        _merge_anchor_candidate(
            candidates,
            through_pin=sink_pin,
            path_coverage=path_coverage,
            appears_in_path_count=path_coverage,
            detour_ratio=detour_ratio,
            route_pip_count=route_pip_count,
            fanout=_non_negative_int_or_zero(fanout.get("fanout")) if isinstance(fanout, Mapping) else 0,
            captures_worst=captures_worst,
            reasons=reasons,
        )

    sink_pin_counts: dict[str, int] = {}
    sink_pin_min_rank: dict[str, int] = {}
    for path in parent_paths:
        path_rank = _optional_int_value(path.get("path_rank")) or 0
        for sink_pin in _string_list_or_empty(path.get("net_sink_pins")):
            if sink_pin in excluded_pins:
                continue
            sink_pin_counts[sink_pin] = sink_pin_counts.get(sink_pin, 0) + 1
            if path_rank > 0:
                sink_pin_min_rank[sink_pin] = min(
                    sink_pin_min_rank.get(sink_pin, path_rank),
                    path_rank,
                )
    for sink_pin, coverage in sink_pin_counts.items():
        captures_worst = sink_pin in rank_one_pin_set or sink_pin_min_rank.get(sink_pin) == 1
        reasons = ["exported_branch_sink_pin"]
        if coverage > 1:
            reasons.append("common_branch_point")
        if captures_worst:
            reasons.append("captures_current_absolute_worst_path")
        _merge_anchor_candidate(
            candidates,
            through_pin=sink_pin,
            path_coverage=max(1, coverage),
            appears_in_path_count=max(1, coverage),
            detour_ratio=0.0,
            route_pip_count=0,
            fanout=0,
            captures_worst=captures_worst,
            reasons=reasons,
        )

    ranked = sorted(
        candidates.values(),
        key=lambda item: (
            -int(bool(item["captures_parent_worst_path"])),
            -int(item["path_coverage"]),
            -int(item["ranking_inputs"]["appears_in_path_count"]),
            -float(item["ranking_inputs"]["detour_ratio"]),
            -int(item["ranking_inputs"]["route_pip_count"]),
            -int(item["ranking_inputs"]["associated_net_fanout"]),
            str(item["through_data_pins"][0]),
        ),
    )
    return ranked[: config.max_anchor_candidates_per_parent]


def _merge_anchor_candidate(
    candidates: dict[str, dict[str, Any]],
    *,
    through_pin: str,
    path_coverage: int,
    appears_in_path_count: int,
    detour_ratio: float,
    route_pip_count: int,
    fanout: int,
    captures_worst: bool,
    reasons: Sequence[str],
) -> None:
    existing = candidates.get(through_pin)
    if existing is None:
        candidates[through_pin] = {
            "through_data_pins": [through_pin],
            "path_coverage": path_coverage,
            "captures_parent_worst_path": captures_worst,
            "anchor_reasons": sorted(set(reasons)),
            "ranking_inputs": {
                "appears_in_path_count": appears_in_path_count,
                "detour_ratio": round(detour_ratio, 6),
                "route_pip_count": route_pip_count,
                "associated_net_fanout": fanout,
            },
        }
        return
    existing["path_coverage"] = max(int(existing["path_coverage"]), path_coverage)
    existing["captures_parent_worst_path"] = bool(
        existing["captures_parent_worst_path"] or captures_worst
    )
    existing["anchor_reasons"] = sorted(set(existing["anchor_reasons"]) | set(reasons))
    ranking = existing["ranking_inputs"]
    ranking["appears_in_path_count"] = max(
        int(ranking["appears_in_path_count"]),
        appears_in_path_count,
    )
    ranking["detour_ratio"] = round(max(float(ranking["detour_ratio"]), detour_ratio), 6)
    ranking["route_pip_count"] = max(int(ranking["route_pip_count"]), route_pip_count)
    ranking["associated_net_fanout"] = max(
        int(ranking["associated_net_fanout"]),
        fanout,
    )


def _split_child_group_from_anchor(
    *,
    parent_group: Mapping[str, Any],
    selector: Mapping[str, Any],
    anchor: Mapping[str, Any],
) -> dict[str, Any]:
    through_data_pins = _string_list_or_empty(anchor.get("through_data_pins"))
    if not through_data_pins:
        raise CandidateGroupBuildError("branch split anchor lacks through_data_pins")
    if len(through_data_pins) > 2:
        raise CandidateGroupBuildError("branch split selectors may have at most two through pins")
    child_selector = CandidatePathSelector(
        target_clock=_non_empty_string(selector.get("target_clock"), "selector.target_clock"),
        group_kind=GROUP_KIND_THROUGH_BRANCH_SPLIT,
        timing_startpoint_pin=_non_empty_string(
            selector.get("timing_startpoint_pin"),
            "selector.timing_startpoint_pin",
        ),
        first_data_source_pin=_non_empty_string(
            selector.get("first_data_source_pin"),
            "selector.first_data_source_pin",
        ),
        through_data_pins=through_data_pins,
        timing_endpoint_pins=_string_list_or_empty(selector.get("timing_endpoint_pins")),
        selector_policy=_non_empty_string(
            selector.get("selector_policy"),
            "selector.selector_policy",
        ),
    )
    child_group_id = candidate_group_id_for_selector(child_selector)
    return {
        "candidate_group_id": child_group_id,
        "generated_vivado_path_group_name": generated_vivado_path_group_name_for_selector(
            child_selector
        ),
        "original_vivado_clock_group": _non_empty_string(
            parent_group.get("original_vivado_clock_group"),
            "original_vivado_clock_group",
        ),
        "current_rank": _optional_non_negative_int(
            parent_group.get("current_rank"),
            default=1,
            field="current_rank",
        )
        or 1,
        "contains_current_absolute_worst_path": bool(
            parent_group.get("contains_current_absolute_worst_path")
        )
        and bool(anchor.get("captures_parent_worst_path")),
        "selector": _selector_to_dict(child_selector),
        "timing": _copy_json_like(parent_group.get("timing", {})),
        "evidence_limits": _copy_json_like(parent_group.get("evidence_limits", {})),
        "geometry": {},
        "route_branches": [],
        "fanout": {},
        "congestion_and_pressure_overlap": {},
        "blockers": {},
        "derived_evidence_flags": {},
    }


def _route_branch_list(group: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    branches = group.get("route_branch_details")
    if not isinstance(branches, Sequence) or isinstance(branches, (str, bytes, bytearray)):
        branches = group.get("route_branches", [])
    if not isinstance(branches, Sequence) or isinstance(branches, (str, bytes, bytearray)):
        return []
    return [branch for branch in branches if isinstance(branch, Mapping)]


def _fanout_by_net(
    group: Mapping[str, Any],
    enrichment_group: Mapping[str, Any],
) -> dict[str, Mapping[str, Any]]:
    fanout = group.get("fanout")
    if not isinstance(fanout, Mapping):
        fanout = enrichment_group.get("fanout")
    if not isinstance(fanout, Mapping):
        return {}
    top_hot_nets = fanout.get("top_hot_nets", [])
    if not isinstance(top_hot_nets, Sequence) or isinstance(
        top_hot_nets,
        (str, bytes, bytearray),
    ):
        return {}
    result: dict[str, Mapping[str, Any]] = {}
    for item in top_hot_nets:
        if not isinstance(item, Mapping):
            continue
        net = _optional_string(item.get("net"))
        if net is not None:
            result[net] = item
    return result


def _path_group_results_by_group_id(validation_export: Mapping[str, Any] | Any) -> dict[str, Mapping[str, Any]]:
    payload = validation_export.to_dict() if hasattr(validation_export, "to_dict") else validation_export
    if not isinstance(payload, Mapping):
        raise CandidateGroupBuildError("path_group_validation_export must be an object")
    groups = payload.get("groups")
    if not isinstance(groups, Sequence) or isinstance(groups, (str, bytes, bytearray)):
        raise CandidateGroupBuildError("path_group_validation_export.groups must be a list")
    result: dict[str, Mapping[str, Any]] = {}
    for group in groups:
        if not isinstance(group, Mapping):
            continue
        candidate_group_id = _optional_string(group.get("candidate_group_id"))
        if candidate_group_id is not None:
            result[candidate_group_id] = group
    return result


def _selector_rejection_reason(result: Mapping[str, Any] | None) -> str:
    if result is None:
        return "selector_validation_missing"
    validation = result.get("validation")
    if isinstance(validation, Mapping):
        reason = validation.get("reason")
        if isinstance(reason, str) and reason:
            if reason == "no_setup_paths_returned":
                return "validation_returned_no_paths"
            return reason
    return "selector_validation_failed"


def _child_rejection(
    candidate_group_id: str,
    reason: str,
    *,
    selector_result: Mapping[str, Any] | None = None,
    parent_validation: Any = None,
    child_validation: Any = None,
    path_group_result: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    diagnostic: dict[str, Any] = {
        "candidate_group_id": candidate_group_id,
        "reason": reason,
    }
    if selector_result is not None:
        diagnostic["selector_status"] = selector_result.get("status")
        child_validation = selector_result.get("validation")
    if isinstance(parent_validation, Mapping):
        diagnostic["parent_queried_path_count"] = _validation_path_count(
            parent_validation
        )
        diagnostic["parent_truncated_by_cap"] = bool(
            parent_validation.get("truncated_by_cap") is True
        )
    if isinstance(child_validation, Mapping):
        diagnostic["child_queried_path_count"] = _validation_path_count(
            child_validation
        )
        diagnostic["child_truncated_by_cap"] = bool(
            child_validation.get("truncated_by_cap") is True
        )
    if isinstance(path_group_result, Mapping):
        diagnostic["path_group_status"] = path_group_result.get("status")
        diagnostic["path_group_report_timing_path_count"] = path_group_result.get(
            "report_timing_path_count"
        )
    return diagnostic


def _child_is_more_coherent(
    *,
    parent_validation: Any,
    child_validation: Any,
    parent_queried_count: int,
    child_queried_count: int,
) -> bool:
    if child_queried_count < 1:
        return False
    if parent_queried_count < 1:
        return True
    parent_truncated = bool(
        isinstance(parent_validation, Mapping)
        and parent_validation.get("truncated_by_cap") is True
    )
    child_truncated = bool(
        isinstance(child_validation, Mapping)
        and child_validation.get("truncated_by_cap") is True
    )
    if parent_truncated and not child_truncated:
        return True
    return child_queried_count < parent_queried_count


def _path_group_result_ok(result: Mapping[str, Any] | None) -> bool:
    if not isinstance(result, Mapping):
        return False
    path_count = result.get("report_timing_path_count")
    return (
        result.get("status") == "ok"
        and result.get("created") is True
        and result.get("report_timing_group_succeeded") is True
        and isinstance(path_count, int)
        and not isinstance(path_count, bool)
        and path_count > 0
        and result.get("cleanup_succeeded") is True
    )


def _rank_snapshot_groups(groups: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        (_copy_json_like(group) for group in groups),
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


def _current_most_critical_group_id(
    ranked_groups: Sequence[Mapping[str, Any]],
) -> str | None:
    current_groups = [
        _non_empty_string(group.get("candidate_group_id"), "candidate_group_id")
        for group in ranked_groups
        if bool(group.get("contains_current_absolute_worst_path"))
    ]
    if not current_groups:
        return None
    return current_groups[0]


def _apply_snapshot_ranks(
    groups: list[dict[str, Any]],
    current_most_critical_group_id: str | None,
) -> None:
    for rank, group in enumerate(groups, start=1):
        group["current_rank"] = rank
        group["contains_current_absolute_worst_path"] = (
            current_most_critical_group_id is not None
            and group.get("candidate_group_id") == current_most_critical_group_id
        )


def _sorted_child_diagnostics(items: Sequence[Any]) -> list[dict[str, Any]]:
    diagnostics = [dict(item) for item in items if isinstance(item, Mapping)]
    return sorted(
        diagnostics,
        key=lambda item: (
            str(item.get("candidate_group_id", "")),
            str(item.get("reason", "")),
        ),
    )


def _validation_path_count(validation: Any) -> int:
    if not isinstance(validation, Mapping):
        return 0
    return _non_negative_int_or_zero(validation.get("queried_path_count"))


def _timing_path_count(group: Mapping[str, Any]) -> int:
    timing = group.get("timing")
    if isinstance(timing, Mapping):
        return _non_negative_int_or_zero(timing.get("path_count"))
    return 0


def _first_branch_sink_diversity(paths: Sequence[Mapping[str, Any]]) -> int:
    first_sinks: set[str] = set()
    for path in paths:
        sinks = _string_list_or_empty(path.get("net_sink_pins"))
        if sinks:
            first_sinks.add(sinks[0])
    return len(first_sinks)


def _shared_object_ratio(
    paths: Sequence[Mapping[str, Any]],
    field: str,
) -> float | None:
    object_sets = [set(_string_list_or_empty(path.get(field))) for path in paths]
    object_sets = [items for items in object_sets if items]
    if len(object_sets) < 2:
        return None
    shared = set.intersection(*object_sets)
    union = set.union(*object_sets)
    if not union:
        return None
    return len(shared) / len(union)


def _paths_source_limited_for(
    paths: Sequence[Mapping[str, Any]],
    limit_name: str,
) -> bool:
    for path in paths:
        if limit_name == "branch_records":
            branch_extraction = path.get("branch_extraction")
            if (
                isinstance(branch_extraction, Mapping)
                and branch_extraction.get("source_limited") is True
            ):
                return True
        evidence_limits = path.get("evidence_limits")
        if not isinstance(evidence_limits, Mapping):
            continue
        limits = evidence_limits.get("limits")
        if not isinstance(limits, Mapping):
            continue
        entry = limits.get(limit_name)
        if isinstance(entry, Mapping) and entry.get("truncated_by_cap") is True:
            return True
    return False


def _paths_branch_extraction_budget_limited(
    paths: Sequence[Mapping[str, Any]],
) -> bool:
    for path in paths:
        branch_extraction = path.get("branch_extraction")
        if not isinstance(branch_extraction, Mapping):
            continue
        if branch_extraction.get("status") == "budget_limited":
            return True
        if _non_negative_int_or_zero(
            branch_extraction.get("unscanned_adjacent_pair_count_upper_bound")
        ) > 0:
            return True
        if branch_extraction.get("anchor_search_limited") is True:
            return True
    return False


def _paths_segment_fallback_budget_limited(
    paths: Sequence[Mapping[str, Any]],
) -> bool:
    for path in paths:
        branch_extraction = path.get("branch_extraction")
        if not isinstance(branch_extraction, Mapping):
            continue
        if _non_negative_int_or_zero(
            branch_extraction.get("segment_fallback_skipped_by_budget")
        ) > 0:
            return True
    return False


def _distinct_route_branch_sink_count(branches: Sequence[Mapping[str, Any]]) -> int:
    return len(
        {
            sink_pin
            for branch in branches
            for sink_pin in [_optional_string(branch.get("sink_pin"))]
            if sink_pin is not None
        }
    )


def _geometry_cell_bbox_area(group: Mapping[str, Any]) -> float | None:
    geometry = group.get("geometry")
    if not isinstance(geometry, Mapping):
        return None
    bbox = geometry.get("cell_bbox_tiles")
    if not isinstance(bbox, Mapping):
        return None
    area = bbox.get("area_tiles2")
    if area is None:
        area = bbox.get("area")
    if area is None:
        xmin = bbox.get("xmin")
        xmax = bbox.get("xmax")
        ymin = bbox.get("ymin")
        ymax = bbox.get("ymax")
        if None not in (xmin, xmax, ymin, ymax):
            return float(
                (_finite_int(xmax, "xmax") - _finite_int(xmin, "xmin") + 1)
                * (_finite_int(ymax, "ymax") - _finite_int(ymin, "ymin") + 1)
            )
        return None
    return _finite_float(area, "cell_bbox_tiles.area_tiles2")


def _overlap_region_count(overlap: Mapping[str, Any]) -> int:
    count = 0
    vivado = overlap.get("vivado")
    if isinstance(vivado, Mapping):
        areas = vivado.get("areas", [])
        if isinstance(areas, Sequence) and not isinstance(areas, (str, bytes, bytearray)):
            count += len(areas)
    pressure = overlap.get("rapidwright_pressure")
    if isinstance(pressure, Mapping):
        regions = pressure.get("regions", [])
        if isinstance(regions, Sequence) and not isinstance(regions, (str, bytes, bytearray)):
            count += len(regions)
    return count


def _rank_one_path_pin_set(paths: Sequence[Mapping[str, Any]]) -> set[str]:
    for path in paths:
        if _optional_int_value(path.get("path_rank")) != 1:
            continue
        pins = set(_string_list_or_empty(path.get("ordered_pins")))
        pins.update(_string_list_or_empty(path.get("net_source_pins")))
        pins.update(_string_list_or_empty(path.get("net_sink_pins")))
        capture_pin = path.get("capture_data_pin")
        if isinstance(capture_pin, str) and capture_pin.strip():
            pins.add(capture_pin.strip())
        return pins
    return set()


def _median_or_none(values: Iterable[float]) -> float | None:
    finite_values = sorted(_finite_values_or_empty(values))
    if not finite_values:
        return None
    count = len(finite_values)
    midpoint = count // 2
    if count % 2:
        return finite_values[midpoint]
    return (finite_values[midpoint - 1] + finite_values[midpoint]) / 2.0


def _finite_values_or_empty(values: Iterable[float]) -> list[float]:
    result: list[float] = []
    for value in values:
        result.append(_finite_float(value, "aggregate"))
    return result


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
        "anchor_search_limit",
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
        "evidence_limits": _aggregate_group_evidence_limits(group.paths),
    }


def _selector_to_dict(selector: CandidatePathSelector) -> dict[str, Any]:
    payload = selector.to_canonical_dict()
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
        "paths_with_anchor_search_budget_reached": branch_extraction[
            "paths_with_anchor_search_budget_reached"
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
    paths_with_anchor_budget = 0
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
    configured_anchor_search_limit: int | None = None
    for path in paths:
        branch_extraction = path.branch_extraction
        branch_pair_scan_limit = _non_negative_int_or_zero(
            branch_extraction.get("branch_pair_scan_limit")
        )
        segment_fallback_limit = _non_negative_int_or_zero(
            branch_extraction.get("segment_fallback_limit")
        )
        anchor_search_limit = _non_negative_int_or_zero(
            branch_extraction.get("anchor_search_limit")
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
        configured_anchor_search_limit = (
            anchor_search_limit
            if configured_anchor_search_limit is None
            else min(configured_anchor_search_limit, anchor_search_limit)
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
        anchor_limited = branch_extraction.get("anchor_search_limited") is True
        branch_pair_budget_reached = branch_pairs_skipped > 0 or unscanned_upper > 0
        if branch_pair_budget_reached:
            paths_with_branch_pair_budget += 1
        if segment_skipped > 0:
            paths_with_segment_budget += 1
        if anchor_limited:
            paths_with_anchor_budget += 1
        if branch_pair_budget_reached or segment_skipped > 0 or anchor_limited:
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
        "paths_with_anchor_search_budget_reached": paths_with_anchor_budget,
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
            "anchor_search_limit": configured_anchor_search_limit,
        },
        "route_branch_observations_complete": not source_limited,
        "branch_splitting_decisions_may_be_constrained": source_limited,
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
