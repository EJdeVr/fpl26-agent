package com.fpl26.rw.edit;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;

public record StructuralRankEvidence(
    String policy,
    String candidateId,
    int rank,
    int rankedCandidateCount,
    Map<String, Object> evidence
) {
    public StructuralRankEvidence {
        policy = policy == null ? "" : policy;
        candidateId = candidateId == null ? "" : candidateId;
        rank = Math.max(0, rank);
        rankedCandidateCount = Math.max(0, rankedCandidateCount);
        evidence = evidence == null || evidence.isEmpty()
            ? Collections.emptyMap()
            : Collections.unmodifiableMap(new LinkedHashMap<>(evidence));
    }
}
