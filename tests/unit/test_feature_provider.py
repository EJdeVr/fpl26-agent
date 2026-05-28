from __future__ import annotations

from copy import deepcopy
from typing import Any

import pytest

from fpl26_agent.features.extraction import FeatureEvidenceExtractionResult
from fpl26_agent.features.views.common import FeatureViewProjectionError
from tests.evidence_fixtures import (
    candidate_group,
    candidate_path_group_snapshot,
    evidence_feature_snapshot_object,
    global_context,
)


def test_feature_provider_memoizes_full_production_result() -> None:
    from fpl26_agent.features.core.provider import FeatureProvider

    calls: list[dict[str, Any]] = []
    result = _feature_result()

    def extraction_fn(**kwargs: Any) -> FeatureEvidenceExtractionResult:
        calls.append(kwargs)
        return result

    provider = _provider(extraction_fn)

    assert provider.get_feature_snapshot() is result.feature_snapshot
    assert provider.get_global_features()["benchmark_id"] == "fixture"
    assert provider.get_seed_pool() == {"seed_pool": "fixture"}
    assert provider.get_path_groups() == {"path_groups": "fixture"}
    assert provider.get_full_production_bundle() is result
    assert len(calls) == 1
    assert calls[0]["benchmark_id"] == "bench"
    assert calls[0]["previous_attempts"] == ({"action": "prior"},)


def test_provider_views_match_existing_view_builders() -> None:
    from fpl26_agent.features.core.provider import FeatureProvider
    from fpl26_agent.features.views.global_view import build_global_feature_view
    from fpl26_agent.features.views.group_view import build_group_feature_view
    from fpl26_agent.features.views.overlap_view import (
        build_overlap_summary_view,
        build_pair_overlap_view,
    )
    from fpl26_agent.features.views.path_group_index_view import (
        build_path_group_index_view,
    )

    snapshot = _two_group_snapshot_object()
    result = _feature_result(feature_snapshot=snapshot)
    provider = _provider(lambda **_: result)

    assert provider.get_global_features() == build_global_feature_view(snapshot)
    assert provider.get_group_index() == build_path_group_index_view(snapshot)
    assert provider.get_group_features("PG_AUTO_0") == build_group_feature_view(
        snapshot,
        "PG_AUTO_0",
    )
    assert provider.get_most_critical_group_features() == build_group_feature_view(
        snapshot,
        "PG_AUTO_0",
    )
    assert provider.get_overlap_summary() == build_overlap_summary_view(snapshot)
    assert provider.get_overlap_features("PG_AUTO_0", "PG_AUTO_1") == (
        build_pair_overlap_view(snapshot, "PG_AUTO_0", "PG_AUTO_1")
    )


def test_provider_rejects_invalid_group_requests() -> None:
    provider = _provider(lambda **_: _feature_result(feature_snapshot=_two_group_snapshot_object()))

    with pytest.raises(FeatureViewProjectionError, match="not emitted"):
        provider.get_group_features("PG_AUTO_UNKNOWN")
    with pytest.raises(FeatureViewProjectionError, match="must differ"):
        provider.get_overlap_features("PG_AUTO_0", "PG_AUTO_0")
    with pytest.raises(FeatureViewProjectionError, match="not available"):
        provider.get_overlap_features("PG_AUTO_1", "PG_AUTO_2")


def test_most_critical_group_returns_none_for_empty_snapshot() -> None:
    from fpl26_agent.features.extraction import EvidenceFeatureSnapshot

    snapshot = EvidenceFeatureSnapshot(
        benchmark_id="empty",
        global_context=global_context(),
        candidate_path_group_snapshot=candidate_path_group_snapshot(
            status="no_failing_seed_paths",
            current_most_critical_group_id=None,
            candidate_path_groups=[],
            cross_group_context={
                "reference_group_id": None,
                "definition": "unit fixture",
                "relationships": [],
            },
            path_group_creation={
                "source": "failing_seed_path_group_creation",
                "status": "no_failing_seed_paths",
                "requested_group_count": 5,
                "generated_group_count": 0,
                "max_group_width": 512,
                "seed_pool_size": 500,
                "seed_pool_nworst": 500,
                "failing_seed_count": 0,
            },
        ),
    )
    provider = _provider(lambda **_: _feature_result(feature_snapshot=snapshot))

    assert provider.get_most_critical_group_features() is None


