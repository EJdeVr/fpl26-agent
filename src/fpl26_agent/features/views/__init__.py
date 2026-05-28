"""Compact feature views over existing evidence snapshots."""

from fpl26_agent.features.views.common import FeatureViewProjectionError
from fpl26_agent.features.views.global_view import (
    LLM_GLOBAL_CONTEXT_SCHEMA_VERSION,
    build_global_feature_view,
)
from fpl26_agent.features.views.group_view import (
    GROUP_FEATURE_VIEW_SCHEMA_VERSION,
    build_group_feature_view,
)
from fpl26_agent.features.views.overlap_view import (
    OVERLAP_SUMMARY_VIEW_SCHEMA_VERSION,
    PAIR_OVERLAP_VIEW_SCHEMA_VERSION,
    build_overlap_summary_view,
    build_pair_overlap_view,
)
from fpl26_agent.features.views.path_group_index_view import (
    MOST_CRITICAL_PATH_GROUP_VIEW_SCHEMA_VERSION,
    PATH_GROUP_INDEX_VIEW_SCHEMA_VERSION,
    build_most_critical_path_group_view,
    build_path_group_index_view,
)

__all__ = [
    "FeatureViewProjectionError",
    "GROUP_FEATURE_VIEW_SCHEMA_VERSION",
    "LLM_GLOBAL_CONTEXT_SCHEMA_VERSION",
    "MOST_CRITICAL_PATH_GROUP_VIEW_SCHEMA_VERSION",
    "OVERLAP_SUMMARY_VIEW_SCHEMA_VERSION",
    "PAIR_OVERLAP_VIEW_SCHEMA_VERSION",
    "PATH_GROUP_INDEX_VIEW_SCHEMA_VERSION",
    "build_group_feature_view",
    "build_global_feature_view",
    "build_most_critical_path_group_view",
    "build_overlap_summary_view",
    "build_pair_overlap_view",
    "build_path_group_index_view",
]
