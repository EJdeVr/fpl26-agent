package com.fpl26.rw.sandbox;

import com.fpl26.rw.context.WorkerTimingContext;

import java.nio.file.Path;
import java.util.List;

public record SandboxRequest(
    Path originalDcp,
    List<SandboxEditPlan> editPlans,
    int workerCount,
    WorkerTimingContext timingContext,
    int probeBudget
) {
    public SandboxRequest(
        Path originalDcp,
        List<SandboxEditPlan> editPlans,
        int workerCount,
        WorkerTimingContext timingContext
    ) {
        this(
            originalDcp,
            editPlans,
            workerCount,
            timingContext,
            SandboxAffectedPathResolver.DEFAULT_PROBE_BUDGET
        );
    }

    public SandboxRequest {
        editPlans = editPlans == null ? List.of() : List.copyOf(editPlans);
        if (timingContext == null) {
            throw new IllegalArgumentException("sandbox request requires WorkerTimingContext");
        }
        probeBudget = probeBudget <= 0
            ? SandboxAffectedPathResolver.DEFAULT_PROBE_BUDGET
            : probeBudget;
    }
}
