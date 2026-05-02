from __future__ import annotations

import json
import unittest
from pathlib import Path

from fpl26_agent.types import FeatureSnapshot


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

        self.assertIn("Map<Node, BranchStep> upstreamByDownstream", timing_source)
        self.assertIn("upstreamByDownstream.put(", timing_source)
        self.assertIn("new BranchStep(upstreamNode, pip)", timing_source)
        self.assertIn("Node currentNode = sinkNode", timing_source)
        self.assertIn(
            "currentNode.getTile().getManhattanDistance(upstreamNode.getTile())",
            timing_source,
        )
        self.assertIn("BranchWalk branchWalk = routedBranchWalk", timing_source)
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
        self.assertIn("hardBlockColumnCrossingSeverity", timing_source)
        self.assertIn("hardBlockCrossingScore", geometry_source)
        self.assertIn("evidence.hardBlockCrossingSeverity", geometry_source)
        self.assertIn("Endpoint hard-block cells are counted by", geometry_source)
        self.assertNotIn("isHardBlockCell", timing_source)
        self.assertNotIn("HPIO", timing_source)
        self.assertNotIn("HDIO", timing_source)
        self.assertNotIn("HRIO", timing_source)

    def test_path_spread_source_uses_selected_branch_bbox_not_whole_multisink_net(self) -> None:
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
        self.assertIn("routedBranchWalk(net, sourceNode, sinkNode)", timing_source)
        self.assertIn("route.boundingBox", timing_source)
        self.assertIn("path.pathSpreadTiles", geometry_source)
        self.assertNotIn("maxSequentialTileDistance", timing_source + geometry_source)
        route_evidence_source = function_body(timing_source, "private static RouteEvidence routeEvidence")
        self.assertNotIn("for (PIP pip : net.getPIPs())", route_evidence_source)

    def test_clock_region_span_uses_coordinate_span_not_unique_region_count(self) -> None:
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

        self.assertIn("ClockRegionSpan", timing_source)
        self.assertIn("clockRegion.getInstanceX()", timing_source)
        self.assertIn("clockRegion.getInstanceY()", timing_source)
        self.assertIn("(maxX - minX) + (maxY - minY)", timing_source)
        self.assertIn("path.clockRegionSpan", geometry_source)
        self.assertNotIn("path.clockRegions.size()", geometry_source)

    def test_congestion_source_uses_branch_route_pressure_not_site_density_only(self) -> None:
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

        self.assertIn("routeTileKeys", timing_source)
        self.assertIn("routePipKeys", timing_source)
        self.assertIn("routePressureSummary", geometry_source)
        self.assertIn("reuseFraction(evidence.routeTileKeys", geometry_source)
        self.assertIn("reuseFraction(evidence.routePipKeys", geometry_source)
        self.assertIn("0.10 * occupancyDensity", geometry_source)
        self.assertNotIn("double congestion = fabricDensity(design, region);", geometry_source)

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
        self.assertIn("detourRatioMin", geometry_source)
        self.assertNotIn("evidence.detourRatio > 1.0", geometry_source)

    def test_route_fragility_source_is_not_detour_fraction_only(self) -> None:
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

        self.assertIn("alternateRoutingRichness", timing_source)
        self.assertIn("routePressure.branchPressure(evidence)", geometry_source)
        self.assertIn("lowAlternateRoutingComponent", geometry_source)
        self.assertIn("clockRegionComponent", geometry_source)
        self.assertIn("fanoutSharedPressure", geometry_source)
        self.assertIn("evidence.hardBlockCrossingSeverity", geometry_source)
        self.assertNotIn("int detoured = 0", geometry_source)
        self.assertNotIn("detoured++", geometry_source)

    def test_feature_snapshot_public_field_names_remain_unchanged(self) -> None:
        schema = json.loads(
            (REPO_ROOT / "schemas" / "feature_snapshot.schema.json").read_text(encoding="utf-8")
        )

        self.assertEqual(
            set(schema["properties"]),
            set(FeatureSnapshot.__dataclass_fields__),
        )
        for field_name in (
            "congestion_score",
            "route_fragility_score",
            "hard_block_crossing_score",
            "path_spread_tiles_mean",
            "path_spread_tiles_max",
            "clock_region_span_mean",
        ):
            self.assertIn(field_name, schema["properties"])
            self.assertIn(field_name, FeatureSnapshot.__dataclass_fields__)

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
        self.assertIn("farthestApartSinkPoints", timing_source)
        self.assertIn("centroidSeparation", timing_source)
        self.assertIn("balancePenalty", timing_source)
        self.assertIn("compactnessPenalty", timing_source)
        self.assertNotIn("pairwiseTotal", timing_source)
        self.assertNotIn("hotNets.get(0).pathCount / (double) pathCount", timing_source)

    def test_fanout_cluster_formula_prefers_two_separable_groups_over_smear(self) -> None:
        separated = sink_cluster_score(
            [(0, 0), (0, 1), (1, 0), (1, 1), (100, 0), (100, 1), (101, 0), (101, 1)]
        )
        smear = sink_cluster_score([(col, 0) for col in range(0, 101, 10)])

        self.assertGreater(separated, 0.65)
        self.assertLess(smear, separated)

    def test_fanout_cluster_formula_degenerate_cases_score_zero(self) -> None:
        self.assertEqual(sink_cluster_score([]), 0.0)
        self.assertEqual(sink_cluster_score([(1, 1)]), 0.0)
        self.assertEqual(sink_cluster_score([(1, 1), (1, 1), (1, 1)]), 0.0)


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


