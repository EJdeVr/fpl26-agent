from __future__ import annotations

from collections.abc import Sequence

from fpl26_agent.features.path_groups.models import (
    ADMISSION_REASON_PLAUSIBLE_SAME_THROUGH_UNKNOWN_BRANCH,
    ADMISSION_REASON_PROVEN_BRANCH_OVERLAP,
    ADMISSION_REASON_SEED_ANCHOR,
    BRANCH_OVERLAP_STATUS_CONTAINS_ANCHOR,
    BRANCH_OVERLAP_STATUS_SAME_THROUGH_UNKNOWN_BRANCH,
    BRANCH_OVERLAP_STATUS_SEED,
    GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
    GROUP_KIND_EXACT_SEED_BOUNDARY,
    MAX_GROUP_WIDTH,
    AdmissionResult,
    CoveredSeedPath,
    EmitThroughObject,
    MatchAnchor,
    PathGroupPredicate,
    REJECTION_REASON_WIDTH_LIMIT,
    RejectedSeedPath,
    SeedPathRecord,
    SeedPoolMetadata,
)
from fpl26_agent.features.path_groups.validation import (
    PathGroupCreationError,
    _canonical_string_set,
    _positive_int,
)


def admit_seed_paths_under_width_cap(
    *,
    seed_path: SeedPathRecord,
    proven_same_branch_paths: Sequence[SeedPathRecord] = (),
    plausible_same_through_unknown_branch_paths: Sequence[SeedPathRecord] = (),
    max_group_width: int = MAX_GROUP_WIDTH,
) -> AdmissionResult:
    max_group_width = _positive_int(max_group_width, "max_group_width")
    admitted = [
        CoveredSeedPath.from_seed_path(
            seed_path,
            admission_reason=ADMISSION_REASON_SEED_ANCHOR,
            branch_overlap_status=BRANCH_OVERLAP_STATUS_SEED,
            emit_through_present=True,
        )
    ]
    rejected: list[RejectedSeedPath] = []
    seen_path_ids = {seed_path.path_id}

    def try_admit(
        candidate: SeedPathRecord,
        *,
        admission_reason: str,
        branch_overlap_status: str,
    ) -> None:
        if candidate.path_id in seen_path_ids:
            return
        candidate_from_set = _canonical_string_set(
            [*(path.startpoint for path in admitted), candidate.startpoint],
            "from_set",
        )
        candidate_to_set = _canonical_string_set(
            [*(path.endpoint for path in admitted), candidate.endpoint],
            "to_set",
        )
        candidate_width = len(candidate_from_set) * len(candidate_to_set)
        if candidate_width > max_group_width:
            rejected.append(
                RejectedSeedPath.from_seed_path(
                    candidate,
                    rejection_reason=REJECTION_REASON_WIDTH_LIMIT,
                    branch_overlap_status=branch_overlap_status,
                    emit_through_present=True,
                )
            )
            seen_path_ids.add(candidate.path_id)
            return
        admitted.append(
            CoveredSeedPath.from_seed_path(
                candidate,
                admission_reason=admission_reason,
                branch_overlap_status=branch_overlap_status,
                emit_through_present=True,
            )
        )
        seen_path_ids.add(candidate.path_id)

    for candidate in _ranked_seed_paths(proven_same_branch_paths):
        try_admit(
            candidate,
            admission_reason=ADMISSION_REASON_PROVEN_BRANCH_OVERLAP,
            branch_overlap_status=BRANCH_OVERLAP_STATUS_CONTAINS_ANCHOR,
        )
    for candidate in _ranked_seed_paths(plausible_same_through_unknown_branch_paths):
        try_admit(
            candidate,
            admission_reason=ADMISSION_REASON_PLAUSIBLE_SAME_THROUGH_UNKNOWN_BRANCH,
            branch_overlap_status=BRANCH_OVERLAP_STATUS_SAME_THROUGH_UNKNOWN_BRANCH,
        )
    return AdmissionResult(
        admitted_paths=tuple(admitted),
        rejected_paths=tuple(rejected),
        max_group_width=max_group_width,
    )


def build_exact_seed_boundary_predicate(
    seed_path: SeedPathRecord,
    *,
    seed_pool_metadata: SeedPoolMetadata | None = None,
    failing_seed_pool_path_ids: Sequence[str] | None = None,
    max_group_width: int = MAX_GROUP_WIDTH,
    rejection_samples: Sequence[RejectedSeedPath] = (),
    generated_tcl_text: str | None = None,
    branch_resolution_status_counts: dict[str, int] | None = None,
    debug_notes: Sequence[str] = (),
) -> PathGroupPredicate:
    return PathGroupPredicate(
        group_kind=GROUP_KIND_EXACT_SEED_BOUNDARY,
        seed_path=seed_path,
        covered_seed_paths=(
            CoveredSeedPath.from_seed_path(
                seed_path,
                admission_reason=ADMISSION_REASON_SEED_ANCHOR,
                branch_overlap_status=BRANCH_OVERLAP_STATUS_SEED,
                emit_through_present=False,
            ),
        ),
        match_anchor=None,
        emit_through=None,
        no_through_fallback=True,
        max_group_width=max_group_width,
        seed_pool_metadata=seed_pool_metadata,
        failing_seed_pool_path_ids=failing_seed_pool_path_ids,
        rejection_samples=rejection_samples,
        generated_tcl_text=generated_tcl_text,
        branch_resolution_status_counts=branch_resolution_status_counts or {},
        debug_notes=debug_notes,
    )


def build_clustered_path_group_predicate(
    *,
    seed_path: SeedPathRecord,
    covered_seed_paths: Sequence[CoveredSeedPath],
    match_anchor: MatchAnchor,
    emit_through: EmitThroughObject,
    seed_pool_metadata: SeedPoolMetadata | None = None,
    failing_seed_pool_path_ids: Sequence[str] | None = None,
    max_group_width: int = MAX_GROUP_WIDTH,
    rejection_samples: Sequence[RejectedSeedPath] = (),
    generated_tcl_text: str | None = None,
    resolver_status: str | None = None,
    branch_extraction_source: str | None = None,
    branch_resolution_status_counts: dict[str, int] | None = None,
    debug_notes: Sequence[str] = (),
) -> PathGroupPredicate:
    return PathGroupPredicate(
        group_kind=GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
        seed_path=seed_path,
        covered_seed_paths=covered_seed_paths,
        match_anchor=match_anchor,
        emit_through=emit_through,
        no_through_fallback=False,
        max_group_width=max_group_width,
        seed_pool_metadata=seed_pool_metadata,
        failing_seed_pool_path_ids=failing_seed_pool_path_ids,
        rejection_samples=rejection_samples,
        generated_tcl_text=generated_tcl_text,
        resolver_status=resolver_status,
        branch_extraction_source=branch_extraction_source,
        branch_resolution_status_counts=branch_resolution_status_counts or {},
        debug_notes=debug_notes,
    )


def _ranked_seed_paths(paths: Sequence[SeedPathRecord]) -> list[SeedPathRecord]:
    for index, path in enumerate(paths):
        if not isinstance(path, SeedPathRecord):
            raise PathGroupCreationError(
                f"candidate paths[{index}] must be a SeedPathRecord"
            )
    return sorted(paths, key=lambda path: (path.rank, path.path_id))


__all__ = [
    "admit_seed_paths_under_width_cap",
    "build_clustered_path_group_predicate",
    "build_exact_seed_boundary_predicate",
]