def test_runtime_scope_is_explicit_ordered_and_contains_selected_tcl_only() -> None:
    snapshot = _two_group_snapshot_object()
    provider = _provider(
        lambda **_: _feature_result(
            feature_snapshot=snapshot,
            generated_tcl=_generated_tcl_export("PG_AUTO_0", "PG_AUTO_1"),
            tcl_resolution=_tcl_resolution_export("PG_AUTO_0", "PG_AUTO_1"),
        )
    )

    view = provider.get_runtime_scope(["PG_AUTO_1", "PG_AUTO_0"])

    assert view["schema_version"] == "runtime_scope_view_v1"
    assert view["requested_group_ids"] == ["PG_AUTO_1", "PG_AUTO_0"]
    assert [group["candidate_group_id"] for group in view["groups"]] == [
        "PG_AUTO_1",
        "PG_AUTO_0",
    ]
    assert all("generated_tcl_text" in group for group in view["groups"])
    assert "group_path -name {PG_AUTO_1}" in view["groups"][0]["generated_tcl_text"]
    assert "PG_AUTO_2" not in str(view)

    empty = provider.get_runtime_scope([])
    assert empty["requested_group_ids"] == []
    assert empty["groups"] == []

    with pytest.raises(FeatureViewProjectionError, match="unknown group IDs"):
        provider.get_runtime_scope(["PG_AUTO_UNKNOWN"])
    with pytest.raises(FeatureViewProjectionError, match="duplicate"):
        provider.get_runtime_scope(["PG_AUTO_0", "PG_AUTO_0"])


def test_planning_context_assembles_only_requested_compact_views() -> None:
    from fpl26_agent.features.views.planning_view import FeatureViewRequest

    provider = _provider(lambda **_: _feature_result(feature_snapshot=_two_group_snapshot_object()))

    response = provider.get_planning_context(
        FeatureViewRequest(
            include_global=True,
            include_group_index=True,
            include_most_critical_group=True,
            group_ids=("PG_AUTO_0",),
            overlap_pairs=(("PG_AUTO_0", "PG_AUTO_1"),),
            include_overlap_summary=True,
        )
    )
    payload = response.to_dict()

    assert payload["schema_version"] == "planning_context_view_v1"
    assert set(payload) == {
        "schema_version",
        "global_features",
        "group_index",
        "most_critical_group",
        "groups",
        "overlap_pairs",
        "overlap_summary",
    }
    assert not _contains_key(payload, "generated_group_path_tcl")
    assert not _contains_key(payload, "generated_tcl_text")


def test_feature_provider_is_lazy_exported_from_feature_packages() -> None:
    from fpl26_agent.features import FeatureProvider as package_provider
    from fpl26_agent.features.core import FeatureProvider as core_provider
    from fpl26_agent.features.core.provider import FeatureProvider

    assert package_provider is FeatureProvider
    assert core_provider is FeatureProvider


def _provider(extraction_fn: Any):
    from fpl26_agent.features.core.provider import FeatureProvider

    return FeatureProvider(
        benchmark_id="bench",
        iteration=3,
        target_clock="clk_fpl26contest",
        checkpoint_identity={"checkpoint_id": "fixture"},
        vivado_session=object(),
        rw_worker=object(),
        config=None,
        previous_attempts=({"action": "prior"},),
        extraction_fn=extraction_fn,
    )


def _feature_result(
    *,
    feature_snapshot: Any | None = None,
    generated_tcl: Any | None = None,
    tcl_resolution: Any | None = None,
) -> FeatureEvidenceExtractionResult:
    snapshot = feature_snapshot or evidence_feature_snapshot_object()
    return FeatureEvidenceExtractionResult(
        feature_snapshot=snapshot,
        artifacts={"final_feature_matrix.json": {"status": "fixture"}},
        vivado_critical_path_export={"critical_paths": "fixture"},
        path_group_seed_pool_export={"seed_pool": "fixture"},
        path_group_branch_extraction_report={"branches": "fixture"},
        path_group_anchor_resolution={"anchors": "fixture"},
        path_group_clustering={"path_groups": "fixture"},
        path_group_generated_tcl=generated_tcl or _generated_tcl_export("PG_AUTO_0"),
        path_group_tcl_resolution=tcl_resolution or _tcl_resolution_export("PG_AUTO_0"),
        path_group_seed_clustering_checkpoint={},
        path_group_predicate_mapping_payload={},
        rapidwright_mapping_report={},
        rapidwright_enrichment_report={},
        vivado_blocker_report={},
        cross_group_context_diagnostics={},
        derived_evidence_flags_diagnostics={},
        operation_log=(),
    )


