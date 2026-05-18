package com.fpl26.rw.sandbox;

public record NetCreateOp(String netName) {
    public NetCreateOp {
        netName = netName == null ? "" : netName;
    }
}
