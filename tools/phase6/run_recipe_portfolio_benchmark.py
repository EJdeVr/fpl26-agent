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

from jsonschema import Draft202012Validator


TOOL_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOL_DIR.parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from fpl26_agent.config import AgentConfig, PolicyThresholds, discover_rapidwright_jar, load_config
from fpl26_agent.controller import NO_EXECUTABLE_ACTION, Phase4LoopResult, run_phase6_control_loop
from fpl26_agent.history.candidate_store import CandidateStore
from fpl26_agent.policy.action_catalog import (
    ActionCatalogEntry,
    P4_VALIDATION_NOOP,
    build_action_catalog,
    entry_by_id,
)
from fpl26_agent.recipes.clustered_replication import (
    EQUIVALENT_DRIVER_REWIRE,
    FF_DRIVER_FANOUT_REPLICATION,
    LUT_CELL_REPLICATION,
    SHORT_CONE_REPLICATION,
    is_clustered_replication_action,
)
from fpl26_agent.resources import ResourcePlan, resolve_resource_plan
from fpl26_agent.sessions.rw_worker_client import RwWorkerClient
from fpl26_agent.sessions.vivado_session import VivadoSession
from fpl26_agent.types import ActionId, CandidateOutcome, EquivalenceMode
from fpl26_agent.utils.json_io import read_json, write_json_atomic
from fpl26_agent.validation.checkpoint_manager import fingerprint_checkpoint


DEFAULT_OUTPUT_DIR = TOOL_DIR / "outputs"
DEFAULT_WORK_DIR = TOOL_DIR / "_work"
JAVA_SOURCE_ROOT = REPO_ROOT / "java" / "rw_worker" / "src" / "main" / "java"
SAFE_ARTIFACT_ID_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+$")

