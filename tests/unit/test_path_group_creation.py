from __future__ import annotations

import math
import re

import pytest

from fpl26_agent.features.contracts import (
    CandidatePathSelector,
    ContractValidationError,
    candidate_group_id_for_selector,
)
from fpl26_agent.features.path_group_creation import (
    ADMISSION_REASON_PLAUSIBLE_SAME_THROUGH_UNKNOWN_BRANCH,
    ADMISSION_REASON_PROVEN_BRANCH_OVERLAP,
    ADMISSION_REASON_SEED_ANCHOR,
    BRANCH_OVERLAP_STATUS_CONTAINS_ANCHOR,
    BRANCH_OVERLAP_STATUS_SAME_THROUGH_UNKNOWN_BRANCH,
    BRANCH_OVERLAP_STATUS_SEED,
    EMIT_THROUGH_KIND_NET,
    GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
    GROUP_KIND_EXACT_SEED_BOUNDARY,
    MAX_GROUP_WIDTH,
    REJECTION_REASON_WIDTH_LIMIT,
    CoveredSeedPath,
    EmitThroughObject,
    MatchAnchor,
    PathGroupCreationError,
    PathGroupPredicate,
    SeedPathRecord,
    SeedPoolMetadata,
    admit_seed_paths_under_width_cap,
    build_clustered_path_group_predicate,
    build_exact_seed_boundary_predicate,
    is_exact_duplicate,
)


def test_exact_seed_boundary_fallback_invariants() -> None:
    seed = _seed("p1", 1, -0.30, "top/src_reg/C", "top/dst_reg/D")
    group = build_exact_seed_boundary_predicate(
        seed,
        seed_pool_metadata=SeedPoolMetadata(
            seed_pool_size=100,
            seed_pool_nworst=100,
            failing_seed_count=1,
        ),
        failing_seed_pool_path_ids=("p1",),
    )

    assert group.group_kind == GROUP_KIND_EXACT_SEED_BOUNDARY
    assert group.no_through_fallback is True
    assert group.covered_seed_count == 1
    assert group.covered_seed_path_ids == ("p1",)
    assert group.from_set == ("top/src_reg/C",)
    assert group.to_set == ("top/dst_reg/D",)
    assert group.group_width == 1
    assert group.max_group_width == MAX_GROUP_WIDTH
    assert group.match_anchor is None
    assert group.emit_through is None
    assert re.fullmatch(r"pg_[0-9a-f]{10}", group.group_id)
    assert group.generated_group_name == group.group_id

    payload = group.to_dict()
    assert payload["seed_pool_metadata"] == {
        "seed_pool_size": 100,
        "seed_pool_nworst": 100,
        "failing_seed_count": 1,
    }
    assert payload["covered_seed_paths"][0]["admission_reason"] == (
        ADMISSION_REASON_SEED_ANCHOR
    )
    assert payload["covered_seed_paths"][0]["branch_overlap_status"] == (
        BRANCH_OVERLAP_STATUS_SEED
    )
    assert payload["covered_seed_paths"][0]["emit_through_present"] is False


def test_clustered_group_invariants_and_derived_sets() -> None:
    seed = _seed("p1", 1, -0.40, " top/b_reg/C ", "top/z_reg/D")
    companion = _seed("p2", 2, -0.25, "top/a_reg/C", "top/y_reg/D")
    covered = (
        CoveredSeedPath.from_seed_path(
            companion,
            admission_reason=ADMISSION_REASON_PROVEN_BRANCH_OVERLAP,
            branch_overlap_status=BRANCH_OVERLAP_STATUS_CONTAINS_ANCHOR,
            emit_through_present=True,
        ),
        CoveredSeedPath.from_seed_path(
            seed,
            admission_reason=ADMISSION_REASON_SEED_ANCHOR,
            branch_overlap_status=BRANCH_OVERLAP_STATUS_SEED,
            emit_through_present=True,
        ),
    )
    group = build_clustered_path_group_predicate(
        seed_path=seed,
        covered_seed_paths=covered,
        match_anchor=_anchor(),
        emit_through=_emit("top/shared_net"),
        failing_seed_pool_path_ids=("p1", "p2"),
        branch_resolution_status_counts={"resolved": 2, "unresolved": 0},
    )

    assert group.group_kind == GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER
    assert group.no_through_fallback is False
    assert group.covered_seed_path_ids == ("p2", "p1")
    assert group.from_set == ("top/a_reg/C", "top/b_reg/C")
    assert group.to_set == ("top/y_reg/D", "top/z_reg/D")
    assert group.group_width == 4
    assert group.match_anchor is not None
    assert group.emit_through is not None
    assert group.emit_through.resolver_kind == "get_nets"
    assert group.to_dict()["branch_resolution_status_counts"] == {
        "resolved": 2,
        "unresolved": 0,
    }


