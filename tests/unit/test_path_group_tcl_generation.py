from __future__ import annotations

import json

import pytest

from fpl26_agent.features.path_group_creation import (
    GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
    GROUP_KIND_EXACT_SEED_BOUNDARY,
)
from fpl26_agent.features.vivado_path_groups import (
    GENERATED_PATH_GROUP_TCL_SCHEMA,
    GeneratedPathGroupTclError,
    render_generated_path_group_tcl,
    render_generated_path_groups_tcl,
)


def test_clustered_group_tcl_generation_uses_net_emit_through() -> None:
    group = render_generated_path_group_tcl(
        _cluster_group(emit_kind="net", emit_name="top/shared_net")
    )

    assert "set PG_AUTO_0_FROM [get_pins -quiet [list {top/src1/Q}]]" in (
        group.generated_tcl_text
    )
    assert "set PG_AUTO_0_TO [get_pins -quiet [list {top/dst1/D}]]" in (
        group.generated_tcl_text
    )
    assert "set PG_AUTO_0_THROUGH [get_nets -quiet [list {top/shared_net}]]" in (
        group.generated_tcl_text
    )
    assert "group_path -name {PG_AUTO_0}" in group.generated_tcl_text
    assert "-through ${PG_AUTO_0_THROUGH}" in group.generated_tcl_text
    assert group.to_dict()["covered_seed_path_ids"] == ["seed_path_0001"]
    assert group.to_dict()["covered_seed_paths"][0]["startpoint"] == "top/src1/Q"


def test_clustered_group_tcl_generation_uses_pin_emit_through() -> None:
    group = render_generated_path_group_tcl(
        _cluster_group(emit_kind="pin", emit_name="top/u_mid/D")
    )

    assert "set PG_AUTO_0_THROUGH [get_pins -quiet [list {top/u_mid/D}]]" in (
        group.generated_tcl_text
    )


def test_clustered_group_tcl_generation_uses_cell_emit_through() -> None:
    group = render_generated_path_group_tcl(
        _cluster_group(emit_kind="cell", emit_name="top/u_mid")
    )

    assert "set PG_AUTO_0_THROUGH [get_cells -quiet [list {top/u_mid}]]" in (
        group.generated_tcl_text
    )


def test_exact_seed_boundary_tcl_generation_omits_through() -> None:
    group = render_generated_path_group_tcl(_exact_group())

    assert group.group_kind == GROUP_KIND_EXACT_SEED_BOUNDARY
    assert "-through" not in group.generated_tcl_text
    assert "set PG_AUTO_0_FROM [get_pins -quiet [list {top/src1/Q}]]" in (
        group.generated_tcl_text
    )
    assert "group_path -name {PG_AUTO_0}" in group.generated_tcl_text


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("from_set", [], "from_set must not be empty"),
        ("to_set", [], "to_set must not be empty"),
    ],
)
def test_renderer_rejects_empty_boundaries(
    field: str,
    value: list[str],
    message: str,
) -> None:
    group = _cluster_group()
    group[field] = value

    with pytest.raises(GeneratedPathGroupTclError, match=message):
        render_generated_path_group_tcl(group)


def test_renderer_rejects_clustered_group_with_missing_emit_through() -> None:
    group = _cluster_group()
    group["emit_through"] = None

    with pytest.raises(GeneratedPathGroupTclError, match="require emit_through"):
        render_generated_path_group_tcl(group)


def test_renderer_rejects_unsupported_emit_through_kind() -> None:
    group = _cluster_group(emit_kind="wire")

    with pytest.raises(GeneratedPathGroupTclError, match="unsupported"):
        render_generated_path_group_tcl(group)


def test_renderer_rejects_exact_fallback_with_emit_through() -> None:
    group = _exact_group()
    group["emit_through"] = {
        "object_kind": "net",
        "object_name": "top/unexpected",
    }

    with pytest.raises(GeneratedPathGroupTclError, match="must not have emit_through"):
        render_generated_path_group_tcl(group)


