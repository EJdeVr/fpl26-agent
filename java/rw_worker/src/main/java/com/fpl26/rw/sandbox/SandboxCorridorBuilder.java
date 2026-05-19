package com.fpl26.rw.sandbox;

import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;

import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

final class SandboxCorridorBuilder {
    static final int MAX_CORRIDOR_NETS = 96;
    static final int MAX_CORRIDOR_TOTAL_PIPS = 12_000;
    static final int MAX_CORRIDOR_SINGLE_NET_FANOUT = 2_048;
    static final int MAX_CORRIDOR_SINGLE_NET_PIPS = 12_000;

    private SandboxCorridorBuilder() {
    }

    static Corridor build(Design design, SandboxTimingCorridor corridor) {
        if (design == null) {
            return Corridor.failure(
                "corridor_design_unavailable",
                "sandbox corridor requires a design",
                0,
                0,
                0,
                0,
                0,
                0
            );
        }
        SandboxTimingCorridor safeCorridor = corridor == null
            ? SandboxTimingCorridor.empty()
            : corridor;
        Set<String> requestedNames = new LinkedHashSet<>();
        addAll(requestedNames, safeCorridor.criticalPathNetNames());
        addAll(requestedNames, safeCorridor.sourceNetNames());
        addAll(requestedNames, safeCorridor.createdOrDestinationNetNames());
        addAll(requestedNames, safeCorridor.boundaryInputNetNames());
        addAll(requestedNames, safeCorridor.victimExistingNetNames());
        for (String movedSinkPin : safeCorridor.movedSinkPinNames()) {
            String netName = connectedNetName(design, movedSinkPin);
            if (!netName.isEmpty()) {
                requestedNames.add(netName);
            }
        }

        List<Net> nets = new ArrayList<>();
        int missingNetCount = 0;
        int skippedClockOrStaticCount = 0;
        int totalPips = 0;
        int maxFanout = 0;
        int maxPips = 0;
        for (String netName : requestedNames) {
            Net net = design.getNet(netName);
            if (net == null) {
                missingNetCount++;
                continue;
            }
            if (isClockOrStatic(net)) {
                skippedClockOrStaticCount++;
                continue;
            }
            int fanout = Math.max(0, net.getFanOut());
            int pips = net.getPIPs() == null ? 0 : net.getPIPs().size();
            if (fanout > MAX_CORRIDOR_SINGLE_NET_FANOUT) {
                return Corridor.failure(
                    "corridor_single_net_fanout_cap_exceeded",
                    net.getName(),
                    nets.size() + 1,
                    totalPips + pips,
                    Math.max(maxFanout, fanout),
                    Math.max(maxPips, pips),
                    missingNetCount,
                    skippedClockOrStaticCount
                );
            }
            if (pips > MAX_CORRIDOR_SINGLE_NET_PIPS) {
                return Corridor.failure(
                    "corridor_single_net_pip_cap_exceeded",
                    net.getName(),
                    nets.size() + 1,
                    totalPips + pips,
                    Math.max(maxFanout, fanout),
                    Math.max(maxPips, pips),
                    missingNetCount,
                    skippedClockOrStaticCount
                );
            }
            nets.add(net);
            totalPips += pips;
            maxFanout = Math.max(maxFanout, fanout);
            maxPips = Math.max(maxPips, pips);
            if (nets.size() > MAX_CORRIDOR_NETS) {
                return Corridor.failure(
                    "corridor_net_count_cap_exceeded",
                    "",
                    nets.size(),
                    totalPips,
                    maxFanout,
                    maxPips,
                    missingNetCount,
                    skippedClockOrStaticCount
                );
            }
            if (totalPips > MAX_CORRIDOR_TOTAL_PIPS) {
                return Corridor.failure(
                    "corridor_total_pip_cap_exceeded",
                    "",
                    nets.size(),
                    totalPips,
                    maxFanout,
                    maxPips,
                    missingNetCount,
                    skippedClockOrStaticCount
                );
            }
        }
        if (nets.isEmpty()) {
            return Corridor.failure(
                "corridor_no_resolved_timing_nets",
                "",
                0,
                0,
                0,
                0,
                missingNetCount,
                skippedClockOrStaticCount
            );
        }
        return new Corridor(
            List.copyOf(nets),
            "ok",
            "",
            nets.size(),
            totalPips,
            maxFanout,
            maxPips,
            missingNetCount,
            skippedClockOrStaticCount
        );
    }

    private static void addAll(Set<String> names, Collection<String> values) {
        if (names == null || values == null) {
            return;
        }
        for (String value : values) {
            if (value != null && !value.isEmpty()) {
                names.add(value);
            }
        }
    }

    private static String connectedNetName(Design design, String logicalPin) {
        if (design == null || logicalPin == null || logicalPin.isEmpty()) {
            return "";
        }
        int slash = logicalPin.lastIndexOf('/');
        if (slash <= 0 || slash >= logicalPin.length() - 1) {
            return "";
        }
        String cellName = logicalPin.substring(0, slash);
        String pinName = logicalPin.substring(slash + 1);
        Cell cell = design.getCell(cellName);
        if (cell == null || cell.getSiteInst() == null) {
            return "";
        }
        try {
            String siteWire = cell.getSiteWireNameFromLogicalPin(pinName);
            if (siteWire == null || siteWire.isEmpty()) {
                return "";
            }
            Net net = cell.getSiteInst().getNetFromSiteWire(siteWire);
            return net == null || net.getName() == null ? "" : net.getName();
        } catch (RuntimeException exc) {
            return "";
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

    record Corridor(
        List<Net> nets,
        String status,
        String reason,
        int netCount,
        int totalPipCount,
        int maxFanout,
        int maxPipCount,
        int missingNetCount,
        int skippedClockOrStaticNetCount
    ) {
        boolean usable() {
            return "ok".equals(status) && nets != null && !nets.isEmpty();
        }

        private static Corridor failure(
            String status,
            String reason,
            int netCount,
            int totalPipCount,
            int maxFanout,
            int maxPipCount,
            int missingNetCount,
            int skippedClockOrStaticNetCount
        ) {
            return new Corridor(
                List.of(),
                status == null ? "" : status,
                reason == null ? "" : reason,
                Math.max(0, netCount),
                Math.max(0, totalPipCount),
                Math.max(0, maxFanout),
                Math.max(0, maxPipCount),
                Math.max(0, missingNetCount),
                Math.max(0, skippedClockOrStaticNetCount)
            );
        }
    }
}
