package com.fpl26.rw;

import com.fpl26.rw.dto.PlacementCandidate;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.SiteInst;
import com.xilinx.rapidwright.device.Site;
import com.xilinx.rapidwright.device.Tile;

import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

public final class GeometryService {
    private static final double ROUTE_FRAGILITY_DETOUR_WEIGHT = 0.25;
    private static final double ROUTE_FRAGILITY_PRESSURE_WEIGHT = 0.25;
    private static final double ROUTE_FRAGILITY_LOW_ALT_WEIGHT = 0.20;
    private static final double ROUTE_FRAGILITY_HARD_BLOCK_WEIGHT = 0.10;
    private static final double ROUTE_FRAGILITY_CLOCK_SPAN_WEIGHT = 0.10;
    private static final double ROUTE_FRAGILITY_FANOUT_SHARED_WEIGHT = 0.10;

    private static final double CLOCK_REGION_SPAN_NORMALIZER = 4.0;
    private static final double FANOUT_FRAGILITY_NORMALIZER = 256.0;
    private static final double ROUTE_FRAGILITY_DETOUR_MIN_DENOMINATOR = 0.25;
    private static final double FANOUT_SHARED_COMPONENT_COUNT = 2.0;
    private static final double ROUTE_LENGTH_NORMALIZER = 128.0;
    private static final double ROUTE_TILE_COUNT_NORMALIZER = 32.0;
    private static final double ROUTE_LOCAL_DETOUR_NORMALIZER = 2.0;

    private static final double CONGESTION_TILE_REUSE_WEIGHT = 0.25;
    private static final double CONGESTION_PIP_REUSE_WEIGHT = 0.20;
    private static final double CONGESTION_MAX_TILE_SHARING_WEIGHT = 0.15;
    private static final double CONGESTION_MEAN_BRANCH_LOCAL_WEIGHT = 0.20;
    private static final double CONGESTION_MAX_BRANCH_LOCAL_WEIGHT = 0.10;
    private static final double CONGESTION_HARD_BLOCK_WEIGHT = 0.05;
    private static final double CONGESTION_OCCUPANCY_DENSITY_WEIGHT = 0.05;

    private static final double ROUTE_PRESSURE_TILE_REUSE_WEIGHT = 0.35;
    private static final double ROUTE_PRESSURE_PIP_REUSE_WEIGHT = 0.25;
    private static final double ROUTE_PRESSURE_BRANCH_LOCAL_WEIGHT = 0.20;
    private static final double ROUTE_PRESSURE_HARD_BLOCK_WEIGHT = 0.20;

    private static final double BRANCH_LOCAL_DETOUR_WEIGHT = 0.35;
    private static final double BRANCH_LOCAL_HARD_BLOCK_WEIGHT = 0.25;
    private static final double BRANCH_LOCAL_CLOCK_SPAN_WEIGHT = 0.20;
    private static final double BRANCH_LOCAL_ROUTE_EXTENT_WEIGHT = 0.20;

    private static final double ROUTE_FRAGILITY_MEAN_WEIGHT = 0.75;
    private static final double ROUTE_FRAGILITY_MAX_WEIGHT = 0.25;

    /*
     * Source provenance:
     * - Critical-path spread mirrors the compact-state PDF meaning: per-path
     *   physical footprint measured as timing-path cell tiles plus selected
     *   Vivado source-to-sink branch-route tiles only.
     * - Hard-block crossing is selected branch traversal through
     *   DSP/BRAM/URAM route columns. Endpoint hard-block cells are counted by
     *   block_endpoint_mix and do not affect this route-crossing score.
     * - Congestion and route fragility are deterministic branch-route pressure
     *   proxies. Site occupancy density is only a small subcomponent.
     */
    public int countSiteInsts(Design design) {
        return design.getSiteInsts().size();
    }

    public GeometrySummary summarizeGeometry(
        Design design,
        TimingGraphService.CriticalPathSummary pathSummary,
        double routeFragilityDetourRatioMin,
        int siteHeadroomMarginTiles
    ) {
        int siteInstCount = countSiteInsts(design);
        TimingGraphService.BoundingBox region = criticalRegion(pathSummary);
        TimingGraphService.BoundingBox expandedRegion = region.expandedBy(siteHeadroomMarginTiles);
        double spreadMean = spreadMean(pathSummary);
        double spreadMax = spreadMax(pathSummary);
        double clockRegionSpan = clockRegionSpanMean(pathSummary);
        RoutePressureSummary routePressure = routePressureSummary(pathSummary);
        double hardBlockCrossing = hardBlockCrossingScore(pathSummary);
        double occupancyDensity = fabricDensity(design, region);
        double criticalRegionClbSiteHeadroom = clbSiteHeadroom(design, expandedRegion);
        double congestion = congestionScore(routePressure, occupancyDensity);
        double routeFragility = routeFragility(
            pathSummary,
            routePressure,
            routeFragilityDetourRatioMin
        );
        return new GeometrySummary(
            siteInstCount,
            spreadMean,
            spreadMax,
            criticalRegionClbSiteHeadroom,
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
            total += path.clockRegionSpan;
        }
        return total / (double) pathSummary.paths.size();
    }

