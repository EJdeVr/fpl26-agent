from __future__ import annotations

import math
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
) -> dict[str, Any]:
    if not isinstance(candidate, Mapping):
        raise ValueError("candidate must be a mapping")
    if provenance is not None and not isinstance(provenance, Mapping):
        raise ValueError("provenance must be a mapping when provided")

    scope_data = _scope_data(provenance)
    record: dict[str, Any] = {}
    _put(record, "iteration", _int_or_none(candidate.get("iteration")))
    _put(record, "action_id", _string_or_none(candidate.get("action_id")))
    _put(record, "params", _clean_params(candidate.get("action_params")))
    _put(
        record,
        "recipe_runtime_sec",
        _number_or_none(recipe_runtime_sec),
        include_none=True,
    )
    _put(
        record,
        "controller_loop_runtime_sec",
        _number_or_none(controller_loop_runtime_sec),
        include_none=True,
    )
    record["global_before"] = _global_metrics(
        candidate.get("contest_before"),
        _global_timing(scope_data, "before"),
    )
    record["global_after"] = _global_metrics(
        candidate.get("contest_after"),
        _global_timing(scope_data, "after"),
    )
    local_results = _local_results(scope_data)
    if local_results:
        record["local_results"] = local_results
    _put(record, "delta_fmax_mhz", _number_or_none(candidate.get("delta_fmax_mhz")))
    clean_rationale = _string_or_none(rationale)
    if clean_rationale is None:
        clean_rationale = _string_or_none(candidate.get("rationale"))
    _put(record, "rationale", clean_rationale)
    temporary_target = _number_or_none(
        scope_data.get("temporary_setup_wns_target_effective_ns")
    )
    if temporary_target is not None:
        record["temporary_setup_wns_target_effective_ns"] = temporary_target
    rejection_reason = _string_or_none(candidate.get("rejection_reason"))
    if rejection_reason:
        record["rejection_reason"] = rejection_reason
        failure_detail = _tool_failure_detail(scope_data)
        if failure_detail is not None:
            record["tool_failure_detail"] = failure_detail
        failure_note = _tool_failure_note(failure_detail)
        if failure_note is not None:
            record["tool_failure_note"] = failure_note
    if candidate.get("outcome") == "ACCEPTED_NEUTRAL":
        record["neutral_result_note"] = _ACCEPTED_NEUTRAL_RESULT_NOTE
    return _json_dict_without_forbidden(record)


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
        result.append(_json_dict_without_forbidden(attempt))
    return tuple(result)


def _scope_data(provenance: Mapping[str, Any] | None) -> Mapping[str, Any]:
    if provenance is None:
        return {}
    scope_data = provenance.get("scope_data")
    return scope_data if isinstance(scope_data, Mapping) else {}


def _global_timing(scope_data: Mapping[str, Any], label: str) -> Mapping[str, Any]:
    global_timing = scope_data.get("global_timing")
    if not isinstance(global_timing, Mapping):
        return {}
    timing = global_timing.get(label)
    return timing if isinstance(timing, Mapping) else {}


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


def _local_results(scope_data: Mapping[str, Any]) -> list[dict[str, Any]]:
    local_timing = scope_data.get("local_timing")
    if not isinstance(local_timing, Sequence) or isinstance(
        local_timing,
        (str, bytes, bytearray),
    ):
        return []
    result: list[dict[str, Any]] = []
    for item in local_timing:
        if not isinstance(item, Mapping):
            continue
        group_id = _string_or_none(item.get("candidate_group_id"))
        if group_id is None:
            continue
        local_result: dict[str, Any] = {"candidate_group_id": group_id}
        _put(
            local_result,
            "worst_slack_before_ns",
            _number_or_none(item.get("worst_slack_before_ns")),
        )
        _put(
            local_result,
            "worst_slack_after_ns",
            _number_or_none(item.get("worst_slack_after_ns")),
        )
        result.append(local_result)
    return result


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
    return _compact_text(unquote(detail), max_length=900)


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
    "outcome",
    "path_count",
    "target_source",
    "temporary_setup_wns_target_source",
}

_ACCEPTED_NEUTRAL_RESULT_NOTE = (
    "Fmax was effectively unchanged. The action may have made no useful design "
    "change, or it may have improved non-worst paths without changing the "
    "absolute worst contest-clock path."
)
