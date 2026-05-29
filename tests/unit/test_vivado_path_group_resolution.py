from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

import pytest

from fpl26_agent.config import repo_root
from fpl26_agent.features.path_group_creation import (
    GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
    GROUP_KIND_EXACT_SEED_BOUNDARY,
)
from fpl26_agent.features.vivado_path_groups import (
    GENERATED_PATH_GROUP_RESOLUTION_HEADER_PREFIX,
    GENERATED_PATH_GROUP_RESOLUTION_RECORD_PREFIX,
    GENERATED_PATH_GROUP_RESOLUTION_SOURCE,
    GeneratedPathGroupTclError,
    parse_generated_path_group_resolution_output,
    render_generated_path_groups_tcl,
)


def test_parser_accepts_valid_cheap_resolution_output() -> None:
    export = render_generated_path_groups_tcl(
        _artifact(
            [
                _cluster_group(name="PG_AUTO_0", emit_kind="net", emit_name="top/n"),
                _cluster_group(name="PG_AUTO_1", rank=2, emit_kind="pin", emit_name="top/u/D"),
                _cluster_group(name="PG_AUTO_2", rank=3, emit_kind="cell", emit_name="top/u"),
                _exact_group(name="PG_AUTO_3", rank=4),
            ]
        )
    )
    output = "\n".join(
        [
            _line(
                GENERATED_PATH_GROUP_RESOLUTION_HEADER_PREFIX,
                schema_version=1,
                status="ok",
                source=GENERATED_PATH_GROUP_RESOLUTION_SOURCE,
                group_count=4,
                ok_group_count=4,
                failed_group_count=0,
                max_group_width=512,
            ),
            _record("PG_AUTO_0", kind=GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER, through_kind="net", through_name="top/n"),
            _record("PG_AUTO_1", kind=GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER, through_kind="pin", through_name="top/u/D"),
            _record("PG_AUTO_2", kind=GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER, through_kind="cell", through_name="top/u"),
            _record("PG_AUTO_3", kind=GROUP_KIND_EXACT_SEED_BOUNDARY, no_through=True, through_kind="", through_name="", through_count=0),
        ]
    )

    parsed = parse_generated_path_group_resolution_output(
        output,
        generated_tcl_export=export,
    )

    assert parsed.status == "ok"
    assert [record.through_kind for record in parsed.records] == [
        "net",
        "pin",
        "cell",
        None,
    ]
    assert parsed.to_dict()["generated_tcl"]["group_count"] == 4


def test_parser_rejects_missing_header() -> None:
    export = render_generated_path_groups_tcl(_artifact([_cluster_group()]))

    with pytest.raises(GeneratedPathGroupTclError, match="Missing"):
        parse_generated_path_group_resolution_output(
            _record(
                "PG_AUTO_0",
                kind=GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
                through_kind="net",
                through_name="top/shared_net",
            ),
            generated_tcl_export=export,
        )


def test_parser_rejects_duplicate_header() -> None:
    export = render_generated_path_groups_tcl(_artifact([_cluster_group()]))
    header = _header(group_count=1)
    output = "\n".join(
        [
            header,
            header,
            _record(
                "PG_AUTO_0",
                kind=GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
                through_kind="net",
                through_name="top/shared_net",
            ),
        ]
    )

    with pytest.raises(GeneratedPathGroupTclError, match="Duplicate"):
        parse_generated_path_group_resolution_output(output, generated_tcl_export=export)


def test_parser_rejects_duplicate_group_record() -> None:
    export = render_generated_path_groups_tcl(_artifact([_cluster_group()]))
    record = _record(
        "PG_AUTO_0",
        kind=GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
        through_kind="net",
        through_name="top/shared_net",
    )
    output = "\n".join([_header(group_count=1), record, record])

    with pytest.raises(GeneratedPathGroupTclError, match="Duplicate"):
        parse_generated_path_group_resolution_output(output, generated_tcl_export=export)


def test_parser_rejects_group_count_mismatch() -> None:
    export = render_generated_path_groups_tcl(_artifact([_cluster_group()]))
    output = "\n".join(
        [
            _header(group_count=2),
            _record(
                "PG_AUTO_0",
                kind=GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
                through_kind="net",
                through_name="top/shared_net",
            ),
        ]
    )

    with pytest.raises(GeneratedPathGroupTclError, match="group_count"):
        parse_generated_path_group_resolution_output(output, generated_tcl_export=export)


