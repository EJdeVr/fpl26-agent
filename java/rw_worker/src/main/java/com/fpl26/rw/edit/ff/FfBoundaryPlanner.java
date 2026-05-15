package com.fpl26.rw.edit.ff;

import com.fpl26.rw.edit.BoundaryEvidence.BoundaryNetCost;
import com.fpl26.rw.edit.BoundaryEvidence.BoundaryNetEvidence;
import com.fpl26.rw.edit.BoundaryProof;
import com.fpl26.rw.edit.ReplicationModels.PinNetEvidence;
import com.fpl26.rw.edit.ReplicationModels.PlacementTarget;
import com.fpl26.rw.edit.ReplicationModels.RecoveredSinkSet;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;
import com.xilinx.rapidwright.design.SiteInst;

import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

import static com.fpl26.rw.edit.BoundaryEvidence.boundaryNetEvidence;
import static com.fpl26.rw.edit.BoundaryEvidence.logicalDriverCellsForNet;
import static com.fpl26.rw.edit.BoundaryEvidence.siteLocalPipEvidence;
import static com.fpl26.rw.edit.BoundaryEvidence.siteWireBelPinEvidence;
import static com.fpl26.rw.edit.EditJson.jsonValue;
import static com.fpl26.rw.edit.NetSafety.staticLike;
import static com.fpl26.rw.edit.NetSafety.unsafeReplicationSourceNet;
import static com.fpl26.rw.edit.PlacementSearch.sinkBoundingSpan;
import static com.fpl26.rw.edit.PostMutationEvidence.pinNetEvidence;
import static com.fpl26.rw.edit.ff.FfReplicationScoring.controlledFfPlanRejectionReason;

public final class FfBoundaryPlanner {
    private FfBoundaryPlanner() {
    }

    public static String controlledFfBoundaryPreconditionError(
        Design design,
        Cell sourceCell,
        Net sourceNet
    ) {
        return controlledFfBoundaryPreconditionError(design, sourceCell, sourceNet, null);
    }

