package com.fpl26.rw;

import static com.fpl26.rw.CandidateGroupConstants.*;

import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;

final class CandidateGroupJsonWriter {
    String buildMappingReportFields(CandidateGroupRequest request, CandidateGroupResult result) {
        StringBuilder builder = new StringBuilder();
        appendStringField(builder, "schema_version", MAPPING_SCHEMA_VERSION);
        appendStringField(builder, "source", SOURCE);
        appendStringField(builder, "target_clock", request.targetClock);
        appendCheckpointIdentity(
            builder,
            request.checkpointPath,
            request.expectedByteCount,
            request.expectedSha256
        );
        appendIntField(builder, "candidate_group_count", result.groups.size());
        appendFieldName(builder, "candidate_groups");
        builder.append("[");
        for (int index = 0; index < result.groups.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            appendGroup(builder, result.groups.get(index));
        }
        builder.append("]");
        appendSummary(builder, result.summary);
        return builder.toString();
    }

    String buildEnrichmentFields(
        CandidateGroupRequest request,
        CandidateGroupResult result,
        String mappingReportFields
    ) {
        CandidateGroupEnrichmentResult enrichment = result.enrichment;
        if (enrichment == null) {
            throw new IllegalArgumentException("enrichment result is required");
        }
        EnrichmentOptions options = request.options;
        List<GroupMapping> groups = result.groups;
        List<GeometryResult> geometries = enrichment.geometries;
        List<GeometryResult> worstPathGeometries = enrichment.worstPathGeometries;
        List<RouteBranchResult> routeBranchResults = enrichment.routeBranchResults;
        List<WorstPathRouteResult> worstPathRouteResults = enrichment.worstPathRouteResults;
        List<FanoutResult> fanoutResults = enrichment.fanoutResults;
        List<OverlapResult> overlapResults = enrichment.overlapResults;
        int groupsWithCompleteEndpointGeometry = 0;
        int groupsWithGeometryDiagnostics = 0;
        int groupsWithRouteBranches = 0;
        int groupsWithHotNets = 0;
        int totalRouteBranches = 0;
        int totalRouteBranchDiagnostics = 0;
        int totalRouteBranchCandidates = 0;
        int groupsWithRouteBranchEvaluationLimit = 0;
        int totalRouteBranchCandidateEvaluationCount = 0;
        int totalRouteBranchCandidatesOmittedBeforeEvaluation = 0;
        int totalRouteBranchComputedBranches = 0;
        int totalRouteBranchComputedOmittedByEmitCap = 0;
        int groupsWithRouteGeometryLimit = 0;
        int totalFullRouteGeometryBranches = 0;
        int totalPartialRouteGeometryBranches = 0;
        int totalNetPipLimitedBranches = 0;
        int totalBranchWalkLimitedBranches = 0;
        int totalRouteGeometryUnavailableBranches = 0;
        int totalRouteBranchDiagnosticsOmittedByCap = 0;
        int totalHotNets = 0;
        int totalFanoutDiagnostics = 0;
        int groupsWithHotNetEvaluationLimit = 0;
        int groupsWithSinkScanLimit = 0;
        int totalHotNetCandidateCount = 0;
        int totalHotNetEvaluationCount = 0;
        int totalHotNetsOmittedBeforeSinkScan = 0;
        int totalComputedHotNetsOmittedByEmitCap = 0;
        int totalSinkScanExactHotNets = 0;
        int totalSinkScanSampledHotNets = 0;
        int totalSinkScanSkippedHotNets = 0;
        int totalSinkScanUnavailableHotNets = 0;
        int totalFanoutDiagnosticsOmittedByCap = 0;
        for (int index = 0; index < groups.size(); index++) {
            GeometryResult geometry = geometries.get(index);
            RouteBranchResult routeBranches = routeBranchResults.get(index);
            FanoutResult fanout = fanoutResults.get(index);
            OverlapResult overlap = overlapResults.get(index);
            if (geometry.launch != null && geometry.captureCentroid != null) {
                groupsWithCompleteEndpointGeometry++;
            }
            if (!geometry.diagnostics.isEmpty()) {
                groupsWithGeometryDiagnostics++;
            }
            if (!routeBranches.branches.isEmpty()) {
                groupsWithRouteBranches++;
            }
            if (fanout.hotNetCount > 0) {
                groupsWithHotNets++;
            }
            totalRouteBranches += routeBranches.branches.size();
            totalRouteBranchDiagnostics += routeBranches.diagnostics.size();
            totalRouteBranchCandidates += routeBranches.branchCandidateCount;
            if (routeBranches.evaluationLimited()) {
                groupsWithRouteBranchEvaluationLimit++;
            }
            totalRouteBranchCandidateEvaluationCount += routeBranches.candidateEvaluationCount;
            totalRouteBranchCandidatesOmittedBeforeEvaluation += (
                routeBranches.candidateOmittedBeforeEvaluationCount
            );
            totalRouteBranchComputedBranches += routeBranches.computedBranchCount;
            totalRouteBranchComputedOmittedByEmitCap += (
                routeBranches.computedBranchOmittedByEmitCapCount
            );
            if (routeBranches.routeGeometryLimited()) {
                groupsWithRouteGeometryLimit++;
            }
            totalFullRouteGeometryBranches += routeBranches.fullRouteGeometryBranchCount();
            totalPartialRouteGeometryBranches += routeBranches.partialRouteGeometryBranchCount;
            totalNetPipLimitedBranches += routeBranches.netPipLimitedBranchCount;
            totalBranchWalkLimitedBranches += routeBranches.branchWalkLimitedBranchCount;
            totalRouteGeometryUnavailableBranches += (
                routeBranches.routeGeometryUnavailableBranchCount()
            );
            totalRouteBranchDiagnosticsOmittedByCap += (
                routeBranches.diagnosticsOmittedByCapCount
            );
            totalHotNets += fanout.hotNetCount;
            totalFanoutDiagnostics += fanout.diagnostics.size();
            if (fanout.evaluationLimited()) {
                groupsWithHotNetEvaluationLimit++;
            }
            if (fanout.sinkScanLimited()) {
                groupsWithSinkScanLimit++;
            }
            totalHotNetCandidateCount += fanout.hotNetCandidatesCount;
            totalHotNetEvaluationCount += fanout.hotNetEvaluationCount;
            totalHotNetsOmittedBeforeSinkScan += fanout.hotNetOmittedBeforeSinkScanCount;
            totalComputedHotNetsOmittedByEmitCap += (
                fanout.computedHotNetOmittedByEmitCapCount
            );
            totalSinkScanExactHotNets += fanout.sinkScanExactHotNetCount;
            totalSinkScanSampledHotNets += fanout.sinkScanSampledHotNetCount;
            totalSinkScanSkippedHotNets += fanout.sinkScanSkippedHotNetCount;
            totalSinkScanUnavailableHotNets += fanout.sinkScanUnavailableHotNetCount;
            totalFanoutDiagnosticsOmittedByCap += fanout.diagnosticsOmittedByCapCount;
        }

        StringBuilder builder = new StringBuilder();
        appendStringField(builder, "schema_version", ENRICHMENT_SCHEMA_VERSION);
        appendStringField(builder, "source", SOURCE);
        appendStringField(builder, "target_clock", request.targetClock);
        appendCheckpointIdentity(builder, request.checkpointPath, request.expectedByteCount, request.expectedSha256);
        appendFieldName(builder, "mapping_report");
        builder.append("{").append(mappingReportFields).append("}");
        appendIntField(builder, "candidate_group_count", groups.size());
        appendFieldName(builder, "candidate_groups");
        builder.append("[");
        for (int index = 0; index < groups.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            appendEnrichmentGroup(
                builder,
                groups.get(index),
                geometries.get(index),
                worstPathGeometries.get(index),
                routeBranchResults.get(index),
                worstPathRouteResults.get(index),
                fanoutResults.get(index),
                overlapResults.get(index)
            );
        }
        builder.append("]");
        appendFieldName(builder, "summary");
        builder.append("{");
        appendIntField(builder, "groups_with_unresolved_objects", result.summary.groupsWithUnresolvedObjects);
        appendIntField(builder, "total_unresolved_pins", result.summary.totalUnresolvedPins);
        appendIntField(builder, "total_unresolved_cells", result.summary.totalUnresolvedCells);
        appendIntField(builder, "total_unresolved_nets", result.summary.totalUnresolvedNets);
        appendIntField(
            builder,
            "groups_with_complete_endpoint_geometry",
            groupsWithCompleteEndpointGeometry
        );
        appendIntField(builder, "groups_with_geometry_diagnostics", groupsWithGeometryDiagnostics);
        appendIntField(builder, "groups_with_route_branches", groupsWithRouteBranches);
        appendIntField(builder, "total_route_branches", totalRouteBranches);
        appendIntField(
            builder,
            "max_emitted_route_branches_per_group",
            options.maxEmittedRouteBranchesPerGroup
        );
        appendIntField(
            builder,
            "route_branch_diagnostic_emit_limit",
            options.routeBranchDiagnosticEmitLimit
        );
        appendIntField(builder, "total_route_branch_candidates", totalRouteBranchCandidates);
        appendIntField(
            builder,
            "route_branch_candidate_evaluation_limit",
            options.routeBranchCandidateEvaluationLimit
        );
        appendIntField(
            builder,
            "groups_with_route_branch_evaluation_limit",
            groupsWithRouteBranchEvaluationLimit
        );
        appendIntField(
            builder,
            "total_route_branch_candidate_evaluation_count",
            totalRouteBranchCandidateEvaluationCount
        );
        appendIntField(
            builder,
            "total_route_branch_candidates_omitted_before_evaluation",
            totalRouteBranchCandidatesOmittedBeforeEvaluation
        );
        appendIntField(
            builder,
            "total_route_branch_computed_branches",
            totalRouteBranchComputedBranches
        );
        appendIntField(
            builder,
            "total_route_branch_computed_omitted_by_emit_cap",
            totalRouteBranchComputedOmittedByEmitCap
        );
        appendIntField(
            builder,
            "max_net_pips_for_branch_geometry",
            options.maxNetPipsForBranchGeometry
        );
        appendIntField(builder, "max_branch_walk_pips", options.maxBranchWalkPips);
        appendIntField(
            builder,
            "groups_with_route_geometry_limit",
            groupsWithRouteGeometryLimit
        );
        appendIntField(
            builder,
            "total_full_route_geometry_branches",
            totalFullRouteGeometryBranches
        );
        appendIntField(
            builder,
            "total_partial_route_geometry_branches",
            totalPartialRouteGeometryBranches
        );
        appendIntField(
            builder,
            "total_net_pip_limited_branches",
            totalNetPipLimitedBranches
        );
        appendIntField(
            builder,
            "total_branch_walk_limited_branches",
            totalBranchWalkLimitedBranches
        );
        appendIntField(
            builder,
            "total_route_geometry_unavailable_branches",
            totalRouteGeometryUnavailableBranches
        );
        appendIntField(builder, "total_route_branch_diagnostics", totalRouteBranchDiagnostics);
        appendIntField(
            builder,
            "total_route_branch_diagnostics_omitted_by_cap",
            totalRouteBranchDiagnosticsOmittedByCap
        );
        appendIntField(builder, "groups_with_hot_fanout_nets", groupsWithHotNets);
        appendIntField(builder, "total_hot_fanout_nets", totalHotNets);
        appendIntField(
            builder,
            "max_emitted_hot_nets_per_group",
            options.maxEmittedHotNetsPerGroup
        );
        appendIntField(
            builder,
            "fanout_diagnostic_emit_limit",
            options.fanoutDiagnosticEmitLimit
        );
        appendIntField(builder, "total_fanout_diagnostics", totalFanoutDiagnostics);
        appendIntField(builder, "hot_net_evaluation_limit", options.hotNetEvaluationLimit);
        appendIntField(builder, "max_hot_net_sink_pins", options.maxHotNetSinkPins);
        appendIntField(
            builder,
            "groups_with_hot_net_evaluation_limit",
            groupsWithHotNetEvaluationLimit
        );
        appendIntField(builder, "groups_with_sink_scan_limit", groupsWithSinkScanLimit);
        appendIntField(builder, "total_hot_net_candidates", totalHotNetCandidateCount);
        appendIntField(
            builder,
            "total_hot_net_evaluation_count",
            totalHotNetEvaluationCount
        );
        appendIntField(
            builder,
            "total_hot_nets_omitted_before_sink_scan",
            totalHotNetsOmittedBeforeSinkScan
        );
        appendIntField(
            builder,
            "total_computed_hot_nets_omitted_by_emit_cap",
            totalComputedHotNetsOmittedByEmitCap
        );
        appendIntField(
            builder,
            "total_sink_scan_exact_hot_nets",
            totalSinkScanExactHotNets
        );
        appendIntField(
            builder,
            "total_sink_scan_sampled_hot_nets",
            totalSinkScanSampledHotNets
        );
        appendIntField(
            builder,
            "total_sink_scan_skipped_hot_nets",
            totalSinkScanSkippedHotNets
        );
        appendIntField(
            builder,
            "total_sink_scan_unavailable_hot_nets",
            totalSinkScanUnavailableHotNets
        );
        appendIntField(
            builder,
            "total_fanout_diagnostics_omitted_by_cap",
            totalFanoutDiagnosticsOmittedByCap
        );
        appendFieldName(builder, "analysis_cache_metrics");
        appendAnalysisCacheMetrics(builder, enrichment.analysisCacheMetrics);
        builder.append("}");
        return builder.toString();
    }

