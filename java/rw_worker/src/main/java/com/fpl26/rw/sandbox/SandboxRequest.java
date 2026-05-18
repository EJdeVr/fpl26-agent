package com.fpl26.rw.sandbox;

import java.nio.file.Path;
import java.util.List;

public record SandboxRequest(Path originalDcp, List<SandboxEditPlan> editPlans, int workerCount) {
    public SandboxRequest {
        editPlans = editPlans == null ? List.of() : List.copyOf(editPlans);
    }
}
