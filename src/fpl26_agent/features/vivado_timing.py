from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fpl26_agent.feature_extraction_limits import validate_feature_extraction_limit
from fpl26_agent.sessions.vivado_session import VivadoSession, tcl_list_word, tcl_word


VIVADO_CRITICAL_PATH_EXPORT_SCHEMA = "vivado_critical_paths_v1"
VIVADO_CRITICAL_PATH_SOURCE = "Vivado get_timing_paths"
VIVADO_SELECTOR_VALIDATION_SCHEMA = "vivado_selector_validation_v1"
VIVADO_HOLD_QUERY_SOURCE = "Vivado hold query with same selector"
TIMING_EXPORT_RECORD_PREFIX = "FPL26_FEATURE_TIMING_EXPORT"
TIMING_PATH_RECORD_PREFIX = "FPL26_FEATURE_TIMING_PATH"
TIMING_ERROR_RECORD_PREFIX = "FPL26_FEATURE_TIMING_ERROR"
SELECTOR_VALIDATION_RECORD_PREFIX = "FPL26_FEATURE_SELECTOR_VALIDATION"
SELECTOR_SETUP_PATH_RECORD_PREFIX = "FPL26_FEATURE_SELECTOR_SETUP_PATH"
SELECTOR_HOLD_RECORD_PREFIX = "FPL26_FEATURE_SELECTOR_HOLD"
SELECTOR_ERROR_RECORD_PREFIX = "FPL26_FEATURE_SELECTOR_ERROR"
TCL_RECORD_SCHEMA_VERSION = 1
DELAY_PERCENT_TOLERANCE = 0.05


class VivadoTimingExportError(RuntimeError):
    """Raised when the Vivado critical-path export is absent or malformed."""


class SelectorValidationError(VivadoTimingExportError):
    """Raised when Vivado selector validation is absent or malformed."""


@dataclass(frozen=True)
class VivadoCriticalPathRecord:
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
    startpoint_clock: str | None
    endpoint_clock: str | None
    setup_clock_skew_ns: float | None
    clock_uncertainty_ns: float | None
    clock_pessimism_ns: float | None
    ordered_pins: tuple[str, ...]
    ordered_cells: tuple[str, ...]
    ordered_nets: tuple[str, ...]
    net_source_pins: tuple[str, ...]
    net_sink_pins: tuple[str, ...]
    first_data_source_pin: str | None
    capture_data_pin: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "path_rank": self.path_rank,
            "slack_ns": self.slack_ns,
            "requirement_ns": self.requirement_ns,
            "datapath_delay_ns": self.datapath_delay_ns,
            "net_delay_ns": self.net_delay_ns,
            "logic_delay_ns": self.logic_delay_ns,
            "net_delay_percent": self.net_delay_percent,
            "logic_delay_percent": self.logic_delay_percent,
            "logic_levels": self.logic_levels,
            "original_vivado_clock_group": self.original_vivado_clock_group,
            "timing_startpoint_pin": self.timing_startpoint_pin,
            "timing_endpoint_pin": self.timing_endpoint_pin,
            "startpoint_clock": self.startpoint_clock,
            "endpoint_clock": self.endpoint_clock,
            "setup_clock_skew_ns": self.setup_clock_skew_ns,
            "clock_uncertainty_ns": self.clock_uncertainty_ns,
            "clock_pessimism_ns": self.clock_pessimism_ns,
            "ordered_pins": list(self.ordered_pins),
            "ordered_cells": list(self.ordered_cells),
            "ordered_nets": list(self.ordered_nets),
            "net_source_pins": list(self.net_source_pins),
            "net_sink_pins": list(self.net_sink_pins),
            "first_data_source_pin": self.first_data_source_pin,
            "capture_data_pin": self.capture_data_pin,
        }


@dataclass(frozen=True)
class VivadoCriticalPathExport:
    target_clock: str
    query_mode: str
    setup: bool
    max_paths_requested: int
    nworst_requested: int
    paths: tuple[VivadoCriticalPathRecord, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "vivado_path_export_schema": VIVADO_CRITICAL_PATH_EXPORT_SCHEMA,
            "source": VIVADO_CRITICAL_PATH_SOURCE,
            "target_clock": self.target_clock,
            "query": {
                "mode": self.query_mode,
                "setup": self.setup,
                "max_paths_requested": self.max_paths_requested,
                "nworst_requested": self.nworst_requested,
                "queried_path_count": len(self.paths),
            },
            "paths": [path.to_dict() for path in self.paths],
        }


