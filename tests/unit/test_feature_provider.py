from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import re
from types import SimpleNamespace
from typing import Any

import pytest

from fpl26_agent.diagnostics.policy import RunDiagnosticsPolicy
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
    assert provider.get_global_features()["clocking"]["target_clock"] == "clk_fpl26contest"
    assert provider.get_global_features()["design_size"]["cell_count"] == 120
    assert provider.get_seed_pool() == {"seed_pool": "fixture"}
    assert provider.get_path_groups() == {"path_groups": "fixture"}
    bundle = provider.get_full_production_bundle()
    assert bundle is not result
    assert bundle.feature_snapshot.candidate_path_group_snapshot["candidate_path_groups"][0][
        "timing"
    ]["hold_slack_min_ns"] == 0.08
    assert bundle.artifacts["final_feature_matrix.json"][
        "candidate_path_group_snapshot"
    ]["candidate_path_groups"][0]["group_timing"]["hold_slack_min_ns"] == 0.08
    assert len(calls) == 1
    assert calls[0]["benchmark_id"] == "bench"
    assert calls[0]["previous_attempts"] == ()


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

    assert provider.get_global_features() == build_global_feature_view(
        snapshot,
        design_size=_design_size_report(),
    )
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


def test_provider_route_pressure_features_are_group_local_with_default_expansion() -> None:
    provider = _provider(lambda **_: _feature_result())

    payload = provider.get_route_pressure_features(group_id="PG_AUTO_0")

    assert set(payload) == {
        "candidate_group_id",
        "route_utilization_bbox_tiles",
        "routing_pip_utilization",
        "sliding_window_pip_utilization",
    }
    assert payload["candidate_group_id"] == "PG_AUTO_0"
    calls = provider.rw_worker.route_pressure_calls
    assert len(calls) == 1
    assert calls[0]["rw_route_pressure_window_width_tiles"] == 5
    assert calls[0]["rw_route_pressure_window_height_tiles"] == 5
    assert calls[0]["scope"] == {
        "mode": "path_group_region",
        "group_id": "PG_AUTO_0",
        "bbox_tiles": {"xmin": 8, "xmax": 16, "ymin": 18, "ymax": 27},
        "expansion_tiles": 3,
    }

    with pytest.raises(ValueError, match="group_id"):
        provider.get_route_pressure_features(group_id=None)  # type: ignore[arg-type]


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
                "source": "setup_seed_path_group_creation",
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
            generated_tcl=_generated_command_export("PG_AUTO_0", "PG_AUTO_1"),
            emit_through_resolution=_emit_through_resolution_export(
                "PG_AUTO_0",
                "PG_AUTO_1",
            ),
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
    assert not _contains_key(payload, "generated_tcl_text")


def test_feature_provider_is_lazy_exported_from_feature_packages() -> None:
    from fpl26_agent.features import FeatureProvider as package_provider
    from fpl26_agent.features.core import FeatureProvider as core_provider
    from fpl26_agent.features.core.provider import FeatureProvider

    assert package_provider is FeatureProvider
    assert core_provider is FeatureProvider


def test_provider_no_cache_behavior_remains_phase9_compatible() -> None:
    calls = 0
    result = _feature_result()

    def extraction_fn(**_: Any) -> FeatureEvidenceExtractionResult:
        nonlocal calls
        calls += 1
        return result

    provider = _provider(extraction_fn, previous_attempts=())

    assert provider.get_global_features()["implementation_state"] == "fully_placed_and_routed"
    assert provider.get_group_index()["candidate_path_groups"][0]["candidate_group_id"] == "PG_AUTO_0"
    assert provider.get_cache_accesses() == ()
    assert calls == 1


