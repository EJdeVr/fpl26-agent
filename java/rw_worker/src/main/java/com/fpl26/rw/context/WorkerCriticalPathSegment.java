package com.fpl26.rw.context;

public record WorkerCriticalPathSegment(
    String netName,
    String sourcePinName,
    String sinkPinName
) {
    public WorkerCriticalPathSegment {
        netName = safeString(netName);
        sourcePinName = safeString(sourcePinName);
        sinkPinName = safeString(sinkPinName);
    }

    private static String safeString(String value) {
        return value == null ? "" : value;
    }
}
