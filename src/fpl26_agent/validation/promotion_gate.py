from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Protocol

from fpl26_agent.history.candidate_store import CandidateStore
from fpl26_agent.history.regression_log import RegressionLog
from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.metrics.hold_pulse import HoldPulseResult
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
from fpl26_agent.validation.checkpoint_lifecycle import CheckpointLifecycle
from fpl26_agent.validation.equivalence import (
    OfficialLogicalFingerprintCache,
    evaluate_equivalence,
)
from fpl26_agent.validation.fast_gate import (
    FastGateDecision,
    evaluate_fast_gate,
    fast_gate_rejection_reason,
)


EQUIVALENCE_FAILED = "equivalence_failed"
EQUIVALENCE_ARTIFACT_MISSING = "equivalence_artifact_missing"
PROMOTION_FAILED = "promotion_failed"
SCRATCH_OPEN_FAILED = "scratch_open_failed"
PHYSOPT_NO_DESIGN_CHANGE = "physopt_no_design_change"
PHYSOPT_NO_CHANGE_FMAX_TOLERANCE_MHZ = 1e-3


class RejectionCleanupError(RuntimeError):
    pass


class PromotionPersistenceError(RuntimeError):
    pass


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

    def write_logical_edif_current(
        self,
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
    fast_gate_evidence: FastGateResult | None = None
    certificate_path: Path | None = None
    previous_attempt_basis: Mapping[str, Any] | None = None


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
    official_fingerprint_cache: OfficialLogicalFingerprintCache | None = None,
    checkpoint_lifecycle: CheckpointLifecycle | None = None,
) -> PromotionGateResult:
    """Validate and either promote or roll back a scratch candidate."""

    scratch = Path(request.scratch_checkpoint).resolve()
    best = Path(request.current_best_checkpoint).resolve()
    official = checkpoint_manager.official_output
    lifecycle_candidate_loaded = _lifecycle_proves_loaded_candidate(
        checkpoint_lifecycle=checkpoint_lifecycle,
        candidate_id=request.candidate_id,
        scratch=scratch,
    )
    lifecycle_path_fallback = (
        checkpoint_lifecycle is not None and not lifecycle_candidate_loaded
    )

    if not lifecycle_candidate_loaded:
        try:
            vivado_session.open_checkpoint(scratch)
        except Exception as exc:
            result = _reject_after_scratch(
                request=request,
                checkpoint_manager=checkpoint_manager,
                vivado_session=vivado_session,
                rw_worker=rw_worker,
                scratch=scratch,
                official=official,
                contest_after=request.current_best_metrics,
                delta_fmax_mhz=0.0,
                delta_wns_ns=0.0,
                fast_gate=_failed_fast_gate(SCRATCH_OPEN_FAILED, exc),
                rejection_reason=SCRATCH_OPEN_FAILED,
                equivalence_result=None,
                checkpoint_lifecycle=checkpoint_lifecycle,
                use_lifecycle_cleanup=False,
            )
            _persist(
                result.candidate_result,
                result.equivalence_result,
                candidate_store,
                regression_log,
            )
            return result

    fast_decision = _fast_gate_decision(request, vivado_session)
    if not fast_decision.ok:
        result = _reject_after_scratch(
            request=request,
            checkpoint_manager=checkpoint_manager,
            vivado_session=vivado_session,
            rw_worker=rw_worker,
            scratch=scratch,
            official=official,
            contest_after=request.current_best_metrics,
            delta_fmax_mhz=0.0,
            delta_wns_ns=0.0,
            fast_gate=fast_decision.fast_gate,
            rejection_reason=fast_decision.rejection_reason,
            equivalence_result=None,
            checkpoint_lifecycle=checkpoint_lifecycle,
            use_lifecycle_cleanup=lifecycle_candidate_loaded,
        )
        _persist(
            result.candidate_result,
            result.equivalence_result,
            candidate_store,
            regression_log,
        )
        return result

    try:
        contest_after = vivado_session.query_contest_clock(request.contest_clock)
        metric_delta = compare_promotion_metrics(
            contest_before=request.current_best_metrics,
            contest_after=contest_after,
        )
    except Exception:
        result = _reject_after_scratch(
            request=request,
            checkpoint_manager=checkpoint_manager,
            vivado_session=vivado_session,
            rw_worker=rw_worker,
            scratch=scratch,
            official=official,
            contest_after=request.current_best_metrics,
            delta_fmax_mhz=0.0,
            delta_wns_ns=0.0,
            fast_gate=fast_decision.fast_gate,
            rejection_reason=fast_decision.rejection_reason or "contest_clock_query_failed",
            equivalence_result=None,
            checkpoint_lifecycle=checkpoint_lifecycle,
            use_lifecycle_cleanup=lifecycle_candidate_loaded,
        )
        _persist(
            result.candidate_result,
            result.equivalence_result,
            candidate_store,
            regression_log,
        )
        return result

    if _physopt_reported_no_mutation_and_no_fmax_gain(
        request.previous_attempt_basis,
        delta_fmax_mhz=metric_delta.delta_fmax_mhz,
    ):
        result = _reject_after_scratch(
            request=request,
            checkpoint_manager=checkpoint_manager,
            vivado_session=vivado_session,
            rw_worker=rw_worker,
            scratch=scratch,
            official=official,
            contest_after=contest_after,
            delta_fmax_mhz=metric_delta.delta_fmax_mhz,
            delta_wns_ns=metric_delta.delta_wns_ns,
            fast_gate=fast_decision.fast_gate,
            rejection_reason=PHYSOPT_NO_DESIGN_CHANGE,
            equivalence_result=None,
            checkpoint_lifecycle=checkpoint_lifecycle,
            use_lifecycle_cleanup=lifecycle_candidate_loaded,
        )
        _persist(
            result.candidate_result,
            result.equivalence_result,
            candidate_store,
            regression_log,
        )
        return result

    if not metric_delta.improved and not metric_delta.neutral:
        rejection_reason = _diagnose_no_gain_rejection_reason(
            default_reason=metric_delta.rejection_reason,
            certificate_path=request.certificate_path,
        )
        result = _reject_after_scratch(
            request=request,
            checkpoint_manager=checkpoint_manager,
            vivado_session=vivado_session,
            rw_worker=rw_worker,
            scratch=scratch,
            official=official,
            contest_after=contest_after,
            delta_fmax_mhz=metric_delta.delta_fmax_mhz,
            delta_wns_ns=metric_delta.delta_wns_ns,
            fast_gate=fast_decision.fast_gate,
            rejection_reason=rejection_reason,
            equivalence_result=None,
            checkpoint_lifecycle=checkpoint_lifecycle,
            use_lifecycle_cleanup=lifecycle_candidate_loaded,
        )
        _persist(
            result.candidate_result,
            result.equivalence_result,
            candidate_store,
            regression_log,
        )
        return result

    try:
        equivalence_result = evaluate_equivalence(
            mode=request.equivalence_mode,
            candidate_id=request.candidate_id,
            iteration=request.iteration,
            action_id=request.action_id,
            artifact_dir=request.equivalence_artifact_dir,
            before_checkpoint=best,
            after_checkpoint=scratch,
            vivado_session=vivado_session,
            certificate_path=request.certificate_path,
            official_fingerprint_cache=official_fingerprint_cache,
            after_checkpoint_is_current_design=lifecycle_candidate_loaded,
        )
    except Exception:
        _cleanup_rejected_scratch(
            checkpoint_manager=checkpoint_manager,
            vivado_session=vivado_session,
            rw_worker=rw_worker,
            scratch=scratch,
            candidate_id=request.candidate_id,
            checkpoint_lifecycle=checkpoint_lifecycle,
            use_lifecycle_cleanup=lifecycle_candidate_loaded,
        )
        raise

    equivalence_rejection = _equivalence_rejection_reason(equivalence_result)
    if equivalence_rejection is not None:
        result = _reject_after_scratch(
            request=request,
            checkpoint_manager=checkpoint_manager,
            vivado_session=vivado_session,
            rw_worker=rw_worker,
            scratch=scratch,
            official=official,
            contest_after=contest_after,
            delta_fmax_mhz=metric_delta.delta_fmax_mhz,
            delta_wns_ns=metric_delta.delta_wns_ns,
            fast_gate=fast_decision.fast_gate,
            rejection_reason=equivalence_rejection,
            equivalence_result=equivalence_result,
            checkpoint_lifecycle=checkpoint_lifecycle,
            use_lifecycle_cleanup=lifecycle_candidate_loaded,
        )
        _persist(
            result.candidate_result,
            result.equivalence_result,
            candidate_store,
            regression_log,
        )
        return result

    try:
        if lifecycle_candidate_loaded and checkpoint_lifecycle is not None:
            checkpoint_lifecycle.promote_saved_candidate(
                candidate_id=request.candidate_id,
                rw_worker=rw_worker,
            )
        else:
            checkpoint_manager.promote(scratch, vivado_session, rw_worker)
    except Exception:
        result = _reject_after_scratch(
            request=request,
            checkpoint_manager=checkpoint_manager,
            vivado_session=vivado_session,
            rw_worker=rw_worker,
            scratch=scratch,
            official=official,
            contest_after=contest_after,
            delta_fmax_mhz=metric_delta.delta_fmax_mhz,
            delta_wns_ns=metric_delta.delta_wns_ns,
            fast_gate=fast_decision.fast_gate,
            rejection_reason=PROMOTION_FAILED,
            equivalence_result=equivalence_result,
            checkpoint_lifecycle=checkpoint_lifecycle,
            use_lifecycle_cleanup=lifecycle_candidate_loaded,
        )
        _persist(
            result.candidate_result,
            result.equivalence_result,
            candidate_store,
            regression_log,
        )
        return result

    if lifecycle_path_fallback and checkpoint_lifecycle is not None:
        try:
            checkpoint_lifecycle.record_path_based_promotion(
                rw_worker_loaded=rw_worker is not None,
                reason="promotion_gate_path_based_promotion",
            )
        except Exception as exc:
            checkpoint_lifecycle.mark_path_based_state_unknown(
                reason="path_based_promotion_reconcile_failed"
            )
            raise RuntimeError(
                "Path-based promotion succeeded but lifecycle reconciliation failed"
            ) from exc

    if official_fingerprint_cache is not None:
        official_fingerprint_cache.update_from_promoted_equivalence(
            result=equivalence_result,
            official_checkpoint=official,
        )

    accepted_neutral = metric_delta.neutral
    result = _candidate_result(
        request=request,
        checkpoint_path=scratch,
        official_output=official,
        contest_after=contest_after,
        delta_fmax_mhz=metric_delta.delta_fmax_mhz,
        delta_wns_ns=metric_delta.delta_wns_ns,
        fast_gate=fast_decision.fast_gate,
        outcome=(
            CandidateOutcome.ACCEPTED_NEUTRAL
            if accepted_neutral
            else CandidateOutcome.PROMOTED
        ),
        promoted=not accepted_neutral,
        rejection_reason=None,
        rollback_source=None,
        equivalence_result=equivalence_result,
    )
    persist_error: Exception | None = None
    try:
        _persist(result, equivalence_result, candidate_store, regression_log)
    except Exception as exc:
        persist_error = exc
    cleanup_error: Exception | None = None
    try:
        checkpoint_manager.discard_scratch(scratch)
    except Exception as exc:
        cleanup_error = exc
    if persist_error is not None:
        if cleanup_error is not None:
            persist_error.add_note(
                f"Promoted scratch cleanup also failed: {cleanup_error}"
            )
        raise PromotionPersistenceError(
            "Candidate was promoted but artifact persistence failed; "
            "official_output.dcp and tool lifecycle state remain on the promoted design"
        ) from persist_error
    if cleanup_error is not None:
        raise PromotionPersistenceError(
            "Candidate was promoted but scratch cleanup failed; "
            "official_output.dcp and tool lifecycle state remain on the promoted design"
        ) from cleanup_error
    return PromotionGateResult(candidate_result=result, equivalence_result=equivalence_result)


