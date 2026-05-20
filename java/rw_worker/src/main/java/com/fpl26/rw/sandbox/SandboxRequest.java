package com.fpl26.rw.sandbox;

import com.fpl26.rw.context.WorkerTimingContext;

import java.nio.file.Path;
import java.util.List;

public record SandboxRequest(
    Path originalDcp,
    List<SandboxEditPlan> editPlans,
    int workerCount,
    WorkerTimingContext timingContext,
    int designCacheMemoryMb
) {
    public SandboxRequest {
        editPlans = editPlans == null ? List.of() : List.copyOf(editPlans);
        workerCount = Math.max(1, workerCount);
        designCacheMemoryMb = Math.max(0, designCacheMemoryMb);
        if (timingContext == null) {
            throw new IllegalArgumentException("sandbox request requires WorkerTimingContext");
        }
    }
}
