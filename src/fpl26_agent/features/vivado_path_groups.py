from __future__ import annotations

from copy import deepcopy
import json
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
from fpl26_agent.features.path_group_creation import (
    EMIT_THROUGH_KIND_CELL,
    EMIT_THROUGH_KIND_NET,
    EMIT_THROUGH_KIND_PIN,
    GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
    GROUP_KIND_EXACT_SEED_BOUNDARY,
    MAX_GROUP_WIDTH,
)
from fpl26_agent.sessions.vivado_session import VivadoSession, tcl_list_word, tcl_word


VIVADO_PATH_GROUP_VALIDATION_SCHEMA = "vivado_path_group_validation_v1"
VIVADO_PATH_GROUP_VALIDATION_SOURCE = "Vivado group_path + report_timing -group"
VIVADO_PATH_GROUP_CLEANUP_STRATEGY = "group_path_default"
PATH_GROUP_EXPORT_RECORD_PREFIX = "FPL26_FEATURE_PATH_GROUP_EXPORT"
PATH_GROUP_VALIDATION_RECORD_PREFIX = "FPL26_FEATURE_PATH_GROUP_VALIDATION"
TCL_RECORD_SCHEMA_VERSION = 1
GENERATED_PATH_GROUP_TCL_SCHEMA = "path_group_generated_tcl_v1"
GENERATED_PATH_GROUP_TCL_ARTIFACT = "path_group_generated_tcl.json"
GENERATED_PATH_GROUP_TCL_SOURCE = "Prompt 7 generated path-group Tcl renderer"
GENERATED_PATH_GROUP_RESOLUTION_SCHEMA = "path_group_tcl_resolution_v1"
GENERATED_PATH_GROUP_RESOLUTION_ARTIFACT = "path_group_tcl_resolution.json"
GENERATED_PATH_GROUP_RESOLUTION_SOURCE = (
    "Vivado generated path-group Tcl cheap resolution"
)
GENERATED_PATH_GROUP_RESOLUTION_HEADER_PREFIX = (
    "FPL26_FEATURE_GENERATED_PATH_GROUP_RESOLUTION"
)
GENERATED_PATH_GROUP_RESOLUTION_RECORD_PREFIX = (
    "FPL26_FEATURE_GENERATED_PATH_GROUP_RECORD"
)

_CLUSTERED_GROUP_KINDS = {GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER}
_GROUP_KINDS = {
    GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
    GROUP_KIND_EXACT_SEED_BOUNDARY,
}
_EMIT_THROUGH_KINDS = {
    EMIT_THROUGH_KIND_NET,
    EMIT_THROUGH_KIND_PIN,
    EMIT_THROUGH_KIND_CELL,
}
_GETTER_BY_THROUGH_KIND = {
    EMIT_THROUGH_KIND_NET: "get_nets",
    EMIT_THROUGH_KIND_PIN: "get_pins",
    EMIT_THROUGH_KIND_CELL: "get_cells",
}
_SAFE_TCL_VARIABLE_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

_CANDIDATE_GROUP_ID_RE = re.compile(
    rf"^{re.escape(CANDIDATE_GROUP_ID_PREFIX)}[0-9a-f]{{{SELECTOR_HASH_HEX_CHARS}}}$"
)


class VivadoPathGroupValidationError(RuntimeError):
    """Raised when generated Vivado path-group validation fails."""


class GeneratedPathGroupTclError(RuntimeError):
    """Raised when new path-group Tcl rendering or cheap resolution fails."""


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


@dataclass(frozen=True)
class GeneratedPathGroupTcl:
    group_name: str
    group_kind: str
    generated_tcl_text: str
    from_set: tuple[str, ...]
    to_set: tuple[str, ...]
    emit_through: dict[str, str] | None
    no_through_fallback: bool
    group_width: int
    max_group_width: int
    covered_seed_path_ids: tuple[str, ...]
    covered_seed_paths: tuple[dict[str, Any], ...]
    predicate_duplicate_key: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "group_name": self.group_name,
            "group_kind": self.group_kind,
            "generated_tcl_text": self.generated_tcl_text,
            "from_set": list(self.from_set),
            "to_set": list(self.to_set),
            "emit_through": deepcopy(self.emit_through),
            "no_through_fallback": self.no_through_fallback,
            "group_width": self.group_width,
            "max_group_width": self.max_group_width,
            "covered_seed_path_ids": list(self.covered_seed_path_ids),
            "covered_seed_paths": [deepcopy(path) for path in self.covered_seed_paths],
            "predicate_duplicate_key": deepcopy(self.predicate_duplicate_key),
        }


