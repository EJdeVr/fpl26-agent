package com.fpl26.rw.edit;

import com.fpl26.rw.sandbox.SandboxEditPlan;
import com.fpl26.rw.sandbox.SandboxMeasurement;
import com.fpl26.rw.sandbox.SandboxRequest;
import com.fpl26.rw.sandbox.SandboxResult;
import com.fpl26.rw.sandbox.SandboxRunner;

import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

public final class ReplicationCandidateEnvelope {
    private static final String EQUIVALENT_DRIVER_REWIRE = "equivalent_driver_rewire_v1";
    private static final String EQUIVALENT_DRIVER_SANDBOX_REGRESSION =
        "equivalent_driver_post_rewire_sandbox_regression";
    private static final String EQUIVALENT_DRIVER_SANDBOX_CONFIDENCE_INCOMPLETE =
        "equivalent_driver_post_rewire_sandbox_confidence_incomplete";
    private static final String EQUIVALENT_DRIVER_CURRENT_WIRING_TIMING_BASELINE_WINS =
        "equivalent_driver_current_wiring_timing_baseline_wins";
    private static final String EQUIVALENT_DRIVER_CURRENT_WIRING_TIMING_CONFIDENCE_INCOMPLETE =
        "equivalent_driver_current_wiring_timing_baseline_confidence_incomplete";
    private static final String CROSS_TACTIC_INSUFFICIENT_RANK_SCORE =
        "cross_tactic_insufficient_rank_score";
    public static final String CLUSTERED_SANDBOX_INFRASTRUCTURE_FAILURE =
        "clustered_sandbox_infrastructure_failure";
    public static final String CLUSTERED_SANDBOX_ORIGINAL_NOOP_WINS =
        "clustered_sandbox_original_noop_wins";
    private static final double DEFAULT_INCOMPLETE_TIMING_FALLBACK_PENALTY = 0.15;
    private static final double DEFAULT_MODEL_ELIGIBLE_RANK_PENALTY = 0.02;
    private static final double DEFAULT_CHANGED_CELL_RANK_PENALTY = 0.0;
    private static final double DEFAULT_CHANGED_NET_RANK_PENALTY = 0.0;
    private static final int CROSS_TACTIC_RANKED_SUMMARY_LIMIT = 8;
    private static final int TIMING_DIVERSITY_RESERVE_MIN_BUDGET = 8;
    private static final int TIMING_DIVERSITY_RESERVE_MAX_SLOTS = 2;
    private static final int TIMING_BUDGET_EXAMPLE_LIMIT = 8;
    private static final String TIMING_ALLOCATION_POLICY_DIVERSITY =
        "diversity_global_tactic_source_fill_v1";
    private static final String TIMING_BUDGET_POLICY =
        "bounded_timing_model_budget_with_tactic_source_reserve_v1";
    private static final String CANDIDATE_SURVIVAL_POLICY =
        "complete_structural_proof_survives_to_timing_allocation_no_safety_bypass_v1";
    private static final String HARD_CAP_POLICY =
        "hard_caps_reject_before_timing_budget_no_allocator_bypass_v1";
    private static final String CROSS_TACTIC_RANKER_POLICY =
        "normalized_timing_benefit_with_path_slack_fallback_v4";
    private static final String STRUCTURAL_TACTIC_LOCAL_RANK_SOURCE =
        "structural_tactic_local_rank";
    private static final String CROSS_TACTIC_RANK_SCORE_UNITS =
        "normalized_timing_benefit_dimensionless";
    private static final List<String> STRUCTURAL_ROOT_DIAGNOSTIC_KEYS = List.of(
        "structural_rank_policy",
        "structural_rank",
        "tactic_local_structural_rank",
        "structural_ranked_candidate_count",
        "structural_ranked_candidates",
        "structural_ranked_candidate_summary_limit",
        "structural_leader_candidate_id",
        "final_consideration_set",
        "final_consideration_reasons",
        "final_consideration_reason",
        "final_consideration_included",
        "final_consideration_candidate_count",
        "final_consideration_selection_policy",
        "final_consideration_active_tactic_count",
        "final_consideration_global_cap",
        "final_consideration_pruned_count",
        "final_consideration_close_relief_ratio",
        "final_consideration_equivalent_driver_safer_destination_relief_ratio",
        "structural_summary_counters",
        "timing_model_used_for_rank",
        "proof_completeness_used_for_rank",
        "sandbox_confidence_used_for_rank",
        "sandbox_enabled",
        "sandbox_worker_count",
        "sandbox_candidate_count",
        "sandbox_original_noop_result",
        "sandbox_results",
        "sandbox_selected_candidate_id",
        "sandbox_noop_won",
        "sandbox_rw_critical_path_delay_ps",
        "sandbox_status",
        "sandbox_failure_reason",
        "sandbox_failure_kind",
        "cross_tactic_candidate_ranker",
        "cross_tactic_final_rank",
        "cross_tactic_ranked_candidate_count"
    );
    private static final List<String> CROSS_TACTIC_RANK_TIE_BREAKERS = List.of(
        "timing_confidence_bucket",
        "critical_sink_moved",
        "critical_path_slack_deficit_when_planner_fallback",
        "planner_score_only_for_planner_fallback",
        "changed_cell_count",
        "changed_net_count",
        "replication_type",
        "source_cell",
        "source_net",
        "driver_pin",
        "placement_tie_breaker"
    );

    @FunctionalInterface
    public interface PlanJsonFactory {
        String buildPlanJson(int finalSelectedRank, int rankedCandidateCount);
    }

    @FunctionalInterface
    public interface SuppressedCandidateRecorder {
        void record(ReplicationCandidateEnvelope candidate, String scopeDigest);
    }

    @FunctionalInterface
    public interface PrunedCandidateRecorder {
        void record(ReplicationCandidateEnvelope candidate, String reason);
    }

    @FunctionalInterface
    public interface TimingEvidenceEstimator {
        void estimate(int timingCandidateRank);
    }

    @FunctionalInterface
    public interface TimingEvidenceSkipper {
        void skip(int timingCandidateRank, String reason);
    }

    @FunctionalInterface
    public interface TimingPrunedRecorder {
        void record();
    }

    public final String replicationType;
    public final String sourceCellName;
    public final String sourceNetName;
    public final String driverPin;
    public final double plannerScore;
    public final String admissionTier;
    public final boolean criticalSinkMoved;
    public final int movedSinkCount;
    public final int replicaCount;
    public final int changedCellCount;
    public final int changedNetCount;
    public String rwTimingModelStatus;
    public double rwTimingCandidateOrderingScore;
    public Double rwTimingEffectiveBenefitPs;
    public boolean timingPruned;
    public final Map<String, Object> tacticScoreComponents;
    public final String tieBreaker;
    public double crossTacticEffectiveRankScore;
    private final PlanJsonFactory planJsonFactory;
    private final int timingEstimateMaxCandidates;
    private final TimingEvidenceEstimator timingEvidenceEstimator;
    private final TimingEvidenceSkipper timingEvidenceSkipper;
    private final TimingPrunedRecorder timingPrunedRecorder;
    private boolean timingPrunedRecorded;

    public ReplicationCandidateEnvelope(
        String replicationType,
        String sourceCellName,
        String sourceNetName,
        String driverPin,
        double plannerScore,
        String admissionTier,
        boolean criticalSinkMoved,
        int movedSinkCount,
        int replicaCount,
        int changedCellCount,
        int changedNetCount,
        String rwTimingModelStatus,
        double rwTimingCandidateOrderingScore,
        Double rwTimingEffectiveBenefitPs,
        boolean timingPruned,
        Map<String, Object> tacticScoreComponents,
        String tieBreaker,
        PlanJsonFactory planJsonFactory
    ) {
        this(
            replicationType,
            sourceCellName,
            sourceNetName,
            driverPin,
            plannerScore,
            admissionTier,
            criticalSinkMoved,
            movedSinkCount,
            replicaCount,
            changedCellCount,
            changedNetCount,
            rwTimingModelStatus,
            rwTimingCandidateOrderingScore,
            rwTimingEffectiveBenefitPs,
            timingPruned,
            tacticScoreComponents,
            tieBreaker,
            planJsonFactory,
            0,
            null,
            null,
            null
        );
    }

    public ReplicationCandidateEnvelope(
        String replicationType,
        String sourceCellName,
        String sourceNetName,
        String driverPin,
        double plannerScore,
        String admissionTier,
        boolean criticalSinkMoved,
        int movedSinkCount,
        int replicaCount,
        int changedCellCount,
        int changedNetCount,
        String rwTimingModelStatus,
        double rwTimingCandidateOrderingScore,
        Double rwTimingEffectiveBenefitPs,
        boolean timingPruned,
        Map<String, Object> tacticScoreComponents,
        String tieBreaker,
        PlanJsonFactory planJsonFactory,
        int timingEstimateMaxCandidates,
        TimingEvidenceEstimator timingEvidenceEstimator,
        TimingEvidenceSkipper timingEvidenceSkipper,
        TimingPrunedRecorder timingPrunedRecorder
    ) {
        this.replicationType = stringOrEmpty(replicationType);
        this.sourceCellName = stringOrEmpty(sourceCellName);
        this.sourceNetName = stringOrEmpty(sourceNetName);
        this.driverPin = stringOrEmpty(driverPin);
        this.plannerScore = plannerScore;
        this.admissionTier = stringOrEmpty(admissionTier);
        this.criticalSinkMoved = criticalSinkMoved;
        this.movedSinkCount = movedSinkCount;
        this.replicaCount = replicaCount;
        this.changedCellCount = Math.max(0, changedCellCount);
        this.changedNetCount = Math.max(0, changedNetCount);
        this.rwTimingModelStatus = stringOrEmpty(rwTimingModelStatus);
        this.rwTimingCandidateOrderingScore = rwTimingCandidateOrderingScore;
        this.rwTimingEffectiveBenefitPs = rwTimingEffectiveBenefitPs;
        this.timingPruned = timingPruned;
        this.tacticScoreComponents = tacticScoreComponents == null
            ? new LinkedHashMap<>()
            : tacticScoreComponents;
        this.tieBreaker = stringOrEmpty(tieBreaker);
        this.planJsonFactory = planJsonFactory;
        this.timingEstimateMaxCandidates = Math.max(0, timingEstimateMaxCandidates);
        this.timingEvidenceEstimator = timingEvidenceEstimator;
        this.timingEvidenceSkipper = timingEvidenceSkipper;
        this.timingPrunedRecorder = timingPrunedRecorder;
        this.timingPrunedRecorded = false;
        refreshFromComponents();
    }

    public String buildPlanJson(int finalSelectedRank, int rankedCandidateCount) {
        if (planJsonFactory == null) {
            return "";
        }
        return planJsonFactory.buildPlanJson(finalSelectedRank, rankedCandidateCount);
    }

