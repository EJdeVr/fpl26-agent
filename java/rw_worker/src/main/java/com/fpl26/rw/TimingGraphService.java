package com.fpl26.rw;

import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;

public final class TimingGraphService {
    public NetFanoutSummary summarizeFanout(Design design) {
        int netCount = 0;
        int clockNetCount = 0;
        int maxNetFanout = 0;
        int hotNetCount = 0;
        int sharedNetCount = 0;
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
            if (fanout >= 64) {
                hotNetCount++;
            }
            if (fanout > 1) {
                sharedNetCount++;
            }
        }
        double meanNetFanout = netCount == 0 ? 0.0 : (double) fanoutTotal / (double) netCount;
        double netDelayFraction = bounded(meanNetFanout / (meanNetFanout + 1.0));
        double fanoutClusterScore = maxNetFanout == 0 ? 0.0 : bounded(meanNetFanout / (double) maxNetFanout);
        return new NetFanoutSummary(
            clockNetCount,
            maxNetFanout,
            meanNetFanout,
            netDelayFraction,
            1.0 - netDelayFraction,
            Math.min(sharedNetCount, 20),
            Math.min(sharedNetCount / 2, 20),
            hotNetCount,
            fanoutClusterScore
        );
    }

    private static double bounded(double value) {
        if (value < 0.0) {
            return 0.0;
        }
        if (value > 1.0) {
            return 1.0;
        }
        return value;
    }

    public static final class NetFanoutSummary {
        public final int clockNetCount;
        public final int maxNetFanout;
        public final double meanNetFanout;
        public final double netDelayFractionTop20Mean;
        public final double logicDelayFractionTop20Mean;
        public final int sharedNetCountTop20;
        public final int sharedCellCountTop20;
        public final int fanoutHotNetCount;
        public final double fanoutClusterScore;

        public NetFanoutSummary(
            int clockNetCount,
            int maxNetFanout,
            double meanNetFanout,
            double netDelayFractionTop20Mean,
            double logicDelayFractionTop20Mean,
            int sharedNetCountTop20,
            int sharedCellCountTop20,
            int fanoutHotNetCount,
            double fanoutClusterScore
        ) {
            this.clockNetCount = clockNetCount;
            this.maxNetFanout = maxNetFanout;
            this.meanNetFanout = meanNetFanout;
            this.netDelayFractionTop20Mean = netDelayFractionTop20Mean;
            this.logicDelayFractionTop20Mean = logicDelayFractionTop20Mean;
            this.sharedNetCountTop20 = sharedNetCountTop20;
            this.sharedCellCountTop20 = sharedCellCountTop20;
            this.fanoutHotNetCount = fanoutHotNetCount;
            this.fanoutClusterScore = fanoutClusterScore;
        }
    }
}
