from __future__ import annotations

from pathlib import Path

from tools.feature_extraction.feature_extraction_benchmark import (
    PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_ARTIFACT,
    build_arg_parser,
    build_path_group_seed_clustering_checkpoint,
    _path_group_seed_clustering_checkpoint_status,
)
from fpl26_agent.features import contracts
from fpl26_agent.features.path_group_creation import (
    GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
    GROUP_KIND_EXACT_SEED_BOUNDARY,
    LOW_AMBIGUITY_VIVADO_OBJECT_FALLBACK_SOURCE,
    MAX_GROUP_WIDTH,
    N_GROUPS,
    RAPIDWRIGHT_BRANCH_ANCHOR_SOURCE,
)
from fpl26_agent.features.vivado_path_groups import (
    GENERATED_PATH_GROUP_RESOLUTION_SCHEMA,
    GENERATED_PATH_GROUP_TCL_SCHEMA,
    render_generated_path_group_tcl,
)


def test_checkpoint_accepts_valid_non_empty_pipeline_result(tmp_path: Path) -> None:
    inputs = _valid_inputs(tmp_path)

    checkpoint = build_path_group_seed_clustering_checkpoint(**inputs)

    assert checkpoint["status"] == "ok"
    assert checkpoint["failing_seed_count"] == 2
    assert checkpoint["generated_group_count"] == 1
    assert checkpoint["pg_auto_0_contains_absolute_worst"] is True
    assert checkpoint["branch_status_counts"] == {"resolved": 2}
    assert checkpoint["tcl_resolution_status"] == "ok"
    assert not [check for check in checkpoint["checks"] if check["status"] == "fail"]


def test_checkpoint_accepts_empty_failing_seed_pool(tmp_path: Path) -> None:
    inputs = _valid_inputs(tmp_path)
    inputs.update(
        {
            "seed_pool_export": _seed_pool([]),
            "branch_extraction_report": None,
            "anchor_resolution": None,
            "branch_clustering": None,
            "object_fallback_clustering": None,
            "generated_tcl": None,
            "tcl_resolution": None,
        }
    )

    checkpoint = build_path_group_seed_clustering_checkpoint(**inputs)

    assert checkpoint["status"] == "no_failing_seed_paths"
    assert checkpoint["generated_group_count"] == 0
    assert _check(checkpoint, "empty_seed_pool_generated_no_groups")["status"] == "pass"


def test_non_empty_seed_pool_with_no_pg_auto_zero_fails(tmp_path: Path) -> None:
    inputs = _valid_inputs(tmp_path)
    group = inputs["object_fallback_clustering"]["groups"][0]
    group["group_name"] = "PG_AUTO_1"
    _refresh_generated_artifacts(inputs)

    checkpoint = build_path_group_seed_clustering_checkpoint(**inputs)

    assert checkpoint["status"] == "failed"
    assert _check(checkpoint, "pg_auto_0_exists")["status"] == "fail"


def test_pg_auto_zero_missing_absolute_worst_seed_fails(tmp_path: Path) -> None:
    inputs = _valid_inputs(tmp_path)
    group = inputs["object_fallback_clustering"]["groups"][0]
    group["seed_path_id"] = "seed_path_0002"
    group["seed_path"] = _covered_path(2, admission_reason="seed_anchor")
    group["seed_rank"] = 2
    group["seed_slack"] = -0.50
    group["seed_startpoint"] = "top/src2/Q"
    group["covered_seed_path_ids"] = ["seed_path_0002"]
    group["covered_seed_paths"] = [_covered_path(2, admission_reason="seed_anchor")]
    group["from_set"] = ["top/src2/Q"]
    group["group_width"] = 1
    _refresh_generated_artifacts(inputs)

    checkpoint = build_path_group_seed_clustering_checkpoint(**inputs)

    assert checkpoint["status"] == "failed"
    assert _check(checkpoint, "pg_auto_0_contains_absolute_worst")["status"] == "fail"