@dataclass(frozen=True)
class _SelectorInput:
    candidate_group_id: str
    generated_vivado_path_group_name: str
    contains_current_absolute_worst_path: bool
    selector: dict[str, Any]


@dataclass(frozen=True)
class SelectorValidationResult:
    candidate_group_id: str
    generated_vivado_path_group_name: str
    status: str
    validation: dict[str, Any]
    timing: dict[str, Any] | None
    hold_slack_ns_for_selector: dict[str, Any]
    diagnostics: tuple[dict[str, str], ...]

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "candidate_group_id": self.candidate_group_id,
            "generated_vivado_path_group_name": self.generated_vivado_path_group_name,
            "status": self.status,
            "validation": self.validation,
            "hold_slack_ns_for_selector": self.hold_slack_ns_for_selector,
            "diagnostics": list(self.diagnostics),
        }
        if self.timing is not None:
            payload["timing"] = self.timing
        return payload


@dataclass(frozen=True)
class SelectorValidationExport:
    target_clock: str
    max_paths_requested: int
    nworst_requested: int
    results: tuple[SelectorValidationResult, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "selector_validation_schema": VIVADO_SELECTOR_VALIDATION_SCHEMA,
            "source": VIVADO_CRITICAL_PATH_SOURCE,
            "target_clock": self.target_clock,
            "setup_query": {
                "max_paths_requested": self.max_paths_requested,
                "nworst_requested": self.nworst_requested,
            },
            "result_count": len(self.results),
            "results": [result.to_dict() for result in self.results],
        }


def export_vivado_critical_paths(
    vivado_session: VivadoSession,
    target_clock: str,
    *,
    max_paths: int = 200,
    nworst: int = 10,
) -> VivadoCriticalPathExport:
    if not isinstance(target_clock, str) or not target_clock.strip():
        raise VivadoTimingExportError("target_clock must be a non-empty string")
    max_paths = validate_feature_extraction_limit(
        max_paths,
        "max_paths",
        exception_type=VivadoTimingExportError,
    )
    nworst = validate_feature_extraction_limit(
        nworst,
        "nworst",
        exception_type=VivadoTimingExportError,
    )
    tcl_path = Path(vivado_session.project_root) / "tcl" / "feature_extraction.tcl"
    script = "\n".join(
        [
            f"source {tcl_word(tcl_path)}",
            (
                "fpl26_export_vivado_critical_paths "
                f"{tcl_word(target_clock.strip())} {max_paths} {nworst}"
            ),
        ]
    )
    output = vivado_session.run_tcl(
        script,
        operation="export_vivado_critical_paths",
    ).stdout
    return parse_vivado_critical_paths_output(output)


def validate_candidate_selectors(
    vivado_session: VivadoSession,
    candidate_path_group_snapshot: Mapping[str, Any],
    *,
    max_paths: int = 30,
    nworst: int = 30,
) -> SelectorValidationExport:
    max_paths = validate_feature_extraction_limit(
        max_paths,
        "selector_validation_max_paths",
        exception_type=SelectorValidationError,
    )
    nworst = validate_feature_extraction_limit(
        nworst,
        "selector_validation_nworst",
        exception_type=SelectorValidationError,
    )
    target_clock, selector_inputs = _selector_inputs_from_snapshot(
        candidate_path_group_snapshot
    )
    if not selector_inputs:
        return SelectorValidationExport(
            target_clock=target_clock,
            max_paths_requested=max_paths,
            nworst_requested=nworst,
            results=(),
        )
    tcl_path = Path(vivado_session.project_root) / "tcl" / "feature_extraction.tcl"
    calls = [f"source {tcl_word(tcl_path)}"]
    for selector_input in selector_inputs:
        selector = selector_input.selector
        calls.append(
            "fpl26_validate_candidate_selector "
            f"{tcl_word(target_clock)} "
            f"{tcl_word(selector_input.candidate_group_id)} "
            f"{tcl_word(str(selector['timing_startpoint_pin']))} "
            f"{tcl_word(str(selector['first_data_source_pin']))} "
            f"{tcl_list_word(tuple(str(pin) for pin in selector['through_data_pins']))} "
            f"{tcl_list_word(tuple(str(pin) for pin in selector['timing_endpoint_pins']))} "
            f"{max_paths} {nworst}"
        )
    output = vivado_session.run_tcl(
        "\n".join(calls),
        operation="validate_candidate_selectors",
    ).stdout
    return parse_selector_validation_output(
        output,
        target_clock=target_clock,
        selector_inputs=selector_inputs,
        max_paths=max_paths,
        nworst=nworst,
    )