def test_provider_cache_reuses_full_result_across_equivalent_providers() -> None:
    from fpl26_agent.features.core.cache import FeatureStageCache

    cache = FeatureStageCache()
    result = _feature_result()
    calls = 0

    def extraction_fn(**_: Any) -> FeatureEvidenceExtractionResult:
        nonlocal calls
        calls += 1
        return result

    first = _provider(
        extraction_fn,
        cache=cache,
        design_state=_design_state(),
        previous_attempts=(),
    )
    second = _provider(
        lambda **_: pytest.fail("cache hit should avoid recompute"),
        cache=cache,
        design_state=_design_state(),
        previous_attempts=(),
    )

    assert first.get_full_production_result() is result
    assert second.get_full_production_result() is result
    assert calls == 1
    assert [access.hit for access in first.get_cache_accesses()] == [False]
    assert [access.hit for access in second.get_cache_accesses()] == [True]


def test_provider_cache_reuses_view_outputs_and_misses_for_request_changes() -> None:
    from fpl26_agent.features.core.cache import FeatureStageCache

    cache = FeatureStageCache()
    result = _feature_result(feature_snapshot=_two_group_snapshot_object())
    provider = _provider(
        lambda **_: result,
        cache=cache,
        design_state=_design_state(),
        previous_attempts=(),
    )

    first_group = provider.get_group_features("PG_AUTO_0")
    second_group = provider.get_group_features("PG_AUTO_0")
    other_group = provider.get_group_features("PG_AUTO_1")
    first_scope = provider.get_runtime_scope(["PG_AUTO_0"])
    second_scope = provider.get_runtime_scope(["PG_AUTO_0"])
    reordered_scope = provider.get_runtime_scope(["PG_AUTO_1", "PG_AUTO_0"])

    assert first_group is second_group
    assert other_group is not first_group
    assert first_scope is second_scope
    assert reordered_scope is not first_scope
    assert [
        (access.key.stage, access.hit) for access in provider.get_cache_accesses()
    ] == [
        ("full_production_result", False),
        ("group_hold_risk", False),
        ("group_features", False),
        ("group_hold_risk", True),
        ("group_features", True),
        ("group_hold_risk", False),
        ("group_features", False),
        ("runtime_scope", False),
        ("runtime_scope", True),
        ("runtime_scope", False),
    ]


def test_group_hold_risk_cache_survives_rejected_attempt_overlay() -> None:
    from fpl26_agent.features.core.cache import FeatureStageCache

    cache = FeatureStageCache()
    vivado = FakeHoldRiskVivado()
    result = _feature_result(feature_snapshot=_two_group_snapshot_object())
    clean = _provider(
        lambda **_: result,
        cache=cache,
        design_state=_design_state(),
        previous_attempts=(),
        vivado_session=vivado,
    )
    overlay = _provider(
        lambda **_: result,
        cache=cache,
        design_state=_design_state(),
        previous_attempts=(_previous_attempt(),),
        vivado_session=vivado,
    )

    assert clean.get_group_features("PG_AUTO_0")["group_timing"]["hold_slack_min_ns"] == 0.08
    assert overlay.get_group_features("PG_AUTO_0")["group_timing"]["hold_slack_min_ns"] == 0.08

    assert len(vivado.calls) == 1
    assert any(
        access.key.stage == "group_hold_risk" and access.hit
        for access in overlay.get_cache_accesses()
    )


def test_group_hold_risk_cache_misses_after_design_state_change() -> None:
    from fpl26_agent.features.core.cache import FeatureStageCache

    cache = FeatureStageCache()
    vivado = FakeHoldRiskVivado()
    result = _feature_result(feature_snapshot=_two_group_snapshot_object())

    _provider(
        lambda **_: result,
        cache=cache,
        design_state=_design_state(generation_id=1),
        vivado_session=vivado,
    ).get_group_features("PG_AUTO_0")
    _provider(
        lambda **_: result,
        cache=cache,
        design_state=_design_state(generation_id=2),
        vivado_session=vivado,
    ).get_group_features("PG_AUTO_0")

    assert len(vivado.calls) == 2


def test_most_critical_group_features_include_hold_slack() -> None:
    provider = _provider(lambda **_: _feature_result())

    view = provider.get_most_critical_group_features()

    assert view is not None
    assert view["worst_path"]["hold_slack_min_ns"] == 0.08
    assert view["group_timing"]["hold_slack_min_ns"] == 0.08


