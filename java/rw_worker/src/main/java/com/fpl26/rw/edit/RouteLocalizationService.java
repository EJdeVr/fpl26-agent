package com.fpl26.rw.edit;

import com.fpl26.rw.DcpStore;
import com.fpl26.rw.JsonSupport;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SitePinInst;

import java.io.IOException;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

import static com.fpl26.rw.edit.EditErrors.error;
import static com.fpl26.rw.edit.EditJson.intMapJson;
import static com.fpl26.rw.edit.EditJson.stringArrayJson;
import static com.fpl26.rw.edit.NetSafety.clockLike;
import static com.fpl26.rw.edit.NetSafety.controlLike;
import static com.fpl26.rw.edit.NetSafety.routeFixed;
import static com.fpl26.rw.edit.NetSafety.staticLike;
import static com.fpl26.rw.edit.SinkRecovery.safeSitePinFromLogicalPin;
import static com.fpl26.rw.edit.SinkRecovery.sitePinFromPhysicalMapping;

public final class RouteLocalizationService {
    private static final int CONTROL_SCOPE_MAX_PHYSICAL_SINK_PINS = 4;

    private final DcpStore store;

    public RouteLocalizationService(DcpStore store) {
        this.store = store;
    }

    public String localizeUnroute(String paramsJson) throws IOException {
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