@dataclass(frozen=True)
class GeneratedPathGroupTclExport:
    groups: tuple[GeneratedPathGroupTcl, ...]
    source_group_schema: str | None = None
    target_clock: str | None = None

    @property
    def group_count(self) -> int:
        return len(self.groups)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": GENERATED_PATH_GROUP_TCL_SCHEMA,
            "status": "ok",
            "source": GENERATED_PATH_GROUP_TCL_SOURCE,
            "source_group_schema": self.source_group_schema,
            "target_clock": self.target_clock,
            "group_count": self.group_count,
            "groups": [group.to_dict() for group in self.groups],
        }


@dataclass(frozen=True)
class GeneratedPathGroupResolutionRecord:
    group_name: str
    group_kind: str
    status: str
    no_through_fallback: bool
    from_count: int
    to_count: int
    through_count: int
    through_kind: str | None
    through_name: str | None
    group_width: int
    max_group_width: int
    duplicate_predicate: bool
    reason: str | None = None
    message: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "group_name": self.group_name,
            "group_kind": self.group_kind,
            "status": self.status,
            "no_through_fallback": self.no_through_fallback,
            "from_count": self.from_count,
            "to_count": self.to_count,
            "through_count": self.through_count,
            "through_kind": self.through_kind,
            "through_name": self.through_name,
            "group_width": self.group_width,
            "max_group_width": self.max_group_width,
            "duplicate_predicate": self.duplicate_predicate,
            "reason": self.reason,
            "message": self.message,
        }


@dataclass(frozen=True)
class GeneratedPathGroupResolutionExport:
    generated_tcl_export: GeneratedPathGroupTclExport
    records: tuple[GeneratedPathGroupResolutionRecord, ...]
    max_group_width: int
    status: str = "ok"

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": GENERATED_PATH_GROUP_RESOLUTION_SCHEMA,
            "status": self.status,
            "source": GENERATED_PATH_GROUP_RESOLUTION_SOURCE,
            "group_count": len(self.records),
            "max_group_width": self.max_group_width,
            "groups": [record.to_dict() for record in self.records],
            "generated_tcl": self.generated_tcl_export.to_dict(),
        }


def build_group_path_tcl(
    selector: Mapping[str, Any],
    group_name: str,
    *,
    from_pin: str | None = None,
) -> str:
    _validate_candidate_group_id(group_name, "group_name")
    selector_payload = _selector_payload(selector)
    # Vivado group_path -from uses Vivado timing startpoints. Data source pins
    # remain physical evidence and are not valid selector startpoints here.
    group_from_pin = from_pin or selector_payload["timing_startpoint_pin"]
    if not isinstance(group_from_pin, str) or not group_from_pin.strip():
        raise VivadoPathGroupValidationError("from_pin must be a non-empty string")
    endpoint_pins = selector_payload["timing_endpoint_pins"]

    parts = [
        "group_path",
        "-name",
        group_name,
        "-from",
        _get_pins_expr((group_from_pin.strip(),)),
    ]
    parts.extend(("-to", _get_pins_expr(endpoint_pins)))
    return " ".join(parts)


