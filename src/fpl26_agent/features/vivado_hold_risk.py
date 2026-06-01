from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from fpl26_agent.features.path_group_creation import (
    EMIT_THROUGH_KIND_CELL,
    EMIT_THROUGH_KIND_NET,
    EMIT_THROUGH_KIND_PIN,
)
from fpl26_agent.sessions.vivado_session import tcl_list_word, tcl_word


GROUP_HOLD_RISK_SCHEMA_VERSION = "group_hold_risk_v1"
GROUP_HOLD_RISK_TCL_SCHEMA_VERSION = 1
GROUP_HOLD_RISK_RECORD = "FPL26_GROUP_HOLD_RISK"

_THROUGH_GETTER_BY_KIND = {
    EMIT_THROUGH_KIND_CELL: "get_cells",
    EMIT_THROUGH_KIND_NET: "get_nets",
    EMIT_THROUGH_KIND_PIN: "get_pins",
}


class GroupHoldRiskError(RuntimeError):
    """Raised when group hold-risk evidence cannot be queried or parsed."""


@dataclass(frozen=True)
class GroupHoldRiskPredicate:
    candidate_group_id: str
    generated_vivado_path_group_name: str
    target_clock: str
    from_set: tuple[str, ...]
    to_set: tuple[str, ...]
    emit_through: dict[str, str] | None
    no_through_fallback: bool
    group_width: int

    def __post_init__(self) -> None:
        _non_empty_string(self.candidate_group_id, "candidate_group_id")
        _non_empty_string(
            self.generated_vivado_path_group_name,
            "generated_vivado_path_group_name",
        )
        _non_empty_string(self.target_clock, "target_clock")
        _string_tuple(self.from_set, "from_set")
        _string_tuple(self.to_set, "to_set")
        if not isinstance(self.group_width, int) or isinstance(self.group_width, bool):
            raise GroupHoldRiskError("group_width must be an integer")
        if self.group_width != len(self.from_set) * len(self.to_set):
            raise GroupHoldRiskError("group_width must equal len(from_set) * len(to_set)")
        if not isinstance(self.no_through_fallback, bool):
            raise GroupHoldRiskError("no_through_fallback must be boolean")
        if self.no_through_fallback:
            if self.emit_through is not None:
                raise GroupHoldRiskError("fallback groups must not have emit_through")
        elif self.emit_through is None:
            raise GroupHoldRiskError("clustered groups require emit_through")
        if self.emit_through is not None:
            _validate_emit_through(self.emit_through)

    def predicate_payload(self) -> dict[str, Any]:
        return {
            "candidate_group_id": self.candidate_group_id,
            "generated_vivado_path_group_name": self.generated_vivado_path_group_name,
            "from_set": list(self.from_set),
            "to_set": list(self.to_set),
            "emit_through": None
            if self.emit_through is None
            else dict(self.emit_through),
            "no_through_fallback": self.no_through_fallback,
            "group_width": self.group_width,
        }

    def predicate_digest(self) -> str:
        payload = json.dumps(
            self.predicate_payload(),
            allow_nan=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()


@dataclass(frozen=True)
class GroupHoldRiskResult:
    hold_slack_min_ns: float
    queried_at_iteration: int
    query_mode: str
    candidate_group_id: str
    predicate_digest: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "hold_slack_min_ns": self.hold_slack_min_ns,
            "queried_at_iteration": self.queried_at_iteration,
            "query_mode": self.query_mode,
            "candidate_group_id": self.candidate_group_id,
            "predicate_digest": self.predicate_digest,
        }


