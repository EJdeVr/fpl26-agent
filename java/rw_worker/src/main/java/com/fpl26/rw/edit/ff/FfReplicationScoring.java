package com.fpl26.rw.edit.ff;

import com.fpl26.rw.edit.PlacementSearch.SiteCentroid;
import com.fpl26.rw.edit.PlacementSearch.SitePoint;
import com.fpl26.rw.edit.LoadReliefPathImpact;
import com.fpl26.rw.edit.ReplicationModels;
import com.fpl26.rw.edit.ReplicationModels.PlacementTarget;
import com.fpl26.rw.edit.ReplicationModels.RecoveredSinkSet;
import com.fpl26.rw.edit.ReplicationModels.ReplicationActionParams;
import com.fpl26.rw.edit.ReplicationModels.SinkSiteEvidence;
import com.fpl26.rw.edit.SinkPartitioning.SinkPartitionPlan;
import com.fpl26.rw.edit.SourceSuspicionProof;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;

import java.util.ArrayList;
import java.util.Collection;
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
import static com.fpl26.rw.edit.ff.FfSourceClassifier.isControlLogicalSinkPin;

public final class FfReplicationScoring {
    private FfReplicationScoring() {
    }

    public static FfCandidateScore scoreFfDriverCandidate(
        Design design,
        Cell sourceCell,
        Net sourceNet,
        ReplicationActionParams actionParams,
        String criticalSinkPin,
        RecoveredSinkSet recovered,
        SinkPartitionPlan partition,
        List<PlacementTarget> targets,
        Map<String, Object> assessmentComponents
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
        double criticalSinkDistanceReduction = predictedCriticalSinkDistanceReduction(
            sourcePoint,
            targetPoints,
            partition,
            criticalSinkPoint
        );
        double criticalSinkBenefit = bounded(criticalSinkDistanceReduction);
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
        components.put(
            "critical_sink_distance_reduction",
            roundedSignedMetric(criticalSinkDistanceReduction)
        );
        components.put(
            "critical_sink_driver_distance_reduction_signed",
            roundedSignedMetric(criticalSinkDistanceReduction)
        );
        components.put("critical_sink_moved_to_replica", criticalSinkMoved);
        components.put("critical_sink_replica_index", criticalSinkReplicaIndex);
        components.put("critical_sink_replica_group_sink_count", criticalSinkReplicaGroupSize);
        components.put("moved_sink_fraction", roundedScore(movedSinkFraction));
        components.put("placement_target_quality", roundedScore(placementQuality));
        components.put("placement_quality_score", roundedScore(placementQuality));
        components.put("control_sink_safety", roundedScore(controlSafety));
        components.put("source_fanout", sourceNet.getFanOut());
        components.put("logical_sink_count", recovered.logicalPins.size());
        components.put("selected_replica_count", targets.size());
        components.put("threshold_ff_green_fanout_threshold", actionParams.ffGreenFanoutThreshold);
        components.put("threshold_ff_model_eligible_min_fanout", actionParams.ffModelEligibleMinFanout);
        components.put("ff_large_fanout_benefit_gate_mode", actionParams.ffLargeFanoutBenefitGateMode);
        components.put(
            "ff_placement_frontier_cap_per_partition",
            actionParams.ffPlacementFrontierCapPerPartition
        );
        boolean lowFanoutModelEligible =
            recovered.logicalPins.size() < Math.max(1, actionParams.ffGreenFanoutThreshold)
                && recovered.logicalPins.size()
                    >= Math.max(2, actionParams.ffModelEligibleMinFanout);
        components.put(
            "ff_fanout_admission_status",
            lowFanoutModelEligible ? "model_eligible_low_fanout" : "green_fanout"
        );
        components.put("ff_low_fanout_model_eligible", lowFanoutModelEligible);
        if (lowFanoutModelEligible) {
            addSoftScoringFlag(components, "low_fanout_model_eligible");
        }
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
        components.put("critical_sink_pin", criticalSinkPin);
        components.put(
            "ff_partition_orientation",
            partition.criticalSinkMovedToReplica()
                ? "critical_sink_to_replica"
                : (
                    partition.originalGroupPins.contains(criticalSinkPin)
                        ? "critical_sink_on_original"
                        : "critical_sink_unknown"
                )
        );
        components.put(
            "ff_partition_swapped_for_path_impact",
            partition.criticalSinkOrientationSwapped()
        );
        if (!targets.isEmpty()) {
            components.put("target_site", targets.get(0).site);
            components.put("target_bel", targets.get(0).bel);
            components.put("target_clock_region", targetClockRegion(design, targets.get(0)));
        }
        addPreTimingGeometryEvidence(
            components,
            actionParams,
            criticalSinkMoved,
            criticalSinkDistanceReduction
        );
        components.put("placement_targets", placementTargetMaps(targets));
        components.put(
            "replica_sink_clock_region",
            dominantClockRegion(partition.replicaGroupPins, recovered.sinkSiteEvidence)
        );
        if (assessmentComponents != null) {
            components.putAll(assessmentComponents);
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
        putPlacementQualityEvidence(components, targets, averageBoundaryCost, null);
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
        boolean boundaryClean = "proven".equals(String.valueOf(
            components.getOrDefault("pre_apply_admission_status", "")
        ));
        components.put("placement_boundary_route_proof_clean", boundaryClean);
        int originalSourceFanout = Math.max(
            sourceNet == null ? 0 : sourceNet.getFanOut(),
            recovered.logicalPins.size()
        );
        LoadReliefPathImpact.LoadReliefProof loadReliefProof = LoadReliefPathImpact.proof(
            actionParams,
            partition,
            criticalSinkMoved,
            routeReduction,
            boundaryClean,
            originalSourceFanout
        );
        boolean loadReliefPreTimingEligible = loadReliefProof.strictGeometricEligible;
        boolean pathImpactProof = LoadReliefPathImpact.provenBeforeTiming(
            actionParams,
            criticalSinkMoved,
            loadReliefPreTimingEligible
        );
        boolean pathImpactAdmission = LoadReliefPathImpact.preTimingAdmission(
            actionParams,
            criticalSinkMoved,
            loadReliefPreTimingEligible
        );
        String pathImpactProofKind = LoadReliefPathImpact.preTimingProofKind(
            actionParams,
            criticalSinkMoved,
            loadReliefPreTimingEligible
        );
        components.put("ff_path_impact_proof", pathImpactProof);
        components.put("path_impact_proof_kind", pathImpactProofKind);
        components.put(
            "ff_path_impact_proof_status",
            criticalSinkMoved
                ? "critical_sink_moved"
                : pathImpactProofKind
        );
        components.put("ff_load_relief_path_impact", loadReliefPreTimingEligible);
        components.put(
            "ff_load_relief_evidence",
            loadReliefEvidence(
                loadReliefProof,
                routeReduction,
                movedSinkFraction,
                targets.size(),
                pathImpactProofKind
            )
        );
        LoadReliefPathImpact.putCommonEvidence(
            components,
            loadReliefProof,
            pathImpactProofKind,
            null
        );
        if (!criticalSinkMoved && loadReliefPreTimingEligible) {
            addSoftScoringFlag(
                components,
                LoadReliefPathImpact.FLAG_STRICT_GEOMETRIC_LOAD_RELIEF
            );
        }
        SourceSuspicionProof.Proof sourceSuspicionProof =
            SourceSuspicionProof.fromComponents(
                "ff_driver_fanout_replication_v1",
                sourceNet,
                sourceCell,
                components,
                boundaryClean,
                true
            );
        SourceSuspicionProof.putProofEvidenceAndAppendSoftFlags(
            components,
            sourceSuspicionProof,
            "ff_soft_scoring_flags",
            "ff_soft_scoring_flag_count"
        );
        if (sourceSuspicionProof.canDowngradeToSoft) {
            components.put("source_classification_structural_gate", "clean_data_path");
        } else if (Boolean.TRUE.equals(components.get("source_classification_name_only_suspicion"))) {
            components.put(
                "source_classification_structural_gate",
                sourceSuspicionProof.structuralStatus
            );
        }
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
        String hardRejectionReason = pathImpactAdmission ? "" : "ff_no_path_impact_proof";
        if (!hardRejectionReason.isEmpty()) {
            components.put("ff_driver_planner_decision", hardRejectionReason);
            components.put("pre_apply_admission_status", "rejected");
        }
        putFfPlannerAdmissionEvidence(components, hardRejectionReason);
        return new FfCandidateScore(roundedScore(score), components);
    }

    public static String controlledFfPhysicalBenefitRejectionReason(
        FfCandidateScore score
    ) {
        if (score == null || score.components == null) {
            return null;
        }
        Map<String, Object> components = score.components;
        String plannerDecision = String.valueOf(
            components.getOrDefault("ff_driver_planner_decision", "")
        );
        String hardReason = String.valueOf(
            components.getOrDefault("hard_rejection_reason", "")
        );
        if (
            "ff_no_path_impact_proof".equals(plannerDecision)
                || "ff_no_path_impact_proof".equals(hardReason)
        ) {
            return "ff_no_path_impact_proof";
        }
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
        double criticalSinkDistanceReduction = numericComponent(
            components,
            "critical_sink_driver_distance_reduction_signed"
        );
        if (!components.containsKey("critical_sink_driver_distance_reduction_signed")) {
            criticalSinkDistanceReduction = numericComponent(
                components,
                "critical_sink_driver_distance_reduction"
            );
        }
        double geometrySlackRatio = numericComponent(components, "geometry_slack_active_ratio");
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
            markHardPhysicalReject(
                components,
                "critical_sink_not_moved_for_large_fanout",
                "critical_sink_not_moved_for_large_fanout"
            );
            return "critical_sink_not_moved_for_large_fanout";
        }
        if (
            criticalSinkDistanceReduction < -geometrySlackRatio
                && routeReduction < averageBoundaryCost
        ) {
            markPhysicalBenefitSoftFlag(
                components,
                "large_fanout_borderline_geometry",
                "critical_sink_replica_not_closer"
            );
        }
        if (replicaCount > 1.0 && marginalRouteReduction < averageBoundaryCost / replicaCount) {
            markPhysicalBenefitSoftFlag(
                components,
                "large_fanout_clone_count_overhead",
                "clone_count_overhead_too_high"
            );
        }
        if (routeReduction < averageBoundaryCost * movedFraction) {
            markPhysicalBenefitSoftFlag(
                components,
                "large_fanout_boundary_cost_dominates_q_savings",
                "large_fanout_boundary_cost_dominates_q_savings"
            );
        }
        if (
            movedFraction <= 0.05
                && routeReduction < 0.02
                && fullScore < 0.08
                && boundaryCost >= 1.25
        ) {
            markPhysicalBenefitSoftFlag(
                components,
                "large_fanout_boundary_cost_dominates_q_savings",
                "large_fanout_boundary_cost_dominates_q_savings"
            );
        }
        return null;
    }

