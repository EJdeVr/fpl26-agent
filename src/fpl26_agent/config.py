from __future__ import annotations

import math
import os
import sysconfig
from copy import deepcopy
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Mapping

import yaml

from fpl26_agent.feature_extraction_limits import validate_feature_extraction_limit

ThreadBudgetSetting = int | Literal["auto"]

LLM_PROMPT_MODES = {
    "full",
    "no_temp_no_path_choose",
    "directive_only_no_temp",
    "directive_only_no_temp_light",
}


@dataclass(frozen=True)
class PathConfig:
    output_root: Path
    scratch_root: Path
    artifact_root: Path
    log_root: Path
    official_output_name: str
    scratch_prefix: str


@dataclass(frozen=True)
class ResourceConfig:
    logical_cores: ThreadBudgetSetting
    reserve_cores: int


@dataclass(frozen=True)
class VivadoConfig:
    executable: str
    startup_timeout_sec: int
    command_timeout_sec: int
    max_threads: ThreadBudgetSetting


@dataclass(frozen=True)
class RwWorkerConfig:
    java_executable: str
    classpath: tuple[Path, ...]
    jvm_args: tuple[str, ...]
    main_class: str
    startup_timeout_sec: int
    request_timeout_sec: int
    checkpoint_timeout_sec: int
    feature_timeout_sec: int


