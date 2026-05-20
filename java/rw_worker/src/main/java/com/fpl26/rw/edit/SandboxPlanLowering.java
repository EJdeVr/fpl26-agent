package com.fpl26.rw.edit;

import com.fpl26.rw.context.WorkerTimingContext;
import com.fpl26.rw.sandbox.SandboxEditPlan;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Transitional JSON adapter for legacy tests and replay tooling.
 *
 * Production clustered candidates should build sandbox plans from their own
 * tactic-owned fields through CandidateSandboxPlanFactory and
 * ClusteredSandboxEditPlanFactory. Keeping JSON parsing here prevents the
 * production sandbox path from inferring edit semantics from emitted plan JSON.
 */
public final class SandboxPlanLowering {
    private SandboxPlanLowering() {
    }

    public static SandboxEditPlan fromPlanJson(
        String planJson,
        String candidateId,
        WorkerTimingContext timingContext
    ) {
        if (timingContext == null) {
            throw new IllegalArgumentException("sandbox lowering requires WorkerTimingContext");
        }
        Object parsed = EditJson.SimpleJsonParser.parse(planJson);
        if (!(parsed instanceof Map<?, ?> rawPlan)) {
            throw new IllegalArgumentException("sandbox lowering requires object replication plan");
        }
        return ClusteredSandboxEditPlanFactory.fromPlanMap(
            stringMap(rawPlan),
            candidateId,
            timingContext
        );
    }

    private static Map<String, Object> stringMap(Map<?, ?> rawMap) {
        Map<String, Object> map = new LinkedHashMap<>();
        for (Map.Entry<?, ?> entry : rawMap.entrySet()) {
            map.put(String.valueOf(entry.getKey()), entry.getValue());
        }
        return map;
    }
}
