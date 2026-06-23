from __future__ import annotations

import math
import re
from urllib.parse import unquote
from collections.abc import Mapping, Sequence
from enum import Enum
from pathlib import Path
from typing import Any


def build_prompt_attempt_summary(
    *,
    candidate: Mapping[str, Any],
    provenance: Mapping[str, Any] | None = None,
    rationale: str | None = None,
    recipe_runtime_sec: float | None = None,
    controller_loop_runtime_sec: float | None = None,
    pre_action_feature_snapshot: Mapping[str, Any] | Any | None = None,
    post_action_feature_snapshot: Mapping[str, Any] | Any | None = None,
) -> dict[str, Any]:
    if not isinstance(candidate, Mapping):
        raise ValueError("candidate must be a mapping")
    if provenance is not None and not isinstance(provenance, Mapping):
        raise ValueError("provenance must be a mapping when provided")

    scope_data = _scope_data(provenance)
    global_before = _global_metrics(
        candidate.get("contest_before"),
        _global_timing(scope_data, "before"),
    )
    raw_global_after = _global_metrics(
        candidate.get("contest_after"),
        _global_timing(scope_data, "after"),
    )
    rejection_reason = _string_or_none(candidate.get("rejection_reason"))
    global_after, global_after_is_attempted = _prompt_global_after_metrics(
        raw_global_after,
        scope_data,
        rejected=rejection_reason is not None,
    )
    record: dict[str, Any] = {}
    _put(record, "iteration", _int_or_none(candidate.get("iteration")))
    _put(record, "action_id", _string_or_none(candidate.get("action_id")))
    _put(record, "outcome", _string_or_none(candidate.get("outcome")))
    _put(
        record,
        "recipe_runtime_sec",
        _number_or_none(recipe_runtime_sec),
        include_none=True,
    )
    _put(
        record,
        "full_controller_loop_runtime_sec",
        _number_or_none(controller_loop_runtime_sec),
        include_none=True,
    )
    _put(
        record,
        "delta_fmax_mhz",
        _prompt_delta_fmax_mhz(
            candidate.get("delta_fmax_mhz"),
            global_before,
            global_after,
            prefer_global_delta=global_after_is_attempted,
        ),
    )
    _put(
        record,
        "delta_worst_slack_ns",
        _delta_worst_slack_ns(global_before, global_after),
    )
    temporary_target = _number_or_none(
        scope_data.get("temporary_setup_wns_target_effective_ns")
    )
    if temporary_target is not None:
        record["temporary_setup_wns_target_effective_ns"] = temporary_target
        temporary_clock_worst_slack = _temporary_clock_worst_slack_after_ns(
            temporary_target,
            record.get("delta_worst_slack_ns"),
        )
        if temporary_clock_worst_slack is not None:
            record["temporary_clock_worst_slack_after_ns"] = (
                temporary_clock_worst_slack
            )
    _put(record, "params", _clean_params(candidate.get("action_params")))
    record["global_before"] = global_before
    record["global_after"] = global_after
    clean_rationale = _string_or_none(rationale)
    if clean_rationale is None:
        clean_rationale = _string_or_none(candidate.get("rationale"))
    _put(record, "rationale", clean_rationale)
    if rejection_reason:
        record["rejection_reason"] = rejection_reason
        record["post_action_note"] = _post_action_note_for_rejection(
            rejection_reason,
            candidate.get("iteration"),
        )
        failure_detail = _tool_failure_detail(scope_data)
        if failure_detail is not None:
            record["tool_failure_detail"] = failure_detail
        failure_note = _tool_failure_note(failure_detail)
        if failure_note is not None:
            record["tool_failure_note"] = failure_note
    followup_result = _custom_followup_result(scope_data, global_before)
    if followup_result:
        record["custom_followup_result"] = followup_result
    physopt_report_summary = _physopt_report_summary(scope_data)
    if physopt_report_summary:
        record["physopt_report_summary"] = physopt_report_summary
    if candidate.get("outcome") == "ACCEPTED_NEUTRAL":
        record["neutral_result_note"] = _accepted_neutral_result_note(
            physopt_report_summary
        )
    target_group_results = _target_group_results(scope_data)
    if target_group_results:
        record["target_group_results"] = target_group_results
    elif _is_physopt_action(candidate):
        critical_region_summary = _critical_region_summary(
            pre_action_feature_snapshot=pre_action_feature_snapshot,
            post_action_feature_snapshot=post_action_feature_snapshot,
        )
        if critical_region_summary:
            record["critical_region_summary"] = critical_region_summary
    detour_move_summary = _detour_move_apply_summary(scope_data)
    if detour_move_summary:
        record["detour_move_apply_summary"] = detour_move_summary
    return _ordered_attempt_record(_json_dict_without_forbidden(record))


