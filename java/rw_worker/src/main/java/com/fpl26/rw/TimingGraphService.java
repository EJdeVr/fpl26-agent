package com.fpl26.rw;

import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;

public final class TimingGraphService {
    public NetFanoutSummary summarizeFanout(Design design) {
        int netCount = 0;
        int clockNetCount = 0;
        int maxNetFanout = 0;
        long fanoutTotal = 0L;
        for (Net net : design.getNets()) {
            netCount++;
            int fanout = Math.max(0, net.getFanOut());
            fanoutTotal += fanout;
            if (fanout > maxNetFanout) {
                maxNetFanout = fanout;
            }
            if (net.isClockNet()) {
                clockNetCount++;
            }
        }
        double meanNetFanout = netCount == 0 ? 0.0 : (double) fanoutTotal / (double) netCount;
        return new NetFanoutSummary(clockNetCount, maxNetFanout, meanNetFanout);
    }

    public static final class NetFanoutSummary {
        public final int clockNetCount;
        public final int maxNetFanout;
        public final double meanNetFanout;

        public NetFanoutSummary(int clockNetCount, int maxNetFanout, double meanNetFanout) {
            this.clockNetCount = clockNetCount;
            this.maxNetFanout = maxNetFanout;
            this.meanNetFanout = meanNetFanout;
        }
    }
}
