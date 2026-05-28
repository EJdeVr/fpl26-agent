from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from fpl26_agent.features.contracts import CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION
from fpl26_agent.features.vivado_timing import VivadoCriticalPathExport
from fpl26_agent.sessions.vivado_session import VivadoSession, tcl_word
from fpl26_agent.types import CheckpointIdentity


VIVADO_BLOCKERS_SCHEMA = "vivado_candidate_group_blockers_v1"
BLOCKER_SOURCE = "Vivado properties + RapidWright object metadata"
BLOCKER_RECORD_PREFIX = "FPL26_FEATURE_BLOCKERS"
BLOCKER_DIAGNOSTIC_PREFIX = "FPL26_FEATURE_BLOCKER_DIAGNOSTIC"
BLOCKER_ERROR_PREFIX = "FPL26_FEATURE_BLOCKER_ERROR"
_LIST_SEPARATOR = "\x1f"


class VivadoBlockerError(RuntimeError):
    """Raised when Vivado candidate-group blocker collection is malformed."""


def collect_candidate_group_blockers(
    vivado_session: VivadoSession,
    *,
    checkpoint: CheckpointIdentity | Mapping[str, Any],
    candidate_path_group_snapshot: Mapping[str, Any],
    vivado_path_export: VivadoCriticalPathExport | Mapping[str, Any],
) -> dict[str, Any]:
    group_specs = _predicate_group_specs(candidate_path_group_snapshot)
    tcl_path = Path(vivado_session.project_root) / "tcl" / "feature_extraction.tcl"
    script = "\n".join(
        [
            f"source {tcl_word(tcl_path)}",
            f"fpl26_collect_candidate_group_blockers {_tcl_group_specs(group_specs)}",
        ]
    )
    output = vivado_session.run_tcl(
        script,
        operation="collect_candidate_group_blockers",
    ).stdout
    report = _parse_blocker_output(output, group_specs)
    validate_vivado_blocker_report(
        report,
        candidate_path_group_snapshot=candidate_path_group_snapshot,
    )
    return report


def _predicate_group_specs(
    candidate_path_group_snapshot: Mapping[str, Any],
) -> list[dict[str, Any]]:
    groups = _candidate_groups(candidate_path_group_snapshot)
    if not groups:
        return []
    predicate_specs: list[dict[str, Any]] = []
    for index, group in enumerate(groups):
        group_kind = group.get("group_kind")
        if group_kind not in {"critical_path_branch_cluster", "exact_seed_boundary"}:
            raise VivadoBlockerError(
                "candidate_path_groups must use generated path-group kinds"
            )
        candidate_group_id = _non_empty_string(
            group.get("candidate_group_id"),
            f"candidate_path_groups[{index}].candidate_group_id",
        )
        generated_name = _non_empty_string(
            group.get("generated_vivado_path_group_name"),
            f"candidate_path_groups[{index}].generated_vivado_path_group_name",
        )
        predicate_specs.append(
            {
                "candidate_group_id": candidate_group_id,
                "generated_vivado_path_group_name": generated_name,
                "ordered_cells": _string_list_or_empty(group.get("ordered_cells")),
                "ordered_nets": _string_list_or_empty(group.get("ordered_nets")),
            }
        )
    return predicate_specs


def apply_vivado_blockers_to_snapshot(
    snapshot: Mapping[str, Any],
    blocker_report: Mapping[str, Any],
) -> dict[str, Any]:
    validate_vivado_blocker_report(
        blocker_report,
        candidate_path_group_snapshot=snapshot,
    )
    blockers_by_group_id = {
        group["candidate_group_id"]: group["blockers"]
        for group in blocker_report["candidate_groups"]
    }
    result = _json_copy(snapshot)
    groups: list[dict[str, Any]] = []
    for group in _candidate_groups(snapshot):
        candidate_group_id = _non_empty_string(
            group.get("candidate_group_id"),
            "candidate_path_groups[].candidate_group_id",
        )
        if candidate_group_id not in blockers_by_group_id:
            raise VivadoBlockerError(f"Missing blocker evidence for {candidate_group_id}")
        group_payload = _json_copy(group)
        group_payload["blockers"] = _json_copy(blockers_by_group_id[candidate_group_id])
        groups.append(group_payload)
    result["candidate_path_groups"] = groups
    _validate_finite_json(result)
    return result


