package com.fpl26.rw.sandbox;

import com.fpl26.rw.context.WorkerTimingContext;

public interface SandboxPlanProvider {
    SandboxEditPlan toSandboxEditPlan(WorkerTimingContext timingContext);
}
