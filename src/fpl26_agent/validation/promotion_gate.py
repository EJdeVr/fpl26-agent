from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Protocol

from fpl26_agent.history.candidate_store import CandidateStore
from fpl26_agent.history.regression_log import RegressionLog
from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.metrics.promotion_metrics import compare_promotion_metrics
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.types import (
    CandidateOutcome,
    CandidateResult,
    EquivalenceMode,
    EquivalenceOutcome,
    EquivalenceResult,
)
from fpl26_agent.validation.checkpoint_manager import CheckpointManager
from fpl26_agent.validation.equivalence import evaluate_equivalence
from fpl26_agent.validation.fast_gate import evaluate_fast_gate


EQUIVALENCE_FAILED = "equivalence_failed"
EQUIVALENCE_ARTIFACT_MISSING = "equivalence_artifact_missing"
PROMOTION_FAILED = "promotion_failed"


class PromotionVivadoSession(Protocol):
    def open_checkpoint(self, dcp_path: str | Path) -> object:
        ...

    def run_fast_gate(self) -> FastGateResult:
        ...

    def query_contest_clock(self, clock_name: str) -> ContestClockMetrics:
        ...

    def write_logical_edif(
        self,
        checkpoint_path: str | Path,
        edif_path: str | Path,
    ) -> object:
        ...


@dataclass(frozen=True)
class PromotionGateRequest:
    candidate_id: str
    iteration: int
    action_id: str
    action_params: Mapping[str, Any]
    equivalence_mode: EquivalenceMode
    contest_clock: str
    current_best_checkpoint: Path
    current_best_metrics: ContestClockMetrics
    scratch_checkpoint: Path
    equivalence_artifact_dir: Path


@dataclass(frozen=True)
class PromotionGateResult:
    candidate_result: CandidateResult
    equivalence_result: EquivalenceResult | None = None


def run_promotion_gate(
    *,
    request: PromotionGateRequest,
    vivado_session: PromotionVivadoSession,
    checkpoint_manager: CheckpointManager,
    rw_worker=None,
    candidate_store: CandidateStore | None = None,
    regression_log: RegressionLog | None = None,
) -> PromotionGateResult:
    """Validate and either promote or roll back a scratch candidate."""

    scratch = Path(request.scratch_checkpoint).resolve()
    best = Path(request.current_best_checkpoint).resolve()
    official = checkpoint_manager.official_output

    vivado_session.open_checkpoint(scratch)

    fast_decision = evaluate_fast_gate(vivado_session)
    if not fast_decision.ok:
        rollback_source = _rollback(checkpoint_manager, vivado_session, rw_worker)
        result = _candidate_result(
            request=request,
            checkpoint_path=scratch,
            official_output=official,
            contest_after=request.current_best_metrics,
            delta_fmax_mhz=0.0,
            delta_wns_ns=0.0,
            fast_gate=fast_decision.fast_gate,
            outcome=CandidateOutcome.REJECTED,
            promoted=False,
            rejection_reason=fast_decision.rejection_reason,
            rollback_source=rollback_source,
            equivalence_result=None,
        )
        _persist(result, candidate_store, regression_log)
        return PromotionGateResult(candidate_result=result)

    try:
        contest_after = vivado_session.query_contest_clock(request.contest_clock)
        metric_delta = compare_promotion_metrics(
            contest_before=request.current_best_metrics,
            contest_after=contest_after,
        )
    except Exception:
        rollback_source = _rollback(checkpoint_manager, vivado_session, rw_worker)
        result = _candidate_result(
            request=request,
            checkpoint_path=scratch,
            official_output=official,
            contest_after=request.current_best_metrics,
            delta_fmax_mhz=0.0,
            delta_wns_ns=0.0,
            fast_gate=fast_decision.fast_gate,
            outcome=CandidateOutcome.REJECTED,
            promoted=False,
            rejection_reason=fast_decision.rejection_reason or "contest_clock_query_failed",
            rollback_source=rollback_source,
            equivalence_result=None,
        )
        _persist(result, candidate_store, regression_log)
        return PromotionGateResult(candidate_result=result)

    if not metric_delta.improved:
        rollback_source = _rollback(checkpoint_manager, vivado_session, rw_worker)
        result = _candidate_result(
            request=request,
            checkpoint_path=scratch,
            official_output=official,
            contest_after=contest_after,
            delta_fmax_mhz=metric_delta.delta_fmax_mhz,
            delta_wns_ns=metric_delta.delta_wns_ns,
            fast_gate=fast_decision.fast_gate,
            outcome=CandidateOutcome.REJECTED,
            promoted=False,
            rejection_reason=metric_delta.rejection_reason,
            rollback_source=rollback_source,
            equivalence_result=None,
        )
        _persist(result, candidate_store, regression_log)
        return PromotionGateResult(candidate_result=result)

    equivalence_result = evaluate_equivalence(
        mode=request.equivalence_mode,
        candidate_id=request.candidate_id,
        iteration=request.iteration,
        action_id=request.action_id,
        artifact_dir=request.equivalence_artifact_dir,
        before_checkpoint=best,
        after_checkpoint=scratch,
        vivado_session=vivado_session,
    )
    if candidate_store is not None:
        candidate_store.write_equivalence_result(equivalence_result)

    equivalence_rejection = _equivalence_rejection_reason(equivalence_result)
    if equivalence_rejection is not None:
        rollback_source = _rollback(checkpoint_manager, vivado_session, rw_worker)
        result = _candidate_result(
            request=request,
            checkpoint_path=scratch,
            official_output=official,
            contest_after=contest_after,
            delta_fmax_mhz=metric_delta.delta_fmax_mhz,
            delta_wns_ns=metric_delta.delta_wns_ns,
            fast_gate=fast_decision.fast_gate,
            outcome=CandidateOutcome.REJECTED,
            promoted=False,
            rejection_reason=equivalence_rejection,
            rollback_source=rollback_source,
            equivalence_result=equivalence_result,
        )
        _persist(result, candidate_store, regression_log)
        return PromotionGateResult(
            candidate_result=result,
            equivalence_result=equivalence_result,
        )

    try:
        checkpoint_manager.promote(scratch, vivado_session, rw_worker)
    except Exception:
        rollback_source = _rollback(checkpoint_manager, vivado_session, rw_worker)
        result = _candidate_result(
            request=request,
            checkpoint_path=scratch,
            official_output=official,
            contest_after=contest_after,
            delta_fmax_mhz=metric_delta.delta_fmax_mhz,
            delta_wns_ns=metric_delta.delta_wns_ns,
            fast_gate=fast_decision.fast_gate,
            outcome=CandidateOutcome.REJECTED,
            promoted=False,
            rejection_reason=PROMOTION_FAILED,
            rollback_source=rollback_source,
            equivalence_result=equivalence_result,
        )
        _persist(result, candidate_store, regression_log)
        return PromotionGateResult(
            candidate_result=result,
            equivalence_result=equivalence_result,
        )

    result = _candidate_result(
        request=request,
        checkpoint_path=scratch,
        official_output=official,
        contest_after=contest_after,
        delta_fmax_mhz=metric_delta.delta_fmax_mhz,
        delta_wns_ns=metric_delta.delta_wns_ns,
        fast_gate=fast_decision.fast_gate,
        outcome=CandidateOutcome.PROMOTED,
        promoted=True,
        rejection_reason=None,
        rollback_source=None,
        equivalence_result=equivalence_result,
    )
    _persist(result, candidate_store, regression_log)
    return PromotionGateResult(candidate_result=result, equivalence_result=equivalence_result)