@dataclass(frozen=True)
class FeatureExtractionConfig:
    critical_path_count: int
    high_fanout_min: int
    nworst: int = 20
    top_k_candidate_groups: int = 8
    path_group_seed_pool_size: int = 500
    path_group_seed_pool_nworst: int = 500
    path_group_seed_pool_unique_pins: bool = True
    path_group_seed_pool_unique_probe_timeout_sec: int = 180
    path_group_seed_pool_fallback_size: int = 1000
    path_group_seed_pool_fallback_nworst: int = 1
    timing_path_max_ordered_pins: int = 4096
    rw_mapping_max_representative_paths_per_group: int = 256
    rw_mapping_max_ordered_pins_per_group: int = 8192
    rw_mapping_max_ordered_cells_per_group: int = 8192
    rw_mapping_max_ordered_nets_per_group: int = 8192
    rw_mapping_max_route_branch_observations_per_group: int = 8192
    rw_route_branch_candidate_evaluation_limit: int = 256
    rw_max_emitted_route_branches_per_group: int = 64
    rw_route_branch_diagnostic_emit_limit: int = 1024
    rw_max_net_pips_for_branch_geometry: int = 65536
    rw_max_branch_walk_pips: int = 32768
    rw_hot_net_evaluation_limit: int = 128
    rw_max_emitted_hot_nets_per_group: int = 32
    rw_max_hot_net_sink_pins: int = 8192
    rw_fanout_diagnostic_emit_limit: int = 1024
    global_fanout_top_net_limit: int = 64
    rw_route_pressure_window_width_tiles: int = 5
    rw_route_pressure_window_height_tiles: int = 5
    rw_max_route_pressure_regions: int = 25
    rw_max_overlap_regions_per_group: int = 25
    rw_clb_headroom_expansion_tiles: int = 8
    cross_group_max_shared_nets: int = 32
    cross_group_max_diagnostic_net_samples: int = 16
    derived_evidence_flag_trigger_sample_limit: int = 8

    def __post_init__(self) -> None:
        validate_feature_extraction_limit(
            self.critical_path_count,
            "feature_extraction.critical_path_count",
            policy_name="critical_path_count",
        )
        if not isinstance(self.high_fanout_min, int) or isinstance(
            self.high_fanout_min,
            bool,
        ):
            raise ValueError("feature_extraction.high_fanout_min must be an integer")
        if self.high_fanout_min < 0:
            raise ValueError("feature_extraction.high_fanout_min must be non-negative")
        for field_name, policy_name in (
            ("nworst", "nworst"),
            ("top_k_candidate_groups", "top_k_candidate_groups"),
            ("path_group_seed_pool_size", "path_group_seed_pool_size"),
            ("path_group_seed_pool_nworst", "path_group_seed_pool_nworst"),
            (
                "path_group_seed_pool_fallback_size",
                "path_group_seed_pool_fallback_size",
            ),
            (
                "path_group_seed_pool_fallback_nworst",
                "path_group_seed_pool_fallback_nworst",
            ),
            ("timing_path_max_ordered_pins", "timing_path_max_ordered_pins"),
            (
                "rw_mapping_max_representative_paths_per_group",
                "rw_mapping_max_representative_paths_per_group",
            ),
            ("rw_mapping_max_ordered_pins_per_group", "rw_mapping_max_ordered_pins_per_group"),
            ("rw_mapping_max_ordered_cells_per_group", "rw_mapping_max_ordered_cells_per_group"),
            ("rw_mapping_max_ordered_nets_per_group", "rw_mapping_max_ordered_nets_per_group"),
            (
                "rw_mapping_max_route_branch_observations_per_group",
                "rw_mapping_max_route_branch_observations_per_group",
            ),
            (
                "rw_route_branch_candidate_evaluation_limit",
                "rw_route_branch_candidate_evaluation_limit",
            ),
            (
                "rw_max_emitted_route_branches_per_group",
                "rw_max_emitted_route_branches_per_group",
            ),
            ("rw_route_branch_diagnostic_emit_limit", "rw_route_branch_diagnostic_emit_limit"),
            ("rw_max_net_pips_for_branch_geometry", "rw_max_net_pips_for_branch_geometry"),
            ("rw_max_branch_walk_pips", "rw_max_branch_walk_pips"),
            ("rw_hot_net_evaluation_limit", "rw_hot_net_evaluation_limit"),
            ("rw_max_emitted_hot_nets_per_group", "rw_max_emitted_hot_nets_per_group"),
            ("rw_max_hot_net_sink_pins", "rw_max_hot_net_sink_pins"),
            ("rw_fanout_diagnostic_emit_limit", "rw_fanout_diagnostic_emit_limit"),
            ("global_fanout_top_net_limit", "global_fanout_top_net_limit"),
            ("rw_route_pressure_window_width_tiles", "rw_route_pressure_window_width_tiles"),
            ("rw_route_pressure_window_height_tiles", "rw_route_pressure_window_height_tiles"),
            ("rw_max_route_pressure_regions", "rw_max_route_pressure_regions"),
            ("rw_max_overlap_regions_per_group", "rw_max_overlap_regions_per_group"),
            ("rw_clb_headroom_expansion_tiles", "rw_clb_headroom_expansion_tiles"),
            ("cross_group_max_shared_nets", "cross_group_max_shared_nets"),
            (
                "cross_group_max_diagnostic_net_samples",
                "cross_group_max_diagnostic_net_samples",
            ),
            (
                "derived_evidence_flag_trigger_sample_limit",
                "derived_evidence_flag_trigger_sample_limit",
            ),
        ):
            validate_feature_extraction_limit(
                getattr(self, field_name),
                f"feature_extraction.{field_name}",
                policy_name=policy_name,
            )
        if not isinstance(self.path_group_seed_pool_unique_pins, bool):
            raise ValueError(
                "feature_extraction.path_group_seed_pool.unique_pins "
                "must be a boolean"
            )
        if (
            not isinstance(self.path_group_seed_pool_unique_probe_timeout_sec, int)
            or isinstance(self.path_group_seed_pool_unique_probe_timeout_sec, bool)
            or self.path_group_seed_pool_unique_probe_timeout_sec <= 0
        ):
            raise ValueError(
                "feature_extraction.path_group_seed_pool.unique_probe_timeout_sec "
                "must be positive"
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "critical_path_count": self.critical_path_count,
            "high_fanout_min": self.high_fanout_min,
            "nworst": self.nworst,
            "top_k_candidate_groups": self.top_k_candidate_groups,
            "path_group_seed_pool": {
                "size": self.path_group_seed_pool_size,
                "nworst": self.path_group_seed_pool_nworst,
                "unique_pins": self.path_group_seed_pool_unique_pins,
                "unique_probe_timeout_sec": (
                    self.path_group_seed_pool_unique_probe_timeout_sec
                ),
                "fallback": {
                    "size": self.path_group_seed_pool_fallback_size,
                    "nworst": self.path_group_seed_pool_fallback_nworst,
                },
            },
            "timing_path_object_export": {
                "max_ordered_pins": self.timing_path_max_ordered_pins,
            },
            "rapidwright_mapping_payload": {
                "max_representative_paths_per_group": (
                    self.rw_mapping_max_representative_paths_per_group
                ),
                "max_ordered_pins_per_group": self.rw_mapping_max_ordered_pins_per_group,
                "max_ordered_cells_per_group": self.rw_mapping_max_ordered_cells_per_group,
                "max_ordered_nets_per_group": self.rw_mapping_max_ordered_nets_per_group,
                "max_route_branch_observations_per_group": (
                    self.rw_mapping_max_route_branch_observations_per_group
                ),
            },
            "rapidwright_route_branch_evaluation": {
                "candidate_evaluation_limit": (
                    self.rw_route_branch_candidate_evaluation_limit
                ),
                "max_emitted_route_branches_per_group": (
                    self.rw_max_emitted_route_branches_per_group
                ),
                "diagnostic_emit_limit": self.rw_route_branch_diagnostic_emit_limit,
            },
            "rapidwright_route_geometry": {
                "max_net_pips_for_branch_geometry": (
                    self.rw_max_net_pips_for_branch_geometry
                ),
                "max_branch_walk_pips": self.rw_max_branch_walk_pips,
            },
            "rapidwright_fanout": {
                "hot_net_evaluation_limit": self.rw_hot_net_evaluation_limit,
                "max_emitted_hot_nets_per_group": (
                    self.rw_max_emitted_hot_nets_per_group
                ),
                "max_hot_net_sink_pins": self.rw_max_hot_net_sink_pins,
                "diagnostic_emit_limit": self.rw_fanout_diagnostic_emit_limit,
                "global_context_top_net_limit": self.global_fanout_top_net_limit,
            },
            "rapidwright_route_pressure": {
                "window_size_tiles": [
                    self.rw_route_pressure_window_width_tiles,
                    self.rw_route_pressure_window_height_tiles,
                ],
                "max_route_pressure_regions": self.rw_max_route_pressure_regions,
                "max_overlap_regions_per_group": self.rw_max_overlap_regions_per_group,
            },
            "rapidwright_geometry": {
                "clb_headroom_expansion_tiles": self.rw_clb_headroom_expansion_tiles,
            },
            "cross_group": {
                "max_shared_nets": self.cross_group_max_shared_nets,
                "max_diagnostic_net_samples": self.cross_group_max_diagnostic_net_samples,
            },
            "derived_evidence_flags": {
                "diagnostic_trigger_sample_limit": (
                    self.derived_evidence_flag_trigger_sample_limit
                ),
            },
        }


