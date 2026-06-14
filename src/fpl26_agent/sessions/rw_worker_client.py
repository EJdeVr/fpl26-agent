from __future__ import annotations

import json
import hashlib
import math
import os
import queue
import shutil
import subprocess
import threading
import time
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fpl26_agent.config import repo_root
from fpl26_agent.features.contracts import CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION
from fpl26_agent.features.rapidwright_mapping import (
    RW_MAPPING_MAX_ORDERED_CELLS_PER_GROUP_DEFAULT,
    RW_MAPPING_MAX_ORDERED_NETS_PER_GROUP_DEFAULT,
    RW_MAPPING_MAX_ORDERED_PINS_PER_GROUP_DEFAULT,
    RW_MAPPING_MAX_REPRESENTATIVE_PATHS_PER_GROUP_DEFAULT,
    RW_MAPPING_MAX_ROUTE_BRANCH_OBSERVATIONS_PER_GROUP_DEFAULT,
    RW_HOT_NET_EVALUATION_LIMIT_DEFAULT,
    RW_MAX_BRANCH_WALK_PIPS_DEFAULT,
    RW_MAX_EMITTED_HOT_NETS_PER_GROUP_DEFAULT,
    RW_MAX_EMITTED_ROUTE_BRANCHES_PER_GROUP_DEFAULT,
    RW_MAX_HOT_NET_SINK_PINS_DEFAULT,
    RW_MAX_NET_PIPS_FOR_BRANCH_GEOMETRY_DEFAULT,
    RW_MAX_OVERLAP_REGIONS_PER_GROUP_DEFAULT,
    RW_MAX_ROUTE_PRESSURE_REGIONS_DEFAULT,
    RW_CLB_HEADROOM_EXPANSION_TILES_DEFAULT,
    RW_FANOUT_DIAGNOSTIC_EMIT_LIMIT_DEFAULT,
    RW_ROUTE_BRANCH_DIAGNOSTIC_EMIT_LIMIT_DEFAULT,
    RW_ROUTE_BRANCH_CANDIDATE_EVALUATION_LIMIT_DEFAULT,
    RW_ROUTE_PRESSURE_WINDOW_HEIGHT_TILES_DEFAULT,
    RW_ROUTE_PRESSURE_WINDOW_WIDTH_TILES_DEFAULT,
    RapidWrightMappingError,
    build_path_group_predicate_mapping_payload,
    validate_design_size_features_report,
    validate_path_group_predicate_enrichment_report,
    validate_path_group_predicate_mapping_report,
    validate_route_pressure_features_report,
)
from fpl26_agent.features.path_group_branch_extraction import (
    PathGroupBranchExtractionError,
    validate_path_group_branch_extraction_report,
)
from fpl26_agent.metrics.contest_clock import ContestCriticalPath
from fpl26_agent.types import CheckpointIdentity
from fpl26_agent.validation.checkpoint_manager import fingerprint_checkpoint


PROTOCOL_VERSION = 1
CRITICAL_PATH_SOURCE = "vivado_contest_paths"
_CLUSTERED_REPLICATION_ACTION_PARAM_FIELDS = (
    "allowed_replication_types",
    "max_candidate_objects",
    "max_paths_scanned",
    "max_candidate_sinks",
    "max_sink_groups",
    "max_replicas",
    "max_cone_cells",
    "max_cone_depth",
    "max_changed_cells",
    "max_changed_nets",
    "placement_search_radius_tiles",
    "cluster_policy",
    "planning_root_generation_policy",
    "only_use_empty_sites",
    "repair_mode",
    "timeout_sec",
    "timing_estimate_enabled",
    "timing_estimate_use_for_pruning",
    "timing_estimate_strong_unfavorable_margin_ps",
    "timing_estimate_max_boundary_to_output_ratio",
    "timing_estimate_geometry_slack_ratio",
    "clustered_sandbox_enabled",
    "clustered_sandbox_worker_count",
    "clustered_sandbox_global_candidate_cap",
    "clustered_sandbox_probe_budget",
    "clustered_sandbox_close_relief_ratio",
    "clustered_sandbox_safer_destination_relief_ratio",
    "lut_min_moved_sink_fraction",
    "lut_min_moved_sinks_per_replica",
    "lut_boundary_benefit_gate_mode",
    "ff_green_fanout_threshold",
    "ff_model_eligible_min_fanout",
    "ff_large_fanout_benefit_gate_mode",
    "ff_placement_frontier_cap_per_partition",
    "short_cone_benefit_gate_mode",
    "short_cone_min_marginal_benefit_per_replica",
    "timing_estimate_pruning_mode",
    "load_relief_path_impact_enabled",
    "load_relief_min_route_span_reduction",
    "load_relief_min_fanout_drop",
    "load_relief_min_moved_branch_outlier_score",
    "load_relief_requires_timing_model",
    "short_cone_model_positive_cap_bump_enabled",
    "short_cone_model_positive_cap_bump_max_extra_replicas",
    "short_cone_model_positive_cap_bump_min_benefit_ps",
    "short_cone_model_positive_cap_bump_max_candidates",
)
_CLUSTERED_REPLICATION_INT_PARAM_FIELDS = (
    "max_candidate_objects",
    "max_paths_scanned",
    "max_candidate_sinks",
    "max_sink_groups",
    "max_replicas",
    "max_cone_cells",
    "max_cone_depth",
    "max_changed_cells",
    "max_changed_nets",
    "placement_search_radius_tiles",
    "timeout_sec",
    "clustered_sandbox_worker_count",
    "clustered_sandbox_global_candidate_cap",
    "clustered_sandbox_probe_budget",
    "lut_min_moved_sinks_per_replica",
    "ff_green_fanout_threshold",
    "ff_model_eligible_min_fanout",
    "ff_placement_frontier_cap_per_partition",
    "load_relief_min_fanout_drop",
    "short_cone_model_positive_cap_bump_max_extra_replicas",
    "short_cone_model_positive_cap_bump_max_candidates",
)
_CLUSTERED_REPLICATION_BOOL_PARAM_FIELDS = (
    "only_use_empty_sites",
    "timing_estimate_enabled",
    "timing_estimate_use_for_pruning",
    "clustered_sandbox_enabled",
    "load_relief_path_impact_enabled",
    "load_relief_requires_timing_model",
    "short_cone_model_positive_cap_bump_enabled",
)
_CLUSTERED_REPLICATION_NUMBER_PARAM_FIELDS = (
    "timing_estimate_strong_unfavorable_margin_ps",
    "timing_estimate_max_boundary_to_output_ratio",
    "timing_estimate_geometry_slack_ratio",
    "clustered_sandbox_close_relief_ratio",
    "clustered_sandbox_safer_destination_relief_ratio",
    "lut_min_moved_sink_fraction",
    "short_cone_min_marginal_benefit_per_replica",
    "load_relief_min_route_span_reduction",
    "load_relief_min_moved_branch_outlier_score",
    "short_cone_model_positive_cap_bump_min_benefit_ps",
)
_CLUSTERED_REPLICATION_MODE_PARAM_FIELDS = (
    "lut_boundary_benefit_gate_mode",
    "ff_large_fanout_benefit_gate_mode",
    "short_cone_benefit_gate_mode",
)
_CLUSTERED_REPLICATION_BENEFIT_GATE_MODES = {
    "hard",
    "timing_prune_only",
    "score_only",
}
_CLUSTERED_REPLICATION_TIMING_PRUNING_MODES = {
    "strong_only",
    "boundary_hard",
    "score_only",
}
_CLUSTERED_REPLICATION_PLANNING_ROOT_GENERATION_POLICIES = {
    "vivado_path_1_only_v1",
    "diverse_near_critical_v1",
}
_DETOUR_MOVE_ACTION_PARAM_FIELDS = (
    "max_candidate_cells",
    "max_moved_cells",
    "max_candidate_sites_per_cell",
    "search_radius_tiles",
    "same_clock_region_required",
    "only_use_empty_sites",
    "allow_occupied_site_free_bel",
    "max_impacted_nets",
    "max_route_repair_nets",
    "min_detour_ratio",
    "min_predicted_route_span_reduction",
    "max_boundary_route_cost",
    "fence_mode",
    "fence_margin_tiles",
    "avoid_hard_block_columns",
    "repair_mode",
    "timeout_sec",
    "preserve_unaffected_route_claims",
)
_DETOUR_MOVE_ACTION_IDS = {
    "move.detour_guided",
    "move.detour_guided_fence_aware",
}
_DETOUR_MOVE_INT_PARAM_FIELDS = (
    "max_candidate_cells",
    "max_moved_cells",
    "max_candidate_sites_per_cell",
    "search_radius_tiles",
    "max_impacted_nets",
    "max_route_repair_nets",
    "fence_margin_tiles",
    "timeout_sec",
)
_DETOUR_MOVE_BOOL_PARAM_FIELDS = (
    "same_clock_region_required",
    "only_use_empty_sites",
    "allow_occupied_site_free_bel",
    "avoid_hard_block_columns",
    "preserve_unaffected_route_claims",
)
_DETOUR_MOVE_NUMBER_PARAM_FIELDS = (
    "min_detour_ratio",
    "min_predicted_route_span_reduction",
    "max_boundary_route_cost",
)
@dataclass(frozen=True)
class RwWorkerResponse:
    request_id: str
    result: Mapping[str, Any]


def _response_with_validation_warning(
    response: RwWorkerResponse,
    *,
    stage: str,
    error: BaseException,
) -> RwWorkerResponse:
    result = dict(response.result)
    warnings = list(result.get("validation_warnings", []))
    warnings.append(
        {
            "stage": stage,
            "error_type": error.__class__.__name__,
            "message": str(error),
        }
    )
    result["validation_warnings"] = warnings
    return RwWorkerResponse(request_id=response.request_id, result=result)


class RwWorkerClientError(RuntimeError):
    pass