def attach_vivado_blockers_to_enrichment(
    enrichment_report: Mapping[str, Any],
    blocker_report: Mapping[str, Any],
) -> dict[str, Any]:
    blockers_by_group_id = {
        group["candidate_group_id"]: group["blockers"]
        for group in blocker_report.get("candidate_groups", [])
        if isinstance(group, Mapping)
    }
    diagnostics_by_group_id = {
        group["candidate_group_id"]: group.get("diagnostics", [])
        for group in blocker_report.get("candidate_groups", [])
        if isinstance(group, Mapping)
    }
    result = _json_copy(enrichment_report)
    result["vivado_blocker_report"] = _json_copy(blocker_report)
    updated_groups: list[dict[str, Any]] = []
    for group in result.get("candidate_groups", []):
        if not isinstance(group, Mapping):
            raise VivadoBlockerError("rapidwright_enrichment.candidate_groups contains non-object")
        candidate_group_id = _non_empty_string(
            group.get("candidate_group_id"),
            "rapidwright_enrichment.candidate_groups[].candidate_group_id",
        )
        if candidate_group_id not in blockers_by_group_id:
            raise VivadoBlockerError(
                f"Missing blocker evidence for enrichment group {candidate_group_id}"
            )
        group_payload = _json_copy(group)
        group_payload["blockers"] = _json_copy(blockers_by_group_id[candidate_group_id])
        group_payload["blocker_diagnostics"] = _json_copy(
            diagnostics_by_group_id.get(candidate_group_id, [])
        )
        updated_groups.append(group_payload)
    result["candidate_groups"] = updated_groups
    _validate_finite_json(result)
    return result


def validate_vivado_blocker_report(
    report: Mapping[str, Any],
    *,
    candidate_path_group_snapshot: Mapping[str, Any],
) -> None:
    if not isinstance(report, Mapping):
        raise VivadoBlockerError("Vivado blocker report must be an object")
    if report.get("schema_version") != VIVADO_BLOCKERS_SCHEMA:
        raise VivadoBlockerError(
            f"Vivado blocker schema_version must be {VIVADO_BLOCKERS_SCHEMA!r}"
        )
    if report.get("source") != BLOCKER_SOURCE:
        raise VivadoBlockerError(f"Vivado blocker source must be {BLOCKER_SOURCE!r}")
    snapshot_groups = _candidate_groups(candidate_path_group_snapshot)
    report_groups = report.get("candidate_groups")
    if not isinstance(report_groups, Sequence) or isinstance(
        report_groups,
        (str, bytes, bytearray),
    ):
        raise VivadoBlockerError("Vivado blocker candidate_groups must be a list")
    if report.get("candidate_group_count") != len(snapshot_groups):
        raise VivadoBlockerError("Vivado blocker candidate_group_count mismatch")
    if len(report_groups) != len(snapshot_groups):
        raise VivadoBlockerError("Vivado blocker candidate_groups length mismatch")
    for index, (snapshot_group, report_group) in enumerate(
        zip(snapshot_groups, report_groups, strict=True)
    ):
        if not isinstance(report_group, Mapping):
            raise VivadoBlockerError(f"Vivado blocker group {index} must be an object")
        expected_group_id = _non_empty_string(
            snapshot_group.get("candidate_group_id"),
            f"candidate_path_groups[{index}].candidate_group_id",
        )
        if report_group.get("candidate_group_id") != expected_group_id:
            raise VivadoBlockerError(f"Vivado blocker group {index} id mismatch")
        blockers = report_group.get("blockers")
        if not isinstance(blockers, Mapping):
            raise VivadoBlockerError(f"Vivado blocker group {expected_group_id} blockers missing")
        _validate_blockers(blockers, f"candidate_groups[{index}].blockers")
    _validate_finite_json(report)


