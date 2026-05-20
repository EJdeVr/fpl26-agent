package com.fpl26.rw.sandbox;

public record BurdenProbePath(
    String netName,
    String sourcePinName,
    String sinkPinName,
    String probeKind
) {
    public BurdenProbePath {
        netName = safeString(netName);
        sourcePinName = safeString(sourcePinName);
        sinkPinName = safeString(sinkPinName);
        probeKind = safeString(probeKind);
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }
}
