from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tools.benchmark.discovery import discover_benchmark_cases, discover_dcps
from tools.benchmark.manifest import BenchmarkSpec


class BenchmarkDiscoveryTests(unittest.TestCase):
    def test_discovery_filters_to_matching_dcp(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "Input" / "fpl26_contest_benchmarks").mkdir(parents=True)
            wanted = root / "Input" / "fpl26_contest_benchmarks" / "vexriscv_re-place_2025.1.dcp"
            wanted.write_text("dcp", encoding="utf-8")
            other = root / "Input" / "fpl26_contest_benchmarks" / "amd_mini-isp_2025.1.dcp"
            other.write_text("dcp", encoding="utf-8")

            paths, skipped = discover_dcps(root, "vexriscv", None)

            self.assertEqual(paths, [wanted.resolve()])
            self.assertEqual(skipped, [])

    def test_discovery_skips_generated_output_and_scratch_dcps(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            input_dcp = root / "Input" / "bench.dcp"
            output_dcp = root / "Output" / "bench.dcp"
            scratch_dcp = root / "Scratch" / "bench.dcp"
            input_dcp.parent.mkdir(parents=True)
            output_dcp.parent.mkdir(parents=True)
            scratch_dcp.parent.mkdir(parents=True)
            for path in (input_dcp, output_dcp, scratch_dcp):
                path.write_text("dcp", encoding="utf-8")

            paths, skipped = discover_dcps(root, "bench", None)

            self.assertEqual(paths, [input_dcp.resolve()])
            self.assertEqual(set(skipped), {output_dcp.resolve(), scratch_dcp.resolve()})

    def test_dry_run_discovery_returns_manifest_benchmark_ids(self) -> None:
        specs = (BenchmarkSpec(id="vexriscv_re-place_2025.1", path_filter="vexriscv"),)

        cases, skipped = discover_benchmark_cases(
            specs,
            benchmarks_root=Path("missing"),
            max_dcps=1,
            include_output_dcps=False,
            dry_run=True,
        )

        self.assertEqual(cases, [(specs[0], Path("vexriscv_re-place_2025.1.dcp"))])
        self.assertEqual(skipped, [])


if __name__ == "__main__":
    unittest.main()