    String buildRoutePressureFeatureFields(
        Path checkpointPath,
        long expectedByteCount,
        String expectedSha256,
        RoutePressureSummary routePressure
    ) {
        StringBuilder builder = new StringBuilder();
        appendStringField(builder, "schema_version", "rapidwright_route_pressure_features_v1");
        appendStringField(builder, "source", ROUTE_PRESSURE_SOURCE);
        appendCheckpointIdentity(
            builder,
            checkpointPath,
            expectedByteCount,
            expectedSha256
        );
        appendStringField(builder, "scope", routePressure.scope);
        appendStringField(builder, "route_pressure_mode", routePressure.mode);
        if (ROUTE_PRESSURE_SCOPE_PATH_GROUP.equals(routePressure.scope)) {
            appendStringField(builder, "group_id", routePressure.groupId);
            appendIntField(builder, "expansion_tiles", routePressure.expansionTiles);
            appendFieldName(builder, "region_bbox_tiles");
            appendBboxCoordinates(builder, routePressure.regionBBox);
            appendFieldName(builder, "expanded_bbox_tiles");
            appendBboxCoordinates(builder, routePressure.expandedBBox);
        }
        appendFieldName(builder, "rapidwright_routing_pressure_summary");
        appendRoutePressureSummary(builder, routePressure);
        appendFieldName(builder, "route_pressure_diagnostics");
        appendRoutePressureDiagnostics(builder, routePressure);
        return builder.toString();
    }

    private static void appendCheckpointIdentity(
        StringBuilder builder,
        Path checkpointPath,
        long byteCount,
        String sha256
    ) {
        appendFieldName(builder, "checkpoint_identity");
        builder.append("{");
        appendStringField(builder, "path", checkpointPath.toString());
        appendLongField(builder, "byte_count", byteCount);
        appendStringField(builder, "sha256", sha256);
        builder.append("}");
    }

    private static void appendSummary(StringBuilder builder, Summary summary) {
        appendFieldName(builder, "summary");
        builder.append("{");
        appendIntField(builder, "groups_with_unresolved_objects", summary.groupsWithUnresolvedObjects);
        appendIntField(builder, "total_unresolved_pins", summary.totalUnresolvedPins);
        appendIntField(builder, "total_unresolved_cells", summary.totalUnresolvedCells);
        appendIntField(builder, "total_unresolved_nets", summary.totalUnresolvedNets);
        builder.append("}");
    }

    private static void appendAnalysisCacheMetrics(
        StringBuilder builder,
        DcpAnalysisCache.CacheMetrics metrics
    ) {
        builder.append("{");
        appendLongField(builder, "cell_lookup_hits", metrics.cellLookupHits);
        appendLongField(builder, "cell_lookup_misses", metrics.cellLookupMisses);
        appendLongField(builder, "net_lookup_hits", metrics.netLookupHits);
        appendLongField(builder, "net_lookup_misses", metrics.netLookupMisses);
        appendLongField(builder, "routed_net_graph_hits", metrics.routedNetGraphHits);
        appendLongField(builder, "routed_net_graph_misses", metrics.routedNetGraphMisses);
        appendLongField(
            builder,
            "routed_net_graph_pips_inspected",
            metrics.routedNetGraphPipsInspected
        );
        appendLongField(builder, "branch_geometry_hits", metrics.branchGeometryHits);
        appendLongField(builder, "branch_geometry_misses", metrics.branchGeometryMisses);
        builder.append("}");
    }

