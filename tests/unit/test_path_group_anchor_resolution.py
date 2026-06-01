from __future__ import annotations

import re

from dataclasses import replace

from fpl26_agent.features.path_groups import anchor_resolution as lazy_anchor_impl
from fpl26_agent.features.path_groups.anchor_candidates import (
    build_branch_anchor_candidates,
)
from fpl26_agent.features.path_groups.anchor_resolution import (
    ANCHOR_KIND_BRANCH_SIGNATURE,
    ANCHOR_KIND_NET_SEGMENT,
    ANCHOR_KIND_NODE,
    ANCHOR_KIND_PIP,
    PATH_GROUP_OVERLAP_INDEX_DIAGNOSTICS_SCHEMA,
    build_lazy_path_groups_with_anchor_resolution,
    build_path_group_overlap_index_diagnostics,
    build_resource_overlap_index,
)
from fpl26_agent.features.path_groups.anchor_candidates import (
    BranchAnchorCandidate,
    EmitThroughCandidate,
)
from fpl26_agent.features.path_groups.models import (
    BRANCH_RELATION_CONTAINS_ANCHOR,
    BRANCH_RELATION_MISSING_THROUGH_OBJECT,
    BRANCH_RELATION_SAME_THROUGH_DEFINITE_DIFFERENT_BRANCH,
    BRANCH_RELATION_SAME_THROUGH_UNKNOWN_BRANCH,
    EMIT_THROUGH_KIND_NET,
    SeedPathRecord,
)


def test_resolved_branch_segment_creates_deterministic_anchor_kinds() -> None:
    anchors = build_branch_anchor_candidates(
        seed_pool_export=_seed_pool(),
        branch_extraction_report=_branch_report(),
    )

    assert [anchor.anchor_kind for anchor in anchors] == [
        ANCHOR_KIND_PIP,
        ANCHOR_KIND_PIP,
        ANCHOR_KIND_NODE,
        ANCHOR_KIND_NODE,
        ANCHOR_KIND_NODE,
        ANCHOR_KIND_BRANCH_SIGNATURE,
        ANCHOR_KIND_NET_SEGMENT,
    ]
    assert all(re.fullmatch(r"pga_[0-9a-f]{10}", anchor.anchor_instance_id) for anchor in anchors)
    assert [anchor.resource_name for anchor in anchors[:2]] == [
        "INT_X1Y2:3->4",
        "INT_X1Y2:4->5",
    ]
    assert anchors[0].anchor_key == "pip:INT_X1Y2:3->4"
    assert anchors[-1].anchor_key == "net_segment:top/net_a|top/src1/Q|top/mid1/D"


def test_unresolved_branch_segments_do_not_create_anchors() -> None:
    report = _branch_report()
    report["segments"][0]["branch_status"] = "unresolved"
    report["segments"][0]["unresolved_reason"] = "net_unresolved"
    report["segments"][0].pop("pip_names")
    report["segments"][0].pop("node_names")
    report["segments"][0]["branch_pip_count"] = 0
    report["segments"][0]["branch_node_count"] = 0
    report["resolved_segment_count"] = 0
    report["unresolved_segment_count"] = 1

    anchors = build_branch_anchor_candidates(
        seed_pool_export=_seed_pool(),
        branch_extraction_report=report,
    )

    assert anchors == ()


def test_emit_through_candidates_are_same_segment_and_preference_ordered() -> None:
    anchors = build_branch_anchor_candidates(
        seed_pool_export=_seed_pool(),
        branch_extraction_report=_branch_report(),
    )

    candidates = anchors[0].emit_through_candidates

    assert [
        (candidate.object_kind, candidate.object_name, candidate.candidate_source)
        for candidate in candidates
    ] == [
        ("pin", "top/mid1/D", "timing_sink_pin"),
        ("pin", "top/src1/Q", "timing_source_pin"),
        ("net", "top/net_a", "segment_net"),
        ("cell", "top/mid1", "sink_pin_cell"),
        ("cell", "top/src1", "source_pin_cell"),
    ]


