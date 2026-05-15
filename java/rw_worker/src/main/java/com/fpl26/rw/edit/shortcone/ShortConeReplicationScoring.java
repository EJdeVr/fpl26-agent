package com.fpl26.rw.edit.shortcone;

import com.fpl26.rw.edit.PlacementSearch.SiteCentroid;
import com.fpl26.rw.edit.PlacementSearch.SitePoint;
import com.fpl26.rw.edit.BoundaryProof;
import com.fpl26.rw.edit.LoadReliefPathImpact;
import com.fpl26.rw.edit.ReplicationModels;
import com.fpl26.rw.edit.ReplicationModels.PlacementTarget;
import com.fpl26.rw.edit.ReplicationModels.RecoveredSinkSet;
import com.fpl26.rw.edit.ReplicationModels.ReplicationActionParams;
import com.fpl26.rw.edit.SinkPartitioning.SinkPartitionPlan;
import com.fpl26.rw.edit.TimingEstimateModels;
import com.fpl26.rw.edit.TimingEstimateService;
import com.fpl26.rw.edit.shortcone.ShortConeBoundaryPlanner.ShortConeBoundaryPlan;
import com.fpl26.rw.edit.shortcone.ShortConeSourceClassifier.ShortConeSourceClassEvidence;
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
import static com.fpl26.rw.edit.lut.LutReplicationScoring.addRwTimingEstimateSkipped;

public final class ShortConeReplicationScoring {
    private static final double SHORT_CONE_BOUNDARY_COST_DOMINANCE_MULTIPLIER = 1.0;
    private static final double SHORT_CONE_MIN_ROUTE_REDUCTION_WHEN_BOUNDARY_DOMINATES = 0.02;
    private static final double SHORT_CONE_INTERNAL_COST_DOMINANCE_MULTIPLIER = 1.0;
    private static final double SHORT_CONE_MIN_OUTPUT_BENEFIT_FOR_INTERNAL_COST = 0.02;
    private static final double SHORT_CONE_MIN_MARGINAL_BENEFIT_PER_REPLICA = 0.01;

    private ShortConeReplicationScoring() {
    }

