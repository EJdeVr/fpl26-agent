"""RapidWright branch extraction stage wrapper."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from fpl26_agent.features import path_group_branch_extraction as _branch_extraction
from fpl26_agent.features.vivado_timing import VivadoPathGroupSeedPoolExport
from fpl26_agent.types import CheckpointIdentity


PATH_GROUP_BRANCH_EXTRACTION_SCHEMA = (
    _branch_extraction.PATH_GROUP_BRANCH_EXTRACTION_SCHEMA
)
PathGroupBranchExtractionReport = (
    _branch_extraction.PathGroupBranchExtractionReport
)


def extract_path_group_branches(
    rw_worker: Any,
    *,
    checkpoint: CheckpointIdentity | Mapping[str, Any],
    seed_pool_export: VivadoPathGroupSeedPoolExport | Mapping[str, Any],
    rw_max_net_pips_for_branch_extraction: int = (
        _branch_extraction.RW_MAX_NET_PIPS_FOR_BRANCH_GEOMETRY_DEFAULT
    ),
    rw_max_branch_walk_pips: int = (
        _branch_extraction.RW_MAX_BRANCH_WALK_PIPS_DEFAULT
    ),
) -> PathGroupBranchExtractionReport:
    return _branch_extraction.extract_path_group_seed_branches(
        rw_worker,
        checkpoint=checkpoint,
        seed_pool_export=seed_pool_export,
        rw_max_net_pips_for_branch_extraction=(
            rw_max_net_pips_for_branch_extraction
        ),
        rw_max_branch_walk_pips=rw_max_branch_walk_pips,
    )


__all__ = [
    "PATH_GROUP_BRANCH_EXTRACTION_SCHEMA",
    "PathGroupBranchExtractionReport",
    "extract_path_group_branches",
]
