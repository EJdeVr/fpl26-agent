from __future__ import annotations

import unittest
from pathlib import Path

from fpl26_agent.main import run_optimizer


FIXTURES = Path(__file__).parent / "fixtures"


class MainTests(unittest.TestCase):
    def test_run_optimizer_validates_and_exits_without_writing_output(self) -> None:
        output_dcp = FIXTURES / "official_output.dcp"

        exit_code = run_optimizer(
            [
                "--input-dcp",
                str(FIXTURES / "input_placeholder.dcp"),
                "--output-dcp",
                str(output_dcp),
                "--contest-clock",
                "clk_fpl26contest",
            ]
        )

        self.assertEqual(exit_code, 0)
        self.assertFalse(output_dcp.exists())

    def test_run_optimizer_rejects_missing_input(self) -> None:
        with self.assertRaises(FileNotFoundError):
            run_optimizer(
                [
                    "--input-dcp",
                    str(FIXTURES / "missing.dcp"),
                    "--output-dcp",
                    str(FIXTURES / "official_output.dcp"),
                    "--contest-clock",
                    "clk_fpl26contest",
                ]
            )

    def test_run_optimizer_rejects_non_dcp_output(self) -> None:
        with self.assertRaisesRegex(ValueError, "output-dcp"):
            run_optimizer(
                [
                    "--input-dcp",
                    str(FIXTURES / "input_placeholder.dcp"),
                    "--output-dcp",
                    str(FIXTURES / "output.txt"),
                    "--contest-clock",
                    "clk_fpl26contest",
                ]
            )


if __name__ == "__main__":
    unittest.main()
