from __future__ import annotations

from collections.abc import Mapping, Sequence
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass, field
import math
import time
import traceback
from typing import Any

from fpl26_agent.config import FeatureExtractionConfig, PolicyThresholds
from fpl26_agent.diagnostics.policy import RunDiagnosticsPolicy
from fpl26_agent.feature_extraction_limits import (
    feature_extraction_limits_metadata,
    validate_feature_extraction_limit,
)
from fpl26_agent.features import contracts
from fpl26_agent.features.artifacts.writer import build_production_feature_artifacts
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
from fpl26_agent.features.llm_matrix import build_llm_feature_matrix
from fpl26_agent.features.path_groups.anchor_resolution import (
    PATH_GROUP_OVERLAP_INDEX_DIAGNOSTICS_SCHEMA,
    PathGroupBranchAnchorResolution,
    build_lazy_path_groups_with_anchor_resolution,
    build_resource_overlap_index,
)
from fpl26_agent.features.path_group_branch_extraction import (
    PATH_GROUP_BRANCH_EXTRACTION_SCHEMA,
    PathGroupBranchExtractionReport,
)
from fpl26_agent.features.path_group_creation import (
    GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
    GROUP_KIND_EXACT_SEED_BOUNDARY,
    MAX_GROUP_WIDTH,
    N_GROUPS,
    PATH_GROUP_GENERATED_SPECS_SCHEMA,
    PathGroupBranchClustering,
)
from fpl26_agent.features.path_groups.branch_extraction import (
    extract_path_group_branches,
)
from fpl26_agent.features.path_groups.generated_tcl import (
    render_generated_path_groups_tcl,
)
from fpl26_agent.features.path_group_emit_through_resolution import (
    PATH_GROUP_EMIT_THROUGH_RESOLUTION_SCHEMA,
    PathGroupEmitThroughResolutionExport,
    finalize_path_group_emit_throughs,
)
from fpl26_agent.features.rapidwright_mapping import (
    PATH_GROUP_PREDICATE_MAPPING_PAYLOAD_SCHEMA,
    RAPIDWRIGHT_ENRICHMENT_SCHEMA,
    RAPIDWRIGHT_MAPPING_REPORT_SCHEMA,
    RAPIDWRIGHT_MAPPING_REPORT_SOURCE,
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
    build_path_group_predicate_mapping_payload,
    validate_path_group_predicate_enrichment_report,
)
from fpl26_agent.features.vivado_path_groups import (
    GENERATED_PATH_GROUP_COMMANDS_SCHEMA,
    GeneratedPathGroupTclExport,
)
from fpl26_agent.features.vivado_hold_risk import (
    GroupHoldRiskPredicate,
    query_group_hold_risk,
)
from fpl26_agent.features.vivado_timing import (
    PATH_GROUP_SEED_POOL_EXPORT_SCHEMA,
    PATH_GROUP_SEED_POOL_FALLBACK_NWORST_DEFAULT,
    PATH_GROUP_SEED_POOL_FALLBACK_SIZE_DEFAULT,
    PATH_GROUP_SEED_POOL_MODE,
    PATH_GROUP_SEED_POOL_NWORST_DEFAULT,
    PATH_GROUP_SEED_POOL_SIZE_DEFAULT,
    PATH_GROUP_SEED_POOL_UNIQUE_PROBE_TIMEOUT_SEC_DEFAULT,
    SEED_POOL_STRATEGY_FALLBACK,
    SEED_POOL_STRATEGY_NONUNIQUE,
    SEED_POOL_STRATEGY_UNIQUE,
    SEED_POOL_STRATEGY_UNIQUE_PROBE,
    TIMING_PATH_MAX_ORDERED_PINS_DEFAULT,
    SeedPoolQueryStrategyState,
    VivadoPathGroupSeedPoolExport,
    VivadoTimingTruthSnapshot,
    export_timing_truth_snapshot,
)
from fpl26_agent.sessions.vivado_session import VivadoTclTimeoutError
from fpl26_agent.types import CheckpointIdentity


FEATURE_EVIDENCE_SNAPSHOT_SCHEMA_VERSION = "llm_physopt_feature_snapshot_v2"
FEATURE_EVIDENCE_PRODUCER = "fpl26_agent.features.extraction"
GLOBAL_FANOUT_TOP_NET_LIMIT_DEFAULT = 64
RW_STRUCTURE_CELL_CATEGORIES = (
    "lut",
    "ff",
    "carry",
    "dsp",
    "bram",
    "uram",
    "srl",
    "muxf",
    "other",
)
RW_STRUCTURE_HARD_BLOCK_CATEGORIES = ("dsp", "bram", "uram")


class FeatureEvidenceExtractionError(RuntimeError):
    """Raised when the production evidence extractor violates its contracts."""


