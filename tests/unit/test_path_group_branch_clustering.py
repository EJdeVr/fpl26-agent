from __future__ import annotations

import json

import pytest

from fpl26_agent.features.path_group_creation import (
    BRANCH_RELATION_CONTAINS_ANCHOR,
    BRANCH_RELATION_MISSING_THROUGH_OBJECT,
    BRANCH_RELATION_SAME_THROUGH_DEFINITE_DIFFERENT_BRANCH,
    BRANCH_RELATION_SAME_THROUGH_UNKNOWN_BRANCH,
    BRANCH_RELATION_UNSUPPORTED_RELATION,
    GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
    GROUP_KIND_EXACT_SEED_BOUNDARY,
    PATH_GROUP_BRANCH_CLUSTERING_SCHEMA,
    REJECTION_REASON_MISSING_THROUGH_OBJECT,
    REJECTION_REASON_SAME_THROUGH_DEFINITE_DIFFERENT_BRANCH,
    REJECTION_REASON_WIDTH_LIMIT,
    PathGroupCreationError,
    build_branch_based_path_groups,
    classify_path_against_anchor,
)


def test_empty_failing_seed_pool_produces_valid_empty_artifact() -> None:
    artifact = build_branch_based_path_groups(
        seed_pool_export=_seed_pool(paths=[]),
        branch_anchor_resolution=_anchor_resolution([]),
    ).to_dict()

    assert artifact["schema_version"] == PATH_GROUP_BRANCH_CLUSTERING_SCHEMA
    assert artifact["requested_groups"] == 5
    assert artifact["generated_groups"] == 0
    assert artifact["seed_pool_covered_by_generated_groups"] == 0
    assert artifact["groups"] == []


def test_pg_auto_zero_contains_absolute_worst_failing_seed() -> None:
    artifact = build_branch_based_path_groups(
        seed_pool_export=_seed_pool(paths=[_path(2), _path(1)]),
        branch_anchor_resolution=_anchor_resolution([]),
    ).to_dict()

    assert artifact["groups"][0]["group_name"] == "PG_AUTO_0"
    assert artifact["groups"][0]["seed_path_id"] == "seed_path_0001"
    assert artifact["groups"][0]["group_kind"] == GROUP_KIND_EXACT_SEED_BOUNDARY


def test_branch_relation_classifier_returns_expected_statuses() -> None:
    anchor = _anchor(1, "pip:shared", emit_name="top/shared/D")
    same_anchor = _anchor(2, "pip:shared", emit_name="top/shared/D")
    different_anchor = _anchor(2, "pip:other", emit_name="top/shared/D")

    assert (
        classify_path_against_anchor(
            _path(2, pins=("top/src2/C", "top/shared/D")),
            anchor,
            path_anchors=[same_anchor],
        )
        == BRANCH_RELATION_CONTAINS_ANCHOR
    )
    assert (
        classify_path_against_anchor(
            _path(2, pins=("top/src2/C", "top/shared/D")),
            anchor,
            path_anchors=[],
        )
        == BRANCH_RELATION_SAME_THROUGH_UNKNOWN_BRANCH
    )
    assert (
        classify_path_against_anchor(
            _path(2, pins=("top/src2/C", "top/shared/D")),
            anchor,
            path_anchors=[different_anchor],
        )
        == BRANCH_RELATION_SAME_THROUGH_DEFINITE_DIFFERENT_BRANCH
    )
    assert (
        classify_path_against_anchor(
            _path(2, pins=("top/src2/C", "top/other/D")),
            anchor,
            path_anchors=[],
        )
        == BRANCH_RELATION_MISSING_THROUGH_OBJECT
    )
    assert (
        classify_path_against_anchor(
            {"path_rank": 2, "slack_ns": -0.2},
            anchor,
            path_anchors=[],
        )
        == BRANCH_RELATION_UNSUPPORTED_RELATION
    )


