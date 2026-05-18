package com.fpl26.rw.sandbox;

import java.util.Map;

public record CellCloneOp(
    String sourceCellName,
    String cloneCellName,
    String primitiveType,
    Map<String, String> propertyOverrides
) {
    public CellCloneOp {
        sourceCellName = safeString(sourceCellName);
        cloneCellName = safeString(cloneCellName);
        primitiveType = safeString(primitiveType);
        propertyOverrides = propertyOverrides == null ? Map.of() : Map.copyOf(propertyOverrides);
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }
}
