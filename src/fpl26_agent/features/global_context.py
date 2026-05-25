from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from fpl26_agent.features.contracts import GLOBAL_CONTEXT_SCHEMA_VERSION
from fpl26_agent.features.vivado_timing import (
    VIVADO_CRITICAL_PATH_SOURCE,
    VivadoCriticalPathExport,
)
from fpl26_agent.sessions.vivado_session import VivadoSession, tcl_word


GLOBAL_CONTEXT_TIMING_RECORD_PREFIX = "FPL26_FEATURE_GLOBAL_TIMING"
GLOBAL_CONTEXT_UTILIZATION_RECORD_PREFIX = "FPL26_FEATURE_GLOBAL_UTILIZATION"
GLOBAL_CONTEXT_ERROR_RECORD_PREFIX = "FPL26_FEATURE_GLOBAL_ERROR"

BASELINE_TIMING_SOURCE = "Vivado report_timing_summary"
CRITICAL_SAMPLE_SOURCE = "Vivado top setup paths"
PHYSICAL_PRESSURE_SOURCE = "Vivado report_utilization; RapidWright placement unavailable in Prompt 6"
VIVADO_UTILIZATION_SOURCE = "Vivado report_utilization"


class GlobalContextError(RuntimeError):
    """Raised when minimal global-context evidence is absent or malformed."""


