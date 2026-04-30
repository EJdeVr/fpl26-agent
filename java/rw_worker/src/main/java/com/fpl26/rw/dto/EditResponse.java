package com.fpl26.rw.dto;

import java.util.List;

public final class EditResponse {
    public static final int SCHEMA_VERSION = 1;

    public final int schemaVersion;
    public final String editId;
    public final boolean accepted;
    public final List<String> changedObjects;
    public final String message;

    public EditResponse(String editId, boolean accepted, List<String> changedObjects, String message) {
        this.schemaVersion = SCHEMA_VERSION;
        this.editId = editId;
        this.accepted = accepted;
        this.changedObjects = List.copyOf(changedObjects);
        this.message = message;
    }
}
