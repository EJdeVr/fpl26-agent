from __future__ import annotations

from collections.abc import Mapping, Sequence
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass, field
import math
from pathlib import Path
import time
import traceback
from typing import Any

from fpl26_agent.config import FeatureExtractionConfig, PolicyThresholds
from fpl26_agent.feature_extraction_limits import (
    feature_extraction_limits_metadata,
    validate_feature_extraction_limit,
)
from fpl26_agent.features import contracts
from fpl26_agent.features.candidate_groups import (
    apply_selector_validation_to_snapshot,
    build_candidate_path_group_snapshot,
)
from fpl26_agent.features.cross_group import (
    CROSS_GROUP_MAX_DIAGNOSTIC_NET_SAMPLES_DEFAULT,
    CROSS_GROUP_MAX_SHARED_NETS_DEFAULT,
    CrossGroupContextConfig,
    build_cross_group_context,
)
from fpl26_agent.features.evidence_flags import (
    EvidenceFlagConfig,
    add_derived_evidence_flags,
)
from fpl26_agent.features.global_context import build_global_context
from fpl26_agent.features.llm_matrix import (
    build_llm_candidate_path_group_snapshot,
    build_llm_global_context,
)
from fpl26_agent.features.rapidwright_mapping import (
    RW_HOT_NET_EVALUATION_LIMIT_DEFAULT,
    RW_CLB_HEADROOM_EXPANSION_TILES_DEFAULT,
    RW_FANOUT_DIAGNOSTIC_EMIT_LIMIT_DEFAULT,
    RW_MAX_BRANCH_WALK_PIPS_DEFAULT,
    RW_MAX_EMITTED_HOT_NETS_PER_GROUP_DEFAULT,
    RW_MAX_EMITTED_ROUTE_BRANCHES_PER_GROUP_DEFAULT,
    RW_MAX_HOT_NET_SINK_PINS_DEFAULT,
    RW_MAX_NET_PIPS_FOR_BRANCH_GEOMETRY_DEFAULT,
    RW_MAX_OVERLAP_REGIONS_PER_GROUP_DEFAULT,
    RW_MAX_ROUTE_PRESSURE_REGIONS_DEFAULT,
    RW_MAPPING_MAX_ORDERED_CELLS_PER_GROUP_DEFAULT,
    RW_MAPPING_MAX_ORDERED_NETS_PER_GROUP_DEFAULT,
    RW_MAPPING_MAX_ORDERED_PINS_PER_GROUP_DEFAULT,
    RW_MAPPING_MAX_REPRESENTATIVE_PATHS_PER_GROUP_DEFAULT,
    RW_MAPPING_MAX_ROUTE_BRANCH_OBSERVATIONS_PER_GROUP_DEFAULT,
    RW_ROUTE_BRANCH_DIAGNOSTIC_EMIT_LIMIT_DEFAULT,
    RW_ROUTE_BRANCH_CANDIDATE_EVALUATION_LIMIT_DEFAULT,
    RW_ROUTE_PRESSURE_WINDOW_HEIGHT_TILES_DEFAULT,
    RW_ROUTE_PRESSURE_WINDOW_WIDTH_TILES_DEFAULT,
    apply_rapidwright_enrichment_to_snapshot,
)
from fpl26_agent.features.vivado_blockers import (
    apply_vivado_blockers_to_snapshot,
    attach_vivado_blockers_to_enrichment,
    collect_candidate_group_blockers,
)
from fpl26_agent.features.vivado_congestion import (
    VIVADO_CONGESTION_MAX_AREAS_DEFAULT,
    collect_vivado_congestion,
)
from fpl26_agent.features.vivado_path_groups import (
    VivadoPathGroupValidationExport,
    apply_path_group_validation_to_snapshot,
    validate_vivado_path_groups,
)
from fpl26_agent.features.vivado_timing import (
    TIMING_PATH_BRANCH_PAIR_SCAN_LIMIT_DEFAULT,
    TIMING_PATH_MAX_BRANCH_RECORDS_DEFAULT,
    TIMING_PATH_MAX_ORDERED_CELLS_DEFAULT,
    TIMING_PATH_MAX_ORDERED_PINS_DEFAULT,
    TIMING_PATH_SEGMENT_FALLBACK_LIMIT_DEFAULT,
    SelectorValidationExport,
    VivadoCriticalPathExport,
    export_vivado_critical_paths,
    validate_candidate_selectors,
)
from fpl26_agent.types import CheckpointIdentity


FEATURE_EVIDENCE_SNAPSHOT_SCHEMA_VERSION = "llm_physopt_feature_snapshot_v2"
FEATURE_EVIDENCE_PRODUCER = "fpl26_agent.features.extraction"
GLOBAL_FANOUT_TOP_NET_LIMIT_DEFAULT = 64
OPTIMIZATION_BLOCKER_PBLOCK_SAMPLE_LIMIT_DEFAULT = 25


class FeatureEvidenceExtractionError(RuntimeError):
    """Raised when the production evidence extractor violates its contracts."""