    public Map<String, Object> toEvidenceMap() {
        Map<String, Object> evidence = new LinkedHashMap<>();
        evidence.put("replication_type", replicationType);
        evidence.put("source_cell", sourceCellName);
        evidence.put("source_net", sourceNetName);
        evidence.put("driver_pin", driverPin);
        evidence.put("planner_score", plannerScore);
        evidence.put("admission_tier", admissionTier);
        evidence.put("critical_sink_moved", criticalSinkMoved);
        evidence.put("moved_sink_count", movedSinkCount);
        evidence.put("replica_count", replicaCount);
        evidence.put("changed_cell_count", changedCellCount);
        evidence.put("changed_net_count", changedNetCount);
        evidence.put("rw_timing_model_status", rwTimingModelStatus);
        evidence.put(
            "rw_timing_candidate_ordering_score",
            rwTimingCandidateOrderingScore == -Double.MAX_VALUE
                ? null
                : rwTimingCandidateOrderingScore
        );
        evidence.put("rw_timing_effective_benefit_ps", rwTimingEffectiveBenefitPs);
        evidence.put("timing_pruned", timingPruned);
        evidence.put("tie_breaker", tieBreaker);
        evidence.put("cross_tactic_effective_rank_score", crossTacticEffectiveRankScore);
        evidence.put(
            "cross_tactic_ranker_policy",
            tacticScoreComponents.getOrDefault("cross_tactic_ranker_policy", "")
        );
        evidence.put(
            "cross_tactic_rank_score_units",
            tacticScoreComponents.getOrDefault("cross_tactic_rank_score_units", "")
        );
        evidence.put(
            "cross_tactic_rank_primary_signal",
            tacticScoreComponents.getOrDefault("cross_tactic_rank_primary_signal", "")
        );
        evidence.put(
            "cross_tactic_rank_score_source",
            tacticScoreComponents.getOrDefault("cross_tactic_rank_score_source", "")
        );
        evidence.put(
            "cross_tactic_rank_confidence_bucket",
            tacticScoreComponents.getOrDefault("cross_tactic_rank_confidence_bucket", 0)
        );
        evidence.put(
            "cross_tactic_rank_confidence_label",
            tacticScoreComponents.getOrDefault("cross_tactic_rank_confidence_label", "")
        );
        evidence.put(
            "cross_tactic_incomplete_timing_fallback_used",
            tacticScoreComponents.getOrDefault(
                "cross_tactic_incomplete_timing_fallback_used",
                false
            )
        );
        evidence.put(
            "cross_tactic_rank_penalties",
            tacticScoreComponents.getOrDefault("cross_tactic_rank_penalties", Map.of())
        );
        evidence.put(
            "cross_tactic_rank_active_config",
            tacticScoreComponents.getOrDefault("cross_tactic_rank_active_config", Map.of())
        );
        evidence.put(
            "cross_tactic_rank_tie_breakers",
            tacticScoreComponents.getOrDefault(
                "cross_tactic_rank_tie_breakers",
                CROSS_TACTIC_RANK_TIE_BREAKERS
            )
        );
        evidence.put(
            "cross_tactic_pre_timing_rank",
            tacticScoreComponents.getOrDefault("cross_tactic_pre_timing_rank", 0)
        );
        evidence.put(
            "cross_tactic_timing_estimate_allocation_policy",
            tacticScoreComponents.getOrDefault("cross_tactic_timing_estimate_allocation_policy", "")
        );
        evidence.put(
            "cross_tactic_timing_estimate_allocation_stage",
            tacticScoreComponents.getOrDefault("cross_tactic_timing_estimate_allocation_stage", "")
        );
        evidence.put(
            "cross_tactic_timing_estimate_request_index",
            tacticScoreComponents.getOrDefault("cross_tactic_timing_estimate_request_index", 0)
        );
        evidence.put(
            "cross_tactic_timing_estimate_source_scope_key",
            tacticScoreComponents.getOrDefault("cross_tactic_timing_estimate_source_scope_key", "")
        );
        evidence.put(
            "cross_tactic_timing_estimate_requested_per_tactic",
            tacticScoreComponents.getOrDefault(
                "cross_tactic_timing_estimate_requested_per_tactic",
                Map.of()
            )
        );
        evidence.put(
            "cross_tactic_timing_estimate_max_candidates",
            tacticScoreComponents.getOrDefault("cross_tactic_timing_estimate_max_candidates", 0)
        );
        evidence.put(
            "cross_tactic_timing_estimate_per_tactic_quota",
            tacticScoreComponents.getOrDefault("cross_tactic_timing_estimate_per_tactic_quota", 0)
        );
        evidence.put(
            "cross_tactic_timing_estimate_skipped_duplicate_source_scope_count",
            tacticScoreComponents.getOrDefault(
                "cross_tactic_timing_estimate_skipped_duplicate_source_scope_count",
                0
            )
        );
        evidence.put(
            "cross_tactic_timing_estimate_selected_candidate_ranks",
            tacticScoreComponents.getOrDefault(
                "cross_tactic_timing_estimate_selected_candidate_ranks",
                List.of()
            )
        );
        evidence.put(
            "budget_policy",
            tacticScoreComponents.getOrDefault("budget_policy", "")
        );
        evidence.put(
            "timing_budget_policy",
            tacticScoreComponents.getOrDefault("timing_budget_policy", "")
        );
        evidence.put(
            "timing_budget_total",
            tacticScoreComponents.getOrDefault("timing_budget_total", 0)
        );
        evidence.put(
            "timing_budget_reserved_for_diversity",
            tacticScoreComponents.getOrDefault("timing_budget_reserved_for_diversity", 0)
        );
        evidence.put(
            "timing_budget_used_by_tactic",
            tacticScoreComponents.getOrDefault("timing_budget_used_by_tactic", Map.of())
        );
        evidence.put(
            "timing_budget_skipped_by_tactic",
            tacticScoreComponents.getOrDefault("timing_budget_skipped_by_tactic", Map.of())
        );
        evidence.put(
            "skipped_by_cap_counts",
            tacticScoreComponents.getOrDefault("skipped_by_cap_counts", Map.of())
        );
        evidence.put(
            "skipped_by_cap_examples",
            tacticScoreComponents.getOrDefault("skipped_by_cap_examples", List.of())
        );
        evidence.put(
            "selected_timing_candidate_ranks",
            tacticScoreComponents.getOrDefault("selected_timing_candidate_ranks", List.of())
        );
        evidence.put(
            "selected_timing_candidate_tactics",
            tacticScoreComponents.getOrDefault("selected_timing_candidate_tactics", List.of())
        );
        evidence.put(
            "selected_timing_candidate_source_scopes",
            tacticScoreComponents.getOrDefault(
                "selected_timing_candidate_source_scopes",
                List.of()
            )
        );
        evidence.put(
            "duplicate_source_scope_skip_count",
            tacticScoreComponents.getOrDefault("duplicate_source_scope_skip_count", 0)
        );
        evidence.put(
            "cross_tactic_rank_prune_count",
            tacticScoreComponents.getOrDefault("cross_tactic_rank_prune_count", 0)
        );
        evidence.put(
            "timing_allocation_policy",
            tacticScoreComponents.getOrDefault("timing_allocation_policy", "")
        );
        evidence.put(
            "diversity_reserve_enabled",
            tacticScoreComponents.getOrDefault("diversity_reserve_enabled", false)
        );
        evidence.put(
            "diversity_reserve_size",
            tacticScoreComponents.getOrDefault("diversity_reserve_size", 0)
        );
        evidence.put(
            "candidate_survival_policy",
            tacticScoreComponents.getOrDefault("candidate_survival_policy", "")
        );
        evidence.put(
            "hard_cap_policy",
            tacticScoreComponents.getOrDefault("hard_cap_policy", "")
        );
        evidence.put(
            "rank_prune_reason_counts",
            tacticScoreComponents.getOrDefault("rank_prune_reason_counts", Map.of())
        );
        evidence.put(
            "timing_candidate_selection_trace",
            tacticScoreComponents.getOrDefault("timing_candidate_selection_trace", List.of())
        );
        evidence.put(
            "soft_scoring_flags",
            tacticScoreComponents.getOrDefault("soft_scoring_flags", List.of())
        );
        evidence.put(
            "hard_rejection_reason",
            tacticScoreComponents.getOrDefault("hard_rejection_reason", "")
        );
        evidence.put(
            "model_eligible_reason",
            tacticScoreComponents.getOrDefault("model_eligible_reason", "")
        );
        evidence.put(
            "critical_path_index",
            tacticScoreComponents.getOrDefault("critical_path_index", 0)
        );
        evidence.put(
            "critical_path_slack_ns",
            tacticScoreComponents.get("critical_path_slack_ns")
        );
        evidence.put(
            "critical_path_slack_deficit_ps",
            tacticScoreComponents.getOrDefault("critical_path_slack_deficit_ps", 0.0)
        );
        evidence.put(
            "cross_tactic_critical_path_fallback_penalty",
            tacticScoreComponents.getOrDefault(
                "cross_tactic_critical_path_fallback_penalty",
                0.0
            )
        );
        evidence.put(
            "cross_tactic_critical_path_fallback_penalty_model",
            tacticScoreComponents.getOrDefault(
                "cross_tactic_critical_path_fallback_penalty_model",
                ""
            )
        );
        evidence.put(
            "critical_path_rank_evidence",
            tacticScoreComponents.getOrDefault("critical_path_rank_evidence", Map.of())
        );
        evidence.put(
            "rw_timing_output_model_status",
            tacticScoreComponents.getOrDefault("rw_timing_output_model_status", "")
        );
        evidence.put(
            "rw_timing_boundary_model_status",
            tacticScoreComponents.getOrDefault("rw_timing_boundary_model_status", "")
        );
        evidence.put(
            "rw_timing_baseline_status",
            tacticScoreComponents.getOrDefault("rw_timing_baseline_status", "")
        );
        evidence.put(
            "rw_timing_rank_penalty_reason",
            tacticScoreComponents.getOrDefault("rw_timing_rank_penalty_reason", "")
        );
        evidence.put(
            "rw_timing_rank_penalty_score",
            tacticScoreComponents.getOrDefault("rw_timing_rank_penalty_score", 0.0)
        );
        evidence.put(
            "structural_rank_policy",
            tacticScoreComponents.getOrDefault("structural_rank_policy", "")
        );
        evidence.put(
            "structural_impact_class",
            tacticScoreComponents.getOrDefault("structural_impact_class", "")
        );
        evidence.put(
            "source_fanout_drop",
            tacticScoreComponents.getOrDefault("source_fanout_drop", 0)
        );
        evidence.put(
            "source_span_drop",
            tacticScoreComponents.getOrDefault("source_span_drop", 0)
        );
        evidence.put(
            "placement_quality_class",
            tacticScoreComponents.getOrDefault("placement_quality_class", 0)
        );
        evidence.put(
            "boundary_repair_class",
            tacticScoreComponents.getOrDefault("boundary_repair_class", 0)
        );
        evidence.put("edit_size", tacticScoreComponents.getOrDefault("edit_size", Map.of()));
        evidence.put(
            "structural_rank",
            tacticScoreComponents.getOrDefault("structural_rank", 0)
        );
        evidence.put(
            "tactic_local_structural_rank",
            tacticScoreComponents.getOrDefault("tactic_local_structural_rank", 0)
        );
        if (!structuralRankMode(tacticScoreComponents)) {
            evidence.put(
                "ff_local_ranker_policy",
                tacticScoreComponents.getOrDefault("ff_local_ranker_policy", "")
            );
            evidence.put(
                "ff_local_effective_rank_score",
                tacticScoreComponents.get("ff_local_effective_rank_score")
            );
            evidence.put(
                "ff_local_rank_score_source",
                tacticScoreComponents.getOrDefault("ff_local_rank_score_source", "")
            );
            evidence.put(
                "ff_local_incomplete_timing_fallback_used",
                tacticScoreComponents.getOrDefault(
                    "ff_local_incomplete_timing_fallback_used",
                    false
                )
            );
            evidence.put(
                "ff_local_timing_estimate_complete",
                tacticScoreComponents.getOrDefault("ff_local_timing_estimate_complete", false)
            );
            evidence.put(
                "ff_local_timing_output_estimate_complete",
                tacticScoreComponents.getOrDefault(
                    "ff_local_timing_output_estimate_complete",
                    false
                )
            );
            evidence.put(
                "ff_local_timing_confidence",
                tacticScoreComponents.getOrDefault("ff_local_timing_confidence", "")
            );
            evidence.put(
                "ff_local_rank_penalties",
                tacticScoreComponents.getOrDefault("ff_local_rank_penalties", Map.of())
            );
        }
        evidence.put(
            "placement_quality_score",
            tacticScoreComponents.getOrDefault(
                "placement_quality_score",
                tacticScoreComponents.get("placement_target_quality")
            )
        );
        evidence.put(
            "combined_placement_quality_score",
            tacticScoreComponents.getOrDefault(
                "combined_placement_quality_score",
                tacticScoreComponents.get("placement_quality_score")
            )
        );
        evidence.put(
            "target_placement_quality_score",
            tacticScoreComponents.get("target_placement_quality_score")
        );
        evidence.put(
            "placement_quality_score_scope",
            tacticScoreComponents.getOrDefault("placement_quality_score_scope", "")
        );
        evidence.put(
            "placement_quality_score_units",
            tacticScoreComponents.getOrDefault("placement_quality_score_units", "")
        );
        evidence.put(
            "bel_local_placement_quality_score",
            tacticScoreComponents.get("bel_local_placement_quality_score")
        );
        evidence.put(
            "placement_quality_model",
            tacticScoreComponents.getOrDefault("placement_quality_model", "")
        );
        evidence.put(
            "placement_quality_evidence",
            tacticScoreComponents.getOrDefault("placement_quality_evidence", List.of())
        );
        evidence.put(
            "placement_target_site",
            tacticScoreComponents.getOrDefault("placement_target_site", "")
        );
        evidence.put(
            "placement_target_bel",
            tacticScoreComponents.getOrDefault("placement_target_bel", "")
        );
        evidence.put(
            "placement_site_occupied",
            tacticScoreComponents.getOrDefault("placement_site_occupied", false)
        );
        evidence.put(
            "placement_bel_free",
            tacticScoreComponents.getOrDefault("placement_bel_free", false)
        );
        evidence.put(
            "placement_bucket",
            tacticScoreComponents.getOrDefault("placement_bucket", "")
        );
        evidence.put(
            "placement_rejection_detail",
            tacticScoreComponents.getOrDefault("placement_rejection_detail", "")
        );
        evidence.put(
            "placement_required_site_wires",
            tacticScoreComponents.getOrDefault("placement_required_site_wires", List.of())
        );
        evidence.put(
            "placement_conflicting_site_wires",
            tacticScoreComponents.getOrDefault("placement_conflicting_site_wires", List.of())
        );
        evidence.put(
            "placement_ff_control_set_compatible",
            tacticScoreComponents.getOrDefault("placement_ff_control_set_compatible", false)
        );
        evidence.put(
            "placement_clock_region_compatible",
            tacticScoreComponents.getOrDefault("placement_clock_region_compatible", false)
        );
        evidence.put(
            "placement_boundary_route_cost",
            tacticScoreComponents.getOrDefault("placement_boundary_route_cost", 0.0)
        );
        evidence.put(
            "placement_failure_bucket_counts",
            tacticScoreComponents.getOrDefault("placement_failure_bucket_counts", Map.of())
        );
        evidence.put(
            "placement_proof_bucket_summary",
            tacticScoreComponents.getOrDefault("placement_proof_bucket_summary", Map.of())
        );
        evidence.put(
            "placement_quality_rw_timing_output_estimate_ps",
            tacticScoreComponents.get("rw_timing_output_after_ps")
        );
        evidence.put(
            "boundary_proof_status",
            tacticScoreComponents.getOrDefault("boundary_proof_status", "")
        );
        evidence.put(
            "boundary_repairability",
            tacticScoreComponents.getOrDefault("boundary_repairability", "")
        );
        evidence.put(
            "boundary_route_class",
            tacticScoreComponents.getOrDefault("boundary_route_class", "")
        );
        evidence.put(
            "boundary_rejection_reason",
            tacticScoreComponents.getOrDefault("boundary_rejection_reason", "")
        );
        evidence.put(
            "boundary_site_local_reproducible",
            tacticScoreComponents.getOrDefault("boundary_site_local_reproducible", false)
        );
        evidence.put(
            "boundary_required_site_wires",
            tacticScoreComponents.getOrDefault("boundary_required_site_wires", List.of())
        );
        evidence.put(
            "boundary_conflicting_site_wires",
            tacticScoreComponents.getOrDefault("boundary_conflicting_site_wires", List.of())
        );
        evidence.put(
            "boundary_soft_flags",
            tacticScoreComponents.getOrDefault("boundary_soft_flags", List.of())
        );
        evidence.put(
            "boundary_proof_summary",
            tacticScoreComponents.getOrDefault("boundary_proof_summary", Map.of())
        );
        evidence.put(
            "boundary_proofs",
            tacticScoreComponents.getOrDefault("boundary_proofs", List.of())
        );
        evidence.put(
            "source_suspicion_proof",
            tacticScoreComponents.getOrDefault("source_suspicion_proof", Map.of())
        );
        evidence.put(
            "source_suspicion_original_reason",
            tacticScoreComponents.getOrDefault("source_suspicion_original_reason", "")
        );
        evidence.put(
            "source_suspicion_kind",
            tacticScoreComponents.getOrDefault("source_suspicion_kind", "")
        );
        evidence.put(
            "source_suspicion_structural_status",
            tacticScoreComponents.getOrDefault("source_suspicion_structural_status", "")
        );
        evidence.put(
            "source_suspicion_can_downgrade_to_soft",
            tacticScoreComponents.getOrDefault(
                "source_suspicion_can_downgrade_to_soft",
                false
            )
        );
        evidence.put(
            "source_suspicion_soft_flags",
            tacticScoreComponents.getOrDefault("source_suspicion_soft_flags", List.of())
        );
        evidence.put(
            "source_suspicion_hard_rejection_reason",
            tacticScoreComponents.getOrDefault("source_suspicion_hard_rejection_reason", "")
        );
        evidence.put(
            "source_sink_pin_classes",
            tacticScoreComponents.getOrDefault("source_sink_pin_classes", List.of())
        );
        evidence.put(
            "source_control_pin_sink_count",
            tacticScoreComponents.getOrDefault("source_control_pin_sink_count", 0)
        );
        evidence.put(
            "source_boundary_proof_clean",
            tacticScoreComponents.getOrDefault("source_boundary_proof_clean", false)
        );
        evidence.put(
            "source_broad_control_dominance",
            tacticScoreComponents.getOrDefault("source_broad_control_dominance", false)
        );
        evidence.put(
            "source_protocol_bundle_detected",
            tacticScoreComponents.getOrDefault("source_protocol_bundle_detected", false)
        );
        evidence.put(
            "source_protocol_bundle_split",
            tacticScoreComponents.getOrDefault("source_protocol_bundle_split", false)
        );
        evidence.put(
            "path_impact_proof_kind",
            tacticScoreComponents.getOrDefault("path_impact_proof_kind", "")
        );
        evidence.put(
            "critical_sink_retained",
            tacticScoreComponents.getOrDefault("critical_sink_retained", false)
        );
        evidence.put(
            "load_relief_original_fanout",
            tacticScoreComponents.getOrDefault("load_relief_original_fanout", 0)
        );
        evidence.put(
            "load_relief_retained_critical_branch_fanout",
            tacticScoreComponents.getOrDefault(
                "load_relief_retained_critical_branch_fanout",
                0
            )
        );
        evidence.put(
            "load_relief_moved_branch_fanout",
            tacticScoreComponents.getOrDefault("load_relief_moved_branch_fanout", 0)
        );
        evidence.put(
            "load_relief_fanout_drop",
            tacticScoreComponents.getOrDefault("load_relief_fanout_drop", 0)
        );
        evidence.put(
            "load_relief_original_route_span",
            tacticScoreComponents.getOrDefault("load_relief_original_route_span", 0.0)
        );
        evidence.put(
            "load_relief_retained_branch_span",
            tacticScoreComponents.getOrDefault("load_relief_retained_branch_span", 0.0)
        );
        evidence.put(
            "load_relief_route_span_reduction",
            tacticScoreComponents.getOrDefault("load_relief_route_span_reduction", 0.0)
        );
        evidence.put(
            "load_relief_moved_branch_outlier_score",
            tacticScoreComponents.getOrDefault("load_relief_moved_branch_outlier_score", 0.0)
        );
        evidence.put(
            "load_relief_thresholds",
            tacticScoreComponents.getOrDefault("load_relief_thresholds", Map.of())
        );
        evidence.put(
            "load_relief_boundary_proof_status",
            tacticScoreComponents.getOrDefault("load_relief_boundary_proof_status", "")
        );
        evidence.put(
            "load_relief_soft_flags",
            tacticScoreComponents.getOrDefault("load_relief_soft_flags", List.of())
        );
        evidence.put(
            "load_relief_rejection_reason",
            tacticScoreComponents.getOrDefault("load_relief_rejection_reason", "")
        );
        evidence.put(
            "load_relief_path_impact_evidence",
            tacticScoreComponents.getOrDefault("load_relief_path_impact_evidence", Map.of())
        );
        evidence.put(
            "equivalent_driver_post_rewire_sandbox_enabled",
            tacticScoreComponents.getOrDefault(
                "equivalent_driver_post_rewire_sandbox_enabled",
                false
            )
        );
        evidence.put(
            "equivalent_driver_sandbox_status",
            tacticScoreComponents.getOrDefault("equivalent_driver_sandbox_status", "")
        );
        evidence.put(
            "equivalent_driver_sandbox_status_reason",
            tacticScoreComponents.getOrDefault("equivalent_driver_sandbox_status_reason", "")
        );
        evidence.put(
            "equivalent_driver_sandbox_route_status",
            tacticScoreComponents.getOrDefault("equivalent_driver_sandbox_route_status", "")
        );
        evidence.put(
            "equivalent_driver_sandbox_route_diagnostics",
            tacticScoreComponents.getOrDefault("equivalent_driver_sandbox_route_diagnostics", Map.of())
        );
        evidence.put(
            "equivalent_driver_sandbox_route_repair",
            tacticScoreComponents.getOrDefault("equivalent_driver_sandbox_route_repair", Map.of())
        );
        evidence.put(
            "equivalent_driver_sandbox_selected_unrouted_pin_count_before",
            tacticScoreComponents.getOrDefault(
                "equivalent_driver_sandbox_selected_unrouted_pin_count_before",
                0
            )
        );
        evidence.put(
            "equivalent_driver_sandbox_selected_unrouted_pin_count_after",
            tacticScoreComponents.getOrDefault(
                "equivalent_driver_sandbox_selected_unrouted_pin_count_after",
                0
            )
        );
        evidence.put(
            "equivalent_driver_sandbox_regression_detected",
            tacticScoreComponents.getOrDefault(
                "equivalent_driver_sandbox_regression_detected",
                false
            )
        );
        evidence.put(
            "equivalent_driver_sandbox_effective_benefit_ps",
            tacticScoreComponents.get("equivalent_driver_sandbox_effective_benefit_ps")
        );
        evidence.put(
            "equivalent_driver_sandbox_worst_moved_sink_benefit_ps",
            tacticScoreComponents.get("equivalent_driver_sandbox_worst_moved_sink_benefit_ps")
        );
        evidence.put(
            "equivalent_driver_sandbox_worst_moved_sink",
            tacticScoreComponents.getOrDefault("equivalent_driver_sandbox_worst_moved_sink", "")
        );
        evidence.put(
            "equivalent_driver_sandbox_moved_sink_regression_ps",
            tacticScoreComponents.get("equivalent_driver_sandbox_moved_sink_regression_ps")
        );
        evidence.put(
            "equivalent_driver_sandbox_effective_benefit_formula",
            tacticScoreComponents.getOrDefault(
                "equivalent_driver_sandbox_effective_benefit_formula",
                ""
            )
        );
        evidence.put(
            "equivalent_driver_sandbox_affected_nets",
            tacticScoreComponents.getOrDefault("equivalent_driver_sandbox_affected_nets", List.of())
        );
        evidence.put(
            "equivalent_driver_sandbox_affected_net_diagnostics",
            tacticScoreComponents.getOrDefault(
                "equivalent_driver_sandbox_affected_net_diagnostics",
                List.of()
            )
        );
        evidence.put(
            "equivalent_driver_sandbox_route_exception_class",
            tacticScoreComponents.getOrDefault("equivalent_driver_sandbox_route_exception_class", "")
        );
        evidence.put(
            "equivalent_driver_sandbox_route_exception_message",
            tacticScoreComponents.getOrDefault("equivalent_driver_sandbox_route_exception_message", "")
        );
        evidence.put(
            "equivalent_driver_sandbox_route_exception_cause",
            tacticScoreComponents.getOrDefault("equivalent_driver_sandbox_route_exception_cause", "")
        );
        evidence.put(
            "equivalent_driver_sandbox_candidate_checked",
            tacticScoreComponents.getOrDefault("equivalent_driver_sandbox_candidate_checked", false)
        );
        evidence.put(
            "equivalent_driver_pre_sandbox_evidence",
            tacticScoreComponents.getOrDefault("equivalent_driver_pre_sandbox_evidence", Map.of())
        );
        evidence.put(
            "equivalent_driver_pre_sandbox_planner_score_diagnostic",
            tacticScoreComponents.getOrDefault(
                "equivalent_driver_pre_sandbox_planner_score_diagnostic",
                null
            )
        );
        evidence.put(
            "equivalent_driver_pre_sandbox_confidence",
            tacticScoreComponents.getOrDefault("equivalent_driver_pre_sandbox_confidence", "")
        );
        evidence.put(
            "equivalent_driver_selected_net",
            tacticScoreComponents.getOrDefault("equivalent_driver_selected_net", "")
        );
        evidence.put(
            "equivalent_driver_selected_net_route_status",
            tacticScoreComponents.getOrDefault("equivalent_driver_selected_net_route_status", "")
        );
        evidence.put(
            "equivalent_driver_selected_net_source_count",
            tacticScoreComponents.getOrDefault("equivalent_driver_selected_net_source_count", 0)
        );
        evidence.put(
            "equivalent_driver_selected_net_sink_count",
            tacticScoreComponents.getOrDefault("equivalent_driver_selected_net_sink_count", 0)
        );
        evidence.put(
            "equivalent_driver_selected_net_pip_count",
            tacticScoreComponents.getOrDefault("equivalent_driver_selected_net_pip_count", 0)
        );
        evidence.put(
            "equivalent_driver_selected_net_existing_sink_count",
            tacticScoreComponents.getOrDefault(
                "equivalent_driver_selected_net_existing_sink_count",
                0
            )
        );
        evidence.put(
            "equivalent_driver_selected_net_post_move_sink_count",
            tacticScoreComponents.getOrDefault(
                "equivalent_driver_selected_net_post_move_sink_count",
                0
            )
        );
        evidence.put(
            "equivalent_driver_selected_net_critical_path_touch_count",
            tacticScoreComponents.getOrDefault(
                "equivalent_driver_selected_net_critical_path_touch_count",
                0
            )
        );
        evidence.put(
            "equivalent_driver_selected_net_route_footprint_span",
            tacticScoreComponents.getOrDefault(
                "equivalent_driver_selected_net_route_footprint_span",
                0.0
            )
        );
        evidence.put(
            "equivalent_driver_selected_net_post_move_route_footprint_span",
            tacticScoreComponents.getOrDefault(
                "equivalent_driver_selected_net_post_move_route_footprint_span",
                0.0
            )
        );
        evidence.put(
            "equivalent_driver_selected_net_route_footprint_growth",
            tacticScoreComponents.getOrDefault(
                "equivalent_driver_selected_net_route_footprint_growth",
                0.0
            )
        );
        evidence.put(
            "equivalent_driver_moved_sink_outside_selected_net_footprint_count",
            tacticScoreComponents.getOrDefault(
                "equivalent_driver_moved_sink_outside_selected_net_footprint_count",
                0
            )
        );
        evidence.put(
            "equivalent_driver_destination_burden_ordering_evidence",
            tacticScoreComponents.getOrDefault(
                "equivalent_driver_destination_burden_ordering_evidence",
                Map.of()
            )
        );
        evidence.put(
            "equivalent_driver_destination_victim_evidence",
            tacticScoreComponents.getOrDefault(
                "equivalent_driver_destination_victim_evidence",
                Map.of()
            )
        );
        evidence.put(
            "equivalent_driver_destination_victim_regression_status",
            tacticScoreComponents.getOrDefault(
                "equivalent_driver_destination_victim_regression_status",
                ""
            )
        );
        evidence.put(
            "equivalent_driver_current_wiring_candidate_present",
            tacticScoreComponents.getOrDefault(
                "equivalent_driver_current_wiring_candidate_present",
                false
            )
        );
        evidence.put(
            "equivalent_driver_current_wiring_candidate_won",
            tacticScoreComponents.getOrDefault(
                "equivalent_driver_current_wiring_candidate_won",
                false
            )
        );
        evidence.put(
            "equivalent_driver_current_wiring_candidate_decision",
            tacticScoreComponents.getOrDefault(
                "equivalent_driver_current_wiring_candidate_decision",
                ""
            )
        );
        evidence.put(
            "equivalent_driver_current_wiring_timing_baseline_present",
            tacticScoreComponents.getOrDefault(
                "equivalent_driver_current_wiring_timing_baseline_present",
                false
            )
        );
        evidence.put(
            "equivalent_driver_current_wiring_timing_baseline_score",
            tacticScoreComponents.getOrDefault("equivalent_driver_current_wiring_timing_baseline_score", 0.0)
        );
        evidence.put(
            "equivalent_driver_current_wiring_timing_baseline_policy",
            tacticScoreComponents.getOrDefault("equivalent_driver_current_wiring_timing_baseline_policy", "")
        );
        evidence.put(
            "equivalent_driver_current_wiring_timing_baseline_comparison_status",
            tacticScoreComponents.getOrDefault(
                "equivalent_driver_current_wiring_timing_baseline_comparison_status",
                ""
            )
        );
        evidence.put(
            "equivalent_driver_current_wiring_timing_baseline_candidate_beats",
            tacticScoreComponents.getOrDefault(
                "equivalent_driver_current_wiring_timing_baseline_candidate_beats",
                false
            )
        );
        evidence.put(
            "equivalent_driver_current_wiring_timing_baseline_candidate_ordering_score",
            tacticScoreComponents.getOrDefault(
                "equivalent_driver_current_wiring_timing_baseline_candidate_ordering_score",
                null
            )
        );
        evidence.put(
            "equivalent_driver_current_wiring_timing_baseline_candidate_effective_benefit_ps",
            tacticScoreComponents.getOrDefault(
                "equivalent_driver_current_wiring_timing_baseline_candidate_effective_benefit_ps",
                null
            )
        );
        evidence.put(
            "equivalent_driver_current_wiring_timing_baseline_pruned",
            tacticScoreComponents.getOrDefault(
                "equivalent_driver_current_wiring_timing_baseline_pruned",
                false
            )
        );
        evidence.put(
            "equivalent_driver_current_wiring_timing_baseline_prune_reason",
            tacticScoreComponents.getOrDefault(
                "equivalent_driver_current_wiring_timing_baseline_prune_reason",
                ""
            )
        );
        evidence.put(
            "equivalent_driver_current_wiring_candidate_pre_sandbox_rank",
            tacticScoreComponents.getOrDefault(
                "equivalent_driver_current_wiring_candidate_pre_sandbox_rank",
                0
            )
        );
        evidence.put(
            "equivalent_driver_current_wiring_candidate_pre_sandbox_ranked_count",
            tacticScoreComponents.getOrDefault(
                "equivalent_driver_current_wiring_candidate_pre_sandbox_ranked_count",
                0
            )
        );
        evidence.put(
            "equivalent_driver_pre_sandbox_candidate_rank",
            tacticScoreComponents.getOrDefault("equivalent_driver_pre_sandbox_candidate_rank", 0)
        );
        evidence.put(
            "equivalent_driver_pre_sandbox_ranked_candidate_count",
            tacticScoreComponents.getOrDefault("equivalent_driver_pre_sandbox_ranked_candidate_count", 0)
        );
        evidence.put(
            "equivalent_driver_pre_sandbox_ranked_candidate_trace",
            tacticScoreComponents.getOrDefault(
                "equivalent_driver_pre_sandbox_ranked_candidate_trace",
                List.of()
            )
        );
        evidence.put(
            "equivalent_driver_affected_net_source_count",
            tacticScoreComponents.getOrDefault("equivalent_driver_affected_net_source_count", 0)
        );
        evidence.put(
            "equivalent_driver_affected_net_sink_count",
            tacticScoreComponents.getOrDefault("equivalent_driver_affected_net_sink_count", 0)
        );
        evidence.put(
            "equivalent_driver_retained_sink_count",
            tacticScoreComponents.getOrDefault("equivalent_driver_retained_sink_count", 0)
        );
        evidence.put(
            "equivalent_driver_expected_worst_moved_sink_delta",
            tacticScoreComponents.getOrDefault("equivalent_driver_expected_worst_moved_sink_delta", null)
        );
        evidence.put(
            "equivalent_driver_expected_average_moved_sink_delta",
            tacticScoreComponents.getOrDefault("equivalent_driver_expected_average_moved_sink_delta", null)
        );
        evidence.put(
            "equivalent_driver_proof_source",
            tacticScoreComponents.getOrDefault("equivalent_driver_proof_source", "")
        );
        evidence.put(
            "equivalent_driver_partition_cap_reason",
            tacticScoreComponents.getOrDefault("equivalent_driver_partition_cap_reason", "")
        );
        evidence.put(
            "equivalent_driver_sandbox_policy",
            tacticScoreComponents.getOrDefault("equivalent_driver_sandbox_policy", "")
        );
        evidence.put(
            "equivalent_driver_sandbox_candidate_rank",
            tacticScoreComponents.getOrDefault("equivalent_driver_sandbox_candidate_rank", 0)
        );
        evidence.put(
            "equivalent_driver_pruned_after_sandbox",
            tacticScoreComponents.getOrDefault("equivalent_driver_pruned_after_sandbox", false)
        );
        evidence.put(
            "equivalent_driver_prune_reason",
            tacticScoreComponents.getOrDefault("equivalent_driver_prune_reason", "")
        );
        evidence.put(
            "equivalent_driver_sandbox_confidence_required",
            tacticScoreComponents.getOrDefault("equivalent_driver_sandbox_confidence_required", false)
        );
        evidence.put(
            "equivalent_driver_sandbox_confidence_status",
            tacticScoreComponents.getOrDefault("equivalent_driver_sandbox_confidence_status", "")
        );
        evidence.put(
            "equivalent_driver_sandbox_confidence_failure",
            tacticScoreComponents.getOrDefault("equivalent_driver_sandbox_confidence_failure", false)
        );
        evidence.put(
            "equivalent_driver_sandbox_confidence_failure_kind",
            tacticScoreComponents.getOrDefault("equivalent_driver_sandbox_confidence_failure_kind", "")
        );
        evidence.put(
            "equivalent_driver_sandbox_confidence_failure_reason",
            tacticScoreComponents.getOrDefault("equivalent_driver_sandbox_confidence_failure_reason", "")
        );
        evidence.put(
            "equivalent_driver_sandbox_confidence_failure_message",
            tacticScoreComponents.getOrDefault("equivalent_driver_sandbox_confidence_failure_message", "")
        );
        evidence.put(
            "equivalent_driver_sandbox_pruned",
            tacticScoreComponents.getOrDefault("equivalent_driver_sandbox_pruned", false)
        );
        evidence.put(
            "equivalent_driver_sandbox_prune_reason",
            tacticScoreComponents.getOrDefault("equivalent_driver_sandbox_prune_reason", "")
        );
        evidence.put(
            "equivalent_driver_sandbox_pruned_index",
            tacticScoreComponents.getOrDefault("equivalent_driver_sandbox_pruned_index", 0)
        );
        evidence.put(
            "equivalent_driver_sandbox_leader_evidence",
            tacticScoreComponents.getOrDefault("equivalent_driver_sandbox_leader_evidence", Map.of())
        );
        for (String key : STRUCTURAL_ROOT_DIAGNOSTIC_KEYS) {
            if (tacticScoreComponents.containsKey(key)) {
                evidence.put(key, tacticScoreComponents.get(key));
            }
        }
        return evidence;
    }