def test_anchor_ids_and_ordering_are_stable() -> None:
    first = build_branch_anchor_candidates(
        seed_pool_export=_seed_pool(),
        branch_extraction_report=_branch_report(),
    )
    shuffled_report = _branch_report()
    shuffled_report["segments"] = list(reversed(shuffled_report["segments"]))
    second = build_branch_anchor_candidates(
        seed_pool_export=_seed_pool(),
        branch_extraction_report=shuffled_report,
    )

    assert [anchor.anchor_instance_id for anchor in first] == [
        anchor.anchor_instance_id for anchor in second
    ]
    assert [anchor.anchor_key for anchor in first] == [anchor.anchor_key for anchor in second]


def test_anchor_resolution_selects_first_local_candidate() -> None:
    anchors = build_branch_anchor_candidates(
        seed_pool_export=_seed_pool(),
        branch_extraction_report=_branch_report(),
    )[:2]

    artifact = build_path_group_overlap_index_diagnostics(
        seed_pool_export=_seed_pool(),
        branch_extraction_report=_branch_report(),
        anchors=anchors,
    ).to_dict()

    assert artifact["schema_version"] == PATH_GROUP_OVERLAP_INDEX_DIAGNOSTICS_SCHEMA
    assert artifact["anchor_count"] == 2
    assert artifact["usable_anchor_count"] == 2
    assert artifact["unusable_anchor_count"] == 0
    assert artifact["anchors"][0]["emit_through"]["object_kind"] == "pin"
    assert artifact["anchors"][0]["emit_through"]["object_name"] == "top/mid1/D"
    assert artifact["anchors"][0]["emit_through"]["getter"] == "get_pins"
    assert artifact["selection_diagnostics"]["source"] == (
        "python_timing_and_rapidwright_evidence"
    )


def test_repeated_anchor_candidates_use_local_candidate_handles() -> None:
    anchors = build_branch_anchor_candidates(
        seed_pool_export=_seed_pool(),
        branch_extraction_report=_branch_report(),
    )[:2]

    artifact = build_path_group_overlap_index_diagnostics(
        seed_pool_export=_seed_pool(),
        branch_extraction_report=_branch_report(),
        anchors=anchors,
    ).to_dict()

    assert artifact["usable_anchor_count"] == 2
    assert [anchor["emit_through"]["object_name"] for anchor in artifact["anchors"]] == [
        "top/mid1/D",
        "top/mid1/D",
    ]


def test_lazy_selection_ranks_overlap_without_vivado_resolution() -> None:
    index = build_resource_overlap_index(
        seed_pool_export=_multi_seed_pool(),
        branch_extraction_report=_multi_branch_report(),
    )
    result = build_lazy_path_groups_with_anchor_resolution(
        seed_pool_export=_multi_seed_pool(),
        branch_extraction_report=_multi_branch_report(),
        overlap_index=index,
        requested_groups=1,
        max_group_width=4,
    )

    clustering = result.path_group_clustering.to_dict()
    anchor_resolution = result.anchor_resolution.to_dict()
    group = clustering["groups"][0]

    assert group["group_kind"] == "critical_path_branch_cluster"
    assert group["covered_seed_count"] == 2
    assert group["emit_through"]["object_kind"] == "pin"
    assert group["emit_through"]["object_name"] == "top/shared/D"
    diagnostics = anchor_resolution["overlap_index_diagnostics"]
    assert diagnostics["source"] == "python_resource_overlap_index"
    assert diagnostics["index"]["total_resources_indexed"] > anchor_resolution[
        "anchor_count"
    ]
    assert "raw_anchor_count" not in diagnostics
    assert diagnostics["groups"][0]["selected_resource"]["resource_kind"] == "pip"


def test_overlap_index_counts_resource_memberships_without_anchor_materialization() -> None:
    index = build_resource_overlap_index(
        seed_pool_export=_multi_seed_pool(),
        branch_extraction_report=_multi_branch_report(),
    )
    diagnostics = index.diagnostics()

    assert diagnostics["resource_counts_by_kind"] == {
        "branch_signature": 2,
        "net_segment": 3,
        "node": 5,
        "pip": 3,
    }
    assert diagnostics["total_resource_path_memberships"] == 19
    assert diagnostics["resources_by_seed_path_count"]["seed_path_0001"] == 7


