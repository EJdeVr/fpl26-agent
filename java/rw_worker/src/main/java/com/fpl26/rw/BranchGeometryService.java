package com.fpl26.rw;

import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.DesignTools;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.device.Node;
import com.xilinx.rapidwright.device.PIP;
import com.xilinx.rapidwright.device.Tile;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

final class BranchGeometryService {
    BranchGeometry compute(
        Design design,
        DcpAnalysisCache cache,
        String netName,
        String sourcePinName,
        String sinkPinName,
        int maxNetPips,
        int maxBranchWalkPips
    ) {
        BranchGeometryKey key = new BranchGeometryKey(
            netName,
            sourcePinName,
            sinkPinName,
            maxNetPips,
            maxBranchWalkPips
        );
        return cache.cachedBranchGeometry(
            key,
            () -> computeUncached(design, cache, key)
        );
    }

    BranchGeometry computeResolvedPins(
        Design design,
        DcpAnalysisCache cache,
        String netName,
        String sourcePinName,
        String sinkPinName,
        SitePinInst sourceSitePin,
        SitePinInst sinkSitePin,
        String sourcePinMode,
        String sinkPinMode,
        int maxNetPips,
        int maxBranchWalkPips
    ) {
        BranchGeometryKey key = new BranchGeometryKey(
            netName,
            sourcePinName,
            sinkPinName,
            maxNetPips,
            maxBranchWalkPips
        );
        Net net = cache.netByName(design, key.netName);
        if (net == null) {
            return BranchGeometry.unresolved(key, "net_unresolved", -1);
        }
        int netPipCount = net.getPIPs() == null ? 0 : net.getPIPs().size();
        if (!isUsableNetPin(net, sourceSitePin, true)) {
            return BranchGeometry.unresolved(
                key,
                "source_pin_unresolved",
                netPipCount,
                null,
                sinkSitePin,
                null,
                null,
                sourcePinMode,
                sinkPinMode
            );
        }
        if (!isUsableNetPin(net, sinkSitePin, false)) {
            return BranchGeometry.unresolved(
                key,
                "sink_pin_unresolved",
                netPipCount,
                sourceSitePin,
                null,
                null,
                null,
                sourcePinMode,
                sinkPinMode
            );
        }
        return computeResolvedBranch(
            cache,
            key,
            net,
            netPipCount,
            sourceSitePin,
            sinkSitePin,
            sourcePinMode,
            sinkPinMode
        );
    }

    private BranchGeometry computeUncached(
        Design design,
        DcpAnalysisCache cache,
        BranchGeometryKey key
    ) {
        Net net = cache.netByName(design, key.netName);
        if (net == null) {
            return BranchGeometry.unresolved(key, "net_unresolved", -1);
        }
        int netPipCount = net.getPIPs() == null ? 0 : net.getPIPs().size();
        SitePinResolution sourcePin = resolveSitePinOnNet(
            design,
            cache,
            net,
            key.sourcePinName,
            true
        );
        if (sourcePin.sitePin == null) {
            return BranchGeometry.unresolved(
                key,
                "source_pin_unresolved",
                netPipCount,
                null,
                null,
                null,
                null,
                sourcePin.mode,
                ""
            );
        }
        SitePinResolution sinkPin = resolveSitePinOnNet(
            design,
            cache,
            net,
            key.sinkPinName,
            false
        );
        if (sinkPin.sitePin == null) {
            return BranchGeometry.unresolved(
                key,
                "sink_pin_unresolved",
                netPipCount,
                sourcePin.sitePin,
                null,
                null,
                null,
                sourcePin.mode,
                sinkPin.mode
            );
        }
        return computeResolvedBranch(
            cache,
            key,
            net,
            netPipCount,
            sourcePin.sitePin,
            sinkPin.sitePin,
            sourcePin.mode,
            sinkPin.mode
        );
    }

