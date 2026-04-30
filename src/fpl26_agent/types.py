from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.metrics.route_status import FastGateResult


SCHEMA_VERSION = 1


class DesignScale(str, Enum):
    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"
    HUGE = "huge"


class Pathology(str, Enum):
    SHARED_FANOUT = "shared_fanout"
    ROUTING_DOMINATED = "routing_dominated"
    DETOUR_DOMINATED = "detour_dominated"
    SPREAD_DOMINATED = "spread_dominated"
    BLOCK_ENDPOINT = "block_endpoint"
    CLOCK_SENSITIVE = "clock_sensitive"
    MIXED = "mixed"


class ActionId(str, Enum):
    PHYSOPT_RUNTIME = "physopt.runtime"
    PHYSOPT_EXPLORE = "physopt.explore"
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
    REJECTED = "REJECTED"
    ROLLED_BACK = "ROLLED_BACK"


class EquivalenceMode(str, Enum):
    NOT_RUN = "NOT_RUN"
    EXACT_LOGICAL_HASH = "EXACT_LOGICAL_HASH"
    RECIPE_CERTIFICATE = "RECIPE_CERTIFICATE"


class EquivalenceOutcome(str, Enum):
    NOT_RUN = "NOT_RUN"
    PHYSICAL_ONLY_REQUIRED = "PHYSICAL_ONLY_REQUIRED"
    CERTIFICATE_REQUIRED = "CERTIFICATE_REQUIRED"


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
class FeatureRequest:
    request_id: str
    checkpoint: CheckpointIdentity
    schema_version: int = SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "request_id": self.request_id,
            "checkpoint": self.checkpoint.to_dict(),
        }


@dataclass(frozen=True)
class FeatureResponse:
    request_id: str
    accepted: bool
    message: str | None = None
    schema_version: int = SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "request_id": self.request_id,
            "accepted": self.accepted,
            "message": self.message,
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
class CandidateResult:
    candidate_id: str
    checkpoint_path: Path
    contest_clock: ContestClockMetrics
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
    schema_version: int = SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        # Keep this serializer intentionally explicit so schema drift is visible
        # when metrics or equivalence fields change.
        return {
            "schema_version": self.schema_version,
            "candidate_id": self.candidate_id,
            "checkpoint_path": str(self.checkpoint_path),
            "contest_clock": {
                "clock_name": self.contest_clock.clock_name,
                "period_ns": self.contest_clock.period_ns,
                "wns_ns": self.contest_clock.wns_ns,
                "fmax_mhz": self.contest_clock.fmax_mhz,
                "path_group": self.contest_clock.path_group,
            },
            "fast_gate": {
                "route_ok": self.fast_gate.route_ok,
                "hold_ok": self.fast_gate.hold_ok,
                "pulse_width_ok": self.fast_gate.pulse_width_ok,
                "hold_wns_ns": self.fast_gate.hold_pulse.hold_wns_ns,
                "pulse_width_violations": (
                    self.fast_gate.hold_pulse.pulse_width_violations
                ),
                "ok": self.fast_gate.ok,
            },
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
            checkpoint_path=Path(checkpoint_path),
            contest_clock=contest_clock,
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