POLICY_SCENARIO = "policy"
P5_RECIPE_SCENARIOS = (
    ActionId.PHYSOPT_RUNTIME.value,
    ActionId.PHYSOPT_EXPLORE.value,
    ActionId.REROUTE_HOT_BRANCH.value,
    ActionId.REROUTE_SHARED_SUBPATH.value,
)
P6_REPLICATION_SCENARIOS = (
    ActionId.REPLICATE_CLUSTERED_SMALL.value,
    ActionId.REPLICATE_CLUSTERED_MEDIUM.value,
)
P6_RECIPE_SCENARIOS = (*P5_RECIPE_SCENARIOS, *P6_REPLICATION_SCENARIOS)
DEFAULT_SCENARIOS = (POLICY_SCENARIO, *P6_RECIPE_SCENARIOS)
P5_ACTION_IDS = set(P5_RECIPE_SCENARIOS)
P6_REPLICATION_ACTION_IDS = set(P6_REPLICATION_SCENARIOS)
P6_ACTION_IDS = set(P6_RECIPE_SCENARIOS)
REPLICATION_TYPE_ALIASES = {
    "auto": None,
    "ff_driver_fanout_replication": FF_DRIVER_FANOUT_REPLICATION,
    FF_DRIVER_FANOUT_REPLICATION: FF_DRIVER_FANOUT_REPLICATION,
    "lut_cell_replication": LUT_CELL_REPLICATION,
    LUT_CELL_REPLICATION: LUT_CELL_REPLICATION,
    "equivalent_driver_rewire": EQUIVALENT_DRIVER_REWIRE,
    EQUIVALENT_DRIVER_REWIRE: EQUIVALENT_DRIVER_REWIRE,
    "short_cone_replication": SHORT_CONE_REPLICATION,
    SHORT_CONE_REPLICATION: SHORT_CONE_REPLICATION,
}
REPLICATION_ALGORITHM_CHOICES = tuple(REPLICATION_TYPE_ALIASES)
REROUTE_NO_SCOPE_REASONS = {
    "empty_reroute_scope",
    "duplicate_reroute_scope",
    "unresolved_reroute_scope",
    "ambiguous_reroute_scope",
    "fixed_route_reroute_scope",
    "site_local_reroute_scope",
    "clock_or_static_reroute_scope",
    "hold_risk_reroute_scope",
    "rw_route_localization_failed",
}
FORENSIC_CANDIDATE_REJECTION_REASONS = {
    "route_not_clean",
    "hold_failed",
    "pulse_width_failed",
    "fast_gate_tool_error",
    "contest_clock_query_failed",
    "equivalence_failed",
    "equivalence_artifact_missing",
    "promotion_failed",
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
    scenario_summary_md: Path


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
            handle.write(f"# Phase 6 Timeline: `{self.benchmark_id}` / `{self.scenario}`\n\n")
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
        keep_all_rejected: bool = False,
    ) -> None:
        self.root = None if root is None else root.resolve()
        self.timeline = timeline
        self.keep_all_rejected = keep_all_rejected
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
        return (
            self.keep_all_rejected
            or str(rejection_reason or "") in FORENSIC_CANDIDATE_REJECTION_REASONS
        )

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
            "clustered_replication"
            if repair_mode == "targeted_topology_nets_delay"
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
        self.clustered_replication_plan_calls: list[dict[str, Any]] = []
        self.clustered_replication_apply_calls: list[dict[str, Any]] = []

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

    def plan_clustered_replication(self, **kwargs):
        started = time.perf_counter()
        action_params = dict(kwargs.get("action_params") or {})
        call = {
            "action_id": kwargs.get("action_id"),
            "allowed_replication_types": list(
                action_params.get("allowed_replication_types") or ()
            ),
            "source_checkpoint_identity": kwargs.get("source_checkpoint_identity"),
            "critical_path_count": len(tuple(kwargs.get("contest_critical_paths") or ())),
            "suppressed_scope_digests": list(
                kwargs.get("suppressed_scope_digests") or ()
            ),
            "feature_summary": feature_summary(dict(kwargs.get("feature_snapshot") or {})),
            "status": "started",
        }
        self.clustered_replication_plan_calls.append(call)
        self._timeline.event(
            "rapidwright.clustered_replication.plan.start",
            details=call,
        )
        try:
            response = self._inner.plan_clustered_replication(**kwargs)
        except Exception as exc:
            call["status"] = "failed"
            call["duration_sec"] = round(time.perf_counter() - started, 6)
            call["error_class"] = exc.__class__.__name__
            call["error"] = str(exc)
            self._timeline.event(
                "rapidwright.clustered_replication.plan.end",
                status="failed",
                duration_sec=call["duration_sec"],
                details={
                    **call,
                    "clustered_replication_plan_call_count": len(
                        self.clustered_replication_plan_calls
                    ),
                },
                error=exc,
                traceback_text=traceback.format_exc(),
            )
            raise
        result = dict(response.result)
        plan = result.get("replication_plan")
        call["candidate_object_pool_count"] = result.get("candidate_object_pool_count")
        call["rejected_counts_by_reason"] = result.get("rejected_counts_by_reason")
        call["candidate_summaries"] = result.get("candidate_summaries")
        call["rejected_candidate_summaries"] = result.get(
            "rejected_candidate_summaries"
        )
        if isinstance(plan, dict):
            call["replication_type"] = plan.get("replication_type")
            call["plan_digest"] = plan.get("plan_digest")
            call["scope_digest"] = plan.get("scope_digest")
            call["selected_replica_count"] = plan.get("selected_replica_count")
            call["selected_sink_group_count"] = plan.get("selected_sink_group_count")
            call["planner_score"] = plan.get("planner_score")
            call["candidate_rank"] = plan.get("candidate_rank")
            call["candidate_object_pool_count"] = (
                result.get("candidate_object_pool_count")
                or plan.get("candidate_object_pool_count")
            )
            call["rejected_counts_by_reason"] = (
                result.get("rejected_counts_by_reason")
                or plan.get("rejected_counts_by_reason")
            )
        call["status"] = str(result.get("status", "unknown"))
        call["duration_sec"] = round(time.perf_counter() - started, 6)
        call["rejection_reason"] = result.get("rejection_reason")
        call["failure_reason_code"] = result.get("failure_reason_code")
        artifact = self._clustered_replication_artifact(
            "plan",
            len(self.clustered_replication_plan_calls),
            result,
        )
        call["result_artifact"] = str(artifact)
        self._timeline.event(
            "rapidwright.clustered_replication.plan.end",
            duration_sec=call["duration_sec"],
            details={
                **call,
                "clustered_replication_plan_call_count": len(
                    self.clustered_replication_plan_calls
                ),
                "result": result,
            },
        )
        return response

    def apply_clustered_replication(self, **kwargs):
        started = time.perf_counter()
        plan = dict(kwargs.get("replication_plan") or {})
        call = {
            "candidate_dcp_path": str(Path(kwargs["candidate_dcp_path"]).resolve()),
            "action_id": kwargs.get("action_id"),
            "allowed_replication_types": list(
                (kwargs.get("action_params") or {}).get("allowed_replication_types")
                or ()
            ),
            "replication_type": plan.get("replication_type"),
            "plan_digest": kwargs.get("plan_digest"),
            "scope_digest": plan.get("scope_digest"),
            "selected_replica_count": plan.get("selected_replica_count"),
            "selected_sink_group_count": plan.get("selected_sink_group_count"),
            "candidate_id": kwargs.get("candidate_id"),
            "iteration": kwargs.get("iteration"),
            "status": "started",
        }
        self.clustered_replication_apply_calls.append(call)
        self._timeline.event(
            "rapidwright.clustered_replication.apply.start",
            details=call,
        )
        try:
            response = self._inner.apply_clustered_replication(**kwargs)
        except Exception as exc:
            preserved_path = self._failure_dcp_preserver.preserve_existing(
                call["candidate_dcp_path"],
                reason="rw_clustered_replication_apply_exception",
                keep=True,
                details={
                    "action_id": kwargs.get("action_id"),
                    "replication_type": plan.get("replication_type"),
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
                "rapidwright.clustered_replication.apply.end",
                status="failed",
                duration_sec=call["duration_sec"],
                details={
                    **call,
                    "clustered_replication_apply_call_count": len(
                        self.clustered_replication_apply_calls
                    ),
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
                reason="rw_clustered_replication_apply_error",
                keep=True,
                details={
                    "action_id": kwargs.get("action_id"),
                    "replication_type": plan.get("replication_type"),
                    "rejection_reason": result.get("rejection_reason"),
                    "failure_reason_code": result.get("failure_reason_code"),
                },
            )
            call["preserved_candidate_path"] = (
                None if preserved_path is None else str(preserved_path)
            )
        certificate = result.get("replication_certificate")
        if isinstance(certificate, dict):
            call["certificate_digest"] = certificate.get("certificate_digest")
            call["certificate_replication_type"] = certificate.get("replication_type")
        repair_scope = result.get("repair_scope")
        if isinstance(repair_scope, dict):
            call["repair_scope"] = repair_scope
        ff_clone_method_evidence = result.get("ff_clone_method_evidence")
        if isinstance(ff_clone_method_evidence, dict):
            ff_clone_method = str(ff_clone_method_evidence.get("method") or "")
            call["ff_clone_method"] = ff_clone_method
            call["ff_clone_method_evidence"] = ff_clone_method_evidence
            call["ff_fanout_optimization_fallback_used"] = (
                ff_clone_method == "fanout_optimization_cut_fanout_v1"
            )
            call["ff_fanout_optimization_fallback_reason"] = str(
                ff_clone_method_evidence.get("fallback_reason") or ""
            )
        artifact = self._clustered_replication_artifact(
            "apply",
            len(self.clustered_replication_apply_calls),
            result,
        )
        call["result_artifact"] = str(artifact)
        self._timeline.event(
            "rapidwright.clustered_replication.apply.end",
            duration_sec=call["duration_sec"],
            details={
                **call,
                "clustered_replication_apply_call_count": len(
                    self.clustered_replication_apply_calls
                ),
                "result": result,
            },
        )
        return response

    def _clustered_replication_artifact(
        self,
        kind: str,
        index: int,
        result: dict[str, Any],
    ) -> Path:
        artifact = self._timeline.timeline_json.parent / (
            f"rw_clustered_replication_{kind}_{index:04d}.json"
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

    def write_replication_certificate(self, certificate):
        started = time.perf_counter()
        try:
            path = super().write_replication_certificate(certificate)
        except Exception as exc:
            self._timeline.event(
                "replication.certificate.written",
                status="failed",
                duration_sec=time.perf_counter() - started,
                details={
                    "candidate_id": (
                        certificate.get("candidate_id")
                        if isinstance(certificate, dict)
                        else None
                    ),
                    "action_id": (
                        certificate.get("action_id")
                        if isinstance(certificate, dict)
                        else None
                    ),
                },
                error=exc,
                traceback_text=traceback.format_exc(),
            )
            raise
        data = read_json(path)
        self._timeline.event(
            "replication.certificate.written",
            duration_sec=time.perf_counter() - started,
            details={
                "artifact_path": str(path),
                "schema_valid": True,
                "candidate_id": data.get("candidate_id"),
                "action_id": data.get("action_id"),
                "replication_type": data.get("replication_type"),
                "certificate_kind": data.get("certificate_kind"),
                "certificate_digest": data.get("certificate_digest"),
                "selected_replica_count": data.get("selected_replica_count"),
                "selected_sink_group_count": data.get("selected_sink_group_count"),
            },
        )
        return path


def main() -> int:
    args = parse_args()
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    clustered_replication_type = normalize_replication_algorithm(
        args.clustered_replication_algorithm
    )
    output_dir = args.output_dir.resolve()
    work_dir = args.work_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)
    records_json = args.records.resolve() if args.records else output_dir / f"phase6_recipe_benchmark_{run_id}.json"
    summary_path = args.summary.resolve() if args.summary else output_dir / f"phase6_recipe_benchmark_{run_id}.md"
    scenarios = parse_scenarios(args.scenarios)
    if args.disable_equivalent_driver_sandbox:
        print(
            "ERROR: --disable-equivalent-driver-sandbox is obsolete; "
            "the ED-only sandbox action param has been removed."
        )
        return 2

    dcp_paths, skipped_dcp_paths = discover_dcps(
        args.benchmarks_root.resolve(),
        args.filter,
        args.max_dcps,
        include_output_dcps=args.include_output_dcps,
    )
    print(f"Repo root: {REPO_ROOT}")
    print(f"Benchmark root: {args.benchmarks_root.resolve()}")
    print(f"DCP count: {len(dcp_paths)}")
    print(f"Scenarios: {', '.join(scenarios)}")
    print(
        "Clustered replication algorithm: "
        f"{clustered_replication_type or 'auto'}"
    )
    print(
        "Generic clustered sandbox final chooser: "
        f"{'enabled' if args.clustered_sandbox_enabled else 'disabled'}"
    )
    if args.clustered_sandbox_worker_count is not None:
        print(
            "Generic clustered sandbox worker count override: "
            f"{args.clustered_sandbox_worker_count}"
        )
    if args.keep_rejected_candidates:
        print("Experiment override: rejected candidate DCPs will be preserved")
    if args.keep_output_dcps:
        print("Experiment override: per-scenario official_output.dcp files will be retained")
    else:
        print("Per-scenario official_output.dcp files will be deleted after identity evidence is recorded")
    if skipped_dcp_paths:
        print(
            "Skipped generated Output/Scratch DCPs: "
            f"{len(skipped_dcp_paths)} (use --include-output-dcps to include them)"
        )
    print(f"Records output: {records_json}")
    print(f"Summary output: {summary_path}")
    if not dcp_paths:
        print("No DCP files found.")
        return 1

    worker_classpath = prepare_worker_classpath(args, work_dir)
    records: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []
    exit_code = 0
    for dcp_index, dcp_path in enumerate(dcp_paths, start=1):
        for scenario_index, scenario in enumerate(scenarios, start=1):
            record = run_one_scenario(
                dcp_path=dcp_path,
                dcp_index=dcp_index,
                dcp_total=len(dcp_paths),
                scenario=scenario,
                scenario_index=scenario_index,
                scenario_total=len(scenarios),
                config_path=args.config,
                run_id=run_id,
                output_dir=output_dir,
                work_dir=work_dir,
                max_iterations=scenario_iterations(args.max_iterations, scenario),
                worker_classpath=worker_classpath,
                strict_policy=args.strict_policy,
                command_timeout_sec=args.vivado_command_timeout_sec,
                clustered_replication_type=clustered_replication_type,
                keep_rejected_candidates=args.keep_rejected_candidates,
                keep_output_dcps=args.keep_output_dcps,
                disable_equivalent_driver_sandbox=args.disable_equivalent_driver_sandbox,
                clustered_sandbox_enabled=args.clustered_sandbox_enabled,
                clustered_sandbox_worker_count=args.clustered_sandbox_worker_count,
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
    parser = argparse.ArgumentParser(
        description=(
            "Run the Phase 6 recipe portfolio benchmark over real DCPs. "
            "The tool delegates optimizer behavior to run_phase6_control_loop, "
            "wraps Vivado/RapidWright for chronological timing logs, and writes "
            "human-readable per-DCP scenario timelines."
        )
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
            "Comma-separated scenario list. Valid values: policy, "
            "physopt.runtime, physopt.explore, reroute.hot_branch, "
            "reroute.shared_subpath, replicate.clustered.small, "
            "replicate.clustered.medium."
        ),
    )
    parser.add_argument(
        "--clustered-replication-algorithm",
        "--replication-algorithm",
        choices=REPLICATION_ALGORITHM_CHOICES,
        default="auto",
        help=(
            "Restrict clustered replication scenarios to one planner primitive. "
            "Use auto to let the P6 planner choose among all supported "
            "replication types."
        ),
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
            "Without this flag, forced scenarios lower feature gates so each P5/P6 recipe is attempted when tool evidence allows it."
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
        "--keep-rejected-candidates",
        action="store_true",
        help=(
            "Experimental artifact mode: preserve every rejected candidate DCP "
            "instead of only forensic failure artifacts. Does not change planner "
            "or promotion logic."
        ),
    )
    parser.add_argument(
        "--keep-output-dcps",
        action="store_true",
        help=(
            "Retain per-scenario official_output.dcp files in benchmark artifacts. "
            "By default these bulky DCPs are deleted after final identity and "
            "safety evidence are recorded."
        ),
    )
    parser.add_argument(
        "--disable-equivalent-driver-sandbox",
        action="store_true",
        help=(
            "Obsolete: the ED-only sandbox config was removed. This option now "
            "fails closed instead of injecting legacy action params."
        ),
    )
    parser.add_argument(
        "--clustered-sandbox-enabled",
        action="store_true",
        help=(
            "Enable the generic clustered-replication sandbox final chooser for "
            "clustered replication scenarios. This changes only the final chooser "
            "after structural ranking has built the consideration set."
        ),
    )
    parser.add_argument(
        "--clustered-sandbox-worker-count",
        type=int,
        default=None,
        help=(
            "Override clustered_sandbox_worker_count for clustered replication "
            "benchmark scenarios. This is a bounded sandbox budget knob and is "
            "capped by the recipe profile."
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
            "Compile Java worker classes into tools/phase6/_work before starting RW. "
            "'auto' compiles when javac is available; 'never' uses config classpath."
        ),
    )
    return parser.parse_args()


def run_one_scenario(
    *,
    dcp_path: Path,
    dcp_index: int,
    dcp_total: int,
    scenario: str,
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
    clustered_replication_type: str | None,
    keep_rejected_candidates: bool,
    keep_output_dcps: bool,
    disable_equivalent_driver_sandbox: bool,
    clustered_sandbox_enabled: bool,
    clustered_sandbox_worker_count: int | None,
) -> dict[str, Any]:
    print(f"\n[{dcp_index}/{dcp_total} scenario {scenario_index}/{scenario_total}] {dcp_path} :: {scenario}")
    started = time.perf_counter()
    benchmark_id = dcp_path.stem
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
        root=paths.preserved_candidate_root,
        timeline=timeline,
        keep_all_rejected=keep_rejected_candidates,
    )
    result: Phase4LoopResult | None = None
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
    action_catalog = None
    resource_plan: ResourcePlan | None = None
    official_output_retention = {
        "keep_output_dcps": keep_output_dcps,
        "official_output_retained": False,
        "official_output_removed": False,
        "official_output_cleanup_error": None,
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
                "clustered_replication_algorithm": clustered_replication_type or "auto",
                "keep_rejected_candidates": keep_rejected_candidates,
                "keep_output_dcps": keep_output_dcps,
                "disable_equivalent_driver_sandbox": disable_equivalent_driver_sandbox,
                "clustered_sandbox_enabled": clustered_sandbox_enabled,
                "output_root": str(paths.output_root),
                "scratch_root": str(paths.scratch_root),
                "artifact_root": str(paths.artifact_root),
                "log_root": str(paths.log_root),
            },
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
        if scenario != POLICY_SCENARIO and not strict_policy:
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
                "policy_relaxed_for_forced_scenario": scenario != POLICY_SCENARIO and not strict_policy,
                "clustered_replication_algorithm": clustered_replication_type or "auto",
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
        failure_stage = "build_action_catalog"
        action_catalog = scenario_catalog(
            scenario,
            clustered_replication_type=clustered_replication_type,
            disable_equivalent_driver_sandbox=disable_equivalent_driver_sandbox,
            clustered_sandbox_enabled=clustered_sandbox_enabled,
            clustered_sandbox_worker_count=clustered_sandbox_worker_count,
        )
        timeline.event(
            "scenario.catalog",
            details={
                "scenario": scenario,
                "clustered_replication_algorithm": clustered_replication_type or "auto",
                "catalog_mode": catalog_mode_for_scenario(
                    scenario,
                    action_catalog=action_catalog,
                ),
                "action_catalog": None if action_catalog is None else [entry.to_dict() for entry in action_catalog],
            },
        )
        failure_stage = "run_phase6_control_loop"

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

        timeline.event("controller.phase6.start")
        controller_started = time.perf_counter()
        result = run_phase6_control_loop(
            input_dcp=dcp_path,
            output_dcp=paths.official_output,
            contest_clock=active_config.contest_clock,
            config=active_config,
            run_id=f"{run_id}_{safe_scenario}",
            max_iterations=max_iterations,
            vivado_session_factory=vivado_factory,
            rw_worker_factory=rw_factory,
            candidate_store_factory=store_factory,
            action_catalog=action_catalog,
        )
        timeline.event(
            "controller.phase6.end",
            duration_sec=time.perf_counter() - controller_started,
            details={
                "stop_reason": result.stop_reason,
                "candidate_count": len(result.candidate_results),
                "promoted_count": result.promoted_count,
                "recipe_provenance_count": len(result.recipe_provenance_artifact_paths),
                "replication_certificate_count": len(
                    result.replication_certificate_artifact_paths
                ),
            },
        )
        failure_stage = "collect_post_loop_artifacts"
        final_identity = timeline.timed("official.final_identity", lambda: fingerprint_checkpoint(paths.official_output))
        input_after = timeline.timed("input.identity.after", lambda: fingerprint_checkpoint(dcp_path))
        artifacts = collect_artifacts(result, paths)
        provenance_records = load_recipe_provenance_records(artifacts["recipe_provenance_artifact_paths"])
        replication_certificate_records = load_replication_certificate_records(
            artifacts["replication_certificate_artifact_paths"]
        )
        equivalence_records = load_json_records(artifacts["equivalence_artifact_paths"])
        candidate_records = [candidate.to_dict() for candidate in result.candidate_results]
        timeline.event(
            "baseline.summary",
            details={"baseline": result.baseline.to_candidate_result().to_dict()},
        )
        timeline.event(
            "feature_snapshot.summary",
            details={"feature_snapshot": result.baseline.feature_snapshot.to_dict()},
        )
        timeline.event(
            "policy.admission",
            details={"admissions": [admission.to_dict() for admission in result.admissions]},
        )
        timeline.event(
            "policy.ranking",
            details={"ranked_actions": [ranked.to_dict() for ranked in result.ranked_actions]},
        )
        for provenance in provenance_records:
            timeline.event("recipe.provenance.summary", details={"recipe_provenance": provenance})
        for certificate in replication_certificate_records:
            timeline.event(
                "replication.certificate.summary",
                details={"replication_certificate": certificate},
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
        classification = classify_phase6_safety(
            scenario=scenario,
            result=result,
            input_before_sha256=input_before.sha256,
            input_after_sha256=input_after.sha256,
            final_official_sha256=final_identity.sha256,
            candidate_records=candidate_records,
            provenance_records=provenance_records,
            replication_certificate_records=replication_certificate_records,
            equivalence_records=equivalence_records,
            artifacts=artifacts,
            event_counts=event_counts,
            clustered_replication_type=clustered_replication_type,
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

    official_output_retention = apply_output_dcp_retention(
        paths,
        timeline,
        keep_output_dcps=keep_output_dcps,
    )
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
        "clustered_replication_algorithm": clustered_replication_type or "auto",
        "keep_rejected_candidates": keep_rejected_candidates,
        "keep_output_dcps": keep_output_dcps,
        "official_output_retained": official_output_retention["official_output_retained"],
        "official_output_removed": official_output_retention["official_output_removed"],
        "official_output_cleanup_error": official_output_retention["official_output_cleanup_error"],
        "disable_equivalent_driver_sandbox": disable_equivalent_driver_sandbox,
        "clustered_sandbox_enabled": clustered_sandbox_enabled,
        "clustered_sandbox_worker_count": clustered_sandbox_worker_count,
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
        "scenario_summary_md": str(paths.scenario_summary_md),
        "input_before": None if input_before is None else input_before.to_dict(),
        "input_after": None if input_after is None else input_after.to_dict(),
        "final_official": None if final_identity is None else final_identity.to_dict(),
        "candidate_count": 0 if result is None else len(result.candidate_results),
        "promoted_count": None if result is None else result.promoted_count,
        "stop_reason": None if result is None else result.stop_reason,
        "event_counts": event_count_summary(
            vivado_counter,
            rw_counter,
            failure_dcp_preserver=failure_dcp_preserver,
        ),
        "resources": resource_plan_record(resource_plan, vivado_counter),
        "surviving_scratch_paths": [str(path) for path in surviving_scratch_dcps(paths.scratch_root)],
        "preserved_candidate_paths": [
            str(path) for path in failure_dcp_preserver.preserved_paths
        ],
        "lifecycle_working_best_paths": [
            str(path) for path in lifecycle_working_best_dcps(paths.scratch_root)
        ],
        "candidate_results": [] if result is None else [candidate.to_dict() for candidate in result.candidate_results],
        "recipe_provenance_artifact_paths": (
            [] if result is None else [str(path) for path in result.recipe_provenance_artifact_paths]
        ),
        "replication_certificate_artifact_paths": (
            []
            if result is None
            else [str(path) for path in result.replication_certificate_artifact_paths]
        ),
        "timestamp_utc": now_utc(),
    }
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
        scenario_summary_md=(output_root / "summary.md").resolve(),
    )


def apply_output_dcp_retention(
    paths: ScenarioRunPaths,
    timeline: TimelineLogger,
    *,
    keep_output_dcps: bool,
) -> dict[str, Any]:
    official = paths.official_output
    if keep_output_dcps:
        retained = official.is_file()
        timeline.event(
            "official.output.retention",
            details={
                "keep_output_dcps": True,
                "official_output": str(official),
                "official_output_retained": retained,
                "official_output_removed": False,
            },
        )
        return {
            "keep_output_dcps": True,
            "official_output_retained": retained,
            "official_output_removed": False,
            "official_output_cleanup_error": None,
        }
    if not official.exists():
        timeline.event(
            "official.output.discard",
            status="skipped",
            details={
                "keep_output_dcps": False,
                "official_output": str(official),
                "reason": "missing",
                "official_output_retained": False,
                "official_output_removed": False,
            },
        )
        return {
            "keep_output_dcps": False,
            "official_output_retained": False,
            "official_output_removed": False,
            "official_output_cleanup_error": None,
        }
    try:
        official.unlink()
    except OSError as exc:
        timeline.event(
            "official.output.discard",
            status="failed",
            details={
                "keep_output_dcps": False,
                "official_output": str(official),
                "official_output_retained": official.exists(),
                "official_output_removed": False,
            },
            error=exc,
            traceback_text=traceback.format_exc(),
        )
        return {
            "keep_output_dcps": False,
            "official_output_retained": official.exists(),
            "official_output_removed": False,
            "official_output_cleanup_error": exception_summary(exc),
        }
    timeline.event(
        "official.output.discard",
        details={
            "keep_output_dcps": False,
            "official_output": str(official),
            "official_output_retained": False,
            "official_output_removed": True,
        },
    )
    return {
        "keep_output_dcps": False,
        "official_output_retained": False,
        "official_output_removed": True,
        "official_output_cleanup_error": None,
    }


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


def scenario_catalog(
    scenario: str,
    *,
    clustered_replication_type: str | None,
    disable_equivalent_driver_sandbox: bool = False,
    clustered_sandbox_enabled: bool = False,
    clustered_sandbox_worker_count: int | None = None,
) -> tuple[ActionCatalogEntry, ...] | None:
    if disable_equivalent_driver_sandbox:
        raise ValueError(
            "disable_equivalent_driver_sandbox is obsolete; ED-only sandbox "
            "action params are no longer supported"
        )
    if scenario == POLICY_SCENARIO:
        catalog = phase6_policy_catalog()
        if clustered_replication_type is not None:
            catalog = restrict_catalog_clustered_replication(
                catalog,
                clustered_replication_type=clustered_replication_type,
            )
        if clustered_sandbox_enabled or clustered_sandbox_worker_count is not None:
            catalog = configure_catalog_clustered_sandbox(
                catalog,
                clustered_sandbox_enabled=clustered_sandbox_enabled,
                clustered_sandbox_worker_count=clustered_sandbox_worker_count,
            )
        return catalog
    catalog = build_action_catalog()
    entry = entry_by_id(catalog, scenario)
    if clustered_replication_type is not None and is_clustered_replication_action(
        entry.action_id
    ):
        entry = restrict_entry_clustered_replication(
            entry,
            clustered_replication_type=clustered_replication_type,
        )
    if (
        clustered_sandbox_enabled or clustered_sandbox_worker_count is not None
    ) and is_clustered_replication_action(entry.action_id):
        entry = configure_entry_clustered_sandbox(
            entry,
            clustered_sandbox_enabled=clustered_sandbox_enabled,
            clustered_sandbox_worker_count=clustered_sandbox_worker_count,
        )
    return (entry,)


def catalog_mode_for_scenario(
    scenario: str,
    *,
    action_catalog: tuple[ActionCatalogEntry, ...] | None,
) -> str:
    if scenario == POLICY_SCENARIO:
        restricted = any(
            is_clustered_replication_action(entry.action_id)
            and len(entry.params.get("allowed_replication_types") or ()) == 1
            for entry in action_catalog or ()
        )
        if restricted:
            return "phase6_policy_catalog_restricted_clustered_replication"
        return "phase6_policy_catalog"
    return "forced_single_action"


def phase6_policy_catalog() -> tuple[ActionCatalogEntry, ...]:
    return tuple(
        entry
        for entry in build_action_catalog()
        if entry.action_id != P4_VALIDATION_NOOP
    )


def restrict_catalog_clustered_replication(
    catalog: tuple[ActionCatalogEntry, ...],
    *,
    clustered_replication_type: str,
) -> tuple[ActionCatalogEntry, ...]:
    return tuple(
        restrict_entry_clustered_replication(
            entry,
            clustered_replication_type=clustered_replication_type,
        )
        if is_clustered_replication_action(entry.action_id)
        else entry
        for entry in catalog
    )


def configure_catalog_clustered_sandbox(
    catalog: tuple[ActionCatalogEntry, ...],
    *,
    clustered_sandbox_enabled: bool,
    clustered_sandbox_worker_count: int | None,
) -> tuple[ActionCatalogEntry, ...]:
    return tuple(
        configure_entry_clustered_sandbox(
            entry,
            clustered_sandbox_enabled=clustered_sandbox_enabled,
            clustered_sandbox_worker_count=clustered_sandbox_worker_count,
        )
        if is_clustered_replication_action(entry.action_id)
        else entry
        for entry in catalog
    )


def restrict_entry_clustered_replication(
    entry: ActionCatalogEntry,
    *,
    clustered_replication_type: str,
) -> ActionCatalogEntry:
    params = dict(entry.params)
    params["allowed_replication_types"] = [clustered_replication_type]
    return replace(entry, params=params)


def configure_entry_clustered_sandbox(
    entry: ActionCatalogEntry,
    *,
    clustered_sandbox_enabled: bool,
    clustered_sandbox_worker_count: int | None = None,
) -> ActionCatalogEntry:
    params = dict(entry.params)
    params["clustered_sandbox_enabled"] = clustered_sandbox_enabled
    if clustered_sandbox_worker_count is not None:
        params["clustered_sandbox_worker_count"] = clustered_sandbox_worker_count
    return replace(entry, params=params)


def collect_artifacts(result: Phase4LoopResult, paths: ScenarioRunPaths) -> dict[str, Any]:
    candidate_artifacts = sorted(result.run_artifact_dir.glob("*.candidate.json"))
    recipe_artifacts = sorted(result.run_artifact_dir.glob("*.recipe_provenance*.json"))
    replication_certificate_artifacts = sorted(
        result.run_artifact_dir.glob("*.replication_certificate*.json")
    )
    equivalence_artifacts = sorted(result.equivalence_artifact_dir.glob("*.equivalence.json"))
    regression_log_path = result.run_artifact_dir / "regressions.jsonl"
    scratch_paths = surviving_scratch_dcps(paths.scratch_root)
    lifecycle_paths = lifecycle_working_best_dcps(paths.scratch_root)
    preserved_candidate_paths = sorted(paths.preserved_candidate_root.rglob("*.dcp"))
    return {
        "candidate_artifact_paths": candidate_artifacts,
        "recipe_provenance_artifact_paths": recipe_artifacts,
        "replication_certificate_artifact_paths": replication_certificate_artifacts,
        "equivalence_artifact_paths": equivalence_artifacts,
        "regression_log_path": regression_log_path,
        "regression_log_exists": regression_log_path.is_file(),
        "surviving_scratch_paths": scratch_paths,
        "lifecycle_working_best_paths": lifecycle_paths,
        "preserved_candidate_paths": preserved_candidate_paths,
    }


def classify_phase6_safety(
    *,
    scenario: str,
    result: Phase4LoopResult,
    input_before_sha256: str | None,
    input_after_sha256: str | None,
    final_official_sha256: str | None,
    candidate_records: list[dict[str, Any]],
    provenance_records: list[dict[str, Any]],
    replication_certificate_records: list[dict[str, Any]],
    equivalence_records: list[dict[str, Any]],
    artifacts: dict[str, Any],
    event_counts: dict[str, Any],
    clustered_replication_type: str | None,
) -> SafetyClassification:
    failures: list[str] = []
    warnings: list[str] = []
    if input_before_sha256 is None or input_after_sha256 is None:
        failures.append("missing_input_hash")
    elif input_before_sha256 != input_after_sha256:
        failures.append("input_dcp_mutated")
    if final_official_sha256 is None:
        failures.append("missing_final_official_hash")
    if scenario not in DEFAULT_SCENARIOS:
        failures.append("unknown_scenario")
    replication_candidate_records = [
        candidate
        for candidate in candidate_records
        if candidate.get("action_id") in P6_REPLICATION_ACTION_IDS
    ]
    for candidate in candidate_records:
        action_id = candidate.get("action_id")
        if action_id not in P6_ACTION_IDS:
            failures.append(f"non_p6_action_executed:{action_id}")
        if clustered_replication_type is not None and action_id in P6_REPLICATION_ACTION_IDS:
            allowed = (candidate.get("action_params") or {}).get("allowed_replication_types")
            if allowed != [clustered_replication_type]:
                failures.append(
                    "replication_candidate_used_unselected_algorithm:"
                    f"{candidate.get('candidate_id')}"
                )
        if candidate.get("equivalence_mode") != EquivalenceMode.RECIPE_CERTIFICATE.value:
            failures.append(f"candidate_not_recipe_certificate:{candidate.get('candidate_id')}")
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
    if result.promoted_count == 0 and candidate_records:
        if input_before_sha256 != final_official_sha256:
            failures.append("official_hash_changed_without_promotion")
    if len(artifacts["candidate_artifact_paths"]) < len(candidate_records):
        failures.append("missing_candidate_artifact")
    if len(artifacts["replication_certificate_artifact_paths"]) < len(replication_certificate_records):
        failures.append("missing_replication_certificate_artifact")
    mutated_provenance = [
        record
        for record in provenance_records
        if record.get("mutation_status") == "MUTATED_SCRATCH"
        and record.get("action_id") in P5_ACTION_IDS
    ]
    p5_candidate_records = [
        candidate
        for candidate in candidate_records
        if candidate.get("action_id") in P5_ACTION_IDS
    ]
    if len(mutated_provenance) < len(p5_candidate_records):
        failures.append("missing_mutated_recipe_provenance")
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
        if record.get("equivalence_mode") != EquivalenceMode.RECIPE_CERTIFICATE.value:
            failures.append(f"provenance_not_recipe_certificate:{record.get('candidate_id')}")
        if record.get("action_id") not in P5_ACTION_IDS:
            failures.append(f"non_p5_recipe_provenance:{record.get('action_id')}")
    promoted_replication_count = len(
        [
            candidate
            for candidate in replication_candidate_records
            if candidate.get("promoted") is True
        ]
    )
    if len(replication_certificate_records) < promoted_replication_count:
        failures.append("missing_promoted_replication_certificate")
    for record in replication_certificate_records:
        if record.get("certificate_kind") != "clustered_replication_v1":
            failures.append(f"unexpected_replication_certificate_kind:{record.get('candidate_id')}")
        if record.get("action_id") not in P6_REPLICATION_ACTION_IDS:
            failures.append(f"non_p6_replication_certificate:{record.get('action_id')}")
        if clustered_replication_type is not None and record.get("replication_type") != clustered_replication_type:
            failures.append(
                "replication_certificate_used_unselected_algorithm:"
                f"{record.get('candidate_id')}"
            )
    for record in equivalence_records:
        if record.get("mode") != EquivalenceMode.RECIPE_CERTIFICATE.value:
            failures.append(f"equivalence_not_recipe_certificate:{record.get('candidate_id')}")
    route_repair_count = event_counts.get("vivado_route_repair_call_count", 0)
    for candidate_path in event_counts.get("candidate_scratch_open_paths", []):
        if route_repair_count <= 0:
            failures.append(f"candidate_reopened_despite_lifecycle:{candidate_path}")
    rejected_count = len([c for c in candidate_records if c.get("outcome") == CandidateOutcome.REJECTED.value])
    rejected_reroute_count = len(
        [
            c for c in candidate_records
            if c.get("outcome") == CandidateOutcome.REJECTED.value
            and c.get("action_id") in {ActionId.REROUTE_HOT_BRANCH.value, ActionId.REROUTE_SHARED_SUBPATH.value}
        ]
    )
    rejected_replication_count = len(
        [
            c for c in candidate_records
            if c.get("outcome") == CandidateOutcome.REJECTED.value
            and c.get("action_id") in P6_REPLICATION_ACTION_IDS
        ]
    )
    failed_reroute_mutations = [
        p for p in provenance_records
        if p.get("mutation_status") == "FAILED"
        and p.get("action_id") in {ActionId.REROUTE_HOT_BRANCH.value, ActionId.REROUTE_SHARED_SUBPATH.value}
        and p.get("failure_reason_code") not in REROUTE_NO_SCOPE_REASONS
    ]
    failed_recipe_count = len([p for p in provenance_records if p.get("mutation_status") == "FAILED"])
    promotion_failed_vivado_only_count = len(
        [
            c for c in candidate_records
            if c.get("outcome") == CandidateOutcome.REJECTED.value
            and c.get("rejection_reason") == "promotion_failed"
            and c.get("action_id") not in {
                ActionId.REROUTE_HOT_BRANCH.value,
                ActionId.REROUTE_SHARED_SUBPATH.value,
            }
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
        + rejected_reroute_count
        + rejected_replication_count
        + len(failed_reroute_mutations)
        + promotion_failed_vivado_only_count
    )
    if event_counts.get("rw_reload_count", 0) > expected_max_rw_reloads:
        failures.append(
            f"unexpected_rw_reload_count:{event_counts.get('rw_reload_count')} > {expected_max_rw_reloads}"
        )
    if not candidate_records:
        no_scope = [
            p for p in provenance_records
            if p.get("failure_reason_code") in REROUTE_NO_SCOPE_REASONS
        ]
        if no_scope and scenario in {ActionId.REROUTE_HOT_BRANCH.value, ActionId.REROUTE_SHARED_SUBPATH.value}:
            return SafetyClassification(
                status="skipped_no_scope",
                failures=(),
                warnings=(f"reroute_scope_unavailable:{no_scope[0].get('failure_reason_code')}",),
            )
        if failed_reroute_mutations:
            reason = failed_reroute_mutations[0].get("failure_reason_code") or "unknown"
            failures.append(f"reroute_mutation_failed:{reason}")
        elif event_counts.get("rw_selective_reroute_call_count", 0) > 0:
            failures.append("reroute_mutation_failed:unknown")
        if result.stop_reason == NO_EXECUTABLE_ACTION:
            warnings.append("no_candidate_attempted_no_executable_action")
        elif not failed_reroute_mutations and event_counts.get("rw_selective_reroute_call_count", 0) == 0:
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
        "rw_clustered_replication_plan_call_count": (
            0 if rw_worker is None else len(rw_worker.clustered_replication_plan_calls)
        ),
        "rw_clustered_replication_plan_calls": (
            [] if rw_worker is None else rw_worker.clustered_replication_plan_calls
        ),
        "rw_clustered_replication_apply_call_count": (
            0 if rw_worker is None else len(rw_worker.clustered_replication_apply_calls)
        ),
        "rw_clustered_replication_apply_calls": (
            [] if rw_worker is None else rw_worker.clustered_replication_apply_calls
        ),
        "candidate_scratch_open_paths": candidate_scratch_open_paths,
    }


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


def prepare_worker_classpath(args: argparse.Namespace, work_dir: Path) -> list[Path] | None:
    if args.compile_worker == "never":
        return None
    if shutil.which("javac") is None:
        if args.compile_worker == "always":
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
    allowed = set(DEFAULT_SCENARIOS)
    invalid = sorted(set(scenarios) - allowed)
    if invalid:
        raise ValueError(f"Unknown scenario(s): {', '.join(invalid)}")
    return scenarios


def normalize_replication_algorithm(value: str | None) -> str | None:
    key = "auto" if value is None else str(value).strip()
    normalized = REPLICATION_TYPE_ALIASES.get(key)
    if key not in REPLICATION_TYPE_ALIASES:
        raise ValueError(
            "Unknown clustered replication algorithm: "
            f"{value!r}; expected one of {', '.join(REPLICATION_ALGORITHM_CHOICES)}"
        )
    return normalized


def scenario_iterations(value: int | None, scenario: str) -> int:
    if value is not None:
        if value <= 0:
            raise ValueError("--max-iterations must be positive when provided")
        return value
    return 4 if scenario == POLICY_SCENARIO else 1


def load_recipe_provenance_records(paths: list[Path]) -> list[dict[str, Any]]:
    schema = read_json(REPO_ROOT / "schemas" / "recipe_provenance.schema.json")
    validator = Draft202012Validator(schema)
    records: list[dict[str, Any]] = []
    for path in paths:
        record = read_json(path)
        validator.validate(record)
        records.append(record)
    return records


def load_replication_certificate_records(paths: list[Path]) -> list[dict[str, Any]]:
    schema = read_json(REPO_ROOT / "schemas" / "replication_certificate.schema.json")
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
        handle.write("# Phase 6 Recipe Portfolio Benchmark\n\n")
        handle.write(f"- Generated UTC: {now_utc()}\n")
        handle.write(f"- Repo root: `{REPO_ROOT}`\n")
        handle.write("- Public input DCPs are copied into isolated official outputs; original inputs must not mutate.\n")
        handle.write("- P5/P5.5/P6 lifecycle regressions are classified from real Vivado/RapidWright call counts.\n")
        handle.write(f"- Skipped generated Output/Scratch DCPs: `{len(skipped_dcp_paths)}`\n\n")
        handle.write("## Scenario Summary\n\n")
        handle.write(
            "| Benchmark | Scenario | Status | Elapsed(s) | Candidates | Promoted | Stop | Vivado Opens | RW Reloads | Error |\n"
        )
        handle.write("|---|---|---:|---:|---:|---:|---|---:|---:|---|\n")
        for row in rows:
            handle.write(
                f"| `{row['benchmark_id']}` | `{row['scenario']}` | {row['status']} | "
                f"{row['elapsed_sec']:.3f} | {row['candidate_count']} | "
                f"{row['promoted_count'] if row['promoted_count'] is not None else ''} | "
                f"{row['stop_reason'] or ''} | {row['vivado_open_checkpoint_count']} | "
                f"{row['rw_reload_count']} | {compact_error(row['error'])} |\n"
            )
        handle.write("\n## Details\n\n")
        for record in records:
            handle.write(f"### `{record['benchmark_id']}` / `{record['scenario']}`\n\n")
            handle.write(f"- Status: `{record['status']}`\n")
            handle.write(f"- Input DCP: `{record['input_dcp']}`\n")
            handle.write(f"- Official output: `{record['official_output']}`\n")
            handle.write(f"- Official output retained: `{record['official_output_retained']}`\n")
            handle.write(f"- Official output removed: `{record['official_output_removed']}`\n")
            handle.write(f"- Timeline JSON: `{record['timeline_json']}`\n")
            handle.write(f"- Timeline Markdown: `{record['timeline_md']}`\n")
            handle.write(f"- Scenario summary: `{record['scenario_summary_md']}`\n")
            handle.write(f"- Stop reason: `{record['stop_reason'] or ''}`\n")
            handle.write(f"- Candidate count: `{record['candidate_count']}`\n")
            handle.write(f"- Promoted count: `{record['promoted_count'] if record['promoted_count'] is not None else ''}`\n")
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
        handle.write(f"# Phase 6 Scenario Summary: `{record['benchmark_id']}` / `{record['scenario']}`\n\n")
        handle.write(f"- Status: `{record['status']}`\n")
        handle.write(f"- Input DCP: `{record['input_dcp']}`\n")
        handle.write(f"- Official output: `{record['official_output']}`\n")
        handle.write(f"- Official output retained: `{record['official_output_retained']}`\n")
        handle.write(f"- Official output removed: `{record['official_output_removed']}`\n")
        handle.write(f"- Timeline: `{record['timeline_md']}`\n")
        handle.write(f"- Candidates: `{record['candidate_count']}`\n")
        handle.write(f"- Promoted: `{record['promoted_count'] if record['promoted_count'] is not None else ''}`\n")
        if record["failures"]:
            handle.write(f"- Failures: `{'; '.join(record['failures'])}`\n")
        if record["warnings"]:
            handle.write(f"- Warnings: `{'; '.join(record['warnings'])}`\n")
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
        "rw_clustered_replication_plan": (
            "rapidwright.clustered_replication.plan.end",
            lambda event: True,
        ),
        "rw_clustered_replication_apply": (
            "rapidwright.clustered_replication.apply.end",
            lambda event: True,
        ),
        "recipe_execution": ("recipe.execute.end", lambda event: True),
        "candidate_save": ("candidate.saved", lambda event: True),
        "equivalence_current_edif": ("equivalence.logical_edif.current_export", lambda event: True),
        "equivalence_path_edif": ("equivalence.logical_edif.path_export", lambda event: True),
        "artifact_writes": ("candidate.artifact.write", lambda event: True),
        "recipe_provenance_writes": ("recipe.provenance.written", lambda event: True),
        "replication_certificate_writes": (
            "replication.certificate.written",
            lambda event: True,
        ),
        "controller_total": ("controller.phase6.end", lambda event: True),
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
    print(f"Timeline: {record['timeline_md']}")
    if record["failures"]:
        print(f"Failures: {'; '.join(record['failures'])}")
    if record["warnings"]:
        print(f"Warnings: {'; '.join(record['warnings'])}")


def print_summary_table(rows: list[dict[str, Any]]) -> None:
    headers = ("Benchmark", "Scenario", "Status", "Elapsed(s)", "Candidates", "Promoted", "Opens", "RWReloads", "Error")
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
        "replication_type",
        "plan_digest",
        "scope_digest",
        "certificate_digest",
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
        return "Phase 6 scenario completed with safety and lifecycle evidence intact."
    if classification.status == "skipped_no_scope":
        return "Selective reroute did not find a bounded safe scope on this DCP; no unsafe mutation was accepted."
    return "Phase 6 scenario failed one or more safety, artifact, equivalence, or lifecycle checks."


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


if __name__ == "__main__":
    raise SystemExit(main())