def render_generated_path_group_tcl(group: Mapping[str, Any]) -> GeneratedPathGroupTcl:
    group_name = _generated_group_name(group)
    _validate_safe_tcl_variable_name(group_name, "group_name")
    group_kind = _generated_group_one_of(
        group.get("group_kind"),
        _GROUP_KINDS,
        "group_kind",
    )
    no_through_fallback = _generated_group_bool(group, "no_through_fallback")
    from_set = tuple(
        sorted(_generated_group_string_list(group, "from_set", require_non_empty=True))
    )
    to_set = tuple(
        sorted(_generated_group_string_list(group, "to_set", require_non_empty=True))
    )
    group_width = _generated_group_nonnegative_int(group.get("group_width"), "group_width")
    max_group_width = _generated_group_positive_int(
        group.get("max_group_width", MAX_GROUP_WIDTH),
        "max_group_width",
    )
    if group_width != len(from_set) * len(to_set):
        raise GeneratedPathGroupTclError(
            "group_width must equal len(from_set) * len(to_set)"
        )
    if group_width > max_group_width:
        raise GeneratedPathGroupTclError("group_width exceeds max_group_width")
    covered_seed_path_ids = tuple(
        _generated_group_string_list(
            group,
            "covered_seed_path_ids",
            require_non_empty=True,
        )
    )
    covered_seed_paths = _covered_seed_paths_for_generated_group(
        group,
        covered_seed_path_ids=covered_seed_path_ids,
        from_set=from_set,
        to_set=to_set,
    )

    emit_through = _generated_group_emit_through(group)
    if group_kind in _CLUSTERED_GROUP_KINDS:
        if no_through_fallback:
            raise GeneratedPathGroupTclError(
                "clustered groups cannot be no_through_fallback"
            )
        if emit_through is None:
            raise GeneratedPathGroupTclError("clustered groups require emit_through")
    elif group_kind == GROUP_KIND_EXACT_SEED_BOUNDARY:
        if not no_through_fallback:
            raise GeneratedPathGroupTclError(
                "exact seed-boundary groups require no_through_fallback"
            )
        if emit_through is not None:
            raise GeneratedPathGroupTclError(
                "exact seed-boundary groups must not have emit_through"
            )
        if len(covered_seed_path_ids) != 1:
            raise GeneratedPathGroupTclError(
                "exact seed-boundary groups must cover exactly one seed path"
            )
    else:
        raise GeneratedPathGroupTclError(f"unsupported group_kind: {group_kind}")

    generated_tcl_text = _render_generated_path_group_tcl_text(
        group_name=group_name,
        group_kind=group_kind,
        from_set=from_set,
        to_set=to_set,
        emit_through=emit_through,
    )
    return GeneratedPathGroupTcl(
        group_name=group_name,
        group_kind=group_kind,
        generated_tcl_text=generated_tcl_text,
        from_set=from_set,
        to_set=to_set,
        emit_through=emit_through,
        no_through_fallback=no_through_fallback,
        group_width=group_width,
        max_group_width=max_group_width,
        covered_seed_path_ids=covered_seed_path_ids,
        covered_seed_paths=covered_seed_paths,
        predicate_duplicate_key=_generated_path_group_duplicate_key(
            group_kind=group_kind,
            covered_seed_path_ids=covered_seed_path_ids,
            from_set=from_set,
            to_set=to_set,
            emit_through=emit_through,
            no_through_fallback=no_through_fallback,
        ),
    )


def render_generated_path_groups_tcl(
    path_group_artifact: Mapping[str, Any] | Any,
) -> GeneratedPathGroupTclExport:
    payload = _generated_artifact_payload(path_group_artifact)
    if payload.get("schema_version") == GENERATED_PATH_GROUP_TCL_SCHEMA:
        return _generated_tcl_export_payload(payload)
    groups_value = payload.get("groups")
    if not isinstance(groups_value, Sequence) or isinstance(
        groups_value,
        (str, bytes, bytearray),
    ):
        raise GeneratedPathGroupTclError("path-group artifact groups must be a list")
    groups: list[GeneratedPathGroupTcl] = []
    seen_group_names: set[str] = set()
    seen_duplicate_keys: set[str] = set()
    for index, group_value in enumerate(groups_value):
        if not isinstance(group_value, Mapping):
            raise GeneratedPathGroupTclError(f"groups[{index}] must be an object")
        group = render_generated_path_group_tcl(group_value)
        if group.group_name in seen_group_names:
            raise GeneratedPathGroupTclError(
                f"duplicate generated group name: {group.group_name}"
            )
        seen_group_names.add(group.group_name)
        duplicate_key = _stable_json(group.predicate_duplicate_key)
        if duplicate_key in seen_duplicate_keys:
            raise GeneratedPathGroupTclError("duplicate generated path-group predicate")
        seen_duplicate_keys.add(duplicate_key)
        groups.append(group)
    return GeneratedPathGroupTclExport(
        groups=tuple(groups),
        source_group_schema=(
            payload.get("schema_version")
            if isinstance(payload.get("schema_version"), str)
            else None
        ),
        target_clock=(
            payload.get("target_clock")
            if isinstance(payload.get("target_clock"), str)
            else None
        ),
    )


