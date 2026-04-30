package com.fpl26.rw.dto;

public final class FeatureRequest {
    public static final int SCHEMA_VERSION = 1;

    public final int schemaVersion;
    public final String requestId;
    public final String checkpointPath;
    public final long checkpointByteCount;
    public final String checkpointSha256;

    public FeatureRequest(
        String requestId,
        String checkpointPath,
        long checkpointByteCount,
        String checkpointSha256
    ) {
        this.schemaVersion = SCHEMA_VERSION;
        this.requestId = requestId;
        this.checkpointPath = checkpointPath;
        this.checkpointByteCount = checkpointByteCount;
        this.checkpointSha256 = checkpointSha256;
    }
}
