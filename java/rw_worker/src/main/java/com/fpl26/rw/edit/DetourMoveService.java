package com.fpl26.rw.edit;

import com.fpl26.rw.DcpStore;
import com.fpl26.rw.JsonSupport;
import com.fpl26.rw.TimingGraphService;
import com.fpl26.rw.edit.ReplicationModels.PlacementTarget;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.device.Site;

import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

import static com.fpl26.rw.edit.EditJson.intMapJson;
import static com.fpl26.rw.edit.EditJson.jsonValue;
import static com.fpl26.rw.edit.EditJson.optionalStringArrayField;
import static com.fpl26.rw.edit.EditJson.stringArrayJson;
import static com.fpl26.rw.edit.PostMutationEvidence.connectedNetNameStrict;
import static com.fpl26.rw.edit.ReplicationCertificateBuilder.prefixedSha256;
import static com.fpl26.rw.edit.ff.FfDriverFanoutReplication.isSupportedFlipFlop;
import static com.fpl26.rw.edit.lut.LutCellReplication.isSupportedLutCell;

public final class DetourMoveService {
    private static final String MOVE_DETOUR_GUIDED = "move.detour_guided";
    private static final String MOVE_DETOUR_GUIDED_FENCE_AWARE = "move.detour_guided_fence_aware";
    private static final String PLAN_KIND = "detour_local_move_v1";
    private static final String TARGETED_NETS_DELAY = "targeted_nets_delay";

    private final DcpStore store;

    public DetourMoveService(DcpStore store) {
        this.store = store;
    }

    public String plan(String paramsJson) {
        String actionId = JsonSupport.requiredStringField(paramsJson, "action_id");
        String sourceIdentityJson = JsonSupport.requiredObjectField(
            paramsJson,
            "source_checkpoint_identity"
        );
        String actionParamsJson = JsonSupport.requiredObjectField(paramsJson, "action_params");
        String contestPathsJson = JsonSupport.requiredArrayField(
            paramsJson,
            "contest_critical_paths"
        );
        JsonSupport.requiredObjectField(paramsJson, "feature_snapshot");
        List<String> suppressedScopeDigests = optionalStringArrayField(
            paramsJson,
            "suppressed_scope_digests"
        );

        if (!MOVE_DETOUR_GUIDED.equals(actionId) && !MOVE_DETOUR_GUIDED_FENCE_AWARE.equals(actionId)) {
            return error("unsupported_detour_move_action", "unsupported detour move action_id");
        }
        CheckpointIdentityRequest sourceIdentity;
        try {
            sourceIdentity = CheckpointIdentityRequest.fromJson(sourceIdentityJson);
        } catch (RuntimeException exc) {
            return error(
                "rapidwright_checkpoint_identity_mismatch",
                "invalid source_checkpoint_identity: " + exc.getMessage()
            );
        }
        DetourMoveActionParams actionParams;
        try {
            actionParams = DetourMoveActionParams.fromJson(actionId, actionParamsJson);
        } catch (DetourMoveParamException exc) {
            return error(exc.reason, "invalid detour movement action_params");
        } catch (RuntimeException exc) {
            return error("unsupported_detour_move_param", "invalid detour movement action_params");
        }
        List<TimingGraphService.ContestPath> contestPaths;
        try {
            contestPaths = parseContestPaths(contestPathsJson);
        } catch (RuntimeException exc) {
            return error(
                "detour_move_planning_malformed_timing_evidence",
                "contest critical path evidence is malformed: " + exc.getMessage()
            );
        }
        if (contestPaths.isEmpty()) {
            return error(
                "detour_move_planning_no_timing_evidence",
                "contest critical path evidence is required"
            );
        }

        Design design;
        try {
            design = store.requireCurrentForIdentity(
                sourceIdentity.path,
                sourceIdentity.byteCount,
                sourceIdentity.sha256
            );
        } catch (RuntimeException exc) {
            return error("rapidwright_checkpoint_identity_mismatch", exc.getMessage());
        }

        PlannerDiagnostics diagnostics = new PlannerDiagnostics();
        PlanningResult result = planDetourMoveCandidate(
            design,
            actionId,
            sourceIdentity,
            actionParams,
            contestPaths,
            suppressedScopeDigests,
            diagnostics
        );
        if (result.planJson != null && !result.planJson.isEmpty()) {
            return "\"status\":\"ok\",\"movement_plan\":" + result.planJson;
        }
        String reason = result.rejectionReason == null || result.rejectionReason.isEmpty()
            ? "detour_move_planning_no_supported_candidate"
            : result.rejectionReason;
        return errorWithContract(
            reason,
            "no conservative read-only detour movement candidate passed seam 4 filters",
            actionId,
            sourceIdentityJson,
            contestPaths.size(),
            diagnostics
        );
    }

