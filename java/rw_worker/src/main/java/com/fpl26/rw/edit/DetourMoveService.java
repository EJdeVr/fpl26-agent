package com.fpl26.rw.edit;

import com.fpl26.rw.DcpStore;
import com.fpl26.rw.JsonSupport;
import com.fpl26.rw.TimingGraphService;
import com.fpl26.rw.edit.ReplicationModels.PlacementTarget;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.device.BEL;
import com.xilinx.rapidwright.device.Site;

import java.io.IOException;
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
import static com.fpl26.rw.edit.ReplicationCertificateBuilder.candidateIdentityMap;
import static com.fpl26.rw.edit.ReplicationCertificateBuilder.prefixedSha256;
import static com.fpl26.rw.edit.ff.FfDriverFanoutReplication.isSupportedFlipFlop;
import static com.fpl26.rw.edit.lut.LutCellReplication.isSupportedLutCell;

public final class DetourMoveService {
    private static final String MOVE_DETOUR_GUIDED = "move.detour_guided";
    private static final String MOVE_DETOUR_GUIDED_FENCE_AWARE = "move.detour_guided_fence_aware";
    private static final String PLAN_KIND = "detour_local_move_v1";
    private static final String TARGETED_NETS_DELAY = "targeted_nets_delay";
    private static final List<String> FEATURE_SNAPSHOT_REQUIRED_FIELDS = List.of(
        "schema_version",
        "benchmark_id",
        "design_scale",
        "lut_count",
        "ff_count",
        "dsp_count",
        "bram_count",
        "uram_count",
        "contest",
        "net_delay_fraction_top20_mean",
        "logic_delay_fraction_top20_mean",
        "shared_net_count_top20",
        "shared_cell_count_top20",
        "max_shared_net_path_count",
        "max_shared_cell_path_count",
        "max_detour_ratio",
        "mean_detour_ratio_top10",
        "path_spread_tiles_mean",
        "path_spread_tiles_max",
        "critical_region_clb_site_headroom",
        "fanout_hot_net_count",
        "max_hot_net_fanout",
        "fanout_cluster_score",
        "fanout_cluster_score_max",
        "congestion_score",
        "clock_region_span_mean",
        "hard_block_crossing_score",
        "block_endpoint_mix",
        "hold_margin_min_ns",
        "route_fragility_score",
        "pathology_guess",
        "pathology_confidence"
    );
    private static final Map<String, DetourMoveHardCaps> P7_HARD_CAPS = Map.of(
        MOVE_DETOUR_GUIDED,
        new DetourMoveHardCaps(16, 1, 16, 16, 12, 12, 8.0, 0, 240),
        MOVE_DETOUR_GUIDED_FENCE_AWARE,
        new DetourMoveHardCaps(32, 1, 32, 30, 24, 24, 12.0, 12, 300)
    );

    private final DcpStore store;

    public DetourMoveService(DcpStore store) {
        this.store = store;
    }

