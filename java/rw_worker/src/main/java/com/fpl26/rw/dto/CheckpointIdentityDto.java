package com.fpl26.rw.dto;

public final class CheckpointIdentityDto {
    public static final int SCHEMA_VERSION = 1;

    public final int schemaVersion;
    public final String path;
    public final long byteCount;
    public final String sha256;

    public CheckpointIdentityDto(String path, long byteCount, String sha256) {
        this.schemaVersion = SCHEMA_VERSION;
        this.path = path;
        this.byteCount = byteCount;
        this.sha256 = sha256;
    }
}
