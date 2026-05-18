package com.fpl26.rw.sandbox;

public record NetFanoutCutOp(String sourceNetName, int splitDriverCount, boolean onlyUseEmptySites) {
    public NetFanoutCutOp {
        sourceNetName = sourceNetName == null ? "" : sourceNetName;
        splitDriverCount = Math.max(2, splitDriverCount);
    }
}
