from __future__ import annotations

import pytest

from fpl26_agent.features.path_group_creation import (
    GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
    GROUP_KIND_EXACT_SEED_BOUNDARY,
)
from fpl26_agent.features.rapidwright_mapping import (
    PATH_GROUP_PREDICATE_MAPPING_PAYLOAD_SCHEMA,
    RapidWrightMappingError,
    build_path_group_predicate_mapping_payload,
)
from fpl26_agent.features.vivado_timing import PATH_GROUP_SEED_POOL_EXPORT_SCHEMA


def test_clustered_group_representative_paths_are_covered_seed_paths_only() -> None:
    payload = build_path_group_predicate_mapping_payload(
        checkpoint=_checkpoint(),
        seed_pool_export=_seed_pool([_path(1), _path(2), _path(3)]),
        path_group_clustering=_clustering([_cluster_group([1, 2])]),
        generated_tcl=_generated_tcl(["PG_AUTO_0"]),
    )

    group = payload["candidate_groups"][0]
    assert payload["schema_version"] == PATH_GROUP_PREDICATE_MAPPING_PAYLOAD_SCHEMA
    assert group["covered_seed_path_ids"] == ["seed_path_0001", "seed_path_0002"]
    assert [path["path_id"] for path in group["representative_paths"]] == [
        "seed_path_0001",
        "seed_path_0002",
    ]
    assert "seed_path_0003" not in {
        path["path_id"] for path in group["representative_paths"]
    }
    assert group["from_set"] == ["top/src1/Q", "top/src2/Q"]
    assert group["to_set"] == ["top/dst1/D", "top/dst2/D"]
    assert group["emit_through"] == {"object_kind": "net", "object_name": "top/shared"}
    assert group["match_anchor"]["resource"] == "BRANCH:top/shared"
    assert "group_path -name PG_AUTO_0" in group["group_path_command"]


def test_exact_seed_boundary_representative_path_is_single_covered_seed() -> None:
    payload = build_path_group_predicate_mapping_payload(
        checkpoint=_checkpoint(),
        seed_pool_export=_seed_pool([_path(1), _path(2)]),
        path_group_clustering=_clustering([_exact_group(1)]),
    )

    group = payload["candidate_groups"][0]
    assert group["group_kind"] == GROUP_KIND_EXACT_SEED_BOUNDARY
    assert group["no_through_fallback"] is True
    assert group["emit_through"] is None
    assert [path["path_id"] for path in group["representative_paths"]] == [
        "seed_path_0001"
    ]


def test_predicate_mapping_rejects_missing_covered_seed_path() -> None:
    with pytest.raises(RapidWrightMappingError, match="missing from seed pool"):
        build_path_group_predicate_mapping_payload(
            checkpoint=_checkpoint(),
            seed_pool_export=_seed_pool([_path(1)]),
            path_group_clustering=_clustering([_cluster_group([1, 2])]),
        )


def test_representative_cap_preserves_full_covered_seed_metadata() -> None:
    payload = build_path_group_predicate_mapping_payload(
        checkpoint=_checkpoint(),
        seed_pool_export=_seed_pool([_path(1), _path(2), _path(3)]),
        path_group_clustering=_clustering([_cluster_group([1, 2, 3])]),
        rw_mapping_max_representative_paths_per_group=1,
    )

    group = payload["candidate_groups"][0]
    assert group["covered_seed_path_ids"] == [
        "seed_path_0001",
        "seed_path_0002",
        "seed_path_0003",
    ]
    assert [path["path_id"] for path in group["representative_paths"]] == [
        "seed_path_0001"
    ]
    assert group["mapping_payload_limits"]["representative_paths_omitted_count"] == 2
    assert group["mapping_payload_limits"]["payload_limited"] is True


def _checkpoint() -> dict[str, object]:
    return {"path": "C:/tmp/design.dcp", "byte_count": 123, "sha256": "a" * 64}


def _seed_pool(paths: list[dict[str, object]]) -> dict[str, object]:
    return {
        "path_group_seed_pool_export_schema": PATH_GROUP_SEED_POOL_EXPORT_SCHEMA,
        "source": "Vivado report_timing",
        "target_clock": "clk",
        "query": {"max_paths_requested": 500, "nworst_requested": 500},
        "paths": paths,
    }


