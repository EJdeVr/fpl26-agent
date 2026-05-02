from __future__ import annotations

import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]


class WorkerFeatureSourceTests(unittest.TestCase):
    def test_worker_feature_sources_do_not_reintroduce_old_proxy_formulas(self) -> None:
        java_sources = "\n".join(
            path.read_text(encoding="utf-8")
            for path in (
                REPO_ROOT / "java" / "rw_worker" / "src" / "main" / "java" / "com" / "fpl26" / "rw"
            ).glob("*.java")
        )

        forbidden = (
            "fanout >= 64",
            "/ 12.0",
            "* 256",
            "1.0 + fanoutSummary.netDelayFractionTop20Mean",
            "fanoutSummary.netDelayFractionTop20Mean / 2.0",
            "spreadMean * 2.0",
        )
        for needle in forbidden:
            with self.subTest(needle=needle):
                self.assertNotIn(needle, java_sources)

    def test_worker_feature_sources_use_timing_path_and_route_evidence(self) -> None:
        timing_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "TimingGraphService.java"
        ).read_text(encoding="utf-8")

        self.assertIn("TimingManager", timing_source)
        self.assertIn("GraphPath<TimingVertex, TimingEdge>", timing_source)
        self.assertIn("edge.getNetDelay()", timing_source)
        self.assertIn("net.getPIPs()", timing_source)
        self.assertIn("getManhattanDistance", timing_source)


if __name__ == "__main__":
    unittest.main()