def test_overlap_index_skips_unresolved_segments_and_counts_reasons() -> None:
    report = _branch_report()
    report["segments"][0]["branch_status"] = "unresolved"
    report["segments"][0]["unresolved_reason"] = "net_unresolved"
    report["segments"][0].pop("pip_names")
    report["segments"][0].pop("node_names")
    report["segments"][0]["branch_pip_count"] = 0
    report["segments"][0]["branch_node_count"] = 0
    report["segments"][0]["net_pip_count"] = 0
    report["resolved_segment_count"] = 0
    report["unresolved_segment_count"] = 1

    index = build_resource_overlap_index(
        seed_pool_export=_seed_pool(),
        branch_extraction_report=report,
    )
    diagnostics = index.diagnostics()

    assert diagnostics["total_resources_indexed"] == 0
    assert diagnostics["unresolved_branch_segment_count"] == 1
    assert diagnostics["unresolved_branch_segment_reason_counts"] == {
        "net_unresolved": 1
    }


def test_overlap_index_materializes_only_selected_group_evidence() -> None:
    result = build_lazy_path_groups_with_anchor_resolution(
        seed_pool_export=_multi_seed_pool(),
        branch_extraction_report=_multi_branch_report(),
        requested_groups=1,
        max_group_width=4,
    )
    anchor_resolution = result.anchor_resolution.to_dict()
    clustering = result.path_group_clustering.to_dict()
    group = clustering["groups"][0]
    diagnostics = anchor_resolution["overlap_index_diagnostics"]

    assert anchor_resolution["anchor_count"] == group["covered_seed_count"]
    assert diagnostics["materialized_group_count"] == 1
    assert diagnostics["materialized_emit_through_candidate_count"] == 10
    assert clustering["resource_overlap_index"]["total_resources_indexed"] > (
        anchor_resolution["anchor_count"]
    )


def test_overlap_index_width_cap_records_rejection_and_fallback() -> None:
    result = build_lazy_path_groups_with_anchor_resolution(
        seed_pool_export=_multi_seed_pool(),
        branch_extraction_report=_multi_branch_report(),
        requested_groups=1,
        max_group_width=1,
    )
    anchor_resolution = result.anchor_resolution.to_dict()
    clustering = result.path_group_clustering.to_dict()
    group = clustering["groups"][0]
    diagnostics = anchor_resolution["overlap_index_diagnostics"]["groups"][0]

    assert group["group_kind"] == "exact_seed_boundary"
    assert diagnostics["selected"] is False
    assert diagnostics["fallback_reason"] == "branch_width_cap_no_companion"


def _seed_pool() -> dict[str, object]:
    return {
        "path_group_seed_pool_export_schema": "path_group_seed_pool_v1",
        "source": "Vivado get_timing_paths",
        "target_clock": "clk_fpl26contest",
        "query": {
            "mode": "path_group_seed_pool",
            "setup": True,
            "max_paths_requested": 100,
            "nworst_requested": 100,
            "failing_path_count": 1,
        },
        "paths": [
            {
                "path_rank": 1,
                "slack_ns": -0.2,
                "timing_startpoint_pin": "top/src1/C",
                "timing_endpoint_pin": "top/dst1/D",
                "ordered_pins": ["top/src1/C", "top/src1/Q", "top/mid1/D", "top/dst1/D"],
                "ordered_cells": ["top/src1", "top/mid1", "top/dst1"],
                "ordered_nets": ["top/net_a"],
                "net_source_pins": ["top/src1/Q"],
                "net_sink_pins": ["top/mid1/D"],
            }
        ],
    }


