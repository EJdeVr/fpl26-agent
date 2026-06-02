from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path
import time
from typing import Any

from fpl26_agent.actions import build_default_action_registry
from fpl26_agent.diagnostics.policy import RunDiagnosticsPolicy
from fpl26_agent.planning import NullPlanner, PlannedAction, ScriptedPlanner
from fpl26_agent.runtime.context import RunContext, RunIdentity
from fpl26_agent.runtime.loop import PLANNER_NO_ACTION, run_optimizer_loop
from fpl26_agent.runtime.results import (
    ActionAttemptRecord,
    PromotionSummary,
    RuntimeIteration as IterationRecord,
    RuntimeRunResult as RunSummary,
    ToolCallSummary,
    json_ready,
)


NO_EXECUTABLE_ACTION = PLANNER_NO_ACTION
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
    max_seconds: float | None = None
    diagnostics_policy: RunDiagnosticsPolicy | None = None

    def to_run_context(self) -> RunContext:
        registry = build_default_action_registry()
        planner = (
            NullPlanner()
            if self.action_id is None
            else ScriptedPlanner(
                [
                    PlannedAction(
                        action_id=self.action_id,
                        params={},
                        rationale="benchmark compatibility action",
                        source="runtime-compat",
                    )
                ]
            )
        )
        return RunContext.from_config(
            identity=RunIdentity(
                run_id=self.run_id,
                benchmark_id=self.benchmark_id,
                scenario_id=self.scenario_id,
            ),
            config=self.config,
            input_dcp=self.input_dcp,
            official_output=self.output_dcp,
            max_iterations=self.max_iterations,
            vivado_session=self.vivado_session_factory(),
            rw_worker=self.rw_worker_factory(),
            action_registry=registry,
            planner=planner,
            diagnostics_policy=self.diagnostics_policy,
        )


def run_compatible_control_loop(request: BenchmarkRunRequest) -> RunSummary:
    started = time.perf_counter()
    runtime_context = request.to_run_context()
    result = run_optimizer_loop(
        runtime_context,
        candidate_store_factory=request.candidate_store_factory,
    )
    return replace(
        result,
        duration_sec=time.perf_counter() - started,
        compatibility_notes=("runtime_loop_compatibility_adapter",),
    )


def normalize_legacy_result(
    legacy_result: Any,
    *,
    request: BenchmarkRunRequest,
    action_catalog: Iterable[Any] | None = None,
    duration_sec: float | None = None,
    runtime_context: RunContext | None = None,
) -> RunSummary:
    candidate_records = tuple(_to_dict(candidate) for candidate in getattr(legacy_result, "candidate_results", ()))
    action_attempts = tuple(_action_attempt_from_candidate(record) for record in candidate_records)
    iterations = tuple(_iteration_from_candidate(record) for record in candidate_records)
    promoted_candidate_ids = tuple(
        str(record.get("candidate_id"))
        for record in candidate_records
        if record.get("promoted") is True
    )
    accepted_neutral_candidate_ids = tuple(
        str(record.get("candidate_id"))
        for record in candidate_records
        if str(record.get("outcome") or "").upper() == "ACCEPTED_NEUTRAL"
    )
    rejected_count = len(
        [
            record
            for record in candidate_records
            if str(record.get("outcome") or "").upper() == "REJECTED"
        ]
    )
    baseline = getattr(legacy_result, "baseline", None)
    identity = (
        runtime_context.identity
        if runtime_context is not None
        else RunIdentity(
            run_id=request.run_id,
            benchmark_id=request.benchmark_id,
            scenario_id=request.scenario_id,
        )
    )
    return RunSummary(
        identity=identity,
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
            accepted_neutral_count=len(accepted_neutral_candidate_ids),
            accepted_neutral_candidate_ids=accepted_neutral_candidate_ids,
        ),
        tool_calls=ToolCallSummary(),
        artifacts=_legacy_artifacts(legacy_result),
        action_catalog=tuple(_normalize_policy_record(entry) for entry in tuple(action_catalog or ())),
        catalog_mode=catalog_mode_for_action(request.action_id),
        compatibility_notes=_compatibility_notes(runtime_context),
        raw_legacy_result=legacy_result,
    )


def _runtime_context_for_request(request: BenchmarkRunRequest) -> RunContext | None:
    try:
        return request.to_run_context()
    except AttributeError:
        return None


def _compatibility_notes(runtime_context: RunContext | None) -> tuple[str, ...]:
    if runtime_context is None:
        return ("normalized_external_result",)
    return ("normalized_external_result", "runtime_context_available")


def compatible_action_catalog(action_id: str | None) -> tuple[dict[str, Any], ...] | None:
    registry = build_default_action_registry()
    if action_id is None:
        return tuple(spec.compact_dict() for spec in registry.all_specs())
    return (registry.get_spec(action_id).compact_dict(),)


def catalog_mode_for_action(action_id: str | None) -> str:
    if action_id is None:
        return "planner_selected"
    return "scripted_single_action"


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
        iteration_index=int(record.get("iteration") or 0),
        action_id=str(record.get("action_id") or ""),
        outcome=None if record.get("outcome") is None else str(record.get("outcome")),
        promoted=bool(record.get("promoted")),
        rejection_reason=None if record.get("rejection_reason") is None else str(record.get("rejection_reason")),
        candidate_result=dict(record),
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
    return _to_dict(value)
