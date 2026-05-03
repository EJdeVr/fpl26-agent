package com.fpl26.rw;

import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.device.ClockRegion;
import com.xilinx.rapidwright.device.Node;
import com.xilinx.rapidwright.device.PIP;
import com.xilinx.rapidwright.device.Tile;

import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

public final class TimingGraphService {
    private static final int ALTERNATE_ROUTING_SAMPLE_LIMIT = 32;

    /*
     * Source provenance:
     * - Critical-object and high-fanout mechanics are adapted from the Apache-2.0
     *   Xilinx/fpl26_optimization_contest VivadoMCP get_critical_high_fanout_nets
     *   and extract_critical_path_cells / extract_critical_path_pins-style tools.
     * - Vivado supplies the contest-clock path identity and path delay split.
     *   RapidWright supplies only support data around those objects: routed PIPs,
     *   placement tiles, clock regions, fanout, and resource classifications.
     */
    public CriticalPathSummary extractCriticalPathSummary(
        Design design,
        int criticalPathCount,
        int highFanoutMin,
        int detourTopN,
        List<ContestPath> contestPaths
    ) {
        Map<Net, RoutedNetGraph> routedNetGraphs = new HashMap<>();
        List<CriticalPathEvidence> paths = collectContestTimingPaths(
            design,
            criticalPathCount,
            highFanoutMin,
            routedNetGraphs,
            contestPaths
        );
        Map<String, Set<Integer>> netPathIds = new HashMap<>();
        Map<String, Set<Integer>> cellPathIds = new HashMap<>();
        Map<String, NetEvidence> netEvidence = new HashMap<>();
        Map<String, Integer> endpointTypeCounts = new LinkedHashMap<>();
        double netFractionTotal = 0.0;
        double logicFractionTotal = 0.0;
        int pathsWithHardBlockInvolvement = 0;

        for (CriticalPathEvidence path : paths) {
            netFractionTotal += path.netDelayFraction;
            logicFractionTotal += path.logicDelayFraction;
            if (path.hasHardBlockInvolvement) {
                pathsWithHardBlockInvolvement++;
            }
            for (String netName : path.netNames) {
                netPathIds.computeIfAbsent(netName, ignored -> new HashSet<>()).add(path.pathIndex);
            }
            for (String cellName : path.cellNames) {
                cellPathIds.computeIfAbsent(cellName, ignored -> new HashSet<>()).add(path.pathIndex);
            }
            for (String cellName : path.endpointCellNames) {
                Cell cell = design.getCell(cellName);
                incrementEndpointType(endpointTypeCounts, classifyCell(cell));
            }
            for (NetEvidence evidence : path.netEvidence) {
                NetEvidence previous = netEvidence.get(evidence.netName);
                if (previous == null || evidence.detourRatio > previous.detourRatio) {
                    netEvidence.put(evidence.netName, evidence);
                }
            }
        }

        List<NetEvidence> sortedNets = new ArrayList<>(netEvidence.values());
        sortedNets.sort(
            Comparator.comparingDouble((NetEvidence evidence) -> evidence.detourRatio)
                .reversed()
                .thenComparing(evidence -> evidence.netName)
        );
        int detourLimit = Math.min(detourTopN, sortedNets.size());
        double topDetourTotal = 0.0;
        for (int index = 0; index < detourLimit; index++) {
            topDetourTotal += sortedNets.get(index).detourRatio;
        }

        int sharedNetCount = countRepeatedObjects(netPathIds);
        int sharedCellCount = countRepeatedObjects(cellPathIds);
        int maxSharedNetPathCount = maxPathCount(netPathIds);
        int maxSharedCellPathCount = maxPathCount(cellPathIds);
        List<NetEvidence> hotNets = new ArrayList<>();
        for (NetEvidence evidence : netEvidence.values()) {
            if (evidence.fanout >= highFanoutMin && !evidence.clockLike) {
                hotNets.add(
                    new NetEvidence(
                        evidence.netName,
                        evidence.fanout,
                        evidence.detourRatio,
                        evidence.routedPathLength,
                        evidence.directTileDistance,
                        evidence.clockLike,
                        netPathIds.getOrDefault(evidence.netName, Collections.emptySet()).size(),
                        evidence.sinkClusterScore,
                        evidence.hardBlockCrossingSeverity,
                        evidence.clockRegionSpan,
                        evidence.alternateRoutingRichness,
                        evidence.routeTileKeys,
                        evidence.routePipKeys
                    )
                );
            }
        }
        hotNets.sort(
            Comparator.comparingInt((NetEvidence evidence) -> evidence.pathCount)
                .reversed()
                .thenComparing(Comparator.comparingInt((NetEvidence evidence) -> evidence.fanout).reversed())
                .thenComparing(evidence -> evidence.netName)
        );

        int pathCount = paths.size();
        int maxHotNetFanout = 0;
        double fanoutClusterScore = 0.0;
        double fanoutClusterScoreMax = 0.0;
        if (!hotNets.isEmpty()) {
            double sinkSeparabilityTotal = 0.0;
            for (NetEvidence evidence : hotNets) {
                maxHotNetFanout = Math.max(maxHotNetFanout, evidence.fanout);
                sinkSeparabilityTotal += evidence.sinkClusterScore;
                fanoutClusterScoreMax = Math.max(fanoutClusterScoreMax, evidence.sinkClusterScore);
            }
            fanoutClusterScore = bounded(sinkSeparabilityTotal / (double) hotNets.size());
            fanoutClusterScoreMax = bounded(fanoutClusterScoreMax);
        }
        return new CriticalPathSummary(
            "vivado_contest_paths",
            pathCount,
            pathCount == 0 ? 0.0 : netFractionTotal / (double) pathCount,
            pathCount == 0 ? 0.0 : logicFractionTotal / (double) pathCount,
            sharedNetCount,
            sharedCellCount,
            maxSharedNetPathCount,
            maxSharedCellPathCount,
            sortedNets.isEmpty() ? 0.0 : sortedNets.get(0).detourRatio,
            detourLimit == 0 ? 0.0 : topDetourTotal / (double) detourLimit,
            hotNets.size(),
            maxHotNetFanout,
            fanoutClusterScore,
            fanoutClusterScoreMax,
            pathsWithHardBlockInvolvement,
            sortedNets,
            Collections.unmodifiableList(paths),
            Collections.unmodifiableMap(endpointTypeCounts)
        );
    }

    private static List<CriticalPathEvidence> collectContestTimingPaths(
        Design design,
        int criticalPathCount,
        int highFanoutMin,
        Map<Net, RoutedNetGraph> routedNetGraphs,
        List<ContestPath> contestPaths
    ) {
        if (contestPaths == null || contestPaths.isEmpty()) {
            throw new IllegalStateException("Vivado contest critical-path evidence is required");
        }
        List<ContestPath> sorted = new ArrayList<>(contestPaths);
        sorted.sort(
            Comparator.comparingInt((ContestPath path) -> path.pathIndex)
                .thenComparing(path -> path.startpointPin)
                .thenComparing(path -> path.endpointPin)
        );
        List<CriticalPathEvidence> paths = new ArrayList<>();
        int limit = Math.min(criticalPathCount, sorted.size());
        for (int index = 0; index < limit; index++) {
            paths.add(fromContestPath(design, sorted.get(index), highFanoutMin, routedNetGraphs));
        }
        if (paths.isEmpty()) {
            throw new IllegalStateException("Vivado contest critical-path evidence produced no paths");
        }
        return paths;
    }