    private static PlanningResult planDetourMoveCandidate(
        Design design,
        String actionId,
        CheckpointIdentityRequest sourceIdentity,
        DetourMoveActionParams actionParams,
        List<TimingGraphService.ContestPath> contestPaths,
        List<String> suppressedScopeDigests,
        PlannerDiagnostics diagnostics
    ) {
        TimingGraphService.CriticalPathSummary summary;
        try {
            summary = new TimingGraphService().extractCriticalPathSummary(
                design,
                Math.min(actionParams.maxCandidateCells, contestPaths.size()),
                2,
                actionParams.maxCandidateCells,
                contestPaths
            );
        } catch (RuntimeException exc) {
            diagnostics.reject("detour_move_planning_timing_summary_unavailable");
            return PlanningResult.rejected("detour_move_planning_timing_summary_unavailable");
        }

        List<MoveCandidate> candidates = new ArrayList<>();
        PlacementSearch.PlacementBucketCollector collector =
            PlacementSearch.beginPlacementBucketCollection();
        try {
            for (TimingGraphService.CriticalPathEvidence path : summary.paths) {
                TimingGraphService.ContestPath contestPath =
                    contestPathByIndex(contestPaths, path.pathIndex);
                if (contestPath == null) {
                    diagnostics.reject("contest_path_not_found");
                    continue;
                }
                List<TimingGraphService.NetEvidence> nets = new ArrayList<>(path.netEvidence);
                nets.sort(
                    Comparator.comparingDouble(
                            (TimingGraphService.NetEvidence evidence) -> evidence.detourRatio
                        )
                        .reversed()
                        .thenComparing(evidence -> evidence.netName)
                );
                for (TimingGraphService.NetEvidence netEvidence : nets) {
                    if (netEvidence.clockLike) {
                        diagnostics.reject("clock_like_net");
                        continue;
                    }
                    if (netEvidence.detourRatio < actionParams.minDetourRatio) {
                        diagnostics.reject("detour_ratio_below_minimum");
                        continue;
                    }
                    for (String cellName : contestPath.cellNames) {
                        if (candidates.size() >= actionParams.maxCandidateCells) {
                            break;
                        }
                        Cell cell = design.getCell(cellName);
                        String filterReason = movableCellFilterReason(cell);
                        if (filterReason != null) {
                            diagnostics.reject(filterReason);
                            diagnostics.addSummary(filterReason, cellName, netEvidence.netName);
                            continue;
                        }
                        List<String> impactedNets = impactedNetsForCell(
                            design,
                            cell,
                            netEvidence.netName,
                            actionParams.maxImpactedNets
                        );
                        if (impactedNets.isEmpty()) {
                            diagnostics.reject("detour_move_impacted_nets_unavailable");
                            diagnostics.addSummary(
                                "detour_move_impacted_nets_unavailable",
                                cellName,
                                netEvidence.netName
                            );
                            continue;
                        }
                        if (impactedNets.size() > actionParams.maxRouteRepairNets) {
                            diagnostics.reject("detour_move_repair_scope_over_cap");
                            diagnostics.addSummary(
                                "detour_move_repair_scope_over_cap",
                                cellName,
                                netEvidence.netName
                            );
                            continue;
                        }
                        PlacementTarget target = placementTargetForCell(
                            design,
                            cell,
                            actionParams
                        );
                        if (target == null) {
                            diagnostics.reject("detour_move_no_legal_empty_target");
                            diagnostics.addSummary(
                                "detour_move_no_legal_empty_target",
                                cellName,
                                netEvidence.netName
                            );
                            continue;
                        }
                        String clockRegionReason = clockRegionFilterReason(
                            design,
                            cell,
                            target,
                            actionParams
                        );
                        if (clockRegionReason != null) {
                            diagnostics.reject(clockRegionReason);
                            diagnostics.addSummary(clockRegionReason, cellName, netEvidence.netName);
                            continue;
                        }
                        String fenceReason = fenceFilterReason(
                            design,
                            target,
                            path,
                            actionParams
                        );
                        if (fenceReason != null) {
                            diagnostics.reject(fenceReason);
                            diagnostics.addSummary(fenceReason, cellName, netEvidence.netName);
                            continue;
                        }
                        double spanReduction = predictedRouteSpanReduction(
                            cell,
                            target,
                            netEvidence,
                            design
                        );
                        if (spanReduction < actionParams.minPredictedRouteSpanReduction) {
                            diagnostics.reject("detour_move_predicted_span_reduction_below_minimum");
                            diagnostics.addSummary(
                                "detour_move_predicted_span_reduction_below_minimum",
                                cellName,
                                netEvidence.netName
                            );
                            continue;
                        }
                        MoveCandidate candidate = MoveCandidate.from(
                            design,
                            actionId,
                            sourceIdentity,
                            actionParams,
                            path,
                            contestPath,
                            netEvidence,
                            cell,
                            target,
                            impactedNets,
                            diagnostics
                        );
                        if (suppressedScopeDigests.contains(candidate.scopeDigest)) {
                            diagnostics.reject("detour_move_scope_suppressed");
                            diagnostics.addSummary(
                                "detour_move_scope_suppressed",
                                cellName,
                                netEvidence.netName
                            );
                            continue;
                        }
                        candidates.add(candidate);
                    }
                }
            }
        } finally {
            diagnostics.placementBucketSummary = PlacementSearch.currentPlacementBucketSummary();
            PlacementSearch.endPlacementBucketCollection(collector);
        }
        if (candidates.isEmpty()) {
            return PlanningResult.rejected("detour_move_planning_no_supported_candidate");
        }
        candidates.sort(MoveCandidate.ORDER);
        return PlanningResult.ok(candidates.get(0).planJson());
    }

