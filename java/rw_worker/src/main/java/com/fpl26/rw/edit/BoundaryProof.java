package com.fpl26.rw.edit;

import com.fpl26.rw.edit.BoundaryEvidence.BoundaryNetEvidence;
import com.fpl26.rw.edit.ReplicationModels.PlacementTarget;
import com.xilinx.rapidwright.design.Cell;

import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

public final class BoundaryProof {
    private BoundaryProof() {
    }

    public static Map<String, Object> fromBoundaryNetEvidence(
        String tactic,
        Cell sourceCell,
        String boundaryInputPin,
        PlacementTarget target,
        BoundaryNetEvidence evidence
    ) {
        return fromBoundaryNetEvidence(
            tactic,
            sourceCell,
            boundaryInputPin,
            target,
            evidence,
            false,
            "not_applicable",
            List.of(),
            List.of()
        );
    }

    public static Map<String, Object> fromBoundaryNetEvidence(
        String tactic,
        Cell sourceCell,
        String boundaryInputPin,
        PlacementTarget target,
        BoundaryNetEvidence evidence,
        boolean siteLocalReproducible,
        String siteLocalReproducibilityStatus,
        Collection<String> requiredSiteWires,
        Collection<String> softFlags
    ) {
        return fromBoundaryNetEvidence(
            tactic,
            sourceCell,
            boundaryInputPin,
            target,
            evidence,
            siteLocalReproducible,
            siteLocalReproducibilityStatus,
            requiredSiteWires,
            softFlags,
            false,
            ""
        );
    }

    public static Map<String, Object> fromBoundaryNetEvidence(
        String tactic,
        Cell sourceCell,
        String boundaryInputPin,
        PlacementTarget target,
        BoundaryNetEvidence evidence,
        boolean siteLocalReproducible,
        String siteLocalReproducibilityStatus,
        Collection<String> requiredSiteWires,
        Collection<String> softFlags,
        boolean functionalReconnectOverride,
        String repairabilityStatusOverride
    ) {
        String routeClass = routeClass(evidence);
        boolean externallyRepairable = evidence != null
            && evidence.resolvedNet
            && evidence.safeVivadoRepair
            && evidence.interSiteRouteEvidence
            && "external".equals(routeClass);
        boolean functionalReconnectProven =
            externallyRepairable || siteLocalReproducible || functionalReconnectOverride;
        String rejectionReason = rejectionReason(routeClass, evidence, functionalReconnectProven);
        Map<String, Object> proof = new LinkedHashMap<>();
        proof.put("boundary_proof_schema", "clustered_replication_boundary_proof_v1");
        proof.put("boundary_tactic", safeString(tactic));
        proof.put("source_cell", sourceCell == null ? "" : safeString(sourceCell.getName()));
        proof.put("source_pin", sourceCell == null
            ? safeString(boundaryInputPin)
            : safeString(sourceCell.getName()) + "/" + safeString(boundaryInputPin));
        proof.put("source_site", sourceCell == null ? "" : safeString(sourceCell.getSiteName()));
        proof.put("source_bel", sourceCell == null ? "" : safeString(sourceCell.getBELName()));
        proof.put("target_site", target == null ? "" : safeString(target.site));
        proof.put("target_bel", target == null ? "" : safeString(target.bel));
        proof.put("boundary_input_pin", safeString(boundaryInputPin));
        proof.put("source_net", evidence == null ? "" : safeString(evidence.netName));
        proof.put("physical_net", evidence == null ? "" : safeString(evidence.physicalNetName));
        proof.put("logical_net", evidence == null ? "" : safeString(evidence.logicalNetName));
        proof.put("driver_pin", evidence == null ? "" : safeString(evidence.physicalSourcePin));
        proof.put("driver_cell", evidence == null ? "" : safeString(evidence.physicalDriverCell));
        proof.put("driver_site", evidence == null ? "" : safeString(evidence.physicalDriverSite));
        proof.put("driver_bel", evidence == null ? "" : safeString(evidence.physicalDriverBel));
        proof.put("route_class", routeClass);
        proof.put(
            "repairability_status",
            repairabilityStatusOverride == null || repairabilityStatusOverride.isEmpty()
                ? repairabilityStatus(
                    evidence,
                    routeClass,
                    externallyRepairable,
                    siteLocalReproducible
                )
                : repairabilityStatusOverride
        );
        proof.put(
            "site_local_reproducibility_status",
            siteLocalReproducibilityStatus == null || siteLocalReproducibilityStatus.isEmpty()
                ? (siteLocalReproducible ? "proven" : "not_applicable")
                : siteLocalReproducibilityStatus
        );
        proof.put(
            "bel_pin_compatibility_status",
            target == null || safeString(target.site).isEmpty() || safeString(target.bel).isEmpty()
                ? "not_evaluated"
                : "proven_by_placement_target"
        );
        proof.put("required_site_wires", uniqueStrings(requiredSiteWires));
        proof.put("conflicting_site_wires", List.of());
        proof.put("boundary_rejection_reason", rejectionReason);
        proof.put("confidence", evidenceCompleteness(evidence, functionalReconnectProven));
        proof.put("evidence_completeness", evidenceCompleteness(evidence, functionalReconnectProven));
        proof.put("externally_repairable", externallyRepairable);
        proof.put("site_local_reproducible", siteLocalReproducible);
        proof.put("functional_reconnect_proven", functionalReconnectProven);
        proof.put("soft_flags", uniqueStrings(softFlags));
        proof.put("not_signoff_truth", true);
        proof.put("final_signoff_required", "vivado_route_hold_pulse_equivalence_certificate");
        if (evidence != null) {
            proof.put("raw_boundary_classification", evidence.classification);
            proof.put("raw_boundary_failure_reason", evidence.failureReason);
            proof.put("safe_vivado_repair", evidence.safeVivadoRepair);
            proof.put("resolved_net", evidence.resolvedNet);
            proof.put("fixed_route", evidence.fixedRoute);
            proof.put("static_net", evidence.staticNet || evidence.staticLikeNet);
            proof.put("clock_like_net", evidence.clockNet || evidence.clockLikeNet);
            proof.put("control_like_net", evidence.controlLikeNet);
            proof.put("has_physical_source", evidence.hasPhysicalSource);
            proof.put("has_physical_sinks", evidence.hasPhysicalSinks);
            proof.put("has_pips", evidence.hasPips);
            proof.put("pip_count", evidence.pipCount);
            proof.put("physical_sink_count", evidence.physicalSinkCount);
            proof.put("inter_site_route_evidence", evidence.interSiteRouteEvidence);
            proof.put("site_local_only", evidence.siteLocalOnly);
            proof.put("route_cost", rounded(evidence.cost));
            proof.put("distance_to_target", rounded(evidence.distanceToTarget));
        }
        return proof;
    }