    private static double hardBlockCrossingScore(TimingGraphService.CriticalPathSummary pathSummary) {
        List<TimingGraphService.NetEvidence> branches = selectedBranches(pathSummary);
        if (branches.isEmpty()) {
            return 0.0;
        }
        double total = 0.0;
        for (TimingGraphService.NetEvidence evidence : branches) {
            total += evidence.hardBlockCrossingSeverity;
        }
        return bounded(total / (double) branches.size());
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

    private static double clbSiteHeadroom(Design design, TimingGraphService.BoundingBox region) {
        if (region == null || !region.hasTiles()) {
            return 0.0;
        }
        int available = 0;
        int occupied = 0;
        for (Site site : design.getDevice().getAllSites()) {
            Tile tile = site.getTile();
            if (region.contains(tile) && isClbLikeSite(site)) {
                available++;
                if (design.getSiteInstFromSite(site) != null) {
                    occupied++;
                }
            }
        }
        if (available == 0) {
            return 0.0;
        }
        return bounded((double) (available - occupied) / (double) available);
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

    private static boolean isClbLikeSite(Site site) {
        if (site == null || site.getSiteTypeEnum() == null) {
            return false;
        }
        String type = site.getSiteTypeEnum().name().toUpperCase(Locale.ROOT);
        return type.contains("SLICE");
    }

    private static double routeFragility(
        TimingGraphService.CriticalPathSummary pathSummary,
        RoutePressureSummary routePressure,
        double detourRatioMin
    ) {
        List<TimingGraphService.NetEvidence> branches = selectedBranches(pathSummary);
        if (branches.isEmpty()) {
            return 0.0;
        }
        Map<String, Integer> branchCountsByNet = branchCountsByNet(branches);
        double total = 0.0;
        double max = 0.0;
        for (TimingGraphService.NetEvidence evidence : branches) {
            double detourComponent = bounded(
                (evidence.detourRatio - 1.0)
                    / Math.max(ROUTE_FRAGILITY_DETOUR_MIN_DENOMINATOR, detourRatioMin - 1.0)
            );
            double routePressureComponent = routePressure.branchPressure(evidence);
            double lowAlternateRoutingComponent = hasInterSiteRouteEvidence(evidence)
                ? 1.0 - evidence.alternateRoutingRichness
                : 0.0;
            double clockRegionComponent = bounded(
                (double) evidence.clockRegionSpan / CLOCK_REGION_SPAN_NORMALIZER
            );
            double fanoutComponent = bounded(
                Math.log1p((double) evidence.fanout) / Math.log1p(FANOUT_FRAGILITY_NORMALIZER)
            );
            double sharedCriticalComponent = bounded(
                ((double) branchCountsByNet.getOrDefault(evidence.netName, 1) - 1.0)
                    / Math.max(1.0, (double) branches.size() - 1.0)
            );
            double fanoutSharedPressure = bounded(
                (fanoutComponent + sharedCriticalComponent) / FANOUT_SHARED_COMPONENT_COUNT
            );
            double score = bounded(
                (ROUTE_FRAGILITY_DETOUR_WEIGHT * detourComponent)
                    + (ROUTE_FRAGILITY_PRESSURE_WEIGHT * routePressureComponent)
                    + (ROUTE_FRAGILITY_LOW_ALT_WEIGHT * lowAlternateRoutingComponent)
                    + (ROUTE_FRAGILITY_HARD_BLOCK_WEIGHT * evidence.hardBlockCrossingSeverity)
                    + (ROUTE_FRAGILITY_CLOCK_SPAN_WEIGHT * clockRegionComponent)
                    + (ROUTE_FRAGILITY_FANOUT_SHARED_WEIGHT * fanoutSharedPressure)
            );
            total += score;
            max = Math.max(max, score);
        }
        double mean = total / (double) branches.size();
        return bounded((ROUTE_FRAGILITY_MEAN_WEIGHT * mean) + (ROUTE_FRAGILITY_MAX_WEIGHT * max));
    }

    private static double congestionScore(
        RoutePressureSummary routePressure,
        double occupancyDensity
    ) {
        return bounded(
            (CONGESTION_TILE_REUSE_WEIGHT * routePressure.meanTileReuse)
                + (CONGESTION_PIP_REUSE_WEIGHT * routePressure.meanPipReuse)
                + (CONGESTION_MAX_TILE_SHARING_WEIGHT * routePressure.maxTileSharing)
                + (CONGESTION_MEAN_BRANCH_LOCAL_WEIGHT * routePressure.meanBranchLocalPressure)
                + (CONGESTION_MAX_BRANCH_LOCAL_WEIGHT * routePressure.maxBranchLocalPressure)
                + (CONGESTION_HARD_BLOCK_WEIGHT * routePressure.meanHardBlockCrossing)
                + (CONGESTION_OCCUPANCY_DENSITY_WEIGHT * occupancyDensity)
        );
    }

    private static RoutePressureSummary routePressureSummary(
        TimingGraphService.CriticalPathSummary pathSummary
    ) {
        List<TimingGraphService.NetEvidence> branches = selectedBranches(pathSummary);
        Map<String, Integer> tileUseCounts = new HashMap<>();
        Map<String, Integer> pipUseCounts = new HashMap<>();
        for (TimingGraphService.NetEvidence evidence : branches) {
            if (!hasInterSiteRouteEvidence(evidence)) {
                continue;
            }
            for (String tileKey : evidence.routeTileKeys) {
                tileUseCounts.put(tileKey, tileUseCounts.getOrDefault(tileKey, 0) + 1);
            }
            for (String pipKey : evidence.routePipKeys) {
                pipUseCounts.put(pipKey, pipUseCounts.getOrDefault(pipKey, 0) + 1);
            }
        }
        double tileReuseTotal = 0.0;
        double pipReuseTotal = 0.0;
        double hardBlockTotal = 0.0;
        double localPressureTotal = 0.0;
        double maxLocalPressure = 0.0;
        Map<TimingGraphService.NetEvidence, Double> branchPressure = new HashMap<>();
        for (TimingGraphService.NetEvidence evidence : branches) {
            boolean hasInterSiteRouteEvidence = hasInterSiteRouteEvidence(evidence);
            double tileReuse = reuseFraction(
                hasInterSiteRouteEvidence ? evidence.routeTileKeys : Collections.emptySet(),
                tileUseCounts
            );
            double pipReuse = reuseFraction(
                hasInterSiteRouteEvidence ? evidence.routePipKeys : Collections.emptySet(),
                pipUseCounts
            );
            double branchLocalPressure = branchLocalPressure(evidence);
            double pressure = bounded(
                (ROUTE_PRESSURE_TILE_REUSE_WEIGHT * tileReuse)
                    + (ROUTE_PRESSURE_PIP_REUSE_WEIGHT * pipReuse)
                    + (ROUTE_PRESSURE_BRANCH_LOCAL_WEIGHT * branchLocalPressure)
                    + (ROUTE_PRESSURE_HARD_BLOCK_WEIGHT * evidence.hardBlockCrossingSeverity)
            );
            branchPressure.put(evidence, pressure);
            tileReuseTotal += tileReuse;
            pipReuseTotal += pipReuse;
            hardBlockTotal += evidence.hardBlockCrossingSeverity;
            localPressureTotal += branchLocalPressure;
            maxLocalPressure = Math.max(maxLocalPressure, branchLocalPressure);
        }
        int maxTileUse = 0;
        for (int count : tileUseCounts.values()) {
            maxTileUse = Math.max(maxTileUse, count);
        }
        int branchCount = Math.max(1, branches.size());
        return new RoutePressureSummary(
            branches.isEmpty() ? 0.0 : tileReuseTotal / (double) branches.size(),
            branches.isEmpty() ? 0.0 : pipReuseTotal / (double) branches.size(),
            bounded((double) Math.max(0, maxTileUse - 1) / (double) branchCount),
            branches.isEmpty() ? 0.0 : hardBlockTotal / (double) branches.size(),
            branches.isEmpty() ? 0.0 : localPressureTotal / (double) branches.size(),
            maxLocalPressure,
            branchPressure
        );
    }

    private static double branchLocalPressure(TimingGraphService.NetEvidence evidence) {
        if (!hasInterSiteRouteEvidence(evidence)) {
            return 0.0;
        }
        double lowAlternateRouting = 1.0 - evidence.alternateRoutingRichness;
        double detourComponent = bounded((evidence.detourRatio - 1.0) / ROUTE_LOCAL_DETOUR_NORMALIZER);
        double clockRegionComponent = bounded(
            (double) evidence.clockRegionSpan / CLOCK_REGION_SPAN_NORMALIZER
        );
        double routeLengthComponent = bounded(
            Math.log1p((double) Math.max(0, evidence.routedPathLength))
                / Math.log1p(ROUTE_LENGTH_NORMALIZER)
        );
        double routeTileComponent = bounded(
            Math.log1p((double) evidence.routeTileKeys.size()) / Math.log1p(ROUTE_TILE_COUNT_NORMALIZER)
        );
        double routeExtentComponent = Math.max(routeLengthComponent, routeTileComponent);
        double riskEvidence = bounded(
            (BRANCH_LOCAL_DETOUR_WEIGHT * detourComponent)
                + (BRANCH_LOCAL_HARD_BLOCK_WEIGHT * evidence.hardBlockCrossingSeverity)
                + (BRANCH_LOCAL_CLOCK_SPAN_WEIGHT * clockRegionComponent)
                + (BRANCH_LOCAL_ROUTE_EXTENT_WEIGHT * routeExtentComponent)
        );
        return bounded(lowAlternateRouting * riskEvidence);
    }

    private static boolean hasInterSiteRouteEvidence(TimingGraphService.NetEvidence evidence) {
        return !evidence.routePipKeys.isEmpty();
    }

    private static double reuseFraction(Iterable<String> keys, Map<String, Integer> useCounts) {
        int total = 0;
        int reused = 0;
        for (String key : keys) {
            total++;
            if (useCounts.getOrDefault(key, 0) > 1) {
                reused++;
            }
        }
        if (total == 0) {
            return 0.0;
        }
        return bounded((double) reused / (double) total);
    }

    private static List<TimingGraphService.NetEvidence> selectedBranches(
        TimingGraphService.CriticalPathSummary pathSummary
    ) {
        java.util.ArrayList<TimingGraphService.NetEvidence> branches = new java.util.ArrayList<>();
        for (TimingGraphService.CriticalPathEvidence path : pathSummary.paths) {
            branches.addAll(path.netEvidence);
        }
        return branches;
    }

    private static Map<String, Integer> branchCountsByNet(
        List<TimingGraphService.NetEvidence> branches
    ) {
        Map<String, Integer> counts = new HashMap<>();
        for (TimingGraphService.NetEvidence evidence : branches) {
            counts.put(evidence.netName, counts.getOrDefault(evidence.netName, 0) + 1);
        }
        return counts;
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
        public final double criticalRegionClbSiteHeadroom;
        public final double clockRegionSpanMean;
        public final double hardBlockCrossingScore;
        public final double congestionScore;
        public final double routeFragilityScore;

        public GeometrySummary(
            int siteInstCount,
            double pathSpreadTilesMean,
            double pathSpreadTilesMax,
            double criticalRegionClbSiteHeadroom,
            double clockRegionSpanMean,
            double hardBlockCrossingScore,
            double congestionScore,
            double routeFragilityScore
        ) {
            this.siteInstCount = siteInstCount;
            this.pathSpreadTilesMean = pathSpreadTilesMean;
            this.pathSpreadTilesMax = pathSpreadTilesMax;
            this.criticalRegionClbSiteHeadroom = bounded(criticalRegionClbSiteHeadroom);
            this.clockRegionSpanMean = clockRegionSpanMean;
            this.hardBlockCrossingScore = bounded(hardBlockCrossingScore);
            this.congestionScore = bounded(congestionScore);
            this.routeFragilityScore = bounded(routeFragilityScore);
        }
    }

    private static final class RoutePressureSummary {
        private final double meanTileReuse;
        private final double meanPipReuse;
        private final double maxTileSharing;
        private final double meanHardBlockCrossing;
        private final double meanBranchLocalPressure;
        private final double maxBranchLocalPressure;
        private final Map<TimingGraphService.NetEvidence, Double> branchPressure;

        RoutePressureSummary(
            double meanTileReuse,
            double meanPipReuse,
            double maxTileSharing,
            double meanHardBlockCrossing,
            double meanBranchLocalPressure,
            double maxBranchLocalPressure,
            Map<TimingGraphService.NetEvidence, Double> branchPressure
        ) {
            this.meanTileReuse = bounded(meanTileReuse);
            this.meanPipReuse = bounded(meanPipReuse);
            this.maxTileSharing = bounded(maxTileSharing);
            this.meanHardBlockCrossing = bounded(meanHardBlockCrossing);
            this.meanBranchLocalPressure = bounded(meanBranchLocalPressure);
            this.maxBranchLocalPressure = bounded(maxBranchLocalPressure);
            this.branchPressure = branchPressure;
        }

        private double branchPressure(TimingGraphService.NetEvidence evidence) {
            return bounded(branchPressure.getOrDefault(evidence, 0.0));
        }
    }
}