def test_clustered_group_requires_at_least_two_covered_paths() -> None:
    seed = _seed("p1", 1, -0.10, "src/C", "dst/D")

    with pytest.raises(PathGroupCreationError, match="at least two"):
        build_clustered_path_group_predicate(
            seed_path=seed,
            covered_seed_paths=(
                CoveredSeedPath.from_seed_path(
                    seed,
                    admission_reason=ADMISSION_REASON_SEED_ANCHOR,
                    branch_overlap_status=BRANCH_OVERLAP_STATUS_SEED,
                    emit_through_present=True,
                ),
            ),
            match_anchor=_anchor(),
            emit_through=_emit("top/shared_net"),
        )


def test_fallback_rejects_extra_paths_and_through_metadata() -> None:
    seed = _seed("p1", 1, -0.10, "src/C", "dst/D")
    companion = _seed("p2", 2, -0.05, "src2/C", "dst2/D")

    with pytest.raises(PathGroupCreationError, match="exactly one"):
        PathGroupPredicate(
            group_kind=GROUP_KIND_EXACT_SEED_BOUNDARY,
            seed_path=seed,
            covered_seed_paths=(
                CoveredSeedPath.from_seed_path(
                    seed,
                    admission_reason=ADMISSION_REASON_SEED_ANCHOR,
                    branch_overlap_status=BRANCH_OVERLAP_STATUS_SEED,
                    emit_through_present=False,
                ),
                CoveredSeedPath.from_seed_path(
                    companion,
                    admission_reason=ADMISSION_REASON_PROVEN_BRANCH_OVERLAP,
                    branch_overlap_status=BRANCH_OVERLAP_STATUS_CONTAINS_ANCHOR,
                    emit_through_present=True,
                ),
            ),
            no_through_fallback=True,
        )

    with pytest.raises(PathGroupCreationError, match="must not have emit_through"):
        PathGroupPredicate(
            group_kind=GROUP_KIND_EXACT_SEED_BOUNDARY,
            seed_path=seed,
            covered_seed_paths=(
                CoveredSeedPath.from_seed_path(
                    seed,
                    admission_reason=ADMISSION_REASON_SEED_ANCHOR,
                    branch_overlap_status=BRANCH_OVERLAP_STATUS_SEED,
                    emit_through_present=False,
                ),
            ),
            emit_through=_emit("top/shared_net"),
            no_through_fallback=True,
        )


def test_covered_paths_must_come_from_failing_seed_pool() -> None:
    seed = _seed("p1", 1, -0.10, "src/C", "dst/D")
    companion = _seed("p2", 2, -0.05, "src2/C", "dst2/D")

    with pytest.raises(PathGroupCreationError, match="not in the failing seed pool"):
        build_clustered_path_group_predicate(
            seed_path=seed,
            covered_seed_paths=_covered(seed, companion),
            match_anchor=_anchor(),
            emit_through=_emit("top/shared_net"),
            failing_seed_pool_path_ids=("p1",),
        )


def test_non_seed_path_cannot_replace_seed_covered_member() -> None:
    seed = _seed("p1", 1, -0.10, "src/C", "dst/D")
    impostor = _seed("p1", 1, -0.10, "other_src/C", "dst/D")

    with pytest.raises(PathGroupCreationError, match="startpoint"):
        build_clustered_path_group_predicate(
            seed_path=seed,
            covered_seed_paths=(
                CoveredSeedPath.from_seed_path(
                    impostor,
                    admission_reason=ADMISSION_REASON_SEED_ANCHOR,
                    branch_overlap_status=BRANCH_OVERLAP_STATUS_SEED,
                    emit_through_present=True,
                ),
                CoveredSeedPath.from_seed_path(
                    _seed("p2", 2, -0.05, "src2/C", "dst2/D"),
                    admission_reason=ADMISSION_REASON_PROVEN_BRANCH_OVERLAP,
                    branch_overlap_status=BRANCH_OVERLAP_STATUS_CONTAINS_ANCHOR,
                    emit_through_present=True,
                ),
            ),
            match_anchor=_anchor(),
            emit_through=_emit("top/shared_net"),
            failing_seed_pool_path_ids=("p1", "p2"),
        )