def _fast_gate_decision(
    request: PromotionGateRequest,
    vivado_session: PromotionVivadoSession,
) -> FastGateDecision:
    fast_gate_evidence = _coerce_fast_gate_evidence(request.fast_gate_evidence)
    if fast_gate_evidence is None:
        return evaluate_fast_gate(vivado_session)
    reason = fast_gate_rejection_reason(fast_gate_evidence)
    if reason is None:
        return evaluate_fast_gate(vivado_session)
    return FastGateDecision(
        fast_gate=fast_gate_evidence,
        ok=False,
        rejection_reason=reason,
    )


def _coerce_fast_gate_evidence(value: Any) -> FastGateResult | None:
    if value is None:
        return None
    if isinstance(value, FastGateResult):
        return value
    if not isinstance(value, Mapping):
        raise TypeError("fast_gate_evidence must be a FastGateResult or mapping")
    hold_pulse = HoldPulseResult(
        hold_ok=bool(value.get("hold_ok")),
        pulse_width_ok=bool(value.get("pulse_width_ok")),
        hold_wns_ns=value.get("hold_wns_ns"),
        pulse_width_violations=value.get("pulse_width_violations"),
    )
    return FastGateResult(
        route_ok=bool(value.get("route_ok")),
        hold_pulse=hold_pulse,
        raw_line=str(value.get("raw_line") or ""),
    )


