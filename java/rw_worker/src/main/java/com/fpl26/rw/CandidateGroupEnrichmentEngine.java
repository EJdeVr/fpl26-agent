package com.fpl26.rw;

import com.xilinx.rapidwright.design.Design;

import java.util.ArrayList;
import java.util.List;

final class CandidateGroupEnrichmentEngine {
    private final CandidateGroupMapper mapper = new CandidateGroupMapper();
    private final PlacementGeometryService geometryService = new PlacementGeometryService();
    private final RouteBranchFeatureService routeBranchService = new RouteBranchFeatureService();
    private final FanoutFeatureService fanoutService = new FanoutFeatureService();
    private final CongestionOverlapService overlapService = new CongestionOverlapService();

    CandidateGroupResult enrich(
        Design design,
        DcpAnalysisCache analysisCache,
        CandidateGroupRequest request
    ) {
        List<GroupMapping> groups = mapper.mapGroups(design, analysisCache, request.groups);
        Summary summary = mapper.summarize(groups);
        if (request.mappingOnly) {
            return new CandidateGroupResult(groups, summary, null);
        }
        return new CandidateGroupResult(
            groups,
            summary,
            enrichGroups(design, analysisCache, request, groups)
        );
    }

    private CandidateGroupEnrichmentResult enrichGroups(
        Design design,
        DcpAnalysisCache analysisCache,
        CandidateGroupRequest request,
        List<GroupMapping> groups
    ) {
        EnrichmentOptions options = request.options;
        List<GeometryResult> geometries = new ArrayList<>();
        List<GeometryResult> worstPathGeometries = new ArrayList<>();
        List<RouteBranchResult> routeBranchResults = new ArrayList<>();
        List<WorstPathRouteResult> worstPathRouteResults = new ArrayList<>();
        List<FanoutResult> fanoutResults = new ArrayList<>();
        List<OverlapResult> overlapResults = new ArrayList<>();
        for (GroupMapping group : groups) {
            SeedPathInput worstSeedPath = selectWorstSeedPath(group);
            GeometryResult geometry = geometryService.compute(
                design,
                analysisCache,
                group,
                options
            );
            geometries.add(geometry);
            worstPathGeometries.add(
                geometryService.computeForSeedPath(
                    design,
                    analysisCache,
                    group,
                    worstSeedPath,
                    options
                )
            );
            RouteBranchResult routeBranches = routeBranchService.compute(
                design,
                analysisCache,
                group,
                options
            );
            routeBranchResults.add(routeBranches);
            worstPathRouteResults.add(
                routeBranchService.computeWorstPathRoute(
                    design,
                    analysisCache,
                    group,
                    worstSeedPath,
                    options
                )
            );
            fanoutResults.add(fanoutService.compute(
                group,
                routeBranches,
                request.highFanoutMin,
                options
            ));
        }
        for (int index = 0; index < groups.size(); index++) {
            overlapResults.add(overlapService.compute(
                groups.get(index),
                routeBranchResults.get(index),
                options
            ));
        }
        return new CandidateGroupEnrichmentResult(
            geometries,
            worstPathGeometries,
            routeBranchResults,
            worstPathRouteResults,
            fanoutResults,
            overlapResults,
            analysisCache.snapshotMetrics()
        );
    }

    private static SeedPathInput selectWorstSeedPath(GroupMapping group) {
        if (group.input.coveredSeedPaths.isEmpty()) {
            throw new IllegalArgumentException(
                group.input.candidateGroupId + " has no covered seed paths for worst-path enrichment"
            );
        }
        if (group.input.seedPathId != null && !group.input.seedPathId.isBlank()) {
            for (SeedPathInput seedPath : group.input.coveredSeedPaths) {
                if (group.input.seedPathId.equals(seedPath.pathId)) {
                    return seedPath;
                }
            }
            throw new IllegalArgumentException(
                group.input.candidateGroupId
                    + " selected seed_path_id is not in covered_seed_paths: "
                    + group.input.seedPathId
            );
        }
        SeedPathInput best = null;
        for (SeedPathInput seedPath : group.input.coveredSeedPaths) {
            if (best == null || seedPath.pathRank < best.pathRank) {
                best = seedPath;
            }
        }
        return best;
    }
}