def _multi_seed_pool() -> dict[str, object]:
    return {
        "path_group_seed_pool_export_schema": "path_group_seed_pool_v1",
        "source": "Vivado get_timing_paths",
        "target_clock": "clk_fpl26contest",
        "query": {
            "mode": "path_group_seed_pool",
            "setup": True,
            "max_paths_requested": 100,
            "nworst_requested": 100,
            "failing_path_count": 3,
        },
        "paths": [
            {
                "path_rank": 1,
                "slack_ns": -0.30,
                "timing_startpoint_pin": "top/src1/C",
                "timing_endpoint_pin": "top/dst1/D",
                "ordered_pins": [
                    "top/src1/C",
                    "top/src1/Q",
                    "top/shared/D",
                    "top/dst1/D",
                ],
                "ordered_cells": ["top/src1", "top/shared", "top/dst1"],
                "ordered_nets": ["top/net_a"],
                "net_source_pins": ["top/src1/Q"],
                "net_sink_pins": ["top/shared/D"],
            },
            {
                "path_rank": 2,
                "slack_ns": -0.20,
                "timing_startpoint_pin": "top/src2/C",
                "timing_endpoint_pin": "top/dst2/D",
                "ordered_pins": [
                    "top/src2/C",
                    "top/src2/Q",
                    "top/shared/D",
                    "top/dst2/D",
                ],
                "ordered_cells": ["top/src2", "top/shared", "top/dst2"],
                "ordered_nets": ["top/net_a"],
                "net_source_pins": ["top/src2/Q"],
                "net_sink_pins": ["top/shared/D"],
            },
            {
                "path_rank": 3,
                "slack_ns": -0.10,
                "timing_startpoint_pin": "top/src3/C",
                "timing_endpoint_pin": "top/dst3/D",
                "ordered_pins": ["top/src3/C", "top/src3/Q", "top/other/D"],
                "ordered_cells": ["top/src3", "top/other"],
                "ordered_nets": ["top/net_b"],
                "net_source_pins": ["top/src3/Q"],
                "net_sink_pins": ["top/other/D"],
            },
        ],
    }


def _branch_report() -> dict[str, object]:
    return {
        "schema_version": "rapidwright_path_group_branch_extraction_v1",
        "status": "ok",
        "source": "RapidWright routed DCP",
        "checkpoint_identity": {
            "path": "C:/work/design.dcp",
            "byte_count": 1234,
            "sha256": "a" * 64,
        },
        "requested_seed_path_count": 1,
        "requested_segment_count": 1,
        "resolved_segment_count": 1,
        "unresolved_segment_count": 0,
        "segments": [
            {
                "path_id": "seed_path_0001",
                "path_rank": 1,
                "segment_index": 0,
                "net_name": "top/net_a",
                "source_pin": "top/src1/Q",
                "sink_pin": "top/mid1/D",
                "branch_status": "resolved",
                "pip_names": ["INT_X1Y2:3->4", "INT_X1Y2:4->5"],
                "node_names": ["INT_X1Y2:n0", "INT_X1Y2:n1", "INT_X1Y2:n2"],
                "branch_pip_count": 2,
                "branch_node_count": 3,
                "net_pip_count": 7,
            }
        ],
        "cache_metrics": {
            "route_map_cache_hits": 0,
            "route_map_cache_misses": 1,
            "branch_cache_hits": 0,
            "branch_cache_misses": 1,
            "pips_inspected": 7,
            "max_branch_length": 2,
            "analysis_cache_cell_lookup_hits": 0,
            "analysis_cache_cell_lookup_misses": 0,
            "analysis_cache_net_lookup_hits": 0,
            "analysis_cache_net_lookup_misses": 1,
            "analysis_cache_routed_net_graph_hits": 0,
            "analysis_cache_routed_net_graph_misses": 1,
            "analysis_cache_branch_geometry_hits": 0,
            "analysis_cache_branch_geometry_misses": 1,
        },
        "limits": {
            "max_net_pips_for_branch_extraction": 4096,
            "max_branch_walk_pips": 1024,
        },
    }


