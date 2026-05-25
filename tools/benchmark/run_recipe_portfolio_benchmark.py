from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
import traceback
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

import yaml
from jsonschema import Draft202012Validator


TOOL_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOL_DIR.parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from fpl26_agent.actions import ActionRegistry, build_default_action_registry
from fpl26_agent.config import AgentConfig, PolicyThresholds, discover_rapidwright_jar, load_config
from fpl26_agent.history.candidate_store import CandidateStore
from fpl26_agent.planning import (
    NullPlanner,
    PlannedAction,
    PlannerDecision,
    PlanningRequest,
    ScriptedPlanner,
)
from fpl26_agent.runtime.context import RunContext, RunIdentity
from fpl26_agent.runtime.compat import (
    BenchmarkRunRequest,
    NO_EXECUTABLE_ACTION,
    RunSummary,
    catalog_mode_for_action,
    run_compatible_control_loop,
)
from fpl26_agent.runtime.loop import run_optimizer_loop
from fpl26_agent.resources import ResourcePlan, resolve_resource_plan
from fpl26_agent.sessions.rw_worker_client import RwWorkerClient
from fpl26_agent.sessions.vivado_session import VivadoSession
from fpl26_agent.types import ActionId, CandidateOutcome, EquivalenceMode
from fpl26_agent.utils.json_io import read_json, write_json_atomic
from fpl26_agent.validation.checkpoint_manager import (
    discard_checkpoint_bundle,
    fingerprint_checkpoint,
)


DEFAULT_OUTPUT_DIR = TOOL_DIR / "outputs"
DEFAULT_WORK_DIR = TOOL_DIR / "_work"
JAVA_SOURCE_ROOT = REPO_ROOT / "java" / "rw_worker" / "src" / "main" / "java"
SAFE_ARTIFACT_ID_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+$")

POLICY_SCENARIO = "policy"
MOVEMENT_SCENARIOS = (
    ActionId.MOVE_DETOUR_GUIDED.value,
    ActionId.MOVE_DETOUR_GUIDED_FENCE_AWARE.value,
)
SMOKE_ACTION_SCENARIOS = (
    ActionId.PHYSOPT_RUNTIME.value,
    ActionId.PHYSOPT_EXPLORE.value,
)
DEFAULT_SCENARIOS = (ActionId.PHYSOPT_RUNTIME.value,)
MOVEMENT_ACTION_IDS = set(MOVEMENT_SCENARIOS)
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
class ScenarioRunPaths:
    output_root: Path
    scratch_root: Path
    artifact_root: Path
    log_root: Path
    preserved_candidate_root: Path
    official_output: Path
    worker_home: Path
    timeline_json: Path
    timeline_md: Path
    timeline_jsonl: Path
    candidates_jsonl: Path
    metrics_before_json: Path
    metrics_after_json: Path
    planner_trace_jsonl: Path
    tool_calls_json: Path
    scenario_summary_json: Path
    scenario_summary_md: Path


@dataclass(frozen=True)
class SafetyClassification:
    status: str
    failures: tuple[str, ...]
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class BenchmarkSpec:
    id: str
    path_filter: str | None = None


@dataclass(frozen=True)
class ScenarioSpec:
    id: str
    planner: str = "current-policy"
    runtime: str = "compat"
    action_id: str | None = None
    max_iterations: int | None = None
    actions: tuple[Mapping[str, Any], ...] = ()

    @property
    def controller_scenario(self) -> str:
        return self.action_id or POLICY_SCENARIO


@dataclass(frozen=True)
class DcpRetentionOptions:
    save_output_dcp: bool = False
    save_scratch_dcps: bool = False

    def to_json_dict(self) -> dict[str, bool]:
        return {
            "save_output_dcp": self.save_output_dcp,
            "save_scratch_dcps": self.save_scratch_dcps,
        }


@dataclass(frozen=True)
class DcpCleanupResult:
    removed_paths: tuple[Path, ...] = ()
    retained_paths: tuple[Path, ...] = ()
    errors: tuple[dict[str, str], ...] = ()

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "removed_paths": [str(path) for path in self.removed_paths],
            "retained_paths": [str(path) for path in self.retained_paths],
            "errors": list(self.errors),
        }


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
    ) -> None:
        self.run_id = run_id
        self.benchmark_id = benchmark_id
        self.scenario = scenario
        self.input_dcp = input_dcp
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
            record.update(json_ready(details))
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


class FailureDcpPreserver:
    def __init__(
        self,
        *,
        root: Path | None,
        timeline: TimelineLogger,
    ) -> None:
        self.root = None if root is None else root.resolve()
        self.timeline = timeline
        self._records: list[dict[str, Any]] = []
        self._pending_by_source: dict[str, dict[str, Any]] = {}

    @property
    def preserved_paths(self) -> list[Path]:
        return [
            Path(record["destination"])
            for record in self._records
            if record.get("state") != "discarded"
            and Path(str(record.get("destination"))).is_file()
        ]

    def preserve_existing(
        self,
        source: str | Path,
        *,
        reason: str,
        keep: bool,
        details: Mapping[str, Any] | None = None,
    ) -> Path | None:
        if self.root is None:
            return None
        source_path = Path(source).resolve()
        if not source_path.is_file():
            self.timeline.event(
                "candidate.preserve",
                status="skipped",
                details={
                    "reason": reason,
                    "source": str(source_path),
                    "message": "source_dcp_not_found",
                    **dict(details or {}),
                },
            )
            return None
        destination = self._next_destination(source_path.name, reason)
        try:
            self._copy_checkpoint_bundle(source_path, destination)
            identity = fingerprint_checkpoint(destination)
        except Exception as exc:
            self.timeline.event(
                "candidate.preserve",
                status="failed",
                details={
                    "reason": reason,
                    "source": str(source_path),
                    "destination": str(destination),
                    **dict(details or {}),
                },
                error=exc,
                traceback_text=traceback.format_exc(),
            )
            return None
        record = {
            "reason": reason,
            "source": str(source_path),
            "destination": str(destination),
            "state": "kept" if keep else "pending",
            "identity": identity.to_dict(),
        }
        self._records.append(record)
        if not keep:
            self._pending_by_source[str(source_path)] = record
        self.timeline.event(
            "candidate.preserve",
            details={
                **record,
                "preserved_candidate_count": len(self.preserved_paths),
                **dict(details or {}),
            },
        )
        return destination

    def preserve_vivado_current(
        self,
        *,
        save_checkpoint,
        source_hint: str | Path | None,
        reason: str,
        details: Mapping[str, Any] | None = None,
    ) -> Path | None:
        if self.root is None:
            return None
        hint_name = (
            Path(source_hint).name
            if source_hint is not None
            else "vivado_current.dcp"
        )
        destination = self._next_destination(hint_name, reason)
        try:
            save_checkpoint(destination)
            identity = fingerprint_checkpoint(destination)
        except Exception as exc:
            self.timeline.event(
                "candidate.preserve",
                status="failed",
                details={
                    "reason": reason,
                    "source": "vivado_current_design",
                    "source_hint": None if source_hint is None else str(source_hint),
                    "destination": str(destination),
                    **dict(details or {}),
                },
                error=exc,
                traceback_text=traceback.format_exc(),
            )
            return None
        record = {
            "reason": reason,
            "source": "vivado_current_design",
            "source_hint": None if source_hint is None else str(source_hint),
            "destination": str(destination),
            "state": "kept",
            "identity": identity.to_dict(),
        }
        self._records.append(record)
        self.timeline.event(
            "candidate.preserve",
            details={
                **record,
                "preserved_candidate_count": len(self.preserved_paths),
                **dict(details or {}),
            },
        )
        return destination

    def resolve_candidate_result(self, result: Any) -> None:
        checkpoint_path = getattr(result, "checkpoint_path", None)
        if checkpoint_path is None:
            return
        source = str(Path(checkpoint_path).resolve())
        record = self._pending_by_source.pop(source, None)
        if record is None:
            return
        candidate_id = str(getattr(result, "candidate_id", "") or "")
        outcome = getattr(getattr(result, "outcome", None), "value", None)
        if outcome is None:
            outcome = str(getattr(result, "outcome", "") or "")
        rejection_reason = getattr(result, "rejection_reason", None)
        promoted = bool(getattr(result, "promoted", False))
        if promoted:
            self._discard_record(
                record,
                reason="promoted_candidate_no_failure_artifact_needed",
                candidate_id=candidate_id,
                outcome=outcome,
            )
            return
        if not self._should_keep_rejected_candidate(rejection_reason):
            self._discard_record(
                record,
                reason=(
                    "non_forensic_candidate_rejection:"
                    f"{rejection_reason or 'unknown'}"
                ),
                candidate_id=candidate_id,
                outcome=outcome,
            )
            return
        destination = Path(str(record["destination"]))
        final_destination = self._rename_for_rejection(
            destination,
            candidate_id=candidate_id,
            rejection_reason=str(rejection_reason or "rejected"),
        )
        record["destination"] = str(final_destination)
        record["state"] = "kept"
        record["candidate_id"] = candidate_id
        record["outcome"] = outcome
        record["rejection_reason"] = rejection_reason
        self.timeline.event(
            "candidate.preserve.resolved",
            details={
                "candidate_id": candidate_id,
                "outcome": outcome,
                "rejection_reason": rejection_reason,
                "destination": str(final_destination),
                "preserved_candidate_count": len(self.preserved_paths),
            },
        )

    def _should_keep_rejected_candidate(self, rejection_reason: object) -> bool:
        return str(rejection_reason or "") in FORENSIC_CANDIDATE_REJECTION_REASONS

    def _next_destination(self, source_name: str, reason: str) -> Path:
        assert self.root is not None
        self.root.mkdir(parents=True, exist_ok=True)
        safe_reason = filesystem_safe_id(reason)
        source_path = Path(source_name)
        suffix = source_path.suffix or ".dcp"
        stem = filesystem_safe_id(source_path.stem) or "candidate"
        return self.root / f"{len(self._records) + 1:04d}_{safe_reason}_{stem}{suffix}"

    def _copy_checkpoint_bundle(self, source: Path, destination: Path) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
        destination.chmod(destination.stat().st_mode | 0o200)
        source_edf = source.with_suffix(".edf")
        if source_edf.is_file():
            destination_edf = destination.with_suffix(".edf")
            shutil.copyfile(source_edf, destination_edf)
            destination_edf.chmod(destination_edf.stat().st_mode | 0o200)

    def _discard_record(
        self,
        record: dict[str, Any],
        *,
        reason: str,
        candidate_id: str,
        outcome: str,
    ) -> None:
        destination = Path(str(record["destination"]))
        removed: list[str] = []
        for path in (destination, destination.with_suffix(".edf")):
            if not path.exists():
                continue
            try:
                path.chmod(path.stat().st_mode | 0o200)
                path.unlink()
                removed.append(str(path))
            except Exception as exc:
                self.timeline.event(
                    "candidate.preserve.discard",
                    status="failed",
                    details={
                        "candidate_id": candidate_id,
                        "outcome": outcome,
                        "reason": reason,
                        "path": str(path),
                    },
                    error=exc,
                    traceback_text=traceback.format_exc(),
                )
                return
        record["state"] = "discarded"
        self.timeline.event(
            "candidate.preserve.discard",
            details={
                "candidate_id": candidate_id,
                "outcome": outcome,
                "reason": reason,
                "removed_paths": removed,
            },
        )

    def _rename_for_rejection(
        self,
        destination: Path,
        *,
        candidate_id: str,
        rejection_reason: str,
    ) -> Path:
        if not destination.exists():
            return destination
        suffix = destination.suffix
        final = destination.with_name(
            destination.stem
            + "__"
            + filesystem_safe_id(candidate_id or "candidate")
            + "__"
            + filesystem_safe_id(rejection_reason or "rejected")
            + suffix
        )
        if final == destination:
            return destination
        try:
            shutil.move(str(destination), str(final))
            source_edf = destination.with_suffix(".edf")
            if source_edf.is_file():
                shutil.move(str(source_edf), str(final.with_suffix(".edf")))
            return final
        except Exception as exc:
            self.timeline.event(
                "candidate.preserve.rename",
                status="failed",
                details={
                    "source": str(destination),
                    "destination": str(final),
                    "candidate_id": candidate_id,
                    "rejection_reason": rejection_reason,
                },
                error=exc,
                traceback_text=traceback.format_exc(),
            )
            return destination


