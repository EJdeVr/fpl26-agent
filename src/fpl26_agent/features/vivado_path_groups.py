from __future__ import annotations

from copy import deepcopy
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fpl26_agent.feature_extraction_limits import validate_feature_extraction_limit
from fpl26_agent.features.contracts import (
    CANDIDATE_GROUP_ID_PREFIX,
    CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION,
    SELECTOR_HASH_HEX_CHARS,
    candidate_group_id_for_selector,
)
from fpl26_agent.sessions.vivado_session import VivadoSession, tcl_list_word, tcl_word


VIVADO_PATH_GROUP_VALIDATION_SCHEMA = "vivado_path_group_validation_v1"
VIVADO_PATH_GROUP_VALIDATION_SOURCE = "Vivado group_path + report_timing -group"
VIVADO_PATH_GROUP_CLEANUP_STRATEGY = "group_path_default"
PATH_GROUP_EXPORT_RECORD_PREFIX = "FPL26_FEATURE_PATH_GROUP_EXPORT"
PATH_GROUP_VALIDATION_RECORD_PREFIX = "FPL26_FEATURE_PATH_GROUP_VALIDATION"
TCL_RECORD_SCHEMA_VERSION = 1

_CANDIDATE_GROUP_ID_RE = re.compile(
    rf"^{re.escape(CANDIDATE_GROUP_ID_PREFIX)}[0-9a-f]{{{SELECTOR_HASH_HEX_CHARS}}}$"
)


class VivadoPathGroupValidationError(RuntimeError):
    """Raised when generated Vivado path-group validation fails."""


@dataclass(frozen=True)
class _PathGroupInput:
    candidate_group_id: str
    generated_vivado_path_group_name: str
    contains_current_absolute_worst_path: bool
    selector: dict[str, Any]
    generated_group_path_tcl: str


@dataclass(frozen=True)
class VivadoPathGroupValidationResult:
    candidate_group_id: str
    generated_vivado_path_group_name: str
    generated_group_path_tcl: str
    actual_group_path_from_pin: str | None
    used_timing_startpoint_fallback: bool
    status: str
    created: bool
    get_path_groups_exact_count: int
    report_timing_group_succeeded: bool
    report_timing_path_count: int | None
    worst_slack_ns: float | None
    cleanup_succeeded: bool
    post_cleanup_exact_count: int | None
    post_cleanup_path_count: int | None
    diagnostics: tuple[dict[str, str], ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "candidate_group_id": self.candidate_group_id,
            "generated_vivado_path_group_name": self.generated_vivado_path_group_name,
            "generated_group_path_tcl": self.generated_group_path_tcl,
            "actual_group_path_from_pin": self.actual_group_path_from_pin,
            "used_timing_startpoint_fallback": self.used_timing_startpoint_fallback,
            "status": self.status,
            "created": self.created,
            "get_path_groups_exact_count": self.get_path_groups_exact_count,
            "report_timing_group_succeeded": self.report_timing_group_succeeded,
            "report_timing_path_count": self.report_timing_path_count,
            "worst_slack_ns": self.worst_slack_ns,
            "cleanup_succeeded": self.cleanup_succeeded,
            "post_cleanup_exact_count": self.post_cleanup_exact_count,
            "post_cleanup_path_count": self.post_cleanup_path_count,
            "diagnostics": list(self.diagnostics),
        }


@dataclass(frozen=True)
class VivadoPathGroupValidationExport:
    target_clock: str
    max_paths_requested: int
    nworst_requested: int
    results: tuple[VivadoPathGroupValidationResult, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": VIVADO_PATH_GROUP_VALIDATION_SCHEMA,
            "source": VIVADO_PATH_GROUP_VALIDATION_SOURCE,
            "target_clock": self.target_clock,
            "report_timing_query": {
                "max_paths_requested": self.max_paths_requested,
                "nworst_requested": self.nworst_requested,
            },
            "cleanup_strategy": VIVADO_PATH_GROUP_CLEANUP_STRATEGY,
            "groups": [result.to_dict() for result in self.results],
        }