def test_group_covering_non_seed_path_fails(tmp_path: Path) -> None:
    inputs = _valid_inputs(tmp_path)
    group = inputs["object_fallback_clustering"]["groups"][0]
    group["covered_seed_path_ids"].append("seed_path_9999")
    group["covered_seed_paths"].append(
        _covered_path(9999, start="top/extra/Q", admission_reason="proven_branch_overlap")
    )
    group["from_set"].append("top/extra/Q")
    group["group_width"] = 3
    _refresh_generated_artifacts(inputs)

    checkpoint = build_path_group_seed_clustering_checkpoint(**inputs)

    assert checkpoint["status"] == "failed"
    assert _check(checkpoint, "PG_AUTO_0_covered_paths_are_seed_paths")["status"] == "fail"


def test_non_failing_path_admitted_to_group_fails(tmp_path: Path) -> None:
    inputs = _valid_inputs(tmp_path)
    inputs["seed_pool_export"]["paths"][1]["slack_ns"] = 0.01

    checkpoint = build_path_group_seed_clustering_checkpoint(**inputs)

    assert checkpoint["status"] == "failed"
    assert _check(checkpoint, "seed_pool_contains_only_failing_paths")["status"] == "fail"
    assert _check(checkpoint, "PG_AUTO_0_covered_paths_are_failing")["status"] == "fail"


def test_group_count_greater_than_requested_fails(tmp_path: Path) -> None:
    inputs = _valid_inputs(tmp_path)
    inputs["requested_group_count"] = 0

    checkpoint = build_path_group_seed_clustering_checkpoint(**inputs)

    assert checkpoint["status"] == "failed"
    assert _check(checkpoint, "generated_group_count_within_requested")["status"] == "fail"


def test_empty_from_or_to_set_fails(tmp_path: Path) -> None:
    inputs = _valid_inputs(tmp_path)
    inputs["object_fallback_clustering"]["groups"][0]["from_set"] = []

    checkpoint = build_path_group_seed_clustering_checkpoint(**inputs)

    assert checkpoint["status"] == "failed"
    assert _check(checkpoint, "PG_AUTO_0_non_empty_boundaries")["status"] == "fail"


def test_mismatched_group_width_fails(tmp_path: Path) -> None:
    inputs = _valid_inputs(tmp_path)
    inputs["object_fallback_clustering"]["groups"][0]["group_width"] = 99

    checkpoint = build_path_group_seed_clustering_checkpoint(**inputs)

    assert checkpoint["status"] == "failed"
    assert _check(checkpoint, "PG_AUTO_0_width_matches_boundaries")["status"] == "fail"


def test_group_width_above_max_fails(tmp_path: Path) -> None:
    inputs = _valid_inputs(tmp_path)
    inputs["max_group_width"] = 1

    checkpoint = build_path_group_seed_clustering_checkpoint(**inputs)

    assert checkpoint["status"] == "failed"
    assert _check(checkpoint, "PG_AUTO_0_width_within_cap")["status"] == "fail"


def test_clustered_group_missing_emit_through_fails(tmp_path: Path) -> None:
    inputs = _valid_inputs(tmp_path)
    inputs["object_fallback_clustering"]["groups"][0]["emit_through"] = None

    checkpoint = build_path_group_seed_clustering_checkpoint(**inputs)

    assert checkpoint["status"] == "failed"
    assert _check(checkpoint, "PG_AUTO_0_clustered_group_has_emit_through")[
        "status"
    ] == "fail"


def test_exact_fallback_with_through_or_multiple_paths_fails(tmp_path: Path) -> None:
    inputs = _valid_inputs(tmp_path)
    group = inputs["object_fallback_clustering"]["groups"][0]
    group["group_kind"] = GROUP_KIND_EXACT_SEED_BOUNDARY
    group["no_through_fallback"] = True
    group["evidence_source"] = "exact_seed_boundary"

    checkpoint = build_path_group_seed_clustering_checkpoint(**inputs)

    assert checkpoint["status"] == "failed"
    assert _check(checkpoint, "PG_AUTO_0_exact_fallback_shape")["status"] == "fail"


