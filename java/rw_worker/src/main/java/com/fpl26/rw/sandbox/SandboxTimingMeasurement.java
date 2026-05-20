package com.fpl26.rw.sandbox;

import com.fpl26.rw.context.WorkerCriticalPath;
import com.fpl26.rw.context.WorkerCriticalPathSegment;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SiteInst;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.edif.EDIFCellInst;
import com.xilinx.rapidwright.edif.EDIFPort;
import com.xilinx.rapidwright.rwroute.RWRouteConfig;
import com.xilinx.rapidwright.timing.TimingEdge;
import com.xilinx.rapidwright.timing.TimingGraph;
import com.xilinx.rapidwright.timing.TimingManager;

import java.io.OutputStream;
import java.io.PrintStream;
import java.util.ArrayList;
import java.util.ArrayDeque;
import java.util.Collection;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Queue;
import java.util.Set;

public final class SandboxTimingMeasurement {
    public static final String TIMING_MODE = "bounded_relief_burden_ensemble_worst_rw_delay";

    private static final int MAX_SELECTED_PATHS = 96;
    private static final int MAX_SELECTED_SEGMENTS = 1024;
    private static final int MAX_TIMING_NETS = 512;
    private static final int MAX_TIMING_TOTAL_PIPS = 64_000;
    private static final int MAX_SINGLE_NET_FANOUT = 2_048;
    private static final int MAX_SINGLE_NET_PIPS = 12_000;
    private static final int MAX_BURDEN_PROBES = 256;
    private static final int MAX_BURDEN_PROBES_PER_NET = 32;
    private static final int MAX_DOWNSTREAM_PROBES = 256;
    private static final int MAX_DOWNSTREAM_PROBES_PER_SEED = 16;
    private static final int MAX_DOWNSTREAM_CELLS_PER_SEED = 256;
    private static final int MAX_DOWNSTREAM_NETS_PER_SEED = 256;
    private static final int MAX_DOWNSTREAM_DEPTH = 12;
    private static final int MAX_FULL_DOWNSTREAM_PATH_EDGES = 96;

    private SandboxTimingMeasurement() {
    }

    /*
     * The sandbox is an optional chooser, not signoff. It receives:
     *   - Vivado critical path skeletons collected once by the Python/Vivado layer.
     *   - Generic edit anchors from SandboxEditPlan lowering.
     *   - A RapidWright Design copy after optional sandbox edit and route repair.
     *
     * It deliberately does not ask RapidWright for the max path in the whole
     * design, and it does not add Vivado and RapidWright delays together. It
     * builds one bounded ensemble and compares no-op/edit RW delays inside
     * that same ensemble:
     *
     *   1. relief probes: fixed top-K Vivado critical path skeletons.
     *   2. branch burden probes: existing source-to-sink branches on affected,
     *      rerouted, boundary, or burdened-existing nets.
     *   3. downstream burden probes: full bounded timing-graph paths from the
     *      current driver of a moved/affected sink through its downstream cone
     *      to sequential endpoints.
     *
     * The sandbox score is the slowest resolved probe in that bounded ensemble.
     * No-op is just candidate zero with the same ensemble. The intent anchors
     * are resolution/probe hints, not path-selection filters or scoring weights.
     */
    public static TimingSnapshot measure(Design design, SandboxEditPlan plan) {
        return measure(design, plan, SandboxAffectedPathResolver.DEFAULT_PROBE_BUDGET);
    }

