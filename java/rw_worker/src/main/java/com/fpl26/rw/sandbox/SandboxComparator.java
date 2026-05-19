package com.fpl26.rw.sandbox;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public final class SandboxComparator {
    private static final double TIMING_DELTA_EPSILON_PS = 2.0d;
    private static final String DECISION_KIND_EDIT_WINS = "vivado_skeleton_edit_winner";
    private static final String DECISION_KIND_NOOP_WINS = "vivado_skeleton_noop_winner";
    private static final String DECISION_KIND_INCONCLUSIVE = "vivado_skeleton_timing_inconclusive";

    private SandboxComparator() {
    }

    /*
     * Sandbox selection is intentionally narrow:
     *   1. Pair every edited measurement with its own no-op measurement.
     *   2. Compare only the Vivado critical-path skeleton delay delta.
     *   3. Use a tiny deadband so numerical noise becomes inconclusive.
     *
     * Route repair/apply failures and unresolvable skeletons are not alternate
     * rank signals. They make the optional sandbox inconclusive; the caller then
     * uses the structural leader that was already computed by the base planner.
     */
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
                "clustered_sandbox_vivado_skeleton_timing_unavailable",
                "no sandbox candidate had both no-op and edited Vivado skeleton timing measurements"
            );
        }
        double deltaPs = deltaPs(bestPair);
        if (deltaPs < -TIMING_DELTA_EPSILON_PS) {
            return new Decision(
                SandboxResult.STATUS_OK,
                bestPair.edit().candidateId(),
                false,
                DECISION_KIND_EDIT_WINS,
                "",
                "edited Vivado skeleton delay improved by " + deltaPs + " ps"
            );
        }
        if (Math.abs(deltaPs) <= TIMING_DELTA_EPSILON_PS) {
            return Decision.inconclusive(
                "clustered_sandbox_vivado_skeleton_timing_tie",
                "best edited candidate and paired no-op were within "
                    + TIMING_DELTA_EPSILON_PS
                    + " ps"
            );
        }
        return new Decision(
            SandboxResult.STATUS_OK,
            bestPair.noop().candidateId(),
            true,
            DECISION_KIND_NOOP_WINS,
            "clustered_sandbox_original_noop_wins",
            "no-op Vivado skeleton delay was better than the best edited candidate"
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
        return left.edit().candidateId().compareTo(right.edit().candidateId());
    }

    private static double deltaPs(Pair pair) {
        return pair.edit().sandboxVivadoSkeletonWorstDelayPs()
            - pair.noop().sandboxVivadoSkeletonWorstDelayPs();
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
