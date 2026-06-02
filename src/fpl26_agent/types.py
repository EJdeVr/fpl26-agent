from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Mapping

from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.metrics.route_status import FastGateResult


SCHEMA_VERSION = 1


class ActionId(str, Enum):
    PHYSOPT_RUNTIME = "physopt.runtime"
    PHYSOPT_EXPLORE = "physopt.explore"
    PHYSOPT_ROUTING_OPT = "physopt.routing_opt"
    PHYSOPT_CRITICAL_PIN_OPT = "physopt.critical_pin_opt"
    PHYSOPT_HOLD_FIX = "physopt.hold_fix"
    PHYSOPT_AGGRESSIVE_HOLD_FIX = "physopt.aggressive_hold_fix"
    PHYSOPT_CLOCK_OPT = "physopt.clock_opt"
    PHYSOPT_RESTRUCT_OPT = "physopt.restruct_opt"
    PHYSOPT_PLACEMENT_OPT = "physopt.placement_opt"
    PHYSOPT_CRITICAL_CELL_OPT = "physopt.critical_cell_opt"
    REROUTE_HOT_BRANCH = "reroute.hot_branch"
    REROUTE_SHARED_SUBPATH = "reroute.shared_subpath"
    REPLICATE_CLUSTERED_SMALL = "replicate.clustered.small"
    REPLICATE_CLUSTERED_MEDIUM = "replicate.clustered.medium"
    MOVE_DETOUR_GUIDED = "move.detour_guided"
    MOVE_DETOUR_GUIDED_FENCE_AWARE = "move.detour_guided_fence_aware"
    BLOCKREG_DSP = "blockreg.dsp"
    BLOCKREG_BRAM = "blockreg.bram"
    BLOCKREG_URAM = "blockreg.uram"
    PBLOCK_LOCAL_REPACK = "pblock.local_repack"
    CLOCKOPT_ONCE = "clockopt.once"
    TIGHTEN_CLOCK_BOOTSTRAP = "tighten_clock.bootstrap"


class CandidateOutcome(str, Enum):
    BASELINE = "BASELINE"
    PROMOTED = "PROMOTED"
    ACCEPTED_NEUTRAL = "ACCEPTED_NEUTRAL"
    REJECTED = "REJECTED"
    ROLLED_BACK = "ROLLED_BACK"


class EquivalenceMode(str, Enum):
    NOT_RUN = "NOT_RUN"
    EXACT_LOGICAL_HASH = "EXACT_LOGICAL_HASH"
    RECIPE_CERTIFICATE = "RECIPE_CERTIFICATE"


class EquivalenceOutcome(str, Enum):
    NOT_RUN = "NOT_RUN"
    PASS = "PASS"
    FAIL = "FAIL"
    PHYSICAL_ONLY_REQUIRED = "PHYSICAL_ONLY_REQUIRED"
    CERTIFICATE_REQUIRED = "CERTIFICATE_REQUIRED"


class EquivalenceReasonCode(str, Enum):
    NOT_REQUIRED = "not_required"
    LOGICAL_HASH_MATCH = "logical_hash_match"
    LOGICAL_HASH_MISMATCH = "logical_hash_mismatch"
    LOGICAL_FINGERPRINT_FAILED = "logical_fingerprint_failed"
    RECIPE_CERTIFICATE_MATCH = "recipe_certificate_match"
    RECIPE_CERTIFICATE_INVALID = "recipe_certificate_invalid"
    MISSING_CERTIFICATE = "missing_certificate"
    MALFORMED_CERTIFICATE = "malformed_certificate"
    UNSUPPORTED_CERTIFICATE_MODE = "unsupported_certificate_mode"
    UNSUPPORTED_EQUIVALENCE_MODE = "unsupported_equivalence_mode"


@dataclass(frozen=True)
class CheckpointIdentity:
    path: Path
    byte_count: int
    sha256: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": str(self.path),
            "byte_count": self.byte_count,
            "sha256": self.sha256,
        }


@dataclass(frozen=True)
class EditRequest:
    edit_id: str
    checkpoint: CheckpointIdentity
    action: str
    schema_version: int = SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "edit_id": self.edit_id,
            "checkpoint": self.checkpoint.to_dict(),
            "action": self.action,
        }


@dataclass(frozen=True)
class EditResponse:
    edit_id: str
    accepted: bool
    changed_objects: tuple[str, ...] = ()
    message: str | None = None
    schema_version: int = SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "edit_id": self.edit_id,
            "accepted": self.accepted,
            "changed_objects": list(self.changed_objects),
            "message": self.message,
        }


