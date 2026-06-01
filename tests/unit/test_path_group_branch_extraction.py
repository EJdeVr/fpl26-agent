from __future__ import annotations

import copy

import pytest

from fpl26_agent.feature_extraction_limits import feature_extraction_limit_hard_max
from fpl26_agent.features.path_group_branch_extraction import (
    PATH_GROUP_BRANCH_EXTRACTION_SCHEMA,
    PATH_GROUP_BRANCH_EXTRACTION_SOURCE,
    BRANCH_STATUS_RESOLVED,
    BRANCH_STATUS_UNRESOLVED,
    UNRESOLVED_REASON_NET_UNRESOLVED,
    UNRESOLVED_REASON_SITE_INTERNAL_ONLY,
    PathGroupBranchExtractionError,
    build_path_group_branch_extraction_payload,
    extract_path_group_seed_branches,
    validate_path_group_branch_extraction_report,
)


def test_payload_builder_sends_ordered_pin_seed_paths() -> None:
    payload = build_path_group_branch_extraction_payload(
        checkpoint=_checkpoint(),
        seed_pool_export=_seed_pool(),
        rw_max_net_pips_for_branch_extraction=4096,
        rw_max_branch_walk_pips=1024,
    )

    assert payload["requested_seed_path_count"] == 2
    assert "requested_segment_count" not in payload
    assert [path["path_id"] for path in payload["seed_paths"]] == [
        "seed_path_0001",
        "seed_path_0002",
    ]
    assert payload["seed_paths"][0]["ordered_pins"] == [
        "top/src1/C",
        "top/src1/Q",
        "top/mid1/D",
        "top/mid1/Q",
        "top/dst1/D",
    ]
    assert payload["limits"] == {
        "max_net_pips_for_branch_extraction": 4096,
        "max_branch_walk_pips": 1024,
    }


def test_payload_builder_rejects_missing_ordered_pins() -> None:
    seed_pool = _seed_pool()
    seed_pool["paths"][0]["ordered_pins"] = []

    with pytest.raises(PathGroupBranchExtractionError, match="ordered_pins"):
        build_path_group_branch_extraction_payload(
            checkpoint=_checkpoint(),
            seed_pool_export=seed_pool,
        )


def test_public_api_rejects_invalid_limits_before_worker_call() -> None:
    worker = _FailWorker()

    with pytest.raises(PathGroupBranchExtractionError, match="hard maximum"):
        extract_path_group_seed_branches(
            worker,
            checkpoint=_checkpoint(),
            seed_pool_export=_seed_pool(),
            rw_max_net_pips_for_branch_extraction=(
                feature_extraction_limit_hard_max(
                    "rw_max_net_pips_for_branch_geometry"
                )
                + 1
            ),
        )

    assert worker.called is False


def test_empty_seed_pool_returns_valid_empty_report_without_worker_call() -> None:
    worker = _FailWorker()
    seed_pool = _seed_pool(paths=[])

    report = extract_path_group_seed_branches(
        worker,
        checkpoint=_checkpoint(),
        seed_pool_export=seed_pool,
    )

    assert report.requested_segment_count == 0
    assert report.to_dict()["segments"] == []
    assert worker.called is False


def test_response_validator_accepts_resolved_and_unresolved_segments() -> None:
    payload = build_path_group_branch_extraction_payload(
        checkpoint=_checkpoint(),
        seed_pool_export=_seed_pool(paths=[_path_record(rank=1)]),
    )
    report = validate_path_group_branch_extraction_report(
        _branch_report(payload),
        expected_payload=payload,
    )

    assert report.requested_segment_count == 2
    assert report.resolved_segment_count == 1
    assert report.unresolved_segment_count == 1
    assert report.to_dict()["segments"][0]["pip_names"] == ["INT_X1Y2:3->4"]
    assert report.to_dict()["segment_diagnostics"] == {
        "resolved_route_segment_count": 1,
        "site_internal_or_hard_macro_segment_count": 0,
        "zero_pip_site_internal_or_hard_macro_segment_count": 0,
        "routed_unresolved_segment_count": 1,
        "unresolved_reason_counts": {"net_unresolved": 1},
    }


def test_response_validator_classifies_zero_pip_site_internal_segments() -> None:
    payload = build_path_group_branch_extraction_payload(
        checkpoint=_checkpoint(),
        seed_pool_export=_seed_pool(paths=[_path_record(rank=1)]),
    )
    raw_report = _branch_report(payload)
    raw_report["segments"][1]["unresolved_reason"] = UNRESOLVED_REASON_SITE_INTERNAL_ONLY

    report = validate_path_group_branch_extraction_report(
        raw_report,
        expected_payload=payload,
    ).to_dict()

    assert report["segment_diagnostics"] == {
        "resolved_route_segment_count": 1,
        "site_internal_or_hard_macro_segment_count": 1,
        "zero_pip_site_internal_or_hard_macro_segment_count": 1,
        "routed_unresolved_segment_count": 0,
        "unresolved_reason_counts": {"site_internal_only": 1},
    }


