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
        double meanNetFanout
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
            + ",\"mean_net_fanout\":" + meanNetFanout;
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