def test_duplicate_predicate_fails(tmp_path: Path) -> None:
    inputs = _valid_inputs(tmp_path)
    duplicate = dict(inputs["object_fallback_clustering"]["groups"][0])
    duplicate["group_name"] = "PG_AUTO_1"
    inputs["object_fallback_clustering"]["groups"].append(duplicate)
    inputs["object_fallback_clustering"]["generated_groups"] = 2
    _refresh_generated_artifacts(inputs, allow_duplicates=True)

    checkpoint = build_path_group_seed_clustering_checkpoint(**inputs)

    assert checkpoint["status"] == "failed"
    assert _check(checkpoint, "duplicate_predicates_absent")["status"] == "fail"


def test_missing_generated_tcl_for_group_fails(tmp_path: Path) -> None:
    inputs = _valid_inputs(tmp_path)
    inputs["generated_tcl"] = {
        "schema_version": GENERATED_PATH_GROUP_TCL_SCHEMA,
        "status": "ok",
        "group_count": 0,
        "groups": [],
    }

    checkpoint = build_path_group_seed_clustering_checkpoint(**inputs)

    assert checkpoint["status"] == "failed"
    assert _check(checkpoint, "PG_AUTO_0_generated_tcl_exists")["status"] == "fail"


def test_failed_cheap_resolution_for_from_to_or_through_fails(tmp_path: Path) -> None:
    inputs = _valid_inputs(tmp_path)
    record = inputs["tcl_resolution"]["groups"][0]
    record["from_count"] = 0
    record["through_count"] = 0

    checkpoint = build_path_group_seed_clustering_checkpoint(**inputs)

    assert checkpoint["status"] == "failed"
    assert _check(checkpoint, "PG_AUTO_0_cheap_resolution_from_to_nonempty")[
        "status"
    ] == "fail"
    assert _check(checkpoint, "PG_AUTO_0_cheap_resolution_through_nonempty")[
        "status"
    ] == "fail"


def test_branch_segment_without_resolved_status_or_specific_reason_fails(
    tmp_path: Path,
) -> None:
    inputs = _valid_inputs(tmp_path)
    segment = inputs["branch_extraction_report"]["segments"][0]
    segment["branch_status"] = "unresolved"
    segment.pop("unresolved_reason", None)

    checkpoint = build_path_group_seed_clustering_checkpoint(**inputs)

    assert checkpoint["status"] == "failed"
    assert _check(checkpoint, "branch_segments_have_status_or_reason")["status"] == "fail"


def test_benchmark_cli_flag_is_parsed() -> None:
    args = build_arg_parser().parse_args(
        ["--exercise-path-group-seed-clustering-checkpoint"]
    )

    assert args.exercise_path_group_seed_clustering_checkpoint is True


def test_checkpoint_status_includes_artifact_name(tmp_path: Path) -> None:
    checkpoint = build_path_group_seed_clustering_checkpoint(**_valid_inputs(tmp_path))
    status = _path_group_seed_clustering_checkpoint_status(checkpoint)

    assert status["artifact_name"] == PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_ARTIFACT
    assert status["status"] == "ok"


