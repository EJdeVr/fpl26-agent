package com.fpl26.rw.sandbox;

import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.device.PIP;
import com.xilinx.rapidwright.device.Tile;
import com.xilinx.rapidwright.rwroute.RWRouteConfig;
import com.xilinx.rapidwright.timing.TimingEdge;
import com.xilinx.rapidwright.timing.TimingGraph;
import com.xilinx.rapidwright.timing.TimingManager;
import com.xilinx.rapidwright.timing.TimingModel;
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
            Set<Net> timingNets = netsByName(design, destinationOrNewNetNames);
            TimingManager manager = timingNets.isEmpty()
                ? new TimingManager(design)
                : new TimingManager(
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
            String delaySource = timingNets.isEmpty()
                ? "full_timing_graph_max_path"
                : "bounded_affected_net_timing_graph_max_path";
            if (criticalPathDelayPs == null && !timingNets.isEmpty()) {
                criticalPathDelayPs = boundedWorstBranchDelayPs(design, timingNets);
                delaySource = criticalPathDelayPs == null
                    ? "bounded_affected_net_timing_unavailable"
                    : "bounded_affected_net_timing_model_worst_branch";
            }
            RouteFootprint criticalFootprint = criticalPathFootprint(criticalPath);
            RouteFootprint destinationFootprint = netFootprint(design, destinationOrNewNetNames);
            if (criticalFootprint.pipCount() == 0 && !timingNets.isEmpty()) {
                criticalFootprint = destinationFootprint;
            }
            return new TimingSnapshot(
                criticalPathDelayPs,
                criticalFootprint.pipCount(),
                criticalFootprint.span(),
                destinationFootprint.fanout(),
                destinationFootprint.span(),
                timingNets.isEmpty() ? "full_design" : "affected_nets",
                delaySource,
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
        return footprint(netsByName(design, netNames));
    }

    private static Set<Net> netsByName(Design design, Collection<String> netNames) {
        Set<Net> nets = new LinkedHashSet<>();
        if (design == null || netNames == null || netNames.isEmpty()) {
            return nets;
        }
        for (String netName : netNames) {
            if (netName == null || netName.isEmpty()) {
                continue;
            }
            Net net = design.getNet(netName);
            if (net != null) {
                nets.add(net);
            }
        }
        return nets;
    }

    private static Double boundedWorstBranchDelayPs(Design design, Collection<Net> nets) {
        if (design == null || nets == null || nets.isEmpty()) {
            return null;
        }
        TimingModel model = new TimingModel(design.getDevice());
        model.build();
        Double worstDelay = null;
        for (Net net : nets) {
            if (net == null || net.getSource() == null || net.getSinkPins() == null) {
                continue;
            }
            SitePinInst source = net.getSource();
            for (SitePinInst sink : net.getSinkPins()) {
                if (sink == null) {
                    continue;
                }
                try {
                    float delay = model.calcDelay(source, sink, net);
                    if (Float.isFinite(delay)) {
                        worstDelay = worstDelay == null
                            ? Double.valueOf(delay)
                            : Double.valueOf(Math.max(worstDelay.doubleValue(), delay));
                    }
                } catch (RuntimeException ignored) {
                    // Keep the sandbox comparison bounded; unsupported branch arcs
                    // simply do not contribute to the worst-branch proxy.
                }
            }
        }
        return worstDelay;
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
                "",
                "",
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