class RwWorkerClient:
    def __init__(
        self,
        *,
        java_executable: str = "java",
        classpath: str | Path | Sequence[str | Path] | None = None,
        jvm_args: Sequence[str] | None = None,
        env: Mapping[str, str] | None = None,
        main_class: str = "com.fpl26.rw.RwWorkerServer",
        startup_timeout_sec: int = 30,
        request_timeout_sec: int = 10,
        checkpoint_timeout_sec: int = 600,
        feature_timeout_sec: int = 60,
        project_root: Path | None = None,
    ) -> None:
        self.java_executable = java_executable
        self.classpath = classpath
        self.jvm_args = list(jvm_args or [])
        self.env = dict(env or {})
        self.main_class = main_class
        self.startup_timeout_sec = startup_timeout_sec
        self.request_timeout_sec = request_timeout_sec
        self.checkpoint_timeout_sec = checkpoint_timeout_sec
        self.feature_timeout_sec = feature_timeout_sec
        self.project_root = project_root or repo_root()
        self._process: subprocess.Popen[str] | None = None
        self._stdout_queue: queue.Queue[str] = queue.Queue()
        self._stderr_queue: queue.Queue[str] = queue.Queue()
        self._stdout_thread: threading.Thread | None = None
        self._stderr_thread: threading.Thread | None = None

    def start(self) -> None:
        if self._process is not None and self._process.poll() is None:
            return
        self._stdout_queue = queue.Queue()
        self._stderr_queue = queue.Queue()
        try:
            self._process = subprocess.Popen(
                self.command(),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
                env={**os.environ, **self.env},
            )
        except OSError as exc:
            raise RwWorkerClientError(f"Failed to start RapidWright worker: {exc}") from exc
        if self._process.stdout is None or self._process.stderr is None:
            raise RwWorkerClientError("RapidWright worker pipes were not created")
        self._stdout_thread = threading.Thread(
            target=self._drain_stream,
            args=(self._process.stdout, self._stdout_queue),
            daemon=True,
        )
        self._stderr_thread = threading.Thread(
            target=self._drain_stream,
            args=(self._process.stderr, self._stderr_queue),
            daemon=True,
        )
        self._stdout_thread.start()
        self._stderr_thread.start()
        try:
            self.health_check(timeout_sec=self.startup_timeout_sec)
        except Exception:
            self.close()
            raise

    def close(self) -> None:
        process = self._process
        if process is None:
            return
        if process.poll() is None:
            try:
                self._request("shutdown", timeout_sec=2)
            except Exception:
                pass
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
        finally:
            if process.stdin is not None:
                process.stdin.close()
            if process.stdout is not None:
                process.stdout.close()
            if process.stderr is not None:
                process.stderr.close()
            self._process = None

    def __enter__(self) -> RwWorkerClient:
        self.start()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def command(self) -> list[str]:
        return [
            resolve_executable(self.java_executable),
            *self.jvm_args,
            "-cp",
            build_classpath_arg(self.classpath, project_root=self.project_root),
            self.main_class,
        ]

    def health_check(self, *, timeout_sec: int | float | None = None) -> RwWorkerResponse:
        return self._request("health", timeout_sec=timeout_sec)

    def read_checkpoint(self, dcp_path: str | Path) -> RwWorkerResponse:
        return self._request(
            "load_current",
            params={"dcp_path": normalize_worker_path(dcp_path)},
            timeout_sec=self.checkpoint_timeout_sec,
        )

    def write_checkpoint(self, dcp_path: str | Path) -> RwWorkerResponse:
        return self._request(
            "write_current",
            params={"dcp_path": normalize_worker_path(dcp_path)},
            timeout_sec=self.checkpoint_timeout_sec,
        )

    def reload_from(self, dcp_path: str | Path) -> RwWorkerResponse:
        return self._request(
            "reload_from",
            params={"dcp_path": normalize_worker_path(dcp_path)},
            timeout_sec=self.checkpoint_timeout_sec,
        )

    def clone_to_scratch(self, source_dcp: str | Path, scratch_dcp: str | Path) -> RwWorkerResponse:
        return self._request(
            "clone_to_scratch",
            params={
                "source_dcp": normalize_worker_path(source_dcp),
                "scratch_dcp": normalize_worker_path(scratch_dcp),
            },
            timeout_sec=self.checkpoint_timeout_sec,
        )

    def enrich_path_group_predicates(
        self,
        *,
        checkpoint: CheckpointIdentity,
        seed_pool_export: object,
        path_group_clustering: Mapping[str, Any] | object,
        branch_extraction_report: Mapping[str, Any] | object | None = None,
        generated_tcl: Mapping[str, Any] | object | None = None,
        mapping_only: bool = True,
        high_fanout_min: int | None = None,
        rw_mapping_max_representative_paths_per_group: int = (
            RW_MAPPING_MAX_REPRESENTATIVE_PATHS_PER_GROUP_DEFAULT
        ),
        rw_mapping_max_ordered_pins_per_group: int = (
            RW_MAPPING_MAX_ORDERED_PINS_PER_GROUP_DEFAULT
        ),
        rw_mapping_max_ordered_cells_per_group: int = (
            RW_MAPPING_MAX_ORDERED_CELLS_PER_GROUP_DEFAULT
        ),
        rw_mapping_max_ordered_nets_per_group: int = (
            RW_MAPPING_MAX_ORDERED_NETS_PER_GROUP_DEFAULT
        ),
        rw_mapping_max_route_branch_observations_per_group: int = (
            RW_MAPPING_MAX_ROUTE_BRANCH_OBSERVATIONS_PER_GROUP_DEFAULT
        ),
        rw_route_branch_candidate_evaluation_limit: int = (
            RW_ROUTE_BRANCH_CANDIDATE_EVALUATION_LIMIT_DEFAULT
        ),
        rw_max_emitted_route_branches_per_group: int = (
            RW_MAX_EMITTED_ROUTE_BRANCHES_PER_GROUP_DEFAULT
        ),
        rw_route_branch_diagnostic_emit_limit: int = (
            RW_ROUTE_BRANCH_DIAGNOSTIC_EMIT_LIMIT_DEFAULT
        ),
        rw_max_net_pips_for_branch_geometry: int = (
            RW_MAX_NET_PIPS_FOR_BRANCH_GEOMETRY_DEFAULT
        ),
        rw_max_branch_walk_pips: int = RW_MAX_BRANCH_WALK_PIPS_DEFAULT,
        rw_hot_net_evaluation_limit: int = RW_HOT_NET_EVALUATION_LIMIT_DEFAULT,
        rw_max_emitted_hot_nets_per_group: int = (
            RW_MAX_EMITTED_HOT_NETS_PER_GROUP_DEFAULT
        ),
        rw_max_hot_net_sink_pins: int = RW_MAX_HOT_NET_SINK_PINS_DEFAULT,
        rw_fanout_diagnostic_emit_limit: int = RW_FANOUT_DIAGNOSTIC_EMIT_LIMIT_DEFAULT,
        rw_max_overlap_regions_per_group: int = RW_MAX_OVERLAP_REGIONS_PER_GROUP_DEFAULT,
        rw_clb_headroom_expansion_tiles: int = RW_CLB_HEADROOM_EXPANSION_TILES_DEFAULT,
    ) -> RwWorkerResponse:
        request_payload = build_path_group_predicate_mapping_payload(
            checkpoint=checkpoint,
            seed_pool_export=seed_pool_export,
            branch_extraction_report=branch_extraction_report,
            path_group_clustering=path_group_clustering,
            generated_tcl=generated_tcl,
            mapping_only=mapping_only,
            high_fanout_min=high_fanout_min,
            rw_mapping_max_representative_paths_per_group=(
                rw_mapping_max_representative_paths_per_group
            ),
            rw_mapping_max_ordered_pins_per_group=(
                rw_mapping_max_ordered_pins_per_group
            ),
            rw_mapping_max_ordered_cells_per_group=(
                rw_mapping_max_ordered_cells_per_group
            ),
            rw_mapping_max_ordered_nets_per_group=(
                rw_mapping_max_ordered_nets_per_group
            ),
            rw_mapping_max_route_branch_observations_per_group=(
                rw_mapping_max_route_branch_observations_per_group
            ),
            rw_route_branch_candidate_evaluation_limit=(
                rw_route_branch_candidate_evaluation_limit
            ),
            rw_max_emitted_route_branches_per_group=(
                rw_max_emitted_route_branches_per_group
            ),
            rw_route_branch_diagnostic_emit_limit=(
                rw_route_branch_diagnostic_emit_limit
            ),
            rw_max_net_pips_for_branch_geometry=rw_max_net_pips_for_branch_geometry,
            rw_max_branch_walk_pips=rw_max_branch_walk_pips,
            rw_hot_net_evaluation_limit=rw_hot_net_evaluation_limit,
            rw_max_emitted_hot_nets_per_group=rw_max_emitted_hot_nets_per_group,
            rw_max_hot_net_sink_pins=rw_max_hot_net_sink_pins,
            rw_fanout_diagnostic_emit_limit=rw_fanout_diagnostic_emit_limit,
            rw_max_overlap_regions_per_group=rw_max_overlap_regions_per_group,
            rw_clb_headroom_expansion_tiles=rw_clb_headroom_expansion_tiles,
        )
        response = self._request(
            "enrich_candidate_path_groups",
            params=request_payload,
            timeout_sec=self.feature_timeout_sec,
        )
        try:
            if mapping_only:
                validate_path_group_predicate_mapping_report(
                    response.result,
                    checkpoint=checkpoint,
                    predicate_mapping_payload=request_payload,
                )
            else:
                validate_path_group_predicate_enrichment_report(
                    response.result,
                    checkpoint=checkpoint,
                    predicate_mapping_payload=request_payload,
                )
        except RapidWrightMappingError as exc:
            response = _response_with_validation_warning(
                response,
                stage="enrich_candidate_path_groups",
                error=exc,
            )
        return response

    def compute_route_pressure_features(
        self,
        *,
        checkpoint: CheckpointIdentity,
        rw_route_pressure_window_width_tiles: int = (
            RW_ROUTE_PRESSURE_WINDOW_WIDTH_TILES_DEFAULT
        ),
        rw_route_pressure_window_height_tiles: int = (
            RW_ROUTE_PRESSURE_WINDOW_HEIGHT_TILES_DEFAULT
        ),
        rw_max_route_pressure_regions: int = RW_MAX_ROUTE_PRESSURE_REGIONS_DEFAULT,
        scope: Mapping[str, Any],
    ) -> RwWorkerResponse:
        if not isinstance(scope, Mapping) or not scope:
            raise RwWorkerClientError(
                "compute_route_pressure_features requires group-local scope"
            )
        request_payload = {
            "checkpoint": {
                "path": normalize_worker_path(checkpoint.path),
                "byte_count": int(checkpoint.byte_count),
                "sha256": checkpoint.sha256,
            },
            "rw_route_pressure_window_width_tiles": int(
                rw_route_pressure_window_width_tiles
            ),
            "rw_route_pressure_window_height_tiles": int(
                rw_route_pressure_window_height_tiles
            ),
            "rw_max_route_pressure_regions": int(rw_max_route_pressure_regions),
            "scope": dict(scope),
        }
        response = self._request(
            "compute_route_pressure_features",
            params=request_payload,
            timeout_sec=self.feature_timeout_sec,
        )
        try:
            validate_route_pressure_features_report(response.result, checkpoint=checkpoint)
        except RapidWrightMappingError as exc:
            response = _response_with_validation_warning(
                response,
                stage="compute_route_pressure_features",
                error=exc,
            )
        return response

    def compute_design_size_features(
        self,
        *,
        checkpoint: CheckpointIdentity,
    ) -> RwWorkerResponse:
        request_payload = {
            "checkpoint": {
                "path": normalize_worker_path(checkpoint.path),
                "byte_count": int(checkpoint.byte_count),
                "sha256": checkpoint.sha256,
            }
        }
        response = self._request(
            "compute_design_size_features",
            params=request_payload,
            timeout_sec=self.feature_timeout_sec,
        )
        try:
            validate_design_size_features_report(response.result, checkpoint=checkpoint)
        except RapidWrightMappingError as exc:
            response = _response_with_validation_warning(
                response,
                stage="compute_design_size_features",
                error=exc,
            )
        return response

    def plan_local_replace_scope(
        self,
        *,
        seed_cell_names: Sequence[str],
        seed_net_names: Sequence[str],
        max_move_cells: int,
        max_ripup_nets: int,
        max_net_loads: int,
        route_halo_tiles: int,
        max_accepted_sites: int,
        cell_scope: str = "comb_only",
    ) -> RwWorkerResponse:
        response = self._request(
            "local_replace_scope_plan",
            params={
                "seed_cell_names": [str(value) for value in seed_cell_names if str(value)],
                "seed_net_names": [str(value) for value in seed_net_names if str(value)],
                "cell_scope": str(cell_scope),
                "max_move_cells": int(max_move_cells),
                "max_ripup_nets": int(max_ripup_nets),
                "max_net_loads": int(max_net_loads),
                "route_halo_tiles": int(route_halo_tiles),
                "max_accepted_sites": int(max_accepted_sites),
            },
            timeout_sec=self.feature_timeout_sec,
        )
        result = response.result
        if result.get("status") != "ok":
            raise RwWorkerClientError("local replace scope planner did not return ok")
        for field in ("move_cells", "ripup_nets"):
            value = result.get(field)
            if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
                raise RwWorkerClientError(f"local replace scope missing array field {field}")
            if not all(isinstance(item, str) and item for item in value):
                raise RwWorkerClientError(f"local replace scope field {field} has invalid names")
        if not result["move_cells"] or not result["ripup_nets"]:
            raise RwWorkerClientError("local replace scope planner returned an empty scope")
        return response

    def plan_hardblock_neighbour_scope(
        self,
        *,
        seed_cell_names: Sequence[str],
        seed_net_names: Sequence[str],
        max_move_cells: int,
        max_ripup_nets: int,
        max_net_loads: int,
        route_halo_tiles: int,
        max_accepted_sites: int,
    ) -> RwWorkerResponse:
        response = self._request(
            "hardblock_neighbour_scope_plan",
            params={
                "seed_cell_names": [str(value) for value in seed_cell_names if str(value)],
                "seed_net_names": [str(value) for value in seed_net_names if str(value)],
                "max_move_cells": int(max_move_cells),
                "max_ripup_nets": int(max_ripup_nets),
                "max_net_loads": int(max_net_loads),
                "route_halo_tiles": int(route_halo_tiles),
                "max_accepted_sites": int(max_accepted_sites),
            },
            timeout_sec=self.feature_timeout_sec,
        )
        result = response.result
        if result.get("status") != "ok":
            raise RwWorkerClientError("hardblock neighbour scope planner did not return ok")
        for field in ("move_cells", "ripup_nets"):
            value = result.get(field)
            if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
                raise RwWorkerClientError(f"hardblock neighbour scope missing array field {field}")
            if not all(isinstance(item, str) and item for item in value):
                raise RwWorkerClientError(f"hardblock neighbour scope field {field} has invalid names")
        if not result["move_cells"] or not result["ripup_nets"]:
            raise RwWorkerClientError("hardblock neighbour scope planner returned an empty scope")
        return response

    def detour_move_opportunities(
        self,
        *,
        feature_snapshot: Mapping[str, Any],
        group_ids: Sequence[str],
        max_paths_per_group: int,
        min_detour_ratio: float,
        max_candidates: int,
        max_impacted_nets_per_cell: int,
        max_total_impacted_nets: int,
        max_net_loads: int,
    ) -> RwWorkerResponse:
        response = self._request(
            "detour_move_opportunities",
            params={
                "feature_snapshot": feature_snapshot,
                "group_ids": [str(value) for value in group_ids if str(value)],
                "max_paths_per_group": int(max_paths_per_group),
                "min_detour_ratio": float(min_detour_ratio),
                "max_candidates": int(max_candidates),
                "max_impacted_nets_per_cell": int(max_impacted_nets_per_cell),
                "max_total_impacted_nets": int(max_total_impacted_nets),
                "max_net_loads": int(max_net_loads),
            },
            timeout_sec=self.feature_timeout_sec,
        )
        result = response.result
        candidates = result.get("candidates")
        if not isinstance(candidates, Sequence) or isinstance(candidates, (str, bytes, bytearray)):
            raise RwWorkerClientError("detour move opportunities missing candidates array")
        return response

    def detour_move_apply_selection(
        self,
        *,
        feature_snapshot: Mapping[str, Any],
        candidate_dcp_path: str | Path,
        group_ids: Sequence[str],
        selected_moves: Sequence[Mapping[str, Any]],
        max_paths_per_group: int,
        min_detour_ratio: float,
        max_candidates: int,
        max_moves_to_apply: int,
        max_impacted_nets_per_cell: int,
        max_total_impacted_nets: int,
        max_net_loads: int,
    ) -> RwWorkerResponse:
        response = self._request(
            "detour_move_apply_selection",
            params={
                "feature_snapshot": feature_snapshot,
                "candidate_dcp_path": normalize_worker_path(candidate_dcp_path),
                "group_ids": [str(value) for value in group_ids if str(value)],
                "selected_moves": [dict(value) for value in selected_moves],
                "max_paths_per_group": int(max_paths_per_group),
                "min_detour_ratio": float(min_detour_ratio),
                "max_candidates": int(max_candidates),
                "max_moves_to_apply": int(max_moves_to_apply),
                "max_impacted_nets_per_cell": int(max_impacted_nets_per_cell),
                "max_total_impacted_nets": int(max_total_impacted_nets),
                "max_net_loads": int(max_net_loads),
            },
            timeout_sec=self.checkpoint_timeout_sec,
        )
        result = response.result
        if result.get("status") != "ok":
            raise RwWorkerClientError("detour move apply selection did not return ok")
        for field in ("moved_cells", "impacted_nets", "ripup_nets"):
            value = result.get(field)
            if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
                raise RwWorkerClientError(f"detour move apply selection missing array field {field}")
        if not result["moved_cells"] or not result["ripup_nets"]:
            raise RwWorkerClientError("detour move apply selection returned an empty mutation")
        if not isinstance(result.get("candidate_dcp_path"), str) or not result["candidate_dcp_path"]:
            raise RwWorkerClientError("detour move apply selection missing candidate_dcp_path")
        return response

    def fanout_split_apply(
        self,
        *,
        feature_snapshot: Mapping[str, Any],
        candidate_dcp_path: str | Path,
        target_group_id: str,
        min_fanout: int,
        slack_window_ns: float,
        max_nets_to_split: int,
        max_split_factor: int,
        only_use_empty_sites: bool,
        allow_control_nets: bool = False,
    ) -> RwWorkerResponse:
        response = self._request(
            "fanout_split_apply",
            params={
                "feature_snapshot": feature_snapshot,
                "candidate_dcp_path": normalize_worker_path(candidate_dcp_path),
                "target_group_id": str(target_group_id),
                "min_fanout": int(min_fanout),
                "slack_window_ns": float(slack_window_ns),
                "max_nets_to_split": int(max_nets_to_split),
                "max_split_factor": int(max_split_factor),
                "only_use_empty_sites": bool(only_use_empty_sites),
                "allow_control_nets": bool(allow_control_nets),
            },
            timeout_sec=self.checkpoint_timeout_sec,
        )
        result = response.result
        if result.get("status") != "ok":
            raise RwWorkerClientError("fanout split did not return ok")
        selected = result.get("selected_nets")
        if not isinstance(selected, Sequence) or isinstance(selected, (str, bytes, bytearray)):
            raise RwWorkerClientError("fanout split missing selected_nets array")
        if not selected:
            raise RwWorkerClientError("fanout split returned no selected nets")
        changed = result.get("changed_objects")
        if not isinstance(changed, Mapping):
            raise RwWorkerClientError("fanout split missing changed_objects")
        if not isinstance(result.get("candidate_dcp_path"), str) or not result["candidate_dcp_path"]:
            raise RwWorkerClientError("fanout split missing candidate_dcp_path")
        return response

    def ff_fanout_split_apply(
        self,
        *,
        feature_snapshot: Mapping[str, Any],
        candidate_dcp_path: str | Path,
        target_group_id: str,
        min_fanout: int,
        slack_window_ns: float,
        max_nets_to_split: int,
        max_split_factor: int,
        only_use_empty_sites: bool,
        allow_control_nets: bool = False,
    ) -> RwWorkerResponse:
        response = self._request(
            "ff_fanout_split_apply",
            params={
                "feature_snapshot": feature_snapshot,
                "candidate_dcp_path": normalize_worker_path(candidate_dcp_path),
                "target_group_id": str(target_group_id),
                "min_fanout": int(min_fanout),
                "slack_window_ns": float(slack_window_ns),
                "max_nets_to_split": int(max_nets_to_split),
                "max_split_factor": int(max_split_factor),
                "only_use_empty_sites": bool(only_use_empty_sites),
                "allow_control_nets": bool(allow_control_nets),
            },
            timeout_sec=self.checkpoint_timeout_sec,
        )
        result = response.result
        if result.get("status") != "ok":
            raise RwWorkerClientError("ff fanout split did not return ok")
        selected = result.get("selected_nets")
        if not isinstance(selected, Sequence) or isinstance(selected, (str, bytes, bytearray)):
            raise RwWorkerClientError("ff fanout split missing selected_nets array")
        if not selected:
            raise RwWorkerClientError("ff fanout split returned no selected nets")
        changed = result.get("changed_objects")
        if not isinstance(changed, Mapping):
            raise RwWorkerClientError("ff fanout split missing changed_objects")
        if not isinstance(result.get("candidate_dcp_path"), str) or not result["candidate_dcp_path"]:
            raise RwWorkerClientError("ff fanout split missing candidate_dcp_path")
        return response

    def load_split_opportunities(
        self,
        *,
        feature_snapshot: Mapping[str, Any],
        group_ids: Sequence[str],
        families: Sequence[str],
        max_candidates_per_group: int,
        max_paths_per_group: int = 500,
        slack_window_ns: float = 0.25,
        high_fanout_min: int = 100,
        lut_spread_min_fanout: int = 16,
        lut_spread_max_fanout: int = 80,
        lut_spread_min_tiles: int = 24,
        critical_ff_min_fanout: int = 3,
        max_split_factor: int = 8,
        lut_max_split_factor: int = 4,
        critical_ff_max_split_factor: int = 4,
        allow_control_nets: bool = False,
    ) -> RwWorkerResponse:
        response = self._request(
            "load_split_opportunities",
            params={
                "feature_snapshot": feature_snapshot,
                "group_ids": [str(value) for value in group_ids],
                "families": [str(value) for value in families],
                "max_candidates_per_group": int(max_candidates_per_group),
                "max_paths_per_group": int(max_paths_per_group),
                "slack_window_ns": float(slack_window_ns),
                "high_fanout_min": int(high_fanout_min),
                "lut_spread_min_fanout": int(lut_spread_min_fanout),
                "lut_spread_max_fanout": int(lut_spread_max_fanout),
                "lut_spread_min_tiles": int(lut_spread_min_tiles),
                "critical_ff_min_fanout": int(critical_ff_min_fanout),
                "max_split_factor": int(max_split_factor),
                "lut_max_split_factor": int(lut_max_split_factor),
                "critical_ff_max_split_factor": int(critical_ff_max_split_factor),
                "allow_control_nets": bool(allow_control_nets),
            },
            timeout_sec=self.checkpoint_timeout_sec,
        )
        candidates = response.result.get("candidates")
        if not isinstance(candidates, Sequence) or isinstance(
            candidates, (str, bytes, bytearray)
        ):
            raise RwWorkerClientError("load split opportunities missing candidates array")
        return response

    def load_split_apply_selection(
        self,
        *,
        feature_snapshot: Mapping[str, Any],
        candidate_dcp_path: str | Path,
        group_ids: Sequence[str],
        families: Sequence[str],
        selected_splits: Sequence[Mapping[str, Any]],
        max_candidates_per_group: int,
        max_paths_per_group: int = 500,
        slack_window_ns: float = 0.25,
        high_fanout_min: int = 100,
        lut_spread_min_fanout: int = 16,
        lut_spread_max_fanout: int = 80,
        lut_spread_min_tiles: int = 24,
        critical_ff_min_fanout: int = 3,
        max_split_factor: int = 8,
        lut_max_split_factor: int = 4,
        critical_ff_max_split_factor: int = 4,
        only_use_empty_sites: bool = True,
        allow_control_nets: bool = False,
    ) -> RwWorkerResponse:
        response = self._request(
            "load_split_apply_selection",
            params={
                "feature_snapshot": feature_snapshot,
                "candidate_dcp_path": normalize_worker_path(candidate_dcp_path),
                "group_ids": [str(value) for value in group_ids],
                "families": [str(value) for value in families],
                "selected_splits": [dict(value) for value in selected_splits],
                "max_candidates_per_group": int(max_candidates_per_group),
                "max_paths_per_group": int(max_paths_per_group),
                "slack_window_ns": float(slack_window_ns),
                "high_fanout_min": int(high_fanout_min),
                "lut_spread_min_fanout": int(lut_spread_min_fanout),
                "lut_spread_max_fanout": int(lut_spread_max_fanout),
                "lut_spread_min_tiles": int(lut_spread_min_tiles),
                "critical_ff_min_fanout": int(critical_ff_min_fanout),
                "max_split_factor": int(max_split_factor),
                "lut_max_split_factor": int(lut_max_split_factor),
                "critical_ff_max_split_factor": int(critical_ff_max_split_factor),
                "only_use_empty_sites": bool(only_use_empty_sites),
                "allow_control_nets": bool(allow_control_nets),
            },
            timeout_sec=self.checkpoint_timeout_sec,
        )
        result = response.result
        if result.get("status") != "ok":
            raise RwWorkerClientError("load split apply did not return ok")
        selected = result.get("selected_splits")
        if not isinstance(selected, Sequence) or isinstance(
            selected, (str, bytes, bytearray)
        ):
            raise RwWorkerClientError("load split apply missing selected_splits array")
        if not selected:
            raise RwWorkerClientError("load split apply returned no selected splits")
        if not isinstance(result.get("changed_objects"), Mapping):
            raise RwWorkerClientError("load split apply missing changed_objects")
        if not isinstance(result.get("candidate_dcp_path"), str) or not result["candidate_dcp_path"]:
            raise RwWorkerClientError("load split apply missing candidate_dcp_path")
        return response

    def lut_clone_apply(
        self,
        *,
        feature_snapshot: Mapping[str, Any],
        candidate_dcp_path: str | Path,
        target_group_id: str,
        min_fanout: int,
        max_fanout: int,
        min_sink_spread_tiles: int,
        slack_window_ns: float,
        only_use_empty_sites: bool,
        allow_control_nets: bool = False,
    ) -> RwWorkerResponse:
        response = self._request(
            "lut_clone_apply",
            params={
                "feature_snapshot": feature_snapshot,
                "candidate_dcp_path": normalize_worker_path(candidate_dcp_path),
                "target_group_id": str(target_group_id),
                "min_fanout": int(min_fanout),
                "max_fanout": int(max_fanout),
                "min_sink_spread_tiles": int(min_sink_spread_tiles),
                "slack_window_ns": float(slack_window_ns),
                "only_use_empty_sites": bool(only_use_empty_sites),
                "allow_control_nets": bool(allow_control_nets),
            },
            timeout_sec=self.checkpoint_timeout_sec,
        )
        result = response.result
        if result.get("status") != "ok":
            raise RwWorkerClientError("lut clone did not return ok")
        selected = result.get("selected_nets")
        if not isinstance(selected, Sequence) or isinstance(selected, (str, bytes, bytearray)):
            raise RwWorkerClientError("lut clone missing selected_nets array")
        if not selected:
            raise RwWorkerClientError("lut clone returned no selected nets")
        changed = result.get("changed_objects")
        if not isinstance(changed, Mapping):
            raise RwWorkerClientError("lut clone missing changed_objects")
        if not isinstance(result.get("candidate_dcp_path"), str) or not result["candidate_dcp_path"]:
            raise RwWorkerClientError("lut clone missing candidate_dcp_path")
        return response

    def hardblock_lut_ff_clone_opportunities(
        self,
        *,
        feature_snapshot: Mapping[str, Any],
        group_ids: Sequence[str],
        families: Sequence[str],
        max_paths_per_group: int,
        max_candidates_per_group: int,
        min_fanout: int,
        max_fanout: int,
        slack_window_ns: float,
        allow_control_nets: bool = False,
    ) -> RwWorkerResponse:
        response = self._request(
            "hardblock_lut_ff_clone_opportunities",
            params={
                "feature_snapshot": feature_snapshot,
                "group_ids": [str(value) for value in group_ids if str(value)],
                "families": [str(value) for value in families if str(value)],
                "max_paths_per_group": int(max_paths_per_group),
                "max_candidates_per_group": int(max_candidates_per_group),
                "min_fanout": int(min_fanout),
                "max_fanout": int(max_fanout),
                "slack_window_ns": float(slack_window_ns),
                "allow_control_nets": bool(allow_control_nets),
            },
            timeout_sec=self.feature_timeout_sec,
        )
        result = response.result
        candidates = result.get("candidates")
        if not isinstance(candidates, Sequence) or isinstance(candidates, (str, bytes, bytearray)):
            raise RwWorkerClientError("hardblock LUT/FF clone opportunities missing candidates array")
        seen: set[str] = set()
        for candidate in candidates:
            if not isinstance(candidate, Mapping):
                raise RwWorkerClientError("hardblock LUT/FF clone candidate must be an object")
            candidate_id = candidate.get("candidate_id")
            if not isinstance(candidate_id, str) or not candidate_id:
                raise RwWorkerClientError("hardblock LUT/FF clone candidate missing candidate_id")
            if candidate_id in seen:
                raise RwWorkerClientError("hardblock LUT/FF clone candidate IDs are not unique")
            seen.add(candidate_id)
        return response

    def hardblock_lut_ff_clone_apply(
        self,
        *,
        feature_snapshot: Mapping[str, Any],
        candidate_dcp_path: str | Path,
        selected_clones: Sequence[Mapping[str, Any]],
        group_ids: Sequence[str],
        families: Sequence[str],
        max_paths_per_group: int,
        max_candidates_per_group: int,
        min_fanout: int,
        max_fanout: int,
        slack_window_ns: float,
        only_use_empty_sites: bool,
        allow_control_nets: bool = False,
    ) -> RwWorkerResponse:
        response = self._request(
            "hardblock_lut_ff_clone_apply",
            params={
                "feature_snapshot": feature_snapshot,
                "candidate_dcp_path": normalize_worker_path(candidate_dcp_path),
                "selected_clones": [dict(value) for value in selected_clones],
                "group_ids": [str(value) for value in group_ids if str(value)],
                "families": [str(value) for value in families if str(value)],
                "max_paths_per_group": int(max_paths_per_group),
                "max_candidates_per_group": int(max_candidates_per_group),
                "min_fanout": int(min_fanout),
                "max_fanout": int(max_fanout),
                "slack_window_ns": float(slack_window_ns),
                "only_use_empty_sites": bool(only_use_empty_sites),
                "allow_control_nets": bool(allow_control_nets),
            },
            timeout_sec=self.checkpoint_timeout_sec,
        )
        result = response.result
        if result.get("status") != "ok":
            raise RwWorkerClientError("hardblock LUT/FF clone apply did not return ok")
        selected = result.get("selected_clones")
        if not isinstance(selected, Sequence) or isinstance(selected, (str, bytes, bytearray)):
            raise RwWorkerClientError("hardblock LUT/FF clone apply missing selected_clones array")
        if not selected:
            raise RwWorkerClientError("hardblock LUT/FF clone apply returned no selected clones")
        changed = result.get("changed_objects")
        if not isinstance(changed, Mapping):
            raise RwWorkerClientError("hardblock LUT/FF clone apply missing changed_objects")
        if not isinstance(result.get("candidate_dcp_path"), str) or not result["candidate_dcp_path"]:
            raise RwWorkerClientError("hardblock LUT/FF clone apply missing candidate_dcp_path")
        return response

    def plan_route_region_repair_scope(
        self,
        *,
        feature_snapshot: Mapping[str, Any],
        group_ids: Sequence[str],
        ripup_mode: str,
        max_paths_per_group: int,
        max_ripup_nets: int = 256,
        max_net_loads: int = 128,
        route_halo_tiles: int = 1,
    ) -> RwWorkerResponse:
        response = self._request(
            "route_region_repair_scope_plan",
            params={
                "feature_snapshot": feature_snapshot,
                "group_ids": [str(value) for value in group_ids if str(value)],
                "ripup_mode": str(ripup_mode),
                "max_paths_per_group": int(max_paths_per_group),
                "max_ripup_nets": int(max_ripup_nets),
                "max_net_loads": int(max_net_loads),
                "route_halo_tiles": int(route_halo_tiles),
            },
            timeout_sec=self.feature_timeout_sec,
        )
        result = response.result
        if result.get("status") != "ok":
            raise RwWorkerClientError("route region repair scope planner did not return ok")
        ripup_nets = result.get("ripup_nets")
        if not isinstance(ripup_nets, Sequence) or isinstance(
            ripup_nets, (str, bytes, bytearray)
        ):
            raise RwWorkerClientError("route region repair scope missing ripup_nets array")
        if not all(isinstance(item, str) and item for item in ripup_nets):
            raise RwWorkerClientError("route region repair scope has invalid net names")
        if not ripup_nets:
            raise RwWorkerClientError("route region repair scope returned no ripup nets")
        return response

    def plan_hardblock_interface_reroute_scope(
        self,
        *,
        feature_snapshot: Mapping[str, Any],
        group_ids: Sequence[str],
        max_paths_per_group: int,
        max_ripup_nets: int = 512,
        max_net_loads: int = 256,
        soft_context_segments: int = 2,
        route_halo_tiles: int = 1,
    ) -> RwWorkerResponse:
        response = self._request(
            "hardblock_interface_reroute_scope_plan",
            params={
                "feature_snapshot": feature_snapshot,
                "group_ids": [str(value) for value in group_ids if str(value)],
                "max_paths_per_group": int(max_paths_per_group),
                "max_ripup_nets": int(max_ripup_nets),
                "max_net_loads": int(max_net_loads),
                "soft_context_segments": int(soft_context_segments),
                "route_halo_tiles": int(route_halo_tiles),
            },
            timeout_sec=self.feature_timeout_sec,
        )
        result = response.result
        if result.get("status") != "ok":
            raise RwWorkerClientError("hardblock interface reroute scope planner did not return ok")
        ripup_nets = result.get("ripup_nets")
        if not isinstance(ripup_nets, Sequence) or isinstance(
            ripup_nets, (str, bytes, bytearray)
        ):
            raise RwWorkerClientError("hardblock interface reroute scope missing ripup_nets array")
        if not all(isinstance(item, str) and item for item in ripup_nets):
            raise RwWorkerClientError("hardblock interface reroute scope has invalid net names")
        if not ripup_nets:
            raise RwWorkerClientError("hardblock interface reroute scope returned no ripup nets")
        return response

    def extract_path_group_seed_branches(
        self,
        *,
        request_payload: Mapping[str, Any],
    ) -> RwWorkerResponse:
        response = self._request(
            "extract_path_group_seed_branches",
            params=request_payload,
            timeout_sec=self.feature_timeout_sec,
        )
        try:
            validate_path_group_branch_extraction_report(
                response.result,
                expected_payload=request_payload,
            )
        except PathGroupBranchExtractionError as exc:
            raise RwWorkerClientError(str(exc)) from exc
        return response

    def localize_and_unroute_selective_reroute(
        self,
        *,
        candidate_dcp_path: str | Path,
        action_id: str,
        damage_mode: str,
        repair_mode: str,
        max_branches: int,
        branch_evidence: Sequence[Mapping[str, Any]],
        source_checkpoint_identity: Mapping[str, Any] | None = None,
    ) -> RwWorkerResponse:
        source_identity = validate_source_checkpoint_identity(source_checkpoint_identity)
        normalized_candidate_path = normalize_worker_path(candidate_dcp_path)
        response = self._request(
            "selective_reroute_localize_unroute",
            params={
                "candidate_dcp_path": normalized_candidate_path,
                "action_id": action_id,
                "damage_mode": damage_mode,
                "repair_mode": repair_mode,
                "max_branches": int(max_branches),
                "branch_evidence": [dict(item) for item in branch_evidence],
                "source_checkpoint_identity": source_identity,
            },
            timeout_sec=self.checkpoint_timeout_sec,
        )
        validate_selective_reroute_response(
            response.result,
            expected_candidate_path=normalized_candidate_path,
        )
        return response

    def plan_clustered_replication(
        self,
        *,
        action_id: str,
        action_params: Mapping[str, Any],
        source_checkpoint_identity: Mapping[str, Any] | None,
        contest_critical_paths: Sequence[ContestCriticalPath],
        feature_snapshot: Mapping[str, Any] | None = None,
        suppressed_scope_digests: Sequence[str] | None = None,
    ) -> RwWorkerResponse:
        source_identity = validate_replication_source_checkpoint_identity(
            source_checkpoint_identity
        )
        _validate_clustered_replication_action_params(
            action_params,
            context="Clustered replication request action_params",
        )
        suppressed = [
            str(value)
            for value in (suppressed_scope_digests or ())
            if isinstance(value, str) and value
        ]
        response = self._request(
            "clustered_replication_plan",
            params={
                "action_id": action_id,
                "action_params": dict(action_params),
                "source_checkpoint_identity": source_identity,
                "feature_snapshot": dict(feature_snapshot or {}),
                "suppressed_scope_digests": suppressed,
            },
            timing_context=worker_timing_context_payload(contest_critical_paths),
            timeout_sec=self.checkpoint_timeout_sec,
        )
        validate_clustered_replication_plan_response(response.result)
        return response

    def detour_move_plan(
        self,
        *,
        action_id: str,
        action_params: Mapping[str, Any],
        source_checkpoint_identity: Mapping[str, Any] | None,
        contest_critical_paths: Sequence[ContestCriticalPath],
        feature_snapshot: Mapping[str, Any] | None = None,
        suppressed_scope_digests: Sequence[str] | None = None,
    ) -> RwWorkerResponse:
        source_identity = validate_detour_move_source_checkpoint_identity(
            source_checkpoint_identity
        )
        normalized_action_params = _validate_detour_move_action_params(
            action_id=action_id,
            params=action_params,
            context="Detour move request action_params",
        )
        snapshot_payload = _validate_detour_move_evidence_snapshot(
            feature_snapshot,
            source_identity=source_identity,
        )
        suppressed = [
            str(value)
            for value in (suppressed_scope_digests or ())
            if isinstance(value, str) and value
        ]
        response = self._request(
            "detour_move_plan",
            params={
                "action_id": action_id,
                "action_params": normalized_action_params,
                "source_checkpoint_identity": source_identity,
                "feature_snapshot": snapshot_payload,
                "suppressed_scope_digests": suppressed,
            },
            timing_context=worker_timing_context_payload(contest_critical_paths),
            timeout_sec=self.checkpoint_timeout_sec,
        )
        validate_detour_move_plan_response(response.result)
        return response

    def detour_move_apply(
        self,
        *,
        candidate_dcp_path: str | Path,
        action_id: str,
        action_params: Mapping[str, Any],
        source_checkpoint_identity: Mapping[str, Any] | None,
        plan_digest: str,
        movement_plan: Mapping[str, Any],
        candidate_id: str | None = None,
        iteration: int | None = None,
        preset_ref: str | None = None,
    ) -> RwWorkerResponse:
        source_identity = validate_detour_move_source_checkpoint_identity(
            source_checkpoint_identity
        )
        normalized_candidate_path = normalize_worker_path(candidate_dcp_path)
        _validate_detour_move_candidate_path_safety(
            candidate_path=normalized_candidate_path,
            source_checkpoint_identity=source_identity,
        )
        normalized_action_params = _validate_detour_move_action_params(
            action_id=action_id,
            params=action_params,
            context="Detour move request action_params",
        )
        plan_payload = dict(movement_plan)
        _validate_detour_move_plan_payload(plan_payload)
        embedded_plan_digest = str(plan_payload["plan_digest"])
        if embedded_plan_digest != plan_digest:
            raise RwWorkerClientError(
                "Detour move plan_digest does not match movement_plan.plan_digest"
            )
        _validate_detour_move_apply_plan_contract(
            plan_payload=plan_payload,
            action_id=action_id,
            action_params=normalized_action_params,
            source_identity=source_identity,
        )
        params: dict[str, Any] = {
            "candidate_dcp_path": normalized_candidate_path,
            "action_id": action_id,
            "action_params": normalized_action_params,
            "source_checkpoint_identity": source_identity,
            "plan_digest": plan_digest,
            "movement_plan": plan_payload,
        }
        if candidate_id is not None:
            params["candidate_id"] = str(candidate_id)
        if iteration is not None:
            params["iteration"] = int(iteration)
        if preset_ref is not None:
            params["preset_ref"] = str(preset_ref)
        response = self._request(
            "detour_move_apply",
            params=params,
            timeout_sec=self.checkpoint_timeout_sec,
        )
        validate_detour_move_apply_response(
            response.result,
            expected_candidate_path=normalized_candidate_path,
        )
        return response

    def apply_clustered_replication(
        self,
        *,
        candidate_dcp_path: str | Path,
        action_id: str,
        action_params: Mapping[str, Any],
        source_checkpoint_identity: Mapping[str, Any] | None,
        plan_digest: str,
        replication_plan: Mapping[str, Any],
        candidate_id: str | None = None,
        iteration: int | None = None,
        preset_ref: str | None = None,
    ) -> RwWorkerResponse:
        source_identity = validate_replication_source_checkpoint_identity(
            source_checkpoint_identity
        )
        _validate_clustered_replication_action_params(
            action_params,
            context="Clustered replication request action_params",
        )
        plan_payload = dict(replication_plan)
        _validate_clustered_replication_plan_payload(plan_payload)
        embedded_plan_digest = str(plan_payload["plan_digest"])
        if embedded_plan_digest != plan_digest:
            raise RwWorkerClientError(
                "Clustered replication plan_digest does not match replication_plan.plan_digest"
            )
        _validate_clustered_replication_apply_plan_contract(
            plan_payload=plan_payload,
            action_id=action_id,
            action_params=action_params,
            source_identity=source_identity,
        )
        normalized_candidate_path = normalize_worker_path(candidate_dcp_path)
        params: dict[str, Any] = {
            "candidate_dcp_path": normalized_candidate_path,
            "action_id": action_id,
            "action_params": dict(action_params),
            "source_checkpoint_identity": source_identity,
            "plan_digest": plan_digest,
            "replication_plan": plan_payload,
        }
        if candidate_id is not None:
            params["candidate_id"] = str(candidate_id)
        if iteration is not None:
            params["iteration"] = int(iteration)
        if preset_ref is not None:
            params["preset_ref"] = str(preset_ref)
        response = self._request(
            "clustered_replication_apply",
            params=params,
            timeout_sec=self.checkpoint_timeout_sec,
        )
        validate_clustered_replication_apply_response(
            response.result,
            expected_candidate_path=normalized_candidate_path,
        )
        return response

    def _request(
        self,
        method: str,
        *,
        params: Mapping[str, Any] | None = None,
        timing_context: Mapping[str, Any] | None = None,
        timeout_sec: int | float | None = None,
    ) -> RwWorkerResponse:
        self._ensure_started()
        process = self._process
        if process is None or process.stdin is None:
            raise RwWorkerClientError("RapidWright worker process is not writable")
        request_id = uuid.uuid4().hex
        payload = {
            "schema_version": PROTOCOL_VERSION,
            "id": request_id,
            "method": method,
            "params": dict(params or {}),
        }
        if timing_context is not None:
            payload["timing_context"] = dict(timing_context)
        process.stdin.write(json.dumps(payload, separators=(",", ":"), allow_nan=False) + "\n")
        process.stdin.flush()
        response = self._read_response(request_id, timeout_sec or self.request_timeout_sec)
        if not response.get("ok"):
            error = response.get("error")
            raise RwWorkerClientError(f"RapidWright worker request failed: {error!r}")
        result = response.get("result")
        if not isinstance(result, Mapping):
            raise RwWorkerClientError("RapidWright worker response result must be a mapping")
        return RwWorkerResponse(request_id=request_id, result=result)

    def _read_response(self, request_id: str, timeout_sec: int | float) -> Mapping[str, Any]:
        deadline = time.monotonic() + float(timeout_sec)
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"Timed out waiting for RapidWright worker response {request_id}")
            try:
                line = self._stdout_queue.get(timeout=min(remaining, 0.25))
            except queue.Empty as exc:
                if self._process is not None and self._process.poll() is not None:
                    raise RwWorkerClientError(
                        "RapidWright worker exited before response "
                        f"{request_id}; returncode={self._process.returncode}; "
                        f"stderr={self._stderr_tail()}"
                    ) from exc
                continue
            response = parse_worker_response(line)
            if response.get("id") != request_id:
                raise RwWorkerClientError(
                    "RapidWright worker response id mismatch: "
                    f"expected {request_id}, got {response.get('id')!r}"
                )
            return response

    def _ensure_started(self) -> None:
        if self._process is None:
            raise RwWorkerClientError("RapidWright worker is not running; call start() first")
        if self._process.poll() is not None:
            self.close()
            self.start()

    def _stderr_tail(self) -> str:
        lines: list[str] = []
        while True:
            try:
                lines.append(self._stderr_queue.get_nowait())
            except queue.Empty:
                break
        return "\n".join(lines[-20:])

    @staticmethod
    def _drain_stream(stream, target: queue.Queue[str]) -> None:
        for line in stream:
            target.put(line.rstrip("\r\n"))


