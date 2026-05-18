package com.fpl26.rw.edit.lut;

import com.fpl26.rw.edit.PlacementSearch.SiteCentroid;
import com.fpl26.rw.edit.PlacementSearch.SitePoint;
import com.fpl26.rw.edit.BoundaryProof;
import com.fpl26.rw.edit.LoadReliefPathImpact;
import com.fpl26.rw.edit.ReplicationModels;
import com.fpl26.rw.edit.ReplicationModels.PlacementTarget;
import com.fpl26.rw.edit.ReplicationModels.RecoveredSinkSet;
import com.fpl26.rw.edit.ReplicationModels.ReplicationActionParams;
import com.fpl26.rw.edit.SinkPartitioning.SinkPartitionPlan;
import com.fpl26.rw.edit.SourceSuspicionProof;
import com.fpl26.rw.edit.lut.LutSourceClassifier.LutSourceClassEvidence;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static com.fpl26.rw.edit.PlacementSearch.centroidPoint;
import static com.fpl26.rw.edit.PlacementSearch.belLocalPlacementQualityScore;
import static com.fpl26.rw.edit.PlacementSearch.dominantClockRegion;
import static com.fpl26.rw.edit.PlacementSearch.meanDistance;
import static com.fpl26.rw.edit.PlacementSearch.placementTargetMaps;
import static com.fpl26.rw.edit.PlacementSearch.putPlacementQualityEvidence;
import static com.fpl26.rw.edit.PlacementSearch.sinkBoundingSpan;
import static com.fpl26.rw.edit.PlacementSearch.targetClockRegion;
import static com.fpl26.rw.edit.PlacementSearch.totalDistance;

public final class LutReplicationScoring {
    private static final double MIN_CRITICAL_SINK_DISTANCE_REDUCTION = 0.0;
    private static final double BOUNDARY_COST_DOMINANCE_MULTIPLIER = 1.0;
    private static final double MIN_ROUTE_REDUCTION_WHEN_BOUNDARY_DOMINATES = 0.02;
    private static final double MIN_MOVED_SINK_FRACTION = 0.05;
    private static final int MIN_MOVED_SINKS_PER_REPLICA = 2;
    private static final double MAX_CONTROL_LIKE_INPUT_RISK = 0.0;
    private static final double MAX_REPLICA_COUNT_OVERHEAD_WITH_LOW_BENEFIT = 0.25;
    private static final double MIN_OUTPUT_BENEFIT_FOR_HIGH_REPLICA_OVERHEAD = 0.10;

    private LutReplicationScoring() {
    }

