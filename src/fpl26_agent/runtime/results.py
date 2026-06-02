from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fpl26_agent.runtime.context import RunIdentity
from fpl26_agent.runtime.measurement import CurrentMeasurement


@dataclass(frozen=True)
class RuntimeArtifactIndex:
    summary_json: Path | None = None
    summary_md: Path | None = None
    timeline_jsonl: Path | None = None
    candidates_jsonl: Path | None = None
    metrics_before_json: Path | None = None
    metrics_after_json: Path | None = None
    planner_trace_jsonl: Path | None = None
    tool_calls_json: Path | None = None

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "summary_json": _optional_path(self.summary_json),
            "summary_md": _optional_path(self.summary_md),
            "timeline_jsonl": _optional_path(self.timeline_jsonl),
            "candidates_jsonl": _optional_path(self.candidates_jsonl),
            "metrics_before_json": _optional_path(self.metrics_before_json),
            "metrics_after_json": _optional_path(self.metrics_after_json),
            "planner_trace_jsonl": _optional_path(self.planner_trace_jsonl),
            "tool_calls_json": _optional_path(self.tool_calls_json),
        }


@dataclass(frozen=True)
class RuntimeIteration:
    iteration_index: int
    action_id: str = ""
    outcome: str | None = None
    promoted: bool = False
    rejection_reason: str | None = None
    measurement_before: CurrentMeasurement | Mapping[str, Any] | None = None
    planned_action: Any | Mapping[str, Any] | None = None
    candidate_result: Any | Mapping[str, Any] | None = None
    stop_reason: str | None = None

    @property
    def iteration(self) -> int:
        return self.iteration_index

    def to_json_dict(self) -> dict[str, Any]:
        return json_ready(
            {
                "iteration": self.iteration_index,
                "iteration_index": self.iteration_index,
                "action_id": self.action_id,
                "outcome": self.outcome,
                "promoted": self.promoted,
                "rejection_reason": self.rejection_reason,
                "measurement_before": _measurement_summary(self.measurement_before),
                "planned_action": self.planned_action,
                "candidate_result": self.candidate_result,
                "stop_reason": self.stop_reason,
            }
        )


@dataclass(frozen=True)
class ActionAttemptRecord:
    candidate_id: str
    iteration: int
    action_id: str
    action_params: Mapping[str, Any]
    outcome: str | None
    promoted: bool
    rejection_reason: str | None = None

    def to_json_dict(self) -> dict[str, Any]:
        return json_ready(
            {
                "candidate_id": self.candidate_id,
                "iteration": self.iteration,
                "action_id": self.action_id,
                "action_params": dict(self.action_params),
                "outcome": self.outcome,
                "promoted": self.promoted,
                "rejection_reason": self.rejection_reason,
            }
        )


@dataclass(frozen=True)
class PromotionSummary:
    promoted_count: int
    rejected_count: int
    promoted_candidate_ids: tuple[str, ...] = ()
    accepted_neutral_count: int = 0
    accepted_neutral_candidate_ids: tuple[str, ...] = ()

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "promoted_count": self.promoted_count,
            "rejected_count": self.rejected_count,
            "promoted_candidate_ids": list(self.promoted_candidate_ids),
            "accepted_neutral_count": self.accepted_neutral_count,
            "accepted_neutral_candidate_ids": list(
                self.accepted_neutral_candidate_ids
            ),
        }


@dataclass(frozen=True)
class ToolCallSummary:
    counts: Mapping[str, Any] = field(default_factory=dict)

    def to_json_dict(self) -> dict[str, Any]:
        return json_ready(dict(self.counts))