@dataclass(frozen=True)
class PolicyThresholds:
    shared_net_count_top20_min: int
    fanout_cluster_score_min: float
    routing_dominated_net_delay_fraction_min: float
    detour_ratio_min: float
    moderate_spread_tiles_mean_max: float
    near_zero_wns_abs_ns_max: float
    strong_hold_margin_ns_min: float
    llm_action_score_margin_max: float
    llm_disable_time_remaining_sec: int

    def to_dict(self) -> dict[str, int | float]:
        return {
            "shared_net_count_top20_min": self.shared_net_count_top20_min,
            "fanout_cluster_score_min": self.fanout_cluster_score_min,
            "routing_dominated_net_delay_fraction_min": (
                self.routing_dominated_net_delay_fraction_min
            ),
            "detour_ratio_min": self.detour_ratio_min,
            "moderate_spread_tiles_mean_max": self.moderate_spread_tiles_mean_max,
            "near_zero_wns_abs_ns_max": self.near_zero_wns_abs_ns_max,
            "strong_hold_margin_ns_min": self.strong_hold_margin_ns_min,
            "llm_action_score_margin_max": self.llm_action_score_margin_max,
            "llm_disable_time_remaining_sec": self.llm_disable_time_remaining_sec,
        }


@dataclass(frozen=True)
class LoggingConfig:
    level: str
    json: bool


@dataclass(frozen=True)
class RuntimeConfig:
    run_wall_time_limit_sec: int
    no_promotion_attempt_limit: int


@dataclass(frozen=True)
class LlmConfig:
    enabled: bool
    backend: str
    debug: bool
    prompt_timeout_sec: int
    prompt_rolling_window_max_tokens: int
    prompt_rolling_window_chars_per_token: float
    codex_cli_executable: str
    codex_reasoning_effort: str
    openrouter_api_key: str | None
    openrouter_model: str
    openrouter_reasoning_effort: str
    openrouter_api_url: str
    max_feature_request_rounds_per_iteration: int
    prompt_mode: str


@dataclass(frozen=True)
class AgentConfig:
    schema_version: int
    contest_clock: str
    paths: PathConfig
    resources: ResourceConfig
    vivado: VivadoConfig
    rw_worker: RwWorkerConfig
    feature_extraction: FeatureExtractionConfig
    policy: PolicyThresholds
    logging: LoggingConfig
    runtime: RuntimeConfig
    llm: LlmConfig
    repo_root: Path
    config_path: Path
    benchmark_id: str | None = None
    benchmark_overrides_path: Path | None = None
    benchmark_override_applied: bool = False


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def default_config_path() -> Path:
    return repo_root() / "configs" / "default.yaml"


def default_benchmark_overrides_path() -> Path:
    return repo_root() / "configs" / "public_benchmarks.yaml"


