package com.fpl26.rw.sandbox;

import java.util.List;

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
}