def parse_worker_response(line: str) -> Mapping[str, Any]:
    try:
        response = json.loads(line)
    except json.JSONDecodeError as exc:
        raise RwWorkerClientError(f"Malformed RapidWright worker JSON response: {line!r}") from exc
    if not isinstance(response, Mapping):
        raise RwWorkerClientError("RapidWright worker response must be a JSON object")
    if response.get("schema_version") != PROTOCOL_VERSION:
        raise RwWorkerClientError(
            "RapidWright worker response schema_version mismatch: "
            f"{response.get('schema_version')!r}"
        )
    if not isinstance(response.get("id"), str) or not response["id"]:
        raise RwWorkerClientError("RapidWright worker response id must be a non-empty string")
    if not isinstance(response.get("ok"), bool):
        raise RwWorkerClientError("RapidWright worker response ok must be boolean")
    return response


def build_classpath_arg(
    classpath: str | Path | Sequence[str | Path] | None,
    *,
    project_root: Path | None = None,
) -> str:
    root = project_root or repo_root()
    entries: list[str | Path]
    if classpath is None:
        entries = [root / "java" / "rw_worker" / "build" / "classes" / "java" / "main"]
    elif isinstance(classpath, (str, Path)):
        entries = [classpath]
    else:
        entries = list(classpath)
    resolved = [str(resolve_worker_path(entry, project_root=root)) for entry in entries]
    return os.pathsep.join(resolved)


