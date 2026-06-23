from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import time
import traceback
from contextlib import nullcontext
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from jsonschema import Draft202012Validator


TOOL_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOL_DIR.parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from fpl26_agent.actions import ActionRegistry, build_default_action_registry
from fpl26_agent.config import AgentConfig, PolicyThresholds, discover_rapidwright_jar, load_config
from fpl26_agent.diagnostics.policy import RunDiagnosticsPolicy
from fpl26_agent.features.core.cache import FeatureStageCache
from fpl26_agent.features.core.design_state import FeatureDesignState
from fpl26_agent.history.candidate_store import CandidateStore
from fpl26_agent.llm.clients import (
    CodexCliBackend,
    ManualTerminalBackend,
    OpenRouterChatBackend,
)
from fpl26_agent.planning.llm_planner import LlmPlanner
from fpl26_agent.planning import (
    NullPlanner,
    PlannedAction,
    PlannerDecision,
    PlanningRequest,
    ScriptedPlanner,
)
from fpl26_agent.runtime.context import RunContext, RunIdentity
from fpl26_agent.runtime.results import RuntimeRunResult as RunSummary
from fpl26_agent.runtime.loop import (
    ACTION_VALIDATION_FAILED,
    MEASURE_ONLY,
    PLANNER_NO_ACTION,
    run_optimizer_loop,
)
from fpl26_agent.resources import ResourcePlan, resolve_resource_plan
from fpl26_agent.sessions.rw_worker_client import RwWorkerClient
from fpl26_agent.sessions.vivado_session import VivadoSession
from fpl26_agent.types import ActionId, CandidateOutcome, EquivalenceMode
from fpl26_agent.utils.json_io import read_json, write_json_atomic
from fpl26_agent.validation.checkpoint_manager import fingerprint_checkpoint

from discovery import discover_benchmark_cases, discover_dcps, is_generated_benchmark_dcp
from manifest import (
    DEFAULT_SCENARIOS,
    FEATURE_EXTRACTION_SCENARIO,
    POLICY_SCENARIO,
    BenchmarkSpec,
    LLM_PLANNERS,
    ScenarioSpec,
    benchmark_specs_from_inputs,
    load_manifest,
    parse_scenarios,
    run_settings_from_inputs,
    scenario_specs_from_inputs,
)
from paths import (
    ScenarioRunPaths,
    filesystem_safe_id,
    scenario_paths,
    validate_artifact_id,
)
from summary import print_summary_table, summary_row, write_summary
from artifacts import (
    custom_action_failure_records,
    project_planner_decisions,
    write_jsonl,
    write_scenario_contract_files,
    write_scenario_summary,
)
from reporting import write_scenario_report
from boundary_controller import (
    BOUNDARY_CONTROLLER,
    BOUNDARY_PLANNER,
    BoundaryScenarioPlanner,
    build_planner_boundary_get_all_features_artifact,
    boundary_action_id,
    boundary_trace_from_planner,
    dry_run_boundary_trace,
    execute_feature_boundary_requests_from_result,
    feature_provider_from_result,
    validate_boundary_action_requests,
)
from dcp_retention import (
    DcpCleanupResult,
    DcpRetentionOptions,
    apply_dcp_retention,
)
from tool_tracing import (
    CountingRwWorker,
    CountingVivadoSession,
    FailureDcpPreserver,
    empty_tool_call_summary,
    event_count_summary,
)
from dry_run import run_dry_scenario


DEFAULT_OUTPUT_DIR = TOOL_DIR / "outputs"
DEFAULT_WORK_DIR = TOOL_DIR / "_work"
JAVA_SOURCE_ROOT = REPO_ROOT / "java" / "rw_worker" / "src" / "main" / "java"

MOVEMENT_SCENARIOS = (
    ActionId.MOVE_DETOUR_GUIDED.value,
    ActionId.MOVE_DETOUR_GUIDED_FENCE_AWARE.value,
)
MOVEMENT_ACTION_IDS = set(MOVEMENT_SCENARIOS)
RW_CANDIDATE_DCP_ACTION_IDS = {
    ActionId.LOAD_SPLIT.value,
    ActionId.HARDBLOCK_LUT_FF_CLONE.value,
    ActionId.DETOUR_MOVE_MENU.value,
}
DETOUR_MOVE_NO_SCOPE_REASONS = {
    "detour_move_no_candidate",
    "detour_move_planning_unavailable",
    "detour_move_plan_unavailable",
    "rw_detour_move_planning_failed",
}
FORENSIC_CANDIDATE_REJECTION_REASONS = {
    "route_not_clean",
    "hold_failed",
    "pulse_width_failed",
    "fast_gate_tool_error",
    "contest_clock_query_failed",
    "equivalence_failed",
    "logical_hash_mismatch",
    "logical_fingerprint_failed",
    "equivalence_artifact_missing",
    "promotion_failed",
    "detour_move_apply_failed",
    "rw_detour_move_apply_failed",
    "detour_move_execution_failed",
    "vivado_repair_failed",
    "movement_proof_write_failed",
}


@dataclass(frozen=True)
class SafetyClassification:
    status: str
    failures: tuple[str, ...]
    warnings: tuple[str, ...] = ()




class TimelineLogger:
    def __init__(
        self,
        *,
        run_id: str,
        benchmark_id: str,
        scenario: str,
        input_dcp: Path,
        timeline_json: Path,
        timeline_md: Path,
        diagnostics_policy: RunDiagnosticsPolicy | None = None,
    ) -> None:
        self.run_id = run_id
        self.benchmark_id = benchmark_id
        self.scenario = scenario
        self.input_dcp = input_dcp
        self.timeline_json = timeline_json
        self.timeline_md = timeline_md
        self.diagnostics_policy = diagnostics_policy or RunDiagnosticsPolicy.production()
        self.started = time.perf_counter()
        self.events: list[dict[str, Any]] = []

    def event(
        self,
        event_type: str,
        *,
        status: str = "succeeded",
        duration_sec: float | None = None,
        details: dict[str, Any] | None = None,
        error: BaseException | None = None,
        traceback_text: str | None = None,
    ) -> dict[str, Any]:
        record: dict[str, Any] = {
            "run_id": self.run_id,
            "benchmark_id": self.benchmark_id,
            "scenario": self.scenario,
            "input_dcp": str(self.input_dcp),
            "event_index": len(self.events) + 1,
            "event_type": event_type,
            "timestamp_utc": now_utc(),
            "elapsed_since_dcp_start_sec": round(time.perf_counter() - self.started, 6),
            "duration_sec": None if duration_sec is None else round(duration_sec, 6),
            "status": status,
            "error": None if error is None else exception_summary(error),
        }
        if details:
            record.update(
                json_ready(
                    _project_timeline_details(
                        details,
                        diagnostics_policy=self.diagnostics_policy,
                    )
                )
            )
        if error is not None:
            record["error_class"] = error.__class__.__name__
        if traceback_text:
            record["traceback"] = traceback_text
        self.events.append(record)
        self.flush()
        return record

    def timed(self, event_type: str, func, *, details: dict[str, Any] | None = None):
        started = time.perf_counter()
        try:
            result = func()
        except Exception as exc:
            self.event(
                event_type,
                status="failed",
                duration_sec=time.perf_counter() - started,
                details=details,
                error=exc,
                traceback_text=traceback.format_exc(),
            )
            raise
        self.event(
            event_type,
            duration_sec=time.perf_counter() - started,
            details=details,
        )
        return result

    def flush(self) -> None:
        write_json_atomic(self.timeline_json, self.events)
        self._write_markdown()

    def _write_markdown(self) -> None:
        self.timeline_md.parent.mkdir(parents=True, exist_ok=True)
        with self.timeline_md.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(f"# Control Loop Timeline: `{self.benchmark_id}` / `{self.scenario}`\n\n")
            handle.write(f"- Run ID: `{self.run_id}`\n")
            handle.write(f"- Input DCP: `{self.input_dcp}`\n\n")
            handle.write("| # | Time(s) | Duration(s) | Event | Status | Key Details |\n")
            handle.write("|---:|---:|---:|---|---|---|\n")
            for event in self.events:
                handle.write(
                    "| "
                    f"{event['event_index']} | "
                    f"{event['elapsed_since_dcp_start_sec']:.3f} | "
                    f"{format_optional_float(event.get('duration_sec'))} | "
                    f"`{event['event_type']}` | "
                    f"{event['status']} | "
                    f"{compact_event_details(event)} |\n"
                )





