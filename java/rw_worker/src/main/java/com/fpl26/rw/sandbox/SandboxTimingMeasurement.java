package com.fpl26.rw.sandbox;

import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.device.PIP;
import com.xilinx.rapidwright.device.Tile;
import com.xilinx.rapidwright.timing.TimingEdge;
import com.xilinx.rapidwright.timing.TimingGraph;
import com.xilinx.rapidwright.timing.TimingManager;
import com.xilinx.rapidwright.timing.TimingVertex;

import org.jgrapht.GraphPath;

import java.util.Collection;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

public final class SandboxTimingMeasurement {
    private SandboxTimingMeasurement() {
    }

    public static TimingSnapshot measure(Design design, Collection<String> destinationOrNewNetNames) {
        if (design == null) {
            return TimingSnapshot.failure(
                "java.lang.IllegalArgumentException",
                "sandbox timing measurement requires a design"
            );
        }
        try {
            TimingManager manager = new TimingManager(design);
            manager.calculateArrivalRequiredTimes();
            TimingGraph graph = manager.getTimingGraph();
            GraphPath<TimingVertex, TimingEdge> criticalPath = graph.getMaxDelayPath();
            Double criticalPathDelayPs = criticalPath == null
                ? null
                : Double.valueOf(graph.getDelay(criticalPath));
            RouteFootprint criticalFootprint = criticalPathFootprint(criticalPath);
            RouteFootprint destinationFootprint = netFootprint(design, destinationOrNewNetNames);
            return new TimingSnapshot(
                criticalPathDelayPs,
                criticalFootprint.pipCount(),
                criticalFootprint.span(),
                destinationFootprint.fanout(),
                destinationFootprint.span(),
                "",
                ""
            );
        } catch (RuntimeException exc) {
            return TimingSnapshot.failure(
                exc.getClass().getName(),
                exc.getMessage() == null ? "" : exc.getMessage()
            );
        }
    }

    private static RouteFootprint criticalPathFootprint(
        GraphPath<TimingVertex, TimingEdge> criticalPath
    ) {
        if (criticalPath == null) {
            return RouteFootprint.empty();
        }
        Set<Net> nets = new LinkedHashSet<>();
        for (TimingEdge edge : criticalPath.getEdgeList()) {
            if (edge != null && edge.getNet() != null) {
                nets.add(edge.getNet());
            }
        }
        return footprint(nets);
    }

    private static RouteFootprint netFootprint(
        Design design,
        Collection<String> netNames
    ) {
        if (design == null || netNames == null || netNames.isEmpty()) {
            return RouteFootprint.empty();
        }
        Set<Net> nets = new LinkedHashSet<>();
        for (String netName : netNames) {
            if (netName == null || netName.isEmpty()) {
                continue;
            }
            Net net = design.getNet(netName);
            if (net != null) {
                nets.add(net);
            }
        }
        return footprint(nets);
    }

    private static RouteFootprint footprint(Collection<Net> nets) {
        if (nets == null || nets.isEmpty()) {
            return RouteFootprint.empty();
        }
        int fanout = 0;
        Set<String> pipKeys = new LinkedHashSet<>();
        BoundingBox box = new BoundingBox();
        for (Net net : nets) {
            if (net == null) {
                continue;
            }
            fanout += Math.max(0, net.getFanOut());
            List<PIP> pips = net.getPIPs();
            if (pips == null) {
                continue;
            }
            for (PIP pip : pips) {
                if (pip == null) {
                    continue;
                }
                pipKeys.add(pip.toString());
                Tile tile = pip.getTile();
                if (tile != null) {
                    box.include(tile.getColumn(), tile.getRow());
                }
            }
        }
        return new RouteFootprint(pipKeys.size(), box.span(), fanout);
    }

    public record TimingSnapshot(
        Double criticalPathDelayPs,
        int criticalPathPipCount,
        int criticalPathSpan,
        int destinationOrNewNetFanout,
        int destinationOrNewNetSpan,
        String exceptionClass,
        String exceptionMessage
    ) {
        public boolean timingAvailable() {
            return criticalPathDelayPs != null && Double.isFinite(criticalPathDelayPs);
        }

        public static TimingSnapshot failure(String exceptionClass, String exceptionMessage) {
            return new TimingSnapshot(
                null,
                0,
                0,
                0,
                0,
                exceptionClass == null ? "" : exceptionClass,
                exceptionMessage == null ? "" : exceptionMessage
            );
        }
    }

    private record RouteFootprint(int pipCount, int span, int fanout) {
        private static RouteFootprint empty() {
            return new RouteFootprint(0, 0, 0);
        }
    }

    private static final class BoundingBox {
        private int minColumn = Integer.MAX_VALUE;
        private int maxColumn = Integer.MIN_VALUE;
        private int minRow = Integer.MAX_VALUE;
        private int maxRow = Integer.MIN_VALUE;

        private void include(int column, int row) {
            minColumn = Math.min(minColumn, column);
            maxColumn = Math.max(maxColumn, column);
            minRow = Math.min(minRow, row);
            maxRow = Math.max(maxRow, row);
        }

        private int span() {
            if (minColumn == Integer.MAX_VALUE || minRow == Integer.MAX_VALUE) {
                return 0;
            }
            return Math.max(0, maxColumn - minColumn) + Math.max(0, maxRow - minRow);
        }
    }
}
