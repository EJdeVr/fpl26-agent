from __future__ import annotations

from dataclasses import dataclass

from fpl26_agent.utils.timing_math import contest_fmax_mhz


CONTEST_CLOCK_PREFIX = "FPL26_CONTEST_CLOCK"
CONTEST_PATH_PREFIX = "FPL26_CONTEST_PATH"
CONTEST_DIVERSE_PATHS_PREFIX = "FPL26_CONTEST_DIVERSE_PATHS"


@dataclass(frozen=True)
class ContestClockMetrics:
    clock_name: str
    period_ns: float
    wns_ns: float
    fmax_mhz: float
    path_group: str | None = None


@dataclass(frozen=True)
class ContestCriticalPath:
    path_index: int
    slack_ns: float
    requirement_ns: float
    datapath_delay_ns: float
    net_delay_ns: float
    logic_delay_ns: float
    logic_levels: int
    group: str
    startpoint_pin: str
    endpoint_pin: str
    pins: tuple[str, ...]
    cells: tuple[str, ...]
    nets: tuple[str, ...]
    net_source_pins: tuple[str, ...]
    net_sink_pins: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "path_index": self.path_index,
            "slack_ns": self.slack_ns,
            "requirement_ns": self.requirement_ns,
            "datapath_delay_ns": self.datapath_delay_ns,
            "net_delay_ns": self.net_delay_ns,
            "logic_delay_ns": self.logic_delay_ns,
            "logic_levels": self.logic_levels,
            "group": self.group,
            "startpoint_pin": self.startpoint_pin,
            "endpoint_pin": self.endpoint_pin,
            "pins": list(self.pins),
            "cells": list(self.cells),
            "nets": list(self.nets),
            "net_source_pins": list(self.net_source_pins),
            "net_sink_pins": list(self.net_sink_pins),
        }


@dataclass(frozen=True)
class ContestCriticalPathDiversityEvidence:
    schema_version: int
    requested: int
    raw_limit: int
    nworst_limit: int
    raw_seed_count: int
    mandatory_count: int
    seed_count: int
    family_count: int
    family_pin_count: int
    family_path_query_limit: int
    family_path_query_count: int
    combined_candidate_count: int
    emitted_count: int
    duplicate_skipped_count: int
    duplicate_group_count: int
    max_duplicate_group_size: int
    dominant_duplicate_startpoint: str | None
    dominant_duplicate_endpoint: str | None
    dominant_duplicate_first_branch: tuple[str, ...]
    dominant_duplicate_slack_min_ns: float | None
    dominant_duplicate_slack_max_ns: float | None
    sort_by_group: bool
    family_sampled_large: int
    family_skipped_unresolved: int
    family_max_pins: int
    large_family_sample_limit: int
    policy: str

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": self.schema_version,
            "requested": self.requested,
            "raw_limit": self.raw_limit,
            "nworst_limit": self.nworst_limit,
            "raw_seed_count": self.raw_seed_count,
            "mandatory_count": self.mandatory_count,
            "seed_count": self.seed_count,
            "family_count": self.family_count,
            "family_pin_count": self.family_pin_count,
            "family_path_query_limit": self.family_path_query_limit,
            "family_path_query_count": self.family_path_query_count,
            "combined_candidate_count": self.combined_candidate_count,
            "emitted_count": self.emitted_count,
            "duplicate_skipped_count": self.duplicate_skipped_count,
            "duplicate_group_count": self.duplicate_group_count,
            "max_duplicate_group_size": self.max_duplicate_group_size,
            "dominant_duplicate_startpoint": self.dominant_duplicate_startpoint,
            "dominant_duplicate_endpoint": self.dominant_duplicate_endpoint,
            "dominant_duplicate_first_branch": list(self.dominant_duplicate_first_branch),
            "dominant_duplicate_slack_min_ns": self.dominant_duplicate_slack_min_ns,
            "dominant_duplicate_slack_max_ns": self.dominant_duplicate_slack_max_ns,
            "sort_by_group": self.sort_by_group,
            "family_sampled_large": self.family_sampled_large,
            "family_skipped_unresolved": self.family_skipped_unresolved,
            "family_max_pins": self.family_max_pins,
            "large_family_sample_limit": self.large_family_sample_limit,
            "policy": self.policy,
        }