def query_group_hold_risk(
    vivado_session: Any,
    predicate: GroupHoldRiskPredicate,
    *,
    queried_at_iteration: int,
) -> GroupHoldRiskResult:
    run_tcl = getattr(vivado_session, "run_tcl", None)
    if not callable(run_tcl):
        raise GroupHoldRiskError("vivado_session must provide run_tcl(...)")
    tcl = build_group_hold_risk_tcl(predicate)
    result = run_tcl(tcl, operation="group_hold_risk")
    line = _single_record_line(getattr(result, "stdout", ""))
    fields = _parse_status_fields(line)
    status = fields.get("status")
    if fields.get("schema_version") != str(GROUP_HOLD_RISK_TCL_SCHEMA_VERSION):
        raise GroupHoldRiskError(f"Malformed hold-risk record: {line}")
    if fields.get("candidate_group_id") != predicate.candidate_group_id:
        raise GroupHoldRiskError(f"Hold-risk record group mismatch: {line}")
    if status == "no_hold_path":
        raise GroupHoldRiskError(
            f"No hold timing path found for {predicate.candidate_group_id}"
        )
    if status != "ok":
        reason = fields.get("reason") or fields.get("step") or "unknown"
        message = fields.get("message") or line
        raise GroupHoldRiskError(
            f"Vivado hold-risk query failed for {predicate.candidate_group_id}: "
            f"{reason}: {message}"
        )
    try:
        hold_slack_min_ns = float(_required_field(fields, "hold_slack_min_ns"))
    except ValueError as exc:
        raise GroupHoldRiskError(f"Malformed hold-risk slack field: {line}") from exc
    return GroupHoldRiskResult(
        hold_slack_min_ns=hold_slack_min_ns,
        queried_at_iteration=queried_at_iteration,
        query_mode="finalized_generated_group_predicate",
        candidate_group_id=predicate.candidate_group_id,
        predicate_digest=predicate.predicate_digest(),
    )


def build_group_hold_risk_tcl(predicate: GroupHoldRiskPredicate) -> str:
    through_lines: list[str] = []
    through_option = ""
    if predicate.emit_through is not None:
        object_kind = predicate.emit_through["object_kind"]
        object_name = predicate.emit_through["object_name"]
        getter = _THROUGH_GETTER_BY_KIND[object_kind]
        through_lines = [
            f"set fpl26_hold_through_names {tcl_list_word((object_name,))}",
            f"set fpl26_hold_through_objs [{getter} -quiet $fpl26_hold_through_names]",
            "if {[llength $fpl26_hold_through_objs] != [llength $fpl26_hold_through_names]} {",
            "  fpl26_group_hold_risk_fail resolve_through through_resolution_count_mismatch",
            "}",
        ]
        through_option = " -through $fpl26_hold_through_objs"
    query = (
        "set fpl26_hold_paths [get_timing_paths -hold "
        "-from $fpl26_hold_from_objs "
        f"{through_option} "
        "-to $fpl26_hold_to_objs "
        "-max_paths 1 -nworst 1 -sort_by slack -no_report_unconstrained]"
    )
    return "\n".join(
        [
            _TCL_STATUS_HELPERS,
            f"set fpl26_hold_candidate_group_id {tcl_word(predicate.candidate_group_id)}",
            f"set fpl26_hold_group_name {tcl_word(predicate.generated_vivado_path_group_name)}",
            f"set fpl26_hold_from_names {tcl_list_word(predicate.from_set)}",
            f"set fpl26_hold_to_names {tcl_list_word(predicate.to_set)}",
            "set fpl26_hold_status ok",
            "set fpl26_hold_step complete",
            "set fpl26_hold_reason {}",
            "set fpl26_hold_message {}",
            "",
            "proc fpl26_group_hold_risk_fail {step reason} {",
            "  global fpl26_hold_status fpl26_hold_step fpl26_hold_reason",
            "  if {$fpl26_hold_status eq \"ok\"} {",
            "    set fpl26_hold_status error",
            "    set fpl26_hold_step $step",
            "    set fpl26_hold_reason $reason",
            "  }",
            "}",
            "",
            "set fpl26_hold_from_objs [get_pins -quiet $fpl26_hold_from_names]",
            "if {[llength $fpl26_hold_from_objs] != [llength $fpl26_hold_from_names]} {",
            "  fpl26_group_hold_risk_fail resolve_from from_resolution_count_mismatch",
            "}",
            "set fpl26_hold_to_objs [get_pins -quiet $fpl26_hold_to_names]",
            "if {[llength $fpl26_hold_to_objs] != [llength $fpl26_hold_to_names]} {",
            "  fpl26_group_hold_risk_fail resolve_to to_resolution_count_mismatch",
            "}",
            *through_lines,
            'if {$fpl26_hold_status eq "ok"} {',
            "  if {[catch {",
            f"    {query}",
            "  } fpl26_hold_message]} {",
            "    fpl26_group_hold_risk_fail get_timing_paths get_timing_paths_failed",
            "  } elseif {[llength $fpl26_hold_paths] < 1} {",
            "    set fpl26_hold_status no_hold_path",
            "    set fpl26_hold_step get_timing_paths",
            "    set fpl26_hold_reason no_hold_path",
            "  } else {",
            "    set fpl26_hold_path [lindex $fpl26_hold_paths 0]",
            "    set fpl26_hold_slack [get_property SLACK $fpl26_hold_path]",
            "    if {![string is double -strict $fpl26_hold_slack]} {",
            "      fpl26_group_hold_risk_fail get_property non_numeric_slack",
            "    }",
            "  }",
            "}",
            'if {$fpl26_hold_status eq "ok"} {',
            "  fpl26_hold_put_record FPL26_GROUP_HOLD_RISK [list \\",
            "    schema_version 1 status ok \\",
            "    query_mode finalized_generated_group_predicate \\",
            "    candidate_group_id $fpl26_hold_candidate_group_id \\",
            "    generated_vivado_path_group_name $fpl26_hold_group_name \\",
            "    hold_slack_min_ns [format %.6f $fpl26_hold_slack]]",
            "} else {",
            "  fpl26_hold_put_record FPL26_GROUP_HOLD_RISK [list \\",
            "    schema_version 1 status $fpl26_hold_status \\",
            "    query_mode finalized_generated_group_predicate \\",
            "    candidate_group_id $fpl26_hold_candidate_group_id \\",
            "    generated_vivado_path_group_name $fpl26_hold_group_name \\",
            "    step $fpl26_hold_step reason $fpl26_hold_reason \\",
            "    message $fpl26_hold_message]",
            "}",
        ]
    )


