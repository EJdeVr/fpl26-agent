package com.fpl26.rw.sandbox;

import java.util.LinkedHashMap;
import java.util.Map;

public record SandboxMeasurement(
    String candidateId,
    int candidateOrder,
    boolean originalNoop,
    boolean applySucceeded,
    boolean routeRepairSucceeded,
    String routeRepairStatus,
    int unresolvedPinCount,
    int unroutedPinCount,
    Double sandboxRwCriticalPathDelayPs,
    String sandboxRwMeasurementScope,
    String sandboxRwDelaySource,
    int criticalPathPipCount,
    int criticalPathSpan,
    int destinationOrNewNetFanout,
    int destinationOrNewNetSpan,
    int changedCells,
    int changedNets,
    int changedSinks,
    long startedAtEpochMs,
    long endedAtEpochMs,
    long durationMs,
    String failureClassification,
    String exceptionClass,
    String exceptionMessage,
    Map<String, Object> routeRepairEvidence
) {
    public SandboxMeasurement {
        candidateId = safeString(candidateId);
        candidateOrder = Math.max(0, candidateOrder);
        routeRepairStatus = safeString(routeRepairStatus);
        sandboxRwMeasurementScope = safeString(sandboxRwMeasurementScope);
        sandboxRwDelaySource = safeString(sandboxRwDelaySource);
        unresolvedPinCount = Math.max(0, unresolvedPinCount);
        unroutedPinCount = Math.max(0, unroutedPinCount);
        criticalPathPipCount = Math.max(0, criticalPathPipCount);
        criticalPathSpan = Math.max(0, criticalPathSpan);
        destinationOrNewNetFanout = Math.max(0, destinationOrNewNetFanout);
        destinationOrNewNetSpan = Math.max(0, destinationOrNewNetSpan);
        changedCells = Math.max(0, changedCells);
        changedNets = Math.max(0, changedNets);
        changedSinks = Math.max(0, changedSinks);
        startedAtEpochMs = Math.max(0L, startedAtEpochMs);
        endedAtEpochMs = Math.max(startedAtEpochMs, endedAtEpochMs);
        durationMs = Math.max(0L, durationMs);
        failureClassification = safeString(failureClassification);
        exceptionClass = safeString(exceptionClass);
        exceptionMessage = safeString(exceptionMessage);
        routeRepairEvidence = routeRepairEvidence == null ? Map.of() : Map.copyOf(routeRepairEvidence);
    }

    public boolean completeAndRouted() {
        return applySucceeded
            && routeRepairSucceeded
            && unresolvedPinCount == 0
            && unroutedPinCount == 0
            && sandboxRwCriticalPathDelayPs != null
            && Double.isFinite(sandboxRwCriticalPathDelayPs);
    }

    public static SandboxMeasurement failure(
        String candidateId,
        boolean originalNoop,
        String exceptionClass,
        String exceptionMessage
    ) {
        return failure(
            candidateId,
            0,
            originalNoop,
            "infrastructure_exception",
            exceptionClass,
            exceptionMessage,
            System.currentTimeMillis(),
            System.currentTimeMillis(),
            0L
        );
    }

    public static SandboxMeasurement failure(
        String candidateId,
        int candidateOrder,
        boolean originalNoop,
        String failureClassification,
        String exceptionClass,
        String exceptionMessage,
        long startedAtEpochMs,
        long endedAtEpochMs,
        long durationMs
    ) {
        return new SandboxMeasurement(
            candidateId,
            candidateOrder,
            originalNoop,
            false,
            false,
            "failed",
            0,
            0,
            null,
            "",
            "",
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            startedAtEpochMs,
            endedAtEpochMs,
            durationMs,
            failureClassification,
            exceptionClass,
            exceptionMessage,
            Map.of()
        );
    }

    public Map<String, Object> toMap() {
        Map<String, Object> values = new LinkedHashMap<>();
        values.put("candidate_id", candidateId);
        values.put("candidate_order", candidateOrder);
        values.put("original_noop", originalNoop);
        values.put("apply_succeeded", applySucceeded);
        values.put("route_repair_succeeded", routeRepairSucceeded);
        values.put("route_repair_status", routeRepairStatus);
        values.put("unresolved_pin_count", unresolvedPinCount);
        values.put("unrouted_pin_count", unroutedPinCount);
        values.put("sandbox_rw_critical_path_delay_ps", sandboxRwCriticalPathDelayPs);
        values.put("sandbox_rw_measurement_scope", sandboxRwMeasurementScope);
        values.put("sandbox_rw_delay_source", sandboxRwDelaySource);
        values.put("critical_path_pip_count", criticalPathPipCount);
        values.put("critical_path_span", criticalPathSpan);
        values.put("destination_or_new_net_fanout", destinationOrNewNetFanout);
        values.put("destination_or_new_net_span", destinationOrNewNetSpan);
        values.put("changed_cells", changedCells);
        values.put("changed_nets", changedNets);
        values.put("changed_sinks", changedSinks);
        values.put("started_at_epoch_ms", startedAtEpochMs);
        values.put("ended_at_epoch_ms", endedAtEpochMs);
        values.put("duration_ms", durationMs);
        values.put("failure_classification", failureClassification);
        values.put("complete_and_routed", completeAndRouted());
        values.put("exception_class", exceptionClass);
        values.put("exception_message", exceptionMessage);
        values.put("route_repair_evidence", routeRepairEvidence);
        return values;
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }
}