    public static LutCandidateScore scoreLutReplicationCandidate(
        Design design,
        Cell sourceCell,
        Net sourceNet,
        ReplicationActionParams actionParams,
        RecoveredSinkSet recovered,
        SinkPartitionPlan partition,
        List<PlacementTarget> targets,
        List<Map<String, Object>> boundaryEvidenceByReplica
    ) {
        SitePoint sourcePoint = SitePoint.fromCell(sourceCell);
        List<SitePoint> targetPoints = new ArrayList<>();
        for (PlacementTarget target : targets) {
            targetPoints.add(SitePoint.fromTarget(design, target));
        }
        SiteCentroid originalCentroid = centroidPoint(
            partition.originalGroupPins,
            recovered.sinkSiteEvidence
        );
        SiteCentroid replicaCentroid = centroidPoint(
            partition.replicaGroupPins,
            recovered.sinkSiteEvidence
        );
        double span = Math.max(1.0, sinkBoundingSpan(recovered.sinkSiteEvidence.values()));
        double outputRouteReduction = predictedOutputRouteReduction(
            sourcePoint,
            targetPoints,
            partition,
            recovered
        );
        double criticalSinkDistanceReduction = predictedCriticalSinkDistanceReduction(
            sourcePoint,
            targetPoints,
            partition,
            recovered
        );
        double criticalSinkBenefit = bounded(criticalSinkDistanceReduction);
        boolean criticalSinkMoved = partition.criticalSinkMovedToReplica();
        int totalSinks = Math.max(1, recovered.logicalPins.size());
        double movedSinkFraction = partition.replicaGroupPins.size() / (double) totalSinks;
        double clusterSeparability = originalCentroid.hasValue() && replicaCentroid.hasValue()
            ? bounded(originalCentroid.distanceTo(replicaCentroid) / span)
            : 0.0;
        double placementQuality = placementTargetQuality(
            design,
            targets,
            partition,
            recovered,
            span
        );
        BoundarySummary boundarySummary = boundarySummary(boundaryEvidenceByReplica);
        List<Map<String, Object>> boundaryProofs = boundaryProofs(boundaryEvidenceByReplica);
        Map<String, Object> boundaryProofSummary = BoundaryProof.aggregate(boundaryProofs);
        double boundaryCost = bounded(
            boundarySummary.totalRouteCost
                / Math.max(1.0, boundarySummary.boundaryInputEvidenceCount)
        );
        double controlRisk = bounded(
            (boundarySummary.controlLikeInputCount + boundarySummary.unsafeRepairInputCount)
                / (double) Math.max(1, boundarySummary.boundaryInputEvidenceCount)
        );
        double minMovedSinkFraction = actionParams == null
            ? MIN_MOVED_SINK_FRACTION
            : Math.max(0.0, actionParams.lutMinMovedSinkFraction);
        int minMovedSinksPerReplica = actionParams == null
            ? MIN_MOVED_SINKS_PER_REPLICA
            : Math.max(1, actionParams.lutMinMovedSinksPerReplica);
        double replicaOverhead = bounded(
            targets.size() / (double) Math.max(1, actionParams.maxSinkGroups)
        );
        double smallMovedGroupPenalty = bounded(
            targets.isEmpty()
                ? 1.0
                : Math.max(
                    0.0,
                    targets.size() * (double) minMovedSinksPerReplica
                        - partition.replicaGroupPins.size()
                )
                    / (double) Math.max(1, targets.size() * minMovedSinksPerReplica)
        );
        double outputFanoutReduction = bounded(
            partition.replicaGroupPins.size()
                / (double) Math.max(1, Math.max(sourceNet.getFanOut(), recovered.logicalPins.size()))
        );
        double score = bounded(
            0.22 * outputFanoutReduction
                + 0.22 * outputRouteReduction
                + 0.18 * criticalSinkBenefit
                + 0.12 * movedSinkFraction
                + 0.10 * clusterSeparability
                + 0.10 * placementQuality
                - 0.12 * boundaryCost
                - 0.12 * controlRisk
                - 0.08 * replicaOverhead
                - 0.08 * smallMovedGroupPenalty
        );
        Map<String, Object> components = new LinkedHashMap<>();
        components.put("planner_score", roundedScore(score));
        components.put("output_fanout_reduction", roundedScore(outputFanoutReduction));
        components.put("output_route_span_reduction", roundedScore(outputRouteReduction));
        components.put("critical_sink_moved_to_replica", criticalSinkMoved);
        components.put("critical_sink_replica_index", partition.criticalSinkReplicaIndex());
        components.put(
            "critical_sink_replica_group_sink_count",
            partition.criticalSinkReplicaGroupSize()
        );
        components.put(
            "critical_sink_driver_distance_reduction",
            roundedScore(criticalSinkBenefit)
        );
        components.put(
            "critical_sink_distance_reduction",
            roundedSignedMetric(criticalSinkDistanceReduction)
        );
        components.put(
            "critical_sink_driver_distance_reduction_signed",
            roundedSignedMetric(criticalSinkDistanceReduction)
        );
        components.put("moved_sink_fraction", roundedScore(movedSinkFraction));
        components.put("cluster_separability", roundedScore(clusterSeparability));
        components.put("placement_target_quality", roundedScore(placementQuality));
        components.put("placement_quality_score", roundedScore(placementQuality));
        components.put("total_lut_input_boundary_cost", roundedScore(boundaryCost));
        components.put("raw_total_lut_input_boundary_route_cost",
            roundedMetric(boundarySummary.totalRouteCost));
        components.put("control_like_input_sink_risk", roundedScore(controlRisk));
        components.put("replica_count_overhead", roundedScore(replicaOverhead));
        components.put("small_moved_group_penalty", roundedScore(smallMovedGroupPenalty));
        components.put("source_fanout", sourceNet.getFanOut());
        components.put("logical_sink_count", recovered.logicalPins.size());
        components.put("original_group_sink_count", partition.originalGroupPins.size());
        components.put("replica_group_sink_count", partition.replicaGroupPins.size());
        components.put("selected_replica_count", targets.size());
        components.put("boundary_input_evidence_count", boundarySummary.boundaryInputEvidenceCount);
        components.put("boundary_unresolved_input_count", boundarySummary.unresolvedInputCount);
        components.put("boundary_control_like_input_count", boundarySummary.controlLikeInputCount);
        components.put("boundary_site_local_or_unrouted_input_count",
            boundarySummary.siteLocalOrUnroutedInputCount);
        components.put("boundary_unsafe_repair_input_count", boundarySummary.unsafeRepairInputCount);
        components.put("boundary_proofs", boundaryProofs);
        components.put("boundary_proof_summary", boundaryProofSummary);
        components.put(
            "boundary_proof_status",
            boundaryProofSummary.getOrDefault("boundary_proof_status", "missing")
        );
        components.put("boundary_repairability", firstProofField(boundaryProofs, "repairability_status"));
        components.put("boundary_route_class", firstProofField(boundaryProofs, "route_class"));
        components.put("boundary_rejection_reason", firstProofField(boundaryProofs, "boundary_rejection_reason"));
        components.put(
            "boundary_site_local_reproducible",
            firstProofField(boundaryProofs, "site_local_reproducible")
        );
        components.put(
            "boundary_required_site_wires",
            firstProofField(boundaryProofs, "required_site_wires")
        );
        components.put(
            "boundary_conflicting_site_wires",
            firstProofField(boundaryProofs, "conflicting_site_wires")
        );
        components.put(
            "boundary_soft_flags",
            boundaryProofSummary.getOrDefault("boundary_soft_flags", List.of())
        );
        components.put("critical_sink_pin", partition.criticalSinkPin);
        components.put(
            "replica_sink_clock_region",
            dominantClockRegion(partition.replicaGroupPins, recovered.sinkSiteEvidence)
        );
        if (!targets.isEmpty()) {
            components.put("target_site", targets.get(0).site);
            components.put("target_bel", targets.get(0).bel);
            components.put("target_clock_region", targetClockRegion(design, targets.get(0)));
        }
        components.put("placement_targets", placementTargetMaps(targets));
        putPlacementQualityEvidence(components, targets, boundaryCost, null);
        components.put("grouped_sink_proof_count", recovered.groupedSinkProofs.size());
        components.put(
            "threshold_lut_min_critical_sink_distance_reduction",
            roundedMetric(MIN_CRITICAL_SINK_DISTANCE_REDUCTION)
        );
        addPreTimingGeometryEvidence(
            components,
            actionParams,
            criticalSinkMoved,
            criticalSinkDistanceReduction
        );
        components.put(
            "threshold_lut_boundary_cost_dominance_multiplier",
            roundedMetric(BOUNDARY_COST_DOMINANCE_MULTIPLIER)
        );
        components.put(
            "threshold_lut_min_route_reduction_when_boundary_dominates",
            roundedMetric(MIN_ROUTE_REDUCTION_WHEN_BOUNDARY_DOMINATES)
        );
        components.put(
            "threshold_lut_min_moved_sink_fraction",
            roundedMetric(minMovedSinkFraction)
        );
        components.put(
            "threshold_lut_min_moved_sinks_per_replica",
            minMovedSinksPerReplica
        );
        components.put(
            "lut_boundary_benefit_gate_mode",
            actionParams == null ? "timing_prune_only" : actionParams.lutBoundaryBenefitGateMode
        );
        components.put(
            "threshold_lut_max_control_like_input_risk",
            roundedMetric(MAX_CONTROL_LIKE_INPUT_RISK)
        );
        components.put(
            "threshold_lut_max_replica_count_overhead_with_low_benefit",
            roundedMetric(MAX_REPLICA_COUNT_OVERHEAD_WITH_LOW_BENEFIT)
        );
        components.put(
            "threshold_lut_min_output_benefit_for_high_replica_overhead",
            roundedMetric(MIN_OUTPUT_BENEFIT_FOR_HIGH_REPLICA_OVERHEAD)
        );
        components.put(
            "lut_output_benefit",
            roundedScore(outputFanoutReduction + outputRouteReduction)
        );
        components.put(
            "lut_boundary_cost_dominates_output_savings",
            boundaryCost >= (outputFanoutReduction + outputRouteReduction)
                * BOUNDARY_COST_DOMINANCE_MULTIPLIER
                && outputRouteReduction < MIN_ROUTE_REDUCTION_WHEN_BOUNDARY_DOMINATES
        );
        int movedSinkCount = partition.replicaGroupPins.size();
        int replicaCount = Math.max(1, targets.size());
        double outputBenefit = outputFanoutReduction + outputRouteReduction;
        boolean boundaryCostDominatesGeometry =
            boundaryCost >= outputBenefit * BOUNDARY_COST_DOMINANCE_MULTIPLIER
                && outputRouteReduction < MIN_ROUTE_REDUCTION_WHEN_BOUNDARY_DOMINATES;
        boolean smallMovedGroup =
            movedSinkFraction < minMovedSinkFraction
                || movedSinkCount < replicaCount * minMovedSinksPerReplica;
        boolean highReplicaOverheadLowGeometryBenefit =
            replicaOverhead > MAX_REPLICA_COUNT_OVERHEAD_WITH_LOW_BENEFIT
                && outputBenefit < MIN_OUTPUT_BENEFIT_FOR_HIGH_REPLICA_OVERHEAD;
        boolean borderlineGeometry = criticalSinkMoved && criticalSinkDistanceReduction < 0.0;
        boolean boundaryClean = boundarySummary.controlLikeInputCount == 0
            && boundarySummary.unresolvedInputCount == 0
            && boundarySummary.unsafeRepairInputCount == 0
            && controlRisk <= MAX_CONTROL_LIKE_INPUT_RISK;
        components.put("placement_boundary_route_proof_clean", boundaryClean);
        int originalSourceFanout = Math.max(
            sourceNet == null ? 0 : sourceNet.getFanOut(),
            recovered.logicalPins.size()
        );
        LoadReliefPathImpact.LoadReliefProof loadReliefProof = LoadReliefPathImpact.proof(
            actionParams,
            partition,
            criticalSinkMoved,
            outputRouteReduction,
            boundaryClean,
            originalSourceFanout
        );
        boolean loadReliefPreTimingEligible = loadReliefProof.strictGeometricEligible;
        boolean pathImpactAdmission = LoadReliefPathImpact.preTimingAdmission(
            actionParams,
            criticalSinkMoved,
            loadReliefPreTimingEligible
        );
        boolean pathImpactProof = LoadReliefPathImpact.provenBeforeTiming(
            actionParams,
            criticalSinkMoved,
            loadReliefPreTimingEligible
        );
        String pathImpactProofKind = LoadReliefPathImpact.preTimingProofKind(
            actionParams,
            criticalSinkMoved,
            loadReliefPreTimingEligible
        );
        List<String> softScoringFlags = softScoringFlags(
            smallMovedGroup,
            boundaryCostDominatesGeometry,
            highReplicaOverheadLowGeometryBenefit,
            borderlineGeometry
        );
        if (!criticalSinkMoved && loadReliefPreTimingEligible) {
            softScoringFlags.add(LoadReliefPathImpact.FLAG_STRICT_GEOMETRIC_LOAD_RELIEF);
        }
        components.put("lut_path_impact_proof", pathImpactProof);
        components.put("path_impact_proof_kind", pathImpactProofKind);
        components.put(
            "lut_path_impact_proof_status",
            criticalSinkMoved
                ? "critical_sink_moved"
                : pathImpactProofKind
        );
        components.put("lut_load_relief_path_impact", loadReliefPreTimingEligible);
        components.put("lut_soft_scoring_flag_count", softScoringFlags.size());
        components.put("lut_soft_scoring_flags", softScoringFlags);
        components.put(
            "legacy_lut_soft_rejection_reasons",
            legacySoftRejectionReasons(softScoringFlags)
        );
        components.put(
            "lut_load_relief_evidence",
            loadReliefEvidence(
                loadReliefProof,
                outputFanoutReduction,
                outputRouteReduction,
                movedSinkCount,
                replicaCount,
                pathImpactProofKind
            )
        );
        LoadReliefPathImpact.putCommonEvidence(
            components,
            loadReliefProof,
            pathImpactProofKind,
            null
        );
        String rejectionReason = hardRejectionReason(
            partition,
            targets,
            boundarySummary,
            boundaryProofSummary,
            controlRisk,
            pathImpactAdmission
        );
        String rejectionMessage = rejectionMessage(rejectionReason);
        putPlannerAdmissionEvidence(components, rejectionReason, softScoringFlags);
        components.put(
            "lut_planner_decision",
            rejectionReason.isEmpty()
                ? softScoringFlags.isEmpty()
                    ? "ranked_lut_clone_candidate"
                    : "model_eligible_lut_clone_candidate"
                : rejectionReason
        );
        components.put(
            "pre_apply_admission_status",
            rejectionReason.isEmpty() ? "planned" : "rejected"
        );
        return new LutCandidateScore(
            score,
            components,
            rejectionReason,
            rejectionMessage
        );
    }