    private static void markHardPhysicalReject(
        Map<String, Object> components,
        String hardReason,
        String legacyReason
    ) {
        components.put("ff_driver_planner_decision", hardReason);
        components.put("pre_apply_admission", "rejected_physical_cost");
        components.put("pre_apply_admission_status", "rejected");
        components.put("physical_benefit_rejection_reason", hardReason);
        components.put("legacy_ff_physical_rejection_reason", legacyReason);
        putFfPlannerAdmissionEvidence(components, hardReason);
    }

    private static void markPhysicalBenefitSoftFlag(
        Map<String, Object> components,
        String softFlag,
        String legacyReason
    ) {
        addSoftScoringFlag(components, softFlag);
        List<String> legacyReasons = stringListComponent(
            components,
            "legacy_ff_soft_rejection_reasons"
        );
        if (legacyReason != null
            && !legacyReason.isEmpty()
            && !legacyReasons.contains(legacyReason)) {
            legacyReasons.add(legacyReason);
        }
        components.put("legacy_ff_soft_rejection_reasons", legacyReasons);
        components.put("physical_benefit_soft_flag_count", legacyReasons.size());
        components.put("physical_benefit_soft_rejection_reasons", legacyReasons);
        components.put("physical_benefit_rejection_reason", "");
        putFfPlannerAdmissionEvidence(components, "");
    }

