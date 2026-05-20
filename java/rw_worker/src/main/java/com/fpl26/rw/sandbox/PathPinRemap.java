package com.fpl26.rw.sandbox;

public record PathPinRemap(String originalPinName, String replacementPinName) {
    public PathPinRemap {
        originalPinName = safeString(originalPinName);
        replacementPinName = safeString(replacementPinName);
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }
}