class CountingVivadoSession:
    def __init__(
        self,
        inner: VivadoSession,
        timeline: TimelineLogger,
        preserved_candidate_root: Path | None = None,
        failure_dcp_preserver: FailureDcpPreserver | None = None,
    ) -> None:
        self._inner = inner
        self._timeline = timeline
        self._failure_dcp_preserver = failure_dcp_preserver or FailureDcpPreserver(
            root=preserved_candidate_root,
            timeline=timeline,
        )
        self.open_checkpoint_paths: list[Path] = []
        self.save_checkpoint_paths: list[Path] = []
        self.physopt_calls: list[dict[str, Any]] = []
        self.route_repair_calls: list[dict[str, Any]] = []
        self.current_edif_exports: list[Path] = []
        self.path_edif_exports: list[dict[str, str]] = []
        self._current_checkpoint_path: Path | None = None

    @property
    def preserved_candidate_paths(self) -> list[Path]:
        return self._failure_dcp_preserver.preserved_paths

    def __enter__(self):
        started = time.perf_counter()
        self._timeline.event(
            "tool.startup.start",
            details={
                "tool": "vivado",
                "executable": getattr(self._inner, "executable", None),
            },
        )
        try:
            self._inner.__enter__()
        except Exception as exc:
            self._timeline.event(
                "tool.startup.end",
                status="failed",
                duration_sec=time.perf_counter() - started,
                details={"tool": "vivado"},
                error=exc,
                traceback_text=traceback.format_exc(),
            )
            raise
        self._timeline.event(
            "tool.startup.end",
            duration_sec=time.perf_counter() - started,
            details={
                "tool": "vivado",
                "thread_budget": thread_budget_to_dict(
                    getattr(self._inner, "thread_budget", None)
                ),
            },
        )
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return self._inner.__exit__(exc_type, exc, tb)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    def open_checkpoint(self, dcp_path: str | Path) -> object:
        path = Path(dcp_path).resolve()
        started = time.perf_counter()
        try:
            result = self._inner.open_checkpoint(path)
        except Exception as exc:
            preserved_path = self._failure_dcp_preserver.preserve_existing(
                path,
                reason="vivado_open_checkpoint_failed",
                keep=True,
                details={"open_count_before": len(self.open_checkpoint_paths)},
            )
            self._timeline.event(
                "vivado.open_checkpoint",
                status="failed",
                duration_sec=time.perf_counter() - started,
                details={
                    "path": str(path),
                    "open_count_before": len(self.open_checkpoint_paths),
                    "preserved_candidate_path": None
                    if preserved_path is None
                    else str(preserved_path),
                },
                error=exc,
                traceback_text=traceback.format_exc(),
            )
            raise
        self.open_checkpoint_paths.append(path)
        self._current_checkpoint_path = path
        self._timeline.event(
            "vivado.open_checkpoint",
            duration_sec=time.perf_counter() - started,
            details={
                "path": str(path),
                "open_count": len(self.open_checkpoint_paths),
            },
        )
        return result

    def sync_replica_placements(
        self,
        replica_placements,
        *,
        timeout_sec: int | float,
    ) -> object:
        placements = [dict(item) for item in replica_placements]
        planned_known = [
            bool(
                item.get("planned_site")
                and item.get("actual_site")
                and item.get("planned_bel")
                and item.get("actual_bel")
            )
            for item in placements
        ]
        rw_placement_exact = (
            all(
                str(item.get("planned_site")) == str(item.get("actual_site"))
                and str(item.get("planned_bel")) == str(item.get("actual_bel"))
                for item in placements
            )
            if planned_known and all(planned_known)
            else None
        )
        details = {
            "candidate_dcp_path": None
            if self._current_checkpoint_path is None
            else str(self._current_checkpoint_path),
            "replicas": placements,
            "rw_placement_exact": rw_placement_exact,
            "timeout_sec": timeout_sec,
        }
        self._timeline.event(
            "vivado.replica_placement_sync.start",
            status="started",
            details=details,
        )
        started = time.perf_counter()
        try:
            result = self._inner.sync_replica_placements(
                placements,
                timeout_sec=timeout_sec,
            )
        except Exception as exc:
            failure_details = dict(details)
            diagnostics = exception_diagnostics(exc)
            if diagnostics is not None:
                failure_details["vivado_timeout_diagnostics"] = diagnostics
            self._timeline.event(
                "vivado.replica_placement_sync.failed",
                status="failed",
                duration_sec=time.perf_counter() - started,
                details=failure_details,
                error=exc,
                traceback_text=traceback.format_exc(),
            )
            raise
        self._timeline.event(
            "vivado.replica_placement_sync.end",
            duration_sec=time.perf_counter() - started,
            details={
                **details,
                "sync_result": result,
            },
        )
        return result

    def record_candidate_failure_root_cause(
        self,
        *,
        reason: str,
        candidate_dcp_path: str | Path,
        restore_attempted: bool,
        cleanup_on_failure: bool,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        self._timeline.event(
            "candidate.failure.root_cause",
            status="failed",
            details={
                "reason": reason,
                "candidate_path": str(Path(candidate_dcp_path).resolve()),
                "restore_attempted": restore_attempted,
                "cleanup_on_failure": cleanup_on_failure,
                "open_count": len(self.open_checkpoint_paths),
                **(dict(details) if details else {}),
            },
        )

    def save_checkpoint(self, dcp_path: str | Path) -> object:
        path = Path(dcp_path).resolve()
        started = time.perf_counter()
        try:
            result = self._inner.save_checkpoint(path)
            identity = fingerprint_checkpoint(path)
        except Exception as exc:
            preserved_path = self._failure_dcp_preserver.preserve_vivado_current(
                save_checkpoint=self._inner.save_checkpoint,
                source_hint=path,
                reason="vivado_save_checkpoint_failed",
                details={"save_count_before": len(self.save_checkpoint_paths)},
            )
            self._timeline.event(
                "candidate.saved",
                status="failed",
                duration_sec=time.perf_counter() - started,
                details={
                    "path": str(path),
                    "save_count_before": len(self.save_checkpoint_paths),
                    "preserved_candidate_path": None
                    if preserved_path is None
                    else str(preserved_path),
                },
                error=exc,
                traceback_text=traceback.format_exc(),
            )
            raise
        self.save_checkpoint_paths.append(path)
        self._current_checkpoint_path = path
        preserved_path = None
        if path.name.startswith("scratch_"):
            preserved_path = self._failure_dcp_preserver.preserve_existing(
                path,
                reason="pending_gate_candidate",
                keep=False,
                details={"save_count": len(self.save_checkpoint_paths)},
            )
        self._timeline.event(
            "candidate.saved",
            duration_sec=time.perf_counter() - started,
            details={
                "path": str(path),
                "identity": identity.to_dict(),
                "save_count": len(self.save_checkpoint_paths),
                "preserved_candidate_path": None
                if preserved_path is None
                else str(preserved_path),
            },
        )
        return result

    def query_contest_clock(self, clock_name: str):
        started = time.perf_counter()
        try:
            metrics = self._inner.query_contest_clock(clock_name)
        except Exception as exc:
            self._timeline.event(
                "vivado.contest_clock",
                status="failed",
                duration_sec=time.perf_counter() - started,
                details={"clock_name": clock_name},
                error=exc,
                traceback_text=traceback.format_exc(),
            )
            raise
        self._timeline.event(
            "vivado.contest_clock",
            duration_sec=time.perf_counter() - started,
            details={"contest_clock": contest_to_dict(metrics)},
        )
        return metrics

    def query_contest_critical_paths(self, clock_name: str, max_paths: int):
        started = time.perf_counter()
        try:
            diversity_evidence = None
            if hasattr(self._inner, "query_contest_critical_paths_with_diversity"):
                paths, diversity_evidence = self._inner.query_contest_critical_paths_with_diversity(
                    clock_name,
                    max_paths,
                )
            else:
                paths = self._inner.query_contest_critical_paths(clock_name, max_paths)
        except Exception as exc:
            self._timeline.event(
                "vivado.critical_paths",
                status="failed",
                duration_sec=time.perf_counter() - started,
                details={"clock_name": clock_name, "requested_path_count": max_paths},
                error=exc,
                traceback_text=traceback.format_exc(),
            )
            raise
        artifact = self._critical_paths_artifact(paths, diversity_evidence)
        self._timeline.event(
            "vivado.critical_paths",
            duration_sec=time.perf_counter() - started,
            details={
                "clock_name": clock_name,
                "requested_path_count": max_paths,
                "returned_path_count": len(paths),
                "critical_paths_artifact": str(artifact),
                "critical_path_diversity": evidence_to_dict(diversity_evidence),
                "critical_path_summary": [critical_path_summary(path) for path in paths[:5]],
            },
        )
        return paths

    def query_contest_clock_and_critical_paths(self, clock_name: str, max_paths: int):
        started = time.perf_counter()
        try:
            diversity_evidence = None
            if hasattr(self._inner, "query_contest_clock_critical_paths_and_diversity"):
                (
                    metrics,
                    paths,
                    diversity_evidence,
                ) = self._inner.query_contest_clock_critical_paths_and_diversity(
                    clock_name,
                    max_paths,
                )
            else:
                metrics, paths = self._inner.query_contest_clock_and_critical_paths(
                    clock_name,
                    max_paths,
                )
        except Exception as exc:
            self._timeline.event(
                "vivado.contest_clock_and_critical_paths",
                status="failed",
                duration_sec=time.perf_counter() - started,
                details={"clock_name": clock_name, "requested_path_count": max_paths},
                error=exc,
                traceback_text=traceback.format_exc(),
            )
            raise
        artifact = self._critical_paths_artifact(paths, diversity_evidence)
        self._timeline.event(
            "vivado.contest_clock_and_critical_paths",
            duration_sec=time.perf_counter() - started,
            details={
                "contest_clock": contest_to_dict(metrics),
                "requested_path_count": max_paths,
                "returned_path_count": len(paths),
                "critical_paths_artifact": str(artifact),
                "critical_path_diversity": evidence_to_dict(diversity_evidence),
                "critical_path_summary": [critical_path_summary(path) for path in paths[:5]],
            },
        )
        return metrics, paths

    def run_fast_gate(self):
        started = time.perf_counter()
        try:
            gate = self._inner.run_fast_gate()
        except Exception as exc:
            self._timeline.event(
                "vivado.fast_gate",
                status="failed",
                duration_sec=time.perf_counter() - started,
                error=exc,
                traceback_text=traceback.format_exc(),
            )
            raise
        self._timeline.event(
            "vivado.fast_gate",
            duration_sec=time.perf_counter() - started,
            details={"fast_gate": fast_gate_to_dict(gate)},
        )
        return gate

    def run_physopt_preset(
        self,
        *,
        preset_name: str,
        physopt_mode: str | None = None,
        path_group: str | None = None,
        timeout_sec: int,
    ) -> object:
        started = time.perf_counter()
        call = {
            "preset_name": preset_name,
            "physopt_mode": physopt_mode,
            "path_group": path_group,
            "timeout_sec": timeout_sec,
            "status": "started",
        }
        self.physopt_calls.append(call)
        self._timeline.event("recipe.execute.start", details={"recipe_family": "physopt", **call})
        try:
            result = self._inner.run_physopt_preset(
                preset_name=preset_name,
                physopt_mode=physopt_mode,
                path_group=path_group,
                timeout_sec=timeout_sec,
            )
        except Exception as exc:
            call["status"] = "failed"
            call["duration_sec"] = round(time.perf_counter() - started, 6)
            call["error_class"] = exc.__class__.__name__
            call["error"] = str(exc)
            self._timeline.event(
                "recipe.execute.end",
                status="failed",
                duration_sec=call["duration_sec"],
                details={
                    "recipe_family": "physopt",
                    **call,
                    "physopt_call_count": len(self.physopt_calls),
                },
                error=exc,
                traceback_text=traceback.format_exc(),
            )
            raise
        call["status"] = "succeeded"
        call["duration_sec"] = round(time.perf_counter() - started, 6)
        self._timeline.event(
            "recipe.execute.end",
            duration_sec=call["duration_sec"],
            details={
                "recipe_family": "physopt",
                **call,
                "physopt_call_count": len(self.physopt_calls),
            },
        )
        return result

    def run_route_repair(
        self,
        *,
        net_names,
        pin_names=(),
        repair_mode: str,
        timeout_sec: int,
    ) -> object:
        started = time.perf_counter()
        call = {
            "repair_mode": repair_mode,
            "net_names": list(net_names),
            "pin_names": list(pin_names),
            "timeout_sec": timeout_sec,
            "status": "started",
        }
        recipe_family = (
            "detour_move"
            if repair_mode == "targeted_nets_delay"
            else "selective_reroute"
        )
        self.route_repair_calls.append(call)
        self._timeline.event("recipe.execute.start", details={"recipe_family": recipe_family, **call})
        try:
            result = self._inner.run_route_repair(
                repair_mode=repair_mode,
                net_names=net_names,
                pin_names=pin_names,
                timeout_sec=timeout_sec,
            )
        except Exception as exc:
            preserved_path = self._failure_dcp_preserver.preserve_vivado_current(
                save_checkpoint=self._inner.save_checkpoint,
                source_hint=self._current_checkpoint_path,
                reason="vivado_route_repair_failed",
                details={
                    "repair_mode": repair_mode,
                    "net_names": list(net_names),
                    "pin_names": list(pin_names),
                },
            )
            if preserved_path is None and self._current_checkpoint_path is not None:
                preserved_path = self._failure_dcp_preserver.preserve_existing(
                    self._current_checkpoint_path,
                    reason="vivado_route_repair_failed_raw_candidate",
                    keep=True,
                    details={
                        "repair_mode": repair_mode,
                        "net_names": list(net_names),
                        "pin_names": list(pin_names),
                    },
                )
            call["status"] = "failed"
            call["duration_sec"] = round(time.perf_counter() - started, 6)
            call["error_class"] = exc.__class__.__name__
            call["error"] = str(exc)
            call["preserved_candidate_path"] = (
                None if preserved_path is None else str(preserved_path)
            )
            self._timeline.event(
                "recipe.execute.end",
                status="failed",
                duration_sec=call["duration_sec"],
                details={
                    "recipe_family": recipe_family,
                    **call,
                    "route_repair_call_count": len(self.route_repair_calls),
                },
                error=exc,
                traceback_text=traceback.format_exc(),
            )
            raise
        call["status"] = "succeeded"
        call["duration_sec"] = round(time.perf_counter() - started, 6)
        self._timeline.event(
            "recipe.execute.end",
            duration_sec=call["duration_sec"],
            details={
                "recipe_family": recipe_family,
                **call,
                "route_repair_call_count": len(self.route_repair_calls),
            },
        )
        return result

    def write_logical_edif(self, checkpoint_path: str | Path, edif_path: str | Path) -> object:
        started = time.perf_counter()
        checkpoint = Path(checkpoint_path).resolve()
        edif = Path(edif_path).resolve()
        try:
            result = self._inner.write_logical_edif(checkpoint, edif)
        except Exception as exc:
            self._timeline.event(
                "equivalence.logical_edif.path_export",
                status="failed",
                duration_sec=time.perf_counter() - started,
                details={"checkpoint_path": str(checkpoint), "edif_path": str(edif)},
                error=exc,
                traceback_text=traceback.format_exc(),
            )
            raise
        self.path_edif_exports.append({"checkpoint_path": str(checkpoint), "edif_path": str(edif)})
        self._timeline.event(
            "equivalence.logical_edif.path_export",
            duration_sec=time.perf_counter() - started,
            details={
                "checkpoint_path": str(checkpoint),
                "edif_path": str(edif),
                "path_edif_export_count": len(self.path_edif_exports),
            },
        )
        return result

    def write_logical_edif_current(self, edif_path: str | Path) -> object:
        started = time.perf_counter()
        edif = Path(edif_path).resolve()
        try:
            result = self._inner.write_logical_edif_current(edif)
        except Exception as exc:
            self._timeline.event(
                "equivalence.logical_edif.current_export",
                status="failed",
                duration_sec=time.perf_counter() - started,
                details={"edif_path": str(edif)},
                error=exc,
                traceback_text=traceback.format_exc(),
            )
            raise
        self.current_edif_exports.append(edif)
        self._timeline.event(
            "equivalence.logical_edif.current_export",
            duration_sec=time.perf_counter() - started,
            details={
                "edif_path": str(edif),
                "current_edif_export_count": len(self.current_edif_exports),
            },
        )
        return result

    def _critical_paths_artifact(self, paths: Iterable[Any], diversity_evidence: Any = None) -> Path:
        index = len([event for event in self._timeline.events if event["event_type"].startswith("vivado.critical")]) + 1
        artifact = self._timeline.timeline_json.parent / f"critical_paths_{index:04d}.json"
        write_json_atomic(
            artifact,
            {
                "critical_paths": [
                    path.to_dict() if hasattr(path, "to_dict") else path
                    for path in paths
                ],
                "critical_path_diversity": evidence_to_dict(diversity_evidence),
            },
        )
        return artifact


class CountingRwWorker:
    def __init__(
        self,
        inner: RwWorkerClient,
        timeline: TimelineLogger,
        failure_dcp_preserver: FailureDcpPreserver | None = None,
    ) -> None:
        self._inner = inner
        self._timeline = timeline
        self._failure_dcp_preserver = failure_dcp_preserver or FailureDcpPreserver(
            root=None,
            timeline=timeline,
        )
        self.reload_paths: list[Path] = []
        self.feature_requests: list[dict[str, Any]] = []
        self.selective_reroute_calls: list[dict[str, Any]] = []
        self.detour_move_plan_calls: list[dict[str, Any]] = []
        self.detour_move_apply_calls: list[dict[str, Any]] = []

    def __enter__(self):
        started = time.perf_counter()
        self._timeline.event(
            "tool.startup.start",
            details={
                "tool": "rapidwright",
                "java_executable": getattr(self._inner, "java_executable", None),
                "main_class": getattr(self._inner, "main_class", None),
            },
        )
        try:
            self._inner.__enter__()
        except Exception as exc:
            self._timeline.event(
                "tool.startup.end",
                status="failed",
                duration_sec=time.perf_counter() - started,
                details={"tool": "rapidwright"},
                error=exc,
                traceback_text=traceback.format_exc(),
            )
            raise
        self._timeline.event(
            "tool.startup.end",
            duration_sec=time.perf_counter() - started,
            details={"tool": "rapidwright"},
        )
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return self._inner.__exit__(exc_type, exc, tb)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    def reload_from(self, dcp_path: str | Path):
        path = Path(dcp_path).resolve()
        started = time.perf_counter()
        try:
            response = self._inner.reload_from(path)
        except Exception as exc:
            self._timeline.event(
                "rapidwright.reload_from",
                status="failed",
                duration_sec=time.perf_counter() - started,
                details={"path": str(path), "reload_count_before": len(self.reload_paths)},
                error=exc,
                traceback_text=traceback.format_exc(),
            )
            raise
        self.reload_paths.append(path)
        self._timeline.event(
            "rapidwright.reload_from",
            duration_sec=time.perf_counter() - started,
            details={
                "path": str(path),
                "reload_count": len(self.reload_paths),
                "response": response.result,
            },
        )
        return response

    def get_feature_snapshot(self, checkpoint, feature_extraction, contest_critical_paths):
        started = time.perf_counter()
        try:
            response = self._inner.get_feature_snapshot(
                checkpoint,
                feature_extraction,
                contest_critical_paths,
            )
        except Exception as exc:
            self._timeline.event(
                "baseline.rw.feature_snapshot",
                status="failed",
                duration_sec=time.perf_counter() - started,
                details={"checkpoint": checkpoint.to_dict() if hasattr(checkpoint, "to_dict") else checkpoint},
                error=exc,
                traceback_text=traceback.format_exc(),
            )
            raise
        feature_dict = dict(response.result)
        artifact = self._timeline.timeline_json.parent / (
            f"rw_feature_snapshot_{len(self.feature_requests) + 1:04d}.json"
        )
        write_json_atomic(artifact, feature_dict)
        request = {
            "checkpoint": checkpoint.to_dict() if hasattr(checkpoint, "to_dict") else checkpoint,
            "feature_artifact": str(artifact),
            "feature_summary": feature_summary(feature_dict),
            "critical_path_count": len(tuple(contest_critical_paths)),
        }
        self.feature_requests.append(request)
        self._timeline.event(
            "baseline.rw.feature_snapshot",
            duration_sec=time.perf_counter() - started,
            details=request,
        )
        return response

    def localize_and_unroute_selective_reroute(self, **kwargs):
        started = time.perf_counter()
        call = {
            "candidate_dcp_path": str(Path(kwargs["candidate_dcp_path"]).resolve()),
            "action_id": kwargs.get("action_id"),
            "damage_mode": kwargs.get("damage_mode"),
            "repair_mode": kwargs.get("repair_mode"),
            "branch_evidence_count": len(kwargs.get("branch_evidence") or ()),
            "status": "started",
        }
        self.selective_reroute_calls.append(call)
        self._timeline.event(
            "rapidwright.selective_reroute.start",
            details=call,
        )
        try:
            response = self._inner.localize_and_unroute_selective_reroute(**kwargs)
        except Exception as exc:
            preserved_path = self._failure_dcp_preserver.preserve_existing(
                call["candidate_dcp_path"],
                reason="rw_selective_reroute_exception",
                keep=True,
                details={"action_id": kwargs.get("action_id")},
            )
            call["status"] = "failed"
            call["duration_sec"] = round(time.perf_counter() - started, 6)
            call["error_class"] = exc.__class__.__name__
            call["error"] = str(exc)
            call["preserved_candidate_path"] = (
                None if preserved_path is None else str(preserved_path)
            )
            self._timeline.event(
                "rapidwright.selective_reroute.end",
                status="failed",
                duration_sec=call["duration_sec"],
                details={
                    **call,
                    "selective_reroute_call_count": len(self.selective_reroute_calls),
                },
                error=exc,
                traceback_text=traceback.format_exc(),
            )
            raise
        call["status"] = str(response.result.get("status", "unknown"))
        call["duration_sec"] = round(time.perf_counter() - started, 6)
        call["rejection_reason"] = response.result.get("rejection_reason")
        call["candidate_dcp_path"] = str(response.result.get("candidate_dcp_path") or call["candidate_dcp_path"])
        if response.result.get("status") != "ok":
            preserved_path = self._failure_dcp_preserver.preserve_existing(
                call["candidate_dcp_path"],
                reason="rw_selective_reroute_error",
                keep=True,
                details={"action_id": kwargs.get("action_id")},
            )
            call["preserved_candidate_path"] = (
                None if preserved_path is None else str(preserved_path)
            )
        self._timeline.event(
            "rapidwright.selective_reroute.end",
            duration_sec=call["duration_sec"],
            details={
                **call,
                "selective_reroute_call_count": len(self.selective_reroute_calls),
                "result": response.result,
            },
        )
        return response

    def detour_move_plan(self, **kwargs):
        started = time.perf_counter()
        action_params = dict(kwargs.get("action_params") or {})
        call = {
            "action_id": kwargs.get("action_id"),
            "source_checkpoint_identity": kwargs.get("source_checkpoint_identity"),
            "critical_path_count": len(tuple(kwargs.get("contest_critical_paths") or ())),
            "suppressed_scope_digests": list(
                kwargs.get("suppressed_scope_digests") or ()
            ),
            "feature_summary": feature_summary(dict(kwargs.get("feature_snapshot") or {})),
            "action_params": action_params,
            "status": "started",
        }
        self.detour_move_plan_calls.append(call)
        self._timeline.event("rapidwright.detour_move.plan.start", details=call)
        try:
            response = self._inner.detour_move_plan(**kwargs)
        except Exception as exc:
            call["status"] = "failed"
            call["duration_sec"] = round(time.perf_counter() - started, 6)
            call["error_class"] = exc.__class__.__name__
            call["error"] = str(exc)
            self._timeline.event(
                "rapidwright.detour_move.plan.end",
                status="failed",
                duration_sec=call["duration_sec"],
                details={
                    **call,
                    "detour_move_plan_call_count": len(self.detour_move_plan_calls),
                },
                error=exc,
                traceback_text=traceback.format_exc(),
            )
            raise
        result = dict(response.result)
        plan = result.get("movement_plan")
        planner_contract = (
            result.get("planner_contract")
            if isinstance(result.get("planner_contract"), dict)
            else {}
        )
        plan_or_contract = plan if isinstance(plan, dict) else planner_contract
        call.update(detour_plan_summary(plan_or_contract))
        call["status"] = str(result.get("status", "unknown"))
        call["duration_sec"] = round(time.perf_counter() - started, 6)
        call["rejection_reason"] = result.get("rejection_reason")
        call["failure_reason_code"] = result.get("failure_reason_code")
        call["candidate_object_pool_count"] = result.get(
            "candidate_object_pool_count",
            planner_contract.get("candidate_object_pool_count"),
        )
        call["rejected_counts_by_reason"] = result.get(
            "rejected_counts_by_reason",
            planner_contract.get("rejected_counts_by_reason"),
        )
        call["candidate_summaries"] = result.get(
            "candidate_summaries",
            planner_contract.get("candidate_summaries"),
        )
        call["rejected_candidate_summaries"] = result.get(
            "rejected_candidate_summaries",
            planner_contract.get("rejected_candidate_summaries"),
        )
        call["placement_bucket_summary"] = (
            plan.get("placement_bucket_summary")
            if isinstance(plan, dict)
            else planner_contract.get("placement_bucket_summary")
            or result.get("placement_bucket_summary")
        )
        artifact = self._detour_move_artifact(
            "plan",
            len(self.detour_move_plan_calls),
            result,
        )
        call["result_artifact"] = str(artifact)
        self._timeline.event(
            "rapidwright.detour_move.plan.end",
            duration_sec=call["duration_sec"],
            details={
                **call,
                "detour_move_plan_call_count": len(self.detour_move_plan_calls),
                "result": result,
            },
        )
        return response

    def detour_move_apply(self, **kwargs):
        started = time.perf_counter()
        plan = dict(kwargs.get("movement_plan") or {})
        call = {
            "candidate_dcp_path": str(Path(kwargs["candidate_dcp_path"]).resolve()),
            "action_id": kwargs.get("action_id"),
            "plan_digest": kwargs.get("plan_digest"),
            "scope_digest": plan.get("scope_digest"),
            "candidate_id": kwargs.get("candidate_id"),
            "iteration": kwargs.get("iteration"),
            "status": "started",
            **detour_plan_summary(plan),
        }
        self.detour_move_apply_calls.append(call)
        self._timeline.event("rapidwright.detour_move.apply.start", details=call)
        try:
            response = self._inner.detour_move_apply(**kwargs)
        except Exception as exc:
            preserved_path = self._failure_dcp_preserver.preserve_existing(
                call["candidate_dcp_path"],
                reason="rw_detour_move_apply_exception",
                keep=True,
                details={
                    "action_id": kwargs.get("action_id"),
                    "plan_digest": kwargs.get("plan_digest"),
                    "scope_digest": plan.get("scope_digest"),
                },
            )
            call["status"] = "failed"
            call["duration_sec"] = round(time.perf_counter() - started, 6)
            call["error_class"] = exc.__class__.__name__
            call["error"] = str(exc)
            call["preserved_candidate_path"] = (
                None if preserved_path is None else str(preserved_path)
            )
            self._timeline.event(
                "rapidwright.detour_move.apply.end",
                status="failed",
                duration_sec=call["duration_sec"],
                details={
                    **call,
                    "detour_move_apply_call_count": len(self.detour_move_apply_calls),
                },
                error=exc,
                traceback_text=traceback.format_exc(),
            )
            raise
        result = dict(response.result)
        call["status"] = str(result.get("status", "unknown"))
        call["duration_sec"] = round(time.perf_counter() - started, 6)
        call["rejection_reason"] = result.get("rejection_reason")
        call["failure_reason_code"] = result.get("failure_reason_code")
        call["candidate_dcp_path"] = str(
            result.get("candidate_dcp_path") or call["candidate_dcp_path"]
        )
        if result.get("status") != "ok":
            preserved_path = self._failure_dcp_preserver.preserve_existing(
                call["candidate_dcp_path"],
                reason="rw_detour_move_apply_error",
                keep=True,
                details={
                    "action_id": kwargs.get("action_id"),
                    "rejection_reason": result.get("rejection_reason"),
                    "failure_reason_code": result.get("failure_reason_code"),
                    "plan_digest": kwargs.get("plan_digest"),
                    "scope_digest": plan.get("scope_digest"),
                },
            )
            call["preserved_candidate_path"] = (
                None if preserved_path is None else str(preserved_path)
            )
        movement_proof = result.get("movement_proof")
        if isinstance(movement_proof, dict):
            call["proof_digest"] = movement_proof.get("proof_digest")
            call["movement_type"] = movement_proof.get("movement_type")
        changed_objects = result.get("changed_objects")
        if isinstance(changed_objects, dict):
            call["changed_objects"] = changed_objects
        repair_scope = result.get("repair_scope")
        if isinstance(repair_scope, dict):
            call["repair_scope"] = repair_scope
        artifact = self._detour_move_artifact(
            "apply",
            len(self.detour_move_apply_calls),
            result,
        )
        call["result_artifact"] = str(artifact)
        self._timeline.event(
            "rapidwright.detour_move.apply.end",
            duration_sec=call["duration_sec"],
            details={
                **call,
                "detour_move_apply_call_count": len(self.detour_move_apply_calls),
                "result": result,
            },
        )
        return response

    def _detour_move_artifact(
        self,
        kind: str,
        index: int,
        result: dict[str, Any],
    ) -> Path:
        artifact = self._timeline.timeline_json.parent / (
            f"rw_detour_move_{kind}_{index:04d}.json"
        )
        write_json_atomic(artifact, result)
        return artifact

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


def main() -> int:
    args = parse_args()
    manifest = load_manifest(args.manifest) if args.manifest else {}
    run_options = manifest_run_options(manifest)
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output_dir = manifest_path(run_options.get("output_dir"), default=args.output_dir).resolve()
    work_dir = manifest_path(run_options.get("work_dir"), default=args.work_dir).resolve()
    compile_worker_mode = str(run_options.get("compile_worker") or args.compile_worker)
    dcp_retention = DcpRetentionOptions(
        save_output_dcp=manifest_bool(
            run_options.get("save_output_dcp"),
            default=args.save_output_dcp,
        ),
        save_scratch_dcps=manifest_bool(
            run_options.get("save_scratch_dcps"),
            default=args.save_scratch_dcps,
        ),
    )
    if compile_worker_mode not in {"auto", "always", "never"}:
        raise ValueError("compile_worker must be one of: auto, always, never")
    output_dir.mkdir(parents=True, exist_ok=True)
    run_output_dir = output_dir / run_id
    run_output_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)
    records_json = args.records.resolve() if args.records else run_output_dir / "control_loop_benchmark.json"
    summary_path = args.summary.resolve() if args.summary else run_output_dir / "control_loop_benchmark.md"
    benchmark_specs = benchmark_specs_from_inputs(args, manifest)
    scenario_specs = scenario_specs_from_inputs(args, manifest)
    action_registry = build_default_action_registry()
    default_max_iterations = manifest_int(run_options.get("max_iterations"), default=args.max_iterations)

    dcp_cases, skipped_dcp_paths = discover_benchmark_cases(
        benchmark_specs,
        benchmarks_root=args.benchmarks_root.resolve(),
        max_dcps=args.max_dcps,
        include_output_dcps=args.include_output_dcps,
        dry_run=args.dry_run,
    )
    print(f"Repo root: {REPO_ROOT}")
    print(f"Benchmark root: {args.benchmarks_root.resolve()}")
    print(f"DCP count: {len(dcp_cases)}")
    print(f"Scenarios: {', '.join(spec.id for spec in scenario_specs)}")
    print(f"Mode: {'dry-run' if args.dry_run else 'real tools'}")
    print(
        "DCP retention: "
        f"output={'keep' if dcp_retention.save_output_dcp else 'delete'}, "
        f"scratch={'keep' if dcp_retention.save_scratch_dcps else 'delete'}"
    )
    if skipped_dcp_paths:
        print(
            "Skipped generated Output/Scratch DCPs: "
            f"{len(skipped_dcp_paths)} (use --include-output-dcps to include them)"
        )
    print(f"Records output: {records_json}")
    print(f"Summary output: {summary_path}")
    if not dcp_cases:
        print("No DCP files found.")
        return 1

    worker_classpath = None if args.dry_run else prepare_worker_classpath(args, work_dir, compile_worker_mode)
    records: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []
    exit_code = 0
    for dcp_index, (benchmark_spec, dcp_path) in enumerate(dcp_cases, start=1):
        for scenario_index, scenario_spec in enumerate(scenario_specs, start=1):
            record = run_one_scenario(
                dcp_path=dcp_path,
                dcp_index=dcp_index,
                dcp_total=len(dcp_cases),
                scenario_spec=scenario_spec,
                scenario_index=scenario_index,
                scenario_total=len(scenario_specs),
                config_path=args.config,
                run_id=run_id,
                output_dir=output_dir,
                work_dir=work_dir,
                max_iterations=scenario_iterations(default_max_iterations, scenario_spec),
                worker_classpath=worker_classpath,
                strict_policy=args.strict_policy,
                command_timeout_sec=args.vivado_command_timeout_sec,
                benchmark_spec=benchmark_spec,
                dry_run=args.dry_run,
                action_registry=action_registry,
                dcp_retention=dcp_retention,
            )
            records.append(record)
            rows.append(summary_row(record))
            write_json_atomic(records_json, records)
            print_scenario_record(record)
            if record["status"] == "failed":
                exit_code = 2

    write_summary(summary_path, records, rows, skipped_dcp_paths=skipped_dcp_paths)
    print("\nSummary")
    print_summary_table(rows)
    print(f"\nWrote records: {records_json}")
    print(f"Wrote summary: {summary_path}")
    return exit_code


