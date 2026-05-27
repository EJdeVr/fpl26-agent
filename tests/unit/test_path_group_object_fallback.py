from __future__ import annotations

import json

from fpl26_agent.features.path_group_creation import (
    ADMISSION_REASON_LOW_AMBIGUITY_VIVADO_OBJECT_OVERLAP,
    ANCHOR_KIND_LOW_AMBIGUITY_VIVADO_OBJECT,
    BRANCH_ATTEMPT_STATUS_BRANCH_CLUSTER_CREATED,
    BRANCH_ATTEMPT_STATUS_BRANCH_NO_COMPANION_DECISIVE,
    BRANCH_ATTEMPT_STATUS_BRANCH_NO_USABLE_ANCHOR,
    BRANCH_OVERLAP_STATUS_LOW_AMBIGUITY_VIVADO_OBJECT,
    GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
    GROUP_KIND_EXACT_SEED_BOUNDARY,
    PATH_GROUP_OBJECT_FALLBACK_CLUSTERING_SCHEMA,
    REJECTION_REASON_CONTROL_LIKE_OBJECT,
    REJECTION_REASON_HIGH_FANOUT_OBJECT,
    REJECTION_REASON_WIDTH_LIMIT,
    classify_low_ambiguity_object_anchor,
    build_path_groups_with_object_fallback,
)


def test_object_fallback_used_when_seed_has_no_usable_branch_anchor() -> None:
    artifact = build_path_groups_with_object_fallback(
        seed_pool_export=_seed_pool(
            paths=[
                _path(1, nets=("top/local1", "top/data_shared")),
                _path(2, nets=("top/local2", "top/data_shared")),
            ]
        ),
        branch_anchor_resolution=_anchor_resolution([]),
    ).to_dict()

    group = artifact["groups"][0]
    assert artifact["schema_version"] == PATH_GROUP_OBJECT_FALLBACK_CLUSTERING_SCHEMA
    assert group["group_kind"] == GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER
    assert group["evidence_source"] == "low_ambiguity_vivado_object_fallback"
    assert group["branch_attempt_status"] == BRANCH_ATTEMPT_STATUS_BRANCH_NO_USABLE_ANCHOR
    assert group["match_anchor"]["anchor_kind"] == ANCHOR_KIND_LOW_AMBIGUITY_VIVADO_OBJECT
    assert group["emit_through"] == {
        "object_kind": "net",
        "object_name": "top/data_shared",
        "resolver_kind": "get_nets",
        "resolver_status": "resolved",
    }
    assert [
        path["admission_reason"] for path in group["covered_seed_paths"]
    ] == ["seed_anchor", ADMISSION_REASON_LOW_AMBIGUITY_VIVADO_OBJECT_OVERLAP]
    assert group["covered_seed_paths"][1]["branch_overlap_status"] == (
        BRANCH_OVERLAP_STATUS_LOW_AMBIGUITY_VIVADO_OBJECT
    )
    assert json.dumps(artifact, sort_keys=True) == json.dumps(
        build_path_groups_with_object_fallback(
            seed_pool_export=_seed_pool(
                paths=[
                    _path(1, nets=("top/local1", "top/data_shared")),
                    _path(2, nets=("top/local2", "top/data_shared")),
                ]
            ),
            branch_anchor_resolution=_anchor_resolution([]),
        ).to_dict(),
        sort_keys=True,
    )


def test_object_fallback_not_used_when_branch_cluster_succeeds() -> None:
    artifact = build_path_groups_with_object_fallback(
        seed_pool_export=_seed_pool(
            paths=[
                _path(1, pins=("top/shared/D",)),
                _path(2, pins=("top/shared/D",)),
            ]
        ),
        branch_anchor_resolution=_anchor_resolution(
            [_anchor(1, "pip:shared"), _anchor(2, "pip:shared")]
        ),
    ).to_dict()

    group = artifact["groups"][0]
    assert group["group_kind"] == GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER
    assert group["evidence_source"] == "rapidwright_branch_anchor"
    assert group["branch_attempt_status"] == BRANCH_ATTEMPT_STATUS_BRANCH_CLUSTER_CREATED
    assert group["object_fallback_diagnostics"] is None


def test_object_fallback_not_used_for_decisive_branch_isolation() -> None:
    artifact = build_path_groups_with_object_fallback(
        seed_pool_export=_seed_pool(
            paths=[
                _path(1, pins=("top/shared/D",)),
                _path(2, pins=("top/shared/D",)),
            ]
        ),
        branch_anchor_resolution=_anchor_resolution(
            [
                _anchor(1, "pip:seed", emit_name="top/shared/D"),
                _anchor(2, "pip:other", emit_name="top/shared/D"),
            ]
        ),
    ).to_dict()

    group = artifact["groups"][0]
    assert group["group_kind"] == GROUP_KIND_EXACT_SEED_BOUNDARY
    assert group["branch_attempt_status"] == (
        BRANCH_ATTEMPT_STATUS_BRANCH_NO_COMPANION_DECISIVE
    )
    assert group["object_fallback_diagnostics"] is None