    private static CriticalPathEvidence fromContestPath(
        Design design,
        ContestPath contestPath,
        int highFanoutMin,
        Map<Net, RoutedNetGraph> routedNetGraphs
    ) {
        Set<String> netNames = new HashSet<>(contestPath.netNames);
        Set<String> cellNames = new HashSet<>(contestPath.cellNames);
        List<NetEvidence> netEvidence = new ArrayList<>();
        boolean hasHardBlockInvolvement = false;
        BoundingBox bbox = new BoundingBox();
        Set<String> clockRegions = new HashSet<>();
        ClockRegionSpan clockRegionSpan = new ClockRegionSpan();

        for (String cellName : contestPath.cellNames) {
            Cell cell = design.getCell(cellName);
            Tile tile = cell == null ? null : cell.getTile();
            includeTileEvidence(bbox, clockRegions, clockRegionSpan, tile);
        }

        List<String> orderedNets = contestPath.netNames;
        for (int netIndex = 0; netIndex < orderedNets.size(); netIndex++) {
            String netName = orderedNets.get(netIndex);
            Net net = resolveContestNet(design, contestPath, netIndex);
            RouteEvidence route = routeEvidence(
                design,
                net,
                contestPath,
                netIndex,
                routedNetGraphs
            );
            bbox.include(route.boundingBox);
            clockRegions.addAll(route.clockRegions);
            clockRegionSpan.include(route.clockRegionSpan);
            hasHardBlockInvolvement = hasHardBlockInvolvement || route.hasHardBlockInvolvement;
            int fanout = Math.max(0, net.getFanOut());
            boolean clockLike = isClockLike(net);
            netEvidence.add(
                new NetEvidence(
                    netName,
                    fanout,
                    route.detourRatio,
                    route.routedPathLength,
                    route.directTileDistance,
                    clockLike,
                    1,
                    fanout >= highFanoutMin && !clockLike ? sinkClusterScore(net) : 0.0,
                    route.hardBlockCrossingSeverity,
                    route.clockRegionSpan.span(),
                    route.alternateRoutingRichness,
                    route.routeTileKeys,
                    route.routePipKeys
                )
            );
        }

        double totalDelay = contestPath.netDelayNs + contestPath.logicDelayNs;
        double netFraction = totalDelay <= 0.0 ? 0.0 : bounded(contestPath.netDelayNs / totalDelay);
        double logicFraction = totalDelay <= 0.0 ? 0.0 : bounded(contestPath.logicDelayNs / totalDelay);
        return new CriticalPathEvidence(
            contestPath.pathIndex,
            netFraction,
            logicFraction,
            bbox.span(),
            hasHardBlockInvolvement,
            bbox,
            clockRegions,
            clockRegionSpan.span(),
            netNames,
            cellNames,
            endpointCellNames(design, contestPath),
            netEvidence
        );
    }

    private static RouteEvidence routeEvidence(
        Design design,
        Net net,
        ContestPath contestPath,
        int netIndex,
        Map<Net, RoutedNetGraph> routedNetGraphs
    ) {
        if (net.getPIPs().isEmpty()) {
            return zeroPipBranchEvidence(
                design,
                net,
                explicitBranchPinName(contestPath.netSourcePinNames, netIndex),
                explicitBranchPinName(contestPath.netSinkPinNames, netIndex)
            );
        }
        BoundingBox bbox = new BoundingBox();
        Set<String> clockRegions = new HashSet<>();
        SitePinInst sourcePin = null;
        Node sourceNode = null;
        Tile sourceTile = null;
        SitePinInst sinkPin = null;
        Node sinkNode = null;
        Tile sinkTile = null;
        BranchWalk branchWalk = null;
        RoutedNetGraph routedNetGraph = routedNetGraphs.computeIfAbsent(net, RoutedNetGraph::new);
        List<SitePinInst> sinkCandidates = branchSinkPinCandidates(design, net, contestPath, netIndex);
        for (SitePinInst sourceCandidate : branchSourcePinCandidates(design, net, contestPath, netIndex)) {
            Node candidateSourceNode = connectedNode(sourceCandidate);
            Tile candidateSourceTile = nodeTile(candidateSourceNode);
            if (candidateSourceNode == null || candidateSourceTile == null) {
                continue;
            }
            sourcePin = sourceCandidate;
            sourceNode = candidateSourceNode;
            sourceTile = candidateSourceTile;
            for (SitePinInst candidate : sinkCandidates) {
                Node candidateNode = connectedNode(candidate);
                Tile candidateTile = nodeTile(candidateNode);
                if (candidateNode == null || candidateTile == null) {
                    continue;
                }
                BranchWalk candidateWalk = routedBranchWalk(routedNetGraph, candidateSourceNode, candidateNode);
                if (candidateWalk != null) {
                    sourcePin = sourceCandidate;
                    sourceNode = candidateSourceNode;
                    sourceTile = candidateSourceTile;
                    sinkPin = candidate;
                    sinkNode = candidateNode;
                    sinkTile = candidateTile;
                    branchWalk = candidateWalk;
                    break;
                }
            }
            if (branchWalk != null) {
                break;
            }
        }
        if (sourcePin == null || sourceNode == null || sourceTile == null) {
            throw new IllegalStateException(
                "Selected contest branch evidence unavailable for net " + net.getName()
                    + ": source connected node could not be resolved"
            );
        }
        if (sinkPin == null || sinkNode == null || sinkTile == null || branchWalk == null) {
            throw new IllegalStateException(
                "Selected contest branch evidence unavailable for net " + net.getName()
                    + ": routed node chain from selected branch sink to source could not be resolved"
            );
        }
        ClockRegionSpan clockRegionSpan = new ClockRegionSpan();
        includeTileEvidence(bbox, clockRegions, clockRegionSpan, sourceTile);
        includeTileEvidence(bbox, clockRegions, clockRegionSpan, sinkTile);
        Set<String> routeTileKeys = new HashSet<>();
        Set<String> routePipKeys = new HashSet<>();
        for (Node node : branchWalk.nodes) {
            Tile nodeTile = nodeTile(node);
            includeTileEvidence(bbox, clockRegions, clockRegionSpan, nodeTile);
            if (nodeTile != null) {
                routeTileKeys.add(tileKey(nodeTile));
            }
        }
        for (PIP pip : branchWalk.pips) {
            Tile tile = pip.getTile();
            includeTileEvidence(bbox, clockRegions, clockRegionSpan, tile);
            if (tile != null) {
                routeTileKeys.add(tileKey(tile));
            }
            routePipKeys.add(pipKey(pip));
        }
        double hardBlockCrossingSeverity = hardBlockColumnCrossingSeverity(branchWalk.pips);
        int directDistance = sourceTile.getManhattanDistance(sinkTile);
        int routedPathLength = branchWalk.routedPathLength;
        double ratio = routedPathLength == 0
            ? 1.0
            : Math.max(1.0, (double) routedPathLength / (double) Math.max(1, directDistance));
        return new RouteEvidence(
            ratio,
            routedPathLength,
            directDistance,
            hardBlockCrossingSeverity > 0.0,
            bbox,
            clockRegions,
            clockRegionSpan,
            hardBlockCrossingSeverity,
            alternateRoutingRichness(branchWalk.nodes),
            routeTileKeys,
            routePipKeys
        );
    }

