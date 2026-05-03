from __future__ import annotations

import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from fpl26_agent.config import repo_root
from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.types import (
    CandidateOutcome,
    CandidateResult,
    EquivalenceMode,
    EquivalenceOutcome,
    EquivalenceReasonCode,
    EquivalenceResult,
)
from fpl26_agent.utils.json_io import read_json


class CandidateResultSchemaTests(unittest.TestCase):
    def test_baseline_candidate_result_validates_against_schema(self) -> None:
        schema = read_json(repo_root() / "schemas" / "candidate_result.schema.json")
        validator = Draft202012Validator(schema)
        result = CandidateResult.baseline(
            checkpoint_path=Path("official_output.dcp"),
            contest_clock=ContestClockMetrics(
                clock_name="clk_fpl26contest",
                period_ns=4.0,
                wns_ns=-0.25,
                fmax_mhz=235.294118,
                path_group="clk_fpl26contest",
            ),
            fast_gate=FastGateResult(
                route_ok=True,
                hold_pulse=HoldPulseResult(
                    hold_ok=True,
                    pulse_width_ok=True,
                    hold_wns_ns=0.01,
                    pulse_width_violations=0,
                ),
                raw_line="fixture",
            ),
        )

        validator.validate(result.to_dict())

    def test_schema_requires_equivalence_fields(self) -> None:
        schema = read_json(repo_root() / "schemas" / "candidate_result.schema.json")
        validator = Draft202012Validator(schema)
        invalid = {
            "schema_version": 1,
            "candidate_id": "bad",
            "checkpoint_path": "official_output.dcp",
        }

        errors = sorted(validator.iter_errors(invalid), key=lambda error: error.path)

        missing = {error.message for error in errors}
        self.assertTrue(any("equivalence_required" in message for message in missing))
        self.assertTrue(any("equivalence_mode" in message for message in missing))
        self.assertTrue(any("rollback_source" in message for message in missing))

    def test_rejected_candidate_result_validates_against_schema(self) -> None:
        schema = read_json(repo_root() / "schemas" / "candidate_result.schema.json")
        validator = Draft202012Validator(schema)

        validator.validate(_candidate_fixture(CandidateOutcome.REJECTED).to_dict())

    def test_promoted_candidate_result_validates_against_schema(self) -> None:
        schema = read_json(repo_root() / "schemas" / "candidate_result.schema.json")
        validator = Draft202012Validator(schema)

        validator.validate(_candidate_fixture(CandidateOutcome.PROMOTED).to_dict())

    def test_equivalence_result_schema_validates_exact_hash_pass_and_fail(self) -> None:
        schema = read_json(repo_root() / "schemas" / "equivalence_result.schema.json")
        validator = Draft202012Validator(schema)

        validator.validate(
            EquivalenceResult(
                candidate_id="candidate-0001",
                iteration=1,
                action_id="p4.validation_noop",
                required=True,
                mode=EquivalenceMode.EXACT_LOGICAL_HASH,
                ok=True,
                outcome=EquivalenceOutcome.PASS,
                artifact_path=Path("artifacts/equivalence/bench/run/candidate-0001.json"),
                failure_reason_code=EquivalenceReasonCode.LOGICAL_HASH_MATCH,
                before_logical_fingerprint="logical:aaa",
                after_logical_fingerprint="logical:aaa",
            ).to_dict()
        )
        validator.validate(
            EquivalenceResult(
                candidate_id="candidate-0002",
                iteration=2,
                action_id="p4.validation_noop",
                required=True,
                mode=EquivalenceMode.EXACT_LOGICAL_HASH,
                ok=False,
                outcome=EquivalenceOutcome.FAIL,
                artifact_path=Path("artifacts/equivalence/bench/run/candidate-0002.json"),
                failure_reason_code=EquivalenceReasonCode.LOGICAL_HASH_MISMATCH,
                before_logical_fingerprint="logical:aaa",
                after_logical_fingerprint="logical:bbb",
            ).to_dict()
        )


def _candidate_fixture(outcome: CandidateOutcome) -> CandidateResult:
    promoted = outcome == CandidateOutcome.PROMOTED
    return CandidateResult(
        candidate_id="candidate-0001" if promoted else "candidate-0002",
        iteration=1 if promoted else 2,
        action_id="p4.validation_noop",
        action_params={"mode": "noop"},
        checkpoint_path=Path("scratch_1.dcp"),
        scratch_dcp=Path("scratch_1.dcp"),
        official_output=Path("official_output.dcp"),
        contest_before=ContestClockMetrics(
            clock_name="clk_fpl26contest",
            period_ns=4.0,
            wns_ns=-0.25,
            fmax_mhz=235.294118,
            path_group="clk_fpl26contest",
        ),
        contest_after=ContestClockMetrics(
            clock_name="clk_fpl26contest",
            period_ns=4.0,
            wns_ns=-0.10 if promoted else -0.30,
            fmax_mhz=243.902439 if promoted else 232.558140,
            path_group="clk_fpl26contest",
        ),
        delta_fmax_mhz=8.608321 if promoted else -2.735978,
        delta_wns_ns=0.15 if promoted else -0.05,
        fast_gate=FastGateResult(
            route_ok=True,
            hold_pulse=HoldPulseResult(
                hold_ok=True,
                pulse_width_ok=True,
                hold_wns_ns=0.01,
                pulse_width_violations=0,
            ),
            raw_line="fixture",
        ),
        outcome=outcome,
        promoted=promoted,
        rejection_reason=None if promoted else "no_contest_fmax_gain",
        rollback_source=None if promoted else "official_output.dcp",
        equivalence_required=True,
        equivalence_mode=EquivalenceMode.EXACT_LOGICAL_HASH,
        equivalence_ok=True,
        equivalence_outcome=EquivalenceOutcome.PASS,
        equivalence_artifact_path=Path(
            "artifacts/equivalence/bench/run/candidate-0001.json"
        ),
    )


if __name__ == "__main__":
    unittest.main()
