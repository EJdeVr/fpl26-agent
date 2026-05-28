package com.fpl26.rw;

import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.DesignTools;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SiteInst;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.device.Node;
import com.xilinx.rapidwright.device.PIP;
import com.xilinx.rapidwright.device.Tile;

import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

public final class PathGroupBranchExtractionService {
    private static final String SCHEMA_VERSION = "rapidwright_path_group_branch_extraction_v1";
    private static final String SOURCE = "RapidWright routed DCP";
    private static final int DEFAULT_MAX_NET_PIPS_FOR_BRANCH_EXTRACTION = 65536;
    private static final int DEFAULT_MAX_BRANCH_WALK_PIPS = 32768;

    private final DcpStore store;

    public PathGroupBranchExtractionService(DcpStore store) {
        this.store = store;
    }

    public String extractPathGroupSeedBranches(String paramsJson) {
        String checkpointJson = JsonSupport.requiredObjectField(paramsJson, "checkpoint");
        Path checkpointPath = Paths.get(
            JsonSupport.requiredStringField(checkpointJson, "path")
        ).toAbsolutePath().normalize();
        long expectedByteCount = JsonSupport.requiredStrictLongField(checkpointJson, "byte_count");
        String expectedSha256 = JsonSupport.requiredStringField(checkpointJson, "sha256");
        Design design = store.requireCurrentForIdentity(
            checkpointPath,
            expectedByteCount,
            expectedSha256
        );
        String limitsJson = JsonSupport.optionalObjectField(paramsJson, "limits");
        if (limitsJson.isEmpty()) {
            limitsJson = "{}";
        }
        int maxNetPips = JsonSupport.optionalIntField(
            limitsJson,
            "max_net_pips_for_branch_extraction",
            DEFAULT_MAX_NET_PIPS_FOR_BRANCH_EXTRACTION
        );
        int maxBranchWalkPips = JsonSupport.optionalIntField(
            limitsJson,
            "max_branch_walk_pips",
            DEFAULT_MAX_BRANCH_WALK_PIPS
        );
        if (maxNetPips <= 0 || maxBranchWalkPips <= 0) {
            throw new IllegalArgumentException("Branch extraction limits must be positive");
        }
        List<SeedPathRequest> seedPaths = parseSeedPaths(paramsJson);
        int requestedSeedPathCount = JsonSupport.optionalIntField(
            paramsJson,
            "requested_seed_path_count",
            seedPaths.size()
        );
        if (requestedSeedPathCount != seedPaths.size()) {
            throw new IllegalArgumentException("requested_seed_path_count mismatch");
        }
        List<SegmentRequest> segments = new ArrayList<>();
        for (SeedPathRequest seedPath : seedPaths) {
            segments.addAll(seedPath.segments);
        }
        int requestedSegmentCount = JsonSupport.optionalIntField(
            paramsJson,
            "requested_segment_count",
            segments.size()
        );
        if (requestedSegmentCount != segments.size()) {
            throw new IllegalArgumentException("requested_segment_count mismatch");
        }
        segments.sort(
            Comparator.comparingInt((SegmentRequest request) -> request.pathRank)
                .thenComparing(request -> request.pathId)
                .thenComparingInt(request -> request.segmentIndex)
        );

        BranchExtractionContext context = new BranchExtractionContext(
            maxNetPips,
            maxBranchWalkPips
        );
        List<SegmentResult> results = new ArrayList<>();
        for (SegmentRequest segment : segments) {
            results.add(extractSegment(design, segment, context));
        }
        int resolved = 0;
        int unresolved = 0;
        for (SegmentResult result : results) {
            if ("resolved".equals(result.branchStatus)) {
                resolved++;
            } else {
                unresolved++;
            }
        }
        return buildReportFields(
            checkpointPath,
            expectedByteCount,
            expectedSha256,
            requestedSeedPathCount,
            requestedSegmentCount,
            resolved,
            unresolved,
            results,
            context
        );
    }

    private static List<SeedPathRequest> parseSeedPaths(String paramsJson) {
        String arrayJson = JsonSupport.requiredArrayField(paramsJson, "seed_paths");
        List<String> seedJsons = JsonSupport.objectArrayItems(arrayJson);
        List<SeedPathRequest> seedPaths = new ArrayList<>();
        Set<String> seenPathIds = new HashSet<>();
        for (String seedJson : seedJsons) {
            String pathId = JsonSupport.requiredStringField(seedJson, "path_id");
            if (!seenPathIds.add(pathId)) {
                throw new IllegalArgumentException("Duplicate seed path id: " + pathId);
            }
            int pathRank = JsonSupport.requiredStrictIntField(seedJson, "path_rank");
            if (pathRank <= 0) {
                throw new IllegalArgumentException("path_rank must be positive");
            }
            double slackNs = JsonSupport.requiredDoubleField(seedJson, "slack_ns");
            if (!Double.isFinite(slackNs)) {
                throw new IllegalArgumentException("slack_ns must be finite");
            }
            String segmentArrayJson = JsonSupport.requiredArrayField(seedJson, "segments");
            List<SegmentRequest> segments = new ArrayList<>();
            Set<Integer> seenSegmentIndices = new HashSet<>();
            for (String segmentJson : JsonSupport.objectArrayItems(segmentArrayJson)) {
                String segmentPathId = JsonSupport.requiredStringField(segmentJson, "path_id");
                int segmentPathRank = JsonSupport.requiredStrictIntField(segmentJson, "path_rank");
                if (!pathId.equals(segmentPathId) || segmentPathRank != pathRank) {
                    throw new IllegalArgumentException("segment path identity mismatch");
                }
                int segmentIndex = JsonSupport.requiredStrictIntField(segmentJson, "segment_index");
                if (segmentIndex < 0) {
                    throw new IllegalArgumentException("segment_index must be non-negative");
                }
                if (!seenSegmentIndices.add(segmentIndex)) {
                    throw new IllegalArgumentException("duplicate segment_index for " + pathId);
                }
                segments.add(
                    new SegmentRequest(
                        pathId,
                        pathRank,
                        segmentIndex,
                        JsonSupport.requiredStringField(segmentJson, "net_name"),
                        JsonSupport.requiredStringField(segmentJson, "source_pin"),
                        JsonSupport.requiredStringField(segmentJson, "sink_pin")
                    )
                );
            }
            segments.sort(Comparator.comparingInt(segment -> segment.segmentIndex));
            seedPaths.add(new SeedPathRequest(pathId, pathRank, slackNs, segments));
        }
        return seedPaths;
    }

