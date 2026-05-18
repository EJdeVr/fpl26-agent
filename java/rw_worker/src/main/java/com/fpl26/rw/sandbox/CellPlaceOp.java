package com.fpl26.rw.sandbox;

import java.util.Map;

public record CellPlaceOp(
    String cellName,
    String siteName,
    String belName,
    Map<String, String> pinMappings
) {
    public CellPlaceOp {
        cellName = safeString(cellName);
        siteName = safeString(siteName);
        belName = safeString(belName);
        pinMappings = pinMappings == null ? Map.of() : Map.copyOf(pinMappings);
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }
}