    public static void addNameOnlySourceSuspicionEvidence(
        Map<String, Object> components,
        LutSourceClassEvidence sourceClass
    ) {
        addNameOnlySourceSuspicionEvidence(components, sourceClass, null, null);
    }

    public static void addNameOnlySourceSuspicionEvidence(
        Map<String, Object> components,
        LutSourceClassEvidence sourceClass,
        Net sourceNet,
        Cell sourceCell
    ) {
        if (components == null || sourceClass == null) {
            return;
        }
        SourceSuspicionProof.Proof proof = SourceSuspicionProof.prove(
            "lut_cell_replication_v1",
            sourceNet,
            sourceCell,
            sourceClass.toMap(),
            lutBoundaryStructurallyClean(components),
            true
        );
        SourceSuspicionProof.putProofEvidence(components, proof);
        if (!sourceClass.isNameOnlySuspicion()) {
            return;
        }
        components.put("source_classification_name_only_suspicion", true);
        if (!proof.canDowngradeToSoft) {
            components.put("source_classification_structural_gate", proof.structuralStatus);
            return;
        }
        components.put("source_classification_structural_gate", "clean_data_path");
        List<String> softScoringFlags = stringListComponent(
            components,
            "lut_soft_scoring_flags"
        );
        for (String flag : proof.softScoringFlags) {
            if (!softScoringFlags.contains(flag)) {
                softScoringFlags.add(flag);
            }
        }
        components.put("lut_soft_scoring_flags", softScoringFlags);
        components.put("lut_soft_scoring_flag_count", softScoringFlags.size());
        components.put(
            "legacy_lut_soft_rejection_reasons",
            legacySoftRejectionReasons(softScoringFlags)
        );
        putPlannerAdmissionEvidence(components, "", softScoringFlags);
        components.put("lut_planner_decision", "model_eligible_lut_clone_candidate");
    }