def _non_empty_string(value: object, field: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise GroupHoldRiskError(f"{field} must be a non-empty string")


def _string_tuple(value: object, field: str) -> None:
    if not isinstance(value, tuple) or not value:
        raise GroupHoldRiskError(f"{field} must be a non-empty tuple")
    if any(not isinstance(item, str) or not item.strip() for item in value):
        raise GroupHoldRiskError(f"{field} must contain non-empty strings")
    if len(set(value)) != len(value):
        raise GroupHoldRiskError(f"{field} must not contain duplicates")


def _validate_emit_through(value: Mapping[str, str]) -> None:
    object_kind = value.get("object_kind")
    object_name = value.get("object_name")
    if object_kind not in _THROUGH_GETTER_BY_KIND:
        raise GroupHoldRiskError(f"unsupported emit_through.object_kind: {object_kind!r}")
    _non_empty_string(object_name, "emit_through.object_name")


def _single_record_line(stdout: str) -> str:
    records = [
        line
        for line in stdout.splitlines()
        if line.startswith(f"{GROUP_HOLD_RISK_RECORD} ")
    ]
    if len(records) != 1:
        raise GroupHoldRiskError(
            f"Expected one {GROUP_HOLD_RISK_RECORD} record, found {len(records)}"
        )
    return records[0]


def _parse_status_fields(line: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for token in line.split()[1:]:
        if "=" not in token:
            raise GroupHoldRiskError(f"Malformed status token {token!r}")
        key, value = token.split("=", 1)
        if not key:
            raise GroupHoldRiskError(f"Malformed status line: {line}")
        fields[key] = _decode_status_value(value)
    return fields


def _required_field(fields: Mapping[str, str], key: str) -> str:
    value = fields.get(key)
    if value is None or value == "":
        raise GroupHoldRiskError(f"Missing hold-risk field: {key}")
    return value


def _decode_status_value(value: str) -> str:
    output: list[str] = []
    index = 0
    while index < len(value):
        if (
            value[index] == "%"
            and index + 2 < len(value)
            and all(char in "0123456789ABCDEFabcdef" for char in value[index + 1 : index + 3])
        ):
            output.append(chr(int(value[index + 1 : index + 3], 16)))
            index += 3
            continue
        output.append(value[index])
        index += 1
    return "".join(output)


_TCL_STATUS_HELPERS = r"""
proc fpl26_hold_status_value {value} {
    set output {}
    foreach char [split $value {}] {
        scan $char %c code
        if {
            ($code >= 48 && $code <= 57)
            || ($code >= 65 && $code <= 90)
            || ($code >= 97 && $code <= 122)
            || $char in {. _ - / :}
        } {
            append output $char
        } else {
            append output %[format %02X $code]
        }
    }
    return $output
}

proc fpl26_hold_put_record {record_name fields} {
    set parts [list $record_name]
    foreach {key value} $fields {
        lappend parts [format {%s=%s} $key [fpl26_hold_status_value $value]]
    }
    puts [join $parts { }]
}
""".strip()
