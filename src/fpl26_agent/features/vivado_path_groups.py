from __future__ import annotations

from copy import deepcopy
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fpl26_agent.features.path_group_creation import (
    EMIT_THROUGH_KIND_CELL,
    EMIT_THROUGH_KIND_NET,
    EMIT_THROUGH_KIND_PIN,
    GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
    GROUP_KIND_EXACT_SEED_BOUNDARY,
    MAX_GROUP_WIDTH,
)
from fpl26_agent.sessions.vivado_session import VivadoSession, tcl_list_word, tcl_word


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

class GeneratedPathGroupTclError(RuntimeError):
    """Raised when new path-group Tcl rendering or cheap resolution fails."""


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