    public String apply(String paramsJson) {
        Path candidateDcp = Path.of(
            JsonSupport.requiredStringField(paramsJson, "candidate_dcp_path")
        ).toAbsolutePath().normalize();
        String actionId = JsonSupport.requiredStringField(paramsJson, "action_id");
        if (!MOVE_DETOUR_GUIDED.equals(actionId) && !MOVE_DETOUR_GUIDED_FENCE_AWARE.equals(actionId)) {
            return error("unsupported_detour_move_action", "unsupported detour move action_id");
        }
        String sourceIdentityJson = JsonSupport.requiredObjectField(
            paramsJson,
            "source_checkpoint_identity"
        );
        String actionParamsJson = JsonSupport.requiredObjectField(paramsJson, "action_params");
        String planDigest = JsonSupport.requiredStringField(paramsJson, "plan_digest");
        String planJson = JsonSupport.requiredObjectField(paramsJson, "movement_plan");
        String candidateId = JsonSupport.optionalStringField(paramsJson, "candidate_id");
        int iteration = JsonSupport.optionalIntField(paramsJson, "iteration", 0);
        String presetRef = JsonSupport.optionalStringField(paramsJson, "preset_ref");
        if (presetRef.isEmpty()) {
            presetRef = actionId;
        }
        if (candidateId.isEmpty() || iteration <= 0) {
            return error(
                "detour_move_proof_identity_required",
                "detour move apply requires candidate_id and positive iteration"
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
        if (!planDigest.startsWith("detour-move-plan-sha256:")) {
            return error("invalid_detour_move_plan", "plan_digest must use detour-move-plan-sha256");
        }
        Map<String, Object> planPayload;
        try {
            planPayload = parseObject(planJson, "movement_plan");
        } catch (IllegalArgumentException exc) {
            return error("invalid_detour_move_plan", exc.getMessage());
        }
        String embeddedPlanDigest = stringValue(planPayload.get("plan_digest"));
        String recomputedPlanDigest;
        try {
            recomputedPlanDigest = movementPlanDigest(planPayload);
        } catch (IllegalArgumentException exc) {
            return error("invalid_detour_move_plan", exc.getMessage());
        }
        if (
            !planDigest.equals(recomputedPlanDigest)
                || (!embeddedPlanDigest.isEmpty()
                    && !embeddedPlanDigest.equals(recomputedPlanDigest))
        ) {
            return error(
                "detour_move_plan_digest_mismatch",
                "plan_digest does not match the supplied movement_plan payload"
            );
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
        String candidatePathSafetyReason = detourMoveCandidatePathSafetyReason(
            candidateDcp,
            sourceIdentity
        );
        if (candidatePathSafetyReason != null) {
            return error(
                "detour_move_candidate_path_unsafe",
                candidatePathSafetyReason
            );
        }
        MovementApplyPlan plan;
        try {
            plan = MovementApplyPlan.fromPayload(planPayload);
        } catch (IllegalArgumentException exc) {
            return error("invalid_detour_move_plan", exc.getMessage());
        }
        String contractError = plan.contractError(actionId, sourceIdentity, actionParams);
        if (contractError != null) {
            return error("detour_move_plan_contract_mismatch", contractError);
        }
        String recomputedScopeDigest = movementScopeDigest(planPayload);
        if (!plan.scopeDigest.equals(recomputedScopeDigest)) {
            return error(
                "detour_move_scope_digest_mismatch",
                "scope_digest does not match the supplied movement_plan payload"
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

        Cell cell = design.getCell(plan.cellName);
        if (cell == null) {
            return error("detour_move_source_cell_missing", "planned moved cell is absent: " + plan.cellName);
        }
        String cellFilter = movableCellFilterReason(cell);
        if (cellFilter != null) {
            return error("detour_move_source_cell_not_movable", cellFilter);
        }
        if (!plan.sourceSite.equals(cell.getSiteName()) || !plan.sourceBel.equals(cell.getBELName())) {
            return error(
                "detour_move_original_placement_mismatch",
                "planned source site/BEL no longer matches the loaded checkpoint"
            );
        }
        PlacementTarget target = new PlacementTarget("move_0", plan.targetSite, plan.targetBel);
        String targetLegalityReason = applyTargetLegalityRejectionReason(
            design,
            cell,
            target,
            actionParams
        );
        if (targetLegalityReason != null) {
            return error(
                "detour_move_target_placement_illegal",
                "planned target failed apply legality revalidation: " + targetLegalityReason
            );
        }
        String clockReason = clockRegionFilterReason(design, cell, target, actionParams);
        if (clockReason != null) {
            return error("detour_move_target_placement_illegal", clockReason);
        }

        List<String> currentIncidentNets = impactedNetsForCell(
            design,
            cell,
            plan.branchNet,
            actionParams.maxImpactedNets
        );
        if (currentIncidentNets.isEmpty()) {
            return error(
                "detour_move_impacted_nets_unavailable",
                "could not enumerate incident nets for planned cell"
            );
        }
        LinkedHashSet<String> declaredImpacted = new LinkedHashSet<>(plan.impactedNets);
        LinkedHashSet<String> currentIncident = new LinkedHashSet<>(currentIncidentNets);
        if (!currentIncident.contains(plan.branchNet)) {
            return error(
                "detour_move_branch_net_not_incident_to_cell",
                "planned branch net is not incident to the moved cell"
            );
        }
        if (!declaredImpacted.equals(currentIncident)) {
            return error(
                "detour_move_impacted_scope_mismatch",
                "declared impacted_nets must exactly match current incident nets for the moved cell"
            );
        }
        if (!declaredImpacted.containsAll(plan.repairNetNames)) {
            return error(
                "detour_move_repair_scope_mismatch",
                "repair_scope.net_names must be a subset of impacted_nets"
            );
        }
        List<Net> netsToUnroute = new ArrayList<>();
        for (String netName : plan.impactedNets) {
            String safetyReason = impactedNetSafetyRejectionReason(design, netName);
            if (safetyReason != null) {
                return error(safetyReason, "unsafe impacted net rejected: " + netName);
            }
            netsToUnroute.add(design.getNet(netName));
        }

        boolean mutationStarted = false;
        try {
            mutationStarted = true;
            for (Net net : netsToUnroute) {
                net.unroute();
            }
            placeExistingCellUsingRapidWrightPlacementApis(design, cell, target);
            if (!plan.targetSite.equals(cell.getSiteName()) || !plan.targetBel.equals(cell.getBELName())) {
                throw new IllegalStateException("moved cell did not land on planned target site/BEL");
            }
            DcpStore.CheckpointState candidateState = store.writeCurrent(candidateDcp);
            Map<String, Object> candidateIdentity = candidateIdentityMap(candidateState);
            Map<String, Object> changedObjects = changedObjects(
                plan.cellName,
                plan.sourceSite,
                plan.targetSite,
                plan.impactedNets
            );
            Map<String, Object> repairScope = plan.repairScopeWithMovedCells();
            Map<String, Object> movementProof = movementProof(
                candidateId,
                iteration,
                actionId,
                presetRef,
                actionParams,
                sourceIdentity.toMap(),
                candidateIdentity,
                plan,
                changedObjects,
                repairScope
            );
            return "\"status\":\"ok\""
                + ",\"candidate_dcp_path\":\"" + JsonSupport.escape(candidateDcp.toString()) + "\""
                + ",\"source_checkpoint_identity\":" + jsonValue(sourceIdentity.toMap(), false)
                + ",\"candidate_checkpoint_identity\":" + jsonValue(candidateIdentity, false)
                + ",\"movement_plan\":" + planJson
                + ",\"changed_objects\":" + jsonValue(changedObjects, false)
                + ",\"repair_scope\":" + jsonValue(repairScope, false)
                + ",\"movement_proof\":" + jsonValue(movementProof, false)
                + ",\"plan_digest\":\"" + JsonSupport.escape(planDigest) + "\""
                + ",\"scope_digest\":\"" + JsonSupport.escape(plan.scopeDigest) + "\"";
        } catch (RuntimeException | IOException exc) {
            String recovery = mutationStarted ? recoverSourceAfterDetourMoveFailure(sourceIdentity) : "";
            String reason = recovery.isEmpty() ? "detour_move_apply_failed" : "rapidwright_recovery_failed";
            return error(
                reason,
                "detour move apply failed: " + exc.getMessage() + recovery
            );
        }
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
        String featureSnapshotJson = JsonSupport.requiredObjectField(paramsJson, "feature_snapshot");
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
        FeatureSnapshotContract featureSnapshot;
        try {
            featureSnapshot = FeatureSnapshotContract.fromJson(featureSnapshotJson, sourceIdentity);
        } catch (FeatureSnapshotException exc) {
            return error(exc.reason, "invalid detour feature_snapshot: " + exc.getMessage());
        } catch (RuntimeException exc) {
            return error(
                "detour_move_feature_snapshot_invalid",
                "invalid detour feature_snapshot: " + exc.getMessage()
            );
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
            featureSnapshot,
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
        FeatureSnapshotContract featureSnapshot,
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
                        if (!cellIncidentToNet(design, cell, netEvidence.netName, actionParams.maxImpactedNets)) {
                            diagnostics.reject("detour_move_branch_net_not_incident_to_cell");
                            diagnostics.addSummary(
                                "detour_move_branch_net_not_incident_to_cell",
                                cellName,
                                netEvidence.netName
                            );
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
                        String impactedNetSafetyReason = impactedNetSafetyRejectionReason(
                            design,
                            impactedNets
                        );
                        if (impactedNetSafetyReason != null) {
                            diagnostics.reject(impactedNetSafetyReason);
                            diagnostics.addSummary(
                                impactedNetSafetyReason,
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
                            featureSnapshot,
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

    private static String applyTargetLegalityRejectionReason(
        Design design,
        Cell cell,
        PlacementTarget target,
        DetourMoveActionParams actionParams
    ) {
        Map<String, Object> evidence = PlacementSearch.belLocalPlacementQualityEvidence(
            design,
            cell,
            target,
            actionParams.onlyUseEmptySites
        );
        if (!"legal".equals(String.valueOf(evidence.get("placement_legality_status")))) {
            return String.valueOf(
                evidence.getOrDefault(
                    "placement_legality_rejection_reason",
                    "placement_legality_rejected"
                )
            );
        }
        for (String requiredFlag : List.of(
            "target_bel_free",
            "placement_bel_type_compatible",
            "required_site_wires_available",
            "ff_control_set_compatible",
            "no_existing_placed_cell_conflict"
        )) {
            if (!Boolean.TRUE.equals(evidence.get(requiredFlag))) {
                return requiredFlag + "_false";
            }
        }
        return null;
    }

    private static List<String> impactedNetsForCell(
        Design design,
        Cell cell,
        String selectedNet,
        int maxImpactedNets
    ) {
        List<String> incidentNets = incidentNetsForCell(design, cell, maxImpactedNets);
        if (incidentNets.isEmpty()) {
            return List.of();
        }
        LinkedHashSet<String> nets = new LinkedHashSet<>();
        if (selectedNet != null && !selectedNet.isEmpty()) {
            if (!incidentNets.contains(selectedNet)) {
                return List.of();
            }
            nets.add(selectedNet);
        }
        nets.addAll(incidentNets);
        if (nets.size() > maxImpactedNets) {
            return List.of();
        }
        return new ArrayList<>(nets);
    }

    private static String impactedNetSafetyRejectionReason(
        Design design,
        List<String> netNames
    ) {
        for (String netName : netNames) {
            String reason = impactedNetSafetyRejectionReason(design, netName);
            if (reason != null) {
                return reason;
            }
        }
        return null;
    }

    private static String impactedNetSafetyRejectionReason(
        Design design,
        String netName
    ) {
        Net net = design.getNet(netName);
        if (net == null) {
            return "detour_move_impacted_net_missing";
        }
        if (NetSafety.controlLike(netName)) {
            return "detour_move_impacted_net_control_like";
        }
        return NetSafety.safeVivadoRepairNet(net)
            ? null
            : "detour_move_impacted_net_unsafe";
    }

    private static String detourMoveCandidatePathSafetyReason(
        Path candidateDcp,
        CheckpointIdentityRequest sourceIdentity
    ) {
        if (candidateDcp.equals(sourceIdentity.path)) {
            return "candidate_dcp_path must not equal source_checkpoint_identity.path";
        }
        Path fileName = candidateDcp.getFileName();
        if (
            fileName != null
                && "official_output.dcp".equalsIgnoreCase(fileName.toString())
        ) {
            return "candidate_dcp_path must not be official_output.dcp";
        }
        return null;
    }

    private static boolean cellIncidentToNet(
        Design design,
        Cell cell,
        String netName,
        int maxImpactedNets
    ) {
        if (netName == null || netName.isEmpty() || design.getNet(netName) == null) {
            return false;
        }
        return incidentNetsForCell(design, cell, maxImpactedNets).contains(netName);
    }

    private static List<String> incidentNetsForCell(
        Design design,
        Cell cell,
        int maxImpactedNets
    ) {
        LinkedHashSet<String> nets = new LinkedHashSet<>();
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
        int manhattanDistance,
        FeatureSnapshotContract featureSnapshot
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
        components.put(
            "feature_snapshot_detour_pressure_score",
            featureSnapshot.detourPressureScore()
        );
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
                + 0.10 * doubleComponent(components, "feature_snapshot_detour_pressure_score")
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
            FeatureSnapshotContract featureSnapshot,
            TimingGraphService.CriticalPathEvidence path,
            TimingGraphService.ContestPath contestPath,
            TimingGraphService.NetEvidence netEvidence,
            Cell cell,
            PlacementTarget target,
            List<String> impactedNets,
            PlannerDiagnostics diagnostics
        ) {
            int distance = manhattanDistance(cell, target, design);
            Map<String, Object> components = scoreComponents(
                cell,
                target,
                netEvidence,
                distance,
                featureSnapshot
            );
            double score = plannerScore(components);

            Map<String, Object> plan = new LinkedHashMap<>();
            plan.put("schema_version", 1);
            plan.put("plan_kind", PLAN_KIND);
            plan.put("action_id", actionId);
            plan.put("preset_ref", actionId);
            plan.put("normalized_action_params", actionParams.toMap());
            plan.put("selected_planner_caps", actionParams.toMap());
            plan.put("source_checkpoint_identity", sourceIdentity.toMap());
            plan.put("feature_snapshot_evidence", featureSnapshot.toEvidenceMap());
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

    private static void placeExistingCellUsingRapidWrightPlacementApis(
        Design design,
        Cell cell,
        PlacementTarget target
    ) {
        Site targetSite = target.resolveSite(design);
        BEL targetBel = target.resolveBel(design);
        if (targetSite == null || targetBel == null) {
            throw new IllegalArgumentException("target site/BEL could not be resolved");
        }
        try {
            cell.getClass().getMethod("unplace").invoke(cell);
        } catch (ReflectiveOperationException exc) {
            throw new IllegalStateException("RapidWright cell.unplace API unavailable", exc);
        }
        try {
            design.getClass()
                .getMethod("placeCell", Cell.class, Site.class, BEL.class)
                .invoke(design, cell, targetSite, targetBel);
            return;
        } catch (NoSuchMethodException ignored) {
            // Fall through to older RapidWright cell-level placement API.
        } catch (ReflectiveOperationException exc) {
            throw new IllegalStateException("RapidWright design.placeCell API failed", exc);
        }
        try {
            cell.getClass().getMethod("place", Site.class, BEL.class).invoke(cell, targetSite, targetBel);
        } catch (ReflectiveOperationException exc) {
            throw new IllegalStateException("RapidWright cell placement API failed", exc);
        }
    }

    private String recoverSourceAfterDetourMoveFailure(CheckpointIdentityRequest sourceIdentity) {
        try {
            DcpStore.CheckpointState recovered = store.reloadFrom(sourceIdentity.path);
            if (!sourceIdentity.matchesState(recovered)) {
                return "; source recovery loaded different checkpoint identity";
            }
            return "";
        } catch (IOException | RuntimeException exc) {
            return "; source recovery failed: " + exc.getMessage();
        }
    }

    private static Map<String, Object> changedObjects(
        String cellName,
        String sourceSite,
        String targetSite,
        List<String> impactedNets
    ) {
        LinkedHashSet<String> sites = new LinkedHashSet<>();
        sites.add(sourceSite);
        sites.add(targetSite);
        Map<String, Object> changed = new LinkedHashMap<>();
        changed.put("logical_cells", List.of());
        changed.put("logical_nets", List.of());
        changed.put("physical_cells", List.of(cellName));
        changed.put("physical_nets", new ArrayList<>(impactedNets));
        changed.put("site_instances", new ArrayList<>(sites));
        return changed;
    }

    private static Map<String, Object> movementProof(
        String candidateId,
        int iteration,
        String actionId,
        String presetRef,
        DetourMoveActionParams actionParams,
        Map<String, Object> sourceIdentity,
        Map<String, Object> candidateIdentity,
        MovementApplyPlan plan,
        Map<String, Object> changedObjects,
        Map<String, Object> repairScope
    ) {
        Map<String, Object> logical = new LinkedHashMap<>();
        logical.put("status", "claimed");
        logical.put("same_logical_cells", true);
        logical.put("same_logical_nets", true);
        logical.put("same_logical_connectivity", true);
        logical.put("changed_logical_cells", List.of());
        logical.put("changed_logical_nets", List.of());

        Map<String, Object> movedProof = new LinkedHashMap<>();
        movedProof.put("cell", plan.cellName);
        movedProof.put("cell_name", plan.cellName);
        movedProof.put("cell_type", plan.cellType);
        movedProof.put("cell_kind", plan.cellKind);
        movedProof.put("before_site", plan.sourceSite);
        movedProof.put("before_bel", plan.sourceBel);
        movedProof.put("after_site", plan.targetSite);
        movedProof.put("after_bel", plan.targetBel);
        movedProof.put("logical_cell_unchanged", true);

        Map<String, Object> actualValues = new LinkedHashMap<>();
        actualValues.put("moved_cell_count", 1);
        actualValues.put("impacted_net_count", plan.impactedNets.size());
        actualValues.put("repair_net_count", plan.repairNetNames.size());
        actualValues.put("declared_impacted_nets_unrouted", plan.impactedNets.size());

        Map<String, Object> plannerEvidence = new LinkedHashMap<>(plan.selectedTimingEvidence);
        plannerEvidence.put("plan_kind", PLAN_KIND);
        plannerEvidence.put("planner_score", plan.plannerScore);

        Map<String, Object> proofStages = new LinkedHashMap<>();
        proofStages.put(
            "pre_apply_admission",
            proofStage("pre_apply_admission", "passed", "source identity, plan digest, action params, and caps validated")
        );
        proofStages.put(
            "apply_revalidation",
            proofStage("apply_revalidation", "passed", "original placement, target legality, and impacted nets revalidated")
        );
        proofStages.put(
            "post_apply_physical_move",
            proofStage("post_apply_physical_move", "passed", "declared impacted nets unrouted and existing cell moved")
        );
        proofStages.put(
            "physical_repair",
            proofStage("physical_repair", "pending_vivado", "worker apply leaves targeted route repair to Vivado seam")
        );

        Map<String, Object> authority = new LinkedHashMap<>();
        authority.put("authority", "vivado_promotion_gate_contest_fmax_route_hold_pulse_equivalence");
        authority.put("equivalence_mode", "EXACT_LOGICAL_HASH");
        authority.put("status", "pending_vivado_signoff");
        authority.put("movement_proof_is_audit_evidence_only", true);
        authority.put("not_a_recipe_certificate", true);

        Map<String, Object> proof = new LinkedHashMap<>();
        proof.put("schema_version", 1);
        proof.put("proof_kind", "detour_physical_move_v1");
        proof.put("candidate_id", candidateId);
        proof.put("iteration", iteration);
        proof.put("action_id", actionId);
        proof.put("preset_ref", presetRef);
        proof.put("action_params", actionParams.toMap());
        proof.put("selected_planner_caps", actionParams.toMap());
        proof.put("source_checkpoint_identity", sourceIdentity);
        proof.put("candidate_checkpoint_identity", candidateIdentity);
        proof.put("plan_digest", plan.planDigest);
        proof.put("scope_digest", plan.scopeDigest);
        proof.put("movement_type", "existing_cell_physical_move");
        proof.put("reason_tags", List.of("detour_move_apply_v1", plan.branchNet));
        proof.put("selected_actual_values", actualValues);
        proof.put("planner_evidence", plannerEvidence);
        proof.put("moved_cell_proof", List.of(movedProof));
        proof.put("target_legality_evidence", plan.targetLegalityEvidence);
        proof.put("fence_evidence", plan.fenceEvidence);
        proof.put("logical_immutability_proof", logical);
        proof.put("changed_objects", changedObjects);
        proof.put("vivado_repair_scope", repairScope);
        proof.put("proof_stages", proofStages);
        proof.put("final_signoff_authority", authority);
        proof.put("proof_digest", movementProofDigest(proof));
        return proof;
    }

    private static Map<String, Object> proofStage(String stage, String status, String detail) {
        Map<String, Object> values = new LinkedHashMap<>();
        values.put("stage", stage);
        values.put("status", status);
        values.put("detail", detail);
        return values;
    }

    private static String movementProofDigest(Map<String, Object> proof) {
        Map<String, Object> semantic = new LinkedHashMap<>();
        for (Map.Entry<String, Object> entry : proof.entrySet()) {
            if (!"proof_digest".equals(entry.getKey())) {
                semantic.put(entry.getKey(), entry.getValue());
            }
        }
        return prefixedSha256("detour-move-proof-sha256", semantic);
    }

    private static Map<String, Object> parseObject(String json, String name) {
        Object parsed = EditJson.SimpleJsonParser.parse(json);
        if (!(parsed instanceof Map<?, ?> parsedMap)) {
            throw new IllegalArgumentException(name + " must be a JSON object");
        }
        Map<String, Object> values = new LinkedHashMap<>();
        for (Map.Entry<?, ?> entry : parsedMap.entrySet()) {
            values.put(String.valueOf(entry.getKey()), entry.getValue());
        }
        return values;
    }

    private static Map<String, Object> objectField(Map<String, Object> values, String key) {
        Object value = values.get(key);
        if (!(value instanceof Map<?, ?> parsedMap)) {
            throw new IllegalArgumentException(key + " must be a JSON object");
        }
        Map<String, Object> result = new LinkedHashMap<>();
        for (Map.Entry<?, ?> entry : parsedMap.entrySet()) {
            result.put(String.valueOf(entry.getKey()), entry.getValue());
        }
        return result;
    }

    private static List<Map<String, Object>> objectListField(Map<String, Object> values, String key) {
        Object value = values.get(key);
        if (!(value instanceof List<?> items)) {
            throw new IllegalArgumentException(key + " must be a JSON array");
        }
        List<Map<String, Object>> result = new ArrayList<>();
        for (Object item : items) {
            if (!(item instanceof Map<?, ?> parsedMap)) {
                throw new IllegalArgumentException(key + " must contain JSON objects");
            }
            Map<String, Object> mapped = new LinkedHashMap<>();
            for (Map.Entry<?, ?> entry : parsedMap.entrySet()) {
                mapped.put(String.valueOf(entry.getKey()), entry.getValue());
            }
            result.add(mapped);
        }
        return result;
    }

    private static List<String> stringListField(Map<String, Object> values, String key) {
        Object value = values.get(key);
        if (!(value instanceof List<?> items)) {
            throw new IllegalArgumentException(key + " must be a JSON array");
        }
        List<String> result = new ArrayList<>();
        LinkedHashSet<String> seen = new LinkedHashSet<>();
        for (Object item : items) {
            if (!(item instanceof String text) || text.isEmpty()) {
                throw new IllegalArgumentException(key + " must contain non-empty strings");
            }
            if (seen.add(text)) {
                result.add(text);
            }
        }
        return result;
    }

    private static String requiredStringValue(Map<String, Object> values, String key) {
        Object value = values.get(key);
        if (!(value instanceof String text) || text.isEmpty()) {
            throw new IllegalArgumentException(key + " must be a non-empty string");
        }
        return text;
    }

    private static String optionalStringValue(Map<String, Object> values, String key) {
        Object value = values.get(key);
        return value instanceof String text ? text : "";
    }

    private static String stringValue(Object value) {
        return value == null ? "" : String.valueOf(value);
    }

    private static final class MovementApplyPlan {
        private final String actionId;
        private final String planDigest;
        private final String scopeDigest;
        private final CheckpointIdentityRequest sourceCheckpointIdentity;
        private final Map<String, Object> normalizedActionParams;
        private final Map<String, Object> selectedPlannerCaps;
        private final Map<String, Object> featureSnapshotEvidence;
        private final Map<String, Object> selectedTimingEvidence;
        private final Map<String, Object> targetLegalityEvidence;
        private final Map<String, Object> fenceEvidence;
        private final Map<String, Object> repairScope;
        private final String cellName;
        private final String cellType;
        private final String cellKind;
        private final String sourceSite;
        private final String sourceBel;
        private final String targetSite;
        private final String targetBel;
        private final String branchNet;
        private final double plannerScore;
        private final List<String> impactedNets;
        private final List<String> repairNetNames;

        private MovementApplyPlan(
            String actionId,
            String planDigest,
            String scopeDigest,
            CheckpointIdentityRequest sourceCheckpointIdentity,
            Map<String, Object> normalizedActionParams,
            Map<String, Object> selectedPlannerCaps,
            Map<String, Object> featureSnapshotEvidence,
            Map<String, Object> selectedTimingEvidence,
            Map<String, Object> targetLegalityEvidence,
            Map<String, Object> fenceEvidence,
            Map<String, Object> repairScope,
            String cellName,
            String cellType,
            String cellKind,
            String sourceSite,
            String sourceBel,
            String targetSite,
            String targetBel,
            String branchNet,
            double plannerScore,
            List<String> impactedNets,
            List<String> repairNetNames
        ) {
            this.actionId = actionId;
            this.planDigest = planDigest;
            this.scopeDigest = scopeDigest;
            this.sourceCheckpointIdentity = sourceCheckpointIdentity;
            this.normalizedActionParams = normalizedActionParams;
            this.selectedPlannerCaps = selectedPlannerCaps;
            this.featureSnapshotEvidence = Map.copyOf(featureSnapshotEvidence);
            this.selectedTimingEvidence = selectedTimingEvidence;
            this.targetLegalityEvidence = targetLegalityEvidence;
            this.fenceEvidence = fenceEvidence;
            this.repairScope = repairScope;
            this.cellName = cellName;
            this.cellType = cellType;
            this.cellKind = cellKind;
            this.sourceSite = sourceSite;
            this.sourceBel = sourceBel;
            this.targetSite = targetSite;
            this.targetBel = targetBel;
            this.branchNet = branchNet;
            this.plannerScore = plannerScore;
            this.impactedNets = List.copyOf(impactedNets);
            this.repairNetNames = List.copyOf(repairNetNames);
        }

        private static MovementApplyPlan fromPayload(Map<String, Object> payload) {
            if (!PLAN_KIND.equals(payload.get("plan_kind"))) {
                throw new IllegalArgumentException("plan_kind must be " + PLAN_KIND);
            }
            String actionId = requiredStringValue(payload, "action_id");
            String planDigest = requiredStringValue(payload, "plan_digest");
            String scopeDigest = requiredStringValue(payload, "scope_digest");
            CheckpointIdentityRequest sourceIdentity = CheckpointIdentityRequest.fromMap(
                objectField(payload, "source_checkpoint_identity")
            );
            Map<String, Object> normalizedParams = objectField(payload, "normalized_action_params");
            Map<String, Object> selectedCaps = objectField(payload, "selected_planner_caps");
            Map<String, Object> featureSnapshotEvidence = objectField(
                payload,
                "feature_snapshot_evidence"
            );
            validateFeatureSnapshotEvidence(featureSnapshotEvidence);
            List<Map<String, Object>> movedCells = objectListField(payload, "moved_cells");
            List<Map<String, Object>> targets = objectListField(payload, "target_placements");
            if (movedCells.size() != 1 || targets.size() != 1) {
                throw new IllegalArgumentException("seam 5 apply supports exactly one moved cell");
            }
            Map<String, Object> moved = movedCells.get(0);
            Map<String, Object> target = targets.get(0);
            String cellName = requiredStringValue(moved, "cell_name");
            String cellKind = requiredStringValue(moved, "cell_kind");
            if (!"lut".equals(cellKind) && !"ff".equals(cellKind)) {
                throw new IllegalArgumentException("moved_cells.cell_kind must be lut or ff");
            }
            if (!cellName.equals(requiredStringValue(target, "cell_name"))) {
                throw new IllegalArgumentException("target_placements cell_name must match moved_cells");
            }
            List<String> impactedNets = stringListField(payload, "impacted_nets");
            if (impactedNets.isEmpty()) {
                throw new IllegalArgumentException("impacted_nets must be non-empty");
            }
            Map<String, Object> repairScope = objectField(payload, "repair_scope");
            List<String> repairNetNames = stringListField(repairScope, "net_names");
            List<String> repairPinNames = stringListField(repairScope, "pin_names");
            if (!repairPinNames.isEmpty()) {
                throw new IllegalArgumentException(
                    "repair_scope.pin_names must be empty for targeted_nets_delay"
                );
            }
            if (!new LinkedHashSet<>(impactedNets).containsAll(repairNetNames)) {
                throw new IllegalArgumentException("repair_scope.net_names must be a subset of impacted_nets");
            }
            Map<String, Object> timingEvidence = objectField(payload, "selected_timing_evidence");
            Object scoreValue = payload.get("planner_score");
            if (!(scoreValue instanceof Number number) || !Double.isFinite(number.doubleValue())) {
                throw new IllegalArgumentException("planner_score must be finite");
            }
            return new MovementApplyPlan(
                actionId,
                planDigest,
                scopeDigest,
                sourceIdentity,
                normalizedParams,
                selectedCaps,
                featureSnapshotEvidence,
                timingEvidence,
                objectField(payload, "target_legality_evidence"),
                objectField(payload, "fence_evidence"),
                repairScope,
                cellName,
                optionalStringValue(moved, "cell_type"),
                cellKind,
                requiredStringValue(moved, "site"),
                requiredStringValue(moved, "bel"),
                requiredStringValue(target, "site"),
                requiredStringValue(target, "bel"),
                optionalStringValue(timingEvidence, "branch_net"),
                number.doubleValue(),
                impactedNets,
                repairNetNames
            );
        }

        private String contractError(
            String requestedActionId,
            CheckpointIdentityRequest requestedSourceIdentity,
            DetourMoveActionParams requestedParams
        ) {
            if (!actionId.equals(requestedActionId)) {
                return "movement_plan action_id does not match request action_id";
            }
            if (!sourceCheckpointIdentity.sameIdentity(requestedSourceIdentity)) {
                return "movement_plan source_checkpoint_identity does not match request source_checkpoint_identity";
            }
            String requestedParamsJson = jsonValue(requestedParams.toMap(), true);
            if (!jsonValue(normalizedActionParams, true).equals(requestedParamsJson)) {
                return "movement_plan normalized_action_params does not match request action_params";
            }
            if (!jsonValue(selectedPlannerCaps, true).equals(requestedParamsJson)) {
                return "movement_plan selected_planner_caps does not match request action_params";
            }
            if (!TARGETED_NETS_DELAY.equals(String.valueOf(repairScope.get("mode")))) {
                return "movement_plan repair_scope.mode is unsupported";
            }
            if (impactedNets.size() > requestedParams.maxImpactedNets) {
                return "movement_plan impacted_nets exceeds max_impacted_nets";
            }
            if (repairNetNames.size() > requestedParams.maxRouteRepairNets) {
                return "movement_plan repair_scope.net_names exceeds max_route_repair_nets";
            }
            if (requestedParams.maxMovedCells < 1) {
                return "movement_plan moved_cells exceeds max_moved_cells";
            }
            return null;
        }

        private Map<String, Object> repairScopeWithMovedCells() {
            Map<String, Object> scope = new LinkedHashMap<>(repairScope);
            scope.put("cell_names", List.of(cellName));
            scope.put("net_names", new ArrayList<>(repairNetNames));
            if (!scope.containsKey("pin_names")) {
                scope.put("pin_names", List.of());
            }
            return scope;
        }
    }

    private static void validateFeatureSnapshotEvidence(Map<String, Object> evidence) {
        if (
            !"p7_detour_feature_snapshot_v1".equals(
                String.valueOf(evidence.get("snapshot_contract"))
            )
        ) {
            throw new IllegalArgumentException(
                "feature_snapshot_evidence.snapshot_contract is invalid"
            );
        }
        Object identityStatus = evidence.get("snapshot_identity_status");
        if (!(identityStatus instanceof String identityText) || identityText.isEmpty()) {
            throw new IllegalArgumentException(
                "feature_snapshot_evidence.snapshot_identity_status is required"
            );
        }
        for (String fieldName : List.of(
            "max_detour_ratio",
            "route_fragility_score",
            "critical_region_clb_site_headroom",
            "feature_snapshot_detour_pressure_score"
        )) {
            Object value = evidence.get(fieldName);
            if (!(value instanceof Number number) || !Double.isFinite(number.doubleValue())) {
                throw new IllegalArgumentException(
                    "feature_snapshot_evidence." + fieldName + " must be finite"
                );
            }
        }
    }

    private static final class FeatureSnapshotContract {
        private final Map<String, Object> evidence;
        private final double maxDetourRatio;
        private final double routeFragilityScore;
        private final double criticalRegionClbSiteHeadroom;

        private FeatureSnapshotContract(
            Map<String, Object> evidence,
            double maxDetourRatio,
            double routeFragilityScore,
            double criticalRegionClbSiteHeadroom
        ) {
            this.evidence = Map.copyOf(evidence);
            this.maxDetourRatio = maxDetourRatio;
            this.routeFragilityScore = routeFragilityScore;
            this.criticalRegionClbSiteHeadroom = criticalRegionClbSiteHeadroom;
        }

        private static FeatureSnapshotContract fromJson(
            String json,
            CheckpointIdentityRequest sourceIdentity
        ) {
            Map<String, Object> snapshot = parseObject(json, "feature_snapshot");
            if (snapshot.isEmpty()) {
                throw new FeatureSnapshotException(
                    "detour_move_feature_snapshot_required",
                    "feature_snapshot must be non-empty"
                );
            }
            requireFeatureSnapshotShape(snapshot);
            String identityStatus = validateSnapshotIdentity(snapshot, sourceIdentity);
            double maxDetourRatio = requiredFeatureSnapshotNumber(
                snapshot,
                "max_detour_ratio",
                0.0,
                Double.POSITIVE_INFINITY
            );
            double routeFragilityScore = requiredFeatureSnapshotNumber(
                snapshot,
                "route_fragility_score",
                0.0,
                1.0
            );
            double criticalRegionClbSiteHeadroom =
                requiredFeatureSnapshotNumber(
                    snapshot,
                    "critical_region_clb_site_headroom",
                    0.0,
                    1.0
                );
            Map<String, Object> evidence = new LinkedHashMap<>();
            evidence.put("snapshot_contract", "p7_detour_feature_snapshot_v1");
            evidence.put("snapshot_identity_status", identityStatus);
            evidence.put("max_detour_ratio", maxDetourRatio);
            evidence.put("route_fragility_score", routeFragilityScore);
            evidence.put("critical_region_clb_site_headroom", criticalRegionClbSiteHeadroom);
            evidence.put("pathology_guess", stringValue(snapshot.get("pathology_guess")));
            evidence.put("design_scale", stringValue(snapshot.get("design_scale")));
            evidence.put(
                "used_for_scoring",
                List.of(
                    "max_detour_ratio",
                    "route_fragility_score",
                    "critical_region_clb_site_headroom"
                )
            );
            return new FeatureSnapshotContract(
                evidence,
                maxDetourRatio,
                routeFragilityScore,
                criticalRegionClbSiteHeadroom
            );
        }

        private static void requireFeatureSnapshotShape(Map<String, Object> snapshot) {
            for (String fieldName : FEATURE_SNAPSHOT_REQUIRED_FIELDS) {
                if (!snapshot.containsKey(fieldName)) {
                    throw new FeatureSnapshotException(
                        "detour_move_feature_snapshot_invalid",
                        "missing required feature snapshot field: " + fieldName
                    );
                }
            }
            Object schemaVersion = snapshot.get("schema_version");
            if (
                !(schemaVersion instanceof Number number)
                    || !Double.isFinite(number.doubleValue())
                    || Math.rint(number.doubleValue()) != number.doubleValue()
                    || number.doubleValue() != 1.0
            ) {
                throw new FeatureSnapshotException(
                    "detour_move_feature_snapshot_invalid",
                    "schema_version must be 1"
                );
            }
            requireNonEmptyString(snapshot, "benchmark_id");
            requireEnum(
                snapshot,
                "design_scale",
                Set.of("small", "medium", "large", "huge")
            );
            requireEnum(
                snapshot,
                "pathology_guess",
                Set.of(
                    "shared_fanout",
                    "routing_dominated",
                    "detour_dominated",
                    "spread_dominated",
                    "block_endpoint",
                    "clock_sensitive",
                    "mixed"
                )
            );
            validateContestSnapshotObject(requiredFeatureSnapshotObject(snapshot, "contest"));
            validateBlockEndpointMix(requiredFeatureSnapshotObject(snapshot, "block_endpoint_mix"));
            for (String fieldName : List.of(
                "lut_count",
                "ff_count",
                "dsp_count",
                "bram_count",
                "uram_count",
                "shared_net_count_top20",
                "shared_cell_count_top20",
                "max_shared_net_path_count",
                "max_shared_cell_path_count",
                "fanout_hot_net_count",
                "max_hot_net_fanout"
            )) {
                requiredFeatureSnapshotInteger(snapshot, fieldName);
            }
            for (String fieldName : List.of(
                "net_delay_fraction_top20_mean",
                "logic_delay_fraction_top20_mean",
                "fanout_cluster_score",
                "fanout_cluster_score_max",
                "congestion_score",
                "hard_block_crossing_score",
                "pathology_confidence"
            )) {
                requiredFeatureSnapshotNumber(snapshot, fieldName, 0.0, 1.0);
            }
            for (String fieldName : List.of(
                "mean_detour_ratio_top10",
                "path_spread_tiles_mean",
                "path_spread_tiles_max",
                "clock_region_span_mean"
            )) {
                requiredFeatureSnapshotNumber(fieldName, snapshot);
            }
            Object holdMargin = snapshot.get("hold_margin_min_ns");
            if (
                holdMargin != null
                    && !(holdMargin instanceof Number holdNumber
                        && Double.isFinite(holdNumber.doubleValue()))
            ) {
                throw new FeatureSnapshotException(
                    "detour_move_feature_snapshot_invalid",
                    "hold_margin_min_ns must be finite or null"
                );
            }
        }

        private static String validateSnapshotIdentity(
            Map<String, Object> snapshot,
            CheckpointIdentityRequest sourceIdentity
        ) {
            boolean declared = false;
            for (String shaField : List.of("checkpoint_sha256", "source_checkpoint_sha256")) {
                Object shaValue = snapshot.get(shaField);
                if (shaValue == null) {
                    continue;
                }
                declared = true;
                if (!sourceIdentity.sha256.equalsIgnoreCase(String.valueOf(shaValue))) {
                    throw new FeatureSnapshotException(
                        "detour_move_feature_snapshot_stale",
                        shaField + " does not match source_checkpoint_identity.sha256"
                    );
                }
            }
            for (String identityField : List.of("source_checkpoint_identity", "checkpoint")) {
                Object value = snapshot.get(identityField);
                if (value == null) {
                    continue;
                }
                if (!(value instanceof Map<?, ?> parsedMap)) {
                    throw new FeatureSnapshotException(
                        "detour_move_feature_snapshot_invalid",
                        identityField + " must be a JSON object"
                    );
                }
                Map<String, Object> mapped = new LinkedHashMap<>();
                for (Map.Entry<?, ?> entry : parsedMap.entrySet()) {
                    mapped.put(String.valueOf(entry.getKey()), entry.getValue());
                }
                CheckpointIdentityRequest snapshotIdentity =
                    CheckpointIdentityRequest.fromMap(mapped);
                declared = true;
                if (!snapshotIdentity.sameIdentity(sourceIdentity)) {
                    throw new FeatureSnapshotException(
                        "detour_move_feature_snapshot_stale",
                        identityField + " does not match source_checkpoint_identity"
                    );
                }
            }
            return declared ? "matched_source_checkpoint_identity" : "not_declared";
        }

        private static double requiredFeatureSnapshotNumber(String fieldName, Map<String, Object> snapshot) {
            return requiredFeatureSnapshotNumber(
                snapshot,
                fieldName,
                0.0,
                Double.POSITIVE_INFINITY
            );
        }

        private static double requiredFeatureSnapshotNumber(
            Map<String, Object> snapshot,
            String fieldName,
            double minimum,
            double maximum
        ) {
            Object value = snapshot.get(fieldName);
            if (!(value instanceof Number number) || !Double.isFinite(number.doubleValue())) {
                throw new FeatureSnapshotException(
                    "detour_move_feature_snapshot_invalid",
                    fieldName + " must be finite"
                );
            }
            double numericValue = number.doubleValue();
            if (numericValue < minimum || numericValue > maximum) {
                throw new FeatureSnapshotException(
                    "detour_move_feature_snapshot_invalid",
                    fieldName + " is outside the allowed range"
                );
            }
            return numericValue;
        }

        private static void requiredFeatureSnapshotInteger(
            Map<String, Object> snapshot,
            String fieldName
        ) {
            Object value = snapshot.get(fieldName);
            if (!(value instanceof Number number)) {
                throw new FeatureSnapshotException(
                    "detour_move_feature_snapshot_invalid",
                    fieldName + " must be a non-negative integer"
                );
            }
            double numericValue = number.doubleValue();
            if (
                !Double.isFinite(numericValue)
                    || numericValue < 0.0
                    || Math.rint(numericValue) != numericValue
            ) {
                throw new FeatureSnapshotException(
                    "detour_move_feature_snapshot_invalid",
                    fieldName + " must be a non-negative integer"
                );
            }
        }

        private static Map<String, Object> requiredFeatureSnapshotObject(
            Map<String, Object> snapshot,
            String fieldName
        ) {
            Object value = snapshot.get(fieldName);
            if (!(value instanceof Map<?, ?> parsedMap)) {
                throw new FeatureSnapshotException(
                    "detour_move_feature_snapshot_invalid",
                    fieldName + " must be a JSON object"
                );
            }
            Map<String, Object> mapped = new LinkedHashMap<>();
            for (Map.Entry<?, ?> entry : parsedMap.entrySet()) {
                mapped.put(String.valueOf(entry.getKey()), entry.getValue());
            }
            return mapped;
        }

        private static void validateContestSnapshotObject(Map<String, Object> contest) {
            Object clockName = contest.get("clock_name");
            if (!(clockName instanceof String clockText) || clockText.isEmpty()) {
                throw new FeatureSnapshotException(
                    "detour_move_feature_snapshot_invalid",
                    "contest.clock_name must be a non-empty string"
                );
            }
            for (String fieldName : List.of("period_ns", "wns_ns", "fmax_mhz")) {
                Object value = contest.get(fieldName);
                if (!(value instanceof Number number) || !Double.isFinite(number.doubleValue())) {
                    throw new FeatureSnapshotException(
                        "detour_move_feature_snapshot_invalid",
                        "contest." + fieldName + " must be finite"
                    );
                }
            }
            Object pathGroup = contest.get("path_group");
            if (pathGroup != null && !(pathGroup instanceof String)) {
                throw new FeatureSnapshotException(
                    "detour_move_feature_snapshot_invalid",
                    "contest.path_group must be a string or null"
                );
            }
        }

        private static void validateBlockEndpointMix(Map<String, Object> blockEndpointMix) {
            Set<String> allowedKeys = Set.of("clb", "dsp", "bram", "uram");
            for (Map.Entry<String, Object> entry : blockEndpointMix.entrySet()) {
                if (!allowedKeys.contains(entry.getKey())) {
                    throw new FeatureSnapshotException(
                        "detour_move_feature_snapshot_invalid",
                        "block_endpoint_mix has unsupported key"
                    );
                }
                Object value = entry.getValue();
                if (!(value instanceof Number number) || !Double.isFinite(number.doubleValue())) {
                    throw new FeatureSnapshotException(
                        "detour_move_feature_snapshot_invalid",
                        "block_endpoint_mix values must be finite"
                    );
                }
                double numericValue = number.doubleValue();
                if (numericValue < 0.0 || numericValue > 1.0) {
                    throw new FeatureSnapshotException(
                        "detour_move_feature_snapshot_invalid",
                        "block_endpoint_mix values must be in [0, 1]"
                    );
                }
            }
        }

        private static void requireNonEmptyString(
            Map<String, Object> snapshot,
            String fieldName
        ) {
            Object value = snapshot.get(fieldName);
            if (!(value instanceof String text) || text.isEmpty()) {
                throw new FeatureSnapshotException(
                    "detour_move_feature_snapshot_invalid",
                    fieldName + " must be a non-empty string"
                );
            }
        }

        private static void requireEnum(
            Map<String, Object> snapshot,
            String fieldName,
            Set<String> allowed
        ) {
            Object value = snapshot.get(fieldName);
            if (!(value instanceof String text) || !allowed.contains(text)) {
                throw new FeatureSnapshotException(
                    "detour_move_feature_snapshot_invalid",
                    fieldName + " has an unsupported value"
                );
            }
        }

        private double detourPressureScore() {
            double detour = Math.min(1.0, Math.max(0.0, maxDetourRatio / 4.0));
            double fragility = Math.min(1.0, Math.max(0.0, routeFragilityScore));
            double headroomRisk =
                1.0 - Math.min(1.0, Math.max(0.0, criticalRegionClbSiteHeadroom));
            return Math.max(0.0, Math.min(1.0, (detour + fragility + headroomRisk) / 3.0));
        }

        private Map<String, Object> toEvidenceMap() {
            Map<String, Object> result = new LinkedHashMap<>(evidence);
            result.put("feature_snapshot_detour_pressure_score", detourPressureScore());
            return result;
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
            DetourMoveHardCaps hardCaps = P7_HARD_CAPS.get(actionId);
            if (hardCaps == null) {
                throw new DetourMoveParamException("unsupported_detour_move_action");
            }
            int maxCandidateCells = requiredPositiveInt(json, "max_candidate_cells");
            hardCaps.requireAtMost("max_candidate_cells", maxCandidateCells);
            int maxMovedCells = requiredPositiveInt(json, "max_moved_cells");
            hardCaps.requireAtMost("max_moved_cells", maxMovedCells);
            int maxCandidateSitesPerCell = requiredPositiveInt(
                json,
                "max_candidate_sites_per_cell"
            );
            hardCaps.requireAtMost("max_candidate_sites_per_cell", maxCandidateSitesPerCell);
            int searchRadiusTiles = requiredPositiveInt(json, "search_radius_tiles");
            hardCaps.requireAtMost("search_radius_tiles", searchRadiusTiles);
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
            hardCaps.requireAtMost("max_impacted_nets", maxImpactedNets);
            int maxRouteRepairNets = requiredPositiveInt(json, "max_route_repair_nets");
            hardCaps.requireAtMost("max_route_repair_nets", maxRouteRepairNets);
            double minDetourRatio = requiredPositiveDouble(json, "min_detour_ratio");
            double minPredictedRouteSpanReduction = requiredNonNegativeDouble(
                json,
                "min_predicted_route_span_reduction"
            );
            double maxBoundaryRouteCost = requiredNonNegativeDouble(
                json,
                "max_boundary_route_cost"
            );
            hardCaps.requireAtMost("max_boundary_route_cost", maxBoundaryRouteCost);
            String fenceMode = JsonSupport.requiredStringField(json, "fence_mode");
            if (!"none".equals(fenceMode) && !"critical_path_window".equals(fenceMode)) {
                throw new DetourMoveParamException("invalid_detour_move_fence_mode");
            }
            if (MOVE_DETOUR_GUIDED.equals(actionId) && !"none".equals(fenceMode)) {
                throw new DetourMoveParamException("invalid_detour_move_fence_mode");
            }
            int fenceMarginTiles = requiredNonNegativeInt(json, "fence_margin_tiles");
            hardCaps.requireAtMost("fence_margin_tiles", fenceMarginTiles);
            boolean avoidHardBlockColumns = JsonSupport.requiredBooleanField(
                json,
                "avoid_hard_block_columns"
            );
            String repairMode = JsonSupport.requiredStringField(json, "repair_mode");
            if (!TARGETED_NETS_DELAY.equals(repairMode)) {
                throw new DetourMoveParamException("invalid_detour_move_repair_mode");
            }
            int timeoutSec = requiredPositiveInt(json, "timeout_sec");
            hardCaps.requireAtMost("timeout_sec", timeoutSec);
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

    private static final class DetourMoveHardCaps {
        private final Map<String, Double> caps;

        private DetourMoveHardCaps(
            int maxCandidateCells,
            int maxMovedCells,
            int maxCandidateSitesPerCell,
            int searchRadiusTiles,
            int maxImpactedNets,
            int maxRouteRepairNets,
            double maxBoundaryRouteCost,
            int fenceMarginTiles,
            int timeoutSec
        ) {
            Map<String, Double> values = new LinkedHashMap<>();
            values.put("max_candidate_cells", (double) maxCandidateCells);
            values.put("max_moved_cells", (double) maxMovedCells);
            values.put("max_candidate_sites_per_cell", (double) maxCandidateSitesPerCell);
            values.put("search_radius_tiles", (double) searchRadiusTiles);
            values.put("max_impacted_nets", (double) maxImpactedNets);
            values.put("max_route_repair_nets", (double) maxRouteRepairNets);
            values.put("max_boundary_route_cost", maxBoundaryRouteCost);
            values.put("fence_margin_tiles", (double) fenceMarginTiles);
            values.put("timeout_sec", (double) timeoutSec);
            this.caps = Map.copyOf(values);
        }

        private void requireAtMost(String fieldName, double value) {
            Double cap = caps.get(fieldName);
            if (cap != null && value > cap) {
                throw new DetourMoveParamException("detour_move_hard_cap_exceeded");
            }
        }
    }

    private static final class DetourMoveParamException extends RuntimeException {
        private final String reason;

        private DetourMoveParamException(String reason) {
            super(reason);
            this.reason = reason;
        }
    }

    private static final class FeatureSnapshotException extends RuntimeException {
        private final String reason;

        private FeatureSnapshotException(String reason, String message) {
            super(message);
            this.reason = reason;
        }
    }

    private static int requiredPositiveInt(String json, String fieldName) {
        int value = JsonSupport.requiredStrictIntField(json, fieldName);
        if (value <= 0) {
            throw new IllegalArgumentException(fieldName + " must be positive");
        }
        return value;
    }

    private static int requiredNonNegativeInt(String json, String fieldName) {
        int value = JsonSupport.requiredStrictIntField(json, fieldName);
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
            long byteCount = JsonSupport.requiredStrictLongField(json, "byte_count");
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

        private static CheckpointIdentityRequest fromMap(Map<String, Object> values) {
            Object pathValue = values.get("path");
            if (!(pathValue instanceof String pathText) || pathText.isEmpty()) {
                throw new IllegalArgumentException("source_checkpoint_identity.path is required");
            }
            Object byteCountValue = values.get("byte_count");
            if (!(byteCountValue instanceof Number byteCountNumber)) {
                throw new IllegalArgumentException("source_checkpoint_identity.byte_count is required");
            }
            double byteCountDouble = byteCountNumber.doubleValue();
            if (
                !Double.isFinite(byteCountDouble)
                    || Math.rint(byteCountDouble) != byteCountDouble
                    || byteCountDouble < Long.MIN_VALUE
                    || byteCountDouble > Long.MAX_VALUE
            ) {
                throw new IllegalArgumentException("byte_count must be an integer");
            }
            long byteCount = byteCountNumber.longValue();
            if (byteCount < 0) {
                throw new IllegalArgumentException("byte_count must be non-negative");
            }
            Object shaValue = values.get("sha256");
            if (!(shaValue instanceof String sha256) || !sha256.matches("[0-9a-fA-F]{64}")) {
                throw new IllegalArgumentException("sha256 must be a 64-character hex string");
            }
            return new CheckpointIdentityRequest(
                Path.of(pathText).toAbsolutePath().normalize(),
                byteCount,
                sha256.toLowerCase(Locale.ROOT)
            );
        }

        private boolean sameIdentity(CheckpointIdentityRequest other) {
            return other != null
                && path.equals(other.path)
                && byteCount == other.byteCount
                && sha256.equals(other.sha256);
        }

        private boolean matchesState(DcpStore.CheckpointState state) {
            return state != null
                && path.equals(Path.of(state.path()).toAbsolutePath().normalize())
                && byteCount == state.byteCount()
                && sha256.equalsIgnoreCase(state.sha256());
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