    private static void appendGroup(StringBuilder builder, GroupMapping group) {
        builder.append("{");
        appendGroupFields(builder, group);
        builder.append("}");
    }

    private static void appendEnrichmentGroup(
        StringBuilder builder,
        GroupMapping group,
        GeometryResult geometry,
        GeometryResult worstPathGeometry,
        RouteBranchResult routeBranches,
        WorstPathRouteResult worstPathRoute,
        FanoutResult fanout,
        OverlapResult overlap
    ) {
        builder.append("{");
        appendStringField(builder, "candidate_group_id", group.input.candidateGroupId);
        appendStringField(
            builder,
            "generated_vivado_path_group_name",
            group.input.generatedGroupName
        );
        appendFieldName(builder, "mapping");
        builder.append("{");
        appendGroupFields(builder, group);
        builder.append("}");
        appendFieldName(builder, "geometry");
        appendGeometry(builder, geometry);
        appendFieldName(builder, "worst_path_geometry");
        appendWorstPathGeometry(builder, worstPathGeometry);
        appendFieldName(builder, "worst_path_routing");
        appendWorstPathRouting(builder, worstPathRoute);
        appendFieldName(builder, "route_branches");
        appendRouteBranches(builder, routeBranches.branches, false);
        appendFieldName(builder, "route_branch_details");
        appendRouteBranches(builder, routeBranches.branches, true);
        appendFieldName(builder, "route_branch_geometry_fallbacks");
        appendRouteBranchGeometryFallbacks(builder, routeBranches.geometryFallbacks);
        appendFieldName(builder, "route_branch_diagnostics");
        appendRouteBranchDiagnostics(builder, routeBranches.diagnostics);
        appendFieldName(builder, "route_branch_summary");
        builder.append("{");
        appendStringField(
            builder,
            "definition",
            "Unique candidate timing branches keyed by net, source pin, and sink pin."
        );
        appendIntField(
            builder,
            "candidate_branch_count",
            routeBranches.branchCandidateCount
        );
        appendIntField(
            builder,
            "candidate_evaluation_limit",
            routeBranches.candidateEvaluationLimit
        );
        appendIntField(
            builder,
            "candidate_evaluation_count",
            routeBranches.candidateEvaluationCount
        );
        appendIntField(
            builder,
            "candidate_omitted_before_evaluation_count",
            routeBranches.candidateOmittedBeforeEvaluationCount
        );
        appendIntField(
            builder,
            "evaluated_unavailable_count",
            routeBranches.evaluatedUnavailableCount
        );
        appendIntField(
            builder,
            "computed_branch_count",
            routeBranches.computedBranchCount
        );
        appendIntField(builder, "emitted_branch_count", routeBranches.branches.size());
        appendIntField(
            builder,
            "computed_branch_omitted_by_emit_cap_count",
            routeBranches.computedBranchOmittedByEmitCapCount
        );
        appendIntField(
            builder,
            "max_net_pips_for_branch_geometry",
            routeBranches.maxNetPipsForBranchGeometry
        );
        appendIntField(builder, "max_branch_walk_pips", routeBranches.maxBranchWalkPips);
        appendIntField(
            builder,
            "full_route_geometry_branch_count",
            routeBranches.fullRouteGeometryBranchCount()
        );
        appendIntField(
            builder,
            "partial_route_geometry_branch_count",
            routeBranches.partialRouteGeometryBranchCount
        );
        appendIntField(
            builder,
            "net_pip_limited_branch_count",
            routeBranches.netPipLimitedBranchCount
        );
        appendIntField(
            builder,
            "branch_walk_limited_branch_count",
            routeBranches.branchWalkLimitedBranchCount
        );
        appendIntField(
            builder,
            "route_geometry_unavailable_branch_count",
            routeBranches.routeGeometryUnavailableBranchCount()
        );
        appendBooleanField(
            builder,
            "route_geometry_limited",
            routeBranches.routeGeometryLimited()
        );
        appendIntField(builder, "diagnostic_count", routeBranches.diagnostics.size());
        appendIntField(builder, "diagnostic_emit_limit", routeBranches.diagnosticEmitLimit);
        appendIntField(
            builder,
            "diagnostics_omitted_by_cap_count",
            routeBranches.diagnosticsOmittedByCapCount
        );
        appendIntField(builder, "max_emitted_branches", routeBranches.maxEmittedBranches);
        appendBooleanField(builder, "evaluation_limited", routeBranches.evaluationLimited());
        appendBooleanField(builder, "source_limited", routeBranches.sourceLimited());
        appendStringField(builder, "status", routeBranches.status());
        appendFieldName(builder, "alternate_routing_richness");
        builder.append("{");
        appendBooleanField(builder, "computed", false);
        appendStringField(
            builder,
            "reason",
            "optional_metric_not_collected_by_current_worker_contract"
        );
        builder.append("}");
        builder.append("}");
        appendFieldName(builder, "fanout");
        appendFanout(builder, fanout);
        appendFieldName(builder, "fanout_details");
        appendFanoutDetails(builder, fanout);
        appendFieldName(builder, "fanout_diagnostics");
        appendFanoutDiagnostics(builder, fanout.diagnostics);
        appendFieldName(builder, "congestion_and_pressure_overlap");
        appendCongestionAndPressureOverlap(builder, overlap);
        appendFieldName(builder, "congestion_and_pressure_overlap_details");
        appendCongestionAndPressureOverlapDetails(builder, overlap);
        appendFieldName(builder, "congestion_and_pressure_overlap_diagnostics");
        appendOverlapDiagnostics(builder, overlap.diagnostics);
        builder.append("}");
    }

    private static void appendGroupFields(StringBuilder builder, GroupMapping group) {
        appendStringField(builder, "candidate_group_id", group.input.candidateGroupId);
        appendStringField(
            builder,
            "generated_vivado_path_group_name",
            group.input.generatedGroupName
        );
        appendStringField(builder, "group_kind", group.input.groupKind);
        appendBooleanField(
            builder,
            "no_through_fallback",
            group.input.noThroughFallback
        );
        appendStringArrayField(builder, "from_set", group.input.fromSet);
        appendStringArrayField(builder, "to_set", group.input.toSet);
        appendStringArrayField(
            builder,
            "covered_seed_path_ids",
            group.input.coveredSeedPathIds
        );
        if (group.input.coveredSeedPathsJson != null
            && !group.input.coveredSeedPathsJson.isEmpty()) {
            appendFieldName(builder, "covered_seed_paths");
            builder.append(group.input.coveredSeedPathsJson);
        }
        if (group.input.matchAnchorJson != null && !group.input.matchAnchorJson.isEmpty()) {
            appendFieldName(builder, "match_anchor");
            builder.append(group.input.matchAnchorJson);
        }
        if (group.input.emitThroughJson != null && !group.input.emitThroughJson.isEmpty()) {
            appendFieldName(builder, "emit_through");
            builder.append(group.input.emitThroughJson);
        }
        appendStringField(
            builder,
            "group_path_command",
            group.input.groupPathCommand
        );
        appendIntField(
            builder,
            "representative_path_count",
            group.input.representativePathCount
        );
        if (group.input.vivadoPathEvidenceLimitsJson != null
            && !group.input.vivadoPathEvidenceLimitsJson.isEmpty()) {
            appendFieldName(builder, "vivado_path_evidence_limits");
            builder.append(group.input.vivadoPathEvidenceLimitsJson);
        }
        if (group.input.mappingPayloadLimitsJson != null
            && !group.input.mappingPayloadLimitsJson.isEmpty()) {
            appendFieldName(builder, "mapping_payload_limits");
            builder.append(group.input.mappingPayloadLimitsJson);
        }
        appendFieldName(builder, "input_object_counts");
        builder.append("{");
        appendIntField(builder, "pins", uniqueOrdered(group.input.orderedPins).size());
        appendIntField(builder, "cells", uniqueOrdered(group.input.orderedCells).size());
        appendIntField(builder, "nets", uniqueOrdered(group.input.orderedNets).size());
        builder.append("}");
        appendFieldName(builder, "resolved");
        builder.append("{");
        appendIntField(builder, "pins", group.resolvedPinNames.size());
        appendIntField(builder, "cells", group.resolvedCellNames.size());
        appendIntField(builder, "nets", group.resolvedNetNames.size());
        appendIntField(builder, "sites", group.siteNames.size());
        appendIntField(builder, "tiles", group.tileNames.size());
        appendIntField(builder, "routed_nets", group.netsWithPips.size());
        appendIntField(builder, "pips", group.routePipKeys.size());
        builder.append("}");
        appendFieldName(builder, "unresolved");
        builder.append("{");
        appendUnresolvedArray(builder, "pins", group.unresolvedPins);
        appendUnresolvedArray(builder, "cells", group.unresolvedCells);
        appendUnresolvedArray(builder, "nets", group.unresolvedNets);
        builder.append("}");
        appendFieldName(builder, "route_object_availability");
        builder.append("{");
        appendIntField(
            builder,
            "nets_with_physical_net",
            group.routeAvailability.netsWithPhysicalNet
        );
        appendIntField(
            builder,
            "nets_missing_physical_net",
            group.routeAvailability.netsMissingPhysicalNet
        );
        appendIntField(builder, "nets_with_pips", group.routeAvailability.netsWithPips);
        appendIntField(builder, "nets_without_pips", group.routeAvailability.netsWithoutPips);
        appendIntField(
            builder,
            "unique_route_tile_count",
            group.routeAvailability.uniqueRouteTileCount
        );
        appendIntField(
            builder,
            "unique_route_pip_count",
            group.routeAvailability.uniqueRoutePipCount
        );
        builder.append("}");
    }

