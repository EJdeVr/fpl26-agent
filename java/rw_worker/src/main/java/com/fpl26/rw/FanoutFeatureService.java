package com.fpl26.rw;
import static com.fpl26.rw.CandidateGroupConstants.*;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SiteInst;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.device.Node;
import com.xilinx.rapidwright.device.PIP;
import com.xilinx.rapidwright.device.Site;
import com.xilinx.rapidwright.device.Tile;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
final class FanoutFeatureService {
    FanoutResult compute(
            GroupMapping group,
            RouteBranchResult routeBranches,
            int highFanoutMin,
            EnrichmentOptions options
        ) {
            FanoutResult result = new FanoutResult(
                highFanoutMin,
                options.hotNetEvaluationLimit,
                options.maxEmittedHotNetsPerGroup,
                options.maxHotNetSinkPins,
                options.fanoutDiagnosticEmitLimit
            );
            Map<String, FanoutAccumulator> netsByName = fanoutAccumulators(group, routeBranches);
            result.consideredNetCount = netsByName.size();
            List<HotNetCandidate> hotCandidates = new ArrayList<>();
            for (FanoutAccumulator accumulator : netsByName.values()) {
                Net net = group.resolvedNetsByName.get(accumulator.netName);
                if (net == null) {
                    result.addDiagnostic(
                        new FanoutDiagnostic(
                            group.input.candidateGroupId,
                            accumulator.netName,
                            "net_not_resolved"
                        )
                    );
                    continue;
                }
                boolean clockLike = net.isClockNet();
                int fanout = Math.max(0, net.getFanOut());
                if (clockLike) {
                    result.clockLikeNetCount++;
                    continue;
                }
                result.consideredNonClockNetCount++;
                result.maxFanout = Math.max(result.maxFanout, fanout);
                if (fanout < highFanoutMin) {
                    continue;
                }
                hotCandidates.add(new HotNetCandidate(accumulator, net, fanout));
            }
            hotCandidates.sort(HotNetCandidate.ORDER);
            result.hotNetCount = hotCandidates.size();
            result.hotNetCandidatesCount = hotCandidates.size();
            int evaluationCount = Math.min(options.hotNetEvaluationLimit, hotCandidates.size());
            result.hotNetEvaluationCount = evaluationCount;
            result.hotNetOmittedBeforeSinkScanCount = Math.max(
                0,
                hotCandidates.size() - evaluationCount
            );
            List<HotNetEvidence> hotNets = new ArrayList<>();
            for (int index = 0; index < evaluationCount; index++) {
                HotNetCandidate candidate = hotCandidates.get(index);
                HotNetEvidence evidence = computeHotNetEvidence(
                    group,
                    candidate.accumulator,
                    candidate.net,
                    candidate.fanout,
                    options.maxHotNetSinkPins
                );
                hotNets.add(evidence);
                result.recordHotNetEvidence(evidence);
                result.sinkClusterScoreMax = Math.max(
                    result.sinkClusterScoreMax,
                    evidence.sinkClusterScore
                );
                if ("sampled".equals(evidence.loadGeometryStatus)) {
                    result.addDiagnostic(
                        new FanoutDiagnostic(
                            group.input.candidateGroupId,
                            evidence.netName,
                            "hot_net_sink_scan_limited",
                            false,
                            evidence.fanout,
                            evidence.criticalGroupCoverage,
                            candidate.accumulator.representativePathRankForDiagnostic(),
                            candidate.accumulator.representativeNetIndexForDiagnostic(),
                            evidence.sinkScanLimit,
                            evidence.sinkScanSourceCount,
                            evidence.sinkScanInspectedCount,
                            evidence.sinkScanOmittedCount
                        )
                    );
                }
            }
            for (int index = evaluationCount; index < hotCandidates.size(); index++) {
                HotNetCandidate candidate = hotCandidates.get(index);
                result.addDiagnostic(
                    new FanoutDiagnostic(
                        group.input.candidateGroupId,
                        candidate.accumulator.netName,
                        "hot_net_evaluation_window_omitted",
                        true,
                        candidate.fanout,
                        candidate.accumulator.coverage(),
                        candidate.accumulator.representativePathRankForDiagnostic(),
                        candidate.accumulator.representativeNetIndexForDiagnostic(),
                        -1,
                        -1,
                        -1,
                        -1
                    )
                );
            }
            hotNets.sort(
                Comparator.comparingInt((HotNetEvidence evidence) -> evidence.criticalGroupCoverage)
                    .reversed()
                    .thenComparing(Comparator.comparingInt((HotNetEvidence evidence) -> evidence.fanout).reversed())
                    .thenComparing(Comparator.comparingInt((HotNetEvidence evidence) -> evidence.loadBboxAreaForSort()).reversed())
                    .thenComparing(evidence -> evidence.netName)
            );
            int limit = Math.min(options.maxEmittedHotNetsPerGroup, hotNets.size());
            for (int index = 0; index < limit; index++) {
                result.topHotNets.add(hotNets.get(index));
            }
            result.computedHotNetOmittedByEmitCapCount = Math.max(0, hotNets.size() - limit);
            for (int index = limit; index < hotNets.size(); index++) {
                HotNetEvidence evidence = hotNets.get(index);
                result.addDiagnostic(
                    new FanoutDiagnostic(
                        group.input.candidateGroupId,
                        evidence.netName,
                        "hot_net_cap_omitted",
                        true,
                        evidence.fanout,
                        evidence.criticalGroupCoverage,
                        -1,
                        -1,
                        evidence.sinkScanLimit,
                        evidence.sinkScanSourceCount,
                        evidence.sinkScanInspectedCount,
                        evidence.sinkScanOmittedCount
                    )
                );
            }
            result.sinkClusterScoreMax = PlacementGeometryService.clamp01(result.sinkClusterScoreMax);
            result.diagnostics.sort(
                Comparator.comparing((FanoutDiagnostic diagnostic) -> diagnostic.candidateGroupId)
                    .thenComparing(diagnostic -> diagnostic.netName)
                    .thenComparing(diagnostic -> diagnostic.reason)
            );
            return result;
        }
    private static Map<String, FanoutAccumulator> fanoutAccumulators(
            GroupMapping group,
            RouteBranchResult routeBranches
        ) {
            Map<String, FanoutAccumulator> netsByName = new LinkedHashMap<>();
            for (RouteBranchObservation observation : group.input.routeBranchObservations) {
                FanoutAccumulator accumulator = netsByName.computeIfAbsent(
                    observation.netName,
                    FanoutAccumulator::new
                );
                accumulator.pathRanks.add(observation.pathRank);
                accumulator.representativePathRank = Math.min(
                    accumulator.representativePathRank,
                    observation.pathRank
                );
                accumulator.representativeNetIndex = Math.min(
                    accumulator.representativeNetIndex,
                    observation.netIndex
                );
                if (accumulator.sourcePinName == null || observation.netIndex < accumulator.sourceNetIndex) {
                    accumulator.sourcePinName = observation.sourcePinName;
                    accumulator.sourceNetIndex = observation.netIndex;
                }
            }
            for (RouteBranchEvidence branch : routeBranches.branches) {
                FanoutAccumulator accumulator = netsByName.computeIfAbsent(
                    branch.netName,
                    FanoutAccumulator::new
                );
                accumulator.fromResolvedRouteBranch = true;
                if (accumulator.sourcePinName == null) {
                    accumulator.sourcePinName = branch.sourcePinName;
                }
                accumulator.representativePathRank = Math.min(
                    accumulator.representativePathRank,
                    branch.representativePathRank
                );
            }
            if (netsByName.isEmpty()) {
                for (String netName : CandidateGroupMapper.uniqueOrdered(group.input.orderedNets)) {
                    FanoutAccumulator accumulator = netsByName.computeIfAbsent(
                        netName,
                        FanoutAccumulator::new
                    );
                    accumulator.pathRanks.add(1);
                    accumulator.representativePathRank = 1;
                    accumulator.representativeNetIndex = 0;
                }
            }
            return netsByName;
        }
    private static HotNetEvidence computeHotNetEvidence(
            GroupMapping group,
            FanoutAccumulator accumulator,
            Net net,
            int fanout,
            int maxHotNetSinkPins
        ) {
            List<SinkPoint> sinkPoints = new ArrayList<>();
            BBox loadBbox = new BBox();
            int unresolvedLoadCount = 0;
            List<SitePinInst> sinkPins = net.getSinkPins();
            int sinkScanSourceCount = sinkPins == null ? 0 : sinkPins.size();
            int sinkScanInspectedCount = 0;
            if (sinkPins != null) {
                int scanCount = Math.min(maxHotNetSinkPins, sinkPins.size());
                for (int index = 0; index < scanCount; index++) {
                    SitePinInst sinkPin = sinkPins.get(index);
                    sinkScanInspectedCount++;
                    Tile tile = sinkPin == null ? null : sinkPin.getTile();
                    if (tile == null) {
                        unresolvedLoadCount++;
                        continue;
                    }
                    sinkPoints.add(new SinkPoint(tile.getColumn(), tile.getRow()));
                    loadBbox.include(tile);
                }
            }
            int sinkScanOmittedCount = Math.max(0, sinkScanSourceCount - sinkScanInspectedCount);
            boolean sampledMetricsAreExact = sinkPins != null && sinkScanOmittedCount == 0;
            String loadGeometryStatus;
            String samplingPolicy;
            if (sinkPins == null) {
                loadGeometryStatus = "unavailable";
                samplingPolicy = "sink_pins_unavailable";
            } else if (sinkScanOmittedCount > 0) {
                loadGeometryStatus = "sampled";
                samplingPolicy = "rapidwright_sink_order_prefix";
            } else if (sinkPoints.isEmpty() || !loadBbox.hasAny()) {
                loadGeometryStatus = "unavailable";
                samplingPolicy = "all_sinks";
            } else {
                loadGeometryStatus = "exact";
                samplingPolicy = "all_sinks";
            }
            Integer loadBboxArea = null;
            Coordinate loadCentroid = null;
            String loadGeometryReason = null;
            if (sinkPoints.isEmpty() || !loadBbox.hasAny()) {
                loadGeometryReason = sinkScanOmittedCount > 0
                    ? "no_resolved_sampled_load_tiles"
                    : "no_resolved_load_tiles";
            } else {
                loadBboxArea = loadBbox.areaTiles2();
                loadCentroid = centroidFromSinkPoints(sinkPoints);
            }
            Tile driverTile = fanoutDriverTile(group, accumulator, net);
            String driverTileKey = driverTile == null ? "" : CandidateGroupMapper.tileKey(driverTile);
            Double driverToLoadCentroidDistance = null;
            String driverDistanceReason = null;
            if (driverTile == null) {
                driverDistanceReason = "driver_tile_unavailable";
            } else if (loadCentroid == null) {
                driverDistanceReason = loadGeometryReason;
            } else {
                driverToLoadCentroidDistance = PlacementGeometryService.manhattanDistance(
                    new Coordinate(driverTile.getColumn(), driverTile.getRow()),
                    loadCentroid
                );
            }
            int bboxSpan = loadBbox.hasAny()
                ? Math.max(loadBbox.xmax - loadBbox.xmin, loadBbox.ymax - loadBbox.ymin)
                : 0;
            return new HotNetEvidence(
                accumulator.netName,
                fanout,
                accumulator.coverage(),
                loadBbox,
                loadBboxArea,
                loadCentroid,
                loadGeometryReason,
                driverTileKey,
                driverToLoadCentroidDistance,
                driverDistanceReason,
                sinkClusterScore(sinkPoints, bboxSpan),
                sinkPoints.size(),
                unresolvedLoadCount,
                accumulator.fromResolvedRouteBranch,
                accumulator.sourcePinName == null ? "" : accumulator.sourcePinName,
                loadGeometryStatus,
                maxHotNetSinkPins,
                sinkScanSourceCount,
                sinkScanInspectedCount,
                sinkScanOmittedCount,
                samplingPolicy,
                sampledMetricsAreExact,
                sinkPins != null && sinkScanOmittedCount > 0
            );
        }
    private static Tile fanoutDriverTile(
            GroupMapping group,
            FanoutAccumulator accumulator,
            Net net
        ) {
            if (accumulator.sourcePinName != null) {
                SitePinInst mapped = group.resolvedPinsByName.get(accumulator.sourcePinName);
                if (mapped != null && mapped.getTile() != null) {
                    return mapped.getTile();
                }
            }
            SitePinInst source = net.getSource();
            return source == null ? null : source.getTile();
        }
    private static double sinkClusterScore(List<SinkPoint> sinkPoints, int bboxSpan) {
            if (sinkPoints.size() < 2 || bboxSpan <= 0) {
                return 0.0;
            }
            List<SinkPoint> sortedPoints = new ArrayList<>(sinkPoints);
            sortedPoints.sort(SinkPoint.ORDER);
            SinkPoint[] centers = farthestApartSinkPoints(sortedPoints);
            if (centers[0].distanceTo(centers[1]) == 0) {
                return 0.0;
            }
            List<SinkPoint> firstCluster = new ArrayList<>();
            List<SinkPoint> secondCluster = new ArrayList<>();
            for (SinkPoint point : sortedPoints) {
                int firstDistance = point.distanceTo(centers[0]);
                int secondDistance = point.distanceTo(centers[1]);
                if (firstDistance <= secondDistance) {
                    firstCluster.add(point);
                } else {
                    secondCluster.add(point);
                }
            }
            if (firstCluster.isEmpty() || secondCluster.isEmpty()) {
                return 0.0;
            }
            Coordinate firstCentroid = centroidFromSinkPoints(firstCluster);
            Coordinate secondCentroid = centroidFromSinkPoints(secondCluster);
            double centroidSeparation = PlacementGeometryService.manhattanDistance(firstCentroid, secondCentroid);
            double separationScore = PlacementGeometryService.clamp01(centroidSeparation / (double) bboxSpan);
            double balancePenalty =
                (2.0 * (double) Math.min(firstCluster.size(), secondCluster.size()))
                    / (double) sortedPoints.size();
            double withinSpread = totalCentroidDistance(firstCluster, firstCentroid)
                + totalCentroidDistance(secondCluster, secondCentroid);
            double meanWithinSpread = withinSpread / (double) sortedPoints.size();
            double compactnessPenalty = 1.0 - PlacementGeometryService.clamp01((2.0 * meanWithinSpread) / (double) bboxSpan);
            return PlacementGeometryService.clamp01(separationScore * balancePenalty * compactnessPenalty);
        }
    private static SinkPoint[] farthestApartSinkPoints(List<SinkPoint> sortedPoints) {
            SinkPoint minSum = sortedPoints.get(0);
            SinkPoint maxSum = sortedPoints.get(0);
            SinkPoint minDiff = sortedPoints.get(0);
            SinkPoint maxDiff = sortedPoints.get(0);
            for (SinkPoint point : sortedPoints) {
                int sum = point.x + point.y;
                if (sum < minSum.x + minSum.y) {
                    minSum = point;
                }
                if (sum > maxSum.x + maxSum.y) {
                    maxSum = point;
                }
                int diff = point.x - point.y;
                if (diff < minDiff.x - minDiff.y) {
                    minDiff = point;
                }
                if (diff > maxDiff.x - maxDiff.y) {
                    maxDiff = point;
                }
            }
            return minSum.distanceTo(maxSum) >= minDiff.distanceTo(maxDiff)
                ? new SinkPoint[] { minSum, maxSum }
                : new SinkPoint[] { minDiff, maxDiff };
        }
    private static Coordinate centroidFromSinkPoints(List<SinkPoint> points) {
            double sumX = 0.0;
            double sumY = 0.0;
            for (SinkPoint point : points) {
                sumX += point.x;
                sumY += point.y;
            }
            return new Coordinate(sumX / (double) points.size(), sumY / (double) points.size());
        }
    private static double totalCentroidDistance(List<SinkPoint> points, Coordinate centroid) {
            double total = 0.0;
            for (SinkPoint point : points) {
                total += PlacementGeometryService.manhattanDistance(centroid, new Coordinate(point.x, point.y));
            }
            return total;
        }
}
