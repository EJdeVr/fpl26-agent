from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fpl26_agent.feature_extraction_limits import validate_feature_extraction_limit
from fpl26_agent.sessions.vivado_session import VivadoSession, tcl_list_word, tcl_word


VIVADO_CRITICAL_PATH_EXPORT_SCHEMA = "vivado_critical_paths_v1"
PATH_GROUP_SEED_POOL_EXPORT_SCHEMA = "path_group_seed_pool_v1"
VIVADO_CRITICAL_PATH_SOURCE = "Vivado get_timing_paths"
VIVADO_SELECTOR_VALIDATION_SCHEMA = "vivado_selector_validation_v1"
VIVADO_HOLD_QUERY_SOURCE = "Vivado hold query with same selector"
TIMING_EXPORT_RECORD_PREFIX = "FPL26_FEATURE_TIMING_EXPORT"
PATH_GROUP_SEED_POOL_RECORD_PREFIX = "FPL26_PATH_GROUP_SEED_POOL_EXPORT"
TIMING_PATH_RECORD_PREFIX = "FPL26_FEATURE_TIMING_PATH"
TIMING_ERROR_RECORD_PREFIX = "FPL26_FEATURE_TIMING_ERROR"
SELECTOR_VALIDATION_RECORD_PREFIX = "FPL26_FEATURE_SELECTOR_VALIDATION"
SELECTOR_SETUP_PATH_RECORD_PREFIX = "FPL26_FEATURE_SELECTOR_SETUP_PATH"
SELECTOR_HOLD_RECORD_PREFIX = "FPL26_FEATURE_SELECTOR_HOLD"
SELECTOR_ERROR_RECORD_PREFIX = "FPL26_FEATURE_SELECTOR_ERROR"
TCL_RECORD_SCHEMA_VERSION = 1
DELAY_PERCENT_TOLERANCE = 0.05
TIMING_PATH_MAX_ORDERED_PINS_DEFAULT = 4096
TIMING_PATH_MAX_ORDERED_CELLS_DEFAULT = 4096
TIMING_PATH_MAX_BRANCH_RECORDS_DEFAULT = 4096
TIMING_PATH_BRANCH_PAIR_SCAN_LIMIT_DEFAULT = 2048
TIMING_PATH_SEGMENT_FALLBACK_LIMIT_DEFAULT = 512
PATH_GROUP_SEED_POOL_SIZE_DEFAULT = 500
PATH_GROUP_SEED_POOL_NWORST_DEFAULT = 500
PATH_GROUP_SEED_POOL_MODE = "path_group_seed_pool"
PATH_GROUP_SEED_POOL_ARTIFACT = "path_group_seed_pool_export.json"
TIMING_PATH_EVIDENCE_LIMIT_NAMES = (
    "ordered_pins",
    "ordered_cells",
    "branch_records",
)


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
    evidence_limits: Mapping[str, Any]
    branch_extraction: Mapping[str, Any]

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
            "evidence_limits": _json_copy(self.evidence_limits),
            "branch_extraction": _json_copy(self.branch_extraction),
        }


@dataclass(frozen=True)
class VivadoCriticalPathExport:
    target_clock: str
    query_mode: str
    setup: bool
    max_paths_requested: int
    nworst_requested: int
    timing_path_max_ordered_pins: int
    timing_path_max_ordered_cells: int
    timing_path_max_branch_records: int
    timing_path_branch_pair_scan_limit: int
    timing_path_segment_fallback_limit: int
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
                "timing_path_max_ordered_pins": self.timing_path_max_ordered_pins,
                "timing_path_max_ordered_cells": self.timing_path_max_ordered_cells,
                "timing_path_max_branch_records": self.timing_path_max_branch_records,
                "timing_path_branch_pair_scan_limit": self.timing_path_branch_pair_scan_limit,
                "timing_path_segment_fallback_limit": self.timing_path_segment_fallback_limit,
                "queried_path_count": len(self.paths),
            },
            "paths": [path.to_dict() for path in self.paths],
        }