def test_renderer_rejects_exact_fallback_covering_multiple_seed_paths() -> None:
    group = _exact_group()
    group["covered_seed_path_ids"] = ["seed_path_0001", "seed_path_0002"]
    group["covered_seed_paths"] = [
        _covered_path(1),
        _covered_path(2, start="top/src1/Q", end="top/dst1/D"),
    ]

    with pytest.raises(GeneratedPathGroupTclError, match="cover exactly one"):
        render_generated_path_group_tcl(group)


def test_renderer_rejects_group_width_mismatch() -> None:
    group = _cluster_group(width=7)

    with pytest.raises(GeneratedPathGroupTclError, match="group_width"):
        render_generated_path_group_tcl(group)


def test_renderer_rejects_group_width_above_max() -> None:
    group = _cluster_group(
        from_set=("top/src1/Q", "top/src2/Q"),
        to_set=("top/dst1/D", "top/dst2/D"),
        max_group_width=3,
    )

    with pytest.raises(GeneratedPathGroupTclError, match="exceeds max_group_width"):
        render_generated_path_group_tcl(group)


def test_renderer_rejects_exact_duplicate_predicates() -> None:
    duplicate_a = _cluster_group(name="PG_AUTO_0")
    duplicate_b = _cluster_group(name="PG_AUTO_1")

    with pytest.raises(GeneratedPathGroupTclError, match="duplicate"):
        render_generated_path_groups_tcl(_artifact([duplicate_a, duplicate_b]))


def test_generated_tcl_uses_only_covered_seed_boundaries() -> None:
    group = _cluster_group(
        from_set=("top/src1/Q", "top/src2/Q"),
        to_set=("top/dst1/D",),
        covered_paths=[
            _covered_path(1, start="top/src1/Q", end="top/dst1/D"),
            _covered_path(2, start="top/src2/Q", end="top/dst1/D"),
        ],
    )
    rendered = render_generated_path_group_tcl(group)

    assert "{top/src1/Q}" in rendered.generated_tcl_text
    assert "{top/src2/Q}" in rendered.generated_tcl_text
    assert "{top/not_covered/Q}" not in rendered.generated_tcl_text

    group["from_set"] = ["top/not_covered/Q", "top/src2/Q"]
    with pytest.raises(GeneratedPathGroupTclError, match="from_set must equal"):
        render_generated_path_group_tcl(group)


def test_generated_tcl_quotes_tcl_sensitive_object_names() -> None:
    group = _cluster_group(
        from_set=("top/src pin/Q",),
        to_set=("top/dst[0]/D",),
        emit_name="top/net;with$dollar",
        covered_paths=[
            _covered_path(1, start="top/src pin/Q", end="top/dst[0]/D"),
        ],
    )

    rendered = render_generated_path_group_tcl(group)

    assert "{top/src pin/Q}" in rendered.generated_tcl_text
    assert "{top/dst[0]/D}" in rendered.generated_tcl_text
    assert "{top/net;with$dollar}" in rendered.generated_tcl_text


def test_export_serialization_is_json_compatible_and_stable() -> None:
    export = render_generated_path_groups_tcl(
        _artifact([_cluster_group(), _exact_group(name="PG_AUTO_1", rank=2)])
    )
    payload = export.to_dict()

    assert payload["schema_version"] == GENERATED_PATH_GROUP_TCL_SCHEMA
    assert payload["group_count"] == 2
    assert json.dumps(payload, sort_keys=True) == json.dumps(
        render_generated_path_groups_tcl(payload).to_dict(),
        sort_keys=True,
    )


