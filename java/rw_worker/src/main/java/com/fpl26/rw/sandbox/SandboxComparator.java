package com.fpl26.rw.sandbox;

import java.util.ArrayList;
import java.util.List;

public final class SandboxComparator {
    private static final double TIMING_DELTA_EPSILON_PS = 2.0d;
    private static final String DECISION_KIND_EDIT_WINS = "vivado_skeleton_edit_winner";
    private static final String DECISION_KIND_NOOP_WINS = "vivado_skeleton_noop_winner";
    private static final String DECISION_KIND_INCONCLUSIVE = "vivado_skeleton_timing_inconclusive";
    private static final String DECISION_KIND_MEASUREMENT_FAILED = "sandbox_edit_measurement_failed";

    private SandboxComparator() {
    }

    /*
     * Sandbox selection is intentionally narrow:
     *   1. Measure the original no-op once on the fixed Vivado path ensemble.
     *   2. Compare every routed edit against that same RW-to-RW baseline.
     *   3. Use a tiny deadband so numerical noise becomes inconclusive.
     *
         * A no-op win is valid only when every executable edit that entered the
         * sandbox pool measured cleanly. Apply, repair, and timing failures are
         * sandbox execution failures, not evidence that the original wiring is
         * better than the failed edits.
         */
    public static Decision chooseWinner(List<SandboxMeasurement> measurements) {
        if (measurements == null || measurements.isEmpty()) {
            return Decision.inconclusive(
                "missing_sandbox_measurements",
                "sandbox comparison requires at least one no-op/edit measurement pair"
            );
        }
        SandboxMeasurement noop = sharedNoop(measurements);
        if (noop == null || !noop.completeAndRouted()) {
            return Decision.failed(
                noop == null ? "original_noop" : noop.candidateId(),
                "clustered_sandbox_original_noop_timing_unavailable",
                "shared no-op Vivado skeleton timing did not complete"
            );
        }
        List<SandboxMeasurement> editMeasurements = editMeasurements(measurements);
        if (editMeasurements.isEmpty()) {
            return Decision.inconclusive(
                "clustered_sandbox_no_edit_measurements",
                "sandbox comparison requires at least one executable edit measurement",
                noop.sandboxVivadoSkeletonWorstDelayPs(),
                null,
                null
            );
        }
        SandboxMeasurement failedEdit = firstFailedEdit(editMeasurements);
        if (failedEdit != null) {
            return Decision.failed(
                failedEdit.candidateId(),
                "clustered_sandbox_edit_measurement_failed",
                failedEditFailureMessage(failedEdit),
                noop.sandboxVivadoSkeletonWorstDelayPs(),
                failedEdit.sandboxVivadoSkeletonWorstDelayPs(),
                null
            );
        }
        List<SandboxMeasurement> completeEdits = completeEdits(measurements);
        if (completeEdits.isEmpty()) {
            return Decision.inconclusive(
                "clustered_sandbox_vivado_skeleton_timing_unavailable",
                "no sandbox edit had complete routed Vivado skeleton timing"
            );
        }
        SandboxMeasurement bestEdit = null;
        for (SandboxMeasurement edit : completeEdits) {
            if (bestEdit == null || compareEdits(edit, bestEdit) < 0) {
                bestEdit = edit;
            }
        }
        double deltaPs = deltaPs(noop, bestEdit);
        if (deltaPs < -TIMING_DELTA_EPSILON_PS) {
            return new Decision(
                SandboxResult.STATUS_OK,
                bestEdit.candidateId(),
                false,
                DECISION_KIND_EDIT_WINS,
                "",
                "edited Vivado path ensemble delay improved by " + deltaPs + " ps",
                noop.sandboxVivadoSkeletonWorstDelayPs(),
                bestEdit.sandboxVivadoSkeletonWorstDelayPs(),
                deltaPs
            );
        }
        if (Math.abs(deltaPs) <= TIMING_DELTA_EPSILON_PS) {
            return Decision.inconclusive(
                "clustered_sandbox_vivado_skeleton_timing_tie",
                "best edited candidate and paired no-op were within "
                    + TIMING_DELTA_EPSILON_PS
                    + " ps",
                noop.sandboxVivadoSkeletonWorstDelayPs(),
                bestEdit.sandboxVivadoSkeletonWorstDelayPs(),
                deltaPs
            );
        }
        return new Decision(
            SandboxResult.STATUS_OK,
            noop.candidateId(),
            true,
            DECISION_KIND_NOOP_WINS,
            "clustered_sandbox_original_noop_wins",
            "no-op Vivado path ensemble delay was better than the best edited candidate",
            noop.sandboxVivadoSkeletonWorstDelayPs(),
            bestEdit.sandboxVivadoSkeletonWorstDelayPs(),
            deltaPs
        );
    }