    private static String movableCellFilterReason(Cell cell) {
        if (cell == null) {
            return "missing_path_cell";
        }
        if (cell.getSite() == null || cell.getBELName() == null || cell.getBELName().isEmpty()) {
            return "unplaced_cell";
        }
        if (!isFabricSliceSite(cell.getSite())) {
            return "non_clb_cell";
        }
        if (!isSupportedLutCell(cell) && !isSupportedFlipFlop(cell)) {
            return "unsupported_cell";
        }
        String type = cell.getType() == null ? "" : cell.getType().toUpperCase(Locale.ROOT);
        if (
            type.contains("CARRY")
                || type.contains("DSP")
                || type.contains("RAMB")
                || type.contains("URAM")
                || type.contains("BUFG")
                || type.contains("BUFH")
        ) {
            return "unsupported_hard_or_dedicated_cell";
        }
        if (booleanCellMethod(cell, "isLocked") || booleanCellMethod(cell, "isFixed")) {
            return "locked_or_fixed_cell";
        }
        return null;
    }

    private static boolean booleanCellMethod(Cell cell, String methodName) {
        try {
            Object value = cell.getClass().getMethod(methodName).invoke(cell);
            return Boolean.TRUE.equals(value);
        } catch (ReflectiveOperationException | RuntimeException ignored) {
            return false;
        }
    }

    private static boolean isFabricSliceSite(Site site) {
        if (site == null || site.getSiteTypeEnum() == null) {
            return false;
        }
        String type = site.getSiteTypeEnum().name().toUpperCase(Locale.ROOT);
        return type.contains("SLICEL") || type.contains("SLICEM") || type.contains("SLICE");
    }

    private static PlacementTarget placementTargetForCell(
        Design design,
        Cell cell,
        DetourMoveActionParams actionParams
    ) {
        if (isSupportedLutCell(cell)) {
            return PlacementSearch.findEmptyLutPlacementTarget(
                design,
                cell,
                actionParams.searchRadiusTiles
            );
        }
        return PlacementSearch.findEmptyFlipFlopPlacementTarget(
            design,
            cell,
            actionParams.searchRadiusTiles,
            actionParams.onlyUseEmptySites
        );
    }

    private static String clockRegionFilterReason(
        Design design,
        Cell cell,
        PlacementTarget target,
        DetourMoveActionParams actionParams
    ) {
        if (!actionParams.sameClockRegionRequired) {
            return null;
        }
        String sourceRegion = PlacementSearch.siteClockRegion(cell.getSite());
        String targetRegion = PlacementSearch.targetClockRegion(design, target);
        if (!sourceRegion.isEmpty() && sourceRegion.equals(targetRegion)) {
            return null;
        }
        return "target_clock_region_mismatch";
    }

    private static String fenceFilterReason(
        Design design,
        PlacementTarget target,
        TimingGraphService.CriticalPathEvidence path,
        DetourMoveActionParams actionParams
    ) {
        if (!"critical_path_window".equals(actionParams.fenceMode)) {
            return null;
        }
        Site site = target == null ? null : target.resolveSite(design);
        TimingGraphService.BoundingBox expanded =
            path.boundingBox.expandedBy(actionParams.fenceMarginTiles);
        return expanded.contains(site == null ? null : site.getTile())
            ? null
            : "target_outside_critical_path_fence";
    }

    private static List<String> impactedNetsForCell(
        Design design,
        Cell cell,
        String selectedNet,
        int maxImpactedNets
    ) {
        LinkedHashSet<String> nets = new LinkedHashSet<>();
        if (selectedNet != null && !selectedNet.isEmpty() && design.getNet(selectedNet) != null) {
            nets.add(selectedNet);
        }
        try {
            for (String pin : cell.getPinMappingsL2P().keySet()) {
                addConnectedNet(design, cell, pin, nets, maxImpactedNets);
            }
            for (String pin : cell.getPinMappingsP2L().values()) {
                addConnectedNet(design, cell, pin, nets, maxImpactedNets);
            }
        } catch (RuntimeException ignored) {
            return List.of();
        }
        if (nets.size() > maxImpactedNets) {
            return List.of();
        }
        return new ArrayList<>(nets);
    }

    private static void addConnectedNet(
        Design design,
        Cell cell,
        String logicalPin,
        Set<String> nets,
        int maxImpactedNets
    ) {
        if (logicalPin == null || logicalPin.isEmpty() || nets.size() > maxImpactedNets) {
            return;
        }
        String netName = connectedNetNameStrict(design, cell.getName(), logicalPin);
        if (netName != null && !netName.isEmpty()) {
            nets.add(netName);
        }
    }