def parse_contest_clock_output(output: str) -> ContestClockMetrics:
    for line in output.splitlines():
        if line.startswith(CONTEST_CLOCK_PREFIX):
            fields = parse_key_value_line(line, CONTEST_CLOCK_PREFIX)
            clock_name = require_field(fields, "clock_name")
            period_ns = require_float(fields, "period_ns")
            wns_ns = require_float(fields, "wns_ns")
            fmax_mhz = require_float(fields, "fmax_mhz")
            expected_fmax = contest_fmax_mhz(period_ns, wns_ns)
            # Tcl reports the authoritative values, while Python recomputes the
            # contest formula as a guard against parser or helper drift.
            if abs(fmax_mhz - expected_fmax) > 0.001:
                raise ValueError(
                    "Contest-clock Fmax mismatch: "
                    f"reported={fmax_mhz} expected={expected_fmax}"
                )
            return ContestClockMetrics(
                clock_name=clock_name,
                period_ns=period_ns,
                wns_ns=wns_ns,
                fmax_mhz=fmax_mhz,
                path_group=fields.get("path_group") or None,
            )
    raise ValueError(f"Missing {CONTEST_CLOCK_PREFIX} line")


def parse_contest_critical_paths_output(output: str) -> tuple[ContestCriticalPath, ...]:
    paths: list[ContestCriticalPath] = []
    for line in output.splitlines():
        if not line.startswith(CONTEST_PATH_PREFIX):
            continue
        fields = parse_key_value_line(line, CONTEST_PATH_PREFIX)
        nets = parse_name_list(require_field(fields, "nets"))
        net_source_pins = parse_name_list(require_field(fields, "net_source_pins"))
        net_sink_pins = parse_name_list(require_field(fields, "net_sink_pins"))
        if len(net_source_pins) != len(nets) or len(net_sink_pins) != len(nets):
            raise ValueError(
                "Contest critical path branch pin fields must align with nets: "
                f"nets={len(nets)} net_source_pins={len(net_source_pins)} "
                f"net_sink_pins={len(net_sink_pins)}"
            )
        if any(not pin for pin in net_source_pins) or any(not pin for pin in net_sink_pins):
            raise ValueError("Contest critical path branch pin fields must not contain empty names")
        paths.append(
            ContestCriticalPath(
                path_index=require_int(fields, "index"),
                slack_ns=require_float(fields, "slack_ns"),
                requirement_ns=require_float(fields, "requirement_ns"),
                datapath_delay_ns=require_float(fields, "datapath_delay_ns"),
                net_delay_ns=require_float(fields, "net_delay_ns"),
                logic_delay_ns=require_float(fields, "logic_delay_ns"),
                logic_levels=require_int(fields, "logic_levels"),
                group=require_field(fields, "group"),
                startpoint_pin=parse_single_name(require_field(fields, "startpoint_pin"), "startpoint_pin"),
                endpoint_pin=parse_single_name(require_field(fields, "endpoint_pin"), "endpoint_pin"),
                pins=parse_name_list(require_field(fields, "pins")),
                cells=parse_name_list(require_field(fields, "cells")),
                nets=nets,
                net_source_pins=net_source_pins,
                net_sink_pins=net_sink_pins,
            )
        )
    if not paths:
        raise ValueError(f"Missing {CONTEST_PATH_PREFIX} lines")
    return tuple(paths)