    private static RouteEvidence zeroPipBranchEvidence(
        Design design,
        Net net,
        String sourcePinName,
        String sinkPinName
    ) {
        Cell sourceCell = design.getCell(cellNameFromPin(sourcePinName));
        Cell sinkCell = design.getCell(cellNameFromPin(sinkPinName));
        Tile sourceTile = sourceCell == null ? null : sourceCell.getTile();
        Tile sinkTile = sinkCell == null ? null : sinkCell.getTile();
        if (sourceTile == null || sinkTile == null) {
            throw new IllegalStateException(
                "Selected contest branch evidence unavailable for net " + net.getName()
                    + ": zero-PIP branch source/sink cell tiles could not be resolved"
            );
        }
        BoundingBox bbox = new BoundingBox();
        Set<String> clockRegions = new HashSet<>();
        ClockRegionSpan clockRegionSpan = new ClockRegionSpan();
        includeTileEvidence(bbox, clockRegions, clockRegionSpan, sourceTile);
        includeTileEvidence(bbox, clockRegions, clockRegionSpan, sinkTile);
        Set<String> routeTileKeys = new HashSet<>();
        routeTileKeys.add(tileKey(sourceTile));
        routeTileKeys.add(tileKey(sinkTile));
        return new RouteEvidence(
            1.0,
            0,
            sourceTile.getManhattanDistance(sinkTile),
            false,
            bbox,
            clockRegions,
            clockRegionSpan,
            0.0,
            0.0,
            routeTileKeys,
            Collections.emptySet()
        );
    }

    /*
     * Adapted from the official Apache-2.0 contest analyze_net_detour
     * primitive: build an end-node -> start-node map from net.getPIPs(), walk
     * the routed chain from the selected sink node back to the source node, and
     * sum tile-to-tile Manhattan distances along that actual route.
     */
    private static int routedBranchLength(Net net, Node sourceNode, Node sinkNode) {
        BranchWalk branchWalk = routedBranchWalk(net, sourceNode, sinkNode);
        return branchWalk == null ? -1 : branchWalk.routedPathLength;
    }

    private static BranchWalk routedBranchWalk(Net net, Node sourceNode, Node sinkNode) {
        return routedBranchWalk(new RoutedNetGraph(net), sourceNode, sinkNode);
    }

    private static BranchWalk routedBranchWalk(RoutedNetGraph routedNetGraph, Node sourceNode, Node sinkNode) {
        if (sourceNode == null || sinkNode == null) {
            return null;
        }
        if (routedNetGraph.ambiguous) {
            return null;
        }
        if (sourceNode.equals(sinkNode)) {
            List<Node> nodes = new ArrayList<>();
            nodes.add(sourceNode);
            return new BranchWalk(Collections.emptyList(), nodes, 0);
        }
        int routedPathLength = 0;
        Node currentNode = sinkNode;
        Set<Node> visited = new HashSet<>();
        List<PIP> pips = new ArrayList<>();
        List<Node> nodes = new ArrayList<>();
        nodes.add(currentNode);
        while (!currentNode.equals(sourceNode)) {
            if (!visited.add(currentNode)) {
                return null;
            }
            BranchStep step = routedNetGraph.upstreamByDownstream.get(currentNode);
            if (step == null) {
                return null;
            }
            Node upstreamNode = step.upstreamNode;
            if (upstreamNode == null || currentNode.getTile() == null || upstreamNode.getTile() == null) {
                return null;
            }
            routedPathLength += currentNode.getTile().getManhattanDistance(upstreamNode.getTile());
            pips.add(step.pip);
            currentNode = upstreamNode;
            nodes.add(currentNode);
        }
        return new BranchWalk(pips, nodes, routedPathLength);
    }

    private static Node connectedNode(SitePinInst pin) {
        return pin == null ? null : pin.getConnectedNode();
    }

    private static Net resolveContestNet(
        Design design,
        ContestPath contestPath,
        int netIndex
    ) {
        String netName = contestPath.netNames.get(netIndex);
        Net net = design.getNet(netName);
        if (net != null && !net.getPIPs().isEmpty() && !net.getPins().isEmpty()) {
            return net;
        }
        if (net != null && net.getPIPs().isEmpty()) {
            return net;
        }
        SitePinInst sourcePin = sitePinFromVivadoPinAnyNet(
            design,
            explicitBranchPinName(contestPath.netSourcePinNames, netIndex)
        );
        if (sourcePin == null) {
            sourcePin = uniqueAnyNetPinForCell(
                design,
                explicitBranchPinName(contestPath.netSourcePinNames, netIndex),
                true
            );
        }
        SitePinInst sinkPin = sitePinFromVivadoPinAnyNet(
            design,
            explicitBranchPinName(contestPath.netSinkPinNames, netIndex)
        );
        if (sinkPin == null) {
            sinkPin = uniqueAnyNetPinForCell(
                design,
                explicitBranchPinName(contestPath.netSinkPinNames, netIndex),
                false
            );
        }
        Net sourceNet = sourcePin == null ? null : sourcePin.getNet();
        Net sinkNet = sinkPin == null ? null : sinkPin.getNet();
        if (net != null && (sourceNet == null || sourceNet.equals(net)) && (sinkNet == null || sinkNet.equals(net))) {
            return net;
        }
        if (sourceNet != null) {
            return sourceNet;
        }
        if (sinkNet != null && sourceNet == null) {
            return sinkNet;
        }
        throw new IllegalStateException(
            "Selected contest branch evidence unavailable: RapidWright net not found for "
                + netName
                + " and branch pins could not resolve a unique routed net"
        );
    }

    /*
     * Sink-cluster separability is pure geometry: placed sink tile locations are
     * split into two deterministic clusters seeded by the farthest-apart tiles.
     * The normalized centroid separation is reduced by cluster imbalance and
     * within-cluster spread. This keeps the score in [0, 1] without introducing
     * a policy threshold. Empty, single-location, and unplaced cases return 0.0.
     */
    private static double sinkClusterScore(Net net) {
        List<SinkPoint> sinkPoints = new ArrayList<>();
        BoundingBox bbox = new BoundingBox();
        for (SitePinInst sinkPin : net.getSinkPins()) {
            Tile tile = sinkPin == null ? null : sinkPin.getTile();
            if (tile == null) {
                continue;
            }
            sinkPoints.add(new SinkPoint(tile.getColumn(), tile.getRow()));
            bbox.include(tile);
        }
        if (sinkPoints.size() < 2 || !bbox.hasTiles() || bbox.span() == 0) {
            return 0.0;
        }
        return sinkClusterScore(sinkPoints, bbox.span());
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

        Centroid firstCentroid = centroid(firstCluster);
        Centroid secondCentroid = centroid(secondCluster);
        double centroidSeparation = firstCentroid.distanceTo(secondCentroid);
        double separationScore = bounded(centroidSeparation / (double) bboxSpan);
        double balancePenalty =
            (2.0 * (double) Math.min(firstCluster.size(), secondCluster.size()))
                / (double) sortedPoints.size();
        double withinSpread = totalCentroidDistance(firstCluster, firstCentroid)
            + totalCentroidDistance(secondCluster, secondCentroid);
        double meanWithinSpread = withinSpread / (double) sortedPoints.size();
        double compactnessPenalty = 1.0 - bounded((2.0 * meanWithinSpread) / (double) bboxSpan);
        return bounded(separationScore * balancePenalty * compactnessPenalty);
    }

