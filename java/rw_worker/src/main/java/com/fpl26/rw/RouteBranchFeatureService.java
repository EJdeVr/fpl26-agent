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
    private static final BranchGeometryService BRANCH_GEOMETRY_SERVICE =
        new BranchGeometryService();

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
    WorstPathRouteResult computeWorstPathRoute(
            Design design,
            DcpAnalysisCache analysisCache,
            GroupMapping group,
            SeedPathInput seedPath,
            EnrichmentOptions options
        ) {
            WorstPathRouteResult result = new WorstPathRouteResult(
                seedPath.pathId,
                seedPath.pathRank
            );
            Map<BranchKey, BranchAccumulator> branchesByKey = new LinkedHashMap<>();
            for (RouteBranchObservation observation : group.input.routeBranchObservations) {
                if (observation.pathRank != seedPath.pathRank) {
                    continue;
                }
                result.branchObservationCount++;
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
            if (result.branchObservationCount == 0) {
                throw new IllegalArgumentException(
                    group.input.candidateGroupId
                        + " has no route branch observations for selected seed path rank "
                        + seedPath.pathRank
                );
            }
            Set<String> uniqueRoutePips = new LinkedHashSet<>();
            Set<String> uniqueRouteTiles = new LinkedHashSet<>();
            double maxDetourRatio = 1.0;
            for (BranchAccumulator branch : branchesByKey.values()) {
                RouteBranchComputation computation = computeRouteBranchEvidence(
                    design,
                    analysisCache,
                    group,
                    branch,
                    options.maxNetPipsForBranchGeometry,
                    options.maxBranchWalkPips
                );
                if (computation.evidence != null) {
                    RouteBranchEvidence evidence = computation.evidence;
                    result.resolvedBranchCount++;
                    uniqueRoutePips.addAll(evidence.routePipKeys);
                    uniqueRouteTiles.addAll(evidence.routeTileKeys);
                    result.routedLengthTiles += evidence.routedLengthTiles;
                    maxDetourRatio = Math.max(maxDetourRatio, evidence.detourRatio);
                    result.maxBranchFanout = Math.max(result.maxBranchFanout, evidence.fanout);
                } else if (computation.diagnostic != null) {
                    result.diagnostics.add(computation.diagnostic);
                }
            }
            if (result.resolvedBranchCount == 0) {
                throw new IllegalArgumentException(
                    group.input.candidateGroupId
                        + " could not resolve any worst-path route branches for seed path "
                        + seedPath.pathId
                );
            }
            result.routePipCount = uniqueRoutePips.size();
            result.routeTileCount = uniqueRouteTiles.size();
            result.detourRatio = maxDetourRatio;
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
            BranchGeometry geometry = BRANCH_GEOMETRY_SERVICE.computeResolvedPins(
                design,
                analysisCache,
                key.netName,
                key.sourcePinName,
                key.sinkPinName,
                sourcePin.sitePin,
                sinkPin.sitePin,
                sourcePin.mode,
                sinkPin.mode,
                maxNetPipsForBranchGeometry,
                maxBranchWalkPips
            );
            int netPipCount = geometry.netPipCount;
            if (BranchGeometry.STATUS_RESOLVED.equals(geometry.status)) {
                return RouteBranchComputation.evidence(
                    new RouteBranchEvidence(
                        key.netName,
                        key.sourcePinName,
                        key.sinkPinName,
                        fanout,
                        branch.appearsInPathCount,
                        branch.representativePathRank,
                        normalizedRepresentativeNetIndex(branch),
                        geometry.routedLengthTiles,
                        geometry.directDistanceTiles,
                        geometry.detourRatio,
                        geometry.routeTileKeys,
                        geometry.routePipKeys,
                        geometry.routePipCoordinatesByKey,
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
            if (BranchGeometry.STATUS_PARTIAL.equals(geometry.status)) {
                String routeGeometryStatus = routeGeometryStatus(geometry.reason);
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
                    geometry.walk == null ? 0 : geometry.walk.pips.size(),
                    routeGeometryStatus,
                    geometry.reason
                );
                RouteBranchDiagnostic diagnostic = routeDiagnostic(
                    group,
                    branch,
                    routeBranchDiagnosticReason(geometry.reason),
                    netPipCount,
                    maxNetPipsForBranchGeometry,
                    maxBranchWalkPips,
                    geometry.walk == null ? 0 : geometry.walk.pips.size()
                );
                return RouteBranchComputation.fallback(fallback, diagnostic);
            }
            return RouteBranchComputation.diagnostic(
                routeDiagnostic(group, branch, routeBranchDiagnosticReason(geometry.reason))
            );
        }

    private static String routeGeometryStatus(String reason) {
            if ("net_pip_limit_exceeded".equals(reason)) {
                return "net_pip_limited";
            }
            if ("branch_walk_pip_limit_exceeded".equals(reason)) {
                return "branch_walk_limited";
            }
            return "route_geometry_unavailable";
        }

    private static String routeBranchDiagnosticReason(String reason) {
            if ("source_pin_unresolved".equals(reason)) {
                return "source_pin_not_resolved";
            }
            if ("sink_pin_unresolved".equals(reason)) {
                return "sink_pin_not_resolved";
            }
            if ("source_unresolved".equals(reason)) {
                return "source_connected_node_unavailable";
            }
            if ("sink_unresolved".equals(reason)) {
                return "sink_connected_node_unavailable";
            }
            if ("ambiguous_routed_graph".equals(reason)) {
                return "ambiguous_routed_graph";
            }
            if ("branch_walk_pip_limit_exceeded".equals(reason)) {
                return "branch_walk_pip_limit_exceeded";
            }
            if ("net_pip_limit_exceeded".equals(reason)) {
                return "net_pip_limit_exceeded";
            }
            if ("branch_walk_unavailable".equals(reason)) {
                return "branch_walk_unavailable";
            }
            return reason == null || reason.isBlank() ? "route_geometry_unavailable" : reason;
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
            if (wantOutPin) {
                SitePinInst source = net.getSource();
                if (isUsableNetPin(net, source, true)) {
                    return new RoutePinResolution(source, "", "net_source_pin");
                }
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
}