def test_exact_seed_fallback_when_no_object_anchor_covers_two_paths() -> None:
    artifact = build_path_groups_with_object_fallback(
        seed_pool_export=_seed_pool(paths=[_path(1), _path(2)]),
        branch_anchor_resolution=_anchor_resolution([]),
    ).to_dict()

    group = artifact["groups"][0]
    assert group["group_kind"] == GROUP_KIND_EXACT_SEED_BOUNDARY
    assert group["object_fallback_diagnostics"]["status"] == "no_valid_object_anchor"
    assert group["object_fallback_diagnostics"]["valid_candidate_count"] == 0


def test_control_like_and_high_fanout_objects_are_rejected() -> None:
    assert (
        classify_low_ambiguity_object_anchor("pin", "top/u_reg/CLK")
        == REJECTION_REASON_CONTROL_LIKE_OBJECT
    )
    assert (
        classify_low_ambiguity_object_anchor("net", "top/reset_n")
        == REJECTION_REASON_CONTROL_LIKE_OBJECT
    )
    assert (
        classify_low_ambiguity_object_anchor("pin", "top/u_reg/CE")
        == REJECTION_REASON_CONTROL_LIKE_OBJECT
    )
    assert (
        classify_low_ambiguity_object_anchor(
            "net",
            "top/data_bus",
            fanout=1024,
            high_fanout_threshold=128,
        )
        == REJECTION_REASON_HIGH_FANOUT_OBJECT
    )
    assert (
        classify_low_ambiguity_object_anchor(
            "cell",
            "top/data_stage",
            fanout=4,
            high_fanout_threshold=128,
        )
        is None
    )


def test_broad_object_rejections_appear_in_fallback_diagnostics() -> None:
    artifact = build_path_groups_with_object_fallback(
        seed_pool_export=_seed_pool(
            paths=[
                _path(1, nets=("top/clk", "top/data_shared")),
                _path(2, nets=("top/clk", "top/data_shared")),
            ]
        ),
        branch_anchor_resolution=_anchor_resolution([]),
        object_fanout_by_key={"net:top/data_shared": 2048},
        object_fallback_high_fanout_threshold=128,
    ).to_dict()

    reasons = {
        sample["object_name"]: sample["rejection_reason"]
        for sample in artifact["groups"][0]["object_fallback_diagnostics"][
            "rejected_candidate_samples"
        ]
    }
    assert reasons["top/clk"] == REJECTION_REASON_CONTROL_LIKE_OBJECT
    assert reasons["top/data_shared"] == REJECTION_REASON_HIGH_FANOUT_OBJECT


def test_object_fallback_anchor_selection_tie_breaks_are_deterministic() -> None:
    by_count = build_path_groups_with_object_fallback(
        seed_pool_export=_seed_pool(
            paths=[
                _path(1, nets=("top/net_a", "top/net_b")),
                _path(2, nets=("top/net_a", "top/net_b")),
                _path(3, nets=("top/net_a", "top/other")),
            ]
        ),
        branch_anchor_resolution=_anchor_resolution([]),
    ).to_dict()["groups"][0]
    assert by_count["emit_through"]["object_name"] == "top/net_a"

    by_slack = build_path_groups_with_object_fallback(
        seed_pool_export=_seed_pool(
            paths=[
                _path(1, nets=("top/net_a", "top/net_b")),
                _path(2, slack=-0.10, nets=("top/net_a",)),
                _path(3, slack=-0.90, nets=("top/net_b",)),
            ]
        ),
        branch_anchor_resolution=_anchor_resolution([]),
    ).to_dict()["groups"][0]
    assert by_slack["emit_through"]["object_name"] == "top/net_b"

    by_middle = build_path_groups_with_object_fallback(
        seed_pool_export=_seed_pool(
            paths=[
                _path(1, nets=("top/edge", "top/mid", "top/other")),
                _path(2, nets=("top/edge", "top/mid")),
            ]
        ),
        branch_anchor_resolution=_anchor_resolution([]),
    ).to_dict()["groups"][0]
    assert by_middle["emit_through"]["object_name"] == "top/mid"

    by_key = build_path_groups_with_object_fallback(
        seed_pool_export=_seed_pool(
            paths=[
                _path(1, nets=("top/b", "top/a")),
                _path(2, nets=("top/b", "top/a")),
            ]
        ),
        branch_anchor_resolution=_anchor_resolution([]),
    ).to_dict()["groups"][0]
    assert by_key["emit_through"]["object_name"] == "top/a"


