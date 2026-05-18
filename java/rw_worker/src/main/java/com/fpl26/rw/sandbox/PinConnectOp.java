package com.fpl26.rw.sandbox;

public record PinConnectOp(String cellName, String pinName, String netName) {
    public PinConnectOp {
        cellName = safeString(cellName);
        pinName = safeString(pinName);
        netName = safeString(netName);
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }
}
