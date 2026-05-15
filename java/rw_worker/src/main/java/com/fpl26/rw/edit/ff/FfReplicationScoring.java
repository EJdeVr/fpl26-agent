package com.fpl26.rw.edit.ff;

import com.fpl26.rw.edit.PlacementSearch.SiteCentroid;
import com.fpl26.rw.edit.PlacementSearch.SitePoint;
import com.fpl26.rw.edit.LoadReliefPathImpact;
import com.fpl26.rw.edit.ReplicationModels;
import com.fpl26.rw.edit.ReplicationModels.PlacementTarget;
import com.fpl26.rw.edit.ReplicationModels.RecoveredSinkSet;
import com.fpl26.rw.edit.ReplicationModels.ReplicationActionParams;
import com.fpl26.rw.edit.ReplicationModels.SinkGroup;
import com.fpl26.rw.edit.ReplicationModels.SinkSiteEvidence;
import com.fpl26.rw.edit.SinkPartitioning.SinkPartitionPlan;
import com.fpl26.rw.edit.TimingEstimateModels;
import com.fpl26.rw.edit.TimingEstimateModels.BoundaryInputDelayEstimate;
import com.fpl26.rw.edit.TimingEstimateModels.DriverSplitSinkTimingEstimate;
import com.fpl26.rw.edit.TimingEstimateModels.DriverSplitTimingEstimate;
import com.fpl26.rw.edit.TimingEstimateModels.DriverSplitTimingRequest;
import com.fpl26.rw.edit.TimingEstimatePruning;
import com.fpl26.rw.edit.TimingEstimateService;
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
        boolean loadReliefPreTimingEligible = LoadReliefPathImpact.strictPreTimingEligible(
            actionParams,
            partition,
            criticalSinkMoved,
            routeReduction,
            boundaryClean
        );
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
                partition,
                criticalSinkMoved,
                routeReduction,
                movedSinkFraction,
                targets.size(),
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
            routeReduction,
            boundaryClean,
            pathImpactProofKind,
            null
        );
        if (LoadReliefPathImpact.KIND_LOAD_RELIEF_PENDING_TIMING_MODEL.equals(pathImpactProofKind)) {
            addSoftScoringFlag(components, "load_relief_pending_timing_model");
        }
        if (!criticalSinkMoved && loadReliefPreTimingEligible) {
            addSoftScoringFlag(
                components,
                LoadReliefPathImpact.FLAG_STRICT_GEOMETRIC_LOAD_RELIEF
            );
        }
        if (
            Boolean.TRUE.equals(
                components.get("source_classification_name_only_suspicion")
            )
                && Boolean.TRUE.equals(
                    components.get("source_classification_structural_data_sink_proof")
                )
                && boundaryClean
        ) {
            components.put("source_classification_structural_gate", "clean_data_path");
            addSoftScoringFlag(components, "name_only_control_suspicion");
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

    public static void addRwTimingEstimateEvidence(
        Design design,
        Cell sourceCell,
        Net sourceNet,
        ReplicationActionParams actionParams,
        String sourceDriverPin,
        String criticalSinkPin,
        RecoveredSinkSet recovered,
        SinkPartitionPlan partition,
        List<PlacementTarget> targets,
        Map<String, Object> components,
        TimingEstimateService timingEstimateService,
        int timingCandidateRank
    ) {
        if (
            actionParams == null
                || !actionParams.timingEstimateEnabled
                || components == null
                || components.containsKey("rw_timing_model_status")
        ) {
            return;
        }
        components.put("rw_timing_thresholds", timingThresholds(actionParams));
        components.put("rw_timing_candidate_rank", timingCandidateRank);
        components.put("rw_timing_used_for_ranking", actionParams.timingEstimateUseForRanking);
        components.put("rw_timing_used_for_pruning", false);
        if (timingEstimateService == null) {
            addRwTimingEstimateUnavailable(
                actionParams,
                components,
                TimingEstimateModels.MODEL_STATUS_INCOMPLETE,
                "timing_estimate_not_run"
            );
            return;
        }
        try {
            DriverSplitTimingRequest request = new DriverSplitTimingRequest(
                sourceCell,
                timingSourceDriverPin(sourceCell, sourceDriverPin),
                sourceNet,
                partition == null ? List.of() : partition.originalSinkPins,
                movedSinkGroups(partition),
                targets,
                boundaryInputEvidence(components),
                criticalSinkPin
            );
            DriverSplitTimingEstimate estimate =
                timingEstimateService.estimateDriverSplit(design, request);
            addRwTimingEstimateMetrics(components, estimate, actionParams);
            putPlacementQualityEvidence(
                components,
                targets,
                numericComponent(components, "average_boundary_route_cost_per_replica"),
                numberOrNull(components.get("rw_timing_output_after_ps"))
            );
        } catch (RuntimeException exc) {
            addRwTimingEstimateUnavailable(
                actionParams,
                components,
                TimingEstimateModels.MODEL_STATUS_UNAVAILABLE,
                "timing_estimate_exception: " + exc.getMessage()
            );
        }
    }

    public static void addRwTimingEstimateSkipped(
        ReplicationActionParams actionParams,
        Map<String, Object> components,
        int timingCandidateRank,
        String reason
    ) {
        if (
            actionParams == null
                || !actionParams.timingEstimateEnabled
                || components == null
                || components.containsKey("rw_timing_model_status")
        ) {
            return;
        }
        components.put("rw_timing_thresholds", timingThresholds(actionParams));
        components.put("rw_timing_candidate_rank", timingCandidateRank);
        components.put("rw_timing_used_for_ranking", false);
        components.put("rw_timing_used_for_pruning", false);
        addRwTimingEstimateUnavailable(
            actionParams,
            components,
            TimingEstimateModels.MODEL_STATUS_INCOMPLETE,
            reason
        );
    }

    private static void addRwTimingEstimateMetrics(
        Map<String, Object> components,
        DriverSplitTimingEstimate estimate,
        ReplicationActionParams actionParams
    ) {
        Double outputBeforePs = maxOriginalDelay(estimate.sinkEstimates);
        Double outputAfterPs = maxCandidateDelay(estimate.sinkEstimates);
        Double outputImprovementPs = outputBeforePs == null || outputAfterPs == null
            ? null
            : roundedSignedMetric(outputBeforePs - outputAfterPs);
        Double outputRelativeImprovement =
            outputBeforePs == null || outputAfterPs == null || outputBeforePs <= 0.0
                ? null
                : roundedSignedMetric((outputBeforePs - outputAfterPs) / outputBeforePs);
        Double boundaryAddedPs = estimate.boundaryInputEvidence.totalEstimatedDelayPs;
        Double boundaryToOutputRatio =
            boundaryAddedPs == null || outputImprovementPs == null || outputImprovementPs <= 0.0
                ? null
                : roundedMetric(boundaryAddedPs / outputImprovementPs);
        Double criticalSinkImprovementPs = criticalSinkImprovementPs(estimate.sinkEstimates);
        Double criticalSinkRelativeImprovement =
            criticalSinkRelativeImprovement(estimate.sinkEstimates);
        List<Map<String, Object>> marginalReplicaBenefits = marginalReplicaBenefits(estimate);
        Double marginalReplicaBenefitPs = maxMarginalReplicaBenefitPs(marginalReplicaBenefits);
        Double marginalReplicaOrderingSignal =
            marginalReplicaOrderingSignal(marginalReplicaBenefits);
        Double effectiveTimingBenefitPs = effectiveTimingBenefitPs(
            outputImprovementPs,
            criticalSinkImprovementPs,
            marginalReplicaBenefitPs
        );
        Double boundaryToEffectiveBenefitRatio =
            positiveRatio(boundaryAddedPs, effectiveTimingBenefitPs);
        int unresolvedCount = unresolvedTimingCount(estimate);
        Double orderingScore = timingCandidateOrderingScore(
            estimate.modelStatus,
            outputRelativeImprovement,
            effectiveTimingBenefitPs,
            boundaryAddedPs,
            boundaryToEffectiveBenefitRatio,
            criticalSinkRelativeImprovement,
            marginalReplicaOrderingSignal,
            unresolvedCount,
            actionParams
        );
        components.put("rw_timing_estimate", estimate.toMap());
        addRwTimingDesignStateEvidence(components, estimate.baselineStatus);
        components.put("rw_timing_model_status", estimate.modelStatus);
        components.put("rw_timing_output_model_status", estimate.outputModelStatus);
        components.put("rw_timing_boundary_model_status", estimate.boundaryModelStatus);
        components.put("rw_timing_baseline_status", estimate.baselineStatus);
        components.put("rw_timing_confidence", estimate.timingConfidence);
        components.put(
            "rw_timing_calc_failure_samples",
            estimate.timingCalculationFailureSamples.stream()
                .map(TimingEstimateModels.TimingCalculationFailureSample::toMap)
                .toList()
        );
        components.put("rw_timing_output_before_ps", outputBeforePs);
        components.put("rw_timing_output_after_ps", outputAfterPs);
        components.put("rw_timing_output_improvement_ps", outputImprovementPs);
        components.put("rw_timing_output_relative_improvement", outputRelativeImprovement);
        components.put("rw_timing_critical_sink_improvement_ps", criticalSinkImprovementPs);
        components.put(
            "rw_timing_critical_sink_relative_improvement",
            criticalSinkRelativeImprovement
        );
        components.put("rw_timing_boundary_added_ps", boundaryAddedPs);
        components.put("rw_timing_boundary_to_output_ratio", boundaryToOutputRatio);
        components.put("rw_timing_marginal_replica_benefits", marginalReplicaBenefits);
        components.put("rw_timing_marginal_replica_benefit_ps", marginalReplicaBenefitPs);
        components.put("rw_timing_effective_benefit_ps", effectiveTimingBenefitPs);
        components.put(
            "rw_timing_boundary_to_effective_benefit_ratio",
            boundaryToEffectiveBenefitRatio
        );
        components.put("rw_timing_candidate_ordering_score", orderingScore);
        components.put(
            "rw_timing_candidate_ordering_score_components",
            timingOrderingScoreComponents(
                estimate.modelStatus,
                outputRelativeImprovement,
                outputImprovementPs,
                effectiveTimingBenefitPs,
                boundaryAddedPs,
                boundaryToOutputRatio,
                boundaryToEffectiveBenefitRatio,
                criticalSinkRelativeImprovement,
                marginalReplicaOrderingSignal,
                unresolvedCount,
                orderingScore,
                actionParams
            )
        );
        components.put("rw_timing_unresolved_count", unresolvedCount);
        TimingEstimatePruning.addDecision(actionParams, components);
        LoadReliefPathImpact.finalizeTimingProof(
            components,
            actionParams,
            "ff",
            "ff_driver_planner_decision",
            "ff_no_path_impact_proof"
        );
    }

    private static void addRwTimingEstimateUnavailable(
        ReplicationActionParams actionParams,
        Map<String, Object> components,
        String modelStatus,
        String reason
    ) {
        Map<String, Object> estimate = new LinkedHashMap<>();
        estimate.put("estimate_method", TimingEstimateModels.ESTIMATE_METHOD);
        estimate.put("model_scope", TimingEstimateModels.MODEL_SCOPE);
        estimate.put("not_signoff_truth", true);
        estimate.put("design_state", TimingEstimateModels.DESIGN_STATE_PRE_APPLY_PLANNING);
        estimate.put("not_post_route_signoff", true);
        estimate.put("baseline_status", TimingEstimateModels.BASELINE_STATUS_NOT_RUN);
        estimate.put("model_status", modelStatus);
        estimate.put("model_status_reason", reason == null ? "" : reason);
        estimate.put("output_model_status", TimingEstimateModels.MODEL_STATUS_INCOMPLETE);
        estimate.put("boundary_model_status", TimingEstimateModels.MODEL_STATUS_UNAVAILABLE);
        estimate.put("timing_confidence", "unavailable");
        components.put("rw_timing_estimate", estimate);
        addRwTimingDesignStateEvidence(
            components,
            TimingEstimateModels.BASELINE_STATUS_NOT_RUN
        );
        components.put("rw_timing_model_status", modelStatus);
        components.put("rw_timing_output_model_status", TimingEstimateModels.MODEL_STATUS_INCOMPLETE);
        components.put("rw_timing_boundary_model_status", TimingEstimateModels.MODEL_STATUS_UNAVAILABLE);
        components.put("rw_timing_baseline_status", TimingEstimateModels.BASELINE_STATUS_NOT_RUN);
        components.put("rw_timing_confidence", "unavailable");
        components.put("rw_timing_calc_failure_samples", List.of());
        components.put("rw_timing_output_before_ps", null);
        components.put("rw_timing_output_after_ps", null);
        components.put("rw_timing_output_improvement_ps", null);
        components.put("rw_timing_output_relative_improvement", null);
        components.put("rw_timing_critical_sink_improvement_ps", null);
        components.put("rw_timing_critical_sink_relative_improvement", null);
        components.put("rw_timing_boundary_added_ps", null);
        components.put("rw_timing_boundary_to_output_ratio", null);
        components.put("rw_timing_marginal_replica_benefits", List.of());
        components.put("rw_timing_marginal_replica_benefit_ps", null);
        components.put("rw_timing_effective_benefit_ps", null);
        components.put("rw_timing_boundary_to_effective_benefit_ratio", null);
        components.put("rw_timing_candidate_ordering_score", null);
        components.put("rw_timing_candidate_ordering_score_components", Map.of());
        components.put("rw_timing_unresolved_count", 0);
        components.put("rw_timing_pruned", false);
        components.put("rw_timing_pruning_reason", "");
        components.put("rw_timing_pruning_message", "");
        components.put("rw_timing_pruning_evidence", Map.of());
        components.put("rw_timing_pruning_incomplete_estimate_not_pruned", true);
        components.put(
            "rw_timing_pruning_mode",
            actionParams == null ? "strong_only" : actionParams.timingEstimatePruningMode
        );
        components.put("rw_timing_rank_penalty_reason", "");
        components.put("rw_timing_rank_penalty_score", 0.0);
        components.put("rw_timing_rank_penalty_applied", false);
        components.put("rw_timing_rank_penalty_message", "");
        LoadReliefPathImpact.finalizeTimingProof(
            components,
            actionParams,
            "ff",
            "ff_driver_planner_decision",
            "ff_no_path_impact_proof"
        );
    }

    private static void addRwTimingDesignStateEvidence(
        Map<String, Object> components,
        String baselineStatus
    ) {
        components.put(
            "rw_timing_design_state",
            TimingEstimateModels.DESIGN_STATE_PRE_APPLY_PLANNING
        );
        components.put("rw_timing_not_post_route_signoff", true);
        components.put(
            "rw_timing_baseline_status",
            baselineStatus == null || baselineStatus.isEmpty()
                ? TimingEstimateModels.BASELINE_STATUS_NOT_RUN
                : baselineStatus
        );
    }

    public static String controlledFfPhysicalBenefitRejectionReason(
        FfCandidateScore score
    ) {
        if (score == null || score.components == null) {
            return null;
        }
        Map<String, Object> components = score.components;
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
            String pathImpactKind = String.valueOf(
                components.getOrDefault("path_impact_proof_kind", "")
            );
            if (LoadReliefPathImpact.KIND_MISSING.equals(pathImpactKind)
                || pathImpactKind.isEmpty()) {
                markHardPhysicalReject(
                    components,
                    "ff_no_path_impact_proof",
                    "critical_sink_not_moved_for_large_fanout"
                );
                return "ff_no_path_impact_proof";
            }
            markPhysicalBenefitSoftFlag(
                components,
                "large_fanout_load_relief_without_critical_sink_move",
                "critical_sink_not_moved_for_large_fanout"
            );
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
        SinkPartitionPlan partition,
        boolean criticalSinkMoved,
        double routeReduction,
        double movedSinkFraction,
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
        evidence.put(
            "moved_sink_count",
            partition == null ? 0 : partition.replicaGroupPins.size()
        );
        evidence.put(
            "original_sink_count",
            partition == null ? 0 : partition.originalGroupPins.size()
        );
        evidence.put("replica_count", replicaCount);
        evidence.put("route_span_reduction", roundedScore(routeReduction));
        evidence.put("moved_sink_fraction", roundedScore(movedSinkFraction));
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
        evidence.put("load_relief_route_span_reduction", roundedScore(routeReduction));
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
                routeReduction,
                boundaryClean
            )
        );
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
        if (reason.startsWith("rw_timing_estimate_")) {
            return reason;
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
        thresholds.put("timing_estimate_max_candidates", actionParams.timingEstimateMaxCandidates);
        thresholds.put("timing_estimate_use_for_ranking", actionParams.timingEstimateUseForRanking);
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

    private static List<SinkGroup> movedSinkGroups(SinkPartitionPlan partition) {
        if (partition == null) {
            return List.of();
        }
        List<SinkGroup> groups = new ArrayList<>();
        for (int index = 0; index < partition.replicaGroupPinSets.size(); index++) {
            groups.add(new SinkGroup(
                "replica_" + index,
                partition.replicaGroupPinSets.get(index)
            ));
        }
        return groups;
    }

    private static List<Map<String, Object>> boundaryInputEvidence(
        Map<String, Object> components
    ) {
        Object value = components.get("boundary_pin_evidence");
        if (!(value instanceof List<?> list)) {
            return List.of();
        }
        List<Map<String, Object>> evidence = new ArrayList<>();
        for (Object item : list) {
            if (item instanceof Map<?, ?> map) {
                Map<String, Object> normalized = new LinkedHashMap<>();
                for (Map.Entry<?, ?> entry : map.entrySet()) {
                    normalized.put(String.valueOf(entry.getKey()), entry.getValue());
                }
                evidence.add(normalized);
            }
        }
        return evidence;
    }

    private static String timingSourceDriverPin(Cell sourceCell, String sourceDriverPin) {
        if (sourceDriverPin != null && !sourceDriverPin.isEmpty()) {
            return sourceDriverPin;
        }
        return sourceCell == null || sourceCell.getName() == null
            ? "Q"
            : sourceCell.getName() + "/Q";
    }

    private static Double maxOriginalDelay(List<DriverSplitSinkTimingEstimate> estimates) {
        Double maxDelay = null;
        for (DriverSplitSinkTimingEstimate estimate : estimates) {
            if (estimate.originalDelayPs == null) {
                continue;
            }
            maxDelay = maxDelay == null
                ? estimate.originalDelayPs
                : Math.max(maxDelay, estimate.originalDelayPs);
        }
        return maxDelay == null ? null : roundedMetric(maxDelay);
    }

    private static Double maxCandidateDelay(List<DriverSplitSinkTimingEstimate> estimates) {
        Double maxDelay = null;
        for (DriverSplitSinkTimingEstimate estimate : estimates) {
            if (estimate.candidateDelayPs == null) {
                continue;
            }
            maxDelay = maxDelay == null
                ? estimate.candidateDelayPs
                : Math.max(maxDelay, estimate.candidateDelayPs);
        }
        return maxDelay == null ? null : roundedMetric(maxDelay);
    }

    private static int unresolvedTimingCount(DriverSplitTimingEstimate estimate) {
        return Math.max(0,
            estimate.unresolvedSourceNetCount
                + estimate.unresolvedOriginalPinCount
                + estimate.unresolvedCandidatePinCount
                + estimate.unresolvedBoundaryNetCount
                + estimate.timingCalculationFailureCount
                + estimate.duplicateMovedSinkCount
        );
    }

    private static Double criticalSinkImprovementPs(
        List<DriverSplitSinkTimingEstimate> estimates
    ) {
        for (DriverSplitSinkTimingEstimate estimate : estimates) {
            if (
                estimate.criticalSink
                    && estimate.originalDelayPs != null
                    && estimate.candidateDelayPs != null
            ) {
                return roundedSignedMetric(estimate.originalDelayPs - estimate.candidateDelayPs);
            }
        }
        return null;
    }

    private static Double criticalSinkRelativeImprovement(
        List<DriverSplitSinkTimingEstimate> estimates
    ) {
        for (DriverSplitSinkTimingEstimate estimate : estimates) {
            if (
                estimate.criticalSink
                    && estimate.originalDelayPs != null
                    && estimate.candidateDelayPs != null
                    && estimate.originalDelayPs > 0.0
            ) {
                return roundedSignedMetric(
                    (estimate.originalDelayPs - estimate.candidateDelayPs)
                        / estimate.originalDelayPs
                );
            }
        }
        return null;
    }

    private static List<Map<String, Object>> marginalReplicaBenefits(
        DriverSplitTimingEstimate estimate
    ) {
        Map<String, ReplicaTimingAccumulator> byReplica = new LinkedHashMap<>();
        for (DriverSplitSinkTimingEstimate sinkEstimate : estimate.sinkEstimates) {
            if (sinkEstimate.replicaId.isEmpty()) {
                continue;
            }
            byReplica.computeIfAbsent(
                sinkEstimate.replicaId,
                ignored -> new ReplicaTimingAccumulator(
                    sinkEstimate.replicaId,
                    sinkEstimate.groupId
                )
            ).addSink(sinkEstimate);
        }
        for (BoundaryInputDelayEstimate boundaryEstimate
            : estimate.boundaryInputEvidence.delayEstimates) {
            if (boundaryEstimate.replicaId.isEmpty()) {
                continue;
            }
            byReplica.computeIfAbsent(
                boundaryEstimate.replicaId,
                ignored -> new ReplicaTimingAccumulator(
                    boundaryEstimate.replicaId,
                    boundaryEstimate.replicaId
                )
            ).addBoundary(boundaryEstimate);
        }
        List<Map<String, Object>> benefits = new ArrayList<>();
        for (ReplicaTimingAccumulator accumulator : byReplica.values()) {
            benefits.add(accumulator.toMap());
        }
        return benefits;
    }

    private static Double marginalReplicaOrderingSignal(
        List<Map<String, Object>> marginalReplicaBenefits
    ) {
        double total = 0.0;
        int count = 0;
        for (Map<String, Object> benefit : marginalReplicaBenefits) {
            Double contribution = numberOrNull(benefit.get("ordering_score_contribution"));
            if (contribution == null) {
                continue;
            }
            total += contribution;
            count++;
        }
        return count == 0 ? null : roundedSignedMetric(total / (double) count);
    }

    private static Double maxMarginalReplicaBenefitPs(
        List<Map<String, Object>> marginalReplicaBenefits
    ) {
        Double best = null;
        for (Map<String, Object> benefit : marginalReplicaBenefits) {
            Double improvement = numberOrNull(benefit.get("output_improvement_ps"));
            if (improvement == null) {
                continue;
            }
            best = best == null ? improvement : Math.max(best, improvement);
        }
        return best == null ? null : roundedSignedMetric(best);
    }

    private static Double effectiveTimingBenefitPs(
        Double outputImprovementPs,
        Double criticalSinkImprovementPs,
        Double marginalReplicaBenefitPs
    ) {
        Double effective = null;
        for (Double value : new Double[] {
            outputImprovementPs,
            criticalSinkImprovementPs,
            marginalReplicaBenefitPs
        }) {
            if (value == null) {
                continue;
            }
            effective = effective == null ? value : Math.max(effective, value);
        }
        return effective == null ? null : roundedSignedMetric(effective);
    }

    private static Double positiveRatio(Double numerator, Double denominator) {
        if (numerator == null || denominator == null || denominator <= 0.0) {
            return null;
        }
        return roundedMetric(numerator / denominator);
    }

    private static Double timingCandidateOrderingScore(
        String modelStatus,
        Double outputRelativeImprovement,
        Double effectiveTimingBenefitPs,
        Double boundaryAddedPs,
        Double boundaryToEffectiveBenefitRatio,
        Double criticalSinkRelativeImprovement,
        Double marginalReplicaOrderingSignal,
        int unresolvedCount,
        ReplicationActionParams actionParams
    ) {
        double total = 0.0;
        int terms = 0;
        if (outputRelativeImprovement != null) {
            total += outputRelativeImprovement;
            terms++;
        }
        if (criticalSinkRelativeImprovement != null) {
            total += criticalSinkRelativeImprovement;
            terms++;
        }
        if (marginalReplicaOrderingSignal != null) {
            total += marginalReplicaOrderingSignal;
            terms++;
        }
        Double boundaryPressure = boundaryPressure(
            effectiveTimingBenefitPs,
            boundaryAddedPs,
            boundaryToEffectiveBenefitRatio,
            actionParams
        );
        if (boundaryPressure != null) {
            total -= boundaryPressure;
            terms++;
        }
        if (terms == 0) {
            return null;
        }
        double score = total / (double) terms;
        if (!TimingEstimateModels.MODEL_STATUS_COMPLETE.equals(modelStatus)) {
            score -= Math.min(1.0, Math.max(0, unresolvedCount) / 16.0);
        }
        return roundedSignedMetric(score);
    }

    private static Map<String, Object> timingOrderingScoreComponents(
        String modelStatus,
        Double outputRelativeImprovement,
        Double outputImprovementPs,
        Double effectiveTimingBenefitPs,
        Double boundaryAddedPs,
        Double boundaryToOutputRatio,
        Double boundaryToEffectiveBenefitRatio,
        Double criticalSinkRelativeImprovement,
        Double marginalReplicaOrderingSignal,
        int unresolvedCount,
        Double orderingScore,
        ReplicationActionParams actionParams
    ) {
        Map<String, Object> components = new LinkedHashMap<>();
        components.put("model_status", modelStatus);
        components.put("output_relative_improvement", outputRelativeImprovement);
        components.put("critical_sink_relative_improvement", criticalSinkRelativeImprovement);
        components.put("marginal_replica_ordering_signal", marginalReplicaOrderingSignal);
        components.put("boundary_added_ps", boundaryAddedPs);
        components.put("boundary_to_output_ratio", boundaryToOutputRatio);
        components.put("effective_timing_benefit_ps", effectiveTimingBenefitPs);
        components.put(
            "boundary_to_effective_benefit_ratio",
            boundaryToEffectiveBenefitRatio
        );
        components.put(
            "boundary_pressure",
            boundaryPressure(
                effectiveTimingBenefitPs,
                boundaryAddedPs,
                boundaryToEffectiveBenefitRatio,
                actionParams
            )
        );
        components.put("unresolved_count", unresolvedCount);
        components.put("ordering_score", orderingScore);
        components.put("not_signoff_truth", true);
        return components;
    }

    private static Double boundaryPressure(
        Double effectiveTimingBenefitPs,
        Double boundaryAddedPs,
        Double boundaryToEffectiveBenefitRatio,
        ReplicationActionParams actionParams
    ) {
        double maxRatio = actionParams == null
            ? 1.0
            : Math.max(0.001, actionParams.timingEstimateMaxBoundaryToOutputRatio);
        if (boundaryToEffectiveBenefitRatio != null) {
            return roundedSignedMetric(boundaryToEffectiveBenefitRatio / maxRatio);
        }
        if (boundaryAddedPs == null || boundaryAddedPs <= 0.0) {
            return null;
        }
        if (effectiveTimingBenefitPs != null && effectiveTimingBenefitPs > 0.0) {
            return roundedSignedMetric((boundaryAddedPs / effectiveTimingBenefitPs) / maxRatio);
        }
        double unfavorableMargin = actionParams == null
            ? 150.0
            : Math.max(1.0, actionParams.timingEstimateStrongUnfavorableMarginPs);
        return roundedSignedMetric(1.0 + (boundaryAddedPs / unfavorableMargin));
    }

    private static Double numberOrNull(Object value) {
        return value instanceof Number number ? number.doubleValue() : null;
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

    private static final class ReplicaTimingAccumulator {
        private final String replicaId;
        private final String groupId;
        private int movedSinkCount = 0;
        private int resolvedMovedSinkCount = 0;
        private int unresolvedMovedSinkCount = 0;
        private boolean criticalSink = false;
        private Double outputBeforePs = null;
        private Double outputAfterPs = null;
        private int boundaryInputEstimateCount = 0;
        private int unresolvedBoundaryInputCount = 0;
        private int resolvedBoundaryInputCount = 0;
        private double boundaryDelaySumPs = 0.0;

        private ReplicaTimingAccumulator(String replicaId, String groupId) {
            this.replicaId = replicaId;
            this.groupId = groupId;
        }

        private void addSink(DriverSplitSinkTimingEstimate estimate) {
            movedSinkCount++;
            if (estimate.criticalSink) {
                criticalSink = true;
            }
            if (estimate.originalDelayPs == null || estimate.candidateDelayPs == null) {
                unresolvedMovedSinkCount++;
            } else {
                resolvedMovedSinkCount++;
            }
            if (estimate.originalDelayPs != null) {
                outputBeforePs = outputBeforePs == null
                    ? estimate.originalDelayPs
                    : Math.max(outputBeforePs, estimate.originalDelayPs);
            }
            if (estimate.candidateDelayPs != null) {
                outputAfterPs = outputAfterPs == null
                    ? estimate.candidateDelayPs
                    : Math.max(outputAfterPs, estimate.candidateDelayPs);
            }
        }

        private void addBoundary(BoundaryInputDelayEstimate estimate) {
            boundaryInputEstimateCount++;
            if (estimate.estimatedDelayPs == null) {
                unresolvedBoundaryInputCount++;
                return;
            }
            resolvedBoundaryInputCount++;
            boundaryDelaySumPs += estimate.estimatedDelayPs;
        }

        private Map<String, Object> toMap() {
            Double before = outputBeforePs == null ? null : roundedMetric(outputBeforePs);
            Double after = outputAfterPs == null ? null : roundedMetric(outputAfterPs);
            Double improvement = before == null || after == null
                ? null
                : roundedSignedMetric(before - after);
            Double relative = before == null || after == null || before <= 0.0
                ? null
                : roundedSignedMetric((before - after) / before);
            Double boundaryDelay = resolvedBoundaryInputCount == 0
                ? null
                : roundedMetric(boundaryDelaySumPs);
            Double ratio = boundaryDelay == null || improvement == null || improvement <= 0.0
                ? null
                : roundedMetric(boundaryDelay / improvement);
            Double contribution = relative == null
                ? null
                : roundedSignedMetric(relative - (ratio == null ? 0.0 : ratio));
            Map<String, Object> result = new LinkedHashMap<>();
            result.put("replica_id", replicaId);
            result.put("group_id", groupId);
            result.put("moved_sink_count", movedSinkCount);
            result.put("resolved_moved_sink_count", resolvedMovedSinkCount);
            result.put("unresolved_moved_sink_count", unresolvedMovedSinkCount);
            result.put("critical_sink_in_replica_group", criticalSink);
            result.put("output_before_ps", before);
            result.put("output_after_ps", after);
            result.put("output_improvement_ps", improvement);
            result.put("output_relative_improvement", relative);
            result.put("boundary_input_estimate_count", boundaryInputEstimateCount);
            result.put("resolved_boundary_input_count", resolvedBoundaryInputCount);
            result.put("unresolved_boundary_input_count", unresolvedBoundaryInputCount);
            result.put("boundary_added_ps", boundaryDelay);
            result.put("boundary_to_output_ratio", ratio);
            result.put("ordering_score_contribution", contribution);
            return result;
        }
    }

    private static List<String> sampleStrings(Collection<String> values, int maxItems) {
        List<String> sample = new ArrayList<>();
        for (String value : values) {
            if (value == null || value.isEmpty()) {
                continue;
            }
            sample.add(value);
            if (sample.size() >= maxItems) {
                break;
            }
        }
        return sample;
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

    public static final class FfCandidateScore {
        public final double score;
        public final Map<String, Object> components;

        public FfCandidateScore(double score, Map<String, Object> components) {
            this.score = score;
            this.components = components;
        }
    }
}
