from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fpl26_agent.features.path_group_creation import (
    BRANCH_OVERLAP_STATUS_SEED,
    EMIT_THROUGH_KIND_CELL,
    EMIT_THROUGH_KIND_NET,
    EMIT_THROUGH_KIND_PIN,
    GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
    GROUP_KIND_EXACT_SEED_BOUNDARY,
    MAX_GROUP_WIDTH,
)
from fpl26_agent.features.path_groups.models import (
    ADMISSION_REASON_SEED_ANCHOR,
    BRANCH_ATTEMPT_STATUS_BRANCH_EMIT_THROUGH_UNAVAILABLE,
    EXACT_SEED_BOUNDARY_SOURCE,
    PATH_GROUP_OBJECT_FALLBACK_CLUSTERING_SCHEMA,
    PATH_GROUP_OBJECT_FALLBACK_CLUSTERING_SOURCE,
    PathGroupBranchClustering,
)
from fpl26_agent.sessions.vivado_session import VivadoSession, tcl_word


PATH_GROUP_EMIT_THROUGH_RESOLUTION_SCHEMA = "path_group_emit_through_resolution_v1"
PATH_GROUP_EMIT_THROUGH_RESOLUTION_ARTIFACT = (
    "path_group_emit_through_resolution.json"
)
PATH_GROUP_EMIT_THROUGH_RESOLUTION_SOURCE = (
    "Vivado single emit-through exact resolution"
)
PATH_GROUP_EMIT_THROUGH_RESOLUTION_RECORD_PREFIX = (
    "FPL26_FEATURE_EMIT_THROUGH_RESOLUTION"
)

_TCL_RECORD_SCHEMA_VERSION = 1
_OK_STATUSES = {"ok", "unresolved", "ambiguous"}
_STATUSES = {*_OK_STATUSES, "error"}
_EMIT_THROUGH_KINDS = {
    EMIT_THROUGH_KIND_PIN,
    EMIT_THROUGH_KIND_NET,
    EMIT_THROUGH_KIND_CELL,
}


class PathGroupEmitThroughResolutionError(RuntimeError):
    """Raised when single-candidate emit-through resolution is malformed."""


@dataclass(frozen=True)
class EmitThroughResolutionAttempt:
    group_name: str
    candidate_index: int
    emit_through: Mapping[str, str]
    status: str
    through_count: int
    resolved_object_name: str | None = None
    reason: str | None = None
    message: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": PATH_GROUP_EMIT_THROUGH_RESOLUTION_SCHEMA,
            "status": self.status,
            "group_name": self.group_name,
            "candidate_index": self.candidate_index,
            "emit_through": dict(self.emit_through),
            "through_count": self.through_count,
            "resolved_object_name": self.resolved_object_name,
            "reason": self.reason,
            "message": self.message,
        }


@dataclass(frozen=True)
class PathGroupEmitThroughResolutionExport:
    attempts: tuple[EmitThroughResolutionAttempt, ...]
    finalized_group_count: int
    clustered_group_count: int
    exact_seed_boundary_group_count: int
    fallback_group_count: int
    status: str = "ok"

    @property
    def attempt_count(self) -> int:
        return len(self.attempts)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": PATH_GROUP_EMIT_THROUGH_RESOLUTION_SCHEMA,
            "status": self.status,
            "source": PATH_GROUP_EMIT_THROUGH_RESOLUTION_SOURCE,
            "attempt_count": self.attempt_count,
            "finalized_group_count": self.finalized_group_count,
            "clustered_group_count": self.clustered_group_count,
            "exact_seed_boundary_group_count": self.exact_seed_boundary_group_count,
            "fallback_group_count": self.fallback_group_count,
            "attempts": [attempt.to_dict() for attempt in self.attempts],
        }


@dataclass(frozen=True)
class FinalizedPathGroupResult:
    path_group_clustering: PathGroupBranchClustering
    emit_through_resolution: PathGroupEmitThroughResolutionExport