    public static String placementTieBreaker(
        Collection<ReplicationModels.PlacementTarget> targets
    ) {
        if (targets == null || targets.isEmpty()) {
            return "";
        }
        List<String> keys = new ArrayList<>();
        for (ReplicationModels.PlacementTarget target : targets) {
            if (target == null) {
                continue;
            }
            keys.add(
                stringOrEmpty(target.replicaId)
                    + "@"
                    + stringOrEmpty(target.placementKey())
                    + "@"
                    + stringOrEmpty(target.sourceCell)
                    + "@"
                    + stringOrEmpty(target.coneCopyId)
                    + "@"
                    + stringOrEmpty(target.coneCellId)
            );
        }
        keys.sort(String::compareTo);
        return String.join(",", keys);
    }

    public static List<ReplicationCandidateEnvelope> ranked(
        Collection<ReplicationCandidateEnvelope> envelopes
    ) {
        List<ReplicationCandidateEnvelope> ranked = new ArrayList<>();
        if (envelopes == null) {
            return ranked;
        }
        for (ReplicationCandidateEnvelope envelope : envelopes) {
            if (envelope != null && envelope.isSelectable()) {
                ranked.add(envelope);
            }
        }
        ranked.sort(COMPARATOR);
        return ranked;
    }

    public static String selectPlanJson(
        Collection<ReplicationCandidateEnvelope> envelopes,
        Collection<String> suppressedScopes,
        SuppressedCandidateRecorder suppressedCandidateRecorder
    ) {
        return selectPlanJson(
            envelopes,
            suppressedScopes,
            suppressedCandidateRecorder,
            null
        );
    }

    public static String selectPlanJson(
        Collection<ReplicationCandidateEnvelope> envelopes,
        Collection<String> suppressedScopes,
        SuppressedCandidateRecorder suppressedCandidateRecorder,
        PrunedCandidateRecorder prunedCandidateRecorder
    ) {
        return selectPlanJson(
            envelopes,
            suppressedScopes,
            suppressedCandidateRecorder,
            prunedCandidateRecorder,
            SandboxSelectionContext.disabled()
        );
    }

    public static String selectPlanJson(
        Collection<ReplicationCandidateEnvelope> envelopes,
        Collection<String> suppressedScopes,
        SuppressedCandidateRecorder suppressedCandidateRecorder,
        PrunedCandidateRecorder prunedCandidateRecorder,
        SandboxSelectionContext sandboxContext
    ) {
        List<EnvelopeStructuralCandidate> structuralCandidates =
            structuralCandidatesForSelection(envelopes);
        List<ClusteredCandidate> rankedCandidates = StructuralRanker.rankGlobally(
            clusteredCandidates(structuralCandidates)
        );
        FinalConsiderationSetBuilder.Result considerationSet =
            FinalConsiderationSetBuilder.fromCandidates(rankedCandidates).build(rankedCandidates);
        Map<String, ReplicationCandidateEnvelope> envelopesByCandidateId =
            envelopesByCandidateId(structuralCandidates);
        Map<String, Object> selectionCounters = structuralSelectionCounters(
            envelopes,
            rankedCandidates,
            considerationSet
        );
        SandboxSelectionContext context = sandboxContext == null
            ? SandboxSelectionContext.disabled()
            : sandboxContext;
        if (context.enabled()) {
            return selectPlanJsonWithSandbox(
                rankedCandidates,
                considerationSet,
                envelopesByCandidateId,
                selectionCounters,
                suppressedScopes,
                suppressedCandidateRecorder,
                prunedCandidateRecorder,
                context
            );
        }
        int rank = 0;
        for (ClusteredCandidate candidate : rankedCandidates) {
            rank++;
            ReplicationCandidateEnvelope envelope = envelopesByCandidateId.get(candidate.candidateId());
            if (envelope == null) {
                continue;
            }
            envelope.attachStructuralSelectionDiagnostics(
                rankedStructuralCandidateSummary(rankedCandidates, rank),
                considerationSet,
                selectionCounters,
                rank
            );
            envelope.attachSandboxSelectionDiagnostics(
                false,
                context.workerCount(),
                considerationSet.candidates().size(),
                null,
                candidate.candidateId(),
                "",
                ""
            );
            String planJson = candidate.buildPlanJson(rank, rankedCandidates.size());
            String scopeDigest = optionalStringField(planJson, "scope_digest");
            if (suppressedScopes != null && suppressedScopes.contains(scopeDigest)) {
                if (suppressedCandidateRecorder != null) {
                    suppressedCandidateRecorder.record(envelope, scopeDigest);
                }
                continue;
            }
            return envelope.withStructuralRootDiagnostics(planJson);
        }
        return "";
    }

    private static String selectPlanJsonWithSandbox(
        List<ClusteredCandidate> rankedCandidates,
        FinalConsiderationSetBuilder.Result considerationSet,
        Map<String, ReplicationCandidateEnvelope> envelopesByCandidateId,
        Map<String, Object> selectionCounters,
        Collection<String> suppressedScopes,
        SuppressedCandidateRecorder suppressedCandidateRecorder,
        PrunedCandidateRecorder prunedCandidateRecorder,
        SandboxSelectionContext context
    ) {
        Map<String, Integer> rankByCandidateId = rankedRankByCandidateId(rankedCandidates);
        Map<String, CandidateSandboxPlan> sandboxPlansById = new LinkedHashMap<>();
        List<SandboxEditPlan> editPlans = new ArrayList<>();
        Set<String> editPlanOperationKeys = new LinkedHashSet<>();
        ReplicationCandidateEnvelope structuralLeaderEnvelope = leaderEnvelope(
            rankedCandidates,
            envelopesByCandidateId
        );
        for (ClusteredCandidate candidate : considerationSet.candidates()) {
            ReplicationCandidateEnvelope envelope = envelopesByCandidateId.get(candidate.candidateId());
            if (envelope == null) {
                continue;
            }
            int rank = rankByCandidateId.getOrDefault(candidate.candidateId(), 0);
            if (rank <= 0) {
                continue;
            }
            envelope.attachStructuralSelectionDiagnostics(
                rankedStructuralCandidateSummary(rankedCandidates, rank),
                considerationSet,
                selectionCounters,
                rank
            );
            String planJson = candidate.buildPlanJson(rank, rankedCandidates.size());
            String scopeDigest = optionalStringField(planJson, "scope_digest");
            if (suppressedScopes != null && suppressedScopes.contains(scopeDigest)) {
                if (suppressedCandidateRecorder != null) {
                    suppressedCandidateRecorder.record(envelope, scopeDigest);
                }
                continue;
            }
            try {
                SandboxEditPlan editPlan = SandboxPlanLowering.fromPlanJson(
                    planJson,
                    candidate.candidateId()
                );
                String operationKey = sandboxEditPlanOperationKey(editPlan);
                if (!editPlanOperationKeys.add(operationKey)) {
                    continue;
                }
                editPlans.add(editPlan);
                sandboxPlansById.put(
                    candidate.candidateId(),
                    new CandidateSandboxPlan(candidate, envelope, rank, planJson)
                );
            } catch (RuntimeException exc) {
                return failSandboxInfrastructure(
                    structuralLeaderEnvelope == null ? envelope : structuralLeaderEnvelope,
                    context,
                    considerationSet,
                    prunedCandidateRecorder,
                    null,
                    exc.getClass().getName(),
                    exc.getMessage() == null ? "" : exc.getMessage()
                );
            }
        }
        SandboxResult result = new SandboxRunner().run(
            new SandboxRequest(context.originalDcp(), editPlans, context.workerCount())
        );
        SandboxMeasurement original = result.originalNoopMeasurement();
        if (
            !SandboxResult.STATUS_OK.equals(result.status())
                || original == null
                || !original.completeAndRouted()
        ) {
            String exceptionClass = !result.exceptionClass().isEmpty()
                ? result.exceptionClass()
                : original == null ? "missing_original_noop_measurement" : original.exceptionClass();
            String exceptionMessage = !result.exceptionMessage().isEmpty()
                ? result.exceptionMessage()
                : original == null
                    ? "sandbox original_noop measurement is missing"
                    : original.exceptionMessage();
            return failSandboxInfrastructure(
                structuralLeaderEnvelope,
                context,
                considerationSet,
                prunedCandidateRecorder,
                result,
                exceptionClass,
                exceptionMessage
            );
        }
        if (!hasCompleteEditedCandidate(result)) {
            return failSandboxInfrastructure(
                structuralLeaderEnvelope,
                context,
                considerationSet,
                prunedCandidateRecorder,
                result,
                "no_complete_sandbox_edit_measurement",
                "sandbox did not complete apply/route/timing for any edited candidate"
            );
        }
        if (result.originalNoopWon()) {
            if (structuralLeaderEnvelope != null) {
                structuralLeaderEnvelope.attachSandboxSelectionDiagnostics(
                    true,
                    context.workerCount(),
                    editPlans.size(),
                    result,
                    result.selectedCandidateId(),
                    CLUSTERED_SANDBOX_ORIGINAL_NOOP_WINS,
                    "planner_confidence_noop_winner"
                );
                if (prunedCandidateRecorder != null) {
                    prunedCandidateRecorder.record(
                        structuralLeaderEnvelope,
                        CLUSTERED_SANDBOX_ORIGINAL_NOOP_WINS
                    );
                }
            }
            return "";
        }
        CandidateSandboxPlan selected = sandboxPlansById.get(result.selectedCandidateId());
        if (selected == null) {
            return failSandboxInfrastructure(
                structuralLeaderEnvelope,
                context,
                considerationSet,
                prunedCandidateRecorder,
                result,
                "missing_sandbox_winner_candidate",
                "sandbox winner does not match a final consideration candidate: "
                    + result.selectedCandidateId()
            );
        }
        selected.envelope.attachStructuralSelectionDiagnostics(
            rankedStructuralCandidateSummary(rankedCandidates, selected.rank),
            considerationSet,
            selectionCounters,
            selected.rank
        );
        selected.envelope.attachSandboxSelectionDiagnostics(
            true,
            context.workerCount(),
            editPlans.size(),
            result,
            result.selectedCandidateId(),
            "",
            ""
        );
        return selected.envelope.withStructuralRootDiagnostics(selected.planJson);
    }

    private static boolean hasCompleteEditedCandidate(SandboxResult result) {
        if (result == null) {
            return false;
        }
        for (SandboxMeasurement measurement : result.measurements()) {
            if (!measurement.originalNoop() && measurement.completeAndRouted()) {
                return true;
            }
        }
        return false;
    }

    private static String sandboxEditPlanOperationKey(SandboxEditPlan plan) {
        if (plan == null) {
            return "";
        }
        return "clones="
            + plan.cellClones()
            + "|placements="
            + plan.cellPlacements()
            + "|disconnects="
            + plan.pinDisconnects()
            + "|connects="
            + plan.pinConnects()
            + "|sink_moves="
            + plan.sinkMoves()
            + "|net_creates="
            + plan.netCreates()
            + "|net_unroutes="
            + plan.netUnroutes()
            + "|fanout_cuts="
            + plan.netFanoutCuts()
            + "|repair="
            + plan.repairScope();
    }

    private static String failSandboxInfrastructure(
        ReplicationCandidateEnvelope envelope,
        SandboxSelectionContext context,
        FinalConsiderationSetBuilder.Result considerationSet,
        PrunedCandidateRecorder prunedCandidateRecorder,
        SandboxResult result,
        String exceptionClass,
        String exceptionMessage
    ) {
        if (envelope != null) {
            SandboxResult failure = result == null
                ? SandboxResult.failed(exceptionClass, exceptionMessage)
                : result;
            envelope.attachSandboxSelectionDiagnostics(
                true,
                context == null ? 1 : context.workerCount(),
                considerationSet == null ? 0 : considerationSet.candidates().size(),
                failure,
                "original_noop",
                CLUSTERED_SANDBOX_INFRASTRUCTURE_FAILURE,
                "infrastructure_failure"
            );
            if (prunedCandidateRecorder != null) {
                prunedCandidateRecorder.record(
                    envelope,
                    CLUSTERED_SANDBOX_INFRASTRUCTURE_FAILURE
                );
            }
        }
        return "";
    }

    private static Map<String, Integer> rankedRankByCandidateId(
        List<ClusteredCandidate> rankedCandidates
    ) {
        Map<String, Integer> ranks = new LinkedHashMap<>();
        if (rankedCandidates == null) {
            return ranks;
        }
        for (int index = 0; index < rankedCandidates.size(); index++) {
            ranks.putIfAbsent(rankedCandidates.get(index).candidateId(), index + 1);
        }
        return ranks;
    }

    private static ReplicationCandidateEnvelope leaderEnvelope(
        List<ClusteredCandidate> rankedCandidates,
        Map<String, ReplicationCandidateEnvelope> envelopesByCandidateId
    ) {
        if (rankedCandidates == null || rankedCandidates.isEmpty()) {
            return null;
        }
        return envelopesByCandidateId.get(rankedCandidates.get(0).candidateId());
    }

