from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

try:
    from .artifacts import write_scenario_contract_files, write_scenario_summary
    from .dcp_retention import DcpCleanupResult, DcpRetentionOptions
    from .manifest import ScenarioSpec
    from .paths import ScenarioRunPaths
    from .tool_tracing import empty_tool_call_summary
except ImportError:  # pragma: no cover - direct script loading path
    from artifacts import write_scenario_contract_files, write_scenario_summary
    from dcp_retention import DcpCleanupResult, DcpRetentionOptions
    from manifest import ScenarioSpec
    from paths import ScenarioRunPaths
    from tool_tracing import empty_tool_call_summary


@dataclass(frozen=True)
class SafetyClassification:
    status: str
    failures: tuple[str, ...]
    warnings: tuple[str, ...] = ()


def run_dry_scenario(
    *,
    dcp_path: Path,
    benchmark_id: str,
    scenario_spec: ScenarioSpec,
    started: float,
    run_id: str,
    paths: ScenarioRunPaths,
    timeline,
    dry_run: bool = True,
    planner_traces: tuple[dict[str, Any], ...] = (),
    selected_action_spec: Mapping[str, Any] | None = None,
    dcp_retention: DcpRetentionOptions = DcpRetentionOptions(),
    stop_reason: str = "dry_run",
    warnings: tuple[str, ...] = ("dry_run_no_fpga_tools_executed",),
    event_type: str = "dry_run.scenario",
) -> dict[str, Any]:
    paths.output_root.mkdir(parents=True, exist_ok=True)
    paths.artifact_root.mkdir(parents=True, exist_ok=True)
    timeline.event(
        event_type,
        details={
            "planner": scenario_spec.planner,
            "runtime": scenario_spec.runtime,
            "action_id": scenario_spec.action_id,
            "selected_action_spec": None if selected_action_spec is None else dict(selected_action_spec),
            "message": "no_vivado_or_rapidwright_executed",
            "planner_trace": list(planner_traces),
            "dcp_retention": dcp_retention.to_json_dict(),
        },
    )
    classification = SafetyClassification(
        status="succeeded",
        failures=(),
        warnings=warnings,
    )
    elapsed = time.perf_counter() - started
    event_counts = empty_tool_call_summary()
    tool_state = _tool_state_evidence(event_counts)
    record = {
        "record_type": "dcp_scenario",
        "run_id": run_id,
        "benchmark_id": benchmark_id,
        "scenario": scenario_spec.id,
        "planner": scenario_spec.planner,
        "runtime": scenario_spec.runtime,
        "action_id": scenario_spec.action_id,
        "selected_action_spec": None if selected_action_spec is None else dict(selected_action_spec),
        "dry_run": dry_run,
        "dcp_retention": dcp_retention.to_json_dict(),
        "dcp_cleanup": DcpCleanupResult().to_json_dict(),
        "input_dcp": str(dcp_path),
        "status": classification.status,
        "failures": list(classification.failures),
        "warnings": list(classification.warnings),
        "elapsed_sec": elapsed,
        "failure_stage": None,
        "error": None,
        "traceback": None,
        "output_root": str(paths.output_root),
        "official_output": str(paths.official_output),
        "timeline_json": str(paths.timeline_json),
        "timeline_md": str(paths.timeline_md),
        "timeline_jsonl": str(paths.timeline_jsonl),
        "candidates_jsonl": str(paths.candidates_jsonl),
        "metrics_before_json": str(paths.metrics_before_json),
        "metrics_after_json": str(paths.metrics_after_json),
        "planner_trace_jsonl": str(paths.planner_trace_jsonl),
        "tool_calls_json": str(paths.tool_calls_json),
        "scenario_summary_json": str(paths.scenario_summary_json),
        "scenario_summary_md": str(paths.scenario_summary_md),
        "input_before": None,
        "input_after": None,
        "final_official": None,
        "candidate_count": 0,
        "promoted_count": 0,
        "stop_reason": stop_reason,
        "event_counts": event_counts,
        "tool_state_evidence": tool_state,
        "resources": None,
        "surviving_scratch_paths": [],
        "preserved_candidate_paths": [],
        "lifecycle_working_best_paths": [],
        "candidate_results": [],
        "recipe_provenance_artifact_paths": [],
        "movement_proof_artifact_paths": [],
        "planner_decisions": list(planner_traces),
        "timestamp_utc": _now_utc(),
    }
    timeline.event(
        "dcp.final_verification",
        status=classification.status,
        details={
            "classification": {
                "status": classification.status,
                "failures": [],
                "warnings": list(classification.warnings),
            },
            "dry_run": True,
            "tool_state_evidence": tool_state,
        },
    )
    timeline.event(
        "dcp.end",
        status=classification.status,
        duration_sec=elapsed,
        details={"total_elapsed_sec": elapsed, "conclusion": _conclusion_for(classification)},
    )
    write_scenario_contract_files(paths, timeline.events, record, result=None)
    write_scenario_summary(paths.scenario_summary_md, timeline.events, record)
    return record


def _tool_state_evidence(event_counts: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "before_action_state": {
            "available": False,
            "reason": "runtime_did_not_emit_tool_state_snapshot",
        },
        "after_action_state": {
            "available": False,
            "reason": "runtime_did_not_emit_tool_state_snapshot",
        },
        "final_state": {
            "available": False,
            "reason": "runtime_did_not_emit_tool_state_snapshot",
        },
        "reload_counts": {
            "available": True,
            "vivado": int(event_counts.get("vivado_open_checkpoint_count") or 0),
            "rapidwright": int(event_counts.get("rw_reload_count") or 0),
            "source": "benchmark_tool_call_counters",
        },
        "restore_count": {
            "available": False,
            "value": None,
            "reason": "runtime_did_not_emit_restore_counter",
        },
        "promote_count": {
            "available": False,
            "value": 0,
            "source": "dry_run",
        },
    }


def _conclusion_for(classification: SafetyClassification) -> str:
    if classification.status == "succeeded":
        return "benchmark_scenario_succeeded"
    return "benchmark_scenario_failed: " + "; ".join(classification.failures)


def _now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()
