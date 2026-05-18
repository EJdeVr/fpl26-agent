package com.fpl26.rw.sandbox;

public record PinDisconnectOp(String cellName, String pinName) {
    public PinDisconnectOp {
        cellName = safeString(cellName);
        pinName = safeString(pinName);
    }

    String logicalPinPath() {
        return cellName + "/" + pinName;
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }
}