def _candidate_result(
    *,
    request: PromotionGateRequest,
    checkpoint_path: Path,
    official_output: Path,
    contest_after: ContestClockMetrics,
    delta_fmax_mhz: float,
    delta_wns_ns: float,
    fast_gate: FastGateResult,
    outcome: CandidateOutcome,
    promoted: bool,
    rejection_reason: str | None,
    rollback_source: str | None,
    equivalence_result: EquivalenceResult | None,
) -> CandidateResult:
    return CandidateResult(
        candidate_id=request.candidate_id,
        iteration=request.iteration,
        action_id=request.action_id,
        action_params=dict(request.action_params),
        checkpoint_path=checkpoint_path,
        scratch_dcp=request.scratch_checkpoint,
        official_output=official_output,
        contest_before=request.current_best_metrics,
        contest_after=contest_after,
        delta_fmax_mhz=delta_fmax_mhz,
        delta_wns_ns=delta_wns_ns,
        fast_gate=fast_gate,
        outcome=outcome,
        promoted=promoted,
        rejection_reason=rejection_reason,
        rollback_source=rollback_source,
        equivalence_required=request.equivalence_mode != EquivalenceMode.NOT_RUN,
        equivalence_mode=request.equivalence_mode,
        equivalence_ok=None if equivalence_result is None else equivalence_result.ok,
        equivalence_outcome=(
            EquivalenceOutcome.NOT_RUN
            if equivalence_result is None
            else equivalence_result.outcome
        ),
        equivalence_artifact_path=(
            None if equivalence_result is None else equivalence_result.artifact_path
        ),
    )


def _equivalence_rejection_reason(result: EquivalenceResult) -> str | None:
    if result.required and result.artifact_path is None:
        return EQUIVALENCE_ARTIFACT_MISSING
    if result.required and result.artifact_path is not None and not result.artifact_path.exists():
        return EQUIVALENCE_ARTIFACT_MISSING
    if result.ok is not True:
        return EQUIVALENCE_FAILED
    return None


def _rollback(
    checkpoint_manager: CheckpointManager,
    vivado_session: PromotionVivadoSession,
    rw_worker,
) -> str:
    provenance = checkpoint_manager.rollback(vivado_session, rw_worker)
    return str(provenance.official_output)


def _persist(
    result: CandidateResult,
    candidate_store: CandidateStore | None,
    regression_log: RegressionLog | None,
) -> None:
    if candidate_store is not None:
        candidate_store.write_candidate(result)
    if regression_log is not None and result.outcome != CandidateOutcome.PROMOTED:
        regression_log.append_candidate(result)
