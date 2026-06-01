from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from typing import Any

from fpl26_agent.features.contracts import GLOBAL_CONTEXT_SCHEMA_VERSION
from fpl26_agent.features.vivado_timing import (
    TIMING_TRUTH_SOURCE,
    VivadoTimingTruthSnapshot,
)


BASELINE_TIMING_SOURCE = "Vivado report_timing_summary"
CRITICAL_SAMPLE_SOURCE = "Vivado top setup paths"
CANDIDATE_GROUP_ID_RE = re.compile(
    r"^(?:pg_[0-9a-f]{10}(?:[0-9a-f]{2})?|PG_AUTO_[0-9]+)$"
)


class GlobalContextError(RuntimeError):
    """Raised when minimal global-context evidence is absent or malformed."""


def build_global_context(
    *,
    target_clock: str,
    checkpoint_id: str,
    timing_truth_snapshot: VivadoTimingTruthSnapshot | Mapping[str, Any],
    previous_attempts: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """Build the once-per-run LLM global context from timing-truth evidence."""

    target_clock = _non_empty_string(target_clock, "target_clock")
    checkpoint_id = _non_empty_string(checkpoint_id, "checkpoint_id")
    export_target_clock = _export_target_clock(timing_truth_snapshot)
    if export_target_clock != target_clock:
        raise GlobalContextError(
            "Timing-truth snapshot target_clock mismatch: "
            f"{export_target_clock!r} != {target_clock!r}"
        )

    context = {
        "schema_version": GLOBAL_CONTEXT_SCHEMA_VERSION,
        "analysis_scope": build_analysis_scope(
            target_clock=target_clock,
            checkpoint_id=checkpoint_id,
        ),
        "baseline_timing": baseline_timing_from_snapshot(timing_truth_snapshot),
        "critical_sample_distribution": build_critical_sample_distribution(
            timing_truth_snapshot,
        ),
        "global_fanout_context": {
            "source": "RapidWright netlist/connectivity",
            "computed": False,
            "reason": "awaiting_rapidwright_candidate_group_enrichment",
        },
        "previous_attempts": _previous_attempts_payload(previous_attempts),
    }
    _validate_finite_json(context)
    return context


def build_analysis_scope(*, target_clock: str, checkpoint_id: str) -> dict[str, Any]:
    return {
        "implementation_state": "fully_placed_and_routed",
        "target_clock": _non_empty_string(target_clock, "target_clock"),
        "single_clock_domain_only": True,
        "checkpoint_id": _non_empty_string(checkpoint_id, "checkpoint_id"),
    }


def baseline_timing_from_snapshot(
    timing_truth_snapshot: VivadoTimingTruthSnapshot | Mapping[str, Any],
) -> dict[str, Any]:
    summary = _snapshot_summary(timing_truth_snapshot)
    if summary is None:
        raise GlobalContextError("timing_truth_snapshot.timing_summary missing")
    if isinstance(summary, Mapping):
        setup = summary.get("setup")
        hold = summary.get("hold")
        if not isinstance(setup, Mapping) or not isinstance(hold, Mapping):
            raise GlobalContextError("timing_truth_snapshot.timing_summary malformed")
        clock_period_ns = _require_float(summary, "clock_period_ns")
        setup_wns_ns = _require_float(setup, "wns_ns")
        setup_tns_ns = _require_float(setup, "tns_ns")
        setup_num_failing_endpoints = _require_int(setup, "num_failing_endpoints")
        hold_whs_ns = _require_float(hold, "whs_ns")
        hold_ths_ns = _require_float(hold, "ths_ns")
        hold_num_failing_endpoints = _require_int(hold, "num_failing_endpoints")
    else:
        clock_period_ns = _finite_float(summary.clock_period_ns, "clock_period_ns")
        setup_wns_ns = _finite_float(summary.setup_wns_ns, "setup_wns_ns")
        setup_tns_ns = _finite_float(summary.setup_tns_ns, "setup_tns_ns")
        setup_num_failing_endpoints = _non_negative_int(
            summary.setup_num_failing_endpoints,
            "setup_num_failing_endpoints",
        )
        hold_whs_ns = _finite_float(summary.hold_whs_ns, "hold_whs_ns")
        hold_ths_ns = _finite_float(summary.hold_ths_ns, "hold_ths_ns")
        hold_num_failing_endpoints = _non_negative_int(
            summary.hold_num_failing_endpoints,
            "hold_num_failing_endpoints",
        )
    if clock_period_ns <= 0.0:
        raise GlobalContextError("clock_period_ns must be positive")
    return {
        "source": BASELINE_TIMING_SOURCE,
        "setup": {
            "wns_ns": _rounded(setup_wns_ns),
            "tns_ns": _rounded(setup_tns_ns),
            "num_failing_endpoints": setup_num_failing_endpoints,
        },
        "hold": {
            "whs_ns": _rounded(hold_whs_ns),
            "ths_ns": _rounded(hold_ths_ns),
            "num_failing_endpoints": hold_num_failing_endpoints,
        },
        "clock_period_ns": _rounded(clock_period_ns),
    }


def build_critical_sample_distribution(
    timing_truth_snapshot: VivadoTimingTruthSnapshot | Mapping[str, Any],
) -> dict[str, Any]:
    target_clock = _export_target_clock(timing_truth_snapshot)
    max_paths_requested = _export_max_paths_requested(timing_truth_snapshot)
    nworst_requested = _export_query_positive_int(
        timing_truth_snapshot,
        "nworst_requested",
    )
    paths = _export_paths(timing_truth_snapshot)
    if not paths:
        return {
            "source": CRITICAL_SAMPLE_SOURCE,
            "status": "no_failing_seed_paths",
            "sample_definition": (
                f"top {max_paths_requested} failing setup seed paths in {target_clock}"
            ),
            "sample_path_count": 0,
            "timing_truth_source": {
                "source": TIMING_TRUTH_SOURCE,
                "query_mode": _export_query_string(timing_truth_snapshot, "query_mode"),
                "max_paths_requested": max_paths_requested,
                "nworst_requested": nworst_requested,
                "queried_path_count": 0,
                "timing_path_max_ordered_pins": _export_query_positive_int(
                    timing_truth_snapshot,
                    "timing_path_max_ordered_pins",
                ),
            },
            "runtime_critical_path_compatibility": {
                "source": "derived_from_timing_truth_snapshot",
                "legacy_contest_critical_path_query_required": False,
                "legacy_contest_critical_path_query_default_enabled": False,
            },
            "setup_slack_ns": {
                "available": False,
                "reason": "no_failing_seed_paths",
            },
            "logic_levels": {
                "available": False,
                "reason": "no_failing_seed_paths",
            },
            "net_delay_percent": {
                "available": False,
                "reason": "no_failing_seed_paths",
            },
            "logic_delay_percent": {
                "available": False,
                "reason": "no_failing_seed_paths",
            },
            "clock_skew_ns": {
                "available": False,
                "reason": "no_failing_seed_paths",
            },
        }

    setup_slacks = _path_values(paths, "slack_ns")
    logic_levels = _path_values(paths, "logic_levels")
    net_delay_percent = _path_values(paths, "net_delay_percent")
    logic_delay_percent = _path_values(paths, "logic_delay_percent")
    clock_skews = _path_optional_values(paths, "setup_clock_skew_ns")

    distribution: dict[str, Any] = {
        "source": CRITICAL_SAMPLE_SOURCE,
        "sample_definition": (
            f"top {max_paths_requested} setup paths in {target_clock}"
        ),
        "sample_path_count": len(paths),
        "timing_truth_source": {
            "source": TIMING_TRUTH_SOURCE,
            "query_mode": _export_query_string(timing_truth_snapshot, "query_mode"),
            "max_paths_requested": max_paths_requested,
            "nworst_requested": nworst_requested,
            "queried_path_count": len(paths),
            "timing_path_max_ordered_pins": _export_query_positive_int(
                timing_truth_snapshot,
                "timing_path_max_ordered_pins",
            ),
        },
        "runtime_critical_path_compatibility": {
            "source": "derived_from_timing_truth_snapshot",
            "legacy_contest_critical_path_query_required": False,
            "legacy_contest_critical_path_query_default_enabled": False,
        },
        "setup_slack_ns": {
            "min": _rounded(min(setup_slacks)),
            "p10": _rounded(_percentile(setup_slacks, 10.0)),
            "median": _rounded(_percentile(setup_slacks, 50.0)),
            "p90": _rounded(_percentile(setup_slacks, 90.0)),
        },
        "logic_levels": {
            "min": int(min(logic_levels)),
            "median": _rounded(_percentile(logic_levels, 50.0)),
            "max": int(max(logic_levels)),
        },
        "net_delay_percent": {
            "median": _rounded(_percentile(net_delay_percent, 50.0)),
            "p90": _rounded(_percentile(net_delay_percent, 90.0)),
        },
        "logic_delay_percent": {
            "median": _rounded(_percentile(logic_delay_percent, 50.0)),
            "p90": _rounded(_percentile(logic_delay_percent, 90.0)),
        },
    }
    if clock_skews:
        distribution["clock_skew_ns"] = {
            "min": _rounded(min(clock_skews)),
            "median": _rounded(_percentile(clock_skews, 50.0)),
            "max": _rounded(max(clock_skews)),
            "sample_path_count": len(clock_skews),
            "missing_path_count": len(paths) - len(clock_skews),
        }
    else:
        distribution["clock_skew_ns"] = {
            "available": False,
            "reason": "setup_clock_skew_ns_not_available_in_vivado_export",
        }
    return distribution


def _previous_attempts_payload(
    previous_attempts: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    if isinstance(previous_attempts, (str, bytes, bytearray)):
        raise GlobalContextError("previous_attempts must be a sequence of objects")
    result: list[dict[str, Any]] = []
    for index, attempt in enumerate(previous_attempts):
        if not isinstance(attempt, Mapping):
            raise GlobalContextError(f"previous_attempts[{index}] must be an object")
        result.append(_previous_attempt_payload(attempt, index))
    return result


def _previous_attempt_payload(
    attempt: Mapping[str, Any],
    index: int,
) -> dict[str, Any]:
    target_ids = _previous_attempt_group_ids(
        attempt.get("target_candidate_group_ids"),
        f"previous_attempts[{index}].target_candidate_group_ids",
    )
    per_group = _previous_attempt_per_group_results(
        attempt.get("per_group_result"),
        target_ids=target_ids,
        field=f"previous_attempts[{index}].per_group_result",
    )
    payload: dict[str, Any] = {
        "schema_version": str(
            attempt.get("schema_version") or "previous_attempt_record_v1"
        ),
        "iteration": _previous_attempt_non_negative_int(
            attempt.get("iteration"),
            f"previous_attempts[{index}].iteration",
        ),
        "target_candidate_group_ids": target_ids,
        "action": _previous_attempt_string(
            attempt.get("action"),
            f"previous_attempts[{index}].action",
        ),
        "accepted": _previous_attempt_bool(
            attempt.get("accepted"),
            f"previous_attempts[{index}].accepted",
        ),
        "global_wns_before_ns": _previous_attempt_number(
            attempt.get("global_wns_before_ns"),
            f"previous_attempts[{index}].global_wns_before_ns",
        ),
        "global_wns_after_ns": _previous_attempt_number(
            attempt.get("global_wns_after_ns"),
            f"previous_attempts[{index}].global_wns_after_ns",
        ),
        "global_tns_before_ns": _previous_attempt_number(
            attempt.get("global_tns_before_ns"),
            f"previous_attempts[{index}].global_tns_before_ns",
        ),
        "global_tns_after_ns": _previous_attempt_number(
            attempt.get("global_tns_after_ns"),
            f"previous_attempts[{index}].global_tns_after_ns",
        ),
        "per_group_result": per_group,
    }
    if payload["schema_version"] != "previous_attempt_record_v1":
        raise GlobalContextError(
            f"previous_attempts[{index}].schema_version must be "
            "previous_attempt_record_v1"
        )
    return payload


def _previous_attempt_group_ids(value: Any, field: str) -> list[str]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise GlobalContextError(f"{field} must be a list")
    result: list[str] = []
    for item_index, item in enumerate(value):
        group_id = _previous_attempt_string(item, f"{field}[{item_index}]")
        if CANDIDATE_GROUP_ID_RE.fullmatch(group_id) is None:
            raise GlobalContextError(f"{field}[{item_index}] is not a candidate group id")
        if group_id in result:
            raise GlobalContextError(f"{field} contains duplicate group id {group_id}")
        result.append(group_id)
    if not result:
        raise GlobalContextError(f"{field} must not be empty")
    return result


def _previous_attempt_per_group_results(
    value: Any,
    *,
    target_ids: Sequence[str],
    field: str,
) -> list[dict[str, Any]]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise GlobalContextError(f"{field} must be a list")
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    target_set = set(target_ids)
    for item_index, item in enumerate(value):
        if not isinstance(item, Mapping):
            raise GlobalContextError(f"{field}[{item_index}] must be an object")
        group_id = _previous_attempt_string(
            item.get("candidate_group_id"),
            f"{field}[{item_index}].candidate_group_id",
        )
        if group_id not in target_set:
            raise GlobalContextError(
                f"{field}[{item_index}].candidate_group_id is not targeted"
            )
        if group_id in seen:
            raise GlobalContextError(f"{field} contains duplicate group id {group_id}")
        seen.add(group_id)
        result.append(
            {
                "candidate_group_id": group_id,
                "worst_slack_before_ns": _previous_attempt_number(
                    item.get("worst_slack_before_ns"),
                    f"{field}[{item_index}].worst_slack_before_ns",
                ),
                "worst_slack_after_ns": _previous_attempt_number(
                    item.get("worst_slack_after_ns"),
                    f"{field}[{item_index}].worst_slack_after_ns",
                ),
            }
        )
    if seen != target_set:
        raise GlobalContextError(f"{field} must cover every targeted group")
    return result


def _previous_attempt_string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise GlobalContextError(f"{field} must be a non-empty string")
    return value.strip()


def _previous_attempt_bool(value: Any, field: str) -> bool:
    if not isinstance(value, bool):
        raise GlobalContextError(f"{field} must be a boolean")
    return value


def _previous_attempt_non_negative_int(value: Any, field: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise GlobalContextError(f"{field} must be a non-negative integer")
    return value


def _previous_attempt_number(value: Any, field: str) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise GlobalContextError(f"{field} must be finite")
    result = float(value)
    if not math.isfinite(result):
        raise GlobalContextError(f"{field} must be finite")
    return _rounded(result)


def _export_target_clock(
    timing_truth_snapshot: VivadoTimingTruthSnapshot | Mapping[str, Any],
) -> str:
    if isinstance(timing_truth_snapshot, VivadoTimingTruthSnapshot):
        return _non_empty_string(timing_truth_snapshot.target_clock, "target_clock")
    if not isinstance(timing_truth_snapshot, Mapping):
        raise GlobalContextError("timing_truth_snapshot must be an object")
    source = timing_truth_snapshot.get("source")
    if source != TIMING_TRUTH_SOURCE:
        raise GlobalContextError(
            f"timing_truth_snapshot source must be {TIMING_TRUTH_SOURCE!r}"
        )
    return _non_empty_string(timing_truth_snapshot.get("target_clock"), "target_clock")


def _export_max_paths_requested(
    timing_truth_snapshot: VivadoTimingTruthSnapshot | Mapping[str, Any],
) -> int:
    return _export_query_positive_int(timing_truth_snapshot, "max_paths_requested")


def _export_query_positive_int(
    timing_truth_snapshot: VivadoTimingTruthSnapshot | Mapping[str, Any],
    field: str,
) -> int:
    if isinstance(timing_truth_snapshot, VivadoTimingTruthSnapshot):
        value = getattr(timing_truth_snapshot, field)
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            raise GlobalContextError(f"query.{field} must be positive")
        return value
    query = timing_truth_snapshot.get("query")
    if not isinstance(query, Mapping):
        raise GlobalContextError("timing_truth_snapshot.query must be an object")
    result = _require_int(query, field)
    if result < 1:
        raise GlobalContextError(f"query.{field} must be positive")
    return result


def _export_query_string(
    timing_truth_snapshot: VivadoTimingTruthSnapshot | Mapping[str, Any],
    field: str,
) -> str:
    if isinstance(timing_truth_snapshot, VivadoTimingTruthSnapshot):
        return _non_empty_string(getattr(timing_truth_snapshot, field), f"query.{field}")
    query = timing_truth_snapshot.get("query")
    if not isinstance(query, Mapping):
        raise GlobalContextError("timing_truth_snapshot.query must be an object")
    query_key = "mode" if field == "query_mode" else field
    return _non_empty_string(query.get(query_key), f"query.{query_key}")


def _export_paths(
    timing_truth_snapshot: VivadoTimingTruthSnapshot | Mapping[str, Any],
) -> tuple[Any, ...]:
    if isinstance(timing_truth_snapshot, VivadoTimingTruthSnapshot):
        return tuple(timing_truth_snapshot.paths)
    paths = timing_truth_snapshot.get("paths")
    if not isinstance(paths, Sequence) or isinstance(
        paths,
        (str, bytes, bytearray),
    ):
        raise GlobalContextError("timing_truth_snapshot.paths must be a list")
    return tuple(paths)


def _snapshot_summary(
    timing_truth_snapshot: VivadoTimingTruthSnapshot | Mapping[str, Any],
) -> Any:
    if isinstance(timing_truth_snapshot, VivadoTimingTruthSnapshot):
        return timing_truth_snapshot.timing_summary
    if not isinstance(timing_truth_snapshot, Mapping):
        raise GlobalContextError("timing_truth_snapshot must be an object")
    return timing_truth_snapshot.get("timing_summary")


def _path_values(paths: Sequence[Any], field: str) -> list[float]:
    values = [_path_finite_float(path, field) for path in paths]
    if not values:
        raise GlobalContextError(f"No values available for {field}")
    return values


def _path_optional_values(paths: Sequence[Any], field: str) -> list[float]:
    values: list[float] = []
    for path in paths:
        value = _path_optional_field(path, field)
        if value is None:
            continue
        values.append(_finite_float(value, field))
    return values


def _path_finite_float(path: Any, field: str) -> float:
    return _finite_float(_path_field(path, field), field)


def _path_field(path: Any, field: str) -> Any:
    if isinstance(path, Mapping):
        if field not in path:
            raise GlobalContextError(f"Vivado path record missing {field}")
        return path[field]
    if not hasattr(path, field):
        raise GlobalContextError(f"Vivado path record missing {field}")
    return getattr(path, field)


def _path_optional_field(path: Any, field: str) -> Any:
    if isinstance(path, Mapping):
        return path.get(field)
    return getattr(path, field, None)


def _percentile(values: Sequence[float], percentile: float) -> float:
    if not values:
        raise GlobalContextError("Cannot compute percentile of an empty sequence")
    if percentile < 0.0 or percentile > 100.0:
        raise GlobalContextError("percentile must be in [0, 100]")
    ordered = sorted(_finite_float(value, "percentile_value") for value in values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (len(ordered) - 1) * percentile / 100.0
    lower_index = math.floor(rank)
    upper_index = math.ceil(rank)
    if lower_index == upper_index:
        return ordered[lower_index]
    lower = ordered[lower_index]
    upper = ordered[upper_index]
    return lower + (upper - lower) * (rank - lower_index)


def _require_field(fields: Mapping[str, Any], field: str) -> str:
    value = fields.get(field)
    if not isinstance(value, str) or not value.strip():
        raise GlobalContextError(f"Missing required field: {field}")
    return value.strip()


def _require_int(fields: Mapping[str, Any], field: str) -> int:
    value = fields.get(field)
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if not isinstance(value, str) or not value.strip():
        raise GlobalContextError(f"Missing required field: {field}")
    try:
        result = int(value)
    except ValueError as exc:
        raise GlobalContextError(f"{field} must be an integer") from exc
    return result


def _require_float(fields: Mapping[str, Any], field: str) -> float:
    if field not in fields:
        raise GlobalContextError(f"Missing required field: {field}")
    return _finite_float(fields[field], field)


def _finite_float(value: Any, field: str) -> float:
    if isinstance(value, bool) or value is None:
        raise GlobalContextError(f"{field} must be a finite number")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise GlobalContextError(f"{field} must be a finite number") from exc
    if not math.isfinite(result):
        raise GlobalContextError(f"{field} must be finite")
    return result


def _non_negative_int(value: Any, field: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise GlobalContextError(f"{field} must be a non-negative integer")
    return int(value)


def _non_empty_string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise GlobalContextError(f"{field} must be a non-empty string")
    return value.strip()


def _rounded(value: float) -> float:
    return round(_finite_float(value, "value"), 6)


def _validate_finite_json(value: Any, *, path: str = "$") -> None:
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return
    if isinstance(value, int):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise GlobalContextError(f"Non-finite JSON number at {path}")
        return
    if isinstance(value, Mapping):
        for key, item in value.items():
            if not isinstance(key, str):
                raise GlobalContextError(f"Non-string JSON key at {path}")
            _validate_finite_json(item, path=f"{path}.{key}")
        return
    if isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        for index, item in enumerate(value):
            _validate_finite_json(item, path=f"{path}[{index}]")
        return
    raise GlobalContextError(f"Unsupported JSON value at {path}: {type(value).__name__}")
