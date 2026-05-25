from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
import time
from typing import Any

from fpl26_agent.controller import (
    NO_EXECUTABLE_ACTION,
    run_phase7_control_loop,
)
from fpl26_agent.policy.action_catalog import (
    P4_VALIDATION_NOOP,
    ActionCatalogEntry,
    build_action_catalog,
    entry_by_id,
)


SessionFactory = Callable[[], object]
CandidateStoreFactory = Callable[..., object]


@dataclass(frozen=True)
class BenchmarkRunRequest:
    input_dcp: Path
    output_dcp: Path
    config: Any
    run_id: str
    benchmark_id: str
    scenario_id: str
    action_id: str | None
    max_iterations: int
    vivado_session_factory: SessionFactory
    rw_worker_factory: SessionFactory
    candidate_store_factory: CandidateStoreFactory


@dataclass(frozen=True)
class IterationRecord:
    iteration: int
    action_id: str
    outcome: str | None
    promoted: bool
    rejection_reason: str | None = None

    def to_json_dict(self) -> dict[str, Any]:
        return json_ready(
            {
                "iteration": self.iteration,
                "action_id": self.action_id,
                "outcome": self.outcome,
                "promoted": self.promoted,
                "rejection_reason": self.rejection_reason,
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

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "promoted_count": self.promoted_count,
            "rejected_count": self.rejected_count,
            "promoted_candidate_ids": list(self.promoted_candidate_ids),
        }


@dataclass(frozen=True)
class ToolCallSummary:
    counts: Mapping[str, Any] = field(default_factory=dict)

    def to_json_dict(self) -> dict[str, Any]:
        return json_ready(dict(self.counts))


@dataclass(frozen=True)
class RunSummary:
    run_id: str
    benchmark_id: str
    scenario_id: str
    action_id: str | None
    input_dcp: Path
    official_output: Path
    status: str
    stop_reason: str | None
    duration_sec: float | None
    baseline_metrics: Mapping[str, Any] | None
    current_metrics: Mapping[str, Any] | None
    final_metrics: Mapping[str, Any] | None
    baseline_candidate: Mapping[str, Any] | None
    feature_snapshot: Mapping[str, Any] | None
    admissions: tuple[Mapping[str, Any], ...]
    ranked_actions: tuple[Mapping[str, Any], ...]
    candidate_records: tuple[Mapping[str, Any], ...]
    iterations: tuple[IterationRecord, ...]
    action_attempts: tuple[ActionAttemptRecord, ...]
    promotion: PromotionSummary
    tool_calls: ToolCallSummary
    artifacts: Mapping[str, Any]
    action_catalog: tuple[Mapping[str, Any], ...]
    catalog_mode: str
    compatibility_notes: tuple[str, ...] = ()

    @property
    def promoted_count(self) -> int:
        return self.promotion.promoted_count

    @property
    def rejected_count(self) -> int:
        return self.promotion.rejected_count

    @property
    def candidate_count(self) -> int:
        return len(self.candidate_records)

    def to_json_dict(self) -> dict[str, Any]:
        return json_ready(
            {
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
                "action_attempts": [attempt.to_json_dict() for attempt in self.action_attempts],
                "promotion": self.promotion.to_json_dict(),
                "tool_calls": self.tool_calls.to_json_dict(),
                "artifacts": dict(self.artifacts),
                "action_catalog": list(self.action_catalog),
                "catalog_mode": self.catalog_mode,
                "compatibility_notes": list(self.compatibility_notes),
            }
        )


def run_compatible_control_loop(request: BenchmarkRunRequest) -> RunSummary:
    action_catalog = compatible_action_catalog(request.action_id)
    started = time.perf_counter()
    legacy_result = run_phase7_control_loop(
        input_dcp=request.input_dcp,
        output_dcp=request.output_dcp,
        contest_clock=request.config.contest_clock,
        config=request.config,
        run_id=request.run_id,
        max_iterations=request.max_iterations,
        vivado_session_factory=request.vivado_session_factory,
        rw_worker_factory=request.rw_worker_factory,
        candidate_store_factory=request.candidate_store_factory,
        action_catalog=action_catalog,
    )
    return normalize_legacy_result(
        legacy_result,
        request=request,
        action_catalog=action_catalog,
        duration_sec=time.perf_counter() - started,
    )


def normalize_legacy_result(
    legacy_result: Any,
    *,
    request: BenchmarkRunRequest,
    action_catalog: Iterable[Any] | None = None,
    duration_sec: float | None = None,
) -> RunSummary:
    candidate_records = tuple(_to_dict(candidate) for candidate in getattr(legacy_result, "candidate_results", ()))
    action_attempts = tuple(_action_attempt_from_candidate(record) for record in candidate_records)
    iterations = tuple(_iteration_from_candidate(record) for record in candidate_records)
    promoted_candidate_ids = tuple(
        str(record.get("candidate_id"))
        for record in candidate_records
        if record.get("promoted") is True
    )
    rejected_count = len(
        [
            record
            for record in candidate_records
            if str(record.get("outcome") or "").upper() == "REJECTED"
        ]
    )
    baseline = getattr(legacy_result, "baseline", None)
    return RunSummary(
        run_id=request.run_id,
        benchmark_id=request.benchmark_id,
        scenario_id=request.scenario_id,
        action_id=request.action_id,
        input_dcp=request.input_dcp,
        official_output=Path(getattr(legacy_result, "official_output", request.output_dcp)),
        status="completed",
        stop_reason=getattr(legacy_result, "stop_reason", None),
        duration_sec=duration_sec,
        baseline_metrics=_contest_metrics_to_dict(getattr(baseline, "contest_metrics", None)),
        current_metrics=_contest_metrics_to_dict(_safe_getattr(legacy_result, "current_best_metrics")),
        final_metrics=_contest_metrics_to_dict(_safe_getattr(legacy_result, "current_best_metrics")),
        baseline_candidate=_to_dict(_safe_call(getattr(baseline, "to_candidate_result", None))),
        feature_snapshot=_to_dict(getattr(baseline, "feature_snapshot", None)),
        admissions=tuple(_normalize_policy_record(admission) for admission in getattr(legacy_result, "admissions", ())),
        ranked_actions=tuple(_normalize_policy_record(action) for action in getattr(legacy_result, "ranked_actions", ())),
        candidate_records=candidate_records,
        iterations=iterations,
        action_attempts=action_attempts,
        promotion=PromotionSummary(
            promoted_count=int(getattr(legacy_result, "promoted_count", len(promoted_candidate_ids))),
            rejected_count=rejected_count,
            promoted_candidate_ids=promoted_candidate_ids,
        ),
        tool_calls=ToolCallSummary(),
        artifacts=_legacy_artifacts(legacy_result),
        action_catalog=tuple(_normalize_policy_record(entry) for entry in tuple(action_catalog or ())),
        catalog_mode=catalog_mode_for_action(request.action_id),
        compatibility_notes=("legacy_phase7_controller_adapter",),
    )


def compatible_action_catalog(action_id: str | None) -> tuple[ActionCatalogEntry, ...] | None:
    if action_id is None:
        return tuple(
            entry
            for entry in build_action_catalog()
            if entry.action_id != P4_VALIDATION_NOOP
        )
    catalog = build_action_catalog()
    return (entry_by_id(catalog, action_id),)


def catalog_mode_for_action(action_id: str | None) -> str:
    if action_id is None:
        return "current_policy_catalog"
    return "forced_single_action"


def _legacy_artifacts(legacy_result: Any) -> dict[str, Any]:
    run_artifact_dir_value = getattr(legacy_result, "run_artifact_dir", None)
    equivalence_artifact_dir_value = getattr(legacy_result, "equivalence_artifact_dir", None)
    run_artifact_dir = Path(run_artifact_dir_value) if run_artifact_dir_value is not None else None
    equivalence_artifact_dir = (
        Path(equivalence_artifact_dir_value)
        if equivalence_artifact_dir_value is not None
        else None
    )
    candidate_artifacts = () if run_artifact_dir is None else tuple(sorted(run_artifact_dir.glob("*.candidate.json")))
    recipe_artifacts = () if run_artifact_dir is None else tuple(sorted(run_artifact_dir.glob("*.recipe_provenance*.json")))
    movement_proof_artifacts = () if run_artifact_dir is None else tuple(sorted(run_artifact_dir.glob("*.movement_proof*.json")))
    equivalence_artifacts = (
        ()
        if equivalence_artifact_dir is None
        else tuple(sorted(equivalence_artifact_dir.glob("*.equivalence.json")))
    )
    regression_log_path = None if run_artifact_dir is None else run_artifact_dir / "regressions.jsonl"
    return {
        "run_artifact_dir": run_artifact_dir,
        "equivalence_artifact_dir": equivalence_artifact_dir,
        "candidate_artifact_paths": candidate_artifacts,
        "recipe_provenance_artifact_paths": recipe_artifacts,
        "movement_proof_artifact_paths": movement_proof_artifacts,
        "equivalence_artifact_paths": equivalence_artifacts,
        "regression_log_path": regression_log_path,
        "regression_log_exists": False if regression_log_path is None else regression_log_path.is_file(),
    }


def _action_attempt_from_candidate(record: Mapping[str, Any]) -> ActionAttemptRecord:
    return ActionAttemptRecord(
        candidate_id=str(record.get("candidate_id") or ""),
        iteration=int(record.get("iteration") or 0),
        action_id=str(record.get("action_id") or ""),
        action_params=record.get("action_params") if isinstance(record.get("action_params"), Mapping) else {},
        outcome=None if record.get("outcome") is None else str(record.get("outcome")),
        promoted=bool(record.get("promoted")),
        rejection_reason=None if record.get("rejection_reason") is None else str(record.get("rejection_reason")),
    )


def _iteration_from_candidate(record: Mapping[str, Any]) -> IterationRecord:
    return IterationRecord(
        iteration=int(record.get("iteration") or 0),
        action_id=str(record.get("action_id") or ""),
        outcome=None if record.get("outcome") is None else str(record.get("outcome")),
        promoted=bool(record.get("promoted")),
        rejection_reason=None if record.get("rejection_reason") is None else str(record.get("rejection_reason")),
    )


def _contest_metrics_to_dict(metrics: Any) -> dict[str, Any] | None:
    if metrics is None:
        return None
    if hasattr(metrics, "to_dict"):
        return dict(metrics.to_dict())
    return {
        "clock_name": getattr(metrics, "clock_name", None),
        "period_ns": getattr(metrics, "period_ns", None),
        "wns_ns": getattr(metrics, "wns_ns", None),
        "fmax_mhz": getattr(metrics, "fmax_mhz", None),
        "path_group": getattr(metrics, "path_group", None),
    }


def _safe_call(func: Any) -> Any:
    if func is None:
        return None
    return func()


def _safe_getattr(obj: Any, name: str) -> Any:
    try:
        return getattr(obj, name)
    except Exception:
        return None


def _to_dict(value: Any) -> dict[str, Any]:
    if value is None:
        return {}
    if hasattr(value, "to_dict"):
        converted = value.to_dict()
        return dict(converted) if isinstance(converted, Mapping) else {"value": converted}
    if isinstance(value, Mapping):
        return dict(value)
    return {"value": str(value)}


def _normalize_policy_record(value: Any) -> dict[str, Any]:
    record = _to_dict(value)
    if "required_equivalence_mode" in record and "equivalence_mode" not in record:
        record["equivalence_mode"] = record.pop("required_equivalence_mode")
    else:
        record.pop("required_equivalence_mode", None)
    record.pop("implementation_phase", None)
    record.pop("implementation_status", None)
    record.pop("scaffold_only", None)
    return record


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