    private static List<EnvelopeStructuralCandidate> structuralCandidatesForSelection(
        Collection<ReplicationCandidateEnvelope> envelopes
    ) {
        List<EnvelopeStructuralCandidate> candidates = new ArrayList<>();
        if (envelopes == null) {
            return candidates;
        }
        for (ReplicationCandidateEnvelope envelope : envelopes) {
            if (envelope == null) {
                continue;
            }
            ClusteredCandidate candidate = envelope.toStructuralClusteredCandidate();
            if (candidate.rankable()) {
                candidates.add(new EnvelopeStructuralCandidate(envelope, candidate));
            }
        }
        return candidates;
    }

    private static List<ClusteredCandidate> clusteredCandidates(
        List<EnvelopeStructuralCandidate> structuralCandidates
    ) {
        List<ClusteredCandidate> candidates = new ArrayList<>();
        if (structuralCandidates == null) {
            return candidates;
        }
        for (EnvelopeStructuralCandidate item : structuralCandidates) {
            if (item != null && item.candidate != null) {
                candidates.add(item.candidate);
            }
        }
        return candidates;
    }

    private static Map<String, ReplicationCandidateEnvelope> envelopesByCandidateId(
        List<EnvelopeStructuralCandidate> structuralCandidates
    ) {
        Map<String, ReplicationCandidateEnvelope> byId = new LinkedHashMap<>();
        if (structuralCandidates == null) {
            return byId;
        }
        for (EnvelopeStructuralCandidate item : structuralCandidates) {
            if (item == null || item.candidate == null || item.envelope == null) {
                continue;
            }
            byId.putIfAbsent(item.candidate.candidateId(), item.envelope);
        }
        return byId;
    }

    private static Map<String, Object> structuralSelectionCounters(
        Collection<ReplicationCandidateEnvelope> envelopes,
        List<ClusteredCandidate> rankedCandidates,
        FinalConsiderationSetBuilder.Result considerationSet
    ) {
        Map<String, Object> counters = new LinkedHashMap<>();
        Map<String, Integer> generatedByTactic = new LinkedHashMap<>();
        Map<String, Integer> hardRejectByTactic = new LinkedHashMap<>();
        Map<String, Integer> selectableByTactic = new LinkedHashMap<>();
        int totalGenerated = 0;
        int totalHardReject = 0;
        if (envelopes != null) {
            for (ReplicationCandidateEnvelope envelope : envelopes) {
                if (envelope == null) {
                    continue;
                }
                totalGenerated++;
                increment(generatedByTactic, envelope.replicationType);
                if (ReplicationModels.PlannerAdmissionTier.HARD_REJECT.name().equals(envelope.admissionTier)) {
                    totalHardReject++;
                    increment(hardRejectByTactic, envelope.replicationType);
                }
            }
        }
        if (rankedCandidates != null) {
            for (ClusteredCandidate candidate : rankedCandidates) {
                if (candidate != null) {
                    increment(selectableByTactic, candidate.tactic().replicationType());
                }
            }
        }
        counters.put("summary_schema", "structural_candidate_counters_v1");
        counters.put("generated_per_tactic", generatedByTactic);
        counters.put("hard_rejects_per_tactic", hardRejectByTactic);
        counters.put("selectable_per_tactic", selectableByTactic);
        counters.put("total_generated_candidates", totalGenerated);
        counters.put("total_hard_reject_candidates", totalHardReject);
        counters.put(
            "total_selectable_candidates",
            rankedCandidates == null ? 0 : rankedCandidates.size()
        );
        counters.put("ranker_policy", StructuralRanker.POLICY);
        counters.put("ranker_score_units", "structural_tuple_no_scalar_score");
        counters.put(
            "ranker_primary_signal",
            "structural_impact_source_relief_added_burden_edit_size"
        );
        counters.put(
            "vivado_attempt_policy",
            "first_non_suppressed_structural_candidate_only"
        );
        counters.put(
            "planned_vivado_attempts_from_ranker",
            rankedCandidates == null || rankedCandidates.isEmpty() ? 0 : 1
        );
        counters.put(
            "final_consideration_global_cap",
            considerationSet == null ? 0 : considerationSet.globalConsiderationCap()
        );
        counters.put(
            "final_consideration_pruned_count",
            considerationSet == null ? 0 : considerationSet.prunedCount()
        );
        counters.put("timing_model_used_for_rank", false);
        counters.put("proof_completeness_used_for_rank", false);
        counters.put("sandbox_confidence_used_for_rank", false);
        return counters;
    }

    private static List<Map<String, Object>> rankedStructuralCandidateSummary(
        List<ClusteredCandidate> ranked,
        int finalSelectedRank
    ) {
        List<Map<String, Object>> summary = new ArrayList<>();
        if (ranked == null || ranked.isEmpty()) {
            return summary;
        }
        int limit = Math.min(CROSS_TACTIC_RANKED_SUMMARY_LIMIT, ranked.size());
        for (int index = 0; index < limit; index++) {
            summary.add(structuralCandidateSummaryItem(ranked.get(index), index + 1, finalSelectedRank));
        }
        if (finalSelectedRank > limit && finalSelectedRank <= ranked.size()) {
            Map<String, Object> selected = structuralCandidateSummaryItem(
                ranked.get(finalSelectedRank - 1),
                finalSelectedRank,
                finalSelectedRank
            );
            selected.put("outside_top_summary", true);
            summary.add(selected);
        }
        return summary;
    }

    private static Map<String, Object> structuralCandidateSummaryItem(
        ClusteredCandidate candidate,
        int rank,
        int finalSelectedRank
    ) {
        Map<String, Object> item = FinalConsiderationSetBuilder.Result.compactCandidateSummary(
            candidate
        );
        item.put("rank", rank);
        item.put("selected", rank == finalSelectedRank);
        item.put("candidate_summary_schema", "bounded_structural_ranked_candidate_summary_v1");
        return item;
    }

    private static EquivalentDriverSandboxPruneResult applyEquivalentDriverSandboxPrune(
        Collection<ReplicationCandidateEnvelope> envelopes,
        List<ReplicationCandidateEnvelope> ranked,
        PrunedCandidateRecorder prunedCandidateRecorder
    ) {
        if (ranked == null || ranked.isEmpty()) {
            return new EquivalentDriverSandboxPruneResult(ranked, false, 0);
        }
        ReplicationCandidateEnvelope leader = ranked.get(0);
        if (!EQUIVALENT_DRIVER_REWIRE.equals(leader.replicationType)) {
            return new EquivalentDriverSandboxPruneResult(ranked, false, 0);
        }
        leader.tacticScoreComponents.put("equivalent_driver_sandbox_candidate_checked", true);
        leader.tacticScoreComponents.put("equivalent_driver_sandbox_candidate_rank", 1);
        leader.tacticScoreComponents.put(
            "equivalent_driver_sandbox_policy",
            "fixed_one_top_ranked_equivalent_driver_candidate_v1"
        );
        leader.tacticScoreComponents.put("cross_tactic_rank_before_sandbox", 1);
        boolean sandboxEnabled = booleanComponent(
            leader.tacticScoreComponents,
            "equivalent_driver_post_rewire_sandbox_enabled",
            false
        );
        leader.tacticScoreComponents.put(
            "equivalent_driver_sandbox_confidence_required",
            sandboxEnabled
        );
        if (sandboxEnabled && leader.equivalentDriverSandboxDeferred()) {
            leader.forceEquivalentDriverSandboxTimingForLeader();
        }
        String sandboxStatus = stringComponent(
            leader.tacticScoreComponents,
            "equivalent_driver_sandbox_status"
        );
        boolean regressionDetected = booleanComponent(
            leader.tacticScoreComponents,
            "equivalent_driver_sandbox_regression_detected",
            false
        );
        boolean sandboxComplete = TimingEstimateModels.MODEL_STATUS_COMPLETE.equals(sandboxStatus);
        leader.tacticScoreComponents.put(
            "equivalent_driver_sandbox_confidence_status",
            !sandboxEnabled
                ? "disabled"
                : sandboxComplete
                ? TimingEstimateModels.MODEL_STATUS_COMPLETE
                : "missing_complete_sandbox_evidence"
        );
        if (sandboxEnabled && sandboxComplete && regressionDetected) {
            String pruneReason = EQUIVALENT_DRIVER_SANDBOX_REGRESSION;
            String pruneMessage =
                "top equivalent-driver post-rewire sandbox timing showed no effective improvement";
            return pruneEquivalentDriverCandidates(
                envelopes,
                ranked,
                leader,
                pruneReason,
                pruneMessage,
                prunedCandidateRecorder
            );
        }

        if (sandboxEnabled && !sandboxComplete) {
            String pruneReason = EQUIVALENT_DRIVER_SANDBOX_CONFIDENCE_INCOMPLETE;
            String sandboxReason = stringComponent(
                leader.tacticScoreComponents,
                "equivalent_driver_sandbox_status_reason"
            );
            String pruneMessage =
                "top equivalent-driver post-rewire sandbox timing was not complete"
                    + sandboxStatusMessage(sandboxStatus, sandboxReason)
                    + "; pruning equivalent-driver tactic for this planning pass";
            leader.tacticScoreComponents.put("equivalent_driver_sandbox_confidence_failure", true);
            leader.tacticScoreComponents.put(
                "equivalent_driver_sandbox_confidence_failure_kind",
                "planner_rank_confidence"
            );
            leader.tacticScoreComponents.put(
                "equivalent_driver_sandbox_confidence_failure_reason",
                pruneReason
            );
            leader.tacticScoreComponents.put(
                "equivalent_driver_sandbox_confidence_failure_message",
                pruneMessage
            );
            return pruneEquivalentDriverCandidates(
                envelopes,
                ranked,
                leader,
                pruneReason,
                pruneMessage,
                prunedCandidateRecorder
            );
        }
        leader.tacticScoreComponents.put("equivalent_driver_sandbox_confidence_failure", false);
        leader.tacticScoreComponents.put(
            "equivalent_driver_sandbox_pruned_all_equivalent_driver_candidates",
            false
        );
        leader.tacticScoreComponents.put(
            "equivalent_driver_sandbox_pruned_equivalent_driver_count",
            0
        );
        leader.tacticScoreComponents.put("cross_tactic_rank_after_sandbox", 1);
        return new EquivalentDriverSandboxPruneResult(ranked, false, 0);
    }

    private static EquivalentDriverCurrentWiringBaselineResult applyEquivalentDriverCurrentWiringTimingBaseline(
        Collection<ReplicationCandidateEnvelope> envelopes,
        PrunedCandidateRecorder prunedCandidateRecorder
    ) {
        int prunedCount = 0;
        int incompleteConfidenceCount = 0;
        if (envelopes == null) {
            return new EquivalentDriverCurrentWiringBaselineResult(0, 0);
        }
        for (ReplicationCandidateEnvelope envelope : envelopes) {
            if (envelope == null || !EQUIVALENT_DRIVER_REWIRE.equals(envelope.replicationType)) {
                continue;
            }
            envelope.annotateEquivalentDriverCurrentWiringTimingBaseline();
            if (!envelope.isSelectable()) {
                continue;
            }
            EquivalentDriverBaselineComparison comparison =
                envelope.equivalentDriverCurrentWiringTimingBaselineComparison();
            envelope.recordEquivalentDriverCurrentWiringTimingBaselineComparison(comparison);
            if (!comparison.shouldPrune) {
                continue;
            }
            if (comparison.confidenceIncomplete) {
                incompleteConfidenceCount++;
            }
            envelope.markEquivalentDriverCurrentWiringTimingBaselinePruned(
                comparison.pruneReason,
                comparison.message
            );
            prunedCount++;
            if (prunedCandidateRecorder != null) {
                prunedCandidateRecorder.record(envelope, comparison.pruneReason);
            }
        }
        return new EquivalentDriverCurrentWiringBaselineResult(
            prunedCount,
            incompleteConfidenceCount
        );
    }

    private static void markInsufficientRankCandidates(
        Collection<ReplicationCandidateEnvelope> envelopes
    ) {
        if (envelopes == null) {
            return;
        }
        for (ReplicationCandidateEnvelope envelope : envelopes) {
            if (envelope == null || !envelope.shouldAnnotateInsufficientRankScore()) {
                continue;
            }
            envelope.markInsufficientRankScoreEvidence();
        }
    }

    private static String sandboxStatusMessage(String sandboxStatus, String sandboxReason) {
        String status = sandboxStatus == null || sandboxStatus.isEmpty()
            ? "unknown"
            : sandboxStatus;
        String reason = sandboxReason == null || sandboxReason.isEmpty()
            ? ""
            : ", reason=" + sandboxReason;
        return " (status=" + status + reason + ")";
    }

    private static EquivalentDriverSandboxPruneResult pruneEquivalentDriverCandidates(
        Collection<ReplicationCandidateEnvelope> envelopes,
        List<ReplicationCandidateEnvelope> ranked,
        ReplicationCandidateEnvelope leader,
        String pruneReason,
        String pruneMessage,
        PrunedCandidateRecorder prunedCandidateRecorder
    ) {
        int prunedCount = 0;
        if (envelopes != null) {
            for (ReplicationCandidateEnvelope envelope : envelopes) {
                if (envelope == null || !EQUIVALENT_DRIVER_REWIRE.equals(envelope.replicationType)) {
                    continue;
                }
                if (!envelope.timingPruned) {
                    prunedCount++;
                }
                envelope.markEquivalentDriverSandboxPruned(
                    leader,
                    prunedCount,
                    pruneReason,
                    pruneMessage
                );
                if (prunedCandidateRecorder != null) {
                    prunedCandidateRecorder.record(envelope, pruneReason);
                }
            }
        }
        List<ReplicationCandidateEnvelope> reranked = ranked(envelopes);
        for (int index = 0; index < reranked.size(); index++) {
            reranked.get(index).tacticScoreComponents.put(
                "cross_tactic_rank_after_sandbox",
                index + 1
            );
        }
        leader.tacticScoreComponents.put("cross_tactic_rank_after_sandbox", "pruned");
        leader.tacticScoreComponents.put(
            "equivalent_driver_sandbox_pruned_all_equivalent_driver_candidates",
            true
        );
        leader.tacticScoreComponents.put(
            "equivalent_driver_sandbox_pruned_equivalent_driver_count",
            prunedCount
        );
        return new EquivalentDriverSandboxPruneResult(reranked, true, prunedCount);
    }

    private void markEquivalentDriverSandboxPruned(
        ReplicationCandidateEnvelope leader,
        int prunedIndex,
        String pruneReason,
        String pruneMessage
    ) {
        String reason = pruneReason == null || pruneReason.isEmpty()
            ? EQUIVALENT_DRIVER_SANDBOX_REGRESSION
            : pruneReason;
        String message = pruneMessage == null || pruneMessage.isEmpty()
            ? "top equivalent-driver post-rewire sandbox timing did not provide trusted rank evidence"
            : pruneMessage;
        this.timingPruned = true;
        tacticScoreComponents.put("rw_timing_pruned", true);
        tacticScoreComponents.put("rw_timing_pruning_reason", reason);
        tacticScoreComponents.put("rw_timing_pruning_message", message);
        tacticScoreComponents.put("equivalent_driver_sandbox_pruned", true);
        tacticScoreComponents.put(
            "equivalent_driver_sandbox_prune_reason",
            reason
        );
        tacticScoreComponents.put("equivalent_driver_pruned_after_sandbox", true);
        tacticScoreComponents.put("equivalent_driver_prune_reason", reason);
        tacticScoreComponents.put(
            "equivalent_driver_sandbox_pruned_all_equivalent_driver_candidates",
            true
        );
        tacticScoreComponents.put("equivalent_driver_sandbox_pruned_index", prunedIndex);
        boolean confidenceIncomplete =
            EQUIVALENT_DRIVER_SANDBOX_CONFIDENCE_INCOMPLETE.equals(reason);
        tacticScoreComponents.put("equivalent_driver_sandbox_confidence_required", true);
        tacticScoreComponents.put(
            "equivalent_driver_sandbox_confidence_status",
            confidenceIncomplete
                ? "missing_complete_sandbox_evidence"
                : TimingEstimateModels.MODEL_STATUS_COMPLETE
        );
        tacticScoreComponents.put(
            "equivalent_driver_sandbox_confidence_failure",
            confidenceIncomplete
        );
        if (confidenceIncomplete) {
            tacticScoreComponents.put(
                "equivalent_driver_sandbox_confidence_failure_kind",
                "planner_rank_confidence"
            );
            tacticScoreComponents.put(
                "equivalent_driver_sandbox_confidence_failure_reason",
                reason
            );
            tacticScoreComponents.put(
                "equivalent_driver_sandbox_confidence_failure_message",
                message
            );
        }
        tacticScoreComponents.put(
            "equivalent_driver_sandbox_leader_evidence",
            equivalentDriverSandboxLeaderEvidence(leader)
        );
        refreshFromComponents();
    }

    private void annotateEquivalentDriverCurrentWiringTimingBaseline() {
        tacticScoreComponents.put("equivalent_driver_current_wiring_timing_baseline_present", true);
        tacticScoreComponents.put("equivalent_driver_current_wiring_timing_baseline_score", 0.0);
        tacticScoreComponents.put(
            "equivalent_driver_current_wiring_timing_baseline_policy",
            "no_op_abstain_compared_after_conservative_ed_timing_v1"
        );
        tacticScoreComponents.put(
            "equivalent_driver_current_wiring_timing_baseline_score_units",
            CROSS_TACTIC_RANK_SCORE_UNITS
        );
        tacticScoreComponents.put(
            "equivalent_driver_current_wiring_timing_baseline_not_signoff_truth",
            true
        );
    }

    private EquivalentDriverBaselineComparison equivalentDriverCurrentWiringTimingBaselineComparison() {
        boolean sandboxEnabled = booleanComponent(
            tacticScoreComponents,
            "equivalent_driver_post_rewire_sandbox_enabled",
            false
        );
        boolean timingComplete = TimingEstimateModels.MODEL_STATUS_COMPLETE.equals(rwTimingModelStatus);
        Double orderingScore = rwTimingCandidateOrderingScore == -Double.MAX_VALUE
            ? null
            : rwTimingCandidateOrderingScore;
        Double effectiveBenefitPs = rwTimingEffectiveBenefitPs;
        boolean hasPositiveTimingEvidence = timingComplete
            && orderingScore != null
            && orderingScore > 0.0
            && effectiveBenefitPs != null
            && effectiveBenefitPs > 0.0;
        if (hasPositiveTimingEvidence) {
            return new EquivalentDriverBaselineComparison(
                false,
                false,
                true,
                "candidate_beats_current_wiring_timing_baseline",
                "",
                "equivalent-driver mutation has positive conservative TimingModel evidence versus the current-wiring no-op baseline"
            );
        }
        if (timingComplete) {
            return new EquivalentDriverBaselineComparison(
                true,
                false,
                false,
                "current_wiring_timing_baseline_wins",
                EQUIVALENT_DRIVER_CURRENT_WIRING_TIMING_BASELINE_WINS,
                "equivalent-driver mutation did not beat the current-wiring no-op baseline under conservative TimingModel ordering"
            );
        }
        if (sandboxEnabled) {
            return new EquivalentDriverBaselineComparison(
                false,
                true,
                false,
                "deferred_to_equivalent_driver_sandbox_confidence",
                "",
                "conservative TimingModel evidence is incomplete; sandbox-enabled equivalent-driver policy may still require the one allowed sandbox for the rank leader"
            );
        }
        return new EquivalentDriverBaselineComparison(
            true,
            true,
            false,
            "current_wiring_timing_baseline_confidence_incomplete",
            EQUIVALENT_DRIVER_CURRENT_WIRING_TIMING_CONFIDENCE_INCOMPLETE,
            "equivalent-driver sandbox is disabled and conservative TimingModel evidence is incomplete, so the mutation cannot prove it beats current wiring"
        );
    }