@dataclass(frozen=True)
class FeatureEvidenceExtractionConfig:
    max_paths: int = 200
    nworst: int = 20
    top_k_candidate_groups: int = 8
    selector_validation_max_paths: int = 64
    selector_validation_nworst: int = 64
    path_group_validation_max_paths: int = 64
    path_group_validation_nworst: int = 64
    timing_path_max_ordered_pins: int = TIMING_PATH_MAX_ORDERED_PINS_DEFAULT
    timing_path_max_ordered_cells: int = TIMING_PATH_MAX_ORDERED_CELLS_DEFAULT
    timing_path_max_branch_records: int = TIMING_PATH_MAX_BRANCH_RECORDS_DEFAULT
    timing_path_branch_pair_scan_limit: int = TIMING_PATH_BRANCH_PAIR_SCAN_LIMIT_DEFAULT
    timing_path_segment_fallback_limit: int = TIMING_PATH_SEGMENT_FALLBACK_LIMIT_DEFAULT
    rw_mapping_max_representative_paths_per_group: int = (
        RW_MAPPING_MAX_REPRESENTATIVE_PATHS_PER_GROUP_DEFAULT
    )
    rw_mapping_max_ordered_pins_per_group: int = RW_MAPPING_MAX_ORDERED_PINS_PER_GROUP_DEFAULT
    rw_mapping_max_ordered_cells_per_group: int = RW_MAPPING_MAX_ORDERED_CELLS_PER_GROUP_DEFAULT
    rw_mapping_max_ordered_nets_per_group: int = RW_MAPPING_MAX_ORDERED_NETS_PER_GROUP_DEFAULT
    rw_mapping_max_route_branch_observations_per_group: int = (
        RW_MAPPING_MAX_ROUTE_BRANCH_OBSERVATIONS_PER_GROUP_DEFAULT
    )
    rw_route_branch_candidate_evaluation_limit: int = (
        RW_ROUTE_BRANCH_CANDIDATE_EVALUATION_LIMIT_DEFAULT
    )
    rw_max_emitted_route_branches_per_group: int = (
        RW_MAX_EMITTED_ROUTE_BRANCHES_PER_GROUP_DEFAULT
    )
    rw_route_branch_diagnostic_emit_limit: int = (
        RW_ROUTE_BRANCH_DIAGNOSTIC_EMIT_LIMIT_DEFAULT
    )
    rw_max_net_pips_for_branch_geometry: int = (
        RW_MAX_NET_PIPS_FOR_BRANCH_GEOMETRY_DEFAULT
    )
    rw_max_branch_walk_pips: int = RW_MAX_BRANCH_WALK_PIPS_DEFAULT
    rw_hot_net_evaluation_limit: int = RW_HOT_NET_EVALUATION_LIMIT_DEFAULT
    rw_max_emitted_hot_nets_per_group: int = RW_MAX_EMITTED_HOT_NETS_PER_GROUP_DEFAULT
    rw_max_hot_net_sink_pins: int = RW_MAX_HOT_NET_SINK_PINS_DEFAULT
    rw_fanout_diagnostic_emit_limit: int = RW_FANOUT_DIAGNOSTIC_EMIT_LIMIT_DEFAULT
    global_fanout_top_net_limit: int = GLOBAL_FANOUT_TOP_NET_LIMIT_DEFAULT
    rw_route_pressure_window_width_tiles: int = RW_ROUTE_PRESSURE_WINDOW_WIDTH_TILES_DEFAULT
    rw_route_pressure_window_height_tiles: int = RW_ROUTE_PRESSURE_WINDOW_HEIGHT_TILES_DEFAULT
    rw_max_route_pressure_regions: int = RW_MAX_ROUTE_PRESSURE_REGIONS_DEFAULT
    rw_max_overlap_regions_per_group: int = RW_MAX_OVERLAP_REGIONS_PER_GROUP_DEFAULT
    rw_clb_headroom_expansion_tiles: int = RW_CLB_HEADROOM_EXPANSION_TILES_DEFAULT
    vivado_congestion_max_areas: int = VIVADO_CONGESTION_MAX_AREAS_DEFAULT
    cross_group: CrossGroupContextConfig = field(default_factory=CrossGroupContextConfig)
    optimization_blocker_pblock_sample_limit: int = (
        OPTIMIZATION_BLOCKER_PBLOCK_SAMPLE_LIMIT_DEFAULT
    )
    runtime_critical_path_count: int | None = None
    high_fanout_min: int = 100
    evidence_flags: EvidenceFlagConfig = field(default_factory=EvidenceFlagConfig)

    def __post_init__(self) -> None:
        validate_feature_extraction_limit(
            self.max_paths,
            "max_paths",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.nworst,
            "nworst",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.top_k_candidate_groups,
            "top_k_candidate_groups",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.selector_validation_max_paths,
            "selector_validation_max_paths",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.selector_validation_nworst,
            "selector_validation_nworst",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.path_group_validation_max_paths,
            "path_group_validation_max_paths",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.path_group_validation_nworst,
            "path_group_validation_nworst",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.timing_path_max_ordered_pins,
            "timing_path_max_ordered_pins",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.timing_path_max_ordered_cells,
            "timing_path_max_ordered_cells",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.timing_path_max_branch_records,
            "timing_path_max_branch_records",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.timing_path_branch_pair_scan_limit,
            "timing_path_branch_pair_scan_limit",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.timing_path_segment_fallback_limit,
            "timing_path_segment_fallback_limit",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.rw_mapping_max_representative_paths_per_group,
            "rw_mapping_max_representative_paths_per_group",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.rw_mapping_max_ordered_pins_per_group,
            "rw_mapping_max_ordered_pins_per_group",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.rw_mapping_max_ordered_cells_per_group,
            "rw_mapping_max_ordered_cells_per_group",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.rw_mapping_max_ordered_nets_per_group,
            "rw_mapping_max_ordered_nets_per_group",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.rw_mapping_max_route_branch_observations_per_group,
            "rw_mapping_max_route_branch_observations_per_group",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.rw_route_branch_candidate_evaluation_limit,
            "rw_route_branch_candidate_evaluation_limit",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.rw_max_emitted_route_branches_per_group,
            "rw_max_emitted_route_branches_per_group",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.rw_route_branch_diagnostic_emit_limit,
            "rw_route_branch_diagnostic_emit_limit",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.rw_max_net_pips_for_branch_geometry,
            "rw_max_net_pips_for_branch_geometry",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.rw_max_branch_walk_pips,
            "rw_max_branch_walk_pips",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.rw_hot_net_evaluation_limit,
            "rw_hot_net_evaluation_limit",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.rw_max_emitted_hot_nets_per_group,
            "rw_max_emitted_hot_nets_per_group",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.rw_max_hot_net_sink_pins,
            "rw_max_hot_net_sink_pins",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.rw_fanout_diagnostic_emit_limit,
            "rw_fanout_diagnostic_emit_limit",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.global_fanout_top_net_limit,
            "global_fanout_top_net_limit",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.rw_route_pressure_window_width_tiles,
            "rw_route_pressure_window_width_tiles",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.rw_route_pressure_window_height_tiles,
            "rw_route_pressure_window_height_tiles",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.rw_max_route_pressure_regions,
            "rw_max_route_pressure_regions",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.rw_max_overlap_regions_per_group,
            "rw_max_overlap_regions_per_group",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.rw_clb_headroom_expansion_tiles,
            "rw_clb_headroom_expansion_tiles",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.vivado_congestion_max_areas,
            "vivado_congestion_max_areas",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.cross_group.max_shared_nets,
            "cross_group_max_shared_nets",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.cross_group.max_diagnostic_net_samples,
            "cross_group_max_diagnostic_net_samples",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.optimization_blocker_pblock_sample_limit,
            "optimization_blocker_pblock_sample_limit",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.evidence_flags.diagnostic_trigger_sample_limit,
            "derived_evidence_flag_trigger_sample_limit",
            exception_type=FeatureEvidenceExtractionError,
        )
        if self.runtime_critical_path_count is not None:
            validate_feature_extraction_limit(
                self.runtime_critical_path_count,
                "runtime_critical_path_count",
                policy_name="critical_path_count",
                exception_type=FeatureEvidenceExtractionError,
            )
        _non_negative_int(self.high_fanout_min, "high_fanout_min")

    @classmethod
    def from_runtime_config(
        cls,
        *,
        feature_extraction: FeatureExtractionConfig,
        thresholds: PolicyThresholds,
        critical_path_count: int | None = None,
    ) -> FeatureEvidenceExtractionConfig:
        max_paths = (
            feature_extraction.critical_path_count
            if critical_path_count is None
            else critical_path_count
        )
        max_paths = validate_feature_extraction_limit(
            max_paths,
            "runtime_critical_path_count",
            policy_name="critical_path_count",
            exception_type=FeatureEvidenceExtractionError,
        )
        return cls(
            max_paths=max_paths,
            nworst=feature_extraction.nworst,
            top_k_candidate_groups=feature_extraction.top_k_candidate_groups,
            selector_validation_max_paths=feature_extraction.selector_validation_max_paths,
            selector_validation_nworst=feature_extraction.selector_validation_nworst,
            path_group_validation_max_paths=feature_extraction.path_group_validation_max_paths,
            path_group_validation_nworst=feature_extraction.path_group_validation_nworst,
            timing_path_max_ordered_pins=feature_extraction.timing_path_max_ordered_pins,
            timing_path_max_ordered_cells=feature_extraction.timing_path_max_ordered_cells,
            timing_path_max_branch_records=feature_extraction.timing_path_max_branch_records,
            timing_path_branch_pair_scan_limit=(
                feature_extraction.timing_path_branch_pair_scan_limit
            ),
            timing_path_segment_fallback_limit=(
                feature_extraction.timing_path_segment_fallback_limit
            ),
            rw_mapping_max_representative_paths_per_group=(
                feature_extraction.rw_mapping_max_representative_paths_per_group
            ),
            rw_mapping_max_ordered_pins_per_group=(
                feature_extraction.rw_mapping_max_ordered_pins_per_group
            ),
            rw_mapping_max_ordered_cells_per_group=(
                feature_extraction.rw_mapping_max_ordered_cells_per_group
            ),
            rw_mapping_max_ordered_nets_per_group=(
                feature_extraction.rw_mapping_max_ordered_nets_per_group
            ),
            rw_mapping_max_route_branch_observations_per_group=(
                feature_extraction.rw_mapping_max_route_branch_observations_per_group
            ),
            rw_route_branch_candidate_evaluation_limit=(
                feature_extraction.rw_route_branch_candidate_evaluation_limit
            ),
            rw_max_emitted_route_branches_per_group=(
                feature_extraction.rw_max_emitted_route_branches_per_group
            ),
            rw_route_branch_diagnostic_emit_limit=(
                feature_extraction.rw_route_branch_diagnostic_emit_limit
            ),
            rw_max_net_pips_for_branch_geometry=(
                feature_extraction.rw_max_net_pips_for_branch_geometry
            ),
            rw_max_branch_walk_pips=feature_extraction.rw_max_branch_walk_pips,
            rw_hot_net_evaluation_limit=feature_extraction.rw_hot_net_evaluation_limit,
            rw_max_emitted_hot_nets_per_group=(
                feature_extraction.rw_max_emitted_hot_nets_per_group
            ),
            rw_max_hot_net_sink_pins=feature_extraction.rw_max_hot_net_sink_pins,
            rw_fanout_diagnostic_emit_limit=(
                feature_extraction.rw_fanout_diagnostic_emit_limit
            ),
            global_fanout_top_net_limit=(
                feature_extraction.global_fanout_top_net_limit
            ),
            rw_route_pressure_window_width_tiles=(
                feature_extraction.rw_route_pressure_window_width_tiles
            ),
            rw_route_pressure_window_height_tiles=(
                feature_extraction.rw_route_pressure_window_height_tiles
            ),
            rw_max_route_pressure_regions=feature_extraction.rw_max_route_pressure_regions,
            rw_max_overlap_regions_per_group=(
                feature_extraction.rw_max_overlap_regions_per_group
            ),
            rw_clb_headroom_expansion_tiles=(
                feature_extraction.rw_clb_headroom_expansion_tiles
            ),
            vivado_congestion_max_areas=feature_extraction.vivado_congestion_max_areas,
            cross_group=CrossGroupContextConfig(
                max_shared_nets=feature_extraction.cross_group_max_shared_nets,
                max_diagnostic_net_samples=(
                    feature_extraction.cross_group_max_diagnostic_net_samples
                ),
            ),
            optimization_blocker_pblock_sample_limit=(
                feature_extraction.optimization_blocker_pblock_sample_limit
            ),
            runtime_critical_path_count=max_paths,
            high_fanout_min=feature_extraction.high_fanout_min,
            evidence_flags=EvidenceFlagConfig(
                net_delay_percent_min=(
                    thresholds.routing_dominated_net_delay_fraction_min * 100.0
                ),
                detour_ratio_min=thresholds.detour_ratio_min,
                high_fanout_min=feature_extraction.high_fanout_min,
                hold_slack_min_ns=thresholds.strong_hold_margin_ns_min,
                diagnostic_trigger_sample_limit=(
                    feature_extraction.derived_evidence_flag_trigger_sample_limit
                ),
            ),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "max_paths": int(self.max_paths),
            "nworst": int(self.nworst),
            "top_k_candidate_groups": int(self.top_k_candidate_groups),
            "selector_validation": {
                "max_paths": int(self.selector_validation_max_paths),
                "nworst": int(self.selector_validation_nworst),
            },
            "path_group_validation": {
                "max_paths": int(self.path_group_validation_max_paths),
                "nworst": int(self.path_group_validation_nworst),
            },
            "timing_path_object_export": {
                "max_ordered_pins": int(self.timing_path_max_ordered_pins),
                "max_ordered_cells": int(self.timing_path_max_ordered_cells),
                "max_branch_records": int(self.timing_path_max_branch_records),
                "branch_pair_scan_limit": int(self.timing_path_branch_pair_scan_limit),
                "segment_fallback_limit": int(self.timing_path_segment_fallback_limit),
            },
            "rapidwright_mapping_payload": {
                "max_representative_paths_per_group": int(
                    self.rw_mapping_max_representative_paths_per_group
                ),
                "max_ordered_pins_per_group": int(
                    self.rw_mapping_max_ordered_pins_per_group
                ),
                "max_ordered_cells_per_group": int(
                    self.rw_mapping_max_ordered_cells_per_group
                ),
                "max_ordered_nets_per_group": int(
                    self.rw_mapping_max_ordered_nets_per_group
                ),
                "max_route_branch_observations_per_group": int(
                    self.rw_mapping_max_route_branch_observations_per_group
                ),
            },
            "rapidwright_route_branch_evaluation": {
                "candidate_evaluation_limit": int(
                    self.rw_route_branch_candidate_evaluation_limit
                ),
                "max_emitted_route_branches_per_group": int(
                    self.rw_max_emitted_route_branches_per_group
                ),
                "diagnostic_emit_limit": int(
                    self.rw_route_branch_diagnostic_emit_limit
                ),
            },
            "rapidwright_route_geometry": {
                "max_net_pips_for_branch_geometry": int(
                    self.rw_max_net_pips_for_branch_geometry
                ),
                "max_branch_walk_pips": int(self.rw_max_branch_walk_pips),
            },
            "rapidwright_fanout": {
                "hot_net_evaluation_limit": int(self.rw_hot_net_evaluation_limit),
                "max_emitted_hot_nets_per_group": int(
                    self.rw_max_emitted_hot_nets_per_group
                ),
                "max_hot_net_sink_pins": int(self.rw_max_hot_net_sink_pins),
                "diagnostic_emit_limit": int(self.rw_fanout_diagnostic_emit_limit),
                "global_context_top_net_limit": int(
                    self.global_fanout_top_net_limit
                ),
            },
            "rapidwright_route_pressure": {
                "window_size_tiles": [
                    int(self.rw_route_pressure_window_width_tiles),
                    int(self.rw_route_pressure_window_height_tiles),
                ],
                "max_route_pressure_regions": int(
                    self.rw_max_route_pressure_regions
                ),
                "max_overlap_regions_per_group": int(
                    self.rw_max_overlap_regions_per_group
                ),
            },
            "rapidwright_geometry": {
                "clb_headroom_expansion_tiles": int(
                    self.rw_clb_headroom_expansion_tiles
                ),
            },
            "vivado_congestion": {
                "max_areas": int(self.vivado_congestion_max_areas),
            },
            "cross_group": self.cross_group.to_dict(),
            "optimization_blockers": {
                "pblock_sample_limit": int(
                    self.optimization_blocker_pblock_sample_limit
                ),
            },
            "runtime_critical_path_count": (
                None
                if self.runtime_critical_path_count is None
                else int(self.runtime_critical_path_count)
            ),
            "feature_extraction_limits": self.limits_metadata(),
            "high_fanout_min": int(self.high_fanout_min),
            "derived_evidence_flags": self.evidence_flags.to_dict(),
        }

    def limits_metadata(self) -> dict[str, Any]:
        return feature_extraction_limits_metadata(
            {
                "max_paths": self.max_paths,
                "nworst": self.nworst,
                "top_k_candidate_groups": self.top_k_candidate_groups,
                "selector_validation_max_paths": self.selector_validation_max_paths,
                "selector_validation_nworst": self.selector_validation_nworst,
                "path_group_validation_max_paths": (
                    self.path_group_validation_max_paths
                ),
                "path_group_validation_nworst": self.path_group_validation_nworst,
                "timing_path_max_ordered_pins": self.timing_path_max_ordered_pins,
                "timing_path_max_ordered_cells": self.timing_path_max_ordered_cells,
                "timing_path_max_branch_records": self.timing_path_max_branch_records,
                "timing_path_branch_pair_scan_limit": self.timing_path_branch_pair_scan_limit,
                "timing_path_segment_fallback_limit": self.timing_path_segment_fallback_limit,
                "rw_mapping_max_representative_paths_per_group": (
                    self.rw_mapping_max_representative_paths_per_group
                ),
                "rw_mapping_max_ordered_pins_per_group": (
                    self.rw_mapping_max_ordered_pins_per_group
                ),
                "rw_mapping_max_ordered_cells_per_group": (
                    self.rw_mapping_max_ordered_cells_per_group
                ),
                "rw_mapping_max_ordered_nets_per_group": (
                    self.rw_mapping_max_ordered_nets_per_group
                ),
                "rw_mapping_max_route_branch_observations_per_group": (
                    self.rw_mapping_max_route_branch_observations_per_group
                ),
                "rw_route_branch_candidate_evaluation_limit": (
                    self.rw_route_branch_candidate_evaluation_limit
                ),
                "rw_max_emitted_route_branches_per_group": (
                    self.rw_max_emitted_route_branches_per_group
                ),
                "rw_route_branch_diagnostic_emit_limit": (
                    self.rw_route_branch_diagnostic_emit_limit
                ),
                "rw_max_net_pips_for_branch_geometry": (
                    self.rw_max_net_pips_for_branch_geometry
                ),
                "rw_max_branch_walk_pips": self.rw_max_branch_walk_pips,
                "rw_hot_net_evaluation_limit": self.rw_hot_net_evaluation_limit,
                "rw_max_emitted_hot_nets_per_group": (
                    self.rw_max_emitted_hot_nets_per_group
                ),
                "rw_max_hot_net_sink_pins": self.rw_max_hot_net_sink_pins,
                "rw_fanout_diagnostic_emit_limit": (
                    self.rw_fanout_diagnostic_emit_limit
                ),
                "global_fanout_top_net_limit": self.global_fanout_top_net_limit,
                "rw_route_pressure_window_width_tiles": (
                    self.rw_route_pressure_window_width_tiles
                ),
                "rw_route_pressure_window_height_tiles": (
                    self.rw_route_pressure_window_height_tiles
                ),
                "rw_max_route_pressure_regions": self.rw_max_route_pressure_regions,
                "rw_max_overlap_regions_per_group": (
                    self.rw_max_overlap_regions_per_group
                ),
                "rw_clb_headroom_expansion_tiles": (
                    self.rw_clb_headroom_expansion_tiles
                ),
                "vivado_congestion_max_areas": self.vivado_congestion_max_areas,
                "cross_group_max_shared_nets": self.cross_group.max_shared_nets,
                "cross_group_max_diagnostic_net_samples": (
                    self.cross_group.max_diagnostic_net_samples
                ),
                "optimization_blocker_pblock_sample_limit": (
                    self.optimization_blocker_pblock_sample_limit
                ),
                "derived_evidence_flag_trigger_sample_limit": (
                    self.evidence_flags.diagnostic_trigger_sample_limit
                ),
                "runtime_critical_path_count": self.runtime_critical_path_count,
            },
            source=FEATURE_EVIDENCE_PRODUCER,
        )