def test_export_allows_shared_boundary_pins_and_through_objects_across_groups() -> None:
    export = render_generated_path_groups_tcl(
        _artifact(
            [
                _cluster_group(
                    name="PG_AUTO_0",
                    rank=1,
                    from_set=("top/shared_src/Q",),
                    to_set=("top/dst1/D",),
                    emit_name="top/shared_net",
                    covered_paths=[
                        _covered_path(
                            1,
                            start="top/shared_src/Q",
                            end="top/dst1/D",
                        )
                    ],
                ),
                _cluster_group(
                    name="PG_AUTO_1",
                    rank=2,
                    from_set=("top/shared_src/Q",),
                    to_set=("top/dst2/D",),
                    emit_name="top/shared_net",
                    covered_paths=[
                        _covered_path(
                            2,
                            start="top/shared_src/Q",
                            end="top/dst2/D",
                        )
                    ],
                ),
            ]
        )
    )

    payload = export.to_dict()

    assert payload["group_count"] == 2
    assert [group["group_name"] for group in payload["groups"]] == [
        "PG_AUTO_0",
        "PG_AUTO_1",
    ]
    assert [group["from_set"] for group in payload["groups"]] == [
        ["top/shared_src/Q"],
        ["top/shared_src/Q"],
    ]
    assert [
        group["emit_through"]["object_name"]
        for group in payload["groups"]
    ] == ["top/shared_net", "top/shared_net"]


def _artifact(groups: list[dict[str, object]]) -> dict[str, object]:
    return {
        "schema_version": "path_group_object_fallback_clustering_v1",
        "target_clock": "clk_fpl26contest",
        "groups": groups,
    }


def _cluster_group(
    *,
    name: str = "PG_AUTO_0",
    rank: int = 1,
    emit_kind: str = "net",
    emit_name: str = "top/shared_net",
    from_set: tuple[str, ...] = ("top/src1/Q",),
    to_set: tuple[str, ...] = ("top/dst1/D",),
    covered_paths: list[dict[str, object]] | None = None,
    width: int | None = None,
    max_group_width: int = 512,
) -> dict[str, object]:
    if covered_paths is None:
        covered_paths = [
            _covered_path(
                rank,
                start=from_set[0],
                end=to_set[0],
            )
        ]
    return {
        "group_name": name,
        "group_kind": GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
        "seed_path_id": f"seed_path_{rank:04d}",
        "seed_path": _covered_path(rank, start=from_set[0], end=to_set[0]),
        "covered_seed_path_ids": [
            str(path["path_id"]) for path in covered_paths
        ],
        "covered_seed_paths": covered_paths,
        "from_set": list(from_set),
        "to_set": list(to_set),
        "group_width": width if width is not None else len(from_set) * len(to_set),
        "max_group_width": max_group_width,
        "no_through_fallback": False,
        "emit_through": {
            "object_kind": emit_kind,
            "object_name": emit_name,
            "resolver_kind": {
                "net": "get_nets",
                "pin": "get_pins",
                "cell": "get_cells",
            }.get(emit_kind, "get_unknown"),
        },
    }


def _exact_group(
    *,
    name: str = "PG_AUTO_0",
    rank: int = 1,
) -> dict[str, object]:
    covered = _covered_path(rank)
    return {
        "group_name": name,
        "group_kind": GROUP_KIND_EXACT_SEED_BOUNDARY,
        "seed_path_id": f"seed_path_{rank:04d}",
        "seed_path": covered,
        "covered_seed_path_ids": [f"seed_path_{rank:04d}"],
        "covered_seed_paths": [covered],
        "from_set": [covered["startpoint"]],
        "to_set": [covered["endpoint"]],
        "group_width": 1,
        "max_group_width": 512,
        "no_through_fallback": True,
        "emit_through": None,
    }


def _covered_path(
    rank: int,
    *,
    start: str | None = None,
    end: str | None = None,
) -> dict[str, object]:
    return {
        "path_id": f"seed_path_{rank:04d}",
        "rank": rank,
        "slack": -0.1 * rank,
        "startpoint": start or f"top/src{rank}/Q",
        "endpoint": end or f"top/dst{rank}/D",
        "admission_reason": "seed_anchor" if rank == 1 else "proven_branch_overlap",
        "branch_overlap_status": "seed" if rank == 1 else "contains_anchor",
        "emit_through_present": True,
    }
