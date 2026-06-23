from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable, Mapping

from fpl26_agent.diagnostics.policy import RunDiagnosticsPolicy
from fpl26_agent.runtime.results import RuntimeRunResult as RunSummary
from fpl26_agent.types import ActionId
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
    diagnostics_policy: RunDiagnosticsPolicy | None = None,
) -> None:
    diagnostics_policy = diagnostics_policy or RunDiagnosticsPolicy.from_profile("benchmark")
    paths.output_root.mkdir(parents=True, exist_ok=True)
    paths.artifact_root.mkdir(parents=True, exist_ok=True)
    write_json_atomic(paths.scenario_summary_json, record)
    write_jsonl(
        paths.timeline_jsonl,
        timeline_records(events, diagnostics_policy=diagnostics_policy),
    )
    write_jsonl(paths.candidates_jsonl, record.get("candidate_results") or [])
    write_jsonl(paths.custom_action_failures_jsonl, record.get("custom_action_failures") or [])
    write_json_atomic(paths.metrics_before_json, metrics_before_record(result))
    write_json_atomic(paths.metrics_after_json, metrics_after_record(result))
    write_jsonl(
        paths.planner_trace_jsonl,
        planner_trace_records(record, result, diagnostics_policy=diagnostics_policy),
    )
    write_json_atomic(
        paths.tool_calls_json,
        record.get("event_counts") or empty_tool_call_summary(),
    )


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
    *,
    diagnostics_policy: RunDiagnosticsPolicy | None = None,
) -> list[dict[str, Any]]:
    diagnostics_policy = diagnostics_policy or RunDiagnosticsPolicy.from_profile("benchmark")
    if not diagnostics_policy.runtime.include_planner_trace:
        return compact_planner_trace_records(record, result)
    trace = [
        {
            "trace_type": "scenario_selection",
            "controller": record.get("controller"),
            "planner": record.get("planner"),
            "runtime": record.get("runtime"),
            "scenario": record.get("scenario"),
            "action_id": record.get("action_id"),
            "selected_action_spec": record.get("selected_action_spec"),
            "dry_run": record.get("dry_run", False),
        }
    ]
    trace.extend(dict(decision) for decision in record.get("planner_decisions") or [])
    for item in record.get("boundary_request_trace") or []:
        if isinstance(item, Mapping):
            trace.append({"trace_type": "boundary_request", **dict(item)})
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
            "trace_type": "runtime_loop_policy_admission",
            "admissions": list(result.admissions),
        }
    )
    trace.append(
        {
            "trace_type": "runtime_loop_iterations",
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


def write_scenario_summary(
    path: Path,
    events: list[dict[str, Any]],
    record: dict[str, Any],
    *,
    diagnostics_policy: RunDiagnosticsPolicy | None = None,
) -> None:
    diagnostics_policy = diagnostics_policy or RunDiagnosticsPolicy.from_profile("benchmark")
    path.parent.mkdir(parents=True, exist_ok=True)
    durations = duration_totals(events)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(f"# Control Loop Scenario Summary: `{record['benchmark_id']}` / `{record['scenario']}`\n\n")
        handle.write(f"- Status: `{record['status']}`\n")
        handle.write(f"- Input DCP: `{record['input_dcp']}`\n")
        handle.write(f"- Official output: `{record['official_output']}`\n")
        handle.write(f"- DCP retention: `{json.dumps(json_ready(record.get('dcp_retention')), sort_keys=True)}`\n")
        if record.get("controller"):
            handle.write(f"- Controller: `{record.get('controller')}`\n")
        handle.write(f"- DCP cleanup: `{json.dumps(json_ready(record.get('dcp_cleanup')), sort_keys=True)}`\n")
        handle.write(f"- Timeline: `{record['timeline_md']}`\n")
        if record.get("llm_conversations_jsonl"):
            handle.write(f"- LLM conversations: `{record['llm_conversations_jsonl']}`\n")
        handle.write(f"- Candidates: `{record['candidate_count']}`\n")
        handle.write(f"- Custom action failures: `{record.get('custom_action_failure_count', 0)}`\n")
        handle.write(f"- Custom action failures JSONL: `{record.get('custom_action_failures_jsonl')}`\n")
        handle.write(f"- Promoted: `{record['promoted_count'] if record['promoted_count'] is not None else ''}`\n")
        handle.write(f"- Accepted neutral: `{record.get('accepted_neutral_count') if record.get('accepted_neutral_count') is not None else ''}`\n")
        handle.write(f"- Legacy detour worker plan calls: `{record['event_counts']['rw_detour_move_plan_call_count']}`\n")
        handle.write(f"- Legacy detour worker apply calls: `{record['event_counts']['rw_detour_move_apply_call_count']}`\n")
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
                "accepted_neutral_count",
            ):
                handle.write(f"- `{key}`: `{json.dumps(json_ready(tool_state.get(key)), sort_keys=True)}`\n")
        boundary_trace = record.get("boundary_request_trace") or []
        if boundary_trace:
            handle.write("\n## Planner Boundary Requests\n\n")
            handle.write("| # | Request | Class | Handler | OK | Group Source | Action |\n")
            handle.write("|---:|---|---|---|---|---|---|\n")
            for item in boundary_trace:
                if not isinstance(item, Mapping):
                    continue
                action = item.get("action_id")
                planned = item.get("planned_action")
                if isinstance(planned, Mapping):
                    action = planned.get("action_id") or action
                handle.write(
                    f"| {item.get('request_index')} | "
                    f"`{item.get('request_kind')}` | "
                    f"`{item.get('request_class')}` | "
                    f"`{item.get('handled_by')}` | "
                    f"`{item.get('ok')}` | "
                    f"`{item.get('group_id_source') or ''}` | "
                    f"`{action or ''}` |\n"
                )
        handle.write("\n## Timing Buckets\n\n")
        handle.write("| Bucket | Duration(s) |\n")
        handle.write("|---|---:|\n")
        for key, value in durations.items():
            handle.write(f"| `{key}` | {value:.3f} |\n")
        handle.write("\n## Candidate Outcomes\n\n")
        if not record["candidate_results"]:
            handle.write("No candidate reached promotion gate.\n")
        else:
            handle.write("| Candidate | Action | Detail | Outcome | Delta Fmax MHz | Equivalence | Reject Reason |\n")
            handle.write("|---|---|---|---|---:|---|---|\n")
            for candidate in record["candidate_results"]:
                handle.write(
                    f"| `{candidate['candidate_id']}` | `{candidate['action_id']}` | "
                    f"`{candidate_action_detail(candidate)}` | "
                    f"{candidate['outcome']} | {float(candidate['delta_fmax_mhz']):.6f} | "
                    f"{candidate['equivalence_outcome']} | {candidate['rejection_reason'] or ''} |\n"
                )
        handle.write("\n## Custom Action Failures\n\n")
        custom_failures = record.get("custom_action_failures") or []
        if not custom_failures:
            handle.write("No custom recipe execution failures were recorded.\n")
        else:
            handle.write("| Iteration | Candidate | Action | Failure Reason |\n")
            handle.write("|---:|---|---|---|\n")
            for failure in custom_failures:
                handle.write(
                    f"| {failure.get('iteration', '')} | "
                    f"`{failure.get('candidate_id') or ''}` | "
                    f"`{failure.get('action_id') or ''}` | "
                    f"{compact_error(failure.get('failure_reason') or '')} |\n"
                )
        handle.write("\n## Legacy Detour Worker Calls\n\n")
        plan_calls = record["event_counts"]["rw_detour_move_plan_calls"]
        apply_calls = record["event_counts"]["rw_detour_move_apply_calls"]
        if not diagnostics_policy.benchmark.include_per_call_artifacts:
            plan_calls = []
            apply_calls = []
        if not plan_calls and not apply_calls:
            handle.write("No legacy detour worker calls were issued. New detour.move_menu recipe executions are listed in Candidate Outcomes.\n")
        else:
            handle.write("| Kind | Status | Plan Digest | Scope Digest | Moved | Impacted Nets | Repair Nets | Target | Reason | Evidence | Artifact |\n")
            handle.write("|---|---|---|---|---:|---:|---:|---|---|---|---|\n")
            for call in plan_calls:
                handle.write(detour_call_markdown_row("plan", call))
            for call in apply_calls:
                handle.write(detour_call_markdown_row("apply", call))


CUSTOM_RECIPE_ACTION_IDS = {
    ActionId.LOCAL_REPLACE.value,
    ActionId.LOAD_SPLIT.value,
    ActionId.HARDBLOCK_LUT_FF_CLONE.value,
    ActionId.HARDBLOCK_NEIGHBOUR_REPAIR.value,
    ActionId.DETOUR_MOVE_MENU.value,
    ActionId.ROUTE_REGION_REPAIR.value,
    ActionId.HARDBLOCK_INTERFACE_REROUTE.value,
}


def custom_action_failure_records(result: RunSummary | None) -> list[dict[str, Any]]:
    if result is None:
        return []
    attempts = _attempts_by_iteration_action(result)
    failures: list[dict[str, Any]] = []
    for record in _planner_records(result):
        if record.get("trace_type") != "action_execution":
            continue
        execution = _execution_record(record)
        if not execution:
            continue
        action_id = _string_or_none(execution.get("action_id"))
        if action_id not in CUSTOM_RECIPE_ACTION_IDS:
            continue
        failure_reason = _string_or_none(execution.get("failure_reason"))
        if execution.get("mutated") is not False or not failure_reason:
            continue
        iteration = _int_or_none(record.get("iteration"))
        attempt = attempts.get((iteration, action_id), {})
        failures.append(
            {
                "iteration": iteration,
                "candidate_id": (
                    _string_or_none(execution.get("candidate_id"))
                    or _string_or_none(attempt.get("candidate_id"))
                ),
                "action_id": action_id,
                "failure_reason": failure_reason,
                "outcome": _string_or_none(attempt.get("outcome")),
                "rejection_reason": _string_or_none(attempt.get("rejection_reason")),
                "candidate_path": _string_or_none(execution.get("candidate_path")),
                "provenance_path": _string_or_none(execution.get("provenance_path")),
                "movement_proof_path": _string_or_none(execution.get("movement_proof_path")),
                "action_params": dict(attempt.get("action_params") or {}),
            }
        )
    logged_candidates = {
        _string_or_none(record.get("candidate_id"))
        for record in failures
        if _string_or_none(record.get("candidate_id"))
    }
    for candidate in _candidate_records(result):
        action_id = _string_or_none(candidate.get("action_id"))
        candidate_id = _string_or_none(candidate.get("candidate_id"))
        if action_id not in CUSTOM_RECIPE_ACTION_IDS or candidate_id in logged_candidates:
            continue
        rejection_reason = _string_or_none(candidate.get("rejection_reason"))
        if (
            _string_or_none(candidate.get("outcome")) != "REJECTED"
            or not rejection_reason
            or _is_no_fmax_rejection(rejection_reason)
        ):
            continue
        failures.append(
            {
                "iteration": _int_or_none(candidate.get("iteration")),
                "candidate_id": candidate_id,
                "action_id": action_id,
                "failure_reason": rejection_reason,
                "outcome": _string_or_none(candidate.get("outcome")),
                "rejection_reason": rejection_reason,
                "candidate_path": _string_or_none(candidate.get("checkpoint_path")),
                "provenance_path": None,
                "movement_proof_path": None,
                "action_params": dict(candidate.get("action_params") or {}),
            }
        )
    return failures


def _planner_records(result: RunSummary) -> tuple[Mapping[str, Any], ...]:
    artifacts = result.artifacts if isinstance(result.artifacts, Mapping) else {}
    records = artifacts.get("planner_records") or ()
    return tuple(record for record in records if isinstance(record, Mapping))


def _candidate_records(result: RunSummary) -> tuple[Mapping[str, Any], ...]:
    return tuple(
        candidate
        for candidate in result.candidate_records
        if isinstance(candidate, Mapping)
    )


def _execution_record(record: Mapping[str, Any]) -> Mapping[str, Any]:
    execution = record.get("execution")
    if isinstance(execution, Mapping):
        return execution
    if record.get("execution_available") is True:
        return record
    return {}


def _attempts_by_iteration_action(
    result: RunSummary,
) -> dict[tuple[int | None, str | None], Mapping[str, Any]]:
    attempts: dict[tuple[int | None, str | None], Mapping[str, Any]] = {}
    for attempt in result.action_attempts:
        item = attempt.to_json_dict() if hasattr(attempt, "to_json_dict") else dict(attempt)
        attempts[(_int_or_none(item.get("iteration")), _string_or_none(item.get("action_id")))] = item
    return attempts


def _string_or_none(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value)
    return text if text else None


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _is_no_fmax_rejection(reason: str) -> bool:
    normalized = reason.strip().lower()
    return normalized == "no_contest_fmax_gain" or "no_fmax_gain" in normalized


def timeline_records(
    events: list[dict[str, Any]],
    *,
    diagnostics_policy: RunDiagnosticsPolicy,
) -> list[dict[str, Any]]:
    if diagnostics_policy.benchmark.include_case_timeline:
        return [dict(event) for event in events]
    return [
        {
            "event_index": event.get("event_index"),
            "event_type": event.get("event_type"),
            "timestamp_utc": event.get("timestamp_utc"),
            "elapsed_since_dcp_start_sec": event.get("elapsed_since_dcp_start_sec"),
            "duration_sec": event.get("duration_sec"),
            "status": event.get("status"),
            "error_class": event.get("error_class"),
            "diagnostics": "details_omitted_by_policy",
        }
        for event in events
    ]


def compact_planner_trace_records(
    record: Mapping[str, Any],
    result: RunSummary | None,
) -> list[dict[str, Any]]:
    trace = [
        {
            "trace_type": "scenario_selection",
            "controller": record.get("controller"),
            "planner": record.get("planner"),
            "runtime": record.get("runtime"),
            "scenario": record.get("scenario"),
            "action_id": record.get("action_id"),
            "selected_action_id": (
                (record.get("selected_action_spec") or {}).get("action_id")
                if isinstance(record.get("selected_action_spec"), Mapping)
                else None
            ),
            "dry_run": record.get("dry_run", False),
        }
    ]
    for decision in record.get("planner_decisions") or []:
        if not isinstance(decision, Mapping):
            continue
        compact = {
            "trace_type": decision.get("trace_type", "planner_decision"),
            "planner": decision.get("planner"),
            "runtime": decision.get("runtime"),
            "decision_kind": decision.get("decision_kind"),
            "action_id": decision.get("action_id"),
            "reason": decision.get("reason"),
        }
        raw_decision = decision.get("decision")
        if isinstance(raw_decision, Mapping):
            compact["decision_kind"] = raw_decision.get("kind")
            action = raw_decision.get("action")
            if isinstance(action, Mapping):
                compact["action_id"] = action.get("action_id")
        trace.append(compact)
    for item in record.get("boundary_request_trace") or []:
        if not isinstance(item, Mapping):
            continue
        compact_boundary = {
            "trace_type": "boundary_request",
            "controller": item.get("controller"),
            "request_index": item.get("request_index"),
            "request_kind": item.get("request_kind"),
            "request_class": item.get("request_class"),
            "handled_by": item.get("handled_by"),
            "ok": item.get("ok"),
            "group_id_source": item.get("group_id_source"),
            "action_id": item.get("action_id"),
            "raw_tcl_accepted": item.get("raw_tcl_accepted"),
        }
        planned = item.get("planned_action")
        if isinstance(planned, Mapping):
            compact_boundary["planned_action_id"] = planned.get("action_id")
            compact_boundary["planned_params"] = dict(planned.get("params") or {})
        trace.append(compact_boundary)
    if result is None:
        trace.append(
            {
                "trace_type": "planner_result",
                "available": False,
                "reason": (
                    "planner_stopped_before_runtime"
                    if record.get("stop_reason") == "planner_no_action"
                    else "dry_run_or_runtime_not_completed"
                ),
            }
        )
        return trace
    trace.append(
        {
            "trace_type": "runtime_result_summary",
            "candidate_count": result.candidate_count,
            "promoted_count": result.promoted_count,
            "accepted_neutral_count": result.accepted_neutral_count,
            "stop_reason": result.stop_reason,
            "catalog_mode": result.catalog_mode,
        }
    )
    planner_records = (
        result.artifacts.get("planner_records", ())
        if isinstance(result.artifacts, Mapping)
        else ()
    )
    for item in planner_records:
        if isinstance(item, Mapping):
            compact_item = dict(item)
            compact_item.pop("decision", None)
            compact_item.pop("prepared_action", None)
            compact_item.pop("execution", None)
            trace.append(compact_item)
    return trace


def project_planner_decisions(
    decisions: Iterable[Mapping[str, Any]],
    *,
    diagnostics_policy: RunDiagnosticsPolicy,
) -> list[dict[str, Any]]:
    if diagnostics_policy.runtime.include_planner_trace:
        return [dict(decision) for decision in decisions]
    projected: list[dict[str, Any]] = []
    for decision in decisions:
        compact = {
            "trace_type": decision.get("trace_type", "planner_decision"),
            "planner": decision.get("planner"),
            "runtime": decision.get("runtime"),
            "scenario": decision.get("scenario"),
            "available_action_count": decision.get("available_action_count"),
            "selected_action_id": decision.get("selected_action_id"),
        }
        raw_decision = decision.get("decision")
        if isinstance(raw_decision, Mapping):
            compact["decision_kind"] = raw_decision.get("kind")
            action = raw_decision.get("action")
            if isinstance(action, Mapping):
                compact["action_id"] = action.get("action_id")
            compact["reason"] = raw_decision.get("reason")
        else:
            compact["decision_kind"] = decision.get("decision_kind")
            compact["action_id"] = decision.get("action_id")
            compact["reason"] = decision.get("reason")
        projected.append({key: value for key, value in compact.items() if value is not None})
    return projected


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
        "runtime_loop_total": ("runtime.loop.end", lambda event: True),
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


def candidate_action_detail(candidate: Mapping[str, Any]) -> str:
    params = candidate.get("action_params")
    if not isinstance(params, Mapping):
        params = {}
    action_id = candidate.get("action_id")
    if action_id == ActionId.PHYSOPT_DIRECTIVE.value:
        directive = params.get("directive")
        return str(directive) if directive else "directive_unspecified"
    if action_id == ActionId.PHYSOPT_DESIGN.value:
        options = params.get("physopt_options")
        if isinstance(options, list) and options:
            return " ".join(str(item) for item in options)
        return "Default"
    parts: list[str] = []
    for key in (
        "scope_profile",
        "cell_scope",
        "ripup_mode",
        "route_mode",
        "placement_directive",
        "split_factor",
    ):
        value = params.get(key)
        if value not in (None, "", []):
            parts.append(f"{key}={value}")
    return ", ".join(parts)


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