def _lifecycle_proves_loaded_candidate(
    *,
    checkpoint_lifecycle: CheckpointLifecycle | None,
    candidate_id: str,
    scratch: Path,
) -> bool:
    if checkpoint_lifecycle is None:
        return False
    candidate = checkpoint_lifecycle.current_candidate
    return (
        candidate is not None
        and candidate.path == scratch
        and checkpoint_lifecycle.current_vivado_candidate_valid(
            candidate_id=candidate_id
        )
    )


def _reject_after_scratch(
    *,
    request: PromotionGateRequest,
    checkpoint_manager: CheckpointManager,
    vivado_session: PromotionVivadoSession,
    rw_worker,
    scratch: Path,
    official: Path,
    contest_after: ContestClockMetrics,
    delta_fmax_mhz: float,
    delta_wns_ns: float,
    fast_gate: FastGateResult,
    rejection_reason: str | None,
    equivalence_result: EquivalenceResult | None,
    checkpoint_lifecycle: CheckpointLifecycle | None,
    use_lifecycle_cleanup: bool,
) -> PromotionGateResult:
    rollback_source = _cleanup_rejected_scratch(
        checkpoint_manager=checkpoint_manager,
        vivado_session=vivado_session,
        rw_worker=rw_worker,
        scratch=scratch,
        candidate_id=request.candidate_id,
        checkpoint_lifecycle=checkpoint_lifecycle,
        use_lifecycle_cleanup=use_lifecycle_cleanup,
    )
    result = _candidate_result(
        request=request,
        checkpoint_path=scratch,
        official_output=official,
        contest_after=contest_after,
        delta_fmax_mhz=delta_fmax_mhz,
        delta_wns_ns=delta_wns_ns,
        fast_gate=fast_gate,
        outcome=CandidateOutcome.REJECTED,
        promoted=False,
        rejection_reason=rejection_reason,
        rollback_source=rollback_source,
        equivalence_result=equivalence_result,
    )
    return PromotionGateResult(
        candidate_result=result,
        equivalence_result=equivalence_result,
    )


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
        previous_attempt_record=_previous_attempt_record(
            request=request,
            accepted=outcome
            in {CandidateOutcome.PROMOTED, CandidateOutcome.ACCEPTED_NEUTRAL},
        ),
    )


