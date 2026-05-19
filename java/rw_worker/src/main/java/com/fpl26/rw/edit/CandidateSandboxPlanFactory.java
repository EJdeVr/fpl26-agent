package com.fpl26.rw.edit;

import com.fpl26.rw.context.WorkerTimingContext;
import com.fpl26.rw.sandbox.SandboxEditPlan;

@FunctionalInterface
public interface CandidateSandboxPlanFactory {
    CandidateSandboxPlanFactory EMPTY = (finalSelectedRank, rankedCandidateCount, timingContext) -> null;

    SandboxEditPlan buildSandboxEditPlan(
        int finalSelectedRank,
        int rankedCandidateCount,
        WorkerTimingContext timingContext
    );
}
