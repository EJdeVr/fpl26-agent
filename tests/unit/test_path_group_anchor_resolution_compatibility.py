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
        anchor_resolution.EmitThroughResolutionRecord
        is legacy.EmitThroughResolutionRecord
    )
    assert (
        anchor_resolution.EmitThroughResolutionExport
        is legacy.EmitThroughResolutionExport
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
    assert (
        anchor_resolution.parse_emit_through_resolution_output
        is legacy.parse_emit_through_resolution_output
    )

    assert callable(anchor_diagnostics.build_lazy_resolution_diagnostics)


def test_anchor_resolution_stable_constants_remain_compatible() -> None:
    assert legacy.PATH_GROUP_ANCHOR_RESOLUTION_SCHEMA == "path_group_anchor_resolution_v1"
    assert legacy.PATH_GROUP_ANCHOR_RESOLUTION_ARTIFACT == "path_group_anchor_resolution.json"
    assert (
        anchor_resolution.PATH_GROUP_ANCHOR_RESOLUTION_SCHEMA
        == legacy.PATH_GROUP_ANCHOR_RESOLUTION_SCHEMA
    )
    assert (
        anchor_resolution.EMIT_THROUGH_RESOLUTION_RECORD_PREFIX
        == "FPL26_FEATURE_EMIT_THROUGH_RESOLUTION"
    )
    assert (
        anchor_resolution.EMIT_THROUGH_RESOLUTION_EXPORT_RECORD_PREFIX
        == "FPL26_FEATURE_EMIT_THROUGH_RESOLUTION_EXPORT"
    )
    assert anchor_resolution.EMIT_THROUGH_RESOLUTION_SCHEMA == "vivado_emit_through_resolution_v1"
    assert anchor_resolution.TCL_RECORD_SCHEMA_VERSION == 1
    assert anchor_resolution.EMIT_THROUGH_STATUS_RESOLVED == "resolved"
    assert anchor_resolution.EMIT_THROUGH_STATUS_UNRESOLVED == "unresolved"
    assert anchor_resolution.EMIT_THROUGH_STATUS_AMBIGUOUS == "ambiguous"
    assert (
        anchor_candidates.EMIT_THROUGH_CANDIDATE_POLICY
        == "same_segment_sink_pin_then_source_pin_then_net_then_sink_cell_then_source_cell"
    )
    assert anchor_resolution.LAZY_EMIT_THROUGH_BATCH_SIZE == 16
    assert anchor_candidates.ANCHOR_KIND_ORDER == (
        models.ANCHOR_KIND_PIP,
        models.ANCHOR_KIND_NODE,
        models.ANCHOR_KIND_BRANCH_SIGNATURE,
        models.ANCHOR_KIND_NET_SEGMENT,
    )


def test_lazy_resolution_diagnostics_helper_stays_compact() -> None:
    diagnostics = anchor_diagnostics.build_lazy_resolution_diagnostics(
        raw_anchor_count=10,
        raw_candidate_emit_through_count=50,
        selected_anchor_count=2,
        candidate_pairs_scored=8,
        candidate_pairs_before_semantic_dedup=12,
        candidate_pairs_after_semantic_dedup=8,
        candidate_pairs_resolution_failed=1,
        resolver_batch_count=1,
        resolved_object_count=2,
        unresolved_object_count=1,
        ambiguous_object_count=0,
        batch_size=16,
        groups=[{"group_index": 0, "selected": True}],
    )

    assert set(diagnostics) == {
        "enabled",
        "raw_anchor_count",
        "raw_candidate_emit_through_count",
        "selected_anchor_count",
        "candidate_pairs_scored",
        "candidate_pairs_before_semantic_dedup",
        "candidate_pairs_after_semantic_dedup",
        "candidate_pairs_deduped_count",
        "candidate_pairs_resolution_failed",
        "resolver_batch_count",
        "resolved_object_count",
        "unresolved_object_count",
        "ambiguous_object_count",
        "batch_size",
        "groups",
    }
    assert diagnostics["candidate_pairs_deduped_count"] == 4
