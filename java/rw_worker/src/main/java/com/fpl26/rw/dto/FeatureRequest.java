package com.fpl26.rw.dto;

public final class FeatureRequest {
    public static final int SCHEMA_VERSION = 1;

    public final int schemaVersion;
    public final String requestId;
    public final Checkpoint checkpoint;

    public FeatureRequest(
        String requestId,
        Checkpoint checkpoint
    ) {
        this.schemaVersion = SCHEMA_VERSION;
        this.requestId = requestId;
        this.checkpoint = checkpoint;
    }

    public static final class Checkpoint {
        public final String path;
        public final long byteCount;
        public final String sha256;

        public Checkpoint(String path, long byteCount, String sha256) {
            this.path = path;
            this.byteCount = byteCount;
            this.sha256 = sha256;
        }
    }
}
