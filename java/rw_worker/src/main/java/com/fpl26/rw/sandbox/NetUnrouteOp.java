package com.fpl26.rw.sandbox;

public record NetUnrouteOp(String netName) {
    public NetUnrouteOp {
        netName = netName == null ? "" : netName;
    }
}
