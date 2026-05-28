package com.fpl26.rw;

import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

final class CandidateGroupEnrichmentEngine {
    private final CandidateGroupMapper mapper = new CandidateGroupMapper();
    private final PlacementGeometryService geometryService = new PlacementGeometryService();
    private final RouteBranchFeatureService routeBranchService = new RouteBranchFeatureService();
    private final FanoutFeatureService fanoutService = new FanoutFeatureService();
    private final RoutePressureService routePressureService = new RoutePressureService();
    private final CongestionOverlapService overlapService = new CongestionOverlapService();

    CandidateGroupResult enrich(Design design, CandidateGroupRequest request) {
        List<GroupMapping> groups = mapper.mapGroups(design, request.groups);
        Summary summary = mapper.summarize(groups);
        if (request.mappingOnly) {
            return new CandidateGroupResult(groups, summary, null);
        }
        return new CandidateGroupResult(
            groups,
            summary,
            enrichGroups(design, request, groups)
        );
    }

    private CandidateGroupEnrichmentResult enrichGroups(
        Design design,
        CandidateGroupRequest request,
        List<GroupMapping> groups
    ) {
        EnrichmentOptions options = request.options;
        List<GeometryResult> geometries = new ArrayList<>();
        List<RouteBranchResult> routeBranchResults = new ArrayList<>();
        List<FanoutResult> fanoutResults = new ArrayList<>();
        List<OverlapResult> overlapResults = new ArrayList<>();
        Map<Net, RoutedNetGraph> routedNetGraphs = new HashMap<>();
        for (GroupMapping group : groups) {
            GeometryResult geometry = geometryService.compute(design, group, options);
            geometries.add(geometry);
            RouteBranchResult routeBranches = routeBranchService.compute(
                design,
                group,
                routedNetGraphs,
                options
            );
            routeBranchResults.add(routeBranches);
            fanoutResults.add(fanoutService.compute(
                group,
                routeBranches,
                request.highFanoutMin,
                options
            ));
        }
        RoutePressureSummary routePressure = routePressureService.forCheckpoint(
            design,
            request.checkpointPath,
            request.expectedByteCount,
            request.expectedSha256,
            options
        );
        for (int index = 0; index < groups.size(); index++) {
            overlapResults.add(overlapService.compute(
                groups.get(index),
                routeBranchResults.get(index),
                request.vivadoCongestionSummary,
                routePressure,
                options
            ));
        }
        return new CandidateGroupEnrichmentResult(
            geometries,
            routeBranchResults,
            fanoutResults,
            routePressure,
            overlapResults
        );
    }
}