def _previous_attempt_record(
    *,
    request: PromotionGateRequest,
    accepted: bool,
) -> Mapping[str, Any] | None:
    basis = request.previous_attempt_basis
    if basis is None:
        return None
    if not isinstance(basis, Mapping):
        raise ValueError("previous_attempt_basis must be an object")
    if basis.get("path_group_source") in {"none", "vivado_existing"}:
        return None
    if "physopt_command" not in basis:
        # The feature-overlay previous-attempt schema is currently physopt-shaped:
        # it records the exact phys_opt_design command plus per-group before/after
        # timing.  Other recipe families still appear in prompt history through
        # candidate/provenance summaries, but they should not be forced through a
        # physopt-only overlay contract.
        return None
    target_ids = _required_string_list(
        basis.get("target_candidate_group_ids"),
        "target_candidate_group_ids",
    )
    action = _required_string(basis.get("physopt_command"), "physopt_command")
    global_timing = basis.get("global_timing")
    if not isinstance(global_timing, Mapping):
        raise ValueError("previous attempt global_timing is missing")
    before = global_timing.get("before")
    after = global_timing.get("after")
    if not isinstance(before, Mapping) or not isinstance(after, Mapping):
        raise ValueError("previous attempt global_timing before/after is missing")
    local_timing = basis.get("local_timing")
    if not isinstance(local_timing, list):
        raise ValueError("previous attempt local_timing is missing")
    per_group: list[dict[str, Any]] = []
    for item in local_timing:
        if not isinstance(item, Mapping):
            raise ValueError("previous attempt local_timing entry is malformed")
        group_id = _required_string(item.get("candidate_group_id"), "candidate_group_id")
        if group_id not in target_ids:
            raise ValueError("previous attempt local_timing references unknown group")
        per_group.append(
            {
                "candidate_group_id": group_id,
                "worst_slack_before_ns": _required_number(
                    item.get("worst_slack_before_ns"),
                    "worst_slack_before_ns",
                ),
                "worst_slack_after_ns": _required_number(
                    item.get("worst_slack_after_ns"),
                    "worst_slack_after_ns",
                ),
            }
        )
    if {item["candidate_group_id"] for item in per_group} != set(target_ids):
        raise ValueError("previous attempt local_timing does not cover every target group")
    return {
        "schema_version": "previous_attempt_record_v1",
        "iteration": request.iteration,
        "target_candidate_group_ids": target_ids,
        "action": action,
        "accepted": bool(accepted),
        "global_wns_before_ns": _required_number(
            before.get("setup_wns_ns"),
            "global_timing.before.setup_wns_ns",
        ),
        "global_wns_after_ns": _required_number(
            after.get("setup_wns_ns"),
            "global_timing.after.setup_wns_ns",
        ),
        "global_tns_before_ns": _required_number(
            before.get("setup_tns_ns"),
            "global_timing.before.setup_tns_ns",
        ),
        "global_tns_after_ns": _required_number(
            after.get("setup_tns_ns"),
            "global_timing.after.setup_tns_ns",
        ),
        "per_group_result": per_group,
    }


def _required_string_list(value: object, field_name: str) -> list[str]:
    if not isinstance(value, list) or not value:
        raise ValueError(f"previous attempt {field_name} must be a non-empty list")
    result: list[str] = []
    for item in value:
        if not isinstance(item, str) or not item:
            raise ValueError(f"previous attempt {field_name} contains a non-string")
        if item in result:
            raise ValueError(f"previous attempt {field_name} contains duplicates")
        result.append(item)
    return result


def _required_string(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"previous attempt {field_name} must be a non-empty string")
    return value


def _required_number(value: object, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"previous attempt {field_name} must be numeric")
    return float(value)


def _equivalence_rejection_reason(result: EquivalenceResult) -> str | None:
    if not result.required:
        return None
    if result.required and result.artifact_path is None:
        return EQUIVALENCE_ARTIFACT_MISSING
    if result.required and result.artifact_path is not None and not result.artifact_path.exists():
        return EQUIVALENCE_ARTIFACT_MISSING
    if result.ok is not True:
        return EQUIVALENCE_FAILED
    return None


def _physopt_reported_no_mutation_and_no_fmax_gain(
    previous_attempt_basis: Mapping[str, Any] | None,
    *,
    delta_fmax_mhz: float,
) -> bool:
    if abs(float(delta_fmax_mhz)) > PHYSOPT_NO_CHANGE_FMAX_TOLERANCE_MHZ:
        return False
    if not isinstance(previous_attempt_basis, Mapping):
        return False
    summary = previous_attempt_basis.get("physopt_report_summary")
    if not isinstance(summary, Mapping):
        return False
    return summary.get("did_mutate") is False


