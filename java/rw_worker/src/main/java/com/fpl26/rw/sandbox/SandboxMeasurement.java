package com.fpl26.rw.sandbox;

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
    Double sandboxVivadoSkeletonWorstDelayPs,
    Double sandboxReliefWorstDelayPs,
    Double sandboxBurdenWorstDelayPs,
    String sandboxTimingMode,
    String sandboxTimingStatus,
    List<Integer> selectedPathIndices,
    int resolvedPathCount,
    int unresolvedPathCount,
    int resolvedSegmentCount,
    int unresolvedSegmentCount,
    boolean selectedPathTouchedEdit,
    int selectedPathEditedSegmentCount,
    int reliefPathCount,
    int burdenProbeCount,
    int resolvedBurdenProbeCount,
    int unresolvedBurdenProbeCount,
    int downstreamProbeCount,
    int resolvedDownstreamProbeCount,
    int unresolvedDownstreamProbeCount,
    Double downstreamWorstDelayPs,
    String downstreamWorstPathId,
    String worstPathKind,
    String worstPathId,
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
    Map<String, Object> routeRepairEvidence
) {
    /*
     * A complete measurement means the edit/no-op ran on an isolated Design
     * copy, route repair left no unresolved pins, and the fixed Vivado
     * critical-path ensemble resolved in RapidWright. The edit may touch none
     * of those paths; that produces a zero/tie style comparison instead of a
     * separate timing fallback or method-specific validity rule.
     */
    public SandboxMeasurement {
        candidateId = safeString(candidateId);
        candidateOrder = Math.max(0, candidateOrder);
        comparisonGroupId = safeString(comparisonGroupId);
        routeRepairStatus = safeString(routeRepairStatus);
        unresolvedPinCount = Math.max(0, unresolvedPinCount);
        unroutedPinCount = Math.max(0, unroutedPinCount);
        sandboxTimingMode = safeString(sandboxTimingMode);
        sandboxTimingStatus = safeString(sandboxTimingStatus);
        selectedPathIndices = selectedPathIndices == null ? List.of() : List.copyOf(selectedPathIndices);
        resolvedPathCount = Math.max(0, resolvedPathCount);
        unresolvedPathCount = Math.max(0, unresolvedPathCount);
        resolvedSegmentCount = Math.max(0, resolvedSegmentCount);
        unresolvedSegmentCount = Math.max(0, unresolvedSegmentCount);
        selectedPathEditedSegmentCount = Math.max(0, selectedPathEditedSegmentCount);
        reliefPathCount = Math.max(0, reliefPathCount);
        burdenProbeCount = Math.max(0, burdenProbeCount);
        resolvedBurdenProbeCount = Math.max(0, resolvedBurdenProbeCount);
        unresolvedBurdenProbeCount = Math.max(0, unresolvedBurdenProbeCount);
        downstreamProbeCount = Math.max(0, downstreamProbeCount);
        resolvedDownstreamProbeCount = Math.max(0, resolvedDownstreamProbeCount);
        unresolvedDownstreamProbeCount = Math.max(0, unresolvedDownstreamProbeCount);
        downstreamWorstPathId = safeString(downstreamWorstPathId);
        worstPathKind = safeString(worstPathKind);
        worstPathId = safeString(worstPathId);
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
        routeRepairEvidence = routeRepairEvidence == null ? Map.of() : Map.copyOf(routeRepairEvidence);
    }

    public boolean completeAndRouted() {
        return applySucceeded
            && routeRepairSucceeded
            && unresolvedPinCount == 0
            && unroutedPinCount == 0
            && sandboxVivadoSkeletonWorstDelayPs != null
            && Double.isFinite(sandboxVivadoSkeletonWorstDelayPs)
            && resolvedPathCount > 0;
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
        values.put("sandbox_worst_ensemble_delay_ps", sandboxVivadoSkeletonWorstDelayPs);
        values.put("sandbox_vivado_skeleton_worst_delay_ps", sandboxVivadoSkeletonWorstDelayPs);
        values.put("sandbox_worst_rw_path_delay_ps", sandboxVivadoSkeletonWorstDelayPs);
        values.put("sandbox_relief_worst_delay_ps", sandboxReliefWorstDelayPs);
        values.put("sandbox_burden_worst_delay_ps", sandboxBurdenWorstDelayPs);
        values.put("sandbox_timing_mode", sandboxTimingMode);
        values.put("sandbox_timing_status", sandboxTimingStatus);
        values.put("selected_path_indices", selectedPathIndices);
        values.put("resolved_path_count", resolvedPathCount);
        values.put("unresolved_path_count", unresolvedPathCount);
        values.put("resolved_segment_count", resolvedSegmentCount);
        values.put("unresolved_segment_count", unresolvedSegmentCount);
        values.put("selected_path_touched_edit", selectedPathTouchedEdit);
        values.put("selected_path_edited_segment_count", selectedPathEditedSegmentCount);
        values.put("relief_path_count", reliefPathCount);
        values.put("burden_probe_count", burdenProbeCount);
        values.put("resolved_burden_probe_count", resolvedBurdenProbeCount);
        values.put("unresolved_burden_probe_count", unresolvedBurdenProbeCount);
        values.put("downstream_probe_count", downstreamProbeCount);
        values.put("resolved_downstream_probe_count", resolvedDownstreamProbeCount);
        values.put("unresolved_downstream_probe_count", unresolvedDownstreamProbeCount);
        values.put("downstream_worst_delay_ps", downstreamWorstDelayPs);
        values.put("downstream_worst_path_id", downstreamWorstPathId);
        values.put("worst_path_kind", worstPathKind);
        values.put("worst_path_id", worstPathId);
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
        values.put("route_repair_evidence", routeRepairEvidence);
        return values;
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }
}