    private static List<TimingGraphService.ContestPath> parseContestPaths(String pathsJson) {
        List<String> pathObjects = JsonSupport.objectArrayItems(pathsJson);
        List<TimingGraphService.ContestPath> paths = new ArrayList<>();
        for (String pathJson : pathObjects) {
            paths.add(
                new TimingGraphService.ContestPath(
                    JsonSupport.requiredIntField(pathJson, "path_index"),
                    JsonSupport.requiredDoubleField(pathJson, "slack_ns"),
                    JsonSupport.requiredDoubleField(pathJson, "requirement_ns"),
                    JsonSupport.requiredDoubleField(pathJson, "datapath_delay_ns"),
                    JsonSupport.requiredDoubleField(pathJson, "net_delay_ns"),
                    JsonSupport.requiredDoubleField(pathJson, "logic_delay_ns"),
                    JsonSupport.requiredIntField(pathJson, "logic_levels"),
                    JsonSupport.requiredStringField(pathJson, "group"),
                    JsonSupport.requiredStringField(pathJson, "startpoint_pin"),
                    JsonSupport.requiredStringField(pathJson, "endpoint_pin"),
                    JsonSupport.stringArrayField(pathJson, "pins"),
                    JsonSupport.stringArrayField(pathJson, "cells"),
                    JsonSupport.stringArrayField(pathJson, "nets"),
                    JsonSupport.stringArrayField(pathJson, "net_source_pins"),
                    JsonSupport.stringArrayField(pathJson, "net_sink_pins")
                )
            );
        }
        return paths;
    }

    private static TimingGraphService.ContestPath contestPathByIndex(
        List<TimingGraphService.ContestPath> paths,
        int pathIndex
    ) {
        for (TimingGraphService.ContestPath path : paths) {
            if (path.pathIndex == pathIndex) {
                return path;
            }
        }
        return null;
    }

    private static Map<String, Object> fenceEvidence(
        String actionId,
        TimingGraphService.CriticalPathEvidence path,
        DetourMoveActionParams actionParams
    ) {
        Map<String, Object> evidence = new LinkedHashMap<>();
        evidence.put("mode", actionParams.fenceMode);
        evidence.put("fence_mode", actionParams.fenceMode);
        evidence.put("action_id", actionId);
        evidence.put("fence_margin_tiles", actionParams.fenceMarginTiles);
        if ("critical_path_window".equals(actionParams.fenceMode)) {
            TimingGraphService.BoundingBox expanded =
                path.boundingBox.expandedBy(actionParams.fenceMarginTiles);
            evidence.put("path_index", path.pathIndex);
            evidence.put("min_col", expanded.hasTiles() ? expanded.minCol : 0);
            evidence.put("max_col", expanded.hasTiles() ? expanded.maxCol : 0);
            evidence.put("min_row", expanded.hasTiles() ? expanded.minRow : 0);
            evidence.put("max_row", expanded.hasTiles() ? expanded.maxRow : 0);
            evidence.put("target_must_be_inside_window", true);
        }
        return evidence;
    }

    private static Map<String, Object> placementLegalityEvidence(PlacementTarget target) {
        Map<String, Object> evidence = new LinkedHashMap<>();
        evidence.put("status", "legal_empty_site");
        evidence.put("target_site", target.site);
        evidence.put("target_bel", target.bel);
        evidence.put("placement_bucket", "empty_site_legal");
        if (target.belLocalPlacementQualityScore != null) {
            evidence.put("placement_quality_score", target.belLocalPlacementQualityScore);
        }
        evidence.putAll(target.belLocalPlacementQualityEvidence);
        return evidence;
    }

    private static Map<String, Object> repairScope(List<String> impactedNets) {
        Map<String, Object> scope = new LinkedHashMap<>();
        scope.put("mode", TARGETED_NETS_DELAY);
        scope.put("net_names", impactedNets);
        scope.put("pin_names", List.of());
        return scope;
    }

    private static Map<String, Object> routePreservationClaims(
        DetourMoveActionParams actionParams,
        List<String> impactedNets
    ) {
        Map<String, Object> claims = new LinkedHashMap<>();
        claims.put("unaffected_routes_preserved", actionParams.preserveUnaffectedRouteClaims);
        claims.put("only_declared_impacted_nets_require_unroute", true);
        claims.put("declared_impacted_net_count", impactedNets.size());
        claims.put("read_only_plan_no_route_mutation", true);
        return claims;
    }

    private static Map<String, Object> timingEvidence(
        TimingGraphService.CriticalPathEvidence path,
        TimingGraphService.ContestPath contestPath,
        TimingGraphService.NetEvidence netEvidence
    ) {
        Map<String, Object> evidence = new LinkedHashMap<>();
        evidence.put("path_index", path.pathIndex);
        evidence.put("branch_net", netEvidence.netName);
        evidence.put("detour_ratio", netEvidence.detourRatio);
        evidence.put("routed_path_length", netEvidence.routedPathLength);
        evidence.put("direct_tile_distance", netEvidence.directTileDistance);
        evidence.put("slack_ns", contestPath.slackNs);
        evidence.put("net_delay_fraction", path.netDelayFraction);
        evidence.put("clock_region_span", netEvidence.clockRegionSpan);
        evidence.put("source", "vivado_contest_paths_plus_rapidwright_route_evidence");
        return evidence;
    }

