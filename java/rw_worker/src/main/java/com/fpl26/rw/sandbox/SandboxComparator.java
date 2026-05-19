package com.fpl26.rw.sandbox;

import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public final class SandboxComparator {
    private static final String DECISION_KIND_EDIT_WINS = "corridor_edit_winner";
    private static final String DECISION_KIND_NOOP_WINS = "corridor_noop_winner";
    private static final String DECISION_KIND_INCONCLUSIVE = "corridor_timing_inconclusive";

    private SandboxComparator() {
    }

    public static Decision chooseWinner(List<SandboxMeasurement> measurements) {
        if (measurements == null || measurements.isEmpty()) {
            return Decision.inconclusive(
                "missing_sandbox_measurements",
                "sandbox comparison requires at least one no-op/edit measurement pair"
            );
        }
        Map<String, Pair> pairs = pairsByComparisonGroup(measurements);
        Pair bestPair = null;
        for (Pair pair : pairs.values()) {
            if (!pair.complete()) {
                continue;
            }
            if (bestPair == null || comparePairs(pair, bestPair) < 0) {
                bestPair = pair;
            }
        }
        if (bestPair == null) {
            return Decision.inconclusive(
                "clustered_sandbox_corridor_timing_unavailable",
                "no sandbox candidate had both no-op and edited corridor timing measurements"
            );
        }
        double deltaPs = bestPair.edit().sandboxRwCriticalPathDelayPs()
            - bestPair.noop().sandboxRwCriticalPathDelayPs();
        if (deltaPs < 0.0d) {
            return new Decision(
                SandboxResult.STATUS_OK,
                bestPair.edit().candidateId(),
                false,
                DECISION_KIND_EDIT_WINS,
                "",
                "edited corridor delay improved by " + deltaPs + " ps"
            );
        }
        if (deltaPs == 0.0d) {
            return Decision.inconclusive(
                "clustered_sandbox_corridor_timing_tie",
                "best edited candidate and paired no-op had identical corridor delay"
            );
        }
        return new Decision(
            SandboxResult.STATUS_OK,
            bestPair.noop().candidateId(),
            true,
            DECISION_KIND_NOOP_WINS,
            "clustered_sandbox_original_noop_wins",
            "no-op corridor delay was not worse than the best edited candidate"
        );
    }

    private static Map<String, Pair> pairsByComparisonGroup(List<SandboxMeasurement> measurements) {
        Map<String, Pair> pairs = new LinkedHashMap<>();
        for (SandboxMeasurement measurement : measurements) {
            if (measurement == null) {
                continue;
            }
            String groupId = measurement.comparisonGroupId().isEmpty()
                ? measurement.candidateId()
                : measurement.comparisonGroupId();
            Pair previous = pairs.get(groupId);
            if (previous == null) {
                previous = new Pair(null, null);
            }
            pairs.put(
                groupId,
                measurement.originalNoop()
                    ? new Pair(measurement, previous.edit())
                    : new Pair(previous.noop(), measurement)
            );
        }
        return pairs;
    }

    private static int comparePairs(Pair left, Pair right) {
        int deltaCompare = Double.compare(deltaPs(left), deltaPs(right));
        if (deltaCompare != 0) {
            return deltaCompare;
        }
        return measurementComparator().compare(left.edit(), right.edit());
    }

    private static double deltaPs(Pair pair) {
        return pair.edit().sandboxRwCriticalPathDelayPs()
            - pair.noop().sandboxRwCriticalPathDelayPs();
    }

    private static Comparator<SandboxMeasurement> measurementComparator() {
        return Comparator
            .comparingDouble(SandboxComparator::criticalPathDelaySortKey)
            .thenComparingInt(SandboxMeasurement::criticalPathPipCount)
            .thenComparingInt(SandboxMeasurement::criticalPathSpan)
            .thenComparingInt(SandboxMeasurement::destinationOrNewNetFanout)
            .thenComparingInt(SandboxMeasurement::destinationOrNewNetSpan)
            .thenComparingInt(SandboxComparator::editSize)
            .thenComparing(SandboxMeasurement::candidateId);
    }

    private static double criticalPathDelaySortKey(SandboxMeasurement measurement) {
        Double delay = measurement.sandboxRwCriticalPathDelayPs();
        return delay == null || !Double.isFinite(delay) ? Double.POSITIVE_INFINITY : delay;
    }

    private static int editSize(SandboxMeasurement measurement) {
        return measurement.changedCells() + measurement.changedNets() + measurement.changedSinks();
    }

    private record Pair(SandboxMeasurement noop, SandboxMeasurement edit) {
        private boolean complete() {
            return noop != null && edit != null && noop.completeAndRouted() && edit.completeAndRouted();
        }
    }

    public record Decision(
        String status,
        String selectedCandidateId,
        boolean originalNoopWon,
        String decisionKind,
        String decisionReason,
        String decisionMessage
    ) {
        public Decision {
            status = status == null ? "" : status;
            selectedCandidateId = selectedCandidateId == null ? "" : selectedCandidateId;
            decisionKind = decisionKind == null ? "" : decisionKind;
            decisionReason = decisionReason == null ? "" : decisionReason;
            decisionMessage = decisionMessage == null ? "" : decisionMessage;
        }

        private static Decision inconclusive(String reason, String message) {
            return new Decision(
                SandboxResult.STATUS_INCONCLUSIVE,
                "",
                false,
                DECISION_KIND_INCONCLUSIVE,
                reason,
                message
            );
        }
    }
}