def resolve_emit_through_candidate(
    vivado_session: VivadoSession,
    *,
    group_name: str,
    candidate_index: int,
    emit_through: Mapping[str, Any],
) -> EmitThroughResolutionAttempt:
    group_name = _non_empty_string(group_name, "group_name")
    candidate_index = _non_negative_int(candidate_index, "candidate_index")
    candidate = _emit_through_candidate(emit_through)
    tcl_path = Path(vivado_session.project_root) / "tcl" / "feature_extraction.tcl"
    calls = [
        f"source {tcl_word(tcl_path)}",
        (
            "fpl26_resolve_path_group_emit_through_candidate "
            f"{tcl_word(group_name)} "
            f"{candidate_index} "
            f"{tcl_word(candidate['object_kind'])} "
            f"{tcl_word(candidate['object_name'])}"
        ),
    ]
    output = vivado_session.run_tcl(
        "\n".join(calls),
        operation="resolve_path_group_emit_through_candidate",
    ).stdout
    attempt = parse_emit_through_candidate_resolution_output(
        output,
        expected_group_name=group_name,
        expected_candidate_index=candidate_index,
        expected_emit_through=candidate,
    )
    if attempt.status == "error":
        raise PathGroupEmitThroughResolutionError(
            attempt.message or "emit-through candidate resolution failed"
        )
    return attempt


def parse_emit_through_candidate_resolution_output(
    output: str,
    *,
    expected_group_name: str | None = None,
    expected_candidate_index: int | None = None,
    expected_emit_through: Mapping[str, Any] | None = None,
) -> EmitThroughResolutionAttempt:
    records: list[dict[str, str]] = []
    for line in output.splitlines():
        if line.startswith(PATH_GROUP_EMIT_THROUGH_RESOLUTION_RECORD_PREFIX + " "):
            records.append(
                _parse_status_line(
                    line,
                    PATH_GROUP_EMIT_THROUGH_RESOLUTION_RECORD_PREFIX,
                )
            )
    if len(records) != 1:
        raise PathGroupEmitThroughResolutionError(
            "expected exactly one emit-through resolution record"
        )
    fields = records[0]
    if _require_int(fields, "schema_version") != _TCL_RECORD_SCHEMA_VERSION:
        raise PathGroupEmitThroughResolutionError(
            "emit-through resolution schema_version mismatch"
        )
    status = _require_field(fields, "status")
    if status not in _STATUSES:
        raise PathGroupEmitThroughResolutionError(
            f"unsupported emit-through resolution status: {status}"
        )
    group_name = _require_field(fields, "group_name")
    candidate_index = _require_int(fields, "candidate_index")
    object_kind = _require_field(fields, "object_kind")
    object_name = _require_field(fields, "object_name")
    candidate = _emit_through_candidate(
        {"object_kind": object_kind, "object_name": object_name}
    )
    if expected_group_name is not None and group_name != expected_group_name:
        raise PathGroupEmitThroughResolutionError(
            "emit-through resolution group_name mismatch"
        )
    if (
        expected_candidate_index is not None
        and candidate_index != expected_candidate_index
    ):
        raise PathGroupEmitThroughResolutionError(
            "emit-through resolution candidate_index mismatch"
        )
    if expected_emit_through is not None:
        expected = _emit_through_candidate(expected_emit_through)
        if candidate != expected:
            raise PathGroupEmitThroughResolutionError(
                "emit-through resolution candidate mismatch"
            )
    through_count = _require_int(fields, "through_count")
    if through_count < 0:
        raise PathGroupEmitThroughResolutionError("through_count must be non-negative")
    resolved_object_name = fields.get("resolved_object_name") or None
    if status == "ok":
        if through_count != 1 or not resolved_object_name:
            raise PathGroupEmitThroughResolutionError(
                "ok emit-through resolution requires one resolved object"
            )
    elif resolved_object_name is not None:
        raise PathGroupEmitThroughResolutionError(
            "non-ok emit-through resolution must not include resolved object"
        )
    return EmitThroughResolutionAttempt(
        group_name=group_name,
        candidate_index=candidate_index,
        emit_through=candidate,
        status=status,
        through_count=through_count,
        resolved_object_name=resolved_object_name,
        reason=fields.get("reason") or None,
        message=fields.get("message") or None,
    )