def parse_args() -> argparse.Namespace:
    return build_arg_parser().parse_args()


def parse_args_for_test(argv: list[str]) -> argparse.Namespace:
    return build_arg_parser().parse_args(argv)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Run the control-loop recipe portfolio benchmark over DCPs. "
            "This general harness records phase-free scenario artifacts while "
            "delegating the current optimizer behavior to the existing controller."
        )
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=None,
        help="Optional benchmark manifest YAML. CLI flags remain available for ad hoc runs.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate manifest/scenario expansion and write benchmark artifacts without launching Vivado or RapidWright.",
    )
    parser.add_argument(
        "--benchmarks-root",
        type=Path,
        default=REPO_ROOT.parent / "fpl26-benchmarks",
        help="Root to search recursively for .dcp files.",
    )
    parser.add_argument("--config", type=Path, default=None, help="Optional config YAML path.")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--work-dir", type=Path, default=DEFAULT_WORK_DIR)
    parser.add_argument("--records", type=Path, default=None, help="Optional pretty JSON records output path.")
    parser.add_argument("--summary", type=Path, default=None, help="Optional markdown summary path.")
    parser.add_argument("--filter", default=None, help="Substring filter applied to absolute DCP paths.")
    parser.add_argument("--max-dcps", type=int, default=None, help="Bounded smoke mode: process at most N DCPs.")
    parser.add_argument(
        "--scenarios",
        default=",".join(DEFAULT_SCENARIOS),
        help=(
            "Comma-separated scenario list. Valid values: "
            "physopt.runtime, physopt.explore, move.detour_guided, "
            "move.detour_guided_fence_aware, policy."
        ),
    )
    parser.add_argument(
        "--runtime",
        choices=("compat", "loop"),
        default="compat",
        help="Runtime engine for CLI scenarios: compat uses the old controller adapter; loop uses runtime.loop.",
    )
    parser.add_argument(
        "--planner",
        choices=("current-policy", "scripted", "null"),
        default="current-policy",
        help="Planner mode for CLI scenarios when no manifest scenarios are supplied.",
    )
    parser.add_argument(
        "--max-iterations",
        type=int,
        default=None,
        help="Override iterations for every scenario. Default: policy=4, forced recipe scenarios=1.",
    )
    parser.add_argument(
        "--strict-policy",
        action="store_true",
        help=(
            "Do not relax policy thresholds for forced one-recipe scenarios. "
            "Without this flag, forced scenarios lower feature gates so the selected recipe is attempted when tool evidence allows it."
        ),
    )
    parser.add_argument(
        "--include-output-dcps",
        action="store_true",
        help=(
            "Include DCPs under benchmark Output/Scratch directories. By default, "
            "generated optimizer outputs are skipped so public inputs are not double counted."
        ),
    )
    parser.add_argument(
        "--vivado-command-timeout-sec",
        type=int,
        default=None,
        help="Optional override for Vivado command timeout in the benchmark config.",
    )
    parser.add_argument(
        "--compile-worker",
        choices=("auto", "always", "never"),
        default="auto",
        help=(
            "Compile Java worker classes into tools/benchmark/_work before starting RW. "
            "'auto' compiles when javac is available; 'never' uses config classpath."
        ),
    )
    parser.add_argument(
        "--save-output-dcp",
        action="store_true",
        help=(
            "Keep each scenario's final official_output.dcp. By default the benchmark "
            "records the final checkpoint identity and deletes the DCP bundle to save disk."
        ),
    )
    parser.add_argument(
        "--save-scratch-dcps",
        action="store_true",
        help=(
            "Keep scratch, lifecycle working-best, and preserved forensic candidate DCPs. "
            "By default the benchmark deletes these DCP bundles after recording JSON/MD evidence."
        ),
    )
    return parser


