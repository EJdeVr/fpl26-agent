package com.fpl26.rw.edit;

import com.fpl26.rw.context.WorkerTimingContext;
import com.fpl26.rw.sandbox.SandboxEditPlan;
import com.fpl26.rw.sandbox.SandboxMeasurement;
import com.fpl26.rw.sandbox.SandboxRequest;
import com.fpl26.rw.sandbox.SandboxResult;
import com.fpl26.rw.sandbox.SandboxRunner;
import com.fpl26.rw.sandbox.SandboxTimingMeasurement;

import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public final class ReplicationCandidateEnvelope {
    public static final String CLUSTERED_SANDBOX_INFRASTRUCTURE_FAILURE =
        "clustered_sandbox_infrastructure_failure";
    public static final String CLUSTERED_SANDBOX_ORIGINAL_NOOP_WINS =
        "clustered_sandbox_original_noop_wins";
    public static final String CLUSTERED_SANDBOX_AFFECTED_PATH_TIMING_UNAVAILABLE =
        "clustered_sandbox_affected_path_timing_unavailable";
    public static final String CLUSTERED_SANDBOX_AFFECTED_PATH_TIMING_TIE =
        "clustered_sandbox_affected_path_timing_tie";
    public static final String CLUSTERED_SANDBOX_MISSING_TIMING_CONTEXT =
        "missing_or_invalid_timing_context";

    private static final int STRUCTURAL_SUMMARY_LIMIT = 8;
    private static final List<String> ROOT_DIAGNOSTIC_KEYS = List.of(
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
        "sandbox_deduped_candidates",
        "sandbox_omitted_tactic_leaders",
        "structural_summary_counters",
        "timing_model_used_for_rank",
        "proof_completeness_used_for_rank",
        "sandbox_confidence_used_for_rank",
        "planning_root_key",
        "planning_root_rank",
        "planning_root_cheap_score",
        "planning_root_selection_reason",
        "planning_root_evidence_count",
        "planning_root_critical_sink_count",
        "planning_root_best_slack_ns",
        "planning_root_best_slack_deficit_ps",
        "planning_root_selection",
        "sandbox_enabled",
        "sandbox_executed",
        "sandbox_skip_reason",
        "selected_by",
        "sandbox_timing_mode",
        "sandbox_path_ensemble_size",
        "sandbox_critical_path_count",
        "sandbox_critical_path_indices",
        "sandbox_worker_count",
        "sandbox_execution_mode",
        "sandbox_parallel_candidate_count",
        "sandbox_candidate_count",
        "sandbox_original_noop_result",
        "sandbox_results",
        "sandbox_selected_candidate_id",
        "sandbox_noop_won",
        "sandbox_score_mode",
        "noop_score_ps",
        "best_edit_score_ps",
        "sandbox_score_ps",
        "sandbox_worst_full_path_probe_delay_ps",
        "noop_worst_rw_delay_ps",
        "edit_worst_rw_delay_ps",
        "sandbox_delta_ps",
        "sandbox_status",
        "sandbox_decision_kind",
        "sandbox_decision_reason",
        "sandbox_decision_message",
        "sandbox_failure_reason",
        "sandbox_failure_classification",
        "sandbox_failure_kind",
        "cross_tactic_candidate_ranker",
        "cross_tactic_final_rank",
        "cross_tactic_ranked_candidate_count"
    );

    @FunctionalInterface
    public interface PlanJsonFactory {
        String buildPlanJson(int finalSelectedRank, int rankedCandidateCount);
    }

    @FunctionalInterface
    public interface SandboxPlanFactory {
        SandboxEditPlan buildSandboxEditPlan(
            int finalSelectedRank,
            int rankedCandidateCount,
            WorkerTimingContext timingContext
        );
    }

    @FunctionalInterface
    public interface SuppressedCandidateRecorder {
        void record(ReplicationCandidateEnvelope candidate, String scopeDigest);
    }

    @FunctionalInterface
    public interface PrunedCandidateRecorder {
        void record(ReplicationCandidateEnvelope candidate, String reason);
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
    public final Map<String, Object> tacticScoreComponents;
    public final String tieBreaker;
    private final PlanJsonFactory planJsonFactory;
    private final SandboxPlanFactory sandboxPlanFactory;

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
        String unusedStatus,
        double unusedOrderingScore,
        Double unusedBenefit,
        boolean prunedByRemovedRanker,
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
            unusedStatus,
            unusedOrderingScore,
            unusedBenefit,
            prunedByRemovedRanker,
            tacticScoreComponents,
            tieBreaker,
            planJsonFactory,
            null,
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
        String unusedStatus,
        double unusedOrderingScore,
        Double unusedBenefit,
        boolean prunedByRemovedRanker,
        Map<String, Object> tacticScoreComponents,
        String tieBreaker,
        PlanJsonFactory planJsonFactory,
        SandboxPlanFactory sandboxPlanFactory,
        int unusedBudget,
        Object unusedEstimator,
        Object unusedSkipper,
        Runnable unusedPrunedRecorder
    ) {
        this.replicationType = stringOrEmpty(replicationType);
        this.sourceCellName = stringOrEmpty(sourceCellName);
        this.sourceNetName = stringOrEmpty(sourceNetName);
        this.driverPin = stringOrEmpty(driverPin);
        this.plannerScore = plannerScore;
        this.admissionTier = stringOrEmpty(admissionTier);
        this.criticalSinkMoved = criticalSinkMoved;
        this.movedSinkCount = Math.max(0, movedSinkCount);
        this.replicaCount = Math.max(0, replicaCount);
        this.changedCellCount = Math.max(0, changedCellCount);
        this.changedNetCount = Math.max(0, changedNetCount);
        this.tacticScoreComponents = tacticScoreComponents == null
            ? new LinkedHashMap<>()
            : tacticScoreComponents;
        this.tieBreaker = stringOrEmpty(tieBreaker);
        this.planJsonFactory = planJsonFactory;
        this.sandboxPlanFactory = sandboxPlanFactory;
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
        String unusedStatus,
        double unusedOrderingScore,
        Double unusedBenefit,
        boolean prunedByRemovedRanker,
        Map<String, Object> tacticScoreComponents,
        String tieBreaker,
        PlanJsonFactory planJsonFactory,
        int unusedBudget,
        Object unusedEstimator,
        Object unusedSkipper,
        Runnable unusedPrunedRecorder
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
            unusedStatus,
            unusedOrderingScore,
            unusedBenefit,
            prunedByRemovedRanker,
            tacticScoreComponents,
            tieBreaker,
            planJsonFactory,
            null,
            unusedBudget,
            unusedEstimator,
            unusedSkipper,
            unusedPrunedRecorder
        );
    }

    public String buildPlanJson(int finalSelectedRank, int rankedCandidateCount) {
        if (planJsonFactory == null) {
            return "";
        }
        return planJsonFactory.buildPlanJson(finalSelectedRank, rankedCandidateCount);
    }

    public SandboxEditPlan buildSandboxEditPlan(
        int finalSelectedRank,
        int rankedCandidateCount,
        WorkerTimingContext timingContext
    ) {
        if (sandboxPlanFactory == null) {
            return null;
        }
        return sandboxPlanFactory.buildSandboxEditPlan(
            finalSelectedRank,
            rankedCandidateCount,
            timingContext
        );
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
        evidence.put("tie_breaker", tieBreaker);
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
            "destination_fanout_growth",
            tacticScoreComponents.getOrDefault("destination_fanout_growth", 0)
        );
        evidence.put(
            "destination_span_growth",
            tacticScoreComponents.getOrDefault("destination_span_growth", 0)
        );
        evidence.put(
            "destination_critical_touch_count",
            tacticScoreComponents.getOrDefault("destination_critical_touch_count", 0)
        );
        evidence.put("edit_size", tacticScoreComponents.getOrDefault("edit_size", Map.of()));
        for (String key : ROOT_DIAGNOSTIC_KEYS) {
            if (tacticScoreComponents.containsKey(key) && !evidence.containsKey(key)) {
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
        List<EnvelopeStructuralCandidate> structural = structuralCandidatesForSelection(envelopes);
        List<ClusteredCandidate> rankedCandidates =
            StructuralRanker.rankGlobally(clusteredCandidates(structural));
        Map<String, ReplicationCandidateEnvelope> byId = envelopesByCandidateId(structural);
        List<ReplicationCandidateEnvelope> ranked = new ArrayList<>();
        for (ClusteredCandidate candidate : rankedCandidates) {
            ReplicationCandidateEnvelope envelope = byId.get(candidate.candidateId());
            if (envelope != null) {
                ranked.add(envelope);
            }
        }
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
            null,
            SandboxSelectionContext.disabled()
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
        List<ClusteredCandidate> rankedCandidates =
            StructuralRanker.rankGlobally(clusteredCandidates(structuralCandidates));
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
        if (context.enabled() && !context.hasUsableTimingContext()) {
            return selectStructuralLeaderAfterSkippedSandbox(
                rankedCandidates,
                considerationSet,
                envelopesByCandidateId,
                selectionCounters,
                suppressedScopes,
                suppressedCandidateRecorder,
                context,
                CLUSTERED_SANDBOX_MISSING_TIMING_CONTEXT
            );
        }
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
            ReplicationCandidateEnvelope envelope = envelopesByCandidateId.get(
                candidate.candidateId()
            );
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

    private static String selectStructuralLeaderAfterSkippedSandbox(
        List<ClusteredCandidate> rankedCandidates,
        FinalConsiderationSetBuilder.Result considerationSet,
        Map<String, ReplicationCandidateEnvelope> envelopesByCandidateId,
        Map<String, Object> selectionCounters,
        Collection<String> suppressedScopes,
        SuppressedCandidateRecorder suppressedCandidateRecorder,
        SandboxSelectionContext context,
        String skipReason
    ) {
        int rank = 0;
        for (ClusteredCandidate candidate : rankedCandidates) {
            rank++;
            ReplicationCandidateEnvelope envelope = envelopesByCandidateId.get(
                candidate.candidateId()
            );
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
                true,
                context == null ? 1 : context.workerCount(),
                considerationSet == null ? 0 : considerationSet.candidates().size(),
                null,
                candidate.candidateId(),
                skipReason,
                "sandbox_skipped_structural_leader_used"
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
        ReplicationCandidateEnvelope structuralLeaderEnvelope = leaderEnvelope(
            rankedCandidates,
            envelopesByCandidateId
        );
        Map<String, SandboxCandidateEntry> sandboxEntriesByCandidateId = new LinkedHashMap<>();
        FinalConsiderationSetBuilder.Result sandboxPool;
        try {
            sandboxPool = FinalConsiderationSetBuilder
                .fromCandidates(rankedCandidates)
                .buildSandboxPoolLazily(
                    rankedCandidates,
                    rankedCandidates.size(),
                    considerationSet.structuralLeaderCandidateId(),
                    (candidate, rank) -> {
                        ReplicationCandidateEnvelope envelope = envelopesByCandidateId.get(
                            candidate.candidateId()
                        );
                        if (envelope == null || rank <= 0) {
                            return null;
                        }
                        String planJson = candidate.buildPlanJson(rank, rankedCandidates.size());
                        String scopeDigest = optionalStringField(planJson, "scope_digest");
                        if (suppressedScopes != null && suppressedScopes.contains(scopeDigest)) {
                            if (suppressedCandidateRecorder != null) {
                                suppressedCandidateRecorder.record(envelope, scopeDigest);
                            }
                            return null;
                        }
                        SandboxEditPlan editPlan = candidate.buildSandboxEditPlan(
                            rank,
                            rankedCandidates.size(),
                            context.timingContext()
                        );
                        if (editPlan == null) {
                            return null;
                        }
                        String operationKey = sandboxEditPlanOperationKey(editPlan);
                        SandboxCandidateEntry entry = new SandboxCandidateEntry(
                            candidate,
                            envelope,
                            editPlan,
                            operationKey,
                            rank,
                            planJson
                        );
                        sandboxEntriesByCandidateId.put(candidate.candidateId(), entry);
                        return entry;
                    }
                );
        } catch (RuntimeException exc) {
            return failSandboxInfrastructure(
                structuralLeaderEnvelope,
                context,
                considerationSet,
                prunedCandidateRecorder,
                null,
                exc.getClass().getName(),
                exc.getMessage() == null ? "" : exc.getMessage()
            );
        }
        Map<String, Object> sandboxSelectionCounters = structuralSelectionCounters(
            envelopesByCandidateId.values(),
            rankedCandidates,
            sandboxPool
        );
        Map<String, CandidateSandboxPlan> sandboxPlansById = new LinkedHashMap<>();
        List<SandboxEditPlan> editPlans = new ArrayList<>();
        for (ClusteredCandidate candidate : sandboxPool.candidates()) {
            SandboxCandidateEntry entry = sandboxEntriesByCandidateId.get(candidate.candidateId());
            if (entry == null || entry.envelope() == null) {
                continue;
            }
            CandidateSandboxPlan sandboxPlan = new CandidateSandboxPlan(
                candidate,
                entry.envelope(),
                entry.structuralRank(),
                entry.planJson()
            );
            sandboxPlan.envelope.attachStructuralSelectionDiagnostics(
                rankedStructuralCandidateSummary(rankedCandidates, sandboxPlan.rank),
                sandboxPool,
                sandboxSelectionCounters,
                sandboxPlan.rank
            );
            sandboxPlansById.put(candidate.candidateId(), sandboxPlan);
            editPlans.add(entry.editPlan());
        }
        SandboxResult result = new SandboxRunner().run(
            new SandboxRequest(
                context.originalDcp(),
                editPlans,
                context.workerCount(),
                context.timingContext(),
                context.probeBudget()
            )
        );
        if (SandboxResult.STATUS_INCONCLUSIVE.equals(result.status())) {
            return selectStructuralLeaderAfterInconclusiveSandbox(
                rankedCandidates,
                sandboxPlansById,
                structuralLeaderEnvelope,
                context,
                sandboxPool,
                sandboxSelectionCounters,
                editPlans.size(),
                result,
                result.decisionReason().isEmpty()
                    ? CLUSTERED_SANDBOX_AFFECTED_PATH_TIMING_UNAVAILABLE
                    : result.decisionReason(),
                result.decisionKind().isEmpty()
                    ? "planner_confidence_inconclusive_structural_leader_used"
                    : result.decisionKind()
            );
        }
        SandboxMeasurement original = result.originalNoopMeasurement();
        if (!SandboxResult.STATUS_OK.equals(result.status())) {
            SandboxMeasurement failureMeasurement = sandboxFailureMeasurement(result);
            String exceptionClass = !result.exceptionClass().isEmpty()
                ? result.exceptionClass()
                : failureMeasurement == null || failureMeasurement.exceptionClass().isEmpty()
                    ? result.decisionKind().isEmpty()
                        ? "sandbox_execution_failed"
                        : result.decisionKind()
                    : failureMeasurement.exceptionClass();
            String exceptionMessage = !result.exceptionMessage().isEmpty()
                ? result.exceptionMessage()
                : failureMeasurement == null || failureMeasurement.exceptionMessage().isEmpty()
                    ? result.decisionMessage().isEmpty()
                        ? "sandbox measurement failed"
                        : result.decisionMessage()
                    : failureMeasurement.exceptionMessage();
            return failSandboxInfrastructure(
                structuralLeaderEnvelope,
                context,
                sandboxPool,
                prunedCandidateRecorder,
                result,
                exceptionClass,
                exceptionMessage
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
                sandboxPool,
                prunedCandidateRecorder,
                result,
                "missing_sandbox_winner_candidate",
                "sandbox winner does not match a final consideration candidate: "
                    + result.selectedCandidateId()
            );
        }
        selected.envelope.attachStructuralSelectionDiagnostics(
            rankedStructuralCandidateSummary(rankedCandidates, selected.rank),
            sandboxPool,
            sandboxSelectionCounters,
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

    private static String selectStructuralLeaderAfterInconclusiveSandbox(
        List<ClusteredCandidate> rankedCandidates,
        Map<String, CandidateSandboxPlan> sandboxPlansById,
        ReplicationCandidateEnvelope structuralLeaderEnvelope,
        SandboxSelectionContext context,
        FinalConsiderationSetBuilder.Result considerationSet,
        Map<String, Object> selectionCounters,
        int candidateCount,
        SandboxResult result,
        String failureReason,
        String failureKind
    ) {
        CandidateSandboxPlan selected = null;
        if (rankedCandidates != null && sandboxPlansById != null) {
            for (ClusteredCandidate candidate : rankedCandidates) {
                if (candidate == null) {
                    continue;
                }
                CandidateSandboxPlan plan = sandboxPlansById.get(candidate.candidateId());
                if (plan != null) {
                    selected = plan;
                    break;
                }
            }
        }
        ReplicationCandidateEnvelope envelope = selected == null
            ? structuralLeaderEnvelope
            : selected.envelope;
        if (envelope != null) {
            if (selected != null) {
                envelope.attachStructuralSelectionDiagnostics(
                    rankedStructuralCandidateSummary(rankedCandidates, selected.rank),
                    considerationSet,
                    selectionCounters,
                    selected.rank
                );
            }
            envelope.attachSandboxSelectionDiagnostics(
                true,
                context == null ? 1 : context.workerCount(),
                candidateCount,
                result,
                selected == null ? "" : selected.candidate.candidateId(),
                failureReason,
                failureKind
            );
        }
        return selected == null
            ? ""
            : selected.envelope.withStructuralRootDiagnostics(selected.planJson);
    }

    private static String sandboxEditPlanOperationKey(SandboxEditPlan plan) {
        if (plan == null) {
            return "";
        }
        return "clones="
            + plan.cellClones()
            + "|placements="
            + plan.cellPlacements()
            + "|controlled_ff_clones="
            + plan.controlledFfClones()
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
                sandboxFailureSelectedCandidateId(failure),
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

    private static SandboxMeasurement sandboxFailureMeasurement(SandboxResult result) {
        if (result == null) {
            return null;
        }
        SandboxMeasurement selected = result.selectedMeasurement();
        if (selected != null && !selected.completeAndRouted()) {
            return selected;
        }
        for (SandboxMeasurement measurement : result.measurements()) {
            if (measurement != null && !measurement.originalNoop() && !measurement.completeAndRouted()) {
                return measurement;
            }
        }
        SandboxMeasurement original = result.originalNoopMeasurement();
        if (original != null && !original.completeAndRouted()) {
            return original;
        }
        return selected == null ? original : selected;
    }

    private static String sandboxFailureSelectedCandidateId(SandboxResult result) {
        SandboxMeasurement measurement = sandboxFailureMeasurement(result);
        if (measurement != null && !measurement.candidateId().isEmpty()) {
            return measurement.candidateId();
        }
        if (result != null && !result.selectedCandidateId().isEmpty()) {
            return result.selectedCandidateId();
        }
        return "original_noop";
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
                if (ReplicationModels.PlannerAdmissionTier.HARD_REJECT.name().equals(
                    envelope.admissionTier
                )) {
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

    private static void increment(Map<String, Integer> counts, String key) {
        if (counts == null) {
            return;
        }
        String safeKey = key == null || key.isEmpty() ? "unknown" : key;
        counts.put(safeKey, counts.getOrDefault(safeKey, 0) + 1);
    }

    private static List<Map<String, Object>> rankedStructuralCandidateSummary(
        List<ClusteredCandidate> ranked,
        int finalSelectedRank
    ) {
        List<Map<String, Object>> summary = new ArrayList<>();
        if (ranked == null || ranked.isEmpty()) {
            return summary;
        }
        int limit = Math.min(STRUCTURAL_SUMMARY_LIMIT, ranked.size());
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

    private boolean isSelectable() {
        return !ReplicationModels.PlannerAdmissionTier.HARD_REJECT.name().equals(admissionTier);
    }

    private void attachStructuralSelectionDiagnostics(
        List<Map<String, Object>> rankedSummary,
        FinalConsiderationSetBuilder.Result considerationSet,
        Map<String, Object> counters,
        int finalSelectedRank
    ) {
        removeLegacyRankFields(tacticScoreComponents);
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
            STRUCTURAL_SUMMARY_LIMIT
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
        tacticScoreComponents.put("sandbox_executed", result != null);
        tacticScoreComponents.put(
            "sandbox_skip_reason",
            result == null && enabled ? stringOrEmpty(failureReason) : ""
        );
        tacticScoreComponents.put(
            "selected_by",
            result == null
                ? "structural_leader"
                : SandboxResult.STATUS_FAILED.equals(result.status())
                    ? "sandbox_failed"
                : SandboxResult.STATUS_INCONCLUSIVE.equals(result.status())
                    ? "structural_leader"
                    : result.originalNoopWon()
                    ? "sandbox_original_noop"
                    : "sandbox_final_chooser"
        );
        tacticScoreComponents.put(
            "sandbox_timing_mode",
            result == null && enabled ? "not_executed" : SandboxTimingMeasurement.TIMING_MODE
        );
        tacticScoreComponents.put(
            "sandbox_worker_count",
            result == null ? Math.max(1, workerCount) : result.workerCount()
        );
        tacticScoreComponents.put(
            "sandbox_execution_mode",
            result == null ? (enabled ? "not_run" : "disabled") : result.executionMode()
        );
        tacticScoreComponents.put(
            "sandbox_parallel_candidate_count",
            result == null ? 0 : result.parallelCandidateCount()
        );
        tacticScoreComponents.put("sandbox_candidate_count", Math.max(0, candidateCount));
        tacticScoreComponents.put("sandbox_selected_candidate_id", stringOrEmpty(selectedCandidateId));
        tacticScoreComponents.put(
            "sandbox_noop_won",
            result != null && result.originalNoopWon()
        );
        tacticScoreComponents.put("sandbox_failure_reason", stringOrEmpty(failureReason));
        tacticScoreComponents.put(
            "sandbox_failure_classification",
            sandboxFailureClassification(result, failureReason)
        );
        tacticScoreComponents.put("sandbox_failure_kind", stringOrEmpty(failureKind));
        tacticScoreComponents.put(
            "sandbox_status",
            result == null ? (enabled ? "not_run" : "disabled") : result.status()
        );
        tacticScoreComponents.put(
            "sandbox_decision_kind",
            result == null ? "" : result.decisionKind()
        );
        tacticScoreComponents.put(
            "sandbox_decision_reason",
            result == null ? "" : result.decisionReason()
        );
        tacticScoreComponents.put(
            "sandbox_decision_message",
            result == null ? "" : result.decisionMessage()
        );
        tacticScoreComponents.put(
            "sandbox_critical_path_count",
            result == null ? 0 : result.criticalPathCount()
        );
        tacticScoreComponents.put(
            "sandbox_critical_path_indices",
            result == null ? List.of() : result.criticalPathIndices()
        );
        SandboxMeasurement original = result == null ? null : result.originalNoopMeasurement();
        SandboxMeasurement selected = result == null ? null : result.selectedMeasurement();
        tacticScoreComponents.put(
            "sandbox_path_ensemble_size",
            original == null ? 0 : original.selectedPathIndices().size()
        );
        tacticScoreComponents.put(
            "sandbox_original_noop_result",
            original == null ? Map.of() : original.toMap()
        );
        List<Map<String, Object>> rows = new ArrayList<>();
        if (result != null) {
            for (SandboxMeasurement measurement : result.measurements()) {
                if (!measurement.originalNoop()) {
                    rows.add(measurement.toMap());
                }
            }
        }
        tacticScoreComponents.put("sandbox_results", rows);
        tacticScoreComponents.put(
            "sandbox_score_mode",
            result == null ? "" : "bounded_affected_path_full_probe_worst_rw_delay"
        );
        tacticScoreComponents.put(
            "noop_score_ps",
            result == null ? null : result.noopWorstRwDelayPs()
        );
        tacticScoreComponents.put(
            "best_edit_score_ps",
            result == null ? null : result.editWorstRwDelayPs()
        );
        tacticScoreComponents.put(
            "sandbox_score_ps",
            selected == null ? null : selected.sandboxScorePs()
        );
        tacticScoreComponents.put(
            "sandbox_worst_full_path_probe_delay_ps",
            selected == null ? null : selected.sandboxScorePs()
        );
        tacticScoreComponents.put(
            "noop_worst_rw_delay_ps",
            result == null ? null : result.noopWorstRwDelayPs()
        );
        tacticScoreComponents.put(
            "edit_worst_rw_delay_ps",
            result == null ? null : result.editWorstRwDelayPs()
        );
        tacticScoreComponents.put(
            "sandbox_delta_ps",
            result == null ? null : result.sandboxDeltaPs()
        );
    }

    private static String sandboxFailureClassification(
        SandboxResult result,
        String failureReason
    ) {
        if (failureReason != null && !failureReason.isEmpty()) {
            return failureReason;
        }
        if (result == null) {
            return "";
        }
        SandboxMeasurement selected = result.selectedMeasurement();
        if (selected != null) {
            return selected.failureClassification();
        }
        SandboxMeasurement original = result.originalNoopMeasurement();
        return original == null ? "" : original.failureClassification();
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
            removeLegacyRankFields(root);
            for (String key : ROOT_DIAGNOSTIC_KEYS) {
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
                CandidateSandboxPlanFactory.EMPTY,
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
            (finalRank, rankedCandidateCount, timingContext) -> buildSandboxEditPlan(
                finalRank,
                rankedCandidateCount,
                timingContext
            ),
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
        evidence.put(
            "clustered_sandbox_global_candidate_cap",
            tacticScoreComponents.getOrDefault("clustered_sandbox_global_candidate_cap", 11)
        );
        evidence.put(
            "clustered_sandbox_probe_budget",
            tacticScoreComponents.getOrDefault(
                "clustered_sandbox_probe_budget",
                com.fpl26.rw.sandbox.SandboxAffectedPathResolver.DEFAULT_PROBE_BUDGET
            )
        );
        evidence.put(
            "clustered_sandbox_close_relief_ratio",
            tacticScoreComponents.getOrDefault("clustered_sandbox_close_relief_ratio", 0.90)
        );
        evidence.put(
            "clustered_sandbox_safer_destination_relief_ratio",
            tacticScoreComponents.getOrDefault(
                "clustered_sandbox_safer_destination_relief_ratio",
                0.75
            )
        );
        copyStructuralBridgeEvidence(evidence, "sandbox_family_key");
        copyStructuralBridgeEvidence(evidence, "selected_net");
        copyStructuralBridgeEvidence(evidence, "alternative_net");
        copyStructuralBridgeEvidence(evidence, "equivalent_driver_destination_family_key");
        return evidence;
    }

    private void copyStructuralBridgeEvidence(Map<String, Object> evidence, String key) {
        if (
            evidence == null
                || key == null
                || key.isEmpty()
                || !tacticScoreComponents.containsKey(key)
        ) {
            return;
        }
        evidence.put(key, tacticScoreComponents.get(key));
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

    private static int mapInt(Map<?, ?> values, String key, int fallback) {
        Object value = values == null ? null : values.get(key);
        return value instanceof Number number ? number.intValue() : fallback;
    }

    private static void removeLegacyRankFields(Map<String, Object> values) {
        if (values == null || values.isEmpty()) {
            return;
        }
        for (String key : List.of(
            "cross_tactic_rank_score_source",
            "cross_tactic_rank_confidence_bucket",
            "cross_tactic_rank_confidence_label",
            "cross_tactic_incomplete_fallback_penalty",
            "cross_tactic_incomplete_fallback_penalty_units",
            "cross_tactic_rank_score_units",
            "cross_tactic_rank_primary_signal",
            "cross_tactic_rank_tie_breakers",
            "cross_tactic_rank_active_config",
            "cross_tactic_rank_penalties",
            "cross_tactic_rank_score_below_selection_floor",
            "cross_tactic_insufficient_rank_pruned"
        )) {
            values.remove(key);
        }
    }

    public static String optionalStringField(String json, String fieldName) {
        String marker = "\"" + fieldName + "\"";
        int key = json == null ? -1 : json.indexOf(marker);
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
            } else if (ch == '\\') {
                escaped = true;
            } else if (ch == '"') {
                break;
            } else {
                value.append(ch);
            }
        }
        return value.toString();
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

    private static String stringOrEmpty(String value) {
        return value == null ? "" : value;
    }

    private record EnvelopeStructuralCandidate(
        ReplicationCandidateEnvelope envelope,
        ClusteredCandidate candidate
    ) {
    }

    public static final class SandboxSelectionContext {
        private final boolean enabled;
        private final Path originalDcp;
        private final int workerCount;
        private final int probeBudget;
        private final WorkerTimingContext timingContext;

        private SandboxSelectionContext(
            boolean enabled,
            Path originalDcp,
            int workerCount,
            int probeBudget,
            WorkerTimingContext timingContext
        ) {
            this.enabled = enabled;
            this.originalDcp = originalDcp;
            this.workerCount = Math.max(1, workerCount);
            this.probeBudget = probeBudget <= 0
                ? com.fpl26.rw.sandbox.SandboxAffectedPathResolver.DEFAULT_PROBE_BUDGET
                : probeBudget;
            this.timingContext = timingContext == null
                ? WorkerTimingContext.empty()
                : timingContext;
        }

        public static SandboxSelectionContext disabled() {
            return new SandboxSelectionContext(
                false,
                null,
                1,
                com.fpl26.rw.sandbox.SandboxAffectedPathResolver.DEFAULT_PROBE_BUDGET,
                WorkerTimingContext.empty()
            );
        }

        public static SandboxSelectionContext enabled(
            Path originalDcp,
            int workerCount,
            WorkerTimingContext timingContext,
            int probeBudget
        ) {
            return new SandboxSelectionContext(
                true,
                originalDcp,
                workerCount,
                probeBudget,
                timingContext
            );
        }

        public static SandboxSelectionContext enabled(
            Path originalDcp,
            int workerCount,
            WorkerTimingContext timingContext
        ) {
            return enabled(
                originalDcp,
                workerCount,
                timingContext,
                com.fpl26.rw.sandbox.SandboxAffectedPathResolver.DEFAULT_PROBE_BUDGET
            );
        }

        public boolean enabled() {
            return enabled && originalDcp != null;
        }

        public Path originalDcp() {
            return originalDcp;
        }

        public int workerCount() {
            return workerCount;
        }

        public int probeBudget() {
            return probeBudget;
        }

        public boolean hasUsableTimingContext() {
            return timingContext != null && timingContext.hasCriticalPaths();
        }

        public WorkerTimingContext timingContext() {
            return timingContext;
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
}