    public static String controlledFfBoundaryPreconditionError(
        Design design,
        Cell sourceCell,
        Net sourceNet,
        PlacementTarget target
    ) {
        for (String pinName : controlledFfBoundaryPins(sourceCell)) {
            BoundaryNetEvidence evidence = controlledFfBoundaryNetEvidence(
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

    public static Map<String, Object> controlledFfBoundaryCostComponents(
        Design design,
        Cell sourceCell,
        RecoveredSinkSet recovered,
        List<String> replicaGroupPins,
        List<String> originalGroupPins,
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
        List<Map<String, Object>> boundaryProofs = controlledFfBoundaryProofs(
            sourceCell,
            target,
            pinEvidenceByPin,
            dataSourceEvidence
        );
        Map<String, Object> boundaryProofSummary = BoundaryProof.aggregate(boundaryProofs);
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
            controlledFfBoundaryEvidence(sourceCell, target, pinEvidenceByPin, dataSourceEvidence)
        );
        components.put("boundary_proofs", boundaryProofs);
        components.put("boundary_proof", boundaryProofs.isEmpty() ? Map.of() : boundaryProofs.get(0));
        components.put("boundary_proof_summary", boundaryProofSummary);
        components.put(
            "boundary_proof_status",
            boundaryProofSummary.getOrDefault("boundary_proof_status", "missing")
        );
        components.put("boundary_repairability", boundaryProofs.isEmpty()
            ? "missing"
            : boundaryProofs.get(0).getOrDefault("repairability_status", ""));
        components.put("boundary_route_class", boundaryProofs.isEmpty()
            ? "ambiguous"
            : boundaryProofs.get(0).getOrDefault("route_class", "ambiguous"));
        components.put("boundary_rejection_reason", boundaryProofs.isEmpty()
            ? "boundary_net_unresolved_or_ambiguous"
            : boundaryProofs.get(0).getOrDefault("boundary_rejection_reason", ""));
        components.put("boundary_site_local_reproducible", boundaryProofs.isEmpty()
            ? false
            : boundaryProofs.get(0).getOrDefault("site_local_reproducible", false));
        components.put("boundary_required_site_wires", boundaryProofs.isEmpty()
            ? List.of()
            : boundaryProofs.get(0).getOrDefault("required_site_wires", List.of()));
        components.put("boundary_conflicting_site_wires", boundaryProofs.isEmpty()
            ? List.of()
            : boundaryProofs.get(0).getOrDefault("conflicting_site_wires", List.of()));
        components.put(
            "boundary_soft_flags",
            boundaryProofSummary.getOrDefault("boundary_soft_flags", List.of())
        );
        components.put("control_boundary_net_count", controlCost.netCount);
        components.put("target_site", target == null ? null : target.site);
        components.put("target_bel", target == null ? null : target.bel);
        components.put("replica_sink_count", replicaGroupPins == null ? 0 : replicaGroupPins.size());
        components.put("original_sink_count", originalGroupPins == null ? 0 : originalGroupPins.size());
        return components;
    }

    public static Map<String, BoundaryNetEvidence> controlledFfBoundaryEvidenceByPin(
        Design design,
        Cell sourceCell,
        PlacementTarget target,
        double span
    ) {
        Map<String, BoundaryNetEvidence> evidence = new LinkedHashMap<>();
        for (String pinName : controlledFfBoundaryPins(sourceCell)) {
            evidence.put(
                pinName,
                controlledFfBoundaryNetEvidence(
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

    public static BoundaryNetCost controlBoundaryNetCost(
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

    public static List<Map<String, Object>> controlledFfBoundaryEvidence(
        Cell sourceCell,
        PlacementTarget target,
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
            item.put(
                "boundary_proof",
                boundaryProofForPin(
                    sourceCell,
                    target,
                    entry.getKey(),
                    pinEvidence,
                    dataSourceEvidence
                )
            );
            evidence.add(item);
        }
        return evidence;
    }

    public static List<Map<String, Object>> controlledFfBoundaryProofs(
        Cell sourceCell,
        PlacementTarget target,
        Map<String, BoundaryNetEvidence> pinEvidenceByPin,
        Map<String, Object> dataSourceEvidence
    ) {
        List<Map<String, Object>> proofs = new ArrayList<>();
        for (Map.Entry<String, BoundaryNetEvidence> entry : pinEvidenceByPin.entrySet()) {
            proofs.add(
                boundaryProofForPin(
                    sourceCell,
                    target,
                    entry.getKey(),
                    entry.getValue(),
                    dataSourceEvidence
                )
            );
        }
        return proofs;
    }

    private static Map<String, Object> boundaryProofForPin(
        Cell sourceCell,
        PlacementTarget target,
        String pinName,
        BoundaryNetEvidence pinEvidence,
        Map<String, Object> dataSourceEvidence
    ) {
        boolean localDReproducible = "D".equals(pinName)
            && "local_lut_source".equals(stringValue(dataSourceEvidence, "classification"))
            && "compound_ff_clone_required".equals(
                stringValue(dataSourceEvidence, "planner_decision")
            )
            && target != null
            && !safeString(target.site).isEmpty()
            && !safeString(target.bel).isEmpty();
        String reproducibilityStatus = "D".equals(pinName)
            ? localDReproducible
                ? "scratch_only_try_then_post_apply_prove"
                : "not_proven"
            : "not_needed";
        List<String> requiredSiteWires = uniqueStrings(List.of(
            pinEvidence == null ? "" : pinEvidence.sourceLogicalSiteWire,
            pinEvidence == null ? "" : pinEvidence.sourcePhysicalSiteWire
        ));
        boolean ffControlBoundaryReconnectable = ffControlBoundaryReconnectable(
            pinName,
            pinEvidence
        );
        List<String> softFlags = localDReproducible
            ? List.of("site_local_d_try_then_prove")
            : List.of();
        return BoundaryProof.fromBoundaryNetEvidence(
            "ff_driver_fanout_replication_v1",
            sourceCell,
            pinName,
            target,
            pinEvidence,
            localDReproducible,
            reproducibilityStatus,
            requiredSiteWires,
            softFlags,
            ffControlBoundaryReconnectable,
            ffControlBoundaryReconnectable ? "ff_control_boundary_reconnectable" : ""
        );
    }

    private static boolean ffControlBoundaryReconnectable(
        String pinName,
        BoundaryNetEvidence evidence
    ) {
        if (pinName == null || "D".equals(pinName) || evidence == null) {
            return false;
        }
        if (!evidence.resolvedNet || evidence.fixedRoute) {
            return false;
        }
        if ("C".equals(pinName)) {
            return evidence.clockNet || evidence.clockLikeNet;
        }
        return true;
    }

    public static Map<String, Object> dataSourceTopologyEvidence(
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

    public static String classifyDataSource(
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

    public static String primitiveSourceClass(String primitiveType) {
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

    public static String plannerDecisionForDataSource(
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

    public static boolean controlledFfSpeculativeLocalDAllowed(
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

    public static List<String> controlledFfBoundaryPins(Cell sourceCell) {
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

    public static Net boundaryNetForFfPin(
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

    public static String resetPinForPrimitive(String primitiveType) {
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

    private static BoundaryNetEvidence controlledFfBoundaryNetEvidence(
        Design design,
        Cell sourceCell,
        String pinName,
        PlacementTarget target,
        double span
    ) {
        PinNetEvidence pinEvidence = pinNetEvidence(design, sourceCell.getName(), pinName);
        Net net = boundaryNetForFfPin(design, sourceCell, pinName);
        return boundaryNetEvidence(
            design,
            sourceCell,
            pinName,
            target,
            span,
            pinEvidence,
            net
        );
    }

    private static boolean sameSiteInst(Cell left, Cell right) {
        return left != null
            && right != null
            && left.getSiteInst() != null
            && left.getSiteInst().equals(right.getSiteInst());
    }

    private static String firstNonEmpty(String left, String right) {
        if (left != null && !left.isEmpty()) {
            return left;
        }
        return right == null ? "" : right;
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

    private static String safeString(String value) {
        return value == null ? "" : value;
    }

    private static String stringValue(Map<String, Object> values, String key) {
        if (values == null) {
            return "";
        }
        Object value = values.get(key);
        return value instanceof String text ? text : "";
    }

    private static double bounded(double value) {
        if (Double.isNaN(value) || Double.isInfinite(value)) {
            return 0.0;
        }
        return Math.max(0.0, Math.min(1.0, value));
    }

    private static double roundedScore(double value) {
        return Math.round(bounded(value) * 1000000.0) / 1000000.0;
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
}