def parse_vivado_critical_paths_output(output: str) -> VivadoCriticalPathExport:
    header_fields: dict[str, str] | None = None
    paths: list[VivadoCriticalPathRecord] = []
    for line in output.splitlines():
        if line.startswith(TIMING_ERROR_RECORD_PREFIX + " "):
            fields = _parse_status_line(line, TIMING_ERROR_RECORD_PREFIX)
            step = fields.get("step", "unknown")
            reason = fields.get("reason", "export_failed")
            message = fields.get("message", "")
            raise VivadoTimingExportError(
                f"Vivado timing export failed at {step}: {reason}: {message}"
            )
        if line.startswith(TIMING_EXPORT_RECORD_PREFIX + " "):
            if header_fields is not None:
                raise VivadoTimingExportError("Duplicate timing export header record")
            header_fields = _parse_status_line(line, TIMING_EXPORT_RECORD_PREFIX)
            continue
        if line.startswith(TIMING_PATH_RECORD_PREFIX + " "):
            fields = _parse_status_line(line, TIMING_PATH_RECORD_PREFIX)
            paths.append(_parse_path_record(fields, expected_rank=len(paths) + 1))

    if header_fields is None:
        raise VivadoTimingExportError(
            f"Missing {TIMING_EXPORT_RECORD_PREFIX} record in Vivado output"
        )
    export = _parse_export_header(header_fields, tuple(paths))
    if not export.paths:
        raise VivadoTimingExportError("Vivado timing export returned no paths")
    return export


def parse_selector_validation_output(
    output: str,
    *,
    target_clock: str,
    selector_inputs: Sequence[_SelectorInput],
    max_paths: int,
    nworst: int,
) -> SelectorValidationExport:
    headers: dict[str, dict[str, str]] = {}
    setup_paths: dict[str, list[VivadoCriticalPathRecord]] = {}
    hold_records: dict[str, dict[str, str]] = {}
    errors: dict[str, list[dict[str, str]]] = {}

    for line in output.splitlines():
        if line.startswith(SELECTOR_ERROR_RECORD_PREFIX + " "):
            fields = _parse_status_line(line, SELECTOR_ERROR_RECORD_PREFIX)
            candidate_group_id = fields.get("candidate_group_id", "")
            errors.setdefault(candidate_group_id, []).append(fields)
            continue
        if line.startswith(SELECTOR_VALIDATION_RECORD_PREFIX + " "):
            fields = _parse_status_line(line, SELECTOR_VALIDATION_RECORD_PREFIX)
            candidate_group_id = _require_field(fields, "candidate_group_id")
            if candidate_group_id in headers:
                raise SelectorValidationError(
                    f"Duplicate selector validation header for {candidate_group_id}"
                )
            headers[candidate_group_id] = fields
            continue
        if line.startswith(SELECTOR_SETUP_PATH_RECORD_PREFIX + " "):
            fields = _parse_status_line(line, SELECTOR_SETUP_PATH_RECORD_PREFIX)
            candidate_group_id = _require_field(fields, "candidate_group_id")
            path_fields = dict(fields)
            del path_fields["candidate_group_id"]
            parsed_paths = setup_paths.setdefault(candidate_group_id, [])
            parsed_paths.append(
                _parse_path_record(path_fields, expected_rank=len(parsed_paths) + 1)
            )
            continue
        if line.startswith(SELECTOR_HOLD_RECORD_PREFIX + " "):
            fields = _parse_status_line(line, SELECTOR_HOLD_RECORD_PREFIX)
            candidate_group_id = _require_field(fields, "candidate_group_id")
            if candidate_group_id in hold_records:
                raise SelectorValidationError(
                    f"Duplicate selector hold record for {candidate_group_id}"
                )
            hold_records[candidate_group_id] = fields

    results: list[SelectorValidationResult] = []
    for selector_input in selector_inputs:
        candidate_group_id = selector_input.candidate_group_id
        diagnostics = tuple(
            _selector_error_diagnostic(item)
            for item in errors.get(candidate_group_id, [])
        )
        header = headers.get(candidate_group_id)
        hold_summary = _parse_hold_summary(hold_records.get(candidate_group_id))
        if header is None:
            validation = {
                "source": VIVADO_CRITICAL_PATH_SOURCE,
                "collected": False,
                "max_paths_requested": max_paths,
                "nworst_requested": nworst,
                "queried_path_count": 0,
                "truncated_by_cap": False,
                "reason": "selector_validation_header_missing",
            }
            results.append(
                SelectorValidationResult(
                    candidate_group_id=candidate_group_id,
                    generated_vivado_path_group_name=(
                        selector_input.generated_vivado_path_group_name
                    ),
                    status="failed",
                    validation=validation,
                    timing=None,
                    hold_slack_ns_for_selector=hold_summary,
                    diagnostics=diagnostics,
                )
            )
            continue

        validation = _parse_selector_validation_header(
            header,
            expected_target_clock=target_clock,
            expected_max_paths=max_paths,
            expected_nworst=nworst,
        )
        paths = tuple(setup_paths.get(candidate_group_id, ()))
        if validation["queried_path_count"] != len(paths):
            raise SelectorValidationError(
                f"Selector validation path count mismatch for {candidate_group_id}: "
                f"header={validation['queried_path_count']} parsed={len(paths)}"
            )
        if len(paths) > max_paths:
            raise SelectorValidationError(
                f"Selector validation returned more paths than cap for {candidate_group_id}"
            )
        status = "ok"
        timing: dict[str, Any] | None = None
        if not paths:
            status = "failed"
            diagnostics = (
                *diagnostics,
                {
                    "step": "query_setup_paths",
                    "reason": "no_setup_paths_returned",
                    "message": "Vivado returned no setup paths for this selector.",
                },
            )
            validation["collected"] = False
            validation["reason"] = "no_setup_paths_returned"
        else:
            validation["collected"] = True
            if selector_input.contains_current_absolute_worst_path:
                validation["absolute_worst_path_rank_in_selector"] = 1
            timing = _selector_timing_to_dict(paths, hold_summary)
        results.append(
            SelectorValidationResult(
                candidate_group_id=candidate_group_id,
                generated_vivado_path_group_name=(
                    selector_input.generated_vivado_path_group_name
                ),
                status=status,
                validation=validation,
                timing=timing,
                hold_slack_ns_for_selector=hold_summary,
                diagnostics=diagnostics,
            )
        )

    return SelectorValidationExport(
        target_clock=target_clock,
        max_paths_requested=max_paths,
        nworst_requested=nworst,
        results=tuple(results),
    )


