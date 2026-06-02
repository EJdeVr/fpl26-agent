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

        validator.validate(_no_gain_rejected_candidate_fixture().to_dict())

    def test_equivalence_failed_candidate_result_validates_against_schema(self) -> None:
        schema = read_json(repo_root() / "schemas" / "candidate_result.schema.json")
        validator = Draft202012Validator(schema)

        validator.validate(_equivalence_failed_candidate_fixture().to_dict())

    def test_promoted_candidate_result_validates_against_schema(self) -> None:
        schema = read_json(repo_root() / "schemas" / "candidate_result.schema.json")
        validator = Draft202012Validator(schema)

        validator.validate(_promoted_candidate_fixture().to_dict())

    def test_accepted_neutral_candidate_result_validates_against_schema(self) -> None:
        schema = read_json(repo_root() / "schemas" / "candidate_result.schema.json")
        validator = Draft202012Validator(schema)

        validator.validate(_accepted_neutral_candidate_fixture().to_dict())

    def test_equivalence_result_schema_validates_exact_hash_pass_and_fail(self) -> None:
        schema = read_json(repo_root() / "schemas" / "equivalence_result.schema.json")
        validator = Draft202012Validator(schema)

        validator.validate(
            EquivalenceResult(
                candidate_id="candidate-0001",
                iteration=1,
                action_id="test.validation_action",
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
                action_id="test.validation_action",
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

    def test_exact_hash_pass_requires_artifact_path(self) -> None:
        schema = read_json(repo_root() / "schemas" / "equivalence_result.schema.json")
        validator = Draft202012Validator(schema)
        invalid = EquivalenceResult(
            candidate_id="candidate-0003",
            iteration=3,
            action_id="test.validation_action",
            required=True,
            mode=EquivalenceMode.EXACT_LOGICAL_HASH,
            ok=True,
            outcome=EquivalenceOutcome.PASS,
            artifact_path=None,
            failure_reason_code=EquivalenceReasonCode.LOGICAL_HASH_MATCH,
            before_logical_fingerprint="logical:aaa",
            after_logical_fingerprint="logical:aaa",
        ).to_dict()

        self.assertTrue(list(validator.iter_errors(invalid)))

    def test_exact_hash_pass_requires_before_and_after_fingerprints(self) -> None:
        schema = read_json(repo_root() / "schemas" / "equivalence_result.schema.json")
        validator = Draft202012Validator(schema)
        invalid = EquivalenceResult(
            candidate_id="candidate-0004",
            iteration=4,
            action_id="test.validation_action",
            required=True,
            mode=EquivalenceMode.EXACT_LOGICAL_HASH,
            ok=True,
            outcome=EquivalenceOutcome.PASS,
            artifact_path=Path("artifacts/equivalence/bench/run/candidate-0004.json"),
            failure_reason_code=EquivalenceReasonCode.LOGICAL_HASH_MATCH,
            before_logical_fingerprint=None,
            after_logical_fingerprint=None,
        ).to_dict()

        errors = list(validator.iter_errors(invalid))

        self.assertGreaterEqual(len(errors), 2)

    def test_promoted_candidate_requires_equivalence_artifact_path(self) -> None:
        schema = read_json(repo_root() / "schemas" / "candidate_result.schema.json")
        validator = Draft202012Validator(schema)
        invalid = _promoted_candidate_fixture().to_dict()
        invalid["equivalence_artifact_path"] = None

        self.assertTrue(list(validator.iter_errors(invalid)))

    def test_promoted_true_rejects_rejected_outcome(self) -> None:
        validator = _candidate_validator()
        invalid = _promoted_candidate_fixture().to_dict()
        invalid["outcome"] = "REJECTED"
        invalid["rejection_reason"] = "no_contest_fmax_gain"

        self.assertTrue(list(validator.iter_errors(invalid)))

    def test_promoted_outcome_rejects_promoted_false(self) -> None:
        validator = _candidate_validator()
        invalid = _promoted_candidate_fixture().to_dict()
        invalid["promoted"] = False

        self.assertTrue(list(validator.iter_errors(invalid)))

    def test_rejected_outcome_requires_rejection_reason(self) -> None:
        validator = _candidate_validator()
        invalid = _no_gain_rejected_candidate_fixture().to_dict()
        invalid["rejection_reason"] = None

        self.assertTrue(list(validator.iter_errors(invalid)))

    def test_accepted_neutral_rejects_rejection_reason_and_promoted_true(self) -> None:
        validator = _candidate_validator()
        invalid = _accepted_neutral_candidate_fixture().to_dict()
        invalid["rejection_reason"] = "no_contest_fmax_gain"

        self.assertTrue(list(validator.iter_errors(invalid)))

        invalid = _accepted_neutral_candidate_fixture().to_dict()
        invalid["promoted"] = True

        self.assertTrue(list(validator.iter_errors(invalid)))

    def test_candidate_equivalence_ok_true_requires_pass(self) -> None:
        validator = _candidate_validator()
        invalid = _promoted_candidate_fixture().to_dict()
        invalid["equivalence_outcome"] = "FAIL"

        self.assertTrue(list(validator.iter_errors(invalid)))

    def test_candidate_equivalence_ok_false_requires_fail(self) -> None:
        validator = _candidate_validator()
        invalid = _equivalence_failed_candidate_fixture().to_dict()
        invalid["equivalence_outcome"] = "PASS"

        self.assertTrue(list(validator.iter_errors(invalid)))

    def test_equivalence_ok_true_rejects_fail_outcome(self) -> None:
        validator = _equivalence_validator()
        invalid = _exact_hash_pass_result().to_dict()
        invalid["outcome"] = "FAIL"

        self.assertTrue(list(validator.iter_errors(invalid)))

    def test_equivalence_ok_false_rejects_pass_outcome(self) -> None:
        validator = _equivalence_validator()
        invalid = _exact_hash_fail_result().to_dict()
        invalid["outcome"] = "PASS"

        self.assertTrue(list(validator.iter_errors(invalid)))

    def test_recipe_certificate_mode_rejects_ok_true_in_p4(self) -> None:
        validator = _equivalence_validator()
        invalid = EquivalenceResult(
            candidate_id="candidate-0005",
            iteration=5,
            action_id="replicate.clustered.small",
            required=True,
            mode=EquivalenceMode.RECIPE_CERTIFICATE,
            ok=True,
            outcome=EquivalenceOutcome.PASS,
            artifact_path=Path("artifacts/equivalence/bench/run/candidate-0005.json"),
            failure_reason_code=EquivalenceReasonCode.UNSUPPORTED_CERTIFICATE_MODE,
            certificate_path=Path("certificate.json"),
            certificate_validation_status="unsupported_in_p4",
        ).to_dict()

        self.assertTrue(list(validator.iter_errors(invalid)))

    def test_baseline_rejects_non_not_run_equivalence_fields(self) -> None:
        validator = _candidate_validator()
        invalid = CandidateResult.baseline(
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
        ).to_dict()
        invalid["equivalence_mode"] = "EXACT_LOGICAL_HASH"
        invalid["equivalence_outcome"] = "PASS"

        self.assertTrue(list(validator.iter_errors(invalid)))


def _candidate_validator() -> Draft202012Validator:
    return Draft202012Validator(
        read_json(repo_root() / "schemas" / "candidate_result.schema.json")
    )


def _equivalence_validator() -> Draft202012Validator:
    return Draft202012Validator(
        read_json(repo_root() / "schemas" / "equivalence_result.schema.json")
    )


def _exact_hash_pass_result() -> EquivalenceResult:
    return EquivalenceResult(
        candidate_id="candidate-0001",
        iteration=1,
        action_id="test.validation_action",
        required=True,
        mode=EquivalenceMode.EXACT_LOGICAL_HASH,
        ok=True,
        outcome=EquivalenceOutcome.PASS,
        artifact_path=Path("artifacts/equivalence/bench/run/candidate-0001.json"),
        failure_reason_code=EquivalenceReasonCode.LOGICAL_HASH_MATCH,
        before_logical_fingerprint="logical:aaa",
        after_logical_fingerprint="logical:aaa",
    )


def _exact_hash_fail_result() -> EquivalenceResult:
    return EquivalenceResult(
        candidate_id="candidate-0002",
        iteration=2,
        action_id="test.validation_action",
        required=True,
        mode=EquivalenceMode.EXACT_LOGICAL_HASH,
        ok=False,
        outcome=EquivalenceOutcome.FAIL,
        artifact_path=Path("artifacts/equivalence/bench/run/candidate-0002.json"),
        failure_reason_code=EquivalenceReasonCode.LOGICAL_HASH_MISMATCH,
        before_logical_fingerprint="logical:aaa",
        after_logical_fingerprint="logical:bbb",
    )


def _no_gain_rejected_candidate_fixture() -> CandidateResult:
    return CandidateResult(
        candidate_id="candidate-0002",
        iteration=2,
        action_id="test.validation_action",
        action_params={"mode": "test"},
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
            wns_ns=-0.30,
            fmax_mhz=232.558140,
            path_group="clk_fpl26contest",
        ),
        delta_fmax_mhz=-2.735978,
        delta_wns_ns=-0.05,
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
        outcome=CandidateOutcome.REJECTED,
        promoted=False,
        rejection_reason="no_contest_fmax_gain",
        rollback_source="official_output.dcp",
        equivalence_required=True,
        equivalence_mode=EquivalenceMode.EXACT_LOGICAL_HASH,
        equivalence_ok=None,
        equivalence_outcome=EquivalenceOutcome.NOT_RUN,
        equivalence_artifact_path=None,
    )


def _equivalence_failed_candidate_fixture() -> CandidateResult:
    result = _no_gain_rejected_candidate_fixture()
    return CandidateResult(
        **{
            **result.__dict__,
            "candidate_id": "candidate-0003",
            "iteration": 3,
            "contest_after": ContestClockMetrics(
                clock_name="clk_fpl26contest",
                period_ns=4.0,
                wns_ns=-0.10,
                fmax_mhz=243.902439,
                path_group="clk_fpl26contest",
            ),
            "delta_fmax_mhz": 8.608321,
            "delta_wns_ns": 0.15,
            "rejection_reason": "equivalence_failed",
            "equivalence_ok": False,
            "equivalence_outcome": EquivalenceOutcome.FAIL,
            "equivalence_artifact_path": Path(
                "artifacts/equivalence/bench/run/candidate-0003.json"
            ),
        }
    )


def _promoted_candidate_fixture() -> CandidateResult:
    result = _no_gain_rejected_candidate_fixture()
    return CandidateResult(
        **{
            **result.__dict__,
            "candidate_id": "candidate-0001",
            "iteration": 1,
            "contest_after": ContestClockMetrics(
                clock_name="clk_fpl26contest",
                period_ns=4.0,
                wns_ns=-0.10,
                fmax_mhz=243.902439,
                path_group="clk_fpl26contest",
            ),
            "delta_fmax_mhz": 8.608321,
            "delta_wns_ns": 0.15,
            "outcome": CandidateOutcome.PROMOTED,
            "promoted": True,
            "rejection_reason": None,
            "rollback_source": None,
            "equivalence_ok": True,
            "equivalence_outcome": EquivalenceOutcome.PASS,
            "equivalence_artifact_path": Path(
                "artifacts/equivalence/bench/run/candidate-0001.json"
            ),
        }
    )


def _accepted_neutral_candidate_fixture() -> CandidateResult:
    result = _promoted_candidate_fixture()
    neutral_metrics = ContestClockMetrics(
        clock_name="clk_fpl26contest",
        period_ns=4.0,
        wns_ns=-0.25,
        fmax_mhz=235.294118,
        path_group="clk_fpl26contest",
    )
    return CandidateResult(
        **{
            **result.__dict__,
            "candidate_id": "candidate-neutral",
            "iteration": 4,
            "contest_before": neutral_metrics,
            "contest_after": neutral_metrics,
            "delta_fmax_mhz": 0.0,
            "delta_wns_ns": 0.0,
            "outcome": CandidateOutcome.ACCEPTED_NEUTRAL,
            "promoted": False,
            "rejection_reason": None,
            "rollback_source": None,
            "equivalence_artifact_path": Path(
                "artifacts/equivalence/bench/run/candidate-neutral.json"
            ),
        }
    )


if __name__ == "__main__":
    unittest.main()

