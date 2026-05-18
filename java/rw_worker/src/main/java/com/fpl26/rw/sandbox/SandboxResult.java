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
    String exceptionMessage
) {
    public static final String STATUS_OK = "ok";
    public static final String STATUS_FAILED = "failed";

    public SandboxResult {
        status = status == null ? "" : status;
        selectedCandidateId = selectedCandidateId == null ? "" : selectedCandidateId;
        measurements = measurements == null ? List.of() : List.copyOf(measurements);
        exceptionClass = exceptionClass == null ? "" : exceptionClass;
        exceptionMessage = exceptionMessage == null ? "" : exceptionMessage;
    }

    public static SandboxResult failed(String exceptionClass, String exceptionMessage) {
        return new SandboxResult(
            STATUS_FAILED,
            "original_noop",
            true,
            List.of(),
            exceptionClass,
            exceptionMessage
        );
    }

    public SandboxMeasurement originalNoopMeasurement() {
        for (SandboxMeasurement measurement : measurements) {
            if (measurement.originalNoop()) {
                return measurement;
            }
        }
        return null;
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
        List<Map<String, Object>> rows = new ArrayList<>();
        for (SandboxMeasurement measurement : measurements) {
            rows.add(measurement.toMap());
        }
        values.put("measurements", rows);
        return values;
    }
}