def load_config(
    config_path: str | Path | None = None,
    *,
    benchmark_id: str | None = None,
    benchmark_overrides_path: str | Path | None = None,
) -> AgentConfig:
    path = Path(config_path) if config_path is not None else default_config_path()
    path = path.expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Config file not found: {path}")

    raw = _load_yaml_mapping(path)
    raw, applied, overrides_path = _apply_benchmark_override(
        raw,
        benchmark_id=benchmark_id,
        override_path=benchmark_overrides_path,
    )
    root = repo_root()

    schema_version = _require_int(raw, "schema_version")
    if schema_version != 1:
        raise ValueError(f"Unsupported config schema_version: {schema_version}")

    contest_clock = _require_nonempty_str(raw, "contest_clock")
    paths_raw = _require_mapping(raw, "paths")
    resources_raw = _optional_mapping(raw, "resources")
    vivado_raw = _require_mapping(raw, "vivado")
    rw_worker_raw = _require_mapping(raw, "rw_worker")
    feature_extraction_raw = _require_mapping(raw, "feature_extraction")
    path_group_seed_pool_raw = _optional_mapping(
        feature_extraction_raw,
        "path_group_seed_pool",
    )
    path_group_seed_pool_fallback_raw = _optional_mapping(
        path_group_seed_pool_raw,
        "fallback",
    )
    timing_path_object_export_raw = _optional_mapping(
        feature_extraction_raw,
        "timing_path_object_export",
    )
    rw_mapping_payload_raw = _optional_mapping(
        feature_extraction_raw,
        "rapidwright_mapping_payload",
    )
    rw_route_branch_raw = _optional_mapping(
        feature_extraction_raw,
        "rapidwright_route_branch_evaluation",
    )
    rw_route_geometry_raw = _optional_mapping(
        feature_extraction_raw,
        "rapidwright_route_geometry",
    )
    rw_fanout_raw = _optional_mapping(feature_extraction_raw, "rapidwright_fanout")
    rw_route_pressure_raw = _optional_mapping(
        feature_extraction_raw,
        "rapidwright_route_pressure",
    )
    rw_geometry_raw = _optional_mapping(
        feature_extraction_raw,
        "rapidwright_geometry",
    )
    cross_group_raw = _optional_mapping(feature_extraction_raw, "cross_group")
    derived_evidence_flags_raw = _optional_mapping(
        feature_extraction_raw,
        "derived_evidence_flags",
    )
    policy_raw = _require_mapping(raw, "policy")
    logging_raw = _require_mapping(raw, "logging")
    runtime_raw = _optional_mapping(raw, "runtime")
    llm_raw = _optional_mapping(raw, "llm")

    return AgentConfig(
        schema_version=schema_version,
        contest_clock=contest_clock,
        paths=PathConfig(
            output_root=_resolve_config_path(paths_raw, "output_root", root),
            scratch_root=_resolve_config_path(paths_raw, "scratch_root", root),
            artifact_root=_resolve_config_path(paths_raw, "artifact_root", root),
            log_root=_resolve_config_path(paths_raw, "log_root", root),
            official_output_name=_require_nonempty_str(paths_raw, "official_output_name"),
            scratch_prefix=_require_nonempty_str(paths_raw, "scratch_prefix"),
        ),
        resources=ResourceConfig(
            logical_cores=_require_thread_budget_setting(
                resources_raw,
                "logical_cores",
                default="auto",
            ),
            reserve_cores=_require_nonnegative_int_with_default(
                resources_raw,
                "reserve_cores",
                default=0,
            ),
        ),
        vivado=VivadoConfig(
            executable=_require_nonempty_str(vivado_raw, "executable"),
            startup_timeout_sec=_require_positive_int(vivado_raw, "startup_timeout_sec"),
            command_timeout_sec=_require_positive_int(vivado_raw, "command_timeout_sec"),
            max_threads=_require_thread_budget_setting(
                vivado_raw,
                "max_threads",
                default="auto",
            ),
        ),
        rw_worker=RwWorkerConfig(
            java_executable=_require_nonempty_str(rw_worker_raw, "java_executable"),
            classpath=_resolve_classpath(rw_worker_raw, root),
            jvm_args=_optional_string_tuple(rw_worker_raw, "jvm_args"),
            main_class=_require_nonempty_str(rw_worker_raw, "main_class"),
            startup_timeout_sec=_require_positive_int(rw_worker_raw, "startup_timeout_sec"),
            request_timeout_sec=_require_positive_int(rw_worker_raw, "request_timeout_sec"),
            checkpoint_timeout_sec=_require_positive_int(
                rw_worker_raw, "checkpoint_timeout_sec"
            ),
            feature_timeout_sec=_require_positive_int(
                rw_worker_raw, "feature_timeout_sec"
            ),
        ),
        feature_extraction=FeatureExtractionConfig(
            critical_path_count=validate_feature_extraction_limit(
                _require_positive_int(feature_extraction_raw, "critical_path_count"),
                "feature_extraction.critical_path_count",
                policy_name="critical_path_count",
            ),
            high_fanout_min=_require_nonnegative_int(
                feature_extraction_raw, "high_fanout_min"
            ),
            nworst=_optional_positive_int(feature_extraction_raw, "nworst", default=20),
            top_k_candidate_groups=_optional_positive_int(
                feature_extraction_raw,
                "top_k_candidate_groups",
                default=8,
            ),
            path_group_seed_pool_size=_optional_positive_int(
                path_group_seed_pool_raw,
                "size",
                default=_optional_positive_int(
                    feature_extraction_raw,
                    "path_group_seed_pool_size",
                    default=500,
                ),
            ),
            path_group_seed_pool_nworst=_optional_positive_int(
                path_group_seed_pool_raw,
                "nworst",
                default=_optional_positive_int(
                    feature_extraction_raw,
                    "path_group_seed_pool_nworst",
                    default=500,
                ),
            ),
            path_group_seed_pool_unique_pins=_optional_bool(
                path_group_seed_pool_raw,
                "unique_pins",
                default=True,
            ),
            path_group_seed_pool_unique_probe_timeout_sec=_optional_positive_int(
                path_group_seed_pool_raw,
                "unique_probe_timeout_sec",
                default=_optional_positive_int(
                    feature_extraction_raw,
                    "path_group_seed_pool_unique_probe_timeout_sec",
                    default=180,
                ),
            ),
            path_group_seed_pool_fallback_size=_optional_positive_int(
                path_group_seed_pool_fallback_raw,
                "size",
                default=_optional_positive_int(
                    feature_extraction_raw,
                    "path_group_seed_pool_fallback_size",
                    default=1000,
                ),
            ),
            path_group_seed_pool_fallback_nworst=_optional_positive_int(
                path_group_seed_pool_fallback_raw,
                "nworst",
                default=_optional_positive_int(
                    feature_extraction_raw,
                    "path_group_seed_pool_fallback_nworst",
                    default=1,
                ),
            ),
            timing_path_max_ordered_pins=_optional_positive_int(
                timing_path_object_export_raw,
                "max_ordered_pins",
                default=4096,
            ),
            rw_mapping_max_representative_paths_per_group=_optional_positive_int(
                rw_mapping_payload_raw,
                "max_representative_paths_per_group",
                default=256,
            ),
            rw_mapping_max_ordered_pins_per_group=_optional_positive_int(
                rw_mapping_payload_raw,
                "max_ordered_pins_per_group",
                default=8192,
            ),
            rw_mapping_max_ordered_cells_per_group=_optional_positive_int(
                rw_mapping_payload_raw,
                "max_ordered_cells_per_group",
                default=8192,
            ),
            rw_mapping_max_ordered_nets_per_group=_optional_positive_int(
                rw_mapping_payload_raw,
                "max_ordered_nets_per_group",
                default=8192,
            ),
            rw_mapping_max_route_branch_observations_per_group=_optional_positive_int(
                rw_mapping_payload_raw,
                "max_route_branch_observations_per_group",
                default=8192,
            ),
            rw_route_branch_candidate_evaluation_limit=_optional_positive_int(
                rw_route_branch_raw,
                "candidate_evaluation_limit",
                default=256,
            ),
            rw_max_emitted_route_branches_per_group=_optional_positive_int(
                rw_route_branch_raw,
                "max_emitted_route_branches_per_group",
                default=64,
            ),
            rw_route_branch_diagnostic_emit_limit=_optional_positive_int(
                rw_route_branch_raw,
                "diagnostic_emit_limit",
                default=1024,
            ),
            rw_max_net_pips_for_branch_geometry=_optional_positive_int(
                rw_route_geometry_raw,
                "max_net_pips_for_branch_geometry",
                default=65536,
            ),
            rw_max_branch_walk_pips=_optional_positive_int(
                rw_route_geometry_raw,
                "max_branch_walk_pips",
                default=32768,
            ),
            rw_hot_net_evaluation_limit=_optional_positive_int(
                rw_fanout_raw,
                "hot_net_evaluation_limit",
                default=128,
            ),
            rw_max_emitted_hot_nets_per_group=_optional_positive_int(
                rw_fanout_raw,
                "max_emitted_hot_nets_per_group",
                default=32,
            ),
            rw_max_hot_net_sink_pins=_optional_positive_int(
                rw_fanout_raw,
                "max_hot_net_sink_pins",
                default=8192,
            ),
            rw_fanout_diagnostic_emit_limit=_optional_positive_int(
                rw_fanout_raw,
                "diagnostic_emit_limit",
                default=1024,
            ),
            global_fanout_top_net_limit=_optional_positive_int(
                rw_fanout_raw,
                "global_context_top_net_limit",
                default=_optional_positive_int(
                    feature_extraction_raw,
                    "global_fanout_top_net_limit",
                    default=64,
                ),
            ),
            rw_route_pressure_window_width_tiles=_window_size_value(
                rw_route_pressure_raw,
                index=0,
                default=5,
            ),
            rw_route_pressure_window_height_tiles=_window_size_value(
                rw_route_pressure_raw,
                index=1,
                default=5,
            ),
            rw_max_route_pressure_regions=_optional_positive_int(
                rw_route_pressure_raw,
                "max_route_pressure_regions",
                default=25,
            ),
            rw_max_overlap_regions_per_group=_optional_positive_int(
                rw_route_pressure_raw,
                "max_overlap_regions_per_group",
                default=25,
            ),
            rw_clb_headroom_expansion_tiles=_optional_nonnegative_int(
                rw_geometry_raw,
                "clb_headroom_expansion_tiles",
                default=8,
            ),
            cross_group_max_shared_nets=_optional_positive_int(
                cross_group_raw,
                "max_shared_nets",
                default=32,
            ),
            cross_group_max_diagnostic_net_samples=_optional_positive_int(
                cross_group_raw,
                "max_diagnostic_net_samples",
                default=16,
            ),
            derived_evidence_flag_trigger_sample_limit=_optional_positive_int(
                derived_evidence_flags_raw,
                "diagnostic_trigger_sample_limit",
                default=8,
            ),
        ),
        policy=PolicyThresholds(
            shared_net_count_top20_min=_require_nonnegative_int(
                policy_raw, "shared_net_count_top20_min"
            ),
            fanout_cluster_score_min=_require_number(
                policy_raw, "fanout_cluster_score_min"
            ),
            routing_dominated_net_delay_fraction_min=_require_number(
                policy_raw, "routing_dominated_net_delay_fraction_min"
            ),
            detour_ratio_min=_require_number(policy_raw, "detour_ratio_min"),
            moderate_spread_tiles_mean_max=_require_number(
                policy_raw, "moderate_spread_tiles_mean_max"
            ),
            near_zero_wns_abs_ns_max=_require_number(
                policy_raw, "near_zero_wns_abs_ns_max"
            ),
            strong_hold_margin_ns_min=_require_number(
                policy_raw, "strong_hold_margin_ns_min"
            ),
            llm_action_score_margin_max=_require_number(
                policy_raw, "llm_action_score_margin_max"
            ),
            llm_disable_time_remaining_sec=_require_positive_int(
                policy_raw, "llm_disable_time_remaining_sec"
            ),
        ),
        logging=LoggingConfig(
            level=_require_nonempty_str(logging_raw, "level").upper(),
            json=_require_bool(logging_raw, "json"),
        ),
        runtime=RuntimeConfig(
            run_wall_time_limit_sec=_optional_positive_int(
                runtime_raw,
                "run_wall_time_limit_sec",
                default=5400,
            ),
            no_promotion_attempt_limit=_optional_positive_int(
                runtime_raw,
                "no_promotion_attempt_limit",
                default=5,
            ),
        ),
        llm=LlmConfig(
            enabled=_optional_bool(llm_raw, "enabled", default=False),
            backend=_optional_enum(
                llm_raw,
                "backend",
                default="manual",
                allowed={"manual", "codex", "openrouter"},
            ),
            debug=_optional_bool(llm_raw, "debug", default=False),
            prompt_timeout_sec=_optional_positive_int(
                llm_raw,
                "prompt_timeout_sec",
                default=120,
            ),
            prompt_rolling_window_max_tokens=_optional_positive_int(
                llm_raw,
                "prompt_rolling_window_max_tokens",
                default=300000,
            ),
            prompt_rolling_window_chars_per_token=_optional_positive_float(
                llm_raw,
                "prompt_rolling_window_chars_per_token",
                default=4.2,
            ),
            codex_cli_executable=_optional_nonempty_str(
                llm_raw,
                "codex_cli_executable",
                default="codex",
            ),
            codex_reasoning_effort=_optional_nonempty_str(
                llm_raw,
                "codex_reasoning_effort",
                default="low",
            ),
            openrouter_api_key=_optional_nonempty_str_or_none(
                llm_raw,
                "openrouter_api_key",
                default=os.environ.get("OPENROUTER_API_KEY"),
            ),
            openrouter_model=_optional_nonempty_str(
                llm_raw,
                "openrouter_model",
                default="deepseek/deepseek-v4-flash",
            ),
            openrouter_reasoning_effort=_optional_nonempty_str(
                llm_raw,
                "openrouter_reasoning_effort",
                default="high",
            ),
            openrouter_api_url=_optional_nonempty_str(
                llm_raw,
                "openrouter_api_url",
                default="https://openrouter.ai/api/v1/chat/completions",
            ),
            max_feature_request_rounds_per_iteration=_optional_positive_int(
                llm_raw,
                "max_feature_request_rounds_per_iteration",
                default=3,
            ),
            prompt_mode=_llm_prompt_mode(llm_raw),
        ),
        repo_root=root,
        config_path=path,
        benchmark_id=benchmark_id,
        benchmark_overrides_path=overrides_path,
        benchmark_override_applied=applied,
    )