class BenchmarkLlmArtifactWriter:
    def __init__(
        self,
        *,
        paths: ScenarioRunPaths,
        diagnostics_policy: RunDiagnosticsPolicy,
        print_conversation: bool = False,
        print_previous_attempts: bool = False,
    ) -> None:
        self._artifact_root = paths.artifact_root / "llm"
        self._conversation_jsonl = paths.llm_conversations_jsonl
        self._write_enabled = diagnostics_policy.benchmark.include_per_call_artifacts
        self._print_conversation = print_conversation
        self._print_previous_attempts = print_previous_attempts

    def __call__(self, payload: Mapping[str, Any]) -> Mapping[str, Any] | None:
        event = payload.get("event")
        if event not in {"prompt", "response", "controller_message"}:
            return None
        if (
            not self._write_enabled
            and not self._print_conversation
            and not self._print_previous_attempts
        ):
            return None
        text_key = (
            "prompt"
            if event == "prompt"
            else "raw_response"
            if event == "response"
            else "message"
        )
        text = payload.get(text_key)
        if not isinstance(text, str):
            text = "" if text is None else str(text)
        iteration = _artifact_index_value(payload.get("iteration_index"))
        round_index = _artifact_index_value(payload.get("feature_request_round"))
        turn = _artifact_index_value(payload.get("call_index"))
        artifact_ref = None
        if self._write_enabled:
            suffix = (
                "prompt.txt"
                if event == "prompt"
                else "response.txt"
                if event == "response"
                else "controller.txt"
            )
            path = (
                self._artifact_root
                / f"iter_{iteration:04d}_round_{round_index:02d}_turn_{turn:02d}.{suffix}"
            ).resolve()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="\n")
            self._append_conversation_record(
                event=event,
                text=text,
                path=path,
                payload=payload,
                iteration=iteration,
                round_index=round_index,
                turn=turn,
            )
            artifact_ref = {
                "event": event,
                "path": str(path),
                "sha256": payload.get("prompt_hash")
                if event == "prompt"
                else payload.get("raw_response_hash")
                if event == "response"
                else None,
            }
            if event == "response":
                reasoning_ref = self._write_reasoning_artifact(
                    payload=payload,
                    iteration=iteration,
                    round_index=round_index,
                    turn=turn,
                )
                if reasoning_ref is not None:
                    artifact_ref["reasoning_artifact"] = reasoning_ref
        if self._print_conversation:
            self._print_record(
                event=event,
                text=text,
                payload=payload,
                iteration=iteration,
                round_index=round_index,
                turn=turn,
            )
        elif self._print_previous_attempts:
            if event == "prompt":
                self._print_previous_attempts_section(
                    text=text,
                    payload=payload,
                    iteration=iteration,
                    round_index=round_index,
                    turn=turn,
                )
            elif event == "response":
                self._print_record(
                    event=event,
                    text=text,
                    payload=payload,
                    iteration=iteration,
                    round_index=round_index,
                    turn=turn,
                )
        return artifact_ref

    def _print_record(
        self,
        *,
        event: str,
        text: str,
        payload: Mapping[str, Any],
        iteration: int,
        round_index: int,
        turn: int,
    ) -> None:
        backend = payload.get("backend") or "unknown"
        print(
            "\n"
            f"===== LLM {event.upper()} "
            f"backend={backend} iteration={iteration} "
            f"round={round_index} turn={turn} =====",
            flush=True,
        )
        print(text, flush=True)
        if event == "response":
            error = payload.get("error") or payload.get("failure_reason")
            if error:
                print(f"===== LLM ERROR: {error} =====", flush=True)

    def _print_previous_attempts_section(
        self,
        *,
        text: str,
        payload: Mapping[str, Any],
        iteration: int,
        round_index: int,
        turn: int,
    ) -> None:
        latest_attempt = _latest_previous_attempt_from_prompt(text)
        if latest_attempt is None:
            rendered = "[no previous attempts]"
        elif isinstance(latest_attempt, str):
            rendered = latest_attempt
        else:
            rendered = json.dumps(latest_attempt, indent=2, sort_keys=False)
        backend = payload.get("backend") or "unknown"
        print(
            "\n"
            f"===== LLM PREVIOUS ATTEMPTS "
            f"backend={backend} iteration={iteration} "
            f"round={round_index} turn={turn} =====",
            flush=True,
        )
        print(rendered, flush=True)

    def _append_conversation_record(
        self,
        *,
        event: str,
        text: str,
        path: Path,
        payload: Mapping[str, Any],
        iteration: int,
        round_index: int,
        turn: int,
    ) -> None:
        record: dict[str, Any] = {
            "schema_version": 1,
            "event": event,
            "timestamp_utc": now_utc(),
            "benchmark_id": payload.get("benchmark_id"),
            "scenario_id": payload.get("scenario_id"),
            "iteration_index": iteration,
            "conversation_id": f"iter_{iteration:04d}",
            "turn_index": turn,
            "feature_request_round": round_index,
            "backend": payload.get("backend"),
            "text_artifact_path": str(path),
        }
        conversation_messages = payload.get("conversation_messages")
        if isinstance(conversation_messages, Sequence) and not isinstance(
            conversation_messages,
            (str, bytes, bytearray),
        ):
            record["conversation_messages"] = [
                dict(item) for item in conversation_messages if isinstance(item, Mapping)
            ]
        turn_kind = payload.get("turn_kind")
        if isinstance(turn_kind, str) and turn_kind:
            record["turn_kind"] = turn_kind
        if event == "prompt":
            record["prompt_sha256"] = payload.get("prompt_hash")
            record["prompt"] = text
        elif event == "response":
            record["response_sha256"] = payload.get("raw_response_hash")
            record["raw_response"] = text
            record["duration_sec"] = payload.get("duration_sec")
            record["exit_status"] = payload.get("exit_status")
            record["decoded_intent"] = payload.get("decoded_intent")
            record["error"] = payload.get("error") or payload.get("failure_reason")
            record["backend_metadata"] = payload.get("backend_metadata")
            reasoning_text = _nonempty_str(payload.get("reasoning_text"))
            if reasoning_text is not None:
                record["reasoning_text_artifact_path"] = str(
                    _reasoning_artifact_path(
                        self._artifact_root,
                        iteration=iteration,
                        round_index=round_index,
                        turn=turn,
                    )
                )
        else:
            record["message"] = text
            record["message_role"] = payload.get("message_role")
            record["message_kind"] = payload.get("message_kind")
        self._conversation_jsonl.parent.mkdir(parents=True, exist_ok=True)
        with self._conversation_jsonl.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(record, sort_keys=True))
            handle.write("\n")
            handle.flush()

    def _write_reasoning_artifact(
        self,
        *,
        payload: Mapping[str, Any],
        iteration: int,
        round_index: int,
        turn: int,
    ) -> dict[str, Any] | None:
        reasoning_text = _nonempty_str(payload.get("reasoning_text"))
        if reasoning_text is None:
            return None
        path = _reasoning_artifact_path(
            self._artifact_root,
            iteration=iteration,
            round_index=round_index,
            turn=turn,
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(reasoning_text, encoding="utf-8", newline="\n")
        return {
            "event": "reasoning",
            "path": str(path),
            "sha256": _sha256_text(reasoning_text),
        }


def _artifact_index_value(value: Any) -> int:
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return 0


def _reasoning_artifact_path(
    artifact_root: Path,
    *,
    iteration: int,
    round_index: int,
    turn: int,
) -> Path:
    return (
        artifact_root
        / f"iter_{iteration:04d}_round_{round_index:02d}_turn_{turn:02d}.reasoning.txt"
    ).resolve()


def _nonempty_str(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    return text or None


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _latest_previous_attempt_from_prompt(prompt: str) -> Mapping[str, Any] | str | None:
    section = _prompt_section(prompt, "## 4. Previous Attempts")
    if section is not None:
        start = section.find("{")
        if start >= 0:
            try:
                payload, _ = json.JSONDecoder().raw_decode(section[start:])
            except json.JSONDecodeError:
                payload = None
            if isinstance(payload, Mapping):
                attempts = payload.get("previous_attempts")
                if isinstance(attempts, Sequence) and not isinstance(
                    attempts,
                    (str, bytes, bytearray),
                ):
                    for attempt in reversed(attempts):
                        if isinstance(attempt, Mapping):
                            return attempt
    history = _prompt_section(prompt, "## Iteration History")
    if history is None or "No previous iterations" in history:
        return None
    marker = "\n### Iteration "
    chunks = history.split(marker)
    attempts: list[str] = []
    for index, chunk in enumerate(chunks):
        if index == 0 and not chunk.startswith("### Iteration "):
            continue
        block = chunk if chunk.startswith("### Iteration ") else f"### Iteration {chunk}"
        if "#### Action Response" in block or "#### Controller" in block:
            trim_points = [
                pos
                for pos in (
                    block.find("#### Action Response"),
                    block.find("#### Controller"),
                )
                if pos >= 0
            ]
            if trim_points:
                header = block.splitlines()[0]
                block = f"{header}\n\n{block[min(trim_points):]}"
            attempts.append(block.strip())
    if attempts:
        return attempts[-1]
    return None


def _prompt_section(prompt: str, heading: str) -> str | None:
    start = prompt.find(heading)
    if start < 0:
        return None
    next_heading = prompt.find("\n## ", start + len(heading))
    if next_heading < 0:
        return prompt[start:].strip()
    return prompt[start:next_heading].strip()


def _project_timeline_details(
    details: Mapping[str, Any],
    *,
    diagnostics_policy: RunDiagnosticsPolicy,
) -> dict[str, Any]:
    if (
        diagnostics_policy.benchmark.include_case_timeline
        or diagnostics_policy.tool.include_tool_timeline
    ):
        return dict(details)
    compact: dict[str, Any] = {}
    keep_keys = {
        "action_id",
        "artifact_count",
        "available_action_count",
        "benchmark_id",
        "candidate_count",
        "catalog_mode",
        "classification",
        "conclusion",
        "dcp_index",
        "dcp_retention",
        "dcp_total",
        "dry_run",
        "failure_stage",
        "final_official",
        "input_after",
        "input_before",
        "max_iterations",
        "message",
        "operation",
        "planner",
        "producer",
        "accepted_neutral_count",
        "promoted_count",
        "requested_segment_count",
        "runtime",
        "scenario",
        "scenario_index",
        "scenario_total",
        "seed_pool_nworst",
        "seed_pool_size",
        "seed_pool_unique_pins",
        "selected_action_spec",
        "status",
        "stop_reason",
        "target_clock",
        "tool",
        "total_elapsed_sec",
    }
    for key, value in details.items():
        if key in keep_keys:
            compact[key] = value
        elif isinstance(value, Mapping):
            compact[f"{key}_summary"] = {
                "omitted_by_diagnostics_policy": True,
                "key_count": len(value),
            }
        elif isinstance(value, (list, tuple)):
            compact[f"{key}_summary"] = {
                "omitted_by_diagnostics_policy": True,
                "item_count": len(value),
            }
        else:
            compact[f"{key}_omitted_by_diagnostics_policy"] = True
    return compact


class TracedCandidateStore(CandidateStore):
    def __init__(
        self,
        *args,
        timeline: TimelineLogger,
        failure_dcp_preserver: FailureDcpPreserver | None = None,
        **kwargs,
    ) -> None:
        super().__init__(*args, **kwargs)
        self._timeline = timeline
        self._failure_dcp_preserver = failure_dcp_preserver

    def write_candidate(self, result):
        started = time.perf_counter()
        try:
            path = super().write_candidate(result)
        except Exception as exc:
            self._timeline.event(
                "candidate.artifact.write",
                status="failed",
                duration_sec=time.perf_counter() - started,
                details={"candidate_id": result.candidate_id},
                error=exc,
                traceback_text=traceback.format_exc(),
            )
            raise
        if self._failure_dcp_preserver is not None:
            try:
                self._failure_dcp_preserver.resolve_candidate_result(result)
            except Exception as exc:
                self._timeline.event(
                    "candidate.preserve.resolve",
                    status="failed",
                    details={
                        "candidate_id": result.candidate_id,
                        "action_id": result.action_id,
                        "checkpoint_path": str(result.checkpoint_path),
                    },
                    error=exc,
                    traceback_text=traceback.format_exc(),
                )
        self._timeline.event(
            "candidate.artifact.write",
            duration_sec=time.perf_counter() - started,
            details={
                "candidate_id": result.candidate_id,
                "action_id": result.action_id,
                "outcome": result.outcome.value,
                "promoted": result.promoted,
                "artifact_path": str(path),
            },
        )
        return path

    def write_equivalence_result(self, result):
        started = time.perf_counter()
        try:
            path = super().write_equivalence_result(result)
        except Exception as exc:
            self._timeline.event(
                "promotion_gate.equivalence",
                status="failed",
                duration_sec=time.perf_counter() - started,
                details={"candidate_id": result.candidate_id},
                error=exc,
                traceback_text=traceback.format_exc(),
            )
            raise
        self._timeline.event(
            "promotion_gate.equivalence",
            duration_sec=time.perf_counter() - started,
            details={
                "candidate_id": result.candidate_id,
                "action_id": result.action_id,
                "mode": result.mode.value,
                "ok": result.ok,
                "outcome": result.outcome.value,
                "failure_reason_code": result.failure_reason_code.value,
                "before_logical_fingerprint": result.before_logical_fingerprint,
                "after_logical_fingerprint": result.after_logical_fingerprint,
                "artifact_path": str(path),
            },
        )
        return path

    def write_recipe_provenance(self, provenance):
        started = time.perf_counter()
        try:
            path = super().write_recipe_provenance(provenance)
        except Exception as exc:
            self._timeline.event(
                "recipe.provenance.written",
                status="failed",
                duration_sec=time.perf_counter() - started,
                details={
                    "candidate_id": provenance.candidate_id,
                    "action_id": provenance.action_id,
                },
                error=exc,
                traceback_text=traceback.format_exc(),
            )
            raise
        data = provenance.to_dict()
        self._timeline.event(
            "recipe.provenance.written",
            duration_sec=time.perf_counter() - started,
            details={
                "artifact_path": str(path),
                "schema_valid": True,
                "candidate_id": data["candidate_id"],
                "action_id": data["action_id"],
                "mutation_status": data["mutation_status"],
                "equivalence_mode": data["equivalence_mode"],
                "scope_kind": data["scope_kind"],
                "scope_digest": data["scope_digest"],
                "failure_reason_code": data["failure_reason_code"],
                "scope_data": data["scope_data"],
            },
        )
        return path

    def write_movement_proof(self, proof):
        started = time.perf_counter()
        try:
            path = super().write_movement_proof(proof)
        except Exception as exc:
            self._timeline.event(
                "movement.proof.written",
                status="failed",
                duration_sec=time.perf_counter() - started,
                details={
                    "candidate_id": proof.get("candidate_id")
                    if isinstance(proof, Mapping)
                    else None,
                    "action_id": proof.get("action_id")
                    if isinstance(proof, Mapping)
                    else None,
                },
                error=exc,
                traceback_text=traceback.format_exc(),
            )
            raise
        data = read_json(path)
        self._timeline.event(
            "movement.proof.written",
            duration_sec=time.perf_counter() - started,
            details={
                "artifact_path": str(path),
                "schema_valid": True,
                "candidate_id": data.get("candidate_id"),
                "action_id": data.get("action_id"),
                "movement_type": data.get("movement_type"),
                "plan_digest": data.get("plan_digest"),
                "scope_digest": data.get("scope_digest"),
                "proof_digest": data.get("proof_digest"),
                "selected_actual_values": data.get("selected_actual_values"),
                "moved_cell_proof": data.get("moved_cell_proof"),
                "vivado_repair_scope": data.get("vivado_repair_scope"),
            },
        )
        return path


def _load_candidate_records(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            text = line.strip()
            if not text:
                continue
            try:
                payload = json.loads(text)
            except json.JSONDecodeError:
                continue
            if isinstance(payload, Mapping):
                records.append(dict(payload))
    return records


def validate_scenario_actions(
    scenario_spec: ScenarioSpec,
    action_registry: ActionRegistry,
) -> None:
    if scenario_spec.controller == BOUNDARY_CONTROLLER:
        validate_boundary_action_requests(
            scenario_spec.requests,
            action_registry=action_registry,
            scenario_id=scenario_spec.id,
        )
        return
    if scenario_spec.action_id is not None:
        action_registry.validate_action_id(scenario_spec.action_id)
    for index, action in enumerate(scenario_spec.actions):
        action_id = str(action["action_id"])
        params = action.get("params", {})
        try:
            action_registry.validate_action_id(action_id)
            action_registry.validate_params(action_id, params)
        except ValueError as exc:
            raise ValueError(
                f"Scenario {scenario_spec.id!r} action {index} failed registry validation: {exc}"
            ) from exc


def run_one_scenario(
    *,
    dcp_path: Path,
    dcp_index: int,
    dcp_total: int,
    scenario_spec: ScenarioSpec,
    scenario_index: int,
    scenario_total: int,
    config_path: Path | None,
    run_id: str,
    output_dir: Path,
    work_dir: Path,
    max_iterations: int,
    worker_classpath: list[Path] | None,
    strict_policy: bool,
    command_timeout_sec: int | None,
    benchmark_spec: BenchmarkSpec,
    dry_run: bool,
    action_registry: ActionRegistry,
    dcp_retention: DcpRetentionOptions,
    diagnostics_profile: str = "benchmark",
    replay_boundary_requests: bool = False,
    llm_debug: bool | None = None,
    llm_prompt_timeout_sec: int | None = None,
    llm_codex_cli_executable: str | None = None,
    llm_codex_reasoning_effort: str | None = None,
    llm_openrouter_api_key: str | None = None,
    llm_openrouter_model: str | None = None,
    llm_openrouter_reasoning_effort: str | None = None,
    llm_openrouter_api_url: str | None = None,
    llm_max_feature_request_rounds_per_iteration: int | None = None,
    llm_print_conversation: bool | None = None,
    llm_print_previous_attempts: bool | None = None,
) -> dict[str, Any]:
    scenario = scenario_spec.id
    print(f"\n[{dcp_index}/{dcp_total} scenario {scenario_index}/{scenario_total}] {dcp_path} :: {scenario}")
    started = time.perf_counter()
    benchmark_id = benchmark_spec.id or dcp_path.stem
    safe_benchmark = filesystem_safe_id(benchmark_id)
    safe_scenario = filesystem_safe_id(scenario)
    paths = scenario_paths(
        output_dir,
        work_dir,
        run_id=run_id,
        benchmark_id=safe_benchmark,
        scenario=safe_scenario,
    )
    diagnostics_policy = RunDiagnosticsPolicy.from_profile(
        diagnostics_profile,
        retention=dcp_retention.to_artifact_retention_policy(),
    )
    timeline = TimelineLogger(
        run_id=run_id,
        benchmark_id=benchmark_id,
        scenario=scenario,
        input_dcp=dcp_path.resolve(),
        timeline_json=paths.timeline_json,
        timeline_md=paths.timeline_md,
        diagnostics_policy=diagnostics_policy,
    )
    failure_dcp_preserver = FailureDcpPreserver(
        root=paths.preserved_candidate_root if dcp_retention.save_scratch_dcps else None,
        timeline=timeline,
    )
    result: RunSummary | None = None
    input_before = None
    input_after = None
    final_identity = None
    classification = SafetyClassification(status="failed", failures=("not_completed",))
    error = None
    error_traceback = None
    failure_stage = "not_started"
    vivado_counter: CountingVivadoSession | None = None
    rw_counter: CountingRwWorker | None = None
    active_config = None
    resource_plan: ResourcePlan | None = None
    selected_action_id = scenario_spec.action_id
    planner_decision: PlannerDecision | None = None
    planner_traces: tuple[dict[str, Any], ...] = ()
    boundary_request_trace: tuple[dict[str, Any], ...] = ()
    runtime_planner = None
    dcp_cleanup = DcpCleanupResult()
    feature_artifact_paths: list[Path] = []
    planner_boundary_get_all_features_path: Path | None = None
    event_counts: dict[str, Any] = empty_tool_call_summary()
    artifacts: dict[str, Any] = {
        "recipe_provenance_artifact_paths": [],
        "movement_proof_artifact_paths": [],
        "equivalence_artifact_paths": [],
        "feature_artifact_paths": feature_artifact_paths,
        "feature_operation_timing_path": None,
        "planner_boundary_get_all_features_path": None,
    }
    try:
        validate_artifact_id(benchmark_id)
        timeline.event(
            "dcp.start",
            details={
                "dcp_index": dcp_index,
                "dcp_total": dcp_total,
                "scenario_index": scenario_index,
                "scenario_total": scenario_total,
                "config_path": None if config_path is None else str(config_path.resolve()),
                "max_iterations": max_iterations,
                "output_root": str(paths.output_root),
                "scratch_root": str(paths.scratch_root),
                "artifact_root": str(paths.artifact_root),
                "log_root": str(paths.log_root),
                "planner": scenario_spec.planner,
                "runtime": scenario_spec.runtime,
                "action_id": scenario_spec.action_id,
                "dry_run": dry_run,
                "dcp_retention": dcp_retention.to_json_dict(),
            },
        )
        failure_stage = "action_registry_validation"
        validate_scenario_actions(scenario_spec, action_registry)
        failure_stage = "planner_decision"
        planner_decision, selected_action_id, planner_traces = choose_planner_decision(
            scenario_spec,
            benchmark_id=benchmark_id,
            action_registry=action_registry,
        )
        if (
            planner_decision is not None
            and planner_decision.action is not None
            and (not dry_run or planner_decision.action.params)
        ):
            action_registry.validate_params(
                planner_decision.action.action_id,
                planner_decision.action.params,
            )
        timeline.event(
            "planner.decision",
            details={
                "controller": scenario_spec.controller,
                "planner": scenario_spec.planner,
                "decision": None if planner_decision is None else planner_decision.to_json_dict(),
                "runtime": scenario_spec.runtime,
                "selected_action_id": selected_action_id,
                "selected_action_spec": selected_action_spec_summary(
                    action_registry,
                    selected_action_id,
                ),
                "available_action_count": len(action_registry.all_specs()),
                "planner_trace": list(planner_traces),
                "boundary_request_trace": list(
                    _boundary_trace_from_planner_traces(planner_traces)
                ),
            },
        )
        if planner_decision is not None and planner_decision.kind == "invalid":
            raise ValueError(f"Planner returned invalid decision: {planner_decision.reason}")
        if dry_run:
            return run_dry_scenario(
                dcp_path=dcp_path,
                benchmark_id=benchmark_id,
                scenario_spec=scenario_spec,
                started=started,
                run_id=run_id,
                paths=paths,
                timeline=timeline,
                dry_run=True,
                planner_traces=planner_traces,
                selected_action_spec=selected_action_spec_summary(
                    action_registry,
                    selected_action_id,
                ),
                dcp_retention=dcp_retention,
                diagnostics_policy=diagnostics_policy,
            )
        failure_stage = "input_identity_before"
        input_before = timeline.timed("input.identity.before", lambda: fingerprint_checkpoint(dcp_path))
        failure_stage = "load_config"
        active_config = timeline.timed(
            "config.loaded",
            lambda: load_config(config_path, benchmark_id=benchmark_id),
            details={"benchmark_id": benchmark_id},
        )
        active_config = with_isolated_paths(active_config, paths)
        active_config = with_benchmark_llm_config(
            active_config,
            planner=scenario_spec.planner,
            debug=llm_debug,
            prompt_timeout_sec=llm_prompt_timeout_sec,
            codex_cli_executable=llm_codex_cli_executable,
            codex_reasoning_effort=llm_codex_reasoning_effort,
            openrouter_api_key=llm_openrouter_api_key,
            openrouter_model=llm_openrouter_model,
            openrouter_reasoning_effort=llm_openrouter_reasoning_effort,
            openrouter_api_url=llm_openrouter_api_url,
            max_feature_request_rounds_per_iteration=(
                llm_max_feature_request_rounds_per_iteration
            ),
        )
        if command_timeout_sec is not None:
            active_config = replace(
                active_config,
                vivado=replace(active_config.vivado, command_timeout_sec=command_timeout_sec),
            )
        if selected_action_id is not None and not strict_policy:
            active_config = relax_policy_for_forced_scenario(active_config)
        resource_plan = resolve_resource_plan(active_config)
        timeline.event(
            "config.effective",
            details={
                "contest_clock": active_config.contest_clock,
                "config_path": str(active_config.config_path),
                "benchmark_override_applied": active_config.benchmark_override_applied,
                "resources": resource_plan.to_dict(),
                "feature_extraction": active_config.feature_extraction.to_dict(),
                "policy": active_config.policy.to_dict(),
                "runtime": {
                    "run_wall_time_limit_sec": (
                        active_config.runtime.run_wall_time_limit_sec
                    ),
                    "no_promotion_attempt_limit": (
                        active_config.runtime.no_promotion_attempt_limit
                    ),
                },
                "llm": {
                    "enabled": active_config.llm.enabled,
                    "backend": active_config.llm.backend,
                    "debug": active_config.llm.debug,
                    "print_conversation": bool(llm_print_conversation),
                    "print_previous_attempts": bool(llm_print_previous_attempts),
                    "prompt_timeout_sec": active_config.llm.prompt_timeout_sec,
                    "prompt_rolling_window_max_tokens": (
                        active_config.llm.prompt_rolling_window_max_tokens
                    ),
                    "prompt_rolling_window_chars_per_token": (
                        active_config.llm.prompt_rolling_window_chars_per_token
                    ),
                    "codex_cli_executable": active_config.llm.codex_cli_executable,
                    "codex_reasoning_effort": active_config.llm.codex_reasoning_effort,
                    "openrouter_api_key_configured": bool(
                        active_config.llm.openrouter_api_key
                    ),
                    "openrouter_model": active_config.llm.openrouter_model,
                    "openrouter_reasoning_effort": (
                        active_config.llm.openrouter_reasoning_effort
                    ),
                    "openrouter_api_url": active_config.llm.openrouter_api_url,
                    "max_feature_request_rounds_per_iteration": (
                        active_config.llm.max_feature_request_rounds_per_iteration
                    ),
                },
                "policy_relaxed_for_forced_scenario": selected_action_id is not None and not strict_policy,
                "vivado": {
                    "executable": active_config.vivado.executable,
                    "startup_timeout_sec": active_config.vivado.startup_timeout_sec,
                    "command_timeout_sec": active_config.vivado.command_timeout_sec,
                    "max_threads": active_config.vivado.max_threads,
                },
                "rw_worker": {
                    "java_executable": active_config.rw_worker.java_executable,
                    "jvm_args": list(active_config.rw_worker.jvm_args),
                    "main_class": active_config.rw_worker.main_class,
                    "startup_timeout_sec": active_config.rw_worker.startup_timeout_sec,
                    "request_timeout_sec": active_config.rw_worker.request_timeout_sec,
                    "checkpoint_timeout_sec": active_config.rw_worker.checkpoint_timeout_sec,
                    "feature_timeout_sec": active_config.rw_worker.feature_timeout_sec,
                },
            },
        )
        failure_stage = "prepare_runtime_loop"
        timeline.event(
            "scenario.catalog",
            details={
                "scenario": scenario,
                "controller": scenario_spec.controller,
                "controller_scenario": (
                    scenario_spec.controller
                    or selected_action_id
                    or POLICY_SCENARIO
                ),
                "planner": scenario_spec.planner,
                "action_id": selected_action_id,
                "runtime": scenario_spec.runtime,
                "catalog_mode": catalog_mode_for_action(selected_action_id),
                "action_catalog": "resolved_by_runtime_loop",
            },
        )
        failure_stage = "run_control_loop"

        def vivado_factory():
            nonlocal vivado_counter
            inner = VivadoSession(
                executable=active_config.vivado.executable,
                startup_timeout_sec=active_config.vivado.startup_timeout_sec,
                command_timeout_sec=active_config.vivado.command_timeout_sec,
                max_threads=resource_plan.vivado_max_threads_effective,
            )
            vivado_counter = CountingVivadoSession(
                inner,
                timeline,
                preserved_candidate_root=paths.preserved_candidate_root,
                failure_dcp_preserver=failure_dcp_preserver,
                diagnostics_policy=diagnostics_policy,
            )
            return vivado_counter

        def rw_factory():
            nonlocal rw_counter
            inner = RwWorkerClient(
                java_executable=active_config.rw_worker.java_executable,
                classpath=tuple(worker_classpath) if worker_classpath is not None else active_config.rw_worker.classpath,
                jvm_args=active_config.rw_worker.jvm_args,
                main_class=active_config.rw_worker.main_class,
                startup_timeout_sec=active_config.rw_worker.startup_timeout_sec,
                request_timeout_sec=active_config.rw_worker.request_timeout_sec,
                checkpoint_timeout_sec=active_config.rw_worker.checkpoint_timeout_sec,
                feature_timeout_sec=active_config.rw_worker.feature_timeout_sec,
                project_root=active_config.repo_root,
            )
            rw_counter = CountingRwWorker(
                inner,
                timeline,
                failure_dcp_preserver=failure_dcp_preserver,
                diagnostics_policy=diagnostics_policy,
            )
            return rw_counter

        def store_factory(*args, **kwargs):
            return TracedCandidateStore(
                *args,
                timeline=timeline,
                failure_dcp_preserver=failure_dcp_preserver,
                **kwargs,
            )

        live_report_callback = _live_report_callback(
            paths=paths,
            run_id=run_id,
            benchmark_id=benchmark_id,
            scenario=scenario,
            scenario_spec=scenario_spec,
            dcp_path=dcp_path,
            timeline=timeline,
            diagnostics_policy=diagnostics_policy,
        )

        loop_started = time.perf_counter()
        timeline.event("runtime.loop.start")
        runtime_planner = runtime_planner_for_scenario(
            scenario_spec,
            action_registry=action_registry,
            config=active_config,
            paths=paths,
            diagnostics_policy=diagnostics_policy,
            llm_print_conversation=bool(llm_print_conversation),
            llm_print_previous_attempts=bool(llm_print_previous_attempts),
        )
        context = RunContext.from_config(
            identity=RunIdentity(
                run_id=f"{run_id}_{safe_scenario}",
                benchmark_id=benchmark_id,
                scenario_id=scenario,
            ),
            config=active_config,
            input_dcp=dcp_path,
            official_output=paths.official_output,
            max_iterations=max_iterations,
            resource_plan=resource_plan,
            vivado_session=vivado_factory(),
            rw_worker=rw_factory(),
            action_registry=action_registry,
            planner=runtime_planner,
            timeline=timeline,
            live_report_callback=live_report_callback,
            diagnostics_policy=diagnostics_policy,
            worker_home=paths.worker_home,
            preserved_candidate_root=(
                paths.preserved_candidate_root
                if dcp_retention.save_scratch_dcps
                else None
            ),
        )
        result = run_optimizer_loop(
            context,
            candidate_store_factory=store_factory,
        )
        boundary_request_trace = boundary_trace_from_planner(runtime_planner)
        runtime_end_event = "runtime.loop.end"
        timeline.event(
            runtime_end_event,
            duration_sec=time.perf_counter() - loop_started,
            details={
                "runtime": scenario_spec.runtime,
                "stop_reason": result.stop_reason,
                "candidate_count": result.candidate_count,
                "promoted_count": result.promoted_count,
                "accepted_neutral_count": result.accepted_neutral_count,
                "recipe_provenance_count": len(result.artifacts["recipe_provenance_artifact_paths"]),
                "movement_proof_count": len(result.artifacts["movement_proof_artifact_paths"]),
                "catalog_mode": result.catalog_mode,
            },
        )
        failure_stage = "collect_post_loop_artifacts"
        final_identity = timeline.timed(
            "official.final_identity",
            lambda: fingerprint_checkpoint(paths.official_output),
        )
        feature_artifact_payload_override: Mapping[str, Any] | None = None
        if (
            replay_boundary_requests
            and
            scenario_spec.controller == BOUNDARY_CONTROLLER
            and not boundary_request_trace
            and result is not None
        ):
            needs_route_pressure = _requests_route_pressure_features(
                scenario_spec.requests
            )
            needs_group_hold = _requests_group_features(scenario_spec.requests)
            boundary_feature_cache = FeatureStageCache() if needs_group_hold else None
            boundary_design_state = (
                FeatureDesignState(
                    generation_id=0,
                    checkpoint=final_identity,
                    target_clock=active_config.contest_clock,
                )
                if needs_group_hold
                else None
            )
            boundary_rw_context = rw_factory() if needs_route_pressure else nullcontext(None)
            boundary_vivado_context = (
                vivado_factory() if needs_group_hold else nullcontext(None)
            )
            with boundary_vivado_context as boundary_vivado:
                if boundary_vivado is not None:
                    boundary_vivado.open_checkpoint(paths.official_output)
                with boundary_rw_context as boundary_rw:
                    if boundary_rw is not None:
                        boundary_rw.reload_from(paths.official_output)
                    boundary_request_trace = execute_feature_boundary_requests_from_result(
                        requests=scenario_spec.requests,
                        result=result,
                        action_registry=action_registry,
                        benchmark_id=benchmark_id,
                        scenario_id=scenario,
                        target_clock=active_config.contest_clock,
                        vivado_session=boundary_vivado,
                        rw_worker=boundary_rw,
                        checkpoint_identity=final_identity.to_dict(),
                        feature_cache=boundary_feature_cache,
                        design_state=boundary_design_state,
                        timeline=timeline,
                    )
                    if boundary_vivado is not None:
                        artifact_provider = feature_provider_from_result(
                            result=result,
                            benchmark_id=benchmark_id,
                            target_clock=active_config.contest_clock,
                            vivado_session=boundary_vivado,
                            rw_worker=boundary_rw,
                            checkpoint_identity=final_identity.to_dict(),
                            feature_cache=boundary_feature_cache,
                            design_state=boundary_design_state,
                            timeline=timeline,
                        )
                        if artifact_provider is not None:
                            bundle = artifact_provider.get_full_production_bundle()
                            feature_artifact_payload_override = dict(bundle.artifacts)
                            timeline.event(
                                "planner_boundary.final_matrix_hold_overlay",
                                details={
                                    "candidate_group_count": _candidate_group_count_from_bundle(
                                        bundle
                                    ),
                                    "cache_accesses": _feature_cache_access_summary(
                                        artifact_provider.get_cache_accesses()
                                    ),
                                },
                            )
            timeline.event(
                "planner_boundary.feature_requests",
                details={
                    "controller": BOUNDARY_CONTROLLER,
                    "boundary_request_trace": list(boundary_request_trace),
                },
            )
        elif (
            scenario_spec.controller == BOUNDARY_CONTROLLER
            and not boundary_request_trace
            and result is not None
        ):
            timeline.event(
                "planner_boundary.feature_requests",
                details={
                    "controller": BOUNDARY_CONTROLLER,
                    "status": "skipped",
                    "reason": "boundary_request_replay_disabled",
                    "request_count": len(tuple(scenario_spec.requests)),
                },
            )
        failure_stage = "write_planner_boundary_get_all_features_artifact"
        if result is not None:
            boundary_feature_cache = FeatureStageCache()
            boundary_design_state = FeatureDesignState(
                generation_id=0,
                checkpoint=final_identity,
                target_clock=active_config.contest_clock,
            )
            runtime_vivado_counter = vivado_counter
            runtime_rw_counter = rw_counter
            try:
                with vivado_factory() as all_features_vivado:
                    all_features_vivado.open_checkpoint(paths.official_output)
                    with rw_factory() as all_features_rw:
                        all_features_rw.reload_from(paths.official_output)
                        all_features_provider = feature_provider_from_result(
                            result=result,
                            benchmark_id=benchmark_id,
                            target_clock=active_config.contest_clock,
                            vivado_session=all_features_vivado,
                            rw_worker=all_features_rw,
                            checkpoint_identity=final_identity.to_dict(),
                            feature_cache=boundary_feature_cache,
                            design_state=boundary_design_state,
                            timeline=timeline,
                        )
                        if all_features_provider is not None:
                            all_features_payload = (
                                build_planner_boundary_get_all_features_artifact(
                                    all_features_provider
                                )
                            )
                            planner_boundary_get_all_features_path = write_json_atomic(
                                paths.artifact_root
                                / "planner_boundary_get_all_features.json",
                                all_features_payload,
                                sort_keys=False,
                            )
                            timeline.event(
                                "planner_boundary.get_all_features_artifact",
                                details={
                                    "path": str(planner_boundary_get_all_features_path),
                                    "group_count": _artifact_group_count(
                                        all_features_payload
                                    ),
                                    "cache_accesses": _feature_cache_access_summary(
                                        all_features_provider.get_cache_accesses()
                                    ),
                                },
                            )
            finally:
                vivado_counter = runtime_vivado_counter
                rw_counter = runtime_rw_counter
        input_after = timeline.timed("input.identity.after", lambda: fingerprint_checkpoint(dcp_path))
        artifact_write_started = time.perf_counter()
        feature_artifact_paths = write_feature_extraction_artifacts(
            result,
            paths,
            artifact_payloads=feature_artifact_payload_override,
        )
        feature_artifact_write_duration_sec = time.perf_counter() - artifact_write_started
        timeline.event(
            "feature_extraction.artifact_writing",
            duration_sec=feature_artifact_write_duration_sec,
            details={
                "producer": "tools.benchmark.runtime_bridge",
                "artifact_count": len(feature_artifact_paths),
            },
        )
        feature_operation_timing_path = write_feature_operation_timing_artifact(
            result,
            paths,
            artifact_write_duration_sec=feature_artifact_write_duration_sec,
            feature_artifact_count=len(feature_artifact_paths),
        )
        artifacts = collect_artifacts(
            result,
            paths,
            feature_artifact_paths=feature_artifact_paths,
            feature_operation_timing_path=feature_operation_timing_path,
            planner_boundary_get_all_features_path=planner_boundary_get_all_features_path,
        )
        provenance_records = load_recipe_provenance_records(artifacts["recipe_provenance_artifact_paths"])
        movement_proof_records = load_movement_proof_records(
            artifacts["movement_proof_artifact_paths"]
        )
        equivalence_records = load_json_records(artifacts["equivalence_artifact_paths"])
        candidate_records = [dict(candidate) for candidate in result.candidate_records]
        timeline.event(
            "baseline.summary",
            details={"baseline": result.baseline_candidate},
        )
        timeline.event(
            "feature_snapshot.summary",
            details={
                "feature_snapshot": (
                    result.feature_snapshot
                    if diagnostics_policy.benchmark.include_full_feature_snapshot_summary
                    else feature_summary(dict(result.feature_snapshot or {}))
                )
            },
        )
        timeline.event(
            "policy.admission",
            details={"admissions": list(result.admissions)},
        )
        timeline.event(
            "policy.ranking",
            details={"ranked_actions": list(result.ranked_actions)},
        )
        for provenance in provenance_records:
            timeline.event("recipe.provenance.summary", details={"recipe_provenance": provenance})
        for proof in movement_proof_records:
            timeline.event(
                "movement.proof.summary",
                details={"movement_proof": proof},
            )
        for candidate in candidate_records:
            timeline.event("candidate.result", details={"candidate_result": candidate})
        for equivalence in equivalence_records:
            timeline.event("equivalence.result", details={"equivalence_result": equivalence})
        event_counts = event_count_summary(
            vivado_counter,
            rw_counter,
            failure_dcp_preserver=failure_dcp_preserver,
            diagnostics_policy=diagnostics_policy,
        )
        event_counts = _augment_event_counts_with_timeline(event_counts, timeline.events)
        tool_state = tool_state_evidence(event_counts, result=result)
        classification = classify_control_loop_safety(
            scenario=scenario,
            action_id=selected_action_id,
            result=result,
            input_before_sha256=input_before.sha256,
            input_after_sha256=input_after.sha256,
            final_official_sha256=final_identity.sha256,
            candidate_records=candidate_records,
            provenance_records=provenance_records,
            movement_proof_records=movement_proof_records,
            equivalence_records=equivalence_records,
            artifacts=artifacts,
            event_counts=event_counts,
        )
        timeline.event(
            "dcp.final_verification",
            status=classification.status,
            details={
                "official_output": str(paths.official_output),
                "input_before": input_before.to_dict(),
                "input_after": input_after.to_dict(),
                "final_official": final_identity.to_dict(),
                "candidate_count": len(candidate_records),
                "promoted_count": result.promoted_count,
                "accepted_neutral_count": result.accepted_neutral_count,
                "rejected_count": len([c for c in candidate_records if c.get("outcome") == CandidateOutcome.REJECTED.value]),
                "artifact_counts": {key: len(value) if isinstance(value, list) else value for key, value in artifacts.items()},
                "event_counts": event_counts,
                "tool_state_evidence": tool_state,
                "classification": {
                    "status": classification.status,
                    "failures": list(classification.failures),
                    "warnings": list(classification.warnings),
                },
            },
        )
        failure_stage = "complete"
        if classification.status == "failed":
            error = "; ".join(classification.failures)
    except Exception as exc:
        error = exception_summary(exc)
        error_traceback = traceback.format_exc()
        classification = SafetyClassification(status="failed", failures=(f"{failure_stage}: {error}",))
        timeline.event(
            "dcp.exception",
            status="failed",
            details={"failure_stage": failure_stage},
            error=exc,
            traceback_text=error_traceback,
        )

    dcp_cleanup = apply_dcp_retention(paths, dcp_retention, timeline)
    elapsed = time.perf_counter() - started
    timeline.event(
        "dcp.end",
        status=classification.status,
        duration_sec=elapsed,
        details={
            "total_elapsed_sec": elapsed,
            "conclusion": conclusion_for(classification),
        },
    )
    event_counts = _augment_event_counts_with_timeline(
        event_count_summary(
            vivado_counter,
            rw_counter,
            failure_dcp_preserver=failure_dcp_preserver,
            diagnostics_policy=diagnostics_policy,
        ),
        timeline.events,
    )
    record_candidate_records = (
        _load_candidate_records(paths.candidates_jsonl)
        if result is None
        else list(result.candidate_records)
    )
    custom_action_failures = custom_action_failure_records(result)
    record_promoted_count = (
        None
        if result is None and not record_candidate_records
        else sum(
            1
            for candidate in record_candidate_records
            if candidate.get("outcome") == CandidateOutcome.PROMOTED.value
        )
    )
    record_accepted_neutral_count = (
        None
        if result is None and not record_candidate_records
        else sum(
            1
            for candidate in record_candidate_records
            if candidate.get("outcome") == CandidateOutcome.ACCEPTED_NEUTRAL.value
        )
    )
    scenario_report_dir = paths.output_root / "report"
    record = {
        "record_type": "dcp_scenario",
        "run_id": run_id,
        "benchmark_id": benchmark_id,
        "scenario": scenario,
        "controller": scenario_spec.controller,
        "boundary_request_trace": list(boundary_request_trace),
        "planner": scenario_spec.planner,
        "runtime": scenario_spec.runtime,
        "action_id": selected_action_id,
        "requested_action_id": scenario_spec.action_id,
        "selected_action_spec": selected_action_spec_summary(
            action_registry,
            selected_action_id,
        ),
        "planner_decisions": project_planner_decisions(
            planner_traces,
            diagnostics_policy=diagnostics_policy,
        ),
        "diagnostics_policy": diagnostics_policy.to_dict(),
        "dry_run": dry_run,
        "dcp_retention": dcp_retention.to_json_dict(),
        "dcp_cleanup": dcp_cleanup.to_json_dict(),
        "input_dcp": str(dcp_path.resolve()),
        "status": classification.status,
        "failures": list(classification.failures),
        "warnings": list(classification.warnings),
        "elapsed_sec": elapsed,
        "failure_stage": None if classification.status != "failed" else failure_stage,
        "error": error,
        "traceback": error_traceback,
        "output_root": str(paths.output_root),
        "official_output": str(paths.official_output),
        "timeline_json": str(paths.timeline_json),
        "timeline_md": str(paths.timeline_md),
        "timeline_jsonl": str(paths.timeline_jsonl),
        "candidates_jsonl": str(paths.candidates_jsonl),
        "custom_action_failures_jsonl": str(paths.custom_action_failures_jsonl),
        "metrics_before_json": str(paths.metrics_before_json),
        "metrics_after_json": str(paths.metrics_after_json),
        "planner_trace_jsonl": str(paths.planner_trace_jsonl),
        "llm_conversations_jsonl": str(paths.llm_conversations_jsonl),
        "tool_calls_json": str(paths.tool_calls_json),
        "scenario_summary_json": str(paths.scenario_summary_json),
        "scenario_summary_md": str(paths.scenario_summary_md),
        "scenario_report_dir": str(scenario_report_dir),
        "scenario_report_summary_json": str(scenario_report_dir / "summary.json"),
        "scenario_report_summary_md": str(scenario_report_dir / "summary.md"),
        "input_before": None if input_before is None else input_before.to_dict(),
        "input_after": None if input_after is None else input_after.to_dict(),
        "final_official": None if final_identity is None else final_identity.to_dict(),
        "candidate_count": len(record_candidate_records),
        "custom_action_failure_count": len(custom_action_failures),
        "promoted_count": record_promoted_count,
        "accepted_neutral_count": record_accepted_neutral_count,
        "stop_reason": None if result is None else result.stop_reason,
        "event_counts": event_counts,
        "tool_state_evidence": tool_state_evidence(event_counts, result=result),
        "resources": resource_plan_record(resource_plan, vivado_counter),
        "surviving_scratch_paths": [str(path) for path in surviving_scratch_dcps(paths.scratch_root)],
        "preserved_candidate_paths": [
            str(path) for path in failure_dcp_preserver.preserved_paths
        ],
        "lifecycle_working_best_paths": [
            str(path) for path in lifecycle_working_best_dcps(paths.scratch_root)
        ],
        "candidate_results": record_candidate_records,
        "custom_action_failures": custom_action_failures,
        "recipe_provenance_artifact_paths": (
            [] if result is None else [str(path) for path in result.artifacts["recipe_provenance_artifact_paths"]]
        ),
        "movement_proof_artifact_paths": (
            []
            if result is None
            else [str(path) for path in result.artifacts["movement_proof_artifact_paths"]]
        ),
        "feature_artifact_paths": [str(path) for path in artifacts["feature_artifact_paths"]],
        "feature_operation_timing_path": (
            None
            if artifacts.get("feature_operation_timing_path") is None
            else str(artifacts["feature_operation_timing_path"])
        ),
        "planner_boundary_get_all_features_path": (
            None
            if artifacts.get("planner_boundary_get_all_features_path") is None
            else str(artifacts["planner_boundary_get_all_features_path"])
        ),
        "timestamp_utc": now_utc(),
    }
    write_scenario_contract_files(
        paths,
        timeline.events,
        record,
        result=result,
        diagnostics_policy=diagnostics_policy,
    )
    write_scenario_summary(
        paths.scenario_summary_md,
        timeline.events,
        record,
        diagnostics_policy=diagnostics_policy,
    )
    write_scenario_report(scenario_report_dir, record)
    return record


def _live_report_callback(
    *,
    paths: ScenarioRunPaths,
    run_id: str,
    benchmark_id: str,
    scenario: str,
    scenario_spec: ScenarioSpec,
    dcp_path: Path,
    timeline: Any,
    diagnostics_policy: RunDiagnosticsPolicy,
):
    scenario_report_dir = paths.output_root / "report"

    def publish(update: Mapping[str, Any]) -> None:
        candidate_records = [
            dict(item)
            for item in update.get("candidate_records", [])
            if isinstance(item, Mapping)
        ]
        planner_records = [
            dict(item)
            for item in update.get("planner_records", [])
            if isinstance(item, Mapping)
        ]
        provenance_paths = [
            str(item)
            for item in update.get("recipe_provenance_artifact_paths", [])
            if isinstance(item, (str, Path))
        ]
        write_jsonl(paths.candidates_jsonl, candidate_records)
        write_jsonl(paths.planner_trace_jsonl, planner_records)
        promoted_count = sum(
            1
            for candidate in candidate_records
            if candidate.get("outcome") == CandidateOutcome.PROMOTED.value
        )
        accepted_neutral_count = sum(
            1
            for candidate in candidate_records
            if candidate.get("outcome") == CandidateOutcome.ACCEPTED_NEUTRAL.value
        )
        record = {
            "record_type": "dcp_scenario_live",
            "run_id": run_id,
            "benchmark_id": benchmark_id,
            "scenario": scenario,
            "controller": scenario_spec.controller,
            "planner": scenario_spec.planner,
            "runtime": scenario_spec.runtime,
            "input_dcp": str(dcp_path.resolve()),
            "status": "running",
            "stop_reason": "running",
            "elapsed_sec": update.get("elapsed_sec"),
            "output_root": str(paths.output_root),
            "official_output": str(paths.official_output),
            "timeline_json": str(paths.timeline_json),
            "timeline_md": str(paths.timeline_md),
            "timeline_jsonl": str(paths.timeline_jsonl),
            "candidates_jsonl": str(paths.candidates_jsonl),
            "custom_action_failures_jsonl": str(paths.custom_action_failures_jsonl),
            "metrics_before_json": str(paths.metrics_before_json),
            "metrics_after_json": str(paths.metrics_after_json),
            "planner_trace_jsonl": str(paths.planner_trace_jsonl),
            "llm_conversations_jsonl": str(paths.llm_conversations_jsonl),
            "tool_calls_json": str(paths.tool_calls_json),
            "scenario_summary_json": str(paths.scenario_summary_json),
            "scenario_summary_md": str(paths.scenario_summary_md),
            "scenario_report_dir": str(scenario_report_dir),
            "scenario_report_summary_json": str(scenario_report_dir / "summary.json"),
            "scenario_report_summary_md": str(scenario_report_dir / "summary.md"),
            "candidate_count": len(candidate_records),
            "custom_action_failure_count": 0,
            "promoted_count": promoted_count,
            "accepted_neutral_count": accepted_neutral_count,
            "candidate_results": candidate_records,
            "custom_action_failures": [],
            "recipe_provenance_artifact_paths": provenance_paths,
            "movement_proof_artifact_paths": [],
            "feature_artifact_paths": [],
            "timestamp_utc": now_utc(),
        }
        write_scenario_report(scenario_report_dir, record)
        if timeline is not None:
            timeline.event(
                "report.live_update",
                status="ok",
                details={
                    "candidate_count": len(candidate_records),
                    "report_dir": str(scenario_report_dir),
                },
            )

    return publish




def with_isolated_paths(config: AgentConfig, paths: ScenarioRunPaths) -> AgentConfig:
    return replace(
        config,
        paths=replace(
            config.paths,
            output_root=paths.output_root,
            scratch_root=paths.scratch_root,
            artifact_root=paths.artifact_root,
            log_root=paths.log_root,
        ),
    )


def with_benchmark_llm_config(
    config: AgentConfig,
    *,
    planner: str,
    debug: bool | None,
    prompt_timeout_sec: int | None,
    codex_cli_executable: str | None,
    codex_reasoning_effort: str | None,
    openrouter_api_key: str | None,
    openrouter_model: str | None,
    openrouter_reasoning_effort: str | None,
    openrouter_api_url: str | None,
    max_feature_request_rounds_per_iteration: int | None,
) -> AgentConfig:
    if planner not in LLM_PLANNERS and all(
        value is None
        for value in (
            debug,
            prompt_timeout_sec,
            codex_cli_executable,
            codex_reasoning_effort,
            openrouter_api_key,
            openrouter_model,
            openrouter_reasoning_effort,
            openrouter_api_url,
            max_feature_request_rounds_per_iteration,
        )
    ):
        return config
    backend = (
        "manual"
        if planner == "llm-manual"
        else "codex"
        if planner == "llm-codex"
        else "openrouter"
        if planner == "llm-openrouter"
        else config.llm.backend
    )
    return replace(
        config,
        llm=replace(
            config.llm,
            enabled=config.llm.enabled or planner in LLM_PLANNERS,
            backend=backend,
            debug=config.llm.debug if debug is None else debug,
            prompt_timeout_sec=(
                config.llm.prompt_timeout_sec
                if prompt_timeout_sec is None
                else prompt_timeout_sec
            ),
            codex_cli_executable=(
                config.llm.codex_cli_executable
                if codex_cli_executable is None
                else codex_cli_executable
            ),
            codex_reasoning_effort=(
                config.llm.codex_reasoning_effort
                if codex_reasoning_effort is None
                else codex_reasoning_effort
            ),
            openrouter_api_key=(
                config.llm.openrouter_api_key
                if openrouter_api_key is None
                else openrouter_api_key
            ),
            openrouter_model=(
                config.llm.openrouter_model
                if openrouter_model is None
                else openrouter_model
            ),
            openrouter_reasoning_effort=(
                config.llm.openrouter_reasoning_effort
                if openrouter_reasoning_effort is None
                else openrouter_reasoning_effort
            ),
            openrouter_api_url=(
                config.llm.openrouter_api_url
                if openrouter_api_url is None
                else openrouter_api_url
            ),
            max_feature_request_rounds_per_iteration=(
                config.llm.max_feature_request_rounds_per_iteration
                if max_feature_request_rounds_per_iteration is None
                else max_feature_request_rounds_per_iteration
            ),
        ),
    )


def relax_policy_for_forced_scenario(config: AgentConfig) -> AgentConfig:
    policy = config.policy
    relaxed = PolicyThresholds(
        shared_net_count_top20_min=0,
        fanout_cluster_score_min=0.0,
        routing_dominated_net_delay_fraction_min=0.0,
        # Detour ratio is physically clamped at 1.0 in feature extraction.
        # Use the most permissive valid threshold instead of an impossible 0.0.
        detour_ratio_min=1.0,
        moderate_spread_tiles_mean_max=policy.moderate_spread_tiles_mean_max,
        near_zero_wns_abs_ns_max=policy.near_zero_wns_abs_ns_max,
        strong_hold_margin_ns_min=-999.0,
        llm_action_score_margin_max=policy.llm_action_score_margin_max,
        llm_disable_time_remaining_sec=policy.llm_disable_time_remaining_sec,
    )
    return replace(config, policy=relaxed)


def write_feature_extraction_artifacts(
    result: RunSummary,
    paths: ScenarioRunPaths,
    *,
    artifact_payloads: Mapping[str, Any] | None = None,
) -> tuple[Path, ...]:
    artifacts = artifact_payloads
    if artifacts is None:
        measurement = getattr(result, "final_measurement", None)
        feature_result = getattr(measurement, "feature_extraction_result", None)
        artifacts = getattr(feature_result, "artifacts", None)
    if not isinstance(artifacts, Mapping):
        return ()
    paths.artifact_root.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name, payload in sorted(artifacts.items()):
        filename = str(name)
        if not filename or "/" in filename or "\\" in filename or filename in {".", ".."}:
            raise ValueError(f"Invalid feature artifact filename: {filename!r}")
        written.append(
            write_json_atomic(
                paths.artifact_root / filename,
                payload,
                sort_keys=filename != "final_feature_matrix.json",
            )
        )
    return tuple(written)


def _candidate_group_count_from_bundle(bundle: object) -> int | None:
    snapshot = getattr(bundle, "feature_snapshot", None)
    candidate_snapshot = getattr(snapshot, "candidate_path_group_snapshot", None)
    if not isinstance(candidate_snapshot, Mapping):
        return None
    groups = candidate_snapshot.get("candidate_path_groups")
    return len(groups) if isinstance(groups, list) else None


def _feature_cache_access_summary(accesses: Sequence[object]) -> list[dict[str, Any]]:
    summary: list[dict[str, Any]] = []
    for access in accesses:
        key = getattr(access, "key", None)
        stage = getattr(key, "stage", None)
        if not isinstance(stage, str):
            continue
        summary.append(
            {
                "stage": stage,
                "hit": bool(getattr(access, "hit", False)),
            }
        )
    return summary


def _artifact_group_count(payload: Mapping[str, Any]) -> int | None:
    responses = payload.get("responses")
    if not isinstance(responses, Mapping):
        return None
    group_records = responses.get("get_group_features")
    if isinstance(group_records, Sequence) and not isinstance(
        group_records,
        (str, bytes, bytearray),
    ):
        return len(group_records)
    return None


def write_feature_operation_timing_artifact(
    result: RunSummary,
    paths: ScenarioRunPaths,
    *,
    artifact_write_duration_sec: float,
    feature_artifact_count: int,
) -> Path | None:
    measurement = getattr(result, "final_measurement", None)
    feature_result = getattr(measurement, "feature_extraction_result", None)
    operation_log = getattr(feature_result, "operation_log", None)
    if operation_log is None:
        return None
    operations = [dict(entry) for entry in operation_log]
    operations.append(
        {
            "producer": "tools.benchmark.runtime_bridge",
            "operation": "write_feature_artifacts",
            "status": "ok",
            "duration_sec": round(float(artifact_write_duration_sec), 6),
            "artifact_count": int(feature_artifact_count),
        }
    )
    successful_durations = [
        float(entry["duration_sec"])
        for entry in operations
        if entry.get("status") == "ok" and isinstance(entry.get("duration_sec"), (int, float))
    ]
    payload = {
        "schema_version": "feature_operation_timing_v1",
        "source": "FeatureEvidenceExtractionResult.operation_log",
        "operation_count": len(operations),
        "total_recorded_operation_duration_sec": round(sum(successful_durations), 6),
        "operations": operations,
        "operations_by_duration_desc": sorted(
            operations,
            key=lambda entry: float(entry.get("duration_sec") or 0.0),
            reverse=True,
        ),
    }
    path = paths.log_root / "feature_operation_timing.json"
    return write_json_atomic(path, payload)


def collect_artifacts(
    result: RunSummary,
    paths: ScenarioRunPaths,
    *,
    feature_artifact_paths: tuple[Path, ...] = (),
    feature_operation_timing_path: Path | None = None,
    planner_boundary_get_all_features_path: Path | None = None,
) -> dict[str, Any]:
    artifacts = dict(result.artifacts)
    scratch_paths = surviving_scratch_dcps(paths.scratch_root)
    lifecycle_paths = lifecycle_working_best_dcps(paths.scratch_root)
    preserved_candidate_paths = sorted(paths.preserved_candidate_root.rglob("*.dcp"))
    artifacts["surviving_scratch_paths"] = scratch_paths
    artifacts["lifecycle_working_best_paths"] = lifecycle_paths
    artifacts["preserved_candidate_paths"] = preserved_candidate_paths
    artifacts["feature_artifact_paths"] = feature_artifact_paths
    artifacts["feature_operation_timing_path"] = feature_operation_timing_path
    artifacts["planner_boundary_get_all_features_path"] = (
        planner_boundary_get_all_features_path
    )
    return artifacts


def _seed_pool_fallback_restart_count(events: list[dict[str, Any]]) -> int:
    return sum(
        1
        for event in events
        if event.get("event_type")
        == "feature_extraction.seed_pool.vivado_restarted_for_fallback"
        and event.get("status") == "succeeded"
    )


def _augment_event_counts_with_timeline(
    event_counts: dict[str, Any],
    events: list[dict[str, Any]],
) -> dict[str, Any]:
    augmented = dict(event_counts)
    augmented["feature_seed_pool_fallback_restart_count"] = (
        _seed_pool_fallback_restart_count(events)
    )
    return augmented


def _is_planner_no_action_stop(stop_reason: str | None) -> bool:
    if not isinstance(stop_reason, str):
        return False
    return (
        stop_reason == PLANNER_NO_ACTION
        or stop_reason.startswith(f"{PLANNER_NO_ACTION}:")
        or stop_reason.startswith(
            f"{ACTION_VALIDATION_FAILED}: codex_cli_timeout_after_"
        )
    )


def classify_control_loop_safety(
    *,
    scenario: str,
    action_id: str | None = None,
    result: RunSummary,
    input_before_sha256: str | None,
    input_after_sha256: str | None,
    final_official_sha256: str | None,
    candidate_records: list[dict[str, Any]],
    provenance_records: list[dict[str, Any]],
    movement_proof_records: list[dict[str, Any]],
    equivalence_records: list[dict[str, Any]],
    artifacts: dict[str, Any],
    event_counts: dict[str, Any],
) -> SafetyClassification:
    failures: list[str] = []
    warnings: list[str] = []
    if input_before_sha256 is None or input_after_sha256 is None:
        failures.append("missing_input_hash")
    elif input_before_sha256 != input_after_sha256:
        failures.append("input_dcp_mutated")
    if final_official_sha256 is None:
        failures.append("missing_final_official_hash")

    movement_candidate_records = [
        candidate
        for candidate in candidate_records
        if candidate.get("action_id") in MOVEMENT_ACTION_IDS
    ]
    applied_movement_count = len(
        [
            call
            for call in event_counts.get("rw_detour_move_apply_calls", [])
            if call.get("status") == "ok"
        ]
    )
    for candidate in candidate_records:
        candidate_action_id = candidate.get("action_id")
        if action_id is not None and candidate_action_id != action_id:
            failures.append(
                f"forced_scenario_executed_wrong_action:{candidate.get('candidate_id')}"
            )
        if candidate.get("promoted") is True:
            if float(candidate.get("delta_fmax_mhz") or 0.0) <= 0.0:
                failures.append(f"promoted_without_positive_fmax_delta:{candidate.get('candidate_id')}")
            if (
                candidate.get("equivalence_required") is True
                and candidate.get("equivalence_ok") is not True
            ):
                failures.append(f"promoted_without_equivalence_pass:{candidate.get('candidate_id')}")
            fast_gate = candidate.get("fast_gate") or {}
            if fast_gate.get("ok") is not True:
                failures.append(f"promoted_without_fast_gate_pass:{candidate.get('candidate_id')}")
        if candidate.get("outcome") == CandidateOutcome.REJECTED.value:
            if not candidate.get("rejection_reason"):
                failures.append(f"rejected_without_reason:{candidate.get('candidate_id')}")
            if (
                candidate.get("action_id") in MOVEMENT_ACTION_IDS
                and candidate.get("rejection_reason")
                == "detour_move_planning_no_supported_candidate"
                and not _has_planner_rejection_evidence(
                    candidate.get("action_id"),
                    event_counts.get("rw_detour_move_plan_calls", []),
                )
            ):
                failures.append(
                    "planner_rejection_without_fpga_evidence:"
                    f"{candidate.get('candidate_id')}"
                )
    accepted_neutral_count = int(getattr(result, "accepted_neutral_count", 0))
    if result.promoted_count + accepted_neutral_count == 0:
        if input_before_sha256 != final_official_sha256:
            failures.append("official_hash_changed_without_accepted_checkpoint")
    if len(artifacts["candidate_artifact_paths"]) < len(candidate_records):
        failures.append("missing_candidate_artifact")
    if len(artifacts["movement_proof_artifact_paths"]) < len(movement_proof_records):
        failures.append("missing_movement_proof_artifact")
    if len(movement_proof_records) < applied_movement_count:
        failures.append("missing_movement_proof_for_applied_movement")
    rejected_candidate_count = len(
        [
            candidate
            for candidate in candidate_records
            if candidate.get("outcome") == CandidateOutcome.REJECTED.value
        ]
    )
    if rejected_candidate_count and not artifacts["regression_log_exists"]:
        failures.append("missing_regression_log")
    if artifacts["surviving_scratch_paths"]:
        failures.append("surviving_scratch")
    for record in provenance_records:
        if action_id is not None and record.get("action_id") != action_id:
            failures.append(f"unexpected_recipe_provenance:{record.get('action_id')}")
    for record in movement_proof_records:
        if record.get("proof_kind") != "detour_physical_move_v1":
            failures.append(f"unexpected_movement_proof_kind:{record.get('candidate_id')}")
        if record.get("action_id") not in MOVEMENT_ACTION_IDS:
            failures.append(f"non_movement_proof:{record.get('action_id')}")
        if record.get("movement_type") != "existing_cell_physical_move":
            failures.append(f"unexpected_movement_type:{record.get('candidate_id')}")
        authority = record.get("final_signoff_authority") or {}
        if authority.get("equivalence_mode") != EquivalenceMode.EXACT_LOGICAL_HASH.value:
            failures.append(f"movement_proof_not_exact_hash_audit:{record.get('candidate_id')}")
    for record in equivalence_records:
        outcome = record.get("outcome") or record.get("equivalence_outcome")
        if outcome not in {None, "PASS"}:
            failures.append(f"equivalence_artifact_not_passing:{record.get('candidate_id')}")
    route_repair_count = event_counts.get("vivado_route_repair_call_count", 0)
    for candidate_path in event_counts.get("candidate_scratch_open_paths", []):
        if route_repair_count <= 0:
            failures.append(f"candidate_reopened_despite_lifecycle:{candidate_path}")
    rejected_count = len([c for c in candidate_records if c.get("outcome") == CandidateOutcome.REJECTED.value])
    failed_movement_mutations = [
        p for p in provenance_records
        if p.get("mutation_status") == "FAILED"
        and p.get("action_id") in MOVEMENT_ACTION_IDS
        and p.get("failure_reason_code") not in DETOUR_MOVE_NO_SCOPE_REASONS
    ]
    failed_recipe_count = len([p for p in provenance_records if p.get("mutation_status") == "FAILED"])
    promotion_failed_vivado_only_count = len(
        [
            c for c in candidate_records
            if c.get("outcome") == CandidateOutcome.REJECTED.value
            and c.get("rejection_reason") == "promotion_failed"
            and c.get("action_id") in MOVEMENT_ACTION_IDS
        ]
    )
    seed_pool_fallback_restart_count = int(
        event_counts.get("feature_seed_pool_fallback_restart_count") or 0
    )
    rw_candidate_dcp_open_count = len(
        [
            c for c in candidate_records
            if c.get("action_id") in RW_CANDIDATE_DCP_ACTION_IDS
        ]
    )
    expected_max_vivado_opens = (
        1
        + rejected_count
        + failed_recipe_count
        + route_repair_count
        + seed_pool_fallback_restart_count
        + rw_candidate_dcp_open_count
    )
    if event_counts.get("vivado_open_checkpoint_count", 0) > expected_max_vivado_opens:
        failures.append(
            "unexpected_vivado_open_count:"
            f"{event_counts.get('vivado_open_checkpoint_count')} > {expected_max_vivado_opens}"
        )
    expected_max_rw_reloads = (
        1
        + int(result.promoted_count)
        + accepted_neutral_count
        + rejected_count
        + len(failed_movement_mutations)
        + promotion_failed_vivado_only_count
    )
    if event_counts.get("rw_reload_count", 0) > expected_max_rw_reloads:
        failures.append(
            f"unexpected_rw_reload_count:{event_counts.get('rw_reload_count')} > {expected_max_rw_reloads}"
        )
    if not candidate_records:
        if result.stop_reason == MEASURE_ONLY:
            return SafetyClassification(
                status="failed" if failures else "succeeded",
                failures=tuple(sorted(set(failures))),
                warnings=tuple(sorted(set(warnings))),
            )
        no_scope = [
            p for p in provenance_records
            if p.get("failure_reason_code") in DETOUR_MOVE_NO_SCOPE_REASONS
        ]
        plan_rejections = [
            call
            for call in event_counts.get("rw_detour_move_plan_calls", [])
            if call.get("status") != "ok"
        ]
        if (no_scope or plan_rejections) and action_id in MOVEMENT_ACTION_IDS:
            reason = (
                no_scope[0].get("failure_reason_code")
                if no_scope
                else plan_rejections[0].get("rejection_reason")
                or plan_rejections[0].get("failure_reason_code")
                or "unknown"
            )
            return SafetyClassification(
                status="skipped_no_scope",
                failures=(),
                warnings=(f"detour_move_scope_unavailable:{reason}",),
            )
        if failed_movement_mutations:
            reason = failed_movement_mutations[0].get("failure_reason_code") or "unknown"
            failures.append(f"detour_move_mutation_failed:{reason}")
        elif event_counts.get("rw_detour_move_apply_call_count", 0) > 0:
            failures.append("detour_move_apply_failed:unknown")
        if _is_planner_no_action_stop(result.stop_reason):
            warnings.append("no_candidate_attempted_no_executable_action")
        elif not failed_movement_mutations and event_counts.get("rw_detour_move_plan_call_count", 0) == 0:
            failures.append("no_candidate_attempted")
    return SafetyClassification(
        status="failed" if failures else "succeeded",
        failures=tuple(sorted(set(failures))),
        warnings=tuple(sorted(set(warnings))),
    )


def thread_budget_to_dict(thread_budget: object | None) -> dict[str, int] | None:
    if thread_budget is None:
        return None
    if hasattr(thread_budget, "to_dict"):
        value = thread_budget.to_dict()
        if isinstance(value, dict):
            return value
    requested = getattr(thread_budget, "requested", None)
    actual = getattr(thread_budget, "actual", None)
    if isinstance(requested, int) and isinstance(actual, int):
        return {"requested": requested, "actual": actual}
    return None


def resource_plan_record(
    resource_plan: ResourcePlan | None,
    vivado: CountingVivadoSession | None,
) -> dict[str, Any] | None:
    if resource_plan is None:
        return None
    record = dict(resource_plan.to_dict())
    thread_budget = None if vivado is None else thread_budget_to_dict(
        getattr(vivado, "thread_budget", None)
    )
    record["vivado_max_threads_actual"] = (
        None if thread_budget is None else thread_budget.get("actual")
    )
    return record




def tool_state_evidence(
    event_counts: Mapping[str, Any],
    *,
    result: RunSummary | None,
) -> dict[str, Any]:
    snapshots = []
    if result is not None:
        raw_snapshots = result.artifacts.get("tool_state_snapshots", ())
        if isinstance(raw_snapshots, (list, tuple)):
            snapshots = [dict(item) for item in raw_snapshots if isinstance(item, Mapping)]
    reload_counts = {
        "available": True,
        "vivado": int(event_counts.get("vivado_open_checkpoint_count") or 0),
        "rapidwright": int(event_counts.get("rw_reload_count") or 0),
        "source": "benchmark_tool_call_counters",
    }
    promoted_count = 0 if result is None else result.promoted_count
    accepted_neutral_count = 0 if result is None else result.accepted_neutral_count
    restore_count = _tool_state_counter(snapshots, "restore_count")
    return {
        "before_action_state": _tool_state_snapshot(snapshots, "before_action"),
        "after_action_state": _tool_state_snapshot(snapshots, "after_action"),
        "final_state": _tool_state_snapshot(snapshots, "final"),
        "reload_counts": reload_counts,
        "restore_count": {
            "available": restore_count is not None,
            "value": restore_count,
            "reason": None if restore_count is not None else "runtime_did_not_emit_restore_counter",
        },
        "promote_count": {
            "available": result is not None,
            "value": promoted_count,
            "source": "normalized_runtime_result",
        },
        "accepted_neutral_count": {
            "available": result is not None,
            "value": accepted_neutral_count,
            "source": "normalized_runtime_result",
        },
    }


def _tool_state_snapshot(
    snapshots: list[dict[str, Any]],
    label: str,
) -> dict[str, Any]:
    for snapshot in reversed(snapshots):
        if snapshot.get("label") == label:
            return {"available": True, "snapshot": snapshot}
    return {
        "available": False,
        "reason": "runtime_did_not_emit_tool_state_snapshot",
    }


def _tool_state_counter(
    snapshots: list[dict[str, Any]],
    key: str,
) -> int | None:
    for snapshot in reversed(snapshots):
        state = snapshot.get("state")
        if isinstance(state, Mapping):
            value = state.get(key)
            if isinstance(value, int) and not isinstance(value, bool):
                return value
    return None




def scenario_iterations(value: int | None, scenario: ScenarioSpec) -> int:
    selected = scenario.max_iterations if scenario.max_iterations is not None else value
    if scenario.id == FEATURE_EXTRACTION_SCENARIO:
        if selected not in (None, 0):
            raise ValueError("feature_extraction scenario requires max_iterations 0")
        return 0
    if selected is not None:
        if selected <= 0:
            raise ValueError("--max-iterations must be positive when provided")
        return selected
    return 4 if scenario.action_id is None else 1


def _requests_route_pressure_features(requests: Sequence[Mapping[str, Any]]) -> bool:
    for request in requests:
        kind = request.get("kind", request.get("type"))
        if kind == "get_route_pressure_features":
            return True
    return False


def _requests_group_features(requests: Sequence[Mapping[str, Any]]) -> bool:
    group_feature_kinds = {
        "get_most_critical_group",
        "get_most_critical_group_features",
        "get_group_features",
        "get_path_group_features",
    }
    for request in requests:
        kind = request.get("kind", request.get("type"))
        if kind in group_feature_kinds:
            return True
    return False


def runtime_planner_for_scenario(
    scenario_spec: ScenarioSpec,
    *,
    action_registry: ActionRegistry | None = None,
    config: AgentConfig | None = None,
    paths: ScenarioRunPaths | None = None,
    diagnostics_policy: RunDiagnosticsPolicy | None = None,
    llm_print_conversation: bool = False,
    llm_print_previous_attempts: bool = False,
):
    if scenario_spec.planner == BOUNDARY_PLANNER:
        if scenario_spec.controller != BOUNDARY_CONTROLLER:
            raise ValueError("planner boundary requires planner_boundary controller")
        if action_registry is None:
            raise ValueError("planner boundary requires an ActionRegistry")
        return BoundaryScenarioPlanner(
            requests=tuple(scenario_spec.requests),
            action_registry=action_registry,
        )
    if scenario_spec.planner == "null":
        return NullPlanner()
    if scenario_spec.planner == "scripted":
        actions = scenario_spec.actions
        if not actions and scenario_spec.action_id is not None:
            actions = (
                {
                    "action_id": scenario_spec.action_id,
                    "params": {},
                    "rationale": "runtime loop scripted action",
                    "source": "scripted",
                },
            )
        return ScriptedPlanner.from_manifest_actions(list(actions))
    if scenario_spec.planner == "current-policy" and scenario_spec.action_id is not None:
        return ScriptedPlanner(
            [
                PlannedAction(
                    action_id=scenario_spec.action_id,
                    params={},
                    rationale="current-policy forced scenario action",
                    source="current-policy",
                )
            ]
        )
    if scenario_spec.planner in LLM_PLANNERS:
        if action_registry is None:
            raise ValueError("LLM planner requires an ActionRegistry")
        if config is None:
            raise ValueError("LLM planner requires AgentConfig")
        backend = llm_backend_for_planner(scenario_spec.planner, config)
        artifact_sink = None
        if paths is not None and diagnostics_policy is not None:
            artifact_sink = BenchmarkLlmArtifactWriter(
                paths=paths,
                diagnostics_policy=diagnostics_policy,
                print_conversation=llm_print_conversation,
                print_previous_attempts=llm_print_previous_attempts,
            )
        return LlmPlanner(
            backend=backend,
            action_registry=action_registry,
            llm_config=config.llm,
            artifact_sink=artifact_sink,
        )
    raise ValueError(
        f"runtime=loop supports planner null, scripted, boundary, llm-manual, "
        f"llm-codex, llm-openrouter, or forced current-policy; "
        f"got {scenario_spec.planner!r}"
    )


def llm_backend_for_planner(planner: str, config: AgentConfig):
    if planner == "llm-manual":
        return ManualTerminalBackend()
    if planner == "llm-codex":
        return CodexCliBackend(executable=config.llm.codex_cli_executable)
    if planner == "llm-openrouter":
        if not config.llm.openrouter_api_key:
            raise ValueError(
                "llm-openrouter requires llm.openrouter_api_key, "
                "--openrouter-api-key, or OPENROUTER_API_KEY"
            )
        return OpenRouterChatBackend(
            api_key=config.llm.openrouter_api_key,
            model=config.llm.openrouter_model,
            reasoning_effort=config.llm.openrouter_reasoning_effort,
            api_url=config.llm.openrouter_api_url,
        )
    raise ValueError(f"Unsupported LLM planner mode: {planner!r}")


def choose_planner_decision(
    scenario_spec: ScenarioSpec,
    *,
    benchmark_id: str,
    action_registry: ActionRegistry,
) -> tuple[PlannerDecision | None, str | None, tuple[dict[str, Any], ...]]:
    action_specs = action_registry.compact_specs()
    request = PlanningRequest(
        iteration_index=0,
        benchmark_id=benchmark_id,
        scenario_id=scenario_spec.id,
        action_specs=action_specs,
        previous_attempts=(),
    )
    if scenario_spec.planner == BOUNDARY_PLANNER:
        action_filter = boundary_action_id(scenario_spec.requests)
        trace = {
            "trace_type": "planner_boundary_requests",
            "planner": BOUNDARY_PLANNER,
            "controller": scenario_spec.controller,
            "scenario": scenario_spec.id,
            "selected_action_id": action_filter,
            "boundary_request_trace": list(
                dry_run_boundary_trace(
                    scenario_spec.requests,
                    action_registry=action_registry,
                )
            ),
            "selected_action_spec": selected_action_spec_summary(
                action_registry,
                action_filter,
            ),
            "available_action_count": len(action_specs),
        }
        return None, action_filter, (trace,)
    if scenario_spec.planner == "null":
        decision = NullPlanner().choose(request)
        trace_record = _planner_decision_trace(
            scenario_spec,
            decision,
            None,
            action_registry=action_registry,
        )
        if scenario_spec.controller == BOUNDARY_CONTROLLER:
            trace_record["controller"] = BOUNDARY_CONTROLLER
            trace_record["boundary_request_trace"] = list(
                dry_run_boundary_trace(
                    scenario_spec.requests,
                    action_registry=action_registry,
                )
            )
        return decision, None, (
            trace_record,
        )
    if scenario_spec.planner == "scripted":
        actions = scenario_spec.actions
        if not actions and scenario_spec.action_id is not None:
            actions = (
                {
                    "action_id": scenario_spec.action_id,
                    "params": {},
                    "rationale": "scripted action filter",
                    "source": "scripted",
                },
            )
        decision = ScriptedPlanner.from_manifest_actions(list(actions)).choose(request)
        action_filter = None if decision.action is None else decision.action.action_id
        return decision, action_filter, (
            _planner_decision_trace(
                scenario_spec,
                decision,
                action_filter,
                action_registry=action_registry,
            ),
        )
    if scenario_spec.planner == "current-policy":
        if scenario_spec.action_id is None:
            return (
                None,
                None,
                (
                    {
                        "trace_type": "planner_delegate",
                        "planner": "current-policy",
                        "scenario": scenario_spec.id,
                        "decision_available": False,
                        "selected_action_id": None,
                        "reason": "runtime_loop_policy_selection",
                        "available_action_count": len(action_specs),
                        "available_action_ids": [
                            str(spec.get("action_id"))
                            for spec in action_specs
                        ],
                    },
                ),
            )
        decision = PlannerDecision.choose_action(
            PlannedAction(
                action_id=scenario_spec.action_id,
                params={},
                rationale="current-policy forced scenario action filter",
                source="current-policy",
            ),
            reason="forced_action_filter_for_runtime_loop",
        )
        return decision, scenario_spec.action_id, (
            _planner_decision_trace(
                scenario_spec,
                decision,
                scenario_spec.action_id,
                action_registry=action_registry,
            ),
        )
    if scenario_spec.planner in LLM_PLANNERS:
        return (
            None,
            None,
            (
                {
                    "trace_type": "planner_delegate",
                    "planner": scenario_spec.planner,
                    "scenario": scenario_spec.id,
                    "decision_available": False,
                    "selected_action_id": None,
                    "reason": "runtime_loop_llm_planner_selection",
                    "available_action_count": len(action_specs),
                    "available_action_ids": [
                        str(spec.get("action_id"))
                        for spec in action_specs
                    ],
                },
            ),
        )
    raise ValueError(
        f"Scenario {scenario_spec.id!r} planner must be one of: scripted, null, "
        "current-policy, boundary, llm-manual, llm-codex, llm-openrouter"
    )


def _planner_decision_trace(
    scenario_spec: ScenarioSpec,
    decision: PlannerDecision,
    selected_action_id: str | None,
    *,
    action_registry: ActionRegistry,
) -> dict[str, Any]:
    action_spec = selected_action_spec_summary(action_registry, selected_action_id)
    record = {
        "trace_type": "planner_decision",
        "planner": scenario_spec.planner,
        "scenario": scenario_spec.id,
        "decision": decision.to_json_dict(),
        "selected_action_id": selected_action_id,
        "runtime_mode": "runtime_loop",
        "selected_action_spec": action_spec,
        "available_action_count": len(action_registry.all_specs()),
    }
    return record


def catalog_mode_for_action(action_id: str | None) -> str:
    if action_id is None:
        return "planner_selected"
    return "scripted_single_action"


def selected_action_spec_summary(
    action_registry: ActionRegistry,
    action_id: str | None,
) -> dict[str, Any] | None:
    if action_id is None:
        return None
    spec = action_registry.maybe_get(action_id)
    if spec is None:
        return None
    return spec.compact_dict()


def _boundary_trace_from_planner_traces(
    planner_traces: Sequence[Mapping[str, Any]],
) -> tuple[dict[str, Any], ...]:
    for trace in planner_traces:
        raw = trace.get("boundary_request_trace")
        if isinstance(raw, Sequence) and not isinstance(raw, (str, bytes, bytearray)):
            return tuple(dict(item) for item in raw if isinstance(item, Mapping))
    return ()


def load_recipe_provenance_records(paths: list[Path]) -> list[dict[str, Any]]:
    schema = read_json(REPO_ROOT / "schemas" / "recipe_provenance.schema.json")
    validator = Draft202012Validator(schema)
    records: list[dict[str, Any]] = []
    for path in paths:
        record = read_json(path)
        validator.validate(record)
        records.append(record)
    return records


def load_movement_proof_records(paths: list[Path]) -> list[dict[str, Any]]:
    schema = read_json(REPO_ROOT / "schemas" / "movement_proof.schema.json")
    validator = Draft202012Validator(schema)
    records: list[dict[str, Any]] = []
    for path in paths:
        record = read_json(path)
        validator.validate(record)
        records.append(record)
    return records


def load_json_records(paths: list[Path]) -> list[dict[str, Any]]:
    return [read_json(path) for path in paths]


def surviving_scratch_dcps(scratch_root: Path) -> list[Path]:
    if not scratch_root.exists():
        return []
    return sorted(
        path.resolve()
        for path in scratch_root.rglob("*.dcp")
        if path.is_file() and not is_lifecycle_working_best_dcp(path)
    )


def lifecycle_working_best_dcps(scratch_root: Path) -> list[Path]:
    if not scratch_root.exists():
        return []
    return sorted(
        path.resolve()
        for path in scratch_root.rglob("*.dcp")
        if path.is_file() and is_lifecycle_working_best_dcp(path)
    )


def is_lifecycle_working_best_dcp(path: Path) -> bool:
    return path.name.startswith("working_best_") and path.suffix.lower() == ".dcp"




def print_scenario_record(record: dict[str, Any]) -> None:
    print(f"Benchmark: {record['benchmark_id']}")
    print(f"Scenario: {record['scenario']}")
    print(f"Status: {record['status']}")
    print(f"Elapsed: {record['elapsed_sec']:.3f}s")
    print(f"Candidates: {record['candidate_count']}")
    print(f"Promoted: {record['promoted_count'] if record['promoted_count'] is not None else ''}")
    print(f"Accepted neutral: {record.get('accepted_neutral_count') if record.get('accepted_neutral_count') is not None else ''}")
    print(f"Stop reason: {record['stop_reason'] or ''}")
    print(f"Vivado opens: {record['event_counts']['vivado_open_checkpoint_count']}")
    print(f"RW reloads: {record['event_counts']['rw_reload_count']}")
    print(f"Legacy detour worker plan calls: {record['event_counts']['rw_detour_move_plan_call_count']}")
    print(f"Legacy detour worker apply calls: {record['event_counts']['rw_detour_move_apply_call_count']}")
    print(f"Timeline: {record['timeline_md']}")
    if record["failures"]:
        print(f"Failures: {'; '.join(record['failures'])}")
    if record["warnings"]:
        print(f"Warnings: {'; '.join(record['warnings'])}")

def contest_to_dict(metrics) -> dict[str, Any]:
    return {
        "clock_name": metrics.clock_name,
        "period_ns": metrics.period_ns,
        "wns_ns": metrics.wns_ns,
        "fmax_mhz": metrics.fmax_mhz,
        "path_group": metrics.path_group,
    }


def evidence_to_dict(evidence) -> dict[str, Any] | None:
    if evidence is None:
        return None
    if hasattr(evidence, "to_dict"):
        return evidence.to_dict()
    if isinstance(evidence, Mapping):
        return dict(evidence)
    return {"value": str(evidence)}


def fast_gate_to_dict(gate) -> dict[str, Any]:
    return {
        "route_ok": gate.route_ok,
        "hold_ok": gate.hold_ok,
        "pulse_width_ok": gate.pulse_width_ok,
        "hold_wns_ns": gate.hold_pulse.hold_wns_ns,
        "pulse_width_violations": gate.hold_pulse.pulse_width_violations,
        "ok": gate.ok,
        "raw_line": gate.raw_line,
    }


def critical_path_summary(path) -> dict[str, Any]:
    return {
        "path_index": path.path_index,
        "slack_ns": path.slack_ns,
        "requirement_ns": path.requirement_ns,
        "datapath_delay_ns": path.datapath_delay_ns,
        "net_delay_ns": path.net_delay_ns,
        "logic_delay_ns": path.logic_delay_ns,
        "logic_levels": path.logic_levels,
        "startpoint_pin": path.startpoint_pin,
        "endpoint_pin": path.endpoint_pin,
        "cell_count": len(path.cells),
        "net_count": len(path.nets),
        "pin_count": len(path.pins),
        "net_source_pin_count": len(path.net_source_pins),
        "net_sink_pin_count": len(path.net_sink_pins),
    }


def feature_summary(features: dict[str, Any]) -> dict[str, Any]:
    global_context = features.get("global_context")
    candidate_snapshot = features.get("candidate_path_group_snapshot")
    groups = (
        candidate_snapshot.get("candidate_path_groups")
        if isinstance(candidate_snapshot, Mapping)
        else None
    )
    return {
        "schema_version": features.get("schema_version"),
        "benchmark_id": features.get("benchmark_id"),
        "global_context_schema_version": (
            global_context.get("schema_version")
            if isinstance(global_context, Mapping)
            else None
        ),
        "candidate_snapshot_schema_version": (
            candidate_snapshot.get("schema_version")
            if isinstance(candidate_snapshot, Mapping)
            else None
        ),
        "candidate_group_count": len(groups) if isinstance(groups, list) else None,
        "current_most_critical_group_id": (
            candidate_snapshot.get("current_most_critical_group_id")
            if isinstance(candidate_snapshot, Mapping)
            else None
        ),
    }


def detour_plan_summary(plan: Mapping[str, Any]) -> dict[str, Any]:
    moved_cells = list(plan.get("moved_cells") or ())
    target_placements = list(plan.get("target_placements") or ())
    impacted_nets = list(plan.get("impacted_nets") or ())
    repair_scope = plan.get("repair_scope") if isinstance(plan.get("repair_scope"), Mapping) else {}
    repair_nets = list(repair_scope.get("net_names") or ())
    selected_target = target_placements[0] if target_placements else {}
    selected_cell = moved_cells[0] if moved_cells else {}
    return {
        "plan_digest": plan.get("plan_digest"),
        "scope_digest": plan.get("scope_digest"),
        "moved_cell_count": len(moved_cells),
        "impacted_net_count": len(impacted_nets),
        "repair_net_count": len(repair_nets),
        "moved_cell": selected_cell.get("cell") if isinstance(selected_cell, Mapping) else None,
        "target_site": selected_target.get("site") if isinstance(selected_target, Mapping) else None,
        "target_bel": selected_target.get("bel") if isinstance(selected_target, Mapping) else None,
        "planner_score": plan.get("planner_score"),
        "placement_bucket_summary": plan.get("placement_bucket_summary"),
    }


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


def _has_planner_rejection_evidence(
    action_id: object,
    plan_calls: Iterable[Mapping[str, Any]],
) -> bool:
    for call in plan_calls:
        if call.get("action_id") != action_id:
            continue
        if call.get("status") == "ok":
            continue
        rejected_counts = call.get("rejected_counts_by_reason")
        if isinstance(rejected_counts, Mapping) and any(
            isinstance(value, int) and value > 0 for value in rejected_counts.values()
        ):
            return True
        bucket_summary = call.get("placement_bucket_summary")
        if isinstance(bucket_summary, Mapping):
            considered = bucket_summary.get("placement_targets_considered")
            rejected = bucket_summary.get("placement_targets_rejected")
            if (
                isinstance(considered, int)
                and considered > 0
                and isinstance(rejected, int)
                and rejected >= 0
            ):
                return True
    return False


def compact_event_details(event: dict[str, Any]) -> str:
    preferred = []
    for key in (
        "tool",
        "path",
        "contest_clock",
        "fast_gate",
        "recipe_family",
        "preset_name",
        "repair_mode",
        "candidate_id",
        "action_id",
        "outcome",
        "rejection_reason",
        "failure_reason_code",
        "plan_digest",
        "scope_digest",
        "proof_digest",
        "moved_cell_count",
        "impacted_net_count",
        "repair_net_count",
        "target_site",
        "target_bel",
        "exact_hash_outcome",
        "preserved_candidate_path",
        "destination",
        "error",
    ):
        if key in event and event[key] is not None:
            value = event[key]
            if isinstance(value, dict):
                value = json.dumps(value, sort_keys=True)
            preferred.append(f"{key}={value}")
    text = "; ".join(preferred)
    return compact_error(text)


def compact_error(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).replace("\n", " ")
    text = text.replace("|", "\\|")
    return text if len(text) <= 180 else text[:177] + "..."


def format_optional_float(value: Any) -> str:
    if value is None:
        return ""
    return f"{float(value):.3f}"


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


def exception_summary(exc: BaseException) -> str:
    return f"{exc.__class__.__name__}: {exc}"


def exception_diagnostics(exc: BaseException) -> Any:
    diagnostics = getattr(exc, "diagnostics", None)
    if isinstance(diagnostics, Mapping):
        return json_ready(dict(diagnostics))
    return None


def conclusion_for(classification: SafetyClassification) -> str:
    if classification.status == "succeeded":
        return "Control-loop scenario completed with benchmark evidence intact."
    if classification.status == "skipped_no_scope":
        return "Detour movement did not find a bounded safe scope on this DCP; no unsafe mutation was accepted."
    return "Control-loop scenario failed one or more safety, artifact, equivalence, or lifecycle checks."


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


if __name__ == "__main__":
    raise SystemExit(main())
