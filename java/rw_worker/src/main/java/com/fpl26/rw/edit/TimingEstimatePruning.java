package com.fpl26.rw.edit;

import com.fpl26.rw.edit.ReplicationModels.ReplicationActionParams;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public final class TimingEstimatePruning {
    public static final String REASON_STRONGLY_UNFAVORABLE =
        "rw_timing_estimate_strongly_unfavorable";
    public static final String REASON_BOUNDARY_COST_EXCEEDS_OUTPUT_SAVINGS =
        "rw_timing_estimate_boundary_cost_exceeds_output_savings";
    public static final String REASON_NO_MARGINAL_REPLICA_BENEFIT =
        "rw_timing_estimate_no_marginal_replica_benefit";

    private static final String APPROXIMATE_PLANNER_EVIDENCE_MESSAGE =
        "Approximate RapidWright TimingModel planner evidence marks this candidate "
            + "not worth the expensive Vivado roundtrip under the current pruning policy; "
            + "this is not signoff timing, certificate proof, or a Vivado Fmax/WNS claim.";

    private TimingEstimatePruning() {
    }

    public static void addDecision(
        ReplicationActionParams actionParams,
        Map<String, Object> components
    ) {
        if (components == null) {
            return;
        }
        ensureDefaults(components);
        ensureEffectiveBenefitFields(components);
        if (
            actionParams == null
                || !actionParams.timingEstimateEnabled
                || !actionParams.timingEstimateUseForPruning
        ) {
            components.put("rw_timing_used_for_pruning", false);
            return;
        }
        if (!TimingEstimateModels.MODEL_STATUS_COMPLETE.equals(modelStatus(components))) {
            components.put("rw_timing_used_for_pruning", false);
            components.put("rw_timing_pruning_incomplete_estimate_not_pruned", true);
            return;
        }
        components.put("rw_timing_used_for_pruning", true);
        String reason = pruningReason(actionParams, components);
        if (reason == null || reason.isEmpty()) {
            return;
        }
        components.put("rw_timing_pruned", true);
        components.put("rw_timing_pruning_reason", reason);
        components.put("rw_timing_pruning_message", pruningMessage(reason, components));
        components.put("rw_timing_pruning_evidence", pruningEvidence(components));
        components.put("planner_budget_rejection_reason", reason);
    }

    public static Map<String, Object> pruningEvidence(Map<String, Object> components) {
        Map<String, Object> evidence = new LinkedHashMap<>();
        evidence.put("estimate_method", TimingEstimateModels.ESTIMATE_METHOD);
        evidence.put("model_scope", TimingEstimateModels.MODEL_SCOPE);
        evidence.put("not_signoff_truth", true);
        evidence.put(
            "design_state",
            components.getOrDefault(
                "rw_timing_design_state",
                TimingEstimateModels.DESIGN_STATE_PRE_APPLY_PLANNING
            )
        );
        evidence.put(
            "not_post_route_signoff",
            components.getOrDefault("rw_timing_not_post_route_signoff", true)
        );
        evidence.put(
            "baseline_status",
            components.getOrDefault(
                "rw_timing_baseline_status",
                TimingEstimateModels.BASELINE_STATUS_NOT_RUN
            )
        );
        evidence.put("approximate_planner_evidence", true);
        evidence.put("model_status", modelStatus(components));
        evidence.put("output_before_ps", components.get("rw_timing_output_before_ps"));
        evidence.put("output_after_ps", components.get("rw_timing_output_after_ps"));
        evidence.put(
            "output_improvement_ps",
            components.get("rw_timing_output_improvement_ps")
        );
        evidence.put(
            "output_relative_improvement",
            components.get("rw_timing_output_relative_improvement")
        );
        evidence.put(
            "critical_sink_improvement_ps",
            components.get("rw_timing_critical_sink_improvement_ps")
        );
        evidence.put(
            "critical_sink_relative_improvement",
            components.get("rw_timing_critical_sink_relative_improvement")
        );
        evidence.put("boundary_added_ps", components.get("rw_timing_boundary_added_ps"));
        evidence.put(
            "boundary_to_output_ratio",
            components.get("rw_timing_boundary_to_output_ratio")
        );
        evidence.put(
            "effective_timing_benefit_ps",
            components.get("rw_timing_effective_benefit_ps")
        );
        evidence.put(
            "boundary_to_effective_benefit_ratio",
            components.get("rw_timing_boundary_to_effective_benefit_ratio")
        );
        evidence.put(
            "marginal_replica_benefits",
            components.getOrDefault("rw_timing_marginal_replica_benefits", List.of())
        );
        evidence.put(
            "candidate_ordering_score",
            components.get("rw_timing_candidate_ordering_score")
        );
        evidence.put(
            "thresholds",
            components.getOrDefault("rw_timing_thresholds", Map.of())
        );
        evidence.put("unresolved_count", components.getOrDefault("rw_timing_unresolved_count", 0));
        return evidence;
    }

    private static void ensureDefaults(Map<String, Object> components) {
        components.putIfAbsent("rw_timing_pruned", false);
        components.putIfAbsent("rw_timing_pruning_reason", "");
        components.putIfAbsent("rw_timing_pruning_message", "");
        components.putIfAbsent("rw_timing_pruning_evidence", Map.of());
        components.putIfAbsent("rw_timing_pruning_incomplete_estimate_not_pruned", false);
        components.putIfAbsent(
            "rw_timing_design_state",
            TimingEstimateModels.DESIGN_STATE_PRE_APPLY_PLANNING
        );
        components.putIfAbsent("rw_timing_not_post_route_signoff", true);
        components.putIfAbsent(
            "rw_timing_baseline_status",
            TimingEstimateModels.BASELINE_STATUS_NOT_RUN
        );
    }

    private static void ensureEffectiveBenefitFields(Map<String, Object> components) {
        Double effectiveTimingBenefitPs = effectiveTimingBenefitPs(components);
        components.putIfAbsent("rw_timing_effective_benefit_ps", effectiveTimingBenefitPs);
        Double boundaryAddedPs = numberOrNull(components.get("rw_timing_boundary_added_ps"));
        if (
            !components.containsKey("rw_timing_boundary_to_effective_benefit_ratio")
                && boundaryAddedPs != null
                && effectiveTimingBenefitPs != null
                && effectiveTimingBenefitPs > 0.0
        ) {
            components.put(
                "rw_timing_boundary_to_effective_benefit_ratio",
                boundaryAddedPs / effectiveTimingBenefitPs
            );
        }
    }

    private static String pruningReason(
        ReplicationActionParams actionParams,
        Map<String, Object> components
    ) {
        double unfavorableMargin = Math.max(
            1.0,
            actionParams.timingEstimateStrongUnfavorableMarginPs
        );
        Double effectiveTimingBenefitPs = effectiveTimingBenefitPs(components);
        if (effectiveTimingBenefitPs != null && effectiveTimingBenefitPs <= -unfavorableMargin) {
            return REASON_STRONGLY_UNFAVORABLE;
        }

        Double boundaryAddedPs = numberOrNull(components.get("rw_timing_boundary_added_ps"));
        Double boundaryToEffectiveBenefitRatio =
            numberOrNull(components.get("rw_timing_boundary_to_effective_benefit_ratio"));
        double maxBoundaryRatio = Math.max(
            0.001,
            actionParams.timingEstimateMaxBoundaryToOutputRatio
        );
        if (boundaryAddedPs != null && boundaryAddedPs > 0.0) {
            if (effectiveTimingBenefitPs != null && effectiveTimingBenefitPs <= 0.0) {
                return REASON_BOUNDARY_COST_EXCEEDS_OUTPUT_SAVINGS;
            }
            if (
                boundaryToEffectiveBenefitRatio != null
                    && boundaryToEffectiveBenefitRatio > maxBoundaryRatio
            ) {
                return REASON_BOUNDARY_COST_EXCEEDS_OUTPUT_SAVINGS;
            }
            if (
                effectiveTimingBenefitPs != null
                    && effectiveTimingBenefitPs > 0.0
                    && boundaryAddedPs > effectiveTimingBenefitPs * maxBoundaryRatio
            ) {
                return REASON_BOUNDARY_COST_EXCEEDS_OUTPUT_SAVINGS;
            }
        }

        if (noMarginalReplicaBenefit(components)) {
            return REASON_NO_MARGINAL_REPLICA_BENEFIT;
        }
        return null;
    }

    private static boolean noMarginalReplicaBenefit(Map<String, Object> components) {
        Double effectiveTimingBenefitPs = effectiveTimingBenefitPs(components);
        if (effectiveTimingBenefitPs != null && effectiveTimingBenefitPs > 0.0) {
            return false;
        }
        Object value = components.get("rw_timing_marginal_replica_benefits");
        if (!(value instanceof List<?> benefits) || benefits.isEmpty()) {
            return effectiveTimingBenefitPs != null && effectiveTimingBenefitPs <= 0.0;
        }
        int comparableReplicaCount = 0;
        for (Object item : benefits) {
            if (!(item instanceof Map<?, ?> benefit)) {
                continue;
            }
            Double improvement = numberOrNull(benefit.get("output_improvement_ps"));
            if (improvement == null) {
                continue;
            }
            comparableReplicaCount++;
            if (improvement > 0.0) {
                return false;
            }
        }
        return comparableReplicaCount > 0;
    }

    private static String pruningMessage(String reason, Map<String, Object> components) {
        return APPROXIMATE_PLANNER_EVIDENCE_MESSAGE
            + " reason="
            + reason
            + " output_improvement_ps="
            + components.getOrDefault("rw_timing_output_improvement_ps", "")
            + " effective_timing_benefit_ps="
            + components.getOrDefault("rw_timing_effective_benefit_ps", "")
            + " boundary_to_output_ratio="
            + components.getOrDefault("rw_timing_boundary_to_output_ratio", "")
            + " boundary_to_effective_benefit_ratio="
            + components.getOrDefault("rw_timing_boundary_to_effective_benefit_ratio", "")
            + " unresolved_count="
            + components.getOrDefault("rw_timing_unresolved_count", 0);
    }

    private static String modelStatus(Map<String, Object> components) {
        return String.valueOf(components.getOrDefault("rw_timing_model_status", ""));
    }

    private static Double numberOrNull(Object value) {
        return value instanceof Number number ? number.doubleValue() : null;
    }

    private static Double effectiveTimingBenefitPs(Map<String, Object> components) {
        Double existing = numberOrNull(components.get("rw_timing_effective_benefit_ps"));
        if (existing != null) {
            return existing;
        }
        Double effective = null;
        for (Double value : new Double[] {
            numberOrNull(components.get("rw_timing_output_improvement_ps")),
            numberOrNull(components.get("rw_timing_critical_sink_improvement_ps")),
            maxMarginalReplicaBenefitPs(components)
        }) {
            if (value == null) {
                continue;
            }
            effective = effective == null ? value : Math.max(effective, value);
        }
        return effective;
    }

    private static Double maxMarginalReplicaBenefitPs(Map<String, Object> components) {
        Double existing = numberOrNull(components.get("rw_timing_marginal_replica_benefit_ps"));
        if (existing != null) {
            return existing;
        }
        Object value = components.get("rw_timing_marginal_replica_benefits");
        if (!(value instanceof List<?> benefits)) {
            return null;
        }
        Double best = null;
        for (Object item : benefits) {
            if (!(item instanceof Map<?, ?> benefit)) {
                continue;
            }
            Double improvement = numberOrNull(benefit.get("output_improvement_ps"));
            if (improvement == null) {
                continue;
            }
            best = best == null ? improvement : Math.max(best, improvement);
        }
        return best;
    }
}