def resolve_path(value: str | Path, *, base: Path | None = None) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = (base or repo_root()) / path
    return path.resolve()


def _load_yaml_mapping(path: Path) -> Mapping[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        loaded = yaml.safe_load(handle)
    if not isinstance(loaded, Mapping):
        raise ValueError(f"Config root must be a mapping: {path}")
    return loaded


def _apply_benchmark_override(
    raw: Mapping[str, Any],
    *,
    benchmark_id: str | None,
    override_path: str | Path | None,
) -> tuple[Mapping[str, Any], bool, Path | None]:
    path = (
        Path(override_path).expanduser().resolve()
        if override_path is not None
        else default_benchmark_overrides_path()
    )
    if benchmark_id is None or not path.is_file():
        return raw, False, path if path.is_file() else None
    overrides = _load_yaml_mapping(path)
    schema_version = _require_int(overrides, "schema_version")
    if schema_version != 1:
        raise ValueError(f"Unsupported benchmark override schema_version: {schema_version}")
    benchmarks = _require_mapping(overrides, "benchmarks")
    entry = benchmarks.get(benchmark_id)
    if entry is None:
        return raw, False, path
    if not isinstance(entry, Mapping):
        raise ValueError(f"Benchmark override for {benchmark_id!r} must be a mapping")
    _validate_benchmark_override(entry)
    merged = deepcopy(dict(raw))
    _deep_merge(merged, entry)
    return merged, True, path


def _deep_merge(target: dict[str, Any], override: Mapping[str, Any]) -> None:
    for key, value in override.items():
        if isinstance(value, Mapping):
            existing = target.get(key)
            if not isinstance(existing, dict):
                target[key] = deepcopy(dict(value))
            else:
                _deep_merge(existing, value)
        else:
            target[key] = value


_POLICY_OVERRIDE_KEYS = {
    "shared_net_count_top20_min",
    "fanout_cluster_score_min",
    "routing_dominated_net_delay_fraction_min",
    "detour_ratio_min",
    "moderate_spread_tiles_mean_max",
    "near_zero_wns_abs_ns_max",
    "strong_hold_margin_ns_min",
    "llm_action_score_margin_max",
    "llm_disable_time_remaining_sec",
}

_FEATURE_OVERRIDE_KEYS = {
    "critical_path_count",
    "cross_group",
    "derived_evidence_flags",
    "global_fanout_context",
    "global_fanout_top_net_limit",
    "high_fanout_min",
    "nworst",
    "path_group_seed_pool",
    "rapidwright_fanout",
    "rapidwright_geometry",
    "rapidwright_mapping_payload",
    "rapidwright_route_branch_evaluation",
    "rapidwright_route_geometry",
    "rapidwright_route_pressure",
    "timing_path_object_export",
    "top_k_candidate_groups",
}


def _validate_benchmark_override(entry: Mapping[str, Any]) -> None:
    for key, value in entry.items():
        if key == "policy":
            _validate_override_section("policy", value, _POLICY_OVERRIDE_KEYS)
        elif key == "feature_extraction":
            _validate_feature_override(value)
        else:
            raise ValueError(f"Unsupported benchmark override section: {key}")


def _validate_feature_override(value: Any) -> None:
    if not isinstance(value, Mapping):
        raise ValueError("Benchmark override section 'feature_extraction' must be a mapping")
    for key, item in value.items():
        if key not in _FEATURE_OVERRIDE_KEYS:
            raise ValueError(f"Unsupported benchmark override key: feature_extraction.{key}")


def _llm_prompt_mode(mapping: Mapping[str, Any]) -> str:
    if "prompt_mode" in mapping:
        return _optional_enum(
            mapping,
            "prompt_mode",
            default="full",
            allowed=LLM_PROMPT_MODES,
        )

    enable_choose = _optional_bool(
        mapping,
        "prompt_enable_choose_physopt",
        default=True,
    )
    if not enable_choose:
        return "directive_only_no_temp"

    enable_temporary = _optional_bool(
        mapping,
        "prompt_enable_temporary_setup_wns_target",
        default=True,
    )
    enable_path_group = _optional_bool(
        mapping,
        "prompt_enable_path_group_targeting",
        default=True,
    )
    if enable_temporary and enable_path_group:
        return "full"
    return "no_temp_no_path_choose"


def _validate_override_section(section: str, value: Any, allowed_keys: set[str]) -> None:
    if not isinstance(value, Mapping):
        raise ValueError(f"Benchmark override section {section!r} must be a mapping")
    for key in value:
        if key not in allowed_keys:
            raise ValueError(f"Unsupported benchmark override key: {section}.{key}")


def _resolve_config_path(mapping: Mapping[str, Any], key: str, base: Path) -> Path:
    return resolve_path(_require_nonempty_str(mapping, key), base=base)


def _resolve_classpath(mapping: Mapping[str, Any], base: Path) -> tuple[Path, ...]:
    value = mapping.get("classpath")
    if isinstance(value, str):
        entries: Sequence[str] = [value]
    elif isinstance(value, list) and all(isinstance(entry, str) and entry.strip() for entry in value):
        entries = value
    else:
        raise ValueError("Config key 'classpath' must be a non-empty string or list of strings")
    return tuple(_resolve_classpath_entry(entry, base) for entry in entries)


def _resolve_classpath_entry(entry: str, base: Path) -> Path:
    if entry == "rapidwright":
        return discover_rapidwright_jar()
    return resolve_path(entry, base=base)


def discover_rapidwright_jar() -> Path:
    override = os.environ.get("FPL26_RAPIDWRIGHT_JAR")
    candidates: list[Path] = []
    if override:
        candidates.append(Path(override).expanduser())
    site_packages = sysconfig.get_paths().get("purelib")
    if site_packages:
        candidates.extend(Path(site_packages).glob("rapidwright/rapidwright-*-standalone-*.jar"))
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    raise FileNotFoundError(
        "RapidWright standalone jar not found; set FPL26_RAPIDWRIGHT_JAR or install the rapidwright Python package"
    )


def _require_mapping(mapping: Mapping[str, Any], key: str) -> Mapping[str, Any]:
    value = mapping.get(key)
    if not isinstance(value, Mapping):
        raise ValueError(f"Config key '{key}' must be a mapping")
    return value


def _optional_mapping(mapping: Mapping[str, Any], key: str) -> Mapping[str, Any]:
    value = mapping.get(key, {})
    if not isinstance(value, Mapping):
        raise ValueError(f"Config key '{key}' must be a mapping")
    return value


def _require_nonempty_str(mapping: Mapping[str, Any], key: str) -> str:
    value = mapping.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Config key '{key}' must be a non-empty string")
    return value


def _optional_nonempty_str(
    mapping: Mapping[str, Any],
    key: str,
    *,
    default: str,
) -> str:
    value = mapping.get(key, default)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Config key '{key}' must be a non-empty string")
    return value


def _optional_nonempty_str_or_none(
    mapping: Mapping[str, Any],
    key: str,
    *,
    default: str | None,
) -> str | None:
    value = mapping.get(key)
    if value is None:
        value = default
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Config key '{key}' must be a non-empty string or null")
    return value.strip()


def _optional_enum(
    mapping: Mapping[str, Any],
    key: str,
    *,
    default: str,
    allowed: set[str],
) -> str:
    value = _optional_nonempty_str(mapping, key, default=default)
    if value not in allowed:
        choices = ", ".join(sorted(allowed))
        raise ValueError(f"Config key '{key}' must be one of: {choices}")
    return value


def _optional_string_tuple(mapping: Mapping[str, Any], key: str) -> tuple[str, ...]:
    value = mapping.get(key, ())
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,)
    if isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        items: list[str] = []
        for index, item in enumerate(value):
            if not isinstance(item, str) or not item.strip():
                raise ValueError(
                    f"Config key '{key}[{index}]' must be a non-empty string"
                )
            items.append(item)
        return tuple(items)
    raise ValueError(f"Config key '{key}' must be a string or list of strings")