    private static SinkPoint[] farthestApartSinkPoints(List<SinkPoint> sortedPoints) {
        SinkPoint minSum = sortedPoints.get(0);
        SinkPoint maxSum = sortedPoints.get(0);
        SinkPoint minDiff = sortedPoints.get(0);
        SinkPoint maxDiff = sortedPoints.get(0);
        for (SinkPoint point : sortedPoints) {
            int sum = point.col + point.row;
            if (sum < minSum.col + minSum.row) {
                minSum = point;
            }
            if (sum > maxSum.col + maxSum.row) {
                maxSum = point;
            }
            int diff = point.col - point.row;
            if (diff < minDiff.col - minDiff.row) {
                minDiff = point;
            }
            if (diff > maxDiff.col - maxDiff.row) {
                maxDiff = point;
            }
        }
        return minSum.distanceTo(maxSum) >= minDiff.distanceTo(maxDiff)
            ? new SinkPoint[] { minSum, maxSum }
            : new SinkPoint[] { minDiff, maxDiff };
    }

    private static Centroid centroid(List<SinkPoint> points) {
        double colTotal = 0.0;
        double rowTotal = 0.0;
        for (SinkPoint point : points) {
            colTotal += point.col;
            rowTotal += point.row;
        }
        return new Centroid(
            colTotal / (double) points.size(),
            rowTotal / (double) points.size()
        );
    }

    private static double totalCentroidDistance(List<SinkPoint> points, Centroid centroid) {
        double total = 0.0;
        for (SinkPoint point : points) {
            total += centroid.distanceTo(point);
        }
        return total;
    }

    private static Tile nodeTile(Node node) {
        return node == null ? null : node.getTile();
    }

    private static List<SitePinInst> branchSourcePinCandidates(
        Design design,
        Net net,
        ContestPath contestPath,
        int netIndex
    ) {
        String pinName = explicitBranchPinName(contestPath.netSourcePinNames, netIndex);
        List<SitePinInst> candidates = new ArrayList<>();
        SitePinInst pin = sitePinFromVivadoPin(design, net, pinName);
        SitePinInst preferredPin = null;
        if (pin != null && pin.isOutPin()) {
            preferredPin = pin;
            addUniqueSitePin(candidates, pin);
        }
        String cellName = cellNameFromPin(pinName);
        Cell cell = cellName == null ? null : design.getCell(cellName);
        if (cell != null && cell.getSiteInst() != null) {
            for (SitePinInst candidate : net.getPins()) {
                if (cell.getSiteInst().equals(candidate.getSiteInst()) && candidate.isOutPin()) {
                    addUniqueSitePin(candidates, candidate);
                }
            }
        }
        if (candidates.size() > 1) {
            List<SitePinInst> alternates = new ArrayList<>(candidates);
            alternates.sort(Comparator.comparing(SitePinInst::getName));
            candidates = new ArrayList<>();
            if (preferredPin != null && alternates.remove(preferredPin)) {
                candidates.add(preferredPin);
            }
            candidates.addAll(alternates);
        }
        if (candidates.isEmpty()) {
            throw new IllegalStateException(
                "Selected contest branch evidence unavailable for net " + net.getName()
                    + ": Vivado branch source pin " + pinName
                    + " could not be mapped to a RapidWright SitePinInst"
            );
        }
        return candidates;
    }

    private static SitePinInst branchSinkPin(
        Design design,
        Net net,
        ContestPath contestPath,
        int netIndex
    ) {
        String pinName = explicitBranchPinName(contestPath.netSinkPinNames, netIndex);
        SitePinInst pin = sitePinFromVivadoPin(design, net, pinName);
        if (pin != null && !pin.isOutPin()) {
            return pin;
        }
        SitePinInst fromSinkCell = uniqueSitePinForCell(design, net, pinName, false);
        if (fromSinkCell != null) {
            return fromSinkCell;
        }
        throw new IllegalStateException(
            "Selected contest branch evidence unavailable for net " + net.getName()
                + ": Vivado branch sink pin " + pinName
            + " could not be mapped to a RapidWright SitePinInst"
        );
    }

    private static List<SitePinInst> branchSinkPinCandidates(
        Design design,
        Net net,
        ContestPath contestPath,
        int netIndex
    ) {
        String pinName = explicitBranchPinName(contestPath.netSinkPinNames, netIndex);
        List<SitePinInst> candidates = new ArrayList<>();
        SitePinInst pin = sitePinFromVivadoPin(design, net, pinName);
        if (pin != null && !pin.isOutPin()) {
            candidates.add(pin);
        }
        String cellName = cellNameFromPin(pinName);
        Cell cell = cellName == null ? null : design.getCell(cellName);
        if (cell != null && cell.getSiteInst() != null) {
            for (SitePinInst candidate : net.getPins()) {
                if (
                    cell.getSiteInst().equals(candidate.getSiteInst())
                        && !candidate.isOutPin()
                        && !candidates.contains(candidate)
                ) {
                    candidates.add(candidate);
                }
            }
        }
        candidates.sort(Comparator.comparing(SitePinInst::getName));
        if (candidates.isEmpty()) {
            throw new IllegalStateException(
                "Selected contest branch evidence unavailable for net " + net.getName()
                    + ": Vivado branch sink pin " + pinName
                    + " could not be mapped to a RapidWright SitePinInst"
            );
        }
        return candidates;
    }

    private static void addUniqueSitePin(List<SitePinInst> pins, SitePinInst pin) {
        if (pin != null && !pins.contains(pin)) {
            pins.add(pin);
        }
    }

    private static String explicitBranchPinName(List<String> branchPinNames, int netIndex) {
        if (netIndex < 0 || netIndex >= branchPinNames.size()) {
            return null;
        }
        return branchPinNames.get(netIndex);
    }

    private static SitePinInst uniqueSitePinForCell(
        Design design,
        Net net,
        String vivadoPinName,
        boolean wantOutPin
    ) {
        String cellName = cellNameFromPin(vivadoPinName);
        Cell cell = cellName == null ? null : design.getCell(cellName);
        if (cell == null || cell.getSiteInst() == null) {
            return null;
        }
        SitePinInst match = null;
        List<String> candidateNames = new ArrayList<>();
        for (SitePinInst candidate : net.getPins()) {
            if (cell.getSiteInst().equals(candidate.getSiteInst()) && candidate.isOutPin() == wantOutPin) {
                candidateNames.add(candidate.getName());
                if (match != null && !match.equals(candidate)) {
                    throw new IllegalStateException(
                        "Contest detour evidence unavailable for net " + net.getName()
                            + ": Vivado branch pin " + vivadoPinName
                            + " maps to multiple RapidWright site pins "
                            + candidateNames
                    );
                }
                match = candidate;
            }
        }
        return match;
    }

