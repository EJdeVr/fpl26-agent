from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fpl26_agent.sessions.vivado_session import VivadoSession, tcl_word


VIVADO_CRITICAL_PATH_EXPORT_SCHEMA = "vivado_critical_paths_v1"
VIVADO_CRITICAL_PATH_SOURCE = "Vivado get_timing_paths"
TIMING_EXPORT_RECORD_PREFIX = "FPL26_FEATURE_TIMING_EXPORT"
TIMING_PATH_RECORD_PREFIX = "FPL26_FEATURE_TIMING_PATH"
TIMING_ERROR_RECORD_PREFIX = "FPL26_FEATURE_TIMING_ERROR"
TCL_RECORD_SCHEMA_VERSION = 1
DELAY_PERCENT_TOLERANCE = 0.05


class VivadoTimingExportError(RuntimeError):
    """Raised when the Vivado critical-path export is absent or malformed."""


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


def export_vivado_critical_paths(
    vivado_session: VivadoSession,
    target_clock: str,
    *,
    max_paths: int = 200,
    nworst: int = 10,
) -> VivadoCriticalPathExport:
    if not isinstance(target_clock, str) or not target_clock.strip():
        raise VivadoTimingExportError("target_clock must be a non-empty string")
    if not isinstance(max_paths, int) or isinstance(max_paths, bool) or max_paths < 1:
        raise VivadoTimingExportError("max_paths must be a positive integer")
    if not isinstance(nworst, int) or isinstance(nworst, bool) or nworst < 1:
        raise VivadoTimingExportError("nworst must be a positive integer")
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