def _require_int(mapping: Mapping[str, Any], key: str) -> int:
    value = mapping.get(key)
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"Config key '{key}' must be an integer")
    return value


def _require_positive_int(mapping: Mapping[str, Any], key: str) -> int:
    value = _require_int(mapping, key)
    if value <= 0:
        raise ValueError(f"Config key '{key}' must be positive")
    return value


def _optional_positive_int(
    mapping: Mapping[str, Any],
    key: str,
    *,
    default: int,
) -> int:
    value = mapping.get(key, default)
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"Config key '{key}' must be an integer")
    if value <= 0:
        raise ValueError(f"Config key '{key}' must be positive")
    return value


def _optional_positive_float(
    mapping: Mapping[str, Any],
    key: str,
    *,
    default: float,
) -> float:
    value = mapping.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(f"Config key '{key}' must be a number")
    value = float(value)
    if value <= 0.0:
        raise ValueError(f"Config key '{key}' must be positive")
    return value


def _optional_nonnegative_int(
    mapping: Mapping[str, Any],
    key: str,
    *,
    default: int,
) -> int:
    value = mapping.get(key, default)
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"Config key '{key}' must be an integer")
    if value < 0:
        raise ValueError(f"Config key '{key}' must be non-negative")
    return value


def _optional_positive_int_or_none(
    mapping: Mapping[str, Any],
    key: str,
) -> int | None:
    value = mapping.get(key)
    if value is None:
        return None
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"Config key '{key}' must be an integer or null")
    if value <= 0:
        raise ValueError(f"Config key '{key}' must be positive when provided")
    return value


