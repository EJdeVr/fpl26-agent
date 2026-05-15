package com.fpl26.rw.edit.shortcone;

import com.fpl26.rw.edit.BoundaryEvidence.BoundaryNetEvidence;
import com.fpl26.rw.edit.BoundaryProof;
import com.fpl26.rw.edit.ReplicationModels.LogicalPin;
import com.fpl26.rw.edit.ReplicationModels.PinNetEvidence;
import com.fpl26.rw.edit.ReplicationModels.PlacementTarget;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SiteInst;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static com.fpl26.rw.edit.BoundaryEvidence.boundaryNetEvidence;
import static com.fpl26.rw.edit.BoundaryEvidence.logicalDriverCellsForNet;
import static com.fpl26.rw.edit.BoundaryEvidence.physicalDriverCellForNet;
import static com.fpl26.rw.edit.BoundaryEvidence.siteLocalPipEvidence;
import static com.fpl26.rw.edit.BoundaryEvidence.siteWireBelPinEvidence;
import static com.fpl26.rw.edit.NetSafety.clockLike;
import static com.fpl26.rw.edit.NetSafety.controlLike;
import static com.fpl26.rw.edit.NetSafety.routeFixed;
import static com.fpl26.rw.edit.NetSafety.safeVivadoRepairNet;
import static com.fpl26.rw.edit.NetSafety.staticLike;
import static com.fpl26.rw.edit.PostMutationEvidence.connectedNetNameStrict;
import static com.fpl26.rw.edit.PostMutationEvidence.pinNetEvidence;

public final class ShortConeBoundaryPlanner {
    private ShortConeBoundaryPlanner() {
    }

    public static ShortConeBoundaryPlan shortConeBoundaryEvidence(
        Design design,
        ShortConeModel cone,
        List<PlacementTarget> targets
    ) {
        Map<String, PlacementTarget> targetBySourceCell = new LinkedHashMap<>();
        if (targets != null) {
            for (PlacementTarget target : targets) {
                if (target != null && !target.sourceCell.isEmpty()) {
                    targetBySourceCell.putIfAbsent(target.sourceCell, target);
                }
            }
        }
        return shortConeBoundaryEvidence(design, cone, targetBySourceCell);
    }

