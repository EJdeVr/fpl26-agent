package com.fpl26.rw.dto;

public final class FeatureResponse {
    public static final int SCHEMA_VERSION = 1;

    public final int schemaVersion;
    public final String requestId;
    public final boolean accepted;
    public final String message;

    public FeatureResponse(String requestId, boolean accepted, String message) {
        this.schemaVersion = SCHEMA_VERSION;
        this.requestId = requestId;
        this.accepted = accepted;
        this.message = message;
    }
}