def attach_post_action_feature_summary(
    record: Mapping[str, Any],
    *,
    post_action_feature_snapshot: Mapping[str, Any] | Any | None,
) -> dict[str, Any]:
    updated = _json_dict_without_forbidden(record)
    summary = updated.get("critical_region_summary")
    if not isinstance(summary, Mapping):
        return updated
    if "post_action_worst_fingerprint" in summary:
        return updated
    post_fingerprint = _worst_group_fingerprint(post_action_feature_snapshot)
    if not post_fingerprint:
        return updated
    updated["critical_region_summary"] = {
        **dict(summary),
        "post_action_worst_fingerprint": post_fingerprint,
    }
    return updated


def summarize_previous_attempts(
    attempts: Sequence[Mapping[str, Any]],
) -> tuple[dict[str, Any], ...]:
    if not isinstance(attempts, Sequence) or isinstance(
        attempts,
        (str, bytes, bytearray),
    ):
        raise ValueError("attempts must be a sequence of mappings")
    result: list[dict[str, Any]] = []
    for index, attempt in enumerate(attempts):
        if not isinstance(attempt, Mapping):
            raise ValueError(f"attempts[{index}] must be a mapping")
        result.append(_ordered_attempt_record(_json_dict_without_forbidden(attempt)))
    return tuple(result)


def _ordered_attempt_record(record: Mapping[str, Any]) -> dict[str, Any]:
    normalized = dict(record)
    old_runtime = normalized.pop("controller_loop_runtime_sec", None)
    if (
        "full_controller_loop_runtime_sec" not in normalized
        and old_runtime is not None
    ):
        normalized["full_controller_loop_runtime_sec"] = old_runtime
    if "delta_fmax_mhz" in normalized:
        rounded_delta = _rounded_delta_fmax_mhz(normalized.get("delta_fmax_mhz"))
        if rounded_delta is None:
            normalized.pop("delta_fmax_mhz", None)
        else:
            normalized["delta_fmax_mhz"] = rounded_delta
    if "delta_worst_slack_ns" in normalized:
        rounded_delta = _rounded_delta_worst_slack_ns(
            normalized.get("delta_worst_slack_ns")
        )
        if rounded_delta is None:
            normalized.pop("delta_worst_slack_ns", None)
        else:
            normalized["delta_worst_slack_ns"] = rounded_delta
    elif isinstance(normalized.get("global_before"), Mapping) and isinstance(
        normalized.get("global_after"),
        Mapping,
    ):
        delta_worst_slack = _delta_worst_slack_ns(
            normalized["global_before"],
            normalized["global_after"],
        )
        if delta_worst_slack is not None:
            normalized["delta_worst_slack_ns"] = delta_worst_slack
    if "temporary_clock_worst_slack_after_ns" in normalized:
        rounded_temporary_slack = _rounded_delta_worst_slack_ns(
            normalized.get("temporary_clock_worst_slack_after_ns")
        )
        if rounded_temporary_slack is None:
            normalized.pop("temporary_clock_worst_slack_after_ns", None)
        else:
            normalized["temporary_clock_worst_slack_after_ns"] = (
                rounded_temporary_slack
            )
    elif (
        "temporary_setup_wns_target_effective_ns" in normalized
        and "delta_worst_slack_ns" in normalized
    ):
        temporary_clock_worst_slack = _temporary_clock_worst_slack_after_ns(
            normalized.get("temporary_setup_wns_target_effective_ns"),
            normalized.get("delta_worst_slack_ns"),
        )
        if temporary_clock_worst_slack is not None:
            normalized["temporary_clock_worst_slack_after_ns"] = (
                temporary_clock_worst_slack
            )
    priority = (
        "iteration",
        "action_id",
        "outcome",
        "params",
        "full_controller_loop_runtime_sec",
        "recipe_runtime_sec",
        "delta_fmax_mhz",
        "delta_worst_slack_ns",
        "temporary_setup_wns_target_effective_ns",
        "temporary_clock_worst_slack_after_ns",
        "global_before",
        "global_after",
        "rationale",
        "neutral_result_note",
        "rejection_reason",
        "post_action_note",
        "tool_failure_detail",
        "tool_failure_note",
        "custom_followup_result",
        "physopt_report_summary",
        "target_group_results",
        "critical_region_summary",
    )
    ordered: dict[str, Any] = {}
    for key in priority:
        if key in normalized:
            ordered[key] = normalized.pop(key)
    ordered.update(normalized)
    return ordered