def test_parser_rejects_unsupported_through_kind() -> None:
    export = render_generated_path_groups_tcl(_artifact([_cluster_group()]))
    output = "\n".join(
        [
            _header(group_count=1),
            _record(
                "PG_AUTO_0",
                kind=GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
                through_kind="wire",
                through_name="top/shared_net",
            ),
        ]
    )

    with pytest.raises(GeneratedPathGroupTclError, match="unsupported through_kind"):
        parse_generated_path_group_resolution_output(output, generated_tcl_export=export)


def test_parser_rejects_mismatched_width_metadata() -> None:
    export = render_generated_path_groups_tcl(_artifact([_cluster_group()]))
    output = "\n".join(
        [
            _header(group_count=1),
            _record(
                "PG_AUTO_0",
                kind=GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
                through_kind="net",
                through_name="top/shared_net",
                group_width=2,
            ),
        ]
    )

    with pytest.raises(GeneratedPathGroupTclError, match="width mismatch"):
        parse_generated_path_group_resolution_output(output, generated_tcl_export=export)


def test_generated_tcl_resolution_proc_uses_only_cheap_object_resolution() -> None:
    body = _tcl_proc_body(
        repo_root() / "tcl" / "feature_extraction.tcl",
        "fpl26_resolve_generated_path_group_tcl",
    )

    assert "fpl26_feature_resolve_generated_path_group_pin_list_cached" in body
    assert "fpl26_feature_resolve_generated_path_group_through_cached" in body
    assert "group_path" not in body
    assert "set_false_path" not in body
    assert "report_timing -group" not in body

    helper = (repo_root() / "tcl" / "feature_extraction.tcl").read_text(
        encoding="utf-8"
    )
    assert "get_pins" in helper
    assert "get_nets" in helper
    assert "get_cells" in helper


def _header(*, group_count: int, max_group_width: int = 512) -> str:
    return _line(
        GENERATED_PATH_GROUP_RESOLUTION_HEADER_PREFIX,
        schema_version=1,
        status="ok",
        source=GENERATED_PATH_GROUP_RESOLUTION_SOURCE,
        group_count=group_count,
        ok_group_count=group_count,
        failed_group_count=0,
        max_group_width=max_group_width,
    )


def _record(
    group_name: str,
    *,
    kind: str,
    no_through: bool = False,
    through_kind: str,
    through_name: str,
    through_count: int = 1,
    group_width: int = 1,
    max_group_width: int = 512,
) -> str:
    return _line(
        GENERATED_PATH_GROUP_RESOLUTION_RECORD_PREFIX,
        schema_version=1,
        status="ok",
        group_name=group_name,
        group_kind=kind,
        no_through_fallback="true" if no_through else "false",
        from_count=1,
        to_count=1,
        through_count=through_count,
        through_kind=through_kind,
        through_name=through_name,
        group_width=group_width,
        max_group_width=max_group_width,
        duplicate_predicate="false",
        reason="",
        message="",
    )


def _line(prefix: str, **fields: object) -> str:
    return prefix + " " + " ".join(
        f"{key}={quote(str(value), safe='/:._-')}" for key, value in fields.items()
    )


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
) -> dict[str, object]:
    covered = _covered_path(rank)
    return {
        "group_name": name,
        "group_kind": GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
        "covered_seed_path_ids": [covered["path_id"]],
        "covered_seed_paths": [covered],
        "from_set": [covered["startpoint"]],
        "to_set": [covered["endpoint"]],
        "group_width": 1,
        "max_group_width": 512,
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
        "covered_seed_path_ids": [covered["path_id"]],
        "covered_seed_paths": [covered],
        "from_set": [covered["startpoint"]],
        "to_set": [covered["endpoint"]],
        "group_width": 1,
        "max_group_width": 512,
        "no_through_fallback": True,
        "emit_through": None,
    }


def _covered_path(rank: int) -> dict[str, object]:
    return {
        "path_id": f"seed_path_{rank:04d}",
        "rank": rank,
        "slack": -0.1 * rank,
        "startpoint": f"top/src{rank}/Q",
        "endpoint": f"top/dst{rank}/D",
        "admission_reason": "seed_anchor",
        "branch_overlap_status": "seed",
        "emit_through_present": True,
    }


def _tcl_proc_body(path: Path, proc_name: str) -> str:
    text = path.read_text(encoding="utf-8")
    prefix = f"proc {proc_name}"
    start = text.index(prefix)
    args_close = text.index("}", start)
    body_open = text.index("{", args_close + 1)
    depth = 1
    index = body_open + 1
    while index < len(text) and depth:
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
        index += 1
    if depth != 0:
        raise AssertionError(f"could not parse Tcl proc body for {proc_name}")
    return text[body_open + 1 : index - 1]