    public static ShortConeBoundaryPlan shortConeBoundaryEvidence(
        Design design,
        ShortConeModel cone,
        Map<String, PlacementTarget> targetBySourceCell
    ) {
        Map<String, Object> result = new LinkedHashMap<>();
        List<String> boundaryPins = new ArrayList<>();
        List<Map<String, Object>> boundaryEvidence = new ArrayList<>();
        List<Map<String, Object>> boundaryProofs = new ArrayList<>();
        int unresolvedCount = 0;
        int fixedCount = 0;
        int controlLikeCount = 0;
        int siteLocalOrUnroutedCount = 0;
        int unsafeRepairCount = 0;
        int ordinaryRoutedCount = 0;
        int hardUnextendableCount = 0;
        int broadControlCount = 0;
        if (cone != null) {
            for (Map.Entry<String, String> entry : cone.boundaryInputNetByPin.entrySet()) {
                String sourcePin = entry.getKey();
                boundaryPins.add(sourcePin);
                Map<String, Object> evidence = boundaryInputEvidence(
                    design,
                    sourcePin,
                    entry.getValue(),
                    targetBySourceCell
                );
                boundaryEvidence.add(evidence);
                Object proof = evidence.get("boundary_proof");
                if (proof instanceof Map<?, ?> proofMap) {
                    boundaryProofs.add(normalizeMap(proofMap));
                }
                String boundaryClass = safeString((String) evidence.get("boundary_input_class"));
                if (Boolean.TRUE.equals(evidence.get("unresolved"))) {
                    unresolvedCount++;
                }
                if (Boolean.TRUE.equals(evidence.get("is_fixed"))) {
                    fixedCount++;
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
                if ("ordinary_routed".equals(boundaryClass)) {
                    ordinaryRoutedCount++;
                }
                if ("hard_unextendable".equals(boundaryClass)) {
                    hardUnextendableCount++;
                }
                if ("broad_control".equals(boundaryClass)) {
                    broadControlCount++;
                }
            }
        }
        String decision = boundaryPlannerDecision(
            boundaryPins.size(),
            unresolvedCount,
            fixedCount,
            controlLikeCount,
            siteLocalOrUnroutedCount,
            unsafeRepairCount,
            hardUnextendableCount,
            broadControlCount
        );
        result.put("short_cone_boundary_inputs", boundaryPins);
        result.put("boundary_input_net_evidence", boundaryEvidence);
        result.put("boundary_proofs", boundaryProofs);
        result.put("boundary_proof_summary", BoundaryProof.aggregate(boundaryProofs));
        result.put(
            "boundary_proof_status",
            BoundaryProof.aggregateStatus(boundaryProofs)
        );
        result.put("short_cone_boundary_input_count", boundaryPins.size());
        result.put("unresolved_boundary_input_count", unresolvedCount);
        result.put("fixed_boundary_input_count", fixedCount);
        result.put("control_like_boundary_input_count", controlLikeCount);
        result.put("site_local_or_unrouted_boundary_input_count", siteLocalOrUnroutedCount);
        result.put("unsafe_repair_boundary_input_count", unsafeRepairCount);
        result.put("ordinary_routed_boundary_input_count", ordinaryRoutedCount);
        result.put("hard_unextendable_boundary_input_count", hardUnextendableCount);
        result.put("broad_control_boundary_input_count", broadControlCount);
        result.put("short_cone_boundary_planner_decision", decision);
        result.put("short_cone_boundary_admission_status", isAdmittedDecision(decision) ? "proven" : "rejected");
        result.put("timing_model_cost_hook_status", "planner_hook_only_not_signoff_truth");
        result.put("not_signoff_truth", true);
        return new ShortConeBoundaryPlan(result, decision);
    }

    private static Map<String, Object> boundaryInputEvidence(
        Design design,
        String sourcePin,
        String plannedNetName,
        Map<String, PlacementTarget> targetBySourceCell
    ) {
        Map<String, Object> result = new LinkedHashMap<>();
        LogicalPin logicalPin = LogicalPin.from(sourcePin);
        String sourceCellName = logicalPin == null ? "" : logicalPin.cellName;
        String pinName = logicalPin == null ? "" : logicalPin.pinName;
        Cell sourceCell = sourceCellName.isEmpty() || design == null ? null : design.getCell(sourceCellName);
        PlacementTarget target = targetBySourceCell == null
            ? null
            : targetBySourceCell.getOrDefault(sourceCellName, null);
        PinNetEvidence pinEvidence = sourceCellName.isEmpty() || pinName.isEmpty() || design == null
            ? new PinNetEvidence("", null, plannedNetName)
            : pinNetEvidence(design, sourceCellName, pinName);
        String netName = sourceCellName.isEmpty() || pinName.isEmpty() || design == null
            ? ""
            : connectedNetNameStrict(design, sourceCellName, pinName);
        if (netName == null || netName.isEmpty()) {
            netName = firstNonEmpty(plannedNetName, pinEvidence.certificateNetName());
        }
        Net net = netName == null || netName.isEmpty() || design == null ? null : design.getNet(netName);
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
            "short_cone_replication_v1",
            sourceCell,
            pinName,
            target,
            raw,
            false,
            "not_proven",
            List.of(raw.sourceLogicalSiteWire, raw.sourcePhysicalSiteWire),
            List.of()
        );
        Cell physicalDriver = net == null ? null : physicalDriverCellForNet(design, net);
        List<Cell> logicalDrivers = logicalDriverCellsForNet(design, net, sourceCell, raw);
        String sourceWire = firstNonEmpty(raw.sourceLogicalSiteWire, raw.sourcePhysicalSiteWire);
        SiteInst siteInst = sourceCell == null ? null : sourceCell.getSiteInst();
        List<Map<String, Object>> siteWirePins = siteWireBelPinEvidence(siteInst, sourceWire);
        List<Map<String, Object>> siteLocalPips = siteLocalPipEvidence(siteInst, sourceWire);
        boolean netStatic = net != null && net.isStaticNet();
        boolean netClock = net != null && net.isClockNet();
        boolean staticLikeNet = staticLike(netName);
        boolean clockLikeNet = clockLike(netName);
        boolean controlLikeNet = controlLike(netName);
        boolean fixedRoute = net != null && routeFixed(net);
        boolean safeRepair = net != null && safeVivadoRepairNet(net);
        boolean siteLocalOrUnrouted = raw.siteLocalOnly
            || "site_local_or_unrouted_boundary".equals(raw.classification)
            || "boundary_evidence_unavailable".equals(raw.classification)
            || "unresolved_boundary_net".equals(raw.classification);
        String boundaryClass = boundaryInputClass(
            raw,
            netStatic,
            staticLikeNet,
            netClock,
            clockLikeNet,
            controlLikeNet,
            fixedRoute
        );
        result.put("source_pin", sourcePin);
        result.put("pin_name", pinName);
        result.put("net", safeString(netName));
        result.put("physical_net", raw.physicalNetName);
        result.put("logical_net", raw.logicalNetName);
        result.put("planned_logical_net", safeString(plannedNetName));
        result.put("physical_driver_cell", physicalDriver == null ? raw.physicalDriverCell : physicalDriver.getName());
        result.put("physical_driver_site", physicalDriver == null ? raw.physicalDriverSite : physicalDriver.getSiteName());
        result.put("physical_driver_bel", physicalDriver == null ? raw.physicalDriverBel : physicalDriver.getBELName());
        result.put("physical_source_pin", raw.physicalSourcePin);
        result.put("physical_source_site", raw.physicalSourceSite);
        result.put("source_site_pin_count", raw.hasPhysicalSource ? 1 : 0);
        result.put("sink_site_pin_count", raw.physicalSinkCount);
        result.put("sample_physical_sink_pins", raw.samplePhysicalSinkPins);
        result.put("sample_physical_sink_sites", raw.samplePhysicalSinkSites);
        result.put("logical_driver_cells", logicalDrivers.stream().map(Cell::getName).toList());
        result.put("logical_driver_types", logicalDrivers.stream().map(Cell::getType).toList());
        result.put("site_wire_bel_pins", sampleMaps(siteWirePins, 16));
        result.put("site_local_pips", sampleMaps(siteLocalPips, 16));
        result.put("pip_count", raw.pipCount);
        result.put("is_static", netStatic || staticLikeNet);
        result.put("is_clock", netClock || clockLikeNet);
        result.put("is_control_like", controlLikeNet);
        result.put("is_fixed", fixedRoute);
        result.put("site_local_or_unrouted", siteLocalOrUnrouted);
        result.put("safe_vivado_repair", safeRepair);
        result.put("boundary_input_class", boundaryClass);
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
        result.put("timing_model_cost_hook", timingModelCostHook(raw));
        result.put("raw_boundary_evidence", raw.toMap());
        return result;
    }

