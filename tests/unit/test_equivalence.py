from __future__ import annotations

import unittest
from pathlib import Path

from fpl26_agent.types import (
    EquivalenceMode,
    EquivalenceOutcome,
    EquivalenceReasonCode,
    EquivalenceResult,
)
from fpl26_agent.validation.equivalence import (
    certificate_required,
    not_run,
    physical_only_required,
)


class EquivalencePlaceholderTests(unittest.TestCase):
    def test_not_run_placeholder(self) -> None:
        result = not_run()

        self.assertFalse(result.required)
        self.assertEqual(result.mode, EquivalenceMode.NOT_RUN)
        self.assertIsNone(result.ok)
        self.assertEqual(result.outcome, EquivalenceOutcome.NOT_RUN)

    def test_physical_only_placeholder_requires_exact_hash_later(self) -> None:
        result = physical_only_required()

        self.assertTrue(result.required)
        self.assertEqual(result.mode, EquivalenceMode.EXACT_LOGICAL_HASH)
        self.assertIsNone(result.ok)
        self.assertEqual(result.outcome, EquivalenceOutcome.PHYSICAL_ONLY_REQUIRED)

    def test_certificate_placeholder_requires_recipe_certificate_later(self) -> None:
        result = certificate_required()

        self.assertTrue(result.required)
        self.assertEqual(result.mode, EquivalenceMode.RECIPE_CERTIFICATE)
        self.assertIsNone(result.ok)
        self.assertEqual(result.outcome, EquivalenceOutcome.CERTIFICATE_REQUIRED)

    def test_equivalence_result_serializes_exact_hash_pass(self) -> None:
        result = EquivalenceResult(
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
        )

        serialized = result.to_dict()

        self.assertEqual(serialized["mode"], "EXACT_LOGICAL_HASH")
        self.assertTrue(serialized["ok"])
        self.assertEqual(serialized["failure_reason_code"], "logical_hash_match")
        self.assertEqual(serialized["before_logical_fingerprint"], "logical:aaa")

    def test_not_required_equivalence_result_uses_stable_reason_code(self) -> None:
        result = EquivalenceResult.not_required(
            candidate_id="baseline",
            iteration=0,
            action_id="baseline",
        )

        serialized = result.to_dict()

        self.assertFalse(serialized["required"])
        self.assertEqual(serialized["mode"], "NOT_RUN")
        self.assertEqual(serialized["failure_reason_code"], "not_required")


if __name__ == "__main__":
    unittest.main()
