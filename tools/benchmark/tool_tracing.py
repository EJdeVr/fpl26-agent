from __future__ import annotations

import json
import shutil
import time
import traceback
from pathlib import Path
from typing import Any, Iterable, Mapping

from fpl26_agent.diagnostics.policy import RunDiagnosticsPolicy
from fpl26_agent.sessions.rw_worker_client import RwWorkerClient
from fpl26_agent.sessions.vivado_session import VivadoSession
from fpl26_agent.utils.json_io import write_json_atomic
from fpl26_agent.validation.checkpoint_manager import fingerprint_checkpoint

try:
    from .paths import filesystem_safe_id
except ImportError:  # pragma: no cover - direct script loading path
    from paths import filesystem_safe_id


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
        diagnostics_policy: RunDiagnosticsPolicy | None = None,
    ) -> None:
        self._inner = inner
        self._timeline = timeline
        self._diagnostics_policy = diagnostics_policy or RunDiagnosticsPolicy.from_profile("benchmark")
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
        details = {
            "clock_name": clock_name,
            "requested_path_count": max_paths,
            "returned_path_count": len(paths),
            "critical_path_diversity": evidence_to_dict(diversity_evidence),
            "critical_path_summary": [critical_path_summary(path) for path in paths[:5]],
        }
        if artifact is None:
            details["critical_paths_artifact"] = {
                "omitted_by_diagnostics_policy": True
            }
        else:
            details["critical_paths_artifact"] = str(artifact)
        self._timeline.event(
            "vivado.critical_paths",
            duration_sec=time.perf_counter() - started,
            details=details,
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
        details = {
            "contest_clock": contest_to_dict(metrics),
            "requested_path_count": max_paths,
            "returned_path_count": len(paths),
            "critical_path_diversity": evidence_to_dict(diversity_evidence),
            "critical_path_summary": [critical_path_summary(path) for path in paths[:5]],
        }
        if artifact is None:
            details["critical_paths_artifact"] = {
                "omitted_by_diagnostics_policy": True
            }
        else:
            details["critical_paths_artifact"] = str(artifact)
        self._timeline.event(
            "vivado.contest_clock_and_critical_paths",
            duration_sec=time.perf_counter() - started,
            details=details,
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

    def run_physopt_design(
        self,
        *,
        preset_name: str,
        physopt_directive: str,
        physopt_mode: str,
        physopt_options,
        path_group_names,
        target_candidate_group_ids,
        group_path_commands,
        cleanup_group_path_commands,
        temporary_timing_constraint,
        report_dir,
        timeout_sec: int,
    ) -> object:
        started = time.perf_counter()
        call = {
            "preset_name": preset_name,
            "physopt_directive": physopt_directive,
            "physopt_mode": physopt_mode,
            "physopt_options": list(physopt_options),
            "path_group_names": list(path_group_names),
            "target_candidate_group_ids": list(target_candidate_group_ids),
            "temporary_timing_constraint": json_ready(temporary_timing_constraint),
            "timeout_sec": timeout_sec,
            "status": "started",
        }
        self.physopt_calls.append(call)
        self._timeline.event("recipe.execute.start", details={"recipe_family": "physopt", **call})
        try:
            result = self._inner.run_physopt_design(
                preset_name=preset_name,
                physopt_directive=physopt_directive,
                physopt_mode=physopt_mode,
                physopt_options=physopt_options,
                path_group_names=path_group_names,
                target_candidate_group_ids=target_candidate_group_ids,
                group_path_commands=group_path_commands,
                cleanup_group_path_commands=cleanup_group_path_commands,
                temporary_timing_constraint=temporary_timing_constraint,
                report_dir=report_dir,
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
        call["temporary_timing_constraint_result"] = getattr(
            result,
            "temporary_timing_constraint",
            None,
        )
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

    def run_physopt_directive_design(
        self,
        *,
        preset_name: str,
        directive: str,
        temporary_timing_constraint,
        report_dir,
        timeout_sec: int,
    ) -> object:
        started = time.perf_counter()
        call = {
            "preset_name": preset_name,
            "physopt_directive": directive,
            "physopt_mode": "directive",
            "physopt_options": ["-directive", directive],
            "path_group_names": [],
            "target_candidate_group_ids": [],
            "temporary_timing_constraint": json_ready(temporary_timing_constraint),
            "timeout_sec": timeout_sec,
            "status": "started",
        }
        self.physopt_calls.append(call)
        self._timeline.event("recipe.execute.start", details={"recipe_family": "physopt", **call})
        try:
            result = self._inner.run_physopt_directive_design(
                preset_name=preset_name,
                directive=directive,
                temporary_timing_constraint=temporary_timing_constraint,
                report_dir=report_dir,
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
        call["temporary_timing_constraint_result"] = getattr(
            result,
            "temporary_timing_constraint",
            None,
        )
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

    def _critical_paths_artifact(self, paths: Iterable[Any], diversity_evidence: Any = None) -> Path | None:
        if not self._diagnostics_policy.benchmark.include_per_call_artifacts:
            return None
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
        diagnostics_policy: RunDiagnosticsPolicy | None = None,
    ) -> None:
        self._inner = inner
        self._timeline = timeline
        self._diagnostics_policy = diagnostics_policy or RunDiagnosticsPolicy.from_profile("benchmark")
        self._failure_dcp_preserver = failure_dcp_preserver or FailureDcpPreserver(
            root=None,
            timeline=timeline,
        )
        self.reload_paths: list[Path] = []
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
        if artifact is not None:
            call["result_artifact"] = str(artifact)
        details = {
            **call,
            "detour_move_plan_call_count": len(self.detour_move_plan_calls),
        }
        if _include_raw_tool_response(self._diagnostics_policy):
            details["result"] = result
        else:
            details["result_summary"] = _raw_payload_omitted_summary(result)
        self._timeline.event(
            "rapidwright.detour_move.plan.end",
            duration_sec=call["duration_sec"],
            details=details,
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
        if artifact is not None:
            call["result_artifact"] = str(artifact)
        details = {
            **call,
            "detour_move_apply_call_count": len(self.detour_move_apply_calls),
        }
        if _include_raw_tool_response(self._diagnostics_policy):
            details["result"] = result
        else:
            details["result_summary"] = _raw_payload_omitted_summary(result)
        self._timeline.event(
            "rapidwright.detour_move.apply.end",
            duration_sec=call["duration_sec"],
            details=details,
        )
        return response

    def _detour_move_artifact(
        self,
        kind: str,
        index: int,
        result: dict[str, Any],
    ) -> Path | None:
        if not self._diagnostics_policy.benchmark.include_per_call_artifacts:
            return None
        artifact = self._timeline.timeline_json.parent / (
            f"rw_detour_move_{kind}_{index:04d}.json"
        )
        write_json_atomic(artifact, result)
        return artifact


def event_count_summary(
    vivado: CountingVivadoSession | None,
    rw_worker: CountingRwWorker | None,
    failure_dcp_preserver: FailureDcpPreserver | None = None,
    diagnostics_policy: RunDiagnosticsPolicy | None = None,
) -> dict[str, Any]:
    diagnostics_policy = diagnostics_policy or RunDiagnosticsPolicy.from_profile("benchmark")
    open_paths = [] if vivado is None else [str(path) for path in vivado.open_checkpoint_paths]
    save_paths = [] if vivado is None else [str(path) for path in vivado.save_checkpoint_paths]
    candidate_scratch_open_paths = sorted(set(open_paths).intersection(save_paths))
    preserved_paths = (
        failure_dcp_preserver.preserved_paths
        if failure_dcp_preserver is not None
        else ([] if vivado is None else vivado.preserved_candidate_paths)
    )
    full_detail = diagnostics_policy.benchmark.include_per_call_artifacts
    result = {
        "vivado_open_checkpoint_count": 0 if vivado is None else len(vivado.open_checkpoint_paths),
        "vivado_open_checkpoint_paths": open_paths if full_detail else [],
        "vivado_save_checkpoint_count": 0 if vivado is None else len(vivado.save_checkpoint_paths),
        "vivado_save_checkpoint_paths": save_paths if full_detail else [],
        "preserved_candidate_count": len(preserved_paths),
        "preserved_candidate_paths": [str(path) for path in preserved_paths] if full_detail else [],
        "vivado_physopt_call_count": 0 if vivado is None else len(vivado.physopt_calls),
        "vivado_physopt_calls": [] if vivado is None else (
            vivado.physopt_calls if full_detail else [_compact_tool_call(call) for call in vivado.physopt_calls]
        ),
        "vivado_route_repair_call_count": 0 if vivado is None else len(vivado.route_repair_calls),
        "vivado_route_repair_calls": [] if vivado is None else (
            vivado.route_repair_calls if full_detail else [_compact_tool_call(call) for call in vivado.route_repair_calls]
        ),
        "vivado_current_edif_export_count": 0 if vivado is None else len(vivado.current_edif_exports),
        "vivado_path_edif_export_count": 0 if vivado is None else len(vivado.path_edif_exports),
        "rw_reload_count": 0 if rw_worker is None else len(rw_worker.reload_paths),
        "rw_reload_paths": [] if rw_worker is None or not full_detail else [str(path) for path in rw_worker.reload_paths],
        "rw_selective_reroute_call_count": (
            0 if rw_worker is None else len(rw_worker.selective_reroute_calls)
        ),
        "rw_selective_reroute_calls": (
            [] if rw_worker is None else (
                rw_worker.selective_reroute_calls if full_detail else [_compact_tool_call(call) for call in rw_worker.selective_reroute_calls]
            )
        ),
        "rw_detour_move_plan_call_count": (
            0 if rw_worker is None else len(rw_worker.detour_move_plan_calls)
        ),
        "rw_detour_move_plan_calls": (
            [] if rw_worker is None else (
                rw_worker.detour_move_plan_calls if full_detail else [_compact_detour_call(call) for call in rw_worker.detour_move_plan_calls]
            )
        ),
        "rw_detour_move_apply_call_count": (
            0 if rw_worker is None else len(rw_worker.detour_move_apply_calls)
        ),
        "rw_detour_move_apply_calls": (
            [] if rw_worker is None else (
                rw_worker.detour_move_apply_calls if full_detail else [_compact_detour_call(call) for call in rw_worker.detour_move_apply_calls]
            )
        ),
        "candidate_scratch_open_paths": candidate_scratch_open_paths,
    }
    if not full_detail:
        result["per_call_details"] = "compact"
    return result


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
        "rw_selective_reroute_call_count": 0,
        "rw_selective_reroute_calls": [],
        "rw_detour_move_plan_call_count": 0,
        "rw_detour_move_plan_calls": [],
        "rw_detour_move_apply_call_count": 0,
        "rw_detour_move_apply_calls": [],
        "candidate_scratch_open_paths": [],
    }


def _include_raw_tool_response(diagnostics_policy: RunDiagnosticsPolicy) -> bool:
    return (
        diagnostics_policy.tool.include_rw_raw_responses
        or diagnostics_policy.benchmark.include_per_call_artifacts
    )


def _raw_payload_omitted_summary(payload: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "omitted_by_diagnostics_policy": True,
        "key_count": len(payload),
        "status": payload.get("status"),
        "rejection_reason": payload.get("rejection_reason"),
        "failure_reason_code": payload.get("failure_reason_code"),
    }


def _compact_tool_call(call: Mapping[str, Any]) -> dict[str, Any]:
    keep = (
        "action_id",
        "candidate_id",
        "duration_sec",
        "failure_reason_code",
        "path_group",
        "physopt_mode",
        "preset_name",
        "proof_digest",
        "rejection_reason",
        "repair_mode",
        "scope_digest",
        "status",
        "timeout_sec",
    )
    return {key: call.get(key) for key in keep if key in call}


def _compact_detour_call(call: Mapping[str, Any]) -> dict[str, Any]:
    keep = (
        "action_id",
        "candidate_id",
        "candidate_object_pool_count",
        "duration_sec",
        "failure_reason_code",
        "impacted_net_count",
        "iteration",
        "moved_cell_count",
        "movement_type",
        "placement_bucket_summary",
        "plan_digest",
        "proof_digest",
        "rejected_counts_by_reason",
        "rejection_reason",
        "repair_net_count",
        "scope_digest",
        "status",
        "target_bel",
        "target_cell",
        "target_site",
    )
    return {key: call.get(key) for key in keep if key in call}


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
