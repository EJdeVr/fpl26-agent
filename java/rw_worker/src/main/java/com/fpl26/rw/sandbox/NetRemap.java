package com.fpl26.rw.sandbox;

public record NetRemap(String originalNetName, String replacementNetName) {
    public NetRemap {
        originalNetName = safeString(originalNetName);
        replacementNetName = safeString(replacementNetName);
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }
}
