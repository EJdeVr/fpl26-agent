from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any


class PathGroupCreationError(ValueError):
    """Raised when a critical-path path-group predicate is malformed."""


def _first_present(
    mapping: Mapping[str, Any],
    keys: Sequence[str],
    field: str,
) -> Any:
    for key in keys:
        if key in mapping and mapping[key] is not None:
            return mapping[key]
    raise PathGroupCreationError(f"{field} is required")


def _canonical_count_mapping(value: Mapping[str, int], field: str) -> dict[str, int]:
    if not isinstance(value, Mapping):
        raise PathGroupCreationError(f"{field} must be an object")
    result: dict[str, int] = {}
    for key, item in sorted(value.items()):
        result[_non_empty_string(key, f"{field}.key")] = _non_negative_int(
            item,
            f"{field}.{key}",
        )
    return result


def _optional_canonical_string_set(
    value: Sequence[str] | None,
    field: str,
) -> tuple[str, ...] | None:
    if value is None:
        return None
    return tuple(_canonical_string_set(value, field))


def _canonical_string_set(value: Sequence[str] | Any, field: str) -> list[str]:
    if isinstance(value, (str, bytes, bytearray)):
        raise PathGroupCreationError(f"{field} must be a sequence of strings")
    try:
        strings = list(value)
    except TypeError as exc:
        raise PathGroupCreationError(f"{field} must be a sequence of strings") from exc
    return sorted({_non_empty_string(item, field) for item in strings})


def _string_list(value: Sequence[str], field: str) -> list[str]:
    if isinstance(value, (str, bytes, bytearray)):
        raise PathGroupCreationError(f"{field} must be a sequence of strings")
    try:
        raw_items = list(value)
    except TypeError as exc:
        raise PathGroupCreationError(f"{field} must be a sequence of strings") from exc
    return [_non_empty_string(item, field) for item in raw_items]


def _mapping_value(value: Any, field: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise PathGroupCreationError(f"{field} must be an object")
    return value


def _sequence_value(value: Any, field: str) -> Sequence[Any]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise PathGroupCreationError(f"{field} must be a list")
    return value


def _one_of(value: Any, allowed: set[str], field: str) -> str:
    value = _non_empty_string(value, field)
    if value not in allowed:
        allowed_values = ", ".join(sorted(allowed))
        raise PathGroupCreationError(f"{field} must be one of: {allowed_values}")
    return value


def _non_empty_string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PathGroupCreationError(f"{field} must be a non-empty string")
    return value.strip()


def _optional_non_empty_string(value: Any, field: str) -> str | None:
    if value is None:
        return None
    return _non_empty_string(value, field)


def _positive_int(value: Any, field: str) -> int:
    result = _integer(value, field)
    if result <= 0:
        raise PathGroupCreationError(f"{field} must be positive")
    return result


def _non_negative_int(value: Any, field: str) -> int:
    result = _integer(value, field)
    if result < 0:
        raise PathGroupCreationError(f"{field} must be non-negative")
    return result


def _optional_non_negative_int(value: Any, field: str) -> int | None:
    if value is None:
        return None
    return _non_negative_int(value, field)


def _integer(value: Any, field: str) -> int:
    if isinstance(value, bool) or value is None:
        raise PathGroupCreationError(f"{field} must be an integer")
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise PathGroupCreationError(f"{field} must be an integer") from exc
    if float(result) != _finite_float(value, field):
        raise PathGroupCreationError(f"{field} must be an integer")
    return result


def _finite_float(value: Any, field: str) -> float:
    if isinstance(value, bool) or value is None:
        raise PathGroupCreationError(f"{field} must be a finite number")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise PathGroupCreationError(f"{field} must be a finite number") from exc
    if not math.isfinite(result):
        raise PathGroupCreationError(f"{field} must be finite")
    return result


def _validate_finite_json(value: Any, *, path: str = "$") -> None:
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return
    if isinstance(value, int):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise PathGroupCreationError(f"{path} must be finite")
        return
    if isinstance(value, Mapping):
        for key, item in value.items():
            if not isinstance(key, str):
                raise PathGroupCreationError(f"{path} contains a non-string key")
            _validate_finite_json(item, path=f"{path}.{key}")
        return
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        for index, item in enumerate(value):
            _validate_finite_json(item, path=f"{path}[{index}]")
        return
    raise PathGroupCreationError(
        f"{path} contains unsupported JSON value type {type(value).__name__}"
    )


def _set_if_not_none(mapping: dict[str, Any], key: str, value: Any) -> None:
    if value is not None:
        mapping[key] = value


def _json_copy(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _json_copy(item) for key, item in value.items()}
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [_json_copy(item) for item in value]
    return value

__all__ = [
    "PathGroupCreationError",
]