    private static void appendGeometry(StringBuilder builder, GeometryResult geometry) {
        builder.append("{");
        appendStringField(builder, "source", SOURCE);
        appendCoordinateOrUnavailable(
            builder,
            "launch_data_pin_xy",
            geometry.launch,
            geometry.launchUnavailableReason
        );
        appendCoordinateOrUnavailable(
            builder,
            "capture_data_pin_centroid_xy",
            geometry.captureCentroid,
            geometry.captureUnavailableReason
        );
        appendNumberOrUnavailable(
            builder,
            "capture_data_pin_spread_tiles",
            geometry.captureSpreadTiles,
            geometry.captureUnavailableReason
        );
        appendIntField(builder, "capture_endpoint_pin_count", geometry.captureEndpointPinCount);
        appendIntField(
            builder,
            "resolved_capture_endpoint_pin_count",
            geometry.resolvedCaptureEndpointPinCount
        );
        appendIntField(
            builder,
            "unresolved_capture_endpoint_pin_count",
            geometry.unresolvedCaptureEndpointPinCount
        );
        String endpointReason =
            geometry.launchUnavailableReason != null
                ? geometry.launchUnavailableReason
                : geometry.captureUnavailableReason;
        appendNumberOrUnavailable(
            builder,
            "source_to_capture_centroid_distance_tiles",
            geometry.sourceToCaptureDistanceTiles,
            endpointReason
        );
        appendCoordinateOrUnavailable(
            builder,
            "endpoint_midpoint_xy",
            geometry.endpointMidpoint,
            endpointReason
        );
        if (geometry.cellBbox == null) {
            appendUnavailableField(builder, "cell_bbox_tiles", geometry.cellBboxUnavailableReason);
        } else {
            appendFieldName(builder, "cell_bbox_tiles");
            appendBbox(builder, geometry.cellBbox);
        }
        appendCoordinateOrUnavailable(
            builder,
            "interior_logic_centroid_xy",
            geometry.interiorCentroid,
            geometry.interiorUnavailableReason
        );
        appendFieldName(builder, "logic_placement_balance");
        appendLogicBalance(builder, geometry.logicBalance, geometry.balanceUnavailableReason);
        appendIntField(builder, "clock_region_span", geometry.clockRegionSpan);
        appendStringField(builder, "clock_region_span_definition", CLOCK_REGION_SPAN_DEFINITION);
        appendClbHeadroom(builder, geometry.clbHeadroom);
        appendEndpointMix(builder, geometry.endpointMix);
        appendDiagnostics(builder, geometry.diagnostics);
        builder.append("}");
    }

    private static void appendWorstPathGeometry(StringBuilder builder, GeometryResult geometry) {
        if (geometry == null) {
            throw new IllegalArgumentException("worst_path_geometry is required");
        }
        builder.append("{");
        appendStringField(builder, "source", SOURCE);
        appendRequiredCoordinate(builder, "launch_data_pin_xy", geometry.launch);
        appendRequiredCoordinate(
            builder,
            "capture_data_pin_centroid_xy",
            geometry.captureCentroid
        );
        appendRequiredDouble(
            builder,
            "capture_data_pin_spread_tiles",
            geometry.captureSpreadTiles
        );
        appendRequiredDouble(
            builder,
            "source_to_capture_centroid_distance_tiles",
            geometry.sourceToCaptureDistanceTiles
        );
        appendRequiredCoordinate(builder, "endpoint_midpoint_xy", geometry.endpointMidpoint);
        appendRequiredCoordinate(
            builder,
            "interior_logic_centroid_xy",
            geometry.interiorCentroid
        );
        if (geometry.logicBalance == null) {
            throw new IllegalArgumentException(
                "worst_path_geometry.logic_placement_balance is required"
            );
        }
        appendFieldName(builder, "logic_placement_balance");
        appendWorstPathLogicBalance(builder, geometry.logicBalance);
        builder.append("}");
    }

    private static void appendWorstPathRouting(
        StringBuilder builder,
        WorstPathRouteResult route
    ) {
        if (route == null) {
            throw new IllegalArgumentException("worst_path_routing is required");
        }
        if (route.resolvedBranchCount <= 0) {
            throw new IllegalArgumentException(
                "worst_path_routing requires at least one resolved branch"
            );
        }
        builder.append("{");
        appendStringField(builder, "source", SOURCE);
        appendStringField(builder, "seed_path_id", route.seedPathId);
        appendIntField(builder, "path_rank", route.pathRank);
        appendIntField(builder, "branch_observation_count", route.branchObservationCount);
        appendIntField(builder, "resolved_branch_count", route.resolvedBranchCount);
        appendIntField(builder, "route_pip_count", route.routePipCount);
        appendIntField(builder, "route_tile_count", route.routeTileCount);
        appendIntField(builder, "routed_length_tiles", route.routedLengthTiles);
        appendDoubleField(builder, "detour_ratio", route.detourRatio);
        appendIntField(builder, "max_branch_fanout", route.maxBranchFanout);
        appendFieldName(builder, "diagnostics");
        appendRouteBranchDiagnostics(builder, route.diagnostics);
        builder.append("}");
    }

    private static void appendWorstPathLogicBalance(
        StringBuilder builder,
        LogicBalance balance
    ) {
        builder.append("{");
        appendDoubleField(
            builder,
            "along_launch_to_capture_fraction",
            balance.alongLaunchToCaptureFraction
        );
        appendDoubleField(
            builder,
            "perpendicular_offset_tiles",
            balance.perpendicularOffsetTiles
        );
        appendDoubleField(
            builder,
            "source_side_cell_fraction",
            balance.sourceSideCellFraction
        );
        appendDoubleField(
            builder,
            "sink_side_cell_fraction",
            balance.sinkSideCellFraction
        );
        builder.append("}");
    }

    private static void appendRequiredCoordinate(
        StringBuilder builder,
        String fieldName,
        Coordinate coordinate
    ) {
        if (coordinate == null) {
            throw new IllegalArgumentException("worst_path_geometry." + fieldName + " is required");
        }
        appendFieldName(builder, fieldName);
        builder.append("[")
            .append(numberJson(coordinate.x))
            .append(",")
            .append(numberJson(coordinate.y))
            .append("]");
    }

    private static void appendRequiredDouble(
        StringBuilder builder,
        String fieldName,
        Double value
    ) {
        if (value == null) {
            throw new IllegalArgumentException("worst_path_geometry." + fieldName + " is required");
        }
        appendDoubleField(builder, fieldName, value);
    }

