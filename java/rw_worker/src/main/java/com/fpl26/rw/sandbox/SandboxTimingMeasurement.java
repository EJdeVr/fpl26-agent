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
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

public final class SandboxTimingMeasurement {
    public static final String TIMING_MODE = "bounded_affected_path_full_probe_worst_rw_delay";

    private static final int MAX_SELECTED_SEGMENTS = SandboxAffectedPathResolver.DEFAULT_PROBE_BUDGET * 16;
    private static final int MAX_TIMING_NETS = 512;
    private static final int MAX_TIMING_TOTAL_PIPS = 64_000;
    private static final int MAX_SINGLE_NET_FANOUT = 2_048;
    private static final int MAX_SINGLE_NET_PIPS = 12_000;
    private static final int MAX_TIMING_GRAPH_UNRESOLVED_SAMPLES = 32;

    private SandboxTimingMeasurement() {
    }

    /*
     * The sandbox is an optional chooser, not signoff. It receives:
     *   - Vivado critical path skeletons collected once by the Python/Vivado layer.
     *   - Generic edit anchors from SandboxEditPlan lowering.
     *   - A RapidWright Design copy after optional sandbox edit and route repair.
     *
     * It deliberately does not ask RapidWright for the max path in the whole
     * design, and it does not score raw source-to-sink branch delays. Tactic
     * owned affected-branch seeds and repair-scope audit seeds become timing
     * evidence only when the bounded resolver maps them onto full setup-style
     * critical path skeletons. The sandbox score is the slowest resolved full
     * path probe. No-op is candidate zero with the same shared semantic seeds;
     * per-candidate repair-audit seeds are local evidence for that edit.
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
            ProbeSelection selection = selectResolvedProbes(
                safeIntent,
                pathResolution.probes()
            );
            if (!selection.usable()) {
                return TimingSnapshot.unavailable(
                    selection.status(),
                    selection.reason(),
                    coverageSummaryWithTiming(
                        pathResolution.coverageSummary(),
                        probeBudget,
                        selection.probeCount(),
                        0,
                        0,
                        "",
                        "",
                        null,
                        List.of(),
                        selection.skippedProbeSamples(),
                        selection.skippedProbeCount()
                    )
                );
            }

            NetSelection nets = resolveTimingNetsForResolvedProbes(
                design,
                plan,
                selection.probes()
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
                    coverageSummaryWithTiming(
                        pathResolution.coverageSummary(),
                        probeBudget,
                        selection.probeCount(),
                        0,
                        0,
                        "",
                        "",
                        null,
                        List.of(),
                        selection.skippedProbeSamples(),
                        selection.skippedProbeCount()
                    )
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
            String worstPathKind = "";
            String worstPathId = "";
            int resolvedPathCount = 0;
            int unresolvedPathCount = 0;
            int resolvedSegmentCount = 0;
            int unresolvedSegmentCount = 0;
            int resolvedBurdenProbeCount = 0;
            int unresolvedBurdenProbeCount = 0;
            List<Map<String, Object>> timingGraphUnresolvedSamples = new ArrayList<>();
            for (SandboxResolvedPathProbe probe : selection.probes()) {
                WorkerCriticalPath path = probe.path();
                List<String> resolvedPins = resolvedPinNames(design, plan, path);
                List<TimingEdge> edges = timingEdgesOfPath(
                    graph,
                    resolvedPins,
                    1
                );
                if (edges.isEmpty()) {
                    unresolvedPathCount++;
                    unresolvedSegmentCount += path.segments().size();
                    addTimingGraphProbeSample(
                        timingGraphUnresolvedSamples,
                        probe,
                        resolvedPins,
                        "timing_graph_getTimingEdgeOfPath_empty"
                    );
                    if (probe.kind() != SandboxAffectedBranchKind.VIVADO_CRITICAL_PATH) {
                        unresolvedBurdenProbeCount++;
                    }
                    continue;
                }
                double delayPs = delayPs(edges);
                if (!Double.isFinite(delayPs)) {
                    unresolvedPathCount++;
                    unresolvedSegmentCount += path.segments().size();
                    addTimingGraphProbeSample(
                        timingGraphUnresolvedSamples,
                        probe,
                        resolvedPins,
                        "timing_graph_delay_not_finite"
                    );
                    if (probe.kind() != SandboxAffectedBranchKind.VIVADO_CRITICAL_PATH) {
                        unresolvedBurdenProbeCount++;
                    }
                    continue;
                }
                resolvedPathCount++;
                resolvedSegmentCount += path.segments().size();
                if (probe.kind() == SandboxAffectedBranchKind.VIVADO_CRITICAL_PATH) {
                    reliefWorstDelayPs = Math.max(reliefWorstDelayPs, delayPs);
                } else {
                    resolvedBurdenProbeCount++;
                    burdenWorstDelayPs = Math.max(burdenWorstDelayPs, delayPs);
                }
                if (delayPs > worstDelayPs) {
                    worstDelayPs = delayPs;
                    worstPathKind = probe.kind().jsonValue();
                    worstPathId = probe.stableKey();
                }
            }
            if (resolvedPathCount == 0 || !Double.isFinite(worstDelayPs)) {
                return TimingSnapshot.unavailable(
                    "affected_path_timing_unavailable",
                    "no selected full affected-path probe resolved in RapidWright TimingGraph",
                    selection.indices(),
                    0,
                    selection.totalSegmentCount(),
                    coverageSummaryWithTiming(
                        pathResolution.coverageSummary(),
                        probeBudget,
                        selection.probeCount(),
                        resolvedPathCount,
                        unresolvedPathCount,
                        worstPathKind,
                        worstPathId,
                        null,
                        timingGraphUnresolvedSamples,
                        selection.skippedProbeSamples(),
                        selection.skippedProbeCount()
                    )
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
                selection.reliefProbeCount(),
                selection.burdenProbeCount(),
                resolvedBurdenProbeCount,
                unresolvedBurdenProbeCount,
                0,
                0,
                0,
                null,
                "",
                worstPathKind,
                worstPathId,
                "ok",
                "",
                "",
                0,
                0,
                "",
                "",
                coverageSummaryWithTiming(
                    pathResolution.coverageSummary(),
                    probeBudget,
                    selection.probeCount(),
                    resolvedPathCount,
                    unresolvedPathCount,
                    worstPathKind,
                    worstPathId,
                    worstDelayPs,
                    timingGraphUnresolvedSamples,
                    selection.skippedProbeSamples(),
                    selection.skippedProbeCount()
                )
            );
        } catch (RuntimeException exc) {
            return TimingSnapshot.failure(
                exc.getClass().getName(),
                exceptionSummary(exc)
            );
        }
    }

    private static String exceptionSummary(RuntimeException exc) {
        if (exc == null) {
            return "";
        }
        StringBuilder builder = new StringBuilder();
        if (exc.getMessage() != null && !exc.getMessage().isEmpty()) {
            builder.append(exc.getMessage());
        }
        StackTraceElement[] stack = exc.getStackTrace();
        int count = 0;
        if (stack != null) {
            for (StackTraceElement element : stack) {
                if (element == null) {
                    continue;
                }
                if (builder.length() > 0) {
                    builder.append(" | ");
                }
                builder.append(element);
                count++;
                if (count >= 4) {
                    break;
                }
            }
        }
        return builder.toString();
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

    private static Map<String, Object> coverageSummaryWithTiming(
        SandboxProbeCoverageSummary coverage,
        int probeBudget,
        int selectedProbeCount,
        int timingGraphResolvedProbeCount,
        int timingGraphUnresolvedProbeCount,
        String worstPathKind,
        String worstPathId,
        Double worstPathDelayPs,
        List<Map<String, Object>> timingGraphUnresolvedSamples,
        List<Map<String, Object>> timingGraphSkippedSamples,
        int timingGraphSkippedProbeCount
    ) {
        Map<String, Object> values = new LinkedHashMap<>(
            coverage == null ? SandboxProbeCoverageSummary.empty().toMap() : coverage.toMap()
        );
        values.put("probe_budget", Math.max(1, probeBudget));
        values.put("selected_full_path_probe_count", Math.max(0, selectedProbeCount));
        values.put(
            "timing_graph_resolved_full_path_probe_count",
            Math.max(0, timingGraphResolvedProbeCount)
        );
        values.put(
            "timing_graph_unresolved_full_path_probe_count",
            Math.max(0, timingGraphUnresolvedProbeCount)
        );
        values.put("worst_resolved_full_path_kind", worstPathKind == null ? "" : worstPathKind);
        values.put("worst_resolved_full_path_key", worstPathId == null ? "" : worstPathId);
        values.put("worst_resolved_full_path_delay_ps", worstPathDelayPs);
        values.put(
            "timing_graph_unresolved_probe_samples",
            timingGraphUnresolvedSamples == null ? List.of() : timingGraphUnresolvedSamples
        );
        values.put(
            "timing_graph_skipped_probe_count",
            Math.max(0, timingGraphSkippedProbeCount)
        );
        values.put(
            "timing_graph_skipped_probe_samples",
            timingGraphSkippedSamples == null ? List.of() : timingGraphSkippedSamples
        );
        return values;
    }

    private static void addTimingGraphProbeSample(
        List<Map<String, Object>> samples,
        SandboxResolvedPathProbe probe,
        List<String> resolvedPins,
        String reason
    ) {
        if (samples == null || samples.size() >= MAX_TIMING_GRAPH_UNRESOLVED_SAMPLES) {
            return;
        }
        Map<String, Object> sample = new LinkedHashMap<>();
        sample.put("kind", probe == null ? "" : probe.kind().jsonValue());
        sample.put("stable_key", probe == null ? "" : probe.stableKey());
        sample.put("seed_key", probe == null ? "" : probe.seedKey());
        sample.put("seed_stable_digest", probe == null ? "" : probe.seedStableDigest());
        sample.put("resolution_kind", probe == null ? "" : probe.resolutionKind());
        sample.put("reason", reason == null ? "" : reason);
        sample.put("resolved_pin_count", resolvedPins == null ? 0 : resolvedPins.size());
        sample.put("resolved_pins", resolvedPins == null ? List.of() : resolvedPins);
        WorkerCriticalPathSegment crossing = probe == null
            ? new WorkerCriticalPathSegment("", "", "")
            : probe.crossingSegment();
        sample.put("crossing_net_name", crossing.netName());
        sample.put("crossing_source_pin_name", crossing.sourcePinName());
        sample.put("crossing_sink_pin_name", crossing.sinkPinName());
        samples.add(sample);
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
        if (!remapped.isEmpty()) {
            return remapped;
        }
        if (logicalPinExists(design, segment.sinkPinName())) {
            return segment.sinkPinName();
        }
        String logicalFromSitePin = logicalPinForSitePinIdentity(design, segment.sinkPinName());
        return logicalFromSitePin.isEmpty() ? "" : logicalFromSitePin;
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

    private static ProbeSelection selectResolvedProbes(
        SandboxTimingIntent intent,
        Collection<SandboxResolvedPathProbe> resolvedProbes
    ) {
        if (resolvedProbes == null || resolvedProbes.isEmpty()) {
            return ProbeSelection.unavailable(
                "affected_path_no_resolved_probes",
                "sandbox timing requires at least one resolved full-path probe"
            );
        }
        Map<String, SandboxResolvedPathProbe> unique = new LinkedHashMap<>();
        for (SandboxResolvedPathProbe probe : resolvedProbes) {
            if (
                probe == null
                    || probe.path() == null
                    || probe.path().segments().isEmpty()
                    || probe.stableKey().isEmpty()
            ) {
                continue;
            }
            unique.putIfAbsent(probe.stableKey(), probe);
        }
        if (unique.isEmpty()) {
            return ProbeSelection.unavailable(
                "affected_path_no_usable_probes",
                "resolved probe set contained no usable full-path probes"
            );
        }
        List<SandboxResolvedPathProbe> selected = new ArrayList<>();
        List<Map<String, Object>> skippedSamples = new ArrayList<>();
        int totalSegments = 0;
        int reliefProbeCount = 0;
        int burdenProbeCount = 0;
        int skippedProbeCount = 0;
        for (SandboxResolvedPathProbe probe : unique.values()) {
            WorkerCriticalPath path = probe.path();
            int segmentCount = path.segments().size();
            if (
                !selected.isEmpty()
                    && totalSegments + segmentCount > MAX_SELECTED_SEGMENTS
            ) {
                skippedProbeCount++;
                addProbeSelectionSkipSample(
                    skippedSamples,
                    probe,
                    segmentCount,
                    "selected_full_path_segment_budget_exceeded"
                );
                continue;
            }
            selected.add(probe);
            totalSegments += segmentCount;
            if (probe.kind() == SandboxAffectedBranchKind.VIVADO_CRITICAL_PATH) {
                reliefProbeCount++;
            } else {
                burdenProbeCount++;
            }
        }
        if (selected.isEmpty()) {
            return ProbeSelection.unavailable(
                "affected_path_no_segment_budget_for_probe",
                "selected full-path probe segment budget could not include a usable probe"
            );
        }
        return new ProbeSelection(
            List.copyOf(selected),
            "ok",
            skippedProbeCount > 0
                ? "selected full-path probe segment budget skipped lower-priority probes"
                : "",
            totalSegments,
            reliefProbeCount,
            burdenProbeCount,
            skippedProbeCount,
            skippedSamples
        );
    }

    private static void addProbeSelectionSkipSample(
        List<Map<String, Object>> samples,
        SandboxResolvedPathProbe probe,
        int segmentCount,
        String reason
    ) {
        if (samples == null || samples.size() >= MAX_TIMING_GRAPH_UNRESOLVED_SAMPLES) {
            return;
        }
        Map<String, Object> sample = new LinkedHashMap<>();
        sample.put("kind", probe == null ? "" : probe.kind().jsonValue());
        sample.put("stable_key", probe == null ? "" : probe.stableKey());
        sample.put("seed_key", probe == null ? "" : probe.seedKey());
        sample.put("reason", reason == null ? "" : reason);
        sample.put(
            "path_index",
            probe == null || probe.path() == null ? 0 : probe.path().pathIndex()
        );
        sample.put("segment_count", Math.max(0, segmentCount));
        sample.put("selected_segment_budget", MAX_SELECTED_SEGMENTS);
        samples.add(sample);
    }

    private static NetSelection resolveTimingNetsForResolvedProbes(
        Design design,
        SandboxEditPlan plan,
        List<SandboxResolvedPathProbe> probes
    ) {
        LinkedHashSet<Net> nets = new LinkedHashSet<>();
        if (probes != null) {
            for (SandboxResolvedPathProbe probe : probes) {
                WorkerCriticalPath path = probe == null ? null : probe.path();
                if (path == null) {
                    continue;
                }
                for (WorkerCriticalPathSegment segment : path.segments()) {
                    addNet(nets, currentSegmentNet(design, segment));
                }
                for (String pinName : resolvedPinNames(design, plan, path)) {
                    addNet(nets, connectedNet(design, pinName));
                }
            }
        }
        if (nets.isEmpty()) {
            return NetSelection.failure(
                "affected_path_no_resolved_timing_nets",
                "no selected affected-path probe nets resolved in the sandbox design",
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
                    "affected_path_single_net_fanout_cap_exceeded",
                    "single affected-path timing net fanout exceeded cap",
                    net.getName(),
                    fanout,
                    MAX_SINGLE_NET_FANOUT
                );
            }
            if (pips > MAX_SINGLE_NET_PIPS) {
                return NetSelection.failure(
                    "affected_path_single_net_pip_cap_exceeded",
                    "single affected-path timing net PIP count exceeded cap",
                    net.getName(),
                    pips,
                    MAX_SINGLE_NET_PIPS
                );
            }
            totalPips += pips;
            if (totalPips > MAX_TIMING_TOTAL_PIPS) {
                return NetSelection.failure(
                    "affected_path_total_pip_cap_exceeded",
                    "selected affected-path timing nets exceeded total PIP cap",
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
                "affected_path_net_count_cap_exceeded",
                "selected affected-path timing net count exceeded cap",
                "",
                timingNets.size(),
                MAX_TIMING_NETS
            );
        }
        if (timingNets.isEmpty()) {
            return NetSelection.failure(
                "affected_path_no_non_clock_timing_nets",
                "selected affected-path probes only resolved clock/static nets",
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
        SitePinInst sitePin = sitePinFromIdentity(design, logicalPin);
        if (sitePin != null && sitePin.getNet() != null) {
            return sitePin.getNet();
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

    private static void addNet(Set<Net> nets, Net net) {
        if (nets != null && net != null) {
            nets.add(net);
        }
    }

    private static String logicalPinForSitePinIdentity(Design design, String sitePinIdentity) {
        SitePinInst sitePin = sitePinFromIdentity(design, sitePinIdentity);
        return sitePin == null ? "" : logicalPinForSitePin(design, sitePin);
    }

    private static SitePinInst sitePinFromIdentity(Design design, String sitePinIdentity) {
        if (design == null || sitePinIdentity == null || sitePinIdentity.isEmpty()) {
            return null;
        }
        int slash = sitePinIdentity.indexOf('/');
        if (slash <= 0 || slash >= sitePinIdentity.length() - 1) {
            return null;
        }
        String siteName = sitePinIdentity.substring(0, slash);
        String pinName = normalizeSitePinName(sitePinIdentity.substring(slash + 1));
        if (siteName.isEmpty() || pinName.isEmpty()) {
            return null;
        }
        SiteInst siteInst;
        try {
            siteInst = design.getSiteInst(siteName);
        } catch (RuntimeException exc) {
            siteInst = null;
        }
        if (siteInst == null) {
            return null;
        }
        try {
            SitePinInst pin = siteInst.getSitePinInst(pinName);
            if (pin != null) {
                return pin;
            }
        } catch (RuntimeException ignored) {
            // Fall through to a stable scan of site pins.
        }
        for (SitePinInst candidate : siteInst.getSitePinInsts()) {
            if (candidate != null && sameNonEmpty(pinName, safeSitePinName(candidate))) {
                return candidate;
            }
        }
        return null;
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
        Double scorePs,
        Double reliefWorstDelayPs,
        Double burdenWorstDelayPs,
        String timingMode,
        String timingStatus,
        List<Integer> selectedPathIndices,
        int resolvedPathCount,
        int unresolvedPathCount,
        int resolvedSegmentCount,
        int unresolvedSegmentCount,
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
                : new LinkedHashMap<>(probeCoverageSummary);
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
            return unavailable(status, reason, List.of(), 0, 0);
        }

        public static TimingSnapshot unavailable(
            String status,
            String reason,
            Map<String, Object> probeCoverageSummary
        ) {
            return unavailable(status, reason, List.of(), 0, 0, probeCoverageSummary);
        }

        public static TimingSnapshot unavailable(
            String status,
            String reason,
            List<Integer> selectedPathIndices,
            int resolvedSegmentCount,
            int unresolvedSegmentCount
        ) {
            return unavailable(
                status,
                reason,
                selectedPathIndices,
                resolvedSegmentCount,
                unresolvedSegmentCount,
                SandboxProbeCoverageSummary.empty().toMap()
            );
        }

        public static TimingSnapshot unavailable(
            String status,
            String reason,
            List<Integer> selectedPathIndices,
            int resolvedSegmentCount,
            int unresolvedSegmentCount,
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
            int selectedSegmentCount
        ) {
            return capUnavailable(
                status,
                reason,
                capObject,
                capValue,
                capLimit,
                selectedPathIndices,
                selectedSegmentCount,
                SandboxProbeCoverageSummary.empty().toMap()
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
                0,
                selectedSegmentCount,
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
                probeCoverageSummary
            );
        }
    }

    private record ProbeSelection(
        List<SandboxResolvedPathProbe> probes,
        String status,
        String reason,
        int totalSegmentCount,
        int reliefProbeCount,
        int burdenProbeCount,
        int skippedProbeCount,
        List<Map<String, Object>> skippedProbeSamples
    ) {
        private ProbeSelection {
            probes = probes == null ? List.of() : List.copyOf(probes);
            status = status == null ? "" : status;
            reason = reason == null ? "" : reason;
            totalSegmentCount = Math.max(0, totalSegmentCount);
            reliefProbeCount = Math.max(0, reliefProbeCount);
            burdenProbeCount = Math.max(0, burdenProbeCount);
            skippedProbeCount = Math.max(0, skippedProbeCount);
            skippedProbeSamples = skippedProbeSamples == null
                ? List.of()
                : List.copyOf(skippedProbeSamples);
        }

        private boolean usable() {
            return "ok".equals(status) && probes != null && !probes.isEmpty();
        }

        private int probeCount() {
            return probes == null ? 0 : probes.size();
        }

        private List<Integer> indices() {
            LinkedHashSet<Integer> unique = new LinkedHashSet<>();
            if (probes != null) {
                for (SandboxResolvedPathProbe probe : probes) {
                    if (probe != null && probe.path() != null) {
                        unique.add(probe.path().pathIndex());
                    }
                }
            }
            return List.copyOf(unique);
        }

        private int resolvedSegmentCount() {
            return totalSegmentCount;
        }

        private static ProbeSelection unavailable(String status, String reason) {
            return new ProbeSelection(
                List.of(),
                status,
                reason,
                0,
                0,
                0,
                0,
                List.of()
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

}
