package com.fpl26.rw.edit.lut;

import com.fpl26.rw.edit.BoundaryEvidence.BoundaryNetEvidence;
import com.fpl26.rw.edit.BoundaryProof;
import com.fpl26.rw.edit.ReplicationModels.PinNetEvidence;
import com.fpl26.rw.edit.ReplicationModels.PlacementTarget;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SitePinInst;

import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static com.fpl26.rw.edit.BoundaryEvidence.boundaryNetEvidence;
import static com.fpl26.rw.edit.BoundaryEvidence.physicalDriverCellForNet;
import static com.fpl26.rw.edit.NetSafety.clockLike;
import static com.fpl26.rw.edit.NetSafety.controlLike;
import static com.fpl26.rw.edit.NetSafety.routeFixed;
import static com.fpl26.rw.edit.NetSafety.safeVivadoRepairNet;
import static com.fpl26.rw.edit.NetSafety.staticLike;
import static com.fpl26.rw.edit.PostMutationEvidence.connectedNetNameStrict;
import static com.fpl26.rw.edit.PostMutationEvidence.pinNetEvidence;
import static com.fpl26.rw.edit.lut.LutCellReplication.connectedLutInputPinNames;

public final class LutBoundaryPlanner {
    private LutBoundaryPlanner() {
    }

    public static LutBoundaryPrecheck lutBoundaryPrecheck(
        Design design,
        Cell sourceCell
    ) {
        return lutBoundaryPrecheck(
            design,
            sourceCell,
            connectedLutInputPinNames(design, sourceCell)
        );
    }

    public static LutBoundaryPrecheck lutBoundaryPrecheck(
        Design design,
        Cell sourceCell,
        List<String> connectedInputPinNames
    ) {
        Map<String, Object> result = new LinkedHashMap<>();
        List<String> connectedInputPins = new ArrayList<>();
        List<Map<String, Object>> inputEvidence = new ArrayList<>();
        int unresolvedCount = 0;
        int controlLikeCount = 0;
        int staticInputCount = 0;
        int clockInputCount = 0;
        int fixedInputCount = 0;
        int unsafeRepairCount = 0;
        for (String pinName : cachedConnectedInputPinNames(connectedInputPinNames)) {
            String sourcePin = sourceCell.getName() + "/" + pinName;
            connectedInputPins.add(sourcePin);
            Map<String, Object> evidence = boundaryInputPrecheckEvidence(
                design,
                sourceCell,
                pinName
            );
            inputEvidence.add(evidence);
            if (Boolean.TRUE.equals(evidence.get("unresolved"))) {
                unresolvedCount++;
            }
            if (Boolean.TRUE.equals(evidence.get("is_control_like"))) {
                controlLikeCount++;
            }
            if (Boolean.TRUE.equals(evidence.get("is_static"))) {
                staticInputCount++;
            }
            if (Boolean.TRUE.equals(evidence.get("is_clock"))) {
                clockInputCount++;
            }
            if (Boolean.TRUE.equals(evidence.get("is_fixed"))) {
                fixedInputCount++;
            }
            if (Boolean.FALSE.equals(evidence.get("safe_vivado_repair"))) {
                unsafeRepairCount++;
            }
        }
        String rejectionReason = precheckRejectionReason(
            unresolvedCount,
            controlLikeCount,
            fixedInputCount,
            unsafeRepairCount
        );
        String decision = precheckDecision(
            rejectionReason,
            fixedInputCount,
            staticInputCount,
            clockInputCount
        );
        result.put(
            "lut_boundary_precheck_status",
            rejectionReason.isEmpty() ? "accepted" : "rejected"
        );
        result.put("lut_boundary_precheck_decision", decision);
        result.put("lut_boundary_precheck_input_count", connectedInputPins.size());
        result.put("lut_boundary_precheck_rejection_reason", rejectionReason);
        result.put("lut_boundary_precheck_rejection_message",
            precheckRejectionMessage(rejectionReason));
        result.put("lut_boundary_precheck_evidence", sampleMaps(inputEvidence, 16));
        result.put("connected_input_pins", connectedInputPins);
        result.put("unresolved_input_count", unresolvedCount);
        result.put("control_like_input_count", controlLikeCount);
        result.put("static_input_count", staticInputCount);
        result.put("clock_input_count", clockInputCount);
        result.put("fixed_input_count", fixedInputCount);
        result.put("unsafe_repair_input_count", unsafeRepairCount);
        result.put("planner_evidence_kind", "target_independent_lut_boundary_precheck");
        result.put("rich_lut_certificate_required_for_viable_candidates", true);
        return new LutBoundaryPrecheck(result);
    }