    private static void appendRouteBranches(
        StringBuilder builder,
        List<RouteBranchEvidence> branches,
        boolean includePrivateKeys
    ) {
        builder.append("[");
        for (int index = 0; index < branches.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            RouteBranchEvidence branch = branches.get(index);
            builder.append("{");
            if (includePrivateKeys) {
                appendIntField(builder, "branch_index", branch.branchIndex);
            }
            appendStringField(builder, "source", "RapidWright routed net/PIP traversal");
            appendStringField(builder, "net", branch.netName);
            appendStringField(builder, "source_pin", branch.sourcePinName);
            appendStringField(builder, "sink_pin", branch.sinkPinName);
            appendStringField(builder, "route_geometry_status", branch.routeGeometryStatus);
            appendStringField(builder, "route_geometry_computed", branch.routeGeometryComputed);
            appendIntField(builder, "fanout", branch.fanout);
            appendIntField(builder, "appears_in_path_count", branch.appearsInPathCount);
            appendIntField(builder, "routed_length_tiles", branch.routedLengthTiles);
            appendIntField(builder, "direct_distance_tiles", branch.directDistanceTiles);
            appendDoubleField(builder, "detour_ratio", branch.detourRatio);
            appendIntField(builder, "route_tile_count", branch.routeTileKeys.size());
            appendIntField(builder, "route_pip_count", branch.routePipKeys.size());
            appendIntField(builder, "net_pip_count", branch.netPipCount);
            appendIntField(
                builder,
                "max_net_pips_for_branch_geometry",
                branch.maxNetPipsForBranchGeometry
            );
            appendIntField(builder, "max_branch_walk_pips", branch.maxBranchWalkPips);
            appendBooleanField(builder, "clock_like", branch.clockLike);
            if (includePrivateKeys) {
                appendIntField(
                    builder,
                    "representative_path_rank",
                    branch.representativePathRank
                );
                appendStringField(
                    builder,
                    "source_pin_resolution_mode",
                    branch.sourcePinResolutionMode
                );
                appendStringField(
                    builder,
                    "sink_pin_resolution_mode",
                    branch.sinkPinResolutionMode
                );
                appendStringArrayField(builder, "route_tile_keys", branch.routeTileKeys);
                appendStringArrayField(builder, "route_pip_keys", branch.routePipKeys);
            }
            builder.append("}");
        }
        builder.append("]");
    }

    private static void appendRouteBranchGeometryFallbacks(
        StringBuilder builder,
        List<RouteBranchGeometryFallback> fallbacks
    ) {
        builder.append("[");
        for (int index = 0; index < fallbacks.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            RouteBranchGeometryFallback fallback = fallbacks.get(index);
            builder.append("{");
            appendStringField(builder, "source", "RapidWright route geometry endpoint fallback");
            appendStringField(builder, "net", fallback.netName);
            appendStringField(builder, "source_pin", fallback.sourcePinName);
            appendStringField(builder, "sink_pin", fallback.sinkPinName);
            appendStringField(
                builder,
                "route_geometry_status",
                fallback.routeGeometryStatus
            );
            appendStringField(
                builder,
                "route_geometry_computed",
                fallback.routeGeometryComputed
            );
            appendStringField(builder, "reason", fallback.reason);
            appendIntField(builder, "fanout", fallback.fanout);
            appendIntField(builder, "appears_in_path_count", fallback.appearsInPathCount);
            appendIntField(
                builder,
                "representative_path_rank",
                fallback.representativePathRank
            );
            appendIntField(
                builder,
                "representative_net_index",
                fallback.representativeNetIndex
            );
            appendIntField(builder, "direct_distance_tiles", fallback.directDistanceTiles);
            appendStringArrayField(builder, "endpoint_tile_keys", fallback.endpointTileKeys);
            appendBooleanField(builder, "clock_like", fallback.clockLike);
            appendStringField(
                builder,
                "source_pin_resolution_mode",
                fallback.sourcePinResolutionMode
            );
            appendStringField(
                builder,
                "sink_pin_resolution_mode",
                fallback.sinkPinResolutionMode
            );
            appendIntField(builder, "net_pip_count", fallback.netPipCount);
            appendIntField(
                builder,
                "max_net_pips_for_branch_geometry",
                fallback.maxNetPipsForBranchGeometry
            );
            appendIntField(builder, "max_branch_walk_pips", fallback.maxBranchWalkPips);
            appendIntField(builder, "visited_walk_pip_count", fallback.visitedWalkPipCount);
            builder.append("}");
        }
        builder.append("]");
    }

    private static void appendRouteBranchDiagnostics(
        StringBuilder builder,
        List<RouteBranchDiagnostic> diagnostics
    ) {
        builder.append("[");
        for (int index = 0; index < diagnostics.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            RouteBranchDiagnostic diagnostic = diagnostics.get(index);
            builder.append("{");
            appendStringField(builder, "candidate_group_id", diagnostic.candidateGroupId);
            appendStringField(builder, "net", diagnostic.netName);
            appendStringField(builder, "source_pin", diagnostic.sourcePinName);
            appendStringField(builder, "sink_pin", diagnostic.sinkPinName);
            appendStringField(builder, "reason", diagnostic.reason);
            appendBooleanField(
                builder,
                "omitted_from_snapshot",
                diagnostic.omittedFromSnapshot
            );
            appendIntField(
                builder,
                "appears_in_path_count",
                diagnostic.appearsInPathCount
            );
            appendIntField(
                builder,
                "representative_path_rank",
                diagnostic.representativePathRank
            );
            appendIntField(
                builder,
                "representative_net_index",
                diagnostic.representativeNetIndex
            );
            if (diagnostic.netPipCount >= 0) {
                appendIntField(builder, "net_pip_count", diagnostic.netPipCount);
            }
            if (diagnostic.maxNetPipsForBranchGeometry >= 0) {
                appendIntField(
                    builder,
                    "max_net_pips_for_branch_geometry",
                    diagnostic.maxNetPipsForBranchGeometry
                );
            }
            if (diagnostic.maxBranchWalkPips >= 0) {
                appendIntField(
                    builder,
                    "max_branch_walk_pips",
                    diagnostic.maxBranchWalkPips
                );
            }
            if (diagnostic.visitedWalkPipCount >= 0) {
                appendIntField(
                    builder,
                    "visited_walk_pip_count",
                    diagnostic.visitedWalkPipCount
                );
            }
            builder.append("}");
        }
        builder.append("]");
    }

    private static void appendFanout(StringBuilder builder, FanoutResult fanout) {
        builder.append("{");
        appendStringField(builder, "source", FANOUT_SOURCE);
        appendIntField(builder, "hot_net_count", fanout.hotNetCount);
        appendIntField(builder, "max_fanout", fanout.maxFanout);
        appendDoubleField(builder, "sink_cluster_score_max", fanout.sinkClusterScoreMax);
        appendStringField(
            builder,
            "sink_cluster_score_max_status",
            fanout.sinkClusterScoreMaxStatus()
        );
        appendBooleanField(
            builder,
            "sink_cluster_score_max_metrics_are_exact",
            "exact".equals(fanout.sinkClusterScoreMaxStatus())
        );
        if (!fanout.sinkClusterScoreMaxReason().isEmpty()) {
            appendStringField(
                builder,
                "sink_cluster_score_max_reason",
                fanout.sinkClusterScoreMaxReason()
            );
        }
        appendIntField(builder, "high_fanout_min", fanout.highFanoutMin);
        appendIntField(builder, "hot_net_evaluation_limit", fanout.hotNetEvaluationLimit);
        appendIntField(builder, "max_emitted_hot_nets", fanout.maxEmittedHotNets);
        appendIntField(builder, "max_sink_pins_per_hot_net", fanout.maxHotNetSinkPins);
        appendIntField(builder, "hot_net_candidates_count", fanout.hotNetCandidatesCount);
        appendIntField(builder, "hot_net_evaluation_count", fanout.hotNetEvaluationCount);
        appendIntField(
            builder,
            "hot_net_omitted_before_sink_scan_count",
            fanout.hotNetOmittedBeforeSinkScanCount
        );
        appendIntField(builder, "emitted_hot_net_count", fanout.topHotNets.size());
        appendIntField(
            builder,
            "computed_hot_net_omitted_by_emit_cap_count",
            fanout.computedHotNetOmittedByEmitCapCount
        );
        appendIntField(
            builder,
            "sink_scan_exact_hot_net_count",
            fanout.sinkScanExactHotNetCount
        );
        appendIntField(
            builder,
            "sink_scan_sampled_hot_net_count",
            fanout.sinkScanSampledHotNetCount
        );
        appendIntField(
            builder,
            "sink_scan_skipped_hot_net_count",
            fanout.sinkScanSkippedHotNetCount
        );
        appendIntField(
            builder,
            "sink_scan_unavailable_hot_net_count",
            fanout.sinkScanUnavailableHotNetCount
        );
        appendIntField(builder, "diagnostic_count", fanout.diagnostics.size());
        appendIntField(builder, "diagnostic_emit_limit", fanout.diagnosticEmitLimit);
        appendIntField(
            builder,
            "diagnostics_omitted_by_cap_count",
            fanout.diagnosticsOmittedByCapCount
        );
        appendBooleanField(builder, "evaluation_limited", fanout.evaluationLimited());
        appendBooleanField(builder, "sink_scan_limited", fanout.sinkScanLimited());
        appendBooleanField(builder, "source_limited", fanout.sourceLimited());
        appendStringField(builder, "status", fanout.status());
        appendFieldName(builder, "top_hot_nets");
        appendHotNets(builder, fanout.topHotNets, false);
        builder.append("}");
    }

