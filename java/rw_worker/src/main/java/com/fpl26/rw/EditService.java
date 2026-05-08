package com.fpl26.rw;

import com.fpl26.rw.dto.EditRequest;
import com.fpl26.rw.dto.EditResponse;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SitePinInst;
import com.xilinx.rapidwright.eco.FanOutOptimization;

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
    private static final int CONTROL_SCOPE_MAX_PHYSICAL_SINK_PINS = 4;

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
        try {
            store.requireCurrentForIdentity(
                sourceIdentity.path,
                sourceIdentity.byteCount,
                sourceIdentity.sha256
            );
        } catch (IllegalArgumentException exc) {
            return error("rapidwright_checkpoint_identity_mismatch", exc.getMessage());
        }
        return error(
            "replication_planning_not_implemented",
            "clustered replication planning contract is present; primitive planning is not implemented in seam 3",
            "\"planner_contract\":" + replicationPlannerContractJson(
                actionId,
                sourceIdentityJson,
                allowedReplicationTypes,
                criticalPathObjects.size()
            )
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
        if (!embeddedPlanDigest.isEmpty() && !embeddedPlanDigest.equals(planDigest)) {
            return error("replication_plan_digest_mismatch", "plan_digest does not match replication_plan.plan_digest");
        }
        ReplicationApplyPlan plan;
        try {
            plan = ReplicationApplyPlan.fromJson(planJson);
        } catch (IllegalArgumentException exc) {
            return error("invalid_replication_plan", exc.getMessage());
        }
        if (!plan.replicationType.equals("ff_driver_fanout_replication_v1")) {
            return error(
                "unsupported_replication_type",
                "seam 3 apply supports only ff_driver_fanout_replication_v1"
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
        String partitionError = plan.partitionCoverageError();
        if (partitionError != null) {
            return error("invalid_replication_plan", partitionError);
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

        Net sourceNet = design.getNet(plan.sourceNetName);
        if (sourceNet == null) {
            return error("unresolved_replication_source", "source net not found: " + plan.sourceNetName);
        }
        Cell sourceCell = design.getCell(plan.sourceCellName);
        if (sourceCell == null) {
            return error("unresolved_replication_source", "source cell not found: " + plan.sourceCellName);
        }
        if (!plan.sourceObjectKind.equals("ff") || !isSupportedFlipFlop(sourceCell)) {
            return error(
                "unsupported_replication_driver",
                "ff_driver_fanout_replication_v1 requires a supported flip-flop driver"
            );
        }
        if (sourceNet.isStaticNet() || sourceNet.isClockNet() || staticLike(sourceNet.getName()) || clockLike(sourceNet.getName())) {
            return error("unsupported_replication_driver", "clock/static source net rejected: " + sourceNet.getName());
        }
        if (routeFixed(sourceNet)) {
            return error("fixed_route_replication_source", "fixed-route source net rejected: " + sourceNet.getName());
        }

        Set<String> beforeCells = cellNameSet(design);
        Set<String> beforeNets = netNameSet(design);
        boolean mutationStarted = false;
        try {
            mutationStarted = true;
            FanOutOptimization.cutFanOutOfRoutedNet(
                design,
                sourceNet,
                plan.selectedReplicaCount,
                actionParams.onlyUseEmptySites
            );
            ReplicationChangeSet changes = ReplicationChangeSet.fromDesignDiff(
                design,
                beforeCells,
                beforeNets,
                plan.sourceNetName
            );
            String changeError = changes.validationError(plan, actionParams);
            if (changeError != null) {
                String recovery = recoverSourceAfterReplicationFailure(sourceIdentity);
                if (!recovery.isEmpty()) {
                    return error("rapidwright_recovery_failed", changeError + recovery);
                }
                return error("replication_change_scope_invalid", changeError);
            }
            DcpStore.CheckpointState candidateState = store.writeCurrent(candidateDcp);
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
                planDigest
            );
            return "\"status\":\"ok\""
                + ",\"candidate_dcp_path\":\"" + JsonSupport.escape(candidateDcp.toString()) + "\""
                + ",\"source_checkpoint_identity\":" + jsonValue(sourceIdentity.toMap(), false)
                + ",\"candidate_checkpoint_identity\":" + jsonValue(candidateIdentityMap(candidateState), false)
                + ",\"replication_plan\":" + planJson
                + ",\"replication_certificate\":" + jsonValue(certificate, false)
                + ",\"repair_scope\":" + jsonValue(changes.repairScope(actionParams.repairMode), false)
                + ",\"changed_objects\":" + jsonValue(changes.changedObjects(), false);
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
        return physicalPinName == null ? null : cell.getSiteInst().getSitePinInst(physicalPinName);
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
        String upper = netName.toUpperCase(Locale.ROOT);
        return upper.contains("CLOCK")
            || upper.contains("BUFG")
            || upper.endsWith("_CLK")
            || upper.contains("_CLK_")
            || upper.contains("CLK[");
    }

    private static boolean controlLike(String netName) {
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

    private static String replicationPlannerContractJson(
        String actionId,
        String sourceIdentityJson,
        List<String> allowedReplicationTypes,
        int timingPathCount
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
                "source_net",
                "driver_pin"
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
                "site",
                "bel",
                "reason_tags"
            ))
            + ",\"candidate_object_pool_count\":0"
            + ",\"rejected_counts_by_reason\":{}"
            + ",\"requires_plan_digest\":true"
            + "}";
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

    private String recoverSourceAfterReplicationFailure(CheckpointIdentityRequest sourceIdentity) {
        try {
            store.reloadFrom(sourceIdentity.path);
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
        String planDigest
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
        certificate.put("original_sinks", plan.originalSinks());
        certificate.put("sink_partition", plan.sinkPartition(changes));
        certificate.put("replica_map", changes.replicaMap(plan));
        certificate.put("preserved_boundary_pins", changes.preservedBoundaryPins(plan));
        certificate.put("changed_objects", changes.changedObjects());
        certificate.put("vivado_repair_scope", changes.repairScope(actionParams.repairMode));
        certificate.put("worker_evidence", Map.of(
            "method",
            "fanout_optimization_cut_fanout_v1",
            "worker_version",
            "p6-seam3-rw-worker",
            "plan_digest",
            planDigest
        ));
        certificate.put("variant_proof", Map.of(
            "ff_driver_fanout",
            changes.ffDriverFanoutProof(plan)
        ));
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
    }

    private static final class ReplicationApplyPlan {
        private final String replicationType;
        private final String sourceObjectKind;
        private final String sourceCellName;
        private final String sourceNetName;
        private final String driverPin;
        private final int selectedReplicaCount;
        private final List<SinkGroup> sinkGroups;
        private final List<String> originalSinkPins;

        private ReplicationApplyPlan(
            String replicationType,
            String sourceObjectKind,
            String sourceCellName,
            String sourceNetName,
            String driverPin,
            int selectedReplicaCount,
            List<SinkGroup> sinkGroups,
            List<String> originalSinkPins
        ) {
            this.replicationType = replicationType;
            this.sourceObjectKind = sourceObjectKind;
            this.sourceCellName = sourceCellName;
            this.sourceNetName = sourceNetName;
            this.driverPin = driverPin;
            this.selectedReplicaCount = selectedReplicaCount;
            this.sinkGroups = sinkGroups;
            this.originalSinkPins = originalSinkPins;
        }

        private static ReplicationApplyPlan fromJson(String planJson) {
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
                JsonSupport.requiredStringField(planJson, "replication_type"),
                JsonSupport.requiredStringField(selectedObjectJson, "source_object_kind"),
                sourceCellName,
                JsonSupport.requiredStringField(selectedObjectJson, "source_net"),
                JsonSupport.requiredStringField(selectedObjectJson, "driver_pin"),
                JsonSupport.requiredIntField(planJson, "selected_replica_count"),
                groups,
                uniqueStrings(originalPins)
            );
        }

        private String partitionCoverageError() {
            if (selectedReplicaCount <= 0) {
                return "selected_replica_count must be positive";
            }
            if (originalSinkPins.isEmpty()) {
                return "original sink set is empty";
            }
            Set<String> expected = new LinkedHashSet<>(originalSinkPins);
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
                return "sink partition must cover every original sink exactly once";
            }
            return null;
        }

        private List<String> reasonTags() {
            return List.of(
                "fanout_optimization_cut_fanout",
                "rw_source_identity_revalidated"
            );
        }

        private Map<String, Object> sourceObject(ReplicationChangeSet changes) {
            Map<String, Object> source = new LinkedHashMap<>();
            source.put("source_object_kind", "ff");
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
            source.put("is_broad_control", false);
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

    private static final class ReplicationChangeSet {
        private final Design design;
        private final String sourceNetName;
        private final String sourcePrimitiveType;
        private final String sourcePhysicalDriverPin;
        private final List<String> replicaCells;
        private final List<String> replicaNets;
        private final List<String> changedNets;

        private ReplicationChangeSet(
            Design design,
            String sourceNetName,
            String sourcePrimitiveType,
            String sourcePhysicalDriverPin,
            List<String> replicaCells,
            List<String> replicaNets,
            List<String> changedNets
        ) {
            this.design = design;
            this.sourceNetName = sourceNetName;
            this.sourcePrimitiveType = sourcePrimitiveType;
            this.sourcePhysicalDriverPin = sourcePhysicalDriverPin;
            this.replicaCells = replicaCells;
            this.replicaNets = replicaNets;
            this.changedNets = changedNets;
        }

        private static ReplicationChangeSet fromDesignDiff(
            Design design,
            Set<String> beforeCells,
            Set<String> beforeNets,
            String sourceNetName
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
            List<String> changedNets = new ArrayList<>();
            changedNets.add(sourceNetName);
            for (String name : newNets) {
                if (!changedNets.contains(name)) {
                    changedNets.add(name);
                }
            }
            Net sourceNet = design.getNet(sourceNetName);
            SitePinInst sourcePin = sourceNet == null ? null : sourceNet.getSource();
            Cell sourceCell = null;
            String primitiveType = null;
            if (sourcePin != null) {
                String pinName = sourcePin.getName();
                for (Cell cell : design.getCells()) {
                    if (cell.getSiteInst() != null
                        && cell.getSiteInst().equals(sourcePin.getSiteInst())) {
                        sourceCell = cell;
                        primitiveType = cell.getType();
                        break;
                    }
                }
                return new ReplicationChangeSet(
                    design,
                    sourceNetName,
                    primitiveType,
                    pinName,
                    newCells,
                    newNets,
                    changedNets
                );
            }
            return new ReplicationChangeSet(
                design,
                sourceNetName,
                null,
                null,
                newCells,
                newNets,
                changedNets
            );
        }

        private String validationError(
            ReplicationApplyPlan plan,
            ReplicationActionParams actionParams
        ) {
            if (replicaCells.isEmpty() || replicaNets.isEmpty()) {
                return "FanOutOptimization did not create replica cells and nets";
            }
            if (replicaCells.size() != plan.selectedReplicaCount) {
                return "created replica cell count does not match selected_replica_count";
            }
            if (plan.originalSinkPins.size() > actionParams.maxCandidateSinks) {
                return "candidate sink count exceeds max_candidate_sinks";
            }
            if (replicaCells.size() > actionParams.maxChangedCells) {
                return "changed cell count exceeds max_changed_cells";
            }
            if (changedNets.size() > actionParams.maxChangedNets) {
                return "changed net count exceeds max_changed_nets";
            }
            return null;
        }

        private Map<String, Object> selectedActualValues(ReplicationApplyPlan plan) {
            Map<String, Object> values = new LinkedHashMap<>();
            values.put("selected_replica_count", replicaCells.size());
            values.put("selected_sink_group_count", plan.sinkGroups.size());
            values.put("candidate_sink_count", plan.originalSinkPins.size());
            values.put("cone_cell_count", 0);
            values.put("cone_depth", 0);
            values.put("changed_cell_count", replicaCells.size());
            values.put("changed_net_count", changedNets.size());
            return values;
        }

        private Map<String, Object> changedObjects() {
            Map<String, Object> changed = new LinkedHashMap<>();
            changed.put("logical_cells", replicaCells);
            changed.put("logical_nets", changedNets);
            changed.put("physical_cells", replicaCells);
            changed.put("physical_nets", changedNets);
            changed.put("site_instances", replicaSites());
            return changed;
        }

        private Map<String, Object> repairScope(String repairMode) {
            Map<String, Object> scope = new LinkedHashMap<>();
            scope.put("mode", repairMode);
            scope.put("net_names", changedNets);
            scope.put("cell_names", replicaCells);
            scope.put("pin_names", List.of());
            return scope;
        }

        private List<Map<String, Object>> replicaMap(ReplicationApplyPlan plan) {
            List<Map<String, Object>> replicas = new ArrayList<>();
            for (int index = 0; index < replicaCells.size(); index++) {
                String cellName = replicaCells.get(index);
                Cell cell = design.getCell(cellName);
                Map<String, Object> item = new LinkedHashMap<>();
                item.put("replica_id", "replica_" + index);
                item.put("original_driver", plan.sourceCellName);
                item.put("replica_driver_cell", cellName);
                item.put("replica_driver_pin", replicaDriverPin(index));
                item.put("replica_net", replicaNet(index));
                item.put("placement_site", cell == null ? null : cell.getSiteName());
                item.put("placement_bel", cell == null ? null : cell.getBELName());
                item.put("source_to_replica", "ff_clone");
                replicas.add(item);
            }
            return replicas;
        }

        private List<Map<String, Object>> preservedBoundaryPins(ReplicationApplyPlan plan) {
            List<Map<String, Object>> pins = new ArrayList<>();
            List<String> boundaryPins = new ArrayList<>();
            boundaryPins.add("D");
            boundaryPins.add("C");
            boundaryPins.add("CE");
            String resetPin = resetPinForPrimitive(sourcePrimitiveType);
            if (resetPin != null) {
                boundaryPins.add(resetPin);
            }
            for (int replicaIndex = 0; replicaIndex < replicaCells.size(); replicaIndex++) {
                for (String pin : uniqueStrings(boundaryPins)) {
                    Map<String, Object> item = new LinkedHashMap<>();
                    item.put("source_pin", plan.sourceCellName + "/" + pin);
                    item.put("replica_pin", replicaCells.get(replicaIndex) + "/" + pin);
                    item.put("net", connectedNetName(plan.sourceCellName, pin));
                    pins.add(item);
                }
            }
            if (pins.isEmpty()) {
                Map<String, Object> fallback = new LinkedHashMap<>();
                fallback.put("source_pin", plan.sourceCellName + "/D");
                fallback.put("replica_pin", replicaCells.get(0) + "/D");
                fallback.put("net", plan.sourceCellName + "/D");
                pins.add(fallback);
            }
            return pins;
        }

        private Map<String, Object> ffDriverFanoutProof(ReplicationApplyPlan plan) {
            Map<String, Object> proof = new LinkedHashMap<>();
            proof.put("original_ff", plan.sourceCellName);
            proof.put("clock_pin", plan.sourceCellName + "/C");
            String resetPin = resetPinForPrimitive(sourcePrimitiveType);
            List<String> controls = new ArrayList<>();
            controls.add(plan.sourceCellName + "/CE");
            if (resetPin != null) {
                controls.add(plan.sourceCellName + "/" + resetPin);
            }
            proof.put("control_pins", controls);
            proof.put("data_pin", plan.sourceCellName + "/D");
            proof.put("sink_repartition", sinkRepartition(plan));
            proof.put("replica_ffs", replicaCells);
            return proof;
        }

        private Map<String, Object> sinkRepartition(ReplicationApplyPlan plan) {
            Map<String, Object> reassignment = new LinkedHashMap<>();
            for (int index = 0; index < plan.sinkGroups.size(); index++) {
                SinkGroup group = plan.sinkGroups.get(index);
                int replicaIndex = ReplicationApplyPlan.replicaIndexForGroup(
                    group.groupId,
                    index
                );
                String driver = replicaIndex >= 0
                    ? replicaDriverPin(replicaIndex)
                    : plan.driverPin;
                reassignment.put(driver, group.sinkPins);
            }
            return reassignment;
        }

        private String replicaDriverPin(int index) {
            String cell = replicaCells.get(Math.min(index, replicaCells.size() - 1));
            return cell + "/Q";
        }

        private String replicaNet(int index) {
            if (replicaNets.isEmpty()) {
                return sourceNetName;
            }
            return replicaNets.get(Math.min(index, replicaNets.size() - 1));
        }

        private List<String> replicaSites() {
            List<String> sites = new ArrayList<>();
            for (String cellName : replicaCells) {
                Cell cell = design.getCell(cellName);
                if (cell != null && cell.getSiteName() != null && !cell.getSiteName().isEmpty()) {
                    sites.add(cell.getSiteName());
                }
            }
            return uniqueStrings(sites);
        }

        private String connectedNetName(String cellName, String logicalPinName) {
            Cell cell = design.getCell(cellName);
            if (cell == null || cell.getSiteInst() == null) {
                return cellName + "/" + logicalPinName;
            }
            try {
                String siteWire = cell.getSiteWireNameFromLogicalPin(logicalPinName);
                Net net = cell.getSiteInst().getNetFromSiteWire(siteWire);
                return net == null ? cellName + "/" + logicalPinName : net.getName();
            } catch (RuntimeException exc) {
                return cellName + "/" + logicalPinName;
            }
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