    public static String routeClass(BoundaryNetEvidence evidence) {
        if (evidence == null || !evidence.resolvedNet) {
            return "ambiguous";
        }
        if (evidence.staticNet || evidence.staticLikeNet) {
            return "static";
        }
        if (evidence.fixedRoute) {
            return "fixed";
        }
        if (evidence.clockNet || evidence.clockLikeNet) {
            return "clock_like";
        }
        if (resetLike(evidence.netName)) {
            return "reset_like";
        }
        if (evidence.controlLikeNet) {
            return "control_like";
        }
        if (evidence.interSiteRouteEvidence) {
            return "external";
        }
        if (evidence.siteLocalOnly || "site_local_boundary_net".equals(evidence.classification)) {
            return "site_local";
        }
        if (!evidence.hasPips && !evidence.hasPhysicalSource && !evidence.hasPhysicalSinks) {
            return "unrouted";
        }
        return "ambiguous";
    }

    public static String aggregateStatus(List<Map<String, Object>> proofs) {
        if (proofs == null || proofs.isEmpty()) {
            return "missing";
        }
        for (Map<String, Object> proof : proofs) {
            if (!Boolean.TRUE.equals(proof.get("functional_reconnect_proven"))) {
                return "rejected";
            }
        }
        return "proven";
    }