    public static TimingSnapshot measure(Design design, SandboxEditPlan plan, int probeBudget) {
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
            SandboxAffectedPathResolver.Result pathResolution =
                SandboxAffectedPathResolver.resolve(
                    safeIntent.criticalPaths(),
                    plan == null ? List.of() : plan.affectedBranchSeeds(),
                    probeBudget
                );
            PathSelection selection = selectPaths(safeIntent, pathResolution.fullPaths());
            if (!selection.usable()) {
                return TimingSnapshot.unavailable(
                    selection.status(),
                    selection.reason(),
                    pathResolution.coverageSummary().toMap()
                );
            }
            BurdenProbeSelection burdenProbes = selectBurdenProbes(design, safeIntent);
            DownstreamProbeSelection downstreamProbes =
                selectDownstreamProbes(design, safeIntent);
            NetSelection nets = resolveTimingNets(
                design,
                safeIntent,
                selection.paths(),
                burdenProbes.probes(),
                downstreamProbes.timingNets()
            );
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
            double reliefWorstDelayPs = Double.NEGATIVE_INFINITY;
            double burdenWorstDelayPs = Double.NEGATIVE_INFINITY;
            double downstreamWorstDelayPs = Double.NEGATIVE_INFINITY;
            String downstreamWorstPathId = "";
            String worstPathKind = "";
            String worstPathId = "";
            int resolvedPathCount = 0;
            int unresolvedPathCount = 0;
            int resolvedSegmentCount = 0;
            int unresolvedSegmentCount = 0;
            for (WorkerCriticalPath path : selection.paths()) {
                List<String> resolvedPins = resolvedPinNames(design, plan, path);
                List<TimingEdge> edges = timingEdgesOfPath(
                    graph,
                    resolvedPins,
                    1
                );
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
                reliefWorstDelayPs = Math.max(reliefWorstDelayPs, delayPs);
                if (delayPs > worstDelayPs) {
                    worstDelayPs = delayPs;
                    worstPathKind = "relief_vivado_critical";
                    worstPathId = "path_index=" + path.pathIndex();
                }
            }
            int resolvedBranchBurdenProbeCount = 0;
            int unresolvedBranchBurdenProbeCount = 0;
            for (BurdenProbe probe : burdenProbes.probes()) {
                List<TimingEdge> edges = timingEdgesOfPath(
                    graph,
                    List.of(probe.sourcePinName(), probe.sinkPinName()),
                    1
                );
                if (edges.isEmpty()) {
                    unresolvedBranchBurdenProbeCount++;
                    continue;
                }
                double delayPs = delayPs(edges);
                if (!Double.isFinite(delayPs)) {
                    unresolvedBranchBurdenProbeCount++;
                    continue;
                }
                resolvedBranchBurdenProbeCount++;
                burdenWorstDelayPs = Math.max(burdenWorstDelayPs, delayPs);
                if (delayPs > worstDelayPs) {
                    worstDelayPs = delayPs;
                    worstPathKind = "burden_existing_net_branch";
                    worstPathId = probe.id();
                }
            }
            int resolvedDownstreamProbeCount = 0;
            int unresolvedDownstreamProbeCount = 0;
            for (FullPathProbe probe : downstreamProbes.probes()) {
                List<TimingEdge> edges = timingEdgesOfPath(
                    graph,
                    probe.pinNames(),
                    1
                );
                if (edges.isEmpty() || edges.size() > MAX_FULL_DOWNSTREAM_PATH_EDGES) {
                    unresolvedDownstreamProbeCount++;
                    continue;
                }
                double delayPs = delayPs(edges);
                if (!Double.isFinite(delayPs)) {
                    unresolvedDownstreamProbeCount++;
                    continue;
                }
                resolvedDownstreamProbeCount++;
                if (delayPs > downstreamWorstDelayPs) {
                    downstreamWorstDelayPs = delayPs;
                    downstreamWorstPathId = probe.id();
                }
                burdenWorstDelayPs = Math.max(burdenWorstDelayPs, delayPs);
                if (delayPs > worstDelayPs) {
                    worstDelayPs = delayPs;
                    worstPathKind = "burden_downstream_full_path";
                    worstPathId = probe.id();
                }
            }
            if (resolvedPathCount == 0 || !Double.isFinite(worstDelayPs)) {
                return TimingSnapshot.unavailable(
                    "skeleton_timing_unavailable",
                    "no selected Vivado critical path skeleton resolved in RapidWright TimingGraph",
                    selection.indices(),
                    0,
                    selection.totalSegmentCount(),
                    selection.editedSegmentCount(),
                    selection.touchedEdit(),
                    pathResolution.coverageSummary().toMap()
                );
            }
            return new TimingSnapshot(
                worstDelayPs,
                Double.isFinite(reliefWorstDelayPs) ? reliefWorstDelayPs : null,
                Double.isFinite(burdenWorstDelayPs) ? burdenWorstDelayPs : null,
                TIMING_MODE,
                "ok",
                selection.indices(),
                resolvedPathCount,
                unresolvedPathCount,
                resolvedSegmentCount,
                unresolvedSegmentCount,
                selection.touchedEdit(),
                selection.editedSegmentCount(),
                selection.paths().size(),
                burdenProbes.probes().size() + downstreamProbes.probes().size(),
                resolvedBranchBurdenProbeCount + resolvedDownstreamProbeCount,
                unresolvedBranchBurdenProbeCount + unresolvedDownstreamProbeCount,
                downstreamProbes.probes().size(),
                resolvedDownstreamProbeCount,
                unresolvedDownstreamProbeCount,
                Double.isFinite(downstreamWorstDelayPs) ? downstreamWorstDelayPs : null,
                downstreamWorstPathId,
                worstPathKind,
                worstPathId,
                "ok",
                "",
                "",
                0,
                0,
                "",
                "",
                pathResolution.coverageSummary().toMap()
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
        List<String> pinNames,
        int minExpectedEdges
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
                if (edges == null || edges.size() < Math.max(1, minExpectedEdges)) {
                    return List.of();
                }
                return edges;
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

    private static BurdenProbeSelection selectBurdenProbes(
        Design design,
        SandboxTimingIntent intent
    ) {
        if (design == null || intent == null) {
            return new BurdenProbeSelection(List.of(), 0, 0);
        }
        AnchorSet anchors = AnchorSet.from(intent);
        LinkedHashSet<String> excludedPins = new LinkedHashSet<>();
        addAll(excludedPins, intent.movedPinNames());
        addAll(excludedPins, intent.movedSinkPinNames());
        LinkedHashSet<String> excludedCells = new LinkedHashSet<>();
        addAll(excludedCells, intent.movedCellNames());
        List<BurdenProbe> probes = new ArrayList<>();
        LinkedHashSet<String> probeIds = new LinkedHashSet<>();
        int discoveredProbeCount = 0;
        for (BurdenProbePath path : intent.burdenProbePaths()) {
            if (
                path == null
                    || path.sourcePinName().isEmpty()
                    || path.sinkPinName().isEmpty()
            ) {
                continue;
            }
            Net net = burdenProbeNetForPath(design, path);
            if (isClockOrStatic(net) || net.getSource() == null) {
                continue;
            }
            discoveredProbeCount++;
            BurdenProbe probe = new BurdenProbe(
                net.getName(),
                path.sourcePinName(),
                path.sinkPinName()
            );
            if (probes.size() < MAX_BURDEN_PROBES && probeIds.add(probe.id())) {
                probes.add(probe);
            }
        }
        for (String sinkPin : intent.burdenProbeSinkPinNames()) {
            if (sinkPin == null || sinkPin.isEmpty()) {
                continue;
            }
            Net net = burdenProbeNetForSink(design, intent, sinkPin);
            if (isClockOrStatic(net) || net.getSource() == null) {
                continue;
            }
            String sourcePin = logicalSourcePin(design, net);
            if (sourcePin.isEmpty()) {
                continue;
            }
            discoveredProbeCount++;
            BurdenProbe probe = new BurdenProbe(net.getName(), sourcePin, sinkPin);
            if (probes.size() < MAX_BURDEN_PROBES && probeIds.add(probe.id())) {
                probes.add(probe);
            }
        }
        for (String netName : comparableBurdenNetNames(intent)) {
            Net net = design.getNet(netName);
            if (isClockOrStatic(net) || net.getSource() == null || net.getSinkPins() == null) {
                continue;
            }
            String sourcePin = logicalSourcePin(design, net);
            if (sourcePin.isEmpty()) {
                continue;
            }
            List<String> sinkPins = new ArrayList<>();
            for (SitePinInst sink : net.getSinkPins()) {
                String sinkPin = logicalPinForSitePin(design, sink);
                if (
                    sinkPin.isEmpty()
                        || sinkPin.equals(sourcePin)
                        || excludedPins.contains(sinkPin)
                        || anchors.pinNames().contains(sinkPin)
                        || excludedCells.contains(cellName(sinkPin))
                ) {
                    continue;
                }
                sinkPins.add(sinkPin);
            }
            sinkPins.sort(String::compareTo);
            LinkedHashSet<String> uniqueSinks = new LinkedHashSet<>(sinkPins);
            int keptForNet = 0;
            for (String sinkPin : uniqueSinks) {
                discoveredProbeCount++;
                if (keptForNet >= MAX_BURDEN_PROBES_PER_NET) {
                    continue;
                }
                if (probes.size() >= MAX_BURDEN_PROBES) {
                    continue;
                }
                BurdenProbe probe = new BurdenProbe(netName, sourcePin, sinkPin);
                if (!probeIds.add(probe.id())) {
                    continue;
                }
                probes.add(probe);
                keptForNet++;
            }
        }
        return new BurdenProbeSelection(
            List.copyOf(probes),
            discoveredProbeCount,
            Math.max(0, discoveredProbeCount - probes.size())
        );
    }

    private static DownstreamProbeSelection selectDownstreamProbes(
        Design design,
        SandboxTimingIntent intent
    ) {
        if (design == null || intent == null) {
            return new DownstreamProbeSelection(List.of(), Set.of(), 0, 0);
        }
        LinkedHashSet<String> seedPins = downstreamSeedPins(design, intent);
        LinkedHashSet<String> probeIds = new LinkedHashSet<>();
        LinkedHashSet<Net> timingNets = new LinkedHashSet<>();
        List<List<FullPathProbe>> probesBySeed = new ArrayList<>();
        int discoveredProbeCount = 0;
        for (String seedPin : seedPins) {
            DownstreamCone cone = downstreamConeFromSeed(design, seedPin);
            addAllNets(timingNets, cone.timingNets());
            if (cone.sourcePinName().isEmpty()) {
                continue;
            }
            List<FullPathProbe> seedProbes = new ArrayList<>();
            for (FullPathProbe coneProbe : cone.probes()) {
                String endpointPin = coneProbe.endpointPinName();
                if (
                    endpointPin == null
                        || endpointPin.isEmpty()
                        || endpointPin.equals(cone.sourcePinName())
                ) {
                    continue;
                }
                discoveredProbeCount++;
                FullPathProbe probe = new FullPathProbe(
                    cone.sourceNetName(),
                    cone.sourcePinName(),
                    seedPin,
                    endpointPin,
                    coneProbe.pinNames()
                );
                if (!probeIds.add(probe.id())) {
                    continue;
                }
                seedProbes.add(probe);
                if (seedProbes.size() >= MAX_DOWNSTREAM_PROBES_PER_SEED) {
                    break;
                }
            }
            if (!seedProbes.isEmpty()) {
                probesBySeed.add(List.copyOf(seedProbes));
            }
        }
        List<FullPathProbe> probes = new ArrayList<>();
        for (
            int probeIndex = 0;
            probeIndex < MAX_DOWNSTREAM_PROBES_PER_SEED && probes.size() < MAX_DOWNSTREAM_PROBES;
            probeIndex++
        ) {
            for (List<FullPathProbe> seedProbes : probesBySeed) {
                if (probes.size() >= MAX_DOWNSTREAM_PROBES) {
                    break;
                }
                if (probeIndex < seedProbes.size()) {
                    probes.add(seedProbes.get(probeIndex));
                }
            }
        }
        return new DownstreamProbeSelection(
            List.copyOf(probes),
            Set.copyOf(timingNets),
            discoveredProbeCount,
            Math.max(0, discoveredProbeCount - probes.size())
        );
    }

    private static LinkedHashSet<String> downstreamSeedPins(
        Design design,
        SandboxTimingIntent intent
    ) {
        LinkedHashSet<String> seedPins = new LinkedHashSet<>();
        addAll(seedPins, intent.movedSinkPinNames());
        addAll(seedPins, intent.burdenProbeSinkPinNames());
        for (String movedPin : intent.movedPinNames()) {
            if (isInputPin(design, movedPin)) {
                seedPins.add(movedPin);
            }
        }
        for (String movedCellName : intent.movedCellNames()) {
            Cell movedCell = design.getCell(movedCellName);
            for (String inputPin : logicalInputPins(movedCell)) {
                seedPins.add(movedCellName + "/" + inputPin);
            }
        }
        for (String netName : downstreamSeedNetNames(intent)) {
            Net net = design.getNet(netName);
            if (isClockOrStatic(net) || net.getSinkPins() == null) {
                continue;
            }
            List<String> pins = new ArrayList<>();
            for (SitePinInst sink : net.getSinkPins()) {
                String sinkPin = logicalPinForSitePin(design, sink);
                if (!sinkPin.isEmpty()) {
                    pins.add(sinkPin);
                }
            }
            pins.sort(String::compareTo);
            seedPins.addAll(pins);
        }
        return seedPins;
    }

    private static List<String> downstreamSeedNetNames(SandboxTimingIntent intent) {
        LinkedHashSet<String> netNames = new LinkedHashSet<>();
        if (intent != null) {
            addAll(netNames, intent.affectedNetNames());
            addAll(netNames, intent.reroutedNetNames());
            addAll(netNames, intent.createdOrDestinationNetNames());
            addAll(netNames, intent.burdenedExistingNetNames());
            addAll(netNames, intent.boundaryNetNames());
        }
        return List.copyOf(netNames);
    }

    private static DownstreamCone downstreamConeFromSeed(Design design, String seedPin) {
        if (design == null || seedPin == null || seedPin.isEmpty()) {
            return DownstreamCone.empty();
        }
        Net sourceNet = connectedNet(design, seedPin);
        if (isClockOrStatic(sourceNet) || sourceNet.getSource() == null) {
            return DownstreamCone.empty();
        }
        String sourcePin = logicalSourcePin(design, sourceNet);
        if (sourcePin.isEmpty()) {
            return DownstreamCone.empty();
        }
        LinkedHashSet<Net> timingNets = new LinkedHashSet<>();
        addNet(timingNets, sourceNet);
        List<FullPathProbe> probes = new ArrayList<>();
        LinkedHashSet<String> probeIds = new LinkedHashSet<>();
        Queue<ConeCell> queue = new ArrayDeque<>();
        LinkedHashSet<String> visitedCells = new LinkedHashSet<>();
        String seedCellName = cellName(seedPin);
        List<String> seedPath = dedupeConsecutivePins(List.of(sourcePin, seedPin));
        if (isSequentialEndpointPin(design, seedPin)) {
            FullPathProbe probe = new FullPathProbe(
                sourceNet.getName(),
                sourcePin,
                seedPin,
                seedPin,
                seedPath
            );
            if (probeIds.add(probe.id())) {
                probes.add(probe);
            }
        } else if (!seedCellName.isEmpty()) {
            queue.add(new ConeCell(seedCellName, 0, seedPath));
        }
        while (
            !queue.isEmpty()
                && visitedCells.size() < MAX_DOWNSTREAM_CELLS_PER_SEED
                && timingNets.size() < MAX_DOWNSTREAM_NETS_PER_SEED
                && probes.size() < MAX_DOWNSTREAM_PROBES_PER_SEED
        ) {
            ConeCell item = queue.remove();
            if (item.depth() > MAX_DOWNSTREAM_DEPTH || !visitedCells.add(item.cellName())) {
                continue;
            }
            Cell cell = design.getCell(item.cellName());
            if (cell == null) {
                continue;
            }
            for (String outputPin : logicalOutputPins(cell)) {
                Net net = connectedNet(design, cell.getName() + "/" + outputPin);
                if (isClockOrStatic(net) || net.getSinkPins() == null) {
                    continue;
                }
                addNet(timingNets, net);
                List<String> sinkPins = new ArrayList<>();
                for (SitePinInst sink : net.getSinkPins()) {
                    String sinkPin = logicalPinForSitePin(design, sink);
                    if (!sinkPin.isEmpty()) {
                        sinkPins.add(sinkPin);
                    }
                }
                sinkPins.sort(String::compareTo);
                for (String sinkPin : sinkPins) {
                    if (probes.size() >= MAX_DOWNSTREAM_PROBES_PER_SEED) {
                        break;
                    }
                    List<String> nextPath = new ArrayList<>(item.pathPins());
                    nextPath.add(cell.getName() + "/" + outputPin);
                    nextPath.add(sinkPin);
                    nextPath = dedupeConsecutivePins(nextPath);
                    if (isSequentialEndpointPin(design, sinkPin)) {
                        FullPathProbe probe = new FullPathProbe(
                            sourceNet.getName(),
                            sourcePin,
                            seedPin,
                            sinkPin,
                            nextPath
                        );
                        if (probeIds.add(probe.id())) {
                            probes.add(probe);
                        }
                        continue;
                    }
                    String nextCellName = cellName(sinkPin);
                    if (
                        !nextCellName.isEmpty()
                            && !visitedCells.contains(nextCellName)
                            && item.depth() + 1 <= MAX_DOWNSTREAM_DEPTH
                    ) {
                        queue.add(new ConeCell(nextCellName, item.depth() + 1, nextPath));
                    }
                }
            }
        }
        return new DownstreamCone(
            sourceNet.getName(),
            sourcePin,
            List.copyOf(probes),
            Set.copyOf(timingNets)
        );
    }

    private static List<String> comparableBurdenNetNames(SandboxTimingIntent intent) {
        LinkedHashSet<String> netNames = new LinkedHashSet<>();
        if (intent != null) {
            addAll(netNames, intent.affectedNetNames());
            addAll(netNames, intent.reroutedNetNames());
            addAll(netNames, intent.burdenedExistingNetNames());
            addAll(netNames, intent.boundaryNetNames());
        }
        return List.copyOf(netNames);
    }

    private static Net burdenProbeNetForSink(
        Design design,
        SandboxTimingIntent intent,
        String sinkPin
    ) {
        Net connected = connectedNet(design, sinkPin);
        if (!isClockOrStatic(connected) && connected.getSource() != null) {
            return connected;
        }
        for (String netName : comparableBurdenNetNames(intent)) {
            Net net = design == null ? null : design.getNet(netName);
            if (!isClockOrStatic(net) && net.getSource() != null && !logicalSourcePin(design, net).isEmpty()) {
                return net;
            }
        }
        return null;
    }

    private static Net burdenProbeNetForPath(Design design, BurdenProbePath path) {
        if (design == null || path == null) {
            return null;
        }
        if (!path.netName().isEmpty()) {
            Net explicit = design.getNet(path.netName());
            if (!isClockOrStatic(explicit) && explicit.getSource() != null) {
                return explicit;
            }
        }
        Net connected = connectedNet(design, path.sinkPinName());
        if (!isClockOrStatic(connected) && connected.getSource() != null) {
            return connected;
        }
        return null;
    }

    private static PathSelection selectPaths(
        SandboxTimingIntent intent,
        Collection<WorkerCriticalPath> resolvedFullPaths
    ) {
        List<WorkerCriticalPath> uniquePaths = uniqueCriticalPaths(resolvedFullPaths);
        if (uniquePaths.isEmpty()) {
            return PathSelection.unavailable(
                "skeleton_no_critical_paths",
                "sandbox timing requires at least one resolved full critical path probe"
            );
        }
        List<WorkerCriticalPath> selected = new ArrayList<>();
        for (WorkerCriticalPath path : uniquePaths) {
            selected.add(path);
            if (selected.size() >= MAX_SELECTED_PATHS) {
                break;
            }
        }
        AnchorSet anchors = AnchorSet.from(intent);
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
        List<WorkerCriticalPath> selectedPaths,
        List<BurdenProbe> burdenProbes,
        Collection<Net> downstreamTimingNets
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
        for (String burdenSinkPin : intent.burdenProbeSinkPinNames()) {
            addNet(nets, connectedNet(design, burdenSinkPin));
        }
        if (burdenProbes != null) {
            for (BurdenProbe probe : burdenProbes) {
                addNet(nets, design.getNet(probe.netName()));
            }
        }
        addAllNets(nets, downstreamTimingNets);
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

    private static boolean isInputPin(Design design, String logicalPin) {
        Cell cell = cellForLogicalPin(design, logicalPin);
        return isInputPin(cell, pinName(logicalPin));
    }

    private static boolean isInputPin(Cell cell, String pin) {
        if (cell == null) {
            return false;
        }
        EDIFPort port = edifPort(cell, pin);
        if (port != null) {
            try {
                return port.isInput();
            } catch (RuntimeException ignored) {
                return false;
            }
        }
        return inputPinNameFallback(pin);
    }

    private static boolean isOutputPin(Cell cell, String pinName) {
        if (cell == null || pinName == null || pinName.isEmpty()) {
            return false;
        }
        EDIFPort port = edifPort(cell, pinName);
        if (port != null) {
            try {
                return port.isOutput();
            } catch (RuntimeException ignored) {
                return false;
            }
        }
        return outputPinNameFallback(pinName);
    }

    private static List<String> logicalOutputPins(Cell cell) {
        if (cell == null || cell.getPinMappingsL2P() == null) {
            return List.of();
        }
        List<String> pins = new ArrayList<>();
        for (String pinName : cell.getPinMappingsL2P().keySet()) {
            if (isOutputPin(cell, pinName)) {
                pins.add(pinName);
            }
        }
        pins.sort(String::compareTo);
        return List.copyOf(pins);
    }

    private static List<String> logicalInputPins(Cell cell) {
        if (cell == null || cell.getPinMappingsL2P() == null) {
            return List.of();
        }
        List<String> pins = new ArrayList<>();
        for (String pinName : cell.getPinMappingsL2P().keySet()) {
            if (isInputPin(cell, pinName)) {
                pins.add(pinName);
            }
        }
        pins.sort(String::compareTo);
        return List.copyOf(pins);
    }

    private static boolean isSequentialEndpointPin(Design design, String logicalPin) {
        Cell cell = cellForLogicalPin(design, logicalPin);
        if (cell == null) {
            return false;
        }
        String pin = pinName(logicalPin);
        if (pin.isEmpty() || isClockPinName(pin) || !isInputPin(design, logicalPin)) {
            return false;
        }
        String type = safeCellType(cell);
        return type.startsWith("FD")
            || type.startsWith("LD")
            || type.startsWith("RAM")
            || type.startsWith("URAM")
            || type.startsWith("FIFO")
            || type.startsWith("DSP")
            || type.contains("RAMB")
            || type.contains("URAM")
            || type.contains("DSP");
    }

    private static Cell cellForLogicalPin(Design design, String logicalPin) {
        if (design == null || logicalPin == null || logicalPin.isEmpty()) {
            return null;
        }
        String cellName = cellName(logicalPin);
        return cellName.isEmpty() ? null : design.getCell(cellName);
    }

    private static EDIFPort edifPort(Cell cell, String pinName) {
        if (cell == null || pinName == null || pinName.isEmpty()) {
            return null;
        }
        try {
            EDIFCellInst inst = cell.getEDIFCellInst();
            return inst == null ? null : inst.getPort(pinName);
        } catch (RuntimeException exc) {
            return null;
        }
    }

    private static boolean outputPinNameFallback(String pinName) {
        String pin = pinName == null ? "" : pinName.toUpperCase();
        return pin.equals("O")
            || pin.equals("Q")
            || pin.equals("CO")
            || pin.matches("O\\d+")
            || pin.matches("Q\\d+")
            || pin.startsWith("O[")
            || pin.startsWith("Q[")
            || pin.startsWith("DO")
            || pin.startsWith("DOUT")
            || pin.startsWith("OUT")
            || pin.equals("S")
            || pin.startsWith("S[")
            || pin.startsWith("P[");
    }

    private static boolean inputPinNameFallback(String pinName) {
        String pin = pinName == null ? "" : pinName.toUpperCase();
        return !pin.isEmpty() && !outputPinNameFallback(pin);
    }

    private static boolean isClockPinName(String pinName) {
        String pin = pinName == null ? "" : pinName.toUpperCase();
        return pin.equals("C")
            || pin.equals("CLK")
            || pin.startsWith("CLK")
            || pin.equals("G")
            || pin.equals("GCLK");
    }

    private static String safeCellType(Cell cell) {
        if (cell == null) {
            return "";
        }
        try {
            String type = cell.getType();
            return type == null ? "" : type.toUpperCase();
        } catch (RuntimeException exc) {
            return "";
        }
    }

    private static String logicalSourcePin(Design design, Net net) {
        if (design == null || net == null || net.getSource() == null) {
            return "";
        }
        return logicalPinForSitePin(design, net.getSource());
    }

    private static String logicalPinForSitePin(Design design, SitePinInst sitePin) {
        if (design == null || sitePin == null) {
            return "";
        }
        SiteInst siteInst = sitePin.getSiteInst();
        if (siteInst == null) {
            return "";
        }
        String siteWireName = safeSiteWireName(sitePin);
        String sitePinName = safeSitePinName(sitePin);
        for (Cell cell : design.getCells()) {
            if (cell == null || cell.getSiteInst() == null || !cell.getSiteInst().equals(siteInst)) {
                continue;
            }
            for (String logicalPin : cell.getPinMappingsL2P().keySet()) {
                try {
                    SitePinInst mapped = cell.getSitePinFromLogicalPin(logicalPin, List.of());
                    if (sitePin.equals(mapped)) {
                        return cell.getName() + "/" + logicalPin;
                    }
                } catch (RuntimeException ignored) {
                    // Continue searching other logical pins in the same site.
                }
                try {
                    String logicalSiteWire = cell.getSiteWireNameFromLogicalPin(logicalPin);
                    if (
                        sameNonEmpty(siteWireName, logicalSiteWire)
                            || sameNonEmpty(sitePinName, logicalSiteWire)
                    ) {
                        return cell.getName() + "/" + logicalPin;
                    }
                } catch (RuntimeException ignored) {
                    // Continue searching other logical pins in the same site.
                }
                try {
                    String correspondingSitePin = cell.getCorrespondingSitePinName(logicalPin);
                    if (sameNonEmpty(sitePinName, correspondingSitePin)) {
                        return cell.getName() + "/" + logicalPin;
                    }
                } catch (RuntimeException ignored) {
                    // Continue searching other logical pins in the same site.
                }
            }
        }
        return "";
    }

    private static boolean sameNonEmpty(String left, String right) {
        return left != null && !left.isEmpty() && left.equals(right);
    }

    private static String safeSiteWireName(SitePinInst sitePin) {
        if (sitePin == null) {
            return "";
        }
        try {
            String wire = sitePin.getSiteWireName();
            return wire == null ? "" : wire;
        } catch (RuntimeException exc) {
            return "";
        }
    }

    private static String safeSitePinName(SitePinInst sitePin) {
        if (sitePin == null) {
            return "";
        }
        try {
            String name = sitePin.getSitePinName();
            return normalizeSitePinName(name);
        } catch (RuntimeException exc) {
            return "";
        }
    }

    private static String normalizeSitePinName(String name) {
        if (name == null || name.isEmpty()) {
            return "";
        }
        int dot = name.lastIndexOf('.');
        if (dot >= 0 && dot + 1 < name.length()) {
            return name.substring(dot + 1);
        }
        return name;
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
        return slash < 0 || slash >= logicalPin.length() - 1 ? "" : logicalPin.substring(slash + 1);
    }

    private static void addNet(Set<Net> nets, Net net) {
        if (nets != null && net != null) {
            nets.add(net);
        }
    }

    private static void addAllNets(Set<Net> target, Collection<Net> values) {
        if (target == null || values == null) {
            return;
        }
        for (Net value : values) {
            addNet(target, value);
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
        Double reliefWorstDelayPs,
        Double burdenWorstDelayPs,
        String timingMode,
        String timingStatus,
        List<Integer> selectedPathIndices,
        int resolvedPathCount,
        int unresolvedPathCount,
        int resolvedSegmentCount,
        int unresolvedSegmentCount,
        boolean selectedPathTouchedEdit,
        int selectedPathEditedSegmentCount,
        int reliefPathCount,
        int burdenProbeCount,
        int resolvedBurdenProbeCount,
        int unresolvedBurdenProbeCount,
        int downstreamProbeCount,
        int resolvedDownstreamProbeCount,
        int unresolvedDownstreamProbeCount,
        Double downstreamWorstDelayPs,
        String downstreamWorstPathId,
        String worstPathKind,
        String worstPathId,
        String capStatus,
        String capReason,
        String capObject,
        int capValue,
        int capLimit,
        String exceptionClass,
        String exceptionMessage,
        Map<String, Object> probeCoverageSummary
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
            reliefPathCount = Math.max(0, reliefPathCount);
            burdenProbeCount = Math.max(0, burdenProbeCount);
            resolvedBurdenProbeCount = Math.max(0, resolvedBurdenProbeCount);
            unresolvedBurdenProbeCount = Math.max(0, unresolvedBurdenProbeCount);
            downstreamProbeCount = Math.max(0, downstreamProbeCount);
            resolvedDownstreamProbeCount = Math.max(0, resolvedDownstreamProbeCount);
            unresolvedDownstreamProbeCount = Math.max(0, unresolvedDownstreamProbeCount);
            downstreamWorstPathId = downstreamWorstPathId == null ? "" : downstreamWorstPathId;
            worstPathKind = worstPathKind == null ? "" : worstPathKind;
            worstPathId = worstPathId == null ? "" : worstPathId;
            capStatus = capStatus == null ? "" : capStatus;
            capReason = capReason == null ? "" : capReason;
            capObject = capObject == null ? "" : capObject;
            capValue = Math.max(0, capValue);
            capLimit = Math.max(0, capLimit);
            exceptionClass = exceptionClass == null ? "" : exceptionClass;
            exceptionMessage = exceptionMessage == null ? "" : exceptionMessage;
            probeCoverageSummary = probeCoverageSummary == null
                ? SandboxProbeCoverageSummary.empty().toMap()
                : Map.copyOf(probeCoverageSummary);
        }

        public static TimingSnapshot failure(String exceptionClass, String exceptionMessage) {
            return new TimingSnapshot(
                null,
                null,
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
                0,
                0,
                0,
                0,
                0,
                0,
                0,
                null,
                "",
                "",
                "",
                "",
                "",
                "",
                0,
                0,
                exceptionClass,
                exceptionMessage,
                SandboxProbeCoverageSummary.empty().toMap()
            );
        }

        public static TimingSnapshot unavailable(String status, String reason) {
            return unavailable(status, reason, List.of(), 0, 0, 0, false);
        }

        public static TimingSnapshot unavailable(
            String status,
            String reason,
            Map<String, Object> probeCoverageSummary
        ) {
            return unavailable(status, reason, List.of(), 0, 0, 0, false, probeCoverageSummary);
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
            return unavailable(
                status,
                reason,
                selectedPathIndices,
                resolvedSegmentCount,
                unresolvedSegmentCount,
                editedSegmentCount,
                selectedPathTouchedEdit,
                SandboxProbeCoverageSummary.empty().toMap()
            );
        }

        public static TimingSnapshot unavailable(
            String status,
            String reason,
            List<Integer> selectedPathIndices,
            int resolvedSegmentCount,
            int unresolvedSegmentCount,
            int editedSegmentCount,
            boolean selectedPathTouchedEdit,
            Map<String, Object> probeCoverageSummary
        ) {
            return new TimingSnapshot(
                null,
                null,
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
                selectedPathIndices == null ? 0 : selectedPathIndices.size(),
                0,
                0,
                0,
                0,
                0,
                0,
                null,
                "",
                "",
                "",
                "",
                "",
                "",
                0,
                0,
                "",
                reason,
                probeCoverageSummary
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
                null,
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
                selectedPathIndices == null ? 0 : selectedPathIndices.size(),
                0,
                0,
                0,
                0,
                0,
                0,
                null,
                "",
                "",
                "",
                status,
                reason,
                capObject,
                capValue,
                capLimit,
                "",
                reason,
                SandboxProbeCoverageSummary.empty().toMap()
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

    private record BurdenProbeSelection(
        List<BurdenProbe> probes,
        int discoveredProbeCount,
        int cappedProbeCount
    ) {
        private BurdenProbeSelection {
            probes = probes == null ? List.of() : List.copyOf(probes);
            discoveredProbeCount = Math.max(0, discoveredProbeCount);
            cappedProbeCount = Math.max(0, cappedProbeCount);
        }
    }

    private record BurdenProbe(String netName, String sourcePinName, String sinkPinName) {
        private BurdenProbe {
            netName = netName == null ? "" : netName;
            sourcePinName = sourcePinName == null ? "" : sourcePinName;
            sinkPinName = sinkPinName == null ? "" : sinkPinName;
        }

        private String id() {
            return netName + "|" + sourcePinName + "->" + sinkPinName;
        }
    }

    private record DownstreamProbeSelection(
        List<FullPathProbe> probes,
        Set<Net> timingNets,
        int discoveredProbeCount,
        int cappedProbeCount
    ) {
        private DownstreamProbeSelection {
            probes = probes == null ? List.of() : List.copyOf(probes);
            timingNets = timingNets == null ? Set.of() : Set.copyOf(timingNets);
            discoveredProbeCount = Math.max(0, discoveredProbeCount);
            cappedProbeCount = Math.max(0, cappedProbeCount);
        }
    }

    private record FullPathProbe(
        String sourceNetName,
        String sourcePinName,
        String seedPinName,
        String endpointPinName,
        List<String> pinNames
    ) {
        private FullPathProbe {
            sourceNetName = sourceNetName == null ? "" : sourceNetName;
            sourcePinName = sourcePinName == null ? "" : sourcePinName;
            seedPinName = seedPinName == null ? "" : seedPinName;
            endpointPinName = endpointPinName == null ? "" : endpointPinName;
            pinNames = pinNames == null ? List.of() : List.copyOf(pinNames);
        }

        private String id() {
            return sourceNetName
                + "|"
                + sourcePinName
                + "->"
                + endpointPinName
                + "|seed="
                + seedPinName;
        }
    }

    private record DownstreamCone(
        String sourceNetName,
        String sourcePinName,
        List<FullPathProbe> probes,
        Set<Net> timingNets
    ) {
        private DownstreamCone {
            sourceNetName = sourceNetName == null ? "" : sourceNetName;
            sourcePinName = sourcePinName == null ? "" : sourcePinName;
            probes = probes == null ? List.of() : List.copyOf(probes);
            timingNets = timingNets == null ? Set.of() : Set.copyOf(timingNets);
        }

        private static DownstreamCone empty() {
            return new DownstreamCone("", "", List.of(), Set.of());
        }
    }

    private record ConeCell(String cellName, int depth, List<String> pathPins) {
        private ConeCell {
            cellName = cellName == null ? "" : cellName;
            depth = Math.max(0, depth);
            pathPins = pathPins == null ? List.of() : List.copyOf(pathPins);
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
            addAll(pinNames, intent.burdenProbeSinkPinNames());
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