    private static SitePinInst uniqueAnyNetPinForCell(
        Design design,
        String vivadoPinName,
        boolean wantOutPin
    ) {
        String cellName = cellNameFromPin(vivadoPinName);
        Cell cell = cellName == null ? null : design.getCell(cellName);
        if (cell == null || cell.getSiteInst() == null) {
            return null;
        }
        SitePinInst match = null;
        for (SitePinInst candidate : cell.getSiteInst().getSitePinInsts()) {
            if (candidate.getNet() == null || candidate.isOutPin() != wantOutPin) {
                continue;
            }
            if (match != null && !match.equals(candidate)) {
                return null;
            }
            match = candidate;
        }
        return match;
    }

    private static SitePinInst sitePinFromVivadoPin(Design design, Net net, String pinName) {
        if (pinName == null) {
            return null;
        }
        String cellName = cellNameFromPin(pinName);
        String logicalPinName = logicalPinName(pinName);
        Cell cell = cellName == null ? null : design.getCell(cellName);
        if (cell != null && logicalPinName != null) {
            SitePinInst fromCell = safeSitePinFromLogicalPin(cell, logicalPinName);
            if (isNetPin(net, fromCell)) {
                return fromCell;
            }
            SitePinInst fromPhysical = sitePinFromPhysicalMapping(cell, logicalPinName);
            if (isNetPin(net, fromPhysical)) {
                return fromPhysical;
            }
        }
        Tile tile = cell == null ? null : cell.getTile();
        for (SitePinInst candidate : net.getPins()) {
            if (tile != null && tile.equals(candidate.getTile())) {
                if (logicalPinName == null || logicalPinName.equals(candidate.getName())
                    || logicalPinName.equals(candidate.getSitePinName())) {
                    return candidate;
                }
            }
        }
        return null;
    }

    private static SitePinInst sitePinFromVivadoPinAnyNet(Design design, String pinName) {
        if (pinName == null) {
            return null;
        }
        String cellName = cellNameFromPin(pinName);
        String logicalPinName = logicalPinName(pinName);
        Cell cell = cellName == null ? null : design.getCell(cellName);
        if (cell == null || logicalPinName == null) {
            return null;
        }
        SitePinInst fromCell = safeSitePinFromLogicalPin(cell, logicalPinName);
        if (fromCell != null && fromCell.getNet() != null) {
            return fromCell;
        }
        SitePinInst fromPhysical = sitePinFromPhysicalMapping(cell, logicalPinName);
        if (fromPhysical != null && fromPhysical.getNet() != null) {
            return fromPhysical;
        }
        return null;
    }

