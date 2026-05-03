package com.fpl26.rw.dto;

/*
 * Worker-side feature support response, not the full policy-facing
 * FeatureSnapshot. Vivado contest metrics, hold margin, benchmark identity,
 * design scale, and pathology classification are assembled and schema-checked
 * on the Python side.
 */
public final class FeatureResponse {
    public static final int SCHEMA_VERSION = 1;

    public final int schemaVersion;
    public final String checkpointPath;
    public final long checkpointByteCount;
    public final String checkpointSha256;
    public final int lutCount;
    public final int ffCount;
    public final int dspCount;
    public final int bramCount;
    public final int uramCount;
    public final int cellCount;
    public final int netCount;
    public final int siteInstCount;
    public final int clockNetCount;
    public final int maxNetFanout;
    public final double meanNetFanout;
    public final int criticalPathCount;
    public final String criticalPathSource;
    public final double netDelayFractionTop20Mean;
    public final double logicDelayFractionTop20Mean;
    public final int sharedNetCountTop20;
    public final int sharedCellCountTop20;
    public final int maxSharedNetPathCount;
    public final int maxSharedCellPathCount;
    public final double maxDetourRatio;
    public final double meanDetourRatioTop10;
    public final double pathSpreadTilesMean;
    public final double pathSpreadTilesMax;
    public final double criticalRegionClbSiteHeadroom;
    public final int fanoutHotNetCount;
    public final int maxHotNetFanout;
    public final double fanoutClusterScore;
    public final double fanoutClusterScoreMax;
    public final double congestionScore;
    public final double clockRegionSpanMean;
    public final double hardBlockCrossingScore;
    public final double blockEndpointMixClb;
    public final double blockEndpointMixDsp;
    public final double blockEndpointMixBram;
    public final double blockEndpointMixUram;
    public final double routeFragilityScore;

    public FeatureResponse(
        String checkpointPath,
        long checkpointByteCount,
        String checkpointSha256,
        int lutCount,
        int ffCount,
        int dspCount,
        int bramCount,
        int uramCount,
        int cellCount,
        int netCount,
        int siteInstCount,
        int clockNetCount,
        int maxNetFanout,
        double meanNetFanout,
        int criticalPathCount,
        String criticalPathSource,
        double netDelayFractionTop20Mean,
        double logicDelayFractionTop20Mean,
        int sharedNetCountTop20,
        int sharedCellCountTop20,
        int maxSharedNetPathCount,
        int maxSharedCellPathCount,
        double maxDetourRatio,
        double meanDetourRatioTop10,
        double pathSpreadTilesMean,
        double pathSpreadTilesMax,
        double criticalRegionClbSiteHeadroom,
        int fanoutHotNetCount,
        int maxHotNetFanout,
        double fanoutClusterScore,
        double fanoutClusterScoreMax,
        double congestionScore,
        double clockRegionSpanMean,
        double hardBlockCrossingScore,
        double blockEndpointMixClb,
        double blockEndpointMixDsp,
        double blockEndpointMixBram,
        double blockEndpointMixUram,
        double routeFragilityScore
    ) {
        this.schemaVersion = SCHEMA_VERSION;
        this.checkpointPath = checkpointPath;
        this.checkpointByteCount = checkpointByteCount;
        this.checkpointSha256 = checkpointSha256;
        this.lutCount = lutCount;
        this.ffCount = ffCount;
        this.dspCount = dspCount;
        this.bramCount = bramCount;
        this.uramCount = uramCount;
        this.cellCount = cellCount;
        this.netCount = netCount;
        this.siteInstCount = siteInstCount;
        this.clockNetCount = clockNetCount;
        this.maxNetFanout = maxNetFanout;
        this.meanNetFanout = requireFinite("mean_net_fanout", meanNetFanout);
        this.criticalPathCount = criticalPathCount;
        this.criticalPathSource = criticalPathSource;
        this.netDelayFractionTop20Mean = requireFinite(
            "net_delay_fraction_top20_mean",
            netDelayFractionTop20Mean
        );
        this.logicDelayFractionTop20Mean = requireFinite(
            "logic_delay_fraction_top20_mean",
            logicDelayFractionTop20Mean
        );
        this.sharedNetCountTop20 = sharedNetCountTop20;
        this.sharedCellCountTop20 = sharedCellCountTop20;
        this.maxSharedNetPathCount = maxSharedNetPathCount;
        this.maxSharedCellPathCount = maxSharedCellPathCount;
        this.maxDetourRatio = requireFinite("max_detour_ratio", maxDetourRatio);
        this.meanDetourRatioTop10 = requireFinite(
            "mean_detour_ratio_top10",
            meanDetourRatioTop10
        );
        this.pathSpreadTilesMean = requireFinite("path_spread_tiles_mean", pathSpreadTilesMean);
        this.pathSpreadTilesMax = requireFinite("path_spread_tiles_max", pathSpreadTilesMax);
        this.criticalRegionClbSiteHeadroom = requireNormalized(
            "critical_region_clb_site_headroom",
            criticalRegionClbSiteHeadroom
        );
        this.fanoutHotNetCount = fanoutHotNetCount;
        this.maxHotNetFanout = maxHotNetFanout;
        this.fanoutClusterScore = requireNormalized(
            "fanout_cluster_score",
            fanoutClusterScore
        );
        this.fanoutClusterScoreMax = requireNormalized(
            "fanout_cluster_score_max",
            fanoutClusterScoreMax
        );
        this.congestionScore = requireNormalized("congestion_score", congestionScore);
        this.clockRegionSpanMean = requireFinite(
            "clock_region_span_mean",
            clockRegionSpanMean
        );
        this.hardBlockCrossingScore = requireNormalized(
            "hard_block_crossing_score",
            hardBlockCrossingScore
        );
        this.blockEndpointMixClb = requireFinite(
            "block_endpoint_mix.clb",
            blockEndpointMixClb
        );
        this.blockEndpointMixDsp = requireFinite(
            "block_endpoint_mix.dsp",
            blockEndpointMixDsp
        );
        this.blockEndpointMixBram = requireFinite(
            "block_endpoint_mix.bram",
            blockEndpointMixBram
        );
        this.blockEndpointMixUram = requireFinite(
            "block_endpoint_mix.uram",
            blockEndpointMixUram
        );
        this.routeFragilityScore = requireNormalized("route_fragility_score", routeFragilityScore);
    }

