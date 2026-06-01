package com.fpl26.rw;

import java.util.Objects;

final class BranchGeometryKey {
    final String netName;
    final String sourcePinName;
    final String sinkPinName;
    final int maxNetPips;
    final int maxBranchWalkPips;

    BranchGeometryKey(
        String netName,
        String sourcePinName,
        String sinkPinName,
        int maxNetPips,
        int maxBranchWalkPips
    ) {
        this.netName = netName == null ? "" : netName;
        this.sourcePinName = sourcePinName == null ? "" : sourcePinName;
        this.sinkPinName = sinkPinName == null ? "" : sinkPinName;
        this.maxNetPips = maxNetPips;
        this.maxBranchWalkPips = maxBranchWalkPips;
    }

    @Override
    public boolean equals(Object other) {
        if (!(other instanceof BranchGeometryKey)) {
            return false;
        }
        BranchGeometryKey key = (BranchGeometryKey) other;
        return netName.equals(key.netName)
            && sourcePinName.equals(key.sourcePinName)
            && sinkPinName.equals(key.sinkPinName)
            && maxNetPips == key.maxNetPips
            && maxBranchWalkPips == key.maxBranchWalkPips;
    }

    @Override
    public int hashCode() {
        return Objects.hash(
            netName,
            sourcePinName,
            sinkPinName,
            maxNetPips,
            maxBranchWalkPips
        );
    }
}