@pytest.mark.parametrize(
    ("mutate", "match"),
    (
        (lambda report: report.pop("schema_version"), "schema_version"),
        (
            lambda report: report["segments"][0].update(
                {"branch_status": "partly_resolved"}
            ),
            "branch_status",
        ),
        (
            lambda report: report["segments"][1].update(
                {"unresolved_reason": "mystery"}
            ),
            "unresolved_reason",
        ),
        (
            lambda report: report.update({"resolved_segment_count": 2}),
            "must match requested_segment_count",
        ),
        (lambda report: report["segments"][0].update({"pip_names": []}), "PIP"),
        (
            lambda report: report["segments"][0].update(
                {"unresolved_reason": "budget_limited"}
            ),
            "unresolved_reason",
        ),
    ),
)
def test_response_validator_rejects_malformed_reports(mutate, match: str) -> None:
    payload = build_path_group_branch_extraction_payload(
        checkpoint=_checkpoint(),
        seed_pool_export=_seed_pool(paths=[_path_record(rank=1)]),
    )
    report = _branch_report(payload)
    mutate(report)

    with pytest.raises(PathGroupBranchExtractionError, match=match):
        validate_path_group_branch_extraction_report(report, expected_payload=payload)


class _FailWorker:
    called = False

    def extract_path_group_seed_branches(self, **_kwargs):  # pragma: no cover
        self.called = True
        raise AssertionError("worker should not be called")


def _checkpoint() -> dict[str, object]:
    return {
        "path": "C:/work/design.dcp",
        "byte_count": 1234,
        "sha256": "a" * 64,
    }


def _seed_pool(*, paths: list[dict[str, object]] | None = None) -> dict[str, object]:
    return {
        "path_group_seed_pool_export_schema": "path_group_seed_pool_v1",
        "source": "Vivado get_timing_paths",
        "target_clock": "clk_fpl26contest",
        "query": {
            "mode": "path_group_seed_pool",
            "setup": True,
            "max_paths_requested": 100,
            "nworst_requested": 100,
        },
        "paths": (
            [_path_record(rank=1), _path_record(rank=2, nets=("net_c",))]
            if paths is None
            else paths
        ),
    }


def _path_record(
    *,
    rank: int,
    nets: tuple[str, ...] = ("net_a", "net_b"),
) -> dict[str, object]:
    return {
        "path_rank": rank,
        "slack_ns": -0.1 * rank,
        "timing_startpoint_pin": f"top/src{rank}/C",
        "timing_endpoint_pin": f"top/dst{rank}/D",
        "ordered_pins": [
            f"top/src{rank}/C",
            f"top/src{rank}/Q",
            f"top/mid{rank}/D",
            f"top/mid{rank}/Q",
            f"top/dst{rank}/D",
        ],
    }


def _branch_report(payload: dict[str, object]) -> dict[str, object]:
    report = {
        "schema_version": PATH_GROUP_BRANCH_EXTRACTION_SCHEMA,
        "status": "ok",
        "source": PATH_GROUP_BRANCH_EXTRACTION_SOURCE,
        "checkpoint_identity": copy.deepcopy(payload["checkpoint"]),
        "requested_seed_path_count": payload["requested_seed_path_count"],
        "requested_segment_count": 2,
        "resolved_segment_count": 1,
        "unresolved_segment_count": 1,
        "segments": [
            {
                "path_id": "seed_path_0001",
                "path_rank": 1,
                "segment_index": 0,
                "net_name": "net_a",
                "source_pin": "top/src1/Q",
                "sink_pin": "top/mid1/D",
                "branch_status": BRANCH_STATUS_RESOLVED,
                "pip_names": ["INT_X1Y2:3->4"],
                "node_names": ["INT_X1Y2:wire_sink", "INT_X1Y2:wire_source"],
                "branch_pip_count": 1,
                "branch_node_count": 2,
                "net_pip_count": 7,
            },
            {
                "path_id": "seed_path_0001",
                "path_rank": 1,
                "segment_index": 1,
                "net_name": "net_b",
                "source_pin": "top/mid1/Q",
                "sink_pin": "top/dst1/D",
                "branch_status": BRANCH_STATUS_UNRESOLVED,
                "unresolved_reason": UNRESOLVED_REASON_NET_UNRESOLVED,
                "branch_pip_count": 0,
                "branch_node_count": 0,
                "net_pip_count": 0,
            },
        ],
        "cache_metrics": {
            "route_map_cache_hits": 0,
            "route_map_cache_misses": 1,
            "branch_cache_hits": 0,
            "branch_cache_misses": 2,
            "pips_inspected": 7,
            "max_branch_length": 1,
            "analysis_cache_cell_lookup_hits": 0,
            "analysis_cache_cell_lookup_misses": 0,
            "analysis_cache_net_lookup_hits": 0,
            "analysis_cache_net_lookup_misses": 1,
            "analysis_cache_routed_net_graph_hits": 0,
            "analysis_cache_routed_net_graph_misses": 1,
            "analysis_cache_branch_geometry_hits": 0,
            "analysis_cache_branch_geometry_misses": 2,
        },
        "limits": copy.deepcopy(payload["limits"]),
    }
    return report