    private void recordEquivalentDriverCurrentWiringTimingBaselineComparison(
        EquivalentDriverBaselineComparison comparison
    ) {
        if (comparison == null) {
            return;
        }
        tacticScoreComponents.put(
            "equivalent_driver_current_wiring_timing_baseline_comparison_status",
            comparison.status
        );
        tacticScoreComponents.put(
            "equivalent_driver_current_wiring_timing_baseline_candidate_beats",
            comparison.candidateBeatsBaseline
        );
        tacticScoreComponents.put(
            "equivalent_driver_current_wiring_timing_baseline_confidence_incomplete",
            comparison.confidenceIncomplete
        );
        tacticScoreComponents.put(
            "equivalent_driver_current_wiring_timing_baseline_candidate_ordering_score",
            rwTimingCandidateOrderingScore == -Double.MAX_VALUE ? null : rwTimingCandidateOrderingScore
        );
        tacticScoreComponents.put(
            "equivalent_driver_current_wiring_timing_baseline_candidate_effective_benefit_ps",
            rwTimingEffectiveBenefitPs
        );
        tacticScoreComponents.put(
            "equivalent_driver_current_wiring_timing_baseline_message",
            comparison.message
        );
    }

    private void markEquivalentDriverCurrentWiringTimingBaselinePruned(
        String pruneReason,
        String pruneMessage
    ) {
        String reason = pruneReason == null || pruneReason.isEmpty()
            ? EQUIVALENT_DRIVER_CURRENT_WIRING_TIMING_BASELINE_WINS
            : pruneReason;
        String message = pruneMessage == null || pruneMessage.isEmpty()
            ? "equivalent-driver mutation did not beat current wiring under conservative timing evidence"
            : pruneMessage;
        this.timingPruned = true;
        tacticScoreComponents.put("rw_timing_pruned", true);
        tacticScoreComponents.put("rw_timing_pruning_reason", reason);
        tacticScoreComponents.put("rw_timing_pruning_message", message);
        tacticScoreComponents.put("equivalent_driver_current_wiring_timing_baseline_pruned", true);
        tacticScoreComponents.put("equivalent_driver_current_wiring_timing_baseline_prune_reason", reason);
        tacticScoreComponents.put("equivalent_driver_pruned_after_current_wiring_timing_baseline", true);
        tacticScoreComponents.put("equivalent_driver_prune_reason", reason);
        refreshFromComponents();
    }

    private static Map<String, Object> equivalentDriverSandboxLeaderEvidence(
        ReplicationCandidateEnvelope leader
    ) {
        if (leader == null) {
            return Map.of();
        }
        Map<String, Object> evidence = new LinkedHashMap<>();
        evidence.put("replication_type", leader.replicationType);
        evidence.put("source_cell", leader.sourceCellName);
        evidence.put("source_net", leader.sourceNetName);
        evidence.put("driver_pin", leader.driverPin);
        evidence.put("planner_score", leader.plannerScore);
        evidence.put("admission_tier", leader.admissionTier);
        evidence.put("critical_sink_moved", leader.criticalSinkMoved);
        evidence.put("moved_sink_count", leader.movedSinkCount);
        evidence.put("rw_timing_model_status", leader.rwTimingModelStatus);
        evidence.put(
            "rw_timing_effective_benefit_ps",
            leader.rwTimingEffectiveBenefitPs
        );
        evidence.put(
            "rw_timing_candidate_ordering_score",
            leader.rwTimingCandidateOrderingScore == -Double.MAX_VALUE
                ? null
                : leader.rwTimingCandidateOrderingScore
        );
        evidence.put(
            "equivalent_driver_sandbox_candidate_checked",
            booleanComponent(
                leader.tacticScoreComponents,
                "equivalent_driver_sandbox_candidate_checked",
                false
            )
        );
        evidence.put(
            "equivalent_driver_sandbox_candidate_rank",
            intComponent(
                leader.tacticScoreComponents,
                "equivalent_driver_sandbox_candidate_rank",
                0
            )
        );
        evidence.put(
            "equivalent_driver_pre_sandbox_confidence",
            stringComponent(leader.tacticScoreComponents, "equivalent_driver_pre_sandbox_confidence")
        );
        evidence.put(
            "equivalent_driver_pre_sandbox_planner_score_diagnostic",
            leader.tacticScoreComponents.getOrDefault(
                "equivalent_driver_pre_sandbox_planner_score_diagnostic",
                null
            )
        );
        evidence.put(
            "equivalent_driver_pre_sandbox_evidence",
            leader.tacticScoreComponents.getOrDefault(
                "equivalent_driver_pre_sandbox_evidence",
                Map.of()
            )
        );
        evidence.put(
            "equivalent_driver_sandbox_status",
            stringComponent(leader.tacticScoreComponents, "equivalent_driver_sandbox_status")
        );
        evidence.put(
            "equivalent_driver_sandbox_status_reason",
            stringComponent(
                leader.tacticScoreComponents,
                "equivalent_driver_sandbox_status_reason"
            )
        );
        evidence.put(
            "equivalent_driver_sandbox_route_status",
            stringComponent(leader.tacticScoreComponents, "equivalent_driver_sandbox_route_status")
        );
        evidence.put(
            "equivalent_driver_sandbox_route_diagnostics",
            leader.tacticScoreComponents.getOrDefault(
                "equivalent_driver_sandbox_route_diagnostics",
                Map.of()
            )
        );
        evidence.put(
            "equivalent_driver_sandbox_route_exception_class",
            leader.tacticScoreComponents.getOrDefault(
                "equivalent_driver_sandbox_route_exception_class",
                ""
            )
        );
        evidence.put(
            "equivalent_driver_sandbox_route_exception_message",
            leader.tacticScoreComponents.getOrDefault(
                "equivalent_driver_sandbox_route_exception_message",
                ""
            )
        );
        evidence.put(
            "equivalent_driver_sandbox_selected_unrouted_pin_count_before",
            intComponent(
                leader.tacticScoreComponents,
                "equivalent_driver_sandbox_selected_unrouted_pin_count_before",
                0
            )
        );
        evidence.put(
            "equivalent_driver_sandbox_selected_unrouted_pin_count_after",
            intComponent(
                leader.tacticScoreComponents,
                "equivalent_driver_sandbox_selected_unrouted_pin_count_after",
                0
            )
        );
        evidence.put(
            "equivalent_driver_sandbox_regression_detected",
            booleanComponent(
                leader.tacticScoreComponents,
                "equivalent_driver_sandbox_regression_detected",
                false
            )
        );
        evidence.put(
            "equivalent_driver_sandbox_effective_benefit_ps",
            leader.tacticScoreComponents.get("equivalent_driver_sandbox_effective_benefit_ps")
        );
        evidence.put(
            "equivalent_driver_sandbox_worst_moved_sink_benefit_ps",
            leader.tacticScoreComponents.get("equivalent_driver_sandbox_worst_moved_sink_benefit_ps")
        );
        evidence.put(
            "equivalent_driver_sandbox_worst_moved_sink",
            leader.tacticScoreComponents.getOrDefault("equivalent_driver_sandbox_worst_moved_sink", "")
        );
        evidence.put(
            "equivalent_driver_sandbox_moved_sink_regression_ps",
            leader.tacticScoreComponents.get("equivalent_driver_sandbox_moved_sink_regression_ps")
        );
        evidence.put(
            "equivalent_driver_sandbox_effective_benefit_formula",
            leader.tacticScoreComponents.getOrDefault(
                "equivalent_driver_sandbox_effective_benefit_formula",
                ""
            )
        );
        evidence.put(
            "equivalent_driver_sandbox_affected_nets",
            leader.tacticScoreComponents.getOrDefault(
                "equivalent_driver_sandbox_affected_nets",
                List.of()
            )
        );
        evidence.put(
            "equivalent_driver_sandbox_affected_net_diagnostics",
            leader.tacticScoreComponents.getOrDefault(
                "equivalent_driver_sandbox_affected_net_diagnostics",
                List.of()
            )
        );
        evidence.put(
            "equivalent_driver_sandbox_confidence_required",
            booleanComponent(
                leader.tacticScoreComponents,
                "equivalent_driver_sandbox_confidence_required",
                false
            )
        );
        evidence.put(
            "equivalent_driver_sandbox_confidence_status",
            stringComponent(
                leader.tacticScoreComponents,
                "equivalent_driver_sandbox_confidence_status"
            )
        );
        evidence.put(
            "equivalent_driver_sandbox_confidence_failure",
            booleanComponent(
                leader.tacticScoreComponents,
                "equivalent_driver_sandbox_confidence_failure",
                false
            )
        );
        evidence.put(
            "equivalent_driver_sandbox_confidence_failure_kind",
            stringComponent(
                leader.tacticScoreComponents,
                "equivalent_driver_sandbox_confidence_failure_kind"
            )
        );
        evidence.put(
            "equivalent_driver_sandbox_confidence_failure_reason",
            stringComponent(
                leader.tacticScoreComponents,
                "equivalent_driver_sandbox_confidence_failure_reason"
            )
        );
        return evidence;
    }

    private boolean equivalentDriverSandboxDeferred() {
        String status = stringComponent(tacticScoreComponents, "equivalent_driver_sandbox_status");
        if (status.isEmpty()) {
            return true;
        }
        return "deferred_until_equivalent_driver_rank_leader".equals(status)
            || "skipped_candidate_budget_exhausted".equals(status);
    }

    private void forceEquivalentDriverSandboxTimingForLeader() {
        if (timingEvidenceEstimator == null) {
            return;
        }
        int timingRank = intComponent(tacticScoreComponents, "rw_timing_candidate_rank", 1);
        tacticScoreComponents.put("equivalent_driver_force_post_rewire_sandbox_timing", true);
        tacticScoreComponents.put(
            "cross_tactic_timing_estimate_forced_equivalent_driver_sandbox_leader",
            true
        );
        tacticScoreComponents.remove("rw_timing_estimate");
        tacticScoreComponents.remove("cross_tactic_timing_estimate_skipped");
        tacticScoreComponents.remove("cross_tactic_timing_estimate_skip_reason");
        timingEvidenceEstimator.estimate(Math.max(1, timingRank));
        refreshFromComponents();
        recordTimingPrunedIfNeeded();
    }

    private void attachCrossTacticSelectionDiagnostics(
        List<Map<String, Object>> rankedSummary,
        Map<String, Object> counters,
        int finalSelectedRank
    ) {
        if (counters != null) {
            for (String key : List.of(
                "budget_policy",
                "timing_budget_policy",
                "timing_budget_total",
                "timing_budget_reserved_for_diversity",
                "timing_budget_used_by_tactic",
                "timing_budget_skipped_by_tactic",
                "skipped_by_cap_counts",
                "skipped_by_cap_examples",
                "selected_timing_candidate_ranks",
                "selected_timing_candidate_tactics",
                "selected_timing_candidate_source_scopes",
                "duplicate_source_scope_skip_count",
                "cross_tactic_rank_prune_count",
                "timing_allocation_policy",
                "diversity_reserve_enabled",
                "diversity_reserve_size",
                "candidate_survival_policy",
                "hard_cap_policy",
                "rank_prune_reason_counts",
                "timing_candidate_selection_trace",
                "equivalent_driver_current_wiring_timing_baseline_pruned_count",
                "equivalent_driver_current_wiring_timing_baseline_confidence_incomplete_count"
            )) {
                if (counters.containsKey(key)) {
                    tacticScoreComponents.put(key, counters.get(key));
                }
            }
        }
        tacticScoreComponents.put(
            "cross_tactic_ranked_candidate_summary",
            rankedSummary == null ? List.of() : rankedSummary
        );
        tacticScoreComponents.put(
            "cross_tactic_ranked_candidate_summary_limit",
            CROSS_TACTIC_RANKED_SUMMARY_LIMIT
        );
        tacticScoreComponents.put("cross_tactic_selected_candidate_rank", finalSelectedRank);
        tacticScoreComponents.put(
            "cross_tactic_summary_counters",
            counters == null ? Map.of() : counters
        );
        tacticScoreComponents.put(
            "cross_tactic_selected_candidate_evidence",
            toEvidenceMap()
        );
    }

    private void attachStructuralSelectionDiagnostics(
        List<Map<String, Object>> rankedSummary,
        FinalConsiderationSetBuilder.Result considerationSet,
        Map<String, Object> counters,
        int finalSelectedRank
    ) {
        removeLegacyCrossTacticRankFields(tacticScoreComponents);
        tacticScoreComponents.put("structural_rank_policy", StructuralRanker.POLICY);
        tacticScoreComponents.put("structural_rank", Math.max(1, finalSelectedRank));
        tacticScoreComponents.put("tactic_local_structural_rank", Math.max(1, finalSelectedRank));
        tacticScoreComponents.put(
            "structural_ranked_candidate_count",
            considerationSet == null ? 0 : considerationSet.rankedCandidateCount()
        );
        tacticScoreComponents.put(
            "structural_ranked_candidates",
            rankedSummary == null ? List.of() : rankedSummary
        );
        tacticScoreComponents.put(
            "structural_ranked_candidate_summary_limit",
            CROSS_TACTIC_RANKED_SUMMARY_LIMIT
        );
        if (considerationSet != null) {
            Map<String, Object> considerationEvidence = considerationSet.toMap();
            tacticScoreComponents.putAll(considerationEvidence);
            String candidateId = structuralCandidateId();
            String reason = considerationSet.reasonsByCandidateId().getOrDefault(candidateId, "");
            tacticScoreComponents.put("final_consideration_reason", reason);
            tacticScoreComponents.put(
                "structural_leader_candidate_id",
                considerationEvidence.getOrDefault("structural_leader_candidate_id", "")
            );
            tacticScoreComponents.put(
                "final_consideration_included",
                considerationSet.reasonsByCandidateId().containsKey(candidateId)
            );
        } else {
            tacticScoreComponents.put("final_consideration_set", List.of());
            tacticScoreComponents.put("final_consideration_reason", "");
            tacticScoreComponents.put("final_consideration_global_cap", 0);
            tacticScoreComponents.put("final_consideration_pruned_count", 0);
            tacticScoreComponents.put("final_consideration_included", false);
        }
        tacticScoreComponents.put(
            "structural_summary_counters",
            counters == null ? Map.of() : counters
        );
        tacticScoreComponents.put("timing_model_used_for_rank", false);
        tacticScoreComponents.put("proof_completeness_used_for_rank", false);
        tacticScoreComponents.put("sandbox_confidence_used_for_rank", false);
        tacticScoreComponents.put(
            "cross_tactic_candidate_ranker",
            "structural_ranker_final_consideration_v1"
        );
        tacticScoreComponents.put("cross_tactic_final_rank", finalSelectedRank);
        tacticScoreComponents.put(
            "cross_tactic_ranked_candidate_count",
            considerationSet == null ? 0 : considerationSet.rankedCandidateCount()
        );
    }

    private void attachSandboxSelectionDiagnostics(
        boolean enabled,
        int workerCount,
        int candidateCount,
        SandboxResult result,
        String selectedCandidateId,
        String failureReason,
        String failureKind
    ) {
        tacticScoreComponents.put("sandbox_enabled", enabled);
        tacticScoreComponents.put("sandbox_worker_count", Math.max(1, workerCount));
        tacticScoreComponents.put("sandbox_candidate_count", Math.max(0, candidateCount));
        tacticScoreComponents.put("sandbox_selected_candidate_id", stringOrEmpty(selectedCandidateId));
        tacticScoreComponents.put(
            "sandbox_noop_won",
            result != null && result.originalNoopWon()
        );
        tacticScoreComponents.put("sandbox_failure_reason", stringOrEmpty(failureReason));
        tacticScoreComponents.put("sandbox_failure_kind", stringOrEmpty(failureKind));
        tacticScoreComponents.put(
            "sandbox_status",
            result == null ? (enabled ? "not_run" : "disabled") : result.status()
        );
        SandboxMeasurement original = result == null ? null : result.originalNoopMeasurement();
        SandboxMeasurement selected = result == null ? null : result.selectedMeasurement();
        tacticScoreComponents.put(
            "sandbox_original_noop_result",
            original == null ? Map.of() : original.toMap()
        );
        List<Map<String, Object>> rows = new ArrayList<>();
        if (result != null) {
            for (SandboxMeasurement measurement : result.measurements()) {
                rows.add(measurement.toMap());
            }
        }
        tacticScoreComponents.put("sandbox_results", rows);
        tacticScoreComponents.put(
            "sandbox_rw_critical_path_delay_ps",
            selected == null ? null : selected.sandboxRwCriticalPathDelayPs()
        );
    }

    private String withStructuralRootDiagnostics(String planJson) {
        if (planJson == null || planJson.isEmpty()) {
            return planJson == null ? "" : planJson;
        }
        try {
            Object parsed = EditJson.SimpleJsonParser.parse(planJson);
            if (!(parsed instanceof Map<?, ?> parsedMap)) {
                return planJson;
            }
            Map<String, Object> root = new LinkedHashMap<>();
            for (Map.Entry<?, ?> entry : parsedMap.entrySet()) {
                root.put(String.valueOf(entry.getKey()), entry.getValue());
            }
            removeLegacyCrossTacticRankFields(root);
            for (String key : STRUCTURAL_ROOT_DIAGNOSTIC_KEYS) {
                if (tacticScoreComponents.containsKey(key)) {
                    root.put(key, tacticScoreComponents.get(key));
                }
            }
            root.put(
                "plan_digest",
                ReplicationCertificateBuilder.replicationPlanDigest(
                    EditJson.jsonValue(root, false)
                )
            );
            return EditJson.jsonValue(root, false);
        } catch (RuntimeException exc) {
            return planJson;
        }
    }

    private ClusteredCandidate toStructuralClusteredCandidate() {
        ReplicationTactic tactic;
        try {
            tactic = ReplicationTactic.fromReplicationType(replicationType);
        } catch (IllegalArgumentException exc) {
            return new ClusteredCandidate(
                structuralCandidateId(),
                ReplicationTactic.FF_DRIVER_FANOUT_REPLICATION,
                FunctionalProof.unsafe("unknown_replication_tactic_for_structural_rank"),
                StructuralImpact.builder(StructuralImpactClass.SOURCE_RELIEF_ONLY).build(),
                EditSize.none(),
                CandidatePlanFactory.EMPTY,
                tieBreaker,
                Map.of("replication_type", replicationType)
            );
        }
        boolean structuralEvidencePresent = StructuralRanker.POLICY.equals(
            stringComponent(tacticScoreComponents, "structural_rank_policy")
        );
        FunctionalProof proof = structuralEvidencePresent && isSelectable()
            ? FunctionalProof.safe()
            : FunctionalProof.unsafe(
                structuralEvidencePresent
                    ? "candidate_not_selectable"
                    : "missing_structural_rank_evidence"
            );
        StructuralImpact impact = StructuralImpact
            .builder(structuralImpactClassFromComponents())
            .criticalPathRank(intComponent(tacticScoreComponents, "critical_path_rank", 0))
            .movedCriticalSinkCount(
                intComponent(
                    tacticScoreComponents,
                    "moved_critical_sink_count",
                    criticalSinkMoved ? 1 : 0
                )
            )
            .sourceFanoutDrop(intComponent(tacticScoreComponents, "source_fanout_drop", 0))
            .sourceSpanDrop(intComponent(tacticScoreComponents, "source_span_drop", 0))
            .destinationFanout(
                intComponent(tacticScoreComponents, "destination_fanout_before", 0),
                intComponent(tacticScoreComponents, "destination_fanout_after", 0)
            )
            .destinationFanoutGrowth(
                intComponent(
                    tacticScoreComponents,
                    "destination_fanout_growth",
                    Math.max(
                        0,
                        intComponent(tacticScoreComponents, "destination_fanout_after", 0)
                            - intComponent(tacticScoreComponents, "destination_fanout_before", 0)
                    )
                )
            )
            .destinationSpan(
                intComponent(tacticScoreComponents, "destination_span_before", 0),
                intComponent(tacticScoreComponents, "destination_span_after", 0)
            )
            .destinationSpanGrowth(
                intComponent(
                    tacticScoreComponents,
                    "destination_span_growth",
                    Math.max(
                        0,
                        intComponent(tacticScoreComponents, "destination_span_after", 0)
                            - intComponent(tacticScoreComponents, "destination_span_before", 0)
                    )
                )
            )
            .destinationCriticalTouchCount(
                intComponent(tacticScoreComponents, "destination_critical_touch_count", 0)
            )
            .movedOutsideDestinationFootprintCount(
                intComponent(
                    tacticScoreComponents,
                    "moved_outside_destination_footprint_count",
                    0
                )
            )
            .placementQualityClass(
                intComponent(tacticScoreComponents, "placement_quality_class", 0)
            )
            .boundaryRepairClass(
                intComponent(tacticScoreComponents, "boundary_repair_class", 0)
            )
            .build();
        return new ClusteredCandidate(
            structuralCandidateId(),
            tactic,
            proof,
            impact,
            structuralEditSize(),
            (finalRank, rankedCandidateCount) -> buildPlanJson(finalRank, rankedCandidateCount),
            tieBreaker,
            structuralBridgeEvidence()
        );
    }