def resolve_worker_path(value: str | Path, *, project_root: Path) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = project_root / path
    return path.resolve()


def normalize_worker_path(value: str | Path) -> str:
    return Path(value).expanduser().resolve().as_posix()


def worker_timing_context_payload(
    contest_critical_paths: Sequence[ContestCriticalPath],
) -> dict[str, Any]:
    return {
        "critical_path_source": CRITICAL_PATH_SOURCE,
        "critical_paths": [path.to_dict() for path in contest_critical_paths],
    }


def resolve_executable(executable: str) -> str:
    resolved = shutil.which(executable)
    return resolved if resolved is not None else executable


def validate_selective_reroute_response(
    result: Mapping[str, Any],
    *,
    expected_candidate_path: str | Path | None = None,
) -> None:
    status = result.get("status")
    if status not in {"ok", "error"}:
        raise RwWorkerClientError("Selective reroute response status must be ok or error")
    if status == "error":
        reason = result.get("rejection_reason")
        if not isinstance(reason, str) or not reason:
            raise RwWorkerClientError(
                "Selective reroute error response requires rejection_reason"
            )
        return
    value = result.get("candidate_dcp_path")
    if not isinstance(value, str) or not value:
        raise RwWorkerClientError(
            "Selective reroute response field 'candidate_dcp_path' must be a non-empty string"
        )
    for key in (
        "resolved_scope",
        "disturbed_route",
        "repair_scope",
        "source_checkpoint_identity",
        "candidate_checkpoint_identity",
    ):
        if not isinstance(result.get(key), Mapping):
            raise RwWorkerClientError(
                f"Selective reroute response field {key!r} must be a mapping"
            )
    evidence = result.get("selected_branch_evidence")
    if not isinstance(evidence, list) or not evidence:
        raise RwWorkerClientError(
            "Selective reroute response selected_branch_evidence must be a non-empty list"
        )
    if expected_candidate_path is not None:
        validate_selective_reroute_candidate_identity(
            result,
            expected_candidate_path=expected_candidate_path,
        )


