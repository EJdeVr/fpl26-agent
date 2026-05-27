from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
import traceback
from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any


TOOL_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOL_DIR.parents[1]
SRC_ROOT = REPO_ROOT / "src"
BENCHMARK_TOOL_DIR = REPO_ROOT / "tools" / "benchmark"
for import_path in (SRC_ROOT, BENCHMARK_TOOL_DIR):
    if str(import_path) not in sys.path:
        sys.path.insert(0, str(import_path))

from dcp_retention import (  # type: ignore[import-not-found]
    DcpCleanupResult,
    discard_checkpoint_bundle_safely,
    discard_directory_safely,
    existing_checkpoint_bundle_paths,
)
from discovery import discover_dcps  # type: ignore[import-not-found]
from paths import filesystem_safe_id  # type: ignore[import-not-found]
from runner import prepare_worker_classpath  # type: ignore[import-not-found]

from fpl26_agent.config import AgentConfig, load_config
from fpl26_agent.actions import ActionExecutionRequest, build_default_action_registry
from fpl26_agent.feature_extraction_limits import (
    FeatureExtractionLimitError,
    feature_extraction_limits_metadata,
    validate_feature_extraction_limit,
)
from fpl26_agent.features import contracts
from fpl26_agent.features.cross_group import (
    CROSS_GROUP_CONTEXT_DIAGNOSTICS_SCHEMA_VERSION,
    CROSS_GROUP_MAX_DIAGNOSTIC_NET_SAMPLES_DEFAULT,
    CROSS_GROUP_MAX_SHARED_NETS_DEFAULT,
    CrossGroupContextConfig,
    build_cross_group_context,
)
from fpl26_agent.features.evidence_flags import (
    DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_SCHEMA_VERSION,
    EVIDENCE_FLAG_NAMES,
    EvidenceFlagConfig,
)
from fpl26_agent.features.extraction import (
    FEATURE_EVIDENCE_PRODUCER,
    FeatureEvidenceExtractionConfig,
    GLOBAL_FANOUT_TOP_NET_LIMIT_DEFAULT,
    OPTIMIZATION_BLOCKER_PBLOCK_SAMPLE_LIMIT_DEFAULT,
    extract_feature_evidence,
)
from fpl26_agent.features.llm_matrix import (
    build_llm_candidate_path_group_snapshot,
    build_llm_global_context,
)
from fpl26_agent.features.rapidwright_mapping import (
    RAPIDWRIGHT_ENRICHMENT_SCHEMA,
    RAPIDWRIGHT_MAPPING_REPORT_SCHEMA,
    RAPIDWRIGHT_MAPPING_REPORT_SOURCE,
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
    RW_ROUTE_BRANCH_DIAGNOSTIC_EMIT_LIMIT_DEFAULT,
    RW_ROUTE_BRANCH_CANDIDATE_EVALUATION_LIMIT_DEFAULT,
    RW_ROUTE_PRESSURE_WINDOW_HEIGHT_TILES_DEFAULT,
    RW_ROUTE_PRESSURE_WINDOW_WIDTH_TILES_DEFAULT,
    RW_FANOUT_DIAGNOSTIC_EMIT_LIMIT_DEFAULT,
    RW_CLB_HEADROOM_EXPANSION_TILES_DEFAULT,
    PATH_GROUP_PREDICATE_CROSS_GROUP_CONTEXT_ARTIFACT,
    PATH_GROUP_PREDICATE_CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT,
    PATH_GROUP_PREDICATE_ENRICHMENT_ARTIFACT,
    PATH_GROUP_PREDICATE_MAPPING_PAYLOAD_ARTIFACT,
    PATH_GROUP_PREDICATE_MAPPING_PAYLOAD_SCHEMA,
    PATH_GROUP_PREDICATE_MAPPING_REPORT_ARTIFACT,
    build_path_group_predicate_cross_group_snapshot,
    build_path_group_predicate_mapping_payload,
    validate_path_group_predicate_enrichment_report,
)
from fpl26_agent.features.path_group_branch_extraction import (
    ALLOWED_UNRESOLVED_REASONS,
    BRANCH_STATUS_RESOLVED,
    BRANCH_STATUS_UNRESOLVED,
    PATH_GROUP_BRANCH_EXTRACTION_ARTIFACT,
    PATH_GROUP_BRANCH_EXTRACTION_SCHEMA,
    PathGroupBranchExtractionReport,
    extract_path_group_seed_branches,
)
from fpl26_agent.features.path_group_anchor_resolution import (
    PATH_GROUP_ANCHOR_RESOLUTION_ARTIFACT,
    PATH_GROUP_ANCHOR_RESOLUTION_SCHEMA,
    PathGroupBranchAnchorResolution,
    resolve_branch_anchor_emit_throughs,
)
from fpl26_agent.features.path_group_creation import (
    ADMISSION_REASON_LOW_AMBIGUITY_VIVADO_OBJECT_OVERLAP,
    BRANCH_OVERLAP_STATUS_LOW_AMBIGUITY_VIVADO_OBJECT,
    GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER,
    GROUP_KIND_EXACT_SEED_BOUNDARY,
    LOW_AMBIGUITY_VIVADO_OBJECT_FALLBACK_SOURCE,
    MAX_GROUP_WIDTH,
    N_GROUPS,
    PATH_GROUP_BRANCH_CLUSTERING_SCHEMA,
    PATH_GROUP_BRANCH_CLUSTERS_ARTIFACT,
    PATH_GROUP_OBJECT_FALLBACK_CLUSTERING_SCHEMA,
    PATH_GROUP_OBJECT_FALLBACK_CLUSTERS_ARTIFACT,
    RAPIDWRIGHT_BRANCH_ANCHOR_SOURCE,
    PathGroupBranchClustering,
    build_branch_based_path_groups,
    build_path_groups_with_object_fallback,
)
from fpl26_agent.features.vivado_congestion import (
    VIVADO_CONGESTION_MAX_AREAS_DEFAULT,
)
from fpl26_agent.features.vivado_timing import (
    PATH_GROUP_SEED_POOL_ARTIFACT,
    PATH_GROUP_SEED_POOL_EXPORT_SCHEMA,
    PATH_GROUP_SEED_POOL_NWORST_DEFAULT,
    PATH_GROUP_SEED_POOL_SIZE_DEFAULT,
    TIMING_PATH_BRANCH_PAIR_SCAN_LIMIT_DEFAULT,
    TIMING_PATH_MAX_BRANCH_RECORDS_DEFAULT,
    TIMING_PATH_MAX_ORDERED_CELLS_DEFAULT,
    TIMING_PATH_MAX_ORDERED_PINS_DEFAULT,
    TIMING_PATH_SEGMENT_FALLBACK_LIMIT_DEFAULT,
    VIVADO_CRITICAL_PATH_EXPORT_SCHEMA,
    VIVADO_SELECTOR_VALIDATION_SCHEMA,
    SelectorValidationExport,
    VivadoCriticalPathExport,
    VivadoPathGroupSeedPoolExport,
    export_path_group_seed_pool,
)
from fpl26_agent.features.vivado_path_groups import (
    GENERATED_PATH_GROUP_RESOLUTION_ARTIFACT,
    GENERATED_PATH_GROUP_RESOLUTION_SCHEMA,
    GENERATED_PATH_GROUP_TCL_ARTIFACT,
    GENERATED_PATH_GROUP_TCL_SCHEMA,
    VIVADO_PATH_GROUP_VALIDATION_SCHEMA,
    GeneratedPathGroupResolutionExport,
    GeneratedPathGroupTclExport,
    VivadoPathGroupValidationExport,
    cheap_resolve_generated_path_groups,
    render_generated_path_groups_tcl,
)
from fpl26_agent.resources import resolve_resource_plan
from fpl26_agent.recipes.base import validate_recipe_provenance
from fpl26_agent.runtime.measurement import measure_current_best
from fpl26_agent.sessions.rw_worker_client import RwWorkerClient
from fpl26_agent.sessions.vivado_session import VivadoSession
from fpl26_agent.types import EquivalenceMode
from fpl26_agent.utils.json_io import write_json_atomic
from fpl26_agent.validation.equivalence import OfficialLogicalFingerprintCache
from fpl26_agent.validation.checkpoint_manager import (
    CheckpointManager,
    EngineReloadProvenance,
    fingerprint_checkpoint,
)
from fpl26_agent.validation.promotion_gate import (
    PromotionGateRequest,
    run_promotion_gate,
)


DEFAULT_OUTPUT_ROOT = TOOL_DIR / "outputs"
DEFAULT_WORK_ROOT = TOOL_DIR / "_work"
SUMMARY_FILENAME = "feature_extraction_benchmark_summary.json"
PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_SCHEMA = (
    "path_group_seed_clustering_checkpoint_v1"
)
PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_ARTIFACT = (
    "path_group_seed_clustering_checkpoint.json"
)
PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_SOURCE = (
    "Prompt 8 seed-path clustering benchmark checkpoint"
)


class FeatureExtractionBenchmarkError(RuntimeError):
    pass


class _FeatureExtractionFlowComplete(Exception):
    pass


class _FeatureExtractionTimelineLogger:
    def __init__(
        self,
        *,
        run_id: str,
        benchmark_id: str,
        case_name: str,
        case_index: int,
        case_total: int,
        input_dcp: Path,
        output_dir: Path,
        artifact_dir: Path,
        work_dir: Path,
        timeline_json: Path,
        timeline_md: Path,
    ) -> None:
        self.run_id = run_id
        self.benchmark_id = benchmark_id
        self.case_name = case_name
        self.case_index = case_index
        self.case_total = case_total
        self.input_dcp = input_dcp.resolve()
        self.output_dir = output_dir
        self.artifact_dir = artifact_dir
        self.work_dir = work_dir
        self.timeline_json = timeline_json
        self.timeline_md = timeline_md
        self.started = time.perf_counter()
        self.events: list[dict[str, Any]] = []

    def event(
        self,
        event_type: str,
        *,
        status: str = "succeeded",
        duration_sec: float | None = None,
        details: Mapping[str, Any] | None = None,
        error: BaseException | None = None,
        traceback_text: str | None = None,
    ) -> dict[str, Any]:
        record: dict[str, Any] = {
            "schema_version": "feature_extraction_benchmark_timeline_event_v1",
            "run_id": self.run_id,
            "benchmark_id": self.benchmark_id,
            "case_name": self.case_name,
            "case_index": self.case_index,
            "case_total": self.case_total,
            "input_dcp": str(self.input_dcp),
            "output_dir": str(self.output_dir),
            "artifact_dir": str(self.artifact_dir),
            "work_dir": str(self.work_dir),
            "event_index": len(self.events) + 1,
            "event_type": event_type,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "elapsed_since_case_start_sec": round(
                time.perf_counter() - self.started,
                6,
            ),
            "duration_sec": None if duration_sec is None else round(duration_sec, 6),
            "status": status,
            "error": None if error is None else _exception_summary(error),
        }
        if details:
            record.update(_json_safe(details))
        if error is not None:
            record["error_class"] = error.__class__.__name__
        if traceback_text:
            record["traceback"] = traceback_text
        self.events.append(record)
        self.flush()
        return record

    def flush(self) -> None:
        write_json_atomic(self.timeline_json, self.events)
        self._write_markdown()

    def _write_markdown(self) -> None:
        self.timeline_md.parent.mkdir(parents=True, exist_ok=True)
        summary = self.duration_summary()
        with self.timeline_md.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(
                f"# Feature Extraction Timeline: `{self.benchmark_id}` / `{self.case_name}`\n\n"
            )
            handle.write(f"- Run ID: `{self.run_id}`\n")
            handle.write(f"- Input DCP: `{self.input_dcp}`\n")
            handle.write(f"- Timeline JSON: `{self.timeline_json}`\n\n")
            handle.write("## Summary\n\n")
            handle.write(f"- Events: `{summary['event_count']}`\n")
            handle.write(f"- Timed events: `{summary['timed_event_count']}`\n")
            top_events = summary.get("top_events_by_duration")
            if isinstance(top_events, list) and top_events:
                handle.write("\n")
                handle.write("| Duration(s) | Event | Status | Key Details |\n")
                handle.write("|---:|---|---|---|\n")
                for event in top_events[:10]:
                    handle.write(
                        "| "
                        f"{_format_optional_float(event.get('duration_sec'))} | "
                        f"`{_compact_markdown_text(event.get('event_type'))}` | "
                        f"{_compact_markdown_text(event.get('status'))} | "
                        f"{_compact_timeline_event_details(event)} |\n"
                    )
            handle.write("\n## Events\n\n")
            handle.write("| # | Time(s) | Duration(s) | Event | Status | Key Details |\n")
            handle.write("|---:|---:|---:|---|---|---|\n")
            for event in self.events:
                handle.write(
                    "| "
                    f"{event['event_index']} | "
                    f"{float(event['elapsed_since_case_start_sec']):.3f} | "
                    f"{_format_optional_float(event.get('duration_sec'))} | "
                    f"`{_compact_markdown_text(event.get('event_type'))}` | "
                    f"{_compact_markdown_text(event.get('status'))} | "
                    f"{_compact_timeline_event_details(event)} |\n"
                )

    def duration_summary(self) -> dict[str, Any]:
        timed_events = [
            event
            for event in self.events
            if isinstance(event.get("duration_sec"), (int, float))
            and event.get("duration_sec") is not None
        ]
        by_category: dict[str, float] = {}
        by_event_type: dict[str, float] = {}
        for event in timed_events:
            duration = float(event["duration_sec"])
            event_type = str(event.get("event_type", "unknown"))
            category = event_type.split(".", 1)[0]
            by_category[category] = by_category.get(category, 0.0) + duration
            by_event_type[event_type] = by_event_type.get(event_type, 0.0) + duration
        top_events = sorted(
            [
                event
                for event in timed_events
                if event.get("event_type") != "case.end"
            ],
            key=lambda item: float(item.get("duration_sec") or 0.0),
            reverse=True,
        )[:20]
        return {
            "event_count": len(self.events),
            "timed_event_count": len(timed_events),
            "duration_by_category_sec": {
                key: round(value, 6) for key, value in sorted(by_category.items())
            },
            "duration_by_event_type_sec": {
                key: round(value, 6) for key, value in sorted(by_event_type.items())
            },
            "top_events_by_duration": [
                {
                    "event_index": event.get("event_index"),
                    "event_type": event.get("event_type"),
                    "status": event.get("status"),
                    "duration_sec": event.get("duration_sec"),
                    "operation": event.get("operation"),
                    "tool": event.get("tool"),
                    "method": event.get("method"),
                }
                for event in top_events
            ],
        }


class _TimelineVivadoSession:
    def __init__(
        self,
        inner: VivadoSession,
        timeline: _FeatureExtractionTimelineLogger,
    ) -> None:
        self._inner = inner
        self._timeline = timeline

    def __getattr__(self, name: str) -> Any:
        attr = getattr(self._inner, name)
        if name.startswith("_") or not callable(attr):
            return attr

        def wrapped(*args: Any, **kwargs: Any) -> Any:
            return _timed_callable(
                self._timeline,
                f"vivado.{name}",
                lambda: attr(*args, **kwargs),
                details=_method_call_details("vivado", name, args, kwargs),
            )

        return wrapped

    def start(self) -> Any:
        details = {
            "tool": "vivado",
            "executable": getattr(self._inner, "executable", None),
        }
        self._timeline.event("tool.startup.start", status="started", details=details)
        started = time.perf_counter()
        try:
            result = self._inner.start()
        except Exception as exc:
            self._timeline.event(
                "tool.startup.end",
                status="failed",
                duration_sec=time.perf_counter() - started,
                details=details,
                error=exc,
                traceback_text=traceback.format_exc(),
            )
            raise
        self._timeline.event(
            "tool.startup.end",
            duration_sec=time.perf_counter() - started,
            details={
                **details,
                "thread_budget": _thread_budget_payload(
                    getattr(self._inner, "thread_budget", None)
                ),
            },
        )
        return result

    def close(self) -> Any:
        return _timed_callable(
            self._timeline,
            "tool.close",
            self._inner.close,
            details={"tool": "vivado"},
            emit_start=False,
        )

    def open_checkpoint(self, dcp_path: str | Path) -> Any:
        path = Path(dcp_path).resolve()
        return _timed_callable(
            self._timeline,
            "vivado.open_checkpoint",
            lambda: self._inner.open_checkpoint(path),
            details={"path": str(path)},
        )

    def run_tcl(
        self,
        script: str,
        *,
        timeout_sec: int | float | None = None,
        operation: str = "vivado_tcl",
    ) -> Any:
        details = {
            "tool": "vivado",
            "operation": operation,
            "timeout_sec": timeout_sec,
            "script_line_count": _line_count(script),
            "script_char_count": len(script),
            "script_sha256": hashlib.sha256(script.encode("utf-8")).hexdigest()[:16],
        }

        def call() -> Any:
            return self._inner.run_tcl(
                script,
                timeout_sec=timeout_sec,
                operation=operation,
            )

        return _timed_callable(
            self._timeline,
            "vivado.tcl",
            call,
            details=details,
            result_details=_tcl_result_details,
        )


class _TimelineRwWorker:
    def __init__(
        self,
        inner: RwWorkerClient,
        timeline: _FeatureExtractionTimelineLogger,
    ) -> None:
        self._inner = inner
        self._timeline = timeline

    def __getattr__(self, name: str) -> Any:
        attr = getattr(self._inner, name)
        if name.startswith("_") or not callable(attr):
            return attr

        def wrapped(*args: Any, **kwargs: Any) -> Any:
            return _timed_callable(
                self._timeline,
                f"rapidwright.{name}",
                lambda: attr(*args, **kwargs),
                details=_method_call_details("rapidwright", name, args, kwargs),
                result_details=_rw_response_details,
            )

        return wrapped

    def start(self) -> Any:
        details = {
            "tool": "rapidwright",
            "java_executable": getattr(self._inner, "java_executable", None),
            "main_class": getattr(self._inner, "main_class", None),
        }
        self._timeline.event("tool.startup.start", status="started", details=details)
        started = time.perf_counter()
        try:
            result = self._inner.start()
        except Exception as exc:
            self._timeline.event(
                "tool.startup.end",
                status="failed",
                duration_sec=time.perf_counter() - started,
                details=details,
                error=exc,
                traceback_text=traceback.format_exc(),
            )
            raise
        self._timeline.event(
            "tool.startup.end",
            duration_sec=time.perf_counter() - started,
            details=details,
        )
        return result

    def close(self) -> Any:
        return _timed_callable(
            self._timeline,
            "tool.close",
            self._inner.close,
            details={"tool": "rapidwright"},
            emit_start=False,
        )

    def reload_from(self, dcp_path: str | Path) -> Any:
        path = Path(dcp_path).resolve()
        return _timed_callable(
            self._timeline,
            "rapidwright.reload_from",
            lambda: self._inner.reload_from(path),
            details={"path": str(path)},
            result_details=_rw_response_details,
        )

    def enrich_candidate_path_groups(self, **kwargs: Any) -> Any:
        details = {
            "mapping_only": kwargs.get("mapping_only", True),
            "high_fanout_min": kwargs.get("high_fanout_min"),
            "candidate_group_count": _candidate_group_count(
                kwargs.get("candidate_path_group_snapshot")
            ),
            "vivado_congestion_summary_present": isinstance(
                kwargs.get("vivado_congestion_summary"),
                Mapping,
            ),
            "checkpoint_sha256_prefix": _checkpoint_sha256_prefix(
                kwargs.get("checkpoint")
            ),
        }
        return _timed_callable(
            self._timeline,
            "rapidwright.enrich_candidate_path_groups",
            lambda: self._inner.enrich_candidate_path_groups(**kwargs),
            details=details,
            result_details=_rw_enrichment_result_details,
        )

    def enrich_path_group_predicates(self, **kwargs: Any) -> Any:
        path_group_clustering = kwargs.get("path_group_clustering")
        group_count = None
        if hasattr(path_group_clustering, "groups"):
            group_count = len(getattr(path_group_clustering, "groups"))
        elif isinstance(path_group_clustering, Mapping):
            groups = path_group_clustering.get("groups")
            group_count = len(groups) if isinstance(groups, list) else None
        details = {
            "mapping_only": kwargs.get("mapping_only", True),
            "high_fanout_min": kwargs.get("high_fanout_min"),
            "predicate_group_count": group_count,
            "vivado_congestion_summary_present": isinstance(
                kwargs.get("vivado_congestion_summary"),
                Mapping,
            ),
            "checkpoint_sha256_prefix": _checkpoint_sha256_prefix(
                kwargs.get("checkpoint")
            ),
        }
        return _timed_callable(
            self._timeline,
            "rapidwright.enrich_path_group_predicates",
            lambda: self._inner.enrich_path_group_predicates(**kwargs),
            details=details,
            result_details=_rw_enrichment_result_details,
        )


def _timed_callable(
    timeline: _FeatureExtractionTimelineLogger,
    event_base: str,
    func: Any,
    *,
    details: Mapping[str, Any] | None = None,
    result_details: Any | None = None,
    emit_start: bool = True,
) -> Any:
    call_details = dict(details or {})
    if emit_start:
        timeline.event(
            f"{event_base}.start",
            status="started",
            details=call_details,
        )
    started = time.perf_counter()
    try:
        result = func()
    except Exception as exc:
        timeline.event(
            f"{event_base}.end" if emit_start else event_base,
            status="failed",
            duration_sec=time.perf_counter() - started,
            details=call_details,
            error=exc,
            traceback_text=traceback.format_exc(),
        )
        raise
    end_details = dict(call_details)
    if callable(result_details):
        end_details.update(result_details(result))
    timeline.event(
        f"{event_base}.end" if emit_start else event_base,
        duration_sec=time.perf_counter() - started,
        details=end_details,
    )
    return result


def _line_count(text: str) -> int:
    if not text:
        return 0
    return len(text.splitlines())


def _method_call_details(
    tool: str,
    method: str,
    args: tuple[Any, ...],
    kwargs: Mapping[str, Any],
) -> dict[str, Any]:
    return {
        "tool": tool,
        "method": method,
        "arg_count": len(args),
        "kwarg_keys": sorted(str(key) for key in kwargs),
    }


def _thread_budget_payload(thread_budget: Any) -> Any:
    if hasattr(thread_budget, "to_dict"):
        return thread_budget.to_dict()
    return thread_budget


def _tcl_result_details(result: Any) -> dict[str, Any]:
    stdout = getattr(result, "stdout", "")
    if not isinstance(stdout, str):
        stdout = str(stdout)
    return {
        "stdout_line_count": _line_count(stdout),
        "stdout_char_count": len(stdout),
    }


def _rw_response_details(response: Any) -> dict[str, Any]:
    result = getattr(response, "result", None)
    details: dict[str, Any] = {}
    if isinstance(result, Mapping):
        details["response_result_keys"] = sorted(str(key) for key in result)[:20]
        details["response_status"] = result.get("status")
    return details


def _rw_enrichment_result_details(response: Any) -> dict[str, Any]:
    details = _rw_response_details(response)
    result = getattr(response, "result", None)
    if isinstance(result, Mapping):
        groups = result.get("candidate_groups")
        details["response_candidate_group_count"] = (
            len(groups) if isinstance(groups, list) else 0
        )
        mapping_report = result.get("mapping_report")
        if isinstance(mapping_report, Mapping):
            details["mapping_report_status"] = mapping_report.get("status")
            mapping_groups = mapping_report.get("candidate_groups")
            details["mapping_report_candidate_group_count"] = (
                len(mapping_groups) if isinstance(mapping_groups, list) else 0
            )
        summary = result.get("summary")
        if isinstance(summary, Mapping):
            details["rapidwright_summary"] = {
                key: summary.get(key)
                for key in sorted(summary)
                if isinstance(summary.get(key), (str, int, float, bool, type(None)))
            }
    return details


def _path_group_branch_extraction_result_details(result: Any) -> dict[str, Any]:
    payload = result.to_dict() if hasattr(result, "to_dict") else result
    if not isinstance(payload, Mapping):
        return {}
    details = {
        "status": payload.get("status"),
        "requested_segment_count": payload.get("requested_segment_count"),
        "resolved_segment_count": payload.get("resolved_segment_count"),
        "unresolved_segment_count": payload.get("unresolved_segment_count"),
    }
    metrics = payload.get("cache_metrics")
    if isinstance(metrics, Mapping):
        details["cache_metrics"] = {
            key: metrics.get(key)
            for key in (
                "route_map_cache_hits",
                "route_map_cache_misses",
                "branch_cache_hits",
                "branch_cache_misses",
                "pips_inspected",
                "max_branch_length",
            )
        }
    return details


def _path_group_anchor_resolution_result_details(result: Any) -> dict[str, Any]:
    payload = result.to_dict() if hasattr(result, "to_dict") else result
    if not isinstance(payload, Mapping):
        return {}
    return {
        "status": payload.get("status"),
        "anchor_count": payload.get("anchor_count"),
        "usable_anchor_count": payload.get("usable_anchor_count"),
        "unusable_anchor_count": payload.get("unusable_anchor_count"),
        "candidate_emit_through_count": payload.get("candidate_emit_through_count"),
        "resolved_emit_through_count": payload.get("resolved_emit_through_count"),
        "unresolved_emit_through_count": payload.get("unresolved_emit_through_count"),
        "ambiguous_emit_through_count": payload.get("ambiguous_emit_through_count"),
    }


def _path_group_branch_clustering_result_details(result: Any) -> dict[str, Any]:
    payload = result.to_dict() if hasattr(result, "to_dict") else result
    if not isinstance(payload, Mapping):
        return {}
    diagnostics = payload.get("diagnostics", {})
    if not isinstance(diagnostics, Mapping):
        diagnostics = {}
    fallback = diagnostics.get("low_ambiguity_vivado_object_fallback", {})
    if not isinstance(fallback, Mapping):
        fallback = {}
    return {
        "status": payload.get("status"),
        "requested_groups": payload.get("requested_groups"),
        "generated_groups": payload.get("generated_groups"),
        "seed_pool_covered_by_generated_groups": payload.get(
            "seed_pool_covered_by_generated_groups"
        ),
        "clustered_group_count": diagnostics.get("clustered_group_count"),
        "exact_seed_boundary_fallback_count": diagnostics.get(
            "exact_seed_boundary_fallback_count"
        ),
        "object_fallback_attempt_count": fallback.get("attempt_count"),
        "object_fallback_clustered_group_count": fallback.get(
            "clustered_group_count"
        ),
    }


def _generated_path_group_tcl_result_details(result: Any) -> dict[str, Any]:
    payload = result.to_dict() if hasattr(result, "to_dict") else result
    if not isinstance(payload, Mapping):
        return {}
    return {
        "status": payload.get("status"),
        "group_count": payload.get("group_count"),
        "source_group_schema": payload.get("source_group_schema"),
    }


def _generated_path_group_resolution_result_details(result: Any) -> dict[str, Any]:
    payload = result.to_dict() if hasattr(result, "to_dict") else result
    if not isinstance(payload, Mapping):
        return {}
    groups = payload.get("groups", [])
    ok_count = 0
    failed_count = 0
    if isinstance(groups, list):
        ok_count = sum(1 for group in groups if group.get("status") == "ok")
        failed_count = sum(1 for group in groups if group.get("status") != "ok")
    return {
        "status": payload.get("status"),
        "group_count": payload.get("group_count"),
        "ok_group_count": ok_count,
        "failed_group_count": failed_count,
        "max_group_width": payload.get("max_group_width"),
    }


def _path_group_seed_clustering_checkpoint_result_details(
    result: Any,
) -> dict[str, Any]:
    payload = result.to_dict() if hasattr(result, "to_dict") else result
    if not isinstance(payload, Mapping):
        return {}
    branch_counts = payload.get("branch_status_counts", {})
    if not isinstance(branch_counts, Mapping):
        branch_counts = {}
    return {
        "status": payload.get("status"),
        "failing_seed_count": payload.get("failing_seed_count"),
        "generated_group_count": payload.get("generated_group_count"),
        "pg_auto_0_contains_absolute_worst": payload.get(
            "pg_auto_0_contains_absolute_worst"
        ),
        "branch_resolved_count": branch_counts.get(BRANCH_STATUS_RESOLVED),
        "branch_unresolved_count": branch_counts.get(BRANCH_STATUS_UNRESOLVED),
        "tcl_resolution_status": payload.get("tcl_resolution_status"),
    }


def _checkpoint_sha256_prefix(checkpoint: Any) -> str | None:
    payload: Mapping[str, Any] | None = None
    if hasattr(checkpoint, "to_dict"):
        raw = checkpoint.to_dict()
        if isinstance(raw, Mapping):
            payload = raw
    elif isinstance(checkpoint, Mapping):
        payload = checkpoint
    if payload is None:
        return None
    sha256 = payload.get("sha256")
    return sha256[:16] if isinstance(sha256, str) and sha256 else None


def _candidate_group_count(snapshot: Any) -> int:
    if not isinstance(snapshot, Mapping):
        return 0
    groups = snapshot.get("candidate_path_groups", [])
    return len(groups) if isinstance(groups, list) else 0


def _json_safe(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else str(value)
    if isinstance(value, Path):
        return str(value)
    if hasattr(value, "to_dict"):
        return _json_safe(value.to_dict())
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(item) for item in value]
    return str(value)


def _compact_timeline_event_details(event: Mapping[str, Any]) -> str:
    preferred: list[str] = []
    for key in (
        "tool",
        "operation",
        "method",
        "path",
        "official_output",
        "artifact_name",
        "artifact_count",
        "target_clock",
        "max_paths",
        "nworst",
        "top_k_candidate_groups",
        "candidate_group_count",
        "checkpoint_id",
        "checkpoint_sha256_prefix",
        "response_status",
        "mapping_report_status",
        "status_detail",
        "save_output_dcp",
        "removed_path_count",
        "retained_path_count",
        "error",
    ):
        value = event.get(key)
        if value is None:
            continue
        if isinstance(value, Mapping):
            value = json.dumps(value, sort_keys=True)
        elif isinstance(value, (list, tuple)):
            value = json.dumps(list(value), sort_keys=True)
        preferred.append(f"{key}={value}")
    return _compact_markdown_text("; ".join(preferred), limit=220)


def _compact_markdown_text(value: Any, *, limit: int = 180) -> str:
    if value is None:
        return ""
    text = str(value).replace("\n", " ")
    text = text.replace("|", "\\|")
    return text if len(text) <= limit else text[: max(0, limit - 3)] + "..."