    private static SegmentResult extractSegment(
        Design design,
        SegmentRequest request,
        BranchExtractionContext context
    ) {
        BranchKey key = new BranchKey(request.netName, request.sourcePin, request.sinkPin);
        BranchTemplate cached = context.branchCache.get(key);
        if (cached != null) {
            context.branchCacheHits++;
            return SegmentResult.fromTemplate(request, cached);
        }
        context.branchCacheMisses++;
        BranchTemplate template = computeBranchTemplate(design, request, context);
        context.branchCache.put(key, template);
        return SegmentResult.fromTemplate(request, template);
    }

    private static BranchTemplate computeBranchTemplate(
        Design design,
        SegmentRequest request,
        BranchExtractionContext context
    ) {
        Net net = design.getNet(request.netName);
        if (net == null) {
            return BranchTemplate.unresolved("net_unresolved", -1);
        }
        int netPipCount = net.getPIPs() == null ? 0 : net.getPIPs().size();
        if (netPipCount == 0) {
            return BranchTemplate.unresolved("site_internal_only", 0);
        }
        if (netPipCount > context.maxNetPipsForBranchExtraction) {
            return BranchTemplate.unresolved("budget_limited", netPipCount);
        }
        SitePinInst sourcePin = sitePinFromVivadoPinOnNet(
            design,
            net,
            request.sourcePin,
            true
        );
        if (sourcePin == null) {
            return BranchTemplate.unresolved("source_pin_unresolved", netPipCount);
        }
        SitePinInst sinkPin = sitePinFromVivadoPinOnNet(design, net, request.sinkPin, false);
        if (sinkPin == null) {
            return BranchTemplate.unresolved("sink_pin_unresolved", netPipCount);
        }
        Node sourceNode = connectedNode(sourcePin);
        if (sourceNode == null) {
            return BranchTemplate.unresolved("source_unresolved", netPipCount);
        }
        Node sinkNode = connectedNode(sinkPin);
        if (sinkNode == null) {
            return BranchTemplate.unresolved("sink_unresolved", netPipCount);
        }
        RoutedNetGraph graph = context.routeMapCache.get(request.netName);
        if (graph == null) {
            context.routeMapCacheMisses++;
            graph = new RoutedNetGraph(net);
            context.pipsInspected += graph.pipsInspected;
            context.routeMapCache.put(request.netName, graph);
        } else {
            context.routeMapCacheHits++;
        }
        if (graph.ambiguous) {
            return BranchTemplate.unresolved("unsupported_route_shape", netPipCount);
        }
        BranchDiagnostics diagnostics = null;
        BranchWalk walk = routedBranchWalk(
            graph,
            sourceNode,
            sinkNode,
            context.maxBranchWalkPips
        );
        if (walk == null) {
            AlternateBranchWalk alternate = alternateRoutedBranchWalk(
                design,
                net,
                request,
                graph,
                sourcePin,
                sinkPin,
                context.maxBranchWalkPips
            );
            if (alternate.walk != null) {
                walk = alternate.walk;
                diagnostics = branchDiagnostics(
                    sourcePin,
                    sinkPin,
                    sourceNode,
                    sinkNode,
                    alternate
                );
            } else {
                return BranchTemplate.unresolved(
                    "disconnected",
                    netPipCount,
                    branchDiagnostics(sourcePin, sinkPin, sourceNode, sinkNode, alternate)
                );
            }
        }
        if (walk.limited) {
            return BranchTemplate.unresolved("budget_limited", netPipCount);
        }
        if (walk.pips.isEmpty()) {
            return BranchTemplate.unresolved("site_internal_only", netPipCount);
        }
        context.maxBranchLength = Math.max(context.maxBranchLength, walk.pips.size());
        List<String> pipNames = new ArrayList<>();
        for (PIP pip : walk.pips) {
            pipNames.add(pipKey(pip));
        }
        List<String> nodeNames = new ArrayList<>();
        for (Node node : walk.nodes) {
            nodeNames.add(nodeKey(node));
        }
        return BranchTemplate.resolved(pipNames, nodeNames, netPipCount, diagnostics);
    }