    private static String boundaryInputClass(
        BoundaryNetEvidence evidence,
        boolean netStatic,
        boolean staticLikeNet,
        boolean netClock,
        boolean clockLikeNet,
        boolean controlLikeNet,
        boolean fixedRoute
    ) {
        if (evidence == null || !evidence.resolvedNet) {
            return "unresolved";
        }
        if (fixedRoute) {
            return "hard_unextendable";
        }
        if (netStatic || staticLikeNet || netClock || clockLikeNet || controlLikeNet) {
            return "broad_control";
        }
        if (List.of(
            "physical_route_without_source_sink_structure",
            "missing_physical_source",
            "missing_physical_sinks"
        ).contains(evidence.classification)) {
            return "hard_unextendable";
        }
        if (evidence.siteLocalOnly || "site_local_boundary_net".equals(evidence.classification)) {
            return "site_local";
        }
        if (evidence.interSiteRouteEvidence || "ordinary_routed_inter_site_net".equals(evidence.classification)) {
            return "ordinary_routed";
        }
        return "unresolved";
    }

    private static Map<String, Object> timingModelCostHook(BoundaryNetEvidence evidence) {
        Map<String, Object> hook = new LinkedHashMap<>();
        hook.put("scope", "short_cone_boundary_input");
        hook.put("available", evidence != null && evidence.resolvedNet);
        hook.put("route_cost", evidence == null ? 1.0 : evidence.cost);
        hook.put("distance_to_target", evidence == null ? 0.0 : evidence.distanceToTarget);
        hook.put("not_signoff_truth", true);
        hook.put("source", "RapidWright TimingModel planner evidence only");
        return hook;
    }

    private static String boundaryPlannerDecision(
        int inputCount,
        int unresolvedCount,
        int fixedCount,
        int controlLikeCount,
        int siteLocalOrUnroutedCount,
        int unsafeRepairCount,
        int hardUnextendableCount,
        int broadControlCount
    ) {
        if (inputCount == 0) {
            return "short_cone_boundary_inputs_unavailable";
        }
        if (unresolvedCount > 0) {
            return "short_cone_boundary_unresolved_input";
        }
        if (fixedCount > 0) {
            return "short_cone_boundary_fixed_input";
        }
        if (controlLikeCount > 0 || broadControlCount > 0) {
            return "short_cone_boundary_control_like_input";
        }
        if (siteLocalOrUnroutedCount > 0) {
            return "short_cone_boundary_site_local_or_unrouted_input";
        }
        if (unsafeRepairCount > 0) {
            return "short_cone_boundary_unsafe_for_targeted_repair";
        }
        if (hardUnextendableCount > 0) {
            return "short_cone_boundary_hard_unextendable_input";
        }
        return "short_cone_boundary_inputs_classified";
    }

    private static boolean isAdmittedDecision(String decision) {
        return "short_cone_boundary_inputs_classified".equals(decision);
    }

    private static String firstNonEmpty(String first, String second) {
        if (first != null && !first.isEmpty()) {
            return first;
        }
        return second == null ? "" : second;
    }

    private static List<Map<String, Object>> sampleMaps(List<Map<String, Object>> maps, int maxItems) {
        List<Map<String, Object>> sample = new ArrayList<>();
        if (maps == null) {
            return sample;
        }
        for (Map<String, Object> map : maps) {
            sample.add(new LinkedHashMap<>(map));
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

    private static String safeString(String value) {
        return value == null ? "" : value;
    }

    public static final class ShortConeBoundaryPlan {
        private final Map<String, Object> evidence;
        public final String decision;

        private ShortConeBoundaryPlan(Map<String, Object> evidence, String decision) {
            this.evidence = new LinkedHashMap<>(evidence);
            this.decision = decision;
        }

        public boolean isAdmitted() {
            return isAdmittedDecision(decision);
        }

        public String rejectionReason() {
            if (isAdmitted()) {
                return "";
            }
            return decision;
        }

        public String message() {
            if (isAdmitted()) {
                return "short-cone boundary inputs are classified for pre-apply admission";
            }
            return "short-cone boundary input evidence rejected before mutation: " + decision;
        }

        public Map<String, Object> toMap() {
            return new LinkedHashMap<>(evidence);
        }
    }
}