def validate_selective_reroute_candidate_identity(
    result: Mapping[str, Any],
    *,
    expected_candidate_path: str | Path,
) -> None:
    expected_path = normalize_worker_path(expected_candidate_path)
    candidate_path = result.get("candidate_dcp_path")
    if not isinstance(candidate_path, str) or not candidate_path:
        raise RwWorkerClientError(
            "Selective reroute response field 'candidate_dcp_path' must be a non-empty string"
        )
    actual_candidate_path = normalize_worker_path(candidate_path)
    if actual_candidate_path != expected_path:
        raise RwWorkerClientError(
            "Selective reroute candidate_dcp_path mismatch: "
            f"expected {expected_path}, got {actual_candidate_path}"
        )
    identity = result.get("candidate_checkpoint_identity")
    if not isinstance(identity, Mapping):
        raise RwWorkerClientError(
            "Selective reroute response field 'candidate_checkpoint_identity' must be a mapping"
        )
    for key in ("path", "current_path"):
        value = identity.get(key)
        if value is None:
            continue
        if not isinstance(value, str) or not value:
            raise RwWorkerClientError(
                f"Selective reroute candidate_checkpoint_identity.{key} must be a non-empty string"
            )
        normalized_value = normalize_worker_path(value)
        if normalized_value != expected_path:
            raise RwWorkerClientError(
                f"Selective reroute candidate_checkpoint_identity.{key} mismatch: "
                f"expected {expected_path}, got {normalized_value}"
            )
    byte_count = identity.get("byte_count")
    if not isinstance(byte_count, int) or isinstance(byte_count, bool) or byte_count < 0:
        raise RwWorkerClientError(
            "Selective reroute candidate_checkpoint_identity.byte_count must be a non-negative integer"
        )
    sha256 = identity.get("sha256")
    if not isinstance(sha256, str) or not sha256:
        raise RwWorkerClientError(
            "Selective reroute candidate_checkpoint_identity.sha256 must be a non-empty string"
        )
    try:
        actual_identity = fingerprint_checkpoint(expected_path)
    except OSError as exc:
        raise RwWorkerClientError(
            "Selective reroute candidate checkpoint could not be fingerprinted: "
            f"{expected_path}"
        ) from exc
    if actual_identity.byte_count != byte_count:
        raise RwWorkerClientError(
            "Selective reroute candidate_checkpoint_identity.byte_count mismatch"
        )
    if actual_identity.sha256 != sha256:
        raise RwWorkerClientError(
            "Selective reroute candidate_checkpoint_identity.sha256 mismatch"
        )


def validate_clustered_replication_plan_response(result: Mapping[str, Any]) -> None:
    status = result.get("status")
    if status not in {"ok", "error"}:
        raise RwWorkerClientError(
            "Clustered replication plan response status must be ok or error"
        )
    if status == "error":
        reason = result.get("rejection_reason")
        if not isinstance(reason, str) or not reason:
            raise RwWorkerClientError(
                "Clustered replication plan error response requires rejection_reason"
            )
        return
    plan = result.get("replication_plan")
    if not isinstance(plan, Mapping):
        raise RwWorkerClientError(
            "Clustered replication plan response field 'replication_plan' must be a mapping"
        )
    _validate_clustered_replication_plan_payload(plan)


def validate_detour_move_plan_response(result: Mapping[str, Any]) -> None:
    status = result.get("status")
    if status not in {"ok", "error"}:
        raise RwWorkerClientError("Detour move plan response status must be ok or error")
    if status == "error":
        reason = result.get("rejection_reason")
        if not isinstance(reason, str) or not reason:
            raise RwWorkerClientError(
                "Detour move plan error response requires rejection_reason"
            )
        return
    plan = result.get("movement_plan")
    if not isinstance(plan, Mapping):
        raise RwWorkerClientError(
            "Detour move plan response field 'movement_plan' must be a mapping"
        )
    _validate_detour_move_plan_payload(plan)


def validate_detour_move_apply_response(
    result: Mapping[str, Any],
    *,
    expected_candidate_path: str | Path | None = None,
) -> None:
    status = result.get("status")
    if status not in {"ok", "error"}:
        raise RwWorkerClientError("Detour move apply response status must be ok or error")
    if status == "error":
        reason = result.get("rejection_reason")
        if not isinstance(reason, str) or not reason:
            raise RwWorkerClientError(
                "Detour move apply error response requires rejection_reason"
            )
        return
    value = result.get("candidate_dcp_path")
    if not isinstance(value, str) or not value:
        raise RwWorkerClientError(
            "Detour move apply response field 'candidate_dcp_path' must be a non-empty string"
        )
    for key in (
        "source_checkpoint_identity",
        "candidate_checkpoint_identity",
        "movement_plan",
        "movement_proof",
        "repair_scope",
        "changed_objects",
    ):
        if not isinstance(result.get(key), Mapping):
            raise RwWorkerClientError(
                f"Detour move apply response field {key!r} must be a mapping"
            )
    plan = result["movement_plan"]
    _validate_detour_move_plan_payload(plan)
    plan_digest = result.get("plan_digest")
    scope_digest = result.get("scope_digest")
    if plan_digest != plan.get("plan_digest"):
        raise RwWorkerClientError(
            "Detour move apply response plan_digest must match movement_plan.plan_digest"
        )
    if scope_digest != plan.get("scope_digest"):
        raise RwWorkerClientError(
            "Detour move apply response scope_digest must match movement_plan.scope_digest"
        )
    _validate_detour_move_changed_objects(result["changed_objects"])
    _validate_detour_move_repair_scope(
        result["repair_scope"],
        impacted_nets=plan.get("impacted_nets"),
    )
    _validate_detour_move_movement_proof(
        result["movement_proof"],
        plan=plan,
        changed_objects=result["changed_objects"],
        repair_scope=result["repair_scope"],
    )
    if expected_candidate_path is not None:
        validate_detour_move_candidate_identity(
            result,
            expected_candidate_path=expected_candidate_path,
        )


def validate_clustered_replication_apply_response(
    result: Mapping[str, Any],
    *,
    expected_candidate_path: str | Path | None = None,
) -> None:
    status = result.get("status")
    if status not in {"ok", "error"}:
        raise RwWorkerClientError(
            "Clustered replication apply response status must be ok or error"
        )
    if status == "error":
        reason = result.get("rejection_reason")
        if not isinstance(reason, str) or not reason:
            raise RwWorkerClientError(
                "Clustered replication apply error response requires rejection_reason"
            )
        return
    value = result.get("candidate_dcp_path")
    if not isinstance(value, str) or not value:
        raise RwWorkerClientError(
            "Clustered replication apply response field 'candidate_dcp_path' must be a non-empty string"
        )
    for key in (
        "source_checkpoint_identity",
        "candidate_checkpoint_identity",
        "replication_plan",
        "replication_certificate",
        "repair_scope",
        "changed_objects",
    ):
        if not isinstance(result.get(key), Mapping):
            raise RwWorkerClientError(
                f"Clustered replication apply response field {key!r} must be a mapping"
            )
    _validate_clustered_replication_plan_payload(result["replication_plan"])
    try:
        from fpl26_agent.validation.recipe_certificates import (
            validate_replication_certificate_schema,
        )

        validate_replication_certificate_schema(result["replication_certificate"])
    except Exception as exc:
        raise RwWorkerClientError(
            "Clustered replication apply response replication_certificate failed schema validation"
        ) from exc
    if expected_candidate_path is not None:
        validate_clustered_replication_candidate_identity(
            result,
            expected_candidate_path=expected_candidate_path,
        )


def validate_clustered_replication_candidate_identity(
    result: Mapping[str, Any],
    *,
    expected_candidate_path: str | Path,
) -> None:
    expected_path = normalize_worker_path(expected_candidate_path)
    candidate_path = result.get("candidate_dcp_path")
    if not isinstance(candidate_path, str) or not candidate_path:
        raise RwWorkerClientError(
            "Clustered replication response field 'candidate_dcp_path' must be a non-empty string"
        )
    actual_candidate_path = normalize_worker_path(candidate_path)
    if actual_candidate_path != expected_path:
        raise RwWorkerClientError(
            "Clustered replication candidate_dcp_path mismatch: "
            f"expected {expected_path}, got {actual_candidate_path}"
        )
    identity = result.get("candidate_checkpoint_identity")
    if not isinstance(identity, Mapping):
        raise RwWorkerClientError(
            "Clustered replication response field 'candidate_checkpoint_identity' must be a mapping"
        )
    for key in ("path", "current_path"):
        value = identity.get(key)
        if value is None:
            continue
        if not isinstance(value, str) or not value:
            raise RwWorkerClientError(
                f"Clustered replication candidate_checkpoint_identity.{key} must be a non-empty string"
            )
        normalized_value = normalize_worker_path(value)
        if normalized_value != expected_path:
            raise RwWorkerClientError(
                f"Clustered replication candidate_checkpoint_identity.{key} mismatch: "
                f"expected {expected_path}, got {normalized_value}"
            )
    byte_count = identity.get("byte_count")
    if not isinstance(byte_count, int) or isinstance(byte_count, bool) or byte_count < 0:
        raise RwWorkerClientError(
            "Clustered replication candidate_checkpoint_identity.byte_count must be a non-negative integer"
        )
    sha256 = identity.get("sha256")
    if not isinstance(sha256, str) or not sha256:
        raise RwWorkerClientError(
            "Clustered replication candidate_checkpoint_identity.sha256 must be a non-empty string"
        )
    try:
        actual_identity = fingerprint_checkpoint(expected_path)
    except OSError as exc:
        raise RwWorkerClientError(
            "Clustered replication candidate checkpoint could not be fingerprinted: "
            f"{expected_path}"
        ) from exc
    if actual_identity.byte_count != byte_count:
        raise RwWorkerClientError(
            "Clustered replication candidate_checkpoint_identity.byte_count mismatch"
        )
    if actual_identity.sha256 != sha256:
        raise RwWorkerClientError(
            "Clustered replication candidate_checkpoint_identity.sha256 mismatch"
        )