def _valid_inputs(tmp_path: Path) -> dict[str, object]:
    groups = [_cluster_group()]
    object_fallback = _group_artifact(groups)
    generated_tcl, tcl_resolution = _render_and_resolve(groups)
    return {
        "target_clock": "clk_fpl26contest",
        "seed_pool_export": _seed_pool(
            [
                _seed_path(1, slack=-1.0, start="top/src1/Q", end="top/dst/D"),
                _seed_path(2, slack=-0.5, start="top/src2/Q", end="top/dst/D"),
            ]
        ),
        "branch_extraction_report": _branch_report(),
        "anchor_resolution": {
            "schema_version": "path_group_anchor_resolution_v1",
            "status": "ok",
            "anchor_count": 1,
            "usable_anchor_count": 1,
            "unusable_anchor_count": 0,
            "resolved_emit_through_count": 1,
            "anchors": [],
        },
        "branch_clustering": _group_artifact(groups),
        "object_fallback_clustering": object_fallback,
        "generated_tcl": generated_tcl,
        "tcl_resolution": tcl_resolution,
        "requested_group_count": N_GROUPS,
        "max_group_width": MAX_GROUP_WIDTH,
        "artifact_paths": {
            PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_ARTIFACT: (
                tmp_path / PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_ARTIFACT
            )
        },
        "old_production_artifact_paths": _old_artifact_paths(tmp_path),
        "timeline_operation_names": ("export_path_group_seed_pool",),
    }


def _refresh_generated_artifacts(
    inputs: dict[str, object],
    *,
    allow_duplicates: bool = False,
) -> None:
    groups = inputs["object_fallback_clustering"]["groups"]
    generated_tcl, tcl_resolution = _render_and_resolve(
        groups,
        allow_duplicates=allow_duplicates,
    )
    inputs["generated_tcl"] = generated_tcl
    inputs["tcl_resolution"] = tcl_resolution


def _render_and_resolve(
    groups: list[dict[str, object]],
    *,
    allow_duplicates: bool = False,
) -> tuple[dict[str, object], dict[str, object]]:
    rendered_groups = [render_generated_path_group_tcl(group).to_dict() for group in groups]
    records = []
    for rendered in rendered_groups:
        is_exact = rendered["group_kind"] == GROUP_KIND_EXACT_SEED_BOUNDARY
        records.append(
            {
                "group_name": rendered["group_name"],
                "group_kind": rendered["group_kind"],
                "status": "ok",
                "no_through_fallback": rendered["no_through_fallback"],
                "from_count": len(rendered["from_set"]),
                "to_count": len(rendered["to_set"]),
                "through_count": 0 if is_exact else 1,
                "through_kind": None if is_exact else rendered["emit_through"]["object_kind"],
                "through_name": None if is_exact else rendered["emit_through"]["object_name"],
                "group_width": rendered["group_width"],
                "max_group_width": rendered["max_group_width"],
                "duplicate_predicate": False,
                "reason": None,
                "message": None,
            }
        )
    return (
        {
            "schema_version": GENERATED_PATH_GROUP_TCL_SCHEMA,
            "status": "ok",
            "group_count": len(rendered_groups),
            "groups": rendered_groups,
        },
        {
            "schema_version": GENERATED_PATH_GROUP_RESOLUTION_SCHEMA,
            "status": "ok",
            "group_count": len(records),
            "max_group_width": MAX_GROUP_WIDTH,
            "groups": records,
        },
    )


def _seed_pool(paths: list[dict[str, object]]) -> dict[str, object]:
    return {
        "path_group_seed_pool_export_schema": "path_group_seed_pool_v1",
        "source": "Vivado get_timing_paths",
        "target_clock": "clk_fpl26contest",
        "query": {
            "mode": "path_group_seed_pool",
            "setup": True,
            "max_paths_requested": 500,
            "nworst_requested": 500,
            "failing_path_count": len(paths),
        },
        "paths": paths,
    }


def _seed_path(
    rank: int,
    *,
    slack: float,
    start: str,
    end: str,
) -> dict[str, object]:
    return {
        "path_rank": rank,
        "slack_ns": slack,
        "timing_startpoint_pin": start,
        "timing_endpoint_pin": end,
        "ordered_pins": [start, "top/mid/I", end],
        "ordered_cells": ["top/src", "top/dst"],
        "ordered_nets": ["top/shared_net"],
        "net_source_pins": [start],
        "net_sink_pins": ["top/mid/I"],
    }