def cheap_resolve_generated_path_groups(
    vivado_session: VivadoSession,
    generated_tcl_export: GeneratedPathGroupTclExport | Mapping[str, Any] | Any,
) -> GeneratedPathGroupResolutionExport:
    tcl_export = _generated_tcl_export_payload(generated_tcl_export)
    if not tcl_export.groups:
        return GeneratedPathGroupResolutionExport(
            generated_tcl_export=tcl_export,
            records=(),
            max_group_width=MAX_GROUP_WIDTH,
        )
    max_group_width = max(group.max_group_width for group in tcl_export.groups)
    tcl_path = Path(vivado_session.project_root) / "tcl" / "feature_extraction.tcl"
    group_requests = " ".join(
        _generated_resolution_tcl_request(group) for group in tcl_export.groups
    )
    calls = [
        f"source {tcl_word(tcl_path)}",
        (
            "fpl26_resolve_generated_path_group_tcl "
            f"{max_group_width} [list {group_requests}]"
        ),
    ]
    output = vivado_session.run_tcl(
        "\n".join(calls),
        operation="resolve_generated_path_group_tcl",
    ).stdout
    result = parse_generated_path_group_resolution_output(
        output,
        generated_tcl_export=tcl_export,
        max_group_width=max_group_width,
    )
    if result.status != "ok":
        raise GeneratedPathGroupTclError(
            "generated path-group Tcl cheap resolution failed"
        )
    return result


