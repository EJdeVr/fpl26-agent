from __future__ import annotations

import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from fpl26_agent.config import repo_root
from fpl26_agent.metrics.contest_clock import ContestClockMetrics
from fpl26_agent.metrics.hold_pulse import HoldPulseResult
from fpl26_agent.metrics.route_status import FastGateResult
from fpl26_agent.types import CandidateResult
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


if __name__ == "__main__":
    unittest.main()