    private static String hardRejectionReason(
        SinkPartitionPlan partition,
        List<PlacementTarget> targets,
        BoundarySummary boundarySummary,
        Map<String, Object> boundaryProofSummary,
        double controlRisk,
        boolean pathImpactProof
    ) {
        if (partition.replicaGroupPins.isEmpty()) {
            return "lut_candidate_no_moved_sinks";
        }
        if (targets.isEmpty() || targets.size() != partition.replicaGroupPinSets.size()) {
            return "lut_placement_target_unavailable";
        }
        if (boundarySummary.controlLikeInputCount > 0) {
            return "lut_input_boundary_control_like";
        }
        if (boundarySummary.unresolvedInputCount > 0) {
            return "lut_input_boundary_unresolved";
        }
        if (boundarySummary.unsafeRepairInputCount > 0) {
            return "lut_input_boundary_unsafe_for_repair";
        }
        if (intValue(boundaryProofSummary.get("boundary_rejected_count")) > 0) {
            return "lut_input_boundary_unresolved";
        }
        if (controlRisk > MAX_CONTROL_LIKE_INPUT_RISK) {
            return "control_like_input_risk_too_high";
        }
        if (!pathImpactProof) {
            return "lut_no_path_impact_proof";
        }
        return "";
    }

    private static void putPlannerAdmissionEvidence(
        Map<String, Object> components,
        String rejectionReason,
        List<String> softScoringFlags
    ) {
        if (rejectionReason == null || rejectionReason.isEmpty()) {
            if (softScoringFlags != null && !softScoringFlags.isEmpty()) {
                ReplicationModels.putPlannerAdmissionEvidence(
                    components,
                    ReplicationModels.PlannerAdmissionTier.MODEL_ELIGIBLE,
                    "",
                    softScoringFlags,
                    String.join(",", softScoringFlags)
                );
                return;
            }
            ReplicationModels.putPlannerAdmissionEvidence(
                components,
                ReplicationModels.PlannerAdmissionTier.VIVADO_ELIGIBLE,
                "",
                List.of(),
                ""
            );
            return;
        }
        ReplicationModels.putPlannerAdmissionEvidence(
            components,
            ReplicationModels.PlannerAdmissionTier.HARD_REJECT,
            rejectionReason,
            List.of(),
            ""
        );
    }