def test_full_production_bundle_resolves_hold_for_every_matrix_group() -> None:
    from fpl26_agent.features.core.cache import FeatureStageCache

    cache = FeatureStageCache()
    vivado = FakeHoldRiskVivado()
    snapshot = _two_group_snapshot_object()
    result = _feature_result(
        feature_snapshot=snapshot,
        generated_tcl=_generated_command_export("PG_AUTO_0", "PG_AUTO_1", "PG_AUTO_2"),
    )
    provider = _provider(
        lambda **_: result,
        cache=cache,
        design_state=_design_state(),
        vivado_session=vivado,
    )

    provider.get_group_features("PG_AUTO_0")
    bundle = provider.get_full_production_bundle()

    matrix_groups = bundle.artifacts["final_feature_matrix.json"][
        "candidate_path_group_snapshot"
    ]["candidate_path_groups"]
    assert [
        group["group_timing"]["hold_slack_min_ns"] for group in matrix_groups
    ] == [0.08, 0.08, 0.08]
    assert [
        group["timing"]["hold_slack_min_ns"]
        for group in bundle.artifacts["candidate_path_group_snapshot.json"][
            "candidate_path_groups"
        ]
    ] == [0.08, 0.08, 0.08]
    assert [call["group_id"] for call in vivado.calls] == [
        "PG_AUTO_0",
        "PG_AUTO_1",
        "PG_AUTO_2",
    ]
    assert any(
        access.key.stage == "group_hold_risk" and access.hit
        for access in provider.get_cache_accesses()
    )


def test_provider_cache_misses_when_config_or_design_state_changes() -> None:
    from fpl26_agent.features.core.cache import FeatureStageCache

    cache = FeatureStageCache()
    calls = 0

    def extraction_fn(**_: Any) -> FeatureEvidenceExtractionResult:
        nonlocal calls
        calls += 1
        return _feature_result()

    _provider(
        extraction_fn,
        cache=cache,
        design_state=_design_state(generation_id=1),
        config={"critical_path_count": 10},
        previous_attempts=(),
    ).get_full_production_result()
    _provider(
        extraction_fn,
        cache=cache,
        design_state=_design_state(generation_id=2),
        config={"critical_path_count": 10},
        previous_attempts=(),
    ).get_full_production_result()
    _provider(
        extraction_fn,
        cache=cache,
        design_state=_design_state(generation_id=1),
        config={"critical_path_count": 11},
        previous_attempts=(),
    ).get_full_production_result()

    assert calls == 3


def test_provider_cache_uses_lifecycle_design_state_and_fails_closed() -> None:
    from fpl26_agent.features.core.cache import FeatureStageCache
    from fpl26_agent.features.core.provider import FeatureProviderCacheError

    cache = FeatureStageCache()
    lifecycle = FakeLifecycle(generation_id=5, checkpoint=_checkpoint_identity())
    provider = _provider(
        lambda **_: _feature_result(),
        cache=cache,
        lifecycle=lifecycle,
        previous_attempts=(),
    )

    provider.get_full_production_result()

    assert lifecycle.feature_identity_requested is True
    assert provider.get_cache_accesses()[0].key.design_state.generation_id == 5

    unsafe = _provider(
        lambda **_: _feature_result(),
        cache=FeatureStageCache(),
        lifecycle=FakeLifecycle(
            generation_id=5,
            checkpoint=_checkpoint_identity(),
            error=RuntimeError("RapidWright is stale"),
        ),
        previous_attempts=(),
    )
    with pytest.raises(RuntimeError, match="RapidWright is stale"):
        unsafe.get_full_production_result()

    no_state = _provider(
        lambda **_: _feature_result(),
        cache=FeatureStageCache(),
        previous_attempts=(),
    )
    with pytest.raises(FeatureProviderCacheError, match="design_state"):
        no_state.get_full_production_result()