    private StructuralImpactClass structuralImpactClassFromComponents() {
        String value = stringComponent(tacticScoreComponents, "structural_impact_class");
        for (StructuralImpactClass impactClass : StructuralImpactClass.values()) {
            if (impactClass.evidenceValue().equals(value) || impactClass.name().equals(value)) {
                return impactClass;
            }
        }
        return StructuralRanker.impactClass(
            criticalSinkMoved,
            stringComponent(tacticScoreComponents, "path_impact_proof_kind")
        );
    }

    @SuppressWarnings("unchecked")
    private EditSize structuralEditSize() {
        Object value = tacticScoreComponents.get("edit_size");
        if (value instanceof Map<?, ?> values) {
            return EditSize.of(
                mapInt(values, "changed_cell_count", changedCellCount),
                mapInt(values, "changed_net_count", changedNetCount),
                mapInt(values, "changed_sink_count", movedSinkCount),
                mapInt(values, "changed_pin_count", movedSinkCount)
            );
        }
        return EditSize.of(changedCellCount, changedNetCount, movedSinkCount, movedSinkCount);
    }

    private Map<String, Object> structuralBridgeEvidence() {
        Map<String, Object> evidence = new LinkedHashMap<>();
        evidence.put("replication_type", replicationType);
        evidence.put("source_cell", sourceCellName);
        evidence.put("source_net", sourceNetName);
        evidence.put("driver_pin", driverPin);
        evidence.put("planner_admission_tier", admissionTier);
        return evidence;
    }

    private String structuralCandidateId() {
        return replicationType
            + "|"
            + sourceCellName
            + "|"
            + sourceNetName
            + "|"
            + driverPin
            + "|"
            + tieBreaker;
    }

    private static List<Map<String, Object>> rankedCandidateSummary(
        List<ReplicationCandidateEnvelope> ranked,
        int maxItems,
        int finalSelectedRank
    ) {
        List<Map<String, Object>> summary = new ArrayList<>();
        if (ranked == null || ranked.isEmpty() || maxItems <= 0) {
            return summary;
        }
        int limit = Math.min(maxItems, ranked.size());
        for (int index = 0; index < limit; index++) {
            summary.add(rankedCandidateSummaryItem(ranked.get(index), index + 1, finalSelectedRank));
        }
        if (finalSelectedRank > limit && finalSelectedRank <= ranked.size()) {
            Map<String, Object> selected = rankedCandidateSummaryItem(
                ranked.get(finalSelectedRank - 1),
                finalSelectedRank,
                finalSelectedRank
            );
            selected.put("outside_top_summary", true);
            summary.add(selected);
        }
        return summary;
    }

    private static Map<String, Object> rankedCandidateSummaryItem(
        ReplicationCandidateEnvelope envelope,
        int rank,
        int finalSelectedRank
    ) {
        Map<String, Object> item = envelope == null
            ? new LinkedHashMap<>()
            : envelope.toEvidenceMap();
        item.put("rank", rank);
        item.put("selected", rank == finalSelectedRank);
        item.put(
            "candidate_summary_schema",
            "bounded_cross_tactic_ranked_candidate_summary_v1"
        );
        return item;
    }

    private static Map<String, Object> crossTacticSummaryCounters(
        Collection<ReplicationCandidateEnvelope> envelopes,
        List<ReplicationCandidateEnvelope> ranked,
        TimingAllocationSummary timingAllocation
    ) {
        Map<String, Object> counters = new LinkedHashMap<>();
        Map<String, Integer> generatedByTactic = new LinkedHashMap<>();
        Map<String, Integer> hardRejectByTactic = new LinkedHashMap<>();
        Map<String, Integer> modelEligibleByTactic = new LinkedHashMap<>();
        Map<String, Integer> vivadoEligibleByTactic = new LinkedHashMap<>();
        Map<String, Integer> timingEstimatedByTactic = new LinkedHashMap<>();
        Map<String, Integer> timingSkippedByTactic = new LinkedHashMap<>();
        Map<String, Integer> timingPrunedByTactic = new LinkedHashMap<>();
        Map<String, Integer> selectableByTactic = new LinkedHashMap<>();
        Map<String, Integer> rankPruneReasonCounts = new LinkedHashMap<>();
        int totalGenerated = 0;
        int totalHardReject = 0;
        int totalModelEligible = 0;
        int totalVivadoEligible = 0;
        int totalTimingEstimated = 0;
        int totalTimingSkipped = 0;
        int totalTimingPruned = 0;
        int rankFloorDiagnosticCount = 0;
        if (envelopes != null) {
            for (ReplicationCandidateEnvelope envelope : envelopes) {
                if (envelope == null) {
                    continue;
                }
                totalGenerated++;
                String tactic = envelope.replicationType;
                increment(generatedByTactic, tactic);
                if (ReplicationModels.PlannerAdmissionTier.HARD_REJECT.name().equals(envelope.admissionTier)) {
                    totalHardReject++;
                    increment(hardRejectByTactic, tactic);
                }
                if (ReplicationModels.PlannerAdmissionTier.MODEL_ELIGIBLE.name().equals(envelope.admissionTier)) {
                    totalModelEligible++;
                    increment(modelEligibleByTactic, tactic);
                }
                if (ReplicationModels.PlannerAdmissionTier.VIVADO_ELIGIBLE.name().equals(envelope.admissionTier)) {
                    totalVivadoEligible++;
                    increment(vivadoEligibleByTactic, tactic);
                }
                if (envelope.timingEstimateAttempted()) {
                    totalTimingEstimated++;
                    increment(timingEstimatedByTactic, tactic);
                }
                if (envelope.timingEstimateSkipped()) {
                    totalTimingSkipped++;
                    increment(timingSkippedByTactic, tactic);
                }
                if (envelope.timingPruned) {
                    totalTimingPruned++;
                    increment(timingPrunedByTactic, tactic);
                    String reason = stringComponent(
                        envelope.tacticScoreComponents,
                        "rw_timing_pruning_reason"
                    );
                    if (reason.isEmpty()) {
                        reason = "rw_timing_pruned";
                    }
                    increment(rankPruneReasonCounts, reason);
                }
                if (booleanComponent(
                    envelope.tacticScoreComponents,
                    "cross_tactic_rank_score_below_selection_floor",
                    false
                )) {
                    rankFloorDiagnosticCount++;
                    increment(rankPruneReasonCounts, "cross_tactic_rank_score_below_selection_floor");
                }
            }
        }
        if (ranked != null) {
            for (ReplicationCandidateEnvelope envelope : ranked) {
                if (envelope != null) {
                    increment(selectableByTactic, envelope.replicationType);
                }
            }
        }
        counters.put("summary_schema", "bounded_cross_tactic_candidate_counters_v1");
        counters.put("generated_per_tactic", generatedByTactic);
        counters.put("hard_rejects_per_tactic", hardRejectByTactic);
        counters.put(
            "hard_rejects_per_tactic_scope",
            "candidate_envelopes_only_pre_generation_rejects_remain_in_tactic_search_summaries"
        );
        counters.put("model_eligible_per_tactic", modelEligibleByTactic);
        counters.put("vivado_eligible_per_tactic", vivadoEligibleByTactic);
        counters.put("timing_estimated_per_tactic", timingEstimatedByTactic);
        counters.put("timing_skipped_per_tactic", timingSkippedByTactic);
        counters.put("timing_pruned_per_tactic", timingPrunedByTactic);
        counters.put("selectable_per_tactic", selectableByTactic);
        counters.put("total_generated_candidates", totalGenerated);
        counters.put("total_hard_reject_candidates", totalHardReject);
        counters.put("total_model_eligible_candidates", totalModelEligible);
        counters.put("total_vivado_eligible_candidates", totalVivadoEligible);
        counters.put("total_timing_estimated_candidates", totalTimingEstimated);
        counters.put("total_timing_skipped_candidates", totalTimingSkipped);
        counters.put("total_timing_pruned_candidates", totalTimingPruned);
        counters.put("total_selectable_candidates", ranked == null ? 0 : ranked.size());
        counters.put(
            "timing_allocation_policy",
            timingAllocation == null ? "" : timingAllocation.policy
        );
        counters.put(
            "timing_allocation_requested_per_tactic",
            timingAllocation == null ? Map.of() : timingAllocation.requestedPerTactic
        );
        counters.put(
            "timing_allocation_max_candidates",
            timingAllocation == null ? 0 : timingAllocation.maxTimingCandidates
        );
        counters.put(
            "timing_allocation_per_tactic_quota",
            timingAllocation == null ? 0 : timingAllocation.perTacticQuota
        );
        counters.put(
            "timing_allocation_skipped_duplicate_source_scope_count",
            timingAllocation == null ? 0 : timingAllocation.skippedDuplicateSourceScopeCount
        );
        counters.put(
            "timing_allocation_selected_candidate_ranks",
            timingAllocation == null ? List.of() : timingAllocation.selectedPreTimingRanks
        );
        counters.put(
            "timing_allocation_selected_candidate_rank_details",
            timingAllocation == null ? List.of() : timingAllocation.selectedCandidateDetails
        );
        counters.put("budget_policy", TIMING_BUDGET_POLICY);
        counters.put("timing_budget_policy", TIMING_BUDGET_POLICY);
        counters.put(
            "timing_budget_total",
            timingAllocation == null ? 0 : timingAllocation.maxTimingCandidates
        );
        counters.put(
            "timing_budget_reserved_for_diversity",
            timingAllocation == null ? 0 : timingAllocation.diversityReserveSize
        );
        counters.put(
            "timing_budget_used_by_tactic",
            timingAllocation == null ? Map.of() : timingAllocation.requestedPerTactic
        );
        counters.put(
            "timing_budget_skipped_by_tactic",
            timingAllocation == null ? Map.of() : timingAllocation.skippedByTactic
        );
        counters.put(
            "skipped_by_cap_counts",
            timingAllocation == null ? Map.of() : timingAllocation.skippedByCapCounts
        );
        counters.put(
            "skipped_by_cap_examples",
            timingAllocation == null ? List.of() : timingAllocation.skippedByCapExamples
        );
        counters.put(
            "selected_timing_candidate_ranks",
            timingAllocation == null ? List.of() : timingAllocation.selectedPreTimingRanks
        );
        counters.put(
            "selected_timing_candidate_tactics",
            timingAllocation == null ? List.of() : timingAllocation.selectedCandidateTactics
        );
        counters.put(
            "selected_timing_candidate_source_scopes",
            timingAllocation == null ? List.of() : timingAllocation.selectedCandidateSourceScopes
        );
        counters.put(
            "duplicate_source_scope_skip_count",
            timingAllocation == null ? 0 : timingAllocation.skippedDuplicateSourceScopeCount
        );
        counters.put("cross_tactic_rank_prune_count", 0);
        counters.put("cross_tactic_rank_floor_diagnostic_count", rankFloorDiagnosticCount);
        counters.put("rank_prune_reason_counts", rankPruneReasonCounts);
        counters.put("timing_allocation_policy", TIMING_ALLOCATION_POLICY_DIVERSITY);
        counters.put(
            "diversity_reserve_enabled",
            timingAllocation != null && timingAllocation.diversityReserveEnabled
        );
        counters.put(
            "diversity_reserve_size",
            timingAllocation == null ? 0 : timingAllocation.diversityReserveSize
        );
        counters.put(
            "diversity_reserve_used",
            timingAllocation == null ? 0 : timingAllocation.diversityReserveUsed
        );
        counters.put("candidate_survival_policy", CANDIDATE_SURVIVAL_POLICY);
        counters.put("hard_cap_policy", HARD_CAP_POLICY);
        counters.put(
            "timing_candidate_selection_trace",
            timingAllocation == null ? List.of() : timingAllocation.selectedCandidateDetails
        );
        counters.put("vivado_attempt_policy", "first_non_suppressed_ranked_candidate_only");
        counters.put("planned_vivado_attempts_from_ranker", ranked == null || ranked.isEmpty() ? 0 : 1);
        counters.put("ranked_summary_limit", CROSS_TACTIC_RANKED_SUMMARY_LIMIT);
        RankerPolicy rankerPolicy = rankerPolicyForSummary(envelopes);
        counters.put("ranker_policy", CROSS_TACTIC_RANKER_POLICY);
        counters.put("ranker_score_units", CROSS_TACTIC_RANK_SCORE_UNITS);
        counters.put(
            "ranker_primary_signal",
            "rw_timing_candidate_ordering_score when TimingModel evidence is valid; planner_score minus critical-path slack fallback penalty otherwise"
        );
        counters.put(
            "ranker_confidence_tiebreak",
            "complete_timing > partial_timing > planner_fallback"
        );
        counters.put("ranker_tie_breakers", CROSS_TACTIC_RANK_TIE_BREAKERS);
        counters.put("ranker_active_config", rankerPolicy.toMap());
        return counters;
    }

    private static void increment(Map<String, Integer> counts, String key) {
        if (counts == null) {
            return;
        }
        String safeKey = key == null || key.isEmpty() ? "unknown" : key;
        counts.put(safeKey, counts.getOrDefault(safeKey, 0) + 1);
    }

    private boolean isSelectable() {
        return !timingPruned && !ReplicationModels.PlannerAdmissionTier.HARD_REJECT.name().equals(admissionTier);
    }

    private boolean shouldAnnotateInsufficientRankScore() {
        if (
            timingPruned
                || ReplicationModels.PlannerAdmissionTier.HARD_REJECT.name().equals(admissionTier)
        ) {
            return false;
        }
        boolean timingEvidenceSettled = timingEstimateRequested() || !canRequestTimingEstimate();
        return timingEvidenceSettled
            && !(crossTacticEffectiveRankScore > minSelectableRankScore());
    }

    private void markInsufficientRankScoreEvidence() {
        double minSelectableRankScore = minSelectableRankScore();
        tacticScoreComponents.put("cross_tactic_insufficient_rank_pruned", false);
        tacticScoreComponents.put("cross_tactic_rank_score_below_selection_floor", true);
        tacticScoreComponents.put(
            "cross_tactic_insufficient_rank_score",
            crossTacticEffectiveRankScore
        );
        tacticScoreComponents.put(
            "cross_tactic_rank_score_margin",
            roundedRankMetric(crossTacticEffectiveRankScore - minSelectableRankScore)
        );
        tacticScoreComponents.put(
            "cross_tactic_min_selectable_rank_score",
            roundedRankMetric(minSelectableRankScore)
        );
        tacticScoreComponents.put(
            "cross_tactic_min_selectable_rank_score_policy",
            "diagnostic_floor_not_a_hard_gate_v1"
        );
        tacticScoreComponents.put(
            "cross_tactic_rank_score_floor_message",
            "rank score is below the diagnostic floor; this is ordering evidence only and does not prune an otherwise structurally safe candidate"
        );
    }

    private double minSelectableRankScore() {
        String source = stringComponent(tacticScoreComponents, "cross_tactic_rank_score_source");
        if (source.startsWith("planner_score_fallback")) {
            return rankerPolicy(tacticScoreComponents).modelEligiblePenalty;
        }
        return 0.0;
    }

    private boolean timingEstimateComplete() {
        return TimingEstimateModels.MODEL_STATUS_COMPLETE.equals(rwTimingModelStatus);
    }

    private boolean timingEstimateRequested() {
        return tacticScoreComponents.containsKey("rw_timing_candidate_rank");
    }

    private boolean timingEstimateSkipped() {
        return booleanComponent(
            tacticScoreComponents,
            "cross_tactic_timing_estimate_skipped",
            false
        );
    }

    private boolean timingEstimateAttempted() {
        return timingEstimateRequested() && !timingEstimateSkipped();
    }

    private boolean canRequestTimingEstimate() {
        return timingEstimateMaxCandidates > 0 && timingEvidenceEstimator != null;
    }

    private boolean needsTimingEstimate() {
        return canRequestTimingEstimate() && !timingEstimateRequested();
    }

    private boolean structurallySafeForTimingBudget() {
        return !timingPruned
            && !ReplicationModels.PlannerAdmissionTier.HARD_REJECT.name().equals(admissionTier)
            && (
                ReplicationModels.PlannerAdmissionTier.MODEL_ELIGIBLE.name().equals(admissionTier)
                    || ReplicationModels.PlannerAdmissionTier.VIVADO_ELIGIBLE.name().equals(admissionTier)
            );
    }

    private void addTimingEstimate(int timingCandidateRank) {
        if (!canRequestTimingEstimate() || timingEstimateRequested()) {
            return;
        }
        timingEvidenceEstimator.estimate(timingCandidateRank);
        tacticScoreComponents.put(
            "cross_tactic_timing_estimate_allocation",
            TIMING_ALLOCATION_POLICY_DIVERSITY
        );
        refreshFromComponents();
        recordTimingPrunedIfNeeded();
    }

    private void addTimingEstimateSkipped(int timingCandidateRank, String reason) {
        if (timingEstimateRequested() || timingEvidenceSkipper == null) {
            return;
        }
        timingEvidenceSkipper.skip(timingCandidateRank, reason);
        tacticScoreComponents.put("cross_tactic_timing_estimate_skipped", true);
        tacticScoreComponents.put(
            "cross_tactic_timing_estimate_skip_reason",
            stringOrEmpty(reason)
        );
        tacticScoreComponents.put(
            "cross_tactic_timing_estimate_allocation",
            TIMING_ALLOCATION_POLICY_DIVERSITY
        );
        refreshFromComponents();
        recordTimingPrunedIfNeeded();
    }

    private String timingAllocationSourceScopeKey() {
        String explicit = stringComponent(
            tacticScoreComponents,
            "cross_tactic_timing_estimate_source_scope_key"
        );
        if (!explicit.isEmpty()) {
            return explicit;
        }
        return replicationType
            + "|"
            + sourceCellName
            + "|"
            + sourceNetName
            + "|"
            + driverPin;
    }

    private void recordTimingPrunedIfNeeded() {
        if (timingPruned && !timingPrunedRecorded && timingPrunedRecorder != null) {
            timingPrunedRecorder.record();
            timingPrunedRecorded = true;
        }
    }

    private void refreshFromComponents() {
        this.rwTimingModelStatus = stringComponent(
            tacticScoreComponents,
            "rw_timing_model_status"
        );
        this.rwTimingCandidateOrderingScore = doubleComponent(
            tacticScoreComponents,
            "rw_timing_candidate_ordering_score",
            -Double.MAX_VALUE
        );
        this.rwTimingEffectiveBenefitPs = optionalDoubleComponent(
            tacticScoreComponents,
            "rw_timing_effective_benefit_ps"
        );
        this.timingPruned = booleanComponent(
            tacticScoreComponents,
            "rw_timing_pruned",
            timingPruned
        );
        if (structuralRankMode(tacticScoreComponents)) {
            this.crossTacticEffectiveRankScore = 0.0;
            removeLegacyCrossTacticRankFields(tacticScoreComponents);
            tacticScoreComponents.put("timing_model_used_for_rank", false);
            tacticScoreComponents.put("proof_completeness_used_for_rank", false);
            tacticScoreComponents.put("sandbox_confidence_used_for_rank", false);
            return;
        }
        RankEvidence rankEvidence = computeRankEvidence(
            plannerScore,
            this.admissionTier,
            this.rwTimingModelStatus,
            this.rwTimingCandidateOrderingScore,
            this.changedCellCount,
            this.changedNetCount,
            tacticScoreComponents
        );
        this.crossTacticEffectiveRankScore = rankEvidence.effectiveRankScore;
        putCrossTacticRankEvidence(tacticScoreComponents, rankEvidence);
    }

