package com.fpl26.rw.sandbox;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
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
    Double sandboxScorePs,
    String sandboxTimingMode,
    String sandboxTimingStatus,
    String probeUnionDigest,
    int probeUnionSize,
    int resolvedProbeCount,
    int unresolvedProbeCount,
    int absentProbeCount,
    int resolvedSegmentCount,
    int unresolvedSegmentCount,
    String worstProbeKind,
    String worstProbeKey,
    Double worstProbeDelayPs,
    String capStatus,
    String capReason,
    String capObject,
    int capValue,
    int capLimit,
    int changedCells,
    int changedNets,
    int changedSinks,
    long startedAtEpochMs,
    long endedAtEpochMs,
    long durationMs,
    String failureClassification,
    String exceptionClass,
    String exceptionMessage,
    List<Map<String, Object>> probeResolutionSample,
    Map<String, Object> routeRepairEvidence
) {
    public SandboxMeasurement {
        candidateId = safeString(candidateId);
        candidateOrder = Math.max(0, candidateOrder);
        comparisonGroupId = safeString(comparisonGroupId);
        routeRepairStatus = safeString(routeRepairStatus);
        unresolvedPinCount = Math.max(0, unresolvedPinCount);
        unroutedPinCount = Math.max(0, unroutedPinCount);
        sandboxTimingMode = safeString(sandboxTimingMode);
        sandboxTimingStatus = safeString(sandboxTimingStatus);
        probeUnionDigest = safeString(probeUnionDigest);
        probeUnionSize = Math.max(0, probeUnionSize);
        resolvedProbeCount = Math.max(0, resolvedProbeCount);
        unresolvedProbeCount = Math.max(0, unresolvedProbeCount);
        absentProbeCount = Math.max(0, absentProbeCount);
        resolvedSegmentCount = Math.max(0, resolvedSegmentCount);
        unresolvedSegmentCount = Math.max(0, unresolvedSegmentCount);
        worstProbeKind = safeString(worstProbeKind);
        worstProbeKey = safeString(worstProbeKey);
        capStatus = safeString(capStatus);
        capReason = safeString(capReason);
        capObject = safeString(capObject);
        capValue = Math.max(0, capValue);
        capLimit = Math.max(0, capLimit);
        changedCells = Math.max(0, changedCells);
        changedNets = Math.max(0, changedNets);
        changedSinks = Math.max(0, changedSinks);
        startedAtEpochMs = Math.max(0L, startedAtEpochMs);
        endedAtEpochMs = Math.max(startedAtEpochMs, endedAtEpochMs);
        durationMs = Math.max(0L, durationMs);
        failureClassification = safeString(failureClassification);
        exceptionClass = safeString(exceptionClass);
        exceptionMessage = safeString(exceptionMessage);
        probeResolutionSample = immutableMapList(probeResolutionSample);
        routeRepairEvidence = routeRepairEvidence == null ? Map.of() : Map.copyOf(routeRepairEvidence);
    }

    public boolean completeAndRouted() {
        return applySucceeded
            && routeRepairSucceeded
            && unresolvedPinCount == 0
            && unroutedPinCount == 0
            && sandboxScorePs != null
            && Double.isFinite(sandboxScorePs)
            && resolvedProbeCount > 0;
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
            "",
            "",
            null,
            "",
            "",
            "",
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
            List.of(),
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
        values.put("sandbox_score_ps", sandboxScorePs);
        values.put("sandbox_timing_mode", sandboxTimingMode);
        values.put("sandbox_timing_status", sandboxTimingStatus);
        values.put("probe_union_digest", probeUnionDigest);
        values.put("probe_union_size", probeUnionSize);
        values.put("resolved_probe_count", resolvedProbeCount);
        values.put("unresolved_probe_count", unresolvedProbeCount);
        values.put("absent_probe_count", absentProbeCount);
        values.put("resolved_segment_count", resolvedSegmentCount);
        values.put("unresolved_segment_count", unresolvedSegmentCount);
        values.put("worst_probe_kind", worstProbeKind);
        values.put("worst_probe_key", worstProbeKey);
        values.put("worst_probe_delay_ps", worstProbeDelayPs);
        values.put("cap_status", capStatus);
        values.put("cap_reason", capReason);
        values.put("cap_object", capObject);
        values.put("cap_value", capValue);
        values.put("cap_limit", capLimit);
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
        values.put("probe_resolution_sample", probeResolutionSample);
        values.put("route_repair_evidence", routeRepairEvidence);
        return values;
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }

    private static List<Map<String, Object>> immutableMapList(List<Map<String, Object>> values) {
        if (values == null || values.isEmpty()) {
            return List.of();
        }
        List<Map<String, Object>> copy = new ArrayList<>();
        for (Map<String, Object> row : values) {
            copy.add(row == null ? Map.of() : Map.copyOf(row));
        }
        return List.copyOf(copy);
    }
}
