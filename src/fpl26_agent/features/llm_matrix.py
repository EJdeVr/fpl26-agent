from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from fpl26_agent.features.views.common import (
    FeatureViewProjectionError,
    candidate_path_group_snapshot_payload,
    mapping,
    non_negative_int,
    sequence,
    string,
)
from fpl26_agent.features.views.global_view import (
    LLM_GLOBAL_CONTEXT_SCHEMA_VERSION,
    build_global_feature_view,
)
from fpl26_agent.features.views.group_view import project_group_feature_entry
from fpl26_agent.features.views.overlap_view import (
    project_overlap_context_with_group_context_for_matrix,
)

LLM_CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION = (
    "llm_physopt_candidate_path_group_snapshot_v5"
)


class LlmFeatureMatrixError(ValueError):
    """Raised when a full feature snapshot cannot be projected for LLM use."""


def build_llm_feature_matrix(
    snapshot: Mapping[str, Any] | Any,
    *,
    require_hold_slack: bool = True,
) -> dict[str, Any]:
    """Project the full internal evidence snapshot to the pruned LLM matrix."""

    return {
        "global_context": build_llm_global_context(snapshot),
        "candidate_path_group_snapshot": build_llm_candidate_path_group_snapshot(
            snapshot,
            require_hold_slack=require_hold_slack,
        ),
    }


def build_llm_global_context(
    snapshot_or_global_context: Mapping[str, Any] | Any,
    *,
    benchmark_id: str | None = None,
) -> dict[str, Any]:
    """Project only the once-per-session global context for LLM use."""

    try:
        return build_global_feature_view(
            snapshot_or_global_context,
            benchmark_id=benchmark_id,
        )
    except FeatureViewProjectionError as exc:
        raise LlmFeatureMatrixError(str(exc)) from exc


def build_llm_candidate_path_group_snapshot(
    snapshot_or_candidate_path_group_snapshot: Mapping[str, Any] | Any,
    *,
    require_hold_slack: bool = True,
) -> dict[str, Any]:
    """Project only the per-iteration candidate path group snapshot for LLM use."""

    try:
        candidate_snapshot = candidate_path_group_snapshot_payload(
            snapshot_or_candidate_path_group_snapshot
        )
        return _project_candidate_snapshot(
            candidate_snapshot,
            require_hold_slack=require_hold_slack,
        )
    except FeatureViewProjectionError as exc:
        raise LlmFeatureMatrixError(str(exc)) from exc


def _project_candidate_snapshot(
    snapshot: Mapping[str, Any],
    *,
    require_hold_slack: bool,
) -> dict[str, Any]:
    groups = sequence(snapshot.get("candidate_path_groups"), "candidate_path_groups")
    projected_groups: list[dict[str, Any]] = []
    rank_by_group_id: dict[str, int] = {}
    for index, group_value in enumerate(groups):
        group = mapping(group_value, f"candidate_path_groups[{index}]")
        candidate_group_id = string(
            group.get("candidate_group_id"),
            f"candidate_path_groups[{index}].candidate_group_id",
        )
        rank = _criticality_rank(group, fallback=index + 1)
        rank_by_group_id[candidate_group_id] = rank
        projected_groups.append(
            project_group_feature_entry(
                group,
                candidate_group_id=candidate_group_id,
                criticality_rank=rank,
                require_hold_slack=require_hold_slack,
            )
        )

    return {
        "schema_version": LLM_CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION,
        "iteration": non_negative_int(snapshot.get("iteration", 0), "iteration"),
        "candidate_path_groups": projected_groups,
        "cross_group_context": project_overlap_context_with_group_context_for_matrix(
            snapshot.get("cross_group_context"),
            projected_groups=projected_groups,
        ),
    }


def _criticality_rank(group: Mapping[str, Any], *, fallback: int) -> int:
    value = group.get("current_rank", fallback)
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise FeatureViewProjectionError("current_rank must be a positive integer")
    return value