def test_group_width_enforces_max_group_width() -> None:
    seed = _seed("p1", 1, -0.10, "src/C", "dst/D")
    companion = _seed("p2", 2, -0.05, "src2/C", "dst2/D")

    with pytest.raises(PathGroupCreationError, match="group_width"):
        build_clustered_path_group_predicate(
            seed_path=seed,
            covered_seed_paths=_covered(seed, companion),
            match_anchor=_anchor(),
            emit_through=_emit("top/shared_net"),
            max_group_width=1,
        )


def test_admission_order_skips_width_failures_and_keeps_later_fitting_paths() -> None:
    seed = _seed("p1", 1, -0.50, "A/C", "Z/D")
    proven_late_fit = _seed("p4", 4, -0.20, "A/C", "Y/D")
    plausible_late_fit = _seed("p6", 6, -0.10, "B/C", "Y/D")

    result = admit_seed_paths_under_width_cap(
        seed_path=seed,
        proven_same_branch_paths=(
            _seed("p3", 3, -0.30, "C/C", "Y/D"),
            _seed("p2", 2, -0.40, "B/C", "Z/D"),
            proven_late_fit,
        ),
        plausible_same_through_unknown_branch_paths=(
            _seed("p5", 5, -0.15, "D/C", "Z/D"),
            plausible_late_fit,
        ),
        max_group_width=4,
    )

    assert [path.path_id for path in result.admitted_paths] == [
        "p1",
        "p2",
        "p4",
        "p6",
    ]
    assert [
        path.admission_reason for path in result.admitted_paths
    ] == [
        ADMISSION_REASON_SEED_ANCHOR,
        ADMISSION_REASON_PROVEN_BRANCH_OVERLAP,
        ADMISSION_REASON_PROVEN_BRANCH_OVERLAP,
        ADMISSION_REASON_PLAUSIBLE_SAME_THROUGH_UNKNOWN_BRANCH,
    ]
    assert result.from_set == ("A/C", "B/C")
    assert result.to_set == ("Y/D", "Z/D")
    assert result.group_width == 4
    assert [(path.path_id, path.rejection_reason) for path in result.rejected_paths] == [
        ("p3", REJECTION_REASON_WIDTH_LIMIT),
        ("p5", REJECTION_REASON_WIDTH_LIMIT),
    ]
    assert result.has_companion_path is True
    assert result.should_emit_exact_seed_boundary_fallback is False


def test_admission_seed_always_retained_and_singleton_fallback_is_obvious() -> None:
    seed = _seed("p1", 1, -0.50, "A/C", "Z/D")

    result = admit_seed_paths_under_width_cap(
        seed_path=seed,
        proven_same_branch_paths=(_seed("p2", 2, -0.40, "B/C", "Y/D"),),
        max_group_width=1,
    )

    assert [path.path_id for path in result.admitted_paths] == ["p1"]
    assert result.group_width == 1
    assert result.rejected_paths[0].path_id == "p2"
    assert result.should_emit_exact_seed_boundary_fallback is True


def test_duplicate_identity_and_generated_id_are_stable_for_equivalent_sets() -> None:
    seed = _seed("p1", 1, -0.40, "B/C", "Z/D")
    companion = _seed("p2", 2, -0.30, "A/C", "Y/D")
    base = build_clustered_path_group_predicate(
        seed_path=seed,
        covered_seed_paths=_covered(seed, companion),
        match_anchor=_anchor(resource_names=("pip_b", "pip_a")),
        emit_through=_emit("top/shared_net"),
        generated_tcl_text="group_path placeholder",
        debug_notes=("debug A",),
    )
    equivalent = build_clustered_path_group_predicate(
        seed_path=seed,
        covered_seed_paths=tuple(reversed(_covered(seed, companion))),
        match_anchor=_anchor(resource_names=("pip_a", "pip_b")),
        emit_through=_emit("top/shared_net"),
        generated_tcl_text="different generated Tcl placeholder",
        branch_resolution_status_counts={"resolved": 20},
        debug_notes=("debug B",),
    )

    assert base.duplicate_key() == equivalent.duplicate_key()
    assert is_exact_duplicate(base, equivalent)
    assert base.group_id == equivalent.group_id
    assert base.generated_group_name == equivalent.generated_group_name
    assert re.fullmatch(r"pg_[0-9a-f]{10}", base.group_id)


