package com.fpl26.rw;

import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SitePinInst;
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
        List<CriticalPathEvidence> paths = collectContestTimingPaths(
            design,
            criticalPathCount,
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
                        evidence.sinkClusterScore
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
        double fanoutClusterScore = 0.0;
        if (!hotNets.isEmpty()) {
            double sinkSeparabilityTotal = 0.0;
            for (NetEvidence evidence : hotNets) {
                sinkSeparabilityTotal += evidence.sinkClusterScore;
            }
            fanoutClusterScore = bounded(sinkSeparabilityTotal / (double) hotNets.size());
        }
        return new CriticalPathSummary(
            "vivado_contest_paths",
            pathCount,
            pathCount == 0 ? 0.0 : netFractionTotal / (double) pathCount,
            pathCount == 0 ? 0.0 : logicFractionTotal / (double) pathCount,
            sharedNetCount,
            sharedCellCount,
            sortedNets.isEmpty() ? 0.0 : sortedNets.get(0).detourRatio,
            detourLimit == 0 ? 0.0 : topDetourTotal / (double) detourLimit,
            hotNets.size(),
            fanoutClusterScore,
            pathsWithHardBlockInvolvement,
            sortedNets,
            Collections.unmodifiableList(paths),
            Collections.unmodifiableMap(endpointTypeCounts)
        );
    }

    private static List<CriticalPathEvidence> collectContestTimingPaths(
        Design design,
        int criticalPathCount,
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
            paths.add(fromContestPath(design, sorted.get(index)));
        }
        if (paths.isEmpty()) {
            throw new IllegalStateException("Vivado contest critical-path evidence produced no paths");
        }
        return paths;
    }

    private static CriticalPathEvidence fromContestPath(Design design, ContestPath contestPath) {
        Set<String> netNames = new HashSet<>(contestPath.netNames);
        Set<String> cellNames = new HashSet<>(contestPath.cellNames);
        List<NetEvidence> netEvidence = new ArrayList<>();
        boolean hasHardBlockInvolvement = false;
        BoundingBox bbox = new BoundingBox();
        Set<String> clockRegions = new HashSet<>();

        for (String cellName : contestPath.cellNames) {
            Cell cell = design.getCell(cellName);
            Tile tile = cell == null ? null : cell.getTile();
            includeTileEvidence(bbox, clockRegions, tile);
            hasHardBlockInvolvement = hasHardBlockInvolvement
                || isHardBlockTile(tile)
                || isHardBlockCell(cell);
        }

        List<String> orderedNets = contestPath.netNames;
        for (int netIndex = 0; netIndex < orderedNets.size(); netIndex++) {
            String netName = orderedNets.get(netIndex);
            Net net = design.getNet(netName);
            if (net == null) {
                continue;
            }
            RouteEvidence route = routeEvidence(
                net,
                branchSourcePin(design, net, contestPath, netIndex),
                branchSinkPin(design, net, contestPath, netIndex)
            );
            if (route == null) {
                continue;
            }
            bbox.include(route.boundingBox);
            clockRegions.addAll(route.clockRegions);
            hasHardBlockInvolvement = hasHardBlockInvolvement || route.hasHardBlockInvolvement;
            netEvidence.add(
                new NetEvidence(
                    netName,
                    Math.max(0, net.getFanOut()),
                    route.detourRatio,
                    route.routedPathLength,
                    route.directTileDistance,
                    isClockLike(net),
                    1,
                    sinkClusterScore(net)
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
            netNames,
            cellNames,
            endpointCellNames(design, contestPath),
            netEvidence
        );
    }

    private static RouteEvidence routeEvidence(Net net, SitePinInst sourcePin, SitePinInst sinkPin) {
        BoundingBox bbox = new BoundingBox();
        Set<String> clockRegions = new HashSet<>();
        if (net.getPIPs().isEmpty()) {
            return null;
        }
        if (sourcePin == null) {
            sourcePin = net.getSource();
        }
        Node sourceNode = connectedNode(sourcePin);
        Node sinkNode = connectedNode(sinkPin);
        Tile sourceTile = nodeTile(sourceNode);
        Tile sinkTile = nodeTile(sinkNode);
        if (sourceTile != null) {
            includeTileEvidence(bbox, clockRegions, sourceTile);
        }
        if (sinkTile != null) {
            includeTileEvidence(bbox, clockRegions, sinkTile);
        }
        boolean hasHardBlockInvolvement = false;
        for (PIP pip : net.getPIPs()) {
            Tile tile = pip.getTile();
            if (tile == null) {
                continue;
            }
            includeTileEvidence(bbox, clockRegions, tile);
            hasHardBlockInvolvement = hasHardBlockInvolvement || isHardBlockTile(tile);
        }
        if (sourceNode == null || sinkNode == null || sourceTile == null || sinkTile == null) {
            throw new IllegalStateException(
                "Contest detour evidence unavailable for net " + net.getName()
                    + ": source/sink connected nodes could not be resolved"
            );
        }
        int directDistance = sourceTile.getManhattanDistance(sinkTile);
        int routedPathLength = routedBranchLength(net, sourceNode, sinkNode);
        if (routedPathLength < 0) {
            throw new IllegalStateException(
                "Contest detour evidence unavailable for net " + net.getName()
                    + ": routed node chain from sink to source could not be resolved"
            );
        }
        double ratio = routedPathLength == 0
            ? 1.0
            : Math.max(1.0, (double) routedPathLength / (double) Math.max(1, directDistance));
        return new RouteEvidence(
            ratio,
            routedPathLength,
            directDistance,
            hasHardBlockInvolvement,
            bbox,
            clockRegions
        );
    }

    /*
     * Adapted from the official Apache-2.0 contest analyze_net_detour
     * primitive: build an end-node -> start-node map from net.getPIPs(), walk
     * the routed chain from the selected sink node back to the source node, and
     * sum tile-to-tile Manhattan distances along that actual route.
     */
    private static int routedBranchLength(Net net, Node sourceNode, Node sinkNode) {
        if (sourceNode == null || sinkNode == null) {
            return -1;
        }
        if (sourceNode.equals(sinkNode)) {
            return 0;
        }
        Map<Node, Node> upstreamByDownstream = new HashMap<>();
        for (PIP pip : net.getPIPs()) {
            Node upstreamNode = pip.isReversed() ? pip.getEndNode() : pip.getStartNode();
            Node downstreamNode = pip.isReversed() ? pip.getStartNode() : pip.getEndNode();
            if (upstreamNode == null || downstreamNode == null) {
                continue;
            }
            upstreamByDownstream.put(downstreamNode, upstreamNode);
        }
        int routedPathLength = 0;
        Node currentNode = sinkNode;
        Set<Node> visited = new HashSet<>();
        while (!currentNode.equals(sourceNode)) {
            if (!visited.add(currentNode)) {
                return -1;
            }
            Node upstreamNode = upstreamByDownstream.get(currentNode);
            if (upstreamNode == null || currentNode.getTile() == null || upstreamNode.getTile() == null) {
                return -1;
            }
            routedPathLength += currentNode.getTile().getManhattanDistance(upstreamNode.getTile());
            currentNode = upstreamNode;
        }
        return routedPathLength;
    }

    private static Node connectedNode(SitePinInst pin) {
        return pin == null ? null : pin.getConnectedNode();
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
        SinkPoint first = sortedPoints.get(0);
        SinkPoint second = sortedPoints.get(1);
        int bestDistance = first.distanceTo(second);
        for (int left = 0; left < sortedPoints.size(); left++) {
            for (int right = left + 1; right < sortedPoints.size(); right++) {
                SinkPoint candidateFirst = sortedPoints.get(left);
                SinkPoint candidateSecond = sortedPoints.get(right);
                int distance = candidateFirst.distanceTo(candidateSecond);
                if (distance > bestDistance) {
                    first = candidateFirst;
                    second = candidateSecond;
                    bestDistance = distance;
                }
            }
        }
        return new SinkPoint[] { first, second };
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

    private static SitePinInst branchSourcePin(
        Design design,
        Net net,
        ContestPath contestPath,
        int netIndex
    ) {
        String pinName = explicitBranchPinName(contestPath.netSourcePinNames, netIndex);
        SitePinInst pin = sitePinFromVivadoPin(design, net, pinName);
        if (pin != null && pin.isOutPin()) {
            return pin;
        }
        SitePinInst source = net.getSource();
        return source != null ? source : pin;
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
        SitePinInst fromSinkCell = uniqueSinkPinForCell(design, net, pinName);
        if (fromSinkCell != null) {
            return fromSinkCell;
        }
        return pin != null ? pin : sitePinFromVivadoPin(design, net, contestPath.endpointPin);
    }

    private static String explicitBranchPinName(List<String> branchPinNames, int netIndex) {
        if (netIndex < 0 || netIndex >= branchPinNames.size()) {
            return null;
        }
        return branchPinNames.get(netIndex);
    }

    private static SitePinInst uniqueSinkPinForCell(Design design, Net net, String vivadoPinName) {
        String cellName = cellNameFromPin(vivadoPinName);
        Cell cell = cellName == null ? null : design.getCell(cellName);
        if (cell == null || cell.getSiteInst() == null) {
            return null;
        }
        SitePinInst match = null;
        List<String> candidateNames = new ArrayList<>();
        for (SitePinInst candidate : net.getSinkPins()) {
            if (cell.getSiteInst().equals(candidate.getSiteInst())) {
                candidateNames.add(candidate.getName());
                if (match != null && !match.equals(candidate)) {
                    throw new IllegalStateException(
                        "Contest detour evidence unavailable for net " + net.getName()
                            + ": Vivado sink pin " + vivadoPinName
                            + " maps to multiple RapidWright sink site pins "
                            + candidateNames
                    );
                }
                match = candidate;
            }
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
        }
        try {
            for (String sitePinName : cell.getAllCorrespondingSitePinNames(logicalPinName)) {
                SitePinInst pin = cell.getSiteInst().getSitePinInst(sitePinName);
                if (pin != null) {
                    return pin;
                }
            }
        } catch (RuntimeException ignored) {
            return null;
        }
        return null;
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
        Tile tile
    ) {
        if (tile == null) {
            return;
        }
        bbox.include(tile);
        if (tile.getClockRegion() != null) {
            clockRegions.add(tile.getClockRegion().getName());
        }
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

    static boolean isHardBlockTile(Tile tile) {
        if (tile == null || tile.getTileTypeEnum() == null) {
            return false;
        }
        String tileType = tile.getTileTypeEnum().name();
        return tileType.contains("URAM")
            || tileType.contains("DSP")
            || tileType.contains("RAMB")
            || tileType.contains("BRAM");
    }

    private static boolean isHardBlockCell(Cell cell) {
        String category = classifyCell(cell);
        return "dsp".equals(category) || "bram".equals(category) || "uram".equals(category);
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
        public final double maxDetourRatio;
        public final double meanDetourRatioTop10;
        public final int fanoutHotNetCount;
        public final double fanoutClusterScore;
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
            double maxDetourRatio,
            double meanDetourRatioTop10,
            int fanoutHotNetCount,
            double fanoutClusterScore,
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
            this.maxDetourRatio = maxDetourRatio;
            this.meanDetourRatioTop10 = meanDetourRatioTop10;
            this.fanoutHotNetCount = fanoutHotNetCount;
            this.fanoutClusterScore = fanoutClusterScore;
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

        NetEvidence(
            String netName,
            int fanout,
            double detourRatio,
            int routedPathLength,
            int directTileDistance,
            boolean clockLike,
            int pathCount,
            double sinkClusterScore
        ) {
            this.netName = netName;
            this.fanout = fanout;
            this.detourRatio = detourRatio;
            this.routedPathLength = routedPathLength;
            this.directTileDistance = directTileDistance;
            this.clockLike = clockLike;
            this.pathCount = pathCount;
            this.sinkClusterScore = sinkClusterScore;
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

        RouteEvidence(
            double detourRatio,
            int routedPathLength,
            int directTileDistance,
            boolean hasHardBlockInvolvement,
            BoundingBox boundingBox,
            Set<String> clockRegions
        ) {
            this.detourRatio = detourRatio;
            this.routedPathLength = routedPathLength;
            this.directTileDistance = directTileDistance;
            this.hasHardBlockInvolvement = hasHardBlockInvolvement;
            this.boundingBox = boundingBox;
            this.clockRegions = clockRegions;
        }
    }
}