    private static AlternateBranchWalk alternateRoutedBranchWalk(
        Design design,
        Net net,
        SegmentRequest request,
        RoutedNetGraph graph,
        SitePinInst selectedSourcePin,
        SitePinInst selectedSinkPin,
        int maxBranchWalkPips
    ) {
        List<SitePinInst> sourceCandidates = candidateSitePinsForCellOnNet(
            design,
            net,
            request.sourcePin,
            true,
            selectedSourcePin
        );
        List<SitePinInst> sinkCandidates = candidateSitePinsForCellOnNet(
            design,
            net,
            request.sinkPin,
            false,
            selectedSinkPin
        );
        int pairCount = 0;
        int nullNodeCount = 0;
        int limitedCount = 0;
        int siteInternalCount = 0;
        for (SitePinInst sourceCandidate : sourceCandidates) {
            Node sourceNode = connectedNode(sourceCandidate);
            for (SitePinInst sinkCandidate : sinkCandidates) {
                pairCount++;
                Node sinkNode = connectedNode(sinkCandidate);
                if (sourceNode == null || sinkNode == null) {
                    nullNodeCount++;
                    continue;
                }
                BranchWalk walk = routedBranchWalk(
                    graph,
                    sourceNode,
                    sinkNode,
                    maxBranchWalkPips
                );
                if (walk == null) {
                    continue;
                }
                if (walk.limited) {
                    limitedCount++;
                    continue;
                }
                if (walk.pips.isEmpty()) {
                    siteInternalCount++;
                    continue;
                }
                return AlternateBranchWalk.resolved(
                    walk,
                    sourceCandidate,
                    sinkCandidate,
                    sourceNode,
                    sinkNode,
                    sourceCandidates,
                    sinkCandidates,
                    pairCount,
                    nullNodeCount,
                    limitedCount,
                    siteInternalCount
                );
            }
        }
        return AlternateBranchWalk.unresolved(
            sourceCandidates,
            sinkCandidates,
            pairCount,
            nullNodeCount,
            limitedCount,
            siteInternalCount
        );
    }

    private static List<SitePinInst> candidateSitePinsForCellOnNet(
        Design design,
        Net net,
        String vivadoPinName,
        boolean wantOutPin,
        SitePinInst selectedPin
    ) {
        LinkedHashSet<SitePinInst> candidates = new LinkedHashSet<>();
        if (selectedPin != null) {
            candidates.add(selectedPin);
        }
        String cellName = cellNameFromPin(vivadoPinName);
        Cell cell = cellName == null ? null : design.getCell(cellName);
        if (cell == null || cell.getSiteInst() == null) {
            return new ArrayList<>(candidates);
        }
        for (SitePinInst candidate : net.getPins()) {
            if (
                isUsableNetPin(net, candidate, wantOutPin)
                    && cell.getSiteInst().equals(candidate.getSiteInst())
            ) {
                candidates.add(candidate);
            }
        }
        return new ArrayList<>(candidates);
    }

    private static BranchDiagnostics branchDiagnostics(
        SitePinInst sourcePin,
        SitePinInst sinkPin,
        Node sourceNode,
        Node sinkNode,
        AlternateBranchWalk alternate
    ) {
        return new BranchDiagnostics(
            sitePinKey(sourcePin),
            sitePinKey(sinkPin),
            nodeKeyOrEmpty(sourceNode),
            nodeKeyOrEmpty(sinkNode),
            sitePinKeys(alternate.sourceCandidates),
            sitePinKeys(alternate.sinkCandidates),
            sitePinKey(alternate.resolvedSourcePin),
            sitePinKey(alternate.resolvedSinkPin),
            nodeKeyOrEmpty(alternate.resolvedSourceNode),
            nodeKeyOrEmpty(alternate.resolvedSinkNode),
            alternate.pairCount,
            alternate.nullNodeCount,
            alternate.limitedCount,
            alternate.siteInternalCount
        );
    }

    private static BranchWalk routedBranchWalk(
        RoutedNetGraph graph,
        Node sourceNode,
        Node sinkNode,
        int maxBranchWalkPips
    ) {
        if (sourceNode == null || sinkNode == null || graph.ambiguous) {
            return null;
        }
        if (sourceNode.equals(sinkNode)) {
            List<Node> nodes = new ArrayList<>();
            nodes.add(sourceNode);
            return BranchWalk.full(Collections.emptyList(), nodes);
        }
        Node currentNode = sinkNode;
        Set<Node> visited = new HashSet<>();
        List<PIP> pips = new ArrayList<>();
        List<Node> nodes = new ArrayList<>();
        nodes.add(currentNode);
        while (!currentNode.equals(sourceNode)) {
            if (pips.size() >= maxBranchWalkPips) {
                return BranchWalk.limited(pips, nodes);
            }
            if (!visited.add(currentNode)) {
                return null;
            }
            BranchStep step = graph.upstreamByDownstream.get(currentNode);
            if (step == null || step.upstreamNode == null) {
                return null;
            }
            pips.add(step.pip);
            currentNode = step.upstreamNode;
            nodes.add(currentNode);
        }
        return BranchWalk.full(pips, nodes);
    }