    private static void appendFanoutDetails(StringBuilder builder, FanoutResult fanout) {
        builder.append("{");
        appendStringField(builder, "source", FANOUT_SOURCE);
        appendIntField(builder, "high_fanout_min", fanout.highFanoutMin);
        appendIntField(builder, "considered_net_count", fanout.consideredNetCount);
        appendIntField(
            builder,
            "considered_non_clock_net_count",
            fanout.consideredNonClockNetCount
        );
        appendIntField(builder, "clock_like_net_count", fanout.clockLikeNetCount);
        appendIntField(builder, "hot_net_count", fanout.hotNetCount);
        appendIntField(builder, "emitted_hot_net_count", fanout.topHotNets.size());
        appendIntField(builder, "max_emitted_hot_nets", fanout.maxEmittedHotNets);
        appendIntField(builder, "hot_net_evaluation_limit", fanout.hotNetEvaluationLimit);
        appendIntField(builder, "max_sink_pins_per_hot_net", fanout.maxHotNetSinkPins);
        appendIntField(builder, "hot_net_candidates_count", fanout.hotNetCandidatesCount);
        appendIntField(builder, "hot_net_evaluation_count", fanout.hotNetEvaluationCount);
        appendIntField(
            builder,
            "hot_net_omitted_before_sink_scan_count",
            fanout.hotNetOmittedBeforeSinkScanCount
        );
        appendIntField(
            builder,
            "computed_hot_net_omitted_by_emit_cap_count",
            fanout.computedHotNetOmittedByEmitCapCount
        );
        appendIntField(
            builder,
            "sink_scan_exact_hot_net_count",
            fanout.sinkScanExactHotNetCount
        );
        appendIntField(
            builder,
            "sink_scan_sampled_hot_net_count",
            fanout.sinkScanSampledHotNetCount
        );
        appendIntField(
            builder,
            "sink_scan_skipped_hot_net_count",
            fanout.sinkScanSkippedHotNetCount
        );
        appendIntField(
            builder,
            "sink_scan_unavailable_hot_net_count",
            fanout.sinkScanUnavailableHotNetCount
        );
        appendBooleanField(builder, "evaluation_limited", fanout.evaluationLimited());
        appendBooleanField(builder, "sink_scan_limited", fanout.sinkScanLimited());
        appendBooleanField(builder, "source_limited", fanout.sourceLimited());
        appendStringField(builder, "status", fanout.status());
        appendIntField(builder, "diagnostic_emit_limit", fanout.diagnosticEmitLimit);
        appendIntField(
            builder,
            "diagnostics_omitted_by_cap_count",
            fanout.diagnosticsOmittedByCapCount
        );
        appendDoubleField(builder, "sink_cluster_score_max", fanout.sinkClusterScoreMax);
        appendStringField(
            builder,
            "sink_cluster_score_max_status",
            fanout.sinkClusterScoreMaxStatus()
        );
        appendFieldName(builder, "top_hot_net_details");
        appendHotNets(builder, fanout.topHotNets, true);
        builder.append("}");
    }

    private static void appendHotNets(
        StringBuilder builder,
        List<HotNetEvidence> hotNets,
        boolean includePrivateDetails
    ) {
        builder.append("[");
        for (int index = 0; index < hotNets.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            HotNetEvidence hotNet = hotNets.get(index);
            builder.append("{");
            appendStringField(builder, "net", hotNet.netName);
            appendIntField(builder, "fanout", hotNet.fanout);
            appendIntField(
                builder,
                "critical_group_coverage",
                hotNet.criticalGroupCoverage
            );
            appendStringField(builder, "load_geometry_status", hotNet.loadGeometryStatus);
            appendIntField(builder, "sink_scan_limit", hotNet.sinkScanLimit);
            appendIntField(
                builder,
                "sink_scan_source_count",
                hotNet.sinkScanSourceCount
            );
            appendIntField(
                builder,
                "sink_scan_inspected_count",
                hotNet.sinkScanInspectedCount
            );
            appendIntField(
                builder,
                "sink_scan_omitted_count",
                hotNet.sinkScanOmittedCount
            );
            appendStringField(builder, "sampling_policy", hotNet.samplingPolicy);
            appendBooleanField(
                builder,
                "sampled_metrics_are_exact",
                hotNet.sampledMetricsAreExact
            );
            appendBooleanField(
                builder,
                "sink_scan_api_materialized_full_list",
                hotNet.sinkScanApiMaterializedFullList
            );
            if (hotNet.loadBboxAreaTiles2 == null) {
                appendUnavailableField(
                    builder,
                    "load_bbox_area_tiles2",
                    hotNet.loadGeometryUnavailableReason
                );
            } else {
                appendIntField(builder, "load_bbox_area_tiles2", hotNet.loadBboxAreaTiles2);
            }
            appendNumberOrUnavailable(
                builder,
                "driver_to_load_centroid_distance_tiles",
                hotNet.driverToLoadCentroidDistanceTiles,
                hotNet.driverDistanceUnavailableReason
            );
            if (includePrivateDetails) {
                appendDoubleField(builder, "sink_cluster_score", hotNet.sinkClusterScore);
                appendIntField(builder, "resolved_load_tile_count", hotNet.resolvedLoadTileCount);
                appendIntField(
                    builder,
                    "unresolved_load_pin_count",
                    hotNet.unresolvedLoadPinCount
                );
                appendBooleanField(
                    builder,
                    "net_has_resolved_route_branch",
                    hotNet.fromResolvedRouteBranch
                );
                appendStringField(builder, "driver_source_pin", hotNet.driverSourcePinName);
                appendStringField(builder, "driver_tile_key", hotNet.driverTileKey);
                if (hotNet.loadBbox != null && hotNet.loadBbox.hasAny()) {
                    appendFieldName(builder, "load_bbox_tiles");
                    appendBbox(builder, hotNet.loadBbox);
                } else {
                    appendUnavailableField(
                        builder,
                        "load_bbox_tiles",
                        hotNet.loadGeometryUnavailableReason
                    );
                }
                appendCoordinateOrUnavailable(
                    builder,
                    "load_centroid_xy",
                    hotNet.loadCentroid,
                    hotNet.loadGeometryUnavailableReason
                );
            }
            builder.append("}");
        }
        builder.append("]");
    }

    private static void appendFanoutDiagnostics(
        StringBuilder builder,
        List<FanoutDiagnostic> diagnostics
    ) {
        builder.append("[");
        for (int index = 0; index < diagnostics.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            FanoutDiagnostic diagnostic = diagnostics.get(index);
            builder.append("{");
            appendStringField(builder, "candidate_group_id", diagnostic.candidateGroupId);
            appendStringField(builder, "net", diagnostic.netName);
            appendStringField(builder, "reason", diagnostic.reason);
            appendBooleanField(
                builder,
                "omitted_from_snapshot",
                diagnostic.omittedFromSnapshot
            );
            if (diagnostic.fanout >= 0) {
                appendIntField(builder, "fanout", diagnostic.fanout);
            }
            if (diagnostic.criticalGroupCoverage >= 0) {
                appendIntField(
                    builder,
                    "critical_group_coverage",
                    diagnostic.criticalGroupCoverage
                );
            }
            if (diagnostic.representativePathRank >= 0) {
                appendIntField(
                    builder,
                    "representative_path_rank",
                    diagnostic.representativePathRank
                );
            }
            if (diagnostic.representativeNetIndex >= 0) {
                appendIntField(
                    builder,
                    "representative_net_index",
                    diagnostic.representativeNetIndex
                );
            }
            if (diagnostic.sinkScanLimit >= 0) {
                appendIntField(builder, "sink_scan_limit", diagnostic.sinkScanLimit);
            }
            if (diagnostic.sinkScanSourceCount >= 0) {
                appendIntField(
                    builder,
                    "sink_scan_source_count",
                    diagnostic.sinkScanSourceCount
                );
            }
            if (diagnostic.sinkScanInspectedCount >= 0) {
                appendIntField(
                    builder,
                    "sink_scan_inspected_count",
                    diagnostic.sinkScanInspectedCount
                );
            }
            if (diagnostic.sinkScanOmittedCount >= 0) {
                appendIntField(
                    builder,
                    "sink_scan_omitted_count",
                    diagnostic.sinkScanOmittedCount
                );
            }
            builder.append("}");
        }
        builder.append("]");
    }