def load_manifest(path: Path | None) -> dict[str, Any]:
    if path is None:
        return {}
    with path.open("r", encoding="utf-8") as handle:
        loaded = yaml.safe_load(handle)
    if loaded is None:
        return {}
    if not isinstance(loaded, Mapping):
        raise ValueError(f"Benchmark manifest must be a mapping: {path}")
    return dict(loaded)


def manifest_run_options(manifest: Mapping[str, Any]) -> Mapping[str, Any]:
    run = manifest.get("run", {})
    if run is None:
        return {}
    if not isinstance(run, Mapping):
        raise ValueError("Manifest 'run' must be a mapping")
    return run


def manifest_path(value: object, *, default: Path) -> Path:
    if value is None:
        return default
    return Path(str(value))


def manifest_int(value: object, *, default: int | None) -> int | None:
    if value is None:
        return default
    if not isinstance(value, int):
        raise ValueError(f"Expected integer manifest value, got {value!r}")
    return value


def manifest_bool(value: object, *, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    raise ValueError(f"Expected boolean manifest value, got {value!r}")


def benchmark_specs_from_inputs(
    args: argparse.Namespace,
    manifest: Mapping[str, Any],
) -> tuple[BenchmarkSpec, ...]:
    raw_benchmarks = manifest.get("benchmarks")
    if raw_benchmarks is None:
        return (BenchmarkSpec(id=args.filter or "cli", path_filter=args.filter),)
    if not isinstance(raw_benchmarks, list) or not raw_benchmarks:
        raise ValueError("Manifest 'benchmarks' must be a non-empty list")
    specs: list[BenchmarkSpec] = []
    for item in raw_benchmarks:
        if not isinstance(item, Mapping):
            raise ValueError("Each manifest benchmark must be a mapping")
        benchmark_id = item.get("id")
        if not isinstance(benchmark_id, str) or not benchmark_id:
            raise ValueError("Each manifest benchmark requires a non-empty string 'id'")
        path_filter = item.get("filter", benchmark_id)
        if path_filter is not None and not isinstance(path_filter, str):
            raise ValueError(f"Benchmark {benchmark_id!r} filter must be a string")
        specs.append(BenchmarkSpec(id=benchmark_id, path_filter=path_filter))
    return tuple(specs)


def scenario_specs_from_inputs(
    args: argparse.Namespace,
    manifest: Mapping[str, Any],
) -> tuple[ScenarioSpec, ...]:
    raw_scenarios = manifest.get("scenarios")
    if raw_scenarios is None:
        return tuple(
            ScenarioSpec(
                id=scenario,
                planner=args.planner,
                runtime=args.runtime,
                action_id=None if scenario == POLICY_SCENARIO else scenario,
            )
            for scenario in parse_scenarios(args.scenarios)
        )
    if not isinstance(raw_scenarios, list) or not raw_scenarios:
        raise ValueError("Manifest 'scenarios' must be a non-empty list")
    specs: list[ScenarioSpec] = []
    for item in raw_scenarios:
        if not isinstance(item, Mapping):
            raise ValueError("Each manifest scenario must be a mapping")
        scenario_id = item.get("id")
        if not isinstance(scenario_id, str) or not scenario_id:
            raise ValueError("Each manifest scenario requires a non-empty string 'id'")
        planner = item.get("planner", "current-policy")
        if planner is None:
            planner = "null"
        if not isinstance(planner, str) or not planner:
            raise ValueError(f"Scenario {scenario_id!r} planner must be a string")
        runtime = item.get("runtime", "compat")
        if runtime not in {"compat", "loop"}:
            raise ValueError(
                f"Scenario {scenario_id!r} runtime must be one of: compat, loop"
            )
        action_id = item.get("action_id")
        if action_id is not None and not isinstance(action_id, str):
            raise ValueError(f"Scenario {scenario_id!r} action_id must be a string")
        actions = item.get("actions", ())
        action_records = normalize_manifest_actions(actions, scenario_id=scenario_id)
        max_iterations = item.get("max_iterations")
        if max_iterations is not None and (
            not isinstance(max_iterations, int) or max_iterations <= 0
        ):
            raise ValueError(
                f"Scenario {scenario_id!r} max_iterations must be a positive integer"
            )
        specs.append(
            ScenarioSpec(
                id=scenario_id,
                planner=planner,
                runtime=str(runtime),
                action_id=action_id,
                max_iterations=max_iterations,
                actions=action_records,
            )
        )
    return tuple(specs)


def normalize_manifest_actions(
    actions: object,
    *,
    scenario_id: str,
) -> tuple[Mapping[str, Any], ...]:
    if actions in (None, ()):
        return ()
    if not isinstance(actions, list):
        raise ValueError(f"Scenario {scenario_id!r} actions must be a list")
    normalized: list[Mapping[str, Any]] = []
    for index, action in enumerate(actions):
        if not isinstance(action, Mapping):
            raise ValueError(f"Scenario {scenario_id!r} action {index} must be a mapping")
        action_id = action.get("action_id")
        if not isinstance(action_id, str) or not action_id:
            raise ValueError(f"Scenario {scenario_id!r} action {index} requires action_id")
        params = action.get("params", {})
        if not isinstance(params, Mapping):
            raise ValueError(f"Scenario {scenario_id!r} action {index} params must be a mapping")
        rationale = action.get("rationale", "")
        if not isinstance(rationale, str):
            raise ValueError(f"Scenario {scenario_id!r} action {index} rationale must be a string")
        source = action.get("source", "scripted")
        if not isinstance(source, str) or not source:
            raise ValueError(f"Scenario {scenario_id!r} action {index} source must be a non-empty string")
        normalized.append(
            {
                "action_id": action_id,
                "params": dict(params),
                "rationale": rationale,
                "source": source,
            }
        )
    return tuple(normalized)


def validate_scenario_actions(
    scenario_spec: ScenarioSpec,
    action_registry: ActionRegistry,
) -> None:
    if scenario_spec.action_id is not None:
        action_registry.validate_action_id(scenario_spec.action_id)
        action_registry.validate_params(scenario_spec.action_id, {})
    for index, action in enumerate(scenario_spec.actions):
        action_id = str(action["action_id"])
        try:
            action_registry.validate_action_id(action_id)
            action_registry.validate_params(action_id, action.get("params", {}))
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
    timeline = TimelineLogger(
        run_id=run_id,
        benchmark_id=benchmark_id,
        scenario=scenario,
        input_dcp=dcp_path.resolve(),
        timeline_json=paths.timeline_json,
        timeline_md=paths.timeline_md,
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
    compatibility_action_id = scenario_spec.action_id
    planner_decision: PlannerDecision | None = None
    planner_traces: tuple[dict[str, Any], ...] = ()
    dcp_cleanup = DcpCleanupResult()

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
        planner_decision, compatibility_action_id, planner_traces = choose_compatibility_planner_decision(
            scenario_spec,
            benchmark_id=benchmark_id,
            action_registry=action_registry,
        )
        if planner_decision is not None and planner_decision.action is not None:
            action_registry.validate_params(
                planner_decision.action.action_id,
                planner_decision.action.params,
            )
        timeline.event(
            "planner.decision",
            details={
                "planner": scenario_spec.planner,
                "decision": None if planner_decision is None else planner_decision.to_json_dict(),
                "runtime": scenario_spec.runtime,
                "compatibility_action_filter": compatibility_action_id,
                "selected_action_spec": selected_action_spec_summary(
                    action_registry,
                    compatibility_action_id,
                ),
                "available_action_count": len(action_registry.all_specs()),
                "planner_trace": list(planner_traces),
            },
        )
        if planner_decision is not None and planner_decision.kind == "invalid":
            raise ValueError(f"Planner returned invalid decision: {planner_decision.reason}")
        if (
            planner_decision is not None
            and planner_decision.kind == "stop"
            and scenario_spec.runtime == "compat"
        ):
            return run_dry_scenario(
                dcp_path=dcp_path,
                benchmark_id=benchmark_id,
                scenario_spec=scenario_spec,
                started=started,
                run_id=run_id,
                paths=paths,
                timeline=timeline,
                dry_run=dry_run,
                planner_traces=planner_traces,
                selected_action_spec=selected_action_spec_summary(
                    action_registry,
                    compatibility_action_id,
                ),
                dcp_retention=dcp_retention,
                stop_reason=planner_decision.reason,
                warnings=("planner_stopped_before_tool_execution",),
                event_type="planner.stop",
            )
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
                    compatibility_action_id,
                ),
                dcp_retention=dcp_retention,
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
        if command_timeout_sec is not None:
            active_config = replace(
                active_config,
                vivado=replace(active_config.vivado, command_timeout_sec=command_timeout_sec),
            )
        if compatibility_action_id is not None and not strict_policy:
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
                "policy_relaxed_for_forced_scenario": compatibility_action_id is not None and not strict_policy,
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
        failure_stage = "prepare_compatible_request"
        timeline.event(
            "scenario.catalog",
            details={
                "scenario": scenario,
                "controller_scenario": compatibility_action_id or POLICY_SCENARIO,
                "planner": scenario_spec.planner,
                "action_id": compatibility_action_id,
                "runtime": scenario_spec.runtime,
                "catalog_mode": catalog_mode_for_action(compatibility_action_id),
                "action_catalog": (
                    "resolved_by_runtime_loop"
                    if scenario_spec.runtime == "loop"
                    else "resolved_by_runtime_compat"
                ),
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
            )
            return rw_counter

        def store_factory(*args, **kwargs):
            return TracedCandidateStore(
                *args,
                timeline=timeline,
                failure_dcp_preserver=failure_dcp_preserver,
                **kwargs,
            )

        loop_started = time.perf_counter()
        if scenario_spec.runtime == "loop":
            timeline.event("runtime.loop.start")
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
                planner=runtime_planner_for_scenario(scenario_spec),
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
            runtime_end_event = "runtime.loop.end"
        else:
            timeline.event("controller.run.start")
            request = BenchmarkRunRequest(
                input_dcp=dcp_path,
                output_dcp=paths.official_output,
                config=active_config,
                run_id=f"{run_id}_{safe_scenario}",
                benchmark_id=benchmark_id,
                scenario_id=scenario,
                action_id=compatibility_action_id,
                max_iterations=max_iterations,
                vivado_session_factory=vivado_factory,
                rw_worker_factory=rw_factory,
                candidate_store_factory=store_factory,
            )
            result = run_compatible_control_loop(request)
            runtime_end_event = "controller.run.end"
        timeline.event(
            runtime_end_event,
            duration_sec=time.perf_counter() - loop_started,
            details={
                "runtime": scenario_spec.runtime,
                "stop_reason": result.stop_reason,
                "candidate_count": result.candidate_count,
                "promoted_count": result.promoted_count,
                "recipe_provenance_count": len(result.artifacts["recipe_provenance_artifact_paths"]),
                "movement_proof_count": len(result.artifacts["movement_proof_artifact_paths"]),
                "catalog_mode": result.catalog_mode,
            },
        )
        failure_stage = "collect_post_loop_artifacts"
        final_identity = timeline.timed("official.final_identity", lambda: fingerprint_checkpoint(paths.official_output))
        input_after = timeline.timed("input.identity.after", lambda: fingerprint_checkpoint(dcp_path))
        artifacts = collect_artifacts(result, paths)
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
            details={"feature_snapshot": result.feature_snapshot},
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
        )
        tool_state = tool_state_evidence(event_counts, result=result)
        classification = classify_control_loop_safety(
            scenario=scenario,
            action_id=compatibility_action_id,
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
    record = {
        "record_type": "dcp_scenario",
        "run_id": run_id,
        "benchmark_id": benchmark_id,
        "scenario": scenario,
        "planner": scenario_spec.planner,
        "runtime": scenario_spec.runtime,
        "action_id": compatibility_action_id,
        "requested_action_id": scenario_spec.action_id,
        "selected_action_spec": selected_action_spec_summary(
            action_registry,
            compatibility_action_id,
        ),
        "planner_decisions": list(planner_traces),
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
        "metrics_before_json": str(paths.metrics_before_json),
        "metrics_after_json": str(paths.metrics_after_json),
        "planner_trace_jsonl": str(paths.planner_trace_jsonl),
        "tool_calls_json": str(paths.tool_calls_json),
        "scenario_summary_json": str(paths.scenario_summary_json),
        "scenario_summary_md": str(paths.scenario_summary_md),
        "input_before": None if input_before is None else input_before.to_dict(),
        "input_after": None if input_after is None else input_after.to_dict(),
        "final_official": None if final_identity is None else final_identity.to_dict(),
        "candidate_count": 0 if result is None else result.candidate_count,
        "promoted_count": None if result is None else result.promoted_count,
        "stop_reason": None if result is None else result.stop_reason,
        "event_counts": event_count_summary(
            vivado_counter,
            rw_counter,
            failure_dcp_preserver=failure_dcp_preserver,
        ),
        "tool_state_evidence": tool_state_evidence(
            event_count_summary(
                vivado_counter,
                rw_counter,
                failure_dcp_preserver=failure_dcp_preserver,
            ),
            result=result,
        ),
        "resources": resource_plan_record(resource_plan, vivado_counter),
        "surviving_scratch_paths": [str(path) for path in surviving_scratch_dcps(paths.scratch_root)],
        "preserved_candidate_paths": [
            str(path) for path in failure_dcp_preserver.preserved_paths
        ],
        "lifecycle_working_best_paths": [
            str(path) for path in lifecycle_working_best_dcps(paths.scratch_root)
        ],
        "candidate_results": [] if result is None else list(result.candidate_records),
        "recipe_provenance_artifact_paths": (
            [] if result is None else [str(path) for path in result.artifacts["recipe_provenance_artifact_paths"]]
        ),
        "movement_proof_artifact_paths": (
            []
            if result is None
            else [str(path) for path in result.artifacts["movement_proof_artifact_paths"]]
        ),
        "timestamp_utc": now_utc(),
    }
    write_scenario_contract_files(paths, timeline.events, record, result=result)
    write_scenario_summary(paths.scenario_summary_md, timeline.events, record)
    return record


def apply_dcp_retention(
    paths: ScenarioRunPaths,
    retention: DcpRetentionOptions,
    timeline: TimelineLogger | None = None,
) -> DcpCleanupResult:
    removed: list[Path] = []
    retained: list[Path] = []
    errors: list[dict[str, str]] = []

    if retention.save_output_dcp:
        retained.extend(existing_checkpoint_bundle_paths(paths.official_output))
    else:
        removed.extend(
            discard_checkpoint_bundle_safely(
                paths.official_output,
                label="official_output",
                errors=errors,
            )
        )

    if retention.save_scratch_dcps:
        retained.extend(existing_dcp_bundle_paths(paths.scratch_root))
        retained.extend(existing_dcp_bundle_paths(paths.preserved_candidate_root))
    else:
        removed.extend(
            discard_directory_safely(
                paths.scratch_root,
                label="scratch_root",
                errors=errors,
            )
        )
        removed.extend(
            discard_directory_safely(
                paths.preserved_candidate_root,
                label="preserved_candidate_root",
                errors=errors,
            )
        )

    result = DcpCleanupResult(
        removed_paths=tuple(sorted(set(removed))),
        retained_paths=tuple(sorted(set(retained))),
        errors=tuple(errors),
    )
    if timeline is not None:
        timeline.event(
            "dcp.retention",
            status="failed" if errors else "succeeded",
            details={
                "retention": retention.to_json_dict(),
                "cleanup": result.to_json_dict(),
            },
        )
    return result


def existing_checkpoint_bundle_paths(checkpoint: Path) -> list[Path]:
    paths: list[Path] = []
    for path in (checkpoint, checkpoint.with_suffix(".edf")):
        if path.exists():
            paths.append(path.resolve())
    return paths


def existing_dcp_bundle_paths(root: Path | None) -> list[Path]:
    if root is None or not root.exists():
        return []
    paths: list[Path] = []
    for dcp in root.rglob("*.dcp"):
        if dcp.is_file():
            paths.extend(existing_checkpoint_bundle_paths(dcp.resolve()))
    return paths


def discard_checkpoint_bundle_safely(
    checkpoint: Path,
    *,
    label: str,
    errors: list[dict[str, str]],
) -> list[Path]:
    existing = existing_checkpoint_bundle_paths(checkpoint)
    if not existing:
        return []
    try:
        discard_checkpoint_bundle(checkpoint)
        return existing
    except Exception as exc:
        errors.append(
            {
                "label": label,
                "path": str(checkpoint),
                "error": exception_summary(exc),
            }
        )
        return []


def discard_directory_safely(
    root: Path | None,
    *,
    label: str,
    errors: list[dict[str, str]],
) -> list[Path]:
    if root is None or not root.exists():
        return []
    existing = existing_dcp_bundle_paths(root)
    try:
        shutil.rmtree(root)
        return existing
    except Exception as exc:
        errors.append(
            {
                "label": label,
                "path": str(root),
                "error": exception_summary(exc),
            }
        )
        return []


def run_dry_scenario(
    *,
    dcp_path: Path,
    benchmark_id: str,
    scenario_spec: ScenarioSpec,
    started: float,
    run_id: str,
    paths: ScenarioRunPaths,
    timeline: TimelineLogger,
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
    tool_state = tool_state_evidence(event_counts, result=None)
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
        "timestamp_utc": now_utc(),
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
        details={"total_elapsed_sec": elapsed, "conclusion": conclusion_for(classification)},
    )
    write_scenario_contract_files(paths, timeline.events, record, result=None)
    write_scenario_summary(paths.scenario_summary_md, timeline.events, record)
    return record


def scenario_paths(
    output_dir: Path,
    work_dir: Path,
    *,
    run_id: str,
    benchmark_id: str,
    scenario: str,
) -> ScenarioRunPaths:
    output_root = output_dir / run_id / benchmark_id / scenario
    scratch_root = work_dir / run_id / benchmark_id / scenario / "scratch"
    artifact_root = output_root / "artifacts"
    log_root = output_root / "logs"
    return ScenarioRunPaths(
        output_root=output_root.resolve(),
        scratch_root=scratch_root.resolve(),
        artifact_root=artifact_root.resolve(),
        log_root=log_root.resolve(),
        preserved_candidate_root=(output_root / "preserved_candidates").resolve(),
        official_output=(output_root / "official_output.dcp").resolve(),
        worker_home=(work_dir / run_id / benchmark_id / scenario / "rw_worker_home").resolve(),
        timeline_json=(log_root / "timeline.json").resolve(),
        timeline_md=(log_root / "timeline.md").resolve(),
        timeline_jsonl=(output_root / "timeline.jsonl").resolve(),
        candidates_jsonl=(output_root / "candidates.jsonl").resolve(),
        metrics_before_json=(output_root / "metrics_before.json").resolve(),
        metrics_after_json=(output_root / "metrics_after.json").resolve(),
        planner_trace_jsonl=(output_root / "planner_trace.jsonl").resolve(),
        tool_calls_json=(output_root / "tool_calls.json").resolve(),
        scenario_summary_json=(output_root / "summary.json").resolve(),
        scenario_summary_md=(output_root / "summary.md").resolve(),
    )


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


def relax_policy_for_forced_scenario(config: AgentConfig) -> AgentConfig:
    policy = config.policy
    relaxed = PolicyThresholds(
        shared_net_count_top20_min=0,
        fanout_cluster_score_min=0.0,
        routing_dominated_net_delay_fraction_min=0.0,
        detour_ratio_min=0.0,
        moderate_spread_tiles_mean_max=policy.moderate_spread_tiles_mean_max,
        near_zero_wns_abs_ns_max=policy.near_zero_wns_abs_ns_max,
        strong_hold_margin_ns_min=-999.0,
        weak_pathology_confidence_max=policy.weak_pathology_confidence_max,
        llm_action_score_margin_max=policy.llm_action_score_margin_max,
        llm_disable_time_remaining_sec=policy.llm_disable_time_remaining_sec,
    )
    return replace(config, policy=relaxed)


def collect_artifacts(result: RunSummary, paths: ScenarioRunPaths) -> dict[str, Any]:
    artifacts = dict(result.artifacts)
    scratch_paths = surviving_scratch_dcps(paths.scratch_root)
    lifecycle_paths = lifecycle_working_best_dcps(paths.scratch_root)
    preserved_candidate_paths = sorted(paths.preserved_candidate_root.rglob("*.dcp"))
    artifacts["surviving_scratch_paths"] = scratch_paths
    artifacts["lifecycle_working_best_paths"] = lifecycle_paths
    artifacts["preserved_candidate_paths"] = preserved_candidate_paths
    return artifacts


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
            if candidate.get("equivalence_ok") is not True:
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
    if result.promoted_count == 0:
        if input_before_sha256 != final_official_sha256:
            failures.append("official_hash_changed_without_promotion")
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
            if candidate.get("outcome") != CandidateOutcome.PROMOTED.value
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
    expected_max_vivado_opens = 1 + rejected_count + failed_recipe_count + route_repair_count
    if event_counts.get("vivado_open_checkpoint_count", 0) > expected_max_vivado_opens:
        failures.append(
            "unexpected_vivado_open_count:"
            f"{event_counts.get('vivado_open_checkpoint_count')} > {expected_max_vivado_opens}"
        )
    expected_max_rw_reloads = (
        1
        + int(result.promoted_count)
        + rejected_count
        + len(failed_movement_mutations)
        + promotion_failed_vivado_only_count
    )
    if event_counts.get("rw_reload_count", 0) > expected_max_rw_reloads:
        failures.append(
            f"unexpected_rw_reload_count:{event_counts.get('rw_reload_count')} > {expected_max_rw_reloads}"
        )
    if not candidate_records:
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
        if result.stop_reason == NO_EXECUTABLE_ACTION:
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


def event_count_summary(
    vivado: CountingVivadoSession | None,
    rw_worker: CountingRwWorker | None,
    failure_dcp_preserver: FailureDcpPreserver | None = None,
) -> dict[str, Any]:
    open_paths = [] if vivado is None else [str(path) for path in vivado.open_checkpoint_paths]
    save_paths = [] if vivado is None else [str(path) for path in vivado.save_checkpoint_paths]
    candidate_scratch_open_paths = sorted(set(open_paths).intersection(save_paths))
    preserved_paths = (
        failure_dcp_preserver.preserved_paths
        if failure_dcp_preserver is not None
        else ([] if vivado is None else vivado.preserved_candidate_paths)
    )
    return {
        "vivado_open_checkpoint_count": 0 if vivado is None else len(vivado.open_checkpoint_paths),
        "vivado_open_checkpoint_paths": open_paths,
        "vivado_save_checkpoint_count": 0 if vivado is None else len(vivado.save_checkpoint_paths),
        "vivado_save_checkpoint_paths": save_paths,
        "preserved_candidate_count": len(preserved_paths),
        "preserved_candidate_paths": [str(path) for path in preserved_paths],
        "vivado_physopt_call_count": 0 if vivado is None else len(vivado.physopt_calls),
        "vivado_physopt_calls": [] if vivado is None else vivado.physopt_calls,
        "vivado_route_repair_call_count": 0 if vivado is None else len(vivado.route_repair_calls),
        "vivado_route_repair_calls": [] if vivado is None else vivado.route_repair_calls,
        "vivado_current_edif_export_count": 0 if vivado is None else len(vivado.current_edif_exports),
        "vivado_path_edif_export_count": 0 if vivado is None else len(vivado.path_edif_exports),
        "rw_reload_count": 0 if rw_worker is None else len(rw_worker.reload_paths),
        "rw_reload_paths": [] if rw_worker is None else [str(path) for path in rw_worker.reload_paths],
        "rw_feature_request_count": 0 if rw_worker is None else len(rw_worker.feature_requests),
        "rw_selective_reroute_call_count": (
            0 if rw_worker is None else len(rw_worker.selective_reroute_calls)
        ),
        "rw_selective_reroute_calls": (
            [] if rw_worker is None else rw_worker.selective_reroute_calls
        ),
        "rw_detour_move_plan_call_count": (
            0 if rw_worker is None else len(rw_worker.detour_move_plan_calls)
        ),
        "rw_detour_move_plan_calls": (
            [] if rw_worker is None else rw_worker.detour_move_plan_calls
        ),
        "rw_detour_move_apply_call_count": (
            0 if rw_worker is None else len(rw_worker.detour_move_apply_calls)
        ),
        "rw_detour_move_apply_calls": (
            [] if rw_worker is None else rw_worker.detour_move_apply_calls
        ),
        "candidate_scratch_open_paths": candidate_scratch_open_paths,
    }


def empty_tool_call_summary() -> dict[str, Any]:
    return {
        "vivado_open_checkpoint_count": 0,
        "vivado_open_checkpoint_paths": [],
        "vivado_save_checkpoint_count": 0,
        "vivado_save_checkpoint_paths": [],
        "preserved_candidate_count": 0,
        "preserved_candidate_paths": [],
        "vivado_physopt_call_count": 0,
        "vivado_physopt_calls": [],
        "vivado_route_repair_call_count": 0,
        "vivado_route_repair_calls": [],
        "vivado_current_edif_export_count": 0,
        "vivado_path_edif_export_count": 0,
        "rw_reload_count": 0,
        "rw_reload_paths": [],
        "rw_feature_request_count": 0,
        "rw_selective_reroute_call_count": 0,
        "rw_selective_reroute_calls": [],
        "rw_detour_move_plan_call_count": 0,
        "rw_detour_move_plan_calls": [],
        "rw_detour_move_apply_call_count": 0,
        "rw_detour_move_apply_calls": [],
        "candidate_scratch_open_paths": [],
    }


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
        reason = "planner_stopped_before_controller" if record.get("stop_reason") == "planner_no_action" else "dry_run_or_controller_not_completed"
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
                else "legacy_policy_admission"
            ),
            "admissions": list(result.admissions),
        }
    )
    trace.append(
        {
            "trace_type": (
                "runtime_loop_iterations"
                if record.get("runtime") == "loop"
                else "legacy_policy_ranking"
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


def discover_dcps(
    root: Path,
    path_filter: str | None,
    max_dcps: int | None,
    *,
    include_output_dcps: bool = False,
) -> tuple[list[Path], list[Path]]:
    if not root.is_dir():
        raise FileNotFoundError(f"Benchmark root not found: {root}")
    all_paths = sorted(path.resolve() for path in root.rglob("*.dcp") if path.is_file())
    skipped_paths: list[Path] = []
    if include_output_dcps:
        paths = all_paths
    else:
        paths = []
        for path in all_paths:
            if is_generated_benchmark_dcp(path, root):
                skipped_paths.append(path)
            else:
                paths.append(path)
    if path_filter:
        needle = path_filter.lower()
        paths = [path for path in paths if needle in str(path).lower()]
        skipped_paths = [path for path in skipped_paths if needle in str(path).lower()]
    if max_dcps is not None:
        if max_dcps <= 0:
            raise ValueError("--max-dcps must be positive when provided")
        paths = paths[:max_dcps]
    return paths, skipped_paths


def is_generated_benchmark_dcp(path: Path, root: Path) -> bool:
    try:
        relative_parts = path.resolve().relative_to(root.resolve()).parts
    except ValueError:
        relative_parts = path.resolve().parts
    generated_roots = {"output", "scratch"}
    return any(part.lower() in generated_roots for part in relative_parts)


def discover_benchmark_cases(
    benchmark_specs: tuple[BenchmarkSpec, ...],
    *,
    benchmarks_root: Path,
    max_dcps: int | None,
    include_output_dcps: bool,
    dry_run: bool,
) -> tuple[list[tuple[BenchmarkSpec, Path]], list[Path]]:
    cases: list[tuple[BenchmarkSpec, Path]] = []
    skipped: list[Path] = []
    if dry_run:
        for spec in benchmark_specs:
            cases.append((spec, Path(f"{spec.id}.dcp")))
        return cases, skipped
    for spec in benchmark_specs:
        dcp_paths, skipped_paths = discover_dcps(
            benchmarks_root,
            spec.path_filter,
            max_dcps,
            include_output_dcps=include_output_dcps,
        )
        skipped.extend(skipped_paths)
        cases.extend((spec, path) for path in dcp_paths)
    return cases, skipped


def prepare_worker_classpath(
    args: argparse.Namespace,
    work_dir: Path,
    compile_worker_mode: str,
) -> list[Path] | None:
    if compile_worker_mode == "never":
        return None
    if shutil.which("javac") is None:
        if compile_worker_mode == "always":
            raise RuntimeError("javac is required by --compile-worker always but was not found")
        print("javac not found; using configured RapidWright worker classpath.")
        return None
    classes_dir = work_dir / "rw_worker_classes"
    classes_dir.mkdir(parents=True, exist_ok=True)
    sources = [str(path) for path in JAVA_SOURCE_ROOT.rglob("*.java")]
    if not sources:
        raise FileNotFoundError(f"No Java worker sources found under {JAVA_SOURCE_ROOT}")
    rapidwright_jar = discover_rapidwright_jar()
    started = time.perf_counter()
    subprocess.run(
        ["javac", "-cp", str(rapidwright_jar), "-d", str(classes_dir), *sources],
        check=True,
        text=True,
        capture_output=True,
    )
    elapsed = time.perf_counter() - started
    print(f"Compiled RapidWright worker into {classes_dir} in {elapsed:.3f}s")
    return [classes_dir, rapidwright_jar]


def parse_scenarios(value: str) -> tuple[str, ...]:
    scenarios = tuple(item.strip() for item in value.split(",") if item.strip())
    if not scenarios:
        raise ValueError("At least one scenario must be provided")
    allowed = set(DEFAULT_SCENARIOS) | set(SMOKE_ACTION_SCENARIOS) | set(MOVEMENT_SCENARIOS) | {POLICY_SCENARIO}
    invalid = sorted(set(scenarios) - allowed)
    if invalid:
        raise ValueError(f"Unknown scenario(s): {', '.join(invalid)}")
    return scenarios


def scenario_iterations(value: int | None, scenario: ScenarioSpec) -> int:
    selected = scenario.max_iterations if scenario.max_iterations is not None else value
    if selected is not None:
        if selected <= 0:
            raise ValueError("--max-iterations must be positive when provided")
        return selected
    return 4 if scenario.action_id is None else 1


def runtime_planner_for_scenario(scenario_spec: ScenarioSpec):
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
                    rationale="current-policy forced scenario compatibility action",
                    source="current-policy-compat",
                )
            ]
        )
    raise ValueError(
        f"runtime=loop supports planner null, scripted, or forced current-policy; "
        f"got {scenario_spec.planner!r}"
    )