    private static void removeLegacyCrossTacticRankFields(Map<String, Object> components) {
        if (components == null || components.isEmpty()) {
            return;
        }
        for (String key : List.of(
            "cross_tactic_effective_rank_score",
            "cross_tactic_ranker_policy",
            "cross_tactic_rank_score_units",
            "cross_tactic_rank_primary_signal",
            "cross_tactic_rank_score_source",
            "cross_tactic_rank_confidence_bucket",
            "cross_tactic_rank_confidence_label",
            "cross_tactic_incomplete_timing_fallback_used",
            "cross_tactic_rank_penalties",
            "cross_tactic_rank_active_config",
            "cross_tactic_rank_active_defaults",
            "cross_tactic_rank_tie_breakers",
            "cross_tactic_pre_timing_rank",
            "cross_tactic_timing_estimate_allocation_policy",
            "cross_tactic_timing_estimate_allocation_stage",
            "cross_tactic_timing_estimate_request_index",
            "cross_tactic_timing_estimate_source_scope_key",
            "cross_tactic_timing_estimate_requested_per_tactic",
            "cross_tactic_timing_estimate_max_candidates",
            "cross_tactic_timing_estimate_per_tactic_quota",
            "cross_tactic_timing_estimate_skipped_duplicate_source_scope_count",
            "cross_tactic_rank_score_below_selection_floor",
            "cross_tactic_insufficient_rank_pruned",
            "cross_tactic_insufficient_rank_score",
            "cross_tactic_rank_score_margin",
            "cross_tactic_min_selectable_rank_score",
            "cross_tactic_min_selectable_rank_score_policy",
            "cross_tactic_rank_score_floor_message"
        )) {
            components.remove(key);
        }
        for (String key : List.of(
            "cross_tactic_changed_cell_rank_penalty",
            "cross_tactic_changed_net_rank_penalty",
            "cross_tactic_model_eligible_rank_penalty",
            "cross_tactic_incomplete_timing_fallback_penalty",
            "cross_tactic_critical_path_fallback_penalty",
            "cross_tactic_critical_path_fallback_penalty_model"
        )) {
            components.remove(key);
        }
    }

    private static TimingAllocationSummary allocateGlobalTimingEstimates(
        Collection<ReplicationCandidateEnvelope> envelopes
    ) {
        TimingAllocationSummary summary = new TimingAllocationSummary(
            TIMING_ALLOCATION_POLICY_DIVERSITY
        );
        if (envelopes == null || envelopes.isEmpty()) {
            return summary;
        }
        int maxTimingCandidates = 0;
        for (ReplicationCandidateEnvelope envelope : envelopes) {
            if (envelope != null) {
                maxTimingCandidates = Math.max(
                    maxTimingCandidates,
                    envelope.timingEstimateMaxCandidates
                );
            }
        }
        summary.maxTimingCandidates = maxTimingCandidates;
        if (maxTimingCandidates <= 0) {
            attachTimingAllocationSummary(envelopes, summary);
            return summary;
        }
        List<ReplicationCandidateEnvelope> ranked = ranked(envelopes);
        Map<ReplicationCandidateEnvelope, Integer> preTimingRanks = new LinkedHashMap<>();
        Map<String, List<ReplicationCandidateEnvelope>> candidatesByTactic = new LinkedHashMap<>();
        for (int index = 0; index < ranked.size(); index++) {
            ReplicationCandidateEnvelope envelope = ranked.get(index);
            int preTimingRank = index + 1;
            preTimingRanks.put(envelope, preTimingRank);
            envelope.tacticScoreComponents.put("cross_tactic_pre_timing_rank", preTimingRank);
            if (!envelope.needsTimingEstimate()) {
                continue;
            }
            candidatesByTactic
                .computeIfAbsent(envelope.replicationType, ignored -> new ArrayList<>())
                .add(envelope);
        }
        if (candidatesByTactic.isEmpty()) {
            attachTimingAllocationSummary(envelopes, summary);
            return summary;
        }
        for (String tactic : candidatesByTactic.keySet()) {
            summary.requestedPerTactic.put(tactic, 0);
            summary.skippedByTactic.put(tactic, 0);
        }

        List<ReplicationCandidateEnvelope> selected = new ArrayList<>();
        Set<String> selectedSourceScopes = new LinkedHashSet<>();
        int activeTacticCount = candidatesByTactic.size();
        int reserveSize = timingDiversityReserveSize(maxTimingCandidates, ranked);
        summary.diversityReserveSize = reserveSize;
        summary.diversityReserveEnabled = reserveSize > 0;
        int normalBudget = Math.max(1, maxTimingCandidates - reserveSize);
        int topGlobalCount = Math.min(
            normalBudget,
            Math.max(1, Math.min(activeTacticCount, maxTimingCandidates / 4))
        );
        for (ReplicationCandidateEnvelope envelope : ranked) {
            if (selected.size() >= topGlobalCount || selected.size() >= normalBudget) {
                break;
            }
            if (!envelope.needsTimingEstimate()) {
                continue;
            }
            requestTimingEstimate(
                envelope,
                "top_global_rank",
                selected,
                selectedSourceScopes,
                preTimingRanks,
                summary
            );
        }

        int perTacticQuota = Math.max(1, maxTimingCandidates / Math.max(1, activeTacticCount));
        summary.perTacticQuota = perTacticQuota;
        for (Map.Entry<String, List<ReplicationCandidateEnvelope>> entry : candidatesByTactic.entrySet()) {
            String tactic = entry.getKey();
            while (
                selected.size() < normalBudget
                    && summary.requestedPerTactic.getOrDefault(tactic, 0) < perTacticQuota
            ) {
                ReplicationCandidateEnvelope next = firstDiverseCandidate(
                    entry.getValue(),
                    selected,
                    selectedSourceScopes,
                    summary
                );
                if (next == null) {
                    break;
                }
                requestTimingEstimate(
                    next,
                    "per_tactic_quota_source_scope_dedup",
                    selected,
                    selectedSourceScopes,
                    preTimingRanks,
                    summary
                );
            }
        }

        for (ReplicationCandidateEnvelope envelope : ranked) {
            if (selected.size() >= normalBudget) {
                break;
            }
            if (!envelope.needsTimingEstimate() || selected.contains(envelope)) {
                continue;
            }
            requestTimingEstimate(
                envelope,
                "final_rank_fill",
                selected,
                selectedSourceScopes,
                preTimingRanks,
                summary
            );
        }

        Set<String> selectedTactics = selectedTactics(selected);
        for (int reserveIndex = 0; reserveIndex < reserveSize; reserveIndex++) {
            if (selected.size() >= maxTimingCandidates) {
                break;
            }
            ReplicationCandidateEnvelope reserveCandidate = firstDiversityReserveCandidate(
                ranked,
                selected,
                selectedSourceScopes,
                selectedTactics
            );
            if (reserveCandidate == null) {
                break;
            }
            requestTimingEstimate(
                reserveCandidate,
                "diversity_reserve_underrepresented_tactic_source",
                selected,
                selectedSourceScopes,
                preTimingRanks,
                summary
            );
            selectedTactics.add(reserveCandidate.replicationType);
            summary.diversityReserveUsed++;
        }

        for (ReplicationCandidateEnvelope envelope : ranked) {
            if (selected.size() >= maxTimingCandidates) {
                break;
            }
            if (!envelope.needsTimingEstimate() || selected.contains(envelope)) {
                continue;
            }
            requestTimingEstimate(
                envelope,
                "post_reserve_rank_fill",
                selected,
                selectedSourceScopes,
                preTimingRanks,
                summary
            );
        }

        int skippedRank = selected.size();
        for (ReplicationCandidateEnvelope envelope : ranked(envelopes)) {
            if (!envelope.needsTimingEstimate()) {
                continue;
            }
            skippedRank++;
            envelope.tacticScoreComponents.put(
                "cross_tactic_pre_timing_rank",
                preTimingRanks.getOrDefault(envelope, 0)
            );
            envelope.tacticScoreComponents.put(
                "cross_tactic_timing_estimate_source_scope_key",
                envelope.timingAllocationSourceScopeKey()
            );
            envelope.addTimingEstimateSkipped(
                skippedRank,
                "timing_estimate_max_candidates_exhausted"
            );
            recordTimingBudgetSkip(summary, envelope, skippedRank);
        }
        attachTimingAllocationSummary(envelopes, summary);
        return summary;
    }

    private static int timingDiversityReserveSize(
        int maxTimingCandidates,
        List<ReplicationCandidateEnvelope> ranked
    ) {
        if (maxTimingCandidates < TIMING_DIVERSITY_RESERVE_MIN_BUDGET) {
            return 0;
        }
        int safeNeedTimingCount = 0;
        if (ranked != null) {
            for (ReplicationCandidateEnvelope candidate : ranked) {
                if (candidate != null
                    && candidate.needsTimingEstimate()
                    && candidate.structurallySafeForTimingBudget()) {
                    safeNeedTimingCount++;
                }
            }
        }
        if (safeNeedTimingCount <= 1 || safeNeedTimingCount <= maxTimingCandidates) {
            return 0;
        }
        return Math.min(TIMING_DIVERSITY_RESERVE_MAX_SLOTS, Math.max(1, maxTimingCandidates / 8));
    }

    private static Set<String> selectedTactics(List<ReplicationCandidateEnvelope> selected) {
        Set<String> tactics = new LinkedHashSet<>();
        if (selected == null) {
            return tactics;
        }
        for (ReplicationCandidateEnvelope candidate : selected) {
            if (candidate != null) {
                tactics.add(candidate.replicationType);
            }
        }
        return tactics;
    }

    private static ReplicationCandidateEnvelope firstDiversityReserveCandidate(
        List<ReplicationCandidateEnvelope> ranked,
        List<ReplicationCandidateEnvelope> selected,
        Set<String> selectedSourceScopes,
        Set<String> selectedTactics
    ) {
        if (ranked == null || ranked.isEmpty()) {
            return null;
        }
        ReplicationCandidateEnvelope fallbackSameTacticNewScope = null;
        for (ReplicationCandidateEnvelope candidate : ranked) {
            if (
                candidate == null
                    || selected.contains(candidate)
                    || !candidate.needsTimingEstimate()
                    || !candidate.structurallySafeForTimingBudget()
            ) {
                continue;
            }
            String sourceScopeKey = candidate.timingAllocationSourceScopeKey();
            if (selectedSourceScopes != null && selectedSourceScopes.contains(sourceScopeKey)) {
                continue;
            }
            if (selectedTactics == null || !selectedTactics.contains(candidate.replicationType)) {
                return candidate;
            }
            if (fallbackSameTacticNewScope == null) {
                fallbackSameTacticNewScope = candidate;
            }
        }
        return fallbackSameTacticNewScope;
    }

    private static ReplicationCandidateEnvelope firstDiverseCandidate(
        List<ReplicationCandidateEnvelope> tacticCandidates,
        List<ReplicationCandidateEnvelope> selected,
        Set<String> selectedSourceScopes,
        TimingAllocationSummary summary
    ) {
        if (tacticCandidates == null || tacticCandidates.isEmpty()) {
            return null;
        }
        for (ReplicationCandidateEnvelope candidate : tacticCandidates) {
            if (
                candidate == null
                    || selected.contains(candidate)
                    || !candidate.needsTimingEstimate()
            ) {
                continue;
            }
            String sourceScopeKey = candidate.timingAllocationSourceScopeKey();
            if (selectedSourceScopes.contains(sourceScopeKey)) {
                summary.skippedDuplicateSourceScopeCount++;
                increment(summary.skippedByCapCounts, "duplicate_source_scope_dedup");
                recordDuplicateSourceScopeSkip(summary, candidate, sourceScopeKey);
                candidate.tacticScoreComponents.put(
                    "cross_tactic_timing_estimate_duplicate_source_scope_deferred",
                    true
                );
                candidate.tacticScoreComponents.put(
                    "cross_tactic_timing_estimate_source_scope_key",
                    sourceScopeKey
                );
                continue;
            }
            return candidate;
        }
        return null;
    }

    private static void recordDuplicateSourceScopeSkip(
        TimingAllocationSummary summary,
        ReplicationCandidateEnvelope envelope,
        String sourceScopeKey
    ) {
        if (
            summary == null
                || envelope == null
                || summary.skippedByCapExamples.size() >= TIMING_BUDGET_EXAMPLE_LIMIT
        ) {
            return;
        }
        Map<String, Object> example = new LinkedHashMap<>();
        example.put("cap", "duplicate_source_scope_dedup");
        example.put("replication_type", envelope.replicationType);
        example.put("source_cell", envelope.sourceCellName);
        example.put("source_net", envelope.sourceNetName);
        example.put("driver_pin", envelope.driverPin);
        example.put("source_scope_key", stringOrEmpty(sourceScopeKey));
        example.put("reason", "duplicate_source_scope_deferred_for_timing_budget_diversity");
        summary.skippedByCapExamples.add(example);
    }

    private static void requestTimingEstimate(
        ReplicationCandidateEnvelope envelope,
        String allocationStage,
        List<ReplicationCandidateEnvelope> selected,
        Set<String> selectedSourceScopes,
        Map<ReplicationCandidateEnvelope, Integer> preTimingRanks,
        TimingAllocationSummary summary
    ) {
        if (envelope == null || selected == null || selected.contains(envelope)) {
            return;
        }
        int requestIndex = selected.size() + 1;
        int preTimingRank = preTimingRanks == null
            ? 0
            : preTimingRanks.getOrDefault(envelope, 0);
        String sourceScopeKey = envelope.timingAllocationSourceScopeKey();
        envelope.tacticScoreComponents.put(
            "cross_tactic_timing_estimate_allocation_policy",
            TIMING_ALLOCATION_POLICY_DIVERSITY
        );
        envelope.tacticScoreComponents.put(
            "cross_tactic_timing_estimate_allocation_stage",
            stringOrEmpty(allocationStage)
        );
        envelope.tacticScoreComponents.put(
            "cross_tactic_timing_estimate_request_index",
            requestIndex
        );
        envelope.tacticScoreComponents.put("cross_tactic_pre_timing_rank", preTimingRank);
        envelope.tacticScoreComponents.put(
            "cross_tactic_timing_estimate_source_scope_key",
            sourceScopeKey
        );
        selected.add(envelope);
        if (selectedSourceScopes != null) {
            selectedSourceScopes.add(sourceScopeKey);
        }
        if (summary != null) {
            increment(summary.requestedPerTactic, envelope.replicationType);
            summary.selectedPreTimingRanks.add(preTimingRank);
            summary.selectedCandidateTactics.add(envelope.replicationType);
            summary.selectedCandidateSourceScopes.add(sourceScopeKey);
            summary.selectedCandidateDetails.add(
                timingAllocationCandidateDetail(
                    envelope,
                    preTimingRank,
                    requestIndex,
                    allocationStage,
                    sourceScopeKey
                )
            );
        }
        envelope.addTimingEstimate(requestIndex);
    }

    private static Map<String, Object> timingAllocationCandidateDetail(
        ReplicationCandidateEnvelope envelope,
        int preTimingRank,
        int requestIndex,
        String allocationStage,
        String sourceScopeKey
    ) {
        Map<String, Object> detail = new LinkedHashMap<>();
        detail.put("rank", preTimingRank);
        detail.put("request_index", requestIndex);
        detail.put("replication_type", envelope == null ? "" : envelope.replicationType);
        detail.put("source_cell", envelope == null ? "" : envelope.sourceCellName);
        detail.put("source_net", envelope == null ? "" : envelope.sourceNetName);
        detail.put("driver_pin", envelope == null ? "" : envelope.driverPin);
        detail.put("allocation_stage", stringOrEmpty(allocationStage));
        detail.put("source_scope_key", stringOrEmpty(sourceScopeKey));
        detail.put(
            "structural_budget_eligibility",
            envelope != null && envelope.structurallySafeForTimingBudget()
        );
        return detail;
    }

    private static void recordTimingBudgetSkip(
        TimingAllocationSummary summary,
        ReplicationCandidateEnvelope envelope,
        int skippedRank
    ) {
        if (summary == null || envelope == null) {
            return;
        }
        increment(summary.skippedByTactic, envelope.replicationType);
        increment(summary.skippedByCapCounts, "timing_estimate_max_candidates");
        if (summary.skippedByCapExamples.size() >= TIMING_BUDGET_EXAMPLE_LIMIT) {
            return;
        }
        Map<String, Object> example = new LinkedHashMap<>();
        example.put("cap", "timing_estimate_max_candidates");
        example.put("replication_type", envelope.replicationType);
        example.put("source_cell", envelope.sourceCellName);
        example.put("source_net", envelope.sourceNetName);
        example.put("driver_pin", envelope.driverPin);
        example.put("pre_timing_rank", envelope.tacticScoreComponents.getOrDefault(
            "cross_tactic_pre_timing_rank",
            0
        ));
        example.put("skip_rank", skippedRank);
        example.put("source_scope_key", envelope.timingAllocationSourceScopeKey());
        example.put("reason", "timing_estimate_max_candidates_exhausted");
        summary.skippedByCapExamples.add(example);
    }

    private static void attachTimingAllocationSummary(
        Collection<ReplicationCandidateEnvelope> envelopes,
        TimingAllocationSummary summary
    ) {
        if (envelopes == null || summary == null) {
            return;
        }
        for (ReplicationCandidateEnvelope envelope : envelopes) {
            if (envelope == null) {
                continue;
            }
            envelope.tacticScoreComponents.put(
                "cross_tactic_timing_estimate_allocation_policy",
                summary.policy
            );
            envelope.tacticScoreComponents.put(
                "cross_tactic_timing_estimate_requested_per_tactic",
                summary.requestedPerTactic
            );
            envelope.tacticScoreComponents.put(
                "cross_tactic_timing_estimate_max_candidates",
                summary.maxTimingCandidates
            );
            envelope.tacticScoreComponents.put(
                "cross_tactic_timing_estimate_per_tactic_quota",
                summary.perTacticQuota
            );
            envelope.tacticScoreComponents.put(
                "cross_tactic_timing_estimate_skipped_duplicate_source_scope_count",
                summary.skippedDuplicateSourceScopeCount
            );
            envelope.tacticScoreComponents.put(
                "cross_tactic_timing_estimate_selected_candidate_ranks",
                summary.selectedPreTimingRanks
            );
            envelope.tacticScoreComponents.put("budget_policy", TIMING_BUDGET_POLICY);
            envelope.tacticScoreComponents.put("timing_budget_policy", TIMING_BUDGET_POLICY);
            envelope.tacticScoreComponents.put("timing_budget_total", summary.maxTimingCandidates);
            envelope.tacticScoreComponents.put(
                "timing_budget_reserved_for_diversity",
                summary.diversityReserveSize
            );
            envelope.tacticScoreComponents.put(
                "timing_budget_used_by_tactic",
                summary.requestedPerTactic
            );
            envelope.tacticScoreComponents.put(
                "timing_budget_skipped_by_tactic",
                summary.skippedByTactic
            );
            envelope.tacticScoreComponents.put(
                "skipped_by_cap_counts",
                summary.skippedByCapCounts
            );
            envelope.tacticScoreComponents.put(
                "skipped_by_cap_examples",
                summary.skippedByCapExamples
            );
            envelope.tacticScoreComponents.put(
                "selected_timing_candidate_ranks",
                summary.selectedPreTimingRanks
            );
            envelope.tacticScoreComponents.put(
                "selected_timing_candidate_tactics",
                summary.selectedCandidateTactics
            );
            envelope.tacticScoreComponents.put(
                "selected_timing_candidate_source_scopes",
                summary.selectedCandidateSourceScopes
            );
            envelope.tacticScoreComponents.put(
                "duplicate_source_scope_skip_count",
                summary.skippedDuplicateSourceScopeCount
            );
            envelope.tacticScoreComponents.put("cross_tactic_rank_prune_count", 0);
            envelope.tacticScoreComponents.put("timing_allocation_policy", summary.policy);
            envelope.tacticScoreComponents.put(
                "diversity_reserve_enabled",
                summary.diversityReserveEnabled
            );
            envelope.tacticScoreComponents.put(
                "diversity_reserve_size",
                summary.diversityReserveSize
            );
            envelope.tacticScoreComponents.put(
                "candidate_survival_policy",
                CANDIDATE_SURVIVAL_POLICY
            );
            envelope.tacticScoreComponents.put("hard_cap_policy", HARD_CAP_POLICY);
            envelope.tacticScoreComponents.put(
                "rank_prune_reason_counts",
                Map.of()
            );
            envelope.tacticScoreComponents.put(
                "timing_candidate_selection_trace",
                summary.selectedCandidateDetails
            );
        }
    }