    private static Node connectedNode(SitePinInst pin) {
        try {
            return pin.getConnectedNode();
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static SitePinInst sitePinFromVivadoPinOnNet(
        Design design,
        Net net,
        String pinName,
        boolean wantOutPin
    ) {
        String cellName = cellNameFromPin(pinName);
        String logicalPinName = logicalPinNameFromPin(pinName);
        Cell cell = cellName == null ? null : design.getCell(cellName);
        if (cell != null && logicalPinName != null) {
            SitePinInst fromCell = safeSitePinFromLogicalPin(cell, logicalPinName);
            if (isUsableNetPin(net, fromCell, wantOutPin)) {
                return fromCell;
            }
            SitePinInst fromPhysical = sitePinFromPhysicalMapping(cell, logicalPinName);
            if (isUsableNetPin(net, fromPhysical, wantOutPin)) {
                return fromPhysical;
            }
            SitePinInst fromRoutedSite = routedSitePinFromDesignTools(
                cell,
                net,
                logicalPinName,
                wantOutPin
            );
            if (isUsableNetPin(net, fromRoutedSite, wantOutPin)) {
                return fromRoutedSite;
            }
        }
        SitePinInst uniqueCellPin = uniqueSitePinForCellOnNet(
            design,
            net,
            pinName,
            wantOutPin
        );
        if (uniqueCellPin != null) {
            return uniqueCellPin;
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
                    return candidate;
                }
            }
        }
        return null;
    }