def build_group_path_tcl(
    selector: Mapping[str, Any],
    group_name: str,
    *,
    from_pin: str | None = None,
) -> str:
    _validate_candidate_group_id(group_name, "group_name")
    selector_payload = _selector_payload(selector)
    # Vivado group_path -from accepts timing startpoints; register Q data pins
    # remain in the selector identity but are not always valid group startpoints.
    group_from_pin = from_pin or selector_payload["timing_startpoint_pin"]
    if not isinstance(group_from_pin, str) or not group_from_pin.strip():
        raise VivadoPathGroupValidationError("from_pin must be a non-empty string")
    through_pins = selector_payload["through_data_pins"]
    endpoint_pins = selector_payload["timing_endpoint_pins"]

    parts = [
        "group_path",
        "-name",
        group_name,
        "-from",
        _get_pins_expr((group_from_pin.strip(),)),
    ]
    for through_pin in through_pins:
        parts.extend(("-through", _get_pins_expr((through_pin,))))
    parts.extend(("-to", _get_pins_expr(endpoint_pins)))
    return " ".join(parts)


def validate_vivado_path_groups(
    vivado_session: VivadoSession,
    candidate_path_group_snapshot: Mapping[str, Any],
    *,
    max_paths: int = 20,
    nworst: int = 20,
) -> VivadoPathGroupValidationExport:
    max_paths = validate_feature_extraction_limit(
        max_paths,
        "path_group_validation_max_paths",
        exception_type=VivadoPathGroupValidationError,
    )
    nworst = validate_feature_extraction_limit(
        nworst,
        "path_group_validation_nworst",
        exception_type=VivadoPathGroupValidationError,
    )
    target_clock, path_group_inputs = _path_group_inputs_from_snapshot(
        candidate_path_group_snapshot
    )
    if not path_group_inputs:
        return VivadoPathGroupValidationExport(
            target_clock=target_clock,
            max_paths_requested=max_paths,
            nworst_requested=nworst,
            results=(),
        )

    tcl_path = Path(vivado_session.project_root) / "tcl" / "feature_extraction.tcl"
    calls = [
        f"source {tcl_word(tcl_path)}",
        (
            "fpl26_begin_generated_path_group_validation "
            f"{tcl_word(target_clock)} {max_paths} {nworst} "
            f"{len(path_group_inputs)}"
        ),
    ]
    for item in path_group_inputs:
        selector = item.selector
        calls.append(
            "fpl26_validate_generated_path_group "
            f"{tcl_word(target_clock)} "
            f"{tcl_word(item.candidate_group_id)} "
            f"{tcl_word(item.generated_vivado_path_group_name)} "
            f"{tcl_word(str(selector['timing_startpoint_pin']))} "
            f"{tcl_word(str(selector['first_data_source_pin']))} "
            f"{tcl_list_word(tuple(str(pin) for pin in selector['through_data_pins']))} "
            f"{tcl_list_word(tuple(str(pin) for pin in selector['timing_endpoint_pins']))} "
            f"{max_paths} {nworst}"
        )
    output = vivado_session.run_tcl(
        "\n".join(calls),
        operation="validate_vivado_path_groups",
    ).stdout
    return parse_vivado_path_group_validation_output(
        output,
        target_clock=target_clock,
        path_group_inputs=path_group_inputs,
        max_paths=max_paths,
        nworst=nworst,
    )


def parse_vivado_path_group_validation_output(
    output: str,
    *,
    target_clock: str,
    path_group_inputs: Sequence[_PathGroupInput],
    max_paths: int,
    nworst: int,
) -> VivadoPathGroupValidationExport:
    header: dict[str, str] | None = None
    records: dict[str, dict[str, str]] = {}
    for line in output.splitlines():
        if line.startswith(PATH_GROUP_EXPORT_RECORD_PREFIX + " "):
            if header is not None:
                raise VivadoPathGroupValidationError(
                    "Duplicate generated path-group validation header"
                )
            header = _parse_status_line(line, PATH_GROUP_EXPORT_RECORD_PREFIX)
            continue
        if line.startswith(PATH_GROUP_VALIDATION_RECORD_PREFIX + " "):
            fields = _parse_status_line(line, PATH_GROUP_VALIDATION_RECORD_PREFIX)
            candidate_group_id = _require_field(fields, "candidate_group_id")
            if candidate_group_id in records:
                raise VivadoPathGroupValidationError(
                    f"Duplicate path-group validation record for {candidate_group_id}"
                )
            records[candidate_group_id] = fields

    if header is None:
        raise VivadoPathGroupValidationError(
            f"Missing {PATH_GROUP_EXPORT_RECORD_PREFIX} record in Vivado output"
        )
    _validate_header(
        header,
        target_clock=target_clock,
        group_count=len(path_group_inputs),
        max_paths=max_paths,
        nworst=nworst,
    )

    results: list[VivadoPathGroupValidationResult] = []
    for item in path_group_inputs:
        fields = records.get(item.candidate_group_id)
        if fields is None:
            results.append(_missing_result(item))
            continue
        results.append(
            _parse_group_record(
                fields,
                path_group_input=item,
                target_clock=target_clock,
                max_paths=max_paths,
                nworst=nworst,
            )
        )
    return VivadoPathGroupValidationExport(
        target_clock=target_clock,
        max_paths_requested=max_paths,
        nworst_requested=nworst,
        results=tuple(results),
    )