    private static SitePinInst safeSitePinFromLogicalPin(Cell cell, String logicalPinName) {
        try {
            return cell.getSitePinFromLogicalPin(logicalPinName, Collections.emptyList());
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static SitePinInst sitePinFromPhysicalMapping(Cell cell, String logicalPinName) {
        if (cell.getSiteInst() == null) {
            return null;
        }
        String physicalPinName;
        try {
            physicalPinName = cell.getPhysicalPinMapping(logicalPinName);
        } catch (RuntimeException ignored) {
            physicalPinName = null;
        }
        if (physicalPinName != null) {
            SitePinInst pin = cell.getSiteInst().getSitePinInst(physicalPinName);
            if (pin != null) {
                return pin;
            }
            pin = sitePinFromSiteWireName(cell, safeSiteWireNameFromPhysicalPin(cell, physicalPinName));
            if (pin != null) {
                return pin;
            }
            pin = sitePinFromSiteWireNet(cell, safeSiteWireNameFromPhysicalPin(cell, physicalPinName));
            if (pin != null) {
                return pin;
            }
        }
        SitePinInst pin = sitePinFromSiteWireName(cell, safeSiteWireNameFromLogicalPin(cell, logicalPinName));
        if (pin != null) {
            return pin;
        }
        pin = sitePinFromSiteWireNet(cell, safeSiteWireNameFromLogicalPin(cell, logicalPinName));
        if (pin != null) {
            return pin;
        }
        try {
            for (String sitePinName : cell.getAllCorrespondingSitePinNames(logicalPinName)) {
                pin = cell.getSiteInst().getSitePinInst(sitePinName);
                if (pin != null) {
                    return pin;
                }
            }
        } catch (RuntimeException ignored) {
            return null;
        }
        return null;
    }

    private static SitePinInst sitePinFromSiteWireName(Cell cell, String siteWireName) {
        if (cell.getSiteInst() == null || siteWireName == null) {
            return null;
        }
        return cell.getSiteInst().getSitePinInst(siteWireName);
    }

    private static String safeSiteWireNameFromPhysicalPin(Cell cell, String physicalPinName) {
        try {
            return cell.getSiteWireNameFromPhysicalPin(physicalPinName);
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static String safeSiteWireNameFromLogicalPin(Cell cell, String logicalPinName) {
        try {
            return cell.getSiteWireNameFromLogicalPin(logicalPinName);
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static SitePinInst sitePinFromSiteWireNet(Cell cell, String siteWireName) {
        if (cell.getSiteInst() == null || siteWireName == null) {
            return null;
        }
        Net net = cell.getSiteInst().getNetFromSiteWire(siteWireName);
        if (net == null) {
            return null;
        }
        SitePinInst match = null;
        for (SitePinInst candidate : cell.getSiteInst().getSitePinInsts()) {
            if (!net.equals(candidate.getNet())) {
                continue;
            }
            if (match != null && !match.equals(candidate)) {
                return null;
            }
            match = candidate;
        }
        return match;
    }

    private static boolean isNetPin(Net net, SitePinInst pin) {
        return pin != null && pin.getNet() != null && pin.getNet().equals(net);
    }

    private static String logicalPinName(String pinName) {
        if (pinName == null) {
            return null;
        }
        int slash = pinName.lastIndexOf('/');
        if (slash < 0 || slash == pinName.length() - 1) {
            return null;
        }
        return pinName.substring(slash + 1);
    }

    private static Set<String> endpointCellNames(Design design, ContestPath contestPath) {
        Set<String> endpoints = new HashSet<>();
        addEndpointCellName(design, endpoints, cellNameFromPin(contestPath.startpointPin));
        addEndpointCellName(design, endpoints, cellNameFromPin(contestPath.endpointPin));
        if (endpoints.isEmpty() && !contestPath.cellNames.isEmpty()) {
            addEndpointCellName(design, endpoints, contestPath.cellNames.get(0));
            addEndpointCellName(design, endpoints, contestPath.cellNames.get(contestPath.cellNames.size() - 1));
        }
        return endpoints;
    }

    private static void addEndpointCellName(Design design, Set<String> endpointNames, String cellName) {
        if (cellName != null && design.getCell(cellName) != null) {
            endpointNames.add(cellName);
        }
    }

    private static String cellNameFromPin(String pinName) {
        if (pinName == null) {
            return null;
        }
        int slash = pinName.lastIndexOf('/');
        if (slash <= 0) {
            return null;
        }
        return pinName.substring(0, slash);
    }

    private static void includeTileEvidence(
        BoundingBox bbox,
        Set<String> clockRegions,
        ClockRegionSpan clockRegionSpan,
        Tile tile
    ) {
        if (tile == null) {
            return;
        }
        bbox.include(tile);
        if (tile.getClockRegion() != null) {
            clockRegions.add(tile.getClockRegion().getName());
            clockRegionSpan.include(tile.getClockRegion());
        }
    }

    private static double hardBlockColumnCrossingSeverity(List<PIP> branchPips) {
        Set<Integer> columns = new HashSet<>();
        Set<Integer> hardBlockColumns = new HashSet<>();
        for (PIP pip : branchPips) {
            Tile tile = pip.getTile();
            if (tile == null) {
                continue;
            }
            int column = tile.getColumn();
            columns.add(column);
            if (isHardBlockColumnTile(tile)) {
                hardBlockColumns.add(column);
            }
        }
        return bounded((double) hardBlockColumns.size() / (double) Math.max(1, columns.size()));
    }

    private static double alternateRoutingRichness(List<Node> branchNodes) {
        if (branchNodes.isEmpty()) {
            return 0.0;
        }
        double total = 0.0;
        int sampleCount = Math.min(branchNodes.size(), ALTERNATE_ROUTING_SAMPLE_LIMIT);
        if (sampleCount == branchNodes.size()) {
            for (Node node : branchNodes) {
                total += alternateRoutingRichnessSample(node);
            }
        } else {
            int previousIndex = -1;
            for (int sampleIndex = 0; sampleIndex < sampleCount; sampleIndex++) {
                int nodeIndex = (int) Math.round(
                    ((double) sampleIndex * (double) (branchNodes.size() - 1))
                        / (double) (sampleCount - 1)
                );
                if (nodeIndex == previousIndex) {
                    continue;
                }
                previousIndex = nodeIndex;
                total += alternateRoutingRichnessSample(branchNodes.get(nodeIndex));
            }
        }
        return bounded(total / (double) sampleCount);
    }

    private static double alternateRoutingRichnessSample(Node node) {
        int degree = node.getAllUphillPIPs().size() + node.getAllDownhillPIPs().size();
        return bounded(Math.log1p((double) degree) / Math.log1p(16.0));
    }

    private static String tileKey(Tile tile) {
        return tile.getName();
    }

    private static String pipKey(PIP pip) {
        Tile tile = pip.getTile();
        String tileName = tile == null ? "<no-tile>" : tile.getName();
        return tileName + ":" + pip.getStartWireIndex() + "->" + pip.getEndWireIndex();
    }

    private static int countRepeatedObjects(Map<String, Set<Integer>> pathIdsByObject) {
        int count = 0;
        for (Set<Integer> pathIds : pathIdsByObject.values()) {
            if (pathIds.size() > 1) {
                count++;
            }
        }
        return count;
    }

    private static int maxPathCount(Map<String, Set<Integer>> pathIdsByObject) {
        int max = 0;
        for (Set<Integer> pathIds : pathIdsByObject.values()) {
            max = Math.max(max, pathIds.size());
        }
        return max;
    }

    private static String classifyCell(Cell cell) {
        if (cell == null || cell.getType() == null) {
            return "other";
        }
        String type = cell.getType().toUpperCase(Locale.ROOT);
        if (type.contains("DSP")) {
            return "dsp";
        }
        if (type.contains("RAMB") || type.contains("FIFO")) {
            return "bram";
        }
        if (type.contains("URAM")) {
            return "uram";
        }
        if (isClbCellType(type)) {
            return "clb";
        }
        return "other";
    }

    private static void incrementEndpointType(Map<String, Integer> counts, String key) {
        counts.put(key, counts.getOrDefault(key, 0) + 1);
    }

    static boolean isHardBlockColumnTile(Tile tile) {
        if (tile == null || tile.getTileTypeEnum() == null) {
            return false;
        }
        String tileType = tile.getTileTypeEnum().name().toUpperCase(Locale.ROOT);
        String tileName = tile.getName() == null ? "" : tile.getName().toUpperCase(Locale.ROOT);
        if (isIoOnlyTileType(tileType)) {
            return false;
        }
        if (hasHardBlockToken(tileType)) {
            return true;
        }
        if (hasHardBlockToken(tileName) && isHardBlockInterfaceTileType(tileType)) {
            return true;
        }
        if (isGenericIntOnlyTileType(tileType)) {
            return false;
        }
        return false;
    }

    private static boolean hasHardBlockToken(String value) {
        return value.contains("URAM")
            || value.contains("DSP")
            || value.contains("RAMB")
            || value.contains("BRAM");
    }

    private static boolean isHardBlockInterfaceTileType(String tileType) {
        return tileType.contains("INTERFACE")
            || tileType.contains("INTF")
            || tileType.contains("TERM")
            || tileType.contains("ROUTE");
    }

    private static boolean isGenericIntOnlyTileType(String tileType) {
        return tileType.equals("INT")
            || (
                tileType.startsWith("INT_")
                    && !isHardBlockInterfaceTileType(tileType)
                    && !hasHardBlockToken(tileType)
            );
    }

    private static boolean isIoOnlyTileType(String tileType) {
        return tileType.contains("HPIO")
            || tileType.contains("HDIO")
            || tileType.contains("HRIO")
            || tileType.contains("IOB")
            || tileType.contains("XIPHY")
            || tileType.contains("BITSLICE");
    }

    private static boolean isClbCellType(String type) {
        return type.startsWith("FD")
            || type.contains("FDRE")
            || type.contains("FDSE")
            || type.contains("LUT")
            || type.contains("CARRY")
            || type.contains("MUXF");
    }

    private static boolean isClockLike(Net net) {
        return net.isClockNet() || (net.getName() != null && looksClockLike(net.getName()));
    }

    private static boolean looksClockLike(String name) {
        String upper = name.toUpperCase(Locale.ROOT);
        return upper.contains("CLOCK")
            || upper.contains("BUFG")
            || upper.contains("MMCM")
            || upper.contains("PLL")
            || upper.contains("TXOUTCLK")
            || upper.contains("RXOUTCLK")
            || upper.contains("USERCLK")
            || upper.contains("CORECLK")
            || upper.endsWith("/C")
            || upper.endsWith("_CLK")
            || upper.contains("_CLK_")
            || upper.contains("CLK[")
            || upper.contains("CLK_");
    }

    private static double bounded(double value) {
        if (value < 0.0) {
            return 0.0;
        }
        if (value > 1.0) {
            return 1.0;
        }
        return value;
    }

    public static final class ContestPath {
        public final int pathIndex;
        public final double slackNs;
        public final double requirementNs;
        public final double datapathDelayNs;
        public final double netDelayNs;
        public final double logicDelayNs;
        public final int logicLevels;
        public final String group;
        public final String startpointPin;
        public final String endpointPin;
        public final List<String> pinNames;
        public final List<String> cellNames;
        public final List<String> netNames;
        public final List<String> netSourcePinNames;
        public final List<String> netSinkPinNames;

        public ContestPath(
            int pathIndex,
            double slackNs,
            double requirementNs,
            double datapathDelayNs,
            double netDelayNs,
            double logicDelayNs,
            int logicLevels,
            String group,
            String startpointPin,
            String endpointPin,
            List<String> pinNames,
            List<String> cellNames,
            List<String> netNames,
            List<String> netSourcePinNames,
            List<String> netSinkPinNames
        ) {
            if (netSourcePinNames.size() != netNames.size() || netSinkPinNames.size() != netNames.size()) {
                throw new IllegalArgumentException(
                    "Contest critical path must provide one net_source_pins and net_sink_pins entry per net"
                );
            }
            for (int index = 0; index < netNames.size(); index++) {
                if (netSourcePinNames.get(index).isBlank() || netSinkPinNames.get(index).isBlank()) {
                    throw new IllegalArgumentException(
                        "Contest critical path branch pin entries must be non-empty"
                    );
                }
            }
            this.pathIndex = pathIndex;
            this.slackNs = slackNs;
            this.requirementNs = requirementNs;
            this.datapathDelayNs = datapathDelayNs;
            this.netDelayNs = Math.max(0.0, netDelayNs);
            this.logicDelayNs = Math.max(0.0, logicDelayNs);
            this.logicLevels = logicLevels;
            this.group = group;
            this.startpointPin = startpointPin;
            this.endpointPin = endpointPin;
            this.pinNames = Collections.unmodifiableList(new ArrayList<>(pinNames));
            this.cellNames = Collections.unmodifiableList(new ArrayList<>(cellNames));
            this.netNames = Collections.unmodifiableList(new ArrayList<>(netNames));
            this.netSourcePinNames = Collections.unmodifiableList(new ArrayList<>(netSourcePinNames));
            this.netSinkPinNames = Collections.unmodifiableList(new ArrayList<>(netSinkPinNames));
        }
    }

    public static final class CriticalPathSummary {
        public final String source;
        public final int pathCount;
        public final double netDelayFractionTop20Mean;
        public final double logicDelayFractionTop20Mean;
        public final int sharedNetCountTop20;
        public final int sharedCellCountTop20;
        public final int maxSharedNetPathCount;
        public final int maxSharedCellPathCount;
        public final double maxDetourRatio;
        public final double meanDetourRatioTop10;
        public final int fanoutHotNetCount;
        public final int maxHotNetFanout;
        public final double fanoutClusterScore;
        public final double fanoutClusterScoreMax;
        public final int pathsWithHardBlockInvolvement;
        public final List<NetEvidence> netEvidence;
        public final List<CriticalPathEvidence> paths;
        public final Map<String, Integer> endpointTypeCounts;

        CriticalPathSummary(
            String source,
            int pathCount,
            double netDelayFractionTop20Mean,
            double logicDelayFractionTop20Mean,
            int sharedNetCountTop20,
            int sharedCellCountTop20,
            int maxSharedNetPathCount,
            int maxSharedCellPathCount,
            double maxDetourRatio,
            double meanDetourRatioTop10,
            int fanoutHotNetCount,
            int maxHotNetFanout,
            double fanoutClusterScore,
            double fanoutClusterScoreMax,
            int pathsWithHardBlockInvolvement,
            List<NetEvidence> netEvidence,
            List<CriticalPathEvidence> paths,
            Map<String, Integer> endpointTypeCounts
        ) {
            this.source = source;
            this.pathCount = pathCount;
            this.netDelayFractionTop20Mean = netDelayFractionTop20Mean;
            this.logicDelayFractionTop20Mean = logicDelayFractionTop20Mean;
            this.sharedNetCountTop20 = sharedNetCountTop20;
            this.sharedCellCountTop20 = sharedCellCountTop20;
            this.maxSharedNetPathCount = maxSharedNetPathCount;
            this.maxSharedCellPathCount = maxSharedCellPathCount;
            this.maxDetourRatio = maxDetourRatio;
            this.meanDetourRatioTop10 = meanDetourRatioTop10;
            this.fanoutHotNetCount = fanoutHotNetCount;
            this.maxHotNetFanout = maxHotNetFanout;
            this.fanoutClusterScore = fanoutClusterScore;
            this.fanoutClusterScoreMax = fanoutClusterScoreMax;
            this.pathsWithHardBlockInvolvement = pathsWithHardBlockInvolvement;
            this.netEvidence = Collections.unmodifiableList(netEvidence);
            this.paths = paths;
            this.endpointTypeCounts = endpointTypeCounts;
        }
    }

    public static final class CriticalPathEvidence {
        public final int pathIndex;
        public final double netDelayFraction;
        public final double logicDelayFraction;
        public final int pathSpreadTiles;
        public final boolean hasHardBlockInvolvement;
        public final BoundingBox boundingBox;
        public final Set<String> clockRegions;
        public final int clockRegionSpan;
        public final Set<String> netNames;
        public final Set<String> cellNames;
        public final Set<String> endpointCellNames;
        public final List<NetEvidence> netEvidence;

        CriticalPathEvidence(
            int pathIndex,
            double netDelayFraction,
            double logicDelayFraction,
            int pathSpreadTiles,
            boolean hasHardBlockInvolvement,
            BoundingBox boundingBox,
            Set<String> clockRegions,
            int clockRegionSpan,
            Set<String> netNames,
            Set<String> cellNames,
            Set<String> endpointCellNames,
            List<NetEvidence> netEvidence
        ) {
            this.pathIndex = pathIndex;
            this.netDelayFraction = netDelayFraction;
            this.logicDelayFraction = logicDelayFraction;
            this.pathSpreadTiles = pathSpreadTiles;
            this.hasHardBlockInvolvement = hasHardBlockInvolvement;
            this.boundingBox = boundingBox;
            this.clockRegions = Collections.unmodifiableSet(clockRegions);
            this.clockRegionSpan = clockRegionSpan;
            this.netNames = Collections.unmodifiableSet(netNames);
            this.cellNames = Collections.unmodifiableSet(cellNames);
            this.endpointCellNames = Collections.unmodifiableSet(endpointCellNames);
            this.netEvidence = Collections.unmodifiableList(netEvidence);
        }
    }

    public static final class NetEvidence {
        public final String netName;
        public final int fanout;
        public final double detourRatio;
        public final int routedPathLength;
        public final int directTileDistance;
        public final boolean clockLike;
        public final int pathCount;
        public final double sinkClusterScore;
        public final double hardBlockCrossingSeverity;
        public final int clockRegionSpan;
        public final double alternateRoutingRichness;
        public final Set<String> routeTileKeys;
        public final Set<String> routePipKeys;

        NetEvidence(
            String netName,
            int fanout,
            double detourRatio,
            int routedPathLength,
            int directTileDistance,
            boolean clockLike,
            int pathCount,
            double sinkClusterScore,
            double hardBlockCrossingSeverity,
            int clockRegionSpan,
            double alternateRoutingRichness,
            Set<String> routeTileKeys,
            Set<String> routePipKeys
        ) {
            this.netName = netName;
            this.fanout = fanout;
            this.detourRatio = detourRatio;
            this.routedPathLength = routedPathLength;
            this.directTileDistance = directTileDistance;
            this.clockLike = clockLike;
            this.pathCount = pathCount;
            this.sinkClusterScore = sinkClusterScore;
            this.hardBlockCrossingSeverity = bounded(hardBlockCrossingSeverity);
            this.clockRegionSpan = Math.max(0, clockRegionSpan);
            this.alternateRoutingRichness = bounded(alternateRoutingRichness);
            this.routeTileKeys = Collections.unmodifiableSet(routeTileKeys);
            this.routePipKeys = Collections.unmodifiableSet(routePipKeys);
        }
    }

    public static final class BoundingBox {
        public int minCol = Integer.MAX_VALUE;
        public int maxCol = Integer.MIN_VALUE;
        public int minRow = Integer.MAX_VALUE;
        public int maxRow = Integer.MIN_VALUE;

        public void include(Tile tile) {
            if (tile == null) {
                return;
            }
            include(tile.getColumn(), tile.getRow());
        }

        public void include(BoundingBox other) {
            if (other == null || !other.hasTiles()) {
                return;
            }
            include(other.minCol, other.minRow);
            include(other.maxCol, other.maxRow);
        }

        private void include(int col, int row) {
            minCol = Math.min(minCol, col);
            maxCol = Math.max(maxCol, col);
            minRow = Math.min(minRow, row);
            maxRow = Math.max(maxRow, row);
        }

        public boolean hasTiles() {
            return minCol <= maxCol && minRow <= maxRow;
        }

        public int span() {
            if (!hasTiles()) {
                return 0;
            }
            return (maxCol - minCol) + (maxRow - minRow);
        }

        public boolean contains(Tile tile) {
            if (!hasTiles() || tile == null) {
                return false;
            }
            int col = tile.getColumn();
            int row = tile.getRow();
            return minCol <= col && col <= maxCol && minRow <= row && row <= maxRow;
        }

        public BoundingBox expandedBy(int margin) {
            BoundingBox expanded = new BoundingBox();
            if (!hasTiles()) {
                return expanded;
            }
            int safeMargin = Math.max(0, margin);
            expanded.include(minCol - safeMargin, minRow - safeMargin);
            expanded.include(maxCol + safeMargin, maxRow + safeMargin);
            return expanded;
        }
    }

    private static final class SinkPoint {
        private static final Comparator<SinkPoint> ORDER =
            Comparator.comparingInt((SinkPoint point) -> point.col)
                .thenComparingInt(point -> point.row);

        private final int col;
        private final int row;

        SinkPoint(int col, int row) {
            this.col = col;
            this.row = row;
        }

        private int distanceTo(SinkPoint other) {
            return Math.abs(col - other.col) + Math.abs(row - other.row);
        }
    }

    private static final class Centroid {
        private final double col;
        private final double row;

        Centroid(double col, double row) {
            this.col = col;
            this.row = row;
        }

        private double distanceTo(Centroid other) {
            return Math.abs(col - other.col) + Math.abs(row - other.row);
        }

        private double distanceTo(SinkPoint point) {
            return Math.abs(col - (double) point.col) + Math.abs(row - (double) point.row);
        }
    }

    private static final class RouteEvidence {
        private final double detourRatio;
        private final int routedPathLength;
        private final int directTileDistance;
        private final boolean hasHardBlockInvolvement;
        private final BoundingBox boundingBox;
        private final Set<String> clockRegions;
        private final ClockRegionSpan clockRegionSpan;
        private final double hardBlockCrossingSeverity;
        private final double alternateRoutingRichness;
        private final Set<String> routeTileKeys;
        private final Set<String> routePipKeys;

        RouteEvidence(
            double detourRatio,
            int routedPathLength,
            int directTileDistance,
            boolean hasHardBlockInvolvement,
            BoundingBox boundingBox,
            Set<String> clockRegions,
            ClockRegionSpan clockRegionSpan,
            double hardBlockCrossingSeverity,
            double alternateRoutingRichness,
            Set<String> routeTileKeys,
            Set<String> routePipKeys
        ) {
            this.detourRatio = detourRatio;
            this.routedPathLength = routedPathLength;
            this.directTileDistance = directTileDistance;
            this.hasHardBlockInvolvement = hasHardBlockInvolvement;
            this.boundingBox = boundingBox;
            this.clockRegions = clockRegions;
            this.clockRegionSpan = clockRegionSpan;
            this.hardBlockCrossingSeverity = hardBlockCrossingSeverity;
            this.alternateRoutingRichness = alternateRoutingRichness;
            this.routeTileKeys = routeTileKeys;
            this.routePipKeys = routePipKeys;
        }
    }

    private static final class BranchStep {
        private final Node upstreamNode;
        private final PIP pip;

        BranchStep(Node upstreamNode, PIP pip) {
            this.upstreamNode = upstreamNode;
            this.pip = pip;
        }
    }

    private static final class RoutedNetGraph {
        private final Map<Node, BranchStep> upstreamByDownstream;
        private final boolean ambiguous;

        RoutedNetGraph(Net net) {
            Map<Node, BranchStep> steps = new HashMap<>();
            boolean hasAmbiguousStep = false;
            for (PIP pip : net.getPIPs()) {
                Node upstreamNode = pip.isReversed() ? pip.getEndNode() : pip.getStartNode();
                Node downstreamNode = pip.isReversed() ? pip.getStartNode() : pip.getEndNode();
                if (upstreamNode == null || downstreamNode == null) {
                    continue;
                }
                BranchStep previous = steps.put(
                    downstreamNode,
                    new BranchStep(upstreamNode, pip)
                );
                if (previous != null && !previous.upstreamNode.equals(upstreamNode)) {
                    hasAmbiguousStep = true;
                }
            }
            this.upstreamByDownstream = Collections.unmodifiableMap(steps);
            this.ambiguous = hasAmbiguousStep;
        }
    }

    private static final class BranchWalk {
        private final List<PIP> pips;
        private final List<Node> nodes;
        private final int routedPathLength;

        BranchWalk(List<PIP> pips, List<Node> nodes, int routedPathLength) {
            this.pips = pips;
            this.nodes = nodes;
            this.routedPathLength = routedPathLength;
        }
    }

    private static final class ClockRegionSpan {
        private int minX = Integer.MAX_VALUE;
        private int maxX = Integer.MIN_VALUE;
        private int minY = Integer.MAX_VALUE;
        private int maxY = Integer.MIN_VALUE;

        private void include(ClockRegion clockRegion) {
            if (clockRegion == null) {
                return;
            }
            int x = clockRegion.getInstanceX();
            int y = clockRegion.getInstanceY();
            minX = Math.min(minX, x);
            maxX = Math.max(maxX, x);
            minY = Math.min(minY, y);
            maxY = Math.max(maxY, y);
        }

        private void include(ClockRegionSpan other) {
            if (other == null || !other.hasRegions()) {
                return;
            }
            minX = Math.min(minX, other.minX);
            maxX = Math.max(maxX, other.maxX);
            minY = Math.min(minY, other.minY);
            maxY = Math.max(maxY, other.maxY);
        }

        private boolean hasRegions() {
            return minX <= maxX && minY <= maxY;
        }

        private int span() {
            if (!hasRegions()) {
                return 0;
            }
            return (maxX - minX) + (maxY - minY);
        }
    }
}
