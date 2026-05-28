from __future__ import annotations

import importlib

from fpl26_agent.features import path_group_creation as facade
from fpl26_agent.features.path_groups import clustering
from fpl26_agent.features.path_groups import models
from fpl26_agent.features.path_groups import serialization
from fpl26_agent.features.path_groups import validation


def test_legacy_facade_exports_every_public_name() -> None:
    for name in facade.__all__:
        assert getattr(facade, name) is not None, name


def test_new_owner_modules_are_importable() -> None:
    for module_name in (
        "fpl26_agent.features.path_groups.models",
        "fpl26_agent.features.path_groups.clustering",
        "fpl26_agent.features.path_groups.serialization",
        "fpl26_agent.features.path_groups.validation",
    ):
        assert importlib.import_module(module_name) is not None


def test_facade_returns_objects_from_owner_modules() -> None:
    assert facade.SeedPathRecord is models.SeedPathRecord
    assert facade.PathGroupPredicate is models.PathGroupPredicate
    assert facade.PathGroupCreationError is validation.PathGroupCreationError
    assert (
        facade.build_exact_seed_boundary_predicate
        is clustering.build_exact_seed_boundary_predicate
    )
    assert (
        facade.build_path_groups_with_object_fallback
        is clustering.build_path_groups_with_object_fallback
    )
    assert (
        facade.canonical_predicate_identity_json
        is serialization.canonical_predicate_identity_json
    )
    assert facade.path_group_id_for_predicate is serialization.path_group_id_for_predicate


def test_public_constant_values_remain_stable() -> None:
    assert facade.GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER == (
        "critical_path_branch_cluster"
    )
    assert facade.GROUP_KIND_EXACT_SEED_BOUNDARY == "exact_seed_boundary"
    assert facade.PREDICATE_GROUP_ID_PREFIX == "pg_"
    assert facade.PREDICATE_HASH_HEX_CHARS == 10
    assert facade.PATH_GROUP_BRANCH_CLUSTERING_SCHEMA == (
        "path_group_branch_clusters_v1"
    )
    assert facade.PATH_GROUP_BRANCH_CLUSTERS_ARTIFACT == (
        "path_group_branch_clusters.json"
    )
    assert facade.PATH_GROUP_OBJECT_FALLBACK_CLUSTERING_SCHEMA == (
        "path_group_object_fallback_clusters_v1"
    )
    assert facade.PATH_GROUP_OBJECT_FALLBACK_CLUSTERS_ARTIFACT == (
        "path_group_object_fallback_clusters.json"
    )
    assert facade.N_GROUPS == 5
    assert facade.PG_AUTO_NAME_PREFIX == "PG_AUTO_"
    assert facade.MAX_GROUP_WIDTH == 512
    assert facade.LOW_AMBIGUITY_HIGH_FANOUT_THRESHOLD_DEFAULT == 512
    assert facade.LOW_AMBIGUITY_VIVADO_OBJECT_FALLBACK_SOURCE == (
        "low_ambiguity_vivado_object_fallback"
    )
    assert facade.RAPIDWRIGHT_BRANCH_ANCHOR_SOURCE == "rapidwright_branch_anchor"
    assert facade.EXACT_SEED_BOUNDARY_SOURCE == "exact_seed_boundary"


def test_representative_exact_seed_boundary_output_shape() -> None:
    seed = facade.SeedPathRecord(
        path_id="seed_path_0001",
        rank=1,
        slack=-0.3,
        startpoint="top/src/C",
        endpoint="top/dst/D",
    )

    predicate = facade.build_exact_seed_boundary_predicate(
        seed,
        failing_seed_pool_path_ids=("seed_path_0001",),
    )
    payload = predicate.to_dict()

    assert payload["group_kind"] == facade.GROUP_KIND_EXACT_SEED_BOUNDARY
    assert payload["covered_seed_path_ids"] == ["seed_path_0001"]
    assert payload["from_set"] == ["top/src/C"]
    assert payload["to_set"] == ["top/dst/D"]
    assert payload["group_width"] == 1
    assert payload["no_through_fallback"] is True


