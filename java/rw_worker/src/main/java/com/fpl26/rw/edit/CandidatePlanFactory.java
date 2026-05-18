package com.fpl26.rw.edit;

@FunctionalInterface
public interface CandidatePlanFactory {
    CandidatePlanFactory EMPTY = (finalSelectedRank, rankedCandidateCount) -> "";

    String buildPlanJson(int finalSelectedRank, int rankedCandidateCount);
}