def validate_detour_move_candidate_identity(
    result: Mapping[str, Any],
    *,
    expected_candidate_path: str | Path,
) -> None:
    expected_path = normalize_worker_path(expected_candidate_path)
    candidate_path = result.get("candidate_dcp_path")
    if not isinstance(candidate_path, str) or not candidate_path:
        raise RwWorkerClientError(
            "Detour move response field 'candidate_dcp_path' must be a non-empty string"
        )
    actual_candidate_path = normalize_worker_path(candidate_path)
    if actual_candidate_path != expected_path:
        raise RwWorkerClientError(
            "Detour move candidate_dcp_path mismatch: "
            f"expected {expected_path}, got {actual_candidate_path}"
        )
    identity = result.get("candidate_checkpoint_identity")
    if not isinstance(identity, Mapping):
        raise RwWorkerClientError(
            "Detour move response field 'candidate_checkpoint_identity' must be a mapping"
        )
    for key in ("path", "current_path"):
        value = identity.get(key)
        if value is None:
            continue
        if not isinstance(value, str) or not value:
            raise RwWorkerClientError(
                f"Detour move candidate_checkpoint_identity.{key} must be a non-empty string"
            )
        normalized_value = normalize_worker_path(value)
        if normalized_value != expected_path:
            raise RwWorkerClientError(
                f"Detour move candidate_checkpoint_identity.{key} mismatch: "
                f"expected {expected_path}, got {normalized_value}"
            )
    byte_count = identity.get("byte_count")
    if not isinstance(byte_count, int) or isinstance(byte_count, bool) or byte_count < 0:
        raise RwWorkerClientError(
            "Detour move candidate_checkpoint_identity.byte_count must be a non-negative integer"
        )
    sha256 = identity.get("sha256")
    if not isinstance(sha256, str) or not sha256:
        raise RwWorkerClientError(
            "Detour move candidate_checkpoint_identity.sha256 must be a non-empty string"
        )
    try:
        actual_identity = fingerprint_checkpoint(expected_path)
    except OSError as exc:
        raise RwWorkerClientError(
            "Detour move candidate checkpoint could not be fingerprinted: "
            f"{expected_path}"
        ) from exc
    if actual_identity.byte_count != byte_count:
        raise RwWorkerClientError(
            "Detour move candidate_checkpoint_identity.byte_count mismatch"
        )
    if actual_identity.sha256 != sha256:
        raise RwWorkerClientError(
            "Detour move candidate_checkpoint_identity.sha256 mismatch"
        )


def validate_replication_source_checkpoint_identity(
    source_checkpoint_identity: Mapping[str, Any] | None,
) -> dict[str, Any]:
    return _validate_required_checkpoint_identity(
        source_checkpoint_identity,
        context="Clustered replication",
    )


def validate_detour_move_source_checkpoint_identity(
    source_checkpoint_identity: Mapping[str, Any] | None,
) -> dict[str, Any]:
    return _validate_required_checkpoint_identity(
        source_checkpoint_identity,
        context="Detour move",
    )


def _validate_detour_move_candidate_path_safety(
    *,
    candidate_path: str,
    source_checkpoint_identity: Mapping[str, Any],
) -> None:
    source_path = normalize_worker_path(str(source_checkpoint_identity["path"]))
    candidate_name = Path(candidate_path).name.lower()
    if candidate_path == source_path:
        raise RwWorkerClientError(
            "Detour move candidate path safety violation: candidate_dcp_path must not equal source_checkpoint_identity.path"
        )
    if candidate_name == "official_output.dcp":
        raise RwWorkerClientError(
            "Detour move candidate path safety violation: candidate_dcp_path must not be official_output.dcp"
        )


def validate_source_checkpoint_identity(
    source_checkpoint_identity: Mapping[str, Any] | None,
) -> dict[str, Any]:
    return _validate_required_checkpoint_identity(
        source_checkpoint_identity,
        context="Selective reroute",
    )


def _validate_required_checkpoint_identity(
    source_checkpoint_identity: Mapping[str, Any] | None,
    *,
    context: str,
) -> dict[str, Any]:
    if not isinstance(source_checkpoint_identity, Mapping) or not source_checkpoint_identity:
        raise RwWorkerClientError(
            f"{context} request requires source_checkpoint_identity"
        )
    path_value = source_checkpoint_identity.get("path")
    if not isinstance(path_value, str) or not path_value:
        raise RwWorkerClientError(
            f"{context} source_checkpoint_identity.path must be a non-empty string"
        )
    byte_count = source_checkpoint_identity.get("byte_count")
    if not isinstance(byte_count, int) or isinstance(byte_count, bool) or byte_count < 0:
        raise RwWorkerClientError(
            f"{context} source_checkpoint_identity.byte_count must be a non-negative integer"
        )
    sha256 = source_checkpoint_identity.get("sha256")
    if not isinstance(sha256, str) or not sha256:
        raise RwWorkerClientError(
            f"{context} source_checkpoint_identity.sha256 must be a non-empty string"
        )
    return {
        "path": normalize_worker_path(path_value),
        "byte_count": byte_count,
        "sha256": sha256,
    }


def _validate_clustered_replication_plan_payload(plan: Mapping[str, Any]) -> None:
    plan_digest = plan.get("plan_digest")
    if not isinstance(plan_digest, str) or not plan_digest.startswith(
        "replication-plan-sha256:"
    ):
        raise RwWorkerClientError(
            "Clustered replication plan field 'plan_digest' must use replication-plan-sha256"
        )
    scope_digest = plan.get("scope_digest")
    if not isinstance(scope_digest, str) or not scope_digest.startswith(
        "replication-scope-sha256:"
    ):
        raise RwWorkerClientError(
            "Clustered replication plan field 'scope_digest' must use replication-scope-sha256"
        )
    source_identity = plan.get("source_checkpoint_identity")
    if not isinstance(source_identity, Mapping):
        raise RwWorkerClientError(
            "Clustered replication plan source_checkpoint_identity must be a mapping"
        )
    _validate_required_checkpoint_identity(
        source_identity,
        context="Clustered replication plan",
    )
    _validate_clustered_replication_action_params(
        plan.get("normalized_action_params"),
        context="Clustered replication plan normalized_action_params",
    )
    _validate_clustered_replication_action_params(
        plan.get("selected_planner_caps"),
        context="Clustered replication plan selected_planner_caps",
    )
    selected_object = plan.get("selected_object")
    if not isinstance(selected_object, Mapping) or not selected_object:
        raise RwWorkerClientError(
            "Clustered replication plan selected_object must be a non-empty mapping"
        )
    replication_type = plan.get("replication_type")
    if replication_type not in {
        "ff_driver_fanout_replication_v1",
        "lut_cell_replication_v1",
        "equivalent_driver_rewire_v1",
        "short_cone_replication_v1",
    }:
        raise RwWorkerClientError(
            "Clustered replication plan replication_type is unsupported"
        )
    sink_clusters = plan.get("sink_clusters")
    if (
        not isinstance(sink_clusters, list)
        or not sink_clusters
        or not all(isinstance(item, Mapping) for item in sink_clusters)
    ):
        raise RwWorkerClientError(
            "Clustered replication plan sink_clusters must be a non-empty list of mappings"
        )
    replica_count = plan.get("selected_replica_count")
    if not isinstance(replica_count, int) or isinstance(replica_count, bool) or replica_count < 0:
        raise RwWorkerClientError(
            "Clustered replication plan selected_replica_count must be a non-negative integer"
        )
    replication_type = plan.get("replication_type")
    if replication_type != "equivalent_driver_rewire_v1" and replica_count <= 0:
        raise RwWorkerClientError(
            "Clustered replication plan selected_replica_count must be positive for clone replication"
        )
    if replication_type == "equivalent_driver_rewire_v1" and replica_count != 0:
        raise RwWorkerClientError(
            "Clustered replication plan selected_replica_count must be zero for equivalent-driver rewire"
        )
    if replication_type == "short_cone_replication_v1":
        if selected_object.get("source_object_kind") != "short_cone":
            raise RwWorkerClientError(
                "Clustered replication plan short-cone selected_object_kind must be short_cone"
            )
        if not isinstance(selected_object.get("cone_root"), str) or not selected_object.get("cone_root"):
            raise RwWorkerClientError(
                "Clustered replication plan short-cone selected_object must include cone_root"
            )
        for field_name in ("cone_cell_count", "cone_depth"):
            field_value = selected_object.get(field_name)
            if (
                not isinstance(field_value, int)
                or isinstance(field_value, bool)
                or field_value <= 0
            ):
                raise RwWorkerClientError(
                    "Clustered replication plan short-cone selected_object "
                    f"{field_name} must be a positive integer"
                )
        selected_caps = plan.get("selected_planner_caps")
        if isinstance(selected_caps, Mapping):
            max_cone_cells = selected_caps.get("max_cone_cells", 0)
            max_cone_depth = selected_caps.get("max_cone_depth", 0)
            if not isinstance(max_cone_cells, int) or isinstance(max_cone_cells, bool):
                max_cone_cells = 0
            if not isinstance(max_cone_depth, int) or isinstance(max_cone_depth, bool):
                max_cone_depth = 0
            if selected_object["cone_cell_count"] > max_cone_cells:
                raise RwWorkerClientError(
                    "Clustered replication plan short-cone cone_cell_count exceeds max_cone_cells"
                )
            if selected_object["cone_depth"] > max_cone_depth:
                raise RwWorkerClientError(
                    "Clustered replication plan short-cone cone_depth exceeds max_cone_depth"
                )
    sink_group_count = plan.get("selected_sink_group_count")
    if (
        not isinstance(sink_group_count, int)
        or isinstance(sink_group_count, bool)
        or sink_group_count != len(sink_clusters)
    ):
        raise RwWorkerClientError(
            "Clustered replication plan selected_sink_group_count must match sink_clusters"
        )
    placement_targets = plan.get("placement_targets")
    required_placement_target_count = replica_count
    if replication_type == "short_cone_replication_v1":
        required_placement_target_count = replica_count * selected_object.get(
            "cone_cell_count",
            0,
        )
    if (
        not isinstance(placement_targets, list)
        or len(placement_targets) < required_placement_target_count
        or not all(isinstance(item, Mapping) for item in placement_targets)
    ):
        requirement = (
            "short-cone selected_replica_count * cone_cell_count"
            if replication_type == "short_cone_replication_v1"
            else "selected replicas"
        )
        raise RwWorkerClientError(
            f"Clustered replication plan placement_targets must cover {requirement}"
        )
    if replication_type == "short_cone_replication_v1":
        for item in placement_targets:
            for field_name in (
                "replica_id",
                "cone_copy_id",
                "cone_cell_id",
                "source_cell",
                "site",
                "bel",
            ):
                field_value = item.get(field_name)
                if not isinstance(field_value, str) or not field_value:
                    raise RwWorkerClientError(
                        "Clustered replication plan short-cone placement_targets "
                        f"must include non-empty {field_name}"
                    )
        expected_replica_ids = {f"replica_{index}" for index in range(replica_count)}
        for item in placement_targets:
            replica_id = item.get("replica_id")
            cone_copy_id = item.get("cone_copy_id")
            if replica_id not in expected_replica_ids or cone_copy_id != replica_id:
                raise RwWorkerClientError(
                    "Clustered replication plan short-cone placement_targets must "
                    "map each cone_copy_id to the matching selected replica_id"
                )
        cone_cells = selected_object.get("cone_cells")
        if isinstance(cone_cells, list) and cone_cells:
            cone_cell_names = {cell for cell in cone_cells if isinstance(cell, str) and cell}
            target_counts: dict[str, int] = {}
            target_pairs: set[tuple[str, str]] = set()
            for item in placement_targets:
                if not isinstance(item, Mapping):
                    continue
                source_cell = item.get("source_cell")
                if isinstance(source_cell, str) and source_cell:
                    target_counts[source_cell] = target_counts.get(source_cell, 0) + 1
                    replica_id = item.get("replica_id")
                    if isinstance(replica_id, str) and replica_id:
                        target_pairs.add((replica_id, source_cell))
            if cone_cell_names != set(cone_cells) or any(
                target_counts.get(cell, 0) < replica_count
                for cell in cone_cell_names
            ):
                raise RwWorkerClientError(
                    "Clustered replication plan placement_targets must include each "
                    "short-cone cone_cells source_cell for every selected replica"
                )
            if any(
                (replica_id, cone_cell) not in target_pairs
                for replica_id in expected_replica_ids
                for cone_cell in cone_cell_names
            ):
                raise RwWorkerClientError(
                    "Clustered replication plan placement_targets must include each "
                    "short-cone cone_cells source_cell in every cone copy"
                )
    partition_evidence = plan.get("partition_evidence")
    if not isinstance(partition_evidence, Mapping) or not partition_evidence:
        raise RwWorkerClientError(
            "Clustered replication plan partition_evidence must be a non-empty mapping"
        )
    reason_tags = plan.get("reason_tags")
    if (
        not isinstance(reason_tags, list)
        or not reason_tags
        or not all(isinstance(item, str) and item for item in reason_tags)
    ):
        raise RwWorkerClientError(
            "Clustered replication plan reason_tags must be non-empty strings"
        )
    planner_score = plan.get("planner_score")
    if planner_score is not None and not _is_finite_number(planner_score):
        raise RwWorkerClientError(
            "Clustered replication plan planner_score must be a finite number when present"
        )
    candidate_rank = plan.get("candidate_rank")
    if candidate_rank is not None and (
        not isinstance(candidate_rank, int)
        or isinstance(candidate_rank, bool)
        or candidate_rank <= 0
    ):
        raise RwWorkerClientError(
            "Clustered replication plan candidate_rank must be a positive integer when present"
        )
    score_components = plan.get("planner_score_components")
    if score_components is not None and not isinstance(score_components, Mapping):
        raise RwWorkerClientError(
            "Clustered replication plan planner_score_components must be a mapping when present"
        )
    recomputed_plan_digest = clustered_replication_plan_payload_digest(plan)
    if plan_digest != recomputed_plan_digest:
        raise RwWorkerClientError(
            "Clustered replication plan_digest mismatch for replication_plan payload"
        )