    private static List<String> softScoringFlags(
        boolean smallMovedGroup,
        boolean boundaryCostDominatesGeometry,
        boolean highReplicaOverheadLowGeometryBenefit,
        boolean borderlineGeometry
    ) {
        List<String> flags = new ArrayList<>();
        if (smallMovedGroup) {
            flags.add("small_moved_group");
        }
        if (boundaryCostDominatesGeometry) {
            flags.add("boundary_cost_dominates_geometry");
        }
        if (highReplicaOverheadLowGeometryBenefit) {
            flags.add("high_replica_overhead_low_geometry_benefit");
        }
        if (borderlineGeometry) {
            flags.add("borderline_geometry");
        }
        return flags;
    }

    private static List<String> legacySoftRejectionReasons(List<String> softScoringFlags) {
        List<String> reasons = new ArrayList<>();
        if (softScoringFlags == null || softScoringFlags.isEmpty()) {
            return reasons;
        }
        if (softScoringFlags.contains("small_moved_group")) {
            reasons.add("selected_moved_group_too_small_to_matter");
        }
        if (softScoringFlags.contains("boundary_cost_dominates_geometry")) {
            reasons.add("input_boundary_cost_dominates_output_savings");
        }
        if (softScoringFlags.contains("high_replica_overhead_low_geometry_benefit")) {
            reasons.add("clone_count_overhead_too_high");
        }
        if (softScoringFlags.contains("borderline_geometry")) {
            reasons.add("replica_not_closer_to_critical_sink");
        }
        if (softScoringFlags.contains("name_only_control_suspicion")) {
            reasons.add("name_only_control_suspicion");
        }
        return reasons;
    }