def function_body(source: str, signature: str) -> str:
    start = source.index(signature)
    brace = source.index("{", start)
    depth = 0
    for index in range(brace, len(source)):
        char = source[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return source[start : index + 1]
    raise AssertionError(f"Function body not found: {signature}")


def sink_cluster_score(points: list[tuple[int, int]]) -> float:
    if len(points) < 2:
        return 0.0
    bbox_span = (max(col for col, _ in points) - min(col for col, _ in points)) + (
        max(row for _, row in points) - min(row for _, row in points)
    )
    if bbox_span <= 0:
        return 0.0
    sorted_points = sorted(points)
    first, second = farthest_apart_points(sorted_points)
    if manhattan(first, second) == 0:
        return 0.0
    first_cluster: list[tuple[int, int]] = []
    second_cluster: list[tuple[int, int]] = []
    for point in sorted_points:
        if manhattan(point, first) <= manhattan(point, second):
            first_cluster.append(point)
        else:
            second_cluster.append(point)
    if not first_cluster or not second_cluster:
        return 0.0
    first_centroid = centroid(first_cluster)
    second_centroid = centroid(second_cluster)
    separation_score = bounded(centroid_distance(first_centroid, second_centroid) / bbox_span)
    balance_penalty = 2.0 * min(len(first_cluster), len(second_cluster)) / len(sorted_points)
    within_spread = sum(centroid_distance(first_centroid, point) for point in first_cluster) + sum(
        centroid_distance(second_centroid, point) for point in second_cluster
    )
    mean_within_spread = within_spread / len(sorted_points)
    compactness_penalty = 1.0 - bounded((2.0 * mean_within_spread) / bbox_span)
    return bounded(separation_score * balance_penalty * compactness_penalty)


def farthest_apart_points(points: list[tuple[int, int]]) -> tuple[tuple[int, int], tuple[int, int]]:
    best = (points[0], points[1])
    best_distance = manhattan(*best)
    for left_index, left in enumerate(points):
        for right in points[left_index + 1 :]:
            distance = manhattan(left, right)
            if distance > best_distance:
                best = (left, right)
                best_distance = distance
    return best


def centroid(points: list[tuple[int, int]]) -> tuple[float, float]:
    return (
        sum(col for col, _ in points) / len(points),
        sum(row for _, row in points) / len(points),
    )


def manhattan(left: tuple[int, int], right: tuple[int, int]) -> int:
    return abs(left[0] - right[0]) + abs(left[1] - right[1])


def centroid_distance(left: tuple[float, float], right: tuple[float, float] | tuple[int, int]) -> float:
    return abs(left[0] - right[0]) + abs(left[1] - right[1])


def bounded(value: float) -> float:
    return max(0.0, min(1.0, value))


if __name__ == "__main__":
    unittest.main()