    public static Map<String, Object> lutBoundaryEvidence(
        Design design,
        Cell sourceCell,
        PlacementTarget target
    ) {
        return lutBoundaryEvidence(
            design,
            sourceCell,
            target,
            connectedLutInputPinNames(design, sourceCell)
        );
    }

    public static Map<String, Object> lutBoundaryEvidence(
        Design design,
        Cell sourceCell,
        PlacementTarget target,
        List<String> connectedInputPinNames
    ) {
        Map<String, Object> result = new LinkedHashMap<>();
        List<String> connectedInputPins = new ArrayList<>();
        List<Map<String, Object>> boundaryEvidence = new ArrayList<>();
        List<Map<String, Object>> boundaryProofs = new ArrayList<>();
        int unresolvedCount = 0;
        int controlLikeCount = 0;
        int siteLocalOrUnroutedCount = 0;
        int unsafeRepairCount = 0;
        for (String pinName : cachedConnectedInputPinNames(connectedInputPinNames)) {
            String sourcePin = sourceCell.getName() + "/" + pinName;
            connectedInputPins.add(sourcePin);
            Map<String, Object> evidence = boundaryInputEvidence(
                design,
                sourceCell,
                pinName,
                target
            );
            boundaryEvidence.add(evidence);
            Object proof = evidence.get("boundary_proof");
            if (proof instanceof Map<?, ?> proofMap) {
                boundaryProofs.add(normalizeMap(proofMap));
            }
            if (Boolean.TRUE.equals(evidence.get("unresolved"))) {
                unresolvedCount++;
            }
            if (Boolean.TRUE.equals(evidence.get("is_control_like"))) {
                controlLikeCount++;
            }
            if (Boolean.TRUE.equals(evidence.get("site_local_or_unrouted"))) {
                siteLocalOrUnroutedCount++;
            }
            if (Boolean.FALSE.equals(evidence.get("safe_vivado_repair"))) {
                unsafeRepairCount++;
            }
        }
        result.put("connected_input_pins", connectedInputPins);
        result.put("boundary_input_net_evidence", boundaryEvidence);
        result.put("boundary_proofs", boundaryProofs);
        result.put("boundary_proof_summary", BoundaryProof.aggregate(boundaryProofs));
        result.put(
            "boundary_proof_status",
            BoundaryProof.aggregateStatus(boundaryProofs)
        );
        result.put("boundary_input_count", connectedInputPins.size());
        result.put("unresolved_input_count", unresolvedCount);
        result.put("control_like_input_count", controlLikeCount);
        result.put("site_local_or_unrouted_input_count", siteLocalOrUnroutedCount);
        result.put("unsafe_repair_input_count", unsafeRepairCount);
        result.put("planned_target", target == null ? Map.of() : target.toMap());
        result.put(
            "boundary_planner_decision",
            boundaryPlannerDecision(
                connectedInputPins.size(),
                unresolvedCount,
                controlLikeCount,
                siteLocalOrUnroutedCount,
                unsafeRepairCount
            )
        );
        result.put("rich_lut_certificate_required", true);
        return result;
    }