def test_duplicate_identity_changes_when_defining_fields_change() -> None:
    seed = _seed("p1", 1, -0.40, "B/C", "Z/D")
    companion = _seed("p2", 2, -0.30, "A/C", "Y/D")
    base = build_clustered_path_group_predicate(
        seed_path=seed,
        covered_seed_paths=_covered(seed, companion),
        match_anchor=_anchor(),
        emit_through=_emit("top/shared_net"),
    )

    variants = [
        build_clustered_path_group_predicate(
            seed_path=_seed("p1", 1, -0.40, "B/C", "ZZ/D"),
            covered_seed_paths=_covered(
                _seed("p1", 1, -0.40, "B/C", "ZZ/D"),
                companion,
            ),
            match_anchor=_anchor(),
            emit_through=_emit("top/shared_net"),
        ),
        build_clustered_path_group_predicate(
            seed_path=seed,
            covered_seed_paths=_covered(
                seed,
                _seed("p3", 2, -0.30, "A/C", "Y/D"),
            ),
            match_anchor=_anchor(),
            emit_through=_emit("top/shared_net"),
        ),
        build_clustered_path_group_predicate(
            seed_path=seed,
            covered_seed_paths=_covered(
                seed,
                _seed("p2", 2, -0.30, "AA/C", "Y/D"),
            ),
            match_anchor=_anchor(),
            emit_through=_emit("top/shared_net"),
        ),
        build_clustered_path_group_predicate(
            seed_path=seed,
            covered_seed_paths=_covered(
                seed,
                _seed("p2", 2, -0.30, "A/C", "YY/D"),
            ),
            match_anchor=_anchor(),
            emit_through=_emit("top/shared_net"),
        ),
        build_clustered_path_group_predicate(
            seed_path=seed,
            covered_seed_paths=_covered(seed, companion),
            match_anchor=_anchor(),
            emit_through=_emit("top/other_net"),
        ),
        build_exact_seed_boundary_predicate(seed),
    ]

    for variant in variants:
        assert not is_exact_duplicate(base, variant)
        assert base.group_id != variant.group_id


def test_all_json_numeric_values_must_be_finite() -> None:
    with pytest.raises(PathGroupCreationError, match="finite"):
        SeedPathRecord(
            path_id="p1",
            rank=1,
            slack=math.nan,
            startpoint="src/C",
            endpoint="dst/D",
        )


def test_existing_exact_selector_contract_is_unchanged() -> None:
    selector = CandidatePathSelector(
        target_clock="clk_fpl26contest",
        group_kind="exact_startpoint_to_endpoint",
        timing_startpoint_pin="top/src_reg/C",
        first_data_source_pin="top/src_reg/Q",
        through_data_pins=(),
        timing_endpoint_pins=("top/dst_reg/D",),
        selector_policy="setup_same_clock_exact_pins",
    )

    assert re.fullmatch(r"pg_[0-9a-f]{10}", candidate_group_id_for_selector(selector))
    assert "first_data_source_pin" not in selector.to_canonical_dict()
    with pytest.raises(ContractValidationError):
        CandidatePathSelector(
            target_clock="clk_fpl26contest",
            group_kind="exact_startpoint_to_endpoint",
            timing_startpoint_pin="top/src_reg/C",
            first_data_source_pin="top/src_reg/Q",
            through_data_pins=("top/lut/I0",),
            timing_endpoint_pins=("top/dst_reg/D",),
            selector_policy="setup_same_clock_exact_pins",
        )


def _seed(
    path_id: str,
    rank: int,
    slack: float,
    startpoint: str,
    endpoint: str,
) -> SeedPathRecord:
    return SeedPathRecord(
        path_id=path_id,
        rank=rank,
        slack=slack,
        startpoint=startpoint,
        endpoint=endpoint,
    )


def _covered(
    seed: SeedPathRecord,
    companion: SeedPathRecord,
) -> tuple[CoveredSeedPath, CoveredSeedPath]:
    return (
        CoveredSeedPath.from_seed_path(
            seed,
            admission_reason=ADMISSION_REASON_SEED_ANCHOR,
            branch_overlap_status=BRANCH_OVERLAP_STATUS_SEED,
            emit_through_present=True,
        ),
        CoveredSeedPath.from_seed_path(
            companion,
            admission_reason=ADMISSION_REASON_PROVEN_BRANCH_OVERLAP,
            branch_overlap_status=BRANCH_OVERLAP_STATUS_CONTAINS_ANCHOR,
            emit_through_present=True,
        ),
    )


def _anchor(resource_names: tuple[str, ...] = ("pip_a",)) -> MatchAnchor:
    return MatchAnchor(
        anchor_kind="pip",
        resource_names=resource_names,
        net_name="top/shared_net",
        source_pin="top/src/Q",
        sink_pin="top/dst/D",
        segment_index=0,
        path_position_index=1,
    )


def _emit(name: str) -> EmitThroughObject:
    return EmitThroughObject(
        object_kind=EMIT_THROUGH_KIND_NET,
        object_name=name,
    )
