package com.fpl26.rw.sandbox;

import com.fpl26.rw.context.WorkerCriticalPath;
import com.fpl26.rw.context.WorkerCriticalPathSegment;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SiteInst;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.rwroute.RWRouteConfig;
import com.xilinx.rapidwright.timing.TimingEdge;
import com.xilinx.rapidwright.timing.TimingGraph;
import com.xilinx.rapidwright.timing.TimingManager;

import java.io.OutputStream;
import java.io.PrintStream;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

public final class SandboxTimingMeasurement {
    public static final String TIMING_MODE = "vivado_path_skeleton_delta";

    private static final int MAX_SELECTED_PATHS = 8;
    private static final int MAX_SELECTED_SEGMENTS = 96;
    private static final int MAX_TIMING_NETS = 128;
    private static final int MAX_TIMING_TOTAL_PIPS = 12_000;
    private static final int MAX_SINGLE_NET_FANOUT = 2_048;
    private static final int MAX_SINGLE_NET_PIPS = 12_000;

    private SandboxTimingMeasurement() {
    }

    /*
     * The sandbox is an optional chooser, not signoff. It receives:
     *   - Vivado critical path skeletons collected once by the Python/Vivado layer.
     *   - Generic edit anchors from SandboxEditPlan lowering.
     *   - A RapidWright Design copy after optional sandbox edit and route repair.
     *
     * It deliberately does not ask RapidWright for the max path in the whole
     * design, or even the max path in a corridor. That can choose an unchanged
     * side path and make the sandbox compare the wrong object. Instead it builds
     * a bounded TimingGraph from the selected skeleton nets plus edit anchors and
     * measures only the known Vivado start/end skeletons. If no selected skeleton
     * can be resolved, the result is unavailable and the caller treats the
     * optional sandbox as inconclusive.
     */
    public static TimingSnapshot measure(Design design, SandboxEditPlan plan) {
        if (design == null) {
            return TimingSnapshot.failure(
                "java.lang.IllegalArgumentException",
                "sandbox timing measurement requires a design"
            );
        }
        try {
            SandboxTimingCorridor timingCorridor = plan == null
                ? SandboxTimingCorridor.empty()
                : plan.timingCorridor();
            SandboxTimingCorridor safeCorridor = timingCorridor == null
                ? SandboxTimingCorridor.empty()
                : timingCorridor;
            PathSelection selection = selectPaths(safeCorridor);
            if (!selection.usable()) {
                return TimingSnapshot.unavailable(selection.status(), selection.reason());
            }
            NetSelection nets = resolveTimingNets(design, safeCorridor, selection.paths());
            if (!nets.usable()) {
                return TimingSnapshot.capUnavailable(
                    nets.status(),
                    nets.reason(),
                    nets.capObject(),
                    nets.capValue(),
                    nets.capLimit(),
                    selection.indices(),
                    selection.resolvedSegmentCount(),
                    selection.editedSegmentCount(),
                    selection.touchedEdit()
                );
            }

            TimingManager manager = new TimingManager(
                design,
                null,
                new RWRouteConfig(new String[] {}),
                null,
                nets.nets(),
                true
            );
            manager.calculateArrivalRequiredTimes();
            TimingGraph graph = manager.getTimingGraph();

            double worstDelayPs = Double.NEGATIVE_INFINITY;
            int resolvedPathCount = 0;
            int unresolvedPathCount = 0;
            int resolvedSegmentCount = 0;
            int unresolvedSegmentCount = 0;
            for (WorkerCriticalPath path : selection.paths()) {
                List<String> resolvedPins = resolvedPinNames(design, plan, path);
                List<TimingEdge> edges = timingEdgesOfPath(graph, resolvedPins);
                if (edges.isEmpty()) {
                    unresolvedPathCount++;
                    unresolvedSegmentCount += path.segments().size();
                    continue;
                }
                double delayPs = delayPs(edges);
                if (!Double.isFinite(delayPs)) {
                    unresolvedPathCount++;
                    unresolvedSegmentCount += path.segments().size();
                    continue;
                }
                resolvedPathCount++;
                resolvedSegmentCount += path.segments().size();
                worstDelayPs = Math.max(worstDelayPs, delayPs);
            }
            if (resolvedPathCount == 0 || !Double.isFinite(worstDelayPs)) {
                return TimingSnapshot.unavailable(
                    "skeleton_timing_unavailable",
                    "no selected Vivado critical path skeleton resolved in RapidWright TimingGraph",
                    selection.indices(),
                    0,
                    selection.totalSegmentCount(),
                    selection.editedSegmentCount(),
                    selection.touchedEdit()
                );
            }
            return new TimingSnapshot(
                worstDelayPs,
                TIMING_MODE,
                "ok",
                selection.indices(),
                resolvedPathCount,
                unresolvedPathCount,
                resolvedSegmentCount,
                unresolvedSegmentCount,
                selection.touchedEdit(),
                selection.editedSegmentCount(),
                "ok",
                "",
                "",
                0,
                0,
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

    private static List<TimingEdge> timingEdgesOfPath(
        TimingGraph graph,
        List<String> pinNames
    ) {
        if (graph == null || pinNames == null || pinNames.size() < 2) {
            return List.of();
        }
        synchronized (SandboxTimingMeasurement.class) {
            PrintStream originalOut = System.out;
            PrintStream originalErr = System.err;
            try (
                PrintStream sink = new PrintStream(OutputStream.nullOutputStream())
            ) {
                System.setOut(sink);
                System.setErr(sink);
                List<TimingEdge> edges = graph.getTimingEdgeOfPath(pinNames);
                return edges == null ? List.of() : edges;
            } catch (RuntimeException exc) {
                return List.of();
            } finally {
                System.setOut(originalOut);
                System.setErr(originalErr);
            }
        }
    }

    private static double delayPs(Collection<TimingEdge> edges) {
        if (edges == null || edges.isEmpty()) {
            return Double.NaN;
        }
        double delay = 0.0d;
        for (TimingEdge edge : edges) {
            if (edge != null) {
                delay += edge.getDelay();
            }
        }
        return delay;
    }

    private static List<String> resolvedPinNames(
        Design design,
        SandboxEditPlan plan,
        WorkerCriticalPath path
    ) {
        if (path == null) {
            return List.of();
        }
        Map<String, String> activeCloneCells = activeCloneCells(plan, path);
        List<String> pins = new ArrayList<>();
        for (WorkerCriticalPathSegment segment : path.segments()) {
            String sourcePin = resolvedSourcePin(design, segment, activeCloneCells);
            String sinkPin = resolvedSinkPin(segment, activeCloneCells);
            if (!sourcePin.isEmpty()) {
                pins.add(sourcePin);
            }
            if (!sinkPin.isEmpty()) {
                pins.add(sinkPin);
            }
        }
        return dedupeConsecutivePins(pins);
    }

    private static Map<String, String> activeCloneCells(
        SandboxEditPlan plan,
        WorkerCriticalPath path
    ) {
        Map<String, String> clones = cloneCells(plan);
        if (clones.isEmpty() || path == null) {
            return Map.of();
        }
        Set<String> movedPins = movedSinkPins(plan);
        Map<String, String> active = new LinkedHashMap<>();
        for (WorkerCriticalPathSegment segment : path.segments()) {
            if (
                movedPins.contains(segment.sinkPinName())
                    && clones.containsKey(cellName(segment.sourcePinName()))
            ) {
                String sourceCell = cellName(segment.sourcePinName());
                active.put(sourceCell, clones.get(sourceCell));
            }
        }
        return Map.copyOf(active);
    }

    private static Map<String, String> cloneCells(SandboxEditPlan plan) {
        if (plan == null || plan.cellClones().isEmpty()) {
            return Map.of();
        }
        Map<String, String> clones = new LinkedHashMap<>();
        for (CellCloneOp op : plan.cellClones()) {
            if (!op.sourceCellName().isEmpty() && !op.cloneCellName().isEmpty()) {
                clones.put(op.sourceCellName(), op.cloneCellName());
            }
        }
        return Map.copyOf(clones);
    }

    private static Set<String> movedSinkPins(SandboxEditPlan plan) {
        if (plan == null || plan.sinkMoves().isEmpty()) {
            return Set.of();
        }
        Set<String> pins = new LinkedHashSet<>();
        for (SinkMoveOp op : plan.sinkMoves()) {
            if (!op.sinkCellName().isEmpty() && !op.sinkPinName().isEmpty()) {
                pins.add(op.sinkCellName() + "/" + op.sinkPinName());
            }
        }
        return Set.copyOf(pins);
    }

    private static String resolvedSourcePin(
        Design design,
        WorkerCriticalPathSegment segment,
        Map<String, String> activeCloneCells
    ) {
        String cloned = cloneEquivalentPin(segment.sourcePinName(), activeCloneCells);
        if (!cloned.isEmpty()) {
            return cloned;
        }
        Net currentNet = currentSegmentNet(design, segment);
        String currentSource = logicalSourcePin(design, currentNet);
        return currentSource.isEmpty() ? segment.sourcePinName() : currentSource;
    }

    private static String resolvedSinkPin(
        WorkerCriticalPathSegment segment,
        Map<String, String> activeCloneCells
    ) {
        String cloned = cloneEquivalentPin(segment.sinkPinName(), activeCloneCells);
        return cloned.isEmpty() ? segment.sinkPinName() : cloned;
    }

    private static String cloneEquivalentPin(
        String logicalPin,
        Map<String, String> activeCloneCells
    ) {
        String cellName = cellName(logicalPin);
        String pinName = pinName(logicalPin);
        if (cellName.isEmpty() || pinName.isEmpty()) {
            return "";
        }
        String cloneCell = activeCloneCells.get(cellName);
        return cloneCell == null || cloneCell.isEmpty() ? "" : cloneCell + "/" + pinName;
    }

    private static List<String> dedupeConsecutivePins(List<String> pins) {
        if (pins == null || pins.isEmpty()) {
            return List.of();
        }
        List<String> deduped = new ArrayList<>();
        String previous = "";
        for (String pin : pins) {
            if (pin != null && !pin.isEmpty() && !pin.equals(previous)) {
                deduped.add(pin);
                previous = pin;
            }
        }
        return List.copyOf(deduped);
    }

    private static PathSelection selectPaths(SandboxTimingCorridor corridor) {
        List<WorkerCriticalPath> uniquePaths = uniqueCriticalPaths(corridor.criticalPaths());
        if (uniquePaths.isEmpty()) {
            return PathSelection.unavailable(
                "skeleton_no_critical_paths",
                "sandbox timing requires at least one Vivado critical path skeleton"
            );
        }
        AnchorSet anchors = AnchorSet.from(corridor);
        List<WorkerCriticalPath> selected = new ArrayList<>();
        selected.add(uniquePaths.get(0));
        for (WorkerCriticalPath path : uniquePaths) {
            if (selected.contains(path)) {
                continue;
            }
            if (pathTouchesAnchors(path, anchors)) {
                selected.add(path);
            }
            if (selected.size() >= MAX_SELECTED_PATHS) {
                break;
            }
        }
        int totalSegments = 0;
        int editedSegments = 0;
        boolean touchedEdit = false;
        for (WorkerCriticalPath path : selected) {
            totalSegments += path.segments().size();
            int pathEditedSegments = editedSegmentCount(path, anchors);
            editedSegments += pathEditedSegments;
            touchedEdit = touchedEdit || pathEditedSegments > 0;
        }
        if (totalSegments > MAX_SELECTED_SEGMENTS) {
            return PathSelection.unavailable(
                "skeleton_segment_cap_exceeded",
                "selected Vivado skeleton segment count exceeded cap"
            );
        }
        return new PathSelection(
            List.copyOf(selected),
            "ok",
            "",
            totalSegments,
            editedSegments,
            touchedEdit
        );
    }

    private static List<WorkerCriticalPath> uniqueCriticalPaths(Collection<WorkerCriticalPath> paths) {
        if (paths == null || paths.isEmpty()) {
            return List.of();
        }
        List<WorkerCriticalPath> sorted = new ArrayList<>();
        for (WorkerCriticalPath path : paths) {
            if (path != null && !path.segments().isEmpty()) {
                sorted.add(path);
            }
        }
        sorted.sort(
            Comparator
                .comparingInt(WorkerCriticalPath::pathIndex)
                .thenComparing(WorkerCriticalPath::startpointPin)
                .thenComparing(WorkerCriticalPath::endpointPin)
        );
        Map<String, WorkerCriticalPath> unique = new LinkedHashMap<>();
        for (WorkerCriticalPath path : sorted) {
            unique.putIfAbsent(pathKey(path), path);
        }
        return List.copyOf(unique.values());
    }

    private static String pathKey(WorkerCriticalPath path) {
        StringBuilder builder = new StringBuilder();
        builder.append(path.startpointPin()).append('|').append(path.endpointPin());
        for (WorkerCriticalPathSegment segment : path.segments()) {
            builder.append('|')
                .append(segment.netName())
                .append(':')
                .append(segment.sourcePinName())
                .append("->")
                .append(segment.sinkPinName());
        }
        return builder.toString();
    }

    private static boolean pathTouchesAnchors(WorkerCriticalPath path, AnchorSet anchors) {
        return editedSegmentCount(path, anchors) > 0;
    }

    private static int editedSegmentCount(WorkerCriticalPath path, AnchorSet anchors) {
        if (path == null || anchors.empty()) {
            return 0;
        }
        int count = 0;
        for (WorkerCriticalPathSegment segment : path.segments()) {
            if (
                anchors.netNames().contains(segment.netName())
                    || anchors.pinNames().contains(segment.sourcePinName())
                    || anchors.pinNames().contains(segment.sinkPinName())
            ) {
                count++;
            }
        }
        return count;
    }

    private static NetSelection resolveTimingNets(
        Design design,
        SandboxTimingCorridor corridor,
        List<WorkerCriticalPath> selectedPaths
    ) {
        LinkedHashSet<Net> nets = new LinkedHashSet<>();
        for (WorkerCriticalPath path : selectedPaths) {
            for (WorkerCriticalPathSegment segment : path.segments()) {
                addNet(nets, currentSegmentNet(design, segment));
            }
        }
        for (String netName : AnchorSet.from(corridor).netNames()) {
            addNet(nets, design.getNet(netName));
        }
        for (String movedSinkPin : corridor.movedSinkPinNames()) {
            addNet(nets, connectedNet(design, movedSinkPin));
        }
        if (nets.isEmpty()) {
            return NetSelection.failure(
                "skeleton_no_resolved_timing_nets",
                "no selected skeleton or anchor nets resolved in the sandbox design",
                "",
                0,
                0
            );
        }
        int totalPips = 0;
        for (Net net : nets) {
            if (isClockOrStatic(net)) {
                continue;
            }
            int fanout = Math.max(0, net.getFanOut());
            int pips = net.getPIPs() == null ? 0 : net.getPIPs().size();
            if (fanout > MAX_SINGLE_NET_FANOUT) {
                return NetSelection.failure(
                    "skeleton_single_net_fanout_cap_exceeded",
                    "single skeleton timing net fanout exceeded cap",
                    net.getName(),
                    fanout,
                    MAX_SINGLE_NET_FANOUT
                );
            }
            if (pips > MAX_SINGLE_NET_PIPS) {
                return NetSelection.failure(
                    "skeleton_single_net_pip_cap_exceeded",
                    "single skeleton timing net PIP count exceeded cap",
                    net.getName(),
                    pips,
                    MAX_SINGLE_NET_PIPS
                );
            }
            totalPips += pips;
            if (totalPips > MAX_TIMING_TOTAL_PIPS) {
                return NetSelection.failure(
                    "skeleton_total_pip_cap_exceeded",
                    "selected skeleton timing nets exceeded total PIP cap",
                    "",
                    totalPips,
                    MAX_TIMING_TOTAL_PIPS
                );
            }
        }
        List<Net> timingNets = nets.stream()
            .filter(net -> !isClockOrStatic(net))
            .toList();
        if (timingNets.size() > MAX_TIMING_NETS) {
            return NetSelection.failure(
                "skeleton_net_count_cap_exceeded",
                "selected skeleton timing net count exceeded cap",
                "",
                timingNets.size(),
                MAX_TIMING_NETS
            );
        }
        if (timingNets.isEmpty()) {
            return NetSelection.failure(
                "skeleton_no_non_clock_timing_nets",
                "selected skeleton only resolved clock/static nets",
                "",
                0,
                0
            );
        }
        return new NetSelection(List.copyOf(timingNets), "ok", "", "", 0, 0);
    }

    private static Net currentSegmentNet(Design design, WorkerCriticalPathSegment segment) {
        if (design == null || segment == null) {
            return null;
        }
        Net sinkNet = connectedNet(design, segment.sinkPinName());
        if (sinkNet != null) {
            return sinkNet;
        }
        Net namedNet = segment.netName().isEmpty() ? null : design.getNet(segment.netName());
        if (namedNet != null) {
            return namedNet;
        }
        return connectedNet(design, segment.sourcePinName());
    }

    private static Net connectedNet(Design design, String logicalPin) {
        if (design == null || logicalPin == null || logicalPin.isEmpty()) {
            return null;
        }
        int slash = logicalPin.lastIndexOf('/');
        if (slash <= 0 || slash >= logicalPin.length() - 1) {
            return null;
        }
        String cellName = logicalPin.substring(0, slash);
        String pinName = logicalPin.substring(slash + 1);
        Cell cell = design.getCell(cellName);
        if (cell == null || cell.getSiteInst() == null) {
            return null;
        }
        try {
            String siteWire = cell.getSiteWireNameFromLogicalPin(pinName);
            if (siteWire == null || siteWire.isEmpty()) {
                return null;
            }
            return cell.getSiteInst().getNetFromSiteWire(siteWire);
        } catch (RuntimeException exc) {
            return null;
        }
    }

    private static String logicalSourcePin(Design design, Net net) {
        if (design == null || net == null || net.getSource() == null) {
            return "";
        }
        SitePinInst source = net.getSource();
        SiteInst siteInst = source.getSiteInst();
        if (siteInst == null) {
            return "";
        }
        for (Cell cell : design.getCells()) {
            if (cell == null || cell.getSiteInst() == null || !cell.getSiteInst().equals(siteInst)) {
                continue;
            }
            for (String logicalPin : cell.getPinMappingsL2P().keySet()) {
                try {
                    SitePinInst mapped = cell.getSitePinFromLogicalPin(logicalPin, List.of());
                    if (source.equals(mapped)) {
                        return cell.getName() + "/" + logicalPin;
                    }
                } catch (RuntimeException ignored) {
                    // Continue searching other logical pins in the same site.
                }
            }
        }
        return "";
    }

    private static String cellName(String logicalPin) {
        if (logicalPin == null) {
            return "";
        }
        int slash = logicalPin.lastIndexOf('/');
        return slash <= 0 ? "" : logicalPin.substring(0, slash);
    }

    private static String pinName(String logicalPin) {
        if (logicalPin == null) {
            return "";
        }
        int slash = logicalPin.lastIndexOf('/');
        return slash < 0 || slash >= logicalPin.length() - 1
            ? ""
            : logicalPin.substring(slash + 1);
    }

    private static void addNet(Set<Net> nets, Net net) {
        if (nets != null && net != null) {
            nets.add(net);
        }
    }

    private static boolean isClockOrStatic(Net net) {
        if (net == null) {
            return true;
        }
        try {
            return net.isClockNet() || net.isStaticNet();
        } catch (RuntimeException exc) {
            return false;
        }
    }

    public record TimingSnapshot(
        Double skeletonWorstDelayPs,
        String timingMode,
        String timingStatus,
        List<Integer> selectedPathIndices,
        int resolvedPathCount,
        int unresolvedPathCount,
        int resolvedSegmentCount,
        int unresolvedSegmentCount,
        boolean selectedPathTouchedEdit,
        int selectedPathEditedSegmentCount,
        String capStatus,
        String capReason,
        String capObject,
        int capValue,
        int capLimit,
        String exceptionClass,
        String exceptionMessage
    ) {
        public TimingSnapshot {
            timingMode = timingMode == null ? "" : timingMode;
            timingStatus = timingStatus == null ? "" : timingStatus;
            selectedPathIndices = selectedPathIndices == null ? List.of() : List.copyOf(selectedPathIndices);
            resolvedPathCount = Math.max(0, resolvedPathCount);
            unresolvedPathCount = Math.max(0, unresolvedPathCount);
            resolvedSegmentCount = Math.max(0, resolvedSegmentCount);
            unresolvedSegmentCount = Math.max(0, unresolvedSegmentCount);
            selectedPathEditedSegmentCount = Math.max(0, selectedPathEditedSegmentCount);
            capStatus = capStatus == null ? "" : capStatus;
            capReason = capReason == null ? "" : capReason;
            capObject = capObject == null ? "" : capObject;
            capValue = Math.max(0, capValue);
            capLimit = Math.max(0, capLimit);
            exceptionClass = exceptionClass == null ? "" : exceptionClass;
            exceptionMessage = exceptionMessage == null ? "" : exceptionMessage;
        }

        public static TimingSnapshot failure(String exceptionClass, String exceptionMessage) {
            return new TimingSnapshot(
                null,
                TIMING_MODE,
                "timing_exception",
                List.of(),
                0,
                0,
                0,
                0,
                false,
                0,
                "",
                "",
                "",
                0,
                0,
                exceptionClass,
                exceptionMessage
            );
        }

        public static TimingSnapshot unavailable(String status, String reason) {
            return unavailable(status, reason, List.of(), 0, 0, 0, false);
        }

        public static TimingSnapshot unavailable(
            String status,
            String reason,
            List<Integer> selectedPathIndices,
            int resolvedSegmentCount,
            int unresolvedSegmentCount,
            int editedSegmentCount,
            boolean selectedPathTouchedEdit
        ) {
            return new TimingSnapshot(
                null,
                TIMING_MODE,
                status,
                selectedPathIndices,
                0,
                selectedPathIndices == null ? 0 : selectedPathIndices.size(),
                resolvedSegmentCount,
                unresolvedSegmentCount,
                selectedPathTouchedEdit,
                editedSegmentCount,
                "",
                "",
                "",
                0,
                0,
                "",
                reason
            );
        }

        public static TimingSnapshot capUnavailable(
            String status,
            String reason,
            String capObject,
            int capValue,
            int capLimit,
            List<Integer> selectedPathIndices,
            int selectedSegmentCount,
            int editedSegmentCount,
            boolean selectedPathTouchedEdit
        ) {
            return new TimingSnapshot(
                null,
                TIMING_MODE,
                status,
                selectedPathIndices,
                0,
                selectedPathIndices == null ? 0 : selectedPathIndices.size(),
                0,
                selectedSegmentCount,
                selectedPathTouchedEdit,
                editedSegmentCount,
                status,
                reason,
                capObject,
                capValue,
                capLimit,
                "",
                reason
            );
        }
    }

    private record PathSelection(
        List<WorkerCriticalPath> paths,
        String status,
        String reason,
        int totalSegmentCount,
        int editedSegmentCount,
        boolean touchedEdit
    ) {
        private boolean usable() {
            return "ok".equals(status) && paths != null && !paths.isEmpty();
        }

        private List<Integer> indices() {
            List<Integer> indices = new ArrayList<>();
            if (paths != null) {
                for (WorkerCriticalPath path : paths) {
                    indices.add(path.pathIndex());
                }
            }
            return List.copyOf(indices);
        }

        private int resolvedSegmentCount() {
            return totalSegmentCount;
        }

        private static PathSelection unavailable(String status, String reason) {
            return new PathSelection(
                List.of(),
                status == null ? "" : status,
                reason == null ? "" : reason,
                0,
                0,
                false
            );
        }
    }

    private record NetSelection(
        List<Net> nets,
        String status,
        String reason,
        String capObject,
        int capValue,
        int capLimit
    ) {
        private boolean usable() {
            return "ok".equals(status) && nets != null && !nets.isEmpty();
        }

        private static NetSelection failure(
            String status,
            String reason,
            String capObject,
            int capValue,
            int capLimit
        ) {
            return new NetSelection(
                List.of(),
                status == null ? "" : status,
                reason == null ? "" : reason,
                capObject == null ? "" : capObject,
                Math.max(0, capValue),
                Math.max(0, capLimit)
            );
        }
    }

    private record AnchorSet(Set<String> netNames, Set<String> pinNames) {
        private static AnchorSet from(SandboxTimingCorridor corridor) {
            LinkedHashSet<String> netNames = new LinkedHashSet<>();
            LinkedHashSet<String> pinNames = new LinkedHashSet<>();
            if (corridor == null) {
                return new AnchorSet(Set.of(), Set.of());
            }
            addAll(netNames, corridor.sourceNetNames());
            addAll(netNames, corridor.createdOrDestinationNetNames());
            addAll(netNames, corridor.boundaryInputNetNames());
            addAll(netNames, corridor.victimExistingNetNames());
            addAll(pinNames, corridor.movedSinkPinNames());
            return new AnchorSet(Set.copyOf(netNames), Set.copyOf(pinNames));
        }

        private boolean empty() {
            return netNames.isEmpty() && pinNames.isEmpty();
        }
    }

    private static void addAll(Set<String> target, Collection<String> values) {
        if (target == null || values == null) {
            return;
        }
        for (String value : values) {
            if (value != null && !value.isEmpty()) {
                target.add(value);
            }
        }
    }
}
