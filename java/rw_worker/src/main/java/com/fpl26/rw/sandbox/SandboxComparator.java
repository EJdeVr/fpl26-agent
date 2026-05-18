package com.fpl26.rw.sandbox;

import java.util.Comparator;
import java.util.List;

public final class SandboxComparator {
    private SandboxComparator() {
    }

    public static SandboxMeasurement chooseWinner(List<SandboxMeasurement> measurements) {
        if (measurements == null || measurements.isEmpty()) {
            return SandboxMeasurement.failure(
                "original_noop",
                true,
                "java.lang.IllegalArgumentException",
                "sandbox comparison requires at least original_noop"
            );
        }
        return measurements.stream()
            .min(SandboxComparator::compare)
            .orElse(measurements.get(0));
    }

    private static int compare(SandboxMeasurement left, SandboxMeasurement right) {
        Comparator<SandboxMeasurement> comparator = Comparator
            .comparingInt((SandboxMeasurement measurement) -> measurement.completeAndRouted() ? 0 : 1)
            .thenComparingInt(SandboxComparator::unroutedBurden)
            .thenComparingDouble(SandboxComparator::criticalPathDelaySortKey)
            .thenComparingInt(SandboxMeasurement::criticalPathPipCount)
            .thenComparingInt(SandboxMeasurement::criticalPathSpan)
            .thenComparingInt(SandboxMeasurement::destinationOrNewNetFanout)
            .thenComparingInt(SandboxMeasurement::destinationOrNewNetSpan)
            .thenComparingInt(SandboxComparator::editSize)
            .thenComparingInt((SandboxMeasurement measurement) -> measurement.originalNoop() ? 0 : 1)
            .thenComparing(SandboxMeasurement::candidateId);
        return comparator.compare(left, right);
    }

    private static int unroutedBurden(SandboxMeasurement measurement) {
        return measurement.unresolvedPinCount() + measurement.unroutedPinCount();
    }

    private static double criticalPathDelaySortKey(SandboxMeasurement measurement) {
        Double delay = measurement.sandboxRwCriticalPathDelayPs();
        return delay == null || !Double.isFinite(delay) ? Double.POSITIVE_INFINITY : delay;
    }

    private static int editSize(SandboxMeasurement measurement) {
        return measurement.changedCells() + measurement.changedNets() + measurement.changedSinks();
    }
}