def choose_compatibility_planner_decision(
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
    if scenario_spec.planner == "null":
        decision = NullPlanner().choose(request)
        return decision, None, (
            _planner_decision_trace(
                scenario_spec,
                decision,
                None,
                action_registry=action_registry,
            ),
        )
    if scenario_spec.planner == "scripted":
        actions = scenario_spec.actions
        if not actions and scenario_spec.action_id is not None:
            actions = (
                {
                    "action_id": scenario_spec.action_id,
                    "params": {},
                    "rationale": "compatibility scripted action filter",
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
                        "trace_type": "planner_compatibility_delegate",
                        "planner": "current-policy",
                        "scenario": scenario_spec.id,
                        "decision_available": False,
                        "compatibility_action_filter": None,
                        "reason": "legacy_controller_policy_selection",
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
                rationale="current-policy forced scenario compatibility filter",
                source="current-policy-compat",
            ),
            reason="forced_action_filter_for_legacy_controller",
        )
        return decision, scenario_spec.action_id, (
            _planner_decision_trace(
                scenario_spec,
                decision,
                scenario_spec.action_id,
                action_registry=action_registry,
            ),
        )
    raise ValueError(
        f"Scenario {scenario_spec.id!r} planner must be one of: scripted, null, current-policy"
    )


def _planner_decision_trace(
    scenario_spec: ScenarioSpec,
    decision: PlannerDecision,
    compatibility_action_filter: str | None,
    *,
    action_registry: ActionRegistry,
) -> dict[str, Any]:
    action_spec = selected_action_spec_summary(action_registry, compatibility_action_filter)
    record = {
        "trace_type": "planner_decision",
        "planner": scenario_spec.planner,
        "scenario": scenario_spec.id,
        "decision": decision.to_json_dict(),
        "compatibility_action_filter": compatibility_action_filter,
        "compatibility_mode": "legacy_controller_action_filter",
        "selected_action_spec": action_spec,
        "available_action_count": len(action_registry.all_specs()),
    }
    if decision.kind == "action" and decision.action is not None and decision.action.params:
        record["compatibility_note"] = (
            "scripted params are recorded but legacy controller still uses the old catalog preset"
        )
    return record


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


def validate_artifact_id(value: str) -> None:
    if not SAFE_ARTIFACT_ID_PATTERN.fullmatch(value):
        raise ValueError(
            "Benchmark ID must contain only letters, digits, '.', '_', or '-' "
            f"because candidate artifacts use it in append-only paths: {value!r}"
        )


def filesystem_safe_id(value: str) -> str:
    safe = "".join(char if char.isalnum() or char in "._-" else "_" for char in value)
    return safe or "benchmark"


def write_summary(path: Path, records: list[dict[str, Any]], rows: list[dict[str, Any]], *, skipped_dcp_paths: list[Path]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write("# Control Loop Recipe Portfolio Benchmark\n\n")
        handle.write(f"- Generated UTC: {now_utc()}\n")
        handle.write(f"- Repo root: `{REPO_ROOT}`\n")
        handle.write("- Public input DCPs are copied into isolated official outputs; original inputs must not mutate.\n")
        handle.write("- This benchmark records control-loop behavior, tool calls, candidate artifacts, and promotion safety evidence.\n")
        handle.write(f"- Skipped generated Output/Scratch DCPs: `{len(skipped_dcp_paths)}`\n\n")
        handle.write("## Scenario Summary\n\n")
        handle.write(
            "| Benchmark | Scenario | Status | Elapsed(s) | Candidates | Promoted | Plans | Applies | Stop | Vivado Opens | RW Reloads | Error |\n"
        )
        handle.write("|---|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---|\n")
        for row in rows:
            handle.write(
                f"| `{row['benchmark_id']}` | `{row['scenario']}` | {row['status']} | "
                f"{row['elapsed_sec']:.3f} | {row['candidate_count']} | "
                f"{row['promoted_count'] if row['promoted_count'] is not None else ''} | "
                f"{row['rw_detour_move_plan_call_count']} | "
                f"{row['rw_detour_move_apply_call_count']} | "
                f"{row['stop_reason'] or ''} | {row['vivado_open_checkpoint_count']} | "
                f"{row['rw_reload_count']} | {compact_error(row['error'])} |\n"
            )
        handle.write("\n## Details\n\n")
        for record in records:
            handle.write(f"### `{record['benchmark_id']}` / `{record['scenario']}`\n\n")
            handle.write(f"- Status: `{record['status']}`\n")
            handle.write(f"- Input DCP: `{record['input_dcp']}`\n")
            handle.write(f"- Official output: `{record['official_output']}`\n")
            handle.write(f"- Timeline JSON: `{record['timeline_json']}`\n")
            handle.write(f"- Timeline Markdown: `{record['timeline_md']}`\n")
            handle.write(f"- Scenario summary: `{record['scenario_summary_md']}`\n")
            handle.write(f"- Stop reason: `{record['stop_reason'] or ''}`\n")
            handle.write(f"- Candidate count: `{record['candidate_count']}`\n")
            handle.write(f"- Promoted count: `{record['promoted_count'] if record['promoted_count'] is not None else ''}`\n")
            handle.write(f"- Detour plan calls: `{record['event_counts']['rw_detour_move_plan_call_count']}`\n")
            handle.write(f"- Detour apply calls: `{record['event_counts']['rw_detour_move_apply_call_count']}`\n")
            if record["failures"]:
                handle.write(f"- Failures: `{'; '.join(record['failures'])}`\n")
            if record["warnings"]:
                handle.write(f"- Warnings: `{'; '.join(record['warnings'])}`\n")
            handle.write("- Event counts:\n")
            for key, value in record["event_counts"].items():
                if isinstance(value, list):
                    handle.write(f"  - `{key}`: `{len(value)}`\n")
                else:
                    handle.write(f"  - `{key}`: `{value}`\n")
            handle.write("\n")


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
        "controller_total": ("controller.run.end", lambda event: True),
    }
    totals: dict[str, float] = {}
    for bucket, (event_type, predicate) in buckets.items():
        totals[bucket] = sum(
            float(event.get("duration_sec") or 0.0)
            for event in events
            if event.get("event_type") == event_type and predicate(event)
        )
    return totals


def summary_row(record: dict[str, Any]) -> dict[str, Any]:
    counts = record["event_counts"]
    return {
        "benchmark_id": record["benchmark_id"],
        "scenario": record["scenario"],
        "status": record["status"],
        "elapsed_sec": record["elapsed_sec"],
        "candidate_count": record["candidate_count"],
        "promoted_count": record["promoted_count"],
        "stop_reason": record["stop_reason"],
        "vivado_open_checkpoint_count": counts["vivado_open_checkpoint_count"],
        "rw_reload_count": counts["rw_reload_count"],
        "rw_detour_move_plan_call_count": counts["rw_detour_move_plan_call_count"],
        "rw_detour_move_apply_call_count": counts["rw_detour_move_apply_call_count"],
        "error": record["error"],
    }


def print_scenario_record(record: dict[str, Any]) -> None:
    print(f"Benchmark: {record['benchmark_id']}")
    print(f"Scenario: {record['scenario']}")
    print(f"Status: {record['status']}")
    print(f"Elapsed: {record['elapsed_sec']:.3f}s")
    print(f"Candidates: {record['candidate_count']}")
    print(f"Promoted: {record['promoted_count'] if record['promoted_count'] is not None else ''}")
    print(f"Stop reason: {record['stop_reason'] or ''}")
    print(f"Vivado opens: {record['event_counts']['vivado_open_checkpoint_count']}")
    print(f"RW reloads: {record['event_counts']['rw_reload_count']}")
    print(f"Detour plan calls: {record['event_counts']['rw_detour_move_plan_call_count']}")
    print(f"Detour apply calls: {record['event_counts']['rw_detour_move_apply_call_count']}")
    print(f"Timeline: {record['timeline_md']}")
    if record["failures"]:
        print(f"Failures: {'; '.join(record['failures'])}")
    if record["warnings"]:
        print(f"Warnings: {'; '.join(record['warnings'])}")


def print_summary_table(rows: list[dict[str, Any]]) -> None:
    headers = ("Benchmark", "Scenario", "Status", "Elapsed(s)", "Candidates", "Promoted", "Plans", "Applies", "Opens", "RWReloads", "Error")
    print(" | ".join(headers))
    print(" | ".join("-" * len(header) for header in headers))
    for row in rows:
        print(
            " | ".join(
                (
                    row["benchmark_id"],
                    row["scenario"],
                    row["status"],
                    f"{row['elapsed_sec']:.3f}",
                    str(row["candidate_count"]),
                    str(row["promoted_count"] if row["promoted_count"] is not None else ""),
                    str(row["rw_detour_move_plan_call_count"]),
                    str(row["rw_detour_move_apply_call_count"]),
                    str(row["vivado_open_checkpoint_count"]),
                    str(row["rw_reload_count"]),
                    compact_error(row["error"]),
                )
            )
        )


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
    keys = (
        "lut_count",
        "ff_count",
        "dsp_count",
        "bram_count",
        "uram_count",
        "cell_count",
        "net_count",
        "site_inst_count",
        "clock_net_count",
        "max_net_fanout",
        "mean_net_fanout",
        "critical_path_count",
        "critical_path_source",
        "net_delay_fraction_top20_mean",
        "logic_delay_fraction_top20_mean",
        "shared_net_count_top20",
        "shared_cell_count_top20",
        "max_shared_net_path_count",
        "max_shared_cell_path_count",
        "max_detour_ratio",
        "mean_detour_ratio_top10",
        "path_spread_tiles_mean",
        "path_spread_tiles_max",
        "critical_region_clb_site_headroom",
        "fanout_hot_net_count",
        "max_hot_net_fanout",
        "fanout_cluster_score",
        "fanout_cluster_score_max",
        "congestion_score",
        "clock_region_span_mean",
        "hard_block_crossing_score",
        "block_endpoint_mix",
        "route_fragility_score",
    )
    return {key: features.get(key) for key in keys if key in features}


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