    private BranchGeometry computeResolvedBranch(
        DcpAnalysisCache cache,
        BranchGeometryKey key,
        Net net,
        int netPipCount,
        SitePinInst sourceSitePin,
        SitePinInst sinkSitePin,
        String sourcePinMode,
        String sinkPinMode
    ) {
        Node sourceNode = connectedNode(sourceSitePin);
        if (sourceNode == null) {
            return BranchGeometry.unresolved(
                key,
                "source_unresolved",
                netPipCount,
                sourceSitePin,
                sinkSitePin,
                null,
                null,
                sourcePinMode,
                sinkPinMode
            );
        }
        Node sinkNode = connectedNode(sinkSitePin);
        if (sinkNode == null) {
            return BranchGeometry.unresolved(
                key,
                "sink_unresolved",
                netPipCount,
                sourceSitePin,
                sinkSitePin,
                sourceNode,
                null,
                sourcePinMode,
                sinkPinMode
            );
        }
        int directDistance = directDistance(sourceSitePin, sinkSitePin);
        if (netPipCount == 0) {
            List<String> routeTileKeys = endpointTileKeys(sourceSitePin, sinkSitePin);
            BranchWalk walk = BranchWalk.full(Collections.emptyList(), List.of(sourceNode), 0);
            return BranchGeometry.resolved(
                key,
                netPipCount,
                sourceSitePin,
                sinkSitePin,
                sourceNode,
                sinkNode,
                walk,
                Collections.emptyList(),
                List.of(nodeKey(sourceNode)),
                routeTileKeys,
                Collections.emptyList(),
                Collections.emptyMap(),
                directDistance,
                0,
                1.0,
                sourcePinMode,
                sinkPinMode,
                "site_internal_only",
                null
            );
        }
        if (netPipCount > key.maxNetPips) {
            return BranchGeometry.partial(
                key,
                "net_pip_limit_exceeded",
                netPipCount,
                sourceSitePin,
                sinkSitePin,
                sourceNode,
                sinkNode,
                null,
                directDistance,
                sourcePinMode,
                sinkPinMode
            );
        }
        RoutedNetGraph graph = cache.routedNetGraph(net);
        if (graph == null) {
            return BranchGeometry.unresolved(
                key,
                "routed_graph_unavailable",
                netPipCount,
                sourceSitePin,
                sinkSitePin,
                sourceNode,
                sinkNode,
                sourcePinMode,
                sinkPinMode
            );
        }
        if (graph.ambiguous) {
            return BranchGeometry.unresolved(
                key,
                "ambiguous_routed_graph",
                netPipCount,
                sourceSitePin,
                sinkSitePin,
                sourceNode,
                sinkNode,
                sourcePinMode,
                sinkPinMode
            );
        }
        BranchWalk walk = routedBranchWalk(
            graph,
            sourceNode,
            sinkNode,
            key.maxBranchWalkPips
        );
        if (walk == null) {
            return BranchGeometry.unresolved(
                key,
                "branch_walk_unavailable",
                netPipCount,
                sourceSitePin,
                sinkSitePin,
                sourceNode,
                sinkNode,
                sourcePinMode,
                sinkPinMode
            );
        }
        if (walk.limited) {
            return BranchGeometry.partial(
                key,
                walk.reason,
                netPipCount,
                sourceSitePin,
                sinkSitePin,
                sourceNode,
                sinkNode,
                walk,
                directDistance,
                sourcePinMode,
                sinkPinMode
            );
        }
        List<String> pipNames = new ArrayList<>();
        List<String> nodeNames = new ArrayList<>();
        Set<String> routeTileKeys = new LinkedHashSet<>();
        Set<String> routePipKeys = new LinkedHashSet<>();
        Map<String, Coordinate> routePipCoordinatesByKey = new LinkedHashMap<>();
        addTileKey(routeTileKeys, sourceSitePin.getTile());
        addTileKey(routeTileKeys, sinkSitePin.getTile());
        for (Node node : walk.nodes) {
            nodeNames.add(nodeKey(node));
            Tile tile = node == null ? null : node.getTile();
            addTileKey(routeTileKeys, tile);
        }
        for (PIP pip : walk.pips) {
            String pipName = CandidateGroupMapper.pipKey(pip);
            pipNames.add(pipName);
            routePipKeys.add(pipName);
            Tile tile = pip.getTile();
            if (tile != null) {
                addTileKey(routeTileKeys, tile);
                routePipCoordinatesByKey.put(
                    pipName,
                    CandidateGroupMapper.coordinateFromTile(tile)
                );
            }
        }
        int routedLength = walk.routedPathLength;
        double detourRatio =
            routedLength == 0
                ? 1.0
                : Math.max(1.0, (double) routedLength / (double) Math.max(1, directDistance));
        return BranchGeometry.resolved(
            key,
            netPipCount,
            sourceSitePin,
            sinkSitePin,
            sourceNode,
            sinkNode,
            walk,
            pipNames,
            nodeNames,
            CandidateGroupMapper.sortedList(routeTileKeys),
            CandidateGroupMapper.sortedList(routePipKeys),
            CandidateGroupMapper.sortedCoordinateMap(routePipCoordinatesByKey),
            directDistance,
            routedLength,
            detourRatio,
            sourcePinMode,
            sinkPinMode,
            walk.pips.isEmpty() ? "site_internal_only" : "",
            null
        );
    }

