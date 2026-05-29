from __future__ import annotations

import inspect
from pathlib import Path

from fpl26_agent.features import path_group_branch_extraction
from fpl26_agent.features import vivado_path_groups
from fpl26_agent.features import vivado_timing
import fpl26_agent.features.extraction as extraction
from fpl26_agent.features.path_groups import branch_extraction
from fpl26_agent.features.path_groups import generated_tcl
from fpl26_agent.features.path_groups import seed_pool
from fpl26_agent.features.path_groups import service


def test_seed_pool_wrapper_delegates_with_arguments_unchanged(monkeypatch) -> None:
    expected = object()
    calls: list[tuple[object, str, dict[str, object]]] = []

    def fake_export(vivado_session, target_clock, **kwargs):
        calls.append((vivado_session, target_clock, kwargs))
        return expected

    monkeypatch.setattr(vivado_timing, "export_path_group_seed_pool", fake_export)
    session = object()

    result = seed_pool.export_failing_seed_pool(
        session,
        "clk_fpl26contest",
        seed_pool_size=17,
        seed_pool_nworst=5,
        timing_path_max_ordered_pins=101,
        timing_path_max_ordered_cells=102,
        timing_path_max_branch_records=103,
        timing_path_branch_pair_scan_limit=104,
        timing_path_segment_fallback_limit=105,
    )

    assert result is expected
    assert calls == [
        (
            session,
            "clk_fpl26contest",
            {
                "seed_pool_size": 17,
                "seed_pool_nworst": 5,
                "timing_path_max_ordered_pins": 101,
                "timing_path_max_ordered_cells": 102,
                "timing_path_max_branch_records": 103,
                "timing_path_branch_pair_scan_limit": 104,
                "timing_path_segment_fallback_limit": 105,
            },
        )
    ]


def test_branch_extraction_wrapper_delegates_with_arguments_unchanged(
    monkeypatch,
) -> None:
    expected = object()
    calls: list[tuple[object, dict[str, object]]] = []

    def fake_extract(rw_worker, **kwargs):
        calls.append((rw_worker, kwargs))
        return expected

    monkeypatch.setattr(
        path_group_branch_extraction,
        "extract_path_group_seed_branches",
        fake_extract,
    )
    worker = object()
    checkpoint = {"path": "design.dcp"}
    seed_export = {"paths": []}

    result = branch_extraction.extract_path_group_branches(
        worker,
        checkpoint=checkpoint,
        seed_pool_export=seed_export,
        rw_max_net_pips_for_branch_extraction=4096,
        rw_max_branch_walk_pips=512,
    )

    assert result is expected
    assert calls == [
        (
            worker,
            {
                "checkpoint": checkpoint,
                "seed_pool_export": seed_export,
                "rw_max_net_pips_for_branch_extraction": 4096,
                "rw_max_branch_walk_pips": 512,
            },
        )
    ]


def test_generated_tcl_wrappers_delegate_with_arguments_unchanged(
    monkeypatch,
) -> None:
    rendered_single = object()
    rendered_export = object()
    resolution_export = object()
    calls: list[tuple[str, tuple[object, ...]]] = []

    def fake_render_one(group):
        calls.append(("render_one", (group,)))
        return rendered_single

    def fake_render_all(path_group_artifact):
        calls.append(("render_all", (path_group_artifact,)))
        return rendered_export

    def fake_resolve(vivado_session, generated_tcl_export):
        calls.append(("resolve", (vivado_session, generated_tcl_export)))
        return resolution_export

    monkeypatch.setattr(
        vivado_path_groups,
        "render_generated_path_group_tcl",
        fake_render_one,
    )
    monkeypatch.setattr(
        vivado_path_groups,
        "render_generated_path_groups_tcl",
        fake_render_all,
    )
    monkeypatch.setattr(
        vivado_path_groups,
        "cheap_resolve_generated_path_groups",
        fake_resolve,
    )
    group = {"candidate_group_id": "PG_AUTO_0"}
    artifact = {"groups": [group]}
    session = object()

    assert generated_tcl.render_generated_path_group_tcl(group) is rendered_single
    assert generated_tcl.render_generated_path_groups_tcl(artifact) is rendered_export
    assert (
        generated_tcl.cheap_resolve_generated_path_groups(session, rendered_export)
        is resolution_export
    )
    assert calls == [
        ("render_one", (group,)),
        ("render_all", (artifact,)),
        ("resolve", (session, rendered_export)),
    ]


def test_extraction_routes_wrapped_stages_through_path_groups_package() -> None:
    assert extraction.export_failing_seed_pool is seed_pool.export_failing_seed_pool
    assert (
        extraction.extract_path_group_branches
        is branch_extraction.extract_path_group_branches
    )
    assert (
        extraction.render_generated_path_groups_tcl
        is generated_tcl.render_generated_path_groups_tcl
    )
    assert (
        extraction.cheap_resolve_generated_path_groups
        is generated_tcl.cheap_resolve_generated_path_groups
    )

    source = inspect.getsource(extraction.extract_feature_evidence)
    assert "export_failing_seed_pool(" in source
    assert "extract_path_group_branches(" in source
    assert "build_lazy_path_groups_with_anchor_resolution(" in source
    assert "render_generated_path_groups_tcl(" in source
    assert "cheap_resolve_generated_path_groups(" in source
    assert "export_path_group_seed_pool(" not in source
    assert "extract_path_group_seed_branches(" not in source


def test_feature_extraction_benchmark_uses_production_path_group_creation() -> None:
    source = (
        Path(__file__).resolve().parents[2]
        / "tools"
        / "feature_extraction"
        / "feature_extraction_benchmark.py"
    ).read_text(encoding="utf-8")

    assert "extract_feature_evidence(" in source
    assert "resolve_branch_anchor_emit_throughs" not in source
    assert "build_branch_based_path_groups" not in source
    assert "build_path_groups_with_object_fallback" not in source
    assert "resolve_path_group_branch_anchors" not in source
    assert "build_path_group_branch_clusters" not in source


def test_existing_public_stage_imports_still_work() -> None:
    assert vivado_timing.export_path_group_seed_pool is not None
    assert path_group_branch_extraction.extract_path_group_seed_branches is not None
    assert vivado_path_groups.render_generated_path_group_tcl is not None
    assert vivado_path_groups.render_generated_path_groups_tcl is not None
    assert vivado_path_groups.cheap_resolve_generated_path_groups is not None


def test_service_facade_exports_current_stage_wrappers() -> None:
    assert service.export_failing_seed_pool is seed_pool.export_failing_seed_pool
    assert (
        service.extract_path_group_branches
        is branch_extraction.extract_path_group_branches
    )
    assert (
        service.render_generated_path_group_tcl
        is generated_tcl.render_generated_path_group_tcl
    )
    assert (
        service.render_generated_path_groups_tcl
        is generated_tcl.render_generated_path_groups_tcl
    )
    assert (
        service.cheap_resolve_generated_path_groups
        is generated_tcl.cheap_resolve_generated_path_groups
    )
