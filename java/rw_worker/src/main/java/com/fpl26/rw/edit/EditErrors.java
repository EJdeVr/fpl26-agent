package com.fpl26.rw.edit;

import com.fpl26.rw.JsonSupport;

public final class EditErrors {
    private EditErrors() {
    }

    public static String error(String reason, String message) {
        return error(reason, message, "");
    }

    public static String error(String reason, String message, String extraFields) {
        return "\"status\":\"error\""
            + ",\"rejection_reason\":\"" + JsonSupport.escape(reason) + "\""
            + ",\"message\":\"" + JsonSupport.escape(message) + "\""
            + (extraFields.isEmpty() ? "" : "," + extraFields);
    }
}
