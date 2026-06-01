from __future__ import annotations

from dataclasses import replace
import re

import pytest

from fpl26_agent.features.path_groups import anchor_resolution as lazy_anchor_impl
from fpl26_agent.features.path_group_anchor_resolution import (
    ANCHOR_KIND_BRANCH_SIGNATURE,
    ANCHOR_KIND_NET_SEGMENT,
    ANCHOR_KIND_NODE,
    ANCHOR_KIND_PIP,
    EMIT_THROUGH_STATUS_AMBIGUOUS,
    EMIT_THROUGH_STATUS_RESOLVED,
    EMIT_THROUGH_STATUS_UNRESOLVED,
    PATH_GROUP_ANCHOR_RESOLUTION_SCHEMA,
    PathGroupAnchorResolutionError,
    EmitThroughResolutionExport,
    EmitThroughResolutionRecord,
    build_branch_anchor_candidates,
    build_lazy_path_groups_with_anchor_resolution,
    build_path_group_anchor_resolution,
    parse_emit_through_resolution_output,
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


def test_resolver_selects_first_resolved_non_ambiguous_candidate() -> None:
    anchors = build_branch_anchor_candidates(
        seed_pool_export=_seed_pool(),
        branch_extraction_report=_branch_report(),
    )[:2]
    resolution = parse_emit_through_resolution_output(
        _resolution_output(
            anchors,
            per_anchor_status={
                anchors[0].anchor_instance_id: {
                    ("pin", "top/mid1/D"): EMIT_THROUGH_STATUS_UNRESOLVED,
                    ("pin", "top/src1/Q"): EMIT_THROUGH_STATUS_RESOLVED,
                },
                anchors[1].anchor_instance_id: {
                    ("pin", "top/mid1/D"): EMIT_THROUGH_STATUS_AMBIGUOUS,
                },
            },
        )
    )

    artifact = build_path_group_anchor_resolution(
        seed_pool_export=_seed_pool(),
        branch_extraction_report=_branch_report(),
        anchors=anchors,
        emit_through_resolution=resolution,
    ).to_dict()

    assert artifact["schema_version"] == PATH_GROUP_ANCHOR_RESOLUTION_SCHEMA
    assert artifact["anchor_count"] == 2
    assert artifact["usable_anchor_count"] == 1
    assert artifact["unusable_anchor_count"] == 1
    assert artifact["anchors"][0]["emit_through"]["object_kind"] == "pin"
    assert artifact["anchors"][0]["emit_through"]["object_name"] == "top/src1/Q"
    assert artifact["anchors"][0]["emit_through"]["getter"] == "get_pins"
    assert artifact["anchors"][1]["unusable_reason"] == "emit_through_ambiguous"


def test_object_level_resolution_records_apply_to_repeated_anchor_candidates() -> None:
    anchors = build_branch_anchor_candidates(
        seed_pool_export=_seed_pool(),
        branch_extraction_report=_branch_report(),
    )[:2]
    first_anchor = anchors[0]
    resolution = parse_emit_through_resolution_output(
        _resolution_output(
            (first_anchor,),
            per_anchor_status={
                first_anchor.anchor_instance_id: {
                    ("pin", "top/mid1/D"): EMIT_THROUGH_STATUS_RESOLVED,
                },
            },
        )
    )

    artifact = build_path_group_anchor_resolution(
        seed_pool_export=_seed_pool(),
        branch_extraction_report=_branch_report(),
        anchors=anchors,
        emit_through_resolution=resolution,
    ).to_dict()

    assert artifact["usable_anchor_count"] == 2
    assert [anchor["emit_through"]["object_name"] for anchor in artifact["anchors"]] == [
        "top/mid1/D",
        "top/mid1/D",
    ]


def test_parser_accepts_resolution_output_for_pin_net_cell_and_failures() -> None:
    output = "\n".join(
        [
            "FPL26_FEATURE_EMIT_THROUGH_RESOLUTION_EXPORT "
            "schema_version=1 status=ok source=Vivado%20get_pins/get_nets/get_cells "
            "requested_object_count=5 unique_lookup_count=5 resolved_object_count=3 "
            "unresolved_object_count=1 ambiguous_object_count=1",
            _resolution_record("a1", "pin", "top/a/D", "get_pins", "resolved", "top/a/D", "top/a/D", 1),
            _resolution_record("a2", "net", "top/net", "get_nets", "resolved", "top/net", "top/net", 1),
            _resolution_record("a3", "cell", "top/cell", "get_cells", "resolved", "top/cell", "top/cell", 1),
            _resolution_record("a4", "pin", "top/missing/D", "get_pins", "unresolved", "", "-", 0),
            _resolution_record("a5", "pin", "top/amb/D", "get_pins", "ambiguous", "", "top/amb/D|top/amb_dup/D", 2),
        ]
    )

    export = parse_emit_through_resolution_output(output)

    assert export.requested_object_count == 5
    assert export.resolved_object_count == 3
    assert export.unresolved_object_count == 1
    assert export.ambiguous_object_count == 1


@pytest.mark.parametrize(
    ("mutate", "match"),
    (
        (lambda lines: lines.pop(0), "Missing"),
        (lambda lines: lines.insert(1, lines[0]), "Duplicate"),
        (
            lambda lines: lines.__setitem__(1, lines[1].replace("object_kind=pin", "object_kind=port")),
            "object_kind",
        ),
        (
            lambda lines: lines.__setitem__(1, lines[1].replace("getter=get_pins", "getter=get_cells")),
            "getter",
        ),
        (
            lambda lines: lines.__setitem__(1, lines[1].replace("status=resolved", "status=maybe")),
            "status",
        ),
        (
            lambda lines: lines.__setitem__(0, lines[0].replace("resolved_object_count=1", "resolved_object_count=2")),
            "counts",
        ),
        (lambda lines: lines.append(lines[1]), "duplicate"),
    ),
)
def test_parser_rejects_malformed_resolution_output(mutate, match: str) -> None:
    lines = [
        "FPL26_FEATURE_EMIT_THROUGH_RESOLUTION_EXPORT "
        "schema_version=1 status=ok source=Vivado%20get_pins/get_nets/get_cells "
        "requested_object_count=1 unique_lookup_count=1 resolved_object_count=1 "
        "unresolved_object_count=0 ambiguous_object_count=0",
        _resolution_record("a1", "pin", "top/a/D", "get_pins", "resolved", "top/a/D", "top/a/D", 1),
    ]
    mutate(lines)

    with pytest.raises(PathGroupAnchorResolutionError, match=match):
        parse_emit_through_resolution_output("\n".join(lines))


def test_lazy_resolution_ranks_overlap_before_vivado_resolution() -> None:
    requested: list[tuple[str, str]] = []

    def resolver(candidates):
        records = []
        for candidate in candidates:
            key = (candidate.object_kind, candidate.object_name)
            requested.append(key)
            status = (
                EMIT_THROUGH_STATUS_RESOLVED
                if key == ("net", "top/net_a")
                else EMIT_THROUGH_STATUS_UNRESOLVED
            )
            records.append(
                EmitThroughResolutionRecord(
                    anchor_instance_id=candidate.anchor_instance_id,
                    object_kind=candidate.object_kind,
                    object_name=candidate.object_name,
                    getter=candidate.getter,
                    status=status,
                    resolved_name=candidate.object_name
                    if status == EMIT_THROUGH_STATUS_RESOLVED
                    else None,
                    resolved_names=(candidate.object_name,)
                    if status == EMIT_THROUGH_STATUS_RESOLVED
                    else (),
                    resolved_count=1
                    if status == EMIT_THROUGH_STATUS_RESOLVED
                    else 0,
                )
            )
        return EmitThroughResolutionExport(
            requested_object_count=len(records),
            unique_lookup_count=len(records),
            resolved_object_count=sum(
                1 for record in records if record.status == EMIT_THROUGH_STATUS_RESOLVED
            ),
            unresolved_object_count=sum(
                1 for record in records if record.status == EMIT_THROUGH_STATUS_UNRESOLVED
            ),
            ambiguous_object_count=0,
            records=tuple(records),
        )

    result = build_lazy_path_groups_with_anchor_resolution(
        None,
        seed_pool_export=_multi_seed_pool(),
        branch_extraction_report=_multi_branch_report(),
        requested_groups=1,
        max_group_width=4,
        batch_size=1,
        emit_through_resolver=resolver,
    )

    clustering = result.path_group_clustering.to_dict()
    anchor_resolution = result.anchor_resolution.to_dict()
    group = clustering["groups"][0]

    assert requested == [("pin", "top/shared/D"), ("net", "top/net_a")]
    assert group["group_kind"] == "critical_path_branch_cluster"
    assert group["covered_seed_count"] == 2
    assert group["emit_through"]["object_kind"] == "net"
    assert group["emit_through"]["object_name"] == "top/net_a"
    assert anchor_resolution["lazy_resolution_diagnostics"]["resolver_batch_count"] == 2
    diagnostics = anchor_resolution["lazy_resolution_diagnostics"]
    assert diagnostics["candidate_pairs_before_semantic_dedup"] >= (
        diagnostics["candidate_pairs_after_semantic_dedup"]
    )
    assert diagnostics["candidate_pairs_deduped_count"] == (
        diagnostics["candidate_pairs_before_semantic_dedup"]
        - diagnostics["candidate_pairs_after_semantic_dedup"]
    )
    assert anchor_resolution["lazy_resolution_diagnostics"]["raw_anchor_count"] > (
        anchor_resolution["anchor_count"]
    )


def test_lazy_anchor_semantic_dedup_keeps_deterministic_representative() -> None:
    preferred = _manual_anchor(
        path_id="seed_path_0001",
        path_rank=1,
        anchor_key="pip:shared",
        anchor_instance_id="anchor_a",
        object_name="top/shared",
    )
    duplicate = _manual_anchor(
        path_id="seed_path_0001",
        path_rank=1,
        anchor_key="pip:shared",
        anchor_instance_id="anchor_z",
        object_name="top/shared",
    )

    deduped = lazy_anchor_impl._dedupe_lazy_anchor_emit_candidates(
        (duplicate, preferred),
    )

    assert len(deduped) == 1
    assert deduped[0][0].anchor_instance_id == "anchor_a"
    assert lazy_anchor_impl._lazy_anchor_emit_candidate_semantic_key(
        deduped[0][0],
        deduped[0][1],
    ) == (
        ANCHOR_KIND_PIP,
        "pip:shared",
        EMIT_THROUGH_KIND_NET,
        "top/shared",
    )


def test_lazy_anchor_semantic_dedup_preserves_different_anchor_keys() -> None:
    left = _manual_anchor(
        path_id="seed_path_0001",
        path_rank=1,
        anchor_key="pip:left",
        anchor_instance_id="anchor_left",
        object_name="top/shared",
    )
    right = _manual_anchor(
        path_id="seed_path_0001",
        path_rank=1,
        anchor_key="pip:right",
        anchor_instance_id="anchor_right",
        object_name="top/shared",
    )

    deduped = lazy_anchor_impl._dedupe_lazy_anchor_emit_candidates((right, left))

    assert len(deduped) == 2
    assert {
        lazy_anchor_impl._lazy_anchor_emit_candidate_semantic_key(anchor, candidate)
        for anchor, candidate in deduped
    } == {
        (ANCHOR_KIND_PIP, "pip:left", EMIT_THROUGH_KIND_NET, "top/shared"),
        (ANCHOR_KIND_PIP, "pip:right", EMIT_THROUGH_KIND_NET, "top/shared"),
    }


def test_lazy_clustering_semantic_dedup_preserves_duplicate_anchor_result() -> None:
    base_anchors = build_branch_anchor_candidates(
        seed_pool_export=_multi_seed_pool(),
        branch_extraction_report=_multi_branch_report(),
    )
    duplicate = _clone_anchor_with_instance_id(base_anchors[0], "zz_duplicate_anchor")

    base_result = build_lazy_path_groups_with_anchor_resolution(
        None,
        seed_pool_export=_multi_seed_pool(),
        branch_extraction_report=_multi_branch_report(),
        anchors=base_anchors,
        requested_groups=1,
        max_group_width=4,
        batch_size=1,
        emit_through_resolver=_net_a_resolver,
    )
    duplicate_result = build_lazy_path_groups_with_anchor_resolution(
        None,
        seed_pool_export=_multi_seed_pool(),
        branch_extraction_report=_multi_branch_report(),
        anchors=(duplicate, *base_anchors),
        requested_groups=1,
        max_group_width=4,
        batch_size=1,
        emit_through_resolver=_net_a_resolver,
    )

    base_group = base_result.path_group_clustering.to_dict()["groups"][0]
    duplicate_group = duplicate_result.path_group_clustering.to_dict()["groups"][0]
    duplicate_diagnostics = duplicate_result.anchor_resolution.to_dict()[
        "lazy_resolution_diagnostics"
    ]

    assert duplicate_group["group_kind"] == base_group["group_kind"]
    assert duplicate_group["covered_seed_path_ids"] == base_group["covered_seed_path_ids"]
    assert duplicate_group["group_width"] == base_group["group_width"]
    assert duplicate_group["from_set"] == base_group["from_set"]
    assert duplicate_group["to_set"] == base_group["to_set"]
    assert duplicate_group["emit_through"] == base_group["emit_through"]
    assert duplicate_diagnostics["candidate_pairs_before_semantic_dedup"] > (
        duplicate_diagnostics["candidate_pairs_after_semantic_dedup"]
    )
    assert duplicate_diagnostics["candidate_pairs_deduped_count"] > 0


def test_lazy_anchor_bitset_evaluator_matches_scan_reference_relations() -> None:
    seed = _lazy_path("seed_path_0001", 1, nets=("top/shared",))
    same_anchor = _lazy_path("seed_path_0002", 2, nets=("top/shared",))
    different_branch = _lazy_path("seed_path_0003", 3, nets=("top/shared",))
    unknown_branch = _lazy_path("seed_path_0004", 4, nets=("top/shared",))
    missing_object = _lazy_path("seed_path_0005", 5, nets=("top/other",))
    unordered_paths = (
        different_branch,
        missing_object,
        seed,
        unknown_branch,
        same_anchor,
    )
    anchor = _manual_anchor(
        path_id=seed.record.path_id,
        path_rank=seed.record.rank,
        anchor_key="pip:shared",
        anchor_instance_id="anchor_seed",
        object_name="top/shared",
    )
    anchors_by_path = {
        seed.record.path_id: (anchor,),
        same_anchor.record.path_id: (
            _manual_anchor(
                path_id=same_anchor.record.path_id,
                path_rank=same_anchor.record.rank,
                anchor_key="pip:shared",
                anchor_instance_id="anchor_same",
                object_name="top/shared",
            ),
        ),
        different_branch.record.path_id: (
            _manual_anchor(
                path_id=different_branch.record.path_id,
                path_rank=different_branch.record.rank,
                anchor_key="pip:different",
                anchor_instance_id="anchor_different",
                object_name="top/shared",
            ),
        ),
    }
    emit_candidate = anchor.emit_through_candidates[0]
    lazy_index = lazy_anchor_impl._LazyAnchorIndex.build(
        uncovered_seed_paths=unordered_paths,
        anchors_by_path=anchors_by_path,
    )

    scan = lazy_anchor_impl._evaluate_lazy_anchor_emit_pair_scan_reference(
        seed_path=seed,
        anchor=anchor,
        emit_candidate=emit_candidate,
        uncovered_seed_paths=unordered_paths,
        anchors_by_path=anchors_by_path,
        max_group_width=25,
    )
    indexed = lazy_anchor_impl._evaluate_lazy_anchor_emit_pair_indexed(
        seed_path=seed,
        anchor=anchor,
        emit_candidate=emit_candidate,
        lazy_index=lazy_index,
        max_group_width=25,
    )

    assert scan is not None
    assert indexed is not None
    assert indexed["relation_counts"] == scan["relation_counts"] == {
        BRANCH_RELATION_CONTAINS_ANCHOR: 1,
        BRANCH_RELATION_MISSING_THROUGH_OBJECT: 1,
        BRANCH_RELATION_SAME_THROUGH_DEFINITE_DIFFERENT_BRANCH: 1,
        BRANCH_RELATION_SAME_THROUGH_UNKNOWN_BRANCH: 1,
    }
    assert _admitted_path_ids(indexed) == _admitted_path_ids(scan)
    assert _rejected_path_reasons(indexed) == _rejected_path_reasons(scan)
    assert indexed["score"] == scan["score"]


def test_lazy_anchor_bitset_materializes_records_in_rank_path_order() -> None:
    seed = _lazy_path("seed_path_0001", 1, nets=("top/shared",))
    late_exact = _lazy_path("seed_path_0005", 5, nets=("top/shared",))
    early_exact = _lazy_path("seed_path_0002", 2, nets=("top/shared",))
    middle_unknown = _lazy_path("seed_path_0004", 4, nets=("top/shared",))
    unordered_paths = (late_exact, middle_unknown, seed, early_exact)
    anchor = _manual_anchor(
        path_id=seed.record.path_id,
        path_rank=seed.record.rank,
        anchor_key="pip:shared",
        anchor_instance_id="anchor_seed",
        object_name="top/shared",
    )
    anchors_by_path = {
        seed.record.path_id: (anchor,),
        early_exact.record.path_id: (
            _manual_anchor(
                path_id=early_exact.record.path_id,
                path_rank=early_exact.record.rank,
                anchor_key="pip:shared",
                anchor_instance_id="anchor_early",
                object_name="top/shared",
            ),
        ),
        late_exact.record.path_id: (
            _manual_anchor(
                path_id=late_exact.record.path_id,
                path_rank=late_exact.record.rank,
                anchor_key="pip:shared",
                anchor_instance_id="anchor_late",
                object_name="top/shared",
            ),
        ),
    }
    lazy_index = lazy_anchor_impl._LazyAnchorIndex.build(
        uncovered_seed_paths=unordered_paths,
        anchors_by_path=anchors_by_path,
    )

    indexed = lazy_anchor_impl._evaluate_lazy_anchor_emit_pair_indexed(
        seed_path=seed,
        anchor=anchor,
        emit_candidate=anchor.emit_through_candidates[0],
        lazy_index=lazy_index,
        max_group_width=25,
    )

    assert indexed is not None
    assert _admitted_path_ids(indexed) == [
        "seed_path_0001",
        "seed_path_0002",
        "seed_path_0005",
        "seed_path_0004",
    ]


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


def _net_a_resolver(candidates) -> EmitThroughResolutionExport:
    records = []
    for candidate in candidates:
        key = (candidate.object_kind, candidate.object_name)
        status = (
            EMIT_THROUGH_STATUS_RESOLVED
            if key == ("net", "top/net_a")
            else EMIT_THROUGH_STATUS_UNRESOLVED
        )
        records.append(
            EmitThroughResolutionRecord(
                anchor_instance_id=candidate.anchor_instance_id,
                object_kind=candidate.object_kind,
                object_name=candidate.object_name,
                getter=candidate.getter,
                status=status,
                resolved_name=candidate.object_name
                if status == EMIT_THROUGH_STATUS_RESOLVED
                else None,
                resolved_names=(candidate.object_name,)
                if status == EMIT_THROUGH_STATUS_RESOLVED
                else (),
                resolved_count=1
                if status == EMIT_THROUGH_STATUS_RESOLVED
                else 0,
            )
        )
    return EmitThroughResolutionExport(
        requested_object_count=len(records),
        unique_lookup_count=len(records),
        resolved_object_count=sum(
            1 for record in records if record.status == EMIT_THROUGH_STATUS_RESOLVED
        ),
        unresolved_object_count=sum(
            1 for record in records if record.status == EMIT_THROUGH_STATUS_UNRESOLVED
        ),
        ambiguous_object_count=0,
        records=tuple(records),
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


def _resolution_output(
    anchors,
    *,
    per_anchor_status: dict[str, dict[tuple[str, str], str]],
) -> str:
    lines: list[str] = []
    records: list[str] = []
    counts = {
        EMIT_THROUGH_STATUS_RESOLVED: 0,
        EMIT_THROUGH_STATUS_UNRESOLVED: 0,
        EMIT_THROUGH_STATUS_AMBIGUOUS: 0,
    }
    for anchor in anchors:
        overrides = per_anchor_status.get(anchor.anchor_instance_id, {})
        for candidate in anchor.emit_through_candidates:
            status = overrides.get(
                (candidate.object_kind, candidate.object_name),
                EMIT_THROUGH_STATUS_UNRESOLVED,
            )
            counts[status] += 1
            if status == EMIT_THROUGH_STATUS_RESOLVED:
                resolved_name = candidate.object_name
                resolved_names = candidate.object_name
                resolved_count = 1
            elif status == EMIT_THROUGH_STATUS_AMBIGUOUS:
                resolved_name = ""
                resolved_names = f"{candidate.object_name}|{candidate.object_name}_dup"
                resolved_count = 2
            else:
                resolved_name = ""
                resolved_names = "-"
                resolved_count = 0
            records.append(
                _resolution_record(
                    candidate.anchor_instance_id,
                    candidate.object_kind,
                    candidate.object_name,
                    candidate.getter,
                    status,
                    resolved_name,
                    resolved_names,
                    resolved_count,
                )
            )
    lines.append(
        "FPL26_FEATURE_EMIT_THROUGH_RESOLUTION_EXPORT "
        "schema_version=1 status=ok source=Vivado%20get_pins/get_nets/get_cells "
        f"requested_object_count={len(records)} unique_lookup_count={len(records)} "
        f"resolved_object_count={counts[EMIT_THROUGH_STATUS_RESOLVED]} "
        f"unresolved_object_count={counts[EMIT_THROUGH_STATUS_UNRESOLVED]} "
        f"ambiguous_object_count={counts[EMIT_THROUGH_STATUS_AMBIGUOUS]}"
    )
    return "\n".join([*lines, *records])


def _resolution_record(
    anchor_id: str,
    kind: str,
    name: str,
    getter: str,
    status: str,
    resolved_name: str,
    resolved_names: str,
    resolved_count: int,
) -> str:
    return (
        "FPL26_FEATURE_EMIT_THROUGH_RESOLUTION "
        f"schema_version=1 anchor_instance_id={anchor_id} "
        f"object_kind={kind} object_name={name} getter={getter} "
        f"status={status} resolved_name={resolved_name} "
        f"resolved_names={resolved_names} resolved_count={resolved_count}"
    )
