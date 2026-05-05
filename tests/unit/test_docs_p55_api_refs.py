from __future__ import annotations

import unittest

from fpl26_agent.config import repo_root


class P55ApiRefDocsTests(unittest.TestCase):
    def test_candidate_signoff_documents_lifecycle_current_candidate_exception(self) -> None:
        text = (
            repo_root()
            / "docs"
            / "api_refs"
            / "vivado"
            / "method_cards"
            / "candidate_signoff.md"
        ).read_text(encoding="utf-8")

        self.assertIn("Default path-based signoff reopens", text)
        self.assertIn("P5.5+ may skip the reopen only when lifecycle state proves", text)
        self.assertIn("fall back to reopening", text)

    def test_dcp_promotion_signoff_documents_path_fallback_on_missing_proof(self) -> None:
        text = (
            repo_root()
            / "docs"
            / "api_refs"
            / "vivado"
            / "dcp_promotion_signoff.md"
        ).read_text(encoding="utf-8")

        self.assertIn("Default path-based flow: open the candidate DCP", text)
        self.assertIn("P5.5+ lifecycle-proven flow", text)
        self.assertIn("must fall back to path-based reopen", text)

    def test_interface_inventory_does_not_claim_physopt_always_reopens_candidate(self) -> None:
        text = (
            repo_root()
            / "docs"
            / "codex"
            / "interface_inventory.md"
        ).read_text(encoding="utf-8")

        self.assertNotIn("before the promotion gate opens the candidate", text)
        self.assertIn("In path-based fallback, the promotion gate opens", text)
        self.assertIn("P5.5 lifecycle-proven path", text)


if __name__ == "__main__":
    unittest.main()