def apply_path_group_validation_to_snapshot(
    snapshot: Mapping[str, Any],
    validation_export: VivadoPathGroupValidationExport | Mapping[str, Any],
) -> dict[str, Any]:
    if not isinstance(snapshot, Mapping):
        raise VivadoPathGroupValidationError("snapshot must be an object")
    if snapshot.get("schema_version") != CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION:
        raise VivadoPathGroupValidationError(
            "snapshot schema_version must be "
            f"{CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION!r}"
        )
    target_clock = _mapping_string(snapshot, "target_clock")
    validation_payload = (
        validation_export.to_dict()
        if isinstance(validation_export, VivadoPathGroupValidationExport)
        else validation_export
    )
    if not isinstance(validation_payload, Mapping):
        raise VivadoPathGroupValidationError("validation_export must be an object")
    if validation_payload.get("target_clock") != target_clock:
        raise VivadoPathGroupValidationError("path-group validation target mismatch")

    result_by_group_id = _validation_results_by_group_id(validation_payload)
    current_most_critical_group_id = snapshot.get("current_most_critical_group_id")
    if current_most_critical_group_id is not None:
        current_most_critical_group_id = _non_empty_string(
            current_most_critical_group_id,
            "current_most_critical_group_id",
        )
    groups = snapshot.get("candidate_path_groups")
    if not isinstance(groups, Sequence) or isinstance(groups, (str, bytes, bytearray)):
        raise VivadoPathGroupValidationError("candidate_path_groups must be a list")

    updated_groups: list[dict[str, Any]] = []
    for index, group in enumerate(groups):
        if not isinstance(group, Mapping):
            raise VivadoPathGroupValidationError(
                f"candidate_path_groups[{index}] must be an object"
            )
        group_payload = deepcopy(dict(group))
        candidate_group_id = _mapping_string(group_payload, "candidate_group_id")
        result = result_by_group_id.get(candidate_group_id)
        if result is None:
            raise VivadoPathGroupValidationError(
                f"Missing path-group validation result for {candidate_group_id}"
            )
        selector = group_payload.get("selector")
        if not isinstance(selector, dict):
            raise VivadoPathGroupValidationError(
                f"candidate_path_groups[{index}].selector must be an object"
            )
        is_current = candidate_group_id == current_most_critical_group_id
        status = _mapping_string(result, "status")
        cleanup_succeeded = _mapping_bool(result, "cleanup_succeeded")
        report_succeeded = _mapping_bool(result, "report_timing_group_succeeded")
        created = _mapping_bool(result, "created")
        path_count = result.get("report_timing_path_count")
        if path_count is not None:
            path_count = _mapping_optional_int(result, "report_timing_path_count")
        failed_current = (
            is_current
            and (
                status != "ok"
                or not created
                or not report_succeeded
                or path_count is None
                or path_count < 1
            )
        )
        if failed_current:
            raise VivadoPathGroupValidationError(
                "Current most-critical candidate group failed path-group validation: "
                f"{candidate_group_id}"
            )
        if not cleanup_succeeded:
            raise VivadoPathGroupValidationError(
                f"Generated path-group cleanup failed for {candidate_group_id}"
            )
        path_group_ready = (
            status == "ok"
            and created
            and report_succeeded
            and isinstance(path_count, int)
            and not isinstance(path_count, bool)
            and path_count > 0
            and cleanup_succeeded
        )
        selector["generated_group_path_tcl"] = (
            _mapping_string(result, "generated_group_path_tcl")
            if path_group_ready
            else None
        )
        selector["path_group_validation"] = _path_group_validation_summary(
            result,
            collected=True,
        )
        updated_groups.append(group_payload)

    result_snapshot = deepcopy(dict(snapshot))
    result_snapshot["candidate_path_groups"] = updated_groups
    return result_snapshot


