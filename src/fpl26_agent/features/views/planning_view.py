from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol


PLANNING_CONTEXT_VIEW_SCHEMA_VERSION = "planning_context_view_v1"


class FeatureViewProvider(Protocol):
    def get_global_features(self) -> Mapping[str, Any]: ...
    def get_group_index(self) -> Mapping[str, Any]: ...
    def get_group_features(self, group_id: str) -> Mapping[str, Any]: ...
    def get_most_critical_group_features(self) -> Mapping[str, Any] | None: ...
    def get_overlap_features(
        self,
        left_group_id: str,
        right_group_id: str,
    ) -> Mapping[str, Any]: ...
    def get_overlap_summary_with_group_context(self) -> Mapping[str, Any]: ...
    def get_runtime_scope(self, group_ids: Sequence[str]) -> Mapping[str, Any]: ...


@dataclass(frozen=True)
class FeatureViewRequest:
    include_global: bool = False
    include_group_index: bool = False
    include_most_critical_group: bool = False
    group_ids: tuple[str, ...] = ()
    overlap_pairs: tuple[tuple[str, str], ...] = ()
    include_overlap_summary_with_group_context: bool = False
    runtime_scope_group_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class FeatureViewResponse:
    schema_version: str = PLANNING_CONTEXT_VIEW_SCHEMA_VERSION
    global_features: Mapping[str, Any] | None = None
    group_index: Mapping[str, Any] | None = None
    most_critical_group: Mapping[str, Any] | None = None
    groups: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    overlap_pairs: tuple[Mapping[str, Any], ...] = ()
    overlap_summary_with_group_context: Mapping[str, Any] | None = None
    runtime_scope: Mapping[str, Any] | None = None
    previous_attempts: tuple[Mapping[str, Any], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"schema_version": self.schema_version}
        if self.global_features is not None:
            payload["global_features"] = dict(self.global_features)
        if self.group_index is not None:
            payload["group_index"] = dict(self.group_index)
        if self.most_critical_group is not None:
            payload["most_critical_group"] = dict(self.most_critical_group)
        if self.groups:
            payload["groups"] = {
                group_id: dict(view) for group_id, view in self.groups.items()
            }
        if self.overlap_pairs:
            payload["overlap_pairs"] = [dict(view) for view in self.overlap_pairs]
        if self.overlap_summary_with_group_context is not None:
            payload["overlap_summary_with_group_context"] = dict(
                self.overlap_summary_with_group_context
            )
        if self.runtime_scope is not None:
            payload["runtime_scope"] = dict(self.runtime_scope)
        if self.previous_attempts:
            payload["previous_attempts"] = [
                dict(attempt) for attempt in self.previous_attempts
            ]
        return payload


def build_planning_context_view(
    provider: FeatureViewProvider,
    request: FeatureViewRequest,
) -> FeatureViewResponse:
    """Assemble only the compact feature views requested by a planner caller."""

    groups = {
        group_id: provider.get_group_features(group_id)
        for group_id in request.group_ids
    }
    overlap_pairs = tuple(
        provider.get_overlap_features(left_group_id, right_group_id)
        for left_group_id, right_group_id in request.overlap_pairs
    )
    return FeatureViewResponse(
        global_features=(
            provider.get_global_features() if request.include_global else None
        ),
        group_index=provider.get_group_index() if request.include_group_index else None,
        most_critical_group=(
            provider.get_most_critical_group_features()
            if request.include_most_critical_group
            else None
        ),
        groups=groups,
        overlap_pairs=overlap_pairs,
        overlap_summary_with_group_context=(
            provider.get_overlap_summary_with_group_context()
            if request.include_overlap_summary_with_group_context
            else None
        ),
        runtime_scope=(
            provider.get_runtime_scope(request.runtime_scope_group_ids)
            if request.runtime_scope_group_ids
            else None
        ),
    )