    private static SitePinInst uniqueSitePinForCellOnNet(
        Design design,
        Net net,
        String vivadoPinName,
        boolean wantOutPin
    ) {
        String cellName = cellNameFromPin(vivadoPinName);
        Cell cell = cellName == null ? null : design.getCell(cellName);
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

    private static SitePinInst safeSitePinFromLogicalPin(Cell cell, String logicalPinName) {
        try {
            return cell.getSitePinFromLogicalPin(logicalPinName, Collections.emptyList());
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static SitePinInst sitePinFromPhysicalMapping(Cell cell, String logicalPinName) {
        SiteInst siteInst = cell.getSiteInst();
        if (siteInst == null) {
            return null;
        }
        String physicalPinName;
        try {
            physicalPinName = cell.getPhysicalPinMapping(logicalPinName);
        } catch (RuntimeException ignored) {
            physicalPinName = null;
        }
        if (physicalPinName != null && !physicalPinName.isBlank()) {
            SitePinInst pin = siteInst.getSitePinInst(physicalPinName);
            if (pin != null) {
                return pin;
            }
            pin = sitePinFromSiteWireName(cell, safeSiteWireNameFromPhysicalPin(cell, physicalPinName));
            if (pin != null) {
                return pin;
            }
            pin = sitePinFromSiteWireNet(cell, safeSiteWireNameFromPhysicalPin(cell, physicalPinName));
            if (pin != null) {
                return pin;
            }
        }
        SitePinInst pin = sitePinFromSiteWireName(cell, safeSiteWireNameFromLogicalPin(cell, logicalPinName));
        if (pin != null) {
            return pin;
        }
        pin = sitePinFromSiteWireNet(cell, safeSiteWireNameFromLogicalPin(cell, logicalPinName));
        if (pin != null) {
            return pin;
        }
        try {
            for (String sitePinName : cell.getAllCorrespondingSitePinNames(logicalPinName)) {
                pin = siteInst.getSitePinInst(sitePinName);
                if (pin != null) {
                    return pin;
                }
            }
        } catch (RuntimeException ignored) {
            return null;
        }
        return null;
    }

    private static SitePinInst routedSitePinFromDesignTools(
        Cell cell,
        Net net,
        String logicalPinName,
        boolean wantOutPin
    ) {
        if (cell.getSiteInst() == null || logicalPinName == null || logicalPinName.isBlank()) {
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

    private static SitePinInst sitePinFromSiteWireName(Cell cell, String siteWireName) {
        if (cell.getSiteInst() == null || siteWireName == null || siteWireName.isBlank()) {
            return null;
        }
        return cell.getSiteInst().getSitePinInst(siteWireName);
    }

    private static SitePinInst sitePinFromSiteWireNet(Cell cell, String siteWireName) {
        if (cell.getSiteInst() == null || siteWireName == null || siteWireName.isBlank()) {
            return null;
        }
        Net siteWireNet = cell.getSiteInst().getNetFromSiteWire(siteWireName);
        if (siteWireNet == null) {
            return null;
        }
        SitePinInst match = null;
        for (SitePinInst candidate : cell.getSiteInst().getSitePinInsts()) {
            if (!siteWireNet.equals(candidate.getNet())) {
                continue;
            }
            if (match != null && !match.equals(candidate)) {
                return null;
            }
            match = candidate;
        }
        return match;
    }

    private static String safeSiteWireNameFromPhysicalPin(Cell cell, String physicalPinName) {
        try {
            return cell.getSiteWireNameFromPhysicalPin(physicalPinName);
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static String safeSiteWireNameFromLogicalPin(Cell cell, String logicalPinName) {
        try {
            return cell.getSiteWireNameFromLogicalPin(logicalPinName);
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static boolean isUsableNetPin(Net net, SitePinInst pin, boolean wantOutPin) {
        return net != null && pin != null && net.equals(pin.getNet()) && pin.isOutPin() == wantOutPin;
    }

    private static String cellNameFromPin(String pinName) {
        if (pinName == null) {
            return null;
        }
        int slashIndex = pinName.lastIndexOf('/');
        if (slashIndex <= 0) {
            return null;
        }
        return pinName.substring(0, slashIndex);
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

    private static String buildReportFields(
        Path checkpointPath,
        long expectedByteCount,
        String expectedSha256,
        int requestedSeedPathCount,
        int requestedSegmentCount,
        int resolvedSegmentCount,
        int unresolvedSegmentCount,
        List<SegmentResult> results,
        BranchExtractionContext context
    ) {
        StringBuilder builder = new StringBuilder();
        appendStringField(builder, "schema_version", SCHEMA_VERSION);
        appendStringField(builder, "status", "ok");
        appendStringField(builder, "source", SOURCE);
        appendCheckpointIdentity(builder, checkpointPath, expectedByteCount, expectedSha256);
        appendIntField(builder, "requested_seed_path_count", requestedSeedPathCount);
        appendIntField(builder, "requested_segment_count", requestedSegmentCount);
        appendIntField(builder, "resolved_segment_count", resolvedSegmentCount);
        appendIntField(builder, "unresolved_segment_count", unresolvedSegmentCount);
        appendFieldName(builder, "segments");
        builder.append("[");
        for (int index = 0; index < results.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            appendSegment(builder, results.get(index));
        }
        builder.append("]");
        appendCacheMetrics(builder, context);
        appendLimits(builder, context);
        return builder.toString();
    }

    private static void appendSegment(StringBuilder builder, SegmentResult result) {
        builder.append("{");
        appendStringField(builder, "path_id", result.request.pathId);
        appendIntField(builder, "path_rank", result.request.pathRank);
        appendIntField(builder, "segment_index", result.request.segmentIndex);
        appendStringField(builder, "net_name", result.request.netName);
        appendStringField(builder, "source_pin", result.request.sourcePin);
        appendStringField(builder, "sink_pin", result.request.sinkPin);
        appendStringField(builder, "branch_status", result.branchStatus);
        appendIntField(builder, "net_pip_count", result.netPipCount);
        if ("resolved".equals(result.branchStatus)) {
            appendStringArrayField(builder, "pip_names", result.pipNames);
            appendStringArrayField(builder, "node_names", result.nodeNames);
            appendIntField(builder, "branch_pip_count", result.pipNames.size());
            appendIntField(builder, "branch_node_count", result.nodeNames.size());
            if (result.diagnostics != null) {
                appendBranchDiagnostics(builder, result.diagnostics);
            }
        } else {
            appendStringField(builder, "unresolved_reason", result.unresolvedReason);
            appendIntField(builder, "branch_pip_count", 0);
            appendIntField(builder, "branch_node_count", 0);
            if (result.diagnostics != null) {
                appendBranchDiagnostics(builder, result.diagnostics);
            }
        }
        builder.append("}");
    }

    private static void appendBranchDiagnostics(
        StringBuilder builder,
        BranchDiagnostics diagnostics
    ) {
        appendFieldName(builder, "branch_diagnostics");
        builder.append("{");
        appendStringField(
            builder,
            "selected_source_site_pin",
            diagnostics.selectedSourceSitePin
        );
        appendStringField(builder, "selected_sink_site_pin", diagnostics.selectedSinkSitePin);
        appendStringField(builder, "source_node", diagnostics.sourceNode);
        appendStringField(builder, "sink_node", diagnostics.sinkNode);
        appendStringArrayField(
            builder,
            "source_candidate_site_pins",
            diagnostics.sourceCandidateSitePins
        );
        appendStringArrayField(
            builder,
            "sink_candidate_site_pins",
            diagnostics.sinkCandidateSitePins
        );
        appendStringField(
            builder,
            "resolved_source_site_pin",
            diagnostics.resolvedSourceSitePin
        );
        appendStringField(builder, "resolved_sink_site_pin", diagnostics.resolvedSinkSitePin);
        appendStringField(builder, "resolved_source_node", diagnostics.resolvedSourceNode);
        appendStringField(builder, "resolved_sink_node", diagnostics.resolvedSinkNode);
        appendBooleanField(
            builder,
            "resolved_with_alternate_site_pin",
            diagnostics.resolvedWithAlternateSitePin
        );
        appendIntField(builder, "alternate_candidate_pair_count", diagnostics.pairCount);
        appendIntField(builder, "alternate_null_node_pair_count", diagnostics.nullNodeCount);
        appendIntField(builder, "alternate_limited_pair_count", diagnostics.limitedCount);
        appendIntField(
            builder,
            "alternate_site_internal_pair_count",
            diagnostics.siteInternalCount
        );
        builder.append("}");
    }

    private static void appendCacheMetrics(
        StringBuilder builder,
        BranchExtractionContext context
    ) {
        appendFieldName(builder, "cache_metrics");
        builder.append("{");
        appendIntField(builder, "route_map_cache_hits", context.routeMapCacheHits);
        appendIntField(builder, "route_map_cache_misses", context.routeMapCacheMisses);
        appendIntField(builder, "branch_cache_hits", context.branchCacheHits);
        appendIntField(builder, "branch_cache_misses", context.branchCacheMisses);
        appendLongField(builder, "pips_inspected", context.pipsInspected);
        appendIntField(builder, "max_branch_length", context.maxBranchLength);
        builder.append("}");
    }

    private static void appendLimits(StringBuilder builder, BranchExtractionContext context) {
        appendFieldName(builder, "limits");
        builder.append("{");
        appendIntField(
            builder,
            "max_net_pips_for_branch_extraction",
            context.maxNetPipsForBranchExtraction
        );
        appendIntField(builder, "max_branch_walk_pips", context.maxBranchWalkPips);
        builder.append("}");
    }

    private static void appendCheckpointIdentity(
        StringBuilder builder,
        Path checkpointPath,
        long expectedByteCount,
        String expectedSha256
    ) {
        appendFieldName(builder, "checkpoint_identity");
        builder.append("{");
        appendStringField(builder, "path", checkpointPath.toString());
        appendLongField(builder, "byte_count", expectedByteCount);
        appendStringField(builder, "sha256", expectedSha256);
        builder.append("}");
    }

    private static void appendStringArrayField(
        StringBuilder builder,
        String fieldName,
        List<String> values
    ) {
        appendFieldName(builder, fieldName);
        builder.append("[");
        for (int index = 0; index < values.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            builder.append("\"").append(JsonSupport.escape(values.get(index))).append("\"");
        }
        builder.append("]");
    }

    private static void appendFieldName(StringBuilder builder, String name) {
        if (builder.length() > 0) {
            char previous = builder.charAt(builder.length() - 1);
            if (previous != '{' && previous != '[' && previous != ':') {
                builder.append(",");
            }
        }
        builder.append("\"").append(JsonSupport.escape(name)).append("\":");
    }

    private static void appendStringField(StringBuilder builder, String name, String value) {
        appendFieldName(builder, name);
        builder.append("\"").append(JsonSupport.escape(value == null ? "" : value)).append("\"");
    }

    private static void appendIntField(StringBuilder builder, String name, int value) {
        appendFieldName(builder, name);
        builder.append(value);
    }

    private static void appendLongField(StringBuilder builder, String name, long value) {
        appendFieldName(builder, name);
        builder.append(value);
    }

    private static void appendBooleanField(StringBuilder builder, String name, boolean value) {
        appendFieldName(builder, name);
        builder.append(value ? "true" : "false");
    }

    private static String pipKey(PIP pip) {
        Tile tile = pip.getTile();
        String tileName = tile == null ? "<no-tile>" : tile.getName();
        return tileName + ":" + pip.getStartWireIndex() + "->" + pip.getEndWireIndex();
    }

    private static String nodeKey(Node node) {
        Tile tile = node == null ? null : node.getTile();
        String tileName = tile == null ? "<no-tile>" : tile.getName();
        return tileName + ":" + String.valueOf(node);
    }

    private static String nodeKeyOrEmpty(Node node) {
        return node == null ? "" : nodeKey(node);
    }

    private static String sitePinKey(SitePinInst pin) {
        if (pin == null) {
            return "";
        }
        String siteName = pin.getSiteInst() == null ? "<no-site>" : pin.getSiteInst().getName();
        Tile tile = pin.getTile();
        String tileName = tile == null ? "<no-tile>" : tile.getName();
        return siteName
            + "/"
            + pin.getName()
            + "|site_pin="
            + pin.getSitePinName()
            + "|tile="
            + tileName
            + "|out="
            + String.valueOf(pin.isOutPin());
    }

    private static List<String> sitePinKeys(List<SitePinInst> pins) {
        List<String> keys = new ArrayList<>();
        for (SitePinInst pin : pins) {
            keys.add(sitePinKey(pin));
        }
        return keys;
    }

    private static final class SeedPathRequest {
        private final String pathId;
        private final int pathRank;
        private final double slackNs;
        private final List<SegmentRequest> segments;

        private SeedPathRequest(
            String pathId,
            int pathRank,
            double slackNs,
            List<SegmentRequest> segments
        ) {
            this.pathId = pathId;
            this.pathRank = pathRank;
            this.slackNs = slackNs;
            this.segments = segments;
        }
    }

    private static final class SegmentRequest {
        private final String pathId;
        private final int pathRank;
        private final int segmentIndex;
        private final String netName;
        private final String sourcePin;
        private final String sinkPin;

        private SegmentRequest(
            String pathId,
            int pathRank,
            int segmentIndex,
            String netName,
            String sourcePin,
            String sinkPin
        ) {
            this.pathId = pathId;
            this.pathRank = pathRank;
            this.segmentIndex = segmentIndex;
            this.netName = netName;
            this.sourcePin = sourcePin;
            this.sinkPin = sinkPin;
        }
    }

    private static final class BranchKey {
        private final String netName;
        private final String sourcePin;
        private final String sinkPin;

        private BranchKey(String netName, String sourcePin, String sinkPin) {
            this.netName = netName;
            this.sourcePin = sourcePin;
            this.sinkPin = sinkPin;
        }

        @Override
        public boolean equals(Object other) {
            if (!(other instanceof BranchKey)) {
                return false;
            }
            BranchKey key = (BranchKey) other;
            return netName.equals(key.netName)
                && sourcePin.equals(key.sourcePin)
                && sinkPin.equals(key.sinkPin);
        }

        @Override
        public int hashCode() {
            int result = netName.hashCode();
            result = 31 * result + sourcePin.hashCode();
            result = 31 * result + sinkPin.hashCode();
            return result;
        }
    }

    private static final class BranchExtractionContext {
        private final int maxNetPipsForBranchExtraction;
        private final int maxBranchWalkPips;
        private final Map<String, RoutedNetGraph> routeMapCache = new HashMap<>();
        private final Map<BranchKey, BranchTemplate> branchCache = new HashMap<>();
        private int routeMapCacheHits;
        private int routeMapCacheMisses;
        private int branchCacheHits;
        private int branchCacheMisses;
        private long pipsInspected;
        private int maxBranchLength;

        private BranchExtractionContext(
            int maxNetPipsForBranchExtraction,
            int maxBranchWalkPips
        ) {
            this.maxNetPipsForBranchExtraction = maxNetPipsForBranchExtraction;
            this.maxBranchWalkPips = maxBranchWalkPips;
        }
    }

    private static final class BranchTemplate {
        private final String branchStatus;
        private final String unresolvedReason;
        private final List<String> pipNames;
        private final List<String> nodeNames;
        private final int netPipCount;
        private final BranchDiagnostics diagnostics;

        private BranchTemplate(
            String branchStatus,
            String unresolvedReason,
            List<String> pipNames,
            List<String> nodeNames,
            int netPipCount,
            BranchDiagnostics diagnostics
        ) {
            this.branchStatus = branchStatus;
            this.unresolvedReason = unresolvedReason;
            this.pipNames = pipNames;
            this.nodeNames = nodeNames;
            this.netPipCount = netPipCount;
            this.diagnostics = diagnostics;
        }

        private static BranchTemplate resolved(
            List<String> pipNames,
            List<String> nodeNames,
            int netPipCount
        ) {
            return resolved(pipNames, nodeNames, netPipCount, null);
        }

        private static BranchTemplate resolved(
            List<String> pipNames,
            List<String> nodeNames,
            int netPipCount,
            BranchDiagnostics diagnostics
        ) {
            return new BranchTemplate(
                "resolved",
                "",
                pipNames,
                nodeNames,
                netPipCount,
                diagnostics
            );
        }

        private static BranchTemplate unresolved(String reason, int netPipCount) {
            return unresolved(reason, netPipCount, null);
        }

        private static BranchTemplate unresolved(
            String reason,
            int netPipCount,
            BranchDiagnostics diagnostics
        ) {
            return new BranchTemplate(
                "unresolved",
                reason,
                Collections.emptyList(),
                Collections.emptyList(),
                netPipCount,
                diagnostics
            );
        }
    }

    private static final class SegmentResult {
        private final SegmentRequest request;
        private final String branchStatus;
        private final String unresolvedReason;
        private final List<String> pipNames;
        private final List<String> nodeNames;
        private final int netPipCount;
        private final BranchDiagnostics diagnostics;

        private SegmentResult(
            SegmentRequest request,
            String branchStatus,
            String unresolvedReason,
            List<String> pipNames,
            List<String> nodeNames,
            int netPipCount,
            BranchDiagnostics diagnostics
        ) {
            this.request = request;
            this.branchStatus = branchStatus;
            this.unresolvedReason = unresolvedReason;
            this.pipNames = pipNames;
            this.nodeNames = nodeNames;
            this.netPipCount = netPipCount;
            this.diagnostics = diagnostics;
        }

        private static SegmentResult fromTemplate(
            SegmentRequest request,
            BranchTemplate template
        ) {
            return new SegmentResult(
                request,
                template.branchStatus,
                template.unresolvedReason,
                template.pipNames,
                template.nodeNames,
                template.netPipCount,
                template.diagnostics
            );
        }
    }

    private static final class BranchDiagnostics {
        private final String selectedSourceSitePin;
        private final String selectedSinkSitePin;
        private final String sourceNode;
        private final String sinkNode;
        private final List<String> sourceCandidateSitePins;
        private final List<String> sinkCandidateSitePins;
        private final String resolvedSourceSitePin;
        private final String resolvedSinkSitePin;
        private final String resolvedSourceNode;
        private final String resolvedSinkNode;
        private final boolean resolvedWithAlternateSitePin;
        private final int pairCount;
        private final int nullNodeCount;
        private final int limitedCount;
        private final int siteInternalCount;

        private BranchDiagnostics(
            String selectedSourceSitePin,
            String selectedSinkSitePin,
            String sourceNode,
            String sinkNode,
            List<String> sourceCandidateSitePins,
            List<String> sinkCandidateSitePins,
            String resolvedSourceSitePin,
            String resolvedSinkSitePin,
            String resolvedSourceNode,
            String resolvedSinkNode,
            int pairCount,
            int nullNodeCount,
            int limitedCount,
            int siteInternalCount
        ) {
            this.selectedSourceSitePin = selectedSourceSitePin;
            this.selectedSinkSitePin = selectedSinkSitePin;
            this.sourceNode = sourceNode;
            this.sinkNode = sinkNode;
            this.sourceCandidateSitePins = sourceCandidateSitePins;
            this.sinkCandidateSitePins = sinkCandidateSitePins;
            this.resolvedSourceSitePin = resolvedSourceSitePin;
            this.resolvedSinkSitePin = resolvedSinkSitePin;
            this.resolvedSourceNode = resolvedSourceNode;
            this.resolvedSinkNode = resolvedSinkNode;
            this.resolvedWithAlternateSitePin = (
                !resolvedSourceSitePin.isEmpty()
                    && !resolvedSourceSitePin.equals(selectedSourceSitePin)
            )
                || (
                    !resolvedSinkSitePin.isEmpty()
                        && !resolvedSinkSitePin.equals(selectedSinkSitePin)
                );
            this.pairCount = pairCount;
            this.nullNodeCount = nullNodeCount;
            this.limitedCount = limitedCount;
            this.siteInternalCount = siteInternalCount;
        }
    }

    private static final class AlternateBranchWalk {
        private final BranchWalk walk;
        private final SitePinInst resolvedSourcePin;
        private final SitePinInst resolvedSinkPin;
        private final Node resolvedSourceNode;
        private final Node resolvedSinkNode;
        private final List<SitePinInst> sourceCandidates;
        private final List<SitePinInst> sinkCandidates;
        private final int pairCount;
        private final int nullNodeCount;
        private final int limitedCount;
        private final int siteInternalCount;

        private AlternateBranchWalk(
            BranchWalk walk,
            SitePinInst resolvedSourcePin,
            SitePinInst resolvedSinkPin,
            Node resolvedSourceNode,
            Node resolvedSinkNode,
            List<SitePinInst> sourceCandidates,
            List<SitePinInst> sinkCandidates,
            int pairCount,
            int nullNodeCount,
            int limitedCount,
            int siteInternalCount
        ) {
            this.walk = walk;
            this.resolvedSourcePin = resolvedSourcePin;
            this.resolvedSinkPin = resolvedSinkPin;
            this.resolvedSourceNode = resolvedSourceNode;
            this.resolvedSinkNode = resolvedSinkNode;
            this.sourceCandidates = sourceCandidates;
            this.sinkCandidates = sinkCandidates;
            this.pairCount = pairCount;
            this.nullNodeCount = nullNodeCount;
            this.limitedCount = limitedCount;
            this.siteInternalCount = siteInternalCount;
        }

        private static AlternateBranchWalk resolved(
            BranchWalk walk,
            SitePinInst resolvedSourcePin,
            SitePinInst resolvedSinkPin,
            Node resolvedSourceNode,
            Node resolvedSinkNode,
            List<SitePinInst> sourceCandidates,
            List<SitePinInst> sinkCandidates,
            int pairCount,
            int nullNodeCount,
            int limitedCount,
            int siteInternalCount
        ) {
            return new AlternateBranchWalk(
                walk,
                resolvedSourcePin,
                resolvedSinkPin,
                resolvedSourceNode,
                resolvedSinkNode,
                sourceCandidates,
                sinkCandidates,
                pairCount,
                nullNodeCount,
                limitedCount,
                siteInternalCount
            );
        }

        private static AlternateBranchWalk unresolved(
            List<SitePinInst> sourceCandidates,
            List<SitePinInst> sinkCandidates,
            int pairCount,
            int nullNodeCount,
            int limitedCount,
            int siteInternalCount
        ) {
            return new AlternateBranchWalk(
                null,
                null,
                null,
                null,
                null,
                sourceCandidates,
                sinkCandidates,
                pairCount,
                nullNodeCount,
                limitedCount,
                siteInternalCount
            );
        }
    }

    private static final class BranchStep {
        private final Node upstreamNode;
        private final PIP pip;

        private BranchStep(Node upstreamNode, PIP pip) {
            this.upstreamNode = upstreamNode;
            this.pip = pip;
        }
    }

    private static final class RoutedNetGraph {
        private final Map<Node, BranchStep> upstreamByDownstream;
        private final boolean ambiguous;
        private final int pipsInspected;

        private RoutedNetGraph(Net net) {
            Map<Node, BranchStep> steps = new HashMap<>();
            boolean hasAmbiguousStep = false;
            int inspected = 0;
            for (PIP pip : net.getPIPs()) {
                inspected++;
                Node upstreamNode = pip.isReversed() ? pip.getEndNode() : pip.getStartNode();
                Node downstreamNode = pip.isReversed() ? pip.getStartNode() : pip.getEndNode();
                if (upstreamNode == null || downstreamNode == null) {
                    continue;
                }
                BranchStep previous = steps.put(
                    downstreamNode,
                    new BranchStep(upstreamNode, pip)
                );
                if (previous != null && !previous.upstreamNode.equals(upstreamNode)) {
                    hasAmbiguousStep = true;
                }
            }
            this.upstreamByDownstream = Collections.unmodifiableMap(steps);
            this.ambiguous = hasAmbiguousStep;
            this.pipsInspected = inspected;
        }
    }

    private static final class BranchWalk {
        private final List<PIP> pips;
        private final List<Node> nodes;
        private final boolean limited;

        private BranchWalk(List<PIP> pips, List<Node> nodes, boolean limited) {
            this.pips = pips;
            this.nodes = nodes;
            this.limited = limited;
        }

        private static BranchWalk full(List<PIP> pips, List<Node> nodes) {
            return new BranchWalk(pips, nodes, false);
        }

        private static BranchWalk limited(List<PIP> pips, List<Node> nodes) {
            return new BranchWalk(pips, nodes, true);
        }
    }
}
