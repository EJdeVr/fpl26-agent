package com.fpl26.rw.sandbox;

import com.fpl26.rw.sandbox.SandboxPhysicalSnapshot.NetFingerprint;
import com.fpl26.rw.sandbox.SandboxProbeResolver.Resolution;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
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
    public static final String TIMING_MODE = "physical_diff_probe_union_worst_rw_delay";

    private static final int MAX_TIMING_NETS = 512;
    private static final int MAX_TIMING_TOTAL_PIPS = 64_000;
    private static final int MAX_SINGLE_NET_FANOUT = 2_048;
    private static final int MAX_SINGLE_NET_PIPS = 12_000;
    private static final int MAX_PROBE_PATHS = 8_192;
    private static final int MAX_PROBE_SAMPLE = 32;

    private SandboxTimingMeasurement() {
    }

    /*
     * The sandbox score is intentionally one thing:
     *
     *   score_ps = max RapidWright delay over the shared physical-diff probe union.
     *
     * The probe union is built by SandboxRunner from the original Vivado
     * critical paths and every successfully prepared candidate's physical diff.
     * This class does not select candidate-specific timing corridors, does not
     * discover tactic-specific burden/downstream probes, does not ask
     * RapidWright for the full-design max path, and does not add Vivado delays
     * to RapidWright delays.
     */
    public static TimingSnapshot measure(
        Design design,
        List<SandboxProbeSpec> probeUnion,
        SandboxEditIdentityMap identityMap,
        boolean originalNoop,
        String probeUnionDigest
    ) {
        if (design == null) {
            return TimingSnapshot.failure(
                "java.lang.IllegalArgumentException",
                "sandbox timing measurement requires a design"
            );
        }
        try {
            List<SandboxProbeSpec> probes = probeUnion == null ? List.of() : List.copyOf(probeUnion);
            if (probes.isEmpty()) {
                return TimingSnapshot.unavailable(
                    "probe_union_empty",
                    "sandbox timing requires at least one canonical probe",
                    probeUnionDigest,
                    0
                );
            }
            SandboxPhysicalSnapshot snapshot = SandboxPhysicalSnapshot.fromDesign(design);
            ProbeResolutionSet resolutionSet = resolveProbes(
                design,
                snapshot,
                probes,
                identityMap,
                originalNoop
            );
            NetSelection nets = selectTimingNets(resolutionSet.timingNets());
            if (!nets.usable()) {
                return TimingSnapshot.capUnavailable(
                    nets.status(),
                    nets.reason(),
                    nets.capObject(),
                    nets.capValue(),
                    nets.capLimit(),
                    probeUnionDigest,
                    probes.size(),
                    resolutionSet.resolvedProbeCount(),
                    resolutionSet.unresolvedProbeCount(),
                    resolutionSet.absentProbeCount(),
                    resolutionSet.resolvedSegmentCount(),
                    resolutionSet.unresolvedSegmentCount(),
                    resolutionSet.resolutionSample()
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
            String worstProbeKind = "";
            String worstProbeKey = "";
            int resolvedProbeCount = 0;
            int unresolvedProbeCount = resolutionSet.unresolvedProbeCount();
            int resolvedSegmentCount = 0;
            int unresolvedSegmentCount = resolutionSet.unresolvedSegmentCount();
            List<Map<String, Object>> sample = new ArrayList<>(resolutionSet.resolutionSample());
            for (ResolvedProbePath path : resolutionSet.paths()) {
                List<String> pins = dedupeConsecutivePins(path.pinNames());
                if (pins.size() < 2) {
                    unresolvedProbeCount++;
                    unresolvedSegmentCount += path.segmentCount();
                    continue;
                }
                List<TimingEdge> edges = timingEdgesOfPath(graph, pins);
                if (edges.isEmpty()) {
                    unresolvedProbeCount++;
                    unresolvedSegmentCount += path.segmentCount();
                    addProbeSample(sample, path.toMap("timing_edge_unresolved", null));
                    continue;
                }
                double delayPs = delayPs(edges);
                if (!Double.isFinite(delayPs)) {
                    unresolvedProbeCount++;
                    unresolvedSegmentCount += path.segmentCount();
                    addProbeSample(sample, path.toMap("timing_delay_unavailable", null));
                    continue;
                }
                resolvedProbeCount++;
                resolvedSegmentCount += Math.max(1, edges.size());
                addProbeSample(sample, path.toMap("resolved", delayPs));
                if (delayPs > worstDelayPs) {
                    worstDelayPs = delayPs;
                    worstProbeKind = path.probeKind();
                    worstProbeKey = path.probeKey();
                }
            }
            if (resolvedProbeCount == 0 || !Double.isFinite(worstDelayPs)) {
                return TimingSnapshot.unavailable(
                    "probe_timing_unavailable",
                    "no canonical sandbox probe resolved in RapidWright TimingGraph",
                    probeUnionDigest,
                    probes.size(),
                    resolvedProbeCount,
                    unresolvedProbeCount,
                    resolutionSet.absentProbeCount(),
                    resolvedSegmentCount,
                    unresolvedSegmentCount,
                    sample
                );
            }
            return new TimingSnapshot(
                worstDelayPs,
                TIMING_MODE,
                "ok",
                safeString(probeUnionDigest),
                probes.size(),
                resolvedProbeCount,
                unresolvedProbeCount,
                resolutionSet.absentProbeCount(),
                resolvedSegmentCount,
                unresolvedSegmentCount,
                worstProbeKind,
                worstProbeKey,
                worstDelayPs,
                "ok",
                "",
                "",
                0,
                0,
                "",
                "",
                sample
            );
        } catch (RuntimeException exc) {
            return TimingSnapshot.failure(
                exc.getClass().getName(),
                exc.getMessage() == null ? "" : exc.getMessage()
            );
        }
    }

    private static ProbeResolutionSet resolveProbes(
        Design design,
        SandboxPhysicalSnapshot snapshot,
        List<SandboxProbeSpec> probes,
        SandboxEditIdentityMap identityMap,
        boolean originalNoop
    ) {
        List<ResolvedProbePath> paths = new ArrayList<>();
        Set<Net> timingNets = new LinkedHashSet<>();
        List<Map<String, Object>> sample = new ArrayList<>();
        int resolvedProbeCount = 0;
        int unresolvedProbeCount = 0;
        int absentProbeCount = 0;
        int resolvedSegmentCount = 0;
        int unresolvedSegmentCount = 0;

        for (SandboxProbeSpec probe : probes) {
            Resolution resolution = SandboxProbeResolver.resolve(
                snapshot,
                probe,
                identityMap,
                originalNoop
            );
            if (!resolution.resolved()) {
                if (isAbsentStatus(resolution.status())) {
                    absentProbeCount++;
                } else {
                    unresolvedProbeCount++;
                }
                addProbeSample(sample, resolution.toMap());
                continue;
            }
            List<List<String>> probePaths = probePathPins(snapshot, resolution);
            addTimingNet(design, timingNets, resolution.resolvedNetName());
            addTimingNetsForPins(design, snapshot, timingNets, resolution.resolvedPathPins());
            addTimingNetForPin(design, snapshot, timingNets, resolution.resolvedSourcePin());
            addTimingNetForPin(design, snapshot, timingNets, resolution.resolvedSinkPin());
            addTimingNetForPin(design, snapshot, timingNets, resolution.resolvedSeedPin());
            addTimingNetForPin(design, snapshot, timingNets, resolution.resolvedEndpointPin());
            if (probePaths.isEmpty()) {
                unresolvedProbeCount++;
                addProbeSample(sample, resolution.toMap());
                continue;
            }
            for (List<String> pathPins : probePaths) {
                if (paths.size() >= MAX_PROBE_PATHS) {
                    unresolvedProbeCount++;
                    continue;
                }
                resolvedProbeCount++;
                int segmentCount = Math.max(1, pathPins.size() - 1);
                resolvedSegmentCount += segmentCount;
                paths.add(
                    new ResolvedProbePath(
                        resolution.probeKind(),
                        resolution.probeStableKey(),
                        pathPins,
                        segmentCount
                    )
                );
            }
            addProbeSample(sample, probeResolutionMap(resolution, probePaths.size()));
        }
        return new ProbeResolutionSet(
            paths,
            timingNets,
            resolvedProbeCount,
            unresolvedProbeCount,
            absentProbeCount,
            resolvedSegmentCount,
            unresolvedSegmentCount,
            sample
        );
    }

    private static List<List<String>> probePathPins(
        SandboxPhysicalSnapshot snapshot,
        Resolution resolution
    ) {
        if (resolution.resolvedPathPins().size() >= 2) {
            return List.of(resolution.resolvedPathPins());
        }
        if (!resolution.resolvedSourcePin().isEmpty() && !resolution.resolvedSinkPin().isEmpty()) {
            return List.of(List.of(resolution.resolvedSourcePin(), resolution.resolvedSinkPin()));
        }
        if (!resolution.resolvedSourcePin().isEmpty() && !resolution.resolvedEndpointPin().isEmpty()) {
            return List.of(List.of(resolution.resolvedSourcePin(), resolution.resolvedEndpointPin()));
        }
        if (!resolution.resolvedSeedPin().isEmpty() && !resolution.resolvedEndpointPin().isEmpty()) {
            return List.of(List.of(resolution.resolvedSeedPin(), resolution.resolvedEndpointPin()));
        }
        NetFingerprint net = snapshot.nets().get(resolution.resolvedNetName());
        if (net == null || net.sourcePin().isEmpty()) {
            return List.of();
        }
        if (!resolution.resolvedSinkPin().isEmpty()) {
            return List.of(List.of(net.sourcePin(), resolution.resolvedSinkPin()));
        }
        if (!resolution.resolvedSeedPin().isEmpty()) {
            return List.of(List.of(net.sourcePin(), resolution.resolvedSeedPin()));
        }
        List<List<String>> branches = new ArrayList<>();
        for (String sinkPin : net.sinkPins()) {
            if (!sinkPin.isEmpty() && !sinkPin.equals(net.sourcePin())) {
                branches.add(List.of(net.sourcePin(), sinkPin));
            }
        }
        return List.copyOf(branches);
    }

    private static NetSelection selectTimingNets(Set<Net> nets) {
        List<Net> selected = new ArrayList<>();
        int totalPips = 0;
        if (nets != null) {
            for (Net net : nets) {
                if (net == null) {
                    continue;
                }
                int fanout = net.getSinkPins() == null ? 0 : net.getSinkPins().size();
                int pips = net.getPIPs() == null ? 0 : net.getPIPs().size();
                if (fanout > MAX_SINGLE_NET_FANOUT) {
                    return NetSelection.failure(
                        "probe_timing_net_fanout_cap",
                        "probe union timing skipped high-fanout net",
                        net.getName(),
                        fanout,
                        MAX_SINGLE_NET_FANOUT
                    );
                }
                if (pips > MAX_SINGLE_NET_PIPS) {
                    return NetSelection.failure(
                        "probe_timing_net_pip_cap",
                        "probe union timing skipped oversized routed net",
                        net.getName(),
                        pips,
                        MAX_SINGLE_NET_PIPS
                    );
                }
                if (selected.size() >= MAX_TIMING_NETS) {
                    return NetSelection.failure(
                        "probe_timing_net_count_cap",
                        "probe union timing net count exceeded cap",
                        "timing_nets",
                        selected.size() + 1,
                        MAX_TIMING_NETS
                    );
                }
                if (totalPips + pips > MAX_TIMING_TOTAL_PIPS) {
                    return NetSelection.failure(
                        "probe_timing_total_pip_cap",
                        "probe union timing PIP count exceeded cap",
                        "timing_net_pips",
                        totalPips + pips,
                        MAX_TIMING_TOTAL_PIPS
                    );
                }
                selected.add(net);
                totalPips += pips;
            }
        }
        if (selected.isEmpty()) {
            return NetSelection.failure(
                "probe_timing_no_nets",
                "no timing nets resolved from canonical probe union",
                "timing_nets",
                0,
                1
            );
        }
        return new NetSelection(List.copyOf(selected), "ok", "", "", 0, 0);
    }

    private static List<TimingEdge> timingEdgesOfPath(TimingGraph graph, List<String> pinNames) {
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
                return edges == null || edges.isEmpty() ? List.of() : List.copyOf(edges);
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

    private static void addTimingNetsForPins(
        Design design,
        SandboxPhysicalSnapshot snapshot,
        Set<Net> nets,
        List<String> pinNames
    ) {
        if (pinNames == null) {
            return;
        }
        for (String pinName : pinNames) {
            addTimingNetForPin(design, snapshot, nets, pinName);
        }
    }

    private static void addTimingNetForPin(
        Design design,
        SandboxPhysicalSnapshot snapshot,
        Set<Net> nets,
        String pinName
    ) {
        if (snapshot == null || pinName == null || pinName.isEmpty()) {
            return;
        }
        addTimingNet(design, nets, snapshot.logicalPinToNet().getOrDefault(pinName, ""));
    }

    private static void addTimingNet(Design design, Set<Net> nets, String netName) {
        if (design == null || nets == null || netName == null || netName.isEmpty()) {
            return;
        }
        Net net = design.getNet(netName);
        if (net != null) {
            nets.add(net);
        }
    }

    private static boolean isAbsentStatus(String status) {
        return SandboxProbeResolver.STATUS_ABSENT_IN_NOOP_EDIT_ONLY.equals(status)
            || SandboxProbeResolver.STATUS_ABSENT_IN_EDIT_DELETED.equals(status);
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

    private static void addProbeSample(List<Map<String, Object>> sample, Map<String, Object> row) {
        if (sample != null && row != null && sample.size() < MAX_PROBE_SAMPLE) {
            sample.add(row);
        }
    }

    private static Map<String, Object> probeResolutionMap(
        Resolution resolution,
        int probePathCount
    ) {
        Map<String, Object> row = new LinkedHashMap<>(resolution.toMap());
        row.put("probe_path_count", Math.max(0, probePathCount));
        return row;
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }

    public record TimingSnapshot(
        Double scorePs,
        String timingMode,
        String timingStatus,
        String probeUnionDigest,
        int probeUnionSize,
        int resolvedProbeCount,
        int unresolvedProbeCount,
        int absentProbeCount,
        int resolvedSegmentCount,
        int unresolvedSegmentCount,
        String worstProbeKind,
        String worstProbeKey,
        Double worstProbeDelayPs,
        String capStatus,
        String capReason,
        String capObject,
        int capValue,
        int capLimit,
        String exceptionClass,
        String exceptionMessage,
        List<Map<String, Object>> probeResolutionSample
    ) {
        public TimingSnapshot {
            timingMode = safeString(timingMode);
            timingStatus = safeString(timingStatus);
            probeUnionDigest = safeString(probeUnionDigest);
            probeUnionSize = Math.max(0, probeUnionSize);
            resolvedProbeCount = Math.max(0, resolvedProbeCount);
            unresolvedProbeCount = Math.max(0, unresolvedProbeCount);
            absentProbeCount = Math.max(0, absentProbeCount);
            resolvedSegmentCount = Math.max(0, resolvedSegmentCount);
            unresolvedSegmentCount = Math.max(0, unresolvedSegmentCount);
            worstProbeKind = safeString(worstProbeKind);
            worstProbeKey = safeString(worstProbeKey);
            capStatus = safeString(capStatus);
            capReason = safeString(capReason);
            capObject = safeString(capObject);
            capValue = Math.max(0, capValue);
            capLimit = Math.max(0, capLimit);
            exceptionClass = safeString(exceptionClass);
            exceptionMessage = safeString(exceptionMessage);
            probeResolutionSample = immutableMapList(probeResolutionSample);
        }

        public static TimingSnapshot failure(String exceptionClass, String exceptionMessage) {
            return new TimingSnapshot(
                null,
                TIMING_MODE,
                "timing_exception",
                "",
                0,
                0,
                0,
                0,
                0,
                0,
                "",
                "",
                null,
                "",
                "",
                "",
                0,
                0,
                exceptionClass,
                exceptionMessage,
                List.of()
            );
        }

        public static TimingSnapshot unavailable(
            String status,
            String reason,
            String probeUnionDigest,
            int probeUnionSize
        ) {
            return unavailable(status, reason, probeUnionDigest, probeUnionSize, 0, 0, 0, 0, 0, List.of());
        }

        public static TimingSnapshot unavailable(
            String status,
            String reason,
            String probeUnionDigest,
            int probeUnionSize,
            int resolvedProbeCount,
            int unresolvedProbeCount,
            int absentProbeCount,
            int resolvedSegmentCount,
            int unresolvedSegmentCount,
            List<Map<String, Object>> probeResolutionSample
        ) {
            return new TimingSnapshot(
                null,
                TIMING_MODE,
                safeString(status),
                probeUnionDigest,
                probeUnionSize,
                resolvedProbeCount,
                unresolvedProbeCount,
                absentProbeCount,
                resolvedSegmentCount,
                unresolvedSegmentCount,
                "",
                "",
                null,
                "",
                "",
                "",
                0,
                0,
                "",
                reason,
                probeResolutionSample
            );
        }

        public static TimingSnapshot capUnavailable(
            String status,
            String reason,
            String capObject,
            int capValue,
            int capLimit,
            String probeUnionDigest,
            int probeUnionSize,
            int resolvedProbeCount,
            int unresolvedProbeCount,
            int absentProbeCount,
            int resolvedSegmentCount,
            int unresolvedSegmentCount,
            List<Map<String, Object>> probeResolutionSample
        ) {
            return new TimingSnapshot(
                null,
                TIMING_MODE,
                safeString(status),
                probeUnionDigest,
                probeUnionSize,
                resolvedProbeCount,
                unresolvedProbeCount,
                absentProbeCount,
                resolvedSegmentCount,
                unresolvedSegmentCount,
                "",
                "",
                null,
                status,
                reason,
                capObject,
                capValue,
                capLimit,
                "",
                reason,
                probeResolutionSample
            );
        }
    }

    private record ProbeResolutionSet(
        List<ResolvedProbePath> paths,
        Set<Net> timingNets,
        int resolvedProbeCount,
        int unresolvedProbeCount,
        int absentProbeCount,
        int resolvedSegmentCount,
        int unresolvedSegmentCount,
        List<Map<String, Object>> resolutionSample
    ) {
        private ProbeResolutionSet {
            paths = paths == null ? List.of() : List.copyOf(paths);
            timingNets = timingNets == null ? Set.of() : Set.copyOf(timingNets);
            resolvedProbeCount = Math.max(0, resolvedProbeCount);
            unresolvedProbeCount = Math.max(0, unresolvedProbeCount);
            absentProbeCount = Math.max(0, absentProbeCount);
            resolvedSegmentCount = Math.max(0, resolvedSegmentCount);
            unresolvedSegmentCount = Math.max(0, unresolvedSegmentCount);
            resolutionSample = immutableMapList(resolutionSample);
        }
    }

    private record ResolvedProbePath(
        String probeKind,
        String probeKey,
        List<String> pinNames,
        int segmentCount
    ) {
        private ResolvedProbePath {
            probeKind = safeString(probeKind);
            probeKey = safeString(probeKey);
            pinNames = pinNames == null ? List.of() : List.copyOf(pinNames);
            segmentCount = Math.max(1, segmentCount);
        }

        private Map<String, Object> toMap(String status, Double delayPs) {
            Map<String, Object> row = new LinkedHashMap<>();
            row.put("probe_kind", probeKind);
            row.put("probe_stable_key", probeKey);
            row.put("status", safeString(status));
            row.put("pin_names", pinNames);
            row.put("delay_ps", delayPs);
            return row;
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
        private NetSelection {
            nets = nets == null ? List.of() : List.copyOf(nets);
            status = safeString(status);
            reason = safeString(reason);
            capObject = safeString(capObject);
            capValue = Math.max(0, capValue);
            capLimit = Math.max(0, capLimit);
        }

        private boolean usable() {
            return "ok".equals(status) && !nets.isEmpty();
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
                status,
                reason,
                capObject,
                capValue,
                capLimit
            );
        }
    }

    private static List<Map<String, Object>> immutableMapList(List<Map<String, Object>> values) {
        if (values == null || values.isEmpty()) {
            return List.of();
        }
        List<Map<String, Object>> copy = new ArrayList<>();
        for (Map<String, Object> row : values) {
            copy.add(row == null ? Map.of() : Map.copyOf(row));
        }
        return List.copyOf(copy);
    }
}
