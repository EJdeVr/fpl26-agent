package com.fpl26.rw;

import com.fpl26.rw.dto.EditRequest;
import com.fpl26.rw.dto.EditResponse;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SitePinInst;

import java.io.IOException;
import java.lang.reflect.Method;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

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
            "clustered replication planning contract is present; primitive planning is not implemented in seam 2",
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
        try {
            validateReplicationActionParams(actionParamsJson);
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
            "replication_apply_not_implemented",
            "clustered replication apply contract is present; candidate mutation is not implemented in seam 2",
            "\"candidate_dcp_path\":\"" + JsonSupport.escape(candidateDcp.toString()) + "\""
                + ",\"plan_digest\":\"" + JsonSupport.escape(planDigest) + "\""
        );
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

    private static String error(String reason, String message) {
        return error(reason, message, "");
    }

    private static String error(String reason, String message, String extraFields) {
        return "\"status\":\"error\""
            + ",\"rejection_reason\":\"" + JsonSupport.escape(reason) + "\""
            + ",\"message\":\"" + JsonSupport.escape(message) + "\""
            + (extraFields.isEmpty() ? "" : "," + extraFields);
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