    private static Map<String, Object> movedCell(Cell cell) {
        Map<String, Object> moved = new LinkedHashMap<>();
        moved.put("cell_name", cell.getName());
        moved.put("cell_type", cell.getType());
        moved.put("cell_kind", isSupportedFlipFlop(cell) ? "ff" : "lut");
        moved.put("site", cell.getSiteName());
        moved.put("bel", cell.getBELName());
        moved.put("clock_region", PlacementSearch.siteClockRegion(cell.getSite()));
        return moved;
    }

    private static Map<String, Object> targetPlacement(
        Design design,
        Cell cell,
        PlacementTarget target
    ) {
        Map<String, Object> placement = target.toMap("move_0");
        placement.put("cell_name", cell.getName());
        placement.put("clock_region", PlacementSearch.targetClockRegion(design, target));
        return placement;
    }

    private static Map<String, Object> scoreComponents(
        Cell cell,
        PlacementTarget target,
        TimingGraphService.NetEvidence netEvidence,
        int manhattanDistance
    ) {
        Map<String, Object> components = new LinkedHashMap<>();
        double spanReduction = predictedRouteSpanReduction(netEvidence, manhattanDistance);
        double quality = PlacementSearch.belLocalPlacementQualityScore(target);
        components.put("detour_ratio", netEvidence.detourRatio);
        components.put("routed_path_length", netEvidence.routedPathLength);
        components.put("direct_tile_distance", netEvidence.directTileDistance);
        components.put("source_to_target_manhattan_distance", manhattanDistance);
        components.put("predicted_route_span_reduction", spanReduction);
        components.put("target_placement_quality_score", quality);
        components.put("clock_region_cost", 0.0);
        components.put("hard_block_penalty", 0.0);
        components.put("route_fragility_risk", 0.0);
        components.put("cell_kind", isSupportedFlipFlop(cell) ? "ff" : "lut");
        return components;
    }

    private static double predictedRouteSpanReduction(
        Cell cell,
        PlacementTarget target,
        TimingGraphService.NetEvidence netEvidence,
        Design design
    ) {
        int distance = manhattanDistance(cell, target, design);
        return predictedRouteSpanReduction(netEvidence, distance);
    }

    private static double predictedRouteSpanReduction(
        TimingGraphService.NetEvidence netEvidence,
        int distance
    ) {
        return netEvidence.routedPathLength <= 0
            ? 0.0
            : Math.max(0.0, (double) (netEvidence.routedPathLength - distance)
                / (double) Math.max(1, netEvidence.routedPathLength));
    }

    private static int manhattanDistance(Cell cell, PlacementTarget target, Design design) {
        Site source = cell.getSite();
        Site dest = target.resolveSite(design);
        if (source == null || dest == null) {
            return 0;
        }
        return Math.abs(source.getInstanceX() - dest.getInstanceX())
            + Math.abs(source.getInstanceY() - dest.getInstanceY());
    }

    private static double plannerScore(Map<String, Object> components) {
        return Math.max(
            0.0,
            doubleComponent(components, "detour_ratio")
                + doubleComponent(components, "predicted_route_span_reduction")
                + doubleComponent(components, "target_placement_quality_score")
        );
    }

    private static double doubleComponent(Map<String, Object> values, String key) {
        Object value = values.get(key);
        return value instanceof Number number ? number.doubleValue() : 0.0;
    }

    private static String movementScopeDigest(Map<String, Object> plan) {
        Map<String, Object> scope = new LinkedHashMap<>();
        for (String key : List.of(
            "plan_kind",
            "action_id",
            "normalized_action_params",
            "source_checkpoint_identity",
            "moved_cells",
            "target_placements",
            "impacted_nets",
            "repair_scope"
        )) {
            scope.put(key, plan.get(key));
        }
        return prefixedSha256("detour-move-scope-sha256", scope);
    }

    private static String movementPlanDigest(Map<String, Object> plan) {
        Map<String, Object> semantic = new LinkedHashMap<>();
        for (Map.Entry<String, Object> entry : plan.entrySet()) {
            if (!"plan_digest".equals(entry.getKey()) && !"scope_digest".equals(entry.getKey())) {
                semantic.put(entry.getKey(), entry.getValue());
            }
        }
        return prefixedSha256("detour-move-plan-sha256", semantic);
    }

    private static String error(String reason, String message) {
        return "\"status\":\"error\""
            + ",\"rejection_reason\":\"" + JsonSupport.escape(reason) + "\""
            + ",\"message\":\"" + JsonSupport.escape(message) + "\"";
    }

