package com.fpl26.rw;
import static com.fpl26.rw.CandidateGroupConstants.*;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SiteInst;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.device.Node;
import com.xilinx.rapidwright.device.PIP;
import com.xilinx.rapidwright.device.Site;
import com.xilinx.rapidwright.device.Tile;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
final class RouteBranchFeatureService {
    RouteBranchResult compute(
            Design design,
            DcpAnalysisCache analysisCache,
            GroupMapping group,
            EnrichmentOptions options
        ) {
            RouteBranchResult result = new RouteBranchResult();
            result.candidateEvaluationLimit = options.routeBranchCandidateEvaluationLimit;
            result.maxEmittedBranches = options.maxEmittedRouteBranchesPerGroup;
            result.diagnosticEmitLimit = options.routeBranchDiagnosticEmitLimit;
            result.maxNetPipsForBranchGeometry = options.maxNetPipsForBranchGeometry;
            result.maxBranchWalkPips = options.maxBranchWalkPips;
            Map<BranchKey, BranchAccumulator> branchesByKey = new LinkedHashMap<>();
            for (RouteBranchObservation observation : group.input.routeBranchObservations) {
                BranchKey key = new BranchKey(
                    observation.netName,
                    observation.sourcePinName,
                    observation.sinkPinName
                );
                BranchAccumulator accumulator = branchesByKey.get(key);
                if (accumulator == null) {
                    accumulator = new BranchAccumulator(key);
                    branchesByKey.put(key, accumulator);
                }
                accumulator.appearsInPathCount++;
                accumulator.representativePathRank = Math.min(
                    accumulator.representativePathRank,
                    observation.pathRank
                );
                accumulator.representativeNetIndex = Math.min(
                    accumulator.representativeNetIndex,
                    observation.netIndex
                );
            }
            result.branchCandidateCount = branchesByKey.size();
            List<BranchAccumulator> rankedCandidates = new ArrayList<>(branchesByKey.values());
            rankedCandidates.sort(routeBranchCandidateComparator());
            result.candidateEvaluationCount = Math.min(
                options.routeBranchCandidateEvaluationLimit,
                rankedCandidates.size()
            );
            result.candidateOmittedBeforeEvaluationCount =
                rankedCandidates.size() - result.candidateEvaluationCount;
            List<RouteBranchEvidence> computedBranches = new ArrayList<>();
            for (int index = 0; index < result.candidateEvaluationCount; index++) {
                BranchAccumulator branch = rankedCandidates.get(index);
                RouteBranchComputation computation = computeRouteBranchEvidence(
                    design,
                    analysisCache,
                    group,
                    branch,
                    options.maxNetPipsForBranchGeometry,
                    options.maxBranchWalkPips
                );
                if (computation.evidence != null) {
                    computedBranches.add(computation.evidence);
                } else if (computation.fallback != null) {
                    result.geometryFallbacks.add(computation.fallback);
                    result.addDiagnostic(computation.diagnostic);
                } else {
                    result.addDiagnostic(computation.diagnostic);
                }
            }
            result.computedBranchCount = computedBranches.size();
            result.partialRouteGeometryBranchCount = result.geometryFallbacks.size();
            result.netPipLimitedBranchCount = countRouteGeometryFallbacks(
                result.geometryFallbacks,
                "net_pip_limited"
            );
            result.branchWalkLimitedBranchCount = countRouteGeometryFallbacks(
                result.geometryFallbacks,
                "branch_walk_limited"
            );
            result.evaluatedUnavailableCount =
                result.candidateEvaluationCount
                    - result.computedBranchCount
                    - result.partialRouteGeometryBranchCount;
            for (int index = result.candidateEvaluationCount; index < rankedCandidates.size(); index++) {
                BranchAccumulator branch = rankedCandidates.get(index);
                result.addDiagnostic(
                    new RouteBranchDiagnostic(
                        group.input.candidateGroupId,
                        branch.key.netName,
                        branch.key.sourcePinName,
                        branch.key.sinkPinName,
                        "route_branch_candidate_evaluation_window_omitted",
                        true,
                        branch.appearsInPathCount,
                        normalizedRepresentativePathRank(branch),
                        normalizedRepresentativeNetIndex(branch)
                    )
                );
            }
            computedBranches.sort(
                Comparator.comparingInt((RouteBranchEvidence branch) -> branch.appearsInPathCount)
                    .reversed()
                    .thenComparingInt(branch -> branch.representativePathRank)
                    .thenComparing(
                        Comparator.comparingDouble((RouteBranchEvidence branch) -> branch.detourRatio)
                            .reversed()
                    )
                    .thenComparingInt(branch -> branch.representativeNetIndex)
                    .thenComparing(branch -> branch.netName)
                    .thenComparing(branch -> branch.sourcePinName)
                    .thenComparing(branch -> branch.sinkPinName)
            );
            int limit = Math.min(options.maxEmittedRouteBranchesPerGroup, computedBranches.size());
            result.computedBranchOmittedByEmitCapCount = computedBranches.size() - limit;
            for (int index = 0; index < limit; index++) {
                RouteBranchEvidence branch = computedBranches.get(index);
                branch.branchIndex = index + 1;
                result.branches.add(branch);
            }
            for (int index = limit; index < computedBranches.size(); index++) {
                RouteBranchEvidence branch = computedBranches.get(index);
                result.addDiagnostic(
                    new RouteBranchDiagnostic(
                        group.input.candidateGroupId,
                        branch.netName,
                        branch.sourcePinName,
                        branch.sinkPinName,
                        "route_branch_cap_omitted",
                        true,
                        branch.appearsInPathCount,
                        branch.representativePathRank,
                        branch.representativeNetIndex
                    )
                );
            }
            result.diagnostics.sort(
                Comparator.comparing((RouteBranchDiagnostic diagnostic) -> diagnostic.candidateGroupId)
                    .thenComparing(diagnostic -> diagnostic.netName)
                    .thenComparing(diagnostic -> diagnostic.sourcePinName)
                    .thenComparing(diagnostic -> diagnostic.sinkPinName)
                    .thenComparing(diagnostic -> diagnostic.reason)
            );
            result.geometryFallbacks.sort(
                Comparator.comparing((RouteBranchGeometryFallback fallback) -> fallback.netName)
                    .thenComparing(fallback -> fallback.sourcePinName)
                    .thenComparing(fallback -> fallback.sinkPinName)
                    .thenComparing(fallback -> fallback.routeGeometryStatus)
            );
            return result;
        }
    private static int countRouteGeometryFallbacks(
            List<RouteBranchGeometryFallback> fallbacks,
            String status
        ) {
            int count = 0;
            for (RouteBranchGeometryFallback fallback : fallbacks) {
                if (status.equals(fallback.routeGeometryStatus)) {
                    count++;
                }
            }
            return count;
        }
    private static Comparator<BranchAccumulator> routeBranchCandidateComparator() {
            return Comparator.comparingInt((BranchAccumulator branch) -> branch.appearsInPathCount)
                .reversed()
                .thenComparingInt(RouteBranchFeatureService::normalizedRepresentativePathRank)
                .thenComparingInt(RouteBranchFeatureService::normalizedRepresentativeNetIndex)
                .thenComparing(branch -> branch.key.netName)
                .thenComparing(branch -> branch.key.sourcePinName)
                .thenComparing(branch -> branch.key.sinkPinName);
        }
    private static int normalizedRepresentativePathRank(BranchAccumulator branch) {
            return branch.representativePathRank == Integer.MAX_VALUE
                ? 0
                : branch.representativePathRank;
        }
    private static int normalizedRepresentativeNetIndex(BranchAccumulator branch) {
            return branch.representativeNetIndex == Integer.MAX_VALUE
                ? 0
                : branch.representativeNetIndex;
        }
    private static RouteBranchComputation computeRouteBranchEvidence(
            Design design,
            DcpAnalysisCache analysisCache,
            GroupMapping group,
            BranchAccumulator branch,
            int maxNetPipsForBranchGeometry,
            int maxBranchWalkPips
        ) {
            BranchKey key = branch.key;
            Net net = group.resolvedNetsByName.get(key.netName);
            if (net == null) {
                return RouteBranchComputation.diagnostic(
                    routeDiagnostic(group, branch, "net_not_resolved")
                );
            }
            RoutePinResolution sourcePin = resolveBranchPin(
                design,
                analysisCache,
                net,
                group,
                key.sourcePinName,
                true
            );
            if (sourcePin.sitePin == null) {
                return RouteBranchComputation.diagnostic(
                    routeDiagnostic(group, branch, "source_" + sourcePin.reason)
                );
            }
            RoutePinResolution sinkPin = resolveBranchPin(
                design,
                analysisCache,
                net,
                group,
                key.sinkPinName,
                false
            );
            if (sinkPin.sitePin == null) {
                return RouteBranchComputation.diagnostic(
                    routeDiagnostic(group, branch, "sink_" + sinkPin.reason)
                );
            }
            Tile sourceTile = sourcePin.sitePin.getTile();
            if (sourceTile == null) {
                return RouteBranchComputation.diagnostic(
                    routeDiagnostic(group, branch, "source_pin_tile_unavailable")
                );
            }
            Tile sinkTile = sinkPin.sitePin.getTile();
            if (sinkTile == null) {
                return RouteBranchComputation.diagnostic(
                    routeDiagnostic(group, branch, "sink_pin_tile_unavailable")
                );
            }
            int fanout = Math.max(0, net.getFanOut());
            boolean clockLike = net.isClockNet();
            List<PIP> pips = net.getPIPs();
            int netPipCount = pips == null ? 0 : pips.size();
            if (pips == null || pips.isEmpty()) {
                Set<String> routeTileKeys = new LinkedHashSet<>();
                routeTileKeys.add(CandidateGroupMapper.tileKey(sourceTile));
                routeTileKeys.add(CandidateGroupMapper.tileKey(sinkTile));
                int directDistance = sourceTile.getManhattanDistance(sinkTile);
                return RouteBranchComputation.evidence(
                    new RouteBranchEvidence(
                        key.netName,
                        key.sourcePinName,
                        key.sinkPinName,
                        fanout,
                        branch.appearsInPathCount,
                        branch.representativePathRank,
                        normalizedRepresentativeNetIndex(branch),
                        0,
                        directDistance,
                        1.0,
                        CandidateGroupMapper.sortedList(routeTileKeys),
                        Collections.emptyList(),
                        Collections.emptyMap(),
                        clockLike,
                        sourcePin.mode,
                        sinkPin.mode,
                        "full",
                        "full",
                        netPipCount,
                        maxNetPipsForBranchGeometry,
                        maxBranchWalkPips
                    )
                );
            }
            if (netPipCount > maxNetPipsForBranchGeometry) {
                RouteBranchGeometryFallback fallback = routeGeometryFallback(
                    key,
                    branch,
                    fanout,
                    clockLike,
                    sourcePin.mode,
                    sinkPin.mode,
                    sourceTile,
                    sinkTile,
                    netPipCount,
                    maxNetPipsForBranchGeometry,
                    maxBranchWalkPips,
                    0,
                    "net_pip_limited",
                    "net_pip_limit_exceeded"
                );
                RouteBranchDiagnostic diagnostic = routeDiagnostic(
                    group,
                    branch,
                    "net_pip_limit_exceeded",
                    netPipCount,
                    maxNetPipsForBranchGeometry,
                    maxBranchWalkPips,
                    0
                );
                return RouteBranchComputation.fallback(fallback, diagnostic);
            }
            RoutedNetGraph graph = analysisCache.routedNetGraph(net);
            if (graph == null) {
                return RouteBranchComputation.diagnostic(
                    routeDiagnostic(group, branch, "routed_graph_unavailable")
                );
            }
            if (graph.ambiguous) {
                return RouteBranchComputation.diagnostic(
                    routeDiagnostic(group, branch, "ambiguous_routed_graph")
                );
            }
            Node sourceNode = sourcePin.sitePin.getConnectedNode();
            if (sourceNode == null) {
                return RouteBranchComputation.diagnostic(
                    routeDiagnostic(group, branch, "source_connected_node_unavailable")
                );
            }
            Node sinkNode = sinkPin.sitePin.getConnectedNode();
            if (sinkNode == null) {
                return RouteBranchComputation.diagnostic(
                    routeDiagnostic(group, branch, "sink_connected_node_unavailable")
                );
            }
            BranchWalk walk = routedBranchWalk(graph, sourceNode, sinkNode, maxBranchWalkPips);
            if (walk == null) {
                return RouteBranchComputation.diagnostic(
                    routeDiagnostic(group, branch, "branch_walk_unavailable")
                );
            }
            if (walk.limited) {
                RouteBranchGeometryFallback fallback = routeGeometryFallback(
                    key,
                    branch,
                    fanout,
                    clockLike,
                    sourcePin.mode,
                    sinkPin.mode,
                    sourceTile,
                    sinkTile,
                    netPipCount,
                    maxNetPipsForBranchGeometry,
                    maxBranchWalkPips,
                    walk.pips.size(),
                    "branch_walk_limited",
                    walk.reason
                );
                RouteBranchDiagnostic diagnostic = routeDiagnostic(
                    group,
                    branch,
                    "branch_walk_pip_limit_exceeded",
                    netPipCount,
                    maxNetPipsForBranchGeometry,
                    maxBranchWalkPips,
                    walk.pips.size()
                );
                return RouteBranchComputation.fallback(fallback, diagnostic);
            }
            Set<String> routeTileKeys = new LinkedHashSet<>();
            routeTileKeys.add(CandidateGroupMapper.tileKey(sourceTile));
            routeTileKeys.add(CandidateGroupMapper.tileKey(sinkTile));
            Set<String> routePipKeys = new LinkedHashSet<>();
            Map<String, Coordinate> routePipCoordinatesByKey = new LinkedHashMap<>();
            for (Node node : walk.nodes) {
                Tile tile = node == null ? null : node.getTile();
                if (tile != null) {
                    routeTileKeys.add(CandidateGroupMapper.tileKey(tile));
                }
            }
            for (PIP pip : walk.pips) {
                String pipKey = CandidateGroupMapper.pipKey(pip);
                routePipKeys.add(pipKey);
                Tile tile = pip.getTile();
                if (tile != null) {
                    routeTileKeys.add(CandidateGroupMapper.tileKey(tile));
                    routePipCoordinatesByKey.put(pipKey, CandidateGroupMapper.coordinateFromTile(tile));
                }
            }
            int directDistance = sourceTile.getManhattanDistance(sinkTile);
            int routedLength = walk.routedPathLength;
            double detourRatio =
                routedLength == 0
                    ? 1.0
                    : Math.max(1.0, (double) routedLength / (double) Math.max(1, directDistance));
            return RouteBranchComputation.evidence(
                new RouteBranchEvidence(
                    key.netName,
                    key.sourcePinName,
                    key.sinkPinName,
                    fanout,
                    branch.appearsInPathCount,
                    branch.representativePathRank,
                    normalizedRepresentativeNetIndex(branch),
                    routedLength,
                    directDistance,
                    detourRatio,
                    CandidateGroupMapper.sortedList(routeTileKeys),
                    CandidateGroupMapper.sortedList(routePipKeys),
                    CandidateGroupMapper.sortedCoordinateMap(routePipCoordinatesByKey),
                    clockLike,
                    sourcePin.mode,
                    sinkPin.mode,
                    "full",
                    "full",
                    netPipCount,
                    maxNetPipsForBranchGeometry,
                    maxBranchWalkPips
                )
            );
        }
    private static RouteBranchDiagnostic routeDiagnostic(
            GroupMapping group,
            BranchAccumulator branch,
            String reason
        ) {
            return new RouteBranchDiagnostic(
                group.input.candidateGroupId,
                branch.key.netName,
                branch.key.sourcePinName,
                branch.key.sinkPinName,
                reason,
                true,
                branch.appearsInPathCount,
                branch.representativePathRank == Integer.MAX_VALUE
                    ? 0
                    : branch.representativePathRank,
                normalizedRepresentativeNetIndex(branch)
            );
        }
    private static RouteBranchDiagnostic routeDiagnostic(
            GroupMapping group,
            BranchAccumulator branch,
            String reason,
            int netPipCount,
            int maxNetPipsForBranchGeometry,
            int maxBranchWalkPips,
            int visitedWalkPipCount
        ) {
            return new RouteBranchDiagnostic(
                group.input.candidateGroupId,
                branch.key.netName,
                branch.key.sourcePinName,
                branch.key.sinkPinName,
                reason,
                true,
                branch.appearsInPathCount,
                branch.representativePathRank == Integer.MAX_VALUE
                    ? 0
                    : branch.representativePathRank,
                normalizedRepresentativeNetIndex(branch),
                netPipCount,
                maxNetPipsForBranchGeometry,
                maxBranchWalkPips,
                visitedWalkPipCount
            );
        }
    private static RouteBranchGeometryFallback routeGeometryFallback(
            BranchKey key,
            BranchAccumulator branch,
            int fanout,
            boolean clockLike,
            String sourcePinResolutionMode,
            String sinkPinResolutionMode,
            Tile sourceTile,
            Tile sinkTile,
            int netPipCount,
            int maxNetPipsForBranchGeometry,
            int maxBranchWalkPips,
            int visitedWalkPipCount,
            String routeGeometryStatus,
            String reason
        ) {
            Set<String> endpointTileKeys = new LinkedHashSet<>();
            endpointTileKeys.add(CandidateGroupMapper.tileKey(sourceTile));
            endpointTileKeys.add(CandidateGroupMapper.tileKey(sinkTile));
            return new RouteBranchGeometryFallback(
                key.netName,
                key.sourcePinName,
                key.sinkPinName,
                fanout,
                branch.appearsInPathCount,
                normalizedRepresentativePathRank(branch),
                normalizedRepresentativeNetIndex(branch),
                sourceTile.getManhattanDistance(sinkTile),
                CandidateGroupMapper.sortedList(endpointTileKeys),
                clockLike,
                sourcePinResolutionMode,
                sinkPinResolutionMode,
                netPipCount,
                maxNetPipsForBranchGeometry,
                maxBranchWalkPips,
                visitedWalkPipCount,
                routeGeometryStatus,
                reason
            );
        }
    private static RoutePinResolution resolveBranchPin(
            Design design,
            DcpAnalysisCache analysisCache,
            Net net,
            GroupMapping group,
            String pinName,
            boolean wantOutPin
        ) {
            if (pinName == null || pinName.isBlank()) {
                return new RoutePinResolution(null, "pin_not_resolved", "empty_pin_name");
            }
            SitePinInst mapped = group.resolvedPinsByName.get(pinName);
            if (mapped != null && isNetPin(net, mapped) && mapped.isOutPin() == wantOutPin) {
                return new RoutePinResolution(mapped, "", "mapping_bridge_exact_pin");
            }
            SitePinInst fromVivado = sitePinFromVivadoPinOnNet(
                design,
                analysisCache,
                net,
                pinName,
                wantOutPin
            );
            if (fromVivado != null) {
                return new RoutePinResolution(fromVivado, "", "net_specific_logical_pin");
            }
            UniquePinResolution uniqueCellPin = uniqueSitePinForCellOnNet(
                design,
                analysisCache,
                net,
                pinName,
                wantOutPin
            );
            if (uniqueCellPin.sitePin != null) {
                return new RoutePinResolution(uniqueCellPin.sitePin, "", "unique_cell_net_pin");
            }
            if (uniqueCellPin.reason != null) {
                return new RoutePinResolution(null, uniqueCellPin.reason, "unresolved");
            }
            if (mapped == null) {
                return new RoutePinResolution(null, "pin_not_resolved", "unresolved");
            }
            if (mapped.isOutPin() != wantOutPin) {
                return new RoutePinResolution(null, "pin_direction_mismatch", "unresolved");
            }
            return new RoutePinResolution(null, "pin_not_on_branch_net", "unresolved");
        }
    private static SitePinInst sitePinFromVivadoPinOnNet(
            Design design,
            DcpAnalysisCache analysisCache,
            Net net,
            String pinName,
            boolean wantOutPin
        ) {
            String cellName = CandidateGroupMapper.cellNameFromPin(pinName);
            String logicalPinName = logicalPinNameFromPin(pinName);
            Cell cell = cellName == null ? null : analysisCache.cellByName(design, cellName);
            if (cell != null && logicalPinName != null) {
                SitePinInst fromCell = CandidateGroupMapper.safeSitePinFromLogicalPin(cell, logicalPinName);
                if (isUsableNetPin(net, fromCell, wantOutPin)) {
                    return fromCell;
                }
                SitePinInst fromPhysical = CandidateGroupMapper.sitePinFromPhysicalMapping(cell, logicalPinName);
                if (isUsableNetPin(net, fromPhysical, wantOutPin)) {
                    return fromPhysical;
                }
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
    private static UniquePinResolution uniqueSitePinForCellOnNet(
            Design design,
            DcpAnalysisCache analysisCache,
            Net net,
            String vivadoPinName,
            boolean wantOutPin
        ) {
            String cellName = CandidateGroupMapper.cellNameFromPin(vivadoPinName);
            Cell cell = cellName == null ? null : analysisCache.cellByName(design, cellName);
            if (cell == null || cell.getSiteInst() == null) {
                return new UniquePinResolution(null, null);
            }
            SitePinInst match = null;
            for (SitePinInst candidate : net.getPins()) {
                if (
                    cell.getSiteInst().equals(candidate.getSiteInst())
                        && candidate.isOutPin() == wantOutPin
                ) {
                    if (match != null && !match.equals(candidate)) {
                        return new UniquePinResolution(null, "ambiguous_cell_net_pin");
                    }
                    match = candidate;
                }
            }
            return new UniquePinResolution(match, null);
        }
    private static boolean isUsableNetPin(Net net, SitePinInst pin, boolean wantOutPin) {
            return isNetPin(net, pin) && pin.isOutPin() == wantOutPin;
        }
    private static boolean isNetPin(Net net, SitePinInst pin) {
            return net != null && pin != null && net.equals(pin.getNet());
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
                if (step == null) {
                    return null;
                }
                Node upstreamNode = step.upstreamNode;
                if (
                    upstreamNode == null
                        || currentNode.getTile() == null
                        || upstreamNode.getTile() == null
                ) {
                    return null;
                }
                routedPathLength += currentNode.getTile().getManhattanDistance(upstreamNode.getTile());
                pips.add(step.pip);
                currentNode = upstreamNode;
                nodes.add(currentNode);
            }
            return BranchWalk.full(pips, nodes, routedPathLength);
        }
}