    private static Map<String, Object> boundaryInputPrecheckEvidence(
        Design design,
        Cell sourceCell,
        String pinName
    ) {
        Map<String, Object> result = new LinkedHashMap<>();
        String sourcePin = sourceCell.getName() + "/" + pinName;
        PinNetEvidence pinEvidence = pinNetEvidence(design, sourceCell.getName(), pinName);
        String netName = connectedNetNameStrict(design, sourceCell.getName(), pinName);
        if (netName == null || netName.isEmpty()) {
            netName = pinEvidence.certificateNetName();
        }
        Net net = netName == null || netName.isEmpty() ? null : design.getNet(netName);
        Cell driverCell = net == null ? null : physicalDriverCellForNet(design, net);
        SitePinInst sourceSitePin = safeSourcePin(net);
        boolean staticNet = isStaticNet(net) || staticLike(netName);
        boolean clockNet = isClockNet(net) || clockLike(netName);
        boolean controlLikeNet = controlLike(netName);
        boolean fixedRoute = net != null && routeFixed(net);
        boolean safeRepair = net != null && safeVivadoRepairNet(net);
        result.put("source_pin", sourcePin);
        result.put("pin_name", pinName);
        result.put("net", safeString(netName));
        result.put("physical_net", safeString(pinEvidence.physicalNetName));
        result.put("logical_net", safeString(pinEvidence.logicalNetName));
        result.put("physical_driver_cell", driverCell == null ? "" : driverCell.getName());
        result.put("physical_driver_site", driverCell == null ? "" : driverCell.getSiteName());
        result.put("physical_driver_bel", driverCell == null ? "" : driverCell.getBELName());
        result.put("physical_source_pin", sitePinName(sourceSitePin));
        result.put("physical_source_site", sitePinSiteName(sourceSitePin));
        result.put("source_site_pin_count", sourceSitePin == null ? 0 : 1);
        result.put("sink_site_pin_count", safeSinkPinCount(net));
        result.put("sample_physical_sink_pins", sampleSitePinNames(safeSinkPins(net), 8));
        result.put("sample_physical_sink_sites", sampleSitePinSiteNames(safeSinkPins(net), 8));
        result.put("pip_count", safePipCount(net));
        result.put("is_static", staticNet);
        result.put("is_clock", clockNet);
        result.put("is_control_like", controlLikeNet);
        result.put("is_fixed", fixedRoute);
        result.put("safe_vivado_repair", safeRepair);
        result.put(
            "classification",
            precheckInputClassification(net, staticNet, clockNet, controlLikeNet, fixedRoute)
        );
        result.put(
            "failure_reason",
            precheckInputFailureReason(net, staticNet, clockNet, controlLikeNet, fixedRoute)
        );
        result.put("unresolved", net == null);
        result.put("target_independent", true);
        return result;
    }