    private static String errorWithContract(
        String reason,
        String message,
        String actionId,
        String sourceIdentityJson,
        int timingPathCount,
        PlannerDiagnostics diagnostics
    ) {
        return error(reason, message)
            + ",\"planner_contract\":{"
            + "\"plan_kind\":\"" + PLAN_KIND + "\""
            + ",\"planner_stage\":\"p7_seam4_minimal_conservative_planner\""
            + ",\"action_id\":\"" + JsonSupport.escape(actionId) + "\""
            + ",\"source_checkpoint_identity\":" + sourceIdentityJson
            + ",\"contest_critical_path_count\":" + timingPathCount
            + ",\"read_only\":true"
            + ",\"no_candidate_dcp_written\":true"
            + ",\"occupied_site_free_bel_enabled\":false"
            + ",\"rejected_counts_by_reason\":" + intMapJson(diagnostics.rejectedCounts)
            + ",\"rejected_candidate_summaries\":" + jsonValue(diagnostics.summaries, false)
            + ",\"placement_bucket_summary\":" + jsonValue(diagnostics.placementBucketSummary, false)
            + "}";
    }

    private static final class MoveCandidate {
        private static final Comparator<MoveCandidate> ORDER =
            Comparator.comparingDouble((MoveCandidate candidate) -> candidate.score)
                .reversed()
                .thenComparing(candidate -> candidate.cellName)
                .thenComparing(candidate -> candidate.targetKey);

        private final double score;
        private final String cellName;
        private final String targetKey;
        private final String scopeDigest;
        private final Map<String, Object> plan;

        private MoveCandidate(
            double score,
            String cellName,
            String targetKey,
            String scopeDigest,
            Map<String, Object> plan
        ) {
            this.score = score;
            this.cellName = cellName;
            this.targetKey = targetKey;
            this.scopeDigest = scopeDigest;
            this.plan = plan;
        }

        private static MoveCandidate from(
            Design design,
            String actionId,
            CheckpointIdentityRequest sourceIdentity,
            DetourMoveActionParams actionParams,
            TimingGraphService.CriticalPathEvidence path,
            TimingGraphService.ContestPath contestPath,
            TimingGraphService.NetEvidence netEvidence,
            Cell cell,
            PlacementTarget target,
            List<String> impactedNets,
            PlannerDiagnostics diagnostics
        ) {
            int distance = manhattanDistance(cell, target, design);
            Map<String, Object> components = scoreComponents(cell, target, netEvidence, distance);
            double score = plannerScore(components);

            Map<String, Object> plan = new LinkedHashMap<>();
            plan.put("schema_version", 1);
            plan.put("plan_kind", PLAN_KIND);
            plan.put("action_id", actionId);
            plan.put("preset_ref", actionId);
            plan.put("normalized_action_params", actionParams.toMap());
            plan.put("selected_planner_caps", actionParams.toMap());
            plan.put("source_checkpoint_identity", sourceIdentity.toMap());
            plan.put("selected_timing_evidence", timingEvidence(path, contestPath, netEvidence));
            plan.put("moved_cells", List.of(movedCell(cell)));
            plan.put("target_placements", List.of(targetPlacement(design, cell, target)));
            plan.put("target_legality_evidence", placementLegalityEvidence(target));
            plan.put("fence_evidence", fenceEvidence(actionId, path, actionParams));
            plan.put("impacted_nets", impactedNets);
            plan.put("repair_scope", repairScope(impactedNets));
            plan.put("route_preservation_claims", routePreservationClaims(actionParams, impactedNets));
            plan.put("planner_score", score);
            plan.put("planner_score_components", components);
            plan.put("rejected_counts_by_reason", new LinkedHashMap<>(diagnostics.rejectedCounts));
            plan.put("rejected_candidate_summaries", new ArrayList<>(diagnostics.summaries));
            plan.put("placement_bucket_summary", PlacementSearch.currentPlacementBucketSummary());
            plan.put("scope_digest", movementScopeDigest(plan));
            plan.put("plan_digest", movementPlanDigest(plan));
            return new MoveCandidate(
                score,
                cell.getName(),
                target.placementKey(),
                String.valueOf(plan.get("scope_digest")),
                plan
            );
        }

        private String planJson() {
            return jsonValue(plan, false);
        }
    }

    private static final class PlannerDiagnostics {
        private static final int MAX_SUMMARIES = 24;

        private final Map<String, Integer> rejectedCounts = new LinkedHashMap<>();
        private final List<Map<String, Object>> summaries = new ArrayList<>();
        private Map<String, Object> placementBucketSummary = Map.of();

        private void reject(String reason) {
            rejectedCounts.put(reason, rejectedCounts.getOrDefault(reason, 0) + 1);
        }

        private void addSummary(String reason, String cellName, String netName) {
            if (summaries.size() >= MAX_SUMMARIES) {
                return;
            }
            Map<String, Object> summary = new LinkedHashMap<>();
            summary.put("reason", reason);
            summary.put("cell_name", cellName == null ? "" : cellName);
            summary.put("net_name", netName == null ? "" : netName);
            summaries.add(summary);
        }
    }

    private static final class PlanningResult {
        private final String planJson;
        private final String rejectionReason;

