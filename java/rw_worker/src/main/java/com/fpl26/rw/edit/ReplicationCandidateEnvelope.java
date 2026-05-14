package com.fpl26.rw.edit;

import java.util.ArrayList;
import java.util.Collection;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public final class ReplicationCandidateEnvelope {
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
            .comparingInt(ReplicationCandidateEnvelope::admissionTierRank)
            .thenComparing(
                Comparator.comparing(
                    ReplicationCandidateEnvelope::timingEstimateComplete
                ).reversed()
            )
            .thenComparing(
                Comparator.comparingDouble(
                    ReplicationCandidateEnvelope::timingOrderingScoreForRank
                ).reversed()
            )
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
            .thenComparingInt(envelope -> envelope.changedCellCount)
            .thenComparingInt(envelope -> envelope.changedNetCount)
            .thenComparing(envelope -> envelope.replicationType)
            .thenComparing(envelope -> envelope.sourceCellName)
            .thenComparing(envelope -> envelope.sourceNetName)
            .thenComparing(envelope -> envelope.driverPin)
            .thenComparing(envelope -> envelope.tieBreaker);

    private int admissionTierRank() {
        if (ReplicationModels.PlannerAdmissionTier.VIVADO_ELIGIBLE.name().equals(admissionTier)) {
            return 0;
        }
        if (ReplicationModels.PlannerAdmissionTier.MODEL_ELIGIBLE.name().equals(admissionTier)) {
            return 1;
        }
        return 2;
    }

    private double timingOrderingScoreForRank() {
        return rwTimingCandidateOrderingScore;
    }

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

    private static String stringOrEmpty(String value) {
        return value == null ? "" : value;
    }
}