    private static void addSoftScoringFlag(
        Map<String, Object> components,
        String softFlag
    ) {
        if (components == null || softFlag == null || softFlag.isEmpty()) {
            return;
        }
        List<String> flags = stringListComponent(components, "ff_soft_scoring_flags");
        if (!flags.contains(softFlag)) {
            flags.add(softFlag);
        }
        components.put("ff_soft_scoring_flags", flags);
        components.put("ff_soft_scoring_flag_count", flags.size());
    }

    private static void putFfPlannerAdmissionEvidence(
        Map<String, Object> components,
        String hardRejectionReason
    ) {
        if (components == null) {
            return;
        }
        if (hardRejectionReason != null && !hardRejectionReason.isEmpty()) {
            ReplicationModels.putPlannerAdmissionEvidence(
                components,
                ReplicationModels.PlannerAdmissionTier.HARD_REJECT,
                hardRejectionReason,
                List.of(),
                ""
            );
            return;
        }
        List<String> softFlags = stringListComponent(components, "ff_soft_scoring_flags");
        if (!softFlags.isEmpty()) {
            ReplicationModels.putPlannerAdmissionEvidence(
                components,
                ReplicationModels.PlannerAdmissionTier.MODEL_ELIGIBLE,
                "",
                softFlags,
                String.join(",", softFlags)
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
    }

    private static Map<String, Object> loadReliefEvidence(
        LoadReliefPathImpact.LoadReliefProof loadReliefProof,
        double routeReduction,
        double movedSinkFraction,
        int replicaCount,
        String pathImpactProofKind
    ) {
        Map<String, Object> evidence = loadReliefProof == null
            ? new LinkedHashMap<>()
            : loadReliefProof.toMap(pathImpactProofKind, null);
        evidence.put("replica_count", replicaCount);
        evidence.put("route_span_reduction", roundedScore(routeReduction));
        evidence.put("moved_sink_fraction", roundedScore(movedSinkFraction));
        return evidence;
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
        if (value instanceof Collection<?> collection) {
            for (Object item : collection) {
                if (item == null) {
                    continue;
                }
                String text = String.valueOf(item);
                if (!text.isEmpty() && !values.contains(text)) {
                    values.add(text);
                }
            }
        } else if (value instanceof String text && !text.isEmpty()) {
            values.add(text);
        }
        return values;
    }

    public static String controlledFfPhysicalBenefitRejectionMessage(
        String reason,
        FfCandidateScore score
    ) {
        if ("ff_no_path_impact_proof".equals(reason)) {
            Map<String, Object> components = score.components;
            return "large fanout FF clone has no explicit path-impact proof: critical_sink="
                + components.getOrDefault("critical_sink_pin", "")
                + " moved="
                + components.getOrDefault("large_fanout_moved_sink_count", "")
                + " total="
                + components.getOrDefault("large_fanout_full_sink_count", "")
                + " route_reduction="
                + components.getOrDefault("predicted_route_span_reduction", "")
                + " path_impact_status="
                + components.getOrDefault("ff_path_impact_proof_status", "");
        }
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

    public static String controlledFfDecisionFromReason(String reason) {
        if (reason == null || reason.isEmpty()) {
            return "lone_ff_clone_evidence_gap";
        }
        if (reason.equals("large_fanout_boundary_cost_dominates_q_savings")) {
            return "large_fanout_boundary_cost_dominates_q_savings";
        }
        if (reason.equals("ff_no_path_impact_proof")) {
            return "ff_no_path_impact_proof";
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

    public static String controlledFfPlanRejectionReason(String message) {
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

    public static Map<String, Object> largeFanoutEvidence(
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
        List<SinkPartitionPlan> partitions = SinkPartitionPlan.candidatePartitions(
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

    public static int largeFanoutFullSinkProofCap(ReplicationActionParams actionParams) {
        int maxCandidateSinks = Math.max(1, actionParams.maxCandidateSinks);
        int maxSinkGroups = Math.max(2, actionParams.maxSinkGroups);
        return maxCandidateSinks * maxSinkGroups;
    }

    public static double numericComponent(Map<String, Object> components, String key) {
        Object value = components.get(key);
        if (value instanceof Number number) {
            return number.doubleValue();
        }
        return 0.0;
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

    private static double predictedCriticalSinkDistanceReduction(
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
        return (before - targetPoint.distanceTo(criticalSinkPoint)) / before;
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
        double geometryScore = bounded((0.65 * regionScore) + (0.35 * distanceScore));
        double belLocalScore = belLocalPlacementQualityScore(target);
        return bounded((0.88 * geometryScore) + (0.12 * belLocalScore));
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

    private static List<Map<String, Object>> sampleMaps(
        List<Map<String, Object>> values,
        int maxItems
    ) {
        List<Map<String, Object>> sample = new ArrayList<>();
        if (values == null || maxItems <= 0) {
            return sample;
        }
        for (Map<String, Object> value : values) {
            if (value != null) {
                sample.add(value);
            }
            if (sample.size() >= maxItems) {
                break;
            }
        }
        return sample;
    }

    private static List<String> sampleStrings(List<String> values, int maxItems) {
        List<String> sample = new ArrayList<>();
        if (values == null || maxItems <= 0) {
            return sample;
        }
        for (String value : values) {
            if (value != null) {
                sample.add(value);
            }
            if (sample.size() >= maxItems) {
                break;
            }
        }
        return sample;
    }

    public static final class FfCandidateScore {
        public final double score;
        public final Map<String, Object> components;

        public FfCandidateScore(double score, Map<String, Object> components) {
            this.score = score;
            this.components = components;
        }
    }
}