    private static void appendRoutePressureSummary(
        StringBuilder builder,
        RoutePressureSummary summary
    ) {
        builder.append("{");
        appendStringField(builder, "source", ROUTE_PRESSURE_SOURCE);
        appendBooleanField(builder, "computed", summary.computed);
        appendStringField(builder, "definition", ROUTE_PRESSURE_DEFINITION);
        appendStringField(builder, "scope", summary.scope);
        appendStringField(builder, "route_pressure_mode", summary.mode);
        appendStringField(builder, "status", summary.status);
        appendStringField(builder, "cache_status", summary.cacheStatus);
        appendStringField(builder, "cache_lookup_status", summary.cacheLookupStatus);
        appendBooleanField(builder, "cache_reused", summary.cacheReused);
        appendFieldName(builder, "cache_key");
        appendRoutePressureCacheKey(builder, summary.cacheKey);
        appendIntField(builder, "total_nets_visited", summary.totalNetsVisited);
        appendIntField(builder, "routed_nets_with_pips", summary.routedNetsWithPips);
        appendIntField(builder, "routed_pips_considered", summary.routedPipsConsidered);
        appendIntField(builder, "skipped_pips_without_tile", summary.skippedPipsWithoutTile);
        appendIntField(builder, "candidate_window_count", summary.candidateWindowCount);
        appendIntField(builder, "max_route_pressure_regions", summary.maxRegions);
        if (ROUTE_PRESSURE_SCOPE_PATH_GROUP.equals(summary.scope)) {
            appendStringField(builder, "group_id", summary.groupId);
            appendIntField(builder, "expansion_tiles", summary.expansionTiles);
            appendFieldName(builder, "region_bbox_tiles");
            appendBboxCoordinates(builder, summary.regionBBox);
            appendFieldName(builder, "expanded_bbox_tiles");
            appendBboxCoordinates(builder, summary.expandedBBox);
        }
        appendFieldName(builder, "window_size_tiles");
        builder.append("[")
            .append(summary.windowWidth)
            .append(",")
            .append(summary.windowHeight)
            .append("]");
        if (!summary.computed) {
            appendStringField(
                builder,
                "reason",
                summary.reason == null ? "not_computed" : summary.reason
            );
            builder.append("}");
            return;
        }
        appendFieldName(builder, "top_pressure_regions");
        builder.append("[");
        for (int index = 0; index < summary.topRegions.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            PressureRegion region = summary.topRegions.get(index);
            builder.append("{");
            appendStringField(builder, "region_id", region.regionId);
            appendFieldName(builder, "bbox_tiles");
            appendBboxCoordinates(builder, region.bbox);
            appendIntField(builder, "used_pips_in_window", region.usedPipsInWindow);
            appendIntField(
                builder,
                "unique_nets_crossing_window",
                region.uniqueNetsCrossingWindow
            );
            builder.append("}");
        }
        builder.append("]");
        builder.append("}");
    }

    private static void appendRoutePressureCacheKey(
        StringBuilder builder,
        RoutePressureCacheKey key
    ) {
        builder.append("{");
        appendStringField(builder, "checkpoint_path", key.checkpointPath);
        appendLongField(builder, "checkpoint_byte_count", key.byteCount);
        appendStringField(
            builder,
            "checkpoint_sha256_prefix",
            sha256Prefix(key.sha256)
        );
        appendFieldName(builder, "window_size_tiles");
        builder.append("[")
            .append(key.windowWidth)
            .append(",")
            .append(key.windowHeight)
            .append("]");
        appendIntField(builder, "max_route_pressure_regions", key.maxRegions);
        appendStringField(builder, "route_pressure_mode", key.mode);
        appendStringField(builder, "scope_key", key.scopeKey);
        builder.append("}");
    }

    private static void appendRoutePressureDiagnostics(
        StringBuilder builder,
        RoutePressureSummary summary
    ) {
        builder.append("{");
        appendStringField(builder, "source", ROUTE_PRESSURE_SOURCE);
        appendStringField(builder, "definition", ROUTE_PRESSURE_DEFINITION);
        appendStringField(builder, "scope", summary.scope);
        appendStringField(builder, "route_pressure_mode", summary.mode);
        appendStringField(builder, "status", summary.status);
        appendStringField(builder, "cache_status", summary.cacheStatus);
        appendStringField(builder, "cache_lookup_status", summary.cacheLookupStatus);
        appendBooleanField(builder, "cache_reused", summary.cacheReused);
        appendFieldName(builder, "cache_key");
        appendRoutePressureCacheKey(builder, summary.cacheKey);
        appendStringField(
            builder,
            "net_policy",
            "all routed nets with PIPs from loaded DCP; clock and static nets included"
        );
        appendFieldName(builder, "window_size_tiles");
        builder.append("[")
            .append(summary.windowWidth)
            .append(",")
            .append(summary.windowHeight)
            .append("]");
        appendIntField(builder, "total_nets_visited", summary.totalNetsVisited);
        appendIntField(builder, "routed_nets_with_pips", summary.routedNetsWithPips);
        appendIntField(builder, "routed_pips_considered", summary.routedPipsConsidered);
        appendIntField(builder, "skipped_pips_without_tile", summary.skippedPipsWithoutTile);
        appendIntField(builder, "candidate_window_count", summary.candidateWindowCount);
        appendIntField(builder, "emitted_region_count", summary.topRegions.size());
        if (ROUTE_PRESSURE_SCOPE_PATH_GROUP.equals(summary.scope)) {
            appendStringField(builder, "group_id", summary.groupId);
            appendIntField(builder, "expansion_tiles", summary.expansionTiles);
            appendFieldName(builder, "region_bbox_tiles");
            appendBboxCoordinates(builder, summary.regionBBox);
            appendFieldName(builder, "expanded_bbox_tiles");
            appendBboxCoordinates(builder, summary.expandedBBox);
        }
        if (!summary.computed) {
            appendStringField(
                builder,
                "reason",
                summary.reason == null ? "not_computed" : summary.reason
            );
        }
        builder.append("}");
    }

    private static void appendCongestionAndPressureOverlap(
        StringBuilder builder,
        OverlapResult overlap
    ) {
        builder.append("{}");
    }

    private static void appendCongestionAndPressureOverlapDetails(
        StringBuilder builder,
        OverlapResult overlap
    ) {
        builder.append("{");
        appendStringField(
            builder,
            "route_pip_source",
            "emitted Prompt 9 route-branch PIPs for the candidate group"
        );
        appendStringField(
            builder,
            "worst_path_route_pip_set_source",
            overlap.worstPathRoutePipSetSource
        );
        appendIntField(
            builder,
            "total_group_route_pips_considered",
            overlap.totalGroupRoutePipsConsidered
        );
        appendIntField(
            builder,
            "total_worst_path_route_pips_considered",
            overlap.totalWorstPathRoutePipsConsidered
        );
        appendIntField(
            builder,
            "resolved_cell_coordinate_count",
            overlap.resolvedCellCoordinateCount
        );
        appendIntField(
            builder,
            "max_overlap_regions_per_group",
            overlap.maxOverlapRegionsPerGroup
        );
        builder.append("}");
    }