def _scope_data(provenance: Mapping[str, Any] | None) -> Mapping[str, Any]:
    if provenance is None:
        return {}
    scope_data = provenance.get("scope_data")
    return scope_data if isinstance(scope_data, Mapping) else {}


def _post_action_note_for_rejection(
    rejection_reason: str,
    iteration: Any,
) -> str:
    if rejection_reason == "physopt_no_design_change":
        return (
            "Vivado phys_opt_design completed, but report_phys_opt recorded zero "
            "physical optimization edits and the measured Fmax delta was within "
            "the no-change tolerance. Design state did not meaningfully mutate; "
            "continue using the previous feature snapshot for analysis."
        )
    if rejection_reason == "custom_followup_loss_too_large":
        return (
            "The custom edit regressed local Fmax more than the allowed follow-up "
            "loss, so the follow-up phys_opt_design directive was not run. "
            "Design state was rolled back."
        )
    if rejection_reason == "custom_followup_local_delta_unknown":
        return (
            "The custom edit reached the follow-up decision point, but the local "
            "Fmax delta could not be measured. The follow-up directive was not "
            "run and design state was rolled back."
        )
    return "candidate rejected; design state rolled back"


def _is_physopt_action(candidate: Mapping[str, Any]) -> bool:
    action_id = candidate.get("action_id")
    return action_id in {"physopt.design", "physopt.directive"}


def _physopt_report_summary(scope_data: Mapping[str, Any]) -> dict[str, Any]:
    value = scope_data.get("physopt_report_summary")
    if not isinstance(value, Mapping):
        return {}
    result: dict[str, Any] = {}
    for key in (
        "did_mutate",
        "total_reported_actions",
        "action_counts",
        "reported_wns_change_ns",
    ):
        if key in value:
            result[key] = _json_ready_without_forbidden(value[key])
    return result


def _accepted_neutral_result_note(
    physopt_report_summary: Mapping[str, Any],
) -> str:
    did_mutate = physopt_report_summary.get("did_mutate")
    if did_mutate is False:
        return (
            "Fmax was effectively unchanged and Vivado report_phys_opt recorded "
            "zero physical optimization edits. Use the previous feature snapshot "
            "for analysis."
        )
    if did_mutate is True:
        total = _int_or_none(physopt_report_summary.get("total_reported_actions"))
        count_text = "" if total is None else f" ({total} reported edit actions)"
        return (
            "Fmax was effectively unchanged, but Vivado report_phys_opt recorded "
            f"physical optimization edits{count_text}. Treat this as an edited "
            "neutral design state: something changed, but the contest-clock Fmax "
            "frontier did not improve."
        )
    return _ACCEPTED_NEUTRAL_RESULT_NOTE


def _critical_region_summary(
    *,
    pre_action_feature_snapshot: Mapping[str, Any] | Any | None,
    post_action_feature_snapshot: Mapping[str, Any] | Any | None,
) -> dict[str, Any]:
    result: dict[str, Any] = {}
    pre_fingerprint = _worst_group_fingerprint(pre_action_feature_snapshot)
    if pre_fingerprint:
        result["pre_action_worst_fingerprint"] = pre_fingerprint
    post_fingerprint = _worst_group_fingerprint(post_action_feature_snapshot)
    if post_fingerprint:
        result["post_action_worst_fingerprint"] = post_fingerprint
    return result


def _worst_group_fingerprint(
    feature_snapshot: Mapping[str, Any] | Any | None,
) -> dict[str, Any]:
    payload = _mapping_payload(feature_snapshot)
    candidate_snapshot = payload.get("candidate_path_group_snapshot")
    if isinstance(candidate_snapshot, Mapping):
        payload = candidate_snapshot
    groups = payload.get("candidate_path_groups")
    if not isinstance(groups, Sequence) or isinstance(groups, (str, bytes, bytearray)):
        return {}
    first_group = next((item for item in groups if isinstance(item, Mapping)), None)
    if first_group is None:
        return {}
    return _group_fingerprint(first_group)