def test_previous_attempt_history_reuses_design_cache_without_poisoning_it() -> None:
    from fpl26_agent.features.core.cache import FeatureStageCache

    cache = FeatureStageCache()
    cached_result = _feature_result()
    calls = 0

    def extraction_fn(**_: Any) -> FeatureEvidenceExtractionResult:
        nonlocal calls
        calls += 1
        return cached_result

    _provider(
        extraction_fn,
        cache=cache,
        design_state=_design_state(),
        previous_attempts=(),
    ).get_full_production_result()
    overlay_provider = _provider(
        extraction_fn,
        cache=cache,
        design_state=_design_state(),
        previous_attempts=(_previous_attempt(),),
    )
    second_cached = _provider(
        lambda **_: pytest.fail("design cache should still contain the clean result"),
        cache=cache,
        design_state=_design_state(),
        previous_attempts=(),
    )

    overlay = overlay_provider.get_full_production_result()
    assert overlay is cached_result
    assert overlay.feature_snapshot.global_context["previous_attempts"] == []
    assert cached_result.feature_snapshot.global_context["previous_attempts"] == []
    assert [access.hit for access in overlay_provider.get_cache_accesses()] == [True]
    assert second_cached.get_full_production_result() is cached_result
    assert calls == 1


def test_previous_attempt_overlay_is_not_part_of_feature_stage_keys() -> None:
    from fpl26_agent.features.core.cache import FeatureStageCache

    cache = FeatureStageCache()
    first = _provider(
        lambda **_: _feature_result(),
        cache=cache,
        design_state=_design_state(),
        previous_attempts=(),
    )
    first.get_full_production_result()
    clean_key = first.get_cache_accesses()[0].key

    overlay = _provider(
        lambda **_: pytest.fail("previous attempts must not recompute design facts"),
        cache=cache,
        design_state=_design_state(),
        previous_attempts=(_previous_attempt(),),
    )
    overlay.get_full_production_result()
    overlay_key = overlay.get_cache_accesses()[0].key

    assert overlay_key == clean_key
    assert _previous_attempt()["action"] not in overlay_key.config_fingerprint
    assert all(
        _previous_attempt()["action"] not in fingerprint
        for fingerprint in overlay_key.dependency_fingerprints
    )


def test_diagnostics_policy_is_carried_without_changing_cache_keys() -> None:
    from fpl26_agent.features.core.cache import FeatureStageCache

    cache = FeatureStageCache()
    result = _feature_result()
    production = _provider(
        lambda **_: result,
        cache=cache,
        design_state=_design_state(),
        diagnostics_policy=RunDiagnosticsPolicy.production(),
    )
    debug = _provider(
        lambda **_: pytest.fail("diagnostics policy must not force recomputation"),
        cache=cache,
        design_state=_design_state(),
        diagnostics_policy=RunDiagnosticsPolicy.debug(),
    )

    assert production.diagnostics_policy.profile == "production"
    assert debug.diagnostics_policy.profile == "debug"
    assert production.get_full_production_result() is result
    assert debug.get_full_production_result() is result
    assert production.get_cache_accesses()[0].key == debug.get_cache_accesses()[0].key


def test_record_attempt_overlay_and_refresh_design_state() -> None:
    from fpl26_agent.features.core.cache import FeatureStageCache
    from fpl26_agent.features.views.planning_view import FeatureViewRequest

    cache = FeatureStageCache()
    calls = 0

    def extraction_fn(**_: Any) -> FeatureEvidenceExtractionResult:
        nonlocal calls
        calls += 1
        return _feature_result(feature_snapshot=_two_group_snapshot_object())

    lifecycle = FakeLifecycle(generation_id=1, checkpoint=_checkpoint_identity())
    provider = _provider(
        extraction_fn,
        cache=cache,
        lifecycle=lifecycle,
        previous_attempts=(),
    )

    provider.get_full_production_result()
    provider.record_attempt_overlay(_previous_attempt())
    overlay = provider.get_planning_context(
        FeatureViewRequest(include_global=True)
    ).to_dict()

    assert calls == 1
    assert overlay["previous_attempts"] == [_previous_attempt()]
    assert "previous_attempts" not in overlay["global_features"]
    assert provider.get_cache_accesses()[0].hit is False

    lifecycle.generation_id = 2
    provider.refresh_design_state()
    provider.get_full_production_result()

    assert calls == 2
    assert provider.previous_attempts == ()