    private static Map<String, Object> boundaryInputEvidence(
        Design design,
        Cell sourceCell,
        String pinName,
        PlacementTarget target
    ) {
        Map<String, Object> result = new LinkedHashMap<>();
        String sourcePin = sourceCell.getName() + "/" + pinName;
        PinNetEvidence pinEvidence = pinNetEvidence(design, sourceCell.getName(), pinName);
        String netName = connectedNetNameStrict(design, sourceCell.getName(), pinName);
        if (netName == null || netName.isEmpty()) {
            netName = pinEvidence.certificateNetName();
        }
        Net net = netName == null || netName.isEmpty() ? null : design.getNet(netName);
        BoundaryNetEvidence raw = boundaryNetEvidence(
            design,
            sourceCell,
            pinName,
            target,
            1.0,
            pinEvidence,
            net
        );
        Map<String, Object> boundaryProof = BoundaryProof.fromBoundaryNetEvidence(
            "lut_cell_replication_v1",
            sourceCell,
            pinName,
            target,
            raw,
            false,
            "not_proven",
            List.of(raw.sourceLogicalSiteWire, raw.sourcePhysicalSiteWire),
            List.of()
        );
        Cell driverCell = net == null ? null : physicalDriverCellForNet(design, net);
        boolean siteLocalOrUnrouted = raw.siteLocalOnly
            || "site_local_or_unrouted_boundary".equals(raw.classification)
            || "boundary_evidence_unavailable".equals(raw.classification)
            || "unresolved_boundary_net".equals(raw.classification);
        result.put("source_pin", sourcePin);
        result.put("pin_name", pinName);
        result.put("net", safeString(netName));
        result.put("physical_net", raw.physicalNetName);
        result.put("logical_net", raw.logicalNetName);
        result.put("physical_driver_cell", driverCell == null ? raw.physicalDriverCell : driverCell.getName());
        result.put("physical_driver_site", driverCell == null ? raw.physicalDriverSite : driverCell.getSiteName());
        result.put("physical_driver_bel", driverCell == null ? raw.physicalDriverBel : driverCell.getBELName());
        result.put("physical_source_pin", raw.physicalSourcePin);
        result.put("physical_source_site", raw.physicalSourceSite);
        result.put("source_site_pin_count", raw.hasPhysicalSource ? 1 : 0);
        result.put("sink_site_pin_count", raw.physicalSinkCount);
        result.put("sample_physical_sink_pins", raw.samplePhysicalSinkPins);
        result.put("sample_physical_sink_sites", raw.samplePhysicalSinkSites);
        result.put("pip_count", raw.pipCount);
        result.put("is_static", raw.staticNet || raw.staticLikeNet);
        result.put("is_clock", raw.clockNet || raw.clockLikeNet);
        result.put("is_control_like", raw.controlLikeNet);
        result.put("is_fixed", raw.fixedRoute);
        result.put("site_local_or_unrouted", siteLocalOrUnrouted);
        result.put("safe_vivado_repair", raw.safeVivadoRepair);
        result.put("classification", raw.classification);
        result.put("failure_reason", raw.failureReason);
        result.put("inter_site_route_evidence", raw.interSiteRouteEvidence);
        result.put("distance_to_target", raw.distanceToTarget);
        result.put("route_cost", raw.cost);
        result.put("target_site", raw.targetSite);
        result.put("target_bel", raw.targetBel);
        result.put("unresolved", !raw.resolvedNet);
        result.put("boundary_proof", boundaryProof);
        result.put(
            "boundary_repairability",
            boundaryProof.getOrDefault("repairability_status", "")
        );
        result.put("boundary_route_class", boundaryProof.getOrDefault("route_class", ""));
        result.put(
            "boundary_rejection_reason",
            boundaryProof.getOrDefault("boundary_rejection_reason", "")
        );
        result.put(
            "boundary_site_local_reproducible",
            boundaryProof.getOrDefault("site_local_reproducible", false)
        );
        result.put(
            "boundary_required_site_wires",
            boundaryProof.getOrDefault("required_site_wires", List.of())
        );
        result.put(
            "boundary_conflicting_site_wires",
            boundaryProof.getOrDefault("conflicting_site_wires", List.of())
        );
        result.put(
            "boundary_soft_flags",
            boundaryProof.getOrDefault("soft_flags", List.of())
        );
        result.put("raw_boundary_evidence", raw.toMap());
        return result;
    }

    private static String precheckRejectionReason(
        int unresolvedCount,
        int controlLikeCount,
        int fixedInputCount,
        int unsafeRepairCount
    ) {
        if (controlLikeCount > 0) {
            return "lut_input_boundary_control_like";
        }
        if (unresolvedCount > 0) {
            return "lut_input_boundary_unresolved";
        }
        if (fixedInputCount > 0 || unsafeRepairCount > 0) {
            return "lut_input_boundary_unsafe_for_repair";
        }
        return "";
    }

