package com.fpl26.rw.sandbox;

public record SinkMoveOp(
    String sinkCellName,
    String sinkPinName,
    String sourceNetName,
    String targetNetName
) {
    public SinkMoveOp {
        sinkCellName = safeString(sinkCellName);
        sinkPinName = safeString(sinkPinName);
        sourceNetName = safeString(sourceNetName);
        targetNetName = safeString(targetNetName);
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }
}