@dataclass(frozen=True)
class PlacementCandidate:
    site: str
    bel: str | None = None
    score: float | None = None
    reason: str | None = None
    schema_version: int = SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "site": self.site,
            "bel": self.bel,
            "score": self.score,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class EquivalenceResult:
    candidate_id: str
    iteration: int
    action_id: str
    required: bool
    mode: EquivalenceMode
    ok: bool | None
    outcome: EquivalenceOutcome
    artifact_path: Path | None
    failure_reason_code: EquivalenceReasonCode
    before_logical_fingerprint: str | None = None
    after_logical_fingerprint: str | None = None
    certificate_path: Path | None = None
    certificate_validation_status: str | None = None
    schema_version: int = SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "candidate_id": self.candidate_id,
            "iteration": self.iteration,
            "action_id": self.action_id,
            "required": self.required,
            "mode": self.mode.value,
            "ok": self.ok,
            "outcome": self.outcome.value,
            "artifact_path": (
                None if self.artifact_path is None else str(self.artifact_path)
            ),
            "failure_reason_code": self.failure_reason_code.value,
            "before_logical_fingerprint": self.before_logical_fingerprint,
            "after_logical_fingerprint": self.after_logical_fingerprint,
            "certificate_path": (
                None if self.certificate_path is None else str(self.certificate_path)
            ),
            "certificate_validation_status": self.certificate_validation_status,
        }

    @classmethod
    def not_required(
        cls,
        *,
        candidate_id: str,
        iteration: int,
        action_id: str,
    ) -> EquivalenceResult:
        return cls(
            candidate_id=candidate_id,
            iteration=iteration,
            action_id=action_id,
            required=False,
            mode=EquivalenceMode.NOT_RUN,
            ok=None,
            outcome=EquivalenceOutcome.NOT_RUN,
            artifact_path=None,
            failure_reason_code=EquivalenceReasonCode.NOT_REQUIRED,
        )


@dataclass(frozen=True)
class CandidateResult:
    candidate_id: str
    iteration: int
    action_id: str
    action_params: Mapping[str, Any]
    checkpoint_path: Path
    scratch_dcp: Path | None
    official_output: Path
    contest_before: ContestClockMetrics
    contest_after: ContestClockMetrics
    delta_fmax_mhz: float
    delta_wns_ns: float
    fast_gate: FastGateResult
    outcome: CandidateOutcome
    promoted: bool
    rejection_reason: str | None
    rollback_source: str | None
    equivalence_required: bool
    equivalence_mode: EquivalenceMode
    equivalence_ok: bool | None
    equivalence_outcome: EquivalenceOutcome
    equivalence_artifact_path: Path | None = None
    previous_attempt_record: Mapping[str, Any] | None = None
    schema_version: int = SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        # Keep this serializer intentionally explicit so schema drift is visible
        # when metrics or equivalence fields change.
        return {
            "schema_version": self.schema_version,
            "candidate_id": self.candidate_id,
            "iteration": self.iteration,
            "action_id": self.action_id,
            "action_params": dict(self.action_params),
            "checkpoint_path": str(self.checkpoint_path),
            "scratch_dcp": None if self.scratch_dcp is None else str(self.scratch_dcp),
            "official_output": str(self.official_output),
            "contest_before": _contest_metrics_to_dict(self.contest_before),
            "contest_after": _contest_metrics_to_dict(self.contest_after),
            "delta_fmax_mhz": self.delta_fmax_mhz,
            "delta_wns_ns": self.delta_wns_ns,
            "fast_gate": _fast_gate_to_dict(self.fast_gate),
            "outcome": self.outcome.value,
            "promoted": self.promoted,
            "rejection_reason": self.rejection_reason,
            "rollback_source": self.rollback_source,
            "equivalence_required": self.equivalence_required,
            "equivalence_mode": self.equivalence_mode.value,
            "equivalence_ok": self.equivalence_ok,
            "equivalence_outcome": self.equivalence_outcome.value,
            "equivalence_artifact_path": (
                None
                if self.equivalence_artifact_path is None
                else str(self.equivalence_artifact_path)
            ),
            "previous_attempt_record": (
                None
                if self.previous_attempt_record is None
                else dict(self.previous_attempt_record)
            ),
        }

    @classmethod
    def baseline(
        cls,
        *,
        checkpoint_path: str | Path,
        contest_clock: ContestClockMetrics,
        fast_gate: FastGateResult,
    ) -> CandidateResult:
        # The baseline has no transform to prove equivalent, but the fields are
        # still present so later promotion paths cannot omit equivalence state.
        return cls(
            candidate_id="baseline",
            iteration=0,
            action_id="baseline",
            action_params={},
            checkpoint_path=Path(checkpoint_path),
            scratch_dcp=None,
            official_output=Path(checkpoint_path),
            contest_before=contest_clock,
            contest_after=contest_clock,
            delta_fmax_mhz=0.0,
            delta_wns_ns=0.0,
            fast_gate=fast_gate,
            outcome=CandidateOutcome.BASELINE,
            promoted=False,
            rejection_reason=None if fast_gate.ok else "fast_gate_failed",
            rollback_source=None,
            equivalence_required=False,
            equivalence_mode=EquivalenceMode.NOT_RUN,
            equivalence_ok=None,
            equivalence_outcome=EquivalenceOutcome.NOT_RUN,
        )


def _contest_metrics_to_dict(metrics: ContestClockMetrics) -> dict[str, Any]:
    return {
        "clock_name": metrics.clock_name,
        "period_ns": metrics.period_ns,
        "wns_ns": metrics.wns_ns,
        "fmax_mhz": metrics.fmax_mhz,
        "path_group": metrics.path_group,
    }


def _fast_gate_to_dict(fast_gate: FastGateResult) -> dict[str, Any]:
    return {
        "route_ok": fast_gate.route_ok,
        "hold_ok": fast_gate.hold_ok,
        "pulse_width_ok": fast_gate.pulse_width_ok,
        "hold_wns_ns": fast_gate.hold_pulse.hold_wns_ns,
        "pulse_width_violations": fast_gate.hold_pulse.pulse_width_violations,
        "ok": fast_gate.ok,
    }