    private static final class TimingAllocationSummary {
        private final String policy;
        private final Map<String, Integer> requestedPerTactic = new LinkedHashMap<>();
        private final Map<String, Integer> skippedByTactic = new LinkedHashMap<>();
        private final Map<String, Integer> skippedByCapCounts = new LinkedHashMap<>();
        private final List<Integer> selectedPreTimingRanks = new ArrayList<>();
        private final List<String> selectedCandidateTactics = new ArrayList<>();
        private final List<String> selectedCandidateSourceScopes = new ArrayList<>();
        private final List<Map<String, Object>> selectedCandidateDetails = new ArrayList<>();
        private final List<Map<String, Object>> skippedByCapExamples = new ArrayList<>();
        private int maxTimingCandidates;
        private int perTacticQuota;
        private int skippedDuplicateSourceScopeCount;
        private boolean diversityReserveEnabled;
        private int diversityReserveSize;
        private int diversityReserveUsed;

        private TimingAllocationSummary(String policy) {
            this.policy = stringOrEmpty(policy);
            this.maxTimingCandidates = 0;
            this.perTacticQuota = 0;
            this.skippedDuplicateSourceScopeCount = 0;
            this.diversityReserveEnabled = false;
            this.diversityReserveSize = 0;
            this.diversityReserveUsed = 0;
        }
    }

    private static final Comparator<ReplicationCandidateEnvelope> COMPARATOR =
        Comparator
            .comparingDouble(
                (ReplicationCandidateEnvelope envelope) -> envelope.crossTacticEffectiveRankScore
            ).reversed()
            .thenComparing(
                Comparator.comparingInt(
                    ReplicationCandidateEnvelope::rankConfidenceBucket
                ).reversed()
            )
            .thenComparing(
                Comparator.comparing(
                    (ReplicationCandidateEnvelope envelope) -> envelope.criticalSinkMoved
                ).reversed()
            )
            .thenComparingInt(ReplicationCandidateEnvelope::structuralRankOrMax)
            .thenComparing(
                Comparator.comparingDouble(
                    ReplicationCandidateEnvelope::plannerFallbackTieBreaker
                ).reversed()
            )
            .thenComparingInt(envelope -> envelope.changedCellCount)
            .thenComparingInt(envelope -> envelope.changedNetCount)
            .thenComparing(envelope -> envelope.replicationType)
            .thenComparing(envelope -> envelope.sourceCellName)
            .thenComparing(envelope -> envelope.sourceNetName)
            .thenComparing(envelope -> envelope.driverPin)
            .thenComparing(envelope -> envelope.tieBreaker);

    public static String optionalStringField(String json, String fieldName) {
        if (json == null || json.isEmpty()) {
            return "";
        }
        String marker = "\"" + fieldName + "\"";
        int key = json.indexOf(marker);
        if (key < 0) {
            return "";
        }
        int colon = json.indexOf(':', key + marker.length());
        if (colon < 0) {
            return "";
        }
        int index = colon + 1;
        while (index < json.length() && Character.isWhitespace(json.charAt(index))) {
            index++;
        }
        if (index >= json.length() || json.charAt(index) != '"') {
            return "";
        }
        index++;
        StringBuilder value = new StringBuilder();
        boolean escaped = false;
        while (index < json.length()) {
            char ch = json.charAt(index++);
            if (escaped) {
                value.append(ch);
                escaped = false;
                continue;
            }
            if (ch == '\\') {
                escaped = true;
                continue;
            }
            if (ch == '"') {
                return value.toString();
            }
            value.append(ch);
        }
        return "";
    }

    public static int intComponent(Map<String, Object> components, String key, int fallback) {
        Object value = components == null ? null : components.get(key);
        return value instanceof Number number ? number.intValue() : fallback;
    }

    public static double doubleComponent(
        Map<String, Object> components,
        String key,
        double fallback
    ) {
        Object value = components == null ? null : components.get(key);
        return value instanceof Number number ? number.doubleValue() : fallback;
    }

    public static Double optionalDoubleComponent(Map<String, Object> components, String key) {
        Object value = components == null ? null : components.get(key);
        return value instanceof Number number ? number.doubleValue() : null;
    }

    public static boolean booleanComponent(
        Map<String, Object> components,
        String key,
        boolean fallback
    ) {
        Object value = components == null ? null : components.get(key);
        return value instanceof Boolean bool ? bool : fallback;
    }

    public static String stringComponent(Map<String, Object> components, String key) {
        Object value = components == null ? null : components.get(key);
        return value == null ? "" : String.valueOf(value);
    }

    private static RankEvidence computeRankEvidence(
        double plannerScore,
        String admissionTier,
        String rwTimingModelStatus,
        double rwTimingCandidateOrderingScore,
        int changedCellCount,
        int changedNetCount,
        Map<String, Object> components
    ) {
        if (structuralRankMode(components)) {
            Map<String, Object> penalties = new LinkedHashMap<>();
            penalties.put("admission_tier", admissionTier);
            penalties.put("changed_cell_count", changedCellCount);
            penalties.put("changed_net_count", changedNetCount);
            penalties.put("structural_rank", intComponent(components, "structural_rank", 0));
            penalties.put(
                "tactic_local_structural_rank",
                intComponent(components, "tactic_local_structural_rank", 0)
            );
            penalties.put("timing_model_used_for_rank", false);
            return new RankEvidence(
                0.0,
                STRUCTURAL_TACTIC_LOCAL_RANK_SOURCE,
                1,
                "structural_rank",
                false,
                penalties,
                rankerPolicy(components)
            );
        }
        String outputModelStatus = stringComponent(components, "rw_timing_output_model_status");
        boolean outputTimingComplete =
            TimingEstimateModels.MODEL_STATUS_COMPLETE.equals(outputModelStatus);
        boolean overallTimingComplete =
            TimingEstimateModels.MODEL_STATUS_COMPLETE.equals(rwTimingModelStatus);
        boolean usefulTimingScore = Double.isFinite(rwTimingCandidateOrderingScore)
            && rwTimingCandidateOrderingScore != -Double.MAX_VALUE;
        RankerPolicy policy = rankerPolicy(components);
        double baseScore;
        String scoreSource;
        boolean fallbackUsed = false;
        int confidenceBucket;
        String confidenceLabel;
        if (usefulTimingScore && overallTimingComplete) {
            baseScore = rwTimingCandidateOrderingScore;
            scoreSource = "rw_timing_complete_normalized_benefit";
            confidenceBucket = 3;
            confidenceLabel = "complete_timing";
        } else if (usefulTimingScore && outputTimingComplete) {
            baseScore = rwTimingCandidateOrderingScore;
            scoreSource = "rw_timing_output_model_partial_boundary_normalized_benefit";
            confidenceBucket = 2;
            confidenceLabel = "partial_timing";
        } else if (usefulTimingScore && !TimingEstimateModels.MODEL_STATUS_UNAVAILABLE.equals(
            rwTimingModelStatus
        )) {
            baseScore = rwTimingCandidateOrderingScore;
            scoreSource = "rw_timing_partial_normalized_benefit";
            confidenceBucket = 2;
            confidenceLabel = "partial_timing";
        } else {
            baseScore = plannerScore - policy.incompleteTimingFallbackPenalty;
            scoreSource = "planner_score_fallback_no_timing_model";
            fallbackUsed = true;
            confidenceBucket = 1;
            confidenceLabel = "planner_fallback";
        }
        Map<String, Object> penalties = new LinkedHashMap<>();
        double admissionPenalty = admissionTierPenalty(admissionTier, policy);
        double changedCellPenalty = Math.max(0, changedCellCount) * policy.changedCellPenalty;
        double changedNetPenalty = Math.max(0, changedNetCount) * policy.changedNetPenalty;
        double criticalPathFallbackPenalty = fallbackUsed
            ? nonNegativeDoubleComponent(
                components,
                "cross_tactic_critical_path_fallback_penalty",
                0.0
            )
            : 0.0;
        penalties.put("admission_tier_penalty", roundedRankMetric(admissionPenalty));
        penalties.put("changed_cell_penalty", roundedRankMetric(changedCellPenalty));
        penalties.put("changed_net_penalty", roundedRankMetric(changedNetPenalty));
        penalties.put(
            "critical_path_fallback_penalty",
            roundedRankMetric(criticalPathFallbackPenalty)
        );
        penalties.put(
            "critical_path_index",
            components == null ? 0 : components.getOrDefault("critical_path_index", 0)
        );
        penalties.put(
            "critical_path_slack_deficit_ps",
            components == null
                ? 0.0
                : components.getOrDefault("critical_path_slack_deficit_ps", 0.0)
        );
        penalties.put(
            "incomplete_timing_fallback_penalty",
            fallbackUsed ? policy.incompleteTimingFallbackPenalty : 0.0
        );
        penalties.put("admission_tier", admissionTier);
        penalties.put("changed_cell_count", changedCellCount);
        penalties.put("changed_net_count", changedNetCount);
        double effective = baseScore
            - admissionPenalty
            - changedCellPenalty
            - changedNetPenalty
            - criticalPathFallbackPenalty;
        return new RankEvidence(
            roundedRankMetric(effective),
            scoreSource,
            confidenceBucket,
            confidenceLabel,
            fallbackUsed,
            penalties,
            policy
        );
    }

    private static void putCrossTacticRankEvidence(
        Map<String, Object> components,
        RankEvidence evidence
    ) {
        if (components == null || evidence == null) {
            return;
        }
        components.put("cross_tactic_ranker_policy", CROSS_TACTIC_RANKER_POLICY);
        components.put("cross_tactic_rank_score_units", CROSS_TACTIC_RANK_SCORE_UNITS);
        components.put(
            "cross_tactic_rank_primary_signal",
            evidence.incompleteTimingFallbackUsed
                ? "planner_score"
                : "rw_timing_candidate_ordering_score"
        );
        components.put("cross_tactic_effective_rank_score", evidence.effectiveRankScore);
        components.put("cross_tactic_rank_score_source", evidence.scoreSource);
        components.put("cross_tactic_rank_confidence_bucket", evidence.confidenceBucket);
        components.put("cross_tactic_rank_confidence_label", evidence.confidenceLabel);
        components.put(
            "cross_tactic_incomplete_timing_fallback_used",
            evidence.incompleteTimingFallbackUsed
        );
        components.put("cross_tactic_rank_penalties", evidence.penalties);
        components.put("cross_tactic_rank_active_config", evidence.policy.toMap());
        components.put("cross_tactic_rank_active_defaults", evidence.policy.toMap());
        components.put("cross_tactic_rank_tie_breakers", CROSS_TACTIC_RANK_TIE_BREAKERS);
    }

    private static double admissionTierPenalty(String admissionTier, RankerPolicy policy) {
        if (ReplicationModels.PlannerAdmissionTier.MODEL_ELIGIBLE.name().equals(admissionTier)) {
            return policy.modelEligiblePenalty;
        }
        return 0.0;
    }

    private static RankerPolicy rankerPolicy(Map<String, Object> components) {
        return new RankerPolicy(
            nonNegativeDoubleComponent(
                components,
                "cross_tactic_incomplete_timing_fallback_penalty",
                DEFAULT_INCOMPLETE_TIMING_FALLBACK_PENALTY
            ),
            nonNegativeDoubleComponent(
                components,
                "cross_tactic_model_eligible_rank_penalty",
                DEFAULT_MODEL_ELIGIBLE_RANK_PENALTY
            ),
            nonNegativeDoubleComponent(
                components,
                "cross_tactic_changed_cell_rank_penalty",
                DEFAULT_CHANGED_CELL_RANK_PENALTY
            ),
            nonNegativeDoubleComponent(
                components,
                "cross_tactic_changed_net_rank_penalty",
                DEFAULT_CHANGED_NET_RANK_PENALTY
            )
        );
    }

    private static RankerPolicy rankerPolicyForSummary(
        Collection<ReplicationCandidateEnvelope> envelopes
    ) {
        if (envelopes != null) {
            for (ReplicationCandidateEnvelope envelope : envelopes) {
                if (envelope != null) {
                    return rankerPolicy(envelope.tacticScoreComponents);
                }
            }
        }
        return rankerPolicy(Map.of());
    }

    private int rankConfidenceBucket() {
        return intComponent(
            tacticScoreComponents,
            "cross_tactic_rank_confidence_bucket",
            0
        );
    }

    private double plannerFallbackTieBreaker() {
        String source = stringComponent(tacticScoreComponents, "cross_tactic_rank_score_source");
        return source.startsWith("planner_score_fallback") ? plannerScore : 0.0;
    }

    private int structuralRankOrMax() {
        int rank = intComponent(tacticScoreComponents, "tactic_local_structural_rank", 0);
        return rank > 0 ? rank : Integer.MAX_VALUE;
    }

    private static boolean structuralRankMode(Map<String, Object> components) {
        return components != null
            && StructuralRanker.POLICY.equals(
                stringComponent(components, "structural_rank_policy")
            );
    }

    private static double nonNegativeDoubleComponent(
        Map<String, Object> components,
        String key,
        double fallback
    ) {
        double value = doubleComponent(components, key, fallback);
        return Double.isFinite(value) && value >= 0.0 ? value : fallback;
    }

    private static double roundedRankMetric(double value) {
        if (!Double.isFinite(value)) {
            return value;
        }
        return Math.round(value * 1000000.0) / 1000000.0;
    }

    private static String stringOrEmpty(String value) {
        return value == null ? "" : value;
    }

    private static int mapInt(Map<?, ?> values, String key, int fallback) {
        if (values == null) {
            return fallback;
        }
        Object value = values.get(key);
        return value instanceof Number number ? number.intValue() : fallback;
    }

    private static final class EnvelopeStructuralCandidate {
        private final ReplicationCandidateEnvelope envelope;
        private final ClusteredCandidate candidate;

        private EnvelopeStructuralCandidate(
            ReplicationCandidateEnvelope envelope,
            ClusteredCandidate candidate
        ) {
            this.envelope = envelope;
            this.candidate = candidate;
        }
    }

    public static final class SandboxSelectionContext {
        private final boolean enabled;
        private final Path originalDcp;
        private final int workerCount;

        private SandboxSelectionContext(boolean enabled, Path originalDcp, int workerCount) {
            this.enabled = enabled;
            this.originalDcp = originalDcp;
            this.workerCount = Math.max(1, workerCount);
        }

        public static SandboxSelectionContext disabled() {
            return new SandboxSelectionContext(false, null, 1);
        }

        public static SandboxSelectionContext enabled(Path originalDcp, int workerCount) {
            if (originalDcp == null) {
                throw new IllegalArgumentException("sandbox original DCP path is required");
            }
            return new SandboxSelectionContext(true, originalDcp, workerCount);
        }

        public boolean enabled() {
            return enabled;
        }

        public Path originalDcp() {
            return originalDcp;
        }

        public int workerCount() {
            return workerCount;
        }
    }

    private static final class CandidateSandboxPlan {
        private final ClusteredCandidate candidate;
        private final ReplicationCandidateEnvelope envelope;
        private final int rank;
        private final String planJson;

        private CandidateSandboxPlan(
            ClusteredCandidate candidate,
            ReplicationCandidateEnvelope envelope,
            int rank,
            String planJson
        ) {
            this.candidate = candidate;
            this.envelope = envelope;
            this.rank = rank;
            this.planJson = planJson;
        }
    }

    private static final class RankEvidence {
        private final double effectiveRankScore;
        private final String scoreSource;
        private final int confidenceBucket;
        private final String confidenceLabel;
        private final boolean incompleteTimingFallbackUsed;
        private final Map<String, Object> penalties;
        private final RankerPolicy policy;

        private RankEvidence(
            double effectiveRankScore,
            String scoreSource,
            int confidenceBucket,
            String confidenceLabel,
            boolean incompleteTimingFallbackUsed,
            Map<String, Object> penalties,
            RankerPolicy policy
        ) {
            this.effectiveRankScore = effectiveRankScore;
            this.scoreSource = scoreSource;
            this.confidenceBucket = Math.max(0, confidenceBucket);
            this.confidenceLabel = stringOrEmpty(confidenceLabel);
            this.incompleteTimingFallbackUsed = incompleteTimingFallbackUsed;
            this.penalties = penalties == null ? Map.of() : new LinkedHashMap<>(penalties);
            this.policy = policy == null ? rankerPolicy(Map.of()) : policy;
        }
    }

    private static final class EquivalentDriverSandboxPruneResult {
        private final List<ReplicationCandidateEnvelope> rankedAfterPrune;
        private final boolean prunedAllEquivalentDrivers;
        private final int prunedEquivalentDriverCount;

        private EquivalentDriverSandboxPruneResult(
            List<ReplicationCandidateEnvelope> rankedAfterPrune,
            boolean prunedAllEquivalentDrivers,
            int prunedEquivalentDriverCount
        ) {
            this.rankedAfterPrune = rankedAfterPrune == null ? List.of() : rankedAfterPrune;
            this.prunedAllEquivalentDrivers = prunedAllEquivalentDrivers;
            this.prunedEquivalentDriverCount = Math.max(0, prunedEquivalentDriverCount);
        }
    }

    private static final class EquivalentDriverCurrentWiringBaselineResult {
        private final int prunedCount;
        private final int incompleteConfidenceCount;

        private EquivalentDriverCurrentWiringBaselineResult(
            int prunedCount,
            int incompleteConfidenceCount
        ) {
            this.prunedCount = Math.max(0, prunedCount);
            this.incompleteConfidenceCount = Math.max(0, incompleteConfidenceCount);
        }
    }

    private static final class EquivalentDriverBaselineComparison {
        private final boolean shouldPrune;
        private final boolean confidenceIncomplete;
        private final boolean candidateBeatsBaseline;
        private final String status;
        private final String pruneReason;
        private final String message;

        private EquivalentDriverBaselineComparison(
            boolean shouldPrune,
            boolean confidenceIncomplete,
            boolean candidateBeatsBaseline,
            String status,
            String pruneReason,
            String message
        ) {
            this.shouldPrune = shouldPrune;
            this.confidenceIncomplete = confidenceIncomplete;
            this.candidateBeatsBaseline = candidateBeatsBaseline;
            this.status = stringOrEmpty(status);
            this.pruneReason = stringOrEmpty(pruneReason);
            this.message = stringOrEmpty(message);
        }
    }

    private static final class RankerPolicy {
        private final double incompleteTimingFallbackPenalty;
        private final double modelEligiblePenalty;
        private final double changedCellPenalty;
        private final double changedNetPenalty;

        private RankerPolicy(
            double incompleteTimingFallbackPenalty,
            double modelEligiblePenalty,
            double changedCellPenalty,
            double changedNetPenalty
        ) {
            this.incompleteTimingFallbackPenalty = incompleteTimingFallbackPenalty;
            this.modelEligiblePenalty = modelEligiblePenalty;
            this.changedCellPenalty = changedCellPenalty;
            this.changedNetPenalty = changedNetPenalty;
        }

        private Map<String, Object> toMap() {
            Map<String, Object> config = new LinkedHashMap<>();
            config.put(
                "incomplete_timing_fallback_penalty",
                incompleteTimingFallbackPenalty
            );
            config.put("model_eligible_rank_penalty", modelEligiblePenalty);
            config.put("changed_cell_rank_penalty", changedCellPenalty);
            config.put("changed_net_rank_penalty", changedNetPenalty);
            return config;
        }
    }
}