    private static boolean lutBoundaryStructurallyClean(Map<String, Object> components) {
        return intValue(components.get("boundary_unresolved_input_count")) == 0
            && intValue(components.get("boundary_control_like_input_count")) == 0
            && intValue(components.get("boundary_unsafe_repair_input_count")) == 0
            && doubleValue(components.get("control_like_input_sink_risk")) <= MAX_CONTROL_LIKE_INPUT_RISK;
    }

    private static List<String> stringListComponent(
        Map<String, Object> components,
        String key
    ) {
        List<String> values = new ArrayList<>();
        if (components == null || key == null || key.isEmpty()) {
            return values;
        }
        Object value = components.get(key);
        if (value instanceof List<?> list) {
            for (Object item : list) {
                if (item != null) {
                    values.add(String.valueOf(item));
                }
            }
        }
        return values;
    }

    private static Map<String, Object> loadReliefEvidence(
        LoadReliefPathImpact.LoadReliefProof loadReliefProof,
        double outputFanoutReduction,
        double outputRouteReduction,
        int movedSinkCount,
        int replicaCount,
        String pathImpactProofKind
    ) {
        Map<String, Object> evidence = loadReliefProof == null
            ? new LinkedHashMap<>()
            : loadReliefProof.toMap(pathImpactProofKind, null);
        evidence.put("moved_sink_count", movedSinkCount);
        evidence.put("replica_count", replicaCount);
        evidence.put("output_fanout_reduction", roundedScore(outputFanoutReduction));
        evidence.put("output_route_span_reduction", roundedScore(outputRouteReduction));
        return evidence;
    }

    private static String rejectionMessage(String rejectionReason) {
        return switch (rejectionReason) {
            case "lut_candidate_no_moved_sinks" ->
                "LUT candidate partition does not move any logical sinks";
            case "lut_placement_target_unavailable" ->
                "LUT candidate has no complete legal site/BEL placement target set";
            case "lut_input_boundary_control_like" ->
                "LUT candidate input boundary includes control-like nets";
            case "lut_input_boundary_unresolved" ->
                "LUT candidate input boundary has unresolved net evidence";
            case "lut_input_boundary_unsafe_for_repair" ->
                "LUT candidate input boundary includes nets unsafe for targeted repair";
            case "lut_no_path_impact_proof" ->
                "LUT candidate does not move the critical sink and has no explicit original-net load-relief proof";
            case "critical_sink_not_moved" ->
                "LUT candidate does not move the critical sink into a replica group";
            case "replica_not_closer_to_critical_sink" ->
                "LUT replica placement is not closer to the moved critical sink";
            case "input_boundary_cost_dominates_output_savings" ->
                "LUT input-boundary cost is greater than the predicted output-side savings";
            case "clone_count_overhead_too_high" ->
                "LUT replica-count overhead is high compared with predicted output benefit";
            case "selected_moved_group_too_small_to_matter" ->
                "LUT moved sink group is too small or too small a fraction of the original fanout";
            case "control_like_input_risk_too_high" ->
                "LUT candidate input-boundary control-like risk exceeds the accepted threshold";
            default -> "";
        };
    }

    private static double predictedOutputRouteReduction(
        SitePoint sourcePoint,
        List<SitePoint> targetPoints,
        SinkPartitionPlan partition,
        RecoveredSinkSet recovered
    ) {
        if (targetPoints.isEmpty()) {
            return 0.0;
        }
        double before = totalDistance(sourcePoint, partition.originalSinkPins, recovered.sinkSiteEvidence);
        if (before <= 0.0) {
            return 0.0;
        }
        double after = totalDistance(sourcePoint, partition.originalGroupPins, recovered.sinkSiteEvidence);
        for (int index = 0; index < partition.replicaGroupPinSets.size(); index++) {
            SitePoint target = index < targetPoints.size() ? targetPoints.get(index) : SitePoint.empty();
            after += totalDistance(target, partition.replicaGroupPinSets.get(index), recovered.sinkSiteEvidence);
        }
        return bounded((before - after) / before);
    }