def _branch_report() -> dict[str, object]:
    segments = [
        _branch_segment(1, segment_index=0),
        _branch_segment(2, segment_index=0),
    ]
    return {
        "schema_version": "rapidwright_path_group_branch_extraction_v1",
        "status": "ok",
        "source": "RapidWright routed DCP",
        "requested_seed_path_count": 2,
        "requested_segment_count": len(segments),
        "resolved_segment_count": len(segments),
        "unresolved_segment_count": 0,
        "segments": segments,
    }


def _branch_segment(rank: int, *, segment_index: int) -> dict[str, object]:
    return {
        "path_id": f"seed_path_{rank:04d}",
        "path_rank": rank,
        "segment_index": segment_index,
        "net_name": "top/shared_net",
        "source_pin": f"top/src{rank}/Q",
        "sink_pin": "top/mid/I",
        "branch_status": "resolved",
        "pip_names": [f"PIP_{rank}"],
        "branch_pip_count": 1,
        "branch_node_count": 2,
        "net_pip_count": 2,
    }


def _group_artifact(groups: list[dict[str, object]]) -> dict[str, object]:
    return {
        "schema_version": "path_group_object_fallback_clusters_v1",
        "status": "ok",
        "target_clock": "clk_fpl26contest",
        "requested_groups": N_GROUPS,
        "generated_groups": len(groups),
        "seed_pool_covered_by_generated_groups": len(
            {
                path_id
                for group in groups
                for path_id in group["covered_seed_path_ids"]
            }
        ),
        "groups": groups,
        "diagnostics": {},
    }


def _cluster_group() -> dict[str, object]:
    covered = [
        _covered_path(1, admission_reason="seed_anchor"),
        _covered_path(2, admission_reason="proven_branch_overlap"),
    ]
    return {
        "group_name": "PG_AUTO_0",
        "group_kind": GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
        "seed_path_id": "seed_path_0001",
        "seed_path": covered[0],
        "seed_rank": 1,
        "seed_slack": -1.0,
        "seed_startpoint": "top/src1/Q",
        "seed_endpoint": "top/dst/D",
        "covered_seed_path_ids": ["seed_path_0001", "seed_path_0002"],
        "covered_seed_paths": covered,
        "from_set": ["top/src1/Q", "top/src2/Q"],
        "to_set": ["top/dst/D"],
        "group_width": 2,
        "max_group_width": MAX_GROUP_WIDTH,
        "no_through_fallback": False,
        "evidence_source": RAPIDWRIGHT_BRANCH_ANCHOR_SOURCE,
        "match_anchor": {
            "anchor_kind": "pip",
            "resource_names": ["PIP_1"],
        },
        "emit_through": {
            "object_kind": "pin",
            "object_name": "top/mid/I",
            "resolver_kind": "get_pins",
        },
    }


def _covered_path(
    rank: int,
    *,
    start: str | None = None,
    admission_reason: str,
) -> dict[str, object]:
    return {
        "path_id": f"seed_path_{rank:04d}",
        "rank": rank,
        "slack": -1.0 if rank == 1 else -0.5,
        "startpoint": start or f"top/src{rank}/Q",
        "endpoint": "top/dst/D",
        "admission_reason": admission_reason,
        "branch_overlap_status": "seed"
        if admission_reason == "seed_anchor"
        else "contains_anchor",
        "emit_through_present": True,
    }


def _old_artifact_paths(tmp_path: Path) -> dict[str, Path]:
    names = (
        contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT,
        contracts.VIVADO_CRITICAL_PATHS_ARTIFACT,
        contracts.VIVADO_PATH_GROUP_VALIDATION_ARTIFACT,
        contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT,
        contracts.FINAL_FEATURE_MATRIX_ARTIFACT,
    )
    result = {}
    for name in names:
        path = tmp_path / name
        path.write_text("{}", encoding="utf-8")
        result[name] = path
    return result


def _check(checkpoint: dict[str, object], name: str) -> dict[str, str]:
    return next(check for check in checkpoint["checks"] if check["name"] == name)