def test_proven_overlap_anchor_beats_plausible_only_anchor() -> None:
    paths = [
        _path(1, pins=("top/src1/C", "top/a/D", "top/b/D")),
        _path(2, pins=("top/src2/C", "top/a/D", "top/b/D")),
        _path(3, pins=("top/src3/C", "top/b/D")),
    ]
    anchors = [
        _anchor(1, "pip:proven", emit_name="top/a/D", segment_index=0),
        _anchor(1, "pip:plausible", emit_name="top/b/D", segment_index=1),
        _anchor(2, "pip:proven", emit_name="top/a/D"),
    ]

    group = build_branch_based_path_groups(
        seed_pool_export=_seed_pool(paths=paths),
        branch_anchor_resolution=_anchor_resolution(anchors),
    ).to_dict()["groups"][0]

    assert group["group_kind"] == GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER
    assert group["chosen_anchor_tie_break_fields"]["anchor_key"] == "pip:proven"
    assert group["covered_seed_path_ids"] == ["seed_path_0001", "seed_path_0002"]


def test_plausible_admission_and_definite_different_rejections() -> None:
    paths = [
        _path(1, pins=("top/src1/C", "top/shared/D")),
        _path(2, pins=("top/src2/C", "top/shared/D")),
        _path(3, pins=("top/src3/C", "top/shared/D")),
        _path(4, pins=("top/src4/C", "top/shared/D")),
        _path(5, pins=("top/src5/C", "top/missing/D")),
    ]
    anchors = [
        _anchor(1, "pip:shared", emit_name="top/shared/D"),
        _anchor(2, "pip:shared", emit_name="top/shared/D"),
        _anchor(4, "pip:different", emit_name="top/shared/D"),
    ]

    group = build_branch_based_path_groups(
        seed_pool_export=_seed_pool(paths=paths),
        branch_anchor_resolution=_anchor_resolution(anchors),
    ).to_dict()["groups"][0]

    assert group["covered_seed_path_ids"] == [
        "seed_path_0001",
        "seed_path_0002",
        "seed_path_0003",
    ]
    assert [
        path["admission_reason"] for path in group["covered_seed_paths"]
    ] == [
        "seed_anchor",
        "proven_branch_overlap",
        "plausible_same_through_unknown_branch",
    ]
    rejected = {
        path["path_id"]: path["rejection_reason"]
        for path in group["rejection_samples"]
    }
    assert rejected["seed_path_0004"] == (
        REJECTION_REASON_SAME_THROUGH_DEFINITE_DIFFERENT_BRANCH
    )
    assert rejected["seed_path_0005"] == REJECTION_REASON_MISSING_THROUGH_OBJECT


def test_anchor_tie_breaks_are_deterministic() -> None:
    paths = [
        _path(1, pins=("top/src1/C", "top/a/D", "top/b/D", "top/c/D")),
        _path(2, slack=-0.10, pins=("top/src2/C", "top/a/D", "top/b/D", "top/c/D")),
        _path(3, slack=-0.60, pins=("top/src3/C", "top/a/D", "top/b/D", "top/c/D")),
    ]

    by_proven_slack = build_branch_based_path_groups(
        seed_pool_export=_seed_pool(paths=paths),
        branch_anchor_resolution=_anchor_resolution(
            [
                _anchor(1, "pip:a", emit_name="top/a/D"),
                _anchor(1, "pip:b", emit_name="top/b/D"),
                _anchor(2, "pip:a", emit_name="top/a/D"),
                _anchor(3, "pip:b", emit_name="top/b/D"),
            ]
        ),
    ).to_dict()["groups"][0]
    assert by_proven_slack["chosen_anchor_tie_break_fields"]["anchor_key"] == "pip:b"

    by_plausible_count = build_branch_based_path_groups(
        seed_pool_export=_seed_pool(paths=paths),
        branch_anchor_resolution=_anchor_resolution(
            [
                _anchor(1, "pip:a", emit_name="top/a/D"),
                _anchor(1, "pip:b", emit_name="top/b/D"),
            ]
        ),
    ).to_dict()["groups"][0]
    assert by_plausible_count["chosen_anchor_tie_break_fields"]["anchor_key"] == "pip:a"

    by_middle = build_branch_based_path_groups(
        seed_pool_export=_seed_pool(paths=paths),
        branch_anchor_resolution=_anchor_resolution(
            [
                _anchor(1, "pip:z", emit_name="top/a/D", segment_index=0),
                _anchor(1, "pip:a", emit_name="top/a/D", segment_index=2),
            ]
        ),
    ).to_dict()["groups"][0]
    assert by_middle["chosen_anchor_tie_break_fields"]["anchor_key"] == "pip:z"

    by_middle_then_name = build_branch_based_path_groups(
        seed_pool_export=_seed_pool(paths=paths),
        branch_anchor_resolution=_anchor_resolution(
            [
                _anchor(1, "pip:z", emit_name="top/a/D", segment_index=0),
                _anchor(1, "pip:a", emit_name="top/a/D", segment_index=1),
            ]
        ),
    ).to_dict()["groups"][0]
    assert by_middle_then_name["chosen_anchor_tie_break_fields"]["anchor_key"] == "pip:a"