def _validate_detour_move_plan_payload(plan: Mapping[str, Any]) -> None:
    plan_digest = plan.get("plan_digest")
    if not isinstance(plan_digest, str) or not plan_digest.startswith(
        "detour-move-plan-sha256:"
    ):
        raise RwWorkerClientError(
            "Detour move plan field 'plan_digest' must use detour-move-plan-sha256"
        )
    scope_digest = plan.get("scope_digest")
    if not isinstance(scope_digest, str) or not scope_digest.startswith(
        "detour-move-scope-sha256:"
    ):
        raise RwWorkerClientError(
            "Detour move plan field 'scope_digest' must use detour-move-scope-sha256"
        )
    if plan.get("plan_kind") != "detour_local_move_v1":
        raise RwWorkerClientError(
            "Detour move plan plan_kind must be detour_local_move_v1"
        )
    action_id = plan.get("action_id")
    if not isinstance(action_id, str) or not action_id:
        raise RwWorkerClientError("Detour move plan action_id must be non-empty")
    source_identity = plan.get("source_checkpoint_identity")
    if not isinstance(source_identity, Mapping):
        raise RwWorkerClientError(
            "Detour move plan source_checkpoint_identity must be a mapping"
        )
    _validate_required_checkpoint_identity(source_identity, context="Detour move plan")
    normalized_action_params = _validate_detour_move_action_params(
        action_id=action_id,
        params=plan.get("normalized_action_params"),
        context="Detour move plan normalized_action_params",
    )
    selected_caps = _validate_detour_move_action_params(
        action_id=action_id,
        params=plan.get("selected_planner_caps"),
        context="Detour move plan selected_planner_caps",
    )
    if _json_ready(selected_caps) != _json_ready(normalized_action_params):
        raise RwWorkerClientError(
            "Detour move plan selected_planner_caps must match normalized_action_params"
        )
    for field_name in (
        "selected_timing_evidence",
        "evidence_snapshot_summary",
        "target_legality_evidence",
        "fence_evidence",
        "repair_scope",
        "route_preservation_claims",
        "planner_score_components",
        "rejected_counts_by_reason",
        "placement_bucket_summary",
    ):
        if not isinstance(plan.get(field_name), Mapping):
            raise RwWorkerClientError(
                f"Detour move plan field {field_name!r} must be a mapping"
            )
    _validate_detour_move_evidence_snapshot_summary(
        plan["evidence_snapshot_summary"]
    )
    for field_name in (
        "moved_cells",
        "target_placements",
        "impacted_nets",
        "rejected_candidate_summaries",
    ):
        value = plan.get(field_name)
        if not isinstance(value, list):
            raise RwWorkerClientError(
                f"Detour move plan field {field_name!r} must be a list"
            )
    if not plan["moved_cells"] or not all(
        isinstance(item, Mapping) for item in plan["moved_cells"]
    ):
        raise RwWorkerClientError(
            "Detour move plan moved_cells must be a non-empty list of mappings"
        )
    if not plan["target_placements"] or not all(
        isinstance(item, Mapping) for item in plan["target_placements"]
    ):
        raise RwWorkerClientError(
            "Detour move plan target_placements must be a non-empty list of mappings"
        )
    if not all(isinstance(item, str) and item for item in plan["impacted_nets"]):
        raise RwWorkerClientError(
            "Detour move plan impacted_nets must be strings"
        )
    repair_scope = plan["repair_scope"]
    repair_nets = repair_scope.get("net_names")
    if not isinstance(repair_nets, list) or not all(
        isinstance(item, str) and item for item in repair_nets
    ):
        raise RwWorkerClientError(
            "Detour move plan repair_scope.net_names must be a list of strings"
        )
    if not set(repair_nets).issubset(set(plan["impacted_nets"])):
        raise RwWorkerClientError(
            "Detour move plan repair_scope.net_names must be a subset of impacted_nets"
        )
    repair_pins = repair_scope.get("pin_names", [])
    if not isinstance(repair_pins, list) or not all(
        isinstance(item, str) and item for item in repair_pins
    ):
        raise RwWorkerClientError(
            "Detour move plan repair_scope.pin_names must be a list of strings"
        )
    if repair_pins:
        raise RwWorkerClientError(
            "Detour move plan repair_scope.pin_names must be empty for targeted_nets_delay"
        )
    if len(plan["moved_cells"]) > int(normalized_action_params["max_moved_cells"]):
        raise RwWorkerClientError(
            "Detour move plan moved_cells exceeds max_moved_cells"
        )
    if len(plan["impacted_nets"]) > int(normalized_action_params["max_impacted_nets"]):
        raise RwWorkerClientError(
            "Detour move plan impacted_nets exceeds max_impacted_nets"
        )
    if len(repair_nets) > int(normalized_action_params["max_route_repair_nets"]):
        raise RwWorkerClientError(
            "Detour move plan repair_scope.net_names exceeds max_route_repair_nets"
        )
    if not _is_finite_number(plan.get("planner_score")):
        raise RwWorkerClientError("Detour move plan planner_score must be finite")
    recomputed_plan_digest = detour_move_plan_payload_digest(plan)
    if plan_digest != recomputed_plan_digest:
        raise RwWorkerClientError(
            "Detour move plan_digest mismatch for movement_plan payload"
        )


def _validate_detour_move_evidence_snapshot_summary(evidence: Mapping[str, Any]) -> None:
    if not evidence:
        raise RwWorkerClientError(
            "Detour move plan evidence_snapshot_summary must be non-empty"
        )
    if evidence.get("snapshot_contract") != "detour_move_evidence_snapshot_v2":
        raise RwWorkerClientError(
            "Detour move plan evidence_snapshot_summary.snapshot_contract must be detour_move_evidence_snapshot_v2"
        )
    identity_status = evidence.get("snapshot_identity_status")
    if not isinstance(identity_status, str) or not identity_status:
        raise RwWorkerClientError(
            "Detour move plan evidence_snapshot_summary.snapshot_identity_status must be non-empty"
        )
    for field_name in (
        "candidate_group_count",
        "max_detour_ratio",
        "detour_support_value",
    ):
        if not _is_finite_number(evidence.get(field_name)):
            raise RwWorkerClientError(
                f"Detour move plan evidence_snapshot_summary.{field_name} must be finite"
            )
    for field_name in (
        "detour_supported_by_branch_geometry",
        "congestion_overlap_present",
    ):
        if not isinstance(evidence.get(field_name), bool):
            raise RwWorkerClientError(
                f"Detour move plan evidence_snapshot_summary.{field_name} must be boolean"
            )


def _validate_detour_move_changed_objects(changed: Mapping[str, Any]) -> None:
    for field_name in (
        "logical_cells",
        "logical_nets",
        "physical_cells",
        "physical_nets",
        "site_instances",
    ):
        value = changed.get(field_name)
        if not isinstance(value, list) or not all(
            isinstance(item, str) and item for item in value
        ):
            raise RwWorkerClientError(
                f"Detour move changed_objects.{field_name} must be a list of strings"
            )
    if changed.get("logical_cells") or changed.get("logical_nets"):
        raise RwWorkerClientError(
            "Detour move changed_objects must not include logical_cells or logical_nets"
        )


def _validate_detour_move_repair_scope(
    repair_scope: Mapping[str, Any],
    *,
    impacted_nets: object,
) -> None:
    if repair_scope.get("mode") != "targeted_nets_delay":
        raise RwWorkerClientError(
            "Detour move repair_scope.mode must be targeted_nets_delay"
        )
    net_names = repair_scope.get("net_names")
    if not isinstance(net_names, list) or not all(
        isinstance(item, str) and item for item in net_names
    ):
        raise RwWorkerClientError(
            "Detour move repair_scope.net_names must be a list of strings"
        )
    if not isinstance(impacted_nets, list) or not set(net_names).issubset(
        {item for item in impacted_nets if isinstance(item, str)}
    ):
        raise RwWorkerClientError(
            "Detour move repair_scope.net_names must be a subset of movement_plan impacted_nets"
        )
    pin_names = repair_scope.get("pin_names", [])
    if not isinstance(pin_names, list) or not all(
        isinstance(item, str) and item for item in pin_names
    ):
        raise RwWorkerClientError(
            "Detour move repair_scope.pin_names must be a list of strings"
        )
    if pin_names:
        raise RwWorkerClientError(
            "Detour move repair_scope.pin_names must be empty for targeted_nets_delay"
        )
    cell_names = repair_scope.get("cell_names", [])
    if not isinstance(cell_names, list) or not all(
        isinstance(item, str) and item for item in cell_names
    ):
        raise RwWorkerClientError(
            "Detour move repair_scope.cell_names must be a list of strings"
        )


def _validate_detour_move_movement_proof(
    proof: Mapping[str, Any],
    *,
    plan: Mapping[str, Any],
    changed_objects: Mapping[str, Any],
    repair_scope: Mapping[str, Any],
) -> None:
    if proof.get("proof_kind") != "detour_physical_move_v1":
        raise RwWorkerClientError(
            "Detour move movement_proof.proof_kind must be detour_physical_move_v1"
        )
    proof_digest = proof.get("proof_digest")
    if not isinstance(proof_digest, str) or not proof_digest.startswith(
        "detour-move-proof-sha256:"
    ):
        raise RwWorkerClientError(
            "Detour move movement_proof.proof_digest must use detour-move-proof-sha256"
        )
    if proof_digest != detour_move_proof_payload_digest(proof):
        raise RwWorkerClientError("Detour move movement_proof proof_digest mismatch")
    if proof.get("plan_digest") != plan.get("plan_digest"):
        raise RwWorkerClientError(
            "Detour move movement_proof.plan_digest must match movement_plan"
        )
    if proof.get("scope_digest") != plan.get("scope_digest"):
        raise RwWorkerClientError(
            "Detour move movement_proof.scope_digest must match movement_plan"
        )
    logical = proof.get("logical_immutability_proof")
    if not isinstance(logical, Mapping):
        raise RwWorkerClientError(
            "Detour move movement_proof.logical_immutability_proof must be a mapping"
        )
    if logical.get("status") not in {"claimed", "proven"}:
        raise RwWorkerClientError(
            "Detour move movement_proof logical immutability status is invalid"
        )
    for field_name in (
        "same_logical_cells",
        "same_logical_nets",
        "same_logical_connectivity",
    ):
        if logical.get(field_name) is not True:
            raise RwWorkerClientError(
                f"Detour move movement_proof logical immutability field {field_name} must be true"
            )
    if logical.get("changed_logical_cells") or logical.get("changed_logical_nets"):
        raise RwWorkerClientError(
            "Detour move movement_proof cannot claim changed logical objects"
        )
    proof_changed = proof.get("changed_objects")
    if not isinstance(proof_changed, Mapping):
        raise RwWorkerClientError(
            "Detour move movement_proof.changed_objects must be a mapping"
        )
    _validate_detour_move_changed_objects(proof_changed)
    if _json_ready(proof_changed) != _json_ready(changed_objects):
        raise RwWorkerClientError(
            "Detour move movement_proof.changed_objects must match apply response"
        )
    proof_scope = proof.get("vivado_repair_scope")
    if not isinstance(proof_scope, Mapping):
        raise RwWorkerClientError(
            "Detour move movement_proof.vivado_repair_scope must be a mapping"
        )
    if _json_ready(proof_scope) != _json_ready(repair_scope):
        raise RwWorkerClientError(
            "Detour move movement_proof.vivado_repair_scope must match apply response"
        )
    moved = proof.get("moved_cell_proof")
    if not isinstance(moved, list) or not moved or not all(
        isinstance(item, Mapping) for item in moved
    ):
        raise RwWorkerClientError(
            "Detour move movement_proof.moved_cell_proof must be a non-empty list"
        )
    authority = proof.get("final_signoff_authority")
    if (
        not isinstance(authority, Mapping)
        or authority.get("authority")
        != "vivado_promotion_gate_contest_fmax_route_hold_pulse_equivalence"
        or authority.get("equivalence_mode") != "EXACT_LOGICAL_HASH"
    ):
        raise RwWorkerClientError(
            "Detour move movement_proof final_signoff_authority must require exact logical hash plus Vivado signoff"
        )


def _validate_clustered_replication_action_params(
    params: object,
    *,
    context: str,
) -> dict[str, Any]:
    if not isinstance(params, Mapping):
        raise RwWorkerClientError(f"{context} must be a mapping")
    values = dict(params)
    missing = [
        field
        for field in _CLUSTERED_REPLICATION_ACTION_PARAM_FIELDS
        if field not in values
    ]
    if missing:
        raise RwWorkerClientError(f"{context} must include {missing[0]}")
    unexpected = sorted(set(values) - set(_CLUSTERED_REPLICATION_ACTION_PARAM_FIELDS))
    if unexpected:
        raise RwWorkerClientError(f"{context} has unsupported field {unexpected[0]}")
    allowed_types = values.get("allowed_replication_types")
    if (
        not isinstance(allowed_types, list)
        or not allowed_types
        or not all(isinstance(item, str) and item for item in allowed_types)
    ):
        raise RwWorkerClientError(
            f"{context}.allowed_replication_types must be a non-empty list of strings"
        )
    for field_name in _CLUSTERED_REPLICATION_INT_PARAM_FIELDS:
        field_value = values.get(field_name)
        if (
            not isinstance(field_value, int)
            or isinstance(field_value, bool)
            or field_value <= 0
        ):
            raise RwWorkerClientError(f"{context}.{field_name} must be a positive integer")
    for field_name in _CLUSTERED_REPLICATION_BOOL_PARAM_FIELDS:
        if not isinstance(values.get(field_name), bool):
            raise RwWorkerClientError(f"{context}.{field_name} must be a boolean")
    for field_name in _CLUSTERED_REPLICATION_NUMBER_PARAM_FIELDS:
        if not _is_finite_number(values.get(field_name)):
            raise RwWorkerClientError(f"{context}.{field_name} must be a finite number")
    if float(values["timing_estimate_strong_unfavorable_margin_ps"]) < 0.0:
        raise RwWorkerClientError(
            f"{context}.timing_estimate_strong_unfavorable_margin_ps must be non-negative"
        )
    if float(values["timing_estimate_max_boundary_to_output_ratio"]) <= 0.0:
        raise RwWorkerClientError(
            f"{context}.timing_estimate_max_boundary_to_output_ratio must be positive"
        )
    if float(values["timing_estimate_geometry_slack_ratio"]) < 0.0:
        raise RwWorkerClientError(
            f"{context}.timing_estimate_geometry_slack_ratio must be non-negative"
        )
    for field_name in (
        "clustered_sandbox_close_relief_ratio",
        "clustered_sandbox_safer_destination_relief_ratio",
    ):
        field_value = float(values[field_name])
        if field_value <= 0.0 or field_value > 1.0:
            raise RwWorkerClientError(f"{context}.{field_name} must be in (0, 1]")
    if (
        float(values["clustered_sandbox_safer_destination_relief_ratio"])
        > float(values["clustered_sandbox_close_relief_ratio"])
    ):
        raise RwWorkerClientError(
            f"{context}.clustered_sandbox_safer_destination_relief_ratio "
            "must be <= clustered_sandbox_close_relief_ratio"
        )
    if float(values["lut_min_moved_sink_fraction"]) < 0.0:
        raise RwWorkerClientError(
            f"{context}.lut_min_moved_sink_fraction must be non-negative"
        )
    if float(values["short_cone_min_marginal_benefit_per_replica"]) < 0.0:
        raise RwWorkerClientError(
            f"{context}.short_cone_min_marginal_benefit_per_replica must be non-negative"
        )
    if float(values["load_relief_min_route_span_reduction"]) < 0.0:
        raise RwWorkerClientError(
            f"{context}.load_relief_min_route_span_reduction must be non-negative"
        )
    if float(values["load_relief_min_moved_branch_outlier_score"]) < 0.0:
        raise RwWorkerClientError(
            f"{context}.load_relief_min_moved_branch_outlier_score must be non-negative"
        )
    if float(values["short_cone_model_positive_cap_bump_min_benefit_ps"]) < 0.0:
        raise RwWorkerClientError(
            f"{context}.short_cone_model_positive_cap_bump_min_benefit_ps must be non-negative"
        )
    if int(values["ff_model_eligible_min_fanout"]) > int(values["ff_green_fanout_threshold"]):
        raise RwWorkerClientError(
            f"{context}.ff_model_eligible_min_fanout must be <= ff_green_fanout_threshold"
        )
    for field_name in _CLUSTERED_REPLICATION_MODE_PARAM_FIELDS:
        if values.get(field_name) not in _CLUSTERED_REPLICATION_BENEFIT_GATE_MODES:
            raise RwWorkerClientError(f"{context}.{field_name} has unsupported mode")
    if values.get("timing_estimate_pruning_mode") not in (
        _CLUSTERED_REPLICATION_TIMING_PRUNING_MODES
    ):
        raise RwWorkerClientError(
            f"{context}.timing_estimate_pruning_mode has unsupported mode"
        )
    if values.get("planning_root_generation_policy") not in (
        _CLUSTERED_REPLICATION_PLANNING_ROOT_GENERATION_POLICIES
    ):
        raise RwWorkerClientError(
            f"{context}.planning_root_generation_policy has unsupported mode"
        )
    for field_name in ("cluster_policy", "repair_mode"):
        if not isinstance(values.get(field_name), str) or not values.get(field_name):
            raise RwWorkerClientError(f"{context}.{field_name} must be a non-empty string")
    return values


