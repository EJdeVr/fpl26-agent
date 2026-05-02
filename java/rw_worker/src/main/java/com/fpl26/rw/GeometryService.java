package com.fpl26.rw;

import com.fpl26.rw.dto.PlacementCandidate;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.SiteInst;
import com.xilinx.rapidwright.device.Site;
import com.xilinx.rapidwright.device.Tile;

import java.util.Locale;

public final class GeometryService {
    /*
     * Source provenance:
     * - Critical-path spread mirrors the compact-state PDF meaning: per-path
     *   physical footprint measured as critical-path bounding-box span in tiles.
     * - Hard-block crossing is hard-block involvement (DSP/BRAM/URAM cells or
     *   tiles) on critical paths, not a generic delay-heavy or IO-column score.
     * - Fabric density uses the documented analyze_fabric_for_pblock/search_sites
     *   mechanics: count real site resources in the critical-path region and
     *   compare them with occupied SiteInsts in that same region.
     */
    public int countSiteInsts(Design design) {
        return design.getSiteInsts().size();
    }

    public GeometrySummary summarizeGeometry(
        Design design,
        TimingGraphService.CriticalPathSummary pathSummary,
        double routeFragilityDetourRatioMin
    ) {
        int siteInstCount = countSiteInsts(design);
        TimingGraphService.BoundingBox region = criticalRegion(pathSummary);
        double spreadMean = spreadMean(pathSummary);
        double spreadMax = spreadMax(pathSummary);
        double clockRegionSpan = clockRegionSpanMean(pathSummary);
        double hardBlockCrossing = pathSummary.pathCount == 0
            ? 0.0
            : bounded(
                (double) pathSummary.pathsWithHardBlockInvolvement
                    / (double) pathSummary.pathCount
            );
        double congestion = fabricDensity(design, region);
        double routeFragility = routeFragility(pathSummary, routeFragilityDetourRatioMin);
        return new GeometrySummary(
            siteInstCount,
            spreadMean,
            spreadMax,
            clockRegionSpan,
            hardBlockCrossing,
            congestion,
            routeFragility
        );
    }

    private static TimingGraphService.BoundingBox criticalRegion(
        TimingGraphService.CriticalPathSummary pathSummary
    ) {
        TimingGraphService.BoundingBox region = new TimingGraphService.BoundingBox();
        for (TimingGraphService.CriticalPathEvidence path : pathSummary.paths) {
            region.include(path.boundingBox);
        }
        return region;
    }

    private static double spreadMean(TimingGraphService.CriticalPathSummary pathSummary) {
        if (pathSummary.paths.isEmpty()) {
            return 0.0;
        }
        double total = 0.0;
        for (TimingGraphService.CriticalPathEvidence path : pathSummary.paths) {
            total += path.pathSpreadTiles;
        }
        return total / (double) pathSummary.paths.size();
    }

    private static double spreadMax(TimingGraphService.CriticalPathSummary pathSummary) {
        int max = 0;
        for (TimingGraphService.CriticalPathEvidence path : pathSummary.paths) {
            max = Math.max(max, path.pathSpreadTiles);
        }
        return max;
    }

    private static double clockRegionSpanMean(TimingGraphService.CriticalPathSummary pathSummary) {
        if (pathSummary.paths.isEmpty()) {
            return 0.0;
        }
        double total = 0.0;
        for (TimingGraphService.CriticalPathEvidence path : pathSummary.paths) {
            total += path.clockRegions.size();
        }
        return total / (double) pathSummary.paths.size();
    }

    private static double fabricDensity(Design design, TimingGraphService.BoundingBox region) {
        if (region == null || !region.hasTiles()) {
            return 0.0;
        }
        int occupied = 0;
        for (SiteInst siteInst : design.getSiteInsts()) {
            if (region.contains(siteInst.getTile())) {
                occupied++;
            }
        }
        int available = 0;
        for (Site site : design.getDevice().getAllSites()) {
            Tile tile = site.getTile();
            if (region.contains(tile) && isPblockResourceSite(site)) {
                available++;
            }
        }
        if (available == 0) {
            return 0.0;
        }
        return bounded((double) occupied / (double) available);
    }

    private static boolean isPblockResourceSite(Site site) {
        if (site == null || site.getSiteTypeEnum() == null) {
            return false;
        }
        String type = site.getSiteTypeEnum().name().toUpperCase(Locale.ROOT);
        return type.contains("SLICE")
            || type.contains("DSP")
            || type.contains("RAMB")
            || type.contains("BRAM")
            || type.contains("URAM");
    }

    private static double routeFragility(
        TimingGraphService.CriticalPathSummary pathSummary,
        double detourRatioMin
    ) {
        if (pathSummary.netEvidence.isEmpty()) {
            return 0.0;
        }
        int detoured = 0;
        for (TimingGraphService.NetEvidence evidence : pathSummary.netEvidence) {
            if (evidence.detourRatio > detourRatioMin) {
                detoured++;
            }
        }
        return bounded((double) detoured / (double) pathSummary.netEvidence.size());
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
