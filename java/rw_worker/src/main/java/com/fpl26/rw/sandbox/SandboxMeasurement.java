package com.fpl26.rw.sandbox;

import java.util.LinkedHashMap;
import java.util.Map;

public record SandboxMeasurement(
    String candidateId,
    int candidateOrder,
    String comparisonGroupId,
    boolean originalNoop,
    boolean applySucceeded,
    boolean routeRepairSucceeded,
    String routeRepairStatus,
    int unresolvedPinCount,
    int unroutedPinCount,
    Double sandboxRwCriticalPathDelayPs,
    String sandboxRwMeasurementScope,
    String sandboxRwDelaySource,
    String sandboxCorridorStatus,
    int sandboxCorridorNetCount,
    int sandboxCorridorTotalPipCount,
    int sandboxCorridorMaxFanout,
    int sandboxCorridorMaxPipCount,
    int sandboxCorridorCriticalPathCount,
    int sandboxCorridorCriticalPathSegmentCount,
    int sandboxCorridorMissingNetCount,
    int sandboxCorridorSkippedClockOrStaticNetCount,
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
        comparisonGroupId = safeString(comparisonGroupId);
        routeRepairStatus = safeString(routeRepairStatus);
        sandboxRwMeasurementScope = safeString(sandboxRwMeasurementScope);
        sandboxRwDelaySource = safeString(sandboxRwDelaySource);
        sandboxCorridorStatus = safeString(sandboxCorridorStatus);
        unresolvedPinCount = Math.max(0, unresolvedPinCount);
        unroutedPinCount = Math.max(0, unroutedPinCount);
        sandboxCorridorNetCount = Math.max(0, sandboxCorridorNetCount);
        sandboxCorridorTotalPipCount = Math.max(0, sandboxCorridorTotalPipCount);
        sandboxCorridorMaxFanout = Math.max(0, sandboxCorridorMaxFanout);
        sandboxCorridorMaxPipCount = Math.max(0, sandboxCorridorMaxPipCount);
        sandboxCorridorCriticalPathCount = Math.max(0, sandboxCorridorCriticalPathCount);
        sandboxCorridorCriticalPathSegmentCount = Math.max(
            0,
            sandboxCorridorCriticalPathSegmentCount
        );
        sandboxCorridorMissingNetCount = Math.max(0, sandboxCorridorMissingNetCount);
        sandboxCorridorSkippedClockOrStaticNetCount = Math.max(
            0,
            sandboxCorridorSkippedClockOrStaticNetCount
        );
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
            "",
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
        return failure(
            candidateId,
            candidateOrder,
            "",
            originalNoop,
            failureClassification,
            exceptionClass,
            exceptionMessage,
            startedAtEpochMs,
            endedAtEpochMs,
            durationMs
        );
    }

    public static SandboxMeasurement failure(
        String candidateId,
        int candidateOrder,
        String comparisonGroupId,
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
            comparisonGroupId,
            originalNoop,
            false,
            false,
            "failed",
            0,
            0,
            null,
            "",
            "",
            "",
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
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
        values.put("comparison_group_id", comparisonGroupId);
        values.put("original_noop", originalNoop);
        values.put("apply_succeeded", applySucceeded);
        values.put("route_repair_succeeded", routeRepairSucceeded);
        values.put("route_repair_status", routeRepairStatus);
        values.put("unresolved_pin_count", unresolvedPinCount);
        values.put("unrouted_pin_count", unroutedPinCount);
        values.put("sandbox_rw_critical_path_delay_ps", sandboxRwCriticalPathDelayPs);
        values.put("sandbox_corridor_critical_path_delay_ps", sandboxRwCriticalPathDelayPs);
        values.put("sandbox_rw_measurement_scope", sandboxRwMeasurementScope);
        values.put("sandbox_rw_delay_source", sandboxRwDelaySource);
        values.put("sandbox_corridor_status", sandboxCorridorStatus);
        values.put("sandbox_corridor_net_count", sandboxCorridorNetCount);
        values.put("sandbox_corridor_total_pip_count", sandboxCorridorTotalPipCount);
        values.put("sandbox_corridor_max_fanout", sandboxCorridorMaxFanout);
        values.put("sandbox_corridor_max_pip_count", sandboxCorridorMaxPipCount);
        values.put("sandbox_corridor_critical_path_count", sandboxCorridorCriticalPathCount);
        values.put(
            "sandbox_corridor_critical_path_segment_count",
            sandboxCorridorCriticalPathSegmentCount
        );
        values.put("sandbox_corridor_missing_net_count", sandboxCorridorMissingNetCount);
        values.put(
            "sandbox_corridor_skipped_clock_or_static_net_count",
            sandboxCorridorSkippedClockOrStaticNetCount
        );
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