def _parse_export_header(
    fields: dict[str, str],
    paths: tuple[VivadoCriticalPathRecord, ...],
) -> VivadoCriticalPathExport:
    schema_version = _require_int(fields, "schema_version")
    if schema_version != TCL_RECORD_SCHEMA_VERSION:
        raise VivadoTimingExportError(
            f"Unexpected Tcl timing export schema_version: {schema_version}"
        )
    status = _require_field(fields, "status")
    if status != "ok":
        raise VivadoTimingExportError(f"Vivado timing export status was not ok: {status}")
    source = _require_field(fields, "source")
    if source != VIVADO_CRITICAL_PATH_SOURCE:
        raise VivadoTimingExportError(f"Unexpected Vivado timing export source: {source}")
    queried_path_count = _require_int(fields, "queried_path_count")
    if queried_path_count != len(paths):
        raise VivadoTimingExportError(
            "Vivado timing export path count mismatch: "
            f"header={queried_path_count} parsed={len(paths)}"
        )
    setup = _require_bool(fields, "setup")
    if not setup:
        raise VivadoTimingExportError("Vivado timing export must be setup analysis")
    return VivadoCriticalPathExport(
        target_clock=_require_field(fields, "target_clock"),
        query_mode=_require_field(fields, "mode"),
        setup=setup,
        max_paths_requested=_require_int(fields, "max_paths_requested"),
        nworst_requested=_require_int(fields, "nworst_requested"),
        paths=paths,
    )


