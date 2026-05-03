from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fpl26_agent.history.candidate_store import run_artifact_dir
from fpl26_agent.types import CandidateResult


@dataclass(frozen=True)
class RegressionRecord:
    iteration: int
    action_id: str
    candidate_id: str
    rejection_reason: str | None
    route_ok: bool
    hold_ok: bool
    pulse_width_ok: bool
    equivalence_mode: str
    equivalence_ok: bool | None
    equivalence_outcome: str
    delta_fmax_mhz: float
    delta_wns_ns: float
    rollback_performed: bool
    timestamp_utc: str
    schema_version: int = 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "iteration": self.iteration,
            "action_id": self.action_id,
            "candidate_id": self.candidate_id,
            "rejection_reason": self.rejection_reason,
            "route_ok": self.route_ok,
            "hold_ok": self.hold_ok,
            "pulse_width_ok": self.pulse_width_ok,
            "equivalence_mode": self.equivalence_mode,
            "equivalence_ok": self.equivalence_ok,
            "equivalence_outcome": self.equivalence_outcome,
            "delta_fmax_mhz": self.delta_fmax_mhz,
            "delta_wns_ns": self.delta_wns_ns,
            "rollback_performed": self.rollback_performed,
            "timestamp_utc": self.timestamp_utc,
        }

    @classmethod
    def from_candidate_result(cls, result: CandidateResult) -> RegressionRecord:
        return cls(
            iteration=result.iteration,
            action_id=result.action_id,
            candidate_id=result.candidate_id,
            rejection_reason=result.rejection_reason,
            route_ok=result.fast_gate.route_ok,
            hold_ok=result.fast_gate.hold_ok,
            pulse_width_ok=result.fast_gate.pulse_width_ok,
            equivalence_mode=result.equivalence_mode.value,
            equivalence_ok=result.equivalence_ok,
            equivalence_outcome=result.equivalence_outcome.value,
            delta_fmax_mhz=result.delta_fmax_mhz,
            delta_wns_ns=result.delta_wns_ns,
            rollback_performed=result.rollback_source is not None,
            timestamp_utc=datetime.now(UTC).replace(microsecond=0).isoformat(),
        )


class RegressionLog:
    """Append-only JSONL recorder for compact P4 rejection/no-gain history."""

    def __init__(
        self,
        artifact_root: str | Path,
        *,
        benchmark_id: str,
        run_id: str,
    ) -> None:
        self.path = (
            run_artifact_dir(artifact_root, benchmark_id=benchmark_id, run_id=run_id)
            / "regressions.jsonl"
        )

    def append(self, record: RegressionRecord) -> Path:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8", newline="\n") as handle:
            json.dump(record.to_dict(), handle, sort_keys=True, allow_nan=False)
            handle.write("\n")
        return self.path

    def append_candidate(self, result: CandidateResult) -> Path:
        return self.append(RegressionRecord.from_candidate_result(result))
