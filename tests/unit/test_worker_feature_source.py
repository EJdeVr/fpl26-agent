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

        self.assertIn("ContestPath", timing_source)
        self.assertIn("contestPath.netDelayNs", timing_source)
        self.assertIn("contestPath.logicDelayNs", timing_source)
        self.assertIn("net.getPIPs()", timing_source)
        self.assertIn("getManhattanDistance", timing_source)
        self.assertNotIn("getMaxDelayPath", timing_source)

    def test_worker_does_not_silently_convert_extractor_failure_to_empty_paths(self) -> None:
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

        self.assertNotIn("return Collections.emptyList();", timing_source)
        self.assertIn("Vivado contest critical-path evidence is required", timing_source)
        self.assertIn("vivado_contest_paths", timing_source)

    def test_detour_source_uses_contest_node_chain_formula(self) -> None:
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

        self.assertIn("Map<Node, Node> upstreamByDownstream", timing_source)
        self.assertIn("upstreamByDownstream.put(downstreamNode, upstreamNode)", timing_source)
        self.assertIn("Node currentNode = sinkNode", timing_source)
        self.assertIn(
            "currentNode.getTile().getManhattanDistance(upstreamNode.getTile())",
            timing_source,
        )
        self.assertIn("explicitBranchPinName(contestPath.netSourcePinNames, netIndex)", timing_source)
        self.assertIn("explicitBranchPinName(contestPath.netSinkPinNames, netIndex)", timing_source)
        self.assertIn("getConnectedNode()", timing_source)

    def test_detour_source_rejects_pip_count_and_fallback_proxies(self) -> None:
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

        self.assertNotIn("shortestRoutedBranchPips", timing_source)
        self.assertNotIn("branchPipCount", timing_source)
        self.assertNotIn("corridorPipCount", timing_source)
        self.assertNotIn("RouteSearchState", timing_source)
        self.assertNotIn("routePipCount", timing_source)
        self.assertNotIn("private static String branchPinName", timing_source)
        self.assertNotIn("netIndex * 2", timing_source)
        self.assertNotIn("for (SitePinInst sink : net.getSinkPins())", timing_source)
        self.assertNotIn("totalRoutePipCount", timing_source)

    def test_endpoint_mix_source_counts_endpoint_cells_only(self) -> None:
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

        self.assertIn("path.endpointCellNames", timing_source)
        self.assertIn("cellNameFromPin(contestPath.startpointPin)", timing_source)
        self.assertIn("cellNameFromPin(contestPath.endpointPin)", timing_source)
        self.assertIn('pathSummary.endpointTypeCounts.getOrDefault("clb", 0)', feature_source())
        self.assertNotIn('endpointTypeCounts.getOrDefault("ff"', feature_source())
        self.assertNotIn('endpointTypeCounts.getOrDefault("lut"', feature_source())

    def test_hard_block_crossing_source_excludes_io_columns(self) -> None:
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
        geometry_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "GeometryService.java"
        ).read_text(encoding="utf-8")

        self.assertIn("isHardBlockTile", timing_source)
        self.assertIn("pathsWithHardBlockInvolvement", geometry_source)
        self.assertIn("not a generic delay-heavy or IO-column score", geometry_source)
        self.assertNotIn("HPIO", timing_source)
        self.assertNotIn("HDIO", timing_source)
        self.assertNotIn("HRIO", timing_source)

    def test_path_spread_source_uses_bounding_box_span_not_sequential_hop(self) -> None:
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
        geometry_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "GeometryService.java"
        ).read_text(encoding="utf-8")

        self.assertIn("bbox.span()", timing_source)
        self.assertIn("path.pathSpreadTiles", geometry_source)
        self.assertNotIn("maxSequentialTileDistance", timing_source + geometry_source)

    def test_route_fragility_cutoff_is_config_backed(self) -> None:
        geometry_source = (
            REPO_ROOT
            / "java"
            / "rw_worker"
            / "src"
            / "main"
            / "java"
            / "com"
            / "fpl26"
            / "rw"
            / "GeometryService.java"
        ).read_text(encoding="utf-8")
        feature_source_text = feature_source()

        self.assertIn("routeFragilityDetourRatioMin", feature_source_text)
        self.assertIn("feature_extraction.route_fragility_detour_ratio_min", feature_source_text)
        self.assertIn("evidence.detourRatio > detourRatioMin", geometry_source)
        self.assertNotIn("evidence.detourRatio > 1.0", geometry_source)

    def test_fanout_cluster_score_uses_sink_separability_not_path_fraction(self) -> None:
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

        self.assertIn("sinkClusterScore(Net net)", timing_source)
        self.assertIn("net.getSinkPins()", timing_source)
        self.assertIn("pairwiseTotal", timing_source)
        self.assertIn("/ (double) bbox.span()", timing_source)
        self.assertNotIn("hotNets.get(0).pathCount / (double) pathCount", timing_source)


def feature_source() -> str:
    return (
        REPO_ROOT
        / "java"
        / "rw_worker"
        / "src"
        / "main"
        / "java"
        / "com"
        / "fpl26"
        / "rw"
        / "FeatureService.java"
    ).read_text(encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