    public String toJsonFields() {
        return "\"schema_version\":" + schemaVersion
            + ",\"checkpoint_path\":\"" + JsonEscaping.escape(checkpointPath) + "\""
            + ",\"checkpoint_byte_count\":" + checkpointByteCount
            + ",\"checkpoint_sha256\":\"" + JsonEscaping.escape(checkpointSha256) + "\""
            + ",\"lut_count\":" + lutCount
            + ",\"ff_count\":" + ffCount
            + ",\"dsp_count\":" + dspCount
            + ",\"bram_count\":" + bramCount
            + ",\"uram_count\":" + uramCount
            + ",\"cell_count\":" + cellCount
            + ",\"net_count\":" + netCount
            + ",\"site_inst_count\":" + siteInstCount
            + ",\"clock_net_count\":" + clockNetCount
            + ",\"max_net_fanout\":" + maxNetFanout
            + ",\"mean_net_fanout\":" + meanNetFanout
            + ",\"critical_path_count\":" + criticalPathCount
            + ",\"critical_path_source\":\"" + JsonEscaping.escape(criticalPathSource) + "\""
            + ",\"net_delay_fraction_top20_mean\":" + netDelayFractionTop20Mean
            + ",\"logic_delay_fraction_top20_mean\":" + logicDelayFractionTop20Mean
            + ",\"shared_net_count_top20\":" + sharedNetCountTop20
            + ",\"shared_cell_count_top20\":" + sharedCellCountTop20
            + ",\"max_shared_net_path_count\":" + maxSharedNetPathCount
            + ",\"max_shared_cell_path_count\":" + maxSharedCellPathCount
            + ",\"max_detour_ratio\":" + maxDetourRatio
            + ",\"mean_detour_ratio_top10\":" + meanDetourRatioTop10
            + ",\"path_spread_tiles_mean\":" + pathSpreadTilesMean
            + ",\"path_spread_tiles_max\":" + pathSpreadTilesMax
            + ",\"critical_region_clb_site_headroom\":" + criticalRegionClbSiteHeadroom
            + ",\"fanout_hot_net_count\":" + fanoutHotNetCount
            + ",\"max_hot_net_fanout\":" + maxHotNetFanout
            + ",\"fanout_cluster_score\":" + fanoutClusterScore
            + ",\"fanout_cluster_score_max\":" + fanoutClusterScoreMax
            + ",\"congestion_score\":" + congestionScore
            + ",\"clock_region_span_mean\":" + clockRegionSpanMean
            + ",\"hard_block_crossing_score\":" + hardBlockCrossingScore
            + ",\"block_endpoint_mix\":{"
            + "\"clb\":" + blockEndpointMixClb
            + ",\"dsp\":" + blockEndpointMixDsp
            + ",\"bram\":" + blockEndpointMixBram
            + ",\"uram\":" + blockEndpointMixUram
            + "}"
            + ",\"route_fragility_score\":" + routeFragilityScore;
    }

    private static double requireFinite(String fieldName, double value) {
        if (!Double.isFinite(value)) {
            throw new IllegalArgumentException(
                "Feature response field '" + fieldName + "' must be finite"
            );
        }
        return value;
    }

    private static double requireNormalized(String fieldName, double value) {
        requireFinite(fieldName, value);
        if (value < 0.0 || value > 1.0) {
            throw new IllegalArgumentException(
                "Feature response field '" + fieldName + "' must be in [0, 1]"
            );
        }
        return value;
    }

    private static final class JsonEscaping {
        private JsonEscaping() {
        }

        private static String escape(String value) {
            return value
                .replace("\\", "\\\\")
                .replace("\"", "\\\"")
                .replace("\n", "\\n")
                .replace("\r", "\\r");
        }
    }
}