@dataclass(frozen=True)
class EvidenceFeatureSnapshot:
    benchmark_id: str
    global_context: Mapping[str, Any]
    candidate_path_group_snapshot: Mapping[str, Any]
    schema_version: str = FEATURE_EVIDENCE_SNAPSHOT_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "benchmark_id": self.benchmark_id,
            "global_context": _copy_json_like(self.global_context),
            "candidate_path_group_snapshot": _copy_json_like(
                self.candidate_path_group_snapshot
            ),
        }


def final_feature_matrix_from_snapshot(
    snapshot: EvidenceFeatureSnapshot,
) -> dict[str, Any]:
    """Return the compact LLM-facing feature payload, without producer/debug fields."""

    try:
        return {
            "global_context": build_llm_global_context(snapshot),
            "candidate_path_group_snapshot": build_llm_candidate_path_group_snapshot(
                snapshot
            ),
        }
    except ValueError as exc:
        raise FeatureEvidenceExtractionError(str(exc)) from exc


@dataclass(frozen=True)
class FeatureEvidenceExtractionResult:
    feature_snapshot: EvidenceFeatureSnapshot
    artifacts: Mapping[str, Any]
    vivado_critical_path_export: VivadoCriticalPathExport
    selector_validation_export: SelectorValidationExport
    path_group_validation_export: VivadoPathGroupValidationExport
    rapidwright_mapping_report: Mapping[str, Any]
    rapidwright_enrichment_report: Mapping[str, Any]
    vivado_blocker_report: Mapping[str, Any]
    cross_group_context_diagnostics: Mapping[str, Any]
    derived_evidence_flags_diagnostics: Mapping[str, Any]
    operation_log: tuple[Mapping[str, Any], ...]


def extract_feature_evidence(
    *,
    benchmark_id: str,
    iteration: int,
    target_clock: str,
    checkpoint_identity: CheckpointIdentity | Mapping[str, Any],
    vivado_session: Any,
    rw_worker: Any,
    config: FeatureEvidenceExtractionConfig | Mapping[str, Any] | None = None,
    previous_attempts: Sequence[Mapping[str, Any]] = (),
    vivado_congestion_report_path: Path | None = None,
    timeline: Any | None = None,
) -> FeatureEvidenceExtractionResult:
    """Build the production evidence-first feature snapshot from live sessions."""

    extraction_config = _coerce_config(config)
    benchmark_id = _non_empty_string(benchmark_id, "benchmark_id")
    target_clock = _non_empty_string(target_clock, "target_clock")
    if not isinstance(iteration, int) or isinstance(iteration, bool) or iteration < 0:
        raise FeatureEvidenceExtractionError("iteration must be a non-negative integer")
    checkpoint = _checkpoint_payload(checkpoint_identity)
    checkpoint_id = _checkpoint_id(checkpoint, iteration=iteration)
    operations: list[dict[str, Any]] = []

    def timed_operation(operation: str, details: Mapping[str, Any] | None = None):
        return _timed_operation(
            operations,
            operation,
            timeline=timeline,
            details=details,
        )

    with timed_operation(
        "export_vivado_critical_paths",
        {
            "target_clock": target_clock,
            "max_paths": extraction_config.max_paths,
            "nworst": extraction_config.nworst,
            "branch_pair_scan_limit": (
                extraction_config.timing_path_branch_pair_scan_limit
            ),
            "segment_fallback_limit": (
                extraction_config.timing_path_segment_fallback_limit
            ),
        },
    ):
        critical_path_export = export_vivado_critical_paths(
            vivado_session,
            target_clock,
            max_paths=extraction_config.max_paths,
            nworst=extraction_config.nworst,
            timing_path_max_ordered_pins=extraction_config.timing_path_max_ordered_pins,
            timing_path_max_ordered_cells=extraction_config.timing_path_max_ordered_cells,
            timing_path_max_branch_records=extraction_config.timing_path_max_branch_records,
            timing_path_branch_pair_scan_limit=extraction_config.timing_path_branch_pair_scan_limit,
            timing_path_segment_fallback_limit=extraction_config.timing_path_segment_fallback_limit,
        )

    with timed_operation(
        "build_candidate_path_group_snapshot",
        {"top_k_candidate_groups": extraction_config.top_k_candidate_groups},
    ):
        candidate_snapshot = build_candidate_path_group_snapshot(
            critical_path_export,
            iteration=iteration,
            top_k=extraction_config.top_k_candidate_groups,
        )

    with timed_operation(
        "validate_candidate_selectors",
        {
            "max_paths": extraction_config.selector_validation_max_paths,
            "nworst": extraction_config.selector_validation_nworst,
            "candidate_group_count": _candidate_group_count(candidate_snapshot),
        },
    ):
        selector_validation_export = validate_candidate_selectors(
            vivado_session,
            candidate_snapshot,
            max_paths=extraction_config.selector_validation_max_paths,
            nworst=extraction_config.selector_validation_nworst,
            timing_path_max_ordered_pins=extraction_config.timing_path_max_ordered_pins,
            timing_path_max_ordered_cells=extraction_config.timing_path_max_ordered_cells,
            timing_path_max_branch_records=extraction_config.timing_path_max_branch_records,
            timing_path_branch_pair_scan_limit=extraction_config.timing_path_branch_pair_scan_limit,
            timing_path_segment_fallback_limit=extraction_config.timing_path_segment_fallback_limit,
        )
        candidate_snapshot = apply_selector_validation_to_snapshot(
            candidate_snapshot,
            selector_validation_export,
        )

    with timed_operation(
        "validate_vivado_path_groups",
        {
            "max_paths": extraction_config.path_group_validation_max_paths,
            "nworst": extraction_config.path_group_validation_nworst,
            "candidate_group_count": _candidate_group_count(candidate_snapshot),
        },
    ):
        path_group_validation_export = validate_vivado_path_groups(
            vivado_session,
            candidate_snapshot,
            max_paths=extraction_config.path_group_validation_max_paths,
            nworst=extraction_config.path_group_validation_nworst,
        )
        candidate_snapshot = apply_path_group_validation_to_snapshot(
            candidate_snapshot,
            path_group_validation_export,
        )

    with timed_operation(
        "build_global_context",
        {"target_clock": target_clock, "checkpoint_id": checkpoint_id},
    ):
        global_context_payload = build_global_context(
            vivado_session,
            target_clock=target_clock,
            checkpoint_id=checkpoint_id,
            vivado_path_export=critical_path_export,
            previous_attempts=previous_attempts,
        )
        _attach_feature_extraction_limits(global_context_payload, extraction_config)
        global_context_payload["vivado_congestion_summary"] = collect_vivado_congestion(
            vivado_session,
            raw_report_path=vivado_congestion_report_path,
            max_areas=extraction_config.vivado_congestion_max_areas,
        )

    with timed_operation(
        "enrich_candidate_path_groups",
        {"candidate_group_count": _candidate_group_count(candidate_snapshot)},
    ):
        candidate_snapshot, rapidwright_mapping_report, rapidwright_enrichment_report = (
            _enrich_and_apply(
                rw_worker=rw_worker,
                checkpoint_identity=checkpoint_identity,
                candidate_snapshot=candidate_snapshot,
                critical_path_export=critical_path_export,
                extraction_config=extraction_config,
                high_fanout_min=extraction_config.high_fanout_min,
                global_context_payload=global_context_payload,
            )
        )
        vivado_blocker_report = _collect_and_apply_blockers(
            vivado_session=vivado_session,
            checkpoint_identity=checkpoint_identity,
            candidate_snapshot=candidate_snapshot,
            critical_path_export=critical_path_export,
        )
        _apply_candidate_group_blocker_summary(
            global_context_payload,
            vivado_blocker_report,
            pblock_sample_limit=extraction_config.optimization_blocker_pblock_sample_limit,
        )
        rapidwright_enrichment_report = attach_vivado_blockers_to_enrichment(
            rapidwright_enrichment_report,
            vivado_blocker_report,
        )
        candidate_snapshot = apply_vivado_blockers_to_snapshot(
            candidate_snapshot,
            vivado_blocker_report,
        )

    with timed_operation(
        "build_cross_group_context",
        {"candidate_group_count": _candidate_group_count(candidate_snapshot)},
    ):
        cross_group_result = build_cross_group_context(
            snapshot=candidate_snapshot,
            rapidwright_enrichment=rapidwright_enrichment_report,
            global_context=global_context_payload,
            config=extraction_config.cross_group,
        )
        candidate_snapshot = cross_group_result.candidate_path_group_snapshot
        cross_group_context_diagnostics = cross_group_result.diagnostics

    with timed_operation(
        "add_derived_evidence_flags",
        {"candidate_group_count": _candidate_group_count(candidate_snapshot)},
    ):
        evidence_flag_result = add_derived_evidence_flags(
            snapshot=candidate_snapshot,
            global_context=global_context_payload,
            config=extraction_config.evidence_flags,
        )
        candidate_snapshot = evidence_flag_result.candidate_path_group_snapshot
        derived_evidence_flags_diagnostics = evidence_flag_result.diagnostics

    with timed_operation(
        "validate_evidence_bundle",
        {"candidate_group_count": _candidate_group_count(candidate_snapshot)},
    ):
        _validate_evidence_bundle(global_context_payload, candidate_snapshot)
    feature_snapshot = EvidenceFeatureSnapshot(
        benchmark_id=benchmark_id,
        global_context=global_context_payload,
        candidate_path_group_snapshot=candidate_snapshot,
    )
    with timed_operation("build_artifact_payloads"):
        artifacts = {
            contracts.VIVADO_CRITICAL_PATHS_ARTIFACT: critical_path_export.to_dict(),
            contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT: _copy_json_like(candidate_snapshot),
            contracts.SELECTOR_VALIDATION_ARTIFACT: selector_validation_export.to_dict(),
            contracts.VIVADO_PATH_GROUP_VALIDATION_ARTIFACT: path_group_validation_export.to_dict(),
            contracts.GLOBAL_CONTEXT_ARTIFACT: _copy_json_like(global_context_payload),
            contracts.RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT: _copy_json_like(
                rapidwright_mapping_report
            ),
            contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT: _copy_json_like(
                rapidwright_enrichment_report
            ),
            contracts.CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT: _copy_json_like(
                cross_group_context_diagnostics
            ),
            contracts.DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT: _copy_json_like(
                derived_evidence_flags_diagnostics
            ),
            contracts.FINAL_FEATURE_MATRIX_ARTIFACT: (
                final_feature_matrix_from_snapshot(feature_snapshot)
            ),
        }
    return FeatureEvidenceExtractionResult(
        feature_snapshot=feature_snapshot,
        artifacts=artifacts,
        vivado_critical_path_export=critical_path_export,
        selector_validation_export=selector_validation_export,
        path_group_validation_export=path_group_validation_export,
        rapidwright_mapping_report=rapidwright_mapping_report,
        rapidwright_enrichment_report=rapidwright_enrichment_report,
        vivado_blocker_report=vivado_blocker_report,
        cross_group_context_diagnostics=cross_group_context_diagnostics,
        derived_evidence_flags_diagnostics=derived_evidence_flags_diagnostics,
        operation_log=tuple(operations),
    )


