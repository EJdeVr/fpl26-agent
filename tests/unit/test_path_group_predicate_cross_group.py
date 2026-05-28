from __future__ import annotations

import pytest

from fpl26_agent.features.contracts import CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION
from fpl26_agent.features.cross_group import (
    CrossGroupContextError,
    build_cross_group_context,
)
from fpl26_agent.features.path_group_creation import GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER


def test_cross_group_context_uses_predicate_relationship_evidence() -> None:
    result = build_cross_group_context(
        snapshot=_snapshot(reference_contains_worst=True),
        rapidwright_enrichment=_enrichment(),
        global_context=_global_context(),
    )

    relationship = result.cross_group_context["relationships"][0]
    assert relationship["relationship_reasons"] == [
        "shared_seed_path",
        "shared_seed_startpoint",
        "shared_seed_endpoint",
        "shared_emit_through_object",
        "shared_match_anchor_resource",
        "shared_net",
        "shared_route_pips",
        "shared_route_tiles",
        "shared_vivado_congestion_area",
        "shared_rapidwright_pressure_region",
    ]
    assert relationship["shared_seed_path_ids"] == ["seed_path_0002"]
    assert relationship["shared_seed_startpoints"] == ["top/shared_src/Q"]
    assert relationship["shared_seed_endpoints"] == ["top/shared_dst/D"]
    assert relationship["shared_emit_through_objects"] == ["net:top/shared_net"]
    assert relationship["shared_match_anchor_resources"] == ["BRANCH:shared"]
    assert "shared_data_sources" not in relationship


def test_cross_group_context_validates_reference_contains_worst_seed_path() -> None:
    with pytest.raises(CrossGroupContextError, match="absolute worst"):
        build_cross_group_context(
            snapshot=_snapshot(reference_contains_worst=False),
            rapidwright_enrichment=_enrichment(),
            global_context=_global_context(),
        )


def _snapshot(*, reference_contains_worst: bool) -> dict[str, object]:
    return {
        "schema_version": CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION,
        "target_clock": "clk",
        "current_most_critical_group_id": "PG_AUTO_0",
        "candidate_path_groups": [
            _group(
                "PG_AUTO_0",
                ["seed_path_0001", "seed_path_0002"],
                ["top/src1/Q", "top/shared_src/Q"],
                ["top/dst1/D", "top/shared_dst/D"],
                contains_worst=reference_contains_worst,
                worst_slack=-0.4,
            ),
            _group(
                "PG_AUTO_1",
                ["seed_path_0002", "seed_path_0003"],
                ["top/shared_src/Q", "top/src3/Q"],
                ["top/shared_dst/D", "top/dst3/D"],
                contains_worst=False,
                worst_slack=-0.2,
            ),
        ],
    }


def _group(
    group_id: str,
    path_ids: list[str],
    from_set: list[str],
    to_set: list[str],
    *,
    contains_worst: bool,
    worst_slack: float,
) -> dict[str, object]:
    return {
        "candidate_group_id": group_id,
        "generated_vivado_path_group_name": group_id,
        "group_kind": GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
        "covered_seed_path_ids": path_ids,
        "covered_seed_paths": [
            {
                "path_id": path_id,
                "startpoint": from_set[min(index, len(from_set) - 1)],
                "endpoint": to_set[min(index, len(to_set) - 1)],
            }
            for index, path_id in enumerate(path_ids)
        ],
        "from_set": from_set,
        "to_set": to_set,
        "emit_through": {"object_kind": "net", "object_name": "top/shared_net"},
        "match_anchor": {"kind": "rapidwright_branch", "resource": "BRANCH:shared"},
        "contains_current_absolute_worst_path": contains_worst,
        "timing": {"worst_slack_ns": worst_slack, "tns_ns": worst_slack},
        "congestion_and_pressure_overlap": {
            "vivado": {"collected": True, "areas": [{"area_id": "area_a"}]},
            "rapidwright_pressure": {
                "computed": True,
                "regions": [{"region_id": "pressure_a"}],
            },
        },
    }


def _enrichment() -> dict[str, object]:
    return {
        "candidate_groups": [
            _enrichment_group("PG_AUTO_0"),
            _enrichment_group("PG_AUTO_1"),
        ],
    }


def _enrichment_group(group_id: str) -> dict[str, object]:
    return {
        "candidate_group_id": group_id,
        "route_branch_details": [
            {
                "net": "top/shared_net",
                "route_pip_keys": ["TILE_X0Y0:1->2"],
                "route_tile_keys": ["TILE_X0Y0"],
                "route_pip_count": 1,
                "route_tile_count": 1,
            }
        ],
        "route_branch_summary": {"candidate_branch_count": 1},
    }


def _global_context() -> dict[str, object]:
    return {
        "vivado_congestion_summary": {
            "collected": True,
            "areas": [{"area_id": "area_a"}],
        },
        "rapidwright_routing_pressure_summary": {
            "computed": True,
            "top_pressure_regions": [{"region_id": "pressure_a"}],
        },
    }