    public static Map<String, Object> aggregate(List<Map<String, Object>> proofs) {
        Map<String, Object> result = new LinkedHashMap<>();
        List<String> routeClasses = new ArrayList<>();
        List<String> rejectionReasons = new ArrayList<>();
        List<String> softFlags = new ArrayList<>();
        int externallyRepairableCount = 0;
        int siteLocalReproducibleCount = 0;
        int rejectedCount = 0;
        if (proofs != null) {
            for (Map<String, Object> proof : proofs) {
                if (proof == null) {
                    continue;
                }
                routeClasses.add(stringValue(proof.get("route_class")));
                String rejection = stringValue(proof.get("boundary_rejection_reason"));
                if (!rejection.isEmpty()) {
                    rejectionReasons.add(rejection);
                }
                if (Boolean.TRUE.equals(proof.get("externally_repairable"))) {
                    externallyRepairableCount++;
                }
                if (Boolean.TRUE.equals(proof.get("site_local_reproducible"))) {
                    siteLocalReproducibleCount++;
                }
                if (!Boolean.TRUE.equals(proof.get("functional_reconnect_proven"))) {
                    rejectedCount++;
                }
                Object flags = proof.get("soft_flags");
                if (flags instanceof Collection<?> collection) {
                    for (Object flag : collection) {
                        softFlags.add(stringValue(flag));
                    }
                }
            }
        }
        result.put("boundary_proof_status", aggregateStatus(proofs));
        result.put("boundary_proof_count", proofs == null ? 0 : proofs.size());
        result.put("boundary_rejected_count", rejectedCount);
        result.put("boundary_externally_repairable_count", externallyRepairableCount);
        result.put("boundary_site_local_reproducible_count", siteLocalReproducibleCount);
        result.put("boundary_route_classes", uniqueStrings(routeClasses));
        result.put("boundary_rejection_reasons", uniqueStrings(rejectionReasons));
        result.put("boundary_soft_flags", uniqueStrings(softFlags));
        result.put("not_signoff_truth", true);
        return result;
    }

    private static String repairabilityStatus(
        BoundaryNetEvidence evidence,
        String routeClass,
        boolean externallyRepairable,
        boolean siteLocalReproducible
    ) {
        if (externallyRepairable) {
            return "externally_repairable";
        }
        if (siteLocalReproducible) {
            return "site_local_reproducible";
        }
        if (evidence == null || !evidence.resolvedNet) {
            return "unresolved_or_ambiguous";
        }
        return switch (routeClass) {
            case "fixed", "static", "clock_like", "reset_like", "control_like" ->
                "hard_rejected";
            case "site_local", "unrouted" -> "site_local_not_reproducible";
            default -> "not_repairable";
        };
    }

    private static String rejectionReason(
        String routeClass,
        BoundaryNetEvidence evidence,
        boolean functionalReconnectProven
    ) {
        if (functionalReconnectProven) {
            return "";
        }
        if (evidence == null || !evidence.resolvedNet) {
            return "boundary_net_unresolved_or_ambiguous";
        }
        return switch (routeClass) {
            case "fixed" -> "boundary_route_fixed";
            case "static" -> "boundary_net_static";
            case "clock_like" -> "boundary_net_clock_like";
            case "reset_like" -> "boundary_net_reset_like";
            case "control_like" -> "boundary_net_control_like";
            case "site_local" -> "boundary_site_local_not_reproducible";
            case "unrouted" -> "boundary_unrouted_not_reproducible";
            default -> evidence.failureReason == null || evidence.failureReason.isEmpty()
                ? "boundary_reconnect_not_proven"
                : evidence.failureReason;
        };
    }

    private static String evidenceCompleteness(
        BoundaryNetEvidence evidence,
        boolean functionalReconnectProven
    ) {
        if (functionalReconnectProven) {
            return "complete";
        }
        if (evidence == null || !evidence.resolvedNet) {
            return "incomplete";
        }
        if (evidence.fixedRoute
            || evidence.staticNet
            || evidence.staticLikeNet
            || evidence.clockNet
            || evidence.clockLikeNet
            || evidence.controlLikeNet
            || resetLike(evidence.netName)) {
            return "complete_hard_reject";
        }
        return "incomplete";
    }

    private static boolean resetLike(String netName) {
        if (netName == null) {
            return false;
        }
        String upper = netName.toUpperCase(Locale.ROOT);
        return upper.contains("RESET")
            || upper.contains("_RST")
            || upper.endsWith("RST")
            || upper.contains("RST_");
    }

    private static String stringValue(Object value) {
        return value instanceof String text ? text : "";
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }

    private static double rounded(double value) {
        if (!Double.isFinite(value)) {
            return 0.0;
        }
        return Math.round(value * 1000000.0) / 1000000.0;
    }

    private static List<String> uniqueStrings(Collection<String> values) {
        List<String> result = new ArrayList<>();
        Set<String> seen = new LinkedHashSet<>();
        if (values == null) {
            return result;
        }
        for (String value : values) {
            if (value == null || value.isEmpty() || !seen.add(value)) {
                continue;
            }
            result.add(value);
        }
        return result;
    }
}