def finalize_path_group_emit_throughs(
    *,
    vivado_session: VivadoSession,
    path_group_clustering: PathGroupBranchClustering | Mapping[str, Any],
) -> FinalizedPathGroupResult:
    payload = _clustering_payload(path_group_clustering)
    groups = _sequence(payload.get("groups"), "groups")
    attempts: list[EmitThroughResolutionAttempt] = []
    finalized_groups: list[dict[str, Any]] = []
    fallback_count = 0

    for index, group_value in enumerate(groups):
        group = dict(_mapping(group_value, f"groups[{index}]"))
        group_name = _non_empty_string(group.get("group_name"), f"groups[{index}].group_name")
        group_kind = group.get("group_kind")
        if group_kind == GROUP_KIND_EXACT_SEED_BOUNDARY:
            finalized_groups.append(_finalized_fallback_group(group))
            continue
        if group_kind != GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER:
            raise PathGroupEmitThroughResolutionError(
                f"unsupported path-group kind: {group_kind}"
            )
        candidates = _ordered_candidates_for_group(payload, group, index)
        resolved_candidate: EmitThroughResolutionAttempt | None = None
        for candidate_index, candidate in enumerate(candidates):
            attempt = resolve_emit_through_candidate(
                vivado_session,
                group_name=group_name,
                candidate_index=candidate_index,
                emit_through=candidate,
            )
            attempts.append(attempt)
            if attempt.status == "ok":
                resolved_candidate = attempt
                break
        if resolved_candidate is None:
            finalized_groups.append(_fallback_from_clustered_group(group))
            fallback_count += 1
            continue
        resolved_group = dict(group)
        resolved_group["emit_through"] = {
            "object_kind": resolved_candidate.emit_through["object_kind"],
            "object_name": resolved_candidate.resolved_object_name,
        }
        resolved_group["no_through_fallback"] = False
        finalized_groups.append(resolved_group)

    finalized_payload = dict(payload)
    finalized_payload["groups"] = finalized_groups
    finalized_payload["generated_groups"] = len(finalized_groups)
    finalized_payload["clustered_group_count"] = sum(
        1
        for group in finalized_groups
        if group.get("group_kind") == GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER
    )
    finalized_payload["exact_seed_boundary_group_count"] = sum(
        1
        for group in finalized_groups
        if group.get("group_kind") == GROUP_KIND_EXACT_SEED_BOUNDARY
    )
    covered_ids = _covered_seed_path_ids(finalized_groups)
    finalized_payload["covered_seed_path_ids"] = covered_ids
    finalized_payload["covered_seed_path_count"] = len(covered_ids)
    finalized_payload["emit_through_resolution_schema"] = (
        PATH_GROUP_EMIT_THROUGH_RESOLUTION_SCHEMA
    )
    finalized_payload["emit_through_resolution_fallback_group_count"] = fallback_count
    resolution = PathGroupEmitThroughResolutionExport(
        attempts=tuple(attempts),
        finalized_group_count=len(finalized_groups),
        clustered_group_count=int(finalized_payload["clustered_group_count"]),
        exact_seed_boundary_group_count=int(
            finalized_payload["exact_seed_boundary_group_count"]
        ),
        fallback_group_count=fallback_count,
    )
    return FinalizedPathGroupResult(
        path_group_clustering=PathGroupBranchClustering(finalized_payload),
        emit_through_resolution=resolution,
    )