def _path(rank: int) -> dict[str, object]:
    return {
        "path_rank": rank,
        "slack_ns": -0.1 * rank,
        "requirement_ns": 4.0,
        "datapath_delay_ns": 4.0 + (0.1 * rank),
        "net_delay_ns": 2.5,
        "logic_delay_ns": 1.5 + (0.1 * rank),
        "net_delay_percent": 100.0 * 2.5 / (4.0 + (0.1 * rank)),
        "logic_delay_percent": 100.0 * (1.5 + (0.1 * rank)) / (4.0 + (0.1 * rank)),
        "logic_levels": 3,
        "setup_clock_skew_ns": -0.01 * rank,
        "timing_startpoint_pin": f"top/src{rank}/Q",
        "first_data_source_pin": f"top/src{rank}/Q",
        "timing_endpoint_pin": f"top/dst{rank}/D",
        "capture_data_pin": f"top/dst{rank}/D",
        "ordered_pins": [
            f"top/src{rank}/Q",
            f"top/lut{rank}/I0",
            f"top/lut{rank}/O",
            f"top/dst{rank}/D",
        ],
        "ordered_cells": [f"top/src{rank}", f"top/lut{rank}", f"top/dst{rank}"],
        "ordered_nets": ["top/shared"],
        "net_source_pins": [f"top/lut{rank}/O"],
        "net_sink_pins": [f"top/dst{rank}/D"],
        "evidence_limits": {
            "source": "Vivado timing path export",
            "status": "complete",
            "paths_considered": 1,
            "source_limited": False,
            "limits": {},
            "branch_extraction": {"source_limited": False},
        },
        "branch_extraction": {"source_limited": False},
    }


def _clustering(groups: list[dict[str, object]]) -> dict[str, object]:
    return {"schema_version": "path_group_object_fallback_clustering_v1", "groups": groups}


def _cluster_group(ranks: list[int]) -> dict[str, object]:
    return {
        "group_name": "PG_AUTO_0",
        "group_kind": GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
        "seed_path_id": "seed_path_0001",
        "seed_rank": 1,
        "seed_slack": -0.1,
        "seed_startpoint": "top/src1/Q",
        "seed_endpoint": "top/dst1/D",
        "covered_seed_path_ids": [f"seed_path_{rank:04d}" for rank in ranks],
        "covered_seed_paths": [
            {
                "path_id": f"seed_path_{rank:04d}",
                "rank": rank,
                "slack": -0.1 * rank,
                "startpoint": f"top/src{rank}/Q",
                "endpoint": f"top/dst{rank}/D",
                "admission_reason": "seed_anchor" if rank == 1 else "proven_branch_overlap",
                "branch_overlap_status": "seed" if rank == 1 else "shared_branch",
            }
            for rank in ranks
        ],
        "from_set": [f"top/src{rank}/Q" for rank in ranks],
        "to_set": [f"top/dst{rank}/D" for rank in ranks],
        "group_width": len(ranks) * len(ranks),
        "max_group_width": 512,
        "match_anchor": {"kind": "rapidwright_branch", "resource": "BRANCH:top/shared"},
        "emit_through": {"object_kind": "net", "object_name": "top/shared"},
        "no_through_fallback": False,
    }


def _exact_group(rank: int) -> dict[str, object]:
    return {
        "group_name": "PG_AUTO_0",
        "group_kind": GROUP_KIND_EXACT_SEED_BOUNDARY,
        "seed_path_id": f"seed_path_{rank:04d}",
        "seed_rank": rank,
        "seed_slack": -0.1 * rank,
        "seed_startpoint": f"top/src{rank}/Q",
        "seed_endpoint": f"top/dst{rank}/D",
        "covered_seed_path_ids": [f"seed_path_{rank:04d}"],
        "covered_seed_paths": [
            {
                "path_id": f"seed_path_{rank:04d}",
                "rank": rank,
                "slack": -0.1 * rank,
                "startpoint": f"top/src{rank}/Q",
                "endpoint": f"top/dst{rank}/D",
                "admission_reason": "seed_anchor",
                "branch_overlap_status": "seed",
            }
        ],
        "from_set": [f"top/src{rank}/Q"],
        "to_set": [f"top/dst{rank}/D"],
        "group_width": 1,
        "max_group_width": 512,
        "match_anchor": None,
        "emit_through": None,
        "no_through_fallback": True,
    }


def _generated_tcl(group_names: list[str]) -> dict[str, object]:
    return {
        "schema_version": "path_group_generated_commands_v1",
        "groups": [
            {
                "group_name": group_name,
                "generated_tcl_text": f"group_path -name {group_name}",
            }
            for group_name in group_names
        ],
    }
