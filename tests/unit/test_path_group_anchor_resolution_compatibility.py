from __future__ import annotations

import fpl26_agent.features.path_group_anchor_resolution as legacy
from fpl26_agent.features.path_groups import anchor_candidates
from fpl26_agent.features.path_groups import anchor_diagnostics
from fpl26_agent.features.path_groups import anchor_resolution
from fpl26_agent.features.path_groups import models


def test_legacy_anchor_resolution_all_names_remain_importable() -> None:
    missing = [name for name in legacy.__all__ if not hasattr(legacy, name)]

    assert missing == []


def test_anchor_resolution_owner_modules_export_public_surface() -> None:
    assert anchor_candidates.EmitThroughCandidate is legacy.EmitThroughCandidate
    assert anchor_candidates.BranchAnchorCandidate is legacy.BranchAnchorCandidate
    assert (
        anchor_candidates.PathGroupAnchorResolutionError
        is legacy.PathGroupAnchorResolutionError
    )
    assert (
        anchor_candidates.build_branch_anchor_candidates
        is legacy.build_branch_anchor_candidates
    )

    assert (
        anchor_resolution.LazyPathGroupResolutionResult
        is legacy.LazyPathGroupResolutionResult
    )
    assert (
        anchor_resolution.PathGroupBranchAnchorResolution
        is legacy.PathGroupBranchAnchorResolution
    )
    assert (
        anchor_resolution.build_lazy_path_groups_with_anchor_resolution
        is legacy.build_lazy_path_groups_with_anchor_resolution
    )
    assert (
        anchor_resolution.build_path_group_anchor_resolution
        is legacy.build_path_group_anchor_resolution
    )
    assert anchor_resolution.build_resource_overlap_index is legacy.build_resource_overlap_index

    assert callable(anchor_diagnostics.build_overlap_index_diagnostics)


def test_anchor_resolution_stable_constants_remain_compatible() -> None:
    assert legacy.PATH_GROUP_ANCHOR_RESOLUTION_SCHEMA == "path_group_anchor_resolution_v1"
    assert legacy.PATH_GROUP_ANCHOR_RESOLUTION_ARTIFACT == "path_group_anchor_resolution.json"
    assert (
        anchor_resolution.PATH_GROUP_ANCHOR_RESOLUTION_SCHEMA
        == legacy.PATH_GROUP_ANCHOR_RESOLUTION_SCHEMA
    )
    assert (
        anchor_candidates.EMIT_THROUGH_CANDIDATE_POLICY
        == "same_segment_sink_pin_then_source_pin_then_net_then_sink_cell_then_source_cell"
    )
    assert anchor_candidates.ANCHOR_KIND_ORDER == (
        models.ANCHOR_KIND_PIP,
        models.ANCHOR_KIND_NODE,
        models.ANCHOR_KIND_BRANCH_SIGNATURE,
        models.ANCHOR_KIND_NET_SEGMENT,
    )


def test_overlap_index_diagnostics_helper_stays_compact() -> None:
    diagnostics = anchor_diagnostics.build_overlap_index_diagnostics(
        index={
            "total_resources_indexed": 10,
            "total_resource_path_memberships": 20,
        },
        selected_anchor_count=2,
        materialized_emit_through_candidate_count=8,
        groups=[{"group_index": 0, "selected": True}],
    )

    assert set(diagnostics) == {
        "enabled",
        "source",
        "index",
        "selected_anchor_count",
        "materialized_emit_through_candidate_count",
        "materialized_group_count",
        "groups",
    }
    assert diagnostics["materialized_emit_through_candidate_count"] == 8