def _multi_branch_report() -> dict[str, object]:
    report = _branch_report()
    report["requested_seed_path_count"] = 3
    report["requested_segment_count"] = 3
    report["resolved_segment_count"] = 3
    report["segments"] = [
        {
            "path_id": "seed_path_0001",
            "path_rank": 1,
            "segment_index": 0,
            "net_name": "top/net_a",
            "source_pin": "top/src1/Q",
            "sink_pin": "top/shared/D",
            "branch_status": "resolved",
            "pip_names": ["INT_X1Y2:3->4", "INT_X1Y2:4->5"],
            "node_names": ["INT_X1Y2:n0", "INT_X1Y2:n1", "INT_X1Y2:n2"],
            "branch_pip_count": 2,
            "branch_node_count": 3,
            "net_pip_count": 7,
        },
        {
            "path_id": "seed_path_0002",
            "path_rank": 2,
            "segment_index": 0,
            "net_name": "top/net_a",
            "source_pin": "top/src2/Q",
            "sink_pin": "top/shared/D",
            "branch_status": "resolved",
            "pip_names": ["INT_X1Y2:3->4", "INT_X1Y2:4->5"],
            "node_names": ["INT_X1Y2:n0", "INT_X1Y2:n1", "INT_X1Y2:n2"],
            "branch_pip_count": 2,
            "branch_node_count": 3,
            "net_pip_count": 7,
        },
        {
            "path_id": "seed_path_0003",
            "path_rank": 3,
            "segment_index": 0,
            "net_name": "top/net_b",
            "source_pin": "top/src3/Q",
            "sink_pin": "top/other/D",
            "branch_status": "resolved",
            "pip_names": ["INT_X9Y9:1->2"],
            "node_names": ["INT_X9Y9:n0", "INT_X9Y9:n1"],
            "branch_pip_count": 1,
            "branch_node_count": 2,
            "net_pip_count": 4,
        },
    ]
    return report


def _lazy_path(
    path_id: str,
    rank: int,
    *,
    nets: tuple[str, ...],
    pins: tuple[str, ...] = (),
    cells: tuple[str, ...] = (),
) -> lazy_anchor_impl._LazySeedPath:
    return lazy_anchor_impl._LazySeedPath(
        record=SeedPathRecord(
            path_id=path_id,
            rank=rank,
            slack=-float(rank) / 10.0,
            startpoint=f"top/src{rank}/C",
            endpoint=f"top/dst{rank}/D",
        ),
        ordered_pins=frozenset(pins),
        ordered_nets=frozenset(nets),
        ordered_cells=frozenset(cells),
    )


def _manual_anchor(
    *,
    path_id: str,
    path_rank: int,
    anchor_key: str,
    anchor_instance_id: str,
    object_name: str,
) -> BranchAnchorCandidate:
    emit_candidate = EmitThroughCandidate(
        anchor_instance_id=anchor_instance_id,
        object_kind=EMIT_THROUGH_KIND_NET,
        object_name=object_name,
        getter="get_nets",
        preference_rank=0,
        candidate_source="unit_test",
    )
    return BranchAnchorCandidate(
        anchor_instance_id=anchor_instance_id,
        anchor_key=anchor_key,
        anchor_kind=ANCHOR_KIND_PIP,
        path_id=path_id,
        path_rank=path_rank,
        segment_index=0,
        net_name=object_name,
        source_pin=f"top/src{path_rank}/Q",
        sink_pin=f"top/dst{path_rank}/D",
        resource_name=f"INT_X{path_rank}Y0:0->1",
        resource_names=(f"INT_X{path_rank}Y0:0->1",),
        resource_order=0,
        branch_pip_names=(f"INT_X{path_rank}Y0:0->1",),
        branch_node_names=(f"INT_X{path_rank}Y0:n0",),
        branch_pip_count=1,
        branch_node_count=1,
        net_pip_count=1,
        emit_through_candidates=(emit_candidate,),
    )


def _clone_anchor_with_instance_id(
    anchor: BranchAnchorCandidate,
    anchor_instance_id: str,
) -> BranchAnchorCandidate:
    return replace(
        anchor,
        anchor_instance_id=anchor_instance_id,
        emit_through_candidates=tuple(
            replace(candidate, anchor_instance_id=anchor_instance_id)
            for candidate in anchor.emit_through_candidates
        ),
    )


def _admitted_path_ids(evaluation: dict[str, object]) -> list[str]:
    admission = evaluation["admission"]
    return [path.path_id for path in admission.admitted_paths]


def _rejected_path_reasons(
    evaluation: dict[str, object],
) -> list[tuple[str, str, bool]]:
    rejected_paths = evaluation["rejected_paths"]
    return [
        (path.path_id, path.rejection_reason, path.emit_through_present)
        for path in rejected_paths
    ]
