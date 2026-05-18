package com.fpl26.rw.sandbox;

import java.util.Map;

public record SandboxMeasurement(
    String candidateId,
    boolean originalNoop,
    boolean applySucceeded,
    boolean routeRepairSucceeded,
    String routeRepairStatus,
    int unresolvedPinCount,
    int unroutedPinCount,
    Double sandboxRwCriticalPathDelayPs,
    int criticalPathPipCount,
    int criticalPathSpan,
    int destinationOrNewNetFanout,
    int destinationOrNewNetSpan,
    int changedCells,
    int changedNets,
    int changedSinks,
    String exceptionClass,
    String exceptionMessage,
    Map<String, Object> routeRepairEvidence
) {
    public SandboxMeasurement {
        candidateId = safeString(candidateId);
        routeRepairStatus = safeString(routeRepairStatus);
        unresolvedPinCount = Math.max(0, unresolvedPinCount);
        unroutedPinCount = Math.max(0, unroutedPinCount);
        criticalPathPipCount = Math.max(0, criticalPathPipCount);
        criticalPathSpan = Math.max(0, criticalPathSpan);
        destinationOrNewNetFanout = Math.max(0, destinationOrNewNetFanout);
        destinationOrNewNetSpan = Math.max(0, destinationOrNewNetSpan);
        changedCells = Math.max(0, changedCells);
        changedNets = Math.max(0, changedNets);
        changedSinks = Math.max(0, changedSinks);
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
        return new SandboxMeasurement(
            candidateId,
            originalNoop,
            false,
            false,
            "failed",
            0,
            0,
            null,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            exceptionClass,
            exceptionMessage,
            Map.of()
        );
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }
}
