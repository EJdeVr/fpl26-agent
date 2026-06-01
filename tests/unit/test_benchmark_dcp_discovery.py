from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tools.benchmark.discovery import discover_dcps


class BenchmarkDcpDiscoveryTests(unittest.TestCase):
    def test_discovery_skips_generated_output_and_scratch_dcps_by_default(self) -> None:
        with tempfile.TemporaryDirectory(prefix="fpl26_benchmark_discovery_") as tmp:
            root = Path(tmp)
            input_dcp = root / "Input" / "fpl26_contest_benchmarks" / "design.dcp"
            output_dcp = root / "Output" / "run" / "official_output.dcp"
            scratch_dcp = root / "Scratch" / "run" / "scratch_1.dcp"
            for path in (input_dcp, output_dcp, scratch_dcp):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("checkpoint", encoding="utf-8")

            selected, skipped = discover_dcps(
                root,
                path_filter=None,
                max_dcps=None,
            )

        self.assertEqual(selected, [input_dcp.resolve()])
        self.assertEqual(skipped, [output_dcp.resolve(), scratch_dcp.resolve()])

    def test_discovery_can_include_generated_output_and_scratch_dcps(self) -> None:
        with tempfile.TemporaryDirectory(prefix="fpl26_benchmark_discovery_") as tmp:
            root = Path(tmp)
            paths = (
                root / "Input" / "fpl26_contest_benchmarks" / "design.dcp",
                root / "Output" / "run" / "official_output.dcp",
                root / "Scratch" / "run" / "scratch_1.dcp",
            )
            for path in paths:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("checkpoint", encoding="utf-8")

            selected, skipped = discover_dcps(
                root,
                path_filter=None,
                max_dcps=None,
                include_output_dcps=True,
            )

        self.assertEqual(selected, sorted(path.resolve() for path in paths))
        self.assertEqual(skipped, [])


if __name__ == "__main__":
    unittest.main()
