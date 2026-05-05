from __future__ import annotations

import unittest
from pathlib import Path

from fpl26_agent.config import repo_root


class P55ApiRefDocsTests(unittest.TestCase):
    def _read_api_ref(self, *parts: str) -> str:
        return (repo_root() / "docs" / "api_refs" / "vivado" / Path(*parts)).read_text(
            encoding="utf-8"
        )

    def test_candidate_signoff_documents_lifecycle_current_candidate_exception(self) -> None:
        text = self._read_api_ref("method_cards", "candidate_signoff.md")

        self.assertIn("Default path-based signoff reopens", text)
        self.assertIn("P5.5+ may skip the reopen only when lifecycle state proves", text)
        self.assertIn("fall back to reopening", text)

    def test_dcp_promotion_signoff_documents_path_fallback_on_missing_proof(self) -> None:
        text = self._read_api_ref("dcp_promotion_signoff.md")

        self.assertIn("Default path-based flow: open the candidate DCP", text)
        self.assertIn("P5.5+ lifecycle-proven flow", text)
        self.assertIn("must fall back to path-based reopen", text)
        self.assertIn("CheckpointLifecycle.promote_saved_candidate(...)", text)
        self.assertIn("CheckpointManager.promote(...)", text)

    def test_api_refs_do_not_describe_direct_vivado_official_promotion(self) -> None:
        refs = {
            "dcp_promotion_signoff.md": self._read_api_ref("dcp_promotion_signoff.md"),
            "candidate_signoff.md": self._read_api_ref(
                "method_cards",
                "candidate_signoff.md",
            ),
            "session_and_checkpointing.md": self._read_api_ref(
                "session_and_checkpointing.md"
            ),
        }
        stale_phrases = (
            "write_checkpoint` the promoted DCP",
            "Official promotion: `write_checkpoint",
            "From `write_checkpoint`.",
            "write_checkpoint promoted_best.dcp",
        )

        for name, text in refs.items():
            with self.subTest(name=name):
                for phrase in stale_phrases:
                    self.assertNotIn(phrase, text)

                self.assertIn("write_checkpoint", text)

        combined = "\n".join(refs.values())
        self.assertIn("candidate archival", combined)
        self.assertIn("CheckpointLifecycle.promote_saved_candidate(...)", combined)
        self.assertIn("CheckpointManager.promote(...)", combined)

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