def test_object_fallback_width_cap_keeps_seed_and_admits_by_rank() -> None:
    artifact = build_path_groups_with_object_fallback(
        seed_pool_export=_seed_pool(
            paths=[
                _path(1, start="A/C", end="Z/D", nets=("top/shared_data",)),
                _path(2, start="B/C", end="Z/D", nets=("top/shared_data",)),
                _path(3, start="C/C", end="Y/D", nets=("top/shared_data",)),
                _path(4, start="B/C", end="Y/D", nets=("top/shared_data",)),
            ]
        ),
        branch_anchor_resolution=_anchor_resolution([]),
        max_group_width=4,
    ).to_dict()

    group = artifact["groups"][0]
    assert group["covered_seed_path_ids"] == [
        "seed_path_0001",
        "seed_path_0002",
        "seed_path_0004",
    ]
    assert group["group_width"] == 4
    assert {
        path["path_id"]: path["rejection_reason"]
        for path in group["rejection_samples"]
    }["seed_path_0003"] == REJECTION_REASON_WIDTH_LIMIT


def test_object_fallback_covered_paths_are_removed_before_next_group() -> None:
    artifact = build_path_groups_with_object_fallback(
        seed_pool_export=_seed_pool(
            paths=[
                _path(1, nets=("top/shared_data",)),
                _path(2, nets=("top/shared_data",)),
                _path(3),
            ]
        ),
        branch_anchor_resolution=_anchor_resolution([]),
        requested_groups=5,
    ).to_dict()

    assert [group["seed_path_id"] for group in artifact["groups"]] == [
        "seed_path_0001",
        "seed_path_0003",
    ]
    assert artifact["groups"][1]["group_kind"] == GROUP_KIND_EXACT_SEED_BOUNDARY


def _seed_pool(*, paths: list[dict[str, object]]) -> dict[str, object]:
    return {
        "path_group_seed_pool_export_schema": "path_group_seed_pool_v1",
        "source": "Vivado get_timing_paths",
        "target_clock": "clk_fpl26contest",
        "query": {
            "mode": "path_group_seed_pool",
            "setup": True,
            "max_paths_requested": 100,
            "nworst_requested": 100,
            "failing_path_count": len(paths),
        },
        "paths": paths,
    }


def _path(
    rank: int,
    *,
    slack: float | None = None,
    start: str | None = None,
    end: str | None = None,
    pins: tuple[str, ...] = (),
    nets: tuple[str, ...] = (),
    cells: tuple[str, ...] = (),
) -> dict[str, object]:
    startpoint = start or f"top/src{rank}/Q"
    endpoint = end or f"top/dst{rank}/D"
    return {
        "path_rank": rank,
        "slack_ns": slack if slack is not None else -0.1 * rank,
        "timing_startpoint_pin": startpoint,
        "timing_endpoint_pin": endpoint,
        "ordered_pins": [startpoint, *pins, endpoint],
        "ordered_cells": list(cells or (f"top/cell{rank}_a", f"top/cell{rank}_b")),
        "ordered_nets": list(nets or (f"top/net{rank}_a", f"top/net{rank}_b")),
        "net_source_pins": [f"top/src{rank}/Q"],
        "net_sink_pins": [endpoint],
    }


def _anchor(
    rank: int,
    anchor_key: str,
    *,
    emit_name: str = "top/shared/D",
    segment_index: int = 0,
) -> dict[str, object]:
    resource_name = anchor_key.split(":", 1)[1] if ":" in anchor_key else anchor_key
    return {
        "anchor_instance_id": f"pga_{rank:04d}_{segment_index}_{resource_name}",
        "anchor_key": anchor_key,
        "anchor_kind": "pip",
        "path_id": f"seed_path_{rank:04d}",
        "path_rank": rank,
        "segment_index": segment_index,
        "net_name": f"top/net{rank}_{segment_index}",
        "source_pin": f"top/src{rank}/Q",
        "sink_pin": emit_name,
        "branch_status": "resolved",
        "branch_pip_count": 1,
        "branch_node_count": 2,
        "net_pip_count": 4,
        "match_anchor": {
            "anchor_kind": "pip",
            "resource_names": [resource_name],
        },
        "usable": True,
        "emit_through": {
            "object_kind": "pin",
            "object_name": emit_name,
            "resolver_kind": "get_pins",
            "resolver_status": "resolved",
            "getter": "get_pins",
            "resolved_name": emit_name,
        },
    }


def _anchor_resolution(anchors: list[dict[str, object]]) -> dict[str, object]:
    return {
        "schema_version": "path_group_anchor_resolution_v1",
        "status": "ok",
        "source": "Prompt 2 seed pool + Prompt 3 RapidWright branch extraction + Vivado emit-through resolution",
        "source_artifacts": {
            "seed_pool_schema": "path_group_seed_pool_v1",
            "branch_extraction_schema": "rapidwright_path_group_branch_extraction_v1",
            "emit_through_resolution_schema": "vivado_emit_through_resolution_v1",
        },
        "branch_extraction_metadata": {
            "schema_version": "rapidwright_path_group_branch_extraction_v1",
            "source": "RapidWright routed DCP",
            "resolved_segment_count": len(anchors),
            "unresolved_segment_count": 0,
        },
        "anchor_count": len(anchors),
        "usable_anchor_count": len(anchors),
        "unusable_anchor_count": 0,
        "anchors": anchors,
    }