def parse_generated_path_group_resolution_output(
    output: str,
    *,
    generated_tcl_export: GeneratedPathGroupTclExport | Mapping[str, Any] | Any,
    max_group_width: int | None = None,
) -> GeneratedPathGroupResolutionExport:
    tcl_export = _generated_tcl_export_payload(generated_tcl_export)
    max_group_width = (
        max((group.max_group_width for group in tcl_export.groups), default=MAX_GROUP_WIDTH)
        if max_group_width is None
        else _generated_group_positive_int(max_group_width, "max_group_width")
    )
    header: dict[str, str] | None = None
    records_by_name: dict[str, dict[str, str]] = {}
    for line in output.splitlines():
        if line.startswith(GENERATED_PATH_GROUP_RESOLUTION_HEADER_PREFIX + " "):
            if header is not None:
                raise GeneratedPathGroupTclError(
                    "Duplicate generated path-group resolution header"
                )
            header = _parse_generated_status_line(
                line,
                GENERATED_PATH_GROUP_RESOLUTION_HEADER_PREFIX,
            )
            continue
        if line.startswith(GENERATED_PATH_GROUP_RESOLUTION_RECORD_PREFIX + " "):
            fields = _parse_generated_status_line(
                line,
                GENERATED_PATH_GROUP_RESOLUTION_RECORD_PREFIX,
            )
            group_name = _generated_require_field(fields, "group_name")
            if group_name in records_by_name:
                raise GeneratedPathGroupTclError(
                    f"Duplicate generated path-group resolution record for {group_name}"
                )
            records_by_name[group_name] = fields

    if header is None:
        raise GeneratedPathGroupTclError(
            f"Missing {GENERATED_PATH_GROUP_RESOLUTION_HEADER_PREFIX} record"
        )
    _validate_generated_resolution_header(
        header,
        group_count=tcl_export.group_count,
        max_group_width=max_group_width,
    )
    if len(records_by_name) != tcl_export.group_count:
        raise GeneratedPathGroupTclError(
            "generated path-group resolution record count mismatch"
        )

    records: list[GeneratedPathGroupResolutionRecord] = []
    expected_by_name = {group.group_name: group for group in tcl_export.groups}
    for group in tcl_export.groups:
        fields = records_by_name.get(group.group_name)
        if fields is None:
            raise GeneratedPathGroupTclError(
                f"Missing generated path-group resolution record for {group.group_name}"
            )
        records.append(_parse_generated_resolution_record(fields, expected_group=group))
    status = "ok" if all(record.status == "ok" for record in records) else "failed"
    if set(records_by_name) != set(expected_by_name):
        unexpected = sorted(set(records_by_name) - set(expected_by_name))
        raise GeneratedPathGroupTclError(
            "unexpected generated path-group resolution records: "
            + ", ".join(unexpected)
        )
    return GeneratedPathGroupResolutionExport(
        generated_tcl_export=tcl_export,
        records=tuple(records),
        max_group_width=max_group_width,
        status=status,
    )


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
    group_kind = _mapping_string(selector, "group_kind")
    if group_kind != "exact_startpoint_to_endpoint":
        raise VivadoPathGroupValidationError(
            "selector.group_kind must be 'exact_startpoint_to_endpoint'"
        )
    through_data_pins = _mapping_string_list(selector, "through_data_pins")
    if through_data_pins:
        raise VivadoPathGroupValidationError("selector.through_data_pins must be empty")
    return {
        "selector_schema_version": _mapping_string(
            selector,
            "selector_schema_version",
        ),
        "target_clock": _mapping_string(selector, "target_clock"),
        "group_kind": group_kind,
        "selector_policy": _mapping_string(selector, "selector_policy"),
        "timing_startpoint_pin": _mapping_string(selector, "timing_startpoint_pin"),
        "first_data_source_pin": _mapping_string(selector, "first_data_source_pin"),
        "through_data_pins": through_data_pins,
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


def _render_generated_path_group_tcl_text(
    *,
    group_name: str,
    group_kind: str,
    from_set: Sequence[str],
    to_set: Sequence[str],
    emit_through: Mapping[str, str] | None,
) -> str:
    from_var = f"{group_name}_FROM"
    to_var = f"{group_name}_TO"
    lines = [
        f"set {from_var} [get_pins -quiet {tcl_list_word(tuple(from_set))}]",
        f"set {to_var} [get_pins -quiet {tcl_list_word(tuple(to_set))}]",
    ]
    if group_kind in _CLUSTERED_GROUP_KINDS:
        if emit_through is None:
            raise GeneratedPathGroupTclError("clustered group missing emit_through")
        through_kind = emit_through["object_kind"]
        through_var = f"{group_name}_THROUGH"
        lines.append(
            f"set {through_var} "
            f"[{_GETTER_BY_THROUGH_KIND[through_kind]} -quiet "
            f"{tcl_list_word((emit_through['object_name'],))}]"
        )
        lines.extend(
            [
                f"group_path -name {tcl_word(group_name)} \\",
                f"  -from    ${{{from_var}}} \\",
                f"  -through ${{{through_var}}} \\",
                f"  -to      ${{{to_var}}}",
            ]
        )
    else:
        lines.extend(
            [
                f"group_path -name {tcl_word(group_name)} \\",
                f"  -from ${{{from_var}}} \\",
                f"  -to   ${{{to_var}}}",
            ]
        )
    return "\n".join(lines)


def _generated_resolution_tcl_request(group: GeneratedPathGroupTcl) -> str:
    through_kind = "" if group.emit_through is None else group.emit_through["object_kind"]
    through_name = "" if group.emit_through is None else group.emit_through["object_name"]
    return (
        "[list "
        f"{tcl_word(group.group_name)} "
        f"{tcl_word(group.group_kind)} "
        f"{tcl_word('true' if group.no_through_fallback else 'false')} "
        f"{tcl_list_word(group.from_set)} "
        f"{tcl_list_word(group.to_set)} "
        f"{tcl_word(through_kind)} "
        f"{tcl_word(through_name)} "
        f"{group.group_width} "
        f"{group.max_group_width} "
        f"{tcl_list_word(group.covered_seed_path_ids)}"
        "]"
    )


def _generated_path_group_duplicate_key(
    *,
    group_kind: str,
    covered_seed_path_ids: Sequence[str],
    from_set: Sequence[str],
    to_set: Sequence[str],
    emit_through: Mapping[str, str] | None,
    no_through_fallback: bool,
) -> dict[str, Any]:
    return {
        "group_kind": group_kind,
        "covered_seed_path_ids": sorted(covered_seed_path_ids),
        "from_set": sorted(from_set),
        "to_set": sorted(to_set),
        "emit_through_object_kind": (
            None if emit_through is None else emit_through["object_kind"]
        ),
        "emit_through_object_name": (
            None if emit_through is None else emit_through["object_name"]
        ),
        "no_through_fallback": no_through_fallback,
    }


def _generated_artifact_payload(value: Mapping[str, Any] | Any) -> Mapping[str, Any]:
    if hasattr(value, "to_dict") and callable(value.to_dict):
        value = value.to_dict()
    if not isinstance(value, Mapping):
        raise GeneratedPathGroupTclError("path-group artifact must be an object")
    return value


def _generated_tcl_export_payload(
    value: GeneratedPathGroupTclExport | Mapping[str, Any] | Any,
) -> GeneratedPathGroupTclExport:
    if isinstance(value, GeneratedPathGroupTclExport):
        return value
    payload = _generated_artifact_payload(value)
    if payload.get("schema_version") != GENERATED_PATH_GROUP_TCL_SCHEMA:
        return render_generated_path_groups_tcl(payload)
    groups_value = payload.get("groups")
    if not isinstance(groups_value, Sequence) or isinstance(
        groups_value,
        (str, bytes, bytearray),
    ):
        raise GeneratedPathGroupTclError("generated Tcl export groups must be a list")
    groups = tuple(
        _generated_tcl_group_from_payload(_generated_mapping(group, f"groups[{index}]"))
        for index, group in enumerate(groups_value)
    )
    return GeneratedPathGroupTclExport(
        groups=groups,
        source_group_schema=(
            payload.get("source_group_schema")
            if isinstance(payload.get("source_group_schema"), str)
            else None
        ),
        target_clock=(
            payload.get("target_clock")
            if isinstance(payload.get("target_clock"), str)
            else None
        ),
    )


def _generated_tcl_group_from_payload(
    group_payload: Mapping[str, Any],
) -> GeneratedPathGroupTcl:
    group = render_generated_path_group_tcl(group_payload)
    generated_tcl_text = _generated_group_string(group_payload, "generated_tcl_text")
    if generated_tcl_text != group.generated_tcl_text:
        raise GeneratedPathGroupTclError(
            "generated_tcl_text does not match deterministic rendering"
        )
    return GeneratedPathGroupTcl(
        group_name=group.group_name,
        group_kind=group.group_kind,
        generated_tcl_text=generated_tcl_text,
        from_set=group.from_set,
        to_set=group.to_set,
        emit_through=group.emit_through,
        no_through_fallback=group.no_through_fallback,
        group_width=group.group_width,
        max_group_width=group.max_group_width,
        covered_seed_path_ids=group.covered_seed_path_ids,
        covered_seed_paths=group.covered_seed_paths,
        predicate_duplicate_key=group.predicate_duplicate_key,
    )


def _generated_group_name(group: Mapping[str, Any]) -> str:
    for key in ("group_name", "generated_group_name", "predicate_group_name"):
        value = group.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    raise GeneratedPathGroupTclError("group_name must be a non-empty string")


def _generated_group_emit_through(group: Mapping[str, Any]) -> dict[str, str] | None:
    value = group.get("emit_through")
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise GeneratedPathGroupTclError("emit_through must be an object or null")
    object_kind = _generated_group_one_of(
        value.get("object_kind"),
        _EMIT_THROUGH_KINDS,
        "emit_through.object_kind",
    )
    object_name = _generated_group_string(value, "object_name")
    return {
        "object_kind": object_kind,
        "object_name": object_name,
        "resolver_kind": _GETTER_BY_THROUGH_KIND[object_kind],
    }


def _covered_seed_paths_for_generated_group(
    group: Mapping[str, Any],
    *,
    covered_seed_path_ids: Sequence[str],
    from_set: Sequence[str],
    to_set: Sequence[str],
) -> tuple[dict[str, Any], ...]:
    covered_paths = group.get("covered_seed_paths")
    if not isinstance(covered_paths, Sequence) or isinstance(
        covered_paths,
        (str, bytes, bytearray),
    ):
        raise GeneratedPathGroupTclError("covered_seed_paths must be a list")
    starts: list[str] = []
    ends: list[str] = []
    path_ids: list[str] = []
    normalized_paths: list[dict[str, Any]] = []
    for index, path_value in enumerate(covered_paths):
        path = _generated_mapping(path_value, f"covered_seed_paths[{index}]")
        normalized_paths.append(dict(path))
        path_ids.append(_generated_group_string(path, "path_id"))
        starts.append(_generated_group_string(path, "startpoint"))
        ends.append(_generated_group_string(path, "endpoint"))
    if tuple(path_ids) != tuple(covered_seed_path_ids):
        raise GeneratedPathGroupTclError(
            "covered_seed_path_ids must match covered_seed_paths path_id values"
        )
    if sorted(set(starts)) != list(from_set):
        raise GeneratedPathGroupTclError(
            "from_set must equal covered seed-path startpoints"
        )
    if sorted(set(ends)) != list(to_set):
        raise GeneratedPathGroupTclError(
            "to_set must equal covered seed-path endpoints"
        )
    return tuple(deepcopy(normalized_paths))


def _validate_safe_tcl_variable_name(value: str, field: str) -> None:
    if _SAFE_TCL_VARIABLE_RE.fullmatch(value) is None:
        raise GeneratedPathGroupTclError(f"{field} is not a safe Tcl variable name")


def _validate_generated_resolution_header(
    fields: Mapping[str, str],
    *,
    group_count: int,
    max_group_width: int,
) -> None:
    if _generated_require_int(fields, "schema_version") != TCL_RECORD_SCHEMA_VERSION:
        raise GeneratedPathGroupTclError("generated resolution schema_version mismatch")
    if _generated_require_field(fields, "status") != "ok":
        raise GeneratedPathGroupTclError("generated resolution header status is not ok")
    if _generated_require_field(fields, "source") != GENERATED_PATH_GROUP_RESOLUTION_SOURCE:
        raise GeneratedPathGroupTclError("generated resolution source mismatch")
    if _generated_require_int(fields, "group_count") != group_count:
        raise GeneratedPathGroupTclError("generated resolution group_count mismatch")
    if _generated_require_int(fields, "max_group_width") != max_group_width:
        raise GeneratedPathGroupTclError(
            "generated resolution max_group_width mismatch"
        )


def _parse_generated_resolution_record(
    fields: Mapping[str, str],
    *,
    expected_group: GeneratedPathGroupTcl,
) -> GeneratedPathGroupResolutionRecord:
    if _generated_require_int(fields, "schema_version") != TCL_RECORD_SCHEMA_VERSION:
        raise GeneratedPathGroupTclError("generated group record schema mismatch")
    group_name = _generated_require_field(fields, "group_name")
    if group_name != expected_group.group_name:
        raise GeneratedPathGroupTclError("generated group record name mismatch")
    group_kind = _generated_require_field(fields, "group_kind")
    if group_kind != expected_group.group_kind:
        raise GeneratedPathGroupTclError("generated group record kind mismatch")
    status = _generated_require_field(fields, "status")
    if status not in {"ok", "error"}:
        raise GeneratedPathGroupTclError(f"unsupported resolution status: {status}")
    no_through_fallback = _generated_require_bool(fields, "no_through_fallback")
    if no_through_fallback != expected_group.no_through_fallback:
        raise GeneratedPathGroupTclError(
            "generated group record no_through_fallback mismatch"
        )
    through_kind = fields.get("through_kind") or None
    through_name = fields.get("through_name") or None
    if through_kind is not None and through_kind not in _EMIT_THROUGH_KINDS:
        raise GeneratedPathGroupTclError(f"unsupported through_kind: {through_kind}")
    expected_through = expected_group.emit_through
    if expected_through is None:
        if through_kind is not None or through_name is not None:
            raise GeneratedPathGroupTclError(
                "fallback generated group record must not have through metadata"
            )
    else:
        if through_kind != expected_through["object_kind"]:
            raise GeneratedPathGroupTclError(
                "generated group record through_kind mismatch"
            )
        if through_name != expected_through["object_name"]:
            raise GeneratedPathGroupTclError(
                "generated group record through_name mismatch"
            )
    group_width = _generated_require_int(fields, "group_width")
    if group_width != expected_group.group_width:
        raise GeneratedPathGroupTclError("generated group record width mismatch")
    record_max_width = _generated_require_int(fields, "max_group_width")
    if record_max_width != expected_group.max_group_width:
        raise GeneratedPathGroupTclError(
            "generated group record max_group_width mismatch"
        )
    from_count = _generated_require_int(fields, "from_count")
    to_count = _generated_require_int(fields, "to_count")
    through_count = _generated_require_int(fields, "through_count")
    if status == "ok":
        if from_count != len(expected_group.from_set) or to_count != len(expected_group.to_set):
            raise GeneratedPathGroupTclError(
                "generated group record from/to resolution count mismatch"
            )
        if expected_group.emit_through is None:
            if through_count != 0:
                raise GeneratedPathGroupTclError(
                    "exact fallback group resolved unexpected through objects"
                )
        elif through_count < 1:
            raise GeneratedPathGroupTclError(
                "clustered group resolved empty through object set"
            )
    return GeneratedPathGroupResolutionRecord(
        group_name=group_name,
        group_kind=group_kind,
        status=status,
        no_through_fallback=no_through_fallback,
        from_count=from_count,
        to_count=to_count,
        through_count=through_count,
        through_kind=through_kind,
        through_name=through_name,
        group_width=group_width,
        max_group_width=record_max_width,
        duplicate_predicate=_generated_require_bool(fields, "duplicate_predicate"),
        reason=fields.get("reason") or None,
        message=fields.get("message") or None,
    )


def _parse_generated_status_line(line: str, prefix: str) -> dict[str, str]:
    parts = line.strip().split()
    if not parts or parts[0] != prefix:
        raise GeneratedPathGroupTclError(f"Expected prefix {prefix!r}: {line!r}")
    fields: dict[str, str] = {}
    for token in parts[1:]:
        if "=" not in token:
            raise GeneratedPathGroupTclError(f"Malformed token {token!r}")
        key, encoded_value = token.split("=", 1)
        if not key:
            raise GeneratedPathGroupTclError(f"Empty key in line: {line!r}")
        if key in fields:
            raise GeneratedPathGroupTclError(
                f"Duplicate key {key!r} in line: {line!r}"
            )
        fields[key] = _decode_generated_status_value(encoded_value)
    return fields


def _decode_generated_status_value(value: str) -> str:
    decoded: list[str] = []
    index = 0
    while index < len(value):
        character = value[index]
        if character != "%":
            decoded.append(character)
            index += 1
            continue
        if index + 2 >= len(value):
            raise GeneratedPathGroupTclError(
                f"Malformed percent escape in value: {value!r}"
            )
        hex_text = value[index + 1 : index + 3]
        try:
            decoded.append(chr(int(hex_text, 16)))
        except ValueError as exc:
            raise GeneratedPathGroupTclError(
                f"Malformed percent escape %{hex_text} in value: {value!r}"
            ) from exc
        index += 3
    return "".join(decoded)


def _generated_mapping(value: Any, field: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise GeneratedPathGroupTclError(f"{field} must be an object")
    return value


def _generated_group_string(mapping: Mapping[str, Any], key: str) -> str:
    value = mapping.get(key)
    if not isinstance(value, str) or not value.strip():
        raise GeneratedPathGroupTclError(f"{key} must be a non-empty string")
    return value.strip()


def _generated_group_bool(mapping: Mapping[str, Any], key: str) -> bool:
    value = mapping.get(key)
    if not isinstance(value, bool):
        raise GeneratedPathGroupTclError(f"{key} must be boolean")
    return value


def _generated_group_string_list(
    mapping: Mapping[str, Any],
    key: str,
    *,
    require_non_empty: bool,
) -> list[str]:
    value = mapping.get(key)
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise GeneratedPathGroupTclError(f"{key} must be a list of strings")
    result = []
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item.strip():
            raise GeneratedPathGroupTclError(
                f"{key}[{index}] must be a non-empty string"
            )
        result.append(item.strip())
    if require_non_empty and not result:
        raise GeneratedPathGroupTclError(f"{key} must not be empty")
    if len(set(result)) != len(result):
        raise GeneratedPathGroupTclError(f"{key} must not contain duplicates")
    return result


def _generated_group_one_of(value: Any, allowed: set[str], field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise GeneratedPathGroupTclError(f"{field} must be a non-empty string")
    result = value.strip()
    if result not in allowed:
        raise GeneratedPathGroupTclError(f"unsupported {field}: {result}")
    return result


def _generated_group_nonnegative_int(value: Any, field: str) -> int:
    result = _generated_group_int(value, field)
    if result < 0:
        raise GeneratedPathGroupTclError(f"{field} must be non-negative")
    return result


def _generated_group_positive_int(value: Any, field: str) -> int:
    result = _generated_group_int(value, field)
    if result <= 0:
        raise GeneratedPathGroupTclError(f"{field} must be positive")
    return result


def _generated_group_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or value is None:
        raise GeneratedPathGroupTclError(f"{field} must be an integer")
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise GeneratedPathGroupTclError(f"{field} must be an integer") from exc
    if float(result) != float(value):
        raise GeneratedPathGroupTclError(f"{field} must be an integer")
    return result


def _generated_require_field(fields: Mapping[str, str], key: str) -> str:
    value = fields.get(key)
    if value is None or value == "":
        raise GeneratedPathGroupTclError(f"Missing required field: {key}")
    return value


def _generated_require_int(fields: Mapping[str, str], key: str) -> int:
    value = _generated_require_field(fields, key)
    try:
        return int(value)
    except ValueError as exc:
        raise GeneratedPathGroupTclError(
            f"Invalid integer field {key!r}: {value!r}"
        ) from exc


def _generated_require_bool(fields: Mapping[str, str], key: str) -> bool:
    value = _generated_require_field(fields, key).lower()
    if value == "true":
        return True
    if value == "false":
        return False
    raise GeneratedPathGroupTclError(
        f"Invalid boolean field {key!r}: {fields.get(key)!r}"
    )


def _stable_json(value: Mapping[str, Any]) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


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
    generated_group_path_tcl = path_group_input.generated_group_path_tcl
    if actual_from_pin is not None:
        generated_group_path_tcl = build_group_path_tcl(
            path_group_input.selector,
            path_group_input.generated_vivado_path_group_name,
            from_pin=actual_from_pin,
        )
    return VivadoPathGroupValidationResult(
        candidate_group_id=candidate_group_id,
        generated_vivado_path_group_name=generated_name,
        generated_group_path_tcl=generated_group_path_tcl,
        actual_group_path_from_pin=actual_from_pin,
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