def _validate_detour_move_action_params(
    *,
    action_id: str,
    params: object,
    context: str,
) -> dict[str, Any]:
    if not isinstance(params, Mapping):
        raise RwWorkerClientError(f"{context} must be a mapping")
    if action_id not in _DETOUR_MOVE_ACTION_IDS:
        raise RwWorkerClientError(f"{context} action_id is unsupported")
    values = dict(params)
    missing = [field for field in _DETOUR_MOVE_ACTION_PARAM_FIELDS if field not in values]
    if missing:
        raise RwWorkerClientError(f"{context} must include {missing[0]}")
    unexpected = sorted(set(values) - set(_DETOUR_MOVE_ACTION_PARAM_FIELDS))
    if unexpected:
        raise RwWorkerClientError(f"{context} has unsupported field {unexpected[0]}")
    for field_name in _DETOUR_MOVE_INT_PARAM_FIELDS:
        field_value = values.get(field_name)
        if (
            not isinstance(field_value, int)
            or isinstance(field_value, bool)
            or field_value < 0
        ):
            raise RwWorkerClientError(f"{context}.{field_name} must be a non-negative integer")
        if field_name != "fence_margin_tiles" and field_value <= 0:
            raise RwWorkerClientError(f"{context}.{field_name} must be a positive integer")
    for field_name in _DETOUR_MOVE_BOOL_PARAM_FIELDS:
        if not isinstance(values.get(field_name), bool):
            raise RwWorkerClientError(f"{context}.{field_name} must be a boolean")
    for field_name in _DETOUR_MOVE_NUMBER_PARAM_FIELDS:
        if not _is_finite_number(values.get(field_name)):
            raise RwWorkerClientError(f"{context}.{field_name} must be a finite number")
    if float(values["min_detour_ratio"]) <= 0.0:
        raise RwWorkerClientError(f"{context}.min_detour_ratio must be positive")
    if float(values["min_predicted_route_span_reduction"]) < 0.0:
        raise RwWorkerClientError(
            f"{context}.min_predicted_route_span_reduction must be non-negative"
        )
    if float(values["max_boundary_route_cost"]) < 0.0:
        raise RwWorkerClientError(f"{context}.max_boundary_route_cost must be non-negative")
    if values["allow_occupied_site_free_bel"]:
        raise RwWorkerClientError(f"{context}.allow_occupied_site_free_bel is blocked")
    if values["fence_mode"] not in {"none", "critical_path_window"}:
        raise RwWorkerClientError(f"{context}.fence_mode has unsupported mode")
    if action_id == "move.detour_guided" and values["fence_mode"] != "none":
        raise RwWorkerClientError(f"{context}.fence_mode has unsupported mode")
    if values["repair_mode"] != "targeted_nets_delay":
        raise RwWorkerClientError(f"{context}.repair_mode has unsupported mode")
    return {field: values[field] for field in _DETOUR_MOVE_ACTION_PARAM_FIELDS}


def _validate_detour_move_evidence_snapshot(
    feature_snapshot: object,
    *,
    source_identity: Mapping[str, Any],
) -> dict[str, Any]:
    if not isinstance(feature_snapshot, Mapping) or not feature_snapshot:
        raise RwWorkerClientError(
            "Detour move request feature_snapshot must be a non-empty mapping"
        )
    snapshot = dict(feature_snapshot)
    _validate_evidence_feature_snapshot_shape(snapshot)
    for forbidden_key in (
        "congestion_score",
        "route_fragility_score",
        "pathology_guess",
        "pathology_confidence",
        "net_delay_fraction_top20_mean",
        "logic_delay_fraction_top20_mean",
    ):
        if forbidden_key in snapshot:
            raise RwWorkerClientError(
                f"Detour move request feature_snapshot must not contain legacy field {forbidden_key!r}"
            )
    for sha_field in ("checkpoint_sha256", "source_checkpoint_sha256"):
        sha_value = snapshot.get(sha_field)
        if sha_value is not None and str(sha_value).lower() != str(
            source_identity["sha256"]
        ).lower():
            raise RwWorkerClientError(
                f"Detour move request feature_snapshot.{sha_field} must match source_checkpoint_identity.sha256"
            )
    for identity_field in ("source_checkpoint_identity", "checkpoint"):
        identity_value = snapshot.get(identity_field)
        if identity_value is None:
            continue
        if not isinstance(identity_value, Mapping):
            raise RwWorkerClientError(
                f"Detour move request feature_snapshot.{identity_field} must be a mapping"
            )
        identity = validate_detour_move_source_checkpoint_identity(identity_value)
        if _json_ready(identity) != _json_ready(dict(source_identity)):
            raise RwWorkerClientError(
                f"Detour move request feature_snapshot.{identity_field} must match source_checkpoint_identity"
            )
    return snapshot


def _validate_evidence_feature_snapshot_shape(snapshot: Mapping[str, Any]) -> None:
    if snapshot.get("schema_version") != "llm_physopt_feature_snapshot_v2":
        raise RwWorkerClientError(
            "Detour move request feature_snapshot.schema_version must be llm_physopt_feature_snapshot_v2"
        )
    if not isinstance(snapshot.get("benchmark_id"), str) or not snapshot["benchmark_id"]:
        raise RwWorkerClientError(
            "Detour move request feature_snapshot.benchmark_id must be non-empty"
        )
    global_context = snapshot.get("global_context")
    if not isinstance(global_context, Mapping):
        raise RwWorkerClientError(
            "Detour move request feature_snapshot.global_context must be a mapping"
        )
    if global_context.get("schema_version") != "llm_physopt_global_context_v2":
        raise RwWorkerClientError(
            "Detour move request feature_snapshot.global_context.schema_version must be llm_physopt_global_context_v2"
        )
    group_snapshot = snapshot.get("candidate_path_group_snapshot")
    if not isinstance(group_snapshot, Mapping):
        raise RwWorkerClientError(
            "Detour move request feature_snapshot.candidate_path_group_snapshot must be a mapping"
        )
    if group_snapshot.get("schema_version") != CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION:
        raise RwWorkerClientError(
            "Detour move request feature_snapshot.candidate_path_group_snapshot.schema_version must be "
            f"{CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION}"
        )
    groups = group_snapshot.get("candidate_path_groups")
    if not isinstance(groups, list):
        raise RwWorkerClientError(
            "Detour move request feature_snapshot.candidate_path_group_snapshot.candidate_path_groups must be a list"
        )
    group_ids: set[str] = set()
    for index, group in enumerate(groups):
        if not isinstance(group, Mapping):
            raise RwWorkerClientError(
                f"Detour move request candidate_path_groups[{index}] must be a mapping"
            )
        group_id = group.get("candidate_group_id")
        if not isinstance(group_id, str) or not group_id:
            raise RwWorkerClientError(
                f"Detour move request candidate_path_groups[{index}].candidate_group_id must be non-empty"
            )
        group_ids.add(group_id)
    reference_id = group_snapshot.get("current_most_critical_group_id")
    if groups and reference_id not in group_ids:
        raise RwWorkerClientError(
            "Detour move request current_most_critical_group_id must reference an emitted candidate group"
        )
    cross_group_context = group_snapshot.get("cross_group_context")
    if not isinstance(cross_group_context, Mapping):
        raise RwWorkerClientError(
            "Detour move request feature_snapshot.candidate_path_group_snapshot.cross_group_context must be a mapping"
        )
    if groups and cross_group_context.get("reference_group_id") != reference_id:
        raise RwWorkerClientError(
            "Detour move request cross_group_context.reference_group_id must match current_most_critical_group_id"
        )


def _validate_clustered_replication_apply_plan_contract(
    *,
    plan_payload: Mapping[str, Any],
    action_id: str,
    action_params: Mapping[str, Any],
    source_identity: Mapping[str, Any],
) -> None:
    plan_source_identity = validate_replication_source_checkpoint_identity(
        plan_payload.get("source_checkpoint_identity")
    )
    if plan_source_identity != dict(source_identity):
        raise RwWorkerClientError(
            "Clustered replication plan source_checkpoint_identity must match request source_checkpoint_identity"
        )
    if plan_payload.get("action_id") != action_id:
        raise RwWorkerClientError(
            "Clustered replication plan action_id must match request action_id"
        )
    requested_params = _json_ready(dict(action_params))
    normalized_action_params = plan_payload.get("normalized_action_params")
    if not isinstance(normalized_action_params, Mapping):
        raise RwWorkerClientError(
            "Clustered replication plan normalized_action_params must be a mapping"
        )
    if _json_ready(dict(normalized_action_params)) != requested_params:
        raise RwWorkerClientError(
            "Clustered replication plan normalized_action_params must match request action_params"
        )
    selected_planner_caps = plan_payload.get("selected_planner_caps")
    if not isinstance(selected_planner_caps, Mapping):
        raise RwWorkerClientError(
            "Clustered replication plan selected_planner_caps must be a mapping"
        )
    if _json_ready(dict(selected_planner_caps)) != requested_params:
        raise RwWorkerClientError(
            "Clustered replication plan selected_planner_caps must be compatible with request action_params"
        )


def _validate_detour_move_apply_plan_contract(
    *,
    plan_payload: Mapping[str, Any],
    action_id: str,
    action_params: Mapping[str, Any],
    source_identity: Mapping[str, Any],
) -> None:
    plan_source_identity = validate_detour_move_source_checkpoint_identity(
        plan_payload.get("source_checkpoint_identity")
    )
    if plan_source_identity != dict(source_identity):
        raise RwWorkerClientError(
            "Detour move plan source_checkpoint_identity must match request source_checkpoint_identity"
        )
    if plan_payload.get("action_id") != action_id:
        raise RwWorkerClientError(
            "Detour move plan action_id must match request action_id"
        )
    requested_params = _json_ready(dict(action_params))
    normalized_action_params = plan_payload.get("normalized_action_params")
    if not isinstance(normalized_action_params, Mapping):
        raise RwWorkerClientError(
            "Detour move plan normalized_action_params must be a mapping"
        )
    if _json_ready(dict(normalized_action_params)) != requested_params:
        raise RwWorkerClientError(
            "Detour move plan normalized_action_params must match request action_params"
        )
    selected_planner_caps = plan_payload.get("selected_planner_caps")
    if not isinstance(selected_planner_caps, Mapping):
        raise RwWorkerClientError(
            "Detour move plan selected_planner_caps must be a mapping"
        )
    if _json_ready(dict(selected_planner_caps)) != requested_params:
        raise RwWorkerClientError(
            "Detour move plan selected_planner_caps must be compatible with request action_params"
        )


def clustered_replication_plan_payload_digest(plan_payload: Mapping[str, Any]) -> str:
    semantic_payload = {
        str(key): value
        for key, value in dict(plan_payload).items()
        if key not in {"plan_digest", "scope_digest"}
    }
    encoded = json.dumps(
        _json_ready(semantic_payload),
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return "replication-plan-sha256:" + hashlib.sha256(encoded).hexdigest()


def detour_move_plan_payload_digest(plan_payload: Mapping[str, Any]) -> str:
    semantic_payload = {
        str(key): value
        for key, value in dict(plan_payload).items()
        if key not in {"plan_digest", "scope_digest"}
    }
    encoded = json.dumps(
        _json_ready(semantic_payload),
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return "detour-move-plan-sha256:" + hashlib.sha256(encoded).hexdigest()


def detour_move_proof_payload_digest(proof_payload: Mapping[str, Any]) -> str:
    semantic_payload = {
        str(key): value
        for key, value in dict(proof_payload).items()
        if key != "proof_digest"
    }
    encoded = json.dumps(
        _json_ready(semantic_payload),
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return "detour-move-proof-sha256:" + hashlib.sha256(encoded).hexdigest()


def _json_ready(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _json_ready(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_json_ready(item) for item in value]
    if isinstance(value, list):
        return [_json_ready(item) for item in value]
    if hasattr(value, "value"):
        return value.value
    return value


def _is_finite_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )
