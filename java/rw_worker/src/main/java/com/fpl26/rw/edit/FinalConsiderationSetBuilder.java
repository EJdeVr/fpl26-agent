package com.fpl26.rw.edit;

import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;

public final class FinalConsiderationSetBuilder {
    public static final int DEFAULT_GLOBAL_CONSIDERATION_CAP = 8;
    public static final double DEFAULT_CLOSE_RELIEF_RATIO = 0.90;
    public static final double DEFAULT_ED_SAFER_DESTINATION_RELIEF_RATIO = 0.75;
    public static final String SELECTION_POLICY =
        "balanced_tactic_quota_then_global_structural_fill_v1";

    private final int globalConsiderationCap;
    private final double closeReliefRatio;
    private final double equivalentDriverSaferDestinationReliefRatio;

    public FinalConsiderationSetBuilder(
        int globalConsiderationCap,
        double closeReliefRatio,
        double equivalentDriverSaferDestinationReliefRatio
    ) {
        this.globalConsiderationCap = Math.max(1, globalConsiderationCap);
        this.closeReliefRatio = normalizeRatio(closeReliefRatio, DEFAULT_CLOSE_RELIEF_RATIO);
        this.equivalentDriverSaferDestinationReliefRatio = normalizeRatio(
            equivalentDriverSaferDestinationReliefRatio,
            DEFAULT_ED_SAFER_DESTINATION_RELIEF_RATIO
        );
    }

    public static FinalConsiderationSetBuilder defaultBuilder() {
        return new FinalConsiderationSetBuilder(
            DEFAULT_GLOBAL_CONSIDERATION_CAP,
            DEFAULT_CLOSE_RELIEF_RATIO,
            DEFAULT_ED_SAFER_DESTINATION_RELIEF_RATIO
        );
    }

    public static FinalConsiderationSetBuilder fromCandidates(
        Collection<? extends ClusteredCandidate> candidates
    ) {
        if (candidates == null) {
            return defaultBuilder();
        }
        for (ClusteredCandidate candidate : candidates) {
            if (candidate == null || candidate.evidence() == null) {
                continue;
            }
            Map<String, Object> evidence = candidate.evidence();
            return new FinalConsiderationSetBuilder(
                intValue(
                    evidence.get("clustered_sandbox_global_candidate_cap"),
                    DEFAULT_GLOBAL_CONSIDERATION_CAP
                ),
                doubleValue(
                    evidence.get("clustered_sandbox_close_relief_ratio"),
                    DEFAULT_CLOSE_RELIEF_RATIO
                ),
                doubleValue(
                    evidence.get("clustered_sandbox_safer_destination_relief_ratio"),
                    DEFAULT_ED_SAFER_DESTINATION_RELIEF_RATIO
                )
            );
        }
        return defaultBuilder();
    }

    public Result build(Collection<ClusteredCandidate> candidates) {
        List<ClusteredCandidate> globallyRanked = StructuralRanker.rankGlobally(candidates);
        if (globallyRanked.isEmpty()) {
            return new Result(
                Collections.emptyList(),
                Collections.emptyMap(),
                "",
                0,
                globalConsiderationCap,
                0,
                0,
                closeReliefRatio,
                equivalentDriverSaferDestinationReliefRatio
            );
        }

        Map<String, ClusteredCandidate> selected = new LinkedHashMap<>();
        Map<String, String> reasons = new LinkedHashMap<>();
        ClusteredCandidate structuralLeader = globallyRanked.get(0);
        add(selected, reasons, structuralLeader, "global_structural_leader");

        for (ReplicationTactic tactic : ReplicationTactic.values()) {
            List<ClusteredCandidate> tacticRanked = StructuralRanker.rankForTactic(
                globallyRanked,
                tactic
            );
            if (tacticRanked.isEmpty()) {
                continue;
            }
            ClusteredCandidate tacticLeader = tacticRanked.get(0);
            add(selected, reasons, tacticLeader, "tactic_structural_leader");
            for (ClusteredCandidate candidate : tacticRanked) {
                if (candidate == tacticLeader) {
                    continue;
                }
                if (closeToTacticLeader(candidate, tacticLeader)) {
                    add(selected, reasons, candidate, "close_to_tactic_leader");
                } else if (lowerRiskNondominatedAlternative(candidate, tacticLeader)) {
                    add(selected, reasons, candidate, "nondominated_lower_risk_alternative");
                }
            }
        }

        List<ClusteredCandidate> considerationSet = StructuralRanker.rankGlobally(selected.values());
        int activeTacticCount = activeTacticCount(considerationSet);
        int prunedCount = 0;
        if (considerationSet.size() > globalConsiderationCap) {
            List<ClusteredCandidate> retained =
                balancedTacticQuotaThenGlobalFill(considerationSet, globalConsiderationCap);
            prunedCount = considerationSet.size() - retained.size();
            considerationSet = StructuralRanker.rankGlobally(retained);
        }
        return new Result(
            considerationSet,
            reasons,
            structuralLeader.candidateId(),
            globallyRanked.size(),
            globalConsiderationCap,
            prunedCount,
            activeTacticCount,
            closeReliefRatio,
            equivalentDriverSaferDestinationReliefRatio
        );
    }

    private static List<ClusteredCandidate> balancedTacticQuotaThenGlobalFill(
        List<ClusteredCandidate> globallyRanked,
        int globalCap
    ) {
        if (globallyRanked == null || globallyRanked.isEmpty() || globalCap <= 0) {
            return List.of();
        }
        List<ReplicationTactic> activeTactics = activeTactics(globallyRanked);
        if (activeTactics.isEmpty()) {
            return List.of();
        }
        Map<ReplicationTactic, List<ClusteredCandidate>> rankedByTactic =
            new LinkedHashMap<>();
        int maxTacticCandidateCount = 0;
        for (ReplicationTactic tactic : activeTactics) {
            List<ClusteredCandidate> tacticRanked =
                StructuralRanker.rankForTactic(globallyRanked, tactic);
            rankedByTactic.put(tactic, tacticRanked);
            maxTacticCandidateCount = Math.max(maxTacticCandidateCount, tacticRanked.size());
        }
        Set<String> retainedKeys = new LinkedHashSet<>();
        for (int index = 0; index < maxTacticCandidateCount; index++) {
            for (ReplicationTactic tactic : activeTactics) {
                if (retainedKeys.size() >= globalCap) {
                    break;
                }
                List<ClusteredCandidate> tacticRanked = rankedByTactic.get(tactic);
                if (tacticRanked == null || index >= tacticRanked.size()) {
                    continue;
                }
                retainedKeys.add(candidateKey(tacticRanked.get(index)));
            }
            if (retainedKeys.size() >= globalCap) {
                break;
            }
        }
        for (ClusteredCandidate candidate : globallyRanked) {
            if (retainedKeys.size() >= globalCap) {
                break;
            }
            retainedKeys.add(candidateKey(candidate));
        }
        List<ClusteredCandidate> retained = new ArrayList<>();
        for (ClusteredCandidate candidate : globallyRanked) {
            if (retainedKeys.contains(candidateKey(candidate))) {
                retained.add(candidate);
            }
        }
        return retained;
    }

    private static int activeTacticCount(Collection<ClusteredCandidate> candidates) {
        return activeTactics(candidates).size();
    }

    private static List<ReplicationTactic> activeTactics(
        Collection<ClusteredCandidate> candidates
    ) {
        Set<ReplicationTactic> tactics = new LinkedHashSet<>();
        if (candidates != null) {
            for (ClusteredCandidate candidate : candidates) {
                if (candidate != null) {
                    tactics.add(candidate.tactic());
                }
            }
        }
        List<ReplicationTactic> ordered = new ArrayList<>();
        for (ReplicationTactic tactic : ReplicationTactic.values()) {
            if (tactics.contains(tactic)) {
                ordered.add(tactic);
            }
        }
        return ordered;
    }

    private boolean closeToTacticLeader(
        ClusteredCandidate candidate,
        ClusteredCandidate tacticLeader
    ) {
        if (candidate.tactic() == ReplicationTactic.EQUIVALENT_DRIVER_REWIRE) {
            return atLeastRatio(
                candidate.impact().sourceFanoutDrop(),
                tacticLeader.impact().sourceFanoutDrop(),
                closeReliefRatio
            ) || atLeastRatio(
                candidate.impact().sourceSpanDrop(),
                tacticLeader.impact().sourceSpanDrop(),
                closeReliefRatio
            );
        }
        return atLeastRatio(
            candidate.impact().sourceFanoutDrop(),
            tacticLeader.impact().sourceFanoutDrop(),
            closeReliefRatio
        ) || atLeastRatio(
            candidate.impact().sourceSpanDrop(),
            tacticLeader.impact().sourceSpanDrop(),
            closeReliefRatio
        );
    }

    private boolean lowerRiskNondominatedAlternative(
        ClusteredCandidate candidate,
        ClusteredCandidate tacticLeader
    ) {
        if (candidate.tactic() != ReplicationTactic.EQUIVALENT_DRIVER_REWIRE) {
            return false;
        }
        boolean closeEnoughRelief = atLeastRatio(
            candidate.impact().sourceFanoutDrop(),
            tacticLeader.impact().sourceFanoutDrop(),
            equivalentDriverSaferDestinationReliefRatio
        ) || atLeastRatio(
            candidate.impact().sourceSpanDrop(),
            tacticLeader.impact().sourceSpanDrop(),
            equivalentDriverSaferDestinationReliefRatio
        );
        return closeEnoughRelief
            && StructuralRanker.compareDestinationBurden(candidate, tacticLeader) < 0;
    }

    private static void add(
        Map<String, ClusteredCandidate> selected,
        Map<String, String> reasons,
        ClusteredCandidate candidate,
        String reason
    ) {
        if (candidate == null) {
            return;
        }
        String key = candidateKey(candidate);
        selected.putIfAbsent(key, candidate);
        reasons.putIfAbsent(key, reason);
    }

    private static String candidateKey(ClusteredCandidate candidate) {
        if (candidate == null) {
            return "";
        }
        String key = candidate.candidateId();
        if (key == null || key.isEmpty()) {
            return candidate.tactic().replicationType() + ":" + candidate.deterministicKey();
        }
        return key;
    }

    private static boolean atLeastRatio(int value, int leaderValue, double ratio) {
        if (leaderValue <= 0) {
            return value >= leaderValue;
        }
        return value >= (int) Math.ceil(leaderValue * ratio);
    }

    private static double normalizeRatio(double ratio, double fallback) {
        if (Double.isNaN(ratio) || ratio <= 0.0 || ratio > 1.0) {
            return fallback;
        }
        return ratio;
    }

    private static int intValue(Object value, int fallback) {
        if (value instanceof Number number) {
            return number.intValue();
        }
        return fallback;
    }

    private static double doubleValue(Object value, double fallback) {
        if (value instanceof Number number) {
            return number.doubleValue();
        }
        return fallback;
    }

    public static final class Result {
        private static final int MAX_LOGGED_IDENTIFIER_CHARS = 256;

        private final List<ClusteredCandidate> candidates;
        private final Map<String, String> reasonsByCandidateId;
        private final String structuralLeaderCandidateId;
        private final int rankedCandidateCount;
        private final int globalConsiderationCap;
        private final int prunedCount;
        private final int activeTacticCount;
        private final double closeReliefRatio;
        private final double equivalentDriverSaferDestinationReliefRatio;

        private Result(
            List<ClusteredCandidate> candidates,
            Map<String, String> reasonsByCandidateId,
            String structuralLeaderCandidateId,
            int rankedCandidateCount,
            int globalConsiderationCap,
            int prunedCount,
            int activeTacticCount,
            double closeReliefRatio,
            double equivalentDriverSaferDestinationReliefRatio
        ) {
            this.candidates = Collections.unmodifiableList(new ArrayList<>(candidates));
            this.reasonsByCandidateId = Collections.unmodifiableMap(
                new LinkedHashMap<>(reasonsByCandidateId)
            );
            this.structuralLeaderCandidateId = structuralLeaderCandidateId == null
                ? ""
                : structuralLeaderCandidateId;
            this.rankedCandidateCount = Math.max(0, rankedCandidateCount);
            this.globalConsiderationCap = Math.max(1, globalConsiderationCap);
            this.prunedCount = Math.max(0, prunedCount);
            this.activeTacticCount = Math.max(0, activeTacticCount);
            this.closeReliefRatio = closeReliefRatio;
            this.equivalentDriverSaferDestinationReliefRatio =
                equivalentDriverSaferDestinationReliefRatio;
        }

        public List<ClusteredCandidate> candidates() {
            return candidates;
        }

        public Map<String, String> reasonsByCandidateId() {
            return reasonsByCandidateId;
        }

        public String structuralLeaderCandidateId() {
            return structuralLeaderCandidateId;
        }

        public int rankedCandidateCount() {
            return rankedCandidateCount;
        }

        public int globalConsiderationCap() {
            return globalConsiderationCap;
        }

        public int prunedCount() {
            return prunedCount;
        }

        public Map<String, Object> toMap() {
            Map<String, Object> values = new LinkedHashMap<>();
            values.put(
                "structural_leader_candidate_id",
                loggedIdentifier(structuralLeaderCandidateId)
            );
            values.put("structural_ranked_candidate_count", rankedCandidateCount);
            values.put("final_consideration_candidate_count", candidates.size());
            values.put("final_consideration_selection_policy", SELECTION_POLICY);
            values.put("final_consideration_active_tactic_count", activeTacticCount);
            values.put("final_consideration_global_cap", globalConsiderationCap);
            values.put("final_consideration_pruned_count", prunedCount);
            values.put("final_consideration_close_relief_ratio", closeReliefRatio);
            values.put(
                "final_consideration_equivalent_driver_safer_destination_relief_ratio",
                equivalentDriverSaferDestinationReliefRatio
            );
            values.put("final_consideration_reasons", compactReasons());
            List<Map<String, Object>> summaries = new ArrayList<>();
            for (ClusteredCandidate candidate : candidates) {
                summaries.add(compactCandidateSummary(candidate));
            }
            values.put("final_consideration_set", summaries);
            return values;
        }

        private Map<String, String> compactReasons() {
            Map<String, String> compact = new LinkedHashMap<>();
            for (Map.Entry<String, String> entry : reasonsByCandidateId.entrySet()) {
                compact.put(loggedIdentifier(entry.getKey()), entry.getValue());
            }
            return compact;
        }

        public static Map<String, Object> compactCandidateSummary(
            ClusteredCandidate candidate
        ) {
            Map<String, Object> summary = new LinkedHashMap<>();
            if (candidate == null) {
                return summary;
            }
            summary.put("candidate_id", loggedIdentifier(candidate.candidateId()));
            summary.put("replication_type", candidate.tactic().replicationType());
            summary.put("tactic", candidate.tactic().name());
            summary.put("structural_impact", candidate.impact().toMap());
            summary.put("edit_size", candidate.editSize().toMap());
            summary.put("deterministic_key", loggedIdentifier(candidate.deterministicKey()));
            return summary;
        }

        private static String loggedIdentifier(String value) {
            if (value == null) {
                return "";
            }
            if (value.length() <= MAX_LOGGED_IDENTIFIER_CHARS) {
                return value;
            }
            return "sha256:" + sha256Hex(value) + ":length=" + value.length();
        }

        private static String sha256Hex(String value) {
            try {
                MessageDigest digest = MessageDigest.getInstance("SHA-256");
                byte[] bytes = digest.digest(value.getBytes(StandardCharsets.UTF_8));
                StringBuilder builder = new StringBuilder(bytes.length * 2);
                for (byte item : bytes) {
                    builder.append(String.format("%02x", item & 0xff));
                }
                return builder.toString();
            } catch (NoSuchAlgorithmException exc) {
                throw new IllegalStateException("SHA-256 digest unavailable", exc);
            }
        }
    }
}