    static BranchWalk routedBranchWalk(
        RoutedNetGraph graph,
        Node sourceNode,
        Node sinkNode,
        int maxBranchWalkPips
    ) {
        if (sourceNode == null || sinkNode == null || graph == null || graph.ambiguous) {
            return null;
        }
        if (sourceNode.equals(sinkNode)) {
            List<Node> nodes = new ArrayList<>();
            nodes.add(sourceNode);
            return BranchWalk.full(Collections.emptyList(), nodes, 0);
        }
        int routedPathLength = 0;
        Node currentNode = sinkNode;
        Set<Node> visited = new HashSet<>();
        List<PIP> pips = new ArrayList<>();
        List<Node> nodes = new ArrayList<>();
        nodes.add(currentNode);
        while (!currentNode.equals(sourceNode)) {
            if (pips.size() >= maxBranchWalkPips) {
                return BranchWalk.limited(
                    pips,
                    nodes,
                    routedPathLength,
                    "branch_walk_pip_limit_exceeded"
                );
            }
            if (!visited.add(currentNode)) {
                return null;
            }
            BranchStep step = graph.upstreamByDownstream.get(currentNode);
            if (step == null || step.upstreamNode == null) {
                return null;
            }
            Node upstreamNode = step.upstreamNode;
            if (currentNode.getTile() != null && upstreamNode.getTile() != null) {
                routedPathLength += currentNode.getTile().getManhattanDistance(
                    upstreamNode.getTile()
                );
            }
            pips.add(step.pip);
            currentNode = upstreamNode;
            nodes.add(currentNode);
        }
        return BranchWalk.full(pips, nodes, routedPathLength);
    }

    private static SitePinResolution resolveSitePinOnNet(
        Design design,
        DcpAnalysisCache cache,
        Net net,
        String pinName,
        boolean wantOutPin
    ) {
        String cellName = CandidateGroupMapper.cellNameFromPin(pinName);
        String logicalPinName = logicalPinNameFromPin(pinName);
        Cell cell = cellName == null ? null : cache.cellByName(design, cellName);
        if (cell != null && logicalPinName != null) {
            SitePinInst fromCell = CandidateGroupMapper.safeSitePinFromLogicalPin(
                cell,
                logicalPinName
            );
            if (isUsableNetPin(net, fromCell, wantOutPin)) {
                return new SitePinResolution(fromCell, "net_specific_logical_pin");
            }
            SitePinInst fromPhysical = CandidateGroupMapper.sitePinFromPhysicalMapping(
                cell,
                logicalPinName
            );
            if (isUsableNetPin(net, fromPhysical, wantOutPin)) {
                return new SitePinResolution(fromPhysical, "net_specific_physical_pin");
            }
            SitePinInst fromRoutedSite = routedSitePinFromDesignTools(
                cell,
                net,
                logicalPinName,
                wantOutPin
            );
            if (isUsableNetPin(net, fromRoutedSite, wantOutPin)) {
                return new SitePinResolution(fromRoutedSite, "net_specific_routed_site_pin");
            }
        }
        if (wantOutPin) {
            SitePinInst source = net.getSource();
            if (isUsableNetPin(net, source, true)) {
                return new SitePinResolution(source, "net_source_pin");
            }
        }
        SitePinInst uniqueCellPin = uniqueSitePinForCellOnNet(
            design,
            cache,
            net,
            pinName,
            wantOutPin
        );
        if (uniqueCellPin != null) {
            return new SitePinResolution(uniqueCellPin, "unique_cell_net_pin");
        }
        Tile tile = cell == null ? null : cell.getTile();
        for (SitePinInst candidate : net.getPins()) {
            if (!isUsableNetPin(net, candidate, wantOutPin)) {
                continue;
            }
            if (tile != null && tile.equals(candidate.getTile())) {
                if (
                    logicalPinName == null
                        || logicalPinName.equals(candidate.getName())
                        || logicalPinName.equals(candidate.getSitePinName())
                ) {
                    return new SitePinResolution(candidate, "tile_logical_pin_match");
                }
            }
        }
        return new SitePinResolution(null, "unresolved");
    }

    private static SitePinInst uniqueSitePinForCellOnNet(
        Design design,
        DcpAnalysisCache cache,
        Net net,
        String vivadoPinName,
        boolean wantOutPin
    ) {
        String cellName = CandidateGroupMapper.cellNameFromPin(vivadoPinName);
        Cell cell = cellName == null ? null : cache.cellByName(design, cellName);
        if (cell == null || cell.getSiteInst() == null) {
            return null;
        }
        SitePinInst match = null;
        for (SitePinInst candidate : net.getPins()) {
            if (
                cell.getSiteInst().equals(candidate.getSiteInst())
                    && candidate.isOutPin() == wantOutPin
            ) {
                if (match != null && !match.equals(candidate)) {
                    return null;
                }
                match = candidate;
            }
        }
        return match;
    }

