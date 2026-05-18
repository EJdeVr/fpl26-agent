package com.fpl26.rw.edit;

import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public final class StructuralRankEvidence {
    private final String policy;
    private final int rank;
    private final int candidateCount;
    private final String considerationReason;
    private final List<String> rankKey;

    public StructuralRankEvidence(
        String policy,
        int rank,
        int candidateCount,
        String considerationReason,
        List<String> rankKey
    ) {
        this.policy = stringOrEmpty(policy);
        this.rank = Math.max(0, rank);
        this.candidateCount = Math.max(0, candidateCount);
        this.considerationReason = stringOrEmpty(considerationReason);
        this.rankKey = immutableList(rankKey);
    }

    public String policy() {
        return policy;
    }

    public int rank() {
        return rank;
    }

    public int candidateCount() {
        return candidateCount;
    }

    public String considerationReason() {
        return considerationReason;
    }

    public List<String> rankKey() {
        return rankKey;
    }

    public Map<String, Object> toMap() {
        Map<String, Object> values = new LinkedHashMap<>();
        values.put("structural_rank_policy", policy);
        values.put("structural_rank", rank);
        values.put("structural_ranked_candidate_count", candidateCount);
        values.put("final_consideration_reason", considerationReason);
        values.put("structural_rank_key", rankKey);
        return values;
    }

    private static List<String> immutableList(List<String> values) {
        if (values == null || values.isEmpty()) {
            return Collections.emptyList();
        }
        return Collections.unmodifiableList(new ArrayList<>(values));
    }

    private static String stringOrEmpty(String value) {
        return value == null ? "" : value;
    }
}