    private static String precheckDecision(
        String rejectionReason,
        int fixedInputCount,
        int staticInputCount,
        int clockInputCount
    ) {
        if (rejectionReason == null || rejectionReason.isEmpty()) {
            return "lut_boundary_precheck_passed";
        }
        if ("lut_input_boundary_control_like".equals(rejectionReason)) {
            return "lut_boundary_precheck_reject_control_like_input";
        }
        if ("lut_input_boundary_unresolved".equals(rejectionReason)) {
            return "lut_boundary_precheck_reject_unresolved_input";
        }
        if (fixedInputCount > 0) {
            return "lut_boundary_precheck_reject_fixed_route_input";
        }
        if (staticInputCount > 0 || clockInputCount > 0) {
            return "lut_boundary_precheck_reject_static_or_clock_input";
        }
        return "lut_boundary_precheck_reject_unsafe_repair_input";
    }

    private static String precheckRejectionMessage(String rejectionReason) {
        return switch (rejectionReason) {
            case "lut_input_boundary_control_like" ->
                "LUT input boundary precheck found target-independent control-like input nets";
            case "lut_input_boundary_unresolved" ->
                "LUT input boundary precheck found unresolved input net evidence";
            case "lut_input_boundary_unsafe_for_repair" ->
                "LUT input boundary precheck found input nets unsafe for targeted repair";
            default -> "";
        };
    }

    private static String precheckInputClassification(
        Net net,
        boolean staticNet,
        boolean clockNet,
        boolean controlLikeNet,
        boolean fixedRoute
    ) {
        if (net == null) {
            return "target_independent_boundary_net_unresolved";
        }
        if (controlLikeNet) {
            return "target_independent_control_like_boundary";
        }
        if (fixedRoute) {
            return "target_independent_fixed_route_boundary";
        }
        if (staticNet) {
            return "target_independent_static_boundary";
        }
        if (clockNet) {
            return "target_independent_clock_boundary";
        }
        return "target_independent_input_boundary_classified";
    }

    private static String precheckInputFailureReason(
        Net net,
        boolean staticNet,
        boolean clockNet,
        boolean controlLikeNet,
        boolean fixedRoute
    ) {
        if (net == null) {
            return "boundary_net_not_resolved_in_design";
        }
        if (controlLikeNet) {
            return "control_like_input_net_policy_forbidden";
        }
        if (fixedRoute) {
            return "fixed_route_input_net_policy_forbidden";
        }
        if (staticNet) {
            return "static_input_net_policy_forbidden";
        }
        if (clockNet) {
            return "clock_input_net_policy_forbidden";
        }
        return "";
    }

    private static String boundaryPlannerDecision(
        int inputCount,
        int unresolvedCount,
        int controlLikeCount,
        int siteLocalOrUnroutedCount,
        int unsafeRepairCount
    ) {
        if (inputCount == 0) {
            return "lut_boundary_inputs_unavailable";
        }
        if (controlLikeCount > 0) {
            return "control_like_input_boundary_risk";
        }
        if (unresolvedCount > 0) {
            return "input_boundary_evidence_incomplete";
        }
        if (siteLocalOrUnroutedCount > 0) {
            return "site_local_or_unrouted_input_boundary";
        }
        if (unsafeRepairCount > 0) {
            return "input_boundary_unsafe_for_targeted_repair";
        }
        return "lut_input_boundary_classified";
    }

    private static boolean isStaticNet(Net net) {
        if (net == null) {
            return false;
        }
        try {
            return net.isStaticNet();
        } catch (RuntimeException ignored) {
            return false;
        }
    }

    private static boolean isClockNet(Net net) {
        if (net == null) {
            return false;
        }
        try {
            return net.isClockNet();
        } catch (RuntimeException ignored) {
            return false;
        }
    }