    private static double predictedCriticalSinkDistanceReduction(
        SitePoint sourcePoint,
        List<SitePoint> targetPoints,
        SinkPartitionPlan partition,
        RecoveredSinkSet recovered
    ) {
        int replicaIndex = partition.criticalSinkReplicaIndex();
        if (replicaIndex < 0 || replicaIndex >= targetPoints.size()) {
            return 0.0;
        }
        SitePoint criticalSinkPoint = SitePoint.fromEvidence(
            recovered.sinkSiteEvidence.get(partition.criticalSinkPin)
        );
        if (!criticalSinkPoint.hasValue()) {
            return 0.0;
        }
        double before = sourcePoint.distanceTo(criticalSinkPoint);
        if (before <= 0.0) {
            return 0.0;
        }
        double after = targetPoints.get(replicaIndex).distanceTo(criticalSinkPoint);
        return (before - after) / before;
    }

    private static double placementTargetQuality(
        Design design,
        List<PlacementTarget> targets,
        SinkPartitionPlan partition,
        RecoveredSinkSet recovered,
        double span
    ) {
        if (targets.isEmpty()) {
            return 0.0;
        }
        double quality = 0.0;
        int count = 0;
        for (int index = 0; index < targets.size(); index++) {
            List<String> pins = index < partition.replicaGroupPinSets.size()
                ? partition.replicaGroupPinSets.get(index)
                : List.of();
            SitePoint targetPoint = SitePoint.fromTarget(design, targets.get(index));
            double meanDistance = meanDistance(targetPoint, pins, recovered.sinkSiteEvidence);
            double geometryScore = 1.0 - bounded(meanDistance / Math.max(1.0, span));
            double belLocalScore = belLocalPlacementQualityScore(targets.get(index));
            quality += bounded((0.88 * geometryScore) + (0.12 * belLocalScore));
            count++;
        }
        return count == 0 ? 0.0 : bounded(quality / (double) count);
    }

    private static BoundarySummary boundarySummary(
        List<Map<String, Object>> boundaryEvidenceByReplica
    ) {
        BoundarySummary summary = new BoundarySummary();
        if (boundaryEvidenceByReplica == null) {
            return summary;
        }
        for (Map<String, Object> replicaEvidence : boundaryEvidenceByReplica) {
            summary.boundaryInputEvidenceCount += intValue(
                replicaEvidence.get("boundary_input_count")
            );
            summary.unresolvedInputCount += intValue(
                replicaEvidence.get("unresolved_input_count")
            );
            summary.controlLikeInputCount += intValue(
                replicaEvidence.get("control_like_input_count")
            );
            summary.siteLocalOrUnroutedInputCount += intValue(
                replicaEvidence.get("site_local_or_unrouted_input_count")
            );
            summary.unsafeRepairInputCount += intValue(
                replicaEvidence.get("unsafe_repair_input_count")
            );
            Object boundaryEvidence = replicaEvidence.get("boundary_input_net_evidence");
            if (boundaryEvidence instanceof List<?> entries) {
                for (Object entry : entries) {
                    if (entry instanceof Map<?, ?> map) {
                        summary.totalRouteCost += doubleValue(map.get("route_cost"));
                    }
                }
            }
        }
        return summary;
    }

    private static List<Map<String, Object>> boundaryProofs(
        List<Map<String, Object>> boundaryEvidenceByReplica
    ) {
        List<Map<String, Object>> proofs = new ArrayList<>();
        if (boundaryEvidenceByReplica == null) {
            return proofs;
        }
        for (Map<String, Object> replicaEvidence : boundaryEvidenceByReplica) {
            Object proofList = replicaEvidence.get("boundary_proofs");
            if (proofList instanceof List<?> entries) {
                for (Object entry : entries) {
                    if (entry instanceof Map<?, ?> map) {
                        proofs.add(normalizeMap(map));
                    }
                }
                continue;
            }
            Object boundaryEvidence = replicaEvidence.get("boundary_input_net_evidence");
            if (!(boundaryEvidence instanceof List<?> entries)) {
                continue;
            }
            for (Object entry : entries) {
                if (!(entry instanceof Map<?, ?> map)) {
                    continue;
                }
                Object proof = map.get("boundary_proof");
                if (proof instanceof Map<?, ?> proofMap) {
                    proofs.add(normalizeMap(proofMap));
                }
            }
        }
        return proofs;
    }