def _ordered_candidates_for_group(
    clustering_payload: Mapping[str, Any],
    group: Mapping[str, Any],
    group_index: int,
) -> tuple[dict[str, str], ...]:
    diagnostics = _mapping_or_empty(
        clustering_payload.get("resource_overlap_index_diagnostics")
    )
    diagnostic_groups = diagnostics.get("groups", ())
    if isinstance(diagnostic_groups, Sequence) and not isinstance(
        diagnostic_groups,
        (str, bytes, bytearray),
    ):
        for value in diagnostic_groups:
            if not isinstance(value, Mapping):
                continue
            if value.get("group_index") != group_index:
                continue
            candidates = _candidate_sequence(value.get("selected_emit_through_candidates"))
            if candidates:
                return candidates
    emit_through = group.get("emit_through")
    if isinstance(emit_through, Mapping):
        return (_emit_through_candidate(emit_through),)
    return ()


def _candidate_sequence(value: Any) -> tuple[dict[str, str], ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        return ()
    result: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for item in value:
        if not isinstance(item, Mapping):
            continue
        candidate = _emit_through_candidate(item)
        key = (candidate["object_kind"], candidate["object_name"])
        if key in seen:
            continue
        seen.add(key)
        result.append(candidate)
    return tuple(result)


def _fallback_from_clustered_group(group: Mapping[str, Any]) -> dict[str, Any]:
    fallback = dict(group)
    seed_path_id = _non_empty_string(group.get("seed_path_id"), "seed_path_id")
    seed_rank = _positive_int(group.get("seed_rank"), "seed_rank")
    seed_slack = _finite_float(group.get("seed_slack"), "seed_slack")
    seed_startpoint = _non_empty_string(group.get("seed_startpoint"), "seed_startpoint")
    seed_endpoint = _non_empty_string(group.get("seed_endpoint"), "seed_endpoint")
    fallback.update(
        {
            "group_kind": GROUP_KIND_EXACT_SEED_BOUNDARY,
            "covered_seed_path_ids": [seed_path_id],
            "covered_seed_count": 1,
            "covered_seed_paths": [
                {
                    "path_id": seed_path_id,
                    "rank": seed_rank,
                    "slack": seed_slack,
                    "startpoint": seed_startpoint,
                    "endpoint": seed_endpoint,
                    "admission_reason": ADMISSION_REASON_SEED_ANCHOR,
                    "branch_overlap_status": BRANCH_OVERLAP_STATUS_SEED,
                    "emit_through_present": False,
                }
            ],
            "from_set": [seed_startpoint],
            "to_set": [seed_endpoint],
            "group_width": 1,
            "max_group_width": group.get("max_group_width", MAX_GROUP_WIDTH),
            "no_through_fallback": True,
            "match_anchor": None,
            "emit_through": None,
            "evidence_source": EXACT_SEED_BOUNDARY_SOURCE,
            "branch_attempt_status": BRANCH_ATTEMPT_STATUS_BRANCH_EMIT_THROUGH_UNAVAILABLE,
            "classification_summary": {},
            "selected_resource_key": None,
            "selected_resource_kind": None,
            "selected_resource_name": None,
            "resources_considered": group.get("resources_considered"),
        }
    )
    notes = list(group.get("debug_notes", []) or [])
    notes.append("emit_through_resolution_fallback")
    fallback["debug_notes"] = notes
    return _finalized_fallback_group(fallback)


def _finalized_fallback_group(group: Mapping[str, Any]) -> dict[str, Any]:
    fallback = dict(group)
    if fallback.get("group_kind") != GROUP_KIND_EXACT_SEED_BOUNDARY:
        return fallback
    fallback["emit_through"] = None
    fallback["no_through_fallback"] = True
    return fallback


def _covered_seed_path_ids(groups: Sequence[Mapping[str, Any]]) -> list[str]:
    seen: dict[str, int] = {}
    for group in groups:
        for path_id in group.get("covered_seed_path_ids", []):
            if isinstance(path_id, str) and path_id not in seen:
                rank = 10**9
                for path in group.get("covered_seed_paths", []):
                    if isinstance(path, Mapping) and path.get("path_id") == path_id:
                        try:
                            rank = _positive_int(path.get("rank"), "rank")
                        except PathGroupEmitThroughResolutionError:
                            rank = 10**9
                seen[path_id] = rank
    return sorted(seen, key=lambda path_id: (seen[path_id], path_id))


def _clustering_payload(
    value: PathGroupBranchClustering | Mapping[str, Any],
) -> dict[str, Any]:
    if hasattr(value, "to_dict") and callable(value.to_dict):
        value = value.to_dict()
    if not isinstance(value, Mapping):
        raise PathGroupEmitThroughResolutionError("path_group_clustering must be an object")
    if value.get("schema_version") != PATH_GROUP_OBJECT_FALLBACK_CLUSTERING_SCHEMA:
        raise PathGroupEmitThroughResolutionError(
            "path_group_clustering schema mismatch"
        )
    if value.get("source") != PATH_GROUP_OBJECT_FALLBACK_CLUSTERING_SOURCE:
        raise PathGroupEmitThroughResolutionError(
            "path_group_clustering source mismatch"
        )
    return deepcopy(dict(value))


def _emit_through_candidate(value: Mapping[str, Any]) -> dict[str, str]:
    if not isinstance(value, Mapping):
        raise PathGroupEmitThroughResolutionError("emit_through must be an object")
    object_kind = _non_empty_string(value.get("object_kind"), "emit_through.object_kind")
    if object_kind not in _EMIT_THROUGH_KINDS:
        raise PathGroupEmitThroughResolutionError(
            f"unsupported emit_through object_kind: {object_kind}"
        )
    object_name = _non_empty_string(value.get("object_name"), "emit_through.object_name")
    return {"object_kind": object_kind, "object_name": object_name}


def _parse_status_line(line: str, prefix: str) -> dict[str, str]:
    parts = line.strip().split()
    if not parts or parts[0] != prefix:
        raise PathGroupEmitThroughResolutionError(f"Expected prefix {prefix!r}")
    fields: dict[str, str] = {}
    for token in parts[1:]:
        if "=" not in token:
            raise PathGroupEmitThroughResolutionError(f"Malformed token {token!r}")
        key, encoded_value = token.split("=", 1)
        if not key or key in fields:
            raise PathGroupEmitThroughResolutionError(f"Malformed field {key!r}")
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
            raise PathGroupEmitThroughResolutionError("Malformed percent escape")
        decoded.append(chr(int(value[index + 1 : index + 3], 16)))
        index += 3
    return "".join(decoded)


def _require_field(fields: Mapping[str, str], name: str) -> str:
    value = fields.get(name)
    if value is None or value == "":
        raise PathGroupEmitThroughResolutionError(f"missing field {name}")
    return value


def _require_int(fields: Mapping[str, str], name: str) -> int:
    value = _require_field(fields, name)
    try:
        return int(value)
    except ValueError as exc:
        raise PathGroupEmitThroughResolutionError(
            f"field {name} must be an integer"
        ) from exc


def _mapping(value: Any, field_name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise PathGroupEmitThroughResolutionError(f"{field_name} must be an object")
    return value


def _mapping_or_empty(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _sequence(value: Any, field_name: str) -> Sequence[Any]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise PathGroupEmitThroughResolutionError(f"{field_name} must be a list")
    return value


def _non_empty_string(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PathGroupEmitThroughResolutionError(f"{field_name} must be non-empty")
    return value.strip()


def _non_negative_int(value: Any, field_name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise PathGroupEmitThroughResolutionError(
            f"{field_name} must be a non-negative integer"
        )
    return value


def _positive_int(value: Any, field_name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise PathGroupEmitThroughResolutionError(
            f"{field_name} must be a positive integer"
        )
    return value


def _finite_float(value: Any, field_name: str) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise PathGroupEmitThroughResolutionError(f"{field_name} must be numeric")
    result = float(value)
    if result != result or result in {float("inf"), float("-inf")}:
        raise PathGroupEmitThroughResolutionError(f"{field_name} must be finite")
    return result

