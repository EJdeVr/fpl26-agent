"""Failing seed-pool stage wrapper."""

from __future__ import annotations

from typing import Any

from fpl26_agent.features import vivado_timing as _vivado_timing


PATH_GROUP_SEED_POOL_EXPORT_SCHEMA = (
    _vivado_timing.PATH_GROUP_SEED_POOL_EXPORT_SCHEMA
)
PATH_GROUP_SEED_POOL_MODE = _vivado_timing.PATH_GROUP_SEED_POOL_MODE
PATH_GROUP_SEED_POOL_SIZE_DEFAULT = (
    _vivado_timing.PATH_GROUP_SEED_POOL_SIZE_DEFAULT
)
PATH_GROUP_SEED_POOL_NWORST_DEFAULT = (
    _vivado_timing.PATH_GROUP_SEED_POOL_NWORST_DEFAULT
)
VivadoPathGroupSeedPoolExport = _vivado_timing.VivadoPathGroupSeedPoolExport


def export_failing_seed_pool(
    vivado_session: Any,
    target_clock: str,
    *,
    seed_pool_size: int = PATH_GROUP_SEED_POOL_SIZE_DEFAULT,
    seed_pool_nworst: int = PATH_GROUP_SEED_POOL_NWORST_DEFAULT,
    timing_path_max_ordered_pins: int = (
        _vivado_timing.TIMING_PATH_MAX_ORDERED_PINS_DEFAULT
    ),
    timing_path_max_ordered_cells: int = (
        _vivado_timing.TIMING_PATH_MAX_ORDERED_CELLS_DEFAULT
    ),
    timing_path_max_branch_records: int = (
        _vivado_timing.TIMING_PATH_MAX_BRANCH_RECORDS_DEFAULT
    ),
    timing_path_branch_pair_scan_limit: int = (
        _vivado_timing.TIMING_PATH_BRANCH_PAIR_SCAN_LIMIT_DEFAULT
    ),
    timing_path_segment_fallback_limit: int = (
        _vivado_timing.TIMING_PATH_SEGMENT_FALLBACK_LIMIT_DEFAULT
    ),
) -> VivadoPathGroupSeedPoolExport:
    return _vivado_timing.export_path_group_seed_pool(
        vivado_session,
        target_clock,
        seed_pool_size=seed_pool_size,
        seed_pool_nworst=seed_pool_nworst,
        timing_path_max_ordered_pins=timing_path_max_ordered_pins,
        timing_path_max_ordered_cells=timing_path_max_ordered_cells,
        timing_path_max_branch_records=timing_path_max_branch_records,
        timing_path_branch_pair_scan_limit=timing_path_branch_pair_scan_limit,
        timing_path_segment_fallback_limit=timing_path_segment_fallback_limit,
    )


__all__ = [
    "PATH_GROUP_SEED_POOL_EXPORT_SCHEMA",
    "PATH_GROUP_SEED_POOL_MODE",
    "PATH_GROUP_SEED_POOL_NWORST_DEFAULT",
    "PATH_GROUP_SEED_POOL_SIZE_DEFAULT",
    "VivadoPathGroupSeedPoolExport",
    "export_failing_seed_pool",
]
