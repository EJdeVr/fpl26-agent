package com.fpl26.rw.sandbox;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public record SandboxCandidatePreparation(
    String candidateId,
    int candidateOrder,
    String comparisonGroupId,
    SandboxEditPlan plan,
    boolean applySucceeded,
    boolean routeRepairSucceeded,
    String routeRepairStatus,
    int unroutedPinCount,
    int changedCells,
    int changedNets,
    int changedSinks,
    SandboxPhysicalDiff physicalDiff,
    boolean cachedDesignStored,
    long estimatedDesignMemoryMb,
    long startedAtEpochMs,
    long endedAtEpochMs,
    long durationMs,
    String failureClassification,
    String exceptionClass,
    String exceptionMessage,
    Map<String, Object> routeRepairEvidence
) {
    public SandboxCandidatePreparation {
        candidateId = safeString(candidateId);
        candidateOrder = Math.max(0, candidateOrder);
        comparisonGroupId = safeString(comparisonGroupId);
        routeRepairStatus = safeString(routeRepairStatus);
        unroutedPinCount = Math.max(0, unroutedPinCount);
        changedCells = Math.max(0, changedCells);
        changedNets = Math.max(0, changedNets);
        changedSinks = Math.max(0, changedSinks);
        physicalDiff = physicalDiff == null
            ? new SandboxPhysicalDiff(
                List.of(),
                List.of(),
                List.of(),
                List.of(),
                List.of(),
                List.of(),
                List.of(),
                List.of(),
                List.of(),
                List.of(),
                List.of(),
                List.of(),
                List.of()
            )
            : physicalDiff;
        estimatedDesignMemoryMb = Math.max(0L, estimatedDesignMemoryMb);
        startedAtEpochMs = Math.max(0L, startedAtEpochMs);
        endedAtEpochMs = Math.max(startedAtEpochMs, endedAtEpochMs);
        durationMs = Math.max(0L, durationMs);
        failureClassification = safeString(failureClassification);
        exceptionClass = safeString(exceptionClass);
        exceptionMessage = safeString(exceptionMessage);
        routeRepairEvidence = routeRepairEvidence == null ? Map.of() : Map.copyOf(routeRepairEvidence);
    }

    public boolean succeeded() {
        return applySucceeded && routeRepairSucceeded && unroutedPinCount == 0 && exceptionClass.isEmpty();
    }

    public SandboxMeasurement toFailedMeasurement() {
        return new SandboxMeasurement(
            candidateId.isEmpty() ? "unnamed_sandbox_candidate" : candidateId,
            candidateOrder,
            comparisonGroupId,
            false,
            applySucceeded,
            routeRepairSucceeded,
            routeRepairStatus.isEmpty() ? "failed" : routeRepairStatus,
            0,
            unroutedPinCount,
            null,
            null,
            null,
            "",
            "",
            List.of(),
            0,
            0,
            0,
            0,
            false,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            null,
            "",
            "",
            "",
            "",
            "",
            "",
            0,
            0,
            changedCells,
            changedNets,
            changedSinks,
            startedAtEpochMs,
            endedAtEpochMs,
            durationMs,
            failureClassification.isEmpty() ? "infrastructure_exception" : failureClassification,
            exceptionClass,
            exceptionMessage,
            routeRepairEvidence
        );
    }

    public Map<String, Object> toMap() {
        Map<String, Object> values = new LinkedHashMap<>();
        values.put("candidate_id", candidateId);
        values.put("candidate_order", candidateOrder);
        values.put("comparison_group_id", comparisonGroupId);
        values.put("apply_succeeded", applySucceeded);
        values.put("route_repair_succeeded", routeRepairSucceeded);
        values.put("route_repair_status", routeRepairStatus);
        values.put("unrouted_pin_count", unroutedPinCount);
        values.put("changed_cells", changedCells);
        values.put("changed_nets", changedNets);
        values.put("changed_sinks", changedSinks);
        values.put("cached_design_stored", cachedDesignStored);
        values.put("estimated_design_memory_mb", estimatedDesignMemoryMb);
        values.put("started_at_epoch_ms", startedAtEpochMs);
        values.put("ended_at_epoch_ms", endedAtEpochMs);
        values.put("duration_ms", durationMs);
        values.put("failure_classification", failureClassification);
        values.put("exception_class", exceptionClass);
        values.put("exception_message", exceptionMessage);
        values.put("physical_diff", physicalDiff.toMap());
        return values;
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }
}
