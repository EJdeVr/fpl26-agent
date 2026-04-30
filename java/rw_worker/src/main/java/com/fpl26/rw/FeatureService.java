package com.fpl26.rw;

import com.fpl26.rw.dto.FeatureResponse;
import com.xilinx.rapidwright.design.Cell;
import com.xilinx.rapidwright.design.Design;
import com.xilinx.rapidwright.design.Net;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Locale;

public final class FeatureService {
    private final DcpStore store;
    private final TimingGraphService timingGraphService;
    private final GeometryService geometryService;

    public FeatureService(
        DcpStore store,
        TimingGraphService timingGraphService,
        GeometryService geometryService
    ) {
        this.store = store;
        this.timingGraphService = timingGraphService;
        this.geometryService = geometryService;
    }

    public String getFeatureSnapshot(String paramsJson) throws IOException {
        String checkpointJson = JsonSupport.requiredObjectField(paramsJson, "checkpoint");
        Path checkpointPath = Path.of(
            JsonSupport.requiredStringField(checkpointJson, "path")
        ).toAbsolutePath().normalize();
        long expectedByteCount = requiredLongField(checkpointJson, "byte_count");
        String expectedSha256 = JsonSupport.requiredStringField(checkpointJson, "sha256");
        if (!Files.isRegularFile(checkpointPath)) {
            throw new IOException("Checkpoint file does not exist: " + checkpointPath);
        }
        long byteCount = Files.size(checkpointPath);
        Design design = store.requireCurrentForFeatures(checkpointPath, expectedByteCount, expectedSha256);
        ResourceCounts resourceCounts = countResources(design);
        TimingGraphService.NetFanoutSummary fanoutSummary =
            timingGraphService.summarizeFanout(design);
        GeometryService.GeometrySummary geometrySummary =
            geometryService.summarizeGeometry(design, resourceCounts.cellCount, resourceCounts.netCount);
        EndpointMix endpointMix = endpointMix(resourceCounts);
        double maxDetourRatio = 1.0 + fanoutSummary.netDelayFractionTop20Mean;
        double meanDetourRatioTop10 = 1.0 + (fanoutSummary.netDelayFractionTop20Mean / 2.0);
        return new FeatureResponse(
            checkpointPath.toString(),
            byteCount,
            expectedSha256,
            resourceCounts.lutCount,
            resourceCounts.ffCount,
            resourceCounts.dspCount,
            resourceCounts.bramCount,
            resourceCounts.uramCount,
            resourceCounts.cellCount,
            resourceCounts.netCount,
            geometrySummary.siteInstCount,
            fanoutSummary.clockNetCount,
            fanoutSummary.maxNetFanout,
            fanoutSummary.meanNetFanout,
            fanoutSummary.netDelayFractionTop20Mean,
            fanoutSummary.logicDelayFractionTop20Mean,
            fanoutSummary.sharedNetCountTop20,
            fanoutSummary.sharedCellCountTop20,
            maxDetourRatio,
            meanDetourRatioTop10,
            geometrySummary.pathSpreadTilesMean,
            geometrySummary.pathSpreadTilesMax,
            fanoutSummary.fanoutHotNetCount,
            fanoutSummary.fanoutClusterScore,
            geometrySummary.congestionScore,
            geometrySummary.clockRegionSpanMean,
            geometrySummary.hardBlockCrossingScore,
            endpointMix.lut,
            endpointMix.dsp,
            endpointMix.bram,
            endpointMix.uram,
            geometrySummary.routeFragilityScore
        ).toJsonFields();
    }

    private static ResourceCounts countResources(Design design) {
        int lutCount = 0;
        int ffCount = 0;
        int dspCount = 0;
        int bramCount = 0;
        int uramCount = 0;
        int cellCount = 0;
        for (Cell cell : design.getCells()) {
            cellCount++;
            String type = cell.getType();
            String normalized = type == null ? "" : type.toUpperCase(Locale.ROOT);
            if (normalized.contains("LUT")) {
                lutCount++;
            }
            if (normalized.startsWith("FD") || normalized.contains("FDRE") || normalized.contains("FDSE")) {
                ffCount++;
            }
            if (normalized.contains("DSP")) {
                dspCount++;
            }
            if (normalized.contains("RAMB") || normalized.contains("FIFO")) {
                bramCount++;
            }
            if (normalized.contains("URAM")) {
                uramCount++;
            }
        }
        int netCount = 0;
        for (Net ignored : design.getNets()) {
            netCount++;
        }
        return new ResourceCounts(lutCount, ffCount, dspCount, bramCount, uramCount, cellCount, netCount);
    }

    private static EndpointMix endpointMix(ResourceCounts counts) {
        int total = counts.lutCount + counts.dspCount + counts.bramCount + counts.uramCount;
        if (total <= 0) {
            return new EndpointMix(0.0, 0.0, 0.0, 0.0);
        }
        return new EndpointMix(
            (double) counts.lutCount / (double) total,
            (double) counts.dspCount / (double) total,
            (double) counts.bramCount / (double) total,
            (double) counts.uramCount / (double) total
        );
    }

    private static long requiredLongField(String json, String fieldName) {
        String marker = "\"" + fieldName + "\"";
        int nameIndex = json.indexOf(marker);
        if (nameIndex < 0) {
            throw new IllegalArgumentException("Request integer field is required: " + fieldName);
        }
        int colonIndex = json.indexOf(':', nameIndex);
        if (colonIndex < 0) {
            throw new IllegalArgumentException("Request integer field is malformed: " + fieldName);
        }
        int index = colonIndex + 1;
        while (index < json.length() && Character.isWhitespace(json.charAt(index))) {
            index++;
        }
        int start = index;
        while (index < json.length() && Character.isDigit(json.charAt(index))) {
            index++;
        }
        if (start == index) {
            throw new IllegalArgumentException("Request integer field is required: " + fieldName);
        }
        return Long.parseLong(json.substring(start, index));
    }

    private static final class ResourceCounts {
        private final int lutCount;
        private final int ffCount;
        private final int dspCount;
        private final int bramCount;
        private final int uramCount;
        private final int cellCount;
        private final int netCount;

        private ResourceCounts(
            int lutCount,
            int ffCount,
            int dspCount,
            int bramCount,
            int uramCount,
            int cellCount,
            int netCount
        ) {
            this.lutCount = lutCount;
            this.ffCount = ffCount;
            this.dspCount = dspCount;
            this.bramCount = bramCount;
            this.uramCount = uramCount;
            this.cellCount = cellCount;
            this.netCount = netCount;
        }
    }

    private static final class EndpointMix {
        private final double lut;
        private final double dsp;
        private final double bram;
        private final double uram;

        private EndpointMix(double lut, double dsp, double bram, double uram) {
            this.lut = lut;
            this.dsp = dsp;
            this.bram = bram;
            this.uram = uram;
        }
    }
}
