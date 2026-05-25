from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable, Mapping

from fpl26_agent.runtime.compat import RunSummary
from fpl26_agent.utils.json_io import write_json_atomic

try:
    from .paths import ScenarioRunPaths
    from .tool_tracing import empty_tool_call_summary
except ImportError:  # pragma: no cover - direct script loading path
    from paths import ScenarioRunPaths
    from tool_tracing import empty_tool_call_summary


def write_scenario_contract_files(
    paths: ScenarioRunPaths,
    events: list[dict[str, Any]],
    record: dict[str, Any],
    *,
    result: RunSummary | None,
) -> None:
    paths.output_root.mkdir(parents=True, exist_ok=True)
    paths.artifact_root.mkdir(parents=True, exist_ok=True)
    write_json_atomic(paths.scenario_summary_json, record)
    write_jsonl(paths.timeline_jsonl, events)
    write_jsonl(paths.candidates_jsonl, record.get("candidate_results") or [])
    write_json_atomic(paths.metrics_before_json, metrics_before_record(result))
    write_json_atomic(paths.metrics_after_json, metrics_after_record(result))
    write_jsonl(paths.planner_trace_jsonl, planner_trace_records(record, result))
    write_json_atomic(paths.tool_calls_json, record.get("event_counts") or empty_tool_call_summary())


