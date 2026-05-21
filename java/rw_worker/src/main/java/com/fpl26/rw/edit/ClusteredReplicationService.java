package com.fpl26.rw.edit;

import com.fpl26.rw.DcpStore;
import com.fpl26.rw.JsonSupport;
import com.fpl26.rw.context.WorkerTimingContext;

import com.fpl26.rw.edit.ReplicationModels.LogicalPin;
import com.fpl26.rw.edit.ReplicationModels.PlacementTarget;
import com.fpl26.rw.edit.ReplicationModels.RecoveredSinkSet;
import com.fpl26.rw.edit.ReplicationModels.ReplicationActionParams;
import com.fpl26.rw.edit.ReplicationModels.ReplicationValidationFailure;
import com.fpl26.rw.edit.ReplicationModels.RwRouteRepairEvidence;
import com.fpl26.rw.edit.ReplicationModels.SinkGroup;
import com.fpl26.rw.edit.ReplicationModels.SinkSiteEvidence;
import com.fpl26.rw.edit.ReplicationModels.TacticMutationResult;
import com.fpl26.rw.edit.PlacementSearch.FfPlacementTargetIndex;
import com.fpl26.rw.edit.PlacementSearch.LutPlacementTargetIndex;
import com.fpl26.rw.edit.PostMutationEvidence;
import com.fpl26.rw.edit.ReplicationCertificateBuilder;
import com.fpl26.rw.edit.ReplicationContracts;
import com.fpl26.rw.edit.equivalent.EquivalentDriverRewire;
import com.fpl26.rw.edit.equivalent.EquivalentDriverRewire.EquivalentDriverCandidate;
import com.fpl26.rw.edit.equivalent.EquivalentDriverRewire.EquivalentDriverIndex;
import com.fpl26.rw.edit.equivalent.EquivalentDriverRewire.EquivalentDriverPlanData;
import com.fpl26.rw.edit.equivalent.EquivalentDriverRewire.EquivalentDriverScore;
import com.fpl26.rw.edit.ff.FfControlledCloneApplier;
import com.fpl26.rw.edit.ff.FfControlledCloneApplier.ControlledFfCloneResult;
import com.fpl26.rw.edit.ff.FfDriverFanoutReplication;
import com.fpl26.rw.edit.ff.FfDriverFanoutReplication.CriticalNetEvidenceView;
import com.fpl26.rw.edit.ff.FfDriverFanoutReplication.FfReplicationPlanCandidate;
import com.fpl26.rw.edit.SinkPartitioning.SinkPartitionPlan;
import com.fpl26.rw.edit.ff.FfSourceClassifier.FfSourceClassEvidence;
import com.fpl26.rw.edit.lut.LutCellReplicationPlanner;
import com.fpl26.rw.edit.lut.LutCellReplicationPlanner.LutReplicationPlanCandidate;
import com.fpl26.rw.edit.lut.LutBoundaryPlanner.LutBoundaryPrecheck;
import com.fpl26.rw.edit.lut.LutReplicationScoring.LutCandidateScore;
import com.fpl26.rw.edit.lut.LutSourceClassifier.LutSourceClassEvidence;
import com.fpl26.rw.edit.shortcone.ShortConeBoundaryPlanner;
import com.fpl26.rw.edit.shortcone.ShortConeBoundaryPlanner.ShortConeBoundaryPlan;
import com.fpl26.rw.edit.shortcone.ShortConeModel;
import com.fpl26.rw.edit.shortcone.ShortConeReplication;
import com.fpl26.rw.edit.shortcone.ShortConeReplicationPlanner;
import com.fpl26.rw.edit.shortcone.ShortConeReplicationPlanner.ShortConeReplicationPlanCandidate;
import com.fpl26.rw.edit.shortcone.ShortConeReplicationScoring;
import com.fpl26.rw.edit.shortcone.ShortConeReplicationScoring.ShortConeCandidateScore;
import com.fpl26.rw.edit.shortcone.ShortConeSourceClassifier;
import com.fpl26.rw.edit.shortcone.ShortConeSourceClassifier.ShortConeSourceClassEvidence;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SiteInst;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.device.Site;
import com.xilinx.rapidwright.eco.ECOTools;
import com.xilinx.rapidwright.eco.FanOutOptimization;
import com.xilinx.rapidwright.edif.EDIFCell;
import com.xilinx.rapidwright.edif.EDIFCellInst;
import com.xilinx.rapidwright.edif.EDIFLibrary;

import java.io.IOException;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

import static com.fpl26.rw.edit.EditErrors.error;
import static com.fpl26.rw.edit.EditJson.intMapJson;
import static com.fpl26.rw.edit.EditJson.jsonValue;
import static com.fpl26.rw.edit.EditJson.optionalObjectMapField;
import static com.fpl26.rw.edit.EditJson.optionalStringArrayField;
import static com.fpl26.rw.edit.EditJson.stringArrayJson;
import static com.fpl26.rw.edit.ReplicationContracts.expectedSourceObjectKind;
import static com.fpl26.rw.edit.ReplicationContracts.replicationProofFailureReason;
import static com.fpl26.rw.edit.ReplicationContracts.sourceToReplicaForReplicationType;
import static com.fpl26.rw.edit.ReplicationContracts.usesEcotoolsTopologyEdit;
import static com.fpl26.rw.edit.ReplicationContracts.workerMethodForReplicationType;
import static com.fpl26.rw.edit.SinkRecovery.recoverSourceNetSinks;
import static com.fpl26.rw.edit.SinkRecovery.safeSitePinFromLogicalPin;
import static com.fpl26.rw.edit.SinkRecovery.sitePinFromPhysicalMapping;
import static com.fpl26.rw.edit.PlacementSearch.centroidPoint;
import static com.fpl26.rw.edit.PlacementSearch.findConePlacementTargetAlternativesNearSinkCluster;
import static com.fpl26.rw.edit.PlacementSearch.findEmptyCompatiblePlacementTarget;
import static com.fpl26.rw.edit.PlacementSearch.findEmptyFlipFlopPlacementTarget;
import static com.fpl26.rw.edit.PlacementSearch.findLutPlacementTargetAlternatives;
import static com.fpl26.rw.edit.PlacementSearch.placementTargetMaps;
import static com.fpl26.rw.edit.PlacementSearch.siteClockRegion;
import static com.fpl26.rw.edit.NetSafety.clockLike;
import static com.fpl26.rw.edit.NetSafety.controlLike;
import static com.fpl26.rw.edit.NetSafety.routeFixed;
import static com.fpl26.rw.edit.NetSafety.safeVivadoRepairNet;
import static com.fpl26.rw.edit.NetSafety.staticLike;
import static com.fpl26.rw.edit.NetSafety.unsafeReplicationSourceNet;
import static com.fpl26.rw.edit.BoundaryEvidence.boundaryPin;
import static com.fpl26.rw.edit.PostMutationEvidence.connectedNetNameStrict;
import static com.fpl26.rw.edit.PostMutationEvidence.firstEvidenceError;
import static com.fpl26.rw.edit.PostMutationEvidence.pinNetEvidence;
import static com.fpl26.rw.edit.PostMutationEvidence.postMutationEvidence;
import static com.fpl26.rw.edit.PostMutationEvidence.postMutationEvidenceForDrivers;
import static com.fpl26.rw.edit.ReplicationCertificateBuilder.candidateIdentityMap;
import static com.fpl26.rw.edit.ReplicationCertificateBuilder.prefixedSha256;
import static com.fpl26.rw.edit.ReplicationCertificateBuilder.replicationCertificate;
import static com.fpl26.rw.edit.ReplicationCertificateBuilder.replicationPlanDigest;
import static com.fpl26.rw.edit.RouteRepair.repairFanoutUnroutedPinsWithRwRoute;
import static com.fpl26.rw.edit.ff.FfBoundaryPlanner.controlledFfBoundaryPins;
import static com.fpl26.rw.edit.ff.FfControlledCloneApplier.ffInitValue;
import static com.fpl26.rw.edit.ff.FfDriverFanoutReplication.controlledFfCloneFallbackAllowed;
import static com.fpl26.rw.edit.ff.FfDriverFanoutReplication.controlledFfPlacementTargetError;
import static com.fpl26.rw.edit.ff.FfDriverFanoutReplication.ffDriverFanoutProofData;
import static com.fpl26.rw.edit.ff.FfDriverFanoutReplication.isSupportedFlipFlop;
import static com.fpl26.rw.edit.ff.FfReplicationScoring.controlledFfDecisionFromReason;
import static com.fpl26.rw.edit.ff.FfReplicationScoring.largeFanoutFullSinkProofCap;
import static com.fpl26.rw.edit.ff.FfSourceClassifier.ffSourceClassEvidence;
import static com.fpl26.rw.edit.ff.FfSourceClassifier.isControlLogicalSinkPin;
import static com.fpl26.rw.edit.ff.FfSourceClassifier.mergeFfSourceClassEvidence;
import static com.fpl26.rw.edit.lut.LutBoundaryPlanner.lutBoundaryEvidence;
import static com.fpl26.rw.edit.lut.LutBoundaryPlanner.lutBoundaryPrecheck;
import static com.fpl26.rw.edit.lut.LutCellReplication.connectedLutInputPinNames;
import static com.fpl26.rw.edit.lut.LutCellReplication.isSupportedLutCell;
import static com.fpl26.rw.edit.lut.LutReplicationScoring.addNameOnlySourceSuspicionEvidence;
import static com.fpl26.rw.edit.lut.LutReplicationScoring.scoreLutReplicationCandidate;
import static com.fpl26.rw.edit.lut.LutSourceClassifier.lutSourceClassEvidence;
import static com.fpl26.rw.edit.shortcone.ShortConeReplicationScoring.scoreShortConeReplicationCandidate;

public final class ClusteredReplicationService {
    private static final String FF_DRIVER_FANOUT_REPLICATION = "ff_driver_fanout_replication_v1";
    private static final String LUT_CELL_REPLICATION = "lut_cell_replication_v1";
    private static final String EQUIVALENT_DRIVER_REWIRE = "equivalent_driver_rewire_v1";
    private static final String SHORT_CONE_REPLICATION = "short_cone_replication_v1";
    private static final String EQUIVALENT_DRIVER_CURRENT_WIRING_STRUCTURAL_BASELINE_WINS =
        "equivalent_driver_current_wiring_structural_baseline_wins";
    private static final String ECOTOOLS_TOPOLOGY_PRECONDITION_FAILED =
        "ecotools_topology_precondition_failed";
    private static final int EQUIVALENT_DRIVER_PRE_SANDBOX_RANK_TRACE_LIMIT = 16;
    private static final String PLANNING_ROOT_SELECTION_POLICY =
        "fmax_frontier_ranked_source_root_v1";
    private static final String PLANNING_ROOT_GENERATION_POLICY_VIVADO_PATH_1_ONLY =
        "vivado_path_1_only_v1";
    private static final String PLANNING_ROOT_GENERATION_POLICY_DIVERSE_NEAR_CRITICAL =
        "diverse_near_critical_v1";
    private static final int PLANNING_ROOT_MIN_BUDGET = 16;
    private static final int PLANNING_ROOT_CANDIDATE_OBJECT_MULTIPLIER = 4;
    private static final int PLANNING_ROOT_MAX_EVIDENCE_PER_ROOT = 4;
    private static final double PLANNING_ROOT_TRUE_WORST_EPSILON_PS = 0.001;
    private static final String PLANNING_ROOT_FF_FEEDBACK_POLICY =
        "cheap_source_sink_ff_feasibility_hint_v1";

    private final DcpStore store;

    public ClusteredReplicationService(DcpStore store) {
        this.store = store;
    }

    public String plan(String paramsJson, WorkerTimingContext timingContext) {
        String actionId = JsonSupport.requiredStringField(paramsJson, "action_id");
        if (!isClusteredReplicationAction(actionId)) {
            return error("unsupported_replication_action", "unsupported action_id: " + actionId);
        }
        String sourceIdentityJson = JsonSupport.requiredObjectField(
            paramsJson,
            "source_checkpoint_identity"
        );
        String actionParamsJson = JsonSupport.requiredObjectField(paramsJson, "action_params");
        WorkerTimingContext safeTimingContext = timingContext == null
            ? WorkerTimingContext.empty()
            : timingContext;
        List<String> criticalPathObjects = safeTimingContext.pathJsonObjects();
        if (criticalPathObjects.isEmpty()) {
            return error(
                "empty_replication_timing_evidence",
                "timing_context.critical_paths is empty"
            );
        }
        List<String> suppressedScopeDigests = optionalStringArrayField(
            paramsJson,
            "suppressed_scope_digests"
        );
        List<String> allowedReplicationTypes;
        ReplicationActionParams actionParams;
        try {
            allowedReplicationTypes = JsonSupport.stringArrayField(
                actionParamsJson,
                "allowed_replication_types"
            );
            if (allowedReplicationTypes.isEmpty()) {
                return error(
                    "unsupported_replication_type",
                    "allowed_replication_types is empty"
                );
            }
            validateReplicationActionParams(actionParamsJson);
            actionParams = ReplicationActionParams.fromJson(actionParamsJson);
        } catch (IllegalArgumentException exc) {
            return error("invalid_replication_params", exc.getMessage());
        }

        CheckpointIdentityRequest sourceIdentity;
        try {
            sourceIdentity = CheckpointIdentityRequest.fromJson(sourceIdentityJson);
        } catch (IllegalArgumentException exc) {
            return error(
                "rapidwright_checkpoint_identity_mismatch",
                "invalid source_checkpoint_identity: " + exc.getMessage()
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
        PlannerDiagnostics plannerDiagnostics = new PlannerDiagnostics();
        plannerDiagnostics.setActionParams(actionParams);
        PlacementSearch.PlacementBucketCollector placementBucketCollector =
            PlacementSearch.beginPlacementBucketCollection();
        PlacementSearch.PlacementTargetIndexCache placementIndexCache =
            PlacementSearch.beginPlacementTargetIndexCache();
        PlacementSearch.ShortConeIndexedPlacementStats shortConeIndexedPlacementStats =
            PlacementSearch.beginShortConeIndexedPlacementStats();
        try {
            try {
                String plan = planClusteredReplicationCandidate(
                    store,
                    design,
                    actionId,
                    sourceIdentity,
                    actionParamsJson,
                    allowedReplicationTypes,
                    criticalPathObjects,
                    suppressedScopeDigests,
                    plannerDiagnostics,
                    safeTimingContext
                );
                if (!plan.isEmpty()) {
                    return "\"status\":\"ok\",\"replication_plan\":"
                        + plan
                        + ",\"planner_diagnostics\":"
                        + jsonValue(plannerDiagnosticsPayload(
                            plannerDiagnostics,
                            actionParams,
                            PlacementSearch.currentPlacementBucketSummary(),
                            PlacementSearch.currentPlacementTargetIndexCacheSummary(),
                            shortConeRejectedCandidateSummaries(
                                plannerDiagnostics.rejectedCandidateSummaries
                            )
                        ), false);
                }
            } catch (IllegalArgumentException exc) {
                return error("replication_planning_failed", exc.getMessage());
            }
            String finalRejectionReason = plannerDiagnostics.finalPlanningRejectionReason();
            return error(
                finalRejectionReason,
                "no supported seam 5 FF/LUT/equivalent-driver/short-cone replication plan was found",
                "\"planner_contract\":" + replicationPlannerContractJson(
                    actionId,
                    sourceIdentityJson,
                    allowedReplicationTypes,
                    criticalPathObjects.size(),
                    plannerDiagnostics
                )
                    + ",\"candidate_object_pool_count\":"
                    + plannerDiagnostics.candidateObjectPoolCount
                    + ",\"generic_rejection_reason\":\"replication_planning_no_supported_replication_candidate\""
                    + ",\"placement_bucket_summary\":"
                    + jsonValue(PlacementSearch.currentPlacementBucketSummary(), false)
                    + ",\"placement_index_cache_summary\":"
                    + jsonValue(PlacementSearch.currentPlacementTargetIndexCacheSummary(), false)
                    + ",\"equivalent_driver_index_summary\":"
                    + jsonValue(plannerDiagnostics.equivalentDriverIndexSummary(), false)
                    + ",\"candidate_summaries\":"
                    + jsonValue(plannerDiagnostics.candidateSummaries(), false)
                    + ",\"rejected_counts_by_reason\":"
                    + intMapJson(plannerDiagnostics.rejectedCounts)
                    + ",\"sandbox_rejection_evidence\":"
                    + jsonValue(plannerDiagnostics.sandboxRejectionEvidence(), false)
                    + ",\"ff_search_summary\":"
                    + jsonValue(plannerDiagnostics.ffSearchSummary(0, 0), false)
                    + ",\"lut_search_summary\":"
                    + jsonValue(plannerDiagnostics.lutSearchSummary(0, 0), false)
                    + ",\"short_cone_search_summary\":"
                    + jsonValue(shortConeSearchSummary(
                    0,
                        shortConeRejectedCandidateSummaries(plannerDiagnostics.rejectedCandidateSummaries),
                        plannerDiagnostics,
                        actionParams
                    ), false)
                    + ",\"rejected_candidate_summaries\":"
                    + jsonValue(plannerDiagnostics.rejectedCandidateSummaries, false)
                    + ",\"planner_diagnostics\":"
                    + jsonValue(plannerDiagnosticsPayload(
                        plannerDiagnostics,
                        actionParams,
                        PlacementSearch.currentPlacementBucketSummary(),
                        PlacementSearch.currentPlacementTargetIndexCacheSummary(),
                        shortConeRejectedCandidateSummaries(
                            plannerDiagnostics.rejectedCandidateSummaries
                        )
                    ), false)
            );
        } finally {
            PlacementSearch.endShortConeIndexedPlacementStats(shortConeIndexedPlacementStats);
            PlacementSearch.endPlacementTargetIndexCache(placementIndexCache);
            PlacementSearch.endPlacementBucketCollection(placementBucketCollector);
        }
    }

    public String apply(String paramsJson) {
        Path candidateDcp = Path.of(
            JsonSupport.requiredStringField(paramsJson, "candidate_dcp_path")
        ).toAbsolutePath().normalize();
        String actionId = JsonSupport.requiredStringField(paramsJson, "action_id");
        if (!isClusteredReplicationAction(actionId)) {
            return error("unsupported_replication_action", "unsupported action_id: " + actionId);
        }
        String sourceIdentityJson = JsonSupport.requiredObjectField(
            paramsJson,
            "source_checkpoint_identity"
        );
        String actionParamsJson = JsonSupport.requiredObjectField(paramsJson, "action_params");
        String planDigest = JsonSupport.requiredStringField(paramsJson, "plan_digest");
        String planJson = JsonSupport.requiredObjectField(paramsJson, "replication_plan");
        String candidateId = JsonSupport.optionalStringField(paramsJson, "candidate_id");
        int iteration = JsonSupport.optionalIntField(paramsJson, "iteration", 0);
        String presetRef = JsonSupport.optionalStringField(paramsJson, "preset_ref");
        if (presetRef.isEmpty()) {
            presetRef = actionId;
        }
        if (candidateId.isEmpty() || iteration <= 0) {
            return error(
                "replication_certificate_identity_required",
                "clustered replication apply requires candidate_id and positive iteration"
            );
        }
        ReplicationActionParams actionParams;
        try {
            validateReplicationActionParams(actionParamsJson);
            actionParams = ReplicationActionParams.fromJson(actionParamsJson);
        } catch (IllegalArgumentException exc) {
            return error("invalid_replication_params", exc.getMessage());
        }
        if (!planDigest.startsWith("replication-plan-sha256:")) {
            return error("invalid_replication_plan", "plan_digest must use replication-plan-sha256");
        }
        String embeddedPlanDigest = JsonSupport.optionalStringField(planJson, "plan_digest");
        String recomputedPlanDigest;
        try {
            recomputedPlanDigest = replicationPlanDigest(planJson);
        } catch (IllegalArgumentException exc) {
            return error("invalid_replication_plan", exc.getMessage());
        }
        if (
            !planDigest.equals(recomputedPlanDigest)
                || (!embeddedPlanDigest.isEmpty()
                    && !embeddedPlanDigest.equals(recomputedPlanDigest))
        ) {
            return error(
                "replication_plan_digest_mismatch",
                "plan_digest does not match the supplied replication_plan payload"
            );
        }
        ReplicationApplyPlan plan;
        try {
            plan = ReplicationApplyPlan.fromJson(planJson);
        } catch (IllegalArgumentException exc) {
            return error("invalid_replication_plan", exc.getMessage());
        }
        if (
            !plan.replicationType.equals(FF_DRIVER_FANOUT_REPLICATION)
                && !plan.replicationType.equals(LUT_CELL_REPLICATION)
                && !plan.replicationType.equals(EQUIVALENT_DRIVER_REWIRE)
                && !plan.replicationType.equals(SHORT_CONE_REPLICATION)
        ) {
            return error(
                "unsupported_replication_type",
                "seam 5 apply supports FF-driver fanout, LUT clone, equivalent-driver rewire, and bounded short-cone clone only"
            );
        }
        if (!actionParams.allowedReplicationTypes.contains(plan.replicationType)) {
            return error(
                "unsupported_replication_type",
                "replication_type is not allowed by action_params"
            );
        }
        if (plan.selectedReplicaCount > actionParams.maxReplicas) {
            return error("replication_plan_over_cap", "selected_replica_count exceeds max_replicas");
        }
        if (plan.sinkGroups.size() > actionParams.maxSinkGroups) {
            return error("replication_plan_over_cap", "selected sink groups exceed max_sink_groups");
        }
        CheckpointIdentityRequest sourceIdentity;
        try {
            sourceIdentity = CheckpointIdentityRequest.fromJson(sourceIdentityJson);
        } catch (IllegalArgumentException exc) {
            return error(
                "rapidwright_checkpoint_identity_mismatch",
                "invalid source_checkpoint_identity: " + exc.getMessage()
            );
        }
        String contractError = plan.contractError(actionId, sourceIdentity, actionParams);
        if (contractError != null) {
            return error("replication_plan_contract_mismatch", contractError);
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
        EcotoolsPreconditionCache ecotoolsPreconditionCache =
            new EcotoolsPreconditionCache(design, sourceIdentity);

        Net sourceNet = design.getNet(plan.sourceNetName);
        if (sourceNet == null) {
            return error("unresolved_replication_source", "source net not found: " + plan.sourceNetName);
        }
        Cell sourceCell = design.getCell(plan.sourceCellName);
        if (sourceCell == null) {
            return error("unresolved_replication_source", "source cell not found: " + plan.sourceCellName);
        }
        if (!plan.sourceObjectKind.equals(expectedSourceObjectKind(plan.replicationType))) {
            return error(
                "unsupported_replication_driver",
                "replication source_object_kind does not match replication_type"
            );
        }
        String primitiveRejection = unsupportedReplicationPrimitiveReason(plan, sourceCell);
        if (primitiveRejection != null) {
            return error("unsupported_replication_driver", primitiveRejection);
        }
        String sourceDriverError = validateReplicationSourceDriver(
            design,
            sourceNet,
            sourceCell,
            plan
        );
        if (sourceDriverError != null) {
            return error("replication_source_driver_mismatch", sourceDriverError);
        }
        if (unsafeReplicationSourceNet(sourceNet)) {
            return error("unsupported_replication_driver", "unsafe source net rejected: " + sourceNet.getName());
        }
        RecoveredSinkSet recoveredOriginalSinks = recoverSourceNetSinks(
            design,
            sourceNet,
            plan.sourceNetName
        );
        if (recoveredOriginalSinks.evidenceError != null) {
            return error(
                "replication_certificate_evidence_incomplete",
                recoveredOriginalSinks.evidenceError
            );
        }
        String partitionError = plan.partitionCoverageError(recoveredOriginalSinks.logicalPins);
        if (partitionError != null) {
            return error("invalid_replication_plan", partitionError);
        }
        SourceSafetyEvidence sourceSafety = sourceSafetyEvidence(
            sourceNet,
            recoveredOriginalSinks
        );
        if (sourceSafety.isBroadControl) {
            return error("unsupported_replication_driver", sourceSafety.message);
        }
        if (plan.replicationType.equals(FF_DRIVER_FANOUT_REPLICATION)) {
            FfSourceClassEvidence sourceClass = ffSourceClassEvidence(
                sourceNet,
                sourceCell,
                recoveredOriginalSinks
            );
            if (sourceClass.isStructuralHardReject()) {
                return error(
                    "unsupported_replication_driver",
                    sourceClass.message
                );
            }
            mergeFfSourceClassEvidence(plan.plannerScoreComponents, sourceClass);
        }
        if (plan.replicationType.equals(FF_DRIVER_FANOUT_REPLICATION)) {
            String ffPrecondition = FfDriverFanoutReplication.ffDriverFanoutPlanPreconditionError(
                design,
                sourceNet,
                sourceCell,
                recoveredOriginalSinks,
                actionParams
            );
            if (ffPrecondition != null) {
                return error("unsupported_replication_driver", ffPrecondition);
            }
        }
        if (usesEcotoolsTopologyEdit(plan.replicationType)) {
            String ecotoolsPrecondition = ecotoolsPreconditionCache.precondition(design);
            if (ecotoolsPrecondition != null) {
                return error(ECOTOOLS_TOPOLOGY_PRECONDITION_FAILED, ecotoolsPrecondition);
            }
        }

        boolean mutationStarted = false;
        RwRouteRepairEvidence rwRouteRepair = RwRouteRepairEvidence.notRun();
        Map<String, Object> ffCloneMethodEvidence = Map.of(
            "method",
            "not_applicable",
            "fallback_reason",
            "non_ff_replication_type"
        );
        try {
            mutationStarted = true;
            ReplicationChangeSet changes;
            if (plan.replicationType.equals(FF_DRIVER_FANOUT_REPLICATION)) {
                String controlledClonePrecondition = controlledFfClonePreconditionError(
                    design,
                    sourceNet,
                    sourceCell,
                    plan,
                    actionParams,
                    recoveredOriginalSinks,
                    ecotoolsPreconditionCache
                );
                if (controlledClonePrecondition == null) {
                    changes = applyControlledFfCloneReplication(
                        design,
                        sourceNet,
                        sourceCell,
                        plan,
                        actionParams,
                        recoveredOriginalSinks,
                        sourceSafety,
                        ecotoolsPreconditionCache
                    );
                    rwRouteRepair = repairFanoutUnroutedPinsWithRwRoute(design);
                    ffCloneMethodEvidence = Map.of(
                        "method",
                        "controlled_ff_clone_v1",
                        "fallback_reason",
                        ""
                    );
                } else if (!controlledFfCloneFallbackAllowed(controlledClonePrecondition)) {
                    changes = ReplicationChangeSet.incompleteEvidence(
                        design,
                        plan,
                        sourceSafety,
                        controlledClonePrecondition
                    );
                    ffCloneMethodEvidence = Map.of(
                        "method",
                        "controlled_ff_clone_v1",
                        "fallback_reason",
                        controlledClonePrecondition,
                        "fallback_suppressed",
                        true
                    );
                } else {
                    Set<String> beforeCells = cellNameSet(design);
                    Set<String> beforeNets = netNameSet(design);
                    int splitDriverCount = Math.max(2, plan.selectedReplicaCount + 1);
                    FanOutOptimization.cutFanOutOfRoutedNet(
                        design,
                        sourceNet,
                        splitDriverCount,
                        actionParams.onlyUseEmptySites
                    );
                    rwRouteRepair = repairFanoutUnroutedPinsWithRwRoute(design);
                    changes = ReplicationChangeSet.fromFanoutDesignDiff(
                        design,
                        beforeCells,
                        beforeNets,
                        plan,
                        recoveredOriginalSinks,
                        sourceSafety
                    );
                    ffCloneMethodEvidence = Map.of(
                        "method",
                        "fanout_optimization_cut_fanout_v1",
                        "fallback_reason",
                        controlledClonePrecondition
                    );
                }
            } else if (plan.replicationType.equals(LUT_CELL_REPLICATION)) {
                changes = applyLutCellReplication(
                    design,
                    sourceNet,
                    sourceCell,
                    plan,
                    actionParams,
                    recoveredOriginalSinks,
                    sourceSafety,
                    ecotoolsPreconditionCache
                );
            } else if (plan.replicationType.equals(EQUIVALENT_DRIVER_REWIRE)) {
                changes = applyEquivalentDriverRewire(
                    design,
                    sourceNet,
                    sourceCell,
                    plan,
                    recoveredOriginalSinks,
                    sourceSafety,
                    ecotoolsPreconditionCache
                );
            } else if (plan.replicationType.equals(SHORT_CONE_REPLICATION)) {
                changes = applyShortConeReplication(
                    design,
                    sourceNet,
                    sourceCell,
                    plan,
                    actionParams,
                    recoveredOriginalSinks,
                    sourceSafety,
                    ecotoolsPreconditionCache
                );
            } else {
                return error(
                    "unsupported_replication_type",
                    "replication primitive is not implemented in seam 5: " + plan.replicationType
                );
            }
            ecotoolsPreconditionCache.invalidateAfterMutation();
            ReplicationValidationFailure changeFailure = changes.validationFailure(
                plan,
                actionParams
            );
            if (changeFailure != null) {
                String recovery = recoverSourceAfterReplicationFailure(sourceIdentity);
                if (!recovery.isEmpty()) {
                    return error(
                        "rapidwright_recovery_failed",
                        changeFailure.message + recovery
                    );
                }
                return error(changeFailure.reason, changeFailure.message);
            }
            DcpStore.CheckpointState candidateState = store.writeCurrent(candidateDcp);
            Map<String, Object> proofStages = changes.proofStages(
                plan,
                actionParams,
                rwRouteRepair
            );
            Map<String, Object> certificate = replicationCertificate(
                candidateId,
                iteration,
                actionId,
                presetRef,
                actionParams,
                sourceIdentity.toMap(),
                candidateState,
                plan.replicationType,
                plan.reasonTags(),
                changes.selectedActualValues(plan),
                plan.sourceObject(changes),
                changes.originalSinks(),
                changes.sinkPartition(),
                changes.replicaMap(plan),
                changes.preservedBoundaryPins(plan),
                changes.changedObjects(),
                changes.repairScope(actionParams.repairMode),
                changes.workerMethod,
                planDigest,
                proofStages,
                changes.variantProof()
            );
            return "\"status\":\"ok\""
                + ",\"candidate_dcp_path\":\"" + JsonSupport.escape(candidateDcp.toString()) + "\""
                + ",\"source_checkpoint_identity\":" + jsonValue(sourceIdentity.toMap(), false)
                + ",\"candidate_checkpoint_identity\":" + jsonValue(candidateIdentityMap(candidateState), false)
                + ",\"replication_plan\":" + planJson
                + ",\"replication_certificate\":" + jsonValue(certificate, false)
                + ",\"repair_scope\":" + jsonValue(changes.repairScope(actionParams.repairMode), false)
                + ",\"changed_objects\":" + jsonValue(changes.changedObjects(), false)
                + ",\"placement_intent_evidence\":" + jsonValue(changes.placementIntentEvidence(plan), false)
                + ",\"ff_clone_method_evidence\":" + jsonValue(ffCloneMethodEvidence, false)
                + ",\"proof_stage_evidence\":" + jsonValue(proofStages, false)
                + ",\"ecotools_precondition_cache\":"
                + jsonValue(ecotoolsPreconditionCache.toMap(), false)
                + ",\"rapidwright_route_repair\":" + jsonValue(rwRouteRepair.toMap(), false);
        } catch (RuntimeException | IOException exc) {
            String recovery = mutationStarted ? recoverSourceAfterReplicationFailure(sourceIdentity) : "";
            String reason = recovery.isEmpty() ? "replication_apply_failed" : "rapidwright_recovery_failed";
            return error(
                reason,
                "clustered replication apply failed: " + exc.getMessage() + recovery
            );
        }
    }

    private static boolean isClusteredReplicationAction(String actionId) {
        return actionId.equals("replicate.clustered.small")
            || actionId.equals("replicate.clustered.medium");
    }

    private static void validateReplicationActionParams(String actionParamsJson) {
        if (JsonSupport.stringArrayField(actionParamsJson, "allowed_replication_types").isEmpty()) {
            throw new IllegalArgumentException("allowed_replication_types must be non-empty");
        }
        for (String fieldName : List.of(
            "max_candidate_objects",
            "max_paths_scanned",
            "max_candidate_sinks",
            "max_sink_groups",
            "max_replicas",
            "max_cone_cells",
            "max_cone_depth",
            "max_changed_cells",
            "max_changed_nets",
            "placement_search_radius_tiles",
            "timeout_sec",
            "clustered_sandbox_worker_count",
            "clustered_sandbox_global_candidate_cap",
            "clustered_sandbox_probe_budget",
            "lut_min_moved_sinks_per_replica",
            "ff_green_fanout_threshold",
            "ff_model_eligible_min_fanout",
            "ff_placement_frontier_cap_per_partition",
            "load_relief_min_fanout_drop",
            "short_cone_model_positive_cap_bump_max_extra_replicas",
            "short_cone_model_positive_cap_bump_max_candidates"
        )) {
            int value = JsonSupport.requiredIntField(actionParamsJson, fieldName);
            if (value <= 0) {
                throw new IllegalArgumentException(fieldName + " must be positive");
            }
        }
        JsonSupport.requiredStringField(actionParamsJson, "cluster_policy");
        validateRequiredMode(
            actionParamsJson,
            "planning_root_generation_policy",
            List.of(
                PLANNING_ROOT_GENERATION_POLICY_VIVADO_PATH_1_ONLY,
                PLANNING_ROOT_GENERATION_POLICY_DIVERSE_NEAR_CRITICAL
            )
        );
        JsonSupport.requiredStringField(actionParamsJson, "repair_mode");
        JsonSupport.requiredBooleanField(actionParamsJson, "only_use_empty_sites");
        JsonSupport.requiredBooleanField(actionParamsJson, "timing_estimate_enabled");
        JsonSupport.requiredBooleanField(actionParamsJson, "timing_estimate_use_for_pruning");
        JsonSupport.requiredBooleanField(actionParamsJson, "clustered_sandbox_enabled");
        JsonSupport.requiredBooleanField(actionParamsJson, "load_relief_path_impact_enabled");
        JsonSupport.requiredBooleanField(actionParamsJson, "load_relief_requires_timing_model");
        JsonSupport.requiredBooleanField(
            actionParamsJson,
            "short_cone_model_positive_cap_bump_enabled"
        );
        double strongUnfavorableMarginPs = JsonSupport.requiredDoubleField(
            actionParamsJson,
            "timing_estimate_strong_unfavorable_margin_ps"
        );
        if (!Double.isFinite(strongUnfavorableMarginPs) || strongUnfavorableMarginPs < 0.0) {
            throw new IllegalArgumentException(
                "timing_estimate_strong_unfavorable_margin_ps must be non-negative"
            );
        }
        double boundaryToOutputRatio = JsonSupport.requiredDoubleField(
            actionParamsJson,
            "timing_estimate_max_boundary_to_output_ratio"
        );
        if (!Double.isFinite(boundaryToOutputRatio) || boundaryToOutputRatio <= 0.0) {
            throw new IllegalArgumentException(
                "timing_estimate_max_boundary_to_output_ratio must be positive"
            );
        }
        double geometrySlackRatio = JsonSupport.requiredDoubleField(
            actionParamsJson,
            "timing_estimate_geometry_slack_ratio"
        );
        if (!Double.isFinite(geometrySlackRatio) || geometrySlackRatio < 0.0) {
            throw new IllegalArgumentException(
                "timing_estimate_geometry_slack_ratio must be non-negative"
            );
        }
        double clusteredSandboxCloseReliefRatio = JsonSupport.requiredDoubleField(
            actionParamsJson,
            "clustered_sandbox_close_relief_ratio"
        );
        double clusteredSandboxSaferDestinationReliefRatio = JsonSupport.requiredDoubleField(
            actionParamsJson,
            "clustered_sandbox_safer_destination_relief_ratio"
        );
        if (!validRatio(clusteredSandboxCloseReliefRatio)) {
            throw new IllegalArgumentException(
                "clustered_sandbox_close_relief_ratio must be in (0, 1]"
            );
        }
        if (!validRatio(clusteredSandboxSaferDestinationReliefRatio)) {
            throw new IllegalArgumentException(
                "clustered_sandbox_safer_destination_relief_ratio must be in (0, 1]"
            );
        }
        if (clusteredSandboxSaferDestinationReliefRatio > clusteredSandboxCloseReliefRatio) {
            throw new IllegalArgumentException(
                "clustered_sandbox_safer_destination_relief_ratio must be <= "
                    + "clustered_sandbox_close_relief_ratio"
            );
        }
        double lutMinMovedSinkFraction = JsonSupport.requiredDoubleField(
            actionParamsJson,
            "lut_min_moved_sink_fraction"
        );
        if (!Double.isFinite(lutMinMovedSinkFraction) || lutMinMovedSinkFraction < 0.0) {
            throw new IllegalArgumentException(
                "lut_min_moved_sink_fraction must be non-negative"
            );
        }
        double shortConeMinMarginalBenefit = JsonSupport.requiredDoubleField(
            actionParamsJson,
            "short_cone_min_marginal_benefit_per_replica"
        );
        if (!Double.isFinite(shortConeMinMarginalBenefit) || shortConeMinMarginalBenefit < 0.0) {
            throw new IllegalArgumentException(
                "short_cone_min_marginal_benefit_per_replica must be non-negative"
            );
        }
        double loadReliefMinRouteSpanReduction = JsonSupport.requiredDoubleField(
            actionParamsJson,
            "load_relief_min_route_span_reduction"
        );
        if (!Double.isFinite(loadReliefMinRouteSpanReduction)
            || loadReliefMinRouteSpanReduction < 0.0) {
            throw new IllegalArgumentException(
                "load_relief_min_route_span_reduction must be non-negative"
            );
        }
        double loadReliefMinMovedBranchOutlierScore = JsonSupport.requiredDoubleField(
            actionParamsJson,
            "load_relief_min_moved_branch_outlier_score"
        );
        if (!Double.isFinite(loadReliefMinMovedBranchOutlierScore)
            || loadReliefMinMovedBranchOutlierScore < 0.0) {
            throw new IllegalArgumentException(
                "load_relief_min_moved_branch_outlier_score must be non-negative"
            );
        }
        double shortConeCapBumpMinBenefitPs = JsonSupport.requiredDoubleField(
            actionParamsJson,
            "short_cone_model_positive_cap_bump_min_benefit_ps"
        );
        if (!Double.isFinite(shortConeCapBumpMinBenefitPs)
            || shortConeCapBumpMinBenefitPs < 0.0) {
            throw new IllegalArgumentException(
                "short_cone_model_positive_cap_bump_min_benefit_ps must be non-negative"
            );
        }
        int ffGreenFanoutThreshold = JsonSupport.requiredIntField(
            actionParamsJson,
            "ff_green_fanout_threshold"
        );
        int ffModelEligibleMinFanout = JsonSupport.requiredIntField(
            actionParamsJson,
            "ff_model_eligible_min_fanout"
        );
        if (ffModelEligibleMinFanout > ffGreenFanoutThreshold) {
            throw new IllegalArgumentException(
                "ff_model_eligible_min_fanout must be <= ff_green_fanout_threshold"
            );
        }
        validateRequiredMode(
            actionParamsJson,
            "lut_boundary_benefit_gate_mode",
            List.of("hard", "timing_prune_only", "score_only")
        );
        validateRequiredMode(
            actionParamsJson,
            "ff_large_fanout_benefit_gate_mode",
            List.of("hard", "timing_prune_only", "score_only")
        );
        validateRequiredMode(
            actionParamsJson,
            "short_cone_benefit_gate_mode",
            List.of("hard", "timing_prune_only", "score_only")
        );
        validateRequiredMode(
            actionParamsJson,
            "timing_estimate_pruning_mode",
            List.of("strong_only", "boundary_hard", "score_only")
        );
    }

    private static void validateRequiredMode(
        String json,
        String fieldName,
        List<String> allowedValues
    ) {
        String value = JsonSupport.requiredStringField(json, fieldName);
        if (!allowedValues.contains(value)) {
            throw new IllegalArgumentException(fieldName + " has unsupported mode");
        }
    }

    private static boolean validRatio(double value) {
        return Double.isFinite(value) && value > 0.0 && value <= 1.0;
    }

    public static String replicationPlannerContractJson(
        String actionId,
        String sourceIdentityJson,
        List<String> allowedReplicationTypes,
        int timingPathCount
    ) {
        return replicationPlannerContractJson(
            actionId,
            sourceIdentityJson,
            allowedReplicationTypes,
            timingPathCount,
            new PlannerDiagnostics()
        );
    }

    static String replicationPlannerContractJson(
        String actionId,
        String sourceIdentityJson,
        List<String> allowedReplicationTypes,
        int timingPathCount,
        PlannerDiagnostics diagnostics
    ) {
        return "{"
            + "\"schema_version\":1"
            + ",\"planner_algorithm\":\"clustered_replication_v1\""
            + ",\"certificate_kind\":\"clustered_replication_v1\""
            + ",\"action_id\":\"" + JsonSupport.escape(actionId) + "\""
            + ",\"source_checkpoint_identity\":" + sourceIdentityJson
            + ",\"timing_path_count\":" + timingPathCount
            + ",\"replication_type_options\":" + stringArrayJson(allowedReplicationTypes)
            + ",\"selected_object_fields\":" + stringArrayJson(List.of(
                "source_object_kind",
                "logical_name",
                "source_cell",
                "source_net",
                "driver_pin",
                "alternative_driver",
                "alternative_net",
                "alternative_driver_pin",
                "cone_root",
                "cone_cell_count",
                "cone_depth",
                "cone_cells",
                "cone_nets",
                "cone_boundary_inputs",
                "cone_boundary_input_nets",
                "cone_internal_connectivity"
            ))
            + ",\"sink_cluster_fields\":" + stringArrayJson(List.of(
                "cluster_id",
                "sink_pins",
                "centroid",
                "region",
                "reason_tags"
            ))
            + ",\"placement_target_fields\":" + stringArrayJson(List.of(
                "replica_id",
                "source_cell",
                "site",
                "bel",
                "reason_tags"
            ))
            + ",\"planning_root_param_fields\":" + stringArrayJson(List.of(
                "planning_root_generation_policy"
            ))
            + ",\"timing_estimate_param_fields\":" + stringArrayJson(List.of(
                "timing_estimate_enabled",
                "timing_estimate_use_for_pruning",
                "timing_estimate_strong_unfavorable_margin_ps",
                "timing_estimate_max_boundary_to_output_ratio",
                "timing_estimate_geometry_slack_ratio",
                "timing_estimate_pruning_mode"
            ))
            + ",\"clustered_sandbox_param_fields\":" + stringArrayJson(List.of(
                "clustered_sandbox_enabled",
                "clustered_sandbox_worker_count",
                "clustered_sandbox_global_candidate_cap",
                "clustered_sandbox_probe_budget",
                "clustered_sandbox_close_relief_ratio",
                "clustered_sandbox_safer_destination_relief_ratio"
            ))
            + ",\"scoring_threshold_param_fields\":" + stringArrayJson(List.of(
                "lut_min_moved_sink_fraction",
                "lut_min_moved_sinks_per_replica",
                "lut_boundary_benefit_gate_mode",
                "ff_green_fanout_threshold",
                "ff_model_eligible_min_fanout",
                "ff_large_fanout_benefit_gate_mode",
                "ff_placement_frontier_cap_per_partition",
                "short_cone_benefit_gate_mode",
                "short_cone_min_marginal_benefit_per_replica",
                "load_relief_path_impact_enabled",
                "load_relief_min_route_span_reduction",
                "load_relief_min_fanout_drop",
                "load_relief_min_moved_branch_outlier_score",
                "load_relief_requires_timing_model",
                "short_cone_model_positive_cap_bump_enabled",
                "short_cone_model_positive_cap_bump_max_extra_replicas",
                "short_cone_model_positive_cap_bump_min_benefit_ps",
                "short_cone_model_positive_cap_bump_max_candidates"
            ))
            + ",\"equivalent_driver_index_summary\":"
            + jsonValue(diagnostics.equivalentDriverIndexSummary(), false)
            + ",\"candidate_object_pool_count\":" + diagnostics.candidateObjectPoolCount
            + ",\"rejected_counts_by_reason\":" + intMapJson(diagnostics.rejectedCounts)
            + ",\"requires_plan_digest\":true"
            + "}";
    }

    public static String regionAwareSinkPartitionPolicyJsonForTest() {
        List<String> logicalPins = List.of("top/sink_a/D", "top/sink_b/D", "top/sink_c/D");
        Map<String, String> physicalPins = new LinkedHashMap<>();
        physicalPins.put("top/sink_a/D", "A");
        physicalPins.put("top/sink_b/D", "B");
        physicalPins.put("top/sink_c/D", "C");
        Map<String, SinkSiteEvidence> siteEvidence = new LinkedHashMap<>();
        siteEvidence.put(
            "top/sink_a/D",
            SinkSiteEvidence.synthetic("A", "SLICE_X10Y10", "X0Y0", 10, 10)
        );
        siteEvidence.put(
            "top/sink_b/D",
            SinkSiteEvidence.synthetic("B", "SLICE_X40Y10", "X1Y0", 40, 10)
        );
        siteEvidence.put(
            "top/sink_c/D",
            SinkSiteEvidence.synthetic("C", "SLICE_X42Y12", "X1Y0", 42, 12)
        );
        SinkPartitionPlan partition = SinkPartitionPlan.timingRegionBalanced(
            RecoveredSinkSet.ok(logicalPins, physicalPins, siteEvidence),
            "top/sink_b/D",
            "timing_region_balanced_v1"
        );
        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("sink_clusters", partition.sinkClusters());
        payload.put("partition_evidence", partition.sinkPartitionMap());
        return jsonValue(payload, false);
    }

    public static String lutCloneResponseShapeJsonForTest() {
        String identityJson = "{\"path\":\"best.dcp\",\"byte_count\":12,\"sha256\":\""
            + "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
            + "\"}";
        String paramsJson = "{"
            + "\"allowed_replication_types\":[\"lut_cell_replication_v1\"],"
            + "\"max_candidate_objects\":8,"
            + "\"max_paths_scanned\":12,"
            + "\"max_candidate_sinks\":4,"
            + "\"max_sink_groups\":3,"
            + "\"max_replicas\":1,"
            + "\"max_cone_cells\":4,"
            + "\"max_cone_depth\":3,"
            + "\"max_changed_cells\":4,"
            + "\"max_changed_nets\":6,"
            + "\"placement_search_radius_tiles\":20,"
            + "\"cluster_policy\":\"timing_region_balanced_v1\","
            + "\"planning_root_generation_policy\":\"vivado_path_1_only_v1\","
            + "\"only_use_empty_sites\":true,"
            + "\"repair_mode\":\"targeted_nets_delay\","
            + "\"timeout_sec\":120,"
            + "\"timing_estimate_enabled\":true,"
            + "\"timing_estimate_use_for_pruning\":false,"
            + "\"timing_estimate_strong_unfavorable_margin_ps\":150.0,"
            + "\"timing_estimate_max_boundary_to_output_ratio\":1.5,"
            + "\"timing_estimate_geometry_slack_ratio\":0.10,"
            + "\"clustered_sandbox_enabled\":false,"
            + "\"clustered_sandbox_worker_count\":1,"
            + "\"clustered_sandbox_global_candidate_cap\":11,"
            + "\"clustered_sandbox_probe_budget\":512,"
            + "\"clustered_sandbox_close_relief_ratio\":0.90,"
            + "\"clustered_sandbox_safer_destination_relief_ratio\":0.75,"
            + "\"lut_min_moved_sink_fraction\":0.05,"
            + "\"lut_min_moved_sinks_per_replica\":2,"
            + "\"lut_boundary_benefit_gate_mode\":\"timing_prune_only\","
            + "\"ff_green_fanout_threshold\":4,"
            + "\"ff_model_eligible_min_fanout\":2,"
            + "\"ff_large_fanout_benefit_gate_mode\":\"timing_prune_only\","
            + "\"ff_placement_frontier_cap_per_partition\":4,"
            + "\"short_cone_benefit_gate_mode\":\"timing_prune_only\","
            + "\"short_cone_min_marginal_benefit_per_replica\":0.01,"
            + "\"timing_estimate_pruning_mode\":\"strong_only\","
            + "\"load_relief_path_impact_enabled\":true,"
            + "\"load_relief_min_route_span_reduction\":0.02,"
            + "\"load_relief_min_fanout_drop\":1,"
            + "\"load_relief_min_moved_branch_outlier_score\":0.20,"
            + "\"load_relief_requires_timing_model\":false,"
            + "\"short_cone_model_positive_cap_bump_enabled\":false,"
            + "\"short_cone_model_positive_cap_bump_max_extra_replicas\":1,"
            + "\"short_cone_model_positive_cap_bump_min_benefit_ps\":50.0,"
            + "\"short_cone_model_positive_cap_bump_max_candidates\":1"
            + "}";
        ReplicationActionParams actionParams = ReplicationActionParams.fromJson(paramsJson);
        CheckpointIdentityRequest sourceIdentity = CheckpointIdentityRequest.fromJson(identityJson);
        List<String> logicalPins = List.of("top/sink_a/D", "top/sink_b/D", "top/sink_c/D");
        Map<String, String> physicalPins = new LinkedHashMap<>();
        physicalPins.put("top/sink_a/D", "A");
        physicalPins.put("top/sink_b/D", "B");
        physicalPins.put("top/sink_c/D", "C");
        SinkPartitionPlan partition = SinkPartitionPlan.timingRegionBalanced(
            RecoveredSinkSet.ok(logicalPins, physicalPins, Map.of()),
            "top/sink_b/D",
            actionParams.clusterPolicy
        );
        Map<String, Object> target = new LinkedHashMap<>();
        target.put("replica_id", "replica_0");
        target.put("source_cell", "top/src_lut");
        target.put("site", "SLICE_X40Y12");
        target.put("bel", "A6LUT");
        String planJson = clusteredReplicationPlanJson(
            "replicate.clustered.small",
            sourceIdentity,
            actionParams,
            LUT_CELL_REPLICATION,
            "lut",
            "top/src_lut",
            "top/src_lut/fanout_net",
            "top/src_lut/O",
            1,
            partition,
            List.of(target),
            Map.of(),
            List.of("lut_cell_clone_candidate", "rw_source_identity_revalidated")
        );
        ReplicationApplyPlan plan = ReplicationApplyPlan.fromJson(planJson);
        ReplicationChangeSet changes = new ReplicationChangeSet(
            null,
            LUT_CELL_REPLICATION,
            "lut_cell_clone_v1",
            "top/src_lut/fanout_net",
            "LUT6",
            "SLICE_X10Y10/A_O",
            false,
            List.of("top/src_lut_rep0"),
            List.of("top/src_lut_rep0"),
            List.of("top/src_lut_rep0/fanout_net"),
            List.of("top/src_lut/fanout_net", "top/src_lut_rep0/fanout_net"),
            List.of(),
            List.of(),
            Map.of(),
            List.of(),
            Map.of(),
            "lut_clone",
            null
        );
        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("replica_map", changes.replicaMap(plan));
        payload.put("changed_objects", changes.changedObjects());
        payload.put("repair_scope", changes.repairScope(actionParams.repairMode));
        return jsonValue(payload, false);
    }

    public static String planClusteredReplicationCandidateFromFactsForTest(
        String actionId,
        String sourceIdentityJson,
        String actionParamsJson,
        List<String> allowedReplicationTypes,
        int coneCellCount,
        int coneDepth,
        boolean coneEvidenceOk,
        boolean placementEvidenceOk
    ) {
        ReplicationActionParams actionParams = ReplicationActionParams.fromJson(actionParamsJson);
        CheckpointIdentityRequest sourceIdentity = CheckpointIdentityRequest.fromJson(sourceIdentityJson);
        List<String> logicalPins = List.of("top/sink_a/D", "top/sink_b/D", "top/sink_c/D");
        Map<String, String> physicalPins = new LinkedHashMap<>();
        physicalPins.put("top/sink_a/D", "A");
        physicalPins.put("top/sink_b/D", "B");
        physicalPins.put("top/sink_c/D", "C");
        Map<String, SinkSiteEvidence> siteEvidence = new LinkedHashMap<>();
        siteEvidence.put(
            "top/sink_a/D",
            SinkSiteEvidence.synthetic("A", "SLICE_X10Y10", "X0Y0", 10, 10)
        );
        siteEvidence.put(
            "top/sink_b/D",
            SinkSiteEvidence.synthetic("B", "SLICE_X40Y10", "X1Y0", 40, 10)
        );
        siteEvidence.put(
            "top/sink_c/D",
            SinkSiteEvidence.synthetic("C", "SLICE_X42Y12", "X1Y0", 42, 12)
        );
        SinkPartitionPlan partition = SinkPartitionPlan.timingRegionBalanced(
            RecoveredSinkSet.ok(logicalPins, physicalPins, siteEvidence),
            "top/sink_b/D",
            actionParams.clusterPolicy
        );
        if (
            allowedReplicationTypes.contains(SHORT_CONE_REPLICATION)
                && actionParams.maxReplicas > 0
                && coneCellCount >= 1
                && coneDepth >= 1
                && coneCellCount <= actionParams.maxConeCells
                && coneDepth <= actionParams.maxConeDepth
                && preferShortConeForPlanner(
                    coneCellCount,
                    allowedReplicationTypes.contains(LUT_CELL_REPLICATION),
                    coneEvidenceOk
                )
                && placementEvidenceOk
        ) {
            List<String> coneCells = coneCellCount > 1
                ? List.of("top/cone_mid", "top/cone_root")
                : List.of("top/cone_root");
            List<Map<String, Object>> placementTargets = new ArrayList<>();
            for (int index = 0; index < coneCells.size(); index++) {
                Map<String, Object> target = new LinkedHashMap<>();
                target.put("replica_id", "cone_cell_" + index);
                target.put("source_cell", coneCells.get(index));
                target.put("site", "SLICE_X" + (40 + index) + "Y12");
                target.put("bel", index == 0 ? "A6LUT" : "B6LUT");
                placementTargets.add(target);
            }
            Map<String, Object> selectedObjectExtras = new LinkedHashMap<>();
            selectedObjectExtras.put("cone_root", "top/cone_root");
            selectedObjectExtras.put("cone_cell_count", coneCellCount);
            selectedObjectExtras.put("cone_depth", coneDepth);
            selectedObjectExtras.put("cone_cells", coneCells);
            return clusteredReplicationPlanJson(
                actionId,
                sourceIdentity,
                actionParams,
                SHORT_CONE_REPLICATION,
                "short_cone",
                "top/cone_root",
                "top/cone_root/fanout_net",
                "top/cone_root/O",
                1,
                partition,
                placementTargets,
                selectedObjectExtras,
                List.of(
                    "short_cone_clone_candidate",
                    coneCellCount > 1 ? "bounded_multi_cell_lut_cone" : "bounded_single_lut_cone",
                    "timing_region_balanced_v1",
                    "rw_source_identity_revalidated"
                )
            );
        }
        if (
            allowedReplicationTypes.contains(LUT_CELL_REPLICATION)
                && actionParams.maxReplicas > 0
                && placementEvidenceOk
        ) {
            Map<String, Object> lutTarget = new LinkedHashMap<>();
            lutTarget.put("replica_id", "replica_0");
            lutTarget.put("site", "SLICE_X40Y12");
            lutTarget.put("bel", "A6LUT");
            return clusteredReplicationPlanJson(
                actionId,
                sourceIdentity,
                actionParams,
                LUT_CELL_REPLICATION,
                "lut",
                "top/cone_root",
                "top/cone_root/fanout_net",
                "top/cone_root/O",
                1,
                partition,
                List.of(lutTarget),
                Map.of(),
                List.of("lut_cell_clone_candidate", "rw_source_identity_revalidated")
            );
        }
        return "";
    }

    private static String planClusteredReplicationCandidate(
        DcpStore store,
        Design design,
        String actionId,
        CheckpointIdentityRequest sourceIdentity,
        String actionParamsJson,
        List<String> allowedReplicationTypes,
        List<String> criticalPathObjects,
        List<String> suppressedScopeDigests,
        PlannerDiagnostics diagnostics,
        WorkerTimingContext timingContext
    ) {
        ReplicationActionParams actionParams = ReplicationActionParams.fromJson(actionParamsJson);
        Set<String> suppressedScopes = new LinkedHashSet<>(suppressedScopeDigests);
        List<FfReplicationPlanCandidate> ffCandidates = new ArrayList<>();
        List<LutReplicationPlanCandidate> lutCandidates = new ArrayList<>();
        List<ShortConeReplicationPlanCandidate> shortConeCandidates = new ArrayList<>();
        List<ReplicationCandidateEnvelope> equivalentDriverCandidates = new ArrayList<>();
        List<Map<String, Object>> shortConeRejectedCandidateSummaries = new ArrayList<>();
        LogicalNetIndex logicalNetIndex = LogicalNetIndex.build(design);
        SinkRecoveryCache sinkRecoveryCache = new SinkRecoveryCache();
        ShortConeDiscoveryCache shortConeDiscoveryCache = new ShortConeDiscoveryCache();
        LutSourceFactCache lutSourceFactCache = new LutSourceFactCache();
        FfDriverFanoutReplication.FfPlanningCache ffPlanningCache =
            new FfDriverFanoutReplication.FfPlanningCache();
        EquivalentDriverIndexLazyCache equivalentDriverIndex =
            new EquivalentDriverIndexLazyCache(
                design,
                logicalNetIndex,
                allowedReplicationTypes.contains(EQUIVALENT_DRIVER_REWIRE),
                diagnostics
            );
        int remainingLutCandidateTopologyBudget = Math.max(1, actionParams.maxCandidateObjects);
        int remainingEquivalentDriverCandidateBudget =
            Math.max(1, actionParams.maxCandidateObjects);
        double worstCriticalPathSlackNs =
            CriticalNetEvidence.worstSlackNs(criticalPathObjects);
        List<CriticalNetEvidence> criticalNetEvidence =
            deduplicatedCriticalNetEvidence(
                criticalPathObjects,
                worstCriticalPathSlackNs,
                diagnostics
            );
        PlanningRootSelection planningRootSelection = PlanningRootSelector.select(
            design,
            criticalNetEvidence,
            actionParams,
            allowedReplicationTypes,
            criticalPathObjects.size(),
            criticalNetEvidence.size()
        );
        diagnostics.recordPlanningRootSelection(planningRootSelection);
        CriticalPathTouchIndex criticalPathTouchIndex =
            CriticalPathTouchIndex.fromPathObjects(criticalPathObjects);
        for (PlanningRoot planningRoot : planningRootSelection.selectedRoots()) {
            PlanningRootCostSnapshot rootCostSnapshot =
                diagnostics.beginPlanningRootCost(planningRoot);
            try {
                for (CriticalNetEvidence rootEvidence : planningRoot.orderedEvidenceForPlanning()) {
                    CriticalNetEvidence evidence = rootEvidence.withPlanningRoot(planningRoot);
                    Net sourceNet = design.getNet(evidence.netName);
                    Cell sourceCell = design.getCell(evidence.sourceCellName);
                    if (sourceNet == null || sourceCell == null) {
                        diagnostics.reject(
                            "unresolved_critical_path_source",
                            "critical-path net/source cell could not be resolved in RapidWright design",
                            evidence,
                            sourceNet,
                            sourceCell,
                            null
                        );
                        continue;
                    }
                    diagnostics.recordCandidate(evidence, sourceNet, sourceCell, null);
                    if (!FfDriverFanoutReplication.sourcePrimitiveCanFeedAllowedReplication(
                            sourceCell,
                            allowedReplicationTypes,
                            isSupportedLutCell(sourceCell)
                        )) {
                        diagnostics.reject(
                            "unsupported_replication_driver",
                            FfDriverFanoutReplication.unsupportedReplicationDriverMessage(
                                sourceCell,
                                allowedReplicationTypes
                            ),
                            evidence,
                            sourceNet,
                            sourceCell,
                            null
                        );
                        continue;
                    }
                LutSourceFacts lutSourceFacts = null;
                if (
                    (allowedReplicationTypes.contains(LUT_CELL_REPLICATION)
                        || allowedReplicationTypes.contains(EQUIVALENT_DRIVER_REWIRE))
                        && isSupportedLutCell(sourceCell)
                ) {
                    lutSourceFacts = lutSourceFactCache.factsFor(
                        sourceCell,
                        sourceNet,
                        evidence.sourcePinName,
                        diagnostics
                    );
                }
                if (
                    allowedReplicationTypes.contains(FF_DRIVER_FANOUT_REPLICATION)
                        && isSupportedFlipFlop(sourceCell)
                ) {
                    FfSourceClassEvidence nameOnlySourceClass =
                        ffSourceClassEvidence(sourceNet, sourceCell, null);
                    if (nameOnlySourceClass.isStructuralHardReject()) {
                        diagnostics.reject(
                            nameOnlySourceClass.rejectionReason,
                            nameOnlySourceClass.message,
                            evidence,
                            sourceNet,
                            sourceCell,
                            null,
                            sourceSuspicionProofEvidence(
                                FF_DRIVER_FANOUT_REPLICATION,
                                sourceNet,
                                sourceCell,
                                nameOnlySourceClass.toMap(),
                                false,
                                true
                            )
                        );
                        continue;
                    }
                }
                LutSourceClassEvidence lutSourceClass = null;
                if (
                    (allowedReplicationTypes.contains(LUT_CELL_REPLICATION)
                        || allowedReplicationTypes.contains(EQUIVALENT_DRIVER_REWIRE))
                        && isSupportedLutCell(sourceCell)
                ) {
                    lutSourceClass = lutSourceFacts == null
                        ? lutSourceClassEvidence(sourceNet, sourceCell, null)
                        : lutSourceFacts.nameOnlySourceClass(sourceNet, sourceCell);
                    if (lutSourceClass.isStructuralHardReject()) {
                        diagnostics.reject(
                            lutSourceClass.rejectionReason,
                            lutSourceClass.message,
                            evidence,
                            sourceNet,
                            sourceCell,
                            null,
                            sourceSuspicionProofEvidence(
                                LUT_CELL_REPLICATION,
                                sourceNet,
                                sourceCell,
                                lutSourceClass.toMap(),
                                false,
                                true
                            )
                        );
                        continue;
                    }
                }
                if (
                    allowedReplicationTypes.contains(SHORT_CONE_REPLICATION)
                        && isSupportedLutCell(sourceCell)
                ) {
                    long preConeSourceClassificationStarted = System.nanoTime();
                    ShortConeSourceClassEvidence sourceOnlyPreConeSourceClass =
                        ShortConeSourceClassifier.preConeSourceClassEvidence(
                            sourceNet,
                            sourceCell,
                            null
                        );
                    diagnostics.recordShortConeSourceClassification(
                        preConeSourceClassificationStarted
                    );
                    if (sourceOnlyPreConeSourceClass.isStructuralHardReject()) {
                        diagnostics.recordShortConeSourceSearched(
                            evidence,
                            sourceNet,
                            sourceCell,
                            null
                        );
                        diagnostics.recordShortConePreConeRejected(
                            sourceOnlyPreConeSourceClass
                        );
                        diagnostics.reject(
                            "short_cone_source_control_like",
                            sourceOnlyPreConeSourceClass.message,
                            evidence,
                            sourceNet,
                            sourceCell,
                            null,
                            sourceSuspicionProofEvidence(
                                SHORT_CONE_REPLICATION,
                                sourceNet,
                                sourceCell,
                                shortConePreConeRejectionEvidence(sourceOnlyPreConeSourceClass),
                                false,
                                !sourceOnlyPreConeSourceClass.classification.startsWith("unsupported_")
                            )
                        );
                        continue;
                    }
                }
                if (unsafeReplicationSourceNet(sourceNet)) {
                    diagnostics.reject(
                        "unsafe_replication_source_net",
                        "source net is clock/static/control-like/fixed-route and unsafe for FF fanout replication: "
                            + sourceNet.getName(),
                        evidence,
                        sourceNet,
                        sourceCell,
                        null
                    );
                    continue;
                }
                RecoveredSinkSet recovered;
                if (lutSourceFacts == null) {
                    recovered = sinkRecoveryCache.recoveredSinks(
                        design,
                        sourceCell,
                        sourceNet,
                        evidence.netName,
                        diagnostics
                    );
                } else {
                    recovered = lutSourceFacts.recoveredSinks(
                        design,
                        sourceCell,
                        sourceNet,
                        evidence.netName,
                        diagnostics,
                        sinkRecoveryCache
                    );
                }
                if (recovered.evidenceError != null || recovered.logicalPins.size() < 2) {
                    diagnostics.reject(
                        "unrecoverable_source_net_sinks",
                        recovered.evidenceError == null
                            ? "pre-mutation source net has fewer than two recoverable logical sinks"
                            : recovered.evidenceError,
                        evidence,
                        sourceNet,
                        sourceCell,
                        recovered
                    );
                    continue;
                }
                diagnostics.recordCandidate(evidence, sourceNet, sourceCell, recovered);
                FfSourceClassEvidence ffSourceClass = null;
                if (
                    allowedReplicationTypes.contains(FF_DRIVER_FANOUT_REPLICATION)
                        && isSupportedFlipFlop(sourceCell)
                ) {
                    ffSourceClass = ffSourceClassEvidence(sourceNet, sourceCell, recovered);
                    if (ffSourceClass.isStructuralHardReject()) {
                        diagnostics.reject(
                            ffSourceClass.rejectionReason,
                            ffSourceClass.message,
                            evidence,
                            sourceNet,
                            sourceCell,
                            recovered,
                            sourceSuspicionProofEvidence(
                                FF_DRIVER_FANOUT_REPLICATION,
                                sourceNet,
                                sourceCell,
                                ffSourceClass.toMap(),
                                false,
                                true
                            )
                        );
                        continue;
                    }
                }
                if (
                    (allowedReplicationTypes.contains(LUT_CELL_REPLICATION)
                        || allowedReplicationTypes.contains(EQUIVALENT_DRIVER_REWIRE))
                        && isSupportedLutCell(sourceCell)
                ) {
                    lutSourceClass = lutSourceFacts == null
                        ? lutSourceClassEvidence(sourceNet, sourceCell, recovered)
                        : lutSourceFacts.recoveredSourceClass(sourceNet, sourceCell, recovered);
                    if (lutSourceClass.isStructuralHardReject()) {
                        diagnostics.reject(
                            lutSourceClass.rejectionReason,
                            lutSourceClass.message,
                            evidence,
                            sourceNet,
                            sourceCell,
                            recovered,
                            sourceSuspicionProofEvidence(
                                LUT_CELL_REPLICATION,
                                sourceNet,
                                sourceCell,
                                lutSourceClass.toMap(),
                                false,
                                true
                            )
                        );
                        continue;
                    }
                }
                SourceSafetyEvidence safety = sourceSafetyEvidence(sourceNet, recovered);
                if (safety.isBroadControl) {
                    diagnostics.reject(
                        "broad_control_replication_scope",
                        safety.message,
                        evidence,
                        sourceNet,
                        sourceCell,
                        recovered
                    );
                    continue;
                }
                if (actionParams.maxSinkGroups < 2) {
                    diagnostics.reject(
                        "max_sink_groups_below_two",
                        "clustered replication requires at least two sink groups",
                        evidence,
                        sourceNet,
                        sourceCell,
                        recovered
                    );
                    continue;
                }
                SinkPartitionPlan partition = SinkPartitionPlan.timingRegionBalanced(
                    recovered,
                    evidence.sinkPinName,
                    actionParams.clusterPolicy
                );
                if (
                    allowedReplicationTypes.contains(FF_DRIVER_FANOUT_REPLICATION)
                ) {
                    boolean ffHandled = FfDriverFanoutReplication.collectPlanCandidatesForRecoveredSource(
                        design,
                        allowedReplicationTypes,
                        actionParams,
                        evidence,
                        sourceNet,
                        sourceCell,
                        recovered,
                        ffSourceClass,
                        diagnostics,
                        ffCandidates,
                        ffPlanningCache
                    );
                    if (ffHandled) {
                        continue;
                    }
                }
                if (
                    allowedReplicationTypes.contains(EQUIVALENT_DRIVER_REWIRE)
                        && actionParams.maxReplicas >= 0
                        && isSupportedLutCell(sourceCell)
                        && remainingEquivalentDriverCandidateBudget > 0
                ) {
                    int beforeEquivalentCandidateCount = equivalentDriverCandidates.size();
                    remainingEquivalentDriverCandidateBudget =
                        collectEquivalentDriverCandidateEnvelopes(
                            design,
                            actionId,
                            sourceIdentity,
                            actionParams,
                            equivalentDriverIndex,
                            evidence,
                            sourceNet,
                            sourceCell,
                            recovered,
                            diagnostics,
                            equivalentDriverCandidates,
                            criticalPathTouchIndex,
                            remainingEquivalentDriverCandidateBudget
                        );
                    if (equivalentDriverCandidates.size() > beforeEquivalentCandidateCount) {
                        diagnostics.recordCandidate(evidence, sourceNet, sourceCell, recovered);
                    }
                }
                if (
                    allowedReplicationTypes.contains(SHORT_CONE_REPLICATION)
                        && isSupportedLutCell(sourceCell)
                        && actionParams.maxReplicas > 0
                        && actionParams.maxConeCells >= 1
                        && actionParams.maxConeDepth >= 1
                ) {
                    diagnostics.recordShortConeSourceSearched(evidence, sourceNet, sourceCell, recovered);
                    long preConeSourceClassificationStarted = System.nanoTime();
                    ShortConeSourceClassEvidence shortConePreConeSourceClass =
                        ShortConeSourceClassifier.preConeSourceClassEvidence(
                            sourceNet,
                            sourceCell,
                            recovered
                        );
                    diagnostics.recordShortConeSourceClassification(
                        preConeSourceClassificationStarted
                    );
                    if (shortConePreConeSourceClass.isStructuralHardReject()) {
                        diagnostics.recordShortConePreConeRejected(shortConePreConeSourceClass);
                        diagnostics.reject(
                            "short_cone_source_control_like",
                            shortConePreConeSourceClass.message,
                            evidence,
                            sourceNet,
                            sourceCell,
                            recovered,
                            sourceSuspicionProofEvidence(
                                SHORT_CONE_REPLICATION,
                                sourceNet,
                                sourceCell,
                                shortConePreConeRejectionEvidence(shortConePreConeSourceClass),
                                false,
                                !shortConePreConeSourceClass.classification.startsWith("unsupported_")
                            )
                        );
                        continue;
                    }
                    ShortConeModel cone = shortConeDiscoveryCache.discoverShortCone(
                        design,
                        sourceCell,
                        sourceNet,
                        logicalNetIndex,
                        actionParams.maxConeCells,
                        actionParams.maxConeDepth,
                        diagnostics
                    );
                    long shortConeSourceClassificationStarted = System.nanoTime();
                    ShortConeSourceClassEvidence shortConeSourceClass =
                        ShortConeSourceClassifier.shortConeSourceClassEvidence(
                            sourceNet,
                            sourceCell,
                            cone,
                            recovered
                        );
                    diagnostics.recordShortConeSourceClassification(
                        shortConeSourceClassificationStarted
                    );
                    if (cone.evidenceError == null) {
                        diagnostics.recordShortConeConeDiscovered();
                    } else {
                        diagnostics.recordShortConeDiscoveryRejected(cone);
                        diagnostics.reject(
                            "short_cone_discovery_failed",
                            cone.evidenceError,
                            evidence,
                            sourceNet,
                            sourceCell,
                            recovered,
                            Map.of(
                                "candidate_scope",
                                "short_cone_clone",
                                "short_cone_discovery_status",
                                "rejected",
                                "short_cone_discovery_error",
                                cone.evidenceError
                            )
                        );
                    }
                    if (
                        cone.evidenceError == null
                            && shortConeSourceClass.isStructuralHardReject()
                    ) {
                        diagnostics.recordShortConeSourceClassRejected();
                        Map<String, Object> sourceClassEvidence = new LinkedHashMap<>(
                            shortConeSourceClass.toMap()
                        );
                        sourceClassEvidence.put("candidate_scope", "short_cone_clone");
                        sourceClassEvidence.put(
                            "specific_rejection_reason",
                            shortConeSourceClass.rejectionReason
                        );
                        diagnostics.reject(
                            "short_cone_source_control_like",
                            shortConeSourceClass.message,
                            evidence,
                            sourceNet,
                            sourceCell,
                            recovered,
                            sourceSuspicionProofEvidence(
                                SHORT_CONE_REPLICATION,
                                sourceNet,
                                sourceCell,
                                sourceClassEvidence,
                                false,
                                !shortConeSourceClass.classification.startsWith("unsupported_")
                            )
                        );
                        continue;
                    }
                    if (preferShortConeForPlanner(
                            cone.cellCount(),
                            allowedReplicationTypes.contains(LUT_CELL_REPLICATION),
                            cone.evidenceError == null
                        )) {
                        int uncappedShortConeReplicaLimit = Math.min(
                            Math.max(1, actionParams.maxReplicas),
                            Math.max(1, actionParams.maxSinkGroups - 1)
                        );
                        int shortConeReplicaLimit = uncappedShortConeReplicaLimit;
                        if (actionParams.maxChangedCells > 0 && cone.cellCount() > 0) {
                            shortConeReplicaLimit = Math.min(
                                shortConeReplicaLimit,
                                Math.max(1, actionParams.maxChangedCells / cone.cellCount())
                            );
                        }
                        List<SinkPartitionPlan> shortConePartitions =
                            new ArrayList<>(SinkPartitionPlan.candidatePartitions(
                                recovered,
                                evidence.sinkPinName,
                                actionParams.clusterPolicy,
                                shortConeReplicaLimit,
                                Math.max(1, actionParams.maxSinkGroups),
                                sourceCell
                            ));
                        Map<String, Map<String, Object>> capBumpPartitionEvidence =
                            shortConeModelPositiveCapBumpPartitions(
                                actionParams,
                                recovered,
                                evidence,
                                sourceCell,
                                cone,
                                shortConeReplicaLimit,
                                uncappedShortConeReplicaLimit,
                                shortConePartitions,
                                diagnostics
                            );
                        for (Map.Entry<String, Map<String, Object>> entry :
                            capBumpPartitionEvidence.entrySet()) {
                            Object partitionValue = entry.getValue().get("partition");
                            if (partitionValue instanceof SinkPartitionPlan capPartition) {
                                shortConePartitions.add(capPartition);
                            }
                        }
                        if (shortConePartitions.isEmpty()) {
                            diagnostics.reject(
                                "pre_apply_shared_site_wire_partition_split",
                                "all short-cone sink partitions split a recovered atomic site-wire sink group",
                                evidence,
                                sourceNet,
                                sourceCell,
                                recovered,
                                Map.of(
                                    "atomic_sink_groups",
                                    recovered.atomicSinkGroups,
                                    "atomic_sink_group_count",
                                    recovered.atomicSinkGroups.size(),
                                    "candidate_scope",
                                    "short_cone_clone"
                                )
                            );
                            continue;
                        }
                        for (SinkPartitionPlan shortConePartition : shortConePartitions) {
                            Map<String, Object> capBumpEvidence =
                                capBumpPartitionEvidence.getOrDefault(
                                    shortConePartition.partitionKey(),
                                    Map.of()
                                );
                            boolean capBumpCandidate = !capBumpEvidence.isEmpty();
                            diagnostics.recordShortConePartitionEvaluated();
                            int selectedReplicaCount =
                                shortConePartition.replicaGroupPinSets.size();
                            int expectedPlacementTargetCount =
                                selectedReplicaCount * cone.cellCount();
                            int estimatedChangedNetCount = shortConeEstimatedChangedNetCount(
                                selectedReplicaCount,
                                expectedPlacementTargetCount
                            );
                            if (
                                actionParams.maxChangedCells > 0
                                    && expectedPlacementTargetCount > actionParams.maxChangedCells
                            ) {
                                if (capBumpCandidate) {
                                    diagnostics.recordShortConeCapBumpRejected(
                                        "short_cone_model_positive_cap_bump_changed_cell_cap_exceeded",
                                        capBumpEvidence
                                    );
                                }
                                diagnostics.reject(
                                    capBumpCandidate
                                        ? "short_cone_model_positive_cap_bump_changed_cell_cap_exceeded"
                                        : "short_cone_changed_cell_cap_exceeded",
                                    "short-cone cone copies exceed max_changed_cells",
                                    evidence,
                                    sourceNet,
                                    sourceCell,
                                    recovered,
                                    Map.of(
                                        "short_cone_selected_replica_count",
                                        selectedReplicaCount,
                                        "cone_cell_count",
                                        cone.cellCount(),
                                        "expected_placement_target_count",
                                        expectedPlacementTargetCount
                                    )
                                );
                                continue;
                            }
                            if (
                                capBumpCandidate
                                    && actionParams.maxChangedNets > 0
                                    && estimatedChangedNetCount > actionParams.maxChangedNets
                            ) {
                                diagnostics.recordShortConeCapBumpRejected(
                                    "short_cone_model_positive_cap_bump_changed_net_cap_exceeded",
                                    capBumpEvidence
                                );
                                diagnostics.reject(
                                    "short_cone_model_positive_cap_bump_changed_net_cap_exceeded",
                                    "short-cone cap-bump estimated changed nets exceed max_changed_nets",
                                    evidence,
                                    sourceNet,
                                    sourceCell,
                                    recovered,
                                    withCapBumpEvidence(
                                        capBumpEvidence,
                                        Map.of(
                                            "short_cone_selected_replica_count",
                                            selectedReplicaCount,
                                            "cone_cell_count",
                                            cone.cellCount(),
                                            "expected_placement_target_count",
                                            expectedPlacementTargetCount,
                                            "estimated_changed_net_count",
                                            estimatedChangedNetCount
                                        )
                                    )
                                );
                                continue;
                            }
                            long shortConePlacementSearchStarted = System.nanoTime();
                            List<List<PlacementTarget>> targetAlternatives =
                                findConePlacementTargetAlternativesNearSinkCluster(
                                    design,
                                    cone.topologicalCells(),
                                    sourceCell,
                                    actionParams.placementSearchRadiusTiles,
                                    actionParams.onlyUseEmptySites,
                                    shortConePartition.replicaGroupPinSets,
                                    recovered.sinkSiteEvidence,
                                    Math.max(1, actionParams.maxCandidateObjects)
                                );
                            diagnostics.recordShortConePlacementSearch(
                                shortConePlacementSearchStarted
                            );
                            diagnostics.recordShortConePlacementTargetsEvaluated(targetAlternatives);
                            if (targetAlternatives.isEmpty()) {
                                diagnostics.recordShortConeCandidateRejected(
                                    "short_cone_no_legal_cone_placement"
                                );
                                diagnostics.reject(
                                    "short_cone_no_legal_cone_placement",
                                    "no complete legal short-cone placement target set near moved sink clusters",
                                    evidence,
                                    sourceNet,
                                    sourceCell,
                                    recovered,
                                    Map.of(
                                        "candidate_scope",
                                        "short_cone_clone",
                                        "short_cone_sink_partition_key",
                                        shortConePartition.partitionKey(),
                                        "short_cone_sink_partition_strategy",
                                        "shared_sink_partitioning_v1",
                                        "short_cone_placement_strategy",
                                        "sink_cluster_cone_placement_v1",
                                        "expected_placement_target_count",
                                        expectedPlacementTargetCount
                                    )
                                );
                                continue;
                            }
                            for (List<PlacementTarget> targets : targetAlternatives) {
                                diagnostics.recordShortConeCandidateEvaluated();
                                if (targets.size() != expectedPlacementTargetCount) {
                                    diagnostics.recordShortConeCandidateRejected(
                                        "short_cone_no_legal_cone_placement"
                                    );
                                    diagnostics.reject(
                                        "short_cone_no_legal_cone_placement",
                                        "short-cone placement target set does not cover selected_replica_count * cone_cell_count",
                                        evidence,
                                        sourceNet,
                                        sourceCell,
                                        recovered,
                                        Map.of(
                                            "expected_placement_target_count",
                                            expectedPlacementTargetCount,
                                            "actual_placement_target_count",
                                            targets.size()
                                        )
                                    );
                                    continue;
                                }
                                long shortConeBoundaryEvidenceStarted = System.nanoTime();
                                ShortConeBoundaryPlan boundaryPlan =
                                    ShortConeBoundaryPlanner.shortConeBoundaryEvidence(
                                        design,
                                        cone,
                                        targets
                                    );
                                diagnostics.recordShortConeBoundaryEvidence(
                                    shortConeBoundaryEvidenceStarted
                                );
                                if (!boundaryPlan.isAdmitted()) {
                                    diagnostics.recordShortConeBoundaryRejected();
                                    diagnostics.reject(
                                        boundaryPlan.rejectionReason(),
                                        boundaryPlan.message(),
                                        evidence,
                                        sourceNet,
                                        sourceCell,
                                        recovered,
                                        boundaryPlan.toMap()
                                    );
                                    continue;
                                }
                                Map<String, Object> selectedObjectExtras = cone.selectedObjectExtras();
                                List<Map<String, Object>> placementEvidence =
                                    targets.stream().map(PlacementTarget::toMap).toList();
                                Map<String, Object> shortConeAdmission = shortConePreApplyAdmission(
                                    shortConeSourceClass,
                                    boundaryPlan
                                );
                                selectedObjectExtras.put(
                                    "short_cone_source_classification",
                                    shortConeSourceClass.classification
                                );
                                selectedObjectExtras.put(
                                    "short_cone_pre_apply_admission",
                                    shortConeAdmission
                                );
                                selectedObjectExtras.put(
                                    "short_cone_sink_partition_strategy",
                                    "shared_sink_partitioning_v1"
                                );
                                selectedObjectExtras.put(
                                    "short_cone_selected_partition_key",
                                    shortConePartition.partitionKey()
                                );
                                selectedObjectExtras.put(
                                    "short_cone_placement_strategy",
                                    "sink_cluster_cone_placement_v1"
                                );
                                selectedObjectExtras.put(
                                    "short_cone_selected_replica_count",
                                    selectedReplicaCount
                                );
                                selectedObjectExtras.put(
                                    "short_cone_selected_moved_sink_count",
                                    shortConePartition.replicaGroupPins.size()
                                );
                                selectedObjectExtras.put(
                                    "short_cone_expected_placement_target_count",
                                    expectedPlacementTargetCount
                                );
                                if (capBumpCandidate) {
                                    selectedObjectExtras.put(
                                        "short_cone_model_positive_cap_bump",
                                        capBumpEvidence
                                    );
                                }
                                selectedObjectExtras.put(
                                    "short_cone_sink_cluster_placement_evidence",
                                    placementEvidence
                                );
                                Map<String, Object> plannerMetadata = new LinkedHashMap<>();
                                plannerMetadata.put(
                                    "short_cone_pre_apply_admission",
                                    shortConeAdmission
                                );
                                plannerMetadata.put(
                                    "short_cone_boundary_evidence",
                                    boundaryPlan.toMap()
                                );
                                plannerMetadata.put(
                                    "short_cone_sink_partition_strategy",
                                    "shared_sink_partitioning_v1"
                                );
                                plannerMetadata.put(
                                    "short_cone_selected_partition_key",
                                    shortConePartition.partitionKey()
                                );
                                plannerMetadata.put(
                                    "short_cone_placement_strategy",
                                    "sink_cluster_cone_placement_v1"
                                );
                                plannerMetadata.put(
                                    "short_cone_sink_cluster_placement_evidence",
                                    placementEvidence
                                );
                                plannerMetadata.put(
                                    "short_cone_expected_placement_target_count",
                                    expectedPlacementTargetCount
                                );
                                if (capBumpCandidate) {
                                    plannerMetadata.put(
                                        "short_cone_model_positive_cap_bump",
                                        capBumpEvidence
                                    );
                                }
                                ShortConeCandidateScore score =
                                    scoreShortConeReplicationCandidate(
                                        design,
                                        sourceCell,
                                        sourceNet,
                                        actionParams,
                                        recovered,
                                        cone,
                                        shortConePartition,
                                        targets,
                                        boundaryPlan,
                                        shortConeSourceClass
                                    );
                                putCriticalPathFallbackEvidence(
                                    score.components,
                                    evidence,
                                    actionParams
                                );
                                score.components.put(
                                    "source_classification_name_hits",
                                    shortConeSourceClass.toMap().getOrDefault(
                                        "source_classification_name_hits",
                                        List.of()
                                    )
                                );
                                selectedObjectExtras.put(
                                    "short_cone_score_components",
                                    score.components
                                );
                                shortConeAdmission.put(
                                    "short_cone_score_components",
                                    score.components
                                );
                                plannerMetadata.put(
                                    "short_cone_candidate_score_components",
                                    score.components
                                );
                                plannerMetadata.put(
                                    "planner_score_components",
                                    score.components
                                );
                                if (!score.accepted()) {
                                    if (capBumpCandidate) {
                                        diagnostics.recordShortConeCapBumpRejected(
                                            score.rejectionReason,
                                            capBumpEvidence
                                        );
                                    }
                                    diagnostics.recordShortConeCandidateRejected(
                                        score.rejectionReason
                                    );
                                    Map<String, Object> rejectionSummary =
                                        shortConeCandidateRejectionSummary(
                                            score.rejectionReason,
                                            score.rejectionMessage,
                                            sourceCell,
                                            sourceNet,
                                            shortConePartition,
                                            targets,
                                            score.components
                                        );
                                    shortConeRejectedCandidateSummaries.add(rejectionSummary);
                                    diagnostics.reject(
                                        score.rejectionReason,
                                        score.rejectionMessage,
                                        evidence,
                                        sourceNet,
                                        sourceCell,
                                        recovered,
                                        rejectionSummary
                                    );
                                    continue;
                                }
                                if (capBumpCandidate) {
                                    diagnostics.recordShortConeCapBumpAccepted(capBumpEvidence);
                                }
                                diagnostics.recordShortConeCandidateAccepted();
                                shortConeCandidates.add(new ShortConeReplicationPlanCandidate(
                                    sourceCell.getName(),
                                    sourceNet.getName(),
                                    evidence.sourcePinName,
                                    cone,
                                    shortConePartition,
                                    targets,
                                    selectedObjectExtras,
                                    List.of(
                                        "short_cone_clone_candidate",
                                        cone.cellCount() > 1
                                            ? "bounded_multi_cell_lut_cone"
                                            : "bounded_single_lut_cone",
                                        "shared_sink_partitioning_v1",
                                        "sink_cluster_cone_placement_v1",
                                        "short_cone_pre_apply_admission_classified",
                                        "rw_source_identity_revalidated"
                                    ),
                                    plannerMetadata,
                                    score,
                                    design,
                                    sourceCell,
                                    sourceNet,
                                    actionParams,
                                    recovered,
                                    evidence.sinkPinName,
                                    boundaryPlan
                                ));
                            }
                        }
                        if (cone.cellCount() > 1) {
                            continue;
                        }
                    }
                }
                if (
                    allowedReplicationTypes.contains(LUT_CELL_REPLICATION)
                        && isSupportedLutCell(sourceCell)
                        && actionParams.maxReplicas > 0
                ) {
                    LutBoundaryPrecheck lutBoundaryPrecheck =
                        lutSourceFacts == null
                            ? lutBoundaryPrecheck(design, sourceCell)
                            : lutSourceFacts.boundaryPrecheck(design, sourceCell);
                    diagnostics.recordLutBoundaryPrecheck(lutBoundaryPrecheck);
                    if (!lutBoundaryPrecheck.accepted()) {
                        Map<String, Object> precheckEvidence =
                            new LinkedHashMap<>(lutBoundaryPrecheck.toMap());
                        precheckEvidence.put("candidate_scope", "lut_cell_clone");
                        diagnostics.reject(
                            lutBoundaryPrecheck.rejectionReason(),
                            lutBoundaryPrecheck.rejectionMessage(),
                            evidence,
                            sourceNet,
                            sourceCell,
                            recovered,
                            precheckEvidence
                        );
                        continue;
                    }
                    int lutReplicaLimit = Math.min(
                        Math.max(1, actionParams.maxReplicas),
                        Math.max(1, actionParams.maxSinkGroups - 1)
                    );
                    List<SinkPartitionPlan> lutPartitions = SinkPartitionPlan.candidatePartitions(
                        recovered,
                        evidence.sinkPinName,
                        actionParams.clusterPolicy,
                        lutReplicaLimit,
                        Math.max(1, actionParams.maxSinkGroups),
                        sourceCell
                    );
                    if (lutPartitions.isEmpty()) {
                        diagnostics.reject(
                            "pre_apply_shared_site_wire_partition_split",
                            "all LUT sink partitions split a recovered atomic site-wire sink group",
                            evidence,
                            sourceNet,
                            sourceCell,
                            recovered,
                            Map.of(
                                "atomic_sink_groups",
                                recovered.atomicSinkGroups,
                                "atomic_sink_group_count",
                                recovered.atomicSinkGroups.size()
                            )
                        );
                        continue;
                    }
                    int maxLutAlternativesPerPartition =
                        lutPlacementAlternativesPerPartition(
                            actionParams,
                            lutPartitions.size(),
                            lutReplicaLimit
                        );
                    diagnostics.recordLutCandidateBudget(
                        lutPartitions.size(),
                        actionParams.maxCandidateObjects,
                        maxLutAlternativesPerPartition,
                        Math.max(1, actionParams.maxCandidateObjects)
                    );
                    LutPlacementTargetIndex lutPlacementIndex =
                        LutPlacementTargetIndex.forSource(
                            design,
                            sourceCell,
                            actionParams.onlyUseEmptySites
                        );
                    diagnostics.recordLutPlacementIndexBuild(lutPlacementIndex, sourceCell);
                    for (SinkPartitionPlan lutPartition : lutPartitions) {
                        if (remainingLutCandidateTopologyBudget <= 0) {
                            diagnostics.recordLutCandidateTopologyBudgetCapped(
                                lutPartition,
                                0,
                                maxLutAlternativesPerPartition,
                                "lut_candidate_topology_budget_exhausted"
                            );
                            continue;
                        }
                        diagnostics.recordLutSinkPartitionEvaluated();
                        int maxLutAlternativesForPartition = Math.min(
                            maxLutAlternativesPerPartition,
                            remainingLutCandidateTopologyBudget
                        );
                        if (maxLutAlternativesForPartition < maxLutAlternativesPerPartition) {
                            diagnostics.recordLutCandidateTopologyBudgetCapped(
                                lutPartition,
                                maxLutAlternativesForPartition,
                                maxLutAlternativesPerPartition,
                                "lut_candidate_topology_remaining_budget_capped"
                            );
                        } else if (maxLutAlternativesForPartition < lutReplicaLimit) {
                            diagnostics.recordLutCandidateTopologyBudgetCapped(
                                lutPartition,
                                maxLutAlternativesForPartition,
                                lutReplicaLimit,
                                "lut_placement_alternatives_per_partition_capped"
                            );
                        }
                        long lutPlacementSearchStarted = System.nanoTime();
                        List<List<PlacementTarget>> targetAlternatives =
                            findLutPlacementTargetAlternatives(
                                design,
                                sourceCell,
                                actionParams.placementSearchRadiusTiles,
                                actionParams.onlyUseEmptySites,
                                lutPartition.replicaGroupPinSets,
                                recovered.sinkSiteEvidence,
                                lutPlacementIndex,
                                maxLutAlternativesForPartition
                            );
                        diagnostics.recordLutPlacementAlternativeSearch(
                            lutPlacementSearchStarted,
                            targetAlternatives.size()
                        );
                        diagnostics.recordLutPlacementTargetsEvaluated(targetAlternatives);
                        if (targetAlternatives.isEmpty()) {
                            diagnostics.reject(
                                "lut_placement_target_unavailable",
                                "no complete legal LUT placement target set near moved sink clusters",
                                evidence,
                                sourceNet,
                                sourceCell,
                                recovered,
                                Map.of(
                                    "candidate_scope",
                                    "lut_cell_clone",
                                    "lut_sink_partition_key",
                                    lutPartition.partitionKey(),
                                    "lut_sink_partition_strategy",
                                    "shared_sink_partitioning_v1",
                                    "lut_placement_strategy",
                                    "sink_cluster_near_moved_groups_v1"
                                )
                            );
                            continue;
                        }
                        if (lutSourceClass == null) {
                            lutSourceClass = lutSourceFacts == null
                                ? lutSourceClassEvidence(sourceNet, sourceCell, recovered)
                                : lutSourceFacts.recoveredSourceClass(
                                    sourceNet,
                                    sourceCell,
                                    recovered
                                );
                        }
                        for (List<PlacementTarget> targets : targetAlternatives) {
                            if (remainingLutCandidateTopologyBudget <= 0) {
                                diagnostics.recordLutCandidateTopologyBudgetCapped(
                                    lutPartition,
                                    0,
                                    maxLutAlternativesPerPartition,
                                    "lut_candidate_topology_budget_exhausted"
                                );
                                break;
                            }
                            List<Map<String, Object>> boundaryEvidenceByReplica = new ArrayList<>();
                            List<String> connectedLutInputPinNames = lutSourceFacts == null
                                ? List.of()
                                : lutSourceFacts.connectedInputPinNames(design, sourceCell);
                            for (PlacementTarget target : targets) {
                                if (lutSourceFacts == null) {
                                    boundaryEvidenceByReplica.add(lutBoundaryEvidence(
                                        design,
                                        sourceCell,
                                        target
                                    ));
                                } else {
                                    boundaryEvidenceByReplica.add(lutBoundaryEvidence(
                                        design,
                                        sourceCell,
                                        target,
                                        connectedLutInputPinNames
                                    ));
                                }
                            }
                            Map<String, Object> boundaryEvidence = boundaryEvidenceByReplica.isEmpty()
                                ? Map.of()
                                : boundaryEvidenceByReplica.get(0);
                            diagnostics.recordLutCandidateEvaluated();
                            remainingLutCandidateTopologyBudget--;
                            LutCandidateScore score = scoreLutReplicationCandidate(
                                design,
                                sourceCell,
                                sourceNet,
                                actionParams,
                                recovered,
                                lutPartition,
                                targets,
                                boundaryEvidenceByReplica
                            );
                            putCriticalPathFallbackEvidence(
                                score.components,
                                evidence,
                                actionParams
                            );
                            score.components.put("source_classification", lutSourceClass.classification);
                            score.components.put("lut_source_classification", lutSourceClass.classification);
                            score.components.put(
                                "lut_boundary_precheck_status",
                                lutBoundaryPrecheck.status()
                            );
                            score.components.put(
                                "lut_boundary_precheck_decision",
                                lutBoundaryPrecheck.decision()
                            );
                            score.components.put(
                                "lut_boundary_precheck_input_count",
                                lutBoundaryPrecheck.inputCount()
                            );
                            score.components.put(
                                "lut_boundary_precheck_rejection_reason",
                                lutBoundaryPrecheck.rejectionReason()
                            );
                            score.components.put(
                                "source_classification_name_hits",
                                lutSourceClass.toMap().getOrDefault(
                                    "source_classification_name_hits",
                                    List.of()
                                )
                            );
                            addNameOnlySourceSuspicionEvidence(
                                score.components,
                                lutSourceClass,
                                sourceNet,
                                sourceCell
                            );
                            Map<String, Object> selectedObjectExtras = new LinkedHashMap<>();
                            selectedObjectExtras.put(
                                "lut_source_classification",
                                lutSourceClass.toMap()
                            );
                            selectedObjectExtras.put(
                                "lut_boundary_precheck_status",
                                lutBoundaryPrecheck.status()
                            );
                            selectedObjectExtras.put(
                                "lut_boundary_precheck_decision",
                                lutBoundaryPrecheck.decision()
                            );
                            selectedObjectExtras.put(
                                "lut_boundary_precheck_input_count",
                                lutBoundaryPrecheck.inputCount()
                            );
                            selectedObjectExtras.put(
                                "lut_boundary_precheck_rejection_reason",
                                lutBoundaryPrecheck.rejectionReason()
                            );
                            selectedObjectExtras.put(
                                "lut_boundary_planner_decision",
                                boundaryEvidence.get("boundary_planner_decision")
                            );
                            selectedObjectExtras.put(
                                "lut_boundary_input_count",
                                boundaryEvidence.get("boundary_input_count")
                            );
                            selectedObjectExtras.put("lut_placement_strategy", "sink_cluster_near_moved_groups_v1");
                            selectedObjectExtras.put("lut_selected_replica_count", targets.size());
                            selectedObjectExtras.put("lut_selected_moved_sink_count", lutPartition.replicaGroupPins.size());
                            selectedObjectExtras.put("rich_lut_certificate_required", true);
                            Map<String, Object> preApplyAdmission = new LinkedHashMap<>();
                            preApplyAdmission.put("stage", "pre_apply_admission");
                            preApplyAdmission.put("status", score.accepted() ? "planned" : "rejected");
                            preApplyAdmission.put(
                                "source_classification",
                                lutSourceClass.classification
                            );
                            preApplyAdmission.put(
                                "boundary_planner_decision",
                                boundaryEvidence.get("boundary_planner_decision")
                            );
                            preApplyAdmission.put(
                                "lut_boundary_precheck_status",
                                lutBoundaryPrecheck.status()
                            );
                            preApplyAdmission.put(
                                "lut_boundary_precheck_decision",
                                lutBoundaryPrecheck.decision()
                            );
                            preApplyAdmission.put("lut_score_components", score.components);
                            preApplyAdmission.put("rich_lut_certificate_required", true);
                            Map<String, Object> plannerMetadata = new LinkedHashMap<>();
                            plannerMetadata.put(
                                "lut_source_classification",
                                lutSourceClass.toMap()
                            );
                            plannerMetadata.put(
                                "lut_boundary_precheck",
                                lutBoundaryPrecheck.toMap()
                            );
                            plannerMetadata.put("lut_boundary_evidence", boundaryEvidence);
                            plannerMetadata.put("lut_boundary_evidence_by_replica", boundaryEvidenceByReplica);
                            plannerMetadata.put("lut_sink_partition_strategy", "shared_sink_partitioning_v1");
                            plannerMetadata.put("lut_selected_partition_key", lutPartition.partitionKey());
                            plannerMetadata.put("lut_pre_apply_admission", preApplyAdmission);
                            plannerMetadata.put("lut_candidate_score_components", score.components);
                            if (!score.accepted()) {
                                diagnostics.reject(
                                    score.rejectionReason,
                                    score.rejectionMessage,
                                    evidence,
                                    sourceNet,
                                    sourceCell,
                                    recovered,
                                    score.components
                                );
                                continue;
                            }
                            diagnostics.recordLutCandidateAccepted();
                            lutCandidates.add(new LutReplicationPlanCandidate(
                                sourceCell.getName(),
                                sourceNet.getName(),
                                evidence.sourcePinName,
                                lutPartition,
                                targets,
                                selectedObjectExtras,
                                List.of(
                                    "lut_cell_clone_candidate",
                                    "shared_sink_partitioning_v1",
                                    "sink_cluster_lut_placement_v1",
                                    "lut_pre_apply_admission_classified",
                                    "rich_lut_certificate_required",
                                    "rw_source_identity_revalidated"
                                ),
                                plannerMetadata,
                                score,
                                design,
                                sourceCell,
                                sourceNet,
                                actionParams,
                                recovered,
                                evidence.sinkPinName,
                                boundaryEvidenceByReplica
                            ));
                        }
                    }
                }
                }
            } finally {
                diagnostics.finishPlanningRootCost(rootCostSnapshot);
            }
        }
        diagnostics.recordFfCache(ffPlanningCache.toMap());
        List<ReplicationCandidateEnvelope> candidateEnvelopes = new ArrayList<>();
        candidateEnvelopes.addAll(FfDriverFanoutReplication.candidateEnvelopes(
            ffCandidates,
            diagnostics,
            (
                sourceCellName,
                sourceNetName,
                driverPin,
                selectedReplicaCount,
                ffPartition,
                placementTargets,
                selectedObjectExtras,
                reasonTags,
                plannerMetadata
            ) -> clusteredReplicationPlanJson(
                actionId,
                sourceIdentity,
                actionParams,
                FF_DRIVER_FANOUT_REPLICATION,
                "ff",
                sourceCellName,
                sourceNetName,
                driverPin,
                selectedReplicaCount,
                ffPartition,
                placementTargets,
                selectedObjectExtras,
                reasonTags,
                plannerMetadata
            )
        ));
        candidateEnvelopes.addAll(equivalentDriverCandidates);
        candidateEnvelopes.addAll(ShortConeReplicationPlanner.candidateEnvelopes(
            shortConeCandidates,
            shortConeSearchSummary(
                shortConeCandidates.size(),
                shortConeRejectedCandidateSummaries,
                diagnostics,
                actionParams
            ),
            (
                sourceCellName,
                sourceNetName,
                driverPin,
                selectedReplicaCount,
                shortConePartition,
                placementTargets,
                selectedObjectExtras,
                reasonTags,
                plannerMetadata
            ) -> clusteredReplicationPlanJson(
                actionId,
                sourceIdentity,
                actionParams,
                SHORT_CONE_REPLICATION,
                "short_cone",
                sourceCellName,
                sourceNetName,
                driverPin,
                selectedReplicaCount,
                shortConePartition,
                placementTargets,
                selectedObjectExtras,
                reasonTags,
                plannerMetadata
            )
        ));
        candidateEnvelopes.addAll(LutCellReplicationPlanner.candidateEnvelopes(
            lutCandidates,
            diagnostics.lutSearchSummary(lutCandidates.size(), lutCandidates.size()),
            (
                sourceCellName,
                sourceNetName,
                driverPin,
                selectedReplicaCount,
                lutPartition,
                placementTargets,
                selectedObjectExtras,
                reasonTags,
                plannerMetadata
            ) -> clusteredReplicationPlanJson(
                actionId,
                sourceIdentity,
                actionParams,
                LUT_CELL_REPLICATION,
                "lut",
                sourceCellName,
                sourceNetName,
                driverPin,
                selectedReplicaCount,
                lutPartition,
                placementTargets,
                selectedObjectExtras,
                reasonTags,
                plannerMetadata
            )
        ));
        attachEquivalentDriverIndexSummary(
            candidateEnvelopes,
            diagnostics.equivalentDriverIndexSummary()
        );
        attachPlanningRootSelectionSummary(
            candidateEnvelopes,
            diagnostics.planningRootSelectionSummary()
        );
        diagnostics.recordFinalCandidatePool(candidateEnvelopes);
        return ReplicationCandidateEnvelope.selectPlanJson(
            candidateEnvelopes,
            suppressedScopes,
            (candidate, scopeDigest) -> diagnostics.rejectSynthetic(
                "suppressed_replication_scope",
                "ranked replication scope was already attempted in this run: " + scopeDigest,
                candidate.sourceCellName,
                candidate.sourceNetName,
                Map.of("candidate_envelope", candidate.toEvidenceMap())
            ),
            (candidate, reason) -> diagnostics.rejectSynthetic(
                reason,
                equivalentDriverSandboxPruneMessage(reason),
                candidate.sourceCellName,
                candidate.sourceNetName,
                Map.of("candidate_envelope", candidate.toEvidenceMap())
            ),
            actionParams.clusteredSandboxEnabled
                ? ReplicationCandidateEnvelope.SandboxSelectionContext.enabled(
                    sourceIdentity.path,
                    actionParams.clusteredSandboxWorkerCount,
                    timingContext,
                    actionParams.clusteredSandboxProbeBudget
                )
                : ReplicationCandidateEnvelope.SandboxSelectionContext.disabled()
        );
    }

    private static String equivalentDriverSandboxPruneMessage(String reason) {
        if (ReplicationCandidateEnvelope.CLUSTERED_SANDBOX_ORIGINAL_NOOP_WINS.equals(reason)) {
            return "generic clustered sandbox completed route/timing measurement and the original no-op candidate won";
        }
        if (ReplicationCandidateEnvelope.CLUSTERED_SANDBOX_INFRASTRUCTURE_FAILURE.equals(reason)) {
            return "generic clustered sandbox failed due to infrastructure/code evidence, not a valid planner confidence rejection";
        }
        if (
            ReplicationCandidateEnvelope.CLUSTERED_SANDBOX_AFFECTED_PATH_TIMING_UNAVAILABLE.equals(
                reason
            )
        ) {
            return "generic clustered sandbox affected-path timing was inconclusive, so structural ranking selected the candidate";
        }
        if (
            ReplicationCandidateEnvelope.CLUSTERED_SANDBOX_AFFECTED_PATH_TIMING_TIE.equals(
                reason
            )
        ) {
            return "generic clustered sandbox affected-path timing tied no-op and edit, so structural ranking selected the candidate";
        }
        if (EQUIVALENT_DRIVER_CURRENT_WIRING_STRUCTURAL_BASELINE_WINS.equals(reason)) {
            return "equivalent-driver mutation did not beat the current-wiring no-op baseline under structural two-net ranking";
        }
        return "clustered replication candidate was rejected by structural planning or the generic sandbox final chooser";
    }

    private static Map<String, Object> plannerDiagnosticsPayload(
        PlannerDiagnostics diagnostics,
        ReplicationActionParams actionParams,
        Map<String, Object> placementBucketSummary,
        Map<String, Object> placementIndexCacheSummary,
        List<Map<String, Object>> shortConeRejectedSummaries
    ) {
        Map<String, Object> payload = new LinkedHashMap<>();
        if (diagnostics == null) {
            return payload;
        }
        payload.put("planning_root_selection", diagnostics.planningRootSelectionSummary());
        payload.put("planning_root_costs", diagnostics.planningRootCostSummaries());
        payload.put("candidate_object_pool_count", diagnostics.candidateObjectPoolCount);
        payload.put("candidate_summaries", diagnostics.candidateSummaries());
        payload.put("rejected_counts_by_reason", new LinkedHashMap<>(diagnostics.rejectedCounts));
        payload.put("equivalent_driver_index_summary", diagnostics.equivalentDriverIndexSummary());
        payload.put("sandbox_rejection_evidence", diagnostics.sandboxRejectionEvidence());
        payload.put("ff_search_summary", diagnostics.ffSearchSummary(0, 0));
        payload.put("lut_search_summary", diagnostics.lutSearchSummary(0, 0));
        payload.put(
            "short_cone_search_summary",
            shortConeSearchSummary(
                0,
                shortConeRejectedSummaries == null ? List.of() : shortConeRejectedSummaries,
                diagnostics,
                actionParams
            )
        );
        payload.put(
            "placement_bucket_summary",
            placementBucketSummary == null ? Map.of() : placementBucketSummary
        );
        payload.put(
            "placement_index_cache_summary",
            placementIndexCacheSummary == null ? Map.of() : placementIndexCacheSummary
        );
        payload.put(
            "rejected_candidate_summaries",
            sampleMaps(diagnostics.rejectedCandidateSummaries, PlannerDiagnostics.MAX_SUMMARIES)
        );
        return payload;
    }

    private static int collectEquivalentDriverCandidateEnvelopes(
        Design design,
        String actionId,
        CheckpointIdentityRequest sourceIdentity,
        ReplicationActionParams actionParams,
        EquivalentDriverIndexLazyCache equivalentDriverIndex,
        CriticalNetEvidence evidence,
        Net sourceNet,
        Cell sourceCell,
        RecoveredSinkSet recovered,
        PlannerDiagnostics diagnostics,
        List<ReplicationCandidateEnvelope> equivalentDriverCandidates,
        CriticalPathTouchIndex criticalPathTouchIndex,
        int remainingBudget
    ) {
        if (equivalentDriverIndex == null) {
            return remainingBudget;
        }
        if (remainingBudget <= 0) {
            equivalentDriverIndex.recordSkipIfNotBuilt("candidate_budget_exhausted");
            return remainingBudget;
        }
        int fullSinkProofCap = Math.max(1, actionParams.maxCandidateSinks)
            * Math.max(1, actionParams.maxSinkGroups);
        Map<String, Object> capEvidence = Map.of(
            "max_candidate_sinks",
            actionParams.maxCandidateSinks,
            "max_sink_groups",
            actionParams.maxSinkGroups,
            "full_sink_proof_cap",
            fullSinkProofCap,
            "logical_sink_count",
            recovered.logicalPins.size(),
            "equivalent_driver_partition_cap_reason",
            "equivalent_driver_sink_proof_exceeds_runtime_cap",
            "equivalent_driver_candidate_cap_status",
            "full_sink_proof_cap_exceeded"
        );
        if (recovered.logicalPins.size() > fullSinkProofCap) {
            diagnostics.reject(
                "equivalent_driver_sink_proof_exceeds_runtime_cap",
                "equivalent-driver source net sink count exceeds bounded full-sink proof cap: logical_sinks="
                    + recovered.logicalPins.size()
                    + " full_sink_proof_cap="
                    + fullSinkProofCap,
                evidence,
                sourceNet,
                sourceCell,
                recovered,
                capEvidence
            );
            equivalentDriverIndex.recordSkipIfNotBuilt(
                "equivalent_driver_sink_proof_exceeds_runtime_cap"
            );
            return remainingBudget;
        }
        EquivalentDriverIndex resolvedEquivalentDriverIndex = equivalentDriverIndex.get();
        if (resolvedEquivalentDriverIndex == null) {
            return remainingBudget;
        }
        List<EquivalentDriverCandidate> alternatives = resolvedEquivalentDriverIndex.candidatesFor(
            design,
            sourceCell,
            sourceNet,
            Math.max(1, actionParams.maxCandidateObjects)
        );
        equivalentDriverIndex.recordConnectivitySummary();
        if (alternatives.isEmpty()) {
            return remainingBudget;
        }
        List<SinkPartitionPlan> partitions = SinkPartitionPlan.candidatePartitions(
            recovered,
            evidence.sinkPinName,
            actionParams.clusterPolicy,
            1,
            Math.max(1, actionParams.maxSinkGroups),
            sourceCell
        );
        if (partitions.isEmpty()) {
            diagnostics.reject(
                "equivalent_driver_no_sink_partition",
                "equivalent-driver source has no valid sink partition",
                evidence,
                sourceNet,
                sourceCell,
                recovered,
                capEvidence
            );
            return remainingBudget;
        }
        List<EquivalentDriverPlanCandidate> planCandidates = new ArrayList<>();
        for (EquivalentDriverCandidate alternative : alternatives) {
            for (SinkPartitionPlan candidatePartition : partitions) {
                String atomicError = candidatePartition.atomicPartitionError();
                if (atomicError != null) {
                    diagnostics.reject(
                        "pre_apply_shared_site_wire_partition_split",
                        atomicError,
                        evidence,
                        sourceNet,
                        sourceCell,
                        recovered,
                        Map.of(
                            "replication_type",
                            EQUIVALENT_DRIVER_REWIRE,
                            "atomic_sink_groups",
                            recovered.atomicSinkGroups,
                            "equivalent_driver_partition_cap_reason",
                            "pre_apply_shared_site_wire_partition_split",
                            "equivalent_driver_shared_site_wire_split_status",
                            "split_rejected",
                            "equivalent_driver_candidate_cap_status",
                            "partition_rejected",
                            "equivalent_driver_pre_sandbox_evidence",
                            equivalentDriverPreSandboxEvidence(
                                design,
                                sourceNet,
                                sourceCell,
                                recovered,
                                alternative,
                                candidatePartition,
                                null,
                                actionParams,
                                "pre_apply_shared_site_wire_partition_split",
                                "split_rejected",
                                criticalPathTouchIndex
                            )
                        )
                    );
                    continue;
                }
                if (candidatePartition.maxReplicaGroupSize() > actionParams.maxCandidateSinks) {
                    diagnostics.reject(
                        "equivalent_driver_moved_group_exceeds_max_candidate_sinks",
                        "equivalent-driver moved sink group exceeds max_candidate_sinks: moved_group_sinks="
                            + candidatePartition.maxReplicaGroupSize()
                            + " max_candidate_sinks="
                            + actionParams.maxCandidateSinks,
                        evidence,
                        sourceNet,
                        sourceCell,
                        recovered,
                        Map.of(
                            "replication_type",
                            EQUIVALENT_DRIVER_REWIRE,
                            "moved_group_sink_count",
                            candidatePartition.maxReplicaGroupSize(),
                            "max_candidate_sinks",
                            actionParams.maxCandidateSinks,
                            "partition_key",
                            candidatePartition.partitionKey(),
                            "equivalent_driver_partition_cap_reason",
                            "equivalent_driver_moved_group_exceeds_max_candidate_sinks",
                            "equivalent_driver_candidate_cap_status",
                            "max_candidate_sinks_exceeded",
                            "equivalent_driver_pre_sandbox_evidence",
                            equivalentDriverPreSandboxEvidence(
                                design,
                                sourceNet,
                                sourceCell,
                                recovered,
                                alternative,
                                candidatePartition,
                                null,
                                actionParams,
                                "equivalent_driver_moved_group_exceeds_max_candidate_sinks",
                                "not_split",
                                criticalPathTouchIndex
                            )
                        )
                    );
                    continue;
                }
                EquivalentDriverScore score = EquivalentDriverRewire.scoreCandidate(
                    sourceCell,
                    sourceNet,
                    recovered,
                    evidence.sinkPinName,
                    alternative,
                    candidatePartition,
                    actionParams.maxChangedNets
                );
                planCandidates.add(
                    new EquivalentDriverPlanCandidate(
                        alternative,
                        candidatePartition,
                        score,
                        equivalentDriverPreSandboxEvidence(
                            design,
                            sourceNet,
                            sourceCell,
                            recovered,
                            alternative,
                            candidatePartition,
                            score,
                            actionParams,
                            "",
                            "not_split",
                            criticalPathTouchIndex
                        )
                    )
                );
            }
        }
        if (planCandidates.isEmpty()) {
            diagnostics.reject(
                "equivalent_driver_no_cap_safe_partition",
                "equivalent-driver alternatives exist, but no sink partition fits planner/apply caps",
                evidence,
                sourceNet,
                sourceCell,
                recovered,
                capEvidence
            );
            return remainingBudget;
        }
        planCandidates.add(EquivalentDriverPlanCandidate.currentWiringBaseline(
            sourceNet,
            sourceCell,
            recovered,
            actionParams,
            criticalPathTouchIndex
        ));
        planCandidates.sort(EquivalentDriverPlanCandidate::compareRanked);
        for (int index = 0; index < planCandidates.size(); index++) {
            planCandidates.get(index).putStructuralRankEvidence(index + 1, planCandidates.size());
        }
        annotateEquivalentDriverPreSandboxRanks(planCandidates);
        EquivalentDriverPlanCandidate bestCandidate = planCandidates.get(0);
        if (bestCandidate.currentWiringBaseline) {
            Map<String, Object> baselineEvidence = new LinkedHashMap<>(bestCandidate.preSandboxEvidence);
            baselineEvidence.put("equivalent_driver_current_wiring_candidate_won", true);
            baselineEvidence.put(
                "equivalent_driver_current_wiring_candidate_decision",
                "current_wiring_baseline_wins"
            );
            diagnostics.reject(
                EQUIVALENT_DRIVER_CURRENT_WIRING_STRUCTURAL_BASELINE_WINS,
                "equivalent-driver current wiring structural baseline ranked above all mutation candidates; equivalent-driver contributes no candidate for this planning pass",
                evidence,
                sourceNet,
                sourceCell,
                recovered,
                Map.of(
                    "replication_type",
                    EQUIVALENT_DRIVER_REWIRE,
                    "equivalent_driver_current_wiring_candidate", baselineEvidence,
                    "equivalent_driver_no_mutation_candidate_emitted", true
                )
            );
            return remainingBudget;
        }
        int emissionBudget = equivalentDriverEmissionBudget(actionParams, remainingBudget);
        int remaining = emissionBudget;
        for (EquivalentDriverPlanCandidate candidate : planCandidates) {
            if (candidate.currentWiringBaseline) {
                continue;
            }
            if (remaining <= 0) {
                break;
            }
            EquivalentDriverCandidate alternative = candidate.alternative;
            Map<String, Object> selectedObjectExtras = Map.of(
                "alternative_driver",
                alternative.alternativeCell.getName(),
                "alternative_net",
                alternative.alternativeNet.getName(),
                "alternative_driver_pin",
                alternative.driverPin
            );
            List<String> reasonTags = new ArrayList<>(List.of(
                "equivalent_driver_structural_match",
                "equivalent_driver_cap_safe_partition",
                "rw_source_identity_revalidated"
            ));
            if (candidate.score.criticalSinkMoved) {
                reasonTags.add("critical_timing_sink_moved_to_alternative");
            }
            diagnostics.recordEquivalentDriverCandidateAccepted();
            equivalentDriverCandidates.add(equivalentDriverEnvelope(
                actionId,
                sourceIdentity,
                actionParams,
                sourceCell.getName(),
                sourceNet.getName(),
                evidence.sourcePinName,
                candidate.partition,
                selectedObjectExtras,
                reasonTags,
                candidate.score,
                design,
                sourceCell,
                sourceNet,
                evidence,
                recovered,
                candidate.alternative,
                candidate.preSandboxEvidence
            ));
            remaining--;
        }
        return Math.max(0, remainingBudget - (emissionBudget - remaining));
    }

    private static void attachEquivalentDriverIndexSummary(
        List<ReplicationCandidateEnvelope> candidateEnvelopes,
        Map<String, Object> indexSummary
    ) {
        if (candidateEnvelopes == null || indexSummary == null || indexSummary.isEmpty()) {
            return;
        }
        for (ReplicationCandidateEnvelope envelope : candidateEnvelopes) {
            if (envelope == null || envelope.tacticScoreComponents == null) {
                continue;
            }
            putEquivalentDriverIndexSummaryFields(
                envelope.tacticScoreComponents,
                indexSummary
            );
        }
    }

    private static void attachPlanningRootSelectionSummary(
        List<ReplicationCandidateEnvelope> candidateEnvelopes,
        Map<String, Object> planningRootSelectionSummary
    ) {
        if (
            candidateEnvelopes == null
                || planningRootSelectionSummary == null
                || planningRootSelectionSummary.isEmpty()
        ) {
            return;
        }
        for (ReplicationCandidateEnvelope envelope : candidateEnvelopes) {
            if (envelope == null || envelope.tacticScoreComponents == null) {
                continue;
            }
            envelope.tacticScoreComponents.put(
                "planning_root_selection",
                new LinkedHashMap<>(planningRootSelectionSummary)
            );
        }
    }

    private static void putEquivalentDriverIndexSummaryFields(
        Map<String, Object> target,
        Map<String, Object> indexSummary
    ) {
        if (target == null || indexSummary == null) {
            return;
        }
        target.put("equivalent_driver_index_summary", new LinkedHashMap<>(indexSummary));
        for (String key : List.of(
            "equivalent_driver_index_policy",
            "equivalent_driver_index_build_deferred",
            "equivalent_driver_index_build_called",
            "equivalent_driver_index_build_ms",
            "equivalent_driver_index_candidate_key_count",
            "equivalent_driver_index_skip_reason",
            "logical_connectivity_cache_policy",
            "logical_connectivity_cache_hits",
            "logical_connectivity_cache_misses",
            "equivalent_driver_structural_key_cache_policy",
            "equivalent_driver_structural_key_cache_hits",
            "equivalent_driver_structural_key_cache_misses"
        )) {
            if (indexSummary.containsKey(key)) {
                target.put(key, indexSummary.get(key));
            }
        }
    }

    private static final class EquivalentDriverIndexLazyCache {
        private static final String POLICY =
            "lazy_on_first_structurally_eligible_lut_source_v1";

        private final Design design;
        private final LogicalNetIndex logicalNetIndex;
        private final boolean enabled;
        private final PlannerDiagnostics diagnostics;
        private EquivalentDriverIndex index;
        private boolean buildCalled = false;
        private long buildNanos = 0L;
        private int candidateKeyCount = 0;
        private String skipReason;

        private EquivalentDriverIndexLazyCache(
            Design design,
            LogicalNetIndex logicalNetIndex,
            boolean enabled,
            PlannerDiagnostics diagnostics
        ) {
            this.design = design;
            this.logicalNetIndex = logicalNetIndex;
            this.enabled = enabled;
            this.diagnostics = diagnostics;
            this.skipReason = enabled
                ? "no_equivalent_driver_eligible_source_reached_collection"
                : "equivalent_driver_tactic_disabled";
            if (diagnostics != null) {
                diagnostics.recordEquivalentDriverIndexPolicy(POLICY, enabled, skipReason);
                diagnostics.recordEquivalentDriverLogicalConnectivity(
                    logicalNetIndex == null ? Map.of() : logicalNetIndex.logicalConnectivityCacheSummary()
                );
            }
        }

        private EquivalentDriverIndex get() {
            if (!enabled) {
                recordSkipIfNotBuilt("equivalent_driver_tactic_disabled");
                return null;
            }
            if (buildCalled) {
                return index;
            }
            long startedNanos = System.nanoTime();
            index = EquivalentDriverRewire.buildEquivalentDriverIndex(design, logicalNetIndex);
            buildNanos = Math.max(0L, System.nanoTime() - startedNanos);
            candidateKeyCount = index == null ? 0 : index.candidateKeyCount();
            buildCalled = true;
            skipReason = "";
            if (diagnostics != null) {
                diagnostics.recordEquivalentDriverIndexBuild(
                    buildNanos,
                    candidateKeyCount,
                    index == null ? Map.of() : index.logicalConnectivityCacheSummary()
                );
            }
            return index;
        }

        private void recordSkipIfNotBuilt(String reason) {
            if (buildCalled) {
                return;
            }
            skipReason = reason == null || reason.isEmpty() ? skipReason : reason;
            if (diagnostics != null) {
                diagnostics.recordEquivalentDriverIndexSkip(skipReason);
            }
        }

        private void recordConnectivitySummary() {
            if (diagnostics == null || index == null) {
                return;
            }
            diagnostics.recordEquivalentDriverLogicalConnectivity(
                index.logicalConnectivityCacheSummary()
            );
        }
    }

    private static int equivalentDriverEmissionBudget(
        ReplicationActionParams actionParams,
        int remainingBudget
    ) {
        return Math.max(0, remainingBudget);
    }

    private static Map<String, Object> equivalentDriverPreSandboxEvidence(
        Design design,
        Net sourceNet,
        Cell sourceCell,
        RecoveredSinkSet recovered,
        EquivalentDriverCandidate alternative,
        SinkPartitionPlan partition,
        EquivalentDriverScore score,
        ReplicationActionParams actionParams,
        String partitionCapReason,
        String sharedSiteWireSplitStatus,
        CriticalPathTouchIndex criticalPathTouchIndex
    ) {
        Map<String, Object> evidence = new LinkedHashMap<>();
        Net selectedNet = alternative == null ? null : alternative.alternativeNet;
        Cell alternativeCell = alternative == null ? null : alternative.alternativeCell;
        Map<String, Object> structuralProof = EquivalentDriverRewire.equivalentStructuralProof(
            design,
            sourceCell,
            alternativeCell
        );
        String alternativeSafetyError =
            EquivalentDriverRewire.equivalentAlternativeNetSafetyError(sourceNet, selectedNet);
        boolean structuralProofComplete = !structuralProof.isEmpty();
        boolean affectedNetValid = sourceNet != null && sourceNet.getSource() != null;
        boolean selectedNetValid =
            selectedNet != null && selectedNet.getSource() != null && alternativeSafetyError == null;
        boolean partitionComplete =
            partition != null && partition.atomicPartitionError() == null && !partition.replicaGroupPins.isEmpty();
        String routeStatus = equivalentDriverRouteStatus(selectedNet);
        String safePartitionCapReason =
            partitionCapReason == null ? "" : partitionCapReason;
        String safeSplitStatus = sharedSiteWireSplitStatus == null || sharedSiteWireSplitStatus.isEmpty()
            ? "not_split"
            : sharedSiteWireSplitStatus;
        boolean capSafe =
            safePartitionCapReason.isEmpty()
                && partition != null
                && (
                    actionParams == null
                        || partition.maxReplicaGroupSize() <= actionParams.maxCandidateSinks
                );
        int confidenceRank = equivalentDriverPreSandboxConfidenceRank(
            structuralProofComplete,
            affectedNetValid,
            selectedNetValid,
            partitionComplete,
            capSafe
        );
        String confidenceBucket =
            equivalentDriverPreSandboxConfidenceBucket(confidenceRank);
        Double expectedWorstMovedSinkDelta = numberOrNull(
            score == null ? null : score.components.get("equivalent_driver_expected_worst_moved_sink_delta")
        );
        Double expectedAverageMovedSinkDelta = numberOrNull(
            score == null ? null : score.components.get("equivalent_driver_expected_average_moved_sink_delta")
        );
        Double worstRetainedSinkRisk = numberOrNull(
            score == null ? null : score.components.get("equivalent_driver_worst_retained_sink_risk")
        );
        Map<String, Object> destinationVictimEvidence =
            equivalentDriverDestinationVictimEvidence(
                sourceNet,
                selectedNet,
                recovered,
                partition,
                criticalPathTouchIndex,
                routeStatus
        );
        evidence.put("evidence_schema", "equivalent_driver_pre_sandbox_evidence_v1");
        evidence.put(
            "equivalent_driver_partitioner_policy",
            "source_global_sink_partitions_ranked_across_destinations_v1"
        );
        evidence.put(
            "sandbox_family_key",
            "ed|"
                + (sourceNet == null ? "" : sourceNet.getName())
                + "|"
                + (selectedNet == null ? "" : selectedNet.getName())
        );
        evidence.put(
            "equivalent_driver_destination_family_key",
            (sourceNet == null ? "" : sourceNet.getName())
                + "|"
                + (selectedNet == null ? "" : selectedNet.getName())
        );
        evidence.put("not_signoff_truth", true);
        evidence.put(
            "equivalent_driver_sandbox_policy",
            "fixed_one_top_ranked_equivalent_driver_candidate_v1"
        );
        evidence.put("source_net", sourceNet == null ? "" : sourceNet.getName());
        evidence.put("alternative_net", selectedNet == null ? "" : selectedNet.getName());
        evidence.put("selected_net", selectedNet == null ? "" : selectedNet.getName());
        evidence.put("alternative_driver_cell", alternativeCell == null ? "" : alternativeCell.getName());
        evidence.put("alternative_driver_pin", alternative == null ? "" : alternative.driverPin);
        evidence.put("selected_net_route_status", routeStatus);
        evidence.put("selected_net_has_source", selectedNet != null && selectedNet.getSource() != null);
        evidence.put("selected_net_source_count", equivalentDriverSourceCount(selectedNet));
        evidence.put("selected_net_sink_count", equivalentDriverSinkCount(selectedNet));
        evidence.put("selected_net_pip_count", equivalentDriverPipCount(selectedNet));
        evidence.put(
            "selected_net_existing_sink_count",
            equivalentDriverSinkCount(selectedNet)
        );
        evidence.put(
            "selected_net_existing_pip_count",
            equivalentDriverPipCount(selectedNet)
        );
        evidence.put(
            "selected_net_post_move_sink_count",
            equivalentDriverSinkCount(selectedNet)
                + (partition == null ? 0 : partition.replicaGroupPins.size())
        );
        evidence.put(
            "selected_net_critical_path_touch_count",
            destinationVictimEvidence.getOrDefault("destination_net_critical_path_touch_count", 0)
        );
        evidence.put(
            "selected_net_route_footprint_span",
            destinationVictimEvidence.getOrDefault("destination_route_footprint_span", 0.0)
        );
        evidence.put(
            "selected_net_post_move_route_footprint_span",
            destinationVictimEvidence.getOrDefault("destination_post_move_route_footprint_span", 0.0)
        );
        evidence.put(
            "selected_net_route_footprint_growth",
            destinationVictimEvidence.getOrDefault("destination_route_footprint_growth", 0.0)
        );
        evidence.put(
            "moved_sink_outside_selected_net_footprint_count",
            destinationVictimEvidence.getOrDefault("moved_sink_outside_destination_footprint_count", 0)
        );
        evidence.put("affected_net_present", sourceNet != null);
        evidence.put("affected_net_source_count", equivalentDriverSourceCount(sourceNet));
        evidence.put("affected_net_sink_count", equivalentDriverSinkCount(sourceNet));
        evidence.put("affected_net_pip_count", equivalentDriverPipCount(sourceNet));
        evidence.put(
            "affected_net_critical_path_touch_count",
            destinationVictimEvidence.getOrDefault("source_net_critical_path_touch_count", 0)
        );
        evidence.put(
            "affected_net_route_footprint_span",
            destinationVictimEvidence.getOrDefault("source_route_footprint_span", 0.0)
        );
        evidence.put(
            "affected_net_post_move_route_footprint_span",
            destinationVictimEvidence.getOrDefault("source_post_move_route_footprint_span", 0.0)
        );
        evidence.put(
            "affected_net_route_footprint_drop",
            destinationVictimEvidence.getOrDefault("source_route_footprint_drop", 0.0)
        );
        evidence.put("moved_sink_count", partition == null ? 0 : partition.replicaGroupPins.size());
        evidence.put("retained_sink_count", partition == null ? 0 : partition.originalSinkPins.size());
        evidence.put(
            "moved_sink_critical_path_touch_count",
            destinationVictimEvidence.getOrDefault("moved_sink_critical_path_touch_count", 0)
        );
        evidence.put(
            "retained_sink_critical_path_touch_count",
            destinationVictimEvidence.getOrDefault("retained_sink_critical_path_touch_count", 0)
        );
        evidence.put("sink_partition_proof_status", partitionComplete ? "complete" : "incomplete");
        evidence.put("equivalent_driver_proof_source", structuralProofComplete
            ? "same_lut_init_and_inputs_v1"
            : "incomplete");
        evidence.put("equivalence_relation_type", structuralProofComplete
            ? "structural_lut_equivalence"
            : "unknown");
        evidence.put("equivalence_proof_complete", structuralProofComplete);
        evidence.put("equivalence_proof_incomplete", !structuralProofComplete);
        evidence.put("equivalent_driver_alternative_safety_error", alternativeSafetyError == null
            ? ""
            : alternativeSafetyError);
        evidence.put("expected_worst_moved_sink_delta", expectedWorstMovedSinkDelta);
        evidence.put("expected_average_moved_sink_delta", expectedAverageMovedSinkDelta);
        evidence.put("worst_retained_sink_risk", worstRetainedSinkRisk);
        evidence.put("expected_moved_sink_delta_source", expectedWorstMovedSinkDelta == null
            ? "unavailable_before_timing_model"
            : "pre_apply_timing_model");
        evidence.put("partition_cap_reason", safePartitionCapReason);
        evidence.put("shared_site_wire_split_status", safeSplitStatus);
        evidence.put("candidate_cap_status", capSafe ? "within_caps" : "rejected_or_incomplete_cap_proof");
        evidence.put("pre_sandbox_confidence_bucket", confidenceBucket);
        evidence.put("pre_sandbox_confidence_rank", confidenceRank);
        evidence.put("proof_completeness_used_for_rank", false);
        evidence.put("pre_sandbox_planner_score_diagnostic", score == null ? 0.0 : score.plannerScore);
        evidence.put("current_wiring_candidate_present", true);
        evidence.put("current_wiring_candidate_rank_score", 0.0);
        evidence.put("current_wiring_candidate_is_mutation", false);
        evidence.put("current_wiring_candidate_role", "equivalent_driver_abstain_baseline");
        evidence.put("current_wiring_candidate_won", false);
        evidence.put("current_wiring_candidate_decision", "real_candidate_beats_current_wiring_baseline");
        evidence.put(
            "destination_victim_regression_status",
            "unavailable_pre_apply_no_mutated_route_tree"
        );
        evidence.put(
            "destination_victim_evidence_role",
            "current_dcp_victim_risk_ordering_not_signoff"
        );
        evidence.put("destination_victim_evidence", destinationVictimEvidence);
        Map<String, Object> destinationBurden = new LinkedHashMap<>();
        destinationBurden.put("existing_sink_count", equivalentDriverSinkCount(selectedNet));
        destinationBurden.put(
            "post_move_sink_count",
            equivalentDriverSinkCount(selectedNet)
                + (partition == null ? 0 : partition.replicaGroupPins.size())
        );
        destinationBurden.put("route_pip_count", equivalentDriverPipCount(selectedNet));
        destinationBurden.put("route_status", routeStatus);
        destinationBurden.put(
            "critical_path_touch_count",
            destinationVictimEvidence.getOrDefault("destination_net_critical_path_touch_count", 0)
        );
        destinationBurden.put(
            "route_footprint_growth",
            destinationVictimEvidence.getOrDefault("destination_route_footprint_growth", 0.0)
        );
        destinationBurden.put(
            "moved_sink_outside_footprint_count",
            destinationVictimEvidence.getOrDefault("moved_sink_outside_destination_footprint_count", 0)
        );
        destinationBurden.put(
            "ordering_policy",
            "lexicographic_measured_destination_victim_risk_v2"
        );
        evidence.put("destination_burden_ordering_evidence", destinationBurden);
        Map<String, Object> rankComponents = new LinkedHashMap<>();
        rankComponents.put(
            "ordering_policy",
            "structural_two_net_source_relief_vs_destination_burden_v1"
        );
        rankComponents.put("confidence_bucket", confidenceBucket);
        rankComponents.put("confidence_rank", confidenceRank);
        rankComponents.put("proof_completeness_used_for_rank", false);
        rankComponents.put("structural_proof_complete", structuralProofComplete);
        rankComponents.put("affected_net_valid", affectedNetValid);
        rankComponents.put("selected_net_valid", selectedNetValid);
        rankComponents.put("selected_net_route_status", routeStatus);
        rankComponents.put("sink_partition_proof_status", partitionComplete ? "complete" : "incomplete");
        rankComponents.put("candidate_cap_status", capSafe ? "within_caps" : "rejected_or_incomplete_cap_proof");
        rankComponents.put("expected_worst_moved_sink_delta", expectedWorstMovedSinkDelta);
        rankComponents.put("expected_average_moved_sink_delta", expectedAverageMovedSinkDelta);
        rankComponents.put("worst_retained_sink_risk", worstRetainedSinkRisk);
        rankComponents.put("selected_net_existing_sink_count", equivalentDriverSinkCount(selectedNet));
        rankComponents.put(
            "selected_net_post_move_sink_count",
            equivalentDriverSinkCount(selectedNet)
                + (partition == null ? 0 : partition.replicaGroupPins.size())
        );
        rankComponents.put("selected_net_pip_count", equivalentDriverPipCount(selectedNet));
        rankComponents.put(
            "selected_net_critical_path_touch_count",
            destinationVictimEvidence.getOrDefault("destination_net_critical_path_touch_count", 0)
        );
        rankComponents.put(
            "selected_net_route_footprint_growth",
            destinationVictimEvidence.getOrDefault("destination_route_footprint_growth", 0.0)
        );
        rankComponents.put(
            "moved_sink_outside_selected_net_footprint_count",
            destinationVictimEvidence.getOrDefault("moved_sink_outside_destination_footprint_count", 0)
        );
        rankComponents.put(
            "destination_victim_evidence_policy",
            destinationVictimEvidence.getOrDefault("ordering_policy", "")
        );
        rankComponents.put("current_wiring_candidate_present", true);
        rankComponents.put("current_wiring_candidate_rank_score", 0.0);
        rankComponents.put("planner_score_diagnostic_not_rank_truth", score == null ? 0.0 : score.plannerScore);
        rankComponents.put("no_extra_sandbox_runs", true);
        rankComponents.put("not_signoff_truth", true);
        evidence.put("structural_rank_components", rankComponents);
        return evidence;
    }

    private static Map<String, Object> equivalentDriverDestinationVictimEvidence(
        Net sourceNet,
        Net selectedNet,
        RecoveredSinkSet recovered,
        SinkPartitionPlan partition,
        CriticalPathTouchIndex criticalPathTouchIndex,
        String routeStatus
    ) {
        SiteFootprint sourceFootprint = SiteFootprint.fromNet(sourceNet);
        SiteFootprint destinationFootprint = SiteFootprint.fromNet(selectedNet);
        SiteFootprint movedFootprint = SiteFootprint.fromSinkPins(
            partition == null ? List.of() : partition.replicaGroupPins,
            recovered == null ? Map.of() : recovered.sinkSiteEvidence
        );
        SiteFootprint retainedFootprint = SiteFootprint.fromSinkPins(
            partition == null ? List.of() : partition.originalSinkPins,
            recovered == null ? Map.of() : recovered.sinkSiteEvidence
        );
        SiteFootprint postMoveSourceFootprint =
            SiteFootprint.fromSourcePin(sourceNet).union(retainedFootprint);
        SiteFootprint postMoveDestinationFootprint =
            destinationFootprint.union(movedFootprint);
        int movedSinkCount = partition == null ? 0 : partition.replicaGroupPins.size();
        int outsideCount = destinationFootprint.outsideCount(
            partition == null ? List.of() : partition.replicaGroupPins,
            recovered == null ? Map.of() : recovered.sinkSiteEvidence
        );
        Map<String, Object> evidence = new LinkedHashMap<>();
        evidence.put("evidence_schema", "equivalent_driver_destination_victim_evidence_v1");
        evidence.put("not_signoff_truth", true);
        evidence.put(
            "ordering_policy",
            "measured_current_dcp_destination_victim_risk_v1"
        );
        evidence.put(
            "evidence_role",
            "rank_support_only_no_post_route_or_vivado_claim"
        );
        evidence.put(
            "source_net",
            sourceNet == null ? "" : sourceNet.getName()
        );
        evidence.put(
            "destination_net",
            selectedNet == null ? "" : selectedNet.getName()
        );
        evidence.put("destination_route_status", routeStatus == null ? "" : routeStatus);
        evidence.put("source_net_sink_count", equivalentDriverSinkCount(sourceNet));
        evidence.put("destination_existing_sink_count", equivalentDriverSinkCount(selectedNet));
        evidence.put("destination_post_move_sink_count",
            equivalentDriverSinkCount(selectedNet) + movedSinkCount);
        evidence.put("destination_existing_pip_count", equivalentDriverPipCount(selectedNet));
        evidence.put("source_route_pip_count", equivalentDriverPipCount(sourceNet));
        evidence.put("source_route_footprint_span", sourceFootprint.span());
        evidence.put("source_post_move_route_footprint_span", postMoveSourceFootprint.span());
        evidence.put(
            "source_route_footprint_drop",
            roundedSignedMetric(Math.max(0.0, sourceFootprint.span() - postMoveSourceFootprint.span()))
        );
        evidence.put("destination_route_footprint_span", destinationFootprint.span());
        evidence.put("moved_sink_footprint_span", movedFootprint.span());
        evidence.put("destination_post_move_route_footprint_span",
            postMoveDestinationFootprint.span());
        evidence.put(
            "destination_route_footprint_growth",
            roundedSignedMetric(
                postMoveDestinationFootprint.span() - destinationFootprint.span()
            )
        );
        evidence.put("destination_route_footprint_point_count", destinationFootprint.pointCount);
        evidence.put("moved_sink_footprint_point_count", movedFootprint.pointCount);
        evidence.put("moved_sink_outside_destination_footprint_count", outsideCount);
        evidence.put(
            "moved_sink_outside_destination_footprint_fraction",
            movedSinkCount <= 0
                ? 0.0
                : roundedSignedMetric(outsideCount / (double) movedSinkCount)
        );
        evidence.put(
            "critical_path_touch_evidence_status",
            criticalPathTouchIndex == null || criticalPathTouchIndex.isEmpty()
                ? "unavailable"
                : "available"
        );
        evidence.put(
            "source_net_critical_path_touch_count",
            criticalPathTouchIndex == null ? 0 : criticalPathTouchIndex.netTouchCount(sourceNet)
        );
        evidence.put(
            "destination_net_critical_path_touch_count",
            criticalPathTouchIndex == null ? 0 : criticalPathTouchIndex.netTouchCount(selectedNet)
        );
        evidence.put(
            "moved_sink_critical_path_touch_count",
            criticalPathTouchIndex == null
                ? 0
                : criticalPathTouchIndex.sinkPinTouchCount(
                    partition == null ? List.of() : partition.replicaGroupPins
                )
        );
        evidence.put(
            "retained_sink_critical_path_touch_count",
            criticalPathTouchIndex == null
                ? 0
                : criticalPathTouchIndex.sinkPinTouchCount(
                    partition == null ? List.of() : partition.originalSinkPins
                )
        );
        evidence.put(
            "destination_current_critical_path_risk_status",
            criticalPathTouchIndex != null && criticalPathTouchIndex.netTouchCount(selectedNet) > 0
                ? "destination_net_already_on_reported_critical_path"
                : "no_reported_destination_net_touch"
        );
        evidence.put(
            "post_repair_critical_path_status",
            "not_routed_current_critical_path_touch_proxy_only"
        );
        evidence.put(
            "destination_congestion_proxy_status",
            "current_route_footprint_and_pip_count_only"
        );
        return evidence;
    }

    private static int equivalentDriverPreSandboxConfidenceRank(
        boolean structuralProofComplete,
        boolean affectedNetValid,
        boolean selectedNetValid,
        boolean partitionComplete,
        boolean capSafe
    ) {
        if (
            structuralProofComplete
                && affectedNetValid
                && selectedNetValid
                && partitionComplete
                && capSafe
        ) {
            return 3;
        }
        if (structuralProofComplete && affectedNetValid && selectedNetValid && partitionComplete) {
            return 2;
        }
        if (structuralProofComplete && (affectedNetValid || selectedNetValid)) {
            return 1;
        }
        return 0;
    }

    private static String equivalentDriverPreSandboxConfidenceBucket(int confidenceRank) {
        return switch (confidenceRank) {
            case 3 -> "complete";
            case 2 -> "complete_but_cap_or_partition_risk";
            case 1 -> "partial_net_or_partition_evidence";
            default -> "incomplete";
        };
    }

    private static String equivalentDriverRouteStatus(Net net) {
        if (net == null) {
            return "missing";
        }
        if (net.getSource() == null) {
            return "source_missing";
        }
        if (equivalentDriverPipCount(net) > 0) {
            return "routed_has_pips";
        }
        if (equivalentDriverSinkCount(net) == 0) {
            return "source_only_no_sinks";
        }
        return "no_pips_site_local_or_unrouted_unknown";
    }

    private static int equivalentDriverSourceCount(Net net) {
        return net == null || net.getSource() == null ? 0 : 1;
    }

    private static int equivalentDriverSinkCount(Net net) {
        return net == null || net.getSinkPins() == null ? 0 : net.getSinkPins().size();
    }

    private static int equivalentDriverPipCount(Net net) {
        return net == null || net.getPIPs() == null ? 0 : net.getPIPs().size();
    }

    private static void copyEquivalentDriverPreSandboxEvidenceFields(
        Map<String, Object> components,
        Map<String, Object> evidence
    ) {
        if (components == null || evidence == null) {
            return;
        }
        String[][] fieldMappings = {
            {"sandbox_family_key", "sandbox_family_key"},
            {"equivalent_driver_destination_family_key", "equivalent_driver_destination_family_key"},
            {"alternative_net", "alternative_net"},
            {"selected_net", "selected_net"},
            {"source_net", "equivalent_driver_source_net"},
            {"alternative_net", "equivalent_driver_alternative_net"},
            {"selected_net", "equivalent_driver_selected_net"},
            {"selected_net_route_status", "equivalent_driver_selected_net_route_status"},
            {"selected_net_has_source", "equivalent_driver_selected_net_has_source"},
            {"selected_net_source_count", "equivalent_driver_selected_net_source_count"},
            {"selected_net_sink_count", "equivalent_driver_selected_net_sink_count"},
            {"selected_net_pip_count", "equivalent_driver_selected_net_pip_count"},
            {"selected_net_existing_sink_count", "equivalent_driver_selected_net_existing_sink_count"},
            {"selected_net_existing_pip_count", "equivalent_driver_selected_net_existing_pip_count"},
            {"selected_net_post_move_sink_count", "equivalent_driver_selected_net_post_move_sink_count"},
            {"selected_net_critical_path_touch_count", "equivalent_driver_selected_net_critical_path_touch_count"},
            {"selected_net_route_footprint_span", "equivalent_driver_selected_net_route_footprint_span"},
            {"selected_net_post_move_route_footprint_span", "equivalent_driver_selected_net_post_move_route_footprint_span"},
            {"selected_net_route_footprint_growth", "equivalent_driver_selected_net_route_footprint_growth"},
            {"moved_sink_outside_selected_net_footprint_count", "equivalent_driver_moved_sink_outside_selected_net_footprint_count"},
            {"affected_net_source_count", "equivalent_driver_affected_net_source_count"},
            {"affected_net_sink_count", "equivalent_driver_affected_net_sink_count"},
            {"affected_net_pip_count", "equivalent_driver_affected_net_pip_count"},
            {"affected_net_critical_path_touch_count", "equivalent_driver_affected_net_critical_path_touch_count"},
            {"moved_sink_count", "equivalent_driver_moved_sink_count"},
            {"retained_sink_count", "equivalent_driver_retained_sink_count"},
            {"moved_sink_critical_path_touch_count", "equivalent_driver_moved_sink_critical_path_touch_count"},
            {"retained_sink_critical_path_touch_count", "equivalent_driver_retained_sink_critical_path_touch_count"},
            {"sink_partition_proof_status", "equivalent_driver_sink_partition_proof_status"},
            {"equivalent_driver_proof_source", "equivalent_driver_proof_source"},
            {"equivalence_relation_type", "equivalent_driver_equivalence_relation_type"},
            {"expected_worst_moved_sink_delta", "equivalent_driver_expected_worst_moved_sink_delta"},
            {"expected_average_moved_sink_delta", "equivalent_driver_expected_average_moved_sink_delta"},
            {"worst_retained_sink_risk", "equivalent_driver_worst_retained_sink_risk"},
            {"partition_cap_reason", "equivalent_driver_partition_cap_reason"},
            {"candidate_cap_status", "equivalent_driver_candidate_cap_status"},
            {"destination_victim_regression_status", "equivalent_driver_destination_victim_regression_status"},
            {"destination_victim_evidence", "equivalent_driver_destination_victim_evidence"},
            {"destination_burden_ordering_evidence", "equivalent_driver_destination_burden_ordering_evidence"},
            {"current_wiring_candidate_present", "equivalent_driver_current_wiring_candidate_present"},
            {"current_wiring_candidate_won", "equivalent_driver_current_wiring_candidate_won"},
            {"current_wiring_candidate_decision", "equivalent_driver_current_wiring_candidate_decision"},
            {"current_wiring_candidate_pre_sandbox_rank", "equivalent_driver_current_wiring_candidate_pre_sandbox_rank"},
            {"current_wiring_candidate_pre_sandbox_ranked_count", "equivalent_driver_current_wiring_candidate_pre_sandbox_ranked_count"},
            {"current_wiring_candidate_pre_sandbox_rank_trace_limit", "equivalent_driver_current_wiring_candidate_pre_sandbox_rank_trace_limit"},
            {"pre_sandbox_candidate_rank", "equivalent_driver_pre_sandbox_candidate_rank"},
            {"pre_sandbox_ranked_candidate_count", "equivalent_driver_pre_sandbox_ranked_candidate_count"},
            {"pre_sandbox_rank_trace_policy", "equivalent_driver_pre_sandbox_rank_trace_policy"},
            {"pre_sandbox_ranked_candidate_trace", "equivalent_driver_pre_sandbox_ranked_candidate_trace"},
            {"pre_sandbox_confidence_bucket", "equivalent_driver_pre_sandbox_confidence"},
            {"proof_completeness_used_for_rank", "proof_completeness_used_for_rank"},
            {"pre_sandbox_planner_score_diagnostic", "equivalent_driver_pre_sandbox_planner_score_diagnostic"},
            {"structural_rank_components", "equivalent_driver_structural_rank_components"},
            {"structural_rank_policy", "structural_rank_policy"},
            {"structural_impact_class", "structural_impact_class"},
            {"moved_critical_sink_count", "moved_critical_sink_count"},
            {"source_fanout_drop", "source_fanout_drop"},
            {"source_span_drop", "source_span_drop"},
            {"destination_fanout_before", "destination_fanout_before"},
            {"destination_fanout_after", "destination_fanout_after"},
            {"destination_fanout_growth", "destination_fanout_growth"},
            {"destination_span_before", "destination_span_before"},
            {"destination_span_after", "destination_span_after"},
            {"destination_span_growth", "destination_span_growth"},
            {"destination_critical_touch_count", "destination_critical_touch_count"},
            {"moved_outside_destination_footprint_count", "moved_outside_destination_footprint_count"},
            {"edit_size", "edit_size"},
            {"structural_rank", "structural_rank"},
            {"tactic_local_structural_rank", "tactic_local_structural_rank"},
            {"structural_ranked_candidate_count", "structural_ranked_candidate_count"},
            {"structural_rank_summary", "structural_rank_summary"},
            {"equivalent_driver_structural_rank_policy", "equivalent_driver_structural_rank_policy"},
            {"equivalent_driver_rank_truth", "equivalent_driver_rank_truth"},
            {"timing_model_used_for_rank", "timing_model_used_for_rank"},
            {"sandbox_confidence_used_for_rank", "sandbox_confidence_used_for_rank"}
        };
        for (String[] mapping : fieldMappings) {
            copyEquivalentDriverPreSandboxEvidenceField(
                components,
                evidence,
                mapping[0],
                mapping[1]
            );
        }
    }

    private static void copyEquivalentDriverPreSandboxEvidenceField(
        Map<String, Object> components,
        Map<String, Object> evidence,
        String evidenceKey,
        String componentKey
    ) {
        if (components != null && evidence != null && evidence.containsKey(evidenceKey)) {
            components.put(componentKey, evidence.get(evidenceKey));
        }
    }

    private static void putEquivalentDriverNoGainDiagnosis(Map<String, Object> components) {
        if (components == null) {
            return;
        }
        components.put(
            "equivalent_driver_no_gain_diagnosis_policy",
            "structural_two_net_rank_then_optional_generic_sandbox_v1"
        );
        components.put("equivalent_driver_pre_apply_rank_is_structural_only", true);
    }

    private static ReplicationCandidateEnvelope equivalentDriverEnvelope(
        String actionId,
        CheckpointIdentityRequest sourceIdentity,
        ReplicationActionParams actionParams,
        String sourceCellName,
        String sourceNetName,
        String driverPin,
        SinkPartitionPlan partition,
        Map<String, Object> selectedObjectExtras,
        List<String> reasonTags,
        EquivalentDriverScore score,
        Design design,
        Cell sourceCell,
        Net sourceNet,
        CriticalNetEvidence evidence,
        RecoveredSinkSet recovered,
        EquivalentDriverCandidate alternative,
        Map<String, Object> preSandboxEvidence
    ) {
        Map<String, Object> components = new LinkedHashMap<>(
            score == null ? Map.of() : score.components
        );
        if (!components.containsKey("planner_admission_tier")) {
            ReplicationModels.putPlannerAdmissionEvidence(
                components,
                ReplicationModels.PlannerAdmissionTier.VIVADO_ELIGIBLE,
                "",
                List.of(),
                ""
            );
        }
        double plannerScore = score == null ? 0.0 : score.plannerScore;
        boolean criticalSinkMoved = score != null && score.criticalSinkMoved;
        int movedSinkCount = score == null
            ? partition.replicaGroupPins.size()
            : score.movedSinkCount;
        components.put("planner_score", plannerScore);
        components.put("critical_sink_moved_to_replica", criticalSinkMoved);
        components.put("moved_sink_count", movedSinkCount);
        components.put("selected_replica_count", 0);
        components.put(
            "equivalent_driver_ranker_policy",
            "structural_two_net_repartition_no_timing_model_v1"
        );
        if (preSandboxEvidence != null && !preSandboxEvidence.isEmpty()) {
            components.put("equivalent_driver_pre_sandbox_evidence", new LinkedHashMap<>(preSandboxEvidence));
            copyEquivalentDriverPreSandboxEvidenceFields(components, preSandboxEvidence);
        }
        components.putIfAbsent(
            "equivalent_driver_sandbox_policy",
            "ed_only_sandbox_confidence_gate_removed_structural_rank_v1"
        );
        putClusteredSandboxBudgetPolicy(components, actionParams);
        components.putIfAbsent("equivalent_driver_sandbox_candidate_rank", 0);
        components.putIfAbsent("equivalent_driver_pruned_after_sandbox", false);
        components.putIfAbsent("equivalent_driver_prune_reason", "");
        components.put("equivalent_driver_partition_key", partition.partitionKey());
        components.put("equivalent_driver_changed_cell_count", 0);
        components.put("equivalent_driver_changed_net_count", 2);
        components.put("equivalent_driver_max_moved_group_sink_count", partition.maxReplicaGroupSize());
        putCriticalPathFallbackEvidence(components, evidence, actionParams);
        putEquivalentDriverNoGainDiagnosis(components);
        String alternativeNetName = String.valueOf(
            selectedObjectExtras.getOrDefault("alternative_net", "")
        );
        String tieBreaker = sourceCellName
            + "|"
            + sourceNetName
            + "|"
            + alternativeNetName
            + "|"
            + partition.partitionKey();
        return new ReplicationCandidateEnvelope(
            EQUIVALENT_DRIVER_REWIRE,
            sourceCellName,
            sourceNetName,
            driverPin,
            plannerScore,
            String.valueOf(components.getOrDefault(
                "planner_admission_tier",
                ReplicationModels.PlannerAdmissionTier.VIVADO_ELIGIBLE.name()
            )),
            criticalSinkMoved,
            movedSinkCount,
            0,
            0,
            2,
            "",
            -Double.MAX_VALUE,
            null,
            false,
            components,
            tieBreaker,
            (finalRank, rankedCandidateCount) -> {
                components.put(
                    "cross_tactic_candidate_ranker",
                    "structural_ranker_final_consideration_v1"
                );
                components.put("cross_tactic_final_rank", finalRank);
                components.put("cross_tactic_ranked_candidate_count", rankedCandidateCount);
                Map<String, Object> metadata = new LinkedHashMap<>();
                metadata.put("planner_score", plannerScore);
                metadata.put("candidate_rank", finalRank);
                metadata.put("final_selected_rank", finalRank);
                metadata.put("ranked_candidate_count", rankedCandidateCount);
                metadata.put("planner_score_components", components);
                metadata.put("equivalent_driver_search", "bounded_ranked_equivalent_driver_rewire_v2");
                List<String> rankedReasonTags = new ArrayList<>(reasonTags);
                addUnique(rankedReasonTags, "ranked_cross_tactic_candidate");
                return clusteredReplicationPlanJson(
                    actionId,
                    sourceIdentity,
                    actionParams,
                    EQUIVALENT_DRIVER_REWIRE,
                    "equivalent_driver",
                    sourceCellName,
                    sourceNetName,
                    driverPin,
                    0,
                    partition,
                    List.of(),
                    selectedObjectExtras,
                    rankedReasonTags,
                    metadata
                );
            },
            (finalRank, rankedCandidateCount, timingContext) ->
                ClusteredSandboxEditPlanFactory.fromClusteredPlanFields(
                    "equivalent_driver|"
                        + sourceNetName
                        + "|"
                        + String.valueOf(selectedObjectExtras.getOrDefault("alternative_net", ""))
                        + "|"
                        + partition.partitionKey(),
                    timingContext,
                    EQUIVALENT_DRIVER_REWIRE,
                    "equivalent_driver",
                    sourceCellName,
                    sourceNetName,
                    driverPin,
                    0,
                    partition,
                    List.of(),
                    selectedObjectExtras,
                    actionParams.toMap(),
                    tieBreaker
                ),
            0,
            null,
            null,
            null
        );
    }

    private static Double numberOrNull(Object value) {
        return value instanceof Number number ? number.doubleValue() : null;
    }

    private static double roundedSignedMetric(double value) {
        if (!Double.isFinite(value)) {
            return 0.0;
        }
        return Math.round(value * 1000000.0) / 1000000.0;
    }

    private static void annotateEquivalentDriverPreSandboxRanks(
        List<EquivalentDriverPlanCandidate> rankedCandidates
    ) {
        if (rankedCandidates == null || rankedCandidates.isEmpty()) {
            return;
        }
        int baselineRank = 0;
        for (int index = 0; index < rankedCandidates.size(); index++) {
            EquivalentDriverPlanCandidate candidate = rankedCandidates.get(index);
            if (candidate.currentWiringBaseline) {
                baselineRank = index + 1;
                break;
            }
        }
        List<Map<String, Object>> trace = equivalentDriverPreSandboxRankedTrace(
            rankedCandidates,
            EQUIVALENT_DRIVER_PRE_SANDBOX_RANK_TRACE_LIMIT
        );
        for (int index = 0; index < rankedCandidates.size(); index++) {
            EquivalentDriverPlanCandidate candidate = rankedCandidates.get(index);
            if (candidate.preSandboxEvidence == null) {
                continue;
            }
            candidate.preSandboxEvidence.put("pre_sandbox_candidate_rank", index + 1);
            candidate.preSandboxEvidence.put("pre_sandbox_ranked_candidate_count", rankedCandidates.size());
            candidate.preSandboxEvidence.put("pre_sandbox_rank_trace_policy", "current_wiring_inclusive_rank_trace_v1");
            candidate.preSandboxEvidence.put("pre_sandbox_ranked_candidate_trace", trace);
            candidate.preSandboxEvidence.put("current_wiring_candidate_pre_sandbox_rank", baselineRank);
            candidate.preSandboxEvidence.put(
                "current_wiring_candidate_pre_sandbox_ranked_count",
                rankedCandidates.size()
            );
            candidate.preSandboxEvidence.put(
                "current_wiring_candidate_pre_sandbox_rank_trace_limit",
                EQUIVALENT_DRIVER_PRE_SANDBOX_RANK_TRACE_LIMIT
            );
        }
    }

    private static List<Map<String, Object>> equivalentDriverPreSandboxRankedTrace(
        List<EquivalentDriverPlanCandidate> rankedCandidates,
        int maxItems
    ) {
        List<Map<String, Object>> trace = new ArrayList<>();
        if (rankedCandidates == null || maxItems <= 0) {
            return trace;
        }
        for (int index = 0; index < rankedCandidates.size(); index++) {
            if (trace.size() >= maxItems) {
                break;
            }
            trace.add(equivalentDriverPreSandboxRankTraceEntry(rankedCandidates.get(index), index + 1));
        }
        return trace;
    }

    private static Map<String, Object> equivalentDriverPreSandboxRankTraceEntry(
        EquivalentDriverPlanCandidate candidate,
        int rank
    ) {
        Map<String, Object> evidence = candidate == null || candidate.preSandboxEvidence == null
            ? Map.of()
            : candidate.preSandboxEvidence;
        Map<String, Object> entry = new LinkedHashMap<>();
        entry.put("rank", rank);
        entry.put(
            "candidate_kind",
            candidate != null && candidate.currentWiringBaseline ? "current_wiring_baseline" : "mutation"
        );
        entry.put(
            "candidate_beats_current_wiring_baseline",
            candidate != null
                && !candidate.currentWiringBaseline
                && candidate.structurallyBeatsCurrentWiringBaseline()
        );
        entry.put("source_net", evidence.getOrDefault("source_net", ""));
        entry.put("selected_net", evidence.getOrDefault("selected_net", ""));
        entry.put("alternative_net", evidence.getOrDefault("alternative_net", ""));
        entry.put("moved_sink_count", evidence.getOrDefault("moved_sink_count", 0));
        entry.put("retained_sink_count", evidence.getOrDefault("retained_sink_count", 0));
        entry.put("expected_worst_moved_sink_delta", evidence.getOrDefault("expected_worst_moved_sink_delta", null));
        entry.put("expected_average_moved_sink_delta", evidence.getOrDefault("expected_average_moved_sink_delta", null));
        entry.put("structural_impact_class", evidence.getOrDefault("structural_impact_class", ""));
        entry.put("structural_rank", evidence.getOrDefault("structural_rank", 0));
        entry.put("source_fanout_drop", evidence.getOrDefault("source_fanout_drop", 0));
        entry.put("source_span_drop", evidence.getOrDefault("source_span_drop", 0));
        entry.put(
            "selected_net_existing_sink_count",
            evidence.getOrDefault("selected_net_existing_sink_count", 0)
        );
        entry.put(
            "selected_net_post_move_sink_count",
            evidence.getOrDefault("selected_net_post_move_sink_count", 0)
        );
        entry.put("selected_net_pip_count", evidence.getOrDefault("selected_net_pip_count", 0));
        entry.put(
            "selected_net_critical_path_touch_count",
            evidence.getOrDefault("selected_net_critical_path_touch_count", 0)
        );
        entry.put(
            "selected_net_route_footprint_growth",
            evidence.getOrDefault("selected_net_route_footprint_growth", null)
        );
        entry.put(
            "moved_sink_outside_selected_net_footprint_count",
            evidence.getOrDefault("moved_sink_outside_selected_net_footprint_count", 0)
        );
        return entry;
    }

    private static final class EquivalentDriverPlanCandidate {
        private final EquivalentDriverCandidate alternative;
        private final SinkPartitionPlan partition;
        private final EquivalentDriverScore score;
        private final Map<String, Object> preSandboxEvidence;
        private final ClusteredCandidate structuralCandidate;
        private final boolean currentWiringBaseline;

        private EquivalentDriverPlanCandidate(
            EquivalentDriverCandidate alternative,
            SinkPartitionPlan partition,
            EquivalentDriverScore score,
            Map<String, Object> preSandboxEvidence
        ) {
            this(alternative, partition, score, preSandboxEvidence, false);
        }

        private EquivalentDriverPlanCandidate(
            EquivalentDriverCandidate alternative,
            SinkPartitionPlan partition,
            EquivalentDriverScore score,
            Map<String, Object> preSandboxEvidence,
            boolean currentWiringBaseline
        ) {
            this.alternative = alternative;
            this.partition = partition;
            this.score = score;
            this.preSandboxEvidence = preSandboxEvidence == null
                ? Map.of()
                : new LinkedHashMap<>(preSandboxEvidence);
            this.currentWiringBaseline = currentWiringBaseline;
            this.structuralCandidate = buildStructuralCandidate();
        }

        private static EquivalentDriverPlanCandidate currentWiringBaseline(
            Net sourceNet,
            Cell sourceCell,
            RecoveredSinkSet recovered,
            ReplicationActionParams actionParams,
            CriticalPathTouchIndex criticalPathTouchIndex
        ) {
            Map<String, Object> evidence = new LinkedHashMap<>();
            int sinkCount = equivalentDriverSinkCount(sourceNet);
            int pipCount = equivalentDriverPipCount(sourceNet);
            SiteFootprint sourceFootprint = SiteFootprint.fromNet(sourceNet);
            evidence.put("evidence_schema", "equivalent_driver_current_wiring_baseline_v1");
            evidence.put("not_signoff_truth", true);
            evidence.put("source_net", sourceNet == null ? "" : sourceNet.getName());
            evidence.put("source_cell", sourceCell == null ? "" : sourceCell.getName());
            evidence.put("current_wiring_candidate_present", true);
            evidence.put("current_wiring_candidate_is_mutation", false);
            evidence.put("current_wiring_candidate_role", "equivalent_driver_abstain_baseline");
            evidence.put("current_wiring_candidate_won", false);
            evidence.put("current_wiring_candidate_decision", "structural_baseline_ranked_against_mutations");
            evidence.put("selected_net", sourceNet == null ? "" : sourceNet.getName());
            evidence.put("selected_net_route_status", equivalentDriverRouteStatus(sourceNet));
            evidence.put("selected_net_sink_count", sinkCount);
            evidence.put("selected_net_pip_count", pipCount);
            evidence.put("selected_net_existing_sink_count", sinkCount);
            evidence.put("selected_net_existing_pip_count", pipCount);
            evidence.put("selected_net_post_move_sink_count", sinkCount);
            evidence.put("affected_net_sink_count", sinkCount);
            evidence.put("affected_net_pip_count", pipCount);
            evidence.put(
                "selected_net_critical_path_touch_count",
                criticalPathTouchIndex == null ? 0 : criticalPathTouchIndex.netTouchCount(sourceNet)
            );
            evidence.put("selected_net_route_footprint_span", sourceFootprint.span());
            evidence.put("selected_net_post_move_route_footprint_span", sourceFootprint.span());
            evidence.put("selected_net_route_footprint_growth", 0.0);
            evidence.put("moved_sink_outside_selected_net_footprint_count", 0);
            evidence.put(
                "affected_net_critical_path_touch_count",
                criticalPathTouchIndex == null ? 0 : criticalPathTouchIndex.netTouchCount(sourceNet)
            );
            evidence.put(
                "moved_sink_count",
                0
            );
            evidence.put(
                "retained_sink_count",
                recovered == null ? sinkCount : recovered.logicalPins.size()
            );
            evidence.put(
                "destination_victim_regression_status",
                "not_applicable_no_mutation"
            );
            evidence.put(
                "destination_burden_ordering_evidence",
                Map.of(
                    "existing_sink_count", sinkCount,
                    "post_move_sink_count", sinkCount,
                    "route_pip_count", pipCount,
                    "route_footprint_growth", 0.0,
                    "moved_sink_outside_footprint_count", 0,
                    "critical_path_touch_count",
                    criticalPathTouchIndex == null ? 0 : criticalPathTouchIndex.netTouchCount(sourceNet),
                    "ordering_policy", "current_wiring_baseline_no_mutation"
                )
            );
            evidence.put(
                "structural_rank_components",
                Map.of(
                    "ordering_policy",
                    "current_wiring_structural_baseline_vs_two_net_repartition_v1",
                    "current_wiring_candidate_present",
                    true,
                    "not_signoff_truth",
                    true
                )
            );
            return new EquivalentDriverPlanCandidate(
                null,
                null,
                null,
                evidence,
                true
            );
        }

        private static int compareRanked(
            EquivalentDriverPlanCandidate left,
            EquivalentDriverPlanCandidate right
        ) {
            if (left.currentWiringBaseline != right.currentWiringBaseline) {
                EquivalentDriverPlanCandidate real = left.currentWiringBaseline ? right : left;
                boolean realBeatsBaseline = real.structurallyBeatsCurrentWiringBaseline();
                if (!realBeatsBaseline) {
                    return left.currentWiringBaseline ? -1 : 1;
                }
                return left.currentWiringBaseline ? 1 : -1;
            }
            int structuralCompare = StructuralRanker.comparatorFor(
                ReplicationTactic.EQUIVALENT_DRIVER_REWIRE
            ).compare(left.structuralCandidate, right.structuralCandidate);
            if (structuralCompare != 0) {
                return structuralCompare;
            }
            int alternativeCellCompare = safeEquivalentString(
                left.alternative == null || left.alternative.alternativeCell == null
                    ? ""
                    : left.alternative.alternativeCell.getName()
            ).compareTo(safeEquivalentString(
                right.alternative == null || right.alternative.alternativeCell == null
                    ? ""
                    : right.alternative.alternativeCell.getName()
            ));
            if (alternativeCellCompare != 0) {
                return alternativeCellCompare;
            }
            int alternativeNetCompare = safeEquivalentString(
                left.alternative == null || left.alternative.alternativeNet == null
                    ? ""
                    : left.alternative.alternativeNet.getName()
            ).compareTo(safeEquivalentString(
                right.alternative == null || right.alternative.alternativeNet == null
                    ? ""
                    : right.alternative.alternativeNet.getName()
            ));
            if (alternativeNetCompare != 0) {
                return alternativeNetCompare;
            }
            return safeEquivalentString(left.partition == null ? "" : left.partition.partitionKey())
                .compareTo(safeEquivalentString(
                    right.partition == null ? "" : right.partition.partitionKey()
                ));
        }

        private boolean structurallyBeatsCurrentWiringBaseline() {
            if (currentWiringBaseline || score == null) {
                return false;
            }
            if (score.movedSinkCount <= 0) {
                return false;
            }
            return structuralCandidate.impact().sourceFanoutDrop() > 0
                || structuralCandidate.impact().sourceSpanDrop() > 0
                || structuralCandidate.impact().movedCriticalSinkCount() > 0;
        }

        private void putStructuralRankEvidence(int rank, int candidateCount) {
            StructuralRanker.putStructuralRankEvidence(
                preSandboxEvidence,
                structuralCandidate,
                rank,
                candidateCount
            );
            preSandboxEvidence.put(
                "equivalent_driver_structural_rank_policy",
                StructuralRanker.POLICY + "+two_net_repartition_no_timing_model_v1"
            );
            preSandboxEvidence.put(
                "equivalent_driver_rank_truth",
                "structural_two_net_repartition"
            );
            preSandboxEvidence.put("timing_model_used_for_rank", false);
            preSandboxEvidence.put("sandbox_confidence_used_for_rank", false);
        }

        private ClusteredCandidate buildStructuralCandidate() {
            StructuralImpact impact = StructuralImpact.builder(structuralImpactClass())
                .criticalPathRank(1)
                .movedCriticalSinkCount(intEvidence(
                    preSandboxEvidence,
                    "moved_sink_critical_path_touch_count",
                    0
                ))
                .sourceFanoutDrop(currentWiringBaseline ? 0 : score == null ? 0 : score.movedSinkCount)
                .sourceSpanDrop(StructuralRanker.sourceSpanDropClass(numberEvidence(
                    preSandboxEvidence,
                    "affected_net_route_footprint_drop",
                    numberEvidenceFromVictim("source_route_footprint_drop")
                )))
                .destinationFanout(
                    intEvidence(preSandboxEvidence, "selected_net_existing_sink_count", 0),
                    intEvidence(preSandboxEvidence, "selected_net_post_move_sink_count", 0)
                )
                .destinationSpan(
                    StructuralRanker.sourceSpanDropClass(numberEvidence(
                        preSandboxEvidence,
                        "selected_net_route_footprint_span",
                        0.0
                    )),
                    StructuralRanker.sourceSpanDropClass(numberEvidence(
                        preSandboxEvidence,
                        "selected_net_post_move_route_footprint_span",
                        0.0
                    ))
                )
                .destinationSpanGrowth(StructuralRanker.sourceSpanDropClass(numberEvidence(
                    preSandboxEvidence,
                    "selected_net_route_footprint_growth",
                    0.0
                )))
                .destinationCriticalTouchCount(intEvidence(
                    preSandboxEvidence,
                    "selected_net_critical_path_touch_count",
                    0
                ))
                .movedOutsideDestinationFootprintCount(intEvidence(
                    preSandboxEvidence,
                    "moved_sink_outside_selected_net_footprint_count",
                    0
                ))
                .build();
            return new ClusteredCandidate(
                currentWiringBaseline
                    ? "equivalent_driver_current_wiring_noop"
                    : "equivalent_driver|"
                        + safeEquivalentObject(preSandboxEvidence.get("source_net"))
                        + "|"
                        + safeEquivalentObject(preSandboxEvidence.get("selected_net"))
                        + "|"
                        + safeEquivalentString(partition == null ? "" : partition.partitionKey()),
                ReplicationTactic.EQUIVALENT_DRIVER_REWIRE,
                FunctionalProof.safe(),
                impact,
                EditSize.of(
                    0,
                    currentWiringBaseline ? 0 : 2,
                    currentWiringBaseline ? 0 : score == null ? 0 : score.movedSinkCount,
                    currentWiringBaseline ? 0 : score == null ? 0 : score.movedSinkCount
                ),
                CandidatePlanFactory.EMPTY,
                safeEquivalentObject(preSandboxEvidence.get("source_net"))
                    + "|"
                    + safeEquivalentObject(preSandboxEvidence.get("selected_net"))
                    + "|"
                    + safeEquivalentString(partition == null ? "" : partition.partitionKey()),
                preSandboxEvidence
            );
        }

        private StructuralImpactClass structuralImpactClass() {
            if (
                score != null
                    && (
                        score.criticalSinkMoved
                            || intEvidence(preSandboxEvidence, "moved_sink_critical_path_touch_count", 0) > 0
                    )
            ) {
                return StructuralImpactClass.DIRECT_CRITICAL_SINK_MOVE;
            }
            if (
                intEvidence(preSandboxEvidence, "affected_net_critical_path_touch_count", 0) > 0
                    || intEvidence(preSandboxEvidence, "retained_sink_critical_path_touch_count", 0) > 0
            ) {
                return StructuralImpactClass.CRITICAL_BRANCH_LOAD_RELIEF;
            }
            return StructuralImpactClass.SOURCE_RELIEF_ONLY;
        }

        private double numberEvidenceFromVictim(String key) {
            Object rawVictim = preSandboxEvidence.get("destination_victim_evidence");
            if (rawVictim instanceof Map<?, ?> victim) {
                Object value = victim.get(key);
                if (value instanceof Number number) {
                    return number.doubleValue();
                }
            }
            return 0.0;
        }

        private static double numberEvidence(
            Map<String, Object> evidence,
            String key,
            double fallback
        ) {
            Object value = evidence == null ? null : evidence.get(key);
            return value instanceof Number number ? number.doubleValue() : fallback;
        }

        private static int compareNullableDescending(Double left, Double right) {
            if (left == null && right == null) {
                return 0;
            }
            if (left == null) {
                return 1;
            }
            if (right == null) {
                return -1;
            }
            return Double.compare(right, left);
        }

        private static int compareNullableAscending(Double left, Double right) {
            if (left == null && right == null) {
                return 0;
            }
            if (left == null) {
                return 1;
            }
            if (right == null) {
                return -1;
            }
            return Double.compare(left, right);
        }

        private static int intEvidence(
            Map<String, Object> evidence,
            String key,
            int fallback
        ) {
            Object value = evidence == null ? null : evidence.get(key);
            return value instanceof Number number ? number.intValue() : fallback;
        }

        private static String safeEquivalentString(String value) {
            return value == null ? "" : value;
        }

        private static String safeEquivalentObject(Object value) {
            return value == null ? "" : String.valueOf(value);
        }
    }

    private static int lutPlacementAlternativesPerPartition(
        ReplicationActionParams actionParams,
        int partitionCount,
        int lutReplicaLimit
    ) {
        int defaultAlternatives = Math.max(
            1,
            Math.min(
                Math.max(1, actionParams.maxCandidateObjects),
                Math.max(1, lutReplicaLimit)
            )
        );
        int partitions = Math.max(1, partitionCount);
        int budgetedAlternatives =
            (int) Math.ceil(actionParams.maxCandidateObjects / (double) partitions);
        return Math.max(1, Math.min(defaultAlternatives, budgetedAlternatives));
    }

    private static Map<String, Map<String, Object>> shortConeModelPositiveCapBumpPartitions(
        ReplicationActionParams actionParams,
        RecoveredSinkSet recovered,
        CriticalNetEvidenceView evidence,
        Cell sourceCell,
        ShortConeModel cone,
        int ordinaryReplicaLimit,
        int uncappedReplicaLimit,
        List<SinkPartitionPlan> ordinaryPartitions,
        PlannerDiagnostics diagnostics
    ) {
        Map<String, Map<String, Object>> selected = new LinkedHashMap<>();
        if (diagnostics != null) {
            diagnostics.recordShortConeCapBumpConfigured(actionParams);
        }
        if (actionParams == null || !actionParams.shortConeModelPositiveCapBumpEnabled) {
            return selected;
        }
        Map<String, Object> removedEvidence = new LinkedHashMap<>();
        removedEvidence.put("candidate_scope", "short_cone_clone");
        removedEvidence.put("short_cone_model_positive_cap_bump_enabled", true);
        removedEvidence.put(
            "rejection_reason",
            "short_cone_model_positive_cap_bump_removed_with_timing_ranker"
        );
        removedEvidence.put(
            "message",
            "Short-cone model-positive cap-bump candidates depended on the removed "
                + "pre-apply TimingModel rank/prune path."
        );
        if (diagnostics != null) {
            diagnostics.recordShortConeCapBumpRejected(
                "short_cone_model_positive_cap_bump_removed_with_timing_ranker",
                removedEvidence
            );
        }
        return selected;
    }

    private static int shortConeEstimatedChangedNetCount(
        int selectedReplicaCount,
        int expectedPlacementTargetCount
    ) {
        return Math.max(Math.max(0, selectedReplicaCount), Math.max(0, expectedPlacementTargetCount));
    }

    private static Map<String, Object> withCapBumpEvidence(
        Map<String, Object> baseEvidence,
        Map<String, Object> extraEvidence
    ) {
        Map<String, Object> evidence = new LinkedHashMap<>();
        if (baseEvidence != null) {
            for (Map.Entry<String, Object> entry : baseEvidence.entrySet()) {
                if (!"partition".equals(entry.getKey())) {
                    evidence.put(entry.getKey(), entry.getValue());
                }
            }
        }
        if (extraEvidence != null) {
            evidence.putAll(extraEvidence);
        }
        return evidence;
    }

    private static void addUnique(List<String> values, String value) {
        if (value != null && !value.isEmpty() && !values.contains(value)) {
            values.add(value);
        }
    }

    private static Map<String, Object> shortConeCandidateRejectionSummary(
        String rejectionReason,
        String message,
        Cell sourceCell,
        Net sourceNet,
        SinkPartitionPlan partition,
        List<PlacementTarget> targets,
        Map<String, Object> scoreComponents
    ) {
        Map<String, Object> summary = new LinkedHashMap<>();
        summary.put("candidate_scope", "short_cone_clone");
        summary.put("rejection_reason", rejectionReason == null ? "" : rejectionReason);
        summary.put("message", message == null ? "" : message);
        summary.put("source_cell", sourceCell == null ? "" : sourceCell.getName());
        summary.put("source_net", sourceNet == null ? "" : sourceNet.getName());
        summary.put("short_cone_sink_partition_key", partition == null ? "" : partition.partitionKey());
        summary.put(
            "selected_replica_count",
            partition == null ? 0 : partition.replicaGroupPinSets.size()
        );
        summary.put(
            "moved_sink_count",
            partition == null ? 0 : partition.replicaGroupPins.size()
        );
        summary.put("placement_targets", placementTargetMaps(targets == null ? List.of() : targets));
        summary.put(
            "planner_score_components",
            scoreComponents == null ? Map.of() : new LinkedHashMap<>(scoreComponents)
        );
        summary.put(
            "short_cone_candidate_score_components",
            scoreComponents == null ? Map.of() : new LinkedHashMap<>(scoreComponents)
        );
        if (scoreComponents != null) {
            summary.put(
                "short_cone_boundary_evidence",
                scoreComponents.getOrDefault("short_cone_boundary_evidence", Map.of())
            );
            summary.put(
                "short_cone_timing_estimate",
                scoreComponents.getOrDefault("short_cone_timing_estimate", Map.of())
            );
            summary.put(
                "short_cone_active_thresholds",
                scoreComponents.getOrDefault("short_cone_topology_thresholds", Map.of())
            );
        }
        return summary;
    }

    private static List<Map<String, Object>> shortConeRejectedCandidateSummaries(
        List<Map<String, Object>> rejectedCandidateSummaries
    ) {
        List<Map<String, Object>> shortConeSummaries = new ArrayList<>();
        if (rejectedCandidateSummaries == null) {
            return shortConeSummaries;
        }
        for (Map<String, Object> summary : rejectedCandidateSummaries) {
            if (summary == null) {
                continue;
            }
            if ("short_cone_clone".equals(summary.get("candidate_scope"))) {
                shortConeSummaries.add(summary);
            }
        }
        return shortConeSummaries;
    }

    private static Map<String, Object> shortConeSearchSummary(
        int acceptedCandidateCount,
        List<Map<String, Object>> rejectedCandidateSummaries,
        PlannerDiagnostics diagnostics,
        ReplicationActionParams actionParams
    ) {
        Map<String, Object> summary = new LinkedHashMap<>();
        putPlacementBucketSummaryFields(summary);
        putBudgetSummaryFields(summary, diagnostics);
        if (diagnostics != null) {
            putEquivalentDriverIndexSummaryFields(summary, diagnostics.equivalentDriverIndexSummary());
            diagnostics.putPlanningRootSummaryFields(summary);
        }
        summary.put("short_cone_candidate_search", "ranked_short_cone_replication_v1");
        summary.put("critical_net_evidence_count", diagnostics == null ? 0 : diagnostics.criticalNetEvidenceCount);
        summary.put(
            "critical_net_exploration_scope_count",
            diagnostics == null ? 0 : diagnostics.criticalNetExplorationScopeCount
        );
        summary.put(
            "skipped_duplicate_critical_net_scope_count",
            diagnostics == null ? 0 : diagnostics.skippedDuplicateCriticalNetScopeCount
        );
        summary.put("critical_net_scope_dedup_policy", "source_net_pin_sink_v1");
        summary.put("sources_searched", diagnostics == null ? 0 : diagnostics.shortConeSourceCandidateKeys.size());
        summary.put("short_cone_sources_searched", diagnostics == null ? 0 : diagnostics.shortConeSourceCandidateKeys.size());
        summary.put("cones_discovered", diagnostics == null ? 0 : diagnostics.shortConeConesDiscovered);
        summary.put("short_cone_cones_discovered", diagnostics == null ? 0 : diagnostics.shortConeConesDiscovered);
        summary.put("cones_rejected_by_source_class", diagnostics == null ? 0 : diagnostics.shortConeRejectedBySourceClass);
        summary.put("cones_rejected_by_discovery", diagnostics == null ? 0 : diagnostics.shortConeRejectedByDiscovery);
        summary.put("cones_rejected_by_boundary", diagnostics == null ? 0 : diagnostics.shortConeRejectedByBoundary);
        summary.put("sink_recovery_calls", diagnostics == null ? 0 : diagnostics.sinkRecoveryCalls);
        summary.put(
            "sink_recovery_ms",
            diagnostics == null
                ? 0.0
                : roundedMetric(PlannerDiagnostics.nanosToMillis(diagnostics.sinkRecoveryNanos))
        );
        summary.put("sink_recovery_cache_hits", diagnostics == null ? 0 : diagnostics.sinkRecoveryCacheHits);
        summary.put("sink_recovery_cache_misses", diagnostics == null ? 0 : diagnostics.sinkRecoveryCacheMisses);
        summary.put("short_cone_discovery_calls", diagnostics == null ? 0 : diagnostics.shortConeDiscoveryCalls);
        summary.put("short_cone_unique_discovery_keys", diagnostics == null ? 0 : diagnostics.shortConeUniqueDiscoveryKeys);
        summary.put("short_cone_discovery_cache_hits", diagnostics == null ? 0 : diagnostics.shortConeDiscoveryCacheHits);
        summary.put("short_cone_discovery_cache_misses", diagnostics == null ? 0 : diagnostics.shortConeDiscoveryCacheMisses);
        summary.put("short_cone_discovery_cache_key_count", diagnostics == null ? 0 : diagnostics.shortConeDiscoveryCacheKeyCount);
        summary.put(
            "short_cone_discovery_ms",
            diagnostics == null
                ? 0.0
                : roundedMetric(PlannerDiagnostics.nanosToMillis(diagnostics.shortConeDiscoveryNanos))
        );
        summary.put(
            "short_cone_source_classification_ms",
            diagnostics == null
                ? 0.0
                : roundedMetric(PlannerDiagnostics.nanosToMillis(diagnostics.shortConeSourceClassificationNanos))
        );
        summary.put(
            "short_cone_discovery_rejects_by_depth",
            diagnostics == null ? 0 : diagnostics.shortConeDiscoveryRejectsByDepth
        );
        summary.put(
            "short_cone_discovery_rejects_by_cell_cap",
            diagnostics == null ? 0 : diagnostics.shortConeDiscoveryRejectsByCellCap
        );
        summary.put("short_cone_pre_cone_rejects", diagnostics == null ? 0 : diagnostics.shortConePreConeRejects);
        summary.put(
            "short_cone_pre_cone_rejection_reason",
            diagnostics == null ? "" : diagnostics.shortConePreConeRejectionReason
        );
        summary.put(
            "short_cone_pre_cone_classification",
            diagnostics == null ? "" : diagnostics.shortConePreConeClassification
        );
        summary.put(
            "short_cone_pre_cone_evidence",
            diagnostics == null ? List.of() : sampleMaps(diagnostics.shortConePreConeEvidence, 8)
        );
        summary.put("partitions_evaluated", diagnostics == null ? 0 : diagnostics.shortConePartitionsEvaluated);
        summary.put("placements_evaluated", diagnostics == null ? 0 : diagnostics.shortConePlacementsEvaluated);
        summary.put("short_cone_placement_search_calls", diagnostics == null ? 0 : diagnostics.shortConePlacementSearchCalls);
        summary.put(
            "short_cone_placement_search_ms",
            diagnostics == null
                ? 0.0
                : roundedMetric(PlannerDiagnostics.nanosToMillis(diagnostics.shortConePlacementSearchNanos))
        );
        putShortConeIndexedPlacementSummaryFields(summary);
        summary.put("short_cone_boundary_evidence_calls", diagnostics == null ? 0 : diagnostics.shortConeBoundaryEvidenceCalls);
        summary.put(
            "short_cone_boundary_evidence_ms",
            diagnostics == null
                ? 0.0
                : roundedMetric(PlannerDiagnostics.nanosToMillis(diagnostics.shortConeBoundaryEvidenceNanos))
        );
        summary.put("timing_estimates_evaluated", 0);
        summary.put("timing_pruned_candidates", diagnostics == null ? 0 : diagnostics.shortConeTimingPrunedCandidates);
        summary.put("candidate_topologies_evaluated", diagnostics == null ? 0 : diagnostics.shortConeCandidatesEvaluated);
        summary.put("candidate_topologies_accepted", diagnostics == null ? 0 : diagnostics.shortConeCandidatesAccepted);
        summary.put("candidate_topologies_rejected", diagnostics == null ? 0 : diagnostics.shortConeCandidatesRejected);
        summary.put("candidates_applied", 0);
        summary.put("applied", 0);
        summary.put("promoted", 0);
        summary.put("rejected", diagnostics == null ? 0 : diagnostics.shortConeCandidatesRejected);
        summary.put("accepted_plan_candidate_count", acceptedCandidateCount);
        summary.put("ranked_plan_candidate_count", acceptedCandidateCount);
        int rejectedCount = rejectedCandidateSummaries == null ? 0 : rejectedCandidateSummaries.size();
        summary.put("rejected_plan_candidate_count", rejectedCount);
        summary.put("short_cone_rejected_candidate_count", rejectedCount);
        summary.put(
            "rejected_counts_by_reason",
            diagnostics == null ? Map.of() : diagnostics.rejectedCounts
        );
        summary.put("timing_estimate_params", shortConeTimingParams(actionParams));
        summary.put("active_scoring_thresholds", activeScoringThresholds(actionParams));
        summary.put("short_cone_active_caps", shortConeActiveCaps(actionParams));
        summary.put(
            "short_cone_model_positive_cap_bump_diagnostics",
            diagnostics == null ? Map.of() : diagnostics.shortConeCapBumpDiagnostics(actionParams)
        );
        if (rejectedCount > 0) {
            summary.put(
                "short_cone_rejected_candidate_samples",
                sampleObjectMaps(rejectedCandidateSummaries, 8)
            );
        }
        summary.put(
            "load_relief_rejected_candidate_samples",
            diagnostics == null
                ? List.of()
                : sampleMaps(diagnostics.loadReliefRejectionSummaries, 8)
        );
        return summary;
    }

    private static void putPlacementBucketSummaryFields(Map<String, Object> summary) {
        if (summary == null) {
            return;
        }
        Map<String, Object> placementSummary = PlacementSearch.currentPlacementBucketSummary();
        summary.put("placement_bucket_summary", placementSummary);
        summary.put(
            "placement_bucket_collection_mode",
            "lightweight_rejected_bucket_counts_full_legal_evidence_capped_samples"
        );
        summary.put("placement_failure_bucket_sample_limit", 24);
        for (String key : List.of(
            "placement_failure_bucket_counts",
            "placement_targets_considered",
            "placement_targets_legal",
            "placement_targets_rejected",
            "placement_empty_site_legal_count",
            "placement_occupied_site_legal_count"
        )) {
            summary.put(key, placementSummary.getOrDefault(key, key.endsWith("_counts") ? Map.of() : 0));
        }
        putPlacementIndexCacheSummaryFields(summary);
    }

    private static void putShortConeIndexedPlacementSummaryFields(
        Map<String, Object> summary
    ) {
        if (summary == null) {
            return;
        }
        Map<String, Object> indexedSummary =
            PlacementSearch.currentShortConeIndexedPlacementSummary();
        summary.put("short_cone_indexed_placement_summary", indexedSummary);
        summary.put(
            "short_cone_indexed_placement_enabled",
            indexedSummary.getOrDefault("short_cone_indexed_placement_enabled", true)
        );
        summary.put(
            "short_cone_cone_cell_placement_index_hits",
            indexedSummary.getOrDefault("short_cone_cone_cell_placement_index_hits", 0)
        );
        summary.put(
            "short_cone_cone_cell_placement_index_misses",
            indexedSummary.getOrDefault("short_cone_cone_cell_placement_index_misses", 0)
        );
        summary.put(
            "short_cone_cone_cell_placement_search_ms",
            indexedSummary.getOrDefault("short_cone_cone_cell_placement_search_ms", 0.0)
        );
        summary.put(
            "short_cone_cone_cell_placement_targets_rejected",
            indexedSummary.getOrDefault("short_cone_cone_cell_placement_targets_rejected", 0)
        );
        summary.put(
            "short_cone_cone_cell_fallback_search_used",
            indexedSummary.getOrDefault("short_cone_cone_cell_fallback_search_used", false)
        );
    }

    private static void putPlacementIndexCacheSummaryFields(Map<String, Object> summary) {
        if (summary == null) {
            return;
        }
        Map<String, Object> cacheSummary =
            PlacementSearch.currentPlacementTargetIndexCacheSummary();
        summary.put("placement_index_cache_summary", cacheSummary);
        for (String key : List.of(
            "placement_index_cache_policy",
            "placement_index_cache_hits",
            "placement_index_cache_misses",
            "placement_index_cache_key_count",
            "placement_index_cache_saved_build_count",
            "placement_index_reused_by_tactic",
            "placement_index_cache_hits_by_tactic",
            "placement_index_cache_misses_by_tactic"
        )) {
            summary.put(key, cacheSummary.getOrDefault(key, key.endsWith("_tactic") ? Map.of() : 0));
        }
    }

    private static void putBudgetSummaryFields(
        Map<String, Object> summary,
        PlannerDiagnostics diagnostics
    ) {
        if (summary == null) {
            return;
        }
        Map<String, Integer> skippedByCapCounts = plannerSkippedByCapCounts(diagnostics);
        summary.put(
            "budget_policy",
            "hard_caps_reported_no_allocator_bypass_v1"
        );
        summary.put(
            "hard_cap_policy",
            "hard_caps_reject_before_timing_budget_no_allocator_bypass_v1"
        );
        summary.put(
            "candidate_survival_policy",
            "complete_structural_proof_survives_to_timing_allocation_no_safety_bypass_v1"
        );
        summary.put("skipped_by_cap_counts", skippedByCapCounts);
        summary.put(
            "skipped_by_cap_examples",
            diagnostics == null ? List.of() : plannerSkippedByCapExamples(diagnostics)
        );
        summary.put(
            "rank_prune_reason_counts",
            diagnostics == null ? Map.of() : diagnostics.timingPruneReasonCounts()
        );
    }

    private static Map<String, Integer> plannerSkippedByCapCounts(
        PlannerDiagnostics diagnostics
    ) {
        Map<String, Integer> counts = new LinkedHashMap<>();
        if (diagnostics == null) {
            return counts;
        }
        addPositiveCount(
            counts,
            "max_candidate_sinks",
            diagnostics.rejectedCounts.getOrDefault("ff_candidate_sink_count_exceeds_cap", 0)
                + diagnostics.rejectedCounts.getOrDefault(
                    "large_fanout_sink_proof_exceeds_runtime_cap",
                    0
                )
                + diagnostics.rejectedCounts.getOrDefault(
                    "equivalent_driver_moved_group_exceeds_max_candidate_sinks",
                    0
                )
                + diagnostics.rejectedCounts.getOrDefault(
                    "equivalent_driver_sink_proof_exceeds_runtime_cap",
                    0
                )
        );
        addPositiveCount(
            counts,
            "max_changed_cells",
            diagnostics.rejectedCounts.getOrDefault("short_cone_changed_cell_cap_exceeded", 0)
                + diagnostics.rejectedCounts.getOrDefault(
                    "short_cone_model_positive_cap_bump_changed_cell_cap_exceeded",
                    0
                )
        );
        addPositiveCount(
            counts,
            "max_changed_nets",
            diagnostics.rejectedCounts.getOrDefault("short_cone_changed_net_cap_exceeded", 0)
                + diagnostics.rejectedCounts.getOrDefault(
                    "short_cone_model_positive_cap_bump_changed_net_cap_exceeded",
                    0
                )
        );
        addPositiveCount(
            counts,
            "max_candidate_objects",
            diagnostics.lutCandidateTopologiesBudgetCapped
        );
        addPositiveCount(
            counts,
            "candidate_topology_budget",
            diagnostics.lutCandidateTopologiesBudgetCapped
        );
        addPositiveCount(
            counts,
            "unresolved_ownership_cap",
            diagnostics.rejectedCounts.getOrDefault("unrecoverable_source_net_sinks", 0)
                + diagnostics.rejectedCounts.getOrDefault(
                    "multi_logical_sink_behind_site_pin_unresolved",
                    0
                )
        );
        addPositiveCount(
            counts,
            "placement_target_budget",
            diagnostics.rejectedCounts.getOrDefault("lut_placement_target_unavailable", 0)
                + diagnostics.rejectedCounts.getOrDefault(
                    "short_cone_no_legal_cone_placement",
                    0
                )
        );
        addPositiveCount(
            counts,
            "max_sink_groups",
            diagnostics.rejectedCounts.getOrDefault("equivalent_driver_no_cap_safe_partition", 0)
        );
        addPositiveCount(
            counts,
            "max_paths_scanned",
            Math.max(
                0,
                diagnostics.criticalNetEvidenceCount
                    - diagnostics.criticalNetExplorationScopeCount
                    - diagnostics.skippedDuplicateCriticalNetScopeCount
            )
        );
        return counts;
    }

    private static String sourceSiteName(Cell sourceCell) {
        Site site = sourceCell == null ? null : sourceCell.getSite();
        return site == null ? "" : site.getName();
    }

    private static void addPositiveCount(
        Map<String, Integer> counts,
        String key,
        int count
    ) {
        if (counts == null || key == null || key.isEmpty() || count <= 0) {
            return;
        }
        counts.put(key, counts.getOrDefault(key, 0) + count);
    }

    private static List<Map<String, Object>> plannerSkippedByCapExamples(
        PlannerDiagnostics diagnostics
    ) {
        List<Map<String, Object>> examples = new ArrayList<>();
        if (diagnostics == null) {
            return examples;
        }
        for (Map<String, Object> evidence : diagnostics.lutCandidateBudgetEvidence) {
            if (examples.size() >= 8) {
                return examples;
            }
            if (evidence != null && !evidence.isEmpty()) {
                examples.add(new LinkedHashMap<>(evidence));
            }
        }
        for (Map<String, Object> summary : diagnostics.rejectedCandidateSummaries) {
            if (examples.size() >= 8) {
                break;
            }
            if (!capRelatedSummary(summary)) {
                continue;
            }
            examples.add(new LinkedHashMap<>(summary));
        }
        return examples;
    }

    private static boolean capRelatedSummary(Map<String, Object> summary) {
        if (summary == null || summary.isEmpty()) {
            return false;
        }
        Object reasonValue = summary.get("rejection_reason");
        String reason = reasonValue == null ? "" : String.valueOf(reasonValue);
        return reason.contains("cap")
            || reason.contains("budget")
            || reason.contains("max_candidate")
            || reason.contains("max_changed")
            || reason.contains("unrecoverable_source_net_sinks")
            || reason.contains("multi_logical_sink_behind_site_pin_unresolved");
    }

    private static Map<String, Object> shortConeTimingParams(ReplicationActionParams actionParams) {
        Map<String, Object> params = new LinkedHashMap<>();
        params.put("timing_estimate_enabled", actionParams != null && actionParams.timingEstimateEnabled);
        params.put("timing_estimate_use_for_pruning", actionParams != null && actionParams.timingEstimateUseForPruning);
        params.put(
            "timing_estimate_strong_unfavorable_margin_ps",
            actionParams == null ? 0.0 : actionParams.timingEstimateStrongUnfavorableMarginPs
        );
        params.put(
            "timing_estimate_max_boundary_to_output_ratio",
            actionParams == null ? 0.0 : actionParams.timingEstimateMaxBoundaryToOutputRatio
        );
        params.put(
            "timing_estimate_geometry_slack_ratio",
            actionParams == null ? 0.0 : actionParams.timingEstimateGeometrySlackRatio
        );
        params.put(
            "timing_estimate_pruning_mode",
            actionParams == null ? "strong_only" : actionParams.timingEstimatePruningMode
        );
        params.put(
            "load_relief_path_impact_enabled",
            actionParams != null && actionParams.loadReliefPathImpactEnabled
        );
        params.put(
            "load_relief_min_route_span_reduction",
            actionParams == null ? 0.02 : actionParams.loadReliefMinRouteSpanReduction
        );
        params.put(
            "load_relief_min_fanout_drop",
            actionParams == null ? 1 : actionParams.loadReliefMinFanoutDrop
        );
        params.put(
            "load_relief_min_moved_branch_outlier_score",
            actionParams == null ? 0.20 : actionParams.loadReliefMinMovedBranchOutlierScore
        );
        params.put(
            "load_relief_requires_timing_model",
            actionParams == null || actionParams.loadReliefRequiresTimingModel
        );
        params.put(
            "short_cone_model_positive_cap_bump_enabled",
            actionParams != null && actionParams.shortConeModelPositiveCapBumpEnabled
        );
        params.put(
            "short_cone_model_positive_cap_bump_max_extra_replicas",
            actionParams == null ? 1 : actionParams.shortConeModelPositiveCapBumpMaxExtraReplicas
        );
        params.put(
            "short_cone_model_positive_cap_bump_min_benefit_ps",
            actionParams == null ? 50.0 : actionParams.shortConeModelPositiveCapBumpMinBenefitPs
        );
        params.put(
            "short_cone_model_positive_cap_bump_max_candidates",
            actionParams == null ? 1 : actionParams.shortConeModelPositiveCapBumpMaxCandidates
        );
        return params;
    }

    private static Map<String, Object> activeScoringThresholds(
        ReplicationActionParams actionParams
    ) {
        Map<String, Object> thresholds = new LinkedHashMap<>();
        thresholds.put(
            "lut_min_moved_sink_fraction",
            actionParams == null ? 0.05 : actionParams.lutMinMovedSinkFraction
        );
        thresholds.put(
            "lut_min_moved_sinks_per_replica",
            actionParams == null ? 2 : actionParams.lutMinMovedSinksPerReplica
        );
        thresholds.put(
            "lut_boundary_benefit_gate_mode",
            actionParams == null ? "timing_prune_only" : actionParams.lutBoundaryBenefitGateMode
        );
        thresholds.put(
            "ff_green_fanout_threshold",
            actionParams == null ? 4 : actionParams.ffGreenFanoutThreshold
        );
        thresholds.put(
            "ff_model_eligible_min_fanout",
            actionParams == null ? 2 : actionParams.ffModelEligibleMinFanout
        );
        thresholds.put(
            "ff_large_fanout_benefit_gate_mode",
            actionParams == null ? "timing_prune_only" : actionParams.ffLargeFanoutBenefitGateMode
        );
        thresholds.put(
            "ff_placement_frontier_cap_per_partition",
            actionParams == null ? 4 : actionParams.ffPlacementFrontierCapPerPartition
        );
        thresholds.put(
            "short_cone_benefit_gate_mode",
            actionParams == null ? "timing_prune_only" : actionParams.shortConeBenefitGateMode
        );
        thresholds.put(
            "short_cone_min_marginal_benefit_per_replica",
            actionParams == null ? 0.01 : actionParams.shortConeMinMarginalBenefitPerReplica
        );
        thresholds.put(
            "timing_estimate_pruning_mode",
            actionParams == null ? "strong_only" : actionParams.timingEstimatePruningMode
        );
        thresholds.put(
            "load_relief_path_impact_enabled",
            actionParams != null && actionParams.loadReliefPathImpactEnabled
        );
        thresholds.put(
            "load_relief_min_route_span_reduction",
            actionParams == null ? 0.02 : actionParams.loadReliefMinRouteSpanReduction
        );
        thresholds.put(
            "load_relief_min_fanout_drop",
            actionParams == null ? 1 : actionParams.loadReliefMinFanoutDrop
        );
        thresholds.put(
            "load_relief_min_moved_branch_outlier_score",
            actionParams == null ? 0.20 : actionParams.loadReliefMinMovedBranchOutlierScore
        );
        thresholds.put(
            "load_relief_requires_timing_model",
            actionParams == null || actionParams.loadReliefRequiresTimingModel
        );
        thresholds.put(
            "short_cone_model_positive_cap_bump_enabled",
            actionParams != null && actionParams.shortConeModelPositiveCapBumpEnabled
        );
        thresholds.put(
            "short_cone_model_positive_cap_bump_max_extra_replicas",
            actionParams == null ? 1 : actionParams.shortConeModelPositiveCapBumpMaxExtraReplicas
        );
        thresholds.put(
            "short_cone_model_positive_cap_bump_min_benefit_ps",
            actionParams == null ? 50.0 : actionParams.shortConeModelPositiveCapBumpMinBenefitPs
        );
        thresholds.put(
            "short_cone_model_positive_cap_bump_max_candidates",
            actionParams == null ? 1 : actionParams.shortConeModelPositiveCapBumpMaxCandidates
        );
        return thresholds;
    }

    private static void putClusteredSandboxBudgetPolicy(
        Map<String, Object> components,
        ReplicationActionParams actionParams
    ) {
        if (components == null || actionParams == null) {
            return;
        }
        components.put("clustered_sandbox_enabled", actionParams.clusteredSandboxEnabled);
        components.put(
            "clustered_sandbox_worker_count",
            actionParams.clusteredSandboxWorkerCount
        );
        components.put(
            "clustered_sandbox_global_candidate_cap",
            actionParams.clusteredSandboxGlobalCandidateCap
        );
        components.put(
            "clustered_sandbox_probe_budget",
            actionParams.clusteredSandboxProbeBudget
        );
        components.put(
            "clustered_sandbox_close_relief_ratio",
            actionParams.clusteredSandboxCloseReliefRatio
        );
        components.put(
            "clustered_sandbox_safer_destination_relief_ratio",
            actionParams.clusteredSandboxSaferDestinationReliefRatio
        );
    }

    private static Map<String, Object> shortConeActiveCaps(ReplicationActionParams actionParams) {
        Map<String, Object> caps = new LinkedHashMap<>();
        caps.put("max_candidate_objects", actionParams == null ? 0 : actionParams.maxCandidateObjects);
        caps.put("max_candidate_sinks", actionParams == null ? 0 : actionParams.maxCandidateSinks);
        caps.put("max_sink_groups", actionParams == null ? 0 : actionParams.maxSinkGroups);
        caps.put("max_replicas", actionParams == null ? 0 : actionParams.maxReplicas);
        caps.put("max_cone_cells", actionParams == null ? 0 : actionParams.maxConeCells);
        caps.put("max_cone_depth", actionParams == null ? 0 : actionParams.maxConeDepth);
        caps.put("max_changed_cells", actionParams == null ? 0 : actionParams.maxChangedCells);
        caps.put("max_changed_nets", actionParams == null ? 0 : actionParams.maxChangedNets);
        caps.put(
            "short_cone_model_positive_cap_bump_enabled",
            actionParams != null && actionParams.shortConeModelPositiveCapBumpEnabled
        );
        caps.put(
            "short_cone_model_positive_cap_bump_max_extra_replicas",
            actionParams == null ? 1 : actionParams.shortConeModelPositiveCapBumpMaxExtraReplicas
        );
        caps.put(
            "short_cone_model_positive_cap_bump_max_candidates",
            actionParams == null ? 1 : actionParams.shortConeModelPositiveCapBumpMaxCandidates
        );
        caps.put("placement_search_radius_tiles", actionParams == null ? 0 : actionParams.placementSearchRadiusTiles);
        caps.put("only_use_empty_sites", actionParams != null && actionParams.onlyUseEmptySites);
        return caps;
    }

    private static List<Map<String, Object>> sampleObjectMaps(
        List<Map<String, Object>> values,
        int maxItems
    ) {
        List<Map<String, Object>> sample = new ArrayList<>();
        if (values == null || maxItems <= 0) {
            return sample;
        }
        for (Map<String, Object> value : values) {
            if (value != null) {
                sample.add(new LinkedHashMap<>(value));
            }
            if (sample.size() >= maxItems) {
                break;
            }
        }
        return sample;
    }

    private static Map<String, Object> shortConePreApplyAdmission(
        ShortConeSourceClassEvidence sourceClass,
        ShortConeBoundaryPlan boundaryPlan
    ) {
        Map<String, Object> admission = new LinkedHashMap<>();
        Map<String, Object> sourceEvidence = sourceClass == null
            ? Map.of()
            : sourceClass.toMap();
        Map<String, Object> boundaryEvidence = boundaryPlan == null
            ? Map.of()
            : boundaryPlan.toMap();
        admission.put(
            "status",
            boundaryPlan != null && boundaryPlan.isAdmitted()
                && sourceClass != null
                && sourceClass.structurallyAdmissibleDataPath()
                ? "proven"
                : "rejected"
        );
        admission.put("source_classification", sourceEvidence);
        admission.put("boundary_admission", boundaryEvidence);
        admission.put("short_cone_boundary_evidence", boundaryEvidence);
        admission.put("short_cone_source_classification", sourceClass == null ? "" : sourceClass.classification);
        admission.put("short_cone_boundary_planner_decision", boundaryPlan == null ? "" : boundaryPlan.decision);
        admission.put("timing_model_evidence_kind", "planner_evidence_only");
        admission.put("not_signoff_truth", true);
        return admission;
    }

    private static Map<String, Object> shortConePreConeRejectionEvidence(
        ShortConeSourceClassEvidence sourceClass
    ) {
        Map<String, Object> evidence = sourceClass == null
            ? new LinkedHashMap<>()
            : sourceClass.toMap();
        evidence.put("candidate_scope", "short_cone_clone");
        evidence.put(
            "specific_rejection_reason",
            sourceClass == null ? "" : sourceClass.rejectionReason
        );
        evidence.put(
            "short_cone_pre_cone_rejection_reason",
            sourceClass == null ? "" : sourceClass.rejectionReason
        );
        evidence.put(
            "short_cone_pre_cone_classification",
            sourceClass == null ? "" : sourceClass.classification
        );
        evidence.put("short_cone_pre_cone_status", "rejected");
        return evidence;
    }

    private static Map<String, Object> sourceSuspicionProofEvidence(
        String tactic,
        Net sourceNet,
        Cell sourceCell,
        Map<String, Object> classifierEvidence,
        boolean boundaryProofClean,
        boolean sourceTypeSupported
    ) {
        Map<String, Object> evidence = new LinkedHashMap<>(
            classifierEvidence == null ? Map.of() : classifierEvidence
        );
        SourceSuspicionProof.Proof proof = SourceSuspicionProof.prove(
            tactic,
            sourceNet,
            sourceCell,
            evidence,
            boundaryProofClean,
            sourceTypeSupported
        );
        SourceSuspicionProof.putProofEvidence(evidence, proof);
        return evidence;
    }

    private static String clusteredReplicationPlanJson(
        String actionId,
        CheckpointIdentityRequest sourceIdentity,
        ReplicationActionParams actionParams,
        String replicationType,
        String sourceObjectKind,
        String sourceCellName,
        String sourceNetName,
        String driverPin,
        int selectedReplicaCount,
        SinkPartitionPlan partition,
        List<Map<String, Object>> placementTargets,
        Map<String, Object> selectedObjectExtras,
        List<String> reasonTags
    ) {
        return clusteredReplicationPlanJson(
            actionId,
            sourceIdentity,
            actionParams,
            replicationType,
            sourceObjectKind,
            sourceCellName,
            sourceNetName,
            driverPin,
            selectedReplicaCount,
            partition,
            placementTargets,
            selectedObjectExtras,
            reasonTags,
            Map.of()
        );
    }

    private static String clusteredReplicationPlanJson(
        String actionId,
        CheckpointIdentityRequest sourceIdentity,
        ReplicationActionParams actionParams,
        String replicationType,
        String sourceObjectKind,
        String sourceCellName,
        String sourceNetName,
        String driverPin,
        int selectedReplicaCount,
        SinkPartitionPlan partition,
        List<Map<String, Object>> placementTargets,
        Map<String, Object> selectedObjectExtras,
        List<String> reasonTags,
        Map<String, Object> plannerMetadata
    ) {
        Map<String, Object> selectedObject = new LinkedHashMap<>();
        selectedObject.put("source_object_kind", sourceObjectKind);
        selectedObject.put("logical_name", sourceCellName);
        selectedObject.put("source_cell", sourceCellName);
        selectedObject.put("source_net", sourceNetName);
        selectedObject.put("driver_pin", driverPin);
        selectedObject.putAll(selectedObjectExtras);

        Map<String, Object> partitionEvidence = new LinkedHashMap<>();
        partitionEvidence.put("original_sink_pins", partition.originalSinkPins);
        partitionEvidence.put("sink_partition", partition.sinkPartitionMap());
        partitionEvidence.put("atomic_sink_groups", partition.atomicSinkGroups);

        Map<String, Object> plan = new LinkedHashMap<>();
        plan.put("schema_version", 1);
        plan.put("recipe", "clustered_replication");
        plan.put("recipe_version", "p6-seam5-short-cone-region-clustering");
        plan.put("planner_algorithm", "clustered_replication_v1");
        plan.put("certificate_kind", "clustered_replication_v1");
        plan.put("action_id", actionId);
        plan.put("preset_ref", actionId);
        plan.put("normalized_action_params", actionParams.toMap());
        plan.put("selected_planner_caps", actionParams.toMap());
        plan.put("source_checkpoint_identity", sourceIdentity.toMap());
        plan.put("selected_object", selectedObject);
        plan.put("replication_type", replicationType);
        plan.put("sink_clusters", partition.sinkClusters());
        plan.put("selected_replica_count", selectedReplicaCount);
        plan.put("selected_sink_group_count", partition.sinkClusters().size());
        plan.put("placement_targets", placementTargets);
        plan.put("partition_evidence", partitionEvidence);
        plan.put("reason_tags", reasonTags);
        putPlacementBucketSummaryFields(plan);
        for (Map.Entry<String, Object> entry : plannerMetadata.entrySet()) {
            plan.put(entry.getKey(), entry.getValue());
        }
        plan.put("scope_digest", prefixedSha256("replication-scope-sha256", replicationScopeData(plan)));
        plan.put("plan_digest", replicationPlanDigest(jsonValue(plan, false)));
        return jsonValue(plan, false);
    }

    public static boolean preferShortConeForPlanner(
        int coneCellCount,
        boolean lutReplicationAllowed,
        boolean coneEvidenceOk
    ) {
        return coneEvidenceOk && coneCellCount >= 1;
    }

    private static Map<String, Object> replicationScopeData(Map<String, Object> plan) {
        Map<String, Object> scope = new LinkedHashMap<>();
        for (String key : List.of(
            "recipe",
            "recipe_version",
            "action_id",
            "preset_ref",
            "replication_type",
            "selected_object",
            "sink_clusters",
            "selected_replica_count",
            "selected_sink_group_count",
            "placement_targets",
            "partition_evidence",
            "source_checkpoint_identity",
            "selected_planner_caps",
            "reason_tags"
        )) {
            scope.put(key, plan.get(key));
        }
        Object caps = plan.get("selected_planner_caps");
        if (caps instanceof Map<?, ?> capMap) {
            scope.put("cluster_policy", capMap.get("cluster_policy"));
        }
        return scope;
    }

    private static Set<String> cellNameSet(Design design) {
        Set<String> names = new LinkedHashSet<>();
        for (Cell cell : design.getCells()) {
            names.add(cell.getName());
        }
        return names;
    }

    private static Set<String> netNameSet(Design design) {
        Set<String> names = new LinkedHashSet<>();
        for (Net net : design.getNets()) {
            names.add(net.getName());
        }
        return names;
    }

    private static SourceSafetyEvidence sourceSafetyEvidence(
        Net sourceNet,
        RecoveredSinkSet recoveredOriginalSinks
    ) {
        if (controlLike(sourceNet.getName())) {
            return SourceSafetyEvidence.broadControl(
                "control-like FF-driver source net rejected before replication: "
                    + sourceNet.getName()
            );
        }
        int controlSinkCount = 0;
        for (String logicalPin : recoveredOriginalSinks.logicalPins) {
            if (isControlLogicalSinkPin(logicalPin)) {
                controlSinkCount++;
            }
        }
        if (
            controlSinkCount > 0
                && controlSinkCount * 2 >= recoveredOriginalSinks.logicalPins.size()
        ) {
            return SourceSafetyEvidence.broadControl(
                "FF-driver source net drives a dominant control-pin sink set: control_sinks="
                    + controlSinkCount
                    + " total_sinks="
                    + recoveredOriginalSinks.logicalPins.size()
            );
        }
        return SourceSafetyEvidence.safe();
    }

    private static String validateReplicationSourceDriver(
        Design design,
        Net sourceNet,
        Cell sourceCell,
        ReplicationApplyPlan plan
    ) {
        LogicalPin driverPin = LogicalPin.from(plan.driverPin);
        if (driverPin == null) {
            return "replication driver_pin is not a logical cell/pin: " + plan.driverPin;
        }
        if (!driverPin.cellName.equals(plan.sourceCellName)) {
            return "replication driver_pin cell does not match selected source_cell";
        }
        String expectedOutputPin = outputPinNameForCell(sourceCell);
        if (!driverPin.pinName.equals(expectedOutputPin)) {
            return plan.replicationType + " requires driver_pin on " + expectedOutputPin;
        }
        String drivenNet = connectedNetNameStrict(
            design,
            driverPin.cellName,
            driverPin.pinName
        );
        if (!plan.sourceNetName.equals(drivenNet)) {
            return "replication driver_pin does not drive selected source_net";
        }
        SitePinInst physicalSource = sourceNet.getSource();
        if (physicalSource == null || !physicalSource.isOutPin()) {
            return "selected source_net has no physical output source pin";
        }
        if (sourceCell.getSiteInst() == null
            || !sourceCell.getSiteInst().equals(physicalSource.getSiteInst())) {
            return "selected source_cell is not the physical driver site for source_net";
        }
        return null;
    }

    private static String controlledFfClonePreconditionError(
        Design design,
        Net sourceNet,
        Cell sourceCell,
        ReplicationApplyPlan plan,
        ReplicationActionParams actionParams,
        RecoveredSinkSet recoveredOriginalSinks,
        EcotoolsPreconditionCache ecotoolsPreconditionCache
    ) {
        return FfControlledCloneApplier.controlledFfClonePreconditionError(
            design,
            sourceNet,
            sourceCell,
            plan.replicationType,
            plan.selectedReplicaCount,
            plan.placementTargets,
            plan.sinkGroups,
            actionParams.onlyUseEmptySites,
            isSupportedFlipFlop(sourceCell),
            ecotoolsPreconditionCache.precondition(design),
            plan.plannerScoreComponents,
            (target, replicaSinkPins) -> controlledFfPlacementTargetError(
                design,
                sourceCell,
                target,
                actionParams,
                recoveredOriginalSinks,
                replicaSinkPins
            )
        );
    }

    private static ReplicationChangeSet applyControlledFfCloneReplication(
        Design design,
        Net sourceNet,
        Cell sourceCell,
        ReplicationApplyPlan plan,
        ReplicationActionParams actionParams,
        RecoveredSinkSet recoveredOriginalSinks,
        SourceSafetyEvidence sourceSafety,
        EcotoolsPreconditionCache ecotoolsPreconditionCache
    ) {
        ControlledFfCloneResult result = FfControlledCloneApplier.applyControlledFfCloneReplication(
            design,
            sourceNet,
            sourceCell,
            plan.replicationType,
            plan.sourceCellName,
            plan.sourceNetName,
            plan.driverPin,
            plan.selectedReplicaCount,
            plan.selectedPlannerCaps.clusterPolicy,
            plan.placementTargets,
            plan.sinkGroups,
            recoveredOriginalSinks,
            plan.replicationType.equals(FF_DRIVER_FANOUT_REPLICATION),
            (moveDesign, sinkGroups, groupId, netName) -> moveSinkGroupToNet(
                moveDesign,
                sinkGroups,
                groupId,
                netName,
                ecotoolsPreconditionCache
            )
        );
        return new ReplicationChangeSet(
            design,
            plan.replicationType,
            "controlled_ff_clone_v1",
            sourceNet.getName(),
            result.sourcePrimitiveType,
            sourcePhysicalDriverPin(sourceNet),
            sourceSafety.isBroadControl,
            result.replicaCells,
            result.replicaCells,
            result.replicaNets,
            result.changedNets,
            result.originalSinks,
            result.sinkPartition,
            result.sinkRepartition,
            result.preservedBoundaryPins,
            result.variantProof,
            "ff_clone",
            result.evidenceError
        );
    }

    private static ReplicationChangeSet applyLutCellReplication(
        Design design,
        Net sourceNet,
        Cell sourceCell,
        ReplicationApplyPlan plan,
        ReplicationActionParams actionParams,
        RecoveredSinkSet recoveredOriginalSinks,
        SourceSafetyEvidence sourceSafety,
        EcotoolsPreconditionCache ecotoolsPreconditionCache
    ) {
        return ReplicationChangeSet.fromTacticResult(
            com.fpl26.rw.edit.lut.LutCellReplication.applyLutCellReplication(
                design,
                sourceNet,
                sourceCell,
                plan.replicationType,
                plan.driverPin,
                plan.selectedReplicaCount,
                plan.sinkGroups,
                plan.placementTargets,
                plan.selectedPlannerCaps.clusterPolicy,
                actionParams.onlyUseEmptySites,
                recoveredOriginalSinks,
                sourceSafety.isBroadControl,
                ecotoolsPreconditionCache.precondition(design),
                plan.plannerScoreComponents,
                (moveDesign, sinkGroups, groupId, netName) -> moveSinkGroupToNet(
                    moveDesign,
                    sinkGroups,
                    groupId,
                    netName,
                    ecotoolsPreconditionCache
                )
            )
        );
    }

    private static ReplicationChangeSet applyShortConeReplication(
        Design design,
        Net sourceNet,
        Cell sourceCell,
        ReplicationApplyPlan plan,
        ReplicationActionParams actionParams,
        RecoveredSinkSet recoveredOriginalSinks,
        SourceSafetyEvidence sourceSafety,
        EcotoolsPreconditionCache ecotoolsPreconditionCache
    ) {
        return ReplicationChangeSet.fromTacticResult(
            ShortConeReplication.applyShortConeReplication(
                design,
                sourceNet,
                sourceCell,
                plan.replicationType,
                plan.driverPin,
                plan.selectedReplicaCount,
                plan.sinkGroups,
                plan.placementTargets,
                plan::placementTargetForSource,
                plan.selectedPlannerCaps.clusterPolicy,
                actionParams.onlyUseEmptySites,
                actionParams.maxConeCells,
                actionParams.maxConeDepth,
                plan.declaredConeCellCount,
                plan.declaredConeDepth,
                plan.declaredConeCells,
                recoveredOriginalSinks,
                sourceSafety.isBroadControl,
                ecotoolsPreconditionCache.precondition(design),
                plan.plannerScoreComponents,
                (moveDesign, sinkGroups, groupId, netName) -> moveSinkGroupToNet(
                    moveDesign,
                    sinkGroups,
                    groupId,
                    netName,
                    ecotoolsPreconditionCache
                )
            )
        );
    }

    private static ReplicationChangeSet applyEquivalentDriverRewire(
        Design design,
        Net sourceNet,
        Cell sourceCell,
        ReplicationApplyPlan plan,
        RecoveredSinkSet recoveredOriginalSinks,
        SourceSafetyEvidence sourceSafety,
        EcotoolsPreconditionCache ecotoolsPreconditionCache
    ) {
        return ReplicationChangeSet.fromTacticResult(
            EquivalentDriverRewire.applyEquivalentDriverRewire(
                design,
                sourceNet,
                sourceCell,
                plan.replicationType,
                plan.sourceCellName,
                plan.driverPin,
                plan.alternativeDriverCellName,
                plan.alternativeNetName,
                plan.alternativeDriverPin,
                plan.sinkGroups,
                plan.selectedPlannerCaps.clusterPolicy,
                plan.selectedPlannerCaps.repairMode,
                recoveredOriginalSinks,
                sourceSafety.isBroadControl,
                ecotoolsPreconditionCache.precondition(design),
                plan.plannerScoreComponents,
                (moveDesign, sinkGroups, groupId, netName) -> moveSinkGroupToNet(
                    moveDesign,
                    sinkGroups,
                    groupId,
                    netName,
                    ecotoolsPreconditionCache
                )
            )
        );
    }

    private static final class EcotoolsPreconditionCache {
        private static final String POLICY = "apply_scoped_loaded_design_identity_v1";

        private final Design design;
        private final CheckpointIdentityRequest sourceIdentity;
        private boolean computed = false;
        private boolean invalidatedAfterMutation = false;
        private String cachedResult = null;
        private int hits = 0;
        private int misses = 0;
        private long scanNanos = 0L;

        private EcotoolsPreconditionCache(
            Design design,
            CheckpointIdentityRequest sourceIdentity
        ) {
            this.design = design;
            this.sourceIdentity = sourceIdentity;
        }

        private String precondition(Design requestedDesign) {
            if (requestedDesign == null || requestedDesign != design) {
                misses++;
                long startedNanos = System.nanoTime();
                String result = ecotoolsTopologyEditPrecondition(requestedDesign);
                scanNanos += Math.max(0L, System.nanoTime() - startedNanos);
                return result;
            }
            if (computed && !invalidatedAfterMutation) {
                hits++;
                return cachedResult;
            }
            misses++;
            long startedNanos = System.nanoTime();
            String result = ecotoolsTopologyEditPrecondition(requestedDesign);
            scanNanos += Math.max(0L, System.nanoTime() - startedNanos);
            if (!invalidatedAfterMutation) {
                cachedResult = result;
                computed = true;
            }
            return result;
        }

        private void invalidateAfterMutation() {
            invalidatedAfterMutation = true;
        }

        private Map<String, Object> toMap() {
            Map<String, Object> evidence = new LinkedHashMap<>();
            evidence.put("ecotools_precondition_cache_policy", POLICY);
            evidence.put("ecotools_precondition_cache_hits", hits);
            evidence.put("ecotools_precondition_cache_misses", misses);
            evidence.put("ecotools_precondition_scan_ms", scanNanos / 1_000_000.0);
            evidence.put(
                "ecotools_precondition_cached_result",
                cachedResult == null ? "ok" : cachedResult
            );
            evidence.put(
                "ecotools_precondition_invalidated_after_mutation",
                invalidatedAfterMutation
            );
            evidence.put(
                "ecotools_precondition_design_identity",
                sourceIdentity == null ? "" : sourceIdentity.sha256
            );
            evidence.put("ecotools_precondition_design_object_id", System.identityHashCode(design));
            return evidence;
        }
    }

    private static String ecotoolsTopologyEditPrecondition(Design design) {
        if (design == null || design.getNetlist() == null) {
            return "ECOTools topology edit requires a loaded EDIF netlist";
        }
        try {
            Map<EDIFCell, Integer> nonPrimitiveInstantiationCount = new LinkedHashMap<>();
            for (EDIFLibrary library : design.getNetlist().getLibraries()) {
                if (library == null) {
                    continue;
                }
                for (EDIFCell parentCell : library.getCells()) {
                    if (parentCell == null) {
                        continue;
                    }
                    for (EDIFCellInst childInst : parentCell.getCellInsts()) {
                        if (childInst == null || childInst.getCellType() == null) {
                            continue;
                        }
                        EDIFCell childType = childInst.getCellType();
                        if (isEcotoolsSharedDefinitionExempt(childType)) {
                            continue;
                        }
                        nonPrimitiveInstantiationCount.merge(childType, 1, Integer::sum);
                    }
                }
            }
            for (Map.Entry<EDIFCell, Integer> entry : nonPrimitiveInstantiationCount.entrySet()) {
                EDIFCell cell = entry.getKey();
                int observedCount = Math.max(entry.getValue(), cell.getNonHierInstantiationCount());
                if (observedCount > 1) {
                    return "EDIF netlist is not unfolded/uniqueified for ECOTools: non-leaf cell "
                        + cell.getName()
                        + " has "
                        + observedCount
                        + " non-hierarchical instantiations";
                }
            }
            return null;
        } catch (RuntimeException exc) {
            return "ECOTools topology edit could not prove EDIF netlist uniqueness: "
                + exc.getMessage();
        }
    }

    private static boolean isEcotoolsSharedDefinitionExempt(EDIFCell cell) {
        if (cell == null) {
            return true;
        }
        EDIFLibrary library = cell.getLibrary();
        return cell.isLeafCellOrBlackBox()
            || (library != null && library.isHDIPrimitivesLibrary());
    }

    private static String unsupportedReplicationPrimitiveReason(
        ReplicationApplyPlan plan,
        Cell sourceCell
    ) {
        if (plan.replicationType.equals(FF_DRIVER_FANOUT_REPLICATION)) {
            return isSupportedFlipFlop(sourceCell)
                ? null
                : "ff_driver_fanout_replication_v1 requires a supported flip-flop driver";
        }
        if (plan.replicationType.equals(LUT_CELL_REPLICATION)) {
            return isSupportedLutCell(sourceCell)
                ? null
                : "lut_cell_replication_v1 rejects unsupported RAM/DSP/BRAM/clock/control primitives before mutation";
        }
        if (plan.replicationType.equals(EQUIVALENT_DRIVER_REWIRE)) {
            return isSupportedLutCell(sourceCell)
                ? null
                : "equivalent_driver_rewire_v1 requires a supported combinational LUT driver";
        }
        if (plan.replicationType.equals(SHORT_CONE_REPLICATION)) {
            return isSupportedLutCell(sourceCell)
                ? null
                : "short_cone_replication_v1 supports only bounded combinational LUT cone roots in seam 5";
        }
        return "unsupported replication primitive";
    }

    private static String outputPinNameForCell(Cell cell) {
        return isSupportedFlipFlop(cell) ? "Q" : "O";
    }

    private static String sourcePhysicalDriverPin(Net sourceNet) {
        SitePinInst source = sourceNet == null ? null : sourceNet.getSource();
        return source == null ? null : source.getName();
    }

    private static void moveSinkGroupToNet(
        Design design,
        List<SinkGroup> sinkGroups,
        String groupId,
        String targetNetName
    ) {
        String ecotoolsPrecondition = ecotoolsTopologyEditPrecondition(design);
        if (ecotoolsPrecondition != null) {
            throw new IllegalStateException(
                ECOTOOLS_TOPOLOGY_PRECONDITION_FAILED + ": " + ecotoolsPrecondition
            );
        }
        moveSinkGroupToNetUnchecked(design, sinkGroups, groupId, targetNetName);
    }

    private static void moveSinkGroupToNet(
        Design design,
        List<SinkGroup> sinkGroups,
        String groupId,
        String targetNetName,
        EcotoolsPreconditionCache ecotoolsPreconditionCache
    ) {
        String ecotoolsPrecondition = ecotoolsPreconditionCache.precondition(design);
        if (ecotoolsPrecondition != null) {
            throw new IllegalStateException(
                ECOTOOLS_TOPOLOGY_PRECONDITION_FAILED + ": " + ecotoolsPrecondition
            );
        }
        moveSinkGroupToNetUnchecked(design, sinkGroups, groupId, targetNetName);
    }

    private static void moveSinkGroupToNetUnchecked(
        Design design,
        List<SinkGroup> sinkGroups,
        String groupId,
        String targetNetName
    ) {
        Net targetNet = design.getNet(targetNetName);
        if (targetNet == null) {
            throw new IllegalArgumentException("target net not found for sink reassignment: " + targetNetName);
        }
        for (SinkGroup group : sinkGroups) {
            if (!group.groupId.equals(groupId)) {
                continue;
            }
            List<String> logicalPinsToMove = new ArrayList<>();
            for (String logicalPin : group.sinkPins) {
                LogicalPin sinkPin = LogicalPin.from(logicalPin);
                if (sinkPin == null) {
                    throw new IllegalArgumentException("cannot parse sink pin: " + logicalPin);
                }
                Cell sinkCell = design.getCell(sinkPin.cellName);
                if (sinkCell == null) {
                    throw new IllegalArgumentException("sink cell not found: " + sinkPin.cellName);
                }
                logicalPinsToMove.add(logicalPin);
            }
            if (logicalPinsToMove.isEmpty()) {
                continue;
            }
            Map<Net, Set<SitePinInst>> deferredRemovals = new LinkedHashMap<>();
            ECOTools.disconnectNetPath(design, logicalPinsToMove, deferredRemovals);
            ECOTools.connectNet(
                design,
                List.of(targetNet.getName() + " " + String.join(" ", logicalPinsToMove)),
                deferredRemovals
            );
        }
    }

    public static String equivalentAlternativeNetSafetyErrorFromFacts(
        String sourceNetName,
        String alternativeNetName,
        boolean sameAsSource,
        boolean staticNet,
        boolean clockNet,
        boolean fixedRoute
    ) {
        return EquivalentDriverRewire.equivalentAlternativeNetSafetyErrorFromFacts(
            sourceNetName,
            alternativeNetName,
            sameAsSource,
            staticNet,
            clockNet,
            fixedRoute
        );
    }

    public static String unsafeShortConeBoundaryNetReasonFromFacts(
        String sourcePin,
        String boundaryNetName,
        boolean staticNet,
        boolean clockNet,
        boolean fixedRoute,
        int fanout,
        int sinkPinCount
    ) {
        return ShortConeReplication.unsafeShortConeBoundaryNetReasonFromFacts(
            sourcePin,
            boundaryNetName,
            staticNet,
            clockNet,
            fixedRoute,
            fanout,
            sinkPinCount
        );
    }

    private static void putCriticalPathFallbackEvidence(
        Map<String, Object> components,
        CriticalNetEvidenceView evidence,
        ReplicationActionParams actionParams
    ) {
        if (components == null || evidence == null) {
            return;
        }
        double slackNs = evidence.criticalPathSlackNs();
        double slackDeficitPs = Math.max(0.0, evidence.criticalPathSlackDeficitPs());
        double marginPs = actionParams == null
            ? 150.0
            : Math.max(1.0, actionParams.timingEstimateStrongUnfavorableMarginPs);
        double fallbackPenalty = Math.min(1.0, slackDeficitPs / marginPs);
        Map<String, Object> rankEvidence = new LinkedHashMap<>();
        rankEvidence.put("critical_path_index", evidence.criticalPathIndex());
        rankEvidence.put(
            "critical_path_slack_ns",
            Double.isFinite(slackNs) ? roundedSignedMetric(slackNs) : null
        );
        rankEvidence.put(
            "critical_path_slack_deficit_ps",
            roundedMetric(slackDeficitPs)
        );
        rankEvidence.put(
            "normalization_margin_ps",
            roundedMetric(marginPs)
        );
        rankEvidence.put(
            "fallback_penalty",
            roundedMetric(fallbackPenalty)
        );
        rankEvidence.put(
            "model",
            "critical_path_slack_deficit_over_strong_unfavorable_margin_v1"
        );
        components.put("critical_path_index", evidence.criticalPathIndex());
        components.put(
            "critical_path_slack_ns",
            Double.isFinite(slackNs) ? roundedSignedMetric(slackNs) : null
        );
        components.put(
            "critical_path_slack_deficit_ps",
            roundedMetric(slackDeficitPs)
        );
        components.put(
            "cross_tactic_critical_path_fallback_penalty",
            roundedMetric(fallbackPenalty)
        );
        components.put(
            "cross_tactic_critical_path_fallback_penalty_model",
            "critical_path_slack_deficit_over_strong_unfavorable_margin_v1"
        );
        components.put("critical_path_rank_evidence", rankEvidence);
        putPlanningRootEvidence(components, evidence);
    }

    private static void putPlanningRootEvidence(
        Map<String, Object> components,
        CriticalNetEvidenceView evidence
    ) {
        if (components == null || evidence == null) {
            return;
        }
        Map<String, Object> planningRootEvidence = evidence.planningRootEvidence();
        if (planningRootEvidence == null || planningRootEvidence.isEmpty()) {
            return;
        }
        components.putAll(planningRootEvidence);
    }

    private static double roundedMetric(double value) {
        if (!Double.isFinite(value)) {
            return 0.0;
        }
        return Math.round(Math.max(0.0, value) * 1000000.0) / 1000000.0;
    }

    private String recoverSourceAfterReplicationFailure(CheckpointIdentityRequest sourceIdentity) {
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

    private static final class ReplicationApplyPlan {
        private final String actionId;
        private final CheckpointIdentityRequest sourceCheckpointIdentity;
        private final ReplicationActionParams normalizedActionParams;
        private final ReplicationActionParams selectedPlannerCaps;
        private final String replicationType;
        private final String sourceObjectKind;
        private final String sourceCellName;
        private final String sourceNetName;
        private final String driverPin;
        private final String alternativeDriverCellName;
        private final String alternativeNetName;
        private final String alternativeDriverPin;
        private final String coneRootName;
        private final int declaredConeCellCount;
        private final int declaredConeDepth;
        private final List<String> declaredConeCells;
        private final int selectedReplicaCount;
        private final List<SinkGroup> sinkGroups;
        private final List<PlacementTarget> placementTargets;
        private final List<String> originalSinkPins;
        private final List<String> reasonTags;
        private final Map<String, Object> plannerScoreComponents;

        private ReplicationApplyPlan(
            String actionId,
            CheckpointIdentityRequest sourceCheckpointIdentity,
            ReplicationActionParams normalizedActionParams,
            ReplicationActionParams selectedPlannerCaps,
            String replicationType,
            String sourceObjectKind,
            String sourceCellName,
            String sourceNetName,
            String driverPin,
            String alternativeDriverCellName,
            String alternativeNetName,
            String alternativeDriverPin,
            String coneRootName,
            int declaredConeCellCount,
            int declaredConeDepth,
            List<String> declaredConeCells,
            int selectedReplicaCount,
            List<SinkGroup> sinkGroups,
            List<PlacementTarget> placementTargets,
            List<String> originalSinkPins,
            List<String> reasonTags,
            Map<String, Object> plannerScoreComponents
        ) {
            this.actionId = actionId;
            this.sourceCheckpointIdentity = sourceCheckpointIdentity;
            this.normalizedActionParams = normalizedActionParams;
            this.selectedPlannerCaps = selectedPlannerCaps;
            this.replicationType = replicationType;
            this.sourceObjectKind = sourceObjectKind;
            this.sourceCellName = sourceCellName;
            this.sourceNetName = sourceNetName;
            this.driverPin = driverPin;
            this.alternativeDriverCellName = alternativeDriverCellName;
            this.alternativeNetName = alternativeNetName;
            this.alternativeDriverPin = alternativeDriverPin;
            this.coneRootName = coneRootName;
            this.declaredConeCellCount = declaredConeCellCount;
            this.declaredConeDepth = declaredConeDepth;
            this.declaredConeCells = declaredConeCells;
            this.selectedReplicaCount = selectedReplicaCount;
            this.sinkGroups = sinkGroups;
            this.placementTargets = placementTargets;
            this.originalSinkPins = originalSinkPins;
            this.reasonTags = reasonTags;
            this.plannerScoreComponents = new LinkedHashMap<>(plannerScoreComponents);
        }

        private static ReplicationApplyPlan fromJson(String planJson) {
            String actionId = JsonSupport.requiredStringField(planJson, "action_id");
            CheckpointIdentityRequest sourceCheckpointIdentity = CheckpointIdentityRequest.fromJson(
                JsonSupport.requiredObjectField(planJson, "source_checkpoint_identity")
            );
            ReplicationActionParams normalizedActionParams = ReplicationActionParams.fromJson(
                JsonSupport.requiredObjectField(planJson, "normalized_action_params")
            );
            ReplicationActionParams selectedPlannerCaps = ReplicationActionParams.fromJson(
                JsonSupport.requiredObjectField(planJson, "selected_planner_caps")
            );
            String selectedObjectJson = JsonSupport.requiredObjectField(planJson, "selected_object");
            String sourceCellName = JsonSupport.optionalStringField(selectedObjectJson, "source_cell");
            if (sourceCellName.isEmpty()) {
                sourceCellName = JsonSupport.requiredStringField(selectedObjectJson, "logical_name");
            }
            String sinkArray = JsonSupport.requiredArrayField(planJson, "sink_clusters");
            List<String> sinkObjects = JsonSupport.objectArrayItems(sinkArray);
            if (sinkObjects.isEmpty()) {
                throw new IllegalArgumentException("sink_clusters must be non-empty");
            }
            List<SinkGroup> groups = new ArrayList<>();
            for (int index = 0; index < sinkObjects.size(); index++) {
                groups.add(SinkGroup.fromJson(sinkObjects.get(index), index));
            }
            List<PlacementTarget> placementTargets = new ArrayList<>();
            String placementArray = JsonSupport.optionalArrayField(planJson, "placement_targets");
            if (!placementArray.isEmpty()) {
                List<String> placementObjects = JsonSupport.objectArrayItems(placementArray);
                for (int index = 0; index < placementObjects.size(); index++) {
                    placementTargets.add(PlacementTarget.fromJson(placementObjects.get(index), index));
                }
            }
            int selectedGroupCount = JsonSupport.optionalIntField(
                planJson,
                "selected_sink_group_count",
                groups.size()
            );
            if (selectedGroupCount != groups.size()) {
                throw new IllegalArgumentException("selected_sink_group_count must match sink_clusters");
            }
            List<String> originalPins = new ArrayList<>();
            String partitionEvidenceJson = JsonSupport.optionalObjectField(
                planJson,
                "partition_evidence"
            );
            if (!partitionEvidenceJson.isEmpty()) {
                String originalArray = JsonSupport.optionalArrayField(
                    partitionEvidenceJson,
                    "original_sink_pins"
                );
                if (!originalArray.isEmpty()) {
                    originalPins.addAll(JsonSupport.stringArrayField(
                        partitionEvidenceJson,
                        "original_sink_pins"
                    ));
                }
            }
            if (originalPins.isEmpty()) {
                for (SinkGroup group : groups) {
                    originalPins.addAll(group.sinkPins);
                }
            }
            return new ReplicationApplyPlan(
                actionId,
                sourceCheckpointIdentity,
                normalizedActionParams,
                selectedPlannerCaps,
                JsonSupport.requiredStringField(planJson, "replication_type"),
                JsonSupport.requiredStringField(selectedObjectJson, "source_object_kind"),
                sourceCellName,
                JsonSupport.requiredStringField(selectedObjectJson, "source_net"),
                JsonSupport.requiredStringField(selectedObjectJson, "driver_pin"),
                JsonSupport.optionalStringField(selectedObjectJson, "alternative_driver"),
                JsonSupport.optionalStringField(selectedObjectJson, "alternative_net"),
                JsonSupport.optionalStringField(selectedObjectJson, "alternative_driver_pin"),
                JsonSupport.optionalStringField(selectedObjectJson, "cone_root"),
                JsonSupport.optionalIntField(selectedObjectJson, "cone_cell_count", -1),
                JsonSupport.optionalIntField(selectedObjectJson, "cone_depth", -1),
                optionalStringArrayField(selectedObjectJson, "cone_cells"),
                JsonSupport.requiredIntField(planJson, "selected_replica_count"),
                groups,
                placementTargets,
                uniqueStrings(originalPins),
                JsonSupport.stringArrayField(planJson, "reason_tags"),
                optionalObjectMapField(planJson, "planner_score_components")
            );
        }

        private String contractError(
            String requestActionId,
            CheckpointIdentityRequest requestSourceIdentity,
            ReplicationActionParams requestActionParams
        ) {
            if (!actionId.equals(requestActionId)) {
                return "replication_plan.action_id does not match request action_id";
            }
            if (!sourceCheckpointIdentity.sameIdentity(requestSourceIdentity)) {
                return "replication_plan.source_checkpoint_identity does not match request source_checkpoint_identity";
            }
            if (!normalizedActionParams.sameSemantics(requestActionParams)) {
                return "replication_plan.normalized_action_params does not match request action_params";
            }
            if (!selectedPlannerCaps.sameSemantics(requestActionParams)) {
                return "replication_plan.selected_planner_caps does not match request action_params";
            }
            String replicaCountError = selectedReplicaCountError();
            if (replicaCountError != null) {
                return replicaCountError;
            }
            String shortConeError = shortConeContractError();
            if (shortConeError != null) {
                return shortConeError;
            }
            return null;
        }

        private String selectedReplicaCountError() {
            return ReplicationContracts.selectedReplicaCountError(
                replicationType,
                selectedReplicaCount
            );
        }

        private String shortConeContractError() {
            if (!replicationType.equals(SHORT_CONE_REPLICATION)) {
                return null;
            }
            if (coneRootName.isEmpty() || !coneRootName.equals(sourceCellName)) {
                return "short-cone selected_object.cone_root must match selected source_cell";
            }
            if (declaredConeCellCount <= 0 || declaredConeDepth <= 0) {
                return "short-cone cone_cell_count and cone_depth must be positive";
            }
            if (declaredConeCellCount > selectedPlannerCaps.maxConeCells) {
                return "short-cone cone_cell_count exceeds max_cone_cells";
            }
            if (declaredConeDepth > selectedPlannerCaps.maxConeDepth) {
                return "short-cone cone_depth exceeds max_cone_depth";
            }
            int requiredPlacementTargets = selectedReplicaCount * declaredConeCellCount;
            if (placementTargets.size() < requiredPlacementTargets) {
                return "short-cone placement_targets must cover selected_replica_count * cone_cell_count";
            }
            Set<String> expectedReplicaIds = new LinkedHashSet<>();
            for (int index = 0; index < selectedReplicaCount; index++) {
                expectedReplicaIds.add("replica_" + index);
            }
            for (PlacementTarget target : placementTargets) {
                if (target.replicaId.isEmpty()
                    || target.coneCopyId.isEmpty()
                    || target.coneCellId.isEmpty()
                    || target.sourceCell.isEmpty()
                    || target.site.isEmpty()
                    || target.bel.isEmpty()) {
                    return "short-cone placement_targets must include replica_id, cone_copy_id, cone_cell_id, source_cell, site, and bel";
                }
                if (!expectedReplicaIds.contains(target.replicaId)
                    || !target.replicaId.equals(target.coneCopyId)) {
                    return "short-cone placement_targets cone_copy_id must match selected replica_id";
                }
            }
            if (!declaredConeCells.isEmpty()) {
                if (declaredConeCells.size() != declaredConeCellCount) {
                    return "short-cone cone_cells length must match cone_cell_count";
                }
                if (!declaredConeCells.contains(sourceCellName)) {
                    return "short-cone cone_cells must include cone_root";
                }
                Set<String> placementPairs = new LinkedHashSet<>();
                for (String coneCell : declaredConeCells) {
                    int targetCount = 0;
                    for (PlacementTarget target : placementTargets) {
                        if (coneCell.equals(target.sourceCell)) {
                            targetCount++;
                            placementPairs.add(target.replicaId + "\n" + coneCell);
                        }
                    }
                    if (targetCount < selectedReplicaCount) {
                        return "short-cone placement_targets must include each cone_cells source_cell for every selected replica";
                    }
                }
                for (String replicaId : expectedReplicaIds) {
                    for (String coneCell : declaredConeCells) {
                        if (!placementPairs.contains(replicaId + "\n" + coneCell)) {
                            return "short-cone placement_targets must include every cone cell in every selected cone copy";
                        }
                    }
                }
            }
            return null;
        }

        private String shortConeEvidenceMismatch(ShortConeModel cone) {
            if (!replicationType.equals(SHORT_CONE_REPLICATION)) {
                return null;
            }
            if (cone.cellCount() != declaredConeCellCount) {
                return "short-cone discovered cone_cell_count does not match plan";
            }
            if (cone.depth != declaredConeDepth) {
                return "short-cone discovered cone_depth does not match plan";
            }
            if (!declaredConeCells.isEmpty()
                && !new LinkedHashSet<>(declaredConeCells).equals(new LinkedHashSet<>(cone.cellNames()))) {
                return "short-cone discovered cone_cells do not match plan";
            }
            return null;
        }

        private PlacementTarget placementTargetForSource(String sourceCellName, int fallbackIndex) {
            for (PlacementTarget target : placementTargets) {
                if (!target.sourceCell.isEmpty() && target.sourceCell.equals(sourceCellName)) {
                    return target;
                }
            }
            if (fallbackIndex >= 0 && fallbackIndex < placementTargets.size()) {
                return placementTargets.get(fallbackIndex);
            }
            return null;
        }

        private String partitionCoverageError(List<String> actualOriginalSinkPins) {
            String replicaCountError = selectedReplicaCountError();
            if (replicaCountError != null) {
                return replicaCountError;
            }
            String shortConeError = shortConeContractError();
            if (shortConeError != null) {
                return shortConeError;
            }
            return ReplicationContracts.partitionCoverageError(
                originalSinkPins,
                sinkGroups,
                actualOriginalSinkPins
            );
        }

        private List<String> sinkPinsForGroup(String groupId) {
            for (SinkGroup group : sinkGroups) {
                if (group.groupId.equals(groupId)) {
                    return group.sinkPins;
                }
            }
            return List.of();
        }

        private List<String> reasonTags() {
            return reasonTags.isEmpty()
                ? List.of("rw_source_identity_revalidated")
                : reasonTags;
        }

        private Map<String, Object> sourceObject(ReplicationChangeSet changes) {
            Map<String, Object> source = new LinkedHashMap<>();
            source.put("source_object_kind", sourceObjectKind);
            source.put("source_cell", sourceCellName);
            source.put("source_net", sourceNetName);
            source.put("logical_driver", driverPin);
            source.put("driver_pin", driverPin);
            source.put("physical_driver_site_pin", changes.sourcePhysicalDriverPin);
            source.put("primitive_type", changes.sourcePrimitiveType);
            source.put("is_clock", false);
            source.put("is_static", false);
            source.put("is_constant", false);
            source.put("is_unresolved", false);
            source.put("is_broad_control", changes.sourceIsBroadControl);
            return source;
        }

        private List<Map<String, Object>> originalSinks() {
            List<Map<String, Object>> sinks = new ArrayList<>();
            for (String pin : originalSinkPins) {
                Map<String, Object> sink = new LinkedHashMap<>();
                sink.put("logical_pin", pin);
                sink.put("physical_site_pin", null);
                sink.put("timing_path_indexes", List.of());
                sinks.add(sink);
            }
            return sinks;
        }

        private List<Map<String, Object>> sinkPartition(ReplicationChangeSet changes) {
            List<Map<String, Object>> partition = new ArrayList<>();
            for (int index = 0; index < sinkGroups.size(); index++) {
                SinkGroup group = sinkGroups.get(index);
                int replicaIndex = replicaIndexForGroup(group.groupId, index);
                Map<String, Object> item = new LinkedHashMap<>();
                item.put("group_id", group.groupId);
                item.put(
                    "driver",
                    replicaIndex >= 0
                        ? changes.replicaDriverPin(replicaIndex)
                        : driverPin
                );
                item.put("sink_logical_pins", group.sinkPins);
                item.put("centroid", null);
                item.put("region", null);
                item.put("timing_summary", null);
                partition.add(item);
            }
            return partition;
        }

        private static int replicaIndexForGroup(String groupId, int groupPosition) {
            if (groupId.startsWith("replica_")) {
                try {
                    return Integer.parseInt(groupId.substring("replica_".length()));
                } catch (NumberFormatException ignored) {
                    return Math.max(0, groupPosition - 1);
                }
            }
            return groupPosition == 0 ? -1 : groupPosition - 1;
        }
    }

    private static List<CriticalNetEvidence> deduplicatedCriticalNetEvidence(
        List<String> criticalPathObjects,
        double worstSlackNs,
        PlannerDiagnostics diagnostics
    ) {
        Map<String, CriticalNetEvidence> evidenceByScope = new LinkedHashMap<>();
        int rawEvidenceCount = 0;
        int duplicateScopeCount = 0;
        if (criticalPathObjects != null) {
            for (String pathJson : criticalPathObjects) {
                for (CriticalNetEvidence evidence : CriticalNetEvidence.fromPathJson(
                    pathJson,
                    worstSlackNs
                )) {
                    rawEvidenceCount++;
                    String scopeKey = criticalNetExplorationScopeKey(evidence);
                    CriticalNetEvidence existing = evidenceByScope.get(scopeKey);
                    if (existing == null) {
                        evidenceByScope.put(scopeKey, evidence);
                        continue;
                    }
                    duplicateScopeCount++;
                    if (preferCriticalNetEvidence(evidence, existing)) {
                        evidenceByScope.put(scopeKey, evidence);
                    }
                }
            }
        }
        if (diagnostics != null) {
            diagnostics.recordCriticalNetEvidenceDedup(
                rawEvidenceCount,
                evidenceByScope.size(),
                duplicateScopeCount
            );
        }
        return new ArrayList<>(evidenceByScope.values());
    }

    private static String criticalNetExplorationScopeKey(CriticalNetEvidence evidence) {
        if (evidence == null) {
            return "";
        }
        return evidence.sourceCellName()
            + "|"
            + evidence.netName()
            + "|"
            + evidence.sourcePinName()
            + "|"
            + evidence.sinkPinName();
    }

    private static boolean preferCriticalNetEvidence(
        CriticalNetEvidence candidate,
        CriticalNetEvidence incumbent
    ) {
        if (candidate == null) {
            return false;
        }
        if (incumbent == null) {
            return true;
        }
        double candidateSlack = candidate.criticalPathSlackNs();
        double incumbentSlack = incumbent.criticalPathSlackNs();
        if (Double.isFinite(candidateSlack) && !Double.isFinite(incumbentSlack)) {
            return true;
        }
        if (Double.isFinite(candidateSlack) && Double.isFinite(incumbentSlack)) {
            double slackDelta = candidateSlack - incumbentSlack;
            if (slackDelta < -1e-9) {
                return true;
            }
            if (Math.abs(slackDelta) <= 1e-9) {
                int candidateIndex = candidate.criticalPathIndex();
                int incumbentIndex = incumbent.criticalPathIndex();
                return candidateIndex > 0
                    && (incumbentIndex <= 0 || candidateIndex < incumbentIndex);
            }
        }
        return false;
    }

    private static final class CriticalPathTouchIndex {
        private final Map<String, Integer> netTouchCounts;
        private final Set<String> sinkPins;
        private final Set<String> sourcePins;
        private final Set<String> cells;

        private CriticalPathTouchIndex(
            Map<String, Integer> netTouchCounts,
            Set<String> sinkPins,
            Set<String> sourcePins,
            Set<String> cells
        ) {
            this.netTouchCounts = netTouchCounts;
            this.sinkPins = sinkPins;
            this.sourcePins = sourcePins;
            this.cells = cells;
        }

        private static CriticalPathTouchIndex fromPathObjects(List<String> pathObjects) {
            Map<String, Integer> netTouchCounts = new LinkedHashMap<>();
            Set<String> sinkPins = new LinkedHashSet<>();
            Set<String> sourcePins = new LinkedHashSet<>();
            Set<String> cells = new LinkedHashSet<>();
            if (pathObjects != null) {
                for (String pathJson : pathObjects) {
                    for (String netName : optionalStringArray(pathJson, "nets")) {
                        if (!netName.isEmpty()) {
                            netTouchCounts.put(
                                netName,
                                netTouchCounts.getOrDefault(netName, 0) + 1
                            );
                        }
                    }
                    for (String pin : optionalStringArray(pathJson, "net_source_pins")) {
                        if (!pin.isEmpty()) {
                            sourcePins.add(pin);
                            String cellName = logicalCellName(pin);
                            if (!cellName.isEmpty()) {
                                cells.add(cellName);
                            }
                        }
                    }
                    for (String pin : optionalStringArray(pathJson, "net_sink_pins")) {
                        if (!pin.isEmpty()) {
                            sinkPins.add(pin);
                            String cellName = logicalCellName(pin);
                            if (!cellName.isEmpty()) {
                                cells.add(cellName);
                            }
                        }
                    }
                    for (String cell : optionalStringArray(pathJson, "cells")) {
                        if (!cell.isEmpty()) {
                            cells.add(cell);
                        }
                    }
                }
            }
            return new CriticalPathTouchIndex(
                netTouchCounts,
                sinkPins,
                sourcePins,
                cells
            );
        }

        private boolean isEmpty() {
            return netTouchCounts.isEmpty()
                && sinkPins.isEmpty()
                && sourcePins.isEmpty()
                && cells.isEmpty();
        }

        private int netTouchCount(Net net) {
            return net == null ? 0 : netTouchCounts.getOrDefault(net.getName(), 0);
        }

        private int sinkPinTouchCount(Collection<String> pins) {
            if (pins == null || pins.isEmpty() || sinkPins.isEmpty()) {
                return 0;
            }
            int count = 0;
            for (String pin : pins) {
                if (sinkPins.contains(pin)) {
                    count++;
                }
            }
            return count;
        }

        private static List<String> optionalStringArray(String json, String fieldName) {
            if (json == null || json.isEmpty()) {
                return List.of();
            }
            try {
                return JsonSupport.stringArrayField(json, fieldName);
            } catch (IllegalArgumentException exc) {
                return List.of();
            }
        }

        private static String logicalCellName(String logicalPin) {
            LogicalPin parsed = LogicalPin.from(logicalPin);
            return parsed == null ? "" : parsed.cellName;
        }
    }

    private static final class SiteFootprint {
        private final boolean valid;
        private final double minX;
        private final double maxX;
        private final double minY;
        private final double maxY;
        private final int pointCount;

        private SiteFootprint(
            boolean valid,
            double minX,
            double maxX,
            double minY,
            double maxY,
            int pointCount
        ) {
            this.valid = valid;
            this.minX = minX;
            this.maxX = maxX;
            this.minY = minY;
            this.maxY = maxY;
            this.pointCount = pointCount;
        }

        private static SiteFootprint empty() {
            return new SiteFootprint(false, 0.0, 0.0, 0.0, 0.0, 0);
        }

        private static SiteFootprint fromNet(Net net) {
            SiteFootprint footprint = empty();
            if (net == null) {
                return footprint;
            }
            footprint = footprint.include(PlacementSearch.SitePoint.fromSitePin(net.getSource()));
            if (net.getSinkPins() != null) {
                for (SitePinInst pin : net.getSinkPins()) {
                    footprint = footprint.include(PlacementSearch.SitePoint.fromSitePin(pin));
                }
            }
            return footprint;
        }

        private static SiteFootprint fromSourcePin(Net net) {
            if (net == null) {
                return empty();
            }
            return empty().include(PlacementSearch.SitePoint.fromSitePin(net.getSource()));
        }

        private static SiteFootprint fromSinkPins(
            Collection<String> pins,
            Map<String, SinkSiteEvidence> sinkSiteEvidence
        ) {
            SiteFootprint footprint = empty();
            if (pins == null || sinkSiteEvidence == null) {
                return footprint;
            }
            for (String pin : pins) {
                footprint = footprint.include(
                    PlacementSearch.SitePoint.fromEvidence(sinkSiteEvidence.get(pin))
                );
            }
            return footprint;
        }

        private SiteFootprint union(SiteFootprint other) {
            if (other == null || !other.valid) {
                return this;
            }
            if (!valid) {
                return other;
            }
            return new SiteFootprint(
                true,
                Math.min(minX, other.minX),
                Math.max(maxX, other.maxX),
                Math.min(minY, other.minY),
                Math.max(maxY, other.maxY),
                pointCount + other.pointCount
            );
        }

        private SiteFootprint include(PlacementSearch.SitePoint point) {
            if (point == null || !point.hasValue()) {
                return this;
            }
            if (!valid) {
                return new SiteFootprint(true, point.x, point.x, point.y, point.y, 1);
            }
            return new SiteFootprint(
                true,
                Math.min(minX, point.x),
                Math.max(maxX, point.x),
                Math.min(minY, point.y),
                Math.max(maxY, point.y),
                pointCount + 1
            );
        }

        private int outsideCount(
            Collection<String> pins,
            Map<String, SinkSiteEvidence> sinkSiteEvidence
        ) {
            if (!valid || pins == null || sinkSiteEvidence == null) {
                return 0;
            }
            int count = 0;
            for (String pin : pins) {
                PlacementSearch.SitePoint point = PlacementSearch.SitePoint.fromEvidence(
                    sinkSiteEvidence.get(pin)
                );
                if (point.hasValue() && !contains(point)) {
                    count++;
                }
            }
            return count;
        }

        private boolean contains(PlacementSearch.SitePoint point) {
            return valid
                && point != null
                && point.hasValue()
                && point.x >= minX
                && point.x <= maxX
                && point.y >= minY
                && point.y <= maxY;
        }

        private double span() {
            return valid ? roundedSignedMetric((maxX - minX) + (maxY - minY)) : 0.0;
        }
    }

    private static final class CriticalNetEvidence implements CriticalNetEvidenceView {
        private final String netName;
        private final String sourcePinName;
        private final String sinkPinName;
        private final String sourceCellName;
        private final int criticalPathIndex;
        private final double criticalPathSlackNs;
        private final double criticalPathSlackDeficitPs;
        private final Map<String, Object> planningRootEvidence;

        private CriticalNetEvidence(
            String netName,
            String sourcePinName,
            String sinkPinName,
            int criticalPathIndex,
            double criticalPathSlackNs,
            double criticalPathSlackDeficitPs
        ) {
            this(
                netName,
                sourcePinName,
                sinkPinName,
                criticalPathIndex,
                criticalPathSlackNs,
                criticalPathSlackDeficitPs,
                Map.of()
            );
        }

        private CriticalNetEvidence(
            String netName,
            String sourcePinName,
            String sinkPinName,
            int criticalPathIndex,
            double criticalPathSlackNs,
            double criticalPathSlackDeficitPs,
            Map<String, Object> planningRootEvidence
        ) {
            this.netName = netName;
            this.sourcePinName = sourcePinName;
            this.sinkPinName = sinkPinName;
            LogicalPin sourcePin = LogicalPin.from(sourcePinName);
            this.sourceCellName = sourcePin == null ? "" : sourcePin.cellName;
            this.criticalPathIndex = Math.max(0, criticalPathIndex);
            this.criticalPathSlackNs = criticalPathSlackNs;
            this.criticalPathSlackDeficitPs = Math.max(
                0.0,
                Double.isFinite(criticalPathSlackDeficitPs)
                    ? criticalPathSlackDeficitPs
                    : 0.0
            );
            this.planningRootEvidence = planningRootEvidence == null
                ? Map.of()
                : Collections.unmodifiableMap(new LinkedHashMap<>(planningRootEvidence));
        }

        private static List<CriticalNetEvidence> fromPathJson(
            String pathJson,
            double worstSlackNs
        ) {
            try {
                List<String> nets = JsonSupport.stringArrayField(pathJson, "nets");
                List<String> sourcePins = JsonSupport.stringArrayField(pathJson, "net_source_pins");
                List<String> sinkPins = JsonSupport.stringArrayField(pathJson, "net_sink_pins");
                int pathIndex = JsonSupport.optionalIntField(pathJson, "path_index", 0);
                double pathSlackNs = optionalDoubleField(pathJson, "slack_ns", Double.NaN);
                double slackDeficitPs =
                    Double.isFinite(pathSlackNs) && Double.isFinite(worstSlackNs)
                        ? Math.max(0.0, (pathSlackNs - worstSlackNs) * 1000.0)
                        : 0.0;
                List<CriticalNetEvidence> evidence = new ArrayList<>();
                int count = Math.min(nets.size(), Math.min(sourcePins.size(), sinkPins.size()));
                for (int index = 0; index < count; index++) {
                    if (!nets.get(index).isEmpty()
                        && !sourcePins.get(index).isEmpty()
                        && !sinkPins.get(index).isEmpty()) {
                        evidence.add(new CriticalNetEvidence(
                            nets.get(index),
                            sourcePins.get(index),
                            sinkPins.get(index),
                            pathIndex,
                            pathSlackNs,
                            slackDeficitPs
                        ));
                    }
                }
                return evidence;
            } catch (IllegalArgumentException exc) {
                return List.of();
            }
        }

        private static double worstSlackNs(List<String> pathObjects) {
            double worst = Double.POSITIVE_INFINITY;
            if (pathObjects == null) {
                return Double.NaN;
            }
            for (String pathJson : pathObjects) {
                double slack = optionalDoubleField(pathJson, "slack_ns", Double.NaN);
                if (Double.isFinite(slack)) {
                    worst = Math.min(worst, slack);
                }
            }
            return Double.isFinite(worst) ? worst : Double.NaN;
        }

        private static double optionalDoubleField(
            String json,
            String fieldName,
            double defaultValue
        ) {
            try {
                return JsonSupport.requiredDoubleField(json, fieldName);
            } catch (IllegalArgumentException exc) {
                return defaultValue;
            }
        }

        @Override
        public String netName() {
            return netName;
        }

        @Override
        public String sourcePinName() {
            return sourcePinName;
        }

        @Override
        public String sinkPinName() {
            return sinkPinName;
        }

        @Override
        public String sourceCellName() {
            return sourceCellName;
        }

        @Override
        public int criticalPathIndex() {
            return criticalPathIndex;
        }

        @Override
        public double criticalPathSlackNs() {
            return criticalPathSlackNs;
        }

        @Override
        public double criticalPathSlackDeficitPs() {
            return criticalPathSlackDeficitPs;
        }

        @Override
        public Map<String, Object> planningRootEvidence() {
            return planningRootEvidence;
        }

        private CriticalNetEvidence withPlanningRoot(PlanningRoot root) {
            if (root == null) {
                return this;
            }
            return new CriticalNetEvidence(
                netName,
                sourcePinName,
                sinkPinName,
                criticalPathIndex,
                criticalPathSlackNs,
                criticalPathSlackDeficitPs,
                root.candidateEvidenceMap()
            );
        }
    }

    private static final class PlanningRootCostSnapshot {
        private final PlanningRootCostProfile profile;
        private final long startedNanos;
        private final int candidateObjectPoolCount;
        private final int rejectedCount;
        private final int controlledFfCandidatesEvaluated;
        private final int controlledFfCandidatesAccepted;
        private final int controlledFfCandidatesRejected;
        private final int controlledFfRawPartitions;
        private final int controlledFfOrientedPartitions;
        private final int controlledFfBoundedPartitions;
        private final int controlledFfSinkPartitionsEvaluated;
        private final int controlledFfPlacementFrontierGenerated;
        private final int controlledFfPlacementFrontierValid;
        private final int controlledFfPlacementFrontierKept;
        private final int controlledFfPlacementFrontierDroppedDominated;
        private final int controlledFfPlacementFrontierDroppedCap;
        private final int controlledFfExactDuplicatePlanDeduped;
        private final int controlledFfStreamingStopped;
        private final int controlledFfStreamingSkippedAlternatives;
        private final Map<String, Integer> controlledFfStreamingStopReasons;
        private final int controlledFfStreamingEvidenceSize;
        private final int controlledFfAssessmentCalls;
        private final long controlledFfAssessmentNanos;
        private final int controlledFfFeasibilityChecks;
        private final int controlledFfFeasibilityRejected;
        private final Map<String, Integer> controlledFfRejectionsByReason;
        private final Map<String, Integer> controlledFfFeasibilityRejectionsByReason;
        private final int controlledFfFeasibilityEvidenceSize;
        private final int lutCandidatesEvaluated;
        private final int lutCandidatesAccepted;
        private final int lutCandidatesRejected;
        private final int shortConeCandidatesEvaluated;
        private final int shortConeCandidatesAccepted;
        private final int shortConeCandidatesRejected;
        private final int equivalentDriverCandidatesAccepted;

        private PlanningRootCostSnapshot(
            PlanningRootCostProfile profile,
            PlannerDiagnostics diagnostics
        ) {
            this.profile = profile;
            this.startedNanos = System.nanoTime();
            this.candidateObjectPoolCount = diagnostics.candidateObjectPoolCount;
            this.rejectedCount = diagnostics.totalRejectedCount();
            this.controlledFfCandidatesEvaluated =
                diagnostics.controlledFfCandidatesEvaluated;
            this.controlledFfCandidatesAccepted =
                diagnostics.controlledFfCandidatesAccepted;
            this.controlledFfCandidatesRejected =
                diagnostics.controlledFfCandidatesRejected;
            this.controlledFfRawPartitions = diagnostics.controlledFfRawPartitions;
            this.controlledFfOrientedPartitions =
                diagnostics.controlledFfOrientedPartitions;
            this.controlledFfBoundedPartitions = diagnostics.controlledFfBoundedPartitions;
            this.controlledFfSinkPartitionsEvaluated =
                diagnostics.controlledFfSinkPartitionsEvaluated;
            this.controlledFfPlacementFrontierGenerated =
                diagnostics.controlledFfPlacementFrontierGenerated;
            this.controlledFfPlacementFrontierValid =
                diagnostics.controlledFfPlacementFrontierValid;
            this.controlledFfPlacementFrontierKept =
                diagnostics.controlledFfPlacementFrontierKept;
            this.controlledFfPlacementFrontierDroppedDominated =
                diagnostics.controlledFfPlacementFrontierDroppedDominated;
            this.controlledFfPlacementFrontierDroppedCap =
                diagnostics.controlledFfPlacementFrontierDroppedCap;
            this.controlledFfExactDuplicatePlanDeduped =
                diagnostics.controlledFfExactDuplicatePlanDeduped;
            this.controlledFfStreamingStopped = diagnostics.controlledFfStreamingStopped;
            this.controlledFfStreamingSkippedAlternatives =
                diagnostics.controlledFfStreamingSkippedAlternatives;
            this.controlledFfStreamingStopReasons =
                new LinkedHashMap<>(diagnostics.controlledFfStreamingStopReasons);
            this.controlledFfStreamingEvidenceSize =
                diagnostics.controlledFfStreamingEvidence.size();
            this.controlledFfAssessmentCalls = diagnostics.controlledFfAssessmentCalls;
            this.controlledFfAssessmentNanos = diagnostics.controlledFfAssessmentNanos;
            this.controlledFfFeasibilityChecks =
                diagnostics.controlledFfFeasibilityChecks;
            this.controlledFfFeasibilityRejected =
                diagnostics.controlledFfFeasibilityRejected;
            this.controlledFfRejectionsByReason =
                new LinkedHashMap<>(diagnostics.controlledFfRejectionsByReason);
            this.controlledFfFeasibilityRejectionsByReason =
                new LinkedHashMap<>(diagnostics.controlledFfFeasibilityRejectionsByReason);
            this.controlledFfFeasibilityEvidenceSize =
                diagnostics.controlledFfFeasibilityEvidence.size();
            this.lutCandidatesEvaluated = diagnostics.lutCandidatesEvaluated;
            this.lutCandidatesAccepted = diagnostics.lutCandidatesAccepted;
            this.lutCandidatesRejected = diagnostics.lutCandidatesRejected;
            this.shortConeCandidatesEvaluated = diagnostics.shortConeCandidatesEvaluated;
            this.shortConeCandidatesAccepted = diagnostics.shortConeCandidatesAccepted;
            this.shortConeCandidatesRejected = diagnostics.shortConeCandidatesRejected;
            this.equivalentDriverCandidatesAccepted =
                diagnostics.equivalentDriverCandidatesAccepted;
        }
    }

    private static final class PlanningRootCostProfile {
        private final String rootKey;
        private final Map<String, Object> rootEvidence;
        private int visits = 0;
        private int orderedEvidenceCount = 0;
        private long runtimeNanos = 0L;
        private int candidateObjectDelta = 0;
        private int rejectedDelta = 0;
        private int controlledFfEvaluated = 0;
        private int controlledFfAccepted = 0;
        private int controlledFfRejected = 0;
        private int controlledFfRawPartitions = 0;
        private int controlledFfOrientedPartitions = 0;
        private int controlledFfBoundedPartitions = 0;
        private int controlledFfSinkPartitionsEvaluated = 0;
        private int controlledFfPlacementFrontierGenerated = 0;
        private int controlledFfPlacementFrontierValid = 0;
        private int controlledFfPlacementFrontierKept = 0;
        private int controlledFfPlacementFrontierDroppedDominated = 0;
        private int controlledFfPlacementFrontierDroppedCap = 0;
        private int controlledFfExactDuplicatePlanDeduped = 0;
        private int controlledFfStreamingStopped = 0;
        private int controlledFfStreamingSkippedAlternatives = 0;
        private final Map<String, Integer> controlledFfStreamingStopReasons =
            new LinkedHashMap<>();
        private final List<Map<String, Object>> controlledFfStreamingEvidence =
            new ArrayList<>();
        private int controlledFfAssessmentCalls = 0;
        private long controlledFfAssessmentNanos = 0L;
        private int controlledFfFeasibilityChecks = 0;
        private int controlledFfFeasibilityRejected = 0;
        private final Map<String, Integer> controlledFfRejectionsByReason =
            new LinkedHashMap<>();
        private final Map<String, Integer> controlledFfFeasibilityRejectionsByReason =
            new LinkedHashMap<>();
        private final List<Map<String, Object>> controlledFfFeasibilityEvidence =
            new ArrayList<>();
        private int lutEvaluated = 0;
        private int lutAccepted = 0;
        private int lutRejected = 0;
        private int shortConeEvaluated = 0;
        private int shortConeAccepted = 0;
        private int shortConeRejected = 0;
        private int equivalentDriverAccepted = 0;
        private int finalCandidatePoolCount = 0;
        private double bestCandidateScore = Double.NEGATIVE_INFINITY;
        private final Set<String> tacticAttempts = new LinkedHashSet<>();
        private final Set<String> finalCandidateTactics = new LinkedHashSet<>();

        private PlanningRootCostProfile(PlanningRoot root) {
            Map<String, Object> evidence = root == null
                ? Map.of()
                : root.candidateEvidenceMap();
            this.rootEvidence = new LinkedHashMap<>(evidence);
            this.rootKey = String.valueOf(
                this.rootEvidence.getOrDefault("planning_root_key", "")
            );
        }

        private void beginVisit(PlanningRoot root) {
            visits++;
            orderedEvidenceCount += root == null
                ? 0
                : root.orderedEvidenceForPlanning().size();
        }

        private void finishVisit(
            PlanningRootCostSnapshot snapshot,
            PlannerDiagnostics diagnostics
        ) {
            runtimeNanos += Math.max(0L, System.nanoTime() - snapshot.startedNanos);
            candidateObjectDelta += Math.max(
                0,
                diagnostics.candidateObjectPoolCount - snapshot.candidateObjectPoolCount
            );
            rejectedDelta += Math.max(0, diagnostics.totalRejectedCount() - snapshot.rejectedCount);
            int ffEval = Math.max(
                0,
                diagnostics.controlledFfCandidatesEvaluated
                    - snapshot.controlledFfCandidatesEvaluated
            );
            int ffAccepted = Math.max(
                0,
                diagnostics.controlledFfCandidatesAccepted
                    - snapshot.controlledFfCandidatesAccepted
            );
            int ffRejected = Math.max(
                0,
                diagnostics.controlledFfCandidatesRejected
                    - snapshot.controlledFfCandidatesRejected
            );
            controlledFfRawPartitions += Math.max(
                0,
                diagnostics.controlledFfRawPartitions - snapshot.controlledFfRawPartitions
            );
            controlledFfOrientedPartitions += Math.max(
                0,
                diagnostics.controlledFfOrientedPartitions
                    - snapshot.controlledFfOrientedPartitions
            );
            controlledFfBoundedPartitions += Math.max(
                0,
                diagnostics.controlledFfBoundedPartitions
                    - snapshot.controlledFfBoundedPartitions
            );
            controlledFfSinkPartitionsEvaluated += Math.max(
                0,
                diagnostics.controlledFfSinkPartitionsEvaluated
                    - snapshot.controlledFfSinkPartitionsEvaluated
            );
            controlledFfPlacementFrontierGenerated += Math.max(
                0,
                diagnostics.controlledFfPlacementFrontierGenerated
                    - snapshot.controlledFfPlacementFrontierGenerated
            );
            controlledFfPlacementFrontierValid += Math.max(
                0,
                diagnostics.controlledFfPlacementFrontierValid
                    - snapshot.controlledFfPlacementFrontierValid
            );
            controlledFfPlacementFrontierKept += Math.max(
                0,
                diagnostics.controlledFfPlacementFrontierKept
                    - snapshot.controlledFfPlacementFrontierKept
            );
            controlledFfPlacementFrontierDroppedDominated += Math.max(
                0,
                diagnostics.controlledFfPlacementFrontierDroppedDominated
                    - snapshot.controlledFfPlacementFrontierDroppedDominated
            );
            controlledFfPlacementFrontierDroppedCap += Math.max(
                0,
                diagnostics.controlledFfPlacementFrontierDroppedCap
                    - snapshot.controlledFfPlacementFrontierDroppedCap
            );
            controlledFfExactDuplicatePlanDeduped += Math.max(
                0,
                diagnostics.controlledFfExactDuplicatePlanDeduped
                    - snapshot.controlledFfExactDuplicatePlanDeduped
            );
            controlledFfStreamingStopped += Math.max(
                0,
                diagnostics.controlledFfStreamingStopped
                    - snapshot.controlledFfStreamingStopped
            );
            controlledFfStreamingSkippedAlternatives += Math.max(
                0,
                diagnostics.controlledFfStreamingSkippedAlternatives
                    - snapshot.controlledFfStreamingSkippedAlternatives
            );
            mergeCounterDelta(
                controlledFfStreamingStopReasons,
                diagnostics.controlledFfStreamingStopReasons,
                snapshot.controlledFfStreamingStopReasons
            );
            appendStreamingEvidenceDelta(
                diagnostics.controlledFfStreamingEvidence,
                snapshot.controlledFfStreamingEvidenceSize
            );
            controlledFfAssessmentCalls += Math.max(
                0,
                diagnostics.controlledFfAssessmentCalls
                    - snapshot.controlledFfAssessmentCalls
            );
            controlledFfAssessmentNanos += Math.max(
                0L,
                diagnostics.controlledFfAssessmentNanos
                    - snapshot.controlledFfAssessmentNanos
            );
            controlledFfFeasibilityChecks += Math.max(
                0,
                diagnostics.controlledFfFeasibilityChecks
                    - snapshot.controlledFfFeasibilityChecks
            );
            controlledFfFeasibilityRejected += Math.max(
                0,
                diagnostics.controlledFfFeasibilityRejected
                    - snapshot.controlledFfFeasibilityRejected
            );
            mergeCounterDelta(
                controlledFfRejectionsByReason,
                diagnostics.controlledFfRejectionsByReason,
                snapshot.controlledFfRejectionsByReason
            );
            mergeCounterDelta(
                controlledFfFeasibilityRejectionsByReason,
                diagnostics.controlledFfFeasibilityRejectionsByReason,
                snapshot.controlledFfFeasibilityRejectionsByReason
            );
            appendFeasibilityEvidenceDelta(
                diagnostics.controlledFfFeasibilityEvidence,
                snapshot.controlledFfFeasibilityEvidenceSize
            );
            int lutEval = Math.max(
                0,
                diagnostics.lutCandidatesEvaluated - snapshot.lutCandidatesEvaluated
            );
            int lutAccept = Math.max(
                0,
                diagnostics.lutCandidatesAccepted - snapshot.lutCandidatesAccepted
            );
            int lutReject = Math.max(
                0,
                diagnostics.lutCandidatesRejected - snapshot.lutCandidatesRejected
            );
            int shortEval = Math.max(
                0,
                diagnostics.shortConeCandidatesEvaluated
                    - snapshot.shortConeCandidatesEvaluated
            );
            int shortAccept = Math.max(
                0,
                diagnostics.shortConeCandidatesAccepted
                    - snapshot.shortConeCandidatesAccepted
            );
            int shortReject = Math.max(
                0,
                diagnostics.shortConeCandidatesRejected
                    - snapshot.shortConeCandidatesRejected
            );
            int edAccept = Math.max(
                0,
                diagnostics.equivalentDriverCandidatesAccepted
                    - snapshot.equivalentDriverCandidatesAccepted
            );
            controlledFfEvaluated += ffEval;
            controlledFfAccepted += ffAccepted;
            controlledFfRejected += ffRejected;
            lutEvaluated += lutEval;
            lutAccepted += lutAccept;
            lutRejected += lutReject;
            shortConeEvaluated += shortEval;
            shortConeAccepted += shortAccept;
            shortConeRejected += shortReject;
            equivalentDriverAccepted += edAccept;
            if (
                ffEval
                    + ffAccepted
                    + ffRejected
                    + controlledFfFeasibilityChecks
                    > 0
            ) {
                tacticAttempts.add(FF_DRIVER_FANOUT_REPLICATION);
            }
            if (lutEval + lutAccept + lutReject > 0) {
                tacticAttempts.add(LUT_CELL_REPLICATION);
            }
            if (shortEval + shortAccept + shortReject > 0) {
                tacticAttempts.add(SHORT_CONE_REPLICATION);
            }
            if (edAccept > 0) {
                tacticAttempts.add(EQUIVALENT_DRIVER_REWIRE);
            }
        }

        private void recordFinalCandidate(ReplicationCandidateEnvelope candidate) {
            if (candidate == null) {
                return;
            }
            finalCandidatePoolCount++;
            if (candidate.replicationType != null && !candidate.replicationType.isEmpty()) {
                finalCandidateTactics.add(candidate.replicationType);
            }
            if (Double.isFinite(candidate.plannerScore)) {
                bestCandidateScore = Math.max(bestCandidateScore, candidate.plannerScore);
            }
        }

        private Map<String, Object> toMap() {
            Map<String, Object> evidence = new LinkedHashMap<>(rootEvidence);
            evidence.put("visits", visits);
            evidence.put("ordered_evidence_count", orderedEvidenceCount);
            evidence.put(
                "runtime_ms",
                roundedMetric(PlannerDiagnostics.nanosToMillis(runtimeNanos))
            );
            evidence.put("candidate_object_delta", candidateObjectDelta);
            evidence.put("rejected_count_delta", rejectedDelta);
            evidence.put("candidate_count_generated", candidateCountGenerated());
            evidence.put("accepted_count", candidateCountGenerated());
            evidence.put("rejected_count", rejectedDelta);
            evidence.put("tactic_attempts", new ArrayList<>(tacticAttempts));
            evidence.put("ff_candidates_evaluated", controlledFfEvaluated);
            evidence.put("ff_candidates_accepted", controlledFfAccepted);
            evidence.put("ff_candidates_rejected", controlledFfRejected);
            evidence.put("ff_raw_partition_count", controlledFfRawPartitions);
            evidence.put("ff_oriented_partition_count", controlledFfOrientedPartitions);
            evidence.put("ff_bounded_partition_count", controlledFfBoundedPartitions);
            evidence.put(
                "ff_sink_partitions_evaluated",
                controlledFfSinkPartitionsEvaluated
            );
            evidence.put(
                "ff_placement_alternatives_generated",
                controlledFfPlacementFrontierGenerated
            );
            evidence.put(
                "ff_placement_alternatives_valid",
                controlledFfPlacementFrontierValid
            );
            evidence.put(
                "ff_placement_frontier_kept_count",
                controlledFfPlacementFrontierKept
            );
            evidence.put(
                "ff_placement_frontier_dropped_dominated_count",
                controlledFfPlacementFrontierDroppedDominated
            );
            evidence.put(
                "ff_placement_frontier_dropped_cap_count",
                controlledFfPlacementFrontierDroppedCap
            );
            evidence.put("ff_assessment_calls", controlledFfAssessmentCalls);
            evidence.put(
                "ff_assessment_ms",
                roundedMetric(
                    PlannerDiagnostics.nanosToMillis(controlledFfAssessmentNanos)
                )
            );
            evidence.put("ff_feasibility_check_count", controlledFfFeasibilityChecks);
            evidence.put("ff_feasibility_rejected_count", controlledFfFeasibilityRejected);
            evidence.put(
                "ff_feasibility_status",
                controlledFfFeasibilityChecks <= 0
                    ? "not_run"
                    : controlledFfFeasibilityRejected > 0
                        ? "rejected"
                        : "accepted"
            );
            evidence.put(
                "ff_feasibility_rejections_by_reason",
                new LinkedHashMap<>(controlledFfFeasibilityRejectionsByReason)
            );
            Map.Entry<String, Integer> dominantFfFeasibilityRejection =
                dominantCounterEntry(controlledFfFeasibilityRejectionsByReason);
            evidence.put(
                "ff_feasibility_rejection_reason",
                dominantFfFeasibilityRejection == null
                    ? ""
                    : dominantFfFeasibilityRejection.getKey()
            );
            evidence.put(
                "ff_feasibility_rejection_count",
                dominantFfFeasibilityRejection == null
                    ? 0
                    : Math.max(0, dominantFfFeasibilityRejection.getValue())
            );
            evidence.put(
                "ff_feasibility_evidence",
                sampleMaps(controlledFfFeasibilityEvidence, 4)
            );
            evidence.put(
                "ff_exact_duplicate_plan_deduped_count",
                controlledFfExactDuplicatePlanDeduped
            );
            evidence.put("ff_streaming_policy", "best_first_value_threshold_v1");
            evidence.put("ff_streaming_stopped_count", controlledFfStreamingStopped);
            evidence.put(
                "ff_streaming_skipped_alternative_count",
                controlledFfStreamingSkippedAlternatives
            );
            evidence.put(
                "ff_streaming_stop_reasons",
                new LinkedHashMap<>(controlledFfStreamingStopReasons)
            );
            Map.Entry<String, Integer> dominantFfStreamingStop =
                dominantCounterEntry(controlledFfStreamingStopReasons);
            evidence.put(
                "ff_streaming_stopped",
                controlledFfStreamingStopped > 0
            );
            evidence.put(
                "ff_streaming_stop_reason",
                dominantFfStreamingStop == null ? "" : dominantFfStreamingStop.getKey()
            );
            evidence.put(
                "ff_streaming_evidence",
                sampleMaps(controlledFfStreamingEvidence, 4)
            );
            evidence.put(
                "ff_rejections_by_reason",
                new LinkedHashMap<>(controlledFfRejectionsByReason)
            );
            Map.Entry<String, Integer> dominantFfRejection =
                dominantCounterEntry(controlledFfRejectionsByReason);
            evidence.put(
                "ff_dominant_rejection_reason",
                dominantFfRejection == null ? "" : dominantFfRejection.getKey()
            );
            evidence.put(
                "ff_dominant_rejection_count",
                dominantFfRejection == null
                    ? 0
                    : Math.max(0, dominantFfRejection.getValue())
            );
            evidence.put("lut_candidates_evaluated", lutEvaluated);
            evidence.put("lut_candidates_accepted", lutAccepted);
            evidence.put("lut_candidates_rejected", lutRejected);
            evidence.put("short_cone_candidates_evaluated", shortConeEvaluated);
            evidence.put("short_cone_candidates_accepted", shortConeAccepted);
            evidence.put("short_cone_candidates_rejected", shortConeRejected);
            evidence.put("equivalent_driver_candidates_accepted", equivalentDriverAccepted);
            evidence.put("final_candidate_pool_count", finalCandidatePoolCount);
            evidence.put("contributed_to_final_candidate_pool", finalCandidatePoolCount > 0);
            evidence.put("final_candidate_tactics", new ArrayList<>(finalCandidateTactics));
            evidence.put(
                "best_candidate_score",
                Double.isFinite(bestCandidateScore)
                    ? roundedMetric(bestCandidateScore)
                    : null
            );
            return evidence;
        }

        private int candidateCountGenerated() {
            return controlledFfAccepted
                + lutAccepted
                + shortConeAccepted
                + equivalentDriverAccepted;
        }

        private static void mergeCounterDelta(
            Map<String, Integer> destination,
            Map<String, Integer> current,
            Map<String, Integer> baseline
        ) {
            if (destination == null || current == null || current.isEmpty()) {
                return;
            }
            for (Map.Entry<String, Integer> entry : current.entrySet()) {
                String key = entry.getKey();
                if (key == null || key.isEmpty()) {
                    continue;
                }
                int delta = Math.max(
                    0,
                    nonNegative(entry.getValue())
                        - nonNegative(baseline == null ? null : baseline.get(key))
                );
                if (delta <= 0) {
                    continue;
                }
                destination.put(key, destination.getOrDefault(key, 0) + delta);
            }
        }

        private void appendFeasibilityEvidenceDelta(
            List<Map<String, Object>> current,
            int baselineSize
        ) {
            if (current == null || current.isEmpty()) {
                return;
            }
            int start = Math.max(0, Math.min(baselineSize, current.size()));
            for (int index = start; index < current.size(); index++) {
                if (controlledFfFeasibilityEvidence.size() >= 4) {
                    break;
                }
                Map<String, Object> row = current.get(index);
                controlledFfFeasibilityEvidence.add(
                    row == null ? Map.of() : new LinkedHashMap<>(row)
                );
            }
        }

        private void appendStreamingEvidenceDelta(
            List<Map<String, Object>> current,
            int baselineSize
        ) {
            if (current == null || current.isEmpty()) {
                return;
            }
            int start = Math.max(0, Math.min(baselineSize, current.size()));
            for (int index = start; index < current.size(); index++) {
                if (controlledFfStreamingEvidence.size() >= 4) {
                    break;
                }
                Map<String, Object> row = current.get(index);
                controlledFfStreamingEvidence.add(
                    row == null ? Map.of() : new LinkedHashMap<>(row)
                );
            }
        }

        private static Map.Entry<String, Integer> dominantCounterEntry(
            Map<String, Integer> counts
        ) {
            if (counts == null || counts.isEmpty()) {
                return null;
            }
            Map.Entry<String, Integer> best = null;
            for (Map.Entry<String, Integer> entry : counts.entrySet()) {
                if (entry == null || entry.getKey() == null) {
                    continue;
                }
                if (
                    best == null
                        || nonNegative(entry.getValue()) > nonNegative(best.getValue())
                        || (
                            nonNegative(entry.getValue()) == nonNegative(best.getValue())
                                && entry.getKey().compareTo(best.getKey()) < 0
                        )
                ) {
                    best = entry;
                }
            }
            return best;
        }

        private static int nonNegative(Integer value) {
            return value == null ? 0 : Math.max(0, value);
        }
    }

    private static final class PlanningRootKey {
        private final String sourceCellName;
        private final String netName;
        private final String sourcePinName;
        private final String stableKey;

        private PlanningRootKey(
            String sourceCellName,
            String netName,
            String sourcePinName
        ) {
            this.sourceCellName = safeString(sourceCellName);
            this.netName = safeString(netName);
            this.sourcePinName = safeString(sourcePinName);
            this.stableKey =
                this.sourceCellName + "|" + this.netName + "|" + this.sourcePinName;
        }

        private static PlanningRootKey of(CriticalNetEvidence evidence) {
            return new PlanningRootKey(
                evidence == null ? "" : evidence.sourceCellName(),
                evidence == null ? "" : evidence.netName(),
                evidence == null ? "" : evidence.sourcePinName()
            );
        }

        private String stableKey() {
            return stableKey;
        }

        private Map<String, Object> toMap() {
            Map<String, Object> evidence = new LinkedHashMap<>();
            evidence.put("source_cell", sourceCellName);
            evidence.put("source_net", netName);
            evidence.put("source_pin", sourcePinName);
            evidence.put("planning_root_key", stableKey);
            return evidence;
        }

        private static String safeString(String value) {
            return value == null ? "" : value;
        }
    }

    private static final class PlanningRootFfFeedback {
        private final String policy;
        private final String status;
        private final String reason;
        private final double scoreAdjustment;
        private final boolean ffTacticEnabled;
        private final boolean sourceResolved;
        private final boolean sourceSupportedFf;
        private final boolean sourceNetDataLike;
        private final boolean criticalDataSinkCandidate;
        private final int dataSinkEvidenceCount;
        private final int controlSinkEvidenceCount;

        private PlanningRootFfFeedback(
            String status,
            String reason,
            double scoreAdjustment,
            boolean ffTacticEnabled,
            boolean sourceResolved,
            boolean sourceSupportedFf,
            boolean sourceNetDataLike,
            boolean criticalDataSinkCandidate,
            int dataSinkEvidenceCount,
            int controlSinkEvidenceCount
        ) {
            this.policy = PLANNING_ROOT_FF_FEEDBACK_POLICY;
            this.status = safeString(status);
            this.reason = safeString(reason);
            this.scoreAdjustment = scoreAdjustment;
            this.ffTacticEnabled = ffTacticEnabled;
            this.sourceResolved = sourceResolved;
            this.sourceSupportedFf = sourceSupportedFf;
            this.sourceNetDataLike = sourceNetDataLike;
            this.criticalDataSinkCandidate = criticalDataSinkCandidate;
            this.dataSinkEvidenceCount = Math.max(0, dataSinkEvidenceCount);
            this.controlSinkEvidenceCount = Math.max(0, controlSinkEvidenceCount);
        }

        private static PlanningRootFfFeedback from(
            Design design,
            PlanningRootKey key,
            List<CriticalNetEvidence> evidenceList,
            List<String> allowedReplicationTypes
        ) {
            boolean ffEnabled =
                allowedReplicationTypes != null
                    && allowedReplicationTypes.contains(FF_DRIVER_FANOUT_REPLICATION);
            if (!ffEnabled) {
                return new PlanningRootFfFeedback(
                    "not_applicable",
                    "ff_tactic_disabled",
                    0.0,
                    false,
                    false,
                    false,
                    false,
                    false,
                    0,
                    0
                );
            }
            if (design == null || key == null) {
                return new PlanningRootFfFeedback(
                    "uncertain",
                    "design_or_root_key_missing",
                    0.0,
                    true,
                    false,
                    false,
                    false,
                    false,
                    0,
                    0
                );
            }
            Cell sourceCell = design.getCell(key.sourceCellName);
            Net sourceNet = design.getNet(key.netName);
            boolean sourceResolved = sourceCell != null && sourceNet != null;
            if (!sourceResolved) {
                return new PlanningRootFfFeedback(
                    "uncertain",
                    "source_cell_or_net_unresolved",
                    0.0,
                    true,
                    false,
                    false,
                    false,
                    false,
                    0,
                    0
                );
            }
            boolean supportedFf = isSupportedFlipFlop(sourceCell);
            if (!supportedFf) {
                return new PlanningRootFfFeedback(
                    "not_applicable",
                    "source_not_supported_ff",
                    0.0,
                    true,
                    true,
                    false,
                    true,
                    false,
                    0,
                    0
                );
            }
            String netName = sourceNet.getName();
            boolean dataLikeNet =
                !sourceNet.isClockNet()
                    && !sourceNet.isStaticNet()
                    && !clockLike(netName)
                    && !staticLike(netName)
                    && !controlLike(netName);
            int dataSinkEvidenceCount = 0;
            int controlSinkEvidenceCount = 0;
            boolean nearCriticalDataSink = false;
            if (evidenceList != null) {
                for (CriticalNetEvidence evidence : evidenceList) {
                    if (evidence == null || safeString(evidence.sinkPinName()).isEmpty()) {
                        continue;
                    }
                    if (isControlLogicalSinkPin(evidence.sinkPinName())) {
                        controlSinkEvidenceCount++;
                        continue;
                    }
                    dataSinkEvidenceCount++;
                    if (
                        evidence.criticalPathIndex() == 1
                            || evidence.criticalPathSlackDeficitPs()
                                <= PLANNING_ROOT_TRUE_WORST_EPSILON_PS
                    ) {
                        nearCriticalDataSink = true;
                    }
                }
            }
            if (!dataLikeNet) {
                return new PlanningRootFfFeedback(
                    "rejected_hint",
                    "source_net_not_data_like",
                    -80.0,
                    true,
                    true,
                    true,
                    false,
                    nearCriticalDataSink,
                    dataSinkEvidenceCount,
                    controlSinkEvidenceCount
                );
            }
            if (dataSinkEvidenceCount <= 0) {
                return new PlanningRootFfFeedback(
                    "rejected_hint",
                    "no_data_sink_evidence",
                    -60.0,
                    true,
                    true,
                    true,
                    true,
                    false,
                    dataSinkEvidenceCount,
                    controlSinkEvidenceCount
                );
            }
            if (!nearCriticalDataSink) {
                return new PlanningRootFfFeedback(
                    "uncertain",
                    "data_sink_not_near_true_worst",
                    -10.0,
                    true,
                    true,
                    true,
                    true,
                    false,
                    dataSinkEvidenceCount,
                    controlSinkEvidenceCount
                );
            }
            double boost = Math.min(120.0, 40.0 + dataSinkEvidenceCount * 10.0);
            return new PlanningRootFfFeedback(
                "feasible_hint",
                "supported_ff_data_root_with_near_critical_sink",
                boost,
                true,
                true,
                true,
                true,
                true,
                dataSinkEvidenceCount,
                controlSinkEvidenceCount
            );
        }

        private Map<String, Object> toMap() {
            Map<String, Object> evidence = new LinkedHashMap<>();
            evidence.put("policy", policy);
            evidence.put("status", status);
            evidence.put("reason", reason);
            evidence.put("score_adjustment", roundedSignedMetric(scoreAdjustment));
            evidence.put("ff_tactic_enabled", ffTacticEnabled);
            evidence.put("source_resolved", sourceResolved);
            evidence.put("source_supported_ff", sourceSupportedFf);
            evidence.put("source_net_data_like", sourceNetDataLike);
            evidence.put("critical_data_sink_candidate", criticalDataSinkCandidate);
            evidence.put("data_sink_evidence_count", dataSinkEvidenceCount);
            evidence.put("control_sink_evidence_count", controlSinkEvidenceCount);
            return evidence;
        }

        private static PlanningRootFfFeedback notApplicable() {
            return new PlanningRootFfFeedback(
                "not_applicable",
                "",
                0.0,
                false,
                false,
                false,
                false,
                false,
                0,
                0
            );
        }

        private static String safeString(String value) {
            return value == null ? "" : value;
        }
    }

    private static final class PlanningRoot {
        private final PlanningRootKey key;
        private final List<CriticalNetEvidence> evidenceList;
        private final Set<String> criticalSinkPins;
        private final Set<Integer> pathIndicesTouched;
        private final double bestSlackNs;
        private final double bestSlackDeficitPs;
        private final boolean touchesPathIndexOne;
        private final boolean touchesTrueWorstPath;
        private final int nearCriticalPathCount;
        private final int sinkCount;
        private final PlanningRootFfFeedback ffFeedback;
        private final double cheapScore;
        private int rank = 0;
        private boolean selected = false;
        private String selectionReason = "";
        private String pruneReason = "";

        private PlanningRoot(
            PlanningRootKey key,
            List<CriticalNetEvidence> evidenceList,
            PlanningRootFfFeedback ffFeedback
        ) {
            this.key = key;
            this.ffFeedback = ffFeedback == null
                ? PlanningRootFfFeedback.notApplicable()
                : ffFeedback;
            List<CriticalNetEvidence> cleanEvidence = new ArrayList<>();
            if (evidenceList != null) {
                for (CriticalNetEvidence evidence : evidenceList) {
                    if (evidence != null) {
                        cleanEvidence.add(evidence);
                    }
                }
            }
            cleanEvidence.sort(ClusteredReplicationService::compareRootEvidence);
            this.evidenceList = Collections.unmodifiableList(cleanEvidence);
            LinkedHashSet<String> sinks = new LinkedHashSet<>();
            LinkedHashSet<Integer> paths = new LinkedHashSet<>();
            double bestSlack = Double.POSITIVE_INFINITY;
            double bestDeficit = Double.POSITIVE_INFINITY;
            boolean pathIndexOne = false;
            boolean trueWorst = false;
            for (CriticalNetEvidence evidence : cleanEvidence) {
                if (!safeString(evidence.sinkPinName()).isEmpty()) {
                    sinks.add(evidence.sinkPinName());
                }
                paths.add(evidence.criticalPathIndex());
                if (evidence.criticalPathIndex() == 1) {
                    pathIndexOne = true;
                }
                if (evidence.criticalPathSlackDeficitPs()
                    <= PLANNING_ROOT_TRUE_WORST_EPSILON_PS) {
                    trueWorst = true;
                }
                if (Double.isFinite(evidence.criticalPathSlackNs())) {
                    bestSlack = Math.min(bestSlack, evidence.criticalPathSlackNs());
                }
                if (Double.isFinite(evidence.criticalPathSlackDeficitPs())) {
                    bestDeficit = Math.min(bestDeficit, evidence.criticalPathSlackDeficitPs());
                }
            }
            this.criticalSinkPins = Collections.unmodifiableSet(sinks);
            this.pathIndicesTouched = Collections.unmodifiableSet(paths);
            this.bestSlackNs = Double.isFinite(bestSlack) ? bestSlack : Double.NaN;
            this.bestSlackDeficitPs = Double.isFinite(bestDeficit) ? bestDeficit : 0.0;
            this.touchesPathIndexOne = pathIndexOne;
            this.touchesTrueWorstPath = trueWorst;
            this.nearCriticalPathCount = nearCriticalPathCount(cleanEvidence);
            this.sinkCount = sinks.size();
            this.cheapScore = cheapScore();
        }

        private List<CriticalNetEvidence> orderedEvidenceForPlanning() {
            List<CriticalNetEvidence> ordered = new ArrayList<>();
            Set<String> seenSinkPins = new LinkedHashSet<>();
            for (CriticalNetEvidence evidence : evidenceList) {
                String sink = safeString(evidence.sinkPinName());
                if (!seenSinkPins.add(sink)) {
                    continue;
                }
                ordered.add(evidence);
                if (ordered.size() >= PLANNING_ROOT_MAX_EVIDENCE_PER_ROOT) {
                    break;
                }
            }
            return Collections.unmodifiableList(ordered);
        }

        private void markRank(int rank) {
            this.rank = Math.max(0, rank);
        }

        private void markSelected(String reason) {
            selected = true;
            selectionReason = safeString(reason);
            pruneReason = "";
        }

        private void markPruned(String reason) {
            selected = false;
            pruneReason = safeString(reason);
            selectionReason = "";
        }

        private Map<String, Object> toMap() {
            Map<String, Object> evidence = new LinkedHashMap<>(key.toMap());
            evidence.put("rank", rank);
            evidence.put("selected", selected);
            evidence.put("selection_reason", selectionReason);
            evidence.put("prune_reason", pruneReason);
            evidence.put("evidence_count", evidenceList.size());
            evidence.put("critical_sink_count", criticalSinkPins.size());
            evidence.put("critical_sink_pins", new ArrayList<>(criticalSinkPins));
            evidence.put("path_indices_touched", new ArrayList<>(pathIndicesTouched));
            evidence.put("best_slack_ns", bestSlackNs);
            evidence.put("best_slack_deficit_ps", bestSlackDeficitPs);
            evidence.put("touches_path_index_1", touchesPathIndexOne);
            evidence.put("touches_true_worst_path", touchesTrueWorstPath);
            evidence.put("near_critical_path_count", nearCriticalPathCount);
            evidence.put("sink_count", sinkCount);
            evidence.put("cheap_score", cheapScore);
            evidence.put("ff_feasibility_feedback", ffFeedback.toMap());
            return evidence;
        }

        private Map<String, Object> candidateEvidenceMap() {
            Map<String, Object> evidence = new LinkedHashMap<>();
            evidence.put("planning_root_key", key.stableKey());
            evidence.put("planning_root_source_cell", key.sourceCellName);
            evidence.put("planning_root_source_net", key.netName);
            evidence.put("planning_root_source_pin", key.sourcePinName);
            evidence.put("planning_root_rank", rank);
            evidence.put("planning_root_cheap_score", roundedMetric(cheapScore));
            evidence.put("planning_root_selection_reason", selectionReason);
            evidence.put("planning_root_evidence_count", evidenceList.size());
            evidence.put("planning_root_critical_sink_count", criticalSinkPins.size());
            evidence.put(
                "planning_root_best_slack_ns",
                Double.isFinite(bestSlackNs) ? roundedSignedMetric(bestSlackNs) : null
            );
            evidence.put("planning_root_best_slack_deficit_ps", roundedMetric(bestSlackDeficitPs));
            evidence.put("planning_root_touches_path_index_1", touchesPathIndexOne);
            evidence.put("planning_root_touches_true_worst_path", touchesTrueWorstPath);
            evidence.put("planning_root_ff_feedback_policy", ffFeedback.policy);
            evidence.put("planning_root_ff_feedback_status", ffFeedback.status);
            evidence.put("planning_root_ff_feedback_reason", ffFeedback.reason);
            evidence.put(
                "planning_root_ff_feedback_score_adjustment",
                roundedSignedMetric(ffFeedback.scoreAdjustment)
            );
            return evidence;
        }

        private int nearCriticalPathCount(List<CriticalNetEvidence> evidenceList) {
            LinkedHashSet<Integer> nearCriticalPaths = new LinkedHashSet<>();
            for (CriticalNetEvidence evidence : evidenceList) {
                if (evidence.criticalPathIndex() == 1
                    || evidence.criticalPathSlackDeficitPs()
                        <= PLANNING_ROOT_TRUE_WORST_EPSILON_PS) {
                    nearCriticalPaths.add(evidence.criticalPathIndex());
                }
            }
            return nearCriticalPaths.size();
        }

        private double cheapScore() {
            double score = 0.0;
            if (touchesPathIndexOne) {
                score += 1000.0;
            }
            if (touchesTrueWorstPath) {
                score += 750.0;
            }
            score += 100.0 / (1.0 + Math.max(0.0, bestSlackDeficitPs));
            score += Math.min(100.0, pathIndicesTouched.size() * 10.0);
            score += Math.min(50.0, criticalSinkPins.size() * 5.0);
            score += Math.min(25.0, evidenceList.size());
            score += ffFeedback.scoreAdjustment;
            return score;
        }

        private static String safeString(String value) {
            return value == null ? "" : value;
        }
    }

    private static final class PlanningRootSelection {
        private final String selectionPolicy;
        private final String generationPolicy;
        private final int rawCriticalPathCount;
        private final int rawBranchEvidenceCount;
        private final int dedupBranchScopeCount;
        private final int uniquePlanningRootCount;
        private final int eligibleFmaxFrontierRootCount;
        private final int selectedPlanningRootCount;
        private final int planningRootBudget;
        private final int prunedRootCount;
        private final int generationPolicySkippedRootCount;
        private final List<PlanningRoot> selectedRoots;
        private final List<PlanningRoot> prunedRoots;

        private PlanningRootSelection(
            String selectionPolicy,
            String generationPolicy,
            int rawCriticalPathCount,
            int rawBranchEvidenceCount,
            int dedupBranchScopeCount,
            int uniquePlanningRootCount,
            int eligibleFmaxFrontierRootCount,
            int planningRootBudget,
            List<PlanningRoot> selectedRoots,
            List<PlanningRoot> prunedRoots
        ) {
            this.selectionPolicy = safeString(selectionPolicy);
            this.generationPolicy = safeString(generationPolicy);
            this.rawCriticalPathCount = Math.max(0, rawCriticalPathCount);
            this.rawBranchEvidenceCount = Math.max(0, rawBranchEvidenceCount);
            this.dedupBranchScopeCount = Math.max(0, dedupBranchScopeCount);
            this.uniquePlanningRootCount = Math.max(0, uniquePlanningRootCount);
            this.eligibleFmaxFrontierRootCount = Math.max(0, eligibleFmaxFrontierRootCount);
            this.planningRootBudget = Math.max(0, planningRootBudget);
            this.selectedRoots = Collections.unmodifiableList(new ArrayList<>(selectedRoots));
            this.prunedRoots = Collections.unmodifiableList(new ArrayList<>(prunedRoots));
            this.selectedPlanningRootCount = this.selectedRoots.size();
            this.prunedRootCount = this.prunedRoots.size();
            int generationPolicySkipped = 0;
            for (PlanningRoot root : this.prunedRoots) {
                if ("planning_root_generation_policy_non_primary".equals(root.pruneReason)) {
                    generationPolicySkipped++;
                }
            }
            this.generationPolicySkippedRootCount = generationPolicySkipped;
        }

        private Map<String, Object> toMap() {
            Map<String, Object> evidence = new LinkedHashMap<>();
            evidence.put("selection_policy", selectionPolicy);
            evidence.put("planning_root_generation_policy", generationPolicy);
            evidence.put("raw_critical_path_count", rawCriticalPathCount);
            evidence.put("raw_branch_evidence_count", rawBranchEvidenceCount);
            evidence.put("dedup_branch_scope_count", dedupBranchScopeCount);
            evidence.put("unique_planning_root_count", uniquePlanningRootCount);
            evidence.put("eligible_fmax_frontier_root_count", eligibleFmaxFrontierRootCount);
            evidence.put("selected_planning_root_count", selectedPlanningRootCount);
            evidence.put("planning_root_budget", planningRootBudget);
            evidence.put(
                "planning_root_budget_diagnostic_override",
                PlanningRootSelector.planningRootBudgetOverride() > 0
            );
            evidence.put("pruned_root_count", prunedRootCount);
            evidence.put(
                "generation_policy_skipped_root_count",
                generationPolicySkippedRootCount
            );
            evidence.put("top_selected_roots", rootMaps(selectedRoots));
            evidence.put("top_pruned_roots", rootMaps(prunedRoots));
            return evidence;
        }

        private List<PlanningRoot> selectedRoots() {
            return selectedRoots;
        }

        private static List<Map<String, Object>> rootMaps(List<PlanningRoot> roots) {
            List<Map<String, Object>> maps = new ArrayList<>();
            if (roots == null) {
                return maps;
            }
            int limit = Math.min(16, roots.size());
            for (int index = 0; index < limit; index++) {
                maps.add(roots.get(index).toMap());
            }
            return maps;
        }

        private static String safeString(String value) {
            return value == null ? "" : value;
        }
    }

    private static final class PlanningRootSelector {
        private static PlanningRootSelection select(
            Design design,
            List<CriticalNetEvidence> criticalNetEvidence,
            ReplicationActionParams actionParams,
            List<String> allowedReplicationTypes,
            int rawCriticalPathCount,
            int dedupBranchScopeCount
        ) {
            List<CriticalNetEvidence> sourceEvidence = criticalNetEvidence == null
                ? List.of()
                : criticalNetEvidence;
            Map<String, List<CriticalNetEvidence>> evidenceByRoot = new LinkedHashMap<>();
            for (CriticalNetEvidence evidence : sourceEvidence) {
                PlanningRootKey key = PlanningRootKey.of(evidence);
                evidenceByRoot.computeIfAbsent(key.stableKey(), ignored -> new ArrayList<>())
                    .add(evidence);
            }
            List<PlanningRoot> rankedRoots = new ArrayList<>();
            for (List<CriticalNetEvidence> rootEvidence : evidenceByRoot.values()) {
                if (!rootEvidence.isEmpty()) {
                    PlanningRootKey rootKey = PlanningRootKey.of(rootEvidence.get(0));
                    rankedRoots.add(new PlanningRoot(
                        rootKey,
                        rootEvidence,
                        PlanningRootFfFeedback.from(
                            design,
                            rootKey,
                            rootEvidence,
                            allowedReplicationTypes
                        )
                    ));
                }
            }
            rankedRoots.sort(ClusteredReplicationService::comparePlanningRoots);
            int planningRootBudget = planningRootBudget(actionParams, rankedRoots.size());
            String generationPolicy = planningRootGenerationPolicy(actionParams);
            boolean primaryCriticalPathOnly =
                PLANNING_ROOT_GENERATION_POLICY_VIVADO_PATH_1_ONLY.equals(
                    generationPolicy
                );
            int eligibleFmaxFrontierRootCount = eligibleFmaxFrontierRootCount(
                actionParams,
                rankedRoots
            );
            int mandatoryRootCount = 0;
            for (PlanningRoot root : rankedRoots) {
                if (root.touchesPathIndexOne || root.touchesTrueWorstPath) {
                    mandatoryRootCount++;
                }
            }
            int selectionLimit = Math.max(planningRootBudget, mandatoryRootCount);
            List<PlanningRoot> selectedRoots = new ArrayList<>();
            List<PlanningRoot> prunedRoots = new ArrayList<>();
            for (int index = 0; index < rankedRoots.size(); index++) {
                PlanningRoot root = rankedRoots.get(index);
                root.markRank(index + 1);
                if (root.touchesPathIndexOne) {
                    root.markSelected("path_index_1");
                    selectedRoots.add(root);
                } else if (root.touchesTrueWorstPath) {
                    root.markSelected("true_worst_path");
                    selectedRoots.add(root);
                } else if (primaryCriticalPathOnly) {
                    root.markPruned("planning_root_generation_policy_non_primary");
                    prunedRoots.add(root);
                } else if (selectedRoots.size() < selectionLimit) {
                    root.markSelected("cheap_fmax_impact_rank");
                    selectedRoots.add(root);
                } else {
                    root.markPruned("planning_root_budget_pruned");
                    prunedRoots.add(root);
                }
            }
            return new PlanningRootSelection(
                PLANNING_ROOT_SELECTION_POLICY,
                generationPolicy,
                rawCriticalPathCount,
                sourceEvidence.size(),
                dedupBranchScopeCount,
                rankedRoots.size(),
                eligibleFmaxFrontierRootCount,
                planningRootBudget,
                selectedRoots,
                prunedRoots
            );
        }

        private static String planningRootGenerationPolicy(
            ReplicationActionParams actionParams
        ) {
            if (actionParams == null || actionParams.planningRootGenerationPolicy == null) {
                return PLANNING_ROOT_GENERATION_POLICY_VIVADO_PATH_1_ONLY;
            }
            String value = actionParams.planningRootGenerationPolicy;
            if (PLANNING_ROOT_GENERATION_POLICY_DIVERSE_NEAR_CRITICAL.equals(value)) {
                return value;
            }
            return PLANNING_ROOT_GENERATION_POLICY_VIVADO_PATH_1_ONLY;
        }

        private static int planningRootBudget(
            ReplicationActionParams actionParams,
            int uniqueRootCount
        ) {
            if (uniqueRootCount <= 0) {
                return 0;
            }
            int diagnosticOverride = planningRootBudgetOverride();
            if (diagnosticOverride > 0) {
                return Math.min(uniqueRootCount, diagnosticOverride);
            }
            int maxCandidateObjects = actionParams == null
                ? 1
                : Math.max(1, actionParams.maxCandidateObjects);
            long scaledBudget =
                (long) maxCandidateObjects * PLANNING_ROOT_CANDIDATE_OBJECT_MULTIPLIER;
            long requestedBudget = Math.max((long) PLANNING_ROOT_MIN_BUDGET, scaledBudget);
            return Math.min(uniqueRootCount, (int) Math.min(Integer.MAX_VALUE, requestedBudget));
        }

        private static int planningRootBudgetOverride() {
            String rawValue = System.getProperty("fpl26.planningRootBudgetOverride", "");
            if (rawValue == null || rawValue.isBlank()) {
                return 0;
            }
            try {
                int value = Integer.parseInt(rawValue.trim());
                return Math.max(0, value);
            } catch (NumberFormatException exc) {
                return 0;
            }
        }

        private static int eligibleFmaxFrontierRootCount(
            ReplicationActionParams actionParams,
            List<PlanningRoot> roots
        ) {
            if (roots == null || roots.isEmpty()) {
                return 0;
            }
            double plausibleBenefitPs = actionParams == null
                ? 150.0
                : Math.max(1.0, actionParams.timingEstimateStrongUnfavorableMarginPs);
            int count = 0;
            for (PlanningRoot root : roots) {
                if (root.touchesPathIndexOne
                    || root.touchesTrueWorstPath
                    || root.bestSlackDeficitPs <= plausibleBenefitPs) {
                    count++;
                }
            }
            return count;
        }
    }

    private static int compareRootEvidence(
        CriticalNetEvidence left,
        CriticalNetEvidence right
    ) {
        int pathIndexOne = Boolean.compare(
            right.criticalPathIndex() == 1,
            left.criticalPathIndex() == 1
        );
        if (pathIndexOne != 0) {
            return pathIndexOne;
        }
        int trueWorst = Boolean.compare(
            right.criticalPathSlackDeficitPs() <= PLANNING_ROOT_TRUE_WORST_EPSILON_PS,
            left.criticalPathSlackDeficitPs() <= PLANNING_ROOT_TRUE_WORST_EPSILON_PS
        );
        if (trueWorst != 0) {
            return trueWorst;
        }
        int slackDeficit = Double.compare(
            left.criticalPathSlackDeficitPs(),
            right.criticalPathSlackDeficitPs()
        );
        if (slackDeficit != 0) {
            return slackDeficit;
        }
        int pathIndex = Integer.compare(left.criticalPathIndex(), right.criticalPathIndex());
        if (pathIndex != 0) {
            return pathIndex;
        }
        int sink = left.sinkPinName().compareTo(right.sinkPinName());
        if (sink != 0) {
            return sink;
        }
        int source = left.sourcePinName().compareTo(right.sourcePinName());
        if (source != 0) {
            return source;
        }
        return left.netName().compareTo(right.netName());
    }

    private static int comparePlanningRoots(PlanningRoot left, PlanningRoot right) {
        int pathIndexOne = Boolean.compare(right.touchesPathIndexOne, left.touchesPathIndexOne);
        if (pathIndexOne != 0) {
            return pathIndexOne;
        }
        int trueWorst = Boolean.compare(right.touchesTrueWorstPath, left.touchesTrueWorstPath);
        if (trueWorst != 0) {
            return trueWorst;
        }
        int cheapScore = Double.compare(right.cheapScore, left.cheapScore);
        if (cheapScore != 0) {
            return cheapScore;
        }
        int slackDeficit = Double.compare(left.bestSlackDeficitPs, right.bestSlackDeficitPs);
        if (slackDeficit != 0) {
            return slackDeficit;
        }
        int nearCritical = Integer.compare(
            right.nearCriticalPathCount,
            left.nearCriticalPathCount
        );
        if (nearCritical != 0) {
            return nearCritical;
        }
        int pathCount = Integer.compare(
            right.pathIndicesTouched.size(),
            left.pathIndicesTouched.size()
        );
        if (pathCount != 0) {
            return pathCount;
        }
        int sinkCount = Integer.compare(right.sinkCount, left.sinkCount);
        if (sinkCount != 0) {
            return sinkCount;
        }
        return left.key.stableKey().compareTo(right.key.stableKey());
    }

    private static final class SinkRecoveryCache {
        private final Map<String, RecoveredSinkSet> recoveredSinksByKey =
            new LinkedHashMap<>();

        private RecoveredSinkSet recoveredSinks(
            Design design,
            Cell sourceCell,
            Net sourceNet,
            String evidenceNetName,
            PlannerDiagnostics diagnostics
        ) {
            String key = cacheKey(sourceCell, sourceNet);
            RecoveredSinkSet cached = recoveredSinksByKey.get(key);
            if (cached != null) {
                if (diagnostics != null) {
                    diagnostics.recordSinkRecoveryCacheHit(recoveredSinksByKey.size());
                }
                return copyRecoveredSinkSet(cached);
            }
            long sinkRecoveryStarted = System.nanoTime();
            RecoveredSinkSet recovered = recoverSourceNetSinks(
                design,
                sourceNet,
                evidenceNetName == null || evidenceNetName.isEmpty()
                    ? sourceNetName(sourceNet)
                    : evidenceNetName
            );
            if (diagnostics != null) {
                diagnostics.recordSinkRecovery(sinkRecoveryStarted);
            }
            recoveredSinksByKey.put(key, copyRecoveredSinkSet(recovered));
            if (diagnostics != null) {
                diagnostics.recordSinkRecoveryCacheMiss(recoveredSinksByKey.size());
            }
            return copyRecoveredSinkSet(recovered);
        }

        private static String cacheKey(Cell sourceCell, Net sourceNet) {
            String sourceCellName = sourceCell == null ? "" : safeString(sourceCell.getName());
            String sourceNetName = sourceNetName(sourceNet);
            return sourceCellName + "|" + sourceNetName;
        }

        private static String sourceNetName(Net sourceNet) {
            return sourceNet == null ? "" : safeString(sourceNet.getName());
        }

        private static String safeString(String value) {
            return value == null ? "" : value;
        }

        private static RecoveredSinkSet copyRecoveredSinkSet(RecoveredSinkSet recovered) {
            if (recovered == null) {
                return RecoveredSinkSet.error("sink recovery returned no evidence");
            }
            if (recovered.evidenceError != null) {
                return RecoveredSinkSet.error(
                    recovered.evidenceError,
                    recovered.sinkRecoveryAmbiguity
                );
            }
            return RecoveredSinkSet.ok(
                recovered.logicalPins,
                recovered.physicalSitePins,
                recovered.sinkSiteEvidence,
                recovered.groupedSinkProofs,
                recovered.atomicSinkGroups
            );
        }
    }

    private static final class ShortConeDiscoveryCache {
        private final Map<String, ShortConeModel> conesByKey = new LinkedHashMap<>();

        private ShortConeModel discoverShortCone(
            Design design,
            Cell sourceCell,
            Net sourceNet,
            LogicalNetIndex logicalNetIndex,
            int maxConeCells,
            int maxConeDepth,
            PlannerDiagnostics diagnostics
        ) {
            String key = cacheKey(sourceCell, sourceNet, maxConeCells, maxConeDepth);
            ShortConeModel cached = conesByKey.get(key);
            if (cached != null) {
                if (diagnostics != null) {
                    diagnostics.recordShortConeDiscoveryCacheHit(conesByKey.size());
                }
                return copyShortConeModel(cached);
            }
            long discoveryStarted = System.nanoTime();
            ShortConeModel cone = ShortConeReplication.discoverShortCone(
                design,
                sourceCell,
                sourceNet,
                logicalNetIndex,
                maxConeCells,
                maxConeDepth
            );
            if (diagnostics != null) {
                diagnostics.recordShortConeDiscovery(discoveryStarted);
            }
            conesByKey.put(key, copyShortConeModel(cone));
            if (diagnostics != null) {
                diagnostics.recordShortConeDiscoveryCacheMiss(conesByKey.size());
            }
            return copyShortConeModel(cone);
        }

        private static String cacheKey(
            Cell sourceCell,
            Net sourceNet,
            int maxConeCells,
            int maxConeDepth
        ) {
            String sourceCellName = sourceCell == null ? "" : safeString(sourceCell.getName());
            String sourceNetName = sourceNet == null ? "" : safeString(sourceNet.getName());
            return sourceCellName
                + "|"
                + sourceNetName
                + "|"
                + Math.max(0, maxConeCells)
                + "|"
                + Math.max(0, maxConeDepth);
        }

        private static ShortConeModel copyShortConeModel(ShortConeModel cone) {
            if (cone == null) {
                return ShortConeModel.error("", "short-cone discovery returned no evidence");
            }
            if (cone.evidenceError != null) {
                return ShortConeModel.error(
                    cone.rootCellName,
                    cone.evidenceError,
                    cone.rejectionEvidence
                );
            }
            return new ShortConeModel(
                cone.rootCellName,
                cone.cellsByName,
                cone.topologicalOrder,
                cone.internalEdges,
                cone.boundaryInputNetByPin,
                cone.coneNetNames,
                cone.depth,
                cone.rootOutputPinName,
                cone.rootOutputNetName,
                cone.cellSummaries,
                cone.discoveryStatus,
                cone.rejectionEvidence
            );
        }

        private static String safeString(String value) {
            return value == null ? "" : value;
        }
    }

    private static final class LutSourceFactCache {
        private final Map<String, LutSourceFacts> factsByKey = new LinkedHashMap<>();

        private LutSourceFacts factsFor(
            Cell sourceCell,
            Net sourceNet,
            String sourceDriverPin,
            PlannerDiagnostics diagnostics
        ) {
            String key = LutSourceFacts.cacheKey(sourceCell, sourceNet, sourceDriverPin);
            LutSourceFacts facts = factsByKey.get(key);
            if (facts == null) {
                facts = new LutSourceFacts(
                    key,
                    sourceCell == null ? "" : sourceCell.getName(),
                    sourceNet == null ? "" : sourceNet.getName(),
                    sourceDriverPin
                );
                factsByKey.put(key, facts);
                diagnostics.recordLutSourceFactCacheMiss(
                    factsByKey.size(),
                    facts.cacheEvidence("miss")
                );
                return facts;
            }
            diagnostics.recordLutSourceFactCacheHit(
                factsByKey.size(),
                facts.cacheEvidence("hit")
            );
            return facts;
        }
    }

    private static final class LutSourceFacts {
        private final String cacheKey;
        private final String sourceCellName;
        private final String sourceNetName;
        private final String sourceDriverPin;
        private List<String> connectedInputPinNames = null;
        private LutSourceClassEvidence nameOnlySourceClass = null;
        private boolean recoveredSinksComputed = false;
        private RecoveredSinkSet recoveredSinks = null;
        private LutSourceClassEvidence recoveredSourceClass = null;
        private LutBoundaryPrecheck boundaryPrecheck = null;

        private LutSourceFacts(
            String cacheKey,
            String sourceCellName,
            String sourceNetName,
            String sourceDriverPin
        ) {
            this.cacheKey = safeString(cacheKey);
            this.sourceCellName = safeString(sourceCellName);
            this.sourceNetName = safeString(sourceNetName);
            this.sourceDriverPin = safeString(sourceDriverPin);
        }

        private static String cacheKey(
            Cell sourceCell,
            Net sourceNet,
            String sourceDriverPin
        ) {
            String sourceCellName = sourceCell == null ? "" : safeString(sourceCell.getName());
            String sourceNetName = sourceNet == null ? "" : safeString(sourceNet.getName());
            return sourceCellName + "|" + sourceNetName + "|" + safeString(sourceDriverPin);
        }

        private LutSourceClassEvidence nameOnlySourceClass(
            Net sourceNet,
            Cell sourceCell
        ) {
            if (nameOnlySourceClass == null) {
                nameOnlySourceClass = lutSourceClassEvidence(sourceNet, sourceCell, null);
            }
            return nameOnlySourceClass;
        }

        private RecoveredSinkSet recoveredSinks(
            Design design,
            Cell sourceCell,
            Net sourceNet,
            String evidenceNetName,
            PlannerDiagnostics diagnostics,
            SinkRecoveryCache sinkRecoveryCache
        ) {
            recoveredSinks = sinkRecoveryCache.recoveredSinks(
                design,
                sourceCell,
                sourceNet,
                evidenceNetName == null || evidenceNetName.isEmpty()
                    ? sourceNetName
                    : evidenceNetName,
                diagnostics
            );
            recoveredSinksComputed = true;
            return recoveredSinks;
        }

        private LutSourceClassEvidence recoveredSourceClass(
            Net sourceNet,
            Cell sourceCell,
            RecoveredSinkSet recovered
        ) {
            if (recoveredSourceClass == null) {
                recoveredSourceClass = lutSourceClassEvidence(sourceNet, sourceCell, recovered);
            }
            return recoveredSourceClass;
        }

        private List<String> connectedInputPinNames(
            Design design,
            Cell sourceCell
        ) {
            if (connectedInputPinNames == null) {
                connectedInputPinNames = List.copyOf(
                    connectedLutInputPinNames(design, sourceCell)
                );
            }
            return connectedInputPinNames;
        }

        private LutBoundaryPrecheck boundaryPrecheck(
            Design design,
            Cell sourceCell
        ) {
            if (boundaryPrecheck == null) {
                boundaryPrecheck = lutBoundaryPrecheck(
                    design,
                    sourceCell,
                    connectedInputPinNames(design, sourceCell)
                );
            }
            return boundaryPrecheck;
        }

        private Map<String, Object> cacheEvidence(String event) {
            Map<String, Object> evidence = new LinkedHashMap<>();
            evidence.put("planner_evidence_kind", "lut_source_fact_cache");
            evidence.put("cache_event", event);
            evidence.put("cache_key", cacheKey);
            evidence.put("source_cell", sourceCellName);
            evidence.put("source_net", sourceNetName);
            evidence.put("source_driver_pin", sourceDriverPin);
            evidence.put(
                "connected_input_pin_count",
                connectedInputPinNames == null ? 0 : connectedInputPinNames.size()
            );
            evidence.put(
                "connected_input_pins_cached",
                connectedInputPinNames != null
            );
            evidence.put("sink_recovery_cached", recoveredSinksComputed);
            evidence.put(
                "sink_recovery_error",
                recoveredSinks == null ? "" : safeString(recoveredSinks.evidenceError)
            );
            evidence.put(
                "sink_count",
                recoveredSinks == null ? 0 : recoveredSinks.logicalPins.size()
            );
            evidence.put(
                "name_only_source_classification",
                nameOnlySourceClass == null ? "" : nameOnlySourceClass.classification
            );
            evidence.put(
                "recovered_source_classification",
                recoveredSourceClass == null ? "" : recoveredSourceClass.classification
            );
            evidence.put(
                "lut_boundary_precheck_status",
                boundaryPrecheck == null ? "" : boundaryPrecheck.status()
            );
            evidence.put(
                "lut_boundary_precheck_decision",
                boundaryPrecheck == null ? "" : boundaryPrecheck.decision()
            );
            return evidence;
        }

        private static String safeString(String value) {
            return value == null ? "" : value;
        }
    }

    private static final class PlannerDiagnostics implements FfDriverFanoutReplication.Diagnostics {
        private static final int MAX_SUMMARIES = 96;

        private int candidateObjectPoolCount = 0;
        private int criticalNetEvidenceCount = 0;
        private int criticalNetExplorationScopeCount = 0;
        private int skippedDuplicateCriticalNetScopeCount = 0;
        private final Map<String, Integer> rejectedCounts = new LinkedHashMap<>();
        private final Map<String, Integer> plannerDecisionCounts = new LinkedHashMap<>();
        private Map<String, Object> timingEstimateParams = Map.of();
        private Map<String, Object> activeScoringThresholds = Map.of();
        private Map<String, Object> planningRootSelectionSummary = Map.of();
        private Map<String, Object> ffCacheSummary = Map.of();
        private final Map<String, PlanningRootCostProfile> planningRootCostProfiles =
            new LinkedHashMap<>();
        private final Map<String, Map<String, Object>> candidateSummariesByKey =
            new LinkedHashMap<>();
        private final Set<String> rejectedSummaryKeys = new LinkedHashSet<>();
        private final Set<String> ffSourceCandidateKeys = new LinkedHashSet<>();
        private final Set<String> lutSourceCandidateKeys = new LinkedHashSet<>();
        private final Set<String> shortConeSourceCandidateKeys = new LinkedHashSet<>();
        private final List<Map<String, Object>> rejectedCandidateSummaries = new ArrayList<>();
        private final Set<String> loadReliefRejectionSummaryKeys = new LinkedHashSet<>();
        private final List<Map<String, Object>> loadReliefRejectionSummaries =
            new ArrayList<>();
        private int controlledFfCandidatesEvaluated = 0;
        private int controlledFfCandidatesAccepted = 0;
        private int controlledFfLoneCandidatesAccepted = 0;
        private int controlledFfMultiCandidatesAccepted = 0;
        private int controlledFfSpeculativeCandidatesAccepted = 0;
        private int controlledFfCandidatesRejected = 0;
        private final Map<String, Integer> controlledFfRejectionsByReason =
            new LinkedHashMap<>();
        private int controlledFfRawPartitions = 0;
        private int controlledFfOrientedPartitions = 0;
        private int controlledFfBoundedPartitions = 0;
        private int controlledFfSinkPartitionsEvaluated = 0;
        private int controlledFfPlacementTargetsEvaluated = 0;
        private int controlledFfPlacementFrontierPartitions = 0;
        private int controlledFfPlacementFrontierGenerated = 0;
        private int controlledFfPlacementFrontierValid = 0;
        private int controlledFfPlacementFrontierKept = 0;
        private int controlledFfPlacementFrontierDroppedDominated = 0;
        private int controlledFfPlacementFrontierDroppedCap = 0;
        private int controlledFfPlacementFrontierCapPerPartition = 0;
        private final List<Map<String, Object>> controlledFfPlacementFrontierEvidence =
            new ArrayList<>();
        private int controlledFfExactDuplicatePlanDeduped = 0;
        private int controlledFfStreamingStopped = 0;
        private int controlledFfStreamingSkippedAlternatives = 0;
        private final Map<String, Integer> controlledFfStreamingStopReasons =
            new LinkedHashMap<>();
        private final List<Map<String, Object>> controlledFfStreamingEvidence =
            new ArrayList<>();
        private int controlledFfFeasibilityChecks = 0;
        private int controlledFfFeasibilityRejected = 0;
        private final Map<String, Integer> controlledFfFeasibilityRejectionsByReason =
            new LinkedHashMap<>();
        private final List<Map<String, Object>> controlledFfFeasibilityEvidence =
            new ArrayList<>();
        private int fanoutOptimizationFallbackCandidatesAccepted = 0;
        private int lutSinkPartitionsEvaluated = 0;
        private int lutPlacementTargetsEvaluated = 0;
        private int lutCandidatesEvaluated = 0;
        private int lutCandidatesAccepted = 0;
        private int lutCandidatesRejected = 0;
        private int lutRejectedBySourceClass = 0;
        private int lutRejectedBySinkProof = 0;
        private int lutRejectedByBoundaryTopology = 0;
        private int lutRejectedByScoreDiagnosis = 0;
        private int lutPlacementIndexBuildCalls = 0;
        private int lutPlacementIndexTargetCount = 0;
        private int lutPlacementIndexRegions = 0;
        private long lutPlacementIndexBuildNanos = 0L;
        private int lutPlacementAlternativeSearchCalls = 0;
        private int lutPlacementAlternativeResultCount = 0;
        private long lutPlacementAlternativeSearchNanos = 0L;
        private int lutPartitionCount = 0;
        private int lutMaxCandidateObjects = 0;
        private int lutMaxPlacementAlternativesPerPartition = 0;
        private int lutCandidateTopologyBudget = 0;
        private int lutCandidateTopologiesBudgetCapped = 0;
        private final List<Map<String, Object>> lutCandidateBudgetEvidence =
            new ArrayList<>();
        private int lutBoundaryPrecheckCalls = 0;
        private int lutBoundaryPrecheckRejected = 0;
        private String lutBoundaryPrecheckDecision = "";
        private int lutBoundaryPrecheckInputCount = 0;
        private String lutBoundaryPrecheckRejectionReason = "";
        private final List<Map<String, Object>> lutBoundaryPrecheckEvidence =
            new ArrayList<>();
        private int lutSourceFactCacheHits = 0;
        private int lutSourceFactCacheMisses = 0;
        private int lutSourceFactCacheSize = 0;
        private final List<Map<String, Object>> lutSourceFactCacheEvidence =
            new ArrayList<>();
        private int shortConeConesDiscovered = 0;
        private int shortConeRejectedBySourceClass = 0;
        private int shortConeRejectedByDiscovery = 0;
        private int shortConeRejectedByBoundary = 0;
        private int shortConePartitionsEvaluated = 0;
        private int shortConePlacementsEvaluated = 0;
        private int shortConeCandidatesEvaluated = 0;
        private int shortConeCandidatesAccepted = 0;
        private int shortConeCandidatesRejected = 0;
        private int shortConeTimingPrunedCandidates = 0;
        private boolean shortConeCapBumpEnabled = false;
        private int shortConeCapBumpConsidered = 0;
        private int shortConeCapBumpAccepted = 0;
        private int shortConeCapBumpRejected = 0;
        private String shortConeCapBumpLastRejectionReason = "";
        private final List<Map<String, Object>> shortConeCapBumpEvidence =
            new ArrayList<>();
        private int shortConeDiscoveryCalls = 0;
        private long shortConeDiscoveryNanos = 0L;
        private int shortConeUniqueDiscoveryKeys = 0;
        private int shortConeDiscoveryRejectsByDepth = 0;
        private int shortConeDiscoveryRejectsByCellCap = 0;
        private int shortConePreConeRejects = 0;
        private String shortConePreConeRejectionReason = "";
        private String shortConePreConeClassification = "";
        private final List<Map<String, Object>> shortConePreConeEvidence =
            new ArrayList<>();
        private long shortConeSourceClassificationNanos = 0L;
        private int shortConePlacementSearchCalls = 0;
        private long shortConePlacementSearchNanos = 0L;
        private int shortConeBoundaryEvidenceCalls = 0;
        private long shortConeBoundaryEvidenceNanos = 0L;
        private int sinkRecoveryCalls = 0;
        private long sinkRecoveryNanos = 0L;
        private int sinkRecoveryCacheHits = 0;
        private int sinkRecoveryCacheMisses = 0;
        private int shortConeDiscoveryCacheHits = 0;
        private int shortConeDiscoveryCacheMisses = 0;
        private int shortConeDiscoveryCacheKeyCount = 0;
        private int placementIndexBuildCalls = 0;
        private int placementIndexTargetCount = 0;
        private long placementIndexBuildNanos = 0L;
        private int placementAlternativeSearchCalls = 0;
        private int placementAlternativeResultCount = 0;
        private long placementAlternativeSearchNanos = 0L;
        private int controlledFfAssessmentCalls = 0;
        private long controlledFfAssessmentNanos = 0L;
        private String equivalentDriverIndexPolicy =
            "lazy_on_first_structurally_eligible_lut_source_v1";
        private boolean equivalentDriverIndexBuildDeferred = false;
        private boolean equivalentDriverIndexBuildCalled = false;
        private long equivalentDriverIndexBuildNanos = 0L;
        private int equivalentDriverIndexCandidateKeyCount = 0;
        private int equivalentDriverCandidatesAccepted = 0;
        private String equivalentDriverIndexSkipReason = "equivalent_driver_tactic_disabled";
        private Map<String, Object> equivalentDriverLogicalConnectivitySummary = Map.of();
        private Map<String, Object> sandboxRejectionEvidence = Map.of();

        private void setActionParams(ReplicationActionParams actionParams) {
            timingEstimateParams = shortConeTimingParams(actionParams);
            activeScoringThresholds = activeScoringThresholds(actionParams);
        }

        private void recordCriticalNetEvidenceDedup(
            int rawEvidenceCount,
            int deduplicatedScopeCount,
            int duplicateScopeCount
        ) {
            criticalNetEvidenceCount = Math.max(
                criticalNetEvidenceCount,
                Math.max(0, rawEvidenceCount)
            );
            criticalNetExplorationScopeCount = Math.max(
                criticalNetExplorationScopeCount,
                Math.max(0, deduplicatedScopeCount)
            );
            skippedDuplicateCriticalNetScopeCount = Math.max(
                skippedDuplicateCriticalNetScopeCount,
                Math.max(0, duplicateScopeCount)
            );
        }

        private void recordPlanningRootSelection(PlanningRootSelection selection) {
            planningRootSelectionSummary = selection == null
                ? Map.of()
                : selection.toMap();
        }

        private Map<String, Object> planningRootSelectionSummary() {
            return planningRootSelectionSummary;
        }

        private void recordFfCache(Map<String, Object> summary) {
            ffCacheSummary = summary == null
                ? Map.of()
                : new LinkedHashMap<>(summary);
        }

        private PlanningRootCostSnapshot beginPlanningRootCost(PlanningRoot root) {
            String key = root == null ? "" : root.key.stableKey();
            PlanningRootCostProfile profile = planningRootCostProfiles.get(key);
            if (profile == null) {
                profile = new PlanningRootCostProfile(root);
                planningRootCostProfiles.put(key, profile);
            }
            profile.beginVisit(root);
            return new PlanningRootCostSnapshot(profile, this);
        }

        private void finishPlanningRootCost(PlanningRootCostSnapshot snapshot) {
            if (snapshot == null || snapshot.profile == null) {
                return;
            }
            snapshot.profile.finishVisit(snapshot, this);
        }

        private void recordEquivalentDriverCandidateAccepted() {
            equivalentDriverCandidatesAccepted++;
        }

        private void recordFinalCandidatePool(
            List<ReplicationCandidateEnvelope> candidateEnvelopes
        ) {
            if (candidateEnvelopes == null) {
                return;
            }
            for (ReplicationCandidateEnvelope candidate : candidateEnvelopes) {
                if (candidate == null || candidate.tacticScoreComponents == null) {
                    continue;
                }
                Object rootKeyValue = candidate.tacticScoreComponents.get("planning_root_key");
                String rootKey = rootKeyValue == null ? "" : String.valueOf(rootKeyValue);
                if (rootKey.isEmpty()) {
                    continue;
                }
                PlanningRootCostProfile profile = planningRootCostProfiles.get(rootKey);
                if (profile != null) {
                    profile.recordFinalCandidate(candidate);
                }
            }
        }

        private List<Map<String, Object>> planningRootCostSummaries() {
            List<Map<String, Object>> summaries = new ArrayList<>();
            for (PlanningRootCostProfile profile : planningRootCostProfiles.values()) {
                if (profile == null) {
                    continue;
                }
                summaries.add(profile.toMap());
            }
            return summaries;
        }

        private int totalRejectedCount() {
            int total = 0;
            for (Integer count : rejectedCounts.values()) {
                total += count == null ? 0 : Math.max(0, count);
            }
            return total;
        }

        private void putPlanningRootSummaryFields(Map<String, Object> summary) {
            if (summary == null) {
                return;
            }
            summary.put("planning_root_selection", planningRootSelectionSummary);
            summary.put(
                "planning_root_costs",
                sampleMaps(planningRootCostSummaries(), MAX_SUMMARIES)
            );
        }

        private void recordCandidate(
            CriticalNetEvidenceView evidence,
            Net sourceNet,
            Cell sourceCell,
            RecoveredSinkSet recovered
        ) {
            String key = candidateKey(evidence, sourceNet, sourceCell);
            Map<String, Object> summary = candidateSummariesByKey.get(key);
            if (summary == null) {
                summary = candidateSummary(evidence, sourceNet, sourceCell, recovered);
                candidateSummariesByKey.put(key, summary);
                candidateObjectPoolCount = candidateSummariesByKey.size();
            } else {
                enrichRecoveredSummary(summary, recovered);
            }
            if (isSupportedFlipFlop(sourceCell)) {
                ffSourceCandidateKeys.add(key);
            }
            if (isSupportedLutCell(sourceCell)) {
                lutSourceCandidateKeys.add(key);
            }
        }

        @Override
        public void reject(
            String reason,
            String message,
            CriticalNetEvidenceView evidence,
            Net sourceNet,
            Cell sourceCell,
            RecoveredSinkSet recovered
        ) {
            reject(reason, message, evidence, sourceNet, sourceCell, recovered, Map.of());
        }

        @Override
        public void reject(
            String reason,
            String message,
            CriticalNetEvidenceView evidence,
            Net sourceNet,
            Cell sourceCell,
            RecoveredSinkSet recovered,
            Map<String, Object> extraEvidence
        ) {
            rejectedCounts.put(reason, rejectedCounts.getOrDefault(reason, 0) + 1);
            recordLutRejection(reason, sourceCell);
            String decision = plannerDecisionForRejection(reason, message, extraEvidence);
            recordPlannerDecision(decision);
            recordCandidate(evidence, sourceNet, sourceCell, recovered);
            String key = candidateKey(evidence, sourceNet, sourceCell) + "|" + reason;
            if (
                rejectedCandidateSummaries.size() >= MAX_SUMMARIES
                    || !rejectedSummaryKeys.add(key)
            ) {
                return;
            }
            Map<String, Object> summary = candidateSummary(
                evidence,
                sourceNet,
                sourceCell,
                recovered
            );
            summary.put("rejection_reason", reason);
            summary.put("message", message);
            summary.put("ff_driver_planner_decision", decision);
            if (extraEvidence != null && !extraEvidence.isEmpty()) {
                summary.putAll(extraEvidence);
            }
            rejectedCandidateSummaries.add(summary);
            recordLoadReliefRejectionSummary(key, reason, summary);
        }

        @Override
        public void recordControlledFfSinkPartitionEvaluated(int targetCount) {
            controlledFfSinkPartitionsEvaluated++;
            controlledFfPlacementTargetsEvaluated += Math.max(0, targetCount);
        }

        private void recordSinkRecovery(long startedNanos) {
            sinkRecoveryCalls++;
            sinkRecoveryNanos += Math.max(0L, System.nanoTime() - startedNanos);
        }

        private void recordSinkRecoveryCacheHit(int cacheSize) {
            sinkRecoveryCacheHits++;
        }

        private void recordSinkRecoveryCacheMiss(int cacheSize) {
            sinkRecoveryCacheMisses++;
        }

        private void recordShortConeDiscovery(long startedNanos) {
            shortConeDiscoveryCalls++;
            shortConeDiscoveryNanos += Math.max(0L, System.nanoTime() - startedNanos);
        }

        private void recordShortConeDiscoveryCacheHit(int cacheSize) {
            shortConeDiscoveryCacheHits++;
            shortConeUniqueDiscoveryKeys = Math.max(
                shortConeUniqueDiscoveryKeys,
                Math.max(0, cacheSize)
            );
            shortConeDiscoveryCacheKeyCount = Math.max(
                shortConeDiscoveryCacheKeyCount,
                Math.max(0, cacheSize)
            );
        }

        private void recordShortConeDiscoveryCacheMiss(int cacheSize) {
            shortConeDiscoveryCacheMisses++;
            shortConeUniqueDiscoveryKeys = Math.max(
                shortConeUniqueDiscoveryKeys,
                Math.max(0, cacheSize)
            );
            shortConeDiscoveryCacheKeyCount = Math.max(
                shortConeDiscoveryCacheKeyCount,
                Math.max(0, cacheSize)
            );
        }

        private void recordShortConeSourceClassification(long startedNanos) {
            shortConeSourceClassificationNanos += Math.max(
                0L,
                System.nanoTime() - startedNanos
            );
        }

        private void recordShortConePlacementSearch(long startedNanos) {
            shortConePlacementSearchCalls++;
            shortConePlacementSearchNanos += Math.max(0L, System.nanoTime() - startedNanos);
        }

        private void recordShortConeBoundaryEvidence(long startedNanos) {
            shortConeBoundaryEvidenceCalls++;
            shortConeBoundaryEvidenceNanos += Math.max(0L, System.nanoTime() - startedNanos);
        }

        private void recordShortConePreConeRejected(
            ShortConeSourceClassEvidence sourceClass
        ) {
            shortConePreConeRejects++;
            if (sourceClass != null) {
                shortConePreConeRejectionReason = sourceClass.rejectionReason;
                shortConePreConeClassification = sourceClass.classification;
                if (shortConePreConeEvidence.size() < MAX_SUMMARIES) {
                    shortConePreConeEvidence.add(sourceClass.toMap());
                }
            }
        }

        @Override
        public void recordPlacementIndexBuild(long startedNanos, int targetCount) {
            placementIndexBuildCalls++;
            placementIndexTargetCount += Math.max(0, targetCount);
            placementIndexBuildNanos += Math.max(0L, System.nanoTime() - startedNanos);
        }

        @Override
        public void recordPlacementIndexAccess(
            FfPlacementTargetIndex placementIndex,
            Cell sourceCell
        ) {
            if (placementIndex == null || placementIndex.placementIndexCacheHit()) {
                return;
            }
            placementIndexBuildCalls++;
            placementIndexTargetCount += Math.max(
                0,
                placementIndex.targetCountExcluding(sourceSiteName(sourceCell))
            );
            placementIndexBuildNanos += Math.max(
                0L,
                placementIndex.placementIndexBuildNanos()
            );
        }

        @Override
        public void recordPlacementAlternativeSearch(long startedNanos, int resultCount) {
            placementAlternativeSearchCalls++;
            placementAlternativeResultCount += Math.max(0, resultCount);
            placementAlternativeSearchNanos += Math.max(0L, System.nanoTime() - startedNanos);
        }

        @Override
        public void recordControlledFfAssessment(long startedNanos) {
            controlledFfAssessmentCalls++;
            controlledFfAssessmentNanos += Math.max(0L, System.nanoTime() - startedNanos);
        }

        private void recordEquivalentDriverIndexPolicy(
            String policy,
            boolean enabled,
            String skipReason
        ) {
            equivalentDriverIndexPolicy =
                policy == null || policy.isEmpty()
                    ? "lazy_on_first_structurally_eligible_lut_source_v1"
                    : policy;
            equivalentDriverIndexBuildDeferred = enabled;
            equivalentDriverIndexSkipReason = skipReason == null ? "" : skipReason;
        }

        private void recordEquivalentDriverIndexBuild(
            long buildNanos,
            int candidateKeyCount,
            Map<String, Object> logicalConnectivitySummary
        ) {
            equivalentDriverIndexBuildCalled = true;
            equivalentDriverIndexBuildNanos += Math.max(0L, buildNanos);
            equivalentDriverIndexCandidateKeyCount = Math.max(0, candidateKeyCount);
            equivalentDriverIndexSkipReason = "";
            recordEquivalentDriverLogicalConnectivity(logicalConnectivitySummary);
        }

        private void recordEquivalentDriverLogicalConnectivity(
            Map<String, Object> logicalConnectivitySummary
        ) {
            equivalentDriverLogicalConnectivitySummary =
                logicalConnectivitySummary == null
                    ? Map.of()
                    : new LinkedHashMap<>(logicalConnectivitySummary);
        }

        private void recordEquivalentDriverIndexSkip(String skipReason) {
            if (equivalentDriverIndexBuildCalled) {
                return;
            }
            equivalentDriverIndexSkipReason = skipReason == null ? "" : skipReason;
        }

        private Map<String, Object> equivalentDriverIndexSummary() {
            Map<String, Object> summary = new LinkedHashMap<>();
            summary.put("equivalent_driver_index_policy", equivalentDriverIndexPolicy);
            summary.put(
                "equivalent_driver_index_build_deferred",
                equivalentDriverIndexBuildDeferred
            );
            summary.put(
                "equivalent_driver_index_build_called",
                equivalentDriverIndexBuildCalled
            );
            summary.put(
                "equivalent_driver_index_build_ms",
                roundedMetric(nanosToMillis(equivalentDriverIndexBuildNanos))
            );
            summary.put(
                "equivalent_driver_index_candidate_key_count",
                equivalentDriverIndexCandidateKeyCount
            );
            summary.put(
                "equivalent_driver_index_skip_reason",
                equivalentDriverIndexBuildCalled ? "" : equivalentDriverIndexSkipReason
            );
            summary.putAll(equivalentDriverLogicalConnectivitySummary());
            return summary;
        }

        private Map<String, Object> equivalentDriverLogicalConnectivitySummary() {
            Map<String, Object> summary = new LinkedHashMap<>();
            summary.put("logical_connectivity_cache_policy", "logical_pin_net_cache_planning_pass_v1");
            summary.put("logical_connectivity_cache_hits", 0);
            summary.put("logical_connectivity_cache_misses", 0);
            summary.put(
                "equivalent_driver_structural_key_cache_policy",
                "equivalent_driver_lut_structural_key_from_logical_index_v1"
            );
            summary.put("equivalent_driver_structural_key_cache_hits", 0);
            summary.put("equivalent_driver_structural_key_cache_misses", 0);
            summary.putAll(equivalentDriverLogicalConnectivitySummary);
            return summary;
        }

        @Override
        public void recordControlledFfCandidateEvaluated() {
            controlledFfCandidatesEvaluated++;
        }

        @Override
        public void recordControlledFfCandidateAccepted(Map<String, Object> scoreComponents) {
            controlledFfCandidatesAccepted++;
            String decision = plannerDecisionFromComponents(scoreComponents);
            recordPlannerDecision(decision);
            if ("site_local_d_try_then_prove".equals(decision)) {
                controlledFfSpeculativeCandidatesAccepted++;
            } else if ("controlled_lone_ff_clone_allowed".equals(decision)) {
                controlledFfLoneCandidatesAccepted++;
            } else if ("controlled_multi_ff_clone_allowed".equals(decision)) {
                controlledFfMultiCandidatesAccepted++;
            }
        }

        @Override
        public void recordControlledFfPartitionFrontier(
            int rawPartitionCount,
            int orientedPartitionCount,
            int boundedPartitionCount
        ) {
            controlledFfRawPartitions += Math.max(0, rawPartitionCount);
            controlledFfOrientedPartitions += Math.max(0, orientedPartitionCount);
            controlledFfBoundedPartitions += Math.max(0, boundedPartitionCount);
        }

        @Override
        public void recordControlledFfFeasibility(Map<String, Object> evidence) {
            controlledFfFeasibilityChecks++;
            Map<String, Object> cleanEvidence = evidence == null
                ? Map.of()
                : new LinkedHashMap<>(evidence);
            String status = String.valueOf(cleanEvidence.getOrDefault("status", ""));
            if ("rejected".equals(status)) {
                controlledFfFeasibilityRejected++;
                String reason = String.valueOf(
                    cleanEvidence.getOrDefault(
                        "reason",
                        "unknown_ff_feasibility_rejection"
                    )
                );
                if (reason == null || reason.isEmpty()) {
                    reason = "unknown_ff_feasibility_rejection";
                }
                controlledFfFeasibilityRejectionsByReason.put(
                    reason,
                    controlledFfFeasibilityRejectionsByReason.getOrDefault(reason, 0) + 1
                );
            }
            if (controlledFfFeasibilityEvidence.size() < MAX_SUMMARIES) {
                controlledFfFeasibilityEvidence.add(cleanEvidence);
            }
        }

        @Override
        public void recordControlledFfExactDuplicatePlanDeduped(
            Map<String, Object> evidence
        ) {
            controlledFfExactDuplicatePlanDeduped++;
        }

        @Override
        public void recordControlledFfPlacementFrontier(
            SinkPartitionPlan partition,
            int generatedPlacementCount,
            int validPlacementCount,
            int keptPlacementCount,
            int capPerPartition,
            List<Map<String, Object>> keptPlacementEvidence,
            List<Map<String, Object>> droppedPlacementEvidence
        ) {
            controlledFfPlacementFrontierPartitions++;
            controlledFfPlacementFrontierGenerated += Math.max(0, generatedPlacementCount);
            controlledFfPlacementFrontierValid += Math.max(0, validPlacementCount);
            controlledFfPlacementFrontierKept += Math.max(0, keptPlacementCount);
            controlledFfPlacementFrontierCapPerPartition = Math.max(
                controlledFfPlacementFrontierCapPerPartition,
                Math.max(0, capPerPartition)
            );
            if (droppedPlacementEvidence != null) {
                for (Map<String, Object> row : droppedPlacementEvidence) {
                    String reason = row == null
                        ? ""
                        : String.valueOf(row.getOrDefault("reason", ""));
                    if ("dominated".equals(reason)) {
                        controlledFfPlacementFrontierDroppedDominated++;
                    } else if ("cap".equals(reason)) {
                        controlledFfPlacementFrontierDroppedCap++;
                    }
                }
            }
            if (controlledFfPlacementFrontierEvidence.size() >= MAX_SUMMARIES) {
                return;
            }
            Map<String, Object> evidence = new LinkedHashMap<>();
            evidence.put(
                "partition_key",
                partition == null ? "" : partition.partitionKey()
            );
            evidence.put("placement_targets_generated", Math.max(0, generatedPlacementCount));
            evidence.put("valid_placement_targets", Math.max(0, validPlacementCount));
            evidence.put("kept_placement_targets", Math.max(0, keptPlacementCount));
            evidence.put("cap_per_partition", Math.max(0, capPerPartition));
            evidence.put(
                "kept_targets",
                sampleMaps(keptPlacementEvidence == null ? List.of() : keptPlacementEvidence, 4)
            );
            evidence.put(
                "dropped_targets",
                sampleMaps(
                    droppedPlacementEvidence == null ? List.of() : droppedPlacementEvidence,
                    8
                )
            );
            controlledFfPlacementFrontierEvidence.add(evidence);
        }

        @Override
        public void recordControlledFfStreaming(Map<String, Object> evidence) {
            Map<String, Object> cleanEvidence = evidence == null
                ? Map.of()
                : new LinkedHashMap<>(evidence);
            boolean stopped = Boolean.TRUE.equals(cleanEvidence.get("ff_streaming_stopped"));
            if (stopped) {
                controlledFfStreamingStopped++;
                String reason = String.valueOf(
                    cleanEvidence.getOrDefault(
                        "ff_streaming_stop_reason",
                        "unknown_ff_streaming_stop"
                    )
                );
                if (reason == null || reason.isEmpty()) {
                    reason = "unknown_ff_streaming_stop";
                }
                controlledFfStreamingStopReasons.put(
                    reason,
                    controlledFfStreamingStopReasons.getOrDefault(reason, 0) + 1
                );
            }
            controlledFfStreamingSkippedAlternatives += intEvidenceValue(
                cleanEvidence,
                "ff_streaming_skipped_alternative_count"
            );
            if (controlledFfStreamingEvidence.size() < MAX_SUMMARIES) {
                controlledFfStreamingEvidence.add(cleanEvidence);
            }
        }

        private static int intEvidenceValue(Map<String, Object> evidence, String key) {
            if (evidence == null || key == null || key.isEmpty()) {
                return 0;
            }
            Object value = evidence.get(key);
            if (value instanceof Number number) {
                return Math.max(0, number.intValue());
            }
            try {
                return Math.max(0, Integer.parseInt(String.valueOf(value)));
            } catch (NumberFormatException ex) {
                return 0;
            }
        }

        @Override
        public void recordFanoutOptimizationFallbackCandidateAccepted() {
            fanoutOptimizationFallbackCandidatesAccepted++;
        }

        private void recordLutSinkPartitionEvaluated() {
            lutSinkPartitionsEvaluated++;
        }

        private void recordLutCandidateBudget(
            int partitionCount,
            int maxCandidateObjects,
            int maxAlternativesPerPartition,
            int candidateTopologyBudget
        ) {
            lutPartitionCount += Math.max(0, partitionCount);
            lutMaxCandidateObjects = Math.max(
                lutMaxCandidateObjects,
                Math.max(0, maxCandidateObjects)
            );
            lutMaxPlacementAlternativesPerPartition = Math.max(
                lutMaxPlacementAlternativesPerPartition,
                Math.max(0, maxAlternativesPerPartition)
            );
            lutCandidateTopologyBudget = Math.max(
                lutCandidateTopologyBudget,
                Math.max(0, candidateTopologyBudget)
            );
        }

        private void recordLutBoundaryPrecheck(LutBoundaryPrecheck precheck) {
            if (precheck == null) {
                return;
            }
            lutBoundaryPrecheckCalls++;
            if (!precheck.accepted()) {
                lutBoundaryPrecheckRejected++;
            }
            lutBoundaryPrecheckDecision = precheck.decision();
            lutBoundaryPrecheckInputCount = precheck.inputCount();
            lutBoundaryPrecheckRejectionReason = precheck.rejectionReason();
            if (lutBoundaryPrecheckEvidence.size() >= MAX_SUMMARIES) {
                return;
            }
            lutBoundaryPrecheckEvidence.add(precheck.toMap());
        }

        private void recordLutSourceFactCacheHit(
            int cacheSize,
            Map<String, Object> evidence
        ) {
            lutSourceFactCacheHits++;
            lutSourceFactCacheSize = Math.max(lutSourceFactCacheSize, Math.max(0, cacheSize));
            recordLutSourceFactCacheEvidence(evidence);
        }

        private void recordLutSourceFactCacheMiss(
            int cacheSize,
            Map<String, Object> evidence
        ) {
            lutSourceFactCacheMisses++;
            lutSourceFactCacheSize = Math.max(lutSourceFactCacheSize, Math.max(0, cacheSize));
            recordLutSourceFactCacheEvidence(evidence);
        }

        private void recordLutSourceFactCacheEvidence(Map<String, Object> evidence) {
            if (
                evidence == null
                    || evidence.isEmpty()
                    || lutSourceFactCacheEvidence.size() >= MAX_SUMMARIES
            ) {
                return;
            }
            lutSourceFactCacheEvidence.add(new LinkedHashMap<>(evidence));
        }

        private void recordLutCandidateTopologyBudgetCapped(
            SinkPartitionPlan partition,
            int allowedAlternatives,
            int requestedAlternatives,
            String reason
        ) {
            lutCandidateTopologiesBudgetCapped++;
            recordPlannerDecision(reason);
            if (lutCandidateBudgetEvidence.size() >= MAX_SUMMARIES) {
                return;
            }
            Map<String, Object> evidence = new LinkedHashMap<>();
            evidence.put("candidate_scope", "lut_cell_clone");
            evidence.put("planner_budget_reason", reason);
            evidence.put("lut_sink_partition_key", partition == null ? "" : partition.partitionKey());
            evidence.put("allowed_alternatives", Math.max(0, allowedAlternatives));
            evidence.put("requested_alternatives", Math.max(0, requestedAlternatives));
            evidence.put("lut_candidate_topology_budget", lutCandidateTopologyBudget);
            evidence.put("lut_candidate_topologies_evaluated", lutCandidatesEvaluated);
            evidence.put("planner_evidence_kind", "budget_pruning");
            lutCandidateBudgetEvidence.add(evidence);
        }

        private void recordLutPlacementIndexBuild(
            long startedNanos,
            int targetCount,
            int regionCount
        ) {
            lutPlacementIndexBuildCalls++;
            lutPlacementIndexTargetCount += Math.max(0, targetCount);
            lutPlacementIndexRegions += Math.max(0, regionCount);
            lutPlacementIndexBuildNanos += Math.max(0L, System.nanoTime() - startedNanos);
        }

        private void recordLutPlacementIndexBuild(
            LutPlacementTargetIndex placementIndex,
            Cell sourceCell
        ) {
            if (placementIndex == null || placementIndex.placementIndexCacheHit()) {
                return;
            }
            lutPlacementIndexBuildCalls++;
            lutPlacementIndexTargetCount += Math.max(
                0,
                placementIndex.targetCountExcluding(sourceSiteName(sourceCell))
            );
            lutPlacementIndexRegions += Math.max(0, placementIndex.regionCount());
            lutPlacementIndexBuildNanos += Math.max(
                0L,
                placementIndex.placementIndexBuildNanos()
            );
        }

        private void recordLutPlacementAlternativeSearch(
            long startedNanos,
            int resultCount
        ) {
            lutPlacementAlternativeSearchCalls++;
            lutPlacementAlternativeResultCount += Math.max(0, resultCount);
            lutPlacementAlternativeSearchNanos += Math.max(0L, System.nanoTime() - startedNanos);
        }

        private void recordLutPlacementTargetsEvaluated(
            List<List<PlacementTarget>> targetAlternatives
        ) {
            if (targetAlternatives == null) {
                return;
            }
            for (List<PlacementTarget> targets : targetAlternatives) {
                lutPlacementTargetsEvaluated += Math.max(0, targets == null ? 0 : targets.size());
            }
        }

        private void recordLutCandidateEvaluated() {
            lutCandidatesEvaluated++;
        }

        private void recordLutCandidateAccepted() {
            lutCandidatesAccepted++;
        }

        private void recordShortConeSourceSearched(
            CriticalNetEvidenceView evidence,
            Net sourceNet,
            Cell sourceCell,
            RecoveredSinkSet recovered
        ) {
            String key = candidateKey(evidence, sourceNet, sourceCell);
            shortConeSourceCandidateKeys.add(key);
            recordCandidate(evidence, sourceNet, sourceCell, recovered);
        }

        private void recordShortConeConeDiscovered() {
            shortConeConesDiscovered++;
        }

        private void recordShortConeDiscoveryRejected(ShortConeModel cone) {
            shortConeRejectedByDiscovery++;
            String reason = shortConeDiscoveryRejectionReason(cone);
            if ("max_cone_depth_exceeded".equals(reason)) {
                shortConeDiscoveryRejectsByDepth++;
            } else if ("max_cone_cells_exceeded".equals(reason)) {
                shortConeDiscoveryRejectsByCellCap++;
            }
        }

        private static String shortConeDiscoveryRejectionReason(ShortConeModel cone) {
            if (cone == null || cone.rejectionEvidence == null) {
                return "";
            }
            Object reason = cone.rejectionEvidence.get("reason");
            return reason instanceof String reasonText ? reasonText : "";
        }

        private void recordShortConeSourceClassRejected() {
            shortConeRejectedBySourceClass++;
        }

        private void recordShortConeBoundaryRejected() {
            shortConeRejectedByBoundary++;
            shortConeCandidatesRejected++;
        }

        private void recordShortConePartitionEvaluated() {
            shortConePartitionsEvaluated++;
        }

        private void recordShortConePlacementTargetsEvaluated(
            List<List<PlacementTarget>> targetAlternatives
        ) {
            if (targetAlternatives == null) {
                return;
            }
            for (List<PlacementTarget> targets : targetAlternatives) {
                shortConePlacementsEvaluated += Math.max(0, targets == null ? 0 : targets.size());
            }
        }

        private void recordShortConeCandidateEvaluated() {
            shortConeCandidatesEvaluated++;
        }

        private void recordShortConeCandidateAccepted() {
            shortConeCandidatesAccepted++;
        }

        private void recordShortConeCandidateRejected(String reason) {
            shortConeCandidatesRejected++;
            if ("short_cone_boundary_unresolved".equals(reason)
                || "short_cone_boundary_fixed_route".equals(reason)
                || "short_cone_no_path_impact_proof".equals(reason)
                || "short_cone_candidate_no_moved_sinks".equals(reason)
                || "short_cone_no_legal_cone_placement".equals(reason)) {
                recordPlannerDecision(reason);
            }
        }

        private void recordShortConeCapBumpConfigured(ReplicationActionParams actionParams) {
            shortConeCapBumpEnabled = actionParams != null
                && actionParams.shortConeModelPositiveCapBumpEnabled;
        }

        private void recordShortConeCapBumpConsidered(Map<String, Object> evidence) {
            shortConeCapBumpConsidered++;
            recordShortConeCapBumpEvidence("considered", evidence);
        }

        private void recordShortConeCapBumpAccepted(Map<String, Object> evidence) {
            shortConeCapBumpAccepted++;
            recordShortConeCapBumpEvidence("accepted_for_timing_gate", evidence);
        }

        private void recordShortConeCapBumpRejected(
            String reason,
            Map<String, Object> evidence
        ) {
            shortConeCapBumpRejected++;
            shortConeCapBumpLastRejectionReason = reason == null ? "" : reason;
            recordPlannerDecision(shortConeCapBumpLastRejectionReason);
            Map<String, Object> rejectedEvidence = new LinkedHashMap<>();
            if (evidence != null) {
                rejectedEvidence.putAll(evidence);
            }
            rejectedEvidence.put("rejection_reason", shortConeCapBumpLastRejectionReason);
            recordShortConeCapBumpEvidence("rejected", rejectedEvidence);
        }

        private void recordShortConeCapBumpEvidence(
            String status,
            Map<String, Object> evidence
        ) {
            if (shortConeCapBumpEvidence.size() >= MAX_SUMMARIES) {
                return;
            }
            Map<String, Object> item = new LinkedHashMap<>();
            item.put("status", status == null ? "" : status);
            if (evidence != null) {
                for (Map.Entry<String, Object> entry : evidence.entrySet()) {
                    if (!"partition".equals(entry.getKey())) {
                        item.put(entry.getKey(), entry.getValue());
                    }
                }
            }
            shortConeCapBumpEvidence.add(item);
        }

        private Map<String, Object> shortConeCapBumpDiagnostics(
            ReplicationActionParams actionParams
        ) {
            Map<String, Object> diagnostics = new LinkedHashMap<>();
            diagnostics.put(
                "short_cone_model_positive_cap_bump_enabled",
                actionParams != null && actionParams.shortConeModelPositiveCapBumpEnabled
            );
            diagnostics.put(
                "max_extra_replicas",
                actionParams == null
                    ? 0
                    : actionParams.shortConeModelPositiveCapBumpMaxExtraReplicas
            );
            diagnostics.put(
                "min_benefit_ps",
                actionParams == null
                    ? 0.0
                    : actionParams.shortConeModelPositiveCapBumpMinBenefitPs
            );
            diagnostics.put(
                "max_candidates",
                actionParams == null
                    ? 0
                    : actionParams.shortConeModelPositiveCapBumpMaxCandidates
            );
            diagnostics.put("configured_enabled_seen", shortConeCapBumpEnabled);
            diagnostics.put("considered", shortConeCapBumpConsidered);
            diagnostics.put("accepted_for_timing_gate", shortConeCapBumpAccepted);
            diagnostics.put("rejected", shortConeCapBumpRejected);
            diagnostics.put("last_rejection_reason", shortConeCapBumpLastRejectionReason);
            diagnostics.put("absolute_changed_caps_remain_hard", true);
            diagnostics.put("evidence_samples", sampleMaps(shortConeCapBumpEvidence, 8));
            return diagnostics;
        }

        @Override
        public int candidateObjectPoolCount() {
            return candidateObjectPoolCount;
        }

        @Override
        public void rejectControlledFfCandidate(
            String reason,
            String message,
            CriticalNetEvidenceView evidence,
            Net sourceNet,
            Cell sourceCell,
            RecoveredSinkSet recovered,
            SinkPartitionPlan partition,
            PlacementTarget target,
            Map<String, Object> scoreComponents
        ) {
            controlledFfCandidatesRejected++;
            String ffRejectionReason = reason == null || reason.isEmpty()
                ? "unknown_controlled_ff_rejection"
                : reason;
            controlledFfRejectionsByReason.put(
                ffRejectionReason,
                controlledFfRejectionsByReason.getOrDefault(ffRejectionReason, 0) + 1
            );
            rejectedCounts.put(reason, rejectedCounts.getOrDefault(reason, 0) + 1);
            String decision = plannerDecisionForRejection(reason, message, scoreComponents);
            recordPlannerDecision(decision);
            recordCandidate(evidence, sourceNet, sourceCell, recovered);
            String key = candidateKey(evidence, sourceNet, sourceCell)
                + "|"
                + reason
                + "|"
                + (partition == null ? "" : partition.partitionKey())
                + "|"
                + (target == null ? "" : target.placementKey());
            if (
                rejectedCandidateSummaries.size() >= MAX_SUMMARIES
                    || !rejectedSummaryKeys.add(key)
            ) {
                return;
            }
            Map<String, Object> summary = candidateSummary(
                evidence,
                sourceNet,
                sourceCell,
                recovered
            );
            summary.put("rejection_reason", reason);
            summary.put("message", message);
            summary.put("ff_driver_planner_decision", decision);
            summary.put("candidate_scope", "controlled_ff_clone");
            if (partition != null) {
                summary.put("selected_replica_sink_pins", partition.replicaGroupPins);
                summary.put("remaining_original_sink_pins", partition.originalGroupPins);
                summary.put("replica_sink_count", partition.replicaGroupPins.size());
                summary.put("original_sink_count", partition.originalGroupPins.size());
            }
            if (target != null) {
                summary.put("placement_site", target.site);
                summary.put("placement_bel", target.bel);
            }
            if (scoreComponents != null && !scoreComponents.isEmpty()) {
                summary.put("planner_score_components", scoreComponents);
            }
            rejectedCandidateSummaries.add(summary);
            recordLoadReliefRejectionSummary(key, reason, summary);
        }

        @Override
        public void rejectSynthetic(
            String reason,
            String message,
            String sourceCellName,
            String sourceNetName
        ) {
            rejectSynthetic(reason, message, sourceCellName, sourceNetName, Map.of());
        }

        @Override
        public void rejectSynthetic(
            String reason,
            String message,
            String sourceCellName,
            String sourceNetName,
            Map<String, Object> extraEvidence
        ) {
            rejectedCounts.put(reason, rejectedCounts.getOrDefault(reason, 0) + 1);
            recordSandboxRejectionEvidence(reason, sourceCellName, sourceNetName, extraEvidence);
            recordSyntheticTimingPrunedCandidate(extraEvidence);
            recordPlannerDecision(plannerDecisionForRejection(reason, message, extraEvidence));
            if (rejectedCandidateSummaries.size() >= MAX_SUMMARIES) {
                return;
            }
            String key = sourceCellName + "|" + sourceNetName + "|" + reason;
            if (!rejectedSummaryKeys.add(key)) {
                return;
            }
            Map<String, Object> summary = new LinkedHashMap<>();
            summary.put("source_cell", sourceCellName);
            summary.put("source_net", sourceNetName);
            summary.put("rejection_reason", reason);
            summary.put("message", message);
            summary.put(
                "ff_driver_planner_decision",
                plannerDecisionForRejection(reason, message, extraEvidence)
            );
            if (extraEvidence != null && !extraEvidence.isEmpty()) {
                summary.putAll(extraEvidence);
            }
            rejectedCandidateSummaries.add(summary);
            recordLoadReliefRejectionSummary(key, reason, summary);
        }

        private void recordSandboxRejectionEvidence(
            String reason,
            String sourceCellName,
            String sourceNetName,
            Map<String, Object> extraEvidence
        ) {
            if (
                !ReplicationCandidateEnvelope.CLUSTERED_SANDBOX_ORIGINAL_NOOP_WINS.equals(reason)
                    && !ReplicationCandidateEnvelope.CLUSTERED_SANDBOX_INFRASTRUCTURE_FAILURE.equals(reason)
            ) {
                return;
            }
            Map<String, Object> evidence = new LinkedHashMap<>();
            evidence.put("rejection_reason", reason == null ? "" : reason);
            evidence.put("source_cell", sourceCellName == null ? "" : sourceCellName);
            evidence.put("source_net", sourceNetName == null ? "" : sourceNetName);
            Object rawEnvelope = extraEvidence == null ? null : extraEvidence.get("candidate_envelope");
            if (rawEnvelope instanceof Map<?, ?> envelope) {
                copySandboxEvidenceField(evidence, envelope, "sandbox_enabled");
                copySandboxEvidenceField(evidence, envelope, "sandbox_worker_count");
                copySandboxEvidenceField(evidence, envelope, "sandbox_execution_mode");
                copySandboxEvidenceField(evidence, envelope, "sandbox_parallel_candidate_count");
                copySandboxEvidenceField(evidence, envelope, "sandbox_candidate_count");
                copySandboxEvidenceField(evidence, envelope, "sandbox_path_ensemble_size");
                copySandboxEvidenceField(evidence, envelope, "sandbox_original_noop_result");
                copySandboxEvidenceField(evidence, envelope, "sandbox_results");
                copySandboxEvidenceField(evidence, envelope, "sandbox_selected_candidate_id");
                copySandboxEvidenceField(evidence, envelope, "sandbox_noop_won");
                copySandboxEvidenceField(evidence, envelope, "sandbox_score_mode");
                copySandboxEvidenceField(evidence, envelope, "noop_score_ps");
                copySandboxEvidenceField(evidence, envelope, "best_edit_score_ps");
                copySandboxEvidenceField(evidence, envelope, "sandbox_score_ps");
                copySandboxEvidenceField(evidence, envelope, "sandbox_worst_full_path_probe_delay_ps");
                copySandboxEvidenceField(evidence, envelope, "noop_worst_rw_delay_ps");
                copySandboxEvidenceField(evidence, envelope, "edit_worst_rw_delay_ps");
                copySandboxEvidenceField(evidence, envelope, "sandbox_delta_ps");
                copySandboxEvidenceField(evidence, envelope, "sandbox_status");
                copySandboxEvidenceField(evidence, envelope, "sandbox_decision_kind");
                copySandboxEvidenceField(evidence, envelope, "sandbox_decision_reason");
                copySandboxEvidenceField(evidence, envelope, "sandbox_decision_message");
                copySandboxEvidenceField(evidence, envelope, "sandbox_failure_reason");
                copySandboxEvidenceField(evidence, envelope, "sandbox_failure_classification");
                copySandboxEvidenceField(evidence, envelope, "sandbox_failure_kind");
                copySandboxEvidenceField(evidence, envelope, "structural_leader_candidate_id");
                copySandboxEvidenceField(evidence, envelope, "final_consideration_candidate_count");
                copySandboxEvidenceField(evidence, envelope, "final_consideration_global_cap");
                copySandboxEvidenceField(evidence, envelope, "final_consideration_pruned_count");
                copySandboxEvidenceField(evidence, envelope, "final_consideration_reasons");
                copySandboxEvidenceField(evidence, envelope, "final_consideration_set");
                copySandboxEvidenceField(evidence, envelope, "sandbox_deduped_candidates");
                copySandboxEvidenceField(evidence, envelope, "sandbox_omitted_tactic_leaders");
            }
            sandboxRejectionEvidence = evidence;
        }

        private static void copySandboxEvidenceField(
            Map<String, Object> target,
            Map<?, ?> source,
            String key
        ) {
            if (target == null || source == null || key == null || !source.containsKey(key)) {
                return;
            }
            target.put(key, source.get(key));
        }

        private Map<String, Object> sandboxRejectionEvidence() {
            return sandboxRejectionEvidence;
        }

        private void recordLoadReliefRejectionSummary(
            String key,
            String reason,
            Map<String, Object> summary
        ) {
            if (
                summary == null
                    || loadReliefRejectionSummaries.size() >= 8
                    || !isLoadReliefPathImpactRejection(reason, summary)
                    || !loadReliefRejectionSummaryKeys.add(key == null ? "" : key)
            ) {
                return;
            }
            loadReliefRejectionSummaries.add(new LinkedHashMap<>(summary));
        }

        private static boolean isLoadReliefPathImpactRejection(
            String reason,
            Map<String, Object> summary
        ) {
            String safeReason = reason == null ? "" : reason;
            if (safeReason.endsWith("_no_path_impact_proof")) {
                return true;
            }
            return containsKeyRecursive(summary, "load_relief_rejection_reason")
                || containsKeyRecursive(summary, "load_relief_path_impact_evidence");
        }

        private static boolean containsKeyRecursive(Map<String, Object> values, String key) {
            if (values == null || key == null || key.isEmpty()) {
                return false;
            }
            if (values.containsKey(key)) {
                return true;
            }
            for (Object value : values.values()) {
                if (value instanceof Map<?, ?> nested) {
                    Map<String, Object> nestedMap = new LinkedHashMap<>();
                    for (Map.Entry<?, ?> entry : nested.entrySet()) {
                        if (entry.getKey() != null) {
                            nestedMap.put(String.valueOf(entry.getKey()), entry.getValue());
                        }
                    }
                    if (containsKeyRecursive(nestedMap, key)) {
                        return true;
                    }
                }
            }
            return false;
        }

        private void recordSyntheticTimingPrunedCandidate(Map<String, Object> extraEvidence) {
            if (extraEvidence == null) {
                return;
            }
            Object candidateScope = extraEvidence.get("candidate_scope");
            if ("lut_cell_clone".equals(candidateScope)) {
                lutCandidatesRejected++;
                lutRejectedByScoreDiagnosis++;
                return;
            }
            if ("short_cone_clone".equals(candidateScope)) {
                shortConeTimingPrunedCandidates++;
                shortConeCandidatesRejected++;
            }
        }

        private List<Map<String, Object>> candidateSummaries() {
            List<Map<String, Object>> summaries = new ArrayList<>();
            int index = 0;
            for (Map<String, Object> summary : candidateSummariesByKey.values()) {
                if (index >= MAX_SUMMARIES) {
                    break;
                }
                summaries.add(summary);
                index++;
            }
            return summaries;
        }

        @Override
        public Map<String, Object> ffSearchSummary(int acceptedPlanCandidates, int rankedPlanCandidates) {
            Map<String, Object> summary = new LinkedHashMap<>();
            putPlacementBucketSummaryFields(summary);
            putBudgetSummaryFields(summary, this);
            putEquivalentDriverIndexSummaryFields(summary, equivalentDriverIndexSummary());
            summary.put("candidate_object_pool_count", candidateObjectPoolCount);
            putPlanningRootSummaryFields(summary);
            summary.put("critical_net_evidence_count", criticalNetEvidenceCount);
            summary.put(
                "critical_net_exploration_scope_count",
                criticalNetExplorationScopeCount
            );
            summary.put(
                "skipped_duplicate_critical_net_scope_count",
                skippedDuplicateCriticalNetScopeCount
            );
            summary.put("critical_net_scope_dedup_policy", "source_net_pin_sink_v1");
            summary.put("ff_sources_searched", ffSourceCandidateKeys.size());
            summary.put("raw_ff_partition_count", controlledFfRawPartitions);
            summary.put("oriented_ff_partition_count", controlledFfOrientedPartitions);
            summary.put("deduped_ff_partition_count", controlledFfOrientedPartitions);
            summary.put("bounded_ff_partition_count", controlledFfBoundedPartitions);
            summary.put("ff_partition_ordering_policy", "cheap_fmax_impact_v1");
            summary.put("sink_partitions_evaluated", controlledFfSinkPartitionsEvaluated);
            summary.put("legal_site_bel_choices_evaluated", controlledFfPlacementTargetsEvaluated);
            summary.put(
                "ff_placement_frontier_policy",
                "nondominated_existing_metrics_v1"
            );
            summary.put(
                "ff_placement_ordering_policy",
                "cheap_quality_before_assessment_v1"
            );
            summary.put(
                "ff_placement_frontier_cap_per_partition",
                controlledFfPlacementFrontierCapPerPartition
            );
            summary.put(
                "ff_placement_frontier_partition_count",
                controlledFfPlacementFrontierPartitions
            );
            summary.put(
                "ff_placement_frontier_generated_count",
                controlledFfPlacementFrontierGenerated
            );
            summary.put(
                "ff_placement_frontier_valid_count",
                controlledFfPlacementFrontierValid
            );
            summary.put(
                "ff_placement_frontier_kept_count",
                controlledFfPlacementFrontierKept
            );
            summary.put(
                "ff_placement_frontier_dropped_dominated_count",
                controlledFfPlacementFrontierDroppedDominated
            );
            summary.put(
                "ff_placement_frontier_dropped_cap_count",
                controlledFfPlacementFrontierDroppedCap
            );
            summary.put(
                "ff_placement_frontier_evidence",
                sampleMaps(controlledFfPlacementFrontierEvidence, 8)
            );
            summary.put("ff_streaming_policy", "best_first_value_threshold_v1");
            summary.put(
                "ff_exact_duplicate_plan_deduped_count",
                controlledFfExactDuplicatePlanDeduped
            );
            summary.put("ff_streaming_stopped", controlledFfStreamingStopped > 0);
            summary.put("ff_streaming_stopped_count", controlledFfStreamingStopped);
            summary.put(
                "ff_streaming_skipped_alternative_count",
                controlledFfStreamingSkippedAlternatives
            );
            summary.put(
                "ff_streaming_stop_reasons",
                new LinkedHashMap<>(controlledFfStreamingStopReasons)
            );
            summary.put(
                "ff_streaming_evidence",
                sampleMaps(controlledFfStreamingEvidence, 8)
            );
            summary.put("ff_feasibility_check_count", controlledFfFeasibilityChecks);
            summary.put("ff_cache", ffCacheSummary);
            summary.put(
                "ff_feasibility_rejected_count",
                controlledFfFeasibilityRejected
            );
            summary.put(
                "ff_feasibility_rejections_by_reason",
                new LinkedHashMap<>(controlledFfFeasibilityRejectionsByReason)
            );
            summary.put(
                "ff_feasibility_evidence",
                sampleMaps(controlledFfFeasibilityEvidence, 8)
            );
            summary.put("controlled_candidates_evaluated", controlledFfCandidatesEvaluated);
            summary.put("controlled_candidates_rejected", controlledFfCandidatesRejected);
            summary.put("controlled_candidates_accepted", controlledFfCandidatesAccepted);
            summary.put(
                "controlled_ff_rejections_by_reason",
                new LinkedHashMap<>(controlledFfRejectionsByReason)
            );
            summary.put(
                "accepted_controlled_lone_ff_clone_count",
                controlledFfLoneCandidatesAccepted
            );
            summary.put(
                "accepted_controlled_multi_ff_clone_count",
                controlledFfMultiCandidatesAccepted
            );
            summary.put(
                "accepted_site_local_d_try_then_prove_count",
                controlledFfSpeculativeCandidatesAccepted
            );
            summary.put(
                "accepted_speculative_controlled_ff_clone_count",
                controlledFfSpeculativeCandidatesAccepted
            );
            summary.put(
                "fanout_optimization_fallback_candidates",
                fanoutOptimizationFallbackCandidatesAccepted
            );
            summary.put("accepted_plan_candidate_count", acceptedPlanCandidates);
            summary.put("ranked_plan_candidate_count", rankedPlanCandidates);
            summary.put("rejected_counts_by_reason", rejectedCounts);
            summary.put("timing_estimate_params", timingEstimateParams);
            summary.put("active_scoring_thresholds", activeScoringThresholds);
            summary.put("planner_decision_counts", plannerDecisionCounts);
            summary.put("runtime_counters", runtimeCounters());
            summary.put(
                "rejected_for_sink_ambiguity",
                plannerDecisionCounts.getOrDefault("sink_ownership_unproven", 0)
            );
            summary.put(
                "rejected_for_d_boundary_topology",
                rejectedCounts.getOrDefault("site_local_or_unrouted_d_boundary", 0)
                    + rejectedCounts.getOrDefault("unproven_d_boundary_physical_evidence", 0)
                    + rejectedCounts.getOrDefault("unsafe_ff_data_boundary", 0)
            );
            summary.put(
                "rejected_for_control_compatibility",
                rejectedCounts.getOrDefault("incompatible_ff_clock_boundary", 0)
                    + rejectedCounts.getOrDefault("fixed_ff_boundary_route", 0)
            );
            summary.put(
                "compound_ff_clone_required_count",
                plannerDecisionCounts.getOrDefault("compound_ff_clone_required", 0)
            );
            summary.put(
                "lone_ff_clone_physically_invalid_count",
                plannerDecisionCounts.getOrDefault("lone_ff_clone_physically_invalid", 0)
            );
            summary.put(
                "bounded_search_cap_exceeded_count",
                plannerDecisionCounts.getOrDefault("bounded_search_cap_exceeded", 0)
            );
            summary.put(
                "state_or_fsm_source_rejected_count",
                plannerDecisionCounts.getOrDefault("state_or_fsm_driver", 0)
            );
            summary.put(
                "valid_protocol_source_rejected_count",
                plannerDecisionCounts.getOrDefault("valid_ready_protocol_driver", 0)
            );
            summary.put(
                "control_enable_source_rejected_count",
                plannerDecisionCounts.getOrDefault("enable_or_control_driver", 0)
            );
            summary.put(
                "unknown_control_risk_rejected_count",
                plannerDecisionCounts.getOrDefault("unknown_control_risk", 0)
            );
            summary.put(
                "large_fanout_cluster_partition_found_count",
                rejectedCounts.getOrDefault("large_fanout_sink_proof_exceeds_runtime_cap", 0)
            );
            summary.put(
                "applied_controlled_lone_ff_clone_count",
                controlledFfLoneCandidatesAccepted
            );
            summary.put(
                "applied_controlled_multi_ff_clone_count",
                controlledFfMultiCandidatesAccepted
            );
            summary.put(
                "fanout_optimization_fallback_status",
                fanoutOptimizationFallbackCandidatesAccepted > 0 ? "planned_as_baseline" : "not_planned"
            );
            summary.put(
                "fanout_optimization_fallback_not_tried_reason",
                fanoutOptimizationFallbackCandidatesAccepted > 0
                    ? ""
                    : fallbackNotPlannedReason()
            );
            summary.put(
                "sample_rejected_controlled_candidates",
                sampleMaps(rejectedCandidateSummaries, 8)
            );
            summary.put(
                "load_relief_rejected_candidate_samples",
                sampleMaps(loadReliefRejectionSummaries, 8)
            );
            return summary;
        }

        private Map<String, Object> lutSearchSummary(
            int acceptedPlanCandidates,
            int rankedPlanCandidates
        ) {
            Map<String, Object> summary = new LinkedHashMap<>();
            putPlacementBucketSummaryFields(summary);
            putBudgetSummaryFields(summary, this);
            putEquivalentDriverIndexSummaryFields(summary, equivalentDriverIndexSummary());
            putPlanningRootSummaryFields(summary);
            summary.put("critical_net_evidence_count", criticalNetEvidenceCount);
            summary.put(
                "critical_net_exploration_scope_count",
                criticalNetExplorationScopeCount
            );
            summary.put(
                "skipped_duplicate_critical_net_scope_count",
                skippedDuplicateCriticalNetScopeCount
            );
            summary.put("critical_net_scope_dedup_policy", "source_net_pin_sink_v1");
            summary.put("lut_sources_searched", lutSourceCandidateKeys.size());
            summary.put("lut_partition_count", lutPartitionCount);
            summary.put("partitions_searched", lutSinkPartitionsEvaluated);
            summary.put("placement_targets_searched", lutPlacementTargetsEvaluated);
            summary.put("lut_placement_search_mode", "indexed_by_region");
            summary.put("lut_boundary_precheck_status", lutBoundaryPrecheckStatus());
            summary.put("lut_boundary_precheck_decision", lutBoundaryPrecheckDecision);
            summary.put("lut_boundary_precheck_input_count", lutBoundaryPrecheckInputCount);
            summary.put(
                "lut_boundary_precheck_rejection_reason",
                lutBoundaryPrecheckRejectionReason
            );
            summary.put(
                "lut_boundary_precheck_evidence",
                sampleMaps(lutBoundaryPrecheckEvidence, 8)
            );
            summary.put("lut_boundary_precheck_calls", lutBoundaryPrecheckCalls);
            summary.put("lut_boundary_precheck_rejected", lutBoundaryPrecheckRejected);
            summary.put("lut_source_fact_cache_hits", lutSourceFactCacheHits);
            summary.put("lut_source_fact_cache_misses", lutSourceFactCacheMisses);
            summary.put("lut_source_fact_cache_size", lutSourceFactCacheSize);
            summary.put(
                "lut_source_fact_cache_evidence",
                sampleMaps(lutSourceFactCacheEvidence, 8)
            );
            summary.put("lut_max_candidate_objects", lutMaxCandidateObjects);
            summary.put(
                "lut_max_placement_alternatives_per_partition",
                lutMaxPlacementAlternativesPerPartition
            );
            summary.put("lut_candidate_topology_budget", lutCandidateTopologyBudget);
            summary.put("lut_candidate_topologies_evaluated", lutCandidatesEvaluated);
            summary.put(
                "lut_candidate_topologies_budget_capped",
                lutCandidateTopologiesBudgetCapped
            );
            summary.put(
                "lut_candidate_budget_evidence",
                sampleMaps(lutCandidateBudgetEvidence, 8)
            );
            summary.put("lut_placement_index_target_count", lutPlacementIndexTargetCount);
            summary.put("lut_placement_index_regions", lutPlacementIndexRegions);
            summary.put("lut_placement_index_build_calls", lutPlacementIndexBuildCalls);
            summary.put(
                "lut_placement_index_build_ms",
                roundedMetric(nanosToMillis(lutPlacementIndexBuildNanos))
            );
            summary.put(
                "lut_placement_alternative_search_calls",
                lutPlacementAlternativeSearchCalls
            );
            summary.put(
                "lut_placement_alternative_result_count",
                lutPlacementAlternativeResultCount
            );
            summary.put(
                "lut_placement_alternative_search_ms",
                roundedMetric(nanosToMillis(lutPlacementAlternativeSearchNanos))
            );
            summary.put("candidate_topologies_evaluated", lutCandidatesEvaluated);
            summary.put("candidate_topologies_accepted", lutCandidatesAccepted);
            summary.put("candidate_topologies_rejected", lutCandidatesRejected);
            summary.put("rejected_by_source_class", lutRejectedBySourceClass);
            summary.put("rejected_by_sink_proof", lutRejectedBySinkProof);
            summary.put("rejected_by_boundary_topology", lutRejectedByBoundaryTopology);
            summary.put("rejected_by_score_diagnosis", lutRejectedByScoreDiagnosis);
            summary.put("timing_estimate_params", timingEstimateParams);
            summary.put("active_scoring_thresholds", activeScoringThresholds);
            summary.put("accepted_plan_candidate_count", acceptedPlanCandidates);
            summary.put("ranked_plan_candidate_count", rankedPlanCandidates);
            summary.put("applied", 0);
            summary.put("promoted", 0);
            summary.put("applied_candidate_count", 0);
            summary.put("promoted_candidate_count", 0);
            summary.put("rejected_counts_by_reason", rejectedCounts);
            summary.put(
                "load_relief_rejected_candidate_samples",
                sampleMaps(loadReliefRejectionSummaries, 8)
            );
            return summary;
        }

        private Map<String, Object> runtimeCounters() {
            Map<String, Object> counters = new LinkedHashMap<>();
            putPlacementBucketSummaryFields(counters);
            putBudgetSummaryFields(counters, this);
            putEquivalentDriverIndexSummaryFields(counters, equivalentDriverIndexSummary());
            putPlanningRootSummaryFields(counters);
            counters.put("critical_net_evidence_count", criticalNetEvidenceCount);
            counters.put(
                "critical_net_exploration_scope_count",
                criticalNetExplorationScopeCount
            );
            counters.put(
                "skipped_duplicate_critical_net_scope_count",
                skippedDuplicateCriticalNetScopeCount
            );
            counters.put("critical_net_scope_dedup_policy", "source_net_pin_sink_v1");
            counters.put("sink_recovery_calls", sinkRecoveryCalls);
            counters.put("sink_recovery_ms", roundedMetric(nanosToMillis(sinkRecoveryNanos)));
            counters.put("sink_recovery_cache_hits", sinkRecoveryCacheHits);
            counters.put("sink_recovery_cache_misses", sinkRecoveryCacheMisses);
            counters.put("short_cone_discovery_calls", shortConeDiscoveryCalls);
            counters.put("short_cone_unique_discovery_keys", shortConeUniqueDiscoveryKeys);
            counters.put("short_cone_discovery_cache_hits", shortConeDiscoveryCacheHits);
            counters.put("short_cone_discovery_cache_misses", shortConeDiscoveryCacheMisses);
            counters.put("short_cone_discovery_cache_key_count", shortConeDiscoveryCacheKeyCount);
            counters.put(
                "short_cone_discovery_ms",
                roundedMetric(nanosToMillis(shortConeDiscoveryNanos))
            );
            counters.put(
                "short_cone_source_classification_ms",
                roundedMetric(nanosToMillis(shortConeSourceClassificationNanos))
            );
            counters.put(
                "short_cone_discovery_rejects_by_depth",
                shortConeDiscoveryRejectsByDepth
            );
            counters.put(
                "short_cone_discovery_rejects_by_cell_cap",
                shortConeDiscoveryRejectsByCellCap
            );
            counters.put("short_cone_pre_cone_rejects", shortConePreConeRejects);
            counters.put("short_cone_placement_search_calls", shortConePlacementSearchCalls);
            counters.put(
                "short_cone_placement_search_ms",
                roundedMetric(nanosToMillis(shortConePlacementSearchNanos))
            );
            counters.put("short_cone_boundary_evidence_calls", shortConeBoundaryEvidenceCalls);
            counters.put(
                "short_cone_boundary_evidence_ms",
                roundedMetric(nanosToMillis(shortConeBoundaryEvidenceNanos))
            );
            counters.put("placement_index_build_calls", placementIndexBuildCalls);
            counters.put("placement_index_target_count", placementIndexTargetCount);
            counters.put(
                "placement_index_build_ms",
                roundedMetric(nanosToMillis(placementIndexBuildNanos))
            );
            counters.put("placement_alternative_search_calls", placementAlternativeSearchCalls);
            counters.put("placement_alternative_result_count", placementAlternativeResultCount);
            counters.put(
                "ff_placement_frontier_generated_count",
                controlledFfPlacementFrontierGenerated
            );
            counters.put(
                "ff_placement_frontier_valid_count",
                controlledFfPlacementFrontierValid
            );
            counters.put(
                "ff_placement_frontier_kept_count",
                controlledFfPlacementFrontierKept
            );
            counters.put(
                "placement_alternative_search_ms",
                roundedMetric(nanosToMillis(placementAlternativeSearchNanos))
            );
            counters.put("ff_feasibility_check_count", controlledFfFeasibilityChecks);
            counters.put(
                "ff_feasibility_rejected_count",
                controlledFfFeasibilityRejected
            );
            counters.put("controlled_ff_assessment_calls", controlledFfAssessmentCalls);
            counters.put(
                "controlled_ff_assessment_ms",
                roundedMetric(nanosToMillis(controlledFfAssessmentNanos))
            );
            return counters;
        }

        private Map<String, Integer> timingPruneReasonCounts() {
            Map<String, Integer> counts = new LinkedHashMap<>();
            for (String reason : List.of(
                "short_cone_boundary_cost_unfavorable",
                "short_cone_clone_count_no_marginal_benefit"
            )) {
                int count = rejectedCounts.getOrDefault(reason, 0);
                if (count > 0) {
                    counts.put(reason, count);
                }
            }
            if (rejectedCounts.getOrDefault("cross_tactic_insufficient_rank_score", 0) > 0) {
                counts.put(
                    "cross_tactic_insufficient_rank_score_legacy_diagnostic",
                    rejectedCounts.getOrDefault("cross_tactic_insufficient_rank_score", 0)
                );
            }
            return counts;
        }

        private String lutBoundaryPrecheckStatus() {
            if (lutBoundaryPrecheckCalls == 0) {
                return "not_run";
            }
            if (lutBoundaryPrecheckRejected > 0) {
                return "rejected";
            }
            return "accepted";
        }

        private static double nanosToMillis(long nanos) {
            return nanos / 1_000_000.0;
        }

        private static String plannerDecisionFromComponents(Map<String, Object> scoreComponents) {
            if (scoreComponents != null) {
                Object decision = scoreComponents.get("ff_driver_planner_decision");
                if (decision instanceof String decisionText && !decisionText.isEmpty()) {
                    return decisionText;
                }
                Object admission = scoreComponents.get("pre_apply_admission");
                if (admission instanceof String admissionText && !admissionText.isEmpty()) {
                    return admissionText;
                }
            }
            return "controlled_ff_clone_allowed";
        }

        private void recordPlannerDecision(String decision) {
            if (decision == null || decision.isEmpty()) {
                return;
            }
            plannerDecisionCounts.put(
                decision,
                plannerDecisionCounts.getOrDefault(decision, 0) + 1
            );
        }

        private void recordLutRejection(String reason, Cell sourceCell) {
            if (!isSupportedLutCell(sourceCell)) {
                return;
            }
            lutCandidatesRejected++;
            if (reason != null && reason.startsWith("pre_apply_lut_")) {
                lutRejectedBySourceClass++;
                return;
            }
            if ("unrecoverable_source_net_sinks".equals(reason)
                || "multi_logical_sink_behind_site_pin_unresolved".equals(reason)) {
                lutRejectedBySinkProof++;
                return;
            }
            if (reason != null && (
                reason.startsWith("lut_input_boundary_")
                    || "control_like_input_risk_too_high".equals(reason)
                    || "lut_placement_target_unavailable".equals(reason)
            )) {
                lutRejectedByBoundaryTopology++;
                return;
            }
            if (reason != null && (
                "critical_sink_not_moved".equals(reason)
                    || "replica_not_closer_to_critical_sink".equals(reason)
                    || "input_boundary_cost_dominates_output_savings".equals(reason)
                    || "clone_count_overhead_too_high".equals(reason)
                    || "selected_moved_group_too_small_to_matter".equals(reason)
                    || "lut_no_path_impact_proof".equals(reason)
            )) {
                lutRejectedByScoreDiagnosis++;
            }
        }

        private String fallbackNotPlannedReason() {
            if (rejectedCounts.getOrDefault("pre_apply_state_or_fsm_source", 0) > 0
                || rejectedCounts.getOrDefault("pre_apply_valid_protocol_source", 0) > 0
                || rejectedCounts.getOrDefault("pre_apply_control_enable_source", 0) > 0
                || rejectedCounts.getOrDefault("pre_apply_reset_or_clock_like_source", 0) > 0
                || rejectedCounts.getOrDefault("pre_apply_unknown_control_risk", 0) > 0) {
                return "fallback_not_safe_for_non_data_ff_source";
            }
            if (rejectedCounts.getOrDefault("site_local_or_unrouted_d_boundary", 0) > 0) {
                return "fallback_suppressed_for_proven_site_local_or_unrouted_d_boundary";
            }
            if (rejectedCounts.getOrDefault("large_fanout_sink_proof_exceeds_runtime_cap", 0) > 0) {
                return "fallback_not_safe_without_bounded_large_fanout_sink_proof";
            }
            if (rejectedCounts.getOrDefault("ff_no_path_impact_proof", 0) > 0) {
                return "fallback_suppressed_for_missing_ff_path_impact_proof";
            }
            if (rejectedCounts.getOrDefault("unsafe_replication_source_net", 0) > 0) {
                return "fallback_not_safe_for_control_or_valid_source";
            }
            if (rejectedCounts.getOrDefault("unrecoverable_source_net_sinks", 0) > 0) {
                return "fallback_not_safe_without_exact_sink_ownership";
            }
            return "no_safe_fanout_optimization_baseline_candidate";
        }

        private String finalPlanningRejectionReason() {
            if (rejectedCounts.getOrDefault(
                ReplicationCandidateEnvelope.CLUSTERED_SANDBOX_INFRASTRUCTURE_FAILURE,
                0
            ) > 0) {
                return ReplicationCandidateEnvelope.CLUSTERED_SANDBOX_INFRASTRUCTURE_FAILURE;
            }
            if (rejectedCounts.getOrDefault(
                ReplicationCandidateEnvelope.CLUSTERED_SANDBOX_ORIGINAL_NOOP_WINS,
                0
            ) > 0) {
                return ReplicationCandidateEnvelope.CLUSTERED_SANDBOX_ORIGINAL_NOOP_WINS;
            }
            if (rejectedCounts.getOrDefault("pre_apply_state_or_fsm_source", 0) > 0) {
                return "pre_apply_state_or_fsm_source";
            }
            if (rejectedCounts.getOrDefault("pre_apply_valid_protocol_source", 0) > 0) {
                return "pre_apply_valid_protocol_source";
            }
            if (rejectedCounts.getOrDefault("pre_apply_control_enable_source", 0) > 0) {
                return "pre_apply_control_enable_source";
            }
            if (rejectedCounts.getOrDefault("pre_apply_reset_or_clock_like_source", 0) > 0) {
                return "pre_apply_reset_or_clock_like_source";
            }
            if (rejectedCounts.getOrDefault("pre_apply_unknown_control_risk", 0) > 0) {
                return "pre_apply_unknown_control_risk";
            }
            if (rejectedCounts.getOrDefault(
                EQUIVALENT_DRIVER_CURRENT_WIRING_STRUCTURAL_BASELINE_WINS,
                0
            ) > 0) {
                return EQUIVALENT_DRIVER_CURRENT_WIRING_STRUCTURAL_BASELINE_WINS;
            }
            for (String shortConeReason : List.of(
                "short_cone_source_control_like",
                "short_cone_boundary_unresolved",
                "short_cone_boundary_fixed_route",
                "short_cone_boundary_cost_unfavorable",
                "short_cone_internal_cost_dominates_output_savings",
                "short_cone_clone_count_no_marginal_benefit",
                "short_cone_no_legal_cone_placement",
                "short_cone_discovery_failed",
                "short_cone_no_path_impact_proof",
                "short_cone_candidate_no_moved_sinks",
                "pre_apply_short_cone_state_or_fsm_source",
                "pre_apply_short_cone_valid_protocol_source",
                "pre_apply_short_cone_control_source",
                "pre_apply_short_cone_reset_or_clock_like_source",
                "pre_apply_short_cone_unknown_control_risk",
                "pre_apply_unsupported_short_cone_source",
                "short_cone_boundary_inputs_unavailable",
                "short_cone_boundary_unresolved_input",
                "short_cone_boundary_fixed_input",
                "short_cone_boundary_control_like_input",
                "short_cone_boundary_site_local_or_unrouted_input",
                "short_cone_boundary_unsafe_for_targeted_repair",
                "short_cone_boundary_hard_unextendable_input"
            )) {
                if (rejectedCounts.getOrDefault(shortConeReason, 0) > 0) {
                    return shortConeReason;
                }
            }
            String dominantLutReason = dominantLutRejectionReason();
            if (!dominantLutReason.isEmpty()) {
                return dominantLutReason;
            }
            String timingPruningReason = dominantTimingPruningReason();
            if (!timingPruningReason.isEmpty()) {
                return timingPruningReason;
            }
            if (
                rejectedCounts.getOrDefault("ff_no_path_impact_proof", 0) > 0
                    && controlledFfCandidatesAccepted == 0
            ) {
                return "ff_no_path_impact_proof";
            }
            if (
                rejectedCounts.getOrDefault("large_fanout_sink_proof_exceeds_runtime_cap", 0) > 0
                    && controlledFfCandidatesAccepted == 0
            ) {
                return "large_fanout_sink_proof_exceeds_runtime_cap";
            }
            return "replication_planning_no_supported_replication_candidate";
        }

        private String dominantTimingPruningReason() {
            String dominantReason = "";
            int dominantCount = 0;
            for (String reason : List.of(
                "short_cone_boundary_cost_unfavorable",
                "short_cone_clone_count_no_marginal_benefit",
                "cross_tactic_insufficient_rank_score",
                ReplicationCandidateEnvelope.CLUSTERED_SANDBOX_INFRASTRUCTURE_FAILURE,
                ReplicationCandidateEnvelope.CLUSTERED_SANDBOX_ORIGINAL_NOOP_WINS,
                EQUIVALENT_DRIVER_CURRENT_WIRING_STRUCTURAL_BASELINE_WINS
            )) {
                int count = rejectedCounts.getOrDefault(reason, 0);
                if (count > dominantCount) {
                    dominantReason = reason;
                    dominantCount = count;
                }
            }
            return dominantReason;
        }

        private String dominantLutRejectionReason() {
            if (lutCandidatesAccepted > 0 || lutSourceCandidateKeys.isEmpty()) {
                return "";
            }
            String dominantReason = "";
            int dominantCount = 0;
            for (String lutReason : List.of(
                "pre_apply_lut_state_or_fsm_source",
                "pre_apply_lut_valid_protocol_source",
                "pre_apply_lut_control_source",
                "pre_apply_lut_reset_or_clock_like_source",
                "pre_apply_lut_unknown_control_risk",
                "pre_apply_unsupported_lut_source",
                "unrecoverable_source_net_sinks",
                "multi_logical_sink_behind_site_pin_unresolved",
                "lut_input_boundary_control_like",
                "lut_input_boundary_unresolved",
                "lut_input_boundary_unsafe_for_repair",
                "lut_placement_target_unavailable",
                "critical_sink_not_moved",
                "replica_not_closer_to_critical_sink",
                "input_boundary_cost_dominates_output_savings",
                "clone_count_overhead_too_high",
                "selected_moved_group_too_small_to_matter",
                "lut_no_path_impact_proof",
                "control_like_input_risk_too_high"
            )) {
                int count = rejectedCounts.getOrDefault(lutReason, 0);
                if (count > dominantCount) {
                    dominantReason = lutReason;
                    dominantCount = count;
                }
            }
            return dominantReason;
        }

        private static String plannerDecisionForRejection(
            String reason,
            String message,
            Map<String, Object> scoreComponents
        ) {
            if (scoreComponents != null) {
                Object decision = scoreComponents.get("ff_driver_planner_decision");
                if (decision instanceof String decisionText && !decisionText.isEmpty()) {
                    return decisionText;
                }
                Object sourceDecision = scoreComponents.get("data_source_planner_decision");
                if (sourceDecision instanceof String decisionText && !decisionText.isEmpty()) {
                    return decisionText;
                }
                Object shortConeSourceDecision = scoreComponents.get("short_cone_source_planner_decision");
                if (shortConeSourceDecision instanceof String decisionText && !decisionText.isEmpty()) {
                    return decisionText;
                }
                Object shortConeBoundaryDecision = scoreComponents.get("short_cone_boundary_planner_decision");
                if (shortConeBoundaryDecision instanceof String decisionText && !decisionText.isEmpty()) {
                    return decisionText;
                }
                Object lutBoundaryPrecheckDecision = scoreComponents.get("lut_boundary_precheck_decision");
                if (lutBoundaryPrecheckDecision instanceof String decisionText && !decisionText.isEmpty()) {
                    return decisionText;
                }
                Object lutPlannerDecision = scoreComponents.get("lut_planner_decision");
                if (lutPlannerDecision instanceof String decisionText && !decisionText.isEmpty()) {
                    return decisionText;
                }
            }
            if ("unrecoverable_source_net_sinks".equals(reason)) {
                return "sink_ownership_unproven";
            }
            if (reason != null && reason.startsWith("short_cone_")) {
                return reason;
            }
            return controlledFfDecisionFromReason(reason);
        }

        private static String candidateKey(
            CriticalNetEvidenceView evidence,
            Net sourceNet,
            Cell sourceCell
        ) {
            String netName = sourceNet == null ? evidence.netName() : sourceNet.getName();
            String cellName = sourceCell == null ? evidence.sourceCellName() : sourceCell.getName();
            return cellName + "|" + netName;
        }

        private static Map<String, Object> candidateSummary(
            CriticalNetEvidenceView evidence,
            Net sourceNet,
            Cell sourceCell,
            RecoveredSinkSet recovered
        ) {
            Map<String, Object> summary = new LinkedHashMap<>();
            summary.put("source_cell", sourceCell == null ? evidence.sourceCellName() : sourceCell.getName());
            summary.put("source_net", sourceNet == null ? evidence.netName() : sourceNet.getName());
            summary.put("source_pin", evidence.sourcePinName());
            summary.put("critical_sink_pin", evidence.sinkPinName());
            summary.put("critical_path_index", evidence.criticalPathIndex());
            summary.put(
                "critical_path_slack_ns",
                Double.isFinite(evidence.criticalPathSlackNs())
                    ? roundedSignedMetric(evidence.criticalPathSlackNs())
                    : null
            );
            summary.put(
                "critical_path_slack_deficit_ps",
                roundedMetric(evidence.criticalPathSlackDeficitPs())
            );
            putPlanningRootEvidence(summary, evidence);
            summary.put("primitive_type", sourceCell == null ? null : sourceCell.getType());
            summary.put("source_site", sourceCell == null ? null : sourceCell.getSiteName());
            summary.put("source_bel", sourceCell == null ? null : sourceCell.getBELName());
            summary.put("fanout", sourceNet == null ? 0 : sourceNet.getFanOut());
            summary.put(
                "sink_site_pin_count",
                sourceNet == null || sourceNet.getSinkPins() == null
                    ? 0
                    : sourceNet.getSinkPins().size()
            );
            summary.put("clock_net", sourceNet != null && sourceNet.isClockNet());
            summary.put("static_net", sourceNet != null && sourceNet.isStaticNet());
            summary.put("fixed_route", sourceNet != null && routeFixed(sourceNet));
            summary.put(
                "name_class",
                sourceNet == null ? "unresolved" : replicationNameClass(sourceNet.getName())
            );
            enrichRecoveredSummary(summary, recovered);
            return summary;
        }

        private static void enrichRecoveredSummary(
            Map<String, Object> summary,
            RecoveredSinkSet recovered
        ) {
            if (recovered == null) {
                return;
            }
            summary.put("logical_sink_count", recovered.logicalPins.size());
            summary.put("physical_site_pin_count", recovered.physicalSitePins.size());
            summary.put("sample_logical_sinks", sampleStrings(recovered.logicalPins, 8));
            summary.put(
                "control_sink_count",
                countControlLogicalSinkPins(recovered.logicalPins)
            );
            summary.put("site_evidence_error", recovered.siteEvidenceError());
            if (!recovered.sinkRecoveryAmbiguity.isEmpty()) {
                summary.put("sink_recovery_ambiguity", recovered.sinkRecoveryAmbiguity);
            }
            summary.put("grouped_sink_proof_count", recovered.groupedSinkProofs.size());
            if (!recovered.groupedSinkProofs.isEmpty()) {
                summary.put("grouped_sink_proofs", sampleMaps(recovered.groupedSinkProofs, 4));
            }
            summary.put("atomic_sink_group_count", recovered.atomicSinkGroups.size());
            if (!recovered.atomicSinkGroups.isEmpty()) {
                summary.put("atomic_sink_groups", sampleMaps(recovered.atomicSinkGroups, 4));
            }
        }

        private static String replicationNameClass(String netName) {
            if (clockLike(netName)) {
                return "clock_like";
            }
            if (staticLike(netName)) {
                return "static_like";
            }
            if (controlLike(netName)) {
                return "control_like";
            }
            return "data_like";
        }
    }

    private static final class ReplicationChangeSet {
        private final Design design;
        private final String replicationType;
        private final String workerMethod;
        private final String sourceNetName;
        private final String sourcePrimitiveType;
        private final String sourcePhysicalDriverPin;
        private final boolean sourceIsBroadControl;
        private final List<String> changedCells;
        private final List<String> replicaCells;
        private final List<String> replicaNets;
        private final List<String> changedNets;
        private final List<Map<String, Object>> originalSinks;
        private final List<Map<String, Object>> sinkPartition;
        private final Map<String, List<String>> sinkRepartition;
        private final List<Map<String, Object>> preservedBoundaryPins;
        private final Map<String, Object> variantProof;
        private final String sourceToReplica;
        private final String evidenceError;

        private ReplicationChangeSet(
            Design design,
            String replicationType,
            String workerMethod,
            String sourceNetName,
            String sourcePrimitiveType,
            String sourcePhysicalDriverPin,
            boolean sourceIsBroadControl,
            List<String> changedCells,
            List<String> replicaCells,
            List<String> replicaNets,
            List<String> changedNets,
            List<Map<String, Object>> originalSinks,
            List<Map<String, Object>> sinkPartition,
            Map<String, List<String>> sinkRepartition,
            List<Map<String, Object>> preservedBoundaryPins,
            Map<String, Object> variantProof,
            String sourceToReplica,
            String evidenceError
        ) {
            this.design = design;
            this.replicationType = replicationType;
            this.workerMethod = workerMethod;
            this.sourceNetName = sourceNetName;
            this.sourcePrimitiveType = sourcePrimitiveType;
            this.sourcePhysicalDriverPin = sourcePhysicalDriverPin;
            this.sourceIsBroadControl = sourceIsBroadControl;
            this.changedCells = changedCells;
            this.replicaCells = replicaCells;
            this.replicaNets = replicaNets;
            this.changedNets = changedNets;
            this.originalSinks = originalSinks;
            this.sinkPartition = sinkPartition;
            this.sinkRepartition = sinkRepartition;
            this.preservedBoundaryPins = preservedBoundaryPins;
            this.variantProof = variantProof;
            this.sourceToReplica = sourceToReplica;
            this.evidenceError = evidenceError;
        }

        private static ReplicationChangeSet incompleteEvidence(
            Design design,
            ReplicationApplyPlan plan,
            SourceSafetyEvidence sourceSafety,
            String evidenceError
        ) {
            return new ReplicationChangeSet(
                design,
                plan.replicationType,
                workerMethodForReplicationType(plan.replicationType),
                plan.sourceNetName,
                null,
                null,
                sourceSafety.isBroadControl,
                List.of(),
                List.of(),
                List.of(),
                List.of(plan.sourceNetName),
                List.of(),
                List.of(),
                Map.of(),
                List.of(),
                Map.of(),
                sourceToReplicaForReplicationType(plan.replicationType),
                evidenceError
            );
        }

        private static ReplicationChangeSet fromTacticResult(TacticMutationResult result) {
            return new ReplicationChangeSet(
                result.design,
                result.replicationType,
                result.workerMethod,
                result.sourceNetName,
                result.sourcePrimitiveType,
                result.sourcePhysicalDriverPin,
                result.sourceIsBroadControl,
                result.changedCells,
                result.replicaCells,
                result.replicaNets,
                result.changedNets,
                result.originalSinks,
                result.sinkPartition,
                result.sinkRepartition,
                result.preservedBoundaryPins,
                result.variantProof,
                result.sourceToReplica,
                result.evidenceError
            );
        }

        private static ReplicationChangeSet fromFanoutDesignDiff(
            Design design,
            Set<String> beforeCells,
            Set<String> beforeNets,
            ReplicationApplyPlan plan,
            RecoveredSinkSet recoveredOriginalSinks,
            SourceSafetyEvidence sourceSafety
        ) {
            List<String> newCells = new ArrayList<>();
            for (String name : cellNameSet(design)) {
                if (!beforeCells.contains(name)) {
                    newCells.add(name);
                }
            }
            Collections.sort(newCells);
            List<String> newNets = new ArrayList<>();
            for (String name : netNameSet(design)) {
                if (!beforeNets.contains(name)) {
                    newNets.add(name);
                }
            }
            Collections.sort(newNets);
            List<String> replicaNets = new ArrayList<>();
            String evidenceError = null;
            for (String cellName : newCells) {
                if (design.getCell(cellName) == null) {
                    evidenceError = firstEvidenceError(
                        evidenceError,
                        "replica cell missing after mutation: " + cellName
                    );
                    continue;
                }
                String netName = connectedNetNameStrict(design, cellName, "Q");
                if (netName == null || design.getNet(netName) == null) {
                    evidenceError = firstEvidenceError(
                        evidenceError,
                        "replica driver net evidence unavailable for: " + cellName + "/Q"
                    );
                    continue;
                }
                replicaNets.add(netName);
            }
            replicaNets = uniqueStrings(replicaNets);
            Set<String> unexpectedNewNets = new LinkedHashSet<>(newNets);
            unexpectedNewNets.removeAll(replicaNets);
            if (!unexpectedNewNets.isEmpty()) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "post_apply_surprise_changed_net: FanOutOptimization created unexpected nets outside replica map: "
                        + String.join(",", unexpectedNewNets)
                );
            }
            Net sourceNet = design.getNet(plan.sourceNetName);
            SitePinInst sourcePin = sourceNet == null ? null : sourceNet.getSource();
            Cell sourceCell = design.getCell(plan.sourceCellName);
            String primitiveType = null;
            String sourcePhysicalDriverPin = null;
            if (sourcePin != null) {
                sourcePhysicalDriverPin = sourcePin.getName();
            }
            if (sourceCell != null) {
                primitiveType = sourceCell.getType();
            } else if (sourcePin != null) {
                for (Cell cell : design.getCells()) {
                    if (cell.getSiteInst() != null
                        && cell.getSiteInst().equals(sourcePin.getSiteInst())) {
                        sourceCell = cell;
                        primitiveType = cell.getType();
                        break;
                    }
                }
            }
            PostMutationEvidence evidence = postMutationEvidence(
                design,
                plan.replicationType,
                plan.sourceCellName,
                plan.sourceNetName,
                plan.driverPin,
                plan.selectedReplicaCount,
                plan.selectedPlannerCaps.clusterPolicy,
                recoveredOriginalSinks,
                newCells,
                replicaNets,
                primitiveType,
                FfControlledCloneApplier.ffSemanticProperties(sourceCell),
                controlledFfBoundaryPins(sourceCell),
                plan.replicationType.equals(FF_DRIVER_FANOUT_REPLICATION),
                evidenceError
            );
            List<String> changedNets = new ArrayList<>();
            changedNets.add(plan.sourceNetName);
            changedNets.addAll(replicaNets);
            changedNets.addAll(boundaryNetNames(evidence.preservedBoundaryPins));
            changedNets = uniqueStrings(changedNets);
            return new ReplicationChangeSet(
                design,
                plan.replicationType,
                "fanout_optimization_cut_fanout_v1",
                plan.sourceNetName,
                primitiveType,
                sourcePhysicalDriverPin,
                sourceSafety.isBroadControl,
                newCells,
                newCells,
                replicaNets,
                changedNets,
                evidence.originalSinks,
                evidence.sinkPartition,
                evidence.sinkRepartition,
                evidence.preservedBoundaryPins,
                Map.of("ff_driver_fanout", ffDriverFanoutProofData(
                    plan.sourceCellName,
                    primitiveType,
                    newCells,
                    evidence.sinkRepartition,
                    FfControlledCloneApplier.ffCellPropertyPreservationProof(
                        design,
                        sourceCell,
                        newCells
                    )
                )),
                "ff_clone",
                evidence.evidenceError
            );
        }

        private ReplicationValidationFailure validationFailure(
            ReplicationApplyPlan plan,
            ReplicationActionParams actionParams
        ) {
            if (evidenceError != null) {
                return ReplicationValidationFailure.proofFailure(evidenceError);
            }
            if (
                !plan.replicationType.equals(EQUIVALENT_DRIVER_REWIRE)
                    && (replicaCells.isEmpty() || replicaNets.isEmpty())
            ) {
                return ReplicationValidationFailure.invalidScope(
                    plan.replicationType + " did not create replica cells and nets"
                );
            }
            if (replicaCells.size() != plan.selectedReplicaCount) {
                return ReplicationValidationFailure.invalidScope(
                    "created replica cell count does not match selected_replica_count"
                );
            }
            if (replicaNets.size() != replicaCells.size()) {
                return ReplicationValidationFailure.incompleteEvidence(
                    "replica net count does not match replica cell count"
                );
            }
            if (replicationType.equals(FF_DRIVER_FANOUT_REPLICATION)) {
                for (String replicaCell : replicaCells) {
                    List<String> assignedSinks = sinkRepartition.get(replicaCell + "/Q");
                    if (assignedSinks == null || assignedSinks.isEmpty()) {
                        return ReplicationValidationFailure.invalidScope(
                            "FF-driver fanout replication left a replica without reassigned sinks"
                        );
                    }
                }
            }
            if (
                originalSinks.size() > actionParams.maxCandidateSinks
                    && !largeFanoutPartitionWithinCap(plan, actionParams)
            ) {
                return ReplicationValidationFailure.invalidScope(
                    "candidate sink count exceeds max_candidate_sinks"
                );
            }
            if (changedCells.size() > actionParams.maxChangedCells) {
                return ReplicationValidationFailure.invalidScope(
                    "changed cell count exceeds max_changed_cells"
                );
            }
            if (changedNets.size() > actionParams.maxChangedNets) {
                return ReplicationValidationFailure.invalidScope(
                    "changed net count exceeds max_changed_nets"
                );
            }
            return null;
        }

        private Map<String, Object> proofStages(
            ReplicationApplyPlan plan,
            ReplicationActionParams actionParams,
            RwRouteRepairEvidence rwRouteRepair
        ) {
            return ReplicationCertificateBuilder.proofStages(
                ReplicationCertificateBuilder.preApplyAdmissionProof(
                    plan.replicationType,
                    plan.sourceObjectKind,
                    plan.selectedReplicaCount,
                    plan.selectedReplicaCount,
                    plan.originalSinkPins.size(),
                    plannedMovedSinkCount(plan),
                    sourceIsBroadControl,
                    plan.plannerScoreComponents
                ),
                ReplicationCertificateBuilder.postApplyTopologyProof(
                    evidenceError == null ? "proven" : replicationProofFailureReason(evidenceError),
                    evidenceError == null ? "" : evidenceError,
                    plan.selectedReplicaCount,
                    replicaCells.size(),
                    replicaCells,
                    replicaNets,
                    sourcePrimitiveType,
                    replicaPrimitiveTypes(),
                    replicaInitValues(),
                    evidenceError == null
                        || !replicationProofFailureReason(evidenceError).equals("post_apply_sink_partition_mismatch")
                            ? "proven"
                            : "failed",
                    evidenceError == null
                        || !replicationProofFailureReason(evidenceError).equals("post_apply_boundary_net_mismatch")
                            ? "proven"
                            : "failed",
                    sinkRepartition,
                    changedCells,
                    changedNets,
                    unexpectedChangedCells(),
                    List.of(),
                    replicaSites()
                ),
                ReplicationCertificateBuilder.physicalRepairProof(
                    repairScope(actionParams.repairMode),
                    rwRouteRepair
                )
            );
        }

        private int plannedMovedSinkCount(ReplicationApplyPlan plan) {
            int count = 0;
            for (SinkGroup group : plan.sinkGroups) {
                if (!"original".equals(group.groupId)) {
                    count += group.sinkPins.size();
                }
            }
            return count;
        }

        private boolean largeFanoutPartitionWithinCap(
            ReplicationApplyPlan plan,
            ReplicationActionParams actionParams
        ) {
            if (
                !FF_DRIVER_FANOUT_REPLICATION.equals(replicationType)
                    && !EQUIVALENT_DRIVER_REWIRE.equals(replicationType)
            ) {
                return false;
            }
            if (FF_DRIVER_FANOUT_REPLICATION.equals(replicationType)) {
                Object mode = plan.plannerScoreComponents.get("large_fanout_mode");
                if (!(mode instanceof String modeText) || modeText.isEmpty()) {
                    return false;
                }
            }
            if (EQUIVALENT_DRIVER_REWIRE.equals(replicationType)
                && !"bounded_scored_equivalent_driver_v1".equals(
                    plan.plannerScoreComponents.get("equivalent_driver_ranker_policy")
                )) {
                return false;
            }
            int movedSinkCount = plannedMovedSinkCount(plan);
            int maxMovedGroupSinkCount = maxPlannedMovedSinkGroupCount(plan);
            return !originalSinks.isEmpty()
                && originalSinks.size() <= largeFanoutFullSinkProofCap(actionParams)
                && movedSinkCount > 0
                && maxMovedGroupSinkCount <= actionParams.maxCandidateSinks
                && originalSinks.size() > movedSinkCount;
        }

        private int maxPlannedMovedSinkGroupCount(ReplicationApplyPlan plan) {
            int max = 0;
            for (SinkGroup group : plan.sinkGroups) {
                if (!"original".equals(group.groupId)) {
                    max = Math.max(max, group.sinkPins.size());
                }
            }
            return max;
        }

        private Map<String, Object> replicaPrimitiveTypes() {
            Map<String, Object> types = new LinkedHashMap<>();
            if (design == null) {
                return types;
            }
            for (String cellName : replicaCells) {
                Cell cell = design.getCell(cellName);
                types.put(cellName, cell == null ? null : cell.getType());
            }
            return types;
        }

        private Map<String, Object> replicaInitValues() {
            Map<String, Object> values = new LinkedHashMap<>();
            if (design == null) {
                return values;
            }
            for (String cellName : replicaCells) {
                Cell cell = design.getCell(cellName);
                values.put(cellName, cell == null ? null : ffInitValue(cell));
            }
            return values;
        }

        private List<String> unexpectedChangedCells() {
            if (!replicationType.equals(FF_DRIVER_FANOUT_REPLICATION)) {
                return List.of();
            }
            Set<String> expected = new LinkedHashSet<>(replicaCells);
            List<String> unexpected = new ArrayList<>();
            for (String cell : changedCells) {
                if (!expected.contains(cell)) {
                    unexpected.add(cell);
                }
            }
            return unexpected;
        }

        private Map<String, Object> selectedActualValues(ReplicationApplyPlan plan) {
            Map<String, Object> values = new LinkedHashMap<>();
            values.put("selected_replica_count", replicaCells.size());
            values.put("selected_sink_group_count", sinkPartition.size());
            values.put("candidate_sink_count", originalSinks.size());
            values.put("cone_cell_count", shortConeCellCount());
            values.put("cone_depth", shortConeDepth());
            values.put("changed_cell_count", changedCells.size());
            values.put("changed_net_count", changedNets.size());
            return values;
        }

        private int shortConeCellCount() {
            if (!replicationType.equals(SHORT_CONE_REPLICATION)) {
                return 0;
            }
            Object proof = variantProof.get("short_cone_clone");
            if (!(proof instanceof Map<?, ?> proofMap)) {
                return 0;
            }
            Object coneCells = proofMap.get("cone_cells");
            if (coneCells instanceof Collection<?> cells) {
                return cells.size();
            }
            return 0;
        }

        private int shortConeDepth() {
            if (!replicationType.equals(SHORT_CONE_REPLICATION)) {
                return 0;
            }
            Object proof = variantProof.get("short_cone_clone");
            if (!(proof instanceof Map<?, ?> proofMap)) {
                return 0;
            }
            Object coneDepth = proofMap.get("cone_depth");
            if (coneDepth instanceof Number number) {
                return number.intValue();
            }
            Object topoOrder = proofMap.get("acyclic_topological_order");
            if (topoOrder instanceof Collection<?> cells) {
                return cells.size();
            }
            return 0;
        }

        private Map<String, Object> changedObjects() {
            Map<String, Object> changed = new LinkedHashMap<>();
            changed.put("logical_cells", changedCells);
            changed.put("logical_nets", changedNets);
            changed.put("physical_cells", changedCells);
            changed.put("physical_nets", changedNets);
            changed.put("site_instances", replicaSites());
            return changed;
        }

        private Map<String, Object> placementIntentEvidence(ReplicationApplyPlan plan) {
            Map<String, Object> evidence = new LinkedHashMap<>();
            List<Map<String, Object>> replicas = new ArrayList<>();
            for (int index = 0; index < replicaCells.size(); index++) {
                PlacementTarget planned = index < plan.placementTargets.size()
                    ? plan.placementTargets.get(index)
                    : null;
                Cell actualCell = design == null ? null : design.getCell(replicaCells.get(index));
                Site plannedSite = planned == null || design == null ? null : planned.resolveSite(design);
                Site actualSite = actualCell == null ? null : actualCell.getSite();
                Map<String, Object> item = new LinkedHashMap<>();
                item.put("replica_id", "replica_" + index);
                item.put("replica_cell", replicaCells.get(index));
                item.put("planned_site", planned == null ? null : planned.site);
                item.put("planned_bel", planned == null ? null : planned.bel);
                item.put("actual_site", actualCell == null ? null : actualCell.getSiteName());
                item.put("actual_bel", actualCell == null ? null : actualCell.getBELName());
                item.put("planned_clock_region", siteClockRegion(plannedSite));
                item.put("actual_clock_region", siteClockRegion(actualSite));
                item.put(
                    "site_matched",
                    planned != null
                        && actualCell != null
                        && planned.site.equals(actualCell.getSiteName())
                );
                item.put(
                    "bel_matched",
                    planned != null
                        && actualCell != null
                        && planned.bel.equals(actualCell.getBELName())
                );
                if (plannedSite != null && actualSite != null) {
                    int distance = Math.abs(plannedSite.getInstanceX() - actualSite.getInstanceX())
                        + Math.abs(plannedSite.getInstanceY() - actualSite.getInstanceY());
                    item.put("planned_to_actual_site_distance", distance);
                } else {
                    item.put("planned_to_actual_site_distance", null);
                }
                replicas.add(item);
            }
            evidence.put("method", "planned_vs_fanout_optimization_actual_placement_v1");
            evidence.put("replicas", replicas);
            return evidence;
        }

        private Map<String, Object> repairScope(String repairMode) {
            Map<String, Object> scope = new LinkedHashMap<>();
            scope.put("mode", repairMode);
            scope.put("net_names", repairNetNames());
            scope.put(
                "cell_names",
                replicationType.equals(SHORT_CONE_REPLICATION) ? changedCells : replicaCells
            );
            scope.put("pin_names", List.of());
            return scope;
        }

        private List<String> repairNetNames() {
            if (!replicationType.equals(FF_DRIVER_FANOUT_REPLICATION)) {
                return changedNets;
            }
            List<String> repairNets = new ArrayList<>();
            repairNets.add(sourceNetName);
            repairNets.addAll(replicaNets);
            for (Map<String, Object> boundaryPin : preservedBoundaryPins) {
                Object sourcePinValue = boundaryPin.get("source_pin");
                Object netValue = boundaryPin.get("net");
                if (!(sourcePinValue instanceof String sourcePin)
                    || !(netValue instanceof String netName)
                    || !sourcePin.endsWith("/D")) {
                    continue;
                }
                Net net = design == null ? null : design.getNet(netName);
                if (safeVivadoRepairNet(net)) {
                    repairNets.add(netName);
                }
            }
            return uniqueStrings(repairNets);
        }

        private List<Map<String, Object>> replicaMap(ReplicationApplyPlan plan) {
            List<Map<String, Object>> replicas = new ArrayList<>();
            for (int index = 0; index < replicaCells.size(); index++) {
                String cellName = replicaCells.get(index);
                Cell cell = design == null ? null : design.getCell(cellName);
                Map<String, Object> item = new LinkedHashMap<>();
                item.put("replica_id", "replica_" + index);
                item.put("original_driver", plan.sourceCellName);
                item.put("replica_driver_cell", cellName);
                item.put("replica_driver_pin", replicaDriverPin(index));
                item.put("replica_net", replicaNet(index));
                item.put("placement_site", cell == null ? null : cell.getSiteName());
                item.put("placement_bel", cell == null ? null : cell.getBELName());
                item.put("source_to_replica", sourceToReplica);
                replicas.add(item);
            }
            return replicas;
        }

        private List<Map<String, Object>> preservedBoundaryPins(ReplicationApplyPlan plan) {
            return preservedBoundaryPins;
        }

        private Map<String, Object> variantProof() {
            return variantProof;
        }

        private Map<String, Object> sinkRepartition(ReplicationApplyPlan plan) {
            return new LinkedHashMap<>(sinkRepartition);
        }

        private List<Map<String, Object>> originalSinks() {
            return originalSinks;
        }

        private List<Map<String, Object>> sinkPartition() {
            return sinkPartition;
        }

        private String replicaDriverPin(int index) {
            String cell = replicaCells.get(Math.min(index, replicaCells.size() - 1));
            return cell + "/" + replicaOutputPinName();
        }

        private String replicaNet(int index) {
            if (replicaNets.isEmpty()) {
                return sourceNetName;
            }
            return replicaNets.get(Math.min(index, replicaNets.size() - 1));
        }

        private List<String> replicaSites() {
            if (design == null) {
                return List.of();
            }
            List<String> sites = new ArrayList<>();
            for (String cellName : changedCells) {
                Cell cell = design.getCell(cellName);
                if (cell != null && cell.getSiteName() != null && !cell.getSiteName().isEmpty()) {
                    sites.add(cell.getSiteName());
                }
            }
            return uniqueStrings(sites);
        }

        private String replicaOutputPinName() {
            return sourcePrimitiveType != null && sourcePrimitiveType.startsWith("FD") ? "Q" : "O";
        }

    }

    private static List<String> boundaryNetNames(List<Map<String, Object>> boundaryPins) {
        List<String> names = new ArrayList<>();
        for (Map<String, Object> boundaryPin : boundaryPins) {
            Object netName = boundaryPin.get("net");
            if (netName instanceof String value && !value.isEmpty()) {
                names.add(value);
            }
        }
        return uniqueStrings(names);
    }

    private static final class SourceSafetyEvidence {
        private final boolean isBroadControl;
        private final String message;

        private SourceSafetyEvidence(boolean isBroadControl, String message) {
            this.isBroadControl = isBroadControl;
            this.message = message;
        }

        private static SourceSafetyEvidence safe() {
            return new SourceSafetyEvidence(false, "");
        }

        private static SourceSafetyEvidence broadControl(String message) {
            return new SourceSafetyEvidence(true, message);
        }
    }

    private static List<String> sampleStrings(Collection<String> values, int maxItems) {
        List<String> sample = new ArrayList<>();
        for (String value : values) {
            if (value == null || value.isEmpty()) {
                continue;
            }
            sample.add(value);
            if (sample.size() >= maxItems) {
                break;
            }
        }
        return sample;
    }

    private static List<Map<String, Object>> sampleMaps(
        Collection<Map<String, Object>> values,
        int maxItems
    ) {
        List<Map<String, Object>> sample = new ArrayList<>();
        for (Map<String, Object> value : values) {
            if (value == null || value.isEmpty()) {
                continue;
            }
            sample.add(new LinkedHashMap<>(value));
            if (sample.size() >= maxItems) {
                break;
            }
        }
        return sample;
    }

    private static List<Map<String, Object>> copyMapList(
        Collection<Map<String, Object>> values
    ) {
        List<Map<String, Object>> copy = new ArrayList<>();
        if (values == null) {
            return copy;
        }
        for (Map<String, Object> value : values) {
            if (value != null) {
                copy.add(new LinkedHashMap<>(value));
            }
        }
        return copy;
    }

    private static int countControlLogicalSinkPins(Collection<String> logicalPins) {
        int count = 0;
        for (String logicalPin : logicalPins) {
            if (isControlLogicalSinkPin(logicalPin)) {
                count++;
            }
        }
        return count;
    }

    private static List<String> uniqueStrings(Collection<String> values) {
        List<String> unique = new ArrayList<>();
        Set<String> seen = new LinkedHashSet<>();
        for (String value : values) {
            if (value == null || value.isEmpty() || seen.contains(value)) {
                continue;
            }
            seen.add(value);
            unique.add(value);
        }
        return unique;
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
            String pathValue = JsonSupport.requiredStringField(json, "path");
            long byteCount = JsonSupport.requiredLongField(json, "byte_count");
            if (byteCount < 0) {
                throw new IllegalArgumentException("byte_count must be non-negative");
            }
            String sha256 = JsonSupport.requiredStringField(json, "sha256");
            if (!sha256.matches("[0-9a-fA-F]{64}")) {
                throw new IllegalArgumentException("sha256 must be a 64-character hex string");
            }
            return new CheckpointIdentityRequest(
                Path.of(pathValue).toAbsolutePath().normalize(),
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
                && sha256.equals(state.sha256().toLowerCase(Locale.ROOT));
        }
    }

}