def _provider(
    extraction_fn: Any,
    *,
    cache: Any | None = None,
    lifecycle: Any | None = None,
    design_state: Any | None = None,
    config: Any | None = None,
    previous_attempts: tuple[dict[str, Any], ...] | None = None,
    diagnostics_policy: Any | None = None,
    vivado_session: Any | None = None,
):
    from fpl26_agent.features.core.provider import FeatureProvider

    return FeatureProvider(
        benchmark_id="bench",
        iteration=3,
        target_clock="clk_fpl26contest",
        checkpoint_identity=_checkpoint_identity(),
        vivado_session=vivado_session or FakeHoldRiskVivado(),
        rw_worker=FakeDesignSizeRwWorker(),
        config=config,
        previous_attempts=(() if previous_attempts is None else previous_attempts),
        extraction_fn=extraction_fn,
        cache=cache,
        lifecycle=lifecycle,
        design_state=design_state,
        diagnostics_policy=diagnostics_policy,
    )


def _feature_result(
    *,
    feature_snapshot: Any | None = None,
    generated_tcl: Any | None = None,
    emit_through_resolution: Any | None = None,
) -> FeatureEvidenceExtractionResult:
    snapshot = feature_snapshot or evidence_feature_snapshot_object()
    return FeatureEvidenceExtractionResult(
        feature_snapshot=snapshot,
        artifacts={"final_feature_matrix.json": {"status": "fixture"}},
        timing_truth_snapshot={"timing_truth": "fixture"},
        path_group_seed_pool_export={"seed_pool": "fixture"},
        path_group_branch_extraction_report={"branches": "fixture"},
        path_group_overlap_index_diagnostics={"overlap_index": "fixture"},
        path_group_clustering={"path_groups": "fixture"},
        path_group_generated_commands=(
            generated_tcl or _generated_command_export("PG_AUTO_0")
        ),
        path_group_emit_through_resolution=(
            emit_through_resolution
            or _emit_through_resolution_export("PG_AUTO_0")
        ),
        path_group_seed_clustering_checkpoint={},
        path_group_predicate_mapping_payload={},
        rapidwright_mapping_report={},
        rapidwright_enrichment_report={},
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
        group_path_command="group_path -name {PG_AUTO_1}",
    )
    third = candidate_group(
        candidate_group_id="PG_AUTO_2",
        generated_vivado_path_group_name="PG_AUTO_2",
        group_name="PG_AUTO_2",
        current_rank=3,
        contains_current_absolute_worst_path=False,
        group_path_command="group_path -name {PG_AUTO_2}",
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
                        "shared_physical_regions": {},
                    }
                ],
            },
        ),
    )


def _generated_command_export(*group_names: str) -> dict[str, Any]:
    return {
        "schema_version": "path_group_generated_commands_v1",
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
                "group_width": 1,
            }
            for group_name in group_names
        ],
    }