def test_representative_branch_cluster_output_shape() -> None:
    seed = facade.SeedPathRecord("seed_path_0001", 1, -0.3, "top/src1/C", "top/dst/D")
    companion = facade.SeedPathRecord(
        "seed_path_0002",
        2,
        -0.2,
        "top/src2/C",
        "top/dst/D",
    )
    predicate = facade.build_clustered_path_group_predicate(
        seed_path=seed,
        covered_seed_paths=(
            facade.CoveredSeedPath.from_seed_path(
                seed,
                admission_reason=facade.ADMISSION_REASON_SEED_ANCHOR,
                branch_overlap_status=facade.BRANCH_OVERLAP_STATUS_SEED,
                emit_through_present=True,
            ),
            facade.CoveredSeedPath.from_seed_path(
                companion,
                admission_reason=facade.ADMISSION_REASON_PROVEN_BRANCH_OVERLAP,
                branch_overlap_status=(
                    facade.BRANCH_OVERLAP_STATUS_CONTAINS_ANCHOR
                ),
                emit_through_present=True,
            ),
        ),
        match_anchor=facade.MatchAnchor(
            anchor_kind=facade.ANCHOR_KIND_PIP,
            resource_names=("INT_X0Y0/PIP_A",),
        ),
        emit_through=facade.EmitThroughObject(
            object_kind=facade.EMIT_THROUGH_KIND_NET,
            object_name="top/shared_net",
        ),
        failing_seed_pool_path_ids=("seed_path_0001", "seed_path_0002"),
    )
    payload = predicate.to_dict()

    assert payload["group_kind"] == facade.GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER
    assert payload["covered_seed_count"] == 2
    assert payload["emit_through"]["object_name"] == "top/shared_net"
    assert payload["group_width"] <= facade.MAX_GROUP_WIDTH


def test_representative_object_fallback_keeps_pg_auto_0_on_worst_seed() -> None:
    artifact = facade.build_path_groups_with_object_fallback(
        seed_pool_export=_seed_pool(),
        branch_anchor_resolution=_empty_anchor_resolution(),
        requested_groups=2,
    ).to_dict()

    first_group = artifact["groups"][0]
    assert first_group["group_name"] == "PG_AUTO_0"
    assert first_group["seed_path_id"] == "seed_path_0001"
    assert "seed_path_0001" in first_group["covered_seed_path_ids"]
    assert first_group["group_width"] <= facade.MAX_GROUP_WIDTH
    assert artifact["schema_version"] == (
        facade.PATH_GROUP_OBJECT_FALLBACK_CLUSTERING_SCHEMA
    )


def _seed_pool() -> dict[str, object]:
    return {
        "path_group_seed_pool_export_schema": "path_group_seed_pool_v1",
        "target_clock": "clk_fpl26contest",
        "query": {
            "max_paths_requested": 2,
            "nworst_requested": 2,
            "failing_path_count": 2,
        },
        "paths": [
            _path(1, "seed_path_0001", -0.3, "top/src1/C", "top/dst1/D"),
            _path(2, "seed_path_0002", -0.2, "top/src2/C", "top/dst2/D"),
        ],
    }


def _path(
    rank: int,
    path_id: str,
    slack: float,
    startpoint: str,
    endpoint: str,
) -> dict[str, object]:
    return {
        "path_rank": rank,
        "path_id": path_id,
        "slack_ns": slack,
        "timing_startpoint_pin": startpoint,
        "timing_endpoint_pin": endpoint,
        "ordered_pins": [startpoint, "top/shared/D", endpoint],
        "ordered_cells": [f"top/src_cell_{rank}", f"top/dst_cell_{rank}"],
        "ordered_nets": [f"top/local_{rank}", "top/shared_net"],
    }


def _empty_anchor_resolution() -> dict[str, object]:
    return {
        "schema_version": "path_group_anchor_resolution_v1",
        "source_artifacts": {
            "branch_extraction_schema": "rapidwright_path_group_branch_extraction_v1",
        },
        "branch_extraction_metadata": {
            "resolved_segment_count": 0,
            "unresolved_segment_count": 0,
        },
        "anchors": [],
    }
