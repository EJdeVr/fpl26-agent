package com.fpl26.rw.dto;

public final class EditRequest {
    public static final int SCHEMA_VERSION = 1;

    public final int schemaVersion;
    public final String editId;
    public final CheckpointIdentityDto checkpoint;
    public final String action;

    public EditRequest(String editId, CheckpointIdentityDto checkpoint, String action) {
        this.schemaVersion = SCHEMA_VERSION;
        this.editId = editId;
        this.checkpoint = checkpoint;
        this.action = action;
    }
}