def test_admission_order_width_cap_and_later_fitting_path() -> None:
    paths = [
        _path(1, start="A/C", end="Z/D", pins=("top/shared/D",)),
        _path(2, start="B/C", end="Z/D", pins=("top/shared/D",)),
        _path(3, start="C/C", end="Y/D", pins=("top/shared/D",)),
        _path(4, start="B/C", end="Y/D", pins=("top/shared/D",)),
    ]
    anchors = [
        _anchor(1, "pip:shared", emit_name="top/shared/D"),
        _anchor(2, "pip:shared", emit_name="top/shared/D"),
        _anchor(3, "pip:shared", emit_name="top/shared/D"),
    ]

    group = build_branch_based_path_groups(
        seed_pool_export=_seed_pool(paths=paths),
        branch_anchor_resolution=_anchor_resolution(anchors),
        max_group_width=4,
    ).to_dict()["groups"][0]

    assert group["covered_seed_path_ids"] == [
        "seed_path_0001",
        "seed_path_0002",
        "seed_path_0004",
    ]
    assert group["from_set"] == ["A/C", "B/C"]
    assert group["to_set"] == ["Y/D", "Z/D"]
    assert group["group_width"] == 4
    assert {
        path["path_id"]: path["rejection_reason"]
        for path in group["rejection_samples"]
    }["seed_path_0003"] == REJECTION_REASON_WIDTH_LIMIT


def test_covered_paths_are_removed_before_next_group() -> None:
    paths = [_path(1, pins=("top/a/D",)), _path(2, pins=("top/a/D",)), _path(3)]
    anchors = [
        _anchor(1, "pip:a", emit_name="top/a/D"),
        _anchor(2, "pip:a", emit_name="top/a/D"),
    ]

    artifact = build_branch_based_path_groups(
        seed_pool_export=_seed_pool(paths=paths),
        branch_anchor_resolution=_anchor_resolution(anchors),
        requested_groups=5,
    ).to_dict()

    assert [group["seed_path_id"] for group in artifact["groups"]] == [
        "seed_path_0001",
        "seed_path_0003",
    ]
    assert artifact["groups"][1]["group_kind"] == GROUP_KIND_EXACT_SEED_BOUNDARY


def test_exact_seed_boundary_fallbacks_for_isolated_and_width_limited_paths() -> None:
    isolated = build_branch_based_path_groups(
        seed_pool_export=_seed_pool(paths=[_path(1), _path(2)]),
        branch_anchor_resolution=_anchor_resolution([_anchor(1, "pip:a")]),
    ).to_dict()["groups"][0]
    assert isolated["group_kind"] == GROUP_KIND_EXACT_SEED_BOUNDARY
    assert isolated["emit_through"] is None
    assert isolated["match_anchor"] is None

    width_limited = build_branch_based_path_groups(
        seed_pool_export=_seed_pool(
            paths=[
                _path(1, start="A/C", end="Z/D", pins=("top/shared/D",)),
                _path(2, start="B/C", end="Y/D", pins=("top/shared/D",)),
            ]
        ),
        branch_anchor_resolution=_anchor_resolution(
            [
                _anchor(1, "pip:shared", emit_name="top/shared/D"),
                _anchor(2, "pip:shared", emit_name="top/shared/D"),
            ]
        ),
        max_group_width=1,
    ).to_dict()["groups"][0]
    assert width_limited["group_kind"] == GROUP_KIND_EXACT_SEED_BOUNDARY
    assert width_limited["rejection_samples"][0]["rejection_reason"] == (
        REJECTION_REASON_WIDTH_LIMIT
    )


