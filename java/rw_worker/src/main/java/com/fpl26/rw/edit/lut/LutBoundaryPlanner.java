package com.fpl26.rw.edit.lut;

import com.fpl26.rw.edit.BoundaryEvidence.BoundaryNetEvidence;
import com.fpl26.rw.edit.ReplicationModels.PinNetEvidence;
import com.fpl26.rw.edit.ReplicationModels.PlacementTarget;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static com.fpl26.rw.edit.BoundaryEvidence.boundaryNetEvidence;
import static com.fpl26.rw.edit.BoundaryEvidence.physicalDriverCellForNet;
import static com.fpl26.rw.edit.PostMutationEvidence.connectedNetNameStrict;
import static com.fpl26.rw.edit.PostMutationEvidence.pinNetEvidence;
import static com.fpl26.rw.edit.lut.LutCellReplication.connectedLutInputPinNames;

public final class LutBoundaryPlanner {
    private LutBoundaryPlanner() {
    }

    public static Map<String, Object> lutBoundaryEvidence(
        Design design,
        Cell sourceCell,
        PlacementTarget target
    ) {
        Map<String, Object> result = new LinkedHashMap<>();
        List<String> connectedInputPins = new ArrayList<>();
        List<Map<String, Object>> boundaryEvidence = new ArrayList<>();
        int unresolvedCount = 0;
        int controlLikeCount = 0;
        int siteLocalOrUnroutedCount = 0;
        int unsafeRepairCount = 0;
        for (String pinName : connectedLutInputPinNames(design, sourceCell)) {
            String sourcePin = sourceCell.getName() + "/" + pinName;
            connectedInputPins.add(sourcePin);
            Map<String, Object> evidence = boundaryInputEvidence(
                design,
                sourceCell,
                pinName,
                target
            );
            boundaryEvidence.add(evidence);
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
        result.put("raw_boundary_evidence", raw.toMap());
        return result;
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

    private static String safeString(String value) {
        return value == null ? "" : value;
    }
}
