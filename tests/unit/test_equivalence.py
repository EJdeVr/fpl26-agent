from __future__ import annotations

import unittest

from fpl26_agent.types import EquivalenceMode, EquivalenceOutcome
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


if __name__ == "__main__":
    unittest.main()