    public static ShortConeCandidateScore scoreShortConeReplicationCandidate(
        Design design,
        Cell sourceCell,
        Net sourceNet,
        ReplicationActionParams actionParams,
        RecoveredSinkSet recovered,
        ShortConeModel cone,
        SinkPartitionPlan partition,
        List<PlacementTarget> targets,
        ShortConeBoundaryPlan boundaryPlan,
        ShortConeSourceClassEvidence sourceClass
    ) {
        SitePoint sourcePoint = SitePoint.fromCell(sourceCell);
        List<PlacementTarget> rootTargets = rootPlacementTargets(
            partition,
            targets,
            sourceCell == null ? "" : sourceCell.getName()
        );
        List<SitePoint> rootTargetPoints = new ArrayList<>();
        for (PlacementTarget target : rootTargets) {
            rootTargetPoints.add(SitePoint.fromTarget(design, target));
        }
        SiteCentroid originalCentroid = centroidPoint(
            partition == null ? List.of() : partition.originalGroupPins,
            recovered == null ? Map.of() : recovered.sinkSiteEvidence
        );
        SiteCentroid replicaCentroid = centroidPoint(
            partition == null ? List.of() : partition.replicaGroupPins,
            recovered == null ? Map.of() : recovered.sinkSiteEvidence
        );
        double span = recovered == null
            ? 1.0
            : Math.max(1.0, sinkBoundingSpan(recovered.sinkSiteEvidence.values()));
        double outputRouteReduction = predictedOutputRouteReduction(
            sourcePoint,
            rootTargetPoints,
            partition,
            recovered
        );
        double criticalSinkDistanceReduction = predictedCriticalSinkDistanceReduction(
            sourcePoint,
            rootTargetPoints,
            partition,
            recovered
        );
        boolean criticalSinkMoved = partition != null && partition.criticalSinkMovedToReplica();
        double criticalSinkBenefit = bounded(criticalSinkDistanceReduction);
        int totalSinks = recovered == null ? 1 : Math.max(1, recovered.logicalPins.size());
        int movedSinkCount = partition == null ? 0 : partition.replicaGroupPins.size();
        int selectedReplicaCount = partition == null ? 0 : partition.replicaGroupPinSets.size();
        int coneCellCount = cone == null ? 0 : cone.cellCount();
        int expectedPlacementTargetCount = selectedReplicaCount * Math.max(0, coneCellCount);
        double movedSinkFraction = movedSinkCount / (double) totalSinks;
        double clusterSeparability = originalCentroid.hasValue() && replicaCentroid.hasValue()
            ? bounded(originalCentroid.distanceTo(replicaCentroid) / span)
            : 0.0;
        double placementQuality = placementTargetQuality(
            design,
            rootTargets,
            partition,
            recovered,
            span
        );
        BoundarySummary boundarySummary = boundarySummary(boundaryPlan);
        List<Map<String, Object>> boundaryProofs = boundaryProofs(boundaryPlan);
        Map<String, Object> boundaryProofSummary = BoundaryProof.aggregate(boundaryProofs);
        int maxConeCells = actionParams == null ? Math.max(1, coneCellCount) : Math.max(1, actionParams.maxConeCells);
        int maxConeDepth = actionParams == null || cone == null
            ? Math.max(1, cone == null ? 1 : cone.depth)
            : Math.max(1, actionParams.maxConeDepth);
        double coneSizeOverhead = bounded(coneCellCount / (double) maxConeCells);
        double coneDepthOverhead = bounded((cone == null ? 0 : cone.depth) / (double) maxConeDepth);
        double boundaryInputTimingCost = bounded(
            boundarySummary.totalRouteCost / (double) Math.max(1, boundarySummary.boundaryInputCount)
        );
        double internalReplicaConeCostProxy = bounded(
            (selectedReplicaCount * Math.max(1, coneCellCount + (cone == null ? 0 : cone.depth)))
                / (double) Math.max(1, Math.max(1, maxConeCells) * Math.max(1, Math.max(1, actionParams == null ? selectedReplicaCount : actionParams.maxReplicas)))
        );
        double outputFanoutReduction = sourceNet == null
            ? movedSinkFraction
            : bounded(movedSinkCount / (double) Math.max(1, Math.max(sourceNet.getFanOut(), totalSinks)));
        double replicaCountMarginalBenefit = selectedReplicaCount <= 0
            ? 0.0
            : bounded(movedSinkFraction / (double) selectedReplicaCount);
        double outputBenefit = bounded(outputFanoutReduction + outputRouteReduction + criticalSinkBenefit);
        double sourceControlRisk = sourceClass == null || sourceClass.isDataDriver()
            ? 0.0
            : sourceClass.isNameOnlySuspicion()
                ? 0.15
                : 1.0;
        double minMarginalBenefitPerReplica = actionParams == null
            ? SHORT_CONE_MIN_MARGINAL_BENEFIT_PER_REPLICA
            : Math.max(0.0, actionParams.shortConeMinMarginalBenefitPerReplica);
        boolean boundaryCostUnfavorable = boundaryInputTimingCost >= outputBenefit
            * SHORT_CONE_BOUNDARY_COST_DOMINANCE_MULTIPLIER
            && outputRouteReduction < SHORT_CONE_MIN_ROUTE_REDUCTION_WHEN_BOUNDARY_DOMINATES;
        boolean internalCostDominatesOutputSavings =
            internalReplicaConeCostProxy >= outputBenefit
                * SHORT_CONE_INTERNAL_COST_DOMINANCE_MULTIPLIER
                && outputBenefit < SHORT_CONE_MIN_OUTPUT_BENEFIT_FOR_INTERNAL_COST;
        boolean cloneCountHasNoMarginalBenefit = selectedReplicaCount > 1
            && replicaCountMarginalBenefit < minMarginalBenefitPerReplica;
        boolean boundaryClean = sourceClass != null
            && sourceClass.structurallyAdmissibleDataPath()
            && boundarySummary.unresolvedInputCount == 0
            && boundarySummary.fixedInputCount == 0
            && boundarySummary.hardUnextendableInputCount == 0
            && boundarySummary.controlLikeInputCount == 0
            && boundarySummary.broadControlInputCount == 0
            && boundarySummary.siteLocalOrUnroutedInputCount == 0
            && boundarySummary.unsafeRepairInputCount == 0;
        boolean loadReliefPreTimingEligible = LoadReliefPathImpact.strictPreTimingEligible(
            actionParams,
            partition,
            criticalSinkMoved,
            outputRouteReduction,
            boundaryClean
        );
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
        boolean borderlineGeometry =
            criticalSinkMoved
                && criticalSinkDistanceReduction < -geometrySlackRatio(actionParams);
        List<String> softScoringFlags = softScoringFlags(
            boundaryCostUnfavorable,
            internalCostDominatesOutputSavings,
            cloneCountHasNoMarginalBenefit,
            borderlineGeometry,
            !criticalSinkMoved && loadReliefPreTimingEligible
        );
        if (LoadReliefPathImpact.KIND_LOAD_RELIEF_PENDING_TIMING_MODEL.equals(pathImpactProofKind)) {
            softScoringFlags.add("load_relief_pending_timing_model");
        }
        if (!criticalSinkMoved && loadReliefPreTimingEligible) {
            softScoringFlags.add(LoadReliefPathImpact.FLAG_STRICT_GEOMETRIC_LOAD_RELIEF);
        }
        if (sourceClass != null && sourceClass.isNameOnlySuspicion() && boundaryClean) {
            softScoringFlags.add("name_only_control_suspicion");
        }
        double score = bounded(
            0.18 * outputFanoutReduction
                + 0.18 * outputRouteReduction
                + 0.17 * criticalSinkBenefit
                + 0.12 * movedSinkFraction
                + 0.10 * replicaCountMarginalBenefit
                + 0.10 * clusterSeparability
                + 0.12 * placementQuality
                - 0.09 * boundaryInputTimingCost
                - 0.08 * internalReplicaConeCostProxy
                - 0.06 * coneSizeOverhead
                - 0.05 * coneDepthOverhead
                - 0.20 * sourceControlRisk
        );
        Map<String, Object> components = new LinkedHashMap<>();
        components.put("placement_boundary_route_proof_clean", boundaryClean);
        components.put("planner_score", roundedScore(score));
        components.put("short_cone_candidate_score", roundedScore(score));
        components.put("output_fanout_reduction", roundedScore(outputFanoutReduction));
        components.put("output_route_span_reduction", roundedScore(outputRouteReduction));
        components.put("short_cone_output_benefit", roundedScore(outputBenefit));
        components.put("critical_sink_moved_to_replica", criticalSinkMoved);
        components.put(
            "critical_sink_replica_index",
            partition == null ? -1 : partition.criticalSinkReplicaIndex()
        );
        components.put(
            "critical_sink_replica_group_sink_count",
            partition == null ? 0 : partition.criticalSinkReplicaGroupSize()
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
        components.put("replica_count_marginal_benefit", roundedScore(replicaCountMarginalBenefit));
        components.put("cluster_separability", roundedScore(clusterSeparability));
        components.put("placement_quality", roundedScore(placementQuality));
        components.put("placement_target_quality", roundedScore(placementQuality));
        components.put("placement_quality_score", roundedScore(placementQuality));
        components.put("boundary_input_timing_cost", roundedScore(boundaryInputTimingCost));
        components.put("total_short_cone_boundary_cost", roundedScore(boundarySummary.totalRouteCost));
        components.put("short_cone_boundary_cost_unfavorable", boundaryCostUnfavorable);
        components.put("internal_replica_cone_cost_proxy", roundedScore(internalReplicaConeCostProxy));
        components.put(
            "short_cone_internal_cost_dominates_output_savings",
            internalCostDominatesOutputSavings
        );
        components.put("cone_size_overhead", roundedScore(coneSizeOverhead));
        components.put("cone_depth_overhead", roundedScore(coneDepthOverhead));
        components.put("boundary_input_count", boundarySummary.boundaryInputCount);
        components.put("boundary_unresolved_input_count", boundarySummary.unresolvedInputCount);
        components.put("boundary_fixed_input_count", boundarySummary.fixedInputCount);
        components.put("boundary_control_like_input_count", boundarySummary.controlLikeInputCount);
        components.put("boundary_site_local_or_unrouted_input_count",
            boundarySummary.siteLocalOrUnroutedInputCount);
        components.put("boundary_unsafe_repair_input_count", boundarySummary.unsafeRepairInputCount);
        components.put("boundary_hard_unextendable_input_count", boundarySummary.hardUnextendableInputCount);
        components.put("boundary_broad_control_input_count", boundarySummary.broadControlInputCount);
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
        components.put("source_control_risk", roundedScore(sourceControlRisk));
        components.put("short_cone_clone_count_no_marginal_benefit", cloneCountHasNoMarginalBenefit);
        components.put("short_cone_path_impact_proof", pathImpactProof);
        components.put("path_impact_proof_kind", pathImpactProofKind);
        components.put(
            "short_cone_path_impact_proof_status",
            criticalSinkMoved
                ? "critical_sink_moved"
                : pathImpactProofKind
        );
        components.put("short_cone_load_relief_path_impact", loadReliefPreTimingEligible);
        components.put(
            "short_cone_load_relief_evidence",
            loadReliefEvidence(
                partition,
                criticalSinkMoved,
                outputFanoutReduction,
                outputRouteReduction,
                movedSinkCount,
                selectedReplicaCount,
                actionParams,
                boundaryClean,
                pathImpactProofKind
            )
        );
        LoadReliefPathImpact.putCommonEvidence(
            components,
            actionParams,
            partition,
            criticalSinkMoved,
            outputRouteReduction,
            boundaryClean,
            pathImpactProofKind,
            null
        );
        components.put("short_cone_soft_scoring_flags", softScoringFlags);
        components.put("short_cone_soft_scoring_flag_count", softScoringFlags.size());
        components.put(
            "legacy_short_cone_soft_rejection_reasons",
            legacySoftRejectionReasons(softScoringFlags)
        );
        components.put(
            "short_cone_benefit_gate_mode",
            actionParams == null ? "timing_prune_only" : actionParams.shortConeBenefitGateMode
        );
        components.put("source_classification", sourceClass == null ? "" : sourceClass.classification);
        components.put("short_cone_source_classification", sourceClass == null ? "" : sourceClass.classification);
        components.put(
            "source_classification_name_only_suspicion",
            sourceClass != null && sourceClass.isNameOnlySuspicion()
        );
        components.put(
            "source_classification_structural_gate",
            boundaryClean ? "clean_data_path" : "not_clean"
        );
        components.put("short_cone_boundary_planner_decision", boundaryPlan == null ? "" : boundaryPlan.decision);
        components.put("short_cone_boundary_evidence", boundaryPlan == null ? Map.of() : boundaryPlan.toMap());
        components.put(
            "short_cone_pre_apply_admission",
            shortConePreApplyAdmission(sourceClass, boundaryPlan)
        );
        components.put("source_fanout", sourceNet == null ? 0 : sourceNet.getFanOut());
        components.put("logical_sink_count", recovered == null ? 0 : recovered.logicalPins.size());
        components.put("original_group_sink_count", partition == null ? 0 : partition.originalGroupPins.size());
        components.put("replica_group_sink_count", movedSinkCount);
        components.put("selected_replica_count", selectedReplicaCount);
        components.put("cone_cell_count", coneCellCount);
        components.put("cone_depth", cone == null ? 0 : cone.depth);
        components.put("expected_placement_target_count", expectedPlacementTargetCount);
        components.put("actual_placement_target_count", targets == null ? 0 : targets.size());
        components.put("root_placement_target_count", rootTargets.size());
        components.put("critical_sink_pin", partition == null ? "" : partition.criticalSinkPin);
        components.put(
            "replica_sink_clock_region",
            dominantClockRegion(
                partition == null ? List.of() : partition.replicaGroupPins,
                recovered == null ? Map.of() : recovered.sinkSiteEvidence
            )
        );
        if (!rootTargets.isEmpty()) {
            components.put("root_target_site", rootTargets.get(0).site);
            components.put("root_target_bel", rootTargets.get(0).bel);
            components.put("target_site", rootTargets.get(0).site);
            components.put("target_bel", rootTargets.get(0).bel);
            components.put("target_clock_region", targetClockRegion(design, rootTargets.get(0)));
        }
        components.put("placement_targets", placementTargetMaps(targets == null ? List.of() : targets));
        components.put("root_placement_targets", placementTargetMaps(rootTargets));
        putPlacementQualityEvidence(components, rootTargets, boundaryInputTimingCost, null);
        components.put("grouped_sink_proof_count", recovered == null ? 0 : recovered.groupedSinkProofs.size());
        components.put("unresolved_timing_estimate_count", 0);
        components.put("timing_model_evidence_scope", TimingEstimateModels.MODEL_SCOPE);
        components.put("timing_model_evidence_kind", "planner_evidence_only");
        components.put("not_signoff_truth", true);
        components.put("short_cone_topology_thresholds", shortConeTopologyThresholds(actionParams));
        components.put("short_cone_active_caps", shortConeActiveCaps(actionParams, maxConeCells, maxConeDepth));
        components.put("timing_estimate_params", timingEstimateParams(actionParams));
        components.put("short_cone_timing_estimate_thresholds", timingEstimateParams(actionParams));
        addPreTimingGeometryEvidence(
            components,
            actionParams,
            criticalSinkMoved,
            criticalSinkDistanceReduction
        );
        String rejectionReason = hardRejectionReason(
            partition,
            cone,
            targets,
            rootTargets,
            boundarySummary,
            sourceClass,
            criticalSinkMoved,
            criticalSinkDistanceReduction,
            actionParams,
            expectedPlacementTargetCount,
            pathImpactAdmission
        );
        String rejectionMessage = rejectionMessage(rejectionReason);
        putPlannerAdmissionEvidence(
            components,
            rejectionReason,
            softScoringFlags
        );
        components.put("short_cone_rejection_reason", rejectionReason);
        components.put("short_cone_rejection_message", rejectionMessage);
        components.put(
            "short_cone_planner_decision",
            rejectionReason.isEmpty()
                ? (
                    softScoringFlags.isEmpty()
                        ? "ranked_short_cone_clone_candidate"
                        : "model_eligible_short_cone_clone_candidate"
                )
                : rejectionReason
        );
        components.put(
            "pre_apply_admission_status",
            rejectionReason.isEmpty() ? "planned" : "rejected"
        );
        return new ShortConeCandidateScore(
            score,
            components,
            rejectionReason,
            rejectionMessage
        );
    }

    public static void addRwTimingEstimateEvidence(
        Design design,
        Cell sourceCell,
        Net sourceNet,
        ReplicationActionParams actionParams,
        String sourceDriverPin,
        String criticalSinkPin,
        RecoveredSinkSet recovered,
        ShortConeModel cone,
        SinkPartitionPlan partition,
        List<PlacementTarget> targets,
        ShortConeBoundaryPlan boundaryPlan,
        Map<String, Object> components,
        TimingEstimateService timingEstimateService,
        int timingCandidateRank
    ) {
        List<PlacementTarget> rootTargets = rootPlacementTargets(
            partition,
            targets,
            sourceCell == null ? "" : sourceCell.getName()
        );
        List<Map<String, Object>> boundaryEvidence = boundaryPlan == null
            ? List.of()
            : List.of(boundaryPlan.toMap());
        components.put("short_cone_rw_timing_root_placement_targets", placementTargetMaps(rootTargets));
        components.put("short_cone_rw_timing_cone_cell_count", cone == null ? 0 : cone.cellCount());
        components.put("short_cone_rw_timing_boundary_plan", boundaryPlan == null ? Map.of() : boundaryPlan.toMap());
        com.fpl26.rw.edit.lut.LutReplicationScoring.addRwTimingEstimateEvidence(
            design,
            sourceCell,
            sourceNet,
            actionParams,
            sourceDriverPin,
            criticalSinkPin,
            recovered,
            partition,
            rootTargets,
            boundaryEvidence,
            components,
            timingEstimateService,
            timingCandidateRank
        );
        components.put("output_side_timing_model_estimate_saved",
            components.containsKey("rw_timing_estimate"));
        components.put("critical_moved_sink_timing_estimate", criticalMovedSinkTimingEstimate(components));
        components.put("boundary_input_timing_cost", firstNonNull(
            components.get("rw_timing_boundary_added_ps"),
            components.get("boundary_input_timing_cost")
        ));
        putPlacementQualityEvidence(
            components,
            rootTargets,
            doubleValue(components.get("boundary_input_timing_cost")),
            numberOrNull(components.get("rw_timing_output_after_ps"))
        );
        components.put("unresolved_timing_estimate_count",
            components.getOrDefault("rw_timing_unresolved_count", 0));
        components.put("timing_model_evidence_scope", TimingEstimateModels.MODEL_SCOPE);
        components.put("timing_model_evidence_kind", "planner_evidence_only");
        components.put("not_signoff_truth", true);
        LoadReliefPathImpact.finalizeTimingProof(
            components,
            actionParams,
            "short_cone",
            "short_cone_planner_decision",
            "short_cone_no_path_impact_proof"
        );
        finalizeModelPositiveCapBumpCandidate(components, actionParams);
        addShortConeTimingAliases(components);
    }

    public static void addRwTimingEstimateSkippedForShortCone(
        ReplicationActionParams actionParams,
        Map<String, Object> components,
        int timingCandidateRank,
        String reason
    ) {
        addRwTimingEstimateSkipped(actionParams, components, timingCandidateRank, reason);
        if (components == null) {
            return;
        }
        components.put("output_side_timing_model_estimate_saved",
            components.containsKey("rw_timing_estimate"));
        components.put("critical_moved_sink_timing_estimate", criticalMovedSinkTimingEstimate(components));
        components.put("unresolved_timing_estimate_count",
            components.getOrDefault("rw_timing_unresolved_count", 0));
        components.put("timing_model_evidence_scope", TimingEstimateModels.MODEL_SCOPE);
        components.put("timing_model_evidence_kind", "planner_evidence_only");
        components.put("not_signoff_truth", true);
        LoadReliefPathImpact.finalizeTimingProof(
            components,
            actionParams,
            "short_cone",
            "short_cone_planner_decision",
            "short_cone_no_path_impact_proof"
        );
        finalizeModelPositiveCapBumpCandidate(components, actionParams);
        addShortConeTimingAliases(components);
    }

    public static void annotateModelPositiveCapBumpCandidate(
        Map<String, Object> components,
        ReplicationActionParams actionParams,
        Map<String, Object> capBumpEvidence
    ) {
        if (components == null) {
            return;
        }
        Map<String, Object> evidence = cleanEvidenceMap(capBumpEvidence);
        evidence.put("status", "pending_timing_model");
        evidence.put("requires_model_positive_timing", true);
        evidence.put("not_signoff_truth", true);
        components.put("short_cone_model_positive_cap_bump_candidate", true);
        components.put("short_cone_model_positive_cap_bump_status", "pending_timing_model");
        components.put("short_cone_model_positive_cap_bump_evidence", evidence);
        components.put(
            "short_cone_model_positive_cap_bump_min_benefit_ps",
            actionParams == null ? 0.0 : actionParams.shortConeModelPositiveCapBumpMinBenefitPs
        );
        List<String> flags = componentStringList(
            components,
            "short_cone_soft_scoring_flags"
        );
        if (!flags.contains("short_cone_model_positive_cap_bump_pending")) {
            flags.add("short_cone_model_positive_cap_bump_pending");
        }
        components.put("short_cone_soft_scoring_flags", flags);
        components.put("short_cone_soft_scoring_flag_count", flags.size());
        if (String.valueOf(components.getOrDefault("hard_rejection_reason", "")).isEmpty()) {
            ReplicationModels.putPlannerAdmissionEvidence(
                components,
                ReplicationModels.PlannerAdmissionTier.MODEL_ELIGIBLE,
                "",
                flags,
                "short_cone_model_positive_cap_bump_pending"
            );
            components.put(
                "short_cone_planner_decision",
                "model_eligible_short_cone_model_positive_cap_bump_candidate"
            );
            components.put("pre_apply_admission_status", "planned");
        }
    }

    private static void finalizeModelPositiveCapBumpCandidate(
        Map<String, Object> components,
        ReplicationActionParams actionParams
    ) {
        if (
            components == null
                || !Boolean.TRUE.equals(
                    components.get("short_cone_model_positive_cap_bump_candidate")
                )
        ) {
            return;
        }
        double minBenefitPs = actionParams == null
            ? 0.0
            : Math.max(0.0, actionParams.shortConeModelPositiveCapBumpMinBenefitPs);
        Double effectiveBenefitPs = numberOrNull(
            components.get("rw_timing_effective_benefit_ps")
        );
        boolean timingUsable = TimingEstimateModels.MODEL_STATUS_COMPLETE.equals(
            String.valueOf(components.getOrDefault("rw_timing_model_status", ""))
        ) || TimingEstimateModels.MODEL_STATUS_COMPLETE.equals(
            String.valueOf(components.getOrDefault("rw_timing_output_model_status", ""))
        );
        Map<String, Object> evidence = cleanEvidenceMap(
            mapComponent(components, "short_cone_model_positive_cap_bump_evidence")
        );
        evidence.put("rw_timing_model_status", components.getOrDefault("rw_timing_model_status", ""));
        evidence.put(
            "rw_timing_output_model_status",
            components.getOrDefault("rw_timing_output_model_status", "")
        );
        evidence.put("rw_timing_effective_benefit_ps", effectiveBenefitPs);
        evidence.put("min_benefit_ps", minBenefitPs);
        evidence.put("timing_usable", timingUsable);
        if (timingUsable && effectiveBenefitPs != null && effectiveBenefitPs >= minBenefitPs) {
            evidence.put("status", "model_positive");
            components.put("short_cone_model_positive_cap_bump_status", "model_positive");
            components.put("short_cone_model_positive_cap_bump_evidence", evidence);
            return;
        }
        String reason = "short_cone_model_positive_cap_bump_not_model_positive";
        evidence.put("status", "rejected");
        evidence.put("rejection_reason", reason);
        components.put("short_cone_model_positive_cap_bump_status", "rejected");
        components.put("short_cone_model_positive_cap_bump_evidence", evidence);
        components.put("short_cone_planner_decision", reason);
        components.put("short_cone_rejection_reason", reason);
        components.put("pre_apply_admission_status", "rejected");
        ReplicationModels.putPlannerAdmissionEvidence(
            components,
            ReplicationModels.PlannerAdmissionTier.HARD_REJECT,
            reason,
            List.of(),
            ""
        );
        components.put("rw_timing_pruned", true);
        components.put("rw_timing_pruning_reason", reason);
        components.put(
            "rw_timing_pruning_message",
            "Short-cone changed-cell cap bump requires complete or output-complete "
                + "model-positive pre-apply TimingModel evidence."
        );
        components.put("planner_budget_rejection_reason", reason);
        components.put(
            "rw_timing_pruning_evidence",
            Map.of(
                "reason",
                reason,
                "not_signoff_truth",
                true,
                "approximate_planner_evidence",
                true,
                "short_cone_model_positive_cap_bump_evidence",
                evidence
            )
        );
    }

    private static Object firstNonNull(Object first, Object second) {
        return first == null ? second : first;
    }

    private static Double numberOrNull(Object value) {
        return value instanceof Number number ? number.doubleValue() : null;
    }

    private static Map<String, Object> mapComponent(
        Map<String, Object> components,
        String key
    ) {
        Object value = components == null ? null : components.get(key);
        if (!(value instanceof Map<?, ?> source)) {
            return Map.of();
        }
        Map<String, Object> result = new LinkedHashMap<>();
        for (Map.Entry<?, ?> entry : source.entrySet()) {
            if (entry.getKey() != null) {
                result.put(String.valueOf(entry.getKey()), entry.getValue());
            }
        }
        return result;
    }

    private static Map<String, Object> cleanEvidenceMap(Map<String, Object> source) {
        Map<String, Object> result = new LinkedHashMap<>();
        if (source == null) {
            return result;
        }
        for (Map.Entry<String, Object> entry : source.entrySet()) {
            if (!"partition".equals(entry.getKey())) {
                result.put(entry.getKey(), entry.getValue());
            }
        }
        return result;
    }

    private static List<String> componentStringList(
        Map<String, Object> components,
        String key
    ) {
        List<String> values = new ArrayList<>();
        Object value = components == null ? null : components.get(key);
        if (value instanceof Iterable<?> iterable) {
            for (Object item : iterable) {
                if (item != null) {
                    String text = String.valueOf(item);
                    if (!text.isEmpty() && !values.contains(text)) {
                        values.add(text);
                    }
                }
            }
        }
        return values;
    }

    private static Map<String, Object> criticalMovedSinkTimingEstimate(
        Map<String, Object> components
    ) {
        Map<String, Object> evidence = new LinkedHashMap<>();
        evidence.put("critical_sink_pin", components == null ? "" : components.get("critical_sink_pin"));
        evidence.put(
            "critical_sink_moved_to_replica",
            components != null && Boolean.TRUE.equals(components.get("critical_sink_moved_to_replica"))
        );
        evidence.put(
            "rw_timing_critical_sink_improvement_ps",
            components == null ? null : components.get("rw_timing_critical_sink_improvement_ps")
        );
        evidence.put(
            "rw_timing_critical_sink_relative_improvement",
            components == null ? null : components.get("rw_timing_critical_sink_relative_improvement")
        );
        evidence.put("not_signoff_truth", true);
        evidence.put("model_scope", TimingEstimateModels.MODEL_SCOPE);
        return evidence;
    }

    private static List<PlacementTarget> rootPlacementTargets(
        SinkPartitionPlan partition,
        List<PlacementTarget> targets,
        String rootCellName
    ) {
        if (partition == null || targets == null || targets.isEmpty()) {
            return List.of();
        }
        List<PlacementTarget> roots = new ArrayList<>();
        for (int index = 0; index < partition.replicaGroupPinSets.size(); index++) {
            String replicaId = "replica_" + index;
            PlacementTarget root = null;
            for (PlacementTarget target : targets) {
                if (target == null || !replicaId.equals(target.replicaId)) {
                    continue;
                }
                if (!rootCellName.isEmpty() && rootCellName.equals(target.sourceCell)) {
                    root = target;
                    break;
                }
            }
            if (root == null) {
                for (PlacementTarget target : targets) {
                    if (target != null && replicaId.equals(target.replicaId)) {
                        root = target;
                        break;
                    }
                }
            }
            if (root != null) {
                roots.add(root);
            }
        }
        return roots;
    }

    private static double predictedOutputRouteReduction(
        SitePoint sourcePoint,
        List<SitePoint> targetPoints,
        SinkPartitionPlan partition,
        RecoveredSinkSet recovered
    ) {
        if (partition == null || recovered == null || targetPoints.isEmpty()) {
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
        if (partition == null || recovered == null) {
            return 0.0;
        }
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
        List<PlacementTarget> rootTargets,
        SinkPartitionPlan partition,
        RecoveredSinkSet recovered,
        double span
    ) {
        if (partition == null || recovered == null || rootTargets.isEmpty()) {
            return 0.0;
        }
        double quality = 0.0;
        int count = 0;
        for (int index = 0; index < rootTargets.size(); index++) {
            List<String> pins = index < partition.replicaGroupPinSets.size()
                ? partition.replicaGroupPinSets.get(index)
                : List.of();
            SitePoint targetPoint = SitePoint.fromTarget(design, rootTargets.get(index));
            double meanDistance = meanDistance(targetPoint, pins, recovered.sinkSiteEvidence);
            double geometryScore = 1.0 - bounded(meanDistance / Math.max(1.0, span));
            double belLocalScore = belLocalPlacementQualityScore(rootTargets.get(index));
            quality += bounded((0.88 * geometryScore) + (0.12 * belLocalScore));
            count++;
        }
        return count == 0 ? 0.0 : bounded(quality / (double) count);
    }

    private static BoundarySummary boundarySummary(ShortConeBoundaryPlan boundaryPlan) {
        BoundarySummary summary = new BoundarySummary();
        if (boundaryPlan == null) {
            return summary;
        }
        Map<String, Object> map = boundaryPlan.toMap();
        summary.boundaryInputCount = intValue(map.get("short_cone_boundary_input_count"));
        summary.unresolvedInputCount = intValue(map.get("unresolved_boundary_input_count"));
        summary.fixedInputCount = intValue(map.get("fixed_boundary_input_count"));
        summary.controlLikeInputCount = intValue(map.get("control_like_boundary_input_count"));
        summary.siteLocalOrUnroutedInputCount = intValue(
            map.get("site_local_or_unrouted_boundary_input_count")
        );
        summary.unsafeRepairInputCount = intValue(map.get("unsafe_repair_boundary_input_count"));
        summary.hardUnextendableInputCount = intValue(map.get("hard_unextendable_boundary_input_count"));
        summary.broadControlInputCount = intValue(map.get("broad_control_boundary_input_count"));
        Object boundaryEvidence = map.get("boundary_input_net_evidence");
        if (boundaryEvidence instanceof List<?> entries) {
            for (Object entry : entries) {
                if (entry instanceof Map<?, ?> entryMap) {
                    summary.totalRouteCost += doubleValue(entryMap.get("route_cost"));
                }
            }
        }
        return summary;
    }

    private static List<Map<String, Object>> boundaryProofs(ShortConeBoundaryPlan boundaryPlan) {
        List<Map<String, Object>> proofs = new ArrayList<>();
        if (boundaryPlan == null) {
            return proofs;
        }
        Map<String, Object> planMap = boundaryPlan.toMap();
        Object proofList = planMap.get("boundary_proofs");
        if (proofList instanceof List<?> entries) {
            for (Object entry : entries) {
                if (entry instanceof Map<?, ?> map) {
                    proofs.add(normalizeMap(map));
                }
            }
            return proofs;
        }
        Object boundaryEvidence = planMap.get("boundary_input_net_evidence");
        if (!(boundaryEvidence instanceof List<?> entries)) {
            return proofs;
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

    private static String hardRejectionReason(
        SinkPartitionPlan partition,
        ShortConeModel cone,
        List<PlacementTarget> targets,
        List<PlacementTarget> rootTargets,
        BoundarySummary boundarySummary,
        ShortConeSourceClassEvidence sourceClass,
        boolean criticalSinkMoved,
        double criticalSinkDistanceReduction,
        ReplicationActionParams actionParams,
        int expectedPlacementTargetCount,
        boolean pathImpactProof
    ) {
        if (sourceClass == null || !sourceClass.structurallyAdmissibleDataPath()) {
            return "short_cone_source_control_like";
        }
        if (cone == null || cone.evidenceError != null || cone.cellCount() <= 0) {
            return "short_cone_discovery_incomplete";
        }
        if (partition == null || partition.replicaGroupPins.isEmpty()) {
            return "short_cone_candidate_no_moved_sinks";
        }
        if (
            targets == null
                || targets.size() != expectedPlacementTargetCount
                || rootTargets.size() != partition.replicaGroupPinSets.size()
        ) {
            return "short_cone_no_legal_cone_placement";
        }
        if (boundarySummary.unresolvedInputCount > 0) {
            return "short_cone_boundary_unresolved";
        }
        if (boundarySummary.fixedInputCount > 0 || boundarySummary.hardUnextendableInputCount > 0) {
            return "short_cone_boundary_fixed_route";
        }
        if (boundarySummary.controlLikeInputCount > 0 || boundarySummary.broadControlInputCount > 0) {
            return "short_cone_source_control_like";
        }
        if (boundarySummary.siteLocalOrUnroutedInputCount > 0) {
            return "short_cone_boundary_unresolved";
        }
        if (boundarySummary.unsafeRepairInputCount > 0) {
            return "short_cone_boundary_unresolved";
        }
        if (!pathImpactProof) {
            return "short_cone_no_path_impact_proof";
        }
        return "";
    }

    private static String rejectionMessage(String rejectionReason) {
        return switch (rejectionReason) {
            case "short_cone_source_control_like" ->
                "Short-cone source or boundary classification is control-like rather than a data optimization candidate.";
            case "short_cone_boundary_unresolved" ->
                "Short-cone candidate boundary has unresolved or unsafe net evidence.";
            case "short_cone_boundary_fixed_route" ->
                "Short-cone candidate boundary includes fixed, hard, or unextendable routes.";
            case "short_cone_boundary_cost_unfavorable" ->
                "Short-cone boundary cost dominates the predicted output-side savings.";
            case "short_cone_internal_cost_dominates_output_savings" ->
                "Short-cone internal cone-copy cost dominates the predicted output-side savings.";
            case "short_cone_clone_count_no_marginal_benefit" ->
                "Short-cone candidate does not move enough timing-relevant sink load for the selected cone-copy count.";
            case "short_cone_no_path_impact_proof" ->
                "Short-cone candidate does not move the critical sink and has no explicit original-net load-relief proof.";
            case "short_cone_no_legal_cone_placement" ->
                "Short-cone candidate has no complete legal site/BEL placement target set.";
            case "short_cone_source_class_not_data" ->
                "Short-cone source classification is not a data optimization candidate.";
            case "short_cone_discovery_incomplete" ->
                "Short-cone discovery evidence is incomplete.";
            case "short_cone_candidate_no_moved_sinks" ->
                "Short-cone candidate partition does not move any logical sinks.";
            case "short_cone_placement_target_unavailable" ->
                "Short-cone candidate has no complete legal site/BEL placement target set.";
            case "short_cone_input_boundary_unresolved" ->
                "Short-cone candidate boundary has unresolved net evidence.";
            case "short_cone_input_boundary_unextendable" ->
                "Short-cone candidate boundary includes fixed or unextendable nets.";
            case "short_cone_input_boundary_control_like" ->
                "Short-cone candidate boundary includes control-like nets.";
            case "short_cone_input_boundary_site_local_or_unrouted" ->
                "Short-cone candidate boundary is site-local or unrouted and not proven safe.";
            case "short_cone_input_boundary_unsafe_for_repair" ->
                "Short-cone candidate boundary includes nets unsafe for targeted repair.";
            case "critical_sink_not_moved" ->
                "Short-cone candidate does not move the critical sink into a cone-copy group.";
            case "replica_not_closer_to_critical_sink" ->
                "Short-cone root placement is outside configured geometry slack for the moved critical sink.";
            default -> "";
        };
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
        boolean boundaryCostUnfavorable,
        boolean internalCostDominatesOutputSavings,
        boolean cloneCountHasNoMarginalBenefit,
        boolean borderlineGeometry,
        boolean loadReliefWithoutCriticalSinkMove
    ) {
        List<String> flags = new ArrayList<>();
        if (boundaryCostUnfavorable) {
            flags.add("short_cone_boundary_cost_unfavorable");
        }
        if (internalCostDominatesOutputSavings) {
            flags.add("short_cone_internal_cost_dominates_output_savings");
        }
        if (cloneCountHasNoMarginalBenefit) {
            flags.add("short_cone_clone_count_no_marginal_benefit");
        }
        if (borderlineGeometry) {
            flags.add("short_cone_borderline_geometry");
        }
        if (loadReliefWithoutCriticalSinkMove) {
            flags.add("short_cone_load_relief_without_critical_sink_move");
        }
        return flags;
    }

    private static List<String> legacySoftRejectionReasons(List<String> softScoringFlags) {
        List<String> reasons = new ArrayList<>();
        if (softScoringFlags == null || softScoringFlags.isEmpty()) {
            return reasons;
        }
        for (String flag : softScoringFlags) {
            if (flag == null || flag.isEmpty() || reasons.contains(flag)) {
                continue;
            }
            if ("short_cone_borderline_geometry".equals(flag)
                || "short_cone_load_relief_without_critical_sink_move".equals(flag)
                || LoadReliefPathImpact.FLAG_STRICT_GEOMETRIC_LOAD_RELIEF.equals(flag)) {
                if (!reasons.contains("short_cone_clone_count_no_marginal_benefit")) {
                    reasons.add("short_cone_clone_count_no_marginal_benefit");
                }
                continue;
            }
            if ("name_only_control_suspicion".equals(flag)) {
                reasons.add("name_only_control_suspicion");
                continue;
            }
            reasons.add(flag);
        }
        return reasons;
    }

    private static Map<String, Object> loadReliefEvidence(
        SinkPartitionPlan partition,
        boolean criticalSinkMoved,
        double outputFanoutReduction,
        double outputRouteReduction,
        int movedSinkCount,
        int replicaCount,
        ReplicationActionParams actionParams,
        boolean boundaryClean,
        String pathImpactProofKind
    ) {
        Map<String, Object> evidence = new LinkedHashMap<>();
        evidence.put("critical_sink_pin", partition == null ? "" : partition.criticalSinkPin);
        evidence.put("critical_sink_moved_to_replica", criticalSinkMoved);
        evidence.put(
            "critical_sink_remains_on_original_net",
            partition != null
                && partition.criticalSinkPin != null
                && partition.originalGroupPins.contains(partition.criticalSinkPin)
        );
        evidence.put("moved_sink_count", movedSinkCount);
        evidence.put(
            "original_sink_count",
            partition == null ? 0 : partition.originalGroupPins.size()
        );
        evidence.put("replica_count", replicaCount);
        evidence.put("output_fanout_reduction", roundedScore(outputFanoutReduction));
        evidence.put("output_route_span_reduction", roundedScore(outputRouteReduction));
        evidence.put("load_relief_path_impact_enabled", LoadReliefPathImpact.enabled(actionParams));
        evidence.put(
            "load_relief_requires_timing_model",
            LoadReliefPathImpact.requiresTimingModel(actionParams)
        );
        evidence.put(
            "load_relief_min_route_span_reduction",
            roundedScore(LoadReliefPathImpact.minRouteSpanReduction(actionParams))
        );
        evidence.put("load_relief_min_fanout_drop", LoadReliefPathImpact.minFanoutDrop(actionParams));
        evidence.put(
            "load_relief_min_moved_branch_outlier_score",
            roundedMetric(LoadReliefPathImpact.minMovedBranchOutlierScore(actionParams))
        );
        evidence.put("load_relief_route_span_reduction", roundedScore(outputRouteReduction));
        evidence.put("load_relief_fanout_drop", LoadReliefPathImpact.fanoutDrop(partition));
        evidence.put(
            "load_relief_moved_branch_outlier_score",
            roundedScore(LoadReliefPathImpact.movedBranchOutlierScore(partition))
        );
        evidence.put("load_relief_boundary_clean", boundaryClean);
        evidence.put("path_impact_proof_kind", pathImpactProofKind);
        evidence.put(
            "load_relief_path_impact",
            LoadReliefPathImpact.strictPreTimingEligible(
                actionParams,
                partition,
                criticalSinkMoved,
                outputRouteReduction,
                boundaryClean
            )
        );
        return evidence;
    }

    private static void addShortConeTimingAliases(Map<String, Object> components) {
        if (components == null) {
            return;
        }
        if (components.containsKey("rw_timing_estimate")) {
            components.put("short_cone_timing_estimate", components.get("rw_timing_estimate"));
        }
        components.put(
            "short_cone_timing_estimate_model_status",
            components.getOrDefault("rw_timing_model_status", "")
        );
        components.put(
            "short_cone_timing_estimate_thresholds",
            components.getOrDefault(
                "rw_timing_thresholds",
                components.getOrDefault("short_cone_timing_estimate_thresholds", Map.of())
            )
        );
        components.put(
            "short_cone_timing_estimate_pruned",
            Boolean.TRUE.equals(components.get("rw_timing_pruned"))
        );
        components.put(
            "short_cone_timing_pruning_incomplete_estimate_not_pruned",
            Boolean.TRUE.equals(components.get("rw_timing_pruning_incomplete_estimate_not_pruned"))
        );
        components.put(
            "short_cone_timing_rank_penalty_reason",
            components.getOrDefault("rw_timing_rank_penalty_reason", "")
        );
        components.put(
            "short_cone_timing_rank_penalty_score",
            components.getOrDefault("rw_timing_rank_penalty_score", 0.0)
        );
        if (Boolean.TRUE.equals(components.get("rw_timing_pruned"))) {
            String alias = shortConeTimingPruningReason(
                String.valueOf(components.getOrDefault("rw_timing_pruning_reason", ""))
            );
            components.put("short_cone_timing_pruning_reason", alias);
            components.put(
                "short_cone_timing_pruning_message",
                components.getOrDefault("rw_timing_pruning_message", "")
            );
            components.put(
                "short_cone_timing_pruning_evidence",
                components.getOrDefault("rw_timing_pruning_evidence", Map.of())
            );
            components.put("planner_budget_rejection_reason", alias);
        } else {
            components.putIfAbsent("short_cone_timing_pruning_reason", "");
            components.putIfAbsent("short_cone_timing_pruning_message", "");
            components.putIfAbsent("short_cone_timing_pruning_evidence", Map.of());
        }
    }

    public static String shortConeTimingPruningReason(String rwTimingReason) {
        return switch (rwTimingReason == null ? "" : rwTimingReason) {
            case "rw_timing_estimate_strongly_unfavorable" ->
                "short_cone_timing_estimate_strongly_unfavorable";
            case "rw_timing_estimate_boundary_cost_exceeds_output_savings" ->
                "short_cone_boundary_cost_unfavorable";
            case "rw_timing_estimate_no_marginal_replica_benefit" ->
                "short_cone_clone_count_no_marginal_benefit";
            default -> rwTimingReason == null ? "" : rwTimingReason;
        };
    }

    private static Map<String, Object> shortConePreApplyAdmission(
        ShortConeSourceClassEvidence sourceClass,
        ShortConeBoundaryPlan boundaryPlan
    ) {
        Map<String, Object> admission = new LinkedHashMap<>();
        admission.put("source_classification", sourceClass == null ? Map.of() : sourceClass.toMap());
        admission.put("boundary_admission", boundaryPlan == null ? Map.of() : boundaryPlan.toMap());
        admission.put("short_cone_boundary_evidence", boundaryPlan == null ? Map.of() : boundaryPlan.toMap());
        admission.put("short_cone_source_classification", sourceClass == null ? "" : sourceClass.classification);
        admission.put("short_cone_boundary_planner_decision", boundaryPlan == null ? "" : boundaryPlan.decision);
        admission.put(
            "status",
            boundaryPlan != null && boundaryPlan.isAdmitted()
                && sourceClass != null
                && sourceClass.structurallyAdmissibleDataPath()
                ? "proven"
                : "rejected"
        );
        admission.put("timing_model_evidence_kind", "planner_evidence_only");
        admission.put("not_signoff_truth", true);
        return admission;
    }

    private static Map<String, Object> shortConeTopologyThresholds(
        ReplicationActionParams actionParams
    ) {
        Map<String, Object> thresholds = new LinkedHashMap<>();
        thresholds.put(
            "short_cone_boundary_cost_dominance_multiplier",
            SHORT_CONE_BOUNDARY_COST_DOMINANCE_MULTIPLIER
        );
        thresholds.put(
            "short_cone_min_route_reduction_when_boundary_dominates",
            SHORT_CONE_MIN_ROUTE_REDUCTION_WHEN_BOUNDARY_DOMINATES
        );
        thresholds.put(
            "short_cone_internal_cost_dominance_multiplier",
            SHORT_CONE_INTERNAL_COST_DOMINANCE_MULTIPLIER
        );
        thresholds.put(
            "short_cone_min_output_benefit_for_internal_cost",
            SHORT_CONE_MIN_OUTPUT_BENEFIT_FOR_INTERNAL_COST
        );
        thresholds.put(
            "short_cone_min_marginal_benefit_per_replica",
            actionParams == null
                ? SHORT_CONE_MIN_MARGINAL_BENEFIT_PER_REPLICA
                : actionParams.shortConeMinMarginalBenefitPerReplica
        );
        thresholds.put(
            "short_cone_benefit_gate_mode",
            actionParams == null ? "timing_prune_only" : actionParams.shortConeBenefitGateMode
        );
        thresholds.put(
            "load_relief_path_impact_enabled",
            actionParams != null && actionParams.loadReliefPathImpactEnabled
        );
        thresholds.put(
            "load_relief_min_route_span_reduction",
            actionParams == null ? 0.02 : actionParams.loadReliefMinRouteSpanReduction
        );
        thresholds.put(
            "load_relief_min_fanout_drop",
            actionParams == null ? 1 : actionParams.loadReliefMinFanoutDrop
        );
        thresholds.put(
            "load_relief_min_moved_branch_outlier_score",
            actionParams == null ? 0.20 : actionParams.loadReliefMinMovedBranchOutlierScore
        );
        thresholds.put(
            "load_relief_requires_timing_model",
            actionParams == null || actionParams.loadReliefRequiresTimingModel
        );
        thresholds.put(
            "short_cone_model_positive_cap_bump_enabled",
            actionParams != null && actionParams.shortConeModelPositiveCapBumpEnabled
        );
        thresholds.put(
            "short_cone_model_positive_cap_bump_max_extra_replicas",
            actionParams == null ? 1 : actionParams.shortConeModelPositiveCapBumpMaxExtraReplicas
        );
        thresholds.put(
            "short_cone_model_positive_cap_bump_min_benefit_ps",
            actionParams == null ? 50.0 : actionParams.shortConeModelPositiveCapBumpMinBenefitPs
        );
        thresholds.put(
            "short_cone_model_positive_cap_bump_max_candidates",
            actionParams == null ? 1 : actionParams.shortConeModelPositiveCapBumpMaxCandidates
        );
        return thresholds;
    }

    private static Map<String, Object> shortConeActiveCaps(
        ReplicationActionParams actionParams,
        int maxConeCells,
        int maxConeDepth
    ) {
        Map<String, Object> caps = new LinkedHashMap<>();
        caps.put("max_candidate_objects", actionParams == null ? 0 : actionParams.maxCandidateObjects);
        caps.put("max_candidate_sinks", actionParams == null ? 0 : actionParams.maxCandidateSinks);
        caps.put("max_sink_groups", actionParams == null ? 0 : actionParams.maxSinkGroups);
        caps.put("max_replicas", actionParams == null ? 0 : actionParams.maxReplicas);
        caps.put("max_cone_cells", maxConeCells);
        caps.put("max_cone_depth", maxConeDepth);
        caps.put("max_changed_cells", actionParams == null ? 0 : actionParams.maxChangedCells);
        caps.put("max_changed_nets", actionParams == null ? 0 : actionParams.maxChangedNets);
        caps.put(
            "short_cone_model_positive_cap_bump_enabled",
            actionParams != null && actionParams.shortConeModelPositiveCapBumpEnabled
        );
        caps.put(
            "short_cone_model_positive_cap_bump_max_extra_replicas",
            actionParams == null ? 1 : actionParams.shortConeModelPositiveCapBumpMaxExtraReplicas
        );
        caps.put(
            "short_cone_model_positive_cap_bump_max_candidates",
            actionParams == null ? 1 : actionParams.shortConeModelPositiveCapBumpMaxCandidates
        );
        caps.put("placement_search_radius_tiles", actionParams == null ? 0 : actionParams.placementSearchRadiusTiles);
        caps.put("only_use_empty_sites", actionParams != null && actionParams.onlyUseEmptySites);
        return caps;
    }

    private static Map<String, Object> timingEstimateParams(
        ReplicationActionParams actionParams
    ) {
        Map<String, Object> params = new LinkedHashMap<>();
        params.put("timing_estimate_enabled", actionParams != null && actionParams.timingEstimateEnabled);
        params.put("timing_estimate_max_candidates", actionParams == null ? 0 : actionParams.timingEstimateMaxCandidates);
        params.put("timing_estimate_use_for_ranking", actionParams != null && actionParams.timingEstimateUseForRanking);
        params.put("timing_estimate_use_for_pruning", actionParams != null && actionParams.timingEstimateUseForPruning);
        params.put(
            "timing_estimate_strong_unfavorable_margin_ps",
            actionParams == null ? 0.0 : actionParams.timingEstimateStrongUnfavorableMarginPs
        );
        params.put(
            "timing_estimate_max_boundary_to_output_ratio",
            actionParams == null ? 0.0 : actionParams.timingEstimateMaxBoundaryToOutputRatio
        );
        params.put(
            "timing_estimate_geometry_slack_ratio",
            actionParams == null ? 0.0 : actionParams.timingEstimateGeometrySlackRatio
        );
        params.put(
            "timing_estimate_pruning_mode",
            actionParams == null ? "strong_only" : actionParams.timingEstimatePruningMode
        );
        params.put(
            "load_relief_path_impact_enabled",
            actionParams != null && actionParams.loadReliefPathImpactEnabled
        );
        params.put(
            "load_relief_min_route_span_reduction",
            actionParams == null ? 0.02 : actionParams.loadReliefMinRouteSpanReduction
        );
        params.put(
            "load_relief_min_fanout_drop",
            actionParams == null ? 1 : actionParams.loadReliefMinFanoutDrop
        );
        params.put(
            "load_relief_min_moved_branch_outlier_score",
            actionParams == null ? 0.20 : actionParams.loadReliefMinMovedBranchOutlierScore
        );
        params.put(
            "load_relief_requires_timing_model",
            actionParams == null || actionParams.loadReliefRequiresTimingModel
        );
        params.put(
            "short_cone_model_positive_cap_bump_enabled",
            actionParams != null && actionParams.shortConeModelPositiveCapBumpEnabled
        );
        params.put(
            "short_cone_model_positive_cap_bump_max_extra_replicas",
            actionParams == null ? 1 : actionParams.shortConeModelPositiveCapBumpMaxExtraReplicas
        );
        params.put(
            "short_cone_model_positive_cap_bump_min_benefit_ps",
            actionParams == null ? 50.0 : actionParams.shortConeModelPositiveCapBumpMinBenefitPs
        );
        params.put(
            "short_cone_model_positive_cap_bump_max_candidates",
            actionParams == null ? 1 : actionParams.shortConeModelPositiveCapBumpMaxCandidates
        );
        return params;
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
        private int boundaryInputCount = 0;
        private int unresolvedInputCount = 0;
        private int fixedInputCount = 0;
        private int controlLikeInputCount = 0;
        private int siteLocalOrUnroutedInputCount = 0;
        private int unsafeRepairInputCount = 0;
        private int hardUnextendableInputCount = 0;
        private int broadControlInputCount = 0;
        private double totalRouteCost = 0.0;
    }

    public static final class ShortConeCandidateScore {
        public final double score;
        public final Map<String, Object> components;
        public final String rejectionReason;
        public final String rejectionMessage;

        private ShortConeCandidateScore(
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
