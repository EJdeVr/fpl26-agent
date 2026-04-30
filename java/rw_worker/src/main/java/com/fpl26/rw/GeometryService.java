package com.fpl26.rw;

import com.xilinx.rapidwright.design.Design;
import com.fpl26.rw.dto.PlacementCandidate;

public final class GeometryService {
    public int countSiteInsts(Design design) {
        return design.getSiteInsts().size();
    }

    public GeometrySummary summarizeGeometry(Design design, int cellCount, int netCount) {
        int siteInstCount = countSiteInsts(design);
        double spreadMean = Math.sqrt(Math.max(0, siteInstCount));
        double spreadMax = spreadMean * 2.0;
        double clockRegionSpan = Math.max(0.0, spreadMean / 12.0);
        double congestion = bounded((double) netCount / (double) Math.max(1, siteInstCount * 256));
        double fragility = bounded(congestion + ((double) cellCount / (double) Math.max(1, netCount + cellCount)));
        return new GeometrySummary(
            siteInstCount,
            spreadMean,
            spreadMax,
            clockRegionSpan,
            0.0,
            congestion,
            fragility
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

    public PlacementCandidate describeShell(String site) {
        return new PlacementCandidate(site, null, null, "Future movement phases own geometry ranking");
    }

    public static final class GeometrySummary {
        public final int siteInstCount;
        public final double pathSpreadTilesMean;
        public final double pathSpreadTilesMax;
        public final double clockRegionSpanMean;
        public final double hardBlockCrossingScore;
        public final double congestionScore;
        public final double routeFragilityScore;

        public GeometrySummary(
            int siteInstCount,
            double pathSpreadTilesMean,
            double pathSpreadTilesMax,
            double clockRegionSpanMean,
            double hardBlockCrossingScore,
            double congestionScore,
            double routeFragilityScore
        ) {
            this.siteInstCount = siteInstCount;
            this.pathSpreadTilesMean = pathSpreadTilesMean;
            this.pathSpreadTilesMax = pathSpreadTilesMax;
            this.clockRegionSpanMean = clockRegionSpanMean;
            this.hardBlockCrossingScore = hardBlockCrossingScore;
            this.congestionScore = congestionScore;
            this.routeFragilityScore = routeFragilityScore;
        }
    }
}