def _format_optional_float(value: Any) -> str:
    if value is None:
        return ""
    return f"{float(value):.3f}"


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    try:
        return run_benchmark(args)
    except FeatureExtractionLimitError as exc:
        print(f"Feature extraction limit error: {exc}", file=sys.stderr)
        return 2


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Run a real Vivado/RapidWright smoke benchmark for the feature "
            "extraction reimplementation artifact contracts."
        )
    )
    parser.add_argument("--dcp", type=Path, default=None, help="Explicit routed DCP to benchmark.")
    parser.add_argument(
        "--benchmarks-root",
        type=Path,
        default=REPO_ROOT.parent / "fpl26-benchmarks",
        help="Root to search recursively for .dcp files when --dcp is not supplied.",
    )
    parser.add_argument("--filter", default=None, help="Substring filter applied to DCP paths.")
    parser.add_argument("--max-dcps", type=int, default=None, help="Process at most N DCPs.")
    parser.add_argument("--config", type=Path, default=None, help="Optional config YAML path.")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help=(
            "Directory for this run's feature extraction artifacts. When omitted, "
            "a timestamped directory is created under tools/feature_extraction/outputs."
        ),
    )
    parser.add_argument(
        "--work-dir",
        type=Path,
        default=None,
        help=(
            "Directory for temporary benchmark work. When omitted, a timestamped "
            "directory is created under tools/feature_extraction/_work."
        ),
    )
    parser.add_argument(
        "--compile-worker",
        choices=("auto", "always", "never"),
        default="auto",
        help="Compile the Java RapidWright worker before launching it.",
    )
    parser.add_argument(
        "--vivado-command-timeout-sec",
        type=int,
        default=None,
        help="Override Vivado command timeout for this smoke run.",
    )
    parser.add_argument(
        "--max-paths",
        type=int,
        default=None,
        help=(
            "Maximum setup timing paths to export with Vivado get_timing_paths. "
            "Defaults to feature_extraction.critical_path_count from config."
        ),
    )
    parser.add_argument(
        "--nworst",
        type=int,
        default=None,
        help=(
            "Number of worst paths per endpoint requested from Vivado "
            "get_timing_paths. Defaults to feature_extraction.nworst from config."
        ),
    )
    parser.add_argument(
        "--timing-path-max-ordered-pins",
        type=int,
        default=None,
        help="Maximum ordered pin names to emit for each exported Vivado timing path.",
    )
    parser.add_argument(
        "--timing-path-max-ordered-cells",
        type=int,
        default=None,
        help="Maximum ordered cell names to emit for each exported Vivado timing path.",
    )
    parser.add_argument(
        "--timing-path-max-branch-records",
        type=int,
        default=None,
        help="Maximum branch/net records to emit for each exported Vivado timing path.",
    )
    parser.add_argument(
        "--timing-path-branch-pair-scan-limit",
        type=int,
        default=None,
        help="Per-path inter-cell branch pairs to inspect before stopping branch extraction.",
    )
    parser.add_argument(
        "--timing-path-segment-fallback-limit",
        type=int,
        default=None,
        help="Per-path get_nets -segments fallback attempts; zero disables fallback.",
    )
    parser.add_argument(
        "--rw-mapping-max-representative-paths-per-group",
        type=int,
        default=None,
        help="Maximum matching Vivado path records sent to RapidWright per candidate group.",
    )
    parser.add_argument(
        "--rw-mapping-max-ordered-pins-per-group",
        type=int,
        default=None,
        help="Maximum ordered pin names sent to RapidWright per candidate group.",
    )
    parser.add_argument(
        "--rw-mapping-max-ordered-cells-per-group",
        type=int,
        default=None,
        help="Maximum ordered cell names sent to RapidWright per candidate group.",
    )
    parser.add_argument(
        "--rw-mapping-max-ordered-nets-per-group",
        type=int,
        default=None,
        help="Maximum ordered net names sent to RapidWright per candidate group.",
    )
    parser.add_argument(
        "--rw-mapping-max-route-branch-observations-per-group",
        type=int,
        default=None,
        help="Maximum route branch observations sent to RapidWright per candidate group.",
    )
    parser.add_argument(
        "--rw-route-branch-candidate-evaluation-limit",
        type=int,
        default=None,
        help=(
            "Maximum unique route branch candidates per group that may enter "
            "expensive RapidWright route traversal."
        ),
    )
    parser.add_argument(
        "--rw-max-emitted-route-branches-per-group",
        type=int,
        default=None,
        help="Maximum computed route branch evidence objects emitted per group.",
    )
    parser.add_argument(
        "--rw-route-branch-diagnostic-emit-limit",
        type=int,
        default=None,
        help="Maximum route-branch diagnostic entries emitted per group.",
    )
    parser.add_argument(
        "--rw-max-net-pips-for-branch-geometry",
        type=int,
        default=None,
        help=(
            "Maximum routed PIPs in a net before RapidWright route branch "
            "geometry uses bounded direct-distance fallback."
        ),
    )
    parser.add_argument(
        "--rw-max-branch-walk-pips",
        type=int,
        default=None,
        help=(
            "Maximum PIPs to walk for one RapidWright route branch before "
            "bounded direct-distance fallback."
        ),
    )
    parser.add_argument(
        "--rw-hot-net-evaluation-limit",
        type=int,
        default=None,
        help=(
            "Maximum high-fanout net candidates per group that may receive "
            "RapidWright sink geometry evaluation."
        ),
    )
    parser.add_argument(
        "--rw-max-emitted-hot-nets-per-group",
        type=int,
        default=None,
        help="Maximum computed hot-net fanout evidence objects emitted per group.",
    )
    parser.add_argument(
        "--rw-max-hot-net-sink-pins",
        type=int,
        default=None,
        help=(
            "Maximum sink pins inspected for load geometry on each evaluated "
            "RapidWright hot net."
        ),
    )
    parser.add_argument(
        "--rw-fanout-diagnostic-emit-limit",
        type=int,
        default=None,
        help="Maximum fanout diagnostic entries emitted per group.",
    )
    parser.add_argument(
        "--global-fanout-top-net-limit",
        type=int,
        default=None,
        help="Maximum hot-net summaries emitted in global fanout context.",
    )
    parser.add_argument(
        "--rw-route-pressure-window-width-tiles",
        type=int,
        default=None,
        help="RapidWright route-pressure window width in tiles.",
    )
    parser.add_argument(
        "--rw-route-pressure-window-height-tiles",
        type=int,
        default=None,
        help="RapidWright route-pressure window height in tiles.",
    )
    parser.add_argument(
        "--rw-max-route-pressure-regions",
        type=int,
        default=None,
        help="Maximum global RapidWright route-pressure regions emitted.",
    )
    parser.add_argument(
        "--rw-max-overlap-regions-per-group",
        type=int,
        default=None,
        help="Maximum Vivado/route-pressure overlap regions emitted per group.",
    )
    parser.add_argument(
        "--rw-clb-headroom-expansion-tiles",
        type=int,
        default=None,
        help="Tile expansion radius used for CLB headroom around group cells.",
    )
    parser.add_argument(
        "--vivado-congestion-max-areas",
        type=int,
        default=None,
        help="Maximum Vivado congestion areas retained from report_design_analysis.",
    )
    parser.add_argument(
        "--cross-group-max-shared-nets",
        type=int,
        default=None,
        help="Maximum shared net names emitted for each cross-group relationship.",
    )
    parser.add_argument(
        "--cross-group-max-diagnostic-net-samples",
        type=int,
        default=None,
        help="Maximum net names sampled in cross-group diagnostics.",
    )
    parser.add_argument(
        "--optimization-blocker-pblock-sample-limit",
        type=int,
        default=None,
        help="Maximum pblock names sampled in optimization blocker evidence.",
    )
    parser.add_argument(
        "--derived-evidence-flag-trigger-sample-limit",
        type=int,
        default=None,
        help="Maximum trigger samples retained in derived evidence flag diagnostics.",
    )
    parser.add_argument(
        "--high-fanout-min",
        type=int,
        default=None,
        help=(
            "Optional benchmark-only override for feature_extraction.high_fanout_min; "
            "useful for tiny fanout-limit smoke runs."
        ),
    )
    parser.add_argument(
        "--top-k-candidate-groups",
        type=int,
        default=None,
        help=(
            "Number of timing-only candidate path groups to emit in the "
            "snapshot. Defaults to feature_extraction.top_k_candidate_groups "
            "from config."
        ),
    )
    parser.add_argument(
        "--selector-validation-max-paths",
        type=int,
        default=None,
        help="Maximum setup/hold timing paths to query for each emitted selector.",
    )
    parser.add_argument(
        "--selector-validation-nworst",
        type=int,
        default=None,
        help="Number of worst paths per endpoint for selector validation queries.",
    )
    parser.add_argument(
        "--path-group-validation-max-paths",
        type=int,
        default=None,
        help="Maximum report_timing paths to request for each generated Vivado path group.",
    )
    parser.add_argument(
        "--path-group-validation-nworst",
        type=int,
        default=None,
        help="Number of worst paths per endpoint for generated Vivado path-group validation.",
    )
    parser.add_argument(
        "--exercise-path-group-seed-pool-export",
        action="store_true",
        help=(
            "Export the fixed failing timing-path seed pool used by the new "
            "path-group creation flow and write path_group_seed_pool_export.json."
        ),
    )
    parser.add_argument(
        "--exercise-path-group-branch-extraction",
        action="store_true",
        help=(
            "After seed-pool export, ask RapidWright to recover routed "
            "branches for the seed timing segments and write "
            "path_group_branch_extraction.json."
        ),
    )
    parser.add_argument(
        "--exercise-path-group-anchor-resolution",
        action="store_true",
        help=(
            "After seed-pool export and RapidWright branch extraction, build "
            "branch anchors, cheap-resolve legal Vivado emit-through objects, "
            "and write path_group_anchor_resolution.json."
        ),
    )
    parser.add_argument(
        "--exercise-path-group-branch-clustering",
        action="store_true",
        help=(
            "After anchor resolution, build deterministic pure path-group "
            "predicates and write path_group_branch_clusters.json."
        ),
    )
    parser.add_argument(
        "--exercise-path-group-object-fallback",
        action="store_true",
        help=(
            "After branch-clustering inputs are available, enable the "
            "low-ambiguity Vivado object fallback and write "
            "path_group_object_fallback_clusters.json."
        ),
    )
    parser.add_argument(
        "--exercise-path-group-tcl-resolution",
        action="store_true",
        help=(
            "Render generated Tcl for the new path-group predicates, cheap-resolve "
            "the referenced Vivado objects, and write path_group_generated_tcl.json "
            "plus path_group_tcl_resolution.json."
        ),
    )
    parser.add_argument(
        "--exercise-path-group-seed-clustering-checkpoint",
        action="store_true",
        help=(
            "Run the full new failing-seed path-group creation pipeline once, "
            "validate aggregate invariants, and write "
            "path_group_seed_clustering_checkpoint.json."
        ),
    )
    parser.add_argument(
        "--exercise-path-group-predicate-enrichment",
        action="store_true",
        help=(
            "Run the new path-group predicate RapidWright mapping/enrichment "
            "smoke and write predicate mapping, enrichment, and cross-group "
            "context artifacts."
        ),
    )
    parser.add_argument(
        "--path-group-seed-pool-size",
        type=int,
        default=PATH_GROUP_SEED_POOL_SIZE_DEFAULT,
        help="Maximum failing setup seed paths to request for path-group creation.",
    )
    parser.add_argument(
        "--path-group-seed-pool-nworst",
        type=int,
        default=PATH_GROUP_SEED_POOL_NWORST_DEFAULT,
        help="Number of worst setup seed paths per endpoint to request.",
    )
    parser.add_argument(
        "--save-output-dcp",
        action="store_true",
        help="Retain the case-local official_output.dcp for debugging.",
    )
    parser.add_argument(
        "--exercise-runtime-measurement",
        action="store_true",
        help=(
            "After writing feature-extraction artifacts, run a narrow runtime "
            "measurement smoke using the same live sessions."
        ),
    )
    parser.add_argument(
        "--exercise-physopt-integration",
        action="store_true",
        help=(
            "After feature extraction, run one selected candidate-group "
            "physopt action and remeasure previous-attempt evidence."
        ),
    )
    parser.add_argument(
        "--exercise-route-pressure-cache",
        action="store_true",
        help=(
            "After feature extraction, call the production RapidWright enrichment "
            "path twice on the unchanged checkpoint/snapshot and require route-pressure "
            "cache hits."
        ),
    )
    parser.add_argument(
        "--physopt-action",
        choices=("physopt.runtime", "physopt.explore"),
        default="physopt.runtime",
        help="Physopt action ID to exercise when --exercise-physopt-integration is set.",
    )
    parser.add_argument(
        "--summary",
        type=Path,
        default=None,
        help="Optional aggregate JSON summary path.",
    )
    return parser


def _benchmark_limit_metadata(args: argparse.Namespace) -> dict[str, Any]:
    values = {
        "max_paths": validate_feature_extraction_limit(
            args.max_paths,
            "--max-paths",
            policy_name="max_paths",
        ),
        "nworst": validate_feature_extraction_limit(
            args.nworst,
            "--nworst",
            policy_name="nworst",
        ),
        "timing_path_max_ordered_pins": validate_feature_extraction_limit(
            args.timing_path_max_ordered_pins,
            "--timing-path-max-ordered-pins",
            policy_name="timing_path_max_ordered_pins",
        ),
        "timing_path_max_ordered_cells": validate_feature_extraction_limit(
            args.timing_path_max_ordered_cells,
            "--timing-path-max-ordered-cells",
            policy_name="timing_path_max_ordered_cells",
        ),
        "timing_path_max_branch_records": validate_feature_extraction_limit(
            args.timing_path_max_branch_records,
            "--timing-path-max-branch-records",
            policy_name="timing_path_max_branch_records",
        ),
        "timing_path_branch_pair_scan_limit": validate_feature_extraction_limit(
            args.timing_path_branch_pair_scan_limit,
            "--timing-path-branch-pair-scan-limit",
            policy_name="timing_path_branch_pair_scan_limit",
        ),
        "timing_path_segment_fallback_limit": validate_feature_extraction_limit(
            args.timing_path_segment_fallback_limit,
            "--timing-path-segment-fallback-limit",
            policy_name="timing_path_segment_fallback_limit",
        ),
        "rw_mapping_max_representative_paths_per_group": (
            validate_feature_extraction_limit(
                args.rw_mapping_max_representative_paths_per_group,
                "--rw-mapping-max-representative-paths-per-group",
                policy_name="rw_mapping_max_representative_paths_per_group",
            )
        ),
        "rw_mapping_max_ordered_pins_per_group": validate_feature_extraction_limit(
            args.rw_mapping_max_ordered_pins_per_group,
            "--rw-mapping-max-ordered-pins-per-group",
            policy_name="rw_mapping_max_ordered_pins_per_group",
        ),
        "rw_mapping_max_ordered_cells_per_group": validate_feature_extraction_limit(
            args.rw_mapping_max_ordered_cells_per_group,
            "--rw-mapping-max-ordered-cells-per-group",
            policy_name="rw_mapping_max_ordered_cells_per_group",
        ),
        "rw_mapping_max_ordered_nets_per_group": validate_feature_extraction_limit(
            args.rw_mapping_max_ordered_nets_per_group,
            "--rw-mapping-max-ordered-nets-per-group",
            policy_name="rw_mapping_max_ordered_nets_per_group",
        ),
        "rw_mapping_max_route_branch_observations_per_group": (
            validate_feature_extraction_limit(
                args.rw_mapping_max_route_branch_observations_per_group,
                "--rw-mapping-max-route-branch-observations-per-group",
                policy_name="rw_mapping_max_route_branch_observations_per_group",
            )
        ),
        "rw_route_branch_candidate_evaluation_limit": (
            validate_feature_extraction_limit(
                args.rw_route_branch_candidate_evaluation_limit,
                "--rw-route-branch-candidate-evaluation-limit",
                policy_name="rw_route_branch_candidate_evaluation_limit",
            )
        ),
        "rw_max_emitted_route_branches_per_group": (
            validate_feature_extraction_limit(
                args.rw_max_emitted_route_branches_per_group,
                "--rw-max-emitted-route-branches-per-group",
                policy_name="rw_max_emitted_route_branches_per_group",
            )
        ),
        "rw_route_branch_diagnostic_emit_limit": (
            validate_feature_extraction_limit(
                args.rw_route_branch_diagnostic_emit_limit,
                "--rw-route-branch-diagnostic-emit-limit",
                policy_name="rw_route_branch_diagnostic_emit_limit",
            )
        ),
        "rw_max_net_pips_for_branch_geometry": validate_feature_extraction_limit(
            args.rw_max_net_pips_for_branch_geometry,
            "--rw-max-net-pips-for-branch-geometry",
            policy_name="rw_max_net_pips_for_branch_geometry",
        ),
        "rw_max_branch_walk_pips": validate_feature_extraction_limit(
            args.rw_max_branch_walk_pips,
            "--rw-max-branch-walk-pips",
            policy_name="rw_max_branch_walk_pips",
        ),
        "rw_hot_net_evaluation_limit": validate_feature_extraction_limit(
            args.rw_hot_net_evaluation_limit,
            "--rw-hot-net-evaluation-limit",
            policy_name="rw_hot_net_evaluation_limit",
        ),
        "rw_max_emitted_hot_nets_per_group": validate_feature_extraction_limit(
            args.rw_max_emitted_hot_nets_per_group,
            "--rw-max-emitted-hot-nets-per-group",
            policy_name="rw_max_emitted_hot_nets_per_group",
        ),
        "rw_max_hot_net_sink_pins": validate_feature_extraction_limit(
            args.rw_max_hot_net_sink_pins,
            "--rw-max-hot-net-sink-pins",
            policy_name="rw_max_hot_net_sink_pins",
        ),
        "rw_fanout_diagnostic_emit_limit": validate_feature_extraction_limit(
            args.rw_fanout_diagnostic_emit_limit,
            "--rw-fanout-diagnostic-emit-limit",
            policy_name="rw_fanout_diagnostic_emit_limit",
        ),
        "global_fanout_top_net_limit": validate_feature_extraction_limit(
            args.global_fanout_top_net_limit,
            "--global-fanout-top-net-limit",
            policy_name="global_fanout_top_net_limit",
        ),
        "rw_route_pressure_window_width_tiles": validate_feature_extraction_limit(
            args.rw_route_pressure_window_width_tiles,
            "--rw-route-pressure-window-width-tiles",
            policy_name="rw_route_pressure_window_width_tiles",
        ),
        "rw_route_pressure_window_height_tiles": validate_feature_extraction_limit(
            args.rw_route_pressure_window_height_tiles,
            "--rw-route-pressure-window-height-tiles",
            policy_name="rw_route_pressure_window_height_tiles",
        ),
        "rw_max_route_pressure_regions": validate_feature_extraction_limit(
            args.rw_max_route_pressure_regions,
            "--rw-max-route-pressure-regions",
            policy_name="rw_max_route_pressure_regions",
        ),
        "rw_max_overlap_regions_per_group": validate_feature_extraction_limit(
            args.rw_max_overlap_regions_per_group,
            "--rw-max-overlap-regions-per-group",
            policy_name="rw_max_overlap_regions_per_group",
        ),
        "rw_clb_headroom_expansion_tiles": validate_feature_extraction_limit(
            args.rw_clb_headroom_expansion_tiles,
            "--rw-clb-headroom-expansion-tiles",
            policy_name="rw_clb_headroom_expansion_tiles",
        ),
        "vivado_congestion_max_areas": validate_feature_extraction_limit(
            args.vivado_congestion_max_areas,
            "--vivado-congestion-max-areas",
            policy_name="vivado_congestion_max_areas",
        ),
        "cross_group_max_shared_nets": validate_feature_extraction_limit(
            args.cross_group_max_shared_nets,
            "--cross-group-max-shared-nets",
            policy_name="cross_group_max_shared_nets",
        ),
        "cross_group_max_diagnostic_net_samples": validate_feature_extraction_limit(
            args.cross_group_max_diagnostic_net_samples,
            "--cross-group-max-diagnostic-net-samples",
            policy_name="cross_group_max_diagnostic_net_samples",
        ),
        "optimization_blocker_pblock_sample_limit": validate_feature_extraction_limit(
            args.optimization_blocker_pblock_sample_limit,
            "--optimization-blocker-pblock-sample-limit",
            policy_name="optimization_blocker_pblock_sample_limit",
        ),
        "derived_evidence_flag_trigger_sample_limit": validate_feature_extraction_limit(
            args.derived_evidence_flag_trigger_sample_limit,
            "--derived-evidence-flag-trigger-sample-limit",
            policy_name="derived_evidence_flag_trigger_sample_limit",
        ),
        "top_k_candidate_groups": validate_feature_extraction_limit(
            args.top_k_candidate_groups,
            "--top-k-candidate-groups",
            policy_name="top_k_candidate_groups",
        ),
        "selector_validation_max_paths": validate_feature_extraction_limit(
            args.selector_validation_max_paths,
            "--selector-validation-max-paths",
            policy_name="selector_validation_max_paths",
        ),
        "selector_validation_nworst": validate_feature_extraction_limit(
            args.selector_validation_nworst,
            "--selector-validation-nworst",
            policy_name="selector_validation_nworst",
        ),
        "path_group_validation_max_paths": validate_feature_extraction_limit(
            args.path_group_validation_max_paths,
            "--path-group-validation-max-paths",
            policy_name="path_group_validation_max_paths",
        ),
        "path_group_validation_nworst": validate_feature_extraction_limit(
            args.path_group_validation_nworst,
            "--path-group-validation-nworst",
            policy_name="path_group_validation_nworst",
        ),
        "path_group_seed_pool_size": validate_feature_extraction_limit(
            args.path_group_seed_pool_size,
            "--path-group-seed-pool-size",
            policy_name="path_group_seed_pool_size",
        ),
        "path_group_seed_pool_nworst": validate_feature_extraction_limit(
            args.path_group_seed_pool_nworst,
            "--path-group-seed-pool-nworst",
            policy_name="path_group_seed_pool_nworst",
        ),
        "runtime_critical_path_count": validate_feature_extraction_limit(
            args.max_paths,
            "--max-paths runtime critical path count",
            policy_name="critical_path_count",
        ),
    }
    return feature_extraction_limits_metadata(
        values,
        source="tools.feature_extraction.feature_extraction_benchmark",
    )


def run_benchmark(args: argparse.Namespace) -> int:
    _verify_prompt0_contracts()
    summary_config = _load_case_config(
        config_path=args.config,
        benchmark_id="feature_extraction_benchmark",
        vivado_command_timeout_sec=args.vivado_command_timeout_sec,
    )
    args = _resolve_feature_extraction_args_from_config(args, summary_config)
    if args.max_dcps is not None and args.max_dcps <= 0:
        raise ValueError("--max-dcps must be positive when provided")
    if args.high_fanout_min is not None and args.high_fanout_min < 0:
        raise ValueError("--high-fanout-min must be non-negative when provided")
    extraction_limit_metadata = _benchmark_limit_metadata(args)
    predicate_enrichment_enabled = bool(
        args.exercise_path_group_predicate_enrichment
    )
    seed_clustering_checkpoint_enabled = bool(
        args.exercise_path_group_seed_clustering_checkpoint
        or predicate_enrichment_enabled
    )
    tcl_resolution_enabled = bool(
        args.exercise_path_group_tcl_resolution
        or seed_clustering_checkpoint_enabled
    )
    object_fallback_enabled = bool(
        args.exercise_path_group_object_fallback or tcl_resolution_enabled
    )
    branch_clustering_enabled = bool(
        args.exercise_path_group_branch_clustering or object_fallback_enabled
    )
    anchor_resolution_enabled = bool(
        args.exercise_path_group_anchor_resolution
        or branch_clustering_enabled
    )
    branch_extraction_enabled = bool(
        args.exercise_path_group_branch_extraction
        or anchor_resolution_enabled
    )
    seed_pool_export_enabled = bool(
        args.exercise_path_group_seed_pool_export
        or branch_extraction_enabled
    )
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output_dir = (
        args.output_dir.expanduser().resolve()
        if args.output_dir is not None
        else (DEFAULT_OUTPUT_ROOT / run_id).resolve()
    )
    work_dir = (
        args.work_dir.expanduser().resolve()
        if args.work_dir is not None
        else (DEFAULT_WORK_ROOT / run_id).resolve()
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)
    summary_path = (
        args.summary.expanduser().resolve()
        if args.summary is not None
        else output_dir / SUMMARY_FILENAME
    )

    selected_dcps, skipped_dcps = _select_dcp_paths(args)
    records: list[dict[str, Any]] = []
    summary: dict[str, Any] = {
        "schema_version": "feature_extraction_benchmark_summary_v1",
        "status": "running",
        "run_id": run_id,
        "repo_root": str(REPO_ROOT),
        "output_dir": str(output_dir),
        "work_dir": str(work_dir),
        "benchmarks_root": str(args.benchmarks_root.expanduser().resolve()),
        "selected_dcp_count": len(selected_dcps),
        "skipped_generated_dcp_count": len(skipped_dcps),
        "skipped_generated_dcps": [str(path) for path in skipped_dcps],
        "compile_worker": args.compile_worker,
        "feature_extraction_config_source": (
            str(args.config) if args.config is not None else "configs/default.yaml"
        ),
        "feature_extraction_cli_overrides": list(
            getattr(args, "feature_extraction_cli_overrides", ())
        ),
        "save_output_dcp": bool(args.save_output_dcp),
        "exercise_runtime_measurement": bool(args.exercise_runtime_measurement),
        "exercise_physopt_integration": bool(args.exercise_physopt_integration),
        "exercise_route_pressure_cache": bool(args.exercise_route_pressure_cache),
        "exercise_path_group_seed_pool_export": seed_pool_export_enabled,
        "exercise_path_group_branch_extraction": branch_extraction_enabled,
        "exercise_path_group_anchor_resolution": anchor_resolution_enabled,
        "exercise_path_group_branch_clustering": branch_clustering_enabled,
        "exercise_path_group_object_fallback": object_fallback_enabled,
        "exercise_path_group_tcl_resolution": tcl_resolution_enabled,
        "exercise_path_group_seed_clustering_checkpoint": (
            seed_clustering_checkpoint_enabled
        ),
        "exercise_path_group_predicate_enrichment": predicate_enrichment_enabled,
        "physopt_action": args.physopt_action,
        "feature_extraction_limits": extraction_limit_metadata,
        "timing_export": {
            "max_paths": args.max_paths,
            "nworst": args.nworst,
            "timing_path_max_ordered_pins": args.timing_path_max_ordered_pins,
            "timing_path_max_ordered_cells": args.timing_path_max_ordered_cells,
            "timing_path_max_branch_records": args.timing_path_max_branch_records,
            "timing_path_branch_pair_scan_limit": args.timing_path_branch_pair_scan_limit,
            "timing_path_segment_fallback_limit": args.timing_path_segment_fallback_limit,
        },
        "candidate_groups": {
            "top_k": args.top_k_candidate_groups,
        },
        "selector_validation": {
            "max_paths": args.selector_validation_max_paths,
            "nworst": args.selector_validation_nworst,
        },
        "path_group_validation": {
            "max_paths": args.path_group_validation_max_paths,
            "nworst": args.path_group_validation_nworst,
        },
        "path_group_seed_pool_export": {
            "enabled": seed_pool_export_enabled,
            "artifact": PATH_GROUP_SEED_POOL_ARTIFACT,
            "seed_pool_size": args.path_group_seed_pool_size,
            "seed_pool_nworst": args.path_group_seed_pool_nworst,
        },
        "path_group_branch_extraction": {
            "enabled": branch_extraction_enabled,
            "artifact": PATH_GROUP_BRANCH_EXTRACTION_ARTIFACT,
            "schema_or_contract_version": PATH_GROUP_BRANCH_EXTRACTION_SCHEMA,
        },
        "path_group_anchor_resolution": {
            "enabled": anchor_resolution_enabled,
            "artifact": PATH_GROUP_ANCHOR_RESOLUTION_ARTIFACT,
            "schema_or_contract_version": PATH_GROUP_ANCHOR_RESOLUTION_SCHEMA,
        },
        "path_group_branch_clustering": {
            "enabled": branch_clustering_enabled,
            "artifact": PATH_GROUP_BRANCH_CLUSTERS_ARTIFACT,
            "schema_or_contract_version": PATH_GROUP_BRANCH_CLUSTERING_SCHEMA,
        },
        "path_group_object_fallback": {
            "enabled": object_fallback_enabled,
            "artifact": PATH_GROUP_OBJECT_FALLBACK_CLUSTERS_ARTIFACT,
            "schema_or_contract_version": (
                PATH_GROUP_OBJECT_FALLBACK_CLUSTERING_SCHEMA
            ),
        },
        "path_group_tcl_resolution": {
            "enabled": tcl_resolution_enabled,
            "generated_tcl_artifact": GENERATED_PATH_GROUP_TCL_ARTIFACT,
            "generated_tcl_schema": GENERATED_PATH_GROUP_TCL_SCHEMA,
            "resolution_artifact": GENERATED_PATH_GROUP_RESOLUTION_ARTIFACT,
            "resolution_schema": GENERATED_PATH_GROUP_RESOLUTION_SCHEMA,
        },
        "path_group_seed_clustering_checkpoint": {
            "enabled": seed_clustering_checkpoint_enabled,
            "artifact": PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_ARTIFACT,
            "schema_or_contract_version": (
                PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_SCHEMA
            ),
        },
        "path_group_predicate_enrichment": {
            "enabled": predicate_enrichment_enabled,
            "mapping_payload_artifact": PATH_GROUP_PREDICATE_MAPPING_PAYLOAD_ARTIFACT,
            "mapping_report_artifact": PATH_GROUP_PREDICATE_MAPPING_REPORT_ARTIFACT,
            "enrichment_artifact": PATH_GROUP_PREDICATE_ENRICHMENT_ARTIFACT,
            "cross_group_context_artifact": (
                PATH_GROUP_PREDICATE_CROSS_GROUP_CONTEXT_ARTIFACT
            ),
            "cross_group_context_diagnostics_artifact": (
                PATH_GROUP_PREDICATE_CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT
            ),
        },
        "derived_evidence_flags": {
            "diagnostics_artifact": contracts.DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT,
            "threshold_sources": {
                "high_fanout_min": (
                    "--high-fanout-min"
                    if args.high_fanout_min is not None
                    else "feature_extraction.high_fanout_min"
                ),
                "detour_ratio_min": "policy.detour_ratio_min",
                "net_delay_percent_min": (
                    "policy.routing_dominated_net_delay_fraction_min * 100"
                ),
                "hold_slack_min_ns": "policy.strong_hold_margin_ns_min",
            },
        },
        "rapidwright_mapping": {
            "mapping_only": False,
            "high_fanout_min_source": (
                "--high-fanout-min"
                if args.high_fanout_min is not None
                else "feature_extraction.high_fanout_min"
            ),
            "payload_caps": {
                "max_representative_paths_per_group": (
                    args.rw_mapping_max_representative_paths_per_group
                ),
                "max_ordered_pins_per_group": (
                    args.rw_mapping_max_ordered_pins_per_group
                ),
                "max_ordered_cells_per_group": (
                    args.rw_mapping_max_ordered_cells_per_group
                ),
                "max_ordered_nets_per_group": (
                    args.rw_mapping_max_ordered_nets_per_group
                ),
                "max_route_branch_observations_per_group": (
                    args.rw_mapping_max_route_branch_observations_per_group
                ),
            },
        },
        "rapidwright_route_branch_evaluation": {
            "candidate_evaluation_limit": (
                args.rw_route_branch_candidate_evaluation_limit
            ),
            "max_emitted_route_branches_per_group": (
                args.rw_max_emitted_route_branches_per_group
            ),
            "diagnostic_emit_limit": args.rw_route_branch_diagnostic_emit_limit,
        },
        "rapidwright_route_geometry": {
            "max_net_pips_for_branch_geometry": (
                args.rw_max_net_pips_for_branch_geometry
            ),
            "max_branch_walk_pips": args.rw_max_branch_walk_pips,
        },
        "rapidwright_fanout": {
            "hot_net_evaluation_limit": args.rw_hot_net_evaluation_limit,
            "max_emitted_hot_nets_per_group": (
                args.rw_max_emitted_hot_nets_per_group
            ),
            "max_hot_net_sink_pins": args.rw_max_hot_net_sink_pins,
            "diagnostic_emit_limit": args.rw_fanout_diagnostic_emit_limit,
            "global_context_top_net_limit": args.global_fanout_top_net_limit,
            "high_fanout_min_override": args.high_fanout_min,
        },
        "rapidwright_route_pressure": {
            "cache_enabled": True,
            "cache_scope": "warm RapidWright worker",
            "exercise_route_pressure_cache": bool(args.exercise_route_pressure_cache),
            "window_size_tiles": [
                args.rw_route_pressure_window_width_tiles,
                args.rw_route_pressure_window_height_tiles,
            ],
            "max_route_pressure_regions": args.rw_max_route_pressure_regions,
            "max_overlap_regions_per_group": args.rw_max_overlap_regions_per_group,
        },
        "rapidwright_geometry": {
            "clb_headroom_expansion_tiles": args.rw_clb_headroom_expansion_tiles,
        },
        "vivado_congestion": {
            "max_areas": args.vivado_congestion_max_areas,
        },
        "cross_group": {
            "max_shared_nets": args.cross_group_max_shared_nets,
            "max_diagnostic_net_samples": args.cross_group_max_diagnostic_net_samples,
        },
        "optimization_blockers": {
            "pblock_sample_limit": args.optimization_blocker_pblock_sample_limit,
        },
        "derived_evidence_flags": {
            "diagnostic_trigger_sample_limit": (
                args.derived_evidence_flag_trigger_sample_limit
            ),
        },
        "cases": records,
    }
    write_json_atomic(summary_path, summary)

    print(f"Repo root: {REPO_ROOT}")
    print(f"Output directory: {output_dir}")
    print(f"Work directory: {work_dir}")
    print(f"DCP count: {len(selected_dcps)}")
    print(
        "Feature extraction limit policy: "
        f"{extraction_limit_metadata['policy_id']} "
        f"({extraction_limit_metadata['status']})"
    )
    print(f"Output DCP retention: {'keep' if args.save_output_dcp else 'delete'}")
    if skipped_dcps:
        print(f"Skipped generated Output/Scratch DCPs: {len(skipped_dcps)}")
    if not selected_dcps:
        summary["status"] = "failed"
        summary["failure"] = {
            "operation": "select_dcp_paths",
            "error": "No DCP files matched the requested selection.",
        }
        write_json_atomic(summary_path, summary)
        print(f"Wrote summary: {summary_path}")
        return 1

    worker_classpath = prepare_worker_classpath(work_dir, args.compile_worker)
    exit_code = 0
    for case_index, dcp_path in enumerate(selected_dcps, start=1):
        record = run_one_case(
            args=args,
            dcp_path=dcp_path,
            case_index=case_index,
            case_total=len(selected_dcps),
            run_id=run_id,
            output_dir=output_dir,
            work_dir=work_dir,
            worker_classpath=worker_classpath,
        )
        records.append(record)
        write_json_atomic(summary_path, summary)
        _print_case_record(record)
        if record["status"] != "succeeded":
            exit_code = 2

    summary["status"] = "succeeded" if exit_code == 0 else "failed"
    write_json_atomic(summary_path, summary)
    print(f"Wrote summary: {summary_path}")
    return exit_code


