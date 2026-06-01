from __future__ import annotations

from fpl26_agent.features.extraction import _build_seed_clustering_checkpoint
from fpl26_agent.features.path_group_branch_extraction import (
    validate_path_group_branch_extraction_report,
)
from fpl26_agent.features.path_groups.anchor_resolution import (
    build_lazy_path_groups_with_anchor_resolution,
)
from fpl26_agent.features.path_group_creation import (
    GROUP_KIND_EXACT_SEED_BOUNDARY,
    MAX_GROUP_WIDTH,
    PathGroupBranchClustering,
)
from fpl26_agent.features.path_groups.generated_tcl import (
    render_generated_path_groups_tcl,
)
from fpl26_agent.features.path_group_emit_through_resolution import (
    EmitThroughResolutionAttempt,
    PathGroupEmitThroughResolutionExport,
)
from fpl26_agent.features.vivado_timing import (
    VivadoPathGroupSeedPoolExport,
    VivadoPathGroupSeedRecord,
)


def test_seed_clustering_checkpoint_accepts_python_branch_clusters() -> None:
    seed_pool = _seed_pool()
    branch_report = validate_path_group_branch_extraction_report(_branch_report())
    result = build_lazy_path_groups_with_anchor_resolution(
        seed_pool_export=seed_pool,
        branch_extraction_report=branch_report,
        requested_groups=1,
        max_group_width=MAX_GROUP_WIDTH,
    )
    generated_tcl = render_generated_path_groups_tcl(result.path_group_clustering)
    emit_through_resolution = _successful_resolution(generated_tcl)

    checkpoint = _build_seed_clustering_checkpoint(
        seed_pool_export=seed_pool,
        branch_extraction_report=branch_report,
        anchor_resolution=result.anchor_resolution,
        path_group_clustering=result.path_group_clustering,
        generated_tcl=generated_tcl,
        emit_through_resolution=emit_through_resolution,
        operations=(
            {"operation": "export_timing_truth_snapshot"},
            {"operation": "create_path_group_clusters"},
        ),
    )

    assert checkpoint["status"] == "ok"
    assert checkpoint["pg_auto_0_contains_absolute_worst"] is True
    assert checkpoint["clustered_group_count"] == 1
    assert checkpoint["exact_seed_boundary_group_count"] == 0
    assert checkpoint["selected_emit_through_count"] > 0
    assert "resolve_path_group_emit_through_objects" not in checkpoint[
        "timeline_operation_names"
    ]
    assert not [check for check in checkpoint["checks"] if check["status"] == "fail"]


def test_seed_clustering_checkpoint_accepts_exact_seed_boundary_fallback() -> None:
    seed_pool = _seed_pool()
    branch_report = validate_path_group_branch_extraction_report(
        {
            **_branch_report(),
            "requested_segment_count": 0,
            "resolved_segment_count": 0,
            "segments": [],
        }
    )
    result = build_lazy_path_groups_with_anchor_resolution(
        seed_pool_export=seed_pool,
        branch_extraction_report=branch_report,
        requested_groups=1,
        max_group_width=MAX_GROUP_WIDTH,
    )
    group = result.path_group_clustering.to_dict()["groups"][0]
    generated_tcl = render_generated_path_groups_tcl(result.path_group_clustering)
    emit_through_resolution = _successful_resolution(generated_tcl)

    checkpoint = _build_seed_clustering_checkpoint(
        seed_pool_export=seed_pool,
        branch_extraction_report=branch_report,
        anchor_resolution=result.anchor_resolution,
        path_group_clustering=result.path_group_clustering,
        generated_tcl=generated_tcl,
        emit_through_resolution=emit_through_resolution,
        operations=({"operation": "create_path_group_clusters"},),
    )

    assert group["group_kind"] == GROUP_KIND_EXACT_SEED_BOUNDARY
    assert group["emit_through"] is None
    assert checkpoint["status"] == "ok"
    assert checkpoint["exact_seed_boundary_group_count"] == 1
    assert checkpoint["pg_auto_0_contains_absolute_worst"] is True


def test_seed_clustering_checkpoint_fails_when_worst_seed_is_not_covered() -> None:
    seed_pool = _seed_pool()
    branch_report = validate_path_group_branch_extraction_report(_branch_report())
    result = build_lazy_path_groups_with_anchor_resolution(
        seed_pool_export=seed_pool,
        branch_extraction_report=branch_report,
        requested_groups=1,
        max_group_width=MAX_GROUP_WIDTH,
    )
    clustering_payload = result.path_group_clustering.to_dict()
    group = clustering_payload["groups"][0]
    group["seed_path_id"] = "seed_path_0002"
    group["seed_path"] = {
        **group["seed_path"],
        "path_id": "seed_path_0002",
        "rank": 2,
        "slack": -0.5,
        "startpoint": "top/start2/C",
        "endpoint": "top/end2/D",
    }
    group["seed_rank"] = 2
    group["covered_seed_path_ids"] = ["seed_path_0002"]
    group["covered_seed_paths"] = [
        {
            **group["covered_seed_paths"][0],
            "path_id": "seed_path_0002",
            "rank": 2,
            "slack": -0.5,
            "startpoint": "top/start2/C",
            "endpoint": "top/end2/D",
        }
    ]
    group["from_set"] = ["top/start2/C"]
    group["to_set"] = ["top/end2/D"]
    group["group_width"] = 1
    clustering_payload["covered_seed_path_ids"] = ["seed_path_0002"]
    path_group_clustering = PathGroupBranchClustering(clustering_payload)
    generated_tcl = render_generated_path_groups_tcl(path_group_clustering)
    emit_through_resolution = _successful_resolution(generated_tcl)

    checkpoint = _build_seed_clustering_checkpoint(
        seed_pool_export=seed_pool,
        branch_extraction_report=branch_report,
        anchor_resolution=result.anchor_resolution,
        path_group_clustering=path_group_clustering,
        generated_tcl=generated_tcl,
        emit_through_resolution=emit_through_resolution,
        operations=({"operation": "create_path_group_clusters"},),
    )

    assert checkpoint["status"] == "failed"
    assert _check(checkpoint, "pg_auto_0_contains_absolute_worst")["status"] == "fail"


def _seed_pool() -> VivadoPathGroupSeedPoolExport:
    return VivadoPathGroupSeedPoolExport(
        target_clock="clk_fpl26contest",
        query_mode="path_group_seed_pool",
        setup=True,
        max_paths_requested=500,
        nworst_requested=500,
        unique_pins=True,
        sort_by="slack",
        slack_lesser_than=0.0,
        slack_filter_applied_in="vivado",
        no_report_unconstrained=True,
        timing_path_max_ordered_pins=1024,
        queried_path_count=2,
        failing_path_count=2,
        filtered_non_failing_path_count=0,
        paths=(
            _seed_record(1, -1.0, "top/src1/Q"),
            _seed_record(2, -0.5, "top/src2/Q"),
        ),
    )


def _seed_record(rank: int, slack: float, source_pin: str) -> VivadoPathGroupSeedRecord:
    return VivadoPathGroupSeedRecord(
        path_rank=rank,
        slack_ns=slack,
        requirement_ns=1.0,
        datapath_delay_ns=2.0,
        net_delay_ns=1.0,
        logic_delay_ns=1.0,
        net_delay_percent=50.0,
        logic_delay_percent=50.0,
        logic_levels=3,
        setup_clock_skew_ns=0.0,
        original_vivado_clock_group="clk_fpl26contest",
        timing_startpoint_pin=f"top/start{rank}/C",
        timing_endpoint_pin=f"top/end{rank}/D",
        ordered_pins=(f"top/start{rank}/C", source_pin, "top/shared/D", f"top/end{rank}/D"),
    )


def _branch_report() -> dict[str, object]:
    segments = [
        _branch_segment(1, "top/src1/Q"),
        _branch_segment(2, "top/src2/Q"),
    ]
    return {
        "schema_version": "rapidwright_path_group_branch_extraction_v1",
        "status": "ok",
        "source": "RapidWright routed DCP",
        "checkpoint_identity": {
            "path": "C:/work/design.dcp",
            "byte_count": 123,
            "sha256": "a" * 64,
        },
        "requested_seed_path_count": 2,
        "requested_segment_count": len(segments),
        "resolved_segment_count": len(segments),
        "unresolved_segment_count": 0,
        "segments": segments,
        "cache_metrics": {
            "route_map_cache_hits": 0,
            "route_map_cache_misses": 2,
            "branch_cache_hits": 0,
            "branch_cache_misses": 2,
            "pips_inspected": 2,
            "max_branch_length": 1,
            "analysis_cache_cell_lookup_hits": 0,
            "analysis_cache_cell_lookup_misses": 0,
            "analysis_cache_net_lookup_hits": 0,
            "analysis_cache_net_lookup_misses": 2,
            "analysis_cache_routed_net_graph_hits": 0,
            "analysis_cache_routed_net_graph_misses": 2,
            "analysis_cache_branch_geometry_hits": 0,
            "analysis_cache_branch_geometry_misses": 2,
        },
        "limits": {
            "max_net_pips_for_branch_extraction": 4096,
            "max_branch_walk_pips": 1024,
        },
    }


def _branch_segment(rank: int, source_pin: str) -> dict[str, object]:
    return {
        "path_id": f"seed_path_{rank:04d}",
        "path_rank": rank,
        "segment_index": 0,
        "net_name": "top/shared_net",
        "source_pin": source_pin,
        "sink_pin": "top/shared/D",
        "branch_status": "resolved",
        "pip_names": ("INT_X1Y1:A->B",),
        "node_names": ("INT_X1Y1:N0", "INT_X1Y1:N1"),
        "branch_pip_count": 1,
        "branch_node_count": 2,
        "net_pip_count": 2,
    }


def _successful_resolution(
    generated_tcl,
) -> PathGroupEmitThroughResolutionExport:
    attempts = []
    for group in generated_tcl.groups:
        group_payload = group.to_dict()
        is_exact = group_payload["group_kind"] == GROUP_KIND_EXACT_SEED_BOUNDARY
        emit_through = group_payload["emit_through"]
        if not is_exact:
            attempts.append(
                EmitThroughResolutionAttempt(
                    group_name=group_payload["group_name"],
                    candidate_index=0,
                    emit_through=emit_through,
                    status="ok",
                    through_count=1,
                    resolved_object_name=emit_through["object_name"],
                )
            )
    return PathGroupEmitThroughResolutionExport(
        attempts=tuple(attempts),
        finalized_group_count=generated_tcl.group_count,
        clustered_group_count=len(attempts),
        exact_seed_boundary_group_count=generated_tcl.group_count - len(attempts),
        fallback_group_count=0,
    )


def _check(checkpoint: dict[str, object], name: str) -> dict[str, str]:
    return next(check for check in checkpoint["checks"] if check["name"] == name)