def _parse_blocker_output(
    output: str,
    group_specs: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    records: list[dict[str, str]] = []
    diagnostics: list[dict[str, str]] = []
    for line in output.splitlines():
        if line.startswith(BLOCKER_ERROR_PREFIX + " "):
            fields = _parse_status_line(line, BLOCKER_ERROR_PREFIX)
            raise VivadoBlockerError(
                "Vivado blocker collection failed at "
                f"{fields.get('step', 'unknown')}: {fields.get('reason', 'error')}: "
                f"{fields.get('message', '')}"
            )
        if line.startswith(BLOCKER_RECORD_PREFIX + " "):
            records.append(_parse_status_line(line, BLOCKER_RECORD_PREFIX))
        elif line.startswith(BLOCKER_DIAGNOSTIC_PREFIX + " "):
            diagnostics.append(_parse_status_line(line, BLOCKER_DIAGNOSTIC_PREFIX))
    records_by_group_id: dict[str, dict[str, str]] = {}
    for record in records:
        candidate_group_id = _require_field(record, "candidate_group_id")
        if candidate_group_id in records_by_group_id:
            raise VivadoBlockerError(f"Duplicate blocker record for {candidate_group_id}")
        records_by_group_id[candidate_group_id] = record
    diagnostics_by_group_id: dict[str, list[dict[str, Any]]] = {}
    for diagnostic in diagnostics:
        candidate_group_id = _require_field(diagnostic, "candidate_group_id")
        diagnostics_by_group_id.setdefault(candidate_group_id, []).append(
            {
                "object_type": _require_field(diagnostic, "object_type"),
                "name": diagnostic.get("name", ""),
                "property": diagnostic.get("property", ""),
                "reason": _require_field(diagnostic, "reason"),
                "message": diagnostic.get("message", ""),
            }
        )

    report_groups: list[dict[str, Any]] = []
    total_diagnostics = 0
    for spec in group_specs:
        candidate_group_id = _non_empty_string(
            spec.get("candidate_group_id"),
            "group_specs[].candidate_group_id",
        )
        record = records_by_group_id.get(candidate_group_id)
        if record is None:
            raise VivadoBlockerError(f"Missing blocker record for {candidate_group_id}")
        if _require_field(record, "status") != "ok":
            raise VivadoBlockerError(f"Blocker record for {candidate_group_id} was not ok")
        blockers = {
            "source": BLOCKER_SOURCE,
            "dont_touch_cells": _require_int(record, "dont_touch_cells"),
            "mark_debug_nets": _require_int(record, "mark_debug_nets"),
            "lock_pins_luts": _require_int(record, "lock_pins_luts"),
            "loc_fixed_cells": _require_int(record, "loc_fixed_cells"),
            "bel_fixed_cells": _require_int(record, "bel_fixed_cells"),
            "pblocks_overlapped": _split_encoded_list(record.get("pblocks_overlapped", "")),
            "pblock_overlap_status": {
                "collected": _require_bool(record, "pblocks_collected"),
                "reason": record.get("pblock_overlap_reason", ""),
            },
            "logic_pin_context": {
                "source": "Vivado cell REF_NAME/PRIMITIVE_TYPE properties",
                "lut_cells": _require_int(record, "lut_cells"),
                "lut_input_size_histogram": _parse_lut_histogram(
                    _require_field(record, "lut_input_size_histogram")
                ),
            },
            "object_resolution": {
                "input_cells": _require_int(record, "input_cell_count"),
                "resolved_cells": _require_int(record, "resolved_cell_count"),
                "unresolved_cells": _require_int(record, "unresolved_cell_count"),
                "input_nets": _require_int(record, "input_net_count"),
                "resolved_nets": _require_int(record, "resolved_net_count"),
                "unresolved_nets": _require_int(record, "unresolved_net_count"),
            },
        }
        group_diagnostics = diagnostics_by_group_id.get(candidate_group_id, [])
        group_diagnostics.sort(
            key=lambda item: (
                str(item.get("object_type", "")),
                str(item.get("name", "")),
                str(item.get("property", "")),
                str(item.get("reason", "")),
            )
        )
        total_diagnostics += len(group_diagnostics)
        report_groups.append(
            {
                "candidate_group_id": candidate_group_id,
                "generated_vivado_path_group_name": str(
                    spec["generated_vivado_path_group_name"]
                ),
                "input_object_counts": {
                    "cells": len(spec.get("ordered_cells", [])),
                    "nets": len(spec.get("ordered_nets", [])),
                },
                "blockers": blockers,
                "diagnostics": group_diagnostics,
            }
        )
    summary = {
        "groups_with_diagnostics": sum(
            1 for group in report_groups if group["diagnostics"]
        ),
        "total_diagnostics": total_diagnostics,
        "pblock_overlap_collection": "not_collected",
    }
    return {
        "schema_version": VIVADO_BLOCKERS_SCHEMA,
        "source": BLOCKER_SOURCE,
        "candidate_group_count": len(report_groups),
        "candidate_groups": report_groups,
        "summary": summary,
    }


def _tcl_group_specs(group_specs: Sequence[Mapping[str, Any]]) -> str:
    items: list[str] = []
    for spec in group_specs:
        cells = _tcl_list_word([str(item) for item in spec.get("ordered_cells", [])])
        nets = _tcl_list_word([str(item) for item in spec.get("ordered_nets", [])])
        items.append(
            "[list "
            + tcl_word(str(spec["candidate_group_id"]))
            + " "
            + cells
            + " "
            + nets
            + "]"
        )
    return "[list " + " ".join(items) + "]"


def _tcl_list_word(values: Sequence[str]) -> str:
    return "[list " + " ".join(tcl_word(value) for value in values) + "]"


def _validate_blockers(blockers: Mapping[str, Any], field: str) -> None:
    if blockers.get("source") != BLOCKER_SOURCE:
        raise VivadoBlockerError(f"{field}.source mismatch")
    for key in (
        "dont_touch_cells",
        "mark_debug_nets",
        "lock_pins_luts",
        "loc_fixed_cells",
        "bel_fixed_cells",
    ):
        _non_negative_int(blockers.get(key), f"{field}.{key}")
    pblocks = blockers.get("pblocks_overlapped")
    if not isinstance(pblocks, Sequence) or isinstance(pblocks, (str, bytes, bytearray)):
        raise VivadoBlockerError(f"{field}.pblocks_overlapped must be a list")
    if list(pblocks) != sorted(str(item) for item in pblocks):
        raise VivadoBlockerError(f"{field}.pblocks_overlapped must be sorted")
    status = blockers.get("pblock_overlap_status")
    if not isinstance(status, Mapping):
        raise VivadoBlockerError(f"{field}.pblock_overlap_status must be an object")
    if not isinstance(status.get("collected"), bool):
        raise VivadoBlockerError(f"{field}.pblock_overlap_status.collected must be boolean")
    if status.get("collected") is False:
        _non_empty_string(status.get("reason"), f"{field}.pblock_overlap_status.reason")
    logic_pin_context = blockers.get("logic_pin_context")
    if not isinstance(logic_pin_context, Mapping):
        raise VivadoBlockerError(f"{field}.logic_pin_context must be an object")
    _non_negative_int(logic_pin_context.get("lut_cells"), f"{field}.logic_pin_context.lut_cells")
    histogram = logic_pin_context.get("lut_input_size_histogram")
    if not isinstance(histogram, Mapping):
        raise VivadoBlockerError(
            f"{field}.logic_pin_context.lut_input_size_histogram must be an object"
        )
    for key in ("lut1", "lut2", "lut3", "lut4", "lut5", "lut6"):
        _non_negative_int(
            histogram.get(key),
            f"{field}.logic_pin_context.lut_input_size_histogram.{key}",
        )


def _candidate_groups(snapshot: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    if not isinstance(snapshot, Mapping):
        raise VivadoBlockerError("candidate_path_group_snapshot must be an object")
    if snapshot.get("schema_version") != CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION:
        raise VivadoBlockerError("candidate_path_group_snapshot schema_version mismatch")
    groups = snapshot.get("candidate_path_groups")
    if not isinstance(groups, Sequence) or isinstance(groups, (str, bytes, bytearray)):
        raise VivadoBlockerError("candidate_path_groups must be a list")
    result: list[Mapping[str, Any]] = []
    for index, group in enumerate(groups):
        if not isinstance(group, Mapping):
            raise VivadoBlockerError(f"candidate_path_groups[{index}] must be an object")
        result.append(group)
    return result


def _parse_status_line(line: str, prefix: str) -> dict[str, str]:
    parts = line.strip().split()
    if not parts or parts[0] != prefix:
        raise VivadoBlockerError(f"Expected {prefix!r} line: {line!r}")
    fields: dict[str, str] = {}
    for part in parts[1:]:
        key, separator, value = part.partition("=")
        if not separator or not key:
            raise VivadoBlockerError(f"Malformed status field: {part!r}")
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


def _split_encoded_list(value: str) -> list[str]:
    if not value:
        return []
    return sorted(item for item in value.split(_LIST_SEPARATOR) if item)


def _parse_lut_histogram(value: str) -> dict[str, int]:
    result = {f"lut{index}": 0 for index in range(1, 7)}
    for item in value.split(","):
        key, separator, raw_count = item.partition(":")
        if not separator:
            continue
        if key in result:
            result[key] = _non_negative_int(raw_count, f"lut_input_size_histogram.{key}")
    return result


def _require_field(fields: Mapping[str, str], field: str) -> str:
    value = fields.get(field)
    if not isinstance(value, str) or not value.strip():
        raise VivadoBlockerError(f"Missing required field: {field}")
    return value.strip()


def _require_int(fields: Mapping[str, str], field: str) -> int:
    return _non_negative_int(_require_field(fields, field), field)


def _require_bool(fields: Mapping[str, str], field: str) -> bool:
    value = _require_field(fields, field).lower()
    if value in {"true", "1", "yes"}:
        return True
    if value in {"false", "0", "no"}:
        return False
    raise VivadoBlockerError(f"{field} must be boolean-like")


def _non_empty_string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise VivadoBlockerError(f"{field} must be a non-empty string")
    return value.strip()


def _string_list_or_empty(value: Any) -> list[str]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        return []
    return [str(item) for item in value if isinstance(item, str) and item.strip()]


def _non_negative_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or value is None:
        raise VivadoBlockerError(f"{field} must be a non-negative integer")
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise VivadoBlockerError(f"{field} must be a non-negative integer") from exc
    if result < 0 or float(result) != float(value):
        raise VivadoBlockerError(f"{field} must be a non-negative integer")
    return result


def _json_copy(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _json_copy(item) for key, item in value.items()}
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [_json_copy(item) for item in value]
    return value


def _validate_finite_json(value: Any, *, path: str = "$") -> None:
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return
    if isinstance(value, int):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise VivadoBlockerError(f"Non-finite JSON number at {path}")
        return
    if isinstance(value, Mapping):
        for key, item in value.items():
            if not isinstance(key, str):
                raise VivadoBlockerError(f"Non-string JSON key at {path}")
            _validate_finite_json(item, path=f"{path}.{key}")
        return
    if isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        for index, item in enumerate(value):
            _validate_finite_json(item, path=f"{path}[{index}]")
        return
    raise VivadoBlockerError(f"Unsupported JSON value at {path}: {type(value).__name__}")
