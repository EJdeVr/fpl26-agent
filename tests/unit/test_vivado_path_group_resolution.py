from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

import pytest

from fpl26_agent.config import repo_root
from fpl26_agent.features.path_group_emit_through_resolution import (
    PATH_GROUP_EMIT_THROUGH_RESOLUTION_RECORD_PREFIX,
    PATH_GROUP_EMIT_THROUGH_RESOLUTION_SCHEMA,
    PathGroupEmitThroughResolutionError,
    finalize_path_group_emit_throughs,
    parse_emit_through_candidate_resolution_output,
)


def test_parser_accepts_single_ok_candidate() -> None:
    output = _record(
        status="ok",
        through_count=1,
        resolved_object_name="top/u/O",
    )

    parsed = parse_emit_through_candidate_resolution_output(
        output,
        expected_group_name="PG_AUTO_0",
        expected_candidate_index=0,
        expected_emit_through={"object_kind": "pin", "object_name": "top/u/O"},
    )

    assert parsed.status == "ok"
    assert parsed.resolved_object_name == "top/u/O"
    assert parsed.to_dict()["schema_version"] == PATH_GROUP_EMIT_THROUGH_RESOLUTION_SCHEMA


@pytest.mark.parametrize("status,through_count", [("unresolved", 0), ("ambiguous", 2)])
def test_parser_accepts_non_error_fallback_statuses(
    status: str,
    through_count: int,
) -> None:
    parsed = parse_emit_through_candidate_resolution_output(
        _record(status=status, through_count=through_count)
    )

    assert parsed.status == status
    assert parsed.resolved_object_name is None


def test_parser_rejects_multiple_records() -> None:
    output = "\n".join([_record(), _record()])

    with pytest.raises(PathGroupEmitThroughResolutionError, match="exactly one"):
        parse_emit_through_candidate_resolution_output(output)


def test_finalization_attempts_candidates_sequentially_and_stops_after_ok() -> None:
    session = _FakeVivadoSession(["unresolved", "ok", "ok"])

    result = finalize_path_group_emit_throughs(
        vivado_session=session,
        path_group_clustering=_clustering_payload(),
    )

    attempts = result.emit_through_resolution.attempts
    groups = result.path_group_clustering.to_dict()["groups"]
    assert [attempt.status for attempt in attempts] == ["unresolved", "ok"]
    assert len(session.calls) == 2
    assert groups[0]["emit_through"]["object_name"] == "top/good/O"
    assert groups[0]["group_kind"] == "critical_path_branch_cluster"


def test_finalization_falls_back_to_seed_boundary_when_candidates_fail() -> None:
    session = _FakeVivadoSession(["unresolved", "ambiguous"])

    result = finalize_path_group_emit_throughs(
        vivado_session=session,
        path_group_clustering=_clustering_payload(),
    )

    group = result.path_group_clustering.to_dict()["groups"][0]
    assert [attempt.status for attempt in result.emit_through_resolution.attempts] == [
        "unresolved",
        "ambiguous",
    ]
    assert group["group_kind"] == "exact_seed_boundary"
    assert group["emit_through"] is None
    assert group["from_set"] == ["top/src/Q"]
    assert group["to_set"] == ["top/dst/D"]


def test_single_candidate_tcl_proc_has_no_from_to_or_width_validation() -> None:
    body = _tcl_proc_body(
        repo_root() / "tcl" / "feature_extraction.tcl",
        "fpl26_resolve_path_group_emit_through_candidate",
    )

    assert "fpl26_feature_resolve_exact_emit_through_object" in body
    assert "group_path" not in body
    assert "report_timing" not in body
    assert "from_set" not in body
    assert "to_set" not in body
    assert "group_width" not in body


def _record(
    *,
    status: str = "ok",
    group_name: str = "PG_AUTO_0",
    candidate_index: int = 0,
    object_kind: str = "pin",
    object_name: str = "top/u/O",
    through_count: int = 1,
    resolved_object_name: str = "top/u/O",
) -> str:
    return _line(
        PATH_GROUP_EMIT_THROUGH_RESOLUTION_RECORD_PREFIX,
        schema_version=1,
        status=status,
        source="Vivado single emit-through exact resolution",
        group_name=group_name,
        candidate_index=candidate_index,
        object_kind=object_kind,
        object_name=object_name,
        through_count=through_count,
        resolved_object_name=resolved_object_name if status == "ok" else "",
        reason="",
        message="",
    )


def _line(prefix: str, **fields: object) -> str:
    return prefix + " " + " ".join(
        f"{key}={quote(str(value), safe='/:._-')}" for key, value in fields.items()
    )


def _clustering_payload() -> dict[str, object]:
    covered = {
        "path_id": "seed_path_0001",
        "rank": 1,
        "slack": -0.1,
        "startpoint": "top/src/Q",
        "endpoint": "top/dst/D",
        "admission_reason": "seed_anchor",
        "branch_overlap_status": "seed",
        "emit_through_present": True,
    }
    return {
        "schema_version": "path_group_object_fallback_clusters_v1",
        "status": "ok",
        "source": "timing truth seed pool + RapidWright branch anchors + Python overlap clustering",
        "target_clock": "clk_fpl26contest",
        "generated_groups": 1,
        "clustered_group_count": 1,
        "exact_seed_boundary_group_count": 0,
        "covered_seed_path_ids": ["seed_path_0001"],
        "covered_seed_path_count": 1,
        "groups": [
            {
                "group_name": "PG_AUTO_0",
                "generated_group_name": "PG_AUTO_0",
                "group_index": 0,
                "group_kind": "critical_path_branch_cluster",
                "seed_path_id": "seed_path_0001",
                "seed_rank": 1,
                "seed_slack": -0.1,
                "seed_startpoint": "top/src/Q",
                "seed_endpoint": "top/dst/D",
                "covered_seed_path_ids": ["seed_path_0001"],
                "covered_seed_count": 1,
                "covered_seed_paths": [covered],
                "from_set": ["top/src/Q"],
                "to_set": ["top/dst/D"],
                "group_width": 1,
                "max_group_width": 512,
                "no_through_fallback": False,
                "match_anchor": {"anchor_kind": "pip", "resource_names": ["PIP_A"]},
                "emit_through": {"object_kind": "pin", "object_name": "top/bad/O"},
                "debug_notes": [],
            }
        ],
        "resource_overlap_index_diagnostics": {
            "groups": [
                {
                    "group_index": 0,
                    "selected_emit_through_candidates": [
                        {"object_kind": "pin", "object_name": "top/bad/O"},
                        {"object_kind": "pin", "object_name": "top/good/O"},
                    ],
                }
            ]
        },
    }


class _FakeVivadoResult:
    def __init__(self, stdout: str) -> None:
        self.stdout = stdout


class _FakeVivadoSession:
    project_root = repo_root()

    def __init__(self, statuses: list[str]) -> None:
        self.statuses = statuses
        self.calls: list[str] = []

    def run_tcl(self, script: str, *, operation: str) -> _FakeVivadoResult:
        self.calls.append(script)
        index = len(self.calls) - 1
        status = self.statuses[index]
        object_name = "top/bad/O" if index == 0 else "top/good/O"
        return _FakeVivadoResult(
            _record(
                status=status,
                candidate_index=index,
                object_name=object_name,
                through_count=1 if status == "ok" else (2 if status == "ambiguous" else 0),
                resolved_object_name=object_name,
            )
        )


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