        private PlanningResult(String planJson, String rejectionReason) {
            this.planJson = planJson;
            this.rejectionReason = rejectionReason;
        }

        private static PlanningResult ok(String planJson) {
            return new PlanningResult(planJson, "");
        }

        private static PlanningResult rejected(String reason) {
            return new PlanningResult("", reason);
        }
    }

    private static final class DetourMoveActionParams {
        private final int maxCandidateCells;
        private final int maxMovedCells;
        private final int maxCandidateSitesPerCell;
        private final int searchRadiusTiles;
        private final boolean sameClockRegionRequired;
        private final boolean onlyUseEmptySites;
        private final boolean allowOccupiedSiteFreeBel;
        private final int maxImpactedNets;
        private final int maxRouteRepairNets;
        private final double minDetourRatio;
        private final double minPredictedRouteSpanReduction;
        private final double maxBoundaryRouteCost;
        private final String fenceMode;
        private final int fenceMarginTiles;
        private final boolean avoidHardBlockColumns;
        private final String repairMode;
        private final int timeoutSec;
        private final boolean preserveUnaffectedRouteClaims;

        private DetourMoveActionParams(
            int maxCandidateCells,
            int maxMovedCells,
            int maxCandidateSitesPerCell,
            int searchRadiusTiles,
            boolean sameClockRegionRequired,
            boolean onlyUseEmptySites,
            boolean allowOccupiedSiteFreeBel,
            int maxImpactedNets,
            int maxRouteRepairNets,
            double minDetourRatio,
            double minPredictedRouteSpanReduction,
            double maxBoundaryRouteCost,
            String fenceMode,
            int fenceMarginTiles,
            boolean avoidHardBlockColumns,
            String repairMode,
            int timeoutSec,
            boolean preserveUnaffectedRouteClaims
        ) {
            this.maxCandidateCells = maxCandidateCells;
            this.maxMovedCells = maxMovedCells;
            this.maxCandidateSitesPerCell = maxCandidateSitesPerCell;
            this.searchRadiusTiles = searchRadiusTiles;
            this.sameClockRegionRequired = sameClockRegionRequired;
            this.onlyUseEmptySites = onlyUseEmptySites;
            this.allowOccupiedSiteFreeBel = allowOccupiedSiteFreeBel;
            this.maxImpactedNets = maxImpactedNets;
            this.maxRouteRepairNets = maxRouteRepairNets;
            this.minDetourRatio = minDetourRatio;
            this.minPredictedRouteSpanReduction = minPredictedRouteSpanReduction;
            this.maxBoundaryRouteCost = maxBoundaryRouteCost;
            this.fenceMode = fenceMode;
            this.fenceMarginTiles = fenceMarginTiles;
            this.avoidHardBlockColumns = avoidHardBlockColumns;
            this.repairMode = repairMode;
            this.timeoutSec = timeoutSec;
            this.preserveUnaffectedRouteClaims = preserveUnaffectedRouteClaims;
        }

        private static DetourMoveActionParams fromJson(String actionId, String json) {
            int maxCandidateCells = requiredPositiveInt(json, "max_candidate_cells");
            int maxMovedCells = requiredPositiveInt(json, "max_moved_cells");
            int maxCandidateSitesPerCell = requiredPositiveInt(
                json,
                "max_candidate_sites_per_cell"
            );
            int searchRadiusTiles = requiredPositiveInt(json, "search_radius_tiles");
            boolean sameClockRegionRequired = JsonSupport.requiredBooleanField(
                json,
                "same_clock_region_required"
            );
            boolean onlyUseEmptySites = JsonSupport.requiredBooleanField(
                json,
                "only_use_empty_sites"
            );
            boolean allowOccupied = JsonSupport.requiredBooleanField(
                json,
                "allow_occupied_site_free_bel"
            );
            if (allowOccupied) {
                throw new DetourMoveParamException("occupied_site_move_blocked");
            }
            int maxImpactedNets = requiredPositiveInt(json, "max_impacted_nets");
            int maxRouteRepairNets = requiredPositiveInt(json, "max_route_repair_nets");
            double minDetourRatio = requiredPositiveDouble(json, "min_detour_ratio");
            double minPredictedRouteSpanReduction = requiredNonNegativeDouble(
                json,
                "min_predicted_route_span_reduction"
            );
            double maxBoundaryRouteCost = requiredNonNegativeDouble(
                json,
                "max_boundary_route_cost"
            );
            String fenceMode = JsonSupport.requiredStringField(json, "fence_mode");
            if (!"none".equals(fenceMode) && !"critical_path_window".equals(fenceMode)) {
                throw new DetourMoveParamException("invalid_detour_move_fence_mode");
            }
            if (MOVE_DETOUR_GUIDED.equals(actionId) && !"none".equals(fenceMode)) {
                throw new DetourMoveParamException("invalid_detour_move_fence_mode");
            }
            int fenceMarginTiles = requiredNonNegativeInt(json, "fence_margin_tiles");
            boolean avoidHardBlockColumns = JsonSupport.requiredBooleanField(
                json,
                "avoid_hard_block_columns"
            );
            String repairMode = JsonSupport.requiredStringField(json, "repair_mode");
            if (!TARGETED_NETS_DELAY.equals(repairMode)) {
                throw new DetourMoveParamException("invalid_detour_move_repair_mode");
            }
            int timeoutSec = requiredPositiveInt(json, "timeout_sec");
            boolean preserveUnaffectedRouteClaims = JsonSupport.requiredBooleanField(
                json,
                "preserve_unaffected_route_claims"
            );
            return new DetourMoveActionParams(
                maxCandidateCells,
                maxMovedCells,
                maxCandidateSitesPerCell,
                searchRadiusTiles,
                sameClockRegionRequired,
                onlyUseEmptySites,
                allowOccupied,
                maxImpactedNets,
                maxRouteRepairNets,
                minDetourRatio,
                minPredictedRouteSpanReduction,
                maxBoundaryRouteCost,
                fenceMode,
                fenceMarginTiles,
                avoidHardBlockColumns,
                repairMode,
                timeoutSec,
                preserveUnaffectedRouteClaims
            );
        }