def _enrich_and_apply(
    *,
    rw_worker: Any,
    checkpoint_identity: CheckpointIdentity | Mapping[str, Any],
    candidate_snapshot: Mapping[str, Any],
    critical_path_export: VivadoCriticalPathExport,
    extraction_config: FeatureEvidenceExtractionConfig,
    high_fanout_min: int,
    global_context_payload: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    response = rw_worker.enrich_candidate_path_groups(
        checkpoint=checkpoint_identity,
        candidate_path_group_snapshot=candidate_snapshot,
        vivado_path_export=critical_path_export,
        mapping_only=False,
        high_fanout_min=high_fanout_min,
        vivado_congestion_summary=global_context_payload.get(
            "vivado_congestion_summary"
        ),
        rw_mapping_max_representative_paths_per_group=(
            extraction_config.rw_mapping_max_representative_paths_per_group
        ),
        rw_mapping_max_ordered_pins_per_group=(
            extraction_config.rw_mapping_max_ordered_pins_per_group
        ),
        rw_mapping_max_ordered_cells_per_group=(
            extraction_config.rw_mapping_max_ordered_cells_per_group
        ),
        rw_mapping_max_ordered_nets_per_group=(
            extraction_config.rw_mapping_max_ordered_nets_per_group
        ),
        rw_mapping_max_route_branch_observations_per_group=(
            extraction_config.rw_mapping_max_route_branch_observations_per_group
        ),
        rw_route_branch_candidate_evaluation_limit=(
            extraction_config.rw_route_branch_candidate_evaluation_limit
        ),
        rw_max_emitted_route_branches_per_group=(
            extraction_config.rw_max_emitted_route_branches_per_group
        ),
        rw_route_branch_diagnostic_emit_limit=(
            extraction_config.rw_route_branch_diagnostic_emit_limit
        ),
        rw_max_net_pips_for_branch_geometry=(
            extraction_config.rw_max_net_pips_for_branch_geometry
        ),
        rw_max_branch_walk_pips=extraction_config.rw_max_branch_walk_pips,
        rw_hot_net_evaluation_limit=(
            extraction_config.rw_hot_net_evaluation_limit
        ),
        rw_max_emitted_hot_nets_per_group=(
            extraction_config.rw_max_emitted_hot_nets_per_group
        ),
        rw_max_hot_net_sink_pins=extraction_config.rw_max_hot_net_sink_pins,
        rw_fanout_diagnostic_emit_limit=(
            extraction_config.rw_fanout_diagnostic_emit_limit
        ),
        rw_route_pressure_window_width_tiles=(
            extraction_config.rw_route_pressure_window_width_tiles
        ),
        rw_route_pressure_window_height_tiles=(
            extraction_config.rw_route_pressure_window_height_tiles
        ),
        rw_max_route_pressure_regions=extraction_config.rw_max_route_pressure_regions,
        rw_max_overlap_regions_per_group=(
            extraction_config.rw_max_overlap_regions_per_group
        ),
        rw_clb_headroom_expansion_tiles=(
            extraction_config.rw_clb_headroom_expansion_tiles
        ),
    )
    enrichment_report = dict(response.result)
    route_pressure_summary = enrichment_report.get(
        "rapidwright_routing_pressure_summary"
    )
    if isinstance(route_pressure_summary, dict):
        global_context_payload["rapidwright_routing_pressure_summary"] = (
            route_pressure_summary
        )
    _apply_rapidwright_global_context_summaries(
        global_context_payload,
        enrichment_report,
        top_high_fanout_net_limit=extraction_config.global_fanout_top_net_limit,
    )
    mapping_report = enrichment_report.get("mapping_report")
    if not isinstance(mapping_report, dict):
        raise FeatureEvidenceExtractionError(
            "RapidWright enrichment response did not include mapping_report"
        )
    return (
        apply_rapidwright_enrichment_to_snapshot(
            candidate_snapshot,
            enrichment_report,
        ),
        dict(mapping_report),
        enrichment_report,
    )


def _collect_and_apply_blockers(
    *,
    vivado_session: Any,
    checkpoint_identity: CheckpointIdentity | Mapping[str, Any],
    candidate_snapshot: Mapping[str, Any],
    critical_path_export: VivadoCriticalPathExport,
) -> dict[str, Any]:
    return collect_candidate_group_blockers(
        vivado_session,
        checkpoint=checkpoint_identity,
        candidate_path_group_snapshot=candidate_snapshot,
        vivado_path_export=critical_path_export,
    )


def _apply_rapidwright_global_context_summaries(
    global_context_payload: dict[str, Any],
    enrichment_report: Mapping[str, Any],
    *,
    top_high_fanout_net_limit: int = GLOBAL_FANOUT_TOP_NET_LIMIT_DEFAULT,
) -> None:
    validate_feature_extraction_limit(
        top_high_fanout_net_limit,
        "global_fanout_top_net_limit",
        exception_type=FeatureEvidenceExtractionError,
    )
    groups = enrichment_report.get("candidate_groups", [])
    if not isinstance(groups, Sequence) or isinstance(groups, (str, bytes, bytearray)):
        groups = []
    summary = enrichment_report.get("summary", {})
    if not isinstance(summary, Mapping):
        summary = {}

    hot_nets_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    high_fanout_min: int | None = None
    for group in groups:
        if not isinstance(group, Mapping):
            continue
        group_id = group.get("candidate_group_id")
        fanout = group.get("fanout")
        fanout_details = group.get("fanout_details")
        if isinstance(fanout_details, Mapping):
            raw_threshold = fanout_details.get("high_fanout_min")
            if isinstance(raw_threshold, int) and not isinstance(raw_threshold, bool):
                high_fanout_min = raw_threshold
        if not isinstance(fanout, Mapping):
            continue
        for item in fanout.get("top_hot_nets", []):
            if not isinstance(item, Mapping):
                continue
            net = item.get("net")
            if not isinstance(net, str) or not net:
                continue
            key = (str(group_id), net)
            hot_net = dict(item)
            hot_net["candidate_group_id"] = str(group_id)
            hot_nets_by_key[key] = hot_net
    sorted_hot_nets = sorted(
        hot_nets_by_key.values(),
        key=lambda item: (
            -_int_for_sort(item.get("critical_group_coverage")),
            -_int_for_sort(item.get("fanout")),
            str(item.get("candidate_group_id", "")),
            str(item.get("net", "")),
        ),
    )
    top_hot_nets = sorted_hot_nets[:top_high_fanout_net_limit]
    global_context_payload["global_fanout_context"] = {
        "source": "RapidWright netlist/connectivity",
        "scope": "emitted_candidate_path_groups",
        "computed": True,
        "definition": (
            "Bounded fanout summary over emitted candidate path groups; "
            "not an all-design high-fanout net dump."
        ),
        "high_fanout_min": high_fanout_min,
        "candidate_group_count": len(groups),
        "groups_with_hot_fanout_nets": _int_for_sort(
            summary.get("groups_with_hot_fanout_nets")
        ),
        "total_hot_fanout_nets": _int_for_sort(summary.get("total_hot_fanout_nets")),
        "top_high_fanout_net_limit": int(top_high_fanout_net_limit),
        "top_high_fanout_net_count": len(top_hot_nets),
        "top_high_fanout_nets_omitted_by_limit_count": max(
            0,
            len(sorted_hot_nets) - len(top_hot_nets),
        ),
        "fanout_limit_summary": {
            "hot_net_evaluation_limit": _int_for_sort(
                summary.get("hot_net_evaluation_limit")
            ),
            "max_hot_net_sink_pins": _int_for_sort(
                summary.get("max_hot_net_sink_pins")
            ),
            "groups_with_hot_net_evaluation_limit": _int_for_sort(
                summary.get("groups_with_hot_net_evaluation_limit")
            ),
            "groups_with_sink_scan_limit": _int_for_sort(
                summary.get("groups_with_sink_scan_limit")
            ),
            "total_hot_net_candidates": _int_for_sort(
                summary.get("total_hot_net_candidates")
            ),
            "total_hot_net_evaluation_count": _int_for_sort(
                summary.get("total_hot_net_evaluation_count")
            ),
            "total_hot_nets_omitted_before_sink_scan": _int_for_sort(
                summary.get("total_hot_nets_omitted_before_sink_scan")
            ),
            "total_sink_scan_sampled_hot_nets": _int_for_sort(
                summary.get("total_sink_scan_sampled_hot_nets")
            ),
            "total_sink_scan_skipped_hot_nets": _int_for_sort(
                summary.get("total_sink_scan_skipped_hot_nets")
            ),
        },
        "top_high_fanout_nets": top_hot_nets,
    }

    physical_pressure = dict(global_context_payload.get("physical_pressure", {}))
    placement = dict(physical_pressure.get("placement", {}))
    placement["candidate_group_geometry"] = {
        "source": "RapidWright resolved emitted candidate-group objects",
        "scope": "emitted_candidate_path_groups",
        "candidate_group_count": len(groups),
        "groups_with_complete_endpoint_geometry": _int_for_sort(
            summary.get("groups_with_complete_endpoint_geometry")
        ),
        "groups_with_geometry_diagnostics": _int_for_sort(
            summary.get("groups_with_geometry_diagnostics")
        ),
    }
    physical_pressure["placement"] = placement
    global_context_payload["physical_pressure"] = physical_pressure


def _apply_candidate_group_blocker_summary(
    global_context_payload: dict[str, Any],
    blocker_report: Mapping[str, Any],
    *,
    pblock_sample_limit: int = OPTIMIZATION_BLOCKER_PBLOCK_SAMPLE_LIMIT_DEFAULT,
) -> None:
    _positive_int(pblock_sample_limit, "optimization_blocker_pblock_sample_limit")
    groups = blocker_report.get("candidate_groups", [])
    if not isinstance(groups, Sequence) or isinstance(groups, (str, bytes, bytearray)):
        groups = []
    totals = {
        "dont_touch_cells": 0,
        "mark_debug_nets": 0,
        "lock_pins_luts": 0,
        "loc_fixed_cells": 0,
        "bel_fixed_cells": 0,
    }
    pblocks: set[str] = set()
    for group in groups:
        if not isinstance(group, Mapping):
            continue
        blockers = group.get("blockers")
        if not isinstance(blockers, Mapping):
            continue
        for key in totals:
            totals[key] += _int_for_sort(blockers.get(key))
        for pblock in blockers.get("pblocks_overlapped", []):
            if isinstance(pblock, str) and pblock:
                pblocks.add(pblock)
    global_context_payload["optimization_blockers"] = {
        "source": "Vivado properties + RapidWright object metadata",
        "scope": "emitted_candidate_path_groups",
        "computed": True,
        "definition": (
            "Bounded blocker summary over emitted candidate path groups; "
            "target-clock-wide blocker membership is not inferred."
        ),
        "candidate_group_count": len(groups),
        "dont_touch_cells_in_candidate_groups": totals["dont_touch_cells"],
        "mark_debug_nets_in_candidate_groups": totals["mark_debug_nets"],
        "lock_pins_luts_in_candidate_groups": totals["lock_pins_luts"],
        "loc_fixed_cells_in_candidate_groups": totals["loc_fixed_cells"],
        "bel_fixed_cells_in_candidate_groups": totals["bel_fixed_cells"],
        "pblock_sample_limit": pblock_sample_limit,
        "pblocks_overlapped_by_candidate_groups": sorted(pblocks)[:pblock_sample_limit],
        "pblocks_omitted_by_sample_limit_count": max(
            0,
            len(pblocks) - pblock_sample_limit,
        ),
    }


def _attach_feature_extraction_limits(
    global_context_payload: dict[str, Any],
    extraction_config: FeatureEvidenceExtractionConfig,
) -> None:
    analysis_scope = global_context_payload.get("analysis_scope")
    if not isinstance(analysis_scope, Mapping):
        raise FeatureEvidenceExtractionError("global_context.analysis_scope missing")
    updated_scope = dict(analysis_scope)
    updated_scope["feature_extraction_limits"] = extraction_config.limits_metadata()
    global_context_payload["analysis_scope"] = updated_scope


def _int_for_sort(value: Any) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _coerce_config(
    config: FeatureEvidenceExtractionConfig | Mapping[str, Any] | None,
) -> FeatureEvidenceExtractionConfig:
    if config is None:
        return FeatureEvidenceExtractionConfig()
    if isinstance(config, FeatureEvidenceExtractionConfig):
        return config
    if not isinstance(config, Mapping):
        raise FeatureEvidenceExtractionError("config must be a mapping or config object")
    flags_raw = config.get("derived_evidence_flags") or config.get("evidence_flags")
    evidence_config = (
        flags_raw
        if isinstance(flags_raw, EvidenceFlagConfig)
        else EvidenceFlagConfig(
            **{
                key: value
                for key, value in dict(flags_raw or {}).items()
                if key in EvidenceFlagConfig().to_dict()
            }
        )
    )
    return FeatureEvidenceExtractionConfig(
        max_paths=_limit_config_value(config.get("max_paths", 200), "max_paths"),
        nworst=_limit_config_value(config.get("nworst", 20), "nworst"),
        top_k_candidate_groups=_limit_config_value(
            config.get("top_k_candidate_groups", 8),
            "top_k_candidate_groups",
        ),
        selector_validation_max_paths=_limit_config_value(
            _nested_config_value(config, "selector_validation", "max_paths", 64),
            "selector_validation_max_paths",
        ),
        selector_validation_nworst=_limit_config_value(
            _nested_config_value(config, "selector_validation", "nworst", 64),
            "selector_validation_nworst",
        ),
        path_group_validation_max_paths=_limit_config_value(
            _nested_config_value(config, "path_group_validation", "max_paths", 64),
            "path_group_validation_max_paths",
        ),
        path_group_validation_nworst=_limit_config_value(
            _nested_config_value(config, "path_group_validation", "nworst", 64),
            "path_group_validation_nworst",
        ),
        timing_path_max_ordered_pins=_limit_config_value(
            _nested_config_value(
                config,
                "timing_path_object_export",
                "max_ordered_pins",
                config.get(
                    "timing_path_max_ordered_pins",
                    TIMING_PATH_MAX_ORDERED_PINS_DEFAULT,
                ),
            ),
            "timing_path_max_ordered_pins",
        ),
        timing_path_max_ordered_cells=_limit_config_value(
            _nested_config_value(
                config,
                "timing_path_object_export",
                "max_ordered_cells",
                config.get(
                    "timing_path_max_ordered_cells",
                    TIMING_PATH_MAX_ORDERED_CELLS_DEFAULT,
                ),
            ),
            "timing_path_max_ordered_cells",
        ),
        timing_path_max_branch_records=_limit_config_value(
            _nested_config_value(
                config,
                "timing_path_object_export",
                "max_branch_records",
                config.get(
                    "timing_path_max_branch_records",
                    TIMING_PATH_MAX_BRANCH_RECORDS_DEFAULT,
                ),
            ),
            "timing_path_max_branch_records",
        ),
        timing_path_branch_pair_scan_limit=_limit_config_value(
            _nested_config_value(
                config,
                "timing_path_object_export",
                "branch_pair_scan_limit",
                config.get(
                    "timing_path_branch_pair_scan_limit",
                    TIMING_PATH_BRANCH_PAIR_SCAN_LIMIT_DEFAULT,
                ),
            ),
            "timing_path_branch_pair_scan_limit",
        ),
        timing_path_segment_fallback_limit=_limit_config_value(
            _nested_config_value(
                config,
                "timing_path_object_export",
                "segment_fallback_limit",
                config.get(
                    "timing_path_segment_fallback_limit",
                    TIMING_PATH_SEGMENT_FALLBACK_LIMIT_DEFAULT,
                ),
            ),
            "timing_path_segment_fallback_limit",
        ),
        rw_mapping_max_representative_paths_per_group=_limit_config_value(
            _nested_config_value(
                config,
                "rapidwright_mapping_payload",
                "max_representative_paths_per_group",
                config.get(
                    "rw_mapping_max_representative_paths_per_group",
                    RW_MAPPING_MAX_REPRESENTATIVE_PATHS_PER_GROUP_DEFAULT,
                ),
            ),
            "rw_mapping_max_representative_paths_per_group",
        ),
        rw_mapping_max_ordered_pins_per_group=_limit_config_value(
            _nested_config_value(
                config,
                "rapidwright_mapping_payload",
                "max_ordered_pins_per_group",
                config.get(
                    "rw_mapping_max_ordered_pins_per_group",
                    RW_MAPPING_MAX_ORDERED_PINS_PER_GROUP_DEFAULT,
                ),
            ),
            "rw_mapping_max_ordered_pins_per_group",
        ),
        rw_mapping_max_ordered_cells_per_group=_limit_config_value(
            _nested_config_value(
                config,
                "rapidwright_mapping_payload",
                "max_ordered_cells_per_group",
                config.get(
                    "rw_mapping_max_ordered_cells_per_group",
                    RW_MAPPING_MAX_ORDERED_CELLS_PER_GROUP_DEFAULT,
                ),
            ),
            "rw_mapping_max_ordered_cells_per_group",
        ),
        rw_mapping_max_ordered_nets_per_group=_limit_config_value(
            _nested_config_value(
                config,
                "rapidwright_mapping_payload",
                "max_ordered_nets_per_group",
                config.get(
                    "rw_mapping_max_ordered_nets_per_group",
                    RW_MAPPING_MAX_ORDERED_NETS_PER_GROUP_DEFAULT,
                ),
            ),
            "rw_mapping_max_ordered_nets_per_group",
        ),
        rw_mapping_max_route_branch_observations_per_group=_limit_config_value(
            _nested_config_value(
                config,
                "rapidwright_mapping_payload",
                "max_route_branch_observations_per_group",
                config.get(
                    "rw_mapping_max_route_branch_observations_per_group",
                    RW_MAPPING_MAX_ROUTE_BRANCH_OBSERVATIONS_PER_GROUP_DEFAULT,
                ),
            ),
            "rw_mapping_max_route_branch_observations_per_group",
        ),
        rw_route_branch_candidate_evaluation_limit=_limit_config_value(
            _nested_config_value(
                config,
                "rapidwright_route_branch_evaluation",
                "candidate_evaluation_limit",
                config.get(
                    "rw_route_branch_candidate_evaluation_limit",
                    RW_ROUTE_BRANCH_CANDIDATE_EVALUATION_LIMIT_DEFAULT,
                ),
            ),
            "rw_route_branch_candidate_evaluation_limit",
        ),
        rw_max_emitted_route_branches_per_group=_limit_config_value(
            _nested_config_value(
                config,
                "rapidwright_route_branch_evaluation",
                "max_emitted_route_branches_per_group",
                config.get(
                    "rw_max_emitted_route_branches_per_group",
                    RW_MAX_EMITTED_ROUTE_BRANCHES_PER_GROUP_DEFAULT,
                ),
            ),
            "rw_max_emitted_route_branches_per_group",
        ),
        rw_route_branch_diagnostic_emit_limit=_limit_config_value(
            _nested_config_value(
                config,
                "rapidwright_route_branch_evaluation",
                "diagnostic_emit_limit",
                config.get(
                    "rw_route_branch_diagnostic_emit_limit",
                    RW_ROUTE_BRANCH_DIAGNOSTIC_EMIT_LIMIT_DEFAULT,
                ),
            ),
            "rw_route_branch_diagnostic_emit_limit",
        ),
        rw_max_net_pips_for_branch_geometry=_limit_config_value(
            _nested_config_value(
                config,
                "rapidwright_route_geometry",
                "max_net_pips_for_branch_geometry",
                config.get(
                    "rw_max_net_pips_for_branch_geometry",
                    RW_MAX_NET_PIPS_FOR_BRANCH_GEOMETRY_DEFAULT,
                ),
            ),
            "rw_max_net_pips_for_branch_geometry",
        ),
        rw_max_branch_walk_pips=_limit_config_value(
            _nested_config_value(
                config,
                "rapidwright_route_geometry",
                "max_branch_walk_pips",
                config.get(
                    "rw_max_branch_walk_pips",
                    RW_MAX_BRANCH_WALK_PIPS_DEFAULT,
                ),
            ),
            "rw_max_branch_walk_pips",
        ),
        rw_hot_net_evaluation_limit=_limit_config_value(
            _nested_config_value(
                config,
                "rapidwright_fanout",
                "hot_net_evaluation_limit",
                config.get(
                    "rw_hot_net_evaluation_limit",
                    RW_HOT_NET_EVALUATION_LIMIT_DEFAULT,
                ),
            ),
            "rw_hot_net_evaluation_limit",
        ),
        rw_max_emitted_hot_nets_per_group=_limit_config_value(
            _nested_config_value(
                config,
                "rapidwright_fanout",
                "max_emitted_hot_nets_per_group",
                config.get(
                    "rw_max_emitted_hot_nets_per_group",
                    RW_MAX_EMITTED_HOT_NETS_PER_GROUP_DEFAULT,
                ),
            ),
            "rw_max_emitted_hot_nets_per_group",
        ),
        rw_max_hot_net_sink_pins=_limit_config_value(
            _nested_config_value(
                config,
                "rapidwright_fanout",
                "max_hot_net_sink_pins",
                config.get(
                    "rw_max_hot_net_sink_pins",
                    RW_MAX_HOT_NET_SINK_PINS_DEFAULT,
                ),
            ),
            "rw_max_hot_net_sink_pins",
        ),
        rw_fanout_diagnostic_emit_limit=_limit_config_value(
            _nested_config_value(
                config,
                "rapidwright_fanout",
                "diagnostic_emit_limit",
                config.get(
                    "rw_fanout_diagnostic_emit_limit",
                    RW_FANOUT_DIAGNOSTIC_EMIT_LIMIT_DEFAULT,
                ),
            ),
            "rw_fanout_diagnostic_emit_limit",
        ),
        global_fanout_top_net_limit=_limit_config_value(
            _nested_config_value(
                config,
                "rapidwright_fanout",
                "global_context_top_net_limit",
                _nested_config_value(
                    config,
                    "global_fanout_context",
                    "top_net_limit",
                    config.get(
                        "global_fanout_top_net_limit",
                        GLOBAL_FANOUT_TOP_NET_LIMIT_DEFAULT,
                    ),
                ),
            ),
            "global_fanout_top_net_limit",
        ),
        rw_route_pressure_window_width_tiles=_limit_config_value(
            _route_pressure_window_dimension(
                config,
                index=0,
                default=RW_ROUTE_PRESSURE_WINDOW_WIDTH_TILES_DEFAULT,
            ),
            "rw_route_pressure_window_width_tiles",
        ),
        rw_route_pressure_window_height_tiles=_limit_config_value(
            _route_pressure_window_dimension(
                config,
                index=1,
                default=RW_ROUTE_PRESSURE_WINDOW_HEIGHT_TILES_DEFAULT,
            ),
            "rw_route_pressure_window_height_tiles",
        ),
        rw_max_route_pressure_regions=_limit_config_value(
            _nested_config_value(
                config,
                "rapidwright_route_pressure",
                "max_route_pressure_regions",
                config.get(
                    "rw_max_route_pressure_regions",
                    RW_MAX_ROUTE_PRESSURE_REGIONS_DEFAULT,
                ),
            ),
            "rw_max_route_pressure_regions",
        ),
        rw_max_overlap_regions_per_group=_limit_config_value(
            _nested_config_value(
                config,
                "rapidwright_route_pressure",
                "max_overlap_regions_per_group",
                config.get(
                    "rw_max_overlap_regions_per_group",
                    RW_MAX_OVERLAP_REGIONS_PER_GROUP_DEFAULT,
                ),
            ),
            "rw_max_overlap_regions_per_group",
        ),
        rw_clb_headroom_expansion_tiles=_limit_config_value(
            _nested_config_value(
                config,
                "rapidwright_geometry",
                "clb_headroom_expansion_tiles",
                config.get(
                    "rw_clb_headroom_expansion_tiles",
                    RW_CLB_HEADROOM_EXPANSION_TILES_DEFAULT,
                ),
            ),
            "rw_clb_headroom_expansion_tiles",
        ),
        vivado_congestion_max_areas=_limit_config_value(
            _nested_config_value(
                config,
                "vivado_congestion",
                "max_areas",
                config.get(
                    "vivado_congestion_max_areas",
                    VIVADO_CONGESTION_MAX_AREAS_DEFAULT,
                ),
            ),
            "vivado_congestion_max_areas",
        ),
        cross_group=CrossGroupContextConfig(
            max_shared_nets=_limit_config_value(
                _nested_config_value(
                    config,
                    "cross_group",
                    "max_shared_nets",
                    config.get(
                        "cross_group_max_shared_nets",
                        CROSS_GROUP_MAX_SHARED_NETS_DEFAULT,
                    ),
                ),
                "cross_group_max_shared_nets",
            ),
            max_diagnostic_net_samples=_limit_config_value(
                _nested_config_value(
                    config,
                    "cross_group",
                    "max_diagnostic_net_samples",
                    config.get(
                        "cross_group_max_diagnostic_net_samples",
                        CROSS_GROUP_MAX_DIAGNOSTIC_NET_SAMPLES_DEFAULT,
                    ),
                ),
                "cross_group_max_diagnostic_net_samples",
            ),
        ),
        optimization_blocker_pblock_sample_limit=_limit_config_value(
            _nested_config_value(
                config,
                "optimization_blockers",
                "pblock_sample_limit",
                config.get(
                    "optimization_blocker_pblock_sample_limit",
                    OPTIMIZATION_BLOCKER_PBLOCK_SAMPLE_LIMIT_DEFAULT,
                ),
            ),
            "optimization_blocker_pblock_sample_limit",
        ),
        runtime_critical_path_count=_optional_limit_config_value(
            config.get("runtime_critical_path_count", config.get("critical_path_count")),
            "runtime_critical_path_count",
            policy_name="critical_path_count",
        ),
        high_fanout_min=int(config.get("high_fanout_min", evidence_config.high_fanout_min)),
        evidence_flags=evidence_config,
    )


def _nested_config_value(
    config: Mapping[str, Any],
    section: str,
    key: str,
    default: Any,
) -> Any:
    payload = config.get(section)
    if not isinstance(payload, Mapping):
        return default
    return payload.get(key, default)


def _route_pressure_window_dimension(
    config: Mapping[str, Any],
    *,
    index: int,
    default: int,
) -> Any:
    payload = config.get("rapidwright_route_pressure")
    if not isinstance(payload, Mapping):
        return default
    window = payload.get("window_size_tiles")
    if window is None:
        return default
    if (
        not isinstance(window, Sequence)
        or isinstance(window, (str, bytes, bytearray))
        or len(window) != 2
    ):
        raise FeatureEvidenceExtractionError(
            "rapidwright_route_pressure.window_size_tiles must be a two-item list"
        )
    return window[index]


def _mapping_value(payload: Any, key: str) -> Any:
    return payload.get(key) if isinstance(payload, Mapping) else None


def _limit_config_value(
    value: Any,
    field_name: str,
    *,
    policy_name: str | None = None,
) -> int:
    return validate_feature_extraction_limit(
        value,
        field_name,
        policy_name=policy_name,
        exception_type=FeatureEvidenceExtractionError,
    )


def _optional_limit_config_value(
    value: Any,
    field_name: str,
    *,
    policy_name: str | None = None,
) -> int | None:
    if value is None:
        return None
    return _limit_config_value(value, field_name, policy_name=policy_name)


def _optional_positive_int(
    value: Any,
    field_name: str,
    *,
    default: int | None = None,
) -> int | None:
    if value is None:
        return default
    if not isinstance(value, int) or isinstance(value, bool):
        raise FeatureEvidenceExtractionError(f"{field_name} must be a positive integer")
    parsed = int(value)
    _positive_int(parsed, field_name)
    return parsed


def _optional_bool(
    value: Any,
    field_name: str,
    *,
    default: bool,
) -> bool:
    if value is None:
        return default
    if not isinstance(value, bool):
        raise FeatureEvidenceExtractionError(f"{field_name} must be boolean")
    return value


def _positive_float_config_value(
    value: Any,
    field_name: str,
    *,
    default: float,
) -> float:
    if value is None:
        return default
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise FeatureEvidenceExtractionError(f"{field_name} must be a number")
    result = float(value)
    if not math.isfinite(result) or result <= 0.0:
        raise FeatureEvidenceExtractionError(f"{field_name} must be positive")
    return result


def _checkpoint_payload(
    checkpoint_identity: CheckpointIdentity | Mapping[str, Any],
) -> dict[str, Any]:
    if hasattr(checkpoint_identity, "to_dict"):
        payload = checkpoint_identity.to_dict()
    elif isinstance(checkpoint_identity, Mapping):
        payload = dict(checkpoint_identity)
    else:
        raise FeatureEvidenceExtractionError("checkpoint_identity must be structured")
    _non_empty_string(payload.get("sha256"), "checkpoint_identity.sha256")
    return payload


def _checkpoint_id(checkpoint: Mapping[str, Any], *, iteration: int) -> str:
    sha256 = _non_empty_string(checkpoint.get("sha256"), "checkpoint_identity.sha256")
    return f"iter_{iteration:02d}_start_{sha256[:16]}"


@contextmanager
def _timed_operation(
    operations: list[dict[str, Any]],
    operation: str,
    *,
    timeline: Any | None,
    details: Mapping[str, Any] | None = None,
):
    event_details = {
        "producer": FEATURE_EVIDENCE_PRODUCER,
        "operation": operation,
        **dict(details or {}),
    }
    _timeline_event(
        timeline,
        "feature_extraction.step.start",
        status="started",
        details=event_details,
    )
    started = time.perf_counter()
    try:
        yield
    except Exception as exc:
        duration_sec = time.perf_counter() - started
        _record_operation(
            operations,
            operation,
            status="failed",
            duration_sec=duration_sec,
            error=exc,
        )
        _timeline_event(
            timeline,
            "feature_extraction.step.end",
            status="failed",
            duration_sec=duration_sec,
            details=event_details,
            error=exc,
            traceback_text=traceback.format_exc(),
        )
        raise
    duration_sec = time.perf_counter() - started
    _record_operation(
        operations,
        operation,
        status="ok",
        duration_sec=duration_sec,
    )
    _timeline_event(
        timeline,
        "feature_extraction.step.end",
        duration_sec=duration_sec,
        details=event_details,
    )


def _timeline_event(
    timeline: Any | None,
    event_type: str,
    *,
    status: str = "succeeded",
    duration_sec: float | None = None,
    details: Mapping[str, Any] | None = None,
    error: BaseException | None = None,
    traceback_text: str | None = None,
) -> None:
    if timeline is None:
        return
    event = getattr(timeline, "event", None)
    if not callable(event):
        return
    event(
        event_type,
        status=status,
        duration_sec=duration_sec,
        details=dict(details or {}),
        error=error,
        traceback_text=traceback_text,
    )


def _record_operation(
    operations: list[dict[str, Any]],
    operation: str,
    *,
    status: str = "ok",
    duration_sec: float | None = None,
    error: BaseException | None = None,
) -> None:
    record: dict[str, Any] = {
        "producer": FEATURE_EVIDENCE_PRODUCER,
        "operation": operation,
        "status": status,
    }
    if duration_sec is not None:
        record["duration_sec"] = round(duration_sec, 6)
    if error is not None:
        record["error"] = f"{error.__class__.__name__}: {error}"
    operations.append(record)


def _candidate_group_count(snapshot: Mapping[str, Any]) -> int:
    groups = snapshot.get("candidate_path_groups", [])
    return len(groups) if isinstance(groups, list) else 0


def _candidate_group_ids(snapshot: Mapping[str, Any]) -> list[str]:
    groups = snapshot.get("candidate_path_groups", [])
    if not isinstance(groups, list):
        return []
    result: list[str] = []
    for group in groups:
        if isinstance(group, Mapping) and isinstance(group.get("candidate_group_id"), str):
            result.append(group["candidate_group_id"])
    return result


def _validate_evidence_bundle(
    global_context_payload: Mapping[str, Any],
    candidate_snapshot: Mapping[str, Any],
) -> None:
    if global_context_payload.get("schema_version") != contracts.GLOBAL_CONTEXT_SCHEMA_VERSION:
        raise FeatureEvidenceExtractionError("global_context schema_version mismatch")
    _validate_feature_extraction_limits_payload(global_context_payload)
    route_pressure_summary = global_context_payload.get(
        "rapidwright_routing_pressure_summary"
    )
    if not isinstance(route_pressure_summary, Mapping):
        raise FeatureEvidenceExtractionError(
            "global_context.rapidwright_routing_pressure_summary missing"
        )
    for field_name in (
        "source",
        "definition",
        "scope",
        "route_pressure_mode",
        "status",
        "cache_status",
        "cache_lookup_status",
    ):
        if not isinstance(route_pressure_summary.get(field_name), str) or not str(
            route_pressure_summary.get(field_name)
        ).strip():
            raise FeatureEvidenceExtractionError(
                "global_context.rapidwright_routing_pressure_summary."
                f"{field_name} missing"
            )
    for field_name in ("computed", "cache_reused"):
        if not isinstance(route_pressure_summary.get(field_name), bool):
            raise FeatureEvidenceExtractionError(
                "global_context.rapidwright_routing_pressure_summary."
                f"{field_name} must be boolean"
            )
    if not isinstance(route_pressure_summary.get("cache_key"), Mapping):
        raise FeatureEvidenceExtractionError(
            "global_context.rapidwright_routing_pressure_summary.cache_key missing"
        )
    if (
        candidate_snapshot.get("schema_version")
        != contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION
    ):
        raise FeatureEvidenceExtractionError(
            "candidate_path_group_snapshot schema_version mismatch"
        )
    groups = candidate_snapshot.get("candidate_path_groups")
    if not isinstance(groups, list):
        raise FeatureEvidenceExtractionError("candidate_path_groups must be a list")
    current_group_id = candidate_snapshot.get("current_most_critical_group_id")
    if groups:
        group_ids = _candidate_group_ids(candidate_snapshot)
        if not isinstance(current_group_id, str) or current_group_id not in group_ids:
            raise FeatureEvidenceExtractionError(
                "current_most_critical_group_id does not name an emitted group"
            )
    cross_group_context = candidate_snapshot.get("cross_group_context")
    if not isinstance(cross_group_context, Mapping):
        raise FeatureEvidenceExtractionError("cross_group_context must be present")
    if groups and cross_group_context.get("reference_group_id") != current_group_id:
        raise FeatureEvidenceExtractionError(
            "cross_group_context.reference_group_id mismatch"
        )
    for index, group in enumerate(groups):
        if not isinstance(group, Mapping):
            raise FeatureEvidenceExtractionError(
                f"candidate_path_groups[{index}] must be an object"
            )
        _validate_final_candidate_group_shape(group, index)
        flags = group.get("derived_evidence_flags")
        if not isinstance(flags, Mapping):
            raise FeatureEvidenceExtractionError(
                f"candidate_path_groups[{index}].derived_evidence_flags missing"
            )
        for flag_name in (
            "route_dominated_by_delay_split",
            "detour_supported_by_branch_geometry",
            "congestion_overlap_present",
            "high_fanout_branch_present",
            "logic_depth_extreme_relative_to_sample",
            "hold_margin_available_for_selector",
        ):
            if not isinstance(flags.get(flag_name), bool):
                raise FeatureEvidenceExtractionError(
                    f"{group.get('candidate_group_id', index)}.{flag_name} "
                    "must be boolean"
                )
    _validate_finite_json(global_context_payload)
    _validate_finite_json(candidate_snapshot)


def _validate_final_candidate_group_shape(
    group: Mapping[str, Any],
    index: int,
) -> None:
    prefix = f"candidate_path_groups[{index}]"
    for field_name in (
        "geometry",
        "fanout",
        "congestion_and_pressure_overlap",
        "blockers",
    ):
        if not isinstance(group.get(field_name), Mapping):
            raise FeatureEvidenceExtractionError(f"{prefix}.{field_name} missing")
    route_branches = group.get("route_branches")
    if not isinstance(route_branches, Sequence) or isinstance(
        route_branches,
        (str, bytes, bytearray),
    ):
        raise FeatureEvidenceExtractionError(f"{prefix}.route_branches missing")
    route_branch_geometry_fallbacks = group.get("route_branch_geometry_fallbacks")
    if not isinstance(route_branch_geometry_fallbacks, Sequence) or isinstance(
        route_branch_geometry_fallbacks,
        (str, bytes, bytearray),
    ):
        raise FeatureEvidenceExtractionError(
            f"{prefix}.route_branch_geometry_fallbacks missing"
        )
    route_branch_summary = group.get("route_branch_summary")
    if not isinstance(route_branch_summary, Mapping):
        raise FeatureEvidenceExtractionError(f"{prefix}.route_branch_summary missing")
    for field_name in (
        "candidate_branch_count",
        "candidate_evaluation_limit",
        "candidate_evaluation_count",
        "candidate_omitted_before_evaluation_count",
        "computed_branch_count",
        "emitted_branch_count",
        "computed_branch_omitted_by_emit_cap_count",
        "max_net_pips_for_branch_geometry",
        "max_branch_walk_pips",
        "full_route_geometry_branch_count",
        "partial_route_geometry_branch_count",
        "net_pip_limited_branch_count",
        "branch_walk_limited_branch_count",
        "route_geometry_unavailable_branch_count",
        "diagnostic_count",
        "diagnostic_emit_limit",
        "diagnostics_omitted_by_cap_count",
        "max_emitted_branches",
    ):
        value = route_branch_summary.get(field_name)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise FeatureEvidenceExtractionError(
                f"{prefix}.route_branch_summary.{field_name} invalid"
            )
    if route_branch_summary["candidate_evaluation_limit"] <= 0:
        raise FeatureEvidenceExtractionError(
            f"{prefix}.route_branch_summary.candidate_evaluation_limit must be positive"
        )
    if route_branch_summary["max_emitted_branches"] <= 0:
        raise FeatureEvidenceExtractionError(
            f"{prefix}.route_branch_summary.max_emitted_branches must be positive"
        )
    if route_branch_summary["diagnostic_emit_limit"] <= 0:
        raise FeatureEvidenceExtractionError(
            f"{prefix}.route_branch_summary.diagnostic_emit_limit must be positive"
        )
    if (
        route_branch_summary["candidate_evaluation_count"]
        > route_branch_summary["candidate_evaluation_limit"]
    ):
        raise FeatureEvidenceExtractionError(
            f"{prefix}.route_branch_summary.candidate_evaluation_count exceeds limit"
        )
    if route_branch_summary["max_net_pips_for_branch_geometry"] <= 0:
        raise FeatureEvidenceExtractionError(
            f"{prefix}.route_branch_summary.max_net_pips_for_branch_geometry "
            "must be positive"
        )
    if route_branch_summary["max_branch_walk_pips"] <= 0:
        raise FeatureEvidenceExtractionError(
            f"{prefix}.route_branch_summary.max_branch_walk_pips must be positive"
        )
    if route_branch_summary["emitted_branch_count"] != len(route_branches):
        raise FeatureEvidenceExtractionError(
            f"{prefix}.route_branch_summary.emitted_branch_count mismatch"
        )
    if (
        route_branch_summary["partial_route_geometry_branch_count"]
        != len(route_branch_geometry_fallbacks)
    ):
        raise FeatureEvidenceExtractionError(
            f"{prefix}.route_branch_summary.partial_route_geometry_branch_count "
            "mismatch"
        )
    for field_name in ("evaluation_limited", "route_geometry_limited", "source_limited"):
        if not isinstance(route_branch_summary.get(field_name), bool):
            raise FeatureEvidenceExtractionError(
                f"{prefix}.route_branch_summary.{field_name} must be boolean"
            )
    selector = group.get("selector")
    if not isinstance(selector, Mapping):
        raise FeatureEvidenceExtractionError(f"{prefix}.selector missing")
    evidence_limits = group.get("evidence_limits")
    if not isinstance(evidence_limits, Mapping):
        raise FeatureEvidenceExtractionError(f"{prefix}.evidence_limits missing")
    if evidence_limits.get("source") != "Vivado timing path export":
        raise FeatureEvidenceExtractionError(f"{prefix}.evidence_limits.source mismatch")
    if not isinstance(evidence_limits.get("source_limited"), bool):
        raise FeatureEvidenceExtractionError(
            f"{prefix}.evidence_limits.source_limited must be boolean"
        )
    branch_extraction = evidence_limits.get("branch_extraction")
    if not isinstance(branch_extraction, Mapping):
        raise FeatureEvidenceExtractionError(
            f"{prefix}.evidence_limits.branch_extraction missing"
        )
    if branch_extraction.get("source") != "Vivado timing path adjacent pin pairs":
        raise FeatureEvidenceExtractionError(
            f"{prefix}.evidence_limits.branch_extraction.source mismatch"
        )
    if not isinstance(branch_extraction.get("source_limited"), bool):
        raise FeatureEvidenceExtractionError(
            f"{prefix}.evidence_limits.branch_extraction.source_limited must be boolean"
        )
    mapping_payload_limits = evidence_limits.get("mapping_payload_limits")
    if not isinstance(mapping_payload_limits, Mapping):
        raise FeatureEvidenceExtractionError(
            f"{prefix}.evidence_limits.mapping_payload_limits missing"
        )
    if (
        mapping_payload_limits.get("source")
        != "fpl26_agent.features.rapidwright_mapping"
    ):
        raise FeatureEvidenceExtractionError(
            f"{prefix}.evidence_limits.mapping_payload_limits.source mismatch"
        )
    for field_name in ("payload_limited", "source_limited"):
        if not isinstance(mapping_payload_limits.get(field_name), bool):
            raise FeatureEvidenceExtractionError(
                f"{prefix}.evidence_limits.mapping_payload_limits.{field_name} "
                "must be boolean"
            )
    route_branch_evaluation_limits = evidence_limits.get(
        "route_branch_evaluation_limits"
    )
    if not isinstance(route_branch_evaluation_limits, Mapping):
        raise FeatureEvidenceExtractionError(
            f"{prefix}.evidence_limits.route_branch_evaluation_limits missing"
        )
    if route_branch_evaluation_limits != route_branch_summary:
        raise FeatureEvidenceExtractionError(
            f"{prefix}.evidence_limits.route_branch_evaluation_limits mismatch"
        )
    route_geometry_limits = evidence_limits.get("route_geometry_limits")
    if not isinstance(route_geometry_limits, Mapping):
        raise FeatureEvidenceExtractionError(
            f"{prefix}.evidence_limits.route_geometry_limits missing"
        )
    if route_geometry_limits.get("source") != "RapidWright route branch geometry":
        raise FeatureEvidenceExtractionError(
            f"{prefix}.evidence_limits.route_geometry_limits.source mismatch"
        )
    for field_name in (
        "route_geometry_limited",
        "source_limited",
    ):
        if not isinstance(route_geometry_limits.get(field_name), bool):
            raise FeatureEvidenceExtractionError(
                f"{prefix}.evidence_limits.route_geometry_limits.{field_name} "
                "must be boolean"
            )
    if route_geometry_limits.get("route_geometry_limited") is not route_branch_summary.get(
        "route_geometry_limited"
    ):
        raise FeatureEvidenceExtractionError(
            f"{prefix}.evidence_limits.route_geometry_limits limited mismatch"
        )
    if not isinstance(
        evidence_limits.get("rapidwright_route_geometry_limited"),
        bool,
    ):
        raise FeatureEvidenceExtractionError(
            f"{prefix}.evidence_limits.rapidwright_route_geometry_limited "
            "must be boolean"
        )
    if not isinstance(
        evidence_limits.get("rapidwright_route_branch_evaluation_limited"),
        bool,
    ):
        raise FeatureEvidenceExtractionError(
            f"{prefix}.evidence_limits.rapidwright_route_branch_evaluation_limited "
            "must be boolean"
        )
    fanout = group.get("fanout")
    if not isinstance(fanout, Mapping):
        raise FeatureEvidenceExtractionError(f"{prefix}.fanout missing")
    fanout_limits = evidence_limits.get("fanout_limits")
    if not isinstance(fanout_limits, Mapping):
        raise FeatureEvidenceExtractionError(
            f"{prefix}.evidence_limits.fanout_limits missing"
        )
    if fanout_limits.get("source") != "RapidWright hot-net fanout sink scans":
        raise FeatureEvidenceExtractionError(
            f"{prefix}.evidence_limits.fanout_limits.source mismatch"
        )
    for field_name in (
        "hot_net_evaluation_limit",
        "max_emitted_hot_nets",
        "max_sink_pins_per_hot_net",
        "hot_net_candidates_count",
        "hot_net_evaluation_count",
        "hot_net_omitted_before_sink_scan_count",
        "sink_scan_exact_hot_net_count",
        "sink_scan_sampled_hot_net_count",
        "sink_scan_skipped_hot_net_count",
        "sink_scan_unavailable_hot_net_count",
        "diagnostic_emit_limit",
        "diagnostics_omitted_by_cap_count",
    ):
        value = fanout_limits.get(field_name)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise FeatureEvidenceExtractionError(
                f"{prefix}.evidence_limits.fanout_limits.{field_name} invalid"
            )
    if fanout_limits["hot_net_evaluation_limit"] <= 0:
        raise FeatureEvidenceExtractionError(
            f"{prefix}.evidence_limits.fanout_limits.hot_net_evaluation_limit "
            "must be positive"
        )
    if fanout_limits["max_emitted_hot_nets"] <= 0:
        raise FeatureEvidenceExtractionError(
            f"{prefix}.evidence_limits.fanout_limits.max_emitted_hot_nets "
            "must be positive"
        )
    if fanout_limits["max_sink_pins_per_hot_net"] <= 0:
        raise FeatureEvidenceExtractionError(
            f"{prefix}.evidence_limits.fanout_limits.max_sink_pins_per_hot_net "
            "must be positive"
        )
    if fanout_limits["diagnostic_emit_limit"] <= 0:
        raise FeatureEvidenceExtractionError(
            f"{prefix}.evidence_limits.fanout_limits.diagnostic_emit_limit "
            "must be positive"
        )
    for field_name in ("evaluation_limited", "sink_scan_limited", "source_limited"):
        if not isinstance(fanout_limits.get(field_name), bool):
            raise FeatureEvidenceExtractionError(
                f"{prefix}.evidence_limits.fanout_limits.{field_name} must be boolean"
            )
        if fanout_limits.get(field_name) is not fanout.get(field_name):
            raise FeatureEvidenceExtractionError(
                f"{prefix}.evidence_limits.fanout_limits.{field_name} mismatch"
            )
    if not isinstance(evidence_limits.get("rapidwright_fanout_limited"), bool):
        raise FeatureEvidenceExtractionError(
            f"{prefix}.evidence_limits.rapidwright_fanout_limited must be boolean"
        )
    route_pressure_context = evidence_limits.get("route_pressure_context")
    if not isinstance(route_pressure_context, Mapping):
        raise FeatureEvidenceExtractionError(
            f"{prefix}.evidence_limits.route_pressure_context missing"
        )
    for field_name in (
        "source",
        "definition",
        "scope",
        "route_pressure_mode",
        "status",
        "cache_status",
        "cache_lookup_status",
    ):
        if not isinstance(route_pressure_context.get(field_name), str) or not str(
            route_pressure_context.get(field_name)
        ).strip():
            raise FeatureEvidenceExtractionError(
                f"{prefix}.evidence_limits.route_pressure_context.{field_name} "
                "missing"
            )
    for field_name in ("computed", "cache_reused"):
        if not isinstance(route_pressure_context.get(field_name), bool):
            raise FeatureEvidenceExtractionError(
                f"{prefix}.evidence_limits.route_pressure_context.{field_name} "
                "must be boolean"
            )
    if not isinstance(
        evidence_limits.get("rapidwright_route_pressure_cache_reused"),
        bool,
    ):
        raise FeatureEvidenceExtractionError(
            f"{prefix}.evidence_limits.rapidwright_route_pressure_cache_reused "
            "must be boolean"
        )
    overlap = group.get("congestion_and_pressure_overlap")
    rapidwright_pressure = (
        overlap.get("rapidwright_pressure") if isinstance(overlap, Mapping) else None
    )
    if not isinstance(rapidwright_pressure, Mapping):
        raise FeatureEvidenceExtractionError(
            f"{prefix}.congestion_and_pressure_overlap.rapidwright_pressure missing"
        )
    for field_name in (
        "scope",
        "route_pressure_mode",
        "route_pressure_cache_status",
        "route_pressure_cache_lookup_status",
    ):
        if not isinstance(rapidwright_pressure.get(field_name), str) or not str(
            rapidwright_pressure.get(field_name)
        ).strip():
            raise FeatureEvidenceExtractionError(
                f"{prefix}.congestion_and_pressure_overlap.rapidwright_pressure."
                f"{field_name} missing"
            )
    if not isinstance(
        rapidwright_pressure.get("route_pressure_cache_reused"),
        bool,
    ):
        raise FeatureEvidenceExtractionError(
            f"{prefix}.congestion_and_pressure_overlap.rapidwright_pressure."
            "route_pressure_cache_reused must be boolean"
        )
    path_group_validation = selector.get("path_group_validation")
    if not isinstance(path_group_validation, Mapping):
        raise FeatureEvidenceExtractionError(
            f"{prefix}.selector.path_group_validation missing"
        )
    status = path_group_validation.get("status")
    generated_tcl = selector.get("generated_group_path_tcl")
    validation_ready = (
        status == "ok"
        and path_group_validation.get("created") is True
        and path_group_validation.get("report_timing_group_succeeded") is True
        and isinstance(path_group_validation.get("report_timing_path_count"), int)
        and not isinstance(
            path_group_validation.get("report_timing_path_count"),
            bool,
        )
        and path_group_validation.get("report_timing_path_count") > 0
        and path_group_validation.get("cleanup_succeeded") is True
    )
    if validation_ready:
        if not isinstance(generated_tcl, str) or not generated_tcl.strip():
            raise FeatureEvidenceExtractionError(
                f"{prefix}.selector.generated_group_path_tcl missing"
            )
    elif generated_tcl is not None:
        raise FeatureEvidenceExtractionError(
            f"{prefix}.selector.generated_group_path_tcl must be null when "
            "path-group validation is not ready"
        )


def _validate_feature_extraction_limits_payload(
    global_context_payload: Mapping[str, Any],
) -> None:
    analysis_scope = global_context_payload.get("analysis_scope")
    if not isinstance(analysis_scope, Mapping):
        raise FeatureEvidenceExtractionError("global_context.analysis_scope missing")
    limits_payload = analysis_scope.get("feature_extraction_limits")
    if not isinstance(limits_payload, Mapping):
        raise FeatureEvidenceExtractionError(
            "global_context.analysis_scope.feature_extraction_limits missing"
        )
    if limits_payload.get("status") != "within_hard_limits":
        raise FeatureEvidenceExtractionError(
            "feature_extraction_limits.status must be within_hard_limits"
        )
    limits = limits_payload.get("limits")
    if not isinstance(limits, Mapping):
        raise FeatureEvidenceExtractionError("feature_extraction_limits.limits missing")
    required = (
        "max_paths",
        "nworst",
        "top_k_candidate_groups",
        "selector_validation_max_paths",
        "selector_validation_nworst",
        "path_group_validation_max_paths",
        "path_group_validation_nworst",
        "timing_path_max_ordered_pins",
        "timing_path_max_ordered_cells",
        "timing_path_max_branch_records",
        "timing_path_branch_pair_scan_limit",
        "timing_path_segment_fallback_limit",
        "rw_mapping_max_representative_paths_per_group",
        "rw_mapping_max_ordered_pins_per_group",
        "rw_mapping_max_ordered_cells_per_group",
        "rw_mapping_max_ordered_nets_per_group",
        "rw_mapping_max_route_branch_observations_per_group",
        "rw_route_branch_candidate_evaluation_limit",
        "rw_max_emitted_route_branches_per_group",
        "rw_route_branch_diagnostic_emit_limit",
        "rw_max_net_pips_for_branch_geometry",
        "rw_max_branch_walk_pips",
        "rw_hot_net_evaluation_limit",
        "rw_max_emitted_hot_nets_per_group",
        "rw_max_hot_net_sink_pins",
        "rw_fanout_diagnostic_emit_limit",
        "global_fanout_top_net_limit",
        "rw_route_pressure_window_width_tiles",
        "rw_route_pressure_window_height_tiles",
        "rw_max_route_pressure_regions",
        "rw_max_overlap_regions_per_group",
        "rw_clb_headroom_expansion_tiles",
        "vivado_congestion_max_areas",
        "cross_group_max_shared_nets",
        "cross_group_max_diagnostic_net_samples",
        "optimization_blocker_pblock_sample_limit",
        "derived_evidence_flag_trigger_sample_limit",
        "runtime_critical_path_count",
    )
    for field_name in required:
        entry = limits.get(field_name)
        if not isinstance(entry, Mapping):
            raise FeatureEvidenceExtractionError(
                f"feature_extraction_limits.{field_name} missing"
            )
        hard_max = entry.get("hard_max")
        if not isinstance(hard_max, int) or isinstance(hard_max, bool) or hard_max < 1:
            raise FeatureEvidenceExtractionError(
                f"feature_extraction_limits.{field_name}.hard_max invalid"
            )
        if entry.get("clamped") is not False:
            raise FeatureEvidenceExtractionError(
                f"feature_extraction_limits.{field_name}.clamped must be false"
            )
        requested = entry.get("requested")
        effective = entry.get("effective")
        if requested is None or effective is None:
            if entry.get("status") != "not_applicable":
                raise FeatureEvidenceExtractionError(
                    f"feature_extraction_limits.{field_name} null values require "
                    "not_applicable status"
                )
            continue
        if not isinstance(requested, int) or isinstance(requested, bool):
            raise FeatureEvidenceExtractionError(
                f"feature_extraction_limits.{field_name}.requested invalid"
            )
        if effective != requested:
            raise FeatureEvidenceExtractionError(
                f"feature_extraction_limits.{field_name} silently changed value"
            )
        if effective > hard_max:
            raise FeatureEvidenceExtractionError(
                f"feature_extraction_limits.{field_name}.effective exceeds hard_max"
            )


def _copy_json_like(value: Any) -> Any:
    return deepcopy(value)


def _non_empty_string(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise FeatureEvidenceExtractionError(f"{field_name} must be a non-empty string")
    return value.strip()


def _positive_int(value: Any, field_name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise FeatureEvidenceExtractionError(f"{field_name} must be a positive integer")
    return value


def _non_negative_int(value: Any, field_name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise FeatureEvidenceExtractionError(
            f"{field_name} must be a non-negative integer"
        )
    return value


def _validate_finite_json(value: Any) -> None:
    if isinstance(value, float):
        if not math.isfinite(value):
            raise FeatureEvidenceExtractionError("feature evidence contains non-finite number")
        return
    if isinstance(value, Mapping):
        for child in value.values():
            _validate_finite_json(child)
        return
    if isinstance(value, Sequence) and not isinstance(
        value,
        (str, bytes, bytearray),
    ):
        for child in value:
            _validate_finite_json(child)