@dataclass(frozen=True)
class RuntimeRunResult:
    identity: RunIdentity
    official_output: Path
    status: str
    stop_reason: str | None
    iterations: tuple[RuntimeIteration, ...]
    promotion: PromotionSummary
    artifacts: Mapping[str, Any]
    input_dcp: Path | None = None
    action_id: str | None = None
    duration_sec: float | None = None
    baseline_metrics: Mapping[str, Any] | None = None
    current_metrics: Mapping[str, Any] | None = None
    final_metrics: Mapping[str, Any] | None = None
    baseline_candidate: Mapping[str, Any] | None = None
    feature_snapshot: Mapping[str, Any] | None = None
    admissions: tuple[Mapping[str, Any], ...] = ()
    ranked_actions: tuple[Mapping[str, Any], ...] = ()
    candidate_records: tuple[Mapping[str, Any], ...] = ()
    action_attempts: tuple[ActionAttemptRecord, ...] = ()
    tool_calls: ToolCallSummary = field(default_factory=ToolCallSummary)
    action_catalog: tuple[Mapping[str, Any], ...] = ()
    catalog_mode: str = ""
    compatibility_notes: tuple[str, ...] = ()
    final_measurement: CurrentMeasurement | Mapping[str, Any] | None = None
    artifact_index: RuntimeArtifactIndex | None = None
    raw_legacy_result: Any | None = None

    @property
    def run_id(self) -> str:
        return self.identity.run_id

    @property
    def benchmark_id(self) -> str | None:
        return self.identity.benchmark_id

    @property
    def scenario_id(self) -> str | None:
        return self.identity.scenario_id

    @property
    def promoted_count(self) -> int:
        return self.promotion.promoted_count

    @property
    def rejected_count(self) -> int:
        return self.promotion.rejected_count

    @property
    def accepted_neutral_count(self) -> int:
        return self.promotion.accepted_neutral_count

    @property
    def candidate_count(self) -> int:
        return len(self.candidate_records)

    def to_json_dict(self) -> dict[str, Any]:
        return json_ready(
            {
                "identity": self.identity.to_json_dict(),
                "run_id": self.run_id,
                "benchmark_id": self.benchmark_id,
                "scenario_id": self.scenario_id,
                "action_id": self.action_id,
                "input_dcp": self.input_dcp,
                "official_output": self.official_output,
                "status": self.status,
                "stop_reason": self.stop_reason,
                "duration_sec": self.duration_sec,
                "baseline_metrics": self.baseline_metrics,
                "current_metrics": self.current_metrics,
                "final_metrics": self.final_metrics,
                "baseline_candidate": self.baseline_candidate,
                "feature_snapshot": self.feature_snapshot,
                "admissions": list(self.admissions),
                "ranked_actions": list(self.ranked_actions),
                "candidate_records": list(self.candidate_records),
                "iterations": [iteration.to_json_dict() for iteration in self.iterations],
                "action_attempts": [
                    attempt.to_json_dict() for attempt in self.action_attempts
                ],
                "promotion": self.promotion.to_json_dict(),
                "promoted_count": self.promoted_count,
                "rejected_count": self.rejected_count,
                "accepted_neutral_count": self.accepted_neutral_count,
                "tool_calls": self.tool_calls.to_json_dict(),
                "artifacts": dict(self.artifacts),
                "artifact_index": (
                    None if self.artifact_index is None else self.artifact_index.to_json_dict()
                ),
                "action_catalog": list(self.action_catalog),
                "catalog_mode": self.catalog_mode,
                "compatibility_notes": list(self.compatibility_notes),
                "final_measurement": _measurement_summary(self.final_measurement),
                "raw_legacy_result_available": self.raw_legacy_result is not None,
            }
        )


def _optional_path(path: Path | None) -> str | None:
    return None if path is None else str(path)


def _measurement_summary(value: CurrentMeasurement | Mapping[str, Any] | None) -> Any:
    if value is None:
        return None
    if isinstance(value, Mapping):
        return dict(value)
    return {
        "benchmark_id": value.benchmark_id,
        "contest_clock": value.contest_clock,
        "checkpoint_identity": value.checkpoint_identity.to_dict(),
        "metrics": _contest_metrics_summary(value.metrics),
        "fast_gate_ok": value.fast_gate.ok,
        "critical_path_count": len(value.critical_paths),
        "feature_snapshot": value.feature_snapshot.to_dict(),
    }


def _contest_metrics_summary(metrics: Any) -> dict[str, Any]:
    if hasattr(metrics, "to_dict"):
        return dict(metrics.to_dict())
    return {
        "clock_name": getattr(metrics, "clock_name", None),
        "period_ns": getattr(metrics, "period_ns", None),
        "wns_ns": getattr(metrics, "wns_ns", None),
        "fmax_mhz": getattr(metrics, "fmax_mhz", None),
        "path_group": getattr(metrics, "path_group", None),
    }


def json_ready(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, Mapping):
        return {str(key): json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_ready(item) for item in value]
    if hasattr(value, "to_json_dict"):
        return value.to_json_dict()
    if hasattr(value, "to_dict"):
        return value.to_dict()
    return value
