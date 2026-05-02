package com.fpl26.rw;

import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.device.PIP;
import com.xilinx.rapidwright.device.Tile;
import com.xilinx.rapidwright.timing.TimingEdge;
import com.xilinx.rapidwright.timing.TimingGraph;
import com.xilinx.rapidwright.timing.TimingManager;
import com.xilinx.rapidwright.timing.TimingVertex;

import org.jgrapht.GraphPath;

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
     * - Spread/detour evidence follows the same contest RapidWrightMCP
     *   analyze_critical_path_spread and analyze_net_detour idea, but this P3
     *   worker consumes RapidWright timing graph edges directly instead of Tcl
     *   report text and never treats the result as signoff timing.
     */
    public CriticalPathSummary extractCriticalPathSummary(
        Design design,
        int criticalPathCount,
        int highFanoutMin,
        int detourTopN
    ) {
        List<CriticalPathEvidence> paths = collectTimingPaths(design, criticalPathCount);
        Map<String, Set<Integer>> netPathIds = new HashMap<>();
        Map<String, Set<Integer>> cellPathIds = new HashMap<>();
        Map<String, NetEvidence> netEvidence = new HashMap<>();
        Map<String, Integer> endpointTypeCounts = new LinkedHashMap<>();
        double netFractionTotal = 0.0;
        double logicFractionTotal = 0.0;
        int pathsWithDelayHeavyTiles = 0;

        for (CriticalPathEvidence path : paths) {
            netFractionTotal += path.netDelayFraction;
            logicFractionTotal += path.logicDelayFraction;
            if (path.crossesDelayHeavyTile) {
                pathsWithDelayHeavyTiles++;
            }
            for (String netName : path.netNames) {
                netPathIds.computeIfAbsent(netName, ignored -> new HashSet<>()).add(path.pathIndex);
            }
            for (String cellName : path.cellNames) {
                cellPathIds.computeIfAbsent(cellName, ignored -> new HashSet<>()).add(path.pathIndex);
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
                        evidence.routePipCount,
                        evidence.directTileDistance,
                        evidence.clockLike,
                        netPathIds.getOrDefault(evidence.netName, Collections.emptySet()).size()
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
        if (pathCount > 0 && !hotNets.isEmpty()) {
            fanoutClusterScore = bounded((double) hotNets.get(0).pathCount / (double) pathCount);
        }
        return new CriticalPathSummary(
            pathCount,
            pathCount == 0 ? 0.0 : netFractionTotal / (double) pathCount,
            pathCount == 0 ? 0.0 : logicFractionTotal / (double) pathCount,
            sharedNetCount,
            sharedCellCount,
            sortedNets.isEmpty() ? 0.0 : sortedNets.get(0).detourRatio,
            detourLimit == 0 ? 0.0 : topDetourTotal / (double) detourLimit,
            hotNets.size(),
            fanoutClusterScore,
            pathsWithDelayHeavyTiles,
            sortedNets,
            Collections.unmodifiableList(paths),
            Collections.unmodifiableMap(endpointTypeCounts)
        );
    }

    private static List<CriticalPathEvidence> collectTimingPaths(Design design, int criticalPathCount) {
        try {
            TimingManager manager = new TimingManager(design);
            TimingGraph graph = manager.getTimingGraph();
            manager.calculateArrivalRequiredTimes();
            List<GraphPath<TimingVertex, TimingEdge>> graphPaths = new ArrayList<>();
            try {
                graphPaths.addAll(graph.buildGraphPaths());
            } catch (RuntimeException ignored) {
                GraphPath<TimingVertex, TimingEdge> maxPath = graph.getMaxDelayPath();
                if (maxPath != null) {
                    graphPaths.add(maxPath);
                }
            }
            graphPaths.sort(
                Comparator.comparingDouble((GraphPath<TimingVertex, TimingEdge> path) -> pathDelay(graph, path))
                    .reversed()
                    .thenComparing(Object::toString)
            );
            List<CriticalPathEvidence> paths = new ArrayList<>();
            int limit = Math.min(criticalPathCount, graphPaths.size());
            for (int index = 0; index < limit; index++) {
                paths.add(fromGraphPath(index + 1, graphPaths.get(index)));
            }
            return paths;
        } catch (RuntimeException exc) {
            return Collections.emptyList();
        }
    }

    private static double pathDelay(TimingGraph graph, GraphPath<TimingVertex, TimingEdge> path) {
        try {
            Float delay = graph.getPathDelay(path);
            return delay == null ? 0.0 : delay.doubleValue();
        } catch (RuntimeException exc) {
            return 0.0;
        }
    }

    private static CriticalPathEvidence fromGraphPath(
        int pathIndex,
        GraphPath<TimingVertex, TimingEdge> graphPath
    ) {
        Set<String> netNames = new HashSet<>();
        Set<String> cellNames = new HashSet<>();
        List<NetEvidence> netEvidence = new ArrayList<>();
        double netDelayTotal = 0.0;
        double logicDelayTotal = 0.0;
        int maxSequentialDistance = 0;
        boolean crossesDelayHeavyTile = false;
        BoundingBox bbox = new BoundingBox();
        Set<String> clockRegions = new HashSet<>();
        for (TimingEdge edge : graphPath.getEdgeList()) {
            double netDelay = Math.max(0.0, edge.getNetDelay());
            double logicDelay = Math.max(0.0, edge.getLogicDelay() + edge.getIntraSiteDelay());
            netDelayTotal += netDelay;
            logicDelayTotal += logicDelay;
            collectCellName(edge.getSrc(), cellNames);
            collectCellName(edge.getDst(), cellNames);

            Net net = edge.getNet();
            SitePinInst firstPin = edge.getFirstPin();
            SitePinInst secondPin = edge.getSecondPin();
            Tile firstTile = tileOf(firstPin);
            Tile secondTile = tileOf(secondPin);
            includeTileEvidence(bbox, clockRegions, firstTile);
            includeTileEvidence(bbox, clockRegions, secondTile);
            crossesDelayHeavyTile = crossesDelayHeavyTile
                || isDelayHeavyTile(firstTile)
                || isDelayHeavyTile(secondTile);
            if (firstTile != null && secondTile != null) {
                maxSequentialDistance = Math.max(
                    maxSequentialDistance,
                    firstTile.getManhattanDistance(secondTile)
                );
            }
            if (net == null) {
                continue;
            }
            String netName = net.getName();
            if (netName == null || netName.isEmpty()) {
                continue;
            }
            netNames.add(netName);
            RouteEvidence route = routeEvidence(net, firstTile, secondTile);
            bbox.include(route.boundingBox);
            clockRegions.addAll(route.clockRegions);
            crossesDelayHeavyTile = crossesDelayHeavyTile || route.crossesDelayHeavyTile;
            netEvidence.add(
                new NetEvidence(
                    netName,
                    Math.max(0, net.getFanOut()),
                    route.detourRatio,
                    route.routePipCount,
                    route.directTileDistance,
                    isClockLike(net),
                    1
                )
            );
        }
        double totalDelay = netDelayTotal + logicDelayTotal;
        double netFraction = totalDelay <= 0.0 ? 0.0 : bounded(netDelayTotal / totalDelay);
        double logicFraction = totalDelay <= 0.0 ? 0.0 : bounded(logicDelayTotal / totalDelay);
        return new CriticalPathEvidence(
            pathIndex,
            netFraction,
            logicFraction,
            maxSequentialDistance,
            crossesDelayHeavyTile,
            bbox,
            clockRegions,
            netNames,
            cellNames,
            netEvidence
        );
    }

    private static RouteEvidence routeEvidence(Net net, Tile firstTile, Tile secondTile) {
        BoundingBox bbox = new BoundingBox();
        Set<String> clockRegions = new HashSet<>();
        if (firstTile != null) {
            includeTileEvidence(bbox, clockRegions, firstTile);
        }
        if (secondTile != null) {
            includeTileEvidence(bbox, clockRegions, secondTile);
        }
        int routePipCount = 0;
        boolean crossesDelayHeavyTile = false;
        for (PIP pip : net.getPIPs()) {
            Tile tile = pip.getTile();
            if (tile == null) {
                continue;
            }
            routePipCount++;
            includeTileEvidence(bbox, clockRegions, tile);
            crossesDelayHeavyTile = crossesDelayHeavyTile || isDelayHeavyTile(tile);
        }
        int directDistance = 0;
        if (firstTile != null && secondTile != null) {
            directDistance = firstTile.getManhattanDistance(secondTile);
        }
        double ratio = routePipCount == 0
            ? 1.0
            : Math.max(1.0, (double) routePipCount / (double) Math.max(1, directDistance));
        return new RouteEvidence(
            ratio,
            routePipCount,
            directDistance,
            crossesDelayHeavyTile,
            bbox,
            clockRegions
        );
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

    private static void collectCellName(TimingVertex vertex, Set<String> cellNames) {
        if (vertex == null || vertex.getName() == null) {
            return;
        }
        String name = vertex.getName();
        int slash = name.lastIndexOf('/');
        if (slash > 0) {
            String cellName = name.substring(0, slash);
            if (!cellName.isEmpty()) {
                cellNames.add(cellName);
            }
        }
    }

    private static Tile tileOf(SitePinInst pin) {
        return pin == null ? null : pin.getTile();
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
        if (type.startsWith("FD") || type.contains("FDRE") || type.contains("FDSE")) {
            return "ff";
        }
        if (type.contains("LUT")) {
            return "lut";
        }
        return "other";
    }

    private static void incrementEndpointType(Map<String, Integer> counts, String key) {
        counts.put(key, counts.getOrDefault(key, 0) + 1);
    }

    static boolean isDelayHeavyTile(Tile tile) {
        if (tile == null || tile.getTileTypeEnum() == null) {
            return false;
        }
        String tileType = tile.getTileTypeEnum().name();
        return tileType.contains("URAM")
            || tileType.contains("HPIO")
            || tileType.contains("HDIO")
            || tileType.contains("HRIO");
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

    public static final class CriticalPathSummary {
        public final int pathCount;
        public final double netDelayFractionTop20Mean;
        public final double logicDelayFractionTop20Mean;
        public final int sharedNetCountTop20;
        public final int sharedCellCountTop20;
        public final double maxDetourRatio;
        public final double meanDetourRatioTop10;
        public final int fanoutHotNetCount;
        public final double fanoutClusterScore;
        public final int pathsWithDelayHeavyTiles;
        public final List<NetEvidence> netEvidence;
        public final List<CriticalPathEvidence> paths;
        public final Map<String, Integer> endpointTypeCounts;

        CriticalPathSummary(
            int pathCount,
            double netDelayFractionTop20Mean,
            double logicDelayFractionTop20Mean,
            int sharedNetCountTop20,
            int sharedCellCountTop20,
            double maxDetourRatio,
            double meanDetourRatioTop10,
            int fanoutHotNetCount,
            double fanoutClusterScore,
            int pathsWithDelayHeavyTiles,
            List<NetEvidence> netEvidence,
            List<CriticalPathEvidence> paths,
            Map<String, Integer> endpointTypeCounts
        ) {
            this.pathCount = pathCount;
            this.netDelayFractionTop20Mean = netDelayFractionTop20Mean;
            this.logicDelayFractionTop20Mean = logicDelayFractionTop20Mean;
            this.sharedNetCountTop20 = sharedNetCountTop20;
            this.sharedCellCountTop20 = sharedCellCountTop20;
            this.maxDetourRatio = maxDetourRatio;
            this.meanDetourRatioTop10 = meanDetourRatioTop10;
            this.fanoutHotNetCount = fanoutHotNetCount;
            this.fanoutClusterScore = fanoutClusterScore;
            this.pathsWithDelayHeavyTiles = pathsWithDelayHeavyTiles;
            this.netEvidence = Collections.unmodifiableList(netEvidence);
            this.paths = paths;
            this.endpointTypeCounts = endpointTypeCounts;
        }
    }

    public static final class CriticalPathEvidence {
        public final int pathIndex;
        public final double netDelayFraction;
        public final double logicDelayFraction;
        public final int maxSequentialTileDistance;
        public final boolean crossesDelayHeavyTile;
        public final BoundingBox boundingBox;
        public final Set<String> clockRegions;
        public final Set<String> netNames;
        public final Set<String> cellNames;
        public final List<NetEvidence> netEvidence;

        CriticalPathEvidence(
            int pathIndex,
            double netDelayFraction,
            double logicDelayFraction,
            int maxSequentialTileDistance,
            boolean crossesDelayHeavyTile,
            BoundingBox boundingBox,
            Set<String> clockRegions,
            Set<String> netNames,
            Set<String> cellNames,
            List<NetEvidence> netEvidence
        ) {
            this.pathIndex = pathIndex;
            this.netDelayFraction = netDelayFraction;
            this.logicDelayFraction = logicDelayFraction;
            this.maxSequentialTileDistance = maxSequentialTileDistance;
            this.crossesDelayHeavyTile = crossesDelayHeavyTile;
            this.boundingBox = boundingBox;
            this.clockRegions = Collections.unmodifiableSet(clockRegions);
            this.netNames = Collections.unmodifiableSet(netNames);
            this.cellNames = Collections.unmodifiableSet(cellNames);
            this.netEvidence = Collections.unmodifiableList(netEvidence);
        }
    }

    public static final class NetEvidence {
        public final String netName;
        public final int fanout;
        public final double detourRatio;
        public final int routePipCount;
        public final int directTileDistance;
        public final boolean clockLike;
        public final int pathCount;

        NetEvidence(
            String netName,
            int fanout,
            double detourRatio,
            int routePipCount,
            int directTileDistance,
            boolean clockLike,
            int pathCount
        ) {
            this.netName = netName;
            this.fanout = fanout;
            this.detourRatio = detourRatio;
            this.routePipCount = routePipCount;
            this.directTileDistance = directTileDistance;
            this.clockLike = clockLike;
            this.pathCount = pathCount;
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

    private static final class RouteEvidence {
        private final double detourRatio;
        private final int routePipCount;
        private final int directTileDistance;
        private final boolean crossesDelayHeavyTile;
        private final BoundingBox boundingBox;
        private final Set<String> clockRegions;

        RouteEvidence(
            double detourRatio,
            int routePipCount,
            int directTileDistance,
            boolean crossesDelayHeavyTile,
            BoundingBox boundingBox,
            Set<String> clockRegions
        ) {
            this.detourRatio = detourRatio;
            this.routePipCount = routePipCount;
            this.directTileDistance = directTileDistance;
            this.crossesDelayHeavyTile = crossesDelayHeavyTile;
            this.boundingBox = boundingBox;
            this.clockRegions = clockRegions;
        }
    }
}
