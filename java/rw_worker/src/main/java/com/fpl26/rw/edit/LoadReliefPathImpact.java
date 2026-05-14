package com.fpl26.rw.edit;

import com.fpl26.rw.edit.ReplicationModels.ReplicationActionParams;
import com.fpl26.rw.edit.ReplicationModels.SinkSiteEvidence;
import com.fpl26.rw.edit.SinkPartitioning.SinkPartitionPlan;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public final class LoadReliefPathImpact {
    public static final String KIND_CRITICAL_SINK_MOVED = "critical_sink_moved";
    public static final String KIND_LOAD_RELIEF_GEOMETRY_ONLY = "load_relief_geometry_only";
    public static final String KIND_LOAD_RELIEF_PENDING_TIMING_MODEL =
        "load_relief_pending_timing_model";
    public static final String KIND_LOAD_RELIEF_TIMING_MODEL = "load_relief_timing_model";
    public static final String KIND_MISSING = "missing_path_impact_proof";
    public static final String FLAG_STRICT_GEOMETRIC_LOAD_RELIEF =
        "strict_geometric_load_relief";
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
        return enabled(actionParams)
            && !criticalSinkMoved
            && criticalSinkRemainsOriginal(partition)
            && fanoutDrop(partition) >= minFanoutDrop(actionParams)
            && routeSpanReduction >= minRouteSpanReduction(actionParams)
            && movedBranchOutlierScore(partition) >= minMovedBranchOutlierScore(actionParams)
            && boundaryClean;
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
            : KIND_LOAD_RELIEF_GEOMETRY_ONLY;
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
        Map<String, Object> evidence = new LinkedHashMap<>();
        evidence.put("critical_sink_pin", partition == null ? "" : partition.criticalSinkPin);
        evidence.put("critical_sink_moved_to_replica", criticalSinkMoved);
        evidence.put("critical_sink_remains_on_original_net", criticalSinkRemainsOriginal(partition));
        evidence.put("moved_sink_count", fanoutDrop(partition));
        evidence.put("original_sink_count", partition == null ? 0 : partition.originalGroupPins.size());
        evidence.put("load_relief_path_impact_enabled", enabled(actionParams));
        evidence.put("load_relief_requires_timing_model", requiresTimingModel(actionParams));
        evidence.put("load_relief_min_route_span_reduction", round(minRouteSpanReduction(actionParams)));
        evidence.put("load_relief_min_fanout_drop", minFanoutDrop(actionParams));
        evidence.put(
            "load_relief_min_moved_branch_outlier_score",
            round(minMovedBranchOutlierScore(actionParams))
        );
        evidence.put("load_relief_route_span_reduction", round(routeSpanReduction));
        evidence.put("load_relief_fanout_drop", fanoutDrop(partition));
        evidence.put(
            "load_relief_moved_branch_outlier_score",
            round(movedBranchOutlierScore(partition))
        );
        evidence.put("load_relief_boundary_clean", boundaryClean);
        evidence.put("path_impact_proof_kind", safeKind(proofKind));
        evidence.put("load_relief_timing_estimated_benefit_ps", timingEstimatedBenefitPs);
        evidence.put(
            "load_relief_pre_timing_eligible",
            strictPreTimingEligible(
                actionParams,
                partition,
                criticalSinkMoved,
                routeSpanReduction,
                boundaryClean
            )
        );
        return evidence;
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
        if (components == null) {
            return;
        }
        Map<String, Object> evidence = evidence(
            actionParams,
            partition,
            criticalSinkMoved,
            routeSpanReduction,
            boundaryClean,
            proofKind,
            timingEstimatedBenefitPs
        );
        components.put("path_impact_proof_kind", safeKind(proofKind));
        components.put("load_relief_route_span_reduction", round(routeSpanReduction));
        components.put("load_relief_fanout_drop", fanoutDrop(partition));
        components.put(
            "load_relief_moved_branch_outlier_score",
            round(movedBranchOutlierScore(partition))
        );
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

    private static double bounded(double value) {
        if (!Double.isFinite(value)) {
            return 0.0;
        }
        return Math.max(0.0, Math.min(1.0, value));
    }

    private static String safeKind(String kind) {
        return kind == null || kind.isEmpty() ? KIND_MISSING : kind;
    }

    private static double round(double value) {
        if (!Double.isFinite(value)) {
            return value;
        }
        return Math.round(value * 1000000.0) / 1000000.0;
    }
}