def _selector_inputs_from_snapshot(
    snapshot: Mapping[str, Any],
) -> tuple[str, tuple[_SelectorInput, ...]]:
    target_clock = _mapping_string(snapshot, "target_clock")
    candidate_groups = snapshot.get("candidate_path_groups")
    if not isinstance(candidate_groups, Sequence) or isinstance(
        candidate_groups,
        (str, bytes, bytearray),
    ):
        raise SelectorValidationError("candidate_path_groups must be a list")
    result: list[_SelectorInput] = []
    for index, group in enumerate(candidate_groups):
        if not isinstance(group, Mapping):
            raise SelectorValidationError(
                f"candidate_path_groups[{index}] must be an object"
            )
        candidate_group_id = _mapping_string(group, "candidate_group_id")
        generated_name = _mapping_string(group, "generated_vivado_path_group_name")
        if generated_name != candidate_group_id:
            raise SelectorValidationError(
                "generated_vivado_path_group_name must equal candidate_group_id for "
                f"{candidate_group_id}"
            )
        selector = group.get("selector")
        if not isinstance(selector, Mapping):
            raise SelectorValidationError(
                f"candidate_path_groups[{index}].selector must be an object"
            )
        selector_target_clock = _mapping_string(selector, "target_clock")
        if selector_target_clock != target_clock:
            raise SelectorValidationError(
                f"selector target_clock mismatch for {candidate_group_id}: "
                f"{selector_target_clock!r} != {target_clock!r}"
            )
        through_data_pins = _mapping_string_list(selector, "through_data_pins")
        timing_endpoint_pins = _mapping_string_list(selector, "timing_endpoint_pins")
        if not timing_endpoint_pins:
            raise SelectorValidationError(
                f"Selector {candidate_group_id} must contain at least one endpoint pin"
            )
        if len(set(timing_endpoint_pins)) != len(timing_endpoint_pins):
            raise SelectorValidationError(
                f"Selector {candidate_group_id} contains duplicate endpoint pins"
            )
        selector_payload = {
            "selector_schema_version": _mapping_string(
                selector,
                "selector_schema_version",
            ),
            "target_clock": selector_target_clock,
            "group_kind": _mapping_string(selector, "group_kind"),
            "selector_policy": _mapping_string(selector, "selector_policy"),
            "timing_startpoint_pin": _mapping_string(
                selector,
                "timing_startpoint_pin",
            ),
            "first_data_source_pin": _mapping_string(
                selector,
                "first_data_source_pin",
            ),
            "through_data_pins": through_data_pins,
            "timing_endpoint_pins": timing_endpoint_pins,
        }
        result.append(
            _SelectorInput(
                candidate_group_id=candidate_group_id,
                generated_vivado_path_group_name=generated_name,
                contains_current_absolute_worst_path=bool(
                    group.get("contains_current_absolute_worst_path")
                ),
                selector=selector_payload,
            )
        )
    return target_clock, tuple(result)


def _parse_selector_validation_header(
    fields: dict[str, str],
    *,
    expected_target_clock: str,
    expected_max_paths: int,
    expected_nworst: int,
) -> dict[str, Any]:
    schema_version = _require_int(fields, "schema_version")
    if schema_version != TCL_RECORD_SCHEMA_VERSION:
        raise SelectorValidationError(
            f"Unexpected selector validation schema_version: {schema_version}"
        )
    status = _require_field(fields, "status")
    if status != "ok":
        raise SelectorValidationError(
            f"Selector validation status was not ok: {status}"
        )
    source = _require_field(fields, "source")
    if source != VIVADO_CRITICAL_PATH_SOURCE:
        raise SelectorValidationError(
            f"Unexpected selector validation source: {source}"
        )
    target_clock = _require_field(fields, "target_clock")
    if target_clock != expected_target_clock:
        raise SelectorValidationError(
            f"Selector validation target clock mismatch: "
            f"{target_clock!r} != {expected_target_clock!r}"
        )
    max_paths_requested = _require_int(fields, "max_paths_requested")
    nworst_requested = _require_int(fields, "nworst_requested")
    if max_paths_requested != expected_max_paths:
        raise SelectorValidationError(
            f"Selector max_paths mismatch: {max_paths_requested} != {expected_max_paths}"
        )
    if nworst_requested != expected_nworst:
        raise SelectorValidationError(
            f"Selector nworst mismatch: {nworst_requested} != {expected_nworst}"
        )
    queried_path_count = _require_int(fields, "queried_path_count")
    if queried_path_count < 0 or queried_path_count > expected_max_paths:
        raise SelectorValidationError(
            f"queried_path_count out of range: {queried_path_count}"
        )
    truncated_by_cap = _require_bool(fields, "truncated_by_cap")
    if truncated_by_cap != (queried_path_count == expected_max_paths):
        raise SelectorValidationError(
            "truncated_by_cap must be true exactly when "
            "queried_path_count == max_paths_requested"
        )
    setup = _require_bool(fields, "setup")
    if not setup:
        raise SelectorValidationError("Selector validation must use setup analysis")
    return {
        "source": VIVADO_CRITICAL_PATH_SOURCE,
        "max_paths_requested": max_paths_requested,
        "nworst_requested": nworst_requested,
        "queried_path_count": queried_path_count,
        "truncated_by_cap": truncated_by_cap,
    }


