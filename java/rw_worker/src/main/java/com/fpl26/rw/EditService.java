package com.fpl26.rw;

import com.fpl26.rw.dto.EditRequest;
import com.fpl26.rw.dto.EditResponse;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SiteInst;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.design.Unisim;
import com.xilinx.rapidwright.device.BEL;
import com.xilinx.rapidwright.device.BELPin;
import com.xilinx.rapidwright.device.Site;
import com.xilinx.rapidwright.device.SitePIP;
import com.xilinx.rapidwright.device.SiteTypeEnum;
import com.xilinx.rapidwright.eco.ECOTools;
import com.xilinx.rapidwright.eco.FanOutOptimization;
import com.xilinx.rapidwright.edif.EDIFCell;
import com.xilinx.rapidwright.edif.EDIFCellInst;
import com.xilinx.rapidwright.edif.EDIFLibrary;
import com.xilinx.rapidwright.edif.EDIFNet;
import com.xilinx.rapidwright.edif.EDIFPortInst;
import com.xilinx.rapidwright.rwroute.PartialRouter;

import java.io.IOException;
import java.lang.reflect.Method;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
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
import java.util.TreeMap;

public final class EditService {
    private static final String FF_DRIVER_FANOUT_REPLICATION = "ff_driver_fanout_replication_v1";
    private static final String LUT_CELL_REPLICATION = "lut_cell_replication_v1";
    private static final String EQUIVALENT_DRIVER_REWIRE = "equivalent_driver_rewire_v1";
    private static final String SHORT_CONE_REPLICATION = "short_cone_replication_v1";
    private static final String ECOTOOLS_TOPOLOGY_PRECONDITION_FAILED =
        "ecotools_topology_precondition_failed";

    private static final int CONTROL_SCOPE_MAX_PHYSICAL_SINK_PINS = 4;
    private static final int MIN_FF_DRIVER_FANOUT_FOR_REPLICATION = 4;
    private static final List<String> COMMON_REPLICATION_SINK_LOGICAL_PINS = List.of(
        "D",
        "C",
        "CE",
        "R",
        "S",
        "CLR",
        "PRE",
        "SR",
        "SET",
        "RESET",
        "RST",
        "EN",
        "ENABLE",
        "I",
        "I0",
        "I1",
        "I2",
        "I3",
        "I4",
        "I5",
        "A",
        "A1",
        "A2",
        "B",
        "DI",
        "SRI"
    );
    private static final Set<String> CONTROL_REPLICATION_SINK_PIN_NAMES = Set.of(
        "CE",
        "R",
        "S",
        "CLR",
        "PRE",
        "SR",
        "SET",
        "RESET",
        "RST",
        "EN",
        "ENABLE",
        "WE",
        "WEA",
        "WEB"
    );

    private final DcpStore store;

    public EditService(DcpStore store) {
        this.store = store;
    }

    public EditResponse describeShell(EditRequest request) {
        return new EditResponse(request.editId, false, List.of(), "Use schema-backed edit commands");
    }

    public String clusteredReplicationPlan(String paramsJson) {
        String actionId = JsonSupport.requiredStringField(paramsJson, "action_id");
        if (!isClusteredReplicationAction(actionId)) {
            return error("unsupported_replication_action", "unsupported action_id: " + actionId);
        }
        String sourceIdentityJson = JsonSupport.requiredObjectField(
            paramsJson,
            "source_checkpoint_identity"
        );
        String actionParamsJson = JsonSupport.requiredObjectField(paramsJson, "action_params");
        String criticalPathArray = JsonSupport.requiredArrayField(paramsJson, "contest_critical_paths");
        List<String> criticalPathObjects = JsonSupport.objectArrayItems(criticalPathArray);
        if (criticalPathObjects.isEmpty()) {
            return error(
                "empty_replication_timing_evidence",
                "contest_critical_paths is empty"
            );
        }
        List<String> suppressedScopeDigests = optionalStringArrayField(
            paramsJson,
            "suppressed_scope_digests"
        );
        List<String> allowedReplicationTypes;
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
        try {
            String plan = planClusteredReplicationCandidate(
                design,
                actionId,
                sourceIdentity,
                actionParamsJson,
                allowedReplicationTypes,
                criticalPathObjects,
                suppressedScopeDigests,
                plannerDiagnostics
            );
            if (!plan.isEmpty()) {
                return "\"status\":\"ok\",\"replication_plan\":" + plan;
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
                + ",\"candidate_summaries\":"
                + jsonValue(plannerDiagnostics.candidateSummaries(), false)
                + ",\"rejected_counts_by_reason\":"
                + intMapJson(plannerDiagnostics.rejectedCounts)
                + ",\"ff_search_summary\":"
                + jsonValue(plannerDiagnostics.ffSearchSummary(0, 0), false)
                + ",\"rejected_candidate_summaries\":"
                + jsonValue(plannerDiagnostics.rejectedCandidateSummaries, false)
        );
    }

    public String clusteredReplicationApply(String paramsJson) {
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
            if (!sourceClass.isDataDriver()) {
                return error(
                    "unsupported_replication_driver",
                    sourceClass.message
                );
            }
            mergeFfSourceClassEvidence(plan.plannerScoreComponents, sourceClass);
        }
        if (plan.replicationType.equals(FF_DRIVER_FANOUT_REPLICATION)) {
            String ffPrecondition = ffDriverFanoutPlanPreconditionError(
                design,
                sourceNet,
                sourceCell,
                recoveredOriginalSinks
            );
            if (ffPrecondition != null) {
                return error("unsupported_replication_driver", ffPrecondition);
            }
        }
        if (usesEcotoolsTopologyEdit(plan.replicationType)) {
            String ecotoolsPrecondition = ecotoolsTopologyEditPrecondition(design);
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
                    recoveredOriginalSinks
                );
                if (controlledClonePrecondition == null) {
                    changes = applyControlledFfCloneReplication(
                        design,
                        sourceNet,
                        sourceCell,
                        plan,
                        actionParams,
                        recoveredOriginalSinks,
                        sourceSafety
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
                    sourceSafety
                );
            } else if (plan.replicationType.equals(EQUIVALENT_DRIVER_REWIRE)) {
                changes = applyEquivalentDriverRewire(
                    design,
                    sourceNet,
                    sourceCell,
                    plan,
                    recoveredOriginalSinks,
                    sourceSafety
                );
            } else if (plan.replicationType.equals(SHORT_CONE_REPLICATION)) {
                changes = applyShortConeReplication(
                    design,
                    sourceNet,
                    sourceCell,
                    plan,
                    actionParams,
                    recoveredOriginalSinks,
                    sourceSafety
                );
            } else {
                return error(
                    "unsupported_replication_type",
                    "replication primitive is not implemented in seam 5: " + plan.replicationType
                );
            }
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
                sourceIdentity,
                candidateState,
                plan,
                changes,
                planDigest,
                rwRouteRepair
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

    public String selectiveRerouteLocalizeUnroute(String paramsJson) throws IOException {
        Path candidateDcp = Path.of(
            JsonSupport.requiredStringField(paramsJson, "candidate_dcp_path")
        ).toAbsolutePath().normalize();
        String actionId = JsonSupport.requiredStringField(paramsJson, "action_id");
        String damageMode = JsonSupport.requiredStringField(paramsJson, "damage_mode");
        String requestedRepairMode = JsonSupport.requiredStringField(paramsJson, "repair_mode");
        int maxBranches = JsonSupport.optionalIntField(paramsJson, "max_branches", 1);
        if (maxBranches <= 0) {
            return error("invalid_reroute_limit", "max_branches must be positive");
        }
        String sourceIdentityJson = JsonSupport.requiredObjectField(
            paramsJson,
            "source_checkpoint_identity"
        );
        String branchArray = JsonSupport.requiredArrayField(paramsJson, "branch_evidence");
        List<String> branchObjects = JsonSupport.objectArrayItems(branchArray);
        if (branchObjects.isEmpty()) {
            return error("empty_reroute_scope", "branch_evidence is empty");
        }
        if (!damageMode.equals("branch_subtree")) {
            return error("rw_route_localization_failed", "unsupported damage_mode: " + damageMode);
        }
        if (
            !requestedRepairMode.equals("auto")
                && !requestedRepairMode.equals("targeted_nets_delay")
        ) {
            return error("rw_route_localization_failed", "unsupported repair_mode: " + requestedRepairMode);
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
        } catch (IllegalArgumentException exc) {
            return error("rapidwright_checkpoint_identity_mismatch", exc.getMessage());
        }
        List<ResolvedBranch> branches = new ArrayList<>();
        Map<String, Integer> rejectedCounts = new LinkedHashMap<>();
        String firstRejectionReason = "";
        String firstRejectionMessage = "";
        Set<String> selectedSignatures = new HashSet<>();
        int pipCountBefore = 0;
        for (String branchJson : branchObjects) {
            ResolvedBranch branch = resolveBranch(design, branchJson);
            if (branch.rejectionReason != null) {
                rejectedCounts.put(
                    branch.rejectionReason,
                    rejectedCounts.getOrDefault(branch.rejectionReason, 0) + 1
                );
                if (firstRejectionReason.isEmpty()) {
                    firstRejectionReason = branch.rejectionReason;
                    firstRejectionMessage = branch.message;
                }
                continue;
            }
            if (selectedSignatures.contains(branch.routeSignature)) {
                rejectedCounts.put(
                    "duplicate_reroute_scope",
                    rejectedCounts.getOrDefault("duplicate_reroute_scope", 0) + 1
                );
                continue;
            }
            List<ResolvedBranch> trialBranches = new ArrayList<>(branches);
            trialBranches.add(branch);
            String broadControlScopeMessage = broadControlScopeMessage(trialBranches);
            if (broadControlScopeMessage != null) {
                rejectedCounts.put(
                    "control_fanout_reroute_scope",
                    rejectedCounts.getOrDefault("control_fanout_reroute_scope", 0) + 1
                );
                if (firstRejectionReason.isEmpty()) {
                    firstRejectionReason = "control_fanout_reroute_scope";
                    firstRejectionMessage = broadControlScopeMessage;
                }
                continue;
            }
            branches.add(branch);
            pipCountBefore += branch.pipCountBefore;
            selectedSignatures.add(branch.routeSignature);
            if (branches.size() >= maxBranches) {
                break;
            }
        }
        if (branches.isEmpty()) {
            String reason = dominantRejectionReason(rejectedCounts, firstRejectionReason);
            String message = firstRejectionMessage.isEmpty()
                ? "no physically reroutable branch evidence remained after RapidWright validation"
                : firstRejectionMessage;
            return error(
                reason,
                message,
                "\"candidate_scope\":" + candidateScopeJson(branchObjects.size(), branches, rejectedCounts)
            );
        }

        for (ResolvedBranch branch : branches) {
            if (!branch.sinkPins.isEmpty() && branch.net.getFanOut() > 1) {
                for (SitePinInst sinkPin : branch.sinkPins) {
                    branch.net.unroutePin(sinkPin);
                }
            } else {
                branch.net.unroute();
            }
        }

        List<String> repairNets = uniqueNetNames(branches);
        String repairMode = repairModeForResolvedBranches(requestedRepairMode, branches);
        String repairPinsJson = "[]";
        String repairNetsJson = stringArrayJson(repairNets);
        String selectedBranchArray = selectedBranchArrayJson(branches);

        int pipCountAfter = 0;
        for (ResolvedBranch branch : branches) {
            pipCountAfter += branch.net.getPIPs().size();
        }
        int disturbedPips = Math.max(0, pipCountBefore - pipCountAfter);
        if (disturbedPips == 0) {
            return error(
                "site_local_reroute_scope",
                "selected route scope did not remove inter-site PIPs",
                "\"candidate_scope\":" + candidateScopeJson(branchObjects.size(), branches, rejectedCounts)
            );
        }

        DcpStore.CheckpointState candidateState = store.writeCurrent(candidateDcp);
        return "\"status\":\"ok\""
            + ",\"candidate_dcp_path\":\"" + JsonSupport.escape(candidateDcp.toString()) + "\""
            + ",\"resolved_scope\":{"
            + "\"action_id\":\"" + JsonSupport.escape(actionId) + "\""
            + ",\"damage_mode\":\"" + JsonSupport.escape(damageMode) + "\""
            + ",\"net_names\":" + stringArrayJson(repairNets)
            + ",\"sink_site_pin_names\":" + stringArrayJson(physicalSinkPinNames(branches))
            + ",\"branch_count\":" + branches.size()
            + "}"
            + ",\"disturbed_route\":{"
            + "\"pip_count_before\":" + pipCountBefore
            + ",\"pip_count_after\":" + pipCountAfter
            + ",\"pip_count\":" + disturbedPips
            + ",\"method\":\"rapidwright_net_unroute_pin_or_net_unroute\""
            + "}"
            + ",\"repair_scope\":{"
            + "\"mode\":\"" + repairMode + "\""
            + ",\"net_names\":" + repairNetsJson
            + ",\"pin_names\":" + repairPinsJson
            + "}"
            + ",\"selected_branch_evidence\":" + selectedBranchArray
            + ",\"candidate_scope\":" + candidateScopeJson(branchObjects.size(), branches, rejectedCounts)
            + ",\"source_checkpoint_identity\":" + sourceIdentityJson
            + ",\"candidate_checkpoint_identity\":{" + candidateState.toJsonFields() + "}";
    }

    private static ResolvedBranch resolveBranch(Design design, String branchJson) {
        String netName = JsonSupport.requiredStringField(branchJson, "net_name");
        String sourcePinName = JsonSupport.requiredStringField(branchJson, "source_pin");
        String sinkPinName = JsonSupport.requiredStringField(branchJson, "sink_pin");
        Net net = design.getNet(netName);
        if (net == null) {
            return ResolvedBranch.rejected(
                "unresolved_reroute_scope",
                "RapidWright net not found: " + netName
            );
        }
        if (net.isStaticNet() || staticLike(netName) || net.isClockNet() || clockLike(netName)) {
            return ResolvedBranch.rejected(
                "clock_or_static_reroute_scope",
                "clock/static net rejected: " + netName
            );
        }
        if (routeFixed(net)) {
            return ResolvedBranch.rejected(
                "fixed_route_reroute_scope",
                "fixed-route net rejected: " + netName
            );
        }
        if (net.getPIPs().isEmpty()) {
            return ResolvedBranch.rejected(
                "site_local_reroute_scope",
                "net has no inter-site PIPs: " + netName
            );
        }
        List<SitePinInst> sinkPins;
        try {
            sinkPins = sitePinsFromVivadoPin(design, net, sinkPinName, false);
        } catch (AmbiguousRouteScopeException exc) {
            return ResolvedBranch.rejected("ambiguous_reroute_scope", exc.getMessage());
        }
        if (sinkPins.isEmpty() && net.getFanOut() > 1) {
            return ResolvedBranch.rejected(
                "unresolved_reroute_scope",
                "branch sink pin could not be mapped to RapidWright: " + sinkPinName
            );
        }
        List<SitePinInst> sourcePins;
        try {
            sourcePins = sitePinsFromVivadoPin(design, net, sourcePinName, true);
        } catch (AmbiguousRouteScopeException exc) {
            return ResolvedBranch.rejected("ambiguous_reroute_scope", exc.getMessage());
        }
        if (sourcePins.isEmpty() && net.getFanOut() > 1) {
            return ResolvedBranch.rejected(
                "unresolved_reroute_scope",
                "branch source pin could not be mapped to RapidWright: " + sourcePinName
            );
        }
        return new ResolvedBranch(
            net,
            sinkPins,
            sinkPinName,
            net.getPIPs().size(),
            branchJson,
            routeSignature(branchJson, netName, sourcePinName, sinkPinName),
            null,
            null
        );
    }

    private static List<SitePinInst> sitePinsFromVivadoPin(
        Design design,
        Net net,
        String pinName,
        boolean wantOutPin
    ) {
        List<SitePinInst> pins = new ArrayList<>();
        String cellName = cellNameFromPin(pinName);
        String logicalPinName = logicalPinName(pinName);
        Cell cell = cellName == null ? null : design.getCell(cellName);
        if (cell != null && logicalPinName != null) {
            SitePinInst fromCell = safeSitePinFromLogicalPin(cell, logicalPinName);
            if (isNetPin(net, fromCell) && fromCell.isOutPin() == wantOutPin) {
                pins.add(fromCell);
                return pins;
            }
            SitePinInst fromPhysical = sitePinFromPhysicalMapping(cell, logicalPinName);
            if (isNetPin(net, fromPhysical) && fromPhysical.isOutPin() == wantOutPin) {
                pins.add(fromPhysical);
                return pins;
            }
        }
        for (SitePinInst candidate : net.getPins()) {
            if (cell != null && cell.getSiteInst() != null && !cell.getSiteInst().equals(candidate.getSiteInst())) {
                continue;
            }
            if (candidate.isOutPin() != wantOutPin) {
                continue;
            }
            if (!pins.contains(candidate)) {
                pins.add(candidate);
            }
        }
        if (pins.size() > 1 && spansMultipleSites(pins)) {
            throw new AmbiguousRouteScopeException(
                "Vivado pin maps to multiple RapidWright sites: " + pinName
                    + " candidates=" + sitePinNames(pins)
            );
        }
        return pins;
    }

    private static SitePinInst safeSitePinFromLogicalPin(Cell cell, String logicalPinName) {
        try {
            return cell.getSitePinFromLogicalPin(logicalPinName, List.of());
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static SitePinInst sitePinFromPhysicalMapping(Cell cell, String logicalPinName) {
        if (cell.getSiteInst() == null) {
            return null;
        }
        String physicalPinName;
        try {
            physicalPinName = cell.getPhysicalPinMapping(logicalPinName);
        } catch (RuntimeException ignored) {
            physicalPinName = null;
        }
        if (physicalPinName != null) {
            String physicalSiteWire = safeSiteWireNameFromPhysicalPin(cell, physicalPinName);
            SitePinInst pin = cell.getSiteInst().getSitePinInst(physicalPinName);
            if (
                pin != null
                    && (
                        physicalSiteWire == null
                            || physicalSiteWire.isEmpty()
                            || sameSiteWire(safeSiteWireName(pin), physicalSiteWire)
                    )
            ) {
                return pin;
            }
            pin = sitePinFromSiteWireName(cell, physicalSiteWire);
            if (pin != null) {
                return pin;
            }
            pin = sitePinFromSiteWireNet(cell, physicalSiteWire);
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
                pin = cell.getSiteInst().getSitePinInst(sitePinName);
                if (pin != null) {
                    return pin;
                }
            }
        } catch (RuntimeException ignored) {
            return null;
        }
        return null;
    }

    private static SitePinInst sitePinFromSiteWireName(Cell cell, String siteWireName) {
        if (cell.getSiteInst() == null || siteWireName == null) {
            return null;
        }
        return cell.getSiteInst().getSitePinInst(siteWireName);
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

    private static SitePinInst sitePinFromSiteWireNet(Cell cell, String siteWireName) {
        if (cell.getSiteInst() == null || siteWireName == null) {
            return null;
        }
        Net net = cell.getSiteInst().getNetFromSiteWire(siteWireName);
        if (net == null) {
            return null;
        }
        SitePinInst match = null;
        for (SitePinInst candidate : cell.getSiteInst().getSitePinInsts()) {
            if (!net.equals(candidate.getNet())) {
                continue;
            }
            if (match != null && !match.equals(candidate)) {
                return null;
            }
            match = candidate;
        }
        return match;
    }

    private static boolean spansMultipleSites(List<SitePinInst> pins) {
        SitePinInst first = null;
        for (SitePinInst pin : pins) {
            if (pin == null) {
                continue;
            }
            if (first == null) {
                first = pin;
            } else if (first.getSiteInst() == null || !first.getSiteInst().equals(pin.getSiteInst())) {
                return true;
            }
        }
        return false;
    }

    private static boolean isNetPin(Net net, SitePinInst pin) {
        return pin != null && pin.getNet() != null && pin.getNet().equals(net);
    }

    private static String cellNameFromPin(String pinName) {
        int slash = pinName == null ? -1 : pinName.lastIndexOf('/');
        return slash <= 0 ? null : pinName.substring(0, slash);
    }

    private static final class AmbiguousRouteScopeException extends RuntimeException {
        AmbiguousRouteScopeException(String message) {
            super(message);
        }
    }

    private static String logicalPinName(String pinName) {
        int slash = pinName == null ? -1 : pinName.lastIndexOf('/');
        return slash < 0 || slash == pinName.length() - 1 ? null : pinName.substring(slash + 1);
    }

    private static boolean routeFixed(Net net) {
        for (String methodName : List.of("isRouteFixed", "isRoutingFixed", "hasFixedRouting")) {
            try {
                Method method = net.getClass().getMethod(methodName);
                Object value = method.invoke(net);
                if (Boolean.TRUE.equals(value)) {
                    return true;
                }
            } catch (ReflectiveOperationException ignored) {
                // RapidWright versions differ; absence means this predicate is unavailable.
            }
        }
        return false;
    }

    private static boolean staticLike(String netName) {
        if (netName == null) {
            return false;
        }
        String normalized = netName.toLowerCase(Locale.ROOT).trim();
        return normalized.equals("<const0>")
            || normalized.equals("<const1>")
            || normalized.equals("const0")
            || normalized.equals("const1")
            || normalized.equals("global_logic0")
            || normalized.equals("global_logic1")
            || normalized.equals("gnd")
            || normalized.equals("vcc");
    }

    private static boolean clockLike(String netName) {
        if (netName == null) {
            return false;
        }
        String upper = netName.toUpperCase(Locale.ROOT);
        return upper.contains("CLOCK")
            || upper.contains("BUFG")
            || upper.endsWith("_CLK")
            || upper.contains("_CLK_")
            || upper.contains("CLK[");
    }

    private static boolean controlLike(String netName) {
        if (netName == null) {
            return false;
        }
        String upper = netName.toUpperCase(Locale.ROOT);
        String tokenized = upper
            .replace('/', '_')
            .replace('.', '_')
            .replace('[', '_')
            .replace(']', '_');
        if (
            upper.contains("TVALID")
                || upper.contains("TREADY")
                || upper.contains("TLAST")
                || upper.contains("TUSER")
                || upper.contains("TKEEP")
                || upper.contains("TSTRB")
        ) {
            return true;
        }
        for (String part : tokenized.split("_")) {
            if (
                part.equals("VALID")
                    || part.equals("READY")
                    || part.equals("RESET")
                    || part.equals("RST")
                    || part.equals("CE")
                    || part.equals("EN")
                    || part.equals("ENABLE")
            ) {
                return true;
            }
        }
        return false;
    }

    private static boolean unsafeReplicationSourceNet(Net net) {
        if (net == null || net.getName() == null) {
            return true;
        }
        return net.isStaticNet()
            || net.isClockNet()
            || staticLike(net.getName())
            || clockLike(net.getName())
            || controlLike(net.getName())
            || routeFixed(net);
    }

    private static boolean safeVivadoRepairNet(Net net) {
        if (net == null || net.getName() == null) {
            return false;
        }
        return !net.isStaticNet()
            && !net.isClockNet()
            && !staticLike(net.getName())
            && !clockLike(net.getName())
            && !controlLike(net.getName())
            && !routeFixed(net);
    }

    private static String broadControlScopeMessage(List<ResolvedBranch> branches) {
        for (ResolvedBranch branch : branches) {
            String netName = branch.net.getName();
            if (!controlLike(netName)) {
                continue;
            }
            int sinkPinCount = branch.sinkPins.size();
            if (sinkPinCount > CONTROL_SCOPE_MAX_PHYSICAL_SINK_PINS) {
                return "control-like net maps to too many physical sink pins before unroute: "
                    + netName
                    + " sink_site_pin_count="
                    + sinkPinCount
                    + " fanout="
                    + branch.net.getFanOut();
            }
        }
        return null;
    }

    private static List<String> uniqueNetNames(List<ResolvedBranch> branches) {
        List<String> names = new ArrayList<>();
        for (ResolvedBranch branch : branches) {
            String name = branch.net.getName();
            if (!names.contains(name)) {
                names.add(name);
            }
        }
        return names;
    }

    private static String repairModeForResolvedBranches(
        String requestedRepairMode,
        List<ResolvedBranch> branches
    ) {
        if (requestedRepairMode.equals("targeted_nets_delay")) {
            return "targeted_nets_delay";
        }
        return "targeted_nets_delay";
    }

    private static List<String> physicalSinkPinNames(List<ResolvedBranch> branches) {
        List<String> names = new ArrayList<>();
        for (ResolvedBranch branch : branches) {
            for (SitePinInst pin : branch.sinkPins) {
                String name = pin.getName();
                if (!names.contains(name)) {
                    names.add(name);
                }
            }
        }
        return names;
    }

    private static List<String> sitePinNames(List<SitePinInst> pins) {
        List<String> names = new ArrayList<>();
        for (SitePinInst pin : pins) {
            if (pin != null) {
                names.add(pin.getName());
            }
        }
        return names;
    }

    private static String selectedBranchArrayJson(List<ResolvedBranch> branches) {
        StringBuilder builder = new StringBuilder("[");
        for (int index = 0; index < branches.size(); index++) {
            if (index > 0) {
                builder.append(',');
            }
            builder.append(branches.get(index).branchJson);
        }
        builder.append(']');
        return builder.toString();
    }

    private static String candidateScopeJson(
        int candidateCount,
        List<ResolvedBranch> selectedBranches,
        Map<String, Integer> rejectedCounts
    ) {
        return "{"
            + "\"candidate_count\":" + candidateCount
            + ",\"selected_branch_count\":" + selectedBranches.size()
            + ",\"selected_route_signatures\":" + stringArrayJson(routeSignatures(selectedBranches))
            + ",\"rejected_counts_by_reason\":" + intMapJson(rejectedCounts)
            + "}";
    }

    private static List<String> routeSignatures(List<ResolvedBranch> branches) {
        List<String> signatures = new ArrayList<>();
        for (ResolvedBranch branch : branches) {
            signatures.add(branch.routeSignature);
        }
        return signatures;
    }

    private static String intMapJson(Map<String, Integer> values) {
        StringBuilder builder = new StringBuilder("{");
        int index = 0;
        for (Map.Entry<String, Integer> entry : values.entrySet()) {
            if (index > 0) {
                builder.append(',');
            }
            builder.append('"')
                .append(JsonSupport.escape(entry.getKey()))
                .append("\":")
                .append(entry.getValue());
            index++;
        }
        builder.append('}');
        return builder.toString();
    }

    private static String stringArrayJson(List<String> values) {
        StringBuilder builder = new StringBuilder("[");
        for (int index = 0; index < values.size(); index++) {
            if (index > 0) {
                builder.append(',');
            }
            builder.append('"').append(JsonSupport.escape(values.get(index))).append('"');
        }
        builder.append(']');
        return builder.toString();
    }

    private static List<String> optionalStringArrayField(String json, String fieldName) {
        String arrayJson = JsonSupport.optionalArrayField(json, fieldName);
        if (arrayJson.isEmpty()) {
            return List.of();
        }
        return uniqueStrings(JsonSupport.stringArrayField(json, fieldName));
    }

    private static String dominantRejectionReason(
        Map<String, Integer> rejectedCounts,
        String fallbackReason
    ) {
        String reason = fallbackReason == null ? "" : fallbackReason;
        int bestCount = -1;
        for (Map.Entry<String, Integer> entry : rejectedCounts.entrySet()) {
            if (entry.getValue() > bestCount) {
                reason = entry.getKey();
                bestCount = entry.getValue();
            }
        }
        return reason.isEmpty() ? "empty_reroute_scope" : reason;
    }

    private static String routeSignature(
        String branchJson,
        String netName,
        String sourcePinName,
        String sinkPinName
    ) {
        String provided = JsonSupport.optionalStringField(branchJson, "route_signature");
        if (!provided.isEmpty()) {
            return provided;
        }
        return netName + "|" + sourcePinName + "|" + sinkPinName;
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
            "timeout_sec"
        )) {
            int value = JsonSupport.requiredIntField(actionParamsJson, fieldName);
            if (value <= 0) {
                throw new IllegalArgumentException(fieldName + " must be positive");
            }
        }
        JsonSupport.requiredStringField(actionParamsJson, "cluster_policy");
        JsonSupport.requiredStringField(actionParamsJson, "repair_mode");
    }

    static String replicationPlannerContractJson(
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
            + ",\"candidate_object_pool_count\":" + diagnostics.candidateObjectPoolCount
            + ",\"rejected_counts_by_reason\":" + intMapJson(diagnostics.rejectedCounts)
            + ",\"requires_plan_digest\":true"
            + "}";
    }

    static String regionAwareSinkPartitionPolicyJsonForTest() {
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

    static String lutCloneResponseShapeJsonForTest() {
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
            + "\"only_use_empty_sites\":true,"
            + "\"repair_mode\":\"targeted_nets_delay\","
            + "\"timeout_sec\":120"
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

    static String planClusteredReplicationCandidateFromFactsForTest(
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
        Design design,
        String actionId,
        CheckpointIdentityRequest sourceIdentity,
        String actionParamsJson,
        List<String> allowedReplicationTypes,
        List<String> criticalPathObjects,
        List<String> suppressedScopeDigests,
        PlannerDiagnostics diagnostics
    ) {
        ReplicationActionParams actionParams = ReplicationActionParams.fromJson(actionParamsJson);
        Set<String> suppressedScopes = new LinkedHashSet<>(suppressedScopeDigests);
        List<FfReplicationPlanCandidate> ffCandidates = new ArrayList<>();
        String firstNonFfPlan = "";
        for (String pathJson : criticalPathObjects) {
            for (CriticalNetEvidence evidence : CriticalNetEvidence.fromPathJson(pathJson)) {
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
                if (!sourcePrimitiveCanFeedAllowedReplication(
                        sourceCell,
                        allowedReplicationTypes
                    )) {
                    diagnostics.reject(
                        "unsupported_replication_driver",
                        unsupportedReplicationDriverMessage(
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
                if (
                    allowedReplicationTypes.contains(FF_DRIVER_FANOUT_REPLICATION)
                        && isSupportedFlipFlop(sourceCell)
                ) {
                    FfSourceClassEvidence nameOnlySourceClass =
                        ffSourceClassEvidence(sourceNet, sourceCell, null);
                    if (!nameOnlySourceClass.isDataDriver()) {
                        diagnostics.reject(
                            nameOnlySourceClass.rejectionReason,
                            nameOnlySourceClass.message,
                            evidence,
                            sourceNet,
                            sourceCell,
                            null,
                            nameOnlySourceClass.toMap()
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
                long sinkRecoveryStarted = System.nanoTime();
                RecoveredSinkSet recovered = recoverSourceNetSinks(
                    design,
                    sourceNet,
                    evidence.netName
                );
                diagnostics.recordSinkRecovery(sinkRecoveryStarted);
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
                    if (!ffSourceClass.isDataDriver()) {
                        diagnostics.reject(
                            ffSourceClass.rejectionReason,
                            ffSourceClass.message,
                            evidence,
                            sourceNet,
                            sourceCell,
                            recovered,
                            ffSourceClass.toMap()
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
                    if (!isSupportedFlipFlop(sourceCell)) {
                        diagnostics.reject(
                            "unsupported_replication_driver",
                            "ff_driver_fanout_replication_v1 requires a source FDRE/FDSE/FDCE/FDPE cell",
                            evidence,
                            sourceNet,
                            sourceCell,
                            recovered
                        );
                    } else if (actionParams.maxReplicas <= 0) {
                        diagnostics.reject(
                            "max_replicas_below_one",
                            "ff_driver_fanout_replication_v1 requires at least one replica",
                            evidence,
                            sourceNet,
                            sourceCell,
                            recovered
                        );
                    } else {
                        String ffPrecondition = ffDriverFanoutPlanPreconditionError(
                            design,
                            sourceNet,
                            sourceCell,
                            recovered
                        );
                        if (ffPrecondition != null) {
                            diagnostics.reject(
                                ffPreconditionReason(ffPrecondition),
                                ffPrecondition,
                                evidence,
                                sourceNet,
                                sourceCell,
                                recovered
                            );
                            continue;
                        }
                        int ffReplicaLimit = Math.min(
                            Math.max(1, actionParams.maxReplicas),
                            Math.max(1, actionParams.maxSinkGroups - 1)
                        );
                        List<SinkPartitionPlan> ffPartitions = SinkPartitionPlan.ffCandidatePartitions(
                            recovered,
                            evidence.sinkPinName,
                            actionParams.clusterPolicy,
                            ffReplicaLimit,
                            Math.max(1, actionParams.maxSinkGroups),
                            sourceCell
                        );
                        boolean largeFanout =
                            recovered.logicalPins.size() > actionParams.maxCandidateSinks;
                        if (largeFanout) {
                            Map<String, Object> largeFanoutEvidence = largeFanoutEvidence(
                                recovered,
                                evidence.sinkPinName,
                                actionParams
                            );
                            int fullProofCap = largeFanoutFullSinkProofCap(actionParams);
                            if (recovered.logicalPins.size() > fullProofCap) {
                                diagnostics.reject(
                                    "large_fanout_sink_proof_exceeds_runtime_cap",
                                    "FF-driver source net sink count exceeds bounded full-sink proof cap: logical_sinks="
                                        + recovered.logicalPins.size()
                                        + " full_sink_proof_cap="
                                        + fullProofCap,
                                    evidence,
                                    sourceNet,
                                    sourceCell,
                                    recovered,
                                    largeFanoutEvidence
                                );
                                continue;
                            }
                            List<SinkPartitionPlan> boundedPartitions = new ArrayList<>();
                            for (SinkPartitionPlan ffPartition : ffPartitions) {
                                if (
                                    !ffPartition.originalGroupPins.isEmpty()
                                        && !ffPartition.replicaGroupPins.isEmpty()
                                        && ffPartition.maxReplicaGroupSize()
                                            <= actionParams.maxCandidateSinks
                                ) {
                                    boundedPartitions.add(ffPartition);
                                }
                            }
                            if (boundedPartitions.isEmpty()) {
                                diagnostics.reject(
                                    "large_fanout_no_beneficial_partition",
                                    "large FF-driver fanout has no bounded moved-sink partition within max_candidate_sinks",
                                    evidence,
                                    sourceNet,
                                    sourceCell,
                                    recovered,
                                    largeFanoutEvidence
                                );
                                continue;
                            }
                            ffPartitions = boundedPartitions;
                        }
                        long placementIndexStarted = System.nanoTime();
                        FfPlacementTargetIndex ffPlacementIndex =
                            FfPlacementTargetIndex.forSource(
                                design,
                                sourceCell,
                                actionParams.onlyUseEmptySites
                            );
                        diagnostics.recordPlacementIndexBuild(
                            placementIndexStarted,
                            ffPlacementIndex.targetCount()
                        );
                        int acceptedControlledBeforeSource = ffCandidates.size();
                        FfReplicationPlanCandidate fallbackBaselineCandidate = null;
                        int placementAlternativesPerPartition =
                            placementAlternativesPerPartition(actionParams, ffPartitions.size());
                        for (SinkPartitionPlan ffPartition : ffPartitions) {
                            long placementSearchStarted = System.nanoTime();
                            List<List<PlacementTarget>> targetAlternatives =
                                findFlipFlopPlacementTargetAlternatives(
                                    design,
                                    sourceCell,
                                    actionParams,
                                    ffPartition,
                                    recovered.sinkSiteEvidence,
                                    ffPlacementIndex,
                                    placementAlternativesPerPartition
                                );
                            diagnostics.recordPlacementAlternativeSearch(
                                placementSearchStarted,
                                targetAlternatives.size()
                            );
                            diagnostics.recordControlledFfSinkPartitionEvaluated(
                                targetAlternatives.size()
                            );
                            if (targetAlternatives.isEmpty()) {
                                diagnostics.rejectControlledFfCandidate(
                                    "empty_ff_placement_target_unavailable",
                                    "no legal nearby FF placement target found for replica",
                                    evidence,
                                    sourceNet,
                                    sourceCell,
                                    recovered,
                                    ffPartition,
                                    null,
                                    Map.of()
                                );
                                continue;
                            }
                            for (List<PlacementTarget> targets : targetAlternatives) {
                                diagnostics.recordControlledFfCandidateEvaluated();
                                long assessmentStarted = System.nanoTime();
                                ControlledFfPlanAssessment assessment =
                                    controlledFfPlanAssessment(
                                        design,
                                        sourceCell,
                                        sourceNet,
                                        actionParams,
                                        recovered,
                                        ffPartition,
                                        targets
                                    );
                                diagnostics.recordControlledFfAssessment(assessmentStarted);
                                mergeFfSourceClassEvidence(assessment.components, ffSourceClass);
                                if (!assessment.accepted) {
                                    diagnostics.rejectControlledFfCandidate(
                                        assessment.rejectionReason,
                                        assessment.message,
                                        evidence,
                                        sourceNet,
                                        sourceCell,
                                        recovered,
                                        ffPartition,
                                        targets.isEmpty() ? null : targets.get(0),
                                        assessment.components
                                    );
                                    if (
                                        fallbackBaselineCandidate == null
                                            && controlledFfPlanFallbackBaselineAllowed(assessment)
                                    ) {
                                        FfCandidateScore fallbackScore = scoreFfDriverCandidate(
                                            design,
                                            sourceCell,
                                            sourceNet,
                                            actionParams,
                                            evidence,
                                            recovered,
                                            ffPartition,
                                            targets,
                                            assessment
                                        );
                                        fallbackBaselineCandidate = new FfReplicationPlanCandidate(
                                            sourceCell.getName(),
                                            sourceNet.getName(),
                                            evidence.sourcePinName,
                                            ffPartition,
                                            targets,
                                            fallbackScore,
                                            true
                                        );
                                    }
                                    continue;
                                }
                                FfCandidateScore score = scoreFfDriverCandidate(
                                    design,
                                    sourceCell,
                                    sourceNet,
                                    actionParams,
                                    evidence,
                                    recovered,
                                    ffPartition,
                                    targets,
                                    assessment
                                );
                                String physicalBenefitRejection =
                                    controlledFfPhysicalBenefitRejectionReason(score);
                                if (physicalBenefitRejection != null) {
                                    String message =
                                        controlledFfPhysicalBenefitRejectionMessage(
                                            physicalBenefitRejection,
                                            score
                                        );
                                    diagnostics.rejectControlledFfCandidate(
                                        physicalBenefitRejection,
                                        message,
                                        evidence,
                                        sourceNet,
                                        sourceCell,
                                        recovered,
                                        ffPartition,
                                        targets.isEmpty() ? null : targets.get(0),
                                        score.components
                                    );
                                    continue;
                                }
                                ffCandidates.add(new FfReplicationPlanCandidate(
                                    sourceCell.getName(),
                                    sourceNet.getName(),
                                    evidence.sourcePinName,
                                    ffPartition,
                                    targets,
                                    score,
                                    false
                                ));
                                diagnostics.recordControlledFfCandidateAccepted(
                                    assessment.components
                                );
                            }
                        }
                        if (
                            ffCandidates.size() == acceptedControlledBeforeSource
                                && fallbackBaselineCandidate != null
                        ) {
                            ffCandidates.add(fallbackBaselineCandidate);
                            diagnostics.recordFanoutOptimizationFallbackCandidateAccepted();
                        }
                        continue;
                    }
                }
                if (
                    allowedReplicationTypes.contains(EQUIVALENT_DRIVER_REWIRE)
                        && actionParams.maxReplicas >= 0
                        && isSupportedLutCell(sourceCell)
                ) {
                    EquivalentDriverCandidate equivalent = findEquivalentDriver(
                        design,
                        sourceCell,
                        sourceNet
                    );
                    if (equivalent != null && firstNonFfPlan.isEmpty()) {
                        firstNonFfPlan = clusteredReplicationPlanJson(
                            actionId,
                            sourceIdentity,
                            actionParams,
                            EQUIVALENT_DRIVER_REWIRE,
                            "equivalent_driver",
                            sourceCell.getName(),
                            sourceNet.getName(),
                            evidence.sourcePinName,
                            0,
                            partition,
                            List.of(),
                            Map.of(
                                "alternative_driver",
                                equivalent.alternativeCell.getName(),
                                "alternative_net",
                                equivalent.alternativeNet.getName(),
                                "alternative_driver_pin",
                                equivalent.driverPin
                            ),
                            List.of(
                                "equivalent_driver_structural_match",
                                "rw_source_identity_revalidated"
                            )
                        );
                        continue;
                    }
                }
                if (
                    allowedReplicationTypes.contains(SHORT_CONE_REPLICATION)
                        && isSupportedLutCell(sourceCell)
                        && actionParams.maxReplicas > 0
                        && actionParams.maxConeCells >= 1
                        && actionParams.maxConeDepth >= 1
                ) {
                    ShortConeModel cone = discoverShortCone(
                        design,
                        sourceCell,
                        sourceNet,
                        actionParams
                    );
                    if (preferShortConeForPlanner(
                            cone.cellCount(),
                            allowedReplicationTypes.contains(LUT_CELL_REPLICATION),
                            cone.evidenceError == null
                        )) {
                        List<PlacementTarget> targets = findEmptyLutPlacementTargetsForCone(
                            design,
                            cone.topologicalCells(),
                            actionParams.placementSearchRadiusTiles,
                            actionParams.onlyUseEmptySites
                        );
                        if (targets.size() == cone.cellCount() && firstNonFfPlan.isEmpty()) {
                            firstNonFfPlan = clusteredReplicationPlanJson(
                                actionId,
                                sourceIdentity,
                                actionParams,
                                SHORT_CONE_REPLICATION,
                                "short_cone",
                                sourceCell.getName(),
                                sourceNet.getName(),
                                evidence.sourcePinName,
                                1,
                                partition,
                                targets.stream().map(PlacementTarget::toMap).toList(),
                                cone.selectedObjectExtras(),
                                List.of(
                                    "short_cone_clone_candidate",
                                    cone.cellCount() > 1
                                        ? "bounded_multi_cell_lut_cone"
                                        : "bounded_single_lut_cone",
                                    "timing_region_balanced_v1",
                                    "rw_source_identity_revalidated"
                                )
                            );
                            continue;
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
                    PlacementTarget target = findEmptyLutPlacementTarget(
                        design,
                        sourceCell,
                        actionParams.placementSearchRadiusTiles
                    );
                    if (target == null) {
                        continue;
                    }
                    if (firstNonFfPlan.isEmpty()) {
                        firstNonFfPlan = clusteredReplicationPlanJson(
                        actionId,
                        sourceIdentity,
                        actionParams,
                        LUT_CELL_REPLICATION,
                        "lut",
                        sourceCell.getName(),
                        sourceNet.getName(),
                        evidence.sourcePinName,
                        1,
                        partition,
                        List.of(target.toMap()),
                        Map.of(),
                        List.of("lut_cell_clone_candidate", "rw_source_identity_revalidated")
                        );
                    }
                }
            }
        }
        if (!ffCandidates.isEmpty()) {
            List<FfReplicationPlanCandidate> ranked = FfReplicationPlanCandidate.ranked(ffCandidates);
            for (int index = 0; index < ranked.size(); index++) {
                String planJson = ranked.get(index).toPlanJson(
                    actionId,
                    sourceIdentity,
                    actionParams,
                    index + 1,
                    diagnostics.candidateObjectPoolCount,
                    diagnostics.ffSearchSummary(ffCandidates.size(), ranked.size())
                );
                String scopeDigest = JsonSupport.optionalStringField(planJson, "scope_digest");
                if (suppressedScopes.contains(scopeDigest)) {
                    diagnostics.rejectSynthetic(
                        "suppressed_replication_scope",
                        "ranked FF-driver scope was already attempted in this run: " + scopeDigest,
                        ranked.get(index).sourceCellName,
                        ranked.get(index).sourceNetName
                    );
                    continue;
                }
                return planJson;
            }
        }
        if (!firstNonFfPlan.isEmpty()) {
            return firstNonFfPlan;
        }
        return "";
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
        for (Map.Entry<String, Object> entry : plannerMetadata.entrySet()) {
            plan.put(entry.getKey(), entry.getValue());
        }
        plan.put("scope_digest", prefixedSha256("replication-scope-sha256", replicationScopeData(plan)));
        plan.put("plan_digest", replicationPlanDigest(jsonValue(plan, false)));
        return jsonValue(plan, false);
    }

    static boolean preferShortConeForPlanner(
        int coneCellCount,
        boolean lutReplicationAllowed,
        boolean coneEvidenceOk
    ) {
        return coneEvidenceOk && (coneCellCount > 1 || !lutReplicationAllowed);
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

    private static boolean isSupportedFlipFlop(Cell cell) {
        if (cell == null || cell.getBEL() == null || !cell.getBEL().isFF()) {
            return false;
        }
        String type = cell.getType();
        return type != null
            && (type.equals("FDRE")
                || type.equals("FDSE")
                || type.equals("FDCE")
                || type.equals("FDPE"));
    }

    private static boolean sourcePrimitiveCanFeedAllowedReplication(
        Cell sourceCell,
        List<String> allowedReplicationTypes
    ) {
        if (sourceCell == null || allowedReplicationTypes == null) {
            return false;
        }
        if (allowedReplicationTypes.contains(FF_DRIVER_FANOUT_REPLICATION)
            && isSupportedFlipFlop(sourceCell)) {
            return true;
        }
        boolean lutFamilyAllowed =
            allowedReplicationTypes.contains(LUT_CELL_REPLICATION)
                || allowedReplicationTypes.contains(EQUIVALENT_DRIVER_REWIRE)
                || allowedReplicationTypes.contains(SHORT_CONE_REPLICATION);
        return lutFamilyAllowed && isSupportedLutCell(sourceCell);
    }

    private static String unsupportedReplicationDriverMessage(
        Cell sourceCell,
        List<String> allowedReplicationTypes
    ) {
        String primitive = sourceCell == null ? "" : sourceCell.getType();
        if (allowedReplicationTypes != null
            && allowedReplicationTypes.size() == 1
            && allowedReplicationTypes.contains(FF_DRIVER_FANOUT_REPLICATION)) {
            return "ff_driver_fanout_replication_v1 requires a source FDRE/FDSE/FDCE/FDPE cell; skipping sink recovery for unsupported primitive "
                + primitive;
        }
        return "no enabled clustered-replication tactic supports source primitive "
            + primitive;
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

    private static RecoveredSinkSet recoverSourceNetSinks(
        Design design,
        Net sourceNet,
        String sourceNetName
    ) {
        List<SitePinInst> sinkPins = sourceNet.getSinkPins();
        if (sinkPins == null || sinkPins.isEmpty()) {
            return RecoveredSinkSet.error("pre-mutation source net has no recoverable sinks");
        }
        List<String> logicalPins = new ArrayList<>();
        Map<String, String> physicalSitePins = new LinkedHashMap<>();
        Map<String, SinkSiteEvidence> sinkSiteEvidence = new LinkedHashMap<>();
        List<Map<String, Object>> groupedSinkProofs = new ArrayList<>();
        for (SitePinInst sinkPin : sinkPins) {
            if (sinkPin == null || sinkPin.getSiteInst() == null) {
                return RecoveredSinkSet.error(
                    "pre-mutation source net has a sink without site evidence"
                );
            }
            SinkRecoveryResult recovery = recoverLogicalSinkPinsAtSiteDetailed(
                design,
                sourceNetName,
                sinkPin
            );
            List<String> matches = recovery.logicalPins;
            if (matches.isEmpty()) {
                return RecoveredSinkSet.error(
                    "cannot recover logical sink identity for source-net site pin: "
                        + sinkPin.getName(),
                    recovery.ambiguityReport
                );
            }
            if (matches.size() > 1 && recovery.groupedSinkProof.isEmpty()) {
                return RecoveredSinkSet.error(
                    "ambiguous logical sink identity for source-net site pin: "
                        + sinkPin.getName()
                        + "; candidate_logical_pins="
                        + matches
                        + "; checked_evidence_sources="
                        + recovery.checkedEvidenceSources,
                    recovery.ambiguityReport
                );
            }
            if (!recovery.groupedSinkProof.isEmpty()) {
                groupedSinkProofs.add(recovery.groupedSinkProof);
            }
            for (String logicalPin : matches) {
                logicalPins.add(logicalPin);
                physicalSitePins.put(logicalPin, sinkPin.getName());
                sinkSiteEvidence.put(logicalPin, SinkSiteEvidence.fromSitePin(sinkPin));
            }
        }
        if (new LinkedHashSet<>(logicalPins).size() != logicalPins.size()) {
            return RecoveredSinkSet.error(
                "pre-mutation source net maps multiple physical sinks to one logical pin"
            );
        }
        return RecoveredSinkSet.ok(
            logicalPins,
            physicalSitePins,
            sinkSiteEvidence,
            groupedSinkProofs
        );
    }

    private static List<String> recoverLogicalSinkPinsAtSite(
        Design design,
        String sourceNetName,
        SitePinInst sinkPin
    ) {
        return recoverLogicalSinkPinsAtSiteDetailed(
            design,
            sourceNetName,
            sinkPin
        ).logicalPins;
    }

    private static SinkRecoveryResult recoverLogicalSinkPinsAtSiteDetailed(
        Design design,
        String sourceNetName,
        SitePinInst sinkPin
    ) {
        List<String> checkedEvidenceSources = List.of(
            "physical_site_pin",
            "site_wire",
            "bel_pin_site_wire_crosscheck",
            "edif_net_membership",
            "cell_logical_physical_pin_mapping",
            "corresponding_site_pin",
            "site_wire_net",
            "site_bel_occupancy"
        );
        List<String> matches = new ArrayList<>();
        List<String> exactSitePinMatches = new ArrayList<>();
        List<String> strictSiteWireMatches = new ArrayList<>();
        List<Map<String, Object>> candidateReports = new ArrayList<>();
        for (Cell cell : safeSiteCells(sinkPin.getSiteInst())) {
            if (cell == null
                || cell.getSiteInst() == null
                || !cell.getSiteInst().equals(sinkPin.getSiteInst())) {
                continue;
            }
            for (String pinName : replicationSinkLogicalPins(cell)) {
                SinkLogicalPinEvidence evidence = sinkLogicalPinEvidence(
                    design,
                    sourceNetName,
                    sinkPin,
                    cell,
                    pinName
                );
                if (!evidence.sourceNetMatches) {
                    continue;
                }
                candidateReports.add(evidence.toMap());
                if (!evidence.reachesSitePin) {
                    continue;
                }
                String logicalPin = cell.getName() + "/" + pinName;
                matches.add(logicalPin);
                if (evidence.exactSitePinProof) {
                    exactSitePinMatches.add(logicalPin);
                }
                if (evidence.strictSiteWireEdifProof) {
                    strictSiteWireMatches.add(logicalPin);
                }
            }
        }
        List<String> uniqueMatches = uniqueStrings(matches);
        List<String> uniqueExactSitePinMatches = uniqueStrings(exactSitePinMatches);
        List<String> uniqueStrictSiteWireMatches = uniqueStrings(strictSiteWireMatches);
        if (uniqueStrictSiteWireMatches.size() == 1) {
            return SinkRecoveryResult.ok(uniqueStrictSiteWireMatches, checkedEvidenceSources);
        }
        if (uniqueStrictSiteWireMatches.size() > 1) {
            Map<String, Object> groupedProof = groupedSinkProof(
                sourceNetName,
                sinkPin,
                uniqueStrictSiteWireMatches,
                candidateReports,
                checkedEvidenceSources
            );
            if (!groupedProof.isEmpty()) {
                return SinkRecoveryResult.okGrouped(
                    uniqueStrictSiteWireMatches,
                    checkedEvidenceSources,
                    groupedProof
                );
            }
        }
        if (
            uniqueMatches.size() > 1
                && uniqueExactSitePinMatches.size() == 1
                && uniqueStrictSiteWireMatches.isEmpty()
        ) {
            return SinkRecoveryResult.ok(uniqueExactSitePinMatches, checkedEvidenceSources);
        }
        Map<String, Object> ambiguity = new LinkedHashMap<>();
        if (uniqueMatches.isEmpty() || uniqueMatches.size() > 1) {
            ambiguity.put("physical_site_pin", sinkPin == null ? null : sinkPin.getName());
            ambiguity.put("site_inst", sinkPin == null ? null : sinkPin.getSiteInstName());
            ambiguity.put("site_wire", safeSiteWireName(sinkPin));
            ambiguity.put("source_net", sourceNetName);
            ambiguity.put("candidate_logical_pins", uniqueMatches);
            ambiguity.put("exact_site_pin_candidates", uniqueExactSitePinMatches);
            ambiguity.put("site_wire_edif_candidates", uniqueStrictSiteWireMatches);
            ambiguity.put("checked_evidence_sources", checkedEvidenceSources);
            ambiguity.put("candidate_pin_evidence", sampleMaps(candidateReports, 12));
            ambiguity.put(
                "ambiguity_reason",
                uniqueMatches.isEmpty()
                    ? "no_logical_pin_reaches_physical_site_pin"
                    : uniqueStrictSiteWireMatches.size() > 1
                        ? "multi_logical_sink_behind_site_pin_unresolved"
                        : "multiple_logical_pins_remain_possible"
            );
            if (uniqueStrictSiteWireMatches.size() > 1) {
                ambiguity.put(
                    "legacy_ambiguity_reason",
                    "ambiguous_sink_ownership_after_site_wire_bel_edif_crosscheck"
                );
            }
        }
        return new SinkRecoveryResult(uniqueMatches, checkedEvidenceSources, ambiguity, Map.of());
    }

    private static Map<String, Object> groupedSinkProof(
        String sourceNetName,
        SitePinInst sinkPin,
        List<String> groupedPins,
        List<Map<String, Object>> candidateReports,
        List<String> checkedEvidenceSources
    ) {
        if (groupedPins == null || groupedPins.size() < 2) {
            return Map.of();
        }
        List<Map<String, Object>> groupedReports = new ArrayList<>();
        Set<String> unresolved = new LinkedHashSet<>(groupedPins);
        for (Map<String, Object> report : candidateReports) {
            Object pin = report.get("logical_pin");
            if (!(pin instanceof String logicalPin) || !unresolved.contains(logicalPin)) {
                continue;
            }
            boolean strictSiteWire = Boolean.TRUE.equals(report.get("strict_site_wire_edif_proof"));
            boolean reachesSitePin = Boolean.TRUE.equals(report.get("reaches_site_pin"));
            boolean sourceNetMatches = Boolean.TRUE.equals(report.get("physical_net_matches"))
                || Boolean.TRUE.equals(report.get("logical_net_matches"));
            if (!strictSiteWire || !reachesSitePin || !sourceNetMatches) {
                return Map.of();
            }
            groupedReports.add(new LinkedHashMap<>(report));
            unresolved.remove(logicalPin);
        }
        if (!unresolved.isEmpty()) {
            return Map.of();
        }
        Map<String, Object> proof = new LinkedHashMap<>();
        proof.put("proof_kind", "multi_logical_sink_behind_site_pin_grouped");
        proof.put("physical_site_pin", sinkPin == null ? null : sinkPin.getName());
        proof.put("site_inst", sinkPin == null ? null : sinkPin.getSiteInstName());
        proof.put("site_wire", safeSiteWireName(sinkPin));
        proof.put("source_net", sourceNetName);
        proof.put("grouped_logical_pins", groupedPins);
        proof.put("checked_evidence_sources", checkedEvidenceSources);
        proof.put("candidate_pin_evidence", sampleMaps(groupedReports, 12));
        proof.put(
            "acceptance_rule",
            "all surviving logical pins have strict site-wire plus source-net proof on the same physical site pin"
        );
        return proof;
    }

    private static SinkLogicalPinEvidence sinkLogicalPinEvidence(
        Design design,
        String sourceNetName,
        SitePinInst sinkPin,
        Cell cell,
        String logicalPinName
    ) {
        PinNetEvidence netEvidence = pinNetEvidence(design, cell.getName(), logicalPinName);
        String connectedNet = connectedNetNameStrict(design, cell.getName(), logicalPinName);
        boolean physicalNetMatches = sourceNetName != null && sourceNetName.equals(connectedNet);
        boolean logicalNetMatches = sourceNetName != null
            && sourceNetName.equals(netEvidence.logicalNetName);
        String physicalPinName = physicalPinMapping(cell, logicalPinName);
        String logicalSiteWire = safeSiteWireNameFromLogicalPin(cell, logicalPinName);
        String physicalSiteWire = safeSiteWireNameFromPhysicalPin(cell, physicalPinName);
        String sinkWireName = safeSiteWireName(sinkPin);
        SitePinInst logicalSitePin = safeSitePinFromLogicalPin(cell, logicalPinName);
        SitePinInst physicalSitePin = sitePinFromPhysicalMapping(cell, logicalPinName);
        List<String> correspondingSitePins = correspondingSitePinNames(cell, logicalPinName);
        boolean exactCorrespondingPin = sinkPin != null
            && correspondingSitePins.contains(sinkPin.getName());
        boolean exactLogicalSitePin = sameSitePin(logicalSitePin, sinkPin);
        boolean exactPhysicalSitePin = sameSitePin(physicalSitePin, sinkPin);
        boolean siteWireMatches = sameSiteWire(logicalSiteWire, sinkWireName)
            || sameSiteWire(physicalSiteWire, sinkWireName);
        boolean exactPhysicalPin = sinkPin != null
            && physicalPinName != null
            && physicalPinName.equals(sinkPin.getName())
            && siteWireMatches;
        boolean reachesSitePin = logicalPinReachesSitePin(cell, logicalPinName, sinkPin);
        boolean exactSitePinProof = exactCorrespondingPin
            || exactPhysicalPin
            || exactLogicalSitePin
            || exactPhysicalSitePin;
        boolean strictSiteWireEdifProof = (physicalNetMatches || logicalNetMatches)
            && siteWireMatches
            && (
                exactCorrespondingPin
                    || exactPhysicalPin
                    || exactLogicalSitePin
                    || exactPhysicalSitePin
            );
        return new SinkLogicalPinEvidence(
            cell.getName(),
            logicalPinName,
            cell.getType(),
            cell.getSiteName(),
            cell.getBELName(),
            physicalNetMatches || logicalNetMatches,
            physicalNetMatches,
            logicalNetMatches,
            reachesSitePin,
            exactSitePinProof,
            strictSiteWireEdifProof,
            siteWireMatches,
            connectedNet,
            netEvidence.logicalNetName,
            physicalPinName,
            logicalSiteWire,
            physicalSiteWire,
            sitePinIdentity(logicalSitePin),
            sitePinIdentity(physicalSitePin),
            correspondingSitePins
        );
    }

    private static List<String> correspondingSitePinNames(Cell cell, String logicalPinName) {
        List<String> names = new ArrayList<>();
        if (cell == null || logicalPinName == null) {
            return names;
        }
        try {
            names.addAll(cell.getAllCorrespondingSitePinNames(logicalPinName));
        } catch (RuntimeException ignored) {
            // Some RapidWright primitive mappings do not expose all corresponding pins.
        }
        try {
            String sitePin = cell.getCorrespondingSitePinName(logicalPinName);
            if (sitePin != null && !sitePin.isEmpty()) {
                names.add(sitePin);
            }
        } catch (RuntimeException ignored) {
            // Keep any all-corresponding evidence already recovered.
        }
        return uniqueStrings(names);
    }

    private static List<String> replicationSinkLogicalPins(Cell cell) {
        List<String> pins = new ArrayList<>(COMMON_REPLICATION_SINK_LOGICAL_PINS);
        try {
            pins.addAll(cell.getPinMappingsP2L().values());
        } catch (RuntimeException ignored) {
            // Keep the fixed common list when a primitive has no explicit map.
        }
        try {
            pins.addAll(cell.getPinMappingsL2P().keySet());
        } catch (RuntimeException ignored) {
            // Keep the fixed common list when a primitive has no explicit map.
        }
        return uniqueStrings(pins);
    }

    private static boolean logicalPinReachesSitePin(
        Cell cell,
        String logicalPinName,
        SitePinInst sinkPin
    ) {
        String sinkWireName = safeSiteWireName(sinkPin);
        if (sameSiteWire(safeSiteWireNameFromLogicalPin(cell, logicalPinName), sinkWireName)) {
            return true;
        }
        String physicalPinName;
        try {
            physicalPinName = cell.getPhysicalPinMapping(logicalPinName);
        } catch (RuntimeException ignored) {
            physicalPinName = null;
        }
        if (sameSiteWire(safeSiteWireNameFromPhysicalPin(cell, physicalPinName), sinkWireName)) {
            return true;
        }
        SitePinInst logicalSitePin = safeSitePinFromLogicalPin(cell, logicalPinName);
        if (logicalSitePin == null) {
            logicalSitePin = sitePinFromPhysicalMapping(cell, logicalPinName);
        }
        return sameSitePin(logicalSitePin, sinkPin);
    }

    private static String safeSiteWireName(SitePinInst pin) {
        if (pin == null) {
            return null;
        }
        try {
            return pin.getSiteWireName();
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static boolean sameSiteWire(String left, String right) {
        return left != null && right != null && left.equals(right);
    }

    private static boolean sameSitePin(SitePinInst left, SitePinInst right) {
        if (left == null || right == null) {
            return false;
        }
        if (left.equals(right)) {
            return true;
        }
        return left.getSiteInst() != null
            && right.getSiteInst() != null
            && left.getSiteInst().equals(right.getSiteInst())
            && left.getName().equals(right.getName());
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

    private static FfSourceClassEvidence ffSourceClassEvidence(
        Net sourceNet,
        Cell sourceCell,
        RecoveredSinkSet recoveredOriginalSinks
    ) {
        Map<String, Object> evidence = new LinkedHashMap<>();
        String sourceNetName = sourceNet == null ? "" : safeString(sourceNet.getName());
        String sourceCellName = sourceCell == null ? "" : safeString(sourceCell.getName());
        String combinedName = sourceCellName + " " + sourceNetName;
        Set<String> tokens = nameTokens(combinedName);
        List<String> sourceNameHits = sourceClassNameHits(combinedName, tokens);
        int totalSinks = recoveredOriginalSinks == null ? 0 : recoveredOriginalSinks.logicalPins.size();
        int dataSinkCount = 0;
        int controlSinkCount = 0;
        int stateSinkNameCount = 0;
        int protocolSinkNameCount = 0;
        int enableSinkNameCount = 0;
        int resetClockSinkNameCount = 0;
        if (recoveredOriginalSinks != null) {
            for (String logicalPin : recoveredOriginalSinks.logicalPins) {
                String pinName = logicalPinName(logicalPin);
                if (pinName != null && pinName.equalsIgnoreCase("D")) {
                    dataSinkCount++;
                }
                if (isControlLogicalSinkPin(logicalPin)) {
                    controlSinkCount++;
                }
                String sinkName = logicalPin == null ? "" : logicalPin;
                Set<String> sinkTokens = nameTokens(sinkName);
                if (stateOrFsmName(sinkName, sinkTokens)) {
                    stateSinkNameCount++;
                }
                if (validReadyProtocolName(sinkName, sinkTokens)) {
                    protocolSinkNameCount++;
                }
                if (enableControlName(sinkName, sinkTokens)) {
                    enableSinkNameCount++;
                }
                if (resetOrClockName(sinkName, sinkTokens)) {
                    resetClockSinkNameCount++;
                }
            }
        }
        String classification = "data_ff_driver";
        String rejectionReason = "";
        String message = "";
        if (sourceNet != null && (sourceNet.isClockNet() || sourceNet.isStaticNet())) {
            classification = "reset_or_clock_like_driver";
            rejectionReason = "pre_apply_reset_or_clock_like_source";
            message = "FF-driver source net is clock/static-like and outside data fanout replication: "
                + sourceNetName;
        } else if (resetOrClockName(combinedName, tokens)) {
            classification = "reset_or_clock_like_driver";
            rejectionReason = "pre_apply_reset_or_clock_like_source";
            message = "FF-driver source name is reset/clock-like and outside data fanout replication: "
                + sourceNetName;
        } else if (stateOrFsmName(combinedName, tokens)
            || dominantNamedSinkClass(stateSinkNameCount, totalSinks)) {
            classification = "state_or_fsm_driver";
            rejectionReason = "pre_apply_state_or_fsm_source";
            message = "FF-driver source appears to drive FSM/state fanout, not payload data: "
                + sourceNetName;
        } else if (validReadyProtocolName(combinedName, tokens)
            || dominantNamedSinkClass(protocolSinkNameCount, totalSinks)) {
            classification = "valid_ready_protocol_driver";
            rejectionReason = "pre_apply_valid_protocol_source";
            message = "FF-driver source appears to drive valid/ready/protocol fanout, not payload data: "
                + sourceNetName;
        } else if (enableControlName(combinedName, tokens)
            || dominantNamedSinkClass(enableSinkNameCount, totalSinks)
            || dominantControlSinkMix(controlSinkCount, totalSinks)) {
            classification = "enable_or_control_driver";
            rejectionReason = "pre_apply_control_enable_source";
            message = "FF-driver source appears to drive enable/control fanout, not payload data: "
                + sourceNetName;
        } else if (totalSinks > 0 && dataSinkCount == 0 && controlSinkCount > 0) {
            classification = "unknown_control_risk";
            rejectionReason = "pre_apply_unknown_control_risk";
            message = "FF-driver source has no recovered payload D sinks and has control-pin sink risk: "
                + sourceNetName;
        }
        evidence.put("ff_source_classification", classification);
        evidence.put("source_classification", classification);
        evidence.put("ff_source_rejection_reason", rejectionReason);
        evidence.put("source_classification_name_hits", sourceNameHits);
        evidence.put("source_cell_name", sourceCellName);
        evidence.put("source_net_name", sourceNetName);
        evidence.put("sink_count", totalSinks);
        evidence.put("data_sink_count", dataSinkCount);
        evidence.put("control_sink_count", controlSinkCount);
        evidence.put("state_sink_name_count", stateSinkNameCount);
        evidence.put("protocol_sink_name_count", protocolSinkNameCount);
        evidence.put("enable_sink_name_count", enableSinkNameCount);
        evidence.put("reset_clock_sink_name_count", resetClockSinkNameCount);
        evidence.put(
            "ff_driver_planner_decision",
            classification.equals("data_ff_driver")
                ? "data_ff_driver"
                : classification
        );
        return new FfSourceClassEvidence(
            classification,
            rejectionReason,
            message,
            evidence
        );
    }

    private static boolean dominantNamedSinkClass(int classCount, int totalSinks) {
        return totalSinks > 0 && classCount > 0 && classCount * 2 >= totalSinks;
    }

    private static boolean dominantControlSinkMix(int controlSinkCount, int totalSinks) {
        return totalSinks > 0 && controlSinkCount > 0 && controlSinkCount * 2 >= totalSinks;
    }

    private static List<String> sourceClassNameHits(String text, Set<String> tokens) {
        List<String> hits = new ArrayList<>();
        if (stateOrFsmName(text, tokens)) {
            hits.add("state_or_fsm_name");
        }
        if (validReadyProtocolName(text, tokens)) {
            hits.add("valid_ready_protocol_name");
        }
        if (enableControlName(text, tokens)) {
            hits.add("enable_control_name");
        }
        if (resetOrClockName(text, tokens)) {
            hits.add("reset_clock_name");
        }
        return hits;
    }

    private static boolean stateOrFsmName(String text, Set<String> tokens) {
        String upper = safeString(text).toUpperCase(Locale.ROOT);
        return upper.contains("AP_CS_FSM")
            || upper.contains("AP_NS_FSM")
            || upper.contains("FSM")
            || tokenOrPrefix(tokens, "STATE")
            || tokenOrPrefix(tokens, "NSTATE")
            || tokenOrPrefix(tokens, "NEXTSTATE");
    }

    private static boolean validReadyProtocolName(String text, Set<String> tokens) {
        String upper = safeString(text).toUpperCase(Locale.ROOT);
        return upper.contains("TVALID")
            || upper.contains("TREADY")
            || upper.contains("TLAST")
            || upper.contains("TUSER")
            || upper.contains("TKEEP")
            || upper.contains("TSTRB")
            || tokenOrPrefix(tokens, "VALID")
            || tokenOrPrefix(tokens, "READY");
    }

    private static boolean enableControlName(String text, Set<String> tokens) {
        String upper = safeString(text).toUpperCase(Locale.ROOT);
        return upper.contains("AP_ENABLE")
            || tokenOrPrefix(tokens, "ENABLE")
            || tokens.contains("EN")
            || tokens.contains("CE")
            || tokenOrPrefix(tokens, "CTRL")
            || tokenOrPrefix(tokens, "CONTROL")
            || tokens.contains("WE")
            || tokenOrPrefix(tokens, "WEN")
            || tokenOrPrefix(tokens, "REN")
            || tokenOrPrefix(tokens, "START")
            || tokenOrPrefix(tokens, "DONE")
            || tokenOrPrefix(tokens, "IDLE");
    }

    private static boolean resetOrClockName(String text, Set<String> tokens) {
        String upper = safeString(text).toUpperCase(Locale.ROOT);
        return upper.contains("CLOCK")
            || tokenOrPrefix(tokens, "CLK")
            || tokenOrPrefix(tokens, "RESET")
            || tokenOrPrefix(tokens, "RST");
    }

    private static Set<String> nameTokens(String text) {
        Set<String> tokens = new LinkedHashSet<>();
        String upper = safeString(text).toUpperCase(Locale.ROOT);
        for (String token : upper.split("[^A-Z0-9]+")) {
            if (!token.isEmpty()) {
                tokens.add(token);
            }
        }
        return tokens;
    }

    private static boolean tokenOrPrefix(Set<String> tokens, String tokenPrefix) {
        if (tokens == null || tokenPrefix == null || tokenPrefix.isEmpty()) {
            return false;
        }
        for (String token : tokens) {
            if (token.equals(tokenPrefix) || token.startsWith(tokenPrefix)) {
                return true;
            }
        }
        return false;
    }

    private static void mergeFfSourceClassEvidence(
        Map<String, Object> target,
        FfSourceClassEvidence sourceClass
    ) {
        if (target == null || sourceClass == null) {
            return;
        }
        Map<String, Object> evidence = sourceClass.toMap();
        evidence.remove("ff_driver_planner_decision");
        target.putAll(evidence);
    }

    private static String ffDriverFanoutPlanPreconditionError(
        Design design,
        Net sourceNet,
        Cell sourceCell,
        RecoveredSinkSet recoveredOriginalSinks
    ) {
        int logicalFanout = recoveredOriginalSinks.logicalPins.size();
        int physicalFanout = sourceNet.getFanOut();
        int sinkPinFanout = sourceNet.getSinkPins() == null ? 0 : sourceNet.getSinkPins().size();
        int observedFanout = Math.max(physicalFanout, sinkPinFanout);
        if (
            logicalFanout < MIN_FF_DRIVER_FANOUT_FOR_REPLICATION
                || observedFanout < MIN_FF_DRIVER_FANOUT_FOR_REPLICATION
        ) {
            return "FF-driver fanout below replication threshold: logical_sinks="
                + logicalFanout
                + " physical_fanout="
                + observedFanout
                + " min="
                + MIN_FF_DRIVER_FANOUT_FOR_REPLICATION;
        }
        String siteEvidenceError = recoveredOriginalSinks.siteEvidenceError();
        if (siteEvidenceError != null) {
            return siteEvidenceError;
        }
        String dataNetName = connectedNetNameStrict(design, sourceCell.getName(), "D");
        if (dataNetName == null || dataNetName.isEmpty()) {
            return "FF-driver data boundary net evidence is unavailable";
        }
        Net dataNet = design.getNet(dataNetName);
        if (dataNet == null) {
            return "FF-driver data boundary net is unresolved: " + dataNetName;
        }
        if (!dataNet.isStaticNet()
            && !staticLike(dataNetName)
            && !safeVivadoRepairNet(dataNet)) {
            return "FF-driver data boundary net is unsafe for targeted repair: "
                + dataNetName;
        }
        return null;
    }

    private static String controlledFfPlacementTargetError(
        Design design,
        Cell sourceCell,
        PlacementTarget target,
        ReplicationActionParams actionParams,
        RecoveredSinkSet recoveredOriginalSinks,
        ReplicationApplyPlan plan
    ) {
        List<String> replicaSinkPins = plan.sinkGroups.size() > 1
            ? plan.sinkGroups.get(1).sinkPins
            : List.of();
        return controlledFfPlacementTargetError(
            design,
            sourceCell,
            target,
            actionParams,
            recoveredOriginalSinks,
            replicaSinkPins
        );
    }

    private static String controlledFfPlacementTargetError(
        Design design,
        Cell sourceCell,
        PlacementTarget target,
        ReplicationActionParams actionParams,
        RecoveredSinkSet recoveredOriginalSinks,
        SinkPartitionPlan partition
    ) {
        return controlledFfPlacementTargetError(
            design,
            sourceCell,
            target,
            actionParams,
            recoveredOriginalSinks,
            partition == null ? List.of() : partition.replicaGroupPins
        );
    }

    private static String controlledFfPlacementTargetError(
        Design design,
        Cell sourceCell,
        PlacementTarget target,
        ReplicationActionParams actionParams,
        RecoveredSinkSet recoveredOriginalSinks,
        List<String> replicaSinkPins
    ) {
        if (target == null) {
            return "controlled FF clone placement target is missing";
        }
        Site targetSite = target.resolveSite(design);
        BEL targetBel = target.resolveBel(design);
        if (targetSite == null || targetBel == null) {
            return "controlled FF clone placement target cannot be resolved: "
                + target.site
                + "/"
                + target.bel;
        }
        if (!isFabricSliceSite(targetSite)) {
            return "controlled FF clone target is not a fabric SLICE site: " + target.site;
        }
        if (!targetBel.isFF()) {
            return "controlled FF clone target BEL is not a flip-flop BEL: " + target.bel;
        }
        if (!target.isUsableFor(design, actionParams.onlyUseEmptySites)) {
            return "controlled FF clone target BEL/site is not available: "
                + target.site
                + "/"
                + target.bel;
        }
        Map<SiteTypeEnum, Set<String>> compatiblePlacements =
            compatiblePlacementsForPhysicalFamily(design, sourceCell);
        Set<String> compatibleBels = compatiblePlacements.get(targetSite.getSiteTypeEnum());
        if (compatibleBels == null || !compatibleBels.contains(target.bel)) {
            return "controlled FF clone target site/BEL is not compatible with source primitive";
        }
        String targetRegion = siteClockRegion(targetSite);
        String sinkRegion = dominantClockRegion(
            replicaSinkPins,
            recoveredOriginalSinks.sinkSiteEvidence
        );
        if (!sinkRegion.isEmpty() && !targetRegion.equals(sinkRegion)) {
            return "controlled FF clone target clock region does not match replica sink cluster";
        }
        return null;
    }

    private static String controlledFfBoundaryPreconditionError(
        Design design,
        Cell sourceCell,
        Net sourceNet
    ) {
        return controlledFfBoundaryPreconditionError(design, sourceCell, sourceNet, null);
    }

    private static String controlledFfBoundaryPreconditionError(
        Design design,
        Cell sourceCell,
        Net sourceNet,
        PlacementTarget target
    ) {
        for (String pinName : controlledFfBoundaryPins(sourceCell)) {
            BoundaryNetEvidence evidence = boundaryNetEvidence(
                design,
                sourceCell,
                pinName,
                target,
                1.0
            );
            String netName = evidence.netName;
            if (netName.isEmpty()) {
                return "controlled FF clone boundary net evidence is unavailable for "
                    + sourceCell.getName()
                    + "/"
                    + pinName;
            }
            if (!evidence.resolvedNet) {
                return "controlled FF clone boundary net cannot be resolved: " + netName;
            }
            if (evidence.fixedRoute) {
                return "controlled FF clone boundary net has fixed routing: " + netName;
            }
            if (pinName.equals("D")) {
                if (evidence.staticNet || evidence.staticLikeNet) {
                    return "controlled FF clone D boundary net is static/static-like: "
                        + netName;
                }
                if (!evidence.hasPhysicalSource && !evidence.hasPhysicalSinks && !evidence.hasPips) {
                    return "controlled FF clone D boundary net appears site-local or unrouted with no physical source/sink/PIP evidence: "
                        + netName;
                }
                if (evidence.siteLocalOnly && !evidence.interSiteRouteEvidence) {
                    return "controlled FF clone D boundary net appears site-local or unrouted with no inter-site route evidence: "
                        + netName;
                }
                if (evidence.hasPips && (!evidence.hasPhysicalSource || !evidence.hasPhysicalSinks)) {
                    return "controlled FF clone D boundary net has route resources but lacks source/sink structure: "
                        + netName;
                }
                if (!evidence.hasPhysicalSource) {
                    return "controlled FF clone D boundary net lacks physical source evidence: "
                        + netName;
                }
                if (!evidence.hasPhysicalSinks) {
                    return "controlled FF clone D boundary net lacks physical sink evidence: "
                        + netName;
                }
                if (!evidence.safeVivadoRepair) {
                    return "controlled FF clone D boundary net is unsafe for targeted repair: "
                        + netName;
                }
            } else if (pinName.equals("C")) {
                if (!evidence.clockNet && !evidence.clockLikeNet) {
                    return "controlled FF clone clock boundary net is not clock-like: " + netName;
                }
            }
        }
        if (sourceNet == null || unsafeReplicationSourceNet(sourceNet)) {
            return "controlled FF clone source Q net is unsafe";
        }
        return null;
    }

    private static ControlledFfPlanAssessment controlledFfPlanAssessment(
        Design design,
        Cell sourceCell,
        Net sourceNet,
        ReplicationActionParams actionParams,
        RecoveredSinkSet recoveredOriginalSinks,
        SinkPartitionPlan partition,
        PlacementTarget target
    ) {
        Map<String, Object> components = controlledFfBoundaryCostComponents(
            design,
            sourceCell,
            recoveredOriginalSinks,
            partition,
            target
        );
        String placementError = controlledFfPlacementTargetError(
            design,
            sourceCell,
            target,
            actionParams,
            recoveredOriginalSinks,
            partition
        );
        if (placementError != null) {
            components.put("controlled_clone_precondition", "failed");
            components.put("boundary_proof_status", "not_evaluated");
            components.put("ff_driver_planner_decision", "lone_ff_clone_physically_invalid");
            return ControlledFfPlanAssessment.rejected(
                controlledFfPlanRejectionReason(placementError),
                placementError,
                components
            );
        }
        String boundaryError = controlledFfBoundaryPreconditionError(
            design,
            sourceCell,
            sourceNet,
            target
        );
        if (boundaryError != null) {
            if (controlledFfSpeculativeLocalDAllowed(components, boundaryError)) {
                components.put("controlled_clone_precondition", "speculative");
                components.put("boundary_proof_status", "classified_site_local_try_then_prove");
                components.put("ff_driver_planner_decision", "site_local_d_try_then_prove");
                components.put("pre_apply_admission", "site_local_d_try_then_prove");
                components.put("pre_apply_admission_status", "admitted_speculative");
                components.put("speculative_boundary_reason", boundaryError);
                return ControlledFfPlanAssessment.accepted(components);
            }
            components.put("controlled_clone_precondition", "failed");
            components.put("boundary_proof_status", "failed");
            components.put(
                "ff_driver_planner_decision",
                components.getOrDefault(
                    "data_source_planner_decision",
                    controlledFfDecisionFromReason(controlledFfPlanRejectionReason(boundaryError))
                )
            );
            return ControlledFfPlanAssessment.rejected(
                controlledFfPlanRejectionReason(boundaryError),
                boundaryError,
                components
            );
        }
        components.put("controlled_clone_precondition", "ok");
        components.put("boundary_proof_status", "proven");
        components.put("ff_driver_planner_decision", "controlled_lone_ff_clone_allowed");
        components.put("pre_apply_admission", "controlled_lone_ff_clone_allowed");
        components.put("pre_apply_admission_status", "proven");
        return ControlledFfPlanAssessment.accepted(components);
    }

    private static ControlledFfPlanAssessment controlledFfPlanAssessment(
        Design design,
        Cell sourceCell,
        Net sourceNet,
        ReplicationActionParams actionParams,
        RecoveredSinkSet recoveredOriginalSinks,
        SinkPartitionPlan partition,
        List<PlacementTarget> targets
    ) {
        if (targets == null || targets.isEmpty()) {
            return ControlledFfPlanAssessment.rejected(
                "empty_ff_placement_target_unavailable",
                "controlled FF clone requires at least one planned placement target",
                Map.of(
                    "controlled_clone_precondition",
                    "failed",
                    "ff_driver_planner_decision",
                    "lone_ff_clone_physically_invalid"
                )
            );
        }
        if (targets.size() != partition.replicaGroupPinSets.size()) {
            return ControlledFfPlanAssessment.rejected(
                "controlled_ff_clone_precondition_failed",
                "controlled FF clone placement target count does not match replica sink groups",
                Map.of(
                    "controlled_clone_precondition",
                    "failed",
                    "ff_driver_planner_decision",
                    "lone_ff_clone_physically_invalid"
                )
            );
        }
        List<Map<String, Object>> perReplica = new ArrayList<>();
        Map<String, Object> merged = new LinkedHashMap<>();
        double maxDataCost = 0.0;
        double maxControlCost = 0.0;
        for (int index = 0; index < targets.size(); index++) {
            SinkPartitionPlan singleReplicaPartition = partition.singleReplicaView(index);
            ControlledFfPlanAssessment assessment = controlledFfPlanAssessment(
                design,
                sourceCell,
                sourceNet,
                actionParams,
                recoveredOriginalSinks,
                singleReplicaPartition,
                targets.get(index)
            );
            Map<String, Object> item = new LinkedHashMap<>();
            item.put("replica_id", "replica_" + index);
            item.put("target_site", targets.get(index).site);
            item.put("target_bel", targets.get(index).bel);
            item.put("accepted", assessment.accepted);
            item.put("rejection_reason", assessment.rejectionReason);
            item.put("message", assessment.message);
            item.put("data_boundary_route_cost",
                numericComponent(assessment.components, "data_boundary_route_cost"));
            item.put("control_boundary_route_cost",
                numericComponent(assessment.components, "control_boundary_route_cost"));
            perReplica.add(item);
            if (!assessment.accepted) {
                Map<String, Object> rejected = new LinkedHashMap<>(assessment.components);
                rejected.put("replica_index", index);
                rejected.put("replica_boundary_assessments", perReplica);
                return ControlledFfPlanAssessment.rejected(
                    assessment.rejectionReason,
                    "replica_" + index + ": " + assessment.message,
                    rejected
                );
            }
            if (merged.isEmpty()) {
                merged.putAll(assessment.components);
            }
            maxDataCost = Math.max(
                maxDataCost,
                numericComponent(assessment.components, "data_boundary_route_cost")
            );
            maxControlCost = Math.max(
                maxControlCost,
                numericComponent(assessment.components, "control_boundary_route_cost")
            );
        }
        merged.put("selected_replica_count", targets.size());
        merged.put("replica_group_count", partition.replicaGroupPinSets.size());
        merged.put("replica_boundary_assessments", perReplica);
        merged.put("data_boundary_route_cost", roundedScore(maxDataCost));
        merged.put("control_boundary_route_cost", roundedScore(maxControlCost));
        double totalBoundaryRouteCost = (maxDataCost + maxControlCost) * targets.size();
        merged.put(
            "total_boundary_route_cost",
            roundedScore(totalBoundaryRouteCost)
        );
        merged.put(
            "raw_total_boundary_route_cost",
            roundedMetric(totalBoundaryRouteCost)
        );
        merged.put(
            "average_boundary_route_cost_per_replica",
            roundedScore((maxDataCost + maxControlCost) / 2.0)
        );
        merged.put("controlled_clone_precondition", "ok");
        merged.put("boundary_proof_status", "proven");
        String acceptedDecision = targets.size() > 1
            ? "controlled_multi_ff_clone_allowed"
            : "controlled_lone_ff_clone_allowed";
        merged.put("ff_driver_planner_decision", acceptedDecision);
        merged.put("pre_apply_admission", acceptedDecision);
        merged.put("pre_apply_admission_status", "proven");
        return ControlledFfPlanAssessment.accepted(merged);
    }

    private static String controlledFfPhysicalBenefitRejectionReason(
        FfCandidateScore score
    ) {
        if (score == null || score.components == null) {
            return null;
        }
        Map<String, Object> components = score.components;
        boolean largeFanout = "bounded_full_partition_proof".equals(
            String.valueOf(components.getOrDefault("large_fanout_mode", ""))
        );
        if (!largeFanout) {
            return null;
        }
        double totalSinks = Math.max(
            1.0,
            numericComponent(components, "large_fanout_full_sink_count")
        );
        double movedSinks = numericComponent(components, "large_fanout_moved_sink_count");
        double movedFraction = movedSinks / totalSinks;
        double routeReduction = numericComponent(components, "predicted_route_span_reduction");
        double fullScore = numericComponent(components, "full_topology_score");
        double criticalSinkBenefit = numericComponent(
            components,
            "critical_sink_driver_distance_reduction"
        );
        boolean criticalSinkMoved = Boolean.TRUE.equals(
            components.get("critical_sink_moved_to_replica")
        );
        double replicaCount = Math.max(
            1.0,
            numericComponent(components, "selected_replica_count")
        );
        double marginalRouteReduction = routeReduction / replicaCount;
        double averageBoundaryCost = numericComponent(
            components,
            "average_boundary_route_cost_per_replica"
        );
        double boundaryCost = numericComponent(components, "total_boundary_route_cost");
        if (boundaryCost <= 0.0) {
            boundaryCost =
                numericComponent(components, "data_boundary_route_cost")
                    + numericComponent(components, "control_boundary_route_cost");
        }
        if (!criticalSinkMoved) {
            components.put(
                "ff_driver_planner_decision",
                "critical_sink_not_moved_for_large_fanout"
            );
            components.put("pre_apply_admission", "rejected_physical_cost");
            components.put("pre_apply_admission_status", "rejected");
            components.put("physical_benefit_rejection_reason",
                "critical_sink_not_moved_for_large_fanout");
            return "critical_sink_not_moved_for_large_fanout";
        }
        if (criticalSinkBenefit <= 0.0 && routeReduction < averageBoundaryCost) {
            components.put(
                "ff_driver_planner_decision",
                "critical_sink_replica_not_closer"
            );
            components.put("pre_apply_admission", "rejected_physical_cost");
            components.put("pre_apply_admission_status", "rejected");
            components.put("physical_benefit_rejection_reason",
                "critical_sink_replica_not_closer");
            return "critical_sink_replica_not_closer";
        }
        if (replicaCount > 1.0 && marginalRouteReduction < averageBoundaryCost / replicaCount) {
            components.put(
                "ff_driver_planner_decision",
                "clone_count_overhead_too_high"
            );
            components.put("pre_apply_admission", "rejected_physical_cost");
            components.put("pre_apply_admission_status", "rejected");
            components.put("physical_benefit_rejection_reason",
                "clone_count_overhead_too_high");
            return "clone_count_overhead_too_high";
        }
        if (routeReduction < averageBoundaryCost * movedFraction) {
            components.put(
                "ff_driver_planner_decision",
                "large_fanout_boundary_cost_dominates_q_savings"
            );
            components.put("pre_apply_admission", "rejected_physical_cost");
            components.put("pre_apply_admission_status", "rejected");
            components.put("physical_benefit_rejection_reason",
                "large_fanout_boundary_cost_dominates_q_savings");
            return "large_fanout_boundary_cost_dominates_q_savings";
        }
        if (
            movedFraction <= 0.05
                && routeReduction < 0.02
                && fullScore < 0.08
                && boundaryCost >= 1.25
        ) {
            components.put(
                "ff_driver_planner_decision",
                "large_fanout_boundary_cost_dominates_q_savings"
            );
            components.put("pre_apply_admission", "rejected_physical_cost");
            components.put("pre_apply_admission_status", "rejected");
            components.put("physical_benefit_rejection_reason",
                "large_fanout_boundary_cost_dominates_q_savings");
            return "large_fanout_boundary_cost_dominates_q_savings";
        }
        return null;
    }

    private static String controlledFfPhysicalBenefitRejectionMessage(
        String reason,
        FfCandidateScore score
    ) {
        if ("critical_sink_not_moved_for_large_fanout".equals(reason)) {
            Map<String, Object> components = score.components;
            return "large fanout FF clone does not move the timing-critical sink "
                + "and this planner has no load-only proof for the selected split: critical_sink="
                + components.getOrDefault("critical_sink_pin", "")
                + " moved="
                + components.getOrDefault("large_fanout_moved_sink_count", "")
                + " total="
                + components.getOrDefault("large_fanout_full_sink_count", "")
                + " route_reduction="
                + components.getOrDefault("predicted_route_span_reduction", "")
                + " full_topology_score="
                + components.getOrDefault("full_topology_score", "");
        }
        if ("critical_sink_replica_not_closer".equals(reason)) {
            Map<String, Object> components = score.components;
            return "large fanout FF clone moves the critical sink but the planned replica "
                + "does not reduce critical sink driver distance enough to justify boundary cost: critical_sink="
                + components.getOrDefault("critical_sink_pin", "")
                + " critical_sink_driver_distance_reduction="
                + components.getOrDefault("critical_sink_driver_distance_reduction", "")
                + " route_reduction="
                + components.getOrDefault("predicted_route_span_reduction", "")
                + " average_boundary_cost="
                + components.getOrDefault("average_boundary_route_cost_per_replica", "");
        }
        if ("clone_count_overhead_too_high".equals(reason)) {
            Map<String, Object> components = score.components;
            return "large fanout FF clone adds more replica boundary overhead than marginal Q-side benefit: replicas="
                + components.getOrDefault("selected_replica_count", "")
                + " marginal_route_reduction_per_replica="
                + components.getOrDefault("marginal_route_reduction_per_replica", "")
                + " average_boundary_cost="
                + components.getOrDefault("average_boundary_route_cost_per_replica", "")
                + " raw_total_boundary_cost="
                + components.getOrDefault("raw_total_boundary_route_cost", "");
        }
        if ("large_fanout_boundary_cost_dominates_q_savings".equals(reason)) {
            Map<String, Object> components = score.components;
            return "large fanout FF clone moves too small a bounded sink group "
                + "to offset D/control boundary route cost: moved="
                + components.getOrDefault("large_fanout_moved_sink_count", "")
                + " total="
                + components.getOrDefault("large_fanout_full_sink_count", "")
                + " route_reduction="
                + components.getOrDefault("predicted_route_span_reduction", "")
                + " data_boundary_cost="
                + components.getOrDefault("data_boundary_route_cost", "")
                + " control_boundary_cost="
                + components.getOrDefault("control_boundary_route_cost", "")
                + " full_topology_score="
                + components.getOrDefault("full_topology_score", "");
        }
        return reason;
    }

    private static String controlledFfDecisionFromReason(String reason) {
        if (reason == null || reason.isEmpty()) {
            return "lone_ff_clone_evidence_gap";
        }
        if (reason.equals("large_fanout_boundary_cost_dominates_q_savings")) {
            return "large_fanout_boundary_cost_dominates_q_savings";
        }
        if (reason.equals("critical_sink_not_moved_for_large_fanout")) {
            return "critical_sink_not_moved_for_large_fanout";
        }
        if (reason.equals("critical_sink_replica_not_closer")) {
            return "critical_sink_replica_not_closer";
        }
        if (reason.equals("clone_count_overhead_too_high")) {
            return "clone_count_overhead_too_high";
        }
        if (reason.equals("pre_apply_state_or_fsm_source")) {
            return "state_or_fsm_driver";
        }
        if (reason.equals("pre_apply_valid_protocol_source")) {
            return "valid_ready_protocol_driver";
        }
        if (reason.equals("pre_apply_control_enable_source")) {
            return "enable_or_control_driver";
        }
        if (reason.equals("pre_apply_reset_or_clock_like_source")) {
            return "reset_or_clock_like_driver";
        }
        if (reason.equals("pre_apply_unknown_control_risk")) {
            return "unknown_control_risk";
        }
        if (reason.equals("unsafe_replication_source_net")) {
            return "control_or_valid_source_out_of_scope";
        }
        if (reason.equals("unrecoverable_source_net_sinks")) {
            return "sink_ownership_unproven";
        }
        if (reason.equals("unsupported_replication_driver")) {
            return "non_ff_or_arithmetic_dominated_out_of_scope";
        }
        if (reason.equals("ff_candidate_sink_count_exceeds_cap")) {
            return "bounded_search_cap_exceeded";
        }
        if (reason.equals("large_fanout_sink_proof_exceeds_runtime_cap")) {
            return "large_fanout_sink_proof_exceeds_runtime_cap";
        }
        if (reason.equals("large_fanout_no_beneficial_partition")) {
            return "large_fanout_no_beneficial_partition";
        }
        if (reason.equals("site_local_or_unrouted_d_boundary")
            || reason.equals("unsafe_ff_data_boundary")
            || reason.equals("fixed_ff_boundary_route")) {
            return "lone_ff_clone_physically_invalid";
        }
        if (reason.equals("incompatible_ff_clock_boundary")
            || reason.equals("missing_ff_boundary_net_evidence")
            || reason.equals("unresolved_ff_boundary_net")
            || reason.equals("unproven_d_boundary_physical_evidence")) {
            return "lone_ff_clone_evidence_gap";
        }
        return "lone_ff_clone_evidence_gap";
    }

    private static String controlledFfPlanRejectionReason(String message) {
        if (message == null || message.isEmpty()) {
            return "controlled_ff_clone_precondition_failed";
        }
        if (message.startsWith("controlled FF clone D boundary net lacks physical source/sink evidence")
            || message.startsWith("controlled FF clone D boundary net lacks physical source evidence")
            || message.startsWith("controlled FF clone D boundary net lacks physical sink evidence")
            || message.startsWith("controlled FF clone D boundary net has route resources but lacks source/sink structure")) {
            return "unproven_d_boundary_physical_evidence";
        }
        if (message.startsWith("controlled FF clone D boundary net appears site-local or unrouted")) {
            return "site_local_or_unrouted_d_boundary";
        }
        if (message.startsWith("controlled FF clone D boundary net is static")) {
            return "unsafe_ff_data_boundary";
        }
        if (message.startsWith("controlled FF clone D boundary net is unsafe")) {
            return "unsafe_ff_data_boundary";
        }
        if (message.startsWith("controlled FF clone clock boundary net is not clock-like")) {
            return "incompatible_ff_clock_boundary";
        }
        if (message.startsWith("controlled FF clone boundary net has fixed routing")) {
            return "fixed_ff_boundary_route";
        }
        if (message.startsWith("controlled FF clone boundary net evidence is unavailable")) {
            return "missing_ff_boundary_net_evidence";
        }
        if (message.startsWith("controlled FF clone boundary net cannot be resolved")) {
            return "unresolved_ff_boundary_net";
        }
        if (message.startsWith("controlled FF clone target")) {
            return "controlled_ff_placement_target_rejected";
        }
        if (message.startsWith("controlled FF clone placement target")) {
            return "controlled_ff_placement_target_rejected";
        }
        if (message.startsWith("controlled FF clone source Q net is unsafe")) {
            return "unsafe_replication_source_net";
        }
        return "controlled_ff_clone_precondition_failed";
    }

    private static Map<String, Object> largeFanoutEvidence(
        RecoveredSinkSet recovered,
        String criticalSinkPin,
        ReplicationActionParams actionParams
    ) {
        Map<String, Object> evidence = new LinkedHashMap<>();
        int sinkCount = recovered == null ? 0 : recovered.logicalPins.size();
        evidence.put("large_fanout_mode", "bounded_sample_and_cluster");
        evidence.put("full_sink_count", sinkCount);
        evidence.put("max_candidate_sinks", actionParams.maxCandidateSinks);
        evidence.put("max_sink_groups", actionParams.maxSinkGroups);
        evidence.put("full_sink_proof_cap", largeFanoutFullSinkProofCap(actionParams));
        evidence.put("large_fanout_cluster_policy", actionParams.clusterPolicy);
        if (recovered == null || recovered.logicalPins.isEmpty()) {
            evidence.put("large_fanout_outcome", "large_fanout_no_beneficial_partition");
            evidence.put("ff_driver_planner_decision", "large_fanout_no_beneficial_partition");
            return evidence;
        }
        List<SinkPartitionPlan> partitions = SinkPartitionPlan.ffCandidatePartitions(
            recovered,
            criticalSinkPin,
            actionParams.clusterPolicy,
            Math.min(
                Math.max(1, actionParams.maxReplicas),
                Math.max(1, actionParams.maxSinkGroups - 1)
            ),
            Math.min(
                Math.max(1, actionParams.maxSinkGroups),
                Math.max(1, actionParams.maxCandidateObjects)
            ),
            null
        );
        SinkPartitionPlan partition = partitions.isEmpty()
            ? SinkPartitionPlan.timingRegionBalanced(
                recovered,
                criticalSinkPin,
                actionParams.clusterPolicy
            )
            : partitions.get(0);
        int movedSinkCount = partition.replicaGroupPins.size();
        evidence.put("sampled_partition_count", 1);
        evidence.put("sampled_original_group_sink_count", partition.originalGroupPins.size());
        evidence.put("sampled_replica_group_sink_count", movedSinkCount);
        evidence.put("sampled_replica_sink_sample", sampleStrings(partition.replicaGroupPins, 8));
        evidence.put(
            "sampled_replica_clock_region",
            dominantClockRegion(partition.replicaGroupPins, recovered.sinkSiteEvidence)
        );
        List<Integer> boundedReplicaCounts = new ArrayList<>();
        for (SinkPartitionPlan candidate : partitions) {
            if (
                !candidate.originalGroupPins.isEmpty()
                    && !candidate.replicaGroupPins.isEmpty()
                    && candidate.maxReplicaGroupSize() <= actionParams.maxCandidateSinks
            ) {
                boundedReplicaCounts.add(candidate.replicaGroupPins.size());
            }
        }
        evidence.put("bounded_partition_count", boundedReplicaCounts.size());
        evidence.put("bounded_replica_sink_counts", boundedReplicaCounts);
        boolean fullProofWithinCap = sinkCount <= largeFanoutFullSinkProofCap(actionParams);
        boolean boundedPartitionFound = !boundedReplicaCounts.isEmpty() && fullProofWithinCap;
        evidence.put(
            "large_fanout_outcome",
            boundedPartitionFound
                ? "large_fanout_cluster_partition_found"
                : (
                    fullProofWithinCap
                        ? "large_fanout_no_beneficial_partition"
                        : "large_fanout_sink_proof_exceeds_runtime_cap"
                )
        );
        evidence.put(
            "ff_driver_planner_decision",
            boundedPartitionFound
                ? "large_fanout_cluster_partition_found"
                : (
                    fullProofWithinCap
                        ? "large_fanout_no_beneficial_partition"
                        : "large_fanout_sink_proof_exceeds_runtime_cap"
                )
        );
        evidence.put(
            "large_fanout_rejection_detail",
            boundedPartitionFound
                ? "bounded moved-sink cluster exists and full exact sink partition is within the bounded full-sink proof cap"
                : (
                    fullProofWithinCap
                        ? "no bounded timing/region partition survived the large-fanout analysis"
                        : "full exact sink partition exceeds bounded large-fanout proof cap"
                )
        );
        return evidence;
    }

    private static int largeFanoutFullSinkProofCap(ReplicationActionParams actionParams) {
        int maxCandidateSinks = Math.max(1, actionParams.maxCandidateSinks);
        int maxSinkGroups = Math.max(2, actionParams.maxSinkGroups);
        return maxCandidateSinks * maxSinkGroups;
    }

    private static Map<String, Object> controlledFfBoundaryCostComponents(
        Design design,
        Cell sourceCell,
        RecoveredSinkSet recovered,
        SinkPartitionPlan partition,
        PlacementTarget target
    ) {
        Map<String, Object> components = new LinkedHashMap<>();
        double span = Math.max(1.0, sinkBoundingSpan(recovered.sinkSiteEvidence.values()));
        Map<String, BoundaryNetEvidence> pinEvidenceByPin =
            controlledFfBoundaryEvidenceByPin(
                design,
                sourceCell,
                target,
                span
            );
        BoundaryNetEvidence dataEvidence = pinEvidenceByPin.getOrDefault(
            "D",
            BoundaryNetEvidence.unavailable("D", "missing_data_boundary_pin_evidence")
        );
        Net dataNet = boundaryNetForFfPin(design, sourceCell, "D");
        Map<String, Object> dataSourceEvidence =
            dataSourceTopologyEvidence(design, sourceCell, dataNet, dataEvidence);
        BoundaryNetCost dataCost = dataEvidence.cost();
        BoundaryNetCost controlCost = controlBoundaryNetCost(pinEvidenceByPin);
        components.put("data_boundary_route_cost", roundedScore(dataCost.cost));
        components.put("control_boundary_route_cost", roundedScore(controlCost.cost));
        components.put("data_boundary_net", dataCost.netName);
        components.put("data_boundary_classification", dataEvidence.classification);
        components.put("data_boundary_failure_reason", dataEvidence.failureReason);
        components.put("data_boundary_pip_count", dataEvidence.pipCount);
        components.put("data_boundary_physical_sink_count", dataEvidence.physicalSinkCount);
        components.put("data_boundary_has_physical_source", dataEvidence.hasPhysicalSource);
        components.put("data_boundary_inter_site_route_evidence", dataEvidence.interSiteRouteEvidence);
        components.put("data_boundary_site_local_only", dataEvidence.siteLocalOnly);
        components.put("data_boundary_distance_to_target", roundedScore(dataEvidence.distanceToTarget));
        components.put("data_source_classification", dataSourceEvidence.get("classification"));
        components.put("data_source_planner_decision", dataSourceEvidence.get("planner_decision"));
        components.put("data_source_topology_evidence", dataSourceEvidence);
        components.put(
            "boundary_pin_evidence",
            controlledFfBoundaryEvidence(pinEvidenceByPin, dataSourceEvidence)
        );
        components.put("control_boundary_net_count", controlCost.netCount);
        components.put("target_site", target == null ? null : target.site);
        components.put("target_bel", target == null ? null : target.bel);
        components.put("replica_sink_count", partition == null ? 0 : partition.replicaGroupPins.size());
        components.put("original_sink_count", partition == null ? 0 : partition.originalGroupPins.size());
        return components;
    }

    private static Map<String, BoundaryNetEvidence> controlledFfBoundaryEvidenceByPin(
        Design design,
        Cell sourceCell,
        PlacementTarget target,
        double span
    ) {
        Map<String, BoundaryNetEvidence> evidence = new LinkedHashMap<>();
        for (String pinName : controlledFfBoundaryPins(sourceCell)) {
            evidence.put(
                pinName,
                boundaryNetEvidence(
                    design,
                    sourceCell,
                    pinName,
                    target,
                    span
                )
            );
        }
        return evidence;
    }

    private static BoundaryNetCost controlBoundaryNetCost(
        Map<String, BoundaryNetEvidence> pinEvidenceByPin
    ) {
        double total = 0.0;
        int count = 0;
        for (Map.Entry<String, BoundaryNetEvidence> entry : pinEvidenceByPin.entrySet()) {
            if ("D".equals(entry.getKey())) {
                continue;
            }
            BoundaryNetEvidence evidence = entry.getValue();
            if (evidence == null) {
                continue;
            }
            BoundaryNetCost cost = evidence.cost();
            if (cost.hasPhysicalEvidence) {
                total += cost.cost;
                count++;
            }
        }
        if (count == 0) {
            return new BoundaryNetCost("", 0.0, true, 0);
        }
        return new BoundaryNetCost("", bounded(total / (double) count), true, count);
    }

    private static List<Map<String, Object>> controlledFfBoundaryEvidence(
        Map<String, BoundaryNetEvidence> pinEvidenceByPin,
        Map<String, Object> dataSourceEvidence
    ) {
        List<Map<String, Object>> evidence = new ArrayList<>();
        for (Map.Entry<String, BoundaryNetEvidence> entry : pinEvidenceByPin.entrySet()) {
            BoundaryNetEvidence pinEvidence = entry.getValue();
            if (pinEvidence == null) {
                continue;
            }
            Map<String, Object> item = pinEvidence.toMap();
            if ("D".equals(entry.getKey())) {
                item.put("data_source_topology_evidence", dataSourceEvidence);
            }
            evidence.add(item);
        }
        return evidence;
    }

    private static BoundaryNetEvidence boundaryNetEvidence(
        Design design,
        Cell sourceCell,
        String pinName,
        PlacementTarget target,
        double span
    ) {
        if (design == null || sourceCell == null || target == null || pinName == null) {
            return BoundaryNetEvidence.unavailable(pinName, "missing_source_or_target_context");
        }
        PinNetEvidence pinEvidence = pinNetEvidence(design, sourceCell.getName(), pinName);
        Net net = boundaryNetForFfPin(design, sourceCell, pinName);
        String netName = net == null ? pinEvidence.certificateNetName() : net.getName();
        if (net == null) {
            return BoundaryNetEvidence.unresolved(
                pinName,
                pinEvidence,
                netName,
                "boundary_net_not_resolved_in_design"
            );
        }
        SitePoint targetPoint = SitePoint.fromTarget(design, target);
        SitePoint sourcePoint = SitePoint.fromSitePin(net.getSource());
        double distance = targetPoint.hasValue() && sourcePoint.hasValue()
            ? sourcePoint.distanceTo(targetPoint)
            : 0.0;
        Cell driverCell = physicalDriverCellForNet(design, net);
        return BoundaryNetEvidence.fromNet(
            design,
            sourceCell,
            pinName,
            pinEvidence,
            net,
            target,
            distance,
            targetPoint.hasValue() && sourcePoint.hasValue()
                ? bounded(distance / Math.max(1.0, span))
                : 1.0,
            driverCell
        );
    }

    private static Cell physicalDriverCellForNet(Design design, Net net) {
        if (design == null || net == null || net.getSource() == null || net.getSource().getSiteInst() == null) {
            return null;
        }
        SiteInst sourceSite = net.getSource().getSiteInst();
        for (Cell cell : safeSiteCells(sourceSite)) {
            if (cell == null || cell.getSiteInst() == null || !cell.getSiteInst().equals(sourceSite)) {
                continue;
            }
            for (String pinName : possibleOutputDriverLogicalPins(cell)) {
                if (!net.getName().equals(connectedNetNameStrict(design, cell.getName(), pinName))) {
                    continue;
                }
                SitePinInst pin = safeSitePinFromLogicalPin(cell, pinName);
                if (pin == null) {
                    pin = sitePinFromPhysicalMapping(cell, pinName);
                }
                if (pin == null || pin.isOutPin()) {
                    return cell;
                }
            }
        }
        return null;
    }

    private static List<String> possibleDriverLogicalPins(Cell cell) {
        List<String> pins = new ArrayList<>(List.of(
            "Q",
            "O",
            "O5",
            "O6",
            "CO[0]",
            "CO[1]",
            "CO[2]",
            "CO[3]",
            "CO[4]",
            "CO[5]",
            "CO[6]",
            "CO[7]",
            "DOADO[0]",
            "DOADO[1]",
            "DOBDO[0]",
            "DOBDO[1]"
        ));
        if (cell != null) {
            try {
                pins.addAll(cell.getPinMappingsP2L().values());
            } catch (RuntimeException ignored) {
                // Keep common driver pins.
            }
            try {
                pins.addAll(cell.getPinMappingsL2P().keySet());
            } catch (RuntimeException ignored) {
                // Keep common driver pins.
            }
        }
        return uniqueStrings(pins);
    }

    private static List<String> possibleOutputDriverLogicalPins(Cell cell) {
        List<String> pins = new ArrayList<>();
        for (String pinName : possibleDriverLogicalPins(cell)) {
            if (pinLooksLikeOutputDriver(pinName)) {
                pins.add(pinName);
            }
        }
        return uniqueStrings(pins);
    }

    private static boolean pinLooksLikeOutputDriver(String pinName) {
        if (pinName == null || pinName.isEmpty()) {
            return false;
        }
        String upper = pinName.toUpperCase(Locale.ROOT);
        return upper.equals("Q")
            || upper.equals("O")
            || upper.equals("O5")
            || upper.equals("O6")
            || upper.startsWith("CO[")
            || upper.startsWith("O[")
            || upper.startsWith("DOADO[")
            || upper.startsWith("DOBDO[");
    }

    private static Map<String, Object> dataSourceTopologyEvidence(
        Design design,
        Cell sourceCell,
        Net dataNet,
        BoundaryNetEvidence boundaryEvidence
    ) {
        Map<String, Object> evidence = new LinkedHashMap<>();
        String dWire = firstNonEmpty(
            boundaryEvidence.sourceLogicalSiteWire,
            boundaryEvidence.sourcePhysicalSiteWire
        );
        SiteInst siteInst = sourceCell == null ? null : sourceCell.getSiteInst();
        List<Cell> logicalDrivers = logicalDriverCellsForNet(
            design,
            dataNet,
            sourceCell,
            boundaryEvidence
        );
        List<Map<String, Object>> belPinEvidence = siteWireBelPinEvidence(siteInst, dWire);
        List<Map<String, Object>> sitePipEvidence = siteLocalPipEvidence(siteInst, dWire);
        String classification = classifyDataSource(
            sourceCell,
            dataNet,
            boundaryEvidence,
            logicalDrivers,
            belPinEvidence,
            sitePipEvidence,
            dWire
        );
        evidence.put("classification", classification);
        evidence.put(
            "planner_decision",
            plannerDecisionForDataSource(classification, boundaryEvidence)
        );
        evidence.put("original_ff_cell", sourceCell == null ? "" : sourceCell.getName());
        evidence.put("original_ff_site", sourceCell == null ? "" : sourceCell.getSiteName());
        evidence.put("original_ff_bel", sourceCell == null ? "" : sourceCell.getBELName());
        evidence.put("d_pin_logical_net", dataNet == null ? boundaryEvidence.netName : dataNet.getName());
        evidence.put("d_site_wire", safeString(dWire));
        evidence.put("pip_count", boundaryEvidence.pipCount);
        evidence.put("physical_source_pin_count", boundaryEvidence.hasPhysicalSource ? 1 : 0);
        evidence.put("physical_sink_pin_count", boundaryEvidence.physicalSinkCount);
        evidence.put("physical_driver_cell", boundaryEvidence.physicalDriverCell);
        evidence.put("physical_driver_site", boundaryEvidence.physicalDriverSite);
        evidence.put("physical_driver_bel", boundaryEvidence.physicalDriverBel);
        evidence.put("logical_driver_cells", logicalDrivers.stream().map(Cell::getName).toList());
        evidence.put(
            "logical_driver_types",
            logicalDrivers.stream().map(Cell::getType).toList()
        );
        evidence.put(
            "same_site_logical_driver",
            logicalDrivers.stream().anyMatch(driver -> sameSiteInst(driver, sourceCell))
        );
        evidence.put("site_wire_bel_pins", sampleMaps(belPinEvidence, 16));
        evidence.put("site_local_pips", sampleMaps(sitePipEvidence, 16));
        evidence.put(
            "appears_cloneable_small_source",
            classification.equals("local_lut_source")
                || classification.equals("local_mux_source")
        );
        evidence.put(
            "appears_hard_or_unextendable",
            classification.equals("carry_or_arithmetic_source")
                || classification.equals("hard_block_or_memory_source")
                || classification.equals("constant_or_static_source")
                || classification.equals("unknown_uncloneable_site_local_source")
        );
        return evidence;
    }

    private static List<Cell> logicalDriverCellsForNet(
        Design design,
        Net net,
        Cell sourceCell,
        BoundaryNetEvidence boundaryEvidence
    ) {
        if (design == null || net == null || net.getName() == null) {
            return List.of();
        }
        if (boundaryEvidence != null && !boundaryEvidence.physicalDriverCell.isEmpty()) {
            Cell physicalDriver = design.getCell(boundaryEvidence.physicalDriverCell);
            if (physicalDriver != null) {
                return List.of(physicalDriver);
            }
        }
        Set<SiteInst> sitesToInspect = new LinkedHashSet<>();
        if (sourceCell != null && sourceCell.getSiteInst() != null) {
            sitesToInspect.add(sourceCell.getSiteInst());
        }
        SitePinInst sourcePin = net.getSource();
        if (sourcePin != null && sourcePin.getSiteInst() != null) {
            sitesToInspect.add(sourcePin.getSiteInst());
        }
        if (sitesToInspect.isEmpty()) {
            return List.of();
        }
        List<Cell> drivers = new ArrayList<>();
        for (SiteInst siteInst : sitesToInspect) {
            Collection<Cell> siteCells;
            try {
                siteCells = siteInst.getCells();
            } catch (RuntimeException exc) {
                siteCells = List.of();
            }
            for (Cell candidate : siteCells) {
                if (candidate == null || candidate.getName() == null) {
                    continue;
                }
                for (String pinName : possibleOutputDriverLogicalPins(candidate)) {
                    String drivenNet = connectedNetNameStrict(design, candidate.getName(), pinName);
                    if (net.getName().equals(drivenNet) && !drivers.contains(candidate)) {
                        drivers.add(candidate);
                    }
                }
            }
        }
        return drivers;
    }

    private static boolean sameSiteInst(Cell left, Cell right) {
        return left != null
            && right != null
            && left.getSiteInst() != null
            && left.getSiteInst().equals(right.getSiteInst());
    }

    private static Collection<Cell> safeSiteCells(SiteInst siteInst) {
        if (siteInst == null) {
            return List.of();
        }
        try {
            Collection<Cell> cells = siteInst.getCells();
            return cells == null ? List.of() : cells;
        } catch (RuntimeException exc) {
            return List.of();
        }
    }

    private static List<Map<String, Object>> siteWireBelPinEvidence(
        SiteInst siteInst,
        String siteWireName
    ) {
        if (siteInst == null || siteWireName == null || siteWireName.isEmpty()) {
            return List.of();
        }
        BELPin[] pins;
        try {
            pins = siteInst.getSiteWirePins(siteWireName);
        } catch (RuntimeException exc) {
            pins = null;
        }
        if (pins == null || pins.length == 0) {
            try {
                pins = siteInst.getSite().getBELPins(siteWireName);
            } catch (RuntimeException exc) {
                pins = null;
            }
        }
        if (pins == null) {
            return List.of();
        }
        List<Map<String, Object>> evidence = new ArrayList<>();
        for (BELPin pin : pins) {
            evidence.add(belPinEvidence(siteInst, pin));
        }
        return evidence;
    }

    private static Map<String, Object> belPinEvidence(SiteInst siteInst, BELPin pin) {
        Map<String, Object> evidence = new LinkedHashMap<>();
        BEL bel = pin == null ? null : pin.getBEL();
        Cell occupied = siteInst == null || bel == null ? null : siteInst.getCell(bel);
        evidence.put("bel", bel == null ? "" : bel.getName());
        evidence.put("bel_pin", pin == null ? "" : pin.getName());
        evidence.put("site_wire", pin == null ? "" : safeString(pin.getSiteWireName()));
        evidence.put("direction", pin == null || pin.getDir() == null ? "" : String.valueOf(pin.getDir()));
        evidence.put("is_input", pin != null && pin.isInput());
        evidence.put("is_output", pin != null && pin.isOutput());
        evidence.put("connected_site_pin", pin == null ? "" : safeString(pin.getConnectedSitePinName()));
        evidence.put("occupied_cell", occupied == null ? "" : occupied.getName());
        evidence.put("occupied_cell_type", occupied == null ? "" : occupied.getType());
        evidence.put("occupied_cell_bel", occupied == null ? "" : occupied.getBELName());
        return evidence;
    }

    private static List<Map<String, Object>> siteLocalPipEvidence(
        SiteInst siteInst,
        String siteWireName
    ) {
        if (siteInst == null || siteWireName == null || siteWireName.isEmpty()) {
            return List.of();
        }
        Collection<SitePIP> sitePips;
        try {
            sitePips = siteInst.getUsedSitePIPs();
        } catch (RuntimeException exc) {
            sitePips = List.of();
        }
        List<Map<String, Object>> evidence = new ArrayList<>();
        for (SitePIP sitePip : sitePips) {
            BELPin input = sitePip == null ? null : sitePip.getInputPin();
            BELPin output = sitePip == null ? null : sitePip.getOutputPin();
            boolean touchesWire = sameSiteWire(siteWireName, input == null ? null : input.getSiteWireName())
                || sameSiteWire(siteWireName, output == null ? null : output.getSiteWireName());
            if (!touchesWire) {
                continue;
            }
            Map<String, Object> item = new LinkedHashMap<>();
            item.put("site_pip", sitePipName(siteInst, sitePip));
            item.put("bel", sitePip == null ? "" : sitePip.getBELName());
            item.put("input_pin", sitePip == null ? "" : sitePip.getInputPinName());
            item.put("output_pin", sitePip == null ? "" : sitePip.getOutputPinName());
            item.put("input_site_wire", input == null ? "" : safeString(input.getSiteWireName()));
            item.put("output_site_wire", output == null ? "" : safeString(output.getSiteWireName()));
            evidence.add(item);
        }
        return evidence;
    }

    private static String sitePipName(SiteInst siteInst, SitePIP sitePip) {
        if (sitePip == null || siteInst == null || siteInst.getSite() == null) {
            return "";
        }
        try {
            return sitePip.getName(siteInst.getSite());
        } catch (RuntimeException exc) {
            return sitePip.toString();
        }
    }

    private static String classifyDataSource(
        Cell sourceCell,
        Net dataNet,
        BoundaryNetEvidence boundaryEvidence,
        List<Cell> logicalDrivers,
        List<Map<String, Object>> belPinEvidence,
        List<Map<String, Object>> sitePipEvidence,
        String dWire
    ) {
        if (dataNet != null && (dataNet.isStaticNet() || staticLike(dataNet.getName()))) {
            return "constant_or_static_source";
        }
        if (boundaryEvidence.interSiteRouteEvidence) {
            return "ordinary_inter_site_net";
        }
        for (Cell driver : logicalDrivers) {
            String kind = primitiveSourceClass(driver == null ? null : driver.getType());
            if (!kind.isEmpty()) {
                if (sameSiteInst(driver, sourceCell)) {
                    return kind;
                }
                return boundaryEvidence.siteLocalOnly ? "rapidwright_evidence_gap" : "ordinary_inter_site_net";
            }
        }
        String combined = (
            safeString(dWire)
                + " "
                + jsonValue(belPinEvidence, false)
                + " "
                + jsonValue(sitePipEvidence, false)
        ).toUpperCase(Locale.ROOT);
        if (combined.contains("LUT")) {
            return "local_lut_source";
        }
        if (combined.contains("CARRY")) {
            return "carry_or_arithmetic_source";
        }
        if (combined.contains("RAM")
            || combined.contains("URAM")
            || combined.contains("BRAM")
            || combined.contains("DSP")) {
            return "hard_block_or_memory_source";
        }
        if (combined.contains("MUX") || combined.contains("FFMUX")) {
            return "local_mux_source";
        }
        if (boundaryEvidence.siteLocalOnly) {
            return boundaryEvidence.hasPhysicalSource || boundaryEvidence.hasPhysicalSinks
                ? "rapidwright_evidence_gap"
                : "unknown_uncloneable_site_local_source";
        }
        return "rapidwright_evidence_gap";
    }

    private static String primitiveSourceClass(String primitiveType) {
        if (primitiveType == null) {
            return "";
        }
        String type = primitiveType.toUpperCase(Locale.ROOT);
        if (type.matches("LUT[1-6]")) {
            return "local_lut_source";
        }
        if (type.contains("CARRY")) {
            return "carry_or_arithmetic_source";
        }
        if (type.contains("RAM")
            || type.contains("URAM")
            || type.contains("BRAM")
            || type.contains("DSP")) {
            return "hard_block_or_memory_source";
        }
        if (type.contains("MUX")) {
            return "local_mux_source";
        }
        return "";
    }

    private static String plannerDecisionForDataSource(
        String classification,
        BoundaryNetEvidence boundaryEvidence
    ) {
        if ("ordinary_inter_site_net".equals(classification)
            && boundaryEvidence.interSiteRouteEvidence) {
            return "controlled_lone_ff_clone_allowed";
        }
        if ("local_lut_source".equals(classification) || "local_mux_source".equals(classification)) {
            return "compound_ff_clone_required";
        }
        if ("rapidwright_evidence_gap".equals(classification)) {
            return "lone_ff_clone_evidence_gap";
        }
        return "lone_ff_clone_physically_invalid";
    }

    private static String firstNonEmpty(String left, String right) {
        if (left != null && !left.isEmpty()) {
            return left;
        }
        return right == null ? "" : right;
    }

    private static boolean controlledFfCloneFallbackAllowed(String precondition) {
        if (precondition == null || precondition.isEmpty()) {
            return false;
        }
        if (precondition.startsWith("controlled FF clone D boundary net lacks physical source/sink evidence")) {
            return true;
        }
        if (precondition.startsWith("controlled FF clone D boundary net lacks physical source evidence")
            || precondition.startsWith("controlled FF clone D boundary net lacks physical sink evidence")
            || precondition.startsWith("controlled FF clone D boundary net has route resources but lacks source/sink structure")) {
            return true;
        }
        return !(precondition.startsWith("controlled FF clone boundary net")
            || precondition.startsWith("controlled FF clone D boundary net")
            || precondition.startsWith("controlled FF clone clock boundary net"));
    }

    private static boolean controlledFfPlanFallbackBaselineAllowed(
        ControlledFfPlanAssessment assessment
    ) {
        if (assessment == null || assessment.accepted) {
            return false;
        }
        return assessment.rejectionReason.equals("unproven_d_boundary_physical_evidence");
    }

    private static boolean controlledFfSpeculativeLocalDAllowed(
        ReplicationApplyPlan plan,
        String boundaryError
    ) {
        if (plan == null) {
            return false;
        }
        return controlledFfSpeculativeLocalDAllowed(plan.plannerScoreComponents, boundaryError);
    }

    private static boolean controlledFfSpeculativeLocalDAllowed(
        Map<String, Object> components,
        String boundaryError
    ) {
        if (components == null || boundaryError == null || boundaryError.isEmpty()) {
            return false;
        }
        if (!controlledFfPlanRejectionReason(boundaryError).equals("site_local_or_unrouted_d_boundary")) {
            return false;
        }
        Object classification = components.get("data_source_classification");
        Object decision = components.get("data_source_planner_decision");
        return "local_lut_source".equals(classification)
            && "compound_ff_clone_required".equals(decision);
    }

    private static List<String> controlledFfBoundaryPins(Cell sourceCell) {
        List<String> pins = new ArrayList<>();
        pins.add("D");
        pins.add("C");
        pins.add("CE");
        String resetPin = resetPinForPrimitive(sourceCell == null ? null : sourceCell.getType());
        if (resetPin != null) {
            pins.add(resetPin);
        }
        return uniqueStrings(pins);
    }

    private static String controlledFfPinMappingProofError(Cell replicaCell, Cell sourceCell) {
        for (String pinName : controlledFfBoundaryPins(sourceCell)) {
            String physical = physicalPinMapping(replicaCell, pinName);
            String wire = safeSiteWireNameFromLogicalPin(replicaCell, pinName);
            if (physical == null || physical.isEmpty() || wire == null || wire.isEmpty()) {
                return "controlled FF replica logical-to-physical pin mapping is unavailable for "
                    + replicaCell.getName()
                    + "/"
                    + pinName;
            }
        }
        String qPhysical = physicalPinMapping(replicaCell, "Q");
        String qWire = safeSiteWireNameFromLogicalPin(replicaCell, "Q");
        if (qPhysical == null || qPhysical.isEmpty() || qWire == null || qWire.isEmpty()) {
            return "controlled FF replica logical-to-physical pin mapping is unavailable for "
                + replicaCell.getName()
                + "/Q";
        }
        return null;
    }

    private static String physicalPinMapping(Cell cell, String logicalPinName) {
        if (cell == null || logicalPinName == null || logicalPinName.isEmpty()) {
            return null;
        }
        try {
            return cell.getPhysicalPinMapping(logicalPinName);
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static String ffInitValue(Cell cell) {
        String init = cell == null ? null : cell.getPropertyValueString("INIT");
        if (init != null && !init.isEmpty()) {
            return init;
        }
        String primitiveType = cell == null ? null : cell.getType();
        if ("FDSE".equals(primitiveType) || "FDPE".equals(primitiveType)) {
            return "1'b1";
        }
        return "1'b0";
    }

    private static EDIFCell sourceEdifParentCell(Cell cell) {
        if (cell != null && cell.getEDIFCellInst() != null) {
            EDIFCell parent = cell.getEDIFCellInst().getParentCell();
            if (parent != null) {
                return parent;
            }
        }
        return cell == null ? null : cell.getParentCell();
    }

    private static String replicaQNetName(Design design, Cell sourceCell) {
        String localName = "controlled_q";
        if (sourceCell != null && sourceCell.getEDIFCellInst() != null) {
            localName = sourceCell.getEDIFCellInst().getName() + "_controlled_q";
        }
        String parentPrefix = "";
        if (
            sourceCell != null
                && sourceCell.getEDIFHierCellInst() != null
                && sourceCell.getEDIFHierCellInst().getParent() != null
        ) {
            parentPrefix = sourceCell
                .getEDIFHierCellInst()
                .getParent()
                .getFullHierarchicalInstName();
        }
        String baseName = parentPrefix == null || parentPrefix.isEmpty()
            ? localName
            : parentPrefix + "/" + localName;
        return uniqueNetName(design, baseName);
    }

    private static String uniqueCellName(Design design, String baseName) {
        String candidate = baseName;
        int suffix = 0;
        while (design.getCell(candidate) != null) {
            suffix++;
            candidate = baseName + "_" + suffix;
        }
        return candidate;
    }

    private static String uniqueNetName(Design design, String baseName) {
        String candidate = baseName;
        int suffix = 0;
        while (design.getNet(candidate) != null) {
            suffix++;
            candidate = baseName + "_" + suffix;
        }
        return candidate;
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }

    private static Net boundaryNetForFfPin(
        Design design,
        Cell sourceCell,
        String logicalPinName
    ) {
        if (design == null || sourceCell == null || logicalPinName == null) {
            return null;
        }
        PinNetEvidence evidence = pinNetEvidence(design, sourceCell.getName(), logicalPinName);
        for (String netName : List.of(
            safeString(evidence.physicalNetName),
            safeString(evidence.logicalNetName),
            safeString(evidence.certificateNetName())
        )) {
            if (netName.isEmpty()) {
                continue;
            }
            Net net = design.getNet(netName);
            if (net != null) {
                return net;
            }
            Net staticNet = staticNetForName(design, netName);
            if (staticNet != null) {
                return staticNet;
            }
        }
        return null;
    }

    private static void connectControlledFfBoundaryPin(
        Design design,
        Cell sourceCell,
        Cell replicaCell,
        String logicalPinName,
        Net boundaryNet
    ) {
        PinNetEvidence sourceEvidence = pinNetEvidence(
            design,
            sourceCell.getName(),
            logicalPinName
        );
        EDIFNet logicalNet = sourceEvidence.logicalNet;
        if (logicalNet == null) {
            throw new IllegalStateException(
                "source logical net is unavailable for " + sourceCell.getName() + "/" + logicalPinName
            );
        }
        EDIFCellInst replicaInst = replicaCell.getEDIFCellInst();
        EDIFPortInst replicaPort = replicaInst.getPortInst(logicalPinName);
        if (replicaPort == null) {
            logicalNet.createPortInst(logicalPinName, replicaInst);
        } else {
            EDIFNet replicaLogicalNet = replicaPort.getNet();
            if (replicaLogicalNet == null) {
                replicaLogicalNet = replicaPort.getInternalNet();
            }
            if (replicaLogicalNet == null) {
                logicalNet.addPortInst(replicaPort);
            } else if (
                replicaLogicalNet != logicalNet && !replicaLogicalNet.equals(logicalNet)
            ) {
                throw new IllegalStateException(
                    "replica pin is already connected to a different logical net: "
                        + replicaCell.getName()
                        + "/"
                        + logicalPinName
                );
            }
        }
        boundaryNet.connect(replicaCell, logicalPinName);
    }

    private static void connectControlledFfOutputPin(Cell replicaCell, Net replicaNet) {
        EDIFNet logicalNet = replicaNet.getLogicalNet();
        if (logicalNet == null && replicaNet.getLogicalHierNet() != null) {
            logicalNet = replicaNet.getLogicalHierNet().getNet();
        }
        if (logicalNet == null) {
            throw new IllegalStateException(
                "replica Q net has no logical net: " + replicaNet.getName()
            );
        }
        EDIFCellInst replicaInst = replicaCell.getEDIFCellInst();
        EDIFPortInst qPort = replicaInst.getPortInst("Q");
        if (qPort == null) {
            logicalNet.createPortInst("Q", replicaInst);
        } else {
            EDIFNet qLogicalNet = qPort.getNet();
            if (qLogicalNet == null) {
                qLogicalNet = qPort.getInternalNet();
            }
            if (qLogicalNet == null) {
                logicalNet.addPortInst(qPort);
            } else if (qLogicalNet != logicalNet && !qLogicalNet.equals(logicalNet)) {
                throw new IllegalStateException(
                    "replica Q pin is already connected to a different logical net"
                );
            }
        }
        String sitePinName = replicaCell.getCorrespondingSitePinName("Q");
        if (sitePinName == null || sitePinName.isEmpty()) {
            throw new IllegalStateException(
                "replica Q has no corresponding site pin: " + replicaCell.getName()
            );
        }
        SiteInst siteInst = replicaCell.getSiteInst();
        if (siteInst == null) {
            throw new IllegalStateException(
                "replica Q cell has no SiteInst: " + replicaCell.getName()
            );
        }
        SitePinInst sitePin = siteInst.getSitePinInst(sitePinName);
        if (sitePin == null) {
            sitePin = replicaNet.createPin(sitePinName, siteInst);
        } else if (sitePin.getNet() == null) {
            replicaNet.addPin(sitePin);
        } else if (!sitePin.getNet().equals(replicaNet)) {
            throw new IllegalStateException(
                "replica Q site pin is already connected to net: " + sitePin.getNet().getName()
            );
        }
        if (sitePin == null || !replicaNet.equals(sitePin.getNet())) {
            throw new IllegalStateException(
                "replica Q site pin could not be attached to net: " + replicaNet.getName()
            );
        }
    }

    private static Net staticNetForName(Design design, String netName) {
        int value = staticNetValue(netName);
        if (design == null || value < 0) {
            return null;
        }
        try {
            return value == 1 ? design.getVccNet() : design.getGndNet();
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static int staticNetValue(String netName) {
        if (netName == null) {
            return -1;
        }
        String normalized = netName.toLowerCase(Locale.ROOT).trim();
        if (
            normalized.equals("<const1>")
                || normalized.equals("const1")
                || normalized.equals("global_logic1")
                || normalized.equals("vcc")
                || normalized.equals("1'b1")
                || normalized.equals("1")
        ) {
            return 1;
        }
        if (
            normalized.equals("<const0>")
                || normalized.equals("const0")
                || normalized.equals("global_logic0")
                || normalized.equals("gnd")
                || normalized.equals("1'b0")
                || normalized.equals("0")
        ) {
            return 0;
        }
        return -1;
    }

    private static String ffPreconditionReason(String message) {
        if (message.startsWith("FF-driver fanout below replication threshold")) {
            return "ff_driver_fanout_below_threshold";
        }
        if (message.startsWith("FF-driver sink lacks placement-region evidence")) {
            return "missing_sink_region_evidence";
        }
        if (message.startsWith("FF-driver data boundary net evidence is unavailable")) {
            return "unresolved_ff_data_boundary";
        }
        if (message.startsWith("FF-driver data boundary net is unresolved")) {
            return "unresolved_ff_data_boundary";
        }
        if (message.startsWith("FF-driver data boundary net is unsafe")) {
            return "unsafe_ff_data_boundary";
        }
        return "ff_driver_precondition_failed";
    }

    private static boolean isControlLogicalSinkPin(String logicalPin) {
        String pinName = logicalPinName(logicalPin);
        return pinName != null
            && CONTROL_REPLICATION_SINK_PIN_NAMES.contains(
                pinName.toUpperCase(Locale.ROOT)
            );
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
        RecoveredSinkSet recoveredOriginalSinks
    ) {
        if (!isSupportedFlipFlop(sourceCell)) {
            return "controlled FF clone requires a source FDRE/FDSE/FDCE/FDPE cell";
        }
        if (plan.selectedReplicaCount <= 0) {
            return "controlled FF clone requires at least one replica";
        }
        if (plan.placementTargets.size() < plan.selectedReplicaCount) {
            return "controlled FF clone requires a planned placement target for every replica";
        }
        if (plan.sinkGroups.size() != plan.selectedReplicaCount + 1) {
            return "controlled FF clone requires original plus one sink group per replica";
        }
        if (!actionParams.onlyUseEmptySites) {
            return "controlled FF clone v1 requires empty target sites";
        }
        String ecotoolsPrecondition = ecotoolsTopologyEditPrecondition(design);
        if (ecotoolsPrecondition != null) {
            return ecotoolsPrecondition;
        }
        for (int index = 0; index < plan.selectedReplicaCount; index++) {
            PlacementTarget target = plan.placementTargets.get(index);
            String groupId = "replica_" + index;
            List<String> replicaSinkPins = plan.sinkPinsForGroup(groupId);
            String targetError = controlledFfPlacementTargetError(
                design,
                sourceCell,
                target,
                actionParams,
                recoveredOriginalSinks,
                replicaSinkPins
            );
            if (targetError != null) {
                return targetError;
            }
            String boundaryError = controlledFfBoundaryPreconditionError(
                design,
                sourceCell,
                sourceNet,
                target
            );
            if (boundaryError != null) {
                if (controlledFfSpeculativeLocalDAllowed(plan, boundaryError)) {
                    continue;
                }
                return boundaryError;
            }
        }
        return null;
    }

    private static ReplicationChangeSet applyControlledFfCloneReplication(
        Design design,
        Net sourceNet,
        Cell sourceCell,
        ReplicationApplyPlan plan,
        ReplicationActionParams actionParams,
        RecoveredSinkSet recoveredOriginalSinks,
        SourceSafetyEvidence sourceSafety
    ) {
        String evidenceError = null;
        List<String> replicaCells = new ArrayList<>();
        List<String> replicaNets = new ArrayList<>();
        for (int index = 0; index < plan.selectedReplicaCount; index++) {
            PlacementTarget target = plan.placementTargets.get(index);
            Cell replicaCell = null;
            Net replicaNet = null;
            try {
                replicaCell = design.createAndPlaceCell(
                    sourceEdifParentCell(sourceCell),
                    uniqueCellName(design, sourceCell.getName() + "_controlled_clone_" + index),
                    Unisim.valueOf(sourceCell.getType()),
                    target.resolveSite(design),
                    target.resolveBel(design)
                );
                replicaCell.addProperty("INIT", ffInitValue(sourceCell));
                replicaCells.add(replicaCell.getName());
            } catch (RuntimeException exc) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "controlled FF replica creation failed: " + exc.getMessage()
                );
            }
            if (replicaCell == null) {
                continue;
            }
            for (String pinName : controlledFfBoundaryPins(sourceCell)) {
                Net boundaryNet = boundaryNetForFfPin(design, sourceCell, pinName);
                if (boundaryNet == null) {
                    evidenceError = firstEvidenceError(
                        evidenceError,
                        "controlled FF boundary net is unavailable: "
                            + sourceCell.getName()
                            + "/"
                            + pinName
                    );
                    continue;
                }
                try {
                    connectControlledFfBoundaryPin(
                        design,
                        sourceCell,
                        replicaCell,
                        pinName,
                        boundaryNet
                    );
                } catch (RuntimeException exc) {
                    evidenceError = firstEvidenceError(
                        evidenceError,
                        "controlled FF boundary connect failed for "
                            + replicaCell.getName()
                            + "/"
                            + pinName
                            + ": "
                            + exc.getMessage()
                    );
                    continue;
                }
                PinNetEvidence sourcePinNet = pinNetEvidence(
                    design,
                    sourceCell.getName(),
                    pinName
                );
                PinNetEvidence replicaPinNet = pinNetEvidence(
                    design,
                    replicaCell.getName(),
                    pinName
                );
                if (!sourcePinNet.sameNet(replicaPinNet)) {
                    evidenceError = firstEvidenceError(
                        evidenceError,
                        "controlled FF boundary pin did not preserve source net: "
                            + replicaCell.getName()
                            + "/"
                            + pinName
                    );
                }
            }
            try {
                replicaNet = design.createNet(replicaQNetName(design, sourceCell));
                connectControlledFfOutputPin(replicaCell, replicaNet);
                replicaNets.add(replicaNet.getName());
            } catch (RuntimeException exc) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "controlled FF Q net creation/connect failed: " + exc.getMessage()
                );
            }
            if (replicaNet != null) {
                try {
                    moveSinkGroupToNet(
                        design,
                        plan.sinkGroups,
                        "replica_" + index,
                        replicaNet.getName()
                    );
                } catch (RuntimeException exc) {
                    evidenceError = firstEvidenceError(
                        evidenceError,
                        "controlled FF selected-sink reassignment failed: " + exc.getMessage()
                    );
                }
            }
            String pinProofError = controlledFfPinMappingProofError(replicaCell, sourceCell);
            if (pinProofError != null) {
                evidenceError = firstEvidenceError(evidenceError, pinProofError);
            }
            if (replicaNet != null) {
                String replicaQNet = connectedNetNameStrict(design, replicaCell.getName(), "Q");
                if (!replicaNet.getName().equals(replicaQNet)) {
                    evidenceError = firstEvidenceError(
                        evidenceError,
                        "controlled FF replica Q site-wire evidence does not match replica Q net"
                    );
                }
            }
            if (!target.site.equals(replicaCell.getSiteName())
                || !target.bel.equals(replicaCell.getBELName())) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "controlled FF replica placement does not match planned site/BEL"
                );
            }
        }
        PostMutationEvidence evidence = postMutationEvidence(
            design,
            plan,
            recoveredOriginalSinks,
            replicaCells,
            replicaNets,
            sourceCell.getType(),
            evidenceError
        );
        List<String> changedNets = new ArrayList<>();
        changedNets.add(sourceNet.getName());
        changedNets.addAll(replicaNets);
        changedNets.addAll(boundaryNetNames(evidence.preservedBoundaryPins));
        return new ReplicationChangeSet(
            design,
            plan.replicationType,
            "controlled_ff_clone_v1",
            sourceNet.getName(),
            sourceCell.getType(),
            sourcePhysicalDriverPin(sourceNet),
            sourceSafety.isBroadControl,
            replicaCells,
            replicaCells,
            replicaNets,
            uniqueStrings(changedNets),
            evidence.originalSinks,
            evidence.sinkPartition,
            evidence.sinkRepartition,
            evidence.preservedBoundaryPins,
            Map.of("ff_driver_fanout", ffDriverFanoutProofData(
                plan,
                sourceCell.getType(),
                replicaCells,
                evidence.sinkRepartition
            )),
            "ff_clone",
            evidence.evidenceError
        );
    }

    private static ReplicationChangeSet applyLutCellReplication(
        Design design,
        Net sourceNet,
        Cell sourceCell,
        ReplicationApplyPlan plan,
        ReplicationActionParams actionParams,
        RecoveredSinkSet recoveredOriginalSinks,
        SourceSafetyEvidence sourceSafety
    ) {
        String ecotoolsPrecondition = ecotoolsTopologyEditPrecondition(design);
        if (ecotoolsPrecondition != null) {
            return ReplicationChangeSet.incompleteEvidence(
                design,
                plan,
                sourceSafety,
                ecotoolsPrecondition
            );
        }
        String init = lutInit(sourceCell);
        if (init == null || init.isEmpty()) {
            return ReplicationChangeSet.incompleteEvidence(
                design,
                plan,
                sourceSafety,
                "LUT source INIT property is unavailable"
            );
        }
        if (plan.placementTargets.size() < plan.selectedReplicaCount) {
            return ReplicationChangeSet.incompleteEvidence(
                design,
                plan,
                sourceSafety,
                "LUT replication plan does not provide enough placement targets"
            );
        }
        List<String> replicaCells = new ArrayList<>();
        List<String> replicaNets = new ArrayList<>();
        List<Map<String, Object>> preservedBoundaryPins = new ArrayList<>();
        List<Map<String, Object>> replicaPlacements = new ArrayList<>();
        Map<String, String> logicalPinMapping = logicalPinMapping(sourceCell);
        if (logicalPinMapping.isEmpty()) {
            return ReplicationChangeSet.incompleteEvidence(
                design,
                plan,
                sourceSafety,
                "LUT source physical-to-logical pin mapping is unavailable"
            );
        }
        Map<String, Object> replicaLogicalPinMapping = new LinkedHashMap<>();
        List<String> boundaryInputPins = connectedLutInputPins(design, sourceCell);
        String outputPin = outputPinNameForCell(sourceCell);
        String evidenceError = null;
        for (int index = 0; index < plan.selectedReplicaCount; index++) {
            PlacementTarget target = plan.placementTargets.get(index);
            if (!target.isUsableFor(design, actionParams.onlyUseEmptySites)) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "LUT replica placement target is unavailable or occupied: " + target.site
                );
                continue;
            }
            Cell replicaCell;
            try {
                replicaCell = design.createAndPlaceCell(
                    sourceCell.getParentCell(),
                    sourceCell.getName() + "_rep" + index,
                    Unisim.valueOf(sourceCell.getType()),
                    target.resolveSite(design),
                    target.resolveBel(design)
                );
            } catch (RuntimeException exc) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "LUT replica creation failed: " + exc.getMessage()
                );
                continue;
            }
            replicaCell.addProperty("INIT", init);
            for (Map.Entry<String, String> entry : sourceCell.getPinMappingsP2L().entrySet()) {
                replicaCell.addPinMapping(entry.getKey(), entry.getValue());
            }
            Map<String, String> copiedReplicaMapping = logicalPinMapping(replicaCell);
            if (!logicalPinMapping.equals(copiedReplicaMapping)) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "LUT replica physical-to-logical pin mapping does not match source: "
                        + replicaCell.getName()
                );
            }
            replicaLogicalPinMapping.put("replica_" + index, copiedReplicaMapping);
            replicaCells.add(replicaCell.getName());
            replicaPlacements.add(target.toMap("replica_" + index));
            for (String sourcePin : boundaryInputPins) {
                LogicalPin pin = LogicalPin.from(sourcePin);
                if (pin == null) {
                    continue;
                }
                String netName = connectedNetNameStrict(design, sourceCell.getName(), pin.pinName);
                Net boundaryNet = netName == null ? null : design.getNet(netName);
                if (boundaryNet == null) {
                    evidenceError = firstEvidenceError(
                        evidenceError,
                        "LUT boundary input net is unavailable: " + sourcePin
                    );
                    continue;
                }
                ECOTools.connectNet(design, replicaCell, pin.pinName, boundaryNet);
                preservedBoundaryPins.add(boundaryPin(
                    sourceCell.getName() + "/" + pin.pinName,
                    replicaCell.getName() + "/" + pin.pinName,
                    null,
                    boundaryNet.getName()
                ));
            }
            Net replicaNet = design.createNet(replicaCell.getName() + "/fanout_net");
            ECOTools.connectNet(design, replicaCell, outputPin, replicaNet);
            replicaNets.add(replicaNet.getName());
        }
        Map<String, String> driverByGroup = new LinkedHashMap<>();
        driverByGroup.put("original", plan.driverPin);
        for (int index = 0; index < replicaCells.size(); index++) {
            driverByGroup.put("replica_" + index, replicaCells.get(index) + "/" + outputPin);
            moveSinkGroupToNet(design, plan.sinkGroups, "replica_" + index, replicaNets.get(index));
        }
        PostMutationEvidence evidence = postMutationEvidenceForDrivers(
            design,
            plan,
            recoveredOriginalSinks,
            driverByGroup,
            evidenceError
        );
        Map<String, Object> proof = Map.of(
            "lut_cell_clone",
            lutCellCloneProof(
                sourceCell,
                init,
                logicalPinMapping,
                replicaLogicalPinMapping,
                boundaryInputPins,
                evidence.sinkRepartition,
                replicaPlacements
            )
        );
        List<String> changedNets = new ArrayList<>();
        changedNets.add(sourceNet.getName());
        changedNets.addAll(replicaNets);
        return new ReplicationChangeSet(
            design,
            plan.replicationType,
            "lut_cell_clone_v1",
            sourceNet.getName(),
            sourceCell.getType(),
            sourcePhysicalDriverPin(sourceNet),
            sourceSafety.isBroadControl,
            replicaCells,
            replicaCells,
            replicaNets,
            uniqueStrings(changedNets),
            evidence.originalSinks,
            evidence.sinkPartition,
            evidence.sinkRepartition,
            evidence.preservedBoundaryPins.isEmpty()
                ? preservedBoundaryPins
                : evidence.preservedBoundaryPins,
            proof,
            "lut_clone",
            evidence.evidenceError
        );
    }

    private static ReplicationChangeSet applyShortConeReplication(
        Design design,
        Net sourceNet,
        Cell sourceCell,
        ReplicationApplyPlan plan,
        ReplicationActionParams actionParams,
        RecoveredSinkSet recoveredOriginalSinks,
        SourceSafetyEvidence sourceSafety
    ) {
        String ecotoolsPrecondition = ecotoolsTopologyEditPrecondition(design);
        if (ecotoolsPrecondition != null) {
            return ReplicationChangeSet.incompleteEvidence(
                design,
                plan,
                sourceSafety,
                ecotoolsPrecondition
            );
        }
        if (plan.selectedReplicaCount != 1) {
            return ReplicationChangeSet.incompleteEvidence(
                design,
                plan,
                sourceSafety,
                "short_cone_replication_v1 apply supports one selected cone replica"
            );
        }
        ShortConeModel cone = discoverShortCone(design, sourceCell, sourceNet, actionParams);
        if (cone.evidenceError != null) {
            return ReplicationChangeSet.incompleteEvidence(
                design,
                plan,
                sourceSafety,
                "short-cone discovery failed before mutation: " + cone.evidenceError
            );
        }
        String coneContractError = plan.shortConeEvidenceMismatch(cone);
        if (coneContractError != null) {
            return ReplicationChangeSet.incompleteEvidence(
                design,
                plan,
                sourceSafety,
                coneContractError
            );
        }
        if (plan.placementTargets.size() < cone.cellCount()) {
            return ReplicationChangeSet.incompleteEvidence(
                design,
                plan,
                sourceSafety,
                "short-cone replication plan does not provide placement targets for every cone cell"
            );
        }
        String evidenceError = null;
        Map<String, Cell> cloneBySource = new LinkedHashMap<>();
        Map<String, String> cloneMapping = new LinkedHashMap<>();
        List<String> changedCells = new ArrayList<>();
        List<Map<String, Object>> propertyProofs = new ArrayList<>();
        List<Map<String, Object>> replicaPlacements = new ArrayList<>();
        for (Cell coneCell : cone.topologicalCells()) {
            PlacementTarget target = plan.placementTargetForSource(
                coneCell.getName(),
                cone.topologicalIndex(coneCell.getName())
            );
            if (target == null || !target.isUsableFor(design, actionParams.onlyUseEmptySites)) {
                return ReplicationChangeSet.incompleteEvidence(
                    design,
                    plan,
                    sourceSafety,
                    "short-cone replica placement target is unavailable or occupied for "
                        + coneCell.getName()
                );
            }
            String init = lutInit(coneCell);
            Map<String, String> sourceMapping = logicalPinMapping(coneCell);
            if (init == null || init.isEmpty() || sourceMapping.isEmpty()) {
                return ReplicationChangeSet.incompleteEvidence(
                    design,
                    plan,
                    sourceSafety,
                    "short-cone LUT property or pin-mapping evidence is unavailable for "
                        + coneCell.getName()
                );
            }
            String cloneName = coneCell.getName() + "_cone_rep0";
            if (design.getCell(cloneName) != null) {
                return ReplicationChangeSet.incompleteEvidence(
                    design,
                    plan,
                    sourceSafety,
                    "short-cone replica cell already exists before mutation: " + cloneName
                );
            }
            Cell cloneCell;
            try {
                cloneCell = design.createAndPlaceCell(
                    coneCell.getParentCell(),
                    cloneName,
                    Unisim.valueOf(coneCell.getType()),
                    target.resolveSite(design),
                    target.resolveBel(design)
                );
            } catch (RuntimeException exc) {
                return ReplicationChangeSet.incompleteEvidence(
                    design,
                    plan,
                    sourceSafety,
                    "short-cone replica creation failed for "
                        + coneCell.getName()
                        + ": "
                        + exc.getMessage()
                );
            }
            cloneCell.addProperty("INIT", init);
            for (Map.Entry<String, String> entry : coneCell.getPinMappingsP2L().entrySet()) {
                cloneCell.addPinMapping(entry.getKey(), entry.getValue());
            }
            Map<String, String> replicaMapping = logicalPinMapping(cloneCell);
            if (!sourceMapping.equals(replicaMapping)) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "short-cone replica physical-to-logical pin mapping does not match source: "
                        + cloneCell.getName()
                );
            }
            cloneBySource.put(coneCell.getName(), cloneCell);
            cloneMapping.put(coneCell.getName(), cloneCell.getName());
            changedCells.add(cloneCell.getName());
            Map<String, Object> replicaPlacement = target.toMap(
                "cone_cell_" + cone.topologicalIndex(coneCell.getName())
            );
            replicaPlacement.put("replica_cell", cloneCell.getName());
            replicaPlacements.add(replicaPlacement);
            propertyProofs.add(shortConeCellPropertyProof(
                coneCell,
                cloneCell,
                init,
                sourceMapping,
                replicaMapping
            ));
        }
        List<Map<String, Object>> preservedBoundaryPins = new ArrayList<>();
        List<String> changedNets = new ArrayList<>();
        changedNets.add(sourceNet.getName());
        for (Map.Entry<String, String> entry : cone.boundaryInputNetByPin.entrySet()) {
            String sourcePin = entry.getKey();
            LogicalPin pin = LogicalPin.from(sourcePin);
            if (pin == null) {
                continue;
            }
            String netName = entry.getValue();
            Net boundaryNet = netName == null ? null : design.getNet(netName);
            if (boundaryNet == null) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "short-cone boundary input net is unavailable: " + sourcePin
                );
                continue;
            }
            String unsafeBoundaryReason = unsafeShortConeBoundaryNetReason(
                boundaryNet,
                sourcePin
            );
            if (unsafeBoundaryReason != null) {
                return ReplicationChangeSet.incompleteEvidence(
                    design,
                    plan,
                    sourceSafety,
                    unsafeBoundaryReason
                );
            }
            Cell cloneCell = cloneBySource.get(pin.cellName);
            if (cloneCell == null) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "short-cone boundary input clone cell is unavailable: " + sourcePin
                );
                continue;
            }
            ECOTools.connectNet(design, cloneCell, pin.pinName, boundaryNet);
            changedNets.add(boundaryNet.getName());
            preservedBoundaryPins.add(boundaryPin(
                pin.cellName + "/" + pin.pinName,
                cloneCell.getName() + "/" + pin.pinName,
                null,
                boundaryNet.getName()
            ));
        }
        Map<String, String> internalNetMapping = new LinkedHashMap<>();
        for (Map.Entry<String, List<ShortConeEdge>> entry : cone.edgesByNet().entrySet()) {
            ShortConeEdge firstEdge = entry.getValue().get(0);
            Cell sourceClone = cloneBySource.get(firstEdge.sourceCellName);
            if (sourceClone == null) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "short-cone internal source clone is unavailable for net " + entry.getKey()
                );
                continue;
            }
            Net replicaInternalNet = design.createNet(
                sourceClone.getName() + "/cone_internal_" + internalNetMapping.size()
            );
            ECOTools.connectNet(design, sourceClone, firstEdge.sourcePinName, replicaInternalNet);
            internalNetMapping.put(entry.getKey(), replicaInternalNet.getName());
            changedNets.add(replicaInternalNet.getName());
            for (ShortConeEdge edge : entry.getValue()) {
                Cell sinkClone = cloneBySource.get(edge.sinkCellName);
                if (sinkClone == null) {
                    evidenceError = firstEvidenceError(
                        evidenceError,
                        "short-cone internal sink clone is unavailable for "
                            + edge.sinkCellName
                    );
                    continue;
                }
                ECOTools.connectNet(design, sinkClone, edge.sinkPinName, replicaInternalNet);
            }
        }
        Cell rootClone = cloneBySource.get(sourceCell.getName());
        if (rootClone == null) {
            return ReplicationChangeSet.incompleteEvidence(
                design,
                plan,
                sourceSafety,
                "short-cone root replica cell is unavailable after clone creation"
            );
        }
        String outputPin = outputPinNameForCell(sourceCell);
        Net replicaNet = design.createNet(rootClone.getName() + "/fanout_net");
        ECOTools.connectNet(design, rootClone, outputPin, replicaNet);
        changedNets.add(replicaNet.getName());

        moveSinkGroupToNet(design, plan.sinkGroups, "replica_0", replicaNet.getName());
        Map<String, String> driverByGroup = new LinkedHashMap<>();
        driverByGroup.put("original", plan.driverPin);
        driverByGroup.put("replica_0", rootClone.getName() + "/" + outputPin);
        PostMutationEvidence evidence = postMutationEvidenceForDrivers(
            design,
            plan,
            recoveredOriginalSinks,
            driverByGroup,
            evidenceError
        );
        Map<String, Object> proof = Map.of(
            "short_cone_clone",
            shortConeCloneProof(
                cone,
                cloneMapping,
                internalNetMapping,
                propertyProofs,
                replicaPlacements,
                evidence.sinkRepartition
            )
        );
        return new ReplicationChangeSet(
            design,
            plan.replicationType,
            "short_cone_clone_v1",
            sourceNet.getName(),
            sourceCell.getType(),
            sourcePhysicalDriverPin(sourceNet),
            sourceSafety.isBroadControl,
            changedCells,
            List.of(rootClone.getName()),
            List.of(replicaNet.getName()),
            uniqueStrings(changedNets),
            evidence.originalSinks,
            evidence.sinkPartition,
            evidence.sinkRepartition,
            evidence.preservedBoundaryPins.isEmpty()
                ? preservedBoundaryPins
                : evidence.preservedBoundaryPins,
            proof,
            "short_cone_clone",
            evidence.evidenceError
        );
    }

    private static ReplicationChangeSet applyEquivalentDriverRewire(
        Design design,
        Net sourceNet,
        Cell sourceCell,
        ReplicationApplyPlan plan,
        RecoveredSinkSet recoveredOriginalSinks,
        SourceSafetyEvidence sourceSafety
    ) {
        String ecotoolsPrecondition = ecotoolsTopologyEditPrecondition(design);
        if (ecotoolsPrecondition != null) {
            return ReplicationChangeSet.incompleteEvidence(
                design,
                plan,
                sourceSafety,
                ecotoolsPrecondition
            );
        }
        EquivalentDriverCandidate equivalent = resolveEquivalentDriverCandidate(
            design,
            sourceCell,
            sourceNet,
            plan
        );
        if (equivalent == null) {
            return ReplicationChangeSet.incompleteEvidence(
                design,
                plan,
                sourceSafety,
                "equivalent-driver structural proof failed before reconnect"
            );
        }
        Map<String, Object> structuralProof = equivalentStructuralProof(
            design,
            sourceCell,
            equivalent.alternativeCell
        );
        if (structuralProof.isEmpty()) {
            return ReplicationChangeSet.incompleteEvidence(
                design,
                plan,
                sourceSafety,
                "equivalent-driver proof became heuristic rather than structural"
            );
        }
        moveSinkGroupToNet(design, plan.sinkGroups, "alternative", equivalent.alternativeNet.getName());
        moveSinkGroupToNet(design, plan.sinkGroups, "replica_0", equivalent.alternativeNet.getName());
        Map<String, String> driverByGroup = new LinkedHashMap<>();
        driverByGroup.put("original", plan.driverPin);
        driverByGroup.put("alternative", equivalent.driverPin);
        driverByGroup.put("replica_0", equivalent.driverPin);
        List<Map<String, Object>> boundaryPins = equivalentBoundaryPins(
            design,
            sourceCell,
            equivalent.alternativeCell
        );
        PostMutationEvidence evidence = postMutationEvidenceForDrivers(
            design,
            plan,
            recoveredOriginalSinks,
            driverByGroup,
            boundaryPins.isEmpty()
                ? "equivalent-driver boundary input equivalence is unavailable"
                : null
        );
        Map<String, Object> proof = Map.of(
            "equivalent_driver_rewire",
            equivalentDriverRewireProof(
                plan,
                equivalent,
                structuralProof,
                boundaryPins,
                evidence.sinkRepartition
            )
        );
        return new ReplicationChangeSet(
            design,
            plan.replicationType,
            "equivalent_driver_rewire_v1",
            sourceNet.getName(),
            sourceCell.getType(),
            sourcePhysicalDriverPin(sourceNet),
            sourceSafety.isBroadControl,
            List.of(),
            List.of(),
            List.of(),
            uniqueStrings(List.of(sourceNet.getName(), equivalent.alternativeNet.getName())),
            evidence.originalSinks,
            evidence.sinkPartition,
            evidence.sinkRepartition,
            boundaryPins,
            proof,
            "equivalent_driver",
            evidence.evidenceError
        );
    }

    private static String expectedSourceObjectKind(String replicationType) {
        return switch (replicationType) {
            case FF_DRIVER_FANOUT_REPLICATION -> "ff";
            case LUT_CELL_REPLICATION -> "lut";
            case EQUIVALENT_DRIVER_REWIRE -> "equivalent_driver";
            case SHORT_CONE_REPLICATION -> "short_cone";
            default -> "";
        };
    }

    private static String workerMethodForReplicationType(String replicationType) {
        return switch (replicationType) {
            case FF_DRIVER_FANOUT_REPLICATION -> "fanout_optimization_cut_fanout_v1";
            case LUT_CELL_REPLICATION -> "lut_cell_clone_v1";
            case EQUIVALENT_DRIVER_REWIRE -> "equivalent_driver_rewire_v1";
            case SHORT_CONE_REPLICATION -> "short_cone_clone_v1";
            default -> "unsupported_replication_method";
        };
    }

    private static boolean usesEcotoolsTopologyEdit(String replicationType) {
        return LUT_CELL_REPLICATION.equals(replicationType)
            || EQUIVALENT_DRIVER_REWIRE.equals(replicationType)
            || SHORT_CONE_REPLICATION.equals(replicationType);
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

    private static String sourceToReplicaForReplicationType(String replicationType) {
        return switch (replicationType) {
            case FF_DRIVER_FANOUT_REPLICATION -> "ff_clone";
            case LUT_CELL_REPLICATION -> "lut_clone";
            case EQUIVALENT_DRIVER_REWIRE -> "equivalent_driver";
            case SHORT_CONE_REPLICATION -> "short_cone_clone";
            default -> "unsupported";
        };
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

    private static boolean isSupportedLutCell(Cell cell) {
        if (cell == null || cell.getType() == null) {
            return false;
        }
        String type = cell.getType().toUpperCase(Locale.ROOT);
        return type.matches("LUT[1-6]");
    }

    private static String lutInit(Cell cell) {
        String init = cell.getPropertyValueString("INIT");
        return init == null || init.isEmpty() ? null : init;
    }

    private static String sourcePhysicalDriverPin(Net sourceNet) {
        SitePinInst source = sourceNet == null ? null : sourceNet.getSource();
        return source == null ? null : source.getName();
    }

    private static Map<String, String> logicalPinMapping(Cell sourceCell) {
        Map<String, String> mapping = new LinkedHashMap<>();
        if (sourceCell == null) {
            return mapping;
        }
        mapping.putAll(sourceCell.getPinMappingsP2L());
        return mapping;
    }

    private static List<String> connectedLutInputPins(Design design, Cell sourceCell) {
        if (design == null || sourceCell == null) {
            return List.of();
        }
        List<String> pins = new ArrayList<>();
        for (String pinName : connectedLutInputPinNames(design, sourceCell)) {
            pins.add(sourceCell.getName() + "/" + pinName);
        }
        return uniqueStrings(pins);
    }

    private static List<String> connectedLutInputPinNames(Design design, Cell sourceCell) {
        if (design == null || sourceCell == null) {
            return List.of();
        }
        List<String> pins = new ArrayList<>();
        for (String pinName : lutInputPinNames()) {
            String netName = connectedNetNameStrict(design, sourceCell.getName(), pinName);
            if (netName != null) {
                pins.add(pinName);
            }
        }
        return uniqueStrings(pins);
    }

    private static List<String> lutInputPinNames() {
        return List.of("I0", "I1", "I2", "I3", "I4", "I5", "A", "B", "C", "D", "E", "F");
    }

    private static ShortConeModel discoverShortCone(
        Design design,
        Cell rootCell,
        Net rootOutputNet,
        ReplicationActionParams actionParams
    ) {
        ShortConeBuilder builder = new ShortConeBuilder(
            design,
            rootCell,
            rootOutputNet,
            actionParams.maxConeCells,
            actionParams.maxConeDepth
        );
        return builder.discover();
    }

    private static DriverLookup driverForNet(Design design, String netName) {
        List<Cell> drivers = new ArrayList<>();
        for (Cell candidate : design.getCells()) {
            if (candidate == null || candidate.getName() == null) {
                continue;
            }
            for (String outputPin : List.of("O", "Q")) {
                String drivenNet = connectedNetNameStrict(design, candidate.getName(), outputPin);
                if (netName.equals(drivenNet) && !drivers.contains(candidate)) {
                    drivers.add(candidate);
                }
            }
        }
        if (drivers.size() > 1) {
            return DriverLookup.ambiguous();
        }
        if (drivers.isEmpty()) {
            return DriverLookup.boundary();
        }
        Cell driver = drivers.get(0);
        if (!isSupportedLutCell(driver)) {
            return DriverLookup.boundary();
        }
        return DriverLookup.supported(driver);
    }

    private static Map<String, Object> boundaryPin(
        String sourcePin,
        String replicaPin,
        String equivalentPin,
        String net
    ) {
        Map<String, Object> item = new LinkedHashMap<>();
        item.put("source_pin", sourcePin);
        if (replicaPin != null) {
            item.put("replica_pin", replicaPin);
        }
        if (equivalentPin != null) {
            item.put("equivalent_pin", equivalentPin);
        }
        item.put("net", net);
        return item;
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
        Net targetNet = design.getNet(targetNetName);
        if (targetNet == null) {
            throw new IllegalArgumentException("target net not found for sink reassignment: " + targetNetName);
        }
        for (SinkGroup group : sinkGroups) {
            if (!group.groupId.equals(groupId)) {
                continue;
            }
            for (String logicalPin : group.sinkPins) {
                LogicalPin sinkPin = LogicalPin.from(logicalPin);
                if (sinkPin == null) {
                    throw new IllegalArgumentException("cannot parse sink pin: " + logicalPin);
                }
                Cell sinkCell = design.getCell(sinkPin.cellName);
                if (sinkCell == null) {
                    throw new IllegalArgumentException("sink cell not found: " + sinkPin.cellName);
                }
                ECOTools.disconnectNetPath(design, List.of(logicalPin));
                ECOTools.connectNet(design, sinkCell, sinkPin.pinName, targetNet);
            }
        }
    }

    private static PostMutationEvidence postMutationEvidenceForDrivers(
        Design design,
        ReplicationApplyPlan plan,
        RecoveredSinkSet recoveredOriginalSinks,
        Map<String, String> driverByGroup,
        String existingEvidenceError
    ) {
        String evidenceError = existingEvidenceError;
        Map<String, List<String>> pinsByDriver = new LinkedHashMap<>();
        Map<String, String> driverByNet = new LinkedHashMap<>();
        for (Map.Entry<String, String> entry : driverByGroup.entrySet()) {
            String driverPin = entry.getValue();
            pinsByDriver.putIfAbsent(driverPin, new ArrayList<>());
            LogicalPin pin = LogicalPin.from(driverPin);
            if (pin == null) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "cannot parse driver pin after mutation: " + driverPin
                );
                continue;
            }
            String netName = connectedNetNameStrict(design, pin.cellName, pin.pinName);
            if (netName == null) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "cannot resolve driver net after mutation: " + driverPin
                );
                continue;
            }
            driverByNet.put(netName, driverPin);
        }
        List<Map<String, Object>> originalSinks = new ArrayList<>();
        Set<String> assignedSinks = new LinkedHashSet<>();
        for (String logicalPin : recoveredOriginalSinks.logicalPins) {
            LogicalPin sinkPin = LogicalPin.from(logicalPin);
            if (sinkPin == null) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "cannot parse original sink logical pin: " + logicalPin
                );
                continue;
            }
            String connectedNet = connectedNetNameStrict(design, sinkPin.cellName, sinkPin.pinName);
            String driver = connectedNet == null ? null : driverByNet.get(connectedNet);
            if (driver == null) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "original sink moved outside original/replica driver nets: " + logicalPin
                );
                continue;
            }
            if (!assignedSinks.add(logicalPin)) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "duplicate original sink evidence after mutation: " + logicalPin
                );
                continue;
            }
            pinsByDriver.get(driver).add(logicalPin);
            Map<String, Object> sink = new LinkedHashMap<>();
            sink.put("logical_pin", logicalPin);
            sink.put("physical_site_pin", recoveredOriginalSinks.physicalSitePins.get(logicalPin));
            sink.put("timing_path_indexes", List.of());
            originalSinks.add(sink);
        }
        Set<String> expectedSinks = new LinkedHashSet<>(recoveredOriginalSinks.logicalPins);
        if (!assignedSinks.equals(expectedSinks)) {
            evidenceError = firstEvidenceError(
                evidenceError,
                "post-mutation sink evidence does not cover every original sink exactly once"
            );
        }
        List<Map<String, Object>> sinkPartition = new ArrayList<>();
        Map<String, List<String>> sinkRepartition = new LinkedHashMap<>();
        for (Map.Entry<String, List<String>> entry : pinsByDriver.entrySet()) {
            if (entry.getValue().isEmpty()) {
                continue;
            }
            Map<String, Object> group = new LinkedHashMap<>();
            group.put("group_id", groupIdForDriverMap(driverByGroup, entry.getKey()));
            group.put("driver", entry.getKey());
            group.put("sink_logical_pins", entry.getValue());
            group.put("centroid", centroidForPins(
                entry.getValue(),
                recoveredOriginalSinks.sinkSiteEvidence
            ));
            group.put("region", regionSummaryForPins(
                entry.getValue(),
                recoveredOriginalSinks.sinkSiteEvidence,
                plan.selectedPlannerCaps.clusterPolicy
            ));
            group.put("timing_summary", null);
            sinkPartition.add(group);
            sinkRepartition.put(entry.getKey(), entry.getValue());
        }
        return new PostMutationEvidence(
            originalSinks,
            sinkPartition,
            sinkRepartition,
            List.of(),
            evidenceError
        );
    }

    private static String groupIdForDriverMap(Map<String, String> driverByGroup, String driverPin) {
        for (Map.Entry<String, String> entry : driverByGroup.entrySet()) {
            if (entry.getValue().equals(driverPin)) {
                return entry.getKey();
            }
        }
        return "unknown";
    }

    private static Map<String, Object> centroidForPins(
        List<String> pins,
        Map<String, SinkSiteEvidence> sinkSiteEvidence
    ) {
        int count = 0;
        double xSum = 0.0;
        double ySum = 0.0;
        for (String pin : pins) {
            SinkSiteEvidence evidence = sinkSiteEvidence.get(pin);
            if (evidence == null || !evidence.hasCoordinates()) {
                continue;
            }
            xSum += evidence.siteX;
            ySum += evidence.siteY;
            count++;
        }
        if (count == 0) {
            return Map.of();
        }
        Map<String, Object> centroid = new LinkedHashMap<>();
        centroid.put("tile_x", xSum / count);
        centroid.put("tile_y", ySum / count);
        return centroid;
    }

    private static Map<String, Object> regionSummaryForPins(
        List<String> pins,
        Map<String, SinkSiteEvidence> sinkSiteEvidence,
        String clusterPolicy
    ) {
        Set<String> regions = new LinkedHashSet<>();
        Set<String> sites = new LinkedHashSet<>();
        for (String pin : pins) {
            SinkSiteEvidence evidence = sinkSiteEvidence.get(pin);
            if (evidence == null) {
                continue;
            }
            if (evidence.clockRegion != null && !evidence.clockRegion.isEmpty()) {
                regions.add(evidence.clockRegion);
            }
            if (evidence.siteName != null && !evidence.siteName.isEmpty()) {
                sites.add(evidence.siteName);
            }
        }
        if (regions.isEmpty() && sites.isEmpty()) {
            return Map.of();
        }
        Map<String, Object> region = new LinkedHashMap<>();
        region.put(
            "clock_region",
            regions.size() == 1 ? regions.iterator().next() : "mixed:" + String.join(",", regions)
        );
        region.put("slr", null);
        return region;
    }

    private static Map<String, Object> lutCellCloneProof(
        Cell sourceCell,
        String init,
        Map<String, String> logicalPinMapping,
        Map<String, Object> replicaLogicalPinMapping,
        List<String> boundaryInputPins,
        Map<String, List<String>> outputSinkReassignment,
        List<Map<String, Object>> replicaPlacements
    ) {
        Map<String, Object> proof = new LinkedHashMap<>();
        proof.put("primitive_type", sourceCell.getType());
        proof.put("init", init);
        proof.put("logical_pin_mapping", logicalPinMapping);
        proof.put("replica_logical_pin_mapping", replicaLogicalPinMapping);
        proof.put("boundary_input_pins", boundaryInputPins);
        proof.put("output_sink_reassignment", outputSinkReassignment);
        proof.put("replica_placements", replicaPlacements);
        return proof;
    }

    private static Map<String, Object> shortConeCellPropertyProof(
        Cell sourceCell,
        Cell replicaCell,
        String init,
        Map<String, String> logicalPinMapping,
        Map<String, String> replicaLogicalPinMapping
    ) {
        Map<String, Object> properties = new LinkedHashMap<>();
        properties.put("INIT", init);
        properties.put("logical_pin_mapping", logicalPinMapping);
        properties.put("replica_logical_pin_mapping", replicaLogicalPinMapping);
        Map<String, Object> propertyProof = new LinkedHashMap<>();
        propertyProof.put("source_cell", sourceCell.getName());
        propertyProof.put("replica_cell", replicaCell.getName());
        propertyProof.put("primitive_type", sourceCell.getType());
        propertyProof.put("properties", properties);
        return propertyProof;
    }

    private static Map<String, Object> shortConeCloneProof(
        ShortConeModel cone,
        Map<String, String> cloneMapping,
        Map<String, String> internalNetMapping,
        List<Map<String, Object>> propertyProofs,
        List<Map<String, Object>> replicaPlacements,
        Map<String, List<String>> outputSinkReassignment
    ) {
        Map<String, Object> proof = new LinkedHashMap<>();
        proof.put("bounded_cone_root", cone.rootCellName);
        proof.put("cone_cells", cone.cellNames());
        proof.put("cone_nets", cone.coneNetNames());
        proof.put("acyclic_topological_order", cone.topologicalCellNames());
        proof.put("cone_depth", cone.depth);
        proof.put("internal_connectivity", cone.internalConnectivity());
        proof.put("internal_net_mapping", internalNetMapping);
        proof.put("cell_property_preservation", propertyProofs);
        proof.put("cone_boundary_inputs", new ArrayList<>(cone.boundaryInputNetByPin.keySet()));
        proof.put("boundary_input_nets", cone.boundaryInputNetByPin);
        proof.put("clone_mapping", cloneMapping);
        proof.put("replica_placements", replicaPlacements);
        proof.put("selected_sink_reassignment", outputSinkReassignment);
        return proof;
    }

    private static EquivalentDriverCandidate findEquivalentDriver(
        Design design,
        Cell sourceCell,
        Net sourceNet
    ) {
        for (Cell candidate : design.getCells()) {
            if (candidate == null || candidate.getName().equals(sourceCell.getName())) {
                continue;
            }
            if (!isSupportedLutCell(candidate)) {
                continue;
            }
            Map<String, Object> proof = equivalentStructuralProof(design, sourceCell, candidate);
            if (proof.isEmpty()) {
                continue;
            }
            String outputPin = outputPinNameForCell(candidate);
            String netName = connectedNetNameStrict(design, candidate.getName(), outputPin);
            Net alternativeNet = netName == null ? null : design.getNet(netName);
            if (equivalentAlternativeNetSafetyError(sourceNet, alternativeNet) != null) {
                continue;
            }
            return new EquivalentDriverCandidate(
                candidate,
                alternativeNet,
                candidate.getName() + "/" + outputPin
            );
        }
        return null;
    }

    private static EquivalentDriverCandidate resolveEquivalentDriverCandidate(
        Design design,
        Cell sourceCell,
        Net sourceNet,
        ReplicationApplyPlan plan
    ) {
        if (
            plan.alternativeDriverCellName.isEmpty()
                || plan.alternativeNetName.isEmpty()
                || plan.alternativeDriverPin.isEmpty()
        ) {
            return null;
        }
        Cell alternativeCell = design.getCell(plan.alternativeDriverCellName);
        Net alternativeNet = design.getNet(plan.alternativeNetName);
        if (alternativeCell == null || alternativeNet == null || !isSupportedLutCell(alternativeCell)) {
            return null;
        }
        if (equivalentAlternativeNetSafetyError(sourceNet, alternativeNet) != null) {
            return null;
        }
        LogicalPin alternativePin = LogicalPin.from(plan.alternativeDriverPin);
        if (
            alternativePin == null
                || !alternativePin.cellName.equals(alternativeCell.getName())
                || !alternativePin.pinName.equals(outputPinNameForCell(alternativeCell))
        ) {
            return null;
        }
        String drivenNet = connectedNetNameStrict(
            design,
            alternativePin.cellName,
            alternativePin.pinName
        );
        if (!alternativeNet.getName().equals(drivenNet)) {
            return null;
        }
        if (equivalentStructuralProof(design, sourceCell, alternativeCell).isEmpty()) {
            return null;
        }
        return new EquivalentDriverCandidate(alternativeCell, alternativeNet, plan.alternativeDriverPin);
    }

    private static String equivalentAlternativeNetSafetyError(Net sourceNet, Net alternativeNet) {
        if (alternativeNet == null) {
            return "equivalent-driver alternative net is unavailable";
        }
        return equivalentAlternativeNetSafetyErrorFromFacts(
            sourceNet == null ? "" : sourceNet.getName(),
            alternativeNet.getName(),
            sourceNet != null && alternativeNet.equals(sourceNet),
            alternativeNet.isStaticNet(),
            alternativeNet.isClockNet(),
            routeFixed(alternativeNet)
        );
    }

    static String equivalentAlternativeNetSafetyErrorFromFacts(
        String sourceNetName,
        String alternativeNetName,
        boolean sameAsSource,
        boolean staticNet,
        boolean clockNet,
        boolean fixedRoute
    ) {
        String safeAlternativeName = alternativeNetName == null ? "" : alternativeNetName;
        String safeSourceName = sourceNetName == null ? "" : sourceNetName;
        if (
            sameAsSource
                || (!safeSourceName.isEmpty() && safeSourceName.equals(safeAlternativeName))
        ) {
            return "equivalent-driver alternative net must differ from source net";
        }
        if (
            staticNet
                || staticLike(safeAlternativeName)
                || clockNet
                || clockLike(safeAlternativeName)
                || controlLike(safeAlternativeName)
        ) {
            return "equivalent-driver alternative net is clock/static/control-like: "
                + safeAlternativeName;
        }
        if (fixedRoute) {
            return "equivalent-driver alternative net has fixed routing: "
                + safeAlternativeName;
        }
        return null;
    }

    private static String unsafeShortConeBoundaryNetReason(Net boundaryNet, String sourcePin) {
        if (boundaryNet == null) {
            return "short-cone boundary input net is unavailable: " + sourcePin;
        }
        int fanout = -1;
        int sinkPinCount = -1;
        try {
            fanout = boundaryNet.getFanOut();
        } catch (RuntimeException ignored) {
            fanout = -1;
        }
        try {
            sinkPinCount = boundaryNet.getSinkPins().size();
        } catch (RuntimeException ignored) {
            sinkPinCount = -1;
        }
        return unsafeShortConeBoundaryNetReasonFromFacts(
            sourcePin,
            boundaryNet.getName(),
            boundaryNet.isStaticNet(),
            boundaryNet.isClockNet(),
            routeFixed(boundaryNet),
            fanout,
            sinkPinCount
        );
    }

    static String unsafeShortConeBoundaryNetReasonFromFacts(
        String sourcePin,
        String boundaryNetName,
        boolean staticNet,
        boolean clockNet,
        boolean fixedRoute,
        int fanout,
        int sinkPinCount
    ) {
        String safeSourcePin = sourcePin == null ? "" : sourcePin;
        String safeNetName = boundaryNetName == null ? "" : boundaryNetName;
        if (safeNetName.isEmpty()) {
            return "short-cone boundary input net is unavailable: " + safeSourcePin;
        }
        if (staticNet || staticLike(safeNetName)) {
            return "short-cone boundary input net is static/static-like: "
                + safeSourcePin
                + " net="
                + safeNetName;
        }
        if (clockNet || clockLike(safeNetName)) {
            return "short-cone boundary input net is clock/clock-like: "
                + safeSourcePin
                + " net="
                + safeNetName;
        }
        if (fixedRoute) {
            return "short-cone boundary input net has fixed routing: "
                + safeSourcePin
                + " net="
                + safeNetName;
        }
        if (controlLike(safeNetName)) {
            String broadEvidence = "";
            if (
                sinkPinCount > CONTROL_SCOPE_MAX_PHYSICAL_SINK_PINS
                    || fanout > CONTROL_SCOPE_MAX_PHYSICAL_SINK_PINS
            ) {
                broadEvidence = " fanout="
                    + fanout
                    + " sink_site_pin_count="
                    + sinkPinCount;
            }
            return "short-cone boundary input net is control-like: "
                + safeSourcePin
                + " net="
                + safeNetName
                + broadEvidence;
        }
        return null;
    }

    private static Map<String, Object> equivalentStructuralProof(
        Design design,
        Cell sourceCell,
        Cell alternativeCell
    ) {
        if (!isSupportedLutCell(sourceCell) || !isSupportedLutCell(alternativeCell)) {
            return Map.of();
        }
        if (!sourceCell.getType().equals(alternativeCell.getType())) {
            return Map.of();
        }
        String sourceInit = lutInit(sourceCell);
        String alternativeInit = lutInit(alternativeCell);
        if (sourceInit == null || !sourceInit.equals(alternativeInit)) {
            return Map.of();
        }
        Map<String, String> inputNetByPin = connectedLutInputNetByPin(design, sourceCell);
        Map<String, String> alternativeInputNetByPin = connectedLutInputNetByPin(
            design,
            alternativeCell
        );
        if (inputNetByPin.isEmpty()) {
            return Map.of();
        }
        if (!inputNetByPin.equals(alternativeInputNetByPin)) {
            return Map.of();
        }
        Map<String, Object> semantic = new LinkedHashMap<>();
        semantic.put("method", "same_lut_init_and_inputs_v1");
        semantic.put("primitive_type", sourceCell.getType());
        semantic.put("init", sourceInit);
        semantic.put("input_net_by_pin", inputNetByPin);
        Map<String, Object> proof = new LinkedHashMap<>(semantic);
        proof.put("digest", prefixedSha256("structural-sha256", semantic));
        return proof;
    }

    private static Map<String, String> connectedLutInputNetByPin(Design design, Cell cell) {
        Map<String, String> inputNetByPin = new LinkedHashMap<>();
        for (String sourcePin : connectedLutInputPins(design, cell)) {
            LogicalPin pin = LogicalPin.from(sourcePin);
            if (pin == null) {
                return Map.of();
            }
            String netName = connectedNetNameStrict(design, cell.getName(), pin.pinName);
            if (netName != null) {
                inputNetByPin.put(pin.pinName, netName);
            }
        }
        return inputNetByPin;
    }

    private static List<Map<String, Object>> equivalentBoundaryPins(
        Design design,
        Cell sourceCell,
        Cell alternativeCell
    ) {
        List<Map<String, Object>> pins = new ArrayList<>();
        for (String sourcePin : connectedLutInputPins(design, sourceCell)) {
            LogicalPin pin = LogicalPin.from(sourcePin);
            if (pin == null) {
                continue;
            }
            String netName = connectedNetNameStrict(design, sourceCell.getName(), pin.pinName);
            String alternativeNetName = connectedNetNameStrict(
                design,
                alternativeCell.getName(),
                pin.pinName
            );
            if (netName != null && netName.equals(alternativeNetName)) {
                pins.add(boundaryPin(
                    sourceCell.getName() + "/" + pin.pinName,
                    null,
                    alternativeCell.getName() + "/" + pin.pinName,
                    netName
                ));
            }
        }
        return pins;
    }

    private static Map<String, Object> equivalentDriverRewireProof(
        ReplicationApplyPlan plan,
        EquivalentDriverCandidate equivalent,
        Map<String, Object> structuralProof,
        List<Map<String, Object>> boundaryPins,
        Map<String, List<String>> sinkRepartition
    ) {
        List<Map<String, Object>> boundaryEquivalence = new ArrayList<>();
        for (Map<String, Object> item : boundaryPins) {
            Map<String, Object> entry = new LinkedHashMap<>();
            entry.put("source_pin", item.get("source_pin"));
            entry.put("alternative_pin", item.get("equivalent_pin"));
            entry.put("equivalence", "same_net");
            boundaryEquivalence.add(entry);
        }
        Map<String, Object> proof = new LinkedHashMap<>();
        proof.put("original_driver", plan.sourceCellName);
        proof.put("alternative_driver", equivalent.alternativeCell.getName());
        proof.put("structural_equivalence_proof", structuralProof);
        proof.put("boundary_input_equivalence", boundaryEquivalence);
        proof.put("selected_sink_reassignment", sinkRepartition);
        proof.put("no_state_divergence_proof", "combinational_lut_same_inputs_and_init_v1");
        return proof;
    }

    private static Map<String, Object> ffDriverFanoutProofData(
        ReplicationApplyPlan plan,
        String primitiveType,
        List<String> replicaCells,
        Map<String, List<String>> sinkRepartition
    ) {
        Map<String, Object> proof = new LinkedHashMap<>();
        proof.put("original_ff", plan.sourceCellName);
        proof.put("clock_pin", plan.sourceCellName + "/C");
        String resetPin = resetPinForPrimitive(primitiveType);
        List<String> controls = new ArrayList<>();
        controls.add(plan.sourceCellName + "/CE");
        if (resetPin != null) {
            controls.add(plan.sourceCellName + "/" + resetPin);
        }
        proof.put("control_pins", controls);
        proof.put("data_pin", plan.sourceCellName + "/D");
        proof.put("sink_repartition", sinkRepartition);
        proof.put("replica_ffs", replicaCells);
        return proof;
    }

    private static PlacementTarget findEmptyFlipFlopPlacementTargetNearSinkCluster(
        Design design,
        Cell sourceCell,
        int searchRadius,
        boolean onlyUseEmptySites,
        List<String> sinkPins,
        Map<String, SinkSiteEvidence> sinkSiteEvidence
    ) {
        List<PlacementTarget> targets = findFlipFlopPlacementTargetsNearSinkCluster(
            design,
            sourceCell,
            searchRadius,
            onlyUseEmptySites,
            sinkPins,
            sinkSiteEvidence,
            1
        );
        return targets.isEmpty() ? null : targets.get(0);
    }

    private static List<PlacementTarget> findFlipFlopPlacementTargetsNearSinkCluster(
        Design design,
        Cell sourceCell,
        int searchRadius,
        boolean onlyUseEmptySites,
        List<String> sinkPins,
        Map<String, SinkSiteEvidence> sinkSiteEvidence,
        int maxTargets
    ) {
        return findFlipFlopPlacementTargetsNearSinkCluster(
            design,
            sourceCell,
            searchRadius,
            onlyUseEmptySites,
            sinkPins,
            sinkSiteEvidence,
            "replica_0",
            maxTargets
        );
    }

    private static List<PlacementTarget> findFlipFlopPlacementTargetsNearSinkCluster(
        Design design,
        Cell sourceCell,
        int searchRadius,
        boolean onlyUseEmptySites,
        List<String> sinkPins,
        Map<String, SinkSiteEvidence> sinkSiteEvidence,
        String replicaId,
        int maxTargets
    ) {
        return findFlipFlopPlacementTargetsNearSinkCluster(
            design,
            sourceCell,
            searchRadius,
            onlyUseEmptySites,
            sinkPins,
            sinkSiteEvidence,
            replicaId,
            maxTargets,
            FfPlacementTargetIndex.forSource(design, sourceCell, onlyUseEmptySites)
        );
    }

    private static List<PlacementTarget> findFlipFlopPlacementTargetsNearSinkCluster(
        Design design,
        Cell sourceCell,
        int searchRadius,
        boolean onlyUseEmptySites,
        List<String> sinkPins,
        Map<String, SinkSiteEvidence> sinkSiteEvidence,
        String replicaId,
        int maxTargets,
        FfPlacementTargetIndex placementIndex
    ) {
        if (maxTargets <= 0) {
            return List.of();
        }
        List<PlacementTarget> targets = new ArrayList<>();
        String targetRegion = dominantClockRegion(sinkPins, sinkSiteEvidence);
        SiteCentroid centroid = centroidPoint(sinkPins, sinkSiteEvidence);
        List<PlacementTarget> regionTargets = placementIndex == null
            ? findCompatiblePlacementTargetsByRegion(
                design,
                sourceCell,
                targetRegion,
                centroid,
                onlyUseEmptySites,
                replicaId,
                maxTargets
            )
            : placementIndex.nearestTargets(targetRegion, centroid, replicaId, maxTargets);
        for (PlacementTarget target : regionTargets) {
            addUniquePlacementTarget(targets, target, maxTargets);
        }
        if (targets.size() < maxTargets) {
            PlacementTarget fallback = findEmptyCompatiblePlacementTarget(
                design,
                sourceCell,
                searchRadius,
                onlyUseEmptySites,
                replicaId,
                Set.of()
            );
            addUniquePlacementTarget(targets, fallback, maxTargets);
        }
        return targets;
    }

    private static List<List<PlacementTarget>> findFlipFlopPlacementTargetAlternatives(
        Design design,
        Cell sourceCell,
        ReplicationActionParams actionParams,
        SinkPartitionPlan partition,
        Map<String, SinkSiteEvidence> sinkSiteEvidence
    ) {
        return findFlipFlopPlacementTargetAlternatives(
            design,
            sourceCell,
            actionParams,
            partition,
            sinkSiteEvidence,
            FfPlacementTargetIndex.forSource(
                design,
                sourceCell,
                actionParams.onlyUseEmptySites
            ),
            defaultPlacementAlternatives(actionParams)
        );
    }

    private static List<List<PlacementTarget>> findFlipFlopPlacementTargetAlternatives(
        Design design,
        Cell sourceCell,
        ReplicationActionParams actionParams,
        SinkPartitionPlan partition,
        Map<String, SinkSiteEvidence> sinkSiteEvidence,
        FfPlacementTargetIndex placementIndex
    ) {
        return findFlipFlopPlacementTargetAlternatives(
            design,
            sourceCell,
            actionParams,
            partition,
            sinkSiteEvidence,
            placementIndex,
            defaultPlacementAlternatives(actionParams)
        );
    }

    private static List<List<PlacementTarget>> findFlipFlopPlacementTargetAlternatives(
        Design design,
        Cell sourceCell,
        ReplicationActionParams actionParams,
        SinkPartitionPlan partition,
        Map<String, SinkSiteEvidence> sinkSiteEvidence,
        FfPlacementTargetIndex placementIndex,
        int requestedMaxAlternatives
    ) {
        int replicaCount = partition.replicaGroupPinSets.size();
        if (replicaCount <= 0) {
            return List.of();
        }
        int maxAlternatives = Math.min(
            defaultPlacementAlternatives(actionParams),
            Math.max(1, requestedMaxAlternatives)
        );
        List<List<PlacementTarget>> targetsByReplica = new ArrayList<>();
        for (int index = 0; index < replicaCount; index++) {
            List<PlacementTarget> targets = findFlipFlopPlacementTargetsNearSinkCluster(
                design,
                sourceCell,
                actionParams.placementSearchRadiusTiles,
                actionParams.onlyUseEmptySites,
                partition.replicaGroupPinSets.get(index),
                sinkSiteEvidence,
                "replica_" + index,
                maxAlternatives,
                placementIndex
            );
            if (targets.isEmpty()) {
                return List.of();
            }
            targetsByReplica.add(targets);
        }
        List<List<PlacementTarget>> alternatives = new ArrayList<>();
        for (int option = 0; option < maxAlternatives; option++) {
            List<PlacementTarget> selected = new ArrayList<>();
            Set<String> usedPlacements = new LinkedHashSet<>();
            boolean complete = true;
            for (List<PlacementTarget> replicaTargets : targetsByReplica) {
                PlacementTarget chosen = chooseUnusedPlacementTarget(
                    replicaTargets,
                    usedPlacements,
                    option
                );
                if (chosen == null) {
                    complete = false;
                    break;
                }
                selected.add(chosen);
                usedPlacements.add(chosen.placementKey());
            }
            if (complete && selected.size() == replicaCount) {
                alternatives.add(selected);
            }
        }
        return alternatives;
    }

    private static int defaultPlacementAlternatives(ReplicationActionParams actionParams) {
        return Math.max(
            1,
            Math.min(actionParams.maxCandidateObjects, actionParams.maxSinkGroups)
        );
    }

    private static int placementAlternativesPerPartition(
        ReplicationActionParams actionParams,
        int partitionCount
    ) {
        int defaultAlternatives = defaultPlacementAlternatives(actionParams);
        int partitions = Math.max(1, partitionCount);
        int budgetedAlternatives =
            (int) Math.ceil(actionParams.maxCandidateObjects / (double) partitions);
        return Math.max(1, Math.min(defaultAlternatives, budgetedAlternatives));
    }

    private static PlacementTarget chooseUnusedPlacementTarget(
        List<PlacementTarget> targets,
        Set<String> usedPlacements,
        int preferredIndex
    ) {
        if (targets.isEmpty()) {
            return null;
        }
        for (int offset = 0; offset < targets.size(); offset++) {
            PlacementTarget candidate = targets.get((preferredIndex + offset) % targets.size());
            if (!usedPlacements.contains(candidate.placementKey())) {
                return candidate;
            }
        }
        return null;
    }

    private static List<Map<String, Object>> placementTargetMaps(List<PlacementTarget> targets) {
        List<Map<String, Object>> values = new ArrayList<>();
        for (PlacementTarget target : targets) {
            values.add(target.toMap());
        }
        return values;
    }

    private static PlacementTarget findCompatiblePlacementTargetByRegion(
        Design design,
        Cell sourceCell,
        String targetRegion,
        SiteCentroid centroid,
        boolean onlyUseEmptySites,
        String replicaId
    ) {
        List<PlacementTarget> targets = findCompatiblePlacementTargetsByRegion(
            design,
            sourceCell,
            targetRegion,
            centroid,
            onlyUseEmptySites,
            replicaId,
            1
        );
        return targets.isEmpty() ? null : targets.get(0);
    }

    private static List<PlacementTarget> findCompatiblePlacementTargetsByRegion(
        Design design,
        Cell sourceCell,
        String targetRegion,
        SiteCentroid centroid,
        boolean onlyUseEmptySites,
        String replicaId,
        int maxTargets
    ) {
        if (targetRegion == null || targetRegion.isEmpty()) {
            return List.of();
        }
        List<PlacementTargetDistance> scoredTargets = new ArrayList<>();
        Map<SiteTypeEnum, Set<String>> placements = compatiblePlacementsForPhysicalFamily(
            design,
            sourceCell
        );
        for (Site candidateSite : design.getDevice().getAllSites()) {
            if (candidateSite == null || candidateSite.equals(sourceCell.getSite())) {
                continue;
            }
            Set<String> belNames = placements.get(candidateSite.getSiteTypeEnum());
            if (belNames == null || belNames.isEmpty()) {
                continue;
            }
            String candidateRegion = siteClockRegion(candidateSite);
            if (!targetRegion.equals(candidateRegion)) {
                continue;
            }
            for (String belName : belNames) {
                PlacementTarget target = new PlacementTarget(replicaId, candidateSite.getName(), belName);
                if (!target.isUsableFor(design, onlyUseEmptySites)) {
                    continue;
                }
                double distance = centroid.hasValue()
                    ? centroid.distanceTo(candidateSite.getInstanceX(), candidateSite.getInstanceY())
                    : 0.0;
                scoredTargets.add(new PlacementTargetDistance(target, distance));
            }
        }
        scoredTargets.sort((left, right) -> {
            int distanceCompare = Double.compare(left.distance, right.distance);
            if (distanceCompare != 0) {
                return distanceCompare;
            }
            return left.target.placementKey().compareTo(right.target.placementKey());
        });
        List<PlacementTarget> targets = new ArrayList<>();
        for (PlacementTargetDistance scoredTarget : scoredTargets) {
            addUniquePlacementTarget(targets, scoredTarget.target, maxTargets);
            if (targets.size() >= maxTargets) {
                break;
            }
        }
        return targets;
    }

    private static void addUniquePlacementTarget(
        List<PlacementTarget> targets,
        PlacementTarget candidate,
        int maxTargets
    ) {
        if (candidate == null || targets.size() >= maxTargets) {
            return;
        }
        for (PlacementTarget existing : targets) {
            if (existing.placementKey().equals(candidate.placementKey())) {
                return;
            }
        }
        targets.add(candidate);
    }

    private static Map<SiteTypeEnum, Set<String>> compatiblePlacementsForPhysicalFamily(
        Design design,
        Cell sourceCell
    ) {
        Map<SiteTypeEnum, Set<String>> placements =
            sourceCell.getCompatiblePlacements(design.getDevice());
        Site sourceSite = sourceCell.getSite();
        if (!isFabricSliceSite(sourceSite)) {
            return placements;
        }
        Map<SiteTypeEnum, Set<String>> fabricPlacements = new LinkedHashMap<>();
        for (Map.Entry<SiteTypeEnum, Set<String>> entry : placements.entrySet()) {
            if (isFabricSliceSiteType(entry.getKey())) {
                fabricPlacements.put(entry.getKey(), entry.getValue());
            }
        }
        return fabricPlacements.isEmpty() ? placements : fabricPlacements;
    }

    private static boolean isFabricSliceSite(Site site) {
        if (site == null) {
            return false;
        }
        return site.getName().startsWith("SLICE_")
            || isFabricSliceSiteType(site.getSiteTypeEnum());
    }

    private static boolean isFabricSliceSiteType(SiteTypeEnum siteType) {
        if (siteType == null) {
            return false;
        }
        return siteType.name().contains("SLICE");
    }

    private static FfCandidateScore scoreFfDriverCandidate(
        Design design,
        Cell sourceCell,
        Net sourceNet,
        ReplicationActionParams actionParams,
        CriticalNetEvidence evidence,
        RecoveredSinkSet recovered,
        SinkPartitionPlan partition,
        List<PlacementTarget> targets,
        ControlledFfPlanAssessment assessment
    ) {
        SitePoint sourcePoint = SitePoint.fromCell(sourceCell);
        List<SitePoint> targetPoints = new ArrayList<>();
        for (PlacementTarget target : targets) {
            targetPoints.add(SitePoint.fromTarget(design, target));
        }
        SitePoint criticalSinkPoint = SitePoint.fromEvidence(
            recovered.sinkSiteEvidence.get(partition.criticalSinkPin)
        );
        SiteCentroid originalCentroid = centroidPoint(
            partition.originalGroupPins,
            recovered.sinkSiteEvidence
        );
        SiteCentroid replicaCentroid = centroidPoint(
            partition.replicaGroupPins,
            recovered.sinkSiteEvidence
        );
        double span = Math.max(1.0, sinkBoundingSpan(recovered.sinkSiteEvidence.values()));
        double separability = originalCentroid.hasValue() && replicaCentroid.hasValue()
            ? bounded(originalCentroid.distanceTo(replicaCentroid) / span)
            : 0.0;
        int totalSinks = Math.max(1, recovered.logicalPins.size());
        int smallerGroup = Math.min(partition.originalGroupPins.size(), partition.replicaGroupPins.size());
        double balance = bounded((2.0 * smallerGroup) / (double) totalSinks);
        double fanoutScore = bounded(
            Math.log1p((double) Math.max(sourceNet.getFanOut(), recovered.logicalPins.size()))
                / Math.log1p((double) Math.max(2, actionParams.maxCandidateSinks))
        );
        double routeReduction = predictedRouteReduction(
            sourcePoint,
            targetPoints,
            partition,
            recovered.sinkSiteEvidence
        );
        double criticalSinkBenefit = predictedCriticalSinkBenefit(
            sourcePoint,
            targetPoints,
            partition,
            criticalSinkPoint
        );
        boolean criticalSinkMoved = partition.criticalSinkMovedToReplica();
        int criticalSinkReplicaIndex = partition.criticalSinkReplicaIndex();
        int criticalSinkReplicaGroupSize = partition.criticalSinkReplicaGroupSize();
        double movedSinkFraction = partition.replicaGroupPins.size() / (double) totalSinks;
        double placementQuality = placementTargetQuality(
            design,
            targets,
            partition,
            recovered.sinkSiteEvidence,
            replicaCentroid,
            span
        );
        double controlSafety = 1.0
            - bounded(
                countControlLogicalSinkPins(recovered.logicalPins)
                    / (double) totalSinks
            );
        Map<String, Object> components = new LinkedHashMap<>();
        components.put("fanout_score", roundedScore(fanoutScore));
        components.put("sink_group_balance", roundedScore(balance));
        components.put("critical_sink_separability", roundedScore(separability));
        components.put("predicted_route_span_reduction", roundedScore(routeReduction));
        components.put("critical_sink_driver_distance_reduction", roundedScore(criticalSinkBenefit));
        components.put("critical_sink_moved_to_replica", criticalSinkMoved);
        components.put("critical_sink_replica_index", criticalSinkReplicaIndex);
        components.put("critical_sink_replica_group_sink_count", criticalSinkReplicaGroupSize);
        components.put("moved_sink_fraction", roundedScore(movedSinkFraction));
        components.put("placement_target_quality", roundedScore(placementQuality));
        components.put("control_sink_safety", roundedScore(controlSafety));
        components.put("source_fanout", sourceNet.getFanOut());
        components.put("logical_sink_count", recovered.logicalPins.size());
        components.put("selected_replica_count", targets.size());
        if (recovered.logicalPins.size() > actionParams.maxCandidateSinks) {
            components.put("large_fanout_mode", "bounded_full_partition_proof");
            components.put("large_fanout_full_sink_count", recovered.logicalPins.size());
            components.put("large_fanout_full_sink_proof_cap", largeFanoutFullSinkProofCap(actionParams));
            components.put("large_fanout_moved_sink_count", partition.replicaGroupPins.size());
            components.put("large_fanout_max_replica_group_sink_count", partition.maxReplicaGroupSize());
        }
        components.put("grouped_sink_proof_count", recovered.groupedSinkProofs.size());
        if (!recovered.groupedSinkProofs.isEmpty()) {
            components.put("grouped_sink_proofs", sampleMaps(recovered.groupedSinkProofs, 4));
        }
        components.put("original_group_sink_count", partition.originalGroupPins.size());
        components.put("replica_group_sink_count", partition.replicaGroupPins.size());
        components.put("critical_sink_pin", evidence.sinkPinName);
        if (!targets.isEmpty()) {
            components.put("target_site", targets.get(0).site);
            components.put("target_bel", targets.get(0).bel);
            components.put("target_clock_region", targetClockRegion(design, targets.get(0)));
        }
        components.put("placement_targets", placementTargetMaps(targets));
        components.put(
            "replica_sink_clock_region",
            dominantClockRegion(partition.replicaGroupPins, recovered.sinkSiteEvidence)
        );
        if (assessment != null) {
            components.putAll(assessment.components);
        }
        double dataBoundaryCost = numericComponent(components, "data_boundary_route_cost");
        double controlBoundaryCost = numericComponent(components, "control_boundary_route_cost");
        double averageBoundaryCost = numericComponent(
            components,
            "average_boundary_route_cost_per_replica"
        );
        if (averageBoundaryCost <= 0.0) {
            averageBoundaryCost = bounded((dataBoundaryCost + controlBoundaryCost) / 2.0);
            components.put("average_boundary_route_cost_per_replica",
                roundedScore(averageBoundaryCost));
        }
        double rawTotalBoundaryCost = numericComponent(
            components,
            "raw_total_boundary_route_cost"
        );
        if (rawTotalBoundaryCost <= 0.0) {
            rawTotalBoundaryCost =
                (dataBoundaryCost + controlBoundaryCost) * Math.max(1, targets.size());
            components.put("raw_total_boundary_route_cost",
                roundedMetric(rawTotalBoundaryCost));
        }
        double marginalRouteReductionPerReplica =
            routeReduction / (double) Math.max(1, targets.size());
        double marginalMovedFractionPerReplica =
            movedSinkFraction / (double) Math.max(1, targets.size());
        double replicaCountOverhead = bounded(
            (Math.max(1, targets.size()) - 1.0)
                / (double) Math.max(1, actionParams.maxReplicas)
        );
        double criticalSinkTimingScore = criticalSinkMoved
            ? Math.max(0.20, criticalSinkBenefit)
            : 0.0;
        double boundaryDominance = bounded(averageBoundaryCost - routeReduction);
        double tinyReplicaPenalty = partition.replicaGroupPins.size() < 2 ? 0.08 : 0.0;
        double score = bounded(
            (0.20 * routeReduction)
                + (0.14 * separability)
                + (0.24 * criticalSinkTimingScore)
                + (0.10 * movedSinkFraction)
                + (0.08 * balance)
                + (0.10 * placementQuality)
                + (0.06 * fanoutScore)
                + (0.04 * controlSafety)
                - (0.16 * averageBoundaryCost)
                - (0.08 * boundaryDominance)
                - (0.06 * replicaCountOverhead)
                - tinyReplicaPenalty
        );
        components.put("critical_sink_timing_score", roundedScore(criticalSinkTimingScore));
        components.put("marginal_route_reduction_per_replica",
            roundedScore(marginalRouteReductionPerReplica));
        components.put("marginal_moved_fraction_per_replica",
            roundedScore(marginalMovedFractionPerReplica));
        components.put("replica_count_overhead", roundedScore(replicaCountOverhead));
        components.put("boundary_dominance_over_q_savings", roundedScore(boundaryDominance));
        components.put("tiny_replica_group_penalty", roundedScore(tinyReplicaPenalty));
        components.put("full_topology_score", roundedScore(score));
        return new FfCandidateScore(roundedScore(score), components);
    }

    private static double numericComponent(Map<String, Object> components, String key) {
        Object value = components.get(key);
        if (value instanceof Number number) {
            return number.doubleValue();
        }
        return 0.0;
    }

    private static double predictedRouteReduction(
        SitePoint sourcePoint,
        List<SitePoint> targetPoints,
        SinkPartitionPlan partition,
        Map<String, SinkSiteEvidence> sinkSiteEvidence
    ) {
        if (!sourcePoint.hasValue() || targetPoints.isEmpty()) {
            return 0.0;
        }
        double before = meanDistance(sourcePoint, partition.originalSinkPins, sinkSiteEvidence);
        double afterOriginal = totalDistance(sourcePoint, partition.originalGroupPins, sinkSiteEvidence);
        double afterReplica = 0.0;
        for (int index = 0; index < partition.replicaGroupPinSets.size(); index++) {
            if (index >= targetPoints.size()) {
                return 0.0;
            }
            SitePoint targetPoint = targetPoints.get(index);
            if (!targetPoint.hasValue()) {
                return 0.0;
            }
            afterReplica += totalDistance(
                targetPoint,
                partition.replicaGroupPinSets.get(index),
                sinkSiteEvidence
            );
        }
        double after = (afterOriginal + afterReplica)
            / (double) Math.max(1, partition.originalSinkPins.size());
        if (before <= 0.0) {
            return 0.0;
        }
        return bounded((before - after) / before);
    }

    private static double predictedCriticalSinkBenefit(
        SitePoint sourcePoint,
        List<SitePoint> targetPoints,
        SinkPartitionPlan partition,
        SitePoint criticalSinkPoint
    ) {
        if (!sourcePoint.hasValue() || targetPoints.isEmpty() || !criticalSinkPoint.hasValue()) {
            return 0.0;
        }
        SitePoint targetPoint = null;
        for (int index = 0; index < partition.replicaGroupPinSets.size(); index++) {
            if (partition.replicaGroupPinSets.get(index).contains(partition.criticalSinkPin)
                && index < targetPoints.size()) {
                targetPoint = targetPoints.get(index);
                break;
            }
        }
        if (targetPoint == null || !targetPoint.hasValue()) {
            return 0.0;
        }
        double before = sourcePoint.distanceTo(criticalSinkPoint);
        if (before <= 0.0) {
            return 0.0;
        }
        return bounded((before - targetPoint.distanceTo(criticalSinkPoint)) / before);
    }

    private static double placementTargetQuality(
        Design design,
        List<PlacementTarget> targets,
        SinkPartitionPlan partition,
        Map<String, SinkSiteEvidence> sinkSiteEvidence,
        SiteCentroid replicaCentroid,
        double span
    ) {
        if (targets == null || targets.isEmpty()) {
            return 0.0;
        }
        double weightedScore = 0.0;
        int weightedCount = 0;
        for (int index = 0; index < targets.size(); index++) {
            List<String> pins = index < partition.replicaGroupPinSets.size()
                ? partition.replicaGroupPinSets.get(index)
                : partition.replicaGroupPins;
            SiteCentroid centroid = centroidPoint(pins, sinkSiteEvidence);
            int pinCount = Math.max(1, pins.size());
            if (index < targets.size()) {
                double score = singlePlacementTargetQuality(
                    design,
                    targets.get(index),
                    pins,
                    sinkSiteEvidence,
                    centroid,
                    span
                );
                weightedScore += score * pinCount;
                weightedCount += pinCount;
            }
        }
        return weightedCount <= 0 ? 0.0 : bounded(weightedScore / (double) weightedCount);
    }

    private static double singlePlacementTargetQuality(
        Design design,
        PlacementTarget target,
        List<String> replicaPins,
        Map<String, SinkSiteEvidence> sinkSiteEvidence,
        SiteCentroid replicaCentroid,
        double span
    ) {
        String targetRegion = targetClockRegion(design, target);
        String replicaRegion = dominantClockRegion(replicaPins, sinkSiteEvidence);
        double regionScore = !targetRegion.isEmpty() && targetRegion.equals(replicaRegion) ? 1.0 : 0.0;
        SitePoint targetPoint = SitePoint.fromTarget(design, target);
        double distanceScore = 0.0;
        if (targetPoint.hasValue() && replicaCentroid.hasValue()) {
            distanceScore = 1.0 - bounded(replicaCentroid.distanceTo(targetPoint) / Math.max(1.0, span));
        }
        return bounded((0.65 * regionScore) + (0.35 * distanceScore));
    }

    private static double meanDistance(
        SitePoint point,
        List<String> pins,
        Map<String, SinkSiteEvidence> sinkSiteEvidence
    ) {
        if (pins.isEmpty()) {
            return 0.0;
        }
        return totalDistance(point, pins, sinkSiteEvidence) / (double) pins.size();
    }

    private static double totalDistance(
        SitePoint point,
        List<String> pins,
        Map<String, SinkSiteEvidence> sinkSiteEvidence
    ) {
        if (!point.hasValue()) {
            return 0.0;
        }
        double total = 0.0;
        int count = 0;
        for (String pin : pins) {
            SinkSiteEvidence evidence = sinkSiteEvidence.get(pin);
            if (evidence == null || !evidence.hasCoordinates()) {
                continue;
            }
            total += point.distanceTo(evidence.siteX, evidence.siteY);
            count++;
        }
        return count == 0 ? 0.0 : total;
    }

    private static String dominantClockRegion(
        List<String> pins,
        Map<String, SinkSiteEvidence> sinkSiteEvidence
    ) {
        Map<String, Integer> counts = new LinkedHashMap<>();
        for (String pin : pins) {
            SinkSiteEvidence evidence = sinkSiteEvidence.get(pin);
            if (evidence == null
                || evidence.clockRegion == null
                || evidence.clockRegion.isEmpty()) {
                continue;
            }
            counts.put(evidence.clockRegion, counts.getOrDefault(evidence.clockRegion, 0) + 1);
        }
        String best = "";
        int bestCount = 0;
        for (Map.Entry<String, Integer> entry : counts.entrySet()) {
            if (entry.getValue() > bestCount) {
                best = entry.getKey();
                bestCount = entry.getValue();
            }
        }
        return best;
    }

    private static SiteCentroid centroidPoint(
        List<String> pins,
        Map<String, SinkSiteEvidence> sinkSiteEvidence
    ) {
        double xSum = 0.0;
        double ySum = 0.0;
        int count = 0;
        for (String pin : pins) {
            SinkSiteEvidence evidence = sinkSiteEvidence.get(pin);
            if (evidence == null || !evidence.hasCoordinates()) {
                continue;
            }
            xSum += evidence.siteX;
            ySum += evidence.siteY;
            count++;
        }
        return count == 0
            ? SiteCentroid.empty()
            : new SiteCentroid(xSum / count, ySum / count);
    }

    private static double sinkBoundingSpan(Collection<SinkSiteEvidence> sinkSiteEvidence) {
        int minX = Integer.MAX_VALUE;
        int minY = Integer.MAX_VALUE;
        int maxX = Integer.MIN_VALUE;
        int maxY = Integer.MIN_VALUE;
        int count = 0;
        for (SinkSiteEvidence evidence : sinkSiteEvidence) {
            if (evidence == null || !evidence.hasCoordinates()) {
                continue;
            }
            minX = Math.min(minX, evidence.siteX);
            minY = Math.min(minY, evidence.siteY);
            maxX = Math.max(maxX, evidence.siteX);
            maxY = Math.max(maxY, evidence.siteY);
            count++;
        }
        if (count < 2) {
            return 1.0;
        }
        return Math.max(1.0, (double) ((maxX - minX) + (maxY - minY)));
    }

    private static String targetClockRegion(Design design, PlacementTarget target) {
        Site site = target == null ? null : target.resolveSite(design);
        return siteClockRegion(site);
    }

    private static String siteClockRegion(Site site) {
        return site == null || site.getClockRegion() == null
            ? ""
            : String.valueOf(site.getClockRegion());
    }

    private static double bounded(double value) {
        if (!Double.isFinite(value)) {
            return 0.0;
        }
        return Math.max(0.0, Math.min(1.0, value));
    }

    private static double roundedScore(double value) {
        return Math.round(bounded(value) * 1000000.0) / 1000000.0;
    }

    private static double roundedMetric(double value) {
        if (!Double.isFinite(value)) {
            return 0.0;
        }
        return Math.round(Math.max(0.0, value) * 1000000.0) / 1000000.0;
    }

    private static PlacementTarget findEmptyLutPlacementTarget(
        Design design,
        Cell sourceCell,
        int searchRadius
    ) {
        return findEmptyCompatiblePlacementTarget(
            design,
            sourceCell,
            searchRadius,
            true,
            "replica_0",
            Set.of()
        );
    }

    private static List<PlacementTarget> findEmptyLutPlacementTargetsForCone(
        Design design,
        List<Cell> coneCells,
        int searchRadius,
        boolean onlyUseEmptySites
    ) {
        List<PlacementTarget> targets = new ArrayList<>();
        Set<String> reserved = new LinkedHashSet<>();
        for (int index = 0; index < coneCells.size(); index++) {
            Cell coneCell = coneCells.get(index);
            PlacementTarget target = findEmptyCompatiblePlacementTarget(
                design,
                coneCell,
                searchRadius,
                onlyUseEmptySites,
                "cone_cell_" + index,
                reserved
            );
            if (target == null) {
                return targets;
            }
            target = target.forSourceCell(coneCell.getName());
            targets.add(target);
            reserved.add(target.placementKey());
        }
        return targets;
    }

    private static PlacementTarget findEmptyFlipFlopPlacementTarget(
        Design design,
        Cell sourceCell,
        int searchRadius,
        boolean onlyUseEmptySites
    ) {
        return findEmptyCompatiblePlacementTarget(
            design,
            sourceCell,
            searchRadius,
            onlyUseEmptySites,
            "replica_0",
            Set.of()
        );
    }

    private static PlacementTarget findEmptyCompatiblePlacementTarget(
        Design design,
        Cell sourceCell,
        int searchRadius,
        boolean onlyUseEmptySites,
        String replicaId,
        Set<String> reservedPlacements
    ) {
        Site sourceSite = sourceCell.getSite();
        if (sourceSite == null) {
            return null;
        }
        Map<SiteTypeEnum, Set<String>> compatiblePlacements =
            compatiblePlacementsForPhysicalFamily(design, sourceCell);
        for (int radius = 0; radius <= searchRadius; radius++) {
            for (int dx = -radius; dx <= radius; dx++) {
                for (int dy = -radius; dy <= radius; dy++) {
                    if (Math.abs(dx) != radius && Math.abs(dy) != radius) {
                        continue;
                    }
                    Site candidateSite = sourceSite.getNeighborSite(dx, dy);
                    if (candidateSite == null || candidateSite.equals(sourceSite)) {
                        continue;
                    }
                    Set<String> compatibleBels = compatiblePlacements.get(
                        candidateSite.getSiteTypeEnum()
                    );
                    if (
                        (compatibleBels == null || compatibleBels.isEmpty())
                            && sourceCell.getBELName() != null
                            && samePlacementFamily(sourceSite, candidateSite)
                    ) {
                        compatibleBels = Set.of(sourceCell.getBELName());
                    }
                    if (compatibleBels == null || compatibleBels.isEmpty()) {
                        continue;
                    }
                    for (String belName : compatibleBels) {
                        PlacementTarget target = new PlacementTarget(replicaId, candidateSite.getName(), belName);
                        if (
                            !reservedPlacements.contains(target.placementKey())
                                && target.isUsableFor(design, onlyUseEmptySites)
                        ) {
                            return target;
                        }
                    }
                }
            }
        }
        return null;
    }

    private static boolean samePlacementFamily(Site sourceSite, Site candidateSite) {
        if (sourceSite == null || candidateSite == null) {
            return false;
        }
        if (sourceSite.getSiteTypeEnum() == candidateSite.getSiteTypeEnum()) {
            return true;
        }
        return isFabricSliceSite(sourceSite) && isFabricSliceSite(candidateSite);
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

    private static Map<String, Object> replicationCertificate(
        String candidateId,
        int iteration,
        String actionId,
        String presetRef,
        ReplicationActionParams actionParams,
        CheckpointIdentityRequest sourceIdentity,
        DcpStore.CheckpointState candidateState,
        ReplicationApplyPlan plan,
        ReplicationChangeSet changes,
        String planDigest,
        RwRouteRepairEvidence rwRouteRepair
    ) {
        Map<String, Object> certificate = new LinkedHashMap<>();
        certificate.put("schema_version", 1);
        certificate.put("certificate_kind", "clustered_replication_v1");
        certificate.put("replication_type", plan.replicationType);
        certificate.put("candidate_id", candidateId);
        certificate.put("iteration", iteration);
        certificate.put("action_id", actionId);
        certificate.put("preset_ref", presetRef);
        certificate.put("action_params", actionParams.toMap());
        certificate.put("selected_planner_caps", actionParams.toMap());
        certificate.put("selected_actual_values", changes.selectedActualValues(plan));
        certificate.put("cluster_policy", actionParams.clusterPolicy);
        certificate.put("cluster_reason_tags", plan.reasonTags());
        certificate.put("source_checkpoint_identity", sourceIdentity.toMap());
        certificate.put("candidate_checkpoint_identity", candidateIdentityMap(candidateState));
        certificate.put("source_object", plan.sourceObject(changes));
        certificate.put("original_sinks", changes.originalSinks());
        certificate.put("sink_partition", changes.sinkPartition());
        certificate.put("replica_map", changes.replicaMap(plan));
        certificate.put("preserved_boundary_pins", changes.preservedBoundaryPins(plan));
        certificate.put("changed_objects", changes.changedObjects());
        certificate.put("vivado_repair_scope", changes.repairScope(actionParams.repairMode));
        Map<String, Object> workerEvidence = new LinkedHashMap<>();
        workerEvidence.put("method", changes.workerMethod);
        workerEvidence.put("worker_version", "p6-seam5-rw-worker");
        workerEvidence.put("plan_digest", planDigest);
        workerEvidence.put("proof_stages", changes.proofStages(plan, actionParams, rwRouteRepair));
        certificate.put("worker_evidence", workerEvidence);
        certificate.put("variant_proof", changes.variantProof());
        certificate.put("certificate_digest", replicationCertificateDigest(certificate));
        return certificate;
    }

    private static Map<String, Object> candidateIdentityMap(DcpStore.CheckpointState state) {
        Map<String, Object> identity = new LinkedHashMap<>();
        identity.put("path", state.path());
        identity.put("byte_count", state.byteCount());
        identity.put("sha256", state.sha256());
        return identity;
    }

    private static String replicationCertificateDigest(Map<String, Object> certificate) {
        Map<String, Object> semantic = new LinkedHashMap<>();
        for (Map.Entry<String, Object> entry : certificate.entrySet()) {
            if (!entry.getKey().equals("certificate_digest")) {
                semantic.put(entry.getKey(), entry.getValue());
            }
        }
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            byte[] bytes = digest.digest(
                jsonValue(semantic, true).getBytes(StandardCharsets.UTF_8)
            );
            StringBuilder builder = new StringBuilder("replication-certificate-sha256:");
            for (byte value : bytes) {
                builder.append(String.format("%02x", value));
            }
            return builder.toString();
        } catch (NoSuchAlgorithmException exc) {
            throw new IllegalStateException("SHA-256 is unavailable", exc);
        }
    }

    private static String replicationPlanDigest(String planJson) {
        Object parsed = SimpleJsonParser.parse(planJson);
        if (!(parsed instanceof Map<?, ?> parsedMap)) {
            throw new IllegalArgumentException("replication_plan must be a JSON object");
        }
        Map<String, Object> semantic = new LinkedHashMap<>();
        for (Map.Entry<?, ?> entry : parsedMap.entrySet()) {
            String key = String.valueOf(entry.getKey());
            if (!key.equals("plan_digest") && !key.equals("scope_digest")) {
                semantic.put(key, entry.getValue());
            }
        }
        return prefixedSha256("replication-plan-sha256", semantic);
    }

    private static String prefixedSha256(String prefix, Map<String, Object> semantic) {
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            byte[] bytes = digest.digest(
                jsonValue(semantic, true).getBytes(StandardCharsets.UTF_8)
            );
            StringBuilder builder = new StringBuilder(prefix + ":");
            for (byte value : bytes) {
                builder.append(String.format("%02x", value));
            }
            return builder.toString();
        } catch (NoSuchAlgorithmException exc) {
            throw new IllegalStateException("SHA-256 is unavailable", exc);
        }
    }

    private static String jsonValue(Object value, boolean sortKeys) {
        if (value == null) {
            return "null";
        }
        if (value instanceof String stringValue) {
            return "\"" + jsonString(stringValue) + "\"";
        }
        if (value instanceof Boolean booleanValue) {
            return booleanValue ? "true" : "false";
        }
        if (value instanceof Integer || value instanceof Long) {
            return value.toString();
        }
        if (value instanceof Float floatValue) {
            if (!Float.isFinite(floatValue)) {
                throw new IllegalArgumentException("Cannot encode non-finite JSON number");
            }
            return value.toString();
        }
        if (value instanceof Double doubleValue) {
            if (!Double.isFinite(doubleValue)) {
                throw new IllegalArgumentException("Cannot encode non-finite JSON number");
            }
            return value.toString();
        }
        if (value instanceof Map<?, ?> mapValue) {
            Map<String, Object> normalized = new LinkedHashMap<>();
            for (Map.Entry<?, ?> entry : mapValue.entrySet()) {
                normalized.put(String.valueOf(entry.getKey()), entry.getValue());
            }
            Collection<Map.Entry<String, Object>> entries = normalized.entrySet();
            if (sortKeys) {
                entries = new TreeMap<>(normalized).entrySet();
            }
            StringBuilder builder = new StringBuilder("{");
            int index = 0;
            for (Map.Entry<String, Object> entry : entries) {
                if (index > 0) {
                    builder.append(',');
                }
                builder.append('"')
                    .append(jsonString(entry.getKey()))
                    .append("\":")
                    .append(jsonValue(entry.getValue(), sortKeys));
                index++;
            }
            builder.append('}');
            return builder.toString();
        }
        if (value instanceof Iterable<?> iterableValue) {
            StringBuilder builder = new StringBuilder("[");
            int index = 0;
            for (Object item : iterableValue) {
                if (index > 0) {
                    builder.append(',');
                }
                builder.append(jsonValue(item, sortKeys));
                index++;
            }
            builder.append(']');
            return builder.toString();
        }
        throw new IllegalArgumentException("Unsupported JSON value: " + value.getClass().getName());
    }

    private static Map<String, Object> optionalObjectMapField(String json, String key) {
        String objectJson = JsonSupport.optionalObjectField(json, key);
        if (objectJson.isEmpty()) {
            return Map.of();
        }
        Object parsed = SimpleJsonParser.parse(objectJson);
        if (!(parsed instanceof Map<?, ?> parsedMap)) {
            return Map.of();
        }
        Map<String, Object> values = new LinkedHashMap<>();
        for (Map.Entry<?, ?> entry : parsedMap.entrySet()) {
            if (entry.getKey() instanceof String name) {
                values.put(name, entry.getValue());
            }
        }
        return values;
    }

    private static final class SimpleJsonParser {
        private final String json;
        private int index;

        private SimpleJsonParser(String json) {
            this.json = json;
        }

        private static Object parse(String json) {
            SimpleJsonParser parser = new SimpleJsonParser(json);
            Object value = parser.parseValue();
            parser.skipWhitespace();
            if (parser.index != parser.json.length()) {
                throw new IllegalArgumentException("replication_plan has trailing JSON content");
            }
            return value;
        }

        private Object parseValue() {
            skipWhitespace();
            if (index >= json.length()) {
                throw new IllegalArgumentException("replication_plan JSON is incomplete");
            }
            char ch = json.charAt(index);
            if (ch == '{') {
                return parseObject();
            }
            if (ch == '[') {
                return parseArray();
            }
            if (ch == '"') {
                return parseString();
            }
            if (json.startsWith("true", index)) {
                index += 4;
                return Boolean.TRUE;
            }
            if (json.startsWith("false", index)) {
                index += 5;
                return Boolean.FALSE;
            }
            if (json.startsWith("null", index)) {
                index += 4;
                return null;
            }
            return parseNumber();
        }

        private Map<String, Object> parseObject() {
            expect('{');
            Map<String, Object> values = new LinkedHashMap<>();
            skipWhitespace();
            if (consume('}')) {
                return values;
            }
            while (true) {
                skipWhitespace();
                if (index >= json.length() || json.charAt(index) != '"') {
                    throw new IllegalArgumentException("replication_plan object key must be a string");
                }
                String key = parseString();
                skipWhitespace();
                expect(':');
                values.put(key, parseValue());
                skipWhitespace();
                if (consume('}')) {
                    return values;
                }
                expect(',');
            }
        }

        private List<Object> parseArray() {
            expect('[');
            List<Object> values = new ArrayList<>();
            skipWhitespace();
            if (consume(']')) {
                return values;
            }
            while (true) {
                values.add(parseValue());
                skipWhitespace();
                if (consume(']')) {
                    return values;
                }
                expect(',');
            }
        }

        private String parseString() {
            expect('"');
            StringBuilder builder = new StringBuilder();
            while (index < json.length()) {
                char ch = json.charAt(index++);
                if (ch == '"') {
                    return builder.toString();
                }
                if (ch != '\\') {
                    builder.append(ch);
                    continue;
                }
                if (index >= json.length()) {
                    throw new IllegalArgumentException("replication_plan string escape is incomplete");
                }
                char escaped = json.charAt(index++);
                switch (escaped) {
                    case '"':
                    case '\\':
                    case '/':
                        builder.append(escaped);
                        break;
                    case 'b':
                        builder.append('\b');
                        break;
                    case 'f':
                        builder.append('\f');
                        break;
                    case 'n':
                        builder.append('\n');
                        break;
                    case 'r':
                        builder.append('\r');
                        break;
                    case 't':
                        builder.append('\t');
                        break;
                    case 'u':
                        builder.append(parseUnicodeEscape());
                        break;
                    default:
                        throw new IllegalArgumentException("replication_plan string escape is invalid");
                }
            }
            throw new IllegalArgumentException("replication_plan string is unterminated");
        }

        private char parseUnicodeEscape() {
            if (index + 4 > json.length()) {
                throw new IllegalArgumentException("replication_plan unicode escape is incomplete");
            }
            String hex = json.substring(index, index + 4);
            index += 4;
            try {
                return (char) Integer.parseInt(hex, 16);
            } catch (NumberFormatException exc) {
                throw new IllegalArgumentException("replication_plan unicode escape is invalid");
            }
        }

        private Number parseNumber() {
            int start = index;
            if (index < json.length() && json.charAt(index) == '-') {
                index++;
            }
            while (index < json.length() && Character.isDigit(json.charAt(index))) {
                index++;
            }
            boolean floating = false;
            if (index < json.length() && json.charAt(index) == '.') {
                floating = true;
                index++;
                while (index < json.length() && Character.isDigit(json.charAt(index))) {
                    index++;
                }
            }
            if (
                index < json.length()
                    && (json.charAt(index) == 'e' || json.charAt(index) == 'E')
            ) {
                floating = true;
                index++;
                if (
                    index < json.length()
                        && (json.charAt(index) == '+' || json.charAt(index) == '-')
                ) {
                    index++;
                }
                while (index < json.length() && Character.isDigit(json.charAt(index))) {
                    index++;
                }
            }
            if (start == index) {
                throw new IllegalArgumentException("replication_plan number is invalid");
            }
            String token = json.substring(start, index);
            try {
                if (floating) {
                    return Double.valueOf(token);
                }
                return Long.valueOf(token);
            } catch (NumberFormatException exc) {
                throw new IllegalArgumentException("replication_plan number is invalid");
            }
        }

        private void skipWhitespace() {
            while (index < json.length() && Character.isWhitespace(json.charAt(index))) {
                index++;
            }
        }

        private boolean consume(char expected) {
            if (index < json.length() && json.charAt(index) == expected) {
                index++;
                return true;
            }
            return false;
        }

        private void expect(char expected) {
            if (index >= json.length() || json.charAt(index) != expected) {
                throw new IllegalArgumentException(
                    "replication_plan JSON expected '" + expected + "'"
                );
            }
            index++;
        }
    }

    private static String jsonString(String value) {
        StringBuilder builder = new StringBuilder();
        for (int index = 0; index < value.length(); index++) {
            char ch = value.charAt(index);
            switch (ch) {
                case '\\':
                    builder.append("\\\\");
                    break;
                case '"':
                    builder.append("\\\"");
                    break;
                case '\n':
                    builder.append("\\n");
                    break;
                case '\r':
                    builder.append("\\r");
                    break;
                case '\t':
                    builder.append("\\t");
                    break;
                default:
                    if (ch < 0x20) {
                        builder.append(String.format("\\u%04x", (int) ch));
                    } else {
                        builder.append(ch);
                    }
                    break;
            }
        }
        return builder.toString();
    }

    private static String error(String reason, String message) {
        return error(reason, message, "");
    }

    private static String error(String reason, String message, String extraFields) {
        return "\"status\":\"error\""
            + ",\"rejection_reason\":\"" + JsonSupport.escape(reason) + "\""
            + ",\"message\":\"" + JsonSupport.escape(message) + "\""
            + (extraFields.isEmpty() ? "" : "," + extraFields);
    }

    private static final class ReplicationActionParams {
        private final List<String> allowedReplicationTypes;
        private final int maxCandidateObjects;
        private final int maxPathsScanned;
        private final int maxCandidateSinks;
        private final int maxSinkGroups;
        private final int maxReplicas;
        private final int maxConeCells;
        private final int maxConeDepth;
        private final int maxChangedCells;
        private final int maxChangedNets;
        private final int placementSearchRadiusTiles;
        private final String clusterPolicy;
        private final boolean onlyUseEmptySites;
        private final String repairMode;
        private final int timeoutSec;

        private ReplicationActionParams(
            List<String> allowedReplicationTypes,
            int maxCandidateObjects,
            int maxPathsScanned,
            int maxCandidateSinks,
            int maxSinkGroups,
            int maxReplicas,
            int maxConeCells,
            int maxConeDepth,
            int maxChangedCells,
            int maxChangedNets,
            int placementSearchRadiusTiles,
            String clusterPolicy,
            boolean onlyUseEmptySites,
            String repairMode,
            int timeoutSec
        ) {
            this.allowedReplicationTypes = allowedReplicationTypes;
            this.maxCandidateObjects = maxCandidateObjects;
            this.maxPathsScanned = maxPathsScanned;
            this.maxCandidateSinks = maxCandidateSinks;
            this.maxSinkGroups = maxSinkGroups;
            this.maxReplicas = maxReplicas;
            this.maxConeCells = maxConeCells;
            this.maxConeDepth = maxConeDepth;
            this.maxChangedCells = maxChangedCells;
            this.maxChangedNets = maxChangedNets;
            this.placementSearchRadiusTiles = placementSearchRadiusTiles;
            this.clusterPolicy = clusterPolicy;
            this.onlyUseEmptySites = onlyUseEmptySites;
            this.repairMode = repairMode;
            this.timeoutSec = timeoutSec;
        }

        private static ReplicationActionParams fromJson(String json) {
            return new ReplicationActionParams(
                JsonSupport.stringArrayField(json, "allowed_replication_types"),
                JsonSupport.requiredIntField(json, "max_candidate_objects"),
                JsonSupport.requiredIntField(json, "max_paths_scanned"),
                JsonSupport.requiredIntField(json, "max_candidate_sinks"),
                JsonSupport.requiredIntField(json, "max_sink_groups"),
                JsonSupport.requiredIntField(json, "max_replicas"),
                JsonSupport.requiredIntField(json, "max_cone_cells"),
                JsonSupport.requiredIntField(json, "max_cone_depth"),
                JsonSupport.requiredIntField(json, "max_changed_cells"),
                JsonSupport.requiredIntField(json, "max_changed_nets"),
                JsonSupport.requiredIntField(json, "placement_search_radius_tiles"),
                JsonSupport.requiredStringField(json, "cluster_policy"),
                JsonSupport.requiredBooleanField(json, "only_use_empty_sites"),
                JsonSupport.requiredStringField(json, "repair_mode"),
                JsonSupport.requiredIntField(json, "timeout_sec")
            );
        }

        private Map<String, Object> toMap() {
            Map<String, Object> values = new LinkedHashMap<>();
            values.put("allowed_replication_types", allowedReplicationTypes);
            values.put("max_candidate_objects", maxCandidateObjects);
            values.put("max_paths_scanned", maxPathsScanned);
            values.put("max_candidate_sinks", maxCandidateSinks);
            values.put("max_sink_groups", maxSinkGroups);
            values.put("max_replicas", maxReplicas);
            values.put("max_cone_cells", maxConeCells);
            values.put("max_cone_depth", maxConeDepth);
            values.put("max_changed_cells", maxChangedCells);
            values.put("max_changed_nets", maxChangedNets);
            values.put("placement_search_radius_tiles", placementSearchRadiusTiles);
            values.put("cluster_policy", clusterPolicy);
            values.put("only_use_empty_sites", onlyUseEmptySites);
            values.put("repair_mode", repairMode);
            values.put("timeout_sec", timeoutSec);
            return values;
        }

        private boolean sameSemantics(ReplicationActionParams other) {
            return other != null && toMap().equals(other.toMap());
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
            if (selectedReplicaCount < 0) {
                return "selected_replica_count is invalid for replication_type";
            }
            if (
                replicationType.equals(EQUIVALENT_DRIVER_REWIRE)
                    && selectedReplicaCount != 0
            ) {
                return "selected_replica_count must be zero for equivalent-driver rewire";
            }
            if (
                !replicationType.equals(EQUIVALENT_DRIVER_REWIRE)
                    && selectedReplicaCount <= 0
            ) {
                return "selected_replica_count must be positive for clone replication";
            }
            return null;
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
            if (!declaredConeCells.isEmpty()) {
                if (declaredConeCells.size() != declaredConeCellCount) {
                    return "short-cone cone_cells length must match cone_cell_count";
                }
                if (!declaredConeCells.contains(sourceCellName)) {
                    return "short-cone cone_cells must include cone_root";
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
            if (actualOriginalSinkPins.isEmpty()) {
                return "source-net sink set is empty";
            }
            Set<String> expected = new LinkedHashSet<>(actualOriginalSinkPins);
            if (expected.size() != actualOriginalSinkPins.size()) {
                return "source-net sink set contains duplicate logical pins";
            }
            if (!new LinkedHashSet<>(originalSinkPins).equals(expected)) {
                return "plan original sink evidence must match the pre-mutation source-net sink set";
            }
            Set<String> seen = new LinkedHashSet<>();
            Set<String> duplicates = new LinkedHashSet<>();
            for (SinkGroup group : sinkGroups) {
                if (group.sinkPins.isEmpty()) {
                    return "sink cluster is empty: " + group.groupId;
                }
                for (String pin : group.sinkPins) {
                    if (seen.contains(pin)) {
                        duplicates.add(pin);
                    }
                    seen.add(pin);
                }
            }
            if (!duplicates.isEmpty()) {
                return "sink partition contains duplicate sinks";
            }
            if (!seen.equals(expected)) {
                return "sink partition must cover every pre-mutation source-net sink exactly once";
            }
            return null;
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

    private static final class SinkGroup {
        private final String groupId;
        private final List<String> sinkPins;

        private SinkGroup(String groupId, List<String> sinkPins) {
            this.groupId = groupId;
            this.sinkPins = sinkPins;
        }

        private static SinkGroup fromJson(String json, int index) {
            String groupId = JsonSupport.optionalStringField(json, "cluster_id");
            if (groupId.isEmpty()) {
                groupId = JsonSupport.optionalStringField(json, "group_id");
            }
            if (groupId.isEmpty()) {
                groupId = index == 0 ? "original" : "replica_" + (index - 1);
            }
            List<String> pins;
            if (!JsonSupport.optionalArrayField(json, "sink_pins").isEmpty()) {
                pins = JsonSupport.stringArrayField(json, "sink_pins");
            } else {
                pins = JsonSupport.stringArrayField(json, "sink_logical_pins");
            }
            return new SinkGroup(groupId, uniqueStrings(pins));
        }
    }

    private static final class PlacementTarget {
        private final String replicaId;
        private final String site;
        private final String bel;
        private final String sourceCell;

        private PlacementTarget(String replicaId, String site, String bel) {
            this(replicaId, site, bel, "");
        }

        private PlacementTarget(String replicaId, String site, String bel, String sourceCell) {
            this.replicaId = replicaId;
            this.site = site;
            this.bel = bel;
            this.sourceCell = sourceCell == null ? "" : sourceCell;
        }

        private static PlacementTarget fromJson(String json, int index) {
            String replicaId = JsonSupport.optionalStringField(json, "replica_id");
            if (replicaId.isEmpty()) {
                replicaId = "replica_" + index;
            }
            return new PlacementTarget(
                replicaId,
                JsonSupport.requiredStringField(json, "site"),
                JsonSupport.requiredStringField(json, "bel"),
                JsonSupport.optionalStringField(json, "source_cell")
            );
        }

        private PlacementTarget forSourceCell(String sourceCell) {
            return new PlacementTarget(replicaId, site, bel, sourceCell);
        }

        private Site resolveSite(Design design) {
            return design.getDevice().getSite(site);
        }

        private BEL resolveBel(Design design) {
            Site resolvedSite = resolveSite(design);
            return resolvedSite == null ? null : resolvedSite.getBEL(bel);
        }

        private boolean isUsableFor(Design design, boolean onlyUseEmptySites) {
            Site resolvedSite = resolveSite(design);
            BEL resolvedBel = resolveBel(design);
            if (resolvedSite == null || resolvedBel == null) {
                return false;
            }
            SiteInst siteInst = design.getSiteInstFromSite(resolvedSite);
            if (siteInst == null) {
                return true;
            }
            if (onlyUseEmptySites && !siteInst.getCells().isEmpty()) {
                return false;
            }
            return siteInst.getCell(resolvedBel) == null;
        }

        private String placementKey() {
            return site + "/" + bel;
        }

        private Map<String, Object> toMap() {
            return toMap(replicaId);
        }

        private Map<String, Object> toMap(String actualReplicaId) {
            Map<String, Object> values = new LinkedHashMap<>();
            values.put("replica_id", actualReplicaId);
            if (!sourceCell.isEmpty()) {
                values.put("source_cell", sourceCell);
            }
            values.put("site", site);
            values.put("bel", bel);
            return values;
        }
    }

    private static final class SinkPartitionPlan {
        private final List<String> originalSinkPins;
        private final List<String> originalGroupPins;
        private final List<String> replicaGroupPins;
        private final List<List<String>> replicaGroupPinSets;
        private final Map<String, SinkSiteEvidence> sinkSiteEvidence;
        private final String criticalSinkPin;
        private final String clusterPolicy;

        private SinkPartitionPlan(
            List<String> originalSinkPins,
            List<String> originalGroupPins,
            List<List<String>> replicaGroupPinSets,
            Map<String, SinkSiteEvidence> sinkSiteEvidence,
            String criticalSinkPin,
            String clusterPolicy
        ) {
            this.originalSinkPins = originalSinkPins;
            this.originalGroupPins = originalGroupPins;
            this.replicaGroupPinSets = copyReplicaGroupPinSets(replicaGroupPinSets);
            this.replicaGroupPins = flattenReplicaGroupPinSets(this.replicaGroupPinSets);
            this.sinkSiteEvidence = new LinkedHashMap<>(sinkSiteEvidence);
            this.criticalSinkPin = criticalSinkPin;
            this.clusterPolicy = clusterPolicy;
        }

        private static SinkPartitionPlan timingRegionBalanced(
            RecoveredSinkSet recovered,
            String requestedCriticalSinkPin,
            String clusterPolicy
        ) {
            List<String> all = uniqueStrings(recovered.logicalPins);
            String selected = all.contains(requestedCriticalSinkPin)
                ? requestedCriticalSinkPin
                : all.get(all.size() - 1);
            SinkSiteEvidence selectedEvidence = recovered.sinkSiteEvidence.get(selected);
            String selectedRegion = selectedEvidence == null ? "" : selectedEvidence.clockRegion;
            List<String> original = new ArrayList<>();
            List<String> replica = new ArrayList<>();
            for (String pin : all) {
                SinkSiteEvidence evidence = recovered.sinkSiteEvidence.get(pin);
                boolean sameRegion = selectedRegion != null
                    && !selectedRegion.isEmpty()
                    && evidence != null
                    && selectedRegion.equals(evidence.clockRegion);
                if (pin.equals(selected) || sameRegion) {
                    replica.add(pin);
                } else {
                    original.add(pin);
                }
            }
            if (original.isEmpty() && !replica.isEmpty()) {
                int fallbackIndex = 0;
                for (int index = 0; index < replica.size(); index++) {
                    if (!replica.get(index).equals(selected)) {
                        fallbackIndex = index;
                        break;
                    }
                }
                original.add(replica.remove(fallbackIndex));
            }
            if (replica.isEmpty() && !original.isEmpty()) {
                replica.add(selected);
                original.remove(selected);
            }
            return new SinkPartitionPlan(
                all,
                original,
                List.of(replica),
                recovered.sinkSiteEvidence,
                selected,
                clusterPolicy
            );
        }

        private static List<SinkPartitionPlan> ffCandidatePartitions(
            RecoveredSinkSet recovered,
            String requestedCriticalSinkPin,
            String clusterPolicy,
            int maxReplicaCount,
            int maxPartitions
        ) {
            return ffCandidatePartitions(
                recovered,
                requestedCriticalSinkPin,
                clusterPolicy,
                maxReplicaCount,
                maxPartitions,
                null
            );
        }

        private static List<SinkPartitionPlan> ffCandidatePartitions(
            RecoveredSinkSet recovered,
            String requestedCriticalSinkPin,
            String clusterPolicy,
            int maxReplicaCount,
            int maxPartitions,
            Cell sourceCell
        ) {
            if (maxPartitions <= 0) {
                return List.of();
            }
            int replicaLimit = Math.max(1, maxReplicaCount);
            List<SinkPartitionPlan> candidates = new ArrayList<>();
            addUniquePartition(
                candidates,
                timingRegionBalanced(recovered, requestedCriticalSinkPin, clusterPolicy),
                maxPartitions
            );
            for (SinkPartitionPlan regionPartition : clockRegionReplicaPartitions(
                recovered,
                requestedCriticalSinkPin,
                clusterPolicy,
                replicaLimit,
                sourceCell
            )) {
                addUniquePartition(candidates, regionPartition, maxPartitions);
                if (candidates.size() >= maxPartitions) {
                    return candidates;
                }
            }
            List<String> all = uniqueStrings(recovered.logicalPins);
            if (all.size() < 2 || candidates.size() >= maxPartitions) {
                return candidates;
            }
            String selected = all.contains(requestedCriticalSinkPin)
                ? requestedCriticalSinkPin
                : all.get(all.size() - 1);
            SinkSiteEvidence selectedEvidence = recovered.sinkSiteEvidence.get(selected);
            List<String> byDistance = new ArrayList<>();
            for (String pin : all) {
                if (!pin.equals(selected)) {
                    byDistance.add(pin);
                }
            }
            byDistance.sort((left, right) -> {
                double leftDistance = sinkDistanceFrom(selectedEvidence, recovered.sinkSiteEvidence.get(left));
                double rightDistance = sinkDistanceFrom(selectedEvidence, recovered.sinkSiteEvidence.get(right));
                int distanceCompare = Double.compare(leftDistance, rightDistance);
                return distanceCompare != 0 ? distanceCompare : left.compareTo(right);
            });
            int maxNearestReplicaSize = Math.min(
                all.size() - 1,
                Math.max(1, recovered.logicalPins.size() / Math.max(1, replicaLimit))
            );
            for (int desiredSize = 1; desiredSize <= maxNearestReplicaSize; desiredSize++) {
                if (candidates.size() >= maxPartitions) {
                    break;
                }
                int replicaSize = desiredSize;
                if (replicaSize < 1) {
                    continue;
                }
                List<String> replica = new ArrayList<>();
                replica.add(selected);
                for (String pin : byDistance) {
                    if (replica.size() >= replicaSize) {
                        break;
                    }
                    replica.add(pin);
                }
                List<String> original = new ArrayList<>();
                for (String pin : all) {
                    if (!replica.contains(pin)) {
                        original.add(pin);
                    }
                }
                if (original.isEmpty() || replica.isEmpty()) {
                    continue;
                }
                addUniquePartition(
                    candidates,
                    new SinkPartitionPlan(
                        all,
                        original,
                        List.of(replica),
                        recovered.sinkSiteEvidence,
                        selected,
                        clusterPolicy
                    ),
                    maxPartitions
                );
            }
            return candidates;
        }

        private static List<SinkPartitionPlan> clockRegionReplicaPartitions(
            RecoveredSinkSet recovered,
            String requestedCriticalSinkPin,
            String clusterPolicy,
            int maxReplicaCount,
            Cell sourceCell
        ) {
            List<String> all = uniqueStrings(recovered.logicalPins);
            if (all.size() < 2 || maxReplicaCount <= 0) {
                return List.of();
            }
            Map<String, List<String>> pinsByRegion = new LinkedHashMap<>();
            for (String pin : all) {
                SinkSiteEvidence evidence = recovered.sinkSiteEvidence.get(pin);
                String key = sinkClusterKey(evidence);
                pinsByRegion.computeIfAbsent(key, ignored -> new ArrayList<>()).add(pin);
            }
            if (pinsByRegion.size() < 2) {
                return List.of();
            }
            SitePoint sourcePoint = SitePoint.fromCell(sourceCell);
            String originalKey = closestClusterKeyToSource(pinsByRegion, recovered, sourcePoint);
            String selected = all.contains(requestedCriticalSinkPin)
                ? requestedCriticalSinkPin
                : all.get(all.size() - 1);
            List<Map.Entry<String, List<String>>> replicaEntries = new ArrayList<>();
            for (Map.Entry<String, List<String>> entry : pinsByRegion.entrySet()) {
                if (!entry.getKey().equals(originalKey)) {
                    replicaEntries.add(entry);
                }
            }
            replicaEntries.sort((left, right) -> {
                boolean leftCritical = left.getValue().contains(selected);
                boolean rightCritical = right.getValue().contains(selected);
                if (leftCritical != rightCritical) {
                    return leftCritical ? -1 : 1;
                }
                double leftDistance = clusterDistanceFromSource(left.getValue(), recovered, sourcePoint);
                double rightDistance = clusterDistanceFromSource(right.getValue(), recovered, sourcePoint);
                int distanceCompare = Double.compare(rightDistance, leftDistance);
                if (distanceCompare != 0) {
                    return distanceCompare;
                }
                int sizeCompare = Integer.compare(right.getValue().size(), left.getValue().size());
                return sizeCompare != 0 ? sizeCompare : left.getKey().compareTo(right.getKey());
            });
            List<SinkPartitionPlan> partitions = new ArrayList<>();
            int replicaLimit = Math.min(maxReplicaCount, replicaEntries.size());
            for (int replicaCount = 1; replicaCount <= replicaLimit; replicaCount++) {
                List<List<String>> replicaGroups = new ArrayList<>();
                Set<String> moved = new LinkedHashSet<>();
                for (int index = 0; index < replicaCount; index++) {
                    List<String> group = uniqueStrings(replicaEntries.get(index).getValue());
                    replicaGroups.add(group);
                    moved.addAll(group);
                }
                List<String> original = new ArrayList<>();
                for (String pin : all) {
                    if (!moved.contains(pin)) {
                        original.add(pin);
                    }
                }
                if (original.isEmpty() || replicaGroups.isEmpty()) {
                    continue;
                }
                partitions.add(new SinkPartitionPlan(
                    all,
                    original,
                    replicaGroups,
                    recovered.sinkSiteEvidence,
                    selected,
                    clusterPolicy
                ));
            }
            return partitions;
        }

        private static String sinkClusterKey(SinkSiteEvidence evidence) {
            if (evidence == null) {
                return "unknown";
            }
            if (evidence.clockRegion != null && !evidence.clockRegion.isEmpty()) {
                return "clock_region:" + evidence.clockRegion;
            }
            if (evidence.siteName != null && !evidence.siteName.isEmpty()) {
                return "site:" + evidence.siteName;
            }
            return "unknown";
        }

        private static String closestClusterKeyToSource(
            Map<String, List<String>> pinsByRegion,
            RecoveredSinkSet recovered,
            SitePoint sourcePoint
        ) {
            String bestKey = "";
            double bestDistance = Double.POSITIVE_INFINITY;
            int bestSize = -1;
            for (Map.Entry<String, List<String>> entry : pinsByRegion.entrySet()) {
                double distance = clusterDistanceFromSource(entry.getValue(), recovered, sourcePoint);
                int size = entry.getValue().size();
                if (distance < bestDistance
                    || (distance == bestDistance && size > bestSize)
                    || bestKey.isEmpty()) {
                    bestKey = entry.getKey();
                    bestDistance = distance;
                    bestSize = size;
                }
            }
            return bestKey;
        }

        private static double clusterDistanceFromSource(
            List<String> pins,
            RecoveredSinkSet recovered,
            SitePoint sourcePoint
        ) {
            if (!sourcePoint.hasValue()) {
                return 0.0;
            }
            SiteCentroid centroid = centroidPoint(pins, recovered.sinkSiteEvidence);
            return centroid.hasValue()
                ? sourcePoint.distanceTo(centroid.x, centroid.y)
                : 0.0;
        }

        private static double sinkDistanceFrom(
            SinkSiteEvidence selected,
            SinkSiteEvidence candidate
        ) {
            if (selected == null || candidate == null
                || !selected.hasCoordinates() || !candidate.hasCoordinates()) {
                return Double.POSITIVE_INFINITY;
            }
            return Math.abs(selected.siteX - candidate.siteX)
                + Math.abs(selected.siteY - candidate.siteY);
        }

        private static void addUniquePartition(
            List<SinkPartitionPlan> candidates,
            SinkPartitionPlan candidate,
            int maxPartitions
        ) {
            if (candidate == null || candidates.size() >= maxPartitions) {
                return;
            }
            String candidateKey = candidate.partitionKey();
            for (SinkPartitionPlan existing : candidates) {
                if (existing.partitionKey().equals(candidateKey)) {
                    return;
                }
            }
            candidates.add(candidate);
        }

        private String partitionKey() {
            List<String> groups = new ArrayList<>();
            groups.add("original=" + String.join("|", originalGroupPins));
            for (int index = 0; index < replicaGroupPinSets.size(); index++) {
                groups.add("replica_" + index + "=" + String.join("|", replicaGroupPinSets.get(index)));
            }
            return String.join(";", groups);
        }

        private List<Map<String, Object>> sinkClusters() {
            List<Map<String, Object>> clusters = new ArrayList<>();
            clusters.add(sinkCluster("original", originalGroupPins));
            for (int index = 0; index < replicaGroupPinSets.size(); index++) {
                clusters.add(sinkCluster("replica_" + index, replicaGroupPinSets.get(index)));
            }
            return clusters;
        }

        private Map<String, List<String>> sinkPartitionMap() {
            Map<String, List<String>> partition = new LinkedHashMap<>();
            partition.put("original", originalGroupPins);
            for (int index = 0; index < replicaGroupPinSets.size(); index++) {
                partition.put("replica_" + index, replicaGroupPinSets.get(index));
            }
            return partition;
        }

        private SinkPartitionPlan singleReplicaView(int replicaIndex) {
            List<String> group = replicaIndex >= 0 && replicaIndex < replicaGroupPinSets.size()
                ? replicaGroupPinSets.get(replicaIndex)
                : List.of();
            List<String> original = new ArrayList<>();
            for (String pin : originalSinkPins) {
                if (!group.contains(pin)) {
                    original.add(pin);
                }
            }
            return new SinkPartitionPlan(
                originalSinkPins,
                original,
                List.of(group),
                sinkSiteEvidence,
                criticalSinkPin,
                clusterPolicy
            );
        }

        private int maxReplicaGroupSize() {
            int max = 0;
            for (List<String> group : replicaGroupPinSets) {
                max = Math.max(max, group.size());
            }
            return max;
        }

        private boolean criticalSinkMovedToReplica() {
            return criticalSinkReplicaIndex() >= 0;
        }

        private int criticalSinkReplicaIndex() {
            for (int index = 0; index < replicaGroupPinSets.size(); index++) {
                if (replicaGroupPinSets.get(index).contains(criticalSinkPin)) {
                    return index;
                }
            }
            return -1;
        }

        private int criticalSinkReplicaGroupSize() {
            int index = criticalSinkReplicaIndex();
            return index >= 0 && index < replicaGroupPinSets.size()
                ? replicaGroupPinSets.get(index).size()
                : 0;
        }

        private static List<List<String>> copyReplicaGroupPinSets(
            List<List<String>> groups
        ) {
            List<List<String>> copy = new ArrayList<>();
            if (groups == null) {
                return copy;
            }
            for (List<String> group : groups) {
                List<String> unique = uniqueStrings(group);
                if (!unique.isEmpty()) {
                    copy.add(unique);
                }
            }
            return copy;
        }

        private static List<String> flattenReplicaGroupPinSets(
            List<List<String>> groups
        ) {
            List<String> pins = new ArrayList<>();
            for (List<String> group : groups) {
                pins.addAll(group);
            }
            return uniqueStrings(pins);
        }

        private Map<String, Object> sinkCluster(String groupId, List<String> pins) {
            Map<String, Object> cluster = new LinkedHashMap<>();
            cluster.put("cluster_id", groupId);
            cluster.put("sink_pins", pins);
            cluster.put("centroid", centroid(pins));
            cluster.put("region", regionSummary(pins));
            cluster.put("reason_tags", reasonTags(groupId, pins));
            return cluster;
        }

        private Map<String, Object> centroid(List<String> pins) {
            int count = 0;
            double xSum = 0.0;
            double ySum = 0.0;
            for (String pin : pins) {
                SinkSiteEvidence evidence = sinkSiteEvidence.get(pin);
                if (evidence == null || !evidence.hasCoordinates()) {
                    continue;
                }
                xSum += evidence.siteX;
                ySum += evidence.siteY;
                count++;
            }
            if (count == 0) {
                return Map.of();
            }
            Map<String, Object> centroid = new LinkedHashMap<>();
            centroid.put("tile_x", xSum / count);
            centroid.put("tile_y", ySum / count);
            return centroid;
        }

        private Map<String, Object> regionSummary(List<String> pins) {
            Set<String> regions = new LinkedHashSet<>();
            Set<String> sites = new LinkedHashSet<>();
            for (String pin : pins) {
                SinkSiteEvidence evidence = sinkSiteEvidence.get(pin);
                if (evidence == null) {
                    continue;
                }
                if (evidence.clockRegion != null && !evidence.clockRegion.isEmpty()) {
                    regions.add(evidence.clockRegion);
                }
                if (evidence.siteName != null && !evidence.siteName.isEmpty()) {
                    sites.add(evidence.siteName);
                }
            }
            if (regions.isEmpty() && sites.isEmpty()) {
                return Map.of();
            }
            Map<String, Object> region = new LinkedHashMap<>();
            region.put(
                "clock_region",
                regions.size() == 1 ? regions.iterator().next() : "mixed:" + String.join(",", regions)
            );
            region.put("slr", null);
            return region;
        }

        private List<String> reasonTags(String groupId, List<String> pins) {
            List<String> tags = new ArrayList<>();
            tags.add("timing_sink_partition");
            tags.add(clusterPolicy);
            if (!sinkSiteEvidence.isEmpty()) {
                tags.add("region_aware_sink_partition");
            }
            if (pins.contains(criticalSinkPin)) {
                tags.add("critical_timing_sink");
            }
            tags.add(groupId.equals("original") ? "original_driver_group" : "replica_driver_group");
            return uniqueStrings(tags);
        }
    }

    private static final class CriticalNetEvidence {
        private final String netName;
        private final String sourcePinName;
        private final String sinkPinName;
        private final String sourceCellName;

        private CriticalNetEvidence(String netName, String sourcePinName, String sinkPinName) {
            this.netName = netName;
            this.sourcePinName = sourcePinName;
            this.sinkPinName = sinkPinName;
            LogicalPin sourcePin = LogicalPin.from(sourcePinName);
            this.sourceCellName = sourcePin == null ? "" : sourcePin.cellName;
        }

        private static List<CriticalNetEvidence> fromPathJson(String pathJson) {
            try {
                List<String> nets = JsonSupport.stringArrayField(pathJson, "nets");
                List<String> sourcePins = JsonSupport.stringArrayField(pathJson, "net_source_pins");
                List<String> sinkPins = JsonSupport.stringArrayField(pathJson, "net_sink_pins");
                List<CriticalNetEvidence> evidence = new ArrayList<>();
                int count = Math.min(nets.size(), Math.min(sourcePins.size(), sinkPins.size()));
                for (int index = 0; index < count; index++) {
                    if (!nets.get(index).isEmpty()
                        && !sourcePins.get(index).isEmpty()
                        && !sinkPins.get(index).isEmpty()) {
                        evidence.add(new CriticalNetEvidence(
                            nets.get(index),
                            sourcePins.get(index),
                            sinkPins.get(index)
                        ));
                    }
                }
                return evidence;
            } catch (IllegalArgumentException exc) {
                return List.of();
            }
        }
    }

    private static final class FfReplicationPlanCandidate {
        private final String sourceCellName;
        private final String sourceNetName;
        private final String driverPin;
        private final SinkPartitionPlan partition;
        private final List<PlacementTarget> placementTargets;
        private final FfCandidateScore score;
        private final boolean fallbackBaselineOnly;

        private FfReplicationPlanCandidate(
            String sourceCellName,
            String sourceNetName,
            String driverPin,
            SinkPartitionPlan partition,
            List<PlacementTarget> placementTargets,
            FfCandidateScore score,
            boolean fallbackBaselineOnly
        ) {
            this.sourceCellName = sourceCellName;
            this.sourceNetName = sourceNetName;
            this.driverPin = driverPin;
            this.partition = partition;
            this.placementTargets = new ArrayList<>(placementTargets);
            this.score = score;
            this.fallbackBaselineOnly = fallbackBaselineOnly;
        }

        private static List<FfReplicationPlanCandidate> ranked(
            List<FfReplicationPlanCandidate> candidates
        ) {
            List<FfReplicationPlanCandidate> ranked = new ArrayList<>(candidates);
            ranked.sort((left, right) -> {
                int scoreCompare = Double.compare(right.score.score, left.score.score);
                if (scoreCompare != 0) {
                    return scoreCompare;
                }
                int replicaLoadCompare = Integer.compare(
                    right.partition.replicaGroupPins.size(),
                    left.partition.replicaGroupPins.size()
                );
                if (replicaLoadCompare != 0) {
                    return replicaLoadCompare;
                }
                int fanoutCompare = Integer.compare(
                    right.partition.originalSinkPins.size(),
                    left.partition.originalSinkPins.size()
                );
                if (fanoutCompare != 0) {
                    return fanoutCompare;
                }
                int cellCompare = left.sourceCellName.compareTo(right.sourceCellName);
                return cellCompare != 0
                    ? cellCompare
                    : left.sourceNetName.compareTo(right.sourceNetName);
            });
            return ranked;
        }

        private String toPlanJson(
            String actionId,
            CheckpointIdentityRequest sourceIdentity,
            ReplicationActionParams actionParams,
            int candidateRank,
            int candidateObjectPoolCount,
            Map<String, Object> ffSearchSummary
        ) {
            Map<String, Object> metadata = new LinkedHashMap<>();
            metadata.put("planner_score", score.score);
            metadata.put("candidate_rank", candidateRank);
            metadata.put("candidate_object_pool_count", candidateObjectPoolCount);
            metadata.put("planner_score_components", score.components);
            metadata.put("ff_search_summary", ffSearchSummary);
            metadata.put("fallback_baseline_only", fallbackBaselineOnly);
            List<String> reasonTags = new ArrayList<>(List.of(
                "ff_driver_fanout_candidate",
                "ranked_physical_benefit_candidate",
                "timing_region_balanced_v1",
                "rw_source_identity_revalidated"
            ));
            if (fallbackBaselineOnly) {
                reasonTags.add("fanout_optimization_fallback_baseline_candidate");
            }
            Object admission = score.components.get("pre_apply_admission");
            if ("site_local_d_try_then_prove".equals(admission)) {
                reasonTags.add("site_local_d_try_then_prove");
            }
            return clusteredReplicationPlanJson(
                actionId,
                sourceIdentity,
                actionParams,
                FF_DRIVER_FANOUT_REPLICATION,
                "ff",
                sourceCellName,
                sourceNetName,
                driverPin,
                placementTargets.size(),
                partition,
                placementTargetMaps(placementTargets),
                Map.of(),
                reasonTags,
                metadata
            );
        }
    }

    private static final class FfCandidateScore {
        private final double score;
        private final Map<String, Object> components;

        private FfCandidateScore(double score, Map<String, Object> components) {
            this.score = score;
            this.components = components;
        }
    }

    private static final class ControlledFfPlanAssessment {
        private final boolean accepted;
        private final String rejectionReason;
        private final String message;
        private final Map<String, Object> components;

        private ControlledFfPlanAssessment(
            boolean accepted,
            String rejectionReason,
            String message,
            Map<String, Object> components
        ) {
            this.accepted = accepted;
            this.rejectionReason = rejectionReason;
            this.message = message;
            this.components = new LinkedHashMap<>(components);
        }

        private static ControlledFfPlanAssessment accepted(
            Map<String, Object> components
        ) {
            return new ControlledFfPlanAssessment(true, "", "", components);
        }

        private static ControlledFfPlanAssessment rejected(
            String rejectionReason,
            String message,
            Map<String, Object> components
        ) {
            return new ControlledFfPlanAssessment(
                false,
                rejectionReason,
                message,
                components
            );
        }
    }

    private static final class BoundaryNetCost {
        private final String netName;
        private final double cost;
        private final boolean hasPhysicalEvidence;
        private final int netCount;

        private BoundaryNetCost(
            String netName,
            double cost,
            boolean hasPhysicalEvidence,
            int netCount
        ) {
            this.netName = netName;
            this.cost = cost;
            this.hasPhysicalEvidence = hasPhysicalEvidence;
            this.netCount = netCount;
        }
    }

    private static final class BoundaryNetEvidence {
        private final String pinName;
        private final String netName;
        private final String physicalNetName;
        private final String logicalNetName;
        private final boolean resolvedNet;
        private final boolean staticNet;
        private final boolean staticLikeNet;
        private final boolean clockNet;
        private final boolean clockLikeNet;
        private final boolean controlLikeNet;
        private final boolean fixedRoute;
        private final boolean safeVivadoRepair;
        private final boolean hasPhysicalSource;
        private final boolean hasPhysicalSinks;
        private final boolean hasPips;
        private final int pipCount;
        private final int physicalSinkCount;
        private final String physicalSourcePin;
        private final String physicalSourceSite;
        private final List<String> samplePhysicalSinkPins;
        private final List<String> samplePhysicalSinkSites;
        private final String physicalDriverCell;
        private final String physicalDriverType;
        private final String physicalDriverSite;
        private final String physicalDriverBel;
        private final String sourcePhysicalPinMapping;
        private final String sourceLogicalSiteWire;
        private final String sourcePhysicalSiteWire;
        private final String targetSite;
        private final String targetBel;
        private final double distanceToTarget;
        private final double cost;
        private final boolean siteLocalOnly;
        private final boolean interSiteRouteEvidence;
        private final String classification;
        private final String failureReason;

        private BoundaryNetEvidence(
            String pinName,
            String netName,
            String physicalNetName,
            String logicalNetName,
            boolean resolvedNet,
            boolean staticNet,
            boolean staticLikeNet,
            boolean clockNet,
            boolean clockLikeNet,
            boolean controlLikeNet,
            boolean fixedRoute,
            boolean safeVivadoRepair,
            boolean hasPhysicalSource,
            boolean hasPhysicalSinks,
            boolean hasPips,
            int pipCount,
            int physicalSinkCount,
            String physicalSourcePin,
            String physicalSourceSite,
            List<String> samplePhysicalSinkPins,
            List<String> samplePhysicalSinkSites,
            String physicalDriverCell,
            String physicalDriverType,
            String physicalDriverSite,
            String physicalDriverBel,
            String sourcePhysicalPinMapping,
            String sourceLogicalSiteWire,
            String sourcePhysicalSiteWire,
            String targetSite,
            String targetBel,
            double distanceToTarget,
            double cost,
            boolean siteLocalOnly,
            boolean interSiteRouteEvidence,
            String classification,
            String failureReason
        ) {
            this.pinName = pinName;
            this.netName = netName;
            this.physicalNetName = physicalNetName;
            this.logicalNetName = logicalNetName;
            this.resolvedNet = resolvedNet;
            this.staticNet = staticNet;
            this.staticLikeNet = staticLikeNet;
            this.clockNet = clockNet;
            this.clockLikeNet = clockLikeNet;
            this.controlLikeNet = controlLikeNet;
            this.fixedRoute = fixedRoute;
            this.safeVivadoRepair = safeVivadoRepair;
            this.hasPhysicalSource = hasPhysicalSource;
            this.hasPhysicalSinks = hasPhysicalSinks;
            this.hasPips = hasPips;
            this.pipCount = pipCount;
            this.physicalSinkCount = physicalSinkCount;
            this.physicalSourcePin = physicalSourcePin;
            this.physicalSourceSite = physicalSourceSite;
            this.samplePhysicalSinkPins = List.copyOf(samplePhysicalSinkPins);
            this.samplePhysicalSinkSites = List.copyOf(samplePhysicalSinkSites);
            this.physicalDriverCell = physicalDriverCell;
            this.physicalDriverType = physicalDriverType;
            this.physicalDriverSite = physicalDriverSite;
            this.physicalDriverBel = physicalDriverBel;
            this.sourcePhysicalPinMapping = sourcePhysicalPinMapping;
            this.sourceLogicalSiteWire = sourceLogicalSiteWire;
            this.sourcePhysicalSiteWire = sourcePhysicalSiteWire;
            this.targetSite = targetSite;
            this.targetBel = targetBel;
            this.distanceToTarget = distanceToTarget;
            this.cost = cost;
            this.siteLocalOnly = siteLocalOnly;
            this.interSiteRouteEvidence = interSiteRouteEvidence;
            this.classification = classification;
            this.failureReason = failureReason;
        }

        private static BoundaryNetEvidence unavailable(String pinName, String reason) {
            return new BoundaryNetEvidence(
                pinName,
                "",
                "",
                "",
                false,
                false,
                false,
                false,
                false,
                false,
                false,
                false,
                false,
                false,
                false,
                0,
                0,
                "",
                "",
                List.of(),
                List.of(),
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                0.0,
                1.0,
                false,
                false,
                "boundary_evidence_unavailable",
                reason
            );
        }

        private static BoundaryNetEvidence unresolved(
            String pinName,
            PinNetEvidence pinEvidence,
            String netName,
            String reason
        ) {
            return new BoundaryNetEvidence(
                pinName,
                safeString(netName),
                safeString(pinEvidence.physicalNetName),
                safeString(pinEvidence.logicalNetName),
                false,
                false,
                staticLike(netName),
                false,
                clockLike(netName),
                controlLike(netName),
                false,
                false,
                false,
                false,
                false,
                0,
                0,
                "",
                "",
                List.of(),
                List.of(),
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                0.0,
                1.0,
                false,
                false,
                "unresolved_boundary_net",
                reason
            );
        }

        private static BoundaryNetEvidence fromNet(
            Design design,
            Cell sourceCell,
            String pinName,
            PinNetEvidence pinEvidence,
            Net net,
            PlacementTarget target,
            double distanceToTarget,
            double cost,
            Cell driverCell
        ) {
            List<SitePinInst> sinkPins = net.getSinkPins() == null
                ? List.of()
                : net.getSinkPins();
            int pipCount = 0;
            try {
                pipCount = net.getPIPs().size();
            } catch (RuntimeException ignored) {
                pipCount = 0;
            }
            SitePinInst source = net.getSource();
            List<SitePinInst> pinsForSpan = new ArrayList<>();
            if (source != null) {
                pinsForSpan.add(source);
            }
            pinsForSpan.addAll(sinkPins);
            boolean spansMultipleSites = spansMultipleSites(pinsForSpan);
            boolean hasPhysicalSource = source != null;
            boolean hasPhysicalSinks = !sinkPins.isEmpty();
            boolean hasPips = pipCount > 0;
            boolean siteLocalOnly = !hasPips && !spansMultipleSites;
            boolean interSiteRouteEvidence = hasPhysicalSource
                && hasPhysicalSinks
                && (hasPips || spansMultipleSites);
            String netName = net.getName();
            boolean staticNet = net.isStaticNet();
            boolean staticLikeNet = staticLike(netName);
            boolean clockNet = net.isClockNet();
            boolean clockLikeNet = clockLike(netName);
            boolean controlLikeNet = controlLike(netName);
            boolean fixedRoute = routeFixed(net);
            boolean safeRepair = safeVivadoRepairNet(net);
            String classification = boundaryClassification(
                pinName,
                staticNet,
                staticLikeNet,
                clockNet,
                clockLikeNet,
                controlLikeNet,
                fixedRoute,
                hasPhysicalSource,
                hasPhysicalSinks,
                hasPips,
                siteLocalOnly,
                interSiteRouteEvidence
            );
            String failureReason = boundaryFailureReason(
                pinName,
                classification,
                safeRepair,
                netName
            );
            String physicalPinMapping = physicalPinMapping(sourceCell, pinName);
            return new BoundaryNetEvidence(
                pinName,
                netName,
                safeString(pinEvidence.physicalNetName),
                safeString(pinEvidence.logicalNetName),
                true,
                staticNet,
                staticLikeNet,
                clockNet,
                clockLikeNet,
                controlLikeNet,
                fixedRoute,
                safeRepair,
                hasPhysicalSource,
                hasPhysicalSinks,
                hasPips,
                pipCount,
                sinkPins.size(),
                sitePinIdentity(source),
                source == null ? "" : source.getSiteInstName(),
                sampleStrings(sitePinEvidenceNames(sinkPins), 8),
                sampleStrings(siteNamesFromPins(sinkPins), 8),
                driverCell == null ? "" : driverCell.getName(),
                driverCell == null ? "" : driverCell.getType(),
                driverCell == null ? "" : driverCell.getSiteName(),
                driverCell == null ? "" : driverCell.getBELName(),
                safeString(physicalPinMapping),
                safeString(safeSiteWireNameFromLogicalPin(sourceCell, pinName)),
                safeString(safeSiteWireNameFromPhysicalPin(sourceCell, physicalPinMapping)),
                target == null ? "" : target.site,
                target == null ? "" : target.bel,
                distanceToTarget,
                cost,
                siteLocalOnly,
                interSiteRouteEvidence,
                classification,
                failureReason
            );
        }

        private BoundaryNetCost cost() {
            boolean hasEvidence = staticNet
                || staticLikeNet
                || (hasPhysicalSource && !physicalSourcePin.isEmpty());
            return new BoundaryNetCost(netName, cost, hasEvidence, netName.isEmpty() ? 0 : 1);
        }

        private Map<String, Object> toMap() {
            Map<String, Object> result = new LinkedHashMap<>();
            result.put("pin", pinName);
            result.put("net", netName);
            result.put("physical_net", physicalNetName);
            result.put("logical_net", logicalNetName);
            result.put("classification", classification);
            result.put("failure_reason", failureReason);
            result.put("resolved_net", resolvedNet);
            result.put("static_net", staticNet);
            result.put("clock_net", clockNet);
            result.put("control_like_net", controlLikeNet);
            result.put("fixed_route", fixedRoute);
            result.put("safe_vivado_repair", safeVivadoRepair);
            result.put("has_physical_source", hasPhysicalSource);
            result.put("has_physical_sinks", hasPhysicalSinks);
            result.put("has_pips", hasPips);
            result.put("pip_count", pipCount);
            result.put("physical_sink_count", physicalSinkCount);
            result.put("physical_source_pin", physicalSourcePin);
            result.put("physical_source_site", physicalSourceSite);
            result.put("sample_physical_sink_pins", samplePhysicalSinkPins);
            result.put("sample_physical_sink_sites", samplePhysicalSinkSites);
            result.put("physical_driver_cell", physicalDriverCell);
            result.put("physical_driver_type", physicalDriverType);
            result.put("physical_driver_site", physicalDriverSite);
            result.put("physical_driver_bel", physicalDriverBel);
            result.put("source_physical_pin_mapping", sourcePhysicalPinMapping);
            result.put("source_logical_site_wire", sourceLogicalSiteWire);
            result.put("source_physical_site_wire", sourcePhysicalSiteWire);
            result.put("target_site", targetSite);
            result.put("target_bel", targetBel);
            result.put("distance_to_target", roundedScore(distanceToTarget));
            result.put("route_cost", roundedScore(cost));
            result.put("site_local_only", siteLocalOnly);
            result.put("inter_site_route_evidence", interSiteRouteEvidence);
            return result;
        }

        private static String boundaryClassification(
            String pinName,
            boolean staticNet,
            boolean staticLikeNet,
            boolean clockNet,
            boolean clockLikeNet,
            boolean controlLikeNet,
            boolean fixedRoute,
            boolean hasPhysicalSource,
            boolean hasPhysicalSinks,
            boolean hasPips,
            boolean siteLocalOnly,
            boolean interSiteRouteEvidence
        ) {
            if (staticNet || staticLikeNet) {
                return "static_boundary_net";
            }
            if (fixedRoute) {
                return "fixed_boundary_route";
            }
            if ("C".equals(pinName) && (clockNet || clockLikeNet)) {
                return "clock_boundary_net";
            }
            if ("D".equals(pinName) && (clockNet || clockLikeNet || controlLikeNet)) {
                return "unsafe_data_boundary_net";
            }
            if (!hasPhysicalSource && !hasPhysicalSinks && !hasPips) {
                return "site_local_or_unrouted_boundary";
            }
            if (hasPips && (!hasPhysicalSource || !hasPhysicalSinks)) {
                return "physical_route_without_source_sink_structure";
            }
            if (!hasPhysicalSource) {
                return "missing_physical_source";
            }
            if (!hasPhysicalSinks) {
                return "missing_physical_sinks";
            }
            if (siteLocalOnly) {
                return "site_local_boundary_net";
            }
            if (interSiteRouteEvidence) {
                return "ordinary_routed_inter_site_net";
            }
            return "boundary_route_evidence_incomplete";
        }

        private static String boundaryFailureReason(
            String pinName,
            String classification,
            boolean safeRepair,
            String netName
        ) {
            if ("D".equals(pinName)) {
                if (!safeRepair) {
                    return "data_boundary_unsafe_for_targeted_repair";
                }
                if (!List.of(
                    "ordinary_routed_inter_site_net"
                ).contains(classification)) {
                    return classification;
                }
            }
            if ("C".equals(pinName) && !"clock_boundary_net".equals(classification)) {
                return "clock_boundary_not_clock_like";
            }
            if (netName == null || netName.isEmpty()) {
                return "boundary_net_name_unavailable";
            }
            return "";
        }
    }

    private static final class PlacementTargetDistance {
        private final PlacementTarget target;
        private final double distance;

        private PlacementTargetDistance(PlacementTarget target, double distance) {
            this.target = target;
            this.distance = distance;
        }
    }

    private static final class FfPlacementTargetIndex {
        private final Map<String, List<IndexedPlacementTarget>> targetsByRegion;

        private FfPlacementTargetIndex(
            Map<String, List<IndexedPlacementTarget>> targetsByRegion
        ) {
            this.targetsByRegion = targetsByRegion;
        }

        private static FfPlacementTargetIndex forSource(
            Design design,
            Cell sourceCell,
            boolean onlyUseEmptySites
        ) {
            Map<String, List<IndexedPlacementTarget>> byRegion = new LinkedHashMap<>();
            if (design == null || sourceCell == null) {
                return new FfPlacementTargetIndex(byRegion);
            }
            Site sourceSite = sourceCell.getSite();
            Map<SiteTypeEnum, Set<String>> placements =
                compatiblePlacementsForPhysicalFamily(design, sourceCell);
            for (Site candidateSite : design.getDevice().getAllSites()) {
                if (candidateSite == null || candidateSite.equals(sourceSite)) {
                    continue;
                }
                Set<String> belNames = placements.get(candidateSite.getSiteTypeEnum());
                if (belNames == null || belNames.isEmpty()) {
                    continue;
                }
                String region = siteClockRegion(candidateSite);
                if (region.isEmpty()) {
                    continue;
                }
                for (String belName : belNames) {
                    PlacementTarget target = new PlacementTarget(
                        "replica_0",
                        candidateSite.getName(),
                        belName
                    );
                    if (!target.isUsableFor(design, onlyUseEmptySites)) {
                        continue;
                    }
                    byRegion.computeIfAbsent(region, ignored -> new ArrayList<>()).add(
                        new IndexedPlacementTarget(
                            candidateSite.getName(),
                            belName,
                            candidateSite.getInstanceX(),
                            candidateSite.getInstanceY()
                        )
                    );
                }
            }
            return new FfPlacementTargetIndex(byRegion);
        }

        private int targetCount() {
            int count = 0;
            for (List<IndexedPlacementTarget> targets : targetsByRegion.values()) {
                count += targets.size();
            }
            return count;
        }

        private List<PlacementTarget> nearestTargets(
            String targetRegion,
            SiteCentroid centroid,
            String replicaId,
            int maxTargets
        ) {
            if (targetRegion == null || targetRegion.isEmpty() || maxTargets <= 0) {
                return List.of();
            }
            List<IndexedPlacementTarget> indexedTargets = targetsByRegion.get(targetRegion);
            if (indexedTargets == null || indexedTargets.isEmpty()) {
                return List.of();
            }
            List<IndexedPlacementTargetDistance> best = new ArrayList<>();
            for (IndexedPlacementTarget indexedTarget : indexedTargets) {
                double distance = centroid.hasValue()
                    ? centroid.distanceTo(indexedTarget.x, indexedTarget.y)
                    : 0.0;
                addIndexedPlacementCandidate(best, indexedTarget, distance, maxTargets);
            }
            List<PlacementTarget> targets = new ArrayList<>();
            for (IndexedPlacementTargetDistance item : best) {
                targets.add(item.target.toPlacementTarget(replicaId));
            }
            return targets;
        }

        private static void addIndexedPlacementCandidate(
            List<IndexedPlacementTargetDistance> best,
            IndexedPlacementTarget target,
            double distance,
            int maxTargets
        ) {
            IndexedPlacementTargetDistance item =
                new IndexedPlacementTargetDistance(target, distance);
            int insertAt = 0;
            while (insertAt < best.size() && best.get(insertAt).compareTo(item) <= 0) {
                insertAt++;
            }
            if (insertAt >= maxTargets) {
                return;
            }
            best.add(insertAt, item);
            if (best.size() > maxTargets) {
                best.remove(best.size() - 1);
            }
        }
    }

    private static final class IndexedPlacementTarget {
        private final String site;
        private final String bel;
        private final int x;
        private final int y;

        private IndexedPlacementTarget(String site, String bel, int x, int y) {
            this.site = site;
            this.bel = bel;
            this.x = x;
            this.y = y;
        }

        private PlacementTarget toPlacementTarget(String replicaId) {
            return new PlacementTarget(replicaId, site, bel);
        }

        private String placementKey() {
            return site + "/" + bel;
        }
    }

    private static final class IndexedPlacementTargetDistance
        implements Comparable<IndexedPlacementTargetDistance> {
        private final IndexedPlacementTarget target;
        private final double distance;

        private IndexedPlacementTargetDistance(
            IndexedPlacementTarget target,
            double distance
        ) {
            this.target = target;
            this.distance = distance;
        }

        @Override
        public int compareTo(IndexedPlacementTargetDistance other) {
            int distanceCompare = Double.compare(distance, other.distance);
            if (distanceCompare != 0) {
                return distanceCompare;
            }
            return target.placementKey().compareTo(other.target.placementKey());
        }
    }

    private static final class SitePoint {
        private final double x;
        private final double y;
        private final boolean valid;

        private SitePoint(double x, double y, boolean valid) {
            this.x = x;
            this.y = y;
            this.valid = valid;
        }

        private static SitePoint empty() {
            return new SitePoint(0.0, 0.0, false);
        }

        private static SitePoint fromCell(Cell cell) {
            Site site = cell == null ? null : cell.getSite();
            return fromSite(site);
        }

        private static SitePoint fromTarget(Design design, PlacementTarget target) {
            Site site = target == null ? null : target.resolveSite(design);
            return fromSite(site);
        }

        private static SitePoint fromEvidence(SinkSiteEvidence evidence) {
            return evidence == null || !evidence.hasCoordinates()
                ? empty()
                : new SitePoint(evidence.siteX, evidence.siteY, true);
        }

        private static SitePoint fromSitePin(SitePinInst pin) {
            if (pin == null || pin.getSiteInst() == null) {
                return empty();
            }
            return fromSite(pin.getSiteInst().getSite());
        }

        private static SitePoint fromSite(Site site) {
            return site == null
                ? empty()
                : new SitePoint(site.getInstanceX(), site.getInstanceY(), true);
        }

        private boolean hasValue() {
            return valid;
        }

        private double distanceTo(SitePoint other) {
            return other == null || !other.hasValue()
                ? 0.0
                : distanceTo(other.x, other.y);
        }

        private double distanceTo(double otherX, double otherY) {
            if (!valid) {
                return 0.0;
            }
            return Math.abs(x - otherX) + Math.abs(y - otherY);
        }
    }

    private static final class SiteCentroid {
        private final double x;
        private final double y;
        private final boolean valid;

        private SiteCentroid(double x, double y) {
            this.x = x;
            this.y = y;
            this.valid = true;
        }

        private SiteCentroid(double x, double y, boolean valid) {
            this.x = x;
            this.y = y;
            this.valid = valid;
        }

        private static SiteCentroid empty() {
            return new SiteCentroid(0.0, 0.0, false);
        }

        private boolean hasValue() {
            return valid;
        }

        private double distanceTo(SiteCentroid other) {
            return other == null || !other.hasValue()
                ? 0.0
                : distanceTo(other.x, other.y);
        }

        private double distanceTo(SitePoint other) {
            return other == null || !other.hasValue()
                ? 0.0
                : distanceTo(other.x, other.y);
        }

        private double distanceTo(double otherX, double otherY) {
            if (!valid) {
                return 0.0;
            }
            return Math.abs(x - otherX) + Math.abs(y - otherY);
        }
    }

    private static final class PlannerDiagnostics {
        private static final int MAX_SUMMARIES = 96;

        private int candidateObjectPoolCount = 0;
        private final Map<String, Integer> rejectedCounts = new LinkedHashMap<>();
        private final Map<String, Integer> plannerDecisionCounts = new LinkedHashMap<>();
        private final Map<String, Map<String, Object>> candidateSummariesByKey =
            new LinkedHashMap<>();
        private final Set<String> rejectedSummaryKeys = new LinkedHashSet<>();
        private final Set<String> ffSourceCandidateKeys = new LinkedHashSet<>();
        private final List<Map<String, Object>> rejectedCandidateSummaries = new ArrayList<>();
        private int controlledFfCandidatesEvaluated = 0;
        private int controlledFfCandidatesAccepted = 0;
        private int controlledFfLoneCandidatesAccepted = 0;
        private int controlledFfMultiCandidatesAccepted = 0;
        private int controlledFfSpeculativeCandidatesAccepted = 0;
        private int controlledFfCandidatesRejected = 0;
        private int controlledFfSinkPartitionsEvaluated = 0;
        private int controlledFfPlacementTargetsEvaluated = 0;
        private int fanoutOptimizationFallbackCandidatesAccepted = 0;
        private int sinkRecoveryCalls = 0;
        private long sinkRecoveryNanos = 0L;
        private int placementIndexBuildCalls = 0;
        private int placementIndexTargetCount = 0;
        private long placementIndexBuildNanos = 0L;
        private int placementAlternativeSearchCalls = 0;
        private int placementAlternativeResultCount = 0;
        private long placementAlternativeSearchNanos = 0L;
        private int controlledFfAssessmentCalls = 0;
        private long controlledFfAssessmentNanos = 0L;

        private void recordCandidate(
            CriticalNetEvidence evidence,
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
        }

        private void reject(
            String reason,
            String message,
            CriticalNetEvidence evidence,
            Net sourceNet,
            Cell sourceCell,
            RecoveredSinkSet recovered
        ) {
            reject(reason, message, evidence, sourceNet, sourceCell, recovered, Map.of());
        }

        private void reject(
            String reason,
            String message,
            CriticalNetEvidence evidence,
            Net sourceNet,
            Cell sourceCell,
            RecoveredSinkSet recovered,
            Map<String, Object> extraEvidence
        ) {
            rejectedCounts.put(reason, rejectedCounts.getOrDefault(reason, 0) + 1);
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
        }

        private void recordControlledFfSinkPartitionEvaluated(int targetCount) {
            controlledFfSinkPartitionsEvaluated++;
            controlledFfPlacementTargetsEvaluated += Math.max(0, targetCount);
        }

        private void recordSinkRecovery(long startedNanos) {
            sinkRecoveryCalls++;
            sinkRecoveryNanos += Math.max(0L, System.nanoTime() - startedNanos);
        }

        private void recordPlacementIndexBuild(long startedNanos, int targetCount) {
            placementIndexBuildCalls++;
            placementIndexTargetCount += Math.max(0, targetCount);
            placementIndexBuildNanos += Math.max(0L, System.nanoTime() - startedNanos);
        }

        private void recordPlacementAlternativeSearch(long startedNanos, int resultCount) {
            placementAlternativeSearchCalls++;
            placementAlternativeResultCount += Math.max(0, resultCount);
            placementAlternativeSearchNanos += Math.max(0L, System.nanoTime() - startedNanos);
        }

        private void recordControlledFfAssessment(long startedNanos) {
            controlledFfAssessmentCalls++;
            controlledFfAssessmentNanos += Math.max(0L, System.nanoTime() - startedNanos);
        }

        private void recordControlledFfCandidateEvaluated() {
            controlledFfCandidatesEvaluated++;
        }

        private void recordControlledFfCandidateAccepted(Map<String, Object> scoreComponents) {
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

        private void recordFanoutOptimizationFallbackCandidateAccepted() {
            fanoutOptimizationFallbackCandidatesAccepted++;
        }

        private void rejectControlledFfCandidate(
            String reason,
            String message,
            CriticalNetEvidence evidence,
            Net sourceNet,
            Cell sourceCell,
            RecoveredSinkSet recovered,
            SinkPartitionPlan partition,
            PlacementTarget target,
            Map<String, Object> scoreComponents
        ) {
            controlledFfCandidatesRejected++;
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
        }

        private void rejectSynthetic(
            String reason,
            String message,
            String sourceCellName,
            String sourceNetName
        ) {
            rejectedCounts.put(reason, rejectedCounts.getOrDefault(reason, 0) + 1);
            recordPlannerDecision(plannerDecisionForRejection(reason, message, Map.of()));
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
                plannerDecisionForRejection(reason, message, Map.of())
            );
            rejectedCandidateSummaries.add(summary);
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

        private Map<String, Object> ffSearchSummary(int acceptedPlanCandidates, int rankedPlanCandidates) {
            Map<String, Object> summary = new LinkedHashMap<>();
            summary.put("candidate_object_pool_count", candidateObjectPoolCount);
            summary.put("ff_sources_searched", ffSourceCandidateKeys.size());
            summary.put("sink_partitions_evaluated", controlledFfSinkPartitionsEvaluated);
            summary.put("legal_site_bel_choices_evaluated", controlledFfPlacementTargetsEvaluated);
            summary.put("controlled_candidates_evaluated", controlledFfCandidatesEvaluated);
            summary.put("controlled_candidates_rejected", controlledFfCandidatesRejected);
            summary.put("controlled_candidates_accepted", controlledFfCandidatesAccepted);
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
            return summary;
        }

        private Map<String, Object> runtimeCounters() {
            Map<String, Object> counters = new LinkedHashMap<>();
            counters.put("sink_recovery_calls", sinkRecoveryCalls);
            counters.put("sink_recovery_ms", roundedMetric(nanosToMillis(sinkRecoveryNanos)));
            counters.put("placement_index_build_calls", placementIndexBuildCalls);
            counters.put("placement_index_target_count", placementIndexTargetCount);
            counters.put(
                "placement_index_build_ms",
                roundedMetric(nanosToMillis(placementIndexBuildNanos))
            );
            counters.put("placement_alternative_search_calls", placementAlternativeSearchCalls);
            counters.put("placement_alternative_result_count", placementAlternativeResultCount);
            counters.put(
                "placement_alternative_search_ms",
                roundedMetric(nanosToMillis(placementAlternativeSearchNanos))
            );
            counters.put("controlled_ff_assessment_calls", controlledFfAssessmentCalls);
            counters.put(
                "controlled_ff_assessment_ms",
                roundedMetric(nanosToMillis(controlledFfAssessmentNanos))
            );
            return counters;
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
            if (rejectedCounts.getOrDefault("large_fanout_boundary_cost_dominates_q_savings", 0) > 0) {
                return "fallback_suppressed_for_non_beneficial_large_fanout_partition";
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
            if (
                rejectedCounts.getOrDefault("large_fanout_boundary_cost_dominates_q_savings", 0) > 0
                    && controlledFfCandidatesAccepted == 0
            ) {
                return "large_fanout_boundary_cost_dominates_q_savings";
            }
            if (
                rejectedCounts.getOrDefault("large_fanout_sink_proof_exceeds_runtime_cap", 0) > 0
                    && controlledFfCandidatesAccepted == 0
            ) {
                return "large_fanout_sink_proof_exceeds_runtime_cap";
            }
            return "replication_planning_no_supported_replication_candidate";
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
            }
            if ("unrecoverable_source_net_sinks".equals(reason)) {
                return "sink_ownership_unproven";
            }
            return controlledFfDecisionFromReason(reason);
        }

        private static String candidateKey(
            CriticalNetEvidence evidence,
            Net sourceNet,
            Cell sourceCell
        ) {
            String netName = sourceNet == null ? evidence.netName : sourceNet.getName();
            String cellName = sourceCell == null ? evidence.sourceCellName : sourceCell.getName();
            return cellName + "|" + netName;
        }

        private static Map<String, Object> candidateSummary(
            CriticalNetEvidence evidence,
            Net sourceNet,
            Cell sourceCell,
            RecoveredSinkSet recovered
        ) {
            Map<String, Object> summary = new LinkedHashMap<>();
            summary.put("source_cell", sourceCell == null ? evidence.sourceCellName : sourceCell.getName());
            summary.put("source_net", sourceNet == null ? evidence.netName : sourceNet.getName());
            summary.put("source_pin", evidence.sourcePinName);
            summary.put("critical_sink_pin", evidence.sinkPinName);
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

    private static final class EquivalentDriverCandidate {
        private final Cell alternativeCell;
        private final Net alternativeNet;
        private final String driverPin;

        private EquivalentDriverCandidate(Cell alternativeCell, Net alternativeNet, String driverPin) {
            this.alternativeCell = alternativeCell;
            this.alternativeNet = alternativeNet;
            this.driverPin = driverPin;
        }
    }

    private static final class DriverLookup {
        private final Cell driverCell;
        private final boolean ambiguous;

        private DriverLookup(Cell driverCell, boolean ambiguous) {
            this.driverCell = driverCell;
            this.ambiguous = ambiguous;
        }

        private static DriverLookup supported(Cell driverCell) {
            return new DriverLookup(driverCell, false);
        }

        private static DriverLookup boundary() {
            return new DriverLookup(null, false);
        }

        private static DriverLookup ambiguous() {
            return new DriverLookup(null, true);
        }
    }

    private static final class ShortConeBuilder {
        private final Design design;
        private final Cell rootCell;
        private final Net rootOutputNet;
        private final int maxConeCells;
        private final int maxConeDepth;
        private final Map<String, Cell> coneCells = new LinkedHashMap<>();
        private final List<String> topologicalOrder = new ArrayList<>();
        private final List<ShortConeEdge> internalEdges = new ArrayList<>();
        private final Map<String, String> boundaryInputNetByPin = new LinkedHashMap<>();
        private final Set<String> coneNetNames = new LinkedHashSet<>();
        private final Set<String> visiting = new LinkedHashSet<>();
        private final Map<String, Integer> depthByCell = new LinkedHashMap<>();
        private String evidenceError;

        private ShortConeBuilder(
            Design design,
            Cell rootCell,
            Net rootOutputNet,
            int maxConeCells,
            int maxConeDepth
        ) {
            this.design = design;
            this.rootCell = rootCell;
            this.rootOutputNet = rootOutputNet;
            this.maxConeCells = maxConeCells;
            this.maxConeDepth = maxConeDepth;
        }

        private ShortConeModel discover() {
            if (!isSupportedLutCell(rootCell)) {
                return ShortConeModel.error(rootCell == null ? "" : rootCell.getName(),
                    "short-cone root is not a supported LUT");
            }
            if (rootOutputNet == null || rootOutputNet.getName() == null) {
                return ShortConeModel.error(rootCell.getName(),
                    "short-cone root output net is unavailable");
            }
            coneNetNames.add(rootOutputNet.getName());
            int depth = visit(rootCell);
            if (evidenceError == null && boundaryInputNetByPin.isEmpty()) {
                evidenceError = "short-cone boundary input proof is unavailable";
            }
            if (evidenceError != null) {
                return ShortConeModel.error(rootCell.getName(), evidenceError);
            }
            return new ShortConeModel(
                rootCell.getName(),
                coneCells,
                topologicalOrder,
                internalEdges,
                boundaryInputNetByPin,
                coneNetNames,
                depth
            );
        }

        private int visit(Cell cell) {
            if (evidenceError != null) {
                return 0;
            }
            String cellName = cell.getName();
            Integer knownDepth = depthByCell.get(cellName);
            if (knownDepth != null) {
                return knownDepth;
            }
            if (visiting.contains(cellName)) {
                evidenceError = "short-cone contains a combinational cycle at " + cellName;
                return 0;
            }
            visiting.add(cellName);
            if (!coneCells.containsKey(cellName)) {
                coneCells.put(cellName, cell);
                if (coneCells.size() > maxConeCells) {
                    evidenceError = "short-cone exceeds max_cone_cells";
                    visiting.remove(cellName);
                    return 0;
                }
            }
            int maxInputDepth = 0;
            for (String pinName : connectedLutInputPinNames(design, cell)) {
                String inputNetName = connectedNetNameStrict(design, cellName, pinName);
                Net inputNet = inputNetName == null ? null : design.getNet(inputNetName);
                if (inputNet == null) {
                    evidenceError = "short-cone input net is unavailable for "
                        + cellName
                        + "/"
                        + pinName;
                    break;
                }
                coneNetNames.add(inputNet.getName());
                DriverLookup driver = driverForNet(design, inputNet.getName());
                if (driver.ambiguous) {
                    evidenceError = "short-cone input net has ambiguous drivers: "
                        + inputNet.getName();
                    break;
                }
                if (driver.driverCell == null) {
                    String unsafeBoundaryReason = unsafeShortConeBoundaryNetReason(
                        inputNet,
                        cellName + "/" + pinName
                    );
                    if (unsafeBoundaryReason != null) {
                        evidenceError = unsafeBoundaryReason;
                        break;
                    }
                    boundaryInputNetByPin.put(cellName + "/" + pinName, inputNet.getName());
                    continue;
                }
                int upstreamDepth = visit(driver.driverCell);
                if (evidenceError != null) {
                    break;
                }
                maxInputDepth = Math.max(maxInputDepth, upstreamDepth);
                String sourcePinName = outputPinNameForCell(driver.driverCell);
                internalEdges.add(new ShortConeEdge(
                    driver.driverCell.getName(),
                    sourcePinName,
                    inputNet.getName(),
                    cellName,
                    pinName
                ));
            }
            visiting.remove(cellName);
            int depth = maxInputDepth + 1;
            if (evidenceError == null && depth > maxConeDepth) {
                evidenceError = "short-cone exceeds max_cone_depth";
            }
            depthByCell.put(cellName, depth);
            if (!topologicalOrder.contains(cellName)) {
                topologicalOrder.add(cellName);
            }
            return depth;
        }
    }

    private static final class ShortConeModel {
        private final String rootCellName;
        private final Map<String, Cell> cellsByName;
        private final List<String> topologicalOrder;
        private final List<ShortConeEdge> internalEdges;
        private final Map<String, String> boundaryInputNetByPin;
        private final Set<String> coneNetNames;
        private final int depth;
        private final String evidenceError;

        private ShortConeModel(
            String rootCellName,
            Map<String, Cell> cellsByName,
            List<String> topologicalOrder,
            List<ShortConeEdge> internalEdges,
            Map<String, String> boundaryInputNetByPin,
            Set<String> coneNetNames,
            int depth
        ) {
            this.rootCellName = rootCellName;
            this.cellsByName = new LinkedHashMap<>(cellsByName);
            this.topologicalOrder = new ArrayList<>(topologicalOrder);
            this.internalEdges = new ArrayList<>(internalEdges);
            this.boundaryInputNetByPin = new LinkedHashMap<>(boundaryInputNetByPin);
            this.coneNetNames = new LinkedHashSet<>(coneNetNames);
            this.depth = depth;
            this.evidenceError = null;
        }

        private ShortConeModel(String rootCellName, String evidenceError) {
            this.rootCellName = rootCellName;
            this.cellsByName = Map.of();
            this.topologicalOrder = List.of();
            this.internalEdges = List.of();
            this.boundaryInputNetByPin = Map.of();
            this.coneNetNames = Set.of();
            this.depth = 0;
            this.evidenceError = evidenceError;
        }

        private static ShortConeModel error(String rootCellName, String evidenceError) {
            return new ShortConeModel(rootCellName, evidenceError);
        }

        private int cellCount() {
            return cellsByName.size();
        }

        private List<String> cellNames() {
            return new ArrayList<>(cellsByName.keySet());
        }

        private List<Cell> topologicalCells() {
            List<Cell> cells = new ArrayList<>();
            for (String cellName : topologicalOrder) {
                Cell cell = cellsByName.get(cellName);
                if (cell != null) {
                    cells.add(cell);
                }
            }
            return cells;
        }

        private List<String> topologicalCellNames() {
            return new ArrayList<>(topologicalOrder);
        }

        private int topologicalIndex(String cellName) {
            int index = topologicalOrder.indexOf(cellName);
            return index < 0 ? 0 : index;
        }

        private List<String> coneNetNames() {
            return new ArrayList<>(coneNetNames);
        }

        private List<Map<String, Object>> internalConnectivity() {
            List<Map<String, Object>> connectivity = new ArrayList<>();
            for (ShortConeEdge edge : internalEdges) {
                connectivity.add(edge.toMap());
            }
            return connectivity;
        }

        private Map<String, List<ShortConeEdge>> edgesByNet() {
            Map<String, List<ShortConeEdge>> edges = new LinkedHashMap<>();
            for (ShortConeEdge edge : internalEdges) {
                edges.computeIfAbsent(edge.netName, ignored -> new ArrayList<>()).add(edge);
            }
            return edges;
        }

        private Map<String, Object> selectedObjectExtras() {
            Map<String, Object> extras = new LinkedHashMap<>();
            extras.put("cone_root", rootCellName);
            extras.put("cone_cell_count", cellCount());
            extras.put("cone_depth", depth);
            extras.put("cone_cells", cellNames());
            extras.put("cone_nets", coneNetNames());
            extras.put("cone_boundary_inputs", new ArrayList<>(boundaryInputNetByPin.keySet()));
            extras.put("cone_boundary_input_nets", boundaryInputNetByPin);
            extras.put("cone_internal_connectivity", internalConnectivity());
            return extras;
        }
    }

    private static final class ShortConeEdge {
        private final String sourceCellName;
        private final String sourcePinName;
        private final String netName;
        private final String sinkCellName;
        private final String sinkPinName;

        private ShortConeEdge(
            String sourceCellName,
            String sourcePinName,
            String netName,
            String sinkCellName,
            String sinkPinName
        ) {
            this.sourceCellName = sourceCellName;
            this.sourcePinName = sourcePinName;
            this.netName = netName;
            this.sinkCellName = sinkCellName;
            this.sinkPinName = sinkPinName;
        }

        private Map<String, Object> toMap() {
            Map<String, Object> value = new LinkedHashMap<>();
            value.put("source_cell", sourceCellName);
            value.put("source_pin", sourceCellName + "/" + sourcePinName);
            value.put("net", netName);
            value.put("sink_cell", sinkCellName);
            value.put("sink_pin", sinkCellName + "/" + sinkPinName);
            return value;
        }
    }

    private static final class ReplicationValidationFailure {
        private final String reason;
        private final String message;

        private ReplicationValidationFailure(String reason, String message) {
            this.reason = reason;
            this.message = message;
        }

        private static ReplicationValidationFailure invalidScope(String message) {
            return new ReplicationValidationFailure(
                "replication_change_scope_invalid",
                message
            );
        }

        private static ReplicationValidationFailure incompleteEvidence(String message) {
            return new ReplicationValidationFailure(
                "replication_certificate_evidence_incomplete",
                message
            );
        }

        private static ReplicationValidationFailure proofFailure(String message) {
            return new ReplicationValidationFailure(replicationProofFailureReason(message), message);
        }
    }

    private static String replicationProofFailureReason(String message) {
        if (message == null || message.isEmpty()) {
            return "replication_certificate_evidence_incomplete";
        }
        for (String reason : List.of(
            "pre_apply_sink_ownership_unproven",
            "pre_apply_control_like_source",
            "pre_apply_boundary_unknown",
            "post_apply_replica_count_mismatch",
            "post_apply_replica_primitive_mismatch",
            "post_apply_replica_property_mismatch",
            "post_apply_replica_q_net_mismatch",
            "post_apply_boundary_net_mismatch",
            "post_apply_sink_partition_mismatch",
            "post_apply_surprise_changed_cell",
            "post_apply_surprise_changed_net",
            "post_route_unrouted_changed_net",
            "signoff_hold_failed",
            "signoff_pulse_failed",
            "equivalence_certificate_failed",
            "no_fmax_gain_after_clean_topology"
        )) {
            if (message.startsWith(reason)) {
                return reason;
            }
        }
        return "replication_certificate_evidence_incomplete";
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
                plan,
                recoveredOriginalSinks,
                newCells,
                replicaNets,
                primitiveType,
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
                    plan,
                    primitiveType,
                    newCells,
                    evidence.sinkRepartition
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
            Map<String, Object> stages = new LinkedHashMap<>();
            stages.put("pre_apply_admission", preApplyAdmissionProof(plan));
            stages.put("post_apply_topology", postApplyTopologyProof(plan));
            stages.put("physical_repair", physicalRepairProof(actionParams, rwRouteRepair));
            return stages;
        }

        private Map<String, Object> preApplyAdmissionProof(ReplicationApplyPlan plan) {
            Map<String, Object> proof = new LinkedHashMap<>();
            proof.put("stage", "pre_apply_admission");
            Object status = plan.plannerScoreComponents.get("pre_apply_admission_status");
            proof.put("status", status instanceof String value && !value.isEmpty()
                ? value
                : "proven");
            proof.put("replication_type", plan.replicationType);
            proof.put("source_object_kind", plan.sourceObjectKind);
            proof.put("selected_replica_count", plan.selectedReplicaCount);
            proof.put("planned_replica_count", plan.placementTargets.size());
            proof.put("original_sink_count", plan.originalSinkPins.size());
            proof.put("planned_moved_sink_count", plannedMovedSinkCount(plan));
            proof.put("source_filter_status", sourceIsBroadControl ? "failed" : "passed");
            proof.put("admission", plan.plannerScoreComponents.getOrDefault(
                "pre_apply_admission",
                plan.replicationType.equals(FF_DRIVER_FANOUT_REPLICATION)
                    ? "controlled_lone_ff_clone_allowed"
                    : "planned"
            ));
            proof.put("ff_driver_planner_decision", plan.plannerScoreComponents.getOrDefault(
                "ff_driver_planner_decision",
                ""
            ));
            proof.put("boundary_proof_status", plan.plannerScoreComponents.getOrDefault(
                "boundary_proof_status",
                ""
            ));
            proof.put("data_boundary_net", plan.plannerScoreComponents.getOrDefault(
                "data_boundary_net",
                ""
            ));
            proof.put("data_boundary_classification", plan.plannerScoreComponents.getOrDefault(
                "data_boundary_classification",
                ""
            ));
            proof.put("data_source_classification", plan.plannerScoreComponents.getOrDefault(
                "data_source_classification",
                ""
            ));
            proof.put("ff_source_classification", plan.plannerScoreComponents.getOrDefault(
                "ff_source_classification",
                ""
            ));
            proof.put("source_classification", plan.plannerScoreComponents.getOrDefault(
                "source_classification",
                ""
            ));
            proof.put("source_classification_name_hits", plan.plannerScoreComponents.getOrDefault(
                "source_classification_name_hits",
                List.of()
            ));
            proof.put("grouped_sink_proof_count", plan.plannerScoreComponents.getOrDefault(
                "grouped_sink_proof_count",
                0
            ));
            proof.put("grouped_sink_proofs", plan.plannerScoreComponents.getOrDefault(
                "grouped_sink_proofs",
                List.of()
            ));
            proof.put("speculative_boundary_reason", plan.plannerScoreComponents.getOrDefault(
                "speculative_boundary_reason",
                ""
            ));
            copyPlannerScoreEvidence(proof, plan, "full_topology_score");
            copyPlannerScoreEvidence(proof, plan, "predicted_route_span_reduction");
            copyPlannerScoreEvidence(proof, plan, "critical_sink_driver_distance_reduction");
            copyPlannerScoreEvidence(proof, plan, "critical_sink_moved_to_replica");
            copyPlannerScoreEvidence(proof, plan, "critical_sink_replica_index");
            copyPlannerScoreEvidence(proof, plan, "critical_sink_replica_group_sink_count");
            copyPlannerScoreEvidence(proof, plan, "critical_sink_timing_score");
            copyPlannerScoreEvidence(proof, plan, "moved_sink_fraction");
            copyPlannerScoreEvidence(proof, plan, "marginal_route_reduction_per_replica");
            copyPlannerScoreEvidence(proof, plan, "marginal_moved_fraction_per_replica");
            copyPlannerScoreEvidence(proof, plan, "replica_count_overhead");
            copyPlannerScoreEvidence(proof, plan, "boundary_dominance_over_q_savings");
            copyPlannerScoreEvidence(proof, plan, "sink_group_balance");
            copyPlannerScoreEvidence(proof, plan, "data_boundary_route_cost");
            copyPlannerScoreEvidence(proof, plan, "control_boundary_route_cost");
            copyPlannerScoreEvidence(proof, plan, "total_boundary_route_cost");
            copyPlannerScoreEvidence(proof, plan, "raw_total_boundary_route_cost");
            copyPlannerScoreEvidence(proof, plan, "average_boundary_route_cost_per_replica");
            copyPlannerScoreEvidence(proof, plan, "control_boundary_net_count");
            copyPlannerScoreEvidence(proof, plan, "selected_replica_count");
            copyPlannerScoreEvidence(proof, plan, "replica_group_sink_count");
            copyPlannerScoreEvidence(proof, plan, "original_group_sink_count");
            copyPlannerScoreEvidence(proof, plan, "logical_sink_count");
            copyPlannerScoreEvidence(proof, plan, "large_fanout_mode");
            copyPlannerScoreEvidence(proof, plan, "large_fanout_full_sink_count");
            copyPlannerScoreEvidence(proof, plan, "large_fanout_moved_sink_count");
            copyPlannerScoreEvidence(proof, plan, "large_fanout_full_sink_proof_cap");
            copyPlannerScoreEvidence(proof, plan, "physical_benefit_rejection_reason");
            return proof;
        }

        private void copyPlannerScoreEvidence(
            Map<String, Object> proof,
            ReplicationApplyPlan plan,
            String key
        ) {
            Object value = plan.plannerScoreComponents.get(key);
            if (value != null) {
                proof.put(key, value);
            }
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
            if (!FF_DRIVER_FANOUT_REPLICATION.equals(replicationType)) {
                return false;
            }
            Object mode = plan.plannerScoreComponents.get("large_fanout_mode");
            if (!(mode instanceof String modeText) || modeText.isEmpty()) {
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

        private Map<String, Object> postApplyTopologyProof(ReplicationApplyPlan plan) {
            Map<String, Object> proof = new LinkedHashMap<>();
            proof.put("stage", "post_apply_topology");
            proof.put("status", evidenceError == null ? "proven" : replicationProofFailureReason(evidenceError));
            proof.put("failure_reason", evidenceError == null ? "" : evidenceError);
            proof.put("replica_count_expected", plan.selectedReplicaCount);
            proof.put("replica_count_actual", replicaCells.size());
            proof.put("replica_cells", replicaCells);
            proof.put("replica_nets", replicaNets);
            proof.put("expected_primitive_type", sourcePrimitiveType);
            proof.put("replica_primitive_types", replicaPrimitiveTypes());
            proof.put("replica_init_values", replicaInitValues());
            proof.put("sink_partition_status", evidenceError == null
                || !replicationProofFailureReason(evidenceError).equals("post_apply_sink_partition_mismatch")
                    ? "proven"
                    : "failed");
            proof.put("boundary_connectivity_status", evidenceError == null
                || !replicationProofFailureReason(evidenceError).equals("post_apply_boundary_net_mismatch")
                    ? "proven"
                    : "failed");
            proof.put("sink_repartition", sinkRepartition);
            proof.put("changed_cells", changedCells);
            proof.put("changed_nets", changedNets);
            proof.put("unexpected_changed_cells", unexpectedChangedCells());
            proof.put("unexpected_changed_nets", List.of());
            proof.put("changed_sites", replicaSites());
            return proof;
        }

        private Map<String, Object> physicalRepairProof(
            ReplicationActionParams actionParams,
            RwRouteRepairEvidence rwRouteRepair
        ) {
            Map<String, Object> proof = new LinkedHashMap<>();
            proof.put("stage", "physical_repair");
            proof.put("status", rwRouteRepair == null ? "not_run" : rwRouteRepair.status);
            proof.put("rapidwright_route_repair", rwRouteRepair == null
                ? RwRouteRepairEvidence.notRun().toMap()
                : rwRouteRepair.toMap());
            proof.put("vivado_repair_scope", repairScope(actionParams.repairMode));
            proof.put(
                "final_signoff_authority",
                "vivado_fast_gate_promotion_gate_and_equivalence_artifacts"
            );
            return proof;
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
            scope.put("cell_names", replicaCells);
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

    private static PostMutationEvidence postMutationEvidence(
        Design design,
        ReplicationApplyPlan plan,
        RecoveredSinkSet recoveredOriginalSinks,
        List<String> replicaCells,
        List<String> replicaNets,
        String primitiveType,
        String existingEvidenceError
    ) {
        String evidenceError = existingEvidenceError;
        List<Map<String, Object>> originalSinks = new ArrayList<>();
        Map<String, List<String>> pinsByDriver = new LinkedHashMap<>();
        pinsByDriver.put(plan.driverPin, new ArrayList<>());
        Map<String, String> driverByNet = new LinkedHashMap<>();
        driverByNet.put(plan.sourceNetName, plan.driverPin);
        if (replicaCells.size() != plan.selectedReplicaCount) {
            evidenceError = firstEvidenceError(
                evidenceError,
                "post_apply_replica_count_mismatch: expected "
                    + plan.selectedReplicaCount
                    + " replica cells but found "
                    + replicaCells.size()
            );
        }
        Cell sourceCell = design.getCell(plan.sourceCellName);
        String expectedInit = sourceCell == null ? "" : ffInitValue(sourceCell);
        for (int index = 0; index < replicaCells.size(); index++) {
            String replicaCellName = replicaCells.get(index);
            Cell replicaCell = design.getCell(replicaCellName);
            if (replicaCell == null) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "post_apply_replica_count_mismatch: replica cell missing after mutation: "
                        + replicaCellName
                );
                continue;
            }
            if (primitiveType != null
                && !primitiveType.isEmpty()
                && !primitiveType.equals(replicaCell.getType())) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "post_apply_replica_primitive_mismatch: replica primitive differs from source: "
                        + replicaCellName
                );
            }
            if (plan.replicationType.equals(FF_DRIVER_FANOUT_REPLICATION)
                && expectedInit != null
                && !expectedInit.isEmpty()
                && !expectedInit.equals(ffInitValue(replicaCell))) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "post_apply_replica_property_mismatch: replica INIT differs from source: "
                        + replicaCellName
                );
            }
            String driverPin = replicaCellName + "/Q";
            pinsByDriver.put(driverPin, new ArrayList<>());
            if (index < replicaNets.size()) {
                driverByNet.put(replicaNets.get(index), driverPin);
            } else {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "post_apply_replica_q_net_mismatch: missing replica Q net for "
                        + replicaCellName
                );
            }
            if (plan.replicationType.equals(FF_DRIVER_FANOUT_REPLICATION)) {
                String qNet = connectedNetNameStrict(design, replicaCellName, "Q");
                if (qNet == null || qNet.isEmpty()) {
                    evidenceError = firstEvidenceError(
                        evidenceError,
                        "post_apply_replica_q_net_mismatch: replica Q net is not proven for "
                            + replicaCellName
                    );
                } else if (index < replicaNets.size() && !qNet.equals(replicaNets.get(index))) {
                    evidenceError = firstEvidenceError(
                        evidenceError,
                        "post_apply_replica_q_net_mismatch: replica Q net does not match replica map for "
                            + replicaCellName
                    );
                }
            }
        }
        Set<String> assignedSinks = new LinkedHashSet<>();
        for (String logicalPin : recoveredOriginalSinks.logicalPins) {
            LogicalPin sinkPin = LogicalPin.from(logicalPin);
            if (sinkPin == null) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "cannot parse original sink logical pin: " + logicalPin
                );
                continue;
            }
            String connectedNet = connectedNetNameStrict(
                design,
                sinkPin.cellName,
                sinkPin.pinName
            );
            if (connectedNet == null) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "cannot resolve post-mutation sink connectivity for: " + logicalPin
                );
                continue;
            }
            String driver = driverByNet.get(connectedNet);
            if (driver == null) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "post_apply_sink_partition_mismatch: original sink moved outside original/replica driver nets: "
                        + logicalPin
                );
                continue;
            }
            if (!assignedSinks.add(logicalPin)) {
                evidenceError = firstEvidenceError(
                    evidenceError,
                    "post_apply_sink_partition_mismatch: duplicate original sink evidence after mutation: "
                        + logicalPin
                );
                continue;
            }
            pinsByDriver.get(driver).add(logicalPin);
            Map<String, Object> sink = new LinkedHashMap<>();
            sink.put("logical_pin", logicalPin);
            sink.put("physical_site_pin", recoveredOriginalSinks.physicalSitePins.get(logicalPin));
            sink.put("timing_path_indexes", List.of());
            originalSinks.add(sink);
        }
        Set<String> expectedSinks = new LinkedHashSet<>(recoveredOriginalSinks.logicalPins);
        if (!assignedSinks.equals(expectedSinks)) {
            evidenceError = firstEvidenceError(
                evidenceError,
                "post_apply_sink_partition_mismatch: post-mutation sink evidence does not cover every original sink exactly once"
            );
        }
        List<Map<String, Object>> sinkPartition = new ArrayList<>();
        Map<String, List<String>> sinkRepartition = new LinkedHashMap<>();
        for (Map.Entry<String, List<String>> entry : pinsByDriver.entrySet()) {
            if (entry.getValue().isEmpty()) {
                continue;
            }
            String driver = entry.getKey();
            Map<String, Object> group = new LinkedHashMap<>();
            group.put("group_id", groupIdForDriver(plan, replicaCells, driver));
            group.put("driver", driver);
            group.put("sink_logical_pins", entry.getValue());
            group.put("centroid", centroidForPins(
                entry.getValue(),
                recoveredOriginalSinks.sinkSiteEvidence
            ));
            group.put("region", regionSummaryForPins(
                entry.getValue(),
                recoveredOriginalSinks.sinkSiteEvidence,
                plan.selectedPlannerCaps.clusterPolicy
            ));
            group.put("timing_summary", null);
            sinkPartition.add(group);
            sinkRepartition.put(driver, entry.getValue());
        }
        List<Map<String, Object>> boundaryPins = new ArrayList<>();
        List<String> boundaryPinNames = new ArrayList<>();
        boundaryPinNames.add("D");
        boundaryPinNames.add("C");
        boundaryPinNames.add("CE");
        String resetPin = resetPinForPrimitive(primitiveType);
        if (resetPin != null) {
            boundaryPinNames.add(resetPin);
        }
        for (String replicaCell : replicaCells) {
            for (String pinName : uniqueStrings(boundaryPinNames)) {
                PinNetEvidence sourceNet = pinNetEvidence(
                    design,
                    plan.sourceCellName,
                    pinName
                );
                PinNetEvidence replicaNet = pinNetEvidence(design, replicaCell, pinName);
                if (!sourceNet.sameNet(replicaNet)) {
                    evidenceError = firstEvidenceError(
                        evidenceError,
                        "post_apply_boundary_net_mismatch: replica boundary pin is not proven on the source net: "
                            + replicaCell
                            + "/"
                            + pinName
                    );
                    continue;
                }
                Map<String, Object> item = new LinkedHashMap<>();
                item.put("source_pin", plan.sourceCellName + "/" + pinName);
                item.put("replica_pin", replicaCell + "/" + pinName);
                item.put("net", sourceNet.certificateNetName());
                boundaryPins.add(item);
            }
        }
        if (boundaryPins.isEmpty()) {
            evidenceError = firstEvidenceError(
                evidenceError,
                "post_apply_boundary_net_mismatch: no preserved FF boundary-pin evidence after mutation"
            );
        }
        return new PostMutationEvidence(
            originalSinks,
            sinkPartition,
            sinkRepartition,
            boundaryPins,
            evidenceError
        );
    }

    private static String groupIdForDriver(
        ReplicationApplyPlan plan,
        List<String> replicaCells,
        String driver
    ) {
        if (driver.equals(plan.driverPin)) {
            return "original";
        }
        for (int index = 0; index < replicaCells.size(); index++) {
            if (driver.equals(replicaCells.get(index) + "/Q")) {
                return "replica_" + index;
            }
        }
        return "unknown";
    }

    private static String connectedNetNameStrict(
        Design design,
        String cellName,
        String logicalPinName
    ) {
        Cell cell = design.getCell(cellName);
        if (cell == null || cell.getSiteInst() == null) {
            return null;
        }
        try {
            String siteWire = cell.getSiteWireNameFromLogicalPin(logicalPinName);
            if (siteWire == null || siteWire.isEmpty()) {
                return null;
            }
            Net net = cell.getSiteInst().getNetFromSiteWire(siteWire);
            if (net == null || net.getName() == null || net.getName().isEmpty()) {
                return null;
            }
            return net.getName();
        } catch (RuntimeException exc) {
            return null;
        }
    }

    private static PinNetEvidence pinNetEvidence(
        Design design,
        String cellName,
        String logicalPinName
    ) {
        String physicalNetName = connectedNetNameStrict(design, cellName, logicalPinName);
        EDIFNet logicalNet = null;
        String logicalNetName = null;
        Cell cell = design.getCell(cellName);
        if (cell != null && cell.getEDIFCellInst() != null) {
            try {
                EDIFPortInst portInst = cell.getEDIFCellInst().getPortInst(logicalPinName);
                if (portInst != null) {
                    logicalNet = portInst.getNet();
                    if (logicalNet == null) {
                        logicalNet = portInst.getInternalNet();
                    }
                    if (logicalNet != null) {
                        logicalNetName = logicalNet.getName();
                    }
                }
            } catch (RuntimeException ignored) {
                logicalNet = null;
                logicalNetName = null;
            }
        }
        return new PinNetEvidence(physicalNetName, logicalNet, logicalNetName);
    }

    private static String firstEvidenceError(String current, String next) {
        return current == null ? next : current;
    }

    private static RwRouteRepairEvidence repairFanoutUnroutedPinsWithRwRoute(Design design) {
        try {
            PartialRouter.preprocess(design);
            List<SitePinInst> beforePins = PartialRouter.getUnroutedPins(design);
            if (beforePins.isEmpty()) {
                return RwRouteRepairEvidence.ok("partial_router_unrouted_pins_v1", List.of(), List.of());
            }
            Design routedDesign = PartialRouter.routeDesignPartialNonTimingDriven(
                design,
                beforePins,
                false
            );
            List<SitePinInst> afterPins = PartialRouter.getUnroutedPins(routedDesign);
            return RwRouteRepairEvidence.ok(
                "partial_router_unrouted_pins_v1",
                sitePinEvidenceNames(beforePins),
                sitePinEvidenceNames(afterPins)
            );
        } catch (RuntimeException exc) {
            throw new IllegalStateException(
                "RapidWright partial route repair failed after FF fanout split: "
                    + exc.getMessage(),
                exc
            );
        }
    }

    private static List<String> sitePinEvidenceNames(Collection<SitePinInst> pins) {
        List<String> names = new ArrayList<>();
        for (SitePinInst pin : pins) {
            if (pin == null) {
                continue;
            }
            String site = pin.getSiteInstName();
            String sitePin = pin.getSitePinName();
            if (site != null && !site.isEmpty() && sitePin != null && !sitePin.isEmpty()) {
                names.add(site + "/" + sitePin);
            } else if (pin.getName() != null && !pin.getName().isEmpty()) {
                names.add(pin.getName());
            }
        }
        return uniqueStrings(names);
    }

    private static List<String> siteNamesFromPins(Collection<SitePinInst> pins) {
        List<String> names = new ArrayList<>();
        for (SitePinInst pin : pins) {
            if (pin == null) {
                continue;
            }
            String site = pin.getSiteInstName();
            if (site != null && !site.isEmpty()) {
                names.add(site);
            }
        }
        return uniqueStrings(names);
    }

    private static String sitePinIdentity(SitePinInst pin) {
        if (pin == null) {
            return "";
        }
        String site = pin.getSiteInstName();
        String sitePin = pin.getSitePinName();
        if (site != null && !site.isEmpty() && sitePin != null && !sitePin.isEmpty()) {
            return site + "/" + sitePin;
        }
        String name = pin.getName();
        return name == null ? "" : name;
    }

    private static final class RwRouteRepairEvidence {
        private final String status;
        private final String method;
        private final List<String> beforePins;
        private final List<String> afterPins;

        private RwRouteRepairEvidence(
            String status,
            String method,
            List<String> beforePins,
            List<String> afterPins
        ) {
            this.status = status;
            this.method = method;
            this.beforePins = beforePins;
            this.afterPins = afterPins;
        }

        private static RwRouteRepairEvidence notRun() {
            return new RwRouteRepairEvidence("not_run", "none", List.of(), List.of());
        }

        private static RwRouteRepairEvidence ok(
            String method,
            List<String> beforePins,
            List<String> afterPins
        ) {
            return new RwRouteRepairEvidence("ok", method, beforePins, afterPins);
        }

        private Map<String, Object> toMap() {
            Map<String, Object> result = new LinkedHashMap<>();
            result.put("status", status);
            result.put("method", method);
            result.put("unrouted_pin_count_before", beforePins.size());
            result.put("unrouted_pin_count_after", afterPins.size());
            result.put("unrouted_pins_before", beforePins);
            result.put("unrouted_pins_after", afterPins);
            return result;
        }
    }

    private static final class PinNetEvidence {
        private final String physicalNetName;
        private final EDIFNet logicalNet;
        private final String logicalNetName;

        private PinNetEvidence(
            String physicalNetName,
            EDIFNet logicalNet,
            String logicalNetName
        ) {
            this.physicalNetName = physicalNetName;
            this.logicalNet = logicalNet;
            this.logicalNetName = logicalNetName;
        }

        private boolean sameNet(PinNetEvidence other) {
            if (other == null) {
                return false;
            }
            if (
                logicalNet != null
                    && other.logicalNet != null
                    && (logicalNet == other.logicalNet || logicalNet.equals(other.logicalNet))
            ) {
                return true;
            }
            if (
                physicalNetName != null
                    && other.physicalNetName != null
                    && physicalNetName.equals(other.physicalNetName)
            ) {
                return true;
            }
            int leftStatic = staticNetValue(certificateNetName());
            int rightStatic = staticNetValue(other.certificateNetName());
            if (leftStatic >= 0 && leftStatic == rightStatic) {
                return true;
            }
            return logicalNetName != null
                && other.logicalNetName != null
                && logicalNetName.equals(other.logicalNetName)
                && physicalNetName == null
                && other.physicalNetName == null;
        }

        private String certificateNetName() {
            if (physicalNetName != null && !physicalNetName.isEmpty()) {
                return physicalNetName;
            }
            if (logicalNetName != null && !logicalNetName.isEmpty()) {
                return logicalNetName;
            }
            return "";
        }
    }

    private static final class LogicalPin {
        private final String cellName;
        private final String pinName;

        private LogicalPin(String cellName, String pinName) {
            this.cellName = cellName;
            this.pinName = pinName;
        }

        private static LogicalPin from(String logicalPin) {
            int index = logicalPin.lastIndexOf('/');
            if (index <= 0 || index >= logicalPin.length() - 1) {
                return null;
            }
            return new LogicalPin(
                logicalPin.substring(0, index),
                logicalPin.substring(index + 1)
            );
        }
    }

    private static final class SinkRecoveryResult {
        private final List<String> logicalPins;
        private final List<String> checkedEvidenceSources;
        private final Map<String, Object> ambiguityReport;
        private final Map<String, Object> groupedSinkProof;

        private SinkRecoveryResult(
            List<String> logicalPins,
            List<String> checkedEvidenceSources,
            Map<String, Object> ambiguityReport,
            Map<String, Object> groupedSinkProof
        ) {
            this.logicalPins = List.copyOf(logicalPins);
            this.checkedEvidenceSources = List.copyOf(checkedEvidenceSources);
            this.ambiguityReport = new LinkedHashMap<>(ambiguityReport);
            this.groupedSinkProof = new LinkedHashMap<>(groupedSinkProof);
        }

        private static SinkRecoveryResult ok(
            List<String> logicalPins,
            List<String> checkedEvidenceSources
        ) {
            return new SinkRecoveryResult(
                logicalPins,
                checkedEvidenceSources,
                Map.of(),
                Map.of()
            );
        }

        private static SinkRecoveryResult okGrouped(
            List<String> logicalPins,
            List<String> checkedEvidenceSources,
            Map<String, Object> groupedSinkProof
        ) {
            return new SinkRecoveryResult(
                logicalPins,
                checkedEvidenceSources,
                Map.of(),
                groupedSinkProof
            );
        }
    }

    private static final class SinkLogicalPinEvidence {
        private final String cellName;
        private final String logicalPinName;
        private final String cellType;
        private final String siteName;
        private final String belName;
        private final boolean sourceNetMatches;
        private final boolean physicalNetMatches;
        private final boolean logicalNetMatches;
        private final boolean reachesSitePin;
        private final boolean exactSitePinProof;
        private final boolean strictSiteWireEdifProof;
        private final boolean siteWireMatches;
        private final String physicalNetName;
        private final String logicalNetName;
        private final String physicalPinMapping;
        private final String logicalSiteWire;
        private final String physicalSiteWire;
        private final String logicalSitePin;
        private final String physicalSitePin;
        private final List<String> correspondingSitePins;

        private SinkLogicalPinEvidence(
            String cellName,
            String logicalPinName,
            String cellType,
            String siteName,
            String belName,
            boolean sourceNetMatches,
            boolean physicalNetMatches,
            boolean logicalNetMatches,
            boolean reachesSitePin,
            boolean exactSitePinProof,
            boolean strictSiteWireEdifProof,
            boolean siteWireMatches,
            String physicalNetName,
            String logicalNetName,
            String physicalPinMapping,
            String logicalSiteWire,
            String physicalSiteWire,
            String logicalSitePin,
            String physicalSitePin,
            List<String> correspondingSitePins
        ) {
            this.cellName = cellName;
            this.logicalPinName = logicalPinName;
            this.cellType = cellType;
            this.siteName = siteName;
            this.belName = belName;
            this.sourceNetMatches = sourceNetMatches;
            this.physicalNetMatches = physicalNetMatches;
            this.logicalNetMatches = logicalNetMatches;
            this.reachesSitePin = reachesSitePin;
            this.exactSitePinProof = exactSitePinProof;
            this.strictSiteWireEdifProof = strictSiteWireEdifProof;
            this.siteWireMatches = siteWireMatches;
            this.physicalNetName = physicalNetName;
            this.logicalNetName = logicalNetName;
            this.physicalPinMapping = physicalPinMapping;
            this.logicalSiteWire = logicalSiteWire;
            this.physicalSiteWire = physicalSiteWire;
            this.logicalSitePin = logicalSitePin;
            this.physicalSitePin = physicalSitePin;
            this.correspondingSitePins = List.copyOf(correspondingSitePins);
        }

        private Map<String, Object> toMap() {
            Map<String, Object> result = new LinkedHashMap<>();
            result.put("logical_pin", cellName + "/" + logicalPinName);
            result.put("cell_type", cellType);
            result.put("site", siteName);
            result.put("bel", belName);
            result.put("physical_net_matches", physicalNetMatches);
            result.put("logical_net_matches", logicalNetMatches);
            result.put("reaches_site_pin", reachesSitePin);
            result.put("exact_site_pin_proof", exactSitePinProof);
            result.put("strict_site_wire_edif_proof", strictSiteWireEdifProof);
            result.put("site_wire_matches", siteWireMatches);
            result.put("physical_net", physicalNetName);
            result.put("logical_net", logicalNetName);
            result.put("physical_pin_mapping", physicalPinMapping);
            result.put("logical_site_wire", logicalSiteWire);
            result.put("physical_site_wire", physicalSiteWire);
            result.put("logical_site_pin", logicalSitePin);
            result.put("physical_site_pin", physicalSitePin);
            result.put("corresponding_site_pins", correspondingSitePins);
            return result;
        }
    }

    private static final class RecoveredSinkSet {
        private final List<String> logicalPins;
        private final Map<String, String> physicalSitePins;
        private final Map<String, SinkSiteEvidence> sinkSiteEvidence;
        private final String evidenceError;
        private final Map<String, Object> sinkRecoveryAmbiguity;
        private final List<Map<String, Object>> groupedSinkProofs;

        private RecoveredSinkSet(
            List<String> logicalPins,
            Map<String, String> physicalSitePins,
            Map<String, SinkSiteEvidence> sinkSiteEvidence,
            String evidenceError,
            Map<String, Object> sinkRecoveryAmbiguity,
            List<Map<String, Object>> groupedSinkProofs
        ) {
            this.logicalPins = logicalPins;
            this.physicalSitePins = physicalSitePins;
            this.sinkSiteEvidence = sinkSiteEvidence;
            this.evidenceError = evidenceError;
            this.sinkRecoveryAmbiguity = new LinkedHashMap<>(sinkRecoveryAmbiguity);
            this.groupedSinkProofs = copyMapList(groupedSinkProofs);
        }

        private static RecoveredSinkSet ok(
            List<String> logicalPins,
            Map<String, String> physicalSitePins,
            Map<String, SinkSiteEvidence> sinkSiteEvidence
        ) {
            return ok(logicalPins, physicalSitePins, sinkSiteEvidence, List.of());
        }

        private static RecoveredSinkSet ok(
            List<String> logicalPins,
            Map<String, String> physicalSitePins,
            Map<String, SinkSiteEvidence> sinkSiteEvidence,
            List<Map<String, Object>> groupedSinkProofs
        ) {
            return new RecoveredSinkSet(
                List.copyOf(logicalPins),
                new LinkedHashMap<>(physicalSitePins),
                new LinkedHashMap<>(sinkSiteEvidence),
                null,
                Map.of(),
                groupedSinkProofs
            );
        }

        private static RecoveredSinkSet error(String message) {
            return error(message, Map.of());
        }

        private static RecoveredSinkSet error(
            String message,
            Map<String, Object> sinkRecoveryAmbiguity
        ) {
            return new RecoveredSinkSet(
                List.of(),
                Map.of(),
                Map.of(),
                message,
                sinkRecoveryAmbiguity,
                List.of()
            );
        }

        private String siteEvidenceError() {
            for (String logicalPin : logicalPins) {
                SinkSiteEvidence evidence = sinkSiteEvidence.get(logicalPin);
                if (evidence == null
                    || evidence.siteName == null
                    || evidence.siteName.isEmpty()
                    || !evidence.hasCoordinates()) {
                    return "FF-driver sink lacks placement-region evidence: " + logicalPin;
                }
            }
            return null;
        }
    }

    private static final class SinkSiteEvidence {
        private final String physicalSitePin;
        private final String siteName;
        private final String clockRegion;
        private final int siteX;
        private final int siteY;

        private SinkSiteEvidence(
            String physicalSitePin,
            String siteName,
            String clockRegion,
            int siteX,
            int siteY
        ) {
            this.physicalSitePin = physicalSitePin;
            this.siteName = siteName;
            this.clockRegion = clockRegion;
            this.siteX = siteX;
            this.siteY = siteY;
        }

        private static SinkSiteEvidence fromSitePin(SitePinInst pin) {
            Site site = pin.getSite();
            String siteName = site == null ? "" : site.getName();
            String clockRegion = "";
            int siteX = Integer.MIN_VALUE;
            int siteY = Integer.MIN_VALUE;
            if (site != null) {
                if (site.getClockRegion() != null) {
                    clockRegion = String.valueOf(site.getClockRegion());
                }
                siteX = site.getInstanceX();
                siteY = site.getInstanceY();
            }
            return new SinkSiteEvidence(pin.getName(), siteName, clockRegion, siteX, siteY);
        }

        private static SinkSiteEvidence synthetic(
            String physicalSitePin,
            String siteName,
            String clockRegion,
            int siteX,
            int siteY
        ) {
            return new SinkSiteEvidence(physicalSitePin, siteName, clockRegion, siteX, siteY);
        }

        private boolean hasCoordinates() {
            return siteX != Integer.MIN_VALUE && siteY != Integer.MIN_VALUE;
        }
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

    private static final class FfSourceClassEvidence {
        private final String classification;
        private final String rejectionReason;
        private final String message;
        private final Map<String, Object> evidence;

        private FfSourceClassEvidence(
            String classification,
            String rejectionReason,
            String message,
            Map<String, Object> evidence
        ) {
            this.classification = classification;
            this.rejectionReason = rejectionReason;
            this.message = message;
            this.evidence = new LinkedHashMap<>(evidence);
        }

        private boolean isDataDriver() {
            return "data_ff_driver".equals(classification);
        }

        private Map<String, Object> toMap() {
            return new LinkedHashMap<>(evidence);
        }
    }

    private static final class PostMutationEvidence {
        private final List<Map<String, Object>> originalSinks;
        private final List<Map<String, Object>> sinkPartition;
        private final Map<String, List<String>> sinkRepartition;
        private final List<Map<String, Object>> preservedBoundaryPins;
        private final String evidenceError;

        private PostMutationEvidence(
            List<Map<String, Object>> originalSinks,
            List<Map<String, Object>> sinkPartition,
            Map<String, List<String>> sinkRepartition,
            List<Map<String, Object>> preservedBoundaryPins,
            String evidenceError
        ) {
            this.originalSinks = originalSinks;
            this.sinkPartition = sinkPartition;
            this.sinkRepartition = sinkRepartition;
            this.preservedBoundaryPins = preservedBoundaryPins;
            this.evidenceError = evidenceError;
        }
    }

    private static String resetPinForPrimitive(String primitiveType) {
        if (primitiveType == null) {
            return null;
        }
        return switch (primitiveType) {
            case "FDRE" -> "R";
            case "FDSE" -> "S";
            case "FDCE" -> "CLR";
            case "FDPE" -> "PRE";
            default -> null;
        };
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

    private static final class ResolvedBranch {
        private final Net net;
        private final List<SitePinInst> sinkPins;
        private final String sinkPinName;
        private final int pipCountBefore;
        private final String branchJson;
        private final String routeSignature;
        private final String rejectionReason;
        private final String message;

        private ResolvedBranch(
            Net net,
            List<SitePinInst> sinkPins,
            String sinkPinName,
            int pipCountBefore,
            String branchJson,
            String routeSignature,
            String rejectionReason,
            String message
        ) {
            this.net = net;
            this.sinkPins = sinkPins;
            this.sinkPinName = sinkPinName;
            this.pipCountBefore = pipCountBefore;
            this.branchJson = branchJson;
            this.routeSignature = routeSignature;
            this.rejectionReason = rejectionReason;
            this.message = message;
        }

        private static ResolvedBranch rejected(String reason, String message) {
            return new ResolvedBranch(null, List.of(), "", 0, "", "", reason, message);
        }
    }
}