    private static Object firstProofField(List<Map<String, Object>> proofs, String fieldName) {
        if (proofs == null || proofs.isEmpty()) {
            if (fieldName.endsWith("_wires")) {
                return List.of();
            }
            if ("site_local_reproducible".equals(fieldName)) {
                return false;
            }
            return "";
        }
        return proofs.get(0).getOrDefault(fieldName, "");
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

    private static Map<String, Object> timingThresholds(
        ReplicationActionParams actionParams
    ) {
        Map<String, Object> thresholds = new LinkedHashMap<>();
        thresholds.put("timing_estimate_enabled", actionParams.timingEstimateEnabled);
        thresholds.put("timing_estimate_use_for_pruning", actionParams.timingEstimateUseForPruning);
        thresholds.put(
            "timing_estimate_strong_unfavorable_margin_ps",
            actionParams.timingEstimateStrongUnfavorableMarginPs
        );
        thresholds.put(
            "timing_estimate_max_boundary_to_output_ratio",
            actionParams.timingEstimateMaxBoundaryToOutputRatio
        );
        thresholds.put(
            "timing_estimate_geometry_slack_ratio",
            actionParams.timingEstimateGeometrySlackRatio
        );
        thresholds.put("timing_estimate_pruning_mode", actionParams.timingEstimatePruningMode);
        thresholds.put("load_relief_path_impact_enabled", actionParams.loadReliefPathImpactEnabled);
        thresholds.put(
            "load_relief_min_route_span_reduction",
            actionParams.loadReliefMinRouteSpanReduction
        );
        thresholds.put("load_relief_min_fanout_drop", actionParams.loadReliefMinFanoutDrop);
        thresholds.put(
            "load_relief_min_moved_branch_outlier_score",
            actionParams.loadReliefMinMovedBranchOutlierScore
        );
        thresholds.put("load_relief_requires_timing_model", actionParams.loadReliefRequiresTimingModel);
        return thresholds;
    }

    private static void addPreTimingGeometryEvidence(
        Map<String, Object> components,
        ReplicationActionParams actionParams,
        boolean criticalSinkMoved,
        double criticalSinkDistanceReduction
    ) {
        double geometrySlackRatio = geometrySlackRatio(actionParams);
        double configuredGeometrySlackRatio = actionParams == null
            ? 0.0
            : Math.max(0.0, actionParams.timingEstimateGeometrySlackRatio);
        components.put(
            "timing_estimate_geometry_slack_ratio",
            roundedMetric(configuredGeometrySlackRatio)
        );
        components.put("geometry_slack_active_ratio", roundedMetric(geometrySlackRatio));
        components.put(
            "geometry_slack_used",
            criticalSinkMoved
                && criticalSinkDistanceReduction < 0.0
                && criticalSinkDistanceReduction >= -geometrySlackRatio
        );
        components.put(
            "pre_timing_geometry_status",
            preTimingGeometryStatus(
                criticalSinkMoved,
                criticalSinkDistanceReduction,
                geometrySlackRatio
            )
        );
    }

    private static String preTimingGeometryStatus(
        boolean criticalSinkMoved,
        double criticalSinkDistanceReduction,
        double geometrySlackRatio
    ) {
        if (!criticalSinkMoved) {
            return "critical_sink_not_moved";
        }
        if (criticalSinkDistanceReduction >= 0.0) {
            return "closer_by_geometry";
        }
        if (criticalSinkDistanceReduction >= -geometrySlackRatio) {
            return "within_geometry_slack";
        }
        return "outside_geometry_slack";
    }

    private static double geometrySlackRatio(ReplicationActionParams actionParams) {
        if (actionParams == null || !actionParams.timingEstimateEnabled) {
            return 0.0;
        }
        return Math.max(0.0, actionParams.timingEstimateGeometrySlackRatio);
    }

    private static int intValue(Object value) {
        if (value instanceof Number number) {
            return number.intValue();
        }
        return 0;
    }

    private static double doubleValue(Object value) {
        if (value instanceof Number number) {
            return number.doubleValue();
        }
        return 0.0;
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

    private static double roundedSignedMetric(double value) {
        if (!Double.isFinite(value)) {
            return 0.0;
        }
        return Math.round(value * 1000000.0) / 1000000.0;
    }

    private static final class BoundarySummary {
        private int boundaryInputEvidenceCount = 0;
        private int unresolvedInputCount = 0;
        private int controlLikeInputCount = 0;
        private int siteLocalOrUnroutedInputCount = 0;
        private int unsafeRepairInputCount = 0;
        private double totalRouteCost = 0.0;
    }

    public static final class LutCandidateScore {
        public final double score;
        public final Map<String, Object> components;
        public final String rejectionReason;
        public final String rejectionMessage;

        private LutCandidateScore(
            double score,
            Map<String, Object> components,
            String rejectionReason,
            String rejectionMessage
        ) {
            this.score = roundedScore(score);
            this.components = new LinkedHashMap<>(components);
            this.rejectionReason = rejectionReason == null ? "" : rejectionReason;
            this.rejectionMessage = rejectionMessage == null ? "" : rejectionMessage;
        }

        public boolean accepted() {
            return rejectionReason.isEmpty();
        }
    }
}