def build_global_context(
    vivado_session: VivadoSession,
    *,
    target_clock: str,
    checkpoint_id: str,
    vivado_path_export: VivadoCriticalPathExport | Mapping[str, Any],
    previous_attempts: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """Build the once-per-run LLM global context from live Vivado evidence."""

    target_clock = _non_empty_string(target_clock, "target_clock")
    checkpoint_id = _non_empty_string(checkpoint_id, "checkpoint_id")
    export_target_clock = _export_target_clock(vivado_path_export)
    if export_target_clock != target_clock:
        raise GlobalContextError(
            "Vivado critical path export target_clock mismatch: "
            f"{export_target_clock!r} != {target_clock!r}"
        )

    context = {
        "schema_version": GLOBAL_CONTEXT_SCHEMA_VERSION,
        "analysis_scope": build_analysis_scope(
            target_clock=target_clock,
            checkpoint_id=checkpoint_id,
        ),
        "baseline_timing": collect_baseline_timing(vivado_session, target_clock),
        "critical_sample_distribution": build_critical_sample_distribution(
            vivado_path_export,
        ),
        "physical_pressure": collect_physical_pressure(vivado_session),
        "vivado_congestion_summary": {
            "source": "report_design_analysis -congestion",
            "collected": False,
            "reason": "not_run",
        },
        "rapidwright_routing_pressure_summary": {
            "source": "routed_dcp",
            "computed": False,
            "reason": "rapidwright_route_pressure_not_implemented_yet",
            "definition": "Post-route routed-resource usage proxy; not Vivado congestion.",
        },
        "global_fanout_context": {
            "source": "RapidWright netlist/connectivity",
            "computed": False,
            "reason": "rapidwright_fanout_context_not_implemented_yet",
        },
        "optimization_blockers": collect_optimization_blockers(),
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


def collect_baseline_timing(
    vivado_session: VivadoSession,
    target_clock: str,
) -> dict[str, Any]:
    target_clock = _non_empty_string(target_clock, "target_clock")
    tcl_path = Path(vivado_session.project_root) / "tcl" / "feature_extraction.tcl"
    script = "\n".join(
        [
            f"source {tcl_word(tcl_path)}",
            f"fpl26_collect_global_context_timing {tcl_word(target_clock)}",
        ]
    )
    output = vivado_session.run_tcl(
        script,
        operation="collect_global_context_timing",
    ).stdout
    fields = _single_record(output, GLOBAL_CONTEXT_TIMING_RECORD_PREFIX)
    _validate_record_common(fields, expected_source=BASELINE_TIMING_SOURCE)
    record_target_clock = _require_field(fields, "target_clock")
    if record_target_clock != target_clock:
        raise GlobalContextError(
            f"Global timing target_clock mismatch: {record_target_clock!r} != {target_clock!r}"
        )
    clock_period_ns = _require_float(fields, "clock_period_ns")
    if clock_period_ns <= 0.0:
        raise GlobalContextError("clock_period_ns must be positive")
    return {
        "source": BASELINE_TIMING_SOURCE,
        "setup": {
            "wns_ns": _rounded(_require_float(fields, "setup_wns_ns")),
            "tns_ns": _rounded(_require_float(fields, "setup_tns_ns")),
            "num_failing_endpoints": _require_int(
                fields,
                "setup_num_failing_endpoints",
            ),
        },
        "hold": {
            "whs_ns": _rounded(_require_float(fields, "hold_whs_ns")),
            "ths_ns": _rounded(_require_float(fields, "hold_ths_ns")),
            "num_failing_endpoints": _require_int(
                fields,
                "hold_num_failing_endpoints",
            ),
        },
        "clock_period_ns": _rounded(clock_period_ns),
    }


def build_critical_sample_distribution(
    vivado_path_export: VivadoCriticalPathExport | Mapping[str, Any],
) -> dict[str, Any]:
    target_clock = _export_target_clock(vivado_path_export)
    max_paths_requested = _export_max_paths_requested(vivado_path_export)
    paths = _export_paths(vivado_path_export)
    if not paths:
        raise GlobalContextError("Vivado critical path export is empty")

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


def collect_physical_pressure(vivado_session: VivadoSession) -> dict[str, Any]:
    tcl_path = Path(vivado_session.project_root) / "tcl" / "feature_extraction.tcl"
    script = "\n".join(
        [
            f"source {tcl_word(tcl_path)}",
            "fpl26_collect_global_context_utilization",
        ]
    )
    output = vivado_session.run_tcl(
        script,
        operation="collect_global_context_utilization",
    ).stdout
    fields = _single_record(output, GLOBAL_CONTEXT_UTILIZATION_RECORD_PREFIX)
    _validate_record_common(fields, expected_source=VIVADO_UTILIZATION_SOURCE)
    utilization = {
        "source": VIVADO_UTILIZATION_SOURCE,
        "lut_percent": _optional_utilization_percent(fields, "lut_percent"),
        "ff_percent": _optional_utilization_percent(fields, "ff_percent"),
        "bram_percent": _optional_utilization_percent(fields, "bram_percent"),
        "dsp_percent": _optional_utilization_percent(fields, "dsp_percent"),
        "uram_percent": _optional_utilization_percent(fields, "uram_percent"),
    }
    return {
        "source": PHYSICAL_PRESSURE_SOURCE,
        "utilization": utilization,
        "placement": {
            "target_clock_logic_bbox_tiles": {
                "available": False,
                "reason": "rapidwright_target_clock_geometry_not_implemented_yet",
            },
            "num_loc_fixed_cells_in_target_clock": {
                "available": False,
                "reason": "target_clock_membership_not_available_until_mapping",
            },
            "num_bel_fixed_cells_in_target_clock": {
                "available": False,
                "reason": "target_clock_membership_not_available_until_mapping",
            },
        },
    }


def collect_optimization_blockers() -> dict[str, Any]:
    target_clock_reason = "target_clock_membership_not_available_until_mapping"
    return {
        "source": "Vivado properties + RapidWright DCP metadata where available",
        "scope": "target_clock",
        "computed": False,
        "reason": target_clock_reason,
        "unavailable_counts": [
            {
                "field": "dont_touch_objects_in_target_clock",
                "property": "DONT_TOUCH",
                "reason": target_clock_reason,
            },
            {
                "field": "mark_debug_objects_in_target_clock",
                "property": "MARK_DEBUG",
                "reason": target_clock_reason,
            },
            {
                "field": "lock_pins_luts_in_target_clock",
                "property": "LOCK_PINS",
                "reason": target_clock_reason,
            },
            {
                "field": "loc_fixed_cells_in_target_clock",
                "property": "IS_LOC_FIXED",
                "reason": target_clock_reason,
            },
            {
                "field": "bel_fixed_cells_in_target_clock",
                "property": "IS_BEL_FIXED",
                "reason": target_clock_reason,
            },
            {
                "field": "num_pblocks_touching_target_clock_logic",
                "property": "pblock membership",
                "reason": target_clock_reason,
            },
        ],
    }


def _single_record(output: str, prefix: str) -> dict[str, str]:
    records: list[dict[str, str]] = []
    for line in output.splitlines():
        if line.startswith(GLOBAL_CONTEXT_ERROR_RECORD_PREFIX + " "):
            fields = _parse_status_line(line, GLOBAL_CONTEXT_ERROR_RECORD_PREFIX)
            step = fields.get("step", "unknown")
            reason = fields.get("reason", "global_context_failed")
            message = fields.get("message", "")
            raise GlobalContextError(
                f"Vivado global-context collection failed at {step}: {reason}: {message}"
            )
        if line.startswith(prefix + " "):
            records.append(_parse_status_line(line, prefix))
    if not records:
        raise GlobalContextError(f"Missing {prefix} record in Vivado output")
    if len(records) > 1:
        raise GlobalContextError(f"Duplicate {prefix} records in Vivado output")
    return records[0]


def _validate_record_common(fields: Mapping[str, str], *, expected_source: str) -> None:
    schema_version = _require_int(fields, "schema_version")
    if schema_version != 1:
        raise GlobalContextError(
            f"Unexpected global-context Tcl schema_version: {schema_version}"
        )
    status = _require_field(fields, "status")
    if status != "ok":
        raise GlobalContextError(f"Vivado global-context status was not ok: {status}")
    source = _require_field(fields, "source")
    if source != expected_source:
        raise GlobalContextError(
            f"Unexpected global-context source: {source!r} != {expected_source!r}"
        )


def _optional_utilization_percent(
    fields: Mapping[str, str],
    field: str,
) -> float | dict[str, str]:
    value = fields.get(field, "")
    if value == "":
        return {
            "available": False,
            "reason": "report_utilization_row_missing",
        }
    result = _finite_float(value, field)
    if result < 0.0:
        raise GlobalContextError(f"{field} must not be negative")
    return _rounded(result)


def _previous_attempts_payload(
    previous_attempts: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    if isinstance(previous_attempts, (str, bytes, bytearray)):
        raise GlobalContextError("previous_attempts must be a sequence of objects")
    result: list[dict[str, Any]] = []
    for index, attempt in enumerate(previous_attempts):
        if not isinstance(attempt, Mapping):
            raise GlobalContextError(f"previous_attempts[{index}] must be an object")
        result.append(dict(attempt))
    return result


def _export_target_clock(
    vivado_path_export: VivadoCriticalPathExport | Mapping[str, Any],
) -> str:
    if isinstance(vivado_path_export, VivadoCriticalPathExport):
        return _non_empty_string(vivado_path_export.target_clock, "target_clock")
    if not isinstance(vivado_path_export, Mapping):
        raise GlobalContextError("vivado_path_export must be an object")
    source = vivado_path_export.get("source")
    if source != VIVADO_CRITICAL_PATH_SOURCE:
        raise GlobalContextError(
            f"vivado_path_export source must be {VIVADO_CRITICAL_PATH_SOURCE!r}"
        )
    return _non_empty_string(vivado_path_export.get("target_clock"), "target_clock")


def _export_max_paths_requested(
    vivado_path_export: VivadoCriticalPathExport | Mapping[str, Any],
) -> int:
    if isinstance(vivado_path_export, VivadoCriticalPathExport):
        return vivado_path_export.max_paths_requested
    query = vivado_path_export.get("query")
    if not isinstance(query, Mapping):
        raise GlobalContextError("vivado_path_export.query must be an object")
    max_paths_requested = _require_int(query, "max_paths_requested")
    if max_paths_requested < 1:
        raise GlobalContextError("query.max_paths_requested must be positive")
    return max_paths_requested


def _export_paths(
    vivado_path_export: VivadoCriticalPathExport | Mapping[str, Any],
) -> tuple[Any, ...]:
    if isinstance(vivado_path_export, VivadoCriticalPathExport):
        return tuple(vivado_path_export.paths)
    paths = vivado_path_export.get("paths")
    if not isinstance(paths, Sequence) or isinstance(
        paths,
        (str, bytes, bytearray),
    ):
        raise GlobalContextError("vivado_path_export.paths must be a list")
    return tuple(paths)


def _path_values(paths: Sequence[Any], field: str) -> list[float]:
    values = [_path_finite_float(path, field) for path in paths]
    if not values:
        raise GlobalContextError(f"No values available for {field}")
    return values


def _path_optional_values(paths: Sequence[Any], field: str) -> list[float]:
    values: list[float] = []
    for path in paths:
        value = _path_field(path, field)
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


def _parse_status_line(line: str, prefix: str) -> dict[str, str]:
    parts = line.strip().split()
    if not parts or parts[0] != prefix:
        raise GlobalContextError(f"Expected prefix {prefix!r}: {line!r}")
    fields: dict[str, str] = {}
    for part in parts[1:]:
        key, separator, value = part.partition("=")
        if not separator:
            raise GlobalContextError(f"Malformed status field {part!r}")
        if not key:
            raise GlobalContextError(f"Malformed empty status key in {part!r}")
        fields[key] = _decode_status_value(value)
    return fields


def _decode_status_value(value: str) -> str:
    result: list[str] = []
    index = 0
    while index < len(value):
        if (
            value[index] == "%"
            and index + 2 < len(value)
            and all(ch in "0123456789ABCDEFabcdef" for ch in value[index + 1 : index + 3])
        ):
            result.append(chr(int(value[index + 1 : index + 3], 16)))
            index += 3
            continue
        result.append(value[index])
        index += 1
    return "".join(result)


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
