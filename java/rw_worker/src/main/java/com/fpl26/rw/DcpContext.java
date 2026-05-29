package com.fpl26.rw;

import com.xilinx.rapidwright.design.Design;

public final class DcpContext {
    private final Design design;
    private final DcpAnalysisCache analysisCache;
    private final DcpStore.CheckpointState state;

    public DcpContext(
        Design design,
        DcpAnalysisCache analysisCache,
        DcpStore.CheckpointState state
    ) {
        this.design = design;
        this.analysisCache = analysisCache;
        this.state = state;
    }

    public Design design() {
        return design;
    }

    public DcpAnalysisCache analysisCache() {
        return analysisCache;
    }

    public DcpStore.CheckpointState state() {
        return state;
    }
}