def _path_group_validation_summary(
    result: Mapping[str, Any],
    *,
    collected: bool,
) -> dict[str, Any]:
    diagnostics = result.get("diagnostics", [])
    if not isinstance(diagnostics, Sequence) or isinstance(
        diagnostics,
        (str, bytes, bytearray),
    ):
        diagnostics = []
    return {
        "collected": bool(collected),
        "status": result.get("status"),
        "created": result.get("created"),
        "report_timing_group_succeeded": result.get(
            "report_timing_group_succeeded"
        ),
        "report_timing_path_count": result.get("report_timing_path_count"),
        "cleanup_succeeded": result.get("cleanup_succeeded"),
        "actual_group_path_from_pin": result.get("actual_group_path_from_pin"),
        "used_timing_startpoint_fallback": result.get(
            "used_timing_startpoint_fallback"
        ),
        "diagnostics": [deepcopy(dict(item)) for item in diagnostics if isinstance(item, Mapping)],
    }


def _path_group_inputs_from_snapshot(
    snapshot: Mapping[str, Any],
) -> tuple[str, tuple[_PathGroupInput, ...]]:
    if snapshot.get("schema_version") != CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION:
        raise VivadoPathGroupValidationError(
            "candidate path group snapshot schema mismatch"
        )
    target_clock = _mapping_string(snapshot, "target_clock")
    groups = snapshot.get("candidate_path_groups")
    if not isinstance(groups, Sequence) or isinstance(groups, (str, bytes, bytearray)):
        raise VivadoPathGroupValidationError("candidate_path_groups must be a list")
    result: list[_PathGroupInput] = []
    for index, group in enumerate(groups):
        if not isinstance(group, Mapping):
            raise VivadoPathGroupValidationError(
                f"candidate_path_groups[{index}] must be an object"
            )
        candidate_group_id = _mapping_string(group, "candidate_group_id")
        _validate_candidate_group_id(candidate_group_id, "candidate_group_id")
        generated_name = _mapping_string(group, "generated_vivado_path_group_name")
        if generated_name != candidate_group_id:
            raise VivadoPathGroupValidationError(
                "generated_vivado_path_group_name must equal candidate_group_id for "
                f"{candidate_group_id}"
            )
        selector = group.get("selector")
        if not isinstance(selector, Mapping):
            raise VivadoPathGroupValidationError(
                f"candidate_path_groups[{index}].selector must be an object"
            )
        selector_payload = _selector_payload(selector)
        if selector_payload["target_clock"] != target_clock:
            raise VivadoPathGroupValidationError(
                f"selector target_clock mismatch for {candidate_group_id}"
            )
        expected_id = candidate_group_id_for_selector(selector_payload)
        if expected_id != candidate_group_id:
            raise VivadoPathGroupValidationError(
                f"candidate_group_id is not derived from canonical selector JSON: "
                f"{candidate_group_id} != {expected_id}"
            )
        hash_prefix = selector.get("canonical_selector_json_sha256_prefix")
        if hash_prefix is not None and hash_prefix != candidate_group_id.removeprefix(
            CANDIDATE_GROUP_ID_PREFIX
        ):
            raise VivadoPathGroupValidationError(
                f"selector hash prefix mismatch for {candidate_group_id}"
            )
        result.append(
            _PathGroupInput(
                candidate_group_id=candidate_group_id,
                generated_vivado_path_group_name=generated_name,
                contains_current_absolute_worst_path=bool(
                    group.get("contains_current_absolute_worst_path")
                ),
                selector=selector_payload,
                generated_group_path_tcl=build_group_path_tcl(
                    selector_payload,
                    generated_name,
                ),
            )
        )
    return target_clock, tuple(result)


def _selector_payload(selector: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "selector_schema_version": _mapping_string(
            selector,
            "selector_schema_version",
        ),
        "target_clock": _mapping_string(selector, "target_clock"),
        "group_kind": _mapping_string(selector, "group_kind"),
        "selector_policy": _mapping_string(selector, "selector_policy"),
        "timing_startpoint_pin": _mapping_string(selector, "timing_startpoint_pin"),
        "first_data_source_pin": _mapping_string(selector, "first_data_source_pin"),
        "through_data_pins": _mapping_string_list(selector, "through_data_pins"),
        "timing_endpoint_pins": _mapping_string_list(
            selector,
            "timing_endpoint_pins",
        ),
    }


