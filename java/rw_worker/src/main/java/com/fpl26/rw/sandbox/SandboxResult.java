package com.fpl26.rw.sandbox;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public record SandboxResult(
    String status,
    String selectedCandidateId,
    boolean originalNoopWon,
    List<SandboxMeasurement> measurements,
    String exceptionClass,
    String exceptionMessage,
    int workerCount,
    String executionMode,
    int parallelCandidateCount,
    int criticalPathCount,
    List<Integer> criticalPathIndices,
    String decisionKind,
    String decisionReason,
    String decisionMessage,
    Double noopWorstRwDelayPs,
    Double editWorstRwDelayPs,
    Double sandboxDeltaPs,
    Map<String, Object> executionEvidence
) {
    public static final String STATUS_OK = "ok";
    public static final String STATUS_FAILED = "failed";
    public static final String STATUS_INCONCLUSIVE = "inconclusive";

    public SandboxResult {
        status = status == null ? "" : status;
        selectedCandidateId = selectedCandidateId == null ? "" : selectedCandidateId;
        measurements = measurements == null ? List.of() : List.copyOf(measurements);
        exceptionClass = exceptionClass == null ? "" : exceptionClass;
        exceptionMessage = exceptionMessage == null ? "" : exceptionMessage;
        workerCount = Math.max(1, workerCount);
        executionMode = executionMode == null ? "" : executionMode;
        parallelCandidateCount = Math.max(0, parallelCandidateCount);
        criticalPathCount = Math.max(0, criticalPathCount);
        criticalPathIndices = criticalPathIndices == null ? List.of() : List.copyOf(criticalPathIndices);
        decisionKind = decisionKind == null ? "" : decisionKind;
        decisionReason = decisionReason == null ? "" : decisionReason;
        decisionMessage = decisionMessage == null ? "" : decisionMessage;
        executionEvidence = executionEvidence == null ? Map.of() : Map.copyOf(executionEvidence);
    }

    public static SandboxResult failed(String exceptionClass, String exceptionMessage) {
        return new SandboxResult(
            STATUS_FAILED,
            "original_noop",
            true,
            List.of(),
            exceptionClass,
            exceptionMessage,
            1,
            "failed",
            0,
            0,
            List.of(),
            "infrastructure_failure",
            "clustered_sandbox_infrastructure_failure",
            exceptionMessage,
            null,
            null,
            null,
            Map.of()
        );
    }

    public SandboxMeasurement originalNoopMeasurement() {
        SandboxMeasurement firstNoop = null;
        for (SandboxMeasurement measurement : measurements) {
            if (measurement.originalNoop()) {
                if (firstNoop == null) {
                    firstNoop = measurement;
                }
                if (measurement.completeAndRouted()) {
                    return measurement;
                }
            }
        }
        return firstNoop;
    }

    public SandboxMeasurement selectedMeasurement() {
        for (SandboxMeasurement measurement : measurements) {
            if (measurement.candidateId().equals(selectedCandidateId)) {
                return measurement;
            }
        }
        return null;
    }

    public Map<String, Object> toMap() {
        Map<String, Object> values = new LinkedHashMap<>();
        values.put("status", status);
        values.put("selected_candidate_id", selectedCandidateId);
        values.put("original_noop_won", originalNoopWon);
        values.put("exception_class", exceptionClass);
        values.put("exception_message", exceptionMessage);
        values.put("worker_count", workerCount);
        values.put("execution_mode", executionMode);
        values.put("parallel_candidate_count", parallelCandidateCount);
        values.put("critical_path_count", criticalPathCount);
        values.put("critical_path_indices", criticalPathIndices);
        values.put("sandbox_path_ensemble_size", criticalPathIndices.size());
        values.put("decision_kind", decisionKind);
        values.put("decision_reason", decisionReason);
        values.put("decision_message", decisionMessage);
        values.put("sandbox_score_mode", "lowest_worst_bounded_ensemble_delay");
        values.put("noop_score_ps", noopWorstRwDelayPs);
        values.put("best_edit_score_ps", editWorstRwDelayPs);
        values.put("noop_worst_rw_delay_ps", noopWorstRwDelayPs);
        values.put("edit_worst_rw_delay_ps", editWorstRwDelayPs);
        values.put("sandbox_delta_ps", sandboxDeltaPs);
        values.put("execution_evidence", executionEvidence);
        for (Map.Entry<String, Object> entry : executionEvidence.entrySet()) {
            values.putIfAbsent(entry.getKey(), entry.getValue());
        }
        List<Map<String, Object>> rows = new ArrayList<>();
        for (SandboxMeasurement measurement : measurements) {
            rows.add(measurement.toMap());
        }
        values.put("measurements", rows);
        return values;
    }
}
