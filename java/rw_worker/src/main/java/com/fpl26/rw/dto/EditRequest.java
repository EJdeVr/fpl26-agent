package com.fpl26.rw.dto;

public final class EditRequest {
    public static final int SCHEMA_VERSION = 1;

    public final int schemaVersion;
    public final String editId;
    public final Checkpoint checkpoint;
    public final String action;

    public EditRequest(
        String editId,
        Checkpoint checkpoint,
        String action
    ) {
        this.schemaVersion = SCHEMA_VERSION;
        this.editId = editId;
        this.checkpoint = checkpoint;
        this.action = action;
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
