package com.fpl26.rw;

import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.device.BEL;
import com.xilinx.rapidwright.device.Site;

import java.nio.file.Path;
import java.util.Locale;

public final class DesignSizeFeatureService {
    private static final String SCHEMA_VERSION = "rapidwright_design_size_features_v1";

    private final DcpStore store;

    public DesignSizeFeatureService(DcpStore store) {
        this.store = store;
    }

    public String computeDesignSizeFeatures(String paramsJson) {
        String checkpointJson = JsonSupport.requiredObjectField(paramsJson, "checkpoint");
        Path checkpointPath = Path.of(
            JsonSupport.requiredStringField(checkpointJson, "path")
        ).toAbsolutePath().normalize();
        long expectedByteCount = JsonSupport.requiredStrictLongField(
            checkpointJson,
            "byte_count"
        );
        String expectedSha256 = JsonSupport.requiredStringField(checkpointJson, "sha256");
        Design design = store.requireCurrentForIdentity(
            checkpointPath,
            expectedByteCount,
            expectedSha256
        );
        Counts used = usedCounts(design);
        Counts available = availableCounts(design);
        StringBuilder builder = new StringBuilder();
        appendStringField(builder, "schema_version", SCHEMA_VERSION);
        appendCheckpointIdentity(
            builder,
            checkpointPath,
            expectedByteCount,
            expectedSha256
        );
        appendLongField(builder, "cell_count", used.cellCount);
        appendLongField(builder, "net_count", used.netCount);
        appendFieldName(builder, "used");
        appendResourceCounts(builder, used);
        appendFieldName(builder, "utilization_percent");
        appendUtilizationPercent(builder, used, available);
        return builder.toString();
    }

    private static Counts usedCounts(Design design) {
        Counts counts = new Counts();
        for (Cell cell : design.getCells()) {
            counts.cellCount++;
            BEL bel = cell.getBEL();
            if (bel != null && bel.isLUT()) {
                counts.lut++;
            }
            if (bel != null && bel.isFF()) {
                counts.ff++;
            }
            String type = cell.getType() == null
                ? ""
                : cell.getType().toUpperCase(Locale.ROOT);
            if (type.contains("URAM")) {
                counts.uram++;
            } else if (type.contains("DSP")) {
                counts.dsp++;
            } else if (type.contains("RAMB") || type.contains("BRAM")) {
                counts.bram++;
            }
        }
        for (Object ignored : design.getNets()) {
            counts.netCount++;
        }
        return counts;
    }

    private static Counts availableCounts(Design design) {
        Counts counts = new Counts();
        for (Site site : design.getDevice().getAllSites()) {
            String type = site.getSiteTypeEnum() == null
                ? ""
                : site.getSiteTypeEnum().name().toUpperCase(Locale.ROOT);
            if (type.contains("URAM")) {
                counts.uram++;
            } else if (type.contains("DSP")) {
                counts.dsp++;
            } else if (type.contains("RAMB") || type.contains("BRAM")) {
                counts.bram++;
            }
            BEL[] bels = site.getBELs();
            if (bels == null) {
                continue;
            }
            for (BEL bel : bels) {
                if (bel == null) {
                    continue;
                }
                if (bel.isLUT()) {
                    counts.lut++;
                }
                if (bel.isFF()) {
                    counts.ff++;
                }
            }
        }
        return counts;
    }

    private static void appendCheckpointIdentity(
        StringBuilder builder,
        Path checkpointPath,
        long byteCount,
        String sha256
    ) {
        appendFieldName(builder, "checkpoint_identity");
        builder.append("{");
        appendStringField(builder, "path", checkpointPath.toString());
        appendLongField(builder, "byte_count", byteCount);
        appendStringField(builder, "sha256", sha256);
        builder.append("}");
    }

    private static void appendResourceCounts(StringBuilder builder, Counts counts) {
        builder.append("{");
        appendLongField(builder, "lut", counts.lut);
        appendLongField(builder, "ff", counts.ff);
        appendLongField(builder, "bram", counts.bram);
        appendLongField(builder, "dsp", counts.dsp);
        appendLongField(builder, "uram", counts.uram);
        builder.append("}");
    }

    private static void appendUtilizationPercent(
        StringBuilder builder,
        Counts used,
        Counts available
    ) {
        builder.append("{");
        appendPercentField(builder, "lut", used.lut, available.lut);
        appendPercentField(builder, "ff", used.ff, available.ff);
        appendPercentField(builder, "bram", used.bram, available.bram);
        appendPercentField(builder, "dsp", used.dsp, available.dsp);
        appendPercentField(builder, "uram", used.uram, available.uram);
        builder.append("}");
    }

    private static void appendPercentField(
        StringBuilder builder,
        String name,
        long used,
        long available
    ) {
        appendFieldName(builder, name);
        if (available <= 0) {
            builder.append("null");
            return;
        }
        double percentage = ((double) used / (double) available) * 100.0;
        builder.append(String.format(Locale.ROOT, "%.2f", percentage));
    }

    private static void appendFieldName(StringBuilder builder, String name) {
        if (builder.length() > 0) {
            char previous = builder.charAt(builder.length() - 1);
            if (previous != '{' && previous != '[' && previous != ':') {
                builder.append(",");
            }
        }
        builder.append("\"").append(JsonSupport.escape(name)).append("\":");
    }

    private static void appendStringField(StringBuilder builder, String name, String value) {
        appendFieldName(builder, name);
        builder.append("\"").append(JsonSupport.escape(value == null ? "" : value)).append("\"");
    }

    private static void appendLongField(StringBuilder builder, String name, long value) {
        appendFieldName(builder, name);
        builder.append(value);
    }

    private static final class Counts {
        private long cellCount;
        private long netCount;
        private long lut;
        private long ff;
        private long bram;
        private long dsp;
        private long uram;
    }
}