def _emit_through_resolution_export(*group_names: str) -> dict[str, Any]:
    return {
        "schema_version": "path_group_emit_through_resolution_v1",
        "status": "ok",
        "attempts": [
            {
                "group_name": group_name,
                "candidate_index": 0,
                "status": "ok",
                "emit_through": {"object_kind": "net", "object_name": "top/net0"},
                "through_count": 1,
                "resolved_object_name": "top/net0",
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


def _design_state(*, generation_id: int = 1):
    from fpl26_agent.features.core import FeatureDesignState

    return FeatureDesignState(
        generation_id=generation_id,
        checkpoint=_checkpoint_identity(),
        target_clock="clk_fpl26contest",
    )


def _checkpoint_identity():
    from fpl26_agent.types import CheckpointIdentity

    return CheckpointIdentity(
        path=Path("designs/current_best.dcp"),
        byte_count=1234,
        sha256="abc123",
    )


def _design_size_report() -> dict[str, Any]:
    return {
        "schema_version": "rapidwright_design_size_features_v2",
        "checkpoint_identity": _checkpoint_identity().to_dict(),
        "cell_count": 120,
        "net_count": 180,
        "used": {
            "lut": 45,
            "ff": 60,
            "bram": 8,
            "dsp": 12,
            "uram": 0,
        },
        "utilization_fraction": {
            "lut": 0.8459,
            "ff": 0.5639,
            "bram": 0.5714,
            "dsp": 0.5455,
            "uram": None,
        },
    }


def _previous_attempt() -> dict[str, Any]:
    return {
        "schema_version": "previous_attempt_record_v1",
        "iteration": 1,
        "target_candidate_group_ids": ["PG_AUTO_0"],
        "action": "physopt.runtime",
        "accepted": False,
        "global_wns_before_ns": -0.2,
        "global_wns_after_ns": -0.19,
        "global_tns_before_ns": -10.0,
        "global_tns_after_ns": -9.0,
        "per_group_result": [
            {
                "candidate_group_id": "PG_AUTO_0",
                "worst_slack_before_ns": -0.2,
                "worst_slack_after_ns": -0.19,
            }
        ],
    }


class FakeLifecycle:
    def __init__(
        self,
        *,
        generation_id: object,
        checkpoint: Any,
        error: Exception | None = None,
    ) -> None:
        self.generation_id = generation_id
        self.checkpoint = checkpoint
        self.error = error
        self.feature_identity_requested = False

    def feature_checkpoint_identity(self) -> Any:
        self.feature_identity_requested = True
        if self.error is not None:
            raise self.error
        return self.checkpoint


class FakeHoldRiskVivado:
    def __init__(self, *, hold_slack_ns: float = 0.08) -> None:
        self.hold_slack_ns = hold_slack_ns
        self.calls: list[dict[str, Any]] = []

    def run_tcl(self, script: str, *, operation: str = "vivado_tcl") -> Any:
        match = re.search(r"set fpl26_hold_candidate_group_id \{([^}]*)\}", script)
        group_id = match.group(1) if match else "PG_AUTO_0"
        self.calls.append({"script": script, "operation": operation, "group_id": group_id})
        return SimpleNamespace(
            stdout=(
                "FPL26_GROUP_HOLD_RISK schema_version=1 status=ok "
                "query_mode=finalized_generated_group_predicate "
                f"candidate_group_id={group_id} "
                f"hold_slack_min_ns={self.hold_slack_ns:.6f}"
            )
        )


class FakeDesignSizeRwWorker:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.route_pressure_calls: list[dict[str, Any]] = []

    def compute_design_size_features(self, *, checkpoint: Any) -> Any:
        self.calls.append({"checkpoint": checkpoint.to_dict()})
        return SimpleNamespace(result=_design_size_report())

    def compute_route_pressure_features(
        self,
        *,
        checkpoint: Any,
        rw_route_pressure_window_width_tiles: int,
        rw_route_pressure_window_height_tiles: int,
        rw_max_route_pressure_regions: int,
        scope: dict[str, Any],
    ) -> Any:
        self.route_pressure_calls.append(
            {
                "checkpoint": checkpoint.to_dict(),
                "rw_route_pressure_window_width_tiles": rw_route_pressure_window_width_tiles,
                "rw_route_pressure_window_height_tiles": rw_route_pressure_window_height_tiles,
                "rw_max_route_pressure_regions": rw_max_route_pressure_regions,
                "scope": dict(scope),
            }
        )
        return SimpleNamespace(
            result={
                "schema_version": "rapidwright_route_utilization_features_v1",
                "checkpoint_identity": checkpoint.to_dict(),
                "candidate_group_id": scope["group_id"],
                "route_utilization_bbox_tiles": {
                    "xmin": 5,
                    "xmax": 19,
                    "ymin": 15,
                    "ymax": 30,
                },
                "routing_pip_utilization": {
                    "available_pip_count": 176,
                    "used_pip_count": 44,
                    "used_pip_fraction": 0.25,
                    "unique_routed_net_count": 8,
                },
                "sliding_window_pip_utilization": {
                    "window_size_tiles": {"width": 5, "height": 5},
                    "window_count": 9,
                    "used_pip_fraction": {
                        "min": 0.0,
                        "median": 0.125,
                        "p90": 0.25,
                        "max": 0.25,
                    },
                },
            }
        )