    private static SitePinInst safeSourcePin(Net net) {
        if (net == null) {
            return null;
        }
        try {
            return net.getSource();
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static Collection<SitePinInst> safeSinkPins(Net net) {
        if (net == null) {
            return List.of();
        }
        try {
            Collection<SitePinInst> pins = net.getSinkPins();
            return pins == null ? List.of() : pins;
        } catch (RuntimeException ignored) {
            return List.of();
        }
    }

    private static int safeSinkPinCount(Net net) {
        return safeSinkPins(net).size();
    }

    private static int safePipCount(Net net) {
        if (net == null) {
            return 0;
        }
        try {
            return net.getPIPs() == null ? 0 : net.getPIPs().size();
        } catch (RuntimeException ignored) {
            return 0;
        }
    }

    private static List<String> sampleSitePinNames(
        Collection<SitePinInst> pins,
        int maxItems
    ) {
        List<String> sample = new ArrayList<>();
        for (SitePinInst pin : pins) {
            String name = sitePinName(pin);
            if (!name.isEmpty()) {
                sample.add(name);
            }
            if (sample.size() >= maxItems) {
                break;
            }
        }
        return sample;
    }

    private static List<String> sampleSitePinSiteNames(
        Collection<SitePinInst> pins,
        int maxItems
    ) {
        List<String> sample = new ArrayList<>();
        for (SitePinInst pin : pins) {
            String name = sitePinSiteName(pin);
            if (!name.isEmpty()) {
                sample.add(name);
            }
            if (sample.size() >= maxItems) {
                break;
            }
        }
        return sample;
    }

    private static String sitePinName(SitePinInst pin) {
        if (pin == null) {
            return "";
        }
        try {
            return safeString(pin.getName());
        } catch (RuntimeException ignored) {
            return "";
        }
    }

    private static String sitePinSiteName(SitePinInst pin) {
        if (pin == null) {
            return "";
        }
        try {
            return pin.getSiteInst() == null ? "" : safeString(pin.getSiteInst().getName());
        } catch (RuntimeException ignored) {
            return "";
        }
    }

    private static List<Map<String, Object>> sampleMaps(
        List<Map<String, Object>> values,
        int maxItems
    ) {
        List<Map<String, Object>> sample = new ArrayList<>();
        if (values == null || maxItems <= 0) {
            return sample;
        }
        for (Map<String, Object> value : values) {
            if (value != null && !value.isEmpty()) {
                sample.add(new LinkedHashMap<>(value));
            }
            if (sample.size() >= maxItems) {
                break;
            }
        }
        return sample;
    }

    private static Map<String, Object> normalizeMap(Map<?, ?> values) {
        Map<String, Object> normalized = new LinkedHashMap<>();
        if (values == null) {
            return normalized;
        }
        for (Map.Entry<?, ?> entry : values.entrySet()) {
            normalized.put(String.valueOf(entry.getKey()), entry.getValue());
        }
        return normalized;
    }

    private static List<String> cachedConnectedInputPinNames(List<String> connectedInputPinNames) {
        if (connectedInputPinNames == null || connectedInputPinNames.isEmpty()) {
            return List.of();
        }
        return new ArrayList<>(connectedInputPinNames);
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }

    public static final class LutBoundaryPrecheck {
        private final Map<String, Object> evidence;

        private LutBoundaryPrecheck(Map<String, Object> evidence) {
            this.evidence = new LinkedHashMap<>(evidence);
        }

        public boolean accepted() {
            return "accepted".equals(status());
        }

        public String status() {
            return stringField("lut_boundary_precheck_status");
        }

        public String decision() {
            return stringField("lut_boundary_precheck_decision");
        }

        public int inputCount() {
            Object value = evidence.get("lut_boundary_precheck_input_count");
            return value instanceof Number number ? number.intValue() : 0;
        }

        public String rejectionReason() {
            return stringField("lut_boundary_precheck_rejection_reason");
        }

        public String rejectionMessage() {
            return stringField("lut_boundary_precheck_rejection_message");
        }

        public Map<String, Object> toMap() {
            return new LinkedHashMap<>(evidence);
        }

        private String stringField(String key) {
            Object value = evidence.get(key);
            return value instanceof String text ? text : "";
        }
    }
}