    private static SitePinInst routedSitePinFromDesignTools(
        Cell cell,
        Net net,
        String logicalPinName,
        boolean wantOutPin
    ) {
        if (
            cell == null
                || cell.getSiteInst() == null
                || net == null
                || logicalPinName == null
                || logicalPinName.isBlank()
        ) {
            return null;
        }
        SitePinInst pin = sitePinFromSitePinName(
            cell,
            safeRoutedSitePin(cell, net, logicalPinName),
            wantOutPin
        );
        if (pin != null) {
            return pin;
        }
        String physicalPinName;
        try {
            physicalPinName = cell.getPhysicalPinMapping(logicalPinName);
        } catch (RuntimeException ignored) {
            physicalPinName = null;
        }
        if (physicalPinName == null || physicalPinName.isBlank()) {
            return null;
        }
        List<String> sitePinNames;
        try {
            sitePinNames = DesignTools.getAllRoutedSitePinsFromPhysicalPin(
                cell,
                net,
                physicalPinName
            );
        } catch (RuntimeException ignored) {
            sitePinNames = null;
        }
        if (sitePinNames == null || sitePinNames.isEmpty()) {
            return null;
        }
        SitePinInst match = null;
        for (String sitePinName : sitePinNames) {
            pin = sitePinFromSitePinName(cell, sitePinName, wantOutPin);
            if (pin == null || !isUsableNetPin(net, pin, wantOutPin)) {
                continue;
            }
            if (match != null && !match.equals(pin)) {
                return null;
            }
            match = pin;
        }
        return match;
    }

    private static String safeRoutedSitePin(Cell cell, Net net, String logicalPinName) {
        try {
            return DesignTools.getRoutedSitePin(cell, net, logicalPinName);
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static SitePinInst sitePinFromSitePinName(
        Cell cell,
        String sitePinName,
        boolean wantOutPin
    ) {
        if (cell.getSiteInst() == null || sitePinName == null || sitePinName.isBlank()) {
            return null;
        }
        SitePinInst pin = cell.getSiteInst().getSitePinInst(sitePinName);
        if (pin == null || pin.isOutPin() != wantOutPin) {
            return null;
        }
        return pin;
    }

    private static boolean isUsableNetPin(Net net, SitePinInst pin, boolean wantOutPin) {
        return net != null && pin != null && net.equals(pin.getNet()) && pin.isOutPin() == wantOutPin;
    }

    static Node connectedNode(SitePinInst pin) {
        try {
            return pin == null ? null : pin.getConnectedNode();
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static String logicalPinNameFromPin(String pinName) {
        if (pinName == null) {
            return null;
        }
        int slashIndex = pinName.lastIndexOf('/');
        if (slashIndex <= 0 || slashIndex == pinName.length() - 1) {
            return null;
        }
        return pinName.substring(slashIndex + 1);
    }

    private static int directDistance(SitePinInst sourcePin, SitePinInst sinkPin) {
        if (
            sourcePin == null
                || sinkPin == null
                || sourcePin.getTile() == null
                || sinkPin.getTile() == null
        ) {
            return 0;
        }
        return sourcePin.getTile().getManhattanDistance(sinkPin.getTile());
    }

    private static List<String> endpointTileKeys(
        SitePinInst sourcePin,
        SitePinInst sinkPin
    ) {
        Set<String> routeTileKeys = new LinkedHashSet<>();
        addTileKey(routeTileKeys, sourcePin == null ? null : sourcePin.getTile());
        addTileKey(routeTileKeys, sinkPin == null ? null : sinkPin.getTile());
        return CandidateGroupMapper.sortedList(routeTileKeys);
    }

    private static void addTileKey(Set<String> routeTileKeys, Tile tile) {
        if (tile != null) {
            routeTileKeys.add(CandidateGroupMapper.tileKey(tile));
        }
    }

    static String nodeKey(Node node) {
        Tile tile = node == null ? null : node.getTile();
        String tileName = tile == null ? "<no-tile>" : tile.getName();
        return tileName + ":" + String.valueOf(node);
    }

    private static final class SitePinResolution {
        private final SitePinInst sitePin;
        private final String mode;

        private SitePinResolution(SitePinInst sitePin, String mode) {
            this.sitePin = sitePin;
            this.mode = mode == null ? "" : mode;
        }
    }
}