@dataclass(frozen=True)
class VivadoPathGroupSeedPoolExport:
    target_clock: str
    query_mode: str
    setup: bool
    max_paths_requested: int
    nworst_requested: int
    unique_pins: bool
    sort_by: str
    slack_lesser_than: float | None
    slack_filter_applied_in: str
    no_report_unconstrained: bool
    timing_path_max_ordered_pins: int
    timing_path_max_ordered_cells: int
    timing_path_max_branch_records: int
    timing_path_branch_pair_scan_limit: int
    timing_path_segment_fallback_limit: int
    queried_path_count: int
    failing_path_count: int
    filtered_non_failing_path_count: int
    paths: tuple[VivadoCriticalPathRecord, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "path_group_seed_pool_export_schema": PATH_GROUP_SEED_POOL_EXPORT_SCHEMA,
            "source": VIVADO_CRITICAL_PATH_SOURCE,
            "target_clock": self.target_clock,
            "query": {
                "mode": self.query_mode,
                "setup": self.setup,
                "max_paths_requested": self.max_paths_requested,
                "nworst_requested": self.nworst_requested,
                "unique_pins": self.unique_pins,
                "sort_by": self.sort_by,
                "slack_lesser_than": self.slack_lesser_than,
                "slack_filter_applied_in": self.slack_filter_applied_in,
                "no_report_unconstrained": self.no_report_unconstrained,
                "timing_path_max_ordered_pins": self.timing_path_max_ordered_pins,
                "timing_path_max_ordered_cells": self.timing_path_max_ordered_cells,
                "timing_path_max_branch_records": self.timing_path_max_branch_records,
                "timing_path_branch_pair_scan_limit": self.timing_path_branch_pair_scan_limit,
                "timing_path_segment_fallback_limit": self.timing_path_segment_fallback_limit,
                "queried_path_count": self.queried_path_count,
                "failing_path_count": self.failing_path_count,
                "filtered_non_failing_path_count": (
                    self.filtered_non_failing_path_count
                ),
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
    timing_path_max_ordered_pins: int
    timing_path_max_ordered_cells: int
    timing_path_max_branch_records: int
    timing_path_branch_pair_scan_limit: int
    timing_path_segment_fallback_limit: int
    results: tuple[SelectorValidationResult, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "selector_validation_schema": VIVADO_SELECTOR_VALIDATION_SCHEMA,
            "source": VIVADO_CRITICAL_PATH_SOURCE,
            "target_clock": self.target_clock,
            "setup_query": {
                "max_paths_requested": self.max_paths_requested,
                "nworst_requested": self.nworst_requested,
                "timing_path_max_ordered_pins": self.timing_path_max_ordered_pins,
                "timing_path_max_ordered_cells": self.timing_path_max_ordered_cells,
                "timing_path_max_branch_records": self.timing_path_max_branch_records,
                "timing_path_branch_pair_scan_limit": self.timing_path_branch_pair_scan_limit,
                "timing_path_segment_fallback_limit": self.timing_path_segment_fallback_limit,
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
    timing_path_max_ordered_pins: int = TIMING_PATH_MAX_ORDERED_PINS_DEFAULT,
    timing_path_max_ordered_cells: int = TIMING_PATH_MAX_ORDERED_CELLS_DEFAULT,
    timing_path_max_branch_records: int = TIMING_PATH_MAX_BRANCH_RECORDS_DEFAULT,
    timing_path_branch_pair_scan_limit: int = TIMING_PATH_BRANCH_PAIR_SCAN_LIMIT_DEFAULT,
    timing_path_segment_fallback_limit: int = TIMING_PATH_SEGMENT_FALLBACK_LIMIT_DEFAULT,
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
    timing_path_max_ordered_pins = validate_feature_extraction_limit(
        timing_path_max_ordered_pins,
        "timing_path_max_ordered_pins",
        exception_type=VivadoTimingExportError,
    )
    timing_path_max_ordered_cells = validate_feature_extraction_limit(
        timing_path_max_ordered_cells,
        "timing_path_max_ordered_cells",
        exception_type=VivadoTimingExportError,
    )
    timing_path_max_branch_records = validate_feature_extraction_limit(
        timing_path_max_branch_records,
        "timing_path_max_branch_records",
        exception_type=VivadoTimingExportError,
    )
    timing_path_branch_pair_scan_limit = validate_feature_extraction_limit(
        timing_path_branch_pair_scan_limit,
        "timing_path_branch_pair_scan_limit",
        exception_type=VivadoTimingExportError,
    )
    timing_path_segment_fallback_limit = validate_feature_extraction_limit(
        timing_path_segment_fallback_limit,
        "timing_path_segment_fallback_limit",
        exception_type=VivadoTimingExportError,
    )
    tcl_path = Path(vivado_session.project_root) / "tcl" / "feature_extraction.tcl"
    script = "\n".join(
        [
            f"source {tcl_word(tcl_path)}",
            (
                "fpl26_export_vivado_critical_paths "
                f"{tcl_word(target_clock.strip())} {max_paths} {nworst} "
                f"{timing_path_max_ordered_pins} "
                f"{timing_path_max_ordered_cells} "
                f"{timing_path_max_branch_records} "
                f"{timing_path_branch_pair_scan_limit} "
                f"{timing_path_segment_fallback_limit}"
            ),
        ]
    )
    output = vivado_session.run_tcl(
        script,
        operation="export_vivado_critical_paths",
    ).stdout
    return parse_vivado_critical_paths_output(output)


def export_path_group_seed_pool(
    vivado_session: VivadoSession,
    target_clock: str,
    *,
    seed_pool_size: int = PATH_GROUP_SEED_POOL_SIZE_DEFAULT,
    seed_pool_nworst: int = PATH_GROUP_SEED_POOL_NWORST_DEFAULT,
    timing_path_max_ordered_pins: int = TIMING_PATH_MAX_ORDERED_PINS_DEFAULT,
    timing_path_max_ordered_cells: int = TIMING_PATH_MAX_ORDERED_CELLS_DEFAULT,
    timing_path_max_branch_records: int = TIMING_PATH_MAX_BRANCH_RECORDS_DEFAULT,
    timing_path_branch_pair_scan_limit: int = TIMING_PATH_BRANCH_PAIR_SCAN_LIMIT_DEFAULT,
    timing_path_segment_fallback_limit: int = TIMING_PATH_SEGMENT_FALLBACK_LIMIT_DEFAULT,
) -> VivadoPathGroupSeedPoolExport:
    if not isinstance(target_clock, str) or not target_clock.strip():
        raise VivadoTimingExportError("target_clock must be a non-empty string")
    seed_pool_size = validate_feature_extraction_limit(
        seed_pool_size,
        "path_group_seed_pool_size",
        exception_type=VivadoTimingExportError,
    )
    seed_pool_nworst = validate_feature_extraction_limit(
        seed_pool_nworst,
        "path_group_seed_pool_nworst",
        exception_type=VivadoTimingExportError,
    )
    timing_path_max_ordered_pins = validate_feature_extraction_limit(
        timing_path_max_ordered_pins,
        "timing_path_max_ordered_pins",
        exception_type=VivadoTimingExportError,
    )
    timing_path_max_ordered_cells = validate_feature_extraction_limit(
        timing_path_max_ordered_cells,
        "timing_path_max_ordered_cells",
        exception_type=VivadoTimingExportError,
    )
    timing_path_max_branch_records = validate_feature_extraction_limit(
        timing_path_max_branch_records,
        "timing_path_max_branch_records",
        exception_type=VivadoTimingExportError,
    )
    timing_path_branch_pair_scan_limit = validate_feature_extraction_limit(
        timing_path_branch_pair_scan_limit,
        "timing_path_branch_pair_scan_limit",
        exception_type=VivadoTimingExportError,
    )
    timing_path_segment_fallback_limit = validate_feature_extraction_limit(
        timing_path_segment_fallback_limit,
        "timing_path_segment_fallback_limit",
        exception_type=VivadoTimingExportError,
    )
    tcl_path = Path(vivado_session.project_root) / "tcl" / "feature_extraction.tcl"
    script = "\n".join(
        [
            f"source {tcl_word(tcl_path)}",
            (
                "fpl26_export_path_group_seed_pool "
                f"{tcl_word(target_clock.strip())} "
                f"{seed_pool_size} {seed_pool_nworst} "
                f"{timing_path_max_ordered_pins} "
                f"{timing_path_max_ordered_cells} "
                f"{timing_path_max_branch_records} "
                f"{timing_path_branch_pair_scan_limit} "
                f"{timing_path_segment_fallback_limit}"
            ),
        ]
    )
    output = vivado_session.run_tcl(
        script,
        operation="export_path_group_seed_pool",
    ).stdout
    return parse_path_group_seed_pool_output(output)


def validate_candidate_selectors(
    vivado_session: VivadoSession,
    candidate_path_group_snapshot: Mapping[str, Any],
    *,
    max_paths: int = 30,
    nworst: int = 30,
    timing_path_max_ordered_pins: int = TIMING_PATH_MAX_ORDERED_PINS_DEFAULT,
    timing_path_max_ordered_cells: int = TIMING_PATH_MAX_ORDERED_CELLS_DEFAULT,
    timing_path_max_branch_records: int = TIMING_PATH_MAX_BRANCH_RECORDS_DEFAULT,
    timing_path_branch_pair_scan_limit: int = TIMING_PATH_BRANCH_PAIR_SCAN_LIMIT_DEFAULT,
    timing_path_segment_fallback_limit: int = TIMING_PATH_SEGMENT_FALLBACK_LIMIT_DEFAULT,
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
    timing_path_max_ordered_pins = validate_feature_extraction_limit(
        timing_path_max_ordered_pins,
        "timing_path_max_ordered_pins",
        exception_type=SelectorValidationError,
    )
    timing_path_max_ordered_cells = validate_feature_extraction_limit(
        timing_path_max_ordered_cells,
        "timing_path_max_ordered_cells",
        exception_type=SelectorValidationError,
    )
    timing_path_max_branch_records = validate_feature_extraction_limit(
        timing_path_max_branch_records,
        "timing_path_max_branch_records",
        exception_type=SelectorValidationError,
    )
    timing_path_branch_pair_scan_limit = validate_feature_extraction_limit(
        timing_path_branch_pair_scan_limit,
        "timing_path_branch_pair_scan_limit",
        exception_type=SelectorValidationError,
    )
    timing_path_segment_fallback_limit = validate_feature_extraction_limit(
        timing_path_segment_fallback_limit,
        "timing_path_segment_fallback_limit",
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
            timing_path_max_ordered_pins=timing_path_max_ordered_pins,
            timing_path_max_ordered_cells=timing_path_max_ordered_cells,
            timing_path_max_branch_records=timing_path_max_branch_records,
            timing_path_branch_pair_scan_limit=timing_path_branch_pair_scan_limit,
            timing_path_segment_fallback_limit=timing_path_segment_fallback_limit,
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
            f"{tcl_list_word(tuple(str(pin) for pin in selector['timing_endpoint_pins']))} "
            f"{max_paths} {nworst} "
            f"{timing_path_max_ordered_pins} "
            f"{timing_path_max_ordered_cells} "
            f"{timing_path_max_branch_records} "
            f"{timing_path_branch_pair_scan_limit} "
            f"{timing_path_segment_fallback_limit}"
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
        timing_path_max_ordered_pins=timing_path_max_ordered_pins,
        timing_path_max_ordered_cells=timing_path_max_ordered_cells,
        timing_path_max_branch_records=timing_path_max_branch_records,
        timing_path_branch_pair_scan_limit=timing_path_branch_pair_scan_limit,
        timing_path_segment_fallback_limit=timing_path_segment_fallback_limit,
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


def parse_path_group_seed_pool_output(output: str) -> VivadoPathGroupSeedPoolExport:
    header_fields: dict[str, str] | None = None
    paths: list[VivadoCriticalPathRecord] = []
    for line in output.splitlines():
        if line.startswith(TIMING_ERROR_RECORD_PREFIX + " "):
            fields = _parse_status_line(line, TIMING_ERROR_RECORD_PREFIX)
            step = fields.get("step", "unknown")
            reason = fields.get("reason", "export_failed")
            message = fields.get("message", "")
            raise VivadoTimingExportError(
                f"Vivado path-group seed-pool export failed at {step}: "
                f"{reason}: {message}"
            )
        if line.startswith(PATH_GROUP_SEED_POOL_RECORD_PREFIX + " "):
            if header_fields is not None:
                raise VivadoTimingExportError(
                    "Duplicate path-group seed-pool export header record"
                )
            header_fields = _parse_status_line(
                line,
                PATH_GROUP_SEED_POOL_RECORD_PREFIX,
            )
            continue
        if line.startswith(TIMING_PATH_RECORD_PREFIX + " "):
            fields = _parse_status_line(line, TIMING_PATH_RECORD_PREFIX)
            paths.append(_parse_path_record(fields, expected_rank=len(paths) + 1))

    if header_fields is None:
        raise VivadoTimingExportError(
            f"Missing {PATH_GROUP_SEED_POOL_RECORD_PREFIX} record in Vivado output"
        )
    return _parse_seed_pool_header(header_fields, tuple(paths))


def parse_selector_validation_output(
    output: str,
    *,
    target_clock: str,
    selector_inputs: Sequence[_SelectorInput],
    max_paths: int,
    nworst: int,
    timing_path_max_ordered_pins: int = TIMING_PATH_MAX_ORDERED_PINS_DEFAULT,
    timing_path_max_ordered_cells: int = TIMING_PATH_MAX_ORDERED_CELLS_DEFAULT,
    timing_path_max_branch_records: int = TIMING_PATH_MAX_BRANCH_RECORDS_DEFAULT,
    timing_path_branch_pair_scan_limit: int = TIMING_PATH_BRANCH_PAIR_SCAN_LIMIT_DEFAULT,
    timing_path_segment_fallback_limit: int = TIMING_PATH_SEGMENT_FALLBACK_LIMIT_DEFAULT,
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
                "timing_path_max_ordered_pins": timing_path_max_ordered_pins,
                "timing_path_max_ordered_cells": timing_path_max_ordered_cells,
                "timing_path_max_branch_records": timing_path_max_branch_records,
                "timing_path_branch_pair_scan_limit": timing_path_branch_pair_scan_limit,
                "timing_path_segment_fallback_limit": timing_path_segment_fallback_limit,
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
            expected_timing_path_max_ordered_pins=timing_path_max_ordered_pins,
            expected_timing_path_max_ordered_cells=timing_path_max_ordered_cells,
            expected_timing_path_max_branch_records=timing_path_max_branch_records,
            expected_timing_path_branch_pair_scan_limit=timing_path_branch_pair_scan_limit,
            expected_timing_path_segment_fallback_limit=timing_path_segment_fallback_limit,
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
        _verify_path_limits_match_header(
            paths,
            {
                "ordered_pins": validation["timing_path_max_ordered_pins"],
                "ordered_cells": validation["timing_path_max_ordered_cells"],
                "branch_records": validation["timing_path_max_branch_records"],
            },
        )
        _verify_branch_extraction_budgets_match_header(
            paths,
            branch_pair_scan_limit=validation["timing_path_branch_pair_scan_limit"],
            segment_fallback_limit=validation["timing_path_segment_fallback_limit"],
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
        timing_path_max_ordered_pins=timing_path_max_ordered_pins,
        timing_path_max_ordered_cells=timing_path_max_ordered_cells,
        timing_path_max_branch_records=timing_path_max_branch_records,
        timing_path_branch_pair_scan_limit=timing_path_branch_pair_scan_limit,
        timing_path_segment_fallback_limit=timing_path_segment_fallback_limit,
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
    timing_path_max_ordered_pins = _positive_int_field(
        fields,
        "timing_path_max_ordered_pins",
    )
    timing_path_max_ordered_cells = _positive_int_field(
        fields,
        "timing_path_max_ordered_cells",
    )
    timing_path_max_branch_records = _positive_int_field(
        fields,
        "timing_path_max_branch_records",
    )
    timing_path_branch_pair_scan_limit = _positive_int_field(
        fields,
        "timing_path_branch_pair_scan_limit",
    )
    timing_path_segment_fallback_limit = _non_negative_int_field(
        fields,
        "timing_path_segment_fallback_limit",
    )
    _verify_path_limits_match_header(
        paths,
        {
            "ordered_pins": timing_path_max_ordered_pins,
            "ordered_cells": timing_path_max_ordered_cells,
            "branch_records": timing_path_max_branch_records,
        },
    )
    _verify_branch_extraction_budgets_match_header(
        paths,
        branch_pair_scan_limit=timing_path_branch_pair_scan_limit,
        segment_fallback_limit=timing_path_segment_fallback_limit,
    )
    return VivadoCriticalPathExport(
        target_clock=_require_field(fields, "target_clock"),
        query_mode=_require_field(fields, "mode"),
        setup=setup,
        max_paths_requested=_require_int(fields, "max_paths_requested"),
        nworst_requested=_require_int(fields, "nworst_requested"),
        timing_path_max_ordered_pins=timing_path_max_ordered_pins,
        timing_path_max_ordered_cells=timing_path_max_ordered_cells,
        timing_path_max_branch_records=timing_path_max_branch_records,
        timing_path_branch_pair_scan_limit=timing_path_branch_pair_scan_limit,
        timing_path_segment_fallback_limit=timing_path_segment_fallback_limit,
        paths=paths,
    )


def _parse_seed_pool_header(
    fields: dict[str, str],
    paths: tuple[VivadoCriticalPathRecord, ...],
) -> VivadoPathGroupSeedPoolExport:
    schema_version = _require_int(fields, "schema_version")
    if schema_version != TCL_RECORD_SCHEMA_VERSION:
        raise VivadoTimingExportError(
            f"Unexpected path-group seed-pool schema_version: {schema_version}"
        )
    status = _require_field(fields, "status")
    if status != "ok":
        raise VivadoTimingExportError(
            f"Path-group seed-pool export status was not ok: {status}"
        )
    source = _require_field(fields, "source")
    if source != VIVADO_CRITICAL_PATH_SOURCE:
        raise VivadoTimingExportError(
            f"Unexpected path-group seed-pool source: {source}"
        )
    query_mode = _require_field(fields, "mode")
    if query_mode != PATH_GROUP_SEED_POOL_MODE:
        raise VivadoTimingExportError(
            f"Path-group seed-pool mode must be {PATH_GROUP_SEED_POOL_MODE!r}"
        )
    setup = _require_bool(fields, "setup")
    if not setup:
        raise VivadoTimingExportError("Path-group seed-pool export must be setup")
    unique_pins = _require_bool(fields, "unique_pins")
    if not unique_pins:
        raise VivadoTimingExportError("Path-group seed-pool export requires unique_pins")
    sort_by = _require_field(fields, "sort_by")
    if sort_by != "slack":
        raise VivadoTimingExportError("Path-group seed-pool sort_by must be slack")
    if "slack_lesser_than" not in fields:
        raise VivadoTimingExportError("Missing required field: slack_lesser_than")
    slack_lesser_than = _optional_float(fields, "slack_lesser_than")
    slack_filter_applied_in = _require_field(fields, "slack_filter_applied_in")
    if slack_filter_applied_in not in {"vivado", "python"}:
        raise VivadoTimingExportError(
            "slack_filter_applied_in must be vivado or python"
        )
    if slack_filter_applied_in == "vivado" and slack_lesser_than != 0.0:
        raise VivadoTimingExportError(
            "Vivado-filtered seed-pool export requires slack_lesser_than=0.0"
        )
    if slack_filter_applied_in == "python" and slack_lesser_than is not None:
        raise VivadoTimingExportError(
            "Python-filtered seed-pool export must leave slack_lesser_than empty"
        )
    no_report_unconstrained = _require_bool(fields, "no_report_unconstrained")
    if not no_report_unconstrained:
        raise VivadoTimingExportError(
            "Path-group seed-pool export requires no_report_unconstrained"
        )

    max_paths_requested = _positive_int_field(fields, "max_paths_requested")
    nworst_requested = _positive_int_field(fields, "nworst_requested")
    timing_path_max_ordered_pins = _positive_int_field(
        fields,
        "timing_path_max_ordered_pins",
    )
    timing_path_max_ordered_cells = _positive_int_field(
        fields,
        "timing_path_max_ordered_cells",
    )
    timing_path_max_branch_records = _positive_int_field(
        fields,
        "timing_path_max_branch_records",
    )
    timing_path_branch_pair_scan_limit = _positive_int_field(
        fields,
        "timing_path_branch_pair_scan_limit",
    )
    timing_path_segment_fallback_limit = _non_negative_int_field(
        fields,
        "timing_path_segment_fallback_limit",
    )
    queried_path_count = _non_negative_int_field(fields, "queried_path_count")
    failing_path_count = _non_negative_int_field(fields, "failing_path_count")
    filtered_non_failing_path_count = _non_negative_int_field(
        fields,
        "filtered_non_failing_path_count",
    )
    if queried_path_count != len(paths):
        raise VivadoTimingExportError(
            "Path-group seed-pool queried path count mismatch: "
            f"header={queried_path_count} parsed={len(paths)}"
        )
    if queried_path_count > max_paths_requested:
        raise VivadoTimingExportError(
            "Path-group seed-pool returned more paths than requested"
        )

    _verify_path_limits_match_header(
        paths,
        {
            "ordered_pins": timing_path_max_ordered_pins,
            "ordered_cells": timing_path_max_ordered_cells,
            "branch_records": timing_path_max_branch_records,
        },
    )
    _verify_branch_extraction_budgets_match_header(
        paths,
        branch_pair_scan_limit=timing_path_branch_pair_scan_limit,
        segment_fallback_limit=timing_path_segment_fallback_limit,
    )
    _verify_seed_pool_slack_order(paths)

    if slack_filter_applied_in == "python":
        filtered_paths = tuple(path for path in paths if path.slack_ns < 0.0)
        actual_filtered_count = len(paths) - len(filtered_paths)
        if filtered_non_failing_path_count != actual_filtered_count:
            raise VivadoTimingExportError(
                "Path-group seed-pool filtered_non_failing_path_count mismatch: "
                f"header={filtered_non_failing_path_count} "
                f"actual={actual_filtered_count}"
            )
    else:
        filtered_paths = paths
        if filtered_non_failing_path_count != 0:
            raise VivadoTimingExportError(
                "Vivado-filtered seed-pool export cannot report Python-filtered paths"
            )
        non_failing = [path.path_rank for path in filtered_paths if path.slack_ns >= 0.0]
        if non_failing:
            raise VivadoTimingExportError(
                "Path-group seed-pool contains non-failing seed paths: "
                f"ranks={non_failing}"
            )

    if failing_path_count != len(filtered_paths):
        raise VivadoTimingExportError(
            "Path-group seed-pool failing path count mismatch: "
            f"header={failing_path_count} parsed={len(filtered_paths)}"
        )
    non_failing_after_filter = [
        path.path_rank for path in filtered_paths if path.slack_ns >= 0.0
    ]
    if non_failing_after_filter:
        raise VivadoTimingExportError(
            "Path-group seed-pool contains non-failing seed paths after filtering: "
            f"ranks={non_failing_after_filter}"
        )

    return VivadoPathGroupSeedPoolExport(
        target_clock=_require_field(fields, "target_clock"),
        query_mode=query_mode,
        setup=setup,
        max_paths_requested=max_paths_requested,
        nworst_requested=nworst_requested,
        unique_pins=unique_pins,
        sort_by=sort_by,
        slack_lesser_than=slack_lesser_than,
        slack_filter_applied_in=slack_filter_applied_in,
        no_report_unconstrained=no_report_unconstrained,
        timing_path_max_ordered_pins=timing_path_max_ordered_pins,
        timing_path_max_ordered_cells=timing_path_max_ordered_cells,
        timing_path_max_branch_records=timing_path_max_branch_records,
        timing_path_branch_pair_scan_limit=timing_path_branch_pair_scan_limit,
        timing_path_segment_fallback_limit=timing_path_segment_fallback_limit,
        queried_path_count=queried_path_count,
        failing_path_count=failing_path_count,
        filtered_non_failing_path_count=filtered_non_failing_path_count,
        paths=filtered_paths,
    )


def _verify_seed_pool_slack_order(paths: Sequence[VivadoCriticalPathRecord]) -> None:
    previous_slack: float | None = None
    for path in paths:
        if previous_slack is not None and path.slack_ns < previous_slack:
            raise VivadoTimingExportError(
                "Path-group seed-pool paths must preserve slack sort order"
            )
        previous_slack = path.slack_ns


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
        group_kind = _mapping_string(selector, "group_kind")
        if group_kind != "exact_startpoint_to_endpoint":
            raise SelectorValidationError(
                f"Selector {candidate_group_id} group_kind must be "
                "'exact_startpoint_to_endpoint'"
            )
        through_data_pins = _mapping_string_list(selector, "through_data_pins")
        if through_data_pins:
            raise SelectorValidationError(
                f"Selector {candidate_group_id} through_data_pins must be empty"
            )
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
            "group_kind": group_kind,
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
    expected_timing_path_max_ordered_pins: int,
    expected_timing_path_max_ordered_cells: int,
    expected_timing_path_max_branch_records: int,
    expected_timing_path_branch_pair_scan_limit: int,
    expected_timing_path_segment_fallback_limit: int,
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
    timing_path_max_ordered_pins = _positive_int_field(
        fields,
        "timing_path_max_ordered_pins",
    )
    timing_path_max_ordered_cells = _positive_int_field(
        fields,
        "timing_path_max_ordered_cells",
    )
    timing_path_max_branch_records = _positive_int_field(
        fields,
        "timing_path_max_branch_records",
    )
    timing_path_branch_pair_scan_limit = _positive_int_field(
        fields,
        "timing_path_branch_pair_scan_limit",
    )
    timing_path_segment_fallback_limit = _non_negative_int_field(
        fields,
        "timing_path_segment_fallback_limit",
    )
    expected_limits = {
        "timing_path_max_ordered_pins": expected_timing_path_max_ordered_pins,
        "timing_path_max_ordered_cells": expected_timing_path_max_ordered_cells,
        "timing_path_max_branch_records": expected_timing_path_max_branch_records,
        "timing_path_branch_pair_scan_limit": expected_timing_path_branch_pair_scan_limit,
        "timing_path_segment_fallback_limit": expected_timing_path_segment_fallback_limit,
    }
    actual_limits = {
        "timing_path_max_ordered_pins": timing_path_max_ordered_pins,
        "timing_path_max_ordered_cells": timing_path_max_ordered_cells,
        "timing_path_max_branch_records": timing_path_max_branch_records,
        "timing_path_branch_pair_scan_limit": timing_path_branch_pair_scan_limit,
        "timing_path_segment_fallback_limit": timing_path_segment_fallback_limit,
    }
    for field_name, expected_value in expected_limits.items():
        if actual_limits[field_name] != expected_value:
            raise SelectorValidationError(
                f"Selector {field_name} mismatch: "
                f"{actual_limits[field_name]} != {expected_value}"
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
        "timing_path_max_ordered_pins": timing_path_max_ordered_pins,
        "timing_path_max_ordered_cells": timing_path_max_ordered_cells,
        "timing_path_max_branch_records": timing_path_max_branch_records,
        "timing_path_branch_pair_scan_limit": timing_path_branch_pair_scan_limit,
        "timing_path_segment_fallback_limit": timing_path_segment_fallback_limit,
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
        "evidence_limits": _aggregate_path_evidence_limits(paths),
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
    ordered_pins = _require_non_empty_names(fields, "ordered_pins")
    ordered_cells = _require_non_empty_names(fields, "ordered_cells")
    branch_extraction = _parse_path_branch_extraction(
        fields,
        emitted_branch_record_count=len(ordered_nets),
    )
    if ordered_nets and (first_data_source_pin is None or capture_data_pin is None):
        raise VivadoTimingExportError(
            "Branch records require first_data_source_pin and capture_data_pin "
            "when branch evidence is emitted"
        )
    evidence_limits = _parse_path_evidence_limits(
        fields,
        emitted_counts={
            "ordered_pins": len(ordered_pins),
            "ordered_cells": len(ordered_cells),
            "branch_records": len(ordered_nets),
        },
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
        ordered_pins=ordered_pins,
        ordered_cells=ordered_cells,
        ordered_nets=ordered_nets,
        net_source_pins=net_source_pins,
        net_sink_pins=net_sink_pins,
        first_data_source_pin=first_data_source_pin,
        capture_data_pin=capture_data_pin,
        evidence_limits=evidence_limits,
        branch_extraction=branch_extraction,
    )


def _parse_path_branch_extraction(
    fields: dict[str, str],
    *,
    emitted_branch_record_count: int,
) -> dict[str, Any]:
    prefix = "branch_extraction_"
    source = _require_field(fields, prefix + "source")
    if source != "Vivado timing path adjacent pin pairs":
        raise VivadoTimingExportError(f"Unexpected branch_extraction.source: {source}")
    branch_pair_scan_limit = _positive_int_field(
        fields,
        prefix + "branch_pair_scan_limit",
    )
    segment_fallback_limit = _non_negative_int_field(
        fields,
        prefix + "segment_fallback_limit",
    )
    adjacent_pair_count = _non_negative_int_field(fields, prefix + "adjacent_pair_count")
    candidate_inter_cell_pair_count_known = _require_bool(
        fields,
        prefix + "candidate_inter_cell_pair_count_known",
    )
    candidate_inter_cell_pair_count = _non_negative_int_field(
        fields,
        prefix + "candidate_inter_cell_pair_count",
    )
    candidate_inter_cell_pair_count_seen = _non_negative_int_field(
        fields,
        prefix + "candidate_inter_cell_pair_count_seen",
    )
    branch_pairs_scanned = _non_negative_int_field(
        fields,
        prefix + "branch_pairs_scanned",
    )
    branch_pairs_skipped_by_budget_known = _require_bool(
        fields,
        prefix + "branch_pairs_skipped_by_budget_known",
    )
    branch_pairs_skipped_by_budget = _non_negative_int_field(
        fields,
        prefix + "branch_pairs_skipped_by_budget",
    )
    unscanned_adjacent_pair_count_upper_bound = _non_negative_int_field(
        fields,
        prefix + "unscanned_adjacent_pair_count_upper_bound",
    )
    segment_fallback_attempted_count = _non_negative_int_field(
        fields,
        prefix + "segment_fallback_attempted_count",
    )
    segment_fallback_skipped_by_budget = _non_negative_int_field(
        fields,
        prefix + "segment_fallback_skipped_by_budget",
    )
    resolved_immediate_count = _non_negative_int_field(
        fields,
        prefix + "resolved_immediate_count",
    )
    resolved_with_segments_count = _non_negative_int_field(
        fields,
        prefix + "resolved_with_segments_count",
    )
    unresolved_no_common_net_count = _non_negative_int_field(
        fields,
        prefix + "unresolved_no_common_net_count",
    )
    unresolved_branch_pair_count = _non_negative_int_field(
        fields,
        prefix + "unresolved_branch_pair_count",
    )
    resolved_branch_record_count = _non_negative_int_field(
        fields,
        prefix + "resolved_branch_record_count",
    )
    emitted_count = _non_negative_int_field(
        fields,
        prefix + "emitted_branch_record_count",
    )
    source_limited = _require_bool(fields, prefix + "source_limited")
    status = _require_field(fields, prefix + "status")
    reason = fields.get(prefix + "reason", "")

    if branch_pairs_scanned > branch_pair_scan_limit:
        raise VivadoTimingExportError("branch_pairs_scanned exceeds branch_pair_scan_limit")
    if segment_fallback_attempted_count > segment_fallback_limit:
        raise VivadoTimingExportError(
            "segment_fallback_attempted_count exceeds segment_fallback_limit"
        )
    if emitted_count != emitted_branch_record_count:
        raise VivadoTimingExportError(
            "branch_extraction emitted_branch_record_count mismatch: "
            f"metadata={emitted_count} actual={emitted_branch_record_count}"
        )
    resolved_count = resolved_immediate_count + resolved_with_segments_count
    if resolved_count != resolved_branch_record_count:
        raise VivadoTimingExportError(
            "branch_extraction resolved counts must equal resolved_branch_record_count"
        )
    if emitted_count > resolved_branch_record_count:
        raise VivadoTimingExportError(
            "branch_extraction emitted_branch_record_count exceeds resolved count"
        )
    if unresolved_branch_pair_count < (
        segment_fallback_skipped_by_budget + unresolved_no_common_net_count
    ):
        raise VivadoTimingExportError(
            "unresolved_branch_pair_count must include skipped fallback and "
            "unresolved common-net cases"
        )
    if resolved_count + unresolved_branch_pair_count > branch_pairs_scanned:
        raise VivadoTimingExportError(
            "resolved and unresolved branch pair counts exceed scanned pairs"
        )
    if candidate_inter_cell_pair_count_seen < branch_pairs_scanned:
        raise VivadoTimingExportError(
            "candidate_inter_cell_pair_count_seen is less than branch_pairs_scanned"
        )
    if candidate_inter_cell_pair_count_known:
        if candidate_inter_cell_pair_count < branch_pairs_scanned:
            raise VivadoTimingExportError(
                "candidate_inter_cell_pair_count is less than branch_pairs_scanned"
            )
        if branch_pairs_skipped_by_budget_known and (
            branch_pairs_skipped_by_budget
            != candidate_inter_cell_pair_count - branch_pairs_scanned
        ):
            raise VivadoTimingExportError(
                "branch_pairs_skipped_by_budget must equal candidate_inter_cell_pair_count "
                "minus branch_pairs_scanned when counts are known"
            )
    if not branch_pairs_skipped_by_budget_known and branch_pairs_skipped_by_budget != 0:
        raise VivadoTimingExportError(
            "branch_pairs_skipped_by_budget must be 0 when skipped count is unknown"
        )
    if source_limited and not reason:
        raise VivadoTimingExportError(
            "branch_extraction.reason is required when branch evidence is source-limited"
        )
    budget_limited = (
        branch_pairs_skipped_by_budget > 0
        or unscanned_adjacent_pair_count_upper_bound > 0
        or segment_fallback_skipped_by_budget > 0
    )
    incomplete = budget_limited or unresolved_branch_pair_count > 0
    if source_limited != incomplete:
        raise VivadoTimingExportError(
            "branch_extraction.source_limited must match budget or unresolved evidence"
        )
    allowed_statuses = {"complete", "budget_limited", "partial_unresolved"}
    if status not in allowed_statuses:
        raise VivadoTimingExportError(
            f"branch_extraction.status must be one of {sorted(allowed_statuses)}"
        )
    if status == "complete" and source_limited:
        raise VivadoTimingExportError(
            "branch_extraction.status cannot be complete when source_limited is true"
        )
    if status == "budget_limited" and not budget_limited:
        raise VivadoTimingExportError(
            "branch_extraction.status budget_limited requires a budget limit condition"
        )
    if status == "partial_unresolved" and budget_limited:
        raise VivadoTimingExportError(
            "branch_extraction.status must be budget_limited when a budget was reached"
        )
    return {
        "source": source,
        "branch_pair_scan_limit": branch_pair_scan_limit,
        "segment_fallback_limit": segment_fallback_limit,
        "adjacent_pair_count": adjacent_pair_count,
        "candidate_inter_cell_pair_count_known": candidate_inter_cell_pair_count_known,
        "candidate_inter_cell_pair_count": candidate_inter_cell_pair_count,
        "candidate_inter_cell_pair_count_seen": candidate_inter_cell_pair_count_seen,
        "branch_pairs_scanned": branch_pairs_scanned,
        "branch_pairs_skipped_by_budget_known": branch_pairs_skipped_by_budget_known,
        "branch_pairs_skipped_by_budget": branch_pairs_skipped_by_budget,
        "unscanned_adjacent_pair_count_upper_bound": unscanned_adjacent_pair_count_upper_bound,
        "segment_fallback_attempted_count": segment_fallback_attempted_count,
        "segment_fallback_skipped_by_budget": segment_fallback_skipped_by_budget,
        "resolved_immediate_count": resolved_immediate_count,
        "resolved_with_segments_count": resolved_with_segments_count,
        "unresolved_no_common_net_count": unresolved_no_common_net_count,
        "unresolved_branch_pair_count": unresolved_branch_pair_count,
        "resolved_branch_record_count": resolved_branch_record_count,
        "emitted_branch_record_count": emitted_count,
        "source_limited": source_limited,
        "status": status,
        "reason": reason,
    }


def _parse_path_evidence_limits(
    fields: dict[str, str],
    *,
    emitted_counts: Mapping[str, int],
) -> dict[str, Any]:
    limits: dict[str, dict[str, Any]] = {}
    source_limited = False
    for name in TIMING_PATH_EVIDENCE_LIMIT_NAMES:
        prefix = f"evidence_limit_{name}_"
        limit = _positive_int_field(fields, prefix + "limit")
        observed_count = _non_negative_int_field(fields, prefix + "observed_count")
        emitted_count = _non_negative_int_field(fields, prefix + "emitted_count")
        omitted_count = _non_negative_int_field(fields, prefix + "omitted_count")
        complete = _require_bool(fields, prefix + "complete")
        truncated_by_cap = _require_bool(fields, prefix + "truncated_by_cap")
        policy = _require_field(fields, prefix + "policy")
        reason = fields.get(prefix + "reason", "")
        actual_emitted = emitted_counts.get(name)
        if actual_emitted is None:
            raise VivadoTimingExportError(f"Unknown evidence limit block: {name}")
        if emitted_count != actual_emitted:
            raise VivadoTimingExportError(
                f"{name} emitted_count mismatch: metadata={emitted_count} "
                f"actual={actual_emitted}"
            )
        if emitted_count > limit:
            raise VivadoTimingExportError(
                f"{name} emitted_count {emitted_count} exceeds limit {limit}"
            )
        if observed_count < emitted_count:
            raise VivadoTimingExportError(
                f"{name} observed_count {observed_count} is less than emitted_count "
                f"{emitted_count}"
            )
        if omitted_count != observed_count - emitted_count:
            raise VivadoTimingExportError(
                f"{name} omitted_count mismatch: observed={observed_count} "
                f"emitted={emitted_count} omitted={omitted_count}"
            )
        expected_truncated = observed_count > emitted_count
        if truncated_by_cap != expected_truncated:
            raise VivadoTimingExportError(
                f"{name}.truncated_by_cap must be true exactly when observed_count "
                "exceeds emitted_count"
            )
        if complete != (not expected_truncated):
            raise VivadoTimingExportError(
                f"{name}.complete must be false when evidence is truncated"
            )
        if truncated_by_cap and not reason:
            raise VivadoTimingExportError(
                f"{name}.reason is required when evidence is truncated"
            )
        if not policy:
            raise VivadoTimingExportError(f"{name}.policy must be non-empty")
        source_limited = source_limited or truncated_by_cap
        limits[name] = {
            "limit": limit,
            "observed_count": observed_count,
            "emitted_count": emitted_count,
            "omitted_count": omitted_count,
            "complete": complete,
            "truncated_by_cap": truncated_by_cap,
            "policy": policy,
            "reason": reason,
        }
    notes: list[str] = []
    if source_limited:
        notes.append(
            "Some Vivado timing-path object evidence is capped; omitted objects are "
            "not negative evidence."
        )
    return {
        "source": "Vivado timing path export",
        "status": "source_limited" if source_limited else "complete",
        "source_limited": source_limited,
        "limits": limits,
        "notes": notes,
    }


def _verify_path_limits_match_header(
    paths: Sequence[VivadoCriticalPathRecord],
    expected_limits: Mapping[str, int],
) -> None:
    for path in paths:
        limits = path.evidence_limits.get("limits")
        if not isinstance(limits, Mapping):
            raise VivadoTimingExportError(
                f"Path rank {path.path_rank} evidence_limits.limits missing"
            )
        for name, expected_limit in expected_limits.items():
            entry = limits.get(name)
            if not isinstance(entry, Mapping):
                raise VivadoTimingExportError(
                    f"Path rank {path.path_rank} evidence limit {name} missing"
                )
            if _mapping_non_negative_int(entry, "limit") != expected_limit:
                raise VivadoTimingExportError(
                    f"Path rank {path.path_rank} {name} limit does not match "
                    "timing export header"
                )


def _verify_branch_extraction_budgets_match_header(
    paths: Sequence[VivadoCriticalPathRecord],
    *,
    branch_pair_scan_limit: int,
    segment_fallback_limit: int,
) -> None:
    for path in paths:
        branch_extraction = path.branch_extraction
        expected = {
            "branch_pair_scan_limit": branch_pair_scan_limit,
            "segment_fallback_limit": segment_fallback_limit,
        }
        for field_name, expected_value in expected.items():
            actual = branch_extraction.get(field_name)
            if actual != expected_value:
                raise VivadoTimingExportError(
                    f"Path rank {path.path_rank} branch_extraction.{field_name} "
                    "does not match timing export header"
                )


def _aggregate_path_evidence_limits(
    paths: Sequence[VivadoCriticalPathRecord],
) -> dict[str, Any]:
    source_limited = False
    limits: dict[str, dict[str, Any]] = {}
    for name in TIMING_PATH_EVIDENCE_LIMIT_NAMES:
        truncated = 0
        max_observed = 0
        max_emitted = 0
        configured_limit: int | None = None
        for path in paths:
            evidence_limits = path.evidence_limits.get("limits", {})
            if not isinstance(evidence_limits, Mapping):
                continue
            entry = evidence_limits.get(name)
            if not isinstance(entry, Mapping):
                continue
            limit = _mapping_non_negative_int(entry, "limit")
            observed_count = _mapping_non_negative_int(entry, "observed_count")
            emitted_count = _mapping_non_negative_int(entry, "emitted_count")
            configured_limit = limit if configured_limit is None else min(configured_limit, limit)
            max_observed = max(max_observed, observed_count)
            max_emitted = max(max_emitted, emitted_count)
            if entry.get("truncated_by_cap") is True:
                truncated += 1
        source_limited = source_limited or truncated > 0
        limits[name] = {
            "configured_limit": configured_limit,
            "paths_with_truncation": truncated,
            "max_observed_count": max_observed,
            "max_emitted_count": max_emitted,
        }
    branch_extraction = _aggregate_branch_extraction(paths)
    source_limited = source_limited or branch_extraction["source_limited"]
    return {
        "source": "Vivado timing path export",
        "paths_considered": len(paths),
        "source_limited": source_limited,
        "status": "source_limited" if source_limited else "complete",
        "limits": limits,
        "branch_extraction": branch_extraction,
        "notes": (
            [
                "Selector timing was aggregated from capped or budget-limited "
                "path-object samples; omitted pins, cells, or branches are not "
                "negative evidence."
            ]
            if source_limited
            else []
        ),
    }


def _aggregate_branch_extraction(
    paths: Sequence[VivadoCriticalPathRecord],
) -> dict[str, Any]:
    paths_with_branch_pair_budget = 0
    paths_with_segment_budget = 0
    paths_with_source_limited = 0
    total_unscanned_upper = 0
    total_segment_skipped = 0
    for path in paths:
        branch_extraction = path.branch_extraction
        unscanned_upper = _mapping_non_negative_int(
            branch_extraction,
            "unscanned_adjacent_pair_count_upper_bound",
        )
        segment_skipped = _mapping_non_negative_int(
            branch_extraction,
            "segment_fallback_skipped_by_budget",
        )
        if unscanned_upper > 0:
            paths_with_branch_pair_budget += 1
        if segment_skipped > 0:
            paths_with_segment_budget += 1
        if branch_extraction.get("source_limited") is True:
            paths_with_source_limited += 1
        total_unscanned_upper += unscanned_upper
        total_segment_skipped += segment_skipped
    return {
        "source": "Vivado timing path adjacent pin pairs",
        "paths_considered": len(paths),
        "source_limited": paths_with_source_limited > 0,
        "paths_with_branch_pair_scan_budget_reached": paths_with_branch_pair_budget,
        "paths_with_segment_fallback_budget_reached": paths_with_segment_budget,
        "paths_with_source_limited_branch_extraction": paths_with_source_limited,
        "total_unscanned_adjacent_pair_count_upper_bound": total_unscanned_upper,
        "total_segment_fallback_skipped_by_budget": total_segment_skipped,
    }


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


def _non_negative_int_field(fields: dict[str, str], key: str) -> int:
    result = _require_int(fields, key)
    if result < 0:
        raise VivadoTimingExportError(f"{key} must be non-negative")
    return result


def _positive_int_field(fields: dict[str, str], key: str) -> int:
    result = _require_int(fields, key)
    if result < 1:
        raise VivadoTimingExportError(f"{key} must be positive")
    return result


def _mapping_non_negative_int(mapping: Mapping[str, Any], key: str) -> int:
    value = mapping.get(key)
    if isinstance(value, bool) or value is None:
        raise VivadoTimingExportError(f"{key} must be a non-negative integer")
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise VivadoTimingExportError(
            f"{key} must be a non-negative integer"
        ) from exc
    if result < 0 or float(result) != float(value):
        raise VivadoTimingExportError(f"{key} must be a non-negative integer")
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


def _json_copy(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _json_copy(item) for key, item in value.items()}
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [_json_copy(item) for item in value]
    return value