def _get_pins_expr(pins: Sequence[str]) -> str:
    if not pins:
        raise VivadoPathGroupValidationError("get_pins expression requires pins")
    if len(pins) == 1:
        return (
            "[fpl26_feature_resolve_exact_pin "
            f"{tcl_word('generated_group_path_pin')} {tcl_word(pins[0])}]"
        )
    return (
        "[fpl26_feature_resolve_exact_pin_list "
        f"{tcl_word('generated_group_path_pins')} {tcl_list_word(tuple(pins))} 1]"
    )


def _validate_header(
    fields: Mapping[str, str],
    *,
    target_clock: str,
    group_count: int,
    max_paths: int,
    nworst: int,
) -> None:
    schema_version = _require_int(fields, "schema_version")
    if schema_version != TCL_RECORD_SCHEMA_VERSION:
        raise VivadoPathGroupValidationError(
            f"Unexpected path-group validation schema_version: {schema_version}"
        )
    if _require_field(fields, "status") != "ok":
        raise VivadoPathGroupValidationError(
            "Generated path-group validation header was not ok"
        )
    if _require_field(fields, "source") != VIVADO_PATH_GROUP_VALIDATION_SOURCE:
        raise VivadoPathGroupValidationError(
            "Generated path-group validation source drift"
        )
    if _require_field(fields, "target_clock") != target_clock:
        raise VivadoPathGroupValidationError(
            "Generated path-group validation target_clock mismatch"
        )
    if _require_int(fields, "group_count") != group_count:
        raise VivadoPathGroupValidationError(
            "Generated path-group validation group_count mismatch"
        )
    if _require_int(fields, "max_paths_requested") != max_paths:
        raise VivadoPathGroupValidationError(
            "Generated path-group validation max_paths mismatch"
        )
    if _require_int(fields, "nworst_requested") != nworst:
        raise VivadoPathGroupValidationError(
            "Generated path-group validation nworst mismatch"
        )
    if _require_field(fields, "cleanup_strategy") != VIVADO_PATH_GROUP_CLEANUP_STRATEGY:
        raise VivadoPathGroupValidationError(
            "Generated path-group validation cleanup strategy mismatch"
        )