def _diagnose_no_gain_rejection_reason(
    *,
    default_reason: str | None,
    certificate_path: Path | None,
) -> str | None:
    if default_reason != "no_contest_fmax_gain" or certificate_path is None:
        return default_reason
    try:
        certificate = json.loads(Path(certificate_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default_reason
    replication_type = certificate.get("replication_type")
    if replication_type not in {
        "ff_driver_fanout_replication_v1",
        "lut_cell_replication_v1",
        "short_cone_replication_v1",
        "equivalent_driver_rewire_v1",
    }:
        return default_reason
    worker_evidence = certificate.get("worker_evidence")
    if not isinstance(worker_evidence, Mapping):
        return default_reason
    proof_stages = worker_evidence.get("proof_stages")
    if not isinstance(proof_stages, Mapping):
        return default_reason
    pre_apply = proof_stages.get("pre_apply_admission")
    if not isinstance(pre_apply, Mapping):
        return default_reason
    if replication_type == "lut_cell_replication_v1":
        return _diagnose_lut_no_gain_rejection_reason(
            pre_apply=pre_apply,
            physical_repair=proof_stages.get("physical_repair"),
        )
    if replication_type == "short_cone_replication_v1":
        return _diagnose_short_cone_no_gain_rejection_reason(
            pre_apply=pre_apply,
            post_apply=proof_stages.get("post_apply_topology"),
            physical_repair=proof_stages.get("physical_repair"),
        )
    if replication_type == "equivalent_driver_rewire_v1":
        return _diagnose_equivalent_driver_no_gain_rejection_reason(
            certificate=certificate,
            pre_apply=pre_apply,
        )
    source_class = str(pre_apply.get("ff_source_classification") or "")
    if source_class and source_class != "data_ff_driver":
        return "wrong_source_class_after_apply"
    data_boundary = str(pre_apply.get("data_boundary_classification") or "")
    data_source = str(pre_apply.get("data_source_classification") or "")
    if data_boundary == "site_local_or_unrouted_boundary":
        if data_source in {"local_lut_source", "local_mux_source"}:
            return "boundary_cost_dominates_q_savings"
        return "source_side_topology_not_lone_ff_friendly"
    decision = str(pre_apply.get("ff_driver_planner_decision") or "")
    if decision == "site_local_d_try_then_prove":
        return "boundary_cost_dominates_q_savings"
    if _large_fanout_critical_sink_not_moved(pre_apply):
        return "critical_sink_not_moved_for_large_fanout"
    if _large_fanout_critical_sink_replica_not_closer(pre_apply):
        return "critical_sink_replica_not_closer"
    if _large_fanout_clone_count_overhead_too_high(pre_apply):
        return "clone_count_overhead_too_high"
    if _large_fanout_selected_sinks_not_timing_relevant(pre_apply):
        return "selected_sinks_not_timing_relevant_after_repair"
    if _large_fanout_boundary_cost_dominates(pre_apply):
        return "large_fanout_boundary_cost_dominates_q_savings"
    return "clean_topology_no_fmax_gain"


def _diagnose_equivalent_driver_no_gain_rejection_reason(
    *,
    certificate: Mapping[str, Any],
    pre_apply: Mapping[str, Any],
) -> str:
    variant_proof = certificate.get("variant_proof")
    if not isinstance(variant_proof, Mapping):
        return "equivalent_driver_certificate_evidence_incomplete_no_fmax_gain"
    proof = variant_proof.get("equivalent_driver_rewire")
    if not isinstance(proof, Mapping):
        return "equivalent_driver_certificate_evidence_incomplete_no_fmax_gain"

    structural = proof.get("structural_equivalence_proof")
    no_state = proof.get("no_state_divergence_proof")
    if not isinstance(structural, Mapping) or not str(structural.get("digest") or ""):
        return "equivalent_driver_structural_proof_incomplete_after_apply"
    if (
        isinstance(no_state, Mapping)
        and no_state.get("stateful_elements_proven_absent") is not True
    ):
        return "equivalent_driver_structural_proof_incomplete_after_apply"

    actual_reassignment = proof.get("actual_sink_reassignment")
    if not isinstance(actual_reassignment, Mapping) or not any(
        _string_list(value) for value in actual_reassignment.values()
    ):
        return "equivalent_driver_actual_reassignment_missing_no_fmax_gain"

    alternative_net = proof.get("alternative_net_before_after")
    if (
        isinstance(alternative_net, Mapping)
        and alternative_net.get("preserved_existing_sinks") is False
    ):
        return "equivalent_driver_alternative_existing_sinks_not_preserved"

    topology = proof.get("topology_score_components")
    if not isinstance(topology, Mapping):
        topology = {}

    critical_moved = _bool_evidence(
        topology,
        "critical_sink_moved_to_alternative",
    ) or _bool_evidence(
        pre_apply,
        "critical_sink_moved_to_alternative",
    )
    source_fanout_reduction = max(
        _numeric_evidence(topology, "source_fanout_reduction"),
        _numeric_evidence(pre_apply, "source_fanout_reduction"),
    )
    source_route_span_reduction = max(
        _numeric_evidence(topology, "source_route_span_reduction"),
        _numeric_evidence(pre_apply, "source_route_span_reduction"),
    )
    alternative_fanout_growth_penalty = max(
        _numeric_evidence(topology, "alternative_net_fanout_growth_penalty"),
        _numeric_evidence(pre_apply, "alternative_net_fanout_growth_penalty"),
    )
    if alternative_fanout_growth_penalty >= max(
        0.25,
        source_fanout_reduction + max(0.0, source_route_span_reduction),
    ):
        return "equivalent_driver_alternative_fanout_growth_dominates_source_relief"
    if not critical_moved and source_route_span_reduction <= 0.0:
        return "equivalent_driver_critical_sink_not_moved"
    if source_fanout_reduction > 0.0 or source_route_span_reduction > 0.0:
        return "equivalent_driver_source_relief_no_fmax_gain"
    return "clean_equivalent_driver_topology_no_fmax_gain"


def _diagnose_lut_no_gain_rejection_reason(
    *,
    pre_apply: Mapping[str, Any],
    physical_repair: object,
) -> str:
    if pre_apply.get("critical_sink_moved_to_replica") is False:
        return "critical_sink_not_moved"
    critical_distance_reduction = _numeric_evidence(
        pre_apply,
        "critical_sink_driver_distance_reduction",
    )
    if (
        pre_apply.get("critical_sink_moved_to_replica") is True
        and critical_distance_reduction
        <= _numeric_evidence(
            pre_apply,
            "threshold_lut_min_critical_sink_distance_reduction",
        )
    ):
        return "replica_not_closer_to_critical_sink"
    boundary_cost = _numeric_evidence(pre_apply, "total_lut_input_boundary_cost")
    output_benefit = _numeric_evidence(pre_apply, "lut_output_benefit")
    if output_benefit <= 0.0:
        output_benefit = _numeric_evidence(
            pre_apply,
            "output_fanout_reduction",
        ) + _numeric_evidence(pre_apply, "output_route_span_reduction")
    boundary_multiplier = _numeric_evidence(
        pre_apply,
        "threshold_lut_boundary_cost_dominance_multiplier",
    )
    if boundary_multiplier <= 0.0:
        boundary_multiplier = 1.0
    route_threshold = _numeric_evidence(
        pre_apply,
        "threshold_lut_min_route_reduction_when_boundary_dominates",
    )
    route_reduction = _numeric_evidence(pre_apply, "output_route_span_reduction")
    if boundary_cost >= output_benefit * boundary_multiplier and route_reduction < route_threshold:
        return "input_boundary_cost_dominates_output_savings"
    overhead = _numeric_evidence(pre_apply, "replica_count_overhead")
    overhead_threshold = _numeric_evidence(
        pre_apply,
        "threshold_lut_max_replica_count_overhead_with_low_benefit",
    )
    benefit_threshold = _numeric_evidence(
        pre_apply,
        "threshold_lut_min_output_benefit_for_high_replica_overhead",
    )
    if overhead_threshold > 0.0 and overhead > overhead_threshold and output_benefit < benefit_threshold:
        return "clone_count_overhead_too_high"
    moved_fraction = _numeric_evidence(pre_apply, "moved_sink_fraction")
    moved_threshold = _numeric_evidence(
        pre_apply,
        "threshold_lut_min_moved_sink_fraction",
    )
    if moved_threshold > 0.0 and moved_fraction < moved_threshold:
        return "selected_sinks_not_timing_relevant_after_repair"
    if isinstance(physical_repair, Mapping):
        repair_scope = physical_repair.get("vivado_repair_scope")
        if isinstance(repair_scope, Mapping) and _string_list(repair_scope.get("net_names")):
            return "route_repair_changed_criticality_unfavorably"
    if _numeric_evidence(pre_apply, "output_fanout_reduction") > 0.0:
        return "output_load_reduced_but_timing_path_shifted"
    return "clean_lut_topology_no_fmax_gain"


_SHORT_CONE_REJECTION_REASONS = {
    "short_cone_source_control_like",
    "short_cone_boundary_unresolved",
    "short_cone_boundary_fixed_route",
    "short_cone_boundary_cost_unfavorable",
    "short_cone_timing_estimate_strongly_unfavorable",
    "short_cone_internal_cost_dominates_output_savings",
    "short_cone_clone_count_no_marginal_benefit",
    "short_cone_no_legal_cone_placement",
}


def _diagnose_short_cone_no_gain_rejection_reason(
    *,
    pre_apply: Mapping[str, Any],
    post_apply: object,
    physical_repair: object,
) -> str:
    source_class = str(
        pre_apply.get("short_cone_source_classification")
        or pre_apply.get("source_classification")
        or ""
    )
    if source_class and source_class != "data_short_cone_driver":
        return "short_cone_source_control_like"

    for key in (
        "short_cone_rejection_reason",
        "short_cone_planner_decision",
        "short_cone_timing_pruning_reason",
    ):
        reason = str(pre_apply.get(key) or "")
        if reason in _SHORT_CONE_REJECTION_REASONS:
            return reason

    if pre_apply.get("short_cone_boundary_cost_unfavorable") is True:
        return "short_cone_boundary_cost_unfavorable"
    if pre_apply.get("short_cone_internal_cost_dominates_output_savings") is True:
        return "short_cone_internal_cost_dominates_output_savings"
    if pre_apply.get("short_cone_clone_count_no_marginal_benefit") is True:
        return "short_cone_clone_count_no_marginal_benefit"

    boundary = pre_apply.get("short_cone_boundary_evidence")
    if not isinstance(boundary, Mapping):
        nested = pre_apply.get("short_cone_pre_apply_admission")
        if isinstance(nested, Mapping):
            boundary = nested.get("short_cone_boundary_evidence")
    if isinstance(boundary, Mapping):
        if (
            _numeric_evidence(boundary, "unresolved_boundary_input_count") > 0
            or _numeric_evidence(boundary, "site_local_or_unrouted_boundary_input_count") > 0
            or _numeric_evidence(boundary, "unsafe_repair_boundary_input_count") > 0
        ):
            return "short_cone_boundary_unresolved"
        if (
            _numeric_evidence(boundary, "fixed_boundary_input_count") > 0
            or _numeric_evidence(boundary, "hard_unextendable_boundary_input_count") > 0
        ):
            return "short_cone_boundary_fixed_route"
        if (
            _numeric_evidence(boundary, "control_like_boundary_input_count") > 0
            or _numeric_evidence(boundary, "broad_control_boundary_input_count") > 0
        ):
            return "short_cone_source_control_like"

    if pre_apply.get("critical_sink_moved_to_replica") is False:
        return "short_cone_clone_count_no_marginal_benefit"
    if str(pre_apply.get("pre_timing_geometry_status") or "") == "outside_geometry_slack":
        return "short_cone_clone_count_no_marginal_benefit"

    if isinstance(post_apply, Mapping):
        status = str(post_apply.get("status") or "")
        if status and status not in {"proven", "passed"}:
            failure_reason = str(post_apply.get("failure_reason") or "")
            return failure_reason or "short_cone_post_apply_topology_proof_failed"
        actual_topology = post_apply.get("short_cone_actual_topology")
        if isinstance(actual_topology, Mapping):
            topology_status = str(actual_topology.get("status") or "")
            if topology_status and topology_status not in {"proven", "passed"}:
                return "short_cone_post_apply_topology_proof_failed"

    if isinstance(physical_repair, Mapping):
        repair_scope = physical_repair.get("vivado_repair_scope")
        if isinstance(repair_scope, Mapping) and _string_list(repair_scope.get("net_names")):
            return "clean_short_cone_topology_no_fmax_gain_after_repair"

    return "clean_short_cone_topology_no_fmax_gain"


def _large_fanout_critical_sink_not_moved(pre_apply: Mapping[str, Any]) -> bool:
    if str(pre_apply.get("large_fanout_mode") or "") != "bounded_full_partition_proof":
        return False
    return pre_apply.get("critical_sink_moved_to_replica") is False


def _large_fanout_critical_sink_replica_not_closer(
    pre_apply: Mapping[str, Any],
) -> bool:
    if str(pre_apply.get("large_fanout_mode") or "") != "bounded_full_partition_proof":
        return False
    if pre_apply.get("critical_sink_moved_to_replica") is not True:
        return False
    critical_distance_reduction = _numeric_evidence(
        pre_apply,
        "critical_sink_driver_distance_reduction",
    )
    route_reduction = _numeric_evidence(pre_apply, "predicted_route_span_reduction")
    average_boundary_cost = _numeric_evidence(
        pre_apply,
        "average_boundary_route_cost_per_replica",
    )
    return critical_distance_reduction <= 0.0 and route_reduction < average_boundary_cost


def _large_fanout_clone_count_overhead_too_high(
    pre_apply: Mapping[str, Any],
) -> bool:
    if str(pre_apply.get("large_fanout_mode") or "") != "bounded_full_partition_proof":
        return False
    replica_count = _numeric_evidence(pre_apply, "selected_replica_count")
    if replica_count <= 1.0:
        return False
    marginal_route = _numeric_evidence(
        pre_apply,
        "marginal_route_reduction_per_replica",
    )
    average_boundary_cost = _numeric_evidence(
        pre_apply,
        "average_boundary_route_cost_per_replica",
    )
    return marginal_route < average_boundary_cost / replica_count


def _large_fanout_selected_sinks_not_timing_relevant(
    pre_apply: Mapping[str, Any],
) -> bool:
    if str(pre_apply.get("large_fanout_mode") or "") != "bounded_full_partition_proof":
        return False
    moved_sinks = _numeric_evidence(pre_apply, "large_fanout_moved_sink_count")
    total_sinks = _numeric_evidence(pre_apply, "large_fanout_full_sink_count")
    if "critical_sink_driver_distance_reduction" not in pre_apply:
        return False
    critical_distance_reduction = _numeric_evidence(
        pre_apply,
        "critical_sink_driver_distance_reduction",
    )
    return moved_sinks > 0.0 and total_sinks > moved_sinks and critical_distance_reduction <= 0.0


def _large_fanout_boundary_cost_dominates(pre_apply: Mapping[str, Any]) -> bool:
    if str(pre_apply.get("large_fanout_mode") or "") != "bounded_full_partition_proof":
        return False
    total_sinks = _numeric_evidence(pre_apply, "large_fanout_full_sink_count")
    moved_sinks = _numeric_evidence(pre_apply, "large_fanout_moved_sink_count")
    if total_sinks <= 0.0 or moved_sinks <= 0.0:
        return False
    moved_fraction = moved_sinks / total_sinks
    route_reduction = _numeric_evidence(pre_apply, "predicted_route_span_reduction")
    full_score = _numeric_evidence(pre_apply, "full_topology_score")
    average_boundary_cost = _numeric_evidence(
        pre_apply,
        "average_boundary_route_cost_per_replica",
    )
    if average_boundary_cost > 0.0 and route_reduction < average_boundary_cost * moved_fraction:
        return True
    boundary_cost = _numeric_evidence(
        pre_apply,
        "data_boundary_route_cost",
    ) + _numeric_evidence(pre_apply, "control_boundary_route_cost")
    return (
        moved_fraction <= 0.05
        and route_reduction < 0.02
        and full_score < 0.08
        and boundary_cost >= 1.25
    )


def _numeric_evidence(mapping: Mapping[str, Any], key: str) -> float:
    value = mapping.get(key)
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return 0.0
    return 0.0


def _bool_evidence(mapping: Mapping[str, Any], key: str) -> bool:
    value = mapping.get(key)
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.lower() == "true"
    return False


def _string_list(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str) and item]


def _cleanup_rejected_scratch(
    checkpoint_manager: CheckpointManager,
    vivado_session: PromotionVivadoSession,
    rw_worker,
    scratch: Path,
    candidate_id: str | None = None,
    checkpoint_lifecycle: CheckpointLifecycle | None = None,
    use_lifecycle_cleanup: bool = False,
) -> str:
    if use_lifecycle_cleanup and checkpoint_lifecycle is not None:
        try:
            if candidate_id is None:
                raise RejectionCleanupError("Lifecycle cleanup requires a candidate id")
            checkpoint_lifecycle.mark_candidate_rejected(candidate_id=candidate_id)
            checkpoint_lifecycle.restore_after_rejection(
                vivado_session=vivado_session,
                rw_worker=rw_worker,
            )
        except Exception as exc:
            try:
                checkpoint_manager.discard_scratch(scratch)
            finally:
                raise RejectionCleanupError(
                    "Rejected candidate cleanup failed while restoring lifecycle state"
                ) from exc
        checkpoint_manager.discard_scratch(scratch)
        return str(checkpoint_manager.official_output)

    try:
        provenance = checkpoint_manager.rollback(vivado_session, rw_worker)
    except Exception as exc:
        if checkpoint_lifecycle is not None:
            checkpoint_lifecycle.mark_path_based_state_unknown(
                reason="path_based_rollback_failed"
            )
        try:
            checkpoint_manager.discard_scratch(scratch)
        finally:
            raise RejectionCleanupError(
                "Rejected scratch cleanup failed while reloading official_output.dcp"
            ) from exc
    if checkpoint_lifecycle is not None:
        try:
            checkpoint_lifecycle.record_path_based_official_reload(
                rw_worker_loaded=rw_worker is not None,
                reason="promotion_gate_path_based_rollback",
            )
        except Exception as exc:
            checkpoint_lifecycle.mark_path_based_state_unknown(
                reason="path_based_rollback_reconcile_failed"
            )
            try:
                checkpoint_manager.discard_scratch(scratch)
            finally:
                raise RejectionCleanupError(
                    "Rejected scratch cleanup failed while reconciling lifecycle state"
                ) from exc
    checkpoint_manager.discard_scratch(scratch)
    return str(provenance.official_output)


def _failed_fast_gate(reason: str, exc: Exception) -> FastGateResult:
    return FastGateResult(
        route_ok=False,
        hold_pulse=HoldPulseResult(
            hold_ok=False,
            pulse_width_ok=False,
            hold_wns_ns=None,
            pulse_width_violations=None,
        ),
        raw_line=f"{reason}: {exc}",
    )


def _persist(
    result: CandidateResult,
    equivalence_result: EquivalenceResult | None,
    candidate_store: CandidateStore | None,
    regression_log: RegressionLog | None,
) -> None:
    if candidate_store is not None:
        if equivalence_result is not None:
            candidate_store.write_equivalence_result(equivalence_result)
        candidate_store.write_candidate(result)
    if regression_log is not None and result.outcome == CandidateOutcome.REJECTED:
        regression_log.append_candidate(result)