def run_one_case(
    *,
    args: argparse.Namespace,
    dcp_path: Path,
    case_index: int,
    case_total: int,
    run_id: str,
    output_dir: Path,
    work_dir: Path,
    worker_classpath: list[Path] | None,
) -> dict[str, Any]:
    started = time.perf_counter()
    case_name = f"{case_index:02d}_{filesystem_safe_id(dcp_path.stem)}"
    case_output_dir = (output_dir / case_name).resolve()
    case_work_dir = (work_dir / case_name).resolve()
    artifacts_dir = case_output_dir / "artifacts"
    logs_dir = case_output_dir / "logs"
    timeline_json = logs_dir / "timeline.json"
    timeline_md = logs_dir / "timeline.md"
    scratch_root = case_work_dir / "scratch"
    official_output = case_output_dir / "official_output.dcp"
    predicate_enrichment_enabled = bool(
        args.exercise_path_group_predicate_enrichment
    )
    seed_clustering_checkpoint_enabled = bool(
        args.exercise_path_group_seed_clustering_checkpoint
        or predicate_enrichment_enabled
    )
    tcl_resolution_enabled = bool(
        args.exercise_path_group_tcl_resolution
        or seed_clustering_checkpoint_enabled
    )
    object_fallback_enabled = bool(
        args.exercise_path_group_object_fallback or tcl_resolution_enabled
    )
    branch_clustering_enabled = bool(
        args.exercise_path_group_branch_clustering or object_fallback_enabled
    )
    branch_extraction_enabled = bool(
        args.exercise_path_group_branch_extraction
        or args.exercise_path_group_anchor_resolution
        or branch_clustering_enabled
    )
    seed_pool_export_enabled = bool(
        args.exercise_path_group_seed_pool_export
        or branch_extraction_enabled
    )
    case_output_dir.mkdir(parents=True, exist_ok=True)
    case_work_dir.mkdir(parents=True, exist_ok=True)
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    logs_dir.mkdir(parents=True, exist_ok=True)
    timeline = _FeatureExtractionTimelineLogger(
        run_id=run_id,
        benchmark_id=dcp_path.stem,
        case_name=case_name,
        case_index=case_index,
        case_total=case_total,
        input_dcp=dcp_path,
        output_dir=case_output_dir,
        artifact_dir=artifacts_dir,
        work_dir=case_work_dir,
        timeline_json=timeline_json,
        timeline_md=timeline_md,
    )
    timeline.event(
        "case.start",
        status="started",
        details={
            "output_dir": str(case_output_dir),
            "artifact_dir": str(artifacts_dir),
            "log_dir": str(logs_dir),
            "work_dir": str(case_work_dir),
        },
    )

    artifact_paths = {
        artifact_name: artifacts_dir / artifact_name
        for artifact_name in contracts.FEATURE_EXTRACTION_ARTIFACT_FILENAMES
    }
    extra_artifact_paths = {
        "vivado_congestion_report.txt": artifacts_dir / "vivado_congestion_report.txt",
        "timeline.json": timeline_json,
        "timeline.md": timeline_md,
    }
    if args.exercise_runtime_measurement or args.exercise_physopt_integration:
        extra_artifact_paths["runtime_measurement_summary.json"] = (
            artifacts_dir / "runtime_measurement_summary.json"
        )
    if args.exercise_physopt_integration:
        extra_artifact_paths["physopt_integration_smoke.json"] = (
            artifacts_dir / "physopt_integration_smoke.json"
        )
        extra_artifact_paths["post_physopt_feature_extraction.json"] = (
            artifacts_dir / "post_physopt_feature_extraction.json"
        )
    if args.exercise_route_pressure_cache:
        extra_artifact_paths["route_pressure_cache_smoke.json"] = (
            artifacts_dir / "route_pressure_cache_smoke.json"
        )
    if seed_pool_export_enabled:
        extra_artifact_paths[PATH_GROUP_SEED_POOL_ARTIFACT] = (
            artifacts_dir / PATH_GROUP_SEED_POOL_ARTIFACT
        )
    if branch_extraction_enabled:
        extra_artifact_paths[PATH_GROUP_BRANCH_EXTRACTION_ARTIFACT] = (
            artifacts_dir / PATH_GROUP_BRANCH_EXTRACTION_ARTIFACT
        )
    if (
        args.exercise_path_group_anchor_resolution
        or branch_clustering_enabled
    ):
        extra_artifact_paths[PATH_GROUP_ANCHOR_RESOLUTION_ARTIFACT] = (
            artifacts_dir / PATH_GROUP_ANCHOR_RESOLUTION_ARTIFACT
        )
    if branch_clustering_enabled:
        extra_artifact_paths[PATH_GROUP_BRANCH_CLUSTERS_ARTIFACT] = (
            artifacts_dir / PATH_GROUP_BRANCH_CLUSTERS_ARTIFACT
        )
    if object_fallback_enabled:
        extra_artifact_paths[PATH_GROUP_OBJECT_FALLBACK_CLUSTERS_ARTIFACT] = (
            artifacts_dir / PATH_GROUP_OBJECT_FALLBACK_CLUSTERS_ARTIFACT
        )
    if tcl_resolution_enabled:
        extra_artifact_paths[GENERATED_PATH_GROUP_TCL_ARTIFACT] = (
            artifacts_dir / GENERATED_PATH_GROUP_TCL_ARTIFACT
        )
        extra_artifact_paths[GENERATED_PATH_GROUP_RESOLUTION_ARTIFACT] = (
            artifacts_dir / GENERATED_PATH_GROUP_RESOLUTION_ARTIFACT
        )
    if seed_clustering_checkpoint_enabled:
        extra_artifact_paths[PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_ARTIFACT] = (
            artifacts_dir / PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_ARTIFACT
        )
    if predicate_enrichment_enabled:
        for artifact_name in (
            PATH_GROUP_PREDICATE_MAPPING_PAYLOAD_ARTIFACT,
            PATH_GROUP_PREDICATE_MAPPING_REPORT_ARTIFACT,
            PATH_GROUP_PREDICATE_ENRICHMENT_ARTIFACT,
            PATH_GROUP_PREDICATE_CROSS_GROUP_CONTEXT_ARTIFACT,
            PATH_GROUP_PREDICATE_CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT,
        ):
            extra_artifact_paths[artifact_name] = artifacts_dir / artifact_name
    producer_statuses = _producer_statuses()
    _timed_callable(
        timeline,
        "artifact.write_initial",
        lambda: _write_initial_artifacts(artifact_paths, producer_statuses),
        details={"artifact_count": len(artifact_paths)},
        emit_start=False,
    )

    config = _timed_callable(
        timeline,
        "config.load",
        lambda: _load_case_config(
            config_path=args.config,
            benchmark_id=dcp_path.stem,
            vivado_command_timeout_sec=args.vivado_command_timeout_sec,
        ),
        details={
            "config_path": None if args.config is None else str(args.config),
            "benchmark_id": dcp_path.stem,
        },
        emit_start=False,
    )
    resource_plan = _timed_callable(
        timeline,
        "resource_plan.resolve",
        lambda: resolve_resource_plan(config),
        details={"source": "AgentConfig"},
        emit_start=False,
    )
    manager = CheckpointManager(
        input_dcp=dcp_path,
        official_output=official_output,
        scratch_root=scratch_root,
        scratch_prefix=config.paths.scratch_prefix,
    )

    operation = "prepare"
    status = "failed"
    failure: dict[str, Any] | None = None
    initialization: dict[str, Any] | None = None
    reload_provenance: EngineReloadProvenance | None = None
    input_identity = _timed_callable(
        timeline,
        "input.identity",
        lambda: fingerprint_checkpoint(dcp_path).to_dict(),
        details={"path": str(dcp_path.resolve())},
        emit_start=False,
    )
    tools: dict[str, Any] = {
        "vivado": {
            "status": "not_started",
            "executable": config.vivado.executable,
            "startup_timeout_sec": config.vivado.startup_timeout_sec,
            "command_timeout_sec": config.vivado.command_timeout_sec,
        },
        "rapidwright": {
            "status": "not_started",
            "java_executable": config.rw_worker.java_executable,
            "main_class": config.rw_worker.main_class,
            "startup_timeout_sec": config.rw_worker.startup_timeout_sec,
            "request_timeout_sec": config.rw_worker.request_timeout_sec,
            "checkpoint_timeout_sec": config.rw_worker.checkpoint_timeout_sec,
        },
    }
    vivado: Any | None = None
    rw_worker: Any | None = None
    cleanup = DcpCleanupResult()
    global_context_payload: dict[str, Any] | None = None
    rapidwright_mapping_report: dict[str, Any] | None = None
    rapidwright_enrichment_report: dict[str, Any] | None = None
    vivado_blocker_report: dict[str, Any] | None = None
    cross_group_context_diagnostics: dict[str, Any] | None = None
    derived_evidence_flags_diagnostics: dict[str, Any] | None = None
    candidate_snapshot: dict[str, Any] | None = None
    physopt_integration_smoke: dict[str, Any] | None = None
    route_pressure_cache_smoke: dict[str, Any] | None = None
    path_group_seed_pool_export: VivadoPathGroupSeedPoolExport | None = None
    path_group_branch_extraction_report: PathGroupBranchExtractionReport | None = None
    path_group_anchor_resolution: PathGroupBranchAnchorResolution | None = None
    path_group_branch_clustering: PathGroupBranchClustering | None = None
    path_group_object_fallback_clustering: PathGroupBranchClustering | None = None
    path_group_generated_tcl: GeneratedPathGroupTclExport | None = None
    path_group_tcl_resolution: GeneratedPathGroupResolutionExport | None = None
    path_group_seed_clustering_checkpoint: dict[str, Any] | None = None
    path_group_predicate_mapping_payload: dict[str, Any] | None = None
    path_group_predicate_enrichment_report: dict[str, Any] | None = None
    path_group_predicate_cross_group_context: dict[str, Any] | None = None
    path_group_predicate_cross_group_diagnostics: dict[str, Any] | None = None

    try:
        operation = "initialize_official_checkpoint"
        initialization_result = _timed_callable(
            timeline,
            "checkpoint.initialize_official",
            manager.initialize_official,
            details={
                "input_dcp": str(dcp_path.resolve()),
                "official_output": str(official_output),
            },
        )
        initialization = {
            "action": initialization_result.action,
            "official_output": str(initialization_result.official_output),
            "source": str(initialization_result.source),
            "identity": (
                None
                if initialization_result.identity is None
                else initialization_result.identity.to_dict()
            ),
        }

        operation = "start_vivado"
        vivado = _TimelineVivadoSession(
            VivadoSession(
                executable=config.vivado.executable,
                startup_timeout_sec=config.vivado.startup_timeout_sec,
                command_timeout_sec=config.vivado.command_timeout_sec,
                max_threads=resource_plan.vivado_max_threads_effective,
                project_root=config.repo_root,
            ),
            timeline,
        )
        vivado.start()
        tools["vivado"]["status"] = "started"
        if vivado.thread_budget is not None:
            tools["vivado"]["thread_budget"] = vivado.thread_budget.to_dict()

        operation = "start_rapidwright"
        rw_worker = _TimelineRwWorker(
            RwWorkerClient(
                java_executable=config.rw_worker.java_executable,
                classpath=(
                    tuple(worker_classpath)
                    if worker_classpath is not None
                    else config.rw_worker.classpath
                ),
                jvm_args=config.rw_worker.jvm_args,
                main_class=config.rw_worker.main_class,
                startup_timeout_sec=config.rw_worker.startup_timeout_sec,
                request_timeout_sec=config.rw_worker.request_timeout_sec,
                checkpoint_timeout_sec=config.rw_worker.checkpoint_timeout_sec,
                feature_timeout_sec=config.rw_worker.feature_timeout_sec,
                project_root=config.repo_root,
            ),
            timeline,
        )
        rw_worker.start()
        tools["rapidwright"]["status"] = "started"

        operation = "reload_engines"
        reload_provenance = _timed_callable(
            timeline,
            "checkpoint.reload_engines",
            lambda: manager.reload_engines(
                vivado,
                rw_worker,
                action="feature_extraction_benchmark",
            ),
            details={"action": "feature_extraction_benchmark"},
        )
        _verify_identity_consistency(reload_provenance)
        tools["vivado"]["status"] = "opened_checkpoint"
        tools["rapidwright"]["status"] = "reloaded_checkpoint"

        if seed_pool_export_enabled:
            operation = "export_path_group_seed_pool"
            path_group_seed_pool_export = _timed_callable(
                timeline,
                "export_path_group_seed_pool",
                lambda: export_path_group_seed_pool(
                    vivado,
                    config.contest_clock,
                    seed_pool_size=args.path_group_seed_pool_size,
                    seed_pool_nworst=args.path_group_seed_pool_nworst,
                    timing_path_max_ordered_pins=args.timing_path_max_ordered_pins,
                    timing_path_max_ordered_cells=args.timing_path_max_ordered_cells,
                    timing_path_max_branch_records=args.timing_path_max_branch_records,
                    timing_path_branch_pair_scan_limit=(
                        args.timing_path_branch_pair_scan_limit
                    ),
                    timing_path_segment_fallback_limit=(
                        args.timing_path_segment_fallback_limit
                    ),
                ),
                details={
                    "target_clock": config.contest_clock,
                    "seed_pool_size": args.path_group_seed_pool_size,
                    "seed_pool_nworst": args.path_group_seed_pool_nworst,
                },
            )
            _timed_callable(
                timeline,
                "artifact.write",
                lambda: write_json_atomic(
                    extra_artifact_paths[PATH_GROUP_SEED_POOL_ARTIFACT],
                    path_group_seed_pool_export.to_dict(),
                ),
                details={
                    "artifact_name": PATH_GROUP_SEED_POOL_ARTIFACT,
                    "path": str(extra_artifact_paths[PATH_GROUP_SEED_POOL_ARTIFACT]),
                },
                emit_start=False,
            )

        seed_pool_has_failing_paths = (
            path_group_seed_pool_export is not None
            and len(path_group_seed_pool_export.paths) > 0
        )
        skip_checkpoint_downstream_for_empty_seed_pool = (
            seed_clustering_checkpoint_enabled and not seed_pool_has_failing_paths
        )

        if branch_extraction_enabled and not skip_checkpoint_downstream_for_empty_seed_pool:
            if path_group_seed_pool_export is None:
                raise FeatureExtractionBenchmarkError(
                    "Path-group branch extraction requires a seed-pool export"
                )
            operation = "extract_path_group_seed_branches"
            path_group_branch_extraction_report = _timed_callable(
                timeline,
                "extract_path_group_seed_branches",
                lambda: extract_path_group_seed_branches(
                    rw_worker,
                    checkpoint=reload_provenance.rw_checkpoint,
                    seed_pool_export=path_group_seed_pool_export,
                    rw_max_net_pips_for_branch_extraction=(
                        args.rw_max_net_pips_for_branch_geometry
                    ),
                    rw_max_branch_walk_pips=args.rw_max_branch_walk_pips,
                ),
                details={
                    "seed_path_count": len(path_group_seed_pool_export.paths),
                    "max_net_pips_for_branch_extraction": (
                        args.rw_max_net_pips_for_branch_geometry
                    ),
                    "max_branch_walk_pips": args.rw_max_branch_walk_pips,
                },
                result_details=_path_group_branch_extraction_result_details,
            )
            _timed_callable(
                timeline,
                "artifact.write",
                lambda: write_json_atomic(
                    extra_artifact_paths[PATH_GROUP_BRANCH_EXTRACTION_ARTIFACT],
                    path_group_branch_extraction_report.to_dict(),
                ),
                details={
                    "artifact_name": PATH_GROUP_BRANCH_EXTRACTION_ARTIFACT,
                    "path": str(
                        extra_artifact_paths[PATH_GROUP_BRANCH_EXTRACTION_ARTIFACT]
                    ),
                },
                emit_start=False,
            )

        if (
            args.exercise_path_group_anchor_resolution
            or branch_clustering_enabled
        ) and not skip_checkpoint_downstream_for_empty_seed_pool:
            if path_group_seed_pool_export is None:
                raise FeatureExtractionBenchmarkError(
                    "Path-group anchor resolution requires a seed-pool export"
                )
            if path_group_branch_extraction_report is None:
                raise FeatureExtractionBenchmarkError(
                    "Path-group anchor resolution requires branch extraction"
                )
            operation = "resolve_path_group_branch_anchors"
            path_group_anchor_resolution = _timed_callable(
                timeline,
                "resolve_path_group_branch_anchors",
                lambda: resolve_branch_anchor_emit_throughs(
                    vivado,
                    seed_pool_export=path_group_seed_pool_export,
                    branch_extraction_report=path_group_branch_extraction_report,
                ),
                details={
                    "seed_path_count": len(path_group_seed_pool_export.paths),
                    "branch_segment_count": (
                        path_group_branch_extraction_report.requested_segment_count
                    ),
                },
                result_details=_path_group_anchor_resolution_result_details,
            )
            _timed_callable(
                timeline,
                "artifact.write",
                lambda: write_json_atomic(
                    extra_artifact_paths[PATH_GROUP_ANCHOR_RESOLUTION_ARTIFACT],
                    path_group_anchor_resolution.to_dict(),
                ),
                details={
                    "artifact_name": PATH_GROUP_ANCHOR_RESOLUTION_ARTIFACT,
                    "path": str(
                        extra_artifact_paths[PATH_GROUP_ANCHOR_RESOLUTION_ARTIFACT]
                    ),
                },
                emit_start=False,
            )

        if branch_clustering_enabled and not skip_checkpoint_downstream_for_empty_seed_pool:
            if path_group_seed_pool_export is None:
                raise FeatureExtractionBenchmarkError(
                    "Path-group branch clustering requires a seed-pool export"
                )
            if path_group_anchor_resolution is None:
                raise FeatureExtractionBenchmarkError(
                    "Path-group branch clustering requires anchor resolution"
                )
            operation = "build_path_group_branch_clusters"
            path_group_branch_clustering = _timed_callable(
                timeline,
                "build_path_group_branch_clusters",
                lambda: build_branch_based_path_groups(
                    seed_pool_export=path_group_seed_pool_export,
                    branch_anchor_resolution=path_group_anchor_resolution,
                ),
                details={
                    "seed_path_count": len(path_group_seed_pool_export.paths),
                    "usable_anchor_count": (
                        path_group_anchor_resolution.usable_anchor_count
                    ),
                },
                result_details=_path_group_branch_clustering_result_details,
            )
            _timed_callable(
                timeline,
                "artifact.write",
                lambda: write_json_atomic(
                    extra_artifact_paths[PATH_GROUP_BRANCH_CLUSTERS_ARTIFACT],
                    path_group_branch_clustering.to_dict(),
                ),
                details={
                    "artifact_name": PATH_GROUP_BRANCH_CLUSTERS_ARTIFACT,
                    "path": str(
                        extra_artifact_paths[PATH_GROUP_BRANCH_CLUSTERS_ARTIFACT]
                    ),
                },
                emit_start=False,
            )

        if object_fallback_enabled and not skip_checkpoint_downstream_for_empty_seed_pool:
            if path_group_seed_pool_export is None:
                raise FeatureExtractionBenchmarkError(
                    "Path-group object fallback requires a seed-pool export"
                )
            if path_group_anchor_resolution is None:
                raise FeatureExtractionBenchmarkError(
                    "Path-group object fallback requires anchor resolution"
                )
            operation = "create_path_group_object_fallback_clusters"
            path_group_object_fallback_clustering = _timed_callable(
                timeline,
                "create_path_group_object_fallback_clusters",
                lambda: build_path_groups_with_object_fallback(
                    seed_pool_export=path_group_seed_pool_export,
                    branch_anchor_resolution=path_group_anchor_resolution,
                ),
                details={
                    "seed_path_count": len(path_group_seed_pool_export.paths),
                    "usable_anchor_count": (
                        path_group_anchor_resolution.usable_anchor_count
                    ),
                },
                result_details=_path_group_branch_clustering_result_details,
            )
            _timed_callable(
                timeline,
                "artifact.write",
                lambda: write_json_atomic(
                    extra_artifact_paths[
                        PATH_GROUP_OBJECT_FALLBACK_CLUSTERS_ARTIFACT
                    ],
                    path_group_object_fallback_clustering.to_dict(),
                ),
                details={
                    "artifact_name": PATH_GROUP_OBJECT_FALLBACK_CLUSTERS_ARTIFACT,
                    "path": str(
                        extra_artifact_paths[
                            PATH_GROUP_OBJECT_FALLBACK_CLUSTERS_ARTIFACT
                        ]
                    ),
                },
                emit_start=False,
            )

        if tcl_resolution_enabled and not skip_checkpoint_downstream_for_empty_seed_pool:
            if path_group_object_fallback_clustering is None:
                raise FeatureExtractionBenchmarkError(
                    "Path-group Tcl resolution requires object-fallback groups"
                )
            operation = "render_generated_path_group_tcl"
            path_group_generated_tcl = _timed_callable(
                timeline,
                "render_generated_path_group_tcl",
                lambda: render_generated_path_groups_tcl(
                    path_group_object_fallback_clustering,
                ),
                details={
                    "source_group_schema": (
                        path_group_object_fallback_clustering.to_dict().get(
                            "schema_version"
                        )
                    ),
                },
                result_details=_generated_path_group_tcl_result_details,
            )
            _timed_callable(
                timeline,
                "artifact.write",
                lambda: write_json_atomic(
                    extra_artifact_paths[GENERATED_PATH_GROUP_TCL_ARTIFACT],
                    path_group_generated_tcl.to_dict(),
                ),
                details={
                    "artifact_name": GENERATED_PATH_GROUP_TCL_ARTIFACT,
                    "path": str(
                        extra_artifact_paths[GENERATED_PATH_GROUP_TCL_ARTIFACT]
                    ),
                },
                emit_start=False,
            )

            operation = "resolve_generated_path_group_tcl"
            path_group_tcl_resolution = _timed_callable(
                timeline,
                "resolve_generated_path_group_tcl",
                lambda: cheap_resolve_generated_path_groups(
                    vivado,
                    path_group_generated_tcl,
                ),
                details={
                    "group_count": path_group_generated_tcl.group_count,
                },
                result_details=_generated_path_group_resolution_result_details,
            )
            _timed_callable(
                timeline,
                "artifact.write",
                lambda: write_json_atomic(
                    extra_artifact_paths[GENERATED_PATH_GROUP_RESOLUTION_ARTIFACT],
                    path_group_tcl_resolution.to_dict(),
                ),
                details={
                    "artifact_name": GENERATED_PATH_GROUP_RESOLUTION_ARTIFACT,
                    "path": str(
                        extra_artifact_paths[
                            GENERATED_PATH_GROUP_RESOLUTION_ARTIFACT
                        ]
                    ),
                },
                emit_start=False,
            )

        operation = "extract_feature_evidence"
        extraction_config = _timed_callable(
            timeline,
            "feature_extraction.config_from_args",
            lambda: _feature_evidence_config_from_args(args, config),
            details={"source": "benchmark_cli"},
            emit_start=False,
        )
        runtime_measurement = None
        if args.exercise_runtime_measurement or args.exercise_physopt_integration:
            operation = "exercise_runtime_measurement"
            runtime_measurement = _timed_callable(
                timeline,
                "runtime.measure_current_best",
                lambda: measure_current_best(
                    vivado_session=vivado,
                    rw_worker=rw_worker,
                    checkpoint_identity=reload_provenance.checkpoint,
                    benchmark_id=dcp_path.stem,
                    contest_clock=config.contest_clock,
                    feature_extraction=config.feature_extraction,
                    thresholds=config.policy,
                    critical_path_count=args.max_paths,
                    vivado_congestion_report_path=extra_artifact_paths[
                        "vivado_congestion_report.txt"
                    ],
                    feature_evidence_config=extraction_config,
                ),
                details={"critical_path_count": args.max_paths},
            )
            if runtime_measurement.feature_extraction_result is None:
                raise FeatureExtractionBenchmarkError(
                    "Runtime measurement did not expose feature extraction artifacts"
                )
            extraction_result = runtime_measurement.feature_extraction_result
            _timed_callable(
                timeline,
                "artifact.write",
                lambda: write_json_atomic(
                    extra_artifact_paths["runtime_measurement_summary.json"],
                    _runtime_measurement_smoke_payload(runtime_measurement),
                ),
                details={
                    "artifact_name": "runtime_measurement_summary.json",
                    "path": str(extra_artifact_paths["runtime_measurement_summary.json"]),
                },
                emit_start=False,
            )
        else:
            extraction_result = _timed_callable(
                timeline,
                "feature_extraction.extract_feature_evidence",
                lambda: extract_feature_evidence(
                    benchmark_id=dcp_path.stem,
                    iteration=0,
                    target_clock=config.contest_clock,
                    checkpoint_identity=reload_provenance.checkpoint,
                    vivado_session=vivado,
                    rw_worker=rw_worker,
                    config=extraction_config,
                    vivado_congestion_report_path=extra_artifact_paths[
                        "vivado_congestion_report.txt"
                    ],
                    timeline=timeline,
                ),
                details={
                    "target_clock": config.contest_clock,
                    "max_paths": extraction_config.max_paths,
                    "top_k_candidate_groups": extraction_config.top_k_candidate_groups,
                },
            )
        artifact_payloads = dict(extraction_result.artifacts)
        artifact_payloads[contracts.FINAL_FEATURE_MATRIX_ARTIFACT] = (
            _llm_feature_matrix_payload(extraction_result.feature_snapshot)
        )
        for artifact_name, artifact_payload in artifact_payloads.items():
            artifact_path = artifact_paths[artifact_name]
            _timed_callable(
                timeline,
                "artifact.write",
                lambda path=artifact_path, payload=artifact_payload: write_json_atomic(
                    path,
                    payload,
                ),
                details={"artifact_name": artifact_name, "path": str(artifact_path)},
                emit_start=False,
            )

        critical_path_export = extraction_result.vivado_critical_path_export
        selector_validation_export = extraction_result.selector_validation_export
        path_group_validation_export = extraction_result.path_group_validation_export
        global_context_payload = dict(extraction_result.feature_snapshot.global_context)
        candidate_snapshot = dict(
            extraction_result.feature_snapshot.candidate_path_group_snapshot
        )
        rapidwright_mapping_report = dict(
            extraction_result.rapidwright_mapping_report
        )
        rapidwright_enrichment_report = dict(
            extraction_result.rapidwright_enrichment_report
        )
        vivado_blocker_report = dict(extraction_result.vivado_blocker_report)
        cross_group_context_diagnostics = dict(
            extraction_result.cross_group_context_diagnostics
        )
        derived_evidence_flags_diagnostics = dict(
            extraction_result.derived_evidence_flags_diagnostics
        )
        _update_producer_statuses_from_extraction(
            producer_statuses=producer_statuses,
            candidate_snapshot=candidate_snapshot,
            critical_path_export=critical_path_export,
            selector_validation_export=selector_validation_export,
            path_group_validation_export=path_group_validation_export,
            global_context_payload=global_context_payload,
            rapidwright_mapping_report=rapidwright_mapping_report,
            rapidwright_enrichment_report=rapidwright_enrichment_report,
            cross_group_context_diagnostics=cross_group_context_diagnostics,
            derived_evidence_flags_diagnostics=derived_evidence_flags_diagnostics,
            top_k=args.top_k_candidate_groups,
        )
        if seed_clustering_checkpoint_enabled:
            operation = "path_group_seed_clustering_checkpoint"
            checkpoint_artifact_paths = {
                PATH_GROUP_SEED_POOL_ARTIFACT: extra_artifact_paths.get(
                    PATH_GROUP_SEED_POOL_ARTIFACT
                ),
                PATH_GROUP_BRANCH_EXTRACTION_ARTIFACT: extra_artifact_paths.get(
                    PATH_GROUP_BRANCH_EXTRACTION_ARTIFACT
                ),
                PATH_GROUP_ANCHOR_RESOLUTION_ARTIFACT: extra_artifact_paths.get(
                    PATH_GROUP_ANCHOR_RESOLUTION_ARTIFACT
                ),
                PATH_GROUP_BRANCH_CLUSTERS_ARTIFACT: extra_artifact_paths.get(
                    PATH_GROUP_BRANCH_CLUSTERS_ARTIFACT
                ),
                PATH_GROUP_OBJECT_FALLBACK_CLUSTERS_ARTIFACT: (
                    extra_artifact_paths.get(PATH_GROUP_OBJECT_FALLBACK_CLUSTERS_ARTIFACT)
                ),
                GENERATED_PATH_GROUP_TCL_ARTIFACT: extra_artifact_paths.get(
                    GENERATED_PATH_GROUP_TCL_ARTIFACT
                ),
                GENERATED_PATH_GROUP_RESOLUTION_ARTIFACT: extra_artifact_paths.get(
                    GENERATED_PATH_GROUP_RESOLUTION_ARTIFACT
                ),
                PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_ARTIFACT: (
                    extra_artifact_paths.get(
                        PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_ARTIFACT
                    )
                ),
            }
            old_production_artifact_paths = {
                contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT: artifact_paths[
                    contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT
                ],
                contracts.VIVADO_CRITICAL_PATHS_ARTIFACT: artifact_paths[
                    contracts.VIVADO_CRITICAL_PATHS_ARTIFACT
                ],
                contracts.VIVADO_PATH_GROUP_VALIDATION_ARTIFACT: artifact_paths[
                    contracts.VIVADO_PATH_GROUP_VALIDATION_ARTIFACT
                ],
                contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT: artifact_paths[
                    contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT
                ],
                contracts.FINAL_FEATURE_MATRIX_ARTIFACT: artifact_paths[
                    contracts.FINAL_FEATURE_MATRIX_ARTIFACT
                ],
            }
            path_group_seed_clustering_checkpoint = _timed_callable(
                timeline,
                "path_group_seed_clustering_checkpoint",
                lambda: build_path_group_seed_clustering_checkpoint(
                    target_clock=config.contest_clock,
                    seed_pool_export=path_group_seed_pool_export,
                    branch_extraction_report=path_group_branch_extraction_report,
                    anchor_resolution=path_group_anchor_resolution,
                    branch_clustering=path_group_branch_clustering,
                    object_fallback_clustering=path_group_object_fallback_clustering,
                    generated_tcl=path_group_generated_tcl,
                    tcl_resolution=path_group_tcl_resolution,
                    requested_group_count=N_GROUPS,
                    max_group_width=MAX_GROUP_WIDTH,
                    artifact_paths=checkpoint_artifact_paths,
                    old_production_artifact_paths=old_production_artifact_paths,
                    timeline_operation_names=[
                        event.get("event_type")
                        for event in timeline.events
                        if isinstance(event.get("event_type"), str)
                    ],
                ),
                details={
                    "seed_pool_present": path_group_seed_pool_export is not None,
                    "generated_tcl_present": path_group_generated_tcl is not None,
                    "tcl_resolution_present": path_group_tcl_resolution is not None,
                },
                result_details=_path_group_seed_clustering_checkpoint_result_details,
            )
            _timed_callable(
                timeline,
                "artifact.write",
                lambda: write_json_atomic(
                    extra_artifact_paths[
                        PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_ARTIFACT
                    ],
                    path_group_seed_clustering_checkpoint,
                ),
                details={
                    "artifact_name": PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_ARTIFACT,
                    "path": str(
                        extra_artifact_paths[
                            PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_ARTIFACT
                        ]
                    ),
                },
                emit_start=False,
            )
            if path_group_seed_clustering_checkpoint.get("status") == "failed":
                raise FeatureExtractionBenchmarkError(
                    "Path-group seed clustering checkpoint invariant validation failed"
                )
        if predicate_enrichment_enabled:
            if skip_checkpoint_downstream_for_empty_seed_pool:
                path_group_predicate_mapping_payload = {
                    "schema_version": PATH_GROUP_PREDICATE_MAPPING_PAYLOAD_SCHEMA,
                    "status": "no_failing_seed_paths",
                    "target_clock": config.contest_clock,
                    "candidate_group_count": 0,
                    "candidate_groups": [],
                }
                path_group_predicate_enrichment_report = {
                    "schema_version": RAPIDWRIGHT_ENRICHMENT_SCHEMA,
                    "status": "skipped_no_failing_seed_paths",
                    "candidate_group_count": 0,
                    "candidate_groups": [],
                }
                path_group_predicate_cross_group_context = {
                    "reference_group_id": None,
                    "relationships": [],
                    "status": "skipped_no_failing_seed_paths",
                }
                path_group_predicate_cross_group_diagnostics = {
                    "schema_version": CROSS_GROUP_CONTEXT_DIAGNOSTICS_SCHEMA_VERSION,
                    "status": "skipped_no_failing_seed_paths",
                    "groups": [],
                    "relationships": [],
                }
            else:
                if path_group_seed_pool_export is None:
                    raise FeatureExtractionBenchmarkError(
                        "Predicate enrichment requires a path-group seed-pool export"
                    )
                if path_group_object_fallback_clustering is None:
                    raise FeatureExtractionBenchmarkError(
                        "Predicate enrichment requires generated path-group predicates"
                    )
                if path_group_generated_tcl is None:
                    raise FeatureExtractionBenchmarkError(
                        "Predicate enrichment requires generated Tcl metadata"
                    )
                operation = "enrich_path_group_predicates"
                path_group_predicate_mapping_payload = _timed_callable(
                    timeline,
                    "build_path_group_predicate_mapping_payload",
                    lambda: build_path_group_predicate_mapping_payload(
                        checkpoint=reload_provenance.checkpoint,
                        seed_pool_export=path_group_seed_pool_export,
                        path_group_clustering=path_group_object_fallback_clustering,
                        generated_tcl=path_group_generated_tcl,
                        mapping_only=False,
                        high_fanout_min=extraction_config.high_fanout_min,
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
                        rw_max_branch_walk_pips=(
                            extraction_config.rw_max_branch_walk_pips
                        ),
                        rw_hot_net_evaluation_limit=(
                            extraction_config.rw_hot_net_evaluation_limit
                        ),
                        rw_max_emitted_hot_nets_per_group=(
                            extraction_config.rw_max_emitted_hot_nets_per_group
                        ),
                        rw_max_hot_net_sink_pins=(
                            extraction_config.rw_max_hot_net_sink_pins
                        ),
                        rw_fanout_diagnostic_emit_limit=(
                            extraction_config.rw_fanout_diagnostic_emit_limit
                        ),
                        rw_route_pressure_window_width_tiles=(
                            extraction_config.rw_route_pressure_window_width_tiles
                        ),
                        rw_route_pressure_window_height_tiles=(
                            extraction_config.rw_route_pressure_window_height_tiles
                        ),
                        rw_max_route_pressure_regions=(
                            extraction_config.rw_max_route_pressure_regions
                        ),
                        rw_max_overlap_regions_per_group=(
                            extraction_config.rw_max_overlap_regions_per_group
                        ),
                        rw_clb_headroom_expansion_tiles=(
                            extraction_config.rw_clb_headroom_expansion_tiles
                        ),
                    ),
                    details={
                        "predicate_group_count": (
                            path_group_object_fallback_clustering.generated_groups
                        )
                    },
                    result_details=lambda payload: {
                        "candidate_group_count": payload.get("candidate_group_count"),
                        "mapping_only": payload.get("mapping_only"),
                    },
                )
                _timed_callable(
                    timeline,
                    "artifact.write",
                    lambda: write_json_atomic(
                        extra_artifact_paths[
                            PATH_GROUP_PREDICATE_MAPPING_PAYLOAD_ARTIFACT
                        ],
                        path_group_predicate_mapping_payload,
                    ),
                    details={
                        "artifact_name": PATH_GROUP_PREDICATE_MAPPING_PAYLOAD_ARTIFACT,
                        "path": str(
                            extra_artifact_paths[
                                PATH_GROUP_PREDICATE_MAPPING_PAYLOAD_ARTIFACT
                            ]
                        ),
                    },
                    emit_start=False,
                )
                response = _timed_callable(
                    timeline,
                    "enrich_path_group_predicates",
                    lambda: rw_worker.enrich_path_group_predicates(
                        checkpoint=reload_provenance.checkpoint,
                        seed_pool_export=path_group_seed_pool_export,
                        path_group_clustering=path_group_object_fallback_clustering,
                        generated_tcl=path_group_generated_tcl,
                        mapping_only=False,
                        high_fanout_min=extraction_config.high_fanout_min,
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
                        rw_max_branch_walk_pips=(
                            extraction_config.rw_max_branch_walk_pips
                        ),
                        rw_hot_net_evaluation_limit=(
                            extraction_config.rw_hot_net_evaluation_limit
                        ),
                        rw_max_emitted_hot_nets_per_group=(
                            extraction_config.rw_max_emitted_hot_nets_per_group
                        ),
                        rw_max_hot_net_sink_pins=(
                            extraction_config.rw_max_hot_net_sink_pins
                        ),
                        rw_fanout_diagnostic_emit_limit=(
                            extraction_config.rw_fanout_diagnostic_emit_limit
                        ),
                        rw_route_pressure_window_width_tiles=(
                            extraction_config.rw_route_pressure_window_width_tiles
                        ),
                        rw_route_pressure_window_height_tiles=(
                            extraction_config.rw_route_pressure_window_height_tiles
                        ),
                        rw_max_route_pressure_regions=(
                            extraction_config.rw_max_route_pressure_regions
                        ),
                        rw_max_overlap_regions_per_group=(
                            extraction_config.rw_max_overlap_regions_per_group
                        ),
                        rw_clb_headroom_expansion_tiles=(
                            extraction_config.rw_clb_headroom_expansion_tiles
                        ),
                    ),
                    details={
                        "predicate_group_count": (
                            path_group_predicate_mapping_payload.get(
                                "candidate_group_count"
                            )
                        )
                    },
                    result_details=_rw_enrichment_result_details,
                )
                path_group_predicate_enrichment_report = dict(response.result)
                validate_path_group_predicate_enrichment_report(
                    path_group_predicate_enrichment_report,
                    checkpoint=reload_provenance.checkpoint,
                    predicate_mapping_payload=path_group_predicate_mapping_payload,
                )
                _timed_callable(
                    timeline,
                    "artifact.write",
                    lambda: write_json_atomic(
                        extra_artifact_paths[
                            PATH_GROUP_PREDICATE_MAPPING_REPORT_ARTIFACT
                        ],
                        path_group_predicate_enrichment_report.get("mapping_report", {}),
                    ),
                    details={
                        "artifact_name": PATH_GROUP_PREDICATE_MAPPING_REPORT_ARTIFACT,
                        "path": str(
                            extra_artifact_paths[
                                PATH_GROUP_PREDICATE_MAPPING_REPORT_ARTIFACT
                            ]
                        ),
                    },
                    emit_start=False,
                )
                _timed_callable(
                    timeline,
                    "artifact.write",
                    lambda: write_json_atomic(
                        extra_artifact_paths[PATH_GROUP_PREDICATE_ENRICHMENT_ARTIFACT],
                        path_group_predicate_enrichment_report,
                    ),
                    details={
                        "artifact_name": PATH_GROUP_PREDICATE_ENRICHMENT_ARTIFACT,
                        "path": str(
                            extra_artifact_paths[
                                PATH_GROUP_PREDICATE_ENRICHMENT_ARTIFACT
                            ]
                        ),
                    },
                    emit_start=False,
                )
                predicate_snapshot = build_path_group_predicate_cross_group_snapshot(
                    path_group_predicate_mapping_payload,
                    path_group_predicate_enrichment_report,
                )
                cross_group_result = _timed_callable(
                    timeline,
                    "path_group_predicate_cross_group_context",
                    lambda: build_cross_group_context(
                        snapshot=predicate_snapshot,
                        rapidwright_enrichment=path_group_predicate_enrichment_report,
                        global_context=global_context_payload,
                        config=CrossGroupContextConfig(
                            max_shared_nets=CROSS_GROUP_MAX_SHARED_NETS_DEFAULT,
                            max_diagnostic_net_samples=(
                                CROSS_GROUP_MAX_DIAGNOSTIC_NET_SAMPLES_DEFAULT
                            ),
                        ),
                    ),
                    details={
                        "predicate_group_count": len(
                            predicate_snapshot.get("candidate_path_groups", [])
                        )
                    },
                )
                path_group_predicate_cross_group_context = dict(
                    cross_group_result.cross_group_context
                )
                path_group_predicate_cross_group_diagnostics = dict(
                    cross_group_result.diagnostics
                )
            predicate_mapping_report = (
                path_group_predicate_enrichment_report.get("mapping_report", {})
                if isinstance(path_group_predicate_enrichment_report, Mapping)
                else {}
            )
            predicate_artifacts = {
                PATH_GROUP_PREDICATE_MAPPING_PAYLOAD_ARTIFACT: (
                    path_group_predicate_mapping_payload
                ),
                PATH_GROUP_PREDICATE_MAPPING_REPORT_ARTIFACT: predicate_mapping_report,
                PATH_GROUP_PREDICATE_ENRICHMENT_ARTIFACT: (
                    path_group_predicate_enrichment_report
                ),
                PATH_GROUP_PREDICATE_CROSS_GROUP_CONTEXT_ARTIFACT: (
                    path_group_predicate_cross_group_context
                ),
                PATH_GROUP_PREDICATE_CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT: (
                    path_group_predicate_cross_group_diagnostics
                ),
            }
            for artifact_name, artifact_payload in predicate_artifacts.items():
                _timed_callable(
                    timeline,
                    "artifact.write",
                    lambda path=extra_artifact_paths[artifact_name], payload=artifact_payload: write_json_atomic(
                        path,
                        payload,
                    ),
                    details={
                        "artifact_name": artifact_name,
                        "path": str(extra_artifact_paths[artifact_name]),
                    },
                    emit_start=False,
                )
        if args.exercise_route_pressure_cache:
            operation = "exercise_route_pressure_cache"
            route_pressure_cache_smoke = _timed_callable(
                timeline,
                "rapidwright.route_pressure_cache_smoke",
                lambda: _exercise_route_pressure_cache_smoke(
                    rw_worker=rw_worker,
                    checkpoint_identity=reload_provenance.checkpoint,
                    candidate_snapshot=candidate_snapshot,
                    critical_path_export=critical_path_export,
                    extraction_config=extraction_config,
                    high_fanout_min=extraction_config.high_fanout_min,
                    global_context_payload=global_context_payload,
                    artifact_path=extra_artifact_paths[
                        "route_pressure_cache_smoke.json"
                    ],
                ),
                details={"request_count": 2},
            )
        if args.exercise_physopt_integration:
            if runtime_measurement is None:
                raise FeatureExtractionBenchmarkError(
                    "Physopt integration smoke requires runtime measurement evidence"
                )
            operation = "exercise_physopt_integration"
            physopt_integration_smoke = _timed_callable(
                timeline,
                "physopt.integration_smoke",
                lambda: _exercise_physopt_integration_smoke(
                    action_id=args.physopt_action,
                    measurement=runtime_measurement,
                    vivado=vivado,
                    rw_worker=rw_worker,
                    manager=manager,
                    config=config,
                    extraction_config=extraction_config,
                    dcp_path=dcp_path,
                    artifacts_dir=artifacts_dir,
                    provenance_checkpoint=reload_provenance.checkpoint,
                    physopt_artifact_path=extra_artifact_paths[
                        "physopt_integration_smoke.json"
                    ],
                    post_feature_artifact_path=extra_artifact_paths[
                        "post_physopt_feature_extraction.json"
                    ],
                    critical_path_count=args.max_paths,
                ),
                details={"action_id": args.physopt_action},
            )
        status = "succeeded"
        raise _FeatureExtractionFlowComplete()
    except _FeatureExtractionFlowComplete:
        pass
    except Exception as exc:
        failure = {
            "operation": operation,
            "error": _exception_summary(exc),
        }
        if operation == "export_path_group_seed_pool":
            failed_artifact = _failed_artifact(
                artifact_name=PATH_GROUP_SEED_POOL_ARTIFACT,
                schema_or_contract_version=PATH_GROUP_SEED_POOL_EXPORT_SCHEMA,
                producer="fpl26_agent.features.vivado_timing.seed_pool",
                reason=(
                    "Vivado path-group seed-pool export failed; no synthetic "
                    "seed paths emitted."
                ),
                error=_exception_summary(exc),
            )
            try:
                write_json_atomic(
                    extra_artifact_paths[PATH_GROUP_SEED_POOL_ARTIFACT],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation == "extract_path_group_seed_branches":
            failed_artifact = _failed_artifact(
                artifact_name=PATH_GROUP_BRANCH_EXTRACTION_ARTIFACT,
                schema_or_contract_version=PATH_GROUP_BRANCH_EXTRACTION_SCHEMA,
                producer="fpl26_agent.features.path_group_branch_extraction",
                reason=(
                    "RapidWright path-group seed branch extraction failed; no "
                    "synthetic branch evidence emitted."
                ),
                error=_exception_summary(exc),
            )
            try:
                write_json_atomic(
                    extra_artifact_paths[PATH_GROUP_BRANCH_EXTRACTION_ARTIFACT],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation == "resolve_path_group_branch_anchors":
            failed_artifact = _failed_artifact(
                artifact_name=PATH_GROUP_ANCHOR_RESOLUTION_ARTIFACT,
                schema_or_contract_version=PATH_GROUP_ANCHOR_RESOLUTION_SCHEMA,
                producer="fpl26_agent.features.path_group_anchor_resolution",
                reason=(
                    "Path-group branch anchor and emit-through resolution failed; "
                    "no synthetic anchors emitted."
                ),
                error=_exception_summary(exc),
            )
            try:
                write_json_atomic(
                    extra_artifact_paths[PATH_GROUP_ANCHOR_RESOLUTION_ARTIFACT],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation == "build_path_group_branch_clusters":
            failed_artifact = _failed_artifact(
                artifact_name=PATH_GROUP_BRANCH_CLUSTERS_ARTIFACT,
                schema_or_contract_version=PATH_GROUP_BRANCH_CLUSTERING_SCHEMA,
                producer="fpl26_agent.features.path_group_creation",
                reason=(
                    "Pure branch-based path-group clustering failed; no "
                    "synthetic predicates emitted."
                ),
                error=_exception_summary(exc),
            )
            try:
                write_json_atomic(
                    extra_artifact_paths[PATH_GROUP_BRANCH_CLUSTERS_ARTIFACT],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation == "create_path_group_object_fallback_clusters":
            failed_artifact = _failed_artifact(
                artifact_name=PATH_GROUP_OBJECT_FALLBACK_CLUSTERS_ARTIFACT,
                schema_or_contract_version=(
                    PATH_GROUP_OBJECT_FALLBACK_CLUSTERING_SCHEMA
                ),
                producer="fpl26_agent.features.path_group_creation",
                reason=(
                    "Low-ambiguity Vivado object fallback clustering failed; "
                    "no synthetic predicates emitted."
                ),
                error=_exception_summary(exc),
            )
            try:
                write_json_atomic(
                    extra_artifact_paths[
                        PATH_GROUP_OBJECT_FALLBACK_CLUSTERS_ARTIFACT
                    ],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation == "render_generated_path_group_tcl":
            failed_artifact = _failed_artifact(
                artifact_name=GENERATED_PATH_GROUP_TCL_ARTIFACT,
                schema_or_contract_version=GENERATED_PATH_GROUP_TCL_SCHEMA,
                producer="fpl26_agent.features.vivado_path_groups",
                reason=(
                    "Generated path-group Tcl rendering failed; no synthetic "
                    "Tcl predicates emitted."
                ),
                error=_exception_summary(exc),
            )
            try:
                write_json_atomic(
                    extra_artifact_paths[GENERATED_PATH_GROUP_TCL_ARTIFACT],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation == "resolve_generated_path_group_tcl":
            failed_artifact = _failed_artifact(
                artifact_name=GENERATED_PATH_GROUP_RESOLUTION_ARTIFACT,
                schema_or_contract_version=GENERATED_PATH_GROUP_RESOLUTION_SCHEMA,
                producer="fpl26_agent.features.vivado_path_groups",
                reason=(
                    "Generated path-group Tcl cheap resolution failed; no "
                    "synthetic resolution proof emitted."
                ),
                error=_exception_summary(exc),
            )
            try:
                write_json_atomic(
                    extra_artifact_paths[GENERATED_PATH_GROUP_RESOLUTION_ARTIFACT],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation == "path_group_seed_clustering_checkpoint":
            checkpoint_path = extra_artifact_paths.get(
                PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_ARTIFACT
            )
            if checkpoint_path is not None and not checkpoint_path.exists():
                failed_artifact = _failed_artifact(
                    artifact_name=PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_ARTIFACT,
                    schema_or_contract_version=(
                        PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_SCHEMA
                    ),
                    producer="tools.feature_extraction.feature_extraction_benchmark",
                    reason=(
                        "Path-group seed clustering checkpoint validation failed; "
                        "aggregate invariants were not proven."
                    ),
                    error=_exception_summary(exc),
                )
                try:
                    write_json_atomic(checkpoint_path, failed_artifact)
                except Exception as artifact_exc:
                    failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation == "export_vivado_critical_paths":
            failed_artifact = _failed_artifact(
                artifact_name=contracts.VIVADO_CRITICAL_PATHS_ARTIFACT,
                schema_or_contract_version=VIVADO_CRITICAL_PATH_EXPORT_SCHEMA,
                producer="fpl26_agent.features.vivado_timing",
                reason="Vivado critical path export failed; no synthetic paths emitted.",
                error=_exception_summary(exc),
            )
            producer_statuses[contracts.VIVADO_CRITICAL_PATHS_ARTIFACT] = failed_artifact
            try:
                write_json_atomic(
                    artifact_paths[contracts.VIVADO_CRITICAL_PATHS_ARTIFACT],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation == "build_candidate_path_group_snapshot":
            failed_artifact = _failed_artifact(
                artifact_name=contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT,
                schema_or_contract_version=(
                    contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION
                ),
                producer="fpl26_agent.features.candidate_groups",
                reason="Candidate group snapshot build failed; no synthetic groups emitted.",
                error=_exception_summary(exc),
            )
            producer_statuses[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT] = (
                failed_artifact
            )
            try:
                write_json_atomic(
                    artifact_paths[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation in {
            "validate_candidate_selectors",
            "validate_final_candidate_selectors",
        }:
            failed_artifact = _failed_artifact(
                artifact_name=contracts.SELECTOR_VALIDATION_ARTIFACT,
                schema_or_contract_version=VIVADO_SELECTOR_VALIDATION_SCHEMA,
                producer="fpl26_agent.features.vivado_timing.selector_validation",
                reason="Vivado selector validation failed; no synthetic validation emitted.",
                error=_exception_summary(exc),
            )
            producer_statuses[contracts.SELECTOR_VALIDATION_ARTIFACT] = failed_artifact
            try:
                write_json_atomic(
                    artifact_paths[contracts.SELECTOR_VALIDATION_ARTIFACT],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation in {
            "apply_selector_validation_to_snapshot",
            "apply_final_selector_validation_to_snapshot",
        }:
            failed_artifact = _failed_artifact(
                artifact_name=contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT,
                schema_or_contract_version=(
                    contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION
                ),
                producer="fpl26_agent.features.candidate_groups",
                reason="Selector validation could not be applied to the snapshot.",
                error=_exception_summary(exc),
            )
            producer_statuses[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT] = (
                failed_artifact
            )
            try:
                write_json_atomic(
                    artifact_paths[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation in {
            "validate_vivado_path_groups",
            "validate_final_vivado_path_groups",
        }:
            failed_artifact = _failed_artifact(
                artifact_name=contracts.VIVADO_PATH_GROUP_VALIDATION_ARTIFACT,
                schema_or_contract_version=VIVADO_PATH_GROUP_VALIDATION_SCHEMA,
                producer="fpl26_agent.features.vivado_path_groups",
                reason="Vivado generated path-group validation failed; no synthetic validation emitted.",
                error=_exception_summary(exc),
            )
            producer_statuses[contracts.VIVADO_PATH_GROUP_VALIDATION_ARTIFACT] = (
                failed_artifact
            )
            try:
                write_json_atomic(
                    artifact_paths[contracts.VIVADO_PATH_GROUP_VALIDATION_ARTIFACT],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation in {
            "apply_path_group_validation_to_snapshot",
            "apply_final_path_group_validation_to_snapshot",
        }:
            failed_artifact = _failed_artifact(
                artifact_name=contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT,
                schema_or_contract_version=(
                    contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION
                ),
                producer="fpl26_agent.features.vivado_path_groups",
                reason="Vivado path-group validation could not be applied to the snapshot.",
                error=_exception_summary(exc),
            )
            producer_statuses[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT] = (
                failed_artifact
            )
            try:
                write_json_atomic(
                    artifact_paths[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation == "build_global_context":
            failed_artifact = _failed_artifact(
                artifact_name=contracts.GLOBAL_CONTEXT_ARTIFACT,
                schema_or_contract_version=contracts.GLOBAL_CONTEXT_SCHEMA_VERSION,
                producer="fpl26_agent.features.global_context",
                reason="Minimal global context extraction failed; no synthetic global context emitted.",
                error=_exception_summary(exc),
            )
            producer_statuses[contracts.GLOBAL_CONTEXT_ARTIFACT] = failed_artifact
            try:
                write_json_atomic(
                    artifact_paths[contracts.GLOBAL_CONTEXT_ARTIFACT],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation in {
            "enrich_candidate_path_groups",
            "enrich_final_candidate_path_groups",
        }:
            failed_artifact = _failed_artifact(
                artifact_name=contracts.RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT,
                schema_or_contract_version=RAPIDWRIGHT_MAPPING_REPORT_SCHEMA,
                producer="RapidWright CandidateGroupFeatureService mapping",
                reason="RapidWright candidate group mapping failed; no synthetic mapping emitted.",
                error=_exception_summary(exc),
            )
            producer_statuses[contracts.RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT] = (
                failed_artifact
            )
            try:
                write_json_atomic(
                    artifact_paths[contracts.RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
            failed_enrichment_artifact = _failed_artifact(
                artifact_name=contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT,
                schema_or_contract_version=RAPIDWRIGHT_ENRICHMENT_SCHEMA,
                producer="RapidWright CandidateGroupFeatureService enrichment",
                reason=(
                    "RapidWright candidate group enrichment failed; no synthetic "
                    "geometry, route branch, or fanout evidence emitted."
                ),
                error=_exception_summary(exc),
            )
            producer_statuses[contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT] = (
                failed_enrichment_artifact
            )
            try:
                write_json_atomic(
                    artifact_paths[contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT],
                    failed_enrichment_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation in {
            "apply_rapidwright_enrichment_to_snapshot",
            "apply_final_rapidwright_enrichment_to_snapshot",
        }:
            failed_artifact = _failed_artifact(
                artifact_name=contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT,
                schema_or_contract_version=(
                    contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION
                ),
                producer="fpl26_agent.features.rapidwright_mapping",
                reason=(
                    "RapidWright placement geometry, route branch, and fanout evidence "
                    "could not be applied to the snapshot."
                ),
                error=_exception_summary(exc),
            )
            producer_statuses[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT] = (
                failed_artifact
            )
            try:
                write_json_atomic(
                    artifact_paths[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation in {
            "collect_vivado_candidate_group_blockers",
            "collect_final_vivado_candidate_group_blockers",
        }:
            failed_artifact = _failed_artifact(
                artifact_name=contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT,
                schema_or_contract_version=(
                    contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION
                ),
                producer="fpl26_agent.features.vivado_blockers",
                reason=(
                    "Vivado candidate-group blocker properties could not be "
                    "collected or applied to the snapshot."
                ),
                error=_exception_summary(exc),
            )
            producer_statuses[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT] = (
                failed_artifact
            )
            try:
                write_json_atomic(
                    artifact_paths[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation == "build_cross_group_context":
            failed_artifact = _failed_artifact(
                artifact_name=contracts.CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT,
                schema_or_contract_version=CROSS_GROUP_CONTEXT_DIAGNOSTICS_SCHEMA_VERSION,
                producer="fpl26_agent.features.cross_group",
                reason=(
                    "Cross-group context construction failed; no synthetic "
                    "reference-to-other relationships emitted."
                ),
                error=_exception_summary(exc),
            )
            producer_statuses[contracts.CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT] = (
                failed_artifact
            )
            try:
                write_json_atomic(
                    artifact_paths[
                        contracts.CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT
                    ],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
        if operation == "add_derived_evidence_flags":
            failed_artifact = _failed_artifact(
                artifact_name=contracts.DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT,
                schema_or_contract_version=(
                    DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_SCHEMA_VERSION
                ),
                producer="fpl26_agent.features.evidence_flags",
                reason=(
                    "Derived evidence flag construction failed; no synthetic "
                    "evidence hints emitted."
                ),
                error=_exception_summary(exc),
            )
            producer_statuses[
                contracts.DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT
            ] = failed_artifact
            try:
                write_json_atomic(
                    artifact_paths[
                        contracts.DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT
                    ],
                    failed_artifact,
                )
            except Exception as artifact_exc:
                failure["artifact_write_error"] = _exception_summary(artifact_exc)
    finally:
        close_results = _timed_callable(
            timeline,
            "tools.close_all",
            lambda: _close_tools(vivado=vivado, rw_worker=rw_worker),
            emit_start=False,
        )
        tools["close_results"] = close_results
        cleanup = _timed_callable(
            timeline,
            "dcp.cleanup",
            lambda: _apply_generated_dcp_cleanup(
                official_output=official_output,
                scratch_root=scratch_root,
                case_output_dir=case_output_dir,
                case_work_dir=case_work_dir,
                save_output_dcp=args.save_output_dcp,
            ),
            details={"save_output_dcp": bool(args.save_output_dcp)},
            emit_start=False,
        )

    elapsed_sec = round(time.perf_counter() - started, 6)
    timeline.event(
        "case.end",
        status=status,
        duration_sec=elapsed_sec,
        details={
            "failure": failure,
            "timeline_duration_summary": timeline.duration_summary(),
        },
    )
    timeline_summary = timeline.duration_summary()
    record = {
        "schema_version": "feature_extraction_benchmark_case_v1",
        "status": status,
        "run_id": run_id,
        "case_index": case_index,
        "case_total": case_total,
        "case_name": case_name,
        "elapsed_sec": elapsed_sec,
        "input_dcp": str(dcp_path.resolve()),
        "input_checkpoint_identity": input_identity,
        "output_dir": str(case_output_dir),
        "work_dir": str(case_work_dir),
        "artifact_dir": str(artifacts_dir),
        "timeline_json": str(timeline_json),
        "timeline_md": str(timeline_md),
        "timeline_summary": timeline_summary,
        "config": {
            "path": str(config.config_path),
            "benchmark_override_applied": config.benchmark_override_applied,
            "contest_clock": config.contest_clock,
        },
        "feature_extraction_limits": _benchmark_limit_metadata(args),
        "resource_plan": resource_plan.to_dict(),
        "tools": tools,
        "checkpoint": {
            "initialization": initialization,
            "reload": _reload_provenance_dict(reload_provenance),
            "identity_consistent": reload_provenance is not None,
        },
        "artifacts": {
            name: {
                "path": str(path),
                "exists": path.exists()
                or name == contracts.FINAL_FEATURE_EXTRACTION_ARTIFACT,
            }
            for name, path in artifact_paths.items()
        },
        "extra_artifacts": {
            name: {
                "path": str(path),
                "exists": path.exists(),
            }
            for name, path in extra_artifact_paths.items()
        },
        "producer_statuses": producer_statuses,
        "dcp_cleanup": cleanup.to_json_dict(),
        "save_output_dcp": bool(args.save_output_dcp),
    }
    if failure is not None:
        record["failure"] = failure
    if global_context_payload is not None:
        record["global_context"] = global_context_payload
    if candidate_snapshot is not None:
        record["candidate_path_group_snapshot"] = candidate_snapshot
    if rapidwright_mapping_report is not None:
        record["rapidwright_mapping_report"] = rapidwright_mapping_report
    if rapidwright_enrichment_report is not None:
        record["rapidwright_enrichment"] = rapidwright_enrichment_report
    if vivado_blocker_report is not None:
        record["vivado_blocker_report"] = vivado_blocker_report
    if cross_group_context_diagnostics is not None:
        record["cross_group_context_diagnostics"] = cross_group_context_diagnostics
    if derived_evidence_flags_diagnostics is not None:
        record["derived_evidence_flags_diagnostics"] = (
            derived_evidence_flags_diagnostics
        )
    if path_group_seed_pool_export is not None:
        record["path_group_seed_pool_export"] = _path_group_seed_pool_status(
            path_group_seed_pool_export
        )
    if path_group_branch_extraction_report is not None:
        record["path_group_branch_extraction"] = (
            _path_group_branch_extraction_status(path_group_branch_extraction_report)
        )
    if path_group_anchor_resolution is not None:
        record["path_group_anchor_resolution"] = (
            _path_group_anchor_resolution_status(path_group_anchor_resolution)
        )
    if path_group_branch_clustering is not None:
        record["path_group_branch_clustering"] = (
            _path_group_branch_clustering_status(path_group_branch_clustering)
        )
    if path_group_object_fallback_clustering is not None:
        record["path_group_object_fallback"] = (
            _path_group_object_fallback_status(path_group_object_fallback_clustering)
        )
    if path_group_generated_tcl is not None:
        record["path_group_generated_tcl"] = _generated_path_group_tcl_status(
            path_group_generated_tcl
        )
    if path_group_tcl_resolution is not None:
        record["path_group_tcl_resolution"] = (
            _generated_path_group_resolution_status(path_group_tcl_resolution)
        )
    if path_group_seed_clustering_checkpoint is not None:
        record["path_group_seed_clustering_checkpoint"] = (
            _path_group_seed_clustering_checkpoint_status(
                path_group_seed_clustering_checkpoint
            )
        )
    if path_group_predicate_mapping_payload is not None:
        record["path_group_predicate_enrichment"] = (
            _path_group_predicate_enrichment_status(
                mapping_payload=path_group_predicate_mapping_payload,
                enrichment_report=path_group_predicate_enrichment_report,
                cross_group_context=path_group_predicate_cross_group_context,
                artifact_paths=extra_artifact_paths,
            )
        )
    if physopt_integration_smoke is not None:
        record["physopt_integration_smoke"] = physopt_integration_smoke
    if route_pressure_cache_smoke is not None:
        record["route_pressure_cache_smoke"] = route_pressure_cache_smoke
    write_json_atomic(artifact_paths[contracts.FINAL_FEATURE_EXTRACTION_ARTIFACT], record)
    return record


def _select_dcp_paths(args: argparse.Namespace) -> tuple[list[Path], list[Path]]:
    if args.dcp is not None:
        explicit = args.dcp.expanduser().resolve()
        if not explicit.is_file():
            raise FileNotFoundError(f"Input DCP not found: {explicit}")
        paths = [explicit]
        if args.filter and args.filter.lower() not in str(explicit).lower():
            paths = []
        if args.max_dcps is not None:
            paths = paths[: args.max_dcps]
        return paths, []
    return discover_dcps(
        args.benchmarks_root.expanduser().resolve(),
        args.filter,
        args.max_dcps,
        include_output_dcps=False,
    )


def _load_case_config(
    *,
    config_path: Path | None,
    benchmark_id: str,
    vivado_command_timeout_sec: int | None,
) -> AgentConfig:
    config = load_config(config_path, benchmark_id=benchmark_id)
    if vivado_command_timeout_sec is not None:
        if vivado_command_timeout_sec <= 0:
            raise ValueError("--vivado-command-timeout-sec must be positive")
        config = replace(
            config,
            vivado=replace(
                config.vivado,
                command_timeout_sec=vivado_command_timeout_sec,
            ),
        )
    return config


def _resolve_feature_extraction_args_from_config(
    args: argparse.Namespace,
    config: AgentConfig,
) -> argparse.Namespace:
    """Fill unset feature-extraction CLI knobs from the production config."""

    resolved = argparse.Namespace(**vars(args))
    feature = config.feature_extraction
    defaults: dict[str, tuple[Any, str]] = {
        "max_paths": (feature.critical_path_count, "--max-paths"),
        "nworst": (feature.nworst, "--nworst"),
        "top_k_candidate_groups": (
            feature.top_k_candidate_groups,
            "--top-k-candidate-groups",
        ),
        "selector_validation_max_paths": (
            feature.selector_validation_max_paths,
            "--selector-validation-max-paths",
        ),
        "selector_validation_nworst": (
            feature.selector_validation_nworst,
            "--selector-validation-nworst",
        ),
        "path_group_validation_max_paths": (
            feature.path_group_validation_max_paths,
            "--path-group-validation-max-paths",
        ),
        "path_group_validation_nworst": (
            feature.path_group_validation_nworst,
            "--path-group-validation-nworst",
        ),
        "timing_path_max_ordered_pins": (
            feature.timing_path_max_ordered_pins,
            "--timing-path-max-ordered-pins",
        ),
        "timing_path_max_ordered_cells": (
            feature.timing_path_max_ordered_cells,
            "--timing-path-max-ordered-cells",
        ),
        "timing_path_max_branch_records": (
            feature.timing_path_max_branch_records,
            "--timing-path-max-branch-records",
        ),
        "timing_path_branch_pair_scan_limit": (
            feature.timing_path_branch_pair_scan_limit,
            "--timing-path-branch-pair-scan-limit",
        ),
        "timing_path_segment_fallback_limit": (
            feature.timing_path_segment_fallback_limit,
            "--timing-path-segment-fallback-limit",
        ),
        "rw_mapping_max_representative_paths_per_group": (
            feature.rw_mapping_max_representative_paths_per_group,
            "--rw-mapping-max-representative-paths-per-group",
        ),
        "rw_mapping_max_ordered_pins_per_group": (
            feature.rw_mapping_max_ordered_pins_per_group,
            "--rw-mapping-max-ordered-pins-per-group",
        ),
        "rw_mapping_max_ordered_cells_per_group": (
            feature.rw_mapping_max_ordered_cells_per_group,
            "--rw-mapping-max-ordered-cells-per-group",
        ),
        "rw_mapping_max_ordered_nets_per_group": (
            feature.rw_mapping_max_ordered_nets_per_group,
            "--rw-mapping-max-ordered-nets-per-group",
        ),
        "rw_mapping_max_route_branch_observations_per_group": (
            feature.rw_mapping_max_route_branch_observations_per_group,
            "--rw-mapping-max-route-branch-observations-per-group",
        ),
        "rw_route_branch_candidate_evaluation_limit": (
            feature.rw_route_branch_candidate_evaluation_limit,
            "--rw-route-branch-candidate-evaluation-limit",
        ),
        "rw_max_emitted_route_branches_per_group": (
            feature.rw_max_emitted_route_branches_per_group,
            "--rw-max-emitted-route-branches-per-group",
        ),
        "rw_route_branch_diagnostic_emit_limit": (
            feature.rw_route_branch_diagnostic_emit_limit,
            "--rw-route-branch-diagnostic-emit-limit",
        ),
        "rw_max_net_pips_for_branch_geometry": (
            feature.rw_max_net_pips_for_branch_geometry,
            "--rw-max-net-pips-for-branch-geometry",
        ),
        "rw_max_branch_walk_pips": (
            feature.rw_max_branch_walk_pips,
            "--rw-max-branch-walk-pips",
        ),
        "rw_hot_net_evaluation_limit": (
            feature.rw_hot_net_evaluation_limit,
            "--rw-hot-net-evaluation-limit",
        ),
        "rw_max_emitted_hot_nets_per_group": (
            feature.rw_max_emitted_hot_nets_per_group,
            "--rw-max-emitted-hot-nets-per-group",
        ),
        "rw_max_hot_net_sink_pins": (
            feature.rw_max_hot_net_sink_pins,
            "--rw-max-hot-net-sink-pins",
        ),
        "rw_fanout_diagnostic_emit_limit": (
            feature.rw_fanout_diagnostic_emit_limit,
            "--rw-fanout-diagnostic-emit-limit",
        ),
        "global_fanout_top_net_limit": (
            feature.global_fanout_top_net_limit,
            "--global-fanout-top-net-limit",
        ),
        "rw_route_pressure_window_width_tiles": (
            feature.rw_route_pressure_window_width_tiles,
            "--rw-route-pressure-window-width-tiles",
        ),
        "rw_route_pressure_window_height_tiles": (
            feature.rw_route_pressure_window_height_tiles,
            "--rw-route-pressure-window-height-tiles",
        ),
        "rw_max_route_pressure_regions": (
            feature.rw_max_route_pressure_regions,
            "--rw-max-route-pressure-regions",
        ),
        "rw_max_overlap_regions_per_group": (
            feature.rw_max_overlap_regions_per_group,
            "--rw-max-overlap-regions-per-group",
        ),
        "rw_clb_headroom_expansion_tiles": (
            feature.rw_clb_headroom_expansion_tiles,
            "--rw-clb-headroom-expansion-tiles",
        ),
        "vivado_congestion_max_areas": (
            feature.vivado_congestion_max_areas,
            "--vivado-congestion-max-areas",
        ),
        "cross_group_max_shared_nets": (
            feature.cross_group_max_shared_nets,
            "--cross-group-max-shared-nets",
        ),
        "cross_group_max_diagnostic_net_samples": (
            feature.cross_group_max_diagnostic_net_samples,
            "--cross-group-max-diagnostic-net-samples",
        ),
        "optimization_blocker_pblock_sample_limit": (
            feature.optimization_blocker_pblock_sample_limit,
            "--optimization-blocker-pblock-sample-limit",
        ),
        "derived_evidence_flag_trigger_sample_limit": (
            feature.derived_evidence_flag_trigger_sample_limit,
            "--derived-evidence-flag-trigger-sample-limit",
        ),
    }
    cli_overrides: list[str] = []
    for attr, (value, flag) in defaults.items():
        if getattr(resolved, attr) is None:
            setattr(resolved, attr, value)
        else:
            cli_overrides.append(flag)
    resolved.feature_extraction_cli_overrides = tuple(cli_overrides)
    return resolved


def _feature_evidence_config_from_args(
    args: argparse.Namespace,
    config: AgentConfig,
) -> FeatureEvidenceExtractionConfig:
    high_fanout_min = (
        args.high_fanout_min
        if args.high_fanout_min is not None
        else config.feature_extraction.high_fanout_min
    )
    return FeatureEvidenceExtractionConfig(
        max_paths=args.max_paths,
        nworst=args.nworst,
        top_k_candidate_groups=args.top_k_candidate_groups,
        selector_validation_max_paths=args.selector_validation_max_paths,
        selector_validation_nworst=args.selector_validation_nworst,
        path_group_validation_max_paths=args.path_group_validation_max_paths,
        path_group_validation_nworst=args.path_group_validation_nworst,
        timing_path_max_ordered_pins=args.timing_path_max_ordered_pins,
        timing_path_max_ordered_cells=args.timing_path_max_ordered_cells,
        timing_path_max_branch_records=args.timing_path_max_branch_records,
        timing_path_branch_pair_scan_limit=args.timing_path_branch_pair_scan_limit,
        timing_path_segment_fallback_limit=args.timing_path_segment_fallback_limit,
        rw_mapping_max_representative_paths_per_group=(
            args.rw_mapping_max_representative_paths_per_group
        ),
        rw_mapping_max_ordered_pins_per_group=(
            args.rw_mapping_max_ordered_pins_per_group
        ),
        rw_mapping_max_ordered_cells_per_group=(
            args.rw_mapping_max_ordered_cells_per_group
        ),
        rw_mapping_max_ordered_nets_per_group=(
            args.rw_mapping_max_ordered_nets_per_group
        ),
        rw_mapping_max_route_branch_observations_per_group=(
            args.rw_mapping_max_route_branch_observations_per_group
        ),
        rw_route_branch_candidate_evaluation_limit=(
            args.rw_route_branch_candidate_evaluation_limit
        ),
        rw_max_emitted_route_branches_per_group=(
            args.rw_max_emitted_route_branches_per_group
        ),
        rw_route_branch_diagnostic_emit_limit=(
            args.rw_route_branch_diagnostic_emit_limit
        ),
        rw_max_net_pips_for_branch_geometry=(
            args.rw_max_net_pips_for_branch_geometry
        ),
        rw_max_branch_walk_pips=args.rw_max_branch_walk_pips,
        rw_hot_net_evaluation_limit=args.rw_hot_net_evaluation_limit,
        rw_max_emitted_hot_nets_per_group=args.rw_max_emitted_hot_nets_per_group,
        rw_max_hot_net_sink_pins=args.rw_max_hot_net_sink_pins,
        rw_fanout_diagnostic_emit_limit=args.rw_fanout_diagnostic_emit_limit,
        global_fanout_top_net_limit=args.global_fanout_top_net_limit,
        rw_route_pressure_window_width_tiles=(
            args.rw_route_pressure_window_width_tiles
        ),
        rw_route_pressure_window_height_tiles=(
            args.rw_route_pressure_window_height_tiles
        ),
        rw_max_route_pressure_regions=args.rw_max_route_pressure_regions,
        rw_max_overlap_regions_per_group=args.rw_max_overlap_regions_per_group,
        rw_clb_headroom_expansion_tiles=args.rw_clb_headroom_expansion_tiles,
        vivado_congestion_max_areas=args.vivado_congestion_max_areas,
        cross_group=CrossGroupContextConfig(
            max_shared_nets=args.cross_group_max_shared_nets,
            max_diagnostic_net_samples=args.cross_group_max_diagnostic_net_samples,
        ),
        optimization_blocker_pblock_sample_limit=(
            args.optimization_blocker_pblock_sample_limit
        ),
        runtime_critical_path_count=args.max_paths,
        high_fanout_min=high_fanout_min,
        evidence_flags=EvidenceFlagConfig(
            net_delay_percent_min=(
                config.policy.routing_dominated_net_delay_fraction_min * 100.0
            ),
            detour_ratio_min=config.policy.detour_ratio_min,
            high_fanout_min=high_fanout_min,
            hold_slack_min_ns=config.policy.strong_hold_margin_ns_min,
            diagnostic_trigger_sample_limit=(
                args.derived_evidence_flag_trigger_sample_limit
            ),
        ),
    )


def _update_producer_statuses_from_extraction(
    *,
    producer_statuses: dict[str, dict[str, Any]],
    candidate_snapshot: dict[str, Any],
    critical_path_export: VivadoCriticalPathExport,
    selector_validation_export: SelectorValidationExport,
    path_group_validation_export: VivadoPathGroupValidationExport,
    global_context_payload: dict[str, Any],
    rapidwright_mapping_report: dict[str, Any],
    rapidwright_enrichment_report: dict[str, Any],
    cross_group_context_diagnostics: dict[str, Any],
    derived_evidence_flags_diagnostics: dict[str, Any],
    top_k: int,
) -> None:
    producer_statuses[contracts.VIVADO_CRITICAL_PATHS_ARTIFACT] = (
        _vivado_critical_paths_status(critical_path_export)
    )
    producer_statuses[contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT] = (
        _candidate_path_group_snapshot_status(candidate_snapshot, top_k=top_k)
    )
    producer_statuses[contracts.SELECTOR_VALIDATION_ARTIFACT] = (
        _selector_validation_status(selector_validation_export)
    )
    producer_statuses[contracts.VIVADO_PATH_GROUP_VALIDATION_ARTIFACT] = (
        _vivado_path_group_validation_status(path_group_validation_export)
    )
    producer_statuses[contracts.GLOBAL_CONTEXT_ARTIFACT] = (
        _global_context_status(global_context_payload)
    )
    producer_statuses[contracts.RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT] = (
        _rapidwright_mapping_report_status(rapidwright_mapping_report)
    )
    producer_statuses[contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT] = (
        _rapidwright_enrichment_status(rapidwright_enrichment_report)
    )
    producer_statuses[contracts.CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT] = (
        _cross_group_context_diagnostics_status(cross_group_context_diagnostics)
    )
    producer_statuses[contracts.DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT] = (
        _derived_evidence_flags_diagnostics_status(
            derived_evidence_flags_diagnostics
        )
    )


def _runtime_measurement_smoke_payload(measurement: Any) -> dict[str, Any]:
    metrics = measurement.metrics
    fast_gate = measurement.fast_gate
    feature_snapshot = measurement.feature_snapshot.to_dict()
    llm_feature_matrix = _llm_feature_matrix_payload(measurement.feature_snapshot)
    return {
        "schema_version": "runtime_measurement_smoke_v1",
        "producer": "tools.feature_extraction.feature_extraction_benchmark",
        "feature_extraction_producer": FEATURE_EVIDENCE_PRODUCER,
        "uses_production_extractor": True,
        "measurement": {
            "benchmark_id": measurement.benchmark_id,
            "contest_clock": measurement.contest_clock,
            "checkpoint_identity": measurement.checkpoint_identity.to_dict(),
            "metrics": {
                "clock_name": metrics.clock_name,
                "period_ns": metrics.period_ns,
                "wns_ns": metrics.wns_ns,
                "fmax_mhz": metrics.fmax_mhz,
                "path_group": metrics.path_group,
            },
            "fast_gate": {
                "ok": fast_gate.ok,
                "route_ok": fast_gate.route_ok,
                "hold_ok": fast_gate.hold_ok,
                "pulse_width_ok": fast_gate.pulse_width_ok,
            },
            "critical_path_count": len(measurement.critical_paths),
            "worker_features": dict(measurement.worker_features),
            "feature_snapshot": feature_snapshot,
            "llm_feature_matrix": llm_feature_matrix,
        },
    }


def _llm_feature_matrix_payload(feature_snapshot: Any) -> dict[str, Any]:
    return {
        "global_context": build_llm_global_context(feature_snapshot),
        "candidate_path_group_snapshot": build_llm_candidate_path_group_snapshot(
            feature_snapshot
        ),
    }


def build_path_group_seed_clustering_checkpoint(
    *,
    target_clock: str | None,
    seed_pool_export: Any,
    branch_extraction_report: Any | None = None,
    anchor_resolution: Any | None = None,
    branch_clustering: Any | None = None,
    object_fallback_clustering: Any | None = None,
    generated_tcl: Any | None = None,
    tcl_resolution: Any | None = None,
    requested_group_count: int = N_GROUPS,
    max_group_width: int = MAX_GROUP_WIDTH,
    artifact_paths: Mapping[str, Any] | None = None,
    old_production_artifact_paths: Mapping[str, Any] | None = None,
    timeline_operation_names: list[str] | tuple[str, ...] = (),
) -> dict[str, Any]:
    checks: list[dict[str, str]] = []

    def check(name: str, status: str, message: str) -> None:
        if status not in {"pass", "fail", "warning", "skipped"}:
            raise FeatureExtractionBenchmarkError(
                f"invalid checkpoint status for {name}: {status}"
            )
        checks.append({"name": name, "status": status, "message": message})

    seed_payload = _checkpoint_payload(seed_pool_export)
    branch_payload = _checkpoint_optional_payload(branch_extraction_report)
    anchor_payload = _checkpoint_optional_payload(anchor_resolution)
    branch_cluster_payload = _checkpoint_optional_payload(branch_clustering)
    group_payload = _checkpoint_optional_payload(object_fallback_clustering)
    generated_tcl_payload = _checkpoint_optional_payload(generated_tcl)
    tcl_resolution_payload = _checkpoint_optional_payload(tcl_resolution)

    artifact_path_payload = _checkpoint_artifact_path_payload(artifact_paths)
    if PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_ARTIFACT in artifact_path_payload:
        artifact_path_payload[PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_ARTIFACT][
            "exists"
        ] = True
    old_artifact_payload = _checkpoint_artifact_path_payload(
        old_production_artifact_paths
    )
    old_production_artifacts_present = (
        bool(old_artifact_payload)
        and all(item["exists"] for item in old_artifact_payload.values())
    )
    if old_artifact_payload:
        check(
            "old_production_artifacts_present",
            "pass" if old_production_artifacts_present else "fail",
            "all old production exact-selector artifacts are present"
            if old_production_artifacts_present
            else "one or more old production artifacts are missing",
        )
    else:
        check(
            "old_production_artifacts_present",
            "skipped",
            "old production artifact paths were not supplied",
        )

    if seed_payload is None:
        check("seed_pool_present", "fail", "seed-pool export is missing")
        seed_paths: list[Mapping[str, Any]] = []
        seed_query: Mapping[str, Any] = {}
    else:
        check("seed_pool_present", "pass", "seed-pool export is present")
        seed_paths = _checkpoint_sequence(seed_payload.get("paths"), "paths")
        seed_query = _checkpoint_mapping(seed_payload.get("query"), "query")

    seed_ids: list[str] = []
    seed_slack_by_id: dict[str, float] = {}
    seed_rank_by_id: dict[str, int] = {}
    seed_path_ids_are_unique = True
    seed_paths_are_failing = True
    for index, seed_path in enumerate(seed_paths):
        rank = _checkpoint_int(seed_path.get("path_rank"), f"paths[{index}].path_rank")
        slack = _checkpoint_float(
            seed_path.get("slack_ns"),
            f"paths[{index}].slack_ns",
        )
        path_id = f"seed_path_{rank:04d}"
        if path_id in seed_slack_by_id:
            seed_path_ids_are_unique = False
        seed_ids.append(path_id)
        seed_slack_by_id[path_id] = slack
        seed_rank_by_id[path_id] = rank
        if slack >= 0.0:
            seed_paths_are_failing = False

    check(
        "seed_path_ids_unique",
        "pass" if seed_path_ids_are_unique else "fail",
        "seed path IDs are unique"
        if seed_path_ids_are_unique
        else "duplicate seed path IDs were derived from path ranks",
    )
    seed_pool_slack_order_preserved = _seed_pool_slack_order_preserved(seed_paths)
    check(
        "seed_pool_slack_order_preserved",
        "pass" if seed_pool_slack_order_preserved else "fail",
        "seed paths preserve rank and slack order"
        if seed_pool_slack_order_preserved
        else "seed paths are not sorted by rank/slack order",
    )
    check(
        "seed_pool_contains_only_failing_paths",
        "pass" if seed_paths_are_failing else "fail",
        "all seed paths have negative slack"
        if seed_paths_are_failing
        else "seed pool includes non-failing paths",
    )

    failing_seed_count = len(seed_paths)
    absolute_worst_seed_path_id = seed_ids[0] if seed_ids else None
    if failing_seed_count == 0:
        check(
            "empty_seed_pool_has_no_groups",
            "pass",
            "empty failing seed pool may skip branch/group/Tcl steps",
        )
        if group_payload is not None and _checkpoint_sequence(
            group_payload.get("groups"),
            "groups",
        ):
            check(
                "empty_seed_pool_generated_no_groups",
                "fail",
                "empty seed pool unexpectedly produced generated groups",
            )
        else:
            check(
                "empty_seed_pool_generated_no_groups",
                "pass",
                "empty seed pool produced no generated groups",
            )
    else:
        check(
            "non_empty_seed_pool",
            "pass",
            f"seed pool contains {failing_seed_count} failing seed paths",
        )

    groups = (
        []
        if group_payload is None
        else _checkpoint_sequence(group_payload.get("groups"), "groups")
    )
    generated_group_count = (
        _checkpoint_int(group_payload.get("generated_groups"), "generated_groups")
        if group_payload is not None and "generated_groups" in group_payload
        else len(groups)
    )
    final_requested_group_count = requested_group_count
    group_payload_requested_count = (
        _checkpoint_int(group_payload.get("requested_groups"), "requested_groups")
        if group_payload is not None and "requested_groups" in group_payload
        else requested_group_count
    )
    check(
        "path_group_requested_count_matches_checkpoint",
        "pass" if group_payload_requested_count == final_requested_group_count else "fail",
        "path-group artifact requested count matches checkpoint cap"
        if group_payload_requested_count == final_requested_group_count
        else (
            "path-group artifact requested count "
            f"{group_payload_requested_count} does not match checkpoint cap "
            f"{final_requested_group_count}"
        ),
    )
    if failing_seed_count > 0:
        check(
            "path_group_artifact_present",
            "pass" if group_payload is not None else "fail",
            "object-fallback path-group artifact is present"
            if group_payload is not None
            else "object-fallback path-group artifact is missing",
        )
        check(
            "generated_group_count_nonzero",
            "pass" if generated_group_count > 0 else "fail",
            "non-empty seed pool produced generated groups"
            if generated_group_count > 0
            else "non-empty seed pool produced no generated groups",
        )
    check(
        "generated_group_count_within_requested",
        "pass" if generated_group_count <= final_requested_group_count else "fail",
        "generated group count is within requested group count"
        if generated_group_count <= final_requested_group_count
        else "generated group count exceeds requested group count",
    )

    pg_auto_0 = _checkpoint_group_by_name(groups, "PG_AUTO_0")
    pg_auto_0_contains_absolute_worst = bool(
        pg_auto_0
        and absolute_worst_seed_path_id
        and absolute_worst_seed_path_id
        in _checkpoint_string_list(pg_auto_0.get("covered_seed_path_ids"))
    )
    if failing_seed_count > 0:
        check(
            "pg_auto_0_exists",
            "pass" if pg_auto_0 is not None else "fail",
            "PG_AUTO_0 exists" if pg_auto_0 is not None else "PG_AUTO_0 is missing",
        )
        check(
            "pg_auto_0_contains_absolute_worst",
            "pass" if pg_auto_0_contains_absolute_worst else "fail",
            "PG_AUTO_0 contains the absolute worst seed path"
            if pg_auto_0_contains_absolute_worst
            else "PG_AUTO_0 does not cover the absolute worst seed path",
        )
    else:
        check(
            "pg_auto_0_contains_absolute_worst",
            "skipped",
            "empty seed pool has no absolute worst seed path",
        )

    group_check_summary = _checkpoint_validate_groups(
        groups=groups,
        seed_ids=set(seed_ids),
        seed_slack_by_id=seed_slack_by_id,
        requested_group_count=final_requested_group_count,
        max_group_width=max_group_width,
        generated_tcl_payload=generated_tcl_payload,
        tcl_resolution_payload=tcl_resolution_payload,
        check=check,
    )

    branch_status_counts: dict[str, int] = {}
    branch_unresolved_reason_counts: dict[str, int] = {}
    branch_segment_count = 0
    if failing_seed_count > 0:
        if branch_payload is None:
            check(
                "branch_extraction_present",
                "fail",
                "branch extraction report is missing for non-empty seed pool",
            )
        else:
            check(
                "branch_extraction_present",
                "pass",
                "branch extraction report is present",
            )
            branch_segment_count, branch_status_counts, branch_unresolved_reason_counts = (
                _checkpoint_branch_status_summary(branch_payload, check)
            )
            check(
                "branch_extraction_attempted_segments",
                "pass" if branch_segment_count > 0 else "fail",
                "branch extraction attempted timing segments"
                if branch_segment_count > 0
                else "non-empty seed pool had zero branch extraction attempts",
            )
            if branch_segment_count > 0 and branch_status_counts.get(
                BRANCH_STATUS_RESOLVED,
                0,
            ) == 0:
                check(
                    "branch_extraction_has_resolved_segment",
                    "warning",
                    "all branch segments were unresolved but carried specific reasons",
                )
            elif branch_segment_count > 0:
                check(
                    "branch_extraction_has_resolved_segment",
                    "pass",
                    "branch extraction resolved at least one segment",
                )
        check(
            "anchor_resolution_present",
            "pass" if anchor_payload is not None else "fail",
            "anchor resolution artifact is present"
            if anchor_payload is not None
            else "anchor resolution artifact is missing",
        )
        check(
            "generated_tcl_present",
            "pass" if generated_tcl_payload is not None else "fail",
            "generated Tcl artifact is present"
            if generated_tcl_payload is not None
            else "generated Tcl artifact is missing",
        )
        check(
            "tcl_resolution_present",
            "pass" if tcl_resolution_payload is not None else "fail",
            "Tcl cheap-resolution artifact is present"
            if tcl_resolution_payload is not None
            else "Tcl cheap-resolution artifact is missing",
        )

    anchor_candidate_count = _checkpoint_int(
        anchor_payload.get("anchor_count"),
        "anchor_count",
        default=0,
    ) if anchor_payload is not None else 0
    resolved_emit_through_count = _checkpoint_int(
        anchor_payload.get("resolved_emit_through_count"),
        "resolved_emit_through_count",
        default=0,
    ) if anchor_payload is not None else 0
    generated_tcl_group_count = _checkpoint_int(
        generated_tcl_payload.get("group_count"),
        "generated_tcl.group_count",
        default=0,
    ) if generated_tcl_payload is not None else 0
    tcl_resolution_status = (
        str(tcl_resolution_payload.get("status"))
        if tcl_resolution_payload is not None
        else None
    )

    checks_failed = any(item["status"] == "fail" for item in checks)
    status = (
        "failed"
        if checks_failed
        else "no_failing_seed_paths"
        if failing_seed_count == 0
        else "ok"
    )
    payload = {
        "schema_version": PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_SCHEMA,
        "status": status,
        "source": PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_SOURCE,
        "target_clock_or_group": (
            target_clock or seed_payload.get("target_clock")
            if seed_payload
            else target_clock
        ),
        "requested_group_count": final_requested_group_count,
        "generated_group_count": generated_group_count,
        "seed_pool_size": _checkpoint_int(
            seed_query.get("max_paths_requested"),
            "query.max_paths_requested",
            default=PATH_GROUP_SEED_POOL_SIZE_DEFAULT,
        ),
        "seed_pool_nworst": _checkpoint_int(
            seed_query.get("nworst_requested"),
            "query.nworst_requested",
            default=PATH_GROUP_SEED_POOL_NWORST_DEFAULT,
        ),
        "failing_seed_count": failing_seed_count,
        "seed_pool_slack_order_preserved": seed_pool_slack_order_preserved,
        "absolute_worst_seed_path_id": absolute_worst_seed_path_id,
        "pg_auto_0_contains_absolute_worst": pg_auto_0_contains_absolute_worst,
        "branch_extraction_segment_count": branch_segment_count,
        "branch_status_counts": branch_status_counts,
        "branch_unresolved_reason_counts": branch_unresolved_reason_counts,
        "anchor_candidate_count": anchor_candidate_count,
        "resolved_emit_through_count": resolved_emit_through_count,
        "clustered_group_count": group_check_summary["clustered_group_count"],
        "exact_seed_boundary_group_count": group_check_summary[
            "exact_seed_boundary_group_count"
        ],
        "object_fallback_group_count": group_check_summary[
            "object_fallback_group_count"
        ],
        "covered_seed_path_count": group_check_summary["covered_seed_path_count"],
        "seed_pool_covered_by_generated_groups": _checkpoint_int(
            group_payload.get("seed_pool_covered_by_generated_groups"),
            "seed_pool_covered_by_generated_groups",
            default=group_check_summary["covered_seed_path_count"],
        ) if group_payload is not None else 0,
        "max_group_width": max_group_width,
        "max_observed_group_width": group_check_summary["max_observed_group_width"],
        "generated_tcl_group_count": generated_tcl_group_count,
        "tcl_resolution_status": tcl_resolution_status,
        "old_production_artifacts_present": old_production_artifacts_present,
        "old_production_artifacts": old_artifact_payload,
        "timeline_operation_names": [
            name for name in timeline_operation_names if isinstance(name, str)
        ],
        "checks": checks,
        "artifact_paths": artifact_path_payload,
        "branch_clustering_schema": (
            None
            if branch_cluster_payload is None
            else branch_cluster_payload.get("schema_version")
        ),
    }
    return _json_safe(payload)


def _checkpoint_validate_groups(
    *,
    groups: list[Mapping[str, Any]],
    seed_ids: set[str],
    seed_slack_by_id: Mapping[str, float],
    requested_group_count: int,
    max_group_width: int,
    generated_tcl_payload: Mapping[str, Any] | None,
    tcl_resolution_payload: Mapping[str, Any] | None,
    check: Any,
) -> dict[str, int]:
    covered_seed_ids: set[str] = set()
    clustered_group_count = 0
    exact_group_count = 0
    object_fallback_group_count = 0
    max_observed_width = 0
    duplicate_keys: set[str] = set()
    duplicate_found = False
    generated_tcl_by_name = _checkpoint_named_records(generated_tcl_payload)
    tcl_resolution_by_name = _checkpoint_named_records(tcl_resolution_payload)

    if len(groups) > requested_group_count:
        check(
            "group_count_lte_requested",
            "fail",
            "generated groups exceed requested group count",
        )
    else:
        check(
            "group_count_lte_requested",
            "pass",
            "generated groups do not exceed requested group count",
        )

    for index, group in enumerate(groups):
        group_name = _checkpoint_string(group.get("group_name"), f"groups[{index}].group_name")
        group_kind = _checkpoint_string(group.get("group_kind"), f"groups[{index}].group_kind")
        covered_ids = _checkpoint_string_list(group.get("covered_seed_path_ids"))
        covered_seed_ids.update(covered_ids)
        from_set = _checkpoint_string_list(group.get("from_set"))
        to_set = _checkpoint_string_list(group.get("to_set"))
        group_width = _checkpoint_int(group.get("group_width"), "group_width", default=-1)
        max_observed_width = max(max_observed_width, group_width)
        seed_path_id = _checkpoint_string(group.get("seed_path_id"), "seed_path_id")
        emit_through = group.get("emit_through")
        no_through_fallback = bool(group.get("no_through_fallback"))
        evidence_source = group.get("evidence_source")

        if group_kind == GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER:
            clustered_group_count += 1
        elif group_kind == GROUP_KIND_EXACT_SEED_BOUNDARY:
            exact_group_count += 1
        if evidence_source == LOW_AMBIGUITY_VIVADO_OBJECT_FALLBACK_SOURCE:
            object_fallback_group_count += 1

        check(
            f"{group_name}_covered_paths_are_seed_paths",
            "pass" if set(covered_ids) <= seed_ids else "fail",
            "all covered paths belong to the failing seed pool"
            if set(covered_ids) <= seed_ids
            else "group covers a path outside the failing seed pool",
        )
        non_failing_covered = [
            path_id
            for path_id in covered_ids
            if seed_slack_by_id.get(path_id, -1.0) >= 0.0
        ]
        check(
            f"{group_name}_covered_paths_are_failing",
            "pass" if not non_failing_covered else "fail",
            "all covered seed paths are failing"
            if not non_failing_covered
            else "group covers non-failing seed path(s): "
            + ", ".join(non_failing_covered),
        )
        check(
            f"{group_name}_includes_seed_path",
            "pass" if seed_path_id in covered_ids else "fail",
            "group includes its seed path"
            if seed_path_id in covered_ids
            else "group does not include its seed path",
        )
        check(
            f"{group_name}_non_empty_boundaries",
            "pass" if from_set and to_set else "fail",
            "from_set and to_set are non-empty"
            if from_set and to_set
            else "from_set or to_set is empty",
        )
        check(
            f"{group_name}_width_matches_boundaries",
            "pass" if group_width == len(from_set) * len(to_set) else "fail",
            "group_width matches from/to set sizes"
            if group_width == len(from_set) * len(to_set)
            else "group_width does not match from/to set sizes",
        )
        check(
            f"{group_name}_width_within_cap",
            "pass" if group_width <= max_group_width else "fail",
            "group_width is within max_group_width"
            if group_width <= max_group_width
            else "group_width exceeds max_group_width",
        )
        if group_kind == GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER:
            check(
                f"{group_name}_clustered_group_has_emit_through",
                "pass" if isinstance(emit_through, Mapping) and emit_through else "fail",
                "clustered group has emit_through"
                if isinstance(emit_through, Mapping) and emit_through
                else "clustered group is missing emit_through",
            )
        if group_kind == GROUP_KIND_EXACT_SEED_BOUNDARY:
            check(
                f"{group_name}_exact_fallback_shape",
                "pass"
                if no_through_fallback and emit_through is None and len(covered_ids) == 1
                else "fail",
                "exact fallback is marked and covers exactly one seed path"
                if no_through_fallback and emit_through is None and len(covered_ids) == 1
                else "exact fallback has through metadata or covers multiple paths",
            )

        if evidence_source == LOW_AMBIGUITY_VIVADO_OBJECT_FALLBACK_SOURCE:
            covered_paths = _checkpoint_sequence(
                group.get("covered_seed_paths"),
                "covered_seed_paths",
            )
            fallback_admission_ok = all(
                path.get("admission_reason")
                in {
                    "seed_anchor",
                    ADMISSION_REASON_LOW_AMBIGUITY_VIVADO_OBJECT_OVERLAP,
                }
                and path.get("branch_overlap_status")
                in {
                    "seed",
                    BRANCH_OVERLAP_STATUS_LOW_AMBIGUITY_VIVADO_OBJECT,
                }
                for path in covered_paths
                if isinstance(path, Mapping)
            )
            check(
                f"{group_name}_object_fallback_marked",
                "pass" if fallback_admission_ok else "fail",
                "object fallback admissions are marked as low-ambiguity evidence"
                if fallback_admission_ok
                else "object fallback reused proven branch-overlap evidence labels",
            )

        duplicate_key = _checkpoint_duplicate_group_key(group)
        if duplicate_key in duplicate_keys:
            duplicate_found = True
        duplicate_keys.add(duplicate_key)

        tcl_group = generated_tcl_by_name.get(group_name)
        generated_text = (
            tcl_group.get("generated_tcl_text")
            if isinstance(tcl_group, Mapping)
            else None
        )
        check(
            f"{group_name}_generated_tcl_exists",
            "pass" if isinstance(generated_text, str) and generated_text.strip() else "fail",
            "generated Tcl exists for group"
            if isinstance(generated_text, str) and generated_text.strip()
            else "generated Tcl is missing for group",
        )
        if group_kind == GROUP_KIND_EXACT_SEED_BOUNDARY and isinstance(
            generated_text,
            str,
        ):
            check(
                f"{group_name}_exact_fallback_tcl_has_no_through",
                "pass" if "-through" not in generated_text else "fail",
                "exact fallback generated Tcl omits -through"
                if "-through" not in generated_text
                else "exact fallback generated Tcl contains -through",
            )

        resolution_record = tcl_resolution_by_name.get(group_name)
        resolution_ok = (
            isinstance(resolution_record, Mapping)
            and resolution_record.get("status") == "ok"
        )
        from_count = _checkpoint_int(
            resolution_record.get("from_count") if isinstance(resolution_record, Mapping) else None,
            "from_count",
            default=0,
        )
        to_count = _checkpoint_int(
            resolution_record.get("to_count") if isinstance(resolution_record, Mapping) else None,
            "to_count",
            default=0,
        )
        through_count = _checkpoint_int(
            resolution_record.get("through_count") if isinstance(resolution_record, Mapping) else None,
            "through_count",
            default=0,
        )
        check(
            f"{group_name}_cheap_resolution_from_to_nonempty",
            "pass" if resolution_ok and from_count > 0 and to_count > 0 else "fail",
            "cheap resolution reported non-empty FROM and TO"
            if resolution_ok and from_count > 0 and to_count > 0
            else "cheap resolution did not prove non-empty FROM and TO",
        )
        if group_kind == GROUP_KIND_CRITICAL_PATH_BRANCH_CLUSTER:
            check(
                f"{group_name}_cheap_resolution_through_nonempty",
                "pass" if resolution_ok and through_count > 0 else "fail",
                "cheap resolution reported non-empty THROUGH"
                if resolution_ok and through_count > 0
                else "cheap resolution did not prove non-empty THROUGH",
            )

    check(
        "duplicate_predicates_absent",
        "pass" if not duplicate_found else "fail",
        "no exact duplicate path-group predicates were found"
        if not duplicate_found
        else "exact duplicate path-group predicate detected",
    )
    if generated_tcl_payload is not None:
        check(
            "generated_tcl_group_count_matches_groups",
            "pass" if len(generated_tcl_by_name) == len(groups) else "fail",
            "generated Tcl group count matches generated group count"
            if len(generated_tcl_by_name) == len(groups)
            else "generated Tcl group count does not match generated groups",
        )
    if tcl_resolution_payload is not None:
        check(
            "tcl_resolution_group_count_matches_groups",
            "pass" if len(tcl_resolution_by_name) == len(groups) else "fail",
            "Tcl resolution group count matches generated group count"
            if len(tcl_resolution_by_name) == len(groups)
            else "Tcl resolution group count does not match generated groups",
        )

    return {
        "clustered_group_count": clustered_group_count,
        "exact_seed_boundary_group_count": exact_group_count,
        "object_fallback_group_count": object_fallback_group_count,
        "covered_seed_path_count": len(covered_seed_ids),
        "max_observed_group_width": max_observed_width,
    }


def _checkpoint_branch_status_summary(
    branch_payload: Mapping[str, Any],
    check: Any,
) -> tuple[int, dict[str, int], dict[str, int]]:
    requested_count = _checkpoint_int(
        branch_payload.get("requested_segment_count"),
        "requested_segment_count",
        default=0,
    )
    segments = _checkpoint_sequence(branch_payload.get("segments"), "segments")
    status_counts: dict[str, int] = {}
    reason_counts: dict[str, int] = {}
    status_reason_ok = True
    for index, segment in enumerate(segments):
        status = segment.get("branch_status")
        if status == BRANCH_STATUS_RESOLVED:
            status_counts[BRANCH_STATUS_RESOLVED] = (
                status_counts.get(BRANCH_STATUS_RESOLVED, 0) + 1
            )
            continue
        if status == BRANCH_STATUS_UNRESOLVED:
            status_counts[BRANCH_STATUS_UNRESOLVED] = (
                status_counts.get(BRANCH_STATUS_UNRESOLVED, 0) + 1
            )
            reason = segment.get("unresolved_reason")
            if not isinstance(reason, str) or reason not in ALLOWED_UNRESOLVED_REASONS:
                status_reason_ok = False
            else:
                reason_counts[reason] = reason_counts.get(reason, 0) + 1
            continue
        status_reason_ok = False
    check(
        "branch_segments_have_status_or_reason",
        "pass" if status_reason_ok and len(segments) == requested_count else "fail",
        "every branch segment is resolved or has a specific unresolved reason"
        if status_reason_ok and len(segments) == requested_count
        else "branch segment status/reason data is malformed or incomplete",
    )
    return requested_count, status_counts, reason_counts


def _checkpoint_payload(value: Any) -> Mapping[str, Any] | None:
    if value is None:
        return None
    if hasattr(value, "to_dict") and callable(value.to_dict):
        value = value.to_dict()
    if not isinstance(value, Mapping):
        raise FeatureExtractionBenchmarkError("checkpoint input must be an object")
    return value


def _checkpoint_optional_payload(value: Any) -> Mapping[str, Any] | None:
    return _checkpoint_payload(value) if value is not None else None


def _checkpoint_mapping(value: Any, field: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise FeatureExtractionBenchmarkError(f"{field} must be an object")
    return value


def _checkpoint_sequence(value: Any, field: str) -> list[Mapping[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, Mapping)]


def _checkpoint_string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        return ""
    return value.strip()


def _checkpoint_string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


def _checkpoint_int(value: Any, field: str, *, default: int | None = None) -> int:
    if value is None and default is not None:
        return default
    if isinstance(value, bool):
        raise FeatureExtractionBenchmarkError(f"{field} must be an integer")
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise FeatureExtractionBenchmarkError(f"{field} must be an integer") from exc


def _checkpoint_float(value: Any, field: str) -> float:
    if isinstance(value, bool):
        raise FeatureExtractionBenchmarkError(f"{field} must be a number")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise FeatureExtractionBenchmarkError(f"{field} must be a number") from exc
    if not math.isfinite(result):
        raise FeatureExtractionBenchmarkError(f"{field} must be finite")
    return result


def _seed_pool_slack_order_preserved(seed_paths: list[Mapping[str, Any]]) -> bool:
    previous_rank: int | None = None
    previous_slack: float | None = None
    for index, seed_path in enumerate(seed_paths):
        rank = _checkpoint_int(seed_path.get("path_rank"), f"paths[{index}].path_rank")
        slack = _checkpoint_float(seed_path.get("slack_ns"), f"paths[{index}].slack_ns")
        if previous_rank is not None and rank <= previous_rank:
            return False
        if previous_slack is not None and slack < previous_slack:
            return False
        previous_rank = rank
        previous_slack = slack
    return True


def _checkpoint_group_by_name(
    groups: list[Mapping[str, Any]],
    group_name: str,
) -> Mapping[str, Any] | None:
    return next(
        (
            group
            for group in groups
            if isinstance(group.get("group_name"), str)
            and group.get("group_name") == group_name
        ),
        None,
    )


def _checkpoint_named_records(
    payload: Mapping[str, Any] | None,
) -> dict[str, Mapping[str, Any]]:
    if payload is None:
        return {}
    records = _checkpoint_sequence(payload.get("groups"), "groups")
    result: dict[str, Mapping[str, Any]] = {}
    for record in records:
        group_name = record.get("group_name")
        if isinstance(group_name, str) and group_name:
            result[group_name] = record
    return result


def _checkpoint_duplicate_group_key(group: Mapping[str, Any]) -> str:
    emit_through = group.get("emit_through")
    emit_kind = None
    emit_name = None
    if isinstance(emit_through, Mapping):
        emit_kind = emit_through.get("object_kind")
        emit_name = emit_through.get("object_name")
    return json.dumps(
        {
            "group_kind": group.get("group_kind"),
            "seed_startpoint": group.get("seed_startpoint"),
            "seed_endpoint": group.get("seed_endpoint"),
            "covered_seed_path_ids": sorted(
                _checkpoint_string_list(group.get("covered_seed_path_ids"))
            ),
            "from_set": sorted(_checkpoint_string_list(group.get("from_set"))),
            "to_set": sorted(_checkpoint_string_list(group.get("to_set"))),
            "emit_through_object_kind": emit_kind,
            "emit_through_object_name": emit_name,
            "no_through_fallback": bool(group.get("no_through_fallback")),
        },
        sort_keys=True,
        separators=(",", ":"),
    )


def _checkpoint_artifact_path_payload(
    artifact_paths: Mapping[str, Any] | None,
) -> dict[str, dict[str, Any]]:
    if not artifact_paths:
        return {}
    result: dict[str, dict[str, Any]] = {}
    for name, value in artifact_paths.items():
        if value is None:
            result[str(name)] = {"path": None, "exists": False}
            continue
        if isinstance(value, bool):
            result[str(name)] = {"path": None, "exists": value}
            continue
        path = Path(value)
        result[str(name)] = {"path": str(path), "exists": path.exists()}
    return result


def _exercise_route_pressure_cache_smoke(
    *,
    rw_worker: RwWorkerClient,
    checkpoint_identity: Any,
    candidate_snapshot: dict[str, Any],
    critical_path_export: VivadoCriticalPathExport,
    extraction_config: FeatureEvidenceExtractionConfig,
    high_fanout_min: int,
    global_context_payload: dict[str, Any],
    artifact_path: Path,
) -> dict[str, Any]:
    requests: list[dict[str, Any]] = []
    first_regions: list[Any] | None = None
    for request_index in range(1, 3):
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
            rw_max_route_pressure_regions=(
                extraction_config.rw_max_route_pressure_regions
            ),
            rw_max_overlap_regions_per_group=(
                extraction_config.rw_max_overlap_regions_per_group
            ),
            rw_clb_headroom_expansion_tiles=(
                extraction_config.rw_clb_headroom_expansion_tiles
            ),
        )
        report = dict(response.result)
        pressure_summary = report.get("rapidwright_routing_pressure_summary")
        if not isinstance(pressure_summary, dict):
            raise FeatureExtractionBenchmarkError(
                "route pressure cache smoke missing rapidwright_routing_pressure_summary"
            )
        regions = pressure_summary.get("top_pressure_regions", [])
        if not isinstance(regions, list):
            raise FeatureExtractionBenchmarkError(
                "route pressure cache smoke top_pressure_regions must be a list"
            )
        if first_regions is None:
            first_regions = regions
        elif regions != first_regions:
            raise FeatureExtractionBenchmarkError(
                "route pressure cache smoke pressure regions changed between requests"
            )
        if pressure_summary.get("cache_status") != "hit":
            raise FeatureExtractionBenchmarkError(
                "route pressure cache smoke did not observe cache hit on request "
                f"{request_index}: {pressure_summary.get('cache_status')!r}"
            )
        if pressure_summary.get("cache_reused") is not True:
            raise FeatureExtractionBenchmarkError(
                "route pressure cache smoke cache_reused was not true"
            )
        requests.append(
            {
                "request_index": request_index,
                "cache_status": pressure_summary.get("cache_status"),
                "cache_lookup_status": pressure_summary.get("cache_lookup_status"),
                "cache_reused": pressure_summary.get("cache_reused"),
                "computed": pressure_summary.get("computed"),
                "scope": pressure_summary.get("scope"),
                "route_pressure_mode": pressure_summary.get("route_pressure_mode"),
                "top_pressure_region_count": len(regions),
                "top_pressure_region_ids": [
                    region.get("region_id")
                    for region in regions
                    if isinstance(region, Mapping)
                ],
                "top_pressure_region_digest": hashlib.sha256(
                    json.dumps(
                        regions,
                        sort_keys=True,
                        separators=(",", ":"),
                    ).encode("utf-8")
                ).hexdigest(),
                "total_nets_visited": pressure_summary.get("total_nets_visited"),
                "routed_pips_considered": pressure_summary.get(
                    "routed_pips_considered"
                ),
                "cache_key": pressure_summary.get("cache_key"),
            }
        )
    payload = {
        "schema_version": "route_pressure_cache_smoke_v1",
        "status": "ok",
        "source": "production RapidWright enrich_candidate_path_groups",
        "request_count": len(requests),
        "cache_hit_count": sum(1 for item in requests if item["cache_status"] == "hit"),
        "cache_miss_count": sum(
            1 for item in requests if item["cache_lookup_status"] == "miss"
        ),
        "computed_count": sum(1 for item in requests if item["cache_status"] == "computed"),
        "requests": requests,
    }
    write_json_atomic(artifact_path, payload)
    return payload


def _exercise_physopt_integration_smoke(
    *,
    action_id: str,
    measurement: Any,
    vivado: VivadoSession,
    rw_worker: RwWorkerClient,
    manager: CheckpointManager,
    config: AgentConfig,
    extraction_config: FeatureEvidenceExtractionConfig,
    dcp_path: Path,
    artifacts_dir: Path,
    provenance_checkpoint: Any,
    physopt_artifact_path: Path,
    post_feature_artifact_path: Path,
    critical_path_count: int,
) -> dict[str, Any]:
    feature_snapshot = measurement.feature_snapshot.to_dict()
    candidate_snapshot = feature_snapshot.get("candidate_path_group_snapshot")
    if not isinstance(candidate_snapshot, dict):
        raise FeatureExtractionBenchmarkError(
            "Physopt smoke could not find candidate_path_group_snapshot"
        )
    target_id = candidate_snapshot.get("current_most_critical_group_id")
    groups = candidate_snapshot.get("candidate_path_groups")
    if not isinstance(target_id, str) or not target_id:
        raise FeatureExtractionBenchmarkError(
            "Physopt smoke could not find current_most_critical_group_id"
        )
    if not isinstance(groups, list) or not any(
        isinstance(group, dict) and group.get("candidate_group_id") == target_id
        for group in groups
    ):
        raise FeatureExtractionBenchmarkError(
            "Physopt smoke target group is not emitted in candidate_path_groups"
        )

    registry = build_default_action_registry()
    action = registry.get_action(action_id)
    action_params = {"target_path_group_ids": [target_id]}
    registry.validate_params(action_id, action_params)
    prepared = action.prepare(
        params=action_params,
        rationale="feature_extraction_benchmark_physopt_smoke",
        source="feature_extraction_benchmark",
    )
    iteration = 1
    candidate_path = manager.scratch_path(iteration).resolve()
    candidate_path.parent.mkdir(parents=True, exist_ok=True)
    action_artifact_dir = artifacts_dir / "physopt_integration"
    execution = action.execute(
        ActionExecutionRequest(
            context=SimpleNamespace(contest_clock=config.contest_clock),
            prepared=prepared,
            iteration_index=iteration,
            measurement_before=measurement,
            candidate_path=candidate_path,
            vivado_session=vivado,
            rw_worker=rw_worker,
            critical_paths=measurement.critical_paths,
            policy_thresholds=config.policy,
            source_checkpoint_identity=provenance_checkpoint,
            artifact_dir=action_artifact_dir,
        )
    )
    if execution.provenance is None:
        raise FeatureExtractionBenchmarkError(
            "Physopt smoke did not produce recipe provenance"
        )
    provenance_path = action_artifact_dir / "recipe_provenance.json"
    action_artifact_dir.mkdir(parents=True, exist_ok=True)
    validate_recipe_provenance(execution.provenance)
    write_json_atomic(provenance_path, execution.provenance.to_dict())
    scratch_written = bool(execution.candidate_path and execution.candidate_path.exists())
    if not execution.mutated:
        payload = {
            "schema_version": "physopt_integration_smoke_v1",
            "status": "failed",
            "action_id": action_id,
            "target_path_group_ids": [target_id],
            "execution": execution.to_json_dict(),
            "recipe_provenance_path": str(provenance_path),
            "scratch_candidate_dcp_written_before_promotion": scratch_written,
        }
        write_json_atomic(physopt_artifact_path, payload)
        raise FeatureExtractionBenchmarkError(
            f"Physopt smoke action did not mutate a scratch checkpoint: {execution.failure_reason}"
        )

    equivalence_mode = prepared.spec.equivalence_mode
    if not isinstance(equivalence_mode, EquivalenceMode):
        equivalence_mode = EquivalenceMode(str(equivalence_mode))
    gate_result = run_promotion_gate(
        request=PromotionGateRequest(
            candidate_id=str(execution.provenance.candidate_id),
            iteration=iteration,
            action_id=execution.action_id,
            action_params=execution.action_params,
            equivalence_mode=equivalence_mode,
            contest_clock=config.contest_clock,
            current_best_checkpoint=manager.official_output,
            current_best_metrics=measurement.metrics,
            scratch_checkpoint=execution.candidate_path or candidate_path,
            equivalence_artifact_dir=action_artifact_dir / "equivalence",
            fast_gate_evidence=execution.evidence.get("fast_gate_evidence"),
            certificate_path=provenance_path,
            previous_attempt_basis=execution.provenance.scope_data,
        ),
        vivado_session=vivado,
        checkpoint_manager=manager,
        rw_worker=rw_worker,
        official_fingerprint_cache=OfficialLogicalFingerprintCache(),
    )
    previous_attempt_record = gate_result.candidate_result.previous_attempt_record
    if previous_attempt_record is None:
        raise FeatureExtractionBenchmarkError(
            "Physopt smoke promotion result did not expose previous_attempt_record"
        )
    post_identity = fingerprint_checkpoint(manager.official_output)
    post_measurement = measure_current_best(
        vivado_session=vivado,
        rw_worker=rw_worker,
        checkpoint_identity=post_identity,
        benchmark_id=dcp_path.stem,
        contest_clock=config.contest_clock,
        feature_extraction=config.feature_extraction,
        thresholds=config.policy,
        critical_path_count=critical_path_count,
        vivado_congestion_report_path=(
            artifacts_dir / "post_physopt_vivado_congestion_report.txt"
        ),
        feature_evidence_config=extraction_config,
        previous_attempts=(previous_attempt_record,),
    )
    post_feature_snapshot = post_measurement.feature_snapshot.to_dict()
    post_previous_attempts = (
        post_feature_snapshot.get("global_context", {}).get("previous_attempts", [])
        if isinstance(post_feature_snapshot.get("global_context"), dict)
        else []
    )
    post_payload = {
        "schema_version": "post_physopt_feature_extraction_smoke_v1",
        "checkpoint_identity": post_measurement.checkpoint_identity.to_dict(),
        "feature_snapshot": post_feature_snapshot,
        "previous_attempts": post_previous_attempts,
    }
    write_json_atomic(post_feature_artifact_path, post_payload)
    scope_data = (
        execution.provenance.scope_data
        if isinstance(execution.provenance.scope_data, dict)
        else dict(execution.provenance.scope_data)
    )
    payload = {
        "schema_version": "physopt_integration_smoke_v1",
        "status": "succeeded",
        "action_id": action_id,
        "selected_current_most_critical_group_id": target_id,
        "target_path_group_ids": [target_id],
        "prepared_action": prepared.to_json_dict(),
        "execution": execution.to_json_dict(),
        "recipe_provenance_path": str(provenance_path),
        "scratch_candidate_dcp_path": (
            None if execution.candidate_path is None else str(execution.candidate_path)
        ),
        "scratch_candidate_dcp_written_before_promotion": scratch_written,
        "promotion_result": gate_result.candidate_result.to_dict(),
        "equivalence_result": (
            None
            if gate_result.equivalence_result is None
            else gate_result.equivalence_result.to_dict()
        ),
        "previous_attempt_record": previous_attempt_record,
        "post_feature_extraction_artifact": str(post_feature_artifact_path),
        "next_snapshot_previous_attempts": post_previous_attempts,
        "physopt_command": scope_data.get("physopt_command"),
        "group_path_commands": scope_data.get("group_path_commands"),
        "report_artifacts": _physopt_report_artifact_status(scope_data.get("reports")),
    }
    write_json_atomic(physopt_artifact_path, payload)
    return payload


def _physopt_report_artifact_status(reports: object) -> dict[str, Any]:
    if not isinstance(reports, dict):
        return {"status": "missing", "reports": {}}
    flat_paths: dict[str, str] = {}
    for key in ("global_timing_before", "global_timing_after", "report_phys_opt"):
        value = reports.get(key)
        if isinstance(value, str):
            flat_paths[key] = value
    local = reports.get("local_timing")
    if isinstance(local, dict):
        for group_id, by_label in local.items():
            if not isinstance(group_id, str) or not isinstance(by_label, dict):
                continue
            for label, path in by_label.items():
                if isinstance(label, str) and isinstance(path, str):
                    flat_paths[f"local_timing.{group_id}.{label}"] = path
    return {
        "status": "present",
        "reports": {
            key: {
                "path": path,
                "exists": Path(path).exists(),
            }
            for key, path in sorted(flat_paths.items())
        },
    }


def _write_initial_artifacts(
    artifact_paths: dict[str, Path],
    producer_statuses: dict[str, dict[str, Any]],
) -> None:
    write_json_atomic(
        artifact_paths[contracts.SCHEMA_CONTRACTS_ARTIFACT],
        _schema_contracts_payload(),
    )
    for artifact_name, status_payload in producer_statuses.items():
        write_json_atomic(artifact_paths[artifact_name], status_payload)


def _schema_contracts_payload() -> dict[str, Any]:
    return {
        "schema_version": "feature_extraction_schema_contracts_v1",
        "producer": "tools.feature_extraction.feature_extraction_benchmark",
        "contracts": contracts.schema_contracts_summary(),
        "schema_files": _schema_file_info(),
    }


def _schema_file_info() -> dict[str, dict[str, Any]]:
    schema_names = {
        "candidate_path_selector": "candidate_path_selector.schema.json",
        "candidate_path_group_snapshot": "candidate_path_group_snapshot.schema.json",
        "global_context": "global_context.schema.json",
        "previous_attempt_record": "previous_attempt_record.schema.json",
    }
    result: dict[str, dict[str, Any]] = {}
    for contract_name, filename in schema_names.items():
        path = REPO_ROOT / "schemas" / filename
        if not path.is_file():
            raise FileNotFoundError(f"Prompt 0 schema file is missing: {path}")
        result[contract_name] = {
            "path": str(path),
            "sha256": _file_sha256(path),
            "byte_count": path.stat().st_size,
        }
    return result


def _verify_prompt0_contracts() -> None:
    required_artifacts = {
        contracts.SCHEMA_CONTRACTS_ARTIFACT,
        contracts.VIVADO_CRITICAL_PATHS_ARTIFACT,
        contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT,
        contracts.SELECTOR_VALIDATION_ARTIFACT,
        contracts.VIVADO_PATH_GROUP_VALIDATION_ARTIFACT,
        contracts.GLOBAL_CONTEXT_ARTIFACT,
        contracts.RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT,
        contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT,
        contracts.CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT,
        contracts.DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT,
        contracts.FINAL_FEATURE_MATRIX_ARTIFACT,
        contracts.FINAL_FEATURE_EXTRACTION_ARTIFACT,
    }
    if set(contracts.FEATURE_EXTRACTION_ARTIFACT_FILENAMES) != required_artifacts:
        raise FeatureExtractionBenchmarkError(
            "Prompt 0 artifact filename constants are incomplete or inconsistent"
        )
    _schema_file_info()


def _producer_statuses() -> dict[str, dict[str, Any]]:
    return {
        contracts.VIVADO_PATH_GROUP_VALIDATION_ARTIFACT: _pending_artifact(
            artifact_name=contracts.VIVADO_PATH_GROUP_VALIDATION_ARTIFACT,
            schema_or_contract_version=VIVADO_PATH_GROUP_VALIDATION_SCHEMA,
            producer="fpl26_agent.features.vivado_path_groups",
            reason="Vivado generated path-group validation has not run yet for this case.",
        ),
        contracts.GLOBAL_CONTEXT_ARTIFACT: _pending_artifact(
            artifact_name=contracts.GLOBAL_CONTEXT_ARTIFACT,
            schema_or_contract_version=contracts.GLOBAL_CONTEXT_SCHEMA_VERSION,
            producer="fpl26_agent.features.global_context",
            reason="Minimal global context extraction has not run yet for this case.",
        ),
        contracts.RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT: _pending_artifact(
            artifact_name=contracts.RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT,
            schema_or_contract_version=RAPIDWRIGHT_MAPPING_REPORT_SCHEMA,
            producer="RapidWright CandidateGroupFeatureService mapping",
            reason="RapidWright name/object mapping has not run yet for this case.",
        ),
        contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT: _pending_artifact(
            artifact_name=contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT,
            schema_or_contract_version=RAPIDWRIGHT_ENRICHMENT_SCHEMA,
            producer="RapidWright CandidateGroupFeatureService enrichment",
            reason=(
                "RapidWright placement geometry, route branch, and fanout enrichment "
                "has not run yet for this case."
            ),
        ),
        contracts.CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT: _pending_artifact(
            artifact_name=contracts.CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT,
            schema_or_contract_version=CROSS_GROUP_CONTEXT_DIAGNOSTICS_SCHEMA_VERSION,
            producer="fpl26_agent.features.cross_group",
            reason="Cross-group context diagnostics have not run yet for this case.",
        ),
        contracts.DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT: _pending_artifact(
            artifact_name=contracts.DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT,
            schema_or_contract_version=(
                DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_SCHEMA_VERSION
            ),
            producer="fpl26_agent.features.evidence_flags",
            reason="Derived evidence flag diagnostics have not run yet for this case.",
        ),
    }


def _candidate_path_group_snapshot_status(
    snapshot: dict[str, Any],
    *,
    top_k: int,
) -> dict[str, Any]:
    candidate_path_groups = snapshot.get("candidate_path_groups", [])
    group_count = (
        len(candidate_path_groups)
        if isinstance(candidate_path_groups, list)
        else 0
    )
    first_timing_source = None
    validated_group_count = 0
    generated_group_path_tcl_count = 0
    geometry_group_count = 0
    route_branch_group_count = 0
    route_branch_count = 0
    fanout_group_count = 0
    blocker_group_count = 0
    overlap_group_count = 0
    pressure_overlap_group_count = 0
    source_limited_group_count = 0
    groups_with_truncated_ordered_pins = 0
    groups_with_truncated_ordered_cells = 0
    groups_with_truncated_branch_records = 0
    groups_with_branch_pair_scan_budget_reached = 0
    groups_with_segment_fallback_budget_reached = 0
    groups_with_source_limited_branch_extraction = 0
    groups_with_fanout_evaluation_limit = 0
    groups_with_fanout_sink_scan_limit = 0
    source_limited_fanout_group_count = 0
    hot_net_count = 0
    derived_evidence_flags_group_count = 0
    derived_evidence_flag_true_counts = {
        flag_name: 0 for flag_name in EVIDENCE_FLAG_NAMES
    }
    cross_group_relationship_count = 0
    cross_group_reference_group_id = None
    cross_group_definition = None
    cross_group_context = snapshot.get("cross_group_context")
    if isinstance(cross_group_context, dict):
        cross_group_reference_group_id = cross_group_context.get("reference_group_id")
        cross_group_definition = cross_group_context.get("definition")
        relationships = cross_group_context.get("relationships")
        if isinstance(relationships, list):
            cross_group_relationship_count = len(relationships)
    if isinstance(candidate_path_groups, list):
        mapping_payload_limit_summary = _mapping_payload_limit_summary_from_groups(
            candidate_path_groups,
            source_key="evidence_limits",
        )
        for group in candidate_path_groups:
            if not isinstance(group, dict):
                continue
            timing = group.get("timing")
            if isinstance(timing, dict):
                first_timing_source = first_timing_source or timing.get("source")
                if timing.get("source") == "Vivado get_timing_paths":
                    validated_group_count += 1
            selector = group.get("selector")
            if isinstance(selector, dict) and selector.get("generated_group_path_tcl"):
                generated_group_path_tcl_count += 1
            evidence_limits = group.get("evidence_limits")
            if isinstance(evidence_limits, dict):
                if evidence_limits.get("source_limited") is True:
                    source_limited_group_count += 1
                if _positive_count(
                    evidence_limits.get("paths_with_truncated_ordered_pins")
                ):
                    groups_with_truncated_ordered_pins += 1
                if _positive_count(
                    evidence_limits.get("paths_with_truncated_ordered_cells")
                ):
                    groups_with_truncated_ordered_cells += 1
                if _positive_count(
                    evidence_limits.get("paths_with_truncated_branch_records")
                ):
                    groups_with_truncated_branch_records += 1
                branch_extraction = evidence_limits.get("branch_extraction")
                if isinstance(branch_extraction, dict):
                    if _positive_count(
                        branch_extraction.get(
                            "paths_with_branch_pair_scan_budget_reached"
                        )
                    ):
                        groups_with_branch_pair_scan_budget_reached += 1
                    if _positive_count(
                        branch_extraction.get(
                            "paths_with_segment_fallback_budget_reached"
                        )
                    ):
                        groups_with_segment_fallback_budget_reached += 1
                    if branch_extraction.get("source_limited") is True:
                        groups_with_source_limited_branch_extraction += 1
                fanout_limits = evidence_limits.get("fanout_limits")
                if isinstance(fanout_limits, dict):
                    if fanout_limits.get("evaluation_limited") is True:
                        groups_with_fanout_evaluation_limit += 1
                    if fanout_limits.get("sink_scan_limited") is True:
                        groups_with_fanout_sink_scan_limit += 1
                    if fanout_limits.get("source_limited") is True:
                        source_limited_fanout_group_count += 1
            geometry = group.get("geometry")
            if isinstance(geometry, dict) and geometry.get("source") == (
                RAPIDWRIGHT_MAPPING_REPORT_SOURCE
            ):
                geometry_group_count += 1
            route_branches = group.get("route_branches")
            if isinstance(route_branches, list):
                route_branch_group_count += 1
                route_branch_count += len(route_branches)
            fanout = group.get("fanout")
            if isinstance(fanout, dict) and fanout.get("source") == (
                "RapidWright netlist/connectivity"
            ):
                fanout_group_count += 1
                value = fanout.get("hot_net_count")
                if isinstance(value, int) and not isinstance(value, bool):
                    hot_net_count += value
            blockers = group.get("blockers")
            if isinstance(blockers, dict) and blockers.get("source") == (
                "Vivado properties + RapidWright object metadata"
            ):
                blocker_group_count += 1
            overlap = group.get("congestion_and_pressure_overlap")
            if isinstance(overlap, dict):
                vivado_overlap = overlap.get("vivado")
                pressure_overlap = overlap.get("rapidwright_pressure")
                if isinstance(vivado_overlap, dict) and isinstance(pressure_overlap, dict):
                    overlap_group_count += 1
                    regions = pressure_overlap.get("regions")
                    if isinstance(regions, list) and regions:
                        pressure_overlap_group_count += 1
            flags = group.get("derived_evidence_flags")
            if isinstance(flags, dict):
                if all(
                    isinstance(flags.get(flag_name), bool)
                    for flag_name in EVIDENCE_FLAG_NAMES
                ):
                    derived_evidence_flags_group_count += 1
                for flag_name in EVIDENCE_FLAG_NAMES:
                    if flags.get(flag_name) is True:
                        derived_evidence_flag_true_counts[flag_name] += 1
    else:
        mapping_payload_limit_summary = _mapping_payload_limit_summary_from_groups([])
    return {
        "artifact_name": contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT,
        "schema_or_contract_version": (
            contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_SCHEMA_VERSION
        ),
        "producer": "fpl26_agent.features.candidate_groups",
        "status": "ok",
        "source": first_timing_source or "Vivado critical path export",
        "top_k": top_k,
        "emitted_group_count": group_count,
        "validated_group_count": validated_group_count,
        "generated_group_path_tcl_count": generated_group_path_tcl_count,
        "source_limited_vivado_path_group_count": source_limited_group_count,
        "groups_with_truncated_ordered_pins": groups_with_truncated_ordered_pins,
        "groups_with_truncated_ordered_cells": groups_with_truncated_ordered_cells,
        "groups_with_truncated_branch_records": groups_with_truncated_branch_records,
        "groups_with_branch_pair_scan_budget_reached": (
            groups_with_branch_pair_scan_budget_reached
        ),
        "groups_with_segment_fallback_budget_reached": (
            groups_with_segment_fallback_budget_reached
        ),
        "groups_with_source_limited_branch_extraction": (
            groups_with_source_limited_branch_extraction
        ),
        "groups_with_fanout_evaluation_limit": groups_with_fanout_evaluation_limit,
        "groups_with_fanout_sink_scan_limit": groups_with_fanout_sink_scan_limit,
        "source_limited_fanout_group_count": source_limited_fanout_group_count,
        "mapping_payload_limit_summary": mapping_payload_limit_summary,
        "geometry_group_count": geometry_group_count,
        "route_branch_group_count": route_branch_group_count,
        "route_branch_count": route_branch_count,
        "fanout_group_count": fanout_group_count,
        "hot_net_count": hot_net_count,
        "blocker_group_count": blocker_group_count,
        "congestion_pressure_overlap_group_count": overlap_group_count,
        "rapidwright_pressure_overlap_group_count": pressure_overlap_group_count,
        "derived_evidence_flags_group_count": derived_evidence_flags_group_count,
        "derived_evidence_flag_true_counts": derived_evidence_flag_true_counts,
        "current_most_critical_group_id": snapshot.get(
            "current_most_critical_group_id"
        ),
        "cross_group_reference_group_id": cross_group_reference_group_id,
        "cross_group_definition": cross_group_definition,
        "cross_group_relationship_count": cross_group_relationship_count,
    }


def _vivado_path_group_validation_status(
    path_group_validation_export: VivadoPathGroupValidationExport,
) -> dict[str, Any]:
    results = path_group_validation_export.results
    failed_groups = [
        result.candidate_group_id for result in results if result.status != "ok"
    ]
    cleanup_failures = [
        result.candidate_group_id for result in results if not result.cleanup_succeeded
    ]
    report_failures = [
        result.candidate_group_id
        for result in results
        if not result.report_timing_group_succeeded
    ]
    return {
        "artifact_name": contracts.VIVADO_PATH_GROUP_VALIDATION_ARTIFACT,
        "schema_or_contract_version": VIVADO_PATH_GROUP_VALIDATION_SCHEMA,
        "producer": "fpl26_agent.features.vivado_path_groups",
        "status": (
            "ok"
            if not failed_groups and not cleanup_failures and not report_failures
            else "diagnostic"
        ),
        "source": "Vivado group_path + report_timing -group",
        "target_clock": path_group_validation_export.target_clock,
        "report_timing_query": {
            "max_paths_requested": path_group_validation_export.max_paths_requested,
            "nworst_requested": path_group_validation_export.nworst_requested,
        },
        "cleanup_strategy": "group_path_default",
        "validated_group_count": len(results),
        "created_group_count": sum(1 for result in results if result.created),
        "report_timing_success_count": sum(
            1 for result in results if result.report_timing_group_succeeded
        ),
        "cleanup_success_count": sum(
            1 for result in results if result.cleanup_succeeded
        ),
        "failed_candidate_group_ids": failed_groups,
        "report_timing_failed_candidate_group_ids": report_failures,
        "cleanup_failed_candidate_group_ids": cleanup_failures,
    }


def _cross_group_context_diagnostics_status(report: dict[str, Any]) -> dict[str, Any]:
    groups = report.get("groups", [])
    relationships = report.get("relationships", [])
    if not isinstance(groups, list):
        groups = []
    if not isinstance(relationships, list):
        relationships = []
    route_pip_key_total = 0
    route_tile_key_total = 0
    for group in groups:
        if not isinstance(group, dict):
            continue
        pip_count = group.get("route_pip_key_count")
        if isinstance(pip_count, int) and not isinstance(pip_count, bool):
            route_pip_key_total += pip_count
        tile_count = group.get("route_tile_key_count")
        if isinstance(tile_count, int) and not isinstance(tile_count, bool):
            route_tile_key_total += tile_count
    return {
        "artifact_name": contracts.CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT,
        "schema_or_contract_version": CROSS_GROUP_CONTEXT_DIAGNOSTICS_SCHEMA_VERSION,
        "producer": "fpl26_agent.features.cross_group",
        "status": "ok",
        "source": "candidate snapshot + RapidWright private route keys",
        "reference_group_id": report.get("reference_group_id"),
        "group_count": len(groups),
        "relationship_count": len(relationships),
        "route_pip_key_total": route_pip_key_total,
        "route_tile_key_total": route_tile_key_total,
    }


def _derived_evidence_flags_diagnostics_status(report: dict[str, Any]) -> dict[str, Any]:
    groups = report.get("candidate_groups", [])
    if not isinstance(groups, list):
        groups = []
    computed_count = 0
    source_unavailable_count = 0
    not_computed_count = 0
    true_counts = {flag_name: 0 for flag_name in EVIDENCE_FLAG_NAMES}
    for group in groups:
        if not isinstance(group, dict):
            continue
        flags = group.get("flags")
        if not isinstance(flags, dict):
            continue
        for flag_name in EVIDENCE_FLAG_NAMES:
            diagnostic = flags.get(flag_name)
            if not isinstance(diagnostic, dict):
                continue
            if diagnostic.get("value") is True:
                true_counts[flag_name] += 1
            status = diagnostic.get("status")
            if status == "computed":
                computed_count += 1
            elif status == "source_unavailable":
                source_unavailable_count += 1
            elif status == "not_computed":
                not_computed_count += 1
    return {
        "artifact_name": contracts.DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_ARTIFACT,
        "schema_or_contract_version": (
            DERIVED_EVIDENCE_FLAGS_DIAGNOSTICS_SCHEMA_VERSION
        ),
        "producer": "fpl26_agent.features.evidence_flags",
        "status": "ok",
        "source": "candidate snapshot + global context raw evidence",
        "candidate_group_count": len(groups),
        "flag_count": len(groups) * len(EVIDENCE_FLAG_NAMES),
        "computed_flag_count": computed_count,
        "source_unavailable_flag_count": source_unavailable_count,
        "not_computed_flag_count": not_computed_count,
        "true_counts": true_counts,
    }


def _selector_validation_status(
    selector_validation_export: SelectorValidationExport,
) -> dict[str, Any]:
    results = selector_validation_export.results
    failed_results = [
        result.candidate_group_id
        for result in results
        if result.status != "ok"
    ]
    truncated_results = [
        result.candidate_group_id
        for result in results
        if result.validation.get("truncated_by_cap") is True
    ]
    return {
        "artifact_name": contracts.SELECTOR_VALIDATION_ARTIFACT,
        "schema_or_contract_version": VIVADO_SELECTOR_VALIDATION_SCHEMA,
        "producer": "fpl26_agent.features.vivado_timing.selector_validation",
        "status": "ok" if not failed_results else "diagnostic",
        "source": "Vivado get_timing_paths",
        "target_clock": selector_validation_export.target_clock,
        "setup_query": {
            "max_paths_requested": selector_validation_export.max_paths_requested,
            "nworst_requested": selector_validation_export.nworst_requested,
            "timing_path_max_ordered_pins": (
                selector_validation_export.timing_path_max_ordered_pins
            ),
            "timing_path_max_ordered_cells": (
                selector_validation_export.timing_path_max_ordered_cells
            ),
            "timing_path_max_branch_records": (
                selector_validation_export.timing_path_max_branch_records
            ),
            "timing_path_branch_pair_scan_limit": (
                selector_validation_export.timing_path_branch_pair_scan_limit
            ),
            "timing_path_segment_fallback_limit": (
                selector_validation_export.timing_path_segment_fallback_limit
            ),
        },
        "queried_selector_count": len(results),
        "failed_selector_count": len(failed_results),
        "failed_candidate_group_ids": failed_results,
        "truncated_by_cap_count": len(truncated_results),
        "truncated_candidate_group_ids": truncated_results,
    }


def _timing_path_source_limit_summary(paths: list[dict[str, Any]]) -> dict[str, Any]:
    result = {
        "paths_considered": len(paths),
        "paths_with_truncated_ordered_pins": 0,
        "paths_with_truncated_ordered_cells": 0,
        "paths_with_truncated_branch_records": 0,
        "max_observed_ordered_pin_count": 0,
        "max_observed_ordered_cell_count": 0,
        "max_observed_branch_record_count": 0,
        "configured_caps": {
            "ordered_pins": None,
            "ordered_cells": None,
            "branch_records": None,
        },
        "branch_extraction": {
            "configured_budgets": {
                "branch_pair_scan_limit": None,
                "segment_fallback_limit": None,
            },
            "paths_with_branch_pair_scan_budget_reached": 0,
            "paths_with_segment_fallback_budget_reached": 0,
            "paths_with_source_limited_branch_extraction": 0,
            "total_branch_pairs_skipped_by_budget": 0,
            "total_unscanned_adjacent_pair_count_upper_bound": 0,
            "total_segment_fallback_skipped_by_budget": 0,
        },
        "source_limited": False,
    }
    fields = {
        "ordered_pins": (
            "paths_with_truncated_ordered_pins",
            "max_observed_ordered_pin_count",
        ),
        "ordered_cells": (
            "paths_with_truncated_ordered_cells",
            "max_observed_ordered_cell_count",
        ),
        "branch_records": (
            "paths_with_truncated_branch_records",
            "max_observed_branch_record_count",
        ),
    }
    for path in paths:
        evidence_limits = path.get("evidence_limits")
        if not isinstance(evidence_limits, dict):
            continue
        limits = evidence_limits.get("limits")
        if not isinstance(limits, dict):
            continue
        for limit_name, (truncated_key, max_key) in fields.items():
            entry = limits.get(limit_name)
            if not isinstance(entry, dict):
                continue
            limit = entry.get("limit")
            if isinstance(limit, int) and not isinstance(limit, bool):
                caps = result["configured_caps"]
                assert isinstance(caps, dict)
                current = caps[limit_name]
                caps[limit_name] = limit if current is None else min(current, limit)
            observed = entry.get("observed_count")
            if isinstance(observed, int) and not isinstance(observed, bool):
                result[max_key] = max(int(result[max_key]), observed)
            if entry.get("truncated_by_cap") is True:
                result[truncated_key] = int(result[truncated_key]) + 1
                result["source_limited"] = True
        branch_extraction = path.get("branch_extraction")
        if not isinstance(branch_extraction, dict):
            continue
        branch_summary = result["branch_extraction"]
        assert isinstance(branch_summary, dict)
        configured_budgets = branch_summary["configured_budgets"]
        assert isinstance(configured_budgets, dict)
        for source_key, budget_key in (
            ("branch_pair_scan_limit", "branch_pair_scan_limit"),
            ("segment_fallback_limit", "segment_fallback_limit"),
        ):
            value = branch_extraction.get(source_key)
            if isinstance(value, int) and not isinstance(value, bool):
                current = configured_budgets[budget_key]
                configured_budgets[budget_key] = (
                    value if current is None else min(current, value)
                )
        unscanned_upper = branch_extraction.get(
            "unscanned_adjacent_pair_count_upper_bound",
            0,
        )
        branch_pairs_skipped = branch_extraction.get(
            "branch_pairs_skipped_by_budget",
            0,
        )
        segment_skipped = branch_extraction.get(
            "segment_fallback_skipped_by_budget",
            0,
        )
        if _positive_count(unscanned_upper) or _positive_count(branch_pairs_skipped):
            branch_summary["paths_with_branch_pair_scan_budget_reached"] = (
                int(branch_summary["paths_with_branch_pair_scan_budget_reached"]) + 1
            )
        if _positive_count(segment_skipped):
            branch_summary["paths_with_segment_fallback_budget_reached"] = (
                int(branch_summary["paths_with_segment_fallback_budget_reached"]) + 1
            )
        if branch_extraction.get("source_limited") is True:
            branch_summary["paths_with_source_limited_branch_extraction"] = (
                int(branch_summary["paths_with_source_limited_branch_extraction"]) + 1
            )
            result["source_limited"] = True
        if isinstance(branch_pairs_skipped, int) and not isinstance(branch_pairs_skipped, bool):
            branch_summary["total_branch_pairs_skipped_by_budget"] = (
                int(branch_summary["total_branch_pairs_skipped_by_budget"])
                + branch_pairs_skipped
            )
        if isinstance(unscanned_upper, int) and not isinstance(unscanned_upper, bool):
            branch_summary["total_unscanned_adjacent_pair_count_upper_bound"] = (
                int(branch_summary["total_unscanned_adjacent_pair_count_upper_bound"])
                + unscanned_upper
            )
        if isinstance(segment_skipped, int) and not isinstance(segment_skipped, bool):
            branch_summary["total_segment_fallback_skipped_by_budget"] = (
                int(branch_summary["total_segment_fallback_skipped_by_budget"])
                + segment_skipped
            )
    return result


def _positive_count(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _vivado_critical_paths_status(
    critical_path_export: VivadoCriticalPathExport,
) -> dict[str, Any]:
    worst_slack_ns = (
        critical_path_export.paths[0].slack_ns if critical_path_export.paths else None
    )
    source_limits = _timing_path_source_limit_summary(
        [path.to_dict() for path in critical_path_export.paths]
    )
    return {
        "artifact_name": contracts.VIVADO_CRITICAL_PATHS_ARTIFACT,
        "schema_or_contract_version": VIVADO_CRITICAL_PATH_EXPORT_SCHEMA,
        "producer": "fpl26_agent.features.vivado_timing",
        "status": "ok",
        "source": "Vivado get_timing_paths",
        "target_clock": critical_path_export.target_clock,
        "query": {
            "mode": critical_path_export.query_mode,
            "setup": critical_path_export.setup,
            "max_paths_requested": critical_path_export.max_paths_requested,
            "nworst_requested": critical_path_export.nworst_requested,
            "timing_path_max_ordered_pins": critical_path_export.timing_path_max_ordered_pins,
            "timing_path_max_ordered_cells": critical_path_export.timing_path_max_ordered_cells,
            "timing_path_max_branch_records": critical_path_export.timing_path_max_branch_records,
            "timing_path_branch_pair_scan_limit": (
                critical_path_export.timing_path_branch_pair_scan_limit
            ),
            "timing_path_segment_fallback_limit": (
                critical_path_export.timing_path_segment_fallback_limit
            ),
        },
        "path_count": len(critical_path_export.paths),
        "worst_slack_ns": worst_slack_ns,
        "source_limit_summary": source_limits,
        "branch_extraction_summary": source_limits["branch_extraction"],
        "paths_with_truncated_ordered_pins": source_limits[
            "paths_with_truncated_ordered_pins"
        ],
        "paths_with_truncated_ordered_cells": source_limits[
            "paths_with_truncated_ordered_cells"
        ],
        "paths_with_truncated_branch_records": source_limits[
            "paths_with_truncated_branch_records"
        ],
    }


def _path_group_seed_pool_status(
    seed_pool_export: VivadoPathGroupSeedPoolExport,
) -> dict[str, Any]:
    worst_slack_ns = (
        seed_pool_export.paths[0].slack_ns if seed_pool_export.paths else None
    )
    source_limits = _timing_path_source_limit_summary(
        [path.to_dict() for path in seed_pool_export.paths]
    )
    return {
        "artifact_name": PATH_GROUP_SEED_POOL_ARTIFACT,
        "schema_or_contract_version": PATH_GROUP_SEED_POOL_EXPORT_SCHEMA,
        "producer": "fpl26_agent.features.vivado_timing.seed_pool",
        "status": "ok",
        "source": "Vivado get_timing_paths",
        "target_clock": seed_pool_export.target_clock,
        "query": {
            "mode": seed_pool_export.query_mode,
            "setup": seed_pool_export.setup,
            "max_paths_requested": seed_pool_export.max_paths_requested,
            "nworst_requested": seed_pool_export.nworst_requested,
            "unique_pins": seed_pool_export.unique_pins,
            "sort_by": seed_pool_export.sort_by,
            "slack_lesser_than": seed_pool_export.slack_lesser_than,
            "slack_filter_applied_in": seed_pool_export.slack_filter_applied_in,
            "no_report_unconstrained": seed_pool_export.no_report_unconstrained,
        },
        "queried_path_count": seed_pool_export.queried_path_count,
        "failing_path_count": seed_pool_export.failing_path_count,
        "filtered_non_failing_path_count": (
            seed_pool_export.filtered_non_failing_path_count
        ),
        "seed_path_count": len(seed_pool_export.paths),
        "worst_slack_ns": worst_slack_ns,
        "source_limit_summary": source_limits,
        "branch_extraction_summary": source_limits["branch_extraction"],
    }


def _path_group_branch_extraction_status(
    report: PathGroupBranchExtractionReport,
) -> dict[str, Any]:
    payload = report.to_dict()
    return {
        "artifact_name": PATH_GROUP_BRANCH_EXTRACTION_ARTIFACT,
        "schema_or_contract_version": PATH_GROUP_BRANCH_EXTRACTION_SCHEMA,
        "producer": "fpl26_agent.features.path_group_branch_extraction",
        "status": payload.get("status"),
        "source": payload.get("source"),
        "requested_seed_path_count": payload.get("requested_seed_path_count"),
        "requested_segment_count": payload.get("requested_segment_count"),
        "resolved_segment_count": payload.get("resolved_segment_count"),
        "unresolved_segment_count": payload.get("unresolved_segment_count"),
        "cache_metrics": payload.get("cache_metrics", {}),
        "limits": payload.get("limits", {}),
    }


def _path_group_anchor_resolution_status(
    resolution: PathGroupBranchAnchorResolution,
) -> dict[str, Any]:
    payload = resolution.to_dict()
    return {
        "artifact_name": PATH_GROUP_ANCHOR_RESOLUTION_ARTIFACT,
        "schema_or_contract_version": PATH_GROUP_ANCHOR_RESOLUTION_SCHEMA,
        "producer": "fpl26_agent.features.path_group_anchor_resolution",
        "status": payload.get("status"),
        "source": payload.get("source"),
        "anchor_count": payload.get("anchor_count"),
        "usable_anchor_count": payload.get("usable_anchor_count"),
        "unusable_anchor_count": payload.get("unusable_anchor_count"),
        "candidate_emit_through_count": payload.get("candidate_emit_through_count"),
        "resolved_emit_through_count": payload.get("resolved_emit_through_count"),
        "unresolved_emit_through_count": payload.get("unresolved_emit_through_count"),
        "ambiguous_emit_through_count": payload.get("ambiguous_emit_through_count"),
    }


def _path_group_branch_clustering_status(
    clustering: PathGroupBranchClustering,
) -> dict[str, Any]:
    payload = clustering.to_dict()
    diagnostics = payload.get("diagnostics", {})
    if not isinstance(diagnostics, Mapping):
        diagnostics = {}
    return {
        "artifact_name": PATH_GROUP_BRANCH_CLUSTERS_ARTIFACT,
        "schema_or_contract_version": PATH_GROUP_BRANCH_CLUSTERING_SCHEMA,
        "producer": "fpl26_agent.features.path_group_creation",
        "status": payload.get("status"),
        "source": payload.get("source"),
        "requested_groups": payload.get("requested_groups"),
        "generated_groups": payload.get("generated_groups"),
        "seed_pool_covered_by_generated_groups": payload.get(
            "seed_pool_covered_by_generated_groups"
        ),
        "clustered_group_count": diagnostics.get("clustered_group_count"),
        "exact_seed_boundary_fallback_count": diagnostics.get(
            "exact_seed_boundary_fallback_count"
        ),
        "max_group_width": payload.get("max_group_width"),
    }


def _path_group_object_fallback_status(
    clustering: PathGroupBranchClustering,
) -> dict[str, Any]:
    payload = clustering.to_dict()
    diagnostics = payload.get("diagnostics", {})
    if not isinstance(diagnostics, Mapping):
        diagnostics = {}
    fallback = diagnostics.get("low_ambiguity_vivado_object_fallback", {})
    if not isinstance(fallback, Mapping):
        fallback = {}
    return {
        "artifact_name": PATH_GROUP_OBJECT_FALLBACK_CLUSTERS_ARTIFACT,
        "schema_or_contract_version": PATH_GROUP_OBJECT_FALLBACK_CLUSTERING_SCHEMA,
        "producer": "fpl26_agent.features.path_group_creation",
        "status": payload.get("status"),
        "source": payload.get("source"),
        "requested_groups": payload.get("requested_groups"),
        "generated_groups": payload.get("generated_groups"),
        "seed_pool_covered_by_generated_groups": payload.get(
            "seed_pool_covered_by_generated_groups"
        ),
        "clustered_group_count": diagnostics.get("clustered_group_count"),
        "object_fallback_clustered_group_count": fallback.get(
            "clustered_group_count"
        ),
        "object_fallback_attempt_count": fallback.get("attempt_count"),
        "exact_seed_boundary_fallback_count": diagnostics.get(
            "exact_seed_boundary_fallback_count"
        ),
        "max_group_width": payload.get("max_group_width"),
    }


def _generated_path_group_tcl_status(
    generated_tcl: GeneratedPathGroupTclExport,
) -> dict[str, Any]:
    payload = generated_tcl.to_dict()
    return {
        "artifact_name": GENERATED_PATH_GROUP_TCL_ARTIFACT,
        "schema_or_contract_version": GENERATED_PATH_GROUP_TCL_SCHEMA,
        "producer": "fpl26_agent.features.vivado_path_groups",
        "status": payload.get("status"),
        "source": payload.get("source"),
        "group_count": payload.get("group_count"),
        "source_group_schema": payload.get("source_group_schema"),
        "target_clock": payload.get("target_clock"),
    }


def _generated_path_group_resolution_status(
    resolution: GeneratedPathGroupResolutionExport,
) -> dict[str, Any]:
    payload = resolution.to_dict()
    groups = payload.get("groups", [])
    ok_count = 0
    failed_count = 0
    if isinstance(groups, list):
        ok_count = sum(1 for group in groups if group.get("status") == "ok")
        failed_count = sum(1 for group in groups if group.get("status") != "ok")
    return {
        "artifact_name": GENERATED_PATH_GROUP_RESOLUTION_ARTIFACT,
        "schema_or_contract_version": GENERATED_PATH_GROUP_RESOLUTION_SCHEMA,
        "producer": "fpl26_agent.features.vivado_path_groups",
        "status": payload.get("status"),
        "source": payload.get("source"),
        "group_count": payload.get("group_count"),
        "ok_group_count": ok_count,
        "failed_group_count": failed_count,
        "max_group_width": payload.get("max_group_width"),
    }


def _path_group_seed_clustering_checkpoint_status(
    checkpoint: Mapping[str, Any],
) -> dict[str, Any]:
    return {
        "artifact_name": PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_ARTIFACT,
        "schema_or_contract_version": PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_SCHEMA,
        "producer": "tools.feature_extraction.feature_extraction_benchmark",
        "status": checkpoint.get("status"),
        "source": checkpoint.get("source"),
        "failing_seed_count": checkpoint.get("failing_seed_count"),
        "generated_group_count": checkpoint.get("generated_group_count"),
        "pg_auto_0_contains_absolute_worst": checkpoint.get(
            "pg_auto_0_contains_absolute_worst"
        ),
        "branch_status_counts": checkpoint.get("branch_status_counts"),
        "tcl_resolution_status": checkpoint.get("tcl_resolution_status"),
        "artifact_name_written": PATH_GROUP_SEED_CLUSTERING_CHECKPOINT_ARTIFACT,
    }


def _path_group_predicate_enrichment_status(
    *,
    mapping_payload: Mapping[str, Any],
    enrichment_report: Mapping[str, Any] | None,
    cross_group_context: Mapping[str, Any] | None,
    artifact_paths: Mapping[str, Path],
) -> dict[str, Any]:
    report = enrichment_report if isinstance(enrichment_report, Mapping) else {}
    groups = report.get("candidate_groups", [])
    group_kinds = sorted(
        {
            group.get("group_kind")
            for group in groups
            if isinstance(group, Mapping) and isinstance(group.get("group_kind"), str)
        }
    )
    mapping_report = report.get("mapping_report", {})
    mapping_group_count = (
        mapping_report.get("candidate_group_count")
        if isinstance(mapping_report, Mapping)
        else None
    )
    relationships = (
        cross_group_context.get("relationships", [])
        if isinstance(cross_group_context, Mapping)
        else []
    )
    return {
        "artifact_name": PATH_GROUP_PREDICATE_ENRICHMENT_ARTIFACT,
        "status": report.get("status", "ok" if groups else mapping_payload.get("status")),
        "candidate_group_count": mapping_payload.get("candidate_group_count"),
        "mapping_report_group_count": mapping_group_count,
        "enrichment_group_count": len(groups) if isinstance(groups, list) else None,
        "observed_group_kinds": group_kinds,
        "cross_group_relationship_count": (
            len(relationships) if isinstance(relationships, list) else None
        ),
        "artifacts": {
            name: {
                "path": str(artifact_paths[name]),
                "exists": artifact_paths[name].exists(),
            }
            for name in (
                PATH_GROUP_PREDICATE_MAPPING_PAYLOAD_ARTIFACT,
                PATH_GROUP_PREDICATE_MAPPING_REPORT_ARTIFACT,
                PATH_GROUP_PREDICATE_ENRICHMENT_ARTIFACT,
                PATH_GROUP_PREDICATE_CROSS_GROUP_CONTEXT_ARTIFACT,
                PATH_GROUP_PREDICATE_CROSS_GROUP_CONTEXT_DIAGNOSTICS_ARTIFACT,
            )
            if name in artifact_paths
        },
    }


def _global_context_status(global_context: dict[str, Any]) -> dict[str, Any]:
    analysis_scope = global_context.get("analysis_scope", {})
    baseline_timing = global_context.get("baseline_timing", {})
    physical_pressure = global_context.get("physical_pressure", {})
    utilization = (
        physical_pressure.get("utilization", {})
        if isinstance(physical_pressure, dict)
        else {}
    )
    unavailable_utilization_fields = [
        field
        for field in (
            "lut_percent",
            "ff_percent",
            "bram_percent",
            "dsp_percent",
            "uram_percent",
        )
        if isinstance(utilization, dict) and isinstance(utilization.get(field), dict)
    ]
    setup = baseline_timing.get("setup", {}) if isinstance(baseline_timing, dict) else {}
    hold = baseline_timing.get("hold", {}) if isinstance(baseline_timing, dict) else {}
    vivado_congestion = global_context.get("vivado_congestion_summary", {})
    rapidwright_pressure = global_context.get("rapidwright_routing_pressure_summary", {})
    pressure_regions = (
        rapidwright_pressure.get("top_pressure_regions", [])
        if isinstance(rapidwright_pressure, dict)
        else []
    )
    return {
        "artifact_name": contracts.GLOBAL_CONTEXT_ARTIFACT,
        "schema_or_contract_version": contracts.GLOBAL_CONTEXT_SCHEMA_VERSION,
        "producer": "fpl26_agent.features.global_context",
        "status": "ok",
        "source": baseline_timing.get("source")
        if isinstance(baseline_timing, dict)
        else None,
        "target_clock": analysis_scope.get("target_clock")
        if isinstance(analysis_scope, dict)
        else None,
        "checkpoint_id": analysis_scope.get("checkpoint_id")
        if isinstance(analysis_scope, dict)
        else None,
        "setup_wns_ns": setup.get("wns_ns") if isinstance(setup, dict) else None,
        "hold_whs_ns": hold.get("whs_ns") if isinstance(hold, dict) else None,
        "clock_period_ns": baseline_timing.get("clock_period_ns")
        if isinstance(baseline_timing, dict)
        else None,
        "unavailable_utilization_fields": unavailable_utilization_fields,
        "vivado_congestion_collected": (
            vivado_congestion.get("collected")
            if isinstance(vivado_congestion, dict)
            else None
        ),
        "vivado_congestion_area_count": (
            vivado_congestion.get("num_reported_congestion_areas")
            if isinstance(vivado_congestion, dict)
            else None
        ),
        "rapidwright_route_pressure_computed": (
            rapidwright_pressure.get("computed")
            if isinstance(rapidwright_pressure, dict)
            else None
        ),
        "rapidwright_route_pressure_scope": (
            rapidwright_pressure.get("scope")
            if isinstance(rapidwright_pressure, dict)
            else None
        ),
        "rapidwright_route_pressure_cache_status": (
            rapidwright_pressure.get("cache_status")
            if isinstance(rapidwright_pressure, dict)
            else None
        ),
        "rapidwright_route_pressure_cache_lookup_status": (
            rapidwright_pressure.get("cache_lookup_status")
            if isinstance(rapidwright_pressure, dict)
            else None
        ),
        "rapidwright_route_pressure_cache_reused": (
            rapidwright_pressure.get("cache_reused")
            if isinstance(rapidwright_pressure, dict)
            else None
        ),
        "rapidwright_pressure_region_count": (
            len(pressure_regions) if isinstance(pressure_regions, list) else None
        ),
        "previous_attempt_count": len(global_context.get("previous_attempts", [])),
    }


def _mapping_payload_limit_summary_from_groups(
    groups: list[Any],
    *,
    source_key: str = "mapping_payload_limits",
) -> dict[str, Any]:
    summary = {
        "groups_with_payload_limited_mapping": 0,
        "groups_with_capped_representative_paths": 0,
        "groups_with_capped_ordered_pins": 0,
        "groups_with_capped_ordered_cells": 0,
        "groups_with_capped_ordered_nets": 0,
        "groups_with_capped_route_branch_observations": 0,
        "total_omitted_representative_paths": 0,
        "total_omitted_ordered_pins": 0,
        "total_omitted_ordered_cells": 0,
        "total_omitted_ordered_nets": 0,
        "total_omitted_route_branch_observations": 0,
        "configured_caps": {},
    }
    for group in groups:
        if not isinstance(group, dict):
            continue
        limits_payload = group.get(source_key)
        if source_key == "evidence_limits" and isinstance(limits_payload, dict):
            limits_payload = limits_payload.get("mapping_payload_limits")
        if source_key == "mapping" and isinstance(limits_payload, dict):
            limits_payload = limits_payload.get("mapping_payload_limits")
        if not isinstance(limits_payload, dict):
            continue
        limits = limits_payload.get("limits")
        if isinstance(limits, dict) and not summary["configured_caps"]:
            summary["configured_caps"] = dict(limits)
        counts = limits_payload.get("counts")
        if not isinstance(counts, dict):
            counts = {}
        if limits_payload.get("payload_limited") is True:
            summary["groups_with_payload_limited_mapping"] += 1
        omitted_paths = limits_payload.get("representative_paths_omitted_count")
        if isinstance(omitted_paths, int) and not isinstance(omitted_paths, bool):
            summary["total_omitted_representative_paths"] += omitted_paths
            if omitted_paths > 0:
                summary["groups_with_capped_representative_paths"] += 1
        for family, output_key in (
            ("ordered_pins", "total_omitted_ordered_pins"),
            ("ordered_cells", "total_omitted_ordered_cells"),
            ("ordered_nets", "total_omitted_ordered_nets"),
            (
                "route_branch_observations",
                "total_omitted_route_branch_observations",
            ),
        ):
            omitted = counts.get(f"{family}_omitted_count")
            if isinstance(omitted, int) and not isinstance(omitted, bool):
                summary[output_key] += omitted
                if omitted > 0:
                    group_key = f"groups_with_capped_{family}"
                    summary[group_key] += 1
    return summary


def _rapidwright_mapping_report_status(report: dict[str, Any]) -> dict[str, Any]:
    candidate_groups = report.get("candidate_groups", [])
    group_count = len(candidate_groups) if isinstance(candidate_groups, list) else 0
    summary = report.get("summary", {})
    resolved_totals = {
        "pins": 0,
        "cells": 0,
        "nets": 0,
        "sites": 0,
        "tiles": 0,
        "routed_nets": 0,
        "pips": 0,
    }
    source_limited_group_count = 0
    payload_limit_summary = _mapping_payload_limit_summary_from_groups(
        candidate_groups if isinstance(candidate_groups, list) else []
    )
    if isinstance(candidate_groups, list):
        for group in candidate_groups:
            if not isinstance(group, dict):
                continue
            evidence_limits = group.get("vivado_path_evidence_limits")
            if (
                isinstance(evidence_limits, dict)
                and evidence_limits.get("source_limited") is True
            ):
                source_limited_group_count += 1
            resolved = group.get("resolved", {})
            if not isinstance(resolved, dict):
                continue
            for field_name in resolved_totals:
                value = resolved.get(field_name)
                if isinstance(value, int) and not isinstance(value, bool):
                    resolved_totals[field_name] += value
    return {
        "artifact_name": contracts.RAPIDWRIGHT_MAPPING_REPORT_ARTIFACT,
        "schema_or_contract_version": RAPIDWRIGHT_MAPPING_REPORT_SCHEMA,
        "producer": "RapidWright CandidateGroupFeatureService mapping",
        "status": "ok",
        "source": report.get("source", RAPIDWRIGHT_MAPPING_REPORT_SOURCE),
        "target_clock": report.get("target_clock"),
        "candidate_group_count": group_count,
        "groups_with_unresolved_objects": (
            summary.get("groups_with_unresolved_objects")
            if isinstance(summary, dict)
            else None
        ),
        "total_unresolved_pins": (
            summary.get("total_unresolved_pins") if isinstance(summary, dict) else None
        ),
        "total_unresolved_cells": (
            summary.get("total_unresolved_cells") if isinstance(summary, dict) else None
        ),
        "total_unresolved_nets": (
            summary.get("total_unresolved_nets") if isinstance(summary, dict) else None
        ),
        "resolved_totals": resolved_totals,
        "source_limited_vivado_path_group_count": source_limited_group_count,
        "mapping_payload_limit_summary": payload_limit_summary,
    }


def _rapidwright_enrichment_status(report: dict[str, Any]) -> dict[str, Any]:
    candidate_groups = report.get("candidate_groups", [])
    group_count = len(candidate_groups) if isinstance(candidate_groups, list) else 0
    mapping_report = report.get("mapping_report")
    mapping_groups = (
        mapping_report.get("candidate_groups", [])
        if isinstance(mapping_report, dict)
        else []
    )
    payload_limit_summary = _mapping_payload_limit_summary_from_groups(
        mapping_groups if isinstance(mapping_groups, list) else []
    )
    geometry_group_count = 0
    complete_endpoint_geometry_count = 0
    unavailable_geometry_fields = 0
    route_branch_group_count = 0
    route_branch_count = 0
    route_branch_diagnostic_count = 0
    route_branch_candidate_count = 0
    route_branch_candidate_evaluation_count = 0
    route_branch_omitted_before_evaluation_count = 0
    route_branch_computed_count = 0
    route_branch_computed_omitted_by_emit_cap_count = 0
    groups_with_route_branch_evaluation_limit = 0
    route_branch_candidate_evaluation_limit: int | None = None
    groups_with_route_geometry_limit = 0
    full_route_geometry_branch_count = 0
    partial_route_geometry_branch_count = 0
    net_pip_limited_branch_count = 0
    branch_walk_limited_branch_count = 0
    route_geometry_unavailable_branch_count = 0
    max_net_pips_for_branch_geometry: int | None = None
    max_branch_walk_pips: int | None = None
    fanout_group_count = 0
    hot_net_count = 0
    fanout_diagnostic_count = 0
    groups_with_hot_net_evaluation_limit = 0
    groups_with_sink_scan_limit = 0
    hot_net_candidate_count = 0
    hot_net_evaluation_count = 0
    hot_nets_omitted_before_sink_scan = 0
    computed_hot_nets_omitted_by_emit_cap = 0
    sink_scan_exact_hot_net_count = 0
    sink_scan_sampled_hot_net_count = 0
    sink_scan_skipped_hot_net_count = 0
    sink_scan_unavailable_hot_net_count = 0
    fanout_diagnostics_omitted_by_cap = 0
    hot_net_evaluation_limit: int | None = None
    max_hot_net_sink_pins: int | None = None
    blocker_group_count = 0
    blocker_diagnostic_count = 0
    overlap_group_count = 0
    pressure_overlap_region_count = 0
    vivado_overlap_area_count = 0
    if isinstance(candidate_groups, list):
        for group in candidate_groups:
            if not isinstance(group, dict):
                continue
            geometry = group.get("geometry")
            if isinstance(geometry, dict):
                if geometry.get("source") == RAPIDWRIGHT_MAPPING_REPORT_SOURCE:
                    geometry_group_count += 1
                if (
                    isinstance(geometry.get("launch_data_pin_xy"), list)
                    and isinstance(geometry.get("capture_data_pin_centroid_xy"), list)
                ):
                    complete_endpoint_geometry_count += 1
                for value in geometry.values():
                    if isinstance(value, dict) and value.get("available") is False:
                        unavailable_geometry_fields += 1
            route_branches = group.get("route_branches")
            if isinstance(route_branches, list):
                route_branch_group_count += 1
                route_branch_count += len(route_branches)
            route_diagnostics = group.get("route_branch_diagnostics")
            if isinstance(route_diagnostics, list):
                route_branch_diagnostic_count += len(route_diagnostics)
            route_summary = group.get("route_branch_summary")
            if isinstance(route_summary, dict):
                value = route_summary.get("candidate_branch_count")
                if isinstance(value, int) and not isinstance(value, bool):
                    route_branch_candidate_count += value
                value = route_summary.get("candidate_evaluation_count")
                if isinstance(value, int) and not isinstance(value, bool):
                    route_branch_candidate_evaluation_count += value
                value = route_summary.get("candidate_omitted_before_evaluation_count")
                if isinstance(value, int) and not isinstance(value, bool):
                    route_branch_omitted_before_evaluation_count += value
                value = route_summary.get("computed_branch_count")
                if isinstance(value, int) and not isinstance(value, bool):
                    route_branch_computed_count += value
                value = route_summary.get("computed_branch_omitted_by_emit_cap_count")
                if isinstance(value, int) and not isinstance(value, bool):
                    route_branch_computed_omitted_by_emit_cap_count += value
                value = route_summary.get("candidate_evaluation_limit")
                if isinstance(value, int) and not isinstance(value, bool):
                    route_branch_candidate_evaluation_limit = value
                if route_summary.get("evaluation_limited") is True:
                    groups_with_route_branch_evaluation_limit += 1
                value = route_summary.get("max_net_pips_for_branch_geometry")
                if isinstance(value, int) and not isinstance(value, bool):
                    max_net_pips_for_branch_geometry = value
                value = route_summary.get("max_branch_walk_pips")
                if isinstance(value, int) and not isinstance(value, bool):
                    max_branch_walk_pips = value
                value = route_summary.get("full_route_geometry_branch_count")
                if isinstance(value, int) and not isinstance(value, bool):
                    full_route_geometry_branch_count += value
                value = route_summary.get("partial_route_geometry_branch_count")
                if isinstance(value, int) and not isinstance(value, bool):
                    partial_route_geometry_branch_count += value
                value = route_summary.get("net_pip_limited_branch_count")
                if isinstance(value, int) and not isinstance(value, bool):
                    net_pip_limited_branch_count += value
                value = route_summary.get("branch_walk_limited_branch_count")
                if isinstance(value, int) and not isinstance(value, bool):
                    branch_walk_limited_branch_count += value
                value = route_summary.get("route_geometry_unavailable_branch_count")
                if isinstance(value, int) and not isinstance(value, bool):
                    route_geometry_unavailable_branch_count += value
                if route_summary.get("route_geometry_limited") is True:
                    groups_with_route_geometry_limit += 1
            fanout = group.get("fanout")
            if isinstance(fanout, dict) and fanout.get("source") == (
                "RapidWright netlist/connectivity"
            ):
                fanout_group_count += 1
                value = fanout.get("hot_net_count")
                if isinstance(value, int) and not isinstance(value, bool):
                    hot_net_count += value
                value = fanout.get("hot_net_candidates_count")
                if isinstance(value, int) and not isinstance(value, bool):
                    hot_net_candidate_count += value
                value = fanout.get("hot_net_evaluation_count")
                if isinstance(value, int) and not isinstance(value, bool):
                    hot_net_evaluation_count += value
                value = fanout.get("hot_net_omitted_before_sink_scan_count")
                if isinstance(value, int) and not isinstance(value, bool):
                    hot_nets_omitted_before_sink_scan += value
                value = fanout.get("computed_hot_net_omitted_by_emit_cap_count")
                if isinstance(value, int) and not isinstance(value, bool):
                    computed_hot_nets_omitted_by_emit_cap += value
                value = fanout.get("sink_scan_exact_hot_net_count")
                if isinstance(value, int) and not isinstance(value, bool):
                    sink_scan_exact_hot_net_count += value
                value = fanout.get("sink_scan_sampled_hot_net_count")
                if isinstance(value, int) and not isinstance(value, bool):
                    sink_scan_sampled_hot_net_count += value
                value = fanout.get("sink_scan_skipped_hot_net_count")
                if isinstance(value, int) and not isinstance(value, bool):
                    sink_scan_skipped_hot_net_count += value
                value = fanout.get("sink_scan_unavailable_hot_net_count")
                if isinstance(value, int) and not isinstance(value, bool):
                    sink_scan_unavailable_hot_net_count += value
                value = fanout.get("diagnostics_omitted_by_cap_count")
                if isinstance(value, int) and not isinstance(value, bool):
                    fanout_diagnostics_omitted_by_cap += value
                value = fanout.get("hot_net_evaluation_limit")
                if isinstance(value, int) and not isinstance(value, bool):
                    hot_net_evaluation_limit = value
                value = fanout.get("max_sink_pins_per_hot_net")
                if isinstance(value, int) and not isinstance(value, bool):
                    max_hot_net_sink_pins = value
                if fanout.get("evaluation_limited") is True:
                    groups_with_hot_net_evaluation_limit += 1
                if fanout.get("sink_scan_limited") is True:
                    groups_with_sink_scan_limit += 1
            fanout_diagnostics = group.get("fanout_diagnostics")
            if isinstance(fanout_diagnostics, list):
                fanout_diagnostic_count += len(fanout_diagnostics)
            blockers = group.get("blockers")
            if isinstance(blockers, dict) and blockers.get("source") == (
                "Vivado properties + RapidWright object metadata"
            ):
                blocker_group_count += 1
            blocker_diagnostics = group.get("blocker_diagnostics")
            if isinstance(blocker_diagnostics, list):
                blocker_diagnostic_count += len(blocker_diagnostics)
            overlap = group.get("congestion_and_pressure_overlap")
            if isinstance(overlap, dict):
                vivado_overlap = overlap.get("vivado")
                pressure_overlap = overlap.get("rapidwright_pressure")
                if isinstance(vivado_overlap, dict) and isinstance(pressure_overlap, dict):
                    overlap_group_count += 1
                    vivado_areas = vivado_overlap.get("areas")
                    if isinstance(vivado_areas, list):
                        vivado_overlap_area_count += len(vivado_areas)
                    pressure_regions = pressure_overlap.get("regions")
                    if isinstance(pressure_regions, list):
                        pressure_overlap_region_count += len(pressure_regions)
    summary = report.get("summary", {})
    route_pressure_summary = report.get("rapidwright_routing_pressure_summary", {})
    pressure_regions = (
        route_pressure_summary.get("top_pressure_regions", [])
        if isinstance(route_pressure_summary, dict)
        else []
    )
    return {
        "artifact_name": contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT,
        "schema_or_contract_version": RAPIDWRIGHT_ENRICHMENT_SCHEMA,
        "producer": "RapidWright CandidateGroupFeatureService enrichment",
        "status": "ok",
        "source": report.get("source", RAPIDWRIGHT_MAPPING_REPORT_SOURCE),
        "target_clock": report.get("target_clock"),
        "candidate_group_count": group_count,
        "geometry_group_count": geometry_group_count,
        "complete_endpoint_geometry_count": complete_endpoint_geometry_count,
        "unavailable_geometry_field_count": unavailable_geometry_fields,
        "route_branch_group_count": route_branch_group_count,
        "route_branch_count": route_branch_count,
        "route_branch_diagnostic_count": route_branch_diagnostic_count,
        "fanout_group_count": fanout_group_count,
        "hot_net_count": hot_net_count,
        "fanout_diagnostic_count": fanout_diagnostic_count,
        "blocker_group_count": blocker_group_count,
        "blocker_diagnostic_count": blocker_diagnostic_count,
        "congestion_pressure_overlap_group_count": overlap_group_count,
        "vivado_overlap_area_count": vivado_overlap_area_count,
        "rapidwright_pressure_overlap_region_count": pressure_overlap_region_count,
        "rapidwright_route_pressure_computed": (
            route_pressure_summary.get("computed")
            if isinstance(route_pressure_summary, dict)
            else None
        ),
        "rapidwright_pressure_region_count": (
            len(pressure_regions) if isinstance(pressure_regions, list) else None
        ),
        "route_pressure_cache_summary": {
            "scope": (
                route_pressure_summary.get("scope")
                if isinstance(route_pressure_summary, dict)
                else None
            ),
            "route_pressure_mode": (
                route_pressure_summary.get("route_pressure_mode")
                if isinstance(route_pressure_summary, dict)
                else None
            ),
            "cache_status": (
                route_pressure_summary.get("cache_status")
                if isinstance(route_pressure_summary, dict)
                else None
            ),
            "cache_lookup_status": (
                route_pressure_summary.get("cache_lookup_status")
                if isinstance(route_pressure_summary, dict)
                else None
            ),
            "cache_reused": (
                route_pressure_summary.get("cache_reused")
                if isinstance(route_pressure_summary, dict)
                else None
            ),
            "computed_count": 1
            if isinstance(route_pressure_summary, dict)
            and route_pressure_summary.get("cache_status") == "computed"
            else 0,
            "cache_hit_count": 1
            if isinstance(route_pressure_summary, dict)
            and route_pressure_summary.get("cache_status") == "hit"
            else 0,
            "cache_miss_count": 1
            if isinstance(route_pressure_summary, dict)
            and route_pressure_summary.get("cache_lookup_status") == "miss"
            else 0,
            "total_nets_visited": (
                route_pressure_summary.get("total_nets_visited")
                if isinstance(route_pressure_summary, dict)
                else None
            ),
            "routed_pips_considered": (
                route_pressure_summary.get("routed_pips_considered")
                if isinstance(route_pressure_summary, dict)
                else None
            ),
            "candidate_window_count": (
                route_pressure_summary.get("candidate_window_count")
                if isinstance(route_pressure_summary, dict)
                else None
            ),
            "emitted_region_count": (
                len(pressure_regions) if isinstance(pressure_regions, list) else None
            ),
            "cache_key": (
                route_pressure_summary.get("cache_key")
                if isinstance(route_pressure_summary, dict)
                else None
            ),
        },
        "groups_with_geometry_diagnostics": (
            summary.get("groups_with_geometry_diagnostics")
            if isinstance(summary, dict)
            else None
        ),
        "groups_with_route_branches": (
            summary.get("groups_with_route_branches")
            if isinstance(summary, dict)
            else None
        ),
        "total_route_branch_candidates": (
            summary.get("total_route_branch_candidates")
            if isinstance(summary, dict)
            else None
        ),
        "route_branch_evaluation_summary": {
            "candidate_evaluation_limit": (
                summary.get("route_branch_candidate_evaluation_limit")
                if isinstance(summary, dict)
                else route_branch_candidate_evaluation_limit
            ),
            "groups_with_route_branch_evaluation_limit": (
                summary.get("groups_with_route_branch_evaluation_limit")
                if isinstance(summary, dict)
                else groups_with_route_branch_evaluation_limit
            ),
            "evaluation_limited": (
                (
                    summary.get("groups_with_route_branch_evaluation_limit")
                    if isinstance(summary, dict)
                    else groups_with_route_branch_evaluation_limit
                )
                or 0
            )
            > 0,
            "total_candidate_branches": (
                summary.get("total_route_branch_candidates")
                if isinstance(summary, dict)
                else route_branch_candidate_count
            ),
            "total_candidate_evaluation_count": (
                summary.get("total_route_branch_candidate_evaluation_count")
                if isinstance(summary, dict)
                else route_branch_candidate_evaluation_count
            ),
            "total_candidates_omitted_before_evaluation": (
                summary.get("total_route_branch_candidates_omitted_before_evaluation")
                if isinstance(summary, dict)
                else route_branch_omitted_before_evaluation_count
            ),
            "total_computed_branches": (
                summary.get("total_route_branch_computed_branches")
                if isinstance(summary, dict)
                else route_branch_computed_count
            ),
            "total_computed_branches_omitted_by_emit_cap": (
                summary.get("total_route_branch_computed_omitted_by_emit_cap")
                if isinstance(summary, dict)
                else route_branch_computed_omitted_by_emit_cap_count
            ),
            "total_emitted_branches": route_branch_count,
        },
        "route_geometry_limit_summary": {
            "max_net_pips_for_branch_geometry": (
                summary.get("max_net_pips_for_branch_geometry")
                if isinstance(summary, dict)
                else max_net_pips_for_branch_geometry
            ),
            "max_branch_walk_pips": (
                summary.get("max_branch_walk_pips")
                if isinstance(summary, dict)
                else max_branch_walk_pips
            ),
            "groups_with_route_geometry_limit": (
                summary.get("groups_with_route_geometry_limit")
                if isinstance(summary, dict)
                else groups_with_route_geometry_limit
            ),
            "route_geometry_limited": (
                (
                    summary.get("groups_with_route_geometry_limit")
                    if isinstance(summary, dict)
                    else groups_with_route_geometry_limit
                )
                or 0
            )
            > 0,
            "total_full_route_geometry_branches": (
                summary.get("total_full_route_geometry_branches")
                if isinstance(summary, dict)
                else full_route_geometry_branch_count
            ),
            "total_partial_route_geometry_branches": (
                summary.get("total_partial_route_geometry_branches")
                if isinstance(summary, dict)
                else partial_route_geometry_branch_count
            ),
            "total_net_pip_limited_branches": (
                summary.get("total_net_pip_limited_branches")
                if isinstance(summary, dict)
                else net_pip_limited_branch_count
            ),
            "total_branch_walk_limited_branches": (
                summary.get("total_branch_walk_limited_branches")
                if isinstance(summary, dict)
                else branch_walk_limited_branch_count
            ),
            "total_route_geometry_unavailable_branches": (
                summary.get("total_route_geometry_unavailable_branches")
                if isinstance(summary, dict)
                else route_geometry_unavailable_branch_count
            ),
        },
        "groups_with_hot_fanout_nets": (
            summary.get("groups_with_hot_fanout_nets")
            if isinstance(summary, dict)
            else None
        ),
        "total_hot_fanout_nets": (
            summary.get("total_hot_fanout_nets")
            if isinstance(summary, dict)
            else None
        ),
        "fanout_limit_summary": {
            "hot_net_evaluation_limit": (
                summary.get("hot_net_evaluation_limit")
                if isinstance(summary, dict)
                else hot_net_evaluation_limit
            ),
            "max_hot_net_sink_pins": (
                summary.get("max_hot_net_sink_pins")
                if isinstance(summary, dict)
                else max_hot_net_sink_pins
            ),
            "groups_with_hot_net_evaluation_limit": (
                summary.get("groups_with_hot_net_evaluation_limit")
                if isinstance(summary, dict)
                else groups_with_hot_net_evaluation_limit
            ),
            "groups_with_sink_scan_limit": (
                summary.get("groups_with_sink_scan_limit")
                if isinstance(summary, dict)
                else groups_with_sink_scan_limit
            ),
            "evaluation_limited": (
                (
                    summary.get("groups_with_hot_net_evaluation_limit")
                    if isinstance(summary, dict)
                    else groups_with_hot_net_evaluation_limit
                )
                or 0
            )
            > 0,
            "sink_scan_limited": (
                (
                    summary.get("groups_with_sink_scan_limit")
                    if isinstance(summary, dict)
                    else groups_with_sink_scan_limit
                )
                or 0
            )
            > 0,
            "total_hot_net_candidates": (
                summary.get("total_hot_net_candidates")
                if isinstance(summary, dict)
                else hot_net_candidate_count
            ),
            "total_hot_net_evaluation_count": (
                summary.get("total_hot_net_evaluation_count")
                if isinstance(summary, dict)
                else hot_net_evaluation_count
            ),
            "total_hot_nets_omitted_before_sink_scan": (
                summary.get("total_hot_nets_omitted_before_sink_scan")
                if isinstance(summary, dict)
                else hot_nets_omitted_before_sink_scan
            ),
            "total_computed_hot_nets_omitted_by_emit_cap": (
                summary.get("total_computed_hot_nets_omitted_by_emit_cap")
                if isinstance(summary, dict)
                else computed_hot_nets_omitted_by_emit_cap
            ),
            "total_sink_scan_exact_hot_nets": (
                summary.get("total_sink_scan_exact_hot_nets")
                if isinstance(summary, dict)
                else sink_scan_exact_hot_net_count
            ),
            "total_sink_scan_sampled_hot_nets": (
                summary.get("total_sink_scan_sampled_hot_nets")
                if isinstance(summary, dict)
                else sink_scan_sampled_hot_net_count
            ),
            "total_sink_scan_skipped_hot_nets": (
                summary.get("total_sink_scan_skipped_hot_nets")
                if isinstance(summary, dict)
                else sink_scan_skipped_hot_net_count
            ),
            "total_sink_scan_unavailable_hot_nets": (
                summary.get("total_sink_scan_unavailable_hot_nets")
                if isinstance(summary, dict)
                else sink_scan_unavailable_hot_net_count
            ),
            "total_fanout_diagnostics_omitted_by_cap": (
                summary.get("total_fanout_diagnostics_omitted_by_cap")
                if isinstance(summary, dict)
                else fanout_diagnostics_omitted_by_cap
            ),
        },
        "mapping_payload_limit_summary": payload_limit_summary,
    }


def _failed_artifact(
    *,
    artifact_name: str,
    schema_or_contract_version: str,
    producer: str,
    reason: str,
    error: str,
) -> dict[str, Any]:
    return {
        "artifact_name": artifact_name,
        "schema_or_contract_version": schema_or_contract_version,
        "producer": producer,
        "status": "failed",
        "reason": reason,
        "error": error,
    }


def _pending_artifact(
    *,
    artifact_name: str,
    schema_or_contract_version: str,
    producer: str,
    reason: str,
) -> dict[str, Any]:
    return {
        "artifact_name": artifact_name,
        "schema_or_contract_version": schema_or_contract_version,
        "producer": producer,
        "status": "pending",
        "reason": reason,
    }


def _verify_identity_consistency(reload_provenance: EngineReloadProvenance) -> None:
    expected = reload_provenance.checkpoint
    if reload_provenance.vivado_checkpoint != expected:
        raise FeatureExtractionBenchmarkError(
            "Vivado checkpoint identity mismatch after reload"
        )
    if reload_provenance.rw_checkpoint != expected:
        raise FeatureExtractionBenchmarkError(
            "RapidWright checkpoint identity mismatch after reload"
        )


def _reload_provenance_dict(
    reload_provenance: EngineReloadProvenance | None,
) -> dict[str, Any] | None:
    if reload_provenance is None:
        return None
    return {
        "action": reload_provenance.action,
        "checkpoint": reload_provenance.checkpoint.to_dict(),
        "vivado_checkpoint": reload_provenance.vivado_checkpoint.to_dict(),
        "rapidwright_checkpoint": reload_provenance.rw_checkpoint.to_dict(),
    }


def _checkpoint_id(input_identity: dict[str, Any]) -> str:
    sha256 = input_identity.get("sha256")
    if isinstance(sha256, str) and sha256:
        return f"iter_00_start_{sha256[:16]}"
    return "iter_00_start"


def _candidate_group_ids(snapshot: dict[str, Any]) -> list[str]:
    groups = snapshot.get("candidate_path_groups", [])
    if not isinstance(groups, list):
        return []
    result: list[str] = []
    for group in groups:
        if not isinstance(group, dict):
            continue
        candidate_group_id = group.get("candidate_group_id")
        if isinstance(candidate_group_id, str):
            result.append(candidate_group_id)
    return result


def _close_tools(
    *,
    vivado: VivadoSession | None,
    rw_worker: RwWorkerClient | None,
) -> dict[str, dict[str, str]]:
    results: dict[str, dict[str, str]] = {}
    if rw_worker is not None:
        try:
            rw_worker.close()
            results["rapidwright"] = {"status": "closed"}
        except Exception as exc:
            results["rapidwright"] = {
                "status": "close_failed",
                "error": _exception_summary(exc),
            }
    if vivado is not None:
        try:
            vivado.close()
            results["vivado"] = {"status": "closed"}
        except Exception as exc:
            results["vivado"] = {
                "status": "close_failed",
                "error": _exception_summary(exc),
            }
    return results


def _apply_generated_dcp_cleanup(
    *,
    official_output: Path,
    scratch_root: Path,
    case_output_dir: Path,
    case_work_dir: Path,
    save_output_dcp: bool,
) -> DcpCleanupResult:
    removed: list[Path] = []
    retained: list[Path] = []
    errors: list[dict[str, str]] = []
    allowed_roots = (case_output_dir, case_work_dir)
    if save_output_dcp:
        retained.extend(existing_checkpoint_bundle_paths(official_output))
    else:
        removed.extend(
            discard_checkpoint_bundle_safely(
                official_output,
                label="official_output",
                allowed_roots=allowed_roots,
                errors=errors,
            )
        )
    removed.extend(
        discard_directory_safely(
            scratch_root,
            label="scratch_root",
            allowed_roots=(case_work_dir,),
            errors=errors,
        )
    )
    return DcpCleanupResult(
        removed_paths=tuple(sorted(set(removed))),
        retained_paths=tuple(sorted(set(retained))),
        errors=tuple(errors),
    )


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _exception_summary(exc: BaseException) -> str:
    return f"{exc.__class__.__name__}: {exc}"


def _print_case_record(record: dict[str, Any]) -> None:
    print(f"Case {record['case_index']}/{record['case_total']}: {record['case_name']}")
    print(f"Status: {record['status']}")
    print(f"Elapsed: {record['elapsed_sec']:.3f}s")
    print(f"Artifacts: {record['artifact_dir']}")
    if record.get("timeline_md"):
        print(f"Timeline: {record['timeline_md']}")
    if record.get("timeline_json"):
        print(f"Timeline JSON: {record['timeline_json']}")
    timeline_summary = record.get("timeline_summary")
    if isinstance(timeline_summary, dict):
        top_events = timeline_summary.get("top_events_by_duration")
        if isinstance(top_events, list) and top_events:
            first = top_events[0]
            print(
                "Slowest timeline event: "
                f"{first.get('event_type')} "
                f"{first.get('duration_sec')}s"
            )
    producer_statuses = record.get("producer_statuses", {})
    seed_pool_status = record.get("path_group_seed_pool_export")
    if isinstance(seed_pool_status, dict):
        print(
            "Path-group seed pool: "
            f"paths={seed_pool_status.get('seed_path_count')}, "
            f"worst_slack_ns={seed_pool_status.get('worst_slack_ns')}, "
            "filtered_non_failing="
            f"{seed_pool_status.get('filtered_non_failing_path_count')}"
        )
    branch_status = record.get("path_group_branch_extraction")
    if isinstance(branch_status, dict):
        print(
            "Path-group branch extraction: "
            f"segments={branch_status.get('requested_segment_count')}, "
            f"resolved={branch_status.get('resolved_segment_count')}, "
            f"unresolved={branch_status.get('unresolved_segment_count')}"
        )
    anchor_status = record.get("path_group_anchor_resolution")
    if isinstance(anchor_status, dict):
        print(
            "Path-group anchor resolution: "
            f"anchors={anchor_status.get('anchor_count')}, "
            f"usable={anchor_status.get('usable_anchor_count')}, "
            f"unusable={anchor_status.get('unusable_anchor_count')}"
        )
    clustering_status = record.get("path_group_branch_clustering")
    if isinstance(clustering_status, dict):
        print(
            "Path-group branch clustering: "
            f"groups={clustering_status.get('generated_groups')}/"
            f"{clustering_status.get('requested_groups')}, "
            f"clustered={clustering_status.get('clustered_group_count')}, "
            "fallbacks="
            f"{clustering_status.get('exact_seed_boundary_fallback_count')}"
        )
    object_fallback_status = record.get("path_group_object_fallback")
    if isinstance(object_fallback_status, dict):
        print(
            "Path-group object fallback: "
            f"groups={object_fallback_status.get('generated_groups')}/"
            f"{object_fallback_status.get('requested_groups')}, "
            "object_fallback_clusters="
            f"{object_fallback_status.get('object_fallback_clustered_group_count')}, "
            "attempts="
            f"{object_fallback_status.get('object_fallback_attempt_count')}"
        )
    generated_tcl_status = record.get("path_group_generated_tcl")
    if isinstance(generated_tcl_status, dict):
        print(
            "Path-group generated Tcl: "
            f"groups={generated_tcl_status.get('group_count')}, "
            f"source_schema={generated_tcl_status.get('source_group_schema')}"
        )
    tcl_resolution_status = record.get("path_group_tcl_resolution")
    if isinstance(tcl_resolution_status, dict):
        print(
            "Path-group Tcl resolution: "
            f"status={tcl_resolution_status.get('status')}, "
            f"groups={tcl_resolution_status.get('group_count')}, "
            f"ok={tcl_resolution_status.get('ok_group_count')}, "
            f"failed={tcl_resolution_status.get('failed_group_count')}"
        )
    checkpoint_status = record.get("path_group_seed_clustering_checkpoint")
    if isinstance(checkpoint_status, dict):
        print(
            "Path-group seed clustering checkpoint: "
            f"status={checkpoint_status.get('status')}, "
            f"failing_seeds={checkpoint_status.get('failing_seed_count')}, "
            f"groups={checkpoint_status.get('generated_group_count')}, "
            "pg_auto_0_absolute_worst="
            f"{checkpoint_status.get('pg_auto_0_contains_absolute_worst')}, "
            f"tcl_resolution={checkpoint_status.get('tcl_resolution_status')}"
        )
    if isinstance(producer_statuses, dict):
        vivado_status = producer_statuses.get(contracts.VIVADO_CRITICAL_PATHS_ARTIFACT)
        if isinstance(vivado_status, dict):
            source_limits = vivado_status.get("source_limit_summary")
            if isinstance(source_limits, dict):
                print(
                    "Vivado path object caps: "
                    f"pins_truncated={source_limits.get('paths_with_truncated_ordered_pins')}, "
                    f"cells_truncated={source_limits.get('paths_with_truncated_ordered_cells')}, "
                    f"branches_truncated={source_limits.get('paths_with_truncated_branch_records')}"
                )
                branch_extraction = source_limits.get("branch_extraction")
                if isinstance(branch_extraction, dict):
                    print(
                        "Vivado branch budgets: "
                        "branch_pair_budget_paths="
                        f"{branch_extraction.get('paths_with_branch_pair_scan_budget_reached')}, "
                        "segment_budget_paths="
                        f"{branch_extraction.get('paths_with_segment_fallback_budget_reached')}, "
                        "segment_fallbacks_skipped="
                        f"{branch_extraction.get('total_segment_fallback_skipped_by_budget')}"
                    )
        candidate_status = producer_statuses.get(
            contracts.CANDIDATE_PATH_GROUP_SNAPSHOT_ARTIFACT
        )
        if isinstance(candidate_status, dict):
            print(
                "Candidate source-limited groups: "
                f"{candidate_status.get('source_limited_vivado_path_group_count')}"
            )
            payload_summary = candidate_status.get("mapping_payload_limit_summary")
            if isinstance(payload_summary, dict):
                print(
                    "RapidWright payload caps: "
                    "payload_limited_groups="
                    f"{payload_summary.get('groups_with_payload_limited_mapping')}, "
                    "omitted_paths="
                    f"{payload_summary.get('total_omitted_representative_paths')}, "
                    "omitted_objects="
                    f"{payload_summary.get('total_omitted_ordered_pins')}/"
                    f"{payload_summary.get('total_omitted_ordered_cells')}/"
                    f"{payload_summary.get('total_omitted_ordered_nets')}, "
                    "omitted_branch_observations="
                    f"{payload_summary.get('total_omitted_route_branch_observations')}"
                )
        enrichment_status = producer_statuses.get(
            contracts.RAPIDWRIGHT_ENRICHMENT_ARTIFACT
        )
        if isinstance(enrichment_status, dict):
            route_eval = enrichment_status.get("route_branch_evaluation_summary")
            if isinstance(route_eval, dict):
                print(
                    "RapidWright route branch evaluation: "
                    "limited_groups="
                    f"{route_eval.get('groups_with_route_branch_evaluation_limit')}, "
                    "evaluation_limited="
                    f"{route_eval.get('evaluation_limited')}, "
                    "candidates="
                    f"{route_eval.get('total_candidate_branches')}, "
                    "evaluated="
                    f"{route_eval.get('total_candidate_evaluation_count')}, "
                    "omitted_before_eval="
                    f"{route_eval.get('total_candidates_omitted_before_evaluation')}, "
                    "emitted="
                    f"{route_eval.get('total_emitted_branches')}, "
                    "limit="
                    f"{route_eval.get('candidate_evaluation_limit')}"
                )
            route_geometry = enrichment_status.get("route_geometry_limit_summary")
            if isinstance(route_geometry, dict):
                print(
                    "RapidWright route geometry: "
                    "limited_groups="
                    f"{route_geometry.get('groups_with_route_geometry_limit')}, "
                    "route_geometry_limited="
                    f"{route_geometry.get('route_geometry_limited')}, "
                    "full="
                    f"{route_geometry.get('total_full_route_geometry_branches')}, "
                    "partial="
                    f"{route_geometry.get('total_partial_route_geometry_branches')}, "
                    "net_pip_limited="
                    f"{route_geometry.get('total_net_pip_limited_branches')}, "
                    "walk_limited="
                    f"{route_geometry.get('total_branch_walk_limited_branches')}, "
                    "unavailable="
                    f"{route_geometry.get('total_route_geometry_unavailable_branches')}, "
                    "budgets="
                    f"{route_geometry.get('max_net_pips_for_branch_geometry')}/"
                    f"{route_geometry.get('max_branch_walk_pips')}"
                )
            route_pressure_cache = enrichment_status.get("route_pressure_cache_summary")
            if isinstance(route_pressure_cache, dict):
                print(
                    "RapidWright route pressure cache: "
                    "status="
                    f"{route_pressure_cache.get('cache_status')}, "
                    "lookup="
                    f"{route_pressure_cache.get('cache_lookup_status')}, "
                    "hit_count="
                    f"{route_pressure_cache.get('cache_hit_count')}, "
                    "miss_count="
                    f"{route_pressure_cache.get('cache_miss_count')}, "
                    "computed_count="
                    f"{route_pressure_cache.get('computed_count')}, "
                    "regions="
                    f"{route_pressure_cache.get('emitted_region_count')}, "
                    "scope="
                    f"{route_pressure_cache.get('scope')}"
                )
            fanout_limits = enrichment_status.get("fanout_limit_summary")
            if isinstance(fanout_limits, dict):
                print(
                    "RapidWright fanout budgets: "
                    "eval_limited_groups="
                    f"{fanout_limits.get('groups_with_hot_net_evaluation_limit')}, "
                    "sink_scan_limited_groups="
                    f"{fanout_limits.get('groups_with_sink_scan_limit')}, "
                    "candidates="
                    f"{fanout_limits.get('total_hot_net_candidates')}, "
                    "evaluated="
                    f"{fanout_limits.get('total_hot_net_evaluation_count')}, "
                    "omitted_before_sink_scan="
                    f"{fanout_limits.get('total_hot_nets_omitted_before_sink_scan')}, "
                    "exact/sampled/skipped/unavailable="
                    f"{fanout_limits.get('total_sink_scan_exact_hot_nets')}/"
                    f"{fanout_limits.get('total_sink_scan_sampled_hot_nets')}/"
                    f"{fanout_limits.get('total_sink_scan_skipped_hot_nets')}/"
                    f"{fanout_limits.get('total_sink_scan_unavailable_hot_nets')}, "
                    "budgets="
                    f"{fanout_limits.get('hot_net_evaluation_limit')}/"
                    f"{fanout_limits.get('max_hot_net_sink_pins')}"
                )
    route_pressure_cache_smoke = record.get("route_pressure_cache_smoke")
    if isinstance(route_pressure_cache_smoke, dict):
        print(
            "Route pressure cache smoke: "
            f"status={route_pressure_cache_smoke.get('status')}, "
            f"hits={route_pressure_cache_smoke.get('cache_hit_count')}, "
            f"misses={route_pressure_cache_smoke.get('cache_miss_count')}, "
            f"computed={route_pressure_cache_smoke.get('computed_count')}"
        )
    cleanup = record["dcp_cleanup"]
    print(
        "DCP cleanup: "
        f"removed={len(cleanup['removed_paths'])}, "
        f"retained={len(cleanup['retained_paths'])}, "
        f"errors={len(cleanup['errors'])}"
    )
    if "failure" in record:
        print(f"Failure: {record['failure']['operation']}: {record['failure']['error']}")


if __name__ == "__main__":
    raise SystemExit(main())