def _mapping_payload(value: Mapping[str, Any] | Any | None) -> Mapping[str, Any]:
    if value is None:
        return {}
    if hasattr(value, "to_dict"):
        payload = value.to_dict()
        return payload if isinstance(payload, Mapping) else {}
    return value if isinstance(value, Mapping) else {}


def _group_fingerprint(group: Mapping[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    worst_slack = _group_worst_slack(group)
    if worst_slack is not None:
        result["worst_slack_ns"] = worst_slack
    geometry = group.get("geometry")
    if isinstance(geometry, Mapping):
        endpoint_midpoint = geometry.get("endpoint_midpoint_xy")
        if _is_sequence(endpoint_midpoint):
            result["endpoint_midpoint_xy"] = _json_ready(list(endpoint_midpoint))
        cell_bbox = geometry.get("cell_bbox_tiles")
        if isinstance(cell_bbox, Mapping):
            result["cell_bbox_tiles"] = _json_ready_without_forbidden(cell_bbox)
    route_tile_count = _max_route_branch_number(group, "route_tile_count")
    if route_tile_count is not None:
        result["route_tile_count_max"] = route_tile_count
    detour_ratio = _max_route_branch_number(group, "detour_ratio")
    if detour_ratio is not None:
        result["detour_ratio_max"] = detour_ratio
    return result


def _group_worst_slack(group: Mapping[str, Any]) -> float | None:
    for value in (
        group.get("candidate_group_wns_ns"),
        (
            group.get("group_timing", {}).get("worst_slack_ns")
            if isinstance(group.get("group_timing"), Mapping)
            else None
        ),
        (
            group.get("timing", {}).get("worst_slack_ns")
            if isinstance(group.get("timing"), Mapping)
            else None
        ),
    ):
        number = _number_or_none(value)
        if number is not None:
            return number
    covered_paths = group.get("covered_seed_paths")
    if not _is_sequence(covered_paths):
        return None
    slacks = [
        _number_or_none(path.get("slack_ns"))
        for path in covered_paths
        if isinstance(path, Mapping)
    ]
    finite_slacks = [value for value in slacks if value is not None]
    return min(finite_slacks) if finite_slacks else None


def _max_route_branch_number(
    group: Mapping[str, Any],
    field_name: str,
) -> float | None:
    branches = group.get("route_branches")
    if not _is_sequence(branches):
        return None
    values = [
        _number_or_none(branch.get(field_name))
        for branch in branches
        if isinstance(branch, Mapping)
    ]
    finite_values = [value for value in values if value is not None]
    return max(finite_values) if finite_values else None


def _is_sequence(value: Any) -> bool:
    return isinstance(value, Sequence) and not isinstance(
        value,
        (str, bytes, bytearray),
    )


def _global_timing(scope_data: Mapping[str, Any], label: str) -> Mapping[str, Any]:
    global_timing = scope_data.get("global_timing")
    if not isinstance(global_timing, Mapping):
        return {}
    timing = global_timing.get(label)
    return timing if isinstance(timing, Mapping) else {}


def _prompt_global_after_metrics(
    raw_global_after: Mapping[str, Any],
    scope_data: Mapping[str, Any],
    *,
    rejected: bool,
) -> tuple[dict[str, Any], bool]:
    result = dict(raw_global_after)
    if not rejected:
        return result, False
    for key in ("followup_metrics", "local_metrics"):
        attempted = _global_metrics(scope_data.get(key), {})
        if not _has_any_global_metric(attempted):
            continue
        for metric_key, metric_value in attempted.items():
            if metric_value is not None or metric_key in result:
                result[metric_key] = metric_value
        return result, True
    return result, False


def _has_any_global_metric(metrics: Mapping[str, Any]) -> bool:
    return any(_number_or_none(metrics.get(key)) is not None for key in metrics)


def _global_metrics(metrics: Any, timing: Mapping[str, Any]) -> dict[str, Any]:
    metric_map = metrics if isinstance(metrics, Mapping) else {}
    return {
        "wns_ns": _first_number(
            metric_map.get("wns_ns"),
            timing.get("setup_wns_ns"),
        ),
        "tns_ns": _first_number(
            metric_map.get("tns_ns"),
            timing.get("setup_tns_ns"),
        ),
        "fmax_mhz": _number_or_none(metric_map.get("fmax_mhz")),
    }


def _prompt_delta_fmax_mhz(
    candidate_delta: Any,
    global_before: Mapping[str, Any],
    global_after: Mapping[str, Any],
    *,
    prefer_global_delta: bool,
) -> float | None:
    if prefer_global_delta:
        before_fmax = _number_or_none(global_before.get("fmax_mhz"))
        after_fmax = _number_or_none(global_after.get("fmax_mhz"))
        if before_fmax is not None and after_fmax is not None:
            return _rounded_delta_fmax_mhz(after_fmax - before_fmax)
    return _rounded_delta_fmax_mhz(candidate_delta)


def _local_results(scope_data: Mapping[str, Any]) -> list[dict[str, Any]]:
    return _target_group_results(scope_data)


def _target_group_results(scope_data: Mapping[str, Any]) -> list[dict[str, Any]]:
    local_timing = scope_data.get("local_timing")
    if not isinstance(local_timing, Sequence) or isinstance(
        local_timing,
        (str, bytes, bytearray),
    ):
        return []
    fingerprints = _selected_group_fingerprints(scope_data)
    result: list[dict[str, Any]] = []
    for item in local_timing:
        if not isinstance(item, Mapping):
            continue
        group_id = _string_or_none(item.get("candidate_group_id"))
        if group_id is None:
            continue
        if "worst_slack_before_ns" not in item and "worst_slack_after_ns" not in item:
            continue
        target_result: dict[str, Any] = {}
        pre_action_fingerprint = dict(fingerprints.get(group_id, {}))
        worst_slack_before = _number_or_none(item.get("worst_slack_before_ns"))
        if worst_slack_before is not None:
            pre_action_fingerprint.setdefault("worst_slack_ns", worst_slack_before)
        if pre_action_fingerprint:
            target_result["pre_action_fingerprint"] = pre_action_fingerprint
        worst_slack_after = _number_or_none(item.get("worst_slack_after_ns"))
        if worst_slack_after is not None:
            target_result["post_action_timing"] = {
                "worst_slack_ns": worst_slack_after,
            }
        result.append(target_result)
    return result


def _selected_group_fingerprints(
    scope_data: Mapping[str, Any],
) -> dict[str, Mapping[str, Any]]:
    values = scope_data.get("selected_group_fingerprints")
    if not isinstance(values, Sequence) or isinstance(values, (str, bytes, bytearray)):
        return {}
    result: dict[str, Mapping[str, Any]] = {}
    for item in values:
        if not isinstance(item, Mapping):
            continue
        group_id = _string_or_none(item.get("candidate_group_id"))
        fingerprint = item.get("pre_action_fingerprint")
        if group_id is not None and isinstance(fingerprint, Mapping):
            result[group_id] = _json_dict_without_forbidden(fingerprint)
    return result


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        return []
    return [
        item.strip()
        for item in value
        if isinstance(item, str) and item.strip()
    ]


def _clean_params(value: Any) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        return {}
    return {
        str(key): _json_ready_without_forbidden(item)
        for key, item in value.items()
        if str(key) not in _FORBIDDEN_PROMPT_HISTORY_FIELDS
    }


def _tool_failure_detail(scope_data: Mapping[str, Any]) -> str | None:
    detail = _string_or_none(scope_data.get("failure_detail"))
    if detail is None:
        return None
    if _is_custom_followup_gate_detail(detail):
        return None
    detour_summary = _detour_profile_failure_summary(detail)
    if detour_summary is not None:
        return _compact_text(detour_summary["summary"], max_length=900)
    return _compact_text(unquote(detail), max_length=900)


def _is_custom_followup_gate_detail(detail: str) -> bool:
    return (
        "custom_followup_local_loss_too_large" in detail
        or "custom_followup_local_delta_gate_not_met" in detail
        or "custom_followup_local_delta_unknown" in detail
    )


def _tool_failure_note(failure_detail: str | None) -> str | None:
    if failure_detail is None:
        return None
    lowered = failure_detail.lower()
    if "temporary clock constraint" in lowered:
        return (
            "Temporary WNS targeting failed in the clock-constraint algorithm. "
            "Do not use temporary_setup_wns_target_ns again for this design "
            "session; choose an action without a temporary clock target."
        )
    return None


def _detour_move_apply_summary(scope_data: Mapping[str, Any]) -> list[dict[str, Any]]:
    apply_result = scope_data.get("apply_result")
    if not isinstance(apply_result, Mapping):
        return _detour_profile_failure_summary_list(scope_data)
    raw_summary = apply_result.get("profile_fallback_summary")
    if not isinstance(raw_summary, Sequence) or isinstance(
        raw_summary,
        (str, bytes, bytearray),
    ):
        return _detour_profile_failure_summary_list(scope_data)
    result: list[dict[str, Any]] = []
    for item in raw_summary:
        if not isinstance(item, Mapping):
            continue
        compact: dict[str, Any] = {}
        for key in (
            "move_id",
            "requested_profile",
            "applied_profile",
            "attempted_profiles",
            "failed_profiles",
            "summary",
        ):
            value = item.get(key)
            if key in {"attempted_profiles", "failed_profiles"}:
                names = _string_list(value)
                if names:
                    compact[key] = names
                continue
            text = _string_or_none(value)
            if text is not None:
                compact[key] = text
        if compact:
            result.append(compact)
    return result


def _detour_profile_failure_summary_list(
    scope_data: Mapping[str, Any],
) -> list[dict[str, Any]]:
    failure_detail = _string_or_none(scope_data.get("failure_detail"))
    if failure_detail is None:
        return []
    failure_summary = _detour_profile_failure_summary(failure_detail)
    return [] if failure_summary is None else [failure_summary]


def _detour_profile_failure_summary(detail: str) -> dict[str, Any] | None:
    decoded = unquote(detail)
    match = re.search(
        r"Could not find routable sites for all profiles tried for .*?\. "
        r"Requested (?P<requested>[^;]+); tried (?P<tried>[^.]+)\.",
        decoded,
    )
    if match is None:
        return None
    requested = match.group("requested").strip()
    attempted = [
        item.strip()
        for item in match.group("tried").split(",")
        if item.strip()
    ]
    compact: dict[str, Any] = {
        "requested_profile": requested,
        "attempted_profiles": attempted,
        "failed_profiles": attempted,
        "summary": (
            "Could not find routable site for all detour profiles tried: "
            + ", ".join(attempted)
            + "."
        ),
    }
    return compact


def _custom_followup_result(
    scope_data: Mapping[str, Any],
    global_before: Mapping[str, Any],
) -> dict[str, Any]:
    followup = scope_data.get("followup")
    if not isinstance(followup, Mapping):
        return {}
    local_metrics = scope_data.get("local_metrics")
    followup_metrics = scope_data.get("followup_metrics")
    failure_detail = _string_or_none(scope_data.get("failure_detail"))
    local_delta = _followup_local_delta_fmax_mhz(
        global_before=global_before,
        local_metrics=local_metrics if isinstance(local_metrics, Mapping) else {},
    )
    result: dict[str, Any] = {}
    directive = _string_or_none(followup.get("directive"))
    if directive is not None:
        result["directive"] = directive
    max_loss = _number_or_none(followup.get("max_local_fmax_loss_mhz"))
    if max_loss is None:
        legacy_threshold = _number_or_none(
            followup.get("required_local_delta_fmax_mhz_at_least")
        )
        if legacy_threshold is not None:
            max_loss = max(0.0, -legacy_threshold)
    if max_loss is not None:
        result["max_local_fmax_loss_mhz"] = max_loss
    if local_delta is not None:
        result["local_delta_fmax_mhz"] = _rounded_delta_fmax_mhz(local_delta)
    if isinstance(followup_metrics, Mapping) and followup_metrics:
        result["status"] = "ran"
        followup_delta = _followup_final_delta_fmax_mhz(
            local_metrics=local_metrics if isinstance(local_metrics, Mapping) else {},
            followup_metrics=followup_metrics,
        )
        if followup_delta is not None:
            result["followup_delta_fmax_mhz"] = _rounded_delta_fmax_mhz(followup_delta)
        return result
    if (
        failure_detail
        and "custom_followup_local_loss_too_large" in failure_detail
    ):
        result["status"] = "loss_too_large"
        return result
    if (
        failure_detail
        and "custom_followup_local_delta_unknown" in failure_detail
    ):
        result["status"] = "local_delta_unknown"
        return result
    if failure_detail and "custom_followup_local_delta_gate_not_met" in failure_detail:
        result["status"] = "loss_too_large"
        return result
    if local_delta is not None and local_delta >= 0.0:
        result["status"] = "NOT_RAN_local_already_positive"
        return result
    result["status"] = "not_reached"
    return result


def _followup_local_delta_fmax_mhz(
    *,
    global_before: Mapping[str, Any],
    local_metrics: Mapping[str, Any],
) -> float | None:
    before_fmax = _number_or_none(global_before.get("fmax_mhz"))
    local_fmax = _number_or_none(local_metrics.get("fmax_mhz"))
    if before_fmax is None or local_fmax is None:
        return None
    return local_fmax - before_fmax


def _followup_final_delta_fmax_mhz(
    *,
    local_metrics: Mapping[str, Any],
    followup_metrics: Mapping[str, Any],
) -> float | None:
    local_fmax = _number_or_none(local_metrics.get("fmax_mhz"))
    followup_fmax = _number_or_none(followup_metrics.get("fmax_mhz"))
    if local_fmax is None or followup_fmax is None:
        return None
    return followup_fmax - local_fmax


def _json_dict_without_forbidden(value: Mapping[str, Any]) -> dict[str, Any]:
    ready = _json_ready_without_forbidden(value)
    if not isinstance(ready, Mapping):
        raise ValueError("summary is not a mapping")
    return dict(ready)


def _json_ready_without_forbidden(value: Any) -> Any:
    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        for key, item in value.items():
            text_key = str(key)
            if text_key in _FORBIDDEN_PROMPT_HISTORY_FIELDS:
                continue
            result[text_key] = _json_ready_without_forbidden(item)
        return result
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [_json_ready_without_forbidden(item) for item in value]
    return _json_ready(value)


def _json_ready(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Mapping):
        return {str(key): _json_ready(item) for key, item in value.items()}
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [_json_ready(item) for item in value]
    if hasattr(value, "to_json_dict"):
        return value.to_json_dict()
    if hasattr(value, "to_dict"):
        return value.to_dict()
    return value


def _put(
    record: dict[str, Any],
    key: str,
    value: Any,
    *,
    include_none: bool = False,
) -> None:
    if value is not None or include_none:
        record[key] = value


def _first_number(*values: Any) -> float | None:
    for value in values:
        result = _number_or_none(value)
        if result is not None:
            return result
    return None


def _number_or_none(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        result = float(value)
        return result if math.isfinite(result) else None
    return None


def _rounded_delta_fmax_mhz(value: Any) -> float | None:
    number = _number_or_none(value)
    if number is None:
        return None
    if abs(number) <= _DELTA_FMAX_ZERO_EPSILON_MHZ:
        return 0.0
    return round(number, 6)


def _delta_worst_slack_ns(
    global_before: Mapping[str, Any],
    global_after: Mapping[str, Any],
) -> float | None:
    before_wns = _number_or_none(global_before.get("wns_ns"))
    after_wns = _number_or_none(global_after.get("wns_ns"))
    if before_wns is None or after_wns is None:
        return None
    return _rounded_delta_worst_slack_ns(after_wns - before_wns)


def _rounded_delta_worst_slack_ns(value: Any) -> float | None:
    number = _number_or_none(value)
    if number is None:
        return None
    if abs(number) <= _DELTA_WORST_SLACK_ZERO_EPSILON_NS:
        return 0.0
    return round(number, 6)


def _temporary_clock_worst_slack_after_ns(
    temporary_target_ns: Any,
    delta_worst_slack_ns: Any,
) -> float | None:
    temporary_target = _number_or_none(temporary_target_ns)
    delta_worst_slack = _number_or_none(delta_worst_slack_ns)
    if temporary_target is None or delta_worst_slack is None:
        return None
    return _rounded_delta_worst_slack_ns(temporary_target + delta_worst_slack)


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _string_or_none(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    return value.strip()


def _compact_text(value: str, *, max_length: int) -> str:
    compact = " ".join(value.split())
    if len(compact) <= max_length:
        return compact
    return compact[: max_length - 3].rstrip() + "..."


_FORBIDDEN_PROMPT_HISTORY_FIELDS = {
    "candidate_id",
    "path_count",
    "target_source",
    "temporary_setup_wns_target_source",
    "timeout_sec",
}

_ACCEPTED_NEUTRAL_RESULT_NOTE = (
    "Fmax was effectively unchanged. The action may have made no useful design "
    "change, or it may have improved non-worst paths without changing the "
    "absolute worst contest-clock path."
)

_DELTA_FMAX_ZERO_EPSILON_MHZ = 1e-6
_DELTA_WORST_SLACK_ZERO_EPSILON_NS = 1e-6