def write_jsonl(path: Path, records: Iterable[Mapping[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(json_ready(dict(record)), sort_keys=True))
            handle.write("\n")


def metrics_before_record(result: RunSummary | None) -> dict[str, Any]:
    if result is None:
        return {"available": False, "reason": "dry_run_or_controller_not_completed"}
    if result.baseline_metrics is None:
        return {"available": False, "reason": "baseline_metrics_unavailable"}
    return {
        "available": True,
        "source": "baseline.contest_metrics",
        "metrics": result.baseline_metrics,
    }


def metrics_after_record(result: RunSummary | None) -> dict[str, Any]:
    if result is None:
        return {"available": False, "reason": "dry_run_or_controller_not_completed"}
    metrics = result.current_metrics or result.final_metrics
    if metrics is None:
        return {"available": False, "reason": "current_best_metrics_unavailable"}
    return {
        "available": True,
        "source": "current_best_metrics",
        "metrics": metrics,
    }


def planner_trace_records(
    record: Mapping[str, Any],
    result: RunSummary | None,
) -> list[dict[str, Any]]:
    trace = [
        {
            "trace_type": "scenario_selection",
            "planner": record.get("planner"),
            "runtime": record.get("runtime"),
            "scenario": record.get("scenario"),
            "action_id": record.get("action_id"),
            "selected_action_spec": record.get("selected_action_spec"),
            "dry_run": record.get("dry_run", False),
        }
    ]
    trace.extend(dict(decision) for decision in record.get("planner_decisions") or [])
    if result is None:
        reason = "planner_stopped_before_runtime" if record.get("stop_reason") == "planner_no_action" else "dry_run_or_runtime_not_completed"
        trace.append(
            {
                "trace_type": "planner_result",
                "available": False,
                "reason": reason,
            }
        )
        return trace
    trace.append(
        {
            "trace_type": (
                "runtime_loop_policy_admission"
                if record.get("runtime") == "loop"
                else "runtime_adapter_admission"
            ),
            "admissions": list(result.admissions),
        }
    )
    trace.append(
        {
            "trace_type": (
                "runtime_loop_iterations"
                if record.get("runtime") == "loop"
                else "runtime_adapter_iterations"
            ),
            "ranked_actions": list(result.ranked_actions),
            "iterations": [
                iteration.to_json_dict() if hasattr(iteration, "to_json_dict") else dict(iteration)
                for iteration in result.iterations
            ],
        }
    )
    planner_records = (
        result.artifacts.get("planner_records", ())
        if isinstance(result.artifacts, Mapping)
        else ()
    )
    for item in planner_records:
        if isinstance(item, Mapping):
            trace.append(dict(item))
    return trace


def write_scenario_summary(path: Path, events: list[dict[str, Any]], record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    durations = duration_totals(events)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(f"# Control Loop Scenario Summary: `{record['benchmark_id']}` / `{record['scenario']}`\n\n")
        handle.write(f"- Status: `{record['status']}`\n")
        handle.write(f"- Input DCP: `{record['input_dcp']}`\n")
        handle.write(f"- Official output: `{record['official_output']}`\n")
        handle.write(f"- DCP retention: `{json.dumps(json_ready(record.get('dcp_retention')), sort_keys=True)}`\n")
        handle.write(f"- DCP cleanup: `{json.dumps(json_ready(record.get('dcp_cleanup')), sort_keys=True)}`\n")
        handle.write(f"- Timeline: `{record['timeline_md']}`\n")
        handle.write(f"- Candidates: `{record['candidate_count']}`\n")
        handle.write(f"- Promoted: `{record['promoted_count'] if record['promoted_count'] is not None else ''}`\n")
        handle.write(f"- Detour plan calls: `{record['event_counts']['rw_detour_move_plan_call_count']}`\n")
        handle.write(f"- Detour apply calls: `{record['event_counts']['rw_detour_move_apply_call_count']}`\n")
        if record["failures"]:
            handle.write(f"- Failures: `{'; '.join(record['failures'])}`\n")
        if record["warnings"]:
            handle.write(f"- Warnings: `{'; '.join(record['warnings'])}`\n")
        tool_state = record.get("tool_state_evidence") or {}
        if tool_state:
            handle.write("\n## Tool State Evidence\n\n")
            for key in (
                "before_action_state",
                "after_action_state",
                "final_state",
                "reload_counts",
                "restore_count",
                "promote_count",
            ):
                handle.write(f"- `{key}`: `{json.dumps(json_ready(tool_state.get(key)), sort_keys=True)}`\n")
        handle.write("\n## Timing Buckets\n\n")
        handle.write("| Bucket | Duration(s) |\n")
        handle.write("|---|---:|\n")
        for key, value in durations.items():
            handle.write(f"| `{key}` | {value:.3f} |\n")
        handle.write("\n## Candidate Outcomes\n\n")
        if not record["candidate_results"]:
            handle.write("No candidate reached promotion gate.\n")
        else:
            handle.write("| Candidate | Action | Outcome | Delta Fmax MHz | Equivalence | Reject Reason |\n")
            handle.write("|---|---|---|---:|---|---|\n")
            for candidate in record["candidate_results"]:
                handle.write(
                    f"| `{candidate['candidate_id']}` | `{candidate['action_id']}` | "
                    f"{candidate['outcome']} | {float(candidate['delta_fmax_mhz']):.6f} | "
                    f"{candidate['equivalence_outcome']} | {candidate['rejection_reason'] or ''} |\n"
                )
        handle.write("\n## Detour Movement Calls\n\n")
        plan_calls = record["event_counts"]["rw_detour_move_plan_calls"]
        apply_calls = record["event_counts"]["rw_detour_move_apply_calls"]
        if not plan_calls and not apply_calls:
            handle.write("No detour movement worker calls were issued.\n")
        else:
            handle.write("| Kind | Status | Plan Digest | Scope Digest | Moved | Impacted Nets | Repair Nets | Target | Reason | Evidence | Artifact |\n")
            handle.write("|---|---|---|---|---:|---:|---:|---|---|---|---|\n")
            for call in plan_calls:
                handle.write(detour_call_markdown_row("plan", call))
            for call in apply_calls:
                handle.write(detour_call_markdown_row("apply", call))


def duration_totals(events: list[dict[str, Any]]) -> dict[str, float]:
    buckets = {
        "vivado_startup": ("tool.startup.end", lambda event: event.get("tool") == "vivado"),
        "rapidwright_startup": ("tool.startup.end", lambda event: event.get("tool") == "rapidwright"),
        "vivado_open_checkpoint": ("vivado.open_checkpoint", lambda event: True),
        "rapidwright_reload": ("rapidwright.reload_from", lambda event: True),
        "contest_timing_and_paths": ("vivado.contest_clock_and_critical_paths", lambda event: True),
        "contest_timing": ("vivado.contest_clock", lambda event: True),
        "critical_paths": ("vivado.critical_paths", lambda event: True),
        "fast_gate": ("vivado.fast_gate", lambda event: True),
        "rw_feature_extraction": ("baseline.rw.feature_snapshot", lambda event: True),
        "rw_detour_move_plan": (
            "rapidwright.detour_move.plan.end",
            lambda event: True,
        ),
        "rw_detour_move_apply": (
            "rapidwright.detour_move.apply.end",
            lambda event: True,
        ),
        "recipe_execution": ("recipe.execute.end", lambda event: True),
        "candidate_save": ("candidate.saved", lambda event: True),
        "equivalence_current_edif": ("equivalence.logical_edif.current_export", lambda event: True),
        "equivalence_path_edif": ("equivalence.logical_edif.path_export", lambda event: True),
        "artifact_writes": ("candidate.artifact.write", lambda event: True),
        "recipe_provenance_writes": ("recipe.provenance.written", lambda event: True),
        "movement_proof_writes": (
            "movement.proof.written",
            lambda event: True,
        ),
        "runtime_compat_total": ("runtime.compat.end", lambda event: True),
    }
    totals: dict[str, float] = {}
    for bucket, (event_type, predicate) in buckets.items():
        totals[bucket] = sum(
            float(event.get("duration_sec") or 0.0)
            for event in events
            if event.get("event_type") == event_type and predicate(event)
        )
    return totals


def detour_call_markdown_row(kind: str, call: Mapping[str, Any]) -> str:
    target = ""
    if call.get("target_site") or call.get("target_bel"):
        target = f"{call.get('target_site') or ''}/{call.get('target_bel') or ''}"
    reason = call.get("rejection_reason") or call.get("failure_reason_code") or ""
    evidence = planner_rejection_evidence_text(call)
    return (
        f"| `{kind}` | `{call.get('status') or ''}` | "
        f"`{call.get('plan_digest') or ''}` | `{call.get('scope_digest') or ''}` | "
        f"{call.get('moved_cell_count') or 0} | "
        f"{call.get('impacted_net_count') or 0} | "
        f"{call.get('repair_net_count') or 0} | "
        f"`{target}` | `{compact_error(reason)}` | "
        f"`{compact_error(evidence)}` | "
        f"`{call.get('result_artifact') or ''}` |\n"
    )


def planner_rejection_evidence_text(call: Mapping[str, Any]) -> str:
    rejected_counts = call.get("rejected_counts_by_reason")
    if isinstance(rejected_counts, Mapping) and rejected_counts:
        parts = [
            f"{key}:{value}"
            for key, value in sorted(rejected_counts.items())
            if isinstance(value, int) and value > 0
        ]
        if parts:
            return ", ".join(parts)
    bucket_summary = call.get("placement_bucket_summary")
    if isinstance(bucket_summary, Mapping):
        considered = bucket_summary.get("placement_targets_considered")
        legal = bucket_summary.get("placement_targets_legal")
        rejected = bucket_summary.get("placement_targets_rejected")
        if isinstance(considered, int) and considered > 0:
            return (
                "placement_targets="
                f"considered:{considered}, legal:{legal or 0}, rejected:{rejected or 0}"
            )
    return ""


def compact_error(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).replace("\n", " ")
    text = text.replace("|", "\\|")
    return text if len(text) <= 180 else text[:177] + "..."


def json_ready(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(key): json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_ready(item) for item in value]
    if hasattr(value, "to_dict"):
        return value.to_dict()
    return value
