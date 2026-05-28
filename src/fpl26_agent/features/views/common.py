from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from typing import Any


class FeatureViewProjectionError(ValueError):
    """Raised when feature evidence cannot be projected into a compact view."""


def snapshot_payload(snapshot: Mapping[str, Any] | Any) -> Mapping[str, Any]:
    if hasattr(snapshot, "to_dict"):
        payload = snapshot.to_dict()
    else:
        payload = snapshot
    if not isinstance(payload, Mapping):
        raise FeatureViewProjectionError("feature snapshot must be a mapping")
    return payload


def candidate_path_group_snapshot_payload(
    snapshot_or_candidate_path_group_snapshot: Mapping[str, Any] | Any,
) -> Mapping[str, Any]:
    payload = snapshot_payload(snapshot_or_candidate_path_group_snapshot)
    if "candidate_path_group_snapshot" in payload:
        return mapping(
            payload.get("candidate_path_group_snapshot"),
            "candidate_path_group_snapshot",
        )
    return mapping(payload, "candidate_path_group_snapshot")


def mapping(value: Any, field_name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise FeatureViewProjectionError(f"{field_name} must be a mapping")
    return value


def mapping_or_empty(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def sequence(value: Any, field_name: str) -> Sequence[Any]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise FeatureViewProjectionError(f"{field_name} must be a list")
    return value


def string(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise FeatureViewProjectionError(f"{field_name} must be a non-empty string")
    return value.strip()


def non_negative_int(value: Any, field_name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise FeatureViewProjectionError(f"{field_name} must be a non-negative integer")
    return value


def positive_int_or_fallback(value: Any, *, fallback: int) -> int:
    if isinstance(value, int) and not isinstance(value, bool) and value >= 1:
        return value
    return fallback


def copy_json_like(value: Any) -> Any:
    return deepcopy(value)


def project_mapping_fields(
    value: Any,
    fields: Sequence[str],
) -> dict[str, Any]:
    source = mapping_or_empty(value)
    return {
        field_name: copy_json_like(source[field_name])
        for field_name in fields
        if field_name in source
    }