        private Map<String, Object> toMap() {
            Map<String, Object> values = new LinkedHashMap<>();
            values.put("max_candidate_cells", maxCandidateCells);
            values.put("max_moved_cells", maxMovedCells);
            values.put("max_candidate_sites_per_cell", maxCandidateSitesPerCell);
            values.put("search_radius_tiles", searchRadiusTiles);
            values.put("same_clock_region_required", sameClockRegionRequired);
            values.put("only_use_empty_sites", onlyUseEmptySites);
            values.put("allow_occupied_site_free_bel", allowOccupiedSiteFreeBel);
            values.put("max_impacted_nets", maxImpactedNets);
            values.put("max_route_repair_nets", maxRouteRepairNets);
            values.put("min_detour_ratio", minDetourRatio);
            values.put("min_predicted_route_span_reduction", minPredictedRouteSpanReduction);
            values.put("max_boundary_route_cost", maxBoundaryRouteCost);
            values.put("fence_mode", fenceMode);
            values.put("fence_margin_tiles", fenceMarginTiles);
            values.put("avoid_hard_block_columns", avoidHardBlockColumns);
            values.put("repair_mode", repairMode);
            values.put("timeout_sec", timeoutSec);
            values.put("preserve_unaffected_route_claims", preserveUnaffectedRouteClaims);
            return values;
        }
    }

    private static final class DetourMoveParamException extends RuntimeException {
        private final String reason;

        private DetourMoveParamException(String reason) {
            super(reason);
            this.reason = reason;
        }
    }

    private static int requiredPositiveInt(String json, String fieldName) {
        int value = JsonSupport.requiredIntField(json, fieldName);
        if (value <= 0) {
            throw new IllegalArgumentException(fieldName + " must be positive");
        }
        return value;
    }

    private static int requiredNonNegativeInt(String json, String fieldName) {
        int value = JsonSupport.requiredIntField(json, fieldName);
        if (value < 0) {
            throw new IllegalArgumentException(fieldName + " must be non-negative");
        }
        return value;
    }

    private static double requiredPositiveDouble(String json, String fieldName) {
        double value = JsonSupport.requiredDoubleField(json, fieldName);
        if (!Double.isFinite(value) || value <= 0.0) {
            throw new IllegalArgumentException(fieldName + " must be positive");
        }
        return value;
    }

    private static double requiredNonNegativeDouble(String json, String fieldName) {
        double value = JsonSupport.requiredDoubleField(json, fieldName);
        if (!Double.isFinite(value) || value < 0.0) {
            throw new IllegalArgumentException(fieldName + " must be non-negative");
        }
        return value;
    }

    private static final class CheckpointIdentityRequest {
        private final Path path;
        private final long byteCount;
        private final String sha256;

        private CheckpointIdentityRequest(Path path, long byteCount, String sha256) {
            this.path = path;
            this.byteCount = byteCount;
            this.sha256 = sha256;
        }

        private static CheckpointIdentityRequest fromJson(String json) {
            Path path = Path.of(JsonSupport.requiredStringField(json, "path"))
                .toAbsolutePath()
                .normalize();
            long byteCount = JsonSupport.requiredLongField(json, "byte_count");
            if (byteCount < 0) {
                throw new IllegalArgumentException("byte_count must be non-negative");
            }
            String sha256 = JsonSupport.requiredStringField(json, "sha256");
            if (!sha256.matches("[0-9a-fA-F]{64}")) {
                throw new IllegalArgumentException("sha256 must be a 64-character hex string");
            }
            return new CheckpointIdentityRequest(
                path,
                byteCount,
                sha256.toLowerCase(Locale.ROOT)
            );
        }

        private Map<String, Object> toMap() {
            Map<String, Object> identity = new LinkedHashMap<>();
            identity.put("path", path.toString());
            identity.put("byte_count", byteCount);
            identity.put("sha256", sha256);
            return identity;
        }
    }
}
