package com.fpl26.rw.dto;

public final class EditRequest {
    public static final int SCHEMA_VERSION = 1;

    public final int schemaVersion;
    public final String editId;
    public final String checkpointPath;
    public final long checkpointByteCount;
    public final String checkpointSha256;
    public final String action;

    public EditRequest(
        String editId,
        String checkpointPath,
        long checkpointByteCount,
        String checkpointSha256,
        String action
    ) {
        this.schemaVersion = SCHEMA_VERSION;
        this.editId = editId;
        this.checkpointPath = checkpointPath;
        this.checkpointByteCount = checkpointByteCount;
        this.checkpointSha256 = checkpointSha256;
        this.action = action;
    }
}