def _two_group_snapshot_object():
    from fpl26_agent.features.extraction import EvidenceFeatureSnapshot

    first = candidate_group()
    second = candidate_group(
        candidate_group_id="PG_AUTO_1",
        generated_vivado_path_group_name="PG_AUTO_1",
        group_name="PG_AUTO_1",
        current_rank=2,
        contains_current_absolute_worst_path=False,
        generated_group_path_tcl="group_path -name {PG_AUTO_1}",
    )
    third = candidate_group(
        candidate_group_id="PG_AUTO_2",
        generated_vivado_path_group_name="PG_AUTO_2",
        group_name="PG_AUTO_2",
        current_rank=3,
        contains_current_absolute_worst_path=False,
        generated_group_path_tcl="group_path -name {PG_AUTO_2}",
    )
    return EvidenceFeatureSnapshot(
        benchmark_id="fixture",
        global_context=global_context(),
        candidate_path_group_snapshot=candidate_path_group_snapshot(
            current_most_critical_group_id="PG_AUTO_0",
            candidate_path_groups=[first, second, third],
            cross_group_context={
                "reference_group_id": "PG_AUTO_0",
                "definition": "unit fixture",
                "relationships": [
                    {
                        "other_candidate_group_id": "PG_AUTO_1",
                        "relationship_reasons": ["shared_net"],
                        "shared_seed_path_ids": ["seed_path_0001"],
                        "shared_seed_startpoints": ["top/src_reg/C"],
                        "shared_seed_endpoints": ["top/dst_reg/D"],
                        "shared_emit_through_objects": ["net:top/net0"],
                        "shared_match_anchor_resources": ["INT_X0Y0/PIP_A"],
                        "shared_nets": ["top/raw_net0"],
                        "timing_comparison": {
                            "reference_worst_slack_ns": -0.1,
                            "other_worst_slack_ns": -0.09,
                            "other_tns_ns": -0.09,
                        },
                        "route_overlap": {
                            "shared_route_pip_count": 4,
                            "shared_route_tile_count": 3,
                            "reference_fraction_route_pips_shared": 0.25,
                            "other_fraction_route_pips_shared": 0.5,
                        },
                        "shared_physical_regions": {
                            "vivado_congestion_area_ids": ["area_0"],
                            "rapidwright_pressure_region_ids": ["rw_pressure_0"],
                        },
                    }
                ],
            },
        ),
    )


def _generated_tcl_export(*group_names: str) -> dict[str, Any]:
    return {
        "schema_version": "path_group_generated_tcl_v1",
        "status": "ok",
        "groups": [
            {
                "group_name": group_name,
                "group_kind": "critical_path_branch_cluster",
                "generated_tcl_text": f"group_path -name {{{group_name}}}",
                "from_set": [f"{group_name}/from"],
                "to_set": [f"{group_name}/to"],
                "emit_through": {"object_kind": "net", "object_name": "top/net0"},
                "no_through_fallback": False,
            }
            for group_name in group_names
        ],
    }


def _tcl_resolution_export(*group_names: str) -> dict[str, Any]:
    return {
        "schema_version": "path_group_tcl_resolution_v1",
        "status": "ok",
        "groups": [
            {
                "group_name": group_name,
                "group_kind": "critical_path_branch_cluster",
                "status": "ok",
                "no_through_fallback": False,
                "from_count": 1,
                "to_count": 1,
                "through_count": 1,
                "through_kind": "net",
                "through_name": "top/net0",
                "group_width": 1,
                "max_group_width": 512,
                "duplicate_predicate": False,
            }
            for group_name in group_names
        ],
    }


def _contains_key(value: Any, key: str) -> bool:
    if isinstance(value, dict):
        return key in value or any(_contains_key(child, key) for child in value.values())
    if isinstance(value, list):
        return any(_contains_key(child, key) for child in value)
    return False