def _parse_group_record(
    fields: Mapping[str, str],
    *,
    path_group_input: _PathGroupInput,
    target_clock: str,
    max_paths: int,
    nworst: int,
) -> VivadoPathGroupValidationResult:
    schema_version = _require_int(fields, "schema_version")
    if schema_version != TCL_RECORD_SCHEMA_VERSION:
        raise VivadoPathGroupValidationError(
            f"Unexpected path-group record schema_version: {schema_version}"
        )
    candidate_group_id = _require_field(fields, "candidate_group_id")
    if candidate_group_id != path_group_input.candidate_group_id:
        raise VivadoPathGroupValidationError("path-group record ID mismatch")
    generated_name = _require_field(fields, "generated_vivado_path_group_name")
    if generated_name != path_group_input.generated_vivado_path_group_name:
        raise VivadoPathGroupValidationError(
            f"path-group generated name drift for {candidate_group_id}"
        )
    if _require_field(fields, "target_clock") != target_clock:
        raise VivadoPathGroupValidationError(
            f"path-group target_clock mismatch for {candidate_group_id}"
        )
    if _require_field(fields, "source") != VIVADO_PATH_GROUP_VALIDATION_SOURCE:
        raise VivadoPathGroupValidationError(
            f"path-group source drift for {candidate_group_id}"
        )
    if _require_field(fields, "cleanup_strategy") != VIVADO_PATH_GROUP_CLEANUP_STRATEGY:
        raise VivadoPathGroupValidationError(
            f"path-group cleanup strategy drift for {candidate_group_id}"
        )
    if _require_int(fields, "max_paths_requested") != max_paths:
        raise VivadoPathGroupValidationError(
            f"path-group max_paths mismatch for {candidate_group_id}"
        )
    if _require_int(fields, "nworst_requested") != nworst:
        raise VivadoPathGroupValidationError(
            f"path-group nworst mismatch for {candidate_group_id}"
        )
    status = _require_field(fields, "status")
    if status not in ("ok", "error"):
        raise VivadoPathGroupValidationError(
            f"Unexpected path-group validation status {status!r}"
        )
    diagnostics = ()
    if status != "ok":
        diagnostics = (
            {
                "step": fields.get("step", "unknown"),
                "reason": fields.get("reason", "path_group_validation_failed"),
                "message": fields.get("message", ""),
            },
        )
    actual_from_pin = fields.get("actual_group_path_from_pin")
    if actual_from_pin == "":
        actual_from_pin = None
    used_timing_startpoint_fallback = _require_bool(
        fields,
        "used_timing_startpoint_fallback",
    )
    generated_group_path_tcl = path_group_input.generated_group_path_tcl
    if actual_from_pin is not None:
        generated_group_path_tcl = build_group_path_tcl(
            path_group_input.selector,
            path_group_input.generated_vivado_path_group_name,
            from_pin=actual_from_pin,
        )
    if used_timing_startpoint_fallback:
        diagnostics = (
            *diagnostics,
            {
                "step": "create_path_group",
                "reason": "used_timing_startpoint_fallback",
                "message": (
                    "Vivado rejected first_data_source_pin as a group_path "
                    "-from startpoint; timing_startpoint_pin was used instead."
                ),
            },
        )
    return VivadoPathGroupValidationResult(
        candidate_group_id=candidate_group_id,
        generated_vivado_path_group_name=generated_name,
        generated_group_path_tcl=generated_group_path_tcl,
        actual_group_path_from_pin=actual_from_pin,
        used_timing_startpoint_fallback=used_timing_startpoint_fallback,
        status="ok" if status == "ok" else "failed",
        created=_require_bool(fields, "created"),
        get_path_groups_exact_count=_require_int(fields, "get_path_groups_exact_count"),
        report_timing_group_succeeded=_require_bool(
            fields,
            "report_timing_group_succeeded",
        ),
        report_timing_path_count=_optional_int(fields, "report_timing_path_count"),
        worst_slack_ns=_optional_float(fields, "worst_slack_ns"),
        cleanup_succeeded=_require_bool(fields, "cleanup_succeeded"),
        post_cleanup_exact_count=_optional_int(fields, "post_cleanup_exact_count"),
        post_cleanup_path_count=_optional_int(fields, "post_cleanup_path_count"),
        diagnostics=diagnostics,
    )


def _missing_result(path_group_input: _PathGroupInput) -> VivadoPathGroupValidationResult:
    return VivadoPathGroupValidationResult(
        candidate_group_id=path_group_input.candidate_group_id,
        generated_vivado_path_group_name=(
            path_group_input.generated_vivado_path_group_name
        ),
        generated_group_path_tcl=path_group_input.generated_group_path_tcl,
        actual_group_path_from_pin=None,
        used_timing_startpoint_fallback=False,
        status="failed",
        created=False,
        get_path_groups_exact_count=0,
        report_timing_group_succeeded=False,
        report_timing_path_count=None,
        worst_slack_ns=None,
        cleanup_succeeded=True,
        post_cleanup_exact_count=None,
        post_cleanup_path_count=None,
        diagnostics=(
            {
                "step": "parse_vivado_output",
                "reason": "path_group_validation_record_missing",
                "message": "Vivado did not emit a path-group validation record.",
            },
        ),
    )


def _validation_results_by_group_id(
    validation_payload: Mapping[str, Any],
) -> dict[str, Mapping[str, Any]]:
    groups = validation_payload.get("groups")
    if not isinstance(groups, Sequence) or isinstance(groups, (str, bytes, bytearray)):
        raise VivadoPathGroupValidationError("path-group validation groups must be a list")
    result: dict[str, Mapping[str, Any]] = {}
    for index, group in enumerate(groups):
        if not isinstance(group, Mapping):
            raise VivadoPathGroupValidationError(
                f"path-group validation groups[{index}] must be an object"
            )
        candidate_group_id = _mapping_string(group, "candidate_group_id")
        if candidate_group_id in result:
            raise VivadoPathGroupValidationError(
                f"Duplicate path-group validation result for {candidate_group_id}"
            )
        result[candidate_group_id] = group
    return result