def _window_size_value(
    mapping: Mapping[str, Any],
    *,
    index: int,
    default: int,
) -> int:
    value = mapping.get("window_size_tiles")
    if value is None:
        return default
    if (
        not isinstance(value, Sequence)
        or isinstance(value, (str, bytes, bytearray))
        or len(value) != 2
    ):
        raise ValueError("Config key 'window_size_tiles' must be a two-item list")
    item = value[index]
    if not isinstance(item, int) or isinstance(item, bool) or item <= 0:
        raise ValueError("Config key 'window_size_tiles' values must be positive integers")
    return item


def _require_nonnegative_int(mapping: Mapping[str, Any], key: str) -> int:
    value = _require_int(mapping, key)
    if value < 0:
        raise ValueError(f"Config key '{key}' must be non-negative")
    return value


def _require_nonnegative_int_with_default(
    mapping: Mapping[str, Any],
    key: str,
    *,
    default: int,
) -> int:
    value = mapping.get(key, default)
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"Config key '{key}' must be an integer")
    if value < 0:
        raise ValueError(f"Config key '{key}' must be non-negative")
    return value


def _require_thread_budget_setting(
    mapping: Mapping[str, Any],
    key: str,
    *,
    default: ThreadBudgetSetting,
) -> ThreadBudgetSetting:
    value = mapping.get(key, default)
    if isinstance(value, str) and value.strip().lower() == "auto":
        return "auto"
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return value
    raise ValueError(f"Config key '{key}' must be 'auto' or a positive integer")


def _require_number(mapping: Mapping[str, Any], key: str) -> float:
    value = mapping.get(key)
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError(f"Config key '{key}' must be a number")
    if not math.isfinite(value):
        raise ValueError(f"Config key '{key}' must be finite")
    return float(value)


def _optional_number(
    mapping: Mapping[str, Any],
    key: str,
    *,
    default: float,
) -> float:
    value = mapping.get(key, default)
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError(f"Config key '{key}' must be a number")
    if not math.isfinite(value):
        raise ValueError(f"Config key '{key}' must be finite")
    return float(value)


def _optional_bool(
    mapping: Mapping[str, Any],
    key: str,
    *,
    default: bool,
) -> bool:
    value = mapping.get(key, default)
    if not isinstance(value, bool):
        raise ValueError(f"Config key '{key}' must be a boolean")
    return value


def _require_bool(mapping: Mapping[str, Any], key: str) -> bool:
    value = mapping.get(key)
    if not isinstance(value, bool):
        raise ValueError(f"Config key '{key}' must be a boolean")
    return value