def _parse_hold_summary(fields: dict[str, str] | None) -> dict[str, Any]:
    if fields is None:
        return {
            "source": VIVADO_HOLD_QUERY_SOURCE,
            "collected": False,
            "reason": "hold_query_record_missing",
        }
    schema_version = _require_int(fields, "schema_version")
    if schema_version != TCL_RECORD_SCHEMA_VERSION:
        raise SelectorValidationError(
            f"Unexpected selector hold schema_version: {schema_version}"
        )
    status = _require_field(fields, "status")
    if status != "ok":
        raise SelectorValidationError(f"Selector hold status was not ok: {status}")
    source = _require_field(fields, "source")
    if source != VIVADO_HOLD_QUERY_SOURCE:
        raise SelectorValidationError(f"Unexpected hold query source: {source}")
    collected = _require_bool(fields, "collected")
    queried_path_count = _require_int(fields, "queried_path_count")
    if queried_path_count < 0:
        raise SelectorValidationError("hold queried_path_count must not be negative")
    if collected:
        min_slack_ns = _require_float(fields, "min_slack_ns")
        return {
            "source": VIVADO_HOLD_QUERY_SOURCE,
            "collected": True,
            "min": min_slack_ns,
            "queried_path_count": queried_path_count,
        }
    reason = _require_field(fields, "reason")
    return {
        "source": VIVADO_HOLD_QUERY_SOURCE,
        "collected": False,
        "reason": reason,
        "queried_path_count": queried_path_count,
    }


def _selector_timing_to_dict(
    paths: tuple[VivadoCriticalPathRecord, ...],
    hold_summary: dict[str, Any],
) -> dict[str, Any]:
    if not paths:
        raise SelectorValidationError("Cannot aggregate empty selector paths")
    result: dict[str, Any] = {
        "source": VIVADO_CRITICAL_PATH_SOURCE,
        "path_count": len(paths),
        "failing_path_count": sum(1 for path in paths if path.slack_ns < 0.0),
        "worst_slack_ns": _rounded(min(path.slack_ns for path in paths)),
        "median_slack_ns": _rounded(_median(path.slack_ns for path in paths)),
        "tns_ns": _rounded(
            sum(path.slack_ns for path in paths if path.slack_ns < 0.0)
        ),
        "requirement_ns": _rounded(_median(path.requirement_ns for path in paths)),
        "datapath_delay_ns": _median_max(path.datapath_delay_ns for path in paths),
        "net_delay_ns": _median_max(path.net_delay_ns for path in paths),
        "logic_delay_ns": _median_max(path.logic_delay_ns for path in paths),
        "net_delay_percent": _median_max(path.net_delay_percent for path in paths),
        "logic_delay_percent": _median_max(
            path.logic_delay_percent for path in paths
        ),
        "logic_levels": _median_max(float(path.logic_levels) for path in paths),
        "hold_slack_ns_for_selector": hold_summary,
    }
    setup_clock_skews = [
        path.setup_clock_skew_ns
        for path in paths
        if path.setup_clock_skew_ns is not None
    ]
    if setup_clock_skews:
        result["setup_clock_skew_ns"] = {
            "median": _rounded(_median(setup_clock_skews)),
            "max_abs": _rounded(max(abs(value) for value in setup_clock_skews)),
        }
    return result


def _median_max(values: Sequence[float] | Any) -> dict[str, float]:
    finite_values = _finite_values(values)
    return {
        "median": _rounded(_median(finite_values)),
        "max": _rounded(max(finite_values)),
    }


def _rounded(value: float) -> float:
    return round(_finite_float(value, "aggregate"), 6)


def _median(values: Any) -> float:
    finite_values = sorted(_finite_values(values))
    count = len(finite_values)
    midpoint = count // 2
    if count % 2:
        return finite_values[midpoint]
    return (finite_values[midpoint - 1] + finite_values[midpoint]) / 2.0


def _finite_values(values: Any) -> list[float]:
    result = [_finite_float(value, "aggregate") for value in values]
    if not result:
        raise SelectorValidationError("Cannot aggregate an empty value sequence")
    return result


def _finite_float(value: Any, field: str) -> float:
    if isinstance(value, bool) or value is None:
        raise SelectorValidationError(f"{field} must be a finite number")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise SelectorValidationError(f"{field} must be a finite number") from exc
    if not math.isfinite(result):
        raise SelectorValidationError(f"{field} must be finite")
    return result


def _selector_error_diagnostic(fields: dict[str, str]) -> dict[str, str]:
    return {
        "step": fields.get("step", "unknown"),
        "reason": fields.get("reason", "selector_validation_failed"),
        "message": fields.get("message", ""),
    }


def _mapping_string(mapping: Mapping[str, Any], key: str) -> str:
    value = mapping.get(key)
    if not isinstance(value, str) or not value.strip():
        raise SelectorValidationError(f"{key} must be a non-empty string")
    return value.strip()