def parse_contest_critical_path_diversity_output(
    output: str,
) -> ContestCriticalPathDiversityEvidence | None:
    for line in output.splitlines():
        if not line.startswith(CONTEST_DIVERSE_PATHS_PREFIX):
            continue
        fields = parse_key_value_line(line, CONTEST_DIVERSE_PATHS_PREFIX)
        max_duplicate_group_size = optional_int(fields, "max_duplicate_group_size", 0)
        duplicate_group_count = optional_int(fields, "duplicate_group_count", 0)
        has_duplicate_group = duplicate_group_count > 0 and max_duplicate_group_size > 0
        return ContestCriticalPathDiversityEvidence(
            schema_version=optional_int(fields, "schema_version", 1),
            requested=optional_int(fields, "requested", 0),
            raw_limit=optional_int(fields, "raw_limit", 0),
            nworst_limit=optional_int(fields, "nworst_limit", 0),
            raw_seed_count=optional_int(fields, "raw_seed_count", 0),
            mandatory_count=optional_int(fields, "mandatory_count", 0),
            seed_count=optional_int(fields, "seed_count", 0),
            family_count=optional_int(fields, "family_count", 0),
            family_pin_count=optional_int(fields, "family_pin_count", 0),
            family_path_query_limit=optional_int(fields, "family_path_query_limit", 0),
            family_path_query_count=optional_int(fields, "family_path_query_count", 0),
            combined_candidate_count=optional_int(fields, "combined_candidate_count", 0),
            emitted_count=optional_int(fields, "emitted_count", 0),
            duplicate_skipped_count=optional_int(fields, "duplicate_skipped_count", 0),
            duplicate_group_count=duplicate_group_count,
            max_duplicate_group_size=max_duplicate_group_size,
            dominant_duplicate_startpoint=optional_single_name(
                fields,
                "dominant_duplicate_startpoint",
            )
            if has_duplicate_group
            else None,
            dominant_duplicate_endpoint=optional_single_name(
                fields,
                "dominant_duplicate_endpoint",
            )
            if has_duplicate_group
            else None,
            dominant_duplicate_first_branch=parse_name_list(
                fields.get("dominant_duplicate_first_branch", "-")
            )
            if has_duplicate_group
            else (),
            dominant_duplicate_slack_min_ns=optional_float(
                fields,
                "dominant_duplicate_slack_min_ns",
            )
            if has_duplicate_group
            else None,
            dominant_duplicate_slack_max_ns=optional_float(
                fields,
                "dominant_duplicate_slack_max_ns",
            )
            if has_duplicate_group
            else None,
            sort_by_group=optional_int(fields, "sort_by_group", 0) != 0,
            family_sampled_large=optional_int(fields, "family_sampled_large", 0),
            family_skipped_unresolved=optional_int(fields, "family_skipped_unresolved", 0),
            family_max_pins=optional_int(fields, "family_max_pins", 0),
            large_family_sample_limit=optional_int(fields, "large_family_sample_limit", 0),
            policy=fields.get("policy", ""),
        )
    return None


def parse_key_value_line(line: str, prefix: str) -> dict[str, str]:
    parts = line.strip().split()
    if not parts or parts[0] != prefix:
        raise ValueError(f"Expected prefix {prefix!r}: {line!r}")
    fields: dict[str, str] = {}
    for part in parts[1:]:
        if "=" not in part:
            raise ValueError(f"Malformed key=value token {part!r} in {line!r}")
        key, value = part.split("=", 1)
        if not key:
            raise ValueError(f"Empty key in {line!r}")
        fields[key] = value
    return fields


def require_field(fields: dict[str, str], key: str) -> str:
    value = fields.get(key)
    if value is None or value == "":
        raise ValueError(f"Missing required field: {key}")
    return value


def require_float(fields: dict[str, str], key: str) -> float:
    try:
        return float(require_field(fields, key))
    except ValueError as exc:
        raise ValueError(f"Invalid float field {key!r}: {fields.get(key)!r}") from exc


def require_int(fields: dict[str, str], key: str) -> int:
    try:
        return int(require_field(fields, key))
    except ValueError as exc:
        raise ValueError(f"Invalid integer field {key!r}: {fields.get(key)!r}") from exc


def optional_float(fields: dict[str, str], key: str) -> float | None:
    value = fields.get(key)
    if value is None or value in ("", "-"):
        return None
    try:
        return float(value)
    except ValueError as exc:
        raise ValueError(f"Invalid float field {key!r}: {value!r}") from exc


def optional_int(fields: dict[str, str], key: str, default: int) -> int:
    value = fields.get(key)
    if value is None or value in ("", "-"):
        return default
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"Invalid integer field {key!r}: {value!r}") from exc


def parse_name_list(value: str) -> tuple[str, ...]:
    if value == "-":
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


def parse_single_name(value: str, field_name: str) -> str:
    names = parse_name_list(value)
    if len(names) != 1:
        raise ValueError(f"Expected exactly one escaped name in field {field_name!r}: {value!r}")
    return names[0]


def optional_single_name(fields: dict[str, str], key: str) -> str | None:
    value = fields.get(key)
    if value is None or value in ("", "-"):
        return None
    return parse_single_name(value, key)