def _parse_status_line(line: str, prefix: str) -> dict[str, str]:
    parts = line.strip().split()
    if not parts or parts[0] != prefix:
        raise VivadoPathGroupValidationError(f"Expected prefix {prefix!r}: {line!r}")
    fields: dict[str, str] = {}
    for token in parts[1:]:
        if "=" not in token:
            raise VivadoPathGroupValidationError(f"Malformed token {token!r}")
        key, encoded_value = token.split("=", 1)
        if not key:
            raise VivadoPathGroupValidationError(f"Empty key in line: {line!r}")
        if key in fields:
            raise VivadoPathGroupValidationError(
                f"Duplicate key {key!r} in line: {line!r}"
            )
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
            raise VivadoPathGroupValidationError(
                f"Malformed percent escape in value: {value!r}"
            )
        hex_text = value[index + 1 : index + 3]
        try:
            decoded.append(chr(int(hex_text, 16)))
        except ValueError as exc:
            raise VivadoPathGroupValidationError(
                f"Malformed percent escape %{hex_text} in value: {value!r}"
            ) from exc
        index += 3
    return "".join(decoded)


def _require_field(fields: Mapping[str, str], key: str) -> str:
    value = fields.get(key)
    if value is None or value == "":
        raise VivadoPathGroupValidationError(f"Missing required field: {key}")
    return value


def _require_int(fields: Mapping[str, str], key: str) -> int:
    value = _require_field(fields, key)
    try:
        return int(value)
    except ValueError as exc:
        raise VivadoPathGroupValidationError(
            f"Invalid integer field {key!r}: {value!r}"
        ) from exc


def _optional_int(fields: Mapping[str, str], key: str) -> int | None:
    value = fields.get(key)
    if value is None or value in ("", "-"):
        return None
    try:
        return int(value)
    except ValueError as exc:
        raise VivadoPathGroupValidationError(
            f"Invalid integer field {key!r}: {value!r}"
        ) from exc


def _require_bool(fields: Mapping[str, str], key: str) -> bool:
    value = _require_field(fields, key).lower()
    if value == "true":
        return True
    if value == "false":
        return False
    raise VivadoPathGroupValidationError(
        f"Invalid boolean field {key!r}: {fields.get(key)!r}"
    )


def _optional_float(fields: Mapping[str, str], key: str) -> float | None:
    value = fields.get(key)
    if value is None or value in ("", "-"):
        return None
    try:
        result = float(value)
    except ValueError as exc:
        raise VivadoPathGroupValidationError(
            f"Invalid float field {key!r}: {value!r}"
        ) from exc
    if not math.isfinite(result):
        raise VivadoPathGroupValidationError(
            f"Non-finite float field {key!r}: {value!r}"
        )
    return result


def _mapping_string(mapping: Mapping[str, Any], key: str) -> str:
    value = mapping.get(key)
    if not isinstance(value, str) or not value.strip():
        raise VivadoPathGroupValidationError(f"{key} must be a non-empty string")
    return value.strip()


def _mapping_bool(mapping: Mapping[str, Any], key: str) -> bool:
    value = mapping.get(key)
    if not isinstance(value, bool):
        raise VivadoPathGroupValidationError(f"{key} must be a boolean")
    return value


def _mapping_optional_int(mapping: Mapping[str, Any], key: str) -> int | None:
    value = mapping.get(key)
    if value is None:
        return None
    if isinstance(value, bool):
        raise VivadoPathGroupValidationError(f"{key} must be an integer or null")
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise VivadoPathGroupValidationError(
            f"{key} must be an integer or null"
        ) from exc
    if float(result) != float(value):
        raise VivadoPathGroupValidationError(f"{key} must be an integer or null")
    return result


def _mapping_string_list(mapping: Mapping[str, Any], key: str) -> list[str]:
    value = mapping.get(key)
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise VivadoPathGroupValidationError(f"{key} must be a list of strings")
    result: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item.strip():
            raise VivadoPathGroupValidationError(
                f"{key}[{index}] must be a non-empty string"
            )
        result.append(item.strip())
    if key == "timing_endpoint_pins" and not result:
        raise VivadoPathGroupValidationError("timing_endpoint_pins must not be empty")
    if key == "timing_endpoint_pins" and len(set(result)) != len(result):
        raise VivadoPathGroupValidationError(
            "timing_endpoint_pins must not contain duplicates"
        )
    return result


def _non_empty_string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise VivadoPathGroupValidationError(f"{field} must be a non-empty string")
    return value.strip()


def _validate_candidate_group_id(value: str, field: str) -> None:
    if not isinstance(value, str) or _CANDIDATE_GROUP_ID_RE.fullmatch(value) is None:
        raise VivadoPathGroupValidationError(
            f"{field} must match stable candidate group ID format"
        )