def test_non_seed_anchor_path_is_rejected() -> None:
    with pytest.raises(PathGroupCreationError, match="not in seed pool"):
        build_branch_based_path_groups(
            seed_pool_export=_seed_pool(paths=[_path(1)]),
            branch_anchor_resolution=_anchor_resolution([_anchor(99, "pip:a")]),
        )


def test_generated_group_names_are_unique_deterministic_and_json_stable() -> None:
    paths = [_path(1, pins=("top/a/D",)), _path(2, pins=("top/a/D",)), _path(3)]
    anchors = [
        _anchor(1, "pip:a", emit_name="top/a/D"),
        _anchor(2, "pip:a", emit_name="top/a/D"),
    ]

    first = build_branch_based_path_groups(
        seed_pool_export=_seed_pool(paths=paths),
        branch_anchor_resolution=_anchor_resolution(anchors),
    ).to_dict()
    second = build_branch_based_path_groups(
        seed_pool_export=_seed_pool(paths=paths),
        branch_anchor_resolution=_anchor_resolution(anchors),
    ).to_dict()

    assert [group["group_name"] for group in first["groups"]] == [
        "PG_AUTO_0",
        "PG_AUTO_1",
    ]
    assert len({group["group_id"] for group in first["groups"]}) == 2
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)


def test_non_failing_seed_path_is_rejected() -> None:
    with pytest.raises(PathGroupCreationError, match="non-negative slack"):
        build_branch_based_path_groups(
            seed_pool_export=_seed_pool(paths=[_path(1, slack=0.0)]),
            branch_anchor_resolution=_anchor_resolution([]),
        )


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
    startpoint = start or f"top/src{rank}/C"
    endpoint = end or f"top/dst{rank}/D"
    ordered_pins = [startpoint, *pins, endpoint]
    return {
        "path_rank": rank,
        "slack_ns": slack if slack is not None else -0.1 * rank,
        "timing_startpoint_pin": startpoint,
        "timing_endpoint_pin": endpoint,
        "ordered_pins": ordered_pins,
        "ordered_cells": list(cells or tuple(f"top/cell{rank}_{index}" for index in range(2))),
        "ordered_nets": list(nets or (f"top/net{rank}_0", f"top/net{rank}_1")),
        "net_source_pins": [f"top/src{rank}/Q", f"top/mid{rank}/Q"],
        "net_sink_pins": [f"top/mid{rank}/D", endpoint],
    }


def _anchor(
    rank: int,
    anchor_key: str,
    *,
    emit_kind: str = "pin",
    emit_name: str = "top/anchor/D",
    anchor_kind: str = "pip",
    segment_index: int = 0,
) -> dict[str, object]:
    resource_name = anchor_key.split(":", 1)[1] if ":" in anchor_key else anchor_key
    getter = {"pin": "get_pins", "net": "get_nets", "cell": "get_cells"}[emit_kind]
    stable_suffix = sum(ord(character) for character in f"{anchor_key}|{emit_name}")
    return {
        "anchor_instance_id": f"pga_{rank:04d}_{stable_suffix % 100000:05d}_{segment_index}",
        "anchor_key": anchor_key,
        "anchor_kind": anchor_kind,
        "path_id": f"seed_path_{rank:04d}",
        "path_rank": rank,
        "segment_index": segment_index,
        "net_name": f"top/net{rank}_{segment_index}",
        "source_pin": f"top/src{rank}/Q",
        "sink_pin": emit_name if emit_kind == "pin" else f"top/sink{rank}/D",
        "branch_status": "resolved",
        "branch_pip_count": 1,
        "branch_node_count": 2,
        "net_pip_count": 4,
        "match_anchor": {
            "anchor_kind": anchor_kind,
            "resource_names": [resource_name],
        },
        "usable": True,
        "emit_through": {
            "object_kind": emit_kind,
            "object_name": emit_name,
            "resolver_kind": getter,
            "resolver_status": "resolved",
            "getter": getter,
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
