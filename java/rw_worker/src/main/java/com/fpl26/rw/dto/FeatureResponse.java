package com.fpl26.rw.dto;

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
    public final double netDelayFractionTop20Mean;
    public final double logicDelayFractionTop20Mean;
    public final int sharedNetCountTop20;
    public final int sharedCellCountTop20;
    public final double maxDetourRatio;
    public final double meanDetourRatioTop10;
    public final double pathSpreadTilesMean;
    public final double pathSpreadTilesMax;
    public final int fanoutHotNetCount;
    public final double fanoutClusterScore;
    public final double congestionScore;
    public final double clockRegionSpanMean;
    public final double hardBlockCrossingScore;
    public final double blockEndpointMixLut;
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
        double netDelayFractionTop20Mean,
        double logicDelayFractionTop20Mean,
        int sharedNetCountTop20,
        int sharedCellCountTop20,
        double maxDetourRatio,
        double meanDetourRatioTop10,
        double pathSpreadTilesMean,
        double pathSpreadTilesMax,
        int fanoutHotNetCount,
        double fanoutClusterScore,
        double congestionScore,
        double clockRegionSpanMean,
        double hardBlockCrossingScore,
        double blockEndpointMixLut,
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
        this.meanNetFanout = meanNetFanout;
        this.netDelayFractionTop20Mean = netDelayFractionTop20Mean;
        this.logicDelayFractionTop20Mean = logicDelayFractionTop20Mean;
        this.sharedNetCountTop20 = sharedNetCountTop20;
        this.sharedCellCountTop20 = sharedCellCountTop20;
        this.maxDetourRatio = maxDetourRatio;
        this.meanDetourRatioTop10 = meanDetourRatioTop10;
        this.pathSpreadTilesMean = pathSpreadTilesMean;
        this.pathSpreadTilesMax = pathSpreadTilesMax;
        this.fanoutHotNetCount = fanoutHotNetCount;
        this.fanoutClusterScore = fanoutClusterScore;
        this.congestionScore = congestionScore;
        this.clockRegionSpanMean = clockRegionSpanMean;
        this.hardBlockCrossingScore = hardBlockCrossingScore;
        this.blockEndpointMixLut = blockEndpointMixLut;
        this.blockEndpointMixDsp = blockEndpointMixDsp;
        this.blockEndpointMixBram = blockEndpointMixBram;
        this.blockEndpointMixUram = blockEndpointMixUram;
        this.routeFragilityScore = routeFragilityScore;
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
            + ",\"net_delay_fraction_top20_mean\":" + netDelayFractionTop20Mean
            + ",\"logic_delay_fraction_top20_mean\":" + logicDelayFractionTop20Mean
            + ",\"shared_net_count_top20\":" + sharedNetCountTop20
            + ",\"shared_cell_count_top20\":" + sharedCellCountTop20
            + ",\"max_detour_ratio\":" + maxDetourRatio
            + ",\"mean_detour_ratio_top10\":" + meanDetourRatioTop10
            + ",\"path_spread_tiles_mean\":" + pathSpreadTilesMean
            + ",\"path_spread_tiles_max\":" + pathSpreadTilesMax
            + ",\"fanout_hot_net_count\":" + fanoutHotNetCount
            + ",\"fanout_cluster_score\":" + fanoutClusterScore
            + ",\"congestion_score\":" + congestionScore
            + ",\"clock_region_span_mean\":" + clockRegionSpanMean
            + ",\"hard_block_crossing_score\":" + hardBlockCrossingScore
            + ",\"block_endpoint_mix\":{"
            + "\"lut\":" + blockEndpointMixLut
            + ",\"dsp\":" + blockEndpointMixDsp
            + ",\"bram\":" + blockEndpointMixBram
            + ",\"uram\":" + blockEndpointMixUram
            + "}"
            + ",\"route_fragility_score\":" + routeFragilityScore;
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
