package com.fpl26.rw.edit;

import java.util.ArrayList;
import java.util.Collection;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public final class ReplicationCandidateEnvelope {
    private static final double INCOMPLETE_TIMING_FALLBACK_PENALTY = 0.10;
    private static final double MODEL_ELIGIBLE_RANK_PENALTY = 0.05;
    private static final double CHANGED_CELL_RANK_PENALTY = 0.002;
    private static final double CHANGED_NET_RANK_PENALTY = 0.001;

    @FunctionalInterface
    public interface PlanJsonFactory {
        String buildPlanJson(int finalSelectedRank, int rankedCandidateCount);
    }

    @FunctionalInterface
    public interface SuppressedCandidateRecorder {
        void record(ReplicationCandidateEnvelope candidate, String scopeDigest);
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
    public final String rwTimingModelStatus;
    public final double rwTimingCandidateOrderingScore;
    public final Double rwTimingEffectiveBenefitPs;
    public final boolean timingPruned;
    public final Map<String, Object> tacticScoreComponents;
    public final String tieBreaker;
    public final double crossTacticEffectiveRankScore;
    private final PlanJsonFactory planJsonFactory;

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
        RankEvidence rankEvidence = computeRankEvidence(
            plannerScore,
            this.admissionTier,
            this.rwTimingModelStatus,
            rwTimingCandidateOrderingScore,
            this.changedCellCount,
            this.changedNetCount,
            tacticScoreComponents
        );
        this.crossTacticEffectiveRankScore = rankEvidence.effectiveRankScore;
        putCrossTacticRankEvidence(tacticScoreComponents, rankEvidence);
        this.tacticScoreComponents = new LinkedHashMap<>(
            tacticScoreComponents == null ? Map.of() : tacticScoreComponents
        );
        this.tieBreaker = stringOrEmpty(tieBreaker);
        this.planJsonFactory = planJsonFactory;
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
            "cross_tactic_rank_score_source",
            tacticScoreComponents.getOrDefault("cross_tactic_rank_score_source", "")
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
        return evidence;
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
        List<ReplicationCandidateEnvelope> ranked = ranked(envelopes);
        int rank = 0;
        for (ReplicationCandidateEnvelope envelope : ranked) {
            rank++;
            String planJson = envelope.buildPlanJson(rank, ranked.size());
            String scopeDigest = optionalStringField(planJson, "scope_digest");
            if (suppressedScopes != null && suppressedScopes.contains(scopeDigest)) {
                if (suppressedCandidateRecorder != null) {
                    suppressedCandidateRecorder.record(envelope, scopeDigest);
                }
                continue;
            }
            return planJson;
        }
        return "";
    }

    private boolean isSelectable() {
        return !timingPruned && !ReplicationModels.PlannerAdmissionTier.HARD_REJECT.name().equals(admissionTier);
    }

    private boolean timingEstimateComplete() {
        return TimingEstimateModels.MODEL_STATUS_COMPLETE.equals(rwTimingModelStatus);
    }

    private static final Comparator<ReplicationCandidateEnvelope> COMPARATOR =
        Comparator
            .comparingDouble(
                (ReplicationCandidateEnvelope envelope) -> envelope.crossTacticEffectiveRankScore
            ).reversed()
            .thenComparing(
                Comparator.comparingDouble(
                    (ReplicationCandidateEnvelope envelope) -> envelope.plannerScore
                ).reversed()
            )
            .thenComparing(
                Comparator.comparing(
                    (ReplicationCandidateEnvelope envelope) -> envelope.criticalSinkMoved
                ).reversed()
            )
            .thenComparing(
                Comparator.comparing(
                    ReplicationCandidateEnvelope::timingEstimateComplete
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
        String outputModelStatus = stringComponent(components, "rw_timing_output_model_status");
        boolean outputTimingComplete =
            TimingEstimateModels.MODEL_STATUS_COMPLETE.equals(outputModelStatus);
        boolean overallTimingComplete =
            TimingEstimateModels.MODEL_STATUS_COMPLETE.equals(rwTimingModelStatus);
        boolean usefulTimingScore = Double.isFinite(rwTimingCandidateOrderingScore)
            && rwTimingCandidateOrderingScore != -Double.MAX_VALUE;
        double baseScore;
        String scoreSource;
        boolean fallbackUsed = false;
        if (usefulTimingScore && (overallTimingComplete || outputTimingComplete)) {
            baseScore = rwTimingCandidateOrderingScore;
            scoreSource = outputTimingComplete && !overallTimingComplete
                ? "rw_timing_output_model_score"
                : "rw_timing_candidate_ordering_score";
        } else if (usefulTimingScore && !TimingEstimateModels.MODEL_STATUS_UNAVAILABLE.equals(
            rwTimingModelStatus
        )) {
            baseScore = rwTimingCandidateOrderingScore;
            scoreSource = "rw_timing_partial_candidate_ordering_score";
        } else {
            baseScore = plannerScore - INCOMPLETE_TIMING_FALLBACK_PENALTY;
            scoreSource = "planner_score_incomplete_timing_fallback";
            fallbackUsed = true;
        }
        Map<String, Object> penalties = new LinkedHashMap<>();
        double admissionPenalty = admissionTierPenalty(admissionTier);
        double changedCellPenalty = Math.max(0, changedCellCount) * CHANGED_CELL_RANK_PENALTY;
        double changedNetPenalty = Math.max(0, changedNetCount) * CHANGED_NET_RANK_PENALTY;
        penalties.put("admission_tier_penalty", roundedRankMetric(admissionPenalty));
        penalties.put("changed_cell_penalty", roundedRankMetric(changedCellPenalty));
        penalties.put("changed_net_penalty", roundedRankMetric(changedNetPenalty));
        penalties.put(
            "incomplete_timing_fallback_penalty",
            fallbackUsed ? INCOMPLETE_TIMING_FALLBACK_PENALTY : 0.0
        );
        penalties.put("admission_tier", admissionTier);
        penalties.put("changed_cell_count", changedCellCount);
        penalties.put("changed_net_count", changedNetCount);
        double effective = baseScore - admissionPenalty - changedCellPenalty - changedNetPenalty;
        return new RankEvidence(
            roundedRankMetric(effective),
            scoreSource,
            fallbackUsed,
            penalties
        );
    }

    private static void putCrossTacticRankEvidence(
        Map<String, Object> components,
        RankEvidence evidence
    ) {
        if (components == null || evidence == null) {
            return;
        }
        components.put(
            "cross_tactic_ranker_policy",
            "effective_timing_value_before_completeness_v2"
        );
        components.put("cross_tactic_effective_rank_score", evidence.effectiveRankScore);
        components.put("cross_tactic_rank_score_source", evidence.scoreSource);
        components.put(
            "cross_tactic_incomplete_timing_fallback_used",
            evidence.incompleteTimingFallbackUsed
        );
        components.put("cross_tactic_rank_penalties", evidence.penalties);
        components.put(
            "cross_tactic_rank_active_defaults",
            Map.of(
                "incomplete_timing_fallback_penalty",
                INCOMPLETE_TIMING_FALLBACK_PENALTY,
                "model_eligible_rank_penalty",
                MODEL_ELIGIBLE_RANK_PENALTY,
                "changed_cell_rank_penalty",
                CHANGED_CELL_RANK_PENALTY,
                "changed_net_rank_penalty",
                CHANGED_NET_RANK_PENALTY
            )
        );
    }

    private static double admissionTierPenalty(String admissionTier) {
        if (ReplicationModels.PlannerAdmissionTier.MODEL_ELIGIBLE.name().equals(admissionTier)) {
            return MODEL_ELIGIBLE_RANK_PENALTY;
        }
        return 0.0;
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

    private static final class RankEvidence {
        private final double effectiveRankScore;
        private final String scoreSource;
        private final boolean incompleteTimingFallbackUsed;
        private final Map<String, Object> penalties;

        private RankEvidence(
            double effectiveRankScore,
            String scoreSource,
            boolean incompleteTimingFallbackUsed,
            Map<String, Object> penalties
        ) {
            this.effectiveRankScore = effectiveRankScore;
            this.scoreSource = scoreSource;
            this.incompleteTimingFallbackUsed = incompleteTimingFallbackUsed;
            this.penalties = penalties == null ? Map.of() : new LinkedHashMap<>(penalties);
        }
    }
}
