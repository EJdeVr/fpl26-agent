package com.fpl26.rw.sandbox;

import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.device.PIP;
import com.xilinx.rapidwright.device.Tile;
import com.xilinx.rapidwright.rwroute.RWRouteConfig;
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

    public static TimingSnapshot measure(Design design, SandboxTimingCorridor timingCorridor) {
        if (design == null) {
            return TimingSnapshot.failure(
                "java.lang.IllegalArgumentException",
                "sandbox timing measurement requires a design"
            );
        }
        try {
            SandboxCorridorBuilder.Corridor corridor =
                SandboxCorridorBuilder.build(design, timingCorridor);
            if (!corridor.usable()) {
                return TimingSnapshot.unavailable(
                    corridor.status(),
                    corridor.reason(),
                    corridor.netCount(),
                    corridor.totalPipCount(),
                    corridor.maxFanout(),
                    corridor.maxPipCount(),
                    corridor.criticalPathCount(),
                    corridor.criticalPathSegmentCount(),
                    corridor.missingNetCount(),
                    corridor.skippedClockOrStaticNetCount()
                );
            }
            Set<Net> timingNets = new LinkedHashSet<>(corridor.nets());
            TimingManager manager = new TimingManager(
                design,
                null,
                new RWRouteConfig(new String[] {}),
                null,
                timingNets,
                true
            );
            manager.calculateArrivalRequiredTimes();
            TimingGraph graph = manager.getTimingGraph();
            GraphPath<TimingVertex, TimingEdge> criticalPath = graph.getMaxDelayPath();
            Double criticalPathDelayPs = criticalPath == null
                ? null
                : Double.valueOf(graph.getDelay(criticalPath));
            String delaySource = criticalPathDelayPs == null
                ? "bounded_critical_corridor_timing_graph_unavailable"
                : "bounded_critical_corridor_timing_graph_max_path";
            RouteFootprint criticalFootprint = criticalPathFootprint(criticalPath);
            RouteFootprint corridorFootprint = footprint(timingNets);
            if (criticalFootprint.pipCount() == 0) {
                criticalFootprint = corridorFootprint;
            }
            return new TimingSnapshot(
                criticalPathDelayPs,
                criticalFootprint.pipCount(),
                criticalFootprint.span(),
                corridorFootprint.fanout(),
                corridorFootprint.span(),
                "critical_corridor",
                delaySource,
                criticalPathDelayPs == null
                    ? "corridor_timing_graph_no_max_path"
                    : "ok",
                corridor.netCount(),
                corridor.totalPipCount(),
                corridor.maxFanout(),
                corridor.maxPipCount(),
                corridor.criticalPathCount(),
                corridor.criticalPathSegmentCount(),
                corridor.missingNetCount(),
                corridor.skippedClockOrStaticNetCount(),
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
        String timingScope,
        String delaySource,
        String corridorStatus,
        int corridorNetCount,
        int corridorTotalPipCount,
        int corridorMaxFanout,
        int corridorMaxPipCount,
        int corridorCriticalPathCount,
        int corridorCriticalPathSegmentCount,
        int corridorMissingNetCount,
        int corridorSkippedClockOrStaticNetCount,
        String exceptionClass,
        String exceptionMessage
    ) {
        public static TimingSnapshot failure(String exceptionClass, String exceptionMessage) {
            return new TimingSnapshot(
                null,
                0,
                0,
                0,
                0,
                "",
                "",
                "timing_exception",
                0,
                0,
                0,
                0,
                0,
                0,
                0,
                0,
                exceptionClass == null ? "" : exceptionClass,
                exceptionMessage == null ? "" : exceptionMessage
            );
        }

        public static TimingSnapshot unavailable(
            String corridorStatus,
            String corridorReason,
            int corridorNetCount,
            int corridorTotalPipCount,
            int corridorMaxFanout,
            int corridorMaxPipCount,
            int corridorCriticalPathCount,
            int corridorCriticalPathSegmentCount,
            int corridorMissingNetCount,
            int corridorSkippedClockOrStaticNetCount
        ) {
            return new TimingSnapshot(
                null,
                0,
                0,
                0,
                0,
                "critical_corridor",
                "bounded_critical_corridor_timing_unavailable",
                corridorStatus == null ? "" : corridorStatus,
                corridorNetCount,
                corridorTotalPipCount,
                corridorMaxFanout,
                corridorMaxPipCount,
                corridorCriticalPathCount,
                corridorCriticalPathSegmentCount,
                corridorMissingNetCount,
                corridorSkippedClockOrStaticNetCount,
                "",
                corridorReason == null ? "" : corridorReason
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
