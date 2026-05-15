package com.fpl26.rw.edit;

import com.fpl26.rw.edit.ReplicationModels.ReplicationActionParams;
import com.fpl26.rw.edit.ReplicationModels.SinkSiteEvidence;
import com.fpl26.rw.edit.SinkPartitioning.SinkPartitionPlan;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public final class LoadReliefPathImpact {
    public static final String KIND_CRITICAL_SINK_MOVED = "critical_sink_moved";
    public static final String KIND_STRICT_GEOMETRIC_LOAD_RELIEF =
        "strict_geometric_load_relief";
    public static final String KIND_LOAD_RELIEF_GEOMETRY_ONLY =
        KIND_STRICT_GEOMETRIC_LOAD_RELIEF;
    public static final String KIND_LOAD_RELIEF_PENDING_TIMING_MODEL =
        "load_relief_pending_timing_model";
    public static final String KIND_LOAD_RELIEF_TIMING_MODEL = "load_relief_timing_model";
    public static final String KIND_MISSING = "none";
    public static final String FLAG_STRICT_GEOMETRIC_LOAD_RELIEF =
        "strict_geometric_load_relief";
    public static final String FLAG_LOAD_RELIEF_PENDING_TIMING_MODEL =
        "load_relief_pending_timing_model";
    public static final String REASON_NO_LOAD_RELIEF_PATH_IMPACT =
        "rw_timing_estimate_no_load_relief_path_impact";

    private LoadReliefPathImpact() {
    }

    public static boolean enabled(ReplicationActionParams actionParams) {
        return actionParams != null && actionParams.loadReliefPathImpactEnabled;
    }

    public static double minRouteSpanReduction(ReplicationActionParams actionParams) {
        return actionParams == null
            ? 0.0
            : Math.max(0.0, actionParams.loadReliefMinRouteSpanReduction);
    }

    public static int minFanoutDrop(ReplicationActionParams actionParams) {
        return actionParams == null
            ? Integer.MAX_VALUE
            : Math.max(1, actionParams.loadReliefMinFanoutDrop);
    }

    public static double minMovedBranchOutlierScore(ReplicationActionParams actionParams) {
        return actionParams == null
            ? 1.0
            : Math.max(0.0, actionParams.loadReliefMinMovedBranchOutlierScore);
    }

    public static boolean requiresTimingModel(ReplicationActionParams actionParams) {
        return actionParams == null || actionParams.loadReliefRequiresTimingModel;
    }

    public static boolean criticalSinkRemainsOriginal(SinkPartitionPlan partition) {
        return partition != null
            && partition.criticalSinkPin != null
            && !partition.criticalSinkPin.isEmpty()
            && partition.originalGroupPins.contains(partition.criticalSinkPin)
            && !partition.criticalSinkMovedToReplica();
    }

    public static int fanoutDrop(SinkPartitionPlan partition) {
        return partition == null ? 0 : Math.max(0, partition.replicaGroupPins.size());
    }

    public static boolean strictPreTimingEligible(
        ReplicationActionParams actionParams,
        SinkPartitionPlan partition,
        boolean criticalSinkMoved,
        double routeSpanReduction,
        boolean boundaryClean
    ) {
        return proof(
            actionParams,
            partition,
            criticalSinkMoved,
            routeSpanReduction,
            boundaryClean,
            0
        ).strictGeometricEligible;
    }

    public static LoadReliefProof proof(
        ReplicationActionParams actionParams,
        SinkPartitionPlan partition,
        boolean criticalSinkMoved,
        double candidateRouteSpanReduction,
        boolean boundaryClean,
        int originalSourceFanout
    ) {
        return LoadReliefProof.create(
            actionParams,
            partition,
            criticalSinkMoved,
            candidateRouteSpanReduction,
            boundaryClean,
            originalSourceFanout
        );
    }

    public static String preTimingProofKind(
        ReplicationActionParams actionParams,
        boolean criticalSinkMoved,
        boolean strictPreTimingEligible
    ) {
        if (criticalSinkMoved) {
            return KIND_CRITICAL_SINK_MOVED;
        }
        if (!strictPreTimingEligible) {
            return KIND_MISSING;
        }
        return requiresTimingModel(actionParams)
            ? KIND_LOAD_RELIEF_PENDING_TIMING_MODEL
            : KIND_STRICT_GEOMETRIC_LOAD_RELIEF;
    }

    public static boolean preTimingAdmission(
        ReplicationActionParams actionParams,
        boolean criticalSinkMoved,
        boolean strictPreTimingEligible
    ) {
        return criticalSinkMoved || strictPreTimingEligible;
    }

    public static boolean provenBeforeTiming(
        ReplicationActionParams actionParams,
        boolean criticalSinkMoved,
        boolean strictPreTimingEligible
    ) {
        return criticalSinkMoved
            || (strictPreTimingEligible && !requiresTimingModel(actionParams));
    }

    public static Map<String, Object> evidence(
        ReplicationActionParams actionParams,
        SinkPartitionPlan partition,
        boolean criticalSinkMoved,
        double routeSpanReduction,
        boolean boundaryClean,
        String proofKind,
        Double timingEstimatedBenefitPs
    ) {
        LoadReliefProof proof = proof(
            actionParams,
            partition,
            criticalSinkMoved,
            routeSpanReduction,
            boundaryClean,
            0
        );
        return proof.toMap(
            proofKind == null || proofKind.isEmpty() ? proof.pathImpactProofKind : proofKind,
            timingEstimatedBenefitPs
        );
    }

    public static void putCommonEvidence(
        Map<String, Object> components,
        ReplicationActionParams actionParams,
        SinkPartitionPlan partition,
        boolean criticalSinkMoved,
        double routeSpanReduction,
        boolean boundaryClean,
        String proofKind,
        Double timingEstimatedBenefitPs
    ) {
        putCommonEvidence(
            components,
            proof(
                actionParams,
                partition,
                criticalSinkMoved,
                routeSpanReduction,
                boundaryClean,
                0
            ),
            proofKind,
            timingEstimatedBenefitPs
        );
    }

    public static void putCommonEvidence(
        Map<String, Object> components,
        LoadReliefProof proof,
        String proofKind,
        Double timingEstimatedBenefitPs
    ) {
        if (components == null) {
            return;
        }
        LoadReliefProof safeProof = proof == null
            ? proof(null, null, false, 0.0, false, 0)
            : proof;
        Map<String, Object> evidence = safeProof.toMap(proofKind, timingEstimatedBenefitPs);
        for (Map.Entry<String, Object> entry : evidence.entrySet()) {
            components.put(entry.getKey(), entry.getValue());
        }
        components.put("load_relief_timing_estimated_benefit_ps", timingEstimatedBenefitPs);
        components.put("load_relief_path_impact_evidence", evidence);
    }

    public static void finalizeTimingProof(
        Map<String, Object> components,
        ReplicationActionParams actionParams,
        String tacticPrefix,
        String plannerDecisionKey,
        String noPathImpactReason
    ) {
        if (
            components == null
                || actionParams == null
                || !requiresTimingModel(actionParams)
                || !KIND_LOAD_RELIEF_PENDING_TIMING_MODEL.equals(
                    String.valueOf(components.getOrDefault("path_impact_proof_kind", ""))
                )
        ) {
            return;
        }
        Double benefit = numberOrNull(components.get("rw_timing_critical_sink_improvement_ps"));
        components.put("load_relief_timing_estimated_benefit_ps", benefit);
        components.put("rw_timing_load_relief_original_critical_sink_benefit_ps", benefit);
        Map<String, Object> evidence = mapComponent(components, "load_relief_path_impact_evidence");
        evidence.put("load_relief_timing_estimated_benefit_ps", benefit);
        evidence.put(
            "rw_timing_output_model_status",
            components.getOrDefault("rw_timing_output_model_status", "")
        );
        evidence.put(
            "rw_timing_baseline_status",
            components.getOrDefault("rw_timing_baseline_status", "")
        );
        if (benefit != null && benefit > 0.0) {
            components.put("path_impact_proof_kind", KIND_LOAD_RELIEF_TIMING_MODEL);
            evidence.put("path_impact_proof_kind", KIND_LOAD_RELIEF_TIMING_MODEL);
            putTacticPathImpact(
                components,
                tacticPrefix,
                true,
                "load_relief_on_original_critical_net"
            );
            components.put("load_relief_path_impact_evidence", evidence);
            return;
        }

        components.put("path_impact_proof_kind", KIND_MISSING);
        evidence.put("path_impact_proof_kind", KIND_MISSING);
        putTacticPathImpact(components, tacticPrefix, false, KIND_MISSING);
        components.put("load_relief_path_impact_evidence", evidence);
        components.put(plannerDecisionKey, noPathImpactReason);
        components.put("pre_apply_admission_status", "rejected");
        ReplicationModels.putPlannerAdmissionEvidence(
            components,
            ReplicationModels.PlannerAdmissionTier.HARD_REJECT,
            noPathImpactReason,
            List.of(),
            ""
        );
        components.put("rw_timing_pruned", true);
        components.put("rw_timing_pruning_reason", REASON_NO_LOAD_RELIEF_PATH_IMPACT);
        components.put(
            "rw_timing_pruning_message",
            "Configured load-relief path-impact proof requires a positive pre-apply "
                + "TimingModel estimate for the original critical sink."
        );
        components.put("planner_budget_rejection_reason", noPathImpactReason);
        Map<String, Object> pruningEvidence = new LinkedHashMap<>();
        pruningEvidence.put("reason", REASON_NO_LOAD_RELIEF_PATH_IMPACT);
        pruningEvidence.put("not_signoff_truth", true);
        pruningEvidence.put("approximate_planner_evidence", true);
        pruningEvidence.put("path_impact_proof_kind", KIND_MISSING);
        pruningEvidence.put("load_relief_timing_estimated_benefit_ps", benefit);
        pruningEvidence.put(
            "thresholds",
            Map.of(
                "load_relief_requires_timing_model", true,
                "load_relief_min_route_span_reduction", minRouteSpanReduction(actionParams),
                "load_relief_min_fanout_drop", minFanoutDrop(actionParams),
                "load_relief_min_moved_branch_outlier_score",
                minMovedBranchOutlierScore(actionParams)
            )
        );
        components.put("rw_timing_pruning_evidence", pruningEvidence);
    }

    public static double movedBranchOutlierScore(SinkPartitionPlan partition) {
        if (!criticalSinkRemainsOriginal(partition)) {
            return 0.0;
        }
        SinkSiteEvidence critical = partition.sinkSiteEvidence.get(partition.criticalSinkPin);
        if (critical == null || !critical.hasCoordinates()) {
            return 0.0;
        }
        double retainedCriticalBranchDistance = groupDistanceFromCritical(
            critical,
            partition.originalGroupPins,
            partition.sinkSiteEvidence
        );
        if (!Double.isFinite(retainedCriticalBranchDistance)) {
            return 0.0;
        }
        double movedBranchDistance = 0.0;
        for (List<String> replicaGroup : partition.replicaGroupPinSets) {
            double distance = groupDistanceFromCritical(
                critical,
                replicaGroup,
                partition.sinkSiteEvidence
            );
            if (Double.isFinite(distance)) {
                movedBranchDistance = Math.max(movedBranchDistance, distance);
            }
        }
        double span = sinkSpan(partition);
        double outlierDistance = movedBranchDistance - retainedCriticalBranchDistance;
        if (span <= 0.0 || outlierDistance <= 0.0) {
            return 0.0;
        }
        return bounded(outlierDistance / span);
    }

    public static final class LoadReliefProof {
        public final String criticalSinkPin;
        public final boolean criticalSinkMoved;
        public final boolean criticalSinkRetained;
        public final int originalSourceFanout;
        public final int retainedCriticalBranchFanout;
        public final int retainedRecoveredCriticalBranchFanout;
        public final int movedBranchFanout;
        public final int fanoutDrop;
        public final double originalRouteSpan;
        public final double retainedBranchSpan;
        public final double candidateRouteSpanReduction;
        public final double routeSpanReduction;
        public final double movedBranchOutlierScore;
        public final double retainedCriticalBranchDistance;
        public final double movedBranchDistance;
        public final double minRouteSpanReduction;
        public final int minFanoutDrop;
        public final double minMovedBranchOutlierScore;
        public final boolean pathImpactEnabled;
        public final boolean timingModelRequired;
        public final boolean boundaryClean;
        public final String boundaryProofStatus;
        public final boolean strictGeometricEligible;
        public final String pathImpactProofKind;
        public final String rejectionReason;
        public final List<String> softFlags;

        private LoadReliefProof(
            String criticalSinkPin,
            boolean criticalSinkMoved,
            boolean criticalSinkRetained,
            int originalSourceFanout,
            int retainedCriticalBranchFanout,
            int retainedRecoveredCriticalBranchFanout,
            int movedBranchFanout,
            int fanoutDrop,
            double originalRouteSpan,
            double retainedBranchSpan,
            double candidateRouteSpanReduction,
            double routeSpanReduction,
            double movedBranchOutlierScore,
            double retainedCriticalBranchDistance,
            double movedBranchDistance,
            double minRouteSpanReduction,
            int minFanoutDrop,
            double minMovedBranchOutlierScore,
            boolean pathImpactEnabled,
            boolean timingModelRequired,
            boolean boundaryClean,
            String boundaryProofStatus,
            boolean strictGeometricEligible,
            String pathImpactProofKind,
            String rejectionReason,
            List<String> softFlags
        ) {
            this.criticalSinkPin = criticalSinkPin;
            this.criticalSinkMoved = criticalSinkMoved;
            this.criticalSinkRetained = criticalSinkRetained;
            this.originalSourceFanout = originalSourceFanout;
            this.retainedCriticalBranchFanout = retainedCriticalBranchFanout;
            this.retainedRecoveredCriticalBranchFanout =
                retainedRecoveredCriticalBranchFanout;
            this.movedBranchFanout = movedBranchFanout;
            this.fanoutDrop = fanoutDrop;
            this.originalRouteSpan = originalRouteSpan;
            this.retainedBranchSpan = retainedBranchSpan;
            this.candidateRouteSpanReduction = candidateRouteSpanReduction;
            this.routeSpanReduction = routeSpanReduction;
            this.movedBranchOutlierScore = movedBranchOutlierScore;
            this.retainedCriticalBranchDistance = retainedCriticalBranchDistance;
            this.movedBranchDistance = movedBranchDistance;
            this.minRouteSpanReduction = minRouteSpanReduction;
            this.minFanoutDrop = minFanoutDrop;
            this.minMovedBranchOutlierScore = minMovedBranchOutlierScore;
            this.pathImpactEnabled = pathImpactEnabled;
            this.timingModelRequired = timingModelRequired;
            this.boundaryClean = boundaryClean;
            this.boundaryProofStatus = boundaryProofStatus;
            this.strictGeometricEligible = strictGeometricEligible;
            this.pathImpactProofKind = pathImpactProofKind;
            this.rejectionReason = rejectionReason;
            this.softFlags = softFlags == null ? List.of() : List.copyOf(softFlags);
        }

        private static LoadReliefProof create(
            ReplicationActionParams actionParams,
            SinkPartitionPlan partition,
            boolean criticalSinkMoved,
            double candidateRouteSpanReduction,
            boolean boundaryClean,
            int originalSourceFanout
        ) {
            boolean enabled = enabled(actionParams);
            String criticalSinkPin = partition == null ? "" : safeString(partition.criticalSinkPin);
            boolean criticalSinkRetained = criticalSinkRemainsOriginal(partition);
            int recoveredFanout = partition == null ? 0 : partition.originalSinkPins.size();
            int movedBranchFanout = fanoutDrop(partition);
            int originalFanout = Math.max(Math.max(0, originalSourceFanout), recoveredFanout);
            int fanoutDrop = Math.min(movedBranchFanout, originalFanout);
            int retainedFanout = Math.max(0, originalFanout - fanoutDrop);
            int retainedRecoveredFanout = partition == null ? 0 : partition.originalGroupPins.size();
            double originalRouteSpan = routeSpanForPins(
                partition == null ? List.of() : partition.originalSinkPins,
                partition == null ? Map.of() : partition.sinkSiteEvidence
            );
            double retainedBranchSpan = routeSpanForPins(
                partition == null ? List.of() : partition.originalGroupPins,
                partition == null ? Map.of() : partition.sinkSiteEvidence
            );
            double routeSpanReduction = spanReduction(originalRouteSpan, retainedBranchSpan);
            double outlierScore = movedBranchOutlierScore(partition);
            double retainedDistance = retainedCriticalBranchDistance(partition);
            double movedDistance = movedBranchDistance(partition);
            double minRoute = minRouteSpanReduction(actionParams);
            int minFanout = minFanoutDrop(actionParams);
            double minOutlier = minMovedBranchOutlierScore(actionParams);
            boolean timingModelRequired = requiresTimingModel(actionParams);
            boolean retainedBranchLoadRelieved = fanoutDrop > 0 && retainedFanout < originalFanout;
            boolean strictEligible = enabled
                && !criticalSinkMoved
                && criticalSinkRetained
                && fanoutDrop >= minFanout
                && retainedBranchLoadRelieved
                && routeSpanReduction >= minRoute
                && outlierScore >= minOutlier
                && boundaryClean;
            String rejection = rejectionReason(
                enabled,
                partition,
                criticalSinkMoved,
                criticalSinkRetained,
                fanoutDrop,
                minFanout,
                retainedBranchLoadRelieved,
                routeSpanReduction,
                minRoute,
                outlierScore,
                minOutlier,
                boundaryClean
            );
            String kind = proofKind(actionParams, criticalSinkMoved, strictEligible);
            List<String> flags = strictEligible
                ? timingModelRequired
                    ? List.of(
                        FLAG_STRICT_GEOMETRIC_LOAD_RELIEF,
                        FLAG_LOAD_RELIEF_PENDING_TIMING_MODEL
                    )
                    : List.of(FLAG_STRICT_GEOMETRIC_LOAD_RELIEF)
                : List.of();
            return new LoadReliefProof(
                criticalSinkPin,
                criticalSinkMoved,
                criticalSinkRetained,
                originalFanout,
                retainedFanout,
                retainedRecoveredFanout,
                movedBranchFanout,
                fanoutDrop,
                originalRouteSpan,
                retainedBranchSpan,
                bounded(candidateRouteSpanReduction),
                routeSpanReduction,
                outlierScore,
                retainedDistance,
                movedDistance,
                minRoute,
                minFanout,
                minOutlier,
                enabled,
                timingModelRequired,
                boundaryClean,
                boundaryClean ? "clean" : "not_clean",
                strictEligible,
                kind,
                rejection,
                flags
            );
        }

        public Map<String, Object> toMap(
            String proofKindOverride,
            Double timingEstimatedBenefitPs
        ) {
            Map<String, Object> evidence = new LinkedHashMap<>();
            String kind = proofKindOverride == null || proofKindOverride.isEmpty()
                ? pathImpactProofKind
                : proofKindOverride;
            evidence.put("critical_sink_pin", criticalSinkPin);
            evidence.put("critical_sink_moved", criticalSinkMoved);
            evidence.put("critical_sink_moved_to_replica", criticalSinkMoved);
            evidence.put("critical_sink_retained", criticalSinkRetained);
            evidence.put("critical_sink_remains_on_original_net", criticalSinkRetained);
            evidence.put("moved_sink_count", movedBranchFanout);
            evidence.put("original_sink_count", retainedRecoveredCriticalBranchFanout);
            evidence.put("load_relief_original_fanout", originalSourceFanout);
            evidence.put(
                "load_relief_retained_critical_branch_fanout",
                retainedCriticalBranchFanout
            );
            evidence.put(
                "load_relief_retained_recovered_critical_branch_fanout",
                retainedRecoveredCriticalBranchFanout
            );
            evidence.put("load_relief_moved_branch_fanout", movedBranchFanout);
            evidence.put("load_relief_fanout_drop", fanoutDrop);
            evidence.put("load_relief_original_route_span", round(originalRouteSpan));
            evidence.put("load_relief_retained_branch_span", round(retainedBranchSpan));
            evidence.put(
                "load_relief_candidate_route_span_reduction",
                round(candidateRouteSpanReduction)
            );
            evidence.put("load_relief_route_span_reduction", round(routeSpanReduction));
            evidence.put(
                "load_relief_moved_branch_outlier_score",
                round(movedBranchOutlierScore)
            );
            evidence.put(
                "load_relief_retained_critical_branch_distance",
                round(retainedCriticalBranchDistance)
            );
            evidence.put("load_relief_moved_branch_distance", round(movedBranchDistance));
            evidence.put("load_relief_thresholds", thresholdsMap());
            evidence.put("load_relief_path_impact_enabled", pathImpactEnabled);
            evidence.put("load_relief_requires_timing_model", timingModelRequired);
            evidence.put("load_relief_min_route_span_reduction", round(minRouteSpanReduction));
            evidence.put("load_relief_min_fanout_drop", minFanoutDrop);
            evidence.put(
                "load_relief_min_moved_branch_outlier_score",
                round(minMovedBranchOutlierScore)
            );
            evidence.put("load_relief_boundary_clean", boundaryClean);
            evidence.put("load_relief_boundary_proof_status", boundaryProofStatus);
            evidence.put("load_relief_soft_flags", softFlags);
            evidence.put("load_relief_rejection_reason", rejectionReason);
            evidence.put("path_impact_proof_kind", safeKind(kind));
            evidence.put("load_relief_path_impact", strictGeometricEligible);
            evidence.put("load_relief_pre_timing_eligible", strictGeometricEligible);
            evidence.put("load_relief_timing_estimated_benefit_ps", timingEstimatedBenefitPs);
            evidence.put("load_relief_proof_cap_exceeded", false);
            return evidence;
        }

        private Map<String, Object> thresholdsMap() {
            Map<String, Object> thresholds = new LinkedHashMap<>();
            thresholds.put(
                "load_relief_min_route_span_reduction",
                round(minRouteSpanReduction)
            );
            thresholds.put("load_relief_min_fanout_drop", minFanoutDrop);
            thresholds.put(
                "load_relief_min_moved_branch_outlier_score",
                round(minMovedBranchOutlierScore)
            );
            thresholds.put("load_relief_requires_timing_model", timingModelRequired);
            return thresholds;
        }
    }

    private static String proofKind(
        ReplicationActionParams actionParams,
        boolean criticalSinkMoved,
        boolean strictEligible
    ) {
        if (criticalSinkMoved) {
            return KIND_CRITICAL_SINK_MOVED;
        }
        if (!strictEligible) {
            return KIND_MISSING;
        }
        return requiresTimingModel(actionParams)
            ? KIND_LOAD_RELIEF_PENDING_TIMING_MODEL
            : KIND_STRICT_GEOMETRIC_LOAD_RELIEF;
    }

    private static String rejectionReason(
        boolean enabled,
        SinkPartitionPlan partition,
        boolean criticalSinkMoved,
        boolean criticalSinkRetained,
        int fanoutDrop,
        int minFanoutDrop,
        boolean retainedBranchLoadRelieved,
        double routeSpanReduction,
        double minRouteSpanReduction,
        double movedBranchOutlierScore,
        double minMovedBranchOutlierScore,
        boolean boundaryClean
    ) {
        if (criticalSinkMoved) {
            return "";
        }
        if (!enabled) {
            return "load_relief_disabled";
        }
        if (partition == null) {
            return "load_relief_partition_missing";
        }
        if (!criticalSinkRetained) {
            return "critical_sink_not_retained";
        }
        if (fanoutDrop < minFanoutDrop) {
            return "load_relief_fanout_drop_below_threshold";
        }
        if (!retainedBranchLoadRelieved) {
            return "retained_critical_branch_not_relieved";
        }
        if (routeSpanReduction < minRouteSpanReduction) {
            return "load_relief_route_span_reduction_below_threshold";
        }
        if (movedBranchOutlierScore < minMovedBranchOutlierScore) {
            return "load_relief_moved_branch_not_outlier";
        }
        if (!boundaryClean) {
            return "load_relief_boundary_proof_not_clean";
        }
        return "";
    }

    private static void putTacticPathImpact(
        Map<String, Object> components,
        String tacticPrefix,
        boolean pathImpactProof,
        String status
    ) {
        if (tacticPrefix == null || tacticPrefix.isEmpty()) {
            return;
        }
        components.put(tacticPrefix + "_path_impact_proof", pathImpactProof);
        components.put(tacticPrefix + "_path_impact_proof_status", status);
        components.put(tacticPrefix + "_load_relief_path_impact", pathImpactProof);
    }

    private static Map<String, Object> mapComponent(
        Map<String, Object> components,
        String key
    ) {
        Object value = components.get(key);
        Map<String, Object> result = new LinkedHashMap<>();
        if (value instanceof Map<?, ?> map) {
            for (Map.Entry<?, ?> entry : map.entrySet()) {
                if (entry.getKey() != null) {
                    result.put(String.valueOf(entry.getKey()), entry.getValue());
                }
            }
        }
        return result;
    }

    private static Double numberOrNull(Object value) {
        return value instanceof Number number ? number.doubleValue() : null;
    }

    private static double groupDistanceFromCritical(
        SinkSiteEvidence critical,
        List<String> pins,
        Map<String, SinkSiteEvidence> evidenceByPin
    ) {
        if (critical == null || pins == null || pins.isEmpty() || evidenceByPin == null) {
            return Double.NaN;
        }
        double sumX = 0.0;
        double sumY = 0.0;
        int count = 0;
        for (String pin : pins) {
            SinkSiteEvidence evidence = evidenceByPin.get(pin);
            if (evidence == null || !evidence.hasCoordinates()) {
                return Double.NaN;
            }
            sumX += evidence.siteX;
            sumY += evidence.siteY;
            count++;
        }
        if (count == 0) {
            return Double.NaN;
        }
        return Math.abs((sumX / (double) count) - critical.siteX)
            + Math.abs((sumY / (double) count) - critical.siteY);
    }

    private static double retainedCriticalBranchDistance(SinkPartitionPlan partition) {
        if (!criticalSinkRemainsOriginal(partition)) {
            return 0.0;
        }
        SinkSiteEvidence critical = partition.sinkSiteEvidence.get(partition.criticalSinkPin);
        double distance = groupDistanceFromCritical(
            critical,
            partition.originalGroupPins,
            partition.sinkSiteEvidence
        );
        return Double.isFinite(distance) ? distance : 0.0;
    }

    private static double movedBranchDistance(SinkPartitionPlan partition) {
        if (!criticalSinkRemainsOriginal(partition)) {
            return 0.0;
        }
        SinkSiteEvidence critical = partition.sinkSiteEvidence.get(partition.criticalSinkPin);
        double movedBranchDistance = 0.0;
        for (List<String> replicaGroup : partition.replicaGroupPinSets) {
            double distance = groupDistanceFromCritical(
                critical,
                replicaGroup,
                partition.sinkSiteEvidence
            );
            if (Double.isFinite(distance)) {
                movedBranchDistance = Math.max(movedBranchDistance, distance);
            }
        }
        return movedBranchDistance;
    }

    private static double sinkSpan(SinkPartitionPlan partition) {
        int minX = Integer.MAX_VALUE;
        int maxX = Integer.MIN_VALUE;
        int minY = Integer.MAX_VALUE;
        int maxY = Integer.MIN_VALUE;
        int count = 0;
        for (String pin : partition.originalSinkPins) {
            SinkSiteEvidence evidence = partition.sinkSiteEvidence.get(pin);
            if (evidence == null || !evidence.hasCoordinates()) {
                continue;
            }
            minX = Math.min(minX, evidence.siteX);
            maxX = Math.max(maxX, evidence.siteX);
            minY = Math.min(minY, evidence.siteY);
            maxY = Math.max(maxY, evidence.siteY);
            count++;
        }
        if (count < 2) {
            return 1.0;
        }
        return Math.max(1.0, (maxX - minX) + (maxY - minY));
    }

    private static double routeSpanForPins(
        List<String> pins,
        Map<String, SinkSiteEvidence> evidenceByPin
    ) {
        if (pins == null || pins.isEmpty() || evidenceByPin == null) {
            return 0.0;
        }
        int minX = Integer.MAX_VALUE;
        int maxX = Integer.MIN_VALUE;
        int minY = Integer.MAX_VALUE;
        int maxY = Integer.MIN_VALUE;
        int count = 0;
        for (String pin : pins) {
            SinkSiteEvidence evidence = evidenceByPin.get(pin);
            if (evidence == null || !evidence.hasCoordinates()) {
                return 0.0;
            }
            minX = Math.min(minX, evidence.siteX);
            maxX = Math.max(maxX, evidence.siteX);
            minY = Math.min(minY, evidence.siteY);
            maxY = Math.max(maxY, evidence.siteY);
            count++;
        }
        if (count < 2) {
            return 1.0;
        }
        return Math.max(1.0, (maxX - minX) + (maxY - minY));
    }

    private static double spanReduction(double originalSpan, double retainedSpan) {
        if (!Double.isFinite(originalSpan) || originalSpan <= 0.0) {
            return 0.0;
        }
        if (!Double.isFinite(retainedSpan) || retainedSpan < 0.0) {
            return 0.0;
        }
        return bounded((originalSpan - retainedSpan) / originalSpan);
    }

    private static double bounded(double value) {
        if (!Double.isFinite(value)) {
            return 0.0;
        }
        return Math.max(0.0, Math.min(1.0, value));
    }

    private static String safeKind(String kind) {
        return kind == null || kind.isEmpty() ? KIND_MISSING : kind;
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }

    private static double round(double value) {
        if (!Double.isFinite(value)) {
            return value;
        }
        return Math.round(value * 1000000.0) / 1000000.0;
    }
}