    private static SandboxMeasurement sharedNoop(List<SandboxMeasurement> measurements) {
        SandboxMeasurement firstNoop = null;
        for (SandboxMeasurement measurement : measurements) {
            if (measurement == null || !measurement.originalNoop()) {
                continue;
            }
            if (firstNoop == null) {
                firstNoop = measurement;
            }
            if (measurement.completeAndRouted()) {
                return measurement;
            }
        }
        return firstNoop;
    }

    private static List<SandboxMeasurement> editMeasurements(List<SandboxMeasurement> measurements) {
        List<SandboxMeasurement> edits = new ArrayList<>();
        for (SandboxMeasurement measurement : measurements) {
            if (measurement != null && !measurement.originalNoop()) {
                edits.add(measurement);
            }
        }
        return edits;
    }

    private static SandboxMeasurement firstFailedEdit(List<SandboxMeasurement> measurements) {
        for (SandboxMeasurement measurement : measurements) {
            if (measurement != null && !measurement.completeAndRouted()) {
                return measurement;
            }
        }
        return null;
    }

    private static List<SandboxMeasurement> completeEdits(List<SandboxMeasurement> measurements) {
        List<SandboxMeasurement> edits = new ArrayList<>();
        for (SandboxMeasurement measurement : measurements) {
            if (
                measurement != null
                    && !measurement.originalNoop()
                    && measurement.completeAndRouted()
            ) {
                edits.add(measurement);
            }
        }
        return edits;
    }

    private static int compareEdits(SandboxMeasurement left, SandboxMeasurement right) {
        int deltaCompare = Double.compare(
            left.sandboxVivadoSkeletonWorstDelayPs(),
            right.sandboxVivadoSkeletonWorstDelayPs()
        );
        if (deltaCompare != 0) {
            return deltaCompare;
        }
        return Integer.compare(left.candidateOrder(), right.candidateOrder());
    }

    private static double deltaPs(SandboxMeasurement noop, SandboxMeasurement edit) {
        return edit.sandboxVivadoSkeletonWorstDelayPs()
            - noop.sandboxVivadoSkeletonWorstDelayPs();
    }

    private static String failedEditFailureMessage(SandboxMeasurement edit) {
        if (edit == null) {
            return "sandbox edit measurement failed";
        }
        String classification = edit.failureClassification().isEmpty()
            ? "unknown"
            : edit.failureClassification();
        String exception = edit.exceptionClass().isEmpty()
            ? ""
            : " exception=" + edit.exceptionClass() + ": " + edit.exceptionMessage();
        return "sandbox edit measurement failed for "
            + edit.candidateId()
            + " classification="
            + classification
            + " route_status="
            + edit.routeRepairStatus()
            + " unrouted_pins="
            + edit.unroutedPinCount()
            + exception;
    }

    public record Decision(
        String status,
        String selectedCandidateId,
        boolean originalNoopWon,
        String decisionKind,
        String decisionReason,
        String decisionMessage,
        Double noopWorstRwDelayPs,
        Double editWorstRwDelayPs,
        Double sandboxDeltaPs
    ) {
        public Decision {
            status = status == null ? "" : status;
            selectedCandidateId = selectedCandidateId == null ? "" : selectedCandidateId;
            decisionKind = decisionKind == null ? "" : decisionKind;
            decisionReason = decisionReason == null ? "" : decisionReason;
            decisionMessage = decisionMessage == null ? "" : decisionMessage;
        }

        private static Decision inconclusive(String reason, String message) {
            return inconclusive(reason, message, null, null, null);
        }

        private static Decision inconclusive(
            String reason,
            String message,
            Double noopWorstRwDelayPs,
            Double editWorstRwDelayPs,
            Double sandboxDeltaPs
        ) {
            return new Decision(
                SandboxResult.STATUS_INCONCLUSIVE,
                "",
                false,
                DECISION_KIND_INCONCLUSIVE,
                reason,
                message,
                noopWorstRwDelayPs,
                editWorstRwDelayPs,
                sandboxDeltaPs
            );
        }

        private static Decision failed(
            String selectedCandidateId,
            String reason,
            String message
        ) {
            return failed(selectedCandidateId, reason, message, null, null, null);
        }

        private static Decision failed(
            String selectedCandidateId,
            String reason,
            String message,
            Double noopWorstRwDelayPs,
            Double editWorstRwDelayPs,
            Double sandboxDeltaPs
        ) {
            return new Decision(
                SandboxResult.STATUS_FAILED,
                selectedCandidateId,
                false,
                DECISION_KIND_MEASUREMENT_FAILED,
                reason,
                message,
                noopWorstRwDelayPs,
                editWorstRwDelayPs,
                sandboxDeltaPs
            );
        }
    }
}
