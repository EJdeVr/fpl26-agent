from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import ClassVar, TypeAlias


@dataclass(frozen=True)
class GetGlobalFeatures:
    kind: ClassVar[str] = "get_global_features"


@dataclass(frozen=True)
class ListPathGroups:
    kind: ClassVar[str] = "list_path_groups"


@dataclass(frozen=True)
class GetMostCriticalGroupFeatures:
    kind: ClassVar[str] = "get_most_critical_group_features"


@dataclass(frozen=True)
class GetPathGroupFeatures:
    group_id: str
    kind: ClassVar[str] = "get_path_group_features"

    def __post_init__(self) -> None:
        object.__setattr__(self, "group_id", _group_id(self.group_id, "group_id"))


@dataclass(frozen=True)
class GetOverlapSummary:
    kind: ClassVar[str] = "get_overlap_summary"


@dataclass(frozen=True)
class GetOverlapFeatures:
    left_group_id: str
    right_group_id: str
    kind: ClassVar[str] = "get_overlap_features"

    def __post_init__(self) -> None:
        left = _group_id(self.left_group_id, "left_group_id")
        right = _group_id(self.right_group_id, "right_group_id")
        if left == right:
            raise ValueError("left_group_id and right_group_id must differ")
        object.__setattr__(self, "left_group_id", left)
        object.__setattr__(self, "right_group_id", right)


@dataclass(frozen=True)
class GetRuntimeScope:
    group_ids: tuple[str, ...]
    kind: ClassVar[str] = "get_runtime_scope"

    def __post_init__(self) -> None:
        group_ids = _group_ids(self.group_ids, field="group_ids")
        if not group_ids:
            raise ValueError("group_ids must not be empty")
        object.__setattr__(self, "group_ids", group_ids)


PlannerBoundaryRequest: TypeAlias = (
    GetGlobalFeatures
    | ListPathGroups
    | GetMostCriticalGroupFeatures
    | GetPathGroupFeatures
    | GetOverlapSummary
    | GetOverlapFeatures
    | GetRuntimeScope
)


def request_kind(request: object) -> str:
    kind = getattr(type(request), "kind", None)
    if isinstance(kind, str) and kind:
        return kind
    return type(request).__name__


def _group_ids(value: object, *, field: str) -> tuple[str, ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise ValueError(f"{field} must be a sequence of group IDs")
    result: list[str] = []
    seen: set[str] = set()
    for index, item in enumerate(value):
        group_id = _group_id(item, f"{field}[{index}]")
        if group_id in seen:
            raise ValueError(f"{field} contains duplicate group ID {group_id!r}")
        result.append(group_id)
        seen.add(group_id)
    return tuple(result)


def _group_id(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value.strip()