def _mapping_string_list(mapping: Mapping[str, Any], key: str) -> tuple[str, ...]:
    value = mapping.get(key)
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise SelectorValidationError(f"{key} must be a list of strings")
    result: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item.strip():
            raise SelectorValidationError(
                f"{key}[{index}] must be a non-empty string"
            )
        result.append(item.strip())
    return tuple(result)


def _parse_path_record(
    fields: dict[str, str],
    *,
    expected_rank: int,
) -> VivadoCriticalPathRecord:
    schema_version = _require_int(fields, "schema_version")
    if schema_version != TCL_RECORD_SCHEMA_VERSION:
        raise VivadoTimingExportError(
            f"Unexpected Tcl timing path schema_version: {schema_version}"
        )
    path_rank = _require_int(fields, "path_rank")
    if path_rank != expected_rank:
        raise VivadoTimingExportError(
            f"Timing path rank drift: expected={expected_rank} actual={path_rank}"
        )
    datapath_delay_ns = _require_float(fields, "datapath_delay_ns")
    net_delay_ns = _require_float(fields, "net_delay_ns")
    logic_delay_ns = _require_float(fields, "logic_delay_ns")
    net_delay_percent = _require_float(fields, "net_delay_percent")
    logic_delay_percent = _require_float(fields, "logic_delay_percent")
    if datapath_delay_ns <= 0.0:
        raise VivadoTimingExportError("datapath_delay_ns must be positive")
    if net_delay_ns < 0.0 or logic_delay_ns < 0.0:
        raise VivadoTimingExportError("net and logic delays must be non-negative")
    _verify_delay_percent(
        reported=net_delay_percent,
        delay_ns=net_delay_ns,
        datapath_delay_ns=datapath_delay_ns,
        field="net_delay_percent",
    )
    _verify_delay_percent(
        reported=logic_delay_percent,
        delay_ns=logic_delay_ns,
        datapath_delay_ns=datapath_delay_ns,
        field="logic_delay_percent",
    )
    ordered_nets = _parse_name_list(_require_field(fields, "ordered_nets"))
    net_source_pins = _parse_name_list(_require_field(fields, "net_source_pins"))
    net_sink_pins = _parse_name_list(_require_field(fields, "net_sink_pins"))
    if len(ordered_nets) != len(net_source_pins) or len(ordered_nets) != len(net_sink_pins):
        raise VivadoTimingExportError(
            "ordered_nets, net_source_pins, and net_sink_pins must align: "
            f"nets={len(ordered_nets)} sources={len(net_source_pins)} sinks={len(net_sink_pins)}"
        )
    first_data_source_pin = _optional_single_name(fields, "first_data_source_pin")
    capture_data_pin = _optional_single_name(fields, "capture_data_pin")
    if ordered_nets and (first_data_source_pin is None or capture_data_pin is None):
        raise VivadoTimingExportError(
            "Branch records require first_data_source_pin and capture_data_pin"
        )
    return VivadoCriticalPathRecord(
        path_rank=path_rank,
        slack_ns=_require_float(fields, "slack_ns"),
        requirement_ns=_require_float(fields, "requirement_ns"),
        datapath_delay_ns=datapath_delay_ns,
        net_delay_ns=net_delay_ns,
        logic_delay_ns=logic_delay_ns,
        net_delay_percent=net_delay_percent,
        logic_delay_percent=logic_delay_percent,
        logic_levels=_require_int(fields, "logic_levels"),
        original_vivado_clock_group=_require_field(fields, "original_vivado_clock_group"),
        timing_startpoint_pin=_parse_single_name(
            _require_field(fields, "timing_startpoint_pin"),
            "timing_startpoint_pin",
        ),
        timing_endpoint_pin=_parse_single_name(
            _require_field(fields, "timing_endpoint_pin"),
            "timing_endpoint_pin",
        ),
        startpoint_clock=_optional_single_name(fields, "startpoint_clock"),
        endpoint_clock=_optional_single_name(fields, "endpoint_clock"),
        setup_clock_skew_ns=_optional_float(fields, "setup_clock_skew_ns"),
        clock_uncertainty_ns=_optional_float(fields, "clock_uncertainty_ns"),
        clock_pessimism_ns=_optional_float(fields, "clock_pessimism_ns"),
        ordered_pins=_require_non_empty_names(fields, "ordered_pins"),
        ordered_cells=_require_non_empty_names(fields, "ordered_cells"),
        ordered_nets=ordered_nets,
        net_source_pins=net_source_pins,
        net_sink_pins=net_sink_pins,
        first_data_source_pin=first_data_source_pin,
        capture_data_pin=capture_data_pin,
    )