@dataclass(frozen=True)
class FeatureEvidenceExtractionConfig:
    max_paths: int = 200
    nworst: int = 20
    top_k_candidate_groups: int = 8
    path_group_seed_pool_size: int = PATH_GROUP_SEED_POOL_SIZE_DEFAULT
    path_group_seed_pool_nworst: int = PATH_GROUP_SEED_POOL_NWORST_DEFAULT
    path_group_seed_pool_unique_pins: bool = True
    path_group_seed_pool_unique_probe_timeout_sec: int = (
        PATH_GROUP_SEED_POOL_UNIQUE_PROBE_TIMEOUT_SEC_DEFAULT
    )
    path_group_seed_pool_fallback_size: int = PATH_GROUP_SEED_POOL_FALLBACK_SIZE_DEFAULT
    path_group_seed_pool_fallback_nworst: int = (
        PATH_GROUP_SEED_POOL_FALLBACK_NWORST_DEFAULT
    )
    timing_path_max_ordered_pins: int = TIMING_PATH_MAX_ORDERED_PINS_DEFAULT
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
    cross_group: CrossGroupContextConfig = field(default_factory=CrossGroupContextConfig)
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
            self.path_group_seed_pool_size,
            "path_group_seed_pool_size",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.path_group_seed_pool_nworst,
            "path_group_seed_pool_nworst",
            exception_type=FeatureEvidenceExtractionError,
        )
        if not isinstance(self.path_group_seed_pool_unique_pins, bool):
            raise FeatureEvidenceExtractionError(
                "path_group_seed_pool_unique_pins must be boolean"
            )
        validate_feature_extraction_limit(
            self.path_group_seed_pool_fallback_size,
            "path_group_seed_pool_fallback_size",
            exception_type=FeatureEvidenceExtractionError,
        )
        validate_feature_extraction_limit(
            self.path_group_seed_pool_fallback_nworst,
            "path_group_seed_pool_fallback_nworst",
            exception_type=FeatureEvidenceExtractionError,
        )
        if (
            not isinstance(self.path_group_seed_pool_unique_probe_timeout_sec, int)
            or isinstance(self.path_group_seed_pool_unique_probe_timeout_sec, bool)
            or self.path_group_seed_pool_unique_probe_timeout_sec <= 0
        ):
            raise FeatureEvidenceExtractionError(
                "path_group_seed_pool_unique_probe_timeout_sec must be positive"
            )
        validate_feature_extraction_limit(
            self.timing_path_max_ordered_pins,
            "timing_path_max_ordered_pins",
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
            path_group_seed_pool_size=getattr(
                feature_extraction,
                "path_group_seed_pool_size",
                PATH_GROUP_SEED_POOL_SIZE_DEFAULT,
            ),
            path_group_seed_pool_nworst=getattr(
                feature_extraction,
                "path_group_seed_pool_nworst",
                PATH_GROUP_SEED_POOL_NWORST_DEFAULT,
            ),
            path_group_seed_pool_unique_pins=getattr(
                feature_extraction,
                "path_group_seed_pool_unique_pins",
                True,
            ),
            path_group_seed_pool_unique_probe_timeout_sec=getattr(
                feature_extraction,
                "path_group_seed_pool_unique_probe_timeout_sec",
                PATH_GROUP_SEED_POOL_UNIQUE_PROBE_TIMEOUT_SEC_DEFAULT,
            ),
            path_group_seed_pool_fallback_size=getattr(
                feature_extraction,
                "path_group_seed_pool_fallback_size",
                PATH_GROUP_SEED_POOL_FALLBACK_SIZE_DEFAULT,
            ),
            path_group_seed_pool_fallback_nworst=getattr(
                feature_extraction,
                "path_group_seed_pool_fallback_nworst",
                PATH_GROUP_SEED_POOL_FALLBACK_NWORST_DEFAULT,
            ),
            timing_path_max_ordered_pins=feature_extraction.timing_path_max_ordered_pins,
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
            cross_group=CrossGroupContextConfig(
                max_shared_nets=feature_extraction.cross_group_max_shared_nets,
                max_diagnostic_net_samples=(
                    feature_extraction.cross_group_max_diagnostic_net_samples
                ),
            ),
            runtime_critical_path_count=max_paths,
            high_fanout_min=feature_extraction.high_fanout_min,
            evidence_flags=EvidenceFlagConfig(
                net_delay_percent_min=(
                    thresholds.routing_dominated_net_delay_fraction_min * 100.0
                ),
                detour_ratio_min=thresholds.detour_ratio_min,
                high_fanout_min=feature_extraction.high_fanout_min,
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
            "path_group_seed_pool": {
                "size": int(self.path_group_seed_pool_size),
                "nworst": int(self.path_group_seed_pool_nworst),
                "unique_pins": self.path_group_seed_pool_unique_pins,
                "unique_probe_timeout_sec": int(
                    self.path_group_seed_pool_unique_probe_timeout_sec
                ),
                "fallback": {
                    "size": int(self.path_group_seed_pool_fallback_size),
                    "nworst": int(self.path_group_seed_pool_fallback_nworst),
                    "unique_pins": False,
                },
            },
            "timing_path_object_export": {
                "max_ordered_pins": int(self.timing_path_max_ordered_pins),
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
            "cross_group": self.cross_group.to_dict(),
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
                "path_group_seed_pool_size": self.path_group_seed_pool_size,
                "path_group_seed_pool_nworst": self.path_group_seed_pool_nworst,
                "path_group_seed_pool_fallback_size": (
                    self.path_group_seed_pool_fallback_size
                ),
                "path_group_seed_pool_fallback_nworst": (
                    self.path_group_seed_pool_fallback_nworst
                ),
                "timing_path_max_ordered_pins": self.timing_path_max_ordered_pins,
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
                "rw_max_overlap_regions_per_group": (
                    self.rw_max_overlap_regions_per_group
                ),
                "rw_clb_headroom_expansion_tiles": (
                    self.rw_clb_headroom_expansion_tiles
                ),
                "cross_group_max_shared_nets": self.cross_group.max_shared_nets,
                "cross_group_max_diagnostic_net_samples": (
                    self.cross_group.max_diagnostic_net_samples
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


@dataclass(frozen=True)
class FeatureEvidenceExtractionResult:
    feature_snapshot: EvidenceFeatureSnapshot
    artifacts: Mapping[str, Any]
    timing_truth_snapshot: VivadoTimingTruthSnapshot
    path_group_seed_pool_export: VivadoPathGroupSeedPoolExport
    path_group_branch_extraction_report: PathGroupBranchExtractionReport
    path_group_overlap_index_diagnostics: PathGroupBranchAnchorResolution
    path_group_clustering: PathGroupBranchClustering
    path_group_generated_commands: GeneratedPathGroupTclExport
    path_group_emit_through_resolution: PathGroupEmitThroughResolutionExport
    path_group_seed_clustering_checkpoint: Mapping[str, Any]
    path_group_predicate_mapping_payload: Mapping[str, Any]
    rapidwright_mapping_report: Mapping[str, Any]
    rapidwright_enrichment_report: Mapping[str, Any]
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
    timeline: Any | None = None,
    seed_pool_strategy_state: SeedPoolQueryStrategyState | None = None,
    diagnostics_policy: RunDiagnosticsPolicy | None = None,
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
    feature_warnings: list[dict[str, Any]] = []

    def timed_operation(operation: str, details: Mapping[str, Any] | None = None):
        return _timed_operation(
            operations,
            operation,
            timeline=timeline,
            details=details,
        )

    with timed_operation(
        "export_timing_truth_snapshot",
        {
            "target_clock": target_clock,
            "seed_pool_size": extraction_config.path_group_seed_pool_size,
            "seed_pool_nworst": extraction_config.path_group_seed_pool_nworst,
            "seed_pool_unique_pins": extraction_config.path_group_seed_pool_unique_pins,
        },
    ):
        timing_truth_snapshot = _export_timing_truth_snapshot_with_strategy(
            vivado_session,
            target_clock,
            checkpoint=checkpoint,
            extraction_config=extraction_config,
            seed_pool_strategy_state=seed_pool_strategy_state,
            timeline=timeline,
            seed_pool_size=extraction_config.path_group_seed_pool_size,
            seed_pool_nworst=extraction_config.path_group_seed_pool_nworst,
            timing_path_max_ordered_pins=extraction_config.timing_path_max_ordered_pins,
        )
        seed_pool_export = timing_truth_snapshot.to_seed_pool_export()

    with timed_operation(
        "extract_path_group_branches",
        {"failing_seed_count": len(seed_pool_export.paths)},
    ):
        branch_extraction_report = extract_path_group_branches(
            rw_worker,
            checkpoint=checkpoint_identity,
            seed_pool_export=seed_pool_export,
            rw_max_net_pips_for_branch_extraction=(
                extraction_config.rw_max_net_pips_for_branch_geometry
            ),
            rw_max_branch_walk_pips=extraction_config.rw_max_branch_walk_pips,
        )

    with timed_operation(
        "build_resource_overlap_index",
        {"requested_segment_count": branch_extraction_report.requested_segment_count},
    ):
        resource_overlap_index = build_resource_overlap_index(
            seed_pool_export=seed_pool_export,
            branch_extraction_report=branch_extraction_report,
        )

    with timed_operation(
        "create_path_group_clusters",
        {
            "requested_groups": N_GROUPS,
            "max_group_width": MAX_GROUP_WIDTH,
        },
    ):
        lazy_group_result = build_lazy_path_groups_with_anchor_resolution(
            seed_pool_export=seed_pool_export,
            branch_extraction_report=branch_extraction_report,
            overlap_index=resource_overlap_index,
            requested_groups=N_GROUPS,
            max_group_width=MAX_GROUP_WIDTH,
        )
        anchor_resolution = lazy_group_result.anchor_resolution
        path_group_clustering = lazy_group_result.path_group_clustering

    with timed_operation(
        "finalize_path_group_emit_throughs",
        {"candidate_group_count": path_group_clustering.generated_groups},
    ):
        finalized_groups = finalize_path_group_emit_throughs(
            vivado_session=vivado_session,
            path_group_clustering=path_group_clustering,
        )
        path_group_clustering = finalized_groups.path_group_clustering
        emit_through_resolution = finalized_groups.emit_through_resolution

    with timed_operation(
        "render_generated_path_group_tcl",
        {"candidate_group_count": path_group_clustering.generated_groups},
    ):
        generated_tcl = render_generated_path_groups_tcl(path_group_clustering)

    with timed_operation(
        "validate_seed_clustering_checkpoint",
        {
            "candidate_group_count": path_group_clustering.generated_groups,
            "failing_seed_count": len(seed_pool_export.paths),
        },
    ):
        seed_clustering_checkpoint = _build_seed_clustering_checkpoint(
            seed_pool_export=seed_pool_export,
            branch_extraction_report=branch_extraction_report,
            anchor_resolution=anchor_resolution,
            path_group_clustering=path_group_clustering,
            generated_tcl=generated_tcl,
            emit_through_resolution=emit_through_resolution,
            operations=operations,
        )

    with timed_operation(
        "build_global_context",
        {"target_clock": target_clock, "checkpoint_id": checkpoint_id},
    ):
        global_context_payload = build_global_context(
            target_clock=target_clock,
            checkpoint_id=checkpoint_id,
            timing_truth_snapshot=timing_truth_snapshot,
            previous_attempts=previous_attempts,
        )
        _attach_feature_extraction_limits(global_context_payload, extraction_config)

    with timed_operation(
        "enrich_candidate_path_groups",
        {"candidate_group_count": path_group_clustering.generated_groups},
    ):
        predicate_mapping_payload = _build_predicate_mapping_payload(
            checkpoint_identity=checkpoint_identity,
            seed_pool_export=seed_pool_export,
            branch_extraction_report=branch_extraction_report,
            path_group_clustering=path_group_clustering,
            generated_tcl=generated_tcl,
            extraction_config=extraction_config,
        )
        if path_group_clustering.generated_groups:
            response = rw_worker.enrich_path_group_predicates(
                checkpoint=checkpoint_identity,
                seed_pool_export=seed_pool_export,
                branch_extraction_report=branch_extraction_report,
                path_group_clustering=path_group_clustering,
                generated_tcl=generated_tcl,
                mapping_only=False,
                high_fanout_min=extraction_config.high_fanout_min,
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
                rw_max_overlap_regions_per_group=(
                    extraction_config.rw_max_overlap_regions_per_group
                ),
                rw_clb_headroom_expansion_tiles=(
                    extraction_config.rw_clb_headroom_expansion_tiles
                ),
            )
            rapidwright_enrichment_report = dict(response.result)
            try:
                validate_path_group_predicate_enrichment_report(
                    rapidwright_enrichment_report,
                    checkpoint=checkpoint_identity,
                    predicate_mapping_payload=predicate_mapping_payload,
                )
            except Exception as exc:
                _record_feature_warning(
                    feature_warnings,
                    timeline=timeline,
                    stage="validate_path_group_predicate_enrichment_report",
                    error=exc,
                )
                _append_validation_warning(
                    rapidwright_enrichment_report,
                    stage="validate_path_group_predicate_enrichment_report",
                    error=exc,
                )
            mapping_report = rapidwright_enrichment_report.get("mapping_report", {})
            rapidwright_mapping_report = (
                dict(mapping_report) if isinstance(mapping_report, Mapping) else {}
            )
            _apply_rapidwright_global_context_summaries(
                global_context_payload,
                rapidwright_enrichment_report,
                top_high_fanout_net_limit=extraction_config.global_fanout_top_net_limit,
            )
        else:
            rapidwright_mapping_report = _empty_rapidwright_mapping_report(
                checkpoint=checkpoint,
                target_clock=target_clock,
            )
            rapidwright_enrichment_report = _empty_rapidwright_enrichment_report(
                checkpoint=checkpoint,
                target_clock=target_clock,
                mapping_report=rapidwright_mapping_report,
            )
        candidate_snapshot = _build_production_candidate_snapshot(
            iteration=iteration,
            target_clock=target_clock,
            seed_pool_export=seed_pool_export,
            branch_extraction_report=branch_extraction_report,
            anchor_resolution=anchor_resolution,
            path_group_clustering=path_group_clustering,
            generated_tcl=generated_tcl,
            predicate_mapping_payload=predicate_mapping_payload,
            rapidwright_enrichment_report=rapidwright_enrichment_report,
        )
    with timed_operation(
        "build_cross_group_context",
        {"candidate_group_count": _candidate_group_count(candidate_snapshot)},
    ):
        try:
            cross_group_result = build_cross_group_context(
                snapshot=candidate_snapshot,
                rapidwright_enrichment=rapidwright_enrichment_report,
                global_context=global_context_payload,
                config=extraction_config.cross_group,
            )
            candidate_snapshot = cross_group_result.candidate_path_group_snapshot
            cross_group_context_diagnostics = cross_group_result.diagnostics
        except Exception as exc:
            _record_feature_warning(
                feature_warnings,
                timeline=timeline,
                stage="build_cross_group_context",
                error=exc,
            )
            cross_group_context_diagnostics = _unavailable_feature_diagnostics(
                "build_cross_group_context",
                exc,
            )

    with timed_operation(
        "add_derived_evidence_flags",
        {"candidate_group_count": _candidate_group_count(candidate_snapshot)},
    ):
        try:
            evidence_flag_result = add_derived_evidence_flags(
                snapshot=candidate_snapshot,
                global_context=global_context_payload,
                config=extraction_config.evidence_flags,
            )
            candidate_snapshot = evidence_flag_result.candidate_path_group_snapshot
            derived_evidence_flags_diagnostics = evidence_flag_result.diagnostics
        except Exception as exc:
            _record_feature_warning(
                feature_warnings,
                timeline=timeline,
                stage="add_derived_evidence_flags",
                error=exc,
            )
            candidate_snapshot = _candidate_snapshot_with_default_evidence_flags(
                candidate_snapshot
            )
            derived_evidence_flags_diagnostics = _unavailable_feature_diagnostics(
                "add_derived_evidence_flags",
                exc,
            )

    with timed_operation(
        "validate_evidence_bundle",
        {"candidate_group_count": _candidate_group_count(candidate_snapshot)},
    ):
        try:
            _validate_evidence_bundle(
                global_context_payload,
                candidate_snapshot,
                rapidwright_mapping_report=rapidwright_mapping_report,
                rapidwright_enrichment_report=rapidwright_enrichment_report,
            )
        except Exception as exc:
            _record_feature_warning(
                feature_warnings,
                timeline=timeline,
                stage="validate_evidence_bundle",
                error=exc,
            )
    if feature_warnings:
        global_context_payload["feature_extraction_warnings"] = feature_warnings
    feature_snapshot = EvidenceFeatureSnapshot(
        benchmark_id=benchmark_id,
        global_context=global_context_payload,
        candidate_path_group_snapshot=candidate_snapshot,
    )
    matrix_feature_snapshot = _feature_snapshot_with_all_group_hold_slack(
        feature_snapshot,
        vivado_session=vivado_session,
        target_clock=target_clock,
        iteration=iteration,
        generated_tcl=generated_tcl,
    )
    with timed_operation("build_artifact_payloads"):
        artifacts = build_production_feature_artifacts(
            feature_snapshot=matrix_feature_snapshot,
            timing_truth_snapshot=timing_truth_snapshot,
            seed_pool_export=seed_pool_export,
            branch_extraction_report=branch_extraction_report,
            anchor_resolution=anchor_resolution,
            path_group_clustering=path_group_clustering,
            generated_tcl=generated_tcl,
            emit_through_resolution=emit_through_resolution,
            seed_clustering_checkpoint=seed_clustering_checkpoint,
            candidate_snapshot=matrix_feature_snapshot.candidate_path_group_snapshot,
            global_context_payload=global_context_payload,
            rapidwright_mapping_report=rapidwright_mapping_report,
            rapidwright_enrichment_report=rapidwright_enrichment_report,
            cross_group_context_diagnostics=cross_group_context_diagnostics,
            derived_evidence_flags_diagnostics=derived_evidence_flags_diagnostics,
            final_feature_matrix_builder=lambda snapshot: build_llm_feature_matrix(
                snapshot
            ),
            diagnostics_policy=diagnostics_policy,
        )
    return FeatureEvidenceExtractionResult(
        feature_snapshot=matrix_feature_snapshot,
        artifacts=artifacts,
        timing_truth_snapshot=timing_truth_snapshot,
        path_group_seed_pool_export=seed_pool_export,
        path_group_branch_extraction_report=branch_extraction_report,
        path_group_overlap_index_diagnostics=anchor_resolution,
        path_group_clustering=path_group_clustering,
        path_group_generated_commands=generated_tcl,
        path_group_emit_through_resolution=emit_through_resolution,
        path_group_seed_clustering_checkpoint=seed_clustering_checkpoint,
        path_group_predicate_mapping_payload=predicate_mapping_payload,
        rapidwright_mapping_report=rapidwright_mapping_report,
        rapidwright_enrichment_report=rapidwright_enrichment_report,
        cross_group_context_diagnostics=cross_group_context_diagnostics,
        derived_evidence_flags_diagnostics=derived_evidence_flags_diagnostics,
        operation_log=tuple(operations),
    )


def _build_predicate_mapping_payload(
    *,
    checkpoint_identity: CheckpointIdentity | Mapping[str, Any],
    seed_pool_export: VivadoPathGroupSeedPoolExport,
    branch_extraction_report: PathGroupBranchExtractionReport,
    path_group_clustering: PathGroupBranchClustering,
    generated_tcl: GeneratedPathGroupTclExport,
    extraction_config: FeatureEvidenceExtractionConfig,
) -> dict[str, Any]:
    return build_path_group_predicate_mapping_payload(
        checkpoint=checkpoint_identity,
        seed_pool_export=seed_pool_export,
        branch_extraction_report=branch_extraction_report,
        path_group_clustering=path_group_clustering,
        generated_tcl=generated_tcl,
        mapping_only=False,
        high_fanout_min=extraction_config.high_fanout_min,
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
        rw_hot_net_evaluation_limit=extraction_config.rw_hot_net_evaluation_limit,
        rw_max_emitted_hot_nets_per_group=(
            extraction_config.rw_max_emitted_hot_nets_per_group
        ),
        rw_max_hot_net_sink_pins=extraction_config.rw_max_hot_net_sink_pins,
        rw_fanout_diagnostic_emit_limit=(
            extraction_config.rw_fanout_diagnostic_emit_limit
        ),
        rw_max_overlap_regions_per_group=(
            extraction_config.rw_max_overlap_regions_per_group
        ),
        rw_clb_headroom_expansion_tiles=(
            extraction_config.rw_clb_headroom_expansion_tiles
        ),
    )


def _build_production_candidate_snapshot(
    *,
    iteration: int,
    target_clock: str,
    seed_pool_export: VivadoPathGroupSeedPoolExport,
    branch_extraction_report: PathGroupBranchExtractionReport,
    anchor_resolution: PathGroupBranchAnchorResolution,
    path_group_clustering: PathGroupBranchClustering,
    generated_tcl: GeneratedPathGroupTclExport,
    predicate_mapping_payload: Mapping[str, Any],
    rapidwright_enrichment_report: Mapping[str, Any],
) -> dict[str, Any]:
    seed_payload = seed_pool_export.to_dict()
    branch_payload = branch_extraction_report.to_dict()
    anchor_payload = anchor_resolution.to_dict()
    clustering_payload = path_group_clustering.to_dict()
    generated_payload = generated_tcl.to_dict()
    mapping_groups = {
        str(group["candidate_group_id"]): group
        for group in predicate_mapping_payload.get("candidate_groups", [])
        if isinstance(group, Mapping) and isinstance(group.get("candidate_group_id"), str)
    }
    enrichment_groups = {
        str(group["candidate_group_id"]): group
        for group in rapidwright_enrichment_report.get("candidate_groups", [])
        if isinstance(group, Mapping) and isinstance(group.get("candidate_group_id"), str)
    }
    tcl_by_name = {
        str(group["group_name"]): group
        for group in generated_payload.get("groups", [])
        if isinstance(group, Mapping) and isinstance(group.get("group_name"), str)
    }
    branch_status_counts = _branch_status_counts(branch_payload)
    unresolved_reason_counts = _branch_unresolved_reason_counts(branch_payload)
    groups: list[dict[str, Any]] = []
    for index, raw_group in enumerate(clustering_payload.get("groups", [])):
        if not isinstance(raw_group, Mapping):
            raise FeatureEvidenceExtractionError(
                f"path_group_clustering.groups[{index}] must be an object"
            )
        group_id = _non_empty_string(raw_group.get("group_name"), "group_name")
        mapping_group = mapping_groups.get(group_id)
        if mapping_group is None:
            raise FeatureEvidenceExtractionError(
                f"predicate mapping payload missing group {group_id}"
            )
        enrichment_group = enrichment_groups.get(group_id, {})
        worst_path_structure = enrichment_group.get("worst_path_structure")
        if not isinstance(worst_path_structure, Mapping):
            raise FeatureEvidenceExtractionError(
                f"rapidwright enrichment missing worst_path_structure for {group_id}"
            )
        critical_net_reuse = enrichment_group.get("critical_net_reuse")
        if not isinstance(critical_net_reuse, Mapping):
            raise FeatureEvidenceExtractionError(
                f"rapidwright enrichment missing critical_net_reuse for {group_id}"
            )
        generated_group = tcl_by_name.get(group_id, {})
        group_path_command = generated_group.get(
            "group_path_command",
            generated_group.get(
                "generated_tcl_text",
                raw_group.get("generated_tcl_text", ""),
            ),
        )
        cleanup_group_path_command = generated_group.get(
            "cleanup_group_path_command",
            generated_group.get("cleanup_tcl_text", ""),
        )
        covered_paths = _copy_json_like(mapping_group.get("covered_seed_paths", []))
        timing = _covered_seed_timing_summary(covered_paths)
        group_payload: dict[str, Any] = {
            "candidate_group_id": group_id,
            "generated_vivado_path_group_name": group_id,
            "group_name": group_id,
            "group_kind": raw_group.get("group_kind"),
            "source": "setup_seed_path_group_creation",
            "original_vivado_clock_group": target_clock,
            "current_rank": index + 1,
            "target_clock": target_clock,
            "contains_current_absolute_worst_path": (
                "seed_path_0001" in set(raw_group.get("covered_seed_path_ids", []))
            ),
            "seed_path_id": raw_group.get("seed_path_id"),
            "seed_rank": raw_group.get("seed_rank"),
            "seed_slack": raw_group.get("seed_slack"),
            "seed_startpoint": raw_group.get("seed_startpoint"),
            "seed_endpoint": raw_group.get("seed_endpoint"),
            "covered_seed_path_ids": list(raw_group.get("covered_seed_path_ids", [])),
            "covered_seed_count": raw_group.get("covered_seed_count"),
            "covered_seed_paths": covered_paths,
            "from_set": list(raw_group.get("from_set", [])),
            "to_set": list(raw_group.get("to_set", [])),
            "group_width": raw_group.get("group_width"),
            "max_group_width": raw_group.get("max_group_width", MAX_GROUP_WIDTH),
            "seed_pool_size": seed_pool_export.max_paths_requested,
            "seed_pool_nworst": seed_pool_export.nworst_requested,
            "seed_pool_failing_path_count": len(seed_pool_export.paths),
            "no_through_fallback": raw_group.get("no_through_fallback"),
            "match_anchor": _copy_json_like(raw_group.get("match_anchor")),
            "emit_through": _copy_json_like(raw_group.get("emit_through")),
            "branch_extraction_source": raw_group.get("branch_extraction_source"),
            "branch_resolution_status_counts": _copy_json_like(
                raw_group.get("branch_resolution_status_counts", {})
            ),
            "branch_status_counts": branch_status_counts,
            "branch_unresolved_reason_counts": unresolved_reason_counts,
            "unknown_branch_count": _int_for_sort(
                _mapping_value(raw_group.get("branch_resolution_status_counts"), "unknown")
                or 0
            ),
            "definite_different_branch_count": _int_for_sort(
                _mapping_value(
                    raw_group.get("branch_resolution_status_counts"),
                    "definite_different_branch",
                )
                or 0
            ),
            "evidence_source": raw_group.get("evidence_source"),
            "classification_summary": _copy_json_like(
                raw_group.get("classification_summary", {})
            ),
            "admission_reason_counts": _admission_reason_counts(covered_paths),
            "rejection_samples": _copy_json_like(raw_group.get("rejection_samples", [])),
            "group_path_command": group_path_command,
            "cleanup_group_path_command": cleanup_group_path_command,
            "timing": timing,
            "representative_paths": _copy_json_like(
                mapping_group.get("representative_paths", [])
            ),
            "representative_path_count": mapping_group.get(
                "representative_path_count",
                0,
            ),
            "matching_path_count": mapping_group.get("matching_path_count", 0),
            "ordered_pins": list(mapping_group.get("ordered_pins", [])),
            "ordered_cells": list(mapping_group.get("ordered_cells", [])),
            "ordered_nets": list(mapping_group.get("ordered_nets", [])),
            "route_branch_observations": _copy_json_like(
                mapping_group.get("route_branch_observations", [])
            ),
            "evidence_limits": _production_group_evidence_limits(
                mapping_group=mapping_group,
                enrichment_group=enrichment_group,
                rapidwright_enrichment_report=rapidwright_enrichment_report,
            ),
            "geometry": _copy_json_like(enrichment_group.get("geometry", {})),
            "worst_path_geometry": _copy_json_like(
                enrichment_group.get("worst_path_geometry", {})
            ),
            "worst_path_routing": _copy_json_like(
                enrichment_group.get("worst_path_routing", {})
            ),
            "worst_path_structure": _copy_json_like(worst_path_structure),
            "critical_net_reuse": _copy_json_like(critical_net_reuse),
            "route_branches": _copy_json_like(
                enrichment_group.get("route_branches", [])
            ),
            "route_branch_geometry_fallbacks": _copy_json_like(
                enrichment_group.get("route_branch_geometry_fallbacks", [])
            ),
            "route_branch_summary": _copy_json_like(
                enrichment_group.get("route_branch_summary", _empty_route_branch_summary())
            ),
            "fanout": _copy_json_like(enrichment_group.get("fanout", _empty_fanout())),
            "congestion_and_pressure_overlap": _copy_json_like(
                enrichment_group.get(
                    "congestion_and_pressure_overlap",
                    _empty_congestion_and_pressure_overlap(),
                )
            ),
        }
        emit_through = group_payload.get("emit_through")
        if isinstance(emit_through, Mapping):
            group_payload["emit_through_object_kind"] = emit_through.get("object_kind")
            group_payload["emit_through_object_name"] = emit_through.get("object_name")
        match_anchor = group_payload.get("match_anchor")
        if isinstance(match_anchor, Mapping):
            group_payload["match_anchor_kind"] = match_anchor.get("anchor_kind")
            group_payload["match_anchor_physical_resource_names"] = list(
                match_anchor.get("resource_names", [])
            )
        groups.append(group_payload)

    current_group_id = _current_most_critical_group_id(groups)
    snapshot = {
        "schema_version": contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION,
        "source": "setup_seed_path_group_creation",
        "status": "ok" if seed_pool_export.paths else "no_seed_paths",
        "iteration": iteration,
        "target_clock": target_clock,
        "current_most_critical_group_id": current_group_id,
        "candidate_group_count": len(groups),
        "candidate_path_groups": groups,
        "cross_group_context": {
            "reference_group_id": current_group_id,
            "definition": "pending_cross_group_context",
            "relationships": [],
        },
        "path_group_creation": {
            "source": "setup_seed_path_group_creation",
            "status": "ok" if seed_pool_export.paths else "no_seed_paths",
            "seed_pool_schema": PATH_GROUP_SEED_POOL_EXPORT_SCHEMA,
            "branch_extraction_schema": PATH_GROUP_BRANCH_EXTRACTION_SCHEMA,
            "overlap_index_diagnostics_schema": (
                PATH_GROUP_OVERLAP_INDEX_DIAGNOSTICS_SCHEMA
            ),
            "generated_specs_schema": PATH_GROUP_GENERATED_SPECS_SCHEMA,
            "generated_commands_schema": GENERATED_PATH_GROUP_COMMANDS_SCHEMA,
            "emit_through_resolution_schema": (
                PATH_GROUP_EMIT_THROUGH_RESOLUTION_SCHEMA
            ),
            "requested_group_count": N_GROUPS,
            "generated_group_count": len(groups),
            "max_group_width": MAX_GROUP_WIDTH,
            "seed_pool_size": seed_pool_export.max_paths_requested,
            "seed_pool_nworst": seed_pool_export.nworst_requested,
            "seed_pool_strategy": seed_pool_export.query_strategy,
            "failing_seed_count": len(seed_pool_export.paths),
            "seed_path_count": len(seed_pool_export.paths),
            "failing_seed_path_ids": _seed_pool_path_ids(seed_pool_export),
            "seed_path_ids": _seed_pool_path_ids(seed_pool_export),
        },
    }
    _validate_finite_json(snapshot)
    return snapshot


def _feature_snapshot_with_all_group_hold_slack(
    feature_snapshot: EvidenceFeatureSnapshot,
    *,
    vivado_session: Any,
    target_clock: str,
    iteration: int,
    generated_tcl: GeneratedPathGroupTclExport,
) -> EvidenceFeatureSnapshot:
    candidate_snapshot = _copy_json_like(feature_snapshot.candidate_path_group_snapshot)
    groups = candidate_snapshot.get("candidate_path_groups")
    if not isinstance(groups, Sequence) or isinstance(groups, (str, bytes, bytearray)):
        raise FeatureEvidenceExtractionError(
            "candidate_path_group_snapshot.candidate_path_groups missing"
        )
    generated_payload = generated_tcl.to_dict()
    updated_groups: list[Any] = []
    for index, group_value in enumerate(groups):
        if not isinstance(group_value, Mapping):
            raise FeatureEvidenceExtractionError(
                f"candidate_path_groups[{index}] must be an object"
            )
        group = _copy_json_like(group_value)
        group_id = _non_empty_string(
            group.get("candidate_group_id"),
            f"candidate_path_groups[{index}].candidate_group_id",
        )
        predicate = _group_hold_risk_predicate_from_payload(
            group,
            generated_payload=generated_payload,
            group_id=group_id,
            target_clock=target_clock,
        )
        hold_risk = query_group_hold_risk(
            vivado_session,
            predicate,
            queried_at_iteration=iteration,
        )
        timing = group.get("timing")
        timing_payload = _copy_json_like(timing) if isinstance(timing, Mapping) else {}
        timing_payload["hold_slack_min_ns"] = hold_risk.hold_slack_min_ns
        group["timing"] = timing_payload
        updated_groups.append(group)
    candidate_snapshot["candidate_path_groups"] = updated_groups
    _validate_finite_json(candidate_snapshot)
    return EvidenceFeatureSnapshot(
        benchmark_id=feature_snapshot.benchmark_id,
        global_context=feature_snapshot.global_context,
        candidate_path_group_snapshot=candidate_snapshot,
        schema_version=feature_snapshot.schema_version,
    )


def _group_hold_risk_predicate_from_payload(
    group: Mapping[str, Any],
    *,
    generated_payload: Mapping[str, Any],
    group_id: str,
    target_clock: str,
) -> GroupHoldRiskPredicate:
    group_name = _first_non_empty_group_string(
        group,
        ("generated_vivado_path_group_name", "group_name", "candidate_group_id"),
        field="generated_vivado_path_group_name",
    )
    generated = _generated_group_by_name(generated_payload, group_name)
    from_set = _generated_or_group_string_tuple(generated, group, "from_set")
    to_set = _generated_or_group_string_tuple(generated, group, "to_set")
    emit_through = _generated_or_group_emit_through(generated, group)
    no_through_fallback = _generated_or_group_bool(
        generated,
        group,
        "no_through_fallback",
    )
    group_width = _generated_or_group_int(generated, group, "group_width")
    return GroupHoldRiskPredicate(
        candidate_group_id=group_id,
        generated_vivado_path_group_name=group_name,
        target_clock=target_clock,
        from_set=from_set,
        to_set=to_set,
        emit_through=emit_through,
        no_through_fallback=no_through_fallback,
        group_width=group_width,
    )


def _generated_group_by_name(
    generated_payload: Mapping[str, Any],
    group_name: str,
) -> Mapping[str, Any]:
    groups = generated_payload.get("groups")
    if not isinstance(groups, Sequence) or isinstance(groups, (str, bytes, bytearray)):
        return {}
    for item in groups:
        if isinstance(item, Mapping) and item.get("group_name") == group_name:
            return item
    return {}


def _first_non_empty_group_string(
    group: Mapping[str, Any],
    keys: Sequence[str],
    *,
    field: str,
) -> str:
    for key in keys:
        value = group.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    raise FeatureEvidenceExtractionError(f"{field} must be a non-empty string")


def _generated_or_group_string_tuple(
    generated: Mapping[str, Any],
    group: Mapping[str, Any],
    field: str,
) -> tuple[str, ...]:
    value = generated.get(field) if field in generated else group.get(field)
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise FeatureEvidenceExtractionError(f"{field} must be a list of strings")
    result: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item.strip():
            raise FeatureEvidenceExtractionError(
                f"{field}[{index}] must be a non-empty string"
            )
        result.append(item.strip())
    return tuple(result)


def _generated_or_group_emit_through(
    generated: Mapping[str, Any],
    group: Mapping[str, Any],
) -> dict[str, str] | None:
    value = generated.get("emit_through") if "emit_through" in generated else group.get("emit_through")
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise FeatureEvidenceExtractionError("emit_through must be an object or null")
    object_kind = _non_empty_string(value.get("object_kind"), "emit_through.object_kind")
    object_name = _non_empty_string(value.get("object_name"), "emit_through.object_name")
    return {"object_kind": object_kind, "object_name": object_name}


def _generated_or_group_bool(
    generated: Mapping[str, Any],
    group: Mapping[str, Any],
    field: str,
) -> bool:
    value = generated.get(field) if field in generated else group.get(field)
    if not isinstance(value, bool):
        raise FeatureEvidenceExtractionError(f"{field} must be boolean")
    return value


def _generated_or_group_int(
    generated: Mapping[str, Any],
    group: Mapping[str, Any],
    field: str,
) -> int:
    value = generated.get(field) if field in generated else group.get(field)
    if isinstance(value, bool) or value is None:
        raise FeatureEvidenceExtractionError(f"{field} must be an integer")
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise FeatureEvidenceExtractionError(f"{field} must be an integer") from exc
    if float(result) != float(value):
        raise FeatureEvidenceExtractionError(f"{field} must be an integer")
    return result


def _build_seed_clustering_checkpoint(
    *,
    seed_pool_export: VivadoPathGroupSeedPoolExport,
    branch_extraction_report: PathGroupBranchExtractionReport,
    anchor_resolution: PathGroupBranchAnchorResolution,
    path_group_clustering: PathGroupBranchClustering,
    generated_tcl: GeneratedPathGroupTclExport,
    emit_through_resolution: PathGroupEmitThroughResolutionExport,
    operations: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    seed_paths = seed_pool_export.paths
    clustering_payload = path_group_clustering.to_dict()
    max_observed_width = max(
        (
            int(group.get("group_width", 0))
            for group in clustering_payload.get("groups", [])
            if isinstance(group, Mapping)
        ),
        default=0,
    )
    covered_ids = set(clustering_payload.get("covered_seed_path_ids", []))
    branch_payload = branch_extraction_report.to_dict()
    anchor_payload = anchor_resolution.to_dict()
    groups = clustering_payload.get("groups", [])
    clustered_count = sum(
        1
        for group in groups
        if isinstance(group, Mapping)
        and group.get("group_kind") == GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER
    )
    exact_count = sum(
        1
        for group in groups
        if isinstance(group, Mapping)
        and group.get("group_kind") == GROUP_KIND_EXACT_SEED_BOUNDARY
    )
    absolute_worst_id = "seed_path_0001" if seed_paths else None
    pg0 = next(
        (
            group
            for group in groups
            if isinstance(group, Mapping) and group.get("group_name") == "PG_AUTO_0"
        ),
        None,
    )
    pg0_contains_worst = (
        bool(pg0)
        and absolute_worst_id in set(pg0.get("covered_seed_path_ids", []))
        if absolute_worst_id
        else False
    )
    checks = [
        _checkpoint_check(
            "seed_pool_paths_available",
            bool(seed_paths),
            "seed pool contains ranked setup paths",
        ),
        _checkpoint_check(
            "seed_pool_slack_order_preserved",
            _seed_pool_slack_order_preserved(seed_pool_export),
            "seed paths preserve Vivado rank/slack order",
        ),
        _checkpoint_check(
            "pg_auto_0_contains_absolute_worst",
            (not seed_paths) or pg0_contains_worst,
            "PG_AUTO_0 contains seed_path_0001 when seed paths exist",
        ),
        _checkpoint_check(
            "group_width_cap",
            max_observed_width <= MAX_GROUP_WIDTH,
            "no generated group exceeds MAX_GROUP_WIDTH",
        ),
        _checkpoint_check(
            "generated_tcl_group_count",
            generated_tcl.group_count == path_group_clustering.generated_groups,
            "generated Tcl exists for every generated group",
        ),
        _checkpoint_check(
            "emit_through_resolution_status",
            emit_through_resolution.status == "ok",
            "emit-through resolution/finalization reports ok",
        ),
    ]
    status = "no_seed_paths" if not seed_paths else "ok"
    if any(check["status"] == "fail" for check in checks):
        status = "failed"
    payload = {
        "schema_version": "path_group_seed_clustering_checkpoint_v1",
        "status": status,
        "target_clock_or_group": seed_pool_export.target_clock,
        "requested_group_count": N_GROUPS,
        "generated_group_count": path_group_clustering.generated_groups,
        "seed_pool_size": seed_pool_export.max_paths_requested,
        "seed_pool_nworst": seed_pool_export.nworst_requested,
        "seed_pool_strategy": seed_pool_export.query_strategy,
        "failing_seed_count": len(seed_paths),
        "seed_path_count": len(seed_paths),
        "seed_pool_slack_order_preserved": _seed_pool_slack_order_preserved(
            seed_pool_export
        ),
        "absolute_worst_seed_path_id": absolute_worst_id,
        "pg_auto_0_contains_absolute_worst": pg0_contains_worst,
        "branch_extraction_segment_count": branch_extraction_report.requested_segment_count,
        "branch_status_counts": _branch_status_counts(branch_payload),
        "branch_unresolved_reason_counts": _branch_unresolved_reason_counts(
            branch_payload
        ),
        "anchor_candidate_count": anchor_payload.get("anchor_count", 0),
        "selected_emit_through_count": anchor_payload.get(
            "selected_emit_through_count",
            0,
        ),
        "clustered_group_count": clustered_count,
        "exact_seed_boundary_group_count": exact_count,
        "covered_seed_path_count": len(covered_ids),
        "seed_pool_covered_by_generated_groups": len(covered_ids),
        "max_group_width": MAX_GROUP_WIDTH,
        "max_observed_group_width": max_observed_width,
        "generated_tcl_group_count": generated_tcl.group_count,
        "emit_through_resolution_status": emit_through_resolution.status,
        "emit_through_resolution_attempt_count": (
            emit_through_resolution.attempt_count
        ),
        "timeline_operation_names": [
            str(operation.get("operation"))
            for operation in operations
            if isinstance(operation.get("operation"), str)
        ],
        "checks": checks,
        "artifact_paths": {
            "path_group_seed_pool_export": contracts.PATH_GROUP_SEED_POOL_ARTIFACT,
            "path_group_branch_extraction": contracts.PATH_GROUP_BRANCH_EXTRACTION_ARTIFACT,
            "path_group_overlap_index_diagnostics": (
                contracts.PATH_GROUP_OVERLAP_INDEX_DIAGNOSTICS_ARTIFACT
            ),
            "path_group_generated_specs": contracts.PATH_GROUP_GENERATED_SPECS_ARTIFACT,
            "path_group_emit_through_resolution": (
                contracts.PATH_GROUP_EMIT_THROUGH_RESOLUTION_ARTIFACT
            ),
        },
    }
    _validate_finite_json(payload)
    return payload


def _checkpoint_check(name: str, passed: bool, message: str) -> dict[str, Any]:
    return {
        "name": name,
        "status": "pass" if passed else "fail",
        "message": message,
    }


def _empty_rapidwright_mapping_report(
    *,
    checkpoint: Mapping[str, Any],
    target_clock: str,
) -> dict[str, Any]:
    return {
        "schema_version": RAPIDWRIGHT_MAPPING_REPORT_SCHEMA,
        "source": RAPIDWRIGHT_MAPPING_REPORT_SOURCE,
        "checkpoint_identity": _copy_json_like(checkpoint),
        "target_clock": target_clock,
        "candidate_group_count": 0,
        "candidate_groups": [],
        "summary": {
            "candidate_group_count": 0,
            "groups_with_unresolved_objects": 0,
        },
    }


def _empty_rapidwright_enrichment_report(
    *,
    checkpoint: Mapping[str, Any],
    target_clock: str,
    mapping_report: Mapping[str, Any],
) -> dict[str, Any]:
    return {
        "schema_version": RAPIDWRIGHT_ENRICHMENT_SCHEMA,
        "source": RAPIDWRIGHT_MAPPING_REPORT_SOURCE,
        "checkpoint_identity": _copy_json_like(checkpoint),
        "target_clock": target_clock,
        "candidate_group_count": 0,
        "candidate_groups": [],
        "mapping_report": _copy_json_like(mapping_report),
        "summary": {
            "candidate_group_count": 0,
            "groups_with_complete_endpoint_geometry": 0,
            "groups_with_geometry_diagnostics": 0,
            "groups_with_hot_fanout_nets": 0,
            "total_hot_fanout_nets": 0,
        },
    }


def _seed_pool_path_ids(seed_pool_export: VivadoPathGroupSeedPoolExport) -> list[str]:
    return [f"seed_path_{path.path_rank:04d}" for path in seed_pool_export.paths]


def _seed_pool_slack_order_preserved(
    seed_pool_export: VivadoPathGroupSeedPoolExport,
) -> bool:
    previous_rank = 0
    previous_slack = -math.inf
    for path in seed_pool_export.paths:
        if path.path_rank <= previous_rank:
            return False
        if path.slack_ns < previous_slack:
            return False
        previous_rank = path.path_rank
        previous_slack = path.slack_ns
    return True


def _branch_status_counts(branch_payload: Mapping[str, Any]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for segment in branch_payload.get("segments", []):
        if not isinstance(segment, Mapping):
            continue
        status = segment.get("branch_status")
        if not isinstance(status, str) or not status:
            status = "unknown"
        counts[status] = counts.get(status, 0) + 1
    if not counts and int(branch_payload.get("requested_segment_count", 0) or 0) == 0:
        counts["not_attempted"] = 0
    return dict(sorted(counts.items()))


def _branch_unresolved_reason_counts(branch_payload: Mapping[str, Any]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for segment in branch_payload.get("segments", []):
        if not isinstance(segment, Mapping):
            continue
        if segment.get("branch_status") == "resolved":
            continue
        reason = segment.get("unresolved_reason")
        if not isinstance(reason, str) or not reason:
            reason = "missing_unresolved_reason"
        counts[reason] = counts.get(reason, 0) + 1
    return dict(sorted(counts.items()))


def _admission_reason_counts(covered_paths: Sequence[Any]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for path in covered_paths:
        if not isinstance(path, Mapping):
            continue
        reason = path.get("admission_reason")
        if not isinstance(reason, str) or not reason:
            reason = "unspecified"
        counts[reason] = counts.get(reason, 0) + 1
    return dict(sorted(counts.items()))


def _covered_seed_timing_summary(covered_paths: Sequence[Any]) -> dict[str, Any]:
    path_payloads = [path for path in covered_paths if isinstance(path, Mapping)]
    slacks = [
        float(path["slack_ns"])
        for path in path_payloads
        if isinstance(path.get("slack_ns"), (int, float))
        and not isinstance(path.get("slack_ns"), bool)
    ]
    logic_levels = [
        int(path["logic_levels"])
        for path in path_payloads
        if isinstance(path.get("logic_levels"), int)
        and not isinstance(path.get("logic_levels"), bool)
    ]
    result: dict[str, Any] = {
        "source": "Vivado failing seed pool",
        "path_count": len(path_payloads),
        "failing_path_count": sum(1 for slack in slacks if slack < 0.0),
        "worst_slack_ns": min(slacks) if slacks else 0.0,
        "median_slack_ns": _median(slacks) if slacks else 0.0,
        "tns_ns": sum(slacks),
    }
    if logic_levels:
        result["logic_levels"] = max(logic_levels)
    for field_name in (
        "requirement_ns",
        "datapath_delay_ns",
        "net_delay_ns",
        "logic_delay_ns",
        "net_delay_percent",
        "logic_delay_percent",
        "setup_clock_skew_ns",
    ):
        values = [
            float(path[field_name])
            for path in path_payloads
            if isinstance(path.get(field_name), (int, float))
            and not isinstance(path.get(field_name), bool)
        ]
        if values:
            result[field_name] = max(values) if field_name != "setup_clock_skew_ns" else _median(values)
    return result


def _median(values: Sequence[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(float(value) for value in values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2.0


def _current_most_critical_group_id(groups: Sequence[Mapping[str, Any]]) -> str | None:
    for group in groups:
        if group.get("contains_current_absolute_worst_path") is True:
            group_id = group.get("candidate_group_id")
            if isinstance(group_id, str) and group_id:
                return group_id
    return None


def _production_group_evidence_limits(
    *,
    mapping_group: Mapping[str, Any],
    enrichment_group: Mapping[str, Any],
    rapidwright_enrichment_report: Mapping[str, Any],
) -> dict[str, Any]:
    route_branch_summary = (
        enrichment_group.get("route_branch_summary")
        if isinstance(enrichment_group, Mapping)
        else None
    )
    fanout = enrichment_group.get("fanout") if isinstance(enrichment_group, Mapping) else None
    if not isinstance(route_branch_summary, Mapping):
        route_branch_summary = _empty_route_branch_summary()
    if not isinstance(fanout, Mapping):
        fanout = _empty_fanout()
    return {
        "source": "Vivado failing seed path group predicate",
        "source_limited": bool(
            _mapping_value(mapping_group.get("vivado_path_evidence_limits"), "source_limited")
            or _mapping_value(mapping_group.get("mapping_payload_limits"), "source_limited")
        ),
        "vivado_path_evidence_limits": _copy_json_like(
            mapping_group.get("vivado_path_evidence_limits", {})
        ),
        "mapping_payload_limits": _copy_json_like(
            mapping_group.get("mapping_payload_limits", {})
        ),
        "branch_extraction": {
            "source": "RapidWright seed-path branch extraction",
            "source_limited": bool(
                _mapping_value(mapping_group.get("vivado_path_evidence_limits"), "source_limited")
            ),
        },
        "route_branch_evaluation_limits": _copy_json_like(route_branch_summary),
        "rapidwright_route_branch_evaluation_limited": bool(
            route_branch_summary.get("evaluation_limited")
        ),
        "route_geometry_limits": {
            "source": "RapidWright route branch geometry",
            "route_geometry_limited": bool(
                route_branch_summary.get("route_geometry_limited")
            ),
            "source_limited": bool(route_branch_summary.get("source_limited")),
        },
        "rapidwright_route_geometry_limited": bool(
            route_branch_summary.get("route_geometry_limited")
        ),
        "fanout_limits": _copy_json_like(fanout),
        "rapidwright_fanout_limited": bool(
            fanout.get("evaluation_limited") or fanout.get("sink_scan_limited")
        ),
    }


def _empty_route_branch_summary() -> dict[str, Any]:
    return {
        "candidate_branch_count": 0,
        "candidate_evaluation_limit": 1,
        "candidate_evaluation_count": 0,
        "candidate_omitted_before_evaluation_count": 0,
        "computed_branch_count": 0,
        "emitted_branch_count": 0,
        "computed_branch_omitted_by_emit_cap_count": 0,
        "max_net_pips_for_branch_geometry": 1,
        "max_branch_walk_pips": 1,
        "full_route_geometry_branch_count": 0,
        "partial_route_geometry_branch_count": 0,
        "net_pip_limited_branch_count": 0,
        "branch_walk_limited_branch_count": 0,
        "route_geometry_unavailable_branch_count": 0,
        "diagnostic_count": 0,
        "diagnostic_emit_limit": 1,
        "diagnostics_omitted_by_cap_count": 0,
        "max_emitted_branches": 1,
        "evaluated_unavailable_count": 0,
        "evaluation_limited": False,
        "route_geometry_limited": False,
        "source_limited": False,
        "status": "not_applicable",
    }


def _empty_fanout() -> dict[str, Any]:
    return {
        "source": "RapidWright hot-net fanout sink scans",
        "status": "not_applicable",
        "max_fanout": 0,
        "hot_net_evaluation_limit": 1,
        "max_emitted_hot_nets": 1,
        "max_sink_pins_per_hot_net": 1,
        "hot_net_candidates_count": 0,
        "hot_net_evaluation_count": 0,
        "hot_net_omitted_before_sink_scan_count": 0,
        "sink_scan_exact_hot_net_count": 0,
        "sink_scan_sampled_hot_net_count": 0,
        "sink_scan_skipped_hot_net_count": 0,
        "sink_scan_unavailable_hot_net_count": 0,
        "diagnostic_emit_limit": 1,
        "diagnostics_omitted_by_cap_count": 0,
        "evaluation_limited": False,
        "sink_scan_limited": False,
        "source_limited": False,
        "top_hot_nets": [],
    }


def _empty_congestion_and_pressure_overlap() -> dict[str, Any]:
    return {}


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


def _export_timing_truth_snapshot_with_strategy(
    vivado_session: Any,
    target_clock: str,
    *,
    checkpoint: Mapping[str, Any],
    extraction_config: FeatureEvidenceExtractionConfig,
    seed_pool_strategy_state: SeedPoolQueryStrategyState | None,
    timeline: Any | None,
    seed_pool_size: int,
    seed_pool_nworst: int,
    timing_path_max_ordered_pins: int,
) -> VivadoTimingTruthSnapshot:
    selected = (
        None
        if seed_pool_strategy_state is None
        else seed_pool_strategy_state.selected_strategy
    )
    if selected == SEED_POOL_STRATEGY_FALLBACK:
        return _export_seed_pool_mode(
            vivado_session,
            target_clock,
            seed_pool_size=extraction_config.path_group_seed_pool_fallback_size,
            seed_pool_nworst=extraction_config.path_group_seed_pool_fallback_nworst,
            unique_pins=False,
            query_strategy=SEED_POOL_STRATEGY_FALLBACK,
            timing_path_max_ordered_pins=timing_path_max_ordered_pins,
        )
    if selected == SEED_POOL_STRATEGY_NONUNIQUE:
        return _export_seed_pool_mode(
            vivado_session,
            target_clock,
            seed_pool_size=seed_pool_size,
            seed_pool_nworst=seed_pool_nworst,
            unique_pins=False,
            query_strategy=SEED_POOL_STRATEGY_NONUNIQUE,
            timing_path_max_ordered_pins=timing_path_max_ordered_pins,
        )
    if selected == SEED_POOL_STRATEGY_UNIQUE:
        return _export_seed_pool_mode(
            vivado_session,
            target_clock,
            seed_pool_size=seed_pool_size,
            seed_pool_nworst=seed_pool_nworst,
            unique_pins=True,
            query_strategy=SEED_POOL_STRATEGY_UNIQUE,
            timing_path_max_ordered_pins=timing_path_max_ordered_pins,
        )
    if not extraction_config.path_group_seed_pool_unique_pins:
        if seed_pool_strategy_state is not None:
            seed_pool_strategy_state.record_nonunique_configured()
        return _export_seed_pool_mode(
            vivado_session,
            target_clock,
            seed_pool_size=seed_pool_size,
            seed_pool_nworst=seed_pool_nworst,
            unique_pins=False,
            query_strategy=SEED_POOL_STRATEGY_NONUNIQUE,
            timing_path_max_ordered_pins=timing_path_max_ordered_pins,
        )
    try:
        snapshot = _export_seed_pool_mode(
            vivado_session,
            target_clock,
            seed_pool_size=seed_pool_size,
            seed_pool_nworst=seed_pool_nworst,
            unique_pins=True,
            query_strategy=SEED_POOL_STRATEGY_UNIQUE_PROBE,
            timing_path_max_ordered_pins=timing_path_max_ordered_pins,
            timeout_sec=(
                extraction_config.path_group_seed_pool_unique_probe_timeout_sec
            ),
        )
    except VivadoTclTimeoutError as exc:
        termination = _terminate_timed_out_vivado(vivado_session, exc)
        if seed_pool_strategy_state is not None:
            seed_pool_strategy_state.record_unique_probe_timeout(
                diagnostics=getattr(exc, "diagnostics", {}),
                termination=termination,
            )
        _timeline_event(
            timeline,
            "feature_extraction.seed_pool.unique_probe_timeout",
            status="failed",
            details={
                "producer": FEATURE_EVIDENCE_PRODUCER,
                "strategy": SEED_POOL_STRATEGY_UNIQUE_PROBE,
                "fallback_strategy": SEED_POOL_STRATEGY_FALLBACK,
                "timeout_sec": (
                    extraction_config.path_group_seed_pool_unique_probe_timeout_sec
                ),
                "termination": termination,
            },
            error=exc,
        )
        _restart_vivado_from_checkpoint(
            vivado_session,
            checkpoint=checkpoint,
            timeline=timeline,
        )
        return _export_seed_pool_mode(
            vivado_session,
            target_clock,
            seed_pool_size=extraction_config.path_group_seed_pool_fallback_size,
            seed_pool_nworst=extraction_config.path_group_seed_pool_fallback_nworst,
            unique_pins=False,
            query_strategy=SEED_POOL_STRATEGY_FALLBACK,
            timing_path_max_ordered_pins=timing_path_max_ordered_pins,
        )
    if seed_pool_strategy_state is not None:
        seed_pool_strategy_state.record_unique_probe_success()
    _timeline_event(
        timeline,
        "feature_extraction.seed_pool.unique_probe_success",
        details={
            "producer": FEATURE_EVIDENCE_PRODUCER,
            "strategy": SEED_POOL_STRATEGY_UNIQUE,
            "timeout_sec": (
                extraction_config.path_group_seed_pool_unique_probe_timeout_sec
            ),
        },
    )
    return snapshot


def _export_seed_pool_mode(
    vivado_session: Any,
    target_clock: str,
    *,
    seed_pool_size: int,
    seed_pool_nworst: int,
    unique_pins: bool,
    query_strategy: str,
    timing_path_max_ordered_pins: int,
    timeout_sec: int | float | None = None,
) -> VivadoTimingTruthSnapshot:
    return export_timing_truth_snapshot(
        vivado_session,
        target_clock,
        seed_pool_size=seed_pool_size,
        seed_pool_nworst=seed_pool_nworst,
        seed_pool_unique_pins=unique_pins,
        seed_pool_slack_lesser_than=None,
        query_strategy=query_strategy,
        timing_path_max_ordered_pins=timing_path_max_ordered_pins,
        include_timing_summary=True,
        timeout_sec=timeout_sec,
    )


def _terminate_timed_out_vivado(
    vivado_session: Any,
    error: VivadoTclTimeoutError,
) -> Mapping[str, object]:
    terminate = getattr(vivado_session, "terminate_process_tree", None)
    if not callable(terminate):
        raise FeatureEvidenceExtractionError(
            "Vivado timing query timed out, but the session cannot terminate "
            "the Vivado process tree"
        ) from error
    return dict(terminate(reason="seed_pool_unique_probe_timeout"))


def _restart_vivado_from_checkpoint(
    vivado_session: Any,
    *,
    checkpoint: Mapping[str, Any],
    timeline: Any | None,
) -> None:
    checkpoint_path = _non_empty_string(
        checkpoint.get("path"),
        "checkpoint_identity.path",
    )
    start = getattr(vivado_session, "start", None)
    open_checkpoint = getattr(vivado_session, "open_checkpoint", None)
    if not callable(start) or not callable(open_checkpoint):
        raise FeatureEvidenceExtractionError(
            "Vivado session cannot restart and reopen the current checkpoint"
        )
    started = time.perf_counter()
    start()
    open_checkpoint(checkpoint_path)
    _timeline_event(
        timeline,
        "feature_extraction.seed_pool.vivado_restarted_for_fallback",
        duration_sec=time.perf_counter() - started,
        details={
            "producer": FEATURE_EVIDENCE_PRODUCER,
            "checkpoint_path": checkpoint_path,
            "strategy": SEED_POOL_STRATEGY_FALLBACK,
        },
    )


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
        max_paths=_configured_count_value(config.get("max_paths", 200), "max_paths"),
        nworst=_configured_count_value(config.get("nworst", 20), "nworst"),
        top_k_candidate_groups=_configured_count_value(
            config.get("top_k_candidate_groups", 8),
            "top_k_candidate_groups",
        ),
        path_group_seed_pool_size=_configured_count_value(
            _nested_config_value(
                config,
                "path_group_seed_pool",
                "size",
                config.get(
                    "path_group_seed_pool_size",
                    PATH_GROUP_SEED_POOL_SIZE_DEFAULT,
                ),
            ),
            "path_group_seed_pool_size",
        ),
        path_group_seed_pool_nworst=_configured_count_value(
            _nested_config_value(
                config,
                "path_group_seed_pool",
                "nworst",
                config.get(
                    "path_group_seed_pool_nworst",
                    PATH_GROUP_SEED_POOL_NWORST_DEFAULT,
                ),
            ),
            "path_group_seed_pool_nworst",
        ),
        path_group_seed_pool_unique_pins=_optional_bool(
            _nested_config_value(
                config,
                "path_group_seed_pool",
                "unique_pins",
                config.get("path_group_seed_pool_unique_pins"),
            ),
            "path_group_seed_pool_unique_pins",
            default=True,
        ),
        path_group_seed_pool_unique_probe_timeout_sec=int(
            _nested_config_value(
                config,
                "path_group_seed_pool",
                "unique_probe_timeout_sec",
                config.get(
                    "path_group_seed_pool_unique_probe_timeout_sec",
                    PATH_GROUP_SEED_POOL_UNIQUE_PROBE_TIMEOUT_SEC_DEFAULT,
                ),
            )
        ),
        path_group_seed_pool_fallback_size=_configured_count_value(
            _seed_pool_fallback_config_value(
                config,
                "size",
                config.get(
                    "path_group_seed_pool_fallback_size",
                    PATH_GROUP_SEED_POOL_FALLBACK_SIZE_DEFAULT,
                ),
            ),
            "path_group_seed_pool_fallback_size",
        ),
        path_group_seed_pool_fallback_nworst=_configured_count_value(
            _seed_pool_fallback_config_value(
                config,
                "nworst",
                config.get(
                    "path_group_seed_pool_fallback_nworst",
                    PATH_GROUP_SEED_POOL_FALLBACK_NWORST_DEFAULT,
                ),
            ),
            "path_group_seed_pool_fallback_nworst",
        ),
        timing_path_max_ordered_pins=_configured_count_value(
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
        rw_mapping_max_representative_paths_per_group=_configured_count_value(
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
        rw_mapping_max_ordered_pins_per_group=_configured_count_value(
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
        rw_mapping_max_ordered_cells_per_group=_configured_count_value(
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
        rw_mapping_max_ordered_nets_per_group=_configured_count_value(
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
        rw_mapping_max_route_branch_observations_per_group=_configured_count_value(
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
        rw_route_branch_candidate_evaluation_limit=_configured_count_value(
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
        rw_max_emitted_route_branches_per_group=_configured_count_value(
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
        rw_route_branch_diagnostic_emit_limit=_configured_count_value(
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
        rw_max_net_pips_for_branch_geometry=_configured_count_value(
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
        rw_max_branch_walk_pips=_configured_count_value(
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
        rw_hot_net_evaluation_limit=_configured_count_value(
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
        rw_max_emitted_hot_nets_per_group=_configured_count_value(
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
        rw_max_hot_net_sink_pins=_configured_count_value(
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
        rw_fanout_diagnostic_emit_limit=_configured_count_value(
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
        global_fanout_top_net_limit=_configured_count_value(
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
        rw_route_pressure_window_width_tiles=_configured_count_value(
            _route_pressure_window_dimension(
                config,
                index=0,
                default=RW_ROUTE_PRESSURE_WINDOW_WIDTH_TILES_DEFAULT,
            ),
            "rw_route_pressure_window_width_tiles",
        ),
        rw_route_pressure_window_height_tiles=_configured_count_value(
            _route_pressure_window_dimension(
                config,
                index=1,
                default=RW_ROUTE_PRESSURE_WINDOW_HEIGHT_TILES_DEFAULT,
            ),
            "rw_route_pressure_window_height_tiles",
        ),
        rw_max_route_pressure_regions=_configured_count_value(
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
        rw_max_overlap_regions_per_group=_configured_count_value(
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
        rw_clb_headroom_expansion_tiles=_configured_count_value(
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
        cross_group=CrossGroupContextConfig(
            max_shared_nets=_configured_count_value(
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
            max_diagnostic_net_samples=_configured_count_value(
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
        runtime_critical_path_count=_optional_configured_count_value(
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


def _seed_pool_fallback_config_value(
    config: Mapping[str, Any],
    key: str,
    default: Any,
) -> Any:
    seed_pool = config.get("path_group_seed_pool")
    if not isinstance(seed_pool, Mapping):
        return default
    fallback = seed_pool.get("fallback")
    if not isinstance(fallback, Mapping):
        return default
    return fallback.get(key, default)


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


def _configured_count_value(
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


def _optional_configured_count_value(
    value: Any,
    field_name: str,
    *,
    policy_name: str | None = None,
) -> int | None:
    if value is None:
        return None
    return _configured_count_value(value, field_name, policy_name=policy_name)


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


def _record_feature_warning(
    warnings: list[dict[str, Any]],
    *,
    timeline: Any | None,
    stage: str,
    error: BaseException,
) -> None:
    warning = _feature_warning(stage, error)
    warnings.append(warning)
    _timeline_event(
        timeline,
        "feature_extraction.warning",
        status="warning",
        details=warning,
        error=error,
    )


def _append_validation_warning(
    payload: dict[str, Any],
    *,
    stage: str,
    error: BaseException,
) -> None:
    warnings = list(payload.get("validation_warnings", []))
    warnings.append(_feature_warning(stage, error))
    payload["validation_warnings"] = warnings


def _feature_warning(stage: str, error: BaseException) -> dict[str, Any]:
    return {
        "stage": stage,
        "error_type": error.__class__.__name__,
        "message": str(error),
    }


def _unavailable_feature_diagnostics(stage: str, error: BaseException) -> dict[str, Any]:
    return {
        "available": False,
        "reason": "feature_calculation_failed",
        **_feature_warning(stage, error),
    }


def _candidate_snapshot_with_default_evidence_flags(
    candidate_snapshot: Mapping[str, Any],
) -> dict[str, Any]:
    snapshot = _copy_json_like(candidate_snapshot)
    groups = snapshot.get("candidate_path_groups", [])
    if not isinstance(groups, list):
        return snapshot
    default_flags = {
        "route_dominated_by_delay_split": False,
        "detour_supported_by_branch_geometry": False,
        "congestion_overlap_present": False,
        "high_fanout_branch_present": False,
        "logic_depth_extreme_relative_to_sample": False,
    }
    for group in groups:
        if not isinstance(group, dict):
            continue
        flags = group.get("derived_evidence_flags")
        if isinstance(flags, Mapping):
            updated = dict(default_flags)
            updated.update({key: bool(flags.get(key)) for key in default_flags})
            group["derived_evidence_flags"] = updated
        else:
            group["derived_evidence_flags"] = dict(default_flags)
    return snapshot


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
    *,
    rapidwright_mapping_report: Mapping[str, Any] | None = None,
    rapidwright_enrichment_report: Mapping[str, Any] | None = None,
) -> None:
    if global_context_payload.get("schema_version") != contracts.GLOBAL_CONTEXT_SCHEMA_VERSION:
        raise FeatureEvidenceExtractionError("global_context schema_version mismatch")
    _validate_feature_extraction_limits_payload(global_context_payload)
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
    path_group_creation = candidate_snapshot.get("path_group_creation")
    if not isinstance(path_group_creation, Mapping):
        raise FeatureEvidenceExtractionError("path_group_creation metadata missing")
    seed_ids = set(
        _string_sequence_or_empty(path_group_creation.get("failing_seed_path_ids"))
    )
    seed_count = _int_for_sort(path_group_creation.get("failing_seed_count"))
    current_group_id = candidate_snapshot.get("current_most_critical_group_id")
    if not groups:
        if seed_count != 0:
            raise FeatureEvidenceExtractionError(
                "non-empty seed pool produced no candidate groups"
            )
        if candidate_snapshot.get("status") not in {"no_failing_seed_paths", "no_seed_paths"}:
            raise FeatureEvidenceExtractionError(
                "zero-group snapshot must have a no-seed-paths status"
            )
    else:
        group_ids = _candidate_group_ids(candidate_snapshot)
        if not isinstance(current_group_id, str) or current_group_id not in group_ids:
            raise FeatureEvidenceExtractionError(
                "current_most_critical_group_id does not name an emitted group"
            )
        current_group = next(
            group for group in groups if group.get("candidate_group_id") == current_group_id
        )
        if current_group.get("contains_current_absolute_worst_path") is not True:
            raise FeatureEvidenceExtractionError(
                "current_most_critical_group_id does not contain the absolute worst seed"
            )
        pg0 = next(
            (
                group
                for group in groups
                if group.get("candidate_group_id") == "PG_AUTO_0"
                or group.get("group_name") == "PG_AUTO_0"
            ),
            None,
        )
        if pg0 is None or "seed_path_0001" not in set(
            pg0.get("covered_seed_path_ids", [])
        ):
            raise FeatureEvidenceExtractionError(
                "PG_AUTO_0 does not contain seed_path_0001"
            )
    cross_group_context = candidate_snapshot.get("cross_group_context")
    if not isinstance(cross_group_context, Mapping):
        raise FeatureEvidenceExtractionError("cross_group_context must be present")
    if groups and cross_group_context.get("reference_group_id") != current_group_id:
        raise FeatureEvidenceExtractionError(
            "cross_group_context.reference_group_id mismatch"
        )
    _validate_report_group_ids(
        "rapidwright_mapping_report",
        rapidwright_mapping_report,
        expected_group_ids=_candidate_group_ids(candidate_snapshot),
    )
    _validate_report_group_ids(
        "rapidwright_enrichment_report",
        rapidwright_enrichment_report,
        expected_group_ids=_candidate_group_ids(candidate_snapshot),
    )
    duplicate_keys: set[tuple[Any, ...]] = set()
    for index, group in enumerate(groups):
        if not isinstance(group, Mapping):
            raise FeatureEvidenceExtractionError(
                f"candidate_path_groups[{index}] must be an object"
            )
        _validate_final_candidate_group_shape(
            group,
            index,
            seed_ids=seed_ids,
        )
        duplicate_key = (
            group.get("group_kind"),
            tuple(sorted(_string_sequence_or_empty(group.get("covered_seed_path_ids")))),
            tuple(sorted(_string_sequence_or_empty(group.get("from_set")))),
            tuple(sorted(_string_sequence_or_empty(group.get("to_set")))),
            _mapping_value(group.get("emit_through"), "object_kind"),
            _mapping_value(group.get("emit_through"), "object_name"),
            bool(group.get("no_through_fallback")),
        )
        if duplicate_key in duplicate_keys:
            raise FeatureEvidenceExtractionError("duplicate path-group predicate found")
        duplicate_keys.add(duplicate_key)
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
    *,
    seed_ids: set[str],
) -> None:
    prefix = f"candidate_path_groups[{index}]"
    for field_name in (
        "geometry",
        "worst_path_geometry",
        "worst_path_routing",
        "worst_path_structure",
        "critical_net_reuse",
        "fanout",
        "congestion_and_pressure_overlap",
    ):
        if not isinstance(group.get(field_name), Mapping):
            raise FeatureEvidenceExtractionError(f"{prefix}.{field_name} missing")
    worst_path_routing = group.get("worst_path_routing")
    assert isinstance(worst_path_routing, Mapping)
    _non_empty_string(
        worst_path_routing.get("seed_path_id"),
        f"{prefix}.worst_path_routing.seed_path_id",
    )
    _validate_non_negative_int_fields(
        worst_path_routing,
        prefix=f"{prefix}.worst_path_routing",
        fields=(
            "path_rank",
            "route_pip_count",
            "route_tile_count",
            "routed_length_tiles",
            "max_branch_fanout",
        ),
    )
    if worst_path_routing["path_rank"] <= 0:
        raise FeatureEvidenceExtractionError(
            f"{prefix}.worst_path_routing.path_rank must be positive"
        )
    worst_path_structure = group.get("worst_path_structure")
    assert isinstance(worst_path_structure, Mapping)
    _validate_worst_path_structure_shape(
        worst_path_structure,
        f"{prefix}.worst_path_structure",
    )
    critical_net_reuse = group.get("critical_net_reuse")
    assert isinstance(critical_net_reuse, Mapping)
    _validate_critical_net_reuse_shape(
        critical_net_reuse,
        f"{prefix}.critical_net_reuse",
    )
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
    _validate_non_negative_int_fields(
        route_branch_summary,
        prefix=f"{prefix}.route_branch_summary",
        fields=(
            "candidate_branch_count",
            "candidate_evaluation_count",
            "computed_branch_count",
            "emitted_branch_count",
            "partial_route_geometry_branch_count",
        ),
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
    candidate_group_id = _non_empty_string(
        group.get("candidate_group_id"),
        f"{prefix}.candidate_group_id",
    )
    if group.get("generated_vivado_path_group_name") != candidate_group_id:
        raise FeatureEvidenceExtractionError(
            f"{prefix}.generated_vivado_path_group_name mismatch"
        )
    group_kind = _non_empty_string(group.get("group_kind"), f"{prefix}.group_kind")
    if group_kind not in {
        GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
        GROUP_KIND_EXACT_SEED_BOUNDARY,
    }:
        raise FeatureEvidenceExtractionError(f"{prefix}.group_kind unsupported")
    seed_path_id = _non_empty_string(group.get("seed_path_id"), f"{prefix}.seed_path_id")
    covered_ids = _string_sequence_or_empty(group.get("covered_seed_path_ids"))
    if seed_path_id not in set(covered_ids):
        raise FeatureEvidenceExtractionError(f"{prefix}.seed_path_id is not covered")
    if not set(covered_ids).issubset(seed_ids):
        raise FeatureEvidenceExtractionError(
            f"{prefix}.covered_seed_path_ids contains a non-seed path"
        )
    covered_paths = group.get("covered_seed_paths")
    if not isinstance(covered_paths, Sequence) or isinstance(
        covered_paths,
        (str, bytes, bytearray),
    ):
        raise FeatureEvidenceExtractionError(f"{prefix}.covered_seed_paths missing")
    for path_index, path in enumerate(covered_paths):
        if not isinstance(path, Mapping):
            raise FeatureEvidenceExtractionError(
                f"{prefix}.covered_seed_paths[{path_index}] must be an object"
            )
        path_id = _non_empty_string(
            path.get("path_id"),
            f"{prefix}.covered_seed_paths[{path_index}].path_id",
        )
        if path_id not in seed_ids:
            raise FeatureEvidenceExtractionError(
                f"{prefix}.covered_seed_paths[{path_index}] is not from seed pool"
            )
        slack = path.get("slack_ns", path.get("slack"))
        if (
            not isinstance(slack, (int, float))
            or isinstance(slack, bool)
            or not math.isfinite(float(slack))
        ):
            raise FeatureEvidenceExtractionError(
                f"{prefix}.covered_seed_paths[{path_index}].slack_ns invalid"
            )
    if _int_for_sort(group.get("covered_seed_count")) != len(covered_ids):
        raise FeatureEvidenceExtractionError(f"{prefix}.covered_seed_count mismatch")
    from_set = _string_sequence_or_empty(group.get("from_set"))
    to_set = _string_sequence_or_empty(group.get("to_set"))
    if not from_set:
        raise FeatureEvidenceExtractionError(f"{prefix}.from_set empty")
    if not to_set:
        raise FeatureEvidenceExtractionError(f"{prefix}.to_set empty")
    group_width = _int_for_sort(group.get("group_width"))
    max_group_width = _int_for_sort(group.get("max_group_width"))
    if group_width != len(from_set) * len(to_set):
        raise FeatureEvidenceExtractionError(f"{prefix}.group_width mismatch")
    if max_group_width <= 0 or group_width > max_group_width:
        raise FeatureEvidenceExtractionError(f"{prefix}.group_width exceeds cap")
    emit_through = group.get("emit_through")
    if group_kind == GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER:
        if not isinstance(emit_through, Mapping):
            raise FeatureEvidenceExtractionError(f"{prefix}.emit_through missing")
        _non_empty_string(emit_through.get("object_kind"), f"{prefix}.emit_through.object_kind")
        _non_empty_string(emit_through.get("object_name"), f"{prefix}.emit_through.object_name")
    if group_kind == GROUP_KIND_EXACT_SEED_BOUNDARY:
        if group.get("no_through_fallback") is not True:
            raise FeatureEvidenceExtractionError(
                f"{prefix}.no_through_fallback must be true"
            )
        if emit_through is not None:
            raise FeatureEvidenceExtractionError(
                f"{prefix}.exact_seed_boundary must not have emit_through"
            )
        if len(covered_ids) != 1:
            raise FeatureEvidenceExtractionError(
                f"{prefix}.exact_seed_boundary must cover one seed path"
            )
    group_path_command = group.get("group_path_command")
    if not isinstance(group_path_command, str) or "group_path" not in group_path_command:
        raise FeatureEvidenceExtractionError(f"{prefix}.group_path_command missing")
    cleanup_command = group.get("cleanup_group_path_command")
    if not isinstance(cleanup_command, str) or "group_path -default" not in cleanup_command:
        raise FeatureEvidenceExtractionError(
            f"{prefix}.cleanup_group_path_command missing"
        )
    if group_kind == GROUP_KIND_EXACT_SEED_BOUNDARY and "-through" in group_path_command:
        raise FeatureEvidenceExtractionError(
            f"{prefix}.exact_seed_boundary group_path_command contains -through"
        )
    if group_kind == GROUP_KIND_EXACT_SEED_BOUNDARY and "-through" in cleanup_command:
        raise FeatureEvidenceExtractionError(
            f"{prefix}.exact_seed_boundary cleanup Tcl contains -through"
        )
    evidence_limits = group.get("evidence_limits")
    if not isinstance(evidence_limits, Mapping):
        raise FeatureEvidenceExtractionError(f"{prefix}.evidence_limits missing")
    if evidence_limits.get("source") not in {
        "Vivado timing path export",
        "Vivado failing seed path group predicate",
    }:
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
    if branch_extraction.get("source") not in {
        "Vivado timing path adjacent pin pairs",
        "RapidWright seed-path branch extraction",
    }:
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
    if not isinstance(route_branch_evaluation_limits, Mapping):
        raise FeatureEvidenceExtractionError(
            f"{prefix}.evidence_limits.route_branch_evaluation_limits missing"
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
    if fanout_limits.get("source") not in {
        "RapidWright hot-net fanout sink scans",
        "RapidWright netlist/connectivity",
    }:
        raise FeatureEvidenceExtractionError(
            f"{prefix}.evidence_limits.fanout_limits.source mismatch"
        )
    _validate_non_negative_int_fields(
        fanout_limits,
        prefix=f"{prefix}.evidence_limits.fanout_limits",
        fields=(
            "hot_net_evaluation_limit",
            "max_emitted_hot_nets",
            "max_sink_pins_per_hot_net",
            "hot_net_candidates_count",
            "hot_net_evaluation_count",
        ),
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
    if limits_payload.get("status") != "configured_values":
        raise FeatureEvidenceExtractionError(
            "feature_extraction_limits.status must be configured_values"
        )
    limits = limits_payload.get("limits")
    if not isinstance(limits, Mapping):
        raise FeatureEvidenceExtractionError("feature_extraction_limits.limits missing")
    required = (
        "max_paths",
        "nworst",
        "top_k_candidate_groups",
        "path_group_seed_pool_size",
        "path_group_seed_pool_nworst",
        "timing_path_max_ordered_pins",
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
        "rw_max_overlap_regions_per_group",
        "rw_clb_headroom_expansion_tiles",
        "cross_group_max_shared_nets",
        "cross_group_max_diagnostic_net_samples",
        "derived_evidence_flag_trigger_sample_limit",
        "runtime_critical_path_count",
    )
    for field_name in required:
        entry = limits.get(field_name)
        if not isinstance(entry, Mapping):
            raise FeatureEvidenceExtractionError(
                f"feature_extraction_limits.{field_name} missing"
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


def _validate_report_group_ids(
    report_name: str,
    report: Mapping[str, Any] | None,
    *,
    expected_group_ids: Sequence[str],
) -> None:
    if report is None:
        return
    groups = report.get("candidate_groups", [])
    if not isinstance(groups, Sequence) or isinstance(groups, (str, bytes, bytearray)):
        raise FeatureEvidenceExtractionError(f"{report_name}.candidate_groups missing")
    actual_ids = [
        str(group.get("candidate_group_id"))
        for group in groups
        if isinstance(group, Mapping) and isinstance(group.get("candidate_group_id"), str)
    ]
    if sorted(actual_ids) != sorted(expected_group_ids):
        raise FeatureEvidenceExtractionError(f"{report_name} group ids mismatch")


def _validate_worst_path_structure_shape(
    structure: Mapping[str, Any],
    prefix: str,
) -> None:
    counts = structure.get("cell_type_counts")
    if not isinstance(counts, Mapping):
        raise FeatureEvidenceExtractionError(f"{prefix}.cell_type_counts missing")
    _validate_exact_keys(counts, RW_STRUCTURE_CELL_CATEGORIES, f"{prefix}.cell_type_counts")
    count_values = {
        category: _non_negative_int(
            counts.get(category),
            f"{prefix}.cell_type_counts.{category}",
        )
        for category in RW_STRUCTURE_CELL_CATEGORIES
    }
    longest_lut_chain = _non_negative_int(
        structure.get("longest_lut_chain"),
        f"{prefix}.longest_lut_chain",
    )
    longest_carry_chain = _non_negative_int(
        structure.get("longest_carry_chain"),
        f"{prefix}.longest_carry_chain",
    )
    hard_counts = structure.get("hard_block_counts_on_path")
    if not isinstance(hard_counts, Mapping):
        raise FeatureEvidenceExtractionError(
            f"{prefix}.hard_block_counts_on_path missing"
        )
    _validate_exact_keys(
        hard_counts,
        RW_STRUCTURE_HARD_BLOCK_CATEGORIES,
        f"{prefix}.hard_block_counts_on_path",
    )
    for category in RW_STRUCTURE_HARD_BLOCK_CATEGORIES:
        hard_count = _non_negative_int(
            hard_counts.get(category),
            f"{prefix}.hard_block_counts_on_path.{category}",
        )
        if hard_count != count_values[category]:
            raise FeatureEvidenceExtractionError(
                f"{prefix}.hard_block_counts_on_path.{category} mismatch"
            )
    if longest_lut_chain > count_values["lut"]:
        raise FeatureEvidenceExtractionError(f"{prefix}.longest_lut_chain invalid")
    if longest_carry_chain > count_values["carry"]:
        raise FeatureEvidenceExtractionError(f"{prefix}.longest_carry_chain invalid")
    for field_name in ("startpoint_cell_type", "endpoint_cell_type"):
        category = _non_empty_string(structure.get(field_name), f"{prefix}.{field_name}")
        if category not in RW_STRUCTURE_CELL_CATEGORIES:
            raise FeatureEvidenceExtractionError(f"{prefix}.{field_name} invalid")


def _validate_critical_net_reuse_shape(
    reuse: Mapping[str, Any],
    prefix: str,
) -> None:
    fraction = _finite_number(
        reuse.get("top_net_path_fraction"),
        f"{prefix}.top_net_path_fraction",
    )
    if fraction < 0.0 or fraction > 1.0:
        raise FeatureEvidenceExtractionError(
            f"{prefix}.top_net_path_fraction must be in [0, 1]"
        )
    fanout = _non_negative_int(reuse.get("top_net_fanout"), f"{prefix}.top_net_fanout")
    bbox = _critical_reuse_bbox(
        reuse.get("top_net_load_bbox_tiles"),
        f"{prefix}.top_net_load_bbox_tiles",
    )
    spread = _non_negative_int(
        reuse.get("top_net_load_spread_tiles"),
        f"{prefix}.top_net_load_spread_tiles",
    )
    expected_spread = (bbox["xmax"] - bbox["xmin"]) + (bbox["ymax"] - bbox["ymin"])
    if spread != expected_spread:
        raise FeatureEvidenceExtractionError(
            f"{prefix}.top_net_load_spread_tiles mismatch"
        )
    zero_bbox = all(bbox[key] == 0 for key in ("xmin", "xmax", "ymin", "ymax"))
    if fraction == 0.0:
        if fanout != 0 or spread != 0 or not zero_bbox:
            raise FeatureEvidenceExtractionError(f"{prefix} zero case is inconsistent")
    elif fanout <= 0:
        raise FeatureEvidenceExtractionError(
            f"{prefix}.top_net_fanout must be positive for nonzero reuse"
        )


def _critical_reuse_bbox(value: Any, prefix: str) -> dict[str, int]:
    if not isinstance(value, Mapping):
        raise FeatureEvidenceExtractionError(f"{prefix} missing")
    has_internal = all(key in value for key in ("xmin", "xmax", "ymin", "ymax"))
    has_final = all(key in value for key in ("min_x", "max_x", "min_y", "max_y"))
    if has_internal:
        xmin_key, xmax_key, ymin_key, ymax_key = "xmin", "xmax", "ymin", "ymax"
    elif has_final:
        xmin_key, xmax_key, ymin_key, ymax_key = "min_x", "max_x", "min_y", "max_y"
    else:
        raise FeatureEvidenceExtractionError(f"{prefix} has invalid key shape")
    bbox = {
        "xmin": _non_negative_int(value.get(xmin_key), f"{prefix}.{xmin_key}"),
        "xmax": _non_negative_int(value.get(xmax_key), f"{prefix}.{xmax_key}"),
        "ymin": _non_negative_int(value.get(ymin_key), f"{prefix}.{ymin_key}"),
        "ymax": _non_negative_int(value.get(ymax_key), f"{prefix}.{ymax_key}"),
    }
    if bbox["xmax"] < bbox["xmin"] or bbox["ymax"] < bbox["ymin"]:
        raise FeatureEvidenceExtractionError(f"{prefix} bounds are inverted")
    return bbox


def _validate_exact_keys(
    payload: Mapping[str, Any],
    expected_keys: Sequence[str],
    prefix: str,
) -> None:
    actual = set(payload.keys())
    expected = set(expected_keys)
    if actual != expected:
        raise FeatureEvidenceExtractionError(
            f"{prefix} keys mismatch; missing={sorted(expected - actual)!r} "
            f"extra={sorted(actual - expected)!r}"
        )


def _finite_number(value: Any, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise FeatureEvidenceExtractionError(f"{field_name} must be a finite number")
    result = float(value)
    if not math.isfinite(result):
        raise FeatureEvidenceExtractionError(f"{field_name} must be finite")
    return result


def _validate_non_negative_int_fields(
    payload: Mapping[str, Any],
    *,
    prefix: str,
    fields: Sequence[str],
) -> None:
    for field_name in fields:
        value = payload.get(field_name)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise FeatureEvidenceExtractionError(f"{prefix}.{field_name} invalid")


def _string_sequence_or_empty(value: Any) -> list[str]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        return []
    return [str(item) for item in value if isinstance(item, str) and item.strip()]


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
