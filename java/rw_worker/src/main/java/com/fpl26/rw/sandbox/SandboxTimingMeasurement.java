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
     * design, or for a max path in a candidate-local net region. Those queries
     * can choose unchanged side paths and make the sandbox compare the wrong
     * object. Instead it builds a bounded TimingGraph from selected Vivado path
     * skeleton nets plus SandboxTimingIntent anchors/remaps, then measures only
     * the known Vivado start/end skeletons. If no selected skeleton can be
     * resolved, the optional sandbox returns an inconclusive measurement.
     */
    public static TimingSnapshot measure(Design design, SandboxEditPlan plan) {
        if (design == null) {
            return TimingSnapshot.failure(
                "java.lang.IllegalArgumentException",
                "sandbox timing measurement requires a design"
            );
        }
        try {
            SandboxTimingIntent timingIntent = plan == null
                ? SandboxTimingIntent.empty()
                : plan.timingIntent();
            SandboxTimingIntent safeIntent = timingIntent == null
                ? SandboxTimingIntent.empty()
                : timingIntent;
            PathSelection selection = selectPaths(safeIntent);
            if (!selection.usable()) {
                return TimingSnapshot.unavailable(selection.status(), selection.reason());
            }
            NetSelection nets = resolveTimingNets(design, safeIntent, selection.paths());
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
        Map<String, String> pinRemaps = pathPinRemaps(plan);
        List<String> pins = new ArrayList<>();
        for (WorkerCriticalPathSegment segment : path.segments()) {
            String sourcePin = resolvedSourcePin(design, segment, pinRemaps);
            String sinkPin = resolvedSinkPin(design, segment, pinRemaps);
            if (!sourcePin.isEmpty()) {
                pins.add(sourcePin);
            }
            if (!sinkPin.isEmpty()) {
                pins.add(sinkPin);
            }
        }
        return dedupeConsecutivePins(pins);
    }

    private static Map<String, String> pathPinRemaps(SandboxEditPlan plan) {
        if (plan == null || plan.timingIntent().pathPinRemaps().isEmpty()) {
            return Map.of();
        }
        Map<String, String> remaps = new LinkedHashMap<>();
        for (PathPinRemap remap : plan.timingIntent().pathPinRemaps()) {
            if (
                remap != null
                    && !remap.originalPinName().isEmpty()
                    && !remap.replacementPinName().isEmpty()
            ) {
                remaps.putIfAbsent(remap.originalPinName(), remap.replacementPinName());
            }
        }
        return Map.copyOf(remaps);
    }

    private static String resolvedSourcePin(
        Design design,
        WorkerCriticalPathSegment segment,
        Map<String, String> pinRemaps
    ) {
        String remapped = remappedPinIfPresent(design, segment.sourcePinName(), pinRemaps);
        if (!remapped.isEmpty()) {
            return remapped;
        }
        Net currentNet = currentSegmentNet(design, segment);
        String currentSource = logicalSourcePin(design, currentNet);
        return currentSource.isEmpty() ? segment.sourcePinName() : currentSource;
    }

    private static String resolvedSinkPin(
        Design design,
        WorkerCriticalPathSegment segment,
        Map<String, String> pinRemaps
    ) {
        String remapped = remappedPinIfPresent(design, segment.sinkPinName(), pinRemaps);
        return remapped.isEmpty() ? segment.sinkPinName() : remapped;
    }

    private static String remappedPinIfPresent(
        Design design,
        String logicalPin,
        Map<String, String> pinRemaps
    ) {
        if (logicalPin == null || logicalPin.isEmpty() || pinRemaps == null || pinRemaps.isEmpty()) {
            return "";
        }
        String replacement = pinRemaps.get(logicalPin);
        return logicalPinExists(design, replacement) ? replacement : "";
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

    private static PathSelection selectPaths(SandboxTimingIntent intent) {
        List<WorkerCriticalPath> uniquePaths = uniqueCriticalPaths(intent.criticalPaths());
        if (uniquePaths.isEmpty()) {
            return PathSelection.unavailable(
                "skeleton_no_critical_paths",
                "sandbox timing requires at least one Vivado critical path skeleton"
            );
        }
        AnchorSet anchors = AnchorSet.from(intent);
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
                    || anchors.cellNames().contains(cellName(segment.sourcePinName()))
                    || anchors.cellNames().contains(cellName(segment.sinkPinName()))
            ) {
                count++;
            }
        }
        return count;
    }

    private static NetSelection resolveTimingNets(
        Design design,
        SandboxTimingIntent intent,
        List<WorkerCriticalPath> selectedPaths
    ) {
        LinkedHashSet<Net> nets = new LinkedHashSet<>();
        for (WorkerCriticalPath path : selectedPaths) {
            for (WorkerCriticalPathSegment segment : path.segments()) {
                addNet(nets, currentSegmentNet(design, segment));
            }
        }
        for (String netName : AnchorSet.from(intent).netNames()) {
            addNet(nets, design.getNet(netName));
        }
        for (String movedSinkPin : intent.movedSinkPinNames()) {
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

    private static boolean logicalPinExists(Design design, String logicalPin) {
        if (design == null || logicalPin == null || logicalPin.isEmpty()) {
            return false;
        }
        int slash = logicalPin.lastIndexOf('/');
        if (slash <= 0 || slash >= logicalPin.length() - 1) {
            return false;
        }
        Cell cell = design.getCell(logicalPin.substring(0, slash));
        if (cell == null) {
            return false;
        }
        String pin = logicalPin.substring(slash + 1);
        try {
            return cell.getPinMappingsL2P().containsKey(pin)
                || cell.getPinMappingsP2L().containsKey(pin)
                || cell.getSiteWireNameFromLogicalPin(pin) != null;
        } catch (RuntimeException exc) {
            return false;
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

    private record AnchorSet(Set<String> netNames, Set<String> pinNames, Set<String> cellNames) {
        private static AnchorSet from(SandboxTimingIntent intent) {
            LinkedHashSet<String> netNames = new LinkedHashSet<>();
            LinkedHashSet<String> pinNames = new LinkedHashSet<>();
            LinkedHashSet<String> cellNames = new LinkedHashSet<>();
            if (intent == null) {
                return new AnchorSet(Set.of(), Set.of(), Set.of());
            }
            addAll(netNames, intent.affectedNetNames());
            addAll(netNames, intent.reroutedNetNames());
            addAll(netNames, intent.createdOrDestinationNetNames());
            addAll(netNames, intent.burdenedExistingNetNames());
            addAll(netNames, intent.boundaryNetNames());
            addAll(pinNames, intent.movedPinNames());
            addAll(pinNames, intent.movedSinkPinNames());
            addAll(cellNames, intent.movedCellNames());
            for (PathPinRemap remap : intent.pathPinRemaps()) {
                if (remap != null) {
                    if (!remap.originalPinName().isEmpty()) {
                        pinNames.add(remap.originalPinName());
                    }
                    if (!remap.replacementPinName().isEmpty()) {
                        pinNames.add(remap.replacementPinName());
                    }
                }
            }
            for (NetRemap remap : intent.netRemaps()) {
                if (remap != null) {
                    if (!remap.originalNetName().isEmpty()) {
                        netNames.add(remap.originalNetName());
                    }
                    if (!remap.replacementNetName().isEmpty()) {
                        netNames.add(remap.replacementNetName());
                    }
                }
            }
            return new AnchorSet(Set.copyOf(netNames), Set.copyOf(pinNames), Set.copyOf(cellNames));
        }

        private boolean empty() {
            return netNames.isEmpty() && pinNames.isEmpty() && cellNames.isEmpty();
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