def _verify_delay_percent(
    *,
    reported: float,
    delay_ns: float,
    datapath_delay_ns: float,
    field: str,
) -> None:
    expected = 100.0 * delay_ns / datapath_delay_ns
    if abs(reported - expected) > DELAY_PERCENT_TOLERANCE:
        raise VivadoTimingExportError(
            f"{field} mismatch: reported={reported} expected={expected}"
        )


def _parse_status_line(line: str, prefix: str) -> dict[str, str]:
    parts = line.strip().split()
    if not parts or parts[0] != prefix:
        raise VivadoTimingExportError(f"Expected prefix {prefix!r}: {line!r}")
    fields: dict[str, str] = {}
    for token in parts[1:]:
        if "=" not in token:
            raise VivadoTimingExportError(f"Malformed key=value token {token!r}")
        key, encoded_value = token.split("=", 1)
        if not key:
            raise VivadoTimingExportError(f"Empty key in line: {line!r}")
        if key in fields:
            raise VivadoTimingExportError(f"Duplicate key {key!r} in line: {line!r}")
        fields[key] = _decode_status_value(encoded_value)
    return fields


def _decode_status_value(value: str) -> str:
    decoded: list[str] = []
    index = 0
    while index < len(value):
        character = value[index]
        if character != "%":
            decoded.append(character)
            index += 1
            continue
        if index + 2 >= len(value):
            raise VivadoTimingExportError(f"Malformed percent escape in value: {value!r}")
        hex_text = value[index + 1 : index + 3]
        try:
            decoded.append(chr(int(hex_text, 16)))
        except ValueError as exc:
            raise VivadoTimingExportError(
                f"Malformed percent escape %{hex_text} in value: {value!r}"
            ) from exc
        index += 3
    return "".join(decoded)


def _require_field(fields: dict[str, str], key: str) -> str:
    value = fields.get(key)
    if value is None or value == "":
        raise VivadoTimingExportError(f"Missing required field: {key}")
    return value


def _require_float(fields: dict[str, str], key: str) -> float:
    value = _require_field(fields, key)
    try:
        result = float(value)
    except ValueError as exc:
        raise VivadoTimingExportError(f"Invalid float field {key!r}: {value!r}") from exc
    if not math.isfinite(result):
        raise VivadoTimingExportError(f"Non-finite float field {key!r}: {value!r}")
    return result


def _optional_float(fields: dict[str, str], key: str) -> float | None:
    value = fields.get(key)
    if value is None or value in ("", "-"):
        return None
    try:
        result = float(value)
    except ValueError as exc:
        raise VivadoTimingExportError(f"Invalid float field {key!r}: {value!r}") from exc
    if not math.isfinite(result):
        raise VivadoTimingExportError(f"Non-finite float field {key!r}: {value!r}")
    return result


def _require_int(fields: dict[str, str], key: str) -> int:
    value = _require_field(fields, key)
    try:
        result = int(value)
    except ValueError as exc:
        raise VivadoTimingExportError(f"Invalid integer field {key!r}: {value!r}") from exc
    return result


def _require_bool(fields: dict[str, str], key: str) -> bool:
    value = _require_field(fields, key).lower()
    if value == "true":
        return True
    if value == "false":
        return False
    raise VivadoTimingExportError(f"Invalid boolean field {key!r}: {fields.get(key)!r}")


def _parse_name_list(value: str) -> tuple[str, ...]:
    if value in ("", "-"):
        return ()
    names: list[str] = []
    current: list[str] = []
    escaping = False
    for character in value:
        if escaping:
            if character == "p":
                current.append("|")
            elif character == "s":
                current.append(" ")
            else:
                current.append(character)
            escaping = False
        elif character == "\\":
            escaping = True
        elif character == "|":
            names.append("".join(current))
            current = []
        else:
            current.append(character)
    if escaping:
        current.append("\\")
    names.append("".join(current))
    return tuple(name for name in names if name)


def _parse_single_name(value: str, field_name: str) -> str:
    names = _parse_name_list(value)
    if len(names) != 1:
        raise VivadoTimingExportError(
            f"Expected exactly one escaped name in {field_name}: {value!r}"
        )
    return names[0]


def _optional_single_name(fields: dict[str, str], key: str) -> str | None:
    value = fields.get(key)
    if value is None or value in ("", "-"):
        return None
    return _parse_single_name(value, key)


def _require_non_empty_names(fields: dict[str, str], key: str) -> tuple[str, ...]:
    names = _parse_name_list(_require_field(fields, key))
    if not names:
        raise VivadoTimingExportError(f"{key} must contain at least one name")
    return names