    private static void appendOverlapDiagnostics(
        StringBuilder builder,
        List<OverlapDiagnostic> diagnostics
    ) {
        builder.append("[");
        for (int index = 0; index < diagnostics.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            OverlapDiagnostic diagnostic = diagnostics.get(index);
            builder.append("{");
            appendStringField(builder, "candidate_group_id", diagnostic.candidateGroupId);
            appendStringField(builder, "field", diagnostic.field);
            appendStringField(builder, "reason", diagnostic.reason);
            builder.append("}");
        }
        builder.append("]");
    }

    private static void appendCoordinateOrUnavailable(
        StringBuilder builder,
        String fieldName,
        Coordinate coordinate,
        String reason
    ) {
        if (coordinate == null) {
            appendUnavailableField(builder, fieldName, reason);
            return;
        }
        appendFieldName(builder, fieldName);
        builder.append("[")
            .append(numberJson(coordinate.x))
            .append(",")
            .append(numberJson(coordinate.y))
            .append("]");
    }

    private static void appendNumberOrUnavailable(
        StringBuilder builder,
        String fieldName,
        Double value,
        String reason
    ) {
        if (value == null) {
            appendUnavailableField(builder, fieldName, reason);
            return;
        }
        appendDoubleField(builder, fieldName, value);
    }

    private static void appendLogicBalance(
        StringBuilder builder,
        LogicBalance balance,
        String unavailableReason
    ) {
        builder.append("{");
        appendStringField(builder, "definition", BALANCE_DEFINITION);
        if (balance == null) {
            appendBooleanField(builder, "available", false);
            appendStringField(
                builder,
                "reason",
                unavailableReason == null ? "logic_balance_unavailable" : unavailableReason
            );
        } else {
            appendBooleanField(builder, "available", true);
            appendDoubleField(
                builder,
                "along_launch_to_capture_fraction",
                balance.alongLaunchToCaptureFraction
            );
            appendDoubleField(
                builder,
                "perpendicular_offset_tiles",
                balance.perpendicularOffsetTiles
            );
            appendDoubleField(
                builder,
                "source_side_cell_fraction",
                balance.sourceSideCellFraction
            );
            appendDoubleField(
                builder,
                "sink_side_cell_fraction",
                balance.sinkSideCellFraction
            );
        }
        builder.append("}");
    }

    private static void appendClbHeadroom(StringBuilder builder, ClbHeadroom headroom) {
        if (headroom == null || headroom.value == null) {
            appendUnavailableField(
                builder,
                "clb_site_headroom_in_expanded_bbox",
                headroom == null ? "clb_headroom_unavailable" : headroom.unavailableReason
            );
            return;
        }
        appendDoubleField(builder, "clb_site_headroom_in_expanded_bbox", headroom.value);
        appendFieldName(builder, "clb_site_headroom_details");
        builder.append("{");
        appendStringField(
            builder,
            "definition",
            "CLB-like sites in cell bbox expanded by "
                + headroom.expansionTiles
                + " tile columns/rows; value=(available-occupied)/available."
        );
        appendIntField(builder, "expansion_tiles", headroom.expansionTiles);
        appendIntField(builder, "available_clb_like_sites", headroom.availableClbLikeSites);
        appendIntField(builder, "occupied_clb_like_sites", headroom.occupiedClbLikeSites);
        appendFieldName(builder, "expanded_bbox_tiles");
        appendBbox(builder, headroom.expandedBbox);
        builder.append("}");
    }

    private static void appendEndpointMix(StringBuilder builder, EndpointMix mix) {
        appendFieldName(builder, "hard_block_endpoint_mix");
        builder.append("{");
        if (mix.classifiedEndpointCount <= 0) {
            appendDoubleField(builder, "clb", 0.0);
            appendDoubleField(builder, "bram", 0.0);
            appendDoubleField(builder, "dsp", 0.0);
            appendDoubleField(builder, "uram", 0.0);
            appendIntField(builder, "classified_endpoint_count", 0);
            appendIntField(builder, "unclassified_endpoint_count", mix.unclassifiedEndpointCount);
            appendBooleanField(builder, "available", false);
            appendStringField(builder, "reason", mix.unavailableReason);
            builder.append("}");
            return;
        }
        double count = mix.classifiedEndpointCount;
        appendDoubleField(builder, "clb", mix.clbCount / count);
        appendDoubleField(builder, "bram", mix.bramCount / count);
        appendDoubleField(builder, "dsp", mix.dspCount / count);
        appendDoubleField(builder, "uram", mix.uramCount / count);
        appendIntField(builder, "classified_endpoint_count", mix.classifiedEndpointCount);
        appendIntField(builder, "unclassified_endpoint_count", mix.unclassifiedEndpointCount);
        appendBooleanField(builder, "available", true);
        builder.append("}");
    }

    private static void appendDiagnostics(StringBuilder builder, List<Diagnostic> diagnostics) {
        appendFieldName(builder, "diagnostics");
        builder.append("[");
        for (int index = 0; index < diagnostics.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            Diagnostic diagnostic = diagnostics.get(index);
            builder.append("{");
            appendStringField(builder, "field", diagnostic.field);
            appendStringField(builder, "reason", diagnostic.reason);
            builder.append("}");
        }
        builder.append("]");
    }

    private static void appendBbox(StringBuilder builder, BBox bbox) {
        builder.append("{");
        appendIntField(builder, "xmin", bbox.xmin);
        appendIntField(builder, "xmax", bbox.xmax);
        appendIntField(builder, "ymin", bbox.ymin);
        appendIntField(builder, "ymax", bbox.ymax);
        appendIntField(builder, "area_tiles2", bbox.areaTiles2());
        builder.append("}");
    }

    private static void appendBboxCoordinates(StringBuilder builder, BBox bbox) {
        builder.append("{");
        appendIntField(builder, "xmin", bbox.xmin);
        appendIntField(builder, "xmax", bbox.xmax);
        appendIntField(builder, "ymin", bbox.ymin);
        appendIntField(builder, "ymax", bbox.ymax);
        builder.append("}");
    }

    private static void appendUnavailableField(StringBuilder builder, String fieldName, String reason) {
        appendFieldName(builder, fieldName);
        builder.append("{");
        appendBooleanField(builder, "available", false);
        appendStringField(builder, "reason", reason == null ? "unavailable" : reason);
        builder.append("}");
    }

    private static void appendUnresolvedArray(
        StringBuilder builder,
        String fieldName,
        List<Unresolved> unresolved
    ) {
        appendFieldName(builder, fieldName);
        builder.append("[");
        for (int index = 0; index < unresolved.size(); index++) {
            if (index > 0) {
                builder.append(",");
            }
            Unresolved item = unresolved.get(index);
            builder.append("{");
            appendStringField(builder, "name", item.name);
            appendStringField(builder, "reason", item.reason);
            builder.append("}");
        }
        builder.append("]");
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

    private static void appendBooleanField(StringBuilder builder, String name, boolean value) {
        appendFieldName(builder, name);
        builder.append(value ? "true" : "false");
    }

    private static void appendIntField(StringBuilder builder, String name, int value) {
        appendFieldName(builder, name);
        builder.append(value);
    }

    private static void appendLongField(StringBuilder builder, String name, long value) {
        appendFieldName(builder, name);
        builder.append(value);
    }

    private static void appendDoubleField(StringBuilder builder, String name, double value) {
        appendFieldName(builder, name);
        builder.append(numberJson(value));
    }

    private static String numberJson(double value) {
        if (!Double.isFinite(value)) {
            throw new IllegalArgumentException("RapidWright enrichment produced non-finite geometry");
        }
        double rounded = Math.rint(value * 1_000_000.0) / 1_000_000.0;
        if (Math.abs(rounded) == 0.0) {
            rounded = 0.0;
        }
        if (Math.rint(rounded) == rounded) {
            return Long.toString((long) rounded);
        }
        String text = String.format(Locale.ROOT, "%.6f", rounded);
        while (text.contains(".") && text.endsWith("0")) {
            text = text.substring(0, text.length() - 1);
        }
        if (text.endsWith(".")) {
            text = text.substring(0, text.length() - 1);
        }
        return text;
    }

    private static String sha256Prefix(String sha256) {
        if (sha256 == null || sha256.length() <= 16) {
            return sha256 == null ? "" : sha256;
        }
        return sha256.substring(0, 16);
    }


    private static List<String> uniqueOrdered(List<String> values) {
        LinkedHashSet<String> unique = new LinkedHashSet<>();
        for (String value : values) {
            if (value != null && !value.isBlank()) {
                unique.add(value);
            }
        }
        return new ArrayList<>(unique);
    }
}
