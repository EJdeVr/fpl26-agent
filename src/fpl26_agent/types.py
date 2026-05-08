from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Mapping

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
    """RapidWright worker support data, not the final FeatureSnapshot."""

    checkpoint_path: Path
    checkpoint_byte_count: int
    checkpoint_sha256: str
    lut_count: int
    ff_count: int
    dsp_count: int
    bram_count: int
    uram_count: int
    cell_count: int
    net_count: int
    site_inst_count: int
    clock_net_count: int
    max_net_fanout: int
    mean_net_fanout: float
    critical_path_count: int
    critical_path_source: str
    net_delay_fraction_top20_mean: float
    logic_delay_fraction_top20_mean: float
    shared_net_count_top20: int
    shared_cell_count_top20: int
    max_shared_net_path_count: int
    max_shared_cell_path_count: int
    max_detour_ratio: float
    mean_detour_ratio_top10: float
    path_spread_tiles_mean: float
    path_spread_tiles_max: float
    critical_region_clb_site_headroom: float
    fanout_hot_net_count: int
    max_hot_net_fanout: int
    fanout_cluster_score: float
    fanout_cluster_score_max: float
    congestion_score: float
    clock_region_span_mean: float
    hard_block_crossing_score: float
    block_endpoint_mix: Mapping[str, float]
    route_fragility_score: float
    schema_version: int = SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "checkpoint_path": str(self.checkpoint_path),
            "checkpoint_byte_count": self.checkpoint_byte_count,
            "checkpoint_sha256": self.checkpoint_sha256,
            "lut_count": self.lut_count,
            "ff_count": self.ff_count,
            "dsp_count": self.dsp_count,
            "bram_count": self.bram_count,
            "uram_count": self.uram_count,
            "cell_count": self.cell_count,
            "net_count": self.net_count,
            "site_inst_count": self.site_inst_count,
            "clock_net_count": self.clock_net_count,
            "max_net_fanout": self.max_net_fanout,
            "mean_net_fanout": self.mean_net_fanout,
            "critical_path_count": self.critical_path_count,
            "critical_path_source": self.critical_path_source,
            "net_delay_fraction_top20_mean": self.net_delay_fraction_top20_mean,
            "logic_delay_fraction_top20_mean": self.logic_delay_fraction_top20_mean,
            "shared_net_count_top20": self.shared_net_count_top20,
            "shared_cell_count_top20": self.shared_cell_count_top20,
            "max_shared_net_path_count": self.max_shared_net_path_count,
            "max_shared_cell_path_count": self.max_shared_cell_path_count,
            "max_detour_ratio": self.max_detour_ratio,
            "mean_detour_ratio_top10": self.mean_detour_ratio_top10,
            "path_spread_tiles_mean": self.path_spread_tiles_mean,
            "path_spread_tiles_max": self.path_spread_tiles_max,
            "critical_region_clb_site_headroom": self.critical_region_clb_site_headroom,
            "fanout_hot_net_count": self.fanout_hot_net_count,
            "max_hot_net_fanout": self.max_hot_net_fanout,
            "fanout_cluster_score": self.fanout_cluster_score,
            "fanout_cluster_score_max": self.fanout_cluster_score_max,
            "congestion_score": self.congestion_score,
            "clock_region_span_mean": self.clock_region_span_mean,
            "hard_block_crossing_score": self.hard_block_crossing_score,
            "block_endpoint_mix": dict(self.block_endpoint_mix),
            "route_fragility_score": self.route_fragility_score,
        }


@dataclass(frozen=True)
class FeatureSnapshot:
    benchmark_id: str
    design_scale: DesignScale
    lut_count: int
    ff_count: int
    dsp_count: int
    bram_count: int
    uram_count: int
    contest: ContestClockMetrics
    net_delay_fraction_top20_mean: float
    logic_delay_fraction_top20_mean: float
    shared_net_count_top20: int
    shared_cell_count_top20: int
    max_shared_net_path_count: int
    max_shared_cell_path_count: int
    max_detour_ratio: float
    mean_detour_ratio_top10: float
    path_spread_tiles_mean: float
    path_spread_tiles_max: float
    critical_region_clb_site_headroom: float
    fanout_hot_net_count: int
    max_hot_net_fanout: int
    fanout_cluster_score: float
    fanout_cluster_score_max: float
    congestion_score: float
    clock_region_span_mean: float
    hard_block_crossing_score: float
    block_endpoint_mix: Mapping[str, float]
    hold_margin_min_ns: float | None
    route_fragility_score: float
    pathology_guess: Pathology
    pathology_confidence: float
    schema_version: int = SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        data = {
            "schema_version": self.schema_version,
            "benchmark_id": self.benchmark_id,
            "design_scale": self.design_scale.value,
            "lut_count": self.lut_count,
            "ff_count": self.ff_count,
            "dsp_count": self.dsp_count,
            "bram_count": self.bram_count,
            "uram_count": self.uram_count,
            "contest": {
                "clock_name": self.contest.clock_name,
                "period_ns": self.contest.period_ns,
                "wns_ns": self.contest.wns_ns,
                "fmax_mhz": self.contest.fmax_mhz,
                "path_group": self.contest.path_group,
            },
            "net_delay_fraction_top20_mean": self.net_delay_fraction_top20_mean,
            "logic_delay_fraction_top20_mean": self.logic_delay_fraction_top20_mean,
            "shared_net_count_top20": self.shared_net_count_top20,
            "shared_cell_count_top20": self.shared_cell_count_top20,
            "max_shared_net_path_count": self.max_shared_net_path_count,
            "max_shared_cell_path_count": self.max_shared_cell_path_count,
            "max_detour_ratio": self.max_detour_ratio,
            "mean_detour_ratio_top10": self.mean_detour_ratio_top10,
            "path_spread_tiles_mean": self.path_spread_tiles_mean,
            "path_spread_tiles_max": self.path_spread_tiles_max,
            "critical_region_clb_site_headroom": self.critical_region_clb_site_headroom,
            "fanout_hot_net_count": self.fanout_hot_net_count,
            "max_hot_net_fanout": self.max_hot_net_fanout,
            "fanout_cluster_score": self.fanout_cluster_score,
            "fanout_cluster_score_max": self.fanout_cluster_score_max,
            "congestion_score": self.congestion_score,
            "clock_region_span_mean": self.clock_region_span_mean,
            "hard_block_crossing_score": self.hard_block_crossing_score,
            "block_endpoint_mix": dict(self.block_endpoint_mix),
            "hold_margin_min_ns": self.hold_margin_min_ns,
            "route_fragility_score": self.route_fragility_score,
            "pathology_guess": self.pathology_guess.value,
            "pathology_confidence": self.pathology_confidence,
        }
        _validate_feature_snapshot_finite(data, path=())
        return data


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


def _validate_feature_snapshot_finite(value: Any, *, path: tuple[str, ...]) -> None:
    if value is None:
        return
    if isinstance(value, Mapping):
        for key, item in value.items():
            _validate_feature_snapshot_finite(item, path=(*path, str(key)))
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            _validate_feature_snapshot_finite(item, path=(*path, str(index)))
        return
    if (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and not math.isfinite(value)
    ):
        raise ValueError(f"FeatureSnapshot field '{'.'.join(path)}' must be finite")
