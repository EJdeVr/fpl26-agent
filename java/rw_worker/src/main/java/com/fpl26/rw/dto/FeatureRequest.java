package com.fpl26.rw.dto;

public final class FeatureRequest {
    public static final int SCHEMA_VERSION = 1;

    public final int schemaVersion;
    public final String requestId;
    public final CheckpointIdentityDto checkpoint;

    public FeatureRequest(String requestId, CheckpointIdentityDto checkpoint) {
        this.schemaVersion = SCHEMA_VERSION;
        this.requestId = requestId;
        this.checkpoint = checkpoint;
    }
}
